"""Machine-checkable symptoms for the modelling knowledge base.

Each signal reads outputs the tools already produce (``design_experiment``,
``get_model_health``, ``get_channel_roi``, ``model_info.json``,
``scripts/data_checks.py``, a fit command's ``prior_check.json``, an
anomaly run) and returns::

    {"fired": bool, "applicable": bool, "kind": str | None,
     "values": {...}, "detail": str}

``applicable`` is False when the output doesn't carry what the signal
reads (sample A's exports have no weekly data, no posterior and no
configs); such a result never fires. Thresholds come from the entry's
``symptom.thresholds`` and are keyword arguments here.

Pure Python: the MCP server stays light (no numpy), so anything that needs
draws or a data table is summarised by the caller first (see the helpers
at the bottom).
"""
from __future__ import annotations

import math
from collections.abc import Callable, Mapping, Sequence
from statistics import median

from ..errors import InternalError


def _result(fired: bool, applicable: bool = True, kind: str | None = None,
            values: Mapping | None = None, detail: str = "") -> dict:
    return {"fired": bool(fired and applicable), "applicable": bool(applicable),
            "kind": kind if fired and applicable else None,
            "values": dict(values or {}), "detail": detail}


def _na(detail: str) -> dict:
    return _result(False, applicable=False, detail=detail)


def percent(x: float, below: float | None = None, above: float | None = None) -> str:
    """A share as a percent. With ``below`` or ``above`` (a threshold the
    value is under or over), enough decimals that it can't print as that
    threshold or beyond it: 0.097 under 0.10 is "9.7%", never "10%"."""
    for nd in range(0, 6):
        s = f"{x * 100:.{nd}f}"
        if not (below is not None and x < below and float(s) >= below * 100
                or above is not None and x > above and float(s) <= above * 100):
            break
    return s.replace("-", "\u2212") + "%"


# ------------------------------------------------------------- experiments

def design_partial_capture(design: Mapping, *, min_share: float = 0.9,
                           sustained_max_weeks: int = 13) -> dict:
    """A go-dark design whose measured weeks hold less than ``min_share`` of
    the change's eventual effect (``adstock_share_measured``, from
    ``design_experiment``'s ``spend.carryover`` or a grid cell's
    ``by_model``), or one read as a sustained level because no model
    exported adstock, over a test shorter than ``sustained_max_weeks``."""
    kind = design.get("design_type", "go_dark")
    if kind != "go_dark":
        return _na(f"a {kind} design, not a go-dark test")
    carry = (design.get("spend") or {}).get("carryover") or design.get("by_model") or {}
    shares = {m: v.get("adstock_share_measured") for m, v in carry.items()
              if isinstance(v, Mapping) and v.get("adstock_share_measured") is not None}
    if shares:
        low = {m: s for m, s in shares.items() if s < min_share}
        return _result(bool(low), kind="partial_capture", values={"adstock_share_measured": shares},
                       detail=(f"the measured weeks hold {min(shares.values()):.0%} of the eventual "
                               "effect" if low else "the measured weeks hold the effect"))
    weeks = design.get("weeks") or design.get("dark_weeks")
    sustained = any("sustained" in str(a) for a in design.get("assumptions") or [])
    if sustained and weeks is not None and weeks < sustained_max_weeks:
        return _result(True, kind="sustained_reading", values={"weeks": weeks},
                       detail=f"no model exported adstock, so a {weeks}-week test is read as a "
                              "sustained level, which overstates what it can measure")
    return _na("the design carries no carryover reading")


def placebo_draw_dependent(design: Mapping, *, min_separate_windows: int = 6,
                           max_null_sd_difference: float = 0.25) -> dict:
    """Placebo error that depends on which windows were drawn, or is
    overconfident: a random subset of windows (``reliability.strategy`` is
    "random"), overlapping windows without the separate ÷ overlapping
    likelihood weight, fewer separate windows than ``min_separate_windows``,
    or a main and separate-windows null sd more than
    ``max_null_sd_difference`` apart."""
    rel = design.get("reliability") if "reliability" in design else design
    if not isinstance(rel, Mapping):
        return _na("no placebo reliability in this output")
    found = []
    if rel.get("strategy") == "random":
        found.append(f"a random draw of {rel.get('n_folds')} windows")
    n, sep = rel.get("placebo_windows"), rel.get("separate_windows")
    weight = rel.get("likelihood_weight")
    if n is not None and sep is not None and n > sep and (weight is None or weight >= 0.999):
        found.append(f"{n} overlapping windows counted as independent")
    if rel.get("few_separate_windows") or (sep is not None and sep < min_separate_windows):
        found.append(f"{sep} separate windows")
    diff = rel.get("null_sd_relative_difference")
    if diff is not None and diff > max_null_sd_difference:
        found.append(f"null sd differs {diff:.0%} from the separate windows'")
    if not found and n is None and "strategy" not in rel:
        return _na("no placebo windows in this output")
    return _result(bool(found), kind="draw_dependent",
                   values={k: rel.get(k) for k in ("strategy", "n_folds", "placebo_windows",
                                                   "separate_windows", "likelihood_weight",
                                                   "null_sd_relative_difference") if k in rel},
                   detail="; ".join(found) or "every window used, weighted to the separate count")


