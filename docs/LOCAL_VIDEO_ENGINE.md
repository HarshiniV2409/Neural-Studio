# Local video engine

## ComfyUI adapter

ComfyUI provides a local server API. Neural Studio posts API-format graphs to /prompt, polls /history/{prompt_id}, and retrieves a saved output through /view. The graph is the user's local workflow, so node IDs are explicitly mapped rather than hardcoded.

Official references:
- https://docs.comfy.org/development/comfyui-server/comms_routes
- https://docs.comfy.org/tutorials/video/wan/wan2_2
- https://docs.comfy.org/built-in-nodes/SaveVideo

The current adapter reads ComfyUI saved-video previews, which may appear under the UI preview structure in history, and only completes when a real video file has been retrieved.

## Hardware warning

The ComfyUI Wan 2.2 guide describes its TI2V 5B workflow as suitable for around 8 GB VRAM with native offloading. This is a reference starting point, not a guarantee for every resolution or frame count.

The previously reported machine has 4 GB dedicated VRAM and 8 GB system RAM. That is below the 8 GB VRAM reference. Do not download a large video model for that machine without a specific compatibility review.

AMD's Windows ROCm compatibility matrix lists selected Radeon RX 7000/9000 and Radeon AI hardware; it does not list the RX 6500M. Do not assume official ROCm support for that GPU. Recheck AMD's compatibility matrix before selecting a future GPU or installing its runtime.

## Licensing

Neural Studio application code is MIT licensed. ComfyUI is a separate project. Model checkpoints, text encoders, VAEs, custom nodes and LoRAs may each have different licenses. Download them from official sources and review their terms for your intended use. No model weights are committed to this repository.
