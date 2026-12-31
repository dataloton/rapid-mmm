"""Outcome, spend and control columns hold plain numbers, or the file is refused.

A spreadsheet export often writes numbers as text: "1,234.50", "£1234",
"12%". Nothing here converts them. 1,234 is one thousand two hundred and
thirty-four in one country and one and a bit in another, and a guess that
is wrong changes every number downstream without a sign that it did. The
refusal names the file, the column, the first value that isn't a plain
number and its row, and says how to save the file.

Used wherever the data file is read: the data check's loader
(``diagnose.checks``), the geo panel (``geo_data``), ``rapid-mmm init`` and
``rapid-mmm report``. Standard library only, so the server stays light.
"""

from __future__ import annotations

import csv
import math
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import NoReturn

from .errors import UserValueError
from .regions import READ_AS_EMPTY

_NA = frozenset(code.casefold() for code in READ_AS_EMPTY)


def is_number(value: object) -> bool:
    """Whether ``value`` reads as a plain number. An empty cell is not judged
    here (a missing value is its own finding)."""
    text = str(value).strip()
    if not text:
        return True
    if "_" in text or not text.isascii():   # Python's float() reads 1_000 and digits of other
        return False                        # scripts as numbers; pandas leaves both as text
    try:
        float(text)
    except ValueError:
        return False
    return True


def is_na(value: object) -> bool:
    """Whether a cell holds a code for a missing value (NA, #N/A, null, nan), in any case."""
    return str("" if value is None else value).strip().casefold() in _NA


def refuse(path: str | Path, column: str, value: object, row: int | None = None) -> NoReturn:
    """Raise the three-part refusal for one bad value. ``row`` counts the header as row 1."""
    where = f" (row {row}, counting the header as row 1)" if row else ""
    text = str(value).strip()
    if not text:
        raise UserValueError(
            what=f"{path}: the {column} column has an empty cell{where}.",
            why="every week needs a number in the outcome, spend and control columns.",
            next_step=f"fill it in {column} (0 where nothing was spent), then run this again.")
    if is_na(text):
        raise UserValueError(
            code="na", values={"column": column, "value": text, "row": row},
            what=f"{path}: the {column} column has \"{text}\" where a number belongs{where}.",
            why=f"{text} can mean there was none, or that nobody knows, and the two give different results.",
            next_step="write 0 if there was none, or the real figure, then run this again.")
    raise UserValueError(
        code="number", values={"column": column, "value": text, "row": row},
        what=f"{path}: the {column} column has a value that isn't a plain number: \"{text}\"{where}.",
        why=("the outcome, spend and control columns must hold plain numbers, and rapid-mmm doesn't guess what "
             "a comma, a space or a currency sign means: 1,234 is one thousand two hundred and "
             "thirty-four in one country and just over one in another."),
        next_step=(f"save the file with plain numbers in {column}, written like 1234.50 (no thousands "
                   "separators, currency signs, percent signs or text), then run this again. In a "
                   "spreadsheet: format the column as Number with no thousands separator before "
                   "saving as CSV. Write a yes/no column, such as an event, as 1 and 0."))


def number(path: str | Path, column: str, value: object, row: int) -> float:
    """One cell as a number, or the refusal: an empty cell and "nan" too,
    since either would make the week's total wrong."""
    text = str("" if value is None else value).strip()
    if not text or not is_number(text) or not math.isfinite(float(text)):
        refuse(path, column, text, row)
    return float(text)


def check_values(path: str | Path, column: str, values: Iterable[object], first_row: int = 2) -> None:
    """Refuse at the first value of one column that isn't a plain number."""
    for offset, value in enumerate(values):
        if isinstance(value, str) and not is_number(value):
            refuse(path, column, value, first_row + offset)


def check_file(path: str | Path, columns: Sequence[str]) -> None:
    """Refuse a CSV whose ``columns`` hold a value that isn't a plain number
    (the first one, in file order). A header cell is matched with the
    spaces around it removed, as init reads headers. Columns the file
    doesn't have are left to whoever reads it next."""
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.reader(f)
        header = [h.strip() for h in next(reader, [])]
        wanted = [(header.index(c), c) for c in columns if c in header]
        for number, row in enumerate(reader, start=2):
            for index, column in wanted:
                if index < len(row) and not is_number(row[index]):
                    refuse(path, column, row[index], number)


def check_frame(path: str | Path, frame, columns: Sequence[str]) -> None:
    """The same for a table already read (pandas): only its text columns can
    hold a bad value, so numeric ones cost nothing."""
    for column in columns:
        if column in frame.columns and frame[column].dtype.kind not in "biuf":
            check_values(path, column, frame[column].tolist())
