#!/usr/bin/env python3
"""Reports the text chunks of a PNG, so you can see what Civitai can read from it.

Usage:
  python dev/png_report.py <image.png> [more.png ...]

Civitai reads these text chunks: `prompt` and `workflow` (ComfyUI's graph),
`parameters` (the A1111-style block) and `civitaiResources` (which links a
resource or workflow). LC Save Image moves a graph over about 900 000 bytes
after the image data, and Civitai drops a graph that big.

Each line shows the chunk, its size and whether it sits before or after the
image data. Exit code 0 only when every file has both graph chunks.
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path

PNG_SIG = b"\x89PNG\r\n\x1a\n"
TEXT_STORES = (b"tEXt", b"iTXt", b"zTXt")
GRAPH_CHUNKS = ("prompt", "workflow")
GRAPH_LIMIT = 900_000     # bytes of graph text Civitai still reads (LC's own cutoff)


def chunks(path) -> list[dict]:
    """Every text chunk of a PNG, in file order: {"key", "store", "bytes", "after_idat"}."""
    raw = Path(path).read_bytes()
    if not raw.startswith(PNG_SIG):
        raise ValueError("not a PNG")
    found, pos, after_idat = [], len(PNG_SIG), False
    while pos + 8 <= len(raw):
        length = struct.unpack(">I", raw[pos:pos + 4])[0]
        kind = raw[pos + 4:pos + 8]
        data = raw[pos + 8:pos + 8 + length]
        pos += 12 + length
        if kind == b"IDAT":
            after_idat = True
            continue
        if kind == b"IEND":
            break
        if kind not in TEXT_STORES:
            continue
        key = data.split(b"\0", 1)[0].decode("latin-1", "replace")
        found.append({"key": key, "store": kind.decode(), "bytes": length, "after_idat": after_idat})
    return found


def report(path) -> tuple[bool, str]:
    """(ok, text): ok when `prompt` and `workflow` are both there. The text lists every chunk."""
    path = Path(path)
    try:
        found = chunks(path)
    except (OSError, ValueError, struct.error) as error:
        return False, f"{path.name}: {error}"

    lines = [f"{path.name}:"]
    for chunk in found:
        where = "after image data" if chunk["after_idat"] else "before image data"
        lines.append(f"  {chunk['store']:<4} {chunk['key']:<18} {chunk['bytes']:>9} bytes  {where}")
    by_key = {}   # readers keep the last copy of a repeated key, so report that one
    for chunk in found:
        by_key[chunk["key"]] = chunk

    problems = []
    for need in GRAPH_CHUNKS:
        chunk = by_key.get(need)
        if chunk is None:
            problems.append(f"no {need} chunk: Civitai sees no ComfyUI graph")
        elif chunk["after_idat"] or chunk["bytes"] > GRAPH_LIMIT:
            problems.append(f"{need} is {chunk['bytes']} bytes after the image data: "
                            f"Civitai drops a graph this big")
    if "civitaiResources" not in by_key:
        lines.append("  note: no civitaiResources chunk, so Civitai cannot link a resource or workflow")
    if problems:
        lines.extend("  x " + problem for problem in problems)
        return False, "\n".join(lines)
    lines.append("  ok: prompt and workflow are there, before the image data")
    return True, "\n".join(lines)


def main(argv) -> int:
    files = [a for a in argv if not a.startswith("-")]
    if not files:
        print(__doc__.strip().splitlines()[3].strip())
        return 2
    failed = 0
    for name in files:
        ok, text = report(name)
        print(text)
        if not ok:
            failed += 1
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
