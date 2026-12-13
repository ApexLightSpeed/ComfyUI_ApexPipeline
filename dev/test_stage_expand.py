"""Graph snapshots for the fix stages and the upscale stage, and the pipe slot map.

No ComfyUI, no torch, no GPU: a small fake of `comfy_api.latest.io` records each schema, and a recording
GraphBuilder records the graph a node expands into. A changed argument name, a moved output slot or an
inserted input fails here instead of in a real run.
"""
import contextlib
import importlib
import json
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


PERSON_MASK_REQUIRED = {
    "image": ("IMAGE",), "engine": (["segformer", "mediapipe"], {"default": "segformer"}),
    "segformer_model": ([], {}), "face": ("BOOLEAN", {"default": True}), "hair": ("BOOLEAN", {"default": False}),
    "body": ("BOOLEAN", {"default": False}), "clothes": ("BOOLEAN", {"default": False}),
    "accessories": ("BOOLEAN", {"default": False}), "background": ("BOOLEAN", {"default": False}),
    "confidence": ("FLOAT", {"default": 0.4}), "refine": (["vitmatte", "guided_filter", "none"], {"default": "vitmatte"}),
    "vitmatte_model": ([], {}), "edge_erode": ("FLOAT", {"default": 10.0}),
    "edge_dilate": ("FLOAT", {"default": 10.0}), "black_point": ("FLOAT", {"default": 0.01}),
    "white_point": ("FLOAT", {"default": 0.99}), "max_megapixels": ("FLOAT", {"default": 2.0}),
    "remove_features": ("BOOLEAN", {"default": False}),
}


