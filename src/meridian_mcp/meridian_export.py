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

See README, "Fit and export with Meridian".
"""

from __future__ import annotations

import argparse
import csv
import datetime
import json
import math
from collections import defaultdict
from pathlib import Path

DEFAULT_MULTIPLIERS = (0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 1.75, 2.0, 2.5, 3.0)
MROI_MULTIPLIER = 1.01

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
_EVAL_SETS = {"All Data": "all", "Train": "train", "Test": "test"}


# ------------------------------------------------------- config (no Meridian)

def _parse_date(value, what: str) -> str:
    try:
        return datetime.date.fromisoformat(str(value)).isoformat()
    except ValueError:
        raise ValueError(f"{what} must be a date in YYYY-MM-DD format, got {value!r}") from None


def parse_holdout(cfg: dict | None) -> dict | None:
    """Validate the fit config's ``holdout`` block.

    Either ``{"dates": [[start, end], ...]}`` to hold out the same weeks in
    every geo, or ``{"random_ratio": 0.1, "seed": 0}`` to hold out a random
    share of observations. Returns a normalised copy, or None.
    """
    if not cfg:
        return None
    if "dates" in cfg and "random_ratio" in cfg:
        raise ValueError("holdout: use either 'dates' or 'random_ratio', not both")
    if "dates" in cfg:
        ranges = cfg["dates"]
        if not isinstance(ranges, list) or not ranges:
            raise ValueError("holdout.dates must be a non-empty list of [start, end] pairs")
        out = []
        for r in ranges:
            if not isinstance(r, (list, tuple)) or len(r) != 2:
                raise ValueError(f"holdout.dates entries must be [start, end], got {r!r}")
            start = _parse_date(r[0], "holdout start date")
            end = _parse_date(r[1], "holdout end date")
            if start > end:
                raise ValueError(f"holdout range {start} to {end} ends before it starts")
            out.append([start, end])
        return {"dates": out}
    if "random_ratio" in cfg:
        ratio = float(cfg["random_ratio"])
        if not 0 < ratio < 1:
            raise ValueError(f"holdout.random_ratio must be between 0 and 1, got {ratio}")
        seed = cfg.get("seed")
        return {"random_ratio": ratio, "seed": None if seed is None else int(seed)}
    raise ValueError("holdout needs 'dates' or 'random_ratio'")


def parse_calibration(tests: list | None) -> list[dict]:
    """Validate the fit config's ``calibration`` list of lift tests.

    Each entry: ``channel``, ``roi`` (the test's ROI point estimate),
    ``standard_error``, ``start_date``, ``end_date``, ``total_spend`` (spend
    on the channel during the test) and optional ``kpi_type`` ("revenue" or
    "non-revenue"; for non-revenue tests ``roi`` is incremental KPI per unit
    of spend).
    """
    if not tests:
        return []
    if not isinstance(tests, list):
        raise ValueError("calibration must be a list of lift tests")
    out = []
    for i, t in enumerate(tests):
        where = f"calibration[{i}]"
        missing = [k for k in ("channel", "roi", "standard_error", "start_date",
                               "end_date", "total_spend") if k not in t]
        if missing:
            raise ValueError(f"{where} is missing {', '.join(missing)}")
        se, spend = float(t["standard_error"]), float(t["total_spend"])
        if se <= 0:
            raise ValueError(f"{where}.standard_error must be positive")
        if spend <= 0:
            raise ValueError(f"{where}.total_spend must be positive")
        start = _parse_date(t["start_date"], f"{where}.start_date")
        end = _parse_date(t["end_date"], f"{where}.end_date")
        if start > end:
            raise ValueError(f"{where} ends before it starts")
        kpi_type = t.get("kpi_type", "revenue")
        if kpi_type not in ("revenue", "non-revenue"):
            raise ValueError(f"{where}.kpi_type must be 'revenue' or 'non-revenue'")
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


# ------------------------------------------------------------------ extract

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
) -> dict:
    """Turn a fitted Meridian model into plain Python data for write_export.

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
            "outcome": "kpi" if use_kpi else "revenue",
            "currency": currency,
            "period": f"{times[0]}/{times[-1]}" if times else "",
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
    }
    if include_health:
        model_info["health"] = extract_health(mmm)
    return {
        "model_info": model_info,
        "channel_summary": summary,
        "response_curves": curves,
        "response_curve_draws": draws,
    }


