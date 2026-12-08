"""APEX Vision prompt assistance through registered LC Vision nodes."""

from __future__ import annotations

from comfy_api.latest import io
from comfy_execution.graph_utils import GraphBuilder

from .common import VISION_MODEL, choices, require_upstream, unavailable_value


class ApexVisionPrompt(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        models = choices("LCVisionLoader", "model_name", local_only=True)
        model_default = models[0] if models else "UNAVAILABLE · no local Vision GGUF + mmproj pair"
        return io.Schema(
            node_id="ApexVisionPrompt", display_name="APEX Vision · Prompt Assist", category="APEX/Studio",
            description="Enhances prompts with Lonecatone's local LC Vision loader and prompt enhancer.",
            inputs=[
                io.String.Input("prompt_text", default="", multiline=True),
                io.Combo.Input("preset", options=choices("LCVisionPromptEnhancer", "preset", fallback=("Enhance",)), default="Enhance"),
                io.Combo.Input("style_tag", options=choices("LCVisionPromptEnhancer", "style_tag", fallback=("None",)), default="Noir" if "Noir" in choices("LCVisionPromptEnhancer", "style_tag") else "None"),
                io.Combo.Input("model_name", options=models or [model_default], default=model_default),
                io.Combo.Input("device", options=choices("LCVisionLoader", "device", fallback=("auto", "cuda", "cpu")), default="auto"),
                io.Int.Input("n_gpu_layers", default=-1, min=-1, max=999),
                io.Int.Input("n_ctx", default=8192, min=4096, max=32768, step=4096),
                io.Int.Input("n_batch", default=512, min=32, max=4096, step=32),
                io.Int.Input("max_tokens", default=512, min=32, max=4096, step=32),
                io.Float.Input("temperature", default=0.7, min=0.0, max=2.0, step=0.05),
                io.Float.Input("top_p", default=0.9, min=0.0, max=1.0, step=0.01),
                io.Int.Input("seed", default=24120416, min=0, max=18446744073709551615, control_after_generate=True),
                io.Image.Input("image_1", optional=True, display_name="Reference image 1"),
                io.Image.Input("image_2", optional=True, display_name="Reference image 2"),
                io.String.Input("custom_system_prompt", default="", multiline=True, optional=True),
            ],
            outputs=[io.String.Output("text")], enable_expand=True,
        )

    @classmethod
    def execute(cls, prompt_text, preset, style_tag, model_name, device, n_gpu_layers, n_ctx,
                n_batch, max_tokens, temperature, top_p, seed, image_1=None, image_2=None,
                custom_system_prompt=""):
        require_upstream("LCVisionLoader", "LCVisionPromptEnhancer")
        if unavailable_value(model_name):
            raise RuntimeError("APEX Vision Prompt Assist needs a local LC Vision GGUF model and matching mmproj file. APEX will not download a model implicitly.")
        graph = GraphBuilder()
        loaded = graph.node(
            "LCVisionLoader", model_name=model_name, device=device,
            n_gpu_layers=n_gpu_layers, n_ctx=n_ctx, n_batch=n_batch,
        )
        args = dict(
            vision_model=loaded.out(0), prompt_text=prompt_text, preset=preset,
            style_tag=style_tag, max_tokens=max_tokens, temperature=temperature,
            top_p=top_p, repetition_penalty=1.05, seed=seed,
            custom_system_prompt=custom_system_prompt,
        )
        if image_1 is not None:
            args["image_1"] = image_1
        if image_2 is not None:
            args["image_2"] = image_2
        enhanced = graph.node("LCVisionPromptEnhancer", **args)
        return io.NodeOutput(enhanced.out(0), expand=graph.finalize())
