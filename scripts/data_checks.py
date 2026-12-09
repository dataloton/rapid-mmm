"""Spend-variation, collinearity and co-movement checks on a weekly geo panel.

The same checks business D's diagnosis ran by hand, as one script for any dataset
in rapid-mmm's format:

- variation: national weeks on air, share of geo-weeks on, within-geo week-to-week
  variation, and hb's spend-level rule (hb_export.spend_levels / judge_shape: 4
  levels spanning 2x);
- seasonal share: how much of each channel's national weekly spend a 2-mode yearly
  Fourier basis, holiday, temperature and a trend explain (what is left is what
  identifies the channel against the baseline);
- collinearity: correlations (national weekly, geo-week, within geo) and the
  variance inflation factor of each channel within geo, with the controls;
- co-movement: for each channel, the other columns it moves with most, within geo.

    python scripts/data_checks.py CONFIG_JSON OUT_JSON [--group NEW=col1+col2 ...]

CONFIG_JSON is an hb-style config (csv_path, date/geo columns, channel_columns,
control_columns). --group adds a summed column, to check a grouping rule.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from rapid_mmm.hb_export import judge_shape, spend_levels  # noqa: E402


def fourier(dates: pd.Series, modes: int = 2) -> np.ndarray:
    d = pd.to_datetime(dates)
    t = (d - d.min()).dt.days.to_numpy() / 365.25
    return np.column_stack([f(2 * np.pi * k * t) for k in range(1, modes + 1) for f in (np.sin, np.cos)])


def r2(y: np.ndarray, X: np.ndarray) -> float:
    X = np.column_stack([np.ones(len(y)), X])
    b, *_ = np.linalg.lstsq(X, y, rcond=None)
    res = y - X @ b
    tot = ((y - y.mean()) ** 2).sum()
    return float(1 - (res ** 2).sum() / tot) if tot > 0 else float("nan")


def within(df: pd.DataFrame, cols: list[str], geo: str) -> pd.DataFrame:
    return df[cols] - df.groupby(geo)[cols].transform("mean")


def checks(df: pd.DataFrame, date: str, geo: str, channels: list[str], controls: list[str],
           extra: list[str] | None = None) -> dict:
    extra = [c for c in (extra or []) if c in df.columns and c not in channels + controls]
    nat = df.groupby(date)[channels + controls + extra].agg(
        {**{c: "sum" for c in channels + extra}, **{c: "mean" for c in controls}}).reset_index()
    base = np.column_stack([fourier(nat[date]), np.arange(len(nat)) / len(nat)]
                           + [nat[c].to_numpy(float) for c in ("holiday", "temperature") if c in controls])
    out = {"channels": {}, "correlation": {}, "vif_within_geo": {}, "comovement_within_geo": {}}
    for c in channels:
        x = df[c].to_numpy(float)
        rel = df[c] / df.groupby(geo)[c].transform(lambda s: s[s > 0].mean() if (s > 0).any() else 1.0)
        on = df[c] > 0
        cv = df[on].groupby(geo)[c].agg(lambda s: s.std() / s.mean() if len(s) > 1 else np.nan)
        lv = spend_levels(rel.to_numpy())
        out["channels"][c] = {
            "spend": round(float(x.sum()), 2),
            "national_weeks_on": int((nat[c] > 0).sum()), "weeks": int(len(nat)),
            "geo_weeks_on_share": round(float(on.mean()), 3),
            "within_geo_cv_on_air": round(float(cv.median()), 3),
            "spend_levels": lv, "shape": judge_shape(lv, None)["status"],
            "seasonal_share": round(r2(nat[c].to_numpy(float), base), 3),
        }
    cols = channels + extra
    out["correlation"]["national"] = nat[cols].corr().round(3).to_dict()
    out["correlation"]["geo_week"] = df[cols].corr().round(3).to_dict()
    w = within(df, cols + controls, geo)
    out["correlation"]["within_geo"] = w[cols].corr().round(3).to_dict()
    for c in channels:
        others = [o for o in channels + controls if o != c and w[o].std() > 0]
        r = r2(w[c].to_numpy(float), w[others].to_numpy(float)) if w[c].std() > 0 else float("nan")
        out["vif_within_geo"][c] = round(1 / (1 - r), 2) if r < 1 else None
        cor = w[[o for o in channels + controls + extra if o != c]].corrwith(w[c]).dropna()
        top = cor.reindex(cor.abs().sort_values(ascending=False).index)[:5]
        out["comovement_within_geo"][c] = {k: round(float(v), 3) for k, v in top.items()}
    pairs = []
    wc = out["correlation"]["within_geo"]
    for i, a in enumerate(channels):
        for b in channels[i + 1:]:
            if abs(wc[a][b]) >= 0.5 or abs(out["correlation"]["national"][a][b]) >= 0.6:
                pairs.append({"a": a, "b": b, "national": out["correlation"]["national"][a][b],
                              "geo_week": out["correlation"]["geo_week"][a][b], "within_geo": wc[a][b]})
    out["correlated_pairs"] = sorted(pairs, key=lambda p: -abs(p["within_geo"]))
    out["vif_over_10"] = sorted([c for c, v in out["vif_within_geo"].items() if v is None or v > 10])
    return out


def main(argv=None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("config")
    ap.add_argument("out")
    ap.add_argument("--group", action="append", default=[], help="NEW=col1+col2: replace the columns by their sum")
    ap.add_argument("--extra", action="append", default=[], help="other columns to include in co-movement")
    a = ap.parse_args(argv)
    cfgp = Path(a.config)
    cfg = json.loads(cfgp.read_text(encoding="utf-8"))
    df = pd.read_csv((cfgp.parent / cfg["csv_path"]).resolve())
    channels = list(cfg["channel_columns"])
    for g in a.group:
        new, cols = g.split("=")
        parts = cols.split("+")
        df[new] = df[parts].sum(axis=1)
        channels = [c for c in channels if c not in parts] + [new]
    res = checks(df, cfg["date_column"], cfg["geo_column"], channels, list(cfg["control_columns"]), a.extra)
    res["config"] = cfgp.as_posix()
    res["groups"] = a.group
    Path(a.out).write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({"vif_over_10": res["vif_over_10"], "correlated_pairs": res["correlated_pairs"][:12],
                      "channels": {c: {k: v[k] for k in ("national_weeks_on", "within_geo_cv_on_air", "shape",
                                                         "seasonal_share")} | {"vif": res["vif_within_geo"][c]}
                                   for c, v in res["channels"].items()}}, indent=0))


if __name__ == "__main__":
    main()
