#!/usr/bin/env python3
"""Validates every workflow in workflows/ against the node schemas: links, slots, types, widget counts, combo values."""
import json, re, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
SCHEMA = json.load(open(ROOT / "dev/apex_v1_schema.json", encoding="utf-8"))
# Hidden inputs a node may ask ComfyUI for. A typo here is invisible in the schema file, so it is checked in the source.
HIDDEN_OK = {"extra_pnginfo", "prompt", "workflow", "dynprompt", "unique_id", "auth_token"}
SOCKETS = {"IMAGE", "MASK", "LC_PIPE", "LATENT", "MODEL", "CLIP", "VAE", "CONDITIONING", "LC_VISION_MODEL"}
NATIVE_OUT = {"LoadImage": ["IMAGE", "MASK"]}
problems = []
for source in sorted(ROOT.glob("*.py")):
    for name in re.findall(r"io\.Hidden\.(\w+)", source.read_text(encoding="utf-8")):
        if name not in HIDDEN_OK:
            problems.append(f"{source.name}: unknown hidden input io.Hidden.{name}")
for path in sorted((ROOT / "workflows").glob("*.json")):
    wf = json.load(open(path, encoding="utf-8")); name = path.name
    nodes = {n["id"]: n for n in wf["nodes"]}
    if len(nodes) != len(wf["nodes"]): problems.append(f"{name}: duplicate node ids")
    links = {l[0]: l for l in wf["links"]}
    for lid, (_, oid, oslot, tid, tslot, typ) in links.items():
        o, t = nodes.get(oid), nodes.get(tid)
        if not o or not t: problems.append(f"{name}: link {lid} points at a missing node"); continue
        if oslot >= len(o["outputs"]): problems.append(f"{name}: link {lid} bad output slot on {o['type']}"); continue
        if tslot >= len(t["inputs"]): problems.append(f"{name}: link {lid} bad input slot on {t['type']}"); continue
        ot, it = o["outputs"][oslot]["type"], t["inputs"][tslot]["type"]
        if ot != it and "*" not in (ot, it): problems.append(f"{name}: link {lid} type {ot} -> {it} ({o['type']} -> {t['type']}.{t['inputs'][tslot]['name']})")
        if lid not in o["outputs"][oslot]["links"]: problems.append(f"{name}: link {lid} missing from {o['type']} output list")
        if t["inputs"][tslot]["link"] != lid: problems.append(f"{name}: link {lid} not recorded on {t['type']} input")
    for n in wf["nodes"]:
        cls = n["type"]
        if cls not in SCHEMA:
            continue
        spec = SCHEMA[cls]["input"]; expected, widgets = [], []
        for cat in ("required", "optional"):
            for k, (t, o) in spec.get(cat, {}).items():
                if t in SOCKETS:
                    if cat == "required" and not any(i["name"] == k and i["link"] for i in n["inputs"]):
                        problems.append(f"{name}: {cls}#{n['id']} required input '{k}' is not connected")
                else:
                    widgets.append((k, t, o or {}))
        want = sum(2 if (o or {}).get("control_after_generate") else 1 for _, _, o in widgets)
        if len(n["widgets_values"]) != want: problems.append(f"{name}: {cls}#{n['id']} has {len(n['widgets_values'])} widget values, schema needs {want}")
        i = 0
        for k, t, o in widgets:
            v = n["widgets_values"][i] if i < len(n["widgets_values"]) else None; i += 1
            if t == "COMBO" and v not in o.get("options", []): problems.append(f"{name}: {cls}#{n['id']}.{k}={v!r} is not an available option")
            if t in ("INT", "FLOAT") and isinstance(v, (int, float)):
                if "min" in o and v < o["min"] or "max" in o and v > o["max"]: problems.append(f"{name}: {cls}#{n['id']}.{k}={v} out of range")
            if o.get("control_after_generate"):
                if n["widgets_values"][i] not in ("fixed", "randomize", "increment", "decrement"): problems.append(f"{name}: {cls}#{n['id']}.{k} control value invalid")
                i += 1
    print(f"{name}: {len(nodes)} nodes, {len(links)} links")
if problems:
    print(f"\n{len(set(problems))} PROBLEM(S)"); [print("  x", p) for p in dict.fromkeys(problems)]; sys.exit(1)
print("OK: all workflows are structurally valid")