def prior_overridden(shifts: Mapping[str, Mapping], *, min_move_share: float = 0.25) -> dict:
    """A calibration prior the posterior didn't follow.

    ``shifts``: {channel: {"before": ROI of the uncalibrated fit, "after":
    ROI of the calibrated fit, "prior_median": the calibration prior's
    median}}. Fires for a channel whose ROI moved less than
    ``min_move_share`` of the way from ``before`` towards the prior's median
    (or away from it): the data's evidence, right or confounded, outweighed
    the prior."""
    if not shifts:
        return _na("no calibrated channels to compare")
    moved = {}
    for ch, s in shifts.items():
        gap = s["prior_median"] - s["before"]
        if gap == 0:
            continue
        moved[ch] = round((s["after"] - s["before"]) / gap, 4)
    found = {c: m for c, m in moved.items() if m < min_move_share}
    return _result(bool(found), kind="prior_overridden", values={"move_share": moved},
                   detail=(f"{', '.join(found)}: the posterior moved {', '.join(f'{m:.0%}' for m in found.values())} "
                           "of the way to the calibration prior's median; strong evidence in the "
                           "data outweighed it. Add the experiment as a likelihood instead.")
                   if found else "")


def calibration_targets_switch_off(calibration_record: Mapping | None) -> dict:
    """A go-dark experiment used for calibration (``model_info.json``
    ``calibration_experiments.used``) without ``target:
    "experiment_prediction"``: today every engine's input compares the
    test with a sustained or switch-off quantity."""
    if not calibration_record or not calibration_record.get("used"):
        return _na("no registry experiments were used to calibrate this fit")
    dark = [u.get("id") for u in calibration_record["used"] if u.get("design_type") == "go_dark"]
    target = calibration_record.get("target")
    fired = bool(dark) and target != "experiment_prediction"
    return _result(fired, kind="switch_off_target",
                   values={"go_dark_experiments": dark, "mode": calibration_record.get("mode"),
                           "target": target},
                   detail=(f"go-dark test(s) {', '.join(map(str, dark))} calibrate a "
                           f"{calibration_record.get('mode')} input, not the model's prediction "
                           "of the same experiment") if fired else "")


# ------------------------------------------------------------------ health

def readout_confounded(check: Mapping, *, max_drift_share: float = 0.5,
                       max_driver_z: float = 1.5) -> dict:
    """An experiment readout that may measure more than the test: a screen
    for review before calibration, not a verdict.

    ``check`` (one test from a readout check, e.g. business E's
    ``readout_checks.json``): ``window`` {``readout``: the readout's post
    weeks, ``record``: the measured weeks the record says}; ``lift_pct``;
    ``pre_gap_drift_pct``: how far the test region's gap to the controls
    moved between the readout's pre weeks and the weeks just before the
    test; ``driver_z``: {driver: difference in differences over its usual
    weekly spread} for drivers the test didn't change. Fires (kinds in this
    order) on a window mismatch; on a drift of at least ``max_drift_share``
    of the lift; on any driver at ``max_driver_z`` or more, or in
    ``changed_from_flat`` ({driver: change}: no spread before the test to
    measure it against, and it changed)."""
    win = check.get("window") or {}
    if "lift_pct" not in check:
        return _na("no readout")
    found, values = [], {}
    if win.get("readout") is not None and win.get("record") is not None and win["readout"] != win["record"]:
        found.append("window_mismatch")
        values["window"] = {"readout": win["readout"], "record": win["record"]}
    drift, lift = check.get("pre_gap_drift_pct"), abs(float(check["lift_pct"]))
    if drift is not None and abs(drift) >= max_drift_share * lift:
        found.append("pre_trend")
        values["pre_gap_drift_pct"] = drift
    moved = {k: z for k, z in (check.get("driver_z") or {}).items()
             if z is not None and abs(z) >= max_driver_z}
    flat = dict(check.get("changed_from_flat") or {})
    if moved or flat:
        found.append("driver_moved")
        values["drivers_moved"] = moved
    if flat:
        values["changed_from_flat"] = flat
    values["found"] = found
    detail = {"window_mismatch": "the record's measured weeks aren't the readout's",
              "pre_trend": "the test region's gap to the controls moved before the test",
              "driver_moved": "a driver the test didn't change moved in the test region: "
                              + ", ".join([*moved, *flat])}
    return _result(bool(found), kind=found[0] if found else None, values=values,
                   detail="; ".join(detail[f] for f in found)
                   + (" (a screen: check the readout before calibrating with it)" if found else ""))


