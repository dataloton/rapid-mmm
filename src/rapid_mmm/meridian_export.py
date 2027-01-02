"""Fit a Google Meridian MMM and export its results for rapid-mmm.

This is the offline half of rapid-mmm: it runs where Meridian and TensorFlow
are installed (a laptop, a GPU box or Colab), and writes the plain files the
MCP server reads. The server itself never imports Meridian.

    pip install -e ".[meridian]"

    # Fit from a CSV described by a JSON config, then export
    rapid-mmm-fit --config fit_config.json --out results/

    # Or export a model you already fitted and saved
    rapid-mmm-export --model model.binpb --out results/

Besides ROI and response curves, the export carries fit diagnostics (from
Meridian's ModelReviewer and predictive accuracy, including holdout metrics)
and records which channels were calibrated with lift tests.

See docs/engines.md, "Fit and export with Meridian".
"""

from __future__ import annotations

import argparse
import csv
import datetime
import io
import json
import math
import sys
import tempfile
from collections import defaultdict
from collections.abc import Mapping
from contextlib import contextmanager
from pathlib import Path
from typing import NoReturn

from . import currencies, data_check, data_file, outcomes, regions
from .calibrate import pull_for_fit, refuse_registered_rows, stamp
from .data_changes import PROFILE, read_data, write_profile
from .errors import UserValueError, require_extra, user_message
from .health_rules import apply_standard, posterior_sampler_numbers, with_fit_check
from .history import record_run
from .textfiles import write_text
from .export_common import (  # noqa: F401  (re-exported for existing imports)
    DEFAULT_MULTIPLIERS,
    MROI_MULTIPLIER,
    _num,
    _parse_date,
    holdout_rows,
    parse_holdout,
    record_fit_identity,
    register_export,
    restored_on_failure,
    say,
    spend_range_fields,
    stamp_fingerprint,
    stamp_spend_range,
    carry_forward,
    data_fingerprint,
    fingerprints_differ,
    read_info,
    same_fit_file,
    write_export,
    CONTRACTION_DRAWS,
    POSTERIOR_ROI_METHOD,
    thin_indices,
)

# Readable names and per-channel explanations for Meridian's review checks.
_CHECK_NAMES = {
    "ConvergenceCheckResult": "Convergence",
    "BaselineCheckResult": "Baseline",
    "BayesianPPPCheckResult": "Posterior predictive check",
    "GoodnessOfFitCheckResult": "Goodness of fit",
    "ROIConsistencyCheckResult": "ROI consistency",
    "PriorPosteriorShiftCheckResult": "Prior-posterior shift",
    "ImplausibleROICheckResult": "Implausible ROI",
    "HighVarianceCheckResult": "High variance",
    "PotentialBiasCheckResult": "Potential bias",
}
_CHANNEL_FLAGS = {
    "ROI consistency": "its ROI estimate sits in the tail of its prior",
    "Prior-posterior shift": "the data barely moved its ROI away from the prior, "
                             "so the ROI mostly reflects the prior assumption",
    "Implausible ROI": "its ROI is implausibly high or low",
    "High variance": "its ROI is very uncertain",
    "Potential bias": "its spend has very low correlation with every control "
                      "variable, so a missing confounder could bias its ROI",
}
_METRICS = {"R_Squared": "r_squared", "MAPE": "mape", "wMAPE": "wmape"}
# Meridian's holdout masks only the likelihood: the KPI's scaling (mean and
# standard deviation over every geo and week, KpiTransformer) and the
# total-KPI prior inputs include the held-out weeks. Confirmed on Meridian
# 2.2.2 by perturbing only held-out revenue; tests/test_meridian_fit.py keeps
# a strict xfail that fails once Meridian stops leaking. A clean alternative
# (a second fit on the training weeks only, forecasting forward) is future work.
HOLDOUT_LEAK = ("Not a clean holdout: Meridian's KPI scaling includes the held-out weeks "
                "(its holdout masks only the likelihood), so the held-out fit is "
                "somewhat optimistic.")
# A fit whose KPI scaling was patched to the training weeks
# (examples/meridian_business_f/fit_meridian_f.py) records the patch and its
# checks in this file, beside the export.
TRAIN_ONLY_FILE = "train_only_scaling.json"
TRAIN_ONLY_CHECKS = ("a_numpy_reproduces_meridian", "b_training_weeks_only",
                     "c_holdout_revenue_ignored", "d_forward_and_inverse",
                     "e_same_held_out_weeks_as_meridian")
# Still a holdout_leak: the scaling is fixed, the prior inputs aren't, so no
# tool may read the holdout as clean.
TRAIN_ONLY_HOLDOUT = ("Train-only KPI scaling applied: no held-out revenue in the KPI scaling. "
                      "Meridian's total-KPI prior inputs still use every week.")

_EVAL_SETS = {"All Data": "all", "Train": "train", "Test": "test"}


# ------------------------------------------------------- config (no Meridian)

def parse_calibration(tests: list | None) -> list[dict]:
    """Validate the fit config's ``calibration`` list of lift tests.

    Each entry: ``channel``, ``roi`` (the test's ROI point estimate),
    ``standard_error``, ``start_date``, ``end_date``, ``total_spend`` (spend
    on the channel during the test) and optional ``kpi_type`` ("revenue" or
    "non_revenue"; for non-revenue tests ``roi`` is incremental KPI per unit
    of spend).
    """
    if not tests:
        return []
    if not isinstance(tests, list):
        raise UserValueError(
            what="calibration must be a list of lift tests.",
            why=f"the config's calibration is a {type(tests).__name__}, not a list.",
            next_step=('write it as [{"channel": ..., "roi": ..., "standard_error": ..., '
                       '"start_date": ..., "end_date": ..., "total_spend": ...}].'))
    out = []
    for i, t in enumerate(tests):
        where = f"calibration[{i}]"
        missing = [k for k in ("channel", "roi", "standard_error", "start_date",
                               "end_date", "total_spend") if k not in t]
        if missing:
            raise UserValueError(
                what=f"{where} is missing {', '.join(missing)}.",
                why=("each lift test needs channel, roi, standard_error, start_date, "
                     "end_date and total_spend."),
                next_step=f"add {', '.join(missing)} to {where} in the fit config.")
        se, spend = float(t["standard_error"]), float(t["total_spend"])
        if se <= 0:
            raise UserValueError(
                what=f"{where}.standard_error must be positive, got {se}.",
                why="it sets how much the test is trusted, and zero or less means nothing.",
                next_step="give the test's standard error from its readout, above 0.")
        if spend <= 0:
            raise UserValueError(
                what=f"{where}.total_spend must be positive, got {spend}.",
                why="the test's ROI is spread over the spend on the channel during the test.",
                next_step="give the channel's spend during the test, above 0.")
        start = _parse_date(t["start_date"], f"{where}.start_date")
        end = _parse_date(t["end_date"], f"{where}.end_date")
        if start > end:
            raise UserValueError(
                what=f"{where} ends before it starts ({start} to {end}).",
                why="a test runs from its start_date to a later end_date.",
                next_step="swap the two dates, or correct the one that's wrong.")
        kpi_type = outcomes.meridian_type(t.get("kpi_type", "revenue"))
        if kpi_type not in ("revenue", "non_revenue"):
            raise UserValueError(
                what=f"{where}.kpi_type must be 'revenue' or 'non_revenue', got {kpi_type!r}.",
                why="Meridian reads a test's roi as revenue or as incremental KPI per unit of spend.",
                next_step="set kpi_type to 'revenue' or 'non_revenue', or leave it out for revenue.")
        out.append({"channel": str(t["channel"]), "experiment_roi": float(t["roi"]),
                    "standard_error": se, "start_date": start, "end_date": end,
                    "total_spend": spend, "kpi_type": kpi_type})
    return out


def calibration_record(tests: list[dict]) -> dict:
    """Group parsed lift tests by channel for model_info.json."""
    by_channel: dict[str, list[dict]] = defaultdict(list)
    for t in tests:
        by_channel[t["channel"]].append({k: v for k, v in t.items() if k != "channel"})
    return {"method": "Lift-test ROI priors built with Meridian's CalibrationBuilder",
            "channels": dict(by_channel)}


