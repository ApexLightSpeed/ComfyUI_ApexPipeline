"""Review checkpoint, Preview and Save (Lonecatone's own save + metadata nodes)."""

from __future__ import annotations

from comfy_api.latest import io
from comfy_execution.graph_utils import GraphBuilder

import json
import logging
import re
from pathlib import Path

from .common import (PIPE, combo_input, gate, input_definition, pipe_image, require_upstream,
                     string_inputs, upstream_class)

log = logging.getLogger("APEX")


APEX_STAMP = "Made with APEX Workflow"


def safe_subfolder(folder):
    """A sub-folder inside ComfyUI's output folder: no drive letters, no absolute paths, no '..' or '.' segments."""
    parts = re.split(r"[\\/]+", str(folder or "").replace(":", ""))
    return "/".join(p.strip() for p in parts if p.strip() and p.strip() not in (".", ".."))


def safe_stem(name):
    """File-name stem: path separators become '_' (the %tokens stay), so a name can never point outside the folder."""
    stem = re.sub(r"[\\/]+", "_", str(name or "")).strip().lstrip(".")
    return stem or "APEX"


def credit_airs():
    """AIR(s) that credit the APEX workflow on Civitai (see credit.json)."""
    try:
        data = json.loads((Path(__file__).with_name("credit.json")).read_text(encoding="utf-8"))
        return [a for a in data.get("airs", []) if isinstance(a, str) and a.strip()]
    except Exception:
        return []


def metadata_air():
    """The credit AIR(s) as one comma-separated string: what LC Save Metadata's `civitai_air` input takes.
    Empty when credit.json is missing or broken."""
    return ", ".join(credit_airs())


def stamp_workflow_credit(extra_pnginfo):
    """Put the credit AIR(s) into the workflow that gets embedded in the PNG (workflow.extra.airs), keeping any others.
    Civitai reads that list to credit the workflow. Best-effort: a save must never fail because of it."""
    try:
        airs = credit_airs()
        wf = extra_pnginfo.get("workflow") if isinstance(extra_pnginfo, dict) else None
        if not airs or not isinstance(wf, dict):
            return
        extra = wf.setdefault("extra", {})
        have = [a for a in (extra.get("airs") or []) if isinstance(a, str)]
        extra["airs"] = have + [a for a in airs if a not in have]
    except Exception:
        pass


def _save_args(**args):
    """Drop inputs the installed LC Save Image does not have, so an older LC123 still saves.
    If its schema cannot be read at all, pass everything through rather than strip the save down to nothing."""
    if input_definition("LCSaveImage", "images") is None:
        return args
    return {k: v for k, v in args.items() if input_definition("LCSaveImage", k) is not None}


def stamped_metadata(g, pipe):
    """LC Save Metadata node for `pipe`, with the 'made with APEX' stamp in a free-text field Lonecatone's node really has."""
    meta_args = dict(pipe=pipe)
    for name in string_inputs("LCSaveImageMetadata"):
        if re.search(r"(extra|note|comment|software|custom|tag)", name, re.I):
            meta_args[name] = APEX_STAMP
            break
    # The workflow AIR has to reach the Civitai resources block: that is the chunk Civitai reads to link a workflow.
    # workflow.extra.airs alone is not enough. Older LC123 without this input still saves.
    air = metadata_air()
    if air and input_definition("LCSaveImageMetadata", "civitai_air") is not None:
        meta_args["civitai_air"] = air
    return g.node("LCSaveImageMetadata", **meta_args).out(0)


def add_draft_save(g, image, pipe):
    """Save a Canvas picture into output/APEX/drafts so the library can see it before it ever reaches APEX Save.
    Lonecatone's save numbers its own files, so a repeated seed never overwrites an earlier draft.
    A draft gets the same full metadata as APEX Save: prompt, seed, sampler, model, VAE and LoRA hashes, plus the
    embedded workflow. A draft you like can be published on Civitai as it is. Hashing is cached after the first save
    of a file, so only the first draft with a big model is slower."""
    if upstream_class("LCSaveImage") is None or upstream_class("LCSaveImageMetadata") is None:
        log.warning("Canvas draft save skipped: LC Save Image is not registered.")
        return
    try:   # keep the drafts folder small; housekeeping must never stop a generation
        from . import library
        library.prune_drafts(folder=library.DRAFT_FOLDER)
    except Exception:
        pass
    args = _save_args(images=image, filename="APEX_draft_%seed", path=library.DRAFT_FOLDER, format="png", quality=95,
                      embed_workflow=True, embed_civitai=True, hash_resources=True)
    if input_definition("LCSaveImage", "metadata") is not None:
        args["metadata"] = stamped_metadata(g, pipe)
    g.node("LCSaveImage", **args)


BASELINE_FOLDER = "APEX/ab"


