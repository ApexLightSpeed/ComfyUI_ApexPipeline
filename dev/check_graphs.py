#!/usr/bin/env python3
"""Static pre-flight for APEX: no GPU, no ComfyUI install needed.

1. Imports every APEX node with ComfyUI's real `comfy_api` (heavy modules mocked) and builds its schema.
2. Runs each node's `execute()` with placeholder values, capturing the graph it expands into.
3. Checks every expanded call against the LIVE schema snapshot of Lonecatone's nodes
   (product_object_info.json): class exists, every input name is real, all required inputs are supplied,
   combo values are legal, numbers are in range, links point at real output slots with matching types.

Usage: python dev/check_graphs.py --comfy /path/to/ComfyUI --info product_object_info.json
"""
import argparse, importlib, importlib.util, itertools, json, sys, types
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("--comfy", required=True)
ap.add_argument("--info", required=True)
ap.add_argument("--pkg", default=str(Path(__file__).resolve().parents[1]))
args = ap.parse_args()

sys.path.insert(0, str(Path(__file__).parent))
import mockenv  # noqa: E402
mockenv.install(args.comfy)

INFO = json.load(open(args.info, encoding="utf-8"))

# ---- fake ComfyUI runtime pieces the APEX package touches -------------------------------------------
def spec_inputs(cls_info):
    out = {}
    for cat in ("required", "optional"):
        for n, s in (cls_info["input"].get(cat) or {}).items():
            out[n] = (cat, s)
    return out

class FakeUpstream:
    pass

def make_fake(name, info):
    spec = {"required": {k: v for k, v in (info["input"].get("required") or {}).items()},
            "optional": {k: v for k, v in (info["input"].get("optional") or {}).items()}}
    return type(name, (), {"INPUT_TYPES": classmethod(lambda cls, s=spec: s)})

import nodes as fake_nodes, folder_paths, comfy.samplers  # mocked by mockenv
fake_nodes.NODE_CLASS_MAPPINGS = {k: make_fake(k, v) for k, v in INFO.items()}

def combo(node, inp):
    return list(INFO[node]["input"]["required"].get(inp, INFO[node]["input"].get("optional", {}).get(inp))[0])

samplers = combo("LCSpeedBoostKSampler", "sampler_name")
schedulers = combo("LCSpeedBoostKSampler", "scheduler")
ks = types.SimpleNamespace(SAMPLERS=[s for s in samplers[:20]], SCHEDULERS=[s for s in schedulers[:8]])
comfy.samplers.KSampler = ks
folder_paths.get_filename_list = lambda cat: (
    [r"Krea 2\Utilities\krea2_anypaint_rank32.safetensors", r"Krea 2\Utilities\krea2_identity_edit_v2.safetensors"]
    if cat == "loras" else [])

# ---- import the package ------------------------------------------------------------------------------
pkg_name = "apex_pipeline"
_spec = importlib.util.spec_from_file_location(pkg_name, Path(args.pkg) / "__init__.py", submodule_search_locations=[args.pkg])
pkg = importlib.util.module_from_spec(_spec)
sys.modules[pkg_name] = pkg
_spec.loader.exec_module(pkg)

problems, notes = [], []

class Sentinel:
    def __init__(self, kind): self.kind = kind
    def __repr__(self): return f"<{self.kind}>"

def is_link(v): return isinstance(v, list) and len(v) == 2 and isinstance(v[1], int) and isinstance(v[0], str)

def type_of_input(spec):
    t = spec[0]
    return "COMBO" if isinstance(t, list) else t

