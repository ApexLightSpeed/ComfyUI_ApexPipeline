# Changelog

## 3.4.0

A model-per-style release. Two new inputs on the fix cards are optional and come last, so a saved workflow loads and runs exactly as before.

- **A style picks the upscaler.** Each style profile now names an upscale model by pattern: Anime wants `4x-AnimeSharp.pth`, Photo and 3D render want `4x-UltraSharpV2.pth`, Painterly wants `4x_foolhardy_Remacri.pth`. APEX picks the first one installed, writes it to `Upscale model` and sets `Preserve texture` with it. Nothing is fetched: `docs/models/README.md` lists the files, licences and reasons.
- **A missing model is never silent.** With no matching file installed the style leaves `— LC VOSR2 (today) —` and the fix card says *Anime wants 4x-AnimeSharp.pth. Not installed.* with the existing Civitai search link. Undo style restores your own upscaler.
- **A texture pass without a redraw.** New optional `texture_model` and `texture_blend` on the four fix stages run LC Skin Upscale over the mask the stage found: detail band only, same size, no colour shift. Off by default, and absent from the graph when off. Both region paths (SAM 3 / person mask, and a wired mask) support it.
- **An upscale model puts its picture back in the pipe.** With a model file chosen, the result now returns through `LCPipeEdit`, the way LC VOSR2 already did. Before, a stage placed after Upscale worked on the small picture. `dev/test_stage_expand.py` pins the extra node and the pipe output.
- **"Ran with" gains the texture model and its strength** when the pass runs. `dev/test_stage_expand.py` pins the new node order and every argument name.
- **Nothing here is a quality claim.** No GPU run was made while building this. The A/B matrix stays blank.

## 3.3.0

A style-aware release. Every new input is optional and comes last, so a saved workflow loads and runs exactly as before.

- **Styles you can undo.** One picker on the Canvas card sets the fix cards' redraw strength and area prompt. Undo puts your own values back, and an edited style is reported instead of silently re-applied. The style and its snapshot live in the Canvas node's properties; no widget was added.
- **A style hint from the checkpoint name.** A chip that only suggests a style. It never applies itself.
- **A fix stage can be pointed at an area.** New optional inputs on the four fix stages: `mask` (wins over the detector) and `detector` (`SAM 3 · words (today)` or `Person mask · face`). Both detector values stay in the list on every machine, so a workflow saved with either loads. Where the person mask cannot run, the stage takes the SAM 3 path and "Ran with" says so.
- **The mask path needs an AnyPaint LoRA.** It is resolved by file name across installed LoRAs, and a missing one stops before the run with a message that names the file. The default path does not need it.
- **Keep a baseline.** `Keep a baseline` on a fix card saves the picture from before that stage to `output/APEX/ab/`, with the same metadata as APEX Save. In the Library, **Compare…** then another picture shows the two with the before/after divider.
- **Your own upscaler.** `Upscale model` accepts any file in `models/upscale_models`; `Preserve texture = refine` adds one optional second pass, off at 0. `Find it on Civitai` is a search link only: no request, no cache, no download.
- **"Ran with" on every fix and upscale card.** The detector, the model or LoRA file and the denoise, also written to the console.
- **Nothing here is a quality claim.** No GPU run was made while building this. The A/B matrix in `docs/testing/style-ab-matrix.md` is blank on purpose.

## 3.2.7

A metadata fix. No node input changed, so saved workflows keep working.

- **The workflow AIR now reaches the block Civitai reads.** APEX fills LC Save Metadata's `civitai_air` with the AIR from `credit.json`, so a Canvas draft or an APEX Save names the workflow in `civitaiResources`. Before this, the AIR sat only in the workflow's own `extra.airs` list, and Civitai did not link it.
- **`dev/png_report.py` shows what a PNG really carries.** It lists every text chunk with its size and whether it sits before or after the image data, and fails when `prompt` or `workflow` is missing or too big for Civitai.

## 3.2.6

A settings and packaging release. No node input changed, so saved workflows keep working.

- **Fewer Registry scan findings.** The settings reads now use the short environment call the scanner accepts, so the three `info` findings on 3.2.4 drop to the one that is the Civitai lookup itself. That lookup stays: it is what gives a LoRA its real name.
- **A check for the next release.** `dev/test_scan_clean.py` reads the file list the release ZIP uses and fails if a shipped file holds text the scanner can report. It allows the one Civitai request in `lora_info.py` and nothing else.