def converged_but_wrong(health: Mapping, roi: Mapping, reference: Mapping, *,
                        z: float = 2.0) -> dict:
    """Health doesn't fail (``get_model_health`` ``status``), yet a reference
    the model hasn't seen lies outside its ROI interval
    (``get_channel_roi`` ``roi_ci``) by more than ``z`` of the reference's
    standard error: a lift test on real data, the known truth on simulated
    data (standard error 0)."""
    status = health.get("status")
    ci = roi.get("roi_ci")
    if status is None or not ci or reference.get("roi") is None:
        return _na("needs a health status, an ROI interval and a reference ROI")
    if status == "FAIL":
        return _result(False, detail="health already fails: read the failed checks first")
    ref, se = float(reference["roi"]), float(reference.get("standard_error") or 0.0)
    lo, hi = float(ci[0]), float(ci[1])
    outside = ref + z * se < lo or ref - z * se > hi
    return _result(outside, kind="interval_misses_reference",
                   values={"status": status, "roi": roi.get("roi"), "roi_ci": [lo, hi],
                           "reference": ref, "reference_se": se,
                           "reference_source": reference.get("source")},
                   detail=(f"health {status}, but the {reference.get('source', 'reference')} ROI "
                           f"{ref:.2f} lies outside {lo:.2f} to {hi:.2f}") if outside else "")


def split_chains(chains: Mapping, *, max_r_hat: float = 1.05, stuck_sd: float = 5.0,
                 min_mode_gap: float = 0.3, max_lag1: float = 0.5) -> dict:
    """With R-hat above ``max_r_hat``, tell a stuck chain from competing modes.

    ``chains``: ``max_r_hat``; optionally ``lp_mean`` and ``lp_sd`` per chain
    (``sample_stats.lp``); ``param_means`` {name: [mean per chain]} and
    ``lag1`` {name: [lag-1 autocorrelation per chain]} for the parameter
    group R-hat names. A chain whose mean log-probability is more than
    ``stuck_sd`` pooled within-chain sds below the median of the others is
    stuck; chains that mix within themselves (lag-1 below ``max_lag1``)
    while a parameter's chain means differ by ``min_mode_gap`` or more are
    competing modes.

    ``chains`` may instead be an export's model_info (with its ``chains``
    block, written by every exporter from v0.10): see
    ``chains_from_model_info``. That block has no lag-1, so a split with no
    stuck chain is read as competing modes and the result says mixing was
    assumed."""
    if "chains" in chains and "health" in chains:
        chains = chains_from_model_info(chains)
    rhat = chains.get("max_r_hat")
    if rhat is None:
        return _na("no R-hat")
    if rhat <= max_r_hat:
        return _result(False, detail=f"R-hat {rhat:.3f} is within {max_r_hat}")
    lp, sd = chains.get("lp_mean"), chains.get("lp_sd")
    values: dict = {"max_r_hat": rhat}
    if lp and sd and len(lp) > 1:
        pooled = math.sqrt(sum(s * s for s in sd) / len(sd))
        gaps = [(median([x for j, x in enumerate(lp) if j != i]) - lp[i]) / pooled
                for i in range(len(lp))]
        values.update(lp_gap_sd=[round(g, 2) for g in gaps], pooled_lp_sd=round(pooled, 2))
        worst = max(range(len(gaps)), key=lambda i: gaps[i])
        if gaps[worst] > stuck_sd:
            return _result(True, kind="stuck_chain", values={**values, "stuck_chain": worst},
                           detail=f"chain {worst}'s log-probability is {gaps[worst]:.1f} sd below "
                                  "the others: a stuck chain, not a mode")
    means, lag1 = chains.get("param_means") or {}, chains.get("lag1")
    means = {k: [x for x in v if x is not None] for k, v in means.items()}
    split = {k: round(max(v) - min(v), 3) for k, v in means.items()
             if len(v) > 1 and max(v) - min(v) >= min_mode_gap}
    if chains.get("roi"):
        values["roi_by_chain"] = {k: chains["roi"][k] for k in split if k in chains["roi"]}
    if lag1 is None:
        mixing, how = True, " (lag-1 isn't in the export: mixing assumed)"
    else:
        mixing, how = all(max(lag1.get(k, [0.0])) < max_lag1 for k in split), ""
    if split and mixing:
        return _result(True, kind="competing_modes", values={**values, "split": split},
                       detail="chains mix within themselves but settle on different values of "
                              + ", ".join(split) + how)
    return _result(True, kind="unmixed", values=values,
                   detail="R-hat is high with no stuck chain or clean mode split found")


