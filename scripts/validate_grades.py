"""Validate the evidence grades against the known truth (Phase 3, separate
from grading: this is the only step that reads truth.json).

Criteria (docs/fitting_plans/phase3_evidence.md, approved 2026-12-10):
1. No confident miss, against direct ROI: no channel graded A or B misses
   its true direct ROI by more than 50%, or has a 90% interval excluding it
   with its point more than 25% off.
2. (Round 2, replacing round 1's "grades separate", which failed and stays
   failed.) A/B units' 90% ROI intervals cover the true direct ROI in at
   least 80% of cases, on D and E pooled; judged only with at least 8 A/B
   units, otherwise "not judged". Discrimination is reported, not judged:
   the share of C/D units whose interval covers the truth.
3. Business E's TV and business D's search grade no higher than C.
4. Planted cases: D's TV/OLV swap C or D; E's social readout's experiment
   backing not A; any channel with stuck-chain-or-competing-modes firing D.

Graded units are each healthy model x channel (the models in the
headline) and each channel's headline; failing models are listed apart.
Writes data/<business>/grades_validation.json, or, with --record, a new
dated record beside it (an earlier record is never rewritten) whose
"regrade" field says what changed since the last one.

    python scripts/validate_grades.py
    python scripts/validate_grades.py --record grades_validation_2026-12-12.json --reason "..."
"""
from __future__ import annotations

import json
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MISS, CONFIDENT_MISS = 0.50, 0.25
RANK = {"A": 0, "B": 1, "C": 2, "D": 3}
COVERAGE, MIN_AB = 0.80, 8        # round 2, R1 (fixed 2026-12-10 before computing)
ROUND_1 = {
    "criterion_2_grades_separate": "failed",
    "result": "median relative error 0.4856 on 3 A/B units against 0.3962 on 48 C/D units",
    "context": ("R34: 3 units can't separate anything, a power problem that should have been fixed "
                "before computing, and no evidence that the grades work either; and the criterion used "
                "point error, which the grades don't claim (they mostly measure precision). Replaced in "
                "round 2 by interval coverage with a minimum count; round 1 stays failed."),
}


def truth_roi(name: str, kind: str = "direct") -> dict[str, float]:
    """Each model input's true ROI of one kind: "direct" (the criteria's
    target) or "switch_off" (the exports' own definition, the like-for-like
    comparison for coverage)."""
    t = json.loads((ROOT / "data" / name / "truth.json").read_text(encoding="utf-8"))["roi_split"]
    rows = t.get("main_model_inputs") or {k: v for k, v in t.items() if isinstance(v, dict)}
    return {c: float(v[kind]) for c, v in rows.items()}


def truth_direct(name: str) -> dict[str, float]:
    return truth_roi(name, "direct")


def rows_for(name: str) -> tuple[list[dict], dict]:
    g = json.loads((ROOT / "data" / name / "grades.json").read_text(encoding="utf-8"))
    truth, truth_so = truth_direct(name), truth_roi(name, "switch_off")
    rows = []
    for m, v in g["models"].items():
        for ch, c in v["channels"].items():
            t, t_so = truth[ch], truth_so[ch]
            lo, hi = c["roi_ci"] or (None, None)
            rows.append({"dataset": name, "model": m, "healthy": m in g["healthy_models"], "channel": ch,
                         "grade": c["roi_grade"], "set_by": c["set_by"], "roi": c["roi"], "roi_ci": c["roi_ci"],
                         "true_direct": t, "rel_error": abs(c["roi"] - t) / t,
                         "covers": lo is not None and lo <= t <= hi,
                         "true_switch_off": t_so,
                         "covers_switch_off": lo is not None and lo <= t_so <= hi,
                         "kb": [e["id"] for e in c["components"]["kb"]["value"]["entries"]],
                         "experiment": c["components"]["experiment"]["level"]})
    return rows, g


