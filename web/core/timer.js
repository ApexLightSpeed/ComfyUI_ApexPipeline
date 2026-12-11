/* Duration format shared by the backend apex_timing payload (rendered in web/core/timing_summary.js). */

export function formatDuration(seconds) {
  const value = Number(seconds);
  if (!Number.isFinite(value) || value < 0) return "—";
  const tenths = Math.floor(value * 10 + 1e-7);
  const wholeSeconds = Math.floor(tenths / 10);
  const minutes = Math.floor(wholeSeconds / 60);
  const remainder = wholeSeconds % 60;
  return `${String(minutes).padStart(2, "0")}:${String(remainder).padStart(2, "0")}.${tenths % 10}`;
}
