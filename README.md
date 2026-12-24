# Neural Studio

Neural Studio is a local-first AI video production workstation. It combines a React story studio with a FastAPI orchestration layer for a local ComfyUI video runtime.

## Current features

- Three production styles: 3D cartoon story, stickman comedy and stickman history.
- Five-scene storyboard planner with scene timing and a first-draft voiceover script.
- Scene duration converted into frame-count inputs using the selected FPS.
- Local ComfyUI workflow integration with automatic input detection, WebSocket progress monitoring and HTTP-history fallback.
- Sequential scene generation and FFmpeg MP4 assembly.
- Persistent job history across browser refreshes and explicit recovery state after backend restarts.
- Runtime status distinguishes an offline engine from a reachable server whose API is protected.
- Workflow inspection auto-detects common prompt, seed, dimension and frame inputs, leaving ambiguous fields for review.
- Windows launcher checks and starts both app servers, waits for readiness, and avoids opening duplicate instances.
- GitHub Codespaces preview mode for the interface and storyboard planner.

## Important limitations

This repository is **not yet a verified one-click text-to-video product**. A compatible video model, its required components, and a valid local video workflow must still be installed in ComfyUI. The app does not bundle model weights.

The previously reported PC profile (RX 6500M with 4 GB VRAM and 8 GB system RAM) is restrictive for current local video models. Do not download large checkpoints until the exact model and runtime are checked against the machine.

The current multi-scene export is video-only. Local voice synthesis, timed subtitles, reference-image conditioning, and verified character identity across shots are not implemented yet. The history storyboard is a structure template and requires factual verification before publishing.

## Run on Windows

Clone the repository to D: and double-click `run_windows.bat`. It prepares dependencies, checks FFmpeg, starts FastAPI and Vite, waits for both health checks, and opens the studio.

Project data and exports are stored under `D:\NeuralStudioData`. The app does not download AI weights during setup.

## Phone/browser preview

Open the repository in GitHub, choose **Code → Codespaces → Create codespace on main**. The .devcontainer configuration starts the app and forwards port 5173. Preview mode supports the story planner and UI only; it deliberately disables local video inference.

## Tests

Backend: `cd backend && .venv\Scripts\python.exe -m pytest`

Frontend: `cd frontend && npm run build`

## License

Application code: MIT. ComfyUI, model weights, custom nodes and third-party assets remain under their respective licenses.
