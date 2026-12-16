"""Bayesian synthetic control with CausalPy (``WeightedSumFitter``).

Each geo's outcome is divided by its pre-period mean, so geos of any size
are comparable. The treated geos' average series is the treated unit and
each control geo is a donor (a convex combination of donors is fitted on
the pre-period weeks). The posterior of the cumulative effect over the
test weeks, times the treated geos' pre-period means, is the total lift.
A factorial test fits three treated units (both on, A only, B only)
against the donors in the neither group; the interaction is
both - A - B on each posterior draw.
"""

from __future__ import annotations

from .common import GROUPS4, panel, run, version


def analyse(spec: dict) -> dict:
    import causalpy as cp
    import numpy as np
    import pandas as pd

    df, pre, test_dates = panel(spec)
    groups = spec["groups"]
    level = float(spec.get("ci_level", 0.9))
    sampling = {"random_seed": int(spec.get("seed", 0)), "progressbar": False,
                **(spec.get("sampling") or {})}
    wide = df.pivot(index="date", columns="geo", values="y").sort_index()
    if "treatment" in groups:
        treated = {"treated": groups["treatment"]}
        donors = list(groups["control"])
    else:
        treated = {"ab": groups["a_on_b_on"], "a": groups["a_on_b_off"], "b": groups["a_off_b_on"]}
        donors = list(groups["a_off_b_off"])
    data = pd.DataFrame({k: wide[v].mean(axis=1) for k, v in treated.items()})
    for d in donors:
        data[d] = wide[d]
    data.index = pd.DatetimeIndex(data.index)
    sc = cp.SyntheticControl(data, treatment_time=pd.Timestamp(spec["start_date"]),
                             control_units=donors, treated_units=list(treated),
                             model=cp.pymc_models.WeightedSumFitter(sample_kwargs=sampling))
    impact = sc.post_impact  # (chain, draw, obs_ind, treated_units), relative units
    cum = impact.sum("obs_ind")
    L = len(test_dates)

    def total(unit):
        x = cum.sel(treated_units=unit).values.reshape(-1)
        return x * sum(pre[g] for g in treated[unit])  # mean index -> total over its geos
    if "treatment" in groups:
        draws, what = total("treated"), "lift"
    else:
        n_ab = len(treated["ab"])
        # per-geo average effects, scaled to the both-on geos
        per = {u: cum.sel(treated_units=u).values.reshape(-1) for u in treated}
        rel = per["ab"] - per["a"] - per["b"]
        draws, what = rel * sum(pre[g] for g in treated["ab"]), "interaction"
        del n_ab
    tail = (1 - level) / 2
    lo, hi = np.quantile(draws, [tail, 1 - tail])
    return {"method": "causalpy", "library": version("CausalPy"), "measures": what,
            "estimate": float(draws.mean()), "se": float(draws.std(ddof=1)),
            "ci": [float(lo), float(hi)], "ci_level": level,
            "inference": "posterior of the cumulative effect (equal-tailed interval)",
            "weeks": L, "draws": int(draws.size),
            "sampler": _sampler(sc), "pre_fit_r2": _pre_fit_r2(sc, data, list(treated)),
            "pre_r2": _pre_r2(sc)}


def check_problems(res: dict) -> list[str]:
    """Why this result can't be relied on; empty when it can. Two checks:
    the sampler on the shared convergence standard (``health_rules``), where
    a FAIL or a number that wasn't recorded is a problem, and the fit before
    the test, where the synthetic control must follow each treated unit
    better than that unit's own average does (R² above 0: my choice, the
    point below which the weights have learned nothing). Recomputed from the
    result's own fields, never from a flag in it. Standard library only."""
    from ..health_rules import sampler_checks
    out = []
    s = res.get("sampler")
    if not isinstance(s, dict):
        out.append("its sampler numbers (R-hat, divergences, effective sample size) aren't recorded")
    else:
        out += [c["message"].rstrip(".") for c in sampler_checks({**s, "mcmc": True})
                if c["status"] == "FAIL" or c.get("assessed") is False]
    fit = res.get("pre_fit_r2")
    if not isinstance(fit, dict) or not fit or any(not isinstance(v, (int, float)) or v != v
                                                   for v in fit.values()):
        out.append("how well it follows the treated geos before the test isn't recorded")
    else:
        low = {k: v for k, v in fit.items() if v <= 0}
        if low:
            out.append("it doesn't follow the treated geos before the test (R² "
                       + ", ".join(f"{v:.2f} for {k}" for k, v in low.items()).replace("-", "−")
                       + "; above 0 is needed)")
    return out


def cautions(res: dict) -> list[str]:
    """What the sampler checks hold at REVIEW: the result counts, and says so."""
    from ..health_rules import sampler_checks
    s = res.get("sampler")
    if not isinstance(s, dict):
        return []
    return [c["message"].rstrip(".") for c in sampler_checks({**s, "mcmc": True})
            if c["status"] == "REVIEW" and c.get("assessed") is not False]


def _sampler(sc) -> dict | None:
    """R-hat, divergences and bulk ESS over the synthetic control's free
    parameters, or None when they can't be read (then the result doesn't
    count: check_problems)."""
    from ..health_rules import ess_summary, posterior_arrays, rhat_summary
    try:
        idata = sc.model.idata
        post = idata["posterior"]
        post = post.to_dataset() if hasattr(post, "to_dataset") else post
        free = [v.name for v in sc.model.free_RVs]
        arrays = posterior_arrays(post, free)
        div = idata["sample_stats"]["diverging"].values
        out = {"mcmc": True, **rhat_summary(arrays), **ess_summary(arrays),
               "divergences": int(div.sum()), "draws": int(div.size)}
        return {k: (float(v) if k in ("max_r_hat", "min_ess_bulk") else v) for k, v in out.items()}
    except Exception:       # reported by check_problems as "aren't recorded"
        return None


def _pre_fit_r2(sc, data, units) -> dict | None:
    """Each treated unit's ordinary R² before the test, from the posterior
    mean prediction: 1 - squared misses / squared distances from its own
    average. CausalPy's own score is a Bayesian R², which is never below 0,
    so it can't say that a fit is worse than the average."""
    try:
        miss = sc.pre_impact.mean([d for d in ("chain", "draw", "sample") if d in sc.pre_impact.dims])
        out = {}
        for u in units:
            m = miss.sel(treated_units=u).values.reshape(-1)
            y = data[u].values[:m.size]
            spread = float(((y - y.mean()) ** 2).sum())
            out[u] = 1.0 - float((m ** 2).sum()) / spread if spread > 0 else 0.0
        return out
    except Exception:       # reported by check_problems as "isn't recorded"
        return None


def _pre_r2(sc):
    try:
        s = sc.score
        return {str(k): float(v) for k, v in dict(s).items() if "r2" in str(k) and "std" not in str(k)}
    except Exception:
        return None


if __name__ == "__main__":
    run(analyse)
