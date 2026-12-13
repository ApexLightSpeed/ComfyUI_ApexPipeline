/* A Civitai search link, and nothing else. APEX never fetches, caches, scrapes or downloads here: the browser opens
   the page. Links only, filtered to upscale models, so a name you do not own is one click from its page.
   No imports: dev/test_modelhint.mjs loads this file straight from disk. */

export const CIVITAI_UPSCALER_SEARCH = "https://civitai.com/search/models?sortBy=models_v9&types=Upscaler";

const MODEL_EXT = /\.(safetensors|sft|ckpt|pth|pt|onnx|bin|gguf)$/i;

export function civitaiUpscalersUrl(modelFile) {
  const raw = String(modelFile || "").trim();
  // "— LC VOSR2 (today) —" is the built-in path, not a file you could search for.
  if (!raw || raw.startsWith("—") || raw.startsWith("-")) return CIVITAI_UPSCALER_SEARCH;
  const stem = raw.split(/[\\/]/).pop().replace(MODEL_EXT, "").replace(/[_-]+/g, " ").replace(/\s+/g, " ").trim();
  if (!stem) return CIVITAI_UPSCALER_SEARCH;
  return CIVITAI_UPSCALER_SEARCH + "&query=" + encodeURIComponent(stem);
}
