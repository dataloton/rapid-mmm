"""Meridian's converted ROI prior from an experiment (R13, R16 item 2, flag C).

A go-dark or heavy-up measures the experiment, not the channel's switch-off
ROI that Meridian's ROI prior describes. So the uncalibrated fit's own export
predicts that experiment (``predict_experiment``: the record's region, weeks
and spend, through the design code's curve and carryover), and the
channel's ROI draws are scaled draw by draw by measured / predicted, with
the measured lift drawn from Normal(lift, sqrt(se^2 + tau^2)): the
method's se and the record's structural spread, as the registry's
``calibration_se`` gives it. A prior of the chosen
family is fitted to the product draws. It is a labelled sensitivity
("converted with the uncalibrated fit's own prediction"), never the main
route: a scale ratio can't fix a shape error in the model's carryover.

``family`` (a fit config's ``converted_prior_family``):

- ``"lognormal_median"``, the default (fallback (c), adopted 2026-12-11):
  a LogNormal matching the draws' median exactly and their 90% log width,
  with both tails' errors reported. On business E's TV both tails miss by
  about 59%.
- ``"truncated_normal"``: a Normal truncated at zero fitted to the 5th,
  50th and 95th percentiles, refused beyond 5% on any of them (0.3% on
  E's TV). Not the default: its one Meridian fit on E (GitHub run
  48840477424) had 3.9% divergent transitions, likely at the hard bound
  at zero where the prior puts weight. A Gamma, the next candidate,
  can't get within 13% of E's quantiles.
- ``"lognormal"``: v0.10's LogNormal from the log draws' mean and sd
  (business E's committed calibrated export).

Pure Python plus numpy, run here from an export; the calibrated fit itself
runs where Meridian runs.
"""
from __future__ import annotations

import csv
import math
from pathlib import Path

from .errors import InternalError, UserValueError
from .registry import calibration_se

LABEL = "sensitivity: converted with the uncalibrated fit's own prediction (R13)"
TARGET = "experiment_prediction"
MIN_POSITIVE_SHARE = 0.9          # my value, fixed before any business E run
QUANTILE_TOLERANCE = 0.05         # each of the three quantiles within 5% (decided 2026-12-11)
FAMILIES = ("truncated_normal", "lognormal", "lognormal_median")
DEFAULT_FAMILY = "lognormal_median"   # fallback (c), adopted 2026-12-11 (module docstring)
# The truncated Normal's upper bound, in scales above its loc: a finite
# bound for Meridian's backend (no mass beyond it in float64), so the prior
# is a Normal truncated at zero in effect.
HIGH_SCALES = 40.0
Z90 = 1.6448536269514722


