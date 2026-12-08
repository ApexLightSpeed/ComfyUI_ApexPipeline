/* Before/after compare: directly draggable gold divider, no obstructive handles.
   Horizontal + vertical orientations, full keyboard support, scale-aware pointer math. */

import { h, icon, localPoint } from "./dom.js";

export function createCompare({ orientation = "horizontal", onResize = null, signal = null } = {}) {
  const beforeImg = h("img", { class: "apx-compare-img", alt: "Before", draggable: false });
  const afterImg = h("img", { class: "apx-compare-img", alt: "After", draggable: false });
  const afterWrap = h("div", { class: "apx-compare-after-wrap" }, afterImg);
  const divider = h("div", { class: "apx-compare-divider", role: "slider", tabindex: "0", "aria-label": "Compare divider", "aria-valuemin": "0", "aria-valuemax": "100" });
  const beforeTag = h("span", { class: "apx-compare-tag apx-compare-tag-before" }, "BEFORE");
  const afterTag = h("span", { class: "apx-compare-tag apx-compare-tag-after" }, "AFTER");
  const empty = h("div", { class: "apx-empty apx-compare-empty" }, icon("image", 20), h("span", {}, "Generate an image to compare stages"));
  const root = h("div", { class: "apx-compare", tabindex: "0" }, empty, beforeImg, afterWrap, divider, beforeTag, afterTag);

  let pos = 50;
  let vertical = orientation === "vertical";
  let hasImages = false;

  function paint() {
    root.classList.toggle("is-vertical", vertical);
    divider.setAttribute("aria-valuenow", String(Math.round(pos)));
    divider.setAttribute("aria-orientation", vertical ? "vertical" : "horizontal");
    if (vertical) {
      divider.style.top = pos + "%";
      divider.style.left = "";
      afterWrap.style.clipPath = `inset(${pos}% 0 0 0)`;
    } else {
      divider.style.left = pos + "%";
      divider.style.top = "";
      afterWrap.style.clipPath = `inset(0 0 0 ${pos}%)`;
    }
    const show = hasImages;
    for (const el of [beforeImg, afterWrap, divider, beforeTag, afterTag]) el.style.display = show ? "" : "none";
    empty.style.display = show ? "none" : "";
  }

  function setPos(p) {
    pos = Math.min(100, Math.max(0, p));
    paint();
  }

  function fromPointer(e) {
    const pt = localPoint(root, e);
    setPos(vertical ? (pt.y / (root.offsetHeight || 1)) * 100 : (pt.x / (root.offsetWidth || 1)) * 100);
  }

  root.addEventListener("pointerdown", (e) => {
    if (!hasImages) return;
    e.preventDefault();
    root.setPointerCapture(e.pointerId);
    fromPointer(e);
    const move = (ev) => fromPointer(ev);
    const up = () => {
      root.removeEventListener("pointermove", move);
      root.removeEventListener("pointerup", up);
      root.removeEventListener("pointercancel", up);
    };
    root.addEventListener("pointermove", move, { signal });
    root.addEventListener("pointerup", up, { signal, once: true });
    root.addEventListener("pointercancel", up, { signal, once: true });
  }, { signal });

  root.addEventListener("keydown", (e) => {
    const step = e.shiftKey ? 10 : 2;
    if (e.key === "ArrowLeft" || e.key === "ArrowUp") { e.preventDefault(); setPos(pos - step); }
    if (e.key === "ArrowRight" || e.key === "ArrowDown") { e.preventDefault(); setPos(pos + step); }
    if (e.key === "Home") { e.preventDefault(); setPos(0); }
    if (e.key === "End") { e.preventDefault(); setPos(100); }
  }, { signal });

  afterImg.addEventListener("load", () => {
    if (afterImg.naturalWidth && afterImg.naturalHeight) {
      root.style.aspectRatio = `${afterImg.naturalWidth} / ${afterImg.naturalHeight}`;
    }
    onResize?.();
  }, { signal });

  paint();

  return {
    root,
    setImages(beforeUrl, afterUrl) {
      hasImages = !!(beforeUrl && afterUrl);
      if (beforeUrl) beforeImg.src = beforeUrl;
      if (afterUrl) afterImg.src = afterUrl;
      if (!hasImages) root.style.aspectRatio = "";
      paint();
      onResize?.();
    },
    setOrientation(o) { vertical = o === "vertical"; paint(); },
    get orientation() { return vertical ? "vertical" : "horizontal"; },
    setPos,
    get pos() { return pos; },
  };
}