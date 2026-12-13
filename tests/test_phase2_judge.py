"""scripts/phase2_judge.py applies phase 2's fixed criteria as written.

- Its rule text is the plan's, word for word (outcome table, the
  not-judged sentence and addition 1).
- ``outcome`` at every boundary: a fall of exactly 25% with the interval
  covering helps; 25% without covering, or any smaller fall, is a small
  move; no fall or a rise is not helping; a worse shared-standard status
  is not judged, whatever the error did.
- Run on the committed baseline with the before fits standing in for the
  calibrated arm, nothing moves: not helping, ROI moved less (not at all),
  share 0. Predictions moved toward the truth, through the same function,
  give the outcomes the table says.
"""

from __future__ import annotations

import json
import re
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import phase2_judge as pj  # noqa: E402

PLAN = ROOT / "docs" / "fitting_plans" / "v0.11_plan.md"
E = ROOT / "data" / "business_e"


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def _baseline() -> dict:
    return json.loads(pj.BASELINE.read_text(encoding="utf-8"))


def _self_preds(base: dict, shift: dict | None = None) -> dict:
    """The baseline's own draws (optionally moved by a fixed amount) and
    hand checks, as ``predictions`` would return them."""
    shift = shift or {}
    return {e: ([d + shift.get(e, 0.0) for d in v["prediction_draws"]],
                v["hand_check"]["full_mean"] + shift.get(e, 0.0))
            for e, v in base["engines"].items()}


def test_the_rules_are_the_plans_word_for_word():
    plan = PLAN.read_text(encoding="utf-8")
    for name, text in pj.RULES.items():
        row = f"| **{name}** | {text} |"
        assert row in plan, name
    assert _norm("A calibrated fit that converges worse than its comparison arm is reported as "
                 'not judged, not as "helps".') in _norm(plan)
    assert _norm('"Converges worse" is a worse status on the shared standard than the '
                 "comparison arm (PASS < REVIEW < FAIL).") in _norm(plan)
    assert _norm(pj.NOT_JUDGED).startswith(_norm("A calibrated fit that converges worse"))


@pytest.mark.parametrize("cal_error, covers, before_s, cal_s, expected", [
    (75.0, True, "REVIEW", "REVIEW", "Helps"),          # exactly 25%, covers
    (74.0, True, "REVIEW", "PASS", "Helps"),            # better status still judged
    (75.0, False, "REVIEW", "REVIEW", "Small move"),    # 25% without covering
    (75.01, True, "REVIEW", "REVIEW", "Small move"),    # just under 25%
    (99.0, True, "PASS", "PASS", "Small move"),
    (100.0, True, "REVIEW", "REVIEW", "Not helping"),   # no fall
    (130.0, True, "REVIEW", "REVIEW", "Not helping"),   # grows
    (10.0, True, "REVIEW", "FAIL", "Not judged"),       # worse status, whatever the error
    (10.0, True, "PASS", "REVIEW", "Not judged"),
])
def test_outcome_at_each_boundary(cal_error, covers, before_s, cal_s, expected):
    assert pj.outcome(100.0, cal_error, covers, before_s, cal_s)[0] == expected


def test_roi_movement_labels():
    assert pj.roi_movement(6.0, 4.75, 1.0) == ("moved", pytest.approx(0.25))
    assert pj.roi_movement(6.0, 5.5, 1.0)[0] == "moved less"
    assert pj.roi_movement(6.0, 6.0, 1.0)[0] == "moved less"
    assert pj.roi_movement(6.0, 6.2, 1.0)[0] == "moved away"


def test_the_baseline_judged_against_itself_moves_nothing():
    base = _baseline()
    doc = pj.judge(dict(pj.BEFORE), _self_preds(base), base)
    for eng, e in doc["engines"].items():
        assert e["outcome"] == "Not helping", eng
        assert e["error_fall"] == 0.0
        assert e["calibrated"]["median"] == base["engines"][eng]["prediction"]["median"]
        assert e["roi_tv"]["movement"] == "moved less"
        assert e["roi_tv"]["calibrated_median"] == base["engines"][eng]["roi"]["median"]
        assert e["share_toward_readout"]["observed"] == 0.0
        assert e["health"]["before"] == e["health"]["calibrated"]
        assert e["hand_check"]["rel_diff"] <= 1e-9


def test_predictions_moved_toward_the_truth_get_the_tables_outcomes():
    base = _baseline()
    truth = base["truth"]["true_lift_readout_window"]
    gap = {e: truth - v["prediction"]["median"] for e, v in base["engines"].items()}
    # hb: 30% of the way (helps only if its interval then covers the truth);
    # PyMC-Marketing (interval already covers): 30% helps, 10% is a small move.
    doc = pj.judge(dict(pj.BEFORE), _self_preds(base, {e: 0.30 * g for e, g in gap.items()}),
                   base)
    for eng, e in doc["engines"].items():
        assert e["error_fall"] == pytest.approx(0.30, abs=1e-9)
        assert e["outcome"] == ("Helps" if e["calibrated"]["covers_truth"] else "Small move")
        assert e["share_toward_readout"]["observed"] > 0
    assert doc["engines"]["pymc"]["outcome"] == "Helps"
    small = pj.judge(dict(pj.BEFORE), _self_preds(base, {e: 0.10 * g for e, g in gap.items()}),
                     base)
    assert {e["outcome"] for e in small["engines"].values()} == {"Small move"}


def test_a_worse_status_is_not_judged_even_when_the_error_falls():
    base = _baseline()
    # The arm records its path relative to the repository, so the copy sits
    # inside it, in the git-ignored results/ folder, and is removed after.
    arm = ROOT / "results" / "phase2" / "test_judge_hb_arm"
    if arm.exists():
        shutil.rmtree(arm)
    shutil.copytree(E / "hb_fit", arm)
    try:
        info = json.loads((arm / "model_info.json").read_text(encoding="utf-8"))
        info["health"]["status"] = "FAIL"
        (arm / "model_info.json").write_text(json.dumps(info), encoding="utf-8")
        truth = base["truth"]["true_lift_readout_window"]
        moved = _self_preds(base, {"hb": truth - base["engines"]["hb"]["prediction"]["median"]})
        doc = pj.judge({"hb": arm}, {"hb": moved["hb"]}, base)
    finally:
        shutil.rmtree(arm)
    e = doc["engines"]["hb"]
    assert e["error_fall"] > 0.9
    assert e["outcome"] == "Not judged"
