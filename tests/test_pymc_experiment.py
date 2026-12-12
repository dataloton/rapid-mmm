"""PyMC-Marketing's in-model experiment (v0.11 phase 2), without sampling.

Needs PyMC-Marketing (skips without it). The prediction is checked against
numpy written here (normalised geometric adstock, then logistic saturation,
as PyMC-Marketing documents them), at the model's own parameter values, over
the measured weeks only.
"""

from __future__ import annotations

import json

import pytest

np = pytest.importorskip("numpy")
pd = pytest.importorskip("pandas")
pytest.importorskip("pymc_marketing")

from rapid_mmm import pymc_export  # noqa: E402
from rapid_mmm.experiment_config import calibration_record, with_experiments  # noqa: E402

L_MAX, T0, WEEKS, MEASURED = 4, 10, 4, 4     # measured weeks end before the carryover does
DX = -0.6                                     # the test cuts spend by 0.6 a week
SIZE = {"a": 1.0, "b": 3.0}   # geo b is three times geo a, so a wrong geo or scale shows


def _frame(n_weeks: int = 30) -> pd.DataFrame:
    rng = np.random.default_rng(0)
    dates = pd.date_range("2025-01-06", periods=n_weeks, freq="W-MON")
    return pd.DataFrame([{"date": d, "geo": g, "x1": SIZE[g] * rng.uniform(1, 2),
                          "x2": SIZE[g] * rng.uniform(1, 2), "y": SIZE[g] * rng.uniform(5, 6)}
                         for g in ("a", "b") for d in dates])


def _test(df: pd.DataFrame, geo: str = "a", channel: str = "x1", **change) -> dict:
    dates = sorted(df["date"].dt.strftime("%Y-%m-%d").unique())
    return {"channel": channel, "start_date": dates[T0], "weeks": WEEKS,
            "measured_weeks": MEASURED, "delta_x": {geo: DX}, "lift": -1.0, "sigma": 0.1,
            "experiment": "planted", **change}


def _built(df, tests, observe=True, pooled=False):
    from pymc_marketing import mmm as pmm
    extra = {}
    if pooled:   # geo pooling's scaling: per-geo target and per-geo channel maxima
        from pymc_marketing.mmm.scaling import DataDerivedScaling, Scaling
        extra["scaling"] = Scaling(target=DataDerivedScaling(method="max", dims=()),
                                   channel=DataDerivedScaling(method="max", dims=()))
    m = pmm.MMM(date_column="date", channel_columns=["x1", "x2"], target_column="y",
                adstock=pmm.GeometricAdstock(l_max=L_MAX), saturation=pmm.LogisticSaturation(),
                dims=("geo",), **extra)
    m.build_model(df.drop(columns=["y"]), df["y"])
    if tests is not None:
        pymc_export.add_experiment_likelihoods(m, tests, observe=observe)
    return m


def _at(m, outs, point):
    """``outs`` evaluated at ``point`` (a dict of the model's value
    variables). The random variables are replaced by their value variables
    first: compiled as they are, the graph draws them afresh and ignores the
    point."""
    import pytensor

    outs = m.model.replace_rvs_by_values(outs)
    f = pytensor.function(m.model.value_vars, outs, on_unused_input="ignore")
    return f(*[point[v.name] for v in m.model.value_vars])


def test_observe_off_builds_the_same_prediction_and_no_likelihood():
    """The planted check's uncalibrated arm reads the fit's prediction with
    observe=False: the same deterministic as the calibrated arm, and no
    observed term or potential for the experiment."""
    df = _frame()
    bare, on, off = _built(df, None), _built(df, [_test(df)]), _built(df, [_test(df)], False)
    assert [v.name for v in off.model.observed_RVs] == [v.name for v in bare.model.observed_RVs]
    assert [v.name for v in off.model.potentials] == [v.name for v in bare.model.potentials]
    assert [v.name for v in on.model.observed_RVs] == \
        [v.name for v in bare.model.observed_RVs] + ["experiment_0"]
    assert {v.name for v in off.model.free_RVs} == {v.name for v in on.model.free_RVs}
    # Its log-density is the bare model's: nothing about the test enters it.
    ip = bare.model.initial_point(random_seed=3)
    assert off.model.compile_logp()(ip) == pytest.approx(bare.model.compile_logp()(ip), rel=1e-12)
    assert on.model.compile_logp()(ip) != pytest.approx(bare.model.compile_logp()(ip), rel=1e-6)
    # The same prediction at the same parameter values.
    vals = {}
    for arm, m in (("on", on), ("off", off)):
        assert "experiment_0_lift" in [v.name for v in m.model.deterministics]
        vals[arm] = float(_at(m, [m.model["experiment_0_lift"]], ip)[0])
    assert vals["off"] == pytest.approx(vals["on"], rel=1e-12) and vals["on"] != 0


