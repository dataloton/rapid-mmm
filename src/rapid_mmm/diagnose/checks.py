"""The seven groups of data-readiness checks. Six are in
docs/fitting_plans/phase2_diagnosis.md, and the seventh is ``contents``.

Every check returns ``{"check", "status", "finding", "entries", "details"}``;
status is "pass", "warn", "block" or "not applicable". Thresholds are the
plan's, fixed at its approval (2026-12-10) before the new ones were run on
business D or E.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from .. import competitors, currencies, data_file, missing_weeks, outcomes, regions
from ..errors import UserValueError
from ..knowledge import signals
from . import anomalies, contents, count, panel, questionnaire, readout
from . import result as _c

# ------------------------------------------------------------- thresholds
HISTORY_BLOCK, HISTORY_RECOMMENDED, HISTORY_IDEAL = 52, 104, 156   # given in the request
ZERO_RUN_WEEKS = 26            # new
MIN_ON_AIR_SHARE = 0.10        # new
MIN_WITHIN_GEO_CV = 0.10       # new
ADSTOCK_DECAY = 0.5            # new: one decay for every channel, a sensitivity
PAIR_WITHIN_R, PAIR_NATIONAL_R = 0.5, 0.6     # existing (data_checks)
MAX_VIF = 10.0                 # existing
SHARED_VARIATION = 0.9         # new
MAX_CONDITION = 30.0           # new
SEASONAL_SHARE = 0.85          # existing (signals.demand_following)
TEMPERATURE_R = 0.5            # new
MEDIATOR_R2 = 0.3              # fixed 2026-12-10 before it was computed on business D
# (decay, lags) memories tried; the best R² over them is the control's. Only the
# short memory is used: the long ones (0.8 and 0.95, lags 0-13), tried 2026-12-10
# after business D's miss, failed their guard (the clean panel's temperature
# reached 0.34, and D's awareness only 0.17). See the plan's "Changes after the
# first results".
MEDIATOR_MEMORIES = ((0.5, 4),)
LONG_MEMORIES_REJECTED = ((0.8, 13), (0.95, 13))
DRIVER_LOW_QUANTILE = 0.05     # plan: a driver at its lowest 5% explains an event

OPTIONS = ("group them into one channel; set priors on their ratio; or test one of them "
           "(a geo test or a go-dark breaks the tie)")
MEDIATOR_WORDING = ("may sit between media and sales, or may be planned alongside media; "
                    "declare it to silence this")


_LABELS = {"olv": "OLV", "ooh_dooh": "OOH/DOOH", "pmax": "Performance Max", "radio_print": "Radio and print",
           "display_programmatic": "Programmatic display", "crm": "CRM",
           "promo_acv": "Promo ACV", "distribution_acv": "Distribution ACV"}
MAX_PAIRS_NAMED = 5
MIN_ROWS_PER_INPUT = 2         # one series, mediator rule: with fewer, it can't tell
NATIONAL = "_national"        # the region column a national file is given, in memory only


def _label(name: str) -> str:
    from ..dashboard import label
    return _LABELS.get(name) or label(name)


@dataclass
class Panel:
    df: pd.DataFrame
    date: str
    geo: str
    outcome: str
    channels: list[str]
    controls: list[str]
    currency: str | None = None
    drivers: list[str] = field(default_factory=list)
    declared_drivers: list[str] = field(default_factory=list)
    mediators: list[str] = field(default_factory=list)
    monthly: list[str] = field(default_factory=list)
    experiments: Path | None = None
    source: str = ""
    readiness: questionnaire.Readiness = field(default_factory=questionnaire.Readiness)
    # channel -> the data's columns added into it (one or several)
    members: dict[str, list[str]] = field(default_factory=dict)
    # the file's own figures of a column whose name a channel's total took in df
    own: dict[str, pd.Series] = field(default_factory=dict)
    # config key -> names it declares that aren't columns in the data
    not_columns: dict[str, list[str]] = field(default_factory=dict)
    # a Meridian config's media and treatments with no spend column
    no_spend: list[str] = field(default_factory=list)
    # what every engine refuses the file for (data_file), with the row
    problems: list[UserValueError] = field(default_factory=list)
    # the file's rows as they are written: NA and an empty cell are both missing in df
    written: list[dict[str, str]] = field(default_factory=list)
    # field of the config -> the regions it names that the data don't have, in words
    not_regions: dict[str, str] = field(default_factory=dict)
    # "money" or "count" where a Meridian config's kpi_type says it
    kpi_kind: str | None = None

    @property
    def national(self) -> bool:
        """One series, one row per week: national data (``geo`` is then
        ``NATIONAL``, a column added in memory) or a file with one region.
        No finding on it compares regions. A blank region counts as another
        region, and a file with no rows as none."""
        return self.df[self.geo].nunique(dropna=False) == 1

    @property
    def inside(self) -> str:
        """" within regions", or nothing for national data."""
        return "" if self.national else " within regions"

    @property
    def dates(self) -> list:
        return sorted(self.df[self.date].unique())


def spend_columns(cfg: dict) -> dict[str, list[str]]:
    """{channel: its spend columns}, from a config's channel_columns (column
    -> channel, or a list) and its creatives' spend columns."""
    cols = cfg.get("channel_columns") or {}
    cols = cols if isinstance(cols, dict) else {c: c for c in cols}
    groups: dict[str, list[str]] = {}
    for col, name in cols.items():
        groups.setdefault(name, []).append(col)
    for col, spec in ((cfg.get("creatives") or {}).get("spend_columns") or {}).items():
        groups.setdefault(spec[0] if isinstance(spec, list) else spec, []).append(col)
    return groups


def add_up(df: pd.DataFrame, groups: dict[str, list[str]]) -> dict[str, pd.Series]:
    """Put each channel's spend in ``df`` under the channel's name: its
    columns added up, all before any is written, since a channel can have the
    name of a column. Returns the figures of the columns written over.

    The total is empty wherever any one of its columns is: structure.values
    then counts the row as missing. With pandas' default (and min_count=1, as
    here before v0.12) an empty value in one of several columns was added as 0
    and the check passed."""
    totals = {name: df[cols].sum(axis=1, skipna=False) for name, cols in groups.items() if cols != [name]}
    own = {name: df[name].copy() for name in totals if name in df.columns}
    for name, total in totals.items():
        df[name] = total
    return own