def person_mask_cls(downloads: bool):
    """LCPersonMask with either only download entries (cannot run offline) or local model files."""
    seg = ["⬇ Download: segformer_b2_clothes"] if downloads else ["segformer_b2_clothes (local)"]
    vit = ["⬇ Download: vitmatte"] if downloads else ["vitmatte (local)"]
    required = {k: v for k, v in PERSON_MASK_REQUIRED.items()}
    required["segformer_model"] = (seg, {})
    required["vitmatte_model"] = (vit, {})
    return type("LCPersonMask", (), {"INPUT_TYPES": classmethod(lambda cls: {"required": required})})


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
        "LCSaveImageMetadata": ({"required": {"pipe": ("LC_PIPE",)}}, ("metadata",)),
        "LCSaveImage": ({"required": {"images": ("IMAGE",), "filename": ("STRING",), "path": ("STRING",),
                                 "format": (["png", "jpeg", "webp"], {}), "quality": ("INT",),
                                 "embed_workflow": ("BOOLEAN",), "embed_civitai": ("BOOLEAN",),
                                 "hash_resources": ("BOOLEAN",)},
                          "optional": {"metadata": ("*",)}}, ("image", "saved_as")),
        "LCVOSRUpscalePipe": ({"required": {"pipe": ("LC_PIPE",), "image": ("IMAGE",),
                                           "upscale_by": (["1.5x", "2x", "3x", "4x"], {}),
                                           "seed": ("INT",), "color_alignment": (["wavelet", "none"], {}),
                                           "tile_size": ("INT",), "vae_tile_size": ("INT",)}},
                              ("pipe", "image", "mask")),
        # core ComfyUI nodes the model upscale and the refine pass use
        "UpscaleModelLoader": ({"required": {"model_name": (["RealESRGAN_x4plus_anime_6B.pth"], {})}}, ("UPSCALE_MODEL",)),
        "ImageUpscaleWithModel": ({"required": {"upscale_model": ("UPSCALE_MODEL",), "image": ("IMAGE",)}}, ("IMAGE",)),
        "VAEEncode": ({"required": {"pixels": ("IMAGE",), "vae": ("VAE",)}}, ("LATENT",)),
        "VAEDecode": ({"required": {"samples": ("LATENT",), "vae": ("VAE",)}}, ("IMAGE",)),
        "KSampler": ({"required": {"model": ("MODEL",), "positive": ("CONDITIONING",), "negative": ("CONDITIONING",),
                                  "latent_image": ("LATENT",), "seed": ("INT",), "steps": ("INT",), "cfg": ("FLOAT",),
                                  "sampler_name": (["euler"], {}), "scheduler": (["simple"], {}),
                                  "denoise": ("FLOAT",)}}, ("LATENT",)),
        # the optional texture pass: one CNN model over the mask the stage found, at the same size
        "LCSkinUpscale": ({"required": {"image": ("IMAGE",), "upscale_model": ("UPSCALE_MODEL",),
                                       "mode": (["detail 1x", "scale"], {"default": "detail 1x"}),
                                       "blend": ("FLOAT", {"default": 0.75}),
                                       "mask_source": (["input", "chroma", "input+chroma"], {"default": "input+chroma"}),
                                       "mask_sensitivity": ("FLOAT", {"default": 0.55}),
                                       "mask_feather": ("FLOAT", {"default": 0.45}), "tile": ("INT", {"default": 512}),
                                       "overlap": ("INT", {"default": 32}),
                                       "transfer": (["detail band", "full paste"], {"default": "detail band"}),
                                       "softness": ("FLOAT", {"default": 0.5})},
                           "optional": {"mask": ("MASK",), "protect_mask": ("MASK",)}}, ("image", "skin_mask")),
        "LCKrea2AnyPaint": ({"required": {
            "model": ("MODEL",), "clip": ("CLIP",), "vae": ("VAE",), "image": ("IMAGE",), "mask": ("MASK",),
            "prompt": ("STRING",), "lora": (["Other/style_lora.safetensors",
                                             "Krea 2/Utilities/krea2_anypaint_rank32.safetensors"], {}),
            "lora_strength": ("FLOAT", {"default": 1.0}), "seed": ("INT", {"default": 0}),
            "steps": ("INT", {"default": 8}), "sampler_name": (["euler"], {"default": "euler"}),
            "scheduler": (["simple"], {"default": "simple"}), "crop_to_mask": ("BOOLEAN", {"default": True}),
            "padding": ("INT", {"default": 128}), "inpaint_resolution": ("INT", {"default": 1024}),
            "boundary_px": ("INT", {"default": 32}), "vlm_reference": ("BOOLEAN", {"default": True}),
            "composite": (["keep original", "raw"], {"default": "keep original"})}},
            ("IMAGE", "MASK")),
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

    # LCPersonMask: "⬇ Download" entries mean the model is fetched on first run, so it cannot run offline
    nodes.NODE_CLASS_MAPPINGS["LCPersonMask"] = person_mask_cls(downloads=False)
    nodes.NODE_CLASS_MAPPINGS["LCPersonMask"].RETURN_NAMES = ("cutout", "mask", "raw_mask")

    fp = types.ModuleType("folder_paths")
    # a real models/upscale_models folder holds this placeholder file next to the models
    fp.get_filename_list = lambda category: (["put_esrgan_and_other_upscale_models_here", "RealESRGAN_x4plus.pth",
                                             "RealESRGAN_x4plus_anime_6B.pth"] if category == "upscale_models" else
                                            ["Other/style_lora.safetensors",
                                             "Krea 2/Utilities/krea2_anypaint_rank32.safetensors"] if category == "loras" else [])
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
                  cfg=1.0, tone_match=True, seed=1, steps=0, mask=None, detector=None, keep_baseline=False,
                  texture_model=None, texture_blend=0.6)
    preset.update(overrides)
    return stages._expand(EXTERNAL, None, preset["target"], preset["area_prompt"], preset["sam3_model"],
                          preset["threshold"], preset["grow"], preset["feather"], preset["blend"],
                          preset["padding"], preset["inpaint_resolution"], preset["denoise"], preset["cfg"],
                          preset["tone_match"], preset["seed"], preset["steps"], node_id,
                          mask=preset["mask"], detector=preset["detector"], keep_baseline=preset["keep_baseline"],
                          texture_model=preset["texture_model"], texture_blend=preset["texture_blend"])


