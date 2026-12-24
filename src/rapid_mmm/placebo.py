"""Placebo-in-time reliability check for a time-series quasi-experiment.

Implements the method of Bugaev and Trujillo, "Bayesian Design Analysis
for Time-Series Quasi-Experiments: A Placebo-Calibrated Framework"
(github.com/cetagostini/placebo-in-time-quasi-experiment, MIT):

1. Apply the chosen estimator to J historical windows where the true
   effect is zero (placebo folds), giving each fold's estimate m_j and its
   reported standard deviation s_j.
2. Pool the folds with a normal-normal hierarchical model,
   m_j ~ N(theta_j, s_j^2), theta_j ~ N(mu, tau^2), with the paper's
   weakly informative priors mu ~ N(0, (2 sd)^2), tau ~ HalfNormal(2 sd),
   where sd is the standard deviation of the fold estimates. Its
   posterior predictive theta_new ~ N(mu, tau^2) is the null predictive
   distribution of structural error.
3. Simulate the operating characteristics under a ROPE decision rule
   (Algorithm 1): the false positive rate (Actionable under the null),
   Bayesian assurance (Actionable when the effect is drawn from the
   expected-effect prior S_alt), and indeterminacy under each.

The paper samples the hierarchical model with NUTS; here its two-parameter
posterior is computed exactly on a grid (marginalising theta_j
analytically: m_j ~ N(mu, tau^2 + s_j^2)), which needs no sampler and no
numpy, so the server can run it. tests/test_placebo.py checks it against
PyMC on the same model. Standard library only.
"""

from __future__ import annotations

import copy
import functools
import math
import random
from collections.abc import Callable, Sequence

from .errors import InternalError, UserValueError

DEFAULT_FOLDS = 6
MIN_FOLDS = 4  # the paper's recommended minimum (Remark 1)
MIN_TRAINING_PCT = 0.30
DEFAULT_THRESHOLD = 0.95
STRATEGIES = ("all", "random", "sequential")   # how placebo windows are chosen


# ------------------------------------------------------------ fold choice

def candidate_starts(n_pre: int, length: int, min_training_pct: float = MIN_TRAINING_PCT,
                     exclude: Sequence[int] = ()) -> list[int]:
    """Week indices where a placebo window of ``length`` weeks can start.

    At least ``min_training_pct`` of the pre-period lies before the window,
    and the window ends before the real test starts (index ``n_pre``).
    """
    min_train = math.ceil(min_training_pct * n_pre)
    bad = set(exclude)
    return [t for t in range(min_train, n_pre - length + 1)
            if not any(w in bad for w in range(t, t + length))]


def windows_available(n_pre: int, length: int, min_training_pct: float = MIN_TRAINING_PCT,
                      exclude: Sequence[int] = ()) -> int:
    """How many non-overlapping ``length``-week placebo windows fit in the
    history before the test, after the training share: the most the
    ``sequential`` strategy can use."""
    cands = set(candidate_starts(n_pre, length, min_training_pct, exclude))
    n, t = 0, n_pre - length
    while cands and t >= min(cands):
        if t in cands:
            n += 1
        t -= length
    return n


