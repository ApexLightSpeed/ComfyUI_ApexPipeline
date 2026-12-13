/* Shared card controls: widgets, seeds, queue calls, checkpoints, sections and the last-image memory. */
import { h, plate, field, textArea, textInput, numeral, toggle, setToggle, note, icon, iconButton, imageUrl, pickerTrigger } from "../core/dom.js";
import { getW, setW, comboOptions, comboItems, comboBuiltins, splitModelOptions, normalizeModelPath } from "../core/binding.js";
import { openPicker } from "../core/picker.js";
import { toast } from "../library.js";
import { app } from "../../../scripts/app.js";
import { api } from "../../../scripts/api.js";

/* ------------------------------------------------------------------ generic controls */
const widget = (node, name) => (node.widgets || []).find((w) => w.name === name);
const PICKER_NAMES = new Set(["model_file", "text_encoder", "vae", "sam3_model", "lora", "edit_lora", "model_name", "upscale_model"]);

export function control(ctrl, name, refreshers, label) {
  const node = ctrl.node;
  const w = widget(node, name);
  if (!w) return null;
  const value = w.value;
  const opts = comboOptions(node, name);
  if (Array.isArray(opts) && opts.length) {
    const display = (v) => String(v ?? "").replace(/^⬇ Download: /, "Download · ").replace(/\\/g, "/");
    // A list is a model-file list only when a real file (or a download) is in it. A short list that holds
    // "None" is still just a choice: it must not become a file picker.
    const fileish = opts.some((item) => /^⬇ Download:/.test(String(item)) || /\.(safetensors|sft|ckpt|pt|pth|bin|gguf)(?![a-z0-9])/i.test(String(item)));
    const isFileCombo = fileish && !!splitModelOptions(opts);
    const longest = opts.reduce((n, item) => Math.max(n, display(item).length), display(value).length);
    // A short list fits a plain dropdown (sampler and scheduler excepted: they are long lists you search).
    const many = opts.length > 24;
    if (isFileCombo || many || PICKER_NAMES.has(name) || longest > 24) {
      const trigger = pickerTrigger(display(value), () => {
        // Model-file lists show only what is on disk, browsable by folder. The loader's own suggestions
        // (recommended / from checkpoint / none) stay behind a small toggle; download entries are not shown.
        openPicker({ anchor: trigger, title: label, items: comboItems(node, name), extras: isFileCombo ? comboBuiltins(node, name) : [],
          current: normalizeModelPath(getW(node, name) ?? ""), signal: ctrl.signal,
          emptyText: isFileCombo ? "No model files found in your ComfyUI model folders." : "No matches",
          onPick: (raw) => { setW(node, name, raw); trigger._apxSet(display(raw)); ctrl.contentChanged(); } });   // raw = exact option string
      }, { placeholder: "Select…", title: w.options?.tooltip || label });
      refreshers.push(() => trigger._apxSet(display(w.value)));
      // A model file or model family needs the whole line; a short list of names fills one grid cell.
      trigger._apxCompact = !isFileCombo;
      return trigger;
    }
    const select = h("select", { class: "apx-text apx-select", "aria-label": label, title: w.options?.tooltip || label });
    const values = [...opts];
    if (value != null && !values.some((item) => String(item) === String(value))) values.unshift(value);
    select._apxCompact = true;   // full width of its grid cell, like every other short control
    for (const option of values) select.append(h("option", { value: String(option) }, display(option)));
    select.value = String(value ?? "");
    select.addEventListener("change", () => setW(node, name, select.value));
    select._apxSet = (v) => { if (![...select.options].some((item) => item.value === String(v))) select.add(h("option", { value: String(v) }, String(v))); select.value = String(v ?? ""); };
    refreshers.push(() => select._apxSet(w.value));
    return select;
  }
  if (typeof value === "boolean") {
    const btn = toggle(value, (on) => setW(node, name, on), { label, title: w.options?.tooltip || label });
    btn._apxCompact = true;
    refreshers.push(() => setToggle(btn, !!w.value));
    return btn;
  }
  if (typeof value === "number") {
    const int = Number.isInteger(value) && !(w.options?.step && w.options.step < 1);
    // options.step can be the legacy "x10" UI step (INT step 1 -> 10), which snapped 100 to 101 on Quality. Prefer step2, ints use 1.
    const realStep = w.options?.step2 ?? (int ? 1 : (w.options?.step ?? 0.01));
    const minV = w.options?.min ?? 0, maxV = w.options?.max ?? (int ? 2147483647 : 100);
    // Show every decimal the step can set: 0.001 steps used to display as 0.00.
    const stepDigits = (String(realStep).split(".")[1] || "").length;
    const decimals = int ? 0 : Math.min(3, Math.max(1, stepDigits));
    // Fixed widths: a seed holds ten digits, a decimal setting shows its decimals, a count is a count.
    const stepper = name !== "seed" && Math.abs(maxV - minV) <= 100000;
    const num = numeral(value, (v) => setW(node, name, v), {
      min: minV, max: maxV, step: realStep, decimals, stepper, title: w.options?.tooltip || label });
    num.classList.add(name === "seed" ? "apx-num-seed" : decimals ? "apx-num-dec" : "apx-num-int");
    num._apxCompact = true;
    refreshers.push(() => num._apxSet(w.value));
    return num;
  }
  const multiline = !!w.options?.multiline || /prompt|instruction|description/i.test(name);
  // "What to find" holds a few words, not a paragraph: it shares a row. Prompts and file names keep the full width.
  const shortText = !multiline && /^(target|folder)$/.test(name);
  const text = multiline
    ? textArea(value, (v) => setW(node, name, v), { rows: name.includes("negative") || name === "area_prompt" ? 2 : (name === "prompt" || name === "prompt_text" ? 5 : 4), placeholder: "Enter text…", title: label })
    : textInput(value, (v) => setW(node, name, v), { placeholder: "Enter value…", title: label });
  if (shortText) text._apxCompact = true;
  refreshers.push(() => { if (document.activeElement !== text) text.value = w.value ?? ""; });
  return text;
}