@contextlib.contextmanager
def mock_folder_files(loras):
    """Pretend these LoRA files are installed."""
    fp = sys.modules["folder_paths"]
    original = fp.get_filename_list
    fp.get_filename_list = lambda category: list(loras) if category == "loras" else original(category)
    try:
        yield
    finally:
        fp.get_filename_list = original


@contextlib.contextmanager
def person_mask_models(downloads):
    """Swap LCPersonMask for a copy whose models are either all downloads or all installed."""
    registry = sys.modules["nodes"].NODE_CLASS_MAPPINGS
    original = registry["LCPersonMask"]
    swapped = person_mask_cls(downloads=downloads)
    swapped.RETURN_NAMES = ("cutout", "mask", "raw_mask")
    registry["LCPersonMask"] = swapped
    try:
        yield
    finally:
        registry["LCPersonMask"] = original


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
    assert names[common.PO_POSITIVE] == "positive"
    assert names[common.PO_NEGATIVE] == "negative"
    assert names[common.PO_TOTAL_STEPS] == "total_steps"
    assert names[common.PO_CFG] == "cfg_1"
    assert names[common.PO_SAMPLER] == "sampler_name"
    assert names[common.PO_SCHEDULER] == "scheduler"
    assert names[common.PO_PROTECT_MASK] == "protect_mask"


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
# a chosen upscale model, and the optional refine pass (ADR-003)
# ------------------------------------------------------------------------------------------
MODEL = "RealESRGAN_x4plus_anime_6B.pth"


def upscale_of(**kw):
    return {n["class_type"]: n["inputs"] for n in snapshot(
        upscale.ApexUpscale.execute(EXTERNAL, "2x", 42, "wavelet", 512, 512, **kw).expand)}


def test_upscale_appends_its_inputs_and_hides_the_placeholder_file():
    inputs = upscale.ApexUpscale.define_schema().inputs
    assert [p.id for p in inputs][-3:] == ["upscale_model", "preserve", "refine_denoise"], [p.id for p in inputs]
    model = inputs[-3].kw
    assert model["default"] == upscale.SENTINEL
    assert model["options"] == [upscale.SENTINEL, "RealESRGAN_x4plus.pth", MODEL], model["options"]
    assert all(p.optional for p in inputs[-3:]), "new inputs must be optional so an old workflow still loads"


def test_model_file_options_drops_anything_that_is_not_a_model():
    got = common.model_file_options(["put_esrgan_and_other_upscale_models_here", "README.md", "a.pth", "b.safetensors"])
    assert got == ["a.pth", "b.safetensors"], got


def test_a_chosen_model_upscales_with_the_loader():
    graph = upscale_of(upscale_model=MODEL)
    assert "LCVOSRUpscalePipe" not in graph
    assert graph["UpscaleModelLoader"] == {"model_name": MODEL}
    assert graph["ImageUpscaleWithModel"] == {"upscale_model": "@n1:0", "image": "@n0:7"}
    assert graph["LCBatchImageComparer"] == {"image_a": "@n2:0", "image_b": "@n0:7"}


def test_a_chosen_model_puts_the_upscaled_picture_back_in_the_pipe():
    # A stage after Upscale reads the pipe, so the model path must edit it too. Otherwise the next stage would
    # work on the small picture the upscale replaced.
    out = upscale.ApexUpscale.execute(EXTERNAL, "2x", 42, "wavelet", 512, 512, upscale_model=MODEL)
    graph = snapshot(out.expand)
    assert [n["class_type"] for n in graph] == ["LCPipeOut", "UpscaleModelLoader", "ImageUpscaleWithModel",
                                               "LCPipeEdit", "LCBatchImageComparer"], graph
    assert graph[3]["inputs"] == {"pipe": EXTERNAL, "image": "@n2:0"}, graph[3]
    assert repr(out.result[0]) == "@n3:0", out.result


