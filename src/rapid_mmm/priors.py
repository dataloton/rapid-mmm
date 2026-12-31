"""Priors shared by the engines, and the prior predictive gate.

- **Effect prior on the ROI scale** (business D plan point 3): each
  channel's return at its reference spend (median on-air week) has
  Meridian's published default ROI prior, LogNormal(0.2, 0.9). hb and
  PyMC-Marketing turn it into their own effect parameter at that spend.
- **Carryover priors by channel type** (plan point 8A): a Beta on the
  weekly decay per channel, given in the config as
  ``model_spec.adstock_prior: {"tv": [5.42, 4.31], ...}``. Robyn's
  documented theta search bounds by media type are the source (TV 0.3-0.8,
  OOH / print / radio 0.1-0.4, digital 0-0.3); they are a rule of thumb, not
  empirical estimates. Theta is each engine's alpha (carryover.from_robyn_theta).
- **Prior predictive gate** (plan gate 3, fixed before any plan refit):
  media's share of revenue under the priors must have a 90% interval inside
  1% to 30%. It also reports each channel's implied ROI prior after the
  conversion (R23 c3; reported, not a gate), from prior draws through the
  engine's own curve. A PyMC-Marketing model whose priors can't be rebuilt
  from its config is read from its export's own prior draws instead.
- **Simulated sales** (0.12.2, a trial): can the priors produce a sales
  history like the observed one? Written to prior_check.json under
  SALES_KEY and read by nothing: its acceptance test failed
  (docs/DECISIONS.md, 2026-12-23), so no tool, grade or page shows it.
- **Prior vs posterior** per channel (R23 c4).

numpy is imported inside functions: the server never imports this module.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence

from .errors import UserFacingError, UserValueError

ROI_PRIOR = (0.2, 0.9)                  # Meridian's default: LogNormal(mu, sigma) on ROI
PRIORS_DOCS = ("https://github.com/dataloton/rapid-mmm/blob/main/docs/engines.md"
               "#priors-and-the-prior-check")
MEDIA_SHARE_GATE = (0.01, 0.30)         # 90% interval of media's share must sit inside
GATE_LEVEL = 0.90
# These engines' own defaults put media at most of revenue, or at several times
# all of it, before they have seen any data, so every channel got D (issue 175).
# With these settings, which init writes, each channel starts at Meridian's
# default return, about 1.2 per 1 spent. PyMC-Marketing's needs pooling, on
# national data too (pymc_export.one_region). Orders per 1 spent are far fewer,
# so a count keeps the engines' defaults.
RECOMMENDED = {"hb": {"effect_prior": "roi"}, "pymc": {"geo_pooling": {"sd": 0.2}, "effect_prior": "roi"}}

# Beta(a, b) with 5th and 95th percentiles at Robyn's bounds (digital: lower
# bound 0, so Beta(1, b) with the 95th at 0.3). My choice of shape,
# recorded in the plans; tests/test_priors.py checks the quantiles.
CARRYOVER_BETA = {
    "tv": (5.42, 4.31),                 # Robyn TV 0.3-0.8
    "ooh_print_radio": (4.78, 15.56),   # Robyn OOH / print / radio 0.1-0.4
    "digital": (1.0, 8.40),             # Robyn digital 0-0.3
}
ROBYN_THETA_BOUNDS = {"tv": (0.3, 0.8), "ooh_print_radio": (0.1, 0.4), "digital": (0.0, 0.3)}

# PyMC-Marketing's time-varying intercept (R23 c2): InverseGamma lengthscale
# in weeks with its 5th percentile at hb's and Meridian's knot spacing (155 /
# 12 = 12.9 weeks over 156 weeks) and its 95th at a year (52 weeks). My
# choice of the upper end, recorded in the plan; tests/test_plan_changes.py
# checks the quantiles.
INTERCEPT_LENGTHSCALE = {"mu": 27.17, "sigma": 13.59}
KNOT_SPACING_WEEKS = 155 / 12


def adstock_prior(spec: Mapping | None, channels: Sequence[str],
                  default: tuple[float, float]) -> tuple[list[float], list[float]]:
    """Per-channel Beta(a, b) for the adstock decay, in ``channels`` order.
    Channels the config doesn't name keep the engine's default."""
    spec = dict(spec or {})
    unknown = sorted(set(spec) - set(channels))
    if unknown:
        raise UserValueError(
            what=f"model_spec.adstock_prior names unknown channels: {', '.join(unknown)}.",
            why="each key of adstock_prior must be one of the model's channels.",
            next_step=(f"use channel names from the config ({', '.join(channels)}), or remove "
                       "the unknown ones."))
    a, b = [], []
    for c in channels:
        v = spec.get(c, default)
        if not (isinstance(v, (list, tuple)) and len(v) == 2) or min(float(v[0]), float(v[1])) <= 0:
            raise UserValueError(
                what=f"model_spec.adstock_prior[{c!r}] must be [a, b] with a, b > 0; got {v!r}.",
                why="the carryover prior is a Beta(a, b), whose two shape values must be positive.",
                next_step=(f"set model_spec.adstock_prior[{c!r}] to two positive numbers, e.g. "
                           "[5.42, 4.31] for TV, or remove it to keep the default."))
        a.append(float(v[0]))
        b.append(float(v[1]))
    return a, b


def effect_prior_kind(spec_in: Mapping) -> str:
    v = spec_in.get("effect_prior", "default")
    if v not in ("default", "roi"):
        raise UserValueError(
            what=f"model_spec.effect_prior must be 'default' or 'roi'; got {v!r}.",
            why="those are the two effect priors the engines support.",
            next_step="set model_spec.effect_prior to \"default\" or \"roi\", or leave it out.")
    return v


def _q(x, p):
    import numpy as np
    return float(np.quantile(x, p))


def summarise(draws, level: float = GATE_LEVEL) -> dict:
    t = (1 - level) / 2
    return {"median": _q(draws, 0.5), "ci": [_q(draws, t), _q(draws, 1 - t)]}


def target_roi_summary(n: int = 200_000, seed: int = 0, sigma: float = ROI_PRIOR[1]) -> dict:
    import numpy as np
    rng = np.random.default_rng(seed)
    return summarise(np.exp(rng.normal(ROI_PRIOR[0], sigma, n)))


# ------------------------------------------------------------------- hb

def hb_effect_prior_mu(x_ref, scale, ymean):
    """log-mean of hb's effect_at_ref so that the channel's national ROI at
    reference spend is LogNormal(ROI_PRIOR).

    hb's effect at reference spend, eff_ref (scaled outcome units, before geo
    offsets), adds eff_ref * ymean[g] of outcome per week in geo g for
    x_ref * scale[c, g] of spend. Nationally ROI = eff_ref * sum(ymean) /
    (x_ref * sum(scale)), so eff_ref = ROI * x_ref * sum(scale) / sum(ymean)."""
    import numpy as np
    k = np.asarray(x_ref) * np.asarray(scale).sum(axis=1) / float(np.sum(ymean))
    return ROI_PRIOR[0] + np.log(k)


def hb_prior_draws(data: Mapping, n: int, seed: int) -> dict:
    """Draws from hb's priors for the media part (numpy, the model's own
    formulas), in the model's parameterisation."""
    import numpy as np
    from .hb_export import ATTRIBUTE_SD, CREATIVE_SD, EFFECT_AT_REF_SD, HALF_SAT_SDLOG, creative_weights

    rng = np.random.default_rng(seed)
    C, G = len(data["channels"]), len(data["geos"])
    a, b = data["adstock_prior"]
    p = {"alpha": rng.beta(a, b, size=(n, C))}
    if data["saturation"] != "logistic" or data["saturation_prior"] != "half_saturation":
        raise UserValueError(
            what=("prior_gate is on, but the prior check covers hb's half-saturation "
                  f"logistic model only (this config: saturation {data['saturation']!r}, "
                  f"saturation_prior {data['saturation_prior']!r})."),
            why="the check draws from that model's priors with its own formulas.",
            next_step=("in the fit config, set "
                       "\"model_spec\": {\"saturation\": \"logistic\", \"saturation_prior\": "
                       "\"half_saturation\"}, or set \"prior_gate\": false at the top level "
                       f"to fit without the check. The options are explained at {PRIORS_DOCS}"))
    x_ref = data["x_ref"]
    x_half = np.exp(rng.normal(np.log(x_ref), data.get("half_saturation_sdlog", HALF_SAT_SDLOG),
                               size=(n, C)))
    p["lam"] = np.log(3.0) / x_half
    if data["effect_prior"] == "roi":
        eff = np.exp(rng.normal(data["effect_prior_mu"], data.get("roi_prior_sigma", ROI_PRIOR[1]),
                                size=(n, C)))
    else:
        eff = np.abs(rng.normal(0, EFFECT_AT_REF_SD, size=(n, C)))
    p["effect_at_ref"] = eff
    beta_ch = eff / np.tanh(p["lam"] * x_ref / 2)
    geo_sd = np.abs(rng.normal(0, data["geo_pooling_sd"], size=(n, C)))
    geo_z = rng.normal(size=(n, G, C))
    p["beta"] = beta_ch[:, None, :] * np.exp(geo_sd[:, None, :] * geo_z)
    if data.get("creatives"):
        # Drawn last, so a model without creatives keeps its draws.
        delta = np.zeros((n, len(data["creatives"])))
        if data["attr_columns"]:
            delta += rng.normal(0, ATTRIBUTE_SD, size=(n, len(data["attr_columns"]))) @ data["attr_rows"].T
        if data["free_creatives"]:
            own = [data["creatives"].index(c) for c in data["free_creatives"]]
            tau = np.abs(rng.normal(0, CREATIVE_SD, size=(n, 1)))
            delta[:, own] += tau * rng.normal(size=(n, len(own)))
        p["creative_weight"] = np.array([creative_weights(np, data, d) for d in delta])
    return p


