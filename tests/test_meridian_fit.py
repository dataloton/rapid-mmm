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

from rapid_mmm import meridian_export as mx  # noqa: E402
from rapid_mmm.results import MMMResults  # noqa: E402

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
    _, export, out = fitted
    r = MMMResults.load(out)
    assert export["model_info"]["regions"] == ["east", "west"]      # the model's own (issue 109)
    assert r.list_channels() == sorted(CHANNELS)
    assert r.n_draws == 40


def test_a_fit_with_target_accept_samples(tmp_path):
    """The real sampler takes the setting: on the JAX backend a plain dict
    stopped the fit ("Non-hashable static arguments are not supported")."""
    config = tiny_config(tmp_path)
    config["sampling"] = {**config["sampling"], "n_chains": 1, "n_adapt": 30, "n_burnin": 10, "n_keep": 10,
                          "target_accept": 0.95}
    posterior = mx.fit(config).inference_data.posterior
    assert (posterior.sizes["chain"], posterior.sizes["draw"]) == (1, 10)


def test_health_is_exported_with_holdout(fitted):
    _, export, out = fitted
    health = export["model_info"]["health"]
    assert "notes" not in health, health.get("notes")
    assert health["status"] in {"PASS", "REVIEW", "FAIL"}
    assert health["max_r_hat"] > 0
    # Divergences from the posterior's sample stats, for the shared rule.
    assert isinstance(health["divergences"], int) and health["draws"] > 0, health
    assert any(c["name"] == "Divergences" for c in MMMResults.load(out).model_health()["checks"])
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


def test_prior_roi_carries_1000_prior_draws_and_the_posteriors(fitted):
    """Phase 3 round 2 R4: 1,000 prior ROI draws, no refit, and up to 1,000
    posterior ROI draws (the tiny fit has 2 chains x 60 = 120, so all of
    them), with each channel's roi_m prior. The export keeps its 40 draws."""
    _, export, _ = fitted
    info = export["model_info"]
    block = info["prior_roi"]
    assert info["notes"]["posterior_draws_exported"] == 40
    assert block["draws"] == mx.CONTRACTION_DRAWS == 1000
    assert block["roi_definition"] == "switch_off"
    assert set(block["channels"]) == set(CHANNELS)
    for c, draws in block["channels"].items():
        assert len(draws) == 1000 and all(math.isfinite(x) and x > 0 for x in draws), c
    assert block["posterior_draws"] == 120 and block["posterior_method"]
    for c, draws in block["posterior"].items():
        assert len(draws) == 120 and all(math.isfinite(x) for x in draws), c
    assert set(block["roi_prior"]) == set(CHANNELS), block.get("roi_prior_note")
    # The tiny fit calibrates search with a lift test, which Meridian turns into
    # a Gamma prior: its family is recorded, the others are LogNormal with a sigma.
    assert block["roi_prior"]["search"] == {"distribution": "Gamma"}
    assert all(p["distribution"] == "LogNormal" and p["sigma"] > 0
               for c, p in block["roi_prior"].items() if c != "search")


def test_prior_roi_follows_roi_m_and_puts_the_fits_prior_back(fitted):
    """Meridian's ROI is roi_m, so the prior ROI draws follow its LogNormal;
    sampling them leaves the fit's own prior group as it was."""
    mmm, _, _ = fitted
    before = mmm.inference_data.prior.sizes["draw"]        # the fit's n_prior
    block = mx.prior_roi(mmm, 400, seed=5)
    assert mmm.inference_data.prior.sizes["draw"] == before
    for c, p in block["roi_prior"].items():
        if p["distribution"] != "LogNormal":
            continue
        logs = np.log(block["channels"][c])
        assert np.median(logs) == pytest.approx(p["mu"], abs=0.2), c
        assert np.std(logs) == pytest.approx(p["sigma"], rel=0.15), c


def test_holdout_predictions(fitted):
    """holdout_predictions.csv (from Analyzer.expected_vs_actual_data, the Test
    set): the 8 held-out weeks, national actual equal to the data, and holdout
    error close to the exported metrics (Meridian's predictive_accuracy
    computes those itself, so they may differ slightly)."""
    from rapid_mmm.export_common import fit_stats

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


