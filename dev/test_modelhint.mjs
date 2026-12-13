// The Civitai hint: links only, always filtered to upscalers, and the built-in path gets no query.
// Usage: node dev/test_modelhint.mjs
import fs from "fs"; import os from "os"; import path from "path"; import { pathToFileURL, fileURLToPath } from "url";
const here = path.dirname(fileURLToPath(import.meta.url));
const tmp = path.join(os.tmpdir(), "apex_modelhint.mjs");
fs.copyFileSync(path.join(here, "..", "web", "core", "modelhint.js"), tmp);
const M = await import(pathToFileURL(tmp).href);

let failed = 0;
const check = (name, got, want) => {
  const ok = got === want;
  if (!ok) failed++;
  console.log(ok ? "PASS" : "FAIL", name, ok ? "" : `got ${got} want ${want}`);
};

const BASE = "https://civitai.com/search/models?sortBy=models_v9&types=Upscaler";
check("the base link is the upscaler search", M.CIVITAI_UPSCALER_SEARCH, BASE);
check("a file name becomes a query", M.civitaiUpscalersUrl("4x-UltraSharp.pth"), BASE + "&query=4x%20UltraSharp");
check("a folder is stripped", M.civitaiUpscalersUrl("ESRGAN/4x_NMKD.pth"), BASE + "&query=4x%20NMKD");
check("the built-in path gets no query", M.civitaiUpscalersUrl("— LC VOSR2 (today) —"), BASE);
check("an empty value gets no query", M.civitaiUpscalersUrl(""), BASE);
check("an extension only gets no query", M.civitaiUpscalersUrl(".safetensors"), BASE);
check("the link goes to civitai and is filtered", M.civitaiUpscalersUrl("x.pth").startsWith("https://civitai.com/") &&
  M.civitaiUpscalersUrl("x.pth").includes("types=Upscaler"), true);
check("the link never asks for a download", /download/i.test(M.civitaiUpscalersUrl("x.pth")), false);

if (failed) { console.log(`${failed} FAILED`); process.exit(1); }
console.log("model hint: links only, filtered to upscalers");
