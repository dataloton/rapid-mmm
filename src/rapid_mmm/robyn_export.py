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
import contextlib
import csv
import glob
import json
import math
import os
import re
import shutil
import subprocess
import unicodedata
from collections import defaultdict
from datetime import date
from pathlib import Path, PureWindowsPath

from . import currencies, data_check, data_file, outcomes, regions
from .calibrate import pull_for_fit, stamp
from .data_changes import PROFILE, read_data, write_profile
from .errors import UserFacingError, UserFileNotFoundError, UserRuntimeError, UserValueError
from .health_rules import fit_findings, missing_fit, not_assessed_check, worst
from .history import record_run
from .textfiles import open_text, write_text
from .export_common import (
    DEFAULT_MULTIPLIERS,
    MROI_MULTIPLIER,
    _num,
    _parse_date,
    fit_stats,
    holdout_rows,
    parse_holdout,
    read_info,
    record_fit_identity,
    register_export,
    say,
    stamp_fingerprint,
    stamp_spend_range,
    write_export,
)

R_SCRIPT = Path(__file__).resolve().parent / "robyn" / "rapid_mmm_robyn.R"
MIN_ROBYN_VERSION = "3.12.0"
# The column names R leaves as they are (its make.names): letters with or without accents,
# digits, dots and underscores, starting with a letter. \w also has ² and ½, which R doesn't take.
KEPT_BY_R = re.compile(r"(?![0-9_]|\.[0-9])(?:[^\W²³¹½¼¾]|\.)+")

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
# With ts_validation on, Robyn 3.12.1's errors_scores() takes nrmse_test, not
# nrmse_val. That score picks each cluster's best model, and rapid_mmm_robyn.R
# picks between those by the same score, so the test weeks choose the model.
PICKED_ON_TEST = ("The final model was also picked by Robyn's error_score, which in Robyn 3.12.1 "
                  "uses the error on the weeks reported as the test, so none of the held-out "
                  "weeks is unseen.")
# A selected value this close to an end of its search range, as a share of
# the range's width, is listed in the health notes. A rule of thumb; it
# changes no check.
LIMIT_SHARE = 0.10
PARAMETER_NAMES = {"alphas": "alpha", "gammas": "gamma", "thetas": "theta",
                   "shapes": "shape", "scales": "scale"}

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


class RobynNotAvailable(UserFacingError, RuntimeError):
    """Rscript, Robyn or nevergrad can't be found, or Robyn's API differs."""


# ------------------------------------------------------- config (no R)

