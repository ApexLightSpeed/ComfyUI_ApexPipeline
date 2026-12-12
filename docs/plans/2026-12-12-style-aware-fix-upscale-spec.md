# Spec: Style-aware face fix, eye fix and upscale — V1 (3.3.0)

Status: proposed. Awaiting the user's approval before building.
Repo: `ComfyUI_ApexPipeline`, branch `testing`, base `2d43583` (3.2.7).
Companion: `docs/plans/2026-12-12-style-aware-fix-upscale-plan.md` (tasks), `.planning/apex-current/IDEAS.md` (why these and not others).

## Objective

The face fix, eye fix and upscale stages currently offer one method each: a SAM 3 word search and LC VOSR2. Both are tuned for photographs. On anime, painterly or 3D work the face search can miss or misplace a face, and the upscaler adds the wrong kind of detail. This version gives the user:

1. A way to point at the area when the detector misses (a mask), and a second region source.
2. An upscaler file choice from the models they actually have installed, with an optional low-denoise refine pass.
3. A visible record of which model a run used, on the card and in the log.
4. Style profiles that set the fix and upscale values together, with Undo and an edited indicator.

Default behaviour does not change. An untouched 3.2.7 workflow expands to the same graph and produces the same numbers.

Who it is for: the pack's user, who works across photoreal and stylized art and cannot tell why a fix failed.

## Capability map

| Module id | Responsibility | Depends on |
|---|---|---|
| `safety` | Harness repair, graph-snapshot tests, workflow-load proof | — |
| `runrecord` | "Ran with" line on each stage, plus one log line | `safety` |
| `upscale` | Upscale model choice, optional refine pass, honest fallback report | `safety`, `runrecord` |
| `fixnodes` | Optional mask input, second region source | `safety`, `runrecord` |
| `styles` | Five style profiles, apply/snapshot/undo, re-apply on load, suggestion chip | `fixnodes`, `upscale` |
| `hints` | Civitai "get this model" link (cuttable) | `upscale` |
| `docs` | README, CHANGELOG, A/B matrix, manual checklist | all |

Build order: `safety` → `runrecord` → `upscale` → `fixnodes` → `styles` → `hints` → `docs`.

## Tech stack

- Python 3.10+ on ComfyUI 0.26.0+, V3 node API (`io.ComfyNode`, `io.Schema`, `GraphBuilder`, `enable_expand`).
- Upstream packs, unchanged: LC123 (`LCPipeOut`, `LCPipeEdit`, `LCVOSRUpscalePipe`, `LCBatchImageComparer`), LC MaskMaker (`LCSmartInpaintPipe`, `LCKrea2AnyPaint`, `LCPersonMask`), core (`UpscaleModelLoader`, `ImageUpscaleWithModel`, `VAEEncode`, `VAEDecode`, `KSampler`).
- Frontend: plain ES modules, no framework, in `web/`. State in `node.properties.apex_ui`.
- Tests: `dev/run_tests.py` (offline Python + `.mjs`), plus the headless Playwright harness.

## Commands

```
Tests (all offline):   python dev/run_tests.py
One test:              python dev/test_stage_expand.py
JS name check:         node dev/check_js_names.mjs web/**/*.js
Workflow check:        python dev/check_workflows.py
Release ZIP check:     python dev/build_zip.py --check
UI harness:            python dev/harness/run_ui_check.py <outdir>     (needs playwright + Chromium)
Log scan:              python dev/test_scan_clean.py
```

## Project structure

```
*.py                 APEX nodes (one module per stage family)
web/core/*.js        surface, binding, events, picker, compare, style (new)
web/surfaces/*.js    one builder per card
dev/test_*.py        offline checks; dev/run_tests.py runs them all
dev/harness/         headless page + stubs + Playwright runner
docs/plans/          this spec and its plan
docs/decisions/      ADRs
docs/testing/        A/B matrix and manual checklist
.planning/apex-current/   working notes (git-excluded)
```

## Code style

