# ADR-004: A stage reports what it ran with through its UI payload

## Status
Accepted for a spike (2026-12-12). Not proven yet.

## Date
2026-12-12

## Context

The brief requires that APEX "report exactly which model was actually used" and never substitute silently. Today nothing names the SAM 3 file or the upscaler. The cards already receive `executed` events and read keys from that payload (the compare images arrive as `a_images` / `b_images`).

## Decision

Each stage returns its line in the node's UI payload:

```python
return io.NodeOutput(out_pipe, compared.out(0), fixed.out(2),
                     ui={"apex_info": "Face Fix · SAM 3: sam3_1_multiplex_fp16.safetensors"},
                     expand=g.finalize())
```

The card shows it under its buttons; the same text goes to the log once, with the `[APEX]` prefix.

**This is a spike until proven.** Plan Task 3, step 4 sends a fake `executed` through the harness and checks that the card receives `apex_info`. If the key does not arrive, the task stops and reports the evidence to the user. No route is built without their word.

## Alternatives considered

- **A new `/apex/runinfo` GET route**: works regardless of host filtering, but a route is a new backend surface and the brief says ask first. Kept as the fallback only.
- **Log only**: zero risk, but the user has to watch the console. Not enough for the brief.
- **A real node output (a STRING socket)**: changes the node's output slots; saved links are positional too. Rejected.
- **`ui.PreviewText`**: a host widget, which the APEX card hides. Rejected.

## Consequences

- If the payload works, the feature costs one line of Python per stage and no new surface.
- If it fails, the log line still ships and the UI part waits for approval.