def parse_robyn_spec(spec: dict | None, channel_columns: list[str]) -> dict:
    """Robyn options from the config's ``model_spec``, with defaults."""
    spec = dict(spec or {})
    adstock = spec.get("adstock", "geometric")
    if adstock not in ADSTOCKS:
        raise UserValueError(
            what=f"the fit config's model_spec.adstock is {adstock!r}.",
            why=f"model_spec.adstock must be one of {ADSTOCKS}: the carryover shapes Robyn fits.",
            next_step=f"set model_spec.adstock to one of {', '.join(ADSTOCKS)}, or leave it out for geometric.")
    ranges = spec.get("hyperparameters") or {}
    unknown = set(ranges) - set(channel_columns) - {"*"}
    if unknown:
        raise UserValueError(
            what=(f"model_spec.hyperparameters names unknown channel column(s) "
                  f"{', '.join(sorted(unknown))}."),
            why="hyperparameter ranges are set per spend column of the fit config's channel_columns.",
            next_step=(f"use the spend column names ({', '.join(channel_columns)}) "
                       "or '*' for all"))
    hyper: dict[str, list[float]] = {}
    for col in channel_columns:
        merged = {**DEFAULT_HYPERPARAMETERS[adstock], **ranges.get("*", {}),
                  **ranges.get(col, {})}
        for name in DEFAULT_HYPERPARAMETERS[adstock]:
            r = merged[name]
            r = [float(r), float(r)] if isinstance(r, (int, float)) else [float(v) for v in r]
            if len(r) != 2 or r[0] > r[1]:
                raise UserValueError(
                    what=f"hyperparameter {col}_{name} is {r}.",
                    why=f"hyperparameter {col}_{name} must be [low, high]: a search range whose low end "
                        "is not above its high end (or one number, to fix it).",
                    next_step=f"write {name} for {col} in model_spec.hyperparameters as [low, high], "
                              "e.g. [0.5, 3.0].")
            hyper[f"{col}_{name}"] = r
        extra = set(merged) - set(DEFAULT_HYPERPARAMETERS[adstock])
        if extra:
            raise UserValueError(
                what=(f"hyperparameters for {col}: {', '.join(sorted(extra))} "
                      f"don't apply to {adstock} adstock."),
                why=(f"{adstock} adstock takes only "
                     f"{', '.join(DEFAULT_HYPERPARAMETERS[adstock])}."),
                next_step=f"remove {', '.join(sorted(extra))}, or change model_spec.adstock.")
    iterations = int(spec.get("iterations", 2000))
    trials = int(spec.get("trials", 5))
    if iterations < 1 or trials < 1:
        raise UserValueError(
            what=f"model_spec.iterations is {iterations} and trials is {trials}.",
            why="model_spec.iterations and trials must be positive: Robyn needs at least one of each.",
            next_step="set both to whole numbers of 1 or more (the defaults are 2000 and 5).")
    fronts = spec.get("pareto_fronts", "auto")
    if fronts != "auto" and (not isinstance(fronts, int) or fronts < 1):
        raise UserValueError(
            what=f"model_spec.pareto_fronts is {fronts!r}.",
            why="model_spec.pareto_fronts must be 'auto' or a positive integer.",
            next_step="set it to \"auto\" (the default) or a whole number such as 3.")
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
        raise UserValueError(
            what="the fit config's holdout isn't a single date range.",
            why="Robyn needs a single date holdout range at the end of the data: it validates on the tail of the series.",
            next_step="set the holdout to one range of dates: \"holdout\": {\"dates\": [[start, end]]}.")
    start, end = h["dates"][0]
    if end != dates[-1]:
        raise UserValueError(
            what=f"the holdout ends on {end}, not on the last date in the data ({dates[-1]}).",
            why="Robyn holds out the end of the series, so the holdout must end on the last date.",
            next_step=f"change the holdout's end date to {dates[-1]}.")
    n_train = sum(d < start for d in dates)
    if n_train < len(dates) * 0.5:
        raise UserValueError(
            what=f"the holdout covers more than half the data ({len(dates) - n_train} of {len(dates)} weeks).",
            why="Robyn needs at least half the weeks to train on.",
            next_step="move the holdout's start date later, so it covers fewer weeks.")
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
        raise UserValueError(
            what=f"the fit config's calibration is a {type(tests).__name__}, not a list.",
            why="calibration must be a list of lift tests.",
            next_step="write calibration as a list: \"calibration\": [{...}, {...}], one entry per test.")
    out, notes = [], []
    for i, t in enumerate(tests):
        where = f"calibration[{i}]"
        missing = [k for k in ("channel", "delta_x", "start_date", "end_date") if k not in t]
        if missing:
            raise UserValueError(
                what=f"{where} is missing {', '.join(missing)}.",
                why="Robyn needs the test window and the spend change delta_x.",
                next_step=f"add {', '.join(missing)} to {where} in the fit config.")
        ch = str(t["channel"])
        if ch not in column_of:
            raise UserValueError(
                what=f"{where}.channel {ch!r} isn't one of the channels.",
                why="a lift test calibrates one of the channels the fit config names.",
                next_step=f"use one of the channels ({', '.join(column_of)}).")
        dx = float(t["delta_x"])
        if dx == 0:
            raise UserValueError(
                what=f"{where}.delta_x is 0.",
                why=f"{where}.delta_x must not be 0: it is the test's spend change, and the lift is divided by it.",
                next_step="set delta_x to the spend the test added (positive) or removed (negative).")
        has_lift = "delta_y" in t or "sigma" in t
        has_roi = "roi" in t or "standard_error" in t
        if has_lift and has_roi:
            raise UserValueError(
                what=f"{where} gives both a lift (delta_y, sigma) and an ROI (roi, standard_error).",
                why="a test's result is read from one of the two, so giving both is ambiguous.",
                next_step=f"{where}: give delta_y and sigma, or roi and standard_error, not both.")
        if has_lift:
            if "delta_y" not in t or "sigma" not in t:
                raise UserValueError(
                    what=f"{where} needs both delta_y and sigma; one is missing.",
                    why="the lift (delta_y) and its standard error (sigma) go together.",
                    next_step=f"add the missing one to {where}.")
            dy, sigma, source = float(t["delta_y"]), float(t["sigma"]), "lift"
        elif has_roi:
            if "roi" not in t or "standard_error" not in t:
                raise UserValueError(
                    what=f"{where} needs both roi and standard_error; one is missing.",
                    why="the ROI and its standard error go together.",
                    next_step=f"add the missing one to {where}.")
            dy, sigma, source = float(t["roi"]) * dx, float(t["standard_error"]) * abs(dx), "roi"
            notes.append(ROI_ONLY_WARNING.format(where=where, channel=ch))
        else:
            raise UserValueError(
                what=f"{where} has no result.",
                why=f"{where} needs delta_y and sigma (or roi and standard_error).",
                next_step="add the test's lift and its standard error as delta_y and sigma, "
                          "or its ROI and standard error as roi and standard_error.")
        if sigma <= 0:
            raise UserValueError(
                what=f"{where}: sigma (or standard_error) is {sigma}.",
                why=f"{where}: sigma (or standard_error) must be positive: it says how precise the test is.",
                next_step="give the test's standard error, a number above 0.")
        start = _parse_date(t["start_date"], f"{where}.start_date")
        end = _parse_date(t["end_date"], f"{where}.end_date")
        if start > end:
            raise UserValueError(
                what=f"{where} ends before it starts ({start} to {end}).",
                why="start_date must be on or before end_date.",
                next_step=f"check the dates of {where}; they may be swapped.")
        spend = sum(float(r[column_of[ch]]) for r in rows if start <= r[date_column] <= end)
        if spend <= 0:
            raise UserValueError(
                what=f"{where}: {ch} has no spend in the data between {start} and {end}.",
                why="Robyn checks a lift test against the channel's spend in the test window.",
                next_step=f"check the test's dates and channel; the window must fall inside the data, "
                          f"in weeks when {ch} spent.")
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
            raise UserValueError(
                what=f"{where}: confidence is {conf}.",
                why=f"{where}: confidence must be between 0 and 1 (not 0 or 1 themselves).",
                next_step="give it as a share, e.g. 0.9 for 90%, or leave it out to compute it from sigma.")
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
    table = data_file.for_fit(config)
    # On national data a lift test may name its region: GEO_LIFT_NOTE says how it is used.
    regions.check_config(config if geo else {**config, "calibration": None}, path, table.regions)
    sums: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    counts: dict[str, int] = defaultdict(int)
    for r in table.rows:
        d = r[date_col]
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
        n_geo = len(table.regions)
        notes.append(f"Robyn models one national series: the {n_geo} geos in {geo!r} were "
                     "summed (spend and outcome) and averaged (controls) by date.")
    return rows, notes


