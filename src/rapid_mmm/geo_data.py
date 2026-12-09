"""Weekly geo-level history for experiment design and analysis.

A long CSV, one row per geo and week, with the outcome and each channel's
spend. Where it is comes from ``workspace.json`` next to the models::

    {"geo_data": {"csv": "weekly.csv", "date_column": "date",
                  "geo_column": "geo", "outcome_column": "revenue",
                  "spend_columns": {"tv": "tv_spend", "search": "search_spend"}}}

or the ``MMM_GEO_DATA`` environment variable (a path to such a JSON file).
Standard library only.
"""

from __future__ import annotations

import csv
import json
import math
import os
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path


@dataclass
class GeoPanel:
    dates: list[str]
    geos: list[str]
    outcome: dict[str, list[float]]
    spend: dict[str, dict[str, list[float]]]  # channel -> geo -> weekly spend
    source: str = ""

    @classmethod
    def load(cls, csv_path: str | Path, date_column: str = "date", geo_column: str = "geo",
             outcome_column: str = "revenue", spend_columns: Mapping[str, str] | None = None,
             ) -> "GeoPanel":
        path = Path(csv_path)
        with open(path, newline="", encoding="utf-8-sig") as f:
            rows = list(csv.DictReader(f))
        if not rows:
            raise ValueError(f"{path} has no rows")
        cols = set(rows[0])
        spend_columns = dict(spend_columns or {})
        missing = [c for c in [date_column, geo_column, outcome_column, *spend_columns.values()]
                   if c not in cols]
        if missing:
            raise ValueError(f"{path} is missing column(s): {', '.join(missing)}")
        cells: dict[tuple[str, str], dict] = {}
        for r in rows:
            key = (r[geo_column].strip(), r[date_column].strip())
            if key in cells:
                raise ValueError(f"{path}: geo {key[0]} has two rows for {key[1]}")
            cells[key] = r
        geos = sorted({g for g, _ in cells})
        dates = sorted({d for _, d in cells})
        gaps = [(g, d) for g in geos for d in dates if (g, d) not in cells]
        if gaps:
            raise ValueError(f"{path} isn't a balanced panel: {len(gaps)} geo-weeks are missing, "
                             f"e.g. {gaps[0][0]} on {gaps[0][1]}")

        def num(r, c):
            v = float(r[c])
            if not math.isfinite(v):
                raise ValueError(f"{path}: {c} isn't a finite number")
            return v
        outcome = {g: [num(cells[(g, d)], outcome_column) for d in dates] for g in geos}
        spend = {ch: {g: [num(cells[(g, d)], col) for d in dates] for g in geos}
                 for ch, col in spend_columns.items()}
        return cls(dates, geos, outcome, spend, source=path.name)

    @classmethod
    def from_spec(cls, spec: Mapping, base: Path) -> "GeoPanel":
        return cls.load(base / spec["csv"], spec.get("date_column", "date"),
                        spec.get("geo_column", "geo"), spec.get("outcome_column", "revenue"),
                        spec.get("spend_columns"))

    def subset(self, n_weeks: int) -> "GeoPanel":
        """The first ``n_weeks`` weeks (for checks that must not see later data)."""
        return GeoPanel(self.dates[:n_weeks], self.geos,
                        {g: v[:n_weeks] for g, v in self.outcome.items()},
                        {c: {g: v[:n_weeks] for g, v in s.items()} for c, s in self.spend.items()},
                        self.source)

    @property
    def n_weeks(self) -> int:
        return len(self.dates)

    def weekly_spend(self, channel: str, geos: Sequence[str], last: int = 13) -> dict[str, float]:
        """Each geo's average weekly spend on a channel over the last weeks."""
        if channel not in self.spend:
            raise ValueError(f"the geo data has no spend column for {channel!r}; it has "
                             f"{', '.join(self.spend) or 'none'}")
        return {g: sum(self.spend[channel][g][-last:]) / min(last, self.n_weeks) for g in geos}

    def on_air_weeks(self, channel: str) -> list[int]:
        """Indices of the weeks with any spend on the channel, across geos."""
        if channel not in self.spend:
            raise ValueError(f"the geo data has no spend column for {channel!r}")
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


def geo_data_spec(workspace: Path, env: Mapping[str, str] | None = None) -> tuple[dict, Path] | None:
    env = os.environ if env is None else env
    path = Path(env["MMM_GEO_DATA"]) if env.get("MMM_GEO_DATA") else Path(workspace) / "workspace.json"
    if not path.exists():
        return None
    spec = json.loads(path.read_text(encoding="utf-8"))
    spec = spec.get("geo_data", spec)
    if "csv" not in spec:
        raise ValueError(f"{path} needs geo_data.csv (and the column names)")
    return spec, path.parent


def load_workspace_panel(workspace: Path, env: Mapping[str, str] | None = None) -> GeoPanel:
    found = geo_data_spec(workspace, env)
    if found is None:
        raise FileNotFoundError(
            "experiment design needs weekly geo-level history: add a workspace.json next to "
            "models.json with {\"geo_data\": {\"csv\": ..., \"date_column\": ..., "
            "\"geo_column\": ..., \"outcome_column\": ..., \"spend_columns\": {...}}}, or set "
            "MMM_GEO_DATA to such a file")
    spec, base = found
    return GeoPanel.from_spec(spec, base)
