# Local video engine

## ComfyUI integration

ComfyUI exposes HTTP routes for workflow submission, queue state and history, plus a WebSocket endpoint for execution events. Neural Studio posts API-format workflows to `/prompt`, tracks the selected `prompt_id` through `/ws?clientId=...`, reads completion output from `/history/{prompt_id}`, and downloads saved video through `/view`.

Official references:
- Server HTTP and WebSocket routes: https://docs.comfy.org/development/comfyui-server/comms_routes
- Server message events: https://docs.comfy.org/development/comfyui-server/comms_messages
- API examples (recommended WebSocket + history pattern): https://docs.comfy.org/development/comfyui-server/api-examples
- Wan 2.2 workflow guide: https://docs.comfy.org/tutorials/video/wan/wan2_2

The WebSocket is opened before submission to avoid missing early execution events. If the connection cannot be established or drops, the backend falls back to history polling. A job is completed only after it retrieves an actual video file. The workflow inspector also suggests common input mappings for text prompts, seeds, dimensions and frame counts. It leaves ambiguous candidates untouched so the user can review them.

## Story timing

The planner allocates the requested duration across five scenes. Story generation passes each scene's target seconds and the chosen FPS to the backend, which calculates the requested frame count and maps it to the configured frame input when present. The workflow/model may impose additional frame alignment requirements; check its documentation before using a custom workflow.

## Hardware warning

The previously reported machine has 4 GB dedicated GPU VRAM and 8 GB system RAM. This is below the reference requirement for several current local video models. Model selection must be based on the exact GPU backend, VRAM, RAM, model files and workflow. No model weights are automatically installed.

## Remaining product gaps

- Integrated model catalog, compatibility checker and one-click model installer.
- Built-in maintained workflows so users do not need to map node IDs.
- Local narration generation and audio/video synchronization.
- Timed captions and subtitle styling.
- Reference-image conditioning and verified character consistency between scenes.
- End-to-end MP4 test on the actual target GPU.
- Audio-aware final muxing and export presets.

## Licensing

Neural Studio application code is MIT licensed. ComfyUI is a separate project. Model checkpoints, text encoders, VAEs, custom nodes and LoRAs can each have their own license. Review them before downloading or redistributing.