def build_job(config: dict, rows: list[dict], model_dir: Path, multipliers,
              outcome: str, python: str | None = None) -> tuple[dict, dict]:
    """The job file for rapid_mmm_robyn.R, and parsed extras for the export."""
    for key in ("csv_path", "date_column", "target_column", "channel_columns"):
        if key not in config:
            raise UserValueError(
                what=f"the fit config is missing {key!r}.",
                why="Robyn needs csv_path, date_column, target_column and channel_columns.",
                next_step=f"add {key!r} to the fit config (see docs/engines.md).")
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
        what="Rscript was not found.",
        why=("Robyn is an R package, and rapid-mmm runs it through Rscript, looked for in "
             "--rscript, RSCRIPT, PATH and R's usual Windows folder."),
        next_step=("Install R (https://cran.r-project.org), then Robyn in R "
                   "(install.packages('Robyn')) and nevergrad in Python (pip install nevergrad), and "
                   "put Rscript on PATH or pass --rscript / set RSCRIPT."))


# Exit codes of rapid_mmm_robyn.R that mean something is missing: (why, what to do).
ERROR_HINTS = {
    3: ("Robyn runs in R and needs the R packages Robyn, jsonlite and reticulate.",
        "Install it in R with install.packages('Robyn'), which brings the others."),
    4: ("rapid-mmm checks the installed Robyn's version and functions before fitting, and needs "
        "3.12 or later.",
        "Install a supported Robyn (3.12 or later) from CRAN."),
    5: ("Robyn searches its models with nevergrad, a Python package it reaches through R's "
        "reticulate, and the Python reticulate uses doesn't have it.",
        "pip install nevergrad into a Python environment, then pass that Python with --python "
        "or set RETICULATE_PYTHON to it."),
}


