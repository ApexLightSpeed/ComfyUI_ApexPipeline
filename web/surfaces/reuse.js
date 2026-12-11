/* "Reuse settings": put an image's saved widgets back on the Canvas and Studio cards.
   The planning lives in reuse-model.js (pure, tested offline); this file only reads the graph and writes the widgets. */
import { setW, comboOptions } from "../core/binding.js";
import { toast } from "../library.js";
import { app } from "../../../scripts/app.js";
import { api } from "../../../scripts/api.js";
import { planCanvas, planLoraRows, planStudio, reuseMessage, loraSourceFor } from "./reuse-model.js";

export { matchInstalledLora, canvasValuesFor, loraSourceFor } from "./reuse-model.js";

const classOf = (n) => n?.comfyClass || n?.type;

export function findStudio(canvas) {
  try {
    const slot = (canvas?.inputs || []).findIndex((i) => i.name === "pipe");
    const up = slot >= 0 ? canvas.getInputNode?.(slot) : null;
    if (classOf(up) === "ApexStudio") return up;      // the Studio that feeds this Canvas
  } catch { /* fall through to a search */ }
  const all = (app.graph?._nodes || []).filter((n) => classOf(n) === "ApexStudio");
  return all.find((n) => n.is_selected || n.selected) || all[0] || null;
}

async function installedLoras() {
  try { const r = await api.fetchApi("/models/loras"); const list = await r.json(); return Array.isArray(list) ? list.map(String) : []; } catch { return []; }
}

export function reuseImage(node, item) {
  const plan = planCanvas(item || {}, { comboOptions: (key) => comboOptions(node, key) });
  for (const [key, value] of Object.entries(plan.values)) setW(node, key, value);
  if (plan.keepSeed) setW(node, "control_after_generate", "fixed");   // keep the reused seed
  node._apxCtrl?.refresh();
  const report = { exact: plan.exact, left: [], loras: 0, studio: false };
  (async () => {
    try {
      const { exact, rows: source } = loraSourceFor(item || {});
      if (source.length || exact) {
        const installed = source.length ? await installedLoras() : [];
        const loraPlan = planLoraRows(item, installed);
        setW(node, "lora_rows", JSON.stringify(loraPlan.rows));
        node._apxCtrl?.refresh();
        report.loras = loraPlan.on;
        report.left.push(...loraPlan.left);
      }
    } catch (error) { console.warn("[Apex] could not reuse the LoRAs of this image", error); }
    try {
      const studio = item?.apex?.studio ? findStudio(node) : null;
      if (studio) {
        const studioPlan = planStudio(item.apex.studio, (key) => comboOptions(studio, key));
        for (const [key, value] of Object.entries(studioPlan.values)) setW(studio, key, value);
        studio._apxCtrl?.refresh();
        report.left.push(...studioPlan.left);
        report.studio = true;
      }
    } catch (error) { console.warn("[Apex] could not reuse the model files of this image", error); }
    toast(reuseMessage(report));
  })();
}