def hb_prior_check(data: Mapping, n: int = 1000, seed: int = 0) -> dict:
    """The gate and the implied ROI prior per channel, for an hb model."""
    import numpy as np
    from .hb_export import media_terms, saturate

    p = hb_prior_draws(data, n, seed)
    train, ym = data["train"], data["ymean"]
    revenue = float(data["y"][:, train].sum())
    G = len(data["geos"])
    share = np.empty(n)
    roi_ref = np.empty((n, len(data["channels"])))
    for i in range(n):
        q = {"alpha": p["alpha"][i], "lam": p["lam"][i], "beta": p["beta"][i],
             "gamma": np.zeros(len(data["interactions"]))}
        _, effects, _ = media_terms(np, data, q, p["creative_weight"][i] if data["creatives"] else None)
        share[i] = float((effects[:, :, train] * ym[None, :, None]).sum()) / revenue
        # Steady-state effect of the reference week (normalised adstock: the
        # adstocked level of a constant spend is that spend), through the curve.
        x = np.broadcast_to(data["x_ref"][:, None, None], (len(data["channels"]), G, 1))
        s = saturate(np, x, q, data["saturation"])[:, :, 0]                  # C,G
        out = (q["beta"].T * s * ym[None, :]).sum(axis=1)
        spend = data["x_ref"] * data["scale"].sum(axis=1)
        roi_ref[i] = out / spend
    return _gate_report(share, roi_ref, data["channels"], "hb",
                        float(data.get("roi_prior_sigma", ROI_PRIOR[1])))


