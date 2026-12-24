from __future__ import annotations

import asyncio
import json
import mimetypes
import os
import secrets
import shutil
import subprocess
import time
import uuid
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit, urlunsplit

import httpx
import websocket
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from storyboard import build_storyboard
from workflow_adapter import apply_bindings, find_video_reference, infer_workflow_bindings, validate_workflow

load_dotenv()
ROOT = Path(__file__).resolve().parent
DATA = Path(os.getenv("NEURAL_STUDIO_DATA_DIR", str(ROOT / "data"))).expanduser()
ENGINE = DATA / "engine"
OUT = DATA / "outputs"
WORKFLOW_PATH = ENGINE / "comfy_workflow.json"
ENGINE.mkdir(parents=True, exist_ok=True)
OUT.mkdir(parents=True, exist_ok=True)

COMFY = os.getenv("COMFYUI_URL", "http://127.0.0.1:8188").rstrip("/")
TIMEOUT = max(60, int(os.getenv("COMFYUI_TIMEOUT_SECONDS", "1800")))
CLIENT_ID = str(uuid.uuid4())
PREVIEW_ONLY = os.getenv("NEURAL_STUDIO_PREVIEW_ONLY", "").lower() in {"1", "true", "yes"}
MAX_WORKFLOW_BYTES = 15 * 1024 * 1024
MAX_VIDEO_BYTES = 2 * 1024 * 1024 * 1024
TERMINAL_STATES = {"completed", "failed", "interrupted"}
JOBS: dict[str, dict[str, Any]] = {}
TASKS: dict[str, asyncio.Task] = {}
RUN_LOCK = asyncio.Lock()

app = FastAPI(
    title="Neural Studio Local API",
    version="0.3.0",
    description="Local-first storyboard and video-generation orchestration.",
)

origins = [
    value.strip()
    for value in os.getenv(
        "CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
    ).split(",")
    if value.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["Content-Type"],
)


class Binding(BaseModel):
    node_id: str = Field(min_length=1, max_length=32)
    input_name: str = Field(min_length=1, max_length=100)


class Bindings(BaseModel):
    prompt: Binding
    negative_prompt: Binding | None = None
    seed: Binding | None = None
    width: Binding | None = None
    height: Binding | None = None
    frames: Binding | None = None


class WorkflowImport(BaseModel):
    workflow: dict[str, Any]
    bindings: Bindings


class WorkflowInspectRequest(BaseModel):
    workflow: dict[str, Any]


class GenerateRequest(BaseModel):
    prompt: str = Field(min_length=3, max_length=4000)
    negative_prompt: str = Field(
        default="low quality, flicker, distortion, text, watermark",
        max_length=2000,
    )
    seed: int | None = Field(default=None, ge=0, le=2**63 - 1)
    width: int = Field(default=480, ge=256, le=1920)
    height: int = Field(default=832, ge=256, le=1920)
    frames: int = Field(default=49, ge=9, le=241)


class StoryboardRequest(BaseModel):
    topic: str = Field(min_length=3, max_length=500)
    style: str = Field(default="3d_story", min_length=1, max_length=40)
    duration: int = Field(default=45, ge=15, le=150)


class StoryScene(BaseModel):
    label: str = Field(min_length=1, max_length=80)
    prompt: str = Field(min_length=3, max_length=4000)
    seconds: float = Field(default=9, ge=0.5, le=30)


class GenerateStoryRequest(BaseModel):
    scenes: list[StoryScene] = Field(min_length=2, max_length=10)
    negative_prompt: str = Field(
        default="low quality, flicker, distortion, text, watermark",
        max_length=2000,
    )
    seed: int | None = Field(default=None, ge=0, le=2**63 - 1)
    width: int = Field(default=480, ge=256, le=1920)
    height: int = Field(default=832, ge=256, le=1920)
    fps: int = Field(default=24, ge=12, le=60)


