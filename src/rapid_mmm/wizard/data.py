"""The data file on the third screen: what it holds, and what the names of
its columns suggest.

``plain_csv`` reads the file, the roles are ``init``'s guesses and the hints
``column_hints``'. Nothing is decided here.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .. import column_hints, outcomes, plain_csv
from ..cli import init
from . import uploads


@dataclass
class Chosen:
    """The file the setup is for: one chosen in the page, as its copy in
    ``uploads/``, or the one named in the terminal, where it is."""
    path: Path
    name: str                       # what its owner calls it
    copied: bool
    sheet: plain_csv.Sheet
    seen: tuple[int, int]           # the file's date and size when it was read
    engines: Path | None = None     # what the engines will read: this file, or a plain copy of it; None while a
                                    # question about it is open

    def settle(self, out: Path) -> Chosen:
        """Decide what the engines read, once nothing is left to ask."""
        if not self.sheet.comma:
            changes = self.sheet.changes
            self.engines = uploads.plain_copy(out, self.path, self.sheet.text, changes) if changes else self.path
        return self

    def for_page(self) -> dict:
        sheet = self.sheet
        return {"file": self.name, "folder": str(self.path.parent), "copied": self.copied, "changes": sheet.changes,
                "comma": sheet.comma, "columns": columns(sheet)}


def signature(path: Path) -> tuple[int, int]:
    about = path.stat()
    return about.st_mtime_ns, about.st_size


def look(path: Path, name: str | None = None) -> plain_csv.Sheet:
    """The file, or a refusal of what no choice on the page could put right."""
    sheet = plain_csv.look(path, name)
    sheet.date_column(_guesses(sheet)["date"])
    return sheet


def are_roles(given: object) -> bool:
    """Whether this has the form that ``init`` takes its roles in. What it
    names is ``init``'s to check."""
    if not isinstance(given, dict):
        return False
    channels, controls = given.get("channels"), given.get("controls")
    return (all(isinstance(given.get(role), str) for role in ("date", "outcome"))
            and all(isinstance(given.get(role), str | None) for role in ("geo", "population"))
            and isinstance(channels, dict) and all(isinstance(name, str) and name.strip() for name in channels.values())
            and isinstance(controls, list) and all(isinstance(column, str) for column in controls))


def _guesses(sheet: plain_csv.Sheet) -> dict:
    return init.suggest_roles([name for name in sheet.header if name])


def columns(sheet: plain_csv.Sheet) -> list[dict]:
    """A row for each column: its name, examples, the role suggested for it,
    and what the page needs when it is given another."""
    guesses = _guesses(sheet)
    date = sheet.date_column(guesses["date"])
    roles = {guesses[role]: role for role in ("outcome", "geo", "population")}
    roles |= dict.fromkeys(guesses["channels"], "channel") | dict.fromkeys(guesses["controls"], "control") | {date: "date"}
    return [{"name": name, "examples": sheet.examples(i),
             "role": roles.get(name) if name else "none",
             "from_name": name != date or date == guesses["date"],
             "channel": init.channel_name(name),
             "hint": column_hints.kind(name),
             "kind": outcomes.kind(name)} for i in sheet.used() for name in [sheet.header[i]]]