def coverage_criterion(units: list[dict]) -> tuple[dict, dict]:
    """Round 2's criterion 2 and the discrimination report, on graded units
    (each with ``grade``, ``covers`` and ``rel_error``)."""
    ab = [r for r in units if r["grade"] in ("A", "B")]
    cd = [r for r in units if r["grade"] in ("C", "D")]
    cover_ab = sum(r["covers"] for r in ab) / len(ab) if ab else None
    judged = len(ab) >= MIN_AB
    crit = {"passed": (cover_ab >= COVERAGE) if judged else None,
            "judged": judged, "n_ab": len(ab), "min_n_ab": MIN_AB, "coverage_ab": cover_ab,
            "required": COVERAGE,
            "uncovered": [(r.get("dataset"), r.get("model"), r.get("channel"), r["grade"])
                          for r in ab if not r["covers"]],
            **({} if judged else {"status": f"not judged: {len(ab)} A/B units, under {MIN_AB}"})}
    # Reported, not judged: how often C/D intervals cover the truth.
    disc = {"n_cd": len(cd), "coverage_cd": sum(r["covers"] for r in cd) / len(cd) if cd else None,
            "median_rel_error_ab": statistics.median([r["rel_error"] for r in ab]) if ab else None,
            "median_rel_error_cd": statistics.median([r["rel_error"] for r in cd]) if cd else None}
    # Also reported, not judged: the same coverage against the true
    # switch-off ROI, the definition the intervals are in (like for like).
    # The criterion above stays on direct ROI.
    if all("covers_switch_off" in r for r in units):
        share = lambda rs: sum(r["covers_switch_off"] for r in rs) / len(rs) if rs else None
        disc |= {"coverage_cd_switch_off": share(cd), "coverage_ab_switch_off": share(ab),
                 "coverage_cd_against": "true direct ROI (coverage_cd) and true switch-off ROI "
                                        "(coverage_cd_switch_off); the intervals are switch-off ROI"}
    return crit, disc


def main(argv: list[str] | None = None) -> int:
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument("--record", default="grades_validation.json",
                   help="file name for the record, in each business's folder; a new name never "
                        "rewrites an earlier record")
    p.add_argument("--reason", help="what changed since the last record (written as regrade.reason)")
    args = p.parse_args(argv)
    if args.record != "grades_validation.json":
        for name in ("business_d", "business_e"):
            if (ROOT / "data" / name / args.record).exists():
                raise SystemExit(f"data/{name}/{args.record} exists: records are never rewritten")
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
    # 2. (round 2, R1) A/B intervals cover the truth, judged from 8 A/B units
    report["2_ab_intervals_cover"], report["discrimination"] = coverage_criterion(healthy)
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
    failures = [k for k, v in report.items() if "passed" in v and v["passed"] is False]

    for name in ("business_d", "business_e"):
        g, truth, truth_so = gs[name], truth_direct(name), truth_roi(name, "switch_off")
        table = []
        for ch, h in g["headline"].items():
            ests = {r["model"]: round(r["roi"], 3) for r in all_rows
                    if r["dataset"] == name and r["channel"] == ch and r["healthy"]}
            table.append({"channel": ch, "headline": h.get("roi_grade"), "curve": h.get("curve_grade"),
                          "binding": h.get("set_by"), "estimates": ests, "true_direct": round(truth[ch], 3),
                          "true_switch_off": round(truth_so[ch], 3)})
        out = {"round": 2, "criteria": report, "failed": failures,
               "not_judged": [k for k, v in report.items() if v.get("judged") is False],
               "round_1": ROUND_1, "table": table,
               "failing_models": [m for m in g["models"] if m not in g["healthy_models"]]}
        if args.reason:
            out["regrade"] = {"reason": args.reason, "healthy_models": g["healthy_models"]}
        (ROOT / "data" / name / args.record).write_text(
            json.dumps(out, indent=1, default=float) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({k: {kk: vv for kk, vv in v.items() if kk != "violations"} | (
        {"violations": [(r["dataset"], r["model"], r["channel"], r["grade"], round(r["roi"], 2),
                         round(r["true_direct"], 2)) for r in v["violations"]]} if "violations" in v else {})
        for k, v in report.items()}, indent=1, default=float))
    not_judged = [k for k, v in report.items() if v.get("judged") is False]
    print("FAILED:" if failures else "No criterion failed.", ", ".join(failures),
          ("| not judged: " + ", ".join(not_judged)) if not_judged else "")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
