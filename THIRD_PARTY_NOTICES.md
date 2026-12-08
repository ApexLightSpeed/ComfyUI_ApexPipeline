# Third-party notices

APEX's own code, interface and artwork are MIT (see `LICENSE`).

**APEX is an interface over Lonecatone's ComfyUI nodes.** It copies none of his source. Every APEX node expands at run
time into his registered node classes, wired the way his own reference workflows wire them, so his algorithms and speed
paths run unmodified. Please credit and support his work: <https://github.com/lonecatone23>.

| Component | License | How APEX uses it |
|---|---|---|
| ComfyUI (Comfy Org) | GPL-3.0 | Host runtime. Public APIs and node registry only; no source copied. |
| Lonecatone23 · ComfyUI_LC123_nodes (v1.58.1 supplied) | MIT per `pyproject.toml` (the supplied archive has no standalone LICENSE file) | Required. Called by node ID (LCOptimizerPipe, LCPipeOut, LCPipeEdit, LCLoraLoader, LCPromptToConditioning(Zero), LCSamplerConfigureSimple, LCSpeedBoostKSampler, LCGate, LCBatchImageComparer, LCSaveImage, LCSaveImageMetadata). |
| Lonecatone23 · ComfyUI_LC_MaskMaker_nodes (v0.29.26) | MIT | Required. LCSmartInpaintPipe, LCKrea2AnyPaint, LCImageOutpaint, LCVOSRUpscalePipe, LCSegmentAnything. |
| Lonecatone23 · ComfyUI_LC_Vision_nodes (v1.6.46) | MIT | Optional (APEX Vision Prompt). |
| comfyui-krea2edit (v2.0.0) | Apache-2.0 | Optional (APEX Identity Edit). Krea 2 Identity Edit LoRA weights keep the Krea 2 Community License. |
| Krea 2 Raw / Turbo weights | Krea 2 Community License | User-installed; commercial-use conditions apply. |
| Krea 2 AnyPaint LoRA | Krea 2 Community License | User-installed. License files: `docs/licenses/krea2-anypaint/`. |
| VOSR 2.0 upscaler bundle | Apache-2.0 (per LC MaskMaker vendor NOTICE) | User-installed. Copies: `docs/licenses/vosr2/`. |
| SAM 3 / 3.1 weights | SAM License | User-installed. |
| Qwen3-VL text encoder weights | Apache-2.0 | User-installed. |
| LC Vision GGUF + mmproj | Apache-2.0 as listed by the repository | Optional, not installed. Notes: `docs/licenses/lc-vision-qwen3vl/`. |

No model weights are bundled or downloaded by APEX. Entries Lonecatone's optimizer marks "Download" fetch only if you pick them.
