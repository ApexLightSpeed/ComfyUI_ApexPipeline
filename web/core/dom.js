/* Noir Plates DOM helpers. Framework-free; every element scoped under .apx-surface/.apx-portal. */

export function h(tag, attrs = null, ...children) {
  const el = document.createElement(tag);
  if (attrs) {
    for (const [k, v] of Object.entries(attrs)) {
      if (v == null || v === false) continue;
      if (k === "class") el.className = v;
      else if (k === "style" && typeof v === "object") Object.assign(el.style, v);
      else if (k === "dataset") Object.assign(el.dataset, v);
      else if (k.startsWith("on") && typeof v === "function") el.addEventListener(k.slice(2), v);
      else if (k === "value") el.value = v;
      else if (k === "checked") el.checked = !!v;
      else if (k === "disabled") el.disabled = !!v;
      else el.setAttribute(k, v === true ? "" : String(v));
    }
  }
  append(el, children);
  return el;
}

export function append(el, children) {
  for (const c of children.flat(Infinity)) {
    if (c == null || c === false) continue;
    el.append(c instanceof Node ? c : document.createTextNode(String(c)));
  }
  return el;
}

export function clear(el) {
  while (el.firstChild) el.removeChild(el.firstChild);
  return el;
}

const ICON_PATHS = {
  search: "M10.5 3a7.5 7.5 0 1 0 4.55 13.46l4.24 4.25 1.42-1.42-4.25-4.24A7.5 7.5 0 0 0 10.5 3zm0 2a5.5 5.5 0 1 1 0 11 5.5 5.5 0 0 1 0-11z",
  caret: "M6 9l6 6 6-6",
  left: "M15 6l-6 6 6 6",
  right: "M9 6l6 6-6 6",
  star: "M12 2.6l2.9 5.9 6.5.95-4.7 4.58 1.1 6.47L12 17.45 6.2 20.5l1.1-6.47L2.6 9.45l6.5-.95z",
  grip: "M9 5h2v2H9zm4 0h2v2h-2zM9 11h2v2H9zm4 0h2v2h-2zM9 17h2v2H9zm4 0h2v2h-2z",
  plus: "M11 5h2v6h6v2h-6v6h-2v-6H5v-2h6z",
  x: "M6.4 5L5 6.4 10.6 12 5 17.6 6.4 19 12 13.4 17.6 19 19 17.6 13.4 12 19 6.4 17.6 5 12 10.6z",
  check: "M9.5 16.2L5.3 12l-1.4 1.4 5.6 5.6 12-12L20.1 5.6z",
  warn: "M12 2L1 21h22zm0 6l7.5 13h-15zM11 12v4h2v-4zm0 5v2h2v-2z",
  folder: "M3 5h6l2 2h10v12H3zm2 4v8h14V9z",
  copy: "M8 3h11v13h-2V5H8zm-3 5h11v13H5zm2 2v9h7v-9z",
  trash: "M9 3h6l1 2h4v2H4V5h4zm-3 6h12l-1 12H7zm4 2v8h2v-8zm4 0v8h2v-8z",
  up: "M12 5l7 7-1.4 1.4L13 8.8V20h-2V8.8l-4.6 4.6L5 12z",
  down: "M12 19l-7-7 1.4-1.4L11 15.2V4h2v11.2l4.6-4.6L19 12z",
  dice: "M4 4h16v16H4zm2 2v12h12V6zm3 2a1.5 1.5 0 1 1 0 3 1.5 1.5 0 0 1 0-3zm6 0a1.5 1.5 0 1 1 0 3 1.5 1.5 0 0 1 0-3zm-3 3a1.5 1.5 0 1 1 0 3 1.5 1.5 0 0 1 0-3zm-3 3a1.5 1.5 0 1 1 0 3 1.5 1.5 0 0 1 0-3zm6 0a1.5 1.5 0 1 1 0 3 1.5 1.5 0 0 1 0-3z",
  lock: "M12 2a5 5 0 0 0-5 5v3H5v12h14V10h-2V7a5 5 0 0 0-5-5zm0 2a3 3 0 0 1 3 3v3H9V7a3 3 0 0 1 3-3z",
  play: "M7 4l14 8-14 8z",
  pass: "M4 12h12M12 5l7 7-7 7",
  history: "M12 2a10 10 0 1 0 10 10h-2a8 8 0 1 1-8-8V2zm-1 5v6l5 3 1-1.7-4-2.3V7z",
  download: "M11 3h2v10l3.5-3.5L18 11l-6 6-6-6 1.5-1.5L11 13zM4 19h16v2H4z",
  upload: "M12 3l6 6-1.5 1.5L13 7v10h-2V7l-3.5 3.5L6 9zM4 19h16v2H4z",
  sliders: "M4 6h10v2H4zm12 0h4v2h-4zM4 12h4v2H4zm6 0h10v2H10zM4 18h12v2H4zm14 0h2v2h-2z",
  image: "M3 4h18v16H3zm2 2v10l4-4 3 3 4-5 3 3.5V6zm3 2a1.5 1.5 0 1 1 0 3 1.5 1.5 0 0 1 0-3z",
  swap: "M7 4l4 4H8v6H6V8H3zm10 16l-4-4h3v-6h2v6h3z",
  eye: "M12 5C6 5 2 12 2 12s4 7 10 7 10-7 10-7-4-7-10-7zm0 2c4 0 7.2 4.2 7.8 5-.6.8-3.8 5-7.8 5S4.8 12.8 4.2 12c.6-.8 3.8-5 7.8-5zm0 2a3 3 0 1 0 0 6 3 3 0 0 0 0-6z",
  save: "M4 3h13l4 4v14H4zm2 2v14h12V8l-2.5-3zM8 5h7v4H8zm4 7a3 3 0 1 1 0 6 3 3 0 0 1 0-6z",
  archive: "M3 4h18v4H3zm2 6h14v10H5zm4 2v2h6v-2z",
  tag: "M21.41 11.58l-9-9C12.05 2.22 11.55 2 11 2H4c-1.1 0-2 .9-2 2v7c0 .55.22 1.05.59 1.42l9 9c.36.36.86.58 1.41.58.55 0 1.05-.22 1.41-.59l7-7c.37-.36.59-.86.59-1.41 0-.55-.23-1.06-.59-1.42zM5.5 7C4.67 7 4 6.33 4 5.5S4.67 4 5.5 4 7 4.67 7 5.5 6.33 7 5.5 7z",
  heart: "M12 21.35l-1.45-1.32C5.4 15.36 2 12.28 2 8.5 2 5.42 4.42 3 7.5 3c1.74 0 3.41.81 4.5 2.09C13.09 3.81 14.76 3 16.5 3 19.58 3 22 5.42 22 8.5c0 3.78-3.4 6.86-8.55 11.54L12 21.35z",
  "external-link": "M14 3h7v7h-2V6.4l-9.3 9.3-1.4-1.4L17.6 5H14zM5 5h6v2H7v10h10v-4h2v6H5z",
  workflow: "M4 4h6v6H4zm10 0h6v6h-6zM9 7h5v2H9zm5 7h6v6h-6zm-10 0h6v6H4zm3 0v-3h9v3h-2v-1H9v1z",
  "scan-search": "M4 4h5v2H6v3H4zm11 0h5v5h-2V6h-3zM4 15h2v3h3v2H4zm14 3v-3h2v5h-5v-2zM10 10a4 4 0 1 1 7.1 2.5l3.2 3.2-1.4 1.4-3.2-3.2A4 4 0 0 1 10 10zm2 0a2 2 0 1 0 4 0 2 2 0 0 0-4 0z",
  /* Identify: a barcode says "read this file's hash" and stays clear at 14px. */
  barcode: "M4 3h3v18H4zm5 0h2v18H9zm4 0h3v18h-3zm5 0h2v18h-2z",
  info: "M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20zm0 2a8 8 0 1 1 0 16 8 8 0 0 1 0-16zm-1 3h2v2h-2zm0 4h2v6h-2z",
};

