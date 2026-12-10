/* APEX Noir surfaces. Every control edits the node's own serialized ComfyUI widgets, so workflows stay
   portable and API-exportable. Layout and behaviour per node live here; the engine never does. */

import { h, plate, field, textArea, textInput, numeral, toggle, setToggle, note, button, iconButton, row, emptyState,
  imageUrl, icon, pickerTrigger, segmented, setSegmented, strengthBar } from "./core/dom.js";
import { getW, setW, comboOptions, comboItems, comboBuiltins, splitModelOptions, isModelFileValue, normalizeModelPath } from "./core/binding.js";
import { createCompare } from "./core/compare.js";
import { openPicker } from "./core/picker.js";
import { openLibrary, stars, toast } from "./library.js";
import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";

/* ------------------------------------------------------------------ specs */
const L_AP = { lora: "AnyPaint LoRA", lora_strength: "AnyPaint strength", steps: "Steps", sampler_name: "Sampler", scheduler: "Scheduler",
  crop_to_mask: "Crop to mask", padding: "Context padding", inpaint_resolution: "Redraw resolution", boundary_px: "Blend boundary",
  vlm_reference: "Image reference", composite: "Composite" };
const AP_MAIN = ["lora", "lora_strength", "steps", "sampler_name", "scheduler"];
const AP_ADV = ["crop_to_mask", "padding", "inpaint_resolution", "boundary_px", "vlm_reference", "composite"];
const L_FIX = { target: "What to find", area_prompt: "Area prompt (optional)", sam3_model: "SAM 3 model", threshold: "Detection threshold", denoise: "Denoise",
  blend: "Blend", feather: "Feather", grow: "Mask growth", padding: "Context padding", inpaint_resolution: "Redraw resolution", cfg: "Guidance",
  steps: "Steps (0 = from Canvas)", tone_match: "Tone match" };
const FIX_SECTIONS = [
  ["Target", "found by name", ["target", "area_prompt", "sam3_model", "threshold"]],
  ["Redraw", "low = subtle, high = bigger change", ["denoise", "blend", "feather", "grow", "padding"]],
  ["Advanced", "", ["inpaint_resolution", "cfg", "steps", "tone_match"], true],
];

const SURFACE = {
  ApexStudio: {
    kind: "studio", width: 500, minHeight: 600, art: "./art/apex-flow-matrix.jpg",
    sections: [
      ["Studio profile", "", ["base_model", "goal"]],
      ["Model files", "", ["model_file", "text_encoder", "vae"]],
      ["Performance", "", ["speed_ups", "attention", "fp16_accumulation", "step_cache", "torch_compile", "qwen21_cache", "clip_type", "spectrum"], true],
    ],
    labels: { base_model: "Model family", goal: "Optimization goal", model_file: "Diffusion model", text_encoder: "Text encoder", vae: "VAE", speed_ups: "Speed profile", attention: "Attention backend", fp16_accumulation: "FP16 accumulation", step_cache: "Step cache", torch_compile: "Torch compile", qwen21_cache: "Qwen cache", clip_type: "Encoder type", spectrum: "Spectrum" },
  },
  ApexImageIn: { kind: "studio", width: 500, minHeight: 520, art: "./art/apex-flow-matrix.jpg",
    sections: [["Picture", "gives the fix steps context", ["prompt"]],
      ["Sampler defaults", "for the fix steps", ["seed", "steps", "detailer_steps", "cfg", "sampler_name", "scheduler"]]],
    labels: { prompt: "What the picture shows", seed: "Seed", steps: "Steps", detailer_steps: "Detailer steps", cfg: "Guidance", sampler_name: "Sampler", scheduler: "Scheduler" },
    message: "Connect any image (for example ComfyUI's Load Image) and APEX Studio's pipe." },
  ApexCanvas: { kind: "canvas", width: 540, minHeight: 760, art: "./art/apex-flow-matrix.jpg", sections: [], labels: {} },
  ApexFaceFix: { kind: "stage", width: 520, minHeight: 700, art: "./art/apex-flow-detailer.jpg", seed: "seed", sections: FIX_SECTIONS, labels: L_FIX,
    message: "Needs a SAM 3 model file in your models folder." },
  ApexEyeFix: { kind: "stage", width: 520, minHeight: 700, art: "./art/apex-flow-detailer.jpg", seed: "seed", sections: FIX_SECTIONS, labels: L_FIX,
    message: "Eyes are found automatically. Keep denoise low." },
  ApexHandFix: { kind: "stage", width: 520, minHeight: 700, art: "./art/apex-flow-detailer.jpg", seed: "seed", sections: FIX_SECTIONS, labels: L_FIX,
    message: "Hands usually need a higher denoise than faces." },
  ApexDetailer: { kind: "stage", width: 520, minHeight: 700, art: "./art/apex-flow-detailer.jpg", seed: "seed", sections: FIX_SECTIONS, labels: L_FIX,
    message: "Name what to fix: “teeth”, “jewelry”, “left hand”. Separate several with commas." },
  ApexInpaint: { kind: "edit", width: 520, minHeight: 700, art: "./art/apex-flow-matrix.jpg", seed: "seed",
    sections: [["Edit", "White mask = repaint, black = keep", ["prompt"]], ["AnyPaint", "", AP_MAIN], ["Advanced", "", AP_ADV, true]],
    labels: { prompt: "What should appear", ...L_AP } },
  ApexOutpaint: { kind: "edit", width: 520, minHeight: 740, art: "./art/apex-flow-matrix.jpg", seed: "seed",
    sections: [["Frame", "grow each edge, % of picture", ["left", "top", "right", "bottom", "aspect", "snap_to", "max_megapixels"]],
      ["Continuation", "", ["prompt"]], ["AnyPaint", "", AP_MAIN], ["Advanced", "", AP_ADV, true]],
    labels: { left: "Left %", top: "Top %", right: "Right %", bottom: "Bottom %", aspect: "Canvas ratio", snap_to: "Snap to", max_megapixels: "Max megapixels", prompt: "Continuation prompt", ...L_AP } },
  ApexIdentityEdit: { kind: "edit", width: 530, minHeight: 700, art: "./art/apex-flow-detailer.jpg", seed: "seed",
    sections: [["Identity", "", ["prompt", "edit_lora", "edit_lora_strength"]],
      ["Reference control", "", ["identity_strength", "scene_strength", "ref_position", "ref_position_a", "fit_mode"]],
      ["Sampling", "", ["width", "height", "steps", "detailer_steps", "cfg", "sampler_name", "scheduler", "speed_boost"]],
      ["Grounding", "", ["grounding_px", "system_prompt"], true]],
    labels: { prompt: "Edit instruction", edit_lora: "Identity-edit LoRA", edit_lora_strength: "LoRA strength", identity_strength: "Identity strength", scene_strength: "Scene strength", ref_position: "Identity placement", ref_position_a: "Target placement", fit_mode: "Source fit", width: "Output width", height: "Output height", steps: "Steps", detailer_steps: "Detailer steps", cfg: "Guidance", sampler_name: "Sampler", scheduler: "Scheduler", speed_boost: "Speed boost", grounding_px: "Grounding context", system_prompt: "System prompt" },
    message: "Needs comfyui-krea2edit and the Krea 2 identity-edit LoRA." },
  ApexMask: { kind: "mask", width: 500, minHeight: 640, art: "./art/apex-flow-matrix.jpg",
    sections: [["Segmentation", "", ["prompt", "engine", "sam3_model", "sam3_threshold", "max_objects"]],
      ["Edge treatment", "", ["refine", "edge_erode", "edge_dilate", "black_point", "white_point", "max_megapixels", "preview_view"], true]],
    labels: { prompt: "Describe what to mask", engine: "Engine", sam3_model: "SAM 3 model", sam3_threshold: "Threshold", max_objects: "Max regions", refine: "Edge refinement", edge_erode: "Erode", edge_dilate: "Dilate", black_point: "Black point", white_point: "White point", max_megapixels: "Max megapixels", preview_view: "Preview" } },
  ApexUpscale: { kind: "edit", width: 520, minHeight: 640, art: "./art/apex-flow-archive.jpg", seed: "seed",
    sections: [["Resolution", "protects redrawn faces, eyes and hands", ["upscale_by", "color_alignment"]], ["Tiling", "", ["tile_size", "vae_tile_size"], true]],
    labels: { upscale_by: "Scale", color_alignment: "Color alignment", tile_size: "Image tile", vae_tile_size: "VAE tile" } },
  ApexVisionPrompt: { kind: "studio", width: 510, minHeight: 650, art: "./art/apex-flow-matrix.jpg",
    sections: [["Prompt", "", ["prompt_text", "preset", "style_tag", "custom_system_prompt"]],
      ["Vision model", "", ["model_name", "device", "n_gpu_layers", "n_ctx", "n_batch", "max_tokens", "temperature", "top_p", "seed"]]],
    labels: { prompt_text: "Prompt to refine", preset: "Enhancement style", style_tag: "Visual style", custom_system_prompt: "System prompt override", model_name: "Vision model", device: "Device", n_gpu_layers: "GPU layers", n_ctx: "Context length", n_batch: "Batch size", max_tokens: "Max tokens", temperature: "Temperature", top_p: "Top-p", seed: "Seed" },
    message: "Optional. Needs a local vision GGUF model with its mmproj file." },
  ApexReview: { kind: "review", width: 460, minHeight: 330, art: "./art/apex-flow-archive.jpg", sections: [] },
  ApexPreview: { kind: "preview", width: 500, minHeight: 420, sections: [] },
  ApexSave: { kind: "output", width: 520, minHeight: 640, art: "./art/apex-flow-archive.jpg",
    sections: [["Save", "", ["filename", "folder", "format", "quality"]], ["Metadata", "", ["embed_workflow", "embed_civitai", "hash_resources"]]],
    labels: { filename: "File name", folder: "Folder (inside output)", format: "Format", quality: "Quality (jpeg/webp)", embed_workflow: "Embed workflow", embed_civitai: "Civitai-style parameters", hash_resources: "Hash models and LoRAs (Civitai links)" } },
};
export const SURFACES = SURFACE;

