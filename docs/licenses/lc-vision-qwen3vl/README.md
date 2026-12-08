# LC Vision model requirement

LC Vision searches its `LLM` model paths recursively and only registers a vision model when a model GGUF and an `mmproj` GGUF are in the same directory. The Krea 2 text-encoder `.safetensors` is not a substitute for this pair.

The smallest curated option matching the installed LC Vision Loader is:

- Model: [`Qwen3-VL-4B-Instruct-c_abliterated-v2.Q4_K_M.gguf`](https://huggingface.co/mradermacher/Qwen3-VL-4B-Instruct-c_abliterated-v2-GGUF/blob/main/Qwen3-VL-4B-Instruct-c_abliterated-v2.Q4_K_M.gguf)
- Projector: [`Qwen3-VL-4B-Instruct-c_abliterated-v2.mmproj-f16.gguf`](https://huggingface.co/mradermacher/Qwen3-VL-4B-Instruct-c_abliterated-v2-GGUF/blob/main/Qwen3-VL-4B-Instruct-c_abliterated-v2.mmproj-f16.gguf)
- Repository: [mradermacher/Qwen3-VL-4B-Instruct-c_abliterated-v2-GGUF](https://huggingface.co/mradermacher/Qwen3-VL-4B-Instruct-c_abliterated-v2-GGUF)
- License listed by that repository: Apache-2.0. Check the repository card/files and applicable upstream Qwen terms before redistribution.
- Approximate combined weight size reported by the installed LC Vision download list: 3.3 GB.
- Expected ComfyUI location: `models/LLM/` (keep the two files together).

This pair is a recommendation from LC Vision's own curated model list, not an APEX-created model. No files were downloaded for this record. The installed loader will validate and pair the files by folder and filename when they are supplied.