export function icon(name, size = 14) {
  const stroke = ["caret", "pass", "left", "right"].includes(name);
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("width", String(size));
  svg.setAttribute("height", String(size));
  svg.setAttribute("aria-hidden", "true");
  svg.classList.add("apx-icon");
  const p = document.createElementNS("http://www.w3.org/2000/svg", "path");
  p.setAttribute("d", ICON_PATHS[name] || ICON_PATHS.x);
  if (stroke) {
    p.setAttribute("fill", "none");
    p.setAttribute("stroke", "currentColor");
    p.setAttribute("stroke-width", "2");
    p.setAttribute("stroke-linecap", "round");
    p.setAttribute("stroke-linejoin", "round");
  } else {
    p.setAttribute("fill", "currentColor");
  }
  svg.append(p);
  return svg;
}

/* A plate: layered obsidian section with an uppercase gold label. */
export function plate(title, { actions = [], hint = "" } = {}) {
  const head = h("div", { class: "apx-plate-head" },
    h("span", { class: "apx-plate-title" }, title),
    hint ? h("span", { class: "apx-plate-hint" }, hint) : null,
    actions.length ? h("span", { class: "apx-plate-actions" }, actions) : null);
  const body = h("div", { class: "apx-plate-body" });
  const root = h("section", { class: "apx-plate" }, head, body);
  return { root, body, head };
}

