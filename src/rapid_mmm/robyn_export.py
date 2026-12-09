"""Fit a Robyn MMM (the R package, through Rscript) and export it for rapid-mmm.

    rapid-mmm-fit-robyn --config robyn_config.json --out exports/robyn
    rapid-mmm-export-robyn --model exports/robyn/robyn_model --out exports/robyn

Robyn runs in R: this module prepares the data and a job file, runs
``robyn/rapid_mmm_robyn.R`` with ``Rscript``, and turns what it writes into
the same export files as the other engines. It imports nothing outside the
standard library, so config parsing and the export step are testable
without R. R 4.x with Robyn (CRAN, 3.12 or later) and the Python package
nevergrad, reachable from R's reticulate, are needed only to fit.

What the export means, briefly (see docs/engines.md):

- Response curves come from Robyn's own response function
  (``robyn_response``) for the selected model, at the usual spend
  multipliers of the modelling window's spend.
- Draws are the curves of every Pareto-optimal model in the selected model's
  cluster. They are model-selection spread, not a posterior, and the export
  says so (``uncertainty_kind: model_selection``): intervals become the
  range across models and probabilities become counts.
- Health comes from Robyn's diagnostics: whether its Nevergrad runs
  converged, NRMSE, DECOMP.RSSD, and holdout fit on the configured window,
  computed from Robyn's fitted values like the other engines'.
- Lift tests go into Robyn's ``calibration_input``; Robyn uses them as a
  third objective when choosing models.
"""

from __future__ import annotations

import argparse
import csv
import glob
import json
import math
import os
import shutil
import subprocess
from collections import defaultdict
from datetime import date
from pathlib import Path, PureWindowsPath

from .calibrate import pull_for_fit, stamp
from .history import record_run
from .export_common import (
    DEFAULT_MULTIPLIERS,
    MROI_MULTIPLIER,
    _num,
    _parse_date,
    fit_stats,
    holdout_rows,
    parse_holdout,
    stamp_fingerprint,
    stamp_spend_range,
    write_export,
)

R_SCRIPT = Path(__file__).resolve().parent / "robyn" / "rapid_mmm_robyn.R"
MIN_ROBYN_VERSION = "3.12.0"

ADSTOCKS = ("geometric", "weibull_cdf", "weibull_pdf")
DEFAULT_HYPERPARAMETERS = {
    "geometric": {"alphas": [0.5, 3.0], "gammas": [0.3, 1.0], "thetas": [0.0, 0.5]},
    "weibull_cdf": {"alphas": [0.5, 3.0], "gammas": [0.3, 1.0], "shapes": [0.0001, 2.0],
                    "scales": [0.0, 0.1]},
    "weibull_pdf": {"alphas": [0.5, 3.0], "gammas": [0.3, 1.0], "shapes": [0.0001, 10.0],
                    "scales": [0.0, 0.1]},
}

# Health thresholds. Holdout R² and MAPE follow results.py; the rest are
# rules of thumb, stated in the check messages.
DECOMP_RSSD_REVIEW = 0.3
LIFT_MAPE_REVIEW = 0.3
MIN_CLUSTER_MODELS = 5
# Robyn's holdout is not clean, whatever the window: Prophet's trend, season
# and holiday terms are fitted to the outcome over every week (prophet_decomp),
# and the ridge penalty's range comes from every week's outcome (robyn_mmm,
# lambda_seq). Both are inside Robyn; tests/test_robyn_fit.py keeps a strict
# xfail that fails once Robyn stops leaking.
HOLDOUT_LEAK = ("Not a clean holdout: Robyn fits its Prophet trend, season and holiday "
                "terms, and sets its ridge penalty range, using the outcome of every week, "
                "held-out weeks included, so the held-out fit is somewhat optimistic.")

ROI_ONLY_WARNING = (
    "{where} ({channel}) gives an ROI instead of delta_y and sigma, so delta_y = roi x "
    "delta_x and sigma = standard_error x delta_x. That is only right if the ROI was "
    "measured on this exact spend change.")
SCALED_LIFT_WARNING = (
    "{where} ({channel}): Robyn compares a lift test with the channel's whole effect in "
    "the test window, and {channel} spent {spend:,.0f} there, but the test moved "
    "{dx:,.0f}. The lift given to Robyn is the test's incremental ROI ({roi:.2f}) x "
    "{spend:,.0f} = {lift:,.0f}. On a saturating curve that overstates the effect when "
    "the test moved only part of the spend.")
GEO_LIFT_NOTE = (
    "{where} ({channel}) was run in geo {geo!r}, but Robyn models the national total, "
    "so its incremental ROI is applied to national spend in the test window.")


class RobynNotAvailable(RuntimeError):
    """Rscript, Robyn or nevergrad can't be found, or Robyn's API differs."""


