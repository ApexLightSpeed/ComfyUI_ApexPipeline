// Simulates Hold / Continue with fake ComfyUI objects: the Canvas must keep its picture when a held run is continued.
// Usage: node dev/test_continuity.mjs
import fs from "fs"; import os from "os"; import path from "path"; import { pathToFileURL, fileURLToPath } from "url";
const here = path.dirname(fileURLToPath(import.meta.url));
const tmp = path.join(os.tmpdir(), "apex_continuity.mjs");
fs.copyFileSync(path.join(here, "..", "web", "core", "continuity.js"), tmp);
const { installContinuity } = await import(pathToFileURL(tmp).href);
let sent = [], failed = 0;
const mk = () => {
  const node = { id: 2, comfyClass: "ApexCanvas", widgets: [{ name: "seed", value: 100 }], _apxCtrl: { props: {}, refresh() {} } };
  const app = { graph: { _nodes: [node] }, __apexFreeze: false };
  const api = { queuePrompt: async (n, payload) => { sent.push(payload.output["2"].inputs.seed); } };
  const st = { canvasHold: true, laterHold: false };
  const c = installContinuity({ app, api, isHolding: () => st.canvasHold, anyHolding: () => st.canvasHold || st.laterHold });
  const run = async () => { c.beforeQueue(); await api.queuePrompt(0, { output: { "2": { inputs: { seed: node.widgets[0].value } } } }); node.widgets[0].value += 100; c.afterQueue(); };
  return { node, app, run, st };
};
const t = async (name, fn, expect) => { sent = []; await fn(mk()); const ok = JSON.stringify(sent) === JSON.stringify(expect); if (!ok) failed++; console.log(ok ? "PASS" : "FAIL", name, JSON.stringify(sent), "expected", JSON.stringify(expect)); };
await t("hold after canvas, then continue keeps the picture", async (m) => { await m.run(); m.st.canvasHold = false; await m.run(); }, [100, 100]);
await t("a seed you rolled yourself is respected", async (m) => { await m.run(); m.node.widgets[0].value = 777; m.st.canvasHold = false; await m.run(); }, [100, 777]);
await t("never held: new picture each run", async (m) => { m.st.canvasHold = false; await m.run(); await m.run(); }, [100, 200]);
await t("generate twice while holding at the canvas: new picture", async (m) => { await m.run(); await m.run(); }, [100, 200]);
await t("stage button keeps the picture", async (m) => { m.st.canvasHold = false; await m.run(); m.app.__apexFreeze = true; await m.run(); }, [100, 100]);
await t("after continuing, the next plain run is new again", async (m) => { await m.run(); m.st.canvasHold = false; await m.run(); await m.run(); }, [100, 100, 300]);
await t("hold only at a later checkpoint, then continue", async (m) => { m.st.canvasHold = false; m.st.laterHold = true; await m.run(); m.st.laterHold = false; await m.run(); }, [100, 100]);
await t("later hold, re-run while still holding there", async (m) => { m.st.canvasHold = false; m.st.laterHold = true; await m.run(); await m.run(); }, [100, 100]);
await t("later hold, you roll a seed, then run", async (m) => { m.st.canvasHold = false; m.st.laterHold = true; await m.run(); m.node.widgets[0].value = 555; m.st.laterHold = false; await m.run(); }, [100, 555]);
process.exit(failed ? 1 : 0);
