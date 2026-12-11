"""APEX Canvas: text-to-image, wired exactly like Lonecatone's Simple Krea 2 workflow.

Reference path (03_REFERENCE_WORKFLOWS/Simple Krea2 V6.0):
  LC Model Optimizer -> ModelSamplingAuraFlow(shift 4, flow) -> LC LoRA Loader
  -> LC Prompt to Conditioning + Zero -> LC Sampler Configure (Simple) -> LC Speed Boost KSampler
  -> VAE Decode -> LC Pipe Edit (so every later stage can ride the same pipe)
"""

from __future__ import annotations

import logging

from comfy_api.latest import io
from comfy_execution.graph_utils import GraphBuilder

from .common import PIPE, require_upstream, sampler_names, scheduler_names
from .loras import prepare as prepare_loras
from .output import add_draft_save, stamp_workflow_credit

log = logging.getLogger("APEX")


class ApexCanvas(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="ApexCanvas",
            display_name="APEX Canvas · Generate",
            category="APEX/Canvas",
            description="Prompt -> image through Lonecatone's Speed Boost sampler. Connect APEX Studio's pipe.",
            inputs=[
                PIPE.Input("pipe", display_name="Studio pipe"),
                io.String.Input("prompt", default="a candid portrait photograph, soft window light, natural skin texture, 85mm", multiline=True),
                io.String.Input("negative_prompt", default="", multiline=True, optional=True,
                                tooltip="Leave empty for Krea 2 (cfg 1 uses a zeroed negative, like Lonecatone's workflow)."),
                io.String.Input("lora_rows", default="[]", multiline=True, optional=True,
                                tooltip="LC LoRA Loader rows as JSON [{on,lora,strength}]. The APEX LoRA stack edits this."),
                io.Int.Input("seed", default=24120411, min=0, max=18446744073709551615, control_after_generate=True),
                io.Int.Input("width", default=1024, min=256, max=4096, step=16),
                io.Int.Input("height", default=1024, min=256, max=4096, step=16),
                io.Int.Input("steps", default=12, min=1, max=200,
                             tooltip="Lonecatone's Simple Krea 2 workflow uses 12."),
                io.Int.Input("detailer_steps", default=9, min=1, max=200,
                             tooltip="Steps handed to the face/eye/hand detailers (their denoise is a fraction of this). "
                                     "Lonecatone's workflow uses 9."),
                io.Float.Input("cfg", default=1.0, min=0.0, max=100.0, step=0.1),
                io.Combo.Input("sampler_name", options=sampler_names(), default="euler"),
                io.Combo.Input("scheduler", options=scheduler_names(), default="simple"),
                io.Boolean.Input("speed_boost", default=True,
                                 tooltip="On = Speed Boost picks the switch step itself (about 2x faster). "
                                         "Off = use 'grow at step' below."),
                io.Int.Input("grow_at_step", default=4, min=0, max=200,
                             tooltip="Only used when Speed Boost is off. 0 = plain KSampler."),
                io.Float.Input("flow_shift", default=4.0, min=0.0, max=100.0, step=0.05,
                               tooltip="ModelSamplingAuraFlow shift. 4 is what Lonecatone uses in front of Krea 2 / Krealism. "
                                       "0 = do not patch (use the model's own value)."),
                io.Boolean.Input("save_drafts", default=True, optional=True,
                                 tooltip="Save every Canvas picture to output/APEX/drafts so it shows in the APEX Library "
                                         "even if you pause here and never reach APEX Save."),
            ],
            outputs=[PIPE.Output("pipe"), io.Image.Output("image")],
            enable_expand=True,
            is_output_node=True,   # lets "Run to here" (and ComfyUI's per-node run) execute this step on its own
            hidden=[io.Hidden.extra_pnginfo],   # so drafts can carry the workflow credit like APEX Save does
        )

    @classmethod
    def execute(cls, pipe, prompt, seed, width, height, steps, detailer_steps, cfg, sampler_name, scheduler,
                speed_boost, grow_at_step, flow_shift, negative_prompt="", lora_rows="[]", save_drafts=True):
        require_upstream("LCPipeOut", "LCPipeEdit", "LCLoraLoader", "LCPromptToConditioningZero",
                         "LCPromptToConditioning", "EmptySD3LatentImage", "LCSamplerConfigureSimple",
                         "LCSpeedBoostKSampler", "VAEDecode", "PreviewImage")
        g = GraphBuilder()
        unpacked = g.node("LCPipeOut", pipe=pipe)
        model, clip, vae = unpacked.out(1), unpacked.out(2), unpacked.out(3)

        if flow_shift and flow_shift > 0:
            require_upstream("ModelSamplingAuraFlow")
            model = g.node("ModelSamplingAuraFlow", model=model, shift=flow_shift, sampling="flow").out(0)
        loras = g.node("LCLoraLoader", model=model, clip=clip, lora_rows=prepare_loras(lora_rows)[0])

        text = g.node("LCPromptToConditioningZero", clip=loras.out(1), string=prompt)
        positive, zero = text.out(0), text.out(1)
        if (negative_prompt or "").strip():
            negative = g.node("LCPromptToConditioning", clip=loras.out(1), string=negative_prompt).out(0)
        else:
            negative = zero

        latent = g.node("EmptySD3LatentImage", width=width, height=height, batch_size=1)
        cfg_node = g.node("LCSamplerConfigureSimple", total_steps=steps, detailer_steps=detailer_steps,
                          denoise=1.0, _gap1="", cfg=cfg, _gap2="", sampler_name=sampler_name, scheduler=scheduler)
        sampled = g.node(
            "LCSpeedBoostKSampler", model=loras.out(0), positive=positive, negative=negative,
            latent_image=latent.out(0), speed_boost=speed_boost, grow_at_step=grow_at_step,
            _gap1="", seed=seed, steps=cfg_node.out(0), cfg=cfg_node.out(1), sampler_name=cfg_node.out(3),
            scheduler=cfg_node.out(4), denoise=cfg_node.out(2), _gap2="", start_at_step=0,
            end_at_step=10000, return_with_leftover_noise=False,
        )
        image = g.node("VAEDecode", samples=sampled.out(0), vae=vae).out(0)

        # one pipe carries everything the later stages need (same slots Lonecatone's workflow fills)
        out_pipe = g.node(
            "LCPipeEdit", pipe=pipe, model_1=loras.out(0), clip_1=loras.out(1), vae_1=vae, image=image,
            width=width, height=height, positive_prompt=prompt, positive=positive,
            negative_prompt=negative_prompt or "", negative=negative, seed=seed, total_steps=cfg_node.out(0),
            cfg_1=cfg_node.out(1), denoise=cfg_node.out(2), sampler_name=cfg_node.out(3),
            scheduler=cfg_node.out(4), detailer_steps=cfg_node.out(5),
        ).out(0)

        g.node("PreviewImage", images=image)   # the Noir card shows this result
        if save_drafts:   # lets the library see this picture even if the run is paused before APEX Save
            try:
                stamp_workflow_credit(cls.hidden.extra_pnginfo)   # best-effort, same as APEX Save
            except Exception:
                pass
            try:
                add_draft_save(g, image, out_pipe)
            except Exception as error:   # a draft that cannot be saved must never fail the run
                log.warning("Canvas draft save skipped: %s", error)
        return io.NodeOutput(out_pipe, image, expand=g.finalize())
