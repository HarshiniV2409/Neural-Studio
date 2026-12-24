# Direct local video engine

## Runtime architecture

Neural Studio calls Hugging Face Diffusers directly through `backend/direct_engine.py`. The first built-in pipeline is `CogVideoXPipeline` with the official `zai-org/CogVideoX-2b` model snapshot. The generation path does not use a ComfyUI server, workflow JSON or node mapping.

References:
- CogVideoX 2B model card and files: https://huggingface.co/zai-org/CogVideoX-2b
- Diffusers CogVideoX pipeline: https://huggingface.co/docs/diffusers/api/pipelines/cogvideox
- Diffusers memory optimization: https://huggingface.co/docs/diffusers/optimization/memory
- PyTorch current install matrix: https://pytorch.org/get-started/locally/

The model manager installs a compatible PyTorch runtime, Diffusers dependencies and model files only after the machine passes its compatibility gate. Model weights are stored outside the Git repository under the configured data directory.

## Compatibility gate

The initial release targets NVIDIA CUDA and supported Linux ROCm PyTorch installations. Windows AMD DirectML is not validated by this Diffusers pipeline.

Conservative Neural Studio setup thresholds:
- GPU VRAM: 16 GB
- System RAM: 32 GB
- Free disk: 40 GB

The official model repository is approximately 13.8 GB, with a 9.52 GB text encoder directory and a 3.39 GB transformer directory. The 32 GB RAM threshold gives the large text encoder and other pipeline components more headroom during loading. The earlier RX 6500M 4 GB / 8 GB RAM machine is below these thresholds, so setup is blocked before model download.

The unquantized FP16 pipeline is budgeted against the official Diffusers memory figure of about 12.5 GB; 16 GB is the app's safety margin. These are conservative application safety thresholds, not guarantees of speed or output quality on every qualifying GPU.

## Pipeline settings

- Output rate: model-native 8 FPS.
- CogVideoX receives an input frame count divisible by four. The pipeline emits one additional frame; the default is 48 input frames and 49 output frames. The model is rendered at its documented native 720×480 landscape resolution, then center-cropped to a 270×480 region and upscaled to 720×1280 (9:16). The story prompts keep essential action in that central safe area, but elements at the far left or right may be cropped.
- Story scenes are limited to approximately 6 seconds per clip in this release and joined with FFmpeg.
- Sequential CPU offload and VAE slicing/tiling are enabled to reduce accelerator memory pressure.
- Portrait output is requested for vertical social video, although the model's published training aspect ratio is primarily landscape.

## Remaining gaps

- Local voice synthesis and audio muxing.
- Timed subtitle rendering.
- Reference-image conditioning and character consistency across scenes.
- A verified end-to-end run on a compatible target GPU.
- Additional runtimes for Windows AMD or other accelerator backends.

## Licensing

CogVideoX 2B is published under Apache-2.0. PyTorch, Diffusers, Transformers and FFmpeg are independent projects under their respective licenses. Review model and dependency terms before redistribution.