def _np_lift(df, geo, channel, alpha, lam, beta, x_scale, y_scale, weeks: slice) -> float:
    def adstock(x):
        w = alpha ** np.arange(L_MAX)
        w = w / w.sum()
        out = np.zeros_like(x)
        for lag in range(L_MAX):
            out[lag:] += w[lag] * x[:len(x) - lag]
        return out

    def sat(x):
        return beta * (1 - np.exp(-lam * x)) / (1 + np.exp(-lam * x))

    x = df[df["geo"] == geo].sort_values("date")[channel].to_numpy()
    cf = x.copy()
    cf[T0:T0 + WEEKS] -= DX
    return float(((sat(adstock(x / x_scale)) - sat(adstock(cf / x_scale))) * y_scale)[weeks].sum())


def _scale(da, geo, channel=None) -> float:
    """A scaler's value for the geo (and channel), whichever dims it has."""
    sel = {k: v for k, v in (("geo", geo), ("channel", channel)) if k in da.dims and v}
    return float(da.sel(**sel))


@pytest.mark.parametrize("geo, channel, pooled, train", [
    ("a", "x1", False, False), ("b", "x2", False, False), ("b", "x2", True, False),
    ("b", "x2", True, True)])
def test_prediction_matches_numpy_over_the_measured_weeks_only(geo, channel, pooled, train):
    """Geo b, channel x2 and per-geo scaling (geo pooling's) are checked as
    well as index 0: a mixed-up axis, geo, channel or scale gives another
    number. ``train`` builds on the first 24 weeks, as the holdout-scoring
    fit does: its scales come from those weeks, and numpy computes them from
    those weeks too. The adstock runs over the whole series, so carryover
    from spend before the test enters the prediction."""
    every = _frame()
    if train:
        # A peak in the last week (outside the 24 training weeks), so the
        # training weeks' maxima differ from every week's.
        last = (every["geo"] == geo) & (every["date"] == every["date"].max())
        every.loc[last, ["y", channel]] *= 2
    df = every[every["date"] < sorted(every["date"].unique())[24]] if train else every
    m = _built(df, [_test(df, geo, channel)], pooled=pooled)
    mod = m.model
    ip = mod.initial_point(random_seed=1)
    # A carryover of 0.7, so weeks after the measured window still differ.
    ip["adstock_alpha_logodds__"] = np.full_like(ip["adstock_alpha_logodds__"], np.log(0.7 / 0.3))
    got, A, Lm, B = _at(m, [mod["experiment_0_lift"], mod["adstock_alpha"].values,
                            mod["saturation_lam"].values, mod["saturation_beta"].values], ip)
    assert np.allclose(A, 0.7)          # the point is the one evaluated
    ch = [str(c) for c in mod.coords["channel"]].index(channel)
    gi = [str(g) for g in mod.coords["geo"]].index(geo)
    a, lam, beta = A[gi, ch], Lm[gi, ch], B[gi, ch]
    x_scale = _scale(m.scalers["_channel"], geo, channel)
    y_scale = _scale(m.scalers["_target"], geo)
    if pooled:   # the per-geo branch: geo b's scales differ from geo a's
        assert "geo" in m.scalers["_target"].dims
        assert y_scale != pytest.approx(_scale(m.scalers["_target"], "a"), rel=0.1)
        # Each fit scales by its own weeks' maxima (the training weeks' here).
        own = df[df["geo"] == geo]
        assert y_scale == pytest.approx(float(own["y"].max()), rel=1e-12)
        assert x_scale == pytest.approx(float(own[channel].max()), rel=1e-12)
        if train:
            assert m.xarray_dataset["_channel"].sizes["date"] == 24
            for col, s in (("y", y_scale), (channel, x_scale)):
                assert float(every.loc[every["geo"] == geo, col].max()) != \
                    pytest.approx(s, rel=1e-9), "the weeks must change the scale"
    want = _np_lift(df, geo, channel, a, lam, beta, x_scale, y_scale, slice(T0, T0 + MEASURED))
    full = _np_lift(df, geo, channel, a, lam, beta, x_scale, y_scale, slice(None))
    assert want < 0                                      # a cut lowers the outcome
    assert abs(full - want) > 0.01 * abs(want), "the test must tell the windows apart"
    assert float(got) == pytest.approx(want, rel=1e-9)
    assert [v.name for v in mod.observed_RVs][-1] == "experiment_0"