def run_robyn(job: dict, rscript: str | None = None, timeout: float | None = None) -> dict:
    exe = find_rscript(rscript)
    model_dir = Path(job["model_dir"])
    job_path = model_dir / "job.json"
    write_text(job_path, json.dumps(job, indent=2))
    proc = subprocess.run([exe, str(R_SCRIPT), str(job_path)], capture_output=True,
                          text=True, encoding="utf-8", errors="replace", timeout=timeout)
    write_text(model_dir / "robyn_log.txt", proc.stdout + "\n" + proc.stderr)
    if proc.returncode != 0:
        msg = next((line.split("RAPID_MMM_ERROR:", 1)[1].strip()
                    for line in proc.stderr.splitlines() if "RAPID_MMM_ERROR:" in line), None)
        if msg and proc.returncode in ERROR_HINTS:
            why, next_step = ERROR_HINTS[proc.returncode]
            if proc.returncode == 5:
                what = "reticulate can't find the Python package nevergrad."
            else:   # R's own text, without the advice the hint gives
                what = msg.split(" In R:")[0].rstrip(".") + "."
            raise RobynNotAvailable(what=what, why=why, next_step=next_step)
        tail = "\n".join(proc.stderr.strip().splitlines()[-15:])
        raise UserRuntimeError(
            what=f"Robyn failed (exit {proc.returncode}): {msg or tail}",
            why="R stopped with an error while running Robyn.",
            next_step=(f"see {model_dir / 'robyn_log.txt'} for R's full output; the last lines "
                       "above usually name the setting or data that Robyn rejected."))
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
    """The held-out weeks Robyn's search did not use: the second half of the
    configured holdout (Robyn's test split). The final pick by error_score
    does use them (``PICKED_ON_TEST``)."""
    ds = [str(d)[:10] for d in raw["fitted"]["ds"]]
    _, val_end = robyn_split(len(ds), holdout["train_size"])
    return {"dates": [[ds[val_end], ds[-1]]]}


def picked_by_score(raw: dict) -> bool:
    """Whether the model was picked by Robyn's error_score, and not named in
    the config (the two rules rapid_mmm_robyn.R writes)."""
    return "error_score" in str(raw.get("selection_rule") or "")


def holdout_leak(raw: dict) -> str:
    """Why this fit's holdout isn't clean, as every screen prints it
    (``health.holdout_leak``)."""
    return f"{HOLDOUT_LEAK} {PICKED_ON_TEST}" if picked_by_score(raw) else HOLDOUT_LEAK


