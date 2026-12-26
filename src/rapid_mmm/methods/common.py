"""Shared input handling for the analysis methods (needs pandas)."""

from __future__ import annotations

import argparse
import json
import sys
import traceback
from pathlib import Path

from .. import regions
from ..errors import UserValueError
from ..textfiles import write_text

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
    write_text(a.output, json.dumps(out, indent=2))
    sys.exit(code)


def panel(spec: dict):
    """The analysis window as a long frame with each geo's pre-period mean.

    Returns (frame, pre_means, test_dates). ``frame`` has columns geo, date,
    y (outcome / pre-period mean), level (outcome), post (0/1).
    """
    import pandas as pd

    dc, gc, yc = spec["date_column"], spec["geo_column"], spec["outcome_column"]
    df = regions.read_frame(spec["csv"], gc)
    df = df.rename(columns={dc: "date", gc: "geo", yc: "level"})[["date", "geo", "level"]]
    df["date"] = pd.to_datetime(df["date"])
    df["geo"] = df["geo"].str.strip()          # as GeoPanel and the placebo readout name them
    geos = [g for grp in spec["groups"].values() for g in grp]
    df = df[df["geo"].isin(geos)]
    absent = sorted(set(geos) - set(df["geo"]))
    if absent:              # a control region used to be left out here without a word
        raise UserValueError(
            what=f"the geo data has no rows for {', '.join(absent)}.",
            why="every region of the test, treated or control, is part of the estimate.",
            next_step="check the test's region names against the geo data's region column.")
    start, end = pd.Timestamp(spec["start_date"]), pd.Timestamp(spec["end_date"])
    dates = sorted(df["date"].unique())
    pre_dates = [d for d in dates if d < start][-int(spec.get("pre_weeks", 26)):]
    test_dates = [d for d in dates if start <= d <= end]
    if len(pre_dates) < 4:
        raise UserValueError(
            what=(f"the geo data has fewer than 4 weeks before the test ({len(pre_dates)}, "
                  f"before {spec['start_date']})."),
            why="each geo's outcome is compared with its own average over the weeks before the test.",
            next_step=("use geo data whose history starts at least 4 weeks before the test's start "
                       "date, or check the start date."))
    if not test_dates:
        raise UserValueError(
            what=(f"the geo data has no weeks inside the test window "
                  f"({spec['start_date']} to {spec['end_date']})."),
            why="the effect is read from the weeks the test ran.",
            next_step=("check the test's start and end dates, and that the geo data runs that far "
                       "with dates in the same format."))
    df = df[df["date"].isin(pre_dates + test_dates)].copy()
    pre = df[df["date"] < start].groupby("geo")["level"].mean()
    df["y"] = df["level"] / df["geo"].map(pre)
    df["post"] = (df["date"] >= start).astype(int)
    return df, pre.to_dict(), test_dates


def version(dist: str) -> str:
    from importlib.metadata import version as v
    return f"{dist} {v(dist)}"
