/* Canvas: prompt, result, size, sampling, style presets and the LoRA stack. */
import { h, plate, field, button, icon, iconButton, emptyState, segmented, setSegmented } from "../core/dom.js";
import { STYLES, CUSTOM, applyStyle, undoStyle, styleStatus, suggestStyle } from "../core/style.js";
import { getW, setW } from "../core/binding.js";
import { openLibrary, toast } from "../library.js";
import { app } from "../../../scripts/app.js";
import { api } from "../../../scripts/api.js";
import { control, seedControl, pauseToggle, appendSection, fillFields, remembered, remember, firstImage, abs, libCall, draftPath, queueRaw, queueTo, canvasHolding, applyPrompt, freezeCanvas } from "./controls.js";
import { addLoraStack } from "./lora.js";
import { reuseImage } from "./reuse.js";

/* ------------------------------------------------------------------ style profiles */
/* Table, undo record and the edited check live in web/core/style.js, where dev/test_style.mjs can reach them.
   Everything here is a convenience over that module: nothing new is serialized. */
const styleNodes = () => app.graph?._nodes || [];
const classOf = (n) => n.comfyClass || n.type;

function checkpointName() {
  const studio = styleNodes().find((n) => classOf(n) === "ApexStudio");
  if (!studio) return "";
  const widget = (studio.widgets || []).find((w) => w.name === "model_file");
  return String(widget?.value || "");
}

function addStylePreset(ctrl) {
  const { node } = ctrl;
  const section = plate("Style");
  const msg = h("div", { class: "apx-modehint" }, "");
  const painted = () => styleNodes().forEach((n) => n._apxCtrl?.refresh());
  const props = () => (node.properties = { ...(node.properties || {}) });

  const seg = segmented([...Object.entries(STYLES).map(([value, p]) => ({ value, label: p.label })),
    { value: CUSTOM, label: "Custom" }], styleStatus(styleNodes(), node).key, (value) => {
    if (value === CUSTOM) {
      props().apexStyle = CUSTOM;
      msg.textContent = "";
    } else {
      const touched = applyStyle(styleNodes(), node, value);
      msg.textContent = touched
        ? `Set on ${touched} fix card${touched === 1 ? "" : "s"}. You can still edit each one.`
        : "No fix cards in this workflow.";
    }
    painted();
    paintChip();
    ctrl.contentChanged();
  }, { title: "Art style" });

  /* A guess from the checkpoint name, offered once and never applied on its own. */
  const chip = h("div", { class: "apx-chiprow", hidden: true });
  const useChip = button("", () => {
    const key = chip.dataset.key;
    if (!key) return;
    applyStyle(styleNodes(), node, key);
    setSegmented(seg, key);
    msg.textContent = `Set from the model name on the fix cards. Change it freely.`;
    painted();
    paintChip();
    ctrl.contentChanged();
  }, { kind: "ghost", title: "Set this style on the fix cards" });
  const dropChip = button("Dismiss", () => {
    props().apexStyleDismissed = checkpointName();
    paintChip();
    ctrl.contentChanged();
  }, { kind: "ghost", title: "Stop suggesting this style for this model" });
  chip.append(useChip, dropChip);

  function paintChip() {
    const name = checkpointName();
    const key = suggestStyle(name);
    const show = key && key !== styleStatus(styleNodes(), node).key && node.properties?.apexStyleDismissed !== name;
    chip.hidden = !show;
    chip.dataset.key = show ? key : "";
    if (show) useChip.textContent = `Model looks like ${STYLES[key].label} \u00b7 use it`;
  }

  const undo = button("Undo style", () => {
    const restored = undoStyle(styleNodes(), node);
    if (!restored) return;
    setSegmented(seg, CUSTOM);
    msg.textContent = `Back to your own values on ${restored} card${restored === 1 ? "" : "s"}.`;
    painted();
    paintChip();
    ctrl.contentChanged();
  }, { kind: "ghost", iconName: "undo", title: "Put back the values from before the style" });

  /* A reload keeps the style. If a value moved since, say so and leave it alone. */
  const status = styleStatus(styleNodes(), node);
  if (status.key !== CUSTOM) {
    msg.textContent = status.edited
      ? `${status.label} \u00b7 edited: a value no longer matches the style, so it was not re-applied.`
      : `${status.label} \u00b7 ${status.touched} fix card${status.touched === 1 ? "" : "s"}.`;
  }
  paintChip();
  section.body.append(seg, chip, msg, undo);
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
