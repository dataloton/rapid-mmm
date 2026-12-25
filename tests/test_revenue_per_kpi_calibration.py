"""A Meridian model with a revenue_per_kpi column counts one thing (orders)
and gives its ROI in another (revenue). No registered test is turned into an
ROI prior for it: an orders test was read as revenue, at 0.025 for a true 2.0
at 80 per order, from 0.9.0 to 0.12.1.post1 (docs/DECISIONS.md, 2026-12-24).
Fitting without calibration still works.
"""

from __future__ import annotations

import json

import pytest

from rapid_mmm import calibrate, registry
from rapid_mmm import meridian_export as mx
from test_calibrate import _pull, workspace  # noqa: F401  (a fixture)
from test_registry import go_dark

COLS = {"time": "week", "geo": "geo", "kpi": "orders", "revenue_per_kpi": "price"}
MODEL = {"kpi_type": "non_revenue", "coord_to_columns": COLS}
PLAIN = {"calibration_method": "lift_over_spend"}
CONVERTED = {"calibration_method": "experiment_prediction", "meridian_fit": "uncalibrated"}
ROW = {"channel": "tv", "roi": 0.025, "standard_error": 0.01, "start_date": "2026-07-06",
       "end_date": "2026-08-24", "total_spend": 80000, "experiment": "e-tv", "revision": 1}
PRIOR = {"channel": "tv", "roi_prior": {"mu": 0.1, "sigma": 0.5}, "experiment": "e-tv", "revision": 1}


@pytest.fixture
def tests_on_both(workspace):  # noqa: F811
    """A scale-up measured in orders and one measured in revenue, which
    Meridian takes as ROI priors without being asked."""
    for outcome in ("orders", "revenue"):
        registry.register(workspace / "experiments",
                          go_dark(id=f"e-{outcome}", design_type="scale_up", outcome=outcome))
    return workspace


def _uncalibrated(cfg, rec):
    assert not cfg.get("calibration") and not cfg.get("roi_priors") and rec["used"] == []


def test_neither_an_orders_nor_a_revenue_test_becomes_a_prior(tests_on_both):
    """The config doesn't ask for calibration, so the fit goes on without it."""
    cfg, rec = _pull("meridian", tests_on_both, **MODEL)
    _uncalibrated(cfg, rec)
    for test in ("e-orders", "e-revenue"):
        (n,) = [n for n in rec["notes"] if n.startswith(f"experiment {test} ")]
        assert "revenue_per_kpi" in n and "not used" in n
        assert "analyse it again" not in n     # nothing is wrong with the test
    assert any("fitted without registered tests" in n for n in rec["notes"])


def test_the_same_model_without_the_column_is_still_calibrated(tests_on_both):
    cfg, rec = _pull("meridian", tests_on_both, kpi_type="non_revenue",
                     coord_to_columns={k: v for k, v in COLS.items() if k != "revenue_per_kpi"})
    assert [t["experiment"] for t in cfg["calibration"]] == ["e-orders"]
    assert {u["id"] for u in rec["used"]} == {"e-orders"}


@pytest.mark.parametrize("asked", [PLAIN, CONVERTED, {"experiments": "auto"}])
def test_a_config_that_asks_for_calibration_stops(tests_on_both, asked):
    """Before the converted route looks for its uncalibrated fit, which isn't there."""
    with pytest.raises(ValueError) as e:
        _pull("meridian", tests_on_both, **MODEL, **asked)
    assert "revenue_per_kpi" in e.value.what and "price" in e.value.what
    assert "orders" in e.value.why and "revenue" in e.value.why
    assert "without calibration" in e.value.next_step and '"experiments": false' in e.value.next_step


@pytest.mark.parametrize("asked", [PLAIN, CONVERTED])
def test_allow_uncalibrated_fits_without(tests_on_both, asked):
    cfg, rec = _pull("meridian", tests_on_both, **MODEL, **asked, allow_uncalibrated=True)
    _uncalibrated(cfg, rec)
    assert any("allow_uncalibrated" in n for n in rec["notes"])


def test_the_advice_in_the_message_works(tests_on_both):
    cfg, rec = _pull("meridian", tests_on_both, **MODEL, experiments=False)
    _uncalibrated(cfg, rec)


@pytest.mark.parametrize("given", [{"calibration": [ROW]}, {"roi_priors": [PRIOR]}])
def test_a_registered_test_written_into_the_config_is_refused_too(tests_on_both, given):
    """At the pull, whatever allow_uncalibrated says (the row would stay in),
    and where the prior is built, which scripts call on their own."""
    for call in (lambda: _pull("meridian", tests_on_both, **MODEL, **given, experiments=False,
                               allow_uncalibrated=True),
                 lambda: mx.build_model({"csv_path": "none.csv", **MODEL, **given})):
        with pytest.raises(ValueError) as e:
            call()
        assert "e-tv" in e.value.what and "revenue_per_kpi" in e.value.what
        assert "remove" in e.value.next_step and "without calibration" in e.value.next_step


def test_a_row_typed_in_by_hand_is_left_to_its_author():
    """No registry id: its roi is the author's own figure, in revenue as engines.md asks."""
    row = {k: v for k, v in ROW.items() if k not in ("experiment", "revision")}
    calibrate.refuse_registered_rows({**MODEL, "calibration": [row]})


