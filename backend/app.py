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
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from direct_engine import render_clip_async
from engine_manager import (
    DATA,
    MODEL_CATALOG,
    compatibility_report,
    detect_hardware,
    get_engine_state,
    get_model_status,
    start_engine_setup,
)
from storyboard import build_storyboard

OUT = DATA / "outputs"
OUT.mkdir(parents=True, exist_ok=True)

PREVIEW_ONLY = os.getenv("NEURAL_STUDIO_PREVIEW_ONLY", "").lower() in {"1", "true", "yes"}
MAX_VIDEO_BYTES = 2 * 1024 * 1024 * 1024
MODEL_ID = "cogvideox-2b"
MODEL_FPS = 8
MAX_MODEL_FRAMES = 48
TERMINAL_STATES = {"completed", "failed", "interrupted"}
JOBS: dict[str, dict[str, Any]] = {}
TASKS: dict[str, asyncio.Task] = {}
RUN_LOCK = asyncio.Lock()

@asynccontextmanager
async def lifespan(_app: FastAPI):
    restore_jobs()
    yield


app = FastAPI(
    title="Neural Studio Local API",
    version="0.4.1",
    description="Direct local video generation using an app-managed Diffusers engine.",
    lifespan=lifespan,
)
origins = [
    item.strip()
    for item in os.getenv(
        "CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
    ).split(",")
    if item.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


class GenerateRequest(BaseModel):
    prompt: str = Field(min_length=3, max_length=4000)
    negative_prompt: str = Field(
        default="low quality, flicker, distortion, text, watermark",
        max_length=2000,
    )
    seed: int | None = Field(default=None, ge=0, le=2**63 - 1)
    width: int = Field(default=720, ge=720, le=720)
    height: int = Field(default=480, ge=480, le=480)
    frames: int = Field(default=48, ge=8, le=48)
    steps: int = Field(default=30, ge=10, le=50)


class StoryboardRequest(BaseModel):
    topic: str = Field(min_length=3, max_length=500)
    style: str = Field(default="3d_story", min_length=1, max_length=40)
    duration: int = Field(default=30, ge=15, le=30)


class StoryScene(BaseModel):
    label: str = Field(min_length=1, max_length=80)
    prompt: str = Field(min_length=3, max_length=4000)
    seconds: float = Field(default=6, ge=1.0, le=6.125)


class GenerateStoryRequest(BaseModel):
    scenes: list[StoryScene] = Field(min_length=2, max_length=10)
    negative_prompt: str = Field(
        default="low quality, flicker, distortion, text, watermark",
        max_length=2000,
    )
    seed: int | None = Field(default=None, ge=0, le=2**63 - 1)
    width: int = Field(default=480, ge=256, le=1024)
    height: int = Field(default=720, ge=256, le=1024)
    steps: int = Field(default=30, ge=10, le=50)


def is_valid_job_id(job_id: str) -> bool:
    return len(job_id) == 32 and all(char in "0123456789abcdef" for char in job_id)


def validate_job_id(job_id: str) -> None:
    if not is_valid_job_id(job_id):
        raise HTTPException(status_code=400, detail="Invalid job ID.")


def public_job(job: dict[str, Any]) -> dict[str, Any]:
    return {
        key: value
        for key, value in job.items()
        if key not in {"prompt", "negative_prompt"}
    }


def save_job(job: dict[str, Any]) -> None:
    folder = OUT / job["job_id"]
    folder.mkdir(parents=True, exist_ok=True)
    destination = folder / "job.json"
    temporary = folder / "job.json.tmp"
    temporary.write_text(json.dumps(job, indent=2), encoding="utf-8")
    temporary.replace(destination)


def restore_jobs() -> None:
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
                    error="Neural Studio restarted before this job finished. Submit it again.",
                    updated_at=time.time(),
                )
                save_job(job)
            JOBS[job_id] = job
        except (OSError, ValueError, TypeError):
            continue


def require_generation_ready() -> None:
    if PREVIEW_ONLY:
        raise HTTPException(
            status_code=403,
            detail="Video generation is disabled in browser preview mode.",
        )
    report = compatibility_report(MODEL_ID)
    if not report["compatible"]:
        raise HTTPException(
            status_code=409,
            detail={
                "message": "This computer does not meet the video model's compatibility requirements.",
                "reasons": report["reasons"],
                "hardware": report["hardware"],
            },
        )
    if not report["runtime_ready"]:
        raise HTTPException(
            status_code=409,
            detail="The Neural Studio video runtime is not installed. Set up the engine first.",
        )
    if not get_model_status(MODEL_ID)["installed"]:
        raise HTTPException(
            status_code=409,
            detail="The Neural Studio video model is not installed. Set up the engine first.",
        )


def new_job(kind: str, seed: int, **extra: Any) -> dict[str, Any]:
    job = {
        "job_id": uuid.uuid4().hex,
        "kind": kind,
        "status": "queued",
        "progress": 0,
        "created_at": time.time(),
        "updated_at": time.time(),
        "seed": seed,
        "current_scene": None,
        "current_step": None,
        "total_steps": None,
        "video_url": None,
        "error": None,
        "model_id": MODEL_ID,
        **extra,
    }
    JOBS[job["job_id"]] = job
    save_job(job)
    return job


