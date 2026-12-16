"""A registered test that calibration refused, but the grades still compared
with the models, is a check on them, not a calibration input. The register
must say so; it said "Used as evidence in the grades" with nothing more.

Calibration records a refusal as a note in the export's
calibration_experiments; every per-test note starts "experiment <id>", so
grading can tell which tests were refused.
"""

from __future__ import annotations

import copy
from pathlib import Path

import pytest

pytest.importorskip("pandas")

from rapid_mmm import calibrate, grading  # noqa: E402
from rapid_mmm.errors import UserValueError  # noqa: E402
from rapid_mmm.report import appendix  # noqa: E402
from rapid_mmm.report.data import load  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
E_RUN = ROOT / "data" / "business_e" / "report.json"
TV_TEST = "e-tv-go-dark-atlantic"


def test_every_refusal_note_names_its_test():
    """Meridian's data-history errors didn't name the test they refused."""
    e = UserValueError(what="the data has no week before the test's start (2024-01-01)",
                       why="the prediction needs the region's history.", next_step="-")
    assert calibrate.refusal_note("t-1", e).startswith("experiment t-1: the data has no week")
    named = UserValueError(what="experiment t-1: measured / predicted is positive on 80% of draws",
                           why="it must be on 90%.", next_step="-")
    assert calibrate.refusal_note("t-1", named).count("experiment t-1") == 1
    assert calibrate.refusal_note("t-1", ValueError("bad")) == "experiment t-1: bad"


def test_grading_reads_which_tests_calibration_refused():
    info = {"calibration_experiments": {
        "used": [{"id": "a-1", "revision": 1}],
        "notes": ["experiment b-2 (revision 3): its two analysis methods disagree, so it isn't used",
                  "experiment c-3: measured / predicted is positive on 80% of draws",
                  "experiment a-1 (revision 1) was calibrated with a spread",
                  "Registry calibration is switched off in the fit config."]}}
    assert grading.refused_in_calibration(info) == {"b-2", "c-3"}
    assert grading.refused_in_calibration({}) == set()


def _refused_everywhere(grades: dict, test_id: str) -> dict:
    """Grades in which no model was calibrated on the test and at least one
    calibrated model refused it."""
    g = copy.deepcopy(grades)
    for m in g["models"].values():
        for ch in m["channels"].values():
            for row in ((ch["components"].get("experiment") or {}).get("value") or {}).get("records") or []:
                if row["id"] == test_id:
                    row["used_in_calibration"] = False
                    row["calibration_refused"] = True
    return g


def test_a_test_calibration_refused_is_a_check_not_calibration():
    inp = load(E_RUN)
    before = {e["record"]["id"]: e for e in
              appendix.register_entries(inp.experiments, inp.readout_checks, inp.grades)}
    assert before[TV_TEST]["why"].startswith("Used as evidence in the grades.")
    assert "refused" not in before[TV_TEST]["why"]
    after = {e["record"]["id"]: e for e in appendix.register_entries(
        inp.experiments, inp.readout_checks, _refused_everywhere(inp.grades, TV_TEST))}
    e = after[TV_TEST]
    assert e["status"] == "used" and e["used"] is True
    assert e["why"].startswith(appendix.USED_AS_CHECK), e["why"]
    assert "Used as evidence in the grades." not in e["why"]
    # The other tests read as before.
    assert {i: x["why"] for i, x in after.items() if i != TV_TEST} == \
        {i: x["why"] for i, x in before.items() if i != TV_TEST}
