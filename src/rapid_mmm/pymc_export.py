"""Fit a PyMC-Marketing MMM and export its results for rapid-mmm.

The PyMC-Marketing counterpart of meridian_export: it writes the same files
(model_info.json with health and calibration, channel_summary.csv,
response_curves.csv, response_curve_draws.csv), so the server and
compare_models treat both models alike. The server itself never imports
PyMC.

    pip install -e ".[pymc]"

    # Fit from a CSV described by a JSON config, then export
    rapid-mmm-fit-pymc --config pymc_config.json --out results/

    # Or export a model you already fitted and saved with mmm.save()
    rapid-mmm-export-pymc --model model.nc --out results/

Written against PyMC-Marketing 1.5 (pymc_marketing.mmm.MMM). No C
compiler is needed: PyTensor 3 compiles with Numba (docs/requirements.md).
See docs/engines.md, "Fit and export with PyMC-Marketing".
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import warnings
from collections import defaultdict
from collections.abc import Mapping
from importlib.util import find_spec
from pathlib import Path

from . import currencies, data_check, data_file, outcomes, regions
from .calibrate import pull_for_fit, stamp
from .data_changes import PROFILE, read_data, write_profile
from .errors import InternalError, UserValueError, require_extra, user_message
from .experiment_config import (  # noqa: F401  (calibration_record: re-exported)
    calibration_record,
    flag,
    parse_experiment_calibration,
    parse_pymc_calibration,
    with_experiments,
)
from .history import record_run
from .textfiles import write_text
from .health_rules import HOLDOUT_MAPE_REVIEW  # noqa: F401  (re-exported)
from .health_rules import fit_checks as _checks
from .health_rules import ess_summary, posterior_arrays
from .health_rules import rhat_summary as shared_rhat_summary
from .export_common import (
    CONTRACTION_DRAWS,
    DEFAULT_MULTIPLIERS,
    MROI_MULTIPLIER,
    POSTERIOR_ROI_METHOD,
    _num,
    holdout_rows,
    parse_holdout,
    read_info,
    record_fit_identity,
    register_export,
    say,
    stamp_fingerprint,
    stamp_spend_range,
    thin_indices,
    write_export,
)

ATTR_HOLDOUT = "rapid_mmm_holdout"
ATTR_CALIBRATION = "rapid_mmm_calibration"
ATTR_SAMPLER = "rapid_mmm_sampler"
ATTR_PLAN = "rapid_mmm_plan_options"
ATTR_EXPERIMENTS = "rapid_mmm_experiments"
# The sampler's target acceptance when a config gives none. PyMC-Marketing
# 1.5's own default is the same (ModelBuilder.default_sampler_config); set
# here so a library change can't move it away from the shipped configs.
DEFAULT_TARGET_ACCEPT = 0.95

ADSTOCKS = {"geometric": "GeometricAdstock", "delayed": "DelayedAdstock",
            "weibull_pdf": "WeibullPDFAdstock", "weibull_cdf": "WeibullCDFAdstock"}
SATURATIONS = {"logistic": "LogisticSaturation", "hill": "HillSaturation",
               "michaelis_menten": "MichaelisMentenSaturation",
               "tanh": "TanhSaturation"}


# ------------------------------------------------------- config (no PyMC)
# parse_pymc_calibration and calibration_record live in experiment_config
# (shared with hb, no engine imports) and are imported above.


EXPERIMENT_HOLDOUT_LEAK = (
    "Not a clean holdout: an in-model experiment's measured weeks overlap the holdout "
    "(experiment_holdout_overlap). The fit that scores the holdout leaves that experiment out, "
    "since its weeks aren't in that fit, but the exported fit uses its readout, the outcome in "
    "held-out weeks.")


def experiment_window(test: dict, dates: list[str]) -> list[int]:
    """The indices of a test's measured weeks in the data's sorted weeks."""
    name = test.get("experiment")
    where = f"experiment {name} ({test['channel']})" if name else f"experiment ({test['channel']})"
    if test["start_date"] not in dates:
        raise UserValueError(
            what=f"{where}: start_date {test['start_date']} is not one of the data's weeks.",
            why="the test's measured weeks are found by their dates in the data.",
            next_step=("set start_date to the date of the test's first week as the data "
                       f"writes it (the data runs {dates[0]} to {dates[-1]})."
                       if dates else "check the test's start_date against the data's dates."))
    t0 = dates.index(test["start_date"])
    if t0 + test["measured_weeks"] > len(dates):
        raise UserValueError(
            what=f"{where}: its measured weeks run past the data's last week.",
            why="the data must cover the test and its cool-down.",
            next_step=("add the missing weeks to the data, or leave this test out until "
                       "they are in it."))
    return list(range(t0, t0 + test["measured_weeks"]))


GEOS_NOT_IN_DATA_WHY = "the test's spend change is applied to the data's own geos."
GEOS_NOT_IN_DATA_NEXT = ("use the data's geo names in the test's delta_x (in its registry "
                         "record or the fit config).")
NEGATIVE_SPEND_WHY = ("the data's spend is the spend with the change, so removing delta_x "
                      "must leave zero or more.")
NEGATIVE_SPEND_NEXT = ("check delta_x's sign: a go-dark or a cut is negative, an increase "
                       "positive (and no larger than the data's spend in the test weeks).")


def experiments_in_holdout(tests: list[dict], dates: list[str], holdout_start: str | None,
                           allow: bool) -> list[bool]:
    """Which tests' measured weeks overlap the holdout. Refused unless
    ``allow`` (the config's ``experiment_holdout_overlap``): a readout is the
    outcome in its measured weeks, so it would leak held-out weeks."""
    out = []
    for t in tests:
        weeks = [dates[i] for i in experiment_window(t, dates)]
        hit = holdout_start is not None and weeks[-1] >= holdout_start
        if hit and not allow:
            raise UserValueError(
                what=(f"experiment {t.get('experiment', t['channel'])}: its measured weeks "
                      "overlap the holdout."),
                why="its readout would leak held-out outcomes into the fit.",
                next_step=("move the holdout, leave the test out, or set "
                           '"experiment_holdout_overlap": true (the holdout is then marked '
                           "not clean)."))
        out.append(hit)
    return out


def check_experiments(tests: list[dict], df, date: str, geo: str | None) -> None:
    """The checks add_experiment_likelihoods makes, run on the data frame
    before any fit: each test's weeks lie in the data, its geos exist, and
    undoing its change leaves no negative spend. A test the holdout-scoring
    fit leaves out is otherwise first built after that fit has sampled."""
    days = df[date].dt.strftime("%Y-%m-%d")
    dates = sorted(days.unique())
    for i, t in enumerate(tests):
        where = f"experiment {t.get('experiment', i + 1)} ({t['channel']})"
        tm = experiment_window(t, dates)
        weeks = set(dates[tm[0]:tm[0] + t["weeks"]])
        if geo:
            missing = [g for g in t["delta_x"] if g not in set(df[geo].astype(str))]
            if missing:
                raise UserValueError(
                    what=f"{where}: delta_x names geo(s) {missing} not in the data.",
                    why=GEOS_NOT_IN_DATA_WHY, next_step=GEOS_NOT_IN_DATA_NEXT)
            for g, dx in t["delta_x"].items():
                spend = df.loc[(df[geo].astype(str) == g) & days.isin(weeks), t["channel"]]
                if (spend - dx < -1e-9).any():
                    raise UserValueError(
                        what=f"{where}: undoing the change gives negative spend in {g}.",
                        why=NEGATIVE_SPEND_WHY, next_step=NEGATIVE_SPEND_NEXT)
        else:
            spend = df.loc[days.isin(weeks)].groupby(date)[t["channel"]].sum()
            if (spend - sum(t["delta_x"].values()) < -1e-9).any():
                raise UserValueError(
                    what=f"{where}: undoing the change gives negative spend.",
                    why=NEGATIVE_SPEND_WHY, next_step=NEGATIVE_SPEND_NEXT)


def experiment_holdout_leak(attrs: Mapping) -> str | None:
    """The export's ``health.holdout_leak`` when an in-model experiment
    overlapping the holdout was let in (``experiment_holdout_overlap``)."""
    exps = json.loads(attrs.get(ATTR_EXPERIMENTS) or "null")
    return EXPERIMENT_HOLDOUT_LEAK if exps and any(exps["in_holdout"]) else None


def add_experiment_likelihoods(mmm, tests: list[dict], observe: bool = True,
                               prefix: str = "experiment") -> list[str]:
    """Add each test to a built PyMC-Marketing model as a likelihood on the
    model's own prediction of it: the channel's contribution with the data's
    spend, less the same with ``delta_x`` undone in the test weeks, summed
    over the treated geos and the measured weeks only, in outcome units.

    The counterfactual reuses the model's own graph: ``channel_contribution``
    is cloned with ``channel_data`` replaced, so the adstock, saturation,
    scaling and geo structure are the model's. Each prediction is kept as a
    Deterministic (``<prefix>_<i>_lift``) for the export; ``observe=False``
    adds only those, to read a fit's prediction of a test it wasn't given
    (``pm.compute_deterministics``). Returns their names."""
    import numpy as np
    import pymc as pm
    import pytensor.tensor as pt
    from pytensor.graph.replace import graph_replace
    from pytensor.xtensor.type import as_xtensor

    model = mmm.model
    cd, cc = model["channel_data"], model["channel_contribution"]
    data_dims, cc_dims = tuple(cd.type.dims), tuple(cc.type.dims)
    raw = mmm.xarray_dataset["_channel"].transpose(*data_dims).values.astype(float)
    dates = [str(d)[:10] for d in model.coords["date"]]
    channels = [str(c) for c in model.coords["channel"]]
    geo_dims = [d for d in data_dims if d not in ("date", "channel")]
    geo_dim = geo_dims[0] if geo_dims else None
    geos = [str(g) for g in model.coords[geo_dim]] if geo_dim else []
    ts = model["target_scale"]
    ts_dims, ts_val = tuple(ts.type.dims), ts.values
    names = []
    with model:
        for i, t in enumerate(tests):
            where = f"experiment {t.get('experiment', i + 1)} ({t['channel']})"
            tm = experiment_window(t, dates)
            t0, c = tm[0], channels.index(t["channel"])
            cf = raw.copy()
            ax = {d: k for k, d in enumerate(data_dims)}
            if geo_dim == ONE_REGION:
                t = {**t, "delta_x": {ONE_REGION: sum(t["delta_x"].values())}}
            if geo_dim:
                missing = [g for g in t["delta_x"] if g not in geos]
                if missing:
                    raise UserValueError(
                        what=f"{where}: delta_x names geo(s) {missing} not in the data.",
                        why=GEOS_NOT_IN_DATA_WHY, next_step=GEOS_NOT_IN_DATA_NEXT)
                gi = [geos.index(g) for g in t["delta_x"]]
                for g, dx in t["delta_x"].items():
                    idx = [slice(None)] * cf.ndim
                    idx[ax["date"]] = slice(t0, t0 + t["weeks"])
                    idx[ax[geo_dim]] = geos.index(g)
                    idx[ax["channel"]] = c
                    cf[tuple(idx)] -= dx
            else:
                # A national model: the treated geos' changes add up in the
                # national series.
                gi = None
                idx = [slice(None)] * cf.ndim
                idx[ax["date"]] = slice(t0, t0 + t["weeks"])
                idx[ax["channel"]] = c
                cf[tuple(idx)] -= sum(t["delta_x"].values())
            if np.any(cf < -1e-9):
                raise UserValueError(
                    what=f"{where}: undoing the change gives negative spend.",
                    why=NEGATIVE_SPEND_WHY, next_step=NEGATIVE_SPEND_NEXT)
            # Both arms read the fit's spend as constants, not the shared
            # channel_data: predicting other weeks swaps that data (the
            # holdout prediction does), and the test's weeks must stay put.
            act_x = as_xtensor(pt.constant(raw), dims=data_dims)
            cf_x = as_xtensor(pt.constant(cf), dims=data_dims)
            diff = (graph_replace(cc, {cd: act_x}, strict=False).values
                    - graph_replace(cc, {cd: cf_x}, strict=False).values)
            # Select the measured weeks, the channel and the treated geos by name.
            order = [cc_dims.index(d) for d in ("date", *([geo_dim] if geo_dim else []), "channel")]
            diff = diff.transpose(*order)[np.asarray(tm)][..., c]         # (Tm,) or (Tm, G)
            if geo_dim:
                if ts_dims == (geo_dim,):
                    diff = diff * ts_val[None, :]
                elif ts_dims:
                    raise InternalError(f"target scale with dims {ts_dims} isn't handled")
                else:
                    diff = diff * ts_val
                lift = diff[:, np.asarray(gi)].sum()
            else:
                lift = (diff * ts_val).sum()
            pred = pm.Deterministic(f"{prefix}_{i}_lift", lift)
            names.append(pred.name)
            if observe:
                pm.Normal(f"{prefix}_{i}", mu=pred, sigma=t["sigma"], observed=t["lift"])
    return names


def experiment_record(mmm, ci_level: float) -> dict:
    """The export's ``calibration.experiments``: each in-model experiment's
    measured lift, sigma and the fit's predicted median and interval."""
    import numpy as np

    stored = json.loads(mmm.idata.attrs.get(ATTR_EXPERIMENTS) or "null")
    if not stored:
        return {}
    post = mmm.idata["posterior"].to_dataset()
    lo, hi = (1 - ci_level) / 2 * 100, (1 + ci_level) / 2 * 100
    rows = []
    for i, t in enumerate(stored["tests"]):
        name = f"experiment_{i}_lift"
        pred = np.asarray(post[name]).ravel() if name in post else None
        rows.append({**t, "measured_lift": t["lift"],
                     **({"predicted_lift": {"median": float(np.median(pred)),
                                            "ci": [float(np.percentile(pred, lo)),
                                                   float(np.percentile(pred, hi))]}}
                        if pred is not None else {}),
                     **({"note": "the measured weeks overlap the holdout (allowed by "
                                 "experiment_holdout_overlap; the holdout is not clean)"}
                        if stored["in_holdout"][i] else {})})
        rows[-1].pop("lift", None)
    return {"experiments": rows,
            "experiments_method": "Each test simulated inside the model (its geos, weeks and "
                                  "spend change, through the model's own adstock and saturation "
                                  "graph, over the measured weeks only) and observed against the "
                                  "measured lift"}


def parse_pymc_holdout(cfg: dict | None) -> dict | None:
    """Like parse_holdout, but dates only, as a single range: a time-series
    model can only predict weeks after the ones it was fitted on."""
    h = parse_holdout(cfg)
    if h is None:
        return None
    if "dates" not in h:
        raise UserValueError(
            what="PyMC-Marketing needs a date holdout ({'dates': [[start, end]]}), and the config gives random_ratio.",
            why="a random share of weeks can't be predicted by a time-series model.",
            next_step='replace random_ratio with "dates": [[start, end]] covering the data\'s last weeks.')
    if len(h["dates"]) != 1:
        raise UserValueError(
            what=f"PyMC-Marketing needs a single holdout range at the end of the data; the config gives {len(h['dates'])}.",
            why="a time-series model can only predict weeks after the ones it was fitted on.",
            next_step="give one [start, end] range that runs to the data's last week.")
    return h


def fit_stats(y, yhat) -> dict:
    """R², MAPE and wMAPE of predictions ``yhat`` against ``y`` (numpy)."""
    import numpy as np

    y, yhat = np.asarray(y, dtype=float).ravel(), np.asarray(yhat, dtype=float).ravel()
    err = y - yhat
    sst = float(((y - y.mean()) ** 2).sum())
    nz = y != 0
    return {"r_squared": _num(1 - float((err ** 2).sum()) / sst) if sst else None,
            "mape": _num(np.mean(np.abs(err[nz] / y[nz]))) if nz.any() else None,
            "wmape": _num(np.abs(err).sum() / np.abs(y).sum()) if np.abs(y).sum() else None}


# ------------------------------------------------------------------ helpers

def _engine() -> str:
    try:
        from importlib.metadata import version
        return f"PyMC-Marketing {version('pymc-marketing')}"
    except Exception:  # pragma: no cover
        return "PyMC-Marketing"


def _custom_dims(mmm) -> tuple[str, ...]:
    return tuple(mmm.dims or ())


# geo_pooling needs a region, and national data has none (issue 175). The rows
# get one in memory: the file, the config and the export never name it.
ONE_REGION = "_national"


def one_region(config: dict, *rows) -> tuple:
    """(config, *rows) as a model is built from them. National data whose
    config sets ``geo_pooling`` gets a column that puts every row in one
    region. Anything else comes back as it is."""
    if config.get("geo_column") or (config.get("model_spec") or {}).get("geo_pooling") is None:
        return (config, *rows)
    return ({**config, "geo_column": ONE_REGION},
            *(r if r is None else r.assign(**{ONE_REGION: ONE_REGION}) for r in rows))


def _region_dims(mmm) -> tuple[str, ...]:
    """The model's region dimension; none for national data (``one_region``)."""
    dims = _custom_dims(mmm)
    return () if dims == (ONE_REGION,) else dims


def fitted_regions(mmm, dim: str | None = None) -> list[str]:
    """The regions in a saved or fitted model's own data (``dim``: the region
    dimension, by default the model's only one); none for a national model."""
    dims = _region_dims(mmm)
    dim = dim or (dims[0] if len(dims) == 1 else None)
    if dim not in dims:
        return []
    return [str(g) for g in mmm.idata["fit_data"].to_dataset()[dim].values]


def _fit_frame(mmm):
    """The data the model was fitted on, as a DataFrame (date, dims, columns)."""
    return mmm.idata["fit_data"].to_dataset().to_dataframe().reset_index()


def _predict_draws(mmm, X, **kw):
    """Posterior-predictive draws of the target (the likelihood's own
    noise included), original scale, (chain, draw, date, *dims)."""
    pp = mmm.sample_posterior_predictive(X, extend_idata=False, combined=False,
                                         progressbar=False, **kw)
    scale = mmm.get_scales_as_xarray()["target_scale"]
    return pp["y"] * scale


def _predict(mmm, X, **kw):
    """Posterior-predictive mean of the target, original scale, (date, *dims)."""
    return _predict_draws(mmm, X, **kw).mean(("chain", "draw"))


def national_band(draws, dims) -> tuple[list[float], list[float]]:
    """The 90% predictive interval of the national outcome per date, from
    (chain, draw, date, *dims) draws: geos summed within each draw."""
    from .export_common import predictive_band

    nat = draws.sum(dims) if dims else draws
    flat = nat.stack(sample=("chain", "draw")).transpose("sample", "date")
    return predictive_band(flat.values)


def _observed(X_with_y, mmm, pred):
    """Observed target laid out like ``pred``."""
    idx = [mmm.date_column, *_custom_dims(mmm)]
    obs = X_with_y.set_index(idx)[mmm.target_column].to_xarray()
    obs = obs.rename({mmm.date_column: "date"})
    return obs.reindex_like(pred)


def _stats_by_level(obs, pred, dims) -> dict:
    out = {"national": fit_stats(obs.sum(dims).values, pred.sum(dims).values)
           if dims else fit_stats(obs.values, pred.values)}
    if dims and tuple(dims) != (ONE_REGION,):
        out["geo"] = fit_stats(obs.values, pred.values)
    return out


def pymc_carryover(posterior, adstock_lookup: str, l_max: int, normalize: bool,
                   channels, keep) -> dict:
    """Each channel's geometric adstock (``adstock_alpha``) as fitted, at the
    exported draws: ``keep`` indexes the (chain, draw)-stacked samples, the
    same indices and order as the curve draws. ``l_max`` and ``normalize``
    come from the fitted model's own settings, never a library default.
    Other adstock forms aren't exported yet (designs then leave the engine
    out of carryover-based figures and say why)."""
    import numpy as np

    from .export_common import carryover_entry

    if adstock_lookup != "geometric" or normalize is None:
        # Recorded by name, so a design says why it can't apply it.
        return {c: {"convention": "pymc", "decay_function": adstock_lookup,
                    "source": "PyMC-Marketing; only GeometricAdstock before saturation "
                              "with a saved normalize setting is exported"}
                for c in channels}
    if "adstock_alpha" not in posterior:
        return {}
    a = posterior["adstock_alpha"].stack(sample=("chain", "draw"))
    keep = np.asarray(keep)
    extra = [d for d in a.dims if d not in ("channel", "sample")]

    def entry(v):
        return carryover_entry(
            "pymc", "geometric", np.asarray(v, dtype=float)[keep], n_lags=int(l_max),
            engine_lag_setting={"l_max": int(l_max), "normalize": bool(normalize)},
            normalised=bool(normalize), parameter="adstock_alpha",
            source="PyMC-Marketing GeometricAdstock, lags 0..l_max-1")
    out = {}
    for c in channels:
        ac = a.sel(channel=c) if "channel" in a.dims else a
        if not extra:
            out[c] = entry(ac.transpose("sample").values)
        elif len(extra) == 1:
            d = extra[0]
            out[c] = {"convention": "pymc", "decay_function": "geometric", "varies_by": d,
                      "by": {str(g): entry(ac.sel({d: g}).transpose("sample").values)
                             for g in ac.coords[d].values}}
    return out


def adstock_settings(attrs: Mapping) -> tuple[str, int, bool]:
    """(form, l_max, normalize) of a fitted model's adstock, from the saved
    model's own config (``idata.attrs["adstock"]``), never a library default
    (PyMC-Marketing's defaults have changed across versions). Form is
    "geometric" only for a GeometricAdstock applied before saturation in
    "After" mode; anything else is reported by name and not exported."""
    cfg = json.loads(attrs["adstock"]) if isinstance(attrs.get("adstock"), str) \
        else dict(attrs.get("adstock") or {})
    kind = str(cfg.get("__type__", "")).rsplit(".", 1)[-1]
    first = attrs.get("adstock_first", True)
    first = json.loads(first) if isinstance(first, str) else bool(first)
    ok = kind == "GeometricAdstock" and str(cfg.get("mode", "After")) == "After" and first
    form = "geometric" if ok else f"{kind or 'unknown'} (mode {cfg.get('mode')}, " \
                                  f"adstock_first {first})"
    return form, int(cfg.get("l_max", 0)), bool(cfg["normalize"]) if "normalize" in cfg else None


# ---------------------------------------------------------------- extract

def increment(incr, factor: float, channels, dims):
    """(sample, channel) increment at a spend factor from an Incrementality
    tool, signed as PyMC does: f(x) - f(a x) for a <= 1, f(a x) - f(x) for
    a > 1. Over the whole fitted period, carryover included."""
    import numpy as np

    v = incr.compute_incremental_contribution(
        frequency="all_time", counterfactual_spend_factor=float(factor))
    if dims:
        v = v.sum(list(dims))
    v = v.stack(sample=("chain", "draw")).transpose("sample", "channel")
    return np.asarray(v.sel(channel=channels).values, dtype=float)


PRIOR_ROI_METHOD = ("ROI draws from the model's priors, no refit: pm.sample_prior_predictive on "
                    "the fitted model's graph, then the same counterfactual as the posterior "
                    "(compute_incremental_contribution, spend factor 0, whole period).")


def _roi_on(mmm, group, channels) -> dict[str, list[float]]:
    """Switch-off ROI per draw for any draws put in the posterior's place,
    through the same Incrementality counterfactual as the export's."""
    import xarray as xr
    from pymc_marketing.mmm.incrementality import Incrementality

    shadow = mmm.idata.copy()
    shadow["posterior"] = xr.DataTree(group.to_dataset() if hasattr(group, "to_dataset") else group)
    base = increment(Incrementality(model=mmm, idata=shadow), 0.0, channels, _custom_dims(mmm))
    fit_data = mmm.idata["fit_data"].to_dataset()
    out = {}
    for j, c in enumerate(channels):
        s = float(fit_data[c].sum())
        out[c] = [float(v) for v in base[:, j] / s] if s else []
    return out


def posterior_subset(posterior, n_draws: int, seed: int = 0):
    """``n_draws`` of the posterior's (chain, draw) samples, chosen as the
    exporters choose draws, as one chain."""
    import numpy as np

    ds = posterior.to_dataset() if hasattr(posterior, "to_dataset") else posterior
    keep = thin_indices(ds.sizes["chain"] * ds.sizes["draw"], n_draws, seed)
    st = ds.stack(sample=("chain", "draw")).isel(sample=keep)
    st = st.drop_vars(["sample", "chain", "draw"]).rename({"sample": "draw"})
    return st.assign_coords(draw=np.arange(len(keep))).expand_dims(chain=[0]).transpose("chain", "draw", ...)


def prior_roi(mmm, n_draws: int = CONTRACTION_DRAWS, seed: int = 0) -> dict:
    """model_info's ``prior_roi`` block: ``n_draws`` ROI draws per channel
    sampled from the fitted model's priors (no refit), and as many posterior
    draws (round 2 R4), each read exactly as the export's ROI (switch-off;
    PyMC-Marketing has no synergy)."""
    import pymc as pm

    channels = [str(c) for c in mmm.channel_columns]
    names = [n for n in mmm.idata.posterior.data_vars if n in mmm.model.named_vars]
    with mmm.model:
        prior = pm.sample_prior_predictive(draws=n_draws, var_names=names, random_seed=seed).prior
    posterior = _roi_on(mmm, posterior_subset(mmm.idata.posterior, n_draws, seed), channels)
    link = str(mmm.link.value)                # any but identity: the returns don't add up to media's total
    return {"draws": int(n_draws), "seed": int(seed), "method": PRIOR_ROI_METHOD,
            "roi_definition": "switch_off", **({} if link == "identity" else {"link": link}),
            "channels": _roi_on(mmm, prior, channels),
            "posterior_draws": len(next(iter(posterior.values()), [])),
            "posterior_method": POSTERIOR_ROI_METHOD, "posterior": posterior}


def extract(
    mmm,
    n_draws: int = 200,
    multipliers: tuple[float, ...] = DEFAULT_MULTIPLIERS,
    ci_level: float = 0.9,
    currency: str = "",
    model_name: str = "pymc-mmm",
    outcome: str = "revenue",
    seed: int = 0,
    calibration_tests: list[dict] | None = None,
    calibration_notes: list[str] | None = None,
    include_health: bool = True,
    fit_seed: int | None = None,
    include_prior: bool = True,
) -> dict:
    """Turn a fitted PyMC-Marketing MMM into plain data for write_export.

    Response curves are built the way the Meridian exporter builds them:
    each channel's historical spend is scaled by a multiplier across all
    dates (and geos), and the incremental outcome over the fitted period,
    carryover included, is read for every posterior draw with
    PyMC-Marketing's own counterfactual tool,
    ``mmm.incrementality.compute_incremental_contribution``. ROI is the
    increment over zero spend divided by spend; mROI uses a 1% spend rise,
    like Meridian.
    """
    import numpy as np

    channels = [str(c) for c in mmm.channel_columns]
    dims = _custom_dims(mmm)
    fit_data = mmm.idata["fit_data"].to_dataset()
    spend = {c: float(fit_data[c].sum()) for c in channels}

    incr = mmm.incrementality

    def inc(factor: float) -> np.ndarray:
        return increment(incr, factor, channels, dims)

    base = inc(0.0)  # f(x) - f(0): what current spend adds over none

    def at(m: float) -> np.ndarray:
        """Incremental outcome over zero spend at m x current spend."""
        if m == 1.0:
            return base
        return base - inc(m) if m < 1 else base + inc(m)

    mults = sorted({float(m) for m in multipliers if m > 0} | {1.0})
    by_mult = {m: at(m) for m in mults}
    marginal = inc(MROI_MULTIPLIER)  # f(1.01 x) - f(x)
    total_draws = base.shape[0]
    rng = np.random.default_rng(seed)
    keep = np.sort(rng.choice(total_draws, size=min(n_draws, total_draws), replace=False))

    summary, curves, draws = [], [], []
    for j, name in enumerate(channels):
        s = spend[name]
        mean_inc = float(base[:, j].mean())
        summary.append({
            "channel": name, "spend": s, "incremental_outcome": mean_inc,
            "roi": mean_inc / s if s else float("nan"),
            "mroi": float((marginal[:, j] / (s * (MROI_MULTIPLIER - 1))).mean())
            if s else float("nan"),
        })
        for m in mults:
            curves.append({"channel": name, "spend": s * m,
                           "incremental_outcome": float(by_mult[m][:, j].mean())})
            for d_out, d in enumerate(keep):
                draws.append({"channel": name, "draw": d_out, "spend": s * m,
                              "incremental_outcome": float(by_mult[m][d, j])})

    total = float(fit_data[mmm.target_column].sum())
    media = sum(r["incremental_outcome"] for r in summary)
    dates = [str(d)[:10] for d in fit_data[mmm.date_column].values] \
        if mmm.date_column in fit_data.coords else []
    if calibration_tests is None:
        calibration = calibration_from_model(mmm)
    else:
        calibration = calibration_record(calibration_tests, calibration_notes)
    calibration = with_experiments(calibration, experiment_record(mmm, ci_level))
    model_info = {
        "model_name": model_name,
        "engine": _engine(),
        "outcome": outcome,
        "currency": currency,
        "period": f"{dates[0]}/{dates[-1]}" if dates else "",
        "period_weeks": len(dates),
        "total_outcome": total,
        "baseline_outcome": total - media,
        "ci_level": ci_level,
        "notes": {
            "source": "PyMC-Marketing",
            "posterior_draws_total": int(total_draws),
            "posterior_draws_exported": int(len(keep)),
            "curve_spend_multipliers": mults,
            **({"geo_pooling": GEO_POOLING_NOTE.format(sd=_pooling_sd(mmm))}
               if _pooled(mmm) and _region_dims(mmm) else {}),
            **({"plan_options": plan} if (plan := {**(plan_options(mmm) or {}), **(own_weeks(mmm) or {})}) else {}),
        },
        "calibration": calibration,
    }
    model_info["carryover"] = pymc_carryover(mmm.idata.posterior,
                                             *adstock_settings(mmm.idata.attrs), channels, keep)
    if len(_region_dims(mmm)) == 1:         # the model's own, for regions.with_check
        model_info["regions"] = fitted_regions(mmm)
    model_info["notes"]["exported_draw_indices"] = [int(k) for k in keep]
    if include_prior:
        # 1,000 prior and posterior ROI draws for contraction (Phase 3 round 2, R4).
        model_info["prior_roi"] = prior_roi(mmm, CONTRACTION_DRAWS, seed)
    model_info["chains"] = pymc_chains(mmm.idata, channels, base,
                                       [spend[c] for c in channels])
    sampler = json.loads(mmm.idata.attrs.get(ATTR_SAMPLER) or "null")
    if sampler:
        model_info["notes"]["sampler"] = sampler["sampler"]
        model_info["notes"]["sampling_seconds"] = sampler["sampling_seconds"]
        if sampler.get("note"):
            model_info["notes"]["sampler_note"] = sampler["note"]
    preds = None
    if include_health:
        # The fit's own seed (the holdout predictions' pattern): recorded in
        # the saved model since v0.9, else the fit config's (--config).
        health = extract_health(mmm, _own_seed(mmm, fit_seed))
        preds = health.pop("holdout_predictions", None)
        model_info["health"] = health
    return {**({"holdout_predictions": preds} if preds else {}),
            "model_info": model_info, "channel_summary": summary,
            "response_curves": curves, "response_curve_draws": draws}


def pymc_chains(idata, channels, incremental, spend) -> dict:
    """model_info's per-chain block: carryover (adstock_alpha), switch-off
    ROI over every draw, target log-probability (sample_stats.lp: PyMC-Marketing
    saves no log-likelihood) and divergences, per chain."""
    import numpy as np

    from .export_common import chain_summary, chains_first

    post, stats = idata.posterior, getattr(idata, "sample_stats", None)
    n = int(post.sizes["chain"])
    s = np.asarray(spend, dtype=float)
    roi = chains_first(np.asarray(incremental, dtype=float) / np.where(s > 0, s, np.nan), n)
    carry = None
    if "adstock_alpha" in post:
        a = post["adstock_alpha"]
        if "channel" in a.dims:
            a = a.sel(channel=list(channels)).transpose("chain", "draw", "channel", ...)
            carry = np.asarray(a.values, dtype=float)
    lp = div = None
    if stats is not None:
        if "lp" in stats:
            lp = np.asarray(stats["lp"].values, dtype=float)
        if "diverging" in stats:
            div = np.asarray(stats["diverging"].values)
    return chain_summary(n, channels, roi=roi, carryover=carry, carryover_parameter="adstock_alpha",
                         log_density=lp, log_density_kind="target log-probability (sample_stats.lp)",
                         divergences=div)


def calibration_from_model(mmm) -> dict:
    """Lift tests the model was fitted with, from what PyMC-Marketing records."""
    stored = mmm.idata.attrs.get(ATTR_CALIBRATION)
    if stored:
        return json.loads(stored)
    tests = []
    for rec in json.loads(mmm.idata.attrs.get("lift_test_calibrations") or "[]"):
        table = json.loads(rec["data"])
        for row in table["data"]:
            r = dict(zip(table["columns"], row))
            dx = float(r["delta_x"])
            t = {"channel": str(r["channel"]), "x": float(r["x"]), "delta_x": dx,
                 "delta_y": float(r["delta_y"]), "sigma": float(r["sigma"]),
                 "experiment_roi": float(r["delta_y"]) / dx,
                 "standard_error": float(r["sigma"]) / abs(dx)}
            for d in _custom_dims(mmm):
                if d in r:
                    t["geo"] = str(r[d])
            tests.append(t)
    return calibration_record(tests)


def rhat_summary(mmm) -> dict:
    """The largest R-hat over the sampled parameters, element by element.

    An element constant across every draw has no R-hat (NaN) and is left
    out, listed in ``r_hat_constant``. A NaN R-hat on an element that
    varies (one chain, say) is not left out: it is listed in
    ``r_hat_undefined``, and the shared standard fails it. The rule is
    ``health_rules.rhat_summary``, which hb uses too."""
    return shared_rhat_summary(_free_posterior(mmm))


def _free_posterior(mmm) -> dict:
    """The sampled (free) parameters' draws, chain and draw first; every
    posterior variable when the model's free variables aren't in it."""
    free = [v.name for v in mmm.model.free_RVs]
    post = mmm.idata["posterior"].to_dataset()
    return posterior_arrays(post, [v for v in free if v in post] or None)


def extract_health(mmm, fit_seed: int | None = None) -> dict:
    """Fit diagnostics in the format meridian_export.extract_health writes.

    ``fit_seed`` (the fit's sampling seed) seeds the in-sample
    posterior-predictive draw behind the fit statistics, so re-exporting a
    fit gives the same statistics; without it the draw is unseeded and a
    note says so.

    PyMC-Marketing has no model review like Meridian's, so the checks are
    built here: convergence (max R-hat over the sampled parameters),
    divergent transitions, and goodness of fit (holdout when the fit had
    one). Each part is best-effort; failures are listed in ``notes``.
    """
    import numpy as np

    # mcmc: the shared standard judges this block even when every sampler
    # number below failed to compute (each then reads "not assessed").
    health: dict = {"source": _engine(), "mcmc": True}
    notes: list[str] = []
    dims = _custom_dims(mmm)

    try:
        health.update(rhat_summary(mmm))
    except Exception as e:
        notes.append(f"R-hat unavailable: {e}")
    try:
        # v0.12: bulk ESS as hb computes it, so a well-mixed fit can PASS.
        health.update(ess_summary(_free_posterior(mmm)))
    except Exception as e:
        notes.append(f"Bulk ESS unavailable: {e}")

    try:
        ss = mmm.idata["sample_stats"].to_dataset()
        health["divergences"] = int(ss["diverging"].sum())
        health["draws"] = int(ss["diverging"].size)
    except Exception as e:
        notes.append(f"Divergences unavailable: {e}")

    fit: dict = {}
    try:
        X = _fit_frame(mmm)
        if fit_seed is None:
            notes.append("The fit statistics' posterior-predictive draw is unseeded (the fit's "
                         "seed isn't in the saved model; re-export with --config), so they vary "
                         "slightly between exports.")
        pred = _predict(mmm, X.drop(columns=[mmm.target_column]), random_seed=fit_seed)
        for level, stats in _stats_by_level(_observed(X, mmm, pred), pred, dims).items():
            fit.setdefault(level, {})["all"] = stats
    except Exception as e:
        notes.append(f"In-sample fit unavailable: {e}")
    stored = mmm.idata.attrs.get(ATTR_HOLDOUT)
    if stored:
        hold = json.loads(stored)
        health["holdout_window"] = hold["window"]
        leak = experiment_holdout_leak(mmm.idata.attrs)
        if leak:
            health["holdout_leak"] = leak
        if hold.get("predictions"):
            health["holdout_predictions"] = hold["predictions"]
        if hold.get("interval_note"):
            health.setdefault("notes", []).append(hold["interval_note"])
        for level, sets in hold["fit"].items():
            fit.setdefault(level, {}).update(sets)
    if fit:
        health["fit"] = fit

    checks = _checks(health)
    health["checks"] = checks
    order = {"PASS": 0, "REVIEW": 1, "FAIL": 2}
    # Never PASS when a part raised (its check reads "not assessed") or no
    # check ran at all (v0.12).
    raised = [n for n in notes if " unavailable: " in n]
    status = max([c["status"] for c in checks] + (["REVIEW"] if raised or not checks else []),
                 key=order.get)
    health["status"] = status
    health["summary"] = {"PASS": "All checks passed.",
                         "REVIEW": "Passed with reviews: look at the flagged checks.",
                         "FAIL": "Failed: fix the failed checks before using the model."}[status]
    health["channel_warnings"] = {}
    if notes:
        health["notes"] = notes
    return health


# ---------------------------------------------------------------- fit/load

def _read_frame(config: dict):
    """The config's data, checked, and its channels. Only pandas is needed,
    so a file no engine should fit is refused with or without PyMC-Marketing."""
    if find_spec("pandas") is None:
        require_extra("pymc", "rapid-mmm-fit-pymc")
    mapping = config.get("channel_columns")
    if not isinstance(mapping, dict) or not mapping:
        raise UserValueError(
            what="the fit config's channel_columns is missing or empty.",
            why="channel_columns must map each spend column to a channel name.",
            next_step='add it, e.g. "channel_columns": {"tv_spend": "tv"}.')
    data_file.check_names(config)
    df = data_file.for_fit(config).frame(parse_dates=True)
    # A column the config doesn't use can have a channel's name; the model needs one of each.
    r = data_file.roles(config)
    used = {r.date, r.outcome, r.region, *r.spend}      # a control can't have one: check_names
    df = df.drop(columns=[c for c in df.columns if c in mapping.values() and c not in used])
    return df.rename(columns=mapping), list(mapping.values())


GEO_POOLING_NOTE = (
    "Geos share each channel's adstock and saturation shape; each geo's coefficient is "
    "partially pooled around the channel's (log scale, non-centred, geo sd prior "
    "HalfNormal({sd})); spend and outcome are scaled by each geo's own maximum over the "
    "fitted weeks.")


def _pooled(mmm) -> bool:
    return "saturation_beta_raw_sigma" in mmm.idata.posterior


def plan_options(mmm) -> dict | None:
    """What a fit from a config started from, for the export's notes: its
    curves, ``geo_pooling`` and ``effect_prior``, as the config writes them.
    None for a model from someone's own code, which doesn't say."""
    plan = json.loads(mmm.idata.attrs.get(ATTR_PLAN) or "null")
    if not isinstance(plan, dict):
        return None

    def name(curve, known: dict) -> str:
        kind = type(curve).__name__
        return {v: k for k, v in known.items()}.get(kind, kind)
    return {"adstock": name(mmm.adstock, ADSTOCKS), "saturation": name(mmm.saturation, SATURATIONS),
            "geo_pooling": _pooled(mmm), "effect_prior": plan.get("effect_prior", "default")}


def _pooling_sd(mmm) -> str:
    try:
        return f'{float(mmm.saturation.function_priors["beta"].parameters["sigma"].parameters["sigma"]):g}'
    except Exception:  # pragma: no cover - a prior written differently
        return "see the fit config"


CONTROL_PRIOR_SD = 0.2     # national coefficient on standardised controls (plan point 3)


def control_scaling(frame, controls: list[str]) -> dict:
    """Pooled mean and sd of each control over the rows the fit sees (all
    geos together, as hb does). Held-out rows are scaled with these."""
    out = {}
    for c in controls:
        x = frame[c].astype(float)
        sd = float(x.std(ddof=0))
        out[c] = [float(x.mean()), sd if sd > 0 else 1.0]
    return out


def apply_control_scaling(frame, scaling: Mapping):
    frame = frame.copy()
    for c, (m, s) in scaling.items():
        frame[c] = (frame[c].astype(float) - m) / s
    return frame


def config_weeks(config: dict) -> dict:
    """The region-weeks a config takes out of the fit, by the reason it gives,
    under the names hb's export records them with."""
    from .hb_export import _geo_weeks

    return {"excluded_geo_weeks": [list(w) for w in _geo_weeks(config, "exclude_geo_weeks")],
            "event_geo_weeks": [list(w) for w in _geo_weeks(config, "event_geo_weeks")]}


def _indicator(geo: str, day: str) -> str:
    return f"anomaly_{geo}_{day.replace('-', '')}"


def own_weeks(mmm) -> dict | None:
    """The region-weeks a model's fit took out (``config_weeks``), or None
    when it doesn't say."""
    plan = json.loads(mmm.idata.attrs.get(ATTR_PLAN) or "null")
    if not isinstance(plan, dict) or "excluded_geo_weeks" not in plan and plan.get("anomaly_controls"):
        return None
    return {**config_weeks({}), **{k: v for k, v in plan.items() if k in ("excluded_geo_weeks", "event_geo_weeks")}}


def recall_weeks(mmm, config: dict) -> None:
    """Give a model saved before 0.12.4 the region-weeks its fit took out. It
    kept only the names of their indicators, which don't tell the two kinds
    apart, so the config's lists count when they give exactly those names.
    The saved file isn't touched."""
    plan = json.loads(mmm.idata.attrs.get(ATTR_PLAN) or "null")
    if own_weeks(mmm) is not None or not isinstance(plan, dict):
        return
    try:
        weeks = config_weeks(config)
    except UserValueError:                 # lists changed since: no fit takes them
        return
    if sorted(_indicator(g, d) for listed in weeks.values() for g, d in listed) == sorted(plan["anomaly_controls"]):
        mmm.idata.attrs[ATTR_PLAN] = json.dumps({**plan, **weeks})


def unnamed_weeks(mmm, info: dict | None) -> str:
    """The line for an export (its model_info) that can't say which weeks its
    model left out: a model saved before 0.12.4, no config that names them
    (``recall_weeks``) and no earlier export of the same fit that does. ""
    otherwise."""
    plan = json.loads(mmm.idata.attrs.get(ATTR_PLAN) or "null")
    kept = ((info or {}).get("notes") or {}).get("plan_options") or {}
    if own_weeks(mmm) is not None or not isinstance(plan, dict) or "excluded_geo_weeks" in kept:
        return ""
    return ("Note: the export doesn't say which weeks this model left out (exclude_geo_weeks, event_geo_weeks), "
            "because it was saved before 0.12.4. To add them, export again with --config and the config it was "
            "fitted with, unchanged.")


def add_geo_week_indicators(frame, config: dict) -> tuple:
    """One 0/1 control per excluded or event geo-week (plan point 1):
    PyMC-Marketing can't mask its likelihood, so an excluded geo-week gets
    its own intercept, which takes it out of the fit just as well."""
    geo, date = config.get("geo_column"), config.get("date_column", "date")
    weeks = [w for listed in config_weeks(config).values() for w in listed]
    if weeks and not geo:
        raise UserValueError(
            what="exclude_geo_weeks / event_geo_weeks are set, but the config has no geo_column.",
            why="each entry names a geo, so the data must have a geo column.",
            next_step="set geo_column to the data's geo column, or remove those entries.")
    frame, names = frame.copy(), []
    days = frame[date].dt.strftime("%Y-%m-%d") if weeks else None
    for g, d in weeks:
        hit = (frame[geo].astype(str) == g) & (days == d)
        if hit.sum() != 1:
            raise UserValueError(
                what=f"geo-week {g} {d} matches {int(hit.sum())} rows, not 1.",
                why="each excluded or event geo-week must be exactly one row of the data.",
                next_step=(f"check the geo name {g!r} and the date {d} against the data "
                           "(a date is the week's date as the data writes it), and that the "
                           "data has no duplicate rows."))
        name = _indicator(g, d)
        frame[name] = hit.astype(float)
        names.append(name)
    return frame, names


def _panel(frame, config: dict, channels: list[str]):
    """(spend C,G,T; target G,T; geos; dates) from a fit frame."""
    import numpy as np

    geo, date = config.get("geo_column"), config.get("date_column", "date")
    target = config.get("target_column", "y")
    f = frame.assign(_g=frame[geo].astype(str) if geo else "all")
    geos, dates = sorted(f["_g"].unique()), sorted(f[date].unique())
    wide = {c: f.pivot(index="_g", columns=date, values=c).reindex(index=geos, columns=dates)
            for c in [*channels, target]}
    spend = np.stack([wide[c].to_numpy(float) for c in channels])
    return spend, wide[target].to_numpy(float), geos, dates


def _build(config: dict, channels: list[str], frame=None):
    require_extra("pymc", "rapid-mmm-fit-pymc")
    from pymc_extras.prior import Prior
    from pymc_marketing import mmm as pmm

    from .priors import PYMC_ALPHA_DEFAULT, ROI_PRIOR, adstock_prior, effect_prior_kind

    spec = dict(config.get("model_spec", {}))
    effect = effect_prior_kind(spec)
    spec.pop("effect_prior", None)
    ad_prior = spec.pop("adstock_prior", None)
    # Prior sensitivity refits (0.12.1 item 3) loosen one of these two.
    roi_sigma, lam_prior = prior_spreads(spec)
    spec.pop("roi_prior_sigma", None), spec.pop("lam_prior", None)
    scaling = spec.pop("control_scaling", None)
    if scaling not in (None, "standardise"):
        raise UserValueError(
            what=f"model_spec.control_scaling must be 'standardise', got {scaling!r}.",
            why="standardising is the only control scaling built.",
            next_step="set it to 'standardise', or leave it out to use the controls as they are.")
    model_config = {}
    ls = spec.pop("intercept_lengthscale", None)
    if ls is not None:
        # R23 c2: the time-varying intercept's HSGP lengthscale prior, in weeks
        # (the time index steps one week per date), set to move on hb's and
        # Meridian's knot spacing rather than PyMC-Marketing's default
        # InverseGamma(mu 5, sigma 10), 90% about 1-14 weeks.
        if not spec.get("time_varying_intercept"):
            raise UserValueError(
                what="model_spec.intercept_lengthscale needs time_varying_intercept: true.",
                why="the lengthscale is a setting of the time-varying intercept.",
                next_step=("set model_spec.time_varying_intercept to true, or remove "
                           "intercept_lengthscale."))
        from pymc_marketing.hsgp_kwargs import HSGPKwargs
        mu, sd = float(ls.get("mu", 0)), float(ls.get("sigma", 0))
        if mu <= 0 or sd <= 0:
            raise UserValueError(
                what=(f"model_spec.intercept_lengthscale needs mu and sigma > 0 (weeks); "
                      f"got mu {mu:g}, sigma {sd:g}."),
                why="they are the lengthscale prior's centre and spread, in weeks.",
                next_step='give both in weeks, e.g. {"mu": 13, "sigma": 3}.')
        model_config["intercept_tvp_config"] = HSGPKwargs(ls_mu=mu, ls_sigma=sd)
    if scaling and config.get("control_columns"):
        model_config["gamma_control"] = Prior("Normal", mu=0, sigma=CONTROL_PRIOR_SD,
                                              dims=("control",))
    ip = spec.pop("intercept_prior", None)
    if ip is not None:
        # Plan point 3: Normal(mu, sigma) per geo on per-geo max-scaled revenue
        # (a geo's mean is 0.58-0.67 of its maximum on business D), in place of
        # PyMC-Marketing's Normal(0, 2), which allowed negative intercepts. With
        # time_varying_intercept it is the prior on intercept_baseline.
        if spec.get("geo_pooling") is None:
            raise UserValueError(
                what="model_spec.intercept_prior needs geo_pooling (per-geo target scaling).",
                why="the prior is per geo on revenue scaled by each geo's own maximum.",
                next_step="set model_spec.geo_pooling, or remove intercept_prior.")
        mu, sd = float(ip.get("mu", 0)), float(ip.get("sigma", 0))
        if sd <= 0:
            raise UserValueError(
                what=f"model_spec.intercept_prior needs sigma > 0, got {sd:g}.",
                why="sigma is the Normal prior's spread.",
                next_step='give a positive sigma, e.g. {"mu": 0.5, "sigma": 0.5}.')
        model_config["intercept"] = Prior("Normal", mu=mu, sigma=sd, dims=config.get("geo_column"))
    adstock = ADSTOCKS.get(spec.pop("adstock", "geometric"))
    saturation = SATURATIONS.get(spec.pop("saturation", "logistic"))
    if adstock is None or saturation is None:
        raise UserValueError(
            what=(f"model_spec.adstock {config.get('model_spec', {}).get('adstock', 'geometric')!r} "
                  f"or saturation {config.get('model_spec', {}).get('saturation', 'logistic')!r} "
                  "isn't known."),
            why="only the built adstock and saturation functions can be used.",
            next_step=(f"model_spec.adstock must be one of {sorted(ADSTOCKS)} and "
                       f"saturation one of {sorted(SATURATIONS)}."))
    l_max = int(spec.pop("l_max", 8))
    geo = config.get("geo_column")
    pooling = spec.pop("geo_pooling", None)
    extra = {}
    sat_cls, ad_cls = getattr(pmm, saturation), getattr(pmm, adstock)
    alpha = None
    if ad_prior:
        if adstock != "GeometricAdstock":
            raise UserValueError(
                what=f"model_spec.adstock_prior needs geometric adstock; the model uses {adstock}.",
                why="the adstock prior is a Beta prior on geometric adstock's decay.",
                next_step="set model_spec.adstock to 'geometric', or remove adstock_prior.")
        a, b = adstock_prior(ad_prior, channels, PYMC_ALPHA_DEFAULT)
        alpha = Prior("Beta", alpha=a, beta=b, dims="channel")
    if effect == "roi" and (pooling is None or frame is None):
        raise UserValueError(
            what="model_spec.effect_prior roi needs geo_pooling and the fit frame.",
            why="the ROI prior is set per channel and pooled across geos, from the data's spend.",
            next_step="set model_spec.geo_pooling, or remove effect_prior.")
    if pooling is not None:                 # with a region, on national data too: one_region
        extra["scaling"], priors = geo_pooling_priors(pooling, geo, sat_cls, ad_cls)
        if alpha is not None:
            priors["adstock"]["alpha"] = alpha
        if effect == "roi":
            priors["saturation"]["beta"] = roi_beta_prior(frame, config, channels, geo,
                                                          float(pooling.get("sd", 0.2)), roi_sigma)
        if lam_prior is not None:
            if saturation != "LogisticSaturation":
                raise UserValueError(
                    what=f"model_spec.lam_prior needs logistic saturation; the model uses {saturation}.",
                    why="lam is the logistic curve's steepness.",
                    next_step="set model_spec.saturation to 'logistic', or remove lam_prior.")
            priors["saturation"]["lam"] = Prior("Gamma", alpha=lam_prior[0], beta=lam_prior[1],
                                                dims="channel")
        sat, ad = sat_cls(priors=priors["saturation"]), ad_cls(l_max=l_max, priors=priors["adstock"])
    elif lam_prior is not None or roi_sigma != ROI_PRIOR[1]:
        raise UserValueError(
            what="model_spec.lam_prior and roi_prior_sigma need geo_pooling.",
            why="they set the geo-pooled model's saturation and ROI priors.",
            next_step="set model_spec.geo_pooling, or remove them.")
    else:
        sat = sat_cls()
        ad = ad_cls(l_max=l_max, priors={"alpha": alpha}) if alpha is not None else ad_cls(l_max=l_max)
    if model_config:
        extra["model_config"] = model_config
    return pmm.MMM(
        date_column=config.get("date_column", "date"),
        channel_columns=channels,
        target_column=config.get("target_column", "y"),
        control_columns=config.get("control_columns") or None,
        adstock=ad,
        saturation=sat,
        dims=(geo,) if geo else None,
        **extra,
        **spec,
    )


def prior_spreads(spec: dict) -> tuple[float, list[float] | None]:
    """model_spec's ROI prior sigma (default 0.9) and lam's Gamma(shape,
    rate) (None: PyMC-Marketing's default Gamma(3, 1)), checked."""
    from .priors import ROI_PRIOR

    sigma = spec.get("roi_prior_sigma", ROI_PRIOR[1])
    if isinstance(sigma, bool) or not isinstance(sigma, (int, float)) or not math.isfinite(sigma) \
            or sigma <= 0:
        raise UserValueError(
            what=f"model_spec.roi_prior_sigma must be a positive number; got {sigma!r}.",
            why="it is the log-scale spread of the ROI prior, which must be positive.",
            next_step=f"set it to a positive number (the default is {ROI_PRIOR[1]}), or remove it.")
    lam = spec.get("lam_prior")
    if lam is not None and not (isinstance(lam, (list, tuple)) and len(lam) == 2
                                and all(isinstance(v, (int, float)) and not isinstance(v, bool)
                                        and math.isfinite(v) and v > 0 for v in lam)):
        raise UserValueError(
            what=f"model_spec.lam_prior must be [shape, rate] with both positive; got {lam!r}.",
            why="lam's prior is a Gamma(shape, rate), whose two values must be positive.",
            next_step="set it to two positive numbers, e.g. [3, 1] (PyMC-Marketing's default), "
                      "or remove it.")
    return float(sigma), ([float(lam[0]), float(lam[1])] if lam is not None else None)


def roi_beta_prior(frame, config: dict, channels: list[str], geo: str, pooling_sd: float,
                   roi_sigma: float | None = None):
    """log beta[geo, channel] ~ Normal(mu[channel], sd[channel]) with
    mu[channel] ~ Normal(priors.pymc_effect_prior_mu, ROI sigma): the channel's
    national ROI at its median on-air spend about LogNormal(0.2, 0.9)
    (plan point 3). Replaces mu ~ Normal(0, 1). ``roi_sigma`` widens it, the
    centre kept (a prior sensitivity refit)."""
    from pymc_extras.prior import Prior

    from .priors import ROI_PRIOR, pymc_effect_prior_mu, pymc_reference

    spend, target, _, _ = _panel(frame, config, channels)
    import numpy as np
    mu = pymc_effect_prior_mu(pymc_reference(spend, target, None, np.ones(target.shape[1], bool)))
    sigma = ROI_PRIOR[1] if roi_sigma is None else roi_sigma
    return Prior("Normal", mu=Prior("Normal", mu=mu, sigma=sigma, dims="channel"),
                 sigma=Prior("HalfNormal", sigma=pooling_sd, dims="channel"),
                 dims=(geo, "channel"), centered=False, transform="exp")


def config_gives_priors(config: Mapping) -> bool:
    """Whether ``pymc_prior_check_for`` can rebuild the model's priors from
    its config: geo-pooled, with geometric adstock and logistic saturation.
    Any other model is checked from its export (``check_from_export``)."""
    spec = config.get("model_spec") or {}
    return (spec.get("geo_pooling") is not None and spec.get("adstock", "geometric") == "geometric"
            and spec.get("saturation", "logistic") == "logistic")


def pymc_prior_check_for(frame, config: dict, channels: list[str], n: int = 1000) -> dict:
    """The prior predictive check for a geo-pooled PyMC-Marketing config on
    the rows it will fit (plan gate 3, R23 c3)."""
    import numpy as np

    from .priors import (PYMC_ALPHA_DEFAULT, adstock_prior, effect_prior_kind,
                         pymc_effect_prior_mu, pymc_prior_check, pymc_reference)

    spec = config.get("model_spec") or {}
    pooling = spec.get("geo_pooling")
    if not config_gives_priors(config):
        raise UserValueError(
            what="prior_gate can't check this model_spec before the fit.",
            why=("before a fit, the prior check covers geo-pooled geometric/logistic PyMC-Marketing models "
                 "only. Any other model is checked after its fit, from its own prior draws."),
            next_step=("turn prior_gate off and read prior_check.json beside the export, or set "
                       "model_spec.geo_pooling with geometric adstock and logistic saturation."))
    spend, target, _, _ = _panel(frame, config, channels)
    train = np.ones(target.shape[1], bool)
    roi_sigma, lam = prior_spreads(spec)
    if effect_prior_kind(spec) == "roi":
        mu, mu_sd = pymc_effect_prior_mu(pymc_reference(spend, target, None, train)), roi_sigma
    else:
        mu, mu_sd = [0.0] * len(channels), 1.0          # geo_pooling_priors' Normal(0, 1)
    ab = adstock_prior(spec.get("adstock_prior"), channels, PYMC_ALPHA_DEFAULT)
    seed = (config.get("sampling") or {}).get("seed", 0)
    return pymc_prior_check(spend, target, train, channels, mu=mu, mu_sd=mu_sd,
                            lam_prior=tuple(lam) if lam else None, target_sigma=roi_sigma,
                            adstock_ab=ab, l_max=int(spec.get("l_max", 8)),
                            pooling_sd=float(pooling.get("sd", 0.2)), n=n,
                            seed=int(seed) if isinstance(seed, (int, float, str)) else 0)     # none, or one per chain


def prior_model(frame, config: dict, channels: list[str]):
    """The config's model built on ``frame`` as ``fit`` builds it (controls
    standardised on these rows, indicator controls for excluded and event
    geo-weeks), without its lift tests: the priors alone."""
    target = config.get("target_column", "y")
    frame, names = add_geo_week_indicators(frame, config)
    controls = list(config.get("control_columns") or [])
    config = {**config, "control_columns": controls + [n for n in names if n not in controls]}
    if (config.get("model_spec") or {}).get("control_scaling") and config["control_columns"]:
        frame = apply_control_scaling(frame, control_scaling(frame, config["control_columns"]))
    mmm = _build(config, channels, frame)
    mmm.build_model(frame.drop(columns=[target]), frame[target])
    return mmm


def simulate_sales(mmm, frame, config: dict, channels: list[str], n_draws: int, seed: int) -> tuple:
    """(simulated sales, observed sales, geos): the first as (draws, geos,
    weeks) from the model's priors, its own weekly noise included, both in
    the outcome's units and with geos and weeks in the same order."""
    import pandas as pd
    import pymc as pm

    _, observed, geos, dates = _panel(frame, config, channels)
    with mmm.model:
        y = pm.sample_prior_predictive(draws=n_draws, var_names=["y"],
                                       random_seed=seed).prior_predictive["y"]
    y = y * mmm.get_scales_as_xarray()["target_scale"]
    geo = config.get("geo_column")
    if geo:
        y = y.assign_coords({geo: [str(g) for g in y[geo].values]}).sel({geo: geos})
    else:
        y = y.expand_dims("_g")
    y = y.assign_coords(date=pd.to_datetime(y["date"].values)).sel(date=pd.to_datetime(dates))
    return (y.isel(chain=0).transpose("draw", geo or "_g", "date").values, observed, geos)


def prior_sales(frame, config: dict, channels: list[str]) -> dict:
    """prior_check.json's trial block (0.12.2, priors.SALES_KEY) on the rows
    the exported fit sees. Recorded only: a simulation that can't run is
    "not assessed" with its reason and never stops the export."""
    import numpy as np

    from .hb_export import _geo_weeks
    from .priors import SALES_DRAWS, SALES_SEED, sales_check, sales_not_assessed

    try:
        sims, observed, geos = simulate_sales(prior_model(frame, config, channels), frame, config,
                                              channels, SALES_DRAWS, SALES_SEED)
        dates = [str(d)[:10] for d in _panel(frame, config, channels)[3]]
        keep = np.ones(observed.shape, bool)
        for g, d in _geo_weeks(config, "exclude_geo_weeks"):
            keep[geos.index(g), dates.index(d)] = False
        return sales_check(sims, observed, keep) | {"seed": SALES_SEED}
    except Exception as e:
        return sales_not_assessed(f"simulating sales failed ({type(e).__name__}: {e})")


def _rows(config: dict, mmm=None) -> tuple:
    """(rows, channels) to work a config's priors out on: its data file's, or
    those a model was fitted on, which PyMC-Marketing keeps with it. The file
    can have changed since the fit. Before 0.12.4 the reader let in a blank
    cell and a region without a row for some week. PyMC-Marketing keeps those
    blank and fits them as 0."""
    if mmm is None:
        return _read_frame(config)
    rows, channels, date = _fit_frame(mmm), list(mmm.channel_columns), config.get("date_column", "date")
    if date != mmm.date_column:                # renamed since the fit, or the file has another one
        rows = rows.drop(columns=date, errors="ignore").rename(columns={mmm.date_column: date})
    return rows.fillna(dict.fromkeys([*channels, mmm.target_column], 0.0)), channels


def _own_seed(mmm, given: int | None) -> int | None:
    """The seed a model was fitted with, which it records from 0.9, else
    ``given``, the config's."""
    return (json.loads(mmm.idata.attrs.get(ATTR_SAMPLER) or "null") or {}).get("seed", given)


def prior_check_report(config: dict, mmm=None) -> dict | None:
    """The check worked out from the config, for a model whose priors it
    gives (``config_gives_priors``), on ``_rows`` and with the model's own
    seed: near a limit, another one can turn the answer."""
    df, channels = _rows(config, mmm)
    require_extra("pymc", "rapid-mmm-export-pymc")
    if mmm is not None:
        sampling = config.get("sampling") or {}
        config = {**config, "sampling": {**sampling, "seed": _own_seed(mmm, sampling.get("seed", 0))}}
    return _or_say_why(lambda: pymc_prior_check_for(df, config, channels))


def _beside_recommended(report: dict | None, config: dict, mmm=None) -> dict | None:
    """``priors.beside_recommended`` for a model of this config, if it has the
    curves that those settings are for: PyMC-Marketing's own spreads around them."""
    from .priors import PYMC_LAM_PRIOR, RECOMMENDED, ROI_PRIOR, beside_recommended

    spec = config.get("model_spec") or {}
    kept = {k: v for k, v in spec.items() if k not in ("roi_prior_sigma", "lam_prior")}
    config = {**config, "model_spec": {**kept, **RECOMMENDED["pymc"]}}
    if not report or not config_gives_priors(config):
        return report
    sigma, lam = prior_spreads(spec)
    own_spreads = (sigma, *(lam or PYMC_LAM_PRIOR)) != (ROI_PRIOR[1], *PYMC_LAM_PRIOR)
    return beside_recommended(report, lambda: prior_check_report(config, mmm), own_spreads)


def check_from_export(out, more: str = "") -> dict | None:
    """The check worked out from the prior draws of the export in ``out``
    (``priors.draws_prior_check``), for any other model: one that doesn't
    pool, or has another adstock or saturation. None, saying why, without usable draws or
    when the channels' returns don't add up to what media brings; ``more``
    ends that line."""
    from .priors import draws_prior_check

    info = read_info(out) or {}
    prior = info.get("prior_roi") or {}
    with open(Path(out) / "channel_summary.csv", encoding="utf-8", newline="") as f:
        spend = {r["channel"]: float(r["spend"]) for r in csv.DictReader(f)}

    def report():
        if prior.get("link", "identity") != "identity":
            raise UserValueError(
                what=f"this model has a {prior['link']} link.",
                why="Its channels' effects multiply, so their returns don't add up to what media brings.",
                next_step="grade it without this check.")
        return draws_prior_check(prior.get("channels") or {}, spend, float(info.get("total_outcome") or 0),
                                 "pymc", info.get("period") or "")
    return _or_say_why(report, more)


def _or_say_why(report, more: str = "") -> dict | None:
    try:
        return report()
    except UserValueError as e:
        print(f"Note: prior_check.json not written: {e.what} {e.why}{more}")
        return None


def write_prior_check(config: dict, out, mmm=None) -> Path | None:
    """The prior predictive check beside the export (prior_check.json), so
    grading runs priors-imply-absurd-media-share (0.12.1): the fit gate's
    own calculation on the config's data and priors, or for a model whose
    priors the config doesn't give, the export's own prior draws (0.12.4).
    No posterior is read and nothing is refitted. When neither works it
    writes nothing and says why; grading then lists the check as not
    assessed."""
    report = prior_check_report(config, mmm) if config_gives_priors(config) else check_from_export(out)
    return _save_prior_check(_beside_recommended(report, config, mmm), out)


def _has_share(check: str) -> bool:
    """Whether a prior_check.json gives media's share. A pooled fit before
    0.12.4 on data with a blank left NaN there, which a grade reads as a pass."""
    ci = ((json.loads(check).get("gate") or {}).get("media_share") or {}).get("ci") or [math.nan]
    return all(map(math.isfinite, ci))


def _config_kind(mmm) -> bool:
    """Whether a saved model is of the kind ``config_gives_priors`` covers,
    read from the model itself."""
    return (_pooled(mmm) and type(mmm.adstock).__name__ == "GeometricAdstock"
            and type(mmm.saturation).__name__ == "LogisticSaturation")


def _alike(a, b) -> bool:
    """Equal, with numbers to about six digits: the centres of a return-based
    prior come from the data, and another computer can round them differently."""
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(_alike(a[k], b[k]) for k in a)
    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        return len(a) == len(b) and all(map(_alike, a, b))
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return math.isclose(a, b, rel_tol=1e-6, abs_tol=1e-9)
    return a == b


def _is_its_config(mmm, config: dict) -> bool:
    """Whether the config, on the model's own data, gives the outcome,
    channels, curves and priors that the saved model has. PyMC-Marketing
    keeps them with the model, whoever built it. A config changed since the
    fit describes another model, and so would a check worked out from it."""
    if (config.get("target_column", "y") != mmm.target_column
            or set(config["channel_columns"].values()) != set(mmm.channel_columns)):
        return False
    rows, channels = _rows(config, mmm)
    config, rows = one_region(config, rows)
    try:
        given = _build(config, channels, rows)
    except Exception:                      # it gives no model at all
        return False
    return all(type(a) is type(b) and _alike(a.to_dict(), b.to_dict())
               for a, b in ((mmm.adstock, given.adstock), (mmm.saturation, given.saturation)))


def _save_prior_check(report: dict | None, out) -> Path | None:
    if report is None:
        return None
    path = Path(out) / "prior_check.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    write_text(path, json.dumps(report, indent=1) + "\n")
    return path


def pymc_prior_gate(frame, config: dict, channels: list[str]) -> dict:
    """Run the check; a failure stops the fit before any sampling."""
    from .priors import enforce

    report = pymc_prior_check_for(frame, config, channels)
    if config.get("prior_check_out"):
        write_text(config["prior_check_out"], json.dumps(report, indent=1) + "\n")
    enforce(report)
    return report


def geo_pooling_priors(pooling: dict, geo: str, sat_cls, ad_cls):
    """Scaling and priors for a geo model whose geos share each channel's
    curve shape and whose coefficients are partially pooled, as in hb and
    Meridian:

    - spend and outcome are scaled by each geo's own maximum over the weeks
      the fit sees (PyMC-Marketing's DataDerivedScaling reduced over dates
      only), so a geo's coefficient measures effectiveness, not its size;
    - adstock and saturation shape: one per channel (PyMC-Marketing's
      default priors, given dims "channel");
    - the coefficient: log beta[geo, channel] ~ Normal(mu[channel],
      sd[channel]), non-centred, with mu ~ Normal(0, 1) and sd ~
      HalfNormal(``pooling["sd"]``, default 0.2).

    PyMC-Marketing's own default fits every geo's parameters separately.
    """
    from pymc_extras.prior import Prior
    from pymc_marketing.mmm.scaling import DataDerivedScaling, Scaling

    sd = float(pooling.get("sd", 0.2))
    if sd <= 0:
        raise UserValueError(
            what=f"model_spec.geo_pooling.sd must be positive, got {sd:g}.",
            why="it is the spread of the geos' coefficients around each channel's (log scale).",
            next_step="give a positive sd, or leave it out for the default 0.2.")
    scaling = Scaling(target=DataDerivedScaling(method="max", dims=()),
                      channel=DataDerivedScaling(method="max", dims=()))

    def per_channel(priors: dict) -> dict:
        out = {}
        for k, v in priors.items():
            d = v.to_dict()
            d["dims"] = ["channel"]
            out[k] = Prior.from_dict(d)
        return out
    sat = per_channel(sat_cls().default_priors)
    sat["beta"] = Prior("Normal", mu=Prior("Normal", mu=0.0, sigma=1.0, dims="channel"),
                        sigma=Prior("HalfNormal", sigma=sd, dims="channel"),
                        dims=(geo, "channel"), centered=False, transform="exp")
    return scaling, {"saturation": sat, "adstock": per_channel(ad_cls(l_max=1).default_priors)}


def _lift_frame(tests: list[dict], config: dict, channels: list[str]):
    import pandas as pd

    geo = config.get("geo_column")
    unknown = sorted({t["channel"] for t in tests} - set(channels))
    if unknown:
        raise UserValueError(
            what=f"calibration names channel(s) not in the data: {', '.join(unknown)}.",
            why="a lift test calibrates one of the model's channels.",
            next_step=f"use the model's channel names. Channels are: {', '.join(channels)}.")
    rows = []
    for t in tests:
        row = {k: t[k] for k in ("channel", "x", "delta_x", "delta_y", "sigma")}
        if geo:
            if "geo" not in t:
                raise UserValueError(
                    what=f"calibration for {t['channel']} needs a geo.",
                    why=f"the model has a {geo} dimension, so each lift test belongs to one geo.",
                    next_step=f"add \"geo\" to the calibration entry for {t['channel']}.")
            row[geo] = t["geo"]
        rows.append(row)
    return pd.DataFrame(rows)


def parse_roas_calibration(tests: list | None, channels: list[str],
                           geo_column: str | None) -> list[dict]:
    """The fit config's ``roas_calibration`` list: ``channel``, ``roas`` (the
    channel's average return per unit of spend over the fit period, as a
    go-dark test measures it), ``sigma`` (its standard error) and, for a
    geo model, ``geo``. Used with ``add_cost_per_target_calibration``
    (``target_per_cost=True``, a Normal likelihood: right for a ROAS read
    off a lift test, whose error is additive)."""
    if not tests:
        return []
    if not isinstance(tests, list):
        raise UserValueError(
            what="roas_calibration must be a list.",
            why=f"the config's roas_calibration is a {type(tests).__name__}.",
            next_step='write it as [{"channel": ..., "roas": ..., "sigma": ...}].')
    out = []
    for i, t in enumerate(tests):
        where = f"roas_calibration[{i}]"
        for k in ("channel", "roas", "sigma"):
            if k not in t:
                raise UserValueError(
                    what=f"{where} is missing {k}.",
                    why="each entry needs channel, roas and sigma.",
                    next_step=f"add {k} to {where} in the fit config.")
        if t["channel"] not in channels:
            raise UserValueError(
                what=f"{where}.channel {t['channel']!r} isn't one of the model's channels.",
                why="a ROAS calibration applies to one of the model's channels.",
                next_step=f"use one of {', '.join(channels)}.")
        if float(t["sigma"]) <= 0:
            raise UserValueError(
                what=f"{where}.sigma must be positive, got {t['sigma']}.",
                why="sigma is the ROAS's standard error.",
                next_step="give the readout's standard error, above 0.")
        if geo_column and not t.get("geo"):
            raise UserValueError(
                what=f"{where} needs a geo.",
                why=f"the model has a {geo_column} dimension, so each entry belongs to one geo.",
                next_step=f"add \"geo\" to {where}.")
        out.append({k: t[k] for k in ("channel", "roas", "sigma", "geo", "experiment",
                                      "revision", "start_date", "end_date") if k in t})
    return out


def _roas_frame(tests: list[dict], config: dict):
    import pandas as pd

    geo = config.get("geo_column")
    rows = []
    for t in tests:
        row = {"channel": t["channel"], "roas": float(t["roas"]), "sigma": float(t["sigma"])}
        if geo:
            row[geo] = str(t["geo"])        # the data's regions are text, a config may write 10
        rows.append(row)
    return pd.DataFrame(rows)


def roas_record(tests: list[dict]) -> dict:
    by_channel: dict[str, list[dict]] = defaultdict(list)
    for t in tests:
        by_channel[t["channel"]].append({k: v for k, v in t.items() if k != "channel"})
    return {"method": "ROAS calibrated with PyMC-Marketing's add_cost_per_target_calibration "
                      "(target_per_cost=True, Normal likelihood on mean contribution / mean "
                      "spend over the fit period)", "channels": dict(by_channel)}


def _sample(mmm, X, y, config: dict):
    import time

    from .speed import resolve_nuts_sampler
    s = dict(config.get("sampling", {}))
    seed = s.pop("seed", 0)
    s.setdefault("progressbar", False)
    s.setdefault("target_accept", DEFAULT_TARGET_ACCEPT)
    nuts, note = resolve_nuts_sampler(s.pop("nuts_sampler", "pymc"), s.get("chains"))
    if nuts != "pymc":
        s["nuts_sampler"] = nuts
    t0 = time.perf_counter()
    out = mmm.fit(X, y, random_seed=seed, **s)
    mmm.idata.attrs[ATTR_SAMPLER] = json.dumps(
        {"sampler": nuts, "note": note, "sampling_seconds": round(time.perf_counter() - t0, 1),
         "seed": seed})
    return out


def fit(config: dict):
    """Fit a PyMC-Marketing MMM from a CSV, as described by a JSON config.

    With a ``holdout``, the model is fitted twice: once without the held-out
    final weeks, to measure how well it predicts them, and once on all
    weeks, which is the model exported (so its ROI covers the same period
    as a Meridian fit of the same data). Returns the fitted model; the
    holdout result and lift tests are stored in its ``idata.attrs``, so
    they survive mmm.save().
    """
    df, channels = _read_frame(config)
    require_extra("pymc", "rapid-mmm-fit-pymc")
    regions.check_config(config, config["csv_path"],
                         df[config["geo_column"]].unique() if config.get("geo_column") in df.columns else [])
    # Anomaly indicators (plan point 1) become controls, built in memory.
    df, names = add_geo_week_indicators(df, config)
    if names:
        config = {**config, "control_columns": list(config.get("control_columns") or []) + names}
    standardise = bool((config.get("model_spec") or {}).get("control_scaling")
                       and config.get("control_columns"))
    date, target = config.get("date_column", "date"), config.get("target_column", "y")
    holdout = parse_pymc_holdout(config.get("holdout"))
    tests, notes = parse_pymc_calibration(config.get("calibration"))
    for n in notes:
        warnings.warn(user_message(
            what=n,
            why=("PyMC-Marketing calibrates on a test's lift (delta_y) and its error for the "
                 "test's spend change, so an ROI has to be converted first."),
            next_step=("give the calibration entry the test's own delta_y and sigma if the "
                       "readout has them; otherwise check the ROI was measured on this spend "
                       "change.")), stacklevel=2)
    lift = _lift_frame(tests, config, channels) if tests else None
    experiments = parse_experiment_calibration(config.get("experiment_calibration"), channels)
    allow_overlap = flag(config, "experiment_holdout_overlap")
    link = (config.get("model_spec") or {}).get("link", "identity")
    if experiments and link != "identity":
        raise UserValueError(
            what=f"experiment_calibration needs the identity link (model_spec.link is {link!r}).",
            why="the experiment's prediction adds channel contributions in outcome units.",
            next_step=('set model_spec.link to "identity" (or leave it out), or calibrate '
                       "without experiment_calibration."))
    roas_tests = parse_roas_calibration(config.get("roas_calibration"), channels,
                                        config.get("geo_column"))
    roas = _roas_frame(roas_tests, config) if roas_tests else None
    geo = config.get("geo_column")              # the file's own, which every check and record below names
    config, df, lift, roas = one_region(config, df, lift, roas)
    dims = (config["geo_column"],) if config.get("geo_column") else ()

    if config.get("prior_gate"):
        gate = pymc_prior_gate(df, config, channels)
        warnings.warn(user_message(
            what=f"prior check: media share 90% {gate['gate']['media_share']['ci']}",
            why=("the config sets prior_gate, so the prior predictive check ran before "
                 "sampling, and it passed."),
            next_step=("nothing to do; set prior_check_out in the config to keep the full "
                       "report.")), stacklevel=2)

    def scaled(frame, scaling):
        return apply_control_scaling(frame, scaling) if scaling else frame

    all_days = sorted(df[date].dt.strftime("%Y-%m-%d").unique())
    check_experiments(experiments, df, date, geo)
    in_holdout = experiments_in_holdout(
        experiments, all_days, holdout["dates"][0][0] if holdout else None, allow_overlap)

    def fitted(frame, exp_tests):
        # Controls are standardised with the rows this fit sees (plan point 3);
        # held-out rows use the same numbers, so nothing leaks.
        scaling = control_scaling(frame, config["control_columns"]) if standardise else None
        frame = scaled(frame, scaling)
        m = _build(config, channels, frame)
        X, y = frame.drop(columns=[target]), frame[target]
        m.build_model(X, y)
        if geo:                             # before any sampling
            regions.check_fitted(m.model.coords[geo], config["csv_path"], geo)
        if lift is not None:
            m.add_lift_test_measurements(lift)
        if exp_tests:
            add_experiment_likelihoods(m, exp_tests)
        if roas is not None:
            m.add_cost_per_target_calibration(X, roas, target_column="roas",
                                              target_per_cost=True)
        _sample(m, X, y, config)
        m.idata.attrs[ATTR_PLAN] = json.dumps({
            "control_scaling": scaling, "anomaly_controls": names, **config_weeks(config),
            "effect_prior": (config.get("model_spec") or {}).get("effect_prior", "default"),
            "adstock_prior": (config.get("model_spec") or {}).get("adstock_prior")})
        m._rapid_scaling = scaling
        return m

    hold = None
    if holdout:
        start, end = holdout["dates"][0]
        days = df[date].dt.strftime("%Y-%m-%d")
        if end < days.max():
            raise UserValueError(
                what=f"holdout {start} to {end} ends before the last week of data ({days.max()}).",
                why=("holdout must run to the last week of data: a time-series model can't "
                     "predict weeks in the middle."),
                next_step=f"set the holdout's end date to {days.max()}.")
        test_mask = days >= start
        if not test_mask.any() or test_mask.all():
            raise UserValueError(
                what=f"holdout {start} to {end} leaves no training or no test weeks.",
                why=("the fit needs weeks before the holdout to train on and weeks in it to "
                     f"score; the data runs {days.min()} to {days.max()}."),
                next_step="move the holdout's start date inside the data, after its first week.")
        train_df, test_df = df[~test_mask], df[test_mask]
        # The holdout-scoring fit can't simulate a test whose weeks reach the
        # holdout (allowed only with experiment_holdout_overlap): it is left out.
        m = fitted(train_df, [t for t, h in zip(experiments, in_holdout) if not h])
        sets = {}
        # Seeded, so the holdout predictions are reproducible (and the leakage
        # test can compare two fits exactly).
        seed = (config.get("sampling") or {}).get("seed", 0)
        train_df, test_df = scaled(train_df, m._rapid_scaling), scaled(test_df, m._rapid_scaling)
        pred_tr = _predict(m, train_df.drop(columns=[target]), random_seed=seed)
        sets["train"] = _stats_by_level(_observed(train_df, m, pred_tr), pred_tr, dims)
        draws_te = _predict_draws(m, test_df.drop(columns=[target]), include_last_observations=True,
                                  random_seed=seed)
        pred_te = draws_te.mean(("chain", "draw"))
        sets["test"] = _stats_by_level(_observed(test_df, m, pred_te), pred_te, dims)
        fit_by_level: dict = defaultdict(dict)
        for split, levels in sets.items():
            for level, stats in levels.items():
                fit_by_level[level][split] = stats
        obs_te = _observed(test_df, m, pred_te)
        nat_obs = obs_te.sum(dims) if dims else obs_te
        nat_pred = pred_te.sum(dims) if dims else pred_te
        try:
            band = national_band(draws_te.sel(date=nat_pred["date"]), dims)
            band_note = None
        except Exception as e:     # the point predictions stay; grading reads "no interval"
            band, band_note = (None, None), f"Holdout predictive interval unavailable: {e}"
        predictions = holdout_rows([str(t)[:10] for t in nat_pred["date"].values],
                                   nat_obs.values, nat_pred.values, holdout, *band)
        hold = {"window": holdout, "fit": dict(fit_by_level), "predictions": predictions,
                "note": "train/test from a fit without the held-out weeks; 'all' "
                        "from the exported fit on every week",
                **({"interval_note": band_note} if band_note else {})}

    mmm = fitted(df, experiments)
    if hold:
        mmm.idata.attrs[ATTR_HOLDOUT] = json.dumps(hold)
    if experiments:
        mmm.idata.attrs[ATTR_EXPERIMENTS] = json.dumps({"tests": experiments,
                                                        "in_holdout": in_holdout})
    if tests or roas_tests:
        rec = calibration_record(tests, notes) if tests else {"kind": "likelihood", "channels": {}}
        if roas_tests:
            rec["roas"] = roas_record(roas_tests)
            if not tests:
                rec["method"] = rec["roas"]["method"]
        mmm.idata.attrs[ATTR_CALIBRATION] = json.dumps(rec)
    return mmm


def load_model(path: str | Path):
    require_extra("pymc", "rapid-mmm-export-pymc")
    from pymc_marketing.mmm import MMM

    return MMM.load(str(path))


def save_model(mmm, out_dir: str | Path) -> Path:
    path = Path(out_dir) / "pymc_model.nc"
    mmm.save(str(path))
    return path


# --------------------------------------------------------------------- CLI

def _common_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--out", required=True, help="folder to write the export to")
    p.add_argument("--draws", type=int, default=200,
                   help="posterior draws to export for credible intervals (default 200)")
    p.add_argument("--ci-level", type=float, default=0.9)
    p.add_argument("--currency", default="", help=currencies.HELP)
    p.add_argument("--model-name", help="the model's name (default: pymc-mmm)")
    p.add_argument("--outcome", help=outcomes.HELP)
    p.add_argument("--interactions", help="optional interactions.csv to include")
    p.add_argument("--multipliers", type=float, nargs="+", default=DEFAULT_MULTIPLIERS,
                   help="spend multipliers for the response curves")


def _export(mmm, args, fit_seed: int | None = None) -> None:
    outcome = outcomes.record(args.outcome, mmm.target_column)
    export = extract(mmm, n_draws=args.draws, multipliers=tuple(args.multipliers),
                     ci_level=args.ci_level, currency=args.currency,
                     model_name=args.model_name or "pymc-mmm", outcome=outcome["outcome"], fit_seed=fit_seed)
    export["model_info"].update(outcome)
    out = write_export(export, args.out, interactions=args.interactions)
    print(f"Wrote rapid-mmm export to {out}")


def main_export(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(
        description="Export a fitted PyMC-Marketing MMM (saved with mmm.save) for rapid-mmm.")
    p.add_argument("--model", required=True, help=".nc file written by mmm.save()")
    p.add_argument("--config", help="the fit's JSON config: its currency, its sampling seed and the "
                                    "weeks it left out when the saved model predates recording them, "
                                    "and the prior check of a model fitted with geo_pooling (prior_check.json)")
    _common_args(p)
    args = p.parse_args(argv)
    from .export_common import carry_forward, read_identity, restored_on_failure, same_fit_file, same_fit_prior_check
    previous = read_info(args.out)
    had_check = (Path(args.out) / "prior_check.json").exists()
    kept_check = same_fit_prior_check(args.out, args.model)     # before write_export clears it
    why_gone = "it has no record that it came from this fit"
    if kept_check is not None and not _has_share(kept_check):
        kept_check, why_gone = None, "media's share in it isn't a number"
    profile = same_fit_file(args.out, args.model, PROFILE)
    fit_seed = cfg = None
    if args.config:
        cfg = json.loads(Path(args.config).read_text(encoding="utf-8"))
    args.currency = currencies.for_command(args, cfg or {}, undone="Nothing was written.")
    if cfg is not None:
        fit_seed = (cfg.get("sampling") or {}).get("seed", 0)
        _read_frame(cfg)                       # its data file has to be there: before anything is written
    mmm = load_model(args.model)
    if cfg is not None and cfg.get("geo_column"):   # one saved before 0.12.3 may hold other regions
        regions.check_fitted(fitted_regions(mmm, cfg["geo_column"]), cfg["csv_path"], cfg["geo_column"])
    elif cfg is None:
        say(regions.unchecked_note(fitted_regions(mmm)))
    # The saved model decides how it is checked, never the config on its own:
    # that one may have been changed since the fit.
    its_own = cfg is not None and _is_its_config(mmm, cfg)
    if its_own:
        recall_weeks(mmm, cfg)
    from_config = its_own and config_gives_priors(cfg)
    report = _beside_recommended(prior_check_report(cfg, mmm), cfg, mmm) if from_config else None
    gone = f" The one in this folder is removed: {why_gone}." if had_check and kept_check is None else ""
    ident = read_identity(args.model)
    record = {"fit_identity": ident} if ident else {}       # as the fit writes it: kept without --config too
    with restored_on_failure(args.out):
        _export(mmm, args, fit_seed)
        if from_config:
            _save_prior_check(report and report | record, args.out)
        elif kept_check is not None and not its_own:
            write_text(Path(args.out) / "prior_check.json", kept_check)
            print("Kept prior_check.json from the previous export (the same fit).")
        elif cfg is None and _config_kind(mmm) and ATTR_SAMPLER in mmm.idata.attrs:   # fitted from a config
            print("Note: prior_check.json not written: the prior check needs the fit's config; "
                  "pass --config to write it." + gone)
        else:
            report = check_from_export(args.out, gone)
            if report and its_own:         # only the config's data give the settings' result
                report = _beside_recommended(report, cfg, mmm) | record
            _save_prior_check(report, args.out)
        if cfg is not None and not its_own:
            print("Note: this config doesn't describe the saved model: the outcome, the region column, a channel, "
                  "a curve or a prior is different. So prior_check.json isn't worked out from it. To use this "
                  "config, fit the model again with it.")
        say(carry_forward(args.out, previous, args.model, profile=profile, named=bool(args.model_name))[1])
    info = read_info(args.out)
    say(outcomes.note(info))
    say(unnamed_weeks(mmm, info))
    record_run(args.out, engine="pymc", action="export")
    say(register_export(args.out))
    if its_own:                            # the trial simulates from the config's priors
        _record_trial(cfg, args.out, mmm)


def _record_trial(config: dict, out, mmm=None) -> None:
    from .priors import record_trial
    record_trial(out, lambda: _trial_block(config, mmm))


def _trial_block(config: dict, mmm=None) -> dict:
    df, channels = _rows(config, mmm)
    config, df = one_region(config, df)
    return prior_sales(df, config, channels)


def main_fit(argv: list[str] | None = None) -> None:
    from .speed import pin_threads
    pin_threads()
    p = argparse.ArgumentParser(
        description="Fit a PyMC-Marketing MMM from a CSV and export it for rapid-mmm.")
    p.add_argument("--config", required=True, help="JSON fit config (see docs/engines.md)")
    data_check.add_arguments(p)
    _common_args(p)
    args = p.parse_args(argv)
    from .checkout import require_checkout
    require_checkout(args.config)
    config = json.loads(Path(args.config).read_text(encoding="utf-8"))
    args.currency = currencies.for_command(args, config)
    checked = data_check.for_command(args, config, "pymc", "rapid-mmm-fit-pymc")
    config, registry_cal = pull_for_fit("pymc", config, Path(args.config), Path(args.out))
    for note in registry_cal["notes"]:
        print(f"Note: {note}")
    data = read_data(config)
    mmm = fit(config)
    _export(mmm, args)
    write_prior_check(config, args.out, mmm)
    stamp(args.out, registry_cal)
    stamp_fingerprint(args.out, config["csv_path"])
    stamp_spend_range(args.out, config)
    saved = save_model(mmm, args.out)
    record_fit_identity(args.out, saved, config)
    data_check.stamp(args.out, checked)
    write_profile(args.out, config, data)
    print(f"Saved fitted model to {saved}")
    say(outcomes.note(read_info(args.out)))
    record_run(args.out, engine="pymc", config=config, action="fit")
    say(register_export(args.out))
    _record_trial(config, args.out)


if __name__ == "__main__":
    main_export()
