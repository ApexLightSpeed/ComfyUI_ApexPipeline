"""Shared helpers for APEX stage nodes.

Design rule: APEX never re-implements a Lonecatone node. Every APEX node expands (ComfyUI
`NodeOutput(expand=...)`) into calls to the *registered* upstream classes, wired the way his own
reference workflows wire them. This file only holds schema helpers and a few wiring helpers.
"""

from __future__ import annotations

from comfy_api.latest import io

PIPE = io.Custom("LC_PIPE")

# Output slots of LCPipeOut. Index 0 is the pipe itself, then LC123's SLOT_ORDER (lc_pipe_io.py), then
# protect_mask last. A saved wire stores the slot number, so these may never be renumbered.
PO_MODEL, PO_CLIP, PO_VAE, PO_IMAGE = 1, 2, 3, 7
PO_POSITIVE_PROMPT, PO_POSITIVE, PO_NEGATIVE = 12, 14, 16
PO_SEED, PO_TOTAL_STEPS, PO_CFG = 17, 18, 19
PO_SAMPLER, PO_SCHEDULER, PO_DETAILER_STEPS = 23, 24, 25
PO_PROTECT_MASK = 26

MODEL_SUFFIXES = (".safetensors", ".pth", ".pt", ".ckpt", ".onnx", ".bin", ".sft")

# Where a fix stage looks for its target. Both values stay in the list on every machine, so a workflow saved with
# either one still validates and loads; one that cannot run falls back to the other and says so.
DETECTOR_SAM3 = "SAM 3 · words (today)"
DETECTOR_PERSON = "Person mask · face"
DETECTORS = (DETECTOR_SAM3, DETECTOR_PERSON)

UNAVAILABLE = "UNAVAILABLE · "


# --------------------------------------------------------------------------------------
# upstream lookup (lazy: never call at import time, upstream packs may load after APEX)
# --------------------------------------------------------------------------------------
def upstream_class(node_id: str):
    import nodes
    return getattr(nodes, "NODE_CLASS_MAPPINGS", {}).get(node_id)


def require_upstream(*node_ids: str) -> None:
    missing = [n for n in node_ids if upstream_class(n) is None]
    if missing:
        raise RuntimeError(
            "APEX needs these Lonecatone/ComfyUI nodes but they are not registered: "
            + ", ".join(missing)
            + ". Install/enable ComfyUI_LC123_nodes, ComfyUI_LC_MaskMaker_nodes (and comfyui-krea2edit for "
              "Identity Edit), then restart ComfyUI."
        )


def input_definition(node_id: str, input_name: str):
    cls = upstream_class(node_id)
    if cls is None or not hasattr(cls, "INPUT_TYPES"):
        return None
    try:
        schema = cls.INPUT_TYPES()
    except Exception:
        return None
    for category in ("required", "optional"):
        value = schema.get(category, {}).get(input_name)
        if value is not None:
            return category, value
    return None


def choices(node_id: str, input_name: str, *, local_only: bool = False, fallback: tuple = ()) -> list:
    definition = input_definition(node_id, input_name)
    values = definition[1][0] if definition else None
    if callable(values):
        try:
            values = values()
        except Exception:
            values = None
    result = [str(v) for v in values] if isinstance(values, (list, tuple)) else []
    if local_only:
        result = [v for v in result if not v.lower().startswith(("⬇ download", "download:"))]
    return result or list(fallback)


def upstream_default(node_id: str, input_name: str, fallback=None):
    definition = input_definition(node_id, input_name)
    if not definition:
        return fallback
    value = definition[1]
    if len(value) > 1 and isinstance(value[1], dict):
        return value[1].get("default", fallback)
    return fallback


def first_option(node_id: str, input_name: str, fallback=""):
    """Upstream default if it has one, else the first listed option (required combos must be filled)."""
    default = upstream_default(node_id, input_name, None)
    if default is not None:
        return default
    values = choices(node_id, input_name)
    return values[0] if values else fallback


def unavailable_value(value) -> bool:
    return str(value or "").startswith("UNAVAILABLE")


def model_file_options(files) -> list:
    """Only real model files. A models folder often holds a readme or a 'put_your_model_here' placeholder, and
    ComfyUI lists those next to the models (the user's upscale_models folder has one)."""
    return [f for f in files if str(f).lower().endswith(MODEL_SUFFIXES)]