def load(config: str | Path, *, experiments: str | Path | None = None,
         currency: str | None = None, readiness: str | Path | bool | None = None) -> Panel:
    """An hb-style config: csv_path (relative to the config), date_column,
    geo_column, target_column, channel_columns (column -> channel, or a
    list), control_columns, optional creatives.spend_columns (summed into
    their channel), currency, and a "diagnosis" block (drivers, mediators,
    monthly). ``readiness`` (default: readiness.json in the config's folder)
    is the readiness questionnaire; its answers are merged in, and False leaves
    it out. A config with no geo_column is national: one row per week."""
    cfg_path = Path(config)
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    data_file.check_names(cfg)
    no_spend: list[str] = []
    kpi_kind = outcomes.of_kpi_type(cfg.get("kpi_type"))
    if "coord_to_columns" in cfg:                       # a Meridian config
        cc = cfg["coord_to_columns"]
        # Reach-and-frequency channels have their own spend keys; before
        # v0.12 they were left out of every check, unnamed.
        spend: dict[str, str] = {}
        for key, names in (("media_spend_to_channel", "media_spend"), ("rf_spend_to_channel", "rf_spend")):
            given = dict(cfg.get(key) or {})
            spend.update({**given, **{c: c for c in cc.get(names) or [] if c not in given}})
        no_spend = [c for k in ("organic_media", "organic_reach", "non_media_treatments") for c in cc.get(k) or []]
        cfg = {**cfg, "date_column": cc["time"], "geo_column": cc.get("geo"), "target_column": cc["kpi"],
               "channel_columns": spend, "control_columns": cc.get("controls") or []}
    table = data_file.look(data_file.find(cfg_path, cfg["csv_path"]), data_file.roles(cfg))
    df = table.frame()
    groups = spend_columns(cfg)
    controls = list(cfg.get("control_columns") or [])
    geo = table.region
    # An engine's own name for data with one region or none is no mistake. On
    # national data Robyn takes a lift test that names its region, and its
    # config looks like hb's, so those tests are left to each engine's fit.
    meridian = "coord_to_columns" in cfg
    not_regions = regions.not_in_data(
        cfg if geo or meridian else {**cfg, "calibration": None}, table.regions,
        ["national_geo"] if meridian and len(table.regions) < 2 else [] if meridian or geo else ["national"])
    if not geo:                             # refused before 0.12.3
        geo = NATIONAL
        df[geo] = "national"
    own = add_up(df, groups)
    diag = cfg.get("diagnosis") or {}
    if experiments is None:
        cand = cfg_path.parent.parent / "experiments"
        experiments = cand if cand.is_dir() else None
    # The readiness questionnaire (readiness.json in the config's folder) adds
    # what the business knows: mediators, drivers, currency, expected events.
    rpath = Path(readiness) if readiness else cfg_path.parent / questionnaire.FILE_NAME
    rd = questionnaire.apply(rpath if readiness is not False and rpath.exists() else None,
                             columns=[c for c in df.columns if c != NATIONAL],
                             channels=list(groups), controls=controls,
                             outcome=cfg["target_column"], weeks=[str(d) for d in df[cfg["date_column"]]],
                             geos=[str(g) for g in df[geo]])
    if readiness and not rpath.exists():
        rd.problems.append(f"the readiness file {rpath.as_posix()} doesn't exist")
    # A fit reads neither this option nor the questionnaire's answer, so its models can lack this currency (issue 157).
    cfg_currency, answered = currencies.code(currency) or currencies.of_config(cfg), currencies.code(rd.currency)
    if cfg_currency and answered and answered != cfg_currency:
        rd.problems.append(f"kpi: the questionnaire's currency is {answered}, but the config's is {cfg_currency}")
    merge = lambda a, b: list(dict.fromkeys(list(a) + list(b)))  # noqa: E731
    base_drivers = list(diag.get("drivers") or controls)
    declared = {"control_columns": controls, **{f"diagnosis.{k}": list(diag.get(k) or [])
                                                for k in ("drivers", "mediators", "monthly")}}
    absent = {k: [c for c in v if c not in df.columns] for k, v in declared.items()}
    return Panel(not_columns={k: v for k, v in absent.items() if v}, no_spend=no_spend, problems=table.problems,
                 written=table.rows, not_regions=not_regions, kpi_kind=kpi_kind,
                 df=df, date=cfg["date_column"], geo=geo, outcome=cfg["target_column"],
                 channels=list(groups), controls=controls, members={k: list(v) for k, v in groups.items()}, own=own,
                 currency=cfg_currency or answered or None,
                 drivers=merge(base_drivers, rd.drivers),
                 declared_drivers=merge(diag.get("drivers") or [], rd.drivers),
                 mediators=merge(diag.get("mediators") or [], rd.mediators),
                 monthly=list(diag.get("monthly") or []),
                 experiments=Path(experiments) if experiments else None, source=cfg_path.as_posix(),
                 readiness=rd)


# ------------------------------------------------------------- 1. structure

def _cadence(p: Panel, d: pd.Series, steps: list[int]) -> dict:
    """The weeks missing everywhere, or the week dated on another day, in the
    words a fit refuses the file with."""
    if steps == [7]:
        return _c("structure.cadence", "pass", "Every date is a week apart.")
    d = d.dropna()
    days = [x.date() for x in d]
    odd = data_file.odd_day(days) if days else None
    if odd:
        i, near = odd
        row = int(d.index[i]) + 2
        said, write = data_file.odd_day_said(days[i], near, row)
        return _c("structure.cadence", "block", f"{said} {_sentence(write)}",
                  steps=steps[:10], date=str(days[i]), row=row, write=str(near))
    breaks = missing_weeks.gaps(map(str, days))
    if breaks:
        lost = missing_weeks.weeks_in(breaks)
        return _c("structure.cadence", "block", missing_weeks.said_everywhere(breaks, not p.national),
                  steps=steps[:10], weeks_missing=len(lost), missing_dates=lost[:20], first_gap=list(breaks[0][:2]))
    return _c("structure.cadence", "block",
              f"Dates are not weekly: steps between dates of {steps[:5]} days. Every engine "
              f"needs one row per {'week' if p.national else 'geo per week'}.", steps=steps[:10])


def _gaps(p: Panel, d: pd.Series, steps: list[int], misdated: bool) -> dict:
    """The weeks some regions have and others don't. A week missing from
    every region, or from national data, is ``_cadence``'s to name.
    ``misdated``: it names a week dated on another day. The other regions
    then seem to lack that date, and nobody should add a row for it. One
    mistake still gives two findings (issue 159)."""
    if p.national:
        return (_c("structure.gaps", "pass", "Every week is there.") if steps == [7] else
                _c("structure.gaps", "not applicable", "Fix the dates first (structure.cadence)."))
    weeks, named = d.dt.strftime("%Y-%m-%d"), p.df[p.geo].notna()
    rows = list(zip(p.df.loc[named, p.geo].astype(str), weeks[named]))
    lost = missing_weeks.by_region(rows)
    if not lost:
        return _c("structure.gaps", "pass", "Every region has the same weeks.")
    twice = missing_weeks.spelled_twice({g for g, _ in rows})
    if twice:                   # the weeks are there, under the region's other spelling
        return _c("structure.gaps", "block", _sentence(twice))
    opened = missing_weeks.first_weeks(lost, sorted({w for _, w in rows}))
    said = (missing_weeks.said_by_region(lost),
            "Correct the date above first: these may go with it." if misdated else "",
            missing_weeks.opened_late(opened))
    return _c("structure.gaps", "block", " ".join(_sentence(s) for s in said if s),
              missing_weeks={g: len(gone) for g, gone in lost.items()},
              missing_dates={g: gone[:3] for g, gone in lost.items()}, first_weeks=opened)


def _sentence(text: str) -> str:
    return text[0].upper() + text[1:]


def _bad_cells(p: Panel) -> list[dict]:
    """The first cell of each kind that a fit can't use, in each column the
    model reads: as it is written, with its row and how many rows are like it."""
    spend = [m for c in p.channels for m in p.members.get(c) or [c]]
    cells: dict[tuple[str, str], dict] = {}
    for column in dict.fromkeys([p.outcome, *spend, *p.controls]):
        if column not in p.df.columns:
            continue
        figures = p.own.get(column, p.df[column])
        bad = figures.isna()
        if column == p.outcome or column in spend:
            bad |= figures <= 0 if column == p.outcome else figures < 0
        for i in np.flatnonzero(bad):
            x, text = figures.iloc[i], p.written[i][column].strip() if p.written else ""
            problem = ("na" if text else "empty") if pd.isna(x) else "negative" if x < 0 else "zero"
            cell = cells.setdefault((column, problem), {
                "column": column, "problem": problem, "row": int(p.df.index[i]) + 2, "rows": 0,
                "value": text or (None if pd.isna(x) else f"{x:,.10g}")})
            cell["rows"] += 1
    return sorted(cells.values(), key=lambda c: c["row"])