def extract_health(raw: dict, holdout: dict | None, engine: str) -> dict:
    """Robyn's diagnostics in the shape results.model_health reads."""
    fitted = raw["fitted"]
    ds = [str(d)[:10] for d in fitted["ds"]]
    y, yhat = fitted["actual"], fitted["predicted"]
    fit = {"all": fit_stats(y, yhat)}
    window = None
    if holdout:
        # Robyn's search minimises its error on the first half of the held-out
        # weeks (validation), so only the second half (test) is reported as
        # the holdout. Even those weeks are not clean: see HOLDOUT_LEAK and
        # PICKED_ON_TEST.
        train_end, val_end = robyn_split(len(ds), holdout["train_size"])
        fit["train"] = fit_stats(y[:train_end], yhat[:train_end])
        fit["validation"] = fit_stats(y[train_end:val_end], yhat[train_end:val_end])
        fit["test"] = fit_stats(y[val_end:], yhat[val_end:])
        window = {"dates": [[ds[val_end], ds[-1]]]}
    m = raw.get("metrics") or {}
    conv = list(raw.get("convergence") or [])
    ok, bad = _converged(conv)
    n_models = len(raw["cluster"]["models"])
    # No convergence record is "not assessed", held at REVIEW (v0.12): an
    # empty list used to read "converged on every objective".
    checks = [not_assessed_check("Convergence", "the export has no convergence message "
                                                "saying converged or NOT converged")
              if not (ok or bad) else {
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
               f"Robyn's search used the first {val_end - train_end} held-out weeks "
               "(validation), so only the last "
               f"{len(y) - val_end} are reported. " + holdout_leak(raw))
    elif test:          # a one-week test has no R²
        st = None
    elif gap := missing_fit({"fit": {"national": fit}}):
        st = None
    else:
        found = fit_findings({"fit": {"national": fit}})
        st = worst(["PASS", *(s for s, _ in found)])
        msg = " ".join([*(m for _, m in found), f"In-sample R² {fit['all']['r_squared']:.2f}; no holdout "
                                                "window, so fit on unseen weeks isn't checked."])
    checks.append({"name": "Goodness of fit", "status": st, "message": msg} if st else
                  not_assessed_check("Goodness of fit", "the holdout has no R²") if test else gap)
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
    missing = [r for r in lift_rows if r.get("mape_lift") is None]
    if missing:
        # A row without MAPE.LIFT used to count as a 0% miss (v0.12).
        checks.append(not_assessed_check(
            "Calibration", f"{len(missing)} of {len(lift_rows)} lift test row(s) have no "
                           "MAPE.LIFT, so the model's miss on them is unknown"))
    elif lift_rows:
        miss = max(r["mape_lift"] for r in lift_rows)
        checks.append({
            "name": "Calibration",
            "status": "REVIEW" if miss > LIFT_MAPE_REVIEW else "PASS",
            "message": (f"The selected model misses a lift test by {miss:.0%} (MAPE.LIFT; "
                        f"above {LIFT_MAPE_REVIEW:.0%} needs a look)."
                        if miss > LIFT_MAPE_REVIEW else
                        f"The selected model matches the lift tests within {miss:.0%}.")})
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
            "holdout_leak": holdout_leak(raw)} if holdout else {}),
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
    p.add_argument("--currency", default="", help=currencies.HELP)
    p.add_argument("--model-name", help="the model's name (default: robyn-mmm)")
    p.add_argument("--outcome", help=outcomes.HELP)
    p.add_argument("--interactions", help="optional interactions.csv to include")
    p.add_argument("--multipliers", type=float, nargs="+", default=DEFAULT_MULTIPLIERS,
                   help="spend multipliers for the response curves")


