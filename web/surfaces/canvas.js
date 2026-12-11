/* Canvas: prompt, result, size, sampling, style presets and the LoRA stack. */
import { h, plate, field, button, icon, iconButton, emptyState, segmented } from "../core/dom.js";
import { getW, setW } from "../core/binding.js";
import { openLibrary, toast } from "../library.js";
import { app } from "../../../scripts/app.js";
import { api } from "../../../scripts/api.js";
import { control, seedControl, pauseToggle, appendSection, fillFields, remembered, remember, firstImage, abs, libCall, draftPath, queueRaw, queueTo, canvasHolding, applyPrompt, freezeCanvas } from "./controls.js";
import { addLoraStack } from "./lora.js";
import { reuseImage } from "./reuse.js";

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
  const { node } = ctrl;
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
  appendSection(ctrl, section, true, "style");
}

/* ------------------------------------------------------------------ canvas */
const RATIOS = [["1:1", 1, 1], ["4:5", 4, 5], ["3:4", 3, 4], ["2:3", 2, 3], ["9:16", 9, 16], ["5:4", 5, 4], ["4:3", 4, 3], ["3:2", 3, 2], ["16:9", 16, 9]];

export function buildCanvas(ctrl) {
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
  // null = no Checkpoint follows (APEX_Generate): run it all, so APEX Save is reached
  const go = () => (canvasHolding(node) === true ? queueTo(ctrl) : queueRaw(ctrl));
  const gen = button("Generate", go, { kind: "primary", iconName: "play" });
  const gen2 = button("New seed + generate", () => { setW(node, "seed", Math.floor(Math.random() * 4294967295)); refreshers.forEach((r) => r()); go(); }, { kind: "ghost", iconName: "dice", title: "New random seed, then generate" });
  // Keep the current picture: run the whole workflow but never re-roll the Canvas, so APEX Save gets this picture
  const save = button("Save", () => { freezeCanvas(); queueRaw(ctrl); },
    { kind: "ghost", iconName: "save", title: "Save the current picture with APEX Save" });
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
    const runsOn = canvasHolding(node) !== true;
    gen.querySelector("span").textContent = runsOn ? "Generate + continue" : "Generate";
    gen.title = runsOn ? "Make the picture and carry on through every step after it" : "Make the picture and stop here (the pause switch is on)";
  };
  refreshers.push(paintGen); paintGen();
  const res = plate("Result");
  // The switch sits right under the buttons; its long explanation lives in the info dot.
  const draftCtl = control(ctrl, "save_drafts", refreshers, "Save drafts to library");
  const draftNote = "Every Canvas picture is saved to output/APEX/drafts, so it shows in the library even if you pause here.";
  const draftRow = draftCtl ? h("div", { class: "apx-seedrow apx-draftrow" },
    h("span", { class: "apx-field-label" }, "Save drafts to library"),
    draftCtl,
    h("span", { class: "apx-hintdot", title: draftNote, role: "img", "aria-label": draftNote }, icon("info", 12))) : null;
  res.body.append(frame, h("div", { class: "apx-stage-actions" }, gen, gen2, save, heart, cap), draftRow, pauseToggle(ctrl, refreshers));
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
  // One row holds the size tools: ratio chips, the seed's dice and lock in one faint group, then swap.
  const seed = seedControl(ctrl, "seed", refreshers, { split: true });
  const ratioRow = h("div", { class: "apx-ratio-row" },
    h("div", { class: "apx-chiprow apx-ratio-chips" }, ...RATIOS.map(([n, rw, rh]) => h("button", { class: "apx-chip2", type: "button", onclick: () => applyRatio(rw, rh), title: `${n} at about 1 MP` }, n))),
    seed.tools,
    iconButton("swap", () => { const w = getW(node, "width"), hh = getW(node, "height"); setW(node, "width", hh); setW(node, "height", w); refreshers.forEach((r) => r()); }, { title: "Swap width and height" }));
  // Width, Height and Seed share one row: a seed holds ten digits and does not need a line of its own.
  size.body.append(ratioRow,
    h("div", { class: "apx-frame-row" }, field("Width", wCtl), field("Height", hCtl), field("Seed", seed.num)));
  appendSection(ctrl, size, false, "size");

  // ---- sampling
  const samp = plate("Sampling");
  // Short settings sit side by side and each field hugs its own box: no empty cells, and the sampler list keeps a normal width.
  fillFields(samp.body, ["steps", "detailer_steps", "cfg", "sampler_name", "scheduler", "speed_boost", "grow_at_step", "flow_shift"]
    .map((n) => ({ label: label(n), control: control(ctrl, n, refreshers, label(n)) })), { compact: true });
  appendSection(ctrl, samp, true, "sampling");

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
