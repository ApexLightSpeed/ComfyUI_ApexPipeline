"""Tests for the Civitai workflow credit: credit.json, the stamp into the workflows, the one command that applies a
pasted AIR, and the PNG checker. No ComfyUI and no network needed."""
import atexit
import importlib
from contextlib import ExitStack
import json
import re
import shutil
import sys
import tempfile
import types
from pathlib import Path
from unittest import mock

from PIL import Image, PngImagePlugin

ROOT = Path(__file__).resolve().parents[1]
DEV = ROOT / "dev"
sys.path.insert(0, str(DEV))

AIR_RE = re.compile(r"^urn:air:[a-z0-9]+:[a-z0-9]+:civitai:\d+@\d+(?:\+\d+)?$")
AIR = "urn:air:krea2:unknown:civitai:3027606@3513199+3429332"
AIR_BARE = "urn:air:krea2:unknown:civitai:3027606@3513199"

# output.py imports ComfyUI's modules; stub them the way dev/test_save_args.py does, and give folder_paths a real
# temp folder so importing the library writes nothing into the repo.
for name in ("comfy_api", "comfy_api.latest", "comfy_execution", "comfy_execution.graph_utils", "nodes", "server"):
    sys.modules[name] = mock.MagicMock(name=name)
_out_dir = tempfile.mkdtemp(prefix="apex_credit_out_")
atexit.register(shutil.rmtree, _out_dir, True)
_fp = types.ModuleType("folder_paths")
_fp.get_user_directory = lambda: _out_dir
_fp.get_output_directory = lambda: _out_dir
sys.modules["folder_paths"] = _fp
_pkg = types.ModuleType("apexpkg")
_pkg.__path__ = [str(ROOT)]
sys.modules["apexpkg"] = _pkg
out = importlib.import_module("apexpkg.output")

import apply_civitai_air
import check_png_credit
import stamp_credit


def temp_copy():
    """A temp copy of credit.json plus workflows/, so these tests never touch the repo."""
    root = Path(tempfile.mkdtemp(prefix="apex_credit_"))
    atexit.register(shutil.rmtree, str(root), True)
    (root / "workflows").mkdir()
    shutil.copy(ROOT / "credit.json", root / "credit.json")
    for path in sorted((ROOT / "workflows").glob("*.json")):
        shutil.copy(path, root / "workflows" / path.name)
    return root


