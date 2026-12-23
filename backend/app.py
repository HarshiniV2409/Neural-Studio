from __future__ import annotations

import asyncio
import json
import mimetypes
import os
import secrets
import time
import uuid
from pathlib import Path
from typing import Any

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from workflow_adapter import apply_bindings, find_video_reference, validate_workflow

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
JOBS: dict[str, dict[str, Any]] = {}
RUN_LOCK = asyncio.Lock()

app = FastAPI(title="Neural Studio Local API", version="0.2.1")
origins = [v.strip() for v in os.getenv(
    "CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
).split(",") if v.strip()]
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


class GenerateRequest(BaseModel):
    prompt: str = Field(min_length=3, max_length=4000)
    negative_prompt: str = Field(default="low quality, flicker, distortion, text, watermark", max_length=2000)
    seed: int | None = Field(default=None, ge=0, le=2**63 - 1)
    width: int = Field(default=480, ge=256, le=1920)
    height: int = Field(default=832, ge=256, le=1920)
    frames: int = Field(default=49, ge=9, le=241)


def load_workflow():
    if not WORKFLOW_PATH.exists():
        return None
    data = json.loads(WORKFLOW_PATH.read_text(encoding="utf-8"))
    return data["workflow"], data["bindings"]


def save_job(job: dict[str, Any]) -> None:
    folder = OUT / job["job_id"]
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "job.json").write_text(json.dumps(job, indent=2), encoding="utf-8")


def public_job(job: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in job.items() if k not in {"prompt", "negative_prompt"}}


def validate_job_id(job_id: str) -> None:
    if len(job_id) != 12 or any(c not in "0123456789abcdef" for c in job_id):
        raise HTTPException(status_code=400, detail="Invalid job ID.")


@app.get("/api/health")
async def health():
    return {"ok": True, "name": "Neural Studio", "version": app.version}


@app.get("/api/engine/status")
async def engine_status():
    configured = WORKFLOW_PATH.exists()
    try:
        async with httpx.AsyncClient(timeout=5) as client:
            response = await client.get(f"{COMFY}/system_stats")
            response.raise_for_status()
            stats = response.json()
        return {
            "online": True,
            "server": COMFY,
            "workflow_configured": configured,
            "devices": stats.get("devices", []),
            "ready_for_submission": configured,
            "message": "ComfyUI is reachable. Workflow validation and model checks happen at job submission."
            if configured else "ComfyUI is reachable. Import an API workflow to enable generation.",
        }
    except (httpx.HTTPError, ValueError):
        return {
            "online": False, "server": COMFY, "workflow_configured": configured,
            "devices": [], "ready_for_submission": False,
            "message": "ComfyUI is not reachable. Start the local server and refresh.",
        }


