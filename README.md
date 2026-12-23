# Neural Studio

Neural Studio is a local-first AI video generation workstation. It provides a React studio and FastAPI orchestration layer for a ComfyUI server running on the user's own computer.

## Current implementation

- React + Vite studio interface with 3D cartoon, stickman comedy and stickman history prompt presets.
- Offline five-scene storyboard templates based on the six supplied reference videos.
- Import of ComfyUI API-format workflow JSON and explicit node/input mapping for prompt, negative prompt, seed, dimensions and frame count.
- Local ComfyUI job submission, queue execution polling, error reporting and retrieval of actual saved video files.
- Sequential multi-scene generation and local FFmpeg assembly into one MP4.
- Local output storage, backend unit tests and GitHub Actions checks.

**Important:** this is an application and local-runtime integration layer, not a bundled foundation model or verified one-click story-to-video product. A local ComfyUI installation, compatible model files, required custom nodes and a working Save Video workflow must be installed separately. No generated MP4 has yet been verified on the user's PC.

Not implemented yet: local narration, caption timing, character reference-image conditioning, scene-to-scene identity verification, and a complete hardware-tested demo.

## Run on Windows

See [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md). The intended app and media location is D:. The setup script installs the application only; it does not download video model weights or install ComfyUI.

## Architecture

- Frontend: React + Vite
- Backend: FastAPI + HTTPX
- Local inference: ComfyUI server API
- Scene assembly: FFmpeg
- Job/output storage: local filesystem
- Model/workflow selection: user-installed ComfyUI workflow with explicit node mapping

## Creative reference notes

The initial storyboard formats are based on three visual styles observed in the six videos supplied for this project. See [docs/REFERENCE_ANALYSIS.md](docs/REFERENCE_ANALYSIS.md).

## License

Application code: MIT. ComfyUI, model weights, custom nodes and third-party assets are separate components with their own licenses.
