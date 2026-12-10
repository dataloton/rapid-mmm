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
    roi = _roi()
    got = cp.convert(_record(-1000.0, 1e-9), np.full(roi.size, -1000.0), roi)
    assert got["ratio"]["q05_q50_q95"] == pytest.approx([1, 1, 1], abs=1e-9)
    assert got["prior"]["draws_q05_q50_q95"] == pytest.approx(got["roi_before"]["q05_q50_q95"], abs=1e-6)
    assert got["prior"]["mu"] == pytest.approx(float(np.log(roi).mean()), abs=1e-6)   # rounded to 6 places


def test_measured_at_twice_the_prediction_doubles_the_priors_median():
    roi = _roi()
    one = cp.convert(_record(-1000.0, 1e-9), np.full(roi.size, -1000.0), roi)
    two = cp.convert(_record(-2000.0, 1e-9), np.full(roi.size, -1000.0), roi)
    assert np.exp(two["prior"]["mu"]) == pytest.approx(2 * np.exp(one["prior"]["mu"]), rel=1e-6)
    assert two["prior"]["q05_q50_q95"][1] == pytest.approx(2 * one["prior"]["q05_q50_q95"][1], rel=1e-6)


def test_a_wider_standard_error_widens_the_prior():
    roi = _roi()
    pred = np.full(roi.size, -1000.0)
    narrow = cp.convert(_record(-1000.0, 50.0), pred, roi)
    wide = cp.convert(_record(-1000.0, 250.0), pred, roi)
    assert wide["prior"]["sigma"] > narrow["prior"]["sigma"] * 1.5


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
    got = cp.convert(_record(-600.0, 300.0), pred, roi)
    lo, mid, hi = got["prior"]["q05_q50_q95"]
    mu, sd = got["prior"]["mu"], got["prior"]["sigma"]
    assert mid == pytest.approx(math.exp(mu), abs=1e-5)
    assert (lo, hi) == pytest.approx((math.exp(mu - 1.6448536 * sd), math.exp(mu + 1.6448536 * sd)), abs=1e-5)
    assert got["prior"]["draws_q05_q50_q95"][1] != pytest.approx(mid, rel=0.01)
