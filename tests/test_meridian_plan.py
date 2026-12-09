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
        assert np.dtype(dist.dtype.as_numpy_dtype) == np.dtype(backend.np_float_dtype) == np.float64
        means = np.asarray(dist.mean(), dtype=float).reshape(-1)
        assert means.shape == (len(channels),)
        for c, m in zip(channels, means):
            assert m == pytest.approx(EXPECTED_MEAN.get(c, DIGITAL_MEAN), abs=0.01), c
