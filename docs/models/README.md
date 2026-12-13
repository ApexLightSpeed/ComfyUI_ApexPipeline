# Which upscale model for which art style

APEX ships no model and downloads none. This page names the files to install and says why each one is there.

## Why the default upscaler is not always the right one

LC VOSR2 (the `— LC VOSR2 (today) —` entry) is a **diffusion** upscaler. It re-samples the picture through a
model, so it rebuilds every texture in the frame: skin, cloth, hair, line art. On a photograph that is the point.
On anime, a flat-shaded render or a painting it can flatten line art, invent grain where there was none, and make
skin look plastic.

An **upscale model file** (every other entry in `Upscale model`) is a CNN. It reconstructs the picture instead of
re-imagining it, and each file was trained on one kind of image. Matching the file to the art style is the single
biggest quality lever here — bigger than denoise, bigger than the prompt.

Put the files in `ComfyUI/models/upscale_models/`. The combo lists what is installed; a style picks the first file
whose name matches its pattern.

## The set

| Role | File | Why | Licence |
|---|---|---|---|
| Anime / illustration | `4x-AnimeSharp.pth` | keeps line art crisp and does not crunch flat colour | CC BY-NC-SA 4.0 |
| Anime, light | `RealESRGAN_x4plus_anime_6B.pth` | 18 MB, fast, stable; a safe fallback | BSD-3-Clause |
| Photo | `4x-UltraSharpV2.pth` | texture without the etched look of v1 | CC BY-NC-SA 4.0 |
| Photo, texture | `4x_foolhardy_Remacri.pth` | the best weave and pore recovery | CC BY-NC-SA 4.0 |
| 3D render / clean CGI | `4x-UltraSharpV2.pth` or `4x-Nomos2_hq_dat2.pth` | clean edges, no invented grain | CC BY-NC-SA 4.0 / CC BY 4.0 |
| Face detail band | `4x-UltraSharpV2.pth`, or `4xFaceUpSharpDAT.pth` | detail pass at 1x | as above |

`4x-UltraSharp` (v1) is **not** recommended: it over-sharpens line art and adds a grid on soft edges. VOSR2 stays
the default and keeps working exactly as before.

Licences are the author's. Several are non-commercial (CC BY-NC-SA): check them before you sell an output.
`RealESRGAN` is BSD-3. APEX links to Civitai's upscaler search on the card; it does not fetch or download anything.

## What each style asks for

| Style | Upscale model | Preserve texture | Texture pass |
|---|---|---|---|
| Photo | `4x-UltraSharpV2.pth` | refine 0.20 | off |
| Photo · gentle | `4x-UltraSharpV2.pth` | refine 0.15 | off |
| Anime | `4x-AnimeSharp.pth`, else `RealESRGAN_x4plus_anime_6B.pth` | none | off |
| Painterly | `4x_foolhardy_Remacri.pth` | refine 0.15 | off |
| 3D render | `4x-UltraSharpV2.pth` | refine 0.15 | off |

The numbers are starting points, not measurements. Nothing in this table was measured on a GPU.

## The texture pass

`Face texture model` on a fix card runs LC Skin Upscale over the mask that stage already found. It takes only the
model's brightness detail, at the same size, and eases off at the edges and in deep shadow. No colour shift, no
redraw, no second sampler. Use a face-trained file (`4xFaceUpSharpDAT.pth`) or the same file as your upscale model.

Turn it on when the fix itself looks right but the skin is too smooth. Turn `Texture strength` down if it looks
grainy. It is off by default for every style.

## If a style cannot find its file

The style leaves `— LC VOSR2 (today) —` in place and the fix card says, for example, *Anime wants
4x-AnimeSharp.pth. Not installed.* — with a Civitai search link. Nothing falls back in silence.
