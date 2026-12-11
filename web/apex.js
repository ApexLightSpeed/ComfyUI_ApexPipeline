/* APEX Noir — ComfyUI frontend entry for the graph-expanded product nodes and the APEX Library. */

import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";
import { installStyles, mountSurface } from "./core/surface.js";
import { normalizeModelWidgetPaths } from "./core/binding.js";
import { buildSurface, SURFACES, findCanvas, applyPrompt, reuseImage, canvasHolding, anyHolding } from "./surfaces.js";
import { openLibrary } from "./library.js";
import { installPreviewFilter, installStatus, installExecutedRouter } from "./core/events.js";
import { installContinuity } from "./core/continuity.js";

installStyles();

const STAGE_SEED_NODES = new Set(["ApexImageIn", "ApexFaceFix", "ApexEyeFix", "ApexHandFix", "ApexDetailer", "ApexInpaint", "ApexOutpaint", "ApexIdentityEdit", "ApexUpscale"]);

function eachApex(fn) {
  for (const node of app.graph?._nodes || []) if (node._apxCtrl) fn(node._apxCtrl, node);
}

function showLibrary(tab = "gallery") {
  openLibrary({
    tab,
    onUsePrompt: (p) => { const c = findCanvas(); if (c) applyPrompt(c, p); else navigator.clipboard?.writeText(p.text || ""); },
    onReuseImage: (item) => { const c = findCanvas(); if (c) reuseImage(c, item); },
  });
}

app.registerExtension({
  name: "Apex.Noir.Product",

  commands: [{ id: "Apex.OpenLibrary", label: "Open APEX Library", icon: "pi pi-star", function: () => showLibrary("gallery") },
             { id: "Apex.OpenPrompts", label: "Open APEX Prompt Library", icon: "pi pi-book", function: () => showLibrary("prompts") }],
  keybindings: [{ combo: { key: "l", alt: true }, commandId: "Apex.OpenLibrary" }],

  nodeCreated(node) {
    const id = node.comfyClass || node.type;
    const spec = SURFACES[id];
    if (!spec) return;
    try {
      node._apxCtrl = mountSurface(node, { ...spec, art: spec.art ? new URL(spec.art, import.meta.url).href + "?v=11" : null, build: buildSurface });
    } catch (error) {
      console.error(`[Apex] Could not mount ${id} Noir surface; native controls remain available.`, error);
    }
    // Stages start with a LOCKED seed so "re-roll this stage" is a deliberate click, never a side effect of running.
    if (STAGE_SEED_NODES.has(id)) {
      const list = node.widgets || [];
      const i = list.findIndex((w) => w.name === "seed");
      const comp = list[i + 1];
      if (i >= 0 && comp && /control/i.test(comp.name)) comp.value = "fixed";
    }
  },

  loadedGraphNode(node) { normalizeModelWidgetPaths(node); node._apxCtrl?.refresh(); },
  afterConfigureGraph() { eachApex((ctrl) => { normalizeModelWidgetPaths(ctrl.node); ctrl.refresh(); }); },
  refreshComboInNodes() { eachApex((ctrl) => ctrl.refresh()); },

  async setup() {
    const continuity = installContinuity({ app, api, isHolding: canvasHolding, anyHolding });
    const originalQueue = app.queuePrompt;
    if (typeof originalQueue === "function") {
      app.queuePrompt = (...args) => {
        eachApex((ctrl) => ctrl.flushInputs());
        continuity.beforeQueue();
        const queued = originalQueue.call(app, ...args);
        // Seeds with no host "control after generate" widget: re-roll unlocked Canvas seeds once the prompt has been captured.
        const afterRun = () => {   // runs whether the queue call succeeded or failed; swallows nothing the caller sees
          continuity.afterQueue();
          for (const n of app.graph?._nodes || []) {
            if ((n.comfyClass || n.type) !== "ApexCanvas" || !n._apxCtrl) continue;
            const list = n.widgets || [];
            const i = list.findIndex((x) => x.name === "seed");
            if (i < 0 || /control/i.test(list[i + 1]?.name || "")) continue;
            if (n._apxCtrl.props?.seedLocked === false) { list[i].value = Math.floor(Math.random() * 4294967295); n._apxCtrl.refresh(); }
          }
        };
        Promise.resolve(queued).then(afterRun, afterRun);   // (not .finally: that would leave an unhandled rejection and a second error toast)
        return queued;
      };
    }
    document.addEventListener("keydown", (event) => {
      if ((event.ctrlKey || event.metaKey) && event.key === "Enter") eachApex((ctrl) => ctrl.flushInputs());
    }, true);
    const refresh = () => eachApex((ctrl) => ctrl.refresh());
    for (const name of ["execution_start", "execution_success", "execution_error", "execution_interrupted"]) api.addEventListener(name, refresh);

    // No host thumbnail under APEX cards (they draw their own picture), and live per-card run status.
    const cardFor = (id) => (app.graph?._nodes || []).find((n) => String(n.id) === String(id))?._apxCtrl || null;
    installPreviewFilter(api, (id) => !!cardFor(id));
    installExecutedRouter(api, cardFor);
    installStatus(api, cardFor, (fn) => eachApex((ctrl) => fn(ctrl)));

    // Library entry points: sidebar tab when the host supports it, otherwise a small floating button.
    let registered = false;
    try {
      app.extensionManager?.registerSidebarTab?.({
        id: "apex-library", icon: "pi pi-star", title: "APEX", tooltip: "APEX Library (Alt+L)", type: "custom",
        render: (el) => {
          el.innerHTML = "";
          const box = document.createElement("div");
          box.className = "apx-portal";
          box.style.cssText = "padding:16px;display:flex;flex-direction:column;gap:10px;font-family:var(--apx-font);color:var(--apx-ink)";
          const title = document.createElement("div");
          title.textContent = "APEX LIBRARY";
          title.style.cssText = "font-family:var(--apx-display);letter-spacing:.22em;color:var(--apx-gold-hi);font-size:13px;margin-bottom:4px";
          box.append(title);
          for (const [label, tab] of [["Rate & browse images", "gallery"], ["Prompt library", "prompts"], ["Duel: rank your best", "duel"], ["My insights", "stats"]]) {
            const b = document.createElement("button");
            b.className = "apx-btn apx-btn-ghost";
            b.type = "button";
            b.textContent = label;
            b.onclick = () => showLibrary(tab);
            box.append(b);
          }
          el.append(box);
        },
      });
      registered = typeof app.extensionManager?.registerSidebarTab === "function";
    } catch (error) { console.warn("[Apex] sidebar tab unavailable", error); }
    if (!registered) {
      const pill = document.createElement("button");
      pill.className = "apx-portal apx-btn apx-btn-primary";
      pill.type = "button";
      pill.textContent = "APEX Library";
      pill.style.cssText = "position:fixed;left:14px;bottom:14px;z-index:900";
      pill.onclick = () => showLibrary("gallery");
      document.body.append(pill);
    }
    console.info("[Apex] Noir product surfaces active · renderer:", window.LiteGraph?.vueNodesMode ? "Nodes 2.0" : "classic");
  },
});