@pytest.mark.pymc
def test_a_tiny_fit_with_a_holdout_exports_the_experiment(tmp_path):
    """A real (tiny) fit through pymc_export.fit with a holdout: the holdout
    prediction swaps in other weeks' data, which the experiment's graph must
    survive, and experiment_record reads the posterior of the installed PyMC
    (a DataTree in PyMC 6), so a change of container can't break it
    silently."""
    import xarray as xr

    df = _frame()
    dates = sorted(df["date"].dt.strftime("%Y-%m-%d").unique())
    df.assign(date=df["date"].dt.strftime("%Y-%m-%d")).to_csv(tmp_path / "w.csv", index=False)
    cfg = {"csv_path": str(tmp_path / "w.csv"), "date_column": "date", "geo_column": "geo",
           "target_column": "y", "channel_columns": {"x1": "x1", "x2": "x2"},
           "model_spec": {"adstock": "geometric", "l_max": L_MAX, "saturation": "logistic"},
           "holdout": {"dates": [[dates[-6], dates[-1]]]},
           "experiment_calibration": [_test(df)],
           "sampling": {"draws": 10, "tune": 10, "chains": 1, "seed": 1}}
    mmm = pymc_export.fit(cfg)
    assert isinstance(mmm.idata["posterior"], (xr.DataTree, xr.Dataset))
    # The holdout prediction ran on the 6 held-out weeks with the experiment
    # in the scoring fit (before the fix: "SpecifyShape ... expected 4").
    preds = json.loads(mmm.idata.attrs[pymc_export.ATTR_HOLDOUT])["predictions"]
    assert [p["date"] for p in preds] == dates[-6:]
    assert all(np.isfinite(p["predicted"]) for p in preds)
    # The exported fit is on every week, so its experiment covers all 30.
    assert mmm.xarray_dataset["_channel"].sizes["date"] == len(dates)
    rows = pymc_export.experiment_record(mmm, 0.9)["experiments"]
    assert len(rows) == 1 and rows[0]["measured_lift"] == -1.0
    lo, hi = rows[0]["predicted_lift"]["ci"]
    assert np.isfinite(rows[0]["predicted_lift"]["median"]) and lo <= rows[0]["predicted_lift"]["median"] <= hi
    assert pymc_export.experiment_holdout_leak(mmm.idata.attrs) is None


def test_tests_are_checked_on_the_data_before_any_fit(tmp_path):
    """A test the holdout-scoring fit leaves out is checked before that fit
    samples; a non-identity link is refused."""
    df = _frame()
    for change, message in [({"delta_x": {"z": -0.1}}, "not in the data"),
                            ({"delta_x": {"a": 50.0}}, "negative spend")]:
        with pytest.raises(ValueError, match=message):
            pymc_export.check_experiments([_test(df, **change)], df, "date", "geo")
    pymc_export.check_experiments([_test(df), _test(df, "b", "x2")], df, "date", "geo")
    test, holdout_start = _overlapping(df)
    df.assign(date=df["date"].dt.strftime("%Y-%m-%d")).to_csv(tmp_path / "w.csv", index=False)
    cfg = {"csv_path": str(tmp_path / "w.csv"), "date_column": "date", "geo_column": "geo",
           "target_column": "y", "channel_columns": {"x1": "x1", "x2": "x2"},
           "holdout": {"dates": [[holdout_start, df["date"].max().strftime("%Y-%m-%d")]]},
           "experiment_holdout_overlap": True,
           "experiment_calibration": [{**test, "delta_x": {"z": -0.1}}],
           "sampling": {"draws": 10, "tune": 10, "chains": 1}}
    with pytest.raises(ValueError, match="not in the data"):
        pymc_export.fit(cfg)
    cfg["experiment_calibration"] = [_test(df)]
    cfg["model_spec"] = {"link": "log"}
    with pytest.raises(ValueError, match="identity link"):
        pymc_export.fit(cfg)