def region_names(p: Panel) -> list[dict]:
    """A fit config that names a region the data don't have (issue 116), so
    that it is found before a fit refuses it. Apart from ``structure``, which
    runs before every fit: there the engine says it, with its own names for
    national data."""
    if not p.not_regions:
        return []
    fix = ("Spell each region exactly as the file does, zeros and capitals included, or remove it." if p.geo != NATIONAL
           else "The config reads this file as national data: name its region column in the config, or remove the region.")
    said = "; ".join(f"{name} names a region not in the data: {words}" for name, words in p.not_regions.items())
    return [_c("structure.region_names", "block", f"In the config, {said}. {fix}", not_regions=p.not_regions)]


def structure(p: Panel) -> list[dict]:
    df, out = p.df, []
    d = pd.to_datetime(df[p.date])
    dates = sorted(d.unique())
    steps = sorted({int(x) for x in np.diff(np.array(dates, dtype="datetime64[D]")).astype(int)})
    cadence = _cadence(p, d, steps)
    out.append(cadence)
    # Names the config declares that aren't columns (v0.12): a misspelled
    # driver was dropped and the checks that use it passed without it.
    if p.not_columns:
        stops = "control_columns" in p.not_columns
        out.append(_c("structure.declared_columns", "block" if stops else "warn",
                      "Not in the data: " + "; ".join(f"{', '.join(v)} ({k})" for k, v in p.not_columns.items())
                      + ". The checks ran without them" + (", and a fit can't" if stops else "")
                      + ": correct the spelling in the config, or take the name out.",
                      not_columns=p.not_columns))
    if p.no_spend:
        out.append(_c("structure.not_checked", "warn",
                      f"Not looked at by any check here: {', '.join(p.no_spend)}. The channel checks read "
                      "spend, and these media or treatments have none. Check them by hand.",
                      columns=p.no_spend))
    theirs = competitors.set_as_media({c: name for name, cols in p.members.items() for c in cols})
    if theirs:
        out.append(_c("structure.competitor_media", "warn", competitors.warning(theirs), columns=theirs))
    month = d.dt.to_period("M")
    looks, bad_monthly = [], []
    for c in [p.outcome] + p.channels + p.controls + [m for m in p.monthly if m in df.columns]:
        if c not in df.columns or not np.issubdtype(df[c].dtype, np.number):
            continue
        per = df.groupby([df[p.geo], month])[c].nunique(dropna=False)
        constant = bool((per <= 1).all())
        if c in p.monthly:
            if not constant:
                bad_monthly.append(c)
        elif constant and df.groupby(month)[c].first().nunique() > 1:
            looks.append(c)
    if looks or bad_monthly:
        parts = []
        if looks:
            parts.append(f"{', '.join(map(_label, looks))} only change{'s' if len(looks) == 1 else ''} "
                         "once a month: monthly data spread over weeks. Declare it under diagnosis.monthly "
                         "if that is right")
        if bad_monthly:
            parts.append(f"{', '.join(map(_label, bad_monthly))} {'is' if len(bad_monthly) == 1 else 'are'} "
                         "declared monthly but change within a month")
        out.append(_c("structure.monthly_columns", "warn", "; ".join(parts) + ".",
                      looks_monthly=looks, declared_but_weekly=bad_monthly))
    else:
        out.append(_c("structure.monthly_columns", "pass", "No column looks monthly unless declared."))

    n = len(dates)
    if n < HISTORY_BLOCK:
        st, tier = "block", "too short (under a year): seasonality can't be told from media"
    elif n < HISTORY_RECOMMENDED:
        st, tier = "warn", "usable but short (under two years): one year of seasonality to learn from"
    elif n < HISTORY_IDEAL:
        st, tier = "pass", "recommended (two years or more)"
    else:
        st, tier = "pass", "ideal (three years or more)"
    out.append(_c("structure.history", st, f"{n} weeks of history: {tier}.", weeks=n))

    if p.currency:
        out.append(_c("structure.currency", "pass", f"Money is in {p.currency}.", currency=p.currency))
    else:
        out.append(_c("structure.currency", "warn",
                      "No currency is set: set `currency` in the config so ROI is read in the right units."))

    dup = df.duplicated([p.date, p.geo])
    if p.national:
        rows = df.loc[dup, p.date].astype(str).tolist()
        out.append(_c("structure.duplicates", "block",
                      f"{count(len(rows), 'repeated week')}, e.g. {', '.join(rows[:3])}."
                      + (" National data has one row per week; if the file is by region, name its region "
                         "column (rapid-mmm init --geo COLUMN)." if p.geo == NATIONAL else ""),
                      repeated=len(rows), rows=rows[:20]) if rows
                   else _c("structure.duplicates", "pass", "No repeated weeks."))
    elif dup.any():
        rows = df.loc[dup, [p.geo, p.date]].astype(str).agg(" ".join, axis=1).tolist()
        out.append(_c("structure.duplicates", "block",
                      f"{count(int(dup.sum()), 'repeated geo-week row')}, e.g. {', '.join(rows[:3])}.",
                      repeated=len(rows), rows=rows[:20]))
    else:
        out.append(_c("structure.duplicates", "pass", "No repeated geo-weeks."))

    out.append(_gaps(p, d, steps, misdated="date" in cadence["details"]))

    used = [p.outcome] + p.channels + p.controls
    nan = {c: int(df[c].isna().sum()) for c in used if c in df.columns and df[c].isna().any()}
    # A negative figure in one of a channel's columns, which their total can hide.
    below = {c: {m: rows for m in p.members.get(c) or [c]
                 if m in df.columns and (rows := p.own.get(m, df[m]) < 0).any()} for c in p.channels}
    neg = {c: int(np.logical_or.reduce(list(cols.values())).sum()) for c, cols in below.items() if cols}
    below_in = {c: {m: int(rows.sum()) for m, rows in below[c].items()} for c in neg}
    bad_y, neg_y = int((df[p.outcome] <= 0).sum()), int((df[p.outcome] < 0).sum())
    # Which of a channel's columns the values are missing from: the channel's
    # own name isn't always a column the reader has. Every column is counted,
    # one with the channel's name too, since the finding gives no total.
    parts_of = {c: {m: int(rows.sum()) for m in p.members.get(c) or []
                    if m in df.columns and (rows := p.own.get(m, df[m]).isna()).any()} for c in nan}
    parts_of = {c: v for c, v in parts_of.items() if v and list(p.members[c]) != [c]}

    def _where(c: str, k: int, cols: dict[str, int] | None) -> str:
        if not cols or len(p.members[c]) == 1:
            return f"{_label(c)} ({count(k, 'row')})"
        # No total: a row can be in two of the columns, so the counts wouldn't add up to it.
        first, *rest = cols.items()
        return f"{_label(c)} (" + ", ".join([f"{count(first[1], 'row')} in column {first[0]}",
                                             *(f"{n} in column {m}" for m, n in rest)]) + ")"
    if nan or neg or bad_y:
        parts = ([f"empty values in {', '.join(_where(c, k, parts_of.get(c)) for c, k in nan.items())}"] if nan else []) + \
                ([f"negative spend in {', '.join(_where(c, k, below_in.get(c)) for c, k in neg.items())}"] if neg else []) + \
                ([f"negative {p.outcome} in {count(neg_y, 'row')}"] if neg_y else []) + \
                ([f"{p.outcome} of zero in {count(bad_y - neg_y, 'row')}"] if bad_y > neg_y else [])
        said, cells, by_row = "Bad values: " + "; ".join(parts) + ".", _bad_cells(p), {}
        for c in cells:
            by_row.setdefault(c["row"], []).append(f"{c['column']}: {c['value'] or 'empty'}")
        where = missing_weeks.some(f"row {row} ({missing_weeks.some(these)})" for row, these in by_row.items())
        out.append(_c("structure.values", "block", f"{said} See {where}.", without_figures=said, cells=cells,
                      empty=nan, empty_columns=parts_of, negative_spend=neg,
                      outcome=p.outcome, outcome_not_positive=bad_y, outcome_negative=neg_y, rows=len(df)))
    else:
        out.append(_c("structure.values", "pass", "No empty, negative or non-positive values."))

    nat = df.groupby(p.date)[p.channels].sum().sort_index()
    none, runs = [], {}
    for c in p.channels:
        on = (nat[c] > 0).to_numpy()
        if not on.any():
            none.append(c)
            continue
        best = cur = 0
        for x in on:
            cur = 0 if x else cur + 1
            best = max(best, cur)
        if best >= ZERO_RUN_WEEKS:
            runs[c] = best
    if none:
        out.append(_c("structure.zero_spend", "block",
                      f"{', '.join(map(_label, none))} never spend{'s' if len(none) == 1 else ''}: drop "
                      "the column.", no_spend=none, longest_dark_run=runs))
    elif runs:
        out.append(_c("structure.zero_spend", "warn",
                      "Long dark runs: " + ", ".join(f"{_label(c)} spends nothing for {k} weeks in a row"
                                                     for c, k in runs.items())
                      + f" ({ZERO_RUN_WEEKS}+ weeks). A channel that starts, stops or pauses for half a "
                        "year is measured on part of the history only.", longest_dark_run=runs))
    else:
        out.append(_c("structure.zero_spend", "pass",
                      f"No channel is dark for {ZERO_RUN_WEEKS} weeks in a row."))
    if p.problems and not any(c["status"] == "block" for c in out):
        # The checks above look at the outcome, spend and controls. Every engine
        # also refuses an empty population, say, so the check can't pass it.
        out.append(_c("structure.file", "block", " ".join(e.what for e in p.problems)))
    return out + contents.blocking(p)