NEW_HEALTH_FIELDS = {"divergences", "draws", "divergence_field"}
NEW_INFO_FIELDS = {"spend_range", "spend_range_geo", "spend_range_weeks", "carryover",
                   "period_weeks", "prior_roi"}
NEW_NOTES = {"exported_draw_indices"}


def test_reexport_from_saved_model_matches_the_original(fitted, tmp_path, monkeypatch):
    """Re-exporting a saved model.binpb (no refit) gives the same ROI, mROI,
    intervals and draws as the original export, keeps its calibration
    record, registry stamp and fingerprint, and only adds the new fields."""
    import json
    import shutil

    from rapid_mmm.export_common import stamp_fingerprint

    monkeypatch.setenv("MMM_RUNS", "off")
    mmm, _, out = fitted
    config = tiny_config(out.parent)            # rewrites the same seeded CSV
    cfg_path = tmp_path / "config.json"
    cfg_path.write_text(json.dumps(config), encoding="utf-8")

    # The original export as a pre-update fit left it: registry stamp and
    # fingerprint, no divergence count, no spend range.
    orig = tmp_path / "orig"
    shutil.copytree(out, orig)
    stamp_fingerprint(orig, config["csv_path"])
    info_path = orig / "model_info.json"
    info = json.loads(info_path.read_text(encoding="utf-8"))
    info["calibration_experiments"] = [{"id": "c-search-1", "revision": 2}]
    info["health"] = {k: v for k, v in info["health"].items() if k not in NEW_HEALTH_FIELDS}
    for k in NEW_INFO_FIELDS:
        info.pop(k, None)
    info["notes"] = {k: v for k, v in info["notes"].items() if k not in NEW_NOTES}
    info_path.write_text(json.dumps(info, indent=2) + "\n", encoding="utf-8")

    model_dir = tmp_path / "model"
    model_dir.mkdir()
    saved = mx.save_model(mmm, model_dir)
    re = tmp_path / "re"
    shutil.copytree(orig, re)
    mx.main_export(["--model", str(saved), "--out", str(re), "--config", str(cfg_path),
                    "--draws", "40", "--currency", "USD", "--model-name", "tiny-test-fit"])

    # ROI, mROI, curves and the draws behind every interval: identical files.
    for name in sorted(p.name for p in orig.glob("*.csv")):
        assert (re / name).read_text(encoding="utf-8") == \
            (orig / name).read_text(encoding="utf-8"), name

    a = json.loads(info_path.read_text(encoding="utf-8"))
    b = json.loads((re / "model_info.json").read_text(encoding="utf-8"))
    assert b["calibration"] == a["calibration"] and b["calibration"]["channels"]
    assert b["calibration_experiments"] == a["calibration_experiments"]
    assert b["data_fingerprint"] == a["data_fingerprint"]
    # Only the new fields are added; nothing else changes.
    assert set(b) - set(a) == NEW_INFO_FIELDS
    assert set(b["notes"]) - set(a["notes"]) == NEW_NOTES
    b_notes = {k: v for k, v in b["notes"].items() if k not in NEW_NOTES}
    assert {k: v for k, v in b.items() if k not in NEW_INFO_FIELDS | {"health", "notes"}} == \
        {k: v for k, v in a.items() if k not in ("health", "notes")}
    assert b_notes == a["notes"]
    # Adstock: alpha_m on the curve draws' indices, max_lag + 1 weights.
    tv = b["carryover"][next(iter(b["carryover"]))]
    assert tv["convention"] == "meridian" and len(tv["draws"]) == 40
    assert tv["n_lags"] == tv["engine_lag_setting"]["max_lag"] + 1
    assert b["period_weeks"] == len(mmm.input_data.kpi.coords["time"])
    assert set(b["health"]) - set(a["health"]) == NEW_HEALTH_FIELDS
    assert {k: v for k, v in b["health"].items() if k not in NEW_HEALTH_FIELDS} == a["health"]
    assert isinstance(b["health"]["divergences"], int)

    ra, rb = MMMResults.load(orig), MMMResults.load(re)
    for ch in ("tv", "search", "social"):
        x, y = ra.channel_roi(ch), rb.channel_roi(ch)
        assert (y["roi"], y["roi_ci"], y["mroi"], y["mroi_ci"]) == \
            (x["roi"], x["roi_ci"], x["mroi"], x["mroi_ci"]), ch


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
