# Development setup

## Current functionality

The backend connects to a ComfyUI server on the same computer. It accepts an API-format workflow, maps prompt/seed/size/frame values to workflow nodes, submits the graph, polls ComfyUI history, and copies the returned MP4/WebM/MOV/MKV file into Neural Studio's local output folder.

It does not download model weights, create an incompatible workflow, or claim a job completed until ComfyUI returns a saved video.

## Windows setup on D:

1. Clone the repository into D:\Neural-Studio.
2. Create a data folder such as D:\NeuralStudioData.
3. Copy .env.example to backend\.env. Set NEURAL_STUDIO_DATA_DIR to D:\NeuralStudioData.
4. Run PowerShell as a normal user and execute powershell -ExecutionPolicy Bypass -File .\setup_windows.ps1.
5. Start ComfyUI separately at http://127.0.0.1:8188.
6. Run run_windows.bat. Open http://localhost:5173. Backend API docs are at http://127.0.0.1:8000/docs.

The setup script installs app dependencies only. It does not download models or install ComfyUI.

## Connect a generation workflow

1. In ComfyUI, install a video model and open a working text-to-video workflow.
2. Export it using Save (API Format). Regular canvas JSON is not accepted.
3. In Neural Studio, import that JSON.
4. Map the exact positive prompt node ID and input name. Common text encoder nodes use text as the input name, but node IDs differ. Optionally map negative prompt, seed, width, height and frame count.
5. Save the mapping and submit a prompt.
6. Neural Studio marks the job complete only after it finds and downloads a saved video output from ComfyUI history.

If your workflow outputs still images only, add a compatible video save/combine node and re-export.

## Tests

Run from backend: .venv\Scripts\python.exe -m pytest

Run from frontend: npm run build

Model files, workflow data, and generated videos stay outside Git.
