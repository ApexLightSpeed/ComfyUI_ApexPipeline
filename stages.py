"""Face / Eye / Hand / free-target detailers.

All four are Lonecatone's `LCSmartInpaintPipe` (the node his own workflows use for 'Face Detailer' and
'Eye Detailer'). SAM 3 finds the target by word, the crop is redrawn, blended and tone-matched, and the
pipe carries SAM's hits (never searched twice) and the protect mask on to the upscaler.

APEX adds only: per-stage seed (so a stage can be re-rolled without touching earlier stages), optional
per-stage steps and a before/after compare. Pausing lives in APEX Checkpoint so flipping it never re-runs a stage.

Two optional ways to point at the area instead of a word search (see ADR-005): a wired `mask`, which wins over
the detector, and `Person mask · face`, which boxes faces with LC Person Mask. Both paint through LC Krea2
AnyPaint, so they need an AnyPaint LoRA; the default word search does not.
"""

from __future__ import annotations

import logging
import os

from comfy_api.latest import io
from comfy_execution.graph_utils import GraphBuilder

from .common import (DETECTOR_PERSON, DETECTOR_SAM3, DETECTORS, PIPE, PO_CLIP, PO_DETAILER_STEPS, PO_MODEL,
                     PO_POSITIVE_PROMPT, PO_SAMPLER, PO_SCHEDULER, PO_SEED, PO_VAE, anypaint_lora, choices,
                     combo_input, compare_node, info_line, installed_models, node_defaults, person_mask_available,
                     pipe_image, require_upstream, unavailable_value, _is_download)
from .output import baseline_save

log = logging.getLogger("APEX")

# The optional texture pass: off, which is exactly what 3.3 built. web/core/models.js holds the same string.
TEXTURE_NONE = "\u2014 none (today) \u2014"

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
    usable, reason = person_mask_available()
    person_note = ("Person mask · face is available here." if usable else
                   f"Person mask · face needs {reason}; without it the stage falls back to SAM 3 and the run "
                   f"record says so.")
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
            io.Mask.Input("mask", optional=True,
                          tooltip="Optional. White = redraw here. A wired mask wins over the detector, so fill it when "
                                  "SAM 3 misses a face. This path needs an AnyPaint LoRA."),
            io.Combo.Input("detector", options=list(DETECTORS), default=DETECTOR_SAM3, optional=True,
                           display_name="Detector",
                           tooltip=f"Where the target is found. {person_note} A wired mask overrides both."),
            io.Boolean.Input("keep_baseline", default=False, optional=True, display_name="Keep a baseline",
                             tooltip="Save the picture from before this stage to output/APEX/ab/ so you can compare "
                                     "the two in the APEX Library. Off by default; the file is kept until you delete it."),
            io.Combo.Input("texture_model", options=[TEXTURE_NONE] + installed_models("upscale_models"),
                           default=TEXTURE_NONE, optional=True, display_name="Face texture model",
                           tooltip="Optional. A CNN upscale model adds detail (pores, folds, line weight) to the "
                                   "area this stage found, at the same size, without redrawing it. Off by default. "
                                   "Use a model trained for your art style: an anime model adds nothing to a photo."),
            io.Float.Input("texture_blend", default=0.6, min=0.0, max=1.0, step=0.05, optional=True,
                           display_name="Texture strength",
                           tooltip="How much of the texture model's detail is kept. 0 = none, 1 = all of it."),
        ],
        outputs=[PIPE.Output("pipe"), io.Image.Output("image"), io.Mask.Output("mask")],
        enable_expand=True,
        is_output_node=True,
    )


def _mask_path(g, pipe, image, mask, target, area_prompt, padding, inpaint_resolution, seed, steps, face_only):
    """Paint through LC Krea2 AnyPaint: the only LC node that takes a mask. Returns (pipe, paint, lora, before).
    The compare node is built by the caller, so an optional texture pass can sit between the two pictures."""
    lora = anypaint_lora()
    if not lora:
        raise RuntimeError(
            "The mask path needs an AnyPaint LoRA: a LoRA file with 'anypaint' in its name in ComfyUI's models/loras "
            "folder. None is installed. Clear the mask to use the SAM 3 detector instead."
        )
    require_upstream("LCKrea2AnyPaint")
    unpacked = g.node("LCPipeOut", pipe=pipe)
    before = pipe_image(g, pipe, image)
    if face_only:
        require_upstream("LCPersonMask")
        seg = [v for v in choices("LCPersonMask", "segformer_model") if not _is_download(v)]
        vit = [v for v in choices("LCPersonMask", "vitmatte_model") if not _is_download(v)]
        boxed = node_defaults("LCPersonMask", image=before, face=True, segformer_model=seg[0], vitmatte_model=vit[0])
        mask = g.node("LCPersonMask", **boxed).out(1)
    area = str(area_prompt or "").strip()
    paint = g.node("LCKrea2AnyPaint", model=unpacked.out(PO_MODEL), clip=unpacked.out(PO_CLIP),
                   vae=unpacked.out(PO_VAE), image=before, mask=mask,
                   # AnyPaint refuses an empty prompt. The pipe's own prompt is the honest fallback: it describes
                   # the whole picture, which is what the node was trained on.
                   prompt=area or unpacked.out(PO_POSITIVE_PROMPT),
                   lora=lora, lora_strength=1.0, seed=seed,
                   steps=steps if steps and steps > 0 else 8,
                   sampler_name=unpacked.out(PO_SAMPLER), scheduler=unpacked.out(PO_SCHEDULER),
                   crop_to_mask=True, padding=padding, inpaint_resolution=inpaint_resolution,
                   boundary_px=32, vlm_reference=True, composite="keep original")
    edited = g.node("LCPipeEdit", pipe=pipe, image=paint.out(0)).out(0)
    return edited, paint, lora, before


