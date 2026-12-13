/* Style profiles: one click sets the redraw strength and the area prompt on every fix card.
   The values are starting points (untested on a GPU), not measurements. A style never changes the graph, only
   widget values, and the record lives in the Canvas node's properties so it survives a save and reload:
     apexStyle          which profile was picked (v1 already wrote this key, so it keeps working)
     apexStyleSnapshot  the values the profile wrote, per node
     apexStyleUndo      the values as they were before the profile was applied
   No imports on purpose: dev/test_style.mjs loads this file straight from disk. */

export const CUSTOM = "custom";

/* photo_gentle: with Canvas's flow shift of 4, a denoise of 0.15 starts near 0.41 on the model's noise scale
   (shift*d / (1 + (shift-1)*d)); with ~9 detailer steps that leaves about one effective step to rebuild skin, which
   tends to smooth it. 0.08 starts near 0.26. Test it against Photo with the before/after slider. */
export const STYLES = {
  photo: { label: "Photo", stages: {
    ApexFaceFix: { area_prompt: "natural look", denoise: 0.15 },
    ApexEyeFix: { area_prompt: "", denoise: 0.15 },
    ApexHandFix: { area_prompt: "", denoise: 0.3 } } },
  photo_gentle: { label: "Photo · gentle", stages: {
    ApexFaceFix: { area_prompt: "natural look", denoise: 0.08 },
    ApexEyeFix: { area_prompt: "", denoise: 0.08 },
    ApexHandFix: { area_prompt: "", denoise: 0.3 } } },
  anime: { label: "Anime", stages: {
    ApexFaceFix: { area_prompt: "clean anime face, consistent line art", denoise: 0.1 },
    ApexEyeFix: { area_prompt: "anime eyes, clean highlights", denoise: 0.1 },
    ApexHandFix: { area_prompt: "anime hand, clean line art", denoise: 0.25 } } },
  painterly: { label: "Painterly", stages: {
    ApexFaceFix: { area_prompt: "painted face, visible brush strokes", denoise: 0.12 },
    ApexEyeFix: { area_prompt: "", denoise: 0.1 },
    ApexHandFix: { area_prompt: "", denoise: 0.25 } } },
  render3d: { label: "3D render", stages: {
    ApexFaceFix: { area_prompt: "3d rendered face, smooth shading", denoise: 0.12 },
    ApexEyeFix: { area_prompt: "3d rendered eyes", denoise: 0.12 },
    ApexHandFix: { area_prompt: "3d rendered hand", denoise: 0.25 } } },
};

const widget = (node, name) => (node?.widgets || []).find((w) => w.name === name);
const read = (node, name) => widget(node, name)?.value;
const write = (node, name, value) => { const w = widget(node, name); if (w) w.value = value; };
const type = (node) => node?.comfyClass || node?.type;

/* Every value the profile owns, as a {class: {widget: value}} map, read from the live nodes. */
function readValues(nodes, stages) {
  const out = {};
  for (const node of nodes || []) {
    const values = stages[type(node)];
    if (!values) continue;
    out[type(node)] = {};
    for (const name of Object.keys(values)) out[type(node)][name] = read(node, name);
  }
  return out;
}

export function applyStyle(nodes, canvas, key) {
  const preset = STYLES[key];
  if (!preset || !canvas) return 0;
  const props = canvas.properties || (canvas.properties = {});
  props.apexStyleUndo = readValues(nodes, preset.stages);
  let touched = 0;
  for (const node of nodes || []) {
    const values = preset.stages[type(node)];
    if (!values) continue;
    for (const [name, value] of Object.entries(values)) write(node, name, value);
    touched++;
  }
  props.apexStyle = key;
  props.apexStyleSnapshot = readValues(nodes, preset.stages);
  return touched;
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

/* {key, label, edited, touched}. `edited` means a value no longer matches what the profile wrote: the card says so
   and never re-applies, so a change the user made survives a reload. */
export function styleStatus(nodes, canvas) {
  const props = canvas?.properties || {};
  const key = props.apexStyle || CUSTOM;
  const preset = STYLES[key];
  if (!preset) return { key: CUSTOM, label: "Custom", edited: false, touched: 0 };
  const snapshot = props.apexStyleSnapshot || {};
  let touched = 0, edited = false;
  for (const node of nodes || []) {
    const values = preset.stages[type(node)];
    if (!values) continue;
    touched++;
    const expected = snapshot[type(node)];
    for (const [name, value] of Object.entries(values)) {
      if (expected && Object.prototype.hasOwnProperty.call(expected, name)) {
        if (read(node, name) !== expected[name]) edited = true;
      } else if (read(node, name) !== value) edited = true;
    }
  }
  return { key, label: preset.label, edited, touched };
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
