#!/usr/bin/env python3
"""Writes the credit AIR(s) from credit.json into every shipped workflow's extra.airs.
Run after publishing a new Civitai version:  python dev/stamp_credit.py"""
import json
from pathlib import Path

root = Path(__file__).resolve().parents[1]
credit = json.loads((root / "credit.json").read_text(encoding="utf-8"))
for path in sorted((root / "workflows").glob("*.json")):
    data = json.loads(path.read_text(encoding="utf-8"))
    extra = data.setdefault("extra", {})
    extra["airs"] = list(credit["airs"])
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("stamped", path.name, extra["airs"])
