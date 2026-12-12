"""Inputs to the client report, read once.

Every file goes through ``read_text``, which refuses any path naming a truth
file: the report describes what the models say, never the answer key.
Models that fail the shared health standard are dropped here, before any
slide is built, and listed by name only (``Inputs.left_out``).
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path

from ..health_rules import apply_standard
from ..results import MMMResults, quantile

TAIL = 0.05  # 90% ranges


class TruthFileRefused(ValueError):
    pass


def read_text(path: Path) -> str:
    if "truth" in Path(path).as_posix().lower():
        raise TruthFileRefused(f"the report never reads truth files: {path}")
    return Path(path).read_text(encoding="utf-8")


def read_json(path: Path):
    return json.loads(read_text(path))


def _median(xs):
    return quantile(xs, 0.5)


def _q(xs):
    return [quantile(xs, TAIL), quantile(xs, 1 - TAIL)]


@dataclass
class ChannelStats:
    name: str
    spend: float
    roi: float                 # median of the switch-off ROI draws (point ROI without draws)
    roi_ci: list[float] | None
    mroi: float | None         # point mROI (the curve's slope at today's spend)
    mroi_ci: list[float] | None
    incremental: float         # median incremental revenue


@dataclass
class ModelStats:
    key: str                   # name in report.json, e.g. hb_fit
    engine: str                # hb, pymc, meridian, ...
    status: str                # shared-standard status
    results: MMMResults
    total_spend: float
    incremental: float         # median total incremental revenue
    incremental_ci: list[float] | None
    roi: float
    roi_ci: list[float] | None
    channels: dict[str, ChannelStats]
    regions: list[str] = field(default_factory=list)


def model_stats(key: str, engine: str, r: MMMResults, status: str) -> ModelStats:
    cur = r._current_spend()
    spend = sum(cur.values())
    n = r.n_draws
    if n:
        totals = [r._total(cur, d) for d in range(n)]
        inc, inc_ci = _median(totals), _q(totals)
    else:
        inc, inc_ci = r._total(cur), None
    chans = {}
    for c in r.list_channels():
        x = r.channel_roi(c)
        draws = r.roi_draws(c)
        sp = x["spend"]
        if draws:
            roi, roi_ci = _median(draws), _q(draws)
        else:
            roi, roi_ci = x["roi"], None
        chans[c] = ChannelStats(c, sp, roi, roi_ci, x.get("mroi"), x.get("mroi_ci"),
                                roi * sp)
    return ModelStats(key, engine, status, r, spend, inc, inc_ci,
                      inc / spend if spend else math.nan,
                      [v / spend for v in inc_ci] if inc_ci else None,
                      chans, r.list_geos())


ENGINE_ORDER = ("hb", "pymc", "meridian", "robyn", "arima")
ENGINE_LABEL = {"hb": "Hierarchical Bayesian", "pymc": "PyMC-Marketing", "meridian": "Meridian",
                "robyn": "Robyn", "arima": "ARIMA"}
ENGINE_COLOUR = {"hb": "#0F766E", "pymc": "#6D28D9", "meridian": "#2563EB", "robyn": "#DB2777",
                 "arima": "#64748B"}


@dataclass
class Inputs:
    root: Path
    run: dict
    models: dict[str, ModelStats]          # healthy models only, in ENGINE_ORDER
    left_out: dict[str, str]               # model key -> status (FAIL)
    grades: dict | None
    experiments: list[dict]
    readout_checks: dict | None
    weekly: object | None                  # pandas DataFrame
    config: dict | None                    # one fit config: column names
    validation: dict | None                # stage 2 driver validation (absent: illustrative)

    # ---- helpers used by the slide builders
    @property
    def margin(self) -> float:
        return float(self.run.get("margin", 0.4))

    @property
    def currency(self) -> str:
        if self.run.get("currency"):
            return self.run["currency"]
        return next(iter(self.models.values())).results.currency if self.models else ""

    def label(self, channel: str) -> str:
        lab = (self.run.get("channel_labels") or {}).get(channel)
        if lab:
            return lab
        return channel.replace("_", " ").capitalize()

    def region_label(self, geo: str) -> str:
        return (self.run.get("region_labels") or {}).get(geo) or geo.replace("_", " ").title()

    def channels(self) -> list[str]:
        """Channels every healthy model has, by spend (largest first)."""
        sets = [set(m.channels) for m in self.models.values()]
        common = set.intersection(*sets) if sets else set()
        first = next(iter(self.models.values()))
        return sorted(common, key=lambda c: -first.channels[c].spend)

    def grade(self, channel: str) -> str | None:
        if not self.grades:
            return None
        h = (self.grades.get("headline") or {}).get(channel)
        return h.get("roi_grade") if h else None

    def headline(self, channel: str) -> dict:
        return ((self.grades or {}).get("headline") or {}).get(channel) or {}

    def per_model(self, channel: str, attr: str) -> list[float]:
        return [getattr(m.channels[channel], attr) for m in self.models.values()
                if channel in m.channels and getattr(m.channels[channel], attr) is not None]


def load(run_path: str | Path) -> Inputs:
    run_path = Path(run_path)
    root = run_path.parent
    run = read_json(run_path)
    models, left_out = {}, {}
    period = None
    entries = run["models"]
    for key, spec in entries.items():
        folder = root / spec["export"]
        if "truth" in folder.as_posix().lower():
            raise TruthFileRefused(f"the report never reads truth files: {folder}")
        r = MMMResults.load(folder)
        period = period or r.period
        status = (apply_standard(r.health).get("status") if r.health else None) or "UNKNOWN"
        if status == "FAIL":
            left_out[key] = status
            continue
        models[key] = model_stats(key, spec["engine"], r, status)
    models = dict(sorted(models.items(), key=lambda kv: ENGINE_ORDER.index(kv[1].engine)
                         if kv[1].engine in ENGINE_ORDER else 99))

    def opt(name, reader):
        p = run.get(name)
        return reader(root / p) if p else None

    grades = opt("grades", read_json)
    exps = []
    if run.get("experiments"):
        for p in sorted((root / run["experiments"]).glob("*.json")):
            exps.append(read_json(p))
    weekly = None
    if run.get("weekly_data"):
        import io

        import pandas as pd  # the report extra; the server never imports this module
        weekly = pd.read_csv(io.StringIO(read_text(root / run["weekly_data"])),
                             parse_dates=[run.get("date_column", "date")])
    config = opt("config", read_json)
    validation = None
    if run.get("driver_validation") and (root / run["driver_validation"]).exists():
        validation = read_json(root / run["driver_validation"])
    run = dict(run)
    if not run.get("period_label") and period:
        run["period_label"] = period_label(period)
    return Inputs(root, run, models, left_out, grades, exps, opt("readout_checks", read_json),
                  weekly, config, validation)


def period_label(period: str) -> str:
    """'2024-01-08/2026-12-28' -> 'Jan 2024 – Dec 2026'."""
    from datetime import date
    try:
        a, b = (date.fromisoformat(x.strip()[:10]) for x in period.replace(" to ", "/").split("/"))
    except ValueError:
        return period
    return f"{a.strftime('%b')} {a.year} – {b.strftime('%b')} {b.year}"
