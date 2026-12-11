"""hb's R-hat follows the shared rule (health_rules.rhat_summary, as
PyMC-Marketing's): elements constant across draws are left out and listed,
and an undefined R-hat on a varying element fails health. Before
2026-12-11 hb skipped every non-finite R-hat, so a one-chain fit reported
R-hat 0.0 and passed.

The fast tests use hb's own ``diagnostics`` on arrays; the opt-in one
(pytest -m hb) fits hb with one chain and reads the export's health."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("arviz")

from rapid_mmm import hb_export  # noqa: E402
from rapid_mmm.health_rules import sampler_checks  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
UNDEFINED = "Convergence (undefined R-hat)"


def _status(h: dict) -> str:
    order = {"PASS": 0, "REVIEW": 1, "FAIL": 2}
    return max((c["status"] for c in sampler_checks(h)), key=order.get)


def _free(chains: int, rng) -> dict:
    """A varying parameter with two elements and a constant one."""
    return {"beta": rng.normal(size=(chains, 300, 2)),
            "fixed": np.full((chains, 300), 0.5)}


def test_one_chain_fails_health():
    rng = np.random.default_rng(0)
    d = hb_export.diagnostics(_free(1, rng), np.zeros((1, 300), dtype=bool))
    assert d["r_hat_undefined"] == ["beta[0]", "beta[1]"]
    assert d["r_hat_constant"] == ["fixed"]
    assert "max_r_hat" not in d
    assert _status(d) == "FAIL"
    assert UNDEFINED in [c["name"] for c in sampler_checks(d) if c["status"] == "FAIL"]


def test_a_varying_element_with_an_undefined_rhat_fails_beside_finite_ones():
    rng = np.random.default_rng(1)
    free = _free(4, rng)
    free["beta"][2, 10, 1] = np.nan          # one element's draws aren't all numbers
    d = hb_export.diagnostics(free, np.zeros((4, 300), dtype=bool))
    assert d["r_hat_undefined"] == ["beta[1]"]
    assert d["max_r_hat_parameter"] == "beta" and np.isfinite(d["max_r_hat"])
    assert _status(d) == "FAIL"


def test_four_healthy_chains_leave_out_only_the_constant_element():
    rng = np.random.default_rng(2)
    d = hb_export.diagnostics(_free(4, rng), np.zeros((4, 300), dtype=bool))
    assert d["r_hat_constant"] == ["fixed"] and "r_hat_undefined" not in d
    assert d["max_r_hat"] < 1.01 and _status(d) == "PASS"


@pytest.mark.hb
def test_a_one_chain_hb_fit_fails_health_in_its_export(tmp_path):
    if importlib.util.find_spec("pymc") is None:  # pragma: no cover
        pytest.skip("needs PyMC (pip install -e '.[hb]')")
    sys.path.insert(0, str(ROOT / "scripts"))
    import generate_hb_data as gen

    ds = gen.simulate(gen.RECOVERY_SEEDS["no_synergy"], n_geos=2, synergy=0.0)
    cfg = gen.write_dataset(ds, tmp_path / "data", interactions=(), sampling={
        "chains": 1, "draws": 60, "tune": 60, "target_accept": 0.95, "seed": 1, "cores": 1})
    hb_export.fit(cfg, tmp_path / "model", tmp_path / "data")
    data, post, meta, spec = hb_export.load_saved(tmp_path / "model")
    health = hb_export.extract(data, post, meta, spec, n_draws=20)["model_info"]["health"]
    assert health["r_hat_undefined"] and "max_r_hat" not in health
    assert health["status"] == "FAIL"
    assert UNDEFINED in [c["name"] for c in health["checks"] if c["status"] == "FAIL"]