def meridian_carryover(mmm, channels, keep) -> dict:
    """Each paid media channel's adstock as fitted: ``alpha_m`` at the
    exported draws (``keep`` indexes the (chain, draw)-flattened samples,
    as the curve draws do), with the model spec's own ``max_lag`` (lags
    0..max_lag, so max_lag + 1 weights), its decay function per channel
    (``adstock_decay_spec``: geometric or binomial) and
    ``hill_before_adstock``. Meridian 2.2.2 always normalises the weights.
    RF channels (``alpha_rf``) aren't exported."""
    import numpy as np

    from .export_common import carryover_entry

    post = mmm.inference_data.posterior
    if "alpha_m" not in post:
        return {}
    spec = mmm.model_spec
    max_lag = int(spec.max_lag)
    decay = getattr(spec, "adstock_decay_spec", "geometric")
    hill_first = bool(getattr(spec, "hill_before_adstock", False))
    a = np.asarray(post["alpha_m"].values, dtype=float)          # chain, draw, channel
    a = a.reshape(-1, a.shape[-1])[np.asarray(keep)]
    media = [str(c) for c in post["alpha_m"].coords[post["alpha_m"].dims[-1]].values]
    out = {}
    for j, c in enumerate(media):
        if c not in channels:
            continue
        fn = decay.get(c, "geometric") if isinstance(decay, Mapping) else str(decay)
        out[c] = carryover_entry(
            "meridian", fn, a[:, j], n_lags=max_lag + 1,
            engine_lag_setting={"max_lag": max_lag, "hill_before_adstock": hill_first},
            normalised=True, parameter="alpha_m",
            source=f"Meridian {fn} adstock, lags 0..max_lag ({max_lag}), normalised")
    return out


def meridian_chains(mmm, channels, incremental, spend) -> dict:
    """model_info's per-chain block: carryover (alpha_m; RF channels have
    none), switch-off ROI over every draw, target log-probability
    (sample_stats.target_log_prob) and divergences, per chain."""
    import numpy as np

    from .export_common import chain_summary, chains_first

    post = mmm.inference_data.posterior
    stats = getattr(mmm.inference_data, "sample_stats", None)
    n = int(post.sizes["chain"])
    s = np.asarray(spend, dtype=float)
    roi = chains_first(np.asarray(incremental, dtype=float) / np.where(s > 0, s, np.nan), n)
    carry, carry_channels = None, list(channels)
    if "alpha_m" in post:
        a = np.asarray(post["alpha_m"].values, dtype=float)       # chain, draw, channel
        media = [str(c) for c in post["alpha_m"].coords[post["alpha_m"].dims[-1]].values]
        carry = np.full(a.shape[:2] + (len(channels),), np.nan)
        for j, c in enumerate(channels):
            if c in media:
                carry[:, :, j] = a[:, :, media.index(c)]
    lp = div = None
    if stats is not None:
        names = list(getattr(stats, "data_vars", None) or [])
        if "target_log_prob" in names:
            lp = np.asarray(stats["target_log_prob"].values, dtype=float)
        field = next((f for f in DIVERGENCE_FIELDS if f in names), None)
        if field:
            div = np.asarray(stats[field].values)
    out = chain_summary(n, carry_channels, roi=roi, carryover=carry, carryover_parameter="alpha_m",
                        log_density=lp,
                        log_density_kind="target log-probability (sample_stats.target_log_prob)",
                        divergences=div)
    if lp is None:
        out["log_density_missing"] = LOG_DENSITY_MISSING
    return out


# Meridian 2.2.2's saved models (business D and E, 2026-12-10) carry no
# target_log_prob in sample_stats, so a stuck chain can't be told by
# log-density from a re-export; modes are still read from carryover and ROI.
LOG_DENSITY_MISSING = ("Meridian's saved model has no target_log_prob in sample_stats, so this "
                       "block has no log-density: a stuck chain can't be told from it; carryover "
                       "and ROI per chain still show competing modes.")


# ------------------------------------------------------------------ extract

PRIOR_ROI_METHOD = ("ROI draws from the model's priors, no refit: Meridian's sample_prior, then "
                    "Analyzer.incremental_outcome(use_posterior=False) with the posterior's "
                    "settings (spend factor 0 to 1, whole period), divided by spend. The fit's "
                    "own prior group is put back afterwards.")


def roi_prior_lognormal(mmm, channels) -> dict:
    """{channel: {"distribution": "LogNormal", "mu", "sigma"}} for media
    channels whose ``roi_m`` prior is LogNormal, and {"distribution": <family>}
    for any other family (a lift-test-calibrated channel's prior is a Gamma);
    {} if the prior can't be read. Unwraps Meridian's BatchBroadcast layers and
    a calibrated (IndependentMultivariateDistribution) roi_m."""
    import numpy as np

    dist = getattr(getattr(mmm, "prior_broadcast", None), "roi_m", None)
    media = [str(c) for c in mmm.input_data.media_channel.values] \
        if getattr(mmm.input_data, "media_channel", None) is not None else []
    if dist is None or not media:
        return {}
    # Meridian 2.2.2 wraps each prior in a (_)BatchBroadcast; the distribution is inside.
    while "BatchBroadcast" in type(dist).__name__:
        dist = dist.distribution
    # A calibrated roi_m is an IndependentMultivariateDistribution (e.g. its
    # CalibratedDistribution subclass): one component per group of channels,
    # in channel order. Read each LogNormal component; skip any other family.
    parts = list(dist.distributions) if hasattr(dist, "distributions") else [dist]
    locs, scales = [], []
    for part in parts:
        n = int(np.prod(part.batch_shape)) if part.batch_shape.rank else 1
        inner = part
        while "BatchBroadcast" in type(inner).__name__:   # each component is wrapped too
            inner = inner.distribution
        if "LogNormal" in type(inner).__name__:
            locs += list(np.broadcast_to(np.asarray(inner.parameters["loc"], dtype=float), (n,)))
            scales += list(np.broadcast_to(np.asarray(inner.parameters["scale"], dtype=float), (n,)))
        else:   # e.g. a lift-test-calibrated channel's Gamma: record the family only
            locs += [type(inner).__name__] * n
            scales += [None] * n
    if len(parts) == 1 and len(locs) == 1 and len(media) > 1:   # one scalar prior for all
        locs, scales = locs * len(media), scales * len(media)
    if len(locs) != len(media):
        return {}
    out = {}
    for j, c in enumerate(media):
        if c not in channels:
            continue
        if isinstance(locs[j], str):   # not LogNormal: the grader takes the width from the draws
            out[c] = {"distribution": locs[j]}
        else:
            out[c] = {"distribution": "LogNormal", "mu": float(locs[j]), "sigma": float(scales[j])}
    return out


def prior_roi(mmm, n_draws: int = CONTRACTION_DRAWS, seed: int = 0) -> dict:
    """model_info's ``prior_roi`` block: ``n_draws`` ROI draws per channel
    from the fitted model's priors (no refit), read as the posterior's ROI
    is, as many posterior draws (round 2 R4), plus each media channel's
    ``roi_m`` prior (LogNormal: the contraction takes the prior width from
    its sigma)."""
    import arviz as az
    import numpy as np
    from meridian.analysis import analyzer

    data = mmm.input_data
    channels = [str(c) for c in data.get_all_paid_channels()]
    n_ch = len(channels)
    spend = np.asarray(data.get_total_spend(), dtype=float).reshape(-1, n_ch).sum(axis=0)
    use_kpi = data.revenue_per_kpi is None
    post_io = analyzer.Analyzer(mmm).incremental_outcome(
        use_posterior=True, scaling_factor0=0.0, scaling_factor1=1.0,
        include_non_paid_channels=False, use_kpi=use_kpi)
    post_io = np.asarray(post_io, dtype=float).reshape(-1, n_ch)
    post_io = post_io[thin_indices(post_io.shape[0], n_draws, seed)]
    posterior = {c: [float(v) for v in post_io[:, j] / spend[j]] if spend[j] else []
                 for j, c in enumerate(channels)}
    idata = mmm.inference_data
    old = idata.prior if "prior" in idata.groups() else None
    try:
        mmm.sample_prior(n_draws, seed=seed)
        io = analyzer.Analyzer(mmm).incremental_outcome(
            use_posterior=False, scaling_factor0=0.0, scaling_factor1=1.0,
            include_non_paid_channels=False, use_kpi=data.revenue_per_kpi is None)
        io = np.asarray(io, dtype=float).reshape(-1, n_ch)
    finally:
        if old is not None:
            idata.extend(az.InferenceData(prior=old), join="right")
        elif "prior" in idata.groups():
            delattr(idata, "prior")
    out = {c: [float(v) for v in io[:, j] / spend[j]] if spend[j] else []
           for j, c in enumerate(channels)}
    block = {"draws": int(io.shape[0]), "seed": int(seed), "method": PRIOR_ROI_METHOD,
             "roi_definition": "switch_off", "channels": out,
             "posterior_draws": int(post_io.shape[0]), "posterior_method": POSTERIOR_ROI_METHOD,
             "posterior": posterior}
    try:
        lognormal = roi_prior_lognormal(mmm, channels)
        if lognormal:
            block["roi_prior"] = lognormal
    except Exception as e:  # the draws still stand; the width then comes from them
        block["roi_prior_note"] = f"roi_m prior not read: {e}"
    return block


