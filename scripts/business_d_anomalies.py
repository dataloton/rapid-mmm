"""Find anomalous geo-weeks in business D's weekly data by a rule fixed
before it was run, so the fitting plan doesn't take its anomaly weeks from
the data card.

Rule (written 2026-12-09, before the first run):

1. Baseline: one least-squares fit of log revenue on
   - a fixed effect per week (national demand, national media, the season,
     national shocks: anything every region shares that week),
   - a fixed effect and a linear trend per geo,
   - the five controls as reported (price, promo_acv, distribution_acv,
     holiday, temperature), one coefficient each.
   No media spend enters it: media are mostly national (absorbed by the week
   effects), and regional flights are what the residual check must not hide.
2. Residuals per geo, scaled by that geo's robust sd (1.4826 x the median
   absolute deviation of its residuals).
3. A geo-week is flagged when |z| > 5. Consecutive flagged weeks in one geo
   with the same sign are one event.

The threshold 5 was chosen before the run: at 2,808 geo-weeks a normal
residual passes |z| > 5 with probability about 1.6e-3 overall, so a flag is
very unlikely to be noise. The data card describes two anomalies; this rule
was written knowing that, so the output lists everything it flags,
including anything the data card doesn't describe.

    python scripts/business_d_anomalies.py   # writes data/business_d/anomaly_check.json
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "business_d"
CONTROLS = ["price", "promo_acv", "distribution_acv", "holiday", "temperature"]
THRESHOLD = 5.0


def detect(df: pd.DataFrame, threshold: float = THRESHOLD) -> dict:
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
    z = df[CONTROLS].to_numpy(float)
    z = (z - z.mean(0)) / z.std(0)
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
                 "trends, and the five controls; per-geo robust z (1.4826 x MAD); flag |z| > "
                 f"{threshold:g}; consecutive same-sign weeks in a geo are one event"),
        "threshold": threshold, "geo_weeks": int(n),
        "flagged_geo_weeks": len(rows), "events": events,
        "largest_unflagged_abs_z": [round(float(v), 2) for v in rest[:5]],
        "geo_weeks_above_4": int((np.abs(zs) > 4).sum()),
        "robust_sd_by_geo": robust_sd,
    }


def main() -> None:
    df = pd.read_csv(DATA / "weekly.csv")
    out = detect(df)
    out["data"] = "data/business_d/weekly.csv"
    out["written_by"] = "scripts/business_d_anomalies.py"
    (DATA / "anomaly_check.json").write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8",
                                             newline="\n")
    print(json.dumps({k: out[k] for k in ("flagged_geo_weeks", "events", "largest_unflagged_abs_z",
                                          "geo_weeks_above_4")}, indent=1))


if __name__ == "__main__":
    main()