/* ------------------------------------------------------------------ generic controls */
const widget = (node, name) => (node.widgets || []).find((w) => w.name === name);
const PICKER_NAMES = new Set(["model_file", "text_encoder", "vae", "sam3_model", "lora", "edit_lora", "model_name", "upscale_model"]);

function control(ctrl, name, refreshers, label) {
  const node = ctrl.node;
  const w = widget(node, name);
  if (!w) return null;
  const value = w.value;
  const opts = comboOptions(node, name);
  if (Array.isArray(opts) && opts.length) {
    const display = (v) => String(v ?? "").replace(/^⬇ Download: /, "Download · ").replace(/\\/g, "/");
    const isFileCombo = !!splitModelOptions(opts);
    if (isFileCombo || opts.length > 14 || PICKER_NAMES.has(name)) {
      const trigger = pickerTrigger(display(value), () => {
        // Model-file lists show only what is on disk, browsable by folder. The loader's own suggestions
        // (recommended / from checkpoint / none) stay behind a small toggle; download entries are not shown.
        openPicker({ anchor: trigger, title: label, items: comboItems(node, name), extras: isFileCombo ? comboBuiltins(node, name) : [],
          current: normalizeModelPath(getW(node, name) ?? ""), signal: ctrl.signal,
          emptyText: isFileCombo ? "No model files found in your ComfyUI model folders." : "No matches",
          onPick: (raw) => { setW(node, name, raw); trigger._apxSet(display(raw)); ctrl.contentChanged(); } });   // raw = exact option string
      }, { placeholder: "Select…", title: w.options?.tooltip || label });
      refreshers.push(() => trigger._apxSet(display(w.value)));
      return trigger;
    }
    const select = h("select", { class: "apx-text apx-select", "aria-label": label, title: w.options?.tooltip || label });
    const values = [...opts];
    if (value != null && !values.some((item) => String(item) === String(value))) values.unshift(value);
    for (const option of values) select.append(h("option", { value: String(option) }, display(option)));
    select.value = String(value ?? "");
    select.addEventListener("change", () => setW(node, name, select.value));
    select._apxSet = (v) => { if (![...select.options].some((item) => item.value === String(v))) select.add(h("option", { value: String(v) }, String(v))); select.value = String(v ?? ""); };
    refreshers.push(() => select._apxSet(w.value));
    return select;
  }
  if (typeof value === "boolean") {
    const btn = toggle(value, (on) => setW(node, name, on), { label, title: w.options?.tooltip || label });
    refreshers.push(() => setToggle(btn, !!w.value));
    return btn;
  }
  if (typeof value === "number") {
    const int = Number.isInteger(value) && !(w.options?.step && w.options.step < 1);
    // options.step can be the legacy "x10" UI step (INT step 1 -> 10), which snapped 100 to 101 on Quality. Prefer step2, ints use 1.
    const realStep = w.options?.step2 ?? (int ? 1 : (w.options?.step ?? 0.01));
    const num = numeral(value, (v) => setW(node, name, v), {
      min: w.options?.min ?? 0, max: w.options?.max ?? (int ? 2147483647 : 100), step: realStep,
      decimals: int ? 0 : (realStep >= 0.1 ? 1 : 2), title: w.options?.tooltip || label });
    refreshers.push(() => num._apxSet(w.value));
    return num;
  }
  const multiline = !!w.options?.multiline || /prompt|instruction|description/i.test(name);
  const text = multiline
    ? textArea(value, (v) => setW(node, name, v), { rows: name.includes("negative") || name === "area_prompt" ? 2 : 4, placeholder: "Enter text…", title: label })
    : textInput(value, (v) => setW(node, name, v), { placeholder: "Enter value…", title: label });
  refreshers.push(() => { if (document.activeElement !== text) text.value = w.value ?? ""; });
  return text;
}

