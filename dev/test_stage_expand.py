"""Graph snapshots for the fix stages and the upscale stage, and the pipe slot map.

No ComfyUI, no torch, no GPU: a small fake of `comfy_api.latest.io` records each schema, and a recording
GraphBuilder records the graph a node expands into. A changed argument name, a moved output slot or an
inserted input fails here instead of in a real run.
"""
import importlib
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXTERNAL = "<wired from outside>"


# ------------------------------------------------------------------------------------------
# fake comfy_api.latest.io: records inputs and outputs instead of building a real schema
# ------------------------------------------------------------------------------------------
class Port:
    def __init__(self, id, **kw):
        self.id, self.kw = id, kw

    @property
    def optional(self):
        return bool(self.kw.get("optional"))

    def __repr__(self):
        return self.id


class PortType:
    def __init__(self, name):
        self.name = name

    def Input(self, id, **kw):
        return Port(id, **kw)

    def Output(self, id, **kw):
        return Port(id, **kw)


class Schema:
    def __init__(self, **kw):
        self.__dict__.update(kw)


class NodeOutput:
    def __init__(self, *args, **kw):
        self.result = args
        self.expand = kw.get("expand")
        self.ui = kw.get("ui") or {}


class ComfyNode:
    pass


def _install_fakes():
    io = types.ModuleType("comfy_api.latest.io")
    io.Image, io.Mask, io.String, io.Float, io.Int = (PortType(n) for n in ("IMAGE", "MASK", "STRING", "FLOAT", "INT"))
    io.Boolean, io.Combo = PortType("BOOLEAN"), PortType("COMBO")
    io.Custom = lambda name: PortType(name)
    io.Hidden = types.SimpleNamespace(extra_pnginfo="extra_pnginfo")
    io.Schema, io.NodeOutput, io.ComfyNode = Schema, NodeOutput, ComfyNode
    latest = types.ModuleType("comfy_api.latest")
    latest.io = io
    api = types.ModuleType("comfy_api")
    api.latest = latest
    sys.modules.update({"comfy_api": api, "comfy_api.latest": latest, "comfy_api.latest.io": io})

    # ---- recording graph builder --------------------------------------------------------
    class Link:
        def __init__(self, node, slot):
            self.node, self.slot = node, slot

        def __repr__(self):
            return f"@{self.node.gid}:{self.slot}"

    class GNode:
        def __init__(self, gid, class_type, inputs):
            self.gid, self.class_type, self.inputs = gid, class_type, inputs

        def out(self, slot):
            return Link(self, slot)

    class GraphBuilder:
        def __init__(self):
            self.nodes = []

        def node(self, class_type, **inputs):
            created = GNode(f"n{len(self.nodes)}", class_type, inputs)
            self.nodes.append(created)
            return created

        def finalize(self):
            return self.nodes

    gu = types.ModuleType("comfy_execution.graph_utils")
    gu.GraphBuilder = GraphBuilder
    ce = types.ModuleType("comfy_execution")
    ce.graph_utils = gu
    sys.modules.update({"comfy_execution": ce, "comfy_execution.graph_utils": gu})

    # ---- upstream nodes: the inputs and outputs APEX reads ------------------------------
    # (slot names copied from LC123 1.58.1, lc_pipe_io.py: SLOT_ORDER + "pipe" + "protect_mask")
    global PIPE_SLOTS
    PIPE_SLOTS = ["model_1", "clip_1", "vae_1", "model_2", "clip_2", "vae_2", "image", "mask", "width", "height",
                  "latent", "batch", "positive_prompt", "positive", "negative_prompt", "negative", "seed",
                  "total_steps", "cfg_1", "denoise", "step_swap", "cfg_2", "sampler_name", "scheduler",
                  "detailer_steps"]
    pipe_out_names = ("pipe",) + tuple(PIPE_SLOTS) + ("protect_mask",)
    sam3 = ["sam3.1_multiplex_fp16.safetensors (SAM 3.1, SAM License, hosted by Comfy-Org)"]
    upstream = {
        "LCPipeOut": ({"required": {"pipe": ("LC_PIPE",)}}, pipe_out_names),
        "LCPipeEdit": ({"optional": {"pipe": ("LC_PIPE",), "seed": ("INT",), "detailer_steps": ("INT",)}}, ("pipe",)),
        "LCSmartInpaintPipe": ({"required": {"pipe": ("LC_PIPE",), "image": ("IMAGE",), "prompt": ("STRING",),
                                            "sam3_model": (sam3, {}), "threshold": ("FLOAT",)}}, ("pipe", "image", "mask")),
        "LCPromptToConditioning": ({"required": {"clip": ("CLIP",), "string": ("STRING",)}}, ("conditioning",)),
        "LCBatchImageComparer": ({"required": {"image_a": ("IMAGE",), "image_b": ("IMAGE",)}}, ("image",)),
        "LCVOSRUpscalePipe": ({"required": {"pipe": ("LC_PIPE",), "image": ("IMAGE",),
                                           "upscale_by": (["1.5x", "2x", "3x", "4x"], {}),
                                           "seed": ("INT",), "color_alignment": (["wavelet", "none"], {}),
                                           "tile_size": ("INT",), "vae_tile_size": ("INT",)}},
                              ("pipe", "image", "mask")),
    }

    def fake_upstream(required, optional=None):
        spec = {"required": dict(required or {}), "optional": dict(optional or {})}
        return type("Fake", (), {"INPUT_TYPES": classmethod(lambda cls: spec)})

    nodes = types.ModuleType("nodes")
    nodes.NODE_CLASS_MAPPINGS = {}
    for name, (spec, names) in upstream.items():
        cls = fake_upstream(spec.get("required"), spec.get("optional"))
        cls.RETURN_NAMES = names
        nodes.NODE_CLASS_MAPPINGS[name] = cls
    sys.modules["nodes"] = nodes

    fp = types.ModuleType("folder_paths")
    fp.get_filename_list = lambda category: [] if category == "loras" else (["a.safetensors"] if category == "upscale_models" else [])
    sys.modules["folder_paths"] = fp

    comfy = types.ModuleType("comfy")
    comfy.samplers = types.SimpleNamespace(KSampler=types.SimpleNamespace(SAMPLERS=["euler"], SCHEDULERS=["simple"]))
    sys.modules.setdefault("comfy", comfy)


