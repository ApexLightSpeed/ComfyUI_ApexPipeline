/* Widget binding: ComfyUI widgets stay the serialized/execution backing.
   The DOM surface reads/writes widget values; native widgets are hidden, never removed. */

export function widget(node, name) {
  return (node.widgets || []).find((w) => w.name === name) || null;
}

export function getW(node, name, fallback = undefined) {
  const w = widget(node, name);
  return w ? w.value : fallback;
}

export function setW(node, name, value) {
  const w = widget(node, name);
  if (!w || w.value === value) return false;
  w.value = value;
  if (typeof w.callback === "function") {
    try { w.callback(value, window.app?.canvas, node); } catch { /* host callback is best-effort */ }
  }
  node.setDirtyCanvas?.(true, true);
  window.app?.canvas?.setDirty?.(true, true);
  return true;
}

export function comboOptions(node, name) {
  const w = widget(node, name);
  const vals = w?.options?.values;
  return Array.isArray(vals) ? vals : (typeof vals === "function" ? vals() : []);
}

/* Hide native widgets in BOTH renderers (verified pattern: hidden flag + options.hidden).
   Serialization stays on: widgets_values remains the execution contract. */
export function hideNativeWidgets(node, except = null) {
  for (const w of node.widgets || []) {
    if (w === except || w._apxSurface) continue;
    w.hidden = true;
    w.options = { ...(w.options || {}), hidden: true };
  }
}

/* Durable per-node UI state (serialized verbatim by the host into the workflow). */
export function uiProps(node) {
  node.properties = node.properties || {};
  if (!node.properties.apex_ui || typeof node.properties.apex_ui !== "object") {
    node.properties.apex_ui = {};
  }
  return node.properties.apex_ui;
}

export function parseJson(text, fallback) {
  try {
    const v = JSON.parse(String(text ?? ""));
    return v == null ? fallback : v;
  } catch {
    return fallback;
  }
}

/* Model paths sent to the backend are canonical forward-slash relative values.
   Legacy workflow values with Windows separators remain loadable and are
   normalized when selected or written back. */
export function normalizeModelPath(value) {
  return String(value ?? "").replace(/\\/g, "/");
}

/* ComfyUI validates a combo against the EXACT strings in its list (on Windows: backslashes for files inside folders).
   So a stored value is never rewritten to forward slashes; instead a value that differs only by separator (or case of the
   separator) is mapped onto the real option spelling, and values that are already valid options are left alone. */
const MODEL_PATH_WIDGETS = new Set([
  "model_file", "text_encoder", "vae", "upscale_model", "sam3_model", "model_name", "lora", "edit_lora",
]);

export function normalizeModelWidgetPaths(node) {
  let changed = 0;
  for (const name of MODEL_PATH_WIDGETS) {
    const w = widget(node, name);
    if (!w || typeof w.value !== "string") continue;
    const options = comboOptions(node, name).filter((o) => typeof o === "string");
    if (!options.length || options.includes(w.value)) continue;
    const wanted = normalizeModelPath(w.value);
    const match = options.find((o) => normalizeModelPath(o) === wanted);
    if (match && match !== w.value) { w.value = match; changed += 1; }
  }
  if (changed) node.setDirtyCanvas?.(true, true);
  return changed;
}

/* ---- model-file combos: only what is on disk, with real folders ---------------------------------------------- */
const FILE_EXT = /\.(safetensors|sft|gguf|ckpt|pt|pth|bin|onnx)\b/i;
const DOWNLOAD = /^\s*(⬇|download\b)/i;
const BUILTIN = /^\s*(★|from checkpoint\s*$|none\s*$|recommended\b)/i;

/* Split a combo's options into files on disk and the loader's own suggestions (recommended / from checkpoint / none).
   Download entries are dropped entirely. Returns null when the combo is not a model-file list. */
export function splitModelOptions(values) {
  const list = (Array.isArray(values) ? values : []).filter((v) => typeof v === "string" && v);
  if (!list.some((v) => FILE_EXT.test(v) || DOWNLOAD.test(v) || BUILTIN.test(v))) return null;
  const local = [], builtins = [];
  for (const v of list) {
    if (DOWNLOAD.test(v)) continue;
    if (BUILTIN.test(v)) { builtins.push(v); continue; }
    if (v.startsWith("UNAVAILABLE")) continue;
    local.push(v);
  }
  return { local, builtins };
}

export function isModelFileValue(v) { return typeof v === "string" && (DOWNLOAD.test(v) || BUILTIN.test(v)); }

/* File combo values -> picker items with a real folder path. `value` is the canonical forward-slash identity used by the
   picker; `raw` is the exact option string ComfyUI expects and is what must be written back to the widget. */
export function fileItems(values, current) {
  const list = [];
  const seen = new Set();
  for (const raw of Array.isArray(values) ? values : []) {
    if (typeof raw !== "string" || !raw) continue;
    const value = normalizeModelPath(raw);
    if (seen.has(value)) continue;
    seen.add(value);
    const slash = value.lastIndexOf("/");
    list.push({ value, raw, label: slash >= 0 ? value.slice(slash + 1) : value, folder: slash >= 0 ? value.slice(0, slash) : "", missing: false });
  }
  const selected = normalizeModelPath(current);
  if (selected && !seen.has(selected) && !isModelFileValue(current)) {
    const slash = selected.lastIndexOf("/");
    list.push({ value: selected, raw: String(current), label: slash >= 0 ? selected.slice(slash + 1) : selected,
      folder: slash >= 0 ? selected.slice(0, slash) : "", missing: true });
  }
  return list;
}

export function comboItems(node, name) {
  const values = comboOptions(node, name);
  const split = splitModelOptions(values);
  if (!split) return values.map((value) => ({ value, raw: value, label: String(value) }));
  return fileItems(split.local, getW(node, name));
}

/* The loader's own built-in choices (recommended / from checkpoint / none), kept behind a small toggle in the picker. */
export function comboBuiltins(node, name) {
  const split = splitModelOptions(comboOptions(node, name));
  return split ? split.builtins.map((v) => ({ value: v, raw: v, label: v.replace(/^★\s*/, "★ ") })) : [];
}

export function familyBadge(name) {
  const n = String(name || "").toLowerCase();
  if (n.includes("krea")) return "Krea";
  if (n.includes("flux")) return "FLUX";
  if (n.includes("qwen")) return "Qwen";
  if (n.includes("sd3") || n.includes("sd3.5")) return "SD3";
  if (n.includes("sdxl") || n.includes("xl")) return "XL";
  if (n.includes("wan")) return "Wan";
  if (n.includes("chroma")) return "Chroma";
  return "";
}