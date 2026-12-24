# Direct local video engine

## Runtime architecture

Neural Studio calls Hugging Face Diffusers directly through `backend/direct_engine.py`. The first built-in pipeline is `CogVideoXPipeline` with the official `zai-org/CogVideoX-2b` model snapshot.

References:
- CogVideoX 2B model card and files: https://huggingface.co/zai-org/CogVideoX-2b
- Diffusers CogVideoX pipeline: https://huggingface.co/docs/diffusers/api/pipelines/cogvideox
- Diffusers memory optimization: https://huggingface.co/docs/diffusers/optimization/memory
- PyTorch current install matrix: https://pytorch.org/get-started/locally/

The model manager installs a compatible PyTorch runtime, Diffusers dependencies and model files only after the machine passes its compatibility gate. Model weights are stored outside the Git repository under the configured data directory.

## Compatibility gate

The initial release targets NVIDIA CUDA and supported Linux ROCm PyTorch installations. Windows AMD DirectML is not validated by this Diffusers pipeline.

Conservative Neural Studio setup thresholds:
- GPU VRAM: 8 GB
- System RAM: 16 GB
- Free disk: 25 GB

The official model repository is approximately 13.8 GB, with a 9.52 GB text encoder directory and 3.39 GB transformer directory. These numbers explain why the earlier RX 6500M 4 GB / 8 GB RAM machine is not offered an automatic download. The thresholds are conservative software safety gates, not a guarantee that every qualifying GPU will generate quickly.

## Pipeline settings

- Output rate: model-native 8 FPS.
- Maximum frames per clip: 49.
- Frame count follows the 4n+1 pattern.
- Sequential CPU offload and VAE slicing/tiling are enabled to reduce accelerator memory pressure.
- Multi-scene stories render clips sequentially and join them using FFmpeg.

## Remaining gaps

- Local voice synthesis and audio muxing.
- Timed subtitle rendering.
- Reference-image conditioning and character consistency across scenes.
- A verified end-to-end run on a compatible target GPU.
- Additional runtimes for Windows AMD or other accelerator backends.

## Licensing

CogVideoX 2B is published under Apache-2.0. PyTorch, Diffusers, Transformers and FFmpeg are independent projects under their respective licenses. Review model and dependency terms before redistribution.
