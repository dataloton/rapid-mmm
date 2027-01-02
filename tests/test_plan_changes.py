"""The v0.9.1 fitting plans' code changes (docs/fitting_plans/business_d.md
points 1, 3, 4, 8 and the gates; business_e.md): anomaly masking, the
ROI-scaled effect prior, PyMC-Marketing's control scaling, hb's smooth
baseline, the prior predictive gate, per-channel adstock priors and the
combined TV + online video view.

No posterior sampling except the one tiny PyMC-Marketing leakage pair at
the end. Each test was made to fail once by breaking the code it covers
(recorded in STATUS.md)."""

from __future__ import annotations

import csv
import importlib.util
import json
import math
from pathlib import Path

import pytest

from rapid_mmm import priors
from rapid_mmm.export_common import anomaly_geo_weeks

ROOT = Path(__file__).resolve().parents[1]
BD = ROOT / "data" / "business_d"
HAS_PYMC = importlib.util.find_spec("pymc") is not None
HAS_PMM = importlib.util.find_spec("pymc_marketing") is not None
needs_pymc = pytest.mark.skipif(not HAS_PYMC, reason="needs PyMC")
needs_pmm = pytest.mark.skipif(not HAS_PMM, reason="needs pymc-marketing")

PLAN_ADSTOCK = {"tv": [5.42, 4.31], "audio": [4.78, 15.56], "olv": [1.0, 8.4],
                "search": [1.0, 8.4], "social": [1.0, 8.4], "display": [1.0, 8.4],
                "influencer": [1.0, 8.4]}


def bd_hb_config(**spec):
    cfg = json.loads((BD / "configs" / "hb.json").read_text(encoding="utf-8"))
    cfg["model_spec"].update(spec)
    return cfg


def bd_hb_data(cfg):
    from rapid_mmm import hb_export as hb
    s = hb.parse_hb_config(cfg, BD / "configs")
    return hb.prepare(s, hb.read_panel(s))


# ------------------------------------------------------------ 1. anomalies

def test_anomaly_lists_come_from_the_rule_output():
    """Low events leave the likelihood, high events get an indicator: business
    D's rule found 3 low weeks in on_southwest and 1 high week in ab_calgary."""
    got = anomaly_geo_weeks(BD / "anomaly_check.json")
    assert got["exclude_geo_weeks"] == [["on_southwest", "2024-09-02"], ["on_southwest", "2024-09-09"],
                                        ["on_southwest", "2024-09-16"]]
    assert got["event_geo_weeks"] == [["ab_calgary", "2025-07-07"]]


@needs_pymc
def test_hb_masks_excluded_geo_weeks_and_adds_event_indicators():
    """Excluded geo-weeks leave the likelihood (and only those); they stay in
    the data. Each event geo-week has its own one-hot indicator in the model."""
    from rapid_mmm import hb_export as hb
    cfg = bd_hb_config()
    cfg.update(anomaly_geo_weeks(BD / "anomaly_check.json"))
    data = bd_hb_data(cfg)
    G, T = data["y"].shape
    assert int(data["obs_mask"].sum()) == G * T - 3
    gi, ti = data["geos"].index("on_southwest"), data["dates"].index("2024-09-09")
    assert not data["obs_mask"][gi, ti] and data["y"][gi, ti] > 0
    assert data["event_x"].shape == (1, G, T) and data["event_x"].sum() == 1
    assert data["event_x"][0, data["geos"].index("ab_calgary"), data["dates"].index("2025-07-07")] == 1
    model = hb.build_model(data)
    obs = model.rvs_to_values[model["obs"]]
    assert obs.data.shape == (G * T - 3,)
    assert "event" in model.named_vars
    with pytest.raises(ValueError, match="not in the data"):
        bd_hb_data({**cfg, "exclude_geo_weeks": [["nowhere", "2024-09-02"]]})


