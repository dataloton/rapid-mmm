"""The two grading amendments approved on 2026-12-15
(docs/fitting_plans/phase3_evidence.md, Amendments).

A: the predictive check's WMAPE part passes when holdout WMAPE is at most
1.5x in-sample WMAPE, or at most 5%.
B: engines "disagree" only when two 90% ranges don't overlap at all or
their medians have opposite signs; ranges that overlap by less than half
of the narrower one are "inconclusive" (B). "Agree" stays at 50%.
"""

from __future__ import annotations

import pytest

from rapid_mmm import grades
from rapid_mmm.compare import channel_verdict


# --- Amendment A -----------------------------------------------------------

@pytest.mark.parametrize("holdout, in_sample, status", [
    (0.0133, 0.0086, "pass"),    # business F's hb: 1.54x, but 1.3% is under 5%
    (0.05, 0.01, "pass"),        # 5x, at exactly 5%
    (0.0501, 0.01, "fail"),      # over 1.5x and over 5%
    (0.06, 0.03, "fail"),        # 2x and 6%
    (0.06, 0.05, "pass"),        # 1.2x, though over 5%
    (0.75, 0.5, "pass"),         # exactly 1.5x, and over 5% (0.5 * 1.5 is exact in binary)
    (0.7501, 0.5, "fail"),
])
def test_wmape_passes_on_the_ratio_or_at_5_percent(holdout, in_sample, status):
    assert grades.wmape_check(holdout, in_sample)["status"] == status


def test_the_wmape_reason_names_both_limits():
    reason = grades.wmape_check(0.06, 0.03)["reason"]
    assert "1.5x" in reason and "5%" in reason, reason


# --- Amendment B -----------------------------------------------------------

def _row(roi, lo, hi, median=None):
    r = {"roi": roi, "roi_ci": [lo, hi]}
    if median is not None:
        r["roi_median"] = median
    return r


def test_ranges_overlapping_by_less_than_half_are_inconclusive():
    """Business F's social: 47% of the narrower range."""
    v = channel_verdict({"hb": _row(1.4689, 1.2969, 1.6444), "pymc": _row(1.6451, 1.4820, 1.8606)})
    assert v["roi_overlap"] == pytest.approx(0.4673, abs=1e-3)
    assert v["verdict"] == "inconclusive", v
    assert grades.agreement_level(v["verdict"], 2, max_relative_width=0.24) == "B"


def test_ranges_that_dont_overlap_disagree():
    v = channel_verdict({"a": _row(1.0, 0.9, 1.1), "b": _row(1.5, 1.3, 1.7)})
    assert v["verdict"] == "disagree", v


def test_medians_of_opposite_sign_disagree_even_when_the_ranges_overlap():
    v = channel_verdict({"a": _row(0.4, -0.2, 1.0, median=0.35),
                         "b": _row(-0.1, -0.6, 0.5, median=-0.1)})
    assert v["verdict"] == "disagree", v


def test_ranges_that_only_touch_count_as_not_overlapping():
    """Sharing an end point is no overlap (it has no width): disagree."""
    v = channel_verdict({"a": _row(2.0, 1.6, 2.4), "b": _row(2.8, 2.4, 3.2)})
    assert v["roi_overlap"] == 0 and v["verdict"] == "disagree", v


def test_the_median_comes_from_the_draws_not_the_point_roi():
    """Meridian's point ROI is a mean; the sign rule reads the median of the
    draws the 90% range comes from."""
    import statistics
    from pathlib import Path
    from rapid_mmm.compare import _channel_row
    from rapid_mmm.results import MMMResults

    root = Path(__file__).resolve().parents[1] / "data" / "business_e" / "meridian_fit"
    if not (root / "model_info.json").is_file():
        pytest.skip("business E's Meridian export isn't here")
    r = MMMResults.load(str(root))
    gaps = []
    for ch in r.channels:
        row = _channel_row(r, ch)
        assert row["roi_median"] == statistics.median(r.roi_draws(ch))
        gaps.append(abs(row["roi_median"] - row["roi"]))
    assert max(gaps) > 0.1          # the median isn't the point ROI here


def test_half_or_more_still_agrees():
    v = channel_verdict({"a": _row(1.0, 0.8, 1.2), "b": _row(1.1, 0.9, 1.3)})
    assert v["verdict"] == "agree", v


def test_three_engines_one_without_overlap_is_the_outlier():
    v = channel_verdict({"a": _row(1.0, 0.8, 1.2), "b": _row(1.05, 0.85, 1.25),
                         "c": _row(2.0, 1.8, 2.2)})
    assert v["verdict"] == "disagree" and v.get("outlier") == "c", v


def test_three_engines_with_partial_overlap_only_are_inconclusive():
    v = channel_verdict({"a": _row(1.0, 0.8, 1.2), "b": _row(1.05, 0.85, 1.25),
                         "c": _row(1.3, 1.1, 1.5)})
    assert v["verdict"] == "inconclusive", v
    assert "outlier" not in v