# ------------------------------------------------------- config (no R)

def parse_robyn_spec(spec: dict | None, channel_columns: list[str]) -> dict:
    """Robyn options from the config's ``model_spec``, with defaults."""
    spec = dict(spec or {})
    adstock = spec.get("adstock", "geometric")
    if adstock not in ADSTOCKS:
        raise ValueError(f"model_spec.adstock must be one of {ADSTOCKS}, got {adstock!r}")
    ranges = spec.get("hyperparameters") or {}
    unknown = set(ranges) - set(channel_columns) - {"*"}
    if unknown:
        raise ValueError(f"model_spec.hyperparameters names unknown channel column(s) "
                         f"{', '.join(sorted(unknown))}; use the spend column names "
                         f"({', '.join(channel_columns)}) or '*' for all")
    hyper: dict[str, list[float]] = {}
    for col in channel_columns:
        merged = {**DEFAULT_HYPERPARAMETERS[adstock], **ranges.get("*", {}),
                  **ranges.get(col, {})}
        for name in DEFAULT_HYPERPARAMETERS[adstock]:
            r = merged[name]
            r = [float(r), float(r)] if isinstance(r, (int, float)) else [float(v) for v in r]
            if len(r) != 2 or r[0] > r[1]:
                raise ValueError(f"hyperparameter {col}_{name} must be [low, high], got {r}")
            hyper[f"{col}_{name}"] = r
        extra = set(merged) - set(DEFAULT_HYPERPARAMETERS[adstock])
        if extra:
            raise ValueError(f"hyperparameters for {col}: {', '.join(sorted(extra))} "
                             f"don't apply to {adstock} adstock")
    iterations = int(spec.get("iterations", 2000))
    trials = int(spec.get("trials", 5))
    if iterations < 1 or trials < 1:
        raise ValueError("model_spec.iterations and trials must be positive")
    fronts = spec.get("pareto_fronts", "auto")
    if fronts != "auto" and (not isinstance(fronts, int) or fronts < 1):
        raise ValueError("model_spec.pareto_fronts must be 'auto' or a positive integer")
    return {
        "adstock": adstock,
        "hyperparameters": hyper,
        "iterations": iterations,
        "trials": trials,
        "prophet_vars": list(spec.get("prophet_vars", ["trend", "season", "holiday"])),
        "prophet_country": str(spec.get("prophet_country", "US")),
        "pareto_fronts": fronts,
        "calibration_constraint": float(spec.get("calibration_constraint", 0.1)),
        "cores": int(spec.get("cores", 1)),
        "select_model": spec.get("select_model") or "",
    }


def parse_robyn_holdout(cfg: dict | None, dates: list[str]) -> dict | None:
    """The holdout must be one date range ending on the last date: Robyn
    validates on the tail of the series. Returns the window plus the
    ``train_size`` share that makes Robyn hold out exactly those weeks."""
    h = parse_holdout(cfg)
    if h is None:
        return None
    if "dates" not in h or len(h["dates"]) != 1:
        raise ValueError("Robyn needs a single date holdout range ({'dates': [[start, end]]}) "
                         "at the end of the data")
    start, end = h["dates"][0]
    if end != dates[-1]:
        raise ValueError(f"Robyn holds out the end of the series: the holdout must end on "
                         f"the last date in the data ({dates[-1]}), not {end}")
    n_train = sum(d < start for d in dates)
    if n_train < len(dates) * 0.5:
        raise ValueError("the holdout covers more than half the data; Robyn needs at least "
                         "half the weeks to train on")
    return {**h, "train_size": n_train / len(dates), "n_holdout": len(dates) - n_train}


def _norm_cdf(z: float) -> float:
    return 0.5 * (1 + math.erf(z / math.sqrt(2)))


