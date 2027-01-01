"""End-to-end test with a real (tiny) PyMC-Marketing fit.

Skipped unless PyMC-Marketing is installed (pip install -e ".[pymc,dev]").
It generates synthetic weekly data for two geos, fits with an 8-week holdout
and one lift test using very short chains, exports, and reads the export
back through the server's logic. The fit is far too short to be a good
model; the point is that every piece runs and agrees.

    pytest -m pymc
"""


import pytest

pytest.importorskip("pymc_marketing")
np = pytest.importorskip("numpy")

from rapid_mmm import pymc_export as px  # noqa: E402
from rapid_mmm.export_common import write_export  # noqa: E402
from rapid_mmm.results import MMMResults  # noqa: E402

from fit_data import CHANNELS, config_for, perturb_holdout, write_weekly_csv  # noqa: E402

pytestmark = pytest.mark.pymc


def run_tiny_fit(tmp):
    """Fit, export and write to tmp/export. Returns (mmm, export, out_dir)."""
    start = write_weekly_csv(tmp / "weekly.csv")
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
    assert export["model_info"]["regions"] == ["east", "west"]      # the model's own (issue 109)


def test_the_prior_returns_add_up_to_what_media_brings(fitted):
    """The check on starting assumptions adds up each channel's return times
    its spend (issue 171): on the same prior draws, that is the model's own
    total for media. With a log link it isn't, so the export says which."""
    import pymc as pm

    mmm, export, _ = fitted
    names = [n for n in mmm.idata.posterior.data_vars if n in mmm.model.named_vars]
    with mmm.model:
        prior = pm.sample_prior_predictive(draws=30, var_names=names, random_seed=0).prior.to_dataset()
        total = pm.compute_deterministics(prior, var_names=["total_media_contribution_original_scale"],
                                          merge_dataset=False, progressbar=False)
    own = total["total_media_contribution_original_scale"].stack(sample=("chain", "draw"))
    own = own.sum([d for d in own.dims if d != "sample"]).values
    block, spend = px.prior_roi(mmm, 30, 0), mmm.idata["fit_data"].to_dataset()
    added = sum(np.asarray(draws) * float(spend[c].sum()) for c, draws in block["channels"].items())
    assert added == pytest.approx(own, rel=1e-6)
    assert "link" not in block and "link" not in export["model_info"]["prior_roi"]


def test_a_log_link_is_recorded_with_the_prior_returns(fitted, monkeypatch):
    mmm, _, _ = fitted
    monkeypatch.setattr(px, "_roi_on", lambda mmm, group, channels: {c: [1.0] for c in channels})
    monkeypatch.setattr(mmm, "link", type(mmm.link)("log"))
    assert px.prior_roi(mmm, 5)["link"] == "log"


def test_a_saved_model_knows_its_own_config(tmp_path):
    """Fitted, saved and loaded again: a changed setting is noticed, so that
    the model is checked on the priors it was fitted with (issue 171)."""
    start = write_weekly_csv(tmp_path / "weekly.csv")
    config = config_for(tmp_path / "weekly.csv", start)
    for key in ("holdout", "calibration"):
        config.pop(key)
    config["model_spec"] = {**config["model_spec"], "geo_pooling": {"sd": 0.2}, "effect_prior": "roi"}
    mmm = px.load_model(px.save_model(px.fit(config), tmp_path))
    assert px._config_kind(mmm) and px.ATTR_SAMPLER in mmm.idata.attrs
    assert px._is_its_config(mmm, config)
    for change in ({"effect_prior": "default"}, {"roi_prior_sigma": 0.5}, {"geo_pooling": {"sd": 0.5}}, {"l_max": 3}):
        assert not px._is_its_config(mmm, {**config, "model_spec": {**config["model_spec"], **change}}), change
    at_the_fit = px.prior_check_report(config)
    assert px.prior_check_report(config, mmm) == at_the_fit        # the same file, digit for digit
    perturb_holdout(tmp_path / "weekly.csv", "2025-01-06")         # every week's revenue, in the file alone
    assert px._is_its_config(mmm, config) and px.prior_check_report(config, mmm) == at_the_fit
    tops = [r["gate"]["media_share"]["ci"][1] for r in (px.prior_check_report(config), at_the_fit)]
    assert tops[0] < 0.9 * tops[1]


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
    # v0.12: the exporter computes bulk ESS, so its check runs on a real fit.
    assert [c["name"] for c in h["checks"]] == ["Convergence", "Divergences", "Effective sample size",
                                                "Goodness of fit"]
    assert health["min_ess_bulk"] > 0 and health["min_ess_parameter"]
    assert all(c.get("assessed", True) for c in h["checks"])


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


def test_holdout_predictions_match_the_holdout_metrics(fitted):
    """holdout_predictions.csv: the 8 held-out weeks, national actual equal to
    the data, and R², MAPE and wMAPE recomputed from it equal to the export's."""
    import csv as _csv

    from rapid_mmm.export_common import fit_stats

    _, export, out = fitted
    with (out / "holdout_predictions.csv").open(newline="", encoding="utf-8") as f:
        rows = list(_csv.DictReader(f))
    assert [r["date"] for r in rows][-1] == "2025-12-29" and len(rows) == 8
    with (out.parent / "weekly.csv").open(newline="", encoding="utf-8") as f:
        raw = list(_csv.DictReader(f))
    for r in rows:
        assert float(r["actual"]) == pytest.approx(
            sum(float(x["revenue"]) for x in raw if x["week"] == r["date"]), rel=1e-6)
    got = fit_stats([float(r["actual"]) for r in rows], [float(r["predicted"]) for r in rows])
    want = export["model_info"]["health"]["fit"]["national"]["test"]
    for k in ("r_squared", "mape", "wmape"):
        assert got[k] == pytest.approx(want[k], rel=1e-6), k


