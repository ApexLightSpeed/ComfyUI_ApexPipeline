"""Face / Eye / Hand / free-target detailers.

All four are Lonecatone's `LCSmartInpaintPipe` (the node his own workflows use for 'Face Detailer' and
'Eye Detailer'). SAM 3 finds the target by word, the crop is redrawn, blended and tone-matched, and the
pipe carries SAM's hits (never searched twice) and the protect mask on to the upscaler.

APEX adds only: per-stage seed (so a stage can be re-rolled without touching earlier stages), optional
per-stage steps and a before/after compare. Pausing lives in APEX Checkpoint so flipping it never re-runs a stage.
"""

from __future__ import annotations

import logging
import os

from comfy_api.latest import io
from comfy_execution.graph_utils import GraphBuilder

from .common import (PIPE, PO_CLIP, PO_DETAILER_STEPS, PO_SEED, combo_input, compare_node, info_line, pipe_image,
                     require_upstream, unavailable_value)

log = logging.getLogger("APEX")

# Defaults mirror Lonecatone's Simple Krea 2 workflow (Face/Eye Detailer + his control panel: feather 12, denoise 0.15)
PRESETS = {
    "ApexFaceFix": dict(name="APEX Face Fix", target="Face", area="natural look", padding=120, denoise=0.15,
                        feather=12.0, blend=0.95,
                        desc="Finds faces with SAM 3 and redraws them gently (Lonecatone's Smart Detailer, pipe)."),
    "ApexEyeFix": dict(name="APEX Eye Fix", target="Eyes", area="", padding=64, denoise=0.15,
                       feather=12.0, blend=0.95,
                       desc="Finds eyes with SAM 3 and cleans them up (Lonecatone's Smart Detailer, pipe)."),
    "ApexHandFix": dict(name="APEX Hand Fix", target="Hands", area="", padding=64, denoise=0.3,
                        feather=12.0, blend=0.9,
                        desc="Finds hands with SAM 3 and redraws them (Lonecatone's Smart Detailer, pipe). Hands often "
                             "need a higher denoise than faces; re-roll the seed until they look right."),
    "ApexDetailer": dict(name="APEX Detailer · any target", target="Hair", area="", padding=64, denoise=0.25,
                         feather=12.0, blend=0.9,
                         desc="Type anything SAM 3 understands (\"teeth, jewelry\") and redraw just that."),
}


def _schema(node_id):
    p = PRESETS[node_id]
    return io.Schema(
        node_id=node_id, display_name=p["name"], category="APEX/Fix", description=p["desc"],
        inputs=[
            PIPE.Input("pipe"),
            io.Image.Input("image", optional=True, tooltip="Optional. Leave empty to work on the picture inside the pipe."),
            io.String.Input("target", default=p["target"], tooltip="What SAM 3 should find. Comma-separate several."),
            io.String.Input("area_prompt", default=p["area"], multiline=True, optional=True,
                            tooltip="Optional short prompt for the redrawn area. Lonecatone: do NOT write 'detailed skin, pores' "
                                    "- it creates craters."),
            combo_input("LCSmartInpaintPipe", "sam3_model", local_only=True, display_name="SAM 3 model"),
            io.Float.Input("threshold", default=0.5, min=0.05, max=1.0, step=0.01),
            io.Float.Input("grow", default=4.0, min=0.0, max=64.0, step=0.5),
            io.Float.Input("feather", default=p["feather"], min=0.0, max=64.0, step=0.5,
                           tooltip="Lonecatone: 8-12."),
            io.Float.Input("blend", default=p["blend"], min=0.0, max=1.0, step=0.01),
            io.Int.Input("padding", default=p["padding"], min=0, max=512, step=8),
            io.Int.Input("inpaint_resolution", default=1024, min=256, max=2048, step=64),
            io.Float.Input("denoise", default=p["denoise"], min=0.01, max=1.0, step=0.01,
                           tooltip="Low only cleans up what is there; high redraws it. Past a point you get a different face."),
            io.Float.Input("cfg", default=1.0, min=0.0, max=30.0, step=0.1),
            io.Boolean.Input("tone_match", default=True),
            io.Int.Input("seed", default=1, min=0, max=18446744073709551615, control_after_generate=True,
                         tooltip="This stage's own seed. Change it to re-roll just this stage; earlier stages stay cached."),
            io.Int.Input("steps", default=0, min=0, max=200, tooltip="0 = use the detailer steps from Canvas."),
        ],
        outputs=[PIPE.Output("pipe"), io.Image.Output("image"), io.Mask.Output("mask")],
        enable_expand=True,
        is_output_node=True,
    )


