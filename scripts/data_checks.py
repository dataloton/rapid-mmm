"""Spend-variation, collinearity and co-movement checks on a weekly geo panel.

The checks live in rapid_mmm.diagnose.panel (moved unchanged); this script is
their command line.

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
from rapid_mmm.diagnose.panel import checks, fourier, r2, within  # noqa: E402,F401  (moved; kept importable)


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