def choose_folds(n_pre: int, length: int, n_folds: int = DEFAULT_FOLDS, seed: int = 0,
                 min_training_pct: float = MIN_TRAINING_PCT, min_gap: int = 1,
                 strategy: str = "random", exclude: Sequence[int] = ()) -> list[int]:
    """Pick placebo window starts, as the reference code does.

    ``random``: draw starts at random (seeded) from the eligible ones, at
    least ``min_gap`` candidates apart. ``sequential``: the last
    ``n_folds`` non-overlapping windows before the test. ``all``: every
    eligible start, overlapping (``reliability`` downweights their
    likelihood to the separate windows' count). Returns sorted
    start indices; raises ValueError when there aren't enough.
    """
    cands = candidate_starts(n_pre, length, min_training_pct, exclude)
    if strategy == "all":
        # Every eligible start, overlapping; ``n_folds`` doesn't apply.
        if len(cands) < 2:
            raise UserValueError(
                what=f"only {len(cands)} eligible {length}-week placebo windows in "
                     f"{n_pre} weeks of history; at least 2 are needed",
                why="the reliability check replays the test on past weeks with no test in them, "
                    f"after the first {MIN_TRAINING_PCT:.0%} of the history, and needs at least "
                    "two such windows.",
                next_step="shorten the test (weeks, or cooldown_weeks), or add more weeks of "
                          "history to the geo data.")
        return list(cands)
    if strategy == "sequential":
        out, t = [], n_pre - length
        while t >= (cands[0] if cands else n_pre) and len(out) < n_folds:
            if t in cands:
                out.append(t)
            t -= length
        if len(out) < n_folds:
            raise UserValueError(
                what=f"only {len(out)} non-overlapping {length}-week windows fit in the "
                     f"history, but {n_folds} folds were asked for",
                why="the sequential strategy uses separate past windows, and the history "
                    "isn't long enough for that many.",
                next_step='use fold_strategy "all" (every window, weighted), ask for fewer folds, '
                          "or shorten the test.")
        return sorted(out)
    if strategy != "random":
        raise UserValueError(
            what=f"strategy must be one of {', '.join(repr(s) for s in STRATEGIES)}, "
                 f"not {strategy!r}",
            why="these are the ways placebo windows can be chosen.",
            next_step=f"set fold_strategy to one of {', '.join(repr(s) for s in STRATEGIES)}.")
    if len(cands) < n_folds:
        raise UserValueError(
            what=f"only {len(cands)} eligible {length}-week placebo windows in "
                 f"{n_pre} weeks of history, but {n_folds} folds were asked for",
            why="the reliability check needs that many past windows with no test in them, "
                f"after the first {MIN_TRAINING_PCT:.0%} of the history.",
            next_step='use fold_strategy "all", ask for fewer folds, or shorten the test.')
    rng = random.Random(seed)
    pool = list(range(len(cands)))
    picked: list[int] = []
    for _ in range(n_folds):
        valid = [i for i in pool if all(abs(i - s) >= min_gap for s in picked)]
        if not valid:
            raise UserValueError(
                what=f"can't place that many folds with the minimum gap between them "
                     f"({n_folds} folds, {min_gap} apart, from {len(cands)} eligible windows)",
                why="random placebo windows are kept apart, and the history has too few for that.",
                next_step='use fold_strategy "all", ask for fewer folds, or shorten the test.')
        i = rng.choice(valid)
        picked.append(i)
        pool.remove(i)
    return sorted(cands[i] for i in picked)


# --------------------------------------------------- hierarchical null model

def _norm_logpdf(x: float, mu: float, sd: float) -> float:
    return -0.5 * ((x - mu) / sd) ** 2 - math.log(sd) - 0.5 * math.log(2 * math.pi)


def null_posterior(means: Sequence[float], sds: Sequence[float], prior_scale: float | None = None,
                   grid: int = 240, weight: float = 1.0) -> dict:
    """Exact grid posterior of (mu, tau) for the normal-normal null model.

    ``weight`` multiplies every window's log-likelihood. Overlapping
    windows aren't independent draws, so with ``n`` overlapping windows
    standing in for ``k`` separate ones pass ``k / n``: the model then sees
    about ``k`` windows' worth of evidence (``k`` copies of the same data
    at weight ``1/k`` give exactly the one-copy posterior).

    Returns the grid (cells with normalised weights) and posterior means
    and 90% intervals for mu and tau.
    """
    if not 0 < weight <= 1:
        raise InternalError("weight must be in (0, 1]")
    m = [float(v) for v in means]
    s = [max(float(v), 1e-9) for v in sds]
    if len(m) != len(s) or len(m) < 2:
        raise InternalError("need at least two placebo folds, each with a mean and an sd")
    sd_hat = _sd(m)
    if prior_scale is None:
        prior_scale = 2.0 * (sd_hat if sd_hat > 0 else _mean(s))
    mu_half = abs(_mean(m)) + 6.0 * max(prior_scale, max(s))
    tau_max = 5.0 * prior_scale
    mus = [-mu_half + 2 * mu_half * (i + 0.5) / grid for i in range(grid)]
    taus = [tau_max * (j + 0.5) / grid for j in range(grid)]
    # The windows' log-likelihood at (mu, tau) is a quadratic in mu whose
    # coefficients depend on tau only, so each tau's sums are computed once
    # (v0.10.0; the same sum regrouped, equal to ~1e-15 relative, and 20-80
    # times faster than summing every window at every grid cell).
    half_log_2pi = 0.5 * math.log(2 * math.pi)
    by_tau = []
    for tau in taus:
        v = [tau * tau + sj * sj for sj in s]
        a = sum(1 / x for x in v)
        b = sum(mj / x for mj, x in zip(m, v))
        c = sum(mj * mj / x for mj, x in zip(m, v))
        d = sum(0.5 * math.log(x) for x in v) + len(m) * half_log_2pi
        by_tau.append((a, b, c, d, math.log(2.0) + _norm_logpdf(tau, 0.0, prior_scale)))  # half-normal
    logw = []
    for mu in mus:
        lp_mu = _norm_logpdf(mu, 0.0, prior_scale)
        logw.append([lp_mu + lp_tau + weight * (-0.5 * (c - 2 * mu * b + mu * mu * a) - d)
                     for a, b, c, d, lp_tau in by_tau])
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


