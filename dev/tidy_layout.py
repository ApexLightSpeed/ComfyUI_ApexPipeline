#!/usr/bin/env python3
"""Lays out every shipped workflow: rows read left to right, one common card height per workflow, no overlaps,
a group box around each stage with node frames tinted to match it. Also (re)stamps the Civitai credit.
Run after dev/build_workflows.py:  python dev/build_workflows.py && python dev/tidy_layout.py"""
import json
from pathlib import Path

root = Path(__file__).resolve().parents[1]
GAP_X, GAP_Y, PAD, TITLE = 100, 240, 30, 40
TONES = ["#3a2f18", "#1f2b47", "#2c2347"]            # gold, midnight blue, violet (matches the header art)

# file -> (card height, rows of node ids, groups [(title, ids)]). A card grows by itself if its content needs more.
SPEC = {
    "APEX_Full_Workflow.json": (1500, [[1, 2, 3, 4, 5, 6, 7], [8, 9, 10, 11, 12]],
        [("01 · Models and generate", [1, 2, 3]), ("02 · Fix", [4, 5, 6, 7]), ("03 · Hands, upscale, save", [8, 9, 10, 11, 12])]),
    "APEX_Generate.json": (1500, [[1, 2, 3]], [("01 · Models and generate", [1, 2]), ("02 · Save", [3])]),
    "APEX_Fix_Existing_Image.json": (1200, [[1, 2, 3, 4, 5, 6, 7], [8, 9, 10, 11, 12]],
        [("01 · Picture and models", [1, 2, 3]), ("02 · Fix", [4, 5, 6, 7]), ("03 · Hands, upscale, save", [8, 9, 10, 11, 12])]),
    "APEX_Identity_Edit.json": (1200, [[1, 4, 2, 3], [5, 6, 7, 8]],
        [("01 · Pictures and models", [1, 4, 2, 3]), ("02 · Edit and fix", [5, 6, 7]), ("03 · Save", [8])]),
    "APEX_Inpaint.json": (1200, [[1, 2, 3, 4, 5]], [("01 · Picture and models", [1, 2, 3]), ("02 · Inpaint", [4]), ("03 · Save", [5])]),
    "APEX_Outpaint.json": (1200, [[1, 2, 3, 4, 5]], [("01 · Picture and models", [1, 2, 3]), ("02 · Outpaint", [4]), ("03 · Save", [5])]),
    "APEX_Upscale.json": (1200, [[1, 2, 3, 4, 5]], [("01 · Picture and models", [1, 2, 3]), ("02 · Upscale", [4]), ("03 · Save", [5])]),
}


def shade(hex_color, f):
    c = hex_color.lstrip("#")
    return "#" + "".join(f"{min(255, int(int(c[i:i + 2], 16) * f)):02x}" for i in (0, 2, 4))


def tidy(path, height, rows, groups):
    data = json.loads(path.read_text(encoding="utf-8"))
    nodes = {n["id"]: n for n in data["nodes"]}
    placed = {i for r in rows for i in r}
    assert placed <= set(nodes), (path.name, placed - set(nodes))
    y = 0
    for row in rows:
        x = 0
        for nid in row:
            n = nodes[nid]
            n["pos"] = [x, y]
            n["size"] = [n["size"][0], height]
            x += n["size"][0] + GAP_X
        y += height + GAP_Y
    # notes sit to the left of the first row, top aligned
    for n in data["nodes"]:
        if n["id"] not in placed:
            n["pos"] = [-(n["size"][0] + GAP_X * 2), 0]
    data["groups"] = []
    for i, (title, ids) in enumerate(groups):
        tone = TONES[i % len(TONES)]
        members = [nodes[j] for j in ids]
        x0 = min(m["pos"][0] for m in members) - PAD
        y0 = min(m["pos"][1] for m in members) - PAD - TITLE
        x1 = max(m["pos"][0] + m["size"][0] for m in members) + PAD
        y1 = max(m["pos"][1] + m["size"][1] for m in members) + PAD
        data["groups"].append({"id": i + 1, "title": title, "bounding": [x0, y0, x1 - x0, y1 - y0], "color": tone, "font_size": 24, "flags": {}})
        for m in members:
            m["color"], m["bgcolor"] = shade(tone, 0.8), tone
    for n in data["nodes"]:      # Image In's seed feeds the pipe every stage reads: re-rolling it recomputes everything after it
        if n.get("type") == "ApexImageIn" and isinstance(n.get("widgets_values"), list):
            n["widgets_values"] = ["fixed" if v == "randomize" else v for v in n["widgets_values"]]
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def overlaps(data):
    boxes = [(n["id"], *n["pos"], *n["size"]) for n in data["nodes"]]
    bad = []
    for a in range(len(boxes)):
        for b in range(a + 1, len(boxes)):
            _, ax, ay, aw, ah = boxes[a]; _, bx, by, bw, bh = boxes[b]
            if ax < bx + bw and bx < ax + aw and ay < by + bh and by < ay + ah:
                bad.append((boxes[a][0], boxes[b][0]))
    return bad


if __name__ == "__main__":
    credit = json.loads((root / "credit.json").read_text(encoding="utf-8"))
    for name, (height, rows, groups) in SPEC.items():
        p = root / "workflows" / name
        tidy(p, height, rows, groups)
        d = json.loads(p.read_text(encoding="utf-8"))
        d.setdefault("extra", {})["airs"] = list(credit["airs"])
        p.write_text(json.dumps(d, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        gb = [g["bounding"] for g in d["groups"]]
        group_overlap = [(i, j) for i in range(len(gb)) for j in range(i + 1, len(gb))
                         if gb[i][0] < gb[j][0] + gb[j][2] and gb[j][0] < gb[i][0] + gb[i][2] and gb[i][1] < gb[j][1] + gb[j][3] and gb[j][1] < gb[i][1] + gb[i][3]]
        print(f"{name}: {len(d['nodes'])} nodes, node overlaps {overlaps(d)}, group overlaps {group_overlap}")