def test_pymc_adds_one_indicator_per_listed_geo_week():
    pd = pytest.importorskip("pandas")
    from rapid_mmm import pymc_export as px
    df = pd.DataFrame({"date": pd.to_datetime(["2024-09-02", "2024-09-02", "2024-09-09"]),
                       "geo": ["a", "b", "a"], "y": [1.0, 2.0, 3.0]})
    cfg = {"date_column": "date", "geo_column": "geo",
           "exclude_geo_weeks": [["a", "2024-09-09"]], "event_geo_weeks": [["b", "2024-09-02"]]}
    out, names = px.add_geo_week_indicators(df, cfg)
    assert names == ["anomaly_a_20240909", "anomaly_b_20240902"]
    assert out[names[0]].tolist() == [0, 0, 1] and out[names[1]].tolist() == [0, 1, 0]
    with pytest.raises(ValueError, match="matches 0 rows"):
        px.add_geo_week_indicators(df, {**cfg, "event_geo_weeks": [["b", "2024-09-09"]]})


# ------------------------------------------------- 3. ROI-scaled effect prior

@needs_pymc
def test_hb_roi_prior_implies_meridians_default_roi_at_reference_spend():
    """hb's conversion is exact at reference spend before geo offsets: each
    channel's implied national ROI prior has median about 1.22 and 90%
    about 0.28-5.4 (LogNormal(0.2, 0.9)); geo offsets widen it slightly."""
    data = bd_hb_data(bd_hb_config(effect_prior="roi"))
    rep = priors.hb_prior_check(data, n=3000, seed=3)
    target = rep["implied_roi_prior"]["target"]
    assert target["median"] == pytest.approx(math.exp(0.2), rel=0.02)
    for c, r in rep["implied_roi_prior"]["by_channel"].items():
        assert r["median"] == pytest.approx(target["median"], rel=0.12), c
        assert r["ci"][0] == pytest.approx(target["ci"][0], rel=0.25), c
        assert r["ci"][1] == pytest.approx(target["ci"][1], rel=0.25), c


@needs_pymc
def test_hb_prior_check_matches_hbs_own_prior_with_creatives():
    """The numpy prior check reproduces hb's own prior where spend is split by
    creative: media's share of revenue, and how far each creative's weight
    can be from its channel's average, from pm.draw of the model itself."""
    import numpy as np
    import pymc as pm
    from rapid_mmm import hb_export as hb

    cfg = json.loads((ROOT / "data" / "hb" / "hb_config.json").read_text(encoding="utf-8"))
    cfg["model_spec"]["effect_prior"] = "roi"
    spec = hb.parse_hb_config(cfg, ROOT / "data" / "hb")
    data = hb.prepare(spec, hb.read_panel(spec))
    model = hb.build_model(data)
    names = ["alpha", "lam", "beta", "creative_weight"]
    drawn = dict(zip(names, pm.draw([model[v] for v in names], draws=1500, random_seed=7)))
    own = []
    for i in range(1500):
        q = {v: drawn[v][i] for v in names[:3]} | {"gamma": np.zeros(1)}
        _, effects, _ = hb.media_terms(np, data, q, drawn["creative_weight"][i])
        own.append((effects[:, :, data["train"]] * data["ymean"][None, :, None]).sum() / data["y"][:, data["train"]].sum())
    share = priors.hb_prior_check(data, n=1500, seed=1)["gate"]["media_share"]
    assert np.quantile(own, [0.05, 0.5, 0.95]) == pytest.approx([share["ci"][0], share["median"], share["ci"][1]], rel=0.12)
    weight = priors.hb_prior_draws(data, 1500, 1)["creative_weight"]
    assert np.log(weight).std(axis=0) == pytest.approx(np.log(drawn["creative_weight"]).std(axis=0), rel=0.12)


@needs_pmm
def test_pymc_prior_check_matches_pymc_marketings_own_prior():
    """The numpy prior check reproduces PyMC-Marketing's own prior: media's
    share of revenue from pm.draw of channel_contribution, on business D with
    the ROI-scaled prior, matches the check's quantiles. This also shows the
    ROI-scaled mu reaches the model."""
    import warnings

    import numpy as np
    import pymc as pm
    from rapid_mmm import pymc_export as px
    warnings.filterwarnings("ignore")
    cfg = json.loads((BD / "configs" / "pymc.json").read_text(encoding="utf-8"))
    cfg["model_spec"].update(effect_prior="roi", control_scaling="standardise",
                             geo_pooling={"sd": 0.2}, adstock_prior=PLAN_ADSTOCK)
    df, ch = px._read_frame(cfg)
    f = px.apply_control_scaling(df, px.control_scaling(df, cfg["control_columns"]))
    m = px._build(cfg, ch, f)
    m.build_model(f.drop(columns=["revenue"]), f["revenue"])
    geos = list(m.model.coords["geo"])
    ymax = m.get_scales_as_xarray()["target_scale"].sel(geo=geos).values
    d = pm.draw(m.model["channel_contribution"], draws=600, random_seed=7)
    own = (d * ymax[None, None, :, None]).sum(axis=(1, 2, 3)) / df["revenue"].sum()
    rep = px.pymc_prior_check_for(df, cfg, ch, n=600)
    s = rep["gate"]["media_share"]
    assert float(np.median(own)) == pytest.approx(s["median"], rel=0.10)
    assert float(np.quantile(own, 0.05)) == pytest.approx(s["ci"][0], rel=0.15)
    assert float(np.quantile(own, 0.95)) == pytest.approx(s["ci"][1], rel=0.15)
    # The conversion goes through lam's prior median, so it is approximate:
    # reported per channel (R23 c3); here within 25% of the target's median.
    for c, r in rep["implied_roi_prior"]["by_channel"].items():
        assert abs(r["median_vs_target"]) < 0.25, c


