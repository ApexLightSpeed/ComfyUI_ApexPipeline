/* Generation timer shared by the Output and Image Preview surfaces.
   Backend apex_timing is authoritative when a generation row is present;
   the live graph clock is the fallback for nodes without that UI payload. */

import { api } from "../../../scripts/api.js";
import { h } from "./dom.js";

export function formatDuration(seconds) {
  const value = Number(seconds);
  if (!Number.isFinite(value) || value < 0) return "—";
  const tenths = Math.floor(value * 10 + 1e-7);
  const wholeSeconds = Math.floor(tenths / 10);
  const minutes = Math.floor(wholeSeconds / 60);
  const remainder = wholeSeconds % 60;
  return `${String(minutes).padStart(2, "0")}:${String(remainder).padStart(2, "0")}.${tenths % 10}`;
}

function generationTiming(message) {
  const rows = Array.isArray(message?.apex_timing) ? message.apex_timing : [];
  for (let i = rows.length - 1; i >= 0; i -= 1) {
    const row = rows[i];
    const seconds = Number(row?.total_seconds);
    if (row?.operation === "generation" && Number.isFinite(seconds) && seconds >= 0) return row;
  }
  return null;
}

export function attachGenerationTimer(ctrl) {
  const root = h("div", {
    class: "apx-run-timer",
    role: "status",
    "aria-live": "polite",
    "aria-atomic": "true",
    title: "Graph elapsed time; the backend generation duration replaces it when apex_timing is available.",
  },
    h("span", { class: "apx-run-timer-label", "data-role": "label" }, "GRAPH TIME"),
    h("span", { class: "apx-run-timer-value", "data-role": "value" }, "—"));
  const valueEl = root.querySelector('[data-role="value"]');
  const labelEl = root.querySelector('[data-role="label"]');

  let startedAt = null;
  let elapsedSeconds = null;
  let backendSeconds = null;
  let lastTiming = null;
  let interval = 0;
  let state = "idle";

  function stopTicker() {
    if (interval) clearInterval(interval);
    interval = 0;
  }

  function detailTitle(row) {
    const stages = row?.stages && typeof row.stages === "object" ? row.stages : {};
    const parts = Object.entries(stages)
      .filter(([name, seconds]) => !/(^|_)(count|regions?)$/i.test(name) && Number.isFinite(Number(seconds)) && Number(seconds) >= 0)
      .map(([name, seconds]) => `${name}: ${formatDuration(seconds)}`);
    return parts.length ? `Backend stages · ${parts.join(" · ")}` : `Backend generation time: ${formatDuration(row.total_seconds)}`;
  }

  function paint() {
    root.classList.toggle("is-running", state === "running");
    root.classList.toggle("is-complete", state === "complete");
    root.dataset.state = state;
    if (state === "running") {
      const seconds = Math.max(0, (performance.now() - startedAt) / 1000);
      valueEl.textContent = formatDuration(seconds);
    } else if (state === "complete") {
      const seconds = backendSeconds ?? elapsedSeconds;
      valueEl.textContent = formatDuration(seconds);
    } else {
      valueEl.textContent = "—";
    }
  }

  function start() {
    stopTicker();
    startedAt = performance.now();
    elapsedSeconds = null;
    backendSeconds = null;
    lastTiming = null;
    labelEl.textContent = "GRAPH TIME";
    state = "running";
    paint();
    interval = setInterval(paint, 100);
  }

  function complete() {
    if (state !== "running") return;
    elapsedSeconds = Math.max(0, (performance.now() - startedAt) / 1000);
    stopTicker();
    state = "complete";
    if (lastTiming) {
      backendSeconds = Number(lastTiming.total_seconds);
      labelEl.textContent = "GENERATION";
      root.title = detailTitle(lastTiming);
    }
    paint();
  }

  function reset() {
    stopTicker();
    startedAt = null;
    elapsedSeconds = null;
    backendSeconds = null;
    lastTiming = null;
    state = "idle";
    labelEl.textContent = "GRAPH TIME";
    root.title = "Graph elapsed time; the backend generation duration replaces it when apex_timing is available.";
    paint();
  }

  function acceptMessage(message) {
    const row = generationTiming(message);
    if (!row) return;
    lastTiming = row;
    if (state === "complete") {
      backendSeconds = Number(row.total_seconds);
      labelEl.textContent = "GENERATION";
      root.title = detailTitle(row);
      paint();
    }
  }

  api.addEventListener("execution_start", start, { signal: ctrl.signal });
  api.addEventListener("execution_success", complete, { signal: ctrl.signal });
  api.addEventListener("execution_error", reset, { signal: ctrl.signal });
  api.addEventListener("execution_interrupted", reset, { signal: ctrl.signal });
  ctrl.signal.addEventListener("abort", reset, { once: true });

  return { root, acceptMessage, reset };
}