## 3.2.5

A credit fix. No node input changed, so saved workflows keep working.

- **The workflow credit now names the real Civitai file.** `credit.json` and all seven workflows carried file id `3429277`, which does not exist on the APEX version page, so the credit pointed at nothing. They now carry `urn:air:krea2:unknown:civitai:3027606@3513199+3429332`, the file that Civitai lists for that version. `dev/test_credit.py` uses the same AIR.

## 3.2.4

A stability and packaging release. No node input changed, so saved workflows keep working.

- **Library JSON writes are safer.** Each write goes through its own unique temp file: a failed write leaves the old file untouched and no temp file behind, and two writers can never share one temp file.
- **The offline checks run on Windows as well as Linux.** The JavaScript name check loads its parser through a `file://` URL, so a path like `C:\...` works. A missing Python or Node package now stops the run with one clear line instead of a long error.
- **The workflow checker no longer crashes on a Windows console.** It printed a tick mark that a Windows console cannot show. The dev scripts now print plain ASCII, and `dev/test_console_safe.py` fails if one does not.
- **The JavaScript name check is fixed in CI.** It looks for `acorn` in the repository's own `node_modules`, and it fails (never skips) when the parser is missing. `ACORN` and `ACORN_WALK` still override the location.
- **The offline suite no longer writes into the repo.** Two tests used a fake `folder_paths` that left a `MagicMock/...` folder next to the code. They now use a real temp folder, and `dev/test_no_repo_writes.py` fails if any test leaves a file behind.
- **More automated checks:** the Library's JSON store (`dev/test_library_store.py`), its path containment (`dev/test_library_paths.py`), the release metadata (`dev/test_metadata.py`), and a scan of the whole release ZIP for the flagged text (`dev/test_no_bind.py`).
- Removed two unused imports (`compare_node` in `output.py`, `VISION_MODEL` in `vision.py`) and the unused `VISION_MODEL` type in `common.py`.
- **Workflow credit points at the current APEX version page on Civitai.** The AIR in `credit.json` and in every shipped workflow is the new one, so a picture saved by APEX Save lists the APEX workflow under Resources used. `python dev/apply_civitai_air.py "<AIR>"` applies a pasted AIR in one step, and `dev/check_png_credit.py` proves a real PNG carries it.
- The registry description now matches the GitHub one.

## 3.2.3

A fix release. No node input changed, so saved workflows keep working.

- **Registry security scan.** The scan flagged a bound-method call pattern in the browser code. The browser code no longer contains it. Whether a given version is cleared is shown on that version's Registry page.
- **Before/after slider is back** after every fix, edit and upscale stage, including when you re-roll or run to one stage. The compare node now sits in the stage's own output path, and its images are sent straight to the card.
- **Canvas → Save works** when no Checkpoint follows the Canvas: Generate runs the whole workflow. A new **Save** button keeps the current picture.
- **Older LC123 versions** without `hash_resources` or metadata on LC Save Image still save. A draft that cannot be saved never fails a Canvas run.
- **Prompt boxes take a full row** on Fix, Inpaint, Outpaint, Identity Edit and the Mask and Vision cards, with one more line of room.
- **Full Workflow reads left to right.**
- **Library:** a hand-edited Elo can no longer break a duel or its undo, and importing a plain list of prompts works.
- **Studio starts on an installed model file** when one exists, not on the download entry.
- Removed the unused timing panel, and added tests for each fix. The JavaScript name check now runs with the test suite and in CI.

## 3.2.2

A layout and library release. No node input changed, so saved workflows keep working.

- **Canvas · Sampling** puts its short settings side by side: each box hugs its own label, so the card no longer leaves empty space between the small numbers, and the sampler list is a normal, smaller width.
- **Identify** is a small magnifier button in the LoRA stack head, the same size as the other icon buttons. A new undo button next to it reverts Identify: the Civitai names and trigger words are forgotten and the file names show again. Your own trigger words stay, and Identify can be run again at any time.
- The faint outline around the seed dice and lock is gone. They sit in the same place.
- **Canvas drafts carry full metadata**: prompt, seed, sampler, model, VAE, LoRA hashes and the embedded workflow, so a draft you like can be published on Civitai like a saved file. The first draft of a big model is slower while its hash is made, then it is cached.
- **Library: delete selected images.** Click an image, Ctrl-click or Shift-click to select more, then press Delete or use the Delete button. The file, its rating, its collection links and its cached thumbnail go together. It asks first.
- Checked and unchanged: liked images are never removed by draft cleanup, and every gallery filter (liked, unrated, 4★/5★, picks, rejected, search, collection, tag) reads the same stored rating row.

