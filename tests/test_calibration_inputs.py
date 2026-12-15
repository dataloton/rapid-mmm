"""What calibration takes from a registry record, and what it says when a
part is missing (v0.12).

- A record with no structural spread (``structural_sd``) still calibrates,
  on its method's standard error alone, and the calibration record says so
  for every engine and every route.
"""

from __future__ import annotations

import json
import math

import pytest

from rapid_mmm import calibrate, registry
from test_calibrate import _pull, workspace  # noqa: F401  (the fixture)
from test_registry import GEOS_C, GEOS_T, factorial, go_dark


def _without_spread(rec: dict) -> dict:
    key = "interaction" if rec["design_type"] == "factorial" else "lift"
    est = {k: v for k, v in rec[key].items() if k != "structural_sd"}
    return {**rec, key: est, "revision": 1}


def _spread_notes(notes) -> list[str]:
    return [n for n in notes if "structural spread" in n]


# ------------------------------------------------- no structural spread

@pytest.mark.parametrize("engine", ["pymc", "hb", "robyn"])
def test_a_record_with_no_structural_spread_calibrates_with_a_note(engine):
    rec = _without_spread(go_dark())
    geos = GEOS_T + GEOS_C if engine != "robyn" else None
    cal = registry.calibration_for(engine, [rec], ["tv"], geos=geos)
    assert cal["used"] == [{"id": "c-tv-go-dark", "revision": 1}]
    # It still calibrates, on the method's se alone ...
    assert sum(t["sigma"] ** 2 for t in cal["tests"]) == pytest.approx((16000 / 8) ** 2)
    # ... and says so, naming the test and the field.
    (note,) = _spread_notes(cal["notes"])
    assert "c-tv-go-dark (revision 1)" in note and "structural_sd" in note
    assert "standard error alone" in note


def test_a_record_with_structural_spread_gets_no_such_note():
    rec = dict(go_dark(), revision=1)
    cal = registry.calibration_for("hb", [rec], ["tv"], geos=GEOS_T + GEOS_C)
    assert cal["used"] and not _spread_notes(cal["notes"])


def test_a_structural_spread_of_zero_is_recorded_so_it_gets_no_note():
    rec = dict(go_dark(), revision=1)
    rec["lift"] = {**rec["lift"], "structural_sd": 0.0}
    cal = registry.calibration_for("hb", [rec], ["tv"], geos=GEOS_T + GEOS_C)
    assert cal["used"] and not _spread_notes(cal["notes"])


def test_the_note_covers_the_other_routes_too():
    rec = _without_spread(go_dark())
    geos = GEOS_T + GEOS_C
    plain = registry.calibration_for("meridian", [rec], ["tv"], geos=geos, meridian_plain=True)
    in_model = registry.calibration_for("hb", [rec], ["tv"], geos=geos, experiment_likelihood=True)
    syn = registry.calibration_for("hb", [_without_spread(factorial())], ["tv", "search"], geos=geos)
    for cal in (plain, in_model, syn):
        assert cal["used"] and len(_spread_notes(cal["notes"])) == 1
    assert "c-tv-search-factorial" in _spread_notes(syn["notes"])[0]


def test_a_record_that_isnt_used_gets_no_spread_note():
    rec = _without_spread(go_dark())
    # Meridian refuses a go-dark as an ROI prior: nothing calibrates on it.
    cal = registry.calibration_for("meridian", [rec], ["tv"], geos=GEOS_T + GEOS_C)
    assert not cal["used"] and not _spread_notes(cal["notes"])


def test_the_fits_calibration_record_carries_the_note(workspace):  # noqa: F811
    folder = workspace / "experiments"
    rec = registry.get(folder, "c-tv-go-dark")
    rec["lift"].pop("structural_sd")
    (folder / "c-tv-go-dark.json").write_text(json.dumps(rec), encoding="utf-8", newline="\n")
    for kw in ({}, {"calibration_mode": "roas"}):
        cfg, record = _pull("pymc", workspace, **kw)
        assert record["used"]
        assert len(_spread_notes(record["notes"])) == 1, kw
    cfg, record = _pull("pymc", workspace)
    assert sum(t["sigma"] ** 2 for t in cfg["calibration"]) == pytest.approx((16000 / 8) ** 2)
    assert math.isfinite(cfg["calibration"][0]["sigma"]) and calibrate.describe(record)
