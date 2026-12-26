"""Fit rapid-mmm's own hierarchical Bayesian MMM ("hb") in PyMC and export it.

    pip install -e ".[hb]"
    rapid-mmm-fit-hb --config hb_config.json --out results/hb
    rapid-mmm-export-hb --model results/hb/hb_model --out results/hb

The model, per geo g and week t, with the outcome scaled by each geo's mean:

    y[g,t] = intercept[g] + trend[g] * t + seasonality[t] + controls[g,t] . c
             + sum_c beta[g,c] * s_c(effective spend of c in g at t / scale[g,c])
             + sum_(a,b) gamma[a,b] * s_a(.) * s_b(.)             (declared pairs only)
             + noise[g]

- Channel effects: geometric adstock (normalised, carryover over l_max
  weeks), then logistic or Hill saturation, per channel. Geo effect sizes
  are partially pooled around a national effect:
  beta[g,c] = beta_channel[c] * exp(geo_sd[c] * z[g,c]).
- Creatives nested in channels: with spend per creative, a channel's
  effective spend is sum_k w_k * adstock(spend_k), where
  w_k = exp(delta_k) normalised so the channel's spend-weighted average is
  1, and delta_k = attributes_k . theta + residual_k. So a creative's
  effect is its channel's times w_k. Creatives with too little spend, too
  few active weeks or spend that moves with a sibling's are flagged and get
  no residual of their own: their effect is what their attributes predict.
- Synergies, only for pairs declared in the config: gamma * s_a * s_b on
  the two saturated series, gamma ~ Normal(0, interaction_prior_sd), a
  regularising prior centred on zero. Never searched for.
- Holdout weeks are left out of the likelihood but stay in the series, so
  carryover is right. Lift tests add a likelihood term: the model's weekly
  lift from x to x + delta_x in that geo must match delta_y +/- sigma.

ROI, curves and synergy lift are computed per posterior draw over the
analysis period (``analysis_period``, default all weeks) by switching
spend: each channel's spend times a multiplier, in every geo and week (or
one geo, for geo curves), creative mix held fixed.

Config parsing, creative flags and attribute design are standard library
and testable without PyMC; numpy and PyMC are imported only to fit or
export. The installed PyMC's API is checked before use.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import os
from collections import defaultdict
from pathlib import Path, PureWindowsPath

from . import regions
from .calibrate import pull_for_fit, stamp
from .data_changes import PROFILE, read_data, write_profile
from .errors import (
    InternalError,
    MissingExtra,
    UserFileNotFoundError,
    UserValueError,
    install_command,
    missing_extra,
    require_extra,
)
from .history import record_run
from .priors import ROI_PRIOR
from .export_common import (
    CONTRACTION_DRAWS,
    DEFAULT_MULTIPLIERS,
    MROI_MULTIPLIER,
    POSTERIOR_ROI_METHOD,
    _parse_date,
    data_fingerprint,
    export_weeks as shared_export_weeks,
    fit_stats,
    holdout_rows,
    parse_holdout,
    write_export,
)
from .experiment_config import (
    calibration_record,
    parse_experiment_calibration,
    parse_pymc_calibration,
    with_experiments,
)
from .experiment_config import flag as _flag
from .health_rules import fit_checks as _checks
from .health_rules import rhat_summary as shared_rhat_summary
from .textfiles import write_text

SATURATIONS = ("logistic", "hill")
MIN_PYMC = (5, 10)
# The sampler's target acceptance when a config gives none: the value every
# shipped config uses (raised from 0.9 on 2026-12-11; DECISIONS.md).
DEFAULT_TARGET_ACCEPT = 0.95
MIN_SPEND_SHARE = 0.02
MIN_ACTIVE_WEEKS = 8
MAX_SIBLING_CORR = 0.95
SYNERGY_APPROX_WARN = 0.05
EXPERIMENT_HOLDOUT_LEAK = (
    "Not a clean holdout: an in-model experiment's measured weeks overlap the holdout, so its "
    "readout (the outcome in held-out weeks) went into the fit (experiment_holdout_overlap).")


class PyMCNotAvailable(MissingExtra):
    """PyMC is missing, too old, or lacks an argument the hb engine uses."""


# ------------------------------------------------------- config (stdlib)

def parse_hb_config(config: dict, base_dir: str | Path | None = None) -> dict:
    """Validate an hb fit config. Returns a spec with resolved paths and,
    per spend column, its channel and creative (None for a plain channel)."""
    base = Path(base_dir) if base_dir else Path(".")

    def path(p):
        p = Path(p)
        return p if p.is_absolute() else base / p

    for key in ("csv_path", "date_column", "target_column"):
        if not config.get(key):
            raise UserValueError(
                what=f"hb config needs {key!r}; it is missing or empty.",
                why="an hb fit needs csv_path, date_column and target_column to read its data.",
                next_step=f"add {key!r} to the fit config.")
    columns: dict[str, tuple[str, str | None]] = {}
    for col, ch in (config.get("channel_columns") or {}).items():
        columns[col] = (str(ch), None)
    cr = config.get("creatives") or {}
    for col, pair in (cr.get("spend_columns") or {}).items():
        if col in columns:
            raise UserValueError(
                what=f"column {col!r} is both a channel and a creative column.",
                why="each spend column must be counted once, as a channel's or a creative's spend.",
                next_step=(f"remove {col!r} from channel_columns or from "
                           "creatives.spend_columns."))
        if not (isinstance(pair, (list, tuple)) and len(pair) == 2):
            raise UserValueError(
                what=f"creatives.spend_columns[{col!r}] must be [channel, creative]; got {pair!r}.",
                why="each creative spend column names its channel and the creative.",
                next_step=f'write it as "{col}": ["<channel>", "<creative>"].')
        columns[col] = (str(pair[0]), str(pair[1]))
    if not columns:
        raise UserValueError(
            what="hb config needs channel_columns and/or creatives.spend_columns; it has neither.",
            why="the model needs at least one spend column to measure.",
            next_step=('add channel_columns, mapping each spend column to its channel, e.g. '
                       '{"tv_spend": "tv"}.'))
    by_channel: dict[str, list[str]] = defaultdict(list)
    for col, (ch, crv) in columns.items():
        by_channel[ch].append(col)
    for ch, cols in by_channel.items():
        kinds = {columns[c][1] is None for c in cols}
        if len(kinds) > 1:
            raise UserValueError(
                what=(f"channel {ch!r} has both a channel column and creative columns "
                      f"({', '.join(cols)})."),
                why="its spend would be counted twice; give its spend either way, not both.",
                next_step=(f"keep {ch!r} in channel_columns or in creatives.spend_columns, "
                           "not in both."))
        if kinds == {True} and len(cols) > 1:
            raise UserValueError(
                what=f"channel {ch!r} has several channel columns ({', '.join(cols)}).",
                why="a channel has one spend column; split spend goes in creatives.",
                next_step=(f"use creatives: list each of {ch!r}'s columns under "
                           "creatives.spend_columns as [channel, creative], or map each "
                           "column to its own channel."))
    creatives = [columns[c][1] for c in columns if columns[c][1] is not None]
    if len(set(creatives)) != len(creatives):
        dupes = sorted({c for c in creatives if creatives.count(c) > 1})
        raise UserValueError(
            what=f"creative names must be unique; repeated: {', '.join(dupes)}.",
            why="results are reported per creative, so two creatives can't share a name.",
            next_step="give each creative in creatives.spend_columns its own name.")

    channels = sorted(by_channel)
    pairs = []
    for p in config.get("interactions") or []:
        if not (isinstance(p, (list, tuple)) and len(p) == 2):
            raise UserValueError(
                what=f"each interaction is a pair of channels, got {p!r}.",
                why="a synergy term links exactly two channels.",
                next_step='write interactions as a list of pairs, e.g. [["tv", "search"]].')
        a, b = str(p[0]), str(p[1])
        for c in (a, b):
            if c not in by_channel:
                raise UserValueError(
                    what=f"interaction names unknown channel {c!r}.",
                    why="an interaction's channels must be the model's channels.",
                    next_step=f"use channels from the config: {', '.join(channels)}.")
        if a == b:
            raise UserValueError(
                what=f"an interaction needs two different channels, got {a!r} twice.",
                why="a synergy is between two channels; a channel with itself is its own curve.",
                next_step=f"pair {a!r} with another channel, or remove the interaction.")
        if {a, b} in [set(q) for q in pairs]:
            raise UserValueError(
                what=f"interaction {a} x {b} is declared twice.",
                why="each pair gets one synergy term, whichever order it's written in.",
                next_step=f"remove the second {a} x {b} entry from interactions.")
        pairs.append((a, b))

    spec_in = config.get("model_spec") or {}
    sat = spec_in.get("saturation", "logistic")
    if sat not in SATURATIONS:
        raise UserValueError(
            what=f"model_spec.saturation must be one of {SATURATIONS}, got {sat!r}.",
            why="hb fits those saturation curves only.",
            next_step=f"set model_spec.saturation to one of {', '.join(SATURATIONS)}.")
    l_max = int(spec_in.get("l_max", 8))
    if not 1 <= l_max <= 52:
        raise UserValueError(
            what=f"model_spec.l_max must be between 1 and 52 weeks; it is {l_max}.",
            why="l_max is how many weeks carryover lasts, from 1 week to a year.",
            next_step="set model_spec.l_max between 1 and 52 (the default is 8).")
    k = int(spec_in.get("yearly_seasonality", 2))
    if k < 0:
        raise UserValueError(
            what=f"model_spec.yearly_seasonality must be >= 0; it is {k}.",
            why="it counts the yearly Fourier terms, so 0 turns them off.",
            next_step="set model_spec.yearly_seasonality to 0 or more (the default is 2).")
    gsd = float(spec_in.get("interaction_prior_sd", 0.1))
    if gsd <= 0:
        raise UserValueError(
            what=f"model_spec.interaction_prior_sd must be positive; it is {gsd}.",
            why="it is the spread of the synergy prior.",
            next_step="set model_spec.interaction_prior_sd above 0 (the default is 0.1).")

    period = config.get("analysis_period")
    if period is not None:
        if not (isinstance(period, (list, tuple)) and len(period) == 2):
            raise UserValueError(
                what=f"analysis_period must be [start, end]; got {period!r}.",
                why="the analysis period is one date range.",
                next_step='write it as ["YYYY-MM-DD", "YYYY-MM-DD"], or leave it out for all weeks.')
        period = [_parse_date(period[0], "analysis_period"),
                  _parse_date(period[1], "analysis_period")]
        if period[0] > period[1]:
            raise UserValueError(
                what=f"analysis_period starts after it ends ({period[0]} to {period[1]}).",
                why="the start date must be on or before the end date.",
                next_step="swap the two dates in analysis_period.")
    holdout = parse_holdout(config.get("holdout"))
    if holdout is not None and "dates" not in holdout:
        raise UserValueError(
            what="hb needs a date holdout ({'dates': [[start, end], ...]}).",
            why="hb holds out whole weeks, so carryover stays right; it has no random holdout.",
            next_step=('set holdout to {"dates": [["YYYY-MM-DD", "YYYY-MM-DD"]]}, or remove it.'))
    tests, cal_notes = parse_pymc_calibration(config.get("calibration"))
    for t in tests:
        if t["channel"] not in by_channel:
            raise UserValueError(
                what=f"calibration names unknown channel {t['channel']!r}.",
                why="a lift test's channel must be one of the model's channels.",
                next_step=f"use channels from the config: {', '.join(channels)}.")
    synergy_tests = parse_synergy_calibration(config.get("synergy_calibration"), pairs)
    experiments = parse_experiment_calibration(config.get("experiment_calibration"), by_channel)
    sampling = {"chains": 4, "draws": 1000, "tune": 1000,
                "target_accept": DEFAULT_TARGET_ACCEPT, "seed": 0,
                "cores": None, "nuts_sampler": "pymc", **(config.get("sampling") or {})}
    return {
        "csv_path": path(config["csv_path"]),
        "date_column": config["date_column"], "target_column": config["target_column"],
        "geo_column": config.get("geo_column"),
        "controls": list(config.get("control_columns") or []),
        "columns": columns, "channels": channels,
        "creatives": {
            "attributes_csv": path(cr["attributes_csv"]) if cr.get("attributes_csv") else None,
            "reference_levels": dict(cr.get("reference_levels") or {}),
            "min_spend_share": float(cr.get("min_spend_share", MIN_SPEND_SHARE)),
            "min_active_weeks": int(cr.get("min_active_weeks", MIN_ACTIVE_WEEKS)),
            "max_sibling_corr": float(cr.get("max_sibling_corr", MAX_SIBLING_CORR)),
        },
        "interactions": pairs,
        "model_spec": {"saturation": sat, "l_max": l_max, "yearly_seasonality": k,
                       "interaction_prior_sd": gsd,
                       "geo_pooling_sd": float(spec_in.get("geo_pooling_sd", 0.2)),
                       "saturation_prior": _saturation_prior(spec_in, sat),
                       "effect_prior": _effect_prior(spec_in, sat),
                       "adstock_prior": dict(spec_in.get("adstock_prior") or {}),
                       "roi_prior_sigma": _spread(spec_in, "roi_prior_sigma", ROI_PRIOR_SIGMA),
                       "half_saturation_sdlog": _spread(spec_in, "half_saturation_sdlog",
                                                        HALF_SAT_SDLOG),
                       "baseline": _baseline(spec_in)},
        "exclude_geo_weeks": _geo_weeks(config, "exclude_geo_weeks"),
        "event_geo_weeks": _geo_weeks(config, "event_geo_weeks"),
        "prior_gate": bool(config.get("prior_gate", False)),
        "analysis_period": period, "holdout": holdout,
        "calibration": tests, "calibration_notes": cal_notes, "sampling": sampling,
        "synergy_calibration": synergy_tests, "experiment_calibration": experiments,
        "experiment_holdout_overlap": _flag(config, "experiment_holdout_overlap"),
        # hb doesn't use it; kept so regions.check_config sees the regions it names.
        "roas_calibration": config.get("roas_calibration"),
    }


def experiment_arrays(tests: list[dict], data: dict, allow_holdout: bool = False) -> list[dict]:
    """Per in-model experiment, the arrays its prediction needs: for the
    channel in the treated geos over the measured weeks, the lagged spend
    as in the data (L, geos, weeks) and the same with the change undone
    (the data's spend less ``delta_x`` in the test weeks).

    A test whose measured weeks overlap the holdout is refused: its readout
    measured the outcome in held-out weeks, so it would leak them into the
    fit. ``allow_holdout`` (the config's ``experiment_holdout_overlap``)
    lets it in, and the export then marks the holdout as not clean."""
    import numpy as np

    out = []
    dates, geos, L = data["dates"], data["geos"], data["l_max"]
    for i, t in enumerate(tests):
        where = f"experiment {t.get('experiment', i + 1)} ({t['channel']})"
        c = data["channels"].index(t["channel"])
        cols = [j for j, col in enumerate(data["spend_cols"])
                if data["columns"][col][0] == t["channel"]]
        if any(data["columns"][data["spend_cols"][j]][1] is not None for j in cols):
            raise UserValueError(
                what=f"{where}: the channel has creative columns.",
                why="an in-model experiment on a channel with creatives isn't built.",
                next_step=(f"leave this test out of experiment_calibration, or give "
                           f"{t['channel']!r}'s spend as one channel column."))
        if t["start_date"] not in dates:
            raise UserValueError(
                what=f"{where}: start_date {t['start_date']} is not one of the data's weeks.",
                why="the test is simulated week by week on the data's own weeks.",
                next_step=(f"set start_date to the data's week that contains the test's first "
                           f"day (the data runs {dates[0]} to {dates[-1]})."))
        t0 = dates.index(t["start_date"])
        if t0 + t["measured_weeks"] > len(dates):
            raise UserValueError(
                what=f"{where}: its measured weeks run past the data's last week ({dates[-1]}).",
                why="the data must cover the test and its cool-down.",
                next_step=("add the later weeks to the data, or shorten measured_weeks to the "
                           "weeks the data covers."))
        missing = [g for g in t["delta_x"] if g not in geos]
        if missing:
            raise UserValueError(
                what=f"{where}: delta_x names geo(s) {missing} not in the data.",
                why=f"the data's geos are {', '.join(geos)}.",
                next_step="name delta_x's geos exactly as the data's geo column spells them.")
        gi = np.array([geos.index(g) for g in t["delta_x"]])
        tm = np.arange(t0, t0 + t["measured_weeks"])
        act = data["lagged"][:, cols].sum(axis=1)[:, gi]                     # L,Gt,T
        d = np.zeros((len(gi), len(dates)))
        d[:, t0:t0 + t["weeks"]] = -np.array([t["delta_x"][g] for g in t["delta_x"]])[:, None]
        lag_d = np.zeros((L, *d.shape))
        for lag in range(L):
            lag_d[lag, :, lag:] = d[:, :len(dates) - lag]
        cf = act + lag_d
        if np.any(cf[:, :, tm] < -1e-9):
            raise UserValueError(
                what=f"{where}: undoing the change gives negative spend.",
                why=("the data's spend is the spend with the change, so the model undoes "
                     "delta_x to simulate the test; a cut written as an increase goes below zero."),
                next_step=("check delta_x's sign: negative for a cut or go-dark, positive for "
                           "an increase, and no larger than the spend in the test weeks."))
        in_holdout = bool((~np.asarray(data["train"], bool))[tm].any())
        if in_holdout and not allow_holdout:
            raise UserValueError(
                what=f"{where}: its measured weeks overlap the holdout.",
                why="its readout would leak held-out outcomes into the fit.",
                next_step=('move the holdout, leave the test out, or set '
                           '"experiment_holdout_overlap": true (the holdout is then marked '
                           "not clean)."))
        out.append({"c": c, "gi": gi, "tm": tm, "lag_act": act[:, :, tm], "lag_cf": cf[:, :, tm],
                    "sc": data["scale"][c, gi], "lift": t["lift"], "sigma": t["sigma"],
                    "in_holdout": in_holdout})
    return out


def experiment_lift(xp, data: dict, params: dict, test: dict, sats=None):
    """The model's prediction of an experiment's lift, in outcome units: the
    channel's effect (and any declared synergy with it) with the data's
    spend, less the same with the change undone, summed over the treated
    geos and measured weeks. ``sats``: the (C,G,T) saturated series, needed
    when the channel has a declared synergy. Works on numpy and PyTensor."""
    c, gi, tm = test["c"], test["gi"], test["tm"]
    wl = adstock_weights(xp, params["alpha"], data["l_max"])[c]                   # L
    s = {}
    for k in ("act", "cf"):
        x = xp.tensordot(wl, test[f"lag_{k}"], axes=1) / test["sc"][:, None]     # Gt,Tm
        s[k] = saturate(xp, x, params, data["saturation"], c)
    diff = s["act"] - s["cf"]
    lift = params["beta"][gi, c][:, None] * diff
    for q, (a, b) in enumerate(data["interactions"]):
        if c in (a, b):
            if sats is None:
                raise InternalError("the channel has a declared synergy: pass the saturated series")
            other = b if a == c else a
            lift = lift + params["gamma"][q] * diff * sats[other][gi][:, tm]
    return (data["ymean"][gi][:, None] * lift).sum()


def parse_synergy_calibration(tests: list | None, pairs: list[tuple[str, str]]) -> list[dict]:
    """Registered 2x2 factorial results (registry.synergy_test's shape):
    ``channels`` [A, B], ``geos`` (where both were changed), ``spend_a`` and
    ``spend_b`` ([x, delta_x], each mapping geo to weekly spend),
    ``lift_per_week`` and ``sigma_per_week``. A pair must be declared in
    ``interactions``: without a synergy term there's nothing to calibrate."""
    if not tests:
        return []
    out = []
    for i, t in enumerate(tests):
        where = f"synergy_calibration[{i}]"
        for k in ("channels", "geos", "spend_a", "spend_b", "lift_per_week", "sigma_per_week"):
            if k not in t:
                raise UserValueError(
                    what=f"{where} is missing {k}.",
                    why=("a factorial result needs channels, geos, spend_a, spend_b, "
                         "lift_per_week and sigma_per_week."),
                    next_step=f"add {k} to {where} from the registered test.")
        a, b = t["channels"]
        if (a, b) in pairs:
            flip = False
        elif (b, a) in pairs:
            flip = True
        else:
            raise UserValueError(
                what=f"{where}: {a} x {b} isn't a declared interaction.",
                why="without a synergy term there's nothing to calibrate.",
                next_step=f'add it to interactions to calibrate it: ["{a}", "{b}"].')
        if float(t["sigma_per_week"]) <= 0:
            raise UserValueError(
                what=f"{where}.sigma_per_week must be positive; it is {t['sigma_per_week']}.",
                why="it is the test's uncertainty per week, which is never zero.",
                next_step=f"copy {where}.sigma_per_week from the test's readout.")
        sa, sb = t["spend_a"], t["spend_b"]
        if flip:
            a, b, sa, sb = b, a, sb, sa
        out.append({"channels": [a, b], "geos": list(t["geos"]),
                    "spend_a": [dict(sa[0]), dict(sa[1])], "spend_b": [dict(sb[0]), dict(sb[1])],
                    "lift_per_week": float(t["lift_per_week"]),
                    "sigma_per_week": float(t["sigma_per_week"]),
                    **{k: t[k] for k in ("experiment", "revision", "start_date", "end_date")
                       if k in t}})
    return out


def read_panel(spec: dict) -> dict:
    """The CSV as a geo x week panel of plain lists. Without a geo column,
    one geo called "national"."""
    path = spec["csv_path"]
    with open(path, newline="", encoding="utf-8-sig") as f:
        raw = list(csv.DictReader(f))
    if not raw:
        raise UserValueError(
            what=f"{path} has no rows.",
            why="the fit needs the weekly data, one row per geo and week.",
            next_step="check csv_path points at the right file and that the file has data under its header.")
    date_col, target, geo_col = spec["date_column"], spec["target_column"], spec["geo_column"]
    needed = [date_col, target, *spec["controls"], *spec["columns"]] + ([geo_col] if geo_col else [])
    for col in needed:
        if col not in raw[0]:
            raise UserValueError(
                what=f"{path} has no column {col!r}.",
                why="the fit config names it as a date, target, geo, control or spend column.",
                next_step=(f"fix the column name in the config to match the file's header "
                           f"({', '.join(raw[0])}), or add the column to the file."))
    if geo_col:
        regions.check(path, geo_col, (r[geo_col] for r in raw))
    cells: dict = {}
    for i, r in enumerate(raw, start=2):
        d = _parse_date(r[date_col], f"{path} line {i}")
        g = r[geo_col] if geo_col else "national"
        if (g, d) in cells:
            raise UserValueError(
                what=f"{path} line {i}: geo {g!r} and date {d} appear twice.",
                why="the data needs one row per geo and week.",
                next_step="remove or merge the duplicate row (sum spend if it was split).")
        try:
            cells[(g, d)] = {c: float(r[c]) for c in [target, *spec["controls"], *spec["columns"]]}
        except ValueError as e:
            raise UserValueError(
                what=f"{path} line {i}: {e}.",
                why="the target, control and spend columns must hold numbers.",
                next_step=(f"fix the value on line {i}: no blanks, text or thousands "
                           "separators (use 0 for no spend).")) from None
        for c in spec["columns"]:
            if cells[(g, d)][c] < 0:
                raise UserValueError(
                    what=f"{path} line {i}: negative spend in {c!r}.",
                    why="spend can't be negative.",
                    next_step=f"fix {c!r} on line {i} to that week's spend, 0 or more.")
    geos = sorted({g for g, _ in cells})
    regions.check_config(spec, path, geos if geo_col else [], own=[] if geo_col else geos)
    dates = sorted({d for _, d in cells})
    missing = [(g, d) for g in geos for d in dates if (g, d) not in cells]
    if missing:
        raise UserValueError(
            what=(f"{path}: every geo needs every date; missing e.g. {missing[0]} "
                  f"({len(missing)} geo-weeks missing)."),
            why="the model works on a full geo x week grid.",
            next_step=("add the missing rows (with 0 spend where nothing ran), or drop the "
                       "geos or weeks that are incomplete."))

    def grid(col):
        return [[cells[(g, d)][col] for d in dates] for g in geos]

    return {"geos": geos, "dates": dates, "y": grid(target),
            "controls": {c: grid(c) for c in spec["controls"]},
            "spend": {c: grid(c) for c in spec["columns"]}}


def _weekly_national(series: list[list[float]]) -> list[float]:
    return [sum(col) for col in zip(*series)]


def _corr(a: list[float], b: list[float]) -> float:
    n = len(a)
    ma, mb = sum(a) / n, sum(b) / n
    va = sum((x - ma) ** 2 for x in a)
    vb = sum((x - mb) ** 2 for x in b)
    if not va or not vb:
        return 1.0
    return sum((x - ma) * (y - mb) for x, y in zip(a, b)) / math.sqrt(va * vb)


def flag_creatives(spec: dict, panel: dict) -> dict[str, list[str]]:
    """Why each creative can't be estimated on its own (empty list: fine).

    - spend share below min_spend_share of its channel,
    - active (any spend) in fewer than min_active_weeks weeks,
    - weekly spend correlated above max_sibling_corr with a sibling's, so
      the data can't tell the two apart.
    """
    cfg = spec["creatives"]
    by_channel: dict[str, list[str]] = defaultdict(list)
    for col, (ch, crv) in spec["columns"].items():
        if crv is not None:
            by_channel[ch].append(col)
    flags: dict[str, list[str]] = {}
    for ch, cols in by_channel.items():
        weekly = {c: _weekly_national(panel["spend"][c]) for c in cols}
        total = sum(sum(w) for w in weekly.values()) or 1.0
        for c in cols:
            name = spec["columns"][c][1]
            why = []
            share = sum(weekly[c]) / total
            if share < cfg["min_spend_share"]:
                why.append(f"only {share:.1%} of {ch} spend (below "
                           f"{cfg['min_spend_share']:.0%})")
            active = sum(v > 0 for v in weekly[c])
            if active < cfg["min_active_weeks"]:
                why.append(f"active in {active} weeks (fewer than {cfg['min_active_weeks']})")
            for o in cols:
                if o != c and _corr(weekly[c], weekly[o]) > cfg["max_sibling_corr"]:
                    why.append(f"spend moves with {spec['columns'][o][1]} "
                               f"(correlation above {cfg['max_sibling_corr']})")
            flags[name] = why
    return flags


SCORE_PREFIX = "score_"
SCORE_NOTE = ("Numeric creative scores ({columns}) were read but not used: hb v0.9 models "
              "categorical attributes only. Numeric attributes and pretest validation come in "
              "v0.11, with a recovery test.")


def attribute_design(spec: dict, panel: dict) -> dict:
    """Creative attributes as dummy columns against a reference level.

    Returns {"creatives": [(name, channel)], "columns": [(attribute, level,
    reference)], "rows": [[0/1, ...] per creative], "notes": [...]}. The
    reference is the config's reference_levels, else the level with most
    spend. A level is kept only if some channel has creatives both with it
    and with another level of the attribute: attribute effects are learnt
    within channels, since the channel's own effect absorbs the rest.
    """
    creatives = [(crv, ch) for col, (ch, crv) in spec["columns"].items() if crv is not None]
    spend = {spec["columns"][col][1]: sum(map(sum, panel["spend"][col]))
             for col, (_, crv) in spec["columns"].items() if crv is not None}
    attrs: dict[str, dict[str, str]] = {n: {} for n, _ in creatives}
    notes: list[str] = []
    path = spec["creatives"]["attributes_csv"]
    if path is not None and creatives:
        with open(path, newline="", encoding="utf-8-sig") as f:
            rows = list(csv.DictReader(f))
        if not rows or "creative" not in rows[0]:
            raise UserValueError(
                what=f"{path} needs a 'creative' column, then one column per attribute.",
                why="it is empty or has no 'creative' column, so attributes can't be matched to creatives.",
                next_step=("give creatives.attributes_csv a header row starting with 'creative', "
                           "then one column per attribute, and one row per creative."))
        known = {n for n, _ in creatives}
        for r in rows:
            n = r["creative"].strip()
            if n not in known:
                raise UserValueError(
                    what=f"{path} names creative {n!r}, which has no spend column.",
                    why="attributes are matched to creatives named in creatives.spend_columns.",
                    next_step=(f"fix the spelling to one of {', '.join(sorted(known))}, or "
                               f"remove {n!r}'s row."))
            attrs[n] = {k: v.strip() for k, v in r.items()
                        if k not in ("creative", "channel") and not k.startswith(SCORE_PREFIX)
                        and v and v.strip()}
        scores = sorted(k for k in rows[0] if k and k.startswith(SCORE_PREFIX))
        if scores:
            notes.append(SCORE_NOTE.format(columns=", ".join(scores)))
        missing = sorted(known - {r["creative"].strip() for r in rows})
        if missing:
            notes.append(f"No attributes for {', '.join(missing)}: their effects come from "
                         "their channel and residual only.")
    keys = sorted({k for a in attrs.values() for k in a})
    columns, chan_of = [], dict(creatives)
    for key in keys:
        levels: dict[str, float] = defaultdict(float)
        for n, a in attrs.items():
            if key in a:
                levels[a[key]] += spend[n]
        ref = spec["creatives"]["reference_levels"].get(key) or max(levels, key=levels.get)
        if ref not in levels:
            raise UserValueError(
                what=f"reference level {ref!r} for {key!r} isn't used by any creative.",
                why="attribute effects are measured against the reference level, so some creative must have it.",
                next_step=(f"set creatives.reference_levels[{key!r}] to one of "
                           f"{', '.join(sorted(levels))}, or leave it out to use the level "
                           "with most spend."))
        for lvl in sorted(levels):
            if lvl == ref:
                continue
            ok = any(
                any(attrs[n].get(key) == lvl for n, c in creatives if c == ch)
                and any(key in attrs[n] and attrs[n][key] != lvl for n, c in creatives if c == ch)
                for ch in set(chan_of.values()))
            if ok:
                columns.append((key, lvl, ref))
            else:
                notes.append(f"{key}={lvl} isn't compared with another {key} within any "
                             "channel, so its effect can't be told from the channel's; left out.")
    rows = [[1.0 if attrs[n].get(k) == lvl else 0.0 for k, lvl, _ in columns]
            for n, _ in creatives]
    return {"creatives": creatives, "columns": columns, "rows": rows, "notes": notes,
            "attributes": attrs}


# ---------------------------------------------- shared maths (numpy or pytensor)
#
# Written once for both backends (``xp`` is numpy or pytensor.tensor), so the
# exported curves come from exactly the fitted model. Vectorised over
# channels: PyMC without a C compiler runs the graph in Python, and a graph
# with a node per creative and lag is many times slower.

def hb_carryover(post: dict, channels, l_max: int, keep) -> dict:
    """Each channel's adstock (``alpha``: normalised geometric over lags
    0..l_max-1, see adstock_weights) at the exported draws, in the curve
    draws' order (``keep`` indexes the saved posterior's draws)."""
    import numpy as np

    from .export_common import carryover_entry

    if "alpha" not in post:
        return {}
    a = np.asarray(post["alpha"], dtype=float)[np.asarray(keep)]          # draws, C
    return {c: carryover_entry("hb", "geometric", a[:, j], n_lags=int(l_max),
                               engine_lag_setting={"l_max": int(l_max)}, normalised=True,
                               parameter="alpha", source="rapid-mmm hb geometric adstock, "
                               "lags 0..l_max-1, normalised")
            for j, c in enumerate(channels)}


def adstock_weights(xp, alpha, l_max: int):
    """(C, l_max) normalised geometric carryover weights.

    alpha is clipped at 1e-12: a sigmoid can underflow to exactly 0, and the
    gradient of 0 ** 0 then divides by zero (PyTensor without a C compiler
    raises, killing the chain). The clip changes no value above 1e-12."""
    alpha = xp.clip(alpha, 1e-12, 1.0)
    w = alpha[:, None] ** xp.arange(l_max)[None, :]
    return w / w.sum(axis=1)[:, None]


def saturate(xp, x, params: dict, kind: str, c=None):
    """Saturation of x, per channel along the first axis (or for channel c)."""
    def p(name):
        v = params[name]
        return v[c] if c is not None else v[:, None, None]
    if kind == "logistic":
        e = xp.exp(-p("lam") * x)
        return (1 - e) / (1 + e)
    k, s = p("kappa"), p("slope")
    xs = (x + 1e-12) ** s
    return xs / (xs + k ** s)


def creative_weights(xp, data: dict, delta):
    """w_k = exp(delta_k) / the channel's spend-weighted average of exp(delta),
    so a channel's spend-weighted average weight is 1."""
    e = xp.exp(delta)
    norm = xp.dot(data["share_mat"], e)
    return e / norm[data["creative_chan"]]


def column_weights(xp, data: dict, weights=None):
    """(J,) weight per spend column: 1 for a channel column, w_k for a creative."""
    if weights is None or not len(data["creatives"]):
        return data["plain"]
    return data["plain"] + xp.dot(data["creative_sel"], weights)


def channel_input(xp, data: dict, params: dict, weights=None, mults=None):
    """(C,G,T) weighted, adstocked spend per channel over its geo scale.
    Adstock is linear, so weighting creatives first gives the same series as
    adstocking each. ``mults``: (C,) spend multipliers."""
    mv = data["col_chan_mat"] * column_weights(xp, data, weights)[None, :]      # C,J
    lag = (mv[None, :, :, None, None] * data["lagged"][:, None]).sum(axis=2)   # L,C,G,T
    wl = adstock_weights(xp, params["alpha"], data["l_max"])                    # C,L
    eff = (wl.T[:, :, None, None] * lag).sum(axis=0)                             # C,G,T
    if mults is not None:
        eff = eff * mults[:, None, None]
    return eff / data["scale"][:, :, None]


def media_terms(xp, data: dict, params: dict, weights=None, mults=None):
    """Saturated series (C,G,T), channel effects (C,G,T) and declared synergy
    terms (list of G,T), in scaled outcome units."""
    sats = saturate(xp, channel_input(xp, data, params, weights, mults), params,
                    data["saturation"])
    effects = params["beta"].T[:, :, None] * sats
    syn = [params["gamma"][p] * sats[a] * sats[b]
           for p, (a, b) in enumerate(data["interactions"])]
    return sats, effects, syn


def column_adstock(np, data: dict, alpha):
    """(J,G,T) each spend column adstocked with its channel's carryover."""
    wl = adstock_weights(np, alpha, data["l_max"])[data["col_chan"]]           # J,L
    return (wl.T[:, :, None, None] * data["lagged"]).sum(axis=0)


# ----------------------------------------------------------- prepare (numpy)

def prepare(spec: dict, panel: dict) -> dict:
    """Arrays for the model: everything in the units the model uses."""
    import numpy as np

    geos, dates = panel["geos"], panel["dates"]
    G, T = len(geos), len(dates)
    y = np.asarray(panel["y"], dtype=float)
    channels = spec["channels"]
    cols_of = {c: [col for col, (ch, _) in spec["columns"].items() if ch == c] for c in channels}
    spend = {col: np.asarray(panel["spend"][col], dtype=float) for col in spec["columns"]}
    total = np.stack([sum(spend[col] for col in cols_of[c]) for c in channels])  # C,G,T
    scale = total.mean(axis=2)                                                  # C,G
    if np.any(scale <= 0):
        bad = [f"{c} in {g}" for ci, c in enumerate(channels) for gi, g in enumerate(geos)
               if scale[ci, gi] <= 0]
        raise UserValueError(
            what=f"no spend at all for {', '.join(bad[:3])}"
                 + (f" (and {len(bad) - 3} more)" if len(bad) > 3 else "") + ".",
            why="a channel's effect is scaled by its average spend in each geo, so it needs some spend there.",
            next_step="drop the channel or geo from the data or the config.")
    if spec["controls"]:
        z = np.stack([np.asarray(panel["controls"][c], dtype=float) for c in spec["controls"]],
                     axis=-1)
        mu, sd = z.reshape(-1, z.shape[-1]).mean(0), z.reshape(-1, z.shape[-1]).std(0)
        z = (z - mu) / np.where(sd > 0, sd, 1)
    else:
        z = np.zeros((G, T, 0))
    t = np.arange(T) / max(T - 1, 1)
    K = spec["model_spec"]["yearly_seasonality"]
    # Fourier terms on the week of the year, so gaps don't shift the cycle.
    import datetime
    doy = np.array([datetime.date.fromisoformat(d).timetuple().tm_yday for d in dates]) / 365.25
    fourier = np.concatenate([np.stack([np.sin(2 * np.pi * (k + 1) * doy),
                                        np.cos(2 * np.pi * (k + 1) * doy)], axis=1)
                              for k in range(K)], axis=1) if K else np.zeros((T, 0))
    train = np.ones(T, dtype=bool)
    if spec["holdout"]:
        for lo, hi in spec["holdout"]["dates"]:
            train &= ~np.array([lo <= d <= hi for d in dates])
        if train.sum() < T * 0.5:
            raise UserValueError(
                what=(f"the holdout covers more than half the weeks ({T - int(train.sum())} "
                      f"of {T})."),
                why="the model must be fitted on at least half the weeks.",
                next_step="shorten the holdout's date ranges in the config.")
    # The outcome's scale comes from the training weeks only: held-out
    # outcomes must not reach the fit, even through a normalising constant.
    ymean = y[:, train].mean(axis=1)
    if np.any(ymean <= 0):
        bad = [g for g, m in zip(geos, ymean) if m <= 0]
        raise UserValueError(
            what=(f"every geo's average outcome must be positive; it isn't in "
                  f"{', '.join(bad[:5])}."),
            why="the outcome is scaled by each geo's average over the training weeks.",
            next_step=("check target_column is the right column (revenue or sales), or drop "
                       "the geos with no outcome."))
    if spec["analysis_period"]:
        lo, hi = spec["analysis_period"]
        period = np.array([lo <= d <= hi for d in dates])
        if not period.any():
            raise UserValueError(
                what=f"analysis_period covers none of the data's weeks ({lo} to {hi}).",
                why=f"the data runs {dates[0]} to {dates[-1]}.",
                next_step="set analysis_period inside the data's dates, or leave it out for all weeks.")
    else:
        period = np.ones(T, dtype=bool)

    x_ref = reference_spend(total, scale, train)
    design = attribute_design(spec, panel)
    flags = flag_creatives(spec, panel)
    creative_names = [n for n, _ in design["creatives"]]
    creative_col = {spec["columns"][col][1]: col for col in spec["columns"]
                    if spec["columns"][col][1] is not None}
    share = {}
    for c in channels:
        names = [spec["columns"][col][1] for col in cols_of[c] if spec["columns"][col][1]]
        tot = sum(spend[creative_col[n]].sum() for n in names) or 1.0
        for n in names:
            share[n] = spend[creative_col[n]].sum() / tot
    free = [n for n in creative_names if not flags.get(n)]
    # Spend columns as one (lag, column, geo, week) stack and the matrices
    # that map columns to channels and creatives.
    cols = list(spec["columns"])
    L = spec["model_spec"]["l_max"]
    S = np.stack([spend[c] for c in cols])                                       # J,G,T
    lagged = np.zeros((L, *S.shape))
    for lag in range(L):
        lagged[lag, :, :, lag:] = S[:, :, :T - lag]
    col_chan = np.array([channels.index(spec["columns"][c][0]) for c in cols])
    col_chan_mat = np.zeros((len(channels), len(cols)))
    col_chan_mat[col_chan, np.arange(len(cols))] = 1.0
    plain = np.array([1.0 if spec["columns"][c][1] is None else 0.0 for c in cols])
    creative_sel = np.zeros((len(cols), len(creative_names)))
    for k, n in enumerate(creative_names):
        creative_sel[cols.index(creative_col[n]), k] = 1.0
    creative_chan = np.array([channels.index(ch) for _, ch in design["creatives"]], dtype=int)
    share_mat = np.zeros((len(channels), len(creative_names)))
    for k, n in enumerate(creative_names):
        share_mat[creative_chan[k], k] = share[n]
    data = {
        "spend_cols": cols, "lagged": lagged, "col_chan": col_chan,
        "col_chan_mat": col_chan_mat, "plain": plain, "creative_sel": creative_sel,
        "creative_chan": creative_chan, "share_mat": share_mat,
        "geos": geos, "dates": dates, "channels": channels, "cols_of": cols_of,
        "columns": spec["columns"], "y": y, "ymean": ymean, "ys": y / ymean[:, None],
        "spend": spend, "total": total, "scale": scale, "controls": z,
        "control_names": spec["controls"], "t": t, "fourier": fourier, "train": train,
        "period": period,
        "creatives": creative_names, "creative_channel": dict(design["creatives"]),
        "creative_col": creative_col, "creative_share": share,
        "attr_columns": design["columns"], "attr_rows": np.asarray(design["rows"], float)
        .reshape(len(creative_names), len(design["columns"])),
        "attr_notes": design["notes"], "attributes": design["attributes"],
        "flags": flags, "free_creatives": free,
        "interactions": [(channels.index(a), channels.index(b)) for a, b in spec["interactions"]],
        "interaction_names": [f"{a} x {b}" for a, b in spec["interactions"]],
        "saturation": spec["model_spec"]["saturation"], "l_max": spec["model_spec"]["l_max"],
        "interaction_prior_sd": spec["model_spec"]["interaction_prior_sd"],
        "geo_pooling_sd": spec["model_spec"]["geo_pooling_sd"],
        "saturation_prior": spec["model_spec"].get("saturation_prior", "lam"),
        "x_ref": x_ref,
        "calibration": spec["calibration"],
        "synergy_calibration": spec.get("synergy_calibration") or [],
        **plan_arrays(spec, geos, dates, channels, train, x_ref, scale, ymean),
    }
    data["experiment_calibration"] = spec.get("experiment_calibration") or []
    data["experiments"] = experiment_arrays(data["experiment_calibration"], data,
                                            spec.get("experiment_holdout_overlap", False))
    return data


def plan_arrays(spec: dict, geos, dates, channels, train, x_ref, scale, ymean) -> dict:
    """The arrays for the v0.9.1 plan options: the likelihood mask and event
    indicators (anomalies), the spline baseline, the adstock and effect priors."""
    import numpy as np

    from .priors import adstock_prior, hb_effect_prior_mu

    G, T = len(geos), len(dates)

    def cell(geo, date, key):
        if geo not in geos:
            raise UserValueError(
                what=f"{key} names geo {geo!r}, not in the data.",
                why=f"the data's geos are {', '.join(geos)}.",
                next_step=f"spell the geo in {key} exactly as the data's geo column does.")
        if date not in dates:
            raise UserValueError(
                what=f"{key} names week {date}, not in the data.",
                why=f"its weeks must be the data's weeks ({dates[0]} to {dates[-1]}).",
                next_step=f"use the date of the data's week in {key}.")
        return geos.index(geo), dates.index(date)

    # Excluded geo-weeks leave the likelihood only; they stay in the data and
    # in every ROI sum (plan point 1).
    obs_mask = np.broadcast_to(np.asarray(train, bool), (G, T)).copy()
    for geo, date in spec.get("exclude_geo_weeks") or []:
        obs_mask[cell(geo, date, "exclude_geo_weeks")] = False
    events = spec.get("event_geo_weeks") or []
    event_x = np.zeros((len(events), G, T))
    for e, (geo, date) in enumerate(events):
        event_x[(e, *cell(geo, date, "event_geo_weeks"))] = 1.0
    ms = spec["model_spec"]
    base = ms.get("baseline") or {"type": "linear"}
    if base["type"] == "spline":
        basis, knot_weeks = spline_basis(T, base["knots"])
    else:
        basis, knot_weeks = np.zeros((T, 0)), np.zeros(0)
    a, b = adstock_prior(ms.get("adstock_prior"), channels, HB_ADSTOCK_DEFAULT)
    out = {"obs_mask": obs_mask, "event_x": event_x,
           "event_names": [f"{g} {d}" for g, d in events],
           "baseline": base, "spline_basis": basis, "spline_knot_weeks": knot_weeks,
           "adstock_prior": (np.array(a), np.array(b)),
           "effect_prior": ms.get("effect_prior", "default"),
           "roi_prior_sigma": float(ms.get("roi_prior_sigma", ROI_PRIOR_SIGMA)),
           "half_saturation_sdlog": float(ms.get("half_saturation_sdlog", HALF_SAT_SDLOG))}
    if out["effect_prior"] == "roi":
        out["effect_prior_mu"] = hb_effect_prior_mu(x_ref, scale, ymean)
    return out


# ----------------------------------------------------------------- PyMC

def check_pymc():
    """The PyMC API this module uses, checked on the installed version."""
    try:
        import pymc as pm
    except ImportError:
        e = missing_extra("hb", "The hb engine", missing="PyMC")
        raise PyMCNotAvailable(extra="hb", what=e.what, why=e.why,
                               next_step=e.next_step) from None
    import inspect

    need = ".".join(map(str, MIN_PYMC))
    ver = tuple(int(p) for p in pm.__version__.split(".")[:2] if p.isdigit())
    if ver < MIN_PYMC:
        raise PyMCNotAvailable(
            extra="hb",
            what=f"hb needs PyMC {need} or later; found {pm.__version__}.",
            why="the hb engine uses PyMC features added in that version.",
            next_step=f"upgrade PyMC to {need} or later, e.g. {install_command('hb')} "
                      "(add --upgrade to a pip command).")
    params = inspect.signature(pm.sample).parameters
    for name in ("draws", "tune", "chains", "target_accept", "random_seed"):
        if name not in params and not any(p.kind == p.VAR_KEYWORD for p in params.values()):
            raise PyMCNotAvailable(
                extra="hb",
                what=f"pm.sample has no {name!r} argument in PyMC {pm.__version__}.",
                why="the hb engine passes that argument to PyMC's sampler.",
                next_step=f"install a supported PyMC ({need} or later): {install_command('hb')}.")
    return pm, "nuts_sampler" in params


def build_model(data: dict):
    import numpy as np
    import pytensor.tensor as pt

    pm, _ = check_pymc()
    G, T = data["y"].shape
    C = len(data["channels"])
    coords = {"geo": data["geos"], "channel": data["channels"],
              "fourier": list(range(data["fourier"].shape[1])),
              "control_column": data["control_names"], "creative": data["creatives"],
              "free_creative": data["free_creatives"],
              "attribute": [f"{k}={v}" for k, v, _ in data["attr_columns"]],
              "interaction": data["interaction_names"],
              "event_geo_week": data.get("event_names", []),
              "spline_increment": list(range(max(data.get("spline_basis", np.zeros((0, 0))).shape[1] - 1, 0)))}
    with pm.Model(coords=coords) as model:
        intercept = pm.Normal("intercept", 1.0, 0.5, dims="geo")
        trend_mu = pm.Normal("trend_mu", 0.0, 0.3)
        trend_sd = pm.HalfNormal("trend_sd", 0.1)
        trend = pm.Deterministic(
            "trend", trend_mu + trend_sd * pm.Normal("trend_z", 0, 1, dims="geo"), dims="geo")
        mu = intercept[:, None] + trend[:, None] * data["t"][None, :]
        if data.get("baseline", {}).get("type") == "spline":
            # National spline, random-walk coefficients; the first is 0 so the
            # geo intercepts stay identified (plan point 4).
            steps = pm.Normal("spline_step", 0, data["baseline"]["step_sd"], dims="spline_increment")
            coef = pt.concatenate([pt.zeros(1), pt.cumsum(steps)])
            pm.Deterministic("spline_coef", coef)
            mu = mu + pt.dot(data["spline_basis"], coef)[None, :]
        if len(data.get("event_names", [])):
            event = pm.Normal("event", 0, EVENT_PRIOR_SD, dims="event_geo_week")
            mu = mu + (event[:, None, None] * data["event_x"]).sum(axis=0)
        if data["fourier"].shape[1]:
            season = pm.Normal("season", 0, 0.2, dims="fourier")
            mu = mu + pt.dot(data["fourier"], season)[None, :]
        if data["controls"].shape[-1]:
            control = pm.Normal("control", 0, 0.2, dims="control_column")
            mu = mu + pt.dot(data["controls"], control)
        a_prior, b_prior = data.get("adstock_prior", (np.full(C, HB_ADSTOCK_DEFAULT[0]),
                                                       np.full(C, HB_ADSTOCK_DEFAULT[1])))
        params = {"alpha": pm.Beta("alpha", a_prior, b_prior, dims="channel")}
        half = data["saturation"] == "logistic" and data["saturation_prior"] == "half_saturation"
        if half:
            # Half-saturation parameterisation (v0.9): the curve is described by
            # the spend level where it reaches half its maximum, x_half (in units
            # of the geo's mean spend), and the effect at a reference spend level
            # x_ref, the channel's median on-air week. The prior centres
            # half-saturation on x_ref, computed from spend alone (training
            # weeks, no outcome data), with sdlog HALF_SAT_SDLOG (or the config's
            # model_spec.half_saturation_sdlog, for a prior sensitivity refit).
            x_ref = data["x_ref"]
            x_half = pm.LogNormal("x_half", np.log(x_ref),
                                  data.get("half_saturation_sdlog", HALF_SAT_SDLOG), dims="channel")
            params["lam"] = pm.Deterministic("lam", np.log(3.0) / x_half, dims="channel")
        elif data["saturation"] == "logistic":
            params["lam"] = pm.Gamma("lam", 3, 3, dims="channel")
        else:
            params["kappa"] = pm.LogNormal("kappa", 0, 0.5, dims="channel")
            params["slope"] = pm.Gamma("slope", 3, 2, dims="channel")
        if half and data.get("effect_prior") == "roi":
            # ROI-scaled (plan point 3): the national ROI at reference spend is
            # LogNormal(0.2, 0.9), Meridian's default (priors.hb_effect_prior_mu);
            # model_spec.roi_prior_sigma widens it with the median kept.
            eff_ref = pm.LogNormal("effect_at_ref", data["effect_prior_mu"],
                                   data.get("roi_prior_sigma", ROI_PRIOR_SIGMA), dims="channel")
        elif half:
            eff_ref = pm.HalfNormal("effect_at_ref", EFFECT_AT_REF_SD, dims="channel")
        if half:
            beta_ch = pm.Deterministic(
                "beta_channel", eff_ref / pt.tanh(params["lam"] * x_ref / 2), dims="channel")
        else:
            beta_ch = pm.HalfNormal("beta_channel", 0.5, dims="channel")
        geo_sd = pm.HalfNormal("geo_sd", data["geo_pooling_sd"], dims="channel")
        geo_z = pm.Normal("geo_z", 0, 1, dims=("geo", "channel"))
        params["beta"] = pm.Deterministic("beta", beta_ch[None, :] * pt.exp(geo_sd[None, :] * geo_z),
                                          dims=("geo", "channel"))
        params["gamma"] = (pm.Normal("gamma", 0, data["interaction_prior_sd"],
                                     dims="interaction")
                           if data["interactions"] else pt.zeros(0))
        weights = None
        if data["creatives"]:
            K = len(data["creatives"])
            delta = pt.zeros(K)
            if data["attr_columns"]:
                theta = pm.Normal("theta", 0, 0.3, dims="attribute")
                delta = delta + pt.dot(data["attr_rows"], theta)
            if data["free_creatives"]:
                sel = np.zeros((K, len(data["free_creatives"])))
                for j, n in enumerate(data["free_creatives"]):
                    sel[data["creatives"].index(n), j] = 1.0
                tau = pm.HalfNormal("creative_sd", 0.15)
                u = pm.Normal("creative_z", 0, 1, dims="free_creative")
                delta = delta + tau * pt.dot(sel, u)
            weights = pm.Deterministic("creative_weight", creative_weights(pt, data, delta),
                                       dims="creative")
        sats, effects, syn = media_terms(pt, data, params, weights)
        mu = mu + effects.sum(axis=0) + (sum(syn) if syn else 0)
        sigma = pm.HalfNormal("sigma", 0.1, dims="geo")
        # Training weeks, less any excluded geo-week (plan point 1).
        mask = data.get("obs_mask")
        if mask is None:
            mask = np.broadcast_to(np.asarray(data["train"], bool), (G, T))
        gi, ti = np.nonzero(mask)
        pm.Normal("obs", mu[gi, ti], sigma[gi], observed=data["ys"][gi, ti])
        for i, test in enumerate(data["calibration"]):
            c = data["channels"].index(test["channel"])
            if len(data["geos"]) > 1 and not test.get("geo"):
                raise UserValueError(
                    what=f"lift test {i + 1} ({test['channel']}) needs a geo: the model has geos.",
                    why="a lift test is matched to one geo's curve when the data has several geos.",
                    next_step=(f"add \"geo\" to calibration[{i}], one of "
                               f"{', '.join(data['geos'])}."))
            g = data["geos"].index(test["geo"]) if test.get("geo") else 0
            sc = data["scale"][c, g]

            def s(x):
                return saturate(pt, pt.as_tensor(x / sc), params, data["saturation"], c)
            lift = data["ymean"][g] * params["beta"][g, c] * (
                s(test["x"] + test["delta_x"]) - s(test["x"]))
            pm.Normal(f"lift_test_{i}", lift, test["sigma"], observed=test["delta_y"])
        # In-model experiments (v0.11 phase 2): the model's own simulation of
        # each test, observed against its measured lift.
        for i, test in enumerate(data.get("experiments") or []):
            pm.Normal(f"experiment_{i}", experiment_lift(pt, data, params, test, sats),
                      test["sigma"], observed=test["lift"])
        # A 2x2 test's interaction contrast, (both - A - B + neither), is
        # gamma * (s_a' - s_a) * (s_b' - s_b) in each geo where both changed.
        for i, test in enumerate(data["synergy_calibration"]):
            a_name, b_name = test["channels"]
            a, b = data["channels"].index(a_name), data["channels"].index(b_name)
            q = data["interactions"].index((a, b))
            lift = 0
            for geo in test["geos"]:
                if geo not in data["geos"]:
                    raise UserValueError(
                        what=f"synergy test {i + 1} names geo {geo!r}, not in the data.",
                        why=f"the data's geos are {', '.join(data['geos'])}.",
                        next_step=(f"spell synergy_calibration[{i}]'s geos exactly as the "
                                   "data's geo column does."))
                g = data["geos"].index(geo)

                def ds(c, x, dx):
                    sc = data["scale"][c, g]
                    return (saturate(pt, pt.as_tensor((x + dx) / sc), params, data["saturation"], c)
                            - saturate(pt, pt.as_tensor(x / sc), params, data["saturation"], c))
                xa, dxa = test["spend_a"][0][geo], test["spend_a"][1][geo]
                xb, dxb = test["spend_b"][0][geo], test["spend_b"][1][geo]
                lift = lift + data["ymean"][g] * params["gamma"][q] * ds(a, xa, dxa) * ds(b, xb, dxb)
            pm.Normal(f"synergy_test_{i}", lift, test["sigma_per_week"],
                      observed=test["lift_per_week"])
    return model


POSTERIOR_VARS = ("intercept", "trend", "spline_coef", "event", "season", "control", "alpha",
                  "lam", "kappa",
                  "x_half", "effect_at_ref",
                  "slope", "beta", "gamma", "creative_weight", "theta", "sigma",
                  "beta_channel", "geo_sd", "creative_sd")


SAMPLE_STATS = ("diverging", "tree_depth", "reached_max_treedepth", "energy", "step_size",
                "acceptance_rate", "n_steps")


def sample(model, sampling: dict, stats_out: dict | None = None):
    """Sample with the configured sampler; returns (posterior arrays with
    chain and draw axes, diagnostics). ``stats_out``, when given, receives
    the per-draw sampler statistics (``SAMPLE_STATS``, those present), for
    diagnosing divergences without refitting."""
    import numpy as np

    pm, has_sampler = check_pymc()
    kw = dict(draws=int(sampling["draws"]), tune=int(sampling["tune"]),
              chains=int(sampling["chains"]), target_accept=float(sampling["target_accept"]),
              random_seed=int(sampling["seed"]), progressbar=bool(sampling.get("progressbar")))
    if sampling.get("cores"):
        kw["cores"] = int(sampling["cores"])
    from .speed import resolve_nuts_sampler
    nuts, note = resolve_nuts_sampler(sampling.get("nuts_sampler", "pymc"),
                                      int(sampling["chains"]))
    if nuts != "pymc":
        if not has_sampler:
            raise PyMCNotAvailable(
                extra="hb",
                what=(f"sampling.nuts_sampler is {nuts!r}, but this PyMC has no nuts_sampler "
                      "argument."),
                why="only PyMC versions with that argument can hand sampling to another sampler.",
                next_step=("set sampling.nuts_sampler to 'pymc' in the fit config, or upgrade "
                           f"PyMC: {install_command('hb')}."))
        kw["nuts_sampler"] = nuts
    import time
    t0 = time.perf_counter()
    with model:
        idata = pm.sample(**kw)
    seconds = time.perf_counter() - t0
    post = idata.posterior
    arrays = {}
    for v in POSTERIOR_VARS:
        if v in post:
            arrays[v] = np.asarray(post[v].values, dtype=float)
    free = [rv.name for rv in model.free_RVs]
    diag = diagnostics({v: np.asarray(post[v].values, dtype=float) for v in free if v in post},
                       np.asarray(idata.sample_stats["diverging"].values))
    diag.update({"sampler": nuts, "sampler_note": note, "sampling_seconds": round(seconds, 1)})
    if stats_out is not None:
        ss = idata.sample_stats
        stats_out.update({k: np.asarray(ss[k].values) for k in SAMPLE_STATS if k in ss})
    return arrays, diag


def diagnostics(free: dict, diverging) -> dict:
    """Max R-hat and min bulk ESS over every free parameter's elements,
    computed on (chain, draw) arrays, which ArviZ 0.x and 1.x both accept.

    R-hat follows the shared rule (``health_rules.rhat_summary``, as
    PyMC-Marketing): elements constant across draws are left out and listed
    in ``r_hat_constant``; a NaN on a varying element (one chain, a chain
    that didn't move) is listed in ``r_hat_undefined`` and fails health.
    Before 2026-12-11 every non-finite R-hat was skipped, so a one-chain fit
    reported R-hat 0.0 and passed."""
    import arviz as az
    import numpy as np

    worst_e, worst_e_name = math.inf, None
    for name, arr in free.items():
        flat = arr.reshape(arr.shape[0], arr.shape[1], -1)
        for j in range(flat.shape[2]):
            e = float(np.asarray(az.ess(flat[:, :, j], method="bulk")))
            if math.isfinite(e) and e < worst_e:
                worst_e, worst_e_name = e, name
    return {**shared_rhat_summary(free),
            "min_ess_bulk": worst_e if math.isfinite(worst_e) else None,
            "min_ess_parameter": worst_e_name,
            "divergences": int(np.asarray(diverging).sum()),
            "divergences_by_chain": [int(v) for v in np.asarray(diverging).reshape(
                np.asarray(diverging).shape[0], -1).sum(axis=1)],
            "draws": int(np.asarray(diverging).size)}


def log_likelihood(np, data, p) -> float:
    """The outcome's log-likelihood at one draw: the model's Normal on scaled
    revenue over the fitted geo-weeks (training weeks less excluded ones),
    without lift-test terms. hb saves no log-probability, so the per-chain
    summary computes this from the draws with the model's own mean."""
    mask = data.get("obs_mask")
    if mask is None:
        mask = np.broadcast_to(np.asarray(data["train"], bool), data["ys"].shape)
    mu = _predict(np, data, p) / data["ymean"][:, None]
    sd = np.broadcast_to(np.asarray(p["sigma"], dtype=float)[:, None], mu.shape)
    z = (data["ys"] - mu) / sd
    ll = -0.5 * z ** 2 - np.log(sd) - 0.5 * np.log(2 * np.pi)
    return float(ll[mask].sum())


# ------------------------------------------------------------ fit and save

def _engine() -> str:
    try:
        from importlib.metadata import version
        return f"rapid-mmm hb (PyMC {version('pymc')})"
    except Exception:  # pragma: no cover
        return "rapid-mmm hb (PyMC)"


def fit(config: dict, model_dir: str | Path, base_dir: str | Path | None = None) -> Path:
    """Fit and save everything rapid-mmm-export-hb needs in ``model_dir``."""
    # Before numpy, PyMC or PyTensor load: a base install gets the install command.
    require_extra("hb", "rapid-mmm-fit-hb")
    import numpy as np

    spec = parse_hb_config(config, base_dir)
    panel = read_panel(spec)
    data = prepare(spec, panel)
    out = Path(model_dir)
    if spec.get("prior_gate"):
        # Before any sampling: a failure stops the fit (plan gate 3).
        from .priors import enforce, hb_prior_check
        report = hb_prior_check(data, seed=int(spec["sampling"]["seed"]))
        out.mkdir(parents=True, exist_ok=True)
        write_text(out / "prior_check.json", json.dumps(report, indent=1) + "\n")
        enforce(report)
    model = build_model(data)
    stats: dict = {}
    arrays, diag = sample(model, spec["sampling"], stats)
    from .export_common import forget_identity
    out.mkdir(parents=True, exist_ok=True)
    forget_identity(out)
    np.savez_compressed(out / "posterior.npz", **arrays)
    np.savez_compressed(out / "sample_stats.npz", **stats)
    meta = {"engine": _engine(), "config": config,
            "base_dir": relative_base_dir(base_dir, out),
            "diagnostics": diag, "data_fingerprint": data_fingerprint(spec["csv_path"])}
    write_text(out / "meta.json", json.dumps(meta, indent=2, default=str) + "\n")
    return out


def relative_base_dir(base_dir: str | Path | None, model_dir: str | Path) -> str | None:
    """The config folder as saved in meta.json: relative to the model folder,
    with forward slashes, so a saved model loads on any machine. Absolute
    only when no relative path exists (another drive on Windows)."""
    if not base_dir:
        return None
    base, model = Path(base_dir).resolve(), Path(model_dir).resolve()
    try:
        return Path(os.path.relpath(base, model)).as_posix()
    except ValueError:
        return str(base)


def resolve_base_dir(saved: str | None, model_dir: str | Path) -> Path | None:
    """meta.json's base_dir as a folder on this machine. A relative path is
    taken from the model folder. An absolute path from an older save is used
    if it exists; if not (the save came from another machine), the longest
    tail of it that exists under one of the model folder's parents is used,
    e.g. ``C:\\...\\repo\\data\\business_c\\configs`` becomes
    ``<repo here>/data/business_c/configs``."""
    if not saved:
        return None
    model = Path(model_dir).resolve()
    p = Path(saved)
    if not (p.is_absolute() or PureWindowsPath(saved).is_absolute()):
        return (model / p).resolve()
    if p.exists():
        return p
    parts = PureWindowsPath(saved).parts[1:] if "\\" in saved else p.parts[1:]
    for k in range(len(parts)):
        for anc in (model, *model.parents):
            cand = anc.joinpath(*parts[k:])
            if cand.is_dir():
                return cand
    raise UserFileNotFoundError(
        what=(f"the saved model's config folder {saved} doesn't exist here, and no part of it "
              f"was found above {model}."),
        why=("the export re-reads the fit's config and data, found from the folder saved in "
             "the model's meta.json."),
        next_step=("put the model folder back inside the checkout or project it was fitted in "
                   "(so the config's folder is found above it), or refit with rapid-mmm-fit-hb."))


def load_saved(model_dir: str | Path):
    """(data, posterior arrays with chain and draw flattened, meta)."""
    import numpy as np

    d = Path(model_dir)
    try:
        meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
        z = np.load(d / "posterior.npz")
    except FileNotFoundError as e:
        raise UserFileNotFoundError(
            what=(f"{d} isn't a folder written by rapid-mmm-fit-hb "
                  f"({Path(e.filename).name} is missing)."),
            why="the export reads meta.json and posterior.npz from the saved model folder.",
            next_step=("pass --model the folder rapid-mmm-fit-hb wrote (it holds meta.json "
                       "and posterior.npz), or fit again with rapid-mmm-fit-hb.")) from None
    base = resolve_base_dir(meta.get("base_dir"), d)
    meta["base_dir"] = str(base) if base else None
    spec = parse_hb_config(meta["config"], meta["base_dir"])
    data = prepare(spec, read_panel(spec))
    post = {k: z[k].reshape(-1, *z[k].shape[2:]) for k in z.files}
    return data, post, meta, spec


# ----------------------------------------------------------------- export

def holdout_health(spec: dict, data: dict) -> dict:
    """The export's holdout fields: its window, and ``holdout_leak`` when an
    in-model experiment allowed into the holdout fed held-out outcomes to
    the fit (readers then show the holdout as not clean)."""
    if not spec["holdout"]:
        return {}
    out = {"holdout_window": {"dates": spec["holdout"]["dates"]}}
    if any(t["in_holdout"] for t in data.get("experiments") or []):
        out["holdout_leak"] = EXPERIMENT_HOLDOUT_LEAK
    return out


def predict_experiments(data: dict, post: dict, keep) -> list:
    """Per in-model experiment, its predicted lift at each kept draw (the
    same function the model observes)."""
    import numpy as np

    preds = [np.zeros(len(keep)) for _ in data.get("experiments") or []]
    for di, i in enumerate(keep):
        p = _draw_params(post, i)
        pp = {**p, "gamma": p.get("gamma", np.zeros(0))}
        sats = media_terms(np, data, pp, p.get("creative_weight"))[0] if data["interactions"] \
            else None
        for k, test in enumerate(data["experiments"]):
            preds[k][di] = experiment_lift(np, data, pp, test, sats)
    return preds


def experiment_record(data: dict, post: dict, keep, ci_level: float) -> dict:
    """The export's ``calibration.experiments``: each in-model experiment's
    measured lift, sigma and the fit's prediction (median and interval)."""
    import numpy as np

    if not data.get("experiments"):
        return {}
    lo, hi = (1 - ci_level) / 2 * 100, (1 + ci_level) / 2 * 100
    rows = []
    for t, test, pred in zip(data["experiment_calibration"], data["experiments"],
                             predict_experiments(data, post, keep)):
        rows.append({**{k: t[k] for k in ("experiment", "revision") if k in t},
                     "channel": t["channel"], "start_date": t["start_date"],
                     "weeks": t["weeks"], "measured_weeks": t["measured_weeks"],
                     "delta_x": t["delta_x"], "measured_lift": t["lift"], "sigma": t["sigma"],
                     "predicted_lift": {"median": float(np.median(pred)),
                                        "ci": [float(np.percentile(pred, lo)),
                                               float(np.percentile(pred, hi))]},
                     **({"note": "the measured weeks overlap the holdout (allowed by "
                                 "experiment_holdout_overlap; the holdout is not clean)"}
                        if test["in_holdout"] else {})})
    return {"experiments": rows,
            "experiments_method": "Each test simulated inside the model (its geos, weeks and "
                                  "spend change, through the adstock and curve, over the measured "
                                  "weeks) and observed against the measured lift"}


def _draw_params(post: dict, i: int) -> dict:
    return {k: v[i] for k, v in post.items()}


def _predict(np, data, p) -> "np.ndarray":
    """Full model mean in currency, (G,T), for one draw."""
    mu = p["intercept"][:, None] + p["trend"][:, None] * data["t"][None, :]
    if "spline_coef" in p:
        mu = mu + (data["spline_basis"] @ p["spline_coef"])[None, :]
    if "event" in p:
        mu = mu + (p["event"][:, None, None] * data["event_x"]).sum(axis=0)
    if "season" in p:
        mu = mu + (data["fourier"] @ p["season"])[None, :]
    if "control" in p:
        mu = mu + data["controls"] @ p["control"]
    pp = {**p, "gamma": p.get("gamma", np.zeros(0))}
    _, effects, syn = media_terms(np, data, pp, p.get("creative_weight"))
    mu = mu + effects.sum(axis=0) + (sum(syn) if syn else 0)
    return mu * data["ymean"][:, None]


def holdout_band(np, data, post, keep, seed: int):
    """Each week's 90% posterior predictive interval of the national
    outcome: at each kept draw, the model's mean plus its own observation
    noise (Normal, sd sigma[g] on revenue over the geo's mean), summed over
    geos. Seeded from the export's seed on a stream of its own, so the other
    draws of the export don't move."""
    from .export_common import predictive_band

    rng = np.random.default_rng([int(seed), 1])
    sims = np.empty((len(keep), len(data["dates"])))
    for di, i in enumerate(keep):
        p = _draw_params(post, i)
        sd = np.asarray(p["sigma"], dtype=float)[:, None] * data["ymean"][:, None]
        mu = _predict(np, data, p)
        sims[di] = (mu + sd * rng.standard_normal(mu.shape)).sum(0)
    return predictive_band(sims)


def hb_chains(post: dict, meta: dict, spec: dict, channels, keep, loglik, roi_by_channel) -> dict:
    """model_info's per-chain block. Carryover (alpha) over every draw;
    ROI and the outcome's log-likelihood over the exported draws (``keep``,
    grouped by chain); divergences per chain where the fit recorded them
    (fits from v0.9.1 on)."""
    import numpy as np

    from .export_common import chain_summary, chains_first

    n = int(spec["sampling"]["chains"])
    total = next(iter(post.values())).shape[0]
    per = total // n
    chain_of = np.asarray(keep) // per
    lp = np.full((n, max(np.bincount(chain_of, minlength=n))), np.nan)
    fill = np.zeros(n, dtype=int)
    for k, v in zip(chain_of, loglik):
        lp[k, fill[k]] = v
        fill[k] += 1
    roi = np.column_stack([roi_by_channel[c] for c in range(len(channels))])
    out = chain_summary(n, channels, roi=roi, roi_chain=chain_of, roi_draws="the exported draws",
                        carryover=chains_first(post["alpha"], n), carryover_parameter="alpha")
    out["log_density"] = {
        "kind": "log-likelihood of the outcome over the fitted geo-weeks, at the exported draws",
        "mean": [round(float(np.nanmean(lp[k])), 2) for k in range(n)],
        "sd": [round(float(np.nanstd(lp[k])), 2) for k in range(n)]}
    by_chain = meta["diagnostics"].get("divergences_by_chain")
    if by_chain is not None:
        out["divergences"] = by_chain
    return out


def export_weeks(data: dict):
    """The weeks an export's totals, ROI, contributions and curves cover:
    the shared rule, ``export_common.export_weeks`` (the whole analysis
    period, held-out weeks included). v0.10.0 to v0.12 left the held-out
    weeks out, so hb's window differed from PyMC-Marketing's every-week
    export (2026-12-19)."""
    return shared_export_weeks(data["period"])


def extract(data: dict, post: dict, meta: dict, spec: dict, n_draws: int = 200,
            multipliers=DEFAULT_MULTIPLIERS, ci_level: float = 0.9, currency: str = "",
            model_name: str = "hb-mmm", outcome: str = "revenue", seed: int = 0) -> dict:
    """The export dict for write_export, national and per geo."""
    import numpy as np

    total_draws = next(iter(post.values())).shape[0]
    rng = np.random.default_rng(seed)
    keep = np.sort(rng.choice(total_draws, size=min(n_draws, total_draws), replace=False))
    geos, channels = data["geos"], data["channels"]
    G, C = len(geos), len(channels)
    per = export_weeks(data)
    if not per.any():
        raise UserValueError(
            what="the analysis period has no weeks in the data.",
            why="ROI and contributions are computed over the analysis period's weeks.",
            next_step="set analysis_period in the fit config to dates inside the data.")
    ym = data["ymean"][:, None]
    mults = sorted({float(m) for m in multipliers if m > 0} | {1.0, MROI_MULTIPLIER})
    tail = (1 - ci_level) / 2

    def ci(v):
        return [float(np.quantile(v, tail)), float(np.quantile(v, 1 - tail))]

    # curve[c][m] -> (draws, G): incremental outcome over the period vs zero spend.
    curve = {c: {m: np.zeros((len(keep), G)) for m in mults} for c in range(C)}
    syn_lift = np.zeros((len(keep), len(data["interactions"]), G))
    creative_contrib = defaultdict(lambda: np.zeros(len(keep)))
    approx_err = 0.0
    loglik = np.zeros(len(keep))
    for di, i in enumerate(keep):
        p = _draw_params(post, i)
        p.setdefault("gamma", np.zeros(0))
        loglik[di] = log_likelihood(np, data, p)
        w = p.get("creative_weight")
        eff = channel_input(np, data, p, w)                                     # C,G,T
        beta = p["beta"].T[:, :, None]                                          # C,G,1
        for m in mults:
            val = ym[None] * beta * saturate(np, eff * m, p, data["saturation"])
            for c in range(C):
                curve[c][m][di] = val[c][:, per].sum(axis=1)
        if w is not None:
            # Each creative's share of its channel's effect, week by week.
            contrib = ym[None] * beta * saturate(np, eff, p, data["saturation"])
            col_ad = column_adstock(np, data, p["alpha"])                     # J,G,T
            for k, n in enumerate(data["creatives"]):
                j = data["spend_cols"].index(data["creative_col"][n])
                c = data["col_chan"][j]
                part = w[k] * col_ad[j] / data["scale"][c][:, None]
                with np.errstate(divide="ignore", invalid="ignore"):
                    frac = np.where(eff[c] > 0, part / eff[c], 0.0)
                creative_contrib[n][di] = float((contrib[c] * frac)[:, per].sum())
        _, _, syn = media_terms(np, data, p, w)
        for q, term in enumerate(syn):
            syn_lift[di, q] = (ym * term)[:, per].sum(axis=1)
        if di < 20:  # the server's synergy scaling vs the model's, on a few draws
            for q, (a, b) in enumerate(data["interactions"]):
                base = syn_lift[di, q].sum()
                if not base:
                    continue
                for ma in (0.5, 1.5, 2.0):
                    for mb in (0.5, 1.0, 1.5):
                        mv = np.ones(C)
                        mv[a], mv[b] = ma, mb
                        _, _, syn_m = media_terms(np, data, p, w, mv)
                        exact = float((ym * syn_m[q])[:, per].sum())
                        fa = curve[a][ma][di].sum() / curve[a][1.0][di].sum()
                        fb = curve[b][mb][di].sum() / curve[b][1.0][di].sum()
                        approx_err = max(approx_err, abs(base * fa * fb - exact) / abs(base))

    spend_g = {c: np.array([sum(data["spend"][col][g, per].sum()
                                for col in data["cols_of"][channels[c]]) for g in range(G)])
               for c in range(C)}
    summary, curves, draws = [], [], []
    for c, name in enumerate(channels):
        for geo_i in [None] + list(range(G)):
            if geo_i is None:
                val = {m: curve[c][m].sum(axis=1) for m in mults}
                s = float(spend_g[c].sum())
            else:
                val = {m: curve[c][m][:, geo_i] for m in mults}
                s = float(spend_g[c][geo_i])
            geo = None if geo_i is None else geos[geo_i]
            inc = float(val[1.0].mean())
            mroi = float(((val[MROI_MULTIPLIER] - val[1.0]) / (s * (MROI_MULTIPLIER - 1))).mean()) \
                if s else float("nan")
            row = {"channel": name, "spend": s, "incremental_outcome": inc,
                   "roi": inc / s if s else float("nan"), "mroi": mroi}
            # Switch-off: the channel off for the whole period also loses every
            # synergy it's part of (each synergy is zero when either channel
            # is). Its marginal scales the synergy with the channel's own
            # response, as budget scenarios do.
            qs = [q for q, ab in enumerate(data["interactions"]) if c in ab]
            if qs:
                syn = sum(syn_lift[:, q, :].sum(axis=1) if geo_i is None
                          else syn_lift[:, q, geo_i] for q in qs)
                lost = val[1.0] + syn
                with np.errstate(divide="ignore", invalid="ignore"):
                    grow = np.where(val[1.0] != 0, val[MROI_MULTIPLIER] / val[1.0] - 1.0, 0.0)
                marg = (val[MROI_MULTIPLIER] - val[1.0]) + syn * grow
                row["switch_off_outcome"] = float(lost.mean())
                row["switch_off_roi"] = float(lost.mean() / s) if s else float("nan")
                row["switch_off_mroi"] = (float((marg / (s * (MROI_MULTIPLIER - 1))).mean())
                                          if s else float("nan"))
            if geo:
                row["geo"] = geo
            summary.append(row)
            for m in mults:
                if m == MROI_MULTIPLIER:
                    continue
                r = {"channel": name, "spend": s * m, "incremental_outcome": float(val[m].mean())}
                if geo:
                    r["geo"] = geo
                curves.append(r)
                for d in range(len(keep)):
                    r = {"channel": name, "draw": d, "spend": s * m,
                         "incremental_outcome": float(val[m][d])}
                    if geo:
                        r["geo"] = geo
                    draws.append(r)

    inters, inter_draws, synergy_info = [], [], []
    for q, (a, b) in enumerate(data["interactions"]):
        na, nb = channels[a], channels[b]
        nat = syn_lift[:, q, :].sum(axis=1)
        inters.append({"channel_a": na, "channel_b": nb, "lift": float(nat.mean()),
                       "source": "estimated"})
        for g in range(G):
            inters.append({"channel_a": na, "channel_b": nb, "lift": float(syn_lift[:, q, g].mean()),
                           "source": "estimated", "geo": geos[g]})
        for d in range(len(keep)):
            inter_draws.append({"draw": d, "channel_a": na, "channel_b": nb,
                                "lift": float(nat[d])})
            for g in range(G):
                inter_draws.append({"draw": d, "channel_a": na, "channel_b": nb,
                                    "lift": float(syn_lift[d, q, g]), "geo": geos[g]})
        gam = post["gamma"][:, q]
        synergy_info.append({"channels": [na, nb], "lift": float(nat.mean()),
                             "lift_ci": ci(nat), "probability_positive": float((gam > 0).mean())})

    # Creatives.
    creative_rows, attr_rows = [], []
    if data["creatives"]:
        wpost = post["creative_weight"][keep]
        for k, n in enumerate(data["creatives"]):
            col = data["creative_col"][n]
            sp = float(data["spend"][col][:, per].sum())
            contrib = creative_contrib[n]
            flags = data["flags"].get(n) or []
            creative_rows.append({
                "creative": n, "channel": data["creative_channel"][n], "spend": sp,
                "incremental_outcome": float(contrib.mean()),
                "roi": float(contrib.mean() / sp) if sp else None,
                "relative_effect": float(wpost[:, k].mean()),
                "relative_effect_low": ci(wpost[:, k])[0],
                "relative_effect_high": ci(wpost[:, k])[1],
                "probability_above_channel": float((wpost[:, k] > 1).mean()),
                "flags": "; ".join(flags),
                "estimated_from": "attributes only" if flags else "own spend and attributes",
            })
        if data["attr_columns"]:
            th = np.exp(post["theta"][keep])
            for j, (key, lvl, ref) in enumerate(data["attr_columns"]):
                attr_rows.append({
                    "attribute": key, "level": lvl, "reference": ref,
                    "label": f"{lvl} vs {ref}", "effect": float(th[:, j].mean()),
                    "effect_low": ci(th[:, j])[0], "effect_high": ci(th[:, j])[1],
                    "probability_above_1": float((th[:, j] > 1).mean())})

    # Fit, holdout and totals.
    pred = np.mean([_predict(np, data, _draw_params(post, i)) for i in keep], axis=0)
    y = data["y"]
    nat_y, nat_p = y.sum(0), pred.sum(0)
    fit = {"national": {}, "geo": {}}
    sets = {"all": np.ones(len(data["dates"]), bool), "train": data["train"],
            "test": ~data["train"]}
    for k, mask in sets.items():
        if mask.any():
            fit["national"][k] = fit_stats(nat_y[mask], nat_p[mask])
            fit["geo"][k] = fit_stats(y[:, mask].ravel(), pred[:, mask].ravel())
    if not (~data["train"]).any():
        for lvl in fit.values():
            lvl.pop("test", None)
    diag = meta["diagnostics"]
    # max_r_hat is absent when no element has a finite R-hat (one chain);
    # fits saved before 2026-12-11 have no r_hat_constant/r_hat_undefined.
    health = {"source": meta["engine"], "mcmc": True, **{k: diag[k] for k in (
        "divergences", "draws", "min_ess_bulk", "min_ess_parameter")}, "fit": fit,
        **{k: diag[k] for k in ("max_r_hat", "max_r_hat_parameter", "r_hat_constant",
                                "r_hat_undefined", "sampler", "sampling_seconds")
           if k in diag}}
    health.update(holdout_health(spec, data))
    checks = _checks(health)     # R-hat, divergences and ESS: health_rules
    order = {"PASS": 0, "REVIEW": 1, "FAIL": 2}
    status = max((c["status"] for c in checks), key=order.get, default="PASS")
    health.update(checks=checks, status=status, channel_warnings={}, summary={
        "PASS": "All checks passed.", "REVIEW": "Passed with reviews: look at the flagged checks.",
        "FAIL": "Failed: fix the failed checks before using the model."}[status])
    flagged = [n for n in data["creatives"] if data["flags"].get(n)]
    if flagged:
        health["creative_flags"] = {n: data["flags"][n] for n in flagged}

    total = float(y[:, per].sum())
    media = sum(r["incremental_outcome"] for r in summary if "geo" not in r)
    syn_total = sum(r["lift"] for r in inters if "geo" not in r)
    geo_info = {}
    for g, geo in enumerate(geos):
        gt = float(y[g, per].sum())
        gm = sum(r["incremental_outcome"] for r in summary if r.get("geo") == geo)
        gs = sum(r["lift"] for r in inters if r.get("geo") == geo)
        geo_info[geo] = {"total_outcome": gt, "baseline_outcome": gt - gm - gs}
    dates = [d for d, keep_d in zip(data["dates"], per) if keep_d]
    notes = {
        "source": "rapid-mmm hb: hierarchical Bayesian MMM in PyMC",
        "posterior_draws_total": int(total_draws), "posterior_draws_exported": int(len(keep)),
        "curve_spend_multipliers": [m for m in mults if m != MROI_MULTIPLIER],
        "geo_pooling": "Geo effect sizes are partially pooled around each channel's national "
                       "effect; geo curves are each geo's own.",
    }
    if data["interactions"]:
        notes["synergy"] = (
            "Synergies are estimated only for the declared pairs, with a prior centred on "
            "zero. Away from current spend the server scales each synergy by the two "
            "channels' responses; against the model's own synergy term that is off by at "
            f"most {approx_err:.1%} over the curve multipliers checked.")
        if approx_err > SYNERGY_APPROX_WARN:
            health.setdefault("warnings", []).append(
                f"Synergy scaling away from current spend differs from the model by up to "
                f"{approx_err:.0%}; treat far-off scenarios' synergy as approximate.")
    if data["attr_notes"]:
        notes["creatives"] = " ".join(data["attr_notes"])
    if diag.get("sampler_note"):
        notes["sampler"] = diag["sampler_note"]
    notes["model_version"] = model_version(post, data["saturation"])
    plan = {"baseline": data.get("baseline", {"type": "linear"}),
            "effect_prior": data.get("effect_prior", "default"),
            "adstock_prior": {c: [float(data["adstock_prior"][0][i]), float(data["adstock_prior"][1][i])]
                              for i, c in enumerate(channels)} if "adstock_prior" in data else None,
            "excluded_geo_weeks": [list(x) for x in spec.get("exclude_geo_weeks") or []],
            "event_geo_weeks": [list(x) for x in spec.get("event_geo_weeks") or []]}
    notes["plan_options"] = plan
    notes["exported_draw_indices"] = [int(k) for k in keep]
    carry = hb_carryover(post, channels, data["l_max"], keep)
    geo_diff = geo_differences(data, post, ci_level)
    if geo_diff:
        notes["geo_differences"] = geo_diff
    shape = shape_identification(data, post)
    notes["curve_shape"] = shape
    weak = [n for n, v in shape.items() if not v["shape_identified"]]
    if weak:
        for n in weak:
            health["channel_warnings"].setdefault(n, []).append(shape[n]["note"])
        bad = [n for n in weak if not shape[n]["spend_levels_ok"]]
        soft = [n for n in weak if shape[n]["spend_levels_ok"]]
        msg = []
        if bad:
            msg.append(f"not identifiable from this data for {', '.join(bad)} (too few spend "
                       "levels): don't trust predictions at other spend levels; a scale-up "
                       "test would help")
        if soft:
            msg.append(f"weakly identified for {', '.join(soft)}: returns near current spend "
                       "are reliable, large moves rely partly on assumptions")
        health["checks"].append({"name": "Curve shape", "status": "REVIEW", "channels": weak,
                                 "message": "Curve shape " + "; ".join(msg) + "."})
        if health["status"] == "PASS":
            health["status"] = "REVIEW"
            health["summary"] = "Passed with reviews: look at the flagged checks."
    model_info = {
        "model_name": model_name, "engine": meta["engine"], "outcome": outcome,
        "currency": currency, "period": f"{dates[0]}/{dates[-1]}", "period_weeks": len(dates),
        "total_outcome": total, "baseline_outcome": total - media - syn_total,
        "ci_level": ci_level, "uncertainty_kind": "posterior", "interpolation": "pchip",
        "data_fingerprint": meta.get("data_fingerprint"),
        "geos": geo_info, "synergies": synergy_info,
        "synergy_approximation_error": approx_err if data["interactions"] else None,
        "notes": notes, "health": health, "carryover": carry,
        "calibration": with_experiments(
            calibration_record(spec["calibration"], spec["calibration_notes"]) | {
                "method": "Lift tests as an extra likelihood term in the hb model"},
            experiment_record(data, post, keep, ci_level))
        | ({"synergy": {
            "method": "2x2 factorial interactions as a likelihood on the synergy term: "
                      "gamma * (s_a' - s_a) * (s_b' - s_b) summed over the both-changed geos",
            "tests": spec["synergy_calibration"]}} if spec.get("synergy_calibration") else {}),
    }
    model_info["chains"] = hb_chains(post, meta, spec, channels, keep, loglik,
                                     {c: curve[c][1.0].sum(axis=1) / float(spend_g[c].sum())
                                      if spend_g[c].sum() else np.full(len(keep), np.nan)
                                      for c in range(C)})
    band = (None, None)
    if (~data["train"]).any():
        try:      # every posterior draw: a 5% tail from the 200 exported ones rests on ~10
            band = holdout_band(np, data, post, np.arange(total_draws), seed)
        except Exception as e:     # the point predictions stay; grading reads "no interval"
            health.setdefault("notes", []).append(f"Holdout predictive interval unavailable: {e}")
    preds = holdout_rows(data["dates"], nat_y, nat_p, spec["holdout"], *band)
    return {"model_info": model_info, "channel_summary": summary, "response_curves": curves,
            "response_curve_draws": draws, "interactions": inters,
            "interaction_draws": inter_draws, "creative_summary": creative_rows,
            "creative_attribute_effects": attr_rows,
            **({"holdout_predictions": preds} if preds else {})}


# --------------------------------------------------------------------- CLI

def _common(p: argparse.ArgumentParser) -> None:
    p.add_argument("--out", required=True, help="folder to write the export to")
    p.add_argument("--currency", default="")
    p.add_argument("--model-name", default="hb-mmm")
    p.add_argument("--outcome", default="revenue")
    p.add_argument("--draws", type=int, default=200, help="posterior draws to export")


# Half-saturation prior (v0.9): x_half ~ LogNormal(log x_ref, HALF_SAT_SDLOG),
# 90% from 0.32x to 3.2x the reference spend; effect at x_ref ~ HalfNormal.
HALF_SAT_SDLOG = 0.7
ROI_PRIOR_SIGMA = ROI_PRIOR[1]      # the ROI prior's log-scale sigma, unless model_spec sets it
EFFECT_AT_REF_SD = 0.25
HB_ADSTOCK_DEFAULT = (2.0, 2.0)     # alpha ~ Beta(2, 2) unless model_spec.adstock_prior
EVENT_PRIOR_SD = 0.5                # an event geo-week's shift, scaled outcome units

# A channel's curve shape is learned from the spend levels it was seen at.
# Rules fixed 2026-12-08, before they were applied to business C or any
# other data. I changed the form first (distinct spend levels and their
# range; the half-saturation interval against its prior's), then chose the
# values below without a reference to set them by. They replaced, before it
# was ever applied, my first rule from the same day: on-air spend varying
# less than 1.5x, p90 / p10. See docs/validation.md#curve-shape. Spend is each geo's weekly spend over that geo's mean, on-air
# training weeks only, pooled across geos.
SHAPE_LEVEL_RATIO = 1.25      # spend levels are bins 25% wide (in log spend)
SHAPE_LEVEL_MIN_SHARE = 0.02  # a level counts if it holds at least 2% of on-air weeks
SHAPE_MIN_LEVELS = 4          # at least 4 distinct levels ...
SHAPE_MIN_RANGE = 2.0         # ... spanning at least 2x (p95 / p5)
SHAPE_MAX_WIDTH_RATIO = 0.5   # posterior 90% interval of the half-saturation point at
                              # most half as wide as the prior's
# lam ~ Gamma(3, rate 3): its 5% and 95% quantiles (chi-square 6 df / 6), so the
# half-saturation point ln(3) / lam has the prior 90% interval below.
_LAM_Q05, _LAM_Q95 = 1.6354 / 6, 12.5916 / 6
X_HALF_PRIOR_90 = (math.log(3) / _LAM_Q95, math.log(3) / _LAM_Q05)
# The two signals mean different things, so they are reported separately.
SHAPE_LEVELS_NOTE = ("Curve shape not identifiable from this data: {why}. Don't trust "
                     "predictions at other spend levels; a scale-up test (spend at a new "
                     "level in some regions) would show the shape.")
SHAPE_CONTRACTION_NOTE = ("Curve shape only weakly identified: {why}. Returns near current "
                          "spend are reliable; large moves rely partly on the model's "
                          "assumptions about the curve.")


# Regional differences. Threshold set 2026-12-08 before the rule was applied
# to any fit (but after sample B's geo-spread intervals had been seen in its
# recovery check): 0.05 on the log scale, about +-5% between regions.
GEO_SD_DISTINGUISHABLE = 0.05
GEO_DIFF_MESSAGES = {
    "none": "no meaningful regional differences",
    "indistinguishable": "regional differences may exist but can't be distinguished from "
                         "this data",
    "differ": "regions differ",
}


def geo_differences(data: dict, post: dict, ci_level: float = 0.9) -> dict | None:
    """Per channel, the interval of the geo spread (sd of the log effect across
    geos) and one of three readings: the whole interval below the threshold:
    "none"; it straddles the threshold: "indistinguishable"; it lies above:
    "differ", with each geo's effect relative to the channel's. None for a
    single geo."""
    import numpy as np

    if len(data["geos"]) < 2 or "geo_sd" not in post:
        return None
    tail = (1 - ci_level) / 2
    thr = GEO_SD_DISTINGUISHABLE
    out = {}
    for c, name in enumerate(data["channels"]):
        lo, hi = (float(v) for v in np.quantile(post["geo_sd"][:, c], [tail, 1 - tail]))
        status = "none" if hi < thr else "differ" if lo >= thr else "indistinguishable"
        row = {"geo_sd_interval": [round(lo, 4), round(hi, 4)], "status": status,
               "distinguishable": status == "differ", "message": GEO_DIFF_MESSAGES[status]}
        if status == "differ" and "beta" in post and "beta_channel" in post:
            rel = np.asarray(post["beta"])[:, :, c] / np.asarray(post["beta_channel"])[:, None, c]
            row["by_geo"] = {g: {"relative_effect": round(float(rel[:, k].mean()), 4),
                                 "interval": [round(float(v), 4) for v in
                                              np.quantile(rel[:, k], [tail, 1 - tail])]}
                             for k, g in enumerate(data["geos"])}
        out[name] = row
    by = {st: [n for n, r in out.items() if r["status"] == st] for st in GEO_DIFF_MESSAGES}
    note = " ".join(f"{', '.join(v)}: "
                    f"{GEO_DIFF_MESSAGES[st]}." for st, v in by.items() if v)
    if by["indistinguishable"] or by["none"]:
        note += (" Per-region figures for these are pooled toward the national one, with "
                 "wide intervals; on simulated data with about 25% noise, per-geo differences "
                 "were weakly identified under either prior (docs/validation.md).")
    return {"channels": out, "threshold": thr, "note": note}


def model_version(post: dict, saturation: str) -> dict:
    """Which hb model the posterior comes from. A logistic fit without
    x_half is v0.8's lam parameterisation, superseded by half-saturation."""
    if "x_half" in post:
        return {"version": "v0.9", "parameterisation": "half_saturation", "superseded": False}
    if saturation != "logistic":
        return {"version": "v0.9", "parameterisation": saturation, "superseded": False}
    return {"version": "v0.8", "parameterisation": "lam (pre-half-saturation)",
            "superseded": True,
            "note": ("Fitted with v0.8's saturation parameterisation (lam ~ Gamma(3, 3)), "
                     "before half-saturation. Superseded: don't use it for experiment design; "
                     "refit with the current model.")}


def _saturation_prior(spec_in: dict, sat: str) -> str:
    v = spec_in.get("saturation_prior", "half_saturation" if sat == "logistic" else "lam")
    if v not in ("half_saturation", "lam"):
        raise UserValueError(
            what=f"model_spec.saturation_prior must be half_saturation or lam; got {v!r}.",
            why="those are the two ways hb parameterises its saturation prior.",
            next_step=("set model_spec.saturation_prior to \"half_saturation\" (the default "
                       "for logistic) or \"lam\", or leave it out."))
    if v == "half_saturation" and sat != "logistic":
        raise UserValueError(
            what=f"saturation_prior half_saturation needs logistic saturation; saturation is {sat!r}.",
            why="the half-saturation prior is defined on the logistic curve only.",
            next_step=("set model_spec.saturation to \"logistic\", or set "
                       "model_spec.saturation_prior to \"lam\"."))
    return v


def _spread(spec_in: dict, key: str, default: float) -> float:
    """A prior's spread from model_spec (a prior sensitivity refit loosens
    one); the shipped value when the config doesn't set it."""
    v = spec_in.get(key, default)
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or v <= 0:
        raise UserValueError(
            what=f"model_spec.{key} must be a positive number; got {v!r}.",
            why="it is the spread of a LogNormal prior, which must be positive.",
            next_step=f"set model_spec.{key} to a positive number (the default is {default}), "
                      "or remove it.")
    return float(v)


def _effect_prior(spec_in: dict, sat: str) -> str:
    from .priors import PRIORS_DOCS, effect_prior_kind
    v = effect_prior_kind(spec_in)
    if v == "roi" and _saturation_prior(spec_in, sat) != "half_saturation":
        raise UserValueError(
            what="effect_prior roi needs the half-saturation logistic model.",
            why=("the ROI-scaled prior sets the effect at reference spend, which only the "
                 "half-saturation logistic model has."),
            next_step=("in the fit config, set "
                       "\"model_spec\": {\"saturation\": \"logistic\", \"saturation_prior\": "
                       "\"half_saturation\", \"effect_prior\": \"roi\"}, or set "
                       "\"model_spec\": {\"effect_prior\": \"default\"}. The options are "
                       f"explained at {PRIORS_DOCS}"))
    return v


BASELINES = ("linear", "spline")


def _baseline(spec_in: dict) -> dict:
    """model_spec.baseline: {"type": "linear"} (v0.9: a linear trend per geo)
    or {"type": "spline", "knots": 13, "step_sd": 0.05}: a national cubic
    B-spline on ``knots`` positions over the weeks, both end weeks included
    (as Meridian places its knots), whose coefficients follow a random walk
    with Normal(0, step_sd) steps on the scaled outcome, plus each geo's
    intercept and linear trend (business D plan point 4)."""
    b = dict(spec_in.get("baseline") or {"type": "linear"})
    kind = b.get("type", "linear")
    if kind not in BASELINES:
        raise UserValueError(
            what=f"model_spec.baseline.type must be one of {BASELINES}; got {kind!r}.",
            why="hb's baseline is a linear trend per geo or a national spline.",
            next_step=f"set model_spec.baseline.type to one of {', '.join(BASELINES)}.")
    if kind == "linear":
        return {"type": "linear"}
    knots, step = int(b.get("knots", 13)), float(b.get("step_sd", 0.05))
    if knots < 2:
        raise UserValueError(
            what=f"model_spec.baseline.knots must be at least 2 (both end weeks); it is {knots}.",
            why="the spline places a knot on the first and the last week.",
            next_step="set model_spec.baseline.knots to 2 or more (the default is 13).")
    if step <= 0:
        raise UserValueError(
            what=f"model_spec.baseline.step_sd must be positive; it is {step}.",
            why="it is the spread of the spline's random-walk steps.",
            next_step="set model_spec.baseline.step_sd above 0 (the default is 0.05).")
    return {"type": "spline", "knots": knots, "step_sd": step}


def _geo_weeks(config: dict, key: str) -> list[tuple[str, str]]:
    """[[geo, date], ...] from the fit config (filled from the anomaly rule's
    output, never from a data card)."""
    out = []
    for item in config.get(key) or []:
        if not (isinstance(item, (list, tuple)) and len(item) == 2):
            raise UserValueError(
                what=f"{key} entries are [geo, date], got {item!r}.",
                why="each entry names one geo and one week.",
                next_step=f'write {key} as a list of pairs, e.g. [["north", "2024-03-04"]].')
        out.append((str(item[0]), _parse_date(item[1], key)))
    if len(set(out)) != len(out):
        dupes = sorted({x for x in out if out.count(x) > 1})
        raise UserValueError(
            what=f"{key} lists a geo-week twice: {dupes[0]}.",
            why="each geo-week can be listed once.",
            next_step=f"remove the repeated entries from {key}.")
    return out


def spline_basis(n_weeks: int, knots: int, degree: int = 3):
    """(T, knots + degree - 1) cubic B-spline basis on week index 0..T-1,
    with ``knots`` positions spaced evenly over the first and last week,
    both included (Meridian 2.2.2 places its knots the same way), and
    clamped ends. Rows sum to 1."""
    import numpy as np

    t = np.arange(n_weeks, dtype=float)
    k = np.linspace(0.0, n_weeks - 1.0, knots)
    tk = np.concatenate([[k[0]] * degree, k, [k[-1]] * degree])
    nb = len(tk) - degree - 1
    # Cox-de Boor; the last week belongs to the last interval.
    B = np.zeros((n_weeks, len(tk) - 1))
    for i in range(len(tk) - 1):
        if tk[i] < tk[i + 1]:
            B[:, i] = (t >= tk[i]) & (t < tk[i + 1])
    last = max(i for i in range(len(tk) - 1) if tk[i] < tk[i + 1])
    B[t == tk[-1], last] = 1.0
    for d in range(1, degree + 1):
        nxt = np.zeros((n_weeks, len(tk) - 1 - d))
        for i in range(len(tk) - 1 - d):
            a = (t - tk[i]) / (tk[i + d] - tk[i]) * B[:, i] if tk[i + d] > tk[i] else 0.0
            b = ((tk[i + d + 1] - t) / (tk[i + d + 1] - tk[i + 1]) * B[:, i + 1]
                 if tk[i + d + 1] > tk[i + 1] else 0.0)
            nxt[:, i] = a + b
        B = nxt
    assert B.shape[1] == nb
    return B, k


def reference_spend(total, scale, train):
    """Each channel's median on-air weekly spend over its geo's mean spend,
    training weeks only: x_ref for the half-saturation prior. Spend only."""
    import numpy as np

    x = total[:, :, np.asarray(train, bool)] / scale[:, :, None]
    return np.array([float(np.median(x[c][x[c] > 0])) if (x[c] > 0).any() else 1.0
                     for c in range(len(x))])


def x_half_prior_90(data: dict, post: dict, c: int) -> tuple[float, float]:
    """The prior 90% interval of channel c's half-saturation point."""
    if "x_half" in post:
        z = 1.6448536 * data.get("half_saturation_sdlog", HALF_SAT_SDLOG)
        return (float(data["x_ref"][c] * math.exp(-z)), float(data["x_ref"][c] * math.exp(z)))
    return X_HALF_PRIOR_90


def spend_levels(x) -> dict:
    """Distinct spend levels and their range for one channel's on-air relative
    spend (any shape; zeros are off-air weeks and ignored)."""
    import numpy as np

    on = np.asarray(x, float).ravel()
    on = on[on > 0]
    if on.size == 0:
        return {"levels": 0, "range": None, "weeks_on": 0}
    bins = np.floor(np.log(on) / math.log(SHAPE_LEVEL_RATIO)).astype(int)
    _, counts = np.unique(bins, return_counts=True)
    levels = int((counts >= SHAPE_LEVEL_MIN_SHARE * on.size).sum())
    rng = float(np.quantile(on, 0.95) / np.quantile(on, 0.05))
    return {"levels": levels, "range": round(rng, 3), "weeks_on": int(on.size)}


def half_saturation_width_ratio(lam_draws, prior_90=None) -> float:
    """Posterior 90% interval width of the half-saturation point ln(3)/lam,
    over the prior's (by default the Gamma(3, 3) lam prior's)."""
    import numpy as np

    pl, ph = prior_90 or X_HALF_PRIOR_90
    xh = math.log(3) / np.asarray(lam_draws, float)
    lo, hi = np.quantile(xh, [0.05, 0.95])
    return float((hi - lo) / (ph - pl))


def judge_shape(levels: dict, width_ratio: float | None) -> dict:
    """Two separate signals. ``spend_levels``: the data show the channel at too
    few spend levels, so its shape is not identifiable. ``contraction``: the
    levels are there but the posterior barely narrows the half-saturation
    point, so the shape is weakly identified. ``status`` is "identified",
    "not identifiable" (the spend-level rule fails) or "weakly identified"
    (only the contraction rule fails)."""
    levels_ok = levels["levels"] >= SHAPE_MIN_LEVELS and (levels["range"] or 0) >= SHAPE_MIN_RANGE
    contraction_ok = width_ratio is None or width_ratio <= SHAPE_MAX_WIDTH_RATIO
    out = {"distinct_spend_levels": levels["levels"], "spend_range": levels["range"],
           "half_saturation_width_ratio": None if width_ratio is None
           else round(width_ratio, 3),
           "spend_levels_ok": levels_ok, "contraction_ok": contraction_ok,
           "shape_identified": levels_ok and contraction_ok,
           "status": ("identified" if levels_ok and contraction_ok
                      else "not identifiable" if not levels_ok else "weakly identified")}
    if not levels_ok:
        out["note"] = SHAPE_LEVELS_NOTE.format(why=(
            f"its on-air weeks sit at {levels['levels']} distinct spend level(s) spanning "
            f"{levels['range'] or 0:.2f}x (needs {SHAPE_MIN_LEVELS} levels spanning "
            f"{SHAPE_MIN_RANGE:g}x)"))
    if not contraction_ok:
        out["contraction_note"] = SHAPE_CONTRACTION_NOTE.format(why=(
            f"the half-saturation point's 90% interval is {width_ratio:.0%} as wide as the "
            f"prior's (needs at most {SHAPE_MAX_WIDTH_RATIO:.0%})"))
        if levels_ok:
            out["note"] = out["contraction_note"]
    return out


def shape_identification(data: dict, post: dict) -> dict:
    """Per channel: distinct spend levels and range (training weeks, each geo's
    spend over its own mean), the half-saturation point's posterior
    contraction, and whether the curve's shape is identifiable."""
    import numpy as np

    train = np.asarray(data["train"], bool)
    lam = post.get("lam")
    out = {}
    for c, name in enumerate(data["channels"]):
        x = data["total"][c][:, train] / data["scale"][c][:, None]
        ratio = (half_saturation_width_ratio(np.asarray(lam)[:, c], x_half_prior_90(data, post, c))
                 if lam is not None else None)
        out[name] = judge_shape(spend_levels(x), ratio)
    return out


PRIOR_ROI_METHOD = ("ROI draws from the model's priors, no refit: pm.sample_prior_predictive on "
                    "the fit's model graph, then the exporter's own extract on those draws, so "
                    "switch-off ROI (synergy included) is read as for the posterior.")


def prior_roi(data: dict, post: dict, meta: dict, spec: dict, n_draws: int = CONTRACTION_DRAWS,
              seed: int = 0) -> dict:
    """model_info's ``prior_roi`` block: ``n_draws`` switch-off ROI draws
    per channel sampled from the fit's priors (no refit), and as many
    posterior draws (round 2 R4: contraction needs 1,000 of each; the
    export's own draws stay as they are). Both go through ``extract`` and
    ``MMMResults`` exactly as the export's do."""
    pm, _ = check_pymc()
    model = build_model(data)
    names = [k for k in post if k in model.named_vars]
    with model:
        pr = pm.sample_prior_predictive(draws=n_draws, var_names=names, random_seed=seed).prior
    prior_post = {k: pr[k].values.reshape(-1, *pr[k].shape[2:]) for k in names}
    one_chain = {**spec, "sampling": {**spec["sampling"], "chains": 1}}   # prior draws: one chain
    posterior = roi_draws_of(data, post, meta, spec, n_draws, seed)
    return {"draws": int(n_draws), "seed": int(seed), "method": PRIOR_ROI_METHOD,
            "roi_definition": "switch_off",
            "channels": roi_draws_of(data, prior_post, meta, one_chain, n_draws, seed),
            "posterior_draws": len(next(iter(posterior.values()), [])),
            "posterior_method": POSTERIOR_ROI_METHOD, "posterior": posterior}


def roi_draws_of(data: dict, params: dict, meta: dict, spec: dict, n_draws: int,
                 seed: int = 0) -> dict[str, list[float]]:
    """Switch-off ROI per draw and channel for any parameter draws, read
    through ``extract`` and ``MMMResults`` exactly as an export's are."""
    import tempfile

    from .export_common import write_export
    from .results import MMMResults

    export = extract(data, params, meta, spec, n_draws=n_draws, seed=seed)
    with tempfile.TemporaryDirectory() as tmp:
        res = MMMResults.load(write_export(export, tmp))
        return {c: res.roi_draws(c) for c in res.channels}


def prior_params(data: dict, n_draws: int, seed: int) -> dict:
    """``n_draws`` draws of every parameter from the fit's own priors
    (draws first), sampled on the model's graph."""
    pm, _ = check_pymc()
    model = build_model(data)
    names = [k for k in POSTERIOR_VARS if k in model.named_vars]
    with model:
        pr = pm.sample_prior_predictive(draws=n_draws, var_names=names, random_seed=seed).prior
    return {k: pr[k].values.reshape(-1, *pr[k].shape[2:]) for k in names}


def simulate_sales(data: dict, params: dict, seed: int):
    """Sales histories (draws, geos, training weeks) in the outcome's units:
    each draw's model mean plus its own weekly noise, as ``holdout_band``
    adds it, on a random stream of its own."""
    import numpy as np

    rng = np.random.default_rng([int(seed), 2])
    train = data["train"]
    n = len(params["sigma"])
    sims = np.empty((n, len(data["geos"]), int(train.sum())))
    for i in range(n):
        p = _draw_params(params, i)
        sd = np.asarray(p["sigma"], dtype=float)[:, None] * data["ymean"][:, None]
        mu = _predict(np, data, p)[:, train]
        sims[i] = mu + sd * rng.standard_normal(mu.shape)
    return sims


def prior_sales(data: dict) -> dict:
    """prior_check.json's trial block (0.12.2, priors.SALES_KEY): can the
    priors produce a sales history like the training weeks'? Recorded only:
    a simulation that can't run is "not assessed" with its reason and never
    stops the export."""
    from .priors import SALES_DRAWS, SALES_SEED, sales_check, sales_not_assessed

    try:
        sims = simulate_sales(data, prior_params(data, SALES_DRAWS, SALES_SEED), SALES_SEED)
        train = data["train"]
        return sales_check(sims, data["y"][:, train], data["obs_mask"][:, train]) | {"seed": SALES_SEED}
    except PyMCNotAvailable as e:
        return sales_not_assessed(e.what)
    except Exception as e:
        return sales_not_assessed(f"simulating sales failed ({type(e).__name__}: {e})")


def write_prior_check(data: dict, spec: dict, out) -> Path | None:
    """The prior predictive check beside the export (prior_check.json), so
    grading runs priors-imply-absurd-media-share (0.12.1). It is the fit
    gate's own calculation on the prepared data and the priors, with the
    fit's seed: no posterior is read and nothing is refitted. A model the
    check can't read (it covers the half-saturation logistic model only)
    writes nothing, and says why; grading then lists the check as not
    assessed."""
    from .priors import hb_prior_check
    try:
        report = hb_prior_check(data, seed=int(spec["sampling"]["seed"]))
    except UserValueError:
        print(f"Note: prior_check.json not written: the prior check covers hb's half-saturation "
              f"logistic model only (this model: saturation {data['saturation']!r}, saturation_prior "
              f"{data['saturation_prior']!r}).")
        return None
    path = Path(out) / "prior_check.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    write_text(path, json.dumps(report, indent=1) + "\n")
    return path


def _export(model_dir, args) -> Path:
    data, post, meta, spec = load_saved(model_dir)
    export = extract(data, post, meta, spec, n_draws=args.draws, currency=args.currency,
                     model_name=args.model_name, outcome=args.outcome)
    # 1,000 prior and posterior ROI draws for contraction (Phase 3 round 2, R4).
    export["model_info"]["prior_roi"] = prior_roi(data, post, meta, spec, CONTRACTION_DRAWS)
    out = write_export(export, args.out)
    write_prior_check(data, spec, out)
    if meta.get("config", {}).get("calibration_experiments"):
        stamp(out, meta["config"]["calibration_experiments"])
    from .export_common import stamp_spend_range
    stamp_spend_range(out, meta["config"], meta.get("base_dir"))
    print(f"Wrote rapid-mmm export to {out}")
    return out


def main_fit(argv: list[str] | None = None) -> None:
    from .speed import pin_threads
    pin_threads()
    p = argparse.ArgumentParser(description="Fit rapid-mmm's hierarchical Bayesian MMM (hb) "
                                            "in PyMC and export it.")
    p.add_argument("--config", required=True, help="JSON fit config (see docs/engines.md)")
    p.add_argument("--model-dir", help="where to keep the posterior (default: OUT/hb_model)")
    p.add_argument("--strict-data", action="store_true",
                   help="diagnose the data first and refuse to fit data that is not ready")
    _common(p)
    args = p.parse_args(argv)
    # The checkout guard and the data-readiness gate need no hb packages (the
    # gate checks its own extra), so they run first, as before v0.12; fit()
    # checks the hb extra before numpy, PyMC or PyTensor load.
    from .checkout import require_checkout
    require_checkout(args.config)
    cfg_path = Path(args.config)
    config = json.loads(cfg_path.read_text(encoding="utf-8"))
    if args.strict_data or config.get("data_readiness") == "strict":
        from .diagnose import require_ready
        require_ready(cfg_path, args.out, currency=getattr(args, "currency", None))
    config, registry_cal = pull_for_fit("hb", config, cfg_path, Path(args.out))
    for note in registry_cal["notes"]:
        print(f"Note: {note}")
    config["calibration_experiments"] = registry_cal
    model_dir = Path(args.model_dir or Path(args.out) / "hb_model")
    data = read_data(config, cfg_path.parent)
    fit(config, model_dir, cfg_path.parent)
    _export(model_dir, args)
    from .export_common import record_fit_identity, register_export, say
    record_fit_identity(args.out, model_dir, config)
    write_profile(args.out, config, data)
    print(f"Saved the posterior to {model_dir}")
    record_run(args.out, engine="hb", config=config, action="fit")
    say(register_export(args.out))
    from .priors import record_trial
    record_trial(args.out, lambda: prior_sales(load_saved(model_dir)[0]))


def main_export(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description="Export an hb fit saved by rapid-mmm-fit-hb.")
    p.add_argument("--model", required=True, help="the folder rapid-mmm-fit-hb saved")
    _common(p)
    args = p.parse_args(argv)
    require_extra("hb", "rapid-mmm-export-hb")      # before numpy loads
    from .export_common import (carry_forward, read_info, register_export, restored_on_failure,
                                same_fit_file, say)
    previous = read_info(args.out)
    profile = same_fit_file(args.out, args.model, PROFILE)      # before write_export clears it
    with restored_on_failure(args.out):
        _export(args.model, args)
        say(carry_forward(args.out, previous, args.model, profile=profile)[1])
    record_run(args.out, engine="hb", action="export")
    say(register_export(args.out))
    from .priors import record_trial
    record_trial(args.out, lambda: prior_sales(load_saved(args.model)[0]))


if __name__ == "__main__":
    main_export()
