"""Carryover in each engine's own convention (rapid_mmm.carryover).

Each convention's lag weights and in-window shares are checked against
closed forms, and against the engines' own adstock functions where the
library is installed (PyMC-Marketing here; Meridian 2.2.2 with -m meridian,
off this laptop)."""

from __future__ import annotations

import importlib.util
import json

import pytest

from rapid_mmm import carryover as co

PYMC = {"convention": "pymc", "decay_function": "geometric", "n_lags": 8, "normalised": True}
HB = {"convention": "hb", "decay_function": "geometric", "n_lags": 8, "normalised": True}
MERIDIAN = {"convention": "meridian", "decay_function": "geometric", "n_lags": 9,
            "normalised": True}
MERIDIAN_BIN = {**MERIDIAN, "decay_function": "binomial"}
ROBYN = {"convention": "robyn", "decay_function": "geometric", "n_lags": None,
         "normalised": False}


def test_weight_count_per_engine():
    """PyMC-Marketing l_max 8 and hb l_max 8: 8 weights (lags 0..7).
    Meridian max_lag 8: 9 weights (lags 0..8), exported as n_lags 9.
    Robyn: every lag until the weight is negligible."""
    assert len(co.lag_weights(PYMC, 0.6)) == 8
    assert len(co.lag_weights(HB, 0.6)) == 8
    assert len(co.lag_weights(MERIDIAN, 0.6)) == 9
    assert len(co.lag_weights(MERIDIAN_BIN, 0.6)) == 9
    w = co.lag_weights(ROBYN, 0.5)
    assert w[-1] < co.INFINITE_TOL and len(w) > 30


def test_meridian_exporter_counts_max_lag_plus_one():
    """The Meridian exporter turns max_lag into n_lags = max_lag + 1."""
    import types

    import numpy as np

    from rapid_mmm.meridian_export import meridian_carryover

    class Arr:
        def __init__(self, v):
            self.values, self.dims = v, ("chain", "draw", "media_channel")
            self.coords = {"media_channel": types.SimpleNamespace(values=np.array(["tv"]))}
    post = {"alpha_m": Arr(np.arange(6, dtype=float).reshape(2, 3, 1) / 10)}
    mmm = types.SimpleNamespace(
        inference_data=types.SimpleNamespace(posterior=post),
        model_spec=types.SimpleNamespace(max_lag=8, adstock_decay_spec={"tv": "binomial"},
                                         hill_before_adstock=False))
    out = meridian_carryover(mmm, ["tv"], [1, 4])
    assert out["tv"]["n_lags"] == 9
    assert out["tv"]["engine_lag_setting"] == {"max_lag": 8, "hill_before_adstock": False}
    assert out["tv"]["decay_function"] == "binomial"
    assert out["tv"]["draws"] == [0.1, 0.4]       # flattened (chain, draw) indices 1 and 4


@pytest.mark.parametrize("spec,lags", [(PYMC, 8), (HB, 8), (MERIDIAN, 9)])
def test_one_dark_week_share_matches_the_closed_form(spec, lags):
    """Normalised geometric weights a**l over ``lags`` lags: one dark week
    loses w_0 = (1 - a) / (1 - a**lags) of a week's adstock in that week."""
    a = 0.6
    w = co.lag_weights(spec, a)
    assert co.captured_share(w, 1, 0) == pytest.approx((1 - a) / (1 - a ** lags))
    assert co.captured_share(w, 1, lags - 1) == pytest.approx(1.0)   # the tail ends there


def test_robyn_geometric_share_matches_the_closed_form():
    """Robyn's x_t + theta a_(t-1): k weeks into a go-dark test the level is
    theta**k of the steady level, so n dark weeks capture
    sum_k (1 - theta**k) / n of the eventual effect."""
    t = 0.506
    w = co.lag_weights(ROBYN, t)
    assert co.captured_share(w, 4, 0) == pytest.approx(sum(1 - t ** k for k in range(1, 5)) / 4)
    assert co.captured_share(w, 4, 30) == pytest.approx(1.0, abs=1e-6)


def test_meridian_binomial_share_matches_the_closed_form():
    """alpha 0.5 gives weights 1 - l/W (W = max_lag + 1), summing to (W+1)/2,
    so one dark week loses 2 / (W + 1)."""
    w = co.lag_weights(MERIDIAN_BIN, 0.5)
    assert co.captured_share(w, 1, 0) == pytest.approx(2 / 10)


def _simulated_levels(weights, factor, dark, cool, pre=60):
    """Adstock a steady series that changes by ``factor`` for ``dark`` weeks,
    by direct convolution, relative to the steady level."""
    s = [1.0] * pre + [factor] * dark + [1.0] * (cool + 1)
    y = [sum(w * s[t - l] for l, w in enumerate(weights) if t - l >= 0) for t in range(len(s))]
    return [v / y[pre - 1] for v in y[pre:pre + dark + cool]]


