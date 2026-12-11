"""Offline tests for drafts housekeeping: the drafts folder stays small, and nothing you kept is removed."""
import os, sys, tempfile, types, json, importlib.util
from pathlib import Path
from PIL import Image

tmp = tempfile.mkdtemp()
user, out = os.path.join(tmp, "user"), os.path.join(tmp, "output")
os.makedirs(os.path.join(out, "APEX", "drafts")); os.makedirs(os.path.join(user, "default", "apex"))
fp = types.ModuleType("folder_paths"); fp.get_user_directory = lambda: user; fp.get_output_directory = lambda: out
sys.modules["folder_paths"] = fp; sys.modules["server"] = types.ModuleType("server")
spec = importlib.util.spec_from_file_location("lib", Path(__file__).resolve().parents[1] / "library.py")
lib = importlib.util.module_from_spec(spec); spec.loader.exec_module(lib)
D = os.path.join(out, "APEX", "drafts")

def make(folder, name, age):
    path = os.path.join(folder, name); Image.new("RGB", (8, 8)).save(path) if name.endswith(".png") else open(path, "w").write("x")
    t = 1_800_000_000 - age; os.utime(path, (t, t)); return path
def left(): return sorted(n for n in os.listdir(D))
def fresh():
    for n in os.listdir(D): os.remove(os.path.join(D, n))
    for i in range(25): make(D, f"APEX_draft_{i:02d}.png", age=(25 - i) * 10)      # draft_24 is the newest

# 1) over the limit: the newest keep-1 stay (room for the new draft), the rest go; files elsewhere are untouched
fresh(); other = make(out, "final_00001.png", 9999); note = make(D, "readme.txt", 9999)
assert lib.prune_drafts(keep=20) == 6, "25 files, 19 stay -> 6 removed"
assert left() == sorted([f"APEX_draft_{i:02d}.png" for i in range(6, 25)] + ["readme.txt"]), left()
assert os.path.exists(other) and os.path.exists(note)
# 2) under the limit: nothing happens
assert lib.prune_drafts(keep=20) == 0 and lib.prune_drafts(keep=100) == 0
# 2b) a file that vanishes between the listing and the sort must not break pruning
fresh(); real_stat = os.path.getmtime
def _gone_24(path, _real=real_stat):
    if str(path).endswith("APEX_draft_24.png"): raise OSError("gone")
    return _real(path)
os.path.getmtime = _gone_24
try:
    assert lib.prune_drafts(keep=20) == 6, "a file with no readable time sorts last; pruning goes on"
finally:
    os.path.getmtime = real_stat
assert not os.path.exists(os.path.join(D, "APEX_draft_24.png"))            # the one with no time went first
assert os.path.exists(os.path.join(D, "APEX_draft_23.png"))                # the real newest one stays

# 3) anything you did something with survives
fresh()
json.dump({"images": {
    "APEX/drafts/APEX_draft_00.png": {"rating": 4}, "APEX/drafts/APEX_draft_01.png": {"flag": "pick"},
    "APEX/drafts/APEX_draft_02.png": {"tags": ["keeper"]}, "APEX/drafts/APEX_draft_03.png": {"notes": "n"},
    "APEX/drafts/APEX_draft_04.png": {"collections": ["c1"]},
    "APEX/drafts/APEX_draft_05.png": {"flag": "reject", "rating": 0}}}, open(lib.RATINGS._path(), "w"))
removed = lib.prune_drafts(keep=20)
assert all(os.path.exists(os.path.join(D, f"APEX_draft_{i:02d}.png")) for i in range(5)), left()      # the five kept ones
assert not os.path.exists(os.path.join(D, "APEX_draft_05.png")), "a rejected, unrated draft may go"
assert removed == 1 and len(left()) == 24, (removed, len(left()))
# 4) unreadable ratings: remove nothing
fresh(); open(lib.RATINGS._path(), "w").write("{ not json")
assert lib.prune_drafts(keep=20) == 0 and len(left()) == 25
# 6) liking: any image can be liked; it is a filter; a liked draft is never pruned; unliking makes it prunable again
fresh()
if os.path.exists(lib.RATINGS._path()): os.remove(lib.RATINGS._path())
lib.RATINGS.data = None                                          # forget the cached ratings of the earlier steps
drafts = lambda **kw: [i["path"] for i in lib.list_images(**kw)["items"] if i["path"].startswith("APEX/drafts/")]
r = lib.rate("APEX/drafts/APEX_draft_00.png", liked=True)
assert r["liked"] is True and lib.rate("APEX/drafts/APEX_draft_01.png", rating=3)["liked"] is False      # liked is its own mark
assert lib.rate("APEX/drafts/APEX_draft_01.png", liked=None)["liked"] is False                         # None = leave as is
assert [i["path"] for i in lib.list_images(liked=True)["items"]] == ["APEX/drafts/APEX_draft_00.png"]
assert len(drafts()) == 25 and len(drafts(liked=False)) == 25 and drafts(liked=True) == ["APEX/drafts/APEX_draft_00.png"]
assert lib.prune_drafts(keep=20) == 4                          # 6 oldest are candidates; draft_00 (liked) and draft_01 (rated) stay
assert os.path.exists(os.path.join(D, "APEX_draft_00.png")) and os.path.exists(os.path.join(D, "APEX_draft_01.png")) and len(left()) == 21      # kept ones may go over the limit
lib.rate("APEX/drafts/APEX_draft_00.png", liked=False)
fresh(); lib.refresh_index()
assert lib.rate("APEX/drafts/APEX_draft_00.png", liked=False)["liked"] is False
assert lib.prune_drafts(keep=20) == 5 and not os.path.exists(os.path.join(D, "APEX_draft_00.png"))   # draft_01 is still rated

# 7) automatic cleanup can be switched off in the library settings, and back on
fresh()
if os.path.exists(lib.RATINGS._path()): os.remove(lib.RATINGS._path())
lib.RATINGS.data = None                                          # step 4 left a corrupt ratings file on purpose
assert lib.settings_set({"prune_drafts": False})["prune_drafts"] is False
assert lib.prune_drafts(keep=20) == 0 and len(left()) == 25, "switched off: nothing is removed"
assert lib.settings_set({"prune_drafts": True})["prune_drafts"] is True
assert lib.prune_drafts(keep=20) == 6, "switched on again: the old drafts go"

# 5) no drafts folder: nothing to do
os.rmdir(D) if not os.listdir(D) else [os.remove(os.path.join(D, n)) for n in os.listdir(D)] and os.rmdir(D)
assert lib.prune_drafts(keep=20) == 0
print("drafts: all tests passed")
