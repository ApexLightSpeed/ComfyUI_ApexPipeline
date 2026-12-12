"""Fails when a file that ships contains text the Registry scanner reports as an avoidable finding.

The Registry scanner is a plain text match, not code analysis. Every finding it reports holds the version back
until a person clears it, even when the finding is only `info`. This check reads the packaged file list from
`dev/build_zip.py`, so it looks at exactly what a user downloads.

One network client call stays: `lora_info.py` asks Civitai for a LoRA's real name. That is the feature itself, so
it is listed as allowed here. A hit anywhere else is text the scanner can report, and it fails.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

DEV = Path(__file__).resolve().parent
ROOT = DEV.parent
TEXT_SUFFIXES = {".py", ".js", ".mjs", ".md", ".toml", ".txt", ".json", ".yml", ".yaml"}

# Text the scanner has reported on an APEX version, plus the client calls it looks for.
AVOIDABLE = {
    "os.environ.get(": "environment read",
    "os.environ[": "environment read",
    "urllib.request.urlopen(": "network request",
    "requests.get(": "network request",
    "requests.post(": "network request",
    "aiohttp.ClientSession": "network request",
    ".connect(": "network request",
    "subprocess.": "process call",
}

# The one request APEX makes: a read-only GET for a LoRA's Civitai name. -> {path: {text: count}}
ALLOWED = {"lora_info.py": {"urllib.request.urlopen(": 1}}


def packaged_files():
    """Every file the release ZIP holds, relative to the package root."""
    spec = importlib.util.spec_from_file_location("build_zip", DEV / "build_zip.py")
    build_zip = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(build_zip)
    return build_zip.collect(build_zip.ignore_patterns())


def main():
    hits = []
    for rel in packaged_files():
        if Path(rel).suffix.lower() not in TEXT_SUFFIXES:
            continue
        try:
            text = (ROOT / rel).read_text(encoding="utf-8", errors="replace")
        except OSError as error:
            hits.append(f"{rel}: cannot read ({error})")
            continue
        for needle, kind in AVOIDABLE.items():
            found = text.count(needle)
            allowed = ALLOWED.get(rel, {}).get(needle, 0)
            if found > allowed:
                hits.append(f"{rel}: {kind} text {needle!r} appears {found}x (allowed {allowed})")
    if hits:
        print("Files that ship contain text the Registry scanner can report:")
        for hit in hits:
            print("  " + hit)
        print("\nRewrite the call, or add it to ALLOWED here with a comment that says why it must stay.")
        return 1
    print("scan clean: no avoidable scanner text in the packaged files")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
