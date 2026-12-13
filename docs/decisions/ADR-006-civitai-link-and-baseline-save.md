# ADR-006: the Civitai hint is a link, and a baseline is an ordinary file

Date: 2026-12-13
Status: accepted

## Context

The plan had two "cuttable" items. One wanted a new backend route (`/apex/models/hint`) that would call Civitai's
search API with a 6-hour file cache. The other wanted a stage baseline and a two-image compare.

Two facts decided them:

1. The user allows no new route for this release. A route that calls a third-party API also adds a network path to a
   tool that must work offline, a cache to keep clean, and request headers to declare in the Registry scan.
2. APEX Save already expands into `LCSaveImage` + `LCSaveImageMetadata`. A baseline is the same save with a fixed
   folder, so it needs no route either.

## Decision

- **The Civitai hint is a link only.** `web/core/modelhint.js` builds
  `https://civitai.com/search/models?sortBy=models_v9&types=Upscaler&query=<name>`. The card shows "Find it on
  Civitai" under the upscale model; the click opens the page in a new tab. APEX sends nothing, caches nothing and
  downloads nothing, so there is no new route, no network call and no cache to invalidate.
- **A baseline is a normal save.** `Keep a baseline` (optional, default off, appended last) expands into the same
  `LCSaveImage` that APEX Save uses, with `path="APEX/ab"` and `filename="<node>_<seed>"`, and the same metadata
  node. The Library's compare is the existing divider: pick one picture, open another, see both.
- **The baseline keeps its file name.** No numbering and no pruning: the same seed overwrites the same baseline, so
  repeated runs do not pile up files, and deleting one is a normal file delete.

## Consequences

- A user without a network still gets the whole workflow; only the clicked link fails, in the browser.
- The compare lives in the Library, where the two files already are. No new viewer, no new route.
- The baseline costs one save per enabled run. It is off by default, so today's graph is untouched (test:
  `test_no_baseline_save_unless_asked`).
