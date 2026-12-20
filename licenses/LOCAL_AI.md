# NightCity Port Lite 0.1 and DLL Lite 0.1

- Qwen2.5-Coder-1.5B-Instruct by the Qwen team, distributed under Apache License 2.0. The app uses the MLX Community 4-bit conversion at revision b3252a2f97102b1fb1571fec2c9b27219a8536be. The original weights stay separate from both NightCity QLoRA adapters. [Base model](https://huggingface.co/Qwen/Qwen2.5-Coder-1.5B-Instruct) · [Conversion](https://huggingface.co/mlx-community/Qwen2.5-Coder-1.5B-Instruct-4bit)
- Hugging Face Tokenizers 0.23.3, Apache License 2.0. The bundle uses the native extension with a minimal Python import. [Source](https://github.com/huggingface/tokenizers)
- MLX and MLX Metal 0.32.5, copyright Apple Inc., MIT. [Source](https://github.com/ml-explore/mlx)

The bundled copies of native libraries have app-relative install names and local signatures. See Apache-2.0.txt and MLX-MIT.txt for license terms. Both NightCity adapters were trained separately on project-authored synthetic examples. No user code or third-party mod was used for training.