function companionOf(node, name) {
  const list = node.widgets || [];
  const i = list.findIndex((w) => w.name === name);
  const next = list[i + 1];
  return next && /control/i.test(next.name) ? next : null;
}

function seedControl(ctrl, name, refreshers) {
  const node = ctrl.node;
  const num = control(ctrl, name, refreshers, "Seed");
  const comp = companionOf(node, name);
  const dice = iconButton("dice", () => { setW(node, name, Math.floor(Math.random() * 4294967295)); num._apxSet?.(getW(node, name)); }, { title: "New random seed" });
  // If the host gives the seed no "control after generate" widget (the Nodes 2.0 renderer may not), the lock is kept by APEX
  // itself (ctrl.props.seedLocked) and apex.js re-rolls the seed after queueing when it is unlocked.
  const locked = () => (comp ? comp.value === "fixed" : ctrl.props.seedLocked !== false);
  const lock = iconButton("lock", () => {
    if (comp) comp.value = comp.value === "fixed" ? "randomize" : "fixed";
    else ctrl.props.seedLocked = !locked();
    paint();
  }, { title: "Lock seed (fixed) / unlock (randomize after each run)" });
  const paint = () => { const on = locked(); lock.classList.toggle("is-active", on); lock.setAttribute("aria-pressed", String(on)); lock.title = on ? "Seed is LOCKED: same seed every run (cached stages stay cached). Click to randomize after each run." : "Seed RANDOMIZES after each run. Click to lock."; };
  refreshers.push(paint); paint();
  return h("div", { class: "apx-seedrow" }, num, dice, lock);
}

const queueRaw = (ctrl) => { ctrl.flushInputs(); app.queuePrompt?.(0, 1); };
/* Run only up to this card (ComfyUI partial execution). Older front-ends ignore the node list and run everything. */
const queueTo = (ctrl) => {
  ctrl.flushInputs();
  try { app.queuePrompt?.(0, 1, [String(ctrl.node.id)]); } catch { app.queuePrompt?.(0, 1); }
};

/* Stage buttons must never regenerate the picture: ask core/continuity.js to send each Canvas the seed its last run
   really used, so the Canvas stays cached and only the stage you touched (and what follows it) runs. */
function freezeCanvas() { app.__apexFreeze = true; }
const queue = (ctrl) => { freezeCanvas(); queueRaw(ctrl); };

/* "Pause after this step": flips the Checkpoint wired to this node's pipe output. Flipping a checkpoint never re-runs
   anything before it, so you can inspect, re-roll, and then continue. */
function nextCheckpoint(node) {
  const links = app.graph?.links;
  for (const id of node.outputs?.[0]?.links || []) {
    const link = links instanceof Map ? links.get(id) : links?.[id];
    const target = link ? app.graph.getNodeById?.(link.target_id) : null;
    if (target && (target.comfyClass || target.type) === "ApexReview") return target;
  }
  return null;
}
/* true = the checkpoint after this node holds, false = it lets the run continue, null = no checkpoint wired. */
export function canvasHolding(node) {
  const cp = nextCheckpoint(node);
  return cp ? !getW(cp, "approved", false) : null;
}
/* true when any switched-on APEX Checkpoint in the graph is holding (anywhere in the pipeline). */
export function anyHolding() {
  return (app.graph?._nodes || []).some((n) => (n.comfyClass || n.type) === "ApexReview" && n.mode !== 4 && n.mode !== 2 && !getW(n, "approved", false));
}
function pauseToggle(ctrl, refreshers) {
  const btn = toggle(false, (on) => {
    const cp = nextCheckpoint(ctrl.node);
    if (!cp) { toast("Add an APEX Checkpoint after this step to use Pause"); paint(); return; }
    setW(cp, "approved", !on); cp._apxCtrl?.refresh(); ctrl.refresh?.();
  }, { label: "Pause after this step", title: "Stop the run right after this step so you can inspect it" });
  const hint = h("span", { class: "apx-modehint" });
  const paint = () => {
    const cp = nextCheckpoint(ctrl.node);
    setToggle(btn, cp ? !getW(cp, "approved", false) : false);
    hint.textContent = cp ? (getW(cp, "approved", false) ? "Run goes on to the next step" : "Run stops after this step") : "No Checkpoint wired after this step";
  };
  refreshers.push(paint); paint();
  return h("div", { class: "apx-seedrow" }, h("span", { class: "apx-field-label", style: { flex: "none" } }, "Pause after this step"), btn, hint);
}

function appendSection(ctrl, section, collapsed) {
  if (!collapsed) { ctrl.body.append(section.root); return; }
  const details = h("details", { class: "apx-plate apx-disclosure" });
  const summary = h("summary", { class: "apx-plate-head apx-disclosure-summary" });
  summary.append(...section.head.childNodes, h("span", { class: "apx-disclosure-chevron", "aria-hidden": "true" }, "⌄"));
  details.append(summary, section.body);
  details.addEventListener("toggle", () => ctrl.contentChanged(), { signal: ctrl.signal });
  ctrl.body.append(details);
}

function addSections(ctrl, spec, refreshers) {
  for (const [title, hint, fields, collapsed = false] of spec.sections || []) {
    const section = plate(title, { hint });
    let grid = null;
    for (const name of fields) {
      const label = spec.labels?.[name] || name.replaceAll("_", " ");
      const c = control(ctrl, name, refreshers, label);
      if (!c) continue;
      const w = widget(ctrl.node, name);
      const compact = typeof w?.value === "number" || typeof w?.value === "boolean";
      if (compact) {
        if (!grid) { grid = h("div", { class: "apx-grid2" }); section.body.append(grid); }
        grid.append(field(label, c));
      } else { grid = null; section.body.append(field(label, c)); }
    }
    appendSection(ctrl, section, collapsed);
  }
  if (spec.message) ctrl.body.append(note(spec.message, "muted"));
}

/* remember the last images a node showed, so a reloaded workflow still has its slider */
const rememberKey = "last";
const remembered = (ctrl) => ctrl.props[rememberKey] || {};
const remember = (ctrl, patch) => { ctrl.props[rememberKey] = { ...remembered(ctrl), ...patch }; };
/* Image lists reach the card as apex_<key> (the server renames them so ComfyUI draws no thumbnail of its own under
   the card, see previews.py); read the renamed key first and the plain one as a fallback. */