def test_refine_adds_one_sampler_fed_by_the_pipe():
    graph = upscale_of(upscale_model=MODEL, preserve="refine", refine_denoise=0.2)
    assert graph["VAEEncode"] == {"pixels": "@n2:0", "vae": "@n0:3"}
    assert graph["KSampler"] == {"model": "@n0:1", "positive": "@n0:14", "negative": "@n0:16",
                                "latent_image": "@n3:0", "seed": "@n0:17", "steps": "@n0:18", "cfg": "@n0:19",
                                "sampler_name": "@n0:23", "scheduler": "@n0:24", "denoise": 0.2}, graph["KSampler"]
    assert graph["VAEDecode"] == {"samples": "@n4:0", "vae": "@n0:3"}
    assert graph["LCBatchImageComparer"] == {"image_a": "@n5:0", "image_b": "@n0:7"}


def test_refine_with_zero_denoise_adds_no_pass_at_all():
    graph = upscale_of(upscale_model=MODEL, preserve="refine", refine_denoise=0.0)
    assert "KSampler" not in graph and "VAEEncode" not in graph, sorted(graph)


def js_string(relative, declaration):
    """The string a JS module assigns to one constant. \u2014 escapes are decoded, so it compares with Python."""
    text = (ROOT / relative).read_text(encoding="utf-8")
    line = next(l for l in text.splitlines() if l.startswith(declaration))
    raw = line.split("=", 1)[1].strip().rstrip(";").strip()
    return raw.strip('"').encode().decode("unicode_escape")


def test_the_js_sentinel_is_the_string_stages_py_treats_as_off():
    # web/core/models.js writes NO_MODEL into texture_model when a style has nothing to pick. stages.py must
    # read that exact string as "off"; if the two ever drift, the sentinel becomes a model file name and the run fails.
    assert js_string("web/core/models.js", "export const NO_MODEL") == stages.TEXTURE_NONE


def test_the_js_preserve_values_are_the_ones_upscale_py_reads():
    # The style writes this into the Preserve texture widget; one changed word and the refine pass never runs.
    assert js_string("web/core/style.js", "const PRESERVE_NONE") == upscale.PRESERVE_NONE


def test_the_chosen_model_is_reported_instead_of_lc_vosr2():
    ui = upscale.ApexUpscale.execute(EXTERNAL, "2x", 42, "wavelet", 512, 512, upscale_model=MODEL).ui
    assert ui["apex_info"][0] == "Upscale · model RealESRGAN_x4plus_anime_6B.pth", ui


# ------------------------------------------------------------------------------------------
# what a stage ran with (ADR-004): a list, because execution.py flattens the ui dict values
# ------------------------------------------------------------------------------------------
def test_info_line_names_the_fields_and_drops_empty_ones():
    assert common.info_line("Upscale", model="LC VOSR2", scale="") == "Upscale · model LC VOSR2"
    assert common.info_line("Upscale") == "Upscale"


def test_face_fix_reports_the_sam3_file_and_its_values():
    ui = fix_out().ui
    assert isinstance(ui.get("apex_info"), list), ui          # a bare string would arrive as single characters
    assert ui["apex_info"][0] == ("Face Fix · detector SAM 3 sam3.1_multiplex_fp16.safetensors · target Face · "
                                   "denoise 0.15"), ui


# ------------------------------------------------------------------------------------------
# T5: a wired mask, and a second region source that falls back loudly
# ------------------------------------------------------------------------------------------
ANYPAINT = "Krea 2/Utilities/krea2_anypaint_rank32.safetensors"


# ------------------------------------------------------------------------------------------
# T10: keep the picture from before a stage, for an A/B compare later
# ------------------------------------------------------------------------------------------
def test_no_baseline_save_unless_asked():
    classes = [n["class_type"] for n in snapshot(fix_out().expand)]
    assert "LCSaveImage" not in classes, classes


def test_keep_baseline_saves_the_before_picture():
    graph = snapshot(fix_out(keep_baseline=True).expand)
    classes = [n["class_type"] for n in graph]
    save = [n for n in graph if n["class_type"] == "LCSaveImage"]
    assert len(save) == 1, classes
    args = save[0]["inputs"]
    assert args["images"] == "@n1:7", args            # the picture as it was before the stage
    assert args["path"] == "APEX/ab" and args["filename"] == "ApexFaceFix_1", args
    assert args["embed_workflow"] is False and args["embed_civitai"] is False, args
    assert args["metadata"].startswith("@n"), args      # same metadata node APEX Save uses
    # the compare node still comes last, and the run record is unchanged
    assert classes[-1] == "LCBatchImageComparer", classes


