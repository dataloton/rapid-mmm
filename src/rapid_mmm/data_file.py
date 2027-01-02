"""The one reader of a weekly data file, for the data check and every engine.

Each engine used to read the file its own way, so they could disagree about
it: a negative week of spend stopped hb and went into three other fits, and
"$5,564.17" stopped Robyn and reached PyMC-Marketing as text. ``look`` reads
the file once, by one set of rules, and the five engines and the data check
all start from what it returns.

What can't be read at all (a date in another form, text in a number column,
an empty row with data below it) stops everyone. What can be read but not
fitted (a negative outcome, a repeated week, an empty cell) is listed in
``Table.problems``: ``read`` raises the first, so no engine fits it, and the
data check reports them with its other findings.

Two things are put right, since they lose nothing: empty rows at the end are
left out, and a midnight time is cut from a date. Nothing else is changed. A
file that needs neither reaches pandas exactly as it is on disk.

Standard library only (pandas inside ``Table.frame``), so the server stays
light.
"""

from __future__ import annotations

import csv
import datetime
import io
import json
import math
import re
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from . import missing_weeks, number_columns, regions
from .errors import UserValueError

_DATE = re.compile(r"(\d{4}-\d{2}-\d{2})(?:[ T]00:00(?::00(?:\.0+)?)?)?", re.ASCII)
DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")


def _row(n: int) -> str:
    return f"row {n}, counting the header as row 1"


# ------------------------------------------------------------- which columns

@dataclass(frozen=True)
class Roles:
    """The columns a fit config names, whatever its engine."""
    date: str
    outcome: str
    spend: tuple[str, ...]
    controls: tuple[str, ...] = ()
    region: str | None = None
    # Meridian looks for a column called geo when its config names none, and
    # reads a file without it as national.
    region_optional: bool = False
    others: tuple[str, ...] = ()        # other number columns: impressions, reach, population


def _flat(*values) -> list[str]:
    out: list[str] = []
    for v in values:
        out += [v] if isinstance(v, str) else list(v or [])
    return out


def roles(config: Mapping) -> Roles:
    """The columns any engine's fit config names."""
    coords = config.get("coord_to_columns")
    if coords:                                                      # Meridian
        spend = _flat(coords.get("media_spend"), config.get("media_spend_to_channel"),
                      coords.get("rf_spend"), config.get("rf_spend_to_channel"))
        outcome, controls = coords.get("kpi", "kpi"), _flat(coords.get("controls"))
        others = _flat(*(coords.get(k) for k in (
            "media", "reach", "frequency", "revenue_per_kpi", "population", "organic_media", "organic_reach",
            "organic_frequency", "non_media_treatments")))
        return Roles(coords.get("time", "time"), outcome, tuple(dict.fromkeys(spend)), tuple(controls),
                     regions.column(config), not (config.get("geo_column") or coords.get("geo")),
                     tuple(c for c in dict.fromkeys(others) if c not in {outcome, *spend, *controls}))
    creatives = (config.get("creatives") or {}).get("spend_columns") or {}
    return Roles(config.get("date_column", "date"), config.get("target_column", "y"),
                 tuple(dict.fromkeys(_flat(config.get("channel_columns"), creatives))),
                 tuple(_flat(config.get("control_columns"))), config.get("geo_column"))


ONE_ROLE = "each column plays one part in the model: date, outcome, region, population, a channel or a control."
OWN_NAME = "channels and controls share one table, so each needs its own name."
MERIDIAN_NAMES = ("media_to_channel", "media_spend_to_channel", "reach_to_channel", "frequency_to_channel", "rf_spend_to_channel")


def shared_name(name: str, columns: Iterable[str]) -> str:
    return f"{name!r} is both a channel ({', '.join(columns)}) and a control."


def free_name(name: str, taken: Iterable[str]) -> str:
    """A channel name to suggest instead of ``name``: promo_media, or
    promo_media_2 where that is taken too."""
    taken, new, n = set(taken), f"{name}_media", 1
    while new in taken:
        n += 1
        new = f"{name}_media_{n}"
    return new


