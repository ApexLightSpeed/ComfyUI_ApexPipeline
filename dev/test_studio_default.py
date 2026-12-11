"""A fresh Studio card starts on an installed model file when one exists, and on ★ Recommended otherwise."""
import importlib, sys, types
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
c = importlib.import_module("apexpkg.common")

with mock.patch.object(c, "choices", return_value=["★ Recommended", "⬇ Download: x", "UNAVAILABLE: none", "real_model.safetensors", "b.safetensors"]):
    assert c.preferred_local_file("LCOptimizerPipe", "model_file") == "real_model.safetensors"
with mock.patch.object(c, "choices", return_value=["★ Recommended", "⬇ Download: x"]):
    assert c.preferred_local_file("LCOptimizerPipe", "vae") == "★ Recommended"
with mock.patch.object(c, "choices", return_value=[]):
    assert c.preferred_local_file("LCOptimizerPipe", "vae") == "★ Recommended"

seen = {}
with mock.patch.object(c, "preferred_local_file", side_effect=lambda n, i, *a: f"pick:{i}"), \
     mock.patch.object(c, "combo_input", side_effect=lambda n, i, **kw: seen.__setitem__(i, kw.get("default"))):
    c.profile_controls()
assert [seen[k] for k in ("model_file", "text_encoder", "vae")] == ["pick:model_file", "pick:text_encoder", "pick:vae"], seen
print("studio default: installed file preferred")
