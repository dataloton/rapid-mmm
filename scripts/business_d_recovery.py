"""How well a fit on sample business D recovers the truth.

    python scripts/business_d_recovery.py data/business_d/hb_fit [more export folders]

For each export folder, reads ROI, its interval and mROI through the
server's own code (``MMMResults.channel_roi``: never derived by hand) and the
health checks (``model_health``), then compares them with the truth.

- **Primary target: direct ROI** (``truth.json`` ``roi_split.<channel>.direct``),
  as revised in ``data/business_d/fit_plan.json`` ``criteria_revisions``
  (decided on 2026-12-09, before any refit). P1 and P2 keep their thresholds.
- **Upper reference: switch-off ROI.** The same checks are reported against
  it, labelled as the reference and not as pass or fail.
- **Judged** only when the fit passes the repo's one convergence standard
  (``health_rules``): no sampling check (R-hat, divergences, ESS) at FAIL
  and an overall verdict that isn't a failure. A failing fit's recovery is
  reported and not judged.

Writes ``<export>/recovery.json`` and prints a table.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
D = ROOT / "data" / "business_d"

P1_CHANNELS = ("tv", "social")
P2_MIN_COVERED = 5
SAMPLING_CHECKS = ("Convergence", "Convergence (undefined R-hat)", "Divergences",
                   "Effective sample size")
FAILING_VERDICTS = ("FAIL", "NOT RELIABLE")


def judged_by_standard(health: dict) -> tuple[bool, list[str]]:
    """(judged, reasons not judged) under the one convergence standard."""
    reasons = [f"{c['name']}: {c['status']}" for c in health.get("checks", [])
               if c.get("name") in SAMPLING_CHECKS and c.get("status") == "FAIL"]
    for key in ("verdict", "status"):
        v = health.get(key)
        if v is not None and str(v).upper() in FAILING_VERDICTS:
            reasons.append(f"{key}: {v}")
    return not reasons, reasons


def _coverage(rows: dict, key: str) -> dict:
    covered = [c for c in rows if rows[c][key]]
    missing = [c for c in P1_CHANNELS if c not in rows]
    return {
        "P1_tv_and_social_covered": (None if missing else
                                     all(rows[c][key] for c in P1_CHANNELS)),
        "P2_at_least_5_of_7_covered": len(covered) >= P2_MIN_COVERED,
        "covered": covered,
        **({"P1_channels_missing_from_export": missing} if missing else {}),
    }


def recovery(export_dir: Path) -> dict:
    from rapid_mmm.results import MMMResults

    truth = json.loads((D / "truth.json").read_text(encoding="utf-8"))
    split = truth["roi_split"]
    res = MMMResults.load(export_dir)
    health = res.model_health()
    rows = {}
    for c in res.list_channels():
        if c not in split:
            raise SystemExit(f"{export_dir}: channel {c!r} isn't in business D's truth.json")
        r = res.channel_roi(c)
        direct, so = split[c]["direct"], split[c]["switch_off"]
        lo, hi = r["roi_ci"] if "roi_ci" in r else (None, None)
        rows[c] = {
            "roi": r["roi"], "roi_ci": [lo, hi], "mroi": r["mroi"],
            "true_direct": direct, "true_switch_off": so,
            "true_long_term": split[c]["long_term"],
            "true_mroi_switch_off": truth["mroi_switch_off"][c],
            "covers_direct": None if lo is None else bool(lo <= direct <= hi),
            "covers_switch_off": None if lo is None else bool(lo <= so <= hi),
            "relative_error_direct": (r["roi"] - direct) / direct,
            "relative_error_switch_off": (r["roi"] - so) / so,
            "width_over_direct": None if lo is None else (hi - lo) / direct,
            "between_direct_and_switch_off": bool(direct <= r["roi"] <= so),
        }
    judged, not_judged_because = judged_by_standard(health)
    verdict = health.get("verdict") or health.get("status")
    expectations = {}
    if "search" in rows:
        expectations["search_point_above_true_switch_off"] = (
            rows["search"]["roi"] > rows["search"]["true_switch_off"])
    if "influencer" in rows:
        expectations["influencer_interval_wider_than_true_direct"] = (
            (rows["influencer"]["width_over_direct"] or 0) > 1)
    return {
        "export": export_dir.as_posix(), "health_verdict": verdict, "health": health,
        "ci_level": getattr(res, "ci_level", None),
        "channels": rows,
        "pass_criteria": {
            "target": "direct ROI (truth.json roi_split.<channel>.direct); fit_plan.json "
                      "criteria_revisions, 2026-12-09",
            "judged": judged,
            **({"not_judged_because": not_judged_because} if not judged else {}),
            **_coverage(rows, "covers_direct"),
        },
        "switch_off_reference": {
            "note": "the same checks against switch-off ROI: the upper reference, not pass "
                    "or fail",
            **_coverage(rows, "covers_switch_off"),
        },
        "expectations": expectations,
    }


def main(argv: list[str]) -> None:
    for d in argv:
        out = recovery(Path(d))
        (Path(d) / "recovery.json").write_text(json.dumps(out, indent=2, default=str) + "\n",
                                               encoding="utf-8", newline="\n")
        print(f"\n{d}: health {out['health_verdict']}, judged {out['pass_criteria']['judged']}")
        print(f"{'channel':<11}{'ROI':>7}{'90% interval':>18}{'direct':>8}{'sw.off':>8}"
              f"{'cov.dir':>8}{'cov.so':>8}{'err.dir':>9}")
        for c, r in out["channels"].items():
            lo, hi = r["roi_ci"]
            ci = f"{lo:.2f} to {hi:.2f}" if lo is not None else "n/a"
            print(f"{c:<11}{r['roi']:>7.2f}{ci:>18}{r['true_direct']:>8.2f}"
                  f"{r['true_switch_off']:>8.2f}{str(r['covers_direct']):>8}"
                  f"{str(r['covers_switch_off']):>8}{r['relative_error_direct']:>9.0%}")
        print("pass criteria (direct):", out["pass_criteria"])
        print("switch-off reference:", out["switch_off_reference"])
        print("expectations:", out["expectations"])


if __name__ == "__main__":
    main(sys.argv[1:])
