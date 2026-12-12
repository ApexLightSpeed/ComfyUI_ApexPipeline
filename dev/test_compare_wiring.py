"""Partial runs (Run to here) only execute the ancestors of the target. The compare node must therefore sit
upstream of every stage's image output: compare_node()'s result may never be thrown away, and its A input (the
pass-through) is the AFTER picture. Static check, no ComfyUI needed."""
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STAGE_FILES = ["stages.py", "edit.py", "upscale.py"]


def test_compare_node_passes_after_through_a():
    tree = ast.parse((ROOT / "common.py").read_text(encoding="utf-8"))
    fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "compare_node")
    call = next(n for n in ast.walk(fn) if isinstance(n, ast.Call))
    kw = {k.arg: ast.unparse(k.value) for k in call.keywords}
    assert kw == {"image_a": "after", "image_b": "before"}, kw


def test_no_stage_discards_the_comparer():
    bad = []
    for name in STAGE_FILES:
        tree = ast.parse((ROOT / name).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Expr) and isinstance(node.value, ast.Call) \
                    and getattr(node.value.func, "id", "") == "compare_node":
                bad.append(f"{name}:{node.lineno}")
    assert not bad, f"compare_node result is discarded (comparer would be skipped on a partial run): {bad}"


def test_every_stage_returns_the_comparer_output():
    # stages.py has two paths (SAM 3 words, and the mask/person-mask paint path), each returning its comparer
    for name, expected in (("stages.py", 2), ("edit.py", 2), ("upscale.py", 1)):
        src = (ROOT / name).read_text(encoding="utf-8")
        got = src.count("compared.out(0)")
        assert got == expected, (name, got, expected)


for t in (test_compare_node_passes_after_through_a, test_no_stage_discards_the_comparer, test_every_stage_returns_the_comparer_output):
    t()
print("compare wiring: comparer is upstream of every stage image output")
