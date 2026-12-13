// Which installed upscale model a style picks. No browser, no ComfyUI, no files on disk.
// Usage: node dev/test_models.mjs
import path from "path"; import { pathToFileURL, fileURLToPath } from "url";
const here = path.dirname(fileURLToPath(import.meta.url));
const M = await import(pathToFileURL(path.join(here, "..", "web", "core", "models.js")).href);
const S = await import(pathToFileURL(path.join(here, "..", "web", "core", "style.js")).href);

let failed = 0;
const check = (name, got, want) => {
  const ok = JSON.stringify(got) === JSON.stringify(want);
  if (!ok) failed++;
  console.log(ok ? "PASS" : "FAIL", name, ok ? "" : `got ${JSON.stringify(got)} want ${JSON.stringify(want)}`);
};

const OPTIONS = ["— LC VOSR2 (today) —", "RealESRGAN_x4plus.pth", "RealESRGAN_x4plus_anime_6B.pth",
                 "put_esrgan_and_other_upscale_models_here"];

check("a sentinel is never picked", M.pickModel(OPTIONS, ["vosr2"]), "");
check("a name matches its own file", M.pickModel(OPTIONS, ["anime_6b"]), "RealESRGAN_x4plus_anime_6B.pth");
check("case does not matter", M.pickModel(OPTIONS, ["ANIME_6B"]), "RealESRGAN_x4plus_anime_6B.pth");
check("a folder and an extension are ignored",
  M.pickModel(["Krea/models/x/4x-UltraSharp.PTH"], ["ultrasharp"]), "Krea/models/x/4x-UltraSharp.PTH");
check("the first pattern wins, not the first file",
  M.pickModel(OPTIONS, ["anime_6b", "x4plus"]), "RealESRGAN_x4plus_anime_6B.pth");
check("within one pattern the first installed file wins",
  M.pickModel(OPTIONS, ["x4plus"]), "RealESRGAN_x4plus.pth");
check("no match means no model", M.pickModel(OPTIONS, ["animesharp"]), "");
check("an empty list means no model", M.pickModel([], ["x4plus"]), "");
check("a missing list means no model", M.pickModel(undefined, ["x4plus"]), "");
check("a placeholder file is not a model", M.pickModel(["put_model.pth", "krea_here.pth"], ["put", "here"]), "");
check("a readme is not a model", M.isModelFile("README.md"), false);
check("a real file is a model", M.isModelFile("4x-UltraSharp.pth"), true);
check("the none entry is named", M.NO_MODEL.includes("none"), true);

// every style that names a model has an entry in the table the card reads
const roles = new Set(Object.values(S.STYLES).map((s) => s.upscaler?.role).filter(Boolean));
check("every style role has a file in the table", [...roles].filter((r) => !M.ROLE_FILES[r]), []);
check("the table names a model file for every role", Object.values(M.ROLE_FILES).every((f) => /\.(pth|safetensors)$/.test(f)), true);
check("an anime style asks for an anime model", S.STYLES.anime.upscaler.role, "anime");
check("every profile names at least one pattern", Object.values(S.STYLES).every((s) => s.upscaler?.patterns?.length > 0), true);
check("no role in the table is left over", Object.keys(M.ROLE_FILES).filter((r) => !roles.has(r)), []);

if (failed) { console.log(`${failed} FAILED`); process.exit(1); }
console.log("models: a style picks an installed file and never invents one");
