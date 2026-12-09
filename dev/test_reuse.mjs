// "Reuse settings" logic, run against stand-in cards (the real thing needs ComfyUI's frontend).
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const src = fs.readFileSync(path.join(here, "..", "web", "surfaces.js"), "utf8");
const a = src.indexOf("const MODEL_EXT");
const b = src.indexOf("/* ------------------------------------------------------------------ every card: status chip");
assert(a > 0 && b > a, "reuse block must be present");
const block = src.slice(a, b).replace(/^export /gm, "");

function card(cls, values, options = {}) {
  return {
    comfyClass: cls, refreshed: 0,
    widgets: Object.entries(values).map(([name, value]) => ({ name, value, options: { values: options[name] } })),
    _apxCtrl: { refresh() { this.n = (this.n || 0) + 1; } },
    setDirtyCanvas() {},
  };
}
const val = (node, name) => node.widgets.find((w) => w.name === name)?.value;

async function run(item, { installedLoras = [], studioOptions = {} } = {}) {
  const studio = card("ApexStudio", { base_model: "Krea 2 (Raw)", goal: "Quality", model_file: "old.safetensors", text_encoder: "old_te.safetensors", vae: "old_vae.safetensors", speed_ups: "Manual", clip_type: "auto" },
    { base_model: ["Krea 2 (Turbo)", "Krea 2 (Raw)"], goal: ["Quality", "Optimal"], speed_ups: ["Auto", "Manual"], clip_type: ["auto", "krea2"], ...studioOptions });
  const canvas = card("ApexCanvas", { prompt: "old", negative_prompt: "old neg", lora_rows: "[{\"on\":true,\"lora\":\"stale.safetensors\",\"strength\":1}]", seed: 1, control_after_generate: "randomize", width: 1024, height: 1024, steps: 12, detailer_steps: 9, cfg: 1, sampler_name: "euler", scheduler: "simple", speed_boost: false, grow_at_step: 4, flow_shift: 4 },
    { sampler_name: ["euler", "dpmpp_2m"], scheduler: ["simple", "karras"] });
  canvas.inputs = [{ name: "pipe" }]; canvas.getInputNode = () => studio;
  const toasts = [];
  const ctx = {
    setW: (node, name, value) => { const w = node.widgets.find((x) => x.name === name); if (!w || w.value === value) return false; w.value = value; return true; },
    comboOptions: (node, name) => node.widgets.find((w) => w.name === name)?.options?.values || [],
    toast: (m) => toasts.push(m),
    api: { fetchApi: async () => ({ json: async () => installedLoras }) },
    app: { graph: { _nodes: [studio, canvas] } },
    console, JSON, Number, String, Array, Object, Math, Promise,
  };
  vm.runInNewContext(block + "\nglobalThis.__x = { reuseImage, matchInstalledLora, findStudio };", ctx);
  ctx.__x.reuseImage(canvas, item);
  await new Promise((r) => setTimeout(r, 30));
  return { studio, canvas, toasts, x: ctx.__x };
}

