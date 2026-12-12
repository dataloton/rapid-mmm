"""Business D's Meridian plan config builds, with the carryover prior in
Meridian's own float type (-m meridian; runs off this laptop: Meridian needs
AVX2).

The cloud run found that a TF Beta built from Python float lists is
float32, which Meridian 2.2.2's PriorDistribution rejects (it expects
float64). build_model now uses Meridian's backend and np_float_dtype.

    pytest -m meridian tests/test_meridian_plan.py
"""

import json
from pathlib import Path

import pytest

pytest.importorskip("meridian")
np = pytest.importorskip("numpy")

from rapid_mmm import meridian_export as mx  # noqa: E402

pytestmark = pytest.mark.meridian

ROOT = Path(__file__).resolve().parents[1]
BD = ROOT / "data" / "business_d"
# Beta means of the plan's carryover priors (docs/fitting_plans/business_d.md
# point 8A): TV Beta(5.42, 4.31), audio Beta(4.78, 15.56), digital Beta(1, 8.40).
EXPECTED_MEAN = {"tv": 0.56, "audio": 0.24}
DIGITAL_MEAN = 0.11


def test_business_d_meridian_plan_alpha_m_is_float64_with_the_plan_means():
    from meridian import backend

    cfg = json.loads((BD / "configs" / "meridian_plan.json").read_text(encoding="utf-8"))
    cfg["csv_path"] = str(ROOT / cfg["csv_path"])
    mmm = mx.build_model(cfg)
    channels = [str(c) for c in mmm.input_data.media_channel.values]
    assert sorted(channels) == sorted(cfg["model_spec"]["adstock_prior"])

    priors = [mmm.model_spec.prior.alpha_m]
    if hasattr(mmm, "prior_broadcast"):            # Meridian's per-channel view
        priors.append(mmm.prior_broadcast.alpha_m)
    for dist in priors:
        # A NumPy type under Meridian's JAX backend, a TF DType (with
        # as_numpy_dtype) under TensorFlow.
        assert np.dtype(getattr(dist.dtype, "as_numpy_dtype", dist.dtype)) == np.dtype(backend.np_float_dtype) == np.float64
        means = np.asarray(dist.mean(), dtype=float).reshape(-1)
        assert means.shape == (len(channels),)
        for c, m in zip(channels, means):
            assert m == pytest.approx(EXPECTED_MEAN.get(c, DIGITAL_MEAN), abs=0.01), c



def test_business_d_point_11c_masks_the_anomaly_weeks_without_indicator_controls():
    """Plan point 11C: the four anomaly region-weeks leave the likelihood
    through Meridian 2.2.2's per-geo holdout, and no indicator control is
    left (each became a per-region intercept after standardising)."""
    cfg = json.loads((BD / "configs" / "meridian_plan_11c.json").read_text(encoding="utf-8"))
    cfg["csv_path"] = str(ROOT / cfg["csv_path"])
    mmm = mx.build_model(cfg)
    assert not [c for c in mmm.input_data.control_variable.values if str(c).startswith("anomaly_")]
    assert mx.masked_geo_weeks_from_model(mmm) == cfg["exclude_geo_weeks"]
    assert mx.holdout_window_from_model(mmm) is None          # a mask, not a validation holdout
    mask = getattr(mmm, "holdout_id", None)
    if mask is not None:                                       # resolved (geo, time) mask
        mask = np.asarray(mask)
        geos = [str(g) for g in mmm.input_data.geo.values]
        times = [str(x)[:10] for x in mmm.input_data.time.values]
        want = np.zeros((len(geos), len(times)), bool)
        for g, d in cfg["exclude_geo_weeks"]:
            want[geos.index(g), times.index(d)] = True
        assert (mask == want).all()


