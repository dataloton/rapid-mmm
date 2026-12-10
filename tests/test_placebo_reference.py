"""The v0.10.0 null-posterior rewrite against the v0.9 implementation.

``reference_null_posterior`` is v0.9's grid loop, kept verbatim as the
reference: it sums every window's log-likelihood at every grid cell. The
rewrite regroups the same sum per tau. Each design's real placebo folds
(different channels, window lengths, fold strategies and seeds on business
C) go through both, which must agree to 1e-12.
"""

from __future__ import annotations

import math
from pathlib import Path

import pytest

from rapid_mmm import placebo
from rapid_mmm.design import design_experiment
from rapid_mmm.geo_data import load_workspace_panel
from rapid_mmm.models import ModelSet, read_models_json

DATA = Path(__file__).resolve().parent.parent / "data"
TOL = 1e-12


def reference_null_posterior(means, sds, prior_scale=None, grid=240, weight=1.0):
    """v0.9's ``placebo.null_posterior``, unchanged."""
    _norm_logpdf, _sd, _mean, _summ = (placebo._norm_logpdf, placebo._sd, placebo._mean,
                                       placebo._summ)
    if not 0 < weight <= 1:
        raise ValueError("weight must be in (0, 1]")
    m = [float(v) for v in means]
    s = [max(float(v), 1e-9) for v in sds]
    if len(m) != len(s) or len(m) < 2:
        raise ValueError("need at least two placebo folds, each with a mean and an sd")
    sd_hat = _sd(m)
    if prior_scale is None:
        prior_scale = 2.0 * (sd_hat if sd_hat > 0 else _mean(s))
    mu_half = abs(_mean(m)) + 6.0 * max(prior_scale, max(s))
    tau_max = 5.0 * prior_scale
    mus = [-mu_half + 2 * mu_half * (i + 0.5) / grid for i in range(grid)]
    taus = [tau_max * (j + 0.5) / grid for j in range(grid)]
    logw = []
    for mu in mus:
        lp_mu = _norm_logpdf(mu, 0.0, prior_scale)
        row = []
        for tau in taus:
            lp = lp_mu + math.log(2.0) + _norm_logpdf(tau, 0.0, prior_scale)  # half-normal
            for mj, sj in zip(m, s):
                lp += weight * _norm_logpdf(mj, mu, math.sqrt(tau * tau + sj * sj))
            row.append(lp)
        logw.append(row)
    top = max(max(r) for r in logw)
    cells, total = [], 0.0
    for i, mu in enumerate(mus):
        for j, tau in enumerate(taus):
            w = math.exp(logw[i][j] - top)
            if w > 1e-12:
                cells.append((mu, tau, w))
                total += w
    cells = [(mu, tau, w / total) for mu, tau, w in cells]
    return {"cells": cells, "mu_step": 2 * mu_half / grid, "tau_step": tau_max / grid,
            "prior_scale": prior_scale,
            "mu": _summ([(c[0], c[2]) for c in cells]),
            "tau": _summ([(c[1], c[2]) for c in cells])}


def _flat(x):
    if isinstance(x, dict):
        return [z for k in sorted(x) for z in _flat(x[k])]
    if isinstance(x, (list, tuple)):
        return [z for y in x for z in _flat(y)]
    return [float(x)]


def _close(a, b):
    """Relative 1e-12 for every summary number (absolute for values near 0)."""
    fa, fb = _flat(a), _flat(b)
    assert len(fa) == len(fb)
    return max(abs(p - q) / max(abs(p), 1.0) for p, q in zip(fa, fb))


DESIGNS = [  # channel, weeks, fold strategy, seed
    ("tv", 8, "all", 0), ("tv", 8, "random", 0), ("tv", 4, "all", 3),
    ("search", 8, "all", 1), ("search", 6, "random", 2), ("social", 8, "all", 5),
    ("social", 12, "random", 7), ("tv", 12, "all", 11),
]


@pytest.fixture(scope="module")
def recorded():
    """Every null_posterior call each design makes, with its arguments."""
    models = ModelSet.load(read_models_json(DATA / "models.json")).models
    panel = load_workspace_panel(DATA / "business_c")
    calls, real = [], placebo.null_posterior

    def spy(means, sds, prior_scale=None, grid=240, weight=1.0):
        calls[-1][1].append((list(means), list(sds), prior_scale, grid, weight))
        return real(means, sds, prior_scale=prior_scale, grid=grid, weight=weight)

    placebo.null_posterior = spy
    try:
        for d in DESIGNS:
            calls.append((d, []))
            ch, weeks, strategy, seed = d
            design_experiment(models, panel, channel=ch, weeks=weeks, fold_strategy=strategy,
                              seed=seed, n_sims=200, suggest=False)
    finally:
        placebo.null_posterior = real
    return calls


@pytest.mark.parametrize("i", range(len(DESIGNS)), ids=["-".join(map(str, d)) for d in DESIGNS])
def test_rewrite_matches_the_v09_null_posterior(recorded, i):
    design, args = recorded[i]
    assert args, f"{design} made no null_posterior call"
    for means, sds, prior_scale, grid, weight in args:
        new = placebo.null_posterior(means, sds, prior_scale=prior_scale, grid=grid, weight=weight)
        old = reference_null_posterior(means, sds, prior_scale=prior_scale, grid=grid, weight=weight)
        assert len(new["cells"]) == len(old["cells"])
        assert _close(new["cells"], old["cells"]) < TOL
        for key in ("mu", "tau", "mu_step", "tau_step", "prior_scale"):
            assert _close(new[key], old[key]) < TOL, key


def test_designs_cover_both_strategies_and_weighted_windows(recorded):
    """The comparison exercises the weight < 1 path (all windows) and many windows."""
    weights = {a[4] for _, args in recorded for a in args}
    sizes = {len(a[0]) for _, args in recorded for a in args}
    assert any(w < 1 for w in weights) and 1.0 in weights
    assert min(sizes) <= 6 < max(sizes)