@needs_pmm
def test_pymc_roi_prior_replaces_the_default_mu():
    import warnings
    from rapid_mmm import pymc_export as px
    warnings.filterwarnings("ignore")
    cfg = json.loads((BD / "configs" / "pymc.json").read_text(encoding="utf-8"))
    cfg["model_spec"].update(effect_prior="roi", geo_pooling={"sd": 0.2})
    df, ch = px._read_frame(cfg)
    m = px._build(cfg, ch, df)
    mu = m.saturation.function_priors["beta"].parameters["mu"]
    assert mu.parameters["sigma"] == pytest.approx(priors.ROI_PRIOR[1])
    assert all(v < -1 for v in mu.parameters["mu"])        # far from the default 0
    with pytest.raises(ValueError, match="needs geo_pooling"):
        px._build({**cfg, "model_spec": {**cfg["model_spec"], "geo_pooling": None}}, ch, df)


# -------------------------------------------- PyMC-Marketing control scaling

@needs_pmm
def test_pymc_controls_standardised_with_one_national_coefficient():
    import warnings
    from rapid_mmm import pymc_export as px
    warnings.filterwarnings("ignore")
    cfg = json.loads((BD / "configs" / "pymc.json").read_text(encoding="utf-8"))
    cfg["model_spec"].update(control_scaling="standardise", geo_pooling={"sd": 0.2})
    df, ch = px._read_frame(cfg)
    sc = px.control_scaling(df, cfg["control_columns"])
    f = px.apply_control_scaling(df, sc)
    for c in cfg["control_columns"]:
        assert f[c].mean() == pytest.approx(0, abs=1e-9) and f[c].std(ddof=0) == pytest.approx(1)
    assert sc["distribution_acv"][0] > 50          # raw ACV, as in the diagnosis
    m = px._build(cfg, ch, f)
    m.build_model(f.drop(columns=["revenue"]), f["revenue"])
    assert m.model.named_vars_to_dims["gamma_control"] == ("control",)
    prior = m.model_config["gamma_control"]
    assert prior.parameters["sigma"] == pytest.approx(px.CONTROL_PRIOR_SD)


# ----------------------------------------------------- 4. hb smooth baseline

def test_spline_knots_match_meridians_positions():
    """13 knots over 156 weeks, both end weeks included (12.9 weeks apart, as
    Meridian 2.2.2 places them); a clamped cubic basis partitions unity."""
    np = pytest.importorskip("numpy")
    from rapid_mmm.hb_export import spline_basis
    B, k = spline_basis(156, 13)
    assert B.shape == (156, 15)
    assert np.allclose(k, np.linspace(0, 155, 13)) and k[1] - k[0] == pytest.approx(155 / 12)
    assert np.allclose(B.sum(axis=1), 1.0) and (B >= -1e-12).all()
    assert B[0, 0] == pytest.approx(1) and B[-1, -1] == pytest.approx(1)