def contents_check(p: Panel, structure: list[dict]) -> list[dict]:
    """What is inside the file: the rules that warn (``contents``)."""
    dark = next(c["details"].get("longest_dark_run") or {} for c in structure if c["check"] == "structure.zero_spend")
    return contents.warnings(p, dark=dark, short_history=HISTORY_RECOMMENDED, label=_label)


# ------------------------------------------------------------- 2. anomalies

def anomaly_check(p: Panel) -> list[dict]:
    df = p.df
    drivers = [c for c in p.drivers if c in df.columns]
    absent = [c for c in p.drivers if c not in df.columns]
    # The rule takes out what every region did in the same week, so with one
    # region nothing is left to look at: a tenfold week used to pass (v0.12).
    if df[p.geo].nunique() < 2:
        reason = (("the data are national" if p.geo == NATIONAL else "the data have one region")
                  + ", and the rule compares each region with the others in the same week")
        return [_c("anomalies", "not applicable",
                   "There is one series, so no other region to compare a week with. Each week is compared with the "
                   "ones around it instead (contents.outcome).",
                   ran=False, reason=reason, empty={}, outcome_not_positive=0)]
    # The rule regresses the outcome on the drivers, so it can't run with an
    # empty value in any of them. Which of the two answers it gives depends
    # on whether structure.values has already said so:
    # - the outcome and the controls are its columns, and it blocks on them,
    #   so here the check is "not applicable" behind that block;
    # - a declared driver that isn't a control (OSA, distribution) is in no
    #   structure check. The fit doesn't read it, so it doesn't block, but
    #   the check not running is a finding of its own: a warning, which the
    #   verdict counts. It used to be "not applicable", which the verdict
    #   ignores, and the data read "ready" with no look for anomalous weeks.
    empty = {c: int(df[c].isna().sum()) for c in [p.outcome] + drivers if df[c].isna().any()}
    bad_y = int((df[p.outcome] <= 0).sum())
    if empty or bad_y:
        named = ", ".join(f"{_label(c)} ({k} empty)" for c, k in empty.items())
        reason = "; ".join(([f"empty values in {named}"] if empty else [])
                           + ([f"{count(bad_y, 'row')} with zero or negative {p.outcome}"] if bad_y else []))
        details = dict(ran=False, reason=reason, empty=empty, outcome_not_positive=bad_y)
        only_drivers = [c for c in empty if c != p.outcome and c not in p.controls]
        if not bad_y and len(only_drivers) == len(empty):
            return [_c("anomalies", "warn",
                       f"The anomaly check couldn't run: {reason}. The rule compares each week with "
                       "what the known drivers predict, so it needs every one of them in every row. "
                       "Fill the values in, or take the column out of the declared drivers; until "
                       "then no anomalous week has been looked for.", **details)]
        return [_c("anomalies", "not applicable", "Fix the bad values first (structure.values).",
                   **details)]
    run = anomalies.detect(df[[p.date, p.geo, p.outcome] + drivers].rename(
        columns={p.date: "date", p.geo: "geo", p.outcome: "revenue"}), drivers)
    explained, flagged = [], []
    idx = df.set_index([p.geo, p.date])
    # Only a driver the user declared (diagnosis.drivers: OSA, distribution...)
    # can explain an event, and only a low one: a stock-out lowers sales.
    declared = [d for d in p.declared_drivers if d in drivers and df[d].nunique() > 2]
    for e in run["events"]:
        why = [d for d in declared
               if e["direction"] == "low"
               and idx.loc[(e["geo"], e["first_week"]), d] <= df[d].quantile(DRIVER_LOW_QUANTILE)]
        (explained if why else flagged).append({**{k: e[k] for k in ("geo", "first_week", "last_week",
                                                                    "direction")},
                                                "weeks": len(e["weeks"]),
                                                "largest_residual_pct": max((w["residual_pct"] for w in e["weeks"]),
                                                                            key=abs),
                                                **({"explained_by": why} if why else {})})
    # Events the readiness questionnaire expected (business events, dated data
    # quirks) stay flagged, since they still need masking, but are named as expected.
    for e in flagged:
        why = questionnaire.expected_for(e, p.readiness.expected)
        if why:
            e["expected"] = why
    entries = ["low-osa-weeks-flagged-as-anomalies"] if explained else []
    details = dict(ran=True, rule=run["rule"], drivers=drivers, events=flagged, explained=explained,
                   largest_unflagged_abs_z=run["largest_unflagged_abs_z"],
                   **({"drivers_not_in_data": absent} if absent else {}))
    without = (f" It ran without {', '.join(absent)}, which the config declares as a driver and the data "
               "don't have: correct the name and run it again." if absent else "")
    if not flagged:
        one = len(explained) == 1
        note = (f" {count(len(explained), 'event')} {'falls' if one else 'fall'} in weeks where a known "
                f"driver is at its lowest and {'is' if one else 'are'} explained by it." if explained else "")
        return [_c("anomalies", "warn" if absent else "pass",
                   "No unexplained anomalous geo-weeks." + note + without, entries, **details)]
    words = "; ".join(f"{e['geo']} {e['first_week']}"
                      + (f" to {e['last_week']}" if e["weeks"] > 1 else "")
                      + f" ({e['direction']}, {e['largest_residual_pct']:+.0f}%"
                      + (f"; expected: {', '.join(e['expected'])}" if e.get("expected") else "") + ")"
                      for e in flagged)
    n_exp = sum(bool(e.get("expected")) for e in flagged)
    advice = ("Check each against the business's records; if it is a data error or a one-off, mask those "
              "geo-weeks" if n_exp < len(flagged) else
              "The readiness questionnaire expected every one: mask those geo-weeks")
    return [_c("anomalies", "warn",
               f"{count(len(flagged), 'anomalous event')} the known drivers don't explain: {words}. {advice} "
               "(exclude_geo_weeks) rather than let the model explain them with media." + without,
               entries, expected=n_exp, **details)]


