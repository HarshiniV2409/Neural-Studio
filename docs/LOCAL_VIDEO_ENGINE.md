# Local video engine

## ComfyUI adapter

ComfyUI provides a local HTTP server API. Neural Studio posts API-format graphs to /prompt, polls /history/{prompt_id}, and retrieves a saved output through /view. This lets the app work with a user-installed local workflow without hardcoding node IDs.

Official references:
- https://docs.comfy.org/development/comfyui-server/comms_routes
- https://docs.comfy.org/tutorials/video/wan/wan2_2

## Workflow mapping

Neural Studio stores the API workflow and a binding map under its local data directory. The map points to exact node IDs and input names for the positive prompt, and optionally negative prompt, seed, width, height and frame count.

ComfyUI validates missing custom nodes, weights and other graph errors at submission. Neural Studio reports those errors instead of returning a dummy MP4.

## Hardware warning

The ComfyUI Wan 2.2 guide describes its TI2V 5B workflow as suitable for around 8 GB VRAM with native offloading. This is a reference starting point, not a guarantee for every resolution and frame count.

The previously reported machine for this project has 4 GB dedicated VRAM and 8 GB system RAM. That is below this reference. Do not attempt a large-model download on the current machine without a separate compatibility review.

AMD's Windows ROCm compatibility matrix lists selected Radeon RX 7000/9000 and Radeon AI hardware; it does not list the RX 6500M. Do not assume official ROCm support for that GPU. Recheck AMD's compatibility table before selecting a future GPU or installing its runtime.

## Licensing

The Neural Studio app code is MIT licensed. ComfyUI is a separate project. Model checkpoints, text encoders, VAEs, custom nodes and LoRAs may each have different licenses. Download them from their official sources and review their licenses for your intended use. No model weights are committed to this repository.