/* wide = the control spans both columns of the card grid (prompt boxes, model pickers). */
export function field(label, control, { wide = false, hint = "" } = {}) {
  return h("label", { class: "apx-field" + (wide ? " apx-wide" : "") },
    h("span", { class: "apx-field-label" }, label,
      hint ? h("span", { class: "apx-field-hint", title: hint }, " · " + hint) : null),
    control);
}

export function row(...children) {
  return h("div", { class: "apx-row" }, children);
}

export function button(label, onClick, { kind = "ghost", iconName = null, title = "", disabled = false } = {}) {
  return h("button", {
    class: `apx-btn apx-btn-${kind}`, type: "button", title: title || label,
    disabled, onclick: onClick,
  }, iconName ? icon(iconName) : null, label ? h("span", {}, label) : null);
}

export function iconButton(name, onClick, { title = "", active = false, kind = "", disabled = false } = {}) {
  return h("button", {
    class: `apx-iconbtn${active ? " is-active" : ""}${kind ? " apx-iconbtn-" + kind : ""}`,
    type: "button", title, "aria-label": title, "aria-pressed": active ? "true" : "false",
    disabled, onclick: onClick,
  }, icon(name));
}

export function toggle(checked, onChange, { label = "", title = "" } = {}) {
  const btn = h("button", {
    class: "apx-toggle" + (checked ? " is-on" : ""), type: "button", role: "switch",
    "aria-checked": checked ? "true" : "false", "aria-label": label || title, title: title || label,
  }, h("span", { class: "apx-toggle-knob" }));
  btn.addEventListener("click", () => {
    const next = btn.getAttribute("aria-checked") !== "true";
    setToggle(btn, next);
    onChange(next);
  });
  return btn;
}

export function setToggle(btn, on) {
  btn.classList.toggle("is-on", !!on);
  btn.setAttribute("aria-checked", on ? "true" : "false");
}

export function segmented(options, value, onChange, { title = "" } = {}) {
  const root = h("div", { class: "apx-seg", role: "radiogroup", "aria-label": title });
  const vals = options.map((opt) => (typeof opt === "string" ? opt : opt.value));
  for (const opt of options) {
    const val = typeof opt === "string" ? opt : opt.value;
    const label = typeof opt === "string" ? opt : opt.label;
    const b = h("button", {
      class: "apx-seg-btn", type: "button", role: "radio",
      "aria-checked": val === value ? "true" : "false",
      onclick: () => { setSegmented(root, val); onChange(val); },
    }, label);
    root.append(b);
  }
  /* Radiogroup keyboard pattern: arrows/Home/End move the selection. */
  root.addEventListener("keydown", (e) => {
    const dir = e.key === "ArrowRight" || e.key === "ArrowDown" ? 1
      : e.key === "ArrowLeft" || e.key === "ArrowUp" ? -1 : 0;
    if (!dir && e.key !== "Home" && e.key !== "End") return;
    e.preventDefault();
    const activeBtn = root.querySelector('.apx-seg-btn[aria-checked="true"]');
    const cur = activeBtn ? (activeBtn.dataset.value ?? activeBtn.textContent) : String(value);
    const i = vals.indexOf(cur);
    const next = e.key === "Home" ? 0
      : e.key === "End" ? vals.length - 1
        : (i + dir + vals.length) % vals.length;
    const val = vals[next];
    setSegmented(root, val);
    onChange(val);
    root.querySelector('.apx-seg-btn[aria-checked="true"]')?.focus();
  });
  setSegmented(root, value);
  return root;
}