# ------------------------------------------------------------- 3. identifiability

def _below_limit(value: float, limit: float, usual: str, finer: str) -> str:
    """Show an extra decimal if a flagged value would round up to its limit."""
    for spec in (usual, finer):
        shown = format(value, spec)
        if shown != format(limit, spec):
            return shown
    return f"just under {format(limit, usual)}"


def identifiability(p: Panel, dc: dict) -> list[dict]:
    ch, out = dc["channels"], []
    bad = {c: v["spend_levels"] for c, v in ch.items() if v["shape"] == "not identifiable"}
    out.append(_c("identifiability.spend_levels", "warn" if bad else "pass",
                  ("Too few spend levels to learn a response curve: "
                   + ", ".join(f"{_label(c)} ({v['levels']} levels spanning {v['range'] or 0:.1f}x)"
                               for c, v in bad.items())
                   + " (needs 4 levels spanning 2x). Its curve shape will come from the prior; "
                     "set a prior on it or vary its spend.") if bad
                  else "Every channel runs at 4 or more spend levels spanning 2x or more.",
                  spend_levels={c: v["spend_levels"] for c, v in ch.items()}, flagged=list(bad)))
    rare = {c: round(v["national_weeks_on"] / v["weeks"], 3) for c, v in ch.items()
            if v["national_weeks_on"] / v["weeks"] < MIN_ON_AIR_SHARE}
    out.append(_c("identifiability.weeks_on_air", "warn" if rare else "pass",
                  ("Rarely on air: "
                   + ", ".join(f"{_label(c)} in {_below_limit(s, MIN_ON_AIR_SHARE, '.0%', '.1%')} of weeks"
                               for c, s in rare.items())
                   + f" (under {MIN_ON_AIR_SHARE:.0%}). Its effect rests on a handful of weeks.") if rare
                  else f"Every channel is on air in {MIN_ON_AIR_SHARE:.0%} of weeks or more.",
                  on_air_share={c: round(v["national_weeks_on"] / v["weeks"], 3) for c, v in ch.items()},
                  flagged=list(rare)))
    flat = {c: v["within_geo_cv_on_air"] for c, v in ch.items()
            if v["within_geo_cv_on_air"] == v["within_geo_cv_on_air"]
            and v["within_geo_cv_on_air"] < MIN_WITHIN_GEO_CV}
    out.append(_c("identifiability.within_region", "warn" if flat else "pass",
                  (f"Little week-to-week variation{p.inside} when on air: "
                   + ", ".join(f"{_label(c)} (cv {_below_limit(v, MIN_WITHIN_GEO_CV, '.2f', '.3f')})"
                               for c, v in flat.items())
                   + f" (under {MIN_WITHIN_GEO_CV:.2f}). Its effect is learnt from on/off switches only.")
                  if flat else ("Every channel varies from week to week while on air." if p.national
                                else "Every channel varies within regions while on air."),
                  within_geo_cv={c: v["within_geo_cv_on_air"] for c, v in ch.items()}, flagged=list(flat)))
    stats = signals.flighting_stats(p.df.to_dict("records"), date=p.date, outcome=p.outcome,
                                    spend_columns=p.channels)
    ft = signals.flight_timing(stats)
    out.append(_c("identifiability.flight_timing", "warn" if ft["fired"] else "pass",
                  ("Flights run in high-sales weeks: "
                   + ", ".join(f"{_label(c)}'s on-air weeks sell {r - 1:.0%} more"
                               for c, r in ft["values"]["outcome_ratio"].items())
                   + ". A model may credit the flight with sales the season brought.") if ft["fired"]
                  else "No flighted channel runs mainly in high-sales weeks.",
                  ["flighted-channels-run-in-high-weeks"] if ft["fired"] else [],
                  outcome_ratio={c: s["outcome_ratio"] for c, s in stats.items()},
                  flagged=list(ft["values"]["outcome_ratio"]) if ft["fired"] else []))
    return out


# ------------------------------------------------------------- 4. collinearity

def _adstock(df: pd.DataFrame, cols: list[str], geo: str, date: str, decay: float) -> pd.DataFrame:
    df = df.sort_values([geo, date])
    out = pd.DataFrame(index=df.index, columns=cols, dtype=float)
    for _, g in df.groupby(geo):
        x = g[cols].to_numpy(float)
        a = np.zeros_like(x)
        for t in range(len(x)):
            a[t] = x[t] + (decay * a[t - 1] if t else 0.0)
        out.loc[g.index] = a
    return out.loc[df.index]


def _shared(df: pd.DataFrame, c: str, date: str) -> float:
    x = df[c].astype(float)
    tot = float(((x - x.mean()) ** 2).sum())
    wk = x.groupby(df[date]).transform("mean")
    return float(((wk - x.mean()) ** 2).sum() / tot) if tot > 0 else float("nan")


