"""Checks on business E's experiment readouts that need only the data a user
has (weekly.csv, the records and the readout's own design), no truth.
Writes data/business_e/readout_checks.json, which the knowledge base's
``readout_confounded`` signal reads.

Usage: python scripts/business_e_readout_checks.py [OUT_JSON]

For each record, with the readout's pre and post weeks
(generator/05_did_experiments.py: post = the test weeks + 2; pre = the last
8 weeks in the 40 before the test that are outside the holiday weeks and
other tests' windows):

- window: the record's revision 1 and current measured weeks against the
  readout's post weeks;
- pre_gap_drift_pct: the test region's log-revenue gap to the controls in
  the 8 weeks just before the test, minus the gap in the readout's pre
  weeks (×100): a gap that moved before the test started moves the readout;
- driver_z: for brand awareness, consideration, app penetration and every
  other channel's spend, the difference in differences (test region against
  the controls' mean, post against pre) over the sd of the weekly
  region-minus-controls series before the test.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "business_e"
EXTRA_WEEKS = 2
DRIVERS = ["brand_awareness", "brand_consideration", "app_penetration"]
MEDIA = ["tv_spend", "olv_spend", "streaming_video_spend", "social_spend", "search_spend", "pmax_spend",
         "display_programmatic_spend", "radio_print_spend", "ooh_dooh_spend", "crm_spend"]


def readout_weeks(tests: list[dict], start: int, weeks: int) -> tuple[list[int], list[int]]:
    busy = lambda e: set(range(e["start"], e["start"] + e["weeks"] + EXTRA_WEEKS))
    other = set().union(*[busy(e) for e in tests if e["start"] != start])
    post = list(range(start, start + weeks + EXTRA_WEEKS))
    pre = [t for t in range(start - 40, start) if 1 < t % 52 < 43 and t not in other][-8:]
    return pre, post


def main(out: Path) -> dict:
    w = pd.read_csv(DATA / "weekly.csv")
    T = {d: i for i, d in enumerate(sorted(w.date.unique()))}
    w["t"] = w.date.map(T)
    w["log_revenue"] = np.log(w.revenue)
    tests = json.loads((DATA / "source" / "truth" / "experiments.json").read_text(encoding="utf-8"))
    by_region = {e["region"].lower(): e for e in tests}
    result = {"note": "Readout checks from the data alone (scripts/business_e_readout_checks.py).",
              "tests": {}}
    for p in sorted((DATA / "experiments").glob("*.json")):
        rec = json.loads(p.read_text(encoding="utf-8"))
        region = rec["geos"]["treatment"][0]
        e = by_region[region]
        start, weeks = e["start"], e["weeks"]
        pre, post = readout_weeks(tests, start, weeks)

        def series(col):
            x = w.pivot(index="t", columns="geo", values=col)
            return x[region] - x.drop(columns=region).mean(axis=1)

        def z(col):
            s = series(col)
            sd = float(s.loc[:start - 1].std())
            return round(float(s.loc[post].mean() - s.loc[pre].mean()) / sd, 2) if sd > 0 else None

        gap = series("log_revenue")
        own = f"{rec['channel']}_spend"
        first = (rec.get("history") or [{"record": rec}])[0]["record"]
        result["tests"][rec["id"]] = {
            "region": region, "readout_weeks": {"pre": pre, "post": post},
            "window": {"readout": len(post),
                       "record_revision_1": first.get("measured_weeks", first["weeks"]),
                       "record_now": rec.get("measured_weeks", rec["weeks"])},
            "lift_pct": rec["lift"]["pct"]["estimate"],
            "pre_gap_drift_pct": round(float(gap.loc[start - 8:start - 1].mean() - gap.loc[pre].mean()) * 100, 2),
            "driver_z": {c: z(c) for c in DRIVERS + [m for m in MEDIA if m != own]},
        }
    out.write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8", newline="\n")
    return result


if __name__ == "__main__":
    print(json.dumps(main(Path(sys.argv[1]) if len(sys.argv) > 1 else DATA / "readout_checks.json"), indent=1))