export function setSegmented(root, value) {
  for (const b of root.querySelectorAll(".apx-seg-btn")) {
    const on = b.textContent === value || b.dataset.value === value;
    b.classList.toggle("is-active", on);
    b.setAttribute("aria-checked", on ? "true" : "false");
    b.setAttribute("tabindex", on ? "0" : "-1");
  }
}

/* Editable numeral: large tabular display, commit on Enter/blur, clamped. The caller sets a fixed width class
   (apx-num-int / apx-num-dec / apx-num-seed), so the same setting is the same size on every card. */
export function numeral(value, onChange, { min = 0, max = Number.MAX_SAFE_INTEGER, step = 1, decimals = 0, hero = false, stepper = false, title = "" } = {}) {
  const input = h("input", {
    class: "apx-num" + (hero ? " apx-num-hero" : ""), type: "text",
    inputmode: decimals ? "decimal" : "numeric", value: fmt(value, decimals),
    "aria-label": title, title,
  });
  const commit = () => {
    let v = parseFloat(String(input.value).replace(/[^\d.\-]/g, ""));
    if (!Number.isFinite(v)) v = value;
    v = Math.min(max, Math.max(min, v));
    const safeStep = Number(step) > 0 ? Number(step) : 1;
    const stepDecimals = (String(safeStep).split(".")[1] || "").length;
    const precision = Math.min(8, Math.max(decimals, stepDecimals));
    v = min + Math.round((v - min) / safeStep) * safeStep;
    v = Math.min(max, Math.max(min, v));   // snapping must never push past the limits
    v = Number(v.toFixed(precision));
    input.value = fmt(v, decimals);
    if (v !== value) { value = v; onChange(v); }
  };
  input.addEventListener("blur", commit);
  input.addEventListener("keydown", (e) => {
    if (e.key === "Enter") { commit(); input.blur(); }
    if (e.key === "Escape") { input.value = fmt(value, decimals); input.blur(); }
    if (e.key === "ArrowUp" || e.key === "ArrowDown") {
      e.preventDefault();
      const d = (e.key === "ArrowUp" ? 1 : -1) * (e.shiftKey ? step * 10 : step);
      input.value = fmt(Math.min(max, Math.max(min, (parseFloat(input.value) || 0) + d)), decimals);
      commit();
    }
  });
  input._apxSet = (v) => { value = v; input.value = fmt(v, decimals); };
  if (!stepper) return input;

  // Compact stepper: up/down arrow buttons flanking the input.
  const bump = (dir, multiplier = 1) => {
    const d = dir * (step || 1) * multiplier;
    input.value = fmt(Math.min(max, Math.max(min, (parseFloat(input.value) || 0) + d)), decimals);
    commit();
  };
  // Handle Shift in the click itself. A pointerdown + click pair used to apply
  // both the ten-step and the normal step, producing an off-by-one increment.
  const up = h("button", { class: "apx-step-btn", type: "button", tabindex: -1, "aria-label": "Increment", title: "Increment (+1, Shift=+10)", onclick: (e) => { e.preventDefault(); bump(1, e.shiftKey ? 10 : 1); } }, "▲");
  const down = h("button", { class: "apx-step-btn", type: "button", tabindex: -1, "aria-label": "Decrement", title: "Decrement (-1, Shift=-10)", onclick: (e) => { e.preventDefault(); bump(-1, e.shiftKey ? 10 : 1); } }, "▼");
  const wrap = h("div", { class: "apx-stepper" }, down, input, up);
  wrap._apxSet = input._apxSet;
  return wrap;
}

function fmt(v, decimals) {
  return decimals ? Number(v).toFixed(decimals) : String(Math.round(Number(v)));
}