def extract(
    mmm,
    n_draws: int = 200,
    multipliers: tuple[float, ...] = DEFAULT_MULTIPLIERS,
    ci_level: float = 0.9,
    currency: str = "",
    model_name: str = "meridian-mmm",
    seed: int = 0,
    calibration_tests: list[dict] | None = None,
    include_health: bool = True,
    include_prior: bool = True,
    out_dir: str | Path | None = None,
) -> dict:
    """Turn a fitted Meridian model into plain Python data for write_export.

    ``out_dir`` is the export's folder: a train_only_scaling.json there says
    whether the KPI scaling used the training weeks only. The holdout is
    labelled not clean either way.

    ``calibration_tests`` are the parsed lift tests the model was fitted with
    (from the fit config). Without them, calibration is read from the model's
    own ROI priors, which keeps each test's ROI and standard error but not
    its dates.

    Response curves are built the way Meridian builds them: each channel's
    historical media is scaled by a multiplier across all geos and weeks, and
    the incremental outcome is read off for every posterior draw. The point
    curve is the posterior mean over all draws; ``n_draws`` of them are kept
    as the draw curves the server uses for credible intervals.
    """
    import numpy as np
    from meridian.analysis import analyzer

    data = mmm.input_data
    an = analyzer.Analyzer(mmm)
    channels = [str(c) for c in data.get_all_paid_channels()]
    n_ch = len(channels)
    use_kpi = data.revenue_per_kpi is None

    spend = np.asarray(data.get_total_spend(), dtype=float).reshape(-1, n_ch).sum(axis=0)

    mults = sorted({float(m) for m in multipliers if m > 0} | {1.0, MROI_MULTIPLIER})

    def outcome_at(m: float) -> np.ndarray:
        io = an.incremental_outcome(
            use_posterior=True,
            scaling_factor0=0.0,
            scaling_factor1=m,
            include_non_paid_channels=False,
            use_kpi=use_kpi,
        )
        return np.asarray(io, dtype=float).reshape(-1, n_ch)  # (all draws, channel)

    by_mult = {m: outcome_at(m) for m in mults}
    total_draws = by_mult[1.0].shape[0]

    rng = np.random.default_rng(seed)
    keep = np.sort(rng.choice(total_draws, size=min(n_draws, total_draws), replace=False))

    curve_mults = [m for m in mults if m != MROI_MULTIPLIER]
    summary, curves, draws = [], [], []
    for j, name in enumerate(channels):
        s = float(spend[j])
        inc = float(by_mult[1.0][:, j].mean())
        mroi = ((by_mult[MROI_MULTIPLIER][:, j] - by_mult[1.0][:, j])
                / (s * (MROI_MULTIPLIER - 1))).mean() if s else float("nan")
        summary.append({
            "channel": name,
            "spend": s,
            "incremental_outcome": inc,
            "roi": inc / s if s else float("nan"),
            "mroi": float(mroi),
        })
        for m in curve_mults:
            curves.append({"channel": name, "spend": s * m,
                           "incremental_outcome": float(by_mult[m][:, j].mean())})
            for d_out, d in enumerate(keep):
                draws.append({"channel": name, "draw": d_out, "spend": s * m,
                              "incremental_outcome": float(by_mult[m][d, j])})

    total = float(np.sum(data.kpi.values)) if use_kpi else float(data.get_total_outcome())
    media = sum(r["incremental_outcome"] for r in summary)
    times = [str(t) for t in data.kpi.coords["time"].values]
    calibration = (calibration_record(calibration_tests) if calibration_tests
                   else calibration_from_model(mmm))
    model_info = {
            "model_name": model_name,
            "engine": _engine(),
            "outcome": "kpi" if use_kpi else "revenue",
            "currency": currency,
            "period": f"{times[0]}/{times[-1]}" if times else "",
            "period_weeks": len(times),
            "total_outcome": total,
            "baseline_outcome": total - media,
            "ci_level": ci_level,
            "notes": {
                "source": "Google Meridian",
                "posterior_draws_total": int(total_draws),
                "posterior_draws_exported": int(len(keep)),
                "curve_spend_multipliers": curve_mults,
            },
            "calibration": calibration,
            "carryover": meridian_carryover(mmm, channels, keep),
    }
    if "geo" in data.kpi.coords:            # the model's own, for regions.with_check
        model_info["regions"] = [str(g) for g in data.kpi.coords["geo"].values]
    model_info["notes"]["exported_draw_indices"] = [int(k) for k in keep]
    if include_prior:
        # 1,000 prior and posterior ROI draws for contraction (Phase 3 round 2, R4).
        model_info["prior_roi"] = prior_roi(mmm, CONTRACTION_DRAWS, seed)
    model_info["chains"] = meridian_chains(mmm, channels, by_mult[1.0], spend)
    preds = None
    if include_health:
        health = extract_health(mmm, seed=seed, out_dir=out_dir)
        preds = health.pop("holdout_predictions", None)
        model_info["health"] = health
    out = {
        "model_info": model_info,
        "channel_summary": summary,
        "response_curves": curves,
        "response_curve_draws": draws,
    }
    if preds:
        out["holdout_predictions"] = preds
    return out


def _holdout_predictions(an, window: dict | None, use_kpi: bool, band=(None, None)) -> list[dict]:
    """National expected vs actual outcome in the held-out weeks, from
    Analyzer.expected_vs_actual_data (posterior mean of the Test set). Only
    for a date holdout: a random holdout has no national weekly series."""
    if not window or "dates" not in window:
        return []
    ds = an.expected_vs_actual_data(aggregate_geos=True, use_kpi=use_kpi,
                                    split_by_holdout_id=True)
    times = [str(t)[:10] for t in ds["time"].values]
    expected = ds["expected"].sel(metric="mean", evaluation_set="Test").values
    return holdout_rows(times, ds["actual"].values, expected, window, *band)


def predictive_draws(expected, sigma, stdev: float, population, revenue_per_kpi, rng):
    """National posterior predictive draws, (samples, times): Meridian's
    likelihood is Normal(mu, sigma) on the scaled KPI, (kpi / population −
    mean) / stdev, so in KPI units a geo-week's noise sd is
    sigma[g] · stdev · population[g], times revenue per KPI for revenue.
    ``expected``: (chain, draw, geo, time) expected outcome in the same
    units; ``sigma``: (chain, draw) or (chain, draw, geo). Noise is drawn
    per geo-week and summed over geos within each draw."""
    import numpy as np

    e = np.asarray(expected, dtype=float)
    s = np.asarray(sigma, dtype=float)
    if s.ndim == 2:
        s = s[..., None]
    sd = s[..., None] * float(stdev) * np.asarray(population, dtype=float)[None, None, :, None]
    if revenue_per_kpi is not None:
        sd = sd * np.asarray(revenue_per_kpi, dtype=float)[None, None]
    sims = e + np.broadcast_to(sd, e.shape) * rng.standard_normal(e.shape)
    return sims.sum(axis=2).reshape(-1, e.shape[-1])


def holdout_band(an, mmm, use_kpi: bool, seed: int = 0):
    """Each week's 90% posterior predictive interval of the national outcome,
    for every time period (holdout_rows keeps the held-out ones)."""
    import numpy as np

    from .export_common import predictive_band

    expected = np.asarray(an.expected_outcome(use_posterior=True, aggregate_geos=False,
                                              aggregate_times=False, use_kpi=use_kpi))
    sigma = np.asarray(mmm.inference_data.posterior["sigma"].values)
    kt = mmm.kpi_transformer
    rpk = None if use_kpi else np.asarray(mmm.input_data.revenue_per_kpi.values)
    sims = predictive_draws(expected, sigma, float(np.asarray(kt.population_scaled_stdev)),
                            np.asarray(mmm.population), rpk, np.random.default_rng([int(seed), 1]))
    return predictive_band(sims)


def _fit_metrics(ds) -> dict:
    """predictive_accuracy() Dataset -> {granularity: {set: {metric: value}}}."""
    value = ds["value"]
    sets = (list(value.coords["evaluation_set"].values)
            if "evaluation_set" in value.dims else [None])
    out: dict = {}
    for gran in value.coords["geo_granularity"].values:
        for es in sets:
            sel = {"geo_granularity": gran}
            if es is not None:
                sel["evaluation_set"] = es
            v = value.sel(**sel)
            key = _EVAL_SETS.get(str(es), "all") if es is not None else "all"
            out.setdefault(str(gran), {})[key] = {
                _METRICS.get(str(m), str(m)): _num(v.sel(metric=m).values)
                for m in v.coords["metric"].values
            }
    return out


def _engine() -> str:
    try:
        from importlib.metadata import version
        return f"Google Meridian {version('google-meridian')}"
    except Exception:  # pragma: no cover
        return "Google Meridian"


IDENTIFIED_R_HAT_NOTE = (
    "Reported beside the raw parameters' R-hat (business D plan point 11C): split R-hat on "
    "quantities the data identify, each channel's ROI (roi_m) and each region's baseline "
    "level (mu_t + tau_g). A high raw R-hat with these converged means the chains differ only "
    "along a direction the fit can't see, such as a level traded between mu_t and tau_g. The "
    "health verdict stays on the raw parameters.")


