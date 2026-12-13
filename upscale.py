"""APEX Upscale: Lonecatone's VOSR2 upscaler (pipe), which keeps the detailers' protect mask.

Optional: upscale with an installed upscale model file instead (RealESRGAN and friends), and refine the result
with one low-denoise sampler pass using the pipe's own model and conditions. The default is unchanged.
"""

from __future__ import annotations

import logging
import os

from comfy_api.latest import io
from comfy_execution.graph_utils import GraphBuilder

from .common import (PIPE, PO_CFG, PO_IMAGE, PO_MODEL, PO_NEGATIVE, PO_POSITIVE, PO_PROTECT_MASK, PO_SAMPLER,
                     PO_SCHEDULER, PO_SEED, PO_TOTAL_STEPS, PO_VAE, combo_input, compare_node, info_line,
                     installed_models, pipe_image, require_upstream)

log = logging.getLogger("APEX")

# The default entry: VOSR2, exactly as 3.2.7 ran it. A real file name chooses the model path instead.
SENTINEL = "— LC VOSR2 (today) —"
PRESERVE_NONE, PRESERVE_REFINE = "none (today)", "refine"


class ApexUpscale(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="ApexUpscale", display_name="APEX Upscale · VOSR2", category="APEX/Finish",
            description="One-step upscale (Lonecatone's LC VOSR2 Upscale, pipe). Face/eye/hand areas redrawn earlier are protected.",
            inputs=[
                PIPE.Input("pipe"),
                io.Image.Input("image", optional=True, tooltip="Optional. Empty = the picture inside the pipe."),
                combo_input("LCVOSRUpscalePipe", "upscale_by", default="2x"),
                io.Int.Input("seed", default=42, min=0, max=18446744073709551615, control_after_generate=True),
                combo_input("LCVOSRUpscalePipe", "color_alignment", default="wavelet"),
                io.Int.Input("tile_size", default=512, min=256, max=2048, step=64),
                io.Int.Input("vae_tile_size", default=512, min=256, max=2048, step=64),
                io.Combo.Input("upscale_model", options=[SENTINEL] + installed_models("upscale_models"),
                               default=SENTINEL, optional=True, display_name="Upscale model",
                               tooltip="Leave on LC VOSR2 for the old behaviour. Any other entry is an upscale model from "
                                       "your models/upscale_models folder: it decides the scale on its own, so "
                                       "PARAMETERS > Scale no longer applies."),
                io.Combo.Input("preserve", options=[PRESERVE_NONE, PRESERVE_REFINE], default=PRESERVE_NONE, optional=True,
                               display_name="Preserve texture",
                               tooltip="Refine re-samples the upscaled picture at a low denoise with the pipe's own model, "
                                       "which puts back texture an upscaler smooths away. It costs one more sampling pass."),
                io.Float.Input("refine_denoise", default=0.0, min=0.0, max=1.0, step=0.01, optional=True,
                               display_name="Refine denoise", tooltip="0 = no refine pass. 0.15-0.30 is the useful range."),
            ],
            outputs=[PIPE.Output("pipe"), io.Image.Output("image"), io.Mask.Output("protected")],
            enable_expand=True,
            is_output_node=True,
        )

    @classmethod
    def execute(cls, pipe, upscale_by, seed, color_alignment, tile_size, vae_tile_size, image=None,
                upscale_model=None, preserve=None, refine_denoise=None):
        require_upstream("LCVOSRUpscalePipe", "LCPipeOut", "LCBatchImageComparer")
        model = "" if not upscale_model or upscale_model == SENTINEL else str(upscale_model)
        if model:
            require_upstream("UpscaleModelLoader", "ImageUpscaleWithModel", "LCPipeEdit")
        g = GraphBuilder()
        denoise = float(refine_denoise or 0.0)
        # The pipe is unpacked only when something needs it: the picture, the refine pass, or the protect mask.
        # With a wired image, VOSR2 and no refine the graph is exactly the one 3.2.7 built.
        unpacked = None
        if image is None or denoise > 0 or model:
            unpacked = g.node("LCPipeOut", pipe=pipe)
        before = pipe_image(g, pipe, image) if unpacked is None else (image if image is not None else unpacked.out(PO_IMAGE))

        if model:
            loader = g.node("UpscaleModelLoader", model_name=model)
            up = g.node("ImageUpscaleWithModel", upscale_model=loader.out(0), image=before)
            final, out_pipe, protected = up.out(0), pipe, unpacked.out(PO_PROTECT_MASK)
        else:
            up = g.node("LCVOSRUpscalePipe", pipe=pipe, image=before, upscale_by=upscale_by, seed=seed,
                        color_alignment=color_alignment, tile_size=tile_size, vae_tile_size=vae_tile_size)
            final, out_pipe, protected = up.out(1), up.out(0), up.out(2)

        if denoise > 0:
            # The pipe already carries model, vae, both conditions and the sampler settings, so the pass needs no
            # extra inputs. Denoise stays low: this restores texture, it does not redraw the picture.
            require_upstream("VAEEncode", "KSampler", "VAEDecode")
            encoded = g.node("VAEEncode", pixels=final, vae=unpacked.out(PO_VAE))
            sampled = g.node("KSampler", model=unpacked.out(PO_MODEL), positive=unpacked.out(PO_POSITIVE),
                             negative=unpacked.out(PO_NEGATIVE), latent_image=encoded.out(0),
                             seed=unpacked.out(PO_SEED), steps=unpacked.out(PO_TOTAL_STEPS),
                             cfg=unpacked.out(PO_CFG), sampler_name=unpacked.out(PO_SAMPLER),
                             scheduler=unpacked.out(PO_SCHEDULER), denoise=denoise)
            final = g.node("VAEDecode", samples=sampled.out(0), vae=unpacked.out(PO_VAE)).out(0)

        if model:
            # VOSR2 hands back a pipe that already holds the upscaled picture; the model path must do the same, or
            # a stage after Upscale would keep working on the small picture.
            out_pipe = g.node("LCPipeEdit", pipe=pipe, image=final).out(0)

        compared = compare_node(g, before, final)
        fields = {"model": os.path.basename(model) if model else "LC VOSR2"}
        if not model:
            fields["scale"] = upscale_by      # a model file sets its own scale
            fields["color"] = color_alignment
        if denoise > 0:
            fields["refine"] = denoise
        line = info_line("Upscale", **fields)
        log.info("[APEX] %s", line)
        return io.NodeOutput(out_pipe, compared.out(0), protected, ui={"apex_info": [line]}, expand=g.finalize())
