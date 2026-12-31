"""What every `rapid-mmm` subcommand shares: an argument parser whose
errors have three parts, the end block (what was made, where, and the next
step), and whether this is someone's first time.

Standard library only.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from .. import errors
from ..errors import UserValueError

COMMANDS_DOC = "https://github.com/dataloton/rapid-mmm/blob/main/docs/commands.md"
DEFAULT_OUT = "rapid-mmm-models"          # a person's own models, in the folder the terminal is in


def at_terminal() -> bool:
    """Whether a person is reading this at a terminal (a function, so a test
    can say so). On Windows a program whose output goes nowhere (NUL) counts
    as at a terminal too, but that one has no size."""
    try:
        os.get_terminal_size(sys.stdout.fileno())
        return sys.stdin.isatty()
    except (AttributeError, ValueError, OSError):    # no stream at all, a closed one, or not a terminal
        return False


def browser_window() -> bool:
    """Whether a browser window can open. A Linux server or a container has no
    display. Python would then start a text browser in the terminal, if it
    finds one, and that can't show the wizard's page."""
    return (errors.platform_name() in ("win32", "darwin")
            or any(os.environ.get(name) for name in ("DISPLAY", "WAYLAND_DISPLAY", "BROWSER")))


def first_time() -> bool:
    """Whether nothing is set up yet, neither in this folder nor by naming
    one's models, and a person is there who can do it in a browser. A script
    or a scheduled task never counts."""
    return (at_terminal() and browser_window() and not os.environ.get("MMM_MODELS") and not os.environ.get("MMM_DATA_DIR")
            and not any((Path(DEFAULT_OUT) / name).exists() for name in ("workspace.json", "models.json")))


def opened_wizard() -> bool:
    """Open the setup wizard if this is someone's first time, and say whether
    it did. `rapid-mmm` and `rapid-mmm start` ask this before their own work."""
    if not first_time():
        return False
    from .wizard import opened_by_itself
    return opened_by_itself()


class Parser(argparse.ArgumentParser):
    """argparse, with its usage errors told as what happened, why and what
    to do (argparse's own are a usage line and exit status 2)."""

    def error(self, message: str):
        raise UserValueError(
            what=f"{self.prog} couldn't read its arguments: {message}.",
            why="an argument is misspelt, missing its value, or not one this command takes.",
            next_step=f"run {self.prog} --help for the arguments it takes, with an example.")


def parser(name: str, summary: str, example: str, extra: str | None = None,
           anchor: str | None = None) -> Parser:
    """The parser for `rapid-mmm <name>`. Its --help names the extra the
    command needs, gives an example, and links the docs page by full URL."""
    needs = (f'Needs the {extra} extra: "rapid-mmm[{extra}]" (rapid-mmm doctor gives the install '
             "command).\n" if extra else "")
    return Parser(
        prog=f"rapid-mmm {name}", description=summary,
        epilog=f"{needs}Example: {example}\nDocs: {COMMANDS_DOC}#{anchor or name}",
        formatter_class=argparse.RawDescriptionHelpFormatter)


def full_path(path: str | Path) -> str:
    """The path in full, as this system writes it."""
    return str(Path(path).resolve())


def missing_csv(config: str | Path) -> Path | None:
    """The data file a fit config names, when it is no longer there; None
    when it is there, or the file isn't a fit config. `doctor` and `check`
    both say this plainly, since init writes the CSV's full path into every
    config and the file can move afterwards.

    A relative path counts as there if it is found from the config's folder
    (how hb reads it) or from the working folder (how the other engines do).
    """
    import json
    config = Path(config)
    try:
        named = json.loads(config.read_text(encoding="utf-8")).get("csv_path")
    except (OSError, ValueError, AttributeError):
        return None
    if not named or not isinstance(named, str):
        return None
    path = Path(named)
    tries = [path] if path.is_absolute() else [config.parent / path, Path.cwd() / path]
    # "configs/../weekly.csv" is named as the folder it means (normpath, not
    # resolve, so no link or drive mapping is rewritten).
    return None if any(t.is_file() for t in tries) else Path(os.path.normpath(tries[0]))


def end_block(made: list[tuple[str, str | Path]], next_step: str, *, nothing: str = "nothing",
              left_out: list[str] | None = None) -> str:
    """The last lines of every subcommand: each thing made with its full
    path, anything left out and why, and the next step.

    `nothing` says why nothing was made, for a command that only reads."""
    lines = ["Made:" if made else f"Made: {nothing}"]
    lines += [f"  {label}: {full_path(path)}" for label, path in made]
    lines += [f"Left out: {item}" for item in (left_out or [])]
    lines.append(f"Next: {next_step}")
    return "\n".join(lines)