def _num(v) -> float | None:
    """Plain float for JSON, with NaN/inf as None."""
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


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


def extract_health(mmm) -> dict:
    """Fit diagnostics for model_info.json's ``health`` block.

    Runs Meridian's ModelReviewer (convergence, baseline, posterior
    predictive, goodness of fit and per-channel ROI checks) and
    Analyzer.predictive_accuracy() (R², MAPE, wMAPE; split into train and
    test when the model has a holdout). Each part is best-effort: if one
    fails, the rest is still exported and the failure is noted.
    """
    import numpy as np
    from meridian.analysis import analyzer

    try:
        from importlib.metadata import version
        source = f"Google Meridian {version('google-meridian')}"
    except Exception:  # pragma: no cover
        source = "Google Meridian"
    health: dict = {"source": source}
    notes: list[str] = []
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
    return health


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


def write_export(export: dict, out_dir: str | Path,
                 interactions: str | Path | None = None) -> Path:
    """Write the files the MCP server reads into ``out_dir``."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "model_info.json").write_text(
        json.dumps(export["model_info"], indent=2) + "\n", encoding="utf-8")
    _write_rows(out / "channel_summary.csv",
                ["channel", "spend", "incremental_outcome", "roi", "mroi"],
                export["channel_summary"])
    _write_rows(out / "response_curves.csv",
                ["channel", "spend", "incremental_outcome"],
                export["response_curves"])
    if export.get("response_curve_draws"):
        _write_rows(out / "response_curve_draws.csv",
                    ["channel", "draw", "spend", "incremental_outcome"],
                    export["response_curve_draws"])
    if interactions:
        # Meridian is additive and does not estimate interactions; a lift
        # file from elsewhere (an experiment, another model) is copied in.
        (out / "interactions.csv").write_text(
            Path(interactions).read_text(encoding="utf-8"), encoding="utf-8")
        _adjust_baseline_for_interactions(out)
    return out


def _adjust_baseline_for_interactions(out: Path) -> None:
    info_path = out / "model_info.json"
    info = json.loads(info_path.read_text(encoding="utf-8"))
    with (out / "interactions.csv").open(newline="", encoding="utf-8") as f:
        lift = sum(float(r["lift"]) for r in csv.DictReader(f))
    info["baseline_outcome"] = info["baseline_outcome"] - lift
    info.setdefault("notes", {})["interactions"] = (
        "Interaction lift supplied separately; not estimated by Meridian. "
        "Baseline reduced by the same amount so totals still add up.")
    info_path.write_text(json.dumps(info, indent=2) + "\n", encoding="utf-8")


def _write_rows(path: Path, header: list[str], rows: list[dict]) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(header)
        for r in rows:
            w.writerow([_fmt(r[h]) for h in header])


def _fmt(v):
    return round(v, 4) if isinstance(v, float) else v


# ---------------------------------------------------------------- fit/load

def fit(config: dict):
    """Fit a Meridian model from a CSV, as described by a JSON config.

    Config keys: ``csv_path``, ``kpi_type``, ``coord_to_columns`` (fields of
    meridian.data.load.CoordToColumns), the ``*_to_channel`` mappings,
    optional ``model_spec`` (simple ModelSpec keyword arguments, e.g.
    ``max_lag``, ``knots``), ``sampling`` (``n_prior``, ``n_chains``,
    ``n_adapt``, ``n_burnin``, ``n_keep``, ``seed``), ``holdout`` (see
    parse_holdout) and ``calibration`` (lift tests; see parse_calibration).
    """
    from meridian.data import load
    from meridian.model import model, spec

    holdout = parse_holdout(config.get("holdout"))
    tests = parse_calibration(config.get("calibration"))

    mapping_keys = ("media_to_channel", "media_spend_to_channel", "reach_to_channel",
                    "frequency_to_channel", "rf_spend_to_channel",
                    "organic_reach_to_channel", "organic_frequency_to_channel")
    loader = load.CsvDataLoader(
        csv_path=config["csv_path"],
        coord_to_columns=load.CoordToColumns(**config["coord_to_columns"]),
        kpi_type=config.get("kpi_type", "revenue"),
        **{k: config[k] for k in mapping_keys if k in config},
    )
    data = loader.load()
    spec_kwargs = dict(config.get("model_spec", {}))
    if holdout:
        spec_kwargs["holdout"] = _holdout_spec(holdout)
    if tests:
        spec_kwargs["prior"] = _calibrated_prior(data, tests, spec_kwargs)
        spec_kwargs.setdefault("media_prior_type", "roi")
    mmm = model.Meridian(input_data=data, model_spec=spec.ModelSpec(**spec_kwargs))
    s = {"n_prior": 500, "n_chains": 4, "n_adapt": 500, "n_burnin": 500,
         "n_keep": 1000, "seed": 0, **config.get("sampling", {})}
    mmm.sample_prior(s["n_prior"], seed=s["seed"])
    mmm.sample_posterior(n_chains=s["n_chains"], n_adapt=s["n_adapt"],
                         n_burnin=s["n_burnin"], n_keep=s["n_keep"], seed=s["seed"])
    return mmm


def _holdout_spec(holdout: dict):
    from meridian.model import spec

    if "dates" in holdout:
        return spec.HoldoutSpec(spec=[spec.DateRange(start, end)
                                      for start, end in holdout["dates"]])
    return spec.HoldoutSpec(spec=spec.RandomHoldoutSpec(
        ratio=holdout["random_ratio"], seed=holdout["seed"]))


def _calibrated_prior(data, tests: list[dict], spec_kwargs: dict):
    """ROI priors for lift-tested channels, via Meridian's CalibrationBuilder."""
    from meridian.model import prior_distribution
    from meridian.model.calibration import prior_builder

    known = {str(c) for c in data.get_all_paid_channels()}
    unknown = sorted({t["channel"] for t in tests} - known)
    if unknown:
        raise ValueError(f"calibration names channel(s) not in the data: {', '.join(unknown)}. "
                         f"Paid channels are: {', '.join(sorted(known))}")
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
    kwargs = {k: v for k, v in (("roi_m", priors.roi_m), ("roi_rf", priors.roi_rf))
              if v is not None}
    return prior_distribution.PriorDistribution(**kwargs)


