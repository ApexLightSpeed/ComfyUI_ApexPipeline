#!/usr/bin/env python3
"""Runs every offline check in dev/ with one command.

Usage: python dev/run_tests.py [--python PATH] [--node PATH]

Needs Pillow and aiohttp for the Python tests, and Node 20+ for the .mjs tests. Nothing here needs ComfyUI, a GPU
or a model. Exit code 0 only when every check passed.
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEV = ROOT / "dev"


def run(label, command):
    print(f"\n== {label}")
    result = subprocess.run(command, cwd=ROOT)
    if result.returncode != 0:
        print(f"FAILED: {label} (exit {result.returncode})")
    return result.returncode == 0


def main():
    parser = argparse.ArgumentParser(description="Run the APEX offline test suite.")
    parser.add_argument("--python", default=sys.executable)
    parser.add_argument("--node", default=shutil.which("node") or "node")
    args = parser.parse_args()

    checks = []
    for test in sorted(DEV.glob("test_*.py")):
        checks.append((test.name, [args.python, str(test)]))
    for test in sorted(DEV.glob("test_*.mjs")):
        checks.append((test.name, [args.node, str(test)]))
    acorn = ROOT / "node_modules" / "acorn" / "dist" / "acorn.mjs"
    walk = ROOT / "node_modules" / "acorn-walk" / "dist" / "walk.mjs"
    if acorn.exists() and walk.exists():
        os.environ["ACORN"], os.environ["ACORN_WALK"] = str(acorn), str(walk)
    if os.environ.get("ACORN") and os.environ.get("ACORN_WALK"):
        js = sorted(str(p) for p in (ROOT / "web").rglob("*.js"))
        checks.append(("check_js_names.mjs", [args.node, str(DEV / "check_js_names.mjs"), *js]))
    else:
        print("note: check_js_names.mjs skipped (npm install --no-save acorn acorn-walk, or set ACORN and ACORN_WALK)")
    checks.append(("check_workflows.py", [args.python, str(DEV / "check_workflows.py")]))
    checks.append(("build_zip.py --check", [args.python, str(DEV / "build_zip.py"), "--check"]))

    failed = [label for label, command in checks if not run(label, command)]
    print(f"\n{len(checks) - len(failed)}/{len(checks)} checks passed")
    if failed:
        print("failed: " + ", ".join(failed))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