def level_tradeoff(levels: Mapping, *, max_r_hat: float = 1.05, min_level_gap: float = 0.2,
                   max_combined_share: float = 0.25) -> dict:
    """A national baseline and the regions' offsets trading a constant
    between chains: each chain moves the national level by some amount and
    every region's offset the other way, and the fit is unchanged.

    ``levels``: ``national`` [the national baseline's mean level per chain,
    e.g. Meridian ``mu_t`` averaged over time]; ``combined`` [national plus
    the regions' mean offset (``tau_g``) per chain; at least the extremes];
    optionally ``max_r_hat`` (on the baseline). Fires when the national
    level's chain means differ by ``min_level_gap`` or more while the
    combined level's differ by at most ``max_combined_share`` of that. A
    control trading with the baseline instead moves the combined level too
    (and shows in the control's coefficient)."""
    national, combined = levels.get("national") or [], levels.get("combined") or []
    rhat = levels.get("max_r_hat")
    if len(national) < 2 or len(combined) < 2:
        return _na("needs the national and combined levels for two chains or more")
    if rhat is not None and rhat <= max_r_hat:
        return _result(False, detail=f"R-hat {rhat:.3f} is within {max_r_hat}")
    gap, spread = max(national) - min(national), max(combined) - min(combined)
    values = {"national_gap": round(gap, 3), "combined_spread": round(spread, 3)}
    if gap < min_level_gap:
        return _result(False, values=values, detail=f"national level differs by {gap:.2f} across chains")
    fired = spread <= max_combined_share * gap
    return _result(fired, kind="level_tradeoff", values=values,
                   detail=(f"the national level differs by {gap:.2f} across chains but national plus "
                           f"the regions' mean by {spread:.2f}: the chains trade a constant, the fit "
                           "is the same") if fired else
                   f"the combined level moves too ({spread:.2f} against {gap:.2f})")


def indicator_controls(control_support: Mapping[str, Mapping], *, engine: str,
                       max_share: float = 0.05) -> dict:
    """Indicator-like controls given to an engine that standardises each
    control column and fits a coefficient per region (Meridian's gamma_gc).

    ``control_support``: {control: {"nonzero": region-weeks where it isn't
    0, "cells": all region-weeks, "geos": regions where it isn't 0}} for the
    config's controls (``control_support`` below builds it). A control
    nonzero in one region and at most ``max_share`` of cells becomes, after
    standardising, a near-constant offset in every other region-week: with
    a coefficient per region it acts as an extra intercept that trades with
    the baseline."""
    if engine != "meridian":
        return _na(f"{engine} doesn't standardise controls with a coefficient per region")
    if not control_support:
        return _na("no controls")
    found = {c: s["nonzero"] for c, s in control_support.items()
             if s["cells"] and s["geos"] == 1 and s["nonzero"] / s["cells"] <= max_share}
    return _result(bool(found), kind="indicator_as_intercept", values={"controls": found},
                   detail=(f"{len(found)} control(s) nonzero in one region only ({', '.join(found)}): "
                           "after standardising each is a near-constant offset elsewhere, and with a "
                           "coefficient per region an extra intercept. Mask those region-weeks "
                           "instead (exclude_geo_weeks).") if found else "")