def save_job(job: dict[str, Any]) -> None:
    """Write job metadata atomically so a restart cannot leave truncated JSON."""
    folder = OUT / job["job_id"]
    folder.mkdir(parents=True, exist_ok=True)
    destination = folder / "job.json"
    temporary = folder / "job.json.tmp"
    temporary.write_text(json.dumps(job, indent=2), encoding="utf-8")
    temporary.replace(destination)


def restore_jobs() -> None:
    """Restore history and make interrupted work explicit after a server restart."""
    for folder in OUT.iterdir():
        if not folder.is_dir():
            continue
        metadata = folder / "job.json"
        if not metadata.is_file():
            continue
        try:
            job = json.loads(metadata.read_text(encoding="utf-8"))
            job_id = str(job.get("job_id", ""))
            if not is_valid_job_id(job_id):
                continue
            if job.get("status") in {"queued", "running"}:
                job.update(
                    status="interrupted",
                    error="The Neural Studio server restarted before this job finished. Submit it again.",
                    updated_at=time.time(),
                )
                save_job(job)
            JOBS[job_id] = job
        except (OSError, ValueError, TypeError):
            continue


@app.on_event("startup")
async def on_startup() -> None:
    restore_jobs()


def is_valid_job_id(job_id: str) -> bool:
    return len(job_id) in {12, 32} and all(
        character in "0123456789abcdef" for character in job_id
    )


def validate_job_id(job_id: str) -> None:
    if not is_valid_job_id(job_id):
        raise HTTPException(status_code=400, detail="Invalid job ID.")


def public_job(job: dict[str, Any]) -> dict[str, Any]:
    return {
        key: value
        for key, value in job.items()
        if key not in {"prompt", "negative_prompt"}
    }


def load_workflow() -> tuple[dict[str, Any], dict[str, Any]] | None:
    if not WORKFLOW_PATH.exists():
        return None
    try:
        data = json.loads(WORKFLOW_PATH.read_text(encoding="utf-8"))
        workflow = data["workflow"]
        bindings = data["bindings"]
        if not isinstance(workflow, dict) or not isinstance(bindings, dict):
            raise ValueError("Workflow file has an invalid structure.")
        validate_workflow(workflow, bindings)
        return workflow, bindings
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise HTTPException(
            status_code=409,
            detail=f"Saved workflow could not be read. Re-import it. Details: {exc}",
        ) from exc


def new_job(kind: str, seed: int, **extra: Any) -> dict[str, Any]:
    job_id = uuid.uuid4().hex
    job = {
        "job_id": job_id,
        "kind": kind,
        "status": "queued",
        "progress": 0,
        "created_at": time.time(),
        "updated_at": time.time(),
        "seed": seed,
        "current_scene": None,
        "current_node": None,
        "video_url": None,
        "error": None,
        **extra,
    }
    JOBS[job_id] = job
    save_job(job)
    return job


def launch_job(job_id: str, coroutine: Any) -> None:
    task = asyncio.create_task(coroutine)
    TASKS[job_id] = task

    def clear_task(_task: asyncio.Task) -> None:
        TASKS.pop(job_id, None)

    task.add_done_callback(clear_task)


def calculate_scene_frames(seconds: float, fps: int) -> int:
    """Convert a scene's requested duration to a frame count for its workflow."""
    return max(9, min(1800, round(seconds * fps)))


def update_job_progress(
    job: dict[str, Any],
    value: int,
    *,
    scene_index: int = 0,
    scene_total: int = 1,
    node: str | None = None,
) -> None:
    fraction = max(0.0, min(1.0, value / 100))
    progress = round(((scene_index + fraction) / scene_total) * 95)
    job.update(
        status="running",
        progress=max(int(job.get("progress", 0)), progress),
        current_node=node,
        updated_at=time.time(),
    )
    save_job(job)


def comfy_websocket_url() -> str:
    parts = urlsplit(COMFY)
    scheme = "wss" if parts.scheme == "https" else "ws"
    return urlunsplit((scheme, parts.netloc, "/ws", f"clientId={CLIENT_ID}", ""))


