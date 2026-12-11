/* "Reuse settings" planning: pure functions, no imports, no DOM.
   The card code (reuse.js) applies what these return; the offline test (dev/test_reuse.mjs) checks them directly.
   The exact source is the graph APEX Save (and Canvas drafts) embed in the PNG: item.apex holds the Studio and Canvas
   widget values. Images without it fall back to what their text metadata recorded (prompt, seed, sampler, LoRA tags).
   Every file name is matched against what is installed here; whatever isn't found is left as it was and reported. */

export const MODEL_EXT = /\.(safetensors|sft|ckpt|pt|pth|bin|gguf)$/i;
export const fileKey = (v) => String(v || "").replace(/\\/g, "/").trim().toLowerCase();
export const fileLabel = (v) => String(v || "").split(/[\\/]/).pop().replace(MODEL_EXT, "");

export function matchInstalledLora(file, installed) {
  if (!installed.length) return { value: file, state: "unchecked" };
  if (installed.includes(file)) return { value: file, state: "exact" };
  const want = fileKey(file), base = want.split("/").pop(), stem = base.replace(MODEL_EXT, "");
  const byPath = installed.find((n) => fileKey(n) === want);
  if (byPath) return { value: byPath, state: "found" };
  const byName = installed.filter((n) => fileKey(n).split("/").pop() === base);
  if (byName.length === 1) return { value: byName[0], state: "found" };
  const byStem = installed.filter((n) => fileKey(n).split("/").pop().replace(MODEL_EXT, "") === stem);
  if (byStem.length === 1) return { value: byStem[0], state: "found" };
  return { value: file, state: byName.length > 1 || byStem.length > 1 ? "ambiguous" : "missing" };
}

export const notFound = (hit) => hit.state === "missing" || hit.state === "ambiguous";

export function canvasValuesFor(item) {
  const exact = item?.apex?.canvas;
  if (exact) return { values: { ...exact }, exact: true };
  const values = { prompt: item?.prompt, negative_prompt: item?.negative, seed: item?.seed, steps: item?.steps, cfg: item?.cfg,
    sampler_name: item?.sampler, scheduler: item?.scheduler };
  const m = /^(\d+)x(\d+)$/.exec(item?.size || "") || (item?.w ? [null, item.w, item.h] : null);
  if (m) { values.width = Number(m[1]); values.height = Number(m[2]); }
  return { values, exact: false };
}

export function loraSourceFor(item) {
  const saved = item?.apex?.canvas?.lora_rows;
  if (typeof saved === "string") {
    try {
      const rows = JSON.parse(saved);
      if (Array.isArray(rows)) {
        return { exact: true, rows: rows.filter((r) => r && typeof r === "object" && r.lora)
          .map((r) => ({ ...r, file: String(r.lora), wasOn: r.on !== false })) };
      }
    } catch { /* fall back to the text metadata */ }
  }
  const known = (Array.isArray(item?.lora_rows) ? item.lora_rows : []).filter((r) => r && r.file);
  return { exact: false, rows: known.map((r) => ({ file: String(r.file), name: r.name, strength: r.strength, wasOn: true })) };
}

/* The Canvas widget values to write, and whether the saved seed must be kept.
   An exact copy also clears the negative prompt; text-only reuse never wipes it. */
export function planCanvas(item, { comboOptions = () => [] } = {}) {
  const { values: raw, exact } = canvasValuesFor(item || {});
  const values = {};
  for (const [key, value] of Object.entries(raw)) {
    if (key === "lora_rows") continue;
    if (value === undefined || value === null) continue;
    if (value === "" && !(exact && key === "negative_prompt")) continue;
    if ((key === "sampler_name" || key === "scheduler") && !comboOptions(key).includes(value)) continue;
    values[key] = value;
  }
  return { values, exact, keepSeed: values.seed !== undefined && values.seed !== null };
}

/* The LoRA rows to write. A file that is not installed is added but switched off: a switched-on missing file would
   stop the run. Other fields on a saved row (trigger words and so on) are kept. */
export function planLoraRows(item, installed = []) {
  const { exact, rows: source } = loraSourceFor(item || {});
  const left = [];
  const rows = source.map((r) => {
    const hit = matchInstalledLora(r.file, installed);
    const usable = !notFound(hit);
    if (!usable) left.push(`LoRA ${fileLabel(r.name || r.file)}`);
    const { file, name, wasOn, ...keep } = r;
    const strength = Number(r.strength);
    return { ...keep, on: usable && wasOn, lora: hit.value,
      strength: Number.isFinite(strength) ? Math.round(strength * 100) / 100 : 1 };
  });
  return { exact, rows, left, on: rows.filter((r) => r.on).length };
}

export const STUDIO_FILES = { model_file: "diffusion model", text_encoder: "text encoder", vae: "VAE" };

/* The Studio widget values to write. A file that is not installed leaves the current one alone and is reported. */
export function planStudio(saved, optionsFor = () => []) {
  const values = {}, left = [];
  for (const [key, want] of Object.entries(saved || {})) {
    const options = optionsFor(key).map(String);
    if (key in STUDIO_FILES) {
      if (!options.length) { values[key] = want; continue; }      // list unavailable: keep the saved name
      const hit = matchInstalledLora(String(want), options);
      if (notFound(hit)) left.push(`${STUDIO_FILES[key]} ${fileLabel(want)}`); else values[key] = hit.value;
    } else if (options.includes(want)) values[key] = want;
  }
  return { values, left };
}

export function reuseMessage(report) {
  const left = report.left.length ? ` Not installed here, so left as it was: ${report.left.join(", ")}.` : "";
  if (report.exact) {
    const parts = ["Canvas", `${report.loras || 0} LoRA${report.loras === 1 ? "" : "s"}`];
    if (report.studio) parts.push("model, text encoder and VAE");
    else parts.push("(no APEX Studio card found, so the model was not changed)");
    return `Reused this image's settings: ${parts.join(", ")}.${left}`;
  }
  const loras = report.loras ? ` and ${report.loras} LoRA${report.loras === 1 ? "" : "s"}` : "";
  return `Reused the prompt, seed and sampler${loras}. This image has no saved workflow, so its model and VAE could not be restored.${left}`;
}
