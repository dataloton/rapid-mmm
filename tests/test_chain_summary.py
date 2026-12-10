"""The per-chain block every exporter writes into model_info.json
(``chains``), and the knowledge base's chain symptoms reading it.

The planted case: four chains, chain 0 in one mode (long TV carryover, short
OLV) and chains 1-3 in the other, mixing well within each chain; then a stuck
chain (log-density far below the others). Each exporter's chain function is
run on it (hb on posterior arrays, PyMC-Marketing and Meridian on
InferenceData shaped as each saves it), so Meridian's part runs here too."""
from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from rapid_mmm import knowledge

np = pytest.importorskip("numpy")

ROOT = Path(__file__).resolve().parents[1]
BD = ROOT / "data" / "business_d"
CHANNELS = ["olv", "search", "tv"]
N_CHAINS, N_DRAWS = 4, 300


def _planted(stuck: bool = False):
    """(chain, draw, channel) carryover with two modes, (chain, draw) log
    density and divergences, and (chain, draw, channel) incremental outcome."""
    rng = np.random.default_rng(20261209)
    centre = np.array([[0.2, 0.05, 0.9]] + [[0.9, 0.05, 0.2]] * 3)       # chain 0 swapped
    carry = np.clip(centre[:, None, :] + rng.normal(0, 0.03, (N_CHAINS, N_DRAWS, 3)), 0, 1)
    lp = rng.normal(1000, 5, (N_CHAINS, N_DRAWS))
    if stuck:
        lp[2] -= 60                                                       # 12 sd below
    div = np.zeros((N_CHAINS, N_DRAWS), dtype=bool)
    div[1, :7] = True
    inc = np.stack([carry[..., 0] * 100, np.full((N_CHAINS, N_DRAWS), 50.0), carry[..., 2] * 200],
                   axis=-1)
    return carry, lp, div, inc


SPEND = [100.0, 10.0, 200.0]


def _check_block(block, *, carry, div=None, lp_kind=None):
    assert block["n_chains"] == N_CHAINS
    want = carry.mean(axis=1)
    for j, c in enumerate(CHANNELS):
        assert block["carryover"]["mean"][c] == pytest.approx(want[:, j].tolist(), abs=1e-4)
    assert block["roi"]["search"] == pytest.approx([5.0] * N_CHAINS)
    assert block["roi"]["tv"][0] > 0.85 and max(block["roi"]["tv"][1:]) < 0.25
    if div is not None:
        assert block["divergences"] == [0, 7, 0, 0]
    if lp_kind:
        assert lp_kind in block["log_density"]["kind"] and len(block["log_density"]["mean"]) == N_CHAINS
    # Small: numbers per chain, no draws.
    assert len(json.dumps(block)) < 2000


def _idata(carry, lp, div, alpha_name, lp_name, channel_dim, channels=CHANNELS):
    """Posterior and sample_stats as the saved models load here: an xarray
    DataTree (ArviZ 1.x), which ArviZ 0.x's InferenceData mirrors."""
    xr = pytest.importorskip("xarray")
    cd = {"chain": range(N_CHAINS), "draw": range(N_DRAWS)}
    post = xr.Dataset({alpha_name: (("chain", "draw", channel_dim), carry)},
                      coords={**cd, channel_dim: channels})
    stats = xr.Dataset({lp_name: (("chain", "draw"), lp), "diverging": (("chain", "draw"), div)},
                       coords=cd)
    return xr.DataTree.from_dict({"posterior": post, "sample_stats": stats})


def _model_info(block, r_hat=1.4):
    return {"health": {"max_r_hat": r_hat}, "chains": block}


def test_pymc_marketing_block_on_planted_modes():
    from rapid_mmm.pymc_export import pymc_chains

    carry, lp, div, inc = _planted()
    idata = _idata(carry, lp, div, "adstock_alpha", "lp", "channel")
    block = pymc_chains(idata, CHANNELS, inc.reshape(-1, 3), SPEND)
    _check_block(block, carry=carry, div=div, lp_kind="sample_stats.lp")
    res = knowledge.check("stuck-chain-or-competing-modes", _model_info(block))
    assert res["kind"] == "competing_modes" and set(res["values"]["split"]) == {"olv", "tv"}
    assert "mixing assumed" in res["detail"]
    assert res["values"]["roi_by_chain"]["tv"] == block["roi"]["tv"]