_install_fakes()
pkg = types.ModuleType("apexpkg")
pkg.__path__ = [str(ROOT)]
sys.modules["apexpkg"] = pkg
stages = importlib.import_module("apexpkg.stages")
upscale = importlib.import_module("apexpkg.upscale")
common = importlib.import_module("apexpkg.common")


# ------------------------------------------------------------------------------------------
# helpers
# ------------------------------------------------------------------------------------------
def snapshot(nodes):
    return [{"class_type": n.class_type,
             "inputs": {k: (repr(v) if hasattr(v, "node") else v) for k, v in n.inputs.items()}}
            for n in nodes]


def fix_out(node_id="ApexFaceFix", **overrides):
    preset = dict(target="Face", area_prompt="", sam3_model="sam3.1_multiplex_fp16.safetensors", threshold=0.5,
                  grow=4.0, feather=12.0, blend=0.95, padding=120, inpaint_resolution=1024, denoise=0.15,
                  cfg=1.0, tone_match=True, seed=1, steps=0)
    preset.update(overrides)
    return stages._expand(EXTERNAL, None, preset["target"], preset["area_prompt"], preset["sam3_model"],
                          preset["threshold"], preset["grow"], preset["feather"], preset["blend"],
                          preset["padding"], preset["inpaint_resolution"], preset["denoise"], preset["cfg"],
                          preset["tone_match"], preset["seed"], preset["steps"], node_id)


def fix(node_id="ApexFaceFix", **overrides):
    return snapshot(fix_out(node_id, **overrides).expand)


# ------------------------------------------------------------------------------------------
# the pipe slot map (a saved wire points at a slot number, so these may never move)
# ------------------------------------------------------------------------------------------
def test_pipe_slots_match_the_upstream_names():
    names = ["pipe"] + PIPE_SLOTS + ["protect_mask"]
    assert names[common.PO_MODEL] == "model_1"
    assert names[common.PO_CLIP] == "clip_1"
    assert names[common.PO_VAE] == "vae_1"
    assert names[common.PO_IMAGE] == "image"
    assert names[common.PO_SEED] == "seed"
    assert names[common.PO_DETAILER_STEPS] == "detailer_steps"


