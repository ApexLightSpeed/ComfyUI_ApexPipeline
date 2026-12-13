/* APEX Noir surfaces. Every control edits the node's own serialized ComfyUI widgets, so workflows stay
   portable and API-exportable. The card builders live in web/surfaces/; the spec table and the entry point stay here. */

import { h, icon, button } from "./core/dom.js";
import { addSections } from "./surfaces/controls.js";
import { buildCanvas } from "./surfaces/canvas.js";
import { buildStage } from "./surfaces/stage.js";
import { buildReview } from "./surfaces/review.js";
import { buildPreview, buildSave } from "./surfaces/save.js";
import { civitaiUpscalersUrl } from "./core/modelhint.js";

export { canvasHolding, anyHolding, findCanvas, applyPrompt } from "./surfaces/controls.js";
export { reuseImage } from "./surfaces/reuse.js";

/* ------------------------------------------------------------------ specs */
const L_AP = { lora: "AnyPaint LoRA", lora_strength: "AnyPaint strength", steps: "Steps", sampler_name: "Sampler", scheduler: "Scheduler",
  crop_to_mask: "Crop to mask", padding: "Context padding", inpaint_resolution: "Redraw size", boundary_px: "Blend boundary",
  vlm_reference: "Image reference", composite: "Composite" };
const AP_MAIN = ["lora", "lora_strength", "steps", "sampler_name", "scheduler"];
const AP_ADV = ["crop_to_mask", "padding", "inpaint_resolution", "boundary_px", "vlm_reference", "composite"];
const L_FIX = { target: "What to find", area_prompt: "Area prompt (optional)", sam3_model: "SAM 3 model", threshold: "Threshold", denoise: "Denoise",
  blend: "Blend", feather: "Feather", grow: "Mask growth", padding: "Context padding", inpaint_resolution: "Redraw size", cfg: "Guidance",
  steps: "Steps (0 = from Canvas)", tone_match: "Tone match", detector: "Detector", keep_baseline: "Keep a baseline",
  texture_model: "Face texture model", texture_blend: "Texture strength" };
const FIX_SECTIONS = [
  // The two short fields share the first row; the area prompt and the SAM 3 file take a full row each,
  // so no cell is left empty beside a tall box. The detector sits with the target it replaces; a wired mask
  // is a socket on the node, and it overrides this.
  ["Target", "by word, or a person mask; a wired mask overrides both", ["target", "threshold", "detector", "area_prompt", "sam3_model"], { span: ["area_prompt", "sam3_model"] }],
  // Five numbers: three columns keep the section to two short rows.
  ["Redraw", "low = subtle, high = bigger change", ["denoise", "blend", "feather", "grow", "padding"], { columns: 3 }],
  // A texture model adds detail to the area this stage found at the same size; off by default.
  ["Texture", "detail only: same size, no redraw", ["texture_model", "texture_blend"], { collapsed: true, span: ["texture_model"] }],
  ["Advanced", "", ["inpaint_resolution", "cfg", "steps", "tone_match", "keep_baseline"], { collapsed: true }],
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
    sections: [["Picture", "gives the fix steps context", ["prompt"], { span: ["prompt"] }],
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
    sections: [["Edit", "White mask = repaint, black = keep", ["prompt"], { span: ["prompt"] }], ["AnyPaint", "", AP_MAIN], ["Advanced", "", AP_ADV, true]],
    labels: { prompt: "What should appear", ...L_AP } },
  ApexOutpaint: { kind: "edit", width: 520, minHeight: 740, art: "./art/apex-flow-matrix.jpg", seed: "seed",
    sections: [["Frame", "grow each edge, % of picture", ["left", "top", "right", "bottom", "aspect", "snap_to", "max_megapixels"]],
      ["Continuation", "", ["prompt"], { span: ["prompt"] }], ["AnyPaint", "", AP_MAIN], ["Advanced", "", AP_ADV, true]],
    labels: { left: "Left %", top: "Top %", right: "Right %", bottom: "Bottom %", aspect: "Canvas ratio", snap_to: "Snap to", max_megapixels: "Max megapixels", prompt: "Continuation prompt", ...L_AP } },
  ApexIdentityEdit: { kind: "edit", width: 530, minHeight: 700, art: "./art/apex-flow-detailer.jpg", seed: "seed",
    sections: [["Identity", "", ["prompt", "edit_lora", "edit_lora_strength"], { span: ["prompt"] }],
      ["Reference control", "", ["identity_strength", "scene_strength", "ref_position", "ref_position_a", "fit_mode"]],
      ["Sampling", "", ["width", "height", "steps", "detailer_steps", "cfg", "sampler_name", "scheduler", "speed_boost"]],
      ["Grounding", "", ["grounding_px", "system_prompt"], true]],
    labels: { prompt: "Edit instruction", edit_lora: "Identity-edit LoRA", edit_lora_strength: "LoRA strength", identity_strength: "Identity strength", scene_strength: "Scene strength", ref_position: "Identity placement", ref_position_a: "Target placement", fit_mode: "Source fit", width: "Output width", height: "Output height", steps: "Steps", detailer_steps: "Detailer steps", cfg: "Guidance", sampler_name: "Sampler", scheduler: "Scheduler", speed_boost: "Speed boost", grounding_px: "Grounding", system_prompt: "System prompt" },
    message: "Needs comfyui-krea2edit and the Krea 2 identity-edit LoRA." },
  ApexMask: { kind: "mask", width: 500, minHeight: 640, art: "./art/apex-flow-matrix.jpg",
    sections: [["Segmentation", "", ["prompt", "engine", "sam3_model", "sam3_threshold", "max_objects"], { span: ["prompt"] }],
      ["Edge treatment", "", ["refine", "edge_erode", "edge_dilate", "black_point", "white_point", "max_megapixels", "preview_view"], true]],
    labels: { prompt: "Describe what to mask", engine: "Engine", sam3_model: "SAM 3 model", sam3_threshold: "Threshold", max_objects: "Max regions", refine: "Edge refinement", edge_erode: "Erode", edge_dilate: "Dilate", black_point: "Black point", white_point: "White point", max_megapixels: "Max megapixels", preview_view: "Preview" } },
  ApexUpscale: { kind: "edit", width: 520, minHeight: 640, art: "./art/apex-flow-archive.jpg", seed: "seed",
    // LC VOSR2 repaints the whole picture; a CNN model from your models folder rebuilds it and keeps the art style.
    sections: [["Resolution", "VOSR2 repaints; a model file rebuilds and keeps your style", ["upscale_by", "color_alignment", "upscale_model"], { span: ["upscale_model"] }],
      ["Texture", "optional second pass", ["preserve", "refine_denoise"]],
      ["Tiling", "", ["tile_size", "vae_tile_size"], true]],
    labels: { upscale_by: "Scale", color_alignment: "Color alignment", tile_size: "Image tile", vae_tile_size: "VAE tile",
      upscale_model: "Upscale model", preserve: "Preserve texture", refine_denoise: "Refine denoise" },
    // A link only: the browser opens civitai.com, APEX never fetches or downloads anything.
    links: { upscale_model: (value) => civitaiUpscalersUrl(value) } },
  ApexVisionPrompt: { kind: "studio", width: 510, minHeight: 650, art: "./art/apex-flow-matrix.jpg",
    sections: [["Prompt", "", ["prompt_text", "preset", "style_tag", "custom_system_prompt"], { span: ["prompt_text"] }],
      ["Vision model", "", ["model_name", "device", "n_gpu_layers", "n_ctx", "n_batch", "max_tokens", "temperature", "top_p", "seed"]]],
    labels: { prompt_text: "Prompt to refine", preset: "Enhancement style", style_tag: "Visual style", custom_system_prompt: "System prompt override", model_name: "Vision model", device: "Device", n_gpu_layers: "GPU layers", n_ctx: "Context length", n_batch: "Batch size", max_tokens: "Max tokens", temperature: "Temperature", top_p: "Top-p", seed: "Seed" },
    message: "Optional. Needs a local vision GGUF model with its mmproj file." },
  ApexReview: { kind: "review", width: 460, minHeight: 330, art: "./art/apex-flow-archive.jpg", sections: [] },
  ApexPreview: { kind: "preview", width: 500, minHeight: 420, sections: [] },
  ApexSave: { kind: "output", width: 520, minHeight: 640, art: "./art/apex-flow-archive.jpg",
    sections: [["Save", "", ["filename", "folder", "format", "quality"]], ["Metadata", "", ["embed_workflow", "embed_civitai", "hash_resources"]]],
    labels: { filename: "File name", folder: "Folder (inside output)", format: "Format", quality: "Quality", embed_workflow: "Embed workflow", embed_civitai: "Civitai-style parameters", hash_resources: "Hash models and LoRAs (Civitai links)" } },
};
export const SURFACES = SURFACE;