def check_names(config: Mapping) -> None:
    """Stop when a channel has a control's name. The data check and
    PyMC-Marketing put both in one table, where each needs its own column."""
    coords = config.get("coord_to_columns")
    creatives = (config.get("creatives") or {}).get("spend_columns") or {}
    if coords:                                                      # Meridian
        control_key, controls = "controls", _flat(coords.get("controls"))
        named = {k: config.get(f"{k}_to_channel") or {} for k in ("media_spend", "rf_spend")}
        spend = {k: {c: names.get(c, c) for c in _flat(coords.get(k), names)} for k, names in named.items()}
    else:
        control_key, controls = "control_columns", _flat(config.get("control_columns"))
        given = config.get("channel_columns") or {}
        spend = {"channel_columns": dict(given) if isinstance(given, Mapping) else {c: c for c in given},
                 "creatives.spend_columns": {c: v[0] if isinstance(v, (list, tuple)) else v for c, v in creatives.items()}}
    taken = {*controls, *(name for names in spend.values() for name in names.values())}
    for key, names in spend.items():
        for name in dict.fromkeys(names.values()):
            if name not in controls:
                continue
            columns = [c for c, n in names.items() if n == name]
            if name in columns:                                     # a new name wouldn't help
                raise UserValueError(
                    what=f"the column {name!r} is given two roles ({key} and {control_key}).",
                    why=ONE_ROLE, next_step="give each column one role.")
            new = free_name(name, taken)
            pairs = creatives if key == "creatives.spend_columns" else {}      # column: [channel, creative]
            to = {c: [new, *pairs[c][1:]] if isinstance(pairs.get(c), list) else new for c in columns}
            example = json.dumps(to, ensure_ascii=False)[1:-1]
            keys = [k for k in MERIDIAN_NAMES if name in (config.get(k) or {}).values()] if coords else [key]
            listed = " and ".join([", ".join(keys[:-1]), keys[-1]] if len(keys) > 1 else keys)
            raise UserValueError(what=shared_name(name, columns), why=OWN_NAME,
                                 next_step=f"rename the channel in {listed}, for example {example}.")


# ------------------------------------------------------------ the file's rows

@dataclass
class Table:
    path: str
    header: list[str]
    rows: list[dict[str, str]]          # every cell as text; dates as YYYY-MM-DD
    numbers: list[int]                  # each row's number in the file, the header being 1
    roles: Roles
    region: str | None                  # None for national data
    text: str                           # the same rows as CSV
    changed: bool                       # whether text differs from the file
    skipped: int = 0                    # empty rows left out at the end
    problems: list[UserValueError] = field(default_factory=list)

    @property
    def regions(self) -> list[str]:
        return sorted({r[self.region] for r in self.rows}) if self.region else []

    def frame(self, parse_dates: bool = False):
        """The table for pandas, number columns as numbers. An NA code is an
        empty value here, which only the data check gets to see."""
        df = regions.read_frame(io.StringIO(self.text), self.region, name=self.path,
                                parse_dates=[self.roles.date] if parse_dates else ())
        for c in dict.fromkeys((self.roles.outcome, *self.roles.spend, *self.roles.controls, *self.roles.others)):
            if c in df.columns and df[c].dtype.kind not in "iuf":
                df[c] = [float(r[c]) if r[c].strip() and not number_columns.is_na(r[c]) else math.nan
                         for r in self.rows]
        return df


def _cells(path: str | Path, raw: str, separator: str = ",") -> list[list[str]]:
    """The file's rows as lists of cells, an empty line included."""
    rows, broken = [], ""
    try:
        rows = list(csv.reader(io.StringIO(raw, newline=""), delimiter=separator))
    except csv.Error as e:
        broken = str(e)
    try:                                # the default reader ends an unclosed quote at the end of the file
        for _ in csv.reader(io.StringIO(raw, newline=""), delimiter=separator, strict=True):
            pass
    except csv.Error as e:
        if "unexpected end" in str(e):
            broken = "a quotation mark is never closed"
    if broken:
        raise UserValueError(
            code="quote", values={"file": Path(path).name},
            what=f"{path} can't be read as a CSV file: {broken}.",
            why="everything after an unclosed quotation mark is read as one cell, so rows would be lost.",
            next_step="close or remove the quotation mark, or save the file as CSV again from a spreadsheet, "
                      "then run this again.")
    return rows


def _empty(row: Iterable[str]) -> bool:
    return not any(c.strip() for c in row)