def parse_robyn_calibration(tests: list | None, rows: list[dict], date_column: str,
                            column_of: dict[str, str]) -> tuple[list[dict], list[str]]:
    """Lift tests in the PyMC-Marketing shape (``channel``, ``delta_x``,
    ``delta_y``, ``sigma`` or ``roi`` and ``standard_error``, ``start_date``,
    ``end_date``, optional ``geo`` and ``confidence``), mapped to Robyn's
    ``calibration_input``: ``liftAbs`` is the channel's whole effect over the
    test window, ``spend`` the channel's national spend there (Robyn checks
    it against the data) and ``confidence`` = 2 Phi(|delta_y| / sigma) - 1
    unless given. Returns the tests (with the Robyn fields) and warnings."""
    if not tests:
        return [], []
    if not isinstance(tests, list):
        raise ValueError("calibration must be a list of lift tests")
    out, notes = [], []
    for i, t in enumerate(tests):
        where = f"calibration[{i}]"
        missing = [k for k in ("channel", "delta_x", "start_date", "end_date") if k not in t]
        if missing:
            raise ValueError(f"{where} is missing {', '.join(missing)} (Robyn needs the test "
                             "window and the spend change delta_x)")
        ch = str(t["channel"])
        if ch not in column_of:
            raise ValueError(f"{where}.channel {ch!r} isn't one of the channels "
                             f"({', '.join(column_of)})")
        dx = float(t["delta_x"])
        if dx == 0:
            raise ValueError(f"{where}.delta_x must not be 0")
        has_lift = "delta_y" in t or "sigma" in t
        has_roi = "roi" in t or "standard_error" in t
        if has_lift and has_roi:
            raise ValueError(f"{where}: give delta_y and sigma, or roi and standard_error, "
                             "not both")
        if has_lift:
            if "delta_y" not in t or "sigma" not in t:
                raise ValueError(f"{where} needs both delta_y and sigma")
            dy, sigma, source = float(t["delta_y"]), float(t["sigma"]), "lift"
        elif has_roi:
            if "roi" not in t or "standard_error" not in t:
                raise ValueError(f"{where} needs both roi and standard_error")
            dy, sigma, source = float(t["roi"]) * dx, float(t["standard_error"]) * abs(dx), "roi"
            notes.append(ROI_ONLY_WARNING.format(where=where, channel=ch))
        else:
            raise ValueError(f"{where} needs delta_y and sigma (or roi and standard_error)")
        if sigma <= 0:
            raise ValueError(f"{where}: sigma (or standard_error) must be positive")
        start = _parse_date(t["start_date"], f"{where}.start_date")
        end = _parse_date(t["end_date"], f"{where}.end_date")
        if start > end:
            raise ValueError(f"{where} ends before it starts")
        spend = sum(float(r[column_of[ch]]) for r in rows if start <= r[date_column] <= end)
        if spend <= 0:
            raise ValueError(f"{where}: {ch} has no spend in the data between {start} and {end}")
        roi = dy / dx
        lift = roi * spend
        if abs(abs(dx) - spend) > 0.05 * spend:
            notes.append(SCALED_LIFT_WARNING.format(where=where, channel=ch, spend=spend,
                                                    dx=abs(dx), roi=roi, lift=lift))
        if t.get("geo"):
            notes.append(GEO_LIFT_NOTE.format(where=where, channel=ch, geo=t["geo"]))
        conf = t.get("confidence")
        # Capped below 1: a very precise test would otherwise round to certainty.
        conf = (float(conf) if conf is not None
                else min(round(2 * _norm_cdf(abs(dy) / sigma) - 1, 4), 0.9999))
        if not 0 < conf < 1:
            raise ValueError(f"{where}: confidence must be between 0 and 1, got {conf}")
        row = {"channel": ch, "delta_x": dx, "delta_y": dy, "sigma": sigma,
               "experiment_roi": roi, "standard_error": sigma / abs(dx), "input": source,
               "start_date": start, "end_date": end,
               "robyn": {"liftAbs": lift, "spend": spend, "confidence": conf}}
        if t.get("geo"):
            row["geo"] = str(t["geo"])
        out.append(row)
    return out, notes


def calibration_record(tests: list[dict], notes: list[str] | None = None,
                       model_lift: dict | None = None) -> dict:
    by_channel: dict[str, list[dict]] = defaultdict(list)
    for t in tests:
        entry = {k: v for k, v in t.items() if k != "channel"}
        key = (t["channel"], t["start_date"], t["end_date"])
        if model_lift and key in model_lift:
            entry["model_lift"] = model_lift[key]
        by_channel[t["channel"]].append(entry)
    rec = {"method": "Lift tests given to Robyn's calibration_input",
           "kind": "objective", "channels": dict(by_channel)}
    if notes:
        rec["warnings"] = list(notes)
    return rec


def read_national(config: dict) -> tuple[list[dict], list[str]]:
    """Rows of the config's CSV as {column: value}, one per date: geos are
    summed (spend and target) or averaged (controls), since Robyn models one
    national series. Returns the rows and any notes."""
    path = Path(config["csv_path"])
    date_col, target = config["date_column"], config["target_column"]
    media = list(config["channel_columns"])
    controls = list(config.get("control_columns") or [])
    geo = config.get("geo_column")
    with path.open(newline="", encoding="utf-8") as f:
        raw = list(csv.DictReader(f))
    if not raw:
        raise ValueError(f"{path} has no rows")
    for col in [date_col, target, *media, *controls] + ([geo] if geo else []):
        if col not in raw[0]:
            raise ValueError(f"{path} has no column {col!r}")
    sums: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    counts: dict[str, int] = defaultdict(int)
    for r in raw:
        d = _parse_date(r[date_col], f"{path} {date_col}")
        counts[d] += 1
        for col in [target, *media, *controls]:
            sums[d][col] += float(r[col])
    rows = []
    for d in sorted(sums):
        row = {date_col: d}
        for col in [target, *media]:
            row[col] = sums[d][col]
        for col in controls:
            row[col] = sums[d][col] / counts[d]
        rows.append(row)
    notes = []
    if geo:
        n_geo = len({r[geo] for r in raw})
        notes.append(f"Robyn models one national series: the {n_geo} geos in {geo!r} were "
                     "summed (spend and outcome) and averaged (controls) by date.")
    return rows, notes