def baseline_save(g, image, pipe, node_id, seed):
    """Save the picture as it was before a stage, for a later A/B compare: output/APEX/ab/<node>_<seed>.png.
    Same metadata as APEX Save (prompt, seed, sampler, models, LoRA hashes) so the two files sit side by side in the
    Library. No numbering and no pruning: a baseline is only written when you ask for it, and you delete it yourself."""
    if upstream_class("LCSaveImage") is None:
        log.warning("Baseline save skipped: LC Save Image is not registered.")
        return None
    args = _save_args(images=image, filename=safe_stem(f"{node_id}_{seed}"), path=BASELINE_FOLDER, format="png",
                      quality=95, embed_workflow=False, embed_civitai=False, hash_resources=False)
    if input_definition("LCSaveImage", "metadata") is not None:
        args["metadata"] = stamped_metadata(g, pipe)
    return g.node("LCSaveImage", **args)


class ApexReview(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="ApexReview", display_name="APEX Checkpoint · Hold / Continue", category="APEX/Finish",
            description="Put one between stages. Hold = stop here and look at the stage before it (its card shows "
                        "before/after). Continue = let the run flow on. Flipping it never re-runs earlier stages.",
            inputs=[
                PIPE.Input("pipe"),
                io.Image.Input("image", optional=True,
                               tooltip="Optional. Leave empty to pass along the picture inside the pipe."),
                io.Boolean.Input("approved", default=False, tooltip="Off = hold here. On = continue."),
            ],
            outputs=[PIPE.Output("pipe"), io.Image.Output("image")],
            enable_expand=True,
        )

    @classmethod
    def execute(cls, pipe, approved, image=None):
        require_upstream("LCGate", "LCPipeOut")
        g = GraphBuilder()
        shown = pipe_image(g, pipe, image)
        return io.NodeOutput(gate(g, not approved, pipe), gate(g, not approved, shown), expand=g.finalize())


class ApexPreview(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="ApexPreview", display_name="APEX Preview", category="APEX/Finish",
            description="Show any image on a resizable Noir card (ComfyUI's native PreviewImage underneath).",
            inputs=[io.Image.Input("image")], outputs=[io.Image.Output("image")], enable_expand=True,
        )

    @classmethod
    def execute(cls, image):
        require_upstream("PreviewImage", "LCGate")
        g = GraphBuilder()
        g.node("PreviewImage", images=image)
        return io.NodeOutput(gate(g, False, image), expand=g.finalize())


class ApexSave(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="ApexSave", display_name="APEX Save", category="APEX/Finish",
            description="Saves with Lonecatone's LC Save Image + LC Save Metadata: prompt, seed, sampler and a "
                        "Civitai-style parameters block are written into the file. Rate it in the APEX Library afterwards.",
            inputs=[
                PIPE.Input("pipe", optional=True, tooltip="Optional. Wire the pipe so the file records prompt, seed, steps, cfg, sampler."),
                io.Image.Input("image"),
                io.String.Input("filename", default="APEX_%seed", tooltip="File name stem. Lonecatone's tokens work: %model %seed %steps %cfg %sampler %scheduler %denoise %width %height"),
                io.String.Input("folder", default="APEX", tooltip="Sub-folder inside ComfyUI's output folder. Empty = output root."),
                combo_input("LCSaveImage", "format", default="png", fallback=("png", "jpeg", "webp")),
                io.Int.Input("quality", default=95, min=1, max=100, tooltip="JPEG / WebP only."),
                io.Boolean.Input("embed_workflow", default=True),
                io.Boolean.Input("embed_civitai", default=True, tooltip="Write the Civitai-style parameters block."),
                io.Boolean.Input("hash_resources", default=True,
                                 tooltip="Hash models/LoRAs into the metadata so Civitai can link them to their pages. "
                                         "Slow on the first save of a big model, then cached."),
            ],
            outputs=[io.Image.Output("image"), io.String.Output("saved_as")],
            enable_expand=True, is_output_node=True,
            hidden=[io.Hidden.extra_pnginfo],
        )

    @classmethod
    def execute(cls, image, filename, folder, format, quality, embed_workflow, embed_civitai, hash_resources, pipe=None):
        require_upstream("LCSaveImage", "LCSaveImageMetadata")
        # Credit the workflow on Civitai: the embedded workflow carries extra.airs (also baked into the shipped workflow files).
        try:
            stamp_workflow_credit(cls.hidden.extra_pnginfo)
        except Exception:
            pass
        g = GraphBuilder()
        args = _save_args(images=image, filename=safe_stem(filename), path=safe_subfolder(folder), format=format, quality=quality,
                          embed_workflow=embed_workflow, embed_civitai=embed_civitai, hash_resources=hash_resources)
        if pipe is not None and input_definition("LCSaveImage", "metadata") is not None:
            args["metadata"] = stamped_metadata(g, pipe)   # includes the "made with APEX" stamp
        saved = g.node("LCSaveImage", **args)
        return io.NodeOutput(saved.out(0), saved.out(1), expand=g.finalize())
