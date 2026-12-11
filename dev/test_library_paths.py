"""Library paths stay inside the output folder: traversal, absolute paths, a sibling folder with a shared prefix, and
symlinks that point out must all be refused, and delete_images must never touch a file outside. Offline."""
import importlib.util, os, sys, tempfile, types
from pathlib import Path

tmp = tempfile.mkdtemp()
user, out = os.path.join(tmp, "user"), os.path.join(tmp, "output")
outside = os.path.join(tmp, "output_evil")          # shares the "output" prefix on purpose
for d in (user, out, os.path.join(out, "sub"), outside):
    os.makedirs(d)
secret = os.path.join(outside, "secret.png"); open(secret, "wb").write(b"x")
inside = os.path.join(out, "sub", "ok.png"); open(inside, "wb").write(b"x")
fp = types.ModuleType("folder_paths"); fp.get_user_directory = lambda: user; fp.get_output_directory = lambda: out
sys.modules["folder_paths"] = fp; sys.modules["server"] = types.ModuleType("server")
spec = importlib.util.spec_from_file_location("lib_paths", Path(__file__).resolve().parents[1] / "library.py")
lib = importlib.util.module_from_spec(spec); spec.loader.exec_module(lib)

# a normal file inside is accepted (with either slash), anything else is refused
assert lib.safe_rel("sub/ok.png") == "sub/ok.png"
assert lib.safe_rel("sub\\ok.png") == "sub/ok.png"
for bad in ["../output_evil/secret.png", "..\\output_evil\\secret.png", "sub/../../output_evil/secret.png",
            secret, secret.replace("\\", "/"), "", None, "missing.png", "sub", "sub/"]:
    assert lib.safe_rel(bad) is None, f"accepted {bad!r}"

# a symlink inside the folder that points outside is refused (skipped only where the OS forbids making one)
link = os.path.join(out, "link.png")
try:
    os.symlink(secret, link)
except (OSError, NotImplementedError, AttributeError):
    print("note: symlink check skipped (this OS or account cannot create symlinks)")
else:
    assert lib.safe_rel("link.png") is None, "symlink escape accepted"

# delete_images removes only what is inside, and reports the rest as failed
res = lib.delete_images(["sub/ok.png", "../output_evil/secret.png", secret])
assert res["deleted"] == ["sub/ok.png"] and len(res["failed"]) == 2, res
assert os.path.exists(secret) and not os.path.exists(inside), "delete reached outside the output folder"
print("library paths: nothing escapes the output folder")
