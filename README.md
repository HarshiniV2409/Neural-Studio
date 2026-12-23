# Neural Studio

A local-first AI video production workstation. The project is intended to generate animated scenes on the user's own computer, keep recurring characters visually consistent, create local narration, and render finished videos without hosted video-generation APIs.

## Project status

This repository is the **initial engineering foundation**, not a completed text-to-video generator.

The carried-forward application scaffold includes:
- Offline storyboard templates for 3D cartoon, stickman comedy, and stickman history formats.
- Local Windows speech synthesis through System.Speech.
- Local project/asset/export storage.
- FFmpeg-assisted video assembly.
- Hardware and local-runtime detection.

Still required before calling this a working AI video generator:
- A tested, end-to-end adapter to a local video inference runtime.
- A supported model workflow and model installation guide.
- Real generated MP4 verification on compatible hardware.
- Automated tests for generation, cancellation, progress, and output handling.

## Architecture

- Frontend: React + Vite.
- Backend: FastAPI.
- Media assembly: FFmpeg.
- Local speech: Windows System.Speech.
- Local video inference: adapter-based integration with ComfyUI or another compatible open-source runtime, selected after hardware and license checks.
- Storage: configurable local directory, with the intended Windows location on D:.

## Non-negotiable development rules

1. No Google Flow, Gemini, or paid hosted video-generation API in the local generation path.
2. A runtime status check or button is not video generation.
3. Do not commit model weights or generated media to Git.
4. Check model/runtime licenses before recommending or packaging them.
5. Check hardware compatibility before downloading large models.
6. Do not modify the separate HookForge-AI repository.

## Start here

See [development setup](docs/DEVELOPMENT.md) and [reference analysis](docs/REFERENCE_ANALYSIS.md).

## License

Application code: MIT. Third-party runtimes, model weights, and assets retain their own licenses and are not included here.