def test_keep_baseline_works_on_the_mask_path():
    graph = snapshot(fix_out(keep_baseline=True, mask="<wired mask>").expand)
    save = [n for n in graph if n["class_type"] == "LCSaveImage"]
    assert len(save) == 1 and save[0]["inputs"]["images"] == "@n1:7", save
    assert [n["class_type"] for n in graph].count("LCPipeOut") == 2, graph


def test_keep_baseline_does_not_change_the_run_record():
    assert fix_out(keep_baseline=True).ui["apex_info"] == fix_out().ui["apex_info"]


def test_the_detector_always_offers_both_values():
    schema = stages.ApexFaceFix.define_schema()
    detector = [p for p in schema.inputs if p.id == "detector"][0]
    assert detector.kw["options"] == list(common.DETECTORS), detector.kw      # a saved value must stay valid
    assert detector.kw["default"] == common.DETECTOR_SAM3


def test_a_wired_mask_uses_anypaint_and_needs_no_sam3_model():
    out = fix_out(mask="<wired mask>", sam3_model="UNAVAILABLE · no local model")
    graph = snapshot(out.expand)
    assert [n["class_type"] for n in graph] == ["LCPipeOut", "LCPipeOut", "LCKrea2AnyPaint", "LCPipeEdit",
                                               "LCBatchImageComparer"], graph
    assert graph[2]["inputs"] == {"model": "@n0:1", "clip": "@n0:2", "vae": "@n0:3", "image": "@n1:7",
                                  "mask": "<wired mask>", "prompt": "@n0:12", "lora": ANYPAINT,
                                  "lora_strength": 1.0, "seed": 1, "steps": 8, "sampler_name": "@n0:23",
                                  "scheduler": "@n0:24", "crop_to_mask": True, "padding": 120,
                                  "inpaint_resolution": 1024, "boundary_px": 32, "vlm_reference": True,
                                  "composite": "keep original"}, graph[2]["inputs"]
    assert graph[3]["inputs"] == {"pipe": EXTERNAL, "image": "@n2:0"}
    assert graph[4]["inputs"] == {"image_a": "@n2:0", "image_b": "@n1:7"}
    line = out.ui["apex_info"][0]
    assert line == (f"Face Fix · detector wired mask · AnyPaint {ANYPAINT.split('/')[-1]} · target Face"), line


def test_an_area_prompt_becomes_the_paint_prompt():
    graph = snapshot(fix_out(mask="<wired mask>", area_prompt="natural skin texture").expand)
    assert graph[2]["inputs"]["prompt"] == "natural skin texture"


def test_the_mask_path_resolves_the_lora_by_file_name_not_folder():
    with mock_folder_files(["Other/style_lora.safetensors", "some/folder/my_AnyPaint_v2.safetensors"]):
        assert common.anypaint_lora() == "some/folder/my_AnyPaint_v2.safetensors"


def test_a_missing_anypaint_lora_stops_before_the_graph():
    with mock_folder_files(["Other/style_lora.safetensors"]):
        try:
            fix_out(mask="<wired mask>")
        except RuntimeError as error:
            message = str(error)
        else:
            raise AssertionError("the mask path must stop when no AnyPaint LoRA is installed")
    assert "anypaint" in message.lower() and "loras" in message.lower(), message


def test_person_mask_unavailable_takes_the_sam3_path_and_says_so():
    with person_mask_models(downloads=True):
        out = fix_out(detector=common.DETECTOR_PERSON)
    graph = snapshot(out.expand)
    assert [n["class_type"] for n in graph] == ["LCPipeOut", "LCPipeOut", "LCPipeEdit", "LCSmartInpaintPipe",
                                               "LCPipeEdit", "LCBatchImageComparer"], graph
    line = out.ui["apex_info"][0]
    assert line.startswith("Face Fix · detector Person mask · face unavailable"), line
    assert "used SAM 3 sam3.1_multiplex_fp16.safetensors" in line, line