def body_of(path: str | Path, raw: str, blank_lines: bool = False,
            separator: str = ",") -> tuple[list[str], list[list[str]], int, bool]:
    """(header, rows of the header's length, empty rows left out at the end,
    whether a row had another length). ``blank_lines``: read past lines with
    nothing on them, as every reader did before 0.12.4."""
    cells = _cells(path, raw, separator)
    if blank_lines:
        cells = [row for row in cells if row]
    header, body = (cells[0], cells[1:]) if cells else ([], [])
    end = len(body)
    while end and _empty(body[end - 1]):
        end -= 1
    # A file's last line break isn't a row, and csv.reader gives none for it.
    skipped, body, odd = len(body) - end, body[:end], False
    for n, row in enumerate(body, start=2):
        if _empty(row):
            raise UserValueError(
                code="gap", values={"row": n},
                what=f"{path}: row {n} is empty, with more data below it.",
                why="a week's figures may have been lost there.",
                next_step="fill the row in, or delete it if nothing is missing, then run this again.")
        if len(row) != len(header):
            if not _empty(row[len(header):]):
                raise UserValueError(
                    code="cells", values={"row": n, "separator": {",": "comma"}.get(separator, "other")},
                    what=f"{path}: {_row(n)}, has more cells than the header has columns.",
                    why=("a comma inside a value moves every cell after it one column along: 5,564.17 is read as "
                         "two cells, 5 and 564.17."),
                    next_step="write the numbers in that row without thousands separators, and put quotation marks "
                              "around text that holds a comma, then run this again.")
            odd = True
            row = body[n - 2] = (row + [""] * len(header))[:len(header)]
        # Excel can end a number with a no-break space, which Python reads
        # as a space and pandas as part of a text.
        for i, cell in enumerate(row):
            text = cell.strip()
            if text != cell.strip(" ") and number_columns.is_number(text):
                row[i], odd = text, True
    return header, body, skipped, odd


def as_day(cell: str) -> str | None:
    """A date cell as YYYY-MM-DD, a midnight time taken off; None for any other form."""
    m = _DATE.fullmatch(cell.strip())
    try:
        return datetime.date.fromisoformat(m[1]).isoformat() if m else None
    except ValueError:
        return None


def _date(path: str | Path, column: str, cell: str, n: int) -> str:
    day = as_day(cell)
    if day:
        return day
    if not cell.strip():
        raise UserValueError(
            code="nodate", values={"column": column, "row": n},
            what=f"{path}: the {column} column is empty ({_row(n)}).",
            why="every row needs its week's first day.",
            next_step=f"write the date in {column} as YYYY-MM-DD, or delete the row, then run this again.")
    raise UserValueError(
        code="dates", values={"given": cell.strip()},
        what=f"{path}: the {column} column has a date that isn't written YYYY-MM-DD: \"{cell.strip()}\" ({_row(n)}).",
        why="02/01/2023 is 2 January in one country and 1 February in another, so rapid-mmm doesn't guess.",
        next_step=("write every date as YYYY-MM-DD, for example 2023-01-02. In a spreadsheet, give the column the "
                   "custom format yyyy-mm-dd before saving as CSV."))


def written(header: list[str], body: Iterable[list[str]]) -> str:
    out = io.StringIO(newline="")
    w = csv.writer(out, lineterminator="\n")
    w.writerow(header)
    w.writerows(body)
    return out.getvalue()


def clean(path: str | Path, raw: str, date_column: str | None = None) -> str:
    """A weekly CSV's text for the other places that read one (the report,
    the spend record): empty rows at the end left out and midnight times cut
    from the dates, as the fit read it. The same text when there are none.
    Dates in another form are left for the caller, and a blank line is read
    past: a model may already be fitted on the file."""
    header, body, skipped, odd = body_of(path, raw, blank_lines=True)
    changed = bool(skipped) or odd
    if date_column in header:
        i = header.index(date_column)
        for row in body:
            day = as_day(row[i])
            if day and day != row[i]:
                row[i], changed = day, True
    return written(header, body) if changed else raw


def text_of(path: str | Path) -> str:
    """The file's text, without the byte-order mark Excel's "CSV UTF-8" starts with."""
    with open(path, newline="", encoding="utf-8-sig") as f:
        return f.read()


def records(path: str | Path, date_column: str | None = None) -> list[dict[str, str]]:
    """``clean``'s rows as dictionaries."""
    return list(csv.DictReader(io.StringIO(clean(path, text_of(path), date_column), newline="")))


# ------------------------------------------------------------------- the rules