def launch_job(job_id: str, coroutine: Any) -> None:
    task = asyncio.create_task(coroutine)
    TASKS[job_id] = task

    def clear_task(_task: asyncio.Task) -> None:
        TASKS.pop(job_id, None)

    task.add_done_callback(clear_task)


def model_frame_count(seconds: float) -> int:
    requested = round(seconds * MODEL_FPS)
    requested = max(8, min(MAX_MODEL_FRAMES, requested))
    valid_counts = range(8, MAX_MODEL_FRAMES + 1, 4)
    return min(valid_counts, key=lambda value: abs(value - requested))


def ffmpeg_executable() -> str:
    """Use the FFmpeg binary bundled with imageio where possible."""
    try:
        import imageio_ffmpeg

        executable = imageio_ffmpeg.get_ffmpeg_exe()
        if executable and Path(executable).is_file():
            return executable
    except Exception:
        pass
    executable = shutil.which("ffmpeg")
    if not executable:
        raise RuntimeError(
            "FFmpeg is unavailable. Install the Neural Studio video dependencies or install FFmpeg."
        )
    return executable


def validate_dimensions(width: int, height: int) -> None:
    if (width, height) != (720, 480):
        raise HTTPException(
            status_code=422,
            detail="CogVideoX 2B requires native 720×480 landscape input. Neural Studio converts each result to vertical 9:16 automatically.",
        )


@app.get("/api/health")
async def health() -> dict[str, Any]:
    return {
        "ok": True,
        "name": "Neural Studio",
        "version": app.version,
        "preview_only": PREVIEW_ONLY,
        "storage_ready": OUT.exists(),
    }


@app.get("/api/engine/status")
async def engine_status() -> dict[str, Any]:
    if PREVIEW_ONLY:
        return {
            "mode": "browser-preview",
            "preview_only": True,
            "ready_for_generation": False,
            "message": "Storyboard preview is available. Local video inference requires a compatible GPU computer.",
            "model": get_model_status(MODEL_ID),
            "compatibility": compatibility_report(MODEL_ID),
        }
    return get_engine_state()


@app.get("/api/engine/diagnostics")
async def engine_diagnostics() -> dict[str, Any]:
    return {
        "hardware": detect_hardware(),
        "compatibility": compatibility_report(MODEL_ID),
        "engine": get_engine_state(),
    }


@app.get("/api/models")
async def list_models() -> dict[str, Any]:
    models = []
    for model_id in MODEL_CATALOG:
        models.append(get_model_status(model_id))
    return {"models": models}