# ----------------------------------------------------------- PyMC-Marketing

PYMC_LAM_PRIOR = (3.0, 1.0)     # LogisticSaturation's default lam ~ Gamma(3, 1)
PYMC_ALPHA_DEFAULT = (1.0, 3.0)  # GeometricAdstock's default alpha ~ Beta(1, 3)


def logistic(x, lam):
    import numpy as np
    e = np.exp(-lam * x)
    return (1 - e) / (1 + e)


def pymc_reference(spend, target, _unused, train) -> dict:
    """Per channel and geo, the arrays PyMC-Marketing's geo-pooled model works
    in: spend and target scaled by each geo's maximum over the fitted weeks.
    spend: (C, G, T); target: (G, T)."""
    import numpy as np
    train = np.asarray(train, bool)
    smax = spend[:, :, train].max(axis=2)                                     # C,G
    ymax = target[:, train].max(axis=1)                                       # G
    xs = spend[:, :, train] / np.where(smax > 0, smax, 1)[:, :, None]
    x_ref = np.array([[float(np.median(xs[c, g][xs[c, g] > 0])) if (xs[c, g] > 0).any() else 0.0
                       for g in range(spend.shape[1])] for c in range(spend.shape[0])])
    return {"smax": smax, "ymax": ymax, "x_ref": x_ref}