function companionOf(node, name) {
  const list = node.widgets || [];
  const i = list.findIndex((w) => w.name === name);
  const next = list[i + 1];
  return next && /control/i.test(next.name) ? next : null;
}

/* split = { num, tools }: the number stays in the card grid, while the dice and lock travel to a
   separate faint group (the Canvas ratio row). Without split both come back as one row. */
export function seedControl(ctrl, name, refreshers, { split = false } = {}) {
  const node = ctrl.node;
  const num = control(ctrl, name, refreshers, "Seed");
  const comp = companionOf(node, name);
  const dice = iconButton("dice", () => { setW(node, name, Math.floor(Math.random() * 4294967295)); num._apxSet?.(getW(node, name)); }, { title: "New random seed" });
  // If the host gives the seed no "control after generate" widget (the Nodes 2.0 renderer may not), the lock is kept by APEX
  // itself (ctrl.props.seedLocked) and apex.js re-rolls the seed after queueing when it is unlocked.
  const locked = () => (comp ? comp.value === "fixed" : ctrl.props.seedLocked !== false);
  const lock = iconButton("lock", () => {
    if (comp) comp.value = comp.value === "fixed" ? "randomize" : "fixed";
    else ctrl.props.seedLocked = !locked();
    paint();
  }, { title: "Lock seed (fixed) / unlock (randomize after each run)" });
  const paint = () => { const on = locked(); lock.classList.toggle("is-active", on); lock.setAttribute("aria-pressed", String(on)); lock.title = on ? "Seed is LOCKED: same seed every run (cached stages stay cached). Click to randomize after each run." : "Seed RANDOMIZES after each run. Click to lock."; };
  refreshers.push(paint); paint();
  if (split) return { num, tools: h("div", { class: "apx-seedtools" }, dice, lock) };
  return h("div", { class: "apx-seedrow" }, num, dice, lock);
}

export const queueRaw = (ctrl) => { ctrl.flushInputs(); app.queuePrompt?.(0, 1); };
/* Run only up to this card (ComfyUI partial execution). Older front-ends ignore the node list and run everything. */
export const queueTo = (ctrl) => {
  ctrl.flushInputs();
  try { app.queuePrompt?.(0, 1, [String(ctrl.node.id)]); } catch { app.queuePrompt?.(0, 1); }
};

