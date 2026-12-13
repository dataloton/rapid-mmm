"""hb's in-model experiment (v0.11 phase 2), without sampling (needs numpy).

The prediction is checked against the simulator's own functions with its
true parameters (scripts/generate_hb_data.py: adstock, logistic, the
synergy term), never against hb's code. The registry route is checked on
business E's TV go-dark record.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import generate_hb_data as gen  # noqa: E402

from rapid_mmm import calibrate, hb_export, registry  # noqa: E402

TEST_GEO, T0, WEEKS, MEASURED = "north", 40, 6, 9


@pytest.fixture(scope="module")
def sim(tmp_path_factory):
    folder = tmp_path_factory.mktemp("hb_experiment")
    ds = gen.simulate(5, n_geos=3, synergy=0.06)
    cfg = gen.write_dataset(ds, folder)
    return ds, cfg, folder


def _search(ds, geo_i):
    return np.array([r["search_spend"] for r in ds["rows"] if r["region"] == gen.GEO_NAMES[geo_i]])


def _experiment(ds, dx):
    return {"channel": "search", "start_date": ds["dates"][T0], "weeks": WEEKS,
            "measured_weeks": MEASURED, "delta_x": {TEST_GEO: dx}, "lift": -1.0, "sigma": 1.0,
            "experiment": "planted"}


def _true_params(ds, data):
    """The simulator's parameters in hb's units: hb's beta is in units of a
    geo's training-weeks mean outcome, the simulator's in units of its size."""
    inn = ds["internal"]
    chans = data["channels"]
    order = [gen.GEO_NAMES.index(g) for g in data["geos"]]   # hb sorts geos
    size = inn["size"][order]
    beta = np.stack([inn["beta_g"][c][order] * size / data["ymean"] for c in chans],
                    axis=1)                                                      # G,C
    gamma = np.array([inn["synergy"]])   # replaced per geo where a test compares it
    return {"alpha": np.array([inn["alpha"][c] for c in chans]),
            "lam": np.array([inn["lam"][c] for c in chans]),
            "beta": beta, "gamma": gamma}


def _sim_sats(ds, data):
    """(C,G,T) saturated series from the simulator's own code (creative
    weights included), in hb's channel order."""
    inn = ds["internal"]
    rows = ds["rows"]
    G = len(data["geos"])
    out = []
    for c in data["channels"]:
        cols = [k for k, (ch, _) in ds["columns"].items() if ch == c]
        spend = {k: np.array([[r[k] for r in rows if r["region"] == g] for g in data["geos"]])
                 for k in cols}
        total = sum(spend.values())
        scale = total.mean(axis=1, keepdims=True)
        if c in gen.CREATIVES:
            eff = sum(inn["weights"][ds["columns"][k][1]] * gen.adstock(spend[k], inn["alpha"][c])
                      for k in cols)
        else:
            eff = gen.adstock(total, inn["alpha"][c])
        out.append(gen.logistic(eff / scale, inn["lam"][c]))
    assert out[0].shape[0] == G
    return np.stack(out)


def test_prediction_matches_the_simulator(sim):
    ds, cfg, folder = sim
    g = gen.GEO_NAMES.index(TEST_GEO)
    actual = _search(ds, g)
    dx = -0.5 * actual[T0:T0 + WEEKS].mean()
    cfg = {**cfg, "experiment_calibration": [_experiment(ds, dx)]}
    spec = hb_export.parse_hb_config(cfg, folder)
    data = hb_export.prepare(spec, hb_export.read_panel(spec))
    params = _true_params(ds, data)
    # gamma in hb's units: per geo the simulator's synergy is size * synergy,
    # hb's is ymean * gamma; with one gamma for all geos they differ per geo,
    # so compare one geo at a time below with that geo's gamma.
    sats = _sim_sats(ds, data)
    gi = data["geos"].index(TEST_GEO)
    params["gamma"] = np.array([ds["internal"]["synergy"] * ds["internal"]["size"][g]
                                / data["ymean"][gi]])
    got = hb_export.experiment_lift(np, data, params, data["experiments"][0], sats)

    # Independent: the simulator's adstock and logistic on the search series
    # with and without the change, over the measured weeks.
    inn = ds["internal"]
    cf = actual.copy()
    cf[T0:T0 + WEEKS] -= dx
    scale = actual.mean()
    s_act = gen.logistic(gen.adstock(actual[None, :], inn["alpha"]["search"]) / scale,
                         inn["lam"]["search"])[0]
    s_cf = gen.logistic(gen.adstock(cf[None, :], inn["alpha"]["search"]) / scale,
                        inn["lam"]["search"])[0]
    w = slice(T0, T0 + MEASURED)
    tv = sats[data["channels"].index("tv"), gi]
    want = (inn["size"][g] * (inn["beta_g"]["search"][g] + inn["synergy"] * tv[w])
            * (s_act[w] - s_cf[w])).sum()
    assert want < 0   # a cut in search lowers revenue
    assert got == pytest.approx(want, rel=1e-9)


def test_the_model_graph_gives_the_same_prediction(sim):
    """The PyTensor expression the model observes, evaluated at fixed
    parameters, equals the numpy one, synergy branch included."""
    pt = pytest.importorskip("pytensor.tensor")
    ds, cfg, folder = sim
    actual = _search(ds, gen.GEO_NAMES.index(TEST_GEO))
    cfg = {**cfg, "experiment_calibration": [_experiment(ds, -0.5 * actual[T0:T0 + WEEKS].mean())]}
    spec = hb_export.parse_hb_config(cfg, folder)
    data = hb_export.prepare(spec, hb_export.read_panel(spec))
    params = _true_params(ds, data)
    sats = _sim_sats(ds, data)
    want = hb_export.experiment_lift(np, data, params, data["experiments"][0], sats)
    got = hb_export.experiment_lift(pt, data, {k: pt.as_tensor(v) for k, v in params.items()},
                                    data["experiments"][0], pt.as_tensor(sats)).eval()
    assert float(got) == pytest.approx(float(want), rel=1e-9)