def pymc_effect_prior_mu(ref: Mapping) -> "list[float]":
    """mu[channel] for log beta so that the channel's national ROI at its
    reference spend is about LogNormal(ROI_PRIOR).

    PyMC-Marketing's contribution in geo g is beta[g, c] * logistic(x, lam)
    * ymax[g] for spend x * smax[c, g]. lam has its own prior, so the
    conversion uses lam's prior median: the implied ROI is then
    approximately, not exactly, the target; the gate reports how close
    (R23 c3). Geos enter through the national ratio of outcome to spend."""
    import numpy as np
    from scipy import stats

    lam_med = float(stats.gamma.median(PYMC_LAM_PRIOR[0], scale=1 / PYMC_LAM_PRIOR[1]))
    out = []
    for c in range(ref["smax"].shape[0]):
        xr = ref["x_ref"][c]
        spend = float((xr * ref["smax"][c]).sum())
        gain = float((logistic(xr, lam_med) * ref["ymax"]).sum())
        out.append(ROI_PRIOR[0] + math.log(spend / gain) if gain > 0 else ROI_PRIOR[0])
    return out


def geometric_adstock(np, x, alpha, l_max: int):
    """PyMC-Marketing's GeometricAdstock(normalize=True) along the last axis."""
    w = alpha[..., None] ** np.arange(l_max)
    w = w / w.sum(axis=-1, keepdims=True)
    out = np.zeros_like(x)
    T = x.shape[-1]
    for lag in range(l_max):
        out[..., lag:] += w[..., lag:lag + 1] * x[..., :T - lag]
    return out


def pymc_prior_check(spend, target, train, channels, *, mu, adstock_ab, l_max: int,
                     pooling_sd: float, mu_sd: float = ROI_PRIOR[1], n: int = 1000,
                     seed: int = 0, lam_prior: tuple[float, float] | None = None,
                     target_sigma: float = ROI_PRIOR[1]) -> dict:
    """The gate and implied ROI prior for PyMC-Marketing's geo-pooled model:
    log beta[g, c] = mu_c + sd_c * z, mu_c ~ Normal(mu[c], mu_sd),
    sd_c ~ HalfNormal(pooling_sd); lam ~ Gamma(3, 1); alpha ~ Beta(a, b)."""
    import numpy as np

    rng = np.random.default_rng(seed)
    ref = pymc_reference(spend, target, None, train)
    C, G = spend.shape[:2]
    train = np.asarray(train, bool)
    xs = spend / np.where(ref["smax"] > 0, ref["smax"], 1)[:, :, None]
    revenue = float(target[:, train].sum())
    a, b = adstock_ab
    k, rate = lam_prior or PYMC_LAM_PRIOR
    share, roi_ref = np.empty(n), np.empty((n, C))
    for i in range(n):
        alpha = rng.beta(a, b)
        lam = rng.gamma(k, 1 / rate, size=C)
        m = rng.normal(np.asarray(mu), mu_sd)
        sd = np.abs(rng.normal(0, pooling_sd, size=C))
        beta = np.exp(m[None, :] + sd[None, :] * rng.normal(size=(G, C)))    # G,C
        ad = geometric_adstock(np, xs, alpha[:, None], l_max)                 # C,G,T
        contrib = beta.T[:, :, None] * logistic(ad, lam[:, None, None]) * ref["ymax"][None, :, None]
        share[i] = float(contrib[:, :, train].sum()) / revenue
        out = (beta.T * logistic(ref["x_ref"], lam[:, None]) * ref["ymax"][None, :]).sum(axis=1)
        roi_ref[i] = out / (ref["x_ref"] * ref["smax"]).sum(axis=1)
    return _gate_report(share, roi_ref, list(channels), "pymc", target_sigma)


def _draws_problem(roi: Mapping[str, Sequence[float]], spent: Mapping[str, float], outcome: float) -> str | None:
    """Why an export's prior draws can't give media's share, or None."""
    import numpy as np

    without = [c for c in spent if not roi.get(c)]
    if len(without) == len(spent):                                       # nothing spent has none either
        return "this export has no prior draws."
    if without:
        return f"this export has no prior draws for {', '.join(without)}."
    if len({len(roi[c]) for c in spent}) > 1:
        return "this export's channels don't have the same number of prior draws."
    broken = [c for c in spent if not np.isfinite(np.asarray(roi[c], float)).all()]
    if broken:
        return f"some prior draws for {', '.join(broken)} aren't finite numbers."
    if not (math.isfinite(outcome) and outcome > 0):
        return f"the outcome adds up to {outcome:g}, so nothing can be a share of it."
    return None


