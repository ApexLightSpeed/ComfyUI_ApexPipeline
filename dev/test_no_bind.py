# Registry YARA rule flags the text ".bind(" in JavaScript. Keep it out of web/.
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
hits = [str(p.relative_to(ROOT)) for p in (ROOT / "web").rglob("*.js")
        if ".bind(" in p.read_text(encoding="utf-8")]
assert not hits, hits
print("registry scan: no .bind( in web/")
