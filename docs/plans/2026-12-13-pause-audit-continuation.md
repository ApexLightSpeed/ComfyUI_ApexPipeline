# Continuation plan after the 3.4.0 pause

Date: 2026-12-13. Branch `testing`. Nothing here is pushed, tagged or released.

This is a pause point: an audit of the 3.3/3.4 work, two bugs fixed, and the order of the next steps.

## Where the code is now

- `HEAD` `cad0602` (3.4.0 docs), plus an uncommitted change set: the 3.4 simplification, the upscale pipe fix,
  the harness route stub, two contract tests and this plan.
- `dev/run_tests.py`: 29/29 checks passed.
- UI harness: exit 0 at 460, 768 and 1440 px, 0 console errors, 0 stray 404s.
- No GPU on this machine. Image quality, the real LC Skin Upscale run and the real upscale-model run are unverified.

## Fixed in this pass

1. **The upscale model path did not update the pipe.** With `Upscale model` set to a file, `ApexUpscale` returned
   the incoming pipe unchanged, so any stage placed after Upscale worked on the small picture while the card showed
   the big one. `upscale.py` now returns `LCPipeEdit(pipe=pipe, image=final)`, the same way LC VOSR2 already did.
   Test: `test_a_chosen_model_puts_the_upscaled_picture_back_in_the_pipe` (seen red before the fix, green after).
2. **Two strings crossed the JS/Python line with no guard.** `web/core/models.js` writes `— none (today) —` into
   `texture_model`; if it ever drifts from `stages.TEXTURE_NONE`, the sentinel becomes a model file name and the run
   fails at once. Same for `PRESERVE_NONE` in `web/core/style.js` and `upscale.PRESERVE_NONE`. Tests:
   `test_the_js_sentinel_is_the_string_stages_py_treats_as_off`, `test_the_js_preserve_values_are_the_ones_upscale_py_reads`.
3. **The harness answered the LoRA info route with 404.** Four log lines per check run, which hid real errors.
   `dev/harness/run_ui_check.py` now stubs `/apex/loras/info`.
4. **Simplified 3.4 (earlier in this pause):** plain-string `ROLE_FILES`, no unused roles, no unused `RegExp`
   branch, no readme check that could never fire, and a style no longer writes `texture_model`/`texture_blend`
   (it used to reset a texture model the user picked by hand). `missingNote` returns `{text, file}`, so the Civitai
   link no longer parses the model name out of a sentence.

## Known and accepted, do not re-open

- The texture pass is manual per card. No style profile turns it on; that was decided, and the A/B matrix has rows
  for it so a GPU run can change the decision with evidence.
- `— none (today) —` and `— LC VOSR2 (today) —` are two different sentinels on purpose: one is the texture pass,
  the other is the upscaler.
- The missing-model line shows on every stage card, not only on Upscale. It is one line, and the card the user is
  looking at is the right place for it. Revisit only if a card feels noisy on a screenshot.
- `pickModel` falls back to `x4plus` for Photo, which can pick the anime 6B file when nothing better is installed.
  A better file is one install away, and the fallback still upscales.

## Next steps, in order

### 1. GPU verification of 3.4 (user, needs the GPU machine)

- `docs/testing/style-ab-matrix.md` section B2: texture pass on and off, same seed.
- Checklist rows 14, 15, 16.
- New check: a fix stage after Upscale with a model file. The stage must receive the larger picture, and the
  "Ran with" line on Upscale must name the model.
- Record every cell. No rating means no claim.

### 2. Fix what the GPU run proves wrong (dependent on step 1)

- A style whose model looks worse than VOSR2: change its `patterns` order, not the code.
- A refine denoise that always smooths: lower it in the profile, note the number in the ADR.
- The texture pass adds nothing on anime: keep it off in profiles and say so in `docs/models/README.md`.

### 3. Release work, only on the user's word

- Commit this pause's changes on `testing`, then push.
- Bump to 3.5.0 only if the inputs change; 3.4.0 stays as it is otherwise.
- Tag and registry publish are separate, explicit steps. Never on the same word as "push".

### 4. Small backlog, optional, no user decision needed

- `docs/models/README.md`: confirm the four named files and their licences still match the Civitai pages.
- Cut the `face` role wording from any doc that still implies a style uses a face model. (Already true as of
  this pause: the role is gone.)
- Look at the fix card at 460 px again after the texture section settles; the section is collapsed by default.

## Checkpoints

- After step 1: every B2 and checklist cell filled or explicitly marked "not run".
- After step 2: `dev/run_tests.py` green and the harness green at all three widths.
- Before any release: a clean `git status`, a green suite, and the harness with 0 console errors.

## Risks

| Risk | Impact | Handling |
|---|---|---|
| No GPU here | The presets and the texture pass are guesses | All docs say "untested"; the matrix is blank |
| Civitai link text drift | The link searches the wrong name | The note carries `file` as data, and the modules are tested |
| Old workflow without a snapshot | A style looks applicable but is not editable | `styleStatus` marks edited only with a snapshot |
| A future style without an `upscaler` block | `planFor` would read `patterns` of nothing | `dev/test_models.mjs` now requires a pattern on every profile |