// 1. an image that carries its workflow: everything comes back, files are matched to what is installed here
{
  const item = {
    prompt: "tag-laden text", negative: "n", apex: {
      canvas: { prompt: "a red barn", negative_prompt: "", seed: 7, width: 896, height: 1344, steps: 14, detailer_steps: 10, cfg: 1.5, sampler_name: "dpmpp_2m", scheduler: "karras", speed_boost: true, grow_at_step: 5, flow_shift: 3.5,
        lora_rows: JSON.stringify([{ on: true, lora: "style\\detail.safetensors", strength: 0.8, trigger: "dtl" }, { on: true, lora: "gone.safetensors", strength: 1 }, { on: false, lora: "film.safetensors", strength: 0.4 }]) },
      studio: { base_model: "Krea 2 (Turbo)", goal: "Optimal", model_file: "krea\\k2_turbo.safetensors", text_encoder: "qwen3vl.safetensors", vae: "not_here.safetensors", speed_ups: "Auto", clip_type: "krea2", attention: "sdpa" },
    },
  };
  const r = await run(item, { installedLoras: ["style/detail.safetensors", "film.safetensors"],
    studioOptions: { model_file: ["None", "krea/k2_turbo.safetensors"], text_encoder: ["None", "qwen3vl.safetensors"], vae: ["None", "qwen_image_vae.safetensors"] } });
  const c = r.canvas, s = r.studio;
  assert.equal(val(c, "prompt"), "a red barn");
  assert.equal(val(c, "negative_prompt"), "", "an exact copy clears the old negative prompt");
  assert.deepEqual([val(c, "seed"), val(c, "width"), val(c, "height"), val(c, "steps"), val(c, "detailer_steps"), val(c, "cfg")], [7, 896, 1344, 14, 10, 1.5]);
  assert.deepEqual([val(c, "sampler_name"), val(c, "scheduler"), val(c, "speed_boost"), val(c, "grow_at_step"), val(c, "flow_shift")], ["dpmpp_2m", "karras", true, 5, 3.5]);
  assert.equal(val(c, "control_after_generate"), "fixed", "the reused seed is kept");
  const rows = JSON.parse(val(c, "lora_rows"));
  assert.equal(rows.length, 3);
  assert.deepEqual([rows[0].on, rows[0].lora, rows[0].strength, rows[0].trigger], [true, "style/detail.safetensors", 0.8, "dtl"], "path separators are matched and extra fields kept");
  assert.deepEqual([rows[1].on, rows[1].lora], [false, "gone.safetensors"], "a LoRA that is not installed is added switched off");
  assert.equal(rows[2].on, false, "a row that was off stays off");
  assert.equal(val(s, "model_file"), "krea/k2_turbo.safetensors", "the installed spelling of the path is used");
  assert.equal(val(s, "text_encoder"), "qwen3vl.safetensors");
  assert.equal(val(s, "vae"), "old_vae.safetensors", "a VAE that is not installed leaves the current one");
  assert.deepEqual([val(s, "base_model"), val(s, "goal"), val(s, "speed_ups"), val(s, "clip_type")], ["Krea 2 (Turbo)", "Optimal", "Auto", "krea2"]);
  assert.equal(r.toasts.length, 1);
  assert(/LoRA gone/.test(r.toasts[0]) && /VAE not_here/.test(r.toasts[0]) && /model, text encoder and VAE/.test(r.toasts[0]), r.toasts[0]);
  assert(c._apxCtrl.n >= 1 && s._apxCtrl.n >= 1, "both cards repaint");
}

// 2. saved with no LoRAs: an exact copy empties the stack
{
  const r = await run({ apex: { canvas: { prompt: "p", lora_rows: "[]" }, studio: { model_file: "m.safetensors" } } }, { studioOptions: { model_file: ["m.safetensors"] } });
  assert.deepEqual(JSON.parse(val(r.canvas, "lora_rows")), []);
}

// 3. an image without a saved workflow: text metadata only, and it says why the model is untouched
{
  const r = await run({ prompt: "a cat", negative: "", seed: 5, steps: 8, cfg: 1, sampler: "euler", scheduler: "simple", size: "640x960", lora_rows: [{ file: "film_grain", strength: 0.6 }] }, { installedLoras: ["styles/Film_Grain.safetensors"] });
  assert.equal(val(r.canvas, "prompt"), "a cat");
  assert.equal(val(r.canvas, "negative_prompt"), "old neg", "text-only reuse never wipes the negative prompt");
  assert.deepEqual([val(r.canvas, "width"), val(r.canvas, "height")], [640, 960]);
  const rows = JSON.parse(val(r.canvas, "lora_rows"));
  assert.deepEqual([rows[0].on, rows[0].lora, rows[0].strength], [true, "styles/Film_Grain.safetensors", 0.6], "a <lora:name> tag matches the file without its extension");
  assert.equal(val(r.studio, "model_file"), "old.safetensors");
  assert(/no saved workflow/.test(r.toasts[0]), r.toasts[0]);
}

// 4. no LoRAs recorded and no workflow: the current stack is left alone
{
  const r = await run({ prompt: "x", seed: 1 });
  assert.match(val(r.canvas, "lora_rows"), /stale/);
}

// 5. matching rules
{
  const { x } = await run({ prompt: "x" });
  const inst = ["a/b/Model_One.safetensors", "other/Model_One.safetensors", "solo.gguf"];
  assert.equal(x.matchInstalledLora("a/b/Model_One.safetensors", inst).state, "exact");
  assert.equal(x.matchInstalledLora("a\\b\\model_one.safetensors", inst).state, "found");
  assert.equal(x.matchInstalledLora("Model_One.safetensors", inst).state, "ambiguous", "two files with that name: ask, don't guess");
  assert.equal(x.matchInstalledLora("solo", inst).value, "solo.gguf");
  assert.equal(x.matchInstalledLora("nothing.safetensors", inst).state, "missing");
  assert.equal(x.matchInstalledLora("anything", []).state, "unchecked");
}
console.log("reuse settings: all tests passed");
