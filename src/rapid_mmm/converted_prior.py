"""Meridian's converted ROI prior from an experiment (R13, R16 item 2, flag C).

A go-dark or heavy-up measures the experiment, not the channel's switch-off
ROI that Meridian's ROI prior describes. So the uncalibrated fit's own export
predicts that experiment (``predict_experiment``: the record's region, weeks
and spend, through the design code's curve and carryover), and the
channel's ROI draws are scaled draw by draw by measured / predicted, with
the measured lift drawn from Normal(lift, se). A LogNormal is fitted to the
product. It is a labelled sensitivity ("converted with the uncalibrated
fit's own prediction"), never the main route: a scale ratio can't fix a
shape error in the model's carryover.

Pure Python plus numpy, run here from an export; the calibrated fit itself
runs where Meridian runs.
"""
from __future__ import annotations

import csv
import math
from pathlib import Path

LABEL = "sensitivity: converted with the uncalibrated fit's own prediction (R13)"
TARGET = "experiment_prediction"
MIN_POSITIVE_SHARE = 0.9          # Claude's value, fixed before any business E run


def region_history(weekly_csv: str | Path, channel: str, geos, *, period=None,
                   geo_col: str = "geo", date_col: str = "date") -> dict:
    """The treated regions' share of the channel's spend and their average
    weekly spend in on-air weeks, over the model's weeks (``period``: the
    export's "start/end")."""
    lo, hi = (period.split("/") if period else (None, None))
    col = f"{channel}_spend"
    tot = mine = 0.0
    on: dict[str, list[float]] = {}
    with open(weekly_csv, newline="", encoding="utf-8") as f:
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
        raise ValueError(f"no usable carryover for {ch}: {why}")
    s = model_on_air_share(r, ch) or 1.0
    level = x / hist["mean_on_week"]
    return channel_change(r, ch, factor, treated, hist["share"], 1 / s,
                          level=level, week_levels=fn)


def _lognormal(values) -> dict:
    import numpy as np

    lv = np.log(np.asarray(values, dtype=float))
    return {"mu": float(lv.mean()), "sigma": float(lv.std(ddof=1))}


def convert(record: dict, predicted, roi_draws, *, seed: int = 0,
            min_positive_share: float = MIN_POSITIVE_SHARE) -> dict:
    """The converted prior for one record: ratio_d = measured_d / predicted_d
    with measured_d ~ Normal(lift, se), times the channel's ROI draw d; a
    LogNormal fitted to the positive products. Refused (ValueError, with the
    reason) when the ratio is positive on fewer than ``min_positive_share``
    of draws: a LogNormal can't carry a sign the model disagrees with."""
    import numpy as np

    pred = np.asarray(predicted, dtype=float)
    roi = np.asarray(roi_draws, dtype=float)
    if pred.shape != roi.shape:
        raise ValueError(f"{pred.size} predictions for {roi.size} ROI draws: pair them by draw")
    lift = record["lift"]
    rng = np.random.default_rng(seed)
    measured = rng.normal(float(lift["estimate"]), float(lift["se"]), pred.size)
    with np.errstate(divide="ignore", invalid="ignore"):
        ratio = measured / pred
    pos = np.isfinite(ratio) & (ratio > 0)
    share = float(pos.mean())
    if share < min_positive_share:
        raise ValueError(
            f"experiment {record['id']}: measured / predicted is positive on {share:.0%} of draws "
            f"(needs {min_positive_share:.0%}); the readout and the model disagree on the "
            "effect's sign, so it can't scale a LogNormal ROI prior")
    prior = roi[pos] * ratio[pos]

    def q(a):
        return [round(float(v), 6) for v in np.quantile(a, [0.05, 0.5, 0.95])]

    return {"experiment": record["id"], "revision": record["revision"], "channel": record["channel"],
            "measured": {"estimate": float(lift["estimate"]), "se": float(lift["se"]),
                         "weeks": int(record.get("measured_weeks", record["weeks"]))},
            "predicted": {"mean": round(float(pred.mean()), 2), "q05_q50_q95": q(pred)},
            "ratio": {"q05_q50_q95": q(ratio[pos]), "positive_share": round(share, 4)},
            "roi_before": {"q05_q50_q95": q(roi)},
            "prior": {"distribution": "LogNormal", **(ln := {k: round(v, 6) for k, v in _lognormal(prior).items()}),
                      # What Meridian receives: the fitted LogNormal's own quantiles.
                      "q05_q50_q95": lognormal_quantiles(ln["mu"], ln["sigma"]),
                      # The product draws it was fitted to; skewed on the log
                      # scale, so their median differs from exp(mu).
                      "draws_q05_q50_q95": q(prior)},
            "seed": seed, "label": LABEL}


def lognormal_quantiles(mu: float, sigma: float) -> list[float]:
    """5%, 50% and 95% of LogNormal(mu, sigma): exp(mu + z sigma)."""
    z = 1.6448536269514722
    return [round(math.exp(mu + k * z * sigma), 6) for k in (-1, 0, 1)]


def calibration_entry(conv: dict) -> dict:
    """The fit config's ROI-prior entry for meridian_export (a LogNormal per
    channel, replacing that channel's default ROI prior)."""
    return {"channel": conv["channel"], "roi_prior": {"mu": conv["prior"]["mu"],
                                                      "sigma": conv["prior"]["sigma"]},
            "experiment": conv["experiment"], "revision": conv["revision"],
            "method": TARGET, "label": LABEL}
