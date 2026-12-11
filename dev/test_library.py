"""Offline tests for the prompt library / rating gallery logic (no ComfyUI needed)."""
import os, sys, tempfile, types, json, importlib, importlib.util
from pathlib import Path
from PIL import Image, PngImagePlugin

tmp = tempfile.mkdtemp()
user, out = os.path.join(tmp, "user"), os.path.join(tmp, "output")
os.makedirs(os.path.join(out, "sub")); os.makedirs(user)
fp = types.ModuleType("folder_paths"); fp.get_user_directory = lambda: user; fp.get_output_directory = lambda: out
sys.modules["folder_paths"] = fp
sys.modules["server"] = types.ModuleType("server")        # routes are optional: the logic must work without them
pkg_dir = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("lib", pkg_dir / "library.py"); lib = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lib)

def make(rel, text, color):
    im = Image.new("RGB", (64, 48), color); info = PngImagePlugin.PngInfo()
    if text: info.add_text("parameters", text)
    full = os.path.join(out, rel); im.save(full, pnginfo=info)

P1 = "a woman in <lora:film_grain:0.6> window light\nNegative prompt: blurry\nSteps: 12, Sampler: euler, Scheduler: simple, CFG scale: 1, Seed: 777, Size: 1024x1024, Model: krea2_turbo"
P2 = "a red fox\nSteps: 8, Sampler: dpmpp_2m, CFG scale: 4.5, Seed: 5, Size: 768x1024, Model: other"
make("a_00001.png", P1, "red"); make("sub/b_00001.png", P2, "blue"); make("c_00001.png", "", "green")
open(os.path.join(out, "notes.txt"), "w").write("x")

m = lib.parse_parameters(P1)
assert m["seed"] == 777 and m["steps"] == 12 and m["cfg"] == 1.0 and m["sampler"] == "euler" and m["model"] == "krea2_turbo", m
assert m["negative"] == "blurry" and m["loras"] == ["film_grain"] and m["size"] == "1024x1024", m
m2 = lib.parse_parameters(P2); assert m2["seed"] == 5 and m2["cfg"] == 4.5 and m2["negative"] == "" and m2["prompt"] == "a red fox", m2
# A fractional step count (some tools write it) must drop that one value, not the whole metadata block.
m3 = lib.parse_parameters("a cat\nNegative prompt: \nSteps: 12.5, Sampler: euler, CFG scale: 1, Seed: 42, Size: 512x512")
assert m3["steps"] is None and m3["seed"] == 42 and m3["sampler"] == "euler" and m3["cfg"] == 1.0, m3

r = lib.list_images(); assert r["total"] == 3, r
assert {i["path"] for i in r["items"]} == {"a_00001.png", "sub/b_00001.png", "c_00001.png"}

lib.rate("a_00001.png", rating=5, tags=["#keeper", "portrait", "KEEPER"], notes="best light")
lib.rate("sub/b_00001.png", rating=2, flag="reject")
assert lib.list_images(min_rating=4)["items"][0]["path"] == "a_00001.png"
assert lib.list_images(sort="rating")["items"][0]["rating"] == 5
assert lib.list_images(tag="portrait")["total"] == 1 and lib.list_images(q="fox")["total"] == 1
assert lib.list_images(unrated=True)["total"] == 1 and lib.list_images(flag="reject")["total"] == 1
assert lib.rate("a_00001.png", rating=9)["rating"] == 5      # clamped
try: lib.rate("../../etc/passwd", rating=1); raise SystemExit("traversal not blocked")
except ValueError: pass
assert lib.safe_rel("../output/../../x") is None and lib.safe_rel("sub\\b_00001.png") == "sub/b_00001.png"

c = lib.collection_create("Best of December")
assert lib.collection_assign(c["id"], ["a_00001.png", "nope.png"]) == 1
assert lib.list_images(collection=c["id"])["total"] == 1 and lib.collections_list()[0]["count"] == 1
lib.collection_assign(c["id"], ["a_00001.png"], add=False); assert lib.list_images(collection=c["id"])["total"] == 0

res = lib.duel_result("c_00001.png", "a_00001.png"); assert res["winner"]["elo"] > 1000 > res["loser"]["elo"], res
assert abs(res["winner"]["elo"] + res["loser"]["elo"] - 2000) < 0.2
pair = lib.duel_pair(); assert pair and pair[0]["path"] != pair[1]["path"]

