# Development and operations

## Windows one-click startup

1. Clone the repository to `D:\Neural-Studio`.
2. Double-click `run_windows.bat`.
3. The launcher checks Python 3.11 and Node.js, installs app dependencies only when their manifests change, prepares `D:\NeuralStudioData`, checks FFmpeg, starts both servers if needed, waits for health checks, and opens the UI.

The application setup does not download AI weights. It does not install ComfyUI.

## Direct video engine

The application uses CogVideoX 2B directly through Hugging Face Diffusers. The backend's `direct_engine.py` loads a local model directory, applies sequential CPU offloading and VAE slicing/tiling, generates frames and exports an MP4. There is no ComfyUI server, graph JSON or node mapping in this engine.

The model manager:
- detects system RAM and available disk;
- detects NVIDIA CUDA through the installed PyTorch runtime or `nvidia-smi`;
- detects supported ROCm through PyTorch on Linux;
- blocks Windows AMD DirectML in this first engine;
- applies conservative requirements of 8 GB VRAM, 16 GB RAM and 25 GB free disk;
- installs the CUDA PyTorch runtime plus Diffusers dependencies only after compatibility passes;
- downloads the official Hugging Face model snapshot and verifies `model_index.json`.

The model is approximately 13.8 GB on disk. The hardware values are conservative application thresholds, not official minimum guarantees. The app does not claim generation is ready until the model files and runtime both pass checks.

## Model-specific limits

The first direct pipeline targets CogVideoX 2B. It uses 8 FPS output, at most 49 frames per generated clip and 4n+1 frame counts. Story scenes are split to fit the model clip limit, then joined with FFmpeg. The current export is video-only.

The previously reported RX 6500M 4 GB GPU and 8 GB RAM are below this release's setup thresholds. The app will display the reasons and refuse to download the model on that PC. Windows AMD DirectML is not validated by this runtime.

## Codespaces preview

The .devcontainer installs Python 3.11 and Node 20, starts FastAPI and Vite, and forwards port 5173. Preview mode supports UI/storyboard operations only. It disables local model installation and video inference.

## Job lifecycle

Jobs are written atomically to the output folder and can be listed after a page refresh. If the backend restarts during a job, the job is marked `interrupted`; it is not falsely reported as resumed.

## Tests

Backend: `.venv\Scripts\python.exe -m pytest`

Frontend: `npm run build`
