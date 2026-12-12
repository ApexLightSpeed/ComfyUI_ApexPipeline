#!/usr/bin/env python3
"""Applies one Civitai AIR to credit.json and every shipped workflow.

Usage:
  python dev/apply_civitai_air.py "urn:air:krea2:unknown:civitai:3027606@3513199+3429277"

Copy the AIR from the new Civitai version page. The model id must match the one in credit.json
(override with --model). Bad input exits 2 and writes nothing.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from stamp_credit import stamp

AIR_RE = re.compile(r"^urn:air:[a-z0-9]+:[a-z0-9]+:civitai:\d+@\d+(?:\+\d+)?$")
MODEL_RE = re.compile(r"^urn:air:[a-z0-9]+:[a-z0-9]+:civitai:(\d+)@")


def clean(text) -> str:
    """The AIR without spaces and without one pair of surrounding quotes."""
    value = str(text if text is not None else "").strip()
    for quote in ('"', "'"):
        if len(value) >= 2 and value[0] == quote and value[-1] == quote:
            value = value[1:-1].strip()
            break
    return value


def validate(text, model) -> tuple:
    """(air, None) when the text is exactly one acceptable AIR, else (None, reason)."""
    air = clean(text)
    if not air:
        return None, "the AIR is empty"
    if air.startswith(("http://", "https://")):
        return None, "that is a web link, not an AIR: copy the AIR from the version page"
    if len(air.split()) > 1:
        return None, "that is more than one AIR, or an AIR with spaces inside"
    if not AIR_RE.match(air):
        return None, "not a Civitai AIR: " + air
    if not str(model or "").strip():
        return None, "cannot tell the expected model: pass --model <civitai model id>"
    found = MODEL_RE.match(air).group(1)
    if str(found) != str(model):
        return None, "the AIR is for Civitai model " + found + ", not " + str(model)
    return air, None


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Apply one Civitai AIR to credit.json and every workflow.")
    parser.add_argument("air", help="the AIR copied from the Civitai version page")
    parser.add_argument("--model", default=None, help="expected Civitai model id (default: the one in credit.json)")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1],
                        help="repository root (the tests use a temp copy)")
    args = parser.parse_args(argv)

    root = Path(args.root)
    credit_path = root / "credit.json"
    try:
        credit = json.loads(credit_path.read_text(encoding="utf-8"))
    except Exception as error:
        print("FAIL: cannot read " + str(credit_path) + " (" + str(error) + ")")
        return 2

    old = [a for a in credit.get("airs", []) if isinstance(a, str) and a.strip()]
    print("current:", old[0] if old else "(none)")
    model = args.model
    if model is None:
        model = MODEL_RE.match(old[0]).group(1) if old and MODEL_RE.match(old[0]) else ""
    air, reason = validate(args.air, model)
    if reason:
        print("FAIL:", reason)
        return 2
    print("new:    ", air)

    credit["airs"] = [air]
    credit_path.write_text(json.dumps(credit, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    stamped = stamp(root)
    print("OK: " + air + " -> " + str(len(stamped)) + " workflows")
    return 0


if __name__ == "__main__":
    sys.exit(main())