def test_the_fit_command_fits_and_exports_without_calibration(tests_on_both, monkeypatch, capsys):
    """The whole command with Meridian's own steps standing in: what reaches
    the fit holds no prior, and the export records why."""
    ws, seen = tests_on_both, {}
    cfg = {"csv_path": str(ws / "data.csv"), **MODEL, "media_spend_to_channel": {"tv_spend": "tv"}}
    (ws / "cfg.json").write_text(json.dumps(cfg), encoding="utf-8")

    def export(mmm, args, calibration_tests=None):
        seen["exported"] = calibration_tests
        (ws / "out" / "model_info.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr("rapid_mmm.checkout.require_checkout", lambda *_: None)
    monkeypatch.setattr(mx, "fit", lambda config: seen.update(config=config))
    monkeypatch.setattr(mx, "_export", export)
    for name in ("read_data", "stamp_fingerprint", "stamp_spend_range", "save_model", "record_fit_identity",
                 "write_profile", "record_run", "register_export"):
        monkeypatch.setattr(mx, name, lambda *a, **k: "")
    mx.main_fit(["--config", str(ws / "cfg.json"), "--out", str(ws / "out")])
    assert not seen["config"].get("calibration") and not seen["config"].get("roi_priors")
    assert seen["exported"] == []
    info = json.loads((ws / "out" / "model_info.json").read_text(encoding="utf-8"))
    assert info["calibration_experiments"]["used"] == []
    assert "revenue_per_kpi" in capsys.readouterr().out


@pytest.mark.parametrize("kpi_type", ["revenue", None])
def test_a_revenue_model_is_told_to_remove_the_column(tests_on_both, kpi_type):
    """Meridian ignores the column when the KPI is revenue (2.2.2's
    InputData), so the reason above would be untrue: without the column the
    model is calibrated as usual."""
    cols = {**COLS, "kpi": "revenue"}
    given = {"coord_to_columns": cols, **({"kpi_type": kpi_type} if kpi_type else {})}
    cfg, rec = _pull("meridian", tests_on_both, **given)
    _uncalibrated(cfg, rec)
    (n,) = [n for n in rec["notes"] if n.startswith("experiment e-revenue ")]
    assert "ignores" in n and "too low" not in n and "counts" not in n
    with pytest.raises(ValueError) as e:
        _pull("meridian", tests_on_both, **given, experiments="auto")
    assert "ignores" in e.value.why and "too low" not in e.value.why
    assert "remove revenue_per_kpi" in e.value.next_step
    del cols["revenue_per_kpi"]
    cfg, rec = _pull("meridian", tests_on_both, **given, experiments="auto")
    assert "e-revenue" in {u["id"] for u in rec["used"]}


def test_the_grades_never_say_to_calibrate_such_a_model(tests_on_both, monkeypatch):
    """With "experiments": false, as the messages advise, the export has no
    refusal notes, and the step was "Calibrate the model on this test."."""
    pytest.importorskip("pandas")
    from rapid_mmm import converted_prior, grades, grading
    monkeypatch.setattr(converted_prior, "region_history", lambda *a, **k: {})
    monkeypatch.setattr(converted_prior, "predict_experiment", lambda *a: [-600.0 + 2.1 * i for i in range(1000)])

    class Results:
        period = None
    rec = {"id": "t", "channel": "tv", "design_type": "go_dark", "weeks": 8, "outcome": "revenue",
           "geos": {"treatment": ["a", "b"], "control": ["c", "d"]}, "lift": {"estimate": -500.0, "se": 100.0}}

    def fix(cfg):
        comp, _ = grading.experiment_component(Results(), {}, "tv", [rec], {"t": {"status": "pass"}}, None,
                                               "geo", "date", model=grading.model_explains(cfg, {}))
        assert comp["reason"] == grading.NO_DIRECTION
        comps = {"convergence": {"level": None}, "identifiability": {"level": "A"},
                 "agreement": {"level": None, "reason": "one healthy engine"}, "experiment": comp}
        return grading.component_words(comps, {}, stuck=False, data_lv="A",
                                       prior={"level": "A", "contraction": 0.6},
                                       f={"on_air_share": 1.0, "within_geo_cv": 0.5, "pairs": [], "entries": []},
                                       planned=False)["experiment"][2]
    assert fix(MODEL) == grades.QUESTION_FIX["checks"]
    assert fix({"target_column": "revenue"}) == grades.FIX_CALIBRATE       # every other model as before


def test_grading_and_the_dashboard_read_the_refusal(tests_on_both):
    pytest.importorskip("pandas")
    from rapid_mmm import dashboard, grading
    _, rec = _pull("meridian", tests_on_both, **MODEL)
    assert {"e-orders", "e-revenue"} <= grading.refused_in_calibration({"calibration_experiments": rec})
    said = {str(dashboard._refusal(dashboard.NOTE_OF.match(n).group(2))) for n in rec["notes"]
            if n.startswith(("experiment e-orders ", "experiment e-revenue "))}
    assert said == {"This model's settings name a column for the revenue of one unit, so no test calibrates it yet."}
