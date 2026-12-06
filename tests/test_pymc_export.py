"""PyMC-Marketing exporter pieces that don't need PyMC installed."""

import pytest

from meridian_mcp.export_common import write_export
from meridian_mcp.pymc_export import (
    calibration_record,
    parse_pymc_calibration,
    parse_pymc_holdout,
)
from meridian_mcp.results import MMMResults


def _lift(**overrides):
    t = {"channel": "search", "x": 4000, "delta_x": 1000, "delta_y": 2500, "sigma": 400,
         "geo": "east", "start_date": "2026-03-02", "end_date": "2026-04-12"}
    t.update(overrides)
    return t


def test_lift_test_entry():
    [t], notes = parse_pymc_calibration([_lift()])
    assert notes == []
    assert t == {"channel": "search", "x": 4000.0, "delta_x": 1000.0, "delta_y": 2500.0,
                 "sigma": 400.0, "experiment_roi": 2.5, "standard_error": 0.4,
                 "input": "lift", "geo": "east", "start_date": "2026-03-02",
                 "end_date": "2026-04-12"}


def test_roi_only_entry_converts_with_a_saturation_warning():
    t = _lift(roi=3.0, standard_error=0.5)
    del t["delta_y"], t["sigma"]
    [row], notes = parse_pymc_calibration([t])
    assert (row["delta_y"], row["sigma"], row["input"]) == (3000.0, 500.0, "roi")
    assert len(notes) == 1 and "saturating curve" in notes[0] and "search" in notes[0]


@pytest.mark.parametrize("bad, match", [
    ({"channel": "tv", "roi": 2, "standard_error": 0.3}, "x, delta_x"),  # x/delta_x required
    (_lift(delta_x=0), "delta_x must not be 0"),
    (_lift(x=-1), "x must be >= 0"),
    (_lift(sigma=0), "must be positive"),
    (_lift(roi=2.0), "not both"),
    ({k: v for k, v in _lift().items() if k != "sigma"}, "both delta_y and sigma"),
    ({"channel": "tv", "x": 0, "delta_x": 100}, "needs delta_y and sigma"),
    (_lift(end_date="2026-01-01"), "ends before"),
])
def test_bad_calibration(bad, match):
    with pytest.raises(ValueError, match=match):
        parse_pymc_calibration([bad])


def test_holdout_must_be_one_date_range():
    assert parse_pymc_holdout({"dates": [["2026-05-04", "2026-06-29"]]}) == {
        "dates": [["2026-05-04", "2026-06-29"]]}
    assert parse_pymc_holdout(None) is None
    with pytest.raises(ValueError, match="date holdout"):
        parse_pymc_holdout({"random_ratio": 0.1})
    with pytest.raises(ValueError, match="single holdout range"):
        parse_pymc_holdout({"dates": [["2026-01-05", "2026-01-26"], ["2026-05-04", "2026-06-29"]]})


def test_likelihood_calibration_note(tmp_path):
    """PyMC lift tests are observations, not priors, and the note says so."""
    tests, notes = parse_pymc_calibration([_lift()])
    export = {
        "model_info": {"model_name": "p", "outcome": "revenue", "currency": "USD",
                       "period": "2026-01-05/2026-06-29", "total_outcome": 1000.0,
                       "baseline_outcome": 700.0, "engine": "PyMC-Marketing 1.5.0",
                       "calibration": calibration_record(tests, notes)},
        "channel_summary": [{"channel": "search", "spend": 100.0,
                             "incremental_outcome": 300.0, "roi": 3.0, "mroi": 1.0}],
        "response_curves": [{"channel": "search", "spend": 100.0,
                             "incremental_outcome": 300.0}],
    }
    write_export(export, tmp_path)
    r = MMMResults.load(tmp_path)
    note = r.channel_roi("search")["calibration"]["note"]
    assert note.startswith("Calibrated with experiment: lift test ROI 2.50 (SE 0.40)")
    assert "extra observations" in note and "prior" not in note
    assert r.summary()["engine"] == "PyMC-Marketing 1.5.0"
