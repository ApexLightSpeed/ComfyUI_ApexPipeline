// "Reuse settings" logic. The planning is pure (web/surfaces/reuse-model.js), so it is tested directly:
// no stand-in cards, no slicing a source file.
import assert from "node:assert/strict";
import { matchInstalledLora, planCanvas, planLoraRows, planStudio, reuseMessage, canvasValuesFor, loraSourceFor } from "../web/surfaces/reuse-model.js";

const options = (map) => (key) => map[key] || [];

// 1. an image that carries its workflow: everything comes back, files are matched to what is installed here
{
  const item = {
    prompt: "tag-laden text", negative: "n", apex: {
      canvas: { prompt: "a red barn", negative_prompt: "", seed: 7, width: 896, height: 1344, steps: 14, detailer_steps: 10, cfg: 1.5, sampler_name: "dpmpp_2m", scheduler: "karras", speed_boost: true, grow_at_step: 5, flow_shift: 3.5,
        lora_rows: JSON.stringify([{ on: true, lora: "style\\detail.safetensors", strength: 0.8, trigger: "dtl" }, { on: true, lora: "gone.safetensors", strength: 1 }, { on: false, lora: "film.safetensors", strength: 0.4 }]) },
      studio: { base_model: "Krea 2 (Turbo)", goal: "Optimal", model_file: "krea\\k2_turbo.safetensors", text_encoder: "qwen3vl.safetensors", vae: "not_here.safetensors", speed_ups: "Auto", clip_type: "krea2", attention: "sdpa" },
    },
  };
  const installed = ["style/detail.safetensors", "film.safetensors"];
  const canvas = planCanvas(item, { comboOptions: options({ sampler_name: ["euler", "dpmpp_2m"], scheduler: ["simple", "karras"] }) });
  assert.equal(canvas.values.prompt, "a red barn");
  assert.equal(canvas.values.negative_prompt, "", "an exact copy clears the old negative prompt");
  assert.deepEqual([canvas.values.seed, canvas.values.width, canvas.values.height, canvas.values.steps, canvas.values.detailer_steps, canvas.values.cfg], [7, 896, 1344, 14, 10, 1.5]);
  assert.deepEqual([canvas.values.sampler_name, canvas.values.scheduler, canvas.values.speed_boost, canvas.values.grow_at_step, canvas.values.flow_shift], ["dpmpp_2m", "karras", true, 5, 3.5]);
  assert.equal(canvas.keepSeed, true, "the reused seed is kept");
  assert.equal("lora_rows" in canvas.values, false, "the LoRA rows are written by planLoraRows, not here");

  const loras = planLoraRows(item, installed);
  assert.equal(loras.exact, true);
  assert.equal(loras.rows.length, 3);
  assert.deepEqual([loras.rows[0].on, loras.rows[0].lora, loras.rows[0].strength, loras.rows[0].trigger], [true, "style/detail.safetensors", 0.8, "dtl"], "path separators are matched and extra fields kept");
  assert.deepEqual([loras.rows[1].on, loras.rows[1].lora], [false, "gone.safetensors"], "a LoRA that is not installed is added switched off");
  assert.equal(loras.rows[2].on, false, "a row that was off stays off");
  assert.equal(loras.on, 1);
  assert.deepEqual(loras.left, ["LoRA gone"]);

  const studio = planStudio(item.apex.studio, options({ base_model: ["Krea 2 (Turbo)", "Krea 2 (Raw)"], goal: ["Quality", "Optimal"], speed_ups: ["Auto", "Manual"], clip_type: ["auto", "krea2"],
    model_file: ["None", "krea/k2_turbo.safetensors"], text_encoder: ["None", "qwen3vl.safetensors"], vae: ["None", "qwen_image_vae.safetensors"] }));
  assert.equal(studio.values.model_file, "krea/k2_turbo.safetensors", "the installed spelling of the path is used");
  assert.equal(studio.values.text_encoder, "qwen3vl.safetensors");
  assert.equal("vae" in studio.values, false, "a VAE that is not installed leaves the current one");
  assert.deepEqual([studio.values.base_model, studio.values.goal, studio.values.speed_ups, studio.values.clip_type], ["Krea 2 (Turbo)", "Optimal", "Auto", "krea2"]);
  assert.deepEqual(studio.left, ["VAE not_here"]);

  const message = reuseMessage({ exact: true, loras: loras.on, studio: true, left: [...loras.left, ...studio.left] });
  assert(/LoRA gone/.test(message) && /VAE not_here/.test(message) && /model, text encoder and VAE/.test(message), message);
}

// 2. saved with no LoRAs: an exact copy empties the stack
{
  const item = { apex: { canvas: { prompt: "p", lora_rows: "[]" }, studio: { model_file: "m.safetensors" } } };
  assert.deepEqual(planLoraRows(item, []).rows, []);
  assert.equal(planLoraRows(item, []).exact, true);
}

// 3. an image without a saved workflow: text metadata only, and it says why the model is untouched
{
  const item = { prompt: "a cat", negative: "", seed: 5, steps: 8, cfg: 1, sampler: "euler", scheduler: "simple", size: "640x960", lora_rows: [{ file: "film_grain", strength: 0.6 }] };
  const canvas = planCanvas(item, { comboOptions: options({ sampler_name: ["euler"], scheduler: ["simple"] }) });
  assert.equal(canvas.values.prompt, "a cat");
  assert.equal("negative_prompt" in canvas.values, false, "text-only reuse never wipes the negative prompt");
  assert.deepEqual([canvas.values.width, canvas.values.height], [640, 960]);
  const loras = planLoraRows(item, ["styles/Film_Grain.safetensors"]);
  assert.deepEqual([loras.rows[0].on, loras.rows[0].lora, loras.rows[0].strength], [true, "styles/Film_Grain.safetensors", 0.6], "a <lora:name> tag matches the file without its extension");
  const message = reuseMessage({ exact: false, loras: 1, studio: false, left: [] });
  assert(/no saved workflow/.test(message), message);
}

// 4. no LoRAs recorded and no workflow: the current stack is left alone (nothing is planned)
{
  const item = { prompt: "x", seed: 1 };
  const loras = planLoraRows(item, []);
  assert.equal(loras.exact, false);
  assert.deepEqual(loras.rows, []);
  assert.deepEqual(loraSourceFor(item), { exact: false, rows: [] });
}

// 5. matching rules
{
  const inst = ["a/b/Model_One.safetensors", "other/Model_One.safetensors", "solo.gguf"];
  assert.equal(matchInstalledLora("a/b/Model_One.safetensors", inst).state, "exact");
  assert.equal(matchInstalledLora("a\\b\\model_one.safetensors", inst).state, "found");
  assert.equal(matchInstalledLora("Model_One.safetensors", inst).state, "ambiguous", "two files with that name: ask, don't guess");
  assert.equal(matchInstalledLora("solo", inst).value, "solo.gguf");
  assert.equal(matchInstalledLora("nothing.safetensors", inst).state, "missing");
  assert.equal(matchInstalledLora("anything", []).state, "unchecked");
}

// 6. the two entry points agree on what an image holds
{
  const item = { apex: { canvas: { prompt: "p", lora_rows: JSON.stringify([{ on: true, lora: "a.safetensors", strength: 0.5 }]) } } };
  assert.equal(canvasValuesFor(item).exact, true);
  assert.equal(loraSourceFor(item).exact, true);
  assert.deepEqual(loraSourceFor(item).rows.map((r) => r.file), ["a.safetensors"]);
}
console.log("reuse settings: all tests passed");
