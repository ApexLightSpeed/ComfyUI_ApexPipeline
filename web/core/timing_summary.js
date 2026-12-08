/* Compact rendering for the structured backend apex_timing UI payload.
   This is diagnostic UI only: it never changes widget values or workflow data. */

import { h, clear } from "./dom.js";
import { formatDuration } from "./timer.js";

function durationStages(stages) {
  if (!stages || typeof stages !== "object" || Array.isArray(stages)) return [];
  return Object.entries(stages).filter(([name, value]) =>
    !/(^|_)(count|regions?)$/i.test(name) && Number.isFinite(Number(value)) && Number(value) >= 0);
}

function operationLabel(value) {
  return String(value || "operation")
    .replace(/[_-]+/g, " ")
    .replace(/\b\w/g, (letter) => letter.toUpperCase());
}

export function attachTimingSummary(ctrl, { maxRows = 8 } = {}) {
  const root = h("section", {
    class: "apx-timing-summary",
    hidden: true,
    "aria-label": "Backend execution timing",
  });
  const list = h("div", { class: "apx-timing-summary-list" });
  root.append(
    h("div", { class: "apx-timing-summary-head" }, "EXECUTION TIMINGS"),
    list,
  );

  function acceptMessage(message) {
    const incoming = Array.isArray(message?.apex_timing) ? message.apex_timing : [];
    const rows = [];
    const seen = new Set();
    for (const row of incoming) {
      const seconds = Number(row?.total_seconds);
      if (!row || typeof row.operation !== "string" || !Number.isFinite(seconds) || seconds < 0) continue;
      const key = `${row.operation}|${seconds}|${JSON.stringify(row.stages || {})}`;
      if (seen.has(key)) continue;
      seen.add(key);
      rows.push(row);
    }
    if (!rows.length) return;

    clear(list);
    for (const row of rows.slice(-Math.max(1, maxRows))) {
      const stages = durationStages(row.stages);
      const stageText = stages.length
        ? stages.map(([name, seconds]) => `${operationLabel(name)} ${formatDuration(seconds)}`).join(" · ")
        : "";
      list.append(h("div", { class: "apx-timing-summary-row" },
        h("div", { class: "apx-timing-summary-primary" },
          h("span", { class: "apx-timing-summary-operation" }, operationLabel(row.operation)),
          h("strong", { class: "apx-timing-summary-duration" }, formatDuration(seconds))),
        stageText ? h("div", { class: "apx-timing-summary-stages" }, stageText) : null));
    }
    root.hidden = false;
    ctrl.contentChanged();
  }

  ctrl.signal.addEventListener("abort", () => clear(list), { once: true });
  return { root, acceptMessage };
}