def _write(raw: dict, job: dict, extras: dict, args) -> Path:
    outcome = outcomes.record(args.outcome, job["dep_var"])
    export = extract(raw, job, extras, currency=args.currency, model_name=args.model_name or "robyn-mmm",
                     outcome=outcome["outcome"], multipliers=tuple(args.multipliers))
    export["model_info"].update(outcome)
    out = write_export(export, args.out, interactions=args.interactions)
    print(f"Wrote rapid-mmm export to {out}")
    return out


def one_column_each(channel_columns: dict) -> None:
    """Stop when a channel has several columns. Each would be exported as a
    row of its own under one name, and only the last could be read."""
    columns: dict[str, list[str]] = defaultdict(list)
    for col, name in channel_columns.items():
        columns[name].append(col)
    for name, cols in columns.items():
        if len(cols) > 1:
            raise UserValueError(
                what=f"channel {name!r} has several channel columns ({', '.join(cols)}).",
                why="Robyn models each column separately, and the results hold one spend and one return per channel.",
                next_step=("give each column its own channel name, or add them into one column in the file "
                           "and use that one."))


def columns_read(config: dict) -> list[str]:
    """The columns that go to R under their own names. The region column isn't one."""
    return [config["date_column"], config["target_column"], *config["channel_columns"],
            *(config.get("control_columns") or [])]


def names_to_change(columns: list[str]) -> tuple[list[str], str]:
    """The column names that R doesn't leave as they are, and the first of
    them written as R takes it."""
    refused = [c for c in columns if not KEPT_BY_R.fullmatch(c)]
    if not refused:
        return [], ""
    # Some programs write é as an e and an accent after it, and R doesn't take the accent.
    whole = "".join(c for c in refused[0] if not unicodedata.combining(c))
    other = re.sub(r"[\W²³¹½¼¾]+", "_", whole).strip("_")
    return refused, other if KEPT_BY_R.fullmatch(other) else f"x_{other}"


def names_r_keeps(columns: list[str]) -> None:
    """Stop before R starts on a column name that R doesn't leave as it is.
    Robyn refuses a space. It rewrites any other ("Jour_d'achat" becomes
    "Jour_d.achat"), then says that the dates are wrong or that the data
    don't have the column (issue 155)."""
    refused, other = names_to_change(columns)
    if refused:
        one = len(refused) == 1
        apart = any(map(unicodedata.combining, "".join(refused)))
        raise UserValueError(
            what=f"Robyn can't use the column name{'' if one else 's'} {', '.join(map(repr, refused))}.",
            why=("a column name for Robyn starts with a letter and holds only letters, digits, dots and underscores. "
                 + ("An accent must be part of its letter, and in this file it's a character of its own." if apart else
                    "Accents are fine.")),
            next_step=(f"rename {'it' if one else 'them'} in the data file, for example "
                       f"{other!r}, and in each engine's config "
                       "(rapid-mmm init with --force writes them again). Then fit every engine on that file: models "
                       "are compared only when they read the same one. Nothing was fitted."))


def fit(config: dict, model_dir: str | Path, multipliers=DEFAULT_MULTIPLIERS,
        outcome: str = "revenue", rscript: str | None = None,
        python: str | None = None) -> tuple[dict, dict, dict]:
    """Run Robyn on the config. Returns (raw, job, extras); everything is
    also saved in ``model_dir`` so rapid-mmm-export-robyn can redo the export."""
    one_column_each(config.get("channel_columns") or {})
    cols = columns_read(config)
    names_r_keeps(cols)
    model_dir = Path(model_dir)
    model_dir.mkdir(parents=True, exist_ok=True)
    rows, notes = read_national(config)
    job, extras = build_job(config, rows, model_dir, multipliers, outcome, python)
    with open_text(model_dir / "robyn_input.csv") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(cols)
        for r in rows:
            w.writerow([r[c] for c in cols])
    extras["geo_note"] = notes[0] if notes else None
    with _record_kept_with_its_model(model_dir):
        raw = run_robyn(job, rscript)
    write_text(model_dir / "extras.json", json.dumps(extras, indent=2, default=str))
    scrub_local_paths(model_dir)
    return raw, job, extras


