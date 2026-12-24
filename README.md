# Neural Studio

Neural Studio is a local-first AI video production workstation. The repository currently contains a React studio, a FastAPI backend, an offline storyboard planner, and an integration layer for a local ComfyUI video runtime.

## Open from a phone

This repository includes a GitHub Codespaces configuration for a browser preview:
1. Open the repository in GitHub while signed in.
2. Open the green **Code** menu, choose **Codespaces**, then **Create codespace on main**.
3. Wait for the environment setup to finish. The port 5173 preview opens automatically. If it does not, open the **Ports** tab and open port 5173.

The Codespaces configuration starts the frontend and backend automatically. It runs in **preview-only mode**: storyboards and the interface work, but video inference is deliberately disabled because a standard Codespace does not provide the local GPU required by the current video engine.

## Windows local run

Double-click `run_windows.bat` from a Windows machine. It prepares the app dependencies, starts the backend and frontend, and opens the studio. A compatible local video model/runtime is still needed for actual video generation.

## Current capabilities

- Three visual story styles and offline five-scene storyboard templates.
- ComfyUI local API integration, sequential scene generation and FFmpeg MP4 assembly.
- Browser-based preview environment through Codespaces.
- Model weights and generated videos are excluded from Git.

## Not yet complete

The repository does not yet bundle or automatically install a verified video foundation model. The current PC profile reported for the project (RX 6500M 4 GB VRAM, 8 GB RAM) is below the reference requirement for several current local video models. Voiceover, subtitle synchronization, and proven character-reference consistency are also pending.

## License

Application code: MIT. ComfyUI, model weights, custom nodes, and third-party assets retain their own licenses.