def carryover_swap(chain_means: Mapping[str, Sequence[float]], data_checks: Mapping, *,
                   min_gap: float = 0.3, min_correlation: float = 0.5,
                   column_of: Mapping[str, str] | None = None) -> dict:
    """Two correlated channels whose carryover swaps between chains: one
    chain long on A and short on B, another the reverse, by ``min_gap`` or
    more, for a pair whose within-geo spend correlation
    (``data_checks`` ``correlation.within_geo``) is ``min_correlation`` or
    more. ``chain_means``: the adstock parameter's mean per chain, by
    channel; ``column_of`` maps a channel to its data column (default
    ``<channel>_spend``)."""
    if "chains" in chain_means or "health" in chain_means:   # an export's model_info; older ones have no chains
        chain_means = ((chain_means.get("chains") or {}).get("carryover") or {}).get("mean") or {}
    chain_means = {c: v for c, v in chain_means.items() if v and None not in v}
    corr = ((data_checks.get("correlation") or {}).get("within_geo")) or {}
    if not chain_means or not corr:
        return _na("needs per-chain carryover means and the data checks' correlations")
    col = (lambda c: (column_of or {}).get(c, f"{c}_spend"))
    found = []
    chans = sorted(chain_means)
    for i, a in enumerate(chans):
        for b in chans[i + 1:]:
            r = (corr.get(col(a)) or {}).get(col(b))
            if r is None or r < min_correlation:
                continue
            ma, mb = chain_means[a], chain_means[b]
            swaps = [(p, q) for p in range(len(ma)) for q in range(p + 1, len(ma))
                     if abs(ma[p] - ma[q]) >= min_gap and abs(mb[p] - mb[q]) >= min_gap
                     and (ma[p] - ma[q]) * (mb[p] - mb[q]) < 0]
            if swaps:
                p, q = swaps[0]
                found.append({"pair": [a, b], "chains": [p, q], "within_geo": r,
                              a: [ma[p], ma[q]], b: [mb[p], mb[q]]})
    return _result(bool(found), kind="carryover_swap", values={"swaps": found},
                   detail=(" and ".join(f"{s['pair'][0]}/{s['pair'][1]}" for s in found)
                           + " swap long carryover between chains") if found else "")


def prior_edge(comparison: Mapping[str, Mapping], *, tolerance: float = 0.05,
               min_narrowing: float = 0.5) -> dict:
    """A posterior piled against its prior's edge: the posterior 90%
    interval's upper (or lower) end within ``tolerance`` of the prior's and
    the posterior at least ``min_narrowing`` narrower, with its median moved
    towards that end. Reads ``rapid_mmm.priors.prior_vs_posterior``."""
    if not comparison:
        return _na("no prior-versus-posterior comparison")
    pinned = {}
    for name, c in comparison.items():
        (pl, ph), (ql, qh) = c["prior"]["ci"], c["posterior"]["ci"]
        pm, qm = c["prior"]["median"], c["posterior"]["median"]
        narrow = c.get("narrowing", 1 - (qh - ql) / (ph - pl) if ph > pl else 0.0)
        if narrow < min_narrowing:
            continue
        if abs(qh - ph) <= tolerance and qm > pm:
            pinned[name] = "upper"
        elif abs(ql - pl) <= tolerance and qm < pm:
            pinned[name] = "lower"
    return _result(bool(pinned), kind="prior_edge", values={"pinned": pinned},
                   detail=", ".join(f"{k} at the prior's {v} edge" for k, v in pinned.items()))


def prior_gate(prior_check: Mapping, *, low: float = 0.01, high: float = 0.30) -> dict:
    """Media's prior predictive share of the outcome (``prior_check.json``
    ``gate.media_share.ci``, 90%) outside ``low`` to ``high``."""
    gate = prior_check.get("gate") or {}
    ci = (gate.get("media_share") or {}).get("ci")
    if not ci:
        return _na("no prior predictive check")
    lo, hi = float(ci[0]), float(ci[1])
    fired = lo < low or hi > high
    return _result(fired, kind="prior_media_share", values={"media_share_ci": [lo, hi]},
                   detail=f"media's prior share of the outcome is {percent(lo, below=low)} to "
                          f"{percent(hi, above=high)} (90%)")


# -------------------------------------------------------------------- data

