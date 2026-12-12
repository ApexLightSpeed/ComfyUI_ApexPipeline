# ADR-005: No runtime detector fallback chain in V1

## Status
Accepted (2026-12-12). Spike task keeps the question open.

## Date
2026-12-12

## Context

The brief asks for a "fallback chain" for face and eye detection. A chain means: try detector A; if it finds nothing, try B. APEX nodes expand into a **static** graph at validation time (`GraphBuilder` + `NodeOutput(expand=...)`), so the expansion cannot look at a runtime result.

Evidence gathered from the installed MaskMaker pack (`lc_inpaint.py`, `lc_person.py`):

- `LCSmartInpaintPipe` returns `(pipe, image, mask)` and stores `hits` in the pipe (`lc_pipe_keys.updated(..., hits=hits)`). A hit signal **exists** after the stage runs.
- The pipe takes `prompt`, `sam3_model`, `threshold` and mask-shaping values. It has **no external mask input**.
- `LCPersonMask` exists and returns `(cutout, mask, raw_mask)` with a `face` toggle — a second region source — but its segformer model is fetched on first run and its mediapipe engine needs a package.

## Decision

V1 ships the two static alternatives, not a chain:

1. A wired `mask` input → `LCKrea2AnyPaint` redraws exactly where the user points. No detector, so it cannot miss.
2. A `detector` combo whose only extra option is `Person mask · face` (`LCPersonMask`), offered only when it can actually run on the install.

The chain itself waits for a written answer to: can a node read `hits` from the pipe and branch without a new GPU pass? Plan Task 6 answers it and records the result. Building a chain that retries detection would re-run a GPU stage, which is a cost the user has not agreed to.

## Consequences

- The user always has a way out when detection fails (the mask), which is the actual complaint in the brief.
- No half-built chain ships. If Task 6 finds a cheap branch, it becomes its own task with its own test.
- A new dependency (Impact Pack, to run the installed `ultralytics/bbox/face_yolov8*.pt` files) is explicitly out of scope; it needs the user's approval under rule 7.
