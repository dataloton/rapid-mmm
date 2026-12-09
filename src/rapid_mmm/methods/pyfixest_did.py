"""Difference in differences with PyFixest (frequentist).

Two-way fixed effects (geo and week) on each geo's outcome divided by its
pre-period mean, with cluster-robust standard errors by geo. CRV3 (the
jackknife variant) is used because geo tests have few clusters, where CRV1
is too small; PyFixest's confint then uses a t distribution with G - 1
degrees of freedom. (PyFixest's wild cluster bootstrap needs the separate
``wildboottest`` package and gives a p-value, not an interval, so it isn't
used.) The relative effect is turned into a total over the treated geos
and test weeks with each treated geo's pre-period mean.
"""

from __future__ import annotations

from .common import GROUPS4, panel, run, version


def analyse(spec: dict) -> dict:
    import pyfixest as pf

    df, pre, test_dates = panel(spec)
    groups = spec["groups"]
    level = float(spec.get("ci_level", 0.9))
    L = len(test_dates)
    if "treatment" in groups:
        df["treat_post"] = (df["geo"].isin(groups["treatment"]) & (df["post"] == 1)).astype(int)
        fml, coef_name = "y ~ treat_post | geo + date", "treat_post"
        scale = sum(pre[g] for g in groups["treatment"]) * L
        what = "lift"
    else:
        on_a = set(groups["a_on_b_on"]) | set(groups["a_on_b_off"])
        on_b = set(groups["a_on_b_on"]) | set(groups["a_off_b_on"])
        post = df["post"] == 1
        df["a_post"] = (df["geo"].isin(on_a) & post).astype(int)
        df["b_post"] = (df["geo"].isin(on_b) & post).astype(int)
        df["ab_post"] = (df["geo"].isin(groups["a_on_b_on"]) & post).astype(int)
        fml, coef_name = "y ~ a_post + b_post + ab_post | geo + date", "ab_post"
        scale = sum(pre[g] for g in groups["a_on_b_on"]) * L
        what = "interaction"
    fit = pf.feols(fml, data=df, vcov={"CRV3": "geo"})
    coef = float(fit.coef()[coef_name])
    se = float(fit.se()[coef_name])
    ci = fit.confint(alpha=1 - level).loc[coef_name].tolist()
    n_geos = df["geo"].nunique()
    out = {"method": "pyfixest", "library": version("pyfixest"), "measures": what,
           "estimate": coef * scale, "se": se * scale, "ci": [ci[0] * scale, ci[1] * scale],
           "ci_level": level, "relative": coef, "relative_se": se,
           "inference": f"CRV3 cluster-robust by geo ({n_geos} clusters), t with G-1 df",
           "weeks": L, "pre_weeks": int(df[df["post"] == 0]["date"].nunique())}
    if what == "interaction":
        out["main_effects_relative"] = {"a": float(fit.coef()["a_post"]),
                                        "b": float(fit.coef()["b_post"])}
    return out


if __name__ == "__main__":
    run(analyse)
