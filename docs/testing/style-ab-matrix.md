# Style × method A/B matrix (manual, blank on purpose)

No entry in this file is a result. Every result cell is empty because no run has been made. Fill the cells after you look at real outputs on a GPU.

Rules for a useful run:
- Same seed, same prompt, same canvas size in both columns.
- One change at a time. If both the fix and the upscale change, you learn nothing.
- Note the file names APEX reports in "Ran with" and in the console.

## A. Face fix and eye fix

| Style | Method | Face fix | Eye fix | Your rating (1-5) | Skin / line-art damage? | Notes |
|---|---|---|---|---|---|---|
| Photoreal | old | denoise 0.15, SAM 3 "Face" | denoise 0.15, SAM 3 "Eyes" | | | |
| Photoreal | new (profile) | profile values, see "Ran with" | profile values | | | |
| Photoreal | new (mask) | wired mask, denoise 0.15 | wired mask | | | |
| Anime / illustration | old | denoise 0.15, SAM 3 "Face" | denoise 0.15 | | | |
| Anime / illustration | new (profile) | profile values | profile values | | | |
| Anime / illustration | new (mask) | wired mask | wired mask | | | |
| Semi-real / 2.5D | old | | | | | |
| Semi-real / 2.5D | new (profile) | | | | | |
| Painterly / stylized | old | | | | | |
| Painterly / stylized | new (profile) | | | | | |
| Cartoon / 3D render | old | | | | | |
| Cartoon / 3D render | new (profile) | | | | | |

## B. Upscale

| Style | Method | Model actually used | Preserve | Scale | Your rating (1-5) | Added texture? | Line art kept? | Colour shift? |
|---|---|---|---|---|---|---|---|---|
| Photoreal | old | LC VOSR2 | none | 2x | | | | |
| Photoreal | new | RealESRGAN_x4plus.pth | none | — | | | | |
| Photoreal | new | RealESRGAN_x4plus.pth | refine 0.20 | — | | | | |
| Anime / illustration | old | LC VOSR2 | none | 2x | | | | |
| Anime / illustration | new | RealESRGAN_x4plus_anime_6B.pth | none | — | | | | |
| Anime / illustration | new | RealESRGAN_x4plus_anime_6B.pth | refine 0.20 | — | | | | |
| Semi-real / 2.5D | old | LC VOSR2 | none | 2x | | | | |
| Semi-real / 2.5D | new | | | | | | | |
| Painterly / stylized | old | LC VOSR2 | none | 2x | | | | |
| Painterly / stylized | new | | | | | | | |
| Cartoon / 3D render | old | LC VOSR2 | none | 2x | | | | |
| Cartoon / 3D render | new | | | | | | | |

Models installed at the time of writing (read from `Comfy-Desktop/ComfyUI-Installs/ApexComfyUI/ComfyUI/models`): `upscale_models/RealESRGAN_x4plus.pth`, `upscale_models/RealESRGAN_x4plus_anime_6B.pth`. Fill the "new" rows only with files that exist on your machine.

## C. Regression: defaults must not move

| Check | Expected | Observed |
|---|---|---|
| Load `workflows/APEX_Full_Workflow.json` from 3.2.7 | Loads with no error; new inputs at defaults | |
| Run Face Fix with every new input untouched | Same graph and numbers as 3.2.7 | |
| Run Upscale with every new input untouched | LC VOSR2, 2x, same as 3.2.7 | |
| Reload a workflow saved by 3.3.0 | Style chip shows the saved style, or `edited` | |
| Turn on `Keep a baseline`, then run the stage once more | the same file name for the same seed: no second copy piles up | |

## D. Manual test checklist

| # | Step | Expected | Result |
|---|---|---|---|
| 1 | `python dev/run_tests.py` | all checks pass, count printed | |
| 2 | `python dev/harness/run_ui_check.py <dir>` | exits 0, no console errors | |
| 3 | Canvas → Generate with a checkpoint after it | card shows "Ran with" | |
| 4 | Face Fix with a wired mask | no SAM 3 model needed; card says which path ran | |
| 4b | Load a pre-3.3 workflow in real ComfyUI (the shipped JSON files were not regenerated) | loads with no validation error; the new inputs show their defaults | |
| 4c | Face Fix with `Detector = Person mask · face` where the segformer/vitmatte models are missing | runs through SAM 3 and "Ran with" says it fell back | |
| 5 | Upscale with an anime model file | card names that file | |
| 6 | Upscale with `preserve = refine`, denoise 0.2 | extra time, no error | |
| 7 | Apply a style, then Undo | every touched value returns | |
| 8 | Apply a style, edit one value, reload | chip says "edited" | |
| 9 | Ctrl+B a fix card | banner shows, no run | |
| 10 | Save with APEX Save | PNG still carries prompt and workflow credit | |
| 11 | Turn on `Keep a baseline` on Face Fix, run it | `output/APEX/ab/ApexFaceFix_<seed>.png` exists and carries the prompt | |
| 12 | Library → **Compare…** on one picture, then open another | both pictures show with the divider; Clear compare removes it | |
| 13 | Upscale → **Find it on Civitai** | a browser tab opens on civitai.com, filtered to upscalers; no download starts in ComfyUI | |
