"""A weekly CSV as a spreadsheet saves it, and the plain one the engines read.

Excel writes a CSV by the computer's own settings. In much of Europe that
means semicolons between the columns, commas in the numbers, and text in
Windows-1252. The engines read commas, points and UTF-8. ``look`` reads any
of these, ``Sheet.changes`` lists what a plain copy needs, and ``Sheet.text``
is that copy. The file itself is never changed.

Nothing that could change a figure is guessed. What a comma in a number means
is asked (``Sheet.comma``), and dates in another form are refused: 02/01/2023
is 2 January in one country and 1 February in another.

``charset_normalizer`` is loaded only for text that isn't UTF-8. The rest is
standard library.
"""

from __future__ import annotations

import codecs
import csv
import io
import locale
import re
from dataclasses import dataclass, replace
from pathlib import Path

from . import data_file, number_columns
from .errors import UserValueError

SEPARATORS = {",": None, ";": "semicolons", "\t": "tabs"}      # what each is called in ``changes``
MARKS = {codecs.BOM_UTF8: "utf-8-sig", codecs.BOM_UTF16_LE: "utf-16", codecs.BOM_UTF16_BE: "utf-16"}
LONGEST_EXAMPLE = 40

_COMMA = re.compile(r"[+-]?\d+,\d+(?:E[+-]?\d+)?", re.ASCII | re.IGNORECASE)
# 02/01/2023, 2.1.23, 2023/1/2, 2 Jan 2023, 02-janv.-23, Jan 2, 2023; whatever follows it, such as a time.
_DATE = re.compile(r"\d{1,4}[/.-]\d{1,2}[/.-]\d{1,4}\b.*|\d{1,2}[ ./-]+[^\W\d]{3,}\.?[ ./-]+\d{2,4}\b.*"
                   r"|[^\W\d]{3,}\.? \d{1,2},? \d{4}\b.*")


@dataclass(frozen=True)
class Sheet:
    """What the file holds: every cell as text, under the columns' names."""
    name: str                     # the file's, for messages
    header: list[str]             # without the spaces around a name; "" where there is none
    rows: list[list[str]]
    changes: dict                 # {"encoding": "Windows-1252", "separator": "semicolons", "names": True, "commas": True}
    comma: str | None             # the first number with a comma, until someone says what the comma means

    @property
    def text(self) -> str:
        """The plain CSV."""
        return data_file.written(self.header, self.rows)

    def with_points(self) -> Sheet:
        """The same file, the commas in its numbers read as decimal commas."""
        rows = [[cell.strip().replace(",", ".") if _has_comma(cell) else cell for cell in row] for row in self.rows]
        return replace(self, rows=rows, changes={**self.changes, "commas": True}, comma=None)

    def used(self) -> list[int]:
        """The columns that have a name or a value."""
        return [i for i, name in enumerate(self.header) if name or any(row[i].strip() for row in self.rows)]

    def examples(self, column: int) -> list[str]:
        """Up to three values that differ. A zero is one of them only where
        there are fewer than three others: 0 and 1 for a holiday."""
        found, others = [], []
        for row in self.rows:
            cell = row[column].strip()
            if cell and cell not in found:
                found.append(cell)
                if not _is_zero(cell):
                    others.append(cell)
                if len(others) == 3:
                    break
        shown = others if len(others) == 3 else found[:3]
        return [x if len(x) <= LONGEST_EXAMPLE else x[:LONGEST_EXAMPLE - 1] + "\u2026" for x in shown]

    def date_column(self, guess: str | None) -> str | None:
        """The column with the weeks' dates. ``guess``: the one whose name says
        so, or None; another is taken when only that one holds dates. Refuses
        dates that aren't written YYYY-MM-DD, and names the first number with
        a comma too, so that the page can tell both at once."""
        first = {name: next(self._values(name), "") for name in self.header if name}
        plain = [name for name, cell in first.items() if data_file.as_day(cell)]
        odd = [name for name, cell in first.items() if not data_file.as_day(cell) and _DATE.fullmatch(cell)]
        if plain and guess not in odd:
            found = guess if guess in plain else plain[0]
            wrong = next((cell for cell in self._values(found) if not data_file.as_day(cell)), None)
        else:
            found = None
            wrong = first.get(guess if guess in odd else next(iter(odd), guess))
        if wrong:
            raise UserValueError(
                code="dates", values={"given": wrong[:LONGEST_EXAMPLE], **({"number": self.comma} if self.comma else {})},
                what=f"{self.name} has a date that isn't written YYYY-MM-DD: \"{wrong[:LONGEST_EXAMPLE]}\".",
                why="02/01/2023 is 2 January in one country and 1 February in another, so rapid-mmm doesn't guess.",
                next_step=("write every date as YYYY-MM-DD, for example 2023-01-02. In a spreadsheet, give the column "
                           "the custom format yyyy-mm-dd before saving as CSV."))
        return found

    def _values(self, name: str):
        column = self.header.index(name)
        return (cell for row in self.rows if (cell := row[column].strip()))