Follow the existing files. One example of the shape new code must take:

```python
def output_index(node_id: str, name: str):
    """Index of a named output on an upstream node, read from its RETURN_NAMES. None when it is not there."""
    cls = upstream_class(node_id)
    names = list(getattr(cls, "RETURN_NAMES", ()) or ())
    return names.index(name) if name in names else None
```

- Node inputs are built by helpers in `common.py`; no inline combo lists.
- Comments say why, never what. `shortcut: <limit>, <when to upgrade>` for a known limit.
- Every new user-visible string is plain English, no jargon, and says which model ran.

## Testing strategy

- **Graph snapshot first.** Every change to an expansion is proven by a test that builds the graph with stub upstream classes and compares node types, argument names and wiring. New optional inputs get a second test: a saved 3.2.7 workflow with no values for them must build exactly today's graph.
- **Unit tests** for helpers (`output_index`, options filtering, style table lookups, snapshot/undo).
- **Headless UI harness** for the cards: no console errors, Generate queues once, `apex_info` reaches the card, style picker visible at 460 px.
- **No GPU in CI.** Image quality is never asserted. `docs/testing/style-ab-matrix.md` holds blank cells for the user.
- Coverage target: every new branch in `stages.py` / `upscale.py` / `style.js` has at least one test that fails without it.

## Boundaries

- **Always:** work on `testing`; append new inputs last; keep defaults identical; run `python dev/run_tests.py` before each commit; log which model ran; report a fallback instead of substituting silently.
- **Ask first:** a new runtime dependency; a new backend route; changing any existing input name, order or type; changing a default; bundling or downloading a model.
- **Never:** publish to the ComfyUI Registry; tag a version; touch `main`; commit model files, keys or tokens; claim image quality without a real run.

## Success criteria

1. `python dev/run_tests.py` passes, with the repaired harness included, and reports the count.
2. A test loads `workflows/APEX_Full_Workflow.json` (3.2.7) and proves the expanded graphs are identical before and after the change.
3. With every new input left at its default, a Face Fix expansion has the same nodes, arguments and links as 3.2.7 (`test_stage_expand.py`).
4. `upscale_model` lists installed files only, hides `put_esrgan_and_other_upscale_models_here`, and keeps `— LC VOSR2 (today) —` as the default.
5. A wired `mask` on a fix node produces a graph with no SAM 3 search and no `sam3_model` requirement.
6. Each stage card shows "Ran with: …" after a run; the same line appears in the log with the `[APEX]` prefix.
7. Applying a style changes only values the profile owns, Undo restores all of them, and a reload keeps the style with an "edited" marker when values differ.
8. Every new optional input is documented in `README.md`, and `CHANGELOG.md` has a 3.3.0 entry.

## Out of scope (deferred)

- **Two-pass upscale and fixed 4x + downscale:** need the model's native factor, which no node reports; deferred until a reliable factor source exists.
- **Runtime detector fallback chain:** needs a branch on SAM 3's hit count at execution time; the pipe carries `hits`, but branching is a new node and a GPU pass. Deferred behind a spike.
- **Auto-detect style from LoRA/Civitai metadata:** suggestion from the checkpoint name only in V1.
- **Resize-path performance work (P2-4):** not in the brief; separate change.
- **New dependencies:** Impact Pack / ultralytics boxes are installed as model files but no node loads them. Adding the pack is a dependency decision for the user, not this version.

## Open questions

1. Does the user's install have a SAM 3 file? `models/sams/` holds only `sam_vit_b_01ec64.pth`, and `models/detection/` only `mediapipe_face_fp32.safetensors`. LC writes its SAM 3 list from its own folder. Confirm before the build, or the fix stages cannot run at all.
2. Is `LCPersonMask` usable offline here? Its segformer model is fetched on first run; mediapipe needs its package. If neither works, the `detector` combo ships with one option.
3. May the Civitai hint (`hints`) add one route under `/apex/models/*`? If not, the task is dropped.
