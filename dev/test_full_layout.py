"""APEX_Full_Workflow reads left to right: group 03 sits to the right of group 02, not below the others."""
import json
from pathlib import Path
d = json.loads((Path(__file__).resolve().parents[1] / "workflows/APEX_Full_Workflow.json").read_text(encoding="utf-8"))
g = {x["id"]: x["bounding"] for x in d["groups"]}
assert g[3][0] >= g[2][0] + g[2][2], f"group 3 {g[3]} is not right of group 2 {g[2]}"
assert g[3][1] == g[2][1] == g[1][1], "groups share one top edge"
pos = {n["id"]: n["pos"] for n in d["nodes"]}
for nid, x in {8: 4180, 9: 4800, 10: 5360, 11: 5980, 12: 6540}.items():
    assert pos[nid] == [x, 0], (nid, pos[nid])
print("full workflow layout: horizontal")