@needs_pymc
def test_hb_spline_baseline_enters_the_model_and_the_prediction():
    np = pytest.importorskip("numpy")
    from rapid_mmm import hb_export as hb
    data = bd_hb_data(bd_hb_config(baseline={"type": "spline", "knots": 13, "step_sd": 0.05}))
    model = hb.build_model(data)
    step = model["spline_step"]
    assert model.named_vars_to_dims["spline_step"] == ("spline_increment",)
    assert len(model.coords["spline_increment"]) == 14
    assert np.allclose(np.asarray(step.owner.inputs[-1].eval()), 0.05)
    C, G = len(data["channels"]), len(data["geos"])
    p = {"intercept": np.ones(G), "trend": np.zeros(G), "alpha": np.full(C, 0.3),
         "lam": np.ones(C), "beta": np.zeros((G, C)), "x_half": np.ones(C)}
    coef = np.linspace(0, 0.1, 15)
    a = hb._predict(np, data, p)
    b = hb._predict(np, data, {**p, "spline_coef": coef})
    assert np.allclose(b - a, (data["spline_basis"] @ coef)[None, :] * data["ymean"][:, None])
    assert hb.parse_hb_config(bd_hb_config(), BD / "configs")["model_spec"]["baseline"] == {"type": "linear"}


# ----------------------------------------------------- prior predictive gate

@needs_pymc
def test_gate_fails_the_old_prior_and_passes_the_roi_prior_on_business_d():
    """Gate fixed before any plan refit: media's prior share of revenue, 90%
    inside 1-30%. hb's v0.9 prior (HalfNormal(0.25) at reference) puts it
    near or above all of revenue; the ROI-scaled prior keeps it inside."""
    old = priors.hb_prior_check(bd_hb_data(bd_hb_config()), n=400, seed=1)
    new = priors.hb_prior_check(bd_hb_data(bd_hb_config(effect_prior="roi")), n=400, seed=1)
    assert not old["gate"]["passed"] and old["gate"]["media_share"]["ci"][1] > 0.3
    assert new["gate"]["passed"]
    with pytest.raises(priors.PriorGateFailed, match="not adjusted"):
        priors.enforce(old)
    priors.enforce(new)


def test_prior_messages_name_the_setting_an_example_and_the_docs():
    """Approved 2026-12-13: each prior-setting message names the exact config
    setting, gives a valid example value and links to the page that explains
    the options, and that page has the section."""
    from rapid_mmm import hb_export as hb
    failed = {"gate": {"passed": False, "media_share": {"ci": [0.4, 1.2]}}}
    with pytest.raises(priors.PriorGateFailed) as gate:
        priors.enforce(failed)
    with pytest.raises(ValueError) as unsupported:
        priors.hb_prior_draws({"channels": ["tv"], "geos": ["g"], "adstock_prior": (1, 1),
                               "saturation": "hill", "saturation_prior": "lam"}, n=2, seed=0)
    with pytest.raises(ValueError) as roi:
        hb._effect_prior({"effect_prior": "roi", "saturation_prior": "lam"}, "logistic")
    checks = [(gate, ['"model_spec": {"effect_prior": "roi"}', '"default"']),
              (unsupported, ['"saturation": "logistic"', '"saturation_prior": "half_saturation"',
                             '"prior_gate": false']),
              (roi, ['"saturation_prior": "half_saturation"', '"effect_prior": "default"'])]
    for caught, needles in checks:
        text = str(caught.value)
        for needle in needles + [priors.PRIORS_DOCS, "What to do:"]:
            assert needle in text, (needle, text)
    anchor = priors.PRIORS_DOCS.split("#")[1]
    page = (Path(__file__).resolve().parents[1] / "docs" / "engines.md").read_text(encoding="utf-8")
    assert "#### Priors and the prior check" in page and anchor == "priors-and-the-prior-check"


@needs_pymc
def test_hb_fit_stops_at_the_gate_before_sampling(tmp_path):
    from rapid_mmm import hb_export as hb
    cfg = bd_hb_config()
    cfg["prior_gate"] = True
    # Tiny sampling, so a gate that didn't stop the fit fails this test quickly.
    cfg["sampling"] = {**cfg["sampling"], "chains": 1, "draws": 5, "tune": 5, "cores": 1}
    with pytest.raises(priors.PriorGateFailed):
        hb.fit(cfg, tmp_path / "model", BD / "configs")
    rep = json.loads((tmp_path / "model" / "prior_check.json").read_text(encoding="utf-8"))
    assert rep["gate"]["passed"] is False
    assert not (tmp_path / "model" / "posterior.npz").exists()


