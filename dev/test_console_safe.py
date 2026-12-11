"""Dev scripts must print plain ASCII. A Windows console (cp1252) cannot print characters like a tick mark, and the
script then crashes with UnicodeEncodeError even though everything it checked was fine. Static check, no output needed."""
import ast
from pathlib import Path

DEV = Path(__file__).resolve().parent
problems = []
for script in sorted(DEV.glob("*.py")):
    tree = ast.parse(script.read_text(encoding="utf-8"), filename=str(script))
    for call in (n for n in ast.walk(tree) if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "print"):
        for part in ast.walk(call):
            if isinstance(part, ast.Constant) and isinstance(part.value, str) and not part.value.isascii():
                problems.append(f"{script.name}:{part.lineno}: print() has non-ASCII text {part.value[:20]!r}")
assert not problems, "\n".join(problems)
print("console safe: every print() in dev/*.py is plain ASCII")