def connect_comfy_websocket():
    """Connect before queueing so the first execution event cannot be missed."""
    return websocket.create_connection(
        comfy_websocket_url(),
        timeout=2,
        enable_multithread=True,
    )


def wait_for_comfy_execution(
    socket: Any,
    prompt_id: str,
    on_progress,
) -> bool:
    deadline = time.monotonic() + TIMEOUT
    socket.settimeout(2)
    try:
        while time.monotonic() < deadline:
            try:
                message = socket.recv()
            except websocket.WebSocketTimeoutException:
                continue
            if not isinstance(message, str):
                continue
            try:
                payload = json.loads(message)
            except ValueError:
                continue
            data = payload.get("data") or {}
            if data.get("prompt_id") != prompt_id:
                continue
            event = payload.get("type")
            if event == "progress":
                maximum = max(1, int(data.get("max", 1)))
                value = round(100 * int(data.get("value", 0)) / maximum)
                on_progress(value, data.get("node"))
            elif event == "executing":
                if data.get("node") is None:
                    return True
                on_progress(0, data.get("node"))
            elif event == "execution_success":
                return True
            elif event == "execution_error":
                message = data.get("exception_message") or data.get("exception_type") or "Unknown execution error"
                raise RuntimeError(f"ComfyUI execution failed: {message}")
            elif event == "execution_interrupted":
                raise RuntimeError("ComfyUI generation was interrupted.")
        return False
    finally:
        try:
            socket.close()
        except Exception:
            pass


async def engine_status_payload() -> dict[str, Any]:
    configured = WORKFLOW_PATH.exists()
    if PREVIEW_ONLY:
        return {
            "online": False,
            "server_reachable": False,
            "api_accessible": False,
            "server": "cloud preview",
            "workflow_configured": configured,
            "devices": [],
            "reachable_endpoints": [],
            "ready_for_submission": False,
            "preview_only": True,
            "message": "Preview mode: storyboard planning is enabled, but video inference requires a compatible GPU host.",
        }

    result: dict[str, Any] = {
        "online": False,
        "server_reachable": False,
        "api_accessible": False,
        "server": COMFY,
        "workflow_configured": configured,
        "devices": [],
        "reachable_endpoints": [],
        "protected_endpoints": [],
        "ready_for_submission": False,
        "message": "ComfyUI did not respond. Start the local engine and refresh status.",
    }
    try:
        async with httpx.AsyncClient(timeout=5) as client:
            # Prefer the lightweight stats endpoint, then queue. Avoid fetching
            # the very large /object_info catalogue during a status refresh.
            for endpoint in ("/system_stats", "/queue"):
                try:
                    response = await client.get(f"{COMFY}{endpoint}")
                except httpx.HTTPError:
                    continue

                if response.status_code == 200:
                    result["server_reachable"] = True
                    result["api_accessible"] = True
                    result["reachable_endpoints"].append(endpoint)
                    if endpoint == "/system_stats":
                        try:
                            result["devices"] = response.json().get("devices", [])
                        except (ValueError, AttributeError):
                            result["devices"] = []
                    break
                if response.status_code in (401, 403):
                    result["server_reachable"] = True
                    result["protected_endpoints"].append(endpoint)

        result["online"] = result["server_reachable"]
        result["ready_for_submission"] = (
            result["server_reachable"]
            and result["api_accessible"]
            and configured
        )

        if result["ready_for_submission"]:
            result["message"] = "ComfyUI is reachable and a workflow is configured."
        elif result["server_reachable"] and not result["api_accessible"]:
            result["message"] = "ComfyUI is running, but its API endpoints are protected. The generation API cannot be used yet."
        elif result["server_reachable"] and not configured:
            result["message"] = "ComfyUI is running. The video workflow has not been configured yet."
        elif result["server_reachable"]:
            result["message"] = "ComfyUI is reachable. Configure a valid workflow to enable generation."
        return result
    except httpx.HTTPError:
        return result


