# Development and phone preview

## Phone-only preview with GitHub Codespaces

The .devcontainer setup creates a Python 3.11 + Node 20 workspace, installs the app dependencies, starts FastAPI and Vite, and forwards port 5173 to the browser. Open Code → Codespaces → Create codespace on main from the GitHub repository. After provisioning, open forwarded port 5173 if it does not open automatically.

This mode sets NEURAL_STUDIO_PREVIEW_ONLY=1. The storyboard planner and interface are available. The video-generation button remains disabled and the API reports that video inference needs a compatible GPU computer.

Codespaces is remote development compute, not the user's own GPU. It is suitable for previewing the interface and backend, not for running this project's local video model.

## Windows local run

Run run_windows.bat from the repository root. The script sets up app dependencies, attempts to install FFmpeg, starts FastAPI and Vite, and opens the browser. Local model weights are not automatically installed by the setup script.

## Video engine

The local Windows app can connect to a locally installed ComfyUI server until the integrated model manager and direct inference runtime are implemented. The current adapter accepts API-format workflows, submits jobs, polls history, downloads saved video files, and joins multi-scene clips with FFmpeg.

## Tests

From backend: `.venv/bin/python -m pytest` in Codespaces or `.venv\Scripts\python.exe -m pytest` on Windows.
From frontend: `npm run build`.