def demand_following(data_checks: Mapping, *, min_seasonal_share: float = 0.85) -> dict:
    """A channel whose national weekly spend is ``min_seasonal_share`` or
    more explained by the season, holiday, temperature and a trend
    (``data_checks`` ``channels.<c>.seasonal_share``): little of its
    variation is left to identify it against demand."""
    ch = data_checks.get("channels") or {}
    shares = {c: v["seasonal_share"] for c, v in ch.items() if v.get("seasonal_share") is not None}
    if not shares:
        return _na("no data checks")
    hit = {c: s for c, s in shares.items() if s >= min_seasonal_share}
    return _result(bool(hit), kind="demand_following", values={"seasonal_share": hit},
                   detail=", ".join(f"{c}: {s:.0%} of spend follows the season" for c, s in hit.items()))


def mediator_controls(r_squared: Mapping[str, float | None], *, declared: Sequence[str] = (),
                      min_r_squared: float = 0.3) -> dict:
    """A control whose within-geo variation the channels' adstocked, lagged
    spend explains with R² of ``min_r_squared`` or more (``r_squared``, from
    rapid_mmm.diagnose's mediator check) and that the user hasn't declared a
    mediator: it may sit between media and sales, or be planned alongside
    media. Declared mediators never fire (the user has weighed them)."""
    if not r_squared:
        return _na("no controls")
    hit = {c: r for c, r in r_squared.items()
           if r is not None and r >= min_r_squared and c not in set(declared)}
    return _result(bool(hit), kind="mediator_control", values={"r_squared": hit},
                   detail=", ".join(f"{c}: media explain {r:.0%} of it within geo" for c, r in hit.items()))


def vif_misses_pairs(data_checks: Mapping, *, max_vif: float = 10.0,
                     min_pair_correlation: float = 0.7) -> dict:
    """No VIF above ``max_vif`` (``data_checks`` ``vif_over_10``), yet a
    pair of channels correlates ``min_pair_correlation`` or more within geo
    (``correlated_pairs``): VIF passes while the pair can't be separated."""
    if "correlated_pairs" not in data_checks:
        return _na("no data checks")
    if data_checks.get("vif_over_10"):
        return _result(False, detail="VIF already flags collinearity here")
    pairs = [p for p in data_checks["correlated_pairs"] if p.get("within_geo", 0) >= min_pair_correlation]
    return _result(bool(pairs), kind="vif_misses_pairs",
                   values={"pairs": [[p["a"], p["b"], p["within_geo"]] for p in pairs]},
                   detail=", ".join(f"{p['a']}-{p['b']} {p['within_geo']:.2f}" for p in pairs))


def raw_controls(config: Mapping, control_cv: Mapping[str, float], *, engine: str,
                 max_cv: float = 0.05) -> dict:
    """PyMC-Marketing given controls in raw units (no
    ``model_spec.control_scaling``) where a control's median within-geo
    coefficient of variation is below ``max_cv``: with a per-geo
    coefficient it is nearly constant per geo, a second intercept."""
    if engine != "pymc":
        return _na(f"{engine} scales its controls itself")
    if not config.get("control_columns"):
        return _na("no controls")
    if (config.get("model_spec") or {}).get("control_scaling") == "standardise":
        return _result(False, detail="controls are standardised")
    flat = {c: v for c, v in control_cv.items() if v < max_cv}
    return _result(bool(flat), kind="raw_controls", values={"within_geo_cv": flat},
                   detail=", ".join(f"{c} varies {v:.1%} within geo" for c, v in flat.items()))


def baseline_speed(timescales: Mapping[str, Mapping], *, max_ratio: float = 2.0) -> dict:
    """Engines' baselines move at different speeds. ``timescales``: per
    engine ``{"kind": "knots", "spacing_weeks": w}``, ``{"kind":
    "lengthscale", "median": m, ...}`` (a lengthscale prior, weeks) or
    ``{"kind": "none"}`` (no smooth baseline: a trend or a constant). Fires
    when some engines have a smooth baseline and others none, or when the
    typical timescales (knot spacing, the lengthscale prior's median)
    differ by more than ``max_ratio``."""
    if len(timescales) < 2:
        return _na("needs two or more engines")
    smooth = {e: t for e, t in timescales.items() if t.get("kind") != "none"}
    none = sorted(e for e in timescales if e not in smooth)
    found = []
    if smooth and none:
        found.append(f"{', '.join(none)} without a smooth baseline beside {', '.join(sorted(smooth))}")
    weeks = {e: t["spacing_weeks"] if t["kind"] == "knots" else t["median"] for e, t in smooth.items()}
    if len(weeks) > 1 and max(weeks.values()) > max_ratio * min(weeks.values()):
        found.append("timescales " + ", ".join(f"{e} {w:.1f} weeks" for e, w in weeks.items()))
    return _result(bool(found), kind="baseline_speed",
                   values={"timescales": dict(timescales), "weeks": weeks},
                   detail="; ".join(found))