const firstImage = (msg, key) => {
  for (const k of ["apex_" + key, key]) {
    const v = msg?.[k] || msg?.ui?.[k] || msg?.output?.[k];
    if (Array.isArray(v) && v[0]?.filename) return v[0];
  }
  return null;
};
const abs = (descriptor) => (descriptor ? new URL(imageUrl(descriptor), window.location.href).href : "");

/* Liking a Canvas draft. Canvas saves each picture to output/APEX/drafts and the save reports the file against the card, so the
   heart knows which file it is liking. A liked draft is kept for good and listed under "Liked" in the library. */
async function libCall(path, body) {
  const response = await api.fetchApi("/apex/library" + path, body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : undefined);
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data?.error || `Library request failed (${response.status})`);
  return data;
}
const draftPath = (d) => (d && d.type === "output" && /^APEX\/drafts$/i.test(String(d.subfolder || "").replace(/\\/g, "/")) ? `APEX/drafts/${d.filename}` : "");

/* ------------------------------------------------------------------ stage / edit cards */
function buildStage(ctrl, spec) {
  const refreshers = [];
  const cmp = createCompare({ onResize: () => ctrl.contentChanged(), signal: ctrl.signal });
  const meta = h("span", { class: "apx-stage-meta" }, "waiting for a run");
  const orient = iconButton("swap", () => { cmp.setOrientation(cmp.orientation === "horizontal" ? "vertical" : "horizontal"); }, { title: "Switch slider direction" });
  const run = button("Run to here", () => { freezeCanvas(); queueTo(ctrl); }, { kind: "primary", iconName: "play", title: "Run every step up to this one. Unchanged earlier steps are cached, so only what changed runs." });
  const reroll = button("Re-roll this stage", () => {
    if (spec.seed) { setW(ctrl.node, spec.seed, Math.floor(Math.random() * 4294967295)); refreshers.forEach((r) => r()); }
    freezeCanvas(); queueTo(ctrl);
  }, { kind: "ghost", iconName: "dice", title: "New seed for this step only, then run up to here. Earlier steps stay as they are; later steps are not touched." });
  const box = plate("Before / after");
  box.body.append(h("div", { class: "apx-stagebox" }, cmp.root, h("div", { class: "apx-stage-actions" }, run, spec.seed ? reroll : null, orient, meta)));
  ctrl.body.append(box.root);
  if (spec.seed) {
    const sp = plate("Seed", { hint: "this stage's own seed" });
    sp.body.append(seedControl(ctrl, spec.seed, refreshers), null);
    ctrl.body.append(sp.root);
  }
  const flow = plate("Flow");
  flow.body.append(pauseToggle(ctrl, refreshers));
  ctrl.body.append(flow.root);
  addSections(ctrl, spec, refreshers);

  const showLast = () => {
    const last = remembered(ctrl);
    if (last.a && last.b) cmp.setImages(abs(last.a), abs(last.b));
  };
  ctrl.onExecuted = (msg) => {
    const a = firstImage(msg, "a_images"), b = firstImage(msg, "b_images");
    if (a && b) {
      remember(ctrl, { a, b });
      cmp.setImages(abs(a), abs(b));
      meta.textContent = new Date().toLocaleTimeString();
    }
  };
  showLast();
  ctrl.onRefresh(() => refreshers.forEach((r) => r()));
}

/* ------------------------------------------------------------------ style presets */
/* Starting points only (untested on a GPU). The fix stages reuse the same diffusion model + SAM 3, so a "style"
   is the redraw strength and the short area prompt. Nothing here changes the graph, only widget values. */
const STYLE_PRESETS = {
  photo: { label: "Photo", stages: { ApexFaceFix: { area_prompt: "natural look", denoise: 0.15 }, ApexEyeFix: { area_prompt: "", denoise: 0.15 }, ApexHandFix: { area_prompt: "", denoise: 0.3 } } },
  /* Photo · gentle: same as Photo, but the face and eye redraw starts from much less noise. Reasoning, not measurement:
     with Canvas's flow shift of 4, a denoise of 0.15 starts near 0.41 on the model's noise scale (shift*d / (1+(shift-1)*d)),
     and with ~9 detailer steps that leaves about one effective step to rebuild skin and lip texture, which tends to
     smooth it. 0.08 starts near 0.26. Test it against Photo with the before/after slider. */
  photo_gentle: { label: "Photo · gentle", stages: { ApexFaceFix: { area_prompt: "natural look", denoise: 0.08 }, ApexEyeFix: { area_prompt: "", denoise: 0.08 }, ApexHandFix: { area_prompt: "", denoise: 0.3 } } },
  anime: { label: "Anime", stages: { ApexFaceFix: { area_prompt: "clean anime face, consistent line art", denoise: 0.1 }, ApexEyeFix: { area_prompt: "anime eyes, clean highlights", denoise: 0.1 }, ApexHandFix: { area_prompt: "anime hand, clean line art", denoise: 0.25 } } },
  render3d: { label: "3D render", stages: { ApexFaceFix: { area_prompt: "3d rendered face, smooth shading", denoise: 0.12 }, ApexEyeFix: { area_prompt: "3d rendered eyes", denoise: 0.12 }, ApexHandFix: { area_prompt: "3d rendered hand", denoise: 0.25 } } },
};

function applyStylePreset(key) {
  const preset = STYLE_PRESETS[key];
  if (!preset) return 0;
  let touched = 0;
  for (const n of app.graph?._nodes || []) {
    const values = preset.stages[n.comfyClass || n.type];
    if (!values) continue;
    for (const [name, value] of Object.entries(values)) setW(n, name, value);
    n._apxCtrl?.refresh();
    touched++;
  }
  return touched;
}

function addStylePreset(ctrl) {
  const { node, body } = ctrl;
  const section = plate("Style preset");
  const current = node.properties?.apexStyle || "custom";
  const seg = segmented([...Object.entries(STYLE_PRESETS).map(([value, p]) => ({ value, label: p.label })), { value: "custom", label: "Custom" }], current, (value) => {
    node.properties = { ...(node.properties || {}), apexStyle: value };
    const n = applyStylePreset(value);
    msg.textContent = value === "custom" ? "" : (n ? `Set on ${n} fix card${n === 1 ? "" : "s"}. You can still edit each one.` : "No fix cards in this workflow.");
    ctrl.contentChanged();
  }, { title: "Art style" });
  const msg = h("div", { class: "apx-modehint" }, "");
  section.body.append(seg, msg);
  body.append(section.root);
}

/* ------------------------------------------------------------------ canvas */
const RATIOS = [["1:1", 1, 1], ["4:5", 4, 5], ["3:4", 3, 4], ["2:3", 2, 3], ["9:16", 9, 16], ["5:4", 5, 4], ["4:3", 4, 3], ["3:2", 3, 2], ["16:9", 16, 9]];

