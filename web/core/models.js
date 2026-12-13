/* Which installed upscale model a style wants.
   This file names files; it never fetches one. APEX sends nothing and downloads nothing (ADR-006).
   The recommended files and their reasons are in docs/models/README.md.

   No network, no node names: dev/test_models.mjs loads this file straight from disk. */

/* The one combo entry that means "today's behaviour". stages.py holds the same string. */
export const NO_MODEL = "\u2014 none (today) \u2014";

/* role -> the file the docs recommend for it, and why. Used for the "not installed" line. */
export const ROLE_FILES = {
  anime: { file: "4x-AnimeSharp.pth", why: "keeps line art crisp and does not crunch flat colour", licence: "CC BY-NC-SA 4.0" },
  anime_light: { file: "RealESRGAN_x4plus_anime_6B.pth", why: "light and stable on flat colour", licence: "BSD-3-Clause" },
  photo: { file: "4x-UltraSharpV2.pth", why: "texture without the etched look of 4x-UltraSharp v1", licence: "CC BY-NC-SA 4.0" },
  photo_texture: { file: "4x_foolhardy_Remacri.pth", why: "the best weave and pore recovery", licence: "CC BY-NC-SA 4.0" },
  render3d: { file: "4x-UltraSharpV2.pth", why: "clean CGI edges, no invented grain", licence: "CC BY-NC-SA 4.0" },
  face: { file: "4xFaceUpSharpDAT.pth", why: "a face-trained model for the texture step", licence: "see the model page" },
};

const SUFFIX = /\.(safetensors|sft|ckpt|pt|pth|bin|gguf|onnx)$/i;

/* A real model file: a model suffix, and not the placeholder a models folder ships with. */
export function isModelFile(name) {
  const text = String(name || "");
  if (!SUFFIX.test(text)) return false;
  const base = baseName(text);
  return !/^put_/.test(base) && !/_here$/.test(base) && !/^(readme|license|licence)$/.test(base);
}

/* Folder and extension removed, lower case: 4x-UltraSharpV2.pth -> 4xultrasharpv2 */
export function baseName(name) {
  return String(name || "").split(/[\\/]/).pop().replace(/\.[a-z0-9]+$/i, "").toLowerCase();
}

function matches(base, pattern) {
  if (pattern instanceof RegExp) return pattern.test(base);
  return base.includes(String(pattern).toLowerCase());
}

/* The first installed file that matches the first pattern, in pattern order. "" when nothing matches.
   `options` is a combo's own list, so nothing is assumed about what is on disk. */
export function pickModel(options, patterns) {
  const files = (options || []).filter(isModelFile);
  for (const pattern of patterns || []) {
    const hit = files.find((name) => matches(baseName(name), pattern));
    if (hit) return hit;
  }
  return "";
}