def _texture_pass(g, image, mask, model, blend):
    """Detail from one CNN upscale model, over the mask this stage found, at the same size (LC Skin Upscale).

    Detail band keeps brightness only, so there is no colour shift and no redraw: the picture keeps its structure
    and gains the texture a diffusion upscaler would have replaced wholesale.
    """
    require_upstream("LCSkinUpscale", "UpscaleModelLoader")
    loader = g.node("UpscaleModelLoader", model_name=str(model))
    tex = g.node("LCSkinUpscale", image=image, upscale_model=loader.out(0), mode="detail 1x",
                 blend=float(blend), mask_source="input", mask=mask,
                 mask_sensitivity=0.55, mask_feather=0.45, tile=512, overlap=32,
                 transfer="detail band", softness=0.5)
    return tex.out(0)


def _expand(pipe, image, target, area_prompt, sam3_model, threshold, grow, feather, blend, padding,
            inpaint_resolution, denoise, cfg, tone_match, seed, steps, node_id="ApexFaceFix",
            mask=None, detector=None, keep_baseline=False, texture_model=None, texture_blend=0.6):
    require_upstream("LCPipeOut", "LCPipeEdit", "LCSmartInpaintPipe", "LCPromptToConditioning",
                     "LCBatchImageComparer")
    if not str(target or "").strip():
        raise RuntimeError("Type what the detailer should look for (for example: Face).")
    name = PRESETS[node_id]["name"].replace("APEX ", "")
    detector = detector or DETECTOR_SAM3
    usable, reason = person_mask_available()
    if mask is not None:
        path = "mask"
    elif detector == DETECTOR_PERSON and usable:
        path = "person"
    else:
        path = "sam3"
    fell_back = detector == DETECTOR_PERSON and path != "person"
    texture = "" if not texture_model or texture_model == TEXTURE_NONE else str(texture_model)

    if path != "sam3":
        g = GraphBuilder()
        edited, paint, lora, before = _mask_path(g, pipe, image, mask, target, area_prompt, padding,
                                                 inpaint_resolution, seed, steps, path == "person")
        result = paint.out(0)
        if texture:
            result = _texture_pass(g, result, paint.out(1), texture, texture_blend)
            edited = g.node("LCPipeEdit", pipe=edited, image=result).out(0)
        if keep_baseline:
            baseline_save(g, before, pipe, node_id, seed)
        compared = compare_node(g, before, result)
        what = "wired mask" if path == "mask" else "person mask (face)"
        extra = dict(texture=os.path.basename(texture), blend=texture_blend) if texture else {}
        line = info_line(name, detector=what, AnyPaint=os.path.basename(lora), target=str(target).strip(), **extra)
        log.info("[APEX] %s", line)
        return io.NodeOutput(edited, compared.out(0), paint.out(1), ui={"apex_info": [line]}, expand=g.finalize())

    if unavailable_value(sam3_model):
        raise RuntimeError("No local SAM 3 model found. Put a SAM 3 file where Lonecatone's detailers expect it "
                           "(see README: Install, Your first run), restart ComfyUI, and pick it in this node.")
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

    if keep_baseline:
        baseline_save(g, before, pipe, node_id, seed)

    result = fixed.out(1)
    if texture:
        result = _texture_pass(g, result, fixed.out(2), texture, texture_blend)
        out_pipe = g.node("LCPipeEdit", pipe=out_pipe, image=result).out(0)
    compared = compare_node(g, before, result)
    # What this stage really used, on the card and in the console (ADR-004). A list: execution.py flattens the
    # ui dict's values, so a bare string would arrive one character at a time.
    used = f"SAM 3 {os.path.basename(str(sam3_model))}"
    if fell_back:
        used = f"Person mask · face unavailable ({reason}), used {used}"
    extra = dict(texture=os.path.basename(texture), blend=texture_blend) if texture else {}
    line = info_line(name, detector=used, target=str(target).strip(), denoise=denoise, **extra)
    log.info("[APEX] %s", line)
    return io.NodeOutput(out_pipe, compared.out(0), fixed.out(2), ui={"apex_info": [line]}, expand=g.finalize())


def _make(node_id):
    class _Stage(io.ComfyNode):
        @classmethod
        def define_schema(cls):
            return _schema(node_id)

        @classmethod
        def execute(cls, pipe, target, sam3_model, threshold, grow, feather, blend, padding, inpaint_resolution,
                    denoise, cfg, tone_match, seed, steps, image=None, area_prompt="", mask=None, detector=None,
                    keep_baseline=False, texture_model=None, texture_blend=0.6):
            return _expand(pipe, image, target, area_prompt, sam3_model, threshold, grow, feather, blend, padding,
                           inpaint_resolution, denoise, cfg, tone_match, seed, steps, node_id,
                           mask=mask, detector=detector, keep_baseline=keep_baseline,
                           texture_model=texture_model, texture_blend=texture_blend)

    _Stage.__name__ = node_id
    _Stage.__qualname__ = node_id
    return _Stage


ApexFaceFix = _make("ApexFaceFix")
ApexEyeFix = _make("ApexEyeFix")
ApexHandFix = _make("ApexHandFix")
ApexDetailer = _make("ApexDetailer")
