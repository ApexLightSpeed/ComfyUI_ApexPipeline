/* LoRA info client: real names, trigger words and the Identify job.

   One shared store serves every Canvas card and picker, so the server is asked once and every open card updates.
   Everything here is display only: a LoRA is still stored and sent by its exact file name. */

import { api } from "../../scripts/api.js";

const state = {
  items: {},            // "folder/file.safetensors" -> { label, confirmed, guessed, mine, on_civitai, ... }
  installed: [],
  job: { running: false },
  ready: false,
  error: "",
};
const listeners = new Set();
let loading = null;
let timer = 0;

function emit() {
  for (const fn of [...listeners]) {
    try { fn(state); } catch (error) { console.error("[APEX] a LoRA info listener failed", error); }
  }
}

export const normLora = (file) => String(file || "").replace(/\\/g, "/").replace(/^\/+/, "");

export function subscribeLoraInfo(fn) {
  listeners.add(fn);
  return () => listeners.delete(fn);
}

export function loraState() { return state; }
export function loraJob() { return state.job; }
export function loraItem(file) { return state.items[normLora(file)] || null; }

/** The real name for a file, or "" when nothing better than the file name is known. */
export function realName(file) {
  const item = loraItem(file);
  return item?.label ? item.label : "";
}

/** Every trigger word known for a file, most trusted first. */
export function triggerWords(file) {
  const item = loraItem(file);
  if (!item) return [];
  const out = [], seen = new Set();
  for (const [kind, list] of [["mine", item.mine], ["confirmed", item.confirmed], ["guessed", item.guessed]]) {
    for (const word of list || []) {
      const key = String(word).trim().toLowerCase();
      if (key && !seen.has(key)) { seen.add(key); out.push({ word: String(word).trim(), kind }); }
    }
  }
  return out;
}

function schedulePoll() {
  if (timer) { clearTimeout(timer); timer = 0; }
  if (!state.job?.running) return;
  timer = setTimeout(() => { timer = 0; loadLoraInfo({ force: true }); }, 700);
}

/** Read the stored info once (and again whenever the page needs a fresh copy). */
export async function loadLoraInfo({ force = false } = {}) {
  if (loading && !force) return loading;
  loading = (async () => {
    try {
      const response = await api.fetchApi("/apex/loras/info", { cache: "no-store" });
      if (!response.ok) throw new Error(`the server said HTTP ${response.status}`);
      const data = await response.json();
      state.items = data.items && typeof data.items === "object" ? data.items : {};
      state.installed = Array.isArray(data.installed) ? data.installed.map(String) : [];
      state.job = data.job || { running: false };
      state.ready = true;
      state.error = "";
    } catch (error) {
      state.error = String(error?.message || error);
    } finally {
      loading = null;
      emit();
    }
    schedulePoll();
    return state;
  })();
  return loading;
}

/** Load only when there is nothing yet, and try again after an earlier failure. */
export function ensureLoraInfo() {
  if (!state.ready || state.error) return loadLoraInfo();
  return Promise.resolve(state);
}

export async function identifyLoras(files = null, { force = false } = {}) {
  try {
    const response = await api.fetchApi("/apex/loras/identify", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ files: Array.isArray(files) ? files : null, force: !!force }),
    });
    const data = await response.json();
    if (data?.items) state.items = data.items;
    if (data?.job) state.job = data.job;
    state.error = "";
  } catch (error) {
    state.error = String(error?.message || error);
  }
  emit();
  schedulePoll();
  return state.job;
}

export async function stopIdentify() {
  try {
    await api.fetchApi("/apex/loras/identify/cancel", { method: "POST" });
  } catch { /* the job ends on its own if the server is gone */ }
  return loadLoraInfo({ force: true });
}

/** Revert Identify: forget the Civitai names and trigger words. Your own words stay. */
export async function forgetLoras(files = null) {
  const response = await api.fetchApi("/apex/loras/forget", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ files: Array.isArray(files) ? files : null }),
  });
  const data = await response.json();
  if (!response.ok) throw new Error(data?.error || `Revert failed (${response.status})`);
  if (data?.items) state.items = data.items;
  state.error = "";
  emit();
  return data;
}

/** Your own trigger words for a LoRA: kept on the server, so they are there after a restart. */
export async function saveWords(file, words) {
  const response = await api.fetchApi("/apex/loras/words", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ file, words: Array.isArray(words) ? words : [] }),
  });
  const item = await response.json();
  if (item?.file) {
    state.items[normLora(item.file)] = item;
    emit();
  }
  return item;
}
