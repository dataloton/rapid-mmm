"""A calibrated export graded without the fit it was converted from lists
the prior check it couldn't run (v0.12).

The "a prior can't override strong confounded evidence" entry compares a
converted fit's ROI with the uncalibrated fit's. Graded without that fit,
the check was skipped and nothing said so. It is now listed in the KB
component's notes as not assessed, as "calibration-unknown" is.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

pytest.importorskip("pandas")

from rapid_mmm import grades, grading  # noqa: E402

E = Path(__file__).resolve().parents[1] / "data" / "business_e"
ID = "prior-cant-override-confounded-evidence"


def _grade(with_uncalibrated: bool) -> dict:
    man = json.loads((E / "grading.json").read_text(encoding="utf-8"))
    spec = man["models"]["meridian_calibrated"]
    one = {"export": E / spec["export"], "config": E / spec["config"]}
    if with_uncalibrated:
        one["uncalibrated"] = E / man["models"][spec["uncalibrated"]]["export"]
    return grading.grade_dataset(E / man["diagnosis_config"], {"meridian_calibrated": one})


def _notes(res, ch):
    kb = res["models"]["meridian_calibrated"]["channels"][ch]["components"]["kb"]
    return [n for n in kb["value"]["notes"] if n["id"] == ID]


def test_an_unpaired_calibrated_export_lists_the_prior_check_as_not_assessed():
    res = _grade(with_uncalibrated=False)
    notes = _notes(res, "tv")             # TV's go-dark is E's converted prior
    assert len(notes) == 1 and notes[0]["grade_cap"] is None
    assert notes[0]["why"].startswith("not assessed: ")
    assert not any(_notes(res, ch) for ch in res["models"]["meridian_calibrated"]["channels"] if ch != "tv")


def test_a_paired_export_runs_the_check_and_lists_nothing():
    res = _grade(with_uncalibrated=True)
    assert not _notes(res, "tv")
    tv = res["models"]["meridian_calibrated"]["channels"]["tv"]
    assert not any(r.startswith(grades.PRIOR_CHECK_NOT_ASSESSED) for r in tv["set_by"] + tv["also_limited_by"])


def test_the_check_that_cant_run_caps_the_grade_at_c():
    """Under the not-assessed rule the unrun check caps at C, as the prior
    part of identifiability does, and says why."""
    tv = _grade(with_uncalibrated=False)["models"]["meridian_calibrated"]["channels"]["tv"]
    reasons = [r for r in tv["set_by"] + tv["also_limited_by"]
               if r.startswith(grades.PRIOR_CHECK_NOT_ASSESSED + ": ")]
    assert reasons == ["prior check not assessed: graded without the uncalibrated fit this export's prior "
                       "was converted from, so whether the prior moved the estimate wasn't checked"]
    assert tv["roi_grade"] in ("C", "D")
    g = grades.grade_channel({k: "A" for k in ("convergence", "identifiability", "agreement",
                                               "experiment", "kb")},
                             prior_check_not_assessed="no uncalibrated fit")
    assert (g["roi_grade"], g["set_by"]) == ("C", ["prior check not assessed: no uncalibrated fit"])
    assert grades.client_words(g["set_by"][0])