/* Stage buttons must never regenerate the picture: ask core/continuity.js to send each Canvas the seed its last run
   really used, so the Canvas stays cached and only the stage you touched (and what follows it) runs. */
export function freezeCanvas() { app.__apexFreeze = true; }
export const queue = (ctrl) => { freezeCanvas(); queueRaw(ctrl); };

/* "Pause after this step": flips the Checkpoint wired to this node's pipe output. Flipping a checkpoint never re-runs
   anything before it, so you can inspect, re-roll, and then continue. */
function nextCheckpoint(node) {
  const links = app.graph?.links;
  for (const id of node.outputs?.[0]?.links || []) {
    const link = links instanceof Map ? links.get(id) : links?.[id];
    const target = link ? app.graph.getNodeById?.(link.target_id) : null;
    if (target && (target.comfyClass || target.type) === "ApexReview") return target;
  }
  return null;
}
/* true = the checkpoint after this node holds, false = it lets the run continue, null = no checkpoint wired. */
export function canvasHolding(node) {
  const cp = nextCheckpoint(node);
  return cp ? !getW(cp, "approved", false) : null;
}
/* true when any switched-on APEX Checkpoint in the graph is holding (anywhere in the pipeline). */
export function anyHolding() {
  return (app.graph?._nodes || []).some((n) => (n.comfyClass || n.type) === "ApexReview" && n.mode !== 4 && n.mode !== 2 && !getW(n, "approved", false));
}
export function pauseToggle(ctrl, refreshers) {
  const btn = toggle(false, (on) => {
    const cp = nextCheckpoint(ctrl.node);
    if (!cp) { toast("Add an APEX Checkpoint after this step to use Pause"); paint(); return; }
    setW(cp, "approved", !on); cp._apxCtrl?.refresh(); ctrl.refresh?.();
  }, { label: "Pause after this step", title: "Stop the run right after this step so you can inspect it" });
  const hint = h("span", { class: "apx-modehint" });
  const paint = () => {
    const cp = nextCheckpoint(ctrl.node);
    setToggle(btn, cp ? !getW(cp, "approved", false) : false);
    hint.textContent = cp ? (getW(cp, "approved", false) ? "Run goes on to the next step" : "Run stops after this step") : "No Checkpoint wired after this step";
  };
  refreshers.push(paint); paint();
  return h("div", { class: "apx-seedrow" }, h("span", { class: "apx-field-label", style: { flex: "none" } }, "Pause after this step"), btn, hint);
}

/* Every section can be folded by its title, sampling included. Open/closed is remembered per card inside the workflow
   (apex_ui.fold), so a reload keeps the layout you chose. collapsed = closed the first time only. */
export function appendSection(ctrl, section, collapsed = false, key = "") {
  const details = h("details", { class: "apx-plate apx-disclosure" });
  const summary = h("summary", { class: "apx-plate-head apx-disclosure-summary" });
  // One SVG chevron, pinned to the right edge of every section head; the title keeps the left.
  summary.append(...section.head.childNodes, h("span", { class: "apx-disclosure-chevron", "aria-hidden": "true" }, icon("caret", 15)));
  // A button in the head (Add LoRA, Identify) must act, not fold the section.
  summary.addEventListener("click", (e) => { if (e.target.closest?.("button, a, input, select")) e.preventDefault(); }, { signal: ctrl.signal });
  details.append(summary, section.body);
  const fold = ctrl.props.fold || (ctrl.props.fold = {});
  const id = key || String(section.head.querySelector(".apx-plate-title")?.textContent || "").trim();
  details.open = typeof fold[id] === "boolean" ? fold[id] : !collapsed;
  details.addEventListener("toggle", () => { fold[id] = details.open; ctrl.contentChanged(); }, { signal: ctrl.signal });
  ctrl.body.append(details);
}

/* One grid for every card: the label above its control. `columns` sets the count (2 by default),
   `span` lists the field names that take a whole row. `compact` packs short controls side by side,
   each field only as wide as its own box (used by the Canvas sampling wall). */