def flight_timing(stats: Mapping[str, Mapping], *, max_on_share: float = 0.9,
                  min_outcome_ratio: float = 1.10) -> dict:
    """A flighted channel (on air in less than ``max_on_share`` of national
    weeks) whose on-air weeks average ``min_outcome_ratio`` or more of the
    outcome in its off-air weeks. ``stats`` from ``flighting_stats``."""
    if not stats:
        return _na("no flighting statistics")
    hit = {c: s["outcome_ratio"] for c, s in stats.items()
           if s.get("outcome_ratio") is not None and s["on_share"] < max_on_share
           and s["outcome_ratio"] >= min_outcome_ratio}
    return _result(bool(hit), kind="flights_in_high_weeks", values={"outcome_ratio": hit},
                   detail=", ".join(f"{c}: on-air weeks sell {r - 1:.0%} more" for c, r in hit.items()))


def wider_than_prior(contractions: Mapping[str, float | None], *, max_contraction: float = -0.2) -> dict:
    """Channels whose posterior is wider than their prior on the log scale:
    a contraction (1 - posterior 90% log width / prior's) below
    ``max_contraction``. ``contractions`` by channel, from grading's prior
    part; None where it isn't assessed."""
    known = {c: v for c, v in contractions.items() if v is not None}
    if not known:
        return _na("no contraction assessed")
    hit = {c: v for c, v in known.items() if v < max_contraction}
    return _result(bool(hit), kind="posterior_wider_than_prior", values={"contraction": hit},
                   detail=", ".join(f"{c}: contraction {v:.2f}" for c, v in hit.items()))


def anomalies_at_low_driver(run: Mapping, driver: Mapping[tuple, float], *, driver_name: str,
                            quantile: float = 0.05, min_share: float = 0.2,
                            min_count: int = 2) -> dict:
    """Low anomaly flags (an anomaly run's ``events`` with direction "low")
    that fall in a known driver's bottom ``quantile`` (OSA, distribution):
    ``min_count`` or more, and ``min_share`` or more of the low flags.
    ``driver`` maps (geo, week) to the driver's value at the flagged rows'
    grain; its quantile is taken over every value given."""
    events = [e for e in run.get("events") or [] if e.get("direction") == "low"]
    if not driver:
        return _na(f"no {driver_name} values")
    if not events:
        return _result(False, detail="no low flags")
    vals = sorted(driver.values())
    cut = vals[max(0, min(len(vals) - 1, int(quantile * (len(vals) - 1))))]
    at = [e for e in events if driver.get((e["geo"], e["first_week"]), math.inf) <= cut]
    share = len(at) / len(events)
    fired = len(at) >= min_count and share >= min_share
    return _result(fired, kind="anomaly_is_a_driver",
                   values={"low_flags": len(events), "at_low_driver": len(at),
                           "driver_cut": cut, "weeks": [f"{e['geo']} {e['first_week']}" for e in at]},
                   detail=(f"{len(at)} of {len(events)} low flags are weeks with {driver_name} at or "
                           f"below {cut:.3g}") if fired else "")


SIGNALS: dict[str, Callable[..., dict]] = {f.__name__: f for f in (
    design_partial_capture, placebo_draw_dependent, calibration_targets_switch_off, prior_overridden,
    readout_confounded,
    converged_but_wrong, split_chains, level_tradeoff, indicator_controls, carryover_swap, prior_edge, prior_gate,
    demand_following, mediator_controls, vif_misses_pairs, raw_controls, baseline_speed, flight_timing,
    anomalies_at_low_driver, wider_than_prior)}


# ------------------------------------------------- helpers (caller-side)

def flighting_stats(rows: Sequence[Mapping], *, date: str, outcome: str,
                    spend_columns: Sequence[str]) -> dict:
    """National on-air share and on/off-air outcome ratio per channel, from
    geo-week rows (summed by week)."""
    weeks: dict = {}
    for r in rows:
        w = weeks.setdefault(r[date], {"_y": 0.0, **{c: 0.0 for c in spend_columns}})
        w["_y"] += float(r[outcome])
        for c in spend_columns:
            w[c] += float(r[c] or 0)
    out = {}
    for c in spend_columns:
        on = [w["_y"] for w in weeks.values() if w[c] > 0]
        off = [w["_y"] for w in weeks.values() if w[c] <= 0]
        out[c] = {"on_share": len(on) / len(weeks),
                  "outcome_ratio": (sum(on) / len(on)) / (sum(off) / len(off)) if on and off else None}
    return out