def build_job(config: dict, rows: list[dict], model_dir: Path, multipliers,
              outcome: str, python: str | None = None) -> tuple[dict, dict]:
    """The job file for rapid_mmm_robyn.R, and parsed extras for the export."""
    for key in ("csv_path", "date_column", "target_column", "channel_columns"):
        if key not in config:
            raise ValueError(f"config is missing {key!r}")
    column_of = {name: col for col, name in config["channel_columns"].items()}
    cols = list(config["channel_columns"])
    spec = parse_robyn_spec(config.get("model_spec"), cols)
    dates = [r[config["date_column"]] for r in rows]
    holdout = parse_robyn_holdout(config.get("holdout"), dates)
    tests, cal_notes = parse_robyn_calibration(config.get("calibration"), rows,
                                               config["date_column"], column_of)
    hyper = dict(spec["hyperparameters"])
    if holdout:
        hyper["train_size"] = [holdout["train_size"], holdout["train_size"]]
    seed = int((config.get("sampling") or {}).get("seed", spec.get("seed", 0) or 0))
    mults = sorted(set(float(m) for m in multipliers) | {1.0, MROI_MULTIPLIER})
    job = {
        "min_robyn_version": MIN_ROBYN_VERSION,
        "data_csv": str(model_dir / "robyn_input.csv"),
        "out_json": str(model_dir / "robyn_raw.json"),
        "model_dir": str(model_dir),
        "write_robyn_json": True,
        "date_var": config["date_column"],
        "dep_var": config["target_column"],
        "dep_var_type": config.get("dep_var_type",
                                   "revenue" if outcome == "revenue" else "conversion"),
        "media": cols,
        "context_vars": list(config.get("control_columns") or []),
        "window_start": dates[0],
        "window_end": dates[-1],
        "ts_validation": bool(holdout),
        "seed": seed,
        "multipliers": mults,
        "calibration": [{"channel": column_of[t["channel"]], "liftStartDate": t["start_date"],
                         "liftEndDate": t["end_date"], **t["robyn"]} for t in tests],
        "python": python or "",
        **{k: v for k, v in spec.items() if k != "hyperparameters"},
        "hyperparameters": hyper,
    }
    extras = {"holdout": holdout, "tests": tests, "calibration_notes": cal_notes,
              "channel_names": dict(config["channel_columns"])}
    return job, extras


# ------------------------------------------------------------ R process

def find_rscript(explicit: str | None = None) -> str:
    """Rscript from the argument, RSCRIPT, PATH, or R's usual Windows folder."""
    for cand in (explicit, os.environ.get("RSCRIPT"), shutil.which("Rscript")):
        if cand and Path(cand).exists():
            return str(cand)
        if cand and shutil.which(cand):
            return shutil.which(cand)
    found = sorted(glob.glob("C:/Program Files/R/R-*/bin/Rscript.exe"))
    if found:
        return found[-1]
    raise RobynNotAvailable(
        "Rscript was not found. Install R (https://cran.r-project.org), then Robyn in R "
        "(install.packages('Robyn')) and nevergrad in Python (pip install nevergrad), and "
        "put Rscript on PATH or pass --rscript / set RSCRIPT.")


ERROR_HINTS = {
    3: "Install it in R with install.packages('Robyn').",
    4: "Install a supported Robyn (3.12 or later) from CRAN.",
    5: "pip install nevergrad into a Python environment and pass it with --python.",
}


def run_robyn(job: dict, rscript: str | None = None, timeout: float | None = None) -> dict:
    exe = find_rscript(rscript)
    model_dir = Path(job["model_dir"])
    job_path = model_dir / "job.json"
    job_path.write_text(json.dumps(job, indent=2), encoding="utf-8")
    proc = subprocess.run([exe, str(R_SCRIPT), str(job_path)], capture_output=True,
                          text=True, encoding="utf-8", errors="replace", timeout=timeout)
    (model_dir / "robyn_log.txt").write_text(proc.stdout + "\n" + proc.stderr, encoding="utf-8")
    if proc.returncode != 0:
        msg = next((line.split("RAPID_MMM_ERROR:", 1)[1].strip()
                    for line in proc.stderr.splitlines() if "RAPID_MMM_ERROR:" in line), None)
        if msg and proc.returncode in ERROR_HINTS:
            raise RobynNotAvailable(f"{msg} {ERROR_HINTS[proc.returncode]}")
        tail = "\n".join(proc.stderr.strip().splitlines()[-15:])
        raise RuntimeError(f"Robyn failed (exit {proc.returncode}); see "
                           f"{model_dir / 'robyn_log.txt'}\n{msg or tail}")
    return json.loads(Path(job["out_json"]).read_text(encoding="utf-8"))