def _no_column(path: str | Path, column: str, header: list[str]) -> UserValueError:
    return UserValueError(
        what=f"{path} has no column {column!r}.",
        why="the fit config names it as the date, outcome, region, spend or control column.",
        next_step=(f"rename the column in the data to {column!r}, or change the fit config to the column's name in "
                   f"the file (columns there: {', '.join(map(repr, header))})."))


def negative(path: str | Path, column: str, cell: str, n: int, spend: bool) -> UserValueError:
    """The refusal of a figure below zero, for a fit and for the experiment tools."""
    if spend:
        return UserValueError(
            what=f"{path}: the {column} column has negative spend: {cell} ({_row(n)}).",
            why="a model reads spend as money that went into media that week. A refund or a correction isn't that.",
            next_step=(f"put the week's real spend in {column}, or 0 if there was none. If it's a refund, take it off "
                       "the week it belongs to."))
    return UserValueError(
        what=f"{path}: the {column} column has a negative value: {cell} ({_row(n)}).",
        why=("a model needs what was sold each week. Returns booked in a later week can push that week below zero."),
        next_step=("take returns off the week they were sold in, then run this again. If a model was already fitted "
                   "on this file, fit it again."))


def _repeated(table: Table) -> UserValueError | None:
    seen = set()
    for r, n in zip(table.rows, table.numbers):
        key = (r[table.region] if table.region else "", r[table.roles.date])
        if key in seen:
            where = f"geo {key[0]!r} and date {key[1]} appear" if table.region else f"{key[1]} appears"
            return UserValueError(
                what=f"{table.path}: {where} twice ({_row(n)}).",
                why=f"the data needs one row per {'geo and ' if table.region else ''}week.",
                next_step=("remove or merge the repeated row (sum spend if it was split)."
                           + ("" if table.region else " If the file is by region, name its region column in the "
                              "config, or write the configs again with: rapid-mmm init --geo COLUMN.")))
        seen.add(key)
    return None


def odd_day(days: Sequence[datetime.date]) -> tuple[int, datetime.date] | None:
    """(its place in ``days``, the date its week would have) for the first
    week dated on another day than the others. Nothing when no day of the
    week has more than half the rows: the file isn't weekly (``_not_weekly``)."""
    usual, k = Counter(d.weekday() for d in days).most_common(1)[0]
    if k * 2 <= len(days):
        return None
    for i, d in enumerate(days):
        late = (d.weekday() - usual) % 7
        if late:
            return i, d + datetime.timedelta(days=-late if late <= 3 else 7 - late)
    return None


def odd_day_said(day: datetime.date, near: datetime.date, n: int) -> tuple[str, str]:
    """What a fit and the data check say about ``odd_day``, and what to write."""
    return (f"{day} ({_row(n)}) is a {DAYS[day.weekday()]}, and the file's other weeks start on a "
            f"{DAYS[near.weekday()]}.", f"write {near} if that is the week it holds.")


def _off_the_grid(table: Table) -> UserValueError | None:
    days = [datetime.date.fromisoformat(r[table.roles.date]) for r in table.rows]
    odd = odd_day(days)
    if not odd:
        return None
    said, write = odd_day_said(days[odd[0]], odd[1], table.numbers[odd[0]])
    return UserValueError(
        what=f"{table.path}: {said}",
        why="every engine counts weeks by their position, so a week dated on another day is counted as an extra week.",
        next_step=f"{write} If the file is daily, add it up by week first.")


def _not_weekly(table: Table) -> UserValueError | None:
    days = sorted({datetime.date.fromisoformat(r[table.roles.date]) for r in table.rows})
    steps = sorted({(b - a).days for a, b in zip(days, days[1:])})
    if steps in ([], [7]):
        return None
    return UserValueError(
        what=f"{table.path}: dates are not weekly: steps between dates of {steps[:5]} days.",
        why=f"every engine needs one row per {'geo per week' if table.region else 'week'}.",
        next_step="use a file with one row for every week, each dated by the week's first day. If the file is daily, "
                  "add it up by week first.")


def _weeks(table: Table) -> list[UserValueError]:
    """What is wrong with the rows and their dates: the first thing found,
    since a repeated or misdated week makes others look missing."""
    for rule in (_repeated, _off_the_grid):
        problem = rule(table)
        if problem:
            return [problem]
    try:
        missing_weeks.check_rows(table.path, ((r[table.region] if table.region else "", r[table.roles.date])
                                              for r in table.rows), bool(table.region))
    except UserValueError as e:
        return [e]
    problem = _not_weekly(table)
    return [problem] if problem else []


