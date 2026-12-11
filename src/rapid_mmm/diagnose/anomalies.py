"""The fixed-threshold anomaly rule (moved unchanged from
scripts/business_d_anomalies.py, written 2026-12-09 before its first run).

1. Baseline: one least-squares fit of log outcome on a fixed effect per week, a
   fixed effect and a linear trend per geo, and the known drivers as reported
   (one coefficient each, standardised). No media spend enters it.
2. Residuals per geo, scaled by that geo's robust sd (1.4826 x MAD).
3. A geo-week is flagged when |z| > 5; consecutive flagged weeks in one geo
   with the same sign are one event.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

THRESHOLD = 5.0
_WORDS = "zero one two three four five six seven eight nine ten eleven twelve".split()


def _count(n: int) -> str:
    return _WORDS[n] if n < len(_WORDS) else str(n)


def detect(df: pd.DataFrame, controls: list[str], threshold: float = THRESHOLD) -> dict:
    """``df`` has columns date, geo, revenue (the outcome) and ``controls``."""
    df = df.sort_values(["geo", "date"]).reset_index(drop=True)
    geos = sorted(df["geo"].unique())
    dates = sorted(df["date"].unique())
    gi = df["geo"].map({g: i for i, g in enumerate(geos)}).to_numpy()
    ti = df["date"].map({d: i for i, d in enumerate(dates)}).to_numpy()
    n, G, T = len(df), len(geos), len(dates)
    t = ti / (T - 1)
    week_fe = np.zeros((n, T))
    week_fe[np.arange(n), ti] = 1.0
    geo_fe = np.zeros((n, G))
    geo_fe[np.arange(n), gi] = 1.0
    geo_trend = geo_fe * t[:, None]
    z = df[list(controls)].to_numpy(float).reshape(n, len(controls))
    sd = z.std(0)
    keep = sd > 0                          # a control constant everywhere carries no information
    z = (z[:, keep] - z[:, keep].mean(0)) / sd[keep]
    # Drop one geo effect: week effects already carry the overall level.
    X = np.column_stack([week_fe, geo_fe[:, 1:], geo_trend, z])
    y = np.log(df["revenue"].to_numpy(float))
    beta, *_ = np.linalg.lstsq(X, y, rcond=None)
    resid = y - X @ beta
    zs = np.zeros(n)
    robust_sd = {}
    for g in range(G):
        m = gi == g
        r = resid[m]
        sd = 1.4826 * np.median(np.abs(r - np.median(r)))
        robust_sd[geos[g]] = round(float(sd), 4)
        zs[m] = (r - np.median(r)) / sd
    flagged = np.flatnonzero(np.abs(zs) > threshold)
    rows = [{"geo": df["geo"][k], "date": df["date"][k], "z": round(float(zs[k]), 2),
             "residual_pct": round(float(np.expm1(resid[k]) * 100), 1)} for k in flagged]
    rows.sort(key=lambda r: (r["geo"], r["date"]))
    events = []
    for r in rows:
        prev = events[-1] if events else None
        if (prev and prev["geo"] == r["geo"] and np.sign(prev["weeks"][-1]["z"]) == np.sign(r["z"])
                and dates.index(r["date"]) == dates.index(prev["weeks"][-1]["date"]) + 1):
            prev["weeks"].append(r)
        else:
            events.append({"geo": r["geo"], "weeks": [r]})
    for e in events:
        e["first_week"], e["last_week"] = e["weeks"][0]["date"], e["weeks"][-1]["date"]
        e["direction"] = "low" if e["weeks"][0]["z"] < 0 else "high"
    # The largest unflagged |z|, to show how far the threshold is from the rest.
    rest = np.sort(np.abs(np.delete(zs, flagged)))[::-1]
    return {
        "rule": ("least squares of log revenue on week fixed effects, geo fixed effects and "
                 f"trends, and the {_count(len(controls))} controls; per-geo robust z (1.4826 x MAD); flag |z| > "
                 f"{threshold:g}; consecutive same-sign weeks in a geo are one event"),
        "threshold": threshold, "geo_weeks": int(n),
        "flagged_geo_weeks": len(rows), "events": events,
        "largest_unflagged_abs_z": [round(float(v), 2) for v in rest[:5]],
        "geo_weeks_above_4": int((np.abs(zs) > 4).sum()),
        "robust_sd_by_geo": robust_sd,
    }
