"""Weekly geo-level history for experiment design and analysis.

A long CSV, one row per geo and week, with the outcome and each channel's
spend. Where it is comes from ``workspace.json`` next to the models::

    {"geo_data": {"csv": "weekly.csv", "date_column": "date",
                  "geo_column": "geo", "outcome_column": "revenue",
                  "spend_columns": {"tv": "tv_spend", "search": "search_spend"}}}

or the ``MMM_GEO_DATA`` environment variable (a path to such a JSON file).
``"currency": "USD"`` beside them is optional. The test planner stops when it
isn't the models' currency (issue 196), and a planned test is saved with it.
Standard library only.
"""

from __future__ import annotations

import datetime
import json
import math
import os
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from . import currencies, data_file, number_columns, regions
from .errors import UserFileNotFoundError, UserValueError


@dataclass
class GeoPanel:
    dates: list[str]
    geos: list[str]
    outcome: dict[str, list[float]]
    spend: dict[str, dict[str, list[float]]]  # channel -> geo -> weekly spend
    source: str = ""
    outcome_column: str = ""                  # "" when the panel wasn't read from a file
    currency: str = ""                        # the one geo_data names, or ""

    @classmethod
    def load(cls, csv_path: str | Path, date_column: str = "date", geo_column: str = "geo",
             outcome_column: str = "revenue", spend_columns: Mapping[str, str] | None = None,
             currency: str | None = None) -> "GeoPanel":
        path = Path(csv_path)
        rows = data_file.records(path, date_column)
        if not rows:
            raise UserValueError(
                what=f"the geo data file {path} has no rows.",
                why="experiment design and analysis need weekly history, one row per geo and week.",
                next_step="point geo_data.csv in workspace.json at the file that holds the weekly geo history.")
        cols = set(rows[0])
        spend_columns = dict(spend_columns or {})
        missing = [c for c in [date_column, geo_column, outcome_column, *spend_columns.values()]
                   if c not in cols]
        if missing:
            raise UserValueError(
                what=f"{path} is missing column(s): {', '.join(missing)}.",
                why="workspace.json's geo_data names these columns, so the file must have them.",
                next_step=(f"fix the column names in workspace.json's geo_data to match the file "
                           f"(it has: {', '.join(sorted(cols))}), or add the columns to the file."))
        regions.check(path, geo_column, (r[geo_column] for r in rows))
        cells: dict[tuple[str, str], dict] = {}
        for r in rows:
            key = (r[geo_column].strip(), r[date_column].strip())
            if key in cells:
                raise UserValueError(
                    what=f"{path}: geo {key[0]} has two rows for {key[1]}.",
                    why="the geo data must have exactly one row per geo and week.",
                    next_step=f"remove or merge the duplicate row for {key[0]} on {key[1]}.")
            cells[key] = r
        geos = sorted({g for g, _ in cells})
        dates = sorted({d for _, d in cells})
        gaps = [(g, d) for g in geos for d in dates if (g, d) not in cells]
        if gaps:
            raise UserValueError(
                what=(f"{path} isn't a balanced panel: {len(gaps)} geo-weeks are missing, "
                      f"e.g. {gaps[0][0]} on {gaps[0][1]}."),
                why="every geo needs a row for every week in the file.",
                next_step=("add the missing geo-weeks (with 0 spend where nothing ran), or drop the "
                           "geos or weeks that are incomplete."))

        _require_weekly(path, dates)
        row_number = {id(r): n for n, r in enumerate(rows, start=2)}   # the header is row 1

        def num(r, c):
            text = "" if r[c] is None else str(r[c])
            if not text.strip() or not number_columns.is_number(text):
                # never converted: what a comma or a currency sign means isn't guessed
                number_columns.refuse(path, c, text, row_number[id(r)])
            v = float(text)
            if not math.isfinite(v):
                raise UserValueError(
                    what=f"{path}: {c} isn't a finite number ({r[c]!r} for geo {r[geo_column]} on {r[date_column]}).",
                    why="outcome and spend must be ordinary numbers in every row.",
                    next_step=f"replace that value in the {c} column with a number.")
            if v < 0:
                problem = data_file.negative(path, c, text.strip(), row_number[id(r)], c != outcome_column)
                raise problem
            return v
        outcome = {g: [num(cells[(g, d)], outcome_column) for d in dates] for g in geos}
        spend = {ch: {g: [num(cells[(g, d)], col) for d in dates] for g in geos}
                 for ch, col in spend_columns.items()}
        return cls(dates, geos, outcome, spend, source=path.name, outcome_column=outcome_column,
                   currency=currencies.code(currency))

    @classmethod
    def from_spec(cls, spec: Mapping, base: Path) -> "GeoPanel":
        return cls.load(base / spec["csv"], spec.get("date_column", "date"),
                        spec.get("geo_column", "geo"), spec.get("outcome_column", "revenue"),
                        spec.get("spend_columns"), spec.get("currency"))

    def subset(self, n_weeks: int) -> "GeoPanel":
        """The first ``n_weeks`` weeks (for checks that must not see later data)."""
        return GeoPanel(self.dates[:n_weeks], self.geos,
                        {g: v[:n_weeks] for g, v in self.outcome.items()},
                        {c: {g: v[:n_weeks] for g, v in s.items()} for c, s in self.spend.items()},
                        self.source, self.outcome_column, self.currency)

    @property
    def n_weeks(self) -> int:
        return len(self.dates)

    def weekly_spend(self, channel: str, geos: Sequence[str], last: int = 13) -> dict[str, float]:
        """Each geo's average weekly spend on a channel over the last weeks."""
        if channel not in self.spend:
            raise UserValueError(
                what=(f"the geo data has no spend column for {channel!r}; it has "
                      f"{', '.join(self.spend) or 'none'}."),
                why="workspace.json's geo_data.spend_columns maps each channel to its spend column.",
                next_step=(f"add {channel!r} to spend_columns in workspace.json, or ask about a "
                           "channel the geo data has."))
        return {g: sum(self.spend[channel][g][-last:]) / min(last, self.n_weeks) for g in geos}

    def on_air_weeks(self, channel: str) -> list[int]:
        """Indices of the weeks with any spend on the channel, across geos."""
        if channel not in self.spend:
            raise UserValueError(
                what=(f"the geo data has no spend column for {channel!r}; it has "
                      f"{', '.join(self.spend) or 'none'}."),
                why="workspace.json's geo_data.spend_columns maps each channel to its spend column.",
                next_step=(f"add {channel!r} to spend_columns in workspace.json, or ask about a "
                           "channel the geo data has."))
        cols = self.spend[channel]
        return [t for t in range(self.n_weeks) if any(cols[g][t] > 0 for g in self.geos)]

    def flights(self, channel: str) -> list[int]:
        """Lengths of the channel's runs of consecutive on-air weeks."""
        on = set(self.on_air_weeks(channel))
        runs, n = [], 0
        for t in range(self.n_weeks):
            if t in on:
                n += 1
            elif n:
                runs.append(n)
                n = 0
        if n:
            runs.append(n)
        return runs

    def on_air_weekly_spend(self, channel: str, geos: Sequence[str],
                            last: int = 13) -> dict[str, float]:
        """Each geo's average weekly spend over the channel's last ``last``
        on-air weeks: for an always-on channel, the same as weekly_spend."""
        weeks = self.on_air_weeks(channel)[-last:]
        if not weeks:
            return {g: 0.0 for g in geos}
        return {g: sum(self.spend[channel][g][t] for t in weeks) / len(weeks) for g in geos}