@contextlib.contextmanager
def _record_kept_with_its_model(model_dir: Path):
    """Around a Robyn run: the old fit's record is out of the model folder
    while R can write over the model (``forget_identity``), and goes back if
    the run fails before R wrote a result, with the old model's job.json. R
    writes only after the whole search, so a missing package, a rejected
    setting or Ctrl-C usually leaves the old model as it was."""
    from .export_common import FIT_IDENTITY, _unless_busy, forget_identity

    def model() -> dict:
        found = [model_dir / "robyn_raw.json", *model_dir.glob("RobynModel-*.json")]
        return {p.name: p.read_bytes() for p in found if p.is_file()}
    ours = (model_dir / "job.json", model_dir / FIT_IDENTITY)
    saved = {p: p.read_bytes() for p in ours if p.is_file()}
    before = model()
    forget_identity(model_dir)
    try:
        yield
    except BaseException:
        with contextlib.suppress(OSError):     # the run's own error is the one to show
            untouched = model() == before
            for path, contents in saved.items() if untouched else ():
                with contextlib.suppress(OSError):         # a held job.json mustn't cost the record
                    _unless_busy(lambda path=path, contents=contents: path.write_bytes(contents))
        raise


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
            write_text(job_path, json.dumps(job, indent=2))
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
            write_text(f, json.dumps(m, indent=2))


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
    write_text(info_path, json.dumps(info, indent=2) + "\n")


def limit_notes(model_dir: str | Path, select_model: str | None, job: dict, names: dict) -> list[str]:
    """One note for each of the selected model's curve and carryover values
    within ``LIMIT_SHARE`` of an end of its search range: the range may be
    setting it. Values fixed in the config have no range and are left out.
    Empty when the model's saved file isn't there."""
    path = Path(model_dir) / f"RobynModel-{select_model}.json"
    if not path.is_file():
        return []
    m = json.loads(path.read_text(encoding="utf-8"))
    values = (m.get("ExportedModel") or {}).get("hyper_values") or {}
    notes = []
    for col, name in names.items():
        for key, ends in (job.get("hyperparameters") or {}).items():
            param = key[len(col) + 1:]
            if key != f"{col}_{param}" or param not in PARAMETER_NAMES or key not in values:
                continue
            lo, hi = (float(v) for v in ends)
            v = values[key]
            v = float(v[0] if isinstance(v, list) else v)
            if hi <= lo or min(v - lo, hi - v) > LIMIT_SHARE * (hi - lo):
                continue
            end = lo if v - lo < hi - v else hi
            notes.append(f"{name}: {PARAMETER_NAMES[param]} {v:.3g} is at or near {end:g}, an end of its "
                         f"search range ({lo:g} to {hi:g}), so the range may be setting it, not the data.")
    return notes


def stamp_limit_notes(out_dir: str | Path, notes: list[str]) -> None:
    if not notes:
        return
    info_path = Path(out_dir) / "model_info.json"
    info = json.loads(info_path.read_text(encoding="utf-8"))
    health = info["health"]
    health["notes"] = [*(health.get("notes") or []), *notes]
    write_text(info_path, json.dumps(info, indent=2) + "\n")


def load_saved(model_dir: str | Path) -> tuple[dict, dict, dict]:
    d = Path(model_dir)
    try:
        return tuple(json.loads((d / f).read_text(encoding="utf-8"))
                     for f in ("robyn_raw.json", "job.json", "extras.json"))
    except FileNotFoundError as e:
        raise UserFileNotFoundError(
            what=f"{d} isn't a folder written by rapid-mmm-fit-robyn ({e.filename} is missing).",
            why="re-exporting reads robyn_raw.json, job.json and extras.json from the folder a Robyn fit wrote.",
            next_step=("pass --model the model folder a finished rapid-mmm-fit-robyn run wrote "
                       "(its --model-dir, by default OUT/robyn_model), or fit again.")) from None


