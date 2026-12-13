<div align="center">

<img src="docs/img/banner.png" alt="APEX" width="100%">

<br>

![License: MIT](https://img.shields.io/badge/license-MIT-c9a65c?labelColor=0b0b10)
![ComfyUI custom nodes](https://img.shields.io/badge/ComfyUI-custom%20nodes-7c6ad6?labelColor=0b0b10)
![Krea 2](https://img.shields.io/badge/model-Krea%202-c9a65c?labelColor=0b0b10)
![Built on LC123](https://img.shields.io/badge/built%20on-Lonecatone's%20nodes-7c6ad6?labelColor=0b0b10)

**Generate, fix, inpaint, upscale. Stop at any step, redo just that step, keep going.**

[Install](#install) · [What's inside](#whats-inside) · [The iterate loop](#the-iterate-loop) · [Credits](#credits)

</div>

<br>

APEX is a dark, tidy interface for making images with Krea 2 in ComfyUI. You generate on one card, then fix faces, eyes and hands, inpaint, outpaint or upscale on the cards that follow. Every step has a before/after slider. If you don't like what Face Fix did, re-roll that one step. Everything before it stays exactly as it was.

> [!IMPORTANT]
> **APEX stands on Lonecatone's work.** There is no new image engine in here. Every APEX node expands into [Lonecatone's](https://github.com/lonecatone23) real nodes, wired the way his own reference workflows wire them, so his speed and his quality are what you get. APEX adds the interface, the step-by-step flow, a prompt library and a rating gallery. If APEX is useful to you, go and star his repos: [ComfyUI_LC123_nodes](https://github.com/lonecatone23/ComfyUI_LC123_nodes) and [ComfyUI_LC_MaskMaker_nodes](https://github.com/lonecatone23/ComfyUI_LC_MaskMaker_nodes).

<br>

## What you get

| You want to | In APEX |
|---|---|
| Generate | **Canvas**: prompt, size, seed, sampler and a LoRA stack with any number of rows, each one switchable |
| See what a fix changed | A draggable before/after slider on every fix, edit and upscale card |
| Stop, redo one step, carry on | **Pause after this step** and **Re-roll this stage** on each card, plus **Checkpoint** nodes between stages |
| Fix faces, eyes, hands | **Face Fix**, **Eye Fix**, **Hand Fix**, and a **Detailer** for anything you can name ("teeth", "jewelry") |
| Inpaint, outpaint, upscale | **Inpaint**, **Outpaint** and **Upscale** (the upscale protects areas you just redrew) |
| Keep your prompts | A prompt library with folders, tags, favourites and search. Open it with **Alt+L** |
| Rate your images | A gallery with stars, pick/reject, notes, collections, a **Duel** mode that ranks by Elo, and **Insights** on which model, sampler or LoRA earns your best scores |

APEX makes one outbound request. When you ask for a LoRA's real name, it sends that file's SHA-256 to Civitai and reads back the name, the version and the trigger words. Nothing else leaves your machine, and no picture is uploaded. You can point the lookup at a mirror with the `APEX_CIVITAI_API` setting.

<br>

## Install

You need [ComfyUI](https://github.com/comfyanonymous/ComfyUI) 0.26.0 or newer, with Krea 2 support, and [git](https://git-scm.com/downloads). The newer ComfyUI is needed because APEX uses the newer node interface. Open a terminal and run this from your ComfyUI folder:

```bash
cd custom_nodes
git clone https://github.com/lonecatone23/ComfyUI_LC123_nodes
git clone https://github.com/lonecatone23/ComfyUI_LC_MaskMaker_nodes
git clone https://github.com/ApexLightSpeed/ComfyUI_ApexPipeline zz_apex_pipeline
```

Then restart ComfyUI and hard-refresh the browser (Ctrl+F5).

**No terminal? Use the ZIP.** Download [apex.zip](https://github.com/ApexLightSpeed/ComfyUI_ApexPipeline/releases/latest/download/apex.zip), and unzip it into `custom_nodes`. The ZIP holds one folder, `apex`, with the files inside, so you end up with `custom_nodes/apex/__init__.py`. Do not unzip it into `custom_nodes/apex`, and do not make that folder first: you get `custom_nodes/apex/apex`, and ComfyUI does not see the nodes. Restart ComfyUI, then press Ctrl+F5 in the browser. To update, unzip the new `apex.zip` over the old folder.

> [!NOTE]
> Folder name: each route makes a different folder, and all of them work.
>
> | Route | Folder in `custom_nodes` | Rename it? |
> |---|---|---|
> | git clone above | `zz_apex_pipeline` | Yes, if you like |
> | The ZIP | `apex` | Yes, if you like |
> | ComfyUI Manager / Registry | `apex-pipeline` | No. Leave it as it is |
>
> The `zz_` in front only makes ComfyUI load APEX after Lonecatone's packs, which matters for one thing: Studio reads its model, text encoder and VAE lists when it loads, so those lists are empty if APEX loads first. Nothing else depends on the name. ComfyUI does not promise the order it loads packs in, so `zz_` is a tip, not a promise; a restart after Lonecatone's packs are installed also fixes it. If you already have the two Lonecatone packs, skip those two git lines.

<details>
<summary><b>Already installed something called APEX or Apex Pipeline?</b></summary>

<br>

Remove the old folder from `custom_nodes` first (`apex_workflow`, `ApexProduct`, `apex_pipeline`, `ComfyUI_ApexPipeline`, anything like that). Two copies register the same node names and ComfyUI will get confused.

This is a different pack from the earlier four-node Apex Pipeline. Workflows saved with the old one won't load here, so start from the ones in this repo.

</details>

<details>
<summary><b>Optional extras</b></summary>

<br>

```bash
cd custom_nodes
git clone https://github.com/lbouaraba/comfyui-krea2edit
git clone https://github.com/lonecatone23/ComfyUI_LC_Vision_nodes
git clone https://github.com/lonecatone23/comfyUI-BlackwellAttentionFix
```

| Pack | What it adds |
|---|---|
| `comfyui-krea2edit` | **Identity Edit / Head Swap** |
| `ComfyUI_LC_Vision_nodes` | **Vision Prompt**. It also needs a local LC Vision GGUF and its mmproj file |
| `comfyUI-BlackwellAttentionFix` | Stops an xformers crash in Identity Edit on RTX 50-series cards |

If any of these ships a `requirements.txt`, install it into the same Python environment ComfyUI uses. Restart ComfyUI afterwards.

</details>

<details>
<summary><b>Updating</b></summary>

<br>

```bash
cd custom_nodes/zz_apex_pipeline   # git install
# ZIP install? use: cd custom_nodes/apex
git pull
```

Manager installs update from Manager itself; only the git and ZIP installs use the two `cd` lines above. Restart ComfyUI and hard-refresh. Keep `ComfyUI_LC123_nodes` up to date too. APEX was built against version 1.58.x.

</details>

<details>
<summary><b>ComfyUI Manager / Registry</b></summary>

<br>

The ComfyUI Registry listing is `apex-pipeline`. Install it from ComfyUI Manager or with:

```bash
comfy node install apex-pipeline
```

If Manager does not show the current version yet, use the git commands above or the ZIP. If you install through Manager and your model dropdowns come up empty, restart ComfyUI once more. If they stay empty, use the git install instead and [open an issue](https://github.com/ApexLightSpeed/ComfyUI_ApexPipeline/issues) so I can fix the load order.

</details>

<details>
<summary><b>Your first run</b></summary>

<br>

1. Drag **`APEX_Full_Workflow.json`** onto ComfyUI. You'll find it in the `workflows/` folder inside the APEX folder in `custom_nodes`. If you just want to generate, `APEX_Generate.json` is the small one.
2. In **APEX Studio**, pick your own model, text encoder and VAE. The shipped workflows remember the Krea 2 Turbo file names from the machine they were built on, so yours may not match.
3. The fix nodes need a **SAM 3** file. Pick it in the "SAM 3 model" box.
4. Write a prompt in **Canvas** and press **Generate**. When you like the picture, press the padlock to lock its seed.

Canvas also saves each picture to `output/APEX/drafts`, so the library shows it even if you pause before the Save card. Only the newest 20 drafts are kept: older ones are removed automatically, except any you liked, rated, picked, tagged or put in a collection. Turn that off in the library under **Library settings → Remove old drafts automatically**; no node or workflow changes. Pictures you send through APEX Save are normal files and are never removed. Tap the heart next to Generate to keep a draft for good: liked pictures are never removed, and the library's **♥ Liked** filter lists them. Switch that off with **Save drafts to library** on Canvas. A draft carries the same full metadata as APEX Save (prompt, seed, sampler, model, VAE, LoRA hashes and the embedded workflow), so a draft you like can be published on Civitai as it is; the first draft with a big model is slow while its hash is made, then it is cached. APEX Save hashes your models and LoRAs by default so Civitai can link them (switch it off under Metadata on the Save card). In the library, **Delete** removes the selected images: click one, Ctrl-click or Shift-click for more, then press Delete.

Your library data (ratings, prompts, collections, thumbnails) lives in `ComfyUI/user/default/apex/`. Your images are never moved or copied.

</details>

<br>

## The iterate loop

This is the whole idea behind APEX.

1. Press **Generate** on Canvas. When you like the picture, lock the seed with the padlock.
2. On a fix card, say Face Fix, switch on **Pause after this step**, then press **Re-roll this stage**. Only that stage runs, and Studio and Canvas stay cached. Look at the slider. Repeat until it's right.
3. Switch Pause off and press **Run**. The run carries on down the chain.

The stage buttons keep your current picture on their own, because they lock Canvas to the seed of its last run.

<br>

## What's inside

<details>
<summary><b>The 16 nodes</b></summary>

<br>

| Group | Node | What it does |
|---|---|---|
| Studio | **APEX Studio · Models** | Loads your model, text encoder and VAE, and sets the speed profile |
| | **APEX Image In · Existing picture** | Brings any image into the chain so you can fix a picture you already have |
| | **APEX Vision · Prompt Assist** | Optional help writing a prompt from reference images |
| Canvas | **APEX Canvas · Generate** | Prompt, size, seed, sampler, style presets and the LoRA stack |
| | **APEX Mask · SAM 3** | Makes a mask from a word, like "hair" |
| Fix | **APEX Face Fix** | Finds faces with SAM 3 and redraws them gently |
| | **APEX Eye Fix** | Finds eyes and cleans them up |
| | **APEX Hand Fix** | Finds hands and redraws them. Hands usually need a higher denoise than faces |
| | **APEX Detailer · any target** | Type anything SAM 3 understands and redraw only that |
| Edit | **APEX Inpaint** | Repaint a masked area (uses Krea 2 AnyPaint) |
| | **APEX Outpaint** | Extend the picture past its edges |
| | **APEX Identity Edit · Head Swap** | Identity-preserving edits. Needs `comfyui-krea2edit` |
| Finish | **APEX Upscale · VOSR2** | Upscales and protects the areas you redrew |
| | **APEX Checkpoint · Hold / Continue** | Pause or carry on between stages without re-running them |
| | **APEX Preview** | Look at the current image |
| | **APEX Save** | Saves a PNG with your workflow and Civitai-style metadata |

</details>

<details>
<summary><b>New in 3.4: a model for each art style</b></summary>

<br>

Two new optional inputs on the fix cards. Left alone, you get exactly the 3.3 graph.

- **Why the upscaler changed your art.** LC VOSR2 is a diffusion upscaler: it re-samples the whole picture, so it rewrites skin, cloth and line texture. A CNN upscale model rebuilds the picture instead and keeps the style it was trained on. That is why an anime picture needs an anime model and a 3D render needs a clean one. `docs/models/README.md` lists the files and where each one goes.
- **A style now picks the upscaler.** Choosing Anime, Photo, Painterly or 3D render also sets `Upscale model` and `Preserve texture` to the file that suits it, if that file is installed. Nothing is downloaded. When the file is not installed the style leaves `— LC VOSR2 (today) —` and the fix card says, for example, *Anime wants 4x-AnimeSharp.pth. Not installed.* with a search link. Undo restores your own upscaler too.
- **A texture pass that does not redraw.** `Face texture model` on a fix card adds detail (pores, folds, line weight) to the area that stage found, at the same size, through LC Skin Upscale. It keeps brightness only, so there is no colour shift and the shape does not move. Off by default; `Texture strength` sets how much is kept.
- **"Ran with" names the texture model too**, when the pass runs.

Nothing here has been run on a GPU by the author of this change. Every cell it would fill is blank in `docs/testing/style-ab-matrix.md`.

</details>

<details>
<summary><b>New in 3.3: style-aware fix and upscale</b></summary>

<br>

Every new input is optional and appended last. Leave them alone and you get exactly the 3.2.7 graph and numbers.

- **Styles you can undo.** The Canvas card has one style picker: Photo, Photo · gentle, Anime, Painterly, 3D render and Custom. It sets the redraw strength and the short area prompt on the fix cards, never the graph. **Undo style** puts your own values back. If you edit a value afterwards, the card says *edited* and never re-applies the style. The values are starting points, not measurements: `docs/testing/style-ab-matrix.md` has blank cells for your own tests.
- **A style hint from the model name.** A small chip says, for example, *Model looks like Anime · use it*. It only suggests. Nothing changes until you click it, and you can dismiss it.
- **Where a fix stage looks.** `Detector` stays on *SAM 3 · words* by default. *Person mask · face* boxes the face with LC Person Mask instead. That needs the segformer and vitmatte models; without them the stage runs through SAM 3 and "Ran with" says it fell back. Wire a `mask` input to redraw exactly where you want, and the detector is not used.
- **The mask path needs one LoRA.** A wired mask or the person mask paints through LC Krea2 AnyPaint, so it needs an AnyPaint LoRA: any LoRA file with `anypaint` in its name. APEX finds it by file name. Without it the stage stops before the run with a message that names the missing file. The default SAM 3 path does not need it.
- **Keep a baseline.** Switch on `Keep a baseline` on a fix card to save the picture from before that stage to `output/APEX/ab/`. In the Library, press **Compare…** on one picture, then open another, to see the two side by side with the same slider.
- **Your own upscaler.** `Upscale model` picks any file in `models/upscale_models`; the default `— LC VOSR2 (today) —` keeps the old path. **Find it on Civitai** opens a civitai.com search filtered to upscalers. It is a link only: APEX sends nothing and downloads nothing. `Preserve texture = refine` adds one optional second pass; its default 0 turns it off.
- **What "Ran with" tells you.** Each fix and upscale card shows what the stage really used: the detector, the SAM 3 file or the AnyPaint LoRA, and the denoise. The same line goes to the console.

Nothing here has been run on a GPU by the author of this change. Judge the picture yourself with the before/after slider.

</details>

<details>
<summary><b>The 7 workflows</b></summary>

<br>

They're in the `workflows/` folder. Drag one onto ComfyUI.

| File | Use it to |
|---|---|
| `APEX_Generate.json` | Just generate and save. Three nodes |
| `APEX_Full_Workflow.json` | Generate, then Face, Eye and Hand Fix, upscale and save, with a checkpoint after each stage. Hand Fix is bypassed by default (Ctrl+B to turn it on) |
| `APEX_Fix_Existing_Image.json` | Load a picture you already have and fix its faces, eyes and hands. Hand Fix and Upscale start bypassed |
| `APEX_Inpaint.json` | Right-click Load Image, open the MaskEditor, paint what to change (white is repainted), then describe it |
| `APEX_Outpaint.json` | Extend an image |
| `APEX_Identity_Edit.json` | Identity Edit / head swap |
| `APEX_Upscale.json` | Upscale an existing image |

</details>

<details>
<summary><b>The library and gallery</b></summary>

<br>

Press **Alt+L**, or use the star tab in ComfyUI's sidebar.

- **Prompts:** folders, tags, favourites, search, import and export, and a one-click "use in Canvas".
- **Gallery:** stars, pick/reject, tags, notes and collections.
- **Duel:** two images, pick the better one, and APEX ranks everything with Elo.
- **Insights:** which model, sampler or LoRA earns your best scores.

Saved images show up after your first save with APEX Save.

</details>

<details>
<summary><b>Models and licenses</b></summary>

<br>

APEX bundles no model weights and downloads nothing. You install the models, and each one keeps its own license.

| Model | License |
|---|---|
| Krea 2 Raw / Turbo | Krea 2 Community License (commercial-use conditions apply) |
| Krea 2 AnyPaint LoRA | Krea 2 Community License |
| Krea 2 Identity Edit LoRA | Krea 2 Community License |
| Qwen3-VL text encoder | Apache-2.0 |
| VOSR 2.0 upscaler | Apache-2.0 |
| SAM 3 / 3.1 | SAM License |

APEX's own code, interface and artwork are MIT. Copies of the model licenses are in [`docs/licenses/`](docs/licenses), and the full list is in [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md).

The model pickers list only files that are actually installed, and you can browse into folders. Lonecatone's own built-in options (like "Recommended") sit behind a small **Show built-in options** toggle. Leave that off unless you want his optimizer to fetch a file for you.

</details>

<details>
<summary><b>Something's not working</b></summary>

<br>

**Nodes show up red or "missing".** Install `ComfyUI_LC123_nodes` and `ComfyUI_LC_MaskMaker_nodes`, then restart ComfyUI. The startup log shows what loaded. Look for lines starting with `[APEX]`.

**The model dropdowns are empty.** Studio reads those lists from Lonecatone's packs when APEX loads, so the packs must load first. Install `ComfyUI_LC123_nodes` and `ComfyUI_LC_MaskMaker_nodes`, then restart ComfyUI fully (a browser refresh isn't enough). If it still happens: for a git or ZIP install, rename the folder to `zz_apex_pipeline` and restart once. Do not rename a Manager install; update it from Manager instead.

**Two copies of APEX.** Delete the older one. See the note under Install.

**No before/after slider after a run.** Fixed in 3.2.3. If it still happens, open an issue with a screenshot.

**A small thumbnail still shows under a card.** Check the browser console for `[Apex]` errors and open an issue with a screenshot. It's meant to be hidden in both the classic and Nodes 2.0 interfaces.

**Face Fix or Eye Fix flattens skin, lips or freckles.** A detailer helps most when a face is small in the picture. On a close-up where the face is already sharp, it only redraws pixels that were fine. Bypass the card (Ctrl+B) for close-ups. If you do want the fix, try Canvas's **Photo · gentle** style preset, or lower **denoise** on the card to around 0.08, then compare with the slider.

**Crash in Identity Edit on an RTX 50-series card.** Install `comfyUI-BlackwellAttentionFix` from the optional extras.

**A LoRA seems to do nothing.** The console prints one line per LoRA each run (`APPLIED`, `OFF` or `MISSING`). A renamed or deleted file stops the run and names the file.

When you report a problem, include your ComfyUI version and the whole console traceback. Please leave out API keys and tokens.

</details>

<details>
<summary><b>How much of this has been tested</b></summary>

<br>

APEX is new, so here's the honest picture.

This release was checked without a GPU. It has not been run start to finish on every workflow on a machine with a GPU by the maintainer of this release, so treat your first run as a test: start with `APEX_Generate.json`, then add the fix cards one at a time.

Checked without a GPU:

- 3.2.4 keeps the before/after slider fix and the Registry security scan fix from 3.2.3. The slider fix is checked by tests of the graph wiring and of the event routing; it has not yet been watched on a real run.
- 3.2.5 fixes the workflow credit: `credit.json` and all seven workflows now name the real Civitai file id.
- 3.2.4 makes the library's file writes safer, makes the dev checks run on Windows too, and adds a check for the workflow credit in a saved PNG.
- The workflow credit in `credit.json` and in all seven workflows now points at the current APEX version page on Civitai. To prove a picture carries it, run `python dev/check_png_credit.py <png>` on the file.
- Every call APEX makes into Lonecatone's nodes was checked against their schemas (LC123 1.58.1, MaskMaker 0.29.26, Vision 1.6.46): input names, required inputs, combo values, number ranges, output slots and socket types.
- All seven workflows were checked for links, slots, types and widget order.
- The library (storage, ratings, Elo, collections, thumbnails, the path-traversal guard and every HTTP route) and "Reuse settings" have tests. The card layout is rendered headless and checked for console errors.

Less tested: the style presets (Photo, Anime, 3D) are starting points that haven't been tuned on many images, Identity Edit has had the least use, the Nodes 2.0 interface is newer than the classic one, and no workflow has been run start to finish on a GPU for this release. If something misbehaves, an [issue](https://github.com/ApexLightSpeed/ComfyUI_ApexPipeline/issues) with the console log helps a lot.

</details>

<br>

## A small request

Images saved with **APEX Save** (PNG, with *Embed workflow* on) carry the APEX workflow's Civitai reference. That reference points at the current APEX version page on Civitai, so it stays correct when the file changes, and Civitai can list the picture under *Resources used*. Please leave it in. JPEG and WebP can't carry a workflow, so they don't credit it. To see what an image really carries before you post it, run `python dev/png_report.py <image>`.

<br>

## Credits

APEX wouldn't exist without these people, and none of their code is copied here. It's all called through their own nodes.

| | Project | What APEX uses it for |
|---|---|---|
| **Lonecatone** ([lonecatone23](https://github.com/lonecatone23)) | [ComfyUI_LC123_nodes](https://github.com/lonecatone23/ComfyUI_LC123_nodes) | The model optimizer, the Speed Boost sampler, pipes, LoRA loader, before/after compare, and the metadata-aware image save |
| | [ComfyUI_LC_MaskMaker_nodes](https://github.com/lonecatone23/ComfyUI_LC_MaskMaker_nodes) | SAM 3 detailing, AnyPaint inpaint, outpaint and the VOSR2 upscaler |
| | [ComfyUI_LC_Vision_nodes](https://github.com/lonecatone23/ComfyUI_LC_Vision_nodes) | Vision Prompt (optional) |
| | [comfyUI-BlackwellAttentionFix](https://github.com/lonecatone23/comfyUI-BlackwellAttentionFix) | Keeps Identity Edit stable on RTX 50-series (optional) |
| **lbouaraba** | [comfyui-krea2edit](https://github.com/lbouaraba/comfyui-krea2edit) | Identity Edit / Head Swap (optional, Apache-2.0) |

And thanks to [Krea AI](https://www.krea.ai) for Krea 2, [Comfy Org](https://github.com/comfyanonymous/ComfyUI) for ComfyUI, Alibaba for Qwen3-VL, and Meta for SAM 3.

<br>

## License

APEX is MIT licensed. See [LICENSE](LICENSE). Lonecatone's packs, the model files and everything else listed in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) keep their own licenses.

<div align="center">
<br>
<sub>Made by ApexLightSpeed</sub>
</div>