# ------------------------------------------------------- export (no R)

def _converged(messages: list[str]) -> tuple[list[str], list[str]]:
    ok = [m for m in messages if " converged" in m and "NOT converged" not in m]
    bad = [m for m in messages if "NOT converged" in m]
    return ok, bad


def robyn_split(n: int, train_size: float) -> tuple[int, int]:
    """Where Robyn cuts n weeks into train, validation and test for a
    train_size share: (end of train, end of validation), as row counts. The
    same floating-point steps as robyn_mmm() (R's type-7 quantile, then
    floor), so the cut lands on the same week."""
    index = 1 + (n - 1) * train_size
    lo = math.floor(index)
    h = index - lo
    q = lo if h == 0 else (1 - h) * lo + h * (lo + 1)
    train_end = math.floor(q)
    return train_end, train_end + math.floor((1 - train_size) / 2 * n)


def test_window(raw: dict, holdout: dict) -> dict:
    """The held-out weeks Robyn did not use to choose models: the second
    half of the configured holdout (Robyn's test split)."""
    ds = [str(d)[:10] for d in raw["fitted"]["ds"]]
    _, val_end = robyn_split(len(ds), holdout["train_size"])
    return {"dates": [[ds[val_end], ds[-1]]]}


def extract_health(raw: dict, holdout: dict | None, engine: str) -> dict:
    """Robyn's diagnostics in the shape results.model_health reads."""
    fitted = raw["fitted"]
    ds = [str(d)[:10] for d in fitted["ds"]]
    y, yhat = fitted["actual"], fitted["predicted"]
    fit = {"all": fit_stats(y, yhat)}
    window = None
    if holdout:
        # Robyn uses the first half of the held-out weeks (validation) to
        # choose models, so only the second half (test) is reported as the
        # holdout. Even those weeks are not clean: see HOLDOUT_LEAK.
        train_end, val_end = robyn_split(len(ds), holdout["train_size"])
        fit["train"] = fit_stats(y[:train_end], yhat[:train_end])
        fit["validation"] = fit_stats(y[train_end:val_end], yhat[train_end:val_end])
        fit["test"] = fit_stats(y[val_end:], yhat[val_end:])
        window = {"dates": [[ds[val_end], ds[-1]]]}
    m = raw.get("metrics") or {}
    ok, bad = _converged(list(raw.get("convergence") or []))
    n_models = len(raw["cluster"]["models"])
    checks = [{
        "name": "Convergence",
        "status": "REVIEW" if bad else "PASS",
        "message": ("Robyn's Nevergrad search did not settle: " + "; ".join(bad)
                    + ". Run more iterations." if bad else
                    "Robyn's Nevergrad search converged on every objective.")}]
    test = fit.get("test")
    if test and test.get("r_squared") is not None:
        # Never PASS: the holdout is not clean (HOLDOUT_LEAK).
        st = "FAIL" if test["r_squared"] < 0 else "REVIEW"
        msg = (f"Holdout R² {test['r_squared']:.2f}, MAPE {test['mape']:.1%} on the "
               f"{len(y) - val_end} test weeks ({window['dates'][0][0]} to "
               f"{window['dates'][0][1]}); NRMSE train {m.get('nrmse_train', float('nan')):.3f}. "
               "Robyn chose models on the first half of the configured holdout "
               "(validation), so only the second half is reported. "
               + HOLDOUT_LEAK)
    else:
        st = "PASS"
        msg = (f"In-sample R² {fit['all']['r_squared']:.2f}; no holdout window, so fit "
               "on unseen weeks isn't checked.")
    checks.append({"name": "Goodness of fit", "status": st, "message": msg})
    rssd = m.get("decomp.rssd")
    if rssd is not None:
        checks.append({
            "name": "Decomposition (DECOMP.RSSD)",
            "status": "REVIEW" if rssd > DECOMP_RSSD_REVIEW else "PASS",
            "message": (f"DECOMP.RSSD {rssd:.2f}: the model's effect shares are far from "
                        f"the spend shares (above {DECOMP_RSSD_REVIEW}, a rule of thumb). "
                        "That can be right, but check it against experiments."
                        if rssd > DECOMP_RSSD_REVIEW else
                        f"DECOMP.RSSD {rssd:.2f}: effect shares stay close to spend shares.")})
    checks.append({
        "name": "Model-selection spread",
        "status": "REVIEW" if n_models < MIN_CLUSTER_MODELS else "PASS",
        "message": (f"Only {n_models} Pareto-optimal model(s) in the selected cluster, so the "
                    "range across them understates uncertainty."
                    if n_models < MIN_CLUSTER_MODELS else
                    f"{n_models} Pareto-optimal models in the selected cluster give the "
                    "range (model-selection spread, not a posterior).")})
    lift_rows = raw.get("calibration") or []
    if lift_rows:
        worst = max(r.get("mape_lift") or 0 for r in lift_rows)
        checks.append({
            "name": "Calibration",
            "status": "REVIEW" if worst > LIFT_MAPE_REVIEW else "PASS",
            "message": (f"The selected model misses a lift test by {worst:.0%} (MAPE.LIFT; "
                        f"above {LIFT_MAPE_REVIEW:.0%} needs a look)."
                        if worst > LIFT_MAPE_REVIEW else
                        f"The selected model matches the lift tests within {worst:.0%}.")})
    statuses = {c["status"] for c in checks}
    status = "FAIL" if "FAIL" in statuses else "REVIEW" if "REVIEW" in statuses else "PASS"
    summary = {"PASS": "Passed all checks.",
               "REVIEW": "Passed with reviews: review the flagged checks.",
               "FAIL": "Failed at least one check."}[status]
    return {
        "source": engine,
        "status": status,
        "summary": summary,
        "checks": checks,
        "fit": {"national": fit},
        "holdout_window": window,
        **({"configured_holdout": {"dates": holdout["dates"]},
            "holdout_leak": HOLDOUT_LEAK} if holdout else {}),
        "robyn": {"select_model": raw["select_model"], "cluster_models": n_models,
                  "convergence": list(raw.get("convergence") or []),
                  **{k: _num(v) for k, v in m.items()}},
    }