# ------------------------------------------------------------------------------------------
# fix stages
# ------------------------------------------------------------------------------------------
def test_face_fix_graph():
    graph = fix()
    assert [n["class_type"] for n in graph] == ["LCPipeOut", "LCPipeOut", "LCPipeEdit", "LCSmartInpaintPipe",
                                               "LCPipeEdit", "LCBatchImageComparer"], graph
    unpacked, before, staged, fixed, restore, compared = graph
    assert unpacked["inputs"] == {"pipe": EXTERNAL}
    assert before["inputs"] == {"pipe": EXTERNAL}
    assert staged["inputs"] == {"pipe": EXTERNAL, "seed": 1}
    assert list(fixed["inputs"]) == ["pipe", "image", "prompt", "sam3_model", "threshold", "grow", "feather", "blend",
                                    "padding", "inpaint_resolution", "denoise", "tone_match", "cfg"], fixed["inputs"]
    assert fixed["inputs"]["prompt"] == "Face"
    assert (fixed["inputs"]["padding"], fixed["inputs"]["denoise"], fixed["inputs"]["feather"],
            fixed["inputs"]["blend"]) == (120, 0.15, 12.0, 0.95)
    assert fixed["inputs"]["pipe"] == "@n2:0" and fixed["inputs"]["image"] == "@n1:7"
    assert restore["inputs"] == {"pipe": "@n3:0", "seed": "@n0:17"}
    assert compared["inputs"] == {"image_a": "@n3:1", "image_b": "@n1:7"}


def test_each_stage_keeps_its_own_defaults():
    for node_id, padding, denoise, blend, target in (("ApexEyeFix", 64, 0.15, 0.95, "Eyes"),
                                                    ("ApexHandFix", 64, 0.3, 0.9, "Hands"),
                                                    ("ApexDetailer", 64, 0.25, 0.9, "Hair")):
        preset = stages.PRESETS[node_id]
        graph = fix(node_id, target=preset["target"], padding=preset["padding"], denoise=preset["denoise"],
                    blend=preset["blend"])
        called = graph[3]["inputs"]
        assert (called["prompt"], called["padding"], called["denoise"], called["blend"]) == (target, padding, denoise, blend), called
        assert [n["class_type"] for n in graph] == ["LCPipeOut", "LCPipeOut", "LCPipeEdit", "LCSmartInpaintPipe",
                                                    "LCPipeEdit", "LCBatchImageComparer"]


def test_steps_add_a_detailer_steps_edit_and_restore():
    graph = fix(steps=8)
    assert graph[2]["inputs"] == {"pipe": EXTERNAL, "seed": 1, "detailer_steps": 8}
    assert graph[4]["inputs"] == {"pipe": "@n3:0", "seed": "@n0:17", "detailer_steps": "@n0:25"}


def test_area_prompt_adds_a_conditioning_node():
    graph = fix(area_prompt="natural skin texture")
    assert graph[3]["class_type"] == "LCPromptToConditioning"
    assert graph[3]["inputs"] == {"clip": "@n0:2", "string": "natural skin texture"}
    assert graph[4]["inputs"]["inpaint_positive"] == "@n3:0"


# ------------------------------------------------------------------------------------------
# upscale
# ------------------------------------------------------------------------------------------
def test_upscale_graph():
    out = upscale.ApexUpscale.execute(EXTERNAL, "2x", 42, "wavelet", 512, 512)
    graph = snapshot(out.expand)
    assert [n["class_type"] for n in graph] == ["LCPipeOut", "LCVOSRUpscalePipe", "LCBatchImageComparer"], graph
    assert graph[1]["inputs"] == {"pipe": EXTERNAL, "image": "@n0:7", "upscale_by": "2x", "seed": 42,
                                  "color_alignment": "wavelet", "tile_size": 512, "vae_tile_size": 512}
    assert graph[2]["inputs"] == {"image_a": "@n1:1", "image_b": "@n0:7"}
    assert len(out.result) == 3


