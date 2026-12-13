/* Style profiles: one click sets the redraw strength and the area prompt on every fix card, plus the upscale
   model for the art style. The values are starting points (untested on a GPU), not measurements. A style never
   changes the graph, only widget values, and the record lives in the Canvas node's properties so it survives a
   save and reload:
     apexStyle          which profile was picked (v1 already wrote this key, so it keeps working)
     apexStyleSnapshot  the values the profile wrote, per node
     apexStyleUndo      the values as they were before the profile was applied
   A profile names an upscale model by pattern, and web/core/models.js picks the installed file that matches.
   Nothing is downloaded, and a style with no matching file leaves the sentinel and says what is missing.
   Imports only web/core/models.js: dev/test_style.mjs loads both straight from disk. */

import { NO_MODEL, ROLE_FILES, pickModel } from "./models.js";

export const CUSTOM = "custom";
const PRESERVE_NONE = "none (today)";

/* photo_gentle: with Canvas's flow shift of 4, a denoise of 0.15 starts near 0.41 on the model's noise scale
   (shift*d / (1 + (shift-1)*d)); with ~9 detailer steps that leaves about one effective step to rebuild skin, which
   tends to smooth it. 0.08 starts near 0.26. Test it against Photo with the before/after slider.
   The model patterns and the refine denoise are UNTUNED too: they are a sensible starting point per art style,
   not a measurement. `texture` names the model for the optional detail pass on the fix cards; an empty list
   leaves it off, which is what every profile ships with. */
export const STYLES = {
  photo: { label: "Photo", stages: {
    ApexFaceFix: { area_prompt: "natural look", denoise: 0.15 },
    ApexEyeFix: { area_prompt: "", denoise: 0.15 },
    ApexHandFix: { area_prompt: "", denoise: 0.3 } },
    upscaler: { role: "photo", patterns: ["ultrasharpv2", "ultrasharp", "remacri", "x4plus"], preserve: "refine", refine_denoise: 0.2 },
    texture: { patterns: [] } },
  photo_gentle: { label: "Photo · gentle", stages: {
    ApexFaceFix: { area_prompt: "natural look", denoise: 0.08 },
    ApexEyeFix: { area_prompt: "", denoise: 0.08 },
    ApexHandFix: { area_prompt: "", denoise: 0.3 } },
    upscaler: { role: "photo", patterns: ["ultrasharpv2", "ultrasharp", "remacri", "x4plus"], preserve: "refine", refine_denoise: 0.15 },
    texture: { patterns: [] } },
  anime: { label: "Anime", stages: {
    ApexFaceFix: { area_prompt: "clean anime face, consistent line art", denoise: 0.1 },
    ApexEyeFix: { area_prompt: "anime eyes, clean highlights", denoise: 0.1 },
    ApexHandFix: { area_prompt: "anime hand, clean line art", denoise: 0.25 } },
    upscaler: { role: "anime", patterns: ["animesharp", "anime_6b", "anime", "x4plus_anime"], preserve: PRESERVE_NONE, refine_denoise: 0 },
    texture: { patterns: [] } },
  painterly: { label: "Painterly", stages: {
    ApexFaceFix: { area_prompt: "painted face, visible brush strokes", denoise: 0.12 },
    ApexEyeFix: { area_prompt: "", denoise: 0.1 },
    ApexHandFix: { area_prompt: "", denoise: 0.25 } },
    upscaler: { role: "photo_texture", patterns: ["remacri", "nomos", "x4plus"], preserve: "refine", refine_denoise: 0.15 },
    texture: { patterns: [] } },
  render3d: { label: "3D render", stages: {
    ApexFaceFix: { area_prompt: "3d rendered face, smooth shading", denoise: 0.12 },
    ApexEyeFix: { area_prompt: "3d rendered eyes", denoise: 0.12 },
    ApexHandFix: { area_prompt: "3d rendered hand", denoise: 0.25 } },
    upscaler: { role: "render3d", patterns: ["ultrasharpv2", "ultrasharp", "nomos"], preserve: "refine", refine_denoise: 0.15 },
    texture: { patterns: [] } },
};

const widget = (node, name) => (node?.widgets || []).find((w) => w.name === name);
const read = (node, name) => widget(node, name)?.value;
const write = (node, name, value) => { const w = widget(node, name); if (w) w.value = value; };
const type = (node) => node?.comfyClass || node?.type;

/* A combo's own list. The host keeps it under options.values; a plain array is accepted too. */
function comboValues(node, name) {
  const options = widget(node, name)?.options;
  if (Array.isArray(options)) return options;
  return Array.isArray(options?.values) ? options.values : [];
}

