#!/usr/bin/env python3
"""Writes the credit AIR(s) from credit.json into every shipped workflow's extra.airs.
Run after publishing a new Civitai version:  python dev/stamp_credit.py"""
import json
from pathlib import Path


def stamp(root: Path) -> list:
    """Copy credit.json's AIRs into every workflows/*.json extra.airs. Returns the stamped file names."""
    root = Path(root)
    credit = json.loads((root / "credit.json").read_text(encoding="utf-8"))
    names = []
    for path in sorted((root / "workflows").glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        extra = data.setdefault("extra", {})
        extra["airs"] = list(credit["airs"])
        path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        names.append(path.name)
    return names


if __name__ == "__main__":
    stamped = stamp(Path(__file__).resolve().parents[1])
    for name in stamped:
        print("stamped", name)
    print("stamped", len(stamped), "workflows")
