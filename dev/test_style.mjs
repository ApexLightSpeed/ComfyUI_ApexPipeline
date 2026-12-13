// Style profiles: apply, undo, edited detection, the upscaler a style picks, and the checkpoint-name suggestion.
// No browser, no ComfyUI.
// Usage: node dev/test_style.mjs
import path from "path"; import { pathToFileURL, fileURLToPath } from "url";
const here = path.dirname(fileURLToPath(import.meta.url));
const S = await import(pathToFileURL(path.join(here, "..", "web", "core", "style.js")).href);
const M = await import(pathToFileURL(path.join(here, "..", "web", "core", "models.js")).href);

let failed = 0;
const check = (name, got, want) => {
  const ok = JSON.stringify(got) === JSON.stringify(want);
  if (!ok) failed++;
  console.log(ok ? "PASS" : "FAIL", name, ok ? "" : `got ${JSON.stringify(got)} want ${JSON.stringify(want)}`);
};

const w = (name, value) => ({ name, value });
const combo = (name, value, values) => ({ name, value, options: { values } });
const MODEL_OPTIONS = ["— LC VOSR2 (today) —", "RealESRGAN_x4plus.pth", "RealESRGAN_x4plus_anime_6B.pth"];
const node = (type, area_prompt, denoise) => ({ comfyClass: type, widgets: [w("area_prompt", area_prompt), w("denoise", denoise),
  combo("texture_model", "— none (today) —", MODEL_OPTIONS), w("texture_blend", 0.6)] });
const up = (model = "— LC VOSR2 (today) —", options = MODEL_OPTIONS) => ({ comfyClass: "ApexUpscale", widgets: [
  combo("upscale_model", model, options), combo("preserve", "none (today)", ["none (today)", "refine"]),
  w("refine_denoise", 0), w("color_alignment", "wavelet")] });
const canvas = () => ({ comfyClass: "ApexCanvas", widgets: [], properties: {} });
const graph = (upscaler) => [node("ApexFaceFix", "natural look", 0.15), node("ApexEyeFix", "", 0.15),
                             node("ApexHandFix", "", 0.3), upscaler || up()];
const val = (n, name) => n.widgets.find((x) => x.name === name).value;
const upNode = (nodes) => nodes.find((n) => n.comfyClass === "ApexUpscale");

// apply: the three fix cards, and the upscaler the style matches
{
  const nodes = graph(), c = canvas();
  const touched = S.applyStyle(nodes, c, "anime");
  check("apply counts the three fix cards", touched, 3);
  check("apply sets the face prompt", val(nodes[0], "area_prompt"), "clean anime face, consistent line art");
  check("apply sets the face denoise", val(nodes[0], "denoise"), 0.1);
  check("apply keeps a value it does not own", val(upNode(nodes), "color_alignment"), "wavelet");
  check("apply picks the installed anime model", val(upNode(nodes), "upscale_model"), "RealESRGAN_x4plus_anime_6B.pth");
  check("anime needs no refine pass", [val(upNode(nodes), "preserve"), val(upNode(nodes), "refine_denoise")], ["none (today)", 0]);
  check("apply records the style", c.properties.apexStyle, "anime");
  check("status after apply is not edited", S.styleStatus(nodes, c).edited, false);
  check("status reports the label", S.styleStatus(nodes, c).label, "Anime");
  check("nothing is missing for anime here", S.styleStatus(nodes, c).missing, []);
}

// a photo profile asks for a refine pass and a photo model
{
  const nodes = graph(), c = canvas();
  S.applyStyle(nodes, c, "photo");
  check("photo picks a photo model", val(upNode(nodes), "upscale_model"), "RealESRGAN_x4plus.pth");
  check("photo asks for a refine pass", [val(upNode(nodes), "preserve"), val(upNode(nodes), "refine_denoise")], ["refine", 0.2]);
}

// no installed model: the sentinel stays, and the style says what it wants
{
  const nodes = graph(up("— LC VOSR2 (today) —", ["— LC VOSR2 (today) —", "my_krea2_turbo.pth"])), c = canvas();
  S.applyStyle(nodes, c, "anime");
  const status = S.styleStatus(nodes, c);
  check("no match leaves today's upscaler", val(upNode(nodes), "upscale_model"), M.NO_MODEL);
  check("the missing role is reported", status.missing, ["anime"]);
  check("the card can say which file it wants", S.missingNote(status),
    { text: "Anime wants 4x-AnimeSharp.pth. Not installed.", file: "4x-AnimeSharp.pth" });
  check("the fix cards are still set", val(nodes[0], "denoise"), 0.1);
  check("a style with everything installed says nothing", S.missingNote({ label: "Anime", missing: [] }), { text: "", file: "" });
}

// the texture pass is manual: a style never touches it, in either direction
{
  const nodes = graph(), c = canvas();
  nodes[0].widgets[2].value = "my_face_model.pth";
  nodes[0].widgets[3].value = 0.4;
  S.applyStyle(nodes, c, "photo");
  check("apply leaves the texture model alone", [val(nodes[0], "texture_model"), val(nodes[0], "texture_blend")],
    ["my_face_model.pth", 0.4]);
  S.undoStyle(nodes, c);
  check("undo leaves the texture model alone", val(nodes[0], "texture_model"), "my_face_model.pth");
}

// undo: exactly the values from before the profile
{
  const nodes = graph(up("my_own_model.pth")), c = canvas();
  nodes[0].widgets[1].value = 0.42;                       // a value the user set by hand
  S.applyStyle(nodes, c, "photo_gentle");
  check("apply overwrites the hand value", val(nodes[0], "denoise"), 0.08);
  check("apply replaces the hand upscaler", val(upNode(nodes), "upscale_model"), "RealESRGAN_x4plus.pth");
  S.undoStyle(nodes, c);
  check("undo restores the hand value", val(nodes[0], "denoise"), 0.42);
  check("undo restores the prompt", val(nodes[0], "area_prompt"), "natural look");
  check("undo restores the hand upscaler", val(upNode(nodes), "upscale_model"), "my_own_model.pth");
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

{
  const nodes = graph(), c = canvas();
  S.applyStyle(nodes, c, "anime");
  upNode(nodes).widgets[0].value = "RealESRGAN_x4plus.pth";   // user changes the upscaler by hand
  check("an edited upscaler is reported", S.styleStatus(nodes, c).edited, true);
}

// the texture pass is manual, so it never makes the style "edited"
{
  const nodes = graph(), c = canvas();
  S.applyStyle(nodes, c, "anime");
  nodes[0].widgets[2].value = "my_face_model.pth";             // the texture model, chosen by hand
  check("a texture change is not the style's business", S.styleStatus(nodes, c).edited, false);
}

// a saved workflow from before 3.3 has no snapshot: the style shows, unedited, and nothing is written
{
  const nodes = graph(), c = { properties: { apexStyle: "photo" } };
  check("an old workflow reports its style", S.styleStatus(nodes, c).key, "photo");
  check("an old workflow with no snapshot is not marked edited", S.styleStatus(nodes, c).edited, false);
  check("no snapshot means no undo", S.undoStyle(nodes, c), 0);
}

// no upscale card in the workflow: the fix cards are still set, nothing crashes
{
  const nodes = [node("ApexFaceFix", "natural look", 0.15)], c = canvas();
  check("a graph without an upscale card applies", S.applyStyle(nodes, c, "anime"), 1);
  check("and reports nothing missing for it", S.styleStatus(nodes, c).missing, []);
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
console.log("style profiles: apply, undo, edited, model pick and suggestion behave");
