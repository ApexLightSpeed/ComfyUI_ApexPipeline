# The Comfy Registry scanner flagged the text ".bind(" in JavaScript. Keep it out of the browser code AND out of every
# other file that ships, because we do not know whether the scanner reads only .js files or the whole archive.
import sys, tempfile, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_zip

needle = ".bind("
hits = [str(p.relative_to(ROOT)) for p in (ROOT / "web").rglob("*.js") if needle in p.read_text(encoding="utf-8")]
assert not hits, f"in web/: {hits}"

with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp) / "apex.zip"
    build_zip.build(path)
    with zipfile.ZipFile(path) as archive:
        packaged = [n for n in archive.namelist() if needle in archive.read(n).decode("utf-8", errors="ignore")]
assert not packaged, f"in the release ZIP: {packaged}"
print("registry scan: no .bind( anywhere in web/ or in the release ZIP")