def load_model(path: str | Path):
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
    p.add_argument("--currency", default="")
    p.add_argument("--model-name", default="meridian-mmm")
    p.add_argument("--interactions", help="optional interactions.csv to include")
    p.add_argument("--multipliers", type=float, nargs="+", default=DEFAULT_MULTIPLIERS,
                   help="spend multipliers for the response curves")


def _export(mmm, args, calibration_tests: list[dict] | None = None) -> None:
    export = extract(mmm, n_draws=args.draws, multipliers=tuple(args.multipliers),
                     ci_level=args.ci_level, currency=args.currency,
                     model_name=args.model_name, calibration_tests=calibration_tests)
    out = write_export(export, args.out, interactions=args.interactions)
    print(f"Wrote rapid-mmm export to {out}")


def main_export(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description="Export a fitted Meridian model for rapid-mmm.")
    p.add_argument("--model", required=True, help=".binpb/.txtpb (save_meridian) or .pkl")
    _common_args(p)
    args = p.parse_args(argv)
    _export(load_model(args.model), args)


def main_fit(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description="Fit Meridian from a CSV and export for rapid-mmm.")
    p.add_argument("--config", required=True, help="JSON fit config (see README)")
    _common_args(p)
    args = p.parse_args(argv)
    config = json.loads(Path(args.config).read_text(encoding="utf-8"))
    mmm = fit(config)
    _export(mmm, args, calibration_tests=parse_calibration(config.get("calibration")))
    print(f"Saved fitted model to {save_model(mmm, args.out)}")


if __name__ == "__main__":
    main_export()
