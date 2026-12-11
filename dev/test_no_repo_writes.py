"""The offline tests must not leave files or folders inside the repository (a fake folder_paths once left a
'MagicMock/...' tree next to the code). Runs every other Python test in turn and compares the repo tree before and after."""
import os, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKIP_DIRS = {".git", "node_modules", "__pycache__", "dist", ".superpowers"}


def snapshot():
    seen = set()
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        rel = os.path.relpath(dirpath, ROOT)
        seen.update(os.path.join(rel, d) for d in dirnames)
        seen.update(os.path.join(rel, f) for f in filenames)
    return seen


problems = []
for test in sorted((ROOT / "dev").glob("test_*.py")):
    if test.name == Path(__file__).name:
        continue
    before = snapshot()
    result = subprocess.run([sys.executable, str(test)], cwd=ROOT, capture_output=True, text=True)
    new = sorted(snapshot() - before)
    if result.returncode != 0:
        problems.append(f"{test.name} failed (exit {result.returncode}): {result.stderr.strip().splitlines()[-1:]}")
    if new:
        problems.append(f"{test.name} left behind: {new[:3]}")
assert not problems, "\n".join(problems)
print("no repo writes: no test leaves anything inside the repository")
