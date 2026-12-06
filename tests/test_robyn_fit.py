"""End-to-end test with a real (tiny) Robyn fit, through Rscript.

Skipped unless R, Robyn and nevergrad are found. Point ROBYN_PYTHON (or
RETICULATE_PYTHON) at a Python with nevergrad; a .venv-robyn in the repo is
used if present. It writes two geos of synthetic weekly data, fits with an
8-week holdout and one lift test at 300 iterations x 2 trials, exports, and
reads the export back. The fit is far too short to be a good model; the
point is that every piece runs and agrees with Robyn's own numbers.

    pytest -m robyn
"""

import json
import os
from pathlib import Path

import pytest

from meridian_mcp import robyn_export as rx
from meridian_mcp.export_common import write_export
from meridian_mcp.results import MMMResults

from fit_data import CHANNELS, WEEKS, config_for, write_weekly_csv

pytestmark = pytest.mark.robyn
ROOT = Path(__file__).resolve().parents[1]


def _python():
    env = os.environ.get("ROBYN_PYTHON") or os.environ.get("RETICULATE_PYTHON")
    if env:
        return env
    local = ROOT / ".venv-robyn" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    return str(local) if local.exists() else None


@pytest.fixture(scope="module")
def fitted(tmp_path_factory):
    try:
        rx.find_rscript()
    except rx.RobynNotAvailable as e:
        pytest.skip(str(e))
    tmp = tmp_path_factory.mktemp("robyn_fit")
    start = write_weekly_csv(tmp / "weekly.csv")
    config = config_for(tmp / "weekly.csv", start)
    config["model_spec"] = {"iterations": 300, "trials": 2, "seed": 1,
                            "prophet_vars": ["trend", "holiday"]}
    try:
        raw, job, extras = rx.fit(config, tmp / "model", python=_python())
    except rx.RobynNotAvailable as e:
        pytest.skip(str(e))
    export = rx.extract(raw, job, extras, currency="USD", model_name="tiny-robyn-fit")
    out = write_export(export, tmp / "export")
    return raw, job, extras, export, out


def test_export_loads_with_model_selection_spread(fitted):
    raw, _, _, export, out = fitted
    r = MMMResults.load(out)
    assert r.list_channels() == sorted(CHANNELS)
    assert r.engine.startswith("Robyn 3.")
    assert r.uncertainty_kind == "model_selection"
    assert r.period == "2025-01-06/2025-12-29"
    roi = r.channel_roi("search")
    assert r.n_draws == len(raw["cluster"]["models"])
    if r.n_draws > 1:
        assert "not a posterior" in roi["uncertainty"]
        assert roi["models_with_roi_above_1"]["of"] == r.n_draws
        lo, hi = roi["roi_ci"]
        assert lo - 1e-4 <= roi["roi"] <= hi + 1e-4  # roi is rounded to 4 places


def test_curve_matches_robyns_response_function(fitted):
    """At current spend the export equals robyn_response's own figure
    (mean_response_total, a weekly mean) over the window's weeks."""
    raw, _, extras, export, _ = fitted
    rows = {r["channel"]: r for r in export["channel_summary"]}
    for col, name in extras["channel_names"].items():
        assert rows[name]["incremental_outcome"] == pytest.approx(
            raw["robyn_total_at_current"][col] * raw["window"]["n"], rel=1e-9), name


def test_health_from_robyn_diagnostics(fitted):
    raw, _, _, export, out = fitted
    health = export["model_info"]["health"]
    names = [c["name"] for c in health["checks"]]
    assert names[:2] == ["Convergence", "Goodness of fit"]
    assert "Decomposition (DECOMP.RSSD)" in names and "Calibration" in names
    assert health["holdout_window"]["dates"][0][1] == "2025-12-29"
    fit = health["fit"]["national"]
    assert {"all", "train", "test"} <= set(fit)
    assert raw["window"]["n"] == WEEKS
    h = MMMResults.load(out).model_health()
    assert h["holdout"] is True


def test_calibration_reaches_robyn_and_the_export(fitted):
    raw, job, _, export, out = fitted
    assert job["calibration"][0]["channel"] == "search_spend"
    assert raw["calibration"], "Robyn reported no calibration result"
    rec = export["model_info"]["calibration"]
    assert rec["kind"] == "objective"
    assert rec["channels"]["search"][0]["experiment_roi"] == pytest.approx(2.4)
    r = MMMResults.load(out)
    assert r.channel_roi("search")["calibration"]["calibrated"] is True
    assert r.channel_roi("tv")["calibration"]["calibrated"] is False


def test_curves_rise_with_spend(fitted):
    _, _, _, export, _ = fitted
    for ch in CHANNELS:
        ys = [p["incremental_outcome"] for p in export["response_curves"] if p["channel"] == ch]
        assert ys == sorted(ys), ch


@pytest.mark.xfail(strict=True, reason=(
    "Robyn's holdout leaks: Prophet's trend and holiday terms and the ridge penalty "
    "range use every week's outcome, and model choice uses the validation weeks. "
    "If this starts passing, Robyn stopped leaking: drop HOLDOUT_LEAK."))
def test_no_holdout_leakage(fitted, tmp_path):
    """Changing the held-out weeks' outcomes should not change the predictions
    for Robyn's test weeks. Robyn is deterministic for a seed (two fits of the
    same data matched exactly when this test was written), so any difference
    is the holdout reaching the fit."""
    from fit_data import perturb_holdout

    raw_a, _, extras, _, _ = fitted
    start = write_weekly_csv(tmp_path / "weekly.csv")
    config = config_for(tmp_path / "weekly.csv", start)
    config["model_spec"] = {"iterations": 300, "trials": 2, "seed": 1,
                            "prophet_vars": ["trend", "holiday"]}
    assert perturb_holdout(tmp_path / "weekly.csv", config["holdout"]["dates"][0][0]) == 16
    raw_b, _, _ = rx.fit(config, tmp_path / "model", python=_python())
    _, val_end = rx.robyn_split(WEEKS, extras["holdout"]["train_size"])
    a, b = raw_a["fitted"]["predicted"][val_end:], raw_b["fitted"]["predicted"][val_end:]
    assert b == pytest.approx(a, rel=1e-9)