function buildCanvas(ctrl) {
  const node = ctrl.node, refreshers = [];
  const label = (n) => ({ prompt: "Prompt", negative_prompt: "Negative prompt", width: "Width", height: "Height", steps: "Steps", detailer_steps: "Detailer steps", cfg: "Guidance", sampler_name: "Sampler", scheduler: "Scheduler", speed_boost: "Speed boost (auto)", grow_at_step: "Grow at step", flow_shift: "Flow shift" }[n] || n);

  // ---- prompt
  const prompt = plate("Prompt");
  const pBox = control(ctrl, "prompt", refreshers, "Prompt");
  pBox.rows = 5;
  const negWrap = h("div", { hidden: !(getW(node, "negative_prompt", "") || "").trim() });
  negWrap.append(field("Negative prompt", control(ctrl, "negative_prompt", refreshers, "Negative prompt")));
  const lib = button("Prompt library", () => openLibrary({ tab: "prompts", onUsePrompt: (p) => applyPrompt(node, p), onReuseImage: (it) => reuseImage(node, it) }), { kind: "ghost", iconName: "archive", title: "Pick from your saved prompts" });
  const saveP = button("Save", async () => {
    const text = (getW(node, "prompt", "") || "").trim();
    if (!text) { toast("Write a prompt first"); return; }
    await api.fetchApi("/apex/library/prompts", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text, negative: getW(node, "negative_prompt", "") }) });
    toast("Saved to your prompt library");
  }, { kind: "ghost", iconName: "save", title: "Save this prompt to the library" });
  const negBtn = button("Negative", () => { negWrap.hidden = !negWrap.hidden; ctrl.contentChanged(); }, { kind: "quiet", title: "Krea 2 at cfg 1 does not use a negative prompt" });
  prompt.body.append(pBox, h("div", { class: "apx-stage-actions" }, lib, saveP, negBtn), negWrap);
  ctrl.body.append(prompt.root);

  // ---- result
  const frame = h("div", { class: "apx-preview-frame", "aria-live": "polite" });
  const empty = emptyState("Press Generate. Your image appears here.");
  const img = h("img", { class: "apx-result-img", alt: "Generated image", hidden: true });
  const cap = h("span", { class: "apx-stage-meta" }, "");
  img.style.cursor = "zoom-in"; img.title = "Click to open full size";
  img.addEventListener("click", () => { if (img.src) window.open(img.src, "_blank", "noopener"); });
  frame.append(empty, img);
  img.addEventListener("load", () => { empty.hidden = true; img.hidden = false; cap.textContent = `${img.naturalWidth} × ${img.naturalHeight}`; ctrl.contentChanged(); }, { signal: ctrl.signal });
  img.addEventListener("error", () => { img.hidden = true; empty.hidden = false; ctrl.contentChanged(); }, { signal: ctrl.signal });
  // Holding after this step: Generate makes the picture and stops. Not holding: it runs the whole workflow.
  const go = () => (canvasHolding(node) === false ? queueRaw(ctrl) : queueTo(ctrl));
  const gen = button("Generate", go, { kind: "primary", iconName: "play" });
  const gen2 = button("New seed + generate", () => { setW(node, "seed", Math.floor(Math.random() * 4294967295)); refreshers.forEach((r) => r()); go(); }, { kind: "ghost", iconName: "dice", title: "New random seed, then generate" });
  let draft = "", liked = false;
  const heart = iconButton("heart", async () => {
    if (!draft) return;
    try {
      const next = !liked;
      await libCall("/rate", { path: draft, liked: next });
      liked = next; paintHeart();
      if (next) toast("Liked. Kept in your library for good");
    } catch (error) { toast(error.message); }
  }, { title: "Like this picture" });
  heart.classList.add("apx-heartbtn");
  const lookUpLiked = () => {
    const wanted = draft;
    if (wanted) libCall(`/images?q=${encodeURIComponent(wanted.split("/").pop())}&limit=20&refresh=0`)
      .then((found) => { if (wanted === draft) { liked = !!found.items?.find((i) => i.path === wanted)?.liked; paintHeart(); } }).catch(() => { /* the heart stays unlit */ });
  };
  const paintHeart = () => {
    const saved = remembered(ctrl).draft || "";    // read now, not at build time: a workflow's saved properties arrive after the card is built
    if (saved !== draft) { draft = saved; liked = false; lookUpLiked(); }
    const off = getW(node, "save_drafts", true) === false;
    heart.disabled = !draft || off;
    heart.classList.toggle("is-active", liked && !heart.disabled);
    heart.setAttribute("aria-pressed", liked ? "true" : "false");
    heart.title = off ? "Turn on “Save drafts to library” to like pictures" : !draft ? "Make a picture, then like it to keep it for good"
      : liked ? "Liked: kept for good. Click to unlike" : "Like this picture: keep it for good and find it under Liked in the library";
    heart.setAttribute("aria-label", heart.title);
  };
  refreshers.push(paintHeart); paintHeart();
  const paintGen = () => {
    const runsOn = canvasHolding(node) === false;
    gen.querySelector("span").textContent = runsOn ? "Generate + continue" : "Generate";
    gen.title = runsOn ? "Make the picture and carry on through every step after it" : "Make the picture and stop here (the pause switch is on)";
  };
  refreshers.push(paintGen); paintGen();
  const res = plate("Result");
  res.body.append(frame, h("div", { class: "apx-stage-actions" }, gen, gen2, heart, cap), pauseToggle(ctrl, refreshers));
  const draftCtl = control(ctrl, "save_drafts", refreshers, "Save drafts to library");
  if (draftCtl) res.body.append(field("Save drafts to library", draftCtl),
    h("div", { class: "apx-modehint" }, "Every Canvas picture is saved to output/APEX/drafts, so it shows in the library even if you pause here."));
  ctrl.body.append(res.root);

  // ---- canvas size
  const size = plate("Canvas");
  const wCtl = control(ctrl, "width", refreshers, "Width"), hCtl = control(ctrl, "height", refreshers, "Height");
  const snap = (v) => Math.max(256, Math.round(v / 16) * 16);
  const applyRatio = (rw, rh) => {
    const target = 1024 * 1024; // about one megapixel; edit width/height below for anything else
    const w = snap(Math.sqrt(target * rw / rh)), hgt = snap(Math.sqrt(target * rh / rw));
    setW(node, "width", w); setW(node, "height", hgt); refreshers.forEach((r) => r());
  };
  const ratioRow = h("div", { class: "apx-chiprow" }, ...RATIOS.map(([n, rw, rh]) => h("button", { class: "apx-chip2", type: "button", onclick: () => applyRatio(rw, rh), title: `${n} at about 1 MP` }, n)),
    iconButton("swap", () => { const w = getW(node, "width"), hh = getW(node, "height"); setW(node, "width", hh); setW(node, "height", w); refreshers.forEach((r) => r()); }, { title: "Swap width and height" }));
  size.body.append(ratioRow, h("div", { class: "apx-grid2" }, field("Width", wCtl), field("Height", hCtl)), field("Seed", seedControl(ctrl, "seed", refreshers)),
    h("div", { class: "apx-modehint" }, "Lock the seed to keep this image while you fix faces and eyes below. Press the dice for a new image."));
  ctrl.body.append(size.root);

  // ---- sampling
  const samp = plate("Sampling");
  for (const n of ["steps", "detailer_steps", "cfg", "sampler_name", "scheduler", "speed_boost", "grow_at_step", "flow_shift"]) {
    const c = control(ctrl, n, refreshers, label(n)); if (c) samp.body.append(field(label(n), c));
  }
  appendSection(ctrl, samp, true);

  addStylePreset(ctrl);
  addLoraStack(ctrl);

  ctrl.onExecuted = (msg) => {
    const d = firstImage(msg, "images");
    if (d) { remember(ctrl, { img: d }); img.src = abs(d); }
    const saved = draftPath(d);
    if (saved && saved !== draft) { remember(ctrl, { draft: saved }); paintHeart(); }
  };
  const last = remembered(ctrl).img; if (last) img.src = abs(last);
  ctrl.onRefresh(() => refreshers.forEach((r) => r()));
}