@pytest.mark.parametrize("spec", [PYMC, MERIDIAN, MERIDIAN_BIN, ROBYN])
@pytest.mark.parametrize("factor", [0.0, 1.5])
def test_levels_match_a_direct_convolution(spec, factor):
    w = co.lag_weights(spec, 0.6)
    got = co.levels(w, factor, 4, 6)
    assert got == pytest.approx(_simulated_levels(w, factor, 4, 6), rel=1e-9)


def test_unsupported_and_missing_adstock_are_reported_not_zeroed():
    assert co.spec_problem(None, 200) == "no adstock in export; re-export pending"
    weib = {"convention": "robyn", "decay_function": "weibull_pdf", "mean": None}
    assert "weibull" in co.spec_problem(weib, 10)
    spec = {**PYMC, "mean": 0.6, "draws": [0.6] * 199}
    assert "can't be paired" in co.spec_problem(spec, 200)
    hill_first = {**MERIDIAN, "mean": 0.6, "draws": [0.6] * 4,
                  "engine_lag_setting": {"max_lag": 8, "hill_before_adstock": True}}
    assert "saturation before adstock" in co.spec_problem(hill_first, 4)


def test_a_pymc_adstock_the_design_cant_apply_is_named_not_dropped():
    from rapid_mmm.pymc_export import pymc_carryover

    out = pymc_carryover({}, "DelayedAdstock (mode After, adstock_first True)", 8, True,
                         ["tv"], [0])
    assert "no rule here yet" in co.spec_problem(out["tv"], 1)


def test_pymc_adstock_settings_come_from_the_saved_config():
    """l_max and normalize are read from the saved model's attrs, not the
    library's defaults: normalize false stays false."""
    from rapid_mmm.pymc_export import adstock_settings

    cfg = {"__type__": "pymc_marketing.mmm.components.adstock.GeometricAdstock",
           "l_max": 6, "normalize": False, "mode": "After"}
    assert adstock_settings({"adstock": json.dumps(cfg), "adstock_first": "true"}) == \
        ("geometric", 6, False)
    form, _, _ = adstock_settings({"adstock": json.dumps({**cfg, "mode": "Before"}),
                                   "adstock_first": "true"})
    assert form != "geometric"
    assert adstock_settings({"adstock": json.dumps({**cfg, "normalize": None} | {})})[2] is False
    missing = {k: v for k, v in cfg.items() if k != "normalize"}
    assert adstock_settings({"adstock": json.dumps(missing)})[2] is None


@pytest.mark.skipif(importlib.util.find_spec("xarray") is None, reason="needs xarray")
def test_pymc_adstock_draws_use_the_curve_draw_indices():
    """The exported adstock draws are the posterior's (chain, draw)-stacked
    samples at the same indices as the curve draws, in the same order."""
    import numpy as np
    import xarray as xr

    from rapid_mmm.pymc_export import pymc_carryover

    vals = np.arange(2 * 5 * 2, dtype=float).reshape(2, 5, 2) / 100
    post = xr.Dataset({"adstock_alpha": (("chain", "draw", "channel"), vals)},
                      coords={"channel": ["tv", "search"]})
    keep = np.array([0, 3, 7, 9])
    out = pymc_carryover(post, "geometric", 8, True, ["tv", "search"], keep)
    flat = vals.reshape(10, 2)
    assert out["tv"]["draws"] == pytest.approx(flat[keep, 0].tolist())
    assert out["search"]["draws"] == pytest.approx(flat[keep, 1].tolist())
    assert out["tv"]["n_lags"] == 8 and out["tv"]["normalised"] is True

    # Adstock per geo: kept per geo, and a design leaves it out with the reason.
    geo = xr.Dataset({"adstock_alpha": (("chain", "draw", "region", "channel"),
                                        np.arange(40, dtype=float).reshape(2, 5, 2, 2) / 100)},
                     coords={"channel": ["tv", "search"], "region": ["n", "s"]})
    out = pymc_carryover(geo, "geometric", 8, True, ["tv"], keep)
    by = geo["adstock_alpha"].stack(sample=("chain", "draw")).sel(channel="tv", region="s")
    assert out["tv"]["varies_by"] == "region"
    assert out["tv"]["by"]["s"]["draws"] == pytest.approx(by.values[keep].tolist())
    assert "varies by region" in co.spec_problem(out["tv"], 4)


@pytest.mark.skipif(importlib.util.find_spec("pymc_marketing") is None,
                    reason="needs PyMC-Marketing")
