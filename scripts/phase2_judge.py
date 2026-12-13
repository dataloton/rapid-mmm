"""Judge business E's calibrated arms against phase 2's fixed criteria
(docs/fitting_plans/v0.11_plan.md, "Success criteria (fixed 2026-12-11)"
and the additions fixed before the baseline).

Each calibrated arm's prediction of the TV go-dark is read exactly as the
baseline was (scripts/phase2_test_predictions.py: the function the
likelihood observes, every posterior draw), then compared with the
committed baseline (data/business_e/phase2/baseline_predictions.json):

- **The error** is |predicted median - true lift|.
- **The outcome** follows the plan's table, quoted in RULES and applied by
  ``outcome``. A calibrated fit whose status on the shared standard is
  worse than its before arm's (PASS < REVIEW < FAIL) is not judged.
- **ROI** (reported, not judged): TV's median from the arm's exported
  draws against the before median's 25%-of-the-gap threshold, labelled
  moved, moved less or moved away; its 90% interval's coverage of the
  direct and switch-off truths.
- **The share moved toward the readout**, (before median - calibrated
  median) / (before median - readout), beside the expectation note's
  figures (not a criterion).

Truth is read only after every prediction is computed (in ``judge``,
from the baseline file).

    python scripts/phase2_judge.py --hb-arm data/business_e/hb_likelihood \\
        --pymc-arm data/business_e/pymc_likelihood

writes results/phase2/e_tv_judgement.json (git-ignored) unless ``--out``
names another file.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import phase2_test_predictions as p2  # noqa: E402

BASELINE = ROOT / "data" / "business_e" / "phase2" / "baseline_predictions.json"
BEFORE = {"hb": ROOT / "data" / "business_e" / "hb_fit",
          "pymc": ROOT / "data" / "business_e" / "pymc_fit"}
DEFAULT_OUT = ROOT / "results" / "phase2" / "e_tv_judgement.json"

# The plan's outcome table, word for word (a test compares them with the plan).
RULES = {
    "Helps": "The error falls by at least 25%, and the 90% prediction interval covers "
             "the true lift",
    "Small move": "The error falls by less than 25%, or by 25% or more without the interval "
                  "covering the true lift. Reported as one test's weight against the data, "
                  "not as a failure",
    "Not helping": "The error doesn't fall, or grows. As a reference: the prior route moved "
                   "Meridian's TV ROI from 8.12 to 8.24, the wrong way",
}
NOT_JUDGED = ("A calibrated fit that converges worse than its comparison arm is reported as "
              "not judged, not as \"helps\". \"Converges worse\" is a worse status on the "
              "shared standard than the comparison arm (PASS < REVIEW < FAIL).")
HELPS_FALL = 0.25                # "falls by at least 25%"
ROI_GAP_SHARE = 0.25             # "toward true direct ROI by at least 25% of its gap"
ORDER = {"PASS": 0, "REVIEW": 1, "FAIL": 2}
EXPECTED_SHARE = {"hb": 0.095, "pymc": 0.262}    # the expectation note, not a criterion


def outcome(before_error: float, calibrated_error: float, covers_truth: bool,
            before_status: str, calibrated_status: str) -> tuple[str, float]:
    """(outcome, fall in the error as a share of the before error)."""
    fall = (before_error - calibrated_error) / before_error
    if ORDER[calibrated_status] > ORDER[before_status]:
        return "Not judged", fall
    if fall >= HELPS_FALL and covers_truth:
        return "Helps", fall
    if fall > 0:
        return "Small move", fall
    return "Not helping", fall


def roi_movement(before: float, calibrated: float, direct: float) -> tuple[str, float]:
    """(label, share of the before median's gap to direct ROI moved toward
    it): moved (at least 25%), moved less (below 25%, including not at
    all) or moved away."""
    share = (before - calibrated) / (before - direct)
    if share >= ROI_GAP_SHARE:
        return "moved", share
    return ("moved less" if share >= 0 else "moved away"), share


def share_toward_readout(before_median: float, calibrated_median: float,
                         readout: float) -> float:
    return (before_median - calibrated_median) / (before_median - readout)


def predictions(arms: dict) -> dict:
    """engine -> (prediction draws, hand-check value at draw 0). No truth."""
    test = p2.record_test(p2.load_json(p2.RECORD))
    out = {}
    for eng, arm in arms.items():
        if eng == "hb":
            draws, data, post = p2.hb_prediction(Path(arm) / "hb_model", test)
            hand = p2.hb_hand_check(data, post, test, 0)
        else:
            draws, mmm = p2.pymc_prediction(Path(arm) / "pymc_model.nc", test)
            hand = p2.pymc_hand_check(mmm, test, 0)
        out[eng] = ([float(v) for v in draws], hand)
    return out


def health(export_dir: Path) -> dict:
    h = p2.load_json(Path(export_dir) / "model_info.json")["health"]
    return {k: h.get(k) for k in ("status", "max_r_hat", "divergences", "draws",
                                  "min_ess_bulk", "r_hat_undefined")}


def judge(arms: dict, preds: dict, baseline: dict | None = None) -> dict:
    """The judgement document. ``preds`` comes from ``predictions``; the
    truth (in the baseline file) is read here, after them."""
    base = baseline if baseline is not None else p2.load_json(BASELINE)
    truth = base["truth"]["true_lift_readout_window"]
    readout = base["record"]["measured_lift"]
    direct, switch_off = base["truth"]["direct_roi"], base["truth"]["switch_off_roi"]
    doc = {"note": "Business E's calibrated arms judged against phase 2's fixed criteria "
                   "(scripts/phase2_judge.py).",
           "rules": RULES, "not_judged": NOT_JUDGED,
           "baseline": p2.rel(BASELINE), "engines": {}}
    for eng, arm in arms.items():
        draws, hand = preds[eng]
        b = base["engines"][eng]
        s = p2.summary(draws, truth, readout)
        hb_, hc_ = health(BEFORE[eng]), health(arm)
        label, fall = outcome(b["prediction"]["error_vs_truth"], s["error_vs_truth"],
                              s["covers_truth"], hb_["status"], hc_["status"])
        roi_c = p2.roi_reading(Path(arm), direct, switch_off)
        roi_label, roi_share = roi_movement(b["roi"]["median"], roi_c["median"], direct)
        draws_roi = sorted(p2_roi_draws(arm))
        lo, hi = _pct(draws_roi, 5), _pct(draws_roi, 95)
        doc["engines"][eng] = {
            "arm": p2.rel(Path(arm)), "outcome": label, "error_fall": fall,
            "before": {k: b["prediction"][k] for k in ("median", "ci90", "error_vs_truth",
                                                      "covers_truth")},
            "calibrated": s,
            "hand_check": {"draw": 0, "shared": draws[0], "full_mean": hand,
                           "rel_diff": abs(draws[0] - hand) / abs(hand)},
            "health": {"before": hb_, "calibrated": hc_},
            "roi_tv": {"before_median": b["roi"]["median"], "calibrated_median": roi_c["median"],
                       "threshold": b["roi"]["threshold_from_median"], "movement": roi_label,
                       "share_of_gap_moved": roi_share, "ci90": [lo, hi],
                       "covers_direct": lo <= direct <= hi,
                       "covers_switch_off": lo <= switch_off <= hi,
                       "gap_to_switch_off": roi_c["median"] - switch_off},
            "share_toward_readout": {
                "observed": share_toward_readout(b["prediction"]["median"], s["median"], readout),
                "expected": EXPECTED_SHARE[eng]},
        }
    return doc


def p2_roi_draws(arm) -> list[float]:
    from rapid_mmm.views import posterior_roi_draws
    return posterior_roi_draws(Path(arm))["tv"]


def _pct(sorted_vals: list[float], q: float) -> float:
    """numpy's default (linear) percentile, without numpy."""
    k = (len(sorted_vals) - 1) * q / 100
    f = int(k)
    c = min(f + 1, len(sorted_vals) - 1)
    return sorted_vals[f] + (sorted_vals[c] - sorted_vals[f]) * (k - f)