## 3.2.1

A review release: bug fixes and dead code removed. No node input changed, so saved workflows keep working.

- **Library: one bad stored value no longer breaks the gallery.** A hand-edited or out-of-range rating or duel score is read as its default instead of turning every request into an error. The Insights panel already worked this way.
- **Image metadata with a fractional step count** (for example `Steps: 12.5`) keeps the rest of its block: sampler, seed, size and model are read as before, and only the value that cannot be a whole number is left empty.
- **Style preset buttons** step one option at a time with the arrow keys (they jumped back to the first option, because the label and the value differ).
- **LoRA trigger words**: while you type your own words, a LoRA-info update no longer repaints the row and clears what you typed.
- **A failed rating click** now shows a short message instead of doing nothing. The same keys and stars also keep their old value instead of showing an unsaved one.
- **Gallery filters and sort** are no longer dropped when you change them while a request is still loading.
- **Prompt library** paints the list after it refreshes the selection, so the highlighted prompt matches the editor.
- Duel cards: the small stars no longer look clickable. They were not wired to anything.
- Old drafts: the cleanup reads your ratings file and closes it.
- One owner for the drafts folder name (`library.py`), and the LoRA info store tolerates a hand-edited `words` field.
- Dead code and its styles removed: the unused licence stub, the legacy card timer and its CSS, an unused model-family badge, the old `scan-search` icon, the unused numeral `hero` size, the unused card `onResize` hook, and three unused constants in `common.py`.

## 3.2.0

A repair release from a second audit. No node input changed, so saved workflows keep working.

- **Rescan output folder** now really reads the folder, even when you press it twice within two seconds: a deleted file disappears at once. Opening the gallery and changing a filter still reuse the 2-second cache, so a big output folder stays fast.
- **LoRA rows** show the strength slider and its number all the time, on one 34px line: drag it, type it, or use the arrow keys. The slider covers -2 to 2; the number takes any value from -100 to 100 for unusual LoRAs, and the slider pins at its end when the value is outside its range. The caret still opens order, file name and base model. The real Civitai name sits above the file name.
- **Every fold arrow** is one SVG chevron, pinned to the right edge of its section head on every card (it used to sit right after the title and looked clipped). **Every short dropdown** now draws the same chevron, in the same place, instead of the browser's own arrow.
- **Space, spent where it helps**: Width, Height and Seed share one row on Canvas, with the dice and lock grouped in the ratio row; Save drafts sits on one short line under Generate, and its long sentence moved into an info dot; the fix and Upscale cards put Seed and Pause in one *Seed & flow* section; Target puts What to find and Threshold on one row, with the area prompt and the SAM 3 file on a full row each (no empty hole); Redraw uses three columns.
- **One grid on every card**: two columns, the label above its control, the same fixed width for the same number, and dropdowns that line up. The aspect-ratio chips wrap inside their own row, so no chip is hidden and the scrollbar that looked like two extra chips is gone; the swap button stays at the end.
- **Library settings**: switch automatic draft cleanup off without touching a node or a workflow. The panel says how many drafts are kept and that liked, rated, tagged, picked and collected drafts are always kept.
- **Identify** has a clearer barcode icon, and its explanation moved into the button's tooltip: it reads each LoRA file to make a SHA-256 hash and sends the hash to civitai.com. No file is uploaded. The long sentence no longer sits on the card.
- The heart keeps its rose colour through theme tokens instead of a hard-coded value.
- The release ZIP is built by `dev/build_zip.py`: one `apex/` folder, no `__pycache__`, no `.pyc`, no dev files. CI checks it.
- README: the testing section now says what was and was not checked.
- `dev/run_tests.py` runs every offline test with one command.

## 3.1.0

