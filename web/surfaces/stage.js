/* Stage and edit cards: before/after slider, run-to-here, re-roll, seed and pause. */
import { h, plate, button, iconButton } from "../core/dom.js";
import { setW } from "../core/binding.js";
import { createCompare } from "../core/compare.js";
import { styleStatus, missingText } from "../core/style.js";
import { civitaiUpscalersUrl } from "../core/modelhint.js";
import { app } from "../../../scripts/app.js";
import { seedControl, pauseToggle, addSections, remembered, remember, firstImage, abs, freezeCanvas, queueTo } from "./controls.js";

/* ------------------------------------------------------------------ stage / edit cards */
export function buildStage(ctrl, spec) {
  const refreshers = [];
  const cmp = createCompare({ onResize: () => ctrl.contentChanged(), signal: ctrl.signal });
  const meta = h("span", { class: "apx-stage-meta" }, "waiting for a run");
  const orient = iconButton("swap", () => { cmp.setOrientation(cmp.orientation === "horizontal" ? "vertical" : "horizontal"); }, { title: "Switch slider direction" });
  const run = button("Run to here", () => { freezeCanvas(); queueTo(ctrl); }, { kind: "primary", iconName: "play", title: "Run every step up to this one. Unchanged earlier steps are cached, so only what changed runs." });
  const reroll = button("Re-roll this stage", () => {
    if (spec.seed) { setW(ctrl.node, spec.seed, Math.floor(Math.random() * 4294967295)); refreshers.forEach((r) => r()); }
    freezeCanvas(); queueTo(ctrl);
  }, { kind: "ghost", iconName: "dice", title: "New seed for this step only, then run up to here. Earlier steps stay as they are; later steps are not touched." });
  const ranWith = h("div", { class: "apx-ranwith", hidden: true });
  const box = plate("Before / after");
  box.body.append(h("div", { class: "apx-stagebox" }, cmp.root, h("div", { class: "apx-stage-actions" }, run, spec.seed ? reroll : null, orient, meta)), ranWith);
  ctrl.body.append(box.root);
  // Seed and Pause share one plate and one row: same controls, one section less height.
  const flow = plate(spec.seed ? "Seed & flow" : "Flow", { hint: spec.seed ? "this stage's own seed" : "" });
  flow.body.append(h("div", { class: "apx-flowrow" },
    spec.seed ? h("div", { class: "apx-flowseed" }, seedControl(ctrl, spec.seed, refreshers)) : null,
    pauseToggle(ctrl, refreshers)));
  ctrl.body.append(flow.root);
  addSections(ctrl, spec, refreshers);

  // A style that names an upscale model nobody has installed says so here, with a link. Never a silent fallback.
  const missingMsg = h("span", {});
  const missingHint = h("a", { class: "apx-hintlink", href: "#", target: "_blank", rel: "noopener noreferrer",
    title: "Opens civitai.com in a new tab. APEX sends nothing and downloads nothing." }, "Find it on Civitai");
  missingHint.addEventListener("click", (event) => {
    event.preventDefault();
    window.open(civitaiUpscalersUrl(missingHint.dataset.model || ""), "_blank", "noopener,noreferrer");
  });
  const missing = h("div", { class: "apx-modehint apx-missingmodel", hidden: true }, missingMsg, " ", missingHint);
  const paintMissing = () => {
    const nodes = app.graph?._nodes || [];
    const canvas = nodes.find((n) => (n.comfyClass || n.type) === "ApexCanvas");
    const text = canvas ? missingText(styleStatus(nodes, canvas)) : "";
    missingMsg.textContent = text;
    missingHint.dataset.model = text.split(" wants ")[1]?.replace(/^([^.]*\.[a-z0-9]+).*$/i, "$1") || "";
    missing.hidden = !text;
  };
  ctrl.body.append(missing);
  refreshers.push(paintMissing);
  paintMissing();

  const showLast = () => {
    const last = remembered(ctrl);
    if (last.a && last.b) cmp.setImages(abs(last.a), abs(last.b));
  };
  ctrl.onExecuted = (msg) => {
    // The node's ui payload names the model it really used (ADR-004). Absent = say nothing, never an error.
    const info = Array.isArray(msg.apex_info) ? msg.apex_info[0] : msg.apex_info;
    if (info) { ranWith.textContent = "Ran with: " + info; ranWith.hidden = false; }
    // the compare node sends the AFTER picture as a_images and the BEFORE picture as b_images
    const after = firstImage(msg, "a_images"), before = firstImage(msg, "b_images");
    if (before && after) {
      remember(ctrl, { a: before, b: after });
      cmp.setImages(abs(before), abs(after));
      meta.textContent = new Date().toLocaleTimeString();
    }
  };
  showLast();
  ctrl.onRefresh(() => refreshers.forEach((r) => r()));
}