def test_person_mask_available_boxes_the_face_and_paints_through_it():
    with person_mask_models(downloads=False):
        out = fix_out(detector=common.DETECTOR_PERSON)
    graph = snapshot(out.expand)
    assert [n["class_type"] for n in graph] == ["LCPipeOut", "LCPipeOut", "LCPersonMask", "LCKrea2AnyPaint",
                                               "LCPipeEdit", "LCBatchImageComparer"], graph
    person = graph[2]["inputs"]
    assert person["image"] == "@n1:7" and person["face"] is True and person["engine"] == "segformer", person
    assert person["segformer_model"] == "segformer_b2_clothes (local)" and person["vitmatte_model"] == "vitmatte (local)"
    assert graph[3]["inputs"]["mask"] == "@n2:1"
    assert out.ui["apex_info"][0].startswith("Face Fix · detector person mask (face) · AnyPaint"), out.ui


# ------------------------------------------------------------------------------------------
# the optional texture pass (3.4): detail from a CNN model, over the mask the stage found
# ------------------------------------------------------------------------------------------
def test_texture_is_off_by_default():
    classes = [n["class_type"] for n in snapshot(fix_out().expand)]
    assert "LCSkinUpscale" not in classes and "UpscaleModelLoader" not in classes, classes


def test_texture_adds_the_skin_upscale_pass_after_the_redraw():
    graph = snapshot(fix_out(texture_model=MODEL, texture_blend=0.4).expand)
    classes = [n["class_type"] for n in graph]
    assert classes == ["LCPipeOut", "LCPipeOut", "LCPipeEdit", "LCSmartInpaintPipe", "LCPipeEdit",
                       "UpscaleModelLoader", "LCSkinUpscale", "LCPipeEdit", "LCBatchImageComparer"], classes
    loader, tex, edit, compared = graph[5], graph[6], graph[7], graph[8]
    assert loader["inputs"] == {"model_name": MODEL}, loader
    assert tex["inputs"] == {"image": "@n3:1", "upscale_model": "@n5:0", "mode": "detail 1x", "blend": 0.4,
                             "mask_source": "input", "mask": "@n3:2", "mask_sensitivity": 0.55,
                             "mask_feather": 0.45, "tile": 512, "overlap": 32, "transfer": "detail band",
                             "softness": 0.5}, tex["inputs"]
    assert edit["inputs"] == {"pipe": "@n4:0", "image": "@n6:0"}, edit          # the pipe carries the textured picture
    assert compared["inputs"] == {"image_a": "@n6:0", "image_b": "@n1:7"}, compared


def test_texture_works_on_the_mask_path():
    graph = snapshot(fix_out(mask="<wired mask>", texture_model=MODEL).expand)
    assert [n["class_type"] for n in graph] == ["LCPipeOut", "LCPipeOut", "LCKrea2AnyPaint", "LCPipeEdit",
                                                "UpscaleModelLoader", "LCSkinUpscale", "LCPipeEdit",
                                                "LCBatchImageComparer"], graph
    assert graph[5]["inputs"]["image"] == "@n2:0" and graph[5]["inputs"]["mask"] == "@n2:1", graph[5]["inputs"]
    assert graph[6]["inputs"] == {"pipe": "@n3:0", "image": "@n5:0"}, graph[6]


def test_texture_is_reported_only_when_it_runs():
    assert "texture" not in fix_out().ui["apex_info"][0]
    line = fix_out(texture_model=MODEL, texture_blend=0.4).ui["apex_info"][0]
    assert line.endswith(f"texture {MODEL} \u00b7 blend 0.4"), line


def test_texture_can_be_switched_off_with_the_sentinel():
    classes = [n["class_type"] for n in snapshot(fix_out(texture_model=stages.TEXTURE_NONE).expand)]
    assert "LCSkinUpscale" not in classes, classes


