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
            "pre_r2": _pre_r2(sc)}


def _pre_r2(sc):
    try:
        s = sc.score
        return {str(k): float(v) for k, v in dict(s).items() if "r2" in str(k) and "std" not in str(k)}
    except Exception:
        return None


if __name__ == "__main__":
    run(analyse)
