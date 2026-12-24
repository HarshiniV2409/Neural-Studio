# Neural Studio

Neural Studio is a local-first AI video production application. Its direct video engine is managed by the app and uses Hugging Face Diffusers, not a separate ComfyUI desktop workflow.

## Current application features

- React video studio with 3D cartoon, stickman comedy and stickman history story formats.
- Five-scene storyboard templates with scene timing and a first-draft voiceover script.
- Direct CogVideoX 2B inference through Diffusers. No ComfyUI server, workflow JSON or node mapping is used by the new engine.
- Native 720×480 model output is automatically converted to vertical 720×1280 (9:16) MP4.
- App-managed hardware diagnostics, model compatibility gate, runtime setup and model download.
- CUDA/ROCm detection, conservative VRAM/RAM/storage checks and model installation progress.
- Sequential scene rendering, FFmpeg MP4 assembly, job history and persisted recovery state.
- GitHub Codespaces browser preview for the UI and storyboard planner.

## First direct model

The first engine uses [CogVideoX 2B](https://huggingface.co/zai-org/CogVideoX-2b), an Apache-2.0 open-weight model. The upstream repository is approximately 13.8 GB. The first supported local runtime targets NVIDIA CUDA and supported Linux ROCm PyTorch environments.

Neural Studio uses conservative installation targets of 8 GB GPU VRAM, 32 GB system RAM and 25 GB free disk. These are application safety thresholds, not guarantees of speed or output quality. The actual machine and driver are checked before setup begins.

**The previously reported RX 6500M 4 GB / 8 GB RAM machine does not pass these thresholds.** Neural Studio will block model installation on that machine rather than download weights that are likely to fail. Windows AMD DirectML is not enabled in this first direct engine.

## Run on Windows

Clone the repository to D: and double-click `run_windows.bat`. It prepares the app dependencies, checks FFmpeg, starts FastAPI and Vite, waits for both services, and opens the studio.

Application data, downloaded weights and generated videos are kept under `D:\NeuralStudioData`. The application dependency setup does not download AI weights.

When the machine passes the engine checks, use the **Install Neural Studio engine** action in the app. It installs the matching PyTorch runtime, Diffusers dependencies and model weights. The setup is blocked before downloads on incompatible hardware.

## Phone/browser preview

Open the repository in GitHub, choose **Code → Codespaces → Create codespace on main**. The preview supports the interface and storyboard planner only; GPU video generation and model installation are disabled in preview mode.

## Known product gaps

- Voiceover synthesis and timed subtitle generation are not yet integrated.
- Text-only prompting does not guarantee identical characters between independently generated scenes.
- CogVideoX 2B has model-specific resolution, frame-count, language and quality limits.
- A complete MP4 has not yet been verified on the user's target PC.

## Tests

Backend: `cd backend && .venv\Scripts\python.exe -m pytest`

Frontend: `cd frontend && npm run build`

## License

Neural Studio application code: MIT. CogVideoX 2B: Apache-2.0. PyTorch, Diffusers, Transformers and FFmpeg are separate open-source projects with their own licenses.
