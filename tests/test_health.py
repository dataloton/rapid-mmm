"""Model health verdicts, calibration notes and the server's import hygiene."""

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from meridian_mcp.results import MMMResults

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
    assert _load_with(tmp_path, health=_health(rhat=1.5)).model_health()["verdict"] \
        == "Usable with caution"
    h = _load_with(tmp_path, health=_health(rhat=12.0)).model_health()
    assert h["verdict"] == "Not reliable"
    assert "R-hat" in h["warnings"][0]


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
         "meridian_mcp.robyn_export", "meridian_mcp.arima_benchmark", "meridian_mcp.hb_export")


def test_server_imports_no_numpy_meridian_pymc_statsmodels_or_r():
    """The server loads every sample (Robyn's, the ARIMA benchmark and MTA
    included), compares them, cross-checks MTA and optimises with each
    objective without numpy, statsmodels, PyMC, Meridian or R."""
    code = ("import sys, meridian_mcp.server as s; s.get_models(); s.compare_models(); "
            "s.get_model_health(); s.get_mta_crosscheck(); "
            "s.optimize_budget(objective='p10', min_prob_gain=0.8, model='robyn'); "
            f"print([m for m in {HEAVY!r} if m in sys.modules])")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                         check=True).stdout.strip()
    assert out == "[]"


def test_robyn_exporter_needs_no_numpy_or_r_to_import():
    code = ("import sys, meridian_mcp.robyn_export; "
            "print([m for m in ('numpy', 'pandas', 'rpy2', 'nevergrad') if m in sys.modules])")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                         check=True).stdout.strip()
    assert out == "[]"


def test_evidence_modules_import_without_numpy_or_statsmodels():
    code = ("import sys, meridian_mcp.arima_benchmark, meridian_mcp.mta, meridian_mcp.evidence; "
            "print([m for m in ('numpy', 'pandas', 'statsmodels', 'scipy') if m in sys.modules])")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                         check=True).stdout.strip()
    assert out == "[]"


def test_health_tool():
    from meridian_mcp import server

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
    assert not any(x.startswith(("Convergence:", "Goodness of fit:")) for x in w)
    assert w[0].startswith("Chains are not fully converged: max R-hat is 2.84")
    assert w[1].startswith("Holdout R² is -29.96")
    assert any(x.startswith("Holdout error is high: MAPE 30%") for x in w)
    assert any(x.startswith("Prior-posterior shift:") for x in w)
    assert any(x.startswith("Potential bias:") for x in w)
    assert len(w) == 5
