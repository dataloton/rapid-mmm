"""Prior ROI draws in the exporters (Phase 3 decision 4): sampled from each
fit's priors with no refit, and read exactly as the posterior's ROI is.
Round 2 (R4): 1,000 prior and 1,000 posterior ROI draws, for contraction.

The saved fits are git-ignored: tests that need one skip without it. hb's
run only with ``pytest -m hb``. Meridian's are in test_meridian_fit.py
(``pytest -m meridian``)."""

import json
import math
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")

ROOT = Path(__file__).resolve().parent.parent
HB = {"business_d": "hb_plan", "business_e": "hb_fit"}
PYMC = {"business_d": "pymc_plan", "business_e": "pymc_fit"}


def _need(path: Path):
    if not path.exists():
        pytest.skip(f"{path.relative_to(ROOT)} is a git-ignored saved fit, not here")


def _log_width(xs):
    logs = np.log([x for x in xs if x > 0])
    return float(np.quantile(logs, 0.95) - np.quantile(logs, 0.05))


MERIDIAN = ("business_d/meridian_plan_11c", "business_e/meridian_fit", "business_e/meridian_calibrated")


@pytest.mark.parametrize("folder", MERIDIAN)
def test_meridian_exports_record_each_channels_roi_prior(folder):
    """Re-exported in the cloud: every channel's roi_m prior family, with
    mu and sigma where it is LogNormal (the contraction then uses sigma)."""
    block = json.loads((ROOT / "data" / folder / "model_info.json").read_text(encoding="utf-8"))["prior_roi"]
    assert set(block["roi_prior"]) == set(block["channels"])
    for c, p in block["roi_prior"].items():
        assert p["distribution"] == "LogNormal" and p["sigma"] > 0, (c, p)


@pytest.mark.parametrize("folder", [f"{b}/{m}" for engine in (HB, PYMC) for b, m in engine.items()]
                         + list(MERIDIAN))
def test_committed_exports_carry_prior_draws_on_the_posteriors_count(folder):
    from rapid_mmm.results import MMMResults

    d = ROOT / "data" / folder
    info = json.loads((d / "model_info.json").read_text(encoding="utf-8"))
    block = info["prior_roi"]
    res = MMMResults.load(d)
    # Round 2 R4: hb and PyMC-Marketing carry 1,000 prior and 1,000 posterior
    # draws; Meridian's still have the export's 200 until the cloud re-export.
    n = 200 if folder in MERIDIAN else 1000
    assert block["draws"] == n and res.n_draws == 200
    assert block["roi_definition"] == "switch_off" and block["method"]
    assert set(block["channels"]) == set(res.channels)
    for c, draws in block["channels"].items():
        assert len(draws) == n and all(math.isfinite(x) for x in draws), c
        assert draws != res.roi_draws(c), c                       # the prior, not the posterior
    if folder not in MERIDIAN:
        assert block["posterior_draws"] == 1000 and block["posterior_method"]
        for c, draws in block["posterior"].items():
            assert len(draws) == 1000 and all(math.isfinite(x) for x in draws), c
            assert draws != block["channels"][c], c
            # the same posterior: its median within the export's 90% interval
            lo, hi = res.channel_roi(c)["roi_ci"]
            assert lo <= float(np.median(draws)) <= hi, c


@pytest.mark.parametrize("folder", ["business_d/hb_plan", "business_d/pymc_plan",
                                    "hb/hb_sample"])          # hb_sample has a synergy
def test_roi_draws_are_the_draws_behind_the_roi_interval(folder):
    """MMMResults.roi_draws (the posterior side of the contraction) gives
    channel_roi's interval: switch-off, synergy included where there is one."""
    from rapid_mmm.results import MMMResults

    res = MMMResults.load(ROOT / "data" / folder)
    for c in res.channels:
        assert res._ci(res.roi_draws(c)) == pytest.approx(res.channel_roi(c)["roi_ci"], rel=1e-12), c


# ------------------------------------------------------------------ hb

