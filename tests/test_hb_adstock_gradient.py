"""hb's adstock weights have a finite gradient when alpha underflows to 0.

On business D an hb chain drove an adstock alpha's log-odds to about -750,
where the sigmoid is exactly 0. The gradient of alpha ** arange(l_max) then
evaluates 0 ** -1 at lag 0; PyTensor without a C compiler (this laptop)
runs it as Python floats and raises ZeroDivisionError, killing the chain.
"""

from __future__ import annotations

import pytest

pt = pytest.importorskip("pytensor.tensor")
np = pytest.importorskip("numpy")

from rapid_mmm.hb_export import adstock_weights  # noqa: E402


def test_adstock_weight_gradient_is_finite_at_alpha_zero():
    import pytensor

    logodds = pt.vector("logodds")
    alpha = pt.sigmoid(logodds)
    w = adstock_weights(pt, alpha, 13)
    target = (w * np.arange(13)[None, :]).sum()
    f = pytensor.function([logodds], [w, pytensor.grad(target, logodds)])
    weights, grad = f(np.array([-750.0, 0.0, 750.0]))
    assert np.isfinite(grad).all()
    assert np.allclose(weights.sum(axis=1), 1.0)
    assert weights[0, 0] == pytest.approx(1.0)        # no carryover
    assert np.allclose(weights[2], 1 / 13)             # alpha 1: flat


def test_clipping_leaves_ordinary_alphas_alone():
    a = np.array([1e-6, 0.1, 0.5, 0.9, 1.0])
    w = adstock_weights(np, a, 8)
    raw = a[:, None] ** np.arange(8)[None, :]
    assert np.array_equal(w, raw / raw.sum(axis=1)[:, None])
