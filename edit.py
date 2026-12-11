"""Inpaint, Outpaint and Identity Edit.

Inpaint/Outpaint run Lonecatone's `LCKrea2AnyPaint` (his own outpaint canvas node `LCImageOutpaint` for
Outpaint). Identity Edit follows his "Identity Edit & Head Swap" workflow node for node.
"""

from __future__ import annotations

from comfy_api.latest import io
from comfy_execution.graph_utils import GraphBuilder

from .loras import prepare as prepare_loras
from .common import (PIPE, PO_CLIP, PO_MODEL, PO_VAE, choices, compare_node, pick_lora, pipe_image,
                     require_upstream, sampler_names, scheduler_names, unavailable_value)

_REF_POS = ("aligned (trained)", "beside (right of target)", "bag of features")


def _anypaint_common(prompt_default, seed_default, crop_default):
    loras, lora_default = pick_lora("anypaint", r"Krea 2\Utilities\krea2_anypaint_rank32.safetensors")
    return [
        io.String.Input("prompt", default=prompt_default, multiline=True),
        io.Combo.Input("lora", options=loras, default=lora_default, display_name="AnyPaint LoRA"),
        io.Float.Input("lora_strength", default=1.0, min=0.0, max=2.0, step=0.05),
        io.Int.Input("seed", default=seed_default, min=0, max=18446744073709551615, control_after_generate=True),
        io.Int.Input("steps", default=8, min=1, max=100, tooltip="Lonecatone: Krea 2 Turbo, 8 steps."),
        io.Combo.Input("sampler_name", options=sampler_names(), default="euler"),
        io.Combo.Input("scheduler", options=scheduler_names(), default="simple"),
        io.Boolean.Input("crop_to_mask", default=crop_default,
                         tooltip="Lonecatone: ON for inpaint, OFF for outpaint."),
        io.Int.Input("padding", default=128, min=0, max=2048, step=8),
        io.Int.Input("inpaint_resolution", default=1024, min=256, max=2048, step=64),
        io.Int.Input("boundary_px", default=32, min=0, max=128, step=4),
        io.Boolean.Input("vlm_reference", default=True),
        io.Combo.Input("composite", options=["keep original", "raw"], default="keep original"),
    ]


def _paint(g, pipe, image, mask, w):
    unpacked = g.node("LCPipeOut", pipe=pipe)
    return g.node(
        "LCKrea2AnyPaint", model=unpacked.out(PO_MODEL), clip=unpacked.out(PO_CLIP), vae=unpacked.out(PO_VAE),
        image=image, mask=mask, prompt=w["prompt"], lora=w["lora"], lora_strength=w["lora_strength"],
        seed=w["seed"], steps=w["steps"], sampler_name=w["sampler_name"], scheduler=w["scheduler"],
        crop_to_mask=w["crop_to_mask"], padding=w["padding"], inpaint_resolution=w["inpaint_resolution"],
        boundary_px=w["boundary_px"], vlm_reference=w["vlm_reference"], composite=w["composite"],
    )


def _finish(g, pipe, before, painted):
    out_pipe = g.node("LCPipeEdit", pipe=pipe, image=painted.out(0)).out(0)
    compared = compare_node(g, before, painted.out(0))
    return io.NodeOutput(out_pipe, compared.out(0), painted.out(1), expand=g.finalize())


class ApexInpaint(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="ApexInpaint", display_name="APEX Inpaint", category="APEX/Edit",
            description="Repaint a masked area with Lonecatone's Krea 2 AnyPaint. White = repaint, black = keep.",
            inputs=[PIPE.Input("pipe"), io.Image.Input("image", optional=True,
                                                        tooltip="Optional. Empty = the picture inside the pipe."),
                    io.Mask.Input("mask", tooltip="White paints, black keeps. From APEX Mask, the SAM mask or the mask editor."),
                    *_anypaint_common("Describe what should appear inside the masked area, in the context of the whole image.",
                                      24120412, True)],
            outputs=[PIPE.Output("pipe"), io.Image.Output("image"), io.Mask.Output("mask")],
            enable_expand=True,
            is_output_node=True,
        )

    @classmethod
    def execute(cls, pipe, mask, image=None, **w):
        require_upstream("LCPipeOut", "LCPipeEdit", "LCKrea2AnyPaint", "LCBatchImageComparer")
        g = GraphBuilder()
        before = pipe_image(g, pipe, image)
        return _finish(g, pipe, before, _paint(g, pipe, before, mask, w))