def collinearity(p: Panel, dc: dict) -> list[dict]:
    df, chs, out = p.df.sort_values([p.geo, p.date]), p.channels, []
    vif = dc["vif_over_10"]
    out.append(_c("collinearity.vif", "warn" if vif else "pass",
                  (f"Variance inflation over {MAX_VIF:g}{p.inside}: "
                   + ", ".join(f"{_label(c)} ({dc['vif_within_geo'][c]})" for c in vif)
                   + ". The other inputs predict these channels almost exactly.") if vif
                  else f"No channel's variance inflation is over {MAX_VIF:g}.",
                  vif_within_geo=dc["vif_within_geo"]))

    ad = _adstock(df, chs, p.geo, p.date, ADSTOCK_DECAY)
    ad[p.geo], ad[p.date] = df[p.geo], df[p.date]
    w_ad = ad[chs] - ad.groupby(p.geo)[chs].transform("mean")
    corr_w = w_ad.corr()
    corr_n = ad.groupby(p.date)[chs].sum().corr()
    raw = {(q["a"], q["b"]): q for q in dc["correlated_pairs"]}
    pairs = []
    for i, a in enumerate(chs):
        for b in chs[i + 1:]:
            r_raw = raw.get((a, b)) or raw.get((b, a))
            ra_w, ra_n = float(corr_w.loc[a, b]), float(corr_n.loc[a, b])
            after = abs(ra_w) >= PAIR_WITHIN_R or abs(ra_n) >= PAIR_NATIONAL_R
            if not (r_raw or after):
                continue
            sa, sb = _shared(df, a, p.date), _shared(df, b, p.date)
            pairs.append({"a": a, "b": b,
                          "raw": {k: r_raw[k] for k in ("national", "within_geo")} if r_raw else None,
                          "after_carryover": {"national": round(ra_n, 3), "within_geo": round(ra_w, 3)},
                          "only_after_carryover": not r_raw,
                          "shared_across_regions": [round(sa, 3), round(sb, 3)],
                          "regions_cannot_separate": sa >= SHARED_VARIATION and sb >= SHARED_VARIATION})
    entries = []
    if pairs:
        entries.append("collinear-channels-swap-a-brand-effect")
        if signals.vif_misses_pairs(dc)["fired"]:
            entries.insert(0, "vif-passes-but-pairs-are-inseparable")

    def say(q):
        r = q["raw"] or q["after_carryover"]
        if p.national:          # one series, so one correlation
            return (f"{_label(q['a'])} and {_label(q['b'])} move together (r {r['national']:.2f}"
                    f"{', after carryover only' if q['only_after_carryover'] else ''})")
        s = (f"{_label(q['a'])} and {_label(q['b'])} move together (r {r['within_geo']:.2f} within regions, "
             f"{r['national']:.2f} nationally{', after carryover only' if q['only_after_carryover'] else ''})")
        if q["regions_cannot_separate"]:
            s += ", and the regions add little to tell them apart"
        return s
    pairs.sort(key=lambda q: -abs((q["raw"] or q["after_carryover"])["within_geo"]))
    more = len(pairs) - MAX_PAIRS_NAMED
    out.append(_c("collinearity.pairs", "warn" if pairs else "pass",
                  ("Pairs the data may not separate: " + "; ".join(map(say, pairs[:MAX_PAIRS_NAMED]))
                   + (f"; and {count(more, 'more pair')}" if more > 0 else "")
                   + (". With one series there are no regions to help tell them apart" if p.national else "")
                   + f". Options: {OPTIONS}.") if pairs
                  else "No pair of channels moves together, raw or after carryover.",
                  entries, pairs=pairs, adstock_decay=ADSTOCK_DECAY))

    # Raw spend that varies inside some region: spend that is the same every
    # week has a spread of 0, and dividing by it put NaN in the matrix.
    keep = [c for c in chs if df.groupby(p.geo)[c].nunique().max() > 1]
    wr = df[keep] - df.groupby(p.geo)[keep].transform("mean")
    z = (wr / wr.std()).to_numpy(float)
    sv = np.linalg.svd(z, compute_uv=False) if len(keep) > 1 else np.array([1.0, 1.0])
    cond = float(sv[0] / sv[-1]) if sv[-1] > 0 else float("inf")
    redundant, cond = cond > MAX_CONDITION, round(cond, 2)       # the text says what the details hold, so they round alike
    out.append(_c("collinearity.condition_number", "warn" if redundant else "pass",
                  (f"The channels together are close to redundant{p.inside} (condition number "
                   f"{cond:.0f}, over {MAX_CONDITION:g}): some mix of channels barely varies, so their "
                   "split is fragile.") if redundant
                  else f"Condition number {cond:.1f}: the channels vary independently enough.",
                  condition_number=cond))
    return out


# ------------------------------------------------------------- 5. confounding

def mediator_shares(df: pd.DataFrame, p: Panel, control: str, design: tuple) -> dict:
    """Each channel's Shapley share of the control's explained variance in the
    mediator regression (Phase 3 decision 12): a channel is one player (all
    its lag columns), a coalition is worth the R² of the within-region fit on
    its columns. Exact up to 12 channels, sampled above (2,000 orders, seed 0),
    which can take minutes (issue 156)."""
    from .. import grades

    ok, X, lags = design
    y = df.loc[ok, control].astype(float)
    y = (y - y.groupby(df.loc[ok, p.geo]).transform("mean")).to_numpy()
    cols = {c: [X.columns.get_loc(f"{c}_l{k}") for k in range(lags + 1)] for c in p.channels}
    Xn = X.to_numpy(float)

    def value(coalition) -> float:
        idx = [i for c in coalition for i in cols[c]]
        return panel.r2(y, Xn[:, idx])

    res = grades.shapley_shares(list(p.channels), value)
    out = {"r_squared": round(res["r2"], 4), "method": res["method"],
           "share": {c: round(v, 4) for c, v in res["share"].items()}}
    if "share_se" in res:
        out["share_se"] = {c: round(v, 4) for c, v in res["share_se"].items()}
    return out


def _adjusted(r_squared: float, rows: int, inputs: int) -> float | None:
    """Adjusted R² for one series, or None with fewer than MIN_ROWS_PER_INPUT
    rows for each input. The mediator rule fits five lags of every channel.
    Over many regions chance explains almost nothing; on one national series
    of two years, with six channels, it passed MEDIATOR_R2 for 49-83% of
    simulated controls that had nothing to do with media
    (scripts/mediator_chance.py). ``inputs`` is the design's rank: a channel
    with the same spend every week adds one input, not five."""
    if rows < MIN_ROWS_PER_INPUT * max(inputs, 1):
        return None
    return 1 - (1 - r_squared) * (rows - 1) / (rows - inputs - 1)


