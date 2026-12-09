"""Shared input handling for the analysis methods (needs pandas)."""

from __future__ import annotations

import argparse
import json
import sys
import traceback
from pathlib import Path

GROUPS4 = ("a_on_b_on", "a_on_b_off", "a_off_b_on", "a_off_b_off")


def run(main) -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--input", required=True)
    p.add_argument("--output", required=True)
    a = p.parse_args()
    spec = json.loads(Path(a.input).read_text(encoding="utf-8"))
    try:
        out = main(spec)
        code = 0
    except ImportError as e:
        out, code = {"error": "missing_library", "message": str(e)}, 3
    except Exception as e:  # reported back to the caller, not swallowed
        out = {"error": "failed", "message": f"{type(e).__name__}: {e}",
               "traceback": traceback.format_exc()}
        code = 4
    Path(a.output).write_text(json.dumps(out, indent=2), encoding="utf-8")
    sys.exit(code)


def panel(spec: dict):
    """The analysis window as a long frame with each geo's pre-period mean.

    Returns (frame, pre_means, test_dates). ``frame`` has columns geo, date,
    y (outcome / pre-period mean), level (outcome), post (0/1).
    """
    import pandas as pd

    df = pd.read_csv(spec["csv"])
    dc, gc, yc = spec["date_column"], spec["geo_column"], spec["outcome_column"]
    df = df.rename(columns={dc: "date", gc: "geo", yc: "level"})[["date", "geo", "level"]]
    df["date"] = pd.to_datetime(df["date"])
    geos = [g for grp in spec["groups"].values() for g in grp]
    df = df[df["geo"].isin(geos)]
    start, end = pd.Timestamp(spec["start_date"]), pd.Timestamp(spec["end_date"])
    dates = sorted(df["date"].unique())
    pre_dates = [d for d in dates if d < start][-int(spec.get("pre_weeks", 26)):]
    test_dates = [d for d in dates if start <= d <= end]
    if len(pre_dates) < 4:
        raise ValueError("fewer than 4 weeks before the test")
    if not test_dates:
        raise ValueError("no weeks inside the test window")
    df = df[df["date"].isin(pre_dates + test_dates)].copy()
    pre = df[df["date"] < start].groupby("geo")["level"].mean()
    df["y"] = df["level"] / df["geo"].map(pre)
    df["post"] = (df["date"] >= start).astype(int)
    return df, pre.to_dict(), test_dates


def version(dist: str) -> str:
    from importlib.metadata import version as v
    return f"{dist} {v(dist)}"