def extract(raw: dict, job: dict, extras: dict, currency: str = "",
            model_name: str = "robyn-mmm", outcome: str = "revenue",
            multipliers=DEFAULT_MULTIPLIERS) -> dict:
    """The export dict (for write_export) from what rapid_mmm_robyn.R wrote."""
    names = extras["channel_names"]                 # spend column -> channel name
    sel = raw["select_model"]
    models = raw["cluster"]["models"]
    keep = sorted(set(float(m) for m in multipliers) | {1.0})

    def curve(sol: str, col: str) -> dict[float, float]:
        return {round(float(m), 6): float(v) for m, v in raw["curves"][sol][col]}

    summary, curves, draws = [], [], []
    for col, name in names.items():
        spend = float(raw["spend"][col])
        pts = curve(sel, col)
        inc = pts[1.0]
        bump = pts[round(MROI_MULTIPLIER, 6)]
        summary.append({"channel": name, "spend": spend, "incremental_outcome": inc,
                        "roi": inc / spend if spend else 0.0,
                        "mroi": (bump - inc) / (spend * (MROI_MULTIPLIER - 1)) if spend else None})
        for mult in keep:
            curves.append({"channel": name, "spend": spend * mult,
                           "incremental_outcome": pts[round(mult, 6)]})
        if len(models) > 1:
            for d, sol in enumerate(models):
                dp = curve(sol, col)
                for mult in keep:
                    draws.append({"channel": name, "draw": d, "spend": spend * mult,
                                  "incremental_outcome": dp[round(mult, 6)]})

    engine = f"Robyn {raw['robyn_version']} (R {raw['r_version']})"
    total = float(raw["total_outcome"])
    media = sum(r["incremental_outcome"] for r in summary)
    decomp = raw.get("decomposition", {}).get(sel, {})
    model_lift = {}
    for r in raw.get("calibration") or []:
        name = names.get(r["rn"], r["rn"])
        model_lift[(name, str(r["liftStart"])[:10], str(r["liftEnd"])[:10])] = _num(
            r.get("decompAbsScaled"))
    info = {
        "model_name": model_name,
        "engine": engine,
        "outcome": outcome,
        "currency": currency,
        "period": f"{raw['window']['start']}/{raw['window']['end']}",
        # Robyn's window ends are the first and last weekly rows' dates.
        "period_weeks": (date.fromisoformat(str(raw["window"]["end"])[:10])
                         - date.fromisoformat(str(raw["window"]["start"])[:10])).days // 7 + 1,
        "total_outcome": total,
        "baseline_outcome": total - media,
        "interpolation": "pchip",
        "uncertainty_kind": "model_selection",
        "health": extract_health(raw, extras.get("holdout"), engine),
        "notes": {
            "robyn": (f"Selected model {sel} ({raw['selection_rule']}); draws are the "
                      f"{len(models)} Pareto-optimal models in its cluster. "
                      f"{raw['iterations']} iterations x {raw['trials']} trials."),
            "response_function": (
                "Curves come from robyn_response, which evaluates the window's average "
                "weekly spend; Robyn's decomposition sums week by week, so its totals "
                "differ. Decomposition at current spend: " + "; ".join(
                    f"{names[c]} {float(v):,.0f}" for c, v in decomp.items() if c in names)
                + "."),
        },
    }
    if extras.get("geo_note"):
        info["notes"]["geo"] = extras["geo_note"]
    if extras.get("tests"):
        info["calibration"] = calibration_record(extras["tests"],
                                                 extras.get("calibration_notes"), model_lift)
    out = {"model_info": info, "channel_summary": summary, "response_curves": curves,
           "response_curve_draws": draws}
    holdout = extras.get("holdout")
    if holdout:
        f = raw["fitted"]
        out["holdout_predictions"] = holdout_rows(f["ds"], f["actual"], f["predicted"],
                                                  test_window(raw, holdout))
    return out


