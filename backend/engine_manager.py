from __future__ import annotations

import asyncio
import json
import os
import platform
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

from huggingface_hub import snapshot_download

ROOT = Path(__file__).resolve().parent
DATA = Path(os.getenv("NEURAL_STUDIO_DATA_DIR", str(ROOT / "data"))).expanduser()
ENGINE_DIR = DATA / "engine"
MODELS_DIR = DATA / "models"
STATE_FILE = ENGINE_DIR / "model_installation.json"

MODEL_CATALOG: dict[str, dict[str, Any]] = {
    "cogvideox-2b": {
        "id": "cogvideox-2b",
        "name": "CogVideoX 2B",
        "repo_id": "zai-org/CogVideoX-2b",
        "license": "Apache-2.0",
        "size_gb": 13.8,
        "minimum_vram_gb": 16.0,
        "minimum_ram_gb": 32.0,
        "minimum_free_disk_gb": 40.0,
        "runtime": "PyTorch + Diffusers",
        "native_fps": 8,
        "max_frames": 49,
        "description": "Open-weight text-to-video model selected for Neural Studio's first direct inference runtime.",
        "supports": ["text-to-video"],
        "limitations": [
            "English prompts only in the upstream model card.",
            "Text-only generation does not guarantee character identity between clips.",
            "This build targets NVIDIA CUDA and supported Linux ROCm installations. Windows AMD DirectML is not validated.",
        ],
        "model_card": "https://huggingface.co/zai-org/CogVideoX-2b",
    }
}

_state_lock = threading.Lock()
_install_state: dict[str, Any] = {
    "status": "not_installed",
    "model_id": "cogvideox-2b",
    "progress": 0,
    "downloaded_bytes": 0,
    "total_bytes": 0,
    "message": "Video engine has not been set up.",
    "error": None,
}
_setup_task: asyncio.Task | None = None
_setup_lock = asyncio.Lock()


def _save_state() -> None:
    ENGINE_DIR.mkdir(parents=True, exist_ok=True)
    temporary = STATE_FILE.with_suffix(".tmp")
    temporary.write_text(json.dumps(_install_state, indent=2), encoding="utf-8")
    temporary.replace(STATE_FILE)


def _load_state() -> None:
    global _install_state
    if not STATE_FILE.is_file():
        return
    try:
        value = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        if value.get("status") in {"preparing_runtime", "installing_runtime", "downloading", "verifying"}:
            value.update(
                status="interrupted",
                message="Engine setup was interrupted by a server restart. Start setup again.",
                error=None,
            )
        _install_state = value
    except (OSError, ValueError, TypeError):
        _install_state.update(
            status="error",
            message="The engine setup status file is unreadable.",
            error="Invalid model_installation.json",
        )


_load_state()


def _set_state(**values: Any) -> None:
    with _state_lock:
        _install_state.update(values, updated_at=time.time())
        _save_state()


def _model_path(model_id: str) -> Path:
    if model_id not in MODEL_CATALOG:
        raise ValueError(f"Unknown model: {model_id}")
    return MODELS_DIR / model_id


def _directory_size(path: Path) -> int:
    total = 0
    if not path.exists():
        return 0
    for item in path.rglob("*"):
        try:
            if item.is_file():
                total += item.stat().st_size
        except OSError:
            continue
    return total


def _windows_display_adapters() -> list[dict[str, Any]]:
    if platform.system() != "Windows":
        return []
    try:
        result = subprocess.run(
            [
                "powershell", "-NoProfile", "-Command",
                "Get-CimInstance Win32_VideoController | Select-Object Name,AdapterRAM | ConvertTo-Json -Compress",
            ],
            capture_output=True,
            text=True,
            timeout=8,
            check=False,
        )
        if result.returncode == 0 and result.stdout.strip():
            value = json.loads(result.stdout)
            items = value if isinstance(value, list) else [value]
            return [
                {
                    "name": str(item.get("Name", "Unknown display adapter")),
                    "vram_gb": (
                        round(float(item.get("AdapterRAM", 0)) / (1024 ** 3), 2)
                        if item.get("AdapterRAM") else None
                    ),
                }
                for item in items
                if isinstance(item, dict)
            ]
    except (OSError, subprocess.SubprocessError, ValueError, TypeError):
        pass
    return []


