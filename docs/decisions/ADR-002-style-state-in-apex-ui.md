# ADR-002: Style state lives in node.properties.apex_ui

## Status
Accepted (2026-12-12).

## Date
2026-12-12

## Context

A style choice must survive a save and reload, must be reversible, and must not change any saved widget values beyond the ones the style owns. The brief says: prefer `node.properties.apex_ui` for UI-only state, and do not add a style input.

## Decision

Per card, `node.properties.apex_ui` holds:

```
style            "anime" | ""              which profile the user picked
style_snapshot   { "<widget>": <value> }   the values as the profile wrote them
style_undo       { "<widget>": <value> }   the values as they were before apply
```

Rules:
- Applying a profile writes only the widgets it owns, then records both maps.
- Undo restores `style_undo` exactly and clears `style`.
- On load, a style is shown as active only while every owned widget still equals `style_snapshot`; one difference shows `Anime · edited` and never re-applies.
- `properties` is saved by ComfyUI with the workflow, so this needs no new serialization code.

## Alternatives considered

- **A `style` combo widget**: visible in the API graph, but it changes every saved workflow and the brief forbids a new style input. Rejected.
- **A JSON file in the APEX data folder**: survives reloads but not copies of the workflow, and breaks "the workflow is the document". Rejected.
- **Store only the style key, re-apply on load**: simple, but would overwrite a value the user changed after applying. Rejected (that is the "edited" case).

## Consequences

- Old workflows have no `apex_ui.style` and simply show `Custom`.
- A hand-edited workflow can show `edited`; that is correct, not a bug.
- The snapshot doubles as the A/B record of what the profile proposed.