st = lib.stats(min_count=1); assert st["rated"] == 2 and st["model"][0]["name"] == "krea2_turbo" and st["lora"][0]["name"] == "film_grain", st
assert st["distribution"] == [1, 0, 1, 0, 0, 1], st["distribution"]   # 0 = unrated (the duel left an entry)
# an out-of-range rating (hand-edited, or written by an older version) must never break the stats panel
lib.RATINGS.load()["images"]["a_00001.png"]["rating"] = 6
assert lib.stats(min_count=1)["distribution"] == [1, 0, 1, 0, 0, 0]
lib.RATINGS.load()["images"]["a_00001.png"]["rating"] = "not a number"
assert lib.stats(min_count=1)["distribution"] == [1, 0, 1, 0, 0, 0]
# The gallery reads ratings too: one bad value must not turn every request into an error.
assert {i["path"]: i for i in lib.list_images(force=True)["items"]}["a_00001.png"]["rating"] == 0
lib.RATINGS.load()["images"]["a_00001.png"]["rating"] = 5

assert lib.thumb_bytes("a_00001.png", 128)[:4] == b"RIFF"
os.remove(os.path.join(out, "c_00001.png"))
assert lib.list_images(force=True)["total"] == 2, "Rescan (force) sees a deleted file at once"
make("f_00001.png", "", "black")
assert lib.list_images(force=True)["total"] == 3, "a second forced scan inside 2 s still reads the folder"
os.remove(os.path.join(out, "f_00001.png")); assert lib.list_images(force=True)["total"] == 2

p = lib.prompt_save({"title": "Window light", "text": "soft window light", "tags": ["portrait", "#light"], "folder": "Portraits"})
assert p["id"] and "Portraits" in lib.PROMPTS.load()["folders"] and p["tags"] == ["portrait", "light"]
assert lib.prompt_use(p["id"])["uses"] == 1
assert lib.prompt_import([{"text": "a", "id": p["id"]}, {"text": "  "}]) == 1 and len(lib.PROMPTS.load()["prompts"]) == 2
lib.folder_delete("Portraits"); assert lib.PROMPTS.load()["prompts"][p["id"]]["folder"] == ""
assert lib.prompt_delete(p["id"]) and not lib.prompt_delete(p["id"])

# state survives a restart, and a corrupt file never breaks the library
lib.PROMPTS.data = lib.RATINGS.data = lib.INDEX.data = None
assert {i["path"]: i["rating"] for i in lib.list_images(force=True)["items"]}["a_00001.png"] == 5
open(os.path.join(user, "default", "apex", "ratings.json"), "w").write("{ not json")
lib.RATINGS.data = None; assert lib.list_images()["total"] == 2
# --- LoRA rows for "Reuse settings" ---------------------------------------------------------------------------
assert m["lora_rows"] == [{"file": "film_grain", "strength": 0.6}], m["lora_rows"]            # tag fallback, with strength
assert lib.parse_parameters("x <lora:a/b:-0.5> <lora:c>")["lora_rows"] == [{"file": "a/b", "strength": -0.5}, {"file": "c", "strength": 1.0}]
assert lib.parse_parameters(P2)["lora_rows"] == []
chunk = json.dumps({"loras": [{"name": "detail", "file": "style\\detail.safetensors", "strength_model": 0.8, "strength_clip": 0.5},
                              {"name": "", "file": "", "strength_model": 1}, "junk"]})
info = PngImagePlugin.PngInfo(); info.add_text("parameters", P2); info.add_text("lora_metadata", chunk)
Image.new("RGB", (64, 48), "white").save(os.path.join(out, "d_00001.png"), pnginfo=info)
rows = lib.lora_rows_from_chunk(chunk)
assert rows == [{"file": "style\\detail.safetensors", "name": "detail", "strength": 0.8, "strength_clip": 0.5}], rows
assert lib.lora_rows_from_chunk("not json") == [] and lib.lora_rows_from_chunk('{"loras": 3}') == []
item = {i["path"]: i for i in lib.list_images(force=True)["items"]}["d_00001.png"]
assert item["lora_rows"] == rows and "detail" in item["loras"], item                         # chunk wins and feeds the name list
assert lib.list_images(q="detail", force=True)["total"] == 1                                  # searchable by LoRA name
assert {i["path"]: i for i in lib.list_images(force=True)["items"]}["a_00001.png"]["lora_rows"][0]["strength"] == 0.6
# an entry indexed before lora_rows existed is read again once, then kept
idx = lib.INDEX.load()["files"]; idx["d_00001.png"].pop("v"); idx["d_00001.png"]["meta"].pop("lora_rows")
assert lib.refresh_index(force=True)["d_00001.png"]["v"] == lib.META_VERSION and lib.refresh_index(force=True)["d_00001.png"]["meta"]["lora_rows"] == rows