def test_pymc_marketings_own_adstock_gives_the_same_levels():
    import numpy as np
    from pymc_marketing.mmm.transformers import geometric_adstock

    dark, cool = 4, 6
    from pytensor.xtensor import as_xtensor

    s = np.array([1.0] * 60 + [0.0] * dark + [1.0] * (cool + 1))
    y = geometric_adstock(as_xtensor(s, dims=("date",)), alpha=0.6, l_max=8,
                          normalize=True, dim="date")
    y = np.asarray(y.values.eval() if hasattr(y, "values") else y.eval(), dtype=float)
    got = (y[60:60 + dark + cool] / y[59]).tolist()
    assert co.levels(co.lag_weights(PYMC, 0.6), 0.0, dark, cool) == pytest.approx(got, rel=1e-6)


@pytest.mark.meridian
def test_meridians_own_adstock_gives_the_same_share():
    """Meridian 2.2.2's AdstockTransformer on a steady series that goes dark,
    against the helper's levels and in-window share for the same alpha_m
    and max_lag (geometric and binomial)."""
    pytest.importorskip("meridian")
    import numpy as np
    from meridian.model import adstock_hill

    dark, cool, max_lag, pre = 4, 6, 8, 60
    s = np.array([1.0] * pre + [0.0] * dark + [1.0] * (cool + 1), dtype=np.float32)
    media = s.reshape(1, -1, 1)
    for fn, spec in (("geometric", MERIDIAN), ("binomial", MERIDIAN_BIN)):
        tr = adstock_hill.AdstockTransformer(alpha=np.array([0.6], dtype=np.float32),
                                             max_lag=max_lag, n_times_output=len(s),
                                             decay_functions=fn)
        y = np.asarray(tr.forward(media), dtype=float).reshape(-1)
        got = y[pre:pre + dark + cool] / y[pre - 1]
        w = co.lag_weights(spec, 0.6)
        assert co.levels(w, 0.0, dark, cool) == pytest.approx(got.tolist(), rel=1e-5), fn
        share = sum(1 - v for v in got) / dark
        assert co.captured_share(w, dark, cool) == pytest.approx(share, rel=1e-5), fn


@pytest.mark.parametrize("engine,setting,n", [("pymc", 13, 13), ("hb", 13, 13), ("meridian", 12, 13)])
@pytest.mark.parametrize("theta", [0.0, 0.1, 0.3, 0.56, 0.8, 0.95])
def test_robyn_theta_maps_to_each_engines_alpha(engine, setting, n, theta):
    """A Robyn theta is the same weekly decay as alpha in PyMC-Marketing and hb
    and alpha_m in Meridian: the engine's normalised weights equal Robyn's
    theta**l over the engine's first n lags (Meridian: max_lag + 1), divided by
    their sum, and the dropped share is Robyn's weight beyond them."""
    m = co.from_robyn_theta(theta, engine, setting)
    assert m["value"] == theta and m["spec"]["n_lags"] == n
    assert m["parameter"] == ("alpha_m" if engine == "meridian" else "alpha")
    w = co.lag_weights(m["spec"], m["value"])
    head = [theta ** l for l in range(n)]
    assert w == pytest.approx([x / sum(head) for x in head], abs=1e-12)
    expected_tail = theta ** n                     # closed form: sum_{l>=n} / sum_{l>=0}
    assert m["tail_share_dropped"] == pytest.approx(expected_tail, abs=1e-9)


def test_robyn_theta_matches_hb_own_adstock():
    """hb's own adstock_weights at alpha = theta gives the mapped weights."""
    np = pytest.importorskip("numpy")
    from rapid_mmm.hb_export import adstock_weights
    for theta in (0.1, 0.56, 0.8):
        m = co.from_robyn_theta(theta, "hb", 13)
        got = adstock_weights(np, np.array([theta]), 13)[0]
        assert list(got) == pytest.approx(co.lag_weights(m["spec"], theta), abs=1e-12)


@pytest.mark.skipif(importlib.util.find_spec("pymc_marketing") is None, reason="needs pymc-marketing")
def test_robyn_theta_matches_pymc_marketing_impulse():
    """PyMC-Marketing's GeometricAdstock(l_max=13, normalize=True) at alpha =
    theta, applied to a unit impulse, gives the mapped weights."""
    import numpy as np
    from pymc_marketing.mmm import GeometricAdstock
    from pytensor.xtensor import as_xtensor
    for theta in (0.1, 0.56, 0.8):
        m = co.from_robyn_theta(theta, "pymc", 13)
        x = np.zeros(20)
        x[0] = 1.0
        y = GeometricAdstock(l_max=13, normalize=True).function(
            as_xtensor(x, dims=("date",)), alpha=theta, dim="date")
        got = np.asarray(y.eval())
        assert list(got[:13]) == pytest.approx(co.lag_weights(m["spec"], theta), abs=1e-9)
        assert np.all(got[13:] == 0)
