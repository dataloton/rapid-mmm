"""Model health verdicts, calibration notes and the server's import hygiene."""

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from rapid_mmm.results import MMMResults

DATA_DIR = Path(__file__).resolve().parent.parent / "data" / "meridian_sample"


def _load_with(tmp_path, **info_updates) -> MMMResults:
    """The sample model, with model_info.json fields replaced."""
    for f in DATA_DIR.iterdir():
        shutil.copy(f, tmp_path / f.name)
    info = json.loads((tmp_path / "model_info.json").read_text(encoding="utf-8"))
    for key, value in info_updates.items():
        if value is None:
            info.pop(key, None)
        else:
            info[key] = value
    (tmp_path / "model_info.json").write_text(json.dumps(info), encoding="utf-8")
    return MMMResults.load(tmp_path)


def _health(status="PASS", rhat=1.01, test=None, checks=(), channel_warnings=None):
    fit = {"national": {"all": {"r_squared": 0.9, "mape": 0.05, "wmape": 0.05}}}
    if test:
        fit["national"]["test"] = test
    return {"status": status, "summary": "s", "health_score": 90.0,
            "max_r_hat": rhat, "max_r_hat_parameter": "beta_m", "fit": fit,
            "checks": list(checks), "channel_warnings": channel_warnings or {}}


# ------------------------------------------------------------------ verdicts

def test_healthy(tmp_path):
    h = _load_with(tmp_path, health=_health()).model_health()
    assert h["verdict"] == "Healthy"
    assert h["warnings"] == []


def test_review_check_means_caution(tmp_path):
    checks = [{"name": "High variance", "status": "REVIEW", "message": "wide", "channels": ["tv"]}]
    h = _load_with(tmp_path, health=_health(checks=checks)).model_health()
    assert h["verdict"] == "Usable with caution"
    assert any("High variance" in w for w in h["warnings"])


def test_failed_check_means_not_reliable(tmp_path):
    checks = [{"name": "Baseline", "status": "FAIL", "message": "negative", "channels": []}]
    h = _load_with(tmp_path, health=_health(status="FAIL", checks=checks)).model_health()
    assert h["verdict"] == "Not reliable"


def test_unconverged_chains(tmp_path):
    """The shared standard (health_rules): <= 1.01 pass, <= 1.05 review, above
    fail. Before 2026-12-08 the limits were Meridian's 1.2 and 10."""
    assert _load_with(tmp_path, health=_health(rhat=1.01)).model_health()["verdict"] \
        == "Healthy"
    assert _load_with(tmp_path, health=_health(rhat=1.03)).model_health()["verdict"] \
        == "Usable with caution"
    for rhat in (1.06, 1.5, 12.0):
        h = _load_with(tmp_path, health=_health(rhat=rhat)).model_health()
        assert h["verdict"] == "Not reliable", rhat
        assert "R-hat" in h["warnings"][0]
    # An engine's own PASS doesn't override the shared standard.
    h = _load_with(tmp_path, health=_health(rhat=1.09, checks=[
        {"name": "Convergence", "status": "PASS", "message": "fine"}])).model_health()
    assert h["verdict"] == "Not reliable"
    assert [c["status"] for c in h["checks"] if c["name"] == "Convergence"] == ["FAIL"]


@pytest.mark.parametrize("health, status", [
    ({"max_r_hat": 1.01}, "PASS"), ({"max_r_hat": 1.0101}, "REVIEW"),
    ({"max_r_hat": 1.05}, "REVIEW"), ({"max_r_hat": 1.0501}, "FAIL"),
    ({"divergences": 0, "draws": 2000}, "PASS"), ({"divergences": 1, "draws": 2000}, "REVIEW"),
    ({"divergences": 20, "draws": 2000}, "REVIEW"), ({"divergences": 21, "draws": 2000}, "FAIL"),
    ({"divergences": 46, "draws": 2000}, "FAIL"),           # hb on business C, 2.3%
    ({"min_ess_bulk": 400}, "PASS"), ({"min_ess_bulk": 399}, "REVIEW"),
    ({"min_ess_bulk": 100}, "REVIEW"), ({"min_ess_bulk": 99}, "FAIL"),
])
def test_shared_convergence_standard(health, status):
    from rapid_mmm.health_rules import sampler_checks

    (check,) = sampler_checks(health)
    assert check["status"] == status, check


def test_holdout_metrics(tmp_path):
    bad_mape = {"r_squared": 0.5, "mape": 0.35, "wmape": 0.3}
    h = _load_with(tmp_path, health=_health(test=bad_mape)).model_health()
    assert h["verdict"] == "Usable with caution"
    assert h["holdout"] is True
    worse_than_mean = {"r_squared": -0.4, "mape": 0.1, "wmape": 0.1}
    assert _load_with(tmp_path, health=_health(test=worse_than_mean)).model_health()[
        "verdict"] == "Not reliable"


