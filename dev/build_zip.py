#!/usr/bin/env python3
"""Builds the release ZIP: one top-level folder named `apex`, no caches, no dev files.

Usage:
  python dev/build_zip.py                 # writes dist/apex.zip
  python dev/build_zip.py --out /tmp/x.zip
  python dev/build_zip.py --check         # builds to a temp file and validates the contents (CI)

The ZIP must unzip into `custom_nodes/apex`, which is what the README tells people. `.comfyignore` lists what never
ships; `__pycache__`, `*.pyc`, `.git` and the build output are always left out, whatever that file says.
"""
from __future__ import annotations

import argparse
import fnmatch
import os
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ROOT_NAME = "apex"
ALWAYS_SKIP_DIRS = {".git", "__pycache__", ".pytest_cache", ".mypy_cache", ".audit", "dist"}
ALWAYS_SKIP_FILES = {".DS_Store", "Thumbs.db"}
ALWAYS_SKIP_SUFFIXES = (".pyc", ".pyo")
REQUIRED = ("__init__.py", "README.md", "web/surfaces/reuse-model.js", "workflows/APEX_Generate.json")


def ignore_patterns():
    """Patterns from .comfyignore: a trailing slash means a folder name, anything else is a glob."""
    path = ROOT / ".comfyignore"
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    return [line.strip() for line in lines if line.strip() and not line.strip().startswith("#")]


def excluded(rel, patterns, is_dir=False):
    """True when a path inside the package must not ship."""
    rel = rel.strip("/")
    if not rel:
        return False
    parts = rel.split("/")
    if any(part in ALWAYS_SKIP_DIRS for part in parts):
        return True
    if not is_dir and parts[-1] in ALWAYS_SKIP_FILES:
        return True
    if not is_dir and rel.endswith(ALWAYS_SKIP_SUFFIXES):
        return True
    for pattern in patterns:
        if pattern.endswith("/"):
            name = pattern.rstrip("/")
            if any(fnmatch.fnmatchcase(part, name) for part in parts):
                return True
        elif fnmatch.fnmatchcase(rel, pattern) or fnmatch.fnmatchcase(parts[-1], pattern):
            return True
    return False


def collect(patterns):
    """Every file that ships, as a path relative to the package root, sorted."""
    files = []
    for dirpath, dirnames, filenames in os.walk(ROOT):
        rel_dir = os.path.relpath(dirpath, ROOT).replace(os.sep, "/")
        rel_dir = "" if rel_dir == "." else rel_dir
        dirnames[:] = sorted(d for d in dirnames if not excluded(f"{rel_dir}/{d}" if rel_dir else d, patterns, True))
        for name in sorted(filenames):
            rel = f"{rel_dir}/{name}" if rel_dir else name
            if not excluded(rel, patterns):
                files.append(rel)
    return files


def build(out):
    """Write the ZIP to `out` and return the list of packaged paths."""
    patterns = ignore_patterns()
    files = collect(patterns)
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        for rel in files:
            archive.write(ROOT / rel, f"{ROOT_NAME}/{rel}")
    return files


def check(path):
    """Validate a built ZIP. Returns a list of problems (empty = good)."""
    problems = []
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
    for name in names:
        if not name.startswith(ROOT_NAME + "/"):
            problems.append(f"{name}: not inside {ROOT_NAME}/")
        if "__pycache__" in name or name.endswith((".pyc", ".pyo")):
            problems.append(f"{name}: cache file")
        if name.startswith((f"{ROOT_NAME}/dev/", f"{ROOT_NAME}/.git/", f"{ROOT_NAME}/.github/", f"{ROOT_NAME}/.superpowers/")):
            problems.append(f"{name}: development file")
    for required in REQUIRED:
        if f"{ROOT_NAME}/{required}" not in names:
            problems.append(f"missing {ROOT_NAME}/{required}")
    return problems


def main():
    parser = argparse.ArgumentParser(description="Build the APEX release ZIP.")
    parser.add_argument("--out", type=Path, default=ROOT / "dist" / "apex.zip")
    parser.add_argument("--check", action="store_true", help="build to a temp file and validate it")
    args = parser.parse_args()

    if args.check:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "apex.zip"
            files = build(path)
            problems = check(path)
            print(f"checked {len(files)} files, {path.stat().st_size // 1024} KiB")
            for problem in problems:
                print("  x", problem)
            if problems:
                print(f"{len(problems)} PROBLEM(S)")
                return 1
        print("zip: all checks passed")
        return 0

    files = build(args.out)
    print(f"wrote {args.out} ({len(files)} files, {args.out.stat().st_size // 1024} KiB), root folder {ROOT_NAME}/")
    return 0


if __name__ == "__main__":
    sys.exit(main())