def draws_prior_check(roi: Mapping[str, Sequence[float]], spend: Mapping[str, float], outcome: float,
                      engine: str, period: str) -> dict:
    """The gate for a model whose priors can't be rebuilt from its config,
    from the prior draws in its export (model_info's ``prior_roi``). Draw by
    draw, each channel's return times its spend, added up over the channels
    and divided by the outcome. The same draw is read in every channel: a
    draw is one whole set of the model's priors."""
    import numpy as np

    spent = {c: float(s) for c, s in spend.items() if float(s) > 0}      # no spend, no draws and no share
    problem = _draws_problem(roi, spent, outcome)
    if problem:
        raise UserValueError(
            what=problem,
            why=("The check adds up what every channel would bring under the model's priors, draw by draw, "
                 "and divides it by the outcome."),
            next_step="fit the model again, or grade it without this check.")
    draws = {c: np.asarray(roi[c], float) for c in spent}
    share = sum(draws[c] * s for c, s in spent.items()) / outcome
    return {
        "engine": engine, "draws": int(len(share)),
        "method": "prior draws",
        "method_note": ("From the export's own prior draws (prior_roi in model_info.json), not from the fit "
                        "config: draw by draw, each channel's return times its spend, added up and divided by "
                        "the total outcome. It covers the whole period the model was fitted on "
                        f"({period.replace('/', ' to ')})."),
        "gate": _gate(share),
        "implied_roi_prior": {"by_channel": {c: summarise(v) for c, v in draws.items()},
                              "note": ("each channel's return over that whole period, from the same prior "
                                       "draws; reported, not a gate")},
        "share_draws_mean": float(np.mean(share)),
    }


# ------------------------------------------------------------------- report

def _gate(share) -> dict:
    """The gate block, the same however media's share was worked out."""
    s = summarise(share)
    lo, hi = MEDIA_SHARE_GATE
    return {"rule": f"media's share of revenue under the priors: {GATE_LEVEL:.0%} interval "
                    f"inside {lo:.0%} to {hi:.0%} (fixed before any plan refit)",
            "media_share": s, "passed": bool(lo <= s["ci"][0] and s["ci"][1] <= hi)}


def _gate_report(share, roi_ref, channels, engine: str, target_sigma: float = ROI_PRIOR[1]) -> dict:
    """``target_sigma``: the ROI prior's log-scale sigma the fit asked for
    (a prior sensitivity refit doubles it), so the target reported is the
    one the model was given."""
    import numpy as np
    target = target_roi_summary(sigma=target_sigma)
    implied = {}
    for j, c in enumerate(channels):
        r = summarise(roi_ref[:, j])
        implied[c] = r | {"median_vs_target": r["median"] / target["median"] - 1}
    return {
        "engine": engine, "draws": int(len(share)),
        "gate": _gate(share),
        "implied_roi_prior": {"target": target | {"distribution": f"LogNormal{(ROI_PRIOR[0], target_sigma)}"},
                              "by_channel": implied,
                              "note": "ROI at each channel's median on-air spend, from prior "
                                      "draws through the engine's curve (R23 c3); reported, "
                                      "not a gate"},
        "roi_draws": {c: [float(v) for v in roi_ref[:, j]] for j, c in enumerate(channels)},
        "alpha_note": "adstock priors as configured",
    } | {"share_draws_mean": float(np.mean(share))}


def beside_recommended(report: dict, check, own_spreads: bool) -> dict:
    """``report``, and in one that fails, what the same check gives with the
    ``RECOMMENDED`` settings: grading reads there whether they raise the grade
    (issue 175). ``check`` works that out on the same data with the same seed,
    so the same numbers mean that the model already has them. ``own_spreads``:
    the config sets how wide the model's starting assumptions are, which
    ``check`` leaves out and a grade's next step doesn't name. When ``check``
    stops, its answer stays open (None): the fit may not be saved yet."""
    if report["gate"]["passed"]:
        return report
    in_use, gate = None, {"media_share": None, "passed": None}
    try:
        gate = check()["gate"]
        in_use = gate == report["gate"]
    except Exception as e:
        print("Note: couldn't work out whether the recommended starting assumptions would pass the prior check "
              f"({type(e).__name__}: {e}).")
    return report | {"with_effect_prior_roi": {"in_use": in_use, "own_spreads": own_spreads,
                                               "media_share": gate["media_share"], "passed": gate["passed"]}}


