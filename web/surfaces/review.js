/* Checkpoint card: continue or hold, and the matching pause switch on the cards before it. */
import { h, plate, button, icon, row } from "../core/dom.js";
import { getW, setW } from "../core/binding.js";
import { app } from "../../../scripts/app.js";
import { queue } from "./controls.js";

/* ------------------------------------------------------------------ checkpoint */
export function buildReview(ctrl) {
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
  p.body.append(h("div", { class: "apx-checkpoint" }, state, row(go, hold)));
  ctrl.body.append(p.root);
  ctrl.onRefresh(paint); paint();
}