def _values(table: Table) -> list[UserValueError]:
    """Empty cells, NA codes and negative figures: the first of each kind in
    each column. Text that isn't a number is raised here."""
    path, found = table.path, {}
    spend, outcome = set(table.roles.spend), table.roles.outcome
    columns = [c for c in dict.fromkeys((outcome, *table.roles.spend, *table.roles.controls, *table.roles.others))
               if c in table.header]
    for r, n in zip(table.rows, table.numbers):
        for c in columns:
            cell = r[c].strip()
            if not cell or number_columns.is_na(cell):
                if (c, "empty") not in found:
                    try:
                        number_columns.refuse(path, c, cell, n)
                    except UserValueError as e:
                        found[c, "empty"] = e
                continue
            value = number_columns.number(path, c, cell, n)
            if value < 0 and (c in spend or c == outcome) and (c, "negative") not in found:
                found[c, "negative"] = negative(path, c, cell, n, c in spend)
    return list(found.values())


def look(path: str | Path, named: Roles, *, name: str | Path | None = None) -> Table:
    """The file, with everything that stops a fit in ``problems``. Raises
    what can't be read at all. ``name``: what messages call the file."""
    raw, name = text_of(path), str(name if name is not None else path)
    header, body, skipped, odd = body_of(name, raw)
    region = named.region if named.region in header or not named.region_optional else None
    if not body:
        raise UserValueError(
            what=f"{name} has no rows.",
            why="the fit reads its weekly data from the fit config's csv_path.",
            next_step="check that csv_path points at the weekly data file and that the file has data below its header.")
    used = [named.date, named.outcome, *([region] if region else []), *named.spend, *named.controls, *named.others]
    problems = []
    for c in dict.fromkeys(used):
        if c not in header:
            problem = _no_column(name, c, header)
            if c in named.controls:             # the data check names every one it can't find
                problems.append(problem)
                continue
            raise problem
        if header.count(c) > 1:
            raise UserValueError(
                what=f"{name} has {header.count(c)} columns called {c!r}.",
                why="the fit config names one, and nothing says which of them it means.",
                next_step="rename or remove the ones the model shouldn't read, then run this again.")
    rows = [dict(zip(header, row)) for row in body]
    if region:
        regions.check(name, region, (r[region] for r in rows))
    timed = False
    for n, r in enumerate(rows, start=2):
        day = _date(name, named.date, r[named.date], n)
        timed |= day != r[named.date]
        r[named.date] = day
    changed = bool(skipped) or odd or timed
    if changed:
        at = header.index(named.date)
        for row, r in zip(body, rows):
            row[at] = r[named.date]
    table = Table(name, header, rows, list(range(2, len(rows) + 2)), named, region,
                  written(header, body) if changed else raw, changed, skipped)
    table.problems = problems + _weeks(table) + _values(table)
    return table


def read(path: str | Path, named: Roles, *, name: str | Path | None = None) -> Table:
    """The file for a fit: refused at the first problem."""
    table = look(path, named, name=name)
    for problem in table.problems:
        raise problem
    return table


def for_fit(config: Mapping) -> Table:
    """``read`` for a fit config whose ``csv_path`` is as the engine opens it."""
    return read(config["csv_path"], roles(config))


def skipped_note(table: Table) -> str:
    """What the reader left out, or nothing."""
    if not table.skipped:
        return ""
    return f"Note: {table.path}: skipped {table.skipped} empty row{'' if table.skipped == 1 else 's'} at the end."


def find(config_path: str | Path, csv_path: str | Path) -> Path:
    """The file a config's ``csv_path`` names: beside the config, as hb reads
    it, or from the working folder, as the others do. Two files of that name
    with different contents are refused: the check could read one and the fit
    the other."""
    beside, here = Path(config_path).parent / csv_path, Path(csv_path)
    if beside.is_file() and here.is_file() and not beside.samefile(here) and beside.read_bytes() != here.read_bytes():
        raise UserValueError(
            what=f"csv_path \"{csv_path}\" matches two different files: {beside.resolve()} and {here.resolve()}.",
            why=("one is beside the config and the other is in the folder you ran this from. The check and the fit "
                 "must read the same file."),
            next_step="write the file's full path in csv_path.")
    return beside if beside.exists() else here
