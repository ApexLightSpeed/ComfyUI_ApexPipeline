/* Picture continuity: continuing a held run must never make a new picture.

   The seed of a Canvas normally re-rolls after each run. So: Generate (holding) -> the seed box now shows a NEW number ->
   you press Continue (or run again) -> the Canvas would make a different picture. This module remembers the seed each
   Canvas really used and, when a run that was holding is continued, sends that seed instead of the re-rolled one.
   It works on the request itself (api.queuePrompt), so it does not matter which button started the run, whether the
   host re-rolls before or after queueing, or whether the seed has a "control after generate" widget at all.

   Rules (per Canvas):
   - the previous run held at ANY checkpoint (after the Canvas, or later, say after Face Fix), this run does not hold
     right after this Canvas, and you did not type or roll a seed yourself since -> same picture;
   - a stage button (Run to here / Re-roll) asked to keep the picture -> same picture;
   - anything else (new prompt, dice, "New seed + generate", a plain Generate while still holding) -> normal behaviour. */

const isCanvas = (n) => (n.comfyClass || n.type) === "ApexCanvas";
const seedWidget = (n) => (n.widgets || []).find((w) => w.name === "seed");
const state = (n) => n._apxCtrl?.props || (n._apxTmp ||= {});

export function installContinuity({ app, api, isHolding, anyHolding }) {
  const canvases = () => (app.graph?._nodes || []).filter(isCanvas);

  /* call right before a queue starts (before the host serialises the graph) */
  const beforeQueue = () => {
    const freeze = !!app.__apexFreeze;
    app.__apexFreeze = false;
    const anyNow = !!anyHolding?.();
    for (const n of canvases()) {
      const w = seedWidget(n);
      if (!w) continue;
      const s = state(n);
      s.wasHeld = !!(s.anyHeld ?? s.held);      // (s.held: workflows saved by the previous build)
      s.anyHeld = anyNow;
      s.held = isHolding(n) === true;
      s.untouched = s.after == null || w.value === s.after;
      n._apxFreeze = freeze;
    }
  };

  /* call once the host has queued (and possibly re-rolled the seed) */
  const afterQueue = () => {
    for (const n of canvases()) {
      const w = seedWidget(n);
      if (w) state(n).after = w.value;
    }
  };

  /* the request itself: record the seed that was really sent, or swap in the kept one */
  if (typeof api.queuePrompt === "function" && !api.__apexContinuity) {
    const original = api.queuePrompt;
    api.queuePrompt = (...args) => {
      try {
        const output = args.find((a) => a && typeof a === "object" && a.output)?.output;
        if (output) {
          for (const n of canvases()) {
            const node = output[String(n.id)];
            if (!node?.inputs || typeof node.inputs.seed !== "number") continue;
            const s = state(n);
            const keep = (n._apxFreeze || (s.wasHeld && !s.held && s.untouched)) && typeof s.lastSeed === "number";
            if (keep) node.inputs.seed = s.lastSeed;
            else s.lastSeed = node.inputs.seed;
            n._apxCtrl?.refresh?.();
          }
        }
      } catch (error) { console.warn("[Apex] picture continuity skipped", error); }
      return original.call(api, ...args);
    };
    api.__apexContinuity = true;
  }

  return { beforeQueue, afterQueue };
}