def check_graph(label, graph):
    ids = set(graph)
    for nid, node in graph.items():
        cls = node["class_type"]
        if cls not in INFO:
            notes.append(f"{label}: '{cls}' not in the live schema snapshot (skipped)")
            continue
        info = INFO[cls]
        inputs = spec_inputs(info)
        given = node["inputs"]
        for k in given:
            if k not in inputs:
                problems.append(f"{label}: {cls} has no input named '{k}'")
        for k, (cat, s) in inputs.items():
            if cat == "required" and k not in given:
                problems.append(f"{label}: {cls} is missing REQUIRED input '{k}'")
        for k, v in given.items():
            if k not in inputs: continue
            cat, s = inputs[k]
            want = type_of_input(s)
            opts = s[1] if len(s) > 1 and isinstance(s[1], dict) else {}
            if is_link(v):
                src_id, slot = v
                if src_id in ids:
                    src_cls = graph[src_id]["class_type"]
                    if src_cls in INFO:
                        outs = INFO[src_cls]["output"]
                        if slot >= len(outs):
                            problems.append(f"{label}: {cls}.{k} <- {src_cls} output {slot} does not exist (has {len(outs)})")
                        else:
                            got = "COMBO" if isinstance(outs[slot], list) else outs[slot]
                            if not (got == want or "*" in (got, want) or "COMBO" in (got, want)
                                    or {got, want} <= {"INT", "FLOAT"}):
                                problems.append(f"{label}: {cls}.{k} expects {want} but {src_cls} output {slot} is {got}")
                    else:
                        pass
                else:
                    problems.append(f"{label}: {cls}.{k} links to unknown node {src_id}")
            elif isinstance(v, Sentinel):
                if not (v.kind == want or want == "*"):
                    problems.append(f"{label}: {cls}.{k} expects {want} but got placeholder {v.kind}")
            else:
                if want == "COMBO":
                    if v not in s[0]:
                        problems.append(f"{label}: {cls}.{k}={v!r} is not one of its options")
                elif want in ("INT", "FLOAT"):
                    if not isinstance(v, (int, float)) or isinstance(v, bool):
                        problems.append(f"{label}: {cls}.{k}={v!r} is not a number")
                    else:
                        if "min" in opts and v < opts["min"]: problems.append(f"{label}: {cls}.{k}={v} below min {opts['min']}")
                        if "max" in opts and v > opts["max"]: problems.append(f"{label}: {cls}.{k}={v} above max {opts['max']}")
                elif want == "BOOLEAN":
                    if not isinstance(v, bool): problems.append(f"{label}: {cls}.{k}={v!r} is not a boolean")
                elif want == "STRING":
                    if not isinstance(v, str): problems.append(f"{label}: {cls}.{k}={v!r} is not a string")
                elif want in ("MODEL", "CLIP", "VAE", "IMAGE", "MASK", "LATENT", "CONDITIONING", "LC_PIPE"):
                    problems.append(f"{label}: {cls}.{k} expects {want} but got literal {v!r}")

# ---- run every node ----------------------------------------------------------------------------------
from comfy_api.latest import io  # noqa: E402

def placeholder(inp):
    t = getattr(inp, "io_type", None)
    if t in ("IMAGE", "MASK", "LATENT", "LC_PIPE", "MODEL", "CLIP", "VAE", "CONDITIONING"):
        return Sentinel(t)
    default = getattr(inp, "default", None)
    if t == "COMBO":
        return default if default is not None else inp.options[0]
    if default is not None: return default
    if t == "STRING": return ""
    if t == "BOOLEAN": return False
    return 0

count = 0
V1_ORDER = {}
for node_cls in pkg.NODES:
    nid = node_cls.__name__
    try:
        schema = node_cls.define_schema()
    except Exception as e:
        problems.append(f"{nid}: define_schema() failed: {type(e).__name__}: {e}"); continue
    try:
        schema.validate()
        info_v1 = node_cls.GET_NODE_INFO_V1()
        order = list(info_v1["input"].get("required", {})) + list(info_v1["input"].get("optional", {}))
        V1_ORDER[nid] = {"input": info_v1["input"], "output": list(info_v1.get("output", [])), "output_name": list(info_v1.get("output_name", [])), "display_name": info_v1.get("display_name", nid)}
    except Exception as e:
        problems.append(f"{nid}: schema.validate/GET_NODE_INFO_V1 failed: {type(e).__name__}: {e}"); continue
    names = [i.id for i in schema.inputs]
    if len(names) != len(set(names)):
        problems.append(f"{nid}: duplicate input names")
    for opt_in in (False, True):   # once with only required inputs, once with optionals supplied
        kwargs = {}
        for inp in schema.inputs:
            optional = getattr(inp, "optional", False)
            if optional and not opt_in: continue
            kwargs[inp.id] = placeholder(inp)
        label = f"{nid}[{'all inputs' if opt_in else 'required only'}]"
        try:
            result = node_cls.execute(**kwargs)
        except Exception as e:
            if "local" in str(e).lower() and "model" in str(e).lower():
                notes.append(f"{label}: stops with a clear 'needs a local model' message (expected without that model)")
            else:
                problems.append(f"{label}: execute() raised {type(e).__name__}: {e}")
            continue
        expand = getattr(result, "expand", None)
        if expand is None:
            notes.append(f"{label}: no expansion"); continue
        check_graph(label, expand)
        n_out = len(schema.outputs)
        outs = list(result.result) if hasattr(result, "result") else []
        if len(outs) != n_out:
            problems.append(f"{label}: returns {len(outs)} outputs but the schema declares {n_out}")
        count += 1

print(f"checked {count} expansions across {len(pkg.NODES)} nodes")
for n in sorted(set(notes)): print("  note:", n)
if problems:
    print(f"\n{len(problems)} PROBLEM(S):")
    for p in dict.fromkeys(problems): print("  x", p)
    sys.exit(1)
print("OK: all APEX graph expansions match the live Lonecatone schemas")

json.dump(V1_ORDER, open(Path(__file__).parent / "apex_v1_schema.json", "w"), indent=1, default=str)