def identified_r_hat(posterior) -> dict | None:
    """Split R-hat on roi_m and on mu_t + tau_g (every region and week),
    from a posterior with (chain, draw, ...) arrays (an InferenceData
    posterior group or any mapping). None if neither is there."""
    import numpy as np

    from .export_common import split_r_hat

    names = set(getattr(posterior, "data_vars", None) or posterior.keys())
    out: dict = {}
    if "roi_m" in names:
        out["roi_m"] = round(split_r_hat(np.asarray(posterior["roi_m"])), 4)
    if {"mu_t", "tau_g"} <= names:
        mu = np.asarray(posterior["mu_t"], dtype=float)              # chain, draw, time
        tau = np.asarray(posterior["tau_g"], dtype=float)            # chain, draw, geo
        out["mu_t"] = round(split_r_hat(mu), 4)
        out["mu_t_plus_tau_g"] = round(split_r_hat(mu[:, :, None, :] + tau[:, :, :, None]), 4)
    if not out:
        return None
    out["method"] = "split R-hat, max over elements"
    out["note"] = IDENTIFIED_R_HAT_NOTE
    return out


def masked_geo_weeks_from_model(mmm) -> list[list[str]]:
    """The [geo, date] weeks a per-geo holdout (exclude_geo_weeks) masks."""
    spec = getattr(getattr(mmm, "model_spec", None), "holdout", None)
    inner = getattr(spec, "spec", None)
    if not isinstance(inner, (list, tuple)) or not inner or not hasattr(inner[0], "geos"):
        return []
    weeks = [str(t)[:10] for t in mmm.input_data.time.values]        # a range has both its ends, or an open one
    return [list(w) for w in sorted({(str(g), d) for h in inner for g in h.geos for r in h.date_ranges for d in weeks
                                     if str(r.start_date or d)[:10] <= d <= str(r.end_date or d)[:10]})]


def holdout_window_from_model(mmm) -> dict | None:
    """The model's holdout as a fit-config ``holdout`` block, if it has one."""
    spec = getattr(getattr(mmm, "model_spec", None), "holdout", None)
    if spec is None:
        return None
    inner = getattr(spec, "spec", spec)
    if masked_geo_weeks_from_model(mmm):
        return None                     # a mask (exclude_geo_weeks), not a validation holdout
    if hasattr(inner, "ratio"):
        return {"random_ratio": float(inner.ratio),
                "seed": None if getattr(inner, "seed", None) is None else int(inner.seed)}
    ranges = inner if isinstance(inner, (list, tuple)) else [inner]
    dates = [[str(r.start_date)[:10], str(r.end_date)[:10]] for r in ranges
             if hasattr(r, "start_date")]
    return {"dates": dates} if dates else None


# Names a NUTS sampler uses for its per-draw divergence flag in sample_stats.
DIVERGENCE_FIELDS = ("diverging", "divergences", "is_divergent", "has_divergence")


def divergence_count(sample_stats) -> dict | None:
    """{"divergences", "draws"} from an InferenceData sample_stats group (or
    any mapping of name -> array with chain and draw axes), so the shared
    divergence rule (health_rules) applies to Meridian too. None if no
    divergence flag is recorded."""
    import numpy as np

    if sample_stats is None:
        return None
    names = list(getattr(sample_stats, "data_vars", None) or sample_stats.keys())
    field = next((f for f in DIVERGENCE_FIELDS if f in names), None)
    if field is None:
        return None
    flags = np.asarray(sample_stats[field])
    return {"divergences": int(flags.astype(bool).sum()), "draws": int(flags.size),
            "divergence_field": field}


def train_only_scaling(mmm, out_dir: str | Path | None) -> tuple[bool, str | None]:
    """Whether ``mmm`` was scaled on the training weeks only, from the
    train_only_scaling.json beside the export, and why not when the file is
    there but doesn't show it.

    The file must record a fixed fit with every check passed, and the
    model's own KPI scaling must be the training weeks' numbers in it: a
    file left in the folder by another fit doesn't describe this one. A
    caller that patches the scaling and then loads a saved model must check
    that the model is the file's own (the business F driver compares its
    fingerprint): the patch gives any model the file's scaling.
    """
    import math

    path = Path(out_dir) / TRAIN_ONLY_FILE if out_dir is not None else None
    if path is None or not path.is_file():
        return False, None

    def no(why: str) -> tuple[bool, str]:
        return False, f"{TRAIN_ONLY_FILE} is beside this export, but {why}, so train-only KPI scaling isn't confirmed."

    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        record = None
    if not isinstance(record, dict):
        return no("it can't be read")
    if record.get("leaky") is True:
        return False, None                 # fitted without the fix on purpose: the label says it all
    if record.get("leaky") is not False:
        return no("it doesn't say whether the fit had the fix")
    scaling = record.get("scaling")
    checks = scaling.get("checks") if isinstance(scaling, dict) else None
    if not isinstance(checks, dict):
        return no("it records no checks")
    failed = [k for k in dict.fromkeys((*TRAIN_ONLY_CHECKS, *checks))
              if not isinstance(checks.get(k), dict) or checks[k].get("passed") is not True]
    if failed:
        return no(f"these checks failed or are missing: {', '.join(failed)}")
    try:
        kt = getattr(mmm, "kpi_transformer", None)
        if kt is None:
            kt = mmm.model_context.kpi_transformer
        model = (float(kt.population_scaled_mean), float(kt.population_scaled_stdev))
        train = (float(scaling["training_weeks"]["mean"]), float(scaling["training_weeks"]["stdev"]))
    except (AttributeError, KeyError, TypeError, ValueError):
        return no("its training-week scaling can't be compared with this model's")
    # 1e-6, as the fit's own check: Meridian may compute in float32.
    if not all(math.isclose(m, t, rel_tol=1e-6) for m, t in zip(model, train)):
        return no("this model's KPI scaling isn't the training weeks' scaling it records (the file is "
                  "another fit's, or a saved model was loaded without the fix it was fitted with)")
    return True, None


def extract_health(mmm, seed: int = 0, out_dir: str | Path | None = None) -> dict:
    """Fit diagnostics for model_info.json's ``health`` block.

    ``out_dir`` is the export's folder, where a fit with train-only KPI
    scaling leaves its record (``train_only_scaling``).

    Runs Meridian's ModelReviewer (convergence, baseline, posterior
    predictive, goodness of fit and per-channel ROI checks) and
    Analyzer.predictive_accuracy() (R², MAPE, wMAPE; split into train and
    test when the model has a holdout). Each part is best-effort: if one
    fails, the rest is still exported and the failure is noted.
    """
    import numpy as np
    from meridian.analysis import analyzer

    # mcmc: judged on the shared standard even if every sampler number fails
    # to compute (each then reads "not assessed", v0.12).
    health: dict = {"source": _engine(), "mcmc": True}
    notes: list[str] = []
    try:
        window = holdout_window_from_model(mmm)
        if window:
            health["holdout_window"] = window
            health["holdout_leak"] = HOLDOUT_LEAK      # first: a check that crashes leaves it
            train_only, why_not = train_only_scaling(mmm, out_dir)
            if train_only:
                health["holdout_leak"] = TRAIN_ONLY_HOLDOUT
                health["kpi_scaling_train_only"] = True
            if why_not:
                notes.append(why_not)
        masked = masked_geo_weeks_from_model(mmm)
        if masked:
            health["masked_geo_weeks"] = masked
            notes.append(f"{len(masked)} region-weeks are masked out of the likelihood "
                         "(exclude_geo_weeks, through Meridian's holdout); the fit metrics' Test "
                         "split is those weeks, not a validation holdout. Meridian's KPI scaling "
                         "still includes them, which is negligible for a few region-weeks.")
    except Exception as e:
        notes.append(f"Holdout window unavailable: {e}")
    use_kpi = mmm.input_data.revenue_per_kpi is None

    try:
        an = analyzer.Analyzer(model_context=mmm.model_context,
                               inference_data=mmm.inference_data)
    except TypeError:  # older Meridian
        an = analyzer.Analyzer(mmm)

    try:
        health["fit"] = _fit_metrics(an.predictive_accuracy(use_kpi=use_kpi))
    except Exception as e:
        notes.append(f"Fit metrics unavailable: {e}")
    try:
        band = (None, None)
        if (health.get("holdout_window") or {}).get("dates"):
            try:
                band = holdout_band(an, mmm, use_kpi, seed)
            except Exception as e:     # the point predictions stay; grading reads "no interval"
                notes.append(f"Holdout predictive interval unavailable: {e}")
        preds = _holdout_predictions(an, health.get("holdout_window"), use_kpi, band)
        if preds:
            health["holdout_predictions"] = preds
    except Exception as e:
        notes.append(f"Holdout predictions unavailable: {e}")

    try:
        rhat = {k: np.asarray(v, dtype=float) for k, v in an.get_rhat().items()}
        finite = {k: float(np.nanmax(v)) for k, v in rhat.items()
                  if v.size and not np.all(np.isnan(v))}
        if finite:
            param = max(finite, key=finite.get)
            health["max_r_hat"] = finite[param]
            health["max_r_hat_parameter"] = param
    except Exception as e:
        notes.append(f"R-hat unavailable: {e}")
    try:
        # v0.12: R-hat from the posterior when get_rhat gave none (it raised,
        # or every value was NaN), and bulk ESS as hb computes it, so a
        # well-mixed fit can PASS the shared standard.
        health.update(posterior_sampler_numbers(mmm.inference_data.posterior,
                                                need_rhat=health.get("max_r_hat") is None))
    except Exception as e:
        notes.append(f"Bulk ESS unavailable: {e}")
    try:
        ident = identified_r_hat(mmm.inference_data.posterior)
        if ident:
            health["identified_r_hat"] = ident
    except Exception as e:
        notes.append(f"R-hat on identified quantities unavailable: {e}")

    try:
        stats = getattr(mmm.inference_data, "sample_stats", None)
        found = divergence_count(stats)
        if found:
            health.update(found)
        else:
            notes.append("Divergences unavailable: the posterior's sample stats have no "
                         "divergence flag.")
    except Exception as e:
        notes.append(f"Divergences unavailable: {e}")

    try:
        from meridian.analysis.review import reviewer
        from meridian.analysis.review import results as review_results

        summary = reviewer.ModelReviewer(
            model_context=mmm.model_context, inference_data=mmm.inference_data
        ).run()
        health["status"] = summary.overall_status.name
        health["summary"] = summary.summary_message
        health["health_score"] = _num(summary.health_score)
        checks, channel_warnings = [], defaultdict(list)
        for res in summary.results:
            name = _CHECK_NAMES.get(type(res).__name__,
                                    type(res).__name__.removesuffix("CheckResult"))
            flagged = [r.channel_name for r in getattr(res, "channel_results", None) or []
                       if r.case.status != review_results.Status.PASS]
            try:
                message = res.recommendation
            except Exception:
                message = None
            checks.append({"name": name, "status": res.case.status.name,
                           "message": message, "channels": flagged})
            for ch in flagged:
                why = _CHANNEL_FLAGS.get(name, "flagged")
                channel_warnings[ch].append(f"{name}: {why}.")
        health["checks"] = checks
        health["channel_warnings"] = dict(channel_warnings)
    except Exception as e:
        notes.append(f"Meridian's model review didn't run: {e}")

    if notes:
        health["notes"] = notes
    # Meridian's ModelReviewer passes R-hat up to its own limit (it said PASS
    # at 1.057): the status follows the shared standard instead.
    return judged(health)


