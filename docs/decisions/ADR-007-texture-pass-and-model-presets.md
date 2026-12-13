# ADR-007: a texture pass through LC Skin Upscale, and model presets by pattern

Date: 2026-12-14
Status: accepted

## Context

The 3.3 release let a user choose an upscale model, but every style still ran LC VOSR2, and nothing matched the
model to the art style. Two complaints followed:

1. The upscaler "changes the texture of the skin and all other textures too much", and works badly on anime and on
   3D renders.
2. A face pass redraws the area. When the redraw is wrong, the answer is a different strength, not a different
   method.

The two causes are different:

- **VOSR2 is a diffusion upscaler.** It re-samples the picture. Texture loss or texture invention is what it does.
  A CNN upscale model (`4x-UltraSharpV2`, `4x-AnimeSharp`, `4x_foolhardy_Remacri`) rebuilds instead. Model choice
  is therefore the fix for the upscale stage, not a setting.
- **A fix stage only has one method: redraw.** `LCSmartInpaintPipe` and `LCKrea2AnyPaint` both sample. There was no
  way to add detail to an area without re-imagining it.

## Decision

### 1. Model presets name a file, and never fetch one

`web/core/style.js` gives each style an `upscaler` block: a role, name patterns, `preserve` and `refine_denoise`.
`web/core/models.js` resolves the patterns against the combo's own installed list, ignoring folder, extension and
case, and rejecting the placeholder a models folder ships with (`put_…_here`). The resolved file is written to `upscale_model` when the
style is applied. Applying a style also records the previous values, so `Undo style` restores the user's own
upscaler.

When nothing matches, the sentinel stays and the fix card says which file the style wants, with the existing
Civitai search link (ADR-006). A silent fallback would hide the reason the art still looks wrong.

The recommended files, their licences and the reasoning are in `docs/models/README.md`. APEX downloads nothing and
lists nothing it cannot see in `models/upscale_models`.

### 2. A texture pass uses LC Skin Upscale, not a face-restore pack

New optional inputs on the four fix stages: `texture_model` (`— none (today) —` + installed upscale models) and
`texture_blend`. When a model is chosen, the expansion adds:

```
stage result + stage mask → UpscaleModelLoader → LCSkinUpscale(mode="detail 1x", transfer="detail band",
mask_source="input", blend=texture_blend, tile=512, overlap=32) → LCPipeEdit(image=…) → compare
```

`detail band` takes brightness detail only, eased off at the edges, so there is no colour shift and no structural
change. The pass costs one CNN run on a crop, not a sampler pass. It is off by default, and the graph is
byte-identical to 3.3 when it is off (test: `test_texture_is_off_by_default`).

The mask comes from whichever region path ran, so the pass works with SAM 3, with `Person mask · face`, and with a
wired mask.

### 3. CodeFormer, GFPGAN, GPEN and Impact FaceDetailer are out of scope

They are the stronger face restorers, but each needs a new node pack (`comfyui-reactor-node`, `facerestore_cf`, the
Impact Pack) and a `models/facerestore_models` folder. This release adds no dependency: LC123 is already required.
The user's installed `ultralytics/bbox/face_yolov8*.pt` files are also unusable without the Impact Pack.

### 4. No fix-model swap

`LCKrea2AnyPaint` accepts `model`, `clip` and `vae`, so a different checkpoint *could* redraw the area. It also
applies the AnyPaint LoRA, which is trained for Krea 2 only. Pointing it at another checkpoint would either fail or
silently degrade, so the release does not offer it.

## Consequences

- A user with only `RealESRGAN_x4plus*.pth` installed still gets a working Anime and Photo style: those files match
  the patterns. Installing `4x-AnimeSharp.pth` sharpens the anime result; the card asks for it by name.
- Applying a style now writes the upscale card too. The message on the Canvas still counts fix cards, and Undo
  restores the upscale values with the rest.
- The texture pass is manual per card; no profile turns it on. The A/B matrix has rows for it so a GPU run can
  decide whether that should change.
- Every new input is appended last and optional, so a workflow saved before 3.4 loads and runs unchanged.