/* ------------------------------------------------------------------ every card: status chip + "switched off" banner */
function decorateCard(ctrl) {
  const node = ctrl.node;
  const stage = node.title || node.comfyClass || node.type || "APEX card";
  const pill = h("span", { class: "apx-status is-idle", role: "status", hidden: true }, "ready");
  const msg = h("span", {});
  const banner = h("div", { class: "apx-offbanner", hidden: true }, icon("warn", 13), msg,
    button("Switch on", () => { node.mode = 0; node.setDirtyCanvas?.(true, true); paintMode(); },
      { kind: "primary", title: "Turn this step back on (same as Ctrl+B)" }));
  ctrl.body.prepend(h("div", { class: "apx-cardstrip" }, pill, banner));
  const off = (mode) => mode === 4 || mode === 2;
  const say = (kind, text) => { pill.className = `apx-status is-${kind}`; pill.textContent = text; pill.setAttribute("aria-label", `${stage}: ${text}`); pill.hidden = false; };
  ctrl.setStatus = (kind, text) => { if (off(node.mode ?? 0)) return; say(kind, text); };
  ctrl.statusKind = () => (pill.className.match(/is-(\w+)/) || [])[1];
  let painted = null;   // the mode the banner and chip currently show
  const paintMode = () => {
    const mode = node.mode ?? 0;   // the node property is the only source of truth: Ctrl+B and the host write it
    if (mode === painted) return;
    painted = mode;
    banner.hidden = !off(mode);
    msg.textContent = mode === 4 ? "This step is switched off (bypassed): the picture passes straight through it." : "This step is muted and will not run.";
    if (off(mode)) say("off", mode === 4 ? "off" : "muted");
    else if (pill.classList.contains("is-off")) { pill.className = "apx-status is-idle"; pill.textContent = "ready"; pill.hidden = true; }
    ctrl.contentChanged?.();
  };
  ctrl.onRefresh(paintMode);
  // Ctrl+B and the host write node.mode and then redraw: paint after the redraw, without owning the property.
  node._apxModePaint = paintMode;
  if (!node._apxModeDraw) {
    node._apxModeDraw = node.onDrawForeground;
    node.onDrawForeground = function (ctx) { this._apxModePaint?.(); return this._apxModeDraw?.call(this, ctx); };
  }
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