def _summ(vw: list[tuple[float, float]]) -> dict:
    vw = sorted(vw)
    mean = sum(v * w for v, w in vw)
    return {"mean": mean, "ci90": [_wq(vw, 0.05), _wq(vw, 0.95)]}


def _wq(vw: list[tuple[float, float]], q: float) -> float:
    acc = 0.0
    for v, w in vw:
        acc += w
        if acc >= q:
            return v
    return vw[-1][0]


def null_predictive(post: dict, n: int, seed: int = 0) -> list[float]:
    """Draws of theta_new ~ N(mu, tau^2) over the (mu, tau) posterior."""
    rng = random.Random(seed)
    cells = post["cells"]
    cum, acc = [], 0.0
    for c in cells:
        acc += c[2]
        cum.append(acc)
    out = []
    for _ in range(n):
        u = rng.random() * acc
        lo, hi = 0, len(cum) - 1
        while lo < hi:
            mid = (lo + hi) // 2
            if cum[mid] < u:
                lo = mid + 1
            else:
                hi = mid
        mu, tau, _ = cells[lo]
        mu += (rng.random() - 0.5) * post["mu_step"]
        tau = max(0.0, tau + (rng.random() - 0.5) * post["tau_step"])
        out.append(rng.gauss(mu, tau) if tau > 0 else mu)
    return out


# ------------------------------------------------- decisions and simulation

def rope_decision(mean: float, sd: float, rope: float, threshold: float = DEFAULT_THRESHOLD) -> str:
    """ROPE classification of a normal posterior N(mean, sd^2) (Definition 4).

    The paper classifies B simulated posterior draws; for a normal
    posterior the probabilities are exact, which removes that Monte Carlo
    noise without changing the rule.
    """
    sd = max(sd, 1e-12)
    p_pos = 1.0 - _phi((rope - mean) / sd)
    p_neg = _phi((-rope - mean) / sd)
    p_null = 1.0 - p_pos - p_neg
    if p_pos >= threshold:
        return "positive"
    if p_neg >= threshold:
        return "negative"
    if p_null >= threshold:
        return "null"
    return "indeterminate"


def operating_characteristics(theta_new: Sequence[float], fold_sds: Sequence[float],
                              expected_effect: Sequence[float], rope: float,
                              threshold: float = DEFAULT_THRESHOLD, seed: int = 0,
                              sd_scale: float = 1.0, center_noise: bool = False) -> dict:
    """Algorithm 1: simulated decisions under the null and the alternative.

    As in the paper (and its reference code), each synthetic posterior is
    N(theta*, sd^2), centred on the latent effect theta* itself. The
    paper's observable-estimate model (its eq. obs-pred, used again for
    the post-test tail probability) adds the estimator's sampling noise to
    that centre; ``center_noise=True`` simulates that instead, centring
    each posterior on theta* + N(0, sd^2). The recovery study reports
    both against real null tests (docs/learnings/experiments.md).

    ``sd_scale`` rescales the estimator's reported sds (used to ask "what
    if the test were longer or had more geos").

    The null is simulated on every draw of ``theta_new``, whatever the
    number of effect draws: with no expected effect (an empty list) only
    the null's rates are returned and the alternative's are None. A rate
    is never returned from one simulation.
    """
    rng = random.Random(seed)
    eff = list(expected_effect)
    n = len(theta_new)
    n_alt = min(n, len(eff))
    if n < 2 or (eff and n_alt < 2):
        raise InternalError(
            f"a rate can't be quoted from one simulation: {n} null predictive "
            f"draw{'s' if n != 1 else ''} and {len(eff)} expected-effect "
            f"draw{'s' if len(eff) != 1 else ''} were given")
    nulls, alts = [], []
    rng.shuffle(eff)
    for i in range(n):
        sd = rng.choice(fold_sds) * sd_scale
        c0 = theta_new[i] + (rng.gauss(0.0, sd) if center_noise else 0.0)
        nulls.append(rope_decision(c0, sd, rope, threshold))
        if i < n_alt:
            c1 = eff[i] + theta_new[i] + (rng.gauss(0.0, sd) if center_noise else 0.0)
            alts.append(rope_decision(c1, sd, rope, threshold))

    def share(xs, *cats):
        return sum(x in cats for x in xs) / len(xs) if xs else None
    sign = 1 if not eff or _mean(eff) >= 0 else -1
    right, wrong = ("positive", "negative") if sign > 0 else ("negative", "positive")
    return {
        "false_positive_rate": share(nulls, "positive", "negative"),
        "assurance": share(alts, "positive", "negative"),
        "assurance_right_sign": share(alts, right),
        "null_indeterminacy": share(nulls, "indeterminate"),
        "alternative_indeterminacy": share(alts, "indeterminate"),
        "null_correctly_null": share(nulls, "null"),
        "alternative_called_null": share(alts, "null"),
        "simulations": n,
        "alternative_simulations": n_alt,
        "center_noise": center_noise,
    }


