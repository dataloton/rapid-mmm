"""Guard: no assert in tests/ can never fail.

Twice a test was written with an assertion that always passes (`... or
True`). This scans every test file's syntax tree and fails on an assert
whose condition is always true:

- a truthy constant (`assert True`, `assert 1`, `assert "x"`);
- an `or` with a truthy constant among its operands (`assert x or True`);
- a non-empty tuple (`assert (x, "message")`: a tuple is always true);
- a comparison of an expression with itself (`assert x == x`).
"""

from __future__ import annotations

import ast
from pathlib import Path

TESTS = Path(__file__).resolve().parent


def _truthy_constant(node: ast.AST) -> bool:
    return isinstance(node, ast.Constant) and bool(node.value) and node.value is not Ellipsis


def always_true(test: ast.AST) -> str | None:
    """Why this assert condition can't fail, or None."""
    if _truthy_constant(test):
        return "a truthy constant"
    if isinstance(test, ast.Tuple) and test.elts:
        return "a non-empty tuple"
    if isinstance(test, ast.BoolOp) and isinstance(test.op, ast.Or):
        if any(_truthy_constant(v) for v in test.values):
            return "an `or` with a truthy constant"
    if (isinstance(test, ast.Compare) and len(test.ops) == 1
            and isinstance(test.ops[0], (ast.Eq, ast.Is, ast.LtE, ast.GtE))
            and ast.dump(test.left) == ast.dump(test.comparators[0])):
        return "a comparison of an expression with itself"
    return None


def vacuous_asserts(source: str, name: str = "<string>") -> list[str]:
    out = []
    for node in ast.walk(ast.parse(source, filename=name)):
        if isinstance(node, ast.Assert):
            why = always_true(node.test)
            if why:
                out.append(f"{name}:{node.lineno}: assert is always true ({why})")
    return out


def test_the_detector_catches_each_pattern():
    src = ("assert x or True\nassert True\nassert (x, 'msg')\nassert y == y\n"
           "assert x or 1\nassert x\nassert x or y\nassert x == y\nassert not False or x\n")
    found = vacuous_asserts(src)
    assert [f.split(":")[1] for f in found] == ["1", "2", "3", "4", "5"]


def test_no_test_file_has_an_always_true_assert():
    found = []
    for path in sorted(TESTS.rglob("*.py")):
        found += vacuous_asserts(path.read_text(encoding="utf-8"), path.relative_to(TESTS).as_posix())
    assert found == []
