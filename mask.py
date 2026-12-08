"""APEX SAM 3 mask surface backed by Lonecatone's LCSegmentAnything node."""

from __future__ import annotations

from comfy_api.latest import io
from comfy_execution.graph_utils import GraphBuilder

from .common import choices, first_option, require_upstream, unavailable_value


class ApexMask(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        sam3 = choices("LCSegmentAnything", "sam3_model", local_only=True)
        vitmatte = choices("LCSegmentAnything", "vitmatte_model", local_only=True)
        refine_options = ["none", "guided_filter"] + (["vitmatte"] if vitmatte else [])
        inputs = [
            io.Image.Input("image"),
            io.String.Input("prompt", default="person", multiline=True),
            io.Combo.Input("engine", options=["sam3"], default="sam3"),
            io.Combo.Input("sam3_model", options=sam3 or ["UNAVAILABLE · no local SAM 3 model"], default=sam3[0] if sam3 else "UNAVAILABLE · no local SAM 3 model"),
            io.Float.Input("sam3_threshold", default=0.5, min=0.0, max=1.0, step=0.01),
            io.Int.Input("max_objects", default=10, min=0, max=64),
            io.Combo.Input("refine", options=refine_options, default="none"),
        ]
        if vitmatte:
            inputs.append(io.Combo.Input("vitmatte_model", options=vitmatte, default=vitmatte[0]))
        inputs += [
            io.Float.Input("edge_erode", default=0.0, min=0.0, max=1024.0, step=0.5),
            io.Float.Input("edge_dilate", default=0.0, min=0.0, max=1024.0, step=0.5),
            io.Float.Input("black_point", default=0.0, min=0.0, max=0.999, step=0.001),
            io.Float.Input("white_point", default=1.0, min=0.001, max=1.0, step=0.001),
            io.Float.Input("max_megapixels", default=2.0, min=0.25, max=16.0, step=0.1),
            io.Combo.Input("preview_view", options=["mask", "cutout", "trimap"], default="mask"),
        ]
        return io.Schema(
            node_id="ApexMask", display_name="APEX Mask · SAM 3", category="APEX/Canvas",
            description="Text-guided segmentation through the registered Lonecatone LCSegmentAnything node.",
            inputs=inputs,
            outputs=[io.Image.Output("cutout"), io.Mask.Output("mask"), io.Mask.Output("raw_mask")],
            enable_expand=True,
        )

    @classmethod
    def execute(cls, image, prompt, engine, sam3_model, sam3_threshold, max_objects, refine,
                edge_erode, edge_dilate, black_point, white_point, max_megapixels, preview_view,
                vitmatte_model=None):
        require_upstream("LCSegmentAnything")
        if unavailable_value(sam3_model):
            raise RuntimeError("APEX SAM 3 Mask is not available yet: install a licensed SAM 3 model under ComfyUI models and restart ComfyUI.")
        if refine == "vitmatte" and (vitmatte_model is None or unavailable_value(vitmatte_model)):
            raise RuntimeError("VITMatte refinement requires a local VITMatte model. APEX will not choose download-only model entries.")
        graph = GraphBuilder()
        segmented = graph.node(
            "LCSegmentAnything", image=image, prompt=prompt, engine="sam3",
            dino_model=first_option("LCSegmentAnything", "dino_model"),
            sam_model=first_option("LCSegmentAnything", "sam_model"),
            sam3_model=sam3_model, threshold=0.3, sam3_threshold=sam3_threshold,
            max_objects=max_objects, refine=refine,
            vitmatte_model=vitmatte_model or first_option("LCSegmentAnything", "vitmatte_model"),
            edge_erode=edge_erode, edge_dilate=edge_dilate,
            black_point=black_point, white_point=white_point,
            max_megapixels=max_megapixels, preview_view=preview_view,
        )
        return io.NodeOutput(segmented.out(0), segmented.out(1), segmented.out(2), expand=graph.finalize())