@app.get("/api/models/{model_id}")
async def model_status(model_id: str) -> dict[str, Any]:
    try:
        return get_model_status(model_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/api/engine/setup")
async def setup_engine() -> dict[str, Any]:
    if PREVIEW_ONLY:
        raise HTTPException(
            status_code=403,
            detail="Engine installation is disabled in browser preview mode.",
        )
    try:
        result = await start_engine_setup()
        return result
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/api/storyboard")
async def storyboard(body: StoryboardRequest) -> dict[str, Any]:
    try:
        return build_storyboard(body.topic, body.style, body.duration)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/generate")
async def generate(body: GenerateRequest) -> dict[str, Any]:
    require_generation_ready()
    validate_dimensions(body.width, body.height)
    if body.frames % 4 != 0:
        raise HTTPException(
            status_code=422,
            detail="CogVideoX expects the input frame count to be divisible by 4; the output contains one additional frame.",
        )

    seed = body.seed if body.seed is not None else secrets.randbelow(2**31 - 1)
    job = new_job("clip", seed, prompt=body.prompt, negative_prompt=body.negative_prompt)
    launch_job(job["job_id"], run_clip_job(job["job_id"], body))
    return public_job(job)


@app.post("/api/generate-story")
async def generate_story(body: GenerateStoryRequest) -> dict[str, Any]:
    require_generation_ready()
    validate_dimensions(body.width, body.height)
    seed = body.seed if body.seed is not None else secrets.randbelow(2**31 - 1)
    scenes = [scene.model_dump() for scene in body.scenes]
    target_duration = round(sum(scene["seconds"] for scene in scenes), 2)
    maximum_output = len(scenes) * (MAX_MODEL_FRAMES / MODEL_FPS)
    if target_duration > maximum_output:
        raise HTTPException(
            status_code=422,
            detail=f"This model can generate at most {maximum_output:.1f} seconds for {len(scenes)} scenes in this release.",
        )
    job = new_job(
        "story",
        seed,
        prompt=body.scenes[0].prompt,
        negative_prompt=body.negative_prompt,
        scene_total=len(scenes),
        scenes_completed=0,
        scene_labels=[scene["label"] for scene in scenes],
        target_duration_seconds=target_duration,
        output_fps=MODEL_FPS,
        steps=body.steps,
    )
    launch_job(
        job["job_id"],
        run_story_job(
            job["job_id"],
            scenes,
            body.width,
            body.height,
            body.negative_prompt,
            body.steps,
            seed,
        ),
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


async def run_clip_job(job_id: str, body: GenerateRequest) -> None:
    job = JOBS[job_id]
    async with RUN_LOCK:
        job.update(status="running", progress=1, updated_at=time.time(), total_steps=body.steps)
        save_job(job)
        try:
            output = OUT / job_id / "generated.mp4"

            def progress(step: int, total: int) -> None:
                job.update(
                    progress=max(int(job.get("progress", 0)), round(step / total * 95)),
                    current_step=step,
                    total_steps=total,
                    updated_at=time.time(),
                )
                save_job(job)

            result = await render_clip_async(
                prompt=body.prompt,
                output_path=output,
                negative_prompt=body.negative_prompt,
                width=body.width,
                height=body.height,
                num_frames=body.frames,
                steps=body.steps,
                guidance_scale=6.0,
                seed=job["seed"],
                fps=MODEL_FPS,
                on_progress=progress,
            )
            job.update(
                status="completed",
                progress=100,
                video_url=f"/api/jobs/{job_id}/video",
                video_filename=output.name,
                generated_duration_seconds=result["duration_seconds"],
                output_fps=MODEL_FPS,
                current_step=None,
                updated_at=time.time(),
            )
            save_job(job)
        except Exception as exc:
            job.update(status="failed", error=str(exc)[:3000], updated_at=time.time())
            save_job(job)


async def run_story_job(
    job_id: str,
    scenes: list[dict[str, Any]],
    width: int,
    height: int,
    negative_prompt: str,
    steps: int,
    base_seed: int,
) -> None:
    job = JOBS[job_id]
    async with RUN_LOCK:
        job.update(status="running", progress=1, updated_at=time.time())
        save_job(job)
        try:
            ffmpeg_executable()  # Fail before spending time rendering if FFmpeg is unavailable.

            scene_paths: list[Path] = []
            for index, scene in enumerate(scenes):
                job.update(
                    current_scene=scene["label"],
                    scenes_completed=index,
                    current_step=0,
                    total_steps=steps,
                    updated_at=time.time(),
                )
                save_job(job)

                def progress(step: int, total: int, scene_index: int = index) -> None:
                    fraction = max(0.0, min(1.0, step / max(total, 1)))
                    value = round(((scene_index + fraction) / len(scenes)) * 95)
                    job.update(
                        progress=max(int(job.get("progress", 0)), value),
                        current_step=step,
                        total_steps=total,
                        updated_at=time.time(),
                    )
                    save_job(job)

                output = OUT / job_id / f"scene_{index + 1:02d}.mp4"
                await render_clip_async(
                    prompt=scene["prompt"],
                    output_path=output,
                    negative_prompt=negative_prompt,
                    width=width,
                    height=height,
                    num_frames=model_frame_count(float(scene["seconds"])),
                    steps=steps,
                    guidance_scale=6.0,
                    seed=(base_seed + index) % (2**63 - 1),
                    fps=MODEL_FPS,
                    on_progress=progress,
                )
                scene_paths.append(output)
                job.update(
                    scenes_completed=index + 1,
                    progress=max(
                        int(job.get("progress", 0)),
                        round((index + 1) / len(scenes) * 95),
                    ),
                    current_step=None,
                    updated_at=time.time(),
                )
                save_job(job)

            final_path = OUT / job_id / "generated.mp4"
            await asyncio.to_thread(
                assemble_story, scene_paths, final_path, width, height, MODEL_FPS
            )
            job.update(
                status="completed",
                progress=100,
                video_url=f"/api/jobs/{job_id}/video",
                video_filename=final_path.name,
                generated_duration_seconds=round(
                    sum(model_frame_count(float(scene["seconds"])) + 1 for scene in scenes)
                    / MODEL_FPS,
                    2,
                ),
                current_scene=None,
                current_step=None,
                audio_included=False,
                updated_at=time.time(),
            )
            save_job(job)
        except Exception as exc:
            job.update(status="failed", error=str(exc)[:3000], updated_at=time.time())
            save_job(job)


def assemble_story(
    scene_paths: list[Path],
    final_path: Path,
    width: int,
    height: int,
    fps: int,
) -> None:
    ffmpeg = ffmpeg_executable()
    if not scene_paths:
        raise RuntimeError("No generated scenes are available to assemble.")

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
        raise RuntimeError("FFmpeg could not assemble the story: " + result.stderr[-2500:])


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
    video = OUT / job_id / "generated.mp4"
    if not video.is_file():
        raise HTTPException(status_code=404, detail="Generated video is not available.")
    if video.stat().st_size > MAX_VIDEO_BYTES:
        raise HTTPException(status_code=413, detail="Generated video exceeds the 2 GB output limit.")
    return FileResponse(
        video,
        media_type=mimetypes.guess_type(video.name)[0] or "video/mp4",
        filename=video.name,
    )
