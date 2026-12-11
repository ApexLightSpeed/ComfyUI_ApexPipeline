/* Preview and Save cards: the picture, its rating, and the save settings. */
import { h, plate, button, emptyState } from "../core/dom.js";
import { api } from "../../../scripts/api.js";
import { stars, openLibrary, toast } from "../library.js";
import { addSections, remembered, remember, firstImage, abs, libCall, draftPath, findCanvas, applyPrompt } from "./controls.js";
import { reuseImage } from "./reuse.js";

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

export function buildPreview(ctrl) {
  const card = imageCard(ctrl);
  const p = plate("Preview", { hint: "any image" });
  p.body.append(card.frame, card.cap);
  ctrl.body.append(p.root);
  ctrl.onExecuted = (msg) => card.set(firstImage(msg, "images"));
}

export function buildSave(ctrl, spec) {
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