def _expand(pipe, image, target, area_prompt, sam3_model, threshold, grow, feather, blend, padding,
            inpaint_resolution, denoise, cfg, tone_match, seed, steps, node_id="ApexFaceFix"):
    require_upstream("LCPipeOut", "LCPipeEdit", "LCSmartInpaintPipe", "LCPromptToConditioning",
                     "LCBatchImageComparer")
    if unavailable_value(sam3_model):
        raise RuntimeError("No local SAM 3 model found. Put a SAM 3 file where Lonecatone's detailers expect it "
                           "(see README: Install, Your first run), restart ComfyUI, and pick it in this node.")
    if not str(target or "").strip():
        raise RuntimeError("Type what the detailer should look for (for example: Face).")
    g = GraphBuilder()
    unpacked = g.node("LCPipeOut", pipe=pipe)
    before = pipe_image(g, pipe, image)

    # stage-local seed / steps ride in a copy of the pipe; the originals are restored afterwards
    edits = dict(seed=seed)
    if steps and steps > 0:
        edits["detailer_steps"] = steps
    staged = g.node("LCPipeEdit", pipe=pipe, **edits).out(0)

    args = dict(
        pipe=staged, image=before, prompt=str(target).strip(), sam3_model=sam3_model, threshold=threshold,
        grow=grow, feather=feather, blend=blend, padding=padding, inpaint_resolution=inpaint_resolution,
        denoise=denoise, tone_match=tone_match, cfg=cfg,
    )
    if str(area_prompt or "").strip():
        args["inpaint_positive"] = g.node("LCPromptToConditioning", clip=unpacked.out(PO_CLIP),
                                          string=str(area_prompt).strip()).out(0)
    fixed = g.node("LCSmartInpaintPipe", **args)

    restore = dict(seed=unpacked.out(PO_SEED))
    if steps and steps > 0:
        restore["detailer_steps"] = unpacked.out(PO_DETAILER_STEPS)
    out_pipe = g.node("LCPipeEdit", pipe=fixed.out(0), **restore).out(0)

    compared = compare_node(g, before, fixed.out(1))
    # What this stage really used, on the card and in the console (ADR-004). A list: execution.py flattens the
    # ui dict's values, so a bare string would arrive one character at a time.
    line = info_line(PRESETS[node_id]["name"].replace("APEX ", ""), target=str(target).strip(),
                     sam3=os.path.basename(str(sam3_model)), denoise=denoise)
    log.info("[APEX] %s", line)
    return io.NodeOutput(out_pipe, compared.out(0), fixed.out(2), ui={"apex_info": [line]}, expand=g.finalize())


def _make(node_id):
    class _Stage(io.ComfyNode):
        @classmethod
        def define_schema(cls):
            return _schema(node_id)

        @classmethod
        def execute(cls, pipe, target, sam3_model, threshold, grow, feather, blend, padding, inpaint_resolution,
                    denoise, cfg, tone_match, seed, steps, image=None, area_prompt=""):
            return _expand(pipe, image, target, area_prompt, sam3_model, threshold, grow, feather, blend, padding,
                           inpaint_resolution, denoise, cfg, tone_match, seed, steps, node_id)

    _Stage.__name__ = node_id
    _Stage.__qualname__ = node_id
    return _Stage


ApexFaceFix = _make("ApexFaceFix")
ApexEyeFix = _make("ApexEyeFix")
ApexHandFix = _make("ApexHandFix")
ApexDetailer = _make("ApexDetailer")