@pytest.mark.parametrize("pooling", [None, {"sd": 0.2}], ids=["unpooled", "geo-pooled"])
def test_no_holdout_leakage(tmp_path, pooling):
    """Changing the held-out weeks' outcomes must not change the predictions
    for them: the holdout model is fitted on the training weeks only, and
    PyMC-Marketing takes its scales from the data it is fitted on. Same seed,
    one core, seeded predictions: the two must match, not just be close.
    The geo-pooled path scales by each geo's maximum; the perturbation
    (x1.5 + 25,000) lifts every held-out week above it, so a leak through
    the per-geo scales would show."""
    import json as _json


    preds = []
    for name, perturb in (("a", False), ("b", True)):
        folder = tmp_path / name
        folder.mkdir()
        start = write_weekly_csv(folder / "weekly.csv")
        config = config_for(folder / "weekly.csv", start)
        if pooling is not None:
            config["model_spec"]["geo_pooling"] = pooling
        if perturb:
            assert perturb_holdout(folder / "weekly.csv", config["holdout"]["dates"][0][0]) == 16
        hold = _json.loads(px.fit(config).idata.attrs[px.ATTR_HOLDOUT])
        preds.append(hold["predictions"])
    a, b = preds
    assert [r["date"] for r in a] == [r["date"] for r in b]
    assert all(rb["actual"] > ra["actual"] for ra, rb in zip(a, b))   # the change took
    for ra, rb in zip(a, b):
        assert rb["predicted"] == pytest.approx(ra["predicted"], rel=1e-9), ra["date"]
        # v0.12: the 90% predictive interval stays out of the holdout's reach too.
        for k in ("lower_90", "upper_90"):
            assert rb[k] == pytest.approx(ra[k], rel=1e-9), (ra["date"], k)


def test_holdout_interval_is_written_and_holds_the_prediction(fitted):
    """v0.12: each held-out week's 90% posterior predictive interval is in
    holdout_predictions.csv, around the point prediction."""
    import csv as _csv

    _, _, out = fitted
    with (out / "holdout_predictions.csv").open(newline="", encoding="utf-8") as f:
        rows = list(_csv.DictReader(f))
    assert len(rows) == 8
    for r in rows:
        assert float(r["lower_90"]) < float(r["predicted"]) < float(r["upper_90"]), r
    r = MMMResults.load(out)
    from rapid_mmm import grading
    c = grading.predictive_check(r)
    assert c["level"] in ("pass", "fail") and c["coverage"]["weeks"] == 8, c   # 8 weeks: at the floor


def test_roas_calibration_reaches_the_model_and_the_export(tmp_path):
    """A registry test in ROAS mode goes through add_cost_per_target_calibration."""
    start = write_weekly_csv(tmp_path / "weekly.csv")
    config = config_for(tmp_path / "weekly.csv", start)
    config.pop("holdout")
    config.pop("calibration")
    config["roas_calibration"] = [
        {"channel": "search", "geo": g, "roas": 2.4, "sigma": 0.4, "experiment": "t1",
         "revision": 1} for g in ("east", "west")]
    mmm = px.fit(config)
    assert any(name.startswith("cpt_calibration") for name in mmm.model.named_vars)
    cal = px.extract(mmm, n_draws=20, currency="USD", model_name="roas")["model_info"]["calibration"]
    rows = cal["roas"]["channels"]["search"]
    assert [r["experiment"] for r in rows] == ["t1", "t1"]
    assert "add_cost_per_target_calibration" in cal["roas"]["method"]


def test_geo_pooling_scales_each_geo_by_its_training_maximum(tmp_path):
    """With geo_pooling, spend and outcome are scaled per geo by the maximum
    over the weeks the fit sees: the holdout model's scales come from the
    training weeks only; the shapes are shared and the coefficients pooled."""
    import json as _json

    import pandas as pd

    start = write_weekly_csv(tmp_path / "weekly.csv")
    config = config_for(tmp_path / "weekly.csv", start)
    config["model_spec"]["geo_pooling"] = {"sd": 0.2}
    df, channels = px._read_frame(config)
    hold = config["holdout"]["dates"][0][0]
    train = df[df["week"] < pd.Timestamp(hold)]
    m = px._build(config, channels)
    m.build_model(train.drop(columns=["revenue"]), train["revenue"])
    scales = m.get_scales_as_xarray()
    want = train.groupby("region")["revenue"].max()
    got = scales["target_scale"].to_series()
    assert got.to_dict() == pytest.approx(want.to_dict())
    dims = m.model.named_vars_to_dims
    assert dims["saturation_lam"] == ("channel",) and dims["adstock_alpha"] == ("channel",)
    assert dims["saturation_beta"] == ("region", "channel")
    assert "saturation_beta_raw_sigma" in m.model.named_vars
    with pytest.raises(ValueError, match="geo_column"):
        px._build({**config, "geo_column": None}, channels)