export function fillFields(body, entries, { columns = 2, span = [], compact = false } = {}) {
  const grid = h("div", { class: compact ? "apx-fields-compact" : columns === 3 ? "apx-grid3" : "apx-grid2" });
  body.append(grid);
  for (const { label, name, control: c, note } of entries) {
    if (!c) continue;
    const cell = field(label, c, { wide: span.includes(name) });
    if (note) cell.append(note);
    grid.append(cell);
  }
}

/* A section's 4th slot is either the old collapsed flag or an options object
   { collapsed, columns, span }. */
/* A small link under a field. It computes its address on click, so a value picked a second ago is always the one
   that is searched. Nothing is fetched here: the browser opens the page. */
function hintLink(urlFor) {
  const a = h("a", { class: "apx-hintlink", href: "#", target: "_blank", rel: "noopener noreferrer",
    title: "Opens civitai.com in a new tab, filtered to upscale models. APEX sends nothing and downloads nothing." },
  "Find it on Civitai");
  a.addEventListener("click", (e) => {
    e.preventDefault();
    const url = urlFor();
    if (url) window.open(url, "_blank", "noopener,noreferrer");
  });
  return a;
}

export function addSections(ctrl, spec, refreshers) {
  for (const [title, hint, fields, opts = false] of spec.sections || []) {
    const o = typeof opts === "object" && opts ? opts : { collapsed: !!opts };
    const section = plate(title, { hint });
    const entries = [];
    for (const name of fields) {
      const label = spec.labels?.[name] || name.replaceAll("_", " ");
      const c = control(ctrl, name, refreshers, label);
      if (!c) continue;
      const entry = { label, name, control: c };
      const urlFor = (spec.links || {})[name];
      if (urlFor) entry.note = hintLink(typeof urlFor === "function" ? () => urlFor(getW(ctrl.node, name)) : () => urlFor);
      entries.push(entry);
    }
    fillFields(section.body, entries, { columns: o.columns || 2, span: o.span || [] });
    appendSection(ctrl, section, !!o.collapsed);
  }
  if (spec.message) ctrl.body.append(note(spec.message, "muted"));
}

/* remember the last images a node showed, so a reloaded workflow still has its slider */
const rememberKey = "last";
export const remembered = (ctrl) => ctrl.props[rememberKey] || {};
export const remember = (ctrl, patch) => { ctrl.props[rememberKey] = { ...remembered(ctrl), ...patch }; };
/* Image lists reach the card as apex_<key> (the server renames them so ComfyUI draws no thumbnail of its own under
   the card, see previews.py); read the renamed key first and the plain one as a fallback. */
export const firstImage = (msg, key) => {
  for (const k of ["apex_" + key, key]) {
    const v = msg?.[k] || msg?.ui?.[k] || msg?.output?.[k];
    if (Array.isArray(v) && v[0]?.filename) return v[0];
  }
  return null;
};
export const abs = (descriptor) => (descriptor ? new URL(imageUrl(descriptor), window.location.href).href : "");

/* Liking a Canvas draft. Canvas saves each picture to output/APEX/drafts and the save reports the file against the card, so the
   heart knows which file it is liking. A liked draft is kept for good and listed under "Liked" in the library. */
export async function libCall(path, body) {
  const response = await api.fetchApi("/apex/library" + path, body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : undefined);
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data?.error || `Library request failed (${response.status})`);
  return data;
}
export const draftPath = (d) => (d && d.type === "output" && /^APEX\/drafts$/i.test(String(d.subfolder || "").replace(/\\/g, "/")) ? `APEX/drafts/${d.filename}` : "");


/* ------------------------------------------------------------------ helpers shared with apex.js */
export function findCanvas() {
  const nodes = (app.graph?._nodes || []).filter((n) => (n.comfyClass || n.type) === "ApexCanvas");
  const selected = nodes.find((n) => n.is_selected || n.selected);
  return selected || nodes[0] || null;
}
export function applyPrompt(node, p) {
  setW(node, "prompt", p.text || "");
  if (p.negative) setW(node, "negative_prompt", p.negative);
  node._apxCtrl?.refresh();
}
