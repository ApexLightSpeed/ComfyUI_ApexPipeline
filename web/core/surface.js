/* Surface factory: one DOM surface per node via addDOMWidget, dual-renderer safe.
   Contract (docs/research/n1_frontend_architecture.md §8):
   - unique widget type 'apex.surface' (no Vue registry collision)
   - element owns intrinsic height (min-height + height:100%); classic probes report it
   - state lives on the controller + node.properties, never in mount-local variables
   - no node.size → element height writes in Vue mode (measure→resize loop)

   Performance contract (tests/browser/artifacts/event_diagnosis.json):
   The host calls getHeight/getMinHeight from node.arrange() on EVERY drawn
   frame in both renderers. Probes must therefore be O(1): they return a cached
   height and only re-measure when contentChanged()/onResize invalidated it.
   A per-probe DOM walk (ancestor getComputedStyle + height lift + per-child
   offsetHeight) caused ~500 forced layouts per drag gesture. */

import { h } from "./dom.js";
import { hideNativeWidgets, uiProps, normalizeModelWidgetPaths } from "./binding.js";
import { attachTimingSummary } from "./timing_summary.js";

const STAGE_LABEL = { studio: "STUDIO", canvas: "CANVAS", stage: "FIX", edit: "EDIT", finish: "FINISH", review: "CHECKPOINT", output: "SAVE", preview: "PREVIEW", mask: "MASK" };

/* Apex crest: a diamond frame around a peaked "A" — the house mark. */
function crest() {
  const NS = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(NS, "svg");
  svg.setAttribute("viewBox", "0 0 32 32");
  svg.setAttribute("width", "17");
  svg.setAttribute("height", "17");
  const mk = (d, attrs = {}) => {
    const el = document.createElementNS(NS, "path");
    el.setAttribute("d", d);
    el.setAttribute("fill", "none");
    el.setAttribute("stroke", "currentColor");
    for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, String(v));
    return el;
  };
  svg.append(
    mk("M16 2.5 29.5 16 16 29.5 2.5 16Z", { "stroke-width": "1.3" }),
    mk("M9.5 22 16 10 22.5 22", { "stroke-width": "2", "stroke-linecap": "round", "stroke-linejoin": "round" }),
    mk("M12.8 17.4 h6.4", { "stroke-width": "1.3", "stroke-linecap": "round" }),
  );
  return svg;
}

const TITLE_H = 30;
const MARGIN = 10;