def test_business_e_converted_prior_sets_tvs_roi_prior_in_meridians_order():
    """Business E plan point 6: the calibrated config's converted TV prior
    reaches roi_m at TV's position; every other channel keeps Meridian's
    default, in its own float type."""
    from meridian import backend
    from meridian.model import prior_distribution

    from rapid_mmm.calibrate import pull_for_fit

    be = ROOT / "data" / "business_e"
    path = be / "configs" / "meridian_calibrated.json"
    cfg = json.loads(path.read_text(encoding="utf-8"))
    cfg["csv_path"] = str(ROOT / cfg["csv_path"])
    cfg["meridian_fit"] = str(ROOT / cfg["meridian_fit"])
    # The truncated Normal by name (the default is fallback (c), a plain
    # LogNormal): this checks Meridian takes a mixed-family roi_m.
    cfg["converted_prior_family"] = "truncated_normal"
    cfg, rec = pull_for_fit("meridian", cfg, path, be / "meridian_calibrated")
    want = cfg["roi_priors"][0]["roi_prior"]
    assert want["distribution"] == "TruncatedNormal"
    mmm = mx.build_model(cfg)
    roi = mmm.model_spec.prior.roi_m
    names = [str(c) for c in mmm.input_data.media_channel.values]
    assert np.dtype(getattr(roi.dtype, "as_numpy_dtype", roi.dtype)) == np.dtype(backend.np_float_dtype)
    parts = list(roi.distributions)
    assert len(parts) == len(names)

    def inner(d):
        while "BatchBroadcast" in type(d).__name__:
            d = d.distribution
        return d

    i = names.index("tv")
    tv = inner(parts[i])
    assert type(tv).__name__ == "TruncatedNormal"
    got = [float(np.asarray(tv.parameters[k])) for k in ("loc", "scale", "low", "high")]
    assert got == pytest.approx([want[k] for k in ("loc", "scale", "low", "high")])
    # Meridian's own TV component puts 5%, 50% and 95% at the stated
    # quantiles (its cdf; TFP's TruncatedNormal quantile is less reliable).
    from rapid_mmm import converted_prior as cp
    stated = rec["converted"][0]["prior"]["q05_q50_q95"]
    cdf = [float(np.asarray(tv.cdf(np.asarray(v, dtype=backend.np_float_dtype)))) for v in stated]
    assert cdf == pytest.approx([0.05, 0.5, 0.95], abs=1e-4)
    assert cp.truncated_normal_quantiles(*got) == pytest.approx(stated, rel=1e-5)
    default = prior_distribution.PriorDistribution().roi_m
    d_loc = float(np.asarray(default.loc).reshape(-1)[0])
    for j, n in enumerate(names):
        if j != i:
            assert type(inner(parts[j])).__name__ == "LogNormal"
            assert float(np.asarray(inner(parts[j]).parameters["loc"])) == pytest.approx(d_loc)
    # Meridian samples the mixed prior (the exporter's prior ROI draws take
    # this path) before a fit of hours relies on it: finite, inside TV's bounds.
    mmm.sample_prior(50, seed=1)
    draws = np.asarray(mmm.inference_data.prior["roi_m"]).reshape(-1, len(names))
    assert np.isfinite(draws).all()
    assert (draws[:, i] >= want["low"]).all() and (draws[:, i] <= want["high"]).all()
    assert (draws > 0).all()
    # NUTS samples in unconstrained space through the prior's default event-
    # space bijector and scores with its log_prob: both must respect TV's
    # bounds and every channel's positivity, or a fit of hours fails late.
    bij = roi.experimental_default_event_space_bijector()
    z = np.random.default_rng(0).normal(0, 3, (200, len(names))).astype(backend.np_float_dtype)
    x = np.asarray(bij.forward(z))
    assert np.isfinite(x).all() and (x > 0).all()
    assert (x[:, i] >= want["low"]).all() and (x[:, i] <= want["high"]).all()
    assert np.isfinite(np.asarray(roi.log_prob(draws.astype(backend.np_float_dtype)))).all()