def test_prior_vs_posterior_labels_prior_driven_channels():
    np = pytest.importorskip("numpy")
    rng = np.random.default_rng(0)
    prior = {"a": rng.lognormal(0.2, 0.9, 4000), "b": rng.lognormal(0.2, 0.9, 4000)}
    post = {"a": rng.lognormal(0.2, 0.9, 4000), "b": rng.lognormal(1.5, 0.1, 4000)}
    t = priors.prior_vs_posterior(prior, post)
    assert t["a"]["prior_driven"] and not t["b"]["prior_driven"]


# ------------------------------------------------ 8A. adstock priors by type

def test_carryover_betas_put_5_and_95_percent_at_robyns_bounds():
    stats = pytest.importorskip("scipy.stats")
    for k, (a, b) in priors.CARRYOVER_BETA.items():
        lo, hi = priors.ROBYN_THETA_BOUNDS[k]
        q5, q95 = stats.beta.ppf([0.05, 0.95], a, b)
        if lo > 0:
            assert q5 == pytest.approx(lo, abs=0.005), k
        assert q95 == pytest.approx(hi, abs=0.005), k


def test_adstock_prior_order_defaults_and_errors():
    a, b = priors.adstock_prior({"tv": [5.42, 4.31]}, ["olv", "tv"], (2.0, 2.0))
    assert (a, b) == ([2.0, 5.42], [2.0, 4.31])
    with pytest.raises(ValueError, match="unknown channels"):
        priors.adstock_prior({"radio": [1, 2]}, ["tv"], (2.0, 2.0))
    with pytest.raises(ValueError, match="a, b > 0"):
        priors.adstock_prior({"tv": [0, 2]}, ["tv"], (2.0, 2.0))


@needs_pymc
def test_hb_alpha_prior_is_per_channel():
    from rapid_mmm import hb_export as hb
    data = bd_hb_data(bd_hb_config(adstock_prior=PLAN_ADSTOCK))
    model = hb.build_model(data)
    a_in, b_in = model["alpha"].owner.inputs[-2:]
    want = [PLAN_ADSTOCK[c] for c in data["channels"]]
    assert list(a_in.eval()) == pytest.approx([w[0] for w in want])
    assert list(b_in.eval()) == pytest.approx([w[1] for w in want])


@needs_pmm
def test_pymc_alpha_prior_is_per_channel():
    import warnings
    from rapid_mmm import pymc_export as px
    warnings.filterwarnings("ignore")
    cfg = json.loads((BD / "configs" / "pymc.json").read_text(encoding="utf-8"))
    for pooling in (None, {"sd": 0.2}):
        cfg["model_spec"].update(adstock_prior=PLAN_ADSTOCK, geo_pooling=pooling)
        df, ch = px._read_frame(cfg)
        m = px._build(cfg, ch, df)
        p = m.adstock.function_priors["alpha"]
        assert p.distribution == "Beta" and p.dims == ("channel",)
        assert list(p.parameters["alpha"]) == [PLAN_ADSTOCK[c][0] for c in ch]
        assert list(p.parameters["beta"]) == [PLAN_ADSTOCK[c][1] for c in ch]


def test_meridian_alpha_prior_follows_its_channel_order():
    from rapid_mmm.meridian_export import meridian_alpha_prior
    a, b = meridian_alpha_prior(["tv", "olv", "radio"], {"radio": [4.78, 15.56], "tv": [5.42, 4.31]})
    assert a == [5.42, 1.0, 4.78] and b == [4.31, 1.0, 15.56]


# --------------------------------------------------------- C. video view