export function mountSurface(node, spec) {
  const el = h("div", {
    class: `apx-surface apx-${spec.kind}`,
    dataset: { apxKind: spec.kind, nodeId: String(node.id) },
  });
  el.style.minHeight = spec.minHeight + "px";
  el.style.setProperty("--comfy-widget-min-height", spec.minHeight + "px");
  el.style.setProperty("--comfy-widget-height", spec.minHeight + "px");

  const abort = new AbortController();
  let lastGoodHeight = spec.minHeight;
  let lastWrittenHeight = spec.minHeight;
  let dirty = true;
  let cullWatcher = null;
  let layoutRaf1 = 0;
  let layoutRaf2 = 0;
  let mountCheckTimeout = 0;
  let mountObserver = null;
  let settleTimeout = 0;
  let focusRestoreTimeout = 0;
  let resizeIdleTimer = 0;
  // resize safety state (used by applyContentChange below; declared up here so nothing can reach it too early)
  const RESIZE_IDLE_MS = 250;
  const MAX_SIZE_WRITES_PER_SEC = 6;
  const sizeWrites = [];
  let breakerWarned = false;

  const ctrl = {
    node,
    el,
    kind: spec.kind,
    // always the node's current properties: ComfyUI replaces that object while a workflow loads, so a reference taken at build time goes stale
    get props() { return uiProps(node); },
    signal: abort.signal,
    refreshers: [],
    resizeHandlers: [],
    onExecuted: null,
    banner: null,
    onRefresh(fn) { this.refreshers.push(fn); },
    onResize(fn) { if (typeof fn === "function") this.resizeHandlers.push(fn); },
    surfaceHeightBudget() { return Math.max(0, Number(node.size?.[1]) - TITLE_H - MARGIN * 4); },
    refresh() {
      for (const fn of this.refreshers) {
        try { fn(); } catch (e) { console.error("[Apex] surface refresh failed", e); }
      }
    },
    showBanner(text, kind = "warn") {
      if (!ctrl.banner) {
        ctrl.banner = h("div", { class: "apx-banner", role: "alert" });
        el.append(ctrl.banner);
      }
      ctrl.banner.className = `apx-banner apx-banner-${kind}`;
      ctrl.banner.textContent = text;
      ctrl.banner.hidden = false;
      contentChanged();
    },
    hideBanner() {
      if (ctrl.banner) ctrl.banner.hidden = true;
    },
    contentChanged,
    measure,
    /* Commit any pending debounced text edits (Ctrl+Enter can queue while an
       input is still focused, before the debounce timer fires). */
    flushInputs() {
      for (const input of el.querySelectorAll("input, textarea")) input._apxFlush?.();
    },
    destroy() {
      if (abort.signal.aborted) return;
      abort.abort();
      cullWatcher?.disconnect();
      mountObserver?.disconnect();
      mountObserver = null;
      if (layoutRaf1) cancelAnimationFrame(layoutRaf1);
      if (layoutRaf2) cancelAnimationFrame(layoutRaf2);
      layoutRaf1 = layoutRaf2 = 0;
      clearTimeout(mountCheckTimeout);
      clearTimeout(settleTimeout);
      clearTimeout(focusRestoreTimeout);
      clearTimeout(resizeIdleTimer);
      mountCheckTimeout = settleTimeout = focusRestoreTimeout = resizeIdleTimer = 0;
      for (const input of el.querySelectorAll("input, textarea")) input._apxCancel?.();
      this.refreshers.length = 0;
      this.resizeHandlers.length = 0;
      this.onExecuted = null;
      this.onGenerationTiming = null;
      this.runTimer = null;
      this.timingSummary = null;
      if (node._apxCtrl === this) node._apxCtrl = null;
    },
  };

  // Classic renderer: paint the native title bar with the Apex gradient so
  // the node shell and surface read as one cohesive component. Vue renderer
  // uses CSS overrides (surface.css :has(.apx-surface)) for the same effect.
  // onDrawTitleBar replaces the default title bar background; the host still
  // draws the title text and collapse box on top afterwards.
  const prevTitleBar = node.onDrawTitleBar;
  node.onDrawTitleBar = (ctx, titleHeight, size, scale, fgcolor) => {
    const grad = ctx.createLinearGradient(0, -titleHeight, 0, 0);
    grad.addColorStop(0, "#0e1117"); // --apx-bg2
    grad.addColorStop(1, "#0a0c11"); // --apx-bg1
    ctx.fillStyle = grad;
    ctx.beginPath();
    const r = 10; // matches surface border-radius
    ctx.roundRect(0, -titleHeight, size[0], titleHeight, [r, r, 0, 0]);
    ctx.fill();
    // Gold hairline at the title/body seam
    ctx.fillStyle = "rgba(205, 165, 95, 0.28)"; // --apx-gold-line
    ctx.fillRect(0, -1, size[0], 1);
  };

  /* Connector zone (classic renderer). The socket rows above the surface are
     drawn on the canvas, and nodes with many outputs left a large empty black
     rectangle there. Paint the supplied marble art behind the sockets, dimmed so
     the socket labels stay readable. The art is drawn unmodified (cover-fit);
     only a translucent veil is layered on top. Runs under the slots because the
     host calls onDrawBackground before drawing them. The Vue renderer lays the
     sockets out as DOM, so it is not touched here. */
  const portArt = new Image();
  portArt.onload = () => window.app?.canvas?.setDirty?.(true, true);
  portArt.src = new URL("../apex-port-flow.jpg", import.meta.url).href + "?v=11";
  const prevBackground = node.onDrawBackground;
  node.onDrawBackground = function (ctx) {
    prevBackground?.apply(this, arguments);
    if (window.LiteGraph?.vueNodesMode || this.flags?.collapsed) return;
    if (!portArt.complete || !portArt.naturalWidth) return;
    const ins = (this.inputs || []).filter((i) => !i.widget || i.link != null).length;
    const rows = Math.max(ins, (this.outputs || []).length);
    if (!rows) return;
    const slotH = window.LiteGraph?.NODE_SLOT_HEIGHT || 20;
    const w = this.size[0];
    const hgt = Math.min(rows * slotH + 8, Math.max(0, this.size[1] - 8));
    if (hgt < 24) return;
    const scale = Math.max(w / portArt.naturalWidth, hgt / portArt.naturalHeight);
    const dw = portArt.naturalWidth * scale, dh = portArt.naturalHeight * scale;
    ctx.save();
    ctx.beginPath();
    ctx.rect(0, 0, w, hgt);
    ctx.clip();
    ctx.globalAlpha = 0.9;
    ctx.drawImage(portArt, (w - dw) / 2, (hgt - dh) / 2, dw, dh);
    ctx.globalAlpha = 1;
    ctx.fillStyle = "rgba(6, 7, 10, 0.46)"; // veil keeps socket labels legible
    ctx.fillRect(0, 0, w, hgt);
    ctx.fillStyle = "rgba(205, 165, 95, 0.26)"; // gold hairline under the zone
    ctx.fillRect(0, hgt - 1, w, 1);
    ctx.restore();
  };

  /* Masthead: crest + APEX wordmark + stage index. Noninteractive, ties the
     native node shell (title bar) to the plate body. Identical DOM in both
     renderers; hero artwork below is left untouched. */
  const masthead = h("div", { class: "apx-masthead" },
    h("span", { class: "apx-crest", "aria-hidden": "true" }, crest()),
    h("span", { class: "apx-wordmark" },
      h("span", { class: "apx-wordmark-text" }, "APEX"),
      h("span", { class: "apx-wordmark-rule" })),
    h("span", { class: "apx-masthead-tag", "aria-hidden": "true" },
      h("b", {}, "◆"), " " + (STAGE_LABEL[spec.kind] || String(spec.kind).toUpperCase())));
  el.append(masthead);

  if (spec.art) {
    const heroImg = h("img", { class: "apx-hero-img", src: spec.art, alt: "", draggable: false });
    heroImg.addEventListener("load", () => contentChanged());
    el.append(h("div", { class: "apx-hero" }, heroImg, h("div", { class: "apx-vein" })));
  }
  const body = h("div", { class: "apx-body" });
  el.append(body);
  ctrl.body = body;

  try {
    normalizeModelWidgetPaths(node);
    spec.build(ctrl);
    ctrl.timingSummary = attachTimingSummary(ctrl);
    body.append(ctrl.timingSummary.root);
  } catch (error) {
    ctrl.destroy();
    throw error;
  }

  function measure() {
    // Probes run per drawn frame: return the cache unless content changed.
    if (!dirty) return lastGoodHeight;
    // offsetWidth is 0 while culled (host display:none) or not yet mounted, and
    // stays below spec.width until the host applies our width. Keep the cache
    // (and the dirty flag) so the next probe after layout settles re-measures.
    const w = el.offsetWidth;
    if (!el.isConnected || w < spec.width - 40) return lastGoodHeight;
    dirty = false;
    // Classic hosts constrain the element to the wrapper height, which shrinks
    // flex children and hides the true content height. Lift the constraint for
    // one synchronous layout pass (restored before paint, so no flicker).
    // The Nodes 2.0 host also wraps the element in a flex column that stretches its child (flex: 1 1 0%) to the
    // height the node currently has. `height: auto` alone does not beat that, so the "content height" read here was
    // really the current card height: every pixel the user dragged was measured back as content, the minimum height
    // grew with it, and the card ran away from the cursor. Lift the stretch for the same synchronous pass.
    const prev = el.style.height;
    const prevFlex = el.style.flex;
    el.style.height = "auto";
    el.style.flex = "0 0 auto";
    let sum = 0;
    for (const child of el.children) {
      // overlays (drawers, banners positioned absolute) must not feed sizing
      const cs = getComputedStyle(child);
      if (cs.position === "absolute" || cs.position === "fixed") continue;
      // offsetHeight excludes margins; the banner's 12px bottom margin was
      // being clipped out of the measurement.
      sum += (child.offsetHeight || 0)
        + (parseFloat(cs.marginTop) || 0) + (parseFloat(cs.marginBottom) || 0);
    }
    el.style.height = prev;
    el.style.flex = prevFlex;
    if (sum > 0) lastGoodHeight = Math.max(spec.minHeight, sum);
    return lastGoodHeight;
  }

  /* Card height fitting, made safe against feedback loops.
     The host calls node.onResize on every pointer move while the user drags a card's corner. Writing node.size from
     inside that call fights the drag: the card jumps back to its content height and can keep growing while the mouse
     button is held. So:
       - while a resize is going on, nothing is written; one grow-only correction runs shortly after the last
         resize event (a card is never made smaller than its content, and a size the user chose is never undone);
       - changes in content (a plate opens, a picture loads) still fit the card to its content, growing or shrinking;
       - a circuit breaker allows at most MAX_SIZE_WRITES_PER_SEC height writes per second, so no loop can run away. */

  function targetNodeHeight(hh) {
    return Math.max(spec.minHeight + TITLE_H + MARGIN * 4, hh + TITLE_H + MARGIN * 4);
  }

  function writeNodeHeight(target) {
    const now = performance.now();
    while (sizeWrites.length && now - sizeWrites[0] > 1000) sizeWrites.shift();
    if (sizeWrites.length >= MAX_SIZE_WRITES_PER_SEC) {
      if (!breakerWarned) {
        breakerWarned = true;
        console.warn("[Apex] this card's size kept changing; automatic height fitting is paused for a moment", node.type, node.id);
      }
      return;
    }
    sizeWrites.push(now);
    node.size[1] = target;
  }

  function applyContentChange(fromResize) {
    dirty = true;
    const hh = measure();
    const classic = !window.LiteGraph?.vueNodesMode;
    if (hh !== lastWrittenHeight) {
      lastWrittenHeight = hh;
      el.style.setProperty("--comfy-widget-height", hh + "px");
      if (classic && !fromResize) {
        const target = targetNodeHeight(hh);
        if (Math.abs(target - node.size[1]) > 2) writeNodeHeight(target);
      }
    }
    if (fromResize && classic) {
      clearTimeout(resizeIdleTimer);
      resizeIdleTimer = setTimeout(() => {
        resizeIdleTimer = 0;
        if (abort.signal.aborted) return;
        dirty = true;
        const target = targetNodeHeight(measure());
        if (node.size[1] < target - 2) writeNodeHeight(target);   // grow only
        window.app?.canvas?.setDirty?.(true, true);
      }, RESIZE_IDLE_MS);
    }
    window.app?.canvas?.setDirty?.(true, true);
  }

  function contentChanged() { applyContentChange(false); }
  ctrl.contentChanged = contentChanged;

  const domWidget = node.addDOMWidget("apex_surface", "apex.surface", el, {
    serialize: false,
    hideOnZoom: false,
    margin: MARGIN,
    // classic wrapper = probe - 2*margin, so report content + the margin pair
    getMinHeight: () => measure() + MARGIN * 2,
    getHeight: () => measure() + MARGIN * 2,
    getValue: () => "",
    setValue: () => {},
  });
  domWidget.serialize = false;
  domWidget._apxSurface = true;
  hideNativeWidgets(node, domWidget);

  const minNodeWidth = Math.max(Number(node.min_size?.[0]) || 0, spec.width);
  const minNodeHeight = Math.max(Number(node.min_size?.[1]) || 0, spec.minHeight + TITLE_H + MARGIN * 4);
  node.min_size = [minNodeWidth, minNodeHeight];
  node.size[0] = Math.max(node.size[0] || 0, minNodeWidth);
  node.size[1] = Math.max(node.size[1] || 0, minNodeHeight);

  const prevRemoved = node.onRemoved;
  const prevResize = node.onResize;
  const prevExecuted = node.onExecuted;
  node.onRemoved = function () {
    ctrl.destroy();
    portArt.onload = null;
    portArt.onerror = null;
    portArt.src = "data:,";
    node.onDrawTitleBar = prevTitleBar;
    node.onDrawBackground = prevBackground;
    node.onRemoved = prevRemoved;
    node.onResize = prevResize;
    if (prevExecuted) node.onExecuted = prevExecuted;
    else delete node.onExecuted;
    prevRemoved?.apply(this, arguments);
  };

  node.onResize = function () {
    prevResize?.apply(this, arguments);
    for (const fn of ctrl.resizeHandlers) {
      try { fn(); } catch (e) { console.error("[Apex] resize handler failed", e); }
    }
    applyContentChange(true);
  };

  /* Interaction isolation (evidence: artifacts/event_diagnosis.json).
     Clicks on non-interactive plate areas blurred the focused input and handed
     focus to the host container/node; classic off-viewport culling
     (wrapper display:none) blurred it with no restore on return. */
  // Real form controls the user can legitimately focus. Host shells like
  // Vue's lg-node carry tabindex="0" for accessibility but are NOT real inputs
  // — including [tabindex] in this selector would treat every click on a plate
  // as "interactive" (lg-node is an ancestor) and skip focus retention.
  const CONTROL = "input, textarea, select, button, a[href], [contenteditable=true]";
  // Focus retention: clicking a non-interactive plate area must not hand
  // focus to the host node shell. preventDefault on pointerdown/mousedown at
  // our element blocks the default focus action in classic. Vue's lg-node
  // shell is a focusable ancestor: the browser moves focus to it regardless
  // of a descendant's preventDefault, and WidgetDOM.vue stops propagation at
  // its domEl boundary. So additionally arm a one-shot focusout that restores
  // the last interactive element inside the surface when focus escapes to a
  // non-interactive host shell (lg-node / litegraph grid). The guard is
  // disarmed by a legitimate focus move to a real control.
  let armed = null;
  const keepFocus = (e) => {
    if (e.button !== 0) return;
    const t = e.target;
    if (t instanceof Element && t.closest(CONTROL)) { armed = null; return; }
    // Keep the current input focus (native-canvas feel); click still fires.
    e.preventDefault();
    const a = document.activeElement;
    if (a instanceof Element && el.contains(a) && a.closest(CONTROL)) {
      armed = a; // restore target if the host steals focus on this gesture
    }
  };
  el.addEventListener("pointerdown", keepFocus, { capture: true, signal: abort.signal });
  el.addEventListener("mousedown", keepFocus, { capture: true, signal: abort.signal });
  el.addEventListener("focusout", (e) => {
    if (!armed) return;
    const dest = e.relatedTarget;
    // relatedTarget may be null when focus lands on a non-focusable container;
    // check activeElement as fallback.
    const landed = dest instanceof Element ? dest : document.activeElement;
    if (landed instanceof Element && landed.closest(CONTROL)) { armed = null; return; }
    if (landed instanceof Element && el.contains(landed)) { armed = null; return; }
    const t = armed; armed = null;
    // Restore on next tick so the host's focus handler completes first.
    clearTimeout(focusRestoreTimeout);
    focusRestoreTimeout = setTimeout(() => {
      focusRestoreTimeout = 0;
      if (!abort.signal.aborted && t.isConnected && !el.contains(document.activeElement)) t.focus({ preventScroll: true });
    }, 0);
  }, { capture: true, signal: abort.signal });

  /* Cull/navigation focus retention. Chromium blurs synchronously when the
     classic host applies wrapper display:none, so the MutationObserver runs
     after document.activeElement is already BODY. Record the focused control
     on focusin/focusout instead of sampling activeElement inside the observer. */
  let pendingRestore = null;
  let lastDisplay = "";
  const isControlEl = (t) => t instanceof Element && !!t.closest(CONTROL);
  el.addEventListener("focusin", (e) => {
    pendingRestore = isControlEl(e.target) ? e.target : null;
    watchCull();
  }, { signal: abort.signal });
  el.addEventListener("focusout", (e) => {
    const toInside = e.relatedTarget instanceof Element && el.contains(e.relatedTarget);
    if (!toInside && isControlEl(e.target)) pendingRestore = e.target;
  }, { capture: true, signal: abort.signal });
  document.addEventListener("focusin", (e) => {
    // An intentional focus move to a real control cancels the restore.
    if (pendingRestore && !el.contains(e.target) && isControlEl(e.target)) pendingRestore = null;
  }, { signal: abort.signal });
  document.addEventListener("pointerdown", (e) => {
    // Clicking away is explicit navigation, not off-viewport culling.
    if (pendingRestore && !(e.target instanceof Element && el.contains(e.target))) pendingRestore = null;
  }, { capture: true, signal: abort.signal });
  // Tab is explicit keyboard navigation; never yank focus back into the surface.
  document.addEventListener("keydown", (e) => {
    if (e.key === "Tab") { armed = null; pendingRestore = null; }
  }, { capture: true, signal: abort.signal });

  function watchCull() {
    const wrapper = el.parentElement;
    if (cullWatcher || !wrapper) return;
    lastDisplay = wrapper.style.display;
    cullWatcher = new MutationObserver(() => {
      const w = el.parentElement;
      if (!w) return;
      const d = w.style.display;
      if (d === lastDisplay) return;
      const was = lastDisplay;
      lastDisplay = d;
      if (d !== "none" && was === "none" && pendingRestore) {
        const t = pendingRestore;
        pendingRestore = null;
        if (t.isConnected && el.contains(t) && !el.contains(document.activeElement)) {
          t.focus({ preventScroll: true });
        }
      }
    });
    // The host rewrites transform every pan frame; the callback only compares
    // the inline display string, so it stays O(1) with no layout reads.
    cullWatcher.observe(wrapper, { attributes: true, attributeFilter: ["style"] });
  }

  /* Wheel over the surface zooms/pans the canvas, mirroring the Vue host's
     TransformPane forwarding (classic hosts otherwise swallow it). Focused
     scroll regions keep native scroll via data-capture-wheel — except true
     canvas gestures (Ctrl/Meta zoom or horizontal pan), which must always
     reach the canvas; otherwise the prompt area becomes a zoom dead-zone. */
  el.addEventListener("wheel", (e) => {
    const t = e.target;
    const cap = t instanceof Element ? t.closest('[data-capture-wheel="true"]') : null;
    const gesture = e.ctrlKey || e.metaKey || Math.abs(e.deltaX) > Math.abs(e.deltaY);
    if (cap && cap.contains(document.activeElement) && !gesture) return;
    const canvasEl = window.app?.canvas?.canvas;
    if (!canvasEl) return;
    e.preventDefault();
    e.stopPropagation();
    canvasEl.dispatchEvent(new WheelEvent("wheel", {
      clientX: e.clientX, clientY: e.clientY, deltaX: e.deltaX, deltaY: e.deltaY,
      deltaMode: e.deltaMode, ctrlKey: e.ctrlKey, metaKey: e.metaKey, shiftKey: e.shiftKey,
    }));
  }, { passive: false, signal: abort.signal });

  ctrl.handleExecuted = (msg) => {
    try { ctrl.onExecuted?.(msg); } catch (e) { console.error("[Apex] onExecuted handler failed", e); }
    try { ctrl.runTimer?.acceptMessage(msg); } catch (e) { console.error("[Apex] timer payload handling failed", e); }
    try { ctrl.timingSummary?.acceptMessage(msg); } catch (e) { console.error("[Apex] timing summary rendering failed", e); }
    ctrl.refresh();
  };
  node.onExecuted = function () {
    const result = prevExecuted?.apply(this, arguments);
    ctrl.handleExecuted(arguments[0]);
    return result;
  };

  // No silent degradation: if the host never mounts the element, say so visibly.
  mountCheckTimeout = setTimeout(() => {
    mountCheckTimeout = 0;
    if (abort.signal.aborted) return;
    const inGraph = (window.app?.graph?._nodes || []).includes(node);
    if (inGraph && !node.collapsed && !el.isConnected) {
      const warning = "Apex surface was not mounted by the host. Reload the workflow; " +
        "if this persists, report it with the browser console log.";
      ctrl.showBanner(warning);
      console.warn("[Apex] surface not connected", node.type, node.id,
        "vueNodesMode=", window.LiteGraph?.vueNodesMode);
      // The host may attach a DOM widget after nodeCreated (for example while
      // restoring a large graph). Keep the diagnostic visible until the same
      // element really mounts, then clear only this now-stale mount warning.
      // If it never connects, the warning remains visible for the user.
      mountObserver = new MutationObserver(() => {
        if (!el.isConnected) return;
        mountObserver?.disconnect();
        mountObserver = null;
        if (ctrl.banner?.textContent === warning) ctrl.hideBanner();
        ctrl.contentChanged();
      });
      mountObserver.observe(document.documentElement || document, { childList: true, subtree: true });
      if (el.isConnected) {
        mountObserver.disconnect();
        mountObserver = null;
        if (ctrl.banner?.textContent === warning) ctrl.hideBanner();
        ctrl.contentChanged();
      }
    }
  }, 2500);

  contentChanged();
  // The host settles wrapper width/position over the next frames; the first
  // measurement can run against a stale narrow width and must be corrected.
  layoutRaf1 = requestAnimationFrame(() => {
    layoutRaf1 = 0;
    if (abort.signal.aborted) return;
    layoutRaf2 = requestAnimationFrame(() => {
      layoutRaf2 = 0;
      if (!abort.signal.aborted) contentChanged();
    });
  });
  settleTimeout = setTimeout(() => {
    settleTimeout = 0;
    if (!abort.signal.aborted) contentChanged();
  }, 400);
  return ctrl;
}

/* Inject the scoped stylesheets once (served from /extensions/apex-pipeline/). */
export function installStyles() {
  if (document.getElementById("apx-noir-styles")) return;
  const holder = h("div", { id: "apx-noir-styles" });
  for (const sheet of ["core/tokens.css", "core/surface.css", "core/extra.css"]) {
    holder.append(h("link", { rel: "stylesheet", href: new URL("../" + sheet, import.meta.url).href }));
  }
  document.head.append(holder);
}
