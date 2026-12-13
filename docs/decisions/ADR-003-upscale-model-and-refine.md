# ADR-003: Upscale gains a model file choice and one refine mode

## Status
Accepted (2026-12-12). Two proposed modes cut: two-pass and downscale.

## Date
2026-12-12

## Context

The upscale stage runs only LC VOSR2, which suits photographs. `models/upscale_models/` on the user's install already holds `RealESRGAN_x4plus.pth` and `RealESRGAN_x4plus_anime_6B.pth`, so the user can already do better for anime art — if APEX lets them choose.

The brief also asks for texture preservation: a low-denoise refine, a two-pass upscale, a final downscale, or a feathered blend.

## Decision

Three appended inputs on `ApexUpscale`:

| Input | Options / range | Default |
|---|---|---|
| `upscale_model` | `— LC VOSR2 (today) —` + installed files from `folder_paths.get_filename_list("upscale_models")` | sentinel |
| `preserve` | `none (today)`, `refine` | `none` |
| `refine_denoise` | 0.0 – 1.0 | `0.0` = no pass |

- Sentinel → today's graph, unchanged (`LCVOSRUpscalePipe` + comparer).
- A file → `UpscaleModelLoader` → `ImageUpscaleWithModel`.
- `refine` → `VAEEncode` → `KSampler(denoise=refine_denoise)` → `VAEDecode`, using the pipe's positive, negative, seed, steps, cfg, sampler and scheduler read **by output name** through `output_index()`, not by hardcoded slot.
- Placeholder entries (`put_esrgan_and_other_upscale_models_here`) and non-model files are filtered out.
- The model actually used is reported (ADR-004).

## Why two-pass and downscale were cut

Both need the upscaler model's **native factor**, and no node reports it. Guessing 4x would silently change the output size for 2x models; running the model twice doubles the cost for a benefit nobody has measured yet. They stay deferred until a reliable factor source exists.

## Consequences

- A chosen model writes its picture back into the pipe (`LCPipeEdit`) before the comparer, so a stage placed after
  Upscale sees the new size, exactly as LC VOSR2 already did. Test: `test_a_chosen_model_puts_the_upscaled_picture_back_in_the_pipe`.
- One more opt-in path to test, no new dependency: all nodes are core ComfyUI.
- The refine pass can shift colour; it is off by default and the A/B matrix has a colour column.
- Lanco's `LC Skin Upscale` (mask + protect mask + feathered paste-back) is the natural next step for texture work, but it needs a matte to be useful; deferred.
