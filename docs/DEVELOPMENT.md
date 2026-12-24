# Development setup

## One-click application launch

On Windows, clone the repository onto D: once. Then double-click `run_windows.bat`. It runs the setup script, creates the backend virtual environment if needed, installs backend dependencies, installs frontend packages only when missing, prepares `D:\NeuralStudioData`, attempts a silent FFmpeg install via winget, starts the backend/frontend and opens the studio.

The launcher does not install AI video model weights. Model downloads are intentionally separated from application setup until hardware compatibility has been checked.

## Current video pipeline

The backend probes a local ComfyUI server, accepts an API-format workflow, maps prompt/seed/size/frame values to workflow nodes, submits jobs, polls ComfyUI history, downloads real saved videos, and assembles scene clips into an MP4 using FFmpeg.

The story planner creates five offline template scenes. Story generation runs each scene through the local ComfyUI workflow in sequence and joins the resulting clips. It does not return a fake video if a scene fails.

## Current limitations

- The current release still requires a compatible local model and a configured workflow.
- No model weights are bundled or automatically installed.
- Voiceover synthesis and caption synchronization are not yet integrated.
- Text-only character descriptions do not guarantee visual identity consistency.
- A complete end-to-end MP4 has not yet been verified on the user's PC.

## Tests

From backend: `.venv\Scripts\python.exe -m pytest`

From frontend: `npm run build`
