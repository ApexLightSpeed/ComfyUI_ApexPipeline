# APEX front-end contract

APEX cards are DOM elements inside a ComfyUI node. This file lists what the host must do for them to work.
It exists because these rules were learned by measuring the real frontend, and a change in the host can break a card
without an error.

Recorded host version: ComfyUI frontend 1.58.5 (from `workflows/APEX_Full_Workflow.json` `extra.frontendVersion`).

Tested on: ComfyUI with the classic canvas renderer and with the Nodes 2.0 (Vue) renderer. Update the recorded version above when you check a new one.

## Mounting

- One DOM widget per node, type `apex.surface`. The type must stay unique: a known host type is drawn by the host too.
- The element owns its height: `min-height` plus `height: 100%`. The host may probe that height at any time.
- Nothing may write `node.size` from a resize event, and the element must not write its own height in Vue mode:
  that pair causes a measure → resize → measure loop.
- Card state lives on the controller and in `node.properties` (saved with the workflow), never in mount-local
  variables. A workflow reload builds the card again.

## Height probes

`getHeight` and `getMinHeight` are called from `node.arrange()` on every drawn frame, in both renderers.

- Each probe must be O(1): return a cached height.
- Re-measure only when `contentChanged()` or `onResize` invalidated the cache.
- Never walk the DOM inside a probe. A per-probe walk (ancestor `getComputedStyle` + height lift + per-child
  `offsetHeight`) cost about 500 forced layouts in one drag when it was measured.

## Mode (Ctrl+B)

- The node's own `mode` property is the only source of truth for the switched-off banner and chip.
- APEX does not replace the property. It repaints after the host redraws the node (`onDrawForeground`) and on
  `ctrl.refresh()` (workflow load, queue events, combo refresh).
- Mode 4 = bypassed, mode 2 = muted, 0 = on.

## Preview images

- The server renames image lists in `executed` messages to `apex_<key>` and drops live previews for APEX nodes
  (`previews.py`). The cards read `apex_<key>` first and the plain key as a fallback.
- The front end also filters the same events (`web/core/events.js`) as a second line of defence.

## Styles

`installStyles()` loads `core/tokens.css`, `core/surface.css` and `core/extra.css` in that order, inside the node's
shadow-free mount. Later files win at equal specificity. Put each rule in one file only: two owners for one selector
have caused a control to move twice.