def test_no_health_exported(tmp_path):
    r = _load_with(tmp_path, health=None)
    assert r.model_health()["verdict"] == "Unknown"
    assert "model_health" not in r.summary()


def test_channel_warnings_reach_channel_roi(tmp_path):
    r = _load_with(tmp_path, health=_health(
        channel_warnings={"tv": ["High variance: its ROI is very uncertain."]}))
    assert r.channel_roi("tv")["model_warnings"] == ["High variance: its ROI is very uncertain."]
    assert "model_warnings" not in r.channel_roi("search")


def test_sample_data_health(tmp_path):
    h = MMMResults.load(DATA_DIR).model_health()
    assert h["verdict"] in {"Healthy", "Usable with caution", "Not reliable"}
    assert h["holdout"] is True
    assert h["calibrated_channels"] == ["search"]


# --------------------------------------------------------------- calibration

def test_calibrated_channel(tmp_path):
    cal = {"channels": {"search": [{"experiment_roi": 3.3, "standard_error": 0.45,
                                    "start_date": "2026-03-02", "end_date": "2026-04-12",
                                    "total_spend": 40000, "kpi_type": "revenue"}]}}
    r = _load_with(tmp_path, calibration=cal)
    c = r.channel_roi("search")["calibration"]
    assert c["calibrated"] is True
    assert c["note"].startswith("Calibrated with experiment: lift test ROI 3.30 (SE 0.45)")
    assert r.channel_roi("tv")["calibration"]["calibrated"] is False
    assert r.summary()["calibrated_channels"] == ["search"]


def test_calibration_without_dates(tmp_path):
    cal = {"channels": {"tv": [{"experiment_roi": 1.1, "standard_error": 0.3}]}}
    note = _load_with(tmp_path, calibration=cal).channel_roi("tv")["calibration"]["note"]
    assert "lift test ROI 1.10 (SE 0.30)." in note


def test_no_calibration_block_means_no_field(tmp_path):
    r = _load_with(tmp_path, calibration=None)
    assert "calibration" not in r.channel_roi("search")
    assert "calibrated_channels" not in r.summary()


def test_calibration_unknown_channel_rejected(tmp_path):
    with pytest.raises(ValueError, match="radio"):
        _load_with(tmp_path, calibration={"channels": {"radio": [{"experiment_roi": 1}]}})


# ------------------------------------------------------------------- server

HEAVY = ("numpy", "pandas", "meridian", "tensorflow", "jax", "pymc", "pymc_marketing",
         "pytensor", "arviz", "rpy2", "nevergrad", "statsmodels", "scipy",
         "rapid_mmm.robyn_export", "rapid_mmm.arima_benchmark", "rapid_mmm.hb_export")


def test_server_imports_no_numpy_meridian_pymc_statsmodels_or_r():
    """The server loads every sample (Robyn's, the ARIMA benchmark and MTA
    included), compares them, cross-checks MTA and optimises with each
    objective without numpy, statsmodels, PyMC, Meridian or R."""
    code = ("import sys, rapid_mmm.server as s; s.get_models(); s.compare_models(); "
            "s.get_model_health(); s.get_mta_crosscheck(); "
            "s.optimize_budget(objective='p10', min_prob_gain=0.8, model='robyn'); "
            f"print([m for m in {HEAVY!r} if m in sys.modules])")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                         check=True).stdout.strip()
    assert out == "[]"


def test_robyn_exporter_needs_no_numpy_or_r_to_import():
    code = ("import sys, rapid_mmm.robyn_export; "
            "print([m for m in ('numpy', 'pandas', 'rpy2', 'nevergrad') if m in sys.modules])")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                         check=True).stdout.strip()
    assert out == "[]"


def test_evidence_modules_import_without_numpy_or_statsmodels():
    code = ("import sys, rapid_mmm.arima_benchmark, rapid_mmm.mta, rapid_mmm.evidence; "
            "print([m for m in ('numpy', 'pandas', 'statsmodels', 'scipy') if m in sys.modules])")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                         check=True).stdout.strip()
    assert out == "[]"


def test_health_tool():
    from rapid_mmm import server

    assert server.get_model_health()["verdict"] in {
        "Healthy", "Usable with caution", "Not reliable"}


# ------------------------------------------------- real Meridian 2.2.2 output

def test_real_meridian_health_block(tmp_path):
    """A health block exported from a real (deliberately tiny) Meridian fit."""
    health = json.loads((Path(__file__).parent / "fixtures" / "meridian_2_2_2_health.json")
                        .read_text(encoding="utf-8"))
    h = _load_with(tmp_path, health=health).model_health()
    assert h["verdict"] == "Not reliable"
    assert h["holdout"] is True
    assert h["holdout_window"] == {"dates": [["2025-11-10", "2025-12-29"]]}
    w = h["warnings"]
    # Our short R-hat and holdout warnings replace Meridian's longer
    # Convergence and Goodness of fit messages instead of repeating them,
    # and Meridian failing Convergence makes the R-hat warning fatal.
    assert sum(x.startswith("Convergence:") for x in w) == 1
    assert not any(x.startswith("Goodness of fit:") for x in w)
    assert w[0].startswith("Convergence: Max R-hat is 2.840")   # shared standard: fail
    assert w[1].startswith("Holdout R² is -29.96")
    assert any(x.startswith("Holdout error is high: MAPE 30%") for x in w)
    assert any(x.startswith("Prior-posterior shift:") for x in w)
    assert any(x.startswith("Potential bias:") for x in w)
    assert len(w) == 5


