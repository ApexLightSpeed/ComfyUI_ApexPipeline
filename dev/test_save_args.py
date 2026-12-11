"""An older LC123 without `hash_resources` / `metadata` on LC Save Image must not fail a Canvas run:
unknown save inputs are dropped, and a missing save node skips the draft (never the run). No ComfyUI needed."""
import ast, importlib, sys, types
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for name in ("comfy_api", "comfy_api.latest", "comfy_execution", "comfy_execution.graph_utils", "nodes", "server"):
    sys.modules[name] = mock.MagicMock(name=name)
import tempfile
_tmp = tempfile.mkdtemp()   # a real folder outside the repo, so importing the library writes nothing into the repo
_fp = types.ModuleType("folder_paths")
_fp.get_user_directory = lambda: _tmp
_fp.get_output_directory = lambda: _tmp
sys.modules["folder_paths"] = _fp
pkg = types.ModuleType("apexpkg"); pkg.__path__ = [str(ROOT)]; sys.modules["apexpkg"] = pkg
out = importlib.import_module("apexpkg.output")


class FakeGraph:
    def __init__(self): self.calls = []
    def node(self, cls, **kw):
        self.calls.append((cls, kw)); return types.SimpleNamespace(out=lambda i: (cls, i))


def supported(*names):
    return lambda node_id, name: ("optional", ()) if name in names else None


# 1. _save_args keeps only the inputs the installed LCSaveImage declares
with mock.patch.object(out, "input_definition", side_effect=supported("images", "filename", "hash_resources")):
    got = out._save_args(images=1, filename="x", hash_resources=True, metadata=2)
assert got == {"images": 1, "filename": "x", "hash_resources": True}, got

# 1b. a schema that cannot be read at all must not strip the save down to nothing: pass everything through
with mock.patch.object(out, "input_definition", return_value=None):
    assert out._save_args(images=1, filename="x", metadata=2) == {"images": 1, "filename": "x", "metadata": 2}

# 2. a draft save on an LC Save Image without hash_resources / metadata still saves, with only supported inputs
g = FakeGraph()
with mock.patch.object(out, "input_definition", side_effect=supported("images", "filename", "path", "format", "quality", "embed_workflow", "embed_civitai")), \
     mock.patch.object(out, "upstream_class", return_value=object), mock.patch.object(out, "stamped_metadata", return_value="META"):
    out.add_draft_save(g, "IMG", "PIPE")
saves = [kw for cls, kw in g.calls if cls == "LCSaveImage"]
assert len(saves) == 1 and "hash_resources" not in saves[0] and "metadata" not in saves[0], saves

# 3. a newer LC Save Image still gets both
g = FakeGraph()
with mock.patch.object(out, "input_definition", return_value=("optional", ())), \
     mock.patch.object(out, "upstream_class", return_value=object), mock.patch.object(out, "stamped_metadata", return_value="META"):
    out.add_draft_save(g, "IMG", "PIPE")
saves = [kw for cls, kw in g.calls if cls == "LCSaveImage"]
assert saves[0]["hash_resources"] is True and saves[0]["metadata"] == "META", saves

# 4. no LC Save Image registered: the draft is skipped quietly, nothing raises, nothing is added
g = FakeGraph()
with mock.patch.object(out, "upstream_class", return_value=None):
    out.add_draft_save(g, "IMG", "PIPE")
assert g.calls == [], g.calls

# 5. the Canvas wraps the draft save, so any other draft failure cannot fail the run
tree = ast.parse((ROOT / "canvas.py").read_text(encoding="utf-8"))
guarded = False
for node in ast.walk(tree):
    if isinstance(node, ast.Try) and any(isinstance(n, ast.Call) and getattr(n.func, "id", "") == "add_draft_save"
                                         for b in node.body for n in ast.walk(b)):
        guarded = True
assert guarded, "canvas.py: add_draft_save must sit inside try/except"
print("save args: only supported inputs pass, missing save node skips the draft")
