# ADR-001: New inputs are appended last and optional

## Status
Accepted (2026-12-12). One item cut by the ponytail pass: `extra_targets`.

## Date
2026-12-12

## Context

APEX must gain style-aware controls (a mask, a detector, an upscaler file, a preserve mode) without breaking workflows saved with 3.2.7. ComfyUI stores widget values **positionally** in `widgets_values`, so inserting or reordering an input silently shifts every value after it: a saved seed becomes a step count, and nothing errors.

## Decision

Every new input:
- is added **after** the current last input of its node,
- is `optional=True`,
- has a default that selects exactly today's code path,
- is listed in the node's `define_schema` in the order it appears in `types`.

No existing name, order, type or default changes. Style state never becomes a widget; it lives in `node.properties.apex_ui` (ADR-002).

## Alternatives considered

- **Insert the new inputs next to related ones** (mask beside `target`): better card grouping, but shifts saved values. Rejected.
- **A migration that rewrites saved workflows**: needs to run on every load for every user, and cannot know which version wrote the file. Rejected.
- **A single `advanced` JSON string input**: one widget, no order risk, but users cannot set it and it hides every option from the card. Rejected.

## Consequences

- Card grouping is decided in the UI spec (`web/surfaces.js`), not by the schema order.
- A workflow-load test is required (plan Task 2) and must stay in the suite.
- `extra_targets` was dropped: the existing `target` widget already accepts comma-separated words, so the input added a control without adding a capability.