class PriorGateFailed(UserFacingError, RuntimeError):
    """Media's prior share of revenue falls outside the fixed gate."""


def enforce(report: Mapping) -> None:
    if not report["gate"]["passed"]:
        lo, hi = report["gate"]["media_share"]["ci"]
        raise PriorGateFailed(
            what=(f"prior predictive gate failed: media's share of revenue under the priors "
                  f"is {lo:.1%} to {hi:.1%} (90%), outside "
                  f"{MEDIA_SHARE_GATE[0]:.0%} to {MEDIA_SHARE_GATE[1]:.0%}."),
            why=("the priors imply a media share no business would believe; the gate was "
                 "fixed before any fit, so the gate is not adjusted."),
            next_step=("this goes back to the reviewer: change the priors in the fit config, "
                       "for example, for an outcome in money, \"model_spec\": {\"effect_prior\": \"roi\"} "
                       "(the ROI-scaled prior; valid values are \"default\" and \"roi\"), and read "
                       "prior_check.json for each channel's implied ROI. The options are "
                       f"explained at {PRIORS_DOCS}"))


# ---------------------------------------------- simulated sales (0.12.2)

# Fixed in docs/DECISIONS.md before any business was scored; never adjusted
# to a result. A trial: record_trial writes SALES_KEY and nothing in the
# package may read it back (tests/test_prior_sales.py).
SALES_KEY = "prior_predictive_trial"
SALES_DRAWS = 1000
SALES_SEED = 0
SALES_REACH = (0.01, 0.99)              # the observed fact must sit inside the middle 98%
SALES_MAX_BELOW_ZERO = 0.05             # share of simulated region-weeks below zero
SALES_TOO_HIGH = 3.0                    # a history averaging over this many times the observed sales
SALES_MAX_TOO_HIGH = 0.05               # share of such histories
SALES_DRIFT_WEEKS = 52
SALES_FACTS = {"swing": "standard deviation of weekly sales",
               "week_to_week": "median absolute change between weeks",
               "peak": "highest week minus the median week",
               "drift": "mean of the last 52 weeks minus the first 52"}


def sales_facts(lines) -> dict:
    """The four facts of each national sales line (n, weeks): an array per
    fact, or None for the drift with under two years of weeks."""
    import numpy as np

    lines = np.asarray(lines, float)
    k = SALES_DRIFT_WEEKS
    return {"swing": lines.std(axis=1),
            "week_to_week": np.median(np.abs(np.diff(lines, axis=1)), axis=1),
            "peak": lines.max(axis=1) - np.median(lines, axis=1),
            "drift": lines[:, -k:].mean(axis=1) - lines[:, :k].mean(axis=1)
            if lines.shape[1] >= 2 * k else None}


def sales_not_assessed(reason: str) -> dict:
    return {"result": "not assessed", "reason": reason}


