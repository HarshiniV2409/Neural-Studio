# Neural Studio

Neural Studio is a local-first AI video production workstation. It provides a React studio and FastAPI orchestration layer for a video-generation runtime on the user's own computer.

## Current implementation

- React + Vite studio interface with 3D cartoon, stickman comedy and stickman history prompt presets.
- Offline five-scene storyboard templates based on the six supplied reference videos.
- Local ComfyUI API probing with fallback checks for protected status endpoints.
- Import of ComfyUI API-format workflows and explicit input bindings (current developer integration path).
- Local ComfyUI job submission, scene sequencing, actual video retrieval and FFmpeg MP4 assembly.
- Windows one-click launcher that checks/installs app dependencies, prepares the D: data folder, starts backend/frontend and opens the studio.
- Backend unit tests and GitHub Actions checks.

## Important reality check

This is an application/runtime integration layer, not a bundled or hardware-validated video foundation model. The app does not yet automatically install a model and a compatible workflow, and it has not generated a verified MP4 on the user's PC. Do not describe the current build as a finished one-click text-to-video product.

The previously reported PC has 4 GB GPU VRAM and 8 GB system RAM. Those limits are a serious constraint for modern local video diffusion models. The app must run a compatibility check before any large model download; it must not silently download a model likely to fail.

## Start

Double-click `run_windows.bat` from the D: drive project folder. It prepares the application dependencies, starts the backend and frontend, and opens the studio. No AI weights are downloaded by this launcher.

## Architecture

- Frontend: React + Vite
- Backend: FastAPI + HTTPX
- Local inference integration: ComfyUI server API
- Scene assembly: FFmpeg
- Data/output storage: local filesystem

## License

Application code: MIT. ComfyUI, model weights, custom nodes and third-party assets remain under their own licenses.