# --------------------------------------------------------------------- CLI

def _common_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--out", required=True, help="folder to write the export to")
    p.add_argument("--currency", default="")
    p.add_argument("--model-name", default="robyn-mmm")
    p.add_argument("--outcome", default="revenue",
                   help="what the target measures, e.g. revenue or conversions")
    p.add_argument("--interactions", help="optional interactions.csv to include")
    p.add_argument("--multipliers", type=float, nargs="+", default=DEFAULT_MULTIPLIERS,
                   help="spend multipliers for the response curves")


def _write(raw: dict, job: dict, extras: dict, args) -> Path:
    export = extract(raw, job, extras, currency=args.currency, model_name=args.model_name,
                     outcome=args.outcome, multipliers=tuple(args.multipliers))
    out = write_export(export, args.out, interactions=args.interactions)
    print(f"Wrote rapid-mmm export to {out}")
    return out


def fit(config: dict, model_dir: str | Path, multipliers=DEFAULT_MULTIPLIERS,
        outcome: str = "revenue", rscript: str | None = None,
        python: str | None = None) -> tuple[dict, dict, dict]:
    """Run Robyn on the config. Returns (raw, job, extras); everything is
    also saved in ``model_dir`` so rapid-mmm-export-robyn can redo the export."""
    model_dir = Path(model_dir)
    model_dir.mkdir(parents=True, exist_ok=True)
    rows, notes = read_national(config)
    job, extras = build_job(config, rows, model_dir, multipliers, outcome, python)
    cols = [config["date_column"], config["target_column"], *config["channel_columns"],
            *(config.get("control_columns") or [])]
    with (model_dir / "robyn_input.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(cols)
        for r in rows:
            w.writerow([r[c] for c in cols])
    extras["geo_note"] = notes[0] if notes else None
    raw = run_robyn(job, rscript)
    (model_dir / "extras.json").write_text(json.dumps(extras, indent=2, default=str),
                                           encoding="utf-8")
    scrub_local_paths(model_dir)
    return raw, job, extras


def scrub_local_paths(model_dir: str | Path) -> None:
    """Take this machine's absolute paths out of a saved Robyn model folder,
    so it can be committed and re-exported anywhere: job.json's ``python``
    (only R's reticulate used it, during the fit) is blanked, and Robyn's
    ``plot_folder`` in RobynModel-*.json keeps only its last folder name.
    Nothing the re-export reads changes."""
    model_dir = Path(model_dir)
    job_path = model_dir / "job.json"
    if job_path.exists():
        job = json.loads(job_path.read_text(encoding="utf-8"))
        if job.get("python"):
            job["python"] = ""
            job_path.write_text(json.dumps(job, indent=2), encoding="utf-8")
    for f in model_dir.glob("RobynModel-*.json"):
        m = json.loads(f.read_text(encoding="utf-8"))
        changed = False
        # Robyn 3.12 keeps it under ModelsCollect; look in every section.
        for section in m.values():
            pf = section.get("plot_folder") if isinstance(section, dict) else None
            if not pf:
                continue
            vals = pf if isinstance(pf, list) else [pf]
            short = [PureWindowsPath(v).name + "/" if v else v for v in vals]
            if short != vals:
                section["plot_folder"] = short if isinstance(pf, list) else short[0]
                changed = True
        if changed:
            f.write_text(json.dumps(m, indent=2), encoding="utf-8")


def robyn_carryover(model_dir: str | Path, names: dict) -> dict:
    """Each channel's adstock from the selected model's saved output
    (``RobynModel-*.json``: ``InputCollect.adstock`` and
    ``ExportedModel.hyper_values["<column>_thetas"]``). Robyn has no
    posterior, so this is one point estimate per channel, labelled as such.
    Robyn's geometric adstock is x_t + theta * a_(t-1): every lag, not
    normalised. Weibull adstocks are recorded by name with their shape and
    scale, which rapid_mmm.carryover doesn't apply."""
    from .export_common import carryover_entry

    found = sorted(Path(model_dir).glob("RobynModel-*.json"))
    if not found:
        return {}
    m = json.loads(found[-1].read_text(encoding="utf-8"))
    kind = (m.get("InputCollect") or {}).get("adstock")
    kind = kind[0] if isinstance(kind, list) else kind
    hv = (m.get("ExportedModel") or {}).get("hyper_values") or {}
    first = lambda v: v[0] if isinstance(v, list) else v  # noqa: E731
    out = {}
    for col, ch in names.items():
        if kind == "geometric" and f"{col}_thetas" in hv:
            out[ch] = carryover_entry(
                "robyn", "geometric", float(first(hv[f"{col}_thetas"])), n_lags=None,
                engine_lag_setting={"lags": "all (recursive)"}, normalised=False,
                parameter="theta", point_only=True,
                source=f"Robyn selected model {found[-1].stem}: x_t + theta * a_(t-1)")
        elif kind:
            out[ch] = {"convention": "robyn", "decay_function": str(kind),
                       "point_estimate_only": True,
                       "parameters": {k[len(col) + 1:]: first(v) for k, v in hv.items()
                                      if k.startswith(f"{col}_")},
                       "source": f"Robyn selected model {found[-1].stem}"}
    return out


def stamp_carryover(out_dir: str | Path, carry: dict) -> None:
    info_path = Path(out_dir) / "model_info.json"
    info = json.loads(info_path.read_text(encoding="utf-8"))
    info["carryover"] = carry
    info_path.write_text(json.dumps(info, indent=2) + "\n", encoding="utf-8")


def load_saved(model_dir: str | Path) -> tuple[dict, dict, dict]:
    d = Path(model_dir)
    try:
        return tuple(json.loads((d / f).read_text(encoding="utf-8"))
                     for f in ("robyn_raw.json", "job.json", "extras.json"))
    except FileNotFoundError as e:
        raise FileNotFoundError(f"{d} isn't a folder written by rapid-mmm-fit-robyn "
                                f"({e.filename} is missing)") from None


def main_fit(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(
        description="Fit a Robyn MMM (R, via Rscript) from a CSV and export it for rapid-mmm.")
    p.add_argument("--config", required=True, help="JSON fit config (see docs/engines.md)")
    p.add_argument("--model-dir", help="where to keep Robyn's output "
                                       "(default: OUT/robyn_model)")
    p.add_argument("--rscript", help="path to Rscript (default: RSCRIPT, PATH, R's folder)")
    p.add_argument("--python", help="Python with nevergrad for R's reticulate "
                                    "(default: RETICULATE_PYTHON or reticulate's choice)")
    _common_args(p)
    args = p.parse_args(argv)
    from .checkout import require_checkout
    require_checkout(args.config)
    config = json.loads(Path(args.config).read_text(encoding="utf-8"))
    config, registry_cal = pull_for_fit("robyn", config, Path(args.config), Path(args.out))
    for note in registry_cal["notes"]:
        print(f"Note: {note}")
    model_dir = Path(args.model_dir or Path(args.out) / "robyn_model")
    raw, job, extras = fit(config, model_dir, tuple(args.multipliers), args.outcome,
                           args.rscript, args.python)
    _write(raw, job, extras, args)
    stamp_carryover(args.out, robyn_carryover(model_dir, extras["channel_names"]))
    stamp(args.out, registry_cal)
    stamp_fingerprint(args.out, config["csv_path"])
    stamp_spend_range(args.out, config)
    print(f"Saved Robyn output to {model_dir}")
    record_run(args.out, engine="robyn", config=config, action="fit")


def main_export(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(
        description="Export a Robyn fit saved by rapid-mmm-fit-robyn (no R needed).")
    p.add_argument("--model", required=True, help="the model folder rapid-mmm-fit-robyn wrote")
    _common_args(p)
    args = p.parse_args(argv)
    raw, job, extras = load_saved(args.model)
    from .export_common import carry_forward, read_info
    previous = read_info(args.out)
    _write(raw, job, extras, args)
    carry_forward(args.out, previous)
    stamp_carryover(args.out, robyn_carryover(args.model, extras["channel_names"]))
    record_run(args.out, engine="robyn", action="export")


__all__ = ["fit", "extract", "extract_health", "parse_robyn_spec", "parse_robyn_holdout",
           "parse_robyn_calibration", "find_rscript", "RobynNotAvailable"]

if __name__ == "__main__":
    main_export()
