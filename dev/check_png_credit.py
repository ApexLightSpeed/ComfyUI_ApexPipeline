#!/usr/bin/env python3
"""Checks that saved PNGs carry the workflow credit AIR(s) from credit.json.

Usage:
  python dev/check_png_credit.py image1.png [image2.png ...]

Prints one line per file ("OK <name>: carries <air>" or "MISSING <name>: <reason>") and exits 1
when any file is missing the credit. It reads the PNG text chunk named `workflow`.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]


def credit_airs() -> list:
    """AIR(s) that credit the APEX workflow on Civitai (see credit.json)."""
    try:
        data = json.loads((ROOT / "credit.json").read_text(encoding="utf-8"))
        return [a for a in data.get("airs", []) if isinstance(a, str) and a.strip()]
    except Exception:
        return []


def png_workflow_airs(path) -> tuple:
    """(airs, None) from the workflow chunk of a PNG, or (None, reason) when it cannot be read."""
    path = Path(path)
    if path.suffix.lower() != ".png":
        return None, "not a PNG (" + (path.suffix.lstrip(".") or "no suffix") + ")"
    try:
        with Image.open(path) as image:
            text = getattr(image, "text", None) or {}
    except Exception as error:
        return None, "cannot open the image (" + str(error) + ")"
    workflow = text.get("workflow")
    if not workflow:
        return None, "no workflow chunk"
    try:
        data = json.loads(workflow)
    except ValueError:
        return None, "the workflow chunk is not valid JSON"
    extra = data.get("extra") if isinstance(data, dict) else None
    airs = extra.get("airs") if isinstance(extra, dict) else None
    return [a for a in (airs or []) if isinstance(a, str) and a.strip()], None


def report(path, wanted=None) -> tuple:
    """(ok, message) for one file, without the OK / MISSING prefix."""
    wanted = credit_airs() if wanted is None else wanted
    airs, reason = png_workflow_airs(path)
    if reason:
        return False, reason
    missing = [a for a in wanted if a not in airs]
    if missing:
        return False, "missing " + ", ".join(missing)
    if not airs:
        return False, "the workflow chunk has no AIRs"
    return True, "carries " + ", ".join(airs)


def main(paths) -> int:
    wanted = credit_airs()
    if not wanted:
        print("FAIL: credit.json has no AIR to check for")
        return 1
    bad = 0
    for path in paths:
        ok, message = report(path, wanted)
        print(("OK" if ok else "MISSING") + " " + Path(path).name + ": " + message)
        if not ok:
            bad += 1
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