def sales_check(sims, observed, keep=None) -> dict:
    """The SALES_KEY block of prior_check.json: simulated sales (draws,
    regions, weeks) from the priors, noise included, against the observed
    (regions, weeks), both in the outcome's units. ``keep``: False for the
    region-weeks the fit excludes, which leave both sides. A "pass" says
    only that the priors can produce sales like yours."""
    import numpy as np

    sims, observed = np.asarray(sims, float), np.asarray(observed, float)
    keep = np.ones(observed.shape, bool) if keep is None else np.asarray(keep, bool)
    if not keep.any():
        return sales_not_assessed("no region-week is left to compare")
    if not np.isfinite(observed[keep]).all():
        return sales_not_assessed("the observed sales have missing values")
    if not np.isfinite(sims[:, keep]).all():
        return sales_not_assessed("some simulated sales aren't finite numbers")
    weeks = keep.any(axis=0)                   # a week no region keeps is left out, not a zero week
    if weeks.sum() < 2:
        return sales_not_assessed("the check needs at least two weeks of sales")
    obs = np.where(keep, observed, 0.0).sum(axis=0)[weeks]
    level = float(obs.mean())
    if level <= 0:
        return sales_not_assessed("the average observed sales aren't positive")
    lines = np.where(keep[None], sims, 0.0).sum(axis=1)[:, weeks] / level
    simulated, own = sales_facts(lines), sales_facts(obs[None] / level)
    facts = {}
    for name in SALES_FACTS:
        if own[name] is None:
            facts[name] = {"passed": None, "reason": f"needs {2 * SALES_DRIFT_WEEKS} weeks; "
                                                     f"there are {int(weeks.sum())}"}
            continue
        lo, mid, hi = (_q(simulated[name], p) for p in (SALES_REACH[0], 0.5, SALES_REACH[1]))
        v = float(own[name][0])
        where = "above" if v > hi else "below" if v < lo else "inside"
        facts[name] = {"observed": v, "simulated": [lo, mid, hi], "observed_is": where,
                       "passed": where == "inside"}
    below = float((sims[:, keep] < 0).mean())
    high = float((lines.mean(axis=1) > SALES_TOO_HIGH).mean())
    sense = {"below_zero": {"share": below, "limit": SALES_MAX_BELOW_ZERO,
                            "passed": below <= SALES_MAX_BELOW_ZERO},
             "too_high": {"share": high, "limit": SALES_MAX_TOO_HIGH, "times": SALES_TOO_HIGH,
                          "passed": high <= SALES_MAX_TOO_HIGH}}
    reach_ok = all(f["passed"] is not False for f in facts.values())
    sense_ok = sense["below_zero"]["passed"] and sense["too_high"]["passed"]
    return {"result": "pass" if reach_ok and sense_ok else "fail",
            "rule": (f"each fact of the observed national line inside the {SALES_REACH[0]:.0%} to "
                     f"{SALES_REACH[1]:.0%} range of the simulated ones; at most "
                     f"{SALES_MAX_BELOW_ZERO:.0%} of simulated region-weeks below zero and "
                     f"{SALES_MAX_TOO_HIGH:.0%} of simulated histories averaging over "
                     f"{SALES_TOO_HIGH:g} times the observed sales (fixed before any run; a trial, "
                     "no tool or grade reads it)"),
            "fact_meanings": dict(SALES_FACTS),
            "draws": int(sims.shape[0]), "weeks": int(weeks.sum()), "regions": int(keep.any(axis=1).sum()),
            "observed_mean_week": level, "unit": "facts are shares of the observed mean week",
            "reach": {"passed": reach_ok, "facts": facts},
            "sense": {"passed": sense_ok, **sense}}


def record_trial(export, compute) -> None:
    """Add ``compute()``'s block to the export's prior_check.json, when it
    has one. The exporters' last step: simulating takes a while, so by then
    the fit, its export and the media-share check are all on disk. A failed
    simulation is recorded; a file that can't be read or replaced is left
    as it is, without the block. Neither stops a finished fit."""
    import contextlib
    import json
    import os
    from pathlib import Path

    from .textfiles import write_text

    path = Path(export) / "prior_check.json"
    try:
        report = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    try:
        report[SALES_KEY] = compute()
    except Exception as e:
        report[SALES_KEY] = sales_not_assessed(f"simulating sales failed ({type(e).__name__}: {e})")
    part = path.with_name(path.name + ".part")       # swapped in whole, so the check is never half-written
    try:
        write_text(part, json.dumps(report, indent=1) + "\n")
        os.replace(part, path)
    except OSError:
        with contextlib.suppress(OSError):           # the leftover can be locked too
            part.unlink(missing_ok=True)


def prior_vs_posterior(prior: Mapping[str, Sequence[float]],
                       posterior: Mapping[str, Sequence[float]],
                       small_shift: float = 0.1) -> dict:
    """Per channel: prior and posterior median and 90% interval, and the
    shift. ``shift`` = 1 - overlap of the two 90% intervals over the prior's
    width: near 0 means the data barely moved the estimate, which is then
    labelled prior-driven (R23 c4)."""
    out = {}
    for c in sorted(set(prior) & set(posterior)):
        p, q = summarise(prior[c]), summarise(posterior[c])
        (pl, ph), (ql, qh) = p["ci"], q["ci"]
        width = ph - pl
        overlap = max(0.0, min(ph, qh) - max(pl, ql))
        narrowing = 1 - (qh - ql) / width if width > 0 else 0.0
        shift = 1 - overlap / width if width > 0 else 0.0
        moved = max(shift, narrowing)
        out[c] = {"prior": p, "posterior": q, "shift": shift, "narrowing": narrowing,
                  "prior_driven": bool(moved < small_shift)}
    return out