def region_history(weekly_csv: str | Path, channel: str, geos, *, period=None,
                   geo_col: str = "geo", date_col: str = "date") -> dict:
    """The treated regions' share of the channel's spend and their average
    weekly spend in on-air weeks, over the model's weeks (``period``: the
    export's "start/end")."""
    lo, hi = (period.split("/") if period else (None, None))
    col = f"{channel}_spend"
    tot = mine = 0.0
    on: dict[str, list[float]] = {}
    # utf-8-sig: Excel's "CSV UTF-8" starts with a byte-order mark, which
    # plain utf-8 leaves in the first column's name.
    with open(weekly_csv, newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            d = row[date_col]
            if (lo and d < lo) or (hi and d > hi):
                continue
            v = float(row[col] or 0)
            tot += v
            if row[geo_col] in geos:
                mine += v
                if v > 0:
                    on.setdefault(d, []).append(v)
    weeks_on = len(on)
    return {"share": mine / tot if tot else 0.0, "weeks_on": weeks_on,
            "mean_on_week": (mine / weeks_on) if weeks_on else 0.0}


def predict_experiment(r, record: dict, hist: dict) -> list[float]:
    """Per draw: the model's predicted lift over the record's measured weeks
    (its ``weeks`` at x + delta_x, then the rest back at x), in the treated
    regions, from the export ``r`` (MMMResults). Spend level is the test's x
    against the regions' history (``region_history``); curve draw d is paired
    with adstock draw d, as in designs."""
    from .design import carryover_levels, channel_change, model_on_air_share

    ch = record["channel"]
    treated = list(record["geos"]["treatment"])
    x = sum(record["spend"]["x"].values())
    dx = sum(record["spend"]["delta_x"].values())
    factor = (x + dx) / x
    weeks = int(record["weeks"])
    cool = int(record.get("measured_weeks", weeks)) - weeks
    fn, why = carryover_levels(r, ch, factor, weeks, cool)
    if fn is None:
        raise UserValueError(
            what=f"experiment {record.get('id', ch)}: no usable carryover for {ch}: {why}",
            why=("predicting the experiment needs the fit's carryover for the channel, "
                 "and a model's carryover is never assumed."),
            next_step=(f"use an uncalibrated fit (meridian_fit) whose export carries adstock for "
                       f"{ch}, or leave this experiment out of the converted prior."))
    s = model_on_air_share(r, ch) or 1.0
    level = x / hist["mean_on_week"]
    return channel_change(r, ch, factor, treated, hist["share"], 1 / s,
                          level=level, week_levels=fn)


def _lognormal(values) -> dict:
    import numpy as np

    lv = np.log(np.asarray(values, dtype=float))
    return {"mu": float(lv.mean()), "sigma": float(lv.std(ddof=1))}


def truncated_normal_quantiles(loc: float, scale: float, low: float = 0.0,
                               high: float | None = None,
                               probs=(0.05, 0.5, 0.95)) -> list[float]:
    """Quantiles of Normal(loc, scale) truncated to [low, high] (high None:
    loc + HIGH_SCALES * scale): loc + scale * Phi^-1(Phi(a) + p (Phi(b) - Phi(a)))."""
    import math
    from statistics import NormalDist

    nd = NormalDist()

    def phi(x):   # erfc keeps the lower tail exact (NormalDist.cdf(-9) is 0)
        return 0.5 * math.erfc(-x / math.sqrt(2))

    high = loc + HIGH_SCALES * scale if high is None else high
    a, b = (low - loc) / scale, (high - loc) / scale
    out = []
    if a > 0:
        # The bound is above loc: work in upper-tail probabilities, which
        # keep their precision where Phi(a) rounds to 1 (loc many scales
        # below zero).
        qa, qb = phi(-a), phi(-b)
        for p in probs:
            u = min(max(qa - p * (qa - qb), 1e-300), 1 - 1e-16)
            out.append(loc - scale * nd.inv_cdf(u))
        return out
    fa, fb = phi(a), phi(b)
    for p in probs:
        u = min(max(fa + p * (fb - fa), 1e-300), 1 - 1e-16)
        out.append(loc + scale * nd.inv_cdf(u))
    return out


def _worst_error(got, want) -> float:
    return max(abs(g / w - 1) for g, w in zip(got, want))


def fit_truncated_normal(q05: float, q50: float, q95: float) -> dict:
    """The Normal truncated at zero whose 5th, 50th and 95th percentiles are
    closest to the targets: the smallest worst relative error over the
    three (Nelder-Mead on loc and log scale from the untruncated Normal's
    values; deterministic). Returns loc, scale, low, high, its quantiles
    and the worst error."""
    import math

    q05, q50, q95 = float(q05), float(q50), float(q95)
    want = (q05, q50, q95)
    if not 0 < q05 < q50 < q95:
        raise InternalError(f"quantiles must be positive and increasing: {want}")

    def f(v):
        loc, scale = v[0], math.exp(v[1])
        return _worst_error(truncated_normal_quantiles(loc, scale), want)

    # Nelder-Mead (fixed coefficients and iterations, so the fit is exact to repeat).
    x0 = [q50, math.log((q95 - q05) / (2 * Z90))]
    pts = [x0, [x0[0] + 0.1 * q50, x0[1]], [x0[0], x0[1] + 0.1]]
    vals = [f(p) for p in pts]
    for _ in range(2000):
        order = sorted(range(3), key=vals.__getitem__)
        pts, vals = [pts[i] for i in order], [vals[i] for i in order]
        if abs(vals[2] - vals[0]) < 1e-12 and max(
                abs(pts[i][k] - pts[0][k]) for i in (1, 2) for k in (0, 1)) < 1e-10:
            break
        c = [(pts[0][k] + pts[1][k]) / 2 for k in (0, 1)]
        r = [c[k] + (c[k] - pts[2][k]) for k in (0, 1)]
        fr = f(r)
        if fr < vals[0]:
            e = [c[k] + 2 * (c[k] - pts[2][k]) for k in (0, 1)]
            fe = f(e)
            pts[2], vals[2] = (e, fe) if fe < fr else (r, fr)
        elif fr < vals[1]:
            pts[2], vals[2] = r, fr
        else:
            k_ = [c[k] + 0.5 * (pts[2][k] - c[k]) for k in (0, 1)]
            fk = f(k_)
            if fk < vals[2]:
                pts[2], vals[2] = k_, fk
            else:
                for i in (1, 2):
                    pts[i] = [pts[0][k] + 0.5 * (pts[i][k] - pts[0][k]) for k in (0, 1)]
                    vals[i] = f(pts[i])
    best = min(range(3), key=vals.__getitem__)
    loc, scale = pts[best][0], math.exp(pts[best][1])
    got = truncated_normal_quantiles(loc, scale)
    return {"loc": loc, "scale": scale, "low": 0.0, "high": loc + HIGH_SCALES * scale,
            "q05_q50_q95": got, "max_quantile_error": _worst_error(got, want)}


def lognormal_median_fit(q05: float, q50: float, q95: float) -> dict:
    """Fallback (c): a LogNormal with the draws' median exactly and their
    90% log width; both tails' relative errors reported."""
    import math

    q05, q50, q95 = float(q05), float(q50), float(q95)
    mu = math.log(q50)
    sigma = (math.log(q95) - math.log(q05)) / (2 * Z90)
    got = lognormal_quantiles(mu, sigma)
    return {"mu": mu, "sigma": sigma, "q05_q50_q95": got,
            "tail_errors": [got[0] / q05 - 1, got[2] / q95 - 1],
            "max_quantile_error": _worst_error(got, (q05, q50, q95))}


def convert(record: dict, predicted, roi_draws, *, seed: int = 0,
            min_positive_share: float = MIN_POSITIVE_SHARE,
            family: str = DEFAULT_FAMILY) -> dict:
    """The converted prior for one record: ratio_d = measured_d / predicted_d
    with measured_d ~ Normal(lift, sqrt(se^2 + tau^2)), times the channel's ROI draw d; a
    prior of ``family`` fitted to the positive products (module docstring).
    Refused (ValueError, with the reason) when the ratio is positive on
    fewer than ``min_positive_share`` of draws (a positive prior can't
    carry a sign the model disagrees with), or when the truncated Normal
    misses a quantile by more than QUANTILE_TOLERANCE."""
    if family not in FAMILIES:
        raise UserValueError(
            what=f"converted_prior_family {family!r} isn't a known prior family.",
            why="the converted prior is built only in the families listed below.",
            next_step=f"use one of {', '.join(FAMILIES)}, or leave it out for the default.")
    import numpy as np

    pred = np.asarray(predicted, dtype=float)
    roi = np.asarray(roi_draws, dtype=float)
    if pred.shape != roi.shape:
        raise InternalError(f"{pred.size} predictions for {roi.size} ROI draws: pair them by draw")
    lift = record["lift"]
    # The lift's uncertainty is the registry's sqrt(se^2 + tau^2), as on
    # every other route (v0.12; before, the structural spread was ignored
    # here). Without a spread it is the method's se itself, not
    # sqrt(se * se), so an export built before stays exact to rebuild.
    se, tau = float(lift["se"]), lift.get("structural_sd")
    if tau is not None:
        # Registration checks this; a record file edited afterwards isn't
        # checked again, and a negative spread would widen like a positive one.
        try:
            tau = float(tau)
        except (TypeError, ValueError):
            tau = math.nan
        if not (math.isfinite(tau) and tau >= 0):
            raise UserValueError(
                what=(f"experiment {record['id']}: lift.structural_sd is "
                      f"{lift['structural_sd']!r}, not a number of 0 or more."),
                why="the converted prior draws the measured lift with sqrt(se^2 + structural_sd^2).",
                next_step="correct structural_sd in the registry record, or remove it.")
    cal_se = calibration_se({"se": se, "structural_sd": tau}) if tau else se
    rng = np.random.default_rng(seed)
    measured = rng.normal(float(lift["estimate"]), cal_se, pred.size)
    with np.errstate(divide="ignore", invalid="ignore"):
        ratio = measured / pred
    pos = np.isfinite(ratio) & (ratio > 0)
    share = float(pos.mean())
    if share < min_positive_share:
        raise UserValueError(
            what=(f"experiment {record['id']}: measured / predicted is positive on {share:.0%} "
                  f"of draws (needs {min_positive_share:.0%}); the readout and the model "
                  "disagree on the effect's sign."),
            why=("the converted prior multiplies the model's ROI by that ratio, so it can't "
                 "scale a LogNormal ROI prior when the ratio is negative."),
            next_step=("check the readout's lift and its sign in the registry record; if they "
                       "are right, this experiment can't calibrate the model through a "
                       "converted prior."))
    prior = roi[pos] * ratio[pos]

    def q(a):
        return [round(float(v), 6) for v in np.quantile(a, [0.05, 0.5, 0.95])]

    target = [float(v) for v in np.quantile(prior, [0.05, 0.5, 0.95])]
    if family == "truncated_normal":
        tn = fit_truncated_normal(*target)
        if tn["max_quantile_error"] > QUANTILE_TOLERANCE:
            raise UserValueError(
                what=(f"experiment {record['id']}: the best Normal truncated at zero misses the "
                      f"product draws' quantiles by {tn['max_quantile_error']:.1%} (tolerance "
                      f"{QUANTILE_TOLERANCE:.0%}); the decided fallback is "
                      'converted_prior_family "lognormal_median".'),
                why="a prior is never used beyond the tolerance, or it would misstate the draws.",
                next_step=('set converted_prior_family to "lognormal_median" '
                           "(or leave it out: that is the default)."))
        params = {k: round(tn[k], 6) for k in ("loc", "scale", "low", "high")}
        # What Meridian receives: the quantiles of the rounded parameters it
        # is given, and their worst error against the draws.
        got = truncated_normal_quantiles(*(params[k] for k in ("loc", "scale", "low", "high")))
        block = {"distribution": "TruncatedNormal", **params,
                 "q05_q50_q95": [round(v, 6) for v in got],
                 "max_quantile_error": round(_worst_error(got, target), 6)}
    elif family == "lognormal_median":
        lm = lognormal_median_fit(*target)
        block = {"distribution": "LogNormal", "mu": round(lm["mu"], 6),
                 "sigma": round(lm["sigma"], 6), "fit": "median and 90% log width (fallback c)",
                 "q05_q50_q95": lognormal_quantiles(round(lm["mu"], 6), round(lm["sigma"], 6)),
                 "tail_errors": [round(v, 6) for v in lm["tail_errors"]],
                 "max_quantile_error": round(lm["max_quantile_error"], 6)}
    else:   # v0.10's LogNormal from the log draws' mean and sd
        ln = {k: round(v, 6) for k, v in _lognormal(prior).items()}
        block = {"distribution": "LogNormal", **ln,
                 "q05_q50_q95": lognormal_quantiles(ln["mu"], ln["sigma"])}
    # The product draws it was fitted to, apart from the prior's own quantiles.
    block["draws_q05_q50_q95"] = q(prior)
    measured_block = {"estimate": float(lift["estimate"]), "se": se,
                      "weeks": int(record.get("measured_weeks", record["weeks"]))}
    if tau is not None:   # stated only when the record has one
        measured_block.update(structural_sd=float(tau), calibration_se=cal_se)
    return {"experiment": record["id"], "revision": record["revision"], "channel": record["channel"],
            "measured": measured_block,
            "predicted": {"mean": round(float(pred.mean()), 2), "q05_q50_q95": q(pred)},
            "ratio": {"q05_q50_q95": q(ratio[pos]), "positive_share": round(share, 4)},
            "roi_before": {"q05_q50_q95": q(roi)},
            # family: the converted_prior_family that built it; model_info
            # carries this record (calibration_experiments.converted).
            "prior": block, "family": family, "seed": seed, "label": LABEL}


def lognormal_quantiles(mu: float, sigma: float) -> list[float]:
    """5%, 50% and 95% of LogNormal(mu, sigma): exp(mu + z sigma)."""
    z = 1.6448536269514722
    return [round(math.exp(mu + k * z * sigma), 6) for k in (-1, 0, 1)]


def calibration_entry(conv: dict) -> dict:
    """The fit config's ROI-prior entry for meridian_export, replacing that
    channel's default ROI prior: a TruncatedNormal (loc, scale, low, high)
    or a LogNormal (mu, sigma)."""
    p = conv["prior"]
    if p["distribution"] == "TruncatedNormal":
        prior = {"distribution": "TruncatedNormal",
                 **{k: p[k] for k in ("loc", "scale", "low", "high")}}
    else:
        prior = {"mu": p["mu"], "sigma": p["sigma"]}
    return {"channel": conv["channel"], "roi_prior": prior,
            "experiment": conv["experiment"], "revision": conv["revision"],
            "method": TARGET, "label": LABEL}