class ApexOutpaint(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="ApexOutpaint", display_name="APEX Outpaint", category="APEX/Edit",
            description="Extend the canvas (Lonecatone's LC Image Outpaint) and fill the new area with Krea 2 AnyPaint.",
            inputs=[PIPE.Input("pipe"), io.Image.Input("image", optional=True,
                                                        tooltip="Optional. Empty = the picture inside the pipe."),
                    io.Float.Input("left", default=0.0, min=0.0, max=400.0, step=1.0, tooltip="Percent of the width."),
                    io.Float.Input("top", default=0.0, min=0.0, max=400.0, step=1.0),
                    io.Float.Input("right", default=50.0, min=0.0, max=400.0, step=1.0),
                    io.Float.Input("bottom", default=0.0, min=0.0, max=400.0, step=1.0),
                    io.Combo.Input("aspect", options=["free", "original", "1:1", "4:3", "3:2", "16:9", "3:4", "2:3", "9:16"],
                                   default="free"),
                    io.Combo.Input("snap_to", options=["1", "8", "16", "32", "64"], default="8"),
                    io.Float.Input("max_megapixels", default=2.0, min=0.0, max=64.0, step=0.1),
                    *_anypaint_common("Continue the scene naturally beyond the original frame, keeping its subject, style, colors and lighting.",
                                      24120413, False)],
            outputs=[PIPE.Output("pipe"), io.Image.Output("image"), io.Mask.Output("mask")],
            enable_expand=True,
            is_output_node=True,
        )

    @classmethod
    def execute(cls, pipe, left, top, right, bottom, aspect, snap_to, max_megapixels, image=None, **w):
        require_upstream("LCImageOutpaint", "LCPipeOut", "LCPipeEdit", "LCKrea2AnyPaint", "LCBatchImageComparer")
        g = GraphBuilder()
        before = pipe_image(g, pipe, image)
        canvas = g.node("LCImageOutpaint", image=before, block=False, hold_mask=True, left=left, top=top,
                        right=right, bottom=bottom, aspect=aspect, snap_to=snap_to, max_megapixels=max_megapixels)
        return _finish(g, pipe, before, _paint(g, pipe, canvas.out(0), canvas.out(1), w))