# --- exact APEX settings from the embedded API graph (the reliable source for "Reuse settings") -----------------------
graph = {"1": {"class_type": "ApexStudio", "inputs": {"base_model": "Krea 2 (Turbo)", "goal": "Optimal", "model_file": "krea\\k2_turbo.safetensors",
                                                     "text_encoder": "qwen3vl.safetensors", "vae": "qwen_image_vae.safetensors", "speed_ups": "Auto",
                                                     "clip_type": "krea2", "spectrum": "off", "unrelated": 1}},
         "2": {"class_type": "ApexCanvas", "inputs": {"pipe": ["1", 0], "prompt": "a red barn", "negative_prompt": "blurry", "seed": 7, "width": 896,
                                                     "height": 1344, "steps": 12, "detailer_steps": 9, "cfg": 1.0, "sampler_name": "euler",
                                                     "scheduler": "simple", "speed_boost": True, "grow_at_step": 4, "flow_shift": 4.0,
                                                     "lora_rows": json.dumps([{"on": True, "lora": "style\\detail.safetensors", "strength": 0.8},
                                                                              {"on": False, "lora": "off_one.safetensors", "strength": 1}])}},
         "3": {"class_type": "KSampler", "inputs": {"seed": 1}}}
got = lib.apex_settings_from_prompt(json.dumps(graph))
assert got["studio"]["model_file"] == "krea\\k2_turbo.safetensors" and got["studio"]["vae"] == "qwen_image_vae.safetensors" and "unrelated" not in got["studio"], got
assert got["canvas"]["seed"] == 7 and got["canvas"]["flow_shift"] == 4.0 and "pipe" not in got["canvas"], got   # links are not settings
assert lib.apex_settings_from_prompt("not json") == {} and lib.apex_settings_from_prompt("[1]") == {} and lib.apex_settings_from_prompt("{}") == {}
assert lib.apex_lora_names(got["canvas"]["lora_rows"]) == ["detail"] and lib.apex_lora_names("junk") == []   # only switched-on rows, no folder/extension
info = PngImagePlugin.PngInfo(); info.add_text("prompt", json.dumps(graph))
Image.new("RGB", (64, 48), "white").save(os.path.join(out, "e_00001.png"), pnginfo=info)
item = {i["path"]: i for i in lib.list_images(force=True)["items"]}["e_00001.png"]
assert item["apex"]["studio"]["text_encoder"] == "qwen3vl.safetensors" and item["apex"]["canvas"]["width"] == 896, item
assert "detail" in item["loras"] and lib.list_images(q="detail", force=True)["total"] >= 1
assert {i["path"]: i for i in lib.list_images(force=True)["items"]}["a_00001.png"]["apex"] == {}      # no embedded graph: nothing invented

# --- delete selected images: the file, its index row, its rating and its thumbnail cache go together ---------------
make("g_00001.png", "", "purple"); lib.rate("g_00001.png", liked=True, tags=["keeper"])
assert lib.thumb_bytes("g_00001.png", 128)[:4] == b"RIFF"
gone = lib.delete_images(["g_00001.png", "../evil.png"])
assert gone["deleted"] == ["g_00001.png"] and gone["failed"] == ["../evil.png"], gone
assert not os.path.exists(os.path.join(out, "g_00001.png"))
assert lib.list_images(force=True, liked=True)["total"] == 0
assert "g_00001.png" not in lib.INDEX.load()["files"] and "g_00001.png" not in lib.RATINGS.load()["images"]

# a hand-edited, non-numeric Elo must not break a duel or its undo
lib.RATINGS.load()["images"].setdefault("a_00001.png", {})["elo"] = "abc"
lib.RATINGS.load()["images"].setdefault("sub/b_00001.png", {})["elo"] = float("nan")
res = lib.duel_result("a_00001.png", "sub/b_00001.png")
assert res["winner"]["elo"] > res["loser"]["elo"], res
lib.RATINGS.load()["images"]["sub/b_00001.png"]["elo"] = "abc"
lib.RATINGS.load()["last_duel"]["before"]["winner"]["elo"] = "abc"
lib.undo_duel()   # must not raise

print("library: all tests passed")