def test_prediction_needs_the_saturated_series_with_a_synergy(sim):
    ds, cfg, folder = sim
    cfg = {**cfg, "experiment_calibration": [_experiment(ds, -100.0)]}
    spec = hb_export.parse_hb_config(cfg, folder)
    data = hb_export.prepare(spec, hb_export.read_panel(spec))
    with pytest.raises(ValueError, match="saturated series"):
        hb_export.experiment_lift(np, data, _true_params(ds, data), data["experiments"][0])


@pytest.mark.parametrize("change, message", [
    ({"channel": "tv"}, "creative columns"),
    ({"start_date": "2026-01-01"}, "not one of the data's weeks"),
    ({"start_date": "__last__"}, "past the data's last week"),
    ({"delta_x": {TEST_GEO: 1e9}}, "negative spend"),
    ({"delta_x": {"atlantis": -10.0}}, "not in the data"),
])
def test_experiment_errors(sim, change, message):
    ds, cfg, folder = sim
    t = {**_experiment(ds, -100.0), **change}
    if t["start_date"] == "__last__":
        t["start_date"] = ds["dates"][-3]
    spec = hb_export.parse_hb_config({**cfg, "experiment_calibration": [t]}, folder)
    with pytest.raises(ValueError, match=message):
        hb_export.prepare(spec, hb_export.read_panel(spec))


def _holdout_test(ds):
    """A test whose last measured week is the holdout's first."""
    start = len(ds["dates"]) - 8 - 2          # the simulator's holdout is the last 8 weeks
    return {**_experiment(ds, -100.0), "start_date": ds["dates"][start], "weeks": 2,
            "measured_weeks": 3}


def test_a_test_overlapping_the_holdout_is_refused_by_default(sim):
    ds, cfg, folder = sim
    assert ds["holdout"]["dates"][0][0] == ds["dates"][-8]
    spec = hb_export.parse_hb_config({**cfg, "experiment_calibration": [_holdout_test(ds)]}, folder)
    with pytest.raises(ValueError, match="overlap the holdout"):
        hb_export.prepare(spec, hb_export.read_panel(spec))


def test_the_opt_in_marks_the_holdout_not_clean(sim):
    ds, cfg, folder = sim
    spec = hb_export.parse_hb_config({**cfg, "experiment_calibration": [_holdout_test(ds)],
                                      "experiment_holdout_overlap": True}, folder)
    data = hb_export.prepare(spec, hb_export.read_panel(spec))
    assert data["experiments"][0]["in_holdout"]
    health = hb_export.holdout_health(spec, data)
    assert health["holdout_leak"] == hb_export.EXPERIMENT_HOLDOUT_LEAK
    assert health["holdout_leak"].startswith("Not a clean holdout")
    # A test clear of the holdout leaves it clean, flag or not.
    spec = hb_export.parse_hb_config({**cfg, "experiment_calibration": [_experiment(ds, -100.0)],
                                      "experiment_holdout_overlap": True}, folder)
    data = hb_export.prepare(spec, hb_export.read_panel(spec))
    assert "holdout_leak" not in hb_export.holdout_health(spec, data)
    with pytest.raises(ValueError, match="true or false"):
        hb_export.parse_hb_config({**cfg, "experiment_holdout_overlap": "yes"}, folder)


def test_config_errors(sim):
    ds, cfg, folder = sim
    for change, message in [({"sigma": 0}, "sigma positive"), ({"measured_weeks": 2}, ">= weeks"),
                            ({"delta_x": {TEST_GEO: 0}}, "changes no geo"),
                            ({"channel": "radio"}, "unknown channel")]:
        t = {**_experiment(ds, -100.0), **change}
        with pytest.raises(ValueError, match=message):
            hb_export.parse_hb_config({**cfg, "experiment_calibration": [t]}, folder)


def test_registry_route_gives_e_tv_as_an_in_model_experiment(tmp_path):
    cfg_path = ROOT / "data" / "business_e" / "configs" / "hb.json"
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    cfg["calibration_method"] = calibrate.EXPERIMENT_LIKELIHOOD
    cfg["experiments"] = "../experiments"   # hb.json is the uncalibrated config (false)
    out, rec = calibrate.pull_for_fit("hb", cfg, cfg_path, tmp_path / "export")
    tv = [t for t in out["experiment_calibration"] if t["channel"] == "tv"]
    r = registry.get(ROOT / "data" / "business_e" / "experiments", "e-tv-go-dark-atlantic")
    assert tv == [{"channel": "tv", "start_date": "2026-07-20", "weeks": 8, "measured_weeks": 10,
                   "delta_x": {"atlantic": -6832.16}, "lift": -177364.0,
                   "sigma": registry.calibration_se(r["lift"]),
                   "experiment": "e-tv-go-dark-atlantic", "revision": r["revision"]}]
    assert not out.get("calibration"), "the lift-test rows must not be added as well"
    assert rec["mode"] == calibrate.EXPERIMENT_LIKELIHOOD
    assert "e-tv-go-dark-atlantic" in {u["id"] for u in rec["used"]}