function addLoraStack(ctrl) {
  const { node, body } = ctrl;
  const section = plate("LoRA stack");
  const rowsRoot = h("div", { class: "apx-lora-list" });
  const status = note("Loading installed LoRAs…", "muted");
  let loras = [], rows = [];
  try { rows = JSON.parse(getW(node, "lora_rows", "[]") || "[]"); if (!Array.isArray(rows)) rows = []; } catch { rows = []; }
  const tally = h("span", { class: "apx-stage-meta", title: "LoRAs that will be applied: switched on, with a file chosen and a strength other than 0" });
  const paintTally = () => {
    const live = rows.filter((r) => r && r.on !== false && r.lora && Number(r.strength) !== 0).length;
    tally.textContent = rows.length ? `${live} of ${rows.length} on` : "";
  };
  const write = () => { setW(node, "lora_rows", JSON.stringify(rows)); paintTally(); ctrl.contentChanged(); };
  const short = (v) => String(v || "").split(/[\\/]/).pop().replace(/\.safetensors$/i, "");
  const items = (entry) => {
    const list = loras.map((v) => ({ value: v, label: short(v), folder: /[\\/]/.test(v) ? v.replace(/[\\/][^\\/]*$/, "") : "" }));
    if (entry.lora && !loras.includes(entry.lora)) list.unshift({ value: entry.lora, label: short(entry.lora), missing: true });
    return list;
  };
  let dragFrom = -1;
  const render = () => {
    rowsRoot.replaceChildren();
    if (!rows.length) rowsRoot.append(note("No LoRAs added.", "muted"));
    rows.forEach((entry, index) => {
      const missing = !!entry.lora && loras.length > 0 && !loras.includes(entry.lora);
      const rowEl = h("div", { class: "apx-lora-row" + (entry.on === false ? " is-off" : "") + (missing ? " is-missing" : "") });
      const grip = h("span", { class: "apx-lora-grip", title: "Drag to reorder", draggable: "true" }, icon("grip"));
      grip.addEventListener("dragstart", (e) => { dragFrom = index; rowEl.classList.add("is-dragging"); try { e.dataTransfer.setData("text/plain", String(index)); e.dataTransfer.effectAllowed = "move"; } catch {} });
      grip.addEventListener("dragend", () => { dragFrom = -1; rowEl.classList.remove("is-dragging"); });
      rowEl.addEventListener("dragover", (e) => { if (dragFrom >= 0) e.preventDefault(); });
      rowEl.addEventListener("drop", (e) => {
        e.preventDefault();
        if (dragFrom < 0 || dragFrom === index) return;
        const [moved] = rows.splice(dragFrom, 1); rows.splice(index, 0, moved); dragFrom = -1; write(); render();
      });
      const on = toggle(entry.on !== false, (v) => { rows[index].on = v; rowEl.classList.toggle("is-off", !v); write(); }, { label: "Enable LoRA", title: "Switch this LoRA on or off" });
      // NOTE: openPicker calls onPick(value, item). The value is a string; do not read .value from it.
      const trigger = pickerTrigger(entry.lora ? short(entry.lora) : "", () => openPicker({
        anchor: trigger, title: "LoRA", items: items(entry), current: entry.lora || "", signal: ctrl.signal,
        onPick: (value, item) => { rows[index].lora = String(item?.value ?? value ?? ""); write(); render(); },
      }), { placeholder: "Choose LoRA…", title: entry.lora || "Choose LoRA", missing });
      const name = h("div", { class: "apx-lora-name" }, trigger);
      const remove = iconButton("x", () => { rows.splice(index, 1); write(); render(); }, { title: "Remove this LoRA" });
      const bar = strengthBar(Number(entry.strength ?? 1), (v) => { rows[index].strength = Math.round(v * 100) / 100; write(); }, { label: "STR", min: -2, max: 2, step: 0.05 });
      rowEl.append(h("div", { class: "apx-lora-top" }, grip, on, name, remove), h("div", { class: "apx-lora-bars" }, bar));
      rowsRoot.append(rowEl);
    });
    ctrl.contentChanged();
  };
  const add = button("Add LoRA", () => { rows.push({ on: true, lora: "", strength: 1.0 }); write(); render(); }, { kind: "primary", iconName: "plus" });
  section.head.append(tally, add);
  section.body.append(status, rowsRoot);
  body.append(section.root);
  paintTally();
  render();
  api.fetchApi("/models/loras").then((r) => r.json()).then((list) => { loras = Array.isArray(list) ? list.map(String) : []; status.hidden = true; render(); })
    .catch((error) => { status.lastElementChild.textContent = `LoRA list unavailable: ${error?.message || error}`; render(); });
  ctrl.onRefresh(() => {   // workflow loaded / widget changed elsewhere: re-read the rows
    try { const next = JSON.parse(getW(node, "lora_rows", "[]") || "[]"); if (Array.isArray(next) && JSON.stringify(next) !== JSON.stringify(rows)) { rows = next; paintTally(); render(); } } catch {}
  });
  ctrl.signal.addEventListener("abort", () => rowsRoot.replaceChildren(), { once: true });
}

