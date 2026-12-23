# Development setup

## Current functionality

The backend connects to a ComfyUI server on the same computer. It accepts API-format workflow JSON, maps prompt/seed/size/frame values to workflow nodes, submits the graph, polls ComfyUI history, and copies the returned MP4/WebM/MOV/MKV file into Neural Studio's local output folder.

It does not download model weights, create an incompatible workflow, or claim a job completed until ComfyUI returns a saved video.

## Windows setup on D:

1. Clone this repository into D:\Neural-Studio.
2. Run PowerShell as a normal user and execute powershell -ExecutionPolicy Bypass -File .\setup_windows.ps1.
3. Start ComfyUI separately at http://127.0.0.1:8188.
4. Run run_windows.bat. Open http://localhost:5173. Backend API docs are at http://127.0.0.1:8000/docs.

The setup script creates D:\NeuralStudioData and a backend environment file. It installs app dependencies only. It does not download models or install ComfyUI.

## Connect a generation workflow

1. In ComfyUI, install a video model and open a working text-to-video workflow.
2. Export it using Save (API Format). Regular canvas JSON is not accepted.
3. In Neural Studio, import that JSON.
4. Map the exact positive prompt node ID and input name. Common text encoder nodes use text as the input name, but node IDs differ. Optionally map negative prompt, seed, width, height and frame count.
5. Save the mapping and submit a prompt.
6. Neural Studio marks the job complete only after it finds and downloads a saved video output from ComfyUI history.

The workflow must include a video-save node such as ComfyUI's built-in Save Video. If the graph outputs still images only, it will not pass the video completion check.

## Tests

Run from backend: .venv\Scripts\python.exe -m pytest

Run from frontend: npm run build

Model files, workflow data and generated videos stay outside Git.
