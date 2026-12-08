"""APEX Image In: bring any existing picture into the APEX pipe so Face/Eye/Hand Fix, Inpaint, Outpaint and Upscale
can work on it exactly as they do on a fresh generation."""

from __future__ import annotations

from comfy_api.latest import io
from comfy_execution.graph_utils import GraphBuilder

from .common import PIPE, PO_CLIP, PO_VAE, require_upstream, sampler_names, scheduler_names


class ApexImageIn(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="ApexImageIn", display_name="APEX Image In · Existing picture", category="APEX/Studio",
            description="Puts an existing image into the APEX pipe. Describe the picture (a short prompt is enough) so the "
                        "fix stages know the context; the sampler settings below are what those stages will use.",
            inputs=[
                PIPE.Input("pipe", display_name="Studio pipe"),
                io.Image.Input("image"),
                io.String.Input("prompt", default="", multiline=True,
                                tooltip="What the picture shows. Used as scene context by the fix stages."),
                io.Int.Input("seed", default=24120411, min=0, max=18446744073709551615, control_after_generate=True),
                io.Int.Input("steps", default=12, min=1, max=200),
                io.Int.Input("detailer_steps", default=9, min=1, max=200),
                io.Float.Input("cfg", default=1.0, min=0.0, max=100.0, step=0.1),
                io.Combo.Input("sampler_name", options=sampler_names(), default="euler"),
                io.Combo.Input("scheduler", options=scheduler_names(), default="simple"),
            ],
            outputs=[PIPE.Output("pipe"), io.Image.Output("image")],
            enable_expand=True,
        )

    @classmethod
    def execute(cls, pipe, image, prompt, seed, steps, detailer_steps, cfg, sampler_name, scheduler):
        require_upstream("LCPipeOut", "LCPipeEdit", "LCPromptToConditioningZero", "LCSamplerConfigureSimple")
        g = GraphBuilder()
        unpacked = g.node("LCPipeOut", pipe=pipe)
        text = g.node("LCPromptToConditioningZero", clip=unpacked.out(PO_CLIP), string=prompt or "")
        cfg_node = g.node("LCSamplerConfigureSimple", total_steps=steps, detailer_steps=detailer_steps, denoise=1.0,
                          _gap1="", cfg=cfg, _gap2="", sampler_name=sampler_name, scheduler=scheduler)
        out_pipe = g.node(
            "LCPipeEdit", pipe=pipe, vae_1=unpacked.out(PO_VAE), image=image, positive_prompt=prompt or "",
            positive=text.out(0), negative=text.out(1), seed=seed, total_steps=cfg_node.out(0), cfg_1=cfg_node.out(1),
            denoise=cfg_node.out(2), sampler_name=cfg_node.out(3), scheduler=cfg_node.out(4),
            detailer_steps=cfg_node.out(5),
        ).out(0)
        return io.NodeOutput(out_pipe, image, expand=g.finalize())
