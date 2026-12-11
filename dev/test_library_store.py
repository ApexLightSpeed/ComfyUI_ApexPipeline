"""Library JSON storage is safe: a failed write leaves the old file alone and no temp file behind, and writers on one
path never share a temp file. Offline, uses a temp folder only."""
import importlib.util, json, os, sys, tempfile, threading, types
from pathlib import Path
from unittest import mock

tmp = tempfile.mkdtemp()
user, out = os.path.join(tmp, "user"), os.path.join(tmp, "output")
os.makedirs(user); os.makedirs(out)
fp = types.ModuleType("folder_paths"); fp.get_user_directory = lambda: user; fp.get_output_directory = lambda: out
sys.modules["folder_paths"] = fp
sys.modules["server"] = types.ModuleType("server")
spec = importlib.util.spec_from_file_location("lib_store", Path(__file__).resolve().parents[1] / "library.py")
lib = importlib.util.module_from_spec(spec); spec.loader.exec_module(lib)

path = os.path.join(tmp, "store.json")
leftovers = lambda: [n for n in os.listdir(tmp) if n.endswith(".tmp")]

# 1. a normal write round-trips and leaves no temp file
lib._write_json(path, {"a": 1})
assert json.load(open(path, encoding="utf-8")) == {"a": 1} and not leftovers(), leftovers()

# 2. a write that fails half way keeps the old file and removes its temp file
try:
    lib._write_json(path, {"a": object()})
    raise AssertionError("an unserialisable value must raise")
except TypeError:
    pass
assert json.load(open(path, encoding="utf-8")) == {"a": 1}, "old file was damaged"
assert not leftovers(), f"temp file left behind: {leftovers()}"

# 3. two writes to one path never use the same temp name
names = []
real_replace = os.replace
with mock.patch.object(lib.os, "replace", side_effect=lambda src, dst: (names.append(src), real_replace(src, dst))[1]):
    lib._write_json(path, {"n": 1}); lib._write_json(path, {"n": 2})
assert len(names) == 2 and names[0] != names[1], names

# 4. many threads saving one path end with one complete, valid file and no temp files
errors = []
def writer(k):
    try:
        for i in range(25):
            with lib._LOCK:   # Store.save holds this lock, so real writers are serialised the same way
                lib._write_json(path, {"writer": k, "i": i, "pad": "x" * 2000})
    except Exception as error:
        errors.append(repr(error))
threads = [threading.Thread(target=writer, args=(k,)) for k in range(6)]
[t.start() for t in threads]; [t.join() for t in threads]
final = json.load(open(path, encoding="utf-8"))
assert not errors, errors
assert final["i"] == 24 and len(final["pad"]) == 2000, final["i"]
assert not leftovers(), leftovers()
print("library store: writes are atomic and leave nothing behind")
