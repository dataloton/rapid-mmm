"""End-to-end test with a real (tiny) PyMC-Marketing fit.

Skipped unless PyMC-Marketing is installed (pip install -e ".[pymc,dev]").
It generates synthetic weekly data for two geos, fits with an 8-week holdout
and one lift test using very short chains, exports, and reads the export
back through the server's logic. The fit is far too short to be a good
model; the point is that every piece runs and agrees.

    pytest -m pymc
"""

import csv
import datetime
import math
import random

import pytest

pytest.importorskip("pymc_marketing")
np = pytest.importorskip("numpy")

from meridian_mcp import pymc_export as px  # noqa: E402
from meridian_mcp.export_common import write_export  # noqa: E402
from meridian_mcp.results import MMMResults  # noqa: E402

pytestmark = pytest.mark.pymc

CHANNELS = ("tv", "search", "social")
WEEKS = 52
GEOS = (("east", 1.0), ("west", 0.8))


def _write_weekly_csv(path):
    rng = random.Random(0)
    start = datetime.date(2025, 1, 6)
    rows = []
    for geo, size in GEOS:
        for w in range(WEEKS):
            season = 1 + 0.2 * math.sin(2 * math.pi * w / 52)
            spend = {c: base * size * season * rng.uniform(0.6, 1.4)
                     for c, base in (("tv", 8000), ("search", 4000), ("social", 3000))}
            price = rng.uniform(0.9, 1.1)
            revenue = (120_000 * size * season / price
                       + 2.5 * spend["search"] ** 0.95 + 1.2 * spend["tv"] ** 0.9
                       + 1.5 * spend["social"] ** 0.9) * rng.uniform(0.95, 1.05)
            rows.append({"week": (start + datetime.timedelta(weeks=w)).isoformat(),
                         "region": geo, "price_index": round(price, 4),
                         "revenue": round(revenue, 2),
                         **{f"{c}_spend": round(spend[c], 2) for c in CHANNELS}})
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    return start


def config_for(csv_path, start):
    holdout_from = start + datetime.timedelta(weeks=WEEKS - 8)
    holdout_to = start + datetime.timedelta(weeks=WEEKS - 1)
    return {
        "csv_path": str(csv_path),
        "date_column": "week",
        "target_column": "revenue",
        "geo_column": "region",
        "channel_columns": {f"{c}_spend": c for c in CHANNELS},
        "control_columns": ["price_index"],
        "model_spec": {"adstock": "geometric", "l_max": 4, "saturation": "logistic"},
        "sampling": {"chains": 2, "draws": 60, "tune": 60, "cores": 1, "seed": 1},
        "holdout": {"dates": [[holdout_from.isoformat(), holdout_to.isoformat()]]},
        "calibration": [{"channel": "search", "geo": "east", "x": 4000, "delta_x": 1000,
                         "delta_y": 2400, "sigma": 300,
                         "start_date": "2025-06-02", "end_date": "2025-07-13"}],
    }


def run_tiny_fit(tmp):
    """Fit, export and write to tmp/export. Returns (mmm, export, out_dir)."""
    start = _write_weekly_csv(tmp / "weekly.csv")
    config = config_for(tmp / "weekly.csv", start)
    mmm = px.fit(config)
    export = px.extract(mmm, n_draws=40, currency="USD", model_name="tiny-pymc-fit")
    out = write_export(export, tmp / "export")
    return mmm, export, out


@pytest.fixture(scope="module")
def fitted(tmp_path_factory):
    return run_tiny_fit(tmp_path_factory.mktemp("pymc_fit"))


def test_export_loads_and_has_draws(fitted):
    _, export, out = fitted
    r = MMMResults.load(out)
    assert r.list_channels() == sorted(CHANNELS)
    assert r.n_draws == 40
    assert r.engine.startswith("PyMC-Marketing")
    assert r.period == "2025-01-06/2025-12-29"  # all weeks, not just training


def test_health_is_exported_with_holdout(fitted):
    _, export, out = fitted
    health = export["model_info"]["health"]
    assert "notes" not in health, health.get("notes")
    assert health["status"] in {"PASS", "REVIEW", "FAIL"}
    assert health["max_r_hat"] > 0 and health["divergences"] >= 0
    assert health["holdout_window"]["dates"][0][1] == "2025-12-29"
    assert {"all", "train", "test"} <= set(health["fit"]["national"])
    assert {"all", "train", "test"} <= set(health["fit"]["geo"])
    h = MMMResults.load(out).model_health()
    assert h["verdict"] in {"Healthy", "Usable with caution", "Not reliable"}
    assert h["holdout"] is True
    assert [c["name"] for c in h["checks"]] == ["Convergence", "Divergences", "Goodness of fit"]


def test_calibration_reaches_the_model_and_the_export(fitted):
    mmm, export, out = fitted
    rec = export["model_info"]["calibration"]
    assert rec["kind"] == "likelihood"
    assert rec["channels"]["search"][0]["experiment_roi"] == pytest.approx(2.4)
    assert "lift_measurements" in mmm.model.named_vars
    r = MMMResults.load(out)
    assert r.channel_roi("search")["calibration"]["calibrated"] is True
    assert r.channel_roi("tv")["calibration"]["calibrated"] is False


def test_exported_roi_matches_pymc_marketing(fitted):
    """Exported ROI and mROI match PyMC-Marketing's own ratios, spend-weighted
    over geos."""
    mmm, export, _ = fitted
    data = mmm.idata["fit_data"].to_dataset()
    rows = {r["channel"]: r for r in export["channel_summary"]}
    roas = mmm.incrementality.contribution_over_spend(frequency="all_time")
    mroas = mmm.incrementality.marginal_contribution_over_spend(frequency="all_time")
    for ch in CHANNELS:
        geo_spend = data[ch].sum("week")  # spend per region
        w = geo_spend / geo_spend.sum()
        roi = float((roas.sel(channel=ch) * w).sum("region").mean(("chain", "draw")))
        mroi = float((mroas.sel(channel=ch) * w).sum("region").mean(("chain", "draw")))
        assert rows[ch]["roi"] == pytest.approx(roi, rel=1e-3), ch
        assert rows[ch]["mroi"] == pytest.approx(mroi, rel=1e-3), ch


def test_curves_rise_with_spend(fitted):
    _, export, _ = fitted
    for ch in CHANNELS:
        ys = [p["incremental_outcome"] for p in export["response_curves"] if p["channel"] == ch]
        assert ys == sorted(ys), ch