def main_fit(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(
        description="Fit a Robyn MMM (R, via Rscript) from a CSV and export it for rapid-mmm.")
    p.add_argument("--config", required=True, help="JSON fit config (see docs/engines.md)")
    p.add_argument("--model-dir", help="where to keep Robyn's output "
                                       "(default: OUT/robyn_model)")
    p.add_argument("--rscript", help="path to Rscript (default: RSCRIPT, PATH, R's folder)")
    p.add_argument("--python", help="Python with nevergrad for R's reticulate "
                                    "(default: RETICULATE_PYTHON or reticulate's choice)")
    data_check.add_arguments(p)
    _common_args(p)
    args = p.parse_args(argv)
    from .checkout import require_checkout
    require_checkout(args.config)
    config = json.loads(Path(args.config).read_text(encoding="utf-8"))
    args.currency = currencies.for_command(args, config)
    checked = data_check.for_command(args, config, "robyn", "rapid-mmm-fit-robyn")
    config, registry_cal = pull_for_fit("robyn", config, Path(args.config), Path(args.out))
    for note in registry_cal["notes"]:
        print(f"Note: {note}")
    model_dir = Path(args.model_dir or Path(args.out) / "robyn_model")
    data = read_data(config)
    outcome = outcomes.record(args.outcome, config.get("target_column"))["outcome"]
    raw, job, extras = fit(config, model_dir, tuple(args.multipliers), outcome,
                           args.rscript, args.python)
    _write(raw, job, extras, args)
    stamp_carryover(args.out, robyn_carryover(model_dir, extras["channel_names"]))
    stamp_limit_notes(args.out, limit_notes(model_dir, raw.get("select_model"), job, extras["channel_names"]))
    stamp(args.out, registry_cal)
    stamp_fingerprint(args.out, config["csv_path"])
    stamp_spend_range(args.out, config)
    record_fit_identity(args.out, model_dir, config)
    data_check.stamp(args.out, checked)
    write_profile(args.out, config, data)
    print(f"Saved Robyn output to {model_dir}")
    say(outcomes.note(read_info(args.out)))
    record_run(args.out, engine="robyn", config=config, action="fit")
    say(register_export(args.out))


def main_export(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(
        description="Export a Robyn fit saved by rapid-mmm-fit-robyn (no R needed).")
    p.add_argument("--model", required=True, help="the model folder rapid-mmm-fit-robyn wrote")
    p.add_argument("--config", help="the fit's JSON config, for its currency")
    _common_args(p)
    args = p.parse_args(argv)
    config = json.loads(Path(args.config).read_text(encoding="utf-8")) if args.config else {}
    args.currency = currencies.for_command(args, config, undone="Nothing was written.")
    raw, job, extras = load_saved(args.model)
    from .export_common import carry_forward, restored_on_failure, same_fit_file
    previous = read_info(args.out)
    profile = same_fit_file(args.out, args.model, PROFILE)      # before write_export clears it
    with restored_on_failure(args.out):
        _write(raw, job, extras, args)
        say(carry_forward(args.out, previous, args.model, profile=profile, named=bool(args.model_name))[1])
        stamp_carryover(args.out, robyn_carryover(args.model, extras["channel_names"]))
        stamp_limit_notes(args.out, limit_notes(args.model, raw.get("select_model"), job, extras["channel_names"]))
    say(outcomes.note(read_info(args.out)))
    record_run(args.out, engine="robyn", action="export")
    say(register_export(args.out))


__all__ = ["fit", "extract", "extract_health", "parse_robyn_spec", "parse_robyn_holdout",
           "parse_robyn_calibration", "find_rscript", "RobynNotAvailable"]

if __name__ == "__main__":
    main_export()