def _has_comma(cell: str) -> bool:
    return "," in cell and _COMMA.fullmatch(cell.strip()) is not None


def _is_zero(cell: str) -> bool:
    point = cell.replace(",", ".")
    return number_columns.is_number(point) and float(point) == 0


def _own_encoding() -> str:
    """What this computer writes text in, which is how Excel saves a CSV on it."""
    return locale.getencoding()


def _shown(encoding: str) -> str:
    """An encoding's name for a person: cp1252 -> Windows-1252."""
    name = encoding.lower().replace("_", "-")
    if name.startswith("utf-16"):
        return "UTF-16"
    return re.sub(r"^cp(125\d)$", r"windows-\1", name).capitalize() if name.startswith("cp125") else name.upper()


def _guessed(raw: bytes) -> str | None:
    """The encoding of a text that isn't UTF-8. Several can read the same
    file and differ in a letter or two. Of those that read it as cleanly as
    any, this computer's own comes first, then Windows-1252, which Excel
    writes in most of Europe and the Americas."""
    from charset_normalizer import from_bytes

    found = list(from_bytes(raw))
    if not found:
        return None
    least = min(match.chaos for match in found)
    clean = {encoding for match in found if match.chaos <= least for encoding in match.could_be_from_charset}
    return next((encoding for encoding in (_own_encoding().lower(), "cp1252") if encoding in clean), found[0].encoding)


def _text(raw: bytes, name: str) -> tuple[str, str | None]:
    """The file's text, and what it was saved in when that isn't UTF-8."""
    encoding = next((encoding for mark, encoding in MARKS.items() if raw.startswith(mark)), None)
    if not encoding and b"\0" not in raw:         # a NUL between the letters: UTF-16 without its mark
        try:
            return raw.decode("utf-8"), None
        except UnicodeDecodeError:
            pass
    encoding = encoding or _guessed(raw)
    if encoding:
        try:
            return raw.decode(encoding), None if encoding == "utf-8-sig" else _shown(encoding)
        except UnicodeDecodeError:
            pass
    raise UserValueError(
        code="text", values={"file": name},
        what=f"the text in {name} can't be read.",
        why="it isn't UTF-8, and no other way to save text fits all of it.",
        next_step="save the file as CSV UTF-8 from a spreadsheet, then choose it again.")


def _separator(text: str) -> str:
    """The separator that gives the first line the most names; the comma on a tie."""
    def names(separator: str) -> int:
        try:
            first = next(csv.reader(io.StringIO(text[:65536], newline=""), delimiter=separator), [])
        except csv.Error:
            return 0
        return sum(1 for cell in first if cell.strip())
    return max(SEPARATORS, key=names)


def look(path: str | Path, name: str | None = None) -> Sheet:
    """The file, or a refusal of what no choice of columns could put right.
    ``name``: what messages call it."""
    name = name or Path(path).name
    text, encoding = _text(Path(path).read_bytes(), name)
    if not text.strip():
        raise UserValueError(
            code="empty", values={"file": name},
            what=f"{name} is empty.",
            why="it holds no column names and no figures.",
            next_step="check the export that made it, then choose the file again.")
    separator = _separator(text)
    first = next(csv.reader(io.StringIO(text, newline=""), delimiter=separator), [])
    header = [cell.strip() for cell in first]
    if sum(1 for cell in header if cell) < 2:
        raise UserValueError(
            code="title",
            what=f"{name} reads as a single column.",
            why="the first line must hold the column names, and it holds one at most. A title above them does this.",
            next_step="delete any title above the column names, then choose the file again.")
    _, rows, _, _ = data_file.body_of(name, text, separator=separator)
    if not rows:
        raise UserValueError(
            code="rows", values={"file": name},
            what=f"{name} has column names and no rows under them.",
            why="the models learn from the weekly figures.",
            next_step="choose the file with the weekly figures.")
    for column in header:
        if column and header.count(column) > 1:
            raise UserValueError(
                code="twice", values={"n": header.count(column), "column": column},
                what=f"{name} has {header.count(column)} columns called {column!r}.",
                why="a role goes to one column by its name, and nothing says which of them it means.",
                next_step="rename one or remove it, then choose the file again.")
    changes = {"encoding": encoding, "separator": SEPARATORS[separator],
               "names": any(cell.strip() not in ("", cell) for cell in first)}
    comma = next((cell.strip() for row in rows for cell in row if _has_comma(cell)), None)
    return Sheet(name, header, rows, {what: how for what, how in changes.items() if how}, comma)