def confounding(p: Panel, dc: dict) -> list[dict]:
    df, out = p.df.sort_values([p.geo, p.date]), []
    df_ = signals.demand_following(dc, min_seasonal_share=SEASONAL_SHARE)
    hit = dict(df_["values"].get("seasonal_share") or {}) if df_["fired"] else {}
    temps = [c for c in p.controls if "temp" in c.lower()]
    temp_hit = {}
    if temps:
        w = panel.within(df, p.channels + temps, p.geo)
        for c in p.channels:
            for t in temps:
                r = float(np.corrcoef(w[c], w[t])[0, 1]) if w[c].std() > 0 and w[t].std() > 0 else 0.0
                if abs(r) >= TEMPERATURE_R:
                    temp_hit[c] = round(r, 3)
    found = [f"{_label(c)} ({s:.0%} of its spend follows the season)" for c, s in hit.items()] + \
            [f"{_label(c)} (r {r:.2f} with temperature{p.inside})" for c, r in temp_hit.items()
             if c not in hit]
    out.append(_c("confounding.demand_following", "warn" if found else "pass",
                  ("Spend that follows demand: " + ", ".join(found)
                   + ". A model will tend to credit these channels with sales the season brought; "
                     "check them against an experiment.") if found
                  else "No channel's spend mainly follows the season or temperature.",
                  ["demand-following-channel-over-credited"] if found else [],
                  seasonal_share={c: v["seasonal_share"] for c, v in dc["channels"].items()},
                  temperature_r=temp_hit,
                  flagged=list(hit) + [c for c in temp_hit if c not in hit]))

    # Each memory: media adstocked at `decay`, lagged 0..`lags` weeks; the best
    # R² over the memories is the control's.
    by_memory: dict[str, dict] = {}
    raw_r2: dict[str, dict] = {}            # national data: before the adjustment
    designs: dict[str, tuple] = {}
    for decay, lags in MEDIATOR_MEMORIES:
        ad = _adstock(df, p.channels, p.geo, p.date, decay)
        lagged = pd.concat([ad.groupby(df[p.geo]).shift(k).add_suffix(f"_l{k}") for k in range(lags + 1)],
                           axis=1)
        ok = lagged.notna().all(axis=1)
        X = lagged[ok] - lagged[ok].groupby(df.loc[ok, p.geo]).transform("mean")
        key = f"decay {decay:g}, lags 0-{lags}"
        designs[key] = (ok, X, lags)
        by_memory[key], raw_r2[key] = {}, {}
        inputs = int(np.linalg.matrix_rank(X.to_numpy(float))) if p.national and len(X) else 0
        for c in p.controls:
            y = df.loc[ok, c].astype(float)
            y = y - y.groupby(df.loc[ok, p.geo]).transform("mean")
            if not y.std() > 0:
                by_memory[key][c] = None
                continue
            share = panel.r2(y.to_numpy(), X.to_numpy(float))
            if p.national:
                raw_r2[key][c], share = round(share, 3), _adjusted(share, len(y), inputs)
            by_memory[key][c] = None if share is None else round(share, 3)
    r2s, best_memory = {}, {}
    for c in p.controls:
        vals = {k: v[c] for k, v in by_memory.items() if v[c] is not None}
        r2s[c] = max(vals.values()) if vals else None
        best_memory[c] = max(vals, key=vals.get) if vals else None
    declared = [c for c in p.controls if c in p.mediators]
    # One short series: a control that varies but has too few weeks for the
    # rule. Said, never passed over (a check that can't run isn't a pass).
    unjudged = [c for c in p.controls if r2s[c] is None and c not in declared
                and any(c in v for v in raw_r2.values())]
    sig = signals.mediator_controls(r2s, declared=declared, min_r_squared=MEDIATOR_R2)
    found = list((sig["values"].get("r_squared") or {}) if sig["fired"] else {})
    shares = {c: mediator_shares(df, p, c, designs[best_memory[c]])
              for c in dict.fromkeys(found + declared) if best_memory.get(c)}
    trade = ("With it as a control, media's effect through it (brand building, searches media prompted) is "
             "credited to the control and media are under-credited; left out, its other causes can bias "
             "media up. Options: leave it out and report total effects, keep it and report direct effects "
             "only, or model the pathway.")
    parts = []
    if found:
        parts.append(", ".join(f"{_label(c)} ({r2s[c]:.0%})" for c in found)
                     + f": media explain this share of {'its' if len(found) == 1 else 'their'} "
                       + ("week-to-week variation, after allowing for the number of inputs. " if p.national
                          else "variation within regions. ")
                     + f"{'It' if len(found) == 1 else 'Each'} {MEDIATOR_WORDING}"
                     + (". On a single series, a control that moves slowly, such as a price or the economy, "
                        "can also look this way by chance" if p.national else ""))
    if declared:
        parts.append(f"{', '.join(map(_label, declared))} {'is' if len(declared) == 1 else 'are'} declared "
                     "as sitting between media and sales")
    said = (". ".join(parts) + ". " + trade) if parts else "No control looks like a step between media and sales."
    if unjudged:
        few = (f"Too few weeks for this many channels to tell whether media drive "
               f"{', '.join(map(_label, unjudged))}: decide from what you know of the business.")
        said = f"{said} {few}" if parts else few
    out.append(_c("confounding.mediators", "warn" if found or unjudged else "pass", said,
                  ["control-is-a-mediator"] if parts else [],
                  r_squared=r2s, best_memory=best_memory, r_squared_by_memory=by_memory,
                  declared=declared, undeclared=found, threshold=MEDIATOR_R2,
                  mediator_shares=shares, **({"r_squared_unadjusted": raw_r2, "not_judged": unjudged}
                                            if p.national else {})))

    # What the readiness questionnaire says about how media is bought.
    al = p.readiness.aligned
    if al:
        w = panel.within(df, p.channels + [c for c in p.df.columns if c in
                                           {x for v in al.values() for x in v}], p.geo)
        parts, measured = [], {}
        for ch, with_ in al.items():
            bits = []
            for x in with_:
                if x == "season":
                    s = (dc["channels"].get(ch) or {}).get("seasonal_share")
                    bits.append("the season" + (f" ({s:.0%} of its spend follows it)" if s is not None else ""))
                elif x == "promotions":
                    bits.append("promotions")
                else:
                    r = float(np.corrcoef(w[ch], w[x])[0, 1]) if w[ch].std() > 0 and w[x].std() > 0 else 0.0
                    measured[f"{ch}~{x}"] = round(r, 3)
                    bits.append(f"{_label(x)} (r {r:.2f}{p.inside})")
            if bits:
                parts.append(f"{_label(ch)} with {' and '.join(bits)}")
        if parts:
            out.append(_c("confounding.declared_alignment", "warn",
                          "Flights planned alongside demand (readiness questionnaire): " + "; ".join(parts)
                          + ". The model can credit the channel with what the promotion or season did: keep "
                            "those drivers as controls, and treat the channel's estimate as an upper bound "
                            "until a test confirms it.",
                          ["demand-following-channel-over-credited"], aligned=al, within_geo_r=measured))
    return out


# ------------------------------------------------------------- 6. experiments

