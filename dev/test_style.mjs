// Style profiles: apply, undo, edited detection and the checkpoint-name suggestion. No browser, no ComfyUI.
// Usage: node dev/test_style.mjs
import fs from "fs"; import os from "os"; import path from "path"; import { pathToFileURL, fileURLToPath } from "url";
const here = path.dirname(fileURLToPath(import.meta.url));
const tmp = path.join(os.tmpdir(), "apex_style.mjs");
fs.copyFileSync(path.join(here, "..", "web", "core", "style.js"), tmp);
const S = await import(pathToFileURL(tmp).href);

let failed = 0;
const check = (name, got, want) => {
  const ok = JSON.stringify(got) === JSON.stringify(want);
  if (!ok) failed++;
  console.log(ok ? "PASS" : "FAIL", name, ok ? "" : `got ${JSON.stringify(got)} want ${JSON.stringify(want)}`);
};

const w = (name, value) => ({ name, value });
const node = (type, area_prompt, denoise) => ({ comfyClass: type, widgets: [w("area_prompt", area_prompt), w("denoise", denoise)] });
const canvas = () => ({ comfyClass: "ApexCanvas", widgets: [], properties: {} });
const graph = () => [node("ApexFaceFix", "natural look", 0.15), node("ApexEyeFix", "", 0.15),
                     node("ApexHandFix", "", 0.3), node("ApexUpscale", "", 2)];
const val = (n, name) => n.widgets.find((x) => x.name === name).value;

// apply: only the fix cards, only the widgets the profile owns
{
  const nodes = graph(), c = canvas();
  const touched = S.applyStyle(nodes, c, "anime");
  check("apply touches the three fix cards", touched, 3);
  check("apply sets the face prompt", val(nodes[0], "area_prompt"), "clean anime face, consistent line art");
  check("apply sets the face denoise", val(nodes[0], "denoise"), 0.1);
  check("apply leaves the upscale card alone", val(nodes[3], "denoise"), 2);
  check("apply records the style", c.properties.apexStyle, "anime");
  check("status after apply is not edited", S.styleStatus(nodes, c).edited, false);
  check("status reports the label", S.styleStatus(nodes, c).label, "Anime");
}

// undo: exactly the values from before the profile
{
  const nodes = graph(), c = canvas();
  nodes[0].widgets[1].value = 0.42;                       // a value the user set by hand
  S.applyStyle(nodes, c, "photo_gentle");
  check("apply overwrites the hand value", val(nodes[0], "denoise"), 0.08);
  S.undoStyle(nodes, c);
  check("undo restores the hand value", val(nodes[0], "denoise"), 0.42);
  check("undo restores the prompt", val(nodes[0], "area_prompt"), "natural look");
  check("undo clears the style", c.properties.apexStyle, "custom");
  check("undo with nothing to undo does nothing", S.undoStyle(graph(), canvas()), 0);
}

// edited: a value that no longer matches the profile is reported, and never silently re-applied
{
  const nodes = graph(), c = canvas();
  S.applyStyle(nodes, c, "anime");
  nodes[1].widgets[1].value = 0.33;                        // user changes one eye denoise
  const status = S.styleStatus(nodes, c);
  check("edited is reported", status.edited, true);
  check("an edited style keeps its label", status.label, "Anime");
  check("an edited style is not re-applied", val(nodes[0], "denoise"), 0.1);
}

// a saved workflow from before 3.3 has no snapshot: the style shows, unedited, and nothing is written
{
  const nodes = graph(), c = { properties: { apexStyle: "photo" } };
  check("an old workflow reports its style", S.styleStatus(nodes, c).key, "photo");
  check("an old workflow with no snapshot is not marked edited", S.styleStatus(nodes, c).edited, false);
  check("no snapshot means no undo", S.undoStyle(nodes, c), 0);
}

// unknown key: safe
{
  const nodes = graph(), c = canvas();
  check("an unknown style touches nothing", S.applyStyle(nodes, c, "nope"), 0);
  check("a missing canvas touches nothing", S.applyStyle(graph(), null, "anime"), 0);
}

// the suggestion is a suggestion: a name with nothing to go on suggests nothing
check("anime name suggests anime", S.suggestStyle("animeMix_v3.safetensors"), "anime");
check("render name suggests 3D", S.suggestStyle("clayRenderXL.safetensors"), "render3d");
check("a plain krea2 turbo name suggests photo", S.suggestStyle("krea2_turbo_fp8.safetensors"), "photo");
check("an anime krea2 turbo is anime", S.suggestStyle("krea2_turbo_anime_fp8.safetensors"), "anime");
check("no name suggests nothing", S.suggestStyle(""), "");

if (failed) { console.log(`${failed} FAILED`); process.exit(1); }
console.log("style profiles: apply, undo, edited and suggestion behave");