def test_meridian_block_on_planted_modes():
    from rapid_mmm.meridian_export import meridian_chains

    carry, lp, div, inc = _planted()
    # Meridian's alpha_m holds paid media only; a channel without it (RF)
    # is left out of carryover, not written as NaN.
    idata = _idata(carry[..., [0, 2]], lp, div, "alpha_m", "target_log_prob", "media_channel",
                   channels=["olv", "tv"])
    mmm = SimpleNamespace(inference_data=idata)
    block = meridian_chains(mmm, CHANNELS, inc.reshape(-1, 3), np.array(SPEND))
    assert set(block["carryover"]["mean"]) == {"olv", "tv"}
    assert block["divergences"] == [0, 7, 0, 0]
    assert "target_log_prob" in block["log_density"]["kind"]
    json.dumps(block, allow_nan=False)
    res = knowledge.check("stuck-chain-or-competing-modes", _model_info(block))
    assert res["kind"] == "competing_modes"


def test_hb_block_on_planted_modes():
    from rapid_mmm.hb_export import hb_chains

    carry, lp, div, inc = _planted()
    post = {"alpha": carry.reshape(-1, 3)}                     # load_saved flattens chain-major
    keep = np.sort(np.random.default_rng(1).choice(N_CHAINS * N_DRAWS, 400, replace=False))
    flat_inc = inc.reshape(-1, 3)[keep]
    roi = {c: flat_inc[:, c] / SPEND[c] for c in range(3)}
    meta = {"diagnostics": {"divergences_by_chain": [0, 7, 0, 0]}}
    block = hb_chains(post, meta, {"sampling": {"chains": N_CHAINS}}, CHANNELS, keep,
                      lp.reshape(-1)[keep], roi)
    _check_block(block, carry=carry, div=div, lp_kind="log-likelihood")
    assert block["roi_draws"] == "the exported draws"
    # A fit from before v0.9.1 recorded no per-chain divergences: left out.
    old = hb_chains(post, {"diagnostics": {}}, {"sampling": {"chains": N_CHAINS}}, CHANNELS, keep,
                    lp.reshape(-1)[keep], roi)
    assert "divergences" not in old


def test_symptoms_read_the_block_stuck_swap_and_quiet():
    from rapid_mmm.export_common import chain_summary

    carry, lp, div, inc = _planted(stuck=True)
    block = chain_summary(N_CHAINS, CHANNELS, roi=inc / np.array(SPEND), carryover=carry,
                          carryover_parameter="alpha", log_density=lp, log_density_kind="test",
                          divergences=div)
    stuck = knowledge.check("stuck-chain-or-competing-modes", _model_info(block))
    assert stuck["kind"] == "stuck_chain" and stuck["values"]["stuck_chain"] == 2
    checks = {"correlation": {"within_geo": {"olv_spend": {"tv_spend": 0.57}}}}
    swap = knowledge.check("collinear-channels-swap-a-brand-effect", _model_info(block), checks)
    assert swap["fired"] and swap["values"]["swaps"][0]["pair"] == ["olv", "tv"]
    # One mode in every chain: no split and no swap.
    one = chain_summary(N_CHAINS, CHANNELS, carryover=np.repeat(carry[1:2], N_CHAINS, axis=0),
                        log_density=np.repeat(lp[:1], N_CHAINS, axis=0), log_density_kind="test")
    res = knowledge.check("stuck-chain-or-competing-modes", _model_info(one))
    assert res["fired"] and res["kind"] == "unmixed"          # R-hat says so; nothing to explain it
    assert not knowledge.check("stuck-chain-or-competing-modes", _model_info(one, 1.01))["fired"]
    assert not knowledge.check("collinear-channels-swap-a-brand-effect", _model_info(one), checks)["fired"]


def test_chain_summary_rejects_the_wrong_chain_count():
    from rapid_mmm.export_common import chain_summary, chains_first

    with pytest.raises(ValueError, match="chains"):
        chain_summary(3, CHANNELS, carryover=np.zeros((4, 10, 3)))
    with pytest.raises(ValueError, match="split"):
        chains_first(np.zeros(10), 4)