def baseline_timescale(engine: str, config: Mapping, n_weeks: int) -> dict:
    """How fast an engine's baseline can move, from its fit config, in weeks:
    knot spacing (hb's spline, Meridian's knots), a lengthscale prior's 90%
    interval (PyMC-Marketing's time-varying intercept; needs scipy), or
    none (a trend or a constant)."""
    spec = config.get("model_spec") or {}
    if engine == "hb":
        b = spec.get("baseline") or {}
        if b.get("type") == "spline":
            return {"kind": "knots", "spacing_weeks": (n_weeks - 1) / (int(b["knots"]) - 1)}
        return {"kind": "none"}
    if engine == "meridian":
        # Meridian's default (None) for a geo model is one knot per time period.
        k = spec.get("knots")
        if k == 1:
            return {"kind": "none"}
        if isinstance(k, int) and 1 < k < n_weeks:
            return {"kind": "knots", "spacing_weeks": (n_weeks - 1) / (k - 1)}
        return {"kind": "knots", "spacing_weeks": 1.0}
    if engine == "pymc":
        if not spec.get("time_varying_intercept"):
            return {"kind": "none"}
        from scipy.stats import invgamma

        ls = spec.get("intercept_lengthscale") or {"mu": 5.0, "sigma": 10.0}  # PyMC-Marketing 1.5
        mu, sd = float(ls["mu"]), float(ls["sigma"])
        a = mu * mu / (sd * sd) + 2
        d = invgamma(a, scale=mu * (a - 1))
        return {"kind": "lengthscale", "q05": float(d.ppf(0.05)), "median": float(d.ppf(0.5)),
                "q95": float(d.ppf(0.95))}
    raise InternalError(f"unknown engine {engine!r}")


def control_support(rows: Sequence[Mapping], controls: Sequence[str], *, geo: str) -> dict:
    """indicator_controls' input from the fit data's rows (e.g. csv.DictReader)."""
    out = {c: {"nonzero": 0, "cells": 0, "geos": set()} for c in controls}
    for r in rows:
        for c in controls:
            s = out[c]
            s["cells"] += 1
            if float(r[c] or 0) != 0:
                s["nonzero"] += 1
                s["geos"].add(r[geo])
    return {c: {**s, "geos": len(s["geos"])} for c, s in out.items()}


def chains_from_model_info(model_info: Mapping) -> dict:
    """split_chains' input from an export: ``health.max_r_hat`` and the
    ``chains`` block (per-chain carryover means, ROI, log-density mean and
    sd, divergences). Mode splits are judged on carryover; ROI per chain is
    reported beside them. Pure Python."""
    block = model_info.get("chains") or {}
    health = model_info.get("health") or {}
    out: dict = {"max_r_hat": health.get("max_r_hat"),
                 "param_means": dict((block.get("carryover") or {}).get("mean") or {}),
                 "roi": dict(block.get("roi") or {})}
    ld = block.get("log_density") or {}
    if ld.get("mean") and ld.get("sd") and None not in ld["mean"] + ld["sd"]:
        out["lp_mean"], out["lp_sd"] = ld["mean"], ld["sd"]
    return out


def chain_summary(draws, lp=None) -> dict:
    """Per-chain means and lag-1 autocorrelation of a (chain, draw, ...)
    array (the last axis is named by index), and per-chain mean and sd of
    log-probability. Imports numpy, so callers outside the server use it."""
    import numpy as np

    a = np.asarray(draws, dtype=float)
    a = a.reshape(a.shape[0], a.shape[1], -1)
    means = a.mean(axis=1)
    lag1 = [[float(np.corrcoef(a[c, :-1, k], a[c, 1:, k])[0, 1]) for c in range(a.shape[0])]
            for k in range(a.shape[2])]
    out = {"param_means": {str(k): means[:, k].tolist() for k in range(a.shape[2])},
           "lag1": {str(k): lag1[k] for k in range(a.shape[2])}}
    if lp is not None:
        x = np.asarray(lp, dtype=float)
        out["lp_mean"], out["lp_sd"] = x.mean(axis=1).tolist(), x.std(axis=1).tolist()
    return out
