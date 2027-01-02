"""A channel's curve shape is identifiable only if the data show it at
several spend levels and narrow the half-saturation point well inside its
prior. The thresholds (hb_export.SHAPE_*) were fixed on 2026-12-08 before
the check was applied to business C or any other data.

The fitted case with varied spend that should pass is in test_hb_fit.py
(pytest -m hb); here: the rules on constructed inputs, and business C's
TV, whose flights sit at one level in every geo.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from rapid_mmm import hb_export as hb

ROOT = Path(__file__).resolve().parent.parent
BUSINESS_C = ROOT / "data" / "business_c" / "hb_before" / "hb_model"


def test_thresholds_are_the_ones_fixed_in_advance():
    assert (hb.SHAPE_LEVEL_RATIO, hb.SHAPE_LEVEL_MIN_SHARE, hb.SHAPE_MIN_LEVELS,
            hb.SHAPE_MIN_RANGE, hb.SHAPE_MAX_WIDTH_RATIO) == (1.25, 0.02, 4, 2.0, 0.5)
    assert hb.X_HALF_PRIOR_90 == pytest.approx((0.5234, 4.0311), abs=1e-3)


def test_varied_spend_and_a_narrow_posterior_pass():
    rng = np.random.default_rng(0)
    x = np.exp(rng.uniform(np.log(0.4), np.log(2.5), 400))       # 0.4x to 2.5x
    levels = hb.spend_levels(x)
    assert levels["levels"] >= 7 and levels["range"] > 4
    verdict = hb.judge_shape(levels, width_ratio=0.3)
    assert verdict["shape_identified"] and "note" not in verdict


def test_flights_at_one_level_are_flagged():
    rng = np.random.default_rng(0)
    x = np.where(rng.uniform(size=400) < 0.45, 2.3 * rng.lognormal(0, 0.05, 400), 0.0)
    levels = hb.spend_levels(x)
    assert levels["levels"] < hb.SHAPE_MIN_LEVELS and levels["range"] < hb.SHAPE_MIN_RANGE
    v = hb.judge_shape(levels, width_ratio=0.2)        # even with a narrow posterior
    assert not v["shape_identified"] and v["status"] == "not identifiable"
    assert not v["spend_levels_ok"] and v["contraction_ok"]
    assert "Don't trust predictions at other spend levels" in v["note"]
    assert "scale-up test" in v["note"] and "contraction_note" not in v


def test_two_far_apart_levels_are_not_enough():
    x = np.r_[np.full(100, 0.5), np.full(100, 3.0)]     # range 6x, but 2 levels
    assert not hb.judge_shape(hb.spend_levels(x), 0.2)["shape_identified"]


def test_a_posterior_as_wide_as_the_prior_is_flagged():
    rng = np.random.default_rng(1)
    lam_prior = rng.gamma(3, 1 / 3, 20_000)
    ratio = hb.half_saturation_width_ratio(lam_prior)
    assert ratio == pytest.approx(1.0, abs=0.05)
    x = np.exp(rng.uniform(np.log(0.4), np.log(2.5), 400))
    v = hb.judge_shape(hb.spend_levels(x), ratio)
    assert not v["shape_identified"] and v["status"] == "weakly identified"
    assert v["spend_levels_ok"] and not v["contraction_ok"]
    assert "This check doesn't cover the return itself; see its grade." in v["note"]
    assert "rely partly on the model's assumptions" in v["note"]


@pytest.mark.skipif(not BUSINESS_C.exists(), reason="business C hb fit not present")
def test_business_c_tv_is_flagged():
    data, post, meta, spec = hb.load_saved(BUSINESS_C)
    tv = hb.shape_identification(data, post)["tv"]
    assert not tv["shape_identified"]
    assert tv["distinct_spend_levels"] < hb.SHAPE_MIN_LEVELS
    assert tv["spend_range"] < hb.SHAPE_MIN_RANGE
    assert tv["status"] == "not identifiable" and not tv["spend_levels_ok"]


def _geo_post(rng, sds):
    G = 3
    geo_sd = np.c_[tuple(sds)]
    beta_channel = np.ones((len(geo_sd), geo_sd.shape[1]))
    z = rng.normal(0, 1, (len(geo_sd), G, geo_sd.shape[1]))
    return {"geo_sd": geo_sd, "beta_channel": beta_channel,
            "beta": beta_channel[:, None, :] * np.exp(geo_sd[:, None, :] * z)}


def test_regional_differences_three_readings():
    assert hb.GEO_SD_DISTINGUISHABLE == 0.05          # set 2026-12-08, see docs
    rng = np.random.default_rng(0)
    data = {"geos": ["a", "b", "c"], "channels": ["social", "tv", "search"]}
    post = _geo_post(rng, [np.abs(rng.normal(0, 0.01, 4000)),      # all below 0.05
                           np.abs(rng.normal(0, 0.1, 4000)),       # straddles
                           rng.normal(0.4, 0.05, 4000)])           # all above
    out = hb.geo_differences(data, post)
    ch = out["channels"]
    assert [ch[c]["status"] for c in data["channels"]] == ["none", "indistinguishable", "differ"]
    assert ch["social"]["message"] == "no meaningful regional differences"
    assert ch["tv"]["message"] == ("regional differences may exist but can't be "
                                   "distinguished from this data")
    assert ch["search"]["message"] == "regions differ"
    assert set(ch["search"]["by_geo"]) == {"a", "b", "c"} and "by_geo" not in ch["tv"]
    assert "social: no meaningful" in out["note"] and "tv: regional differences may" in out["note"]
    assert hb.geo_differences({**data, "geos": ["a"]}, post) is None


def test_geo_views_carry_the_regional_note(tmp_path):
    import json
    import shutil

    from rapid_mmm.results import MMMResults

    shutil.copytree(ROOT / "data" / "hb" / "hb_sample", tmp_path / "e")
    info_path = tmp_path / "e" / "model_info.json"
    info = json.loads(info_path.read_text(encoding="utf-8"))
    geos = sorted({r["geo"] for r in __import__("csv").DictReader(
        (tmp_path / "e" / "channel_summary.csv").open(encoding="utf-8")) if r.get("geo")})
    info["notes"]["geo_differences"] = {"threshold": 0.05, "note": "x", "channels": {
        "social": {"geo_sd_interval": [0.001, 0.03], "status": "none"},
        "tv": {"geo_sd_interval": [0.01, 0.4], "status": "indistinguishable"},
        "search": {"geo_sd_interval": [0.2, 0.5], "status": "differ", "by_geo": {
            g: {"relative_effect": 1.2, "interval": [1.1, 1.3]} for g in geos}}}}
    info_path.write_text(json.dumps(info), encoding="utf-8")
    r = MMMResults.load(tmp_path / "e")
    v = r.geos[geos[0]]
    assert v.channel_roi("social")["regional_note"].startswith("No meaningful regional")
    assert "can't be distinguished" in v.channel_roi("tv")["regional_note"]
    assert "Regions differ on search" in v.channel_roi("search")["regional_note"]
    assert "1.20 (1.10 to 1.30)" in v.channel_roi("search")["regional_note"]
    assert "regional_note" not in r.channel_roi("tv")             # national view


def test_model_version_marks_pre_half_saturation_fits():
    old = hb.model_version({"lam": np.ones((10, 3))}, "logistic")
    assert old["superseded"] and old["version"] == "v0.8"
    assert "pre-half-saturation" in old["parameterisation"]
    assert "don't use it for experiment design" in old["note"]
    new = hb.model_version({"lam": np.ones((10, 3)), "x_half": np.ones((10, 3))}, "logistic")
    assert new == {"version": "v0.9", "parameterisation": "half_saturation",
                   "superseded": False}
    assert not hb.model_version({"kappa": np.ones((10, 3))}, "hill")["superseded"]


@pytest.mark.skipif(not BUSINESS_C.exists(), reason="business C hb fit not present")
def test_design_warns_about_a_superseded_model():
    from rapid_mmm.design import design_experiment
    from rapid_mmm.geo_data import load_workspace_panel
    from rapid_mmm.results import MMMResults

    r = MMMResults.load(BUSINESS_C.parent)
    assert r.notes["model_version"]["superseded"]
    d = design_experiment({"hb-before": r}, load_workspace_panel(BUSINESS_C.parent.parent),
                          channel="tv", n_sims=50, suggest=False)
    assert any("superseded model" in w and "hb-before" in w for w in d["warnings"])
