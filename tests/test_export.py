"""Tests for the Meridian exporter that don't need Meridian installed:
the file writer round trip and the fit config's holdout/calibration parsing."""

import pytest

from rapid_mmm.meridian_export import (
    calibration_record,
    parse_calibration,
    parse_holdout,
    write_export,
)
from rapid_mmm.results import MMMResults


def _export():
    curve = [(50.0, 80.0), (100.0, 120.0), (200.0, 150.0)]
    return {
        "model_info": {"model_name": "t", "outcome": "revenue", "currency": "USD",
                       "period": "2026-01-05/2026-06-29", "total_outcome": 1000.0,
                       "baseline_outcome": 880.0, "ci_level": 0.8},
        "channel_summary": [{"channel": "tv", "spend": 100.0, "incremental_outcome": 120.0,
                             "roi": 1.2, "mroi": 0.3}],
        "response_curves": [{"channel": "tv", "spend": s, "incremental_outcome": y}
                            for s, y in curve],
        "response_curve_draws": [
            {"channel": "tv", "draw": d, "spend": s, "incremental_outcome": y * k}
            for d, k in enumerate((0.8, 1.0, 1.2)) for s, y in curve],
    }


def test_write_and_load_round_trip(tmp_path):
    write_export(_export(), tmp_path)
    r = MMMResults.load(tmp_path)
    assert r.n_draws == 3
    assert r.ci_level == 0.8
    roi = r.channel_roi("tv")
    assert roi["roi"] == 1.2
    assert roi["roi_ci"][0] < 1.2 < roi["roi_ci"][1]


def test_interactions_reduce_baseline(tmp_path):
    lift = tmp_path / "lift.csv"
    lift.write_text("channel_a,channel_b,lift\ntv,tv,20\n", encoding="utf-8")
    out = write_export(_export(), tmp_path / "out", interactions=lift)
    r = MMMResults.load(out)
    assert r.baseline_outcome == 860.0
    c = r.channel_contribution()
    total = c["baseline_share"] + sum(x["share_of_total"] for x in c["channels"]) \
        + sum(x["share_of_total"] for x in c["interactions"])
    assert abs(total - 1) < 1e-9


def test_health_and_calibration_round_trip(tmp_path):
    export = _export()
    tests = parse_calibration([{"channel": "tv", "roi": 1.4, "standard_error": 0.3,
                                "start_date": "2026-03-02", "end_date": "2026-04-12",
                                "total_spend": 40}])
    export["model_info"]["calibration"] = calibration_record(tests)
    export["model_info"]["health"] = {
        "status": "PASS", "max_r_hat": 1.02, "max_r_hat_parameter": "beta_m",
        "fit": {"national": {"all": {"r_squared": 0.9, "mape": 0.06, "wmape": 0.05},
                             "test": {"r_squared": 0.8, "mape": 0.09, "wmape": 0.08}}},
        "checks": [], "channel_warnings": {}}
    write_export(export, tmp_path)
    r = MMMResults.load(tmp_path)
    # R-hat 1.02 needs review under the shared standard (health_rules, 2026-12-08;
    # it passed under the old 1.2 limit).
    h = r.model_health()
    assert h["verdict"] == "Usable with caution"
    assert h["warnings"][0].startswith("Convergence: Max R-hat is 1.020")
    assert r.channel_roi("tv")["calibration"]["experiments"][0]["experiment_roi"] == 1.4


# ------------------------------------------------------------- fit config

def test_parse_holdout_dates():
    assert parse_holdout({"dates": [["2026-05-04", "2026-06-29"]]}) == {
        "dates": [["2026-05-04", "2026-06-29"]]}
    assert parse_holdout(None) is None


def test_parse_holdout_random():
    assert parse_holdout({"random_ratio": 0.1, "seed": 3}) == {"random_ratio": 0.1, "seed": 3}


@pytest.mark.parametrize("bad", [
    {"dates": []},
    {"dates": [["2026-06-01", "2026-05-01"]]},
    {"dates": [["June", "July"]]},
    {"random_ratio": 1.5},
    {"random_ratio": 0.1, "dates": [["2026-05-04", "2026-06-29"]]},
    {"weeks": 8},
])
def test_parse_holdout_rejects_bad_input(bad):
    with pytest.raises(ValueError):
        parse_holdout(bad)


def _test(**overrides):
    t = {"channel": "search", "roi": 3.3, "standard_error": 0.45,
         "start_date": "2026-03-02", "end_date": "2026-04-12", "total_spend": 40000}
    t.update(overrides)
    return t


def test_parse_calibration():
    [t] = parse_calibration([_test()])
    assert t == {"channel": "search", "experiment_roi": 3.3, "standard_error": 0.45,
                 "start_date": "2026-03-02", "end_date": "2026-04-12",
                 "total_spend": 40000.0, "kpi_type": "revenue"}
    record = calibration_record([t, {**t, "experiment_roi": 2.9}])
    assert len(record["channels"]["search"]) == 2


@pytest.mark.parametrize("bad, match", [
    ({"channel": "search"}, "missing"),
    (_test(standard_error=0), "standard_error"),
    (_test(total_spend=-5), "total_spend"),
    (_test(end_date="2026-01-01"), "ends before"),
    (_test(kpi_type="clicks"), "kpi_type"),
])
def test_parse_calibration_rejects_bad_input(bad, match):
    with pytest.raises(ValueError, match=match):
        parse_calibration([bad])
