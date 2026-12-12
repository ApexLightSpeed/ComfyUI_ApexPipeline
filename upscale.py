"""APEX Upscale: Lonecatone's VOSR2 upscaler (pipe), which keeps the detailers' protect mask."""

from __future__ import annotations

import logging

from comfy_api.latest import io
from comfy_execution.graph_utils import GraphBuilder

from .common import PIPE, combo_input, compare_node, info_line, pipe_image, require_upstream

log = logging.getLogger("APEX")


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
            ],
            outputs=[PIPE.Output("pipe"), io.Image.Output("image"), io.Mask.Output("protected")],
            enable_expand=True,
            is_output_node=True,
        )

    @classmethod
    def execute(cls, pipe, upscale_by, seed, color_alignment, tile_size, vae_tile_size, image=None):
        require_upstream("LCVOSRUpscalePipe", "LCPipeOut", "LCBatchImageComparer")
        g = GraphBuilder()
        before = pipe_image(g, pipe, image)
        up = g.node("LCVOSRUpscalePipe", pipe=pipe, image=before, upscale_by=upscale_by, seed=seed,
                    color_alignment=color_alignment, tile_size=tile_size, vae_tile_size=vae_tile_size)
        compared = compare_node(g, before, up.out(1))
        line = info_line("Upscale", model="LC VOSR2", scale=upscale_by, color=color_alignment)
        log.info("[APEX] %s", line)
        return io.NodeOutput(up.out(0), compared.out(0), up.out(2), ui={"apex_info": [line]}, expand=g.finalize())