def _local(path):
    """Model binaries are git-ignored: skip, don't fail, where they aren't (CI)."""
    if not path.exists():
        pytest.skip(f"{path.relative_to(BD.parent.parent).as_posix()} is git-ignored and not in this checkout")
    return path


def test_business_d_fits_read_through_the_block():
    """The real evidence, now read from the block the exporters write:
    PyMC-Marketing's stuck chain and hb's competing modes on business D."""
    az = pytest.importorskip("arviz")
    pytest.importorskip("pymc")
    from rapid_mmm import hb_export
    from rapid_mmm.pymc_export import pymc_chains

    idata = az.from_netcdf(_local(BD / "pymc_before" / "pymc_model.nc"))
    chans = [str(c) for c in idata.posterior["adstock_alpha"].coords["channel"].values]
    n = idata.posterior.sizes["chain"] * idata.posterior.sizes["draw"]
    block = pymc_chains(idata, chans, np.ones((n, len(chans))), [1.0] * len(chans))
    health = json.loads((BD / "pymc_before" / "model_info.json").read_text(encoding="utf-8"))["health"]
    stuck = knowledge.check("stuck-chain-or-competing-modes", {"health": health, "chains": block})
    assert stuck["kind"] == "stuck_chain" and stuck["values"]["stuck_chain"] == 0

    data, post, meta, spec = hb_export.load_saved(_local(BD / "hb_fit" / "hb_model" / "posterior.npz").parent)
    info = hb_export.extract(data, post, meta, spec, n_draws=100)["model_info"]
    modes = knowledge.check("stuck-chain-or-competing-modes", info)
    assert modes["kind"] == "competing_modes" and set(modes["values"]["split"]) == {"olv", "tv"}
    assert info["chains"]["carryover"]["mean"]["tv"][0] > 0.9


def test_identified_r_hat_sees_through_a_planted_level_trade_off():
    """Business D plan point 11C: four chains shift mu_t by a constant and
    every region's tau_g the other way. Raw R-hat on mu_t is high; R-hat on
    mu_t + tau_g and on ROI stays near 1. A real split still shows."""
    np = pytest.importorskip("numpy")
    from rapid_mmm import meridian_export as mx
    from rapid_mmm.export_common import split_r_hat

    rng = np.random.default_rng(3)
    shift = np.array([-1.16, -0.75, -1.20, -1.03])[:, None]            # per chain
    mu = rng.normal(0, 0.02, (4, 500, 6)) + shift[:, :, None]
    tau = rng.normal(0, 0.02, (4, 500, 5)) - shift[:, :, None] + np.linspace(-0.5, 0.5, 5)
    roi = rng.lognormal(0, 0.1, (4, 500, 3))
    got = mx.identified_r_hat({"mu_t": mu, "tau_g": tau, "roi_m": roi})
    assert got["mu_t"] > 5
    assert got["mu_t_plus_tau_g"] < 1.01 and got["roi_m"] < 1.01
    split_roi = roi.copy()
    split_roi[0] += 1.0                                                 # one chain elsewhere
    assert split_r_hat(split_roi) > 1.5
    assert mx.identified_r_hat({"beta": roi}) is None


def test_meridian_block_without_target_log_prob_says_so():
    """Meridian 2.2.2's saved models (business D and E, cloud round
    2026-12-10) have no target_log_prob: the block says log-density is
    missing, and modes are still read from carryover."""
    from rapid_mmm.meridian_export import LOG_DENSITY_MISSING, meridian_chains

    carry, lp, div, inc = _planted()
    idata = _idata(carry[..., [0, 2]], lp, div, "alpha_m", "accept_ratio", "media_channel",
                   channels=["olv", "tv"])
    block = meridian_chains(SimpleNamespace(inference_data=idata), CHANNELS, inc.reshape(-1, 3),
                            np.array(SPEND))
    assert "log_density" not in block or not (block["log_density"] or {}).get("mean")
    assert block["log_density_missing"] == LOG_DENSITY_MISSING
    assert knowledge.check("stuck-chain-or-competing-modes", _model_info(block))["kind"] == "competing_modes"