def installed_models(category: str) -> list:
    """Model files installed for a folder category, placeholders removed. Empty when ComfyUI is not loaded."""
    try:
        import folder_paths
        return model_file_options(folder_paths.get_filename_list(category))
    except Exception:
        return []


def _is_download(option) -> bool:
    """LC lists a model it has not downloaded yet as a 'Download' entry, so it cannot be used offline."""
    text = str(option)
    return "download" in text.lower() or text.startswith("⬇")


def person_mask_available() -> tuple:
    """(usable, reason) for LC Person Mask. Its default engine needs two segformer/vitmatte models that are fetched
    on first use, so while either is still a download entry the node cannot run without a network fetch."""
    cls = upstream_class("LCPersonMask")
    if cls is None:
        return False, "LC Person Mask is not installed"
    try:
        required = cls.INPUT_TYPES().get("required", {})
    except Exception:
        return False, "LC Person Mask cannot be read"
    missing = [label for name, label in (("segformer_model", "segformer"), ("vitmatte_model", "vitmatte"))
               if not [o for o in ((required.get(name) or [()])[0] or ()) if not _is_download(o)]]
    if missing:
        return False, " and ".join(missing) + " not installed"
    return True, ""


def anypaint_lora() -> str:
    """The AnyPaint LoRA, found by file name across the installed LoRAs (never by a fixed folder). Empty when none
    is installed, so the caller can stop before the graph runs."""
    installed = lora_files()
    for name in choices("LCKrea2AnyPaint", "lora") + installed:
        if name in installed and "anypaint" in name.lower():
            return name
    return ""


def node_defaults(node_id: str, **overrides) -> dict:
    """Every required input of an upstream node at its own default, plus the overrides. For nodes with many required
    values (LC Person Mask has 17) this keeps the graph honest without copying defaults that could drift."""
    out = dict(overrides)
    cls = upstream_class(node_id)
    try:
        required = cls.INPUT_TYPES().get("required", {}) if cls else {}
    except Exception:
        return out
    link_types = {"MODEL", "CLIP", "VAE", "IMAGE", "MASK", "LATENT", "CONDITIONING", "LC_PIPE", "*"}
    for name, spec in required.items():
        if name in out or not spec:
            continue
        if isinstance(spec[0], str) and spec[0] in link_types:
            continue
        options = spec[1] if len(spec) > 1 and isinstance(spec[1], dict) else {}
        if "default" in options:
            out[name] = options["default"]
        elif isinstance(spec[0], (list, tuple)) and spec[0]:
            out[name] = spec[0][0]
    return out


def info_line(label: str, **fields) -> str:
    """One line that says what a stage really ran with. Shown on the card and logged once, so a run is never
    anonymous and a substitution can never pass unnoticed."""
    return " · ".join([label] + [f"{k.replace('_', ' ')} {v}" for k, v in fields.items() if v not in (None, "")])


# --------------------------------------------------------------------------------------
# option lists that do not depend on load order
# --------------------------------------------------------------------------------------
def sampler_names() -> list:
    """Native ComfyUI samplers (what LC's own list starts with). RES4LYF names are appended when
    the upstream node is already registered."""
    try:
        import comfy.samplers
        base = list(comfy.samplers.KSampler.SAMPLERS)
    except Exception:
        base = ["euler"]
    for extra in choices("LCSpeedBoostKSampler", "sampler_name"):
        if extra not in base:
            base.append(extra)
    return base


def scheduler_names() -> list:
    try:
        import comfy.samplers
        base = list(comfy.samplers.KSampler.SCHEDULERS)
    except Exception:
        base = ["simple"]
    for extra in choices("LCSpeedBoostKSampler", "scheduler"):
        if extra not in base:
            base.append(extra)
    return base


def lora_files() -> list:
    try:
        import folder_paths
        return list(folder_paths.get_filename_list("loras"))
    except Exception:
        return []


def pick_lora(keyword: str, fallback: str) -> tuple:
    """(options, default) for a LoRA picker that prefers files containing `keyword`."""
    files = lora_files()
    hits = [f for f in files if keyword in f.lower()]
    options = hits + [f for f in files if f not in hits]
    if not options:
        options = [fallback]
    return options, (hits[0] if hits else options[0])