/* Every value the profile owns, resolved against what is installed, as a {class: {widget: value}} map. */
function planFor(preset, nodes) {
  const list = nodes || [];
  const values = {};
  for (const [cls, stage] of Object.entries(preset.stages || {})) values[cls] = { ...stage };
  const missing = [];
  const up = list.find((n) => type(n) === "ApexUpscale");
  const want = preset.upscaler;
  if (up) {
    const file = want ? pickModel(comboValues(up, "upscale_model"), want.patterns) : "";
    values.ApexUpscale = { upscale_model: file || NO_MODEL,
      preserve: want?.preserve || PRESERVE_NONE, refine_denoise: want?.refine_denoise || 0 };
    if (want && !file) missing.push(want.role);
  }
  const texture = preset.texture?.patterns?.length ? preset.texture : null;
  for (const cls of Object.keys(preset.stages || {})) {
    const node = list.find((n) => type(n) === cls);
    if (!node) continue;
    values[cls].texture_model = texture
      ? (pickModel(comboValues(node, "texture_model"), texture.patterns) || NO_MODEL) : NO_MODEL;
    values[cls].texture_blend = texture ? (texture.blend ?? 0.6) : 0.6;
    if (texture && values[cls].texture_model === NO_MODEL) missing.push(texture.role);
  }
  return { values, missing: [...new Set(missing)] };
}

function readPlan(nodes, values) {
  const out = {};
  for (const node of nodes || []) {
    const wanted = values[type(node)];
    if (!wanted) continue;
    out[type(node)] = {};
    for (const name of Object.keys(wanted)) out[type(node)][name] = read(node, name);
  }
  return out;
}

function writePlan(nodes, values) {
  let touched = 0;
  for (const node of nodes || []) {
    const wanted = values[type(node)];
    if (!wanted) continue;
    for (const [name, value] of Object.entries(wanted)) write(node, name, value);
    touched++;
  }
  return touched;
}

/* Applies the profile and returns how many FIX cards it changed (the upscale card is written too, but the
   card says "fix cards", so it is not counted here). */
export function applyStyle(nodes, canvas, key) {
  const preset = STYLES[key];
  if (!preset || !canvas) return 0;
  const props = canvas.properties || (canvas.properties = {});
  const plan = planFor(preset, nodes);
  props.apexStyleUndo = readPlan(nodes, plan.values);
  writePlan(nodes, plan.values);
  props.apexStyle = key;
  props.apexStyleSnapshot = readPlan(nodes, plan.values);
  return (nodes || []).filter((n) => preset.stages[type(n)]).length;
}

/* Back to the values from before the profile, exactly. Called with no profile it does nothing. */
export function undoStyle(nodes, canvas) {
  const props = canvas?.properties || {};
  const saved = props.apexStyleUndo;
  if (!saved) return 0;
  let restored = 0;
  for (const node of nodes || []) {
    const values = saved[type(node)];
    if (!values) continue;
    for (const [name, value] of Object.entries(values)) write(node, name, value);
    restored++;
  }
  props.apexStyle = CUSTOM;
  delete props.apexStyleSnapshot;
  delete props.apexStyleUndo;
  return restored;
}

/* {key, label, edited, touched, missing}. `edited` means a value no longer matches what the profile wrote: the
   card says so and never re-applies, so a change the user made survives a reload. `missing` names the roles whose
   recommended model is not installed. A workflow saved before the snapshot existed has nothing to compare. */
export function styleStatus(nodes, canvas) {
  const props = canvas?.properties || {};
  const key = props.apexStyle || CUSTOM;
  const preset = STYLES[key];
  if (!preset) return { key: CUSTOM, label: "Custom", edited: false, touched: 0, missing: [] };
  const plan = planFor(preset, nodes);
  const snapshot = props.apexStyleSnapshot || {};
  const list = nodes || [];
  let edited = false;
  for (const [cls, values] of Object.entries(plan.values)) {
    const node = list.find((n) => type(n) === cls);
    const expected = snapshot[cls];
    if (!node || !expected) continue;
    for (const name of Object.keys(values)) {
      if (Object.prototype.hasOwnProperty.call(expected, name) && read(node, name) !== expected[name]) edited = true;
    }
  }
  return { key, label: preset.label, edited, missing: plan.missing,
    touched: list.filter((n) => preset.stages[type(n)]).length };
}

/* One line for a card: the first model the style wants and cannot find. Empty when nothing is missing. */
export function missingText(status) {
  const role = status?.missing?.[0];
  if (!role) return "";
  const info = ROLE_FILES[role];
  return `${status.label} wants ${info?.file || "an upscale model"}. Not installed.`;
}

/* A guess from the checkpoint name. Only ever a chip the user can take or leave; manual stays the default. */
export function suggestStyle(modelFile) {
  const name = String(modelFile || "").toLowerCase();
  if (!name) return "";
  for (const [pattern, key] of [
    [/anime|illustration|cartoon|comic|manga/, "anime"],
    [/3d|render|pixar|clay/, "render3d"],
    [/painterly|painting|oil|watercol|artistic/, "painterly"],
    [/photo|real|film|portrait|krea2_turbo(?!_anime)/, "photo"],
  ]) if (pattern.test(name)) return key;
  return "";
}
