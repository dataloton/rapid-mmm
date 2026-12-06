"""End-to-end test with a real (tiny) Meridian fit.

Skipped unless Meridian is installed (pip install -e ".[meridian,dev]").
It generates a year of synthetic weekly data, fits Meridian with a holdout
and one lift-test-calibrated channel using very short MCMC chains, exports,
and reads the export back through the server's logic. The fit is far too
short to be a good model; the point is that every piece runs and agrees.

    pytest -m meridian
"""

import csv
import datetime
import math
import random

import pytest

pytest.importorskip("meridian")
np = pytest.importorskip("numpy")

from meridian_mcp import meridian_export as mx  # noqa: E402
from meridian_mcp.results import MMMResults  # noqa: E402

pytestmark = pytest.mark.meridian

CHANNELS = ("tv", "search", "social")
WEEKS = 52


def _write_weekly_csv(path):
    rng = random.Random(0)
    start = datetime.date(2025, 1, 6)
    rows = []
    for geo, pop in (("east", 1_000_000), ("west", 800_000)):
        for w in range(WEEKS):
            season = 1 + 0.2 * math.sin(2 * math.pi * w / 52)
            spend = {c: base * season * rng.uniform(0.6, 1.4)
                     for c, base in (("tv", 8000), ("search", 4000), ("social", 3000))}
            price = rng.uniform(0.9, 1.1)
            revenue = (120_000 * season * pop / 1e6 / price
                       + 2.5 * spend["search"] ** 0.95 + 1.2 * spend["tv"] ** 0.9
                       + 1.5 * spend["social"] ** 0.9) * rng.uniform(0.95, 1.05)
            rows.append({
                "week": (start + datetime.timedelta(weeks=w)).isoformat(),
                "region": geo, "population": pop, "price_index": round(price, 4),
                "revenue": round(revenue, 2),
                **{f"{c}_spend": round(spend[c], 2) for c in CHANNELS},
                **{f"{c}_impressions": round(spend[c] * 100, 0) for c in CHANNELS},
            })
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    return start


@pytest.fixture(scope="module")
def fitted(tmp_path_factory):
    return run_tiny_fit(tmp_path_factory.mktemp("fit"))


def tiny_config(tmp):
    """Write the data to tmp/weekly.csv and return the tiny fit's config."""
    start = _write_weekly_csv(tmp / "weekly.csv")
    holdout_from = start + datetime.timedelta(weeks=WEEKS - 8)
    holdout_to = start + datetime.timedelta(weeks=WEEKS - 1)
    return {
        "csv_path": str(tmp / "weekly.csv"),
        "kpi_type": "revenue",
        "coord_to_columns": {
            "time": "week", "geo": "region", "kpi": "revenue", "population": "population",
            "controls": ["price_index"],
            "media": [f"{c}_impressions" for c in CHANNELS],
            "media_spend": [f"{c}_spend" for c in CHANNELS],
        },
        "media_to_channel": {f"{c}_impressions": c for c in CHANNELS},
        "media_spend_to_channel": {f"{c}_spend": c for c in CHANNELS},
        "model_spec": {"max_lag": 4},
        "sampling": {"n_prior": 50, "n_chains": 2, "n_adapt": 60, "n_burnin": 60,
                     "n_keep": 60, "seed": 1},
        "holdout": {"dates": [[holdout_from.isoformat(), holdout_to.isoformat()]]},
        "calibration": [{
            "channel": "search", "roi": 2.4, "standard_error": 0.3,
            "start_date": "2025-06-02", "end_date": "2025-07-13", "total_spend": 50_000,
        }],
    }


def run_tiny_fit(tmp):
    """Fit, export and write to tmp/export. Returns (mmm, export, out_dir)."""
    config = tiny_config(tmp)
    mmm = mx.fit(config)
    export = mx.extract(mmm, n_draws=40, currency="USD", model_name="tiny-test-fit",
                        calibration_tests=mx.parse_calibration(config["calibration"]))
    out = mx.write_export(export, tmp / "export")
    return mmm, export, out


def test_export_loads_and_has_draws(fitted):
    _, _, out = fitted
    r = MMMResults.load(out)
    assert r.list_channels() == sorted(CHANNELS)
    assert r.n_draws == 40


