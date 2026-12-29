# Components

[Back to the overview](../README.md)

This repository contains none of these. The published setup includes them with their license files. The only change is that the copy of Claude Code inside the Agent SDK package is left out. It is built with `python installer/build_setup.py --full`, which fetches them from the publishers. Claude Code is **not** included. ClawMotion uses the one installed on your PC, which you get from Anthropic under Anthropic's terms. The Python packages and their exact versions are listed in [`uv.lock`](../app/uv.lock).

| Component | By | License |
|---|---|---|
| [parakeet-tdt-0.6b-v3](https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3), [ONNX version](https://huggingface.co/istupakov/parakeet-tdt-0.6b-v3-onnx) (converted and quantized) | NVIDIA, istupakov | [CC-BY-4.0](https://creativecommons.org/licenses/by/4.0/) |
| [Silero VAD](https://github.com/snakers4/silero-vad), [ONNX version](https://huggingface.co/istupakov/silero-vad-onnx) | Silero Team | MIT |
| Claude Agent SDK, without Claude Code | Anthropic | MIT |
| PySide6 (Qt) | The Qt Company | LGPL-3.0 |
| [Python](https://www.python.org), built by [python-build-standalone](https://github.com/astral-sh/python-build-standalone) | Python Software Foundation, Astral | PSF-2.0 |
| [uv](https://github.com/astral-sh/uv) | Astral | MIT / Apache-2.0. Only used for building |