_YMD = re.compile(r"\d{4}-\d{2}-\d{2}")


def _require_weekly(path: Path, dates: Sequence[str]) -> None:
    """Refuse dates that aren't YYYY-MM-DD or aren't a week apart.

    A panel where every geo has every date can still have whole weeks
    missing. The design tools count weeks by position, so a gap would make
    placebo windows and carryover span more calendar time than they say
    (business C with 4 weeks removed: 95% assurance for a test the full
    history gives 80%). A missing week is never filled in: what was spent
    and sold in it isn't known here.
    """
    parsed = []
    for d in dates:                       # sorted as text, which is date order only for YYYY-MM-DD
        try:
            day = datetime.date.fromisoformat(d) if _YMD.fullmatch(d) else None   # not 2024-W01-1
        except ValueError:
            day = None
        if day is not None:
            parsed.append(day)
        else:
            raise UserValueError(
                what=f"{path}: the date \"{d}\" isn't written as YYYY-MM-DD.",
                why=("the weeks are put in order by their dates and counted a week apart, which "
                     "needs every date as year-month-day (2026-06-22)."),
                next_step="write the date column as YYYY-MM-DD (the week's first day), then run this again.")
    steps = [(a, b, (b - a).days) for a, b in zip(parsed, parsed[1:])]
    off = [s for s in steps if s[2] != 7]
    if off:
        a, b, days = off[0]
        raise UserValueError(
            what=(f"{path}: the dates aren't a week apart in {len(off)} "
                  f"place{'s' if len(off) != 1 else ''}; the first is {a.isoformat()} followed by "
                  f"{b.isoformat()} ({days} days later)."),
            why=("experiment design and analysis count weeks by their position in the file (placebo "
                 "windows, carryover, the test's own weeks), so a missing or extra week would make "
                 "every window cover different calendar time than it says."),
            next_step=("add the missing weeks for every geo, with the outcome and spend each really "
                       "had (rapid-mmm check on the fit config lists what else the file needs), or "
                       "use a file whose weeks run without a break."))


def geo_data_spec(workspace: Path, env: Mapping[str, str] | None = None) -> tuple[dict, Path] | None:
    env = os.environ if env is None else env
    path = Path(env["MMM_GEO_DATA"]) if env.get("MMM_GEO_DATA") else Path(workspace) / "workspace.json"
    if not path.exists():
        return None
    spec = json.loads(path.read_text(encoding="utf-8"))
    spec = spec.get("geo_data", spec)
    if "csv" not in spec:
        raise UserValueError(
            what=f"{path} needs geo_data.csv (and the column names).",
            why="the geo data's settings say which CSV file holds the weekly geo history.",
            next_step=(f"add a \"csv\" entry to geo_data in {path.name}, e.g. {{\"geo_data\": "
                       "{\"csv\": \"weekly.csv\", \"date_column\": \"date\", \"geo_column\": \"geo\", "
                       "\"outcome_column\": \"revenue\", \"spend_columns\": {\"tv\": \"tv_spend\"}}}."))
    return spec, path.parent


def load_workspace_panel(workspace: Path, env: Mapping[str, str] | None = None) -> GeoPanel:
    found = geo_data_spec(workspace, env)
    if found is None:
        raise UserFileNotFoundError(
            what=("experiment design needs weekly geo-level history, and none was found: there is "
                  "no workspace.json next to models.json (or no file where MMM_GEO_DATA points)."),
            why=("designing or analysing a test uses each geo's weekly outcome and spend, which the "
                 "model exports don't hold."),
            next_step=("add a workspace.json next to models.json with {\"geo_data\": {\"csv\": ..., "
                       "\"date_column\": ..., \"geo_column\": ..., \"outcome_column\": ..., "
                       "\"spend_columns\": {...}}}, or set MMM_GEO_DATA to such a file."))
    spec, base = found
    return GeoPanel.from_spec(spec, base)
