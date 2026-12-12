"""Meridian's converted ROI prior (business E plan point 6, R13): measured /
the uncalibrated fit's own prediction of the same experiment, draw by draw,
times the channel's ROI draws. The six tests the design fixed, each made to
fail once, plus the routes around it."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")

from rapid_mmm import converted_prior as cp  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
BE = ROOT / "data" / "business_e"


def _record(estimate, se, *, design="go_dark", rid="planted"):
    return {"id": rid, "revision": 1, "channel": "tv", "design_type": design, "weeks": 8,
            "measured_weeks": 10, "lift": {"estimate": estimate, "se": se}}


def _roi(n=400, seed=1):
    return np.random.default_rng(seed).lognormal(np.log(3.0), 0.2, n)


def test_a_prediction_equal_to_the_measured_lift_gives_the_models_own_roi():
    """(v0.10's LogNormal route, kept for reproducing its exports.)"""
    roi = _roi()
    got = cp.convert(_record(-1000.0, 1e-9), np.full(roi.size, -1000.0), roi, family="lognormal")
    assert got["ratio"]["q05_q50_q95"] == pytest.approx([1, 1, 1], abs=1e-9)
    assert got["prior"]["draws_q05_q50_q95"] == pytest.approx(got["roi_before"]["q05_q50_q95"], abs=1e-6)
    assert got["prior"]["mu"] == pytest.approx(float(np.log(roi).mean()), abs=1e-6)   # rounded to 6 places


def test_measured_at_twice_the_prediction_doubles_the_priors_median():
    roi = _roi()
    one = cp.convert(_record(-1000.0, 1e-9), np.full(roi.size, -1000.0), roi, family="lognormal")
    two = cp.convert(_record(-2000.0, 1e-9), np.full(roi.size, -1000.0), roi, family="lognormal")
    assert np.exp(two["prior"]["mu"]) == pytest.approx(2 * np.exp(one["prior"]["mu"]), rel=1e-6)
    assert two["prior"]["q05_q50_q95"][1] == pytest.approx(2 * one["prior"]["q05_q50_q95"][1], rel=1e-6)
    # The truncated Normal and the default (fallback (c)) scale the same way.
    for family in ("truncated_normal", cp.DEFAULT_FAMILY):
        one = cp.convert(_record(-1000.0, 1e-9), np.full(roi.size, -1000.0), roi, family=family)
        two = cp.convert(_record(-2000.0, 1e-9), np.full(roi.size, -1000.0), roi, family=family)
        assert two["prior"]["q05_q50_q95"][1] == pytest.approx(
            2 * one["prior"]["q05_q50_q95"][1], rel=1e-4), family


def test_a_wider_standard_error_widens_the_prior():
    roi = _roi()
    pred = np.full(roi.size, -1000.0)
    narrow = cp.convert(_record(-1000.0, 50.0), pred, roi, family="lognormal")
    wide = cp.convert(_record(-1000.0, 250.0), pred, roi, family="lognormal")
    assert wide["prior"]["sigma"] > narrow["prior"]["sigma"] * 1.5
    narrow = cp.convert(_record(-1000.0, 50.0), pred, roi, family="truncated_normal")
    wide = cp.convert(_record(-1000.0, 250.0), pred, roi, family="truncated_normal")
    assert wide["prior"]["scale"] > narrow["prior"]["scale"] * 1.5


def test_a_go_darks_negative_lift_over_a_negative_prediction_is_a_positive_ratio():
    roi = _roi()
    got = cp.convert(_record(-500.0, 100.0), np.full(roi.size, -1000.0), roi)
    assert got["ratio"]["positive_share"] == 1.0
    assert 0.3 < got["ratio"]["q05_q50_q95"][1] < 0.7
    assert all(v > 0 for v in got["prior"]["q05_q50_q95"])


def test_a_ratio_that_isnt_positive_on_most_draws_is_refused_with_the_reason():
    roi = _roi()
    with pytest.raises(ValueError, match=r"positive on 0% of draws .*sign"):
        cp.convert(_record(-723002.0, 50000.0, design="scale_up", rid="olv-like"),
                   np.full(roi.size, 30000.0), roi)


def test_business_e_tv_prediction_matches_a_hand_calculation_from_the_export():
    """The TV go-dark (8 weeks at x + delta_x in Atlantic, then 2 at x) from
    the uncalibrated export: each measured week's adstocked level, by hand
    from the exported lag weights, read through the national curve at the
    region's spend level and scaled by its share, per on-air week."""
    pd = pytest.importorskip("pandas")
    from rapid_mmm import carryover as co
    from rapid_mmm.results import MMMResults

    r = MMMResults.load(BE / "meridian_fit")
    rec = json.loads((BE / "experiments" / "e-tv-go-dark-atlantic.json").read_text(encoding="utf-8"))
    df = pd.read_csv(BE / "weekly.csv")
    lo, hi = r.period.split("/")
    df = df[(df.date >= lo) & (df.date <= hi)]
    atl = df[df.geo == "atlantic"]
    share = atl.tv_spend.sum() / df.tv_spend.sum()
    mean_on = atl.tv_spend.sum() / int((atl.tv_spend > 0).sum())
    hist = cp.region_history(BE / "weekly.csv", "tv", ["atlantic"], period=r.period)
    assert hist["share"] == pytest.approx(share, rel=1e-12)
    assert hist["mean_on_week"] == pytest.approx(mean_on, rel=1e-12)

    x, dx = rec["spend"]["x"]["atlantic"], rec["spend"]["delta_x"]["atlantic"]
    f = (x + dx) / x
    rng = r.spend_range["tv"]
    per_on_week = rng["weeks"] / rng["weeks_on"]
    W = r.period_weeks
    tv = r.channels["tv"]
    base = tv.spend * x / mean_on
    spec = r.carryover["tv"]
    want = []
    for d in range(r.n_draws):
        w = co.lag_weights(spec, co.decay_at(spec, d))
        rem = [sum(w[k:]) for k in range(len(w) + 12)] + [0.0] * 12
        lv = [rem[k] + (1 - rem[k]) * f for k in range(1, 9)]
        lv += [1 - (1 - f) * (rem[j] - rem[8 + j]) for j in (1, 2)]
        cur = tv.predict(base, d)
        want.append(sum(share * (tv.predict(base * v, d) - cur) for v in lv) * per_on_week / W)
    got = cp.predict_experiment(r, rec, hist)
    assert got == pytest.approx(want, rel=1e-9)
    assert -340_000 < np.mean(got) < -250_000     # the readout is -177,364


def test_meridian_reads_a_go_dark_as_roi_only_on_the_named_plain_route():
    from rapid_mmm import registry

    rec = json.loads((BE / "experiments" / "e-tv-go-dark-atlantic.json").read_text(encoding="utf-8"))
    with pytest.raises(ValueError, match="experiment_prediction"):
        registry.meridian_test(rec)
    entry, _ = registry.meridian_test(rec, plain=True)
    assert entry["roi"] > 0
    out = registry.calibration_for("meridian", [rec], ["tv"])
    assert out["tests"] == [] and "go-dark" in out["notes"][0]


def test_business_e_calibrated_config_pulls_the_converted_tv_prior_only():
    from rapid_mmm.calibrate import pull_for_fit
    from rapid_mmm.knowledge import signals

    path = BE / "configs" / "meridian_calibrated.json"
    cfg = json.loads(path.read_text(encoding="utf-8"))
    cfg["csv_path"] = str(ROOT / cfg["csv_path"])
    cfg["meridian_fit"] = str(ROOT / cfg["meridian_fit"])
    out, rec = pull_for_fit("meridian", cfg, path, BE / "meridian_calibrated")
    assert [p["channel"] for p in out["roi_priors"]] == ["tv"] and not out.get("calibration")
    assert rec["target"] == "experiment_prediction" and rec["label"] == cp.LABEL
    assert [u["id"] for u in rec["used"]] == ["e-tv-go-dark-atlantic"]
    conv = rec["converted"][0]
    assert conv["prior"]["q05_q50_q95"][1] < conv["roi_before"]["q05_q50_q95"][1]
    assert not signals.calibration_targets_switch_off(rec)["fired"]


def test_meridian_roi_prior_keeps_meridians_default_for_other_channels():
    from rapid_mmm import meridian_export as mx

    mu, sigma = mx.meridian_roi_prior(["olv", "tv"], [{"channel": "tv", "roi_prior": {"mu": 1.4, "sigma": 0.77}}],
                                      (0.2, 0.9))
    assert (mu, sigma) == ([0.2, 1.4], [0.9, 0.77])
    with pytest.raises(ValueError, match="not a media channel"):
        mx.meridian_roi_prior(["olv"], [{"channel": "tv", "roi_prior": {"mu": 1, "sigma": 1}}], (0.2, 0.9))


def test_the_priors_stated_quantiles_are_the_fitted_lognormals():
    """Business E's TV prior was reported with median 4.79, the product
    draws' median; Meridian received LogNormal(1.409, 0.774), median
    exp(1.409) = 4.09. The prior's quantiles are the LogNormal's own; the
    draws' are kept apart under their own name."""
    import math

    roi = _roi()
    rng = np.random.default_rng(5)
    pred = -1000.0 * rng.lognormal(0, 0.6, roi.size)          # skewed ratios, as on business E
    got = cp.convert(_record(-600.0, 300.0), pred, roi, family="lognormal")
    lo, mid, hi = got["prior"]["q05_q50_q95"]
    mu, sd = got["prior"]["mu"], got["prior"]["sigma"]
    assert mid == pytest.approx(math.exp(mu), abs=1e-5)
    assert (lo, hi) == pytest.approx((math.exp(mu - 1.6448536 * sd), math.exp(mu + 1.6448536 * sd)), abs=1e-5)
    assert got["prior"]["draws_q05_q50_q95"][1] != pytest.approx(mid, rel=0.01)


# --- v0.11 phase 1 item 3: a Normal truncated at zero, fitted by quantiles ---

def _pull_business_e(family=None):
    from rapid_mmm.calibrate import pull_for_fit

    path = BE / "configs" / "meridian_calibrated.json"
    cfg = json.loads(path.read_text(encoding="utf-8"))
    cfg["csv_path"] = str(ROOT / cfg["csv_path"])
    cfg["meridian_fit"] = str(ROOT / cfg["meridian_fit"])
    if family:
        cfg["converted_prior_family"] = family
    return pull_for_fit("meridian", cfg, path, BE / "meridian_calibrated")


def test_business_e_tv_prior_reproduces_each_draw_quantile_within_5_percent():
    """The decided check (2026-12-11): the prior Meridian receives puts its
    5th, 50th and 95th percentiles within 5% of the product draws'. v0.10's
    LogNormal missed by 59%; the truncated Normal by 0.3%. Since 2026-12-11
    the truncated Normal is chosen by name (the default is fallback (c))."""
    out, rec = _pull_business_e("truncated_normal")
    assert rec["converted_prior_family"] == "truncated_normal"
    conv = rec["converted"][0]
    p = conv["prior"]
    assert p["distribution"] == "TruncatedNormal" and conv["family"] == "truncated_normal"
    want = p["draws_q05_q50_q95"]
    assert want == pytest.approx([0.984, 4.79, 9.21], abs=0.01)     # E's 195 positive draws
    got = cp.truncated_normal_quantiles(p["loc"], p["scale"], p["low"], p["high"])
    assert all(abs(g / w - 1) <= cp.QUANTILE_TOLERANCE for g, w in zip(got, want))
    assert got == pytest.approx(p["q05_q50_q95"], rel=1e-5)          # stated = Meridian's prior
    assert p["max_quantile_error"] < 0.01
    assert out["roi_priors"][0]["roi_prior"] == {"distribution": "TruncatedNormal",
                                                 **{k: p[k] for k in ("loc", "scale", "low", "high")}}


def test_business_es_config_without_a_family_gets_fallback_c_with_both_tails_reported():
    """Adopted 2026-12-11: the truncated Normal's Meridian fit on E diverged
    (3.9% of transitions) and no Gamma comes within 5% (best 13%), so the
    default is fallback (c): the draws' median exactly, the 90% log width,
    and each tail's miss recorded."""
    out, rec = _pull_business_e()
    assert rec["converted_prior_family"] == "lognormal_median"
    p = rec["converted"][0]["prior"]
    assert p["distribution"] == "LogNormal" and p["fit"] == "median and 90% log width (fallback c)"
    assert p["q05_q50_q95"][1] == pytest.approx(p["draws_q05_q50_q95"][1], rel=1e-5)   # median exact
    assert len(p["tail_errors"]) == 2 and max(abs(e) for e in p["tail_errors"]) > cp.QUANTILE_TOLERANCE
    # A LogNormal roi_prior is mu and sigma alone (no "distribution" key means LogNormal).
    assert out["roi_priors"][0]["roi_prior"] == {"mu": p["mu"], "sigma": p["sigma"]}


def test_the_lognormal_family_still_reproduces_business_es_committed_export():
    """converted_prior_family "lognormal" rebuilds the prior the committed
    calibrated export used (its model_info), so v0.10 stays reproducible."""
    _, rec = _pull_business_e("lognormal")
    info = json.loads((BE / "meridian_calibrated" / "model_info.json").read_text(encoding="utf-8"))
    committed = info["calibration_experiments"]["converted"][0]["prior"]
    got = rec["converted"][0]["prior"]
    assert committed["distribution"] == got["distribution"] == "LogNormal"
    assert (got["mu"], got["sigma"]) == pytest.approx((committed["mu"], committed["sigma"]), abs=1e-6)


def test_a_truncated_normal_is_recovered_from_its_own_quantiles():
    stats = pytest.importorskip("scipy.stats")   # an independent reference, where installed
    loc, scale = 1.2, 2.0
    a = (0 - loc) / scale
    q = stats.truncnorm(a, np.inf, loc=loc, scale=scale).ppf([0.05, 0.5, 0.95])
    fit = cp.fit_truncated_normal(*q)
    assert (fit["loc"], fit["scale"]) == pytest.approx((loc, scale), rel=1e-4)
    assert fit["max_quantile_error"] < 1e-6
    assert cp.truncated_normal_quantiles(loc, scale) == pytest.approx(q, rel=1e-9)


def test_draws_no_truncated_normal_can_match_are_refused_naming_the_fallback():
    """A long right tail (95th at 25x the median) can't be met within 5%:
    refused with the reason, never used beyond the tolerance."""
    roi = np.random.default_rng(3).lognormal(0.0, 1.6, 400)
    with pytest.raises(ValueError, match=r"misses the product draws' quantiles by .*lognormal_median"):
        cp.convert(_record(-1000.0, 1e-9), np.full(roi.size, -1000.0), roi, family="truncated_normal")
    fb = cp.convert(_record(-1000.0, 1e-9), np.full(roi.size, -1000.0), roi, family="lognormal_median")
    p = fb["prior"]
    assert p["q05_q50_q95"][1] == pytest.approx(p["draws_q05_q50_q95"][1], rel=1e-5)   # median exact
    assert len(p["tail_errors"]) == 2 and fb["family"] == "lognormal_median"


@pytest.mark.parametrize("ratio", [-7.5, -9.0, -20.0])
def test_quantiles_stay_exact_with_loc_many_scales_below_zero(ratio):
    """Review: Phi(a) + p (Phi(b) - Phi(a)) rounds to 1 when loc is far below
    zero (-9 scales gave quantiles below the bound). Upper-tail
    probabilities keep the precision; scipy is the reference."""
    stats = pytest.importorskip("scipy.stats")
    loc, scale = ratio * 0.5, 0.5
    high = loc + cp.HIGH_SCALES * scale
    want = stats.truncnorm((0 - loc) / scale, (high - loc) / scale, loc=loc, scale=scale
                           ).ppf([0.05, 0.5, 0.95])
    got = cp.truncated_normal_quantiles(loc, scale)
    assert all(v > 0 for v in got)
    assert got == pytest.approx(want, rel=1e-6)


def test_the_stated_quantiles_are_those_of_the_rounded_parameters_meridian_gets():
    """At a small ROI, quantiles of the unrounded fit differ from those of
    the 6-decimal parameters Meridian receives; the record states the latter."""
    roi = np.random.default_rng(2).normal(0.004, 0.0015, 400).clip(1e-4)
    got = cp.convert(_record(-1000.0, 1e-9), np.full(roi.size, -1000.0), roi,
                     family="truncated_normal")["prior"]
    # Seed 2's unrounded fit states 0.003943 as the median; the parameters
    # Meridian gets put it at 0.003944. Exact, to the 6 places stated.
    assert got["q05_q50_q95"] == [round(v, 6) for v in cp.truncated_normal_quantiles(
        got["loc"], got["scale"], got["low"], got["high"])]


def test_the_grader_reads_a_truncated_normals_median_from_its_quantiles():
    from rapid_mmm.grading import converted_prior_median

    tn = {"distribution": "TruncatedNormal", "loc": 4.6086, "scale": 2.7756, "low": 0.0,
          "high": 115.63, "q05_q50_q95": [0.987, 4.777, 9.240]}
    assert converted_prior_median(tn) == 4.777            # not exp(loc) = 100.3, not loc
    assert converted_prior_median({"distribution": "LogNormal", "mu": 1.409, "sigma": 0.774}) \
        == pytest.approx(4.0918, abs=1e-4)


def test_a_converted_prior_config_with_no_registry_found_stops_the_fit(tmp_path):
    """Review blocker: on the workflow's runner the export goes to out/, so
    "experiments": "auto" looked for out/experiments, found nothing and
    fitted uncalibrated in silence. Now that stops; with the business
    folder's registry named (as the workflow does), the prior is built."""
    from rapid_mmm.calibrate import pull_for_fit

    path = BE / "configs" / "meridian_calibrated.json"
    cfg = json.loads(path.read_text(encoding="utf-8"))
    cfg["csv_path"] = str(ROOT / cfg["csv_path"])
    cfg["meridian_fit"] = str(ROOT / cfg["meridian_fit"])
    out = tmp_path / "out" / "e_tn"
    # The shared rule (calibrate.pull, 2026-12-11): the error names where it looked.
    with pytest.raises(ValueError, match=r"found no usable registered test\. Looked in "
                                         r".*out[\\/]experiments, from \"experiments\": \"auto\""):
        pull_for_fit("meridian", dict(cfg), path, out, env={})
    # The workflow's rule: the config's business folder's experiments/.
    reg = path.parent.parent / "experiments"
    got, rec = pull_for_fit("meridian", dict(cfg), path, out, env={"MMM_EXPERIMENTS": str(reg)})
    assert [p["roi_prior"].get("distribution", "LogNormal") for p in got["roi_priors"]] == ["LogNormal"]
    assert rec["converted_prior_family"] == "lognormal_median"
    assert [u["id"] for u in rec["used"]] == ["e-tv-go-dark-atlantic"]


def test_a_converted_prior_config_whose_tests_all_fail_to_convert_stops(tmp_path):
    from rapid_mmm import registry
    from rapid_mmm.calibrate import pull_for_fit

    path = BE / "configs" / "meridian_calibrated.json"
    cfg = json.loads(path.read_text(encoding="utf-8"))
    cfg["csv_path"] = str(ROOT / cfg["csv_path"])
    cfg["meridian_fit"] = str(ROOT / cfg["meridian_fit"])
    reg = tmp_path / "experiments"
    reg.mkdir()
    rec = json.loads((BE / "experiments" / "e-tv-go-dark-atlantic.json").read_text(encoding="utf-8"))
    rec["lift"] = dict(rec["lift"], estimate=-rec["lift"]["estimate"], se=1.0)   # the wrong sign
    registry.register(reg, {k: v for k, v in rec.items() if k not in ("revision", "history")})
    with pytest.raises(ValueError, match=r"no registered test became a converted prior.*sign"):
        pull_for_fit("meridian", cfg, path, tmp_path / "out", env={"MMM_EXPERIMENTS": str(reg)})


def test_an_unknown_family_is_a_config_error():
    with pytest.raises(ValueError, match="converted_prior_family 'gamma'"):
        _pull_business_e("gamma")


def test_meridian_roi_m_mixes_families_in_channel_order():
    """A TruncatedNormal for the converted channel and Meridian's default
    LogNormal elsewhere, one scalar component per channel, all in Meridian's
    float type (checked here with stand-ins; -m meridian builds the real one)."""
    from rapid_mmm import meridian_export as mx

    comps = mx.roi_prior_components(
        ["olv", "crm", "tv"],   # not symmetric, so a reversed order shows
        [{"channel": "tv", "roi_prior": {"distribution": "TruncatedNormal", "loc": 4.6,
                                         "scale": 2.8, "low": 0.0, "high": 116.0}}], (0.2, 0.9))
    assert [c["distribution"] for c in comps] == ["LogNormal", "LogNormal", "TruncatedNormal"]
    assert comps[0] == {"distribution": "LogNormal", "mu": 0.2, "sigma": 0.9}

    class Tfd:
        @staticmethod
        def LogNormal(loc, scale):
            return ("LogNormal", loc, scale)

        @staticmethod
        def TruncatedNormal(loc, scale, low, high):
            return ("TruncatedNormal", loc, scale, low, high)

    def independent(parts, name):
        return {"name": name, "parts": parts}

    got = mx.roi_m_distribution(comps, Tfd, independent, np.float64)
    assert got["name"] == "roi_m" and [p[0] for p in got["parts"]] == [c["distribution"] for c in comps]
    assert all(np.asarray(v).dtype == np.float64 for p in got["parts"] for v in p[1:])
    assert [float(v) for v in got["parts"][2][1:]] == [4.6, 2.8, 0.0, 116.0]
    for bad in ({"distribution": "TruncatedNormal", "loc": 1, "scale": 0, "low": 0, "high": 9},
                {"distribution": "TruncatedNormal", "loc": 1, "scale": 1, "low": -1, "high": 9},
                {"distribution": "Gamma", "concentration": 2, "rate": 1}):
        with pytest.raises(ValueError):
            mx.roi_prior_components(["tv"], [{"channel": "tv", "roi_prior": bad}], (0.2, 0.9))
