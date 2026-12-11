"""No backend sends `apex_timing`, so the timing panel and its helpers must not ship."""
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1] / "web"
assert not (ROOT / "core/timing_summary.js").exists() and not (ROOT / "core/timer.js").exists(), "dead timing files still exist"
for p in ROOT.rglob("*"):
    if p.suffix in (".js", ".css"):
        text = p.read_text(encoding="utf-8")
        for word in ("timingSummary", "attachTimingSummary", "apx-timing-summary", "timing_summary"):
            assert word not in text, f"{p.relative_to(ROOT.parent)} still mentions {word}"
print("timing UI: removed")