/* ------------------------------------------------------------------ checkpoint */
function buildReview(ctrl) {
  const node = ctrl.node;
  const dot = h("span", { class: "apx-checkpoint-dot" });
  const title = h("strong", {}), text = h("span", {});
  const state = h("div", { class: "apx-checkpoint-state" }, dot, h("div", {}, title, h("br"), text));
  const paint = () => {
    const go = !!getW(node, "approved", false);
    state.classList.toggle("is-hold", !go);
    title.textContent = go ? "Continuing" : "Holding here";
    text.textContent = go ? "The next run goes on past this point." : "Runs stop here. Look at the step before it, re-roll if you like, then press Continue. The picture is kept.";
  };
  const go = button("Continue ▸", () => { setW(node, "approved", true); paint(); refreshAll(); queue(ctrl); }, { kind: "primary", iconName: "play", title: "Carry on from here. Earlier steps and the picture are kept." });
  const hold = button("Hold here", () => { setW(node, "approved", false); paint(); refreshAll(); }, { kind: "ghost", title: "Stop at this checkpoint on the next run (does not run anything now)" });
  const refreshAll = () => { for (const n of app.graph?._nodes || []) n._apxCtrl?.refresh?.(); };   // cards that show the pause state
  const p = plate("Checkpoint");
  p.body.append(h("div", { class: "apx-checkpoint" }, state, row(go, hold), null));
  ctrl.body.append(p.root);
  ctrl.onRefresh(paint); paint();
}

/* ------------------------------------------------------------------ preview + save */
function imageCard(ctrl, { ratable = false } = {}) {
  const frame = h("div", { class: "apx-preview-frame", "aria-live": "polite" });
  const empty = emptyState("Queue a run to see the image.");
  const img = h("img", { class: "apx-result-img", alt: "Image", hidden: true });
  const cap = h("span", { class: "apx-stage-meta" }, "");
  frame.append(empty, img);
  let current = null;
  img.addEventListener("load", () => { empty.hidden = true; img.hidden = false; cap.textContent = `${img.naturalWidth} × ${img.naturalHeight}`; ctrl.contentChanged(); }, { signal: ctrl.signal });
  img.addEventListener("error", () => { img.hidden = true; empty.hidden = false; ctrl.contentChanged(); }, { signal: ctrl.signal });
  const rate = ratable ? stars(0, async (v) => {
    if (!current || current.type !== "output") { toast("Only saved images can be rated"); return; }
    const path = current.subfolder ? `${current.subfolder}/${current.filename}` : current.filename;
    try { await api.fetchApi("/apex/library/rate", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ path, rating: v }) }); toast(v ? `Rated ${v}★` : "Rating cleared"); }
    catch (e) { toast("Could not rate: " + e.message); }
  }, { large: true }) : null;
  const set = (d) => { if (!d) return; current = d; remember(ctrl, { img: d }); img.src = abs(d); if (rate) rate._set(0); };
  const last = remembered(ctrl).img; if (last) { current = last; img.src = abs(last); }
  return { frame, cap, rate, set };
}

function buildPreview(ctrl) {
  const card = imageCard(ctrl);
  const p = plate("Preview", { hint: "any image" });
  p.body.append(card.frame, card.cap);
  ctrl.body.append(p.root);
  ctrl.onExecuted = (msg) => card.set(firstImage(msg, "images"));
}

function buildSave(ctrl, spec) {
  const refreshers = [];
  const card = imageCard(ctrl, { ratable: true });
  const open = button("Open Library", () => openLibrary({ tab: "gallery", onUsePrompt: (p) => { const c = findCanvas(); if (c) applyPrompt(c, p); }, onReuseImage: (it) => { const c = findCanvas(); if (c) reuseImage(c, it); } }), { kind: "primary", iconName: "archive" });
  const p = plate("Saved image", { hint: "rate it right here" });
  p.body.append(card.frame, h("div", { class: "apx-stage-actions" }, card.rate, open, card.cap));
  ctrl.body.append(p.root);
  addSections(ctrl, spec, refreshers);
  ctrl.onExecuted = (msg) => card.set(firstImage(msg, "images"));
  ctrl.onRefresh(() => refreshers.forEach((r) => r()));
}

/* ------------------------------------------------------------------ helpers shared with apex.js */
export function findCanvas() {
  const nodes = (app.graph?._nodes || []).filter((n) => (n.comfyClass || n.type) === "ApexCanvas");
  const selected = nodes.find((n) => n.is_selected || n.selected);
  return selected || nodes[0] || null;
}
export function applyPrompt(node, p) {
  setW(node, "prompt", p.text || "");
  if (p.negative) setW(node, "negative_prompt", p.negative);
  node._apxCtrl?.refresh();
}
/* "Reuse settings": put an image's settings back on the cards.
   The exact source is the graph APEX Save (and Canvas drafts) embed in the PNG: item.apex holds the Studio and Canvas
   widget values. Images without it fall back to what their text metadata recorded (prompt, seed, sampler, LoRA tags).
   Every file name is matched against what is installed here; whatever isn't found is left as it was and reported. */
const MODEL_EXT = /\.(safetensors|sft|ckpt|pt|pth|bin|gguf)$/i;
const fileKey = (v) => String(v || "").replace(/\\/g, "/").trim().toLowerCase();
const fileLabel = (v) => String(v || "").split(/[\\/]/).pop().replace(MODEL_EXT, "");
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
const notFound = (hit) => hit.state === "missing" || hit.state === "ambiguous";
const classOf = (n) => n?.comfyClass || n?.type;

export function findStudio(canvas) {
  try {
    const slot = (canvas?.inputs || []).findIndex((i) => i.name === "pipe");
    const up = slot >= 0 ? canvas.getInputNode?.(slot) : null;
    if (classOf(up) === "ApexStudio") return up;      // the Studio that feeds this Canvas
  } catch { /* fall through to a search */ }
  const all = (app.graph?._nodes || []).filter((n) => classOf(n) === "ApexStudio");
  return all.find((n) => n.is_selected || n.selected) || all[0] || null;
}

async function installedLoras() {
  try { const r = await api.fetchApi("/models/loras"); const list = await r.json(); return Array.isArray(list) ? list.map(String) : []; } catch { return []; }
}

function canvasValuesFor(item) {
  const exact = item?.apex?.canvas;
  if (exact) return { values: { ...exact }, exact: true };
  const values = { prompt: item.prompt, negative_prompt: item.negative, seed: item.seed, steps: item.steps, cfg: item.cfg, sampler_name: item.sampler, scheduler: item.scheduler };
  const m = /^(\d+)x(\d+)$/.exec(item.size || "") || (item.w ? [null, item.w, item.h] : null);
  if (m) { values.width = Number(m[1]); values.height = Number(m[2]); }
  return { values, exact: false };
}

