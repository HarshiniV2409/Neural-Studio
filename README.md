# Neural Studio

Neural Studio is a local-first AI video generation workstation. It provides a React interface and a FastAPI bridge to a ComfyUI server running on the user's own computer.

## Current implementation

- React + Vite studio interface with 3D story, stickman comedy and stickman history prompt presets.
- Import of ComfyUI API-format workflow JSON.
- Configurable node/input bindings for prompt, negative prompt, seed, width, height and frame count.
- Local job submission through ComfyUI, queue execution polling, error reporting and retrieval of saved video files.
- Local data/output directory configuration. Model weights and generated media are excluded from Git.
- Backend unit tests and GitHub Actions checks.

**Important:** this is the first working application layer, not a bundled foundation model or a verified one-click story-to-video product. A local ComfyUI installation, model files, custom nodes and a compatible Save Video workflow must be installed separately. No generated MP4 has yet been verified on the user's PC.

## Run on Windows

See [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md). The intended app and media location is D:. The setup script installs the app only; it does not download video model weights.

## Architecture

- Frontend: React + Vite
- Backend: FastAPI + HTTPX
- Local inference: ComfyUI server API
- Job/output storage: local filesystem
- Model/workflow selection: user-installed ComfyUI workflow, with explicit node mapping

## Creative reference notes

The initial prompt presets are based on three styles in the six videos supplied for the project. See [docs/REFERENCE_ANALYSIS.md](docs/REFERENCE_ANALYSIS.md).

## License

Application code: MIT. ComfyUI, model weights, custom nodes and third-party assets are separate components with their own licenses.