@app.post("/api/engine/workflow")
async def import_workflow(body: WorkflowImport):
    bindings = body.bindings.model_dump(exclude_none=True)
    try:
        validate_workflow(body.workflow, bindings)
    except (ValueError, KeyError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    ENGINE.mkdir(parents=True, exist_ok=True)
    WORKFLOW_PATH.write_text(
        json.dumps({"workflow": body.workflow, "bindings": bindings}, indent=2),
        encoding="utf-8",
    )
    return {"saved": True, "node_count": len(body.workflow)}


@app.delete("/api/engine/workflow")
async def delete_workflow():
    WORKFLOW_PATH.unlink(missing_ok=True)
    return {"deleted": True}


@app.post("/api/generate")
async def generate(body: GenerateRequest):
    saved = load_workflow()
    if not saved:
        raise HTTPException(status_code=409, detail="Import a ComfyUI API workflow first.")
    workflow, bindings = saved
    seed = body.seed if body.seed is not None else secrets.randbelow(2**31 - 1)
    try:
        graph = apply_bindings(workflow, bindings, {
            "prompt": body.prompt.strip(),
            "negative_prompt": body.negative_prompt,
            "seed": seed,
            "width": body.width,
            "height": body.height,
            "frames": body.frames,
        })
    except (ValueError, KeyError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    job_id = uuid.uuid4().hex[:12]
    job = {
        "job_id": job_id, "status": "queued", "progress": 0,
        "created_at": time.time(), "updated_at": time.time(),
        "seed": seed, "prompt": body.prompt, "negative_prompt": body.negative_prompt,
        "video_url": None, "error": None,
    }
    JOBS[job_id] = job
    save_job(job)
    asyncio.create_task(run_job(job_id, graph))
    return public_job(job)


async def run_job(job_id: str, graph: dict[str, Any]):
    job = JOBS[job_id]
    async with RUN_LOCK:
        job["status"] = "running"
        job["updated_at"] = time.time()
        save_job(job)
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(30, read=60)) as client:
                response = await client.post(
                    f"{COMFY}/prompt", json={"prompt": graph, "client_id": CLIENT_ID}
                )
                if response.is_error:
                    try:
                        detail = response.json()
                    except ValueError:
                        detail = response.text[:1500]
                    raise RuntimeError(f"ComfyUI rejected workflow: {detail}")
                submitted = response.json()
                prompt_id = submitted.get("prompt_id")
                if not prompt_id:
                    raise RuntimeError(f"ComfyUI did not return a prompt_id: {submitted}")
                job["comfy_prompt_id"] = prompt_id
                job["queue_position"] = submitted.get("number")
                save_job(job)

                deadline = time.monotonic() + TIMEOUT
                while time.monotonic() < deadline:
                    await asyncio.sleep(2)
                    history_response = await client.get(f"{COMFY}/history/{prompt_id}")
                    history_response.raise_for_status()
                    history = history_response.json()
                    item = history.get(prompt_id)
                    if not item:
                        continue
                    video_ref = find_video_reference(item)
                    status = item.get("status") or {}
                    if video_ref:
                        await download_video(client, job, video_ref)
                        job.update(status="completed", progress=100, updated_at=time.time())
                        save_job(job)
                        return
                    if str(status.get("status_str", "")).lower() in {"error", "failed"}:
                        raise RuntimeError(f"ComfyUI execution failed: {status.get('messages', [])[-3:]}")
                raise TimeoutError(f"No video output received within {TIMEOUT} seconds.")
        except Exception as exc:
            job.update(status="failed", error=str(exc)[:3000], updated_at=time.time())
            save_job(job)


async def download_video(client: httpx.AsyncClient, job: dict[str, Any], ref: dict[str, str]):
    path = OUT / job["job_id"] / f"generated{Path(ref['filename']).suffix.lower()}"
    path.parent.mkdir(parents=True, exist_ok=True)
    suffix = path.suffix
    if suffix not in {".mp4", ".webm", ".mov", ".mkv"}:
        raise RuntimeError(f"Workflow output is {suffix or 'unknown'}, not a supported video format.")
    total = 0
    try:
        async with client.stream(
            "GET",
            f"{COMFY}/view",
            params={"filename": ref["filename"], "subfolder": ref["subfolder"], "type": ref["type"]},
        ) as response:
            response.raise_for_status()
            with path.open("wb") as handle:
                async for chunk in response.aiter_bytes(1024 * 1024):
                    total += len(chunk)
                    if total > 2 * 1024 * 1024 * 1024:
                        raise RuntimeError("Generated video exceeded the 2 GB output limit.")
                    handle.write(chunk)
    except Exception:
        path.unlink(missing_ok=True)
        raise
    if total == 0:
        path.unlink(missing_ok=True)
        raise RuntimeError("ComfyUI returned an empty video file.")
    job.update(video_url=f"/api/jobs/{job['job_id']}/video", video_filename=path.name)


@app.get("/api/jobs/{job_id}")
async def get_job(job_id: str):
    validate_job_id(job_id)
    job = JOBS.get(job_id)
    if job is None:
        file = OUT / job_id / "job.json"
        if not file.exists():
            raise HTTPException(status_code=404, detail="Generation job not found.")
        job = json.loads(file.read_text(encoding="utf-8"))
    return public_job(job)


@app.get("/api/jobs/{job_id}/video")
async def get_video(job_id: str):
    validate_job_id(job_id)
    files = [p for p in (OUT / job_id).glob("generated.*")
             if p.suffix.lower() in {".mp4", ".webm", ".mov", ".mkv"}]
    if not files:
        raise HTTPException(status_code=404, detail="Generated video is not available.")
    video = files[0]
    return FileResponse(
        video,
        media_type=mimetypes.guess_type(video.name)[0] or "application/octet-stream",
        filename=video.name,
    )