def test_health_is_exported_with_holdout(fitted):
    _, export, out = fitted
    health = export["model_info"]["health"]
    assert "notes" not in health, health.get("notes")
    assert health["status"] in {"PASS", "REVIEW", "FAIL"}
    assert health["max_r_hat"] > 0
    assert {"all", "train", "test"} <= set(health["fit"]["national"])
    assert health["holdout_window"]["dates"][0][1] == "2025-12-29"
    assert health["holdout_leak"] == mx.HOLDOUT_LEAK   # labelled not clean
    assert export["model_info"]["engine"].startswith("Google Meridian")
    h = MMMResults.load(out).model_health()
    assert h["verdict"] in {"Healthy", "Usable with caution", "Not reliable"}
    assert h["holdout"] is True
    assert h["checks"]


def test_calibration_reaches_the_model_and_the_export(fitted):
    mmm, export, out = fitted
    assert export["model_info"]["calibration"]["channels"]["search"][0]["experiment_roi"] == 2.4
    from_model = mx.calibration_from_model(mmm)
    assert set(from_model["channels"]) == {"search"}
    assert from_model["channels"]["search"][0]["experiment_roi"] == pytest.approx(2.4)
    r = MMMResults.load(out)
    assert r.channel_roi("search")["calibration"]["calibrated"] is True
    assert r.channel_roi("tv")["calibration"]["calibrated"] is False


def test_exported_roi_matches_meridian_analyzer(fitted):
    """The v0.2 claim: exported ROI and mROI match Meridian's own Analyzer."""
    mmm, export, _ = fitted
    from meridian.analysis import analyzer

    an = analyzer.Analyzer(model_context=mmm.model_context, inference_data=mmm.inference_data)
    channels = [str(c) for c in mmm.input_data.get_all_paid_channels()]
    roi = np.asarray(an.roi(), dtype=float).reshape(-1, len(channels)).mean(axis=0)
    mroi = np.asarray(an.marginal_roi(), dtype=float).reshape(-1, len(channels)).mean(axis=0)
    rows = {r["channel"]: r for r in export["channel_summary"]}
    for j, ch in enumerate(channels):
        assert rows[ch]["roi"] == pytest.approx(roi[j], rel=1e-3), ch
        assert rows[ch]["mroi"] == pytest.approx(mroi[j], rel=1e-3), ch


def test_holdout_predictions(fitted):
    """holdout_predictions.csv (from Analyzer.expected_vs_actual_data, the Test
    set): the 8 held-out weeks, national actual equal to the data, and holdout
    error close to the exported metrics (Meridian's predictive_accuracy
    computes those itself, so they may differ slightly)."""
    from meridian_mcp.export_common import fit_stats

    _, export, out = fitted
    with (out / "holdout_predictions.csv").open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 8 and rows[-1]["date"] == "2025-12-29"
    with (out.parent / "weekly.csv").open(newline="", encoding="utf-8") as f:
        raw = list(csv.DictReader(f))
    for r in rows:
        assert float(r["actual"]) == pytest.approx(
            sum(float(x["revenue"]) for x in raw if x["week"] == r["date"]), rel=1e-4)
        assert float(r["predicted"]) > 0
    got = fit_stats([float(r["actual"]) for r in rows], [float(r["predicted"]) for r in rows])
    want = export["model_info"]["health"]["fit"]["national"]["test"]
    assert got["mape"] == pytest.approx(want["mape"], rel=0.1), (got, want)


@pytest.mark.xfail(strict=True, reason=(
    "Meridian's holdout leaks: its KPI scaling (KpiTransformer mean and stdev over "
    "every geo and week) includes the held-out weeks; the holdout masks only the "
    "likelihood. If this starts passing, Meridian stopped leaking: drop HOLDOUT_LEAK."))
def test_kpi_scaling_ignores_the_holdout(tmp_path):
    """Changing only the held-out weeks' revenue should leave the KPI scaling
    alone. Deterministic: the model is built, not sampled (Meridian's sampling
    with a fixed seed isn't reproducible on CPU, so a refit-and-compare test
    can't be used)."""
    from fit_data import perturb_holdout

    stats = []
    for name, perturb in (("a", False), ("b", True)):
        (tmp_path / name).mkdir()
        config = tiny_config(tmp_path / name)
        if perturb:
            start = config["holdout"]["dates"][0][0]
            assert perturb_holdout(tmp_path / name / "weekly.csv", start) == 16
        mmm = mx.build_model(config)
        kt = getattr(mmm, "kpi_transformer", None) or mmm.model_context.kpi_transformer
        stats.append((float(kt.population_scaled_mean), float(kt.population_scaled_stdev)))
    (mean_a, sd_a), (mean_b, sd_b) = stats
    assert mean_b == pytest.approx(mean_a, rel=1e-9)
    assert sd_b == pytest.approx(sd_a, rel=1e-9)