class ApexIdentityEdit(io.ComfyNode):
    """Wired like Lonecatone's "Identity Edit & Head Swap" workflow (Krea2 Edit patch + grounded encode)."""

    @classmethod
    def define_schema(cls):
        edit_loras = [v for v in choices("LoraLoaderModelOnly", "lora_name") if "identity_edit" in v.lower()]
        selected = next((v for v in edit_loras if "v2" in v.lower()), edit_loras[0] if edit_loras else
                        "UNAVAILABLE · no local identity-edit LoRA")
        return io.Schema(
            node_id="ApexIdentityEdit", display_name="APEX Identity Edit · Head Swap", category="APEX/Edit",
            description="Swap or restyle an identity with Krea 2 Identity Edit (needs comfyui-krea2edit).",
            inputs=[
                PIPE.Input("pipe"),
                io.Image.Input("image", display_name="Target image", optional=True,
                               tooltip="Optional. Empty = the picture inside the pipe."),
                io.Image.Input("identity_reference", display_name="Identity reference"),
                io.String.Input("prompt", default="Replace the masked subject identity while preserving the target pose, framing, lighting, and background.", multiline=True),
                io.Combo.Input("edit_lora", options=edit_loras or [selected], default=selected),
                io.Float.Input("edit_lora_strength", default=1.0, min=0.0, max=2.0, step=0.05),
                io.Float.Input("identity_strength", default=4.0, min=0.0, max=20.0, step=0.1),
                io.Float.Input("scene_strength", default=1.0, min=0.0, max=20.0, step=0.1),
                io.Combo.Input("fit_mode", options=choices("Krea2EditModelPatch", "fit_mode", fallback=("fit", "crop (legacy)")), default="fit"),
                io.Combo.Input("ref_position", options=choices("Krea2EditModelPatch", "ref_position", fallback=_REF_POS), default="aligned (trained)"),
                io.Combo.Input("ref_position_a", options=choices("Krea2EditModelPatch", "ref_position_a", fallback=_REF_POS), default="aligned (trained)"),
                io.Int.Input("width", default=768, min=256, max=2048, step=16),
                io.Int.Input("height", default=1024, min=256, max=2048, step=16),
                io.Int.Input("seed", default=24120414, min=0, max=18446744073709551615, control_after_generate=True),
                io.Int.Input("steps", default=10, min=1, max=100),
                io.Int.Input("detailer_steps", default=4, min=1, max=100),
                io.Float.Input("cfg", default=1.0, min=0.0, max=20.0, step=0.1),
                io.Combo.Input("sampler_name", options=sampler_names(), default="euler"),
                io.Combo.Input("scheduler", options=scheduler_names(), default="normal"),
                io.Boolean.Input("speed_boost", default=True),
                io.Int.Input("grounding_px", default=768, min=0, max=4096, step=64),
                io.String.Input("lora_rows", default="[]", multiline=True, optional=True),
                io.String.Input("system_prompt", default="", multiline=True, optional=True),
                io.Mask.Input("ref_boost_mask", optional=True, display_name="Identity focus mask"),
            ],
            outputs=[PIPE.Output("pipe"), io.Image.Output("image")],
            enable_expand=True,
            is_output_node=True,
        )

    @classmethod
    def execute(cls, pipe, identity_reference, prompt, edit_lora, edit_lora_strength, identity_strength,
                scene_strength, fit_mode, ref_position, ref_position_a, width, height, seed, steps,
                detailer_steps, cfg, sampler_name, scheduler, speed_boost, grounding_px,
                image=None, lora_rows="[]", system_prompt="", ref_boost_mask=None):
        require_upstream("Krea2EditModelPatch", "Krea2EditGroundedEncode", "LCPipeOut", "LCPipeEdit",
                         "LCLoraLoader", "LCSpeedBoostKSampler", "ConditioningZeroOut", "LCBatchImageComparer")
        if unavailable_value(edit_lora):
            raise RuntimeError("APEX Identity Edit needs the Krea 2 identity-edit LoRA in your loras folder.")
        g = GraphBuilder()
        p = g.node("LCPipeOut", pipe=pipe)
        target = pipe_image(g, pipe, image)
        vae = p.out(PO_VAE)
        latent = g.node("EmptySD3LatentImage", width=width, height=height, batch_size=1)
        src_a = g.node("VAEEncode", pixels=target, vae=vae)
        src_b = g.node("VAEEncode", pixels=identity_reference, vae=vae)
        base = g.node("LoraLoaderModelOnly", model=p.out(PO_MODEL), lora_name=edit_lora, strength_model=edit_lora_strength)
        patch = dict(model=base.out(0), source_latent=src_a.out(0), source_latent_b=src_b.out(0),
                     ref_boost=identity_strength, ref_boost_a=scene_strength, fit_mode=fit_mode, vae=vae,
                     source_image=target, source_image_b=identity_reference, target_latent=latent.out(0),
                     ref_position=ref_position, ref_position_a=ref_position_a)
        if ref_boost_mask is not None:
            patch["ref_boost_mask"] = ref_boost_mask
        patched = g.node("Krea2EditModelPatch", **patch)
        styled = g.node("LCLoraLoader", model=patched.out(0), clip=p.out(PO_CLIP), lora_rows=prepare_loras(lora_rows)[0])
        positive = g.node("Krea2EditGroundedEncode", clip=styled.out(1), prompt=prompt, image=target,
                          image_b=identity_reference, grounding_px=grounding_px, system_prompt=system_prompt or "")
        negative = g.node("ConditioningZeroOut", conditioning=positive.out(0))
        cfg_node = g.node("LCSamplerConfigureSimple", total_steps=steps, detailer_steps=detailer_steps, denoise=1.0,
                          _gap1="", cfg=cfg, _gap2="", sampler_name=sampler_name, scheduler=scheduler)
        sampled = g.node(
            "LCSpeedBoostKSampler", model=styled.out(0), positive=positive.out(0), negative=negative.out(0),
            latent_image=latent.out(0), speed_boost=speed_boost, grow_at_step=4, _gap1="", seed=seed,
            steps=cfg_node.out(0), cfg=cfg_node.out(1), sampler_name=cfg_node.out(3), scheduler=cfg_node.out(4),
            denoise=cfg_node.out(2), _gap2="", start_at_step=0, end_at_step=10000, return_with_leftover_noise=False,
        )
        result = g.node("VAEDecode", samples=sampled.out(0), vae=vae).out(0)
        # the pipe keeps the original model/clip: later stages must not inherit the identity patch
        out_pipe = g.node("LCPipeEdit", pipe=pipe, image=result, width=width, height=height).out(0)
        compared = compare_node(g, target, result)
        return io.NodeOutput(out_pipe, compared.out(0), expand=g.finalize())
