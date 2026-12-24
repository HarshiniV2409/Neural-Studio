from __future__ import annotations

import gc
import shutil
import subprocess
import threading
from pathlib import Path
from typing import Any

from engine_manager import MODEL_CATALOG, compatibility_report, get_model_status

_pipeline = None
_pipeline_lock = threading.Lock()


def _load_pipeline(model_id: str = "cogvideox-2b"):
    global _pipeline
    if model_id not in MODEL_CATALOG:
        raise ValueError(f"Unknown model: {model_id}")
    status = get_model_status(model_id)
    if not status["installed"]:
        raise RuntimeError("The selected video model is not installed.")
    report = compatibility_report(model_id)
    if not report["runtime_ready"]:
        raise RuntimeError("The local video engine is not compatible: " + " ".join(report["reasons"]))
    accelerator = report["hardware"]["accelerator"]
    if accelerator["backend"] not in {"CUDA", "ROCm"}:
        raise RuntimeError("CogVideoX requires a supported CUDA or ROCm PyTorch device.")

    try:
        import torch
        from diffusers import CogVideoXPipeline
    except ImportError as exc:
        raise RuntimeError(
            "The direct video runtime dependencies are missing. Run Neural Studio engine setup first."
        ) from exc

    pipeline = CogVideoXPipeline.from_pretrained(
        status["local_path"],
        torch_dtype=torch.float16,
        local_files_only=True,
    )
    pipeline.enable_sequential_cpu_offload()
    if hasattr(pipeline, "vae"):
        if hasattr(pipeline.vae, "enable_slicing"):
            pipeline.vae.enable_slicing()
        if hasattr(pipeline.vae, "enable_tiling"):
            pipeline.vae.enable_tiling()
    return pipeline


def _get_pipeline(model_id: str):
    global _pipeline
    if _pipeline is None:
        _pipeline = _load_pipeline(model_id)
    return _pipeline


def unload_pipeline() -> None:
    global _pipeline
    with _pipeline_lock:
        if _pipeline is not None:
            del _pipeline
            _pipeline = None
        try:
            import torch
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
        except Exception:
            pass
        gc.collect()


def _ffmpeg_executable() -> str:
    try:
        import imageio_ffmpeg

        executable = imageio_ffmpeg.get_ffmpeg_exe()
        if executable and Path(executable).is_file():
            return executable
    except Exception:
        pass
    executable = shutil.which("ffmpeg")
    if not executable:
        raise RuntimeError("FFmpeg is unavailable. Install the video engine dependencies or install FFmpeg.")
    return executable


def render_clip(
    *,
    prompt: str,
    output_path: Path,
    negative_prompt: str = "low quality, flicker, distortion, text, watermark",
    width: int = 720,
    height: int = 480,
    num_frames: int = 48,
    steps: int = 30,
    guidance_scale: float = 6.0,
    seed: int | None = None,
    fps: int = 8,
    on_progress=None,
) -> dict[str, Any]:
    """Generate a real clip directly with Diffusers. No ComfyUI server or workflow JSON."""
    if not prompt.strip():
        raise ValueError("A non-empty prompt is required.")
    if num_frames < 8 or num_frames > 48 or num_frames % 4 != 0:
        raise ValueError("CogVideoX input frame count must be 8..48 and divisible by 4; the output contains one extra frame.")
    if (width, height) != (720, 480):
        raise ValueError("CogVideoX 2B requires native 720×480 landscape input. Portrait conversion is handled automatically after generation.")
    if steps < 10 or steps > 50:
        raise ValueError("Inference steps must be between 10 and 50.")
    if fps != 8:
        raise ValueError("This model uses its native 8 FPS output rate.")

    import torch
    from diffusers.utils import export_to_video

    with _pipeline_lock:
        pipe = _get_pipeline("cogvideox-2b")
        generator = torch.Generator(device="cuda").manual_seed(seed) if seed is not None else None

        callback = None
        if on_progress is not None:
            def callback(pipe_obj, step_index, timestep, callback_kwargs):
                on_progress(step_index + 1, steps)
                return callback_kwargs

        result = pipe(
            prompt=prompt,
            negative_prompt=negative_prompt,
            height=height,
            width=width,
            num_frames=num_frames,
            num_inference_steps=steps,
            guidance_scale=guidance_scale,
            generator=generator,
            callback_on_step_end=callback,
            callback_on_step_end_tensor_inputs=["latents"],
        )
        frames = result.frames[0]
        output_path.parent.mkdir(parents=True, exist_ok=True)
        landscape_path = output_path.with_name(output_path.stem + ".landscape.tmp.mp4")
        try:
            export_to_video(frames, str(landscape_path), fps=fps)
            ffmpeg = _ffmpeg_executable()
            crop_width = 270  # Center 9:16 crop from the native 720x480 frame.
            command = [
                ffmpeg, "-y", "-i", str(landscape_path),
                "-vf", f"crop={crop_width}:480:(iw-{crop_width})/2:0,scale=720:1280:flags=lanczos,setsar=1",
                "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(output_path),
            ]
            completed = subprocess.run(
                command, capture_output=True, text=True, timeout=1800, check=False
            )
            if completed.returncode != 0 or not output_path.is_file() or output_path.stat().st_size == 0:
                raise RuntimeError("Could not convert the native model output into a vertical MP4: " + completed.stderr[-2000:])
        finally:
            landscape_path.unlink(missing_ok=True)

        return {
            "path": str(output_path),
            "frame_count": len(frames),
            "fps": fps,
            "duration_seconds": round(len(frames) / fps, 2),
            "width": 720,
            "height": 1280,
            "source_width": width,
            "source_height": height,
            "portrait_conversion": "center_crop_9_16",
        }


async def render_clip_async(**kwargs: Any) -> dict[str, Any]:
    import asyncio
    return await asyncio.to_thread(render_clip, **kwargs)