def main(argv: list[str] | None = None) -> None:
    import checkout_guard
    checkout_guard.require(__file__)

    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--hb-arm", type=Path, help="the hb calibrated arm's export folder")
    p.add_argument("--pymc-arm", type=Path, help="the PyMC-Marketing calibrated arm's folder")
    p.add_argument("--out", type=Path, help="output file (default: results/phase2/, git-ignored)")
    a = p.parse_args(argv)
    arms = {k: v for k, v in (("hb", a.hb_arm), ("pymc", a.pymc_arm)) if v}
    if not arms:
        raise SystemExit("give --hb-arm and/or --pymc-arm")
    preds = predictions(arms)
    # Truth is read only from here on, after every prediction is computed.
    doc = judge(arms, preds)
    out = a.out or DEFAULT_OUT
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8", newline="\n")
    for eng, e in doc["engines"].items():
        c, r, sh = e["calibrated"], e["roi_tv"], e["share_toward_readout"]
        print(f"{eng}: {e['outcome']}; median {c['median']:,.0f} (90% {c['ci90'][0]:,.0f} to "
              f"{c['ci90'][1]:,.0f}); error {e['before']['error_vs_truth']:,.0f} -> "
              f"{c['error_vs_truth']:,.0f} ({e['error_fall']:+.1%}); covers {c['covers_truth']}; "
              f"health {e['health']['before']['status']} -> {e['health']['calibrated']['status']}; "
              f"TV ROI {r['before_median']:.3f} -> {r['calibrated_median']:.3f} "
              f"(threshold {r['threshold']:.3f}, {r['movement']}); share toward readout "
              f"{sh['observed']:.3f} (expected {sh['expected']})")
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