MASKED_FIT_NOTE = ("Fit metrics cover the fitted region-weeks only (Meridian's Train split): "
                   "the masked weeks (exclude_geo_weeks) went through Meridian's holdout but "
                   "are anomalies, not a test set, so they are scored nowhere.")


def judged(health: dict) -> dict:
    """A Meridian health block on the shared rules: the convergence standard,
    masked weeks, and missing fit figures."""
    return with_fit_check(regrade_masked(apply_standard(health)))


def regrade_masked(health: dict) -> dict:
    """A Meridian health block whose holdout carries only masked region-weeks
    (``masked_geo_weeks``, no ``holdout_window``): the fit metrics keep the
    fitted weeks only, and Meridian's own goodness-of-fit check, which
    scored the masked weeks as Test, is marked as such. Pure Python, so a
    saved export can be re-graded without refitting. Idempotent."""
    from .results import masked_fit

    if not health.get("masked_geo_weeks") or health.get("holdout_window"):
        return health
    out = dict(health)
    if out.get("fit"):
        out["fit"] = masked_fit(out["fit"])
    checks = []
    for c in out.get("checks") or []:
        c = dict(c)
        if c.get("name") == "Goodness of fit" and not c.get("masked_weeks_scored_as_test"):
            c["masked_weeks_scored_as_test"] = True
            c["message"] = (f"{c.get('message', '')} [Meridian's check scored the masked "
                            "anomaly weeks as its Test set; read the fitted weeks' figures.]")
        checks.append(c)
    if checks:
        out["checks"] = checks
    notes = list(out.get("notes") or [])
    if MASKED_FIT_NOTE not in notes:
        notes.append(MASKED_FIT_NOTE)
    out["notes"] = notes
    return out


REGRADE_REASON = ("The masked anomaly weeks (exclude_geo_weeks, carried by Meridian's holdout) "
                  "were wrongly scored as a test set; health bug fix: "
                  "meridian_export.regrade_masked and results.masked_fit, committed with this "
                  "re-grade.")


def regrade_export(export_dir: str | Path, *, date: str, reason: str = REGRADE_REASON) -> dict:
    """Re-grade a saved Meridian export's health in place, without refitting,
    and record it in ``model_info.json`` ``health.regraded`` (a list: date,
    reason, "no refit", the verdict before and after). Does nothing, and
    returns {}, when the export has no masked weeks or is already re-graded."""
    from dataclasses import replace

    from .results import MMMResults

    export_dir = Path(export_dir)
    p = export_dir / "model_info.json"
    info = json.loads(p.read_text(encoding="utf-8"))
    health = info.get("health") or {}
    fixed = regrade_masked(health)
    if fixed == health:
        return {}
    res = MMMResults.load(export_dir)
    # The verdict as graded before the fix: the server's masked-weeks
    # exemption keys on masked_geo_weeks, so hiding it reproduces the old grade.
    unexempt = {k: v for k, v in health.items() if k != "masked_geo_weeks"}
    before = replace(res, health=unexempt).model_health()["verdict"]
    after = replace(res, health=fixed).model_health()["verdict"]
    note = {"date": date, "reason": reason, "refit": "no refit",
            "original_verdict": before, "new_verdict": after}
    fixed["regraded"] = list(health.get("regraded") or []) + [note]
    info["health"] = fixed
    write_text(p, json.dumps(info, indent=2) + "\n")
    return note


def calibration_from_model(mmm) -> dict:
    """Read lift-test calibration from a fitted model's ROI priors."""
    channels: dict[str, list[dict]] = {}
    prior = getattr(mmm.model_spec, "prior", None)
    for attr in ("roi_m", "roi_rf"):
        dist = getattr(prior, attr, None)
        while hasattr(dist, "distribution") and not hasattr(dist, "calibration_outputs"):
            dist = dist.distribution
        for out in getattr(dist, "calibration_outputs", None) or []:
            if not out:
                continue
            tests = []
            for exp in out.experiments:
                raw = exp.raw_experiment_result
                tests.append({"experiment_roi": _num(raw.point_estimate),
                              "standard_error": _num(raw.standard_error)})
            channels[str(out.channel_name)] = tests
    return {"method": "Read from the model's calibrated ROI priors", "channels": channels}


# ---------------------------------------------------------------- fit/load

class _HashableKwargs(dict):
    """Keyword arguments Meridian can use as a jax.jit static argument.

    Meridian 2.2.2's JAX backend lists ``dual_averaging_kwargs`` among its
    compiled sampler's static arguments, which must be hashable, and a dict
    isn't. Still a dict, so the TensorFlow backend and TFP's ``dict(...)`` copy
    read it as before. Not changed after it is made."""

    def __hash__(self) -> int:                    # type: ignore[override]
        return hash(frozenset(self.items()))


def fit(config: dict):
    """Fit a Meridian model from a CSV, as described by a JSON config.

    Config keys: ``csv_path``, ``kpi_type``, ``coord_to_columns`` (fields of
    meridian.data.load.CoordToColumns), the ``*_to_channel`` mappings,
    optional ``model_spec`` (simple ModelSpec keyword arguments, e.g.
    ``max_lag``, ``knots``), ``sampling`` (``n_prior``, ``n_chains``,
    ``n_adapt``, ``n_burnin``, ``n_keep``, ``seed``, ``target_accept``),
    ``seasonal_controls`` (yearly Fourier pairs added as controls),
    ``holdout`` (see parse_holdout) and ``calibration`` (lift tests; see
    parse_calibration). Without ``target_accept`` Meridian uses its own, 0.85.
    """
    s = {"n_prior": 500, "n_chains": 4, "n_adapt": 500, "n_burnin": 500,
         "n_keep": 1000, "seed": 0, **config.get("sampling", {})}
    # Meridian has no argument of its own for the target acceptance rate.
    rate, accept = s.get("target_accept"), {}
    if rate is not None:
        if isinstance(rate, bool) or not isinstance(rate, (int, float)) or not 0 < rate < 1:
            raise UserValueError(
                what=f"sampling.target_accept must be a number between 0 and 1, got {rate!r}.",
                why="it is the share of the sampler's proposals to accept, not a percentage.",
                next_step="set it to a value such as 0.95, or leave it out for Meridian's 0.85.")
        accept = {"dual_averaging_kwargs": _HashableKwargs(target_accept_prob=rate)}
    mmm = build_model(config)
    mmm.sample_prior(s["n_prior"], seed=s["seed"])
    mmm.sample_posterior(n_chains=s["n_chains"], n_adapt=s["n_adapt"],
                         n_burnin=s["n_burnin"], n_keep=s["n_keep"], seed=s["seed"], **accept)
    return mmm


