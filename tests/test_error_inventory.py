"""Every user-facing error says what happened, why, and what to do next.

`scripts/error_inventory.py` lists every error site in src/rapid_mmm and
classifies each one:
- **user-caused** (bad input, a missing file, column or extra, a wrong
  setting): must be a UserFacingError with what=, why= and next_step=, or a
  message built by user_message(...);
- **internal** (fires only on a bug): an InternalError, or a raise marked
  `# internal`. The boundary gives these the one standard bug message
  (tested in test_mcp_errors_reach_client.py).

The committed table, docs/design/error_inventory.csv, must be what the
script writes today, so it can't drift from the code.
"""

from __future__ import annotations

import csv
import io
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import error_inventory  # noqa: E402


def test_every_user_caused_error_has_what_why_and_next_step():
    rows = error_inventory.inventory()
    plain = error_inventory.plain_sites(rows)
    listed = "\n".join(f"{r['file']}:{r['line']} {r['message'][:90]}" for r in plain[:40])
    assert not plain, (f"{len(plain)} user-facing error sites lack what / why / next step "
                       f"(make them a UserFacingError, or InternalError if only a bug can cause them):\n{listed}")


def test_the_committed_inventory_is_what_the_script_writes():
    rows = error_inventory.inventory()
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=error_inventory.FIELDS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    committed = (ROOT / "docs" / "design" / "error_inventory.csv").read_text(encoding="utf-8")
    assert committed.replace("\r\n", "\n") == buf.getvalue(), (
        "docs/design/error_inventory.csv is out of date: run python scripts/error_inventory.py")


def test_no_error_can_end_in_a_traceback_or_be_hidden_from_the_assistant():
    assert error_inventory.boundaries() == (True, True)
    s = error_inventory.summary(error_inventory.inventory())
    assert s.get("traceback", 0) == 0 and s.get("mcp_withheld", 0) == 0, s


def test_the_boundary_check_notices_an_unguarded_command_or_tool(tmp_path):
    pkg = tmp_path / "src" / "rapid_mmm"
    pkg.mkdir(parents=True)
    (pkg / "commands.py").write_text("guarded = cli_guard(main, 'x')\n", encoding="utf-8")
    (pkg / "server.py").write_text("mcp.add_tool(mcp_guard(fn))\n", encoding="utf-8")
    pyproject = tmp_path / "pyproject.toml"
    pyproject.write_text('[project.scripts]\na = "rapid_mmm.commands:a"\n', encoding="utf-8")
    assert error_inventory.boundaries(pkg) == (True, True)
    pyproject.write_text('[project.scripts]\na = "rapid_mmm.commands:a"\nb = "rapid_mmm.b:main"\n',
                         encoding="utf-8")
    (pkg / "server.py").write_text("mcp.add_tool(mcp_guard(fn))\n@mcp.tool()\ndef t(): pass\n",
                                   encoding="utf-8")
    assert error_inventory.boundaries(pkg) == (False, False)


def test_the_scanner_tells_the_forms_apart(tmp_path):
    """The classifier itself must be able to fail: one site of each form."""
    pkg = tmp_path / "pkg"
    pkg.mkdir()
    (pkg / "errors.py").write_text(
        "class UserFacingError(Exception): pass\n"
        "class UserValueError(UserFacingError, ValueError): pass\n"
        "class InternalError(ValueError): pass\n", encoding="utf-8")
    (pkg / "mod.py").write_text(
        "from .errors import UserValueError, InternalError\n"
        "def a(): raise UserValueError(what='w', why='y', next_step='n')\n"
        "def b(): raise UserValueError(what='w', why='y')\n"
        "def c(): raise InternalError('only a bug')\n"
        "def d(): raise KeyError('x')  # internal\n"
        "def e(): raise ValueError('bad input')\n"
        "def f():\n"
        "    try:\n        pass\n    except ValueError as exc:\n        raise exc\n"
        "def g(): raise SystemExit(user_message(what='w', why='y', next_step='n'))\n"
        "def h(): raise SystemExit('stopped')\n"
        "def i(): raise SystemExit(1) from None\n"
        "def j(exc): raise ToolError(explain(exc, 'x').message) from exc\n"
        "def k(exc): raise ToolError(str(exc))\n"
        "def l(exc, notes): raise ToolError(join_notices(explain(exc, 'x').message, notes)) from exc\n"
        "def m(exc, notes): raise ToolError(join_notices(str(exc), notes))\n"
        "def n(note): print(note.message, file=sys.stderr)\n"
        "def o(note): print(note, file=sys.stderr)\n"
        "def p():\n"
        "    try:\n        pass\n    except ToolError as exc:\n"
        "        raise ToolError(join_notices(str(exc), notes)) from exc\n"
        "def q(other):\n"
        "    try:\n        pass\n    except ValueError as exc:\n"
        "        raise ToolError(join_notices(str(exc), notes)) from exc\n", encoding="utf-8")
    rows = [r for r in error_inventory.inventory(pkg) if r["file"].endswith("mod.py")]
    got = {r["function"]: (r["class"], r["form"]) for r in rows}
    assert got == {"a": ("user", "structured"), "b": ("user", "plain"), "c": ("internal", "internal"),
                   "d": ("internal", "internal"), "e": ("user", "plain"), "f": ("user", "reraise"),
                   "g": ("user", "structured"), "h": ("user", "plain"),
                   "j": ("user", "structured"), "k": ("user", "plain"),
                   "l": ("user", "structured"), "m": ("user", "plain"),     # notices after a message only
                   "n": ("user", "structured"), "o": ("user", "plain"),
                   "p": ("user", "reraise"),       # a ToolError's own text, passed on
                   "q": ("user", "plain")}         # the same outside `except ToolError`; i: an exit code