def test_rhat_leaves_out_only_constant_elements():
    """rhat_summary (extract_health's R-hat, and the planted check's):
    an element constant across draws is left out and listed; a NaN R-hat on
    a varying element is listed and fails the shared standard."""
    from types import SimpleNamespace

    import xarray as xr

    from rapid_mmm.health_rules import sampler_checks

    def fake(n_chains):
        rng = np.random.default_rng(0)
        a = rng.normal(size=(n_chains, 200, 2))
        a[..., 1] = 3.0                                    # constant across draws
        ds = xr.Dataset({"a": (("chain", "draw", "k"), a),
                         "b": (("chain", "draw"), rng.normal(size=(n_chains, 200)))})
        node = SimpleNamespace(to_dataset=lambda: ds)
        return SimpleNamespace(idata={"posterior": node},
                               model=SimpleNamespace(free_RVs=[SimpleNamespace(name="a"),
                                                               SimpleNamespace(name="b")]))

    two = pymc_export.rhat_summary(fake(2))
    assert two["r_hat_constant"] == ["a[1]"] and "r_hat_undefined" not in two
    assert two["max_r_hat_parameter"] in ("a", "b") and np.isfinite(two["max_r_hat"])
    one = pymc_export.rhat_summary(fake(1))                # one chain: R-hat undefined
    assert one["r_hat_constant"] == ["a[1]"]
    assert one["r_hat_undefined"] == ["a[0]", "b"] and "max_r_hat" not in one
    checks = sampler_checks({**one, "divergences": 0, "draws": 200})
    assert [c["status"] for c in checks
            if c["name"] == "Convergence (undefined R-hat)"] == ["FAIL"]


def test_errors():
    df = _frame()
    for change, message in [({"start_date": "2025-01-07"}, "not one of the data's weeks"),
                            ({"delta_x": {"z": -0.1}}, "not in the data"),
                            ({"delta_x": {"a": 50.0}}, "negative spend")]:
        with pytest.raises(ValueError, match=message):
            _built(df, [_test(df, **change)])
    dates = sorted(df["date"].dt.strftime("%Y-%m-%d").unique())
    with pytest.raises(ValueError, match="past the data's last week"):
        _built(df, [_test(df, start_date=dates[-2])])


def _overlapping(df):
    dates = sorted(df["date"].dt.strftime("%Y-%m-%d").unique())
    return _test(df, start_date=dates[-8 - 2], weeks=2, measured_weeks=3), dates[-8]


def test_a_test_overlapping_the_holdout_is_refused_by_fit(tmp_path):
    """The fit stops before sampling anything."""
    df = _frame()
    test, holdout_start = _overlapping(df)
    df.assign(date=df["date"].dt.strftime("%Y-%m-%d")).to_csv(tmp_path / "w.csv", index=False)
    cfg = {"csv_path": str(tmp_path / "w.csv"), "date_column": "date", "geo_column": "geo",
           "target_column": "y", "channel_columns": {"x1": "x1", "x2": "x2"},
           "holdout": {"dates": [[holdout_start, df["date"].max().strftime("%Y-%m-%d")]]},
           "experiment_calibration": [test], "sampling": {"draws": 10, "tune": 10, "chains": 1}}
    with pytest.raises(ValueError, match="overlap the holdout"):
        pymc_export.fit(cfg)


def test_the_opt_in_lets_it_in_and_marks_the_holdout_not_clean():
    df = _frame()
    test, holdout_start = _overlapping(df)
    dates = sorted(df["date"].dt.strftime("%Y-%m-%d").unique())
    with pytest.raises(ValueError, match="overlap the holdout"):
        pymc_export.experiments_in_holdout([test], dates, holdout_start, allow=False)
    flags = pymc_export.experiments_in_holdout([test], dates, holdout_start, allow=True)
    assert flags == [True]
    attrs = {pymc_export.ATTR_EXPERIMENTS: json.dumps({"tests": [test], "in_holdout": flags})}
    leak = pymc_export.experiment_holdout_leak(attrs)
    assert leak == pymc_export.EXPERIMENT_HOLDOUT_LEAK and leak.startswith("Not a clean holdout")
    # A test clear of the holdout leaves it clean.
    clear = [_test(df)]
    flags = pymc_export.experiments_in_holdout(clear, dates, holdout_start, allow=True)
    assert flags == [False]
    attrs = {pymc_export.ATTR_EXPERIMENTS: json.dumps({"tests": clear, "in_holdout": flags})}
    assert pymc_export.experiment_holdout_leak(attrs) is None


def test_calibration_lists_the_channel_as_calibrated():
    """An export calibrated only by an in-model test lists its channel."""
    block = {"experiments": [{"experiment": "planted", "channel": "x1", "measured_lift": -10.0,
                              "sigma": 1.0, "measured_weeks": 4,
                              "predicted_lift": {"median": -9.5, "ci": [-11.0, -8.0]}}],
             "experiments_method": "in model"}
    rec = with_experiments(calibration_record([]), block)
    assert list(rec["channels"]) == ["x1"] and rec["method"] == "in model"
    assert rec["channels"]["x1"][0]["in_model"]["predicted_lift"]["median"] == -9.5
