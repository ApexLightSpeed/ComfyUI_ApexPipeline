/* LoRA stack: rows, pickers, strengths, trigger words and the Identify job. */
import { h, plate, note, button, iconButton, toggle, numeral, textInput, pickerTrigger, icon } from "../core/dom.js";
import { api } from "../../../scripts/api.js";
import { getW, setW } from "../core/binding.js";
import { openPicker } from "../core/picker.js";
import { loraState, loraItem, loraJob, realName, triggerWords, identifyLoras, stopIdentify, forgetLoras, saveWords, subscribeLoraInfo, ensureLoraInfo } from "../lorainfo.js";
import { toast } from "../library.js";
import { appendSection } from "./controls.js";

export function addLoraStack(ctrl) {
  const { node, body } = ctrl;
  const section = plate("LoRA stack");
  const rowsRoot = h("div", { class: "apx-lora-list" });
  const status = note("Looking for LoRA names…", "muted");
  let loras = [], rows = [];
  const openWords = new Set();                 // rows whose trigger-word panel is open, by file name
  const openRows = new WeakSet();              // rows showing their extra controls (order, file name, fine strength)
  try { rows = JSON.parse(getW(node, "lora_rows", "[]") || "[]"); if (!Array.isArray(rows)) rows = []; } catch { rows = []; }
  const tally = h("span", { class: "apx-stage-meta", title: "LoRAs that will be applied: switched on, with a file chosen and a strength other than 0" });
  const paintTally = () => {
    const live = rows.filter((r) => r && r.on !== false && r.lora && Number(r.strength) !== 0).length;
    tally.textContent = rows.length ? `${live} of ${rows.length} on` : "";
  };
  const write = () => { setW(node, "lora_rows", JSON.stringify(rows)); paintTally(); ctrl.contentChanged(); };
  const short = (v) => String(v || "").split(/[\\/]/).pop().replace(/\.(safetensors|ckpt|pt|pth|bin)$/i, "");
  const catalog = (entry) => {
    // A real Civitai name on the first line, the file name under it, and every trigger word in the search text.
    const list = loras.map((v) => {
      const real = realName(v);
      const words = triggerWords(v).map((w) => w.word);
      // The row shows the file name, then the first trigger words, so you can pick by what a LoRA does.
      return { value: v, label: real || short(v), sub: [real ? short(v) : "", words.slice(0, 2).join(", ")].filter(Boolean).join(" · "),
        search: words.join(" "),
        folder: /[\\/]/.test(v) ? v.replace(/[\\/][^\\/]*$/, "") : "" };
    });
    if (entry.lora && !loras.includes(entry.lora)) {
      const real = realName(entry.lora);
      list.unshift({ value: entry.lora, label: real || short(entry.lora), sub: real ? short(entry.lora) : "", search: "", missing: true });
    }
    return list;
  };

  // ---- trigger words and the prompt of this Canvas card
  const promptList = () => String(getW(node, "prompt", "") || "").split(/,\s*/).map((s) => s.trim()).filter(Boolean);
  const inPrompt = (word) => promptList().some((p) => p.toLowerCase() === String(word).trim().toLowerCase());
  const setPrompt = (list) => { setW(node, "prompt", list.join(", ")); ctrl.contentChanged(); ctrl.refresh(); };
  const toggleWord = (word) => {
    const list = promptList();
    const at = list.findIndex((p) => p.toLowerCase() === String(word).trim().toLowerCase());
    if (at >= 0) list.splice(at, 1); else list.push(String(word).trim());
    setPrompt(list);
  };
  const addAll = (words) => {
    const list = promptList();
    for (const word of words) if (!list.some((p) => p.toLowerCase() === word.toLowerCase())) list.push(word);
    setPrompt(list);
  };

  const wordPanel = (entry) => {
    const file = entry.lora || "";
    const item = loraItem(file);
    const wrap = h("div", { class: "apx-lora-words" });
    if (!file) { wrap.append(h("div", { class: "apx-lora-wordsrc" }, "Choose a LoRA file first.")); return wrap; }
    const source = item?.on_civitai
      ? h("div", { class: "apx-lora-wordsrc" }, "Civitai: ",
          item.url ? h("a", { href: item.url, target: "_blank", rel: "noreferrer noopener", title: "Open this LoRA on Civitai" }, item.label) : item.label,
          item.base ? ` · ${item.base}` : "")
      : h("div", { class: "apx-lora-wordsrc" }, item?.error ? item.error
          : (item?.guessed || []).length ? "Words guessed from the file. Civitai did not list this one: add your own below."
          : "No trigger words known yet. Press Identify, or type your own below.");
    const chips = h("div", { class: "apx-wordchips" });
    const paintChips = () => {
      chips.replaceChildren();
      const words = triggerWords(file);
      if (!words.length) chips.append(h("span", { class: "apx-lora-wordsrc" }, "—"));
      for (const { word, kind } of words) {
        chips.append(h("button", {
          class: "apx-chip apx-wordchip" + (inPrompt(word) ? " is-active" : "") + (kind === "guessed" ? " is-guess" : ""),
          type: "button", title: kind === "mine" ? "Your own word" : kind === "guessed" ? "Guessed from the file: check it before you rely on it" : "Trigger word from Civitai",
          onclick: () => { toggleWord(word); paintChips(); },
        }, word));
      }
    };
    paintChips();
    const all = triggerWords(file).map((w) => w.word);
    const bar = h("div", { class: "apx-lora-wordbar" },
      all.length ? button("Add all", () => { addAll(all); paintChips(); }, { title: "Add every known word to the prompt once" }) : null,
      h("span", { class: "apx-lora-wordsrc" }, all.length ? "Click a word to add it to the prompt or take it out." : ""));
    const input = textInput("", () => {}, { placeholder: "your own words, comma separated", title: "Saved with this LoRA, so they are here next time" });
    const save = button("Save words", () => {
      const words = input.value.split(",").map((s) => s.trim()).filter(Boolean);
      saveWords(file, words).then(() => { input.value = ""; render(); })
        .catch((error) => toast(`Could not save the words: ${error?.message || error}`));
    }, { kind: "primary", title: "Keep these words with this LoRA" });
    if (!triggerWords(file).length) {
      wrap.append(source, chips, h("div", { class: "apx-lora-wordsrc" }, "No trigger words listed. Add your own below: they are saved with this LoRA."),
        h("div", { class: "apx-lora-wordedit" }, input, save));
    } else {
      wrap.append(source, chips, bar, h("div", { class: "apx-lora-wordedit" }, input, save));
    }
    return wrap;
  };

  // ---- rows
  /* One strength control: a slider and an editable number. The slider covers the usual -2..2; the
     number takes any value between -100 and 100, because some LoRAs are used far outside the range.
     When the number is outside the slider's range the slider pins at its end and shows as pinned. */
  const strengthControl = (entry, index) => {
    const start = Number(entry.strength ?? 1);
    const range = h("input", { class: "apx-range apx-lora-range", type: "range", min: -2, max: 2, step: 0.05, value: start,
      "aria-label": "Strength for this LoRA", title: "Drag to change the strength" });
    const syncSlider = () => {
      const v = Number(rows[index].strength);
      range.value = String(Math.max(-2, Math.min(2, Number.isFinite(v) ? v : 0)));
      range.style.setProperty("--apx-fill", ((range.valueAsNumber + 2) / 4) * 100 + "%");
      range.classList.toggle("is-pinned", Math.abs(v) > 2);
    };
    const num = numeral(start, (v) => {
      rows[index].strength = Math.round(v * 100) / 100;
      syncSlider(); write();
    }, { min: -100, max: 100, step: 0.01, decimals: 2, title: "Strength for this LoRA. Any value from -100 to 100; the slider covers -2 to 2." });
    num.classList.add("apx-lora-str");
    range.addEventListener("input", () => {
      rows[index].strength = Math.round(range.valueAsNumber * 100) / 100;
      num._apxSet?.(rows[index].strength);
      syncSlider(); write();
    });
    syncSlider();
    return h("div", { class: "apx-lora-strength" }, range, num);
  };
  let dragFrom = -1;
  const move = (index, delta) => {
    const to = index + delta;
    if (to < 0 || to >= rows.length) return;
    const [moved] = rows.splice(index, 1);
    rows.splice(to, 0, moved);
    write();
    render();
    rowsRoot.querySelectorAll(".apx-lora-row")[to]?.querySelector(`[data-move="${delta < 0 ? "up" : "down"}"]`)?.focus();
  };
  const render = () => {
    rowsRoot.replaceChildren();
    if (!rows.length) rowsRoot.append(note("No LoRAs added.", "muted"));
    rows.forEach((entry, index) => {
      const file = entry.lora || "";
      const item = loraItem(file);
      const missing = !!file && loras.length > 0 && !loras.includes(file);
      const open = openRows.has(entry);
      const rowEl = h("div", { class: "apx-lora-row" + (entry.on === false ? " is-off" : "") + (missing ? " is-missing" : "")
        + (open ? " is-open" : "") + (item?.label ? " has-real" : "") });
      const grip = h("span", { class: "apx-lora-grip", title: "Drag to reorder", draggable: "true" }, icon("grip"));
      grip.addEventListener("dragstart", (e) => { dragFrom = index; rowEl.classList.add("is-dragging"); try { e.dataTransfer.setData("text/plain", String(index)); e.dataTransfer.effectAllowed = "move"; } catch {} });
      grip.addEventListener("dragend", () => { dragFrom = -1; rowEl.classList.remove("is-dragging"); });
      rowEl.addEventListener("dragover", (e) => { if (dragFrom >= 0) e.preventDefault(); });
      rowEl.addEventListener("drop", (e) => {
        e.preventDefault();
        if (dragFrom < 0 || dragFrom === index) return;
        const [moved] = rows.splice(dragFrom, 1); rows.splice(index, 0, moved); dragFrom = -1; write(); render();
      });
      const on = toggle(entry.on !== false, (v) => { rows[index].on = v; rowEl.classList.toggle("is-off", !v); write(); }, { label: "Enable LoRA", title: "Switch this LoRA on or off" });
      // NOTE: openPicker calls onPick(value, item). The value is a string; do not read .value from it.
      const trigger = pickerTrigger(item?.label || short(file), () => openPicker({
        anchor: trigger, title: "LoRA", items: catalog(entry), current: file, signal: ctrl.signal,
        onPick: (value, picked) => { rows[index].lora = String(picked?.value ?? value ?? ""); write(); render(); },
      }), { placeholder: "Choose LoRA…", title: [item?.label, file].filter(Boolean).join("\n") || "Choose LoRA", missing,
        sub: item?.label && file ? short(file) : "" });
      const name = h("div", { class: "apx-lora-name" }, trigger);
      // Strength is always visible: drag the slider, or type the number. No hover, no extra click, works on touch.
      const strength = strengthControl(entry, index);
      const words = iconButton("tag", () => {
        if (openWords.has(file)) openWords.delete(file); else openWords.add(file);
        render();
      }, { title: "Trigger words for this LoRA", active: openWords.has(file) });
      words.setAttribute("aria-expanded", openWords.has(file) ? "true" : "false");
      const more = iconButton("caret", () => {
        if (open) openRows.delete(entry); else openRows.add(entry);
        render();
      }, { title: "More for this LoRA: order, file name and the fine strength slider", active: open });
      more.classList.add("apx-lora-more");
      more.setAttribute("aria-expanded", open ? "true" : "false");
      const remove = iconButton("x", () => { rows.splice(index, 1); openWords.delete(file); write(); render(); }, { title: "Remove this LoRA" });
      rowEl.append(h("div", { class: "apx-lora-top" }, grip, on, name, strength, more, remove));
      if (open) {
        const up = iconButton("up", () => move(index, -1), { title: "Move this LoRA up", disabled: index === 0 });
        up.dataset.move = "up";
        const down = iconButton("down", () => move(index, 1), { title: "Move this LoRA down", disabled: index === rows.length - 1 });
        down.dataset.move = "down";
        rowEl.append(h("div", { class: "apx-lora-detail" },
          h("div", { class: "apx-lora-tools" }, up, down, words,
            h("span", { class: "apx-lora-file" + (file ? "" : " is-empty"), title: file || "No file chosen" }, file || "No file chosen"),
            item?.base ? h("span", { class: "apx-lora-base", title: "Base model" }, item.base) : null)));
      }
      if (openWords.has(file)) rowEl.append(wordPanel(entry));
      rowsRoot.append(rowEl);
    });
    ctrl.contentChanged();
  };

  // ---- head: a magnifier to Identify, an undo to revert it, then Add LoRA
  const IDENTIFY_TITLE = "Identify: ask Civitai for the real name and trigger words of every LoRA. APEX reads each file to make a SHA-256 hash and sends that hash to civitai.com. No file is uploaded, renamed or moved.";
  const identified = () => Object.values(loraState().items || {}).some((item) => item?.checked);
  const paintJob = () => {
    const job = loraJob() || {};
    const box = status.lastElementChild;
    identify.classList.toggle("is-active", !!job.running);
    identify.title = job.running ? "Stop Identify" : IDENTIFY_TITLE;
    identify.setAttribute("aria-label", identify.title);
    revert.hidden = !!job.running || !identified();
    if (job.running) {
      status.hidden = false;
      box.textContent = `Identifying ${job.done || 0} of ${job.total || 0}…${job.current ? " " + short(job.current) : ""}`;
      return;
    }
    if (job.message) { status.hidden = false; box.textContent = job.message; return; }
    const problem = loraState().error;
    if (problem) { status.hidden = false; box.textContent = `LoRA names unavailable: ${problem}`; return; }
    status.hidden = true;
  };
  const identify = iconButton("search", () => {
    if (loraJob()?.running) stopIdentify(); else identifyLoras(null);
    paintJob();
  }, { title: IDENTIFY_TITLE });
  // Revert Identify: the real names and trigger words go back to the file names. Your own words stay.
  const revert = iconButton("undo", async () => {
    if (!window.confirm("Revert Identify? APEX forgets the Civitai names and trigger words for every LoRA. Your own words stay. You can Identify again at any time.")) return;
    try { await forgetLoras(null); toast("Identify reverted: LoRAs show their file names again."); }
    catch (error) { toast(`Could not revert: ${error?.message || error}`); }
    paintJob();
  }, { title: "Revert Identify: forget the Civitai names and trigger words" });
  const add = button("Add LoRA", () => { rows.push({ on: true, lora: "", strength: 1.0 }); write(); render(); }, { kind: "primary", iconName: "plus" });
  // The stack never grows the card past this point: about eight compact rows, then it scrolls on its own.
  const scroll = h("div", { class: "apx-lora-scroll" }, rowsRoot);
  scroll.addEventListener("wheel", (e) => {
    if (e.ctrlKey) return;                                  // pinch-zoom stays with the graph
    const canScroll = scroll.scrollHeight > scroll.clientHeight + 1;
    if (!canScroll) return;
    const atTop = scroll.scrollTop <= 0;
    const atBottom = scroll.scrollTop + scroll.clientHeight >= scroll.scrollHeight - 1;
    if ((e.deltaY < 0 && !atTop) || (e.deltaY > 0 && !atBottom)) e.stopPropagation();   // scroll the list, not the graph
  }, { passive: true, signal: ctrl.signal });
  section.head.append(tally, identify, revert, add);
  // The hash/Civitai disclosure lives in the Identify button's tooltip, not on the card.
  section.body.append(status, scroll);
  appendSection(ctrl, section, false, "lora");

  // ---- paint, then listen: a running job must not rebuild the rows while you type in them
  let seen = "";
  const signature = () => JSON.stringify(rows.map((r) => {
    const item = loraItem(r.lora);
    return [r.lora || "", item?.label || "", !!item?.on_civitai, (item?.confirmed || []).length,
      (item?.mine || []).length, (item?.guessed || []).length, !!item?.error];
  }));
  let pending = false;
  const off = subscribeLoraInfo(() => {
    paintJob();
    const next = signature();
    if (next === seen) return;
    seen = next;
    const typing = document.activeElement instanceof Element && rowsRoot.contains(document.activeElement)
      && (document.activeElement.tagName === "INPUT" || document.activeElement.tagName === "TEXTAREA");
    if (typing) {
      pending = true;                      // a text box has the caret: paint later, keep what was typed
      return;
    }
    pending = false;
    render();
  });
  rowsRoot.addEventListener("focusout", () => setTimeout(() => {
    if (!pending || rowsRoot.contains(document.activeElement)) return;
    pending = false; render();
  }, 0));

  paintTally();
  render();
  paintJob();
  ensureLoraInfo();
  api.fetchApi("/models/loras").then((r) => r.json()).then((list) => { loras = Array.isArray(list) ? list.map(String) : []; paintJob(); render(); })
    .catch((error) => { section.body.insertBefore(note(`LoRA list unavailable: ${error?.message || error}`, "warn"), rowsRoot); render(); });
  ctrl.onRefresh(() => {   // workflow loaded / widget changed elsewhere: re-read the rows
    try {
      const next = JSON.parse(getW(node, "lora_rows", "[]") || "[]");
      if (Array.isArray(next) && JSON.stringify(next) !== JSON.stringify(rows)) { rows = next; paintTally(); render(); }
    } catch {}
  });
  ctrl.signal.addEventListener("abort", () => { off(); rowsRoot.replaceChildren(); }, { once: true });
}