def combo_input(node_id, input_name, *, display_name=None, default=None, local_only=False,
                fallback=(), tooltip=None):
    values = choices(node_id, input_name, local_only=local_only, fallback=fallback)
    if not values:
        values = [UNAVAILABLE + "upstream options not registered"]
    if local_only and not any(not v.startswith("UNAVAILABLE") for v in values):
        values = [UNAVAILABLE + "no local model file found"]
        selected = values[0]
    else:
        selected = default if default in values else upstream_default(node_id, input_name, values[0])
        if selected not in values:
            selected = values[0]
    upstream_tooltip = None
    definition = input_definition(node_id, input_name)
    if definition and len(definition[1]) > 1 and isinstance(definition[1][1], dict):
        upstream_tooltip = definition[1][1].get("tooltip")
    return io.Combo.Input(input_name, options=values, display_name=display_name,
                          default=selected, tooltip=tooltip or upstream_tooltip)


# --------------------------------------------------------------------------------------
# Studio controls (LCOptimizerPipe) - option lists come from the optimizer itself
# --------------------------------------------------------------------------------------
def preferred_local_file(node_id, input_name, fallback="★ Recommended"):
    """The first model file really installed for this input, so a fresh card does not start on a download entry."""
    files = [v for v in choices(node_id, input_name, local_only=True)
             if not unavailable_value(v) and not v.startswith("★") and not v.startswith("⬇")]
    return files[0] if files else fallback


def profile_controls():
    return [
        combo_input("LCOptimizerPipe", "base_model", display_name="Model family", default="Krea 2 (Turbo)"),
        combo_input("LCOptimizerPipe", "goal", display_name="Optimization goal", default="Optimal"),
        combo_input("LCOptimizerPipe", "model_file", display_name="Diffusion model", default=preferred_local_file("LCOptimizerPipe", "model_file")),
        combo_input("LCOptimizerPipe", "text_encoder", display_name="Text encoder", default=preferred_local_file("LCOptimizerPipe", "text_encoder")),
        combo_input("LCOptimizerPipe", "vae", display_name="VAE", default=preferred_local_file("LCOptimizerPipe", "vae")),
        combo_input("LCOptimizerPipe", "speed_ups", display_name="Speed profile", default="Auto"),
        combo_input("LCOptimizerPipe", "attention", display_name="Attention", default="auto"),
        combo_input("LCOptimizerPipe", "fp16_accumulation", display_name="FP16 accumulation", default="auto"),
        combo_input("LCOptimizerPipe", "step_cache", display_name="Step cache", default="auto"),
        combo_input("LCOptimizerPipe", "torch_compile", display_name="Torch compile", default="off"),
        combo_input("LCOptimizerPipe", "qwen21_cache", display_name="Qwen cache", default="auto"),
        combo_input("LCOptimizerPipe", "clip_type", display_name="Encoder type", default="krea2"),
        combo_input("LCOptimizerPipe", "spectrum", display_name="Spectrum", default="auto"),
    ]


OPTIMIZER_KEYS = ("base_model", "goal", "model_file", "text_encoder", "vae", "speed_ups", "attention",
                  "fp16_accumulation", "step_cache", "torch_compile", "qwen21_cache", "clip_type", "spectrum")


# --------------------------------------------------------------------------------------
# wiring helpers (all operate on a GraphBuilder)
# --------------------------------------------------------------------------------------
def pipe_image(graph, pipe, image=None):
    """The image a stage works on: a wired `image` wins, otherwise the picture riding in the pipe."""
    if image is not None:
        return image
    return graph.node("LCPipeOut", pipe=pipe).out(PO_IMAGE)


def compare_node(graph, before, after):
    """LC compare node. Its output passes image_a through, so `after` is wired to A: the stage's image output then
    depends on the comparer, and a partial run (Run to here) executes it too. The APEX card reads a_images as AFTER
    and b_images as BEFORE. Return value: the comparer node; use compare_node(...).out(0) as the stage's image."""
    return graph.node("LCBatchImageComparer", image_a=after, image_b=before)


def gate(graph, hold: bool, value):
    """Review hold: when `hold` is on the branch after this stage is skipped quietly (LCGate)."""
    return graph.node("LCGate", open=not bool(hold), input=value).out(0)


def string_inputs(node_id: str) -> list:
    """Names of the STRING inputs an upstream node really has (used to fill optional fields only if they exist)."""
    cls = upstream_class(node_id)
    if cls is None or not hasattr(cls, "INPUT_TYPES"):
        return []
    try:
        schema = cls.INPUT_TYPES()
    except Exception:
        return []
    found = []
    for category in ("required", "optional"):
        for name, spec in (schema.get(category) or {}).items():
            if isinstance(spec, (list, tuple)) and spec and spec[0] == "STRING":
                found.append(name)
    return found