/* Commit while typing as well as on blur/Enter. A `change` event only fires on
   blur, so a prompt typed and immediately queued would otherwise never reach
   the serialized widget. The debounce keeps setW churn (and its canvas
   invalidations) off every keystroke. */
function liveCommit(el, onChange, delay = 160) {
  let timer = 0;
  el.addEventListener("input", () => {
    clearTimeout(timer);
    timer = setTimeout(() => onChange(el.value), delay);
  });
  el.addEventListener("change", () => { clearTimeout(timer); onChange(el.value); });
  el._apxFlush = () => { clearTimeout(timer); timer = 0; onChange(el.value); };
  el._apxCancel = () => { clearTimeout(timer); timer = 0; };
}

export function textInput(value, onChange, { placeholder = "", mono = false, title = "" } = {}) {
  const input = h("input", {
    class: "apx-text" + (mono ? " apx-mono" : ""), type: "text", value: value ?? "",
    placeholder, "aria-label": title || placeholder, title,
  });
  liveCommit(input, onChange);
  input.addEventListener("keydown", (e) => { if (e.key === "Enter") { onChange(input.value); input.blur(); } });
  return input;
}

export function textArea(value, onChange, { placeholder = "", rows = 4, title = "" } = {}) {
  const ta = h("textarea", {
    class: "apx-textarea", rows, placeholder, "aria-label": title || placeholder,
    spellcheck: "false", dataset: { captureWheel: "true" },
  });
  ta.value = value ?? "";
  liveCommit(ta, onChange);
  return ta;
}

/* Picker trigger: boxed searchable selector with caret + optional badge.
   `sub` is a second, quieter line (the file name under a real LoRA name). */
export function pickerTrigger(value, onOpen, { placeholder = "Select…", badge = "", missing = false, title = "", sub = "" } = {}) {
  const label = h("span", { class: "apx-picker-value" }, value || placeholder);
  let subEl = sub ? h("span", { class: "apx-picker-sub" }, sub) : null;
  const text = subEl ? h("span", { class: "apx-picker-stack" }, label, subEl) : label;
  const btn = h("button", {
    class: "apx-picker" + (missing ? " is-missing" : "") + (value ? "" : " is-empty"),
    type: "button", title: title || value || placeholder, onclick: onOpen,
  },
    missing ? icon("warn") : null,
    text,
    badge ? h("span", { class: "apx-badge" }, badge) : null,
    icon("caret"));
  btn._apxSet = (v, { badge: b, missing: m, sub: s } = {}) => {
    label.textContent = v || placeholder;
    if (s !== undefined) {
      if (s && !subEl) { subEl = h("span", { class: "apx-picker-sub" }, s); text.append(subEl); }
      else if (s) subEl.textContent = s;
      else subEl?.remove();
    }
    btn.classList.toggle("is-empty", !v);
    btn.classList.toggle("is-missing", !!m);
    btn.title = v || placeholder;
    const badgeEl = btn.querySelector(".apx-badge");
    if (b != null) {
      if (b && badgeEl) badgeEl.textContent = b;
      else if (b) btn.insertBefore(h("span", { class: "apx-badge" }, b), btn.lastElementChild);
      else badgeEl?.remove();
    }
  };
  return btn;
}

export function note(text, kind = "info") {
  return h("div", { class: `apx-note apx-note-${kind}` },
    kind === "warn" ? icon("warn") : null, h("span", {}, text));
}

export function emptyState(text, iconName = "image") {
  return h("div", { class: "apx-empty" }, icon(iconName, 20), h("span", {}, text));
}

export function imageUrl(img) {
  if (!img || !img.filename) return "";
  const p = new URLSearchParams({ filename: img.filename, subfolder: img.subfolder || "", type: img.type || "output" });
  return "/view?" + p.toString();
}

/* Scale-aware pointer position: converts client px to surface-local layout px. */
export function localPoint(el, e) {
  const rect = el.getBoundingClientRect();
  const scale = rect.width / (el.offsetWidth || rect.width || 1);
  return { x: (e.clientX - rect.left) / (scale || 1), y: (e.clientY - rect.top) / (scale || 1), scale: scale || 1 };
}