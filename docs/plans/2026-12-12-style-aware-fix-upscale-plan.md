# Style-aware fix and upscale — V1 implementation plan

> **For agentic workers:** read the spec first (`docs/plans/2026-12-12-style-aware-fix-upscale-spec.md`). Tasks run in order; each ends with a focused test and a commit on `testing`. Every step is a checkbox.

**Goal:** style-aware face fix, eye fix and upscale with no change to today's defaults: a mask path, a second region source, an upscaler choice with an optional refine, a visible "ran with" record, and reversible style profiles.

**Architecture:** all new behaviour hangs off **appended optional inputs** and `node.properties.apex_ui`. Each default selects the 3.2.7 code path unchanged. Graph work stays in `stages.py` / `upscale.py`; UI state stays in `web/`. No new runtime dependency, and no new route unless the user approves one.

**Tech stack:** ComfyUI V3 nodes, `GraphBuilder`, LC123 + LC MaskMaker upstream, plain ES modules, offline Python/Node tests, Playwright harness.

**Spec:** `docs/plans/2026-12-12-style-aware-fix-upscale-spec.md`

## Global constraints

- Branch `testing` only. No tag, no registry, no merge.
- New inputs appended **last**, `optional=True`, default = today's behaviour. Existing names, order and types untouched.
- No new runtime dependency. No new route without the user's word.
- No model bundled, downloaded or hardcoded. Options come from `folder_paths`.
- `python dev/run_tests.py` must pass before every commit; paste its count in the commit body.
- Never claim image quality. `docs/testing/style-ab-matrix.md` keeps blank cells.

## Review focus (inputs the spec implies but no test pins yet)

1. A user on 3.2.7 opens a saved workflow: the new widgets must be absent from the file and take their defaults, byte-identical graph (T2).
2. An install with **no** upscale models: the combo must show only the sentinel and the card must say why (T4).
3. A wired `mask` **and** `detector = SAM 3`: the mask wins, no SAM 3 node is built, and the card says which path ran (T5).
4. A style applied, then a value edited, then the workflow reloaded: the card must say "edited", not silently re-apply (T7).
5. A run where `apex_info` never arrives (older host): the card must show nothing, not an error banner (T3).

## File structure

| File | Change |
|---|---|
| `common.py` | add `output_index()`, `model_file_options()` (installed files, placeholders filtered) |
| `stages.py` | `mask`, `detector` inputs; mask path; record line |
| `upscale.py` | `upscale_model`, `preserve`, `refine_denoise`; model path; refine path; record line |
| `edit.py` | AnyPaint LoRA guard (QW-4) |
| `lora_info.py` | unique temp file (QW-6) |
| `web/core/style.js` | **new**: profile table, apply, snapshot, undo, edited detection |
| `web/surfaces/stage.js` | "Ran with" line, mask/detector controls, style chip |
| `web/surfaces/canvas.js` | style picker uses `style.js`; Undo button |
| `web/surfaces.js` | conditional card notes |
| `dev/test_stage_expand.py` | **new**: graph snapshots |
| `dev/test_style.mjs` | **new**: profile apply/undo/edited |
| `dev/run_tests.py` | harness hook |
| `dev/harness/run_ui_check.py` | selector repair |
| `docs/testing/style-ab-matrix.md` | **new** |

---

### Task 1: Repair the UI harness and run it from the suite (QW-1)

**Files:** `dev/harness/run_ui_check.py`, `dev/run_tests.py`, `.github/workflows/dev-tests.yml` (comment only if needed).
**Interfaces:** none new.

- [ ] Step 1: In `run_ui_check.py`, replace the positional click with `await pg.click(".apx-stage-actions button:has-text('Generate')")`, and read its label with the same selector.
- [ ] Step 2: Run it. Expected today: it now reaches the checkpoint and library steps instead of `AssertionError: ('PROMPT LIBRARY', 0, …)`.
- [ ] Step 3: Add a check to `run_tests.py` that runs the harness only when `playwright` imports; otherwise print `SKIPPED: playwright not installed` and do **not** count it as passed.
- [ ] Step 4: Run `python dev/run_tests.py`. Expected: the count rises by one, with no failure.
- [ ] Step 5: Commit `test: select Generate by name in the UI harness and run it from the suite`.

**Acceptance:** the harness exits 0 here; the suite prints the new total; a missing playwright prints SKIPPED, never a false pass.
**Risk:** the harness is timing-sensitive. If it flakes, add `wait_for_timeout(300)` after the click rather than loosening assertions.