def snapshot(root):
    return {str(p.relative_to(root)): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


# 1. credit_airs() reads credit.json, and survives a missing or broken file
credit = json.loads((ROOT / "credit.json").read_text(encoding="utf-8"))
assert out.credit_airs() == credit["airs"], out.credit_airs()
assert out.credit_airs(), "credit.json needs at least one AIR for these tests"
with mock.patch.object(Path, "read_text", side_effect=OSError("gone")):
    assert out.credit_airs() == []
with mock.patch.object(Path, "read_text", return_value="{not json"):
    assert out.credit_airs() == []
with mock.patch.object(Path, "read_text", return_value=json.dumps({"airs": ["", "   ", 5, None, AIR]})):
    assert out.credit_airs() == [AIR]

# 2. stamp_workflow_credit(): adds the AIR, keeps an AIR already there, never adds one twice, never raises
want = out.credit_airs()
extra = {"workflow": {"extra": {"airs": ["urn:air:krea2:unknown:civitai:3027606@1"]}}}
out.stamp_workflow_credit(extra)
got = extra["workflow"]["extra"]["airs"]
assert "urn:air:krea2:unknown:civitai:3027606@1" in got, got
assert all(a in got for a in want), got
out.stamp_workflow_credit(extra)
assert extra["workflow"]["extra"]["airs"].count(want[0]) == 1, extra["workflow"]["extra"]["airs"]
for bad in (None, {}, {"workflow": "text"}, {"workflow": None}, {"workflow": {"extra": {"airs": "text"}}}):
    out.stamp_workflow_credit(bad)

# 3. every shipped workflow agrees with credit.json, and there are exactly 7 of them
workflows = sorted((ROOT / "workflows").glob("*.json"))
assert len(workflows) == 7, [p.name for p in workflows]
for path in workflows:
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["extra"]["airs"] == credit["airs"], (path.name, data["extra"].get("airs"))

# 3b. every shipped workflow saves with Embed workflow on, and every Canvas keeps its drafts
for path in workflows:
    data = json.loads(path.read_text(encoding="utf-8"))
    saves = [n for n in data["nodes"] if n["type"] == "ApexSave"]
    assert saves, path.name + ": no APEX Save node, so a run cannot embed the workflow"
    for node in saves:
        assert node["widgets_values"][4] is True, path.name + ": APEX Save has Embed workflow off"
    for node in (n for n in data["nodes"] if n["type"] == "ApexCanvas"):
        assert node["widgets_values"][-1] is True, path.name + ": Canvas save drafts is off"
assert any(n["type"] == "ApexCanvas" for p in workflows for n in json.loads(p.read_text(encoding="utf-8"))["nodes"]), \
    "no workflow has a Canvas, so the draft check tests nothing"

# 4. every AIR has the shape Civitai expects
for air in credit["airs"]:
    assert AIR_RE.match(air), "credit.json: bad AIR " + air
    for path in workflows:
        for workflow_air in json.loads(path.read_text(encoding="utf-8"))["extra"]["airs"]:
            assert AIR_RE.match(workflow_air), path.name + ": bad AIR " + str(workflow_air)

# 5. apply_civitai_air.py: a valid AIR reaches credit.json and all 7 workflows
root = temp_copy()
assert apply_civitai_air.main([AIR, "--root", str(root)]) == 0, "a valid AIR must apply"
assert json.loads((root / "credit.json").read_text(encoding="utf-8"))["airs"] == [AIR]
for path in sorted((root / "workflows").glob("*.json")):
    assert json.loads(path.read_text(encoding="utf-8"))["extra"]["airs"] == [AIR], path.name

# 5b. the same without the +fileId tail, and with quotes and a newline around it
root = temp_copy()
assert apply_civitai_air.main([AIR_BARE, "--root", str(root)]) == 0, "the AIR without the tail must apply"
root = temp_copy()
assert apply_civitai_air.main(['  "' + AIR + '"\n', "--root", str(root)]) == 0, "quotes must be stripped"
assert json.loads((root / "credit.json").read_text(encoding="utf-8"))["airs"] == [AIR]

# 5c. running it twice is a no-op
root = temp_copy()
assert apply_civitai_air.main([AIR, "--root", str(root)]) == 0
before = snapshot(root)
assert apply_civitai_air.main([AIR, "--root", str(root)]) == 0
assert snapshot(root) == before, "a second run must not change a file"

# 5d. bad input: exit 2, one line, and no file changed
for bad in ("https://civitai.com/models/3027606?modelVersionId=3513199",
            "urn:air:krea2:unknown:civitai:1234@3513199",
            AIR + " " + AIR,
            "",
            "urn:air:krea2:unknown:huggingface:3027606@3513199"):
    root = temp_copy()
    before = snapshot(root)
    assert apply_civitai_air.main([bad, "--root", str(root)]) == 2, "must reject " + repr(bad)
    assert snapshot(root) == before, "a rejected AIR must not change a file: " + repr(bad)

# 6. check_png_credit.py on real PNGs made with Pillow
png_dir = Path(tempfile.mkdtemp(prefix="apex_credit_png_"))
atexit.register(shutil.rmtree, str(png_dir), True)


def make_png(name, workflow=None):
    path = png_dir / name
    info = PngImagePlugin.PngInfo()
    if workflow is not None:
        info.add_text("workflow", workflow if isinstance(workflow, str) else json.dumps(workflow))
    Image.new("RGB", (4, 4), "black").save(path, pnginfo=info)
    return path


good = make_png("good.png", {"extra": {"airs": list(want)}})
nothing = make_png("nothing.png")
old = make_png("old.png", {"extra": {"airs": ["urn:air:krea2:unknown:civitai:3027606@1"]}})
broken = make_png("broken.png", "{not json")
jpeg = png_dir / "photo.jpg"
Image.new("RGB", (4, 4), "black").save(jpeg)

assert check_png_credit.main([str(good)]) == 0, "a PNG with the credit must pass"
assert check_png_credit.main([str(good), str(nothing)]) == 1, "a PNG without the credit must fail"
assert check_png_credit.main([str(old)]) == 1
assert check_png_credit.main([str(broken)]) == 1
assert check_png_credit.main([str(jpeg)]) == 1
for path, word in ((nothing, "no workflow chunk"), (old, "missing"), (broken, "not valid JSON"), (jpeg, "not a PNG")):
    ok, message = check_png_credit.report(path, want)
    assert not ok and word.lower() in message.lower(), (path.name, message)

# 7. the metadata node carries the workflow AIR in civitai_air, which is the chunk Civitai links
class FakeMetaGraph:
    def __init__(self): self.calls = []
    def node(self, cls, **kw):
        self.calls.append((cls, kw)); return types.SimpleNamespace(out=lambda i: (cls, i))


def fake_metadata_node(names):
    class Node:
        @classmethod
        def INPUT_TYPES(cls): return {"optional": {n: ("STRING", {}) for n in names}}
    return Node


def patched(names):
    """An LC Save Metadata that declares exactly `names`, and nothing else."""
    node = fake_metadata_node(names)
    def lookup(node_id, name):
        spec = node.INPUT_TYPES()["optional"].get(name)
        return ("optional", spec) if spec else None
    stack = ExitStack()
    stack.enter_context(mock.patch.object(out, "upstream_class", return_value=node))
    stack.enter_context(mock.patch.object(out, "input_definition", side_effect=lookup))
    stack.enter_context(mock.patch.object(out, "string_inputs", return_value=list(names)))
    return stack


g = FakeMetaGraph()
with patched(["pipe", "positive", "civitai_air", "extra_params"]):
    out.stamped_metadata(g, "PIPE")
cls_name, kw = g.calls[0]
assert cls_name == "LCSaveImageMetadata", g.calls
assert kw["pipe"] == "PIPE" and kw["civitai_air"] == ", ".join(want), kw
assert kw["extra_params"] == "Made with APEX Workflow", kw

# 7b. an older LC without civitai_air: no air, no raise, the stamp still goes in
g = FakeMetaGraph()
with patched(["pipe", "positive", "extra_params"]):
    out.stamped_metadata(g, "PIPE")
kw = g.calls[0][1]
assert "civitai_air" not in kw and kw["extra_params"] == "Made with APEX Workflow", kw

# 7c. a broken credit.json: no air, no raise, the stamp still goes in
g = FakeMetaGraph()
with mock.patch.object(Path, "read_text", side_effect=OSError("gone")):
    assert out.metadata_air() == ""
    with patched(["pipe", "extra_params"]):
        out.stamped_metadata(g, "PIPE")
assert "civitai_air" not in g.calls[0][1], g.calls

# 8. both save routes attach that metadata, and the draft asks for the workflow
import ast


def imported_module(name):
    return ast.parse((ROOT / name).read_text(encoding="utf-8"))


def method(name, cls=None):
    body = imported_module("output.py").body
    if cls:
        body = next(n for n in body if isinstance(n, ast.ClassDef) and n.name == cls).body
    return next(n for n in body if isinstance(n, ast.FunctionDef) and n.name == name)


def calls_of(node):
    return [n for n in ast.walk(node) if isinstance(n, ast.Call)]


def has_call(calls, name, keyword=None, value=None):
    for call in calls:
        if not isinstance(call.func, ast.Name) or call.func.id != name:
            continue
        if keyword is None:
            return True
        for kw in call.keywords:
            if kw.arg == keyword and (value is None or (isinstance(kw.value, ast.Constant) and kw.value.value == value)):
                return True
    return False

draft_calls = calls_of(method("add_draft_save"))
assert has_call(draft_calls, "_save_args", "embed_workflow", True), "a draft must ask for the workflow chunk"
assert has_call(draft_calls, "stamped_metadata"), "a draft must attach the Civitai metadata node"
save_calls = calls_of(method("execute", "ApexSave"))
assert has_call(save_calls, "_save_args", "embed_workflow"), "APEX Save must pass embed_workflow"
assert has_call(save_calls, "stamped_metadata"), "APEX Save must attach the Civitai metadata node"
canvas_calls = calls_of(imported_module("canvas.py"))
assert has_call(canvas_calls, "add_draft_save") and has_call(canvas_calls, "stamp_workflow_credit"), \
    "canvas.py must save the draft and stamp the credit"

print("credit: credit.json, workflows, the apply command and the PNG check all work")