def test_upscale_with_a_wired_image_skips_the_pipe_read():
    out = upscale.ApexUpscale.execute(EXTERNAL, "2x", 42, "wavelet", 512, 512, image="<wired image>")
    graph = snapshot(out.expand)
    assert [n["class_type"] for n in graph] == ["LCVOSRUpscalePipe", "LCBatchImageComparer"], graph
    assert graph[0]["inputs"]["image"] == "<wired image>"


# ------------------------------------------------------------------------------------------
# what a stage ran with (ADR-004): a list, because execution.py flattens the ui dict values
# ------------------------------------------------------------------------------------------
def test_info_line_names_the_fields_and_drops_empty_ones():
    assert common.info_line("Upscale", model="LC VOSR2", scale="") == "Upscale · model LC VOSR2"
    assert common.info_line("Upscale") == "Upscale"


def test_face_fix_reports_the_sam3_file_and_its_values():
    ui = fix_out().ui
    assert isinstance(ui.get("apex_info"), list), ui          # a bare string would arrive as single characters
    assert ui["apex_info"][0] == "Face Fix · target Face · sam3 sam3.1_multiplex_fp16.safetensors · denoise 0.15", ui


def test_upscale_reports_the_model_and_the_scale():
    ui = upscale.ApexUpscale.execute(EXTERNAL, "2x", 42, "wavelet", 512, 512).ui
    assert ui["apex_info"][0] == "Upscale · model LC VOSR2 · scale 2x · color wavelet", ui


# ------------------------------------------------------------------------------------------
# inputs are append-only: a saved workflow stores widget values by position
# ------------------------------------------------------------------------------------------
# The 3.2.7 baseline, frozen. A new input may only be added AFTER these; anything that moves, renames or
# inserts here silently shifts every value in a workflow saved before the change.
FIX_INPUTS = ["pipe", "image", "target", "area_prompt", "sam3_model", "threshold", "grow", "feather", "blend",
              "padding", "inpaint_resolution", "denoise", "cfg", "tone_match", "seed", "steps"]
EXPECTED_INPUTS = {
    "ApexFaceFix": FIX_INPUTS,
    "ApexEyeFix": FIX_INPUTS,
    "ApexHandFix": FIX_INPUTS,
    "ApexDetailer": FIX_INPUTS,
    "ApexUpscale": ["pipe", "image", "upscale_by", "seed", "color_alignment", "tile_size", "vae_tile_size"],
}


def test_input_order_is_append_only():
    for node_id, expected in EXPECTED_INPUTS.items():
        schema = getattr(upscale, node_id, None) or getattr(stages, node_id, None)
        if schema is None:
            schema = stages._make(node_id)
        got = [port.id for port in schema.define_schema().inputs]
        assert got[:len(expected)] == expected, f"{node_id}: existing inputs moved or renamed\n  want prefix {expected}\n  got {got}"


TESTS = [
    test_pipe_slots_match_the_upstream_names,
    test_info_line_names_the_fields_and_drops_empty_ones,
    test_face_fix_reports_the_sam3_file_and_its_values,
    test_upscale_reports_the_model_and_the_scale,
    test_face_fix_graph,
    test_each_stage_keeps_its_own_defaults,
    test_steps_add_a_detailer_steps_edit_and_restore,
    test_area_prompt_adds_a_conditioning_node,
    test_upscale_graph,
    test_upscale_with_a_wired_image_skips_the_pipe_read,
    test_input_order_is_append_only,
]

if __name__ == "__main__":
    if "--dump" in sys.argv:
        for name in ("ApexFaceFix", "ApexEyeFix", "ApexHandFix", "ApexDetailer"):
            print(name, [p.id for p in getattr(stages, name).define_schema().inputs])
        print("ApexUpscale", [p.id for p in upscale.ApexUpscale.define_schema().inputs])
    else:
        for test in TESTS:
            test()
            print(f"  ok  {test.__name__}")
        print("stage expand: graphs and input order match the 3.2.7 baseline")