def _nvidia_smi_device() -> dict[str, Any] | None:
    try:
        result = subprocess.run(
            [
                "nvidia-smi",
                "--query-gpu=name,memory.total",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
            timeout=8,
            check=False,
        )
        if result.returncode == 0 and result.stdout.strip():
            first = result.stdout.strip().splitlines()[0]
            name, memory = [part.strip() for part in first.split(",", 1)]
            return {
                "name": name,
                "vram_gb": round(float(memory) / 1024, 2),
            }
    except (OSError, subprocess.SubprocessError, ValueError):
        pass
    return None


def detect_hardware() -> dict[str, Any]:
    try:
        import psutil

        memory = psutil.virtual_memory()
        ram_gb = round(memory.total / (1024 ** 3), 2)
        ram_available_gb = round(memory.available / (1024 ** 3), 2)
    except Exception:
        ram_gb = None
        ram_available_gb = None

    disk_root = Path(os.getenv("NEURAL_STUDIO_DATA_DIR", str(ROOT / "data"))).expanduser()
    disk_root.mkdir(parents=True, exist_ok=True)
    disk = shutil.disk_usage(disk_root)
    free_disk_gb = round(disk.free / (1024 ** 3), 2)
    adapter_details = _windows_display_adapters()
    adapters = [item["name"] for item in adapter_details]

    accelerator: dict[str, Any] = {
        "available": False,
        "runtime_installed": False,
        "backend": "unavailable",
        "name": None,
        "vram_gb": None,
        "reason": "No supported CUDA or ROCm GPU runtime was detected.",
    }
    try:
        import torch

        if torch.cuda.is_available():
            device = torch.cuda.get_device_properties(0)
            is_rocm = bool(getattr(torch.version, "hip", None))
            accelerator.update(
                available=True,
                runtime_installed=True,
                backend="ROCm" if is_rocm else "CUDA",
                name=str(device.name),
                vram_gb=round(device.total_memory / (1024 ** 3), 2),
                reason=None,
            )
    except Exception:
        pass

    if not accelerator["available"]:
        nvidia_device = _nvidia_smi_device()
        if nvidia_device:
            accelerator.update(
                available=True,
                runtime_installed=False,
                backend="CUDA",
                name=nvidia_device["name"],
                vram_gb=nvidia_device["vram_gb"],
                reason="NVIDIA driver detected; PyTorch CUDA runtime is not installed yet.",
            )
        elif adapter_details:
            # WMI AdapterRAM can be reported as zero or capped by Windows, so this
            # value is diagnostic only; PyTorch/nvidia-smi remains authoritative.
            preferred = next(
                (
                    item for item in adapter_details
                    if "nvidia" in item["name"].lower()
                    or "radeon" in item["name"].lower()
                    or "amd" in item["name"].lower()
                ),
                adapter_details[0],
            )
            accelerator.update(
                name=preferred["name"],
                vram_gb=preferred["vram_gb"],
                reason=(
                    "A display adapter was detected, but no supported CUDA or ROCm runtime is active. "
                    "The first direct engine does not use Windows AMD DirectML."
                ),
            )

    return {
        "os": platform.platform(),
        "python": platform.python_version(),
        "ram_gb": ram_gb,
        "ram_available_gb": ram_available_gb,
        "free_disk_gb": free_disk_gb,
        "display_adapters": adapters,
        "accelerator": accelerator,
    }


def compatibility_report(model_id: str = "cogvideox-2b") -> dict[str, Any]:
    model = MODEL_CATALOG.get(model_id)
    if model is None:
        raise ValueError(f"Unknown model: {model_id}")
    hardware = detect_hardware()
    accelerator = hardware["accelerator"]
    reasons: list[str] = []

    if not accelerator["available"]:
        reasons.append(accelerator["reason"] or "No supported GPU accelerator detected.")
    elif accelerator["backend"] not in {"CUDA", "ROCm"}:
        reasons.append(f"{accelerator['backend']} is not supported by this engine.")

    if accelerator["vram_gb"] is not None and accelerator["vram_gb"] < model["minimum_vram_gb"]:
        reasons.append(
            f"{model['minimum_vram_gb']} GB GPU VRAM is the conservative target; "
            f"this device reports {accelerator['vram_gb']} GB."
        )
    if hardware["ram_gb"] is None:
        reasons.append("System RAM could not be detected.")
    elif hardware["ram_gb"] < model["minimum_ram_gb"]:
        reasons.append(
            f"{model['minimum_ram_gb']} GB system RAM is the conservative target; "
            f"this device reports {hardware['ram_gb']} GB."
        )
    if hardware["free_disk_gb"] < model["minimum_free_disk_gb"]:
        reasons.append(
            f"{model['minimum_free_disk_gb']} GB free disk space is required; "
            f"{hardware['free_disk_gb']} GB is available."
        )

    compatible = not reasons
    return {
        "model": model,
        "hardware": hardware,
        "compatible": compatible,
        "runtime_ready": compatible and accelerator["runtime_installed"],
        "reasons": reasons,
        "installation_allowed": compatible,
    }


def get_model_status(model_id: str = "cogvideox-2b") -> dict[str, Any]:
    model = MODEL_CATALOG.get(model_id)
    if model is None:
        raise ValueError(f"Unknown model: {model_id}")
    path = _model_path(model_id)
    marker = path / ".neural-studio-model-ready.json"
    installed = marker.is_file() and (path / "model_index.json").is_file()
    size = _directory_size(path)
    total = int(model["size_gb"] * (1024 ** 3))
    with _state_lock:
        state = dict(_install_state)

    if installed:
        status = "installed"
        message = "Model files are installed and verified."
    elif state.get("model_id") == model_id and state.get("status") in {
        "preparing_runtime", "installing_runtime", "downloading", "verifying", "error", "interrupted"
    }:
        status = state["status"]
        message = state.get("message", "")
    else:
        status = "not_installed"
        message = "Model has not been installed."

    return {
        "model": model,
        "status": status,
        "installed": installed,
        "local_path": str(path),
        "disk_usage_bytes": size,
        "disk_usage_gb": round(size / (1024 ** 3), 2),
        "downloaded_bytes": min(size, total),
        "total_bytes": total,
        "progress": min(98, round(size / total * 100)) if total and not installed else (100 if installed else state.get("progress", 0)),
        "message": message,
        "installation": state if state.get("model_id") == model_id else None,
    }


def get_engine_state() -> dict[str, Any]:
    model_status = get_model_status("cogvideox-2b")
    report = compatibility_report("cogvideox-2b")
    with _state_lock:
        state = dict(_install_state)
    return {
        "mode": "direct-diffusers",
        "engine_name": "Neural Studio Direct Video Engine",
        "model": model_status,
        "compatibility": report,
        "setup": state,
        "ready_for_generation": bool(
            model_status["installed"]
            and report["runtime_ready"]
        ),
        "message": (
            "Video engine is ready."
            if model_status["installed"] and report["runtime_ready"]
            else "Neural Studio manages its model and runtime directly. ComfyUI workflow configuration is not required."
        ),
    }


def _pip_install(arguments: list[str], stage: str) -> None:
    _set_state(status="installing_runtime", progress=0, message=stage, error=None)
    result = subprocess.run(
        [sys.executable, "-m", "pip", "install", "--disable-pip-version-check", *arguments],
        capture_output=True,
        text=True,
        timeout=7200,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"{stage} failed: {(result.stderr or result.stdout)[-2500:]}"
        )


def _install_runtime_sync() -> None:
    hardware = detect_hardware()
    accelerator = hardware["accelerator"]
    if not accelerator["available"] or accelerator["backend"] not in {"CUDA", "ROCm"}:
        raise RuntimeError("A supported CUDA or ROCm accelerator is required before installing the video runtime.")
    if not accelerator["runtime_installed"]:
        if accelerator["backend"] != "CUDA":
            raise RuntimeError("Automatic runtime installation is currently available only for NVIDIA CUDA.")
        # PyTorch publishes Windows CUDA wheels on its official cu132 index.
        _pip_install(
            [
                "torch==2.14.1",
                "torchvision==0.29.1",
                "--index-url",
                "https://download.pytorch.org/whl/cu132",
            ],
            "Installing the NVIDIA CUDA PyTorch runtime",
        )
    _pip_install(
        [
            "-r",
            str(ROOT / "requirements-video-engine.txt"),
        ],
        "Installing Diffusers and video-generation dependencies",
    )
    import torch

    if not torch.cuda.is_available():
        raise RuntimeError(
            "The PyTorch installation finished, but no usable CUDA/ROCm device is visible."
        )
    props = torch.cuda.get_device_properties(0)
    vram = round(props.total_memory / (1024 ** 3), 2)
    if vram < MODEL_CATALOG["cogvideox-2b"]["minimum_vram_gb"]:
        raise RuntimeError(
            f"The active accelerator reports {vram} GB VRAM, below this model's conservative "
            f"{MODEL_CATALOG['cogvideox-2b']['minimum_vram_gb']} GB target."
        )


def _download_worker(model_id: str) -> None:
    model = MODEL_CATALOG[model_id]
    path = _model_path(model_id)
    path.mkdir(parents=True, exist_ok=True)
    _set_state(
        model_id=model_id,
        status="downloading",
        progress=0,
        message=f"Downloading {model['name']} from Hugging Face.",
        error=None,
    )
    try:
        snapshot_download(repo_id=model["repo_id"], local_dir=str(path))
        _set_state(
            status="verifying",
            progress=99,
            message="Verifying downloaded model files.",
        )
        if not (path / "model_index.json").is_file():
            raise RuntimeError("Download completed without model_index.json.")
        marker = path / ".neural-studio-model-ready.json"
        marker.write_text(
            json.dumps({
                "model_id": model_id,
                "repo_id": model["repo_id"],
                "license": model["license"],
                "installed_at": time.time(),
            }, indent=2),
            encoding="utf-8",
        )
        _set_state(
            status="installed",
            progress=100,
            message="Video model download and verification completed.",
            error=None,
        )
    except Exception as exc:
        _set_state(
            status="error",
            progress=0,
            message="Model installation failed. Partial Hugging Face downloads were kept for resuming.",
            error=str(exc)[:2000],
        )


async def _setup_worker() -> None:
    try:
        _set_state(
            model_id="cogvideox-2b",
            status="preparing_runtime",
            progress=0,
            message="Preparing the Neural Studio direct video runtime.",
            error=None,
        )
        await asyncio.to_thread(_install_runtime_sync)
        _set_state(
            status="installing_runtime",
            progress=35,
            message="Runtime ready. Downloading the video model weights next.",
        )
        await asyncio.to_thread(_download_worker, "cogvideox-2b")
    except Exception as exc:
        _set_state(
            status="error",
            progress=0,
            message="Video engine setup stopped. No unsupported model will be launched.",
            error=str(exc)[:2500],
        )


async def start_engine_setup() -> dict[str, Any]:
    global _setup_task
    async with _setup_lock:
        report = compatibility_report("cogvideox-2b")
        if not report["installation_allowed"]:
            raise RuntimeError("This computer does not meet the selected model's setup requirements: " + " ".join(report["reasons"]))
        current = get_model_status("cogvideox-2b")
        if current["installed"] and report["runtime_ready"]:
            return {"accepted": True, "status": "installed", "message": "Video engine is already ready."}
        if _setup_task and not _setup_task.done():
            return {"accepted": True, "status": "preparing_runtime", "message": "Engine setup is already running."}
        _setup_task = asyncio.create_task(_setup_worker())
        return {
            "accepted": True,
            "status": "preparing_runtime",
            "message": "Neural Studio is installing its direct video runtime and model.",
        }