def calibrated_tail(estimate: float, theta_new: Sequence[float], fold_sds: Sequence[float],
                    seed: int = 0) -> dict:
    """After the test: how likely an estimate this extreme is under the
    structural null (the paper's p_cal and z_cal), one-sided in the
    direction of the estimate."""
    rng = random.Random(seed)
    sims = [t + rng.gauss(0.0, rng.choice(fold_sds)) for t in theta_new]
    if estimate >= 0:
        p = sum(v >= estimate for v in sims) / len(sims)
    else:
        p = sum(v <= estimate for v in sims) / len(sims)
    mu = _mean(theta_new)
    sd_pred = math.sqrt(_var(theta_new) + _mean(fold_sds) ** 2)
    return {"p_cal": p, "z_cal": (estimate - mu) / sd_pred if sd_pred > 0 else None,
            "sd_pred": sd_pred}


@functools.lru_cache(maxsize=32)
def _null(means: tuple, sds: tuple, weight: float, n_sims: int, seed: int) -> tuple:
    """The null model's fit and its draws. Kept, because designs that differ
    only in the channel have the same past windows, so the same null."""
    post = null_posterior(means, sds, weight=weight)
    return post["mu"], post["tau"], post["prior_scale"], tuple(null_predictive(post, n_sims, seed))


def reliability(estimator: Callable[[int, int], tuple[float, float]], n_pre: int, length: int,
                expected_effect: Sequence[float], rope: float, *,
                n_folds: int = DEFAULT_FOLDS, threshold: float = DEFAULT_THRESHOLD,
                seed: int = 0, strategy: str = "random", n_sims: int = 4000,
                min_training_pct: float = MIN_TRAINING_PCT, exclude: Sequence[int] = (),
                center_noise: bool = False) -> dict:
    """The whole pre-test check for one estimator.

    ``estimator(start, length)`` returns (estimate, sd) of the cumulative
    effect for a pseudo-test starting at week ``start`` using only data
    before ``start + length``. Effects and ``rope`` are in the same units.
    """
    starts = choose_folds(n_pre, length, n_folds, seed, min_training_pct,
                          strategy=strategy, exclude=exclude)
    folds = []
    for t in starts:
        m, s = estimator(t, length)
        folds.append({"start": t, "estimate": m, "sd": s})
    means = [f["estimate"] for f in folds]
    sds = [f["sd"] for f in folds]
    n_sep = windows_available(n_pre, length, min_training_pct, exclude)
    weight = min(1.0, n_sep / len(folds)) if strategy == "all" else 1.0
    mu, tau, prior_scale, theta = _null(tuple(means), tuple(sds), weight, n_sims, seed)
    mu, tau, theta = copy.deepcopy(mu), copy.deepcopy(tau), list(theta)     # the kept ones stay as they are
    oc = operating_characteristics(theta, sds, expected_effect, rope, threshold, seed,
                                   center_noise=center_noise)
    return {"folds": folds, "strategy": strategy, "n_folds": len(folds),
            "separate_windows": n_sep, "likelihood_weight": weight,
            "null_model": {"mu": dict(mu), "tau": dict(tau), "prior_scale": prior_scale},
            "rope": rope, "threshold": threshold,
            "operating_characteristics": oc,
            "_theta_new": theta, "_fold_sds": sds}


# ----------------------------------------------------------------- helpers

def _phi(z: float) -> float:
    return 0.5 * math.erfc(-z / math.sqrt(2.0))


def _mean(xs: Sequence[float]) -> float:
    xs = list(xs)
    return sum(xs) / len(xs) if xs else 0.0


def _var(xs: Sequence[float]) -> float:
    xs = list(xs)
    if len(xs) < 2:
        return 0.0
    m = _mean(xs)
    return sum((x - m) ** 2 for x in xs) / (len(xs) - 1)


def _sd(xs: Sequence[float]) -> float:
    return math.sqrt(_var(xs))