def experiments(p: Panel) -> list[dict]:
    folder = p.experiments
    recs = [json.loads(f.read_text(encoding="utf-8")) for f in sorted(folder.glob("*.json"))] \
        if folder and folder.is_dir() else []
    # Experiments listed in the readiness questionnaire, unless registered already.
    have = {r["id"] for r in recs}
    recs += [r for r in p.readiness.records if r["id"] not in have]
    if not recs:
        return [_c("experiments", "not applicable", "No experiments are registered.")]
    from .. import registry
    from ..analysis import planned_weeks
    data = {"outcome": p.outcome, "currency": p.currency}
    dates = [str(d) for d in p.dates]
    pos = {d: i for i, d in enumerate(dates)}
    tests = []
    for r in recs:
        if r.get("start_date") in pos:
            tests.append({"start": pos[r["start_date"]], "weeks": int(r["weeks"])})
    hol = [c for c in p.controls if "holiday" in c.lower()]
    skip_weeks = set()
    if hol:
        h = p.df.groupby(p.date)[hol].max().max(axis=1).reindex(p.dates)
        skip_weeks = {i for i, v in enumerate(h.to_numpy()) if v > 0}
    w = p.df.assign(t=p.df[p.date].astype(str).map(pos))
    out = []
    for r in recs:
        cid = f"experiments.{r['id']}"
        treat = (r.get("geos") or {}).get("treatment") or []
        geos = set(p.df[p.geo])
        if not treat or not set(treat) <= geos:
            out.append(_c(cid, "not applicable", "A readout check needs the test's treated regions, and the data "
                          "don't have them all.", treatment=treat))
            continue
        # Several treated regions (0.12.2) are read against the record's own
        # controls, the groups the readout compared; one, against every other
        # region, as before.
        listed = list((r.get("geos") or {}).get("control") or []) if len(treat) > 1 else []
        control = [g for g in listed if g in geos and g not in treat]
        where, whose = (treat[0], "region's") if len(treat) == 1 else (f"{len(treat)} regions", "regions'")
        if geos == set(treat):
            out.append(_c(cid, "warn", f"The readout of the test in {where} couldn't be checked: the data "
                          f"have no other region to compare {'it' if len(treat) == 1 else 'them'} with.",
                          treatment=treat))
            continue
        # Never against other regions in their place: that isn't what the
        # readout compared, and it could pass.
        if len(treat) > 1 and (not listed or len(control) < len(listed)):
            lost = ", ".join(str(g) for g in listed if g not in control)
            out.append(_c(cid, "warn", f"The readout of the test in {where} couldn't be checked: "
                          + (f"the data don't have all its control regions (missing: {lost})." if listed else
                             "its record names no control regions."), treatment=treat, control=listed))
            continue
        if r.get("start_date") not in pos:
            out.append(_c(cid, "warn", f"The test starts {r.get('start_date')}, outside the data's weeks.",
                          start=r.get("start_date")))
            continue
        start, weeks = pos[r["start_date"]], int(r["weeks"])
        measured = planned_weeks(r)
        if start + measured > len(dates):
            out.append(_c(cid, "warn", "The test's measured weeks run past the data's last week."))
            continue
        pre, post = readout.readout_weeks(tests, start, weeks, extra=measured - weeks,
                                          skip=lambda t: t in skip_weeks)
        pp = r.get("pre_period")
        if pp and pp.get("start_date") in pos and pp.get("end_date") in pos:
            pre, pre_source = list(range(pos[pp["start_date"]], pos[pp["end_date"]] + 1)), "record"
        else:
            pre_source = ("generic: the last 8 weeks in the 40 before the test, outside holiday weeks "
                          "and other tests' windows" + ("" if not pp else
                                                        " (the record's pre_period isn't in the data's weeks)"))
        own = r.get("channel")
        drivers = [c for c in p.channels if c != own] + p.controls + \
                  [m for m in p.mediators if m in p.df.columns and m not in p.controls]
        rc = readout.check(w, region=treat, start=start, pre=pre, post=post, drivers=drivers,
                           outcome=p.outcome, control=control or None)
        first = (r.get("history") or [{"record": r}])[0]["record"]
        measure = r.get("lift") or {}
        lift = (measure.get("pct") or {}).get("estimate")
        if lift is None and measure.get("estimate") is not None and not (
                registry.outcome_mismatch(r, data) or registry.currency_mismatch(r, data)):
            # analyze_experiment records the total lift only (0.12.2): over
            # what the treated regions would have made without the test, in
            # the test's own weeks (the analysis scales by the weeks before
            # it, so the two differ where sales moved in between).
            seen = float(w.loc[w[p.geo].isin(treat) & w["t"].between(start, start + measured - 1), p.outcome].sum())
            base = seen - float(measure["estimate"])
            lift = round(100 * float(measure["estimate"]) / base, 2) if base > 0 else None
        if lift is None:
            out.append(_c(cid, "not applicable", "The record has no percentage lift to compare with."))
            continue
        chk = {"window": {"readout": measured, "record": planned_weeks(first)},
               "lift_pct": lift, **rc}
        sig = signals.readout_confounded(chk)
        found = sig["values"].get("found") or []
        moved = [f"{_label(k)} (z {v:+.2f})" for k, v in (sig["values"].get("drivers_moved") or {}).items()]
        moved += [f"{_label(k)} was the same as in the other regions every week before the test and changed "
                  f"in it (by {v:+,.4g} a week)" for k, v in (rc.get("changed_from_flat") or {}).items()]
        unread = rc.get("not_checked") or []
        words = {"window_mismatch": (f"its measured window was revised from {chk['window']['record']} to "
                                     f"{measured} weeks: check the readout uses the current one"),
                 "pre_trend": (f"the test {whose} gap to the controls moved {rc['pre_gap_drift_pct']:+.2f}% "
                               f"before the test began, against a lift of {lift:+.2f}%"),
                 "driver_moved": (f"other drivers moved in the test region{'' if len(treat) == 1 else 's'}: "
                                  + ", ".join(moved))}
        name = f"The {_label(own or 'channel')} test in {where}"
        text = (f"{name} may measure more than the test: " + "; ".join(words[f] for f in found)
                + ". Check the readout before calibrating with it." if found
                else f"{name}: no sign that the readout measures more than the test"
                     + (" in what could be checked." if unread else "."))
        if unread:
            text += (f" {', '.join(map(_label, unread))} couldn't be checked: no values in the weeks before "
                     "or during the test.")
        out.append(_c(cid, "warn" if found or unread else "pass", text,
                      ["experiment-readout-confounded"] if found else [],
                      readout_weeks={"pre": pre, "post": post}, pre_period_source=pre_source,
                      **chk, found=found))
    return out


# ------------------------------------------------------------- 7. readiness questionnaire

NO_QUESTIONNAIRE = ("No readiness questionnaire (readiness.json next to the config): the metrics the marketing "
                    "aims to move are not declared. The automatic mediator rule misses slow brand stocks "
                    "(an awareness measure that builds over months), so a silent mediator check isn't a "
                    "clean bill. Answer the "
                    "questionnaire, at least its brand metrics, known drivers and business events.")


def readiness_check(p: Panel) -> list[dict]:
    rd = p.readiness
    if rd.path is None:
        return [_c("readiness.questionnaire", "warn", NO_QUESTIONNAIRE + (" " + "; ".join(rd.problems) + "."
                                                                         if rd.problems else ""),
                   problems=rd.problems, unanswered=rd.unanswered)]
    parts = []
    if rd.problems:
        parts.append("Answers that can't be used: " + "; ".join(rd.problems))
    if rd.unanswered:
        parts.append("Unanswered: " + ", ".join(q.replace("_", " ") for q in rd.unanswered)
                     + ("; brand metrics matter most, since the automatic mediator rule misses slow brand "
                        "stocks" if "brand_metrics" in rd.unanswered else ""))
    for q, cols in rd.not_controls.items():
        parts.append(f"{', '.join(map(_label, cols))} ({q.replace('_', ' ')}) "
                     f"{'is' if len(cols) == 1 else 'are'} not among the model's controls: add "
                     f"{'it' if len(cols) == 1 else 'them'}, or say why not")
    if rd.undated:
        parts.append("With no date, so not matched with any anomaly: " + "; ".join(
            f"{e['what']} ({e['source']})" for e in rd.undated)
            + ". Add first_week (and last_week) to use " + ("it" if len(rd.undated) == 1 else "them"))
    defs = [q for q in rd.quirks if q.get("kind") == "definition_change"]
    if defs:
        parts.append("Definition changes to handle before fitting: " + "; ".join(
            q["what"] + (f" ({q['first_week']})" if q.get("first_week") else "") for q in defs))
    used = []
    if rd.mediators:
        used.append(f"brand metrics {', '.join(map(_label, rd.mediators))} declared as mediators")
    if rd.drivers:
        used.append(f"known drivers {', '.join(map(_label, rd.drivers))} declared")
    if rd.expected:
        used.append(f"{count(len(rd.expected), 'dated event')} expected")
    if rd.records:
        used.append(f"{count(len(rd.records), 'experiment')} read")
    if rd.answers.get("decision"):
        used.append(f"decision: {rd.answers['decision']}")
    finding = ". ".join(parts) if parts else "Every question is answered and usable."
    if used:
        finding += ". Used: " + "; ".join(used)
    return [_c("readiness.questionnaire", "warn" if parts else "pass", finding.rstrip(".") + ".",
               file=rd.path and Path(rd.path).name, unanswered=rd.unanswered, problems=rd.problems,
               mediators=rd.mediators, drivers=rd.drivers, expected=rd.expected,
               experiments=[r["id"] for r in rd.records], not_controls=rd.not_controls,
               decision=rd.answers.get("decision"), quirks=rd.quirks,
               **({"undated": rd.undated} if rd.undated else {}))]