@app.get("/api/health")
async def health() -> dict[str, Any]:
    return {
        "ok": True,
        "name": "Neural Studio",
        "version": app.version,
        "storage_ready": DATA.exists() and OUT.exists(),
        "preview_only": PREVIEW_ONLY,
    }


@app.get("/api/engine/status")
async def engine_status() -> dict[str, Any]:
    return await engine_status_payload()


@app.post("/api/engine/workflow/inspect")
async def inspect_workflow(body: WorkflowInspectRequest) -> dict[str, Any]:
    if not body.workflow or not all(
        isinstance(node, dict) and "class_type" in node
        for node in body.workflow.values()
    ):
        raise HTTPException(
            status_code=422,
            detail="Expected a ComfyUI API-format workflow, not regular canvas JSON.",
        )
    encoded = json.dumps(body.workflow)
    if len(encoded.encode("utf-8")) > MAX_WORKFLOW_BYTES:
        raise HTTPException(status_code=413, detail="Workflow JSON exceeds the 15 MB limit.")
    return infer_workflow_bindings(body.workflow)


@app.post("/api/engine/workflow")
async def import_workflow(body: WorkflowImport) -> dict[str, Any]:
    if PREVIEW_ONLY:
        raise HTTPException(status_code=403, detail="Workflow changes are disabled in phone preview mode.")
    bindings = body.bindings.model_dump(exclude_none=True)
    encoded = json.dumps(body.workflow)
    if len(encoded.encode("utf-8")) > MAX_WORKFLOW_BYTES:
        raise HTTPException(status_code=413, detail="Workflow JSON exceeds the 15 MB limit.")
    try:
        validate_workflow(body.workflow, bindings)
    except (ValueError, KeyError, TypeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    ENGINE.mkdir(parents=True, exist_ok=True)
    temporary = ENGINE / "comfy_workflow.json.tmp"
    temporary.write_text(
        json.dumps({"workflow": body.workflow, "bindings": bindings}, indent=2),
        encoding="utf-8",
    )
    temporary.replace(WORKFLOW_PATH)
    return {
        "saved": True,
        "node_count": len(body.workflow),
        "message": "Workflow mapping saved and validated.",
    }


@app.delete("/api/engine/workflow")
async def delete_workflow() -> dict[str, bool]:
    if PREVIEW_ONLY:
        raise HTTPException(status_code=403, detail="Workflow changes are disabled in phone preview mode.")
    WORKFLOW_PATH.unlink(missing_ok=True)
    return {"deleted": True}


@app.post("/api/storyboard")
async def storyboard(body: StoryboardRequest) -> dict[str, Any]:
    try:
        return build_storyboard(body.topic, body.style, body.duration)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/generate")
async def generate(body: GenerateRequest) -> dict[str, Any]:
    if PREVIEW_ONLY:
        raise HTTPException(status_code=403, detail="Video generation is disabled in phone preview mode.")
    saved = load_workflow()
    if not saved:
        raise HTTPException(status_code=409, detail="Configure a ComfyUI video workflow before generating.")
    workflow, bindings = saved
    seed = body.seed if body.seed is not None else secrets.randbelow(2**31 - 1)
    try:
        graph = apply_bindings(
            workflow,
            bindings,
            {
                "prompt": body.prompt.strip(),
                "negative_prompt": body.negative_prompt,
                "seed": seed,
                "width": body.width,
                "height": body.height,
                "frames": body.frames,
            },
        )
    except (ValueError, KeyError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    job = new_job("clip", seed, prompt=body.prompt, negative_prompt=body.negative_prompt)
    launch_job(job["job_id"], run_job(job["job_id"], graph))
    return public_job(job)


@app.post("/api/generate-story")
async def generate_story(body: GenerateStoryRequest) -> dict[str, Any]:
    if PREVIEW_ONLY:
        raise HTTPException(status_code=403, detail="Video generation is disabled in phone preview mode.")
    saved = load_workflow()
    if not saved:
        raise HTTPException(status_code=409, detail="Configure a ComfyUI video workflow before generating.")
    workflow, bindings = saved
    seed = body.seed if body.seed is not None else secrets.randbelow(2**31 - 1)
    graphs = []
    for index, scene in enumerate(body.scenes):
        scene_seed = (seed + index) % (2**63 - 1)
        scene_frames = calculate_scene_frames(scene.seconds, body.fps)
        try:
            graph = apply_bindings(
                workflow,
                bindings,
                {
                    "prompt": scene.prompt.strip(),
                    "negative_prompt": body.negative_prompt,
                    "seed": scene_seed,
                    "width": body.width,
                    "height": body.height,
                    "frames": scene_frames,
                },
            )
        except (ValueError, KeyError) as exc:
            raise HTTPException(
                status_code=422,
                detail=f"Scene {index + 1} ({scene.label}): {exc}",
            ) from exc
        graphs.append(graph)

    total_seconds = round(sum(scene.seconds for scene in body.scenes), 1)
    job = new_job(
        "story",
        seed,
        scene_total=len(body.scenes),
        scenes_completed=0,
        scene_labels=[scene.label for scene in body.scenes],
        target_duration_seconds=total_seconds,
        fps=body.fps,
    )
    launch_job(
        job["job_id"],
        run_story_job(job["job_id"], graphs, body.width, body.height, body.fps),
    )
    return public_job(job)


@app.get("/api/jobs")
async def list_jobs(limit: int = Query(default=20, ge=1, le=100)) -> dict[str, Any]:
    ordered = sorted(
        JOBS.values(),
        key=lambda item: float(item.get("updated_at", 0)),
        reverse=True,
    )
    return {"jobs": [public_job(job) for job in ordered[:limit]], "total": len(JOBS)}


async def run_job(job_id: str, graph: dict[str, Any]) -> None:
    job = JOBS[job_id]
    async with RUN_LOCK:
        job.update(status="running", progress=max(1, job.get("progress", 0)), updated_at=time.time())
        save_job(job)
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(30, read=60)) as client:
                video_ref = await submit_and_wait(
                    client, graph, job, scene_index=0, scene_total=1
                )
                output_path = await download_video(client, job, video_ref, "generated")
            job.update(
                status="completed",
                progress=100,
                video_url=f"/api/jobs/{job_id}/video",
                video_filename=output_path.name,
                updated_at=time.time(),
                current_node=None,
            )
            save_job(job)
        except Exception as exc:
            job.update(status="failed", error=str(exc)[:3000], updated_at=time.time())
            save_job(job)


async def run_story_job(
    job_id: str,
    graphs: list[dict[str, Any]],
    width: int,
    height: int,
    fps: int,
) -> None:
    job = JOBS[job_id]
    async with RUN_LOCK:
        job.update(status="running", progress=1, updated_at=time.time())
        save_job(job)
        try:
            if not shutil.which("ffmpeg"):
                raise RuntimeError("FFmpeg is required for story assembly. Install FFmpeg and add it to PATH.")

            scene_paths: list[Path] = []
            async with httpx.AsyncClient(timeout=httpx.Timeout(30, read=60)) as client:
                for index, graph in enumerate(graphs):
                    job.update(
                        current_scene=job["scene_labels"][index],
                        progress=round(index / len(graphs) * 90),
                        updated_at=time.time(),
                    )
                    save_job(job)
                    video_ref = await submit_and_wait(
                        client,
                        graph,
                        job,
                        scene_index=index,
                        scene_total=len(graphs),
                    )
                    path = await download_video(
                        client, job, video_ref, f"scene_{index + 1:02d}"
                    )
                    scene_paths.append(path)
                    job.update(
                        scenes_completed=index + 1,
                        progress=round((index + 1) / len(graphs) * 90),
                        current_node=None,
                        updated_at=time.time(),
                    )
                    save_job(job)

            final_path = OUT / job_id / "generated.mp4"
            await asyncio.to_thread(
                assemble_story, scene_paths, final_path, width, height, fps
            )
            job.update(
                status="completed",
                progress=100,
                video_url=f"/api/jobs/{job_id}/video",
                video_filename=final_path.name,
                current_scene=None,
                current_node=None,
                audio_included=False,
                updated_at=time.time(),
            )
            save_job(job)
        except Exception as exc:
            job.update(status="failed", error=str(exc)[:3000], updated_at=time.time())
            save_job(job)


async def submit_and_wait(
    client: httpx.AsyncClient,
    graph: dict[str, Any],
    job: dict[str, Any],
    *,
    scene_index: int,
    scene_total: int,
) -> dict[str, str]:
    """Submit a graph, monitor progress over WebSocket, then read saved output history."""
    prompt_id = uuid.uuid4().hex
    socket = None
    try:
        socket = await asyncio.to_thread(connect_comfy_websocket)
    except Exception:
        # Some local installations restrict WebSockets. HTTP history remains a fallback.
        socket = None

    try:
        response = await client.post(
            f"{COMFY}/prompt",
            json={
                "prompt": graph,
                "client_id": CLIENT_ID,
                "prompt_id": prompt_id,
            },
        )
        if response.is_error:
            try:
                detail = response.json()
            except ValueError:
                detail = response.text[:1500]
            raise RuntimeError(f"ComfyUI rejected the workflow: {detail}")

        submitted = response.json()
        if submitted.get("error") or not submitted.get("prompt_id"):
            raise RuntimeError(
                f"ComfyUI could not queue this workflow: {submitted.get('error') or submitted}"
            )
        prompt_id = submitted["prompt_id"]

        if socket is not None:
            last_saved = 0.0

            def progress_callback(value: int, node: str | None) -> None:
                nonlocal last_saved
                fraction = max(0.0, min(1.0, value / 100))
                overall = round(((scene_index + fraction) / scene_total) * 95)
                job.update(
                    status="running",
                    progress=max(int(job.get("progress", 0)), overall),
                    current_node=str(node) if node is not None else None,
                    updated_at=time.time(),
                )
                if time.monotonic() - last_saved >= 1:
                    save_job(job)
                    last_saved = time.monotonic()

            try:
                completed = await asyncio.to_thread(
                    wait_for_comfy_execution,
                    socket,
                    prompt_id,
                    progress_callback,
                )
                socket = None  # wait_for_comfy_execution closes it.
                if completed:
                    reference = await fetch_video_from_history(client, prompt_id, wait_seconds=12)
                    if reference:
                        return reference
            except RuntimeError:
                raise
            except Exception:
                # Fall through to HTTP history polling if the socket drops.
                pass

        deadline = time.monotonic() + TIMEOUT
        while time.monotonic() < deadline:
            await asyncio.sleep(2)
            history_response = await client.get(f"{COMFY}/history/{prompt_id}")
            history_response.raise_for_status()
            item = history_response.json().get(prompt_id)
            if not item:
                continue
            video_ref = find_video_reference(item)
            status = item.get("status") or {}
            if video_ref:
                return video_ref
            if str(status.get("status_str", "")).lower() in {"error", "failed"}:
                messages = status.get("messages", [])
                raise RuntimeError(f"ComfyUI execution failed: {messages[-3:]}")
        raise TimeoutError(f"ComfyUI did not return a saved video within {TIMEOUT} seconds.")
    finally:
        if socket is not None:
            try:
                socket.close()
            except Exception:
                pass


async def fetch_video_from_history(
    client: httpx.AsyncClient,
    prompt_id: str,
    *,
    wait_seconds: int,
) -> dict[str, str] | None:
    deadline = time.monotonic() + wait_seconds
    while time.monotonic() < deadline:
        response = await client.get(f"{COMFY}/history/{prompt_id}")
        response.raise_for_status()
        item = response.json().get(prompt_id)
        if item:
            reference = find_video_reference(item)
            if reference:
                return reference
            status = item.get("status") or {}
            if str(status.get("status_str", "")).lower() in {"error", "failed"}:
                raise RuntimeError(f"ComfyUI execution failed: {status.get('messages', [])[-3:]}")
        await asyncio.sleep(1)
    return None


async def download_video(
    client: httpx.AsyncClient,
    job: dict[str, Any],
    ref: dict[str, str],
    output_name: str,
) -> Path:
    suffix = Path(ref["filename"]).suffix.lower()
    if suffix not in {".mp4", ".webm", ".mov", ".mkv"}:
        raise RuntimeError(
            f"Workflow output is {suffix or 'unknown'}, not a supported video format."
        )
    path = OUT / job["job_id"] / f"{output_name}{suffix}"
    path.parent.mkdir(parents=True, exist_ok=True)
    total = 0
    try:
        async with client.stream(
            "GET",
            f"{COMFY}/view",
            params={
                "filename": ref["filename"],
                "subfolder": ref["subfolder"],
                "type": ref["type"],
            },
        ) as response:
            response.raise_for_status()
            with path.open("wb") as handle:
                async for chunk in response.aiter_bytes(1024 * 1024):
                    total += len(chunk)
                    if total > MAX_VIDEO_BYTES:
                        raise RuntimeError("Generated video exceeded the 2 GB output limit.")
                    handle.write(chunk)
    except Exception:
        path.unlink(missing_ok=True)
        raise
    if total == 0:
        path.unlink(missing_ok=True)
        raise RuntimeError("ComfyUI returned an empty video file.")
    return path


def assemble_story(
    scene_paths: list[Path],
    final_path: Path,
    width: int,
    height: int,
    fps: int,
) -> None:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("FFmpeg executable was not found.")
    if not scene_paths:
        raise RuntimeError("No scene clips were generated.")

    arguments = [ffmpeg, "-y"]
    for path in scene_paths:
        arguments.extend(["-i", str(path)])

    filters = []
    labels = []
    for index in range(len(scene_paths)):
        label = f"v{index}"
        filters.append(
            f"[{index}:v]scale={width}:{height}:force_original_aspect_ratio=decrease,"
            f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,"
            f"setsar=1,setpts=PTS-STARTPTS,fps={fps},format=yuv420p[{label}]"
        )
        labels.append(f"[{label}]")
    filters.append("".join(labels) + f"concat=n={len(scene_paths)}:v=1:a=0[outv]")

    final_path.parent.mkdir(parents=True, exist_ok=True)
    arguments.extend([
        "-filter_complex", ";".join(filters),
        "-map", "[outv]",
        "-an",
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-crf", "21",
        "-movflags", "+faststart",
        str(final_path),
    ])
    result = subprocess.run(
        arguments,
        capture_output=True,
        text=True,
        timeout=3600,
        check=False,
    )
    if result.returncode or not final_path.exists() or final_path.stat().st_size == 0:
        raise RuntimeError(
            "FFmpeg could not assemble the scene clips: " + result.stderr[-2500:]
        )


@app.get("/api/jobs/{job_id}")
async def get_job(job_id: str) -> dict[str, Any]:
    validate_job_id(job_id)
    job = JOBS.get(job_id)
    if job is None:
        metadata = OUT / job_id / "job.json"
        if not metadata.is_file():
            raise HTTPException(status_code=404, detail="Generation job not found.")
        try:
            job = json.loads(metadata.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise HTTPException(status_code=500, detail="Saved job metadata is unreadable.") from exc
    return public_job(job)


@app.get("/api/jobs/{job_id}/video")
async def get_video(job_id: str):
    validate_job_id(job_id)
    folder = OUT / job_id
    files = [
        path for path in folder.glob("generated.*")
        if path.suffix.lower() in {".mp4", ".webm", ".mov", ".mkv"} and path.is_file()
    ]
    if not files:
        raise HTTPException(status_code=404, detail="Generated video is not available.")
    video = files[0]
    return FileResponse(
        video,
        media_type=mimetypes.guess_type(video.name)[0] or "application/octet-stream",
        filename=video.name,
    )