A hardening release. No node, input or workflow changed, so saved workflows keep working. New: **Undo last duel**. The rest is repair work from a full audit of the pack.

- **Undo last duel** in the Duel view. One wrong click no longer changes two scores for good: the button puts both images back to the rank they had before your last choice. It works one level deep, and it is off when there is nothing to undo. The duel card and the gallery now also show how settled a rank is (`provisional`, `fair`, `settled`) with the duel count, instead of a bare number.
- One data folder for everybody: the library and the LoRA info store now find the ComfyUI user folder through one shared helper, so a multi-user install no longer mixes ratings and prompts. Single-user installs keep their folder.
- Faster gallery on big output folders: the folder is scanned at most every 2 seconds, paging and filters reuse the index, and the first page is 60 cards instead of 160. **Rescan output folder** still reads everything.
- Thumbnails are pruned: a thumbnail whose picture changed or disappeared is deleted, so the cache no longer grows forever.
- **Insights** sees a new save straight away instead of showing old numbers until the next scan.
- Failures now leave a clear line in `comfyui.log`: the APEX log name, the route, the error type and a traceback on a 500. The UI message stays short. In the console the APEX lines no longer say `print` output.
- The preview filter checks its host hooks before it installs, and says once (in the log) if ComfyUI changed one, instead of silently showing a second thumbnail.
- Library and picker: the dialog takes focus on open, Tab stays inside it, Escape closes it and focus comes back. Star groups read `Rating: 3 of 5`, and the status chip on every card names its stage.
- Cards follow the host again: Ctrl+B and the node menu update the chip and the bypass banner without a click.
- Narrow nodes: the five style buttons scroll inside their box instead of pushing the last one out of the card.
- Code: `web/surfaces.js` was split into `web/surfaces/` (one file per card), dead CSS from removed features is gone, the empty licence stub is gone, and the front-end rules of the host are written down in `docs/frontend-contract.md`.
- The two broken document references now point at real text, and the Checkpoint card no longer shows the word `null`.

## 3.0.0

First release of APEX: a new interface for Krea 2 in ComfyUI, built on Lonecatone's nodes. Sixteen nodes, seven workflows, a prompt library and a rating gallery.

This is a new pack, not an update to the earlier four-node Apex Pipeline. Remove the old folder before installing, and start from the workflows in this repo.

- Canvas has a **Save drafts to library** switch (on by default). Every Canvas picture is saved to `output/APEX/drafts`, so the library sees it even when a run is paused before APEX Save. Drafts no longer pile up: only the newest 20 are kept, and any draft you rated, picked, tagged or put in a collection is kept for good. Like a picture with the heart (next to Generate on Canvas, on every library card, or press L in the library): liked pictures are kept for good, and the library has a **♥ Liked** filter.
- APEX Save now hashes models and LoRAs by default so Civitai can link them, and its Metadata section starts open.
- Workflow cards are laid out at their own natural height, with no empty space.
- Fixed cards growing while you drag their corner. Height fitting now stands down during a resize, only grows afterwards, and has a limiter so it can never run away.
- Nodes 2.0: fixed the card running away from the cursor while resizing. The host stretches the card to the node's height, so the "natural height" measurement was reading the stretched height back as content. The measurement now lifts that stretch.
- **Reuse settings** in the Library now loads the LoRAs the image was made with (file and strength), not just the prompt and sampler. It reads the LoRA list that Lonecatone's save node embeds in each PNG, or `<lora:name:strength>` tags in the prompt. Names are matched to your installed LoRAs; one that is not installed is added but left switched off, with a message. An image with no LoRA information leaves your current stack alone. Images saved before this are re-read once automatically.
- New **Photo · gentle** style preset: a lower denoise for Face Fix and Eye Fix, for photographic work where the fix was smoothing skin and lips.
- **Reuse settings** now restores everything an image was made with: prompt, seed, size, sampler, the exact LoRA stack (strengths and on/off), and the Studio card's model, text encoder, VAE and speed profile. Files are matched to what is installed on this machine, and anything missing is reported and left alone. Images saved by APEX Save and Canvas drafts carry the workflow it reads. Older images without one still restore the prompt, seed, sampler and any LoRA tags.
- Canvas drafts now embed the workflow, so they can be reused exactly and carry the Civitai workflow credit.
