"""Every text file the package writes is UTF-8 with LF line endings, on
every platform: all text writes go through ``rapid_mmm.textfiles``.

On Windows, ``Path.write_text`` and ``open(..., "w")`` write CRLF unless told
otherwise, so an export written there differs byte for byte from the same
export written on Linux. Existing files are never rewritten: readers that
hash a file normalise CRLF first, and an old CRLF registry record still loads
and keeps its id.
"""

from __future__ import annotations

import ast
import json
from pathlib import Path

PKG = Path(__file__).resolve().parents[1] / "src" / "rapid_mmm"
HELPER = PKG / "textfiles.py"


def _mode(call: ast.Call, pos: int) -> str | None:
    """The literal mode of an open() call: the positional argument at
    ``pos`` or mode=...; "r" when absent; None when not a literal."""
    node = call.args[pos] if len(call.args) > pos else next(
        (k.value for k in call.keywords if k.arg == "mode"), None)
    if node is None:
        return "r"
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None


def text_writes(source: str, name: str) -> list[str]:
    """Each text write in ``source`` that bypasses the helper, as "name:line what"."""
    out = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Call):
            continue
        f = node.func
        if isinstance(f, ast.Attribute) and f.attr == "write_text":
            out.append(f"{name}:{node.lineno} .write_text()")
        elif isinstance(f, ast.Attribute) and f.attr == "open" or isinstance(f, ast.Name) and f.id == "open":
            mode = _mode(node, 0 if isinstance(f, ast.Attribute) else 1)
            if mode is None or ("b" not in mode and any(c in mode for c in "wax+")):
                out.append(f"{name}:{node.lineno} open({mode!r})")
        elif isinstance(f, ast.Attribute) and f.attr in ("writer", "DictWriter"):
            term = next((k.value for k in node.keywords if k.arg == "lineterminator"), None)
            if not (isinstance(term, ast.Constant) and term.value == "\n"):
                out.append(f"{name}:{node.lineno} csv {f.attr} without lineterminator='\\n'")
        elif isinstance(f, ast.Attribute) and f.attr == "to_csv":
            term = next((k.value for k in node.keywords if k.arg == "lineterminator"), None)
            if not (isinstance(term, ast.Constant) and term.value == "\n"):
                out.append(f"{name}:{node.lineno} to_csv without lineterminator='\\n'")
    return out


def test_every_text_write_in_the_package_goes_through_the_helper():
    bad = []
    for p in sorted(PKG.rglob("*.py")):
        if p == HELPER:
            continue
        bad += text_writes(p.read_text(encoding="utf-8"), p.relative_to(PKG).as_posix())
    assert not bad, "text writes outside rapid_mmm.textfiles (CRLF on Windows): " + "; ".join(bad)


def test_the_scan_catches_each_way_round_the_helper():
    """The scan can fail: each bypass is caught, the helper's own calls aren't."""
    caught = text_writes(
        "p.write_text(t, encoding='utf-8')\n"
        "open(p, 'w')\n"
        "q.open('a', encoding='utf-8')\n"
        "open(p, mode='w+')\n"
        "open(p, m)\n"
        "csv.writer(f)\n"
        "df.to_csv(p)\n", "x")
    assert len(caught) == 7, caught
    assert text_writes(
        "write_text(p, t)\n"
        "open_text(p)\n"
        "open(p)\n"
        "open(p, 'rb')\n"
        "q.open('wb')\n"
        "csv.writer(f, lineterminator='\\n')\n", "x") == []


def test_the_helper_writes_lf_and_utf8(tmp_path):
    from rapid_mmm.textfiles import open_text, write_text
    write_text(tmp_path / "a.json", 'é\n{"x": 1}\n')
    assert (tmp_path / "a.json").read_bytes() == 'é\n{"x": 1}\n'.encode("utf-8")
    import csv
    with open_text(tmp_path / "b.csv") as f:
        csv.writer(f, lineterminator="\n").writerows([["a", "b"], ["1", "2"]])
    assert (tmp_path / "b.csv").read_bytes() == b"a,b\n1,2\n"


def test_an_old_crlf_registry_record_still_loads_and_keeps_its_id(tmp_path):
    """Records written on Windows before v0.12 have CRLF. Nothing rewrites
    them: the registry reads one as before, and its id, record and the
    move's copy check don't depend on its line endings."""
    from rapid_mmm import registry
    src = Path(__file__).resolve().parents[1] / "data" / "business_e" / "experiments" / "e-tv-go-dark-atlantic.json"
    lf = src.read_bytes().replace(b"\r\n", b"\n")
    crlf = lf.replace(b"\n", b"\r\n")
    assert b"\r\n" in crlf and crlf != lf
    for name, raw in (("lf", lf), ("crlf", crlf)):
        (tmp_path / name).mkdir()
        (tmp_path / name / src.name).write_bytes(raw)
    old = tmp_path / "crlf"
    assert registry.load_all(old) == registry.load_all(tmp_path / "lf") == [json.loads(lf)]
    assert registry.get(old, "e-tv-go-dark-atlantic") == json.loads(lf)
    # The move out of the package checks each copy against its own original,
    # byte for byte, so a CRLF record verifies and arrives unchanged.
    registry.take_move_notes()
    dest = registry.move_out_of_package(old, tmp_path / "home" / "experiments", today="2026-12-13")
    assert dest == tmp_path / "home" / "experiments", registry.take_move_notes()
    assert (dest / src.name).read_bytes() == crlf                       # never rewritten
    assert registry.load_all(dest) == [json.loads(lf)]
    assert any("checksum matches" in n for n in registry.take_move_notes())


def test_an_old_crlf_run_record_still_reads_the_same(tmp_path):
    """A run record's name carries a hash of its body taken once, when it
    was written; nothing hashes the file again. A CRLF copy of a committed
    record reads and lists exactly as the LF one does."""
    from rapid_mmm import history
    src = Path(__file__).resolve().parents[1] / "data" / "business_c" / "runs" / \
        "20261209T013802Z_hb-before_163fbd68.json"
    lf = src.read_bytes().replace(b"\r\n", b"\n")
    for name, raw in (("lf", lf), ("crlf", lf.replace(b"\n", b"\r\n"))):
        (tmp_path / name).mkdir()
        (tmp_path / name / src.name).write_bytes(raw)
    assert history.load_runs(tmp_path / "crlf") == history.load_runs(tmp_path / "lf") != []
    assert history.run_history(tmp_path / "crlf") == history.run_history(tmp_path / "lf")