def _write(path, header, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(header)
        w.writerows(rows)


def test_video_view_sums_own_draws_and_counts_each_synergy_once(tmp_path):
    from rapid_mmm.views import combined_view
    _write(tmp_path / "channel_summary.csv", ["channel", "spend", "incremental_outcome", "roi", "mroi", "geo"],
           [["tv", 100, 0, 0, 0, ""], ["olv", 50, 0, 0, 0, ""], ["search", 20, 0, 0, 0, ""],
            ["tv", 60, 0, 0, 0, "x"]])
    _write(tmp_path / "response_curve_draws.csv", ["channel", "draw", "spend", "incremental_outcome", "geo"],
           [["tv", 0, 100, 80, ""], ["tv", 1, 100, 120, ""], ["tv", 0, 50, 999, ""],
            ["olv", 0, 50, 40, ""], ["olv", 1, 50, 60, ""], ["tv", 0, 60, 999, "x"]])
    _write(tmp_path / "interaction_draws.csv", ["draw", "channel_a", "channel_b", "lift", "geo"],
           [[0, "tv", "olv", 6, ""], [1, "tv", "olv", 9, ""], [0, "tv", "search", 3, ""],
            [1, "tv", "search", 3, ""], [0, "tv", "olv", 100, "x"]])
    v = combined_view(tmp_path, ["tv", "olv"])
    assert v["spend"] == 150 and v["draws"] == 2
    assert v["direct_roi"]["mean"] == pytest.approx(((80 + 40) + (120 + 60)) / 2 / 150)
    assert v["switch_off_roi"]["mean"] == pytest.approx(((120 + 9) + (180 + 12)) / 2 / 150)
    assert v["synergies_included"] == ["tv x olv", "tv x search"]


def test_business_d_video_truth_switches_both_off_together():
    """Direct adds. Switch-off is both off together; business D's brand
    pathway is linear in media (awareness linear in inputs, brand linear in
    awareness), so it equals the two switch-off outcomes summed. Business E's
    log-scale effects don't add (tests/test_business_e.py)."""
    t = json.loads((BD / "truth.json").read_text(encoding="utf-8"))
    v, s = t["views"]["video"], t["roi_split"]
    sp = {c: t["spend_history"][c] for c in ("tv", "olv")}
    assert v["members"] == ["tv", "olv"]
    assert v["spend"] == pytest.approx(sum(sp.values()))
    assert v["direct"] * v["spend"] == pytest.approx(sum(s[c]["direct"] * sp[c] for c in sp), rel=1e-9)
    assert v["switch_off"] * v["spend"] == pytest.approx(
        sum(s[c]["switch_off"] * sp[c] for c in sp), rel=1e-9)
    assert v["switch_off"] > v["direct"] > 0


# ------------------------------- control scaling: no leakage (one tiny fit pair)

@needs_pmm
@pytest.mark.pymc
def test_pymc_control_scaling_uses_training_rows_only(tmp_path):
    """With a holdout, the controls are standardised with the training rows'
    mean and sd: changing the held-out rows' controls must leave the training
    weeks' fit exactly as it was (same seed, one core)."""
    import sys
    sys.path.insert(0, str(Path(__file__).parent))
    from fit_data import config_for, write_weekly_csv
    from rapid_mmm import pymc_export as px

    fits = []
    for name, bump in (("a", False), ("b", True)):
        folder = tmp_path / name
        folder.mkdir()
        start = write_weekly_csv(folder / "weekly.csv")
        config = config_for(folder / "weekly.csv", start)
        config["model_spec"].update(control_scaling="standardise", geo_pooling={"sd": 0.2})
        config.pop("calibration", None)
        if bump:
            hold = config["holdout"]["dates"][0][0]
            with open(folder / "weekly.csv", newline="", encoding="utf-8") as f:
                rows = list(csv.DictReader(f))
            for r in rows:
                if r["week"] >= hold:
                    r["price_index"] = str(float(r["price_index"]) * 3 + 5)
            with open(folder / "weekly.csv", "w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
                w.writeheader()
                w.writerows(rows)
        fits.append(json.loads(px.fit(config).idata.attrs[px.ATTR_HOLDOUT]))
    a, b = fits
    assert a["fit"]["national"]["train"] == pytest.approx(b["fit"]["national"]["train"], rel=1e-9)


# ------------------------------- R23 c2: PyMC-Marketing baseline lengthscale

def test_intercept_lengthscale_prior_starts_at_the_knot_spacing():
    """InverseGamma(mu, sigma) as PyMC parameterises it (alpha = mu^2/sigma^2 + 2,
    beta = mu (alpha - 1)): 5% at 12.9 weeks, 95% at 52 weeks."""
    stats = pytest.importorskip("scipy.stats")
    mu, sd = priors.INTERCEPT_LENGTHSCALE["mu"], priors.INTERCEPT_LENGTHSCALE["sigma"]
    a = mu ** 2 / sd ** 2 + 2
    q5, q95 = stats.invgamma.ppf([0.05, 0.95], a, scale=mu * (a - 1))
    assert q5 == pytest.approx(priors.KNOT_SPACING_WEEKS, abs=0.1)
    assert q95 == pytest.approx(52, abs=0.5)


@needs_pmm
def test_pymc_time_varying_intercept_uses_the_configured_lengthscale():
    """The lengthscale prior in the built model is the configured one, not
    PyMC-Marketing's default (mu 5, sigma 10)."""
    import warnings

    import numpy as np
    from rapid_mmm import pymc_export as px
    warnings.filterwarnings("ignore")
    cfg = json.loads((BD / "configs" / "pymc.json").read_text(encoding="utf-8"))
    cfg["model_spec"].update(geo_pooling={"sd": 0.2}, time_varying_intercept=True,
                             intercept_lengthscale=priors.INTERCEPT_LENGTHSCALE)
    df, ch = px._read_frame(cfg)
    m = px._build(cfg, ch, df)
    m.build_model(df.drop(columns=["revenue"]), df["revenue"])
    ls = m.model["intercept_latent_process_raw_ls"]
    import pymc as pm
    draws = pm.draw(ls, draws=40000, random_seed=2)
    q5 = float(np.quantile(draws, 0.05))
    assert q5 == pytest.approx(priors.KNOT_SPACING_WEEKS, rel=0.05)
    with pytest.raises(ValueError, match="needs time_varying_intercept"):
        bad = json.loads(json.dumps(cfg))
        bad["model_spec"]["time_varying_intercept"] = False
        px._build(bad, ch, df)


# ------------------------------- plan point 3: PyMC-Marketing intercept prior

@needs_pmm
def test_pymc_plan_intercept_prior_is_applied_per_geo():
    """The plan config's intercept prior, Normal(0.5, 0.5) per geo on per-geo
    max-scaled revenue, is the prior on the built model's intercept_baseline,
    not PyMC-Marketing's Normal(0, 2)."""
    import warnings

    import numpy as np
    import pymc as pm
    from rapid_mmm import pymc_export as px
    warnings.filterwarnings("ignore")
    cfg = json.loads((BD / "configs" / "pymc_plan.json").read_text(encoding="utf-8"))
    assert cfg["model_spec"]["intercept_prior"] == {"mu": 0.5, "sigma": 0.5}
    df, ch = px._read_frame(cfg)
    m = px._build(json.loads(json.dumps(cfg)), ch, df)
    m.build_model(df.drop(columns=[cfg["target_column"]]), df[cfg["target_column"]])
    assert m.model.named_vars_to_dims["intercept_baseline"] == ("geo",)
    d = np.asarray(pm.draw(m.model["intercept_baseline"], draws=20000, random_seed=4))
    assert d.shape[1] == df[cfg["geo_column"]].nunique()
    assert d.mean() == pytest.approx(0.5, abs=0.02) and d.std() == pytest.approx(0.5, abs=0.02)
    bad = json.loads(json.dumps(cfg))
    bad["model_spec"]["geo_pooling"] = None
    bad["model_spec"]["effect_prior"] = "default"
    with pytest.raises(ValueError, match="intercept_prior needs geo_pooling"):
        px._build(bad, ch, df)



def test_business_d_point_11c_config_masks_the_rules_weeks_and_drops_the_indicators():
    """meridian_plan_11c.json is the plan refit's config with point 11C's
    changes only: the anomaly indicator controls dropped, the anomaly rule's
    region-weeks masked (read from its output, as hb's and PyMC-Marketing's),
    and the warm-up at 1,000 + 1,000. The committed refit's record still
    matches meridian_plan.json."""
    cfgs = BD / "configs"
    old = json.loads((cfgs / "meridian_plan.json").read_text(encoding="utf-8"))
    new = json.loads((cfgs / "meridian_plan_11c.json").read_text(encoding="utf-8"))
    rule = anomaly_geo_weeks(BD / "anomaly_check.json")
    assert new.pop("exclude_geo_weeks") == sorted(rule["exclude_geo_weeks"] + rule["event_geo_weeks"])
    dropped = [c for c in old["coord_to_columns"]["controls"] if c not in new["coord_to_columns"]["controls"]]
    assert len(dropped) == 4 and all(c.startswith("anomaly_") for c in dropped)
    assert (new["sampling"].pop("n_adapt"), new["sampling"].pop("n_burnin")) == (1000, 1000)
    old["sampling"].pop("n_adapt"), old["sampling"].pop("n_burnin")
    old["coord_to_columns"]["controls"] = new["coord_to_columns"]["controls"]
    assert new == old and "tau_g_prior" not in new["model_spec"]


def test_meridian_mask_groups_by_geo_and_rejects_unknown_geos():
    from rapid_mmm import meridian_export as mx

    weeks = [["on_southwest", "2024-09-09"], ["ab_calgary", "2025-07-07"], ["on_southwest", "2024-09-02"]]
    assert mx.mask_groups(weeks) == {"ab_calgary": ["2025-07-07"],
                                     "on_southwest": ["2024-09-02", "2024-09-09"]}
    with pytest.raises(ValueError, match="isn't in the data"):
        mx.mask_groups(weeks, geos=["on_southwest"])
    with pytest.raises(ValueError, match="empty"):
        mx.mask_groups([])


def _raw_11c_health() -> dict:
    """11C's health as the cloud wrote it, before its re-grade: Meridian's
    Train split (the fitted weeks) and Test split (the 4 masked weeks)."""
    from rapid_mmm import meridian_export as mx

    info = json.loads((BD / "meridian_plan_11c" / "model_info.json").read_text(encoding="utf-8"))
    graded = {k: v for k, v in info["health"].items() if k != "regraded"}
    train = graded["fit"]["national"]["all"]
    masked = {"r_squared": -2.185539736688171, "mape": 0.6639060715728246,
              "wmape": 0.5960862852631004}
    return dict(graded, fit={lvl: {"train": train, "test": masked, "all": dict(train, r_squared=0.9768)}
                             for lvl in ("geo", "national")},
                checks=[{k: v for k, v in c.items() if k != "masked_weeks_scored_as_test"}
                        for c in graded["checks"]],
                notes=[n for n in graded.get("notes", []) if n != mx.MASKED_FIT_NOTE])


def test_regrading_an_export_in_place_records_it(tmp_path):
    """A re-grade without refitting writes health.regraded: the date, the
    reason, "no refit", and the verdicts before and after. Once only."""
    import shutil

    from rapid_mmm import meridian_export as mx

    d = tmp_path / "meridian_plan_11c"
    shutil.copytree(BD / "meridian_plan_11c", d)
    info = json.loads((d / "model_info.json").read_text(encoding="utf-8"))
    info["health"] = _raw_11c_health()
    (d / "model_info.json").write_text(json.dumps(info), encoding="utf-8")
    note = mx.regrade_export(d, date="2026-12-10")
    assert note == {"date": "2026-12-10", "reason": mx.REGRADE_REASON, "refit": "no refit",
                    "original_verdict": "Not reliable", "new_verdict": "Usable with caution"}
    saved = json.loads((d / "model_info.json").read_text(encoding="utf-8"))["health"]
    assert saved["regraded"] == [note] and set(saved["fit"]["national"]) == {"all"}
    assert mx.regrade_export(d, date="2026-12-11") == {}            # already re-graded
    assert json.loads((d / "model_info.json").read_text(encoding="utf-8"))["health"]["regraded"] == [note]


def test_masked_weeks_are_not_scored_as_a_test_set():
    """Business D's 11C Meridian fit: the four masked anomaly weeks went
    through Meridian's holdout, so its fit metrics carried them as Test
    (R² -2.19, MAPE 66%) and the verdict became "Not reliable". Masked
    weeks are scored nowhere: fit is judged on the fitted weeks."""
    from rapid_mmm import meridian_export as mx
    from rapid_mmm.results import MMMResults

    src = BD / "meridian_plan_11c"
    raw = _raw_11c_health()
    assert raw["fit"]["national"]["test"]["r_squared"] < 0          # the bug's input
    fixed = mx.regrade_masked(raw)
    assert set(fixed["fit"]["national"]) == {"all"}
    assert fixed["fit"]["national"]["all"] == raw["fit"]["national"]["train"]
    assert mx.regrade_masked(fixed) == fixed                          # idempotent
    with_window = dict(raw, holdout_window={"dates": [["2025-01-06", "2025-03-31"]]})
    assert mx.regrade_masked(with_window) == with_window              # a real holdout is kept
    res = MMMResults.load(src)
    import dataclasses
    res = dataclasses.replace(res, health=raw)                        # an export written before the fix
    h = res.model_health()
    assert h["verdict"] != "Not reliable" and not h["holdout"]
    assert not any("Holdout R" in w for w in h["warnings"])