WEEKS_PER_YEAR = 52.18
MAX_SEASONAL_PAIRS = 26          # a 27th pair would repeat faster than every two weeks


@contextmanager
def seasonal_controls(config: dict, table: data_file.Table | None = None):
    """(CSV path, coord_to_columns) with the config's yearly Fourier pairs added.

    ``seasonal_controls: k`` adds season_sin1, season_cos1 … up to k as control
    columns, from the weeks since the file's first date, so held-out weeks have
    them too. They go to a temporary copy: the export's fingerprint and its data
    note stay about ``csv_path``. With 0, or without the key, nothing is added."""
    k, coords = config.get("seasonal_controls", 0), config["coord_to_columns"]
    if isinstance(k, bool) or not isinstance(k, int) or not 0 <= k <= MAX_SEASONAL_PAIRS:
        raise UserValueError(
            what=f"seasonal_controls must be a whole number from 0 to {MAX_SEASONAL_PAIRS}, got {k!r}.",
            why="it counts the yearly sine and cosine pairs added as Meridian controls.",
            next_step="set it to a number such as 2, or to 0 for none.")
    table = table or data_file.for_fit(config)
    if not k and not table.changed:
        yield config["csv_path"], coords
        return
    names = [f"season_{f}{i}" for i in range(1, k + 1) for f in ("sin", "cos")]
    for name in names:
        if name in table.header:
            raise UserValueError(
                what=f"{config['csv_path']} already has a {name} column.",
                why="seasonal_controls adds a column with that name.",
                next_step="rename the column in the file, or remove seasonal_controls.")
    text = table.text
    if k:
        rows = [dict(r) for r in table.rows]
        days = [datetime.date.fromisoformat(r[table.roles.date]) for r in rows]
        start = min(days)
        for row, day in zip(rows, days):
            angle = 2 * math.pi * (day - start).days / 7 / WEEKS_PER_YEAR
            for i in range(1, k + 1):
                row[f"season_sin{i}"], row[f"season_cos{i}"] = math.sin(i * angle), math.cos(i * angle)
        out = io.StringIO(newline="")
        w = csv.DictWriter(out, [*table.header, *names], lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
        text = out.getvalue()
        coords = {**coords, "controls": [*(coords.get("controls") or []), *names]}
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "as_read.csv"
        write_text(path, text)
        yield str(path), coords


def build_model(config: dict):
    """The Meridian model a fit config describes, before any sampling."""
    refuse_registered_rows(config)
    require_extra("meridian", "rapid-mmm-fit")
    from meridian.data import load
    from meridian.model import model, spec

    holdout = parse_holdout(config.get("holdout"))
    tests = parse_calibration(config.get("calibration"))

    mapping_keys = ("media_to_channel", "media_spend_to_channel", "reach_to_channel",
                    "frequency_to_channel", "rf_spend_to_channel",
                    "organic_reach_to_channel", "organic_frequency_to_channel")
    table = data_file.for_fit(config)       # before Meridian's loader reads the file
    with seasonal_controls(config, table) as (csv_path, coords):
        # Meridian's CsvDataLoader is pd.read_csv handed to this loader (2.2.2
        # and 2.3.0); reading the file here keeps a region coded NA (issue 109).
        geo_column, in_file = regions.column(config), table.regions
        regions.check_config(config, config["csv_path"], in_file, own=["national_geo"] if len(in_file) < 2 else [])
        df = regions.read_frame(csv_path, geo_column, name=config["csv_path"])
        data = load.DataFrameDataLoader(
            df=df,
            coord_to_columns=load.CoordToColumns(**coords),
            kpi_type=outcomes.meridian_type(config.get("kpi_type", "revenue")),
            **{k: config[k] for k in mapping_keys if k in config},
        ).load()
    regions.check_fitted(data.geo.values, config["csv_path"], geo_column)      # before any sampling
    spec_kwargs = dict(config.get("model_spec", {}))
    ad_prior = spec_kwargs.pop("adstock_prior", None)
    if config.get("exclude_geo_weeks"):
        if holdout:
            raise UserValueError(
                what="exclude_geo_weeks and holdout are both set in the fit config.",
                why="both set Meridian's holdout, and it takes only one.",
                next_step="use one: remove holdout, or remove exclude_geo_weeks.")
        weeks, held = config["exclude_geo_weeks"], [str(g) for g in data.geo.values]
        if len(held) == 1:      # Meridian renames one region national_geo; the config may use the file's name
            weeks = [[held[0], w[1]] if isinstance(w, (list, tuple)) and len(w) == 2 else w for w in weeks]
        spec_kwargs["holdout"] = _mask_spec(mask_groups(weeks, held))
    elif holdout:
        spec_kwargs["holdout"] = _holdout_spec(holdout)
    prior_kwargs = {}
    if tests:
        prior_kwargs.update(_calibrated_prior(data, tests, spec_kwargs))
        spec_kwargs.setdefault("media_prior_type", "roi")
    if config.get("roi_priors"):
        if tests:
            raise UserValueError(
                what="roi_priors (converted) and calibration (lift / spend) are both set.",
                why="both set the ROI prior, and a channel takes only one.",
                next_step=("use one: remove calibration, or remove roi_priors (and "
                           'calibration_method "experiment_prediction", which writes them).'))
        import numpy as np
        from meridian import backend
        from meridian.model import prior_distribution

        media = [str(c) for c in data.media_channel.values]
        default = prior_distribution.PriorDistribution().roi_m
        if all(_family(p) == "LogNormal" for p in config["roi_priors"]):
            mu, sigma = meridian_roi_prior(media, config["roi_priors"], default)
            prior_kwargs["roi_m"] = backend.tfd.LogNormal(
                np.asarray(mu, dtype=backend.np_float_dtype),
                np.asarray(sigma, dtype=backend.np_float_dtype), name="roi_m")
        else:
            prior_kwargs["roi_m"] = roi_m_distribution(
                roi_prior_components(media, config["roi_priors"], default), backend.tfd,
                prior_distribution.IndependentMultivariateDistribution, backend.np_float_dtype)
        spec_kwargs.setdefault("media_prior_type", "roi")
    if ad_prior:
        a, b = meridian_alpha_prior([str(c) for c in data.media_channel.values], ad_prior)
        import numpy as np
        from meridian import backend
        # Meridian's own backend and float type (float64 in 2.2.2): a plain list
        # of Python floats builds a float32 TF Beta, which PriorDistribution rejects.
        prior_kwargs["alpha_m"] = backend.tfd.Beta(
            concentration1=np.asarray(a, dtype=backend.np_float_dtype),
            concentration0=np.asarray(b, dtype=backend.np_float_dtype), name="alpha_m")
    if prior_kwargs:
        from meridian.model import prior_distribution
        spec_kwargs["prior"] = prior_distribution.PriorDistribution(**prior_kwargs)
    try:
        return model.Meridian(input_data=data, model_spec=spec.ModelSpec(**spec_kwargs))
    except ValueError as e:
        if NO_REGIONAL_DIFFERENCE not in str(e):
            raise
        too_many_knots(config, table, e)


NO_REGIONAL_DIFFERENCE = "do not vary across geos"        # in Meridian's refusal


def too_many_knots(config: dict, table: data_file.Table, refusal: ValueError) -> NoReturn:
    """What to change when a national column meets a knot for every week.
    Meridian's own words name a column of another kind, such as organic media."""
    coords, date = config["coord_to_columns"], table.roles.date
    same = regions.flat_for_meridian(table.rows, regions.column(config), date, coords.get("controls") or [],
                                     coords.get("media") or [],
                                     coords.get("population", "population"))      # Meridian reads that column unasked
    if config.get("seasonal_controls"):
        same.append("the yearly terms of seasonal_controls")
    one = len(same) == 1 and not config.get("seasonal_controls")
    raise UserValueError(
        what=(f"{', '.join(same)} {'is' if one else 'are'} the same in every region, and this config gives Meridian "
              "a knot for every week." if same else
              "Meridian counts a column as the same in every region, and this config gives it a knot for every week. "
              f"Meridian's message: {str(refusal).split('. ')[0]}."),
        why=("Meridian refuses that, because it can't tell what such a column does from what the week itself "
             "does."),
        # No number here: one knot for every four weeks failed three of six fits (DECISIONS, 2027-01-01).
        next_step=('in the fit config, set "knots" under "model_spec" to a number below the '
                   f"{len({r[date] for r in table.rows})} weeks in the data, and add \"model_spec\" if it isn't there. "
                   "Then run this again. No number is tested well enough to recommend yet, so check the model's health "
                   "after the fit.")) from refusal


MERIDIAN_ALPHA_DEFAULT = (1.0, 1.0)   # Meridian 2.2.2's alpha_m default, Uniform(0, 1)


def meridian_roi_prior(media_channels: list[str], roi_priors: list[dict],
                       default) -> tuple[list[float], list[float]]:
    """LogNormal (mu, sigma) for ``roi_m`` in Meridian's media-channel order:
    each converted channel's prior (rapid_mmm.converted_prior's
    ``calibration_entry``), every other channel Meridian's own default
    (``default``: its LogNormal, or a (mu, sigma) pair), read at run time."""
    import numpy as np

    if isinstance(default, (tuple, list)):
        d_mu, d_sigma = (float(v) for v in default)
    else:
        d_mu = float(np.asarray(default.loc).reshape(-1)[0])
        d_sigma = float(np.asarray(default.scale).reshape(-1)[0])
    given = {}
    for p in roi_priors:
        ch, pr = str(p["channel"]), p["roi_prior"]
        if ch not in media_channels:
            raise UserValueError(
                what=f"roi_priors names {ch!r}, not a media channel: {', '.join(media_channels)}.",
                why="an ROI prior is set only on the model's media channels.",
                next_step=f"use one of {', '.join(media_channels)}, or remove the entry for {ch!r}.")
        if ch in given:
            raise UserValueError(
                what=f"roi_priors gives {ch!r} twice.",
                why="a channel takes one ROI prior.",
                next_step=f"keep one roi_priors entry for {ch!r}.")
        if not float(pr["sigma"]) > 0:
            raise UserValueError(
                what=f"roi_priors[{ch}].sigma must be positive, got {pr['sigma']}.",
                why="sigma is the LogNormal prior's spread on the log scale.",
                next_step=f"give roi_priors[{ch}] a sigma above 0.")
        given[ch] = (float(pr["mu"]), float(pr["sigma"]))
    mu = [given.get(c, (d_mu, d_sigma))[0] for c in media_channels]
    sigma = [given.get(c, (d_mu, d_sigma))[1] for c in media_channels]
    return mu, sigma


def _family(entry: dict) -> str:
    return (entry.get("roi_prior") or {}).get("distribution", "LogNormal")


def roi_prior_components(media_channels: list[str], roi_priors: list[dict],
                         default) -> list[dict]:
    """One ROI prior per media channel, in Meridian's order: each named
    channel's (a LogNormal ``mu``/``sigma`` or a TruncatedNormal
    ``loc``/``scale``/``low``/``high``, as rapid_mmm.converted_prior's
    ``calibration_entry`` writes), every other channel Meridian's default
    LogNormal (``default``: its distribution or a (mu, sigma) pair)."""
    import numpy as np

    if isinstance(default, (tuple, list)):
        d = {"distribution": "LogNormal", "mu": float(default[0]), "sigma": float(default[1])}
    else:
        d = {"distribution": "LogNormal", "mu": float(np.asarray(default.loc).reshape(-1)[0]),
             "sigma": float(np.asarray(default.scale).reshape(-1)[0])}
    given: dict[str, dict] = {}
    for p in roi_priors:
        ch, pr = str(p["channel"]), dict(p["roi_prior"])
        if ch not in media_channels:
            raise UserValueError(
                what=f"roi_priors names {ch!r}, not a media channel: {', '.join(media_channels)}.",
                why="an ROI prior is set only on the model's media channels.",
                next_step=f"use one of {', '.join(media_channels)}, or remove the entry for {ch!r}.")
        if ch in given:
            raise UserValueError(
                what=f"roi_priors gives {ch!r} twice.",
                why="a channel takes one ROI prior.",
                next_step=f"keep one roi_priors entry for {ch!r}.")
        fam = pr.get("distribution", "LogNormal")
        if fam == "LogNormal":
            if not float(pr["sigma"]) > 0:
                raise UserValueError(
                    what=f"roi_priors[{ch}].sigma must be positive, got {pr['sigma']}.",
                    why="sigma is the LogNormal prior's spread on the log scale.",
                    next_step=f"give roi_priors[{ch}] a sigma above 0.")
            given[ch] = {"distribution": fam, "mu": float(pr["mu"]), "sigma": float(pr["sigma"])}
        elif fam == "TruncatedNormal":
            loc, scale, low, high = (float(pr[k]) for k in ("loc", "scale", "low", "high"))
            if not (scale > 0 and low >= 0 and high > low):
                raise UserValueError(
                    what=(f"roi_priors[{ch}]: a TruncatedNormal ROI prior needs scale > 0 "
                          f"and 0 <= low < high; got scale {scale}, low {low}, high {high}."),
                    why="otherwise it isn't a distribution over non-negative ROIs.",
                    next_step=f"correct scale, low and high in roi_priors for {ch}.")
            given[ch] = {"distribution": fam, "loc": loc, "scale": scale, "low": low, "high": high}
        else:
            raise UserValueError(
                what=f"roi_priors[{ch}]: distribution {fam!r} isn't built.",
                why="Meridian's ROI priors here are LogNormal or TruncatedNormal only.",
                next_step=('set "distribution" to "LogNormal" (mu, sigma) or "TruncatedNormal" '
                           "(loc, scale, low, high), or leave it out for LogNormal."))
    return [given.get(c, d) for c in media_channels]


def roi_m_distribution(components: list[dict], tfd, independent, float_dtype):
    """``roi_m`` from per-channel priors of mixed families: Meridian's
    IndependentMultivariateDistribution of scalar components, in channel
    order, each in Meridian's float type (all components must share it)."""
    import numpy as np

    def f(v):
        return np.asarray(v, dtype=float_dtype)

    parts = []
    for c in components:
        if c["distribution"] == "LogNormal":
            parts.append(tfd.LogNormal(f(c["mu"]), f(c["sigma"])))
        else:
            parts.append(tfd.TruncatedNormal(loc=f(c["loc"]), scale=f(c["scale"]),
                                             low=f(c["low"]), high=f(c["high"])))
    return independent(parts, name="roi_m")


def mask_groups(geo_weeks, geos=None) -> dict[str, list[str]]:
    """``exclude_geo_weeks`` ([[geo, date], ...], as hb's and
    PyMC-Marketing's configs and export_common.anomaly_geo_weeks give it) as
    {geo: [dates]}, sorted, for Meridian's per-geo holdout. ``geos``: the
    data's geos, to reject a name the data doesn't have."""
    out: dict[str, set[str]] = defaultdict(set)
    for item in geo_weeks or []:
        if not isinstance(item, (list, tuple)) or len(item) != 2:
            raise UserValueError(
                what=f"exclude_geo_weeks entries must be [geo, date], got {item!r}.",
                why="each excluded week is one region's week, named by its geo and date.",
                next_step='write each entry as ["<geo>", "YYYY-MM-DD"].')
        geo, date = str(item[0]), _parse_date(item[1], "exclude_geo_weeks date")
        if geos is not None and geo not in set(geos):
            raise UserValueError(
                what=f"exclude_geo_weeks names geo {geo!r}, which isn't in the data.",
                why="only the data's own geos can have weeks left out.",
                next_step=f"use one of the data's geos: {', '.join(sorted(set(geos)))}.")
        out[geo].add(date)
    if not out:
        raise UserValueError(
            what="exclude_geo_weeks is empty.",
            why="it is set but names no geo-week to leave out.",
            next_step="list the [geo, date] weeks to leave out, or remove exclude_geo_weeks.")
    return {g: sorted(d) for g, d in sorted(out.items())}


def _mask_spec(groups: dict[str, list[str]]):
    """Meridian 2.2.2's per-geo holdout (GeoHoldoutSpec, one-week DateRanges):
    the weeks leave the likelihood only, like hb's and PyMC-Marketing's
    exclude_geo_weeks. Its KPI scaling still includes them (HOLDOUT_LEAK)."""
    from meridian.model import spec

    return spec.HoldoutSpec(spec=[spec.GeoHoldoutSpec(geos=[g], date_ranges=[spec.DateRange(d, d) for d in ds])
                                  for g, ds in groups.items()])


def meridian_alpha_prior(media_channels: list[str],
                         adstock_prior: dict) -> tuple[list[float], list[float]]:
    """Beta(a, b) for ``alpha_m`` in Meridian's media-channel order
    (``input_data.media_channel``, named by the config's ``media_to_channel``
    values), from ``model_spec.adstock_prior`` keyed by those names. alpha_m is
    the weekly decay over max_lag + 1 normalised weights, the same parameter
    as Robyn's theta (carryover.from_robyn_theta), so the plans' Beta priors
    on theta apply unchanged."""
    from .priors import adstock_prior as resolve

    return tuple(resolve(adstock_prior, media_channels, MERIDIAN_ALPHA_DEFAULT))


def _holdout_spec(holdout: dict):
    from meridian.model import spec

    if "dates" in holdout:
        return spec.HoldoutSpec(spec=[spec.DateRange(start, end)
                                      for start, end in holdout["dates"]])
    return spec.HoldoutSpec(spec=spec.RandomHoldoutSpec(
        ratio=holdout["random_ratio"], seed=holdout["seed"]))


def _calibrated_prior(data, tests: list[dict], spec_kwargs: dict):
    """ROI priors for lift-tested channels, via Meridian's CalibrationBuilder,
    as PriorDistribution keyword arguments (merged with any adstock prior)."""
    from meridian.model.calibration import prior_builder

    known = {str(c) for c in data.get_all_paid_channels()}
    unknown = sorted({t["channel"] for t in tests} - known)
    if unknown:
        raise UserValueError(
            what=f"calibration names channel(s) not in the data: {', '.join(unknown)}.",
            why="a lift test sets the ROI prior of one of the model's paid channels.",
            next_step=(f"use the paid channels' names. Paid channels are: "
                       f"{', '.join(sorted(known))}."))
    builder_kwargs = {}
    if "max_lag" in spec_kwargs:
        builder_kwargs["max_lag"] = spec_kwargs["max_lag"]
    if "adstock_decay_spec" in spec_kwargs:
        builder_kwargs["adstock_decay_spec"] = spec_kwargs["adstock_decay_spec"]
    builder = prior_builder.CalibrationBuilder(data, **builder_kwargs)
    by_channel: dict[str, list[dict]] = defaultdict(list)
    for t in tests:
        by_channel[t["channel"]].append(t)
    for channel, ts in by_channel.items():
        builder.with_incrementality_experiment_result(
            channel,
            point_estimates=[t["experiment_roi"] for t in ts],
            standard_errors=[t["standard_error"] for t in ts],
            experiment_kpi_types=[t["kpi_type"] for t in ts],
            experiment_total_spends=[t["total_spend"] for t in ts],
            experiment_start_dates=[t["start_date"] for t in ts],
            experiment_end_dates=[t["end_date"] for t in ts],
        )
    priors = builder.build()
    return {k: v for k, v in (("roi_m", priors.roi_m), ("roi_rf", priors.roi_rf))
            if v is not None}


def load_model(path: str | Path):
    require_extra("meridian", "rapid-mmm-export")
    path = str(path)
    if path.endswith((".binpb", ".txtpb", ".textproto")):
        from meridian.schema.serde import meridian_serde
        return meridian_serde.load_meridian(path)
    from meridian.model import model
    return model.load_mmm(path)


def save_model(mmm, out_dir: str | Path) -> Path:
    """Save the fitted model next to the export so it can be re-exported.

    Uses Meridian's proto format when the ``schema`` extra is installed, and
    falls back to its (deprecated) pickle format otherwise.
    """
    out_dir = Path(out_dir)
    try:
        from meridian.schema.serde import meridian_serde
        path = out_dir / "model.binpb"
        meridian_serde.save_meridian(mmm, str(path))
    except ImportError:
        import warnings
        from meridian.model import model
        path = out_dir / "model.pkl"
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            model.save_mmm(mmm, str(path))
    return path


# --------------------------------------------------------------------- CLI

def _common_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--out", required=True, help="folder to write the export to")
    p.add_argument("--draws", type=int, default=200,
                   help="posterior draws to export for credible intervals (default 200)")
    p.add_argument("--ci-level", type=float, default=0.9)
    p.add_argument("--currency", default="", help=currencies.HELP)
    p.add_argument("--model-name", help="the model's name (default: meridian-mmm)")
    p.add_argument("--interactions", help="optional interactions.csv to include")
    p.add_argument("--multipliers", type=float, nargs="+", default=DEFAULT_MULTIPLIERS,
                   help="spend multipliers for the response curves")


def _export(mmm, args, calibration_tests: list[dict] | None = None, config: dict | None = None) -> None:
    """``config`` is the fit config, which names the outcome's column and its
    type. Without one, as in business F's example, the export doesn't record
    them."""
    export = extract(mmm, n_draws=args.draws, multipliers=tuple(args.multipliers),
                     ci_level=args.ci_level, currency=args.currency,
                     model_name=args.model_name or "meridian-mmm", calibration_tests=calibration_tests,
                     out_dir=args.out)
    if config:
        export["model_info"].update(outcomes.record_meridian(config, export["model_info"]["outcome"]))
    out = write_export(export, args.out, interactions=args.interactions)
    print(f"Wrote rapid-mmm export to {out}")


def looks_like_a_count(config: dict, file: str) -> str:
    """A line for before the fit, when Meridian will take an outcome as
    revenue and its column's name is plainly a count; "" otherwise. A refresh
    repeats it in its summary, after the fit. Where the config doesn't settle
    it (``outcomes.record_meridian``), the line says what that costs. A column
    with a new name goes through ``init``: Meridian may read a copy it made."""
    column, kpi_type = outcomes.of_config(config), config.get("kpi_type")
    if outcomes.kind(column) != "count" or outcomes.of_kpi_type(kpi_type or "revenue") != "money":
        return ""
    says = (f"{file} says the outcome is revenue, but" if kpi_type else
            f'{file} has no "kpi_type", so Meridian takes the outcome as revenue, but')
    line = (f'{says} its column, {column}, {outcomes.LOOKS}. If it is a count, set "kpi_type" to "non_revenue" there '
            "and fit the model again.")
    if outcomes.record_meridian(config, "revenue")["outcome_from"] == "config":
        return line
    money = ("rename the column in the data file, then run rapid-mmm init and the fit again" if outcomes.misread(column)
             else 'set "kpi_type" to "revenue" and export the model again with --config')
    return f"{line} If it is money, {money}: no client report is built until then."


def main_export(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description="Export a fitted Meridian model for rapid-mmm.")
    p.add_argument("--model", required=True, help=".binpb/.txtpb (save_meridian) or .pkl")
    p.add_argument("--config", help="the fit config, for its currency, and to record the data "
                                    "fingerprint and the training weeks' spend range")
    _common_args(p)
    args = p.parse_args(argv)
    previous = read_info(args.out)     # re-exporting a saved model: no refit
    config = (json.loads(Path(args.config).read_text(encoding="utf-8"))
              if args.config else None)
    args.currency = currencies.for_command(args, config or {}, undone="Nothing was written.")
    new_fp = data_fingerprint(config["csv_path"]) if config else None
    if config and previous and fingerprints_differ(previous.get("data_fingerprint"), new_fp):
        sys.exit(user_message(
            what=(f"{config['csv_path']} isn't the data the export in {args.out} was fitted on "
                  "(its fingerprint differs); nothing was written."),
            why="a re-export must describe the data the saved model was fitted on.",
            next_step=("pass --config with the fit config the model was fitted from, pointing "
                       "at the same data file, or refit on the new data.")))
    spend = spend_range_fields(config) if config else None     # read before anything is written
    # A model saved before v0.12 has no fit record; --config checked its data
    # against the replaced export's fingerprint, which is what that record
    # would have shown (with the config hash).
    old_fp = (previous or {}).get("data_fingerprint") or {}
    same_data = bool(new_fp and old_fp.get("sha256") and old_fp["sha256"] == new_fp["sha256"])
    profile = same_fit_file(args.out, args.model, PROFILE)     # before write_export clears it
    mmm = load_model(args.model)
    if config:          # a model saved before 0.12.3 may hold other regions than its data
        regions.check_fitted(mmm.input_data.geo.values, config["csv_path"], regions.column(config))
    else:
        say(regions.unchecked_note(mmm.input_data.geo.values))
    with restored_on_failure(args.out):
        _export(mmm, args, config=config)
        say(carry_forward(args.out, previous, args.model, same_data=same_data, profile=profile,
                          named=bool(args.model_name))[1])
        if config:
            if not (read_info(args.out) or {}).get("data_fingerprint"):
                stamp_fingerprint(args.out, config["csv_path"])
            stamp_spend_range(args.out, config, fields=spend)
    record_run(args.out, engine="meridian", action="export")
    say(register_export(args.out))


def main_fit(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description="Fit Meridian from a CSV and export for rapid-mmm.")
    p.add_argument("--config", required=True, help="JSON fit config (see docs/engines.md)")
    data_check.add_arguments(p)
    _common_args(p)
    args = p.parse_args(argv)
    from .checkout import require_checkout
    require_checkout(args.config)
    config = json.loads(Path(args.config).read_text(encoding="utf-8"))
    args.currency = currencies.for_command(args, config)
    checked = data_check.for_command(args, config, "meridian", "rapid-mmm-fit")
    config, registry_cal = pull_for_fit("meridian", config, Path(args.config), Path(args.out))
    for note in registry_cal["notes"]:
        print(f"Note: {note}")
    say(looks_like_a_count(config, Path(args.config).name))
    data = read_data(config)
    mmm = fit(config)
    _export(mmm, args, calibration_tests=parse_calibration(config.get("calibration")), config=config)
    stamp(args.out, registry_cal)
    stamp_fingerprint(args.out, config["csv_path"])
    stamp_spend_range(args.out, config)
    saved = save_model(mmm, args.out)
    record_fit_identity(args.out, saved, config)
    data_check.stamp(args.out, checked)
    write_profile(args.out, config, data)
    print(f"Saved fitted model to {saved}")
    record_run(args.out, engine="meridian", config=config, action="fit")
    say(register_export(args.out))


if __name__ == "__main__":
    main_export()