def test_a_missing_skin_upscale_node_stops_with_one_error():
    registry = sys.modules["nodes"].NODE_CLASS_MAPPINGS
    saved = registry.pop("LCSkinUpscale")
    try:
        try:
            fix_out(texture_model=MODEL)
        except RuntimeError as error:
            message = str(error)
        else:
            raise AssertionError("the texture pass must stop when LC Skin Upscale is not installed")
    finally:
        registry["LCSkinUpscale"] = saved
    assert "LCSkinUpscale" in message, message


def test_the_fix_cards_append_the_texture_inputs():
    inputs = stages.ApexFaceFix.define_schema().inputs
    assert [p.id for p in inputs][-2:] == ["texture_model", "texture_blend"], [p.id for p in inputs]
    model = inputs[-2].kw
    assert model["default"] == stages.TEXTURE_NONE, model
    assert model["options"] == [stages.TEXTURE_NONE, "RealESRGAN_x4plus.pth", MODEL], model["options"]
    assert all(p.optional for p in inputs[-2:]), "new inputs must be optional so an old workflow still loads"


def test_texture_does_not_change_the_path_or_the_region_source():
    with person_mask_models(downloads=False):
        out = fix_out(detector=common.DETECTOR_PERSON, texture_model=MODEL)
    assert "LCKrea2AnyPaint" in [n["class_type"] for n in snapshot(out.expand)]
    assert out.ui["apex_info"][0].startswith("Face Fix · detector person mask (face)"), out.ui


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


def test_the_card_fixture_matches_the_live_inputs():
    """The harness and build_workflows.py render from dev/apex_v1_schema.json, so it may not drift from the real
    schema. The v1 layout lists required inputs first, then optional ones, each in schema order."""
    fixture = json.loads((ROOT / "dev/apex_v1_schema.json").read_text(encoding="utf-8"))
    classes = {name: upscale.ApexUpscale for name in ("ApexUpscale",)}
    classes.update({name: getattr(stages, name) for name in ("ApexFaceFix", "ApexEyeFix", "ApexHandFix", "ApexDetailer")})
    for node_id, cls in classes.items():
        ports = list(cls.define_schema().inputs)
        want = [p.id for p in ports if not p.optional] + [p.id for p in ports if p.optional]
        entry = fixture[node_id]["input"]
        assert list(entry.get("required", {})) + list(entry.get("optional", {})) == want, node_id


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
    test_the_detector_always_offers_both_values,
    test_no_baseline_save_unless_asked,
    test_keep_baseline_saves_the_before_picture,
    test_keep_baseline_works_on_the_mask_path,
    test_keep_baseline_does_not_change_the_run_record,
    test_a_wired_mask_uses_anypaint_and_needs_no_sam3_model,
    test_an_area_prompt_becomes_the_paint_prompt,
    test_the_mask_path_resolves_the_lora_by_file_name_not_folder,
    test_a_missing_anypaint_lora_stops_before_the_graph,
    test_person_mask_unavailable_takes_the_sam3_path_and_says_so,
    test_person_mask_available_boxes_the_face_and_paints_through_it,
    test_texture_is_off_by_default,
    test_texture_adds_the_skin_upscale_pass_after_the_redraw,
    test_texture_works_on_the_mask_path,
    test_texture_is_reported_only_when_it_runs,
    test_texture_can_be_switched_off_with_the_sentinel,
    test_a_missing_skin_upscale_node_stops_with_one_error,
    test_the_fix_cards_append_the_texture_inputs,
    test_texture_does_not_change_the_path_or_the_region_source,
    test_upscale_appends_its_inputs_and_hides_the_placeholder_file,
    test_model_file_options_drops_anything_that_is_not_a_model,
    test_a_chosen_model_upscales_with_the_loader,
    test_a_chosen_model_puts_the_upscaled_picture_back_in_the_pipe,
    test_refine_adds_one_sampler_fed_by_the_pipe,
    test_refine_with_zero_denoise_adds_no_pass_at_all,
    test_the_chosen_model_is_reported_instead_of_lc_vosr2,
    test_the_js_sentinel_is_the_string_stages_py_treats_as_off,
    test_the_js_preserve_values_are_the_ones_upscale_py_reads,
    test_the_card_fixture_matches_the_live_inputs,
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
