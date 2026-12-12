"""Business E's four regional tests read with the v0.11 placebo readout
(placebo_did) and CausalPy, then judged against the generator's true lift.

Usage: python scripts/business_e_placebo_readouts.py [OUT_JSON]
(default data/business_e/placebo_readouts.json). CausalPy runs in the
Python named by RAPID_MMM_CAUSALPY_PYTHON (CausalPy 0.9 needs PyMC < 6);
without it the CausalPy column says why and the placebo readout still runs.

Each test is read over its measured weeks (the record's weeks plus its
cool-down), the window ``test_truth.json``'s ``true_lift_readout_window_cad``
covers. Past placebo windows avoid every other registered test's weeks.
Every readout is computed first; ``test_truth.json`` is opened only
afterwards, to report whether each interval covers the true lift.
Business E's OLV test has no entry there, so it is reported without
coverage. Coverage is reported, not graded: three intervals can't judge a
90% level. The pass criterion is the placebo readout's false-positive
check (fixed 2026-12-11, docs/DECISIONS.md).
"""
from __future__ import annotations

import datetime
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from rapid_mmm import analysis, registry  # noqa: E402

DATA = ROOT / "data" / "business_e"
GEO_SPEC = {"csv": "weekly.csv", "date_column": "date", "geo_column": "geo",
            "outcome_column": "revenue"}
SEED = 0


def measured_end(rec: dict) -> str:
    weeks = int(rec.get("measured_weeks") or rec["weeks"])
    return (datetime.date.fromisoformat(rec["start_date"])
            + datetime.timedelta(weeks=weeks - 1)).isoformat()


def _method(res: dict) -> dict:
    keep = ("estimate", "se", "ci", "ci_level", "weeks", "pre_weeks", "p_value", "placebos",
            "false_positive_check", "warning", "library", "inference", "draws")
    return {k: res[k] for k in keep if k in res}


def readouts() -> list[dict]:
    recs = registry.load_all(DATA / "experiments")
    out = []
    for rec in sorted(recs, key=lambda r: r["start_date"]):
        end = measured_end(rec)
        res = analysis.analyze(GEO_SPEC, DATA, rec, rec["start_date"], end, seed=SEED,
                               exclude_dates=analysis.other_tests_weeks(recs, rec["id"]))
        out.append({"id": rec["id"], "channel": rec["channel"],
                    "treated": rec["geos"]["treatment"], "controls": rec["geos"]["control"],
                    "start_date": rec["start_date"], "end_date": end,
                    "measured_weeks": int(rec.get("measured_weeks") or rec["weeks"]),
                    "verdict": res["verdict"], "summary": res["summary"],
                    "unavailable": res["unavailable"],
                    "methods": {m: _method(r) for m, r in res["methods"].items()},
                    "registered_readout": {k: rec["lift"][k] for k in ("estimate", "se", "ci")}})
    return out


def judge(rows: list[dict]) -> None:
    """Coverage of the true lift: reads test_truth.json, after every readout."""
    truth = json.loads((DATA / "test_truth.json").read_text(encoding="utf-8"))["tests"]
    for row in rows:
        t = truth.get(row["id"])
        if t is None:
            row["truth"] = None
            row["coverage_note"] = "no true lift recorded in test_truth.json for this test"
            continue
        true = float(t["true_lift_readout_window_cad"])
        if t["window_weeks"]["readout"] != row["measured_weeks"]:
            raise ValueError(f"{row['id']}: the truth covers {t['window_weeks']['readout']} weeks, "
                             f"the readout {row['measured_weeks']}")
        row["truth"] = {"true_lift_readout_window_cad": true}
        for name, m in row["methods"].items():
            lo, hi = m["ci"]
            m["covers_true_lift"] = lo <= true <= hi
            m["error"] = m["estimate"] - true


def main(out: Path) -> dict:
    rows = readouts()
    judge(rows)
    covered = {m: [r["methods"][m]["covers_true_lift"] for r in rows
                   if r.get("truth") and m in r["methods"]]
               for m in ("placebo_did", "causalpy")}
    fp = [r["methods"]["placebo_did"]["false_positive_check"] for r in rows
          if "placebo_did" in r["methods"]]
    result = {
        "note": ("Business E's regional tests read by the placebo readout and CausalPy over "
                 "their measured weeks (scripts/business_e_placebo_readouts.py). The truth was "
                 "read after every readout, only to report coverage."),
        "seed": SEED,
        "tests": rows,
        "coverage": {m: {"covered": sum(v), "of": len(v)} for m, v in covered.items()},
        "false_positive_check": {"tests": len(fp), "pass": sum(f["passes"] for f in fp),
                                 "criterion": ("at most 10% of held-out placebo intervals exclude "
                                               "zero, plus the binomial 2.5% tail (fixed "
                                               "2026-12-11)")},
    }
    out.write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8", newline="\n")
    return result


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else DATA / "placebo_readouts.json"
    res = main(target)
    for r in res["tests"]:
        for m, v in r["methods"].items():
            print(r["id"], m, round(v["estimate"]), [round(x) for x in v["ci"]],
                  v.get("covers_true_lift"), v.get("placebos"))
    print(res["coverage"], res["false_positive_check"])