@pytest.mark.hb
@pytest.mark.parametrize("business", sorted(HB))
def test_hb_roi_draws_of_the_posterior_match_the_export(business):
    """The path the prior draws take (extract, then MMMResults) gives the
    committed export's posterior ROI draws when fed the posterior."""
    from rapid_mmm import hb_export as hx
    from rapid_mmm.results import MMMResults

    d = ROOT / "data" / business / HB[business]
    _need(d / "hb_model" / "posterior.npz")
    data, post, meta, spec = hx.load_saved(d / "hb_model")
    res = MMMResults.load(d)
    got = hx.roi_draws_of(data, post, meta, spec, res.n_draws, 0)
    for c in res.channels:
        assert got[c] == pytest.approx(res.roi_draws(c), rel=1e-6), c


@pytest.mark.hb
def test_hb_prior_roi_samples_the_priors():
    from rapid_mmm import hb_export as hx

    d = ROOT / "data/business_d/hb_plan"
    _need(d / "hb_model" / "posterior.npz")
    data, post, meta, spec = hx.load_saved(d / "hb_model")
    block = hx.prior_roi(data, post, meta, spec, 50, seed=3)
    assert block["draws"] == 50 and set(block["channels"]) == set(data["channels"])
    for c, draws in block["channels"].items():
        assert len(draws) == 50 and all(math.isfinite(x) for x in draws)
        assert _log_width(draws) > 1.0, c                         # priors are wide


# --------------------------------------------------------- PyMC-Marketing

@pytest.mark.parametrize("business", sorted(PYMC))
def test_pymc_incrementality_on_a_given_idata_matches_the_export(business):
    """Handing Incrementality an idata (how the prior draws are read) gives
    the committed export's posterior ROI draws when that idata is the fit's."""
    pytest.importorskip("pymc_marketing")
    from pymc_marketing.mmm.incrementality import Incrementality

    from rapid_mmm import pymc_export as px
    from rapid_mmm.results import MMMResults

    d = ROOT / "data" / business / PYMC[business]
    _need(d / "pymc_model.nc")
    mmm = px.load_model(d / "pymc_model.nc")
    channels = [str(c) for c in mmm.channel_columns]
    base = px.increment(Incrementality(model=mmm, idata=mmm.idata.copy()), 0.0, channels,
                        px._custom_dims(mmm))
    keep = json.loads((d / "model_info.json").read_text(encoding="utf-8"))["notes"]["exported_draw_indices"]
    res = MMMResults.load(d)
    for j, c in enumerate(channels):
        spend = res._channel(c).spend
        assert list(base[keep, j] / spend) == pytest.approx(res.roi_draws(c), rel=1e-6), c


@pytest.mark.parametrize("business", sorted(PYMC))
def test_pymc_posterior_subset_path_matches_the_export(business):
    """The contraction's posterior draws (posterior_subset, then the same
    Incrementality read) give the export's own draws at its draw count and seed."""
    pytest.importorskip("pymc_marketing")
    from rapid_mmm import pymc_export as px
    from rapid_mmm.results import MMMResults

    d = ROOT / "data" / business / PYMC[business]
    _need(d / "pymc_model.nc")
    mmm = px.load_model(d / "pymc_model.nc")
    res = MMMResults.load(d)
    got = px._roi_on(mmm, px.posterior_subset(mmm.idata.posterior, res.n_draws, 0),
                     [str(c) for c in mmm.channel_columns])
    for c in res.channels:
        assert got[c] == pytest.approx(res.roi_draws(c), rel=1e-6), c


def test_pymc_prior_roi_samples_the_priors():
    pytest.importorskip("pymc_marketing")
    from rapid_mmm import pymc_export as px

    d = ROOT / "data/business_d/pymc_plan"
    _need(d / "pymc_model.nc")
    mmm = px.load_model(d / "pymc_model.nc")
    n_post = mmm.idata.posterior.sizes["draw"]
    block = px.prior_roi(mmm, 50, seed=3)
    assert block["draws"] == 50
    assert mmm.idata.posterior.sizes["draw"] == n_post            # the fit is untouched
    for c, draws in block["channels"].items():
        assert len(draws) == 50 and all(math.isfinite(x) for x in draws)
        assert _log_width(draws) > 1.0, c
