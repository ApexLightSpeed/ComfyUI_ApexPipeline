"""LoRA rows: decide in APEX which rows are active, resolve each file against the installed list, and report.

Lonecatone's LC LoRA Loader silently skips a row that is switched off, at strength 0, or whose file it cannot find.
That is fine on its own, but it hides mistakes (a renamed or moved file looks exactly like "the LoRA does nothing").
So APEX sends the loader only rows that will really be applied, with the file name spelled the way ComfyUI lists it,
and prints one line per row saying what happened.
"""

from __future__ import annotations

import json
import math


def _installed():
    try:
        import folder_paths
        return list(folder_paths.get_filename_list("loras"))
    except Exception:
        return []


def _norm(name):
    return str(name or "").replace("\\", "/").strip().lower()


def resolve_name(name, installed):
    """Exact spelling from ComfyUI's list: exact match, then separator/case-insensitive, then a unique file-name match."""
    if not installed:
        return name, "unchecked"
    if name in installed:
        return name, "exact"
    want = _norm(name)
    for n in installed:
        if _norm(n) == want:
            return n, "path-fixed"
    base = want.rsplit("/", 1)[-1]
    hits = [n for n in installed if _norm(n).rsplit("/", 1)[-1] == base]
    if len(hits) == 1:
        return hits[0], "found by file name"
    return None, "ambiguous" if hits else "missing"


def prepare(raw, installed=None, log=print):
    """-> (json string for the loader containing only rows that will be applied, list of report lines)."""
    installed = _installed() if installed is None else installed
    try:
        rows = json.loads(raw or "[]")
    except Exception:
        return "[]", ["lora_rows is not valid JSON: no LoRAs applied"]
    if not isinstance(rows, list):
        return "[]", ["lora_rows is not a list: no LoRAs applied"]

    send, report, problems = [], [], []
    for i, row in enumerate(rows, 1):
        if not isinstance(row, dict):
            continue
        name = str(row.get("lora") or "").strip()
        if not name:
            report.append(f"#{i} (empty row): skipped")
            continue
        label = name.replace("\\", "/")
        if row.get("on") is False:
            report.append(f"#{i} {label}: OFF")
            continue
        try:
            strength = float(row.get("strength", 1.0))
        except (TypeError, ValueError):
            strength = float("nan")
        if not math.isfinite(strength) or strength == 0:
            report.append(f"#{i} {label}: strength is {row.get('strength')!r}, skipped")
            continue
        resolved, how = resolve_name(name, installed)
        if resolved is None:
            report.append(f"#{i} {label}: {how.upper()} in your loras folders")
            problems.append(f"{label} ({how})")
            continue
        entry = dict(row)
        entry.update(on=True, lora=resolved, strength=strength)
        send.append(entry)
        note = "" if how in ("exact", "unchecked") else f" ({how})"
        report.append(f"#{i} {resolved.replace(chr(92), '/')} @ {strength:g}: APPLIED{note}")

    log("[APEX] LoRAs: " + ("none" if not rows else f"{len(send)} of {len(rows)} applied"))
    for line in report:
        log("[APEX]   " + line)
    if problems:
        raise ValueError("APEX LoRA stack: switched-on LoRA file not found in your loras folders: " + "; ".join(problems)
                         + ". Switch it off or remove it in the LoRA stack, or pick the installed file.")
    return json.dumps(send), report
