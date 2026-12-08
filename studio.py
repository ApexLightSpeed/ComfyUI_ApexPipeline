"""APEX Studio: one LCOptimizerPipe-backed model/profile surface."""

from __future__ import annotations

from comfy_api.latest import io
from comfy_execution.graph_utils import GraphBuilder

from .common import OPTIMIZER_KEYS, PIPE, profile_controls, require_upstream


class ApexStudio(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="ApexStudio",
            display_name="APEX Studio · Models",
            category="APEX/Studio",
            description="Pick models and machine-aware speed-ups. Runs Lonecatone's LC Model Optimizer (pipe) unchanged.",
            inputs=profile_controls(),
            outputs=[PIPE.Output("pipe"), io.String.Output("summary")],
            enable_expand=True,
        )

    @classmethod
    def execute(cls, **kw):
        require_upstream("LCOptimizerPipe")
        graph = GraphBuilder()
        optimized = graph.node("LCOptimizerPipe", **{k: kw[k] for k in OPTIMIZER_KEYS})
        # LCOptimizerPipe outputs: pipe, model, clip, vae, summary
        return io.NodeOutput(optimized.out(0), optimized.out(4), expand=graph.finalize())
