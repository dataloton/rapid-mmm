"""The `rapid-mmm` command: one name, a subcommand for each thing to do.

    rapid-mmm                 the list below ("New here? Run: rapid-mmm start"),
                              or the setup wizard, the first time
    rapid-mmm doctor          what's installed, what works here, what to fix

`rapid_mmm.commands` puts it behind the error boundary (`errors.cli_guard`),
so every failure prints what happened, why and what to do, never a
traceback. Each subcommand's module is imported only when it runs, and the
extra a subcommand needs is checked before that import.

Standard library only: the heavy parts are behind the subcommands.
"""

from __future__ import annotations

import difflib
import importlib
import sys
from typing import NamedTuple

from .. import __version__
from ..errors import UserValueError, require_extra
from .common import opened_wizard


class Sub(NamedTuple):
    module: str               # under rapid_mmm
    function: str             # called with the arguments after the subcommand
    extra: str | None         # the extra it needs, checked before the import
    summary: str


SUBCOMMANDS: dict[str, Sub] = {
    "start": Sub("cli.sample", "main_start", None,
                 "a first look: this computer, the sample models, and what to do next"),
    "doctor": Sub("cli.doctor", "main", None, "what's installed, what works here, and what to fix"),
    "setup": Sub("cli.engine_setup", "main", None,
                 "one engine in its own environment: installed, then checked that it imports"),
    "sample": Sub("cli.sample", "main", None,
                  "the sample's models compared and graded, with no fitting"),
    "wizard": Sub("cli.wizard", "main", None,
                  "the setup wizard, a page in your browser, on this computer only"),
    "init": Sub("cli.init", "main", None,
                "from one CSV and its column roles, the four engine configs and models.json"),
    "connect": Sub("cli.connect", "main", None,
                   "register the server in Claude Desktop, Claude Code, Cursor or Antigravity"),
    # The existing commands and one tool behind the one name (cli.wrappers).
    "check": Sub("cli.wrappers", "main_check", "diagnose",
                 "check a fit config's data before modelling"),
    "health": Sub("cli.wrappers", "main_health", None, "how far to trust each loaded model"),
    "report": Sub("cli.wrappers", "main_report", "report",
                  "the client report (HTML, PDF) from a run file"),
    "dashboard": Sub("cli.wrappers", "main_dashboard", None,
                     "a static dashboard, one page, from model exports"),
    "schedule": Sub("cli.schedule", "main", None,
                    "refit on new data and rebuild the report and dashboard, on a schedule"),
    "server": Sub("cli.wrappers", "main_server", None,
                  "the server an AI app starts (register it with rapid-mmm connect)"),
}


def _safe_output() -> None:
    """A character the terminal's encoding lacks (a minus sign or R² on a
    Windows code page, when output is piped) prints as "?" instead of
    stopping the command with a UnicodeEncodeError."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except (AttributeError, ValueError, OSError):
            pass                           # not a text stream we can change (a test's capture)


def overview() -> str:
    width = max(len(name) for name in SUBCOMMANDS)
    lines = [f"rapid-mmm {__version__}: marketing mix modelling, from data check to client report.",
             "",
             "New here? Run: rapid-mmm start",
             ""]
    lines += [f"  rapid-mmm {name:<{width}}  {sub.summary}" for name, sub in SUBCOMMANDS.items()]
    lines += ["",
              "  rapid-mmm <command> --help   what a command takes, with an example",
              "  rapid-mmm --version",
              "",
              "Add --debug to any command to see the full traceback of a failure."]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int | None:
    argv = sys.argv[1:] if argv is None else list(argv)
    _safe_output()
    if not argv and opened_wizard():
        return None
    if not argv or argv[0] in ("-h", "--help", "help"):
        print(overview())
        return None
    if argv[0] in ("--version", "-V"):
        print(f"rapid-mmm {__version__}")
        return None
    name, rest = argv[0], argv[1:]
    if name not in SUBCOMMANDS:
        near = difflib.get_close_matches(name, SUBCOMMANDS, n=1)
        meant = f"did you mean rapid-mmm {near[0]}? Otherwise " if near else ""
        raise UserValueError(
            what=f"rapid-mmm has no command called {name!r}.",
            why=f"its commands are: {', '.join(SUBCOMMANDS)}.",
            next_step=f"{meant}run rapid-mmm on its own for what each command does.")
    sub = SUBCOMMANDS[name]
    if sub.extra and not {"-h", "--help"} & set(rest):
        require_extra(sub.extra, f"rapid-mmm {name}")
    # The subcommand's exit status (None or 0: fine), which the installed
    # command passes to sys.exit.
    return getattr(importlib.import_module(f"rapid_mmm.{sub.module}"), sub.function)(rest)