### Task 2: Graph snapshots for today's expansions (QW-2)

**Files:** new `dev/test_stage_expand.py`; `dev/mockenv.py` (only if a new stub is needed).
**Interfaces produced:** `build_expanded(node_id, **widgets) -> dict` (test helper only).

- [ ] Step 1: Write the failing test: stub `nodes.NODE_CLASS_MAPPINGS` with fake `LCPipeOut`/`LCPipeEdit`/`LCSmartInpaintPipe`/`LCBatchImageComparer`/`LCPromptToConditioning`, call `stages._expand(...)`, and assert the returned graph has exactly these `class_type`s in order: `LCPipeOut, LCPipeOut, LCPipeEdit, LCSmartInpaintPipe, LCPipeEdit, LCBatchImageComparer`.
- [ ] Step 2: Run it. Expected: FAIL (helper/stubs missing).
- [ ] Step 3: Add the stubs and the helper; add the same assertions for Eye/Hand/Detailer (`padding`, `denoise`, `blend`, `target` defaults from `PRESETS`) and for `upscale.py` (`LCVOSRUpscalePipe` + comparer).
- [ ] Step 4: Add `test_pipe_slots_match_names`: every `PO_*` constant in `common.py` equals `RETURN_NAMES.index(name)` on the real `LCPipeOut` when that pack is importable, and is skipped with a printed reason when it is not.
- [ ] Step 5: Run `python dev/run_tests.py`. Expected: all pass.
- [ ] Step 6: Commit `test: snapshot the stage and upscale graphs before new inputs`.

**Acceptance:** a change to any argument name or slot index in these expansions fails a test here, not on a GPU.
**Risk:** the stub must not be so loose that a wrong argument name passes. Assert argument names exactly.

### Task 3: "Ran with" record, first on the card, then in the log

**Files:** `stages.py`, `upscale.py`, `web/surfaces/stage.js`, `dev/test_stage_expand.py`.
**Interfaces produced:** `ui={"apex_info": "<one line>"}` on each stage's `NodeOutput`; card reads `msg.apex_info`.

- [ ] Step 1: Failing test: `_expand(...)` includes `ui.apex_info` starting with `Face Fix · SAM 3` and containing the selected file name.
- [ ] Step 2: Run it. Expected: FAIL.
- [ ] Step 3: Build the line in one helper (`info_line(kind, parts)`) and log it once with `log.info("[APEX] %s", line)`.
- [ ] Step 4: In the harness, send a fake `executed` with `apex_info` and assert the card shows it. If the key does not arrive, **stop and report to the user with the evidence** (no route, no fallback build).
- [ ] Step 5: Run the suite and the harness. Commit `feat: show which model each stage ran with`.

**Acceptance:** the card shows the line after a run; the log has the same text; an absent key changes nothing on screen.
**Risk:** `ui` keys may be filtered by the host. That is exactly what step 4 measures.

### Task 4: Upscale model choice and a refine pass

**Files:** `upscale.py`, `common.py` (`output_index`, `model_file_options`), `web/surfaces.js` (labels), `dev/test_stage_expand.py`.
**Interfaces produced:** `output_index(node_id, name) -> int | None`; `model_file_options(files) -> list[str]`.

- [ ] Step 1: Failing tests: (a) `upscale._expand(upscale_model=SENTINEL)` builds exactly today's graph; (b) `upscale_model="RealESRGAN_x4plus_anime_6B.pth"` builds `UpscaleModelLoader → ImageUpscaleWithModel` and no `LCVOSRUpscalePipe`; (c) `model_file_options(["put_esrgan_and_other_upscale_models_here", "a.pth"])` returns `["a.pth"]`.
- [ ] Step 2: Run. Expected: FAIL.
- [ ] Step 3: Implement the two helpers, then the branch in `upscale.py`: sentinel = today; a file = loader + model upscale. `preserve="refine"` appends `VAEEncode → KSampler(denoise=refine_denoise) → VAEDecode`, reading positive, negative, seed, steps, cfg, sampler and scheduler from the pipe **by name** through `output_index`. `refine_denoise=0.0` means no refine pass at all.
- [ ] Step 4: Add the appended inputs after `vae_tile_size`: `upscale_model` (combo), `preserve` (`none (today)`, `refine`), `refine_denoise` (float 0.0).
- [ ] Step 5: Run the suite. Commit `feat: let APEX upscale with an installed model and an optional refine`.

**Acceptance:** default graph unchanged; a chosen model loads by exact installed name; `preserve=none` adds no sampler; the card says `Fell back to LC VOSR2` only when the sentinel ran after a style asked for a model.
**Risk:** a refine pass can shift colour and costs time. It is opt-in and never on by default. Two-pass and downscale are deferred (no native-factor source).

### Task 5: Fix nodes — a mask path and a second region source

**Files:** `stages.py`, `web/surfaces.js` (labels), `dev/test_stage_expand.py`.
**Interfaces produced:** inputs `mask` (MASK, optional) and `detector` (combo).

- [ ] Step 1: Failing tests: (a) `mask` wired → graph has `LCKrea2AnyPaint`, no `LCSmartInpaintPipe`, no `sam3_model` requirement; (b) no mask, `detector="SAM 3 · words (today)"` → today's graph (same test as T2); (c) no mask, `detector="Person mask · face"` → `LCPersonMask(face=True)` feeding the paint mask; (d) AnyPaint LoRA missing → `RuntimeError` naming the file.
- [ ] Step 2: Run. Expected: FAIL for (a) and (c).
- [ ] Step 3: Implement the branch. Mask path uses `LCKrea2AnyPaint` with `crop_to_mask=True`, the stage's `padding`/`inpaint_resolution`/`denoise`, and the AnyPaint LoRA from `pick_lora("anypaint", fallback)`.
- [ ] Step 4: Offer `Person mask · face` only when `LCPersonMask` is registered **and** its segformer or mediapipe path is usable; otherwise the combo lists one option.
- [ ] Step 5: Run the suite and the harness at 460 px. Commit `feat: point the fix stages at a mask or a second detector`.

**Acceptance:** a mask always wins over the detector; the card says which one ran; no new hardware requirement for the default path.
**Risk:** the mask path needs the AnyPaint LoRA, which the fix cards did not need before. The error message must say so before anything runs.

### Task 6: Spike — can the fallback chain gate on SAM 3's hits?

**Files:** `.planning/apex-current/findings.md` (result only). **No product code.**

- [ ] Step 1: Read the installed `lc_inpaint.py`: `hits` reach the pipe (`lc_pipe_keys.updated(..., hits=hits)`). Confirm whether `LCPipeOut` exposes them as an output, and whether any upstream node branches on them.
- [ ] Step 2: Write the finding: branch possible / possible only with a new node / not possible.
- [ ] Step 3: If a branch is possible without a new node, write a one-task follow-up in `task_plan.md`. If it needs a node, record that and do not build it.
- [ ] Step 4: Commit `docs: record whether SAM 3 hits can gate a fallback`.

**Acceptance:** the question is answered with file and line evidence, and no half-built chain ships.
**Risk:** scope creep. This task ends at a written answer.

### Task 7: Style profiles v2 — the table, apply, undo, edited

**Files:** new `web/core/style.js`, `web/surfaces/canvas.js`, `web/surfaces/stage.js`, new `dev/test_style.mjs`.
**Interfaces produced:** `STYLES`, `applyStyle(ctrl, key)`, `undoStyle(ctrl)`, `styleState(node)`.

- [ ] Step 1: Failing `.mjs` tests: applying `anime` writes only the fields the profile owns; `undoStyle` restores every value exactly; `styleState` reports `edited` when one value differs from the snapshot.
- [ ] Step 2: Run. Expected: FAIL (module missing).
- [ ] Step 3: Build the table for five styles (photoreal, anime, semi-real, painterly, cartoon/3D), each with `denoise`, `feather`, `padding`, `area_prompt` per fix stage, plus `upscale` candidate name patterns and `preserve`. Mark every number `UNTUNED` in a comment.
- [ ] Step 4: Move the picker to `style.js`. Write `apex_ui.style` and `apex_ui.style_snapshot`; add Undo on the Canvas card. On load, re-apply only when values still match the snapshot.
- [ ] Step 5: Run the suite and the harness. Commit `feat: reversible style profiles for the fix and upscale stages`.

**Acceptance:** Undo is exact; reload shows `Anime · edited` when a value moved; no new serialized widget; `apex_ui` only.
**Risk:** the numbers are guesses. The docs and the card must not imply otherwise.

### Task 8: Style suggestion from the checkpoint name

**Files:** `web/core/style.js`, `web/surfaces/canvas.js`, `dev/test_style.mjs`.
**Interfaces produced:** `suggestStyle(modelFile) -> key | ""`.

- [ ] Step 1: Failing test: `suggestStyle("animeMix_v3.safetensors") === "anime"`, `suggestStyle("krea2_turbo.safetensors") === ""`.
- [ ] Step 2: Implement a small keyword map (`anime`, `illustration`, `cartoon`, `3d`, `painterly`, `photo`). A chip on the Canvas card offers it; it is never applied automatically.
- [ ] Step 3: Commit `feat: suggest a style from the checkpoint name`.

**Acceptance:** one chip, dismissible, no automatic change.

### Task 9: Civitai "get this model" hint (cuttable)

**Files:** new `web/core/modelhint.js`, `lora_info.py` or a small route, docs.
**Needs:** the user's approval for one route (`/apex/models/hint`). If refused, drop this task.

- [ ] Step 1: Failing test on the server side: a cached lookup returns the same answer without a second request; an unknown name returns `{}`.
- [ ] Step 2: Implement `GET /api/v1/models?types=Upscaler&query=<name>` with a 6-hour file cache in the APEX data folder and a 0.7 s pause, mirroring `lora_info`.
- [ ] Step 3: Show the link only for names the style table recognizes.
- [ ] Step 4: Commit `feat: link a missing upscaler to its Civitai page`.

### Task 10: Keep an A/B baseline and compare two (cuttable)

**Files:** `web/surfaces/stage.js`, `web/library.js`, `output.py`.
- [ ] Step 1: Failing test: the baseline save path is `APEX/ab/<node>_<seed>.png` and the file carries the same metadata inputs as APEX Save.
- [ ] Step 2: Add "Keep as baseline" on stage cards; add "Compare two" in the Library using the existing compare divider.
- [ ] Step 3: Commit `feat: keep a stage baseline and compare two images`.

### Task 11: Docs — README, CHANGELOG, A/B matrix, checklist

**Files:** `README.md`, `CHANGELOG.md`, `docs/testing/style-ab-matrix.md`, `docs/decisions/*`.
- [ ] Step 1: `CHANGELOG.md` 3.3.0 entry: what changed, that defaults are identical, that new inputs are optional.
- [ ] Step 2: `README.md`: the new inputs, the mask path, the upscaler choice, what is untested.
- [ ] Step 3: Fill the A/B matrix header and leave every result cell blank.
- [ ] Step 4: Commit `docs: describe the style-aware fix and upscale inputs`.

### Task 12: UI polish pass on the changed surfaces

**Files:** `web/core/tokens.css`, `web/core/surface.css`, `web/core/extra.css`, `web/surfaces/stage.js`.
- [ ] Step 1: Screenshots at 460 / 768 / 1440 px of Canvas, Face Fix and Upscale; check label wrapping, the "Ran with" row, and the style chip.
- [ ] Step 2: Fix only what the screenshots show: truncated labels, a row that overflows, a control under 24 px.
- [ ] Step 3: Commit `style: fit the new rows and chips on the narrow cards`.

---

## Cut by the ponytail pass

| Cut | Why |
|---|---|
| `extra_targets` input | `target` already takes comma-separated words; one input fewer to test and explain |
| `preserve: two-pass` | Needs the model's native factor and a second model pass; no reliable factor source |
| `preserve: downscale` | Same missing factor; `ImageScale` to a guessed size would change output silently |
| `detector: "mask only"` | A wired mask already does exactly that |
| `detector` as a *third* option (person body) | The brief is about faces and eyes; a body mask on a face card is a different feature |
| Automatic style from LoRA/Civitai data | The checkpoint name already covers the common case; Civitai heuristics would be guesses |
| Resize-path performance (P2-4) | Not in the brief; its own change with its own screenshots |

## Risks and mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| `apex_info` never reaches the card | Medium | T3 step 4 stops and reports with evidence; no route built |
| Mask path needs the AnyPaint LoRA | Medium | Clear error naming the file before the run |
| Style numbers are untuned | Medium | Card and docs say untuned; A/B matrix is blank |
| Refine pass shifts colour | Medium | Opt-in, `0.0` default, colour row in the matrix |
| Appended inputs shift saved widget values | High | T2 workflow-load test; only appends after the last existing input |
| Harness flakes in CI | Low | Optional check that prints SKIPPED, never a false pass |

## Open questions

1. Confirm a SAM 3 file exists on this install (`models/sams/` shows only `sam_vit_b_01ec64.pth`).
2. Is `LCPersonMask` usable offline here (segformer download vs mediapipe package)?
3. Approve or refuse the `/apex/models/hint` route for Task 9.
