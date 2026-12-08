#!/usr/bin/env python3
"""Generates the APEX workflow JSON files from the real node schemas (dev/apex_v1_schema.json, produced by
dev/check_graphs.py), so widget counts, orders and link slots can never drift from the code.

Run:  python dev/build_workflows.py
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = json.load(open(ROOT / "dev" / "apex_v1_schema.json", encoding="utf-8"))
OUT = ROOT / "workflows"; OUT.mkdir(exist_ok=True)

SOCKETS = {"IMAGE", "MASK", "LC_PIPE", "LATENT", "MODEL", "CLIP", "VAE", "CONDITIONING", "LC_VISION_MODEL"}
SIZE = {"ApexStudio": (500, 700), "ApexImageIn": (500, 640), "ApexCanvas": (540, 1080), "ApexFaceFix": (520, 1120), "ApexEyeFix": (520, 1120),
        "ApexHandFix": (520, 1120), "ApexDetailer": (520, 1120), "ApexInpaint": (520, 1000), "ApexOutpaint": (520, 1100),
        "ApexIdentityEdit": (530, 1000), "ApexUpscale": (520, 900), "ApexReview": (460, 420), "ApexSave": (520, 1000),
        "ApexPreview": (500, 520), "ApexMask": (500, 900)}
STUDIO = {"base_model": "Krea 2 (Turbo)", "goal": "Optimal", "model_file": "krea2_turbo_anime_fp8_e4m3.safetensors",
          "text_encoder": "Huihui-Qwen3-VL-4B-Instruct-abliterated-fp8_scaled.safetensors", "vae": "qwen_image_vae.safetensors"}
STAGE_SEED = {"ApexFaceFix", "ApexEyeFix", "ApexHandFix", "ApexDetailer", "ApexInpaint", "ApexOutpaint", "ApexIdentityEdit", "ApexUpscale"}


def layout(cls):
    spec = SCHEMA[cls]["input"]
    sockets, widgets = [], []
    for cat in ("required", "optional"):
        for name, (t, opts) in spec.get(cat, {}).items():
            (sockets if t in SOCKETS else widgets).append((name, t, opts or {}, cat))
    return sockets, widgets


class Workflow:
    def __init__(self, title):
        self.title, self.nodes, self.links, self.groups = title, [], [], []
        self.nid = self.lid = 0

    def add(self, cls, pos, values=None, mode=0, title=None, size=None):
        values = values or {}
        self.nid += 1
        sockets, widgets = layout(cls)
        inputs = [{"localized_name": n, "name": n, "type": t, **({"shape": 7} if cat == "optional" else {}), "link": None} for n, t, o, cat in sockets]
        inputs += [{"localized_name": n, "name": n, "type": "COMBO" if t == "COMBO" else t, "widget": {"name": n}, "link": None} for n, t, o, cat in widgets]
        wv = []
        for n, t, o, cat in widgets:
            if n in values:
                v = values[n]
            elif t == "COMBO":
                v = o.get("default", (o.get("options") or [""])[0])
            else:
                v = o.get("default", "" if t == "STRING" else (False if t == "BOOLEAN" else 0))
            wv.append(v)
            if o.get("control_after_generate"):
                wv.append("fixed" if cls in STAGE_SEED else values.get("_control", "randomize"))
        outs = [{"localized_name": nm, "name": nm, "type": t, "links": [], "slot_index": i}
                for i, (nm, t) in enumerate(zip(SCHEMA[cls]["output_name"], SCHEMA[cls]["output"]))]
        node = {"id": self.nid, "type": cls, "pos": list(pos), "size": list(size or SIZE.get(cls, (500, 600))), "flags": {}, "order": self.nid,
                "mode": mode, "inputs": inputs, "outputs": outs, "properties": {"Node name for S&R": cls}, "widgets_values": wv}
        if title: node["title"] = title
        self.nodes.append(node)
        return node

    def add_native(self, cls, pos, widgets, inputs=(), outputs=(), size=(300, 320), title=None):
        self.nid += 1
        node = {"id": self.nid, "type": cls, "pos": list(pos), "size": list(size), "flags": {}, "order": self.nid, "mode": 0,
                "inputs": [{"name": n, "type": t, "link": None} for n, t in inputs],
                "outputs": [{"name": n, "type": t, "links": [], "slot_index": i} for i, (n, t) in enumerate(outputs)],
                "properties": {"Node name for S&R": cls}, "widgets_values": widgets}
        if title: node["title"] = title
        self.nodes.append(node)
        return node

    def link(self, a, out_name, b, in_name):
        oi = next(i for i, o in enumerate(a["outputs"]) if o["name"] == out_name)
        ii = next(i for i, x in enumerate(b["inputs"]) if x["name"] == in_name)
        self.lid += 1
        typ = a["outputs"][oi]["type"]
        self.links.append([self.lid, a["id"], oi, b["id"], ii, typ])
        a["outputs"][oi]["links"].append(self.lid)
        b["inputs"][ii]["link"] = self.lid

    def group(self, title, nodes, pad=30):
        x0 = min(n["pos"][0] for n in nodes) - pad; y0 = min(n["pos"][1] for n in nodes) - pad - 40
        x1 = max(n["pos"][0] + n["size"][0] for n in nodes) + pad; y1 = max(n["pos"][1] + n["size"][1] for n in nodes) + pad
        self.groups.append({"id": len(self.groups) + 1, "title": title, "bounding": [x0, y0, x1 - x0, y1 - y0], "color": "#3a2f18", "font_size": 24, "flags": {}})

    def note(self, pos, text, size=(520, 300)):
        return self.add_native("Note", pos, [text], size=size, title="Read me")

    def save(self, filename):
        data = {"id": "apex-" + filename.lower().replace(".json", ""), "revision": 0, "last_node_id": self.nid, "last_link_id": self.lid,
                "nodes": self.nodes, "links": self.links, "groups": self.groups, "config": {}, "extra": {"frontendVersion": "1.58.5", "ds": {"scale": 0.45, "offset": [60, 60]}}, "version": 0.4}
        (OUT / filename).write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")


def studio(wf, pos):
    return wf.add("ApexStudio", pos, dict(STUDIO))


def chain(wf, first, stages, row_y, start_x, wrap=None):
    """stages: list of (cls, values, mode). A Checkpoint sits after every stage. Returns (last_pipe_node, all_nodes)."""
    prev, x, y, made = first, start_x, row_y, []
    for cls, values, mode in stages:
        node = wf.add(cls, (x, y), values, mode=mode)
        wf.link(prev, "pipe", node, "pipe"); made.append(node); x += node["size"][0] + 40
        cp = wf.add("ApexReview", (x, y), {"approved": True}); wf.link(node, "pipe", cp, "pipe"); made.append(cp); x += cp["size"][0] + 40
        prev = cp
    return prev, made


FIX_FACE = {"target": "Face", "area_prompt": "natural look", "denoise": 0.15, "padding": 120}
FIX_EYES = {"target": "Eyes", "area_prompt": "", "denoise": 0.15, "padding": 64}
FIX_HANDS = {"target": "Hands", "area_prompt": "", "denoise": 0.3, "padding": 64}


def full():
    wf = Workflow("APEX Full Workflow")
    st = studio(wf, (0, 0))
    cv = wf.add("ApexCanvas", (540, 0), {"_control": "randomize"}); wf.link(st, "pipe", cv, "pipe")
    cp1 = wf.add("ApexReview", (1120, 0), {"approved": True}); wf.link(cv, "pipe", cp1, "pipe")
    last, row1 = chain(wf, cp1, [("ApexFaceFix", FIX_FACE, 0), ("ApexEyeFix", FIX_EYES, 0)], 0, 1620)
    last, row2 = chain(wf, last, [("ApexHandFix", FIX_HANDS, 4), ("ApexUpscale", {}, 0)], 1300, 0)
    sv = wf.add("ApexSave", (row2[-1]["pos"][0] + 500, 1300), {"filename": "APEX_%seed", "folder": "APEX"}); wf.link(last, "pipe", sv, "pipe"); wf.link(last, "image", sv, "image")
    wf.note((-560, 0), "APEX FULL WORKFLOW\n\n1. Studio: pick your models.\n2. Canvas: write a prompt, press Generate.\n"
            "3. Lock the Canvas seed (padlock) when you like the picture.\n4. On any fix card: 'Pause after this step', then 'Re-roll this stage' until it looks right, "
            "then switch Pause off and press Run. Earlier stages are cached, so only the step you touch re-runs.\n5. Hand Fix is bypassed by default (Ctrl+B to enable).\n"
            "6. Rate your saves in the APEX Library (Alt+L).", size=(520, 360))
    wf.group("01 · Models and generate", [st, cv, cp1]); wf.group("02 · Fix", row1); wf.group("03 · Hands, upscale, save", row2 + [sv])
    wf.save("APEX_Full_Workflow.json")


def generate():
    wf = Workflow("APEX Generate")
    st = studio(wf, (0, 0)); cv = wf.add("ApexCanvas", (540, 0), {"_control": "randomize"}); wf.link(st, "pipe", cv, "pipe")
    sv = wf.add("ApexSave", (1120, 0), {"filename": "APEX_%seed", "folder": "APEX"}); wf.link(cv, "pipe", sv, "pipe"); wf.link(cv, "image", sv, "image")
    wf.save("APEX_Generate.json")


def existing(name, stages, extra_after=None):
    wf = Workflow(name)
    li = wf.add_native("LoadImage", (0, 0), ["example.png", "image"], outputs=[("IMAGE", "IMAGE"), ("MASK", "MASK")], size=(360, 520))
    st = studio(wf, (0, 620))
    ii = wf.add("ApexImageIn", (540, 0)); wf.link(st, "pipe", ii, "pipe"); wf.link(li, "IMAGE", ii, "image")
    return wf, li, st, ii


def edit_existing():
    wf, li, st, ii = existing("APEX Fix an existing image", None)
    last, made = chain(wf, ii, [("ApexFaceFix", FIX_FACE, 0), ("ApexEyeFix", FIX_EYES, 0), ("ApexHandFix", FIX_HANDS, 4)], 0, 1100)
    last2, made2 = chain(wf, last, [("ApexUpscale", {}, 4)], 1300, 0)
    sv = wf.add("ApexSave", (made2[-1]["pos"][0] + 500, 1300), {"filename": "APEX_fixed_%seed", "folder": "APEX"}); wf.link(last2, "pipe", sv, "pipe"); wf.link(last2, "image", sv, "image")
    wf.note((-560, 0), "Load any picture, describe it in 'Image In', then fix faces, eyes and hands.\nHand Fix and Upscale are bypassed by default (Ctrl+B to enable).", size=(520, 160))
    wf.save("APEX_Fix_Existing_Image.json")


def inpaint():
    wf, li, st, ii = existing("APEX Inpaint", None)
    ip = wf.add("ApexInpaint", (1100, 0)); wf.link(ii, "pipe", ip, "pipe"); wf.link(li, "MASK", ip, "mask")
    sv = wf.add("ApexSave", (1680, 0), {"filename": "APEX_inpaint_%seed", "folder": "APEX"}); wf.link(ip, "pipe", sv, "pipe"); wf.link(ip, "image", sv, "image")
    wf.note((-560, 0), "Right-click the Load Image node > Open in MaskEditor, paint the area to change (white = repaint), then describe the new content in the Inpaint node.", size=(520, 200))
    wf.save("APEX_Inpaint.json")


def outpaint():
    wf, li, st, ii = existing("APEX Outpaint", None)
    op = wf.add("ApexOutpaint", (1100, 0)); wf.link(ii, "pipe", op, "pipe")
    sv = wf.add("ApexSave", (1680, 0), {"filename": "APEX_outpaint_%seed", "folder": "APEX"}); wf.link(op, "pipe", sv, "pipe"); wf.link(op, "image", sv, "image")
    wf.save("APEX_Outpaint.json")


def identity():
    wf, li, st, ii = existing("APEX Identity Edit", None)
    ref = wf.add_native("LoadImage", (0, 620), ["example.png", "image"], outputs=[("IMAGE", "IMAGE"), ("MASK", "MASK")], size=(360, 520), title="Identity reference")
    ie = wf.add("ApexIdentityEdit", (1100, 0)); wf.link(ii, "pipe", ie, "pipe"); wf.link(ref, "IMAGE", ie, "identity_reference")
    last, made = chain(wf, ie, [("ApexFaceFix", FIX_FACE, 0)], 0, 1700)
    sv = wf.add("ApexSave", (made[-1]["pos"][0] + 500, 0), {"filename": "APEX_identity_%seed", "folder": "APEX"}); wf.link(last, "pipe", sv, "pipe"); wf.link(last, "image", sv, "image")
    wf.save("APEX_Identity_Edit.json")


def upscale():
    wf, li, st, ii = existing("APEX Upscale", None)
    up = wf.add("ApexUpscale", (1100, 0)); wf.link(ii, "pipe", up, "pipe")
    sv = wf.add("ApexSave", (1680, 0), {"filename": "APEX_upscaled_%seed", "folder": "APEX"}); wf.link(up, "pipe", sv, "pipe"); wf.link(up, "image", sv, "image")
    wf.save("APEX_Upscale.json")


for fn in (full, generate, edit_existing, inpaint, outpaint, identity, upscale):
    fn()
print("workflows written:", sorted(p.name for p in OUT.glob("*.json")))
