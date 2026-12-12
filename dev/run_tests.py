#!/usr/bin/env python3
"""Runs every offline check in dev/ with one command.

Usage: python dev/run_tests.py [--python PATH] [--node PATH]

Needs Pillow and aiohttp for the Python tests, and Node 20+ for the .mjs tests. Nothing here needs ComfyUI, a GPU
or a model. Exit code 0 only when every check passed.
"""
from __future__ import annotations

import argparse
import importlib.util
import shutil
import subprocess
import sys
import tempfile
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

    missing = [name for name in ("PIL", "aiohttp") if importlib.util.find_spec(name) is None]
    if missing:
        print("Missing Python package(s): " + ", ".join(missing) + "\nRun: python -m pip install pillow aiohttp")
        return 1

    checks = []
    for test in sorted(DEV.glob("test_*.py")):
        checks.append((test.name, [args.python, str(test)]))
    for test in sorted(DEV.glob("test_*.mjs")):
        checks.append((test.name, [args.node, str(test)]))
    # acorn and acorn-walk come from <repo>/node_modules (or ACORN / ACORN_WALK); if they are missing this check FAILS
    js = sorted(str(p) for p in (ROOT / "web").rglob("*.js"))
    checks.append(("check_js_names.mjs", [args.node, str(DEV / "check_js_names.mjs"), *js]))
    checks.append(("check_workflows.py", [args.python, str(DEV / "check_workflows.py")]))
    checks.append(("build_zip.py --check", [args.python, str(DEV / "build_zip.py"), "--check"]))
    # The UI check needs playwright + Chromium, which is a big optional download. Skip loudly rather than
    # fail: a false pass is worse, so it is never counted when it did not run.
    harness = DEV / "harness" / "run_ui_check.py"
    if importlib.util.find_spec("playwright") is None:
        print("\n== dev/harness/run_ui_check.py")
        print("SKIPPED: playwright is not installed (python -m pip install playwright && python -m playwright install chromium)")
    else:
        checks.append(("dev/harness/run_ui_check.py", [args.python, str(harness), str(Path(tempfile.mkdtemp()) / "ui")]))

    failed = [label for label, command in checks if not run(label, command)]
    print(f"\n{len(checks) - len(failed)}/{len(checks)} checks passed")
    if failed:
        print("failed: " + ", ".join(failed))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
