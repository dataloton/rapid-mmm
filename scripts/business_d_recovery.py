"""How well a fit on sample business D recovers the truth.

    python scripts/business_d_recovery.py data/business_d/hb_fit [more export folders]

For each export folder, reads ROI, its interval and mROI through the
server's own code (``MMMResults.channel_roi``: never derived by hand) and the
health verdict (``model_health``), then compares them with truth.json's
switch-off ROI, the figure every engine's ROI means, with direct and
long-term ROI beside it. Applies the pass criteria fixed in
data/business_d/fit_plan.json before any fit. Writes
``<export>/recovery.json`` and prints a table.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
D = ROOT / "data" / "business_d"


def recovery(export_dir: Path) -> dict:
    from rapid_mmm.results import MMMResults

    truth = json.loads((D / "truth.json").read_text(encoding="utf-8"))
    res = MMMResults.load(export_dir)
    health = res.model_health()
    rows = {}
    for c in res.list_channels():
        r = res.channel_roi(c)
        t = truth["roi_switch_off"][c]
        lo, hi = r["roi_ci"] if "roi_ci" in r else (None, None)
        rows[c] = {
            "roi": r["roi"], "roi_ci": [lo, hi], "mroi": r["mroi"],
            "true_switch_off": t, "true_direct": truth["roi_direct"][c],
            "true_long_term": truth["roi_long_term"][c],
            "true_mroi_switch_off": truth["mroi_switch_off"][c],
            "covers": None if lo is None else bool(lo <= t <= hi),
            "relative_error": (r["roi"] - t) / t,
            "width_over_truth": None if lo is None else (hi - lo) / t,
            "between_direct_and_switch_off": bool(truth["roi_direct"][c] <= r["roi"] <= t),
        }
    covered = [c for c in rows if rows[c]["covers"]]
    verdict = health.get("verdict") or health.get("status")
    judged = str(verdict).upper() not in ("FAIL", "NOT RELIABLE")
    return {
        "export": str(export_dir), "health_verdict": verdict, "health": health,
        "ci_level": res.ci_level if hasattr(res, "ci_level") else None,
        "channels": rows,
        "pass_criteria": {
            "judged": judged,
            "P1_tv_and_social_covered": all(rows[c]["covers"] for c in ("tv", "social")),
            "P2_at_least_5_of_7_covered": len(covered) >= 5,
            "covered": covered,
        },
        "expectations": {
            "search_point_above_truth": rows["search"]["roi"] > rows["search"]["true_switch_off"],
            "influencer_interval_wider_than_truth": (rows["influencer"]["width_over_truth"] or 0) > 1,
        },
    }


def main(argv: list[str]) -> None:
    for d in argv:
        out = recovery(Path(d))
        (Path(d) / "recovery.json").write_text(json.dumps(out, indent=2, default=str) + "\n",
                                               encoding="utf-8", newline="\n")
        print(f"\n{d}: health {out['health_verdict']}")
        print(f"{'channel':<11}{'ROI':>7}{'90% interval':>18}{'truth':>8}{'direct':>8}"
              f"{'covers':>8}{'rel.err':>9}")
        for c, r in out["channels"].items():
            lo, hi = r["roi_ci"]
            ci = f"{lo:.2f} to {hi:.2f}" if lo is not None else "n/a"
            print(f"{c:<11}{r['roi']:>7.2f}{ci:>18}{r['true_switch_off']:>8.2f}"
                  f"{r['true_direct']:>8.2f}{str(r['covers']):>8}{r['relative_error']:>9.0%}")
        print("pass criteria:", out["pass_criteria"])
        print("expectations:", out["expectations"])


if __name__ == "__main__":
    main(sys.argv[1:])