def test_meridian_divergences_come_from_sample_stats():
    import numpy as np

    from rapid_mmm.meridian_export import divergence_count

    flags = np.zeros((4, 500), bool)
    flags[1, :12] = True
    assert divergence_count({"diverging": flags, "step_size": np.ones((4, 500))}) == {
        "divergences": 12, "draws": 2000, "divergence_field": "diverging"}
    assert divergence_count({"is_divergent": flags})["divergences"] == 12
    assert divergence_count({"step_size": np.ones((4, 500))}) is None
    assert divergence_count(None) is None
    # 12 of 2000 is 0.6%: a review under the shared rule.
    from rapid_mmm.health_rules import sampler_checks
    (chk,) = sampler_checks({"divergences": 12, "draws": 2000})
    assert chk["status"] == "REVIEW"



CSV_3_WEEKS = ("date,geo,tv_spend,revenue\n2026-01-05,a,100,1\n2026-01-12,a,0,1\n"
               "2026-01-19,a,120,1\n")


def test_meridian_reexport_from_a_saved_model_keeps_fit_only_fields(tmp_path, monkeypatch):
    """rapid-mmm-export --model model.binpb re-exports without refitting; the
    calibration record, registry stamp and fingerprint carry forward, and
    --config adds the training weeks' spend range."""
    from rapid_mmm import meridian_export as mx
    from rapid_mmm.export_common import data_fingerprint

    out = tmp_path / "meridian_before"
    out.mkdir()
    csv_path = tmp_path / "w.csv"
    csv_path.write_text(CSV_3_WEEKS, encoding="utf-8")
    fp = {**data_fingerprint(csv_path), "fitted_on": "the fit machine"}
    previous = {"model_name": "old", "data_fingerprint": fp,
                "calibration_experiments": [{"id": "c-tv-1", "revision": 1}],
                "calibration": {"channels": {"tv": {"roi": 1.3}}, "kind": "roi_prior"}}
    (out / "model_info.json").write_text(json.dumps(previous), encoding="utf-8")

    def fake_export(mmm, args, calibration_tests=None):
        assert mmm == "loaded" and calibration_tests is None
        (out / "model_info.json").write_text(json.dumps(
            {"model_name": "new", "calibration": {"channels": {}},
             "health": {"divergences": 3, "draws": 2000}}), encoding="utf-8")

    monkeypatch.setattr(mx, "load_model", lambda p: "loaded")
    monkeypatch.setattr(mx, "_export", fake_export)
    monkeypatch.setattr(mx, "record_run", lambda *a, **k: None)
    cfg = {"csv_path": str(csv_path), "coord_to_columns": {"time": "date", "geo": "geo"},
           "media_spend_to_channel": {"tv_spend": "tv"}}
    (tmp_path / "cfg.json").write_text(json.dumps(cfg), encoding="utf-8")
    mx.main_export(["--model", "model.binpb", "--out", str(out), "--config",
                    str(tmp_path / "cfg.json")])
    info = json.loads((out / "model_info.json").read_text(encoding="utf-8"))
    assert info["model_name"] == "new" and info["health"]["divergences"] == 3
    assert info["calibration_experiments"] == previous["calibration_experiments"]
    assert info["calibration"] == previous["calibration"]
    assert info["data_fingerprint"] == fp                          # the original is kept
    assert info["spend_range"]["tv"]["weeks_on"] == 2


def test_meridian_reexport_refuses_different_data(tmp_path, monkeypatch):
    from rapid_mmm import meridian_export as mx
    from rapid_mmm.export_common import data_fingerprint

    out = tmp_path / "e"
    out.mkdir()
    csv_path = tmp_path / "w.csv"
    csv_path.write_text("date,tv_spend\n2026-01-05,1\n", encoding="utf-8")
    fp = data_fingerprint(csv_path)
    (out / "model_info.json").write_text(json.dumps({"data_fingerprint": {**fp, "sha256": "x"}}),
                                         encoding="utf-8")
    called = []
    monkeypatch.setattr(mx, "load_model", lambda p: called.append(p))
    (tmp_path / "cfg.json").write_text(json.dumps({"csv_path": str(csv_path)}), encoding="utf-8")
    with pytest.raises(SystemExit, match="isn't the data"):
        mx.main_export(["--model", "m.binpb", "--out", str(out), "--config",
                        str(tmp_path / "cfg.json")])
    assert not called
