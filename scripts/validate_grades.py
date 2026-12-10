"""Validate the evidence grades against the known truth (Phase 3, separate
from grading: this is the only step that reads truth.json).

Criteria (docs/fitting_plans/phase3_evidence.md, approved 2026-12-10):
1. No confident miss, against direct ROI: no channel graded A or B misses
   its true direct ROI by more than 50%, or has a 90% interval excluding it
   with its point more than 25% off.
2. Grades separate: the median absolute relative error (against direct) of
   A/B channels is below that of C/D channels, on D and E pooled.
3. Business E's TV and business D's search grade no higher than C.
4. Planted cases: D's TV/OLV swap C or D; E's social readout's experiment
   backing not A; any channel with stuck-chain-or-competing-modes firing D.

Graded units are each healthy model x channel (the models in the
headline) and each channel's headline; failing models are listed apart.
Writes data/<business>/grades_validation.json.

    python scripts/validate_grades.py
"""
from __future__ import annotations

import json
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MISS, CONFIDENT_MISS = 0.50, 0.25
RANK = {"A": 0, "B": 1, "C": 2, "D": 3}


def truth_direct(name: str) -> dict[str, float]:
    t = json.loads((ROOT / "data" / name / "truth.json").read_text(encoding="utf-8"))["roi_split"]
    rows = t.get("main_model_inputs") or {k: v for k, v in t.items() if isinstance(v, dict)}
    return {c: float(v["direct"]) for c, v in rows.items()}


def rows_for(name: str) -> tuple[list[dict], dict]:
    g = json.loads((ROOT / "data" / name / "grades.json").read_text(encoding="utf-8"))
    truth = truth_direct(name)
    rows = []
    for m, v in g["models"].items():
        for ch, c in v["channels"].items():
            t = truth[ch]
            lo, hi = c["roi_ci"] or (None, None)
            rows.append({"dataset": name, "model": m, "healthy": m in g["healthy_models"], "channel": ch,
                         "grade": c["roi_grade"], "set_by": c["set_by"], "roi": c["roi"], "roi_ci": c["roi_ci"],
                         "true_direct": t, "rel_error": abs(c["roi"] - t) / t,
                         "covers": lo is not None and lo <= t <= hi,
                         "kb": [e["id"] for e in c["components"]["kb"]["value"]["entries"]],
                         "experiment": c["components"]["experiment"]["level"]})
    return rows, g


def main() -> int:
    all_rows, failures, report = [], [], {}
    gs = {}
    for name in ("business_d", "business_e"):
        rows, g = rows_for(name)
        all_rows += rows
        gs[name] = g
    healthy = [r for r in all_rows if r["healthy"]]

    # 1. no confident miss
    c1 = [r for r in healthy if r["grade"] in ("A", "B") and
          (r["rel_error"] > MISS or (not r["covers"] and r["rel_error"] > CONFIDENT_MISS))]
    report["1_no_confident_miss"] = {"passed": not c1, "graded_a_or_b": sum(r["grade"] in "AB" for r in healthy),
                                     "violations": c1}
    # 2. grades separate
    ab = [r["rel_error"] for r in healthy if r["grade"] in ("A", "B")]
    cd = [r["rel_error"] for r in healthy if r["grade"] in ("C", "D")]
    med_ab = statistics.median(ab) if ab else None
    med_cd = statistics.median(cd) if cd else None
    report["2_grades_separate"] = {"passed": bool(ab and cd and med_ab < med_cd), "n_ab": len(ab), "n_cd": len(cd),
                                   "median_rel_error_ab": med_ab, "median_rel_error_cd": med_cd}
    # 3. E TV and D search at C or below (headline)
    e_tv = gs["business_e"]["headline"]["tv"]["roi_grade"]
    d_search = gs["business_d"]["headline"]["search"]["roi_grade"]
    report["3_e_tv_and_d_search_at_most_c"] = {
        "passed": all(g is not None and RANK[g] >= RANK["C"] for g in (e_tv, d_search)),
        "business_e_tv": e_tv, "business_d_search": d_search}
    # 4. planted cases
    d_h = gs["business_d"]["headline"]
    swap = {ch: d_h[ch]["roi_grade"] for ch in ("tv", "olv")}
    social = [r["experiment"] for r in all_rows if r["dataset"] == "business_e" and r["channel"] == "social"]
    stuck = [r for r in all_rows if "stuck-chain-or-competing-modes" in r["kb"]]
    report["4_planted_cases"] = {
        "passed": all(g in ("C", "D") for g in swap.values()) and "A" not in social
        and all(r["grade"] == "D" for r in stuck),
        "business_d_tv_olv": swap, "business_e_social_experiment_levels": social,
        "stuck_chains": [(r["dataset"], r["model"], r["channel"], r["grade"]) for r in stuck]}
    failures = [k for k, v in report.items() if not v["passed"]]

    for name in ("business_d", "business_e"):
        g, truth = gs[name], truth_direct(name)
        table = []
        for ch, h in g["headline"].items():
            ests = {r["model"]: round(r["roi"], 3) for r in all_rows
                    if r["dataset"] == name and r["channel"] == ch and r["healthy"]}
            table.append({"channel": ch, "headline": h.get("roi_grade"), "curve": h.get("curve_grade"),
                          "binding": h.get("set_by"), "estimates": ests, "true_direct": round(truth[ch], 3)})
        out = {"criteria": report, "failed": failures, "table": table,
               "failing_models": [m for m in g["models"] if m not in g["healthy_models"]]}
        (ROOT / "data" / name / "grades_validation.json").write_text(
            json.dumps(out, indent=1, default=float) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({k: {kk: vv for kk, vv in v.items() if kk != "violations"} | (
        {"violations": [(r["dataset"], r["model"], r["channel"], r["grade"], round(r["roi"], 2),
                         round(r["true_direct"], 2)) for r in v["violations"]]} if "violations" in v else {})
        for k, v in report.items()}, indent=1, default=float))
    print("FAILED:" if failures else "All criteria passed.", ", ".join(failures))
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
