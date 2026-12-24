# Development and operations

## Windows one-click startup

1. Clone the repository to `D:\Neural-Studio`.
2. Double-click `run_windows.bat`.
3. The launcher checks Python 3.11, Node.js and npm, installs only the app dependencies, creates `D:\NeuralStudioData`, checks FFmpeg, starts both servers if they are not already responding, waits for health checks, and opens the frontend.

The setup does not download AI model weights or install ComfyUI. It will not overwrite an existing `backend\.env` file.

## Codespaces preview

The .devcontainer installs Python 3.11 and Node 20, installs project dependencies, starts the backend and frontend, and forwards port 5173. The backend runs with `NEURAL_STUDIO_PREVIEW_ONLY=1`; storyboard planning works, but model execution endpoints are deliberately disabled because a standard Codespace is not a GPU video-inference host.

## Story pipeline

The storyboard planner returns five scene prompts, a timing allocation, a character/style guide, and a voiceover draft where applicable. A history storyboard uses a fact-check warning and must not be treated as verified research.

When a story job is submitted, each scene carries its target duration. The backend converts seconds and FPS into a frame count and maps it to the workflow if a frame-count binding is configured. Model-specific frame constraints still apply. FFmpeg then normalizes the scene clips and concatenates their video streams.

The current export has no audio stream. Voiceover synthesis and timed subtitle generation remain future work.

## Local video runtime integration

Neural Studio probes the configured local ComfyUI server. A reachable server is reported separately from API access, so HTTP 401/403 is not mislabeled as a connection failure.

A workflow is stored locally under the configured data directory. The workflow inspector suggests mappings for positive/negative prompts, seed, dimensions and frame count. It only fills fields that are unambiguous. The backend submits API-format workflows, tracks execution using ComfyUI WebSocket events when available, falls back to polling history if the WebSocket is unavailable, retrieves the saved video, and marks a job complete only after the output file is downloaded.

The UI exposes workflow upload and node mapping under an advanced section. This remains a developer setup step until an integrated model manager and maintained built-in workflow are completed.

## Job lifecycle

Jobs are written atomically to the output folder and can be listed after a page refresh. If the backend restarts while a job is queued or running, the stored job is marked `interrupted`; the app does not pretend it resumed.

## Tests

Backend: `.venv\Scripts\python.exe -m pytest`

Frontend: `npm run build`
