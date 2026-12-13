/* Which installed upscale model a style wants.
   This file names files; it never fetches one. APEX sends nothing and downloads nothing (ADR-006).
   The recommended files and their reasons are in docs/models/README.md.

   No network, no node names: dev/test_models.mjs loads this file straight from disk. */

/* The one combo entry that means "today's behaviour". stages.py holds the same string. */
export const NO_MODEL = "\u2014 none (today) \u2014";

/* role -> the file the docs recommend for it. The card names this file when it is not installed. */
export const ROLE_FILES = {
  anime: "4x-AnimeSharp.pth",
  photo: "4x-UltraSharpV2.pth",
  photo_texture: "4x_foolhardy_Remacri.pth",
  render3d: "4x-UltraSharpV2.pth",
};

const SUFFIX = /\.(safetensors|sft|ckpt|pt|pth|bin|gguf|onnx)$/i;

/* A real model file: a model suffix, and not the placeholder a models folder ships with. */
export function isModelFile(name) {
  const text = String(name || "");
  if (!SUFFIX.test(text)) return false;
  const base = baseName(text);
  return !/^put_/.test(base) && !/_here$/.test(base);
}

/* Folder and extension removed, lower case: 4x-UltraSharpV2.pth -> 4xultrasharpv2 */
function baseName(name) {
  return String(name || "").split(/[\\/]/).pop().replace(/\.[a-z0-9]+$/i, "").toLowerCase();
}

/* The first installed file that matches the first pattern, in pattern order. "" when nothing matches.
   `options` is a combo's own list, so nothing is assumed about what is on disk. */
export function pickModel(options, patterns) {
  const files = (options || []).filter(isModelFile);
  for (const pattern of patterns || []) {
    const want = String(pattern).toLowerCase();
    const hit = files.find((name) => baseName(name).includes(want));
    if (hit) return hit;
  }
  return "";
}
