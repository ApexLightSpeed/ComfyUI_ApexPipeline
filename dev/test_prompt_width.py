"""Prompt boxes take a whole row (not half of a two-column grid) and get five rows; the edit cards in the shipped
workflows are tall enough for that. Static check on web/surfaces.js, web/surfaces/controls.js and workflows/*.json."""
import json, re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# 1. every surface section that lists a prompt field also spans it
for n, line in enumerate((ROOT / "web/surfaces.js").read_text(encoding="utf-8").splitlines(), 1):
    for field in ("prompt", "prompt_text"):
        m = re.search(r'\["[^"]+", "[^"]*", \[([^\]]*)\](, [^\]]*)?\]', line)
        if m and f'"{field}"' in m.group(1).split(","):
            assert re.search(r'span: \[[^\]]*"%s"' % field, line), f"web/surfaces.js:{n}: section with {field!r} has no span"

# 2. the prompt textarea has five rows
controls = (ROOT / "web/surfaces/controls.js").read_text(encoding="utf-8")
assert re.search(r'name === "prompt_text"\s*\?\s*5', controls) or '"prompt_text" ? 5' in controls, "prompt rows are not 5"

# 3. edit cards are tall enough
MIN_HEIGHT = {"ApexImageIn": 640, "ApexInpaint": 800, "ApexOutpaint": 840, "ApexIdentityEdit": 800}
for path in sorted((ROOT / "workflows").glob("*.json")):
    for node in json.loads(path.read_text(encoding="utf-8"))["nodes"]:
        need = MIN_HEIGHT.get(node["type"])
        if need:
            assert node["size"][1] >= need, f"{path.name}: {node['type']} is {node['size']}, needs height >= {need}"
print("prompt width: prompts span a full row, 5 rows, cards tall enough")