function loraSourceFor(item) {
  const saved = item?.apex?.canvas?.lora_rows;
  if (typeof saved === "string") {
    try {
      const rows = JSON.parse(saved);
      if (Array.isArray(rows)) return { exact: true, rows: rows.filter((r) => r && typeof r === "object" && r.lora).map((r) => ({ ...r, file: String(r.lora), wasOn: r.on !== false })) };
    } catch { /* fall back to the text metadata */ }
  }
  const known = (Array.isArray(item?.lora_rows) ? item.lora_rows : []).filter((r) => r && r.file);
  return { exact: false, rows: known.map((r) => ({ file: String(r.file), name: r.name, strength: r.strength, wasOn: true })) };
}

async function reuseLoras(node, item, report) {
  const { exact, rows: source } = loraSourceFor(item);
  if (!source.length && !exact) return;      // nothing was recorded for this image: leave the current stack alone
  const installed = source.length ? await installedLoras() : [];
  const rows = source.map((r) => {
    const hit = matchInstalledLora(r.file, installed);
    const usable = !notFound(hit);
    if (!usable) report.left.push(`LoRA ${fileLabel(r.name || r.file)}`);
    const { file, name, wasOn, ...keep } = r;           // keep the row's own other fields (trigger words and so on)
    const strength = Number(r.strength);
    // a file that is not installed is added but switched off: a switched-on missing file would stop the run
    return { ...keep, on: usable && wasOn, lora: hit.value, strength: Number.isFinite(strength) ? Math.round(strength * 100) / 100 : 1 };
  });
  setW(node, "lora_rows", JSON.stringify(rows));
  node._apxCtrl?.refresh();
  report.loras = rows.filter((r) => r.on).length;
}

const STUDIO_FILES = { model_file: "diffusion model", text_encoder: "text encoder", vae: "VAE" };
function reuseStudio(studio, saved, report) {
  for (const [key, want] of Object.entries(saved)) {
    const options = comboOptions(studio, key).map(String);
    if (key in STUDIO_FILES) {
      if (!options.length) { setW(studio, key, want); continue; }      // list unavailable: keep the saved name
      const hit = matchInstalledLora(String(want), options);
      if (notFound(hit)) report.left.push(`${STUDIO_FILES[key]} ${fileLabel(want)}`); else setW(studio, key, hit.value);
    } else if (options.includes(want)) setW(studio, key, want);
  }
  studio._apxCtrl?.refresh();
  report.studio = true;
}

function announceReuse(report) {
  const left = report.left.length ? ` Not installed here, so left as it was: ${report.left.join(", ")}.` : "";
  if (report.exact) {
    const parts = ["Canvas", `${report.loras || 0} LoRA${report.loras === 1 ? "" : "s"}`];
    if (report.studio) parts.push("model, text encoder and VAE"); else parts.push("(no APEX Studio card found, so the model was not changed)");
    toast(`Reused this image's settings: ${parts.join(", ")}.${left}`);
  } else {
    const loras = report.loras ? ` and ${report.loras} LoRA${report.loras === 1 ? "" : "s"}` : "";
    toast(`Reused the prompt, seed and sampler${loras}. This image has no saved workflow, so its model and VAE could not be restored.${left}`);
  }
}

export function reuseImage(node, item) {
  const { values, exact } = canvasValuesFor(item || {});
  delete values.lora_rows;
  for (const [key, value] of Object.entries(values)) {
    if (value === undefined || value === null) continue;
    if (value === "" && !(exact && key === "negative_prompt")) continue;       // an exact copy also clears the negative prompt
    if ((key === "sampler_name" || key === "scheduler") && !comboOptions(node, key).includes(value)) continue;
    setW(node, key, value);
  }
  if (values.seed !== undefined && values.seed !== null) setW(node, "control_after_generate", "fixed");   // keep the reused seed
  node._apxCtrl?.refresh();
  const report = { exact, left: [], loras: 0, studio: false };
  (async () => {
    try { await reuseLoras(node, item, report); } catch (error) { console.warn("[Apex] could not reuse the LoRAs of this image", error); }
    try {
      const studio = item?.apex?.studio ? findStudio(node) : null;
      if (studio) reuseStudio(studio, item.apex.studio, report);
    } catch (error) { console.warn("[Apex] could not reuse the model files of this image", error); }
    announceReuse(report);
  })();
}

/* ------------------------------------------------------------------ every card: status chip + "switched off" banner */
function decorateCard(ctrl) {
  const node = ctrl.node;
  const pill = h("span", { class: "apx-status is-idle", role: "status", hidden: true }, "ready");
  const msg = h("span", {});
  const banner = h("div", { class: "apx-offbanner", hidden: true }, icon("warn", 13), msg,
    button("Switch on", () => { node.mode = 0; node.setDirtyCanvas?.(true, true); }, { kind: "primary", title: "Turn this step back on (same as Ctrl+B)" }));
  ctrl.body.prepend(h("div", { class: "apx-cardstrip" }, pill, banner));
  let mode = node.mode ?? 0;
  const off = () => mode === 4 || mode === 2;
  ctrl.setStatus = (kind, text) => { if (off()) return; pill.className = `apx-status is-${kind}`; pill.textContent = text; pill.hidden = false; };
  ctrl.statusKind = () => (pill.className.match(/is-(\w+)/) || [])[1];
  const paintMode = () => {
    banner.hidden = !off();
    msg.textContent = mode === 4 ? "This step is switched off (bypassed): the picture passes straight through it." : "This step is muted and will not run.";
    if (off()) { pill.className = "apx-status is-off"; pill.textContent = mode === 4 ? "off" : "muted"; pill.hidden = false; }
    else if (pill.classList.contains("is-off")) { pill.className = "apx-status is-idle"; pill.textContent = "ready"; pill.hidden = true; }
    ctrl.contentChanged?.();
  };
  try { Object.defineProperty(node, "mode", { get() { return mode; }, set(v) { mode = v; paintMode(); }, configurable: true, enumerable: true }); } catch { /* host owns it */ }
  paintMode();
}

/* ------------------------------------------------------------------ entry */
export function buildSurface(ctrl) {
  const spec = SURFACE[ctrl.node.comfyClass || ctrl.node.type];
  if (!spec) return;
  const refreshers = [];
  try { decorateCard(ctrl); } catch (error) { console.warn("[Apex] card status unavailable", error); }
  switch (spec.kind) {
    case "canvas": buildCanvas(ctrl); return;
    case "stage": case "edit": buildStage(ctrl, spec); return;
    case "review": buildReview(ctrl); return;
    case "preview": buildPreview(ctrl); return;
    case "output": buildSave(ctrl, spec); return;
    default:
      addSections(ctrl, spec, refreshers);
      ctrl.onRefresh(() => refreshers.forEach((r) => r()));
  }
}
