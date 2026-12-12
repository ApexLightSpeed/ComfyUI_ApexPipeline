"""Tests for dev/png_report.py: it must find the graph chunks, their size and their position."""
import atexit
import json
import shutil
import struct
import sys
import tempfile
import zlib
from pathlib import Path

from PIL import Image, PngImagePlugin

sys.path.insert(0, str(Path(__file__).resolve().parent))
import png_report

TMP = Path(tempfile.mkdtemp(prefix="apex_png_report_"))
atexit.register(shutil.rmtree, str(TMP), True)


def make_png(name, **text):
    path = TMP / name
    info = PngImagePlugin.PngInfo()
    for key, value in text.items():
        info.add_text(key, value if isinstance(value, str) else json.dumps(value))
    Image.new("RGB", (8, 8), "black").save(path, pnginfo=info)
    return path


def append_before_iend(path, key, text):
    """Add a tEXt chunk after the image data, the way LC Save Image does for a big graph."""
    raw = path.read_bytes()
    data = key.encode("latin-1") + b"\0" + text.encode("latin-1")
    body = struct.pack(">I", len(data)) + b"tEXt" + data + struct.pack(">I", zlib.crc32(b"tEXt" + data) & 0xFFFFFFFF)
    assert raw[-8:-4] == b"IEND", raw[-12:]
    path.write_bytes(raw[:-12] + body + raw[-12:])


graph = {"nodes": [], "links": []}
full = make_png("full.png", prompt=graph, workflow=graph, parameters="a cat\nSteps: 12, Seed: 1")
partial = make_png("partial.png", parameters="a cat\nSteps: 12, Seed: 1")
big = make_png("big.png", prompt=graph, workflow=graph, parameters="a cat")
append_before_iend(big, "workflow", "x" * 950_000)
jpeg = TMP / "photo.jpg"
Image.new("RGB", (8, 8), "black").save(jpeg)

# 1. the chunk reader: keys, store and position
kinds = {c["key"]: c for c in png_report.chunks(full)}
assert set(kinds) == {"prompt", "workflow", "parameters"}, sorted(kinds)
assert all(c["store"] == "tEXt" and not c["after_idat"] for c in kinds.values()), kinds

# 2. a complete PNG passes, and the report names every chunk
ok, text = png_report.report(full)
assert ok, text
for key in ("prompt", "workflow", "parameters"):
    assert key in text, text
assert "ok:" in text, text

# 3. a PNG without a workflow chunk fails and says so
ok, text = png_report.report(partial)
assert not ok and "no workflow chunk" in text, text

# 4. a graph after the image data is reported with its size, and the warning names the drop
late = [c for c in png_report.chunks(big) if c["key"] == "workflow" and c["after_idat"]]
assert late and late[0]["bytes"] > 900_000, late
ok, text = png_report.report(big)
assert "after image data" in text and str(late[0]["bytes"]) in text and "drops" in text.lower(), text
assert not ok, "a graph Civitai drops must not pass"

# 5. a file that is not a PNG fails clearly, without raising
ok, text = png_report.report(jpeg)
assert not ok and "not a PNG" in text, text

# 6. the command line: 0 for a good file, 1 for a bad one, 2 with no file
assert png_report.main([str(full)]) == 0
assert png_report.main([str(full), str(partial)]) == 1
assert png_report.main([]) == 2

print("png report: all tests passed")
