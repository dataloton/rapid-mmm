"""Engine-neutral pieces of the exporters: config parsing that needs no
modelling library, and the writer for the files the server reads."""

from __future__ import annotations

import contextlib
import csv
import datetime
import hashlib
import json
import math
import os
import time
from pathlib import Path

from . import data_file, outcomes, regions
from .errors import InternalError, UserValueError
from .number_columns import is_number
from .textfiles import open_text, write_text

DEFAULT_MULTIPLIERS = (0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 1.75, 2.0, 2.5, 3.0)
MROI_MULTIPLIER = 1.01


def _parse_date(value, what: str) -> str:
    try:
        return datetime.date.fromisoformat(str(value)).isoformat()
    except ValueError:
        raise UserValueError(
            what=f"{what} must be a date in YYYY-MM-DD format, got {value!r}.",
            why="dates in the fit config are read as ISO dates.",
            next_step=f"write {what} as YYYY-MM-DD, for example 2024-01-07.") from None


def parse_holdout(cfg: dict | None) -> dict | None:
    """Validate the fit config's ``holdout`` block.

    Either ``{"dates": [[start, end], ...]}`` to hold out the same weeks in
    every geo, or ``{"random_ratio": 0.1, "seed": 0}`` to hold out a random
    share of observations. Returns a normalised copy, or None.
    """
    if not cfg:
        return None
    if "dates" in cfg and "random_ratio" in cfg:
        raise UserValueError(
            what="holdout: use either 'dates' or 'random_ratio', not both.",
            why="the holdout is either fixed date ranges or a random share of weeks, never both.",
            next_step="keep one of 'dates' or 'random_ratio' in the fit config's holdout block.")
    if "dates" in cfg:
        ranges = cfg["dates"]
        if not isinstance(ranges, list) or not ranges:
            raise UserValueError(
                what="holdout.dates must be a non-empty list of [start, end] pairs.",
                why="each held-out period is given by its first and last date.",
                next_step='write it as "dates": [["2024-10-06", "2024-12-29"]].')
        out = []
        for r in ranges:
            if not isinstance(r, (list, tuple)) or len(r) != 2:
                raise UserValueError(
                    what=f"holdout.dates entries must be [start, end], got {r!r}.",
                    why="each held-out period is given by exactly two dates.",
                    next_step='write each entry as ["YYYY-MM-DD", "YYYY-MM-DD"].')
            start = _parse_date(r[0], "holdout start date")
            end = _parse_date(r[1], "holdout end date")
            if start > end:
                raise UserValueError(
                    what=f"holdout range {start} to {end} ends before it starts.",
                    why="a holdout range runs from its start date to a later end date.",
                    next_step="swap the two dates, or correct the one that's wrong.")
            out.append([start, end])
        return {"dates": out}
    if "random_ratio" in cfg:
        ratio = float(cfg["random_ratio"])
        if not 0 < ratio < 1:
            raise UserValueError(
                what=f"holdout.random_ratio must be between 0 and 1, got {ratio}.",
                why="it is the share of observations held out.",
                next_step="give a share strictly between 0 and 1, for example 0.1.")
        seed = cfg.get("seed")
        return {"random_ratio": ratio, "seed": None if seed is None else int(seed)}
    raise UserValueError(
        what="holdout needs 'dates' or 'random_ratio'.",
        why="the holdout block names neither, so it doesn't say which weeks to hold out.",
        next_step=('add "dates": [[start, end]] or "random_ratio": 0.1, '
                   "or remove the holdout block."))


def export_weeks(period):
    """The weeks an export's totals, ROI, contributions and curves cover,
    for every engine: the whole analysis period (a boolean mask over the
    data's weeks), held-out weeks included (2026-12-19), so two engines
    with the same holdout cover the same weeks and their budgets compare.
    Return and spend are summed over this one mask, so ROI keeps them on
    the same weeks.

    PyMC-Marketing already exports a fit on every week; hb fits without the
    held-out weeks, so in its export they are out-of-sample for hb."""
    import numpy as np

    return np.asarray(period, bool).copy()


def fit_stats(y, yhat) -> dict:
    """R², MAPE and wMAPE of ``yhat`` against ``y``, in plain Python: the
    same definitions every exporter and the benchmark use, so holdout
    metrics can be recomputed from holdout_predictions.csv."""
    y, yhat = [float(v) for v in y], [float(v) for v in yhat]
    n = len(y)
    if not n:
        return {"r_squared": None, "mape": None, "wmape": None}
    mean = sum(y) / n
    sst = sum((v - mean) ** 2 for v in y)
    sse = sum((a - b) ** 2 for a, b in zip(y, yhat))
    nz = [(a, b) for a, b in zip(y, yhat) if a != 0]
    abs_y = sum(abs(v) for v in y)
    return {"r_squared": _num(1 - sse / sst) if sst else None,
            "mape": _num(sum(abs((a - b) / a) for a, b in nz) / len(nz)) if nz else None,
            "wmape": _num(sum(abs(a - b) for a, b in zip(y, yhat)) / abs_y) if abs_y else None}


# The holdout's predictive interval: the grades' predictive check counts the
# weeks inside it (grades.coverage_check, nominal 90%).
HOLDOUT_INTERVAL = 0.90
INTERVAL_COLUMNS = ("lower_90", "upper_90")


def predictive_band(draws, level: float = HOLDOUT_INTERVAL) -> tuple[list[float], list[float]]:
    """The central ``level`` interval of each week's predictive draws.
    ``draws``: (n_draws, n_weeks) national outcome draws that include the
    observation noise, so the band is a predictive interval, not one for
    the mean."""
    import numpy as np

    d = np.asarray(draws, dtype=float)
    if d.ndim != 2 or d.shape[0] < 2:
        raise InternalError("predictive_band needs (draws, weeks) with at least two draws")
    tail = (1 - level) / 2
    return ([float(v) for v in np.quantile(d, tail, axis=0)],
            [float(v) for v in np.quantile(d, 1 - tail, axis=0)])


def holdout_rows(dates, actual, predicted, window: dict | None,
                 lower=None, upper=None) -> list[dict]:
    """``holdout_predictions.csv`` rows: the national actual and predicted
    outcome for each date inside the holdout window's date ranges, with
    the 90% predictive interval (``lower_90``, ``upper_90``) when given."""
    if not window or "dates" not in window:
        return []
    if (lower is None) != (upper is None):
        raise InternalError("holdout_rows needs both ends of the interval, or neither")
    ranges = window["dates"]
    dates = list(dates)
    if lower is not None and not len(lower) == len(upper) == len(dates):
        raise InternalError(f"the holdout interval has {len(lower)} weeks for {len(dates)} dates")
    band = zip(lower, upper) if lower is not None else iter(lambda: None, 0)
    rows = []
    for d, a, p, b in zip(dates, actual, predicted, band):
        d = str(d)[:10]
        if any(lo <= d <= hi for lo, hi in ranges):
            rows.append({"date": d, "actual": float(a), "predicted": float(p),
                         **(dict(zip(INTERVAL_COLUMNS, map(float, b))) if b else {})})
    return rows


def data_fingerprint(path: str | Path) -> dict:
    """A hash of the input data file, line endings normalised, so exports
    and benchmarks can tell whether they were fitted on the same data."""
    p = Path(path)
    return fingerprint_bytes(p.read_bytes(), p.name)


def fingerprint_bytes(raw: bytes, name: str) -> dict:
    """``data_fingerprint`` of a file already read."""
    raw = raw.replace(bytes((13, 10)), bytes((10,)))
    return {"sha256": hashlib.sha256(raw).hexdigest(), "file": name}


def stamp_fingerprint(out_dir: str | Path, csv_path: str | Path) -> None:
    """Record the input data's fingerprint in an export's model_info.json."""
    info_path = Path(out_dir) / "model_info.json"
    info = json.loads(info_path.read_text(encoding="utf-8"))
    info["data_fingerprint"] = data_fingerprint(csv_path)
    write_text(info_path, json.dumps(info, indent=2) + "\n")


def spend_columns(config: dict) -> tuple[str, dict[str, str]]:
    """(date column, {spend column: channel}) from any engine's fit config."""
    if config.get("channel_columns"):
        return config.get("date_column", "date"), dict(config["channel_columns"])
    if config.get("media_spend_to_channel"):              # Meridian
        coords = config.get("coord_to_columns") or {}
        return coords.get("time", "time"), dict(config["media_spend_to_channel"])
    raise UserValueError(
        what="the fit config names no spend columns.",
        why="it has neither channel_columns nor media_spend_to_channel (Meridian).",
        next_step=('add channel_columns, mapping each spend column to a channel, e.g. '
                   '{"tv_spend": "tv"} (media_spend_to_channel in a Meridian config).'))


def _range_stats(by_date: dict[str, float]) -> dict | None:
    vals = list(by_date.values())
    on = [v for v in vals if v > 0]
    if not on:
        return None
    return {"weeks": len(vals), "weeks_on": len(on),
            "mean_on_week": round(sum(on) / len(on), 2),
            "min_on_week": round(min(on), 2), "max_week": round(max(on), 2)}


def spend_range(csv_path: str | Path, date_col: str, columns: dict[str, str],
                geo_col: str | None = None, exclude: list | None = None) -> dict:
    """The weekly spend each channel was observed at over the training weeks
    (``exclude``: holdout [start, end] date ranges): weeks, weeks on air, and
    the mean, lowest and highest on-air week, nationally and, with
    ``geo_col``, per geo. Standard library only."""
    exclude = exclude or []
    nat: dict[str, dict[str, float]] = {}
    geo: dict[str, dict[str, dict[str, float]]] = {}
    for row in data_file.records(csv_path, date_col):
        d = str(row[date_col])[:10]
        if any(lo <= d <= hi for lo, hi in exclude):
            continue
        g = row.get(geo_col) if geo_col else None
        for col, ch in columns.items():
            v = float(row.get(col) or 0.0)
            nat.setdefault(ch, {})
            nat[ch][d] = nat[ch].get(d, 0.0) + v
            if g:
                gd = geo.setdefault(g, {}).setdefault(ch, {})
                gd[d] = gd.get(d, 0.0) + v
    out = {"national": {ch: st for ch, by in nat.items() if (st := _range_stats(by))}}
    if geo:
        out["geo"] = {g: {ch: st for ch, by in chans.items() if (st := _range_stats(by))}
                      for g, chans in geo.items()}
    return out


def spend_range_fields(config: dict, base_dir: str | Path | None = None) -> dict:
    """The model_info.json fields ``stamp_spend_range`` writes, read from the
    config's data file. A re-export calls it before it overwrites anything,
    so a data file that can't be read leaves the old export as it was."""
    date_col, columns = spend_columns(config)
    csv_path = Path(config["csv_path"])
    if base_dir is not None and not csv_path.is_absolute():
        csv_path = Path(base_dir) / csv_path
    holdout = parse_holdout(config.get("holdout"))
    exclude = holdout["dates"] if holdout and "dates" in holdout else []
    rng = spend_range(csv_path, date_col, columns, regions.column(config), exclude)
    fields = {"spend_range": rng["national"]}
    if rng.get("geo"):
        fields["spend_range_geo"] = rng["geo"]
    fields["spend_range_weeks"] = ("training weeks only (holdout excluded)" if exclude
                                   else "every week of the data")
    return fields


def stamp_spend_range(out_dir: str | Path, config: dict, base_dir: str | Path | None = None,
                      fields: dict | None = None) -> None:
    """Record the training weeks' weekly spend range in an export's
    model_info.json (``spend_range``, and ``spend_range_geo`` per geo).
    ``fields``: what ``spend_range_fields`` already read, if it was called."""
    fields = fields or spend_range_fields(config, base_dir)
    info_path = Path(out_dir) / "model_info.json"
    info = json.loads(info_path.read_text(encoding="utf-8")) | fields
    write_text(info_path, json.dumps(info, indent=2) + "\n")


def carryover_entry(convention: str, decay_function: str, values, *, n_lags: int | None,
                    engine_lag_setting: dict, normalised: bool, parameter: str, source: str,
                    point_only: bool = False, ci_level: float = 0.9) -> dict:
    """One channel's carryover for model_info.json's ``carryover`` in the
    engine's own convention (see rapid_mmm.carryover). ``values``: the decay
    parameter at each exported posterior draw, in the curve draws' order
    (one value with ``point_only`` for engines without a posterior)."""
    vals = [float(v) for v in (values if hasattr(values, "__iter__") else [values])]
    s = sorted(vals)
    q = lambda p: s[min(len(s) - 1, max(0, int(round(p * (len(s) - 1)))))]  # noqa: E731
    lo = (1 - ci_level) / 2
    out = {"convention": convention, "decay_function": decay_function,
           "n_lags": None if n_lags is None else int(n_lags),
           "engine_lag_setting": engine_lag_setting, "normalised": bool(normalised),
           "parameter": parameter, "mean": round(sum(vals) / len(vals), 6),
           "point_estimate_only": bool(point_only), "source": source}
    if not point_only:
        out["ci90"] = [round(q(lo), 6), round(q(1 - lo), 6)]
        out["draws"] = [round(v, 6) for v in vals]
    return out


# What a re-export from a saved model can't rebuild without the fit's
# config and registry state, so it keeps them from the export it replaces.
CARRY_FORWARD = ("calibration", "calibration_experiments", "data_fingerprint",
                 "spend_range", "spend_range_geo", "spend_range_weeks", "data_check")


CONTRACTION_DRAWS = 1000        # Phase 3 round 2 (R4): prior and posterior ROI draws for contraction
POSTERIOR_ROI_METHOD = ("Posterior ROI draws for contraction, no refit: draws taken from the saved "
                        "posterior with the export's seed and read through the same switch-off ROI "
                        "path as the export's own draws (which stay as they are).")


def thin_indices(total: int, n: int, seed: int = 0):
    """The exporters' draw selection: ``n`` of ``total`` draws without
    replacement, sorted, from numpy's default_rng(seed)."""
    import numpy as np

    return np.sort(np.random.default_rng(seed).choice(total, size=min(n, total), replace=False))


STATUS_REGRADE_REASON = (
    "The export's health status was more lenient than the shared convergence standard "
    "(health_rules: R-hat 1.01/1.05, divergences 0/1%, ESS 400/100); status bug fix: "
    "health_rules.apply_standard, called by the Meridian exporter, committed with this re-grade. "
    "Only status and checks change; model_health already applied the standard on load.")


def regrade_status(export_dir: str | Path, *, date: str, reason: str = STATUS_REGRADE_REASON) -> dict:
    """Put a saved export's health status on the shared convergence standard
    in place, without refitting, and record it in ``model_info.json``
    ``health.regraded`` (date, reason, "no refit", the status and verdict
    before and after). Returns {} and writes nothing when the status already
    follows the standard."""
    from dataclasses import replace

    from .health_rules import apply_standard
    from .results import MMMResults

    export_dir = Path(export_dir)
    p = export_dir / "model_info.json"
    info = json.loads(p.read_text(encoding="utf-8"))
    health = info.get("health") or {}
    fixed = apply_standard(health)
    if fixed == health:
        return {}
    res = MMMResults.load(export_dir)
    note = {"date": date, "reason": reason, "refit": "no refit",
            "original_status": health.get("status"), "new_status": fixed["status"],
            "original_verdict": replace(res, health=health).model_health()["verdict"],
            "new_verdict": replace(res, health=fixed).model_health()["verdict"]}
    fixed["regraded"] = list(health.get("regraded") or []) + [note]
    info["health"] = fixed
    write_text(p, json.dumps(info, indent=2) + "\n")
    return note


def read_info(out_dir: str | Path) -> dict | None:
    """The model_info.json already in an export folder, if any: the last
    finished export's, once ``finish_restore`` has put it back."""
    finish_restore(out_dir)
    path = Path(out_dir) / "model_info.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


FIT_IDENTITY = "fit_identity.json"


def identity_path(model: str | Path) -> Path:
    """Where a saved model's fit record sits: inside a model folder (hb,
    Robyn), or beside a model file as ``<file>.fit_identity.json``
    (PyMC-Marketing, Meridian)."""
    m = Path(model)
    return m / FIT_IDENTITY if m.is_dir() else m.with_name(m.name + "." + FIT_IDENTITY)


def forget_identity(model_dir: str | Path) -> None:
    """Remove a model folder's fit record just before a new fit replaces the
    model in it. If that fit's export then fails, the old record would pass
    the new model off as the old fit, and a re-export would give it the old
    fit's calibration. ``record_fit_identity`` writes the new one."""
    _unless_busy(lambda: (Path(model_dir) / FIT_IDENTITY).unlink(missing_ok=True))


def read_identity(model: str | Path) -> dict | None:
    """The fit record saved with a model, or None (a model saved before
    v0.12, or by hand)."""
    p = identity_path(model)
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return d if isinstance(d, dict) and d.get("config_sha256") and d.get("data_fingerprint") else None


def same_fit_prior_check(out_dir: str | Path, model: str | Path) -> str | None:
    """The prior_check.json already in an export folder, when the fit record
    inside it (``record_fit_identity``) is ``model``'s: same config, so same
    priors, and same data. Else None: model_info.json beside it can't vouch
    for it, since 0.12.1 left another fit's file there. Read it before
    write_export, which clears the file."""
    return same_fit_file(out_dir, model, "prior_check.json")


def same_fit_file(out_dir: str | Path, model: str | Path, name: str) -> str | None:
    """The text of a JSON file in an export folder, when the fit record
    inside it is ``model``'s; else None (see ``same_fit_prior_check``)."""
    path, ident = Path(out_dir) / name, read_identity(model)
    try:
        text = path.read_text(encoding="utf-8")
        report = json.loads(text)
    except (OSError, ValueError):
        return None
    same = ident is not None and isinstance(report, dict) and report.get("fit_identity") == ident
    return text if same else None


def config_sha256(config: dict) -> str:
    """A fit config's hash in a fit record: its JSON with sorted keys, so
    another prior or seed gives another hash."""
    return hashlib.sha256(json.dumps(config, sort_keys=True, default=str).encode("utf-8")).hexdigest()


def record_fit_identity(out_dir: str | Path, model: str | Path, config: dict) -> dict | None:
    """After a fit: what the fit was (its config, as fitted, and its data's
    fingerprint), saved beside the model and in the export (its
    prior_check.json too, when the fit wrote one), so a later
    re-export can tell whether the export it replaces came from this fit.
    None when the export has no data fingerprint to record."""
    info_path = Path(out_dir) / "model_info.json"
    info = json.loads(info_path.read_text(encoding="utf-8"))
    fp = info.get("data_fingerprint")
    if not (fp and fp.get("sha256")):
        return None
    ident = {"config_sha256": config_sha256(config), "data_fingerprint": fp}
    write_text(identity_path(model), json.dumps(ident, indent=2) + "\n")
    info["fit_identity"] = ident
    write_text(info_path, json.dumps(info, indent=2) + "\n")
    check = Path(out_dir) / "prior_check.json"
    if check.is_file():
        report = json.loads(check.read_text(encoding="utf-8")) | {"fit_identity": ident}
        write_text(check, json.dumps(report, indent=1) + "\n")
    return ident


def calibration_tests(value) -> dict:
    """An export's ``calibration_experiments`` as a dict. Older exports
    write the list of registry tests the fit used (``[{"id", "revision"}]``),
    newer ones a dict with ``used`` (and ``converted``): a list becomes
    ``{"used": list}``, so a non-empty list counts as calibrated."""
    if isinstance(value, list):
        return {"used": list(value)}
    return dict(value) if isinstance(value, dict) else {}


def carry_forward(out_dir: str | Path, previous: dict | None, model: str | Path, *,
                  same_data: bool = False, profile: str | None = None, named: bool = True) -> tuple[list[str], str]:
    """After re-exporting the saved ``model`` into ``out_dir``, keep the
    fields of the export it replaced that only the fit knew (CARRY_FORWARD):
    the calibration record (written from the fit config's tests, which a
    saved model doesn't carry), the registry stamp, the data fingerprint and
    the spend range; and its currency, the outcome someone gave it, the weeks
    it left out and its model name, when this re-export was given none
    (``named``: it was given a name).

    Only from the same fit (v0.12): the model's fit record must equal the
    one in the export it replaces (same config, same data). A model saved
    with no fit record (before v0.12) counts as the same fit only when the
    re-export checked its data against the replaced export's fingerprint
    (``same_data``: Meridian's ``--config``). Otherwise nothing is carried,
    so another fit's calibration or fingerprint never describes this one.
    The fit record and its data fingerprint are written
    into the export either way. ``profile``: the replaced export's
    data_profile.json when it is this fit's (``same_fit_file``, read before
    write_export cleared it), put back as it was. Returns the keys kept and
    a sentence for the user."""
    if profile is not None:
        write_text(Path(out_dir) / "data_profile.json", profile)
    ident = read_identity(model)
    info_path = Path(out_dir) / "model_info.json"
    info = json.loads(info_path.read_text(encoding="utf-8"))
    if ident:
        info["fit_identity"] = ident
        info.setdefault("data_fingerprint", ident["data_fingerprint"])
    kept: list[str] = []
    info.pop("calibration_unknown", None)
    if not previous:
        note = ""
    elif (previous.get("fit_identity") == ident) if ident is not None else same_data:
        for k in CARRY_FORWARD:
            if k in previous:
                info[k] = previous[k]
                kept.append(k)
        if previous.get("currency") and not info.get("currency"):      # named by neither flag nor config
            info["currency"] = previous["currency"]
            kept.append("currency")
        if was := outcomes.kept(previous, info):
            info.update(was)
            kept.append("outcome")
        then, now = previous.get("notes") or {}, info.get("notes") or {}
        was, has = then.get("plan_options") or {}, now.get("plan_options") or {}
        if set(was) - set(has):                                       # the weeks left out, which came from --config
            info["notes"] = {**now, "plan_options": {**was, **has}}
            kept.append("plan_options")
        if not named and previous.get("model_name") not in (None, "", info.get("model_name")):
            info["model_name"] = previous["model_name"]
            kept.append("model_name")
        if "calibration_unknown" in previous and "calibration_experiments" not in previous:
            info["calibration_unknown"] = previous["calibration_unknown"]     # still unknown
            kept.append("calibration_unknown")
        same = ("the same fit" if ident is not None else
                "the same data, checked against its fingerprint; the saved model has no fit record")
        note = f"Kept from the previous export ({same}): {', '.join(kept)}." if kept else ""
    else:
        why = (f"the saved model has no fit record ({identity_path(model).name}) to show it is "
               "the same fit" if ident is None else
               "it came from another fit (a different config or data)")
        lost = "" if info.get("currency") else previous.get("currency") or ""
        note = (f"Not kept from the previous export in {out_dir}: {why}, so its calibration "
                f"record, data fingerprint{f', spend range and currency ({lost})' if lost else ' and spend range'} "
                "weren't carried over.")
        if lost:
            note += f" If the amounts are in {lost}, export again and name it with --currency or --config."
        was, now = outcomes.given(previous), str(info.get("outcome") or "")
        if was and was.lower() != now.lower() and info.get("outcome_from") != "option":
            note += (f' That export\'s outcome was given as "{was}", and this one says "{now}". If "{was}" is right, '
                     f'export again with --outcome "{was}".')
        dropped = calibration_dropped(previous, info)
        if dropped:
            # The previous export says the fit was calibrated; this one can't
            # say either way, so it must not read as uncalibrated (v0.12).
            info["calibration_unknown"] = {
                "reason": (f"the previous export in this folder had a calibration record that "
                           f"wasn't carried over: {why}."),
                "previous": dropped}
            note += (" That export was calibrated, so this one records its calibration as "
                     "unknown (calibration_unknown), and grading treats it as calibrated on "
                     "those tests. Refit to settle it.")
    write_text(info_path, json.dumps(info, indent=2) + "\n")
    return kept, note


def calibration_dropped(previous: dict, info: dict) -> dict:
    """The calibration fields of ``previous`` that say the fit was calibrated
    and that ``info`` (a re-export) doesn't hold itself, as they were. An
    earlier unknown record counts too, so a chain of re-exports keeps it."""
    out = dict((previous.get("calibration_unknown") or {}).get("previous") or {})
    ce = calibration_tests(previous.get("calibration_experiments"))
    if (ce.get("used") or ce.get("converted")) and \
            calibration_tests(info.get("calibration_experiments")) != ce:
        out["calibration_experiments"] = previous["calibration_experiments"]    # as it was written
    cal = previous.get("calibration") or {}
    if cal.get("channels") and (info.get("calibration") or {}).get("channels") != cal["channels"]:
        out["calibration"] = cal
    return out


def say(sentence: str) -> None:
    """Print a sentence for the user, if there is one."""
    if sentence:
        print(sentence)


def register_export(out_dir: str | Path) -> str:
    """Add the export folder to the ``models.json`` in its parent folder,
    creating the file if needed (v0.12), so no one writes it by hand. The
    entry is the folder's name, relative to the file, as ``init`` writes
    them. Never removes or changes an entry: a folder already listed is
    left as it is, and a name already used for another folder is not
    taken. Never fails the export; returns a sentence for the user."""
    out = Path(out_dir).resolve()
    path = out.parent / "models.json"
    try:
        listed = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    except (OSError, ValueError):
        listed = None
    if not isinstance(listed, dict):
        return (f"Not added to {path}: it isn't a models.json rapid-mmm can read (a JSON object of "
                "model name to export folder); fix it, then add this folder to it.")
    for folder in listed.values():
        if isinstance(folder, str) and (path.parent / folder).resolve() == out:
            return ""
    name = out.name
    if name in listed:
        return (f"Not added to {path}: the name {name!r} is already used for another folder "
                f"({listed[name]}); add this folder under another name.")
    try:
        write_text(path, json.dumps({**listed, name: name}, indent=2) + "\n")
    except OSError as e:
        return f"Not added to {path}: it can't be written ({e})."
    return f"Added {name} to {path}."


def fingerprints_differ(a: dict | None, b: dict | None) -> bool:
    """True only when both fingerprints are known and differ."""
    return bool(a and b and a.get("sha256") and b.get("sha256")
                and a["sha256"] != b["sha256"])


def _num(v) -> float | None:
    """Plain float for JSON, with NaN/inf as None."""
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None



# The files write_export writes only when the export has them, all read by
# MMMResults.load when present. prior_check.json is written after it, by the
# hb and PyMC-Marketing exporters, and only where the check covers the model
# (0.12.2: another fit's file used to survive a re-export that writes none).
# data_profile.json is written after it too, by the fit commands
# (data_changes.write_profile); only the outcome's column is read from it.
OPTIONAL_FILES = ("holdout_predictions.csv", "response_curve_draws.csv", "interactions.csv",
                  "interaction_draws.csv", "creative_summary.csv", "creative_attributes_effects.csv",
                  "prior_check.json", "data_profile.json")


@contextlib.contextmanager
def restored_on_failure(out_dir: str | Path):
    """Put an export folder's files back as they were if the block raises
    (a table open in Excel, Ctrl-C), so a failed export never leaves one
    model's tables under another's model_info.json. A re-export holds it
    until ``carry_forward`` has run: a retry compares the model_info.json in
    the folder with the saved model, and only the old one has the fit's record.

    A file another program holds open can't be put back: its old contents
    stay beside it as ``<name>.before``, and the next export into the folder
    puts them back first (``finish_restore``). Held twice for one folder
    (write_export inside a re-export), only the outer one acts."""
    out = Path(out_dir)
    key = out.resolve()
    if key in _restoring:
        yield
        return
    finish_restore(out)
    before = {n: (out / n).read_bytes() for n in EXPORT_FILES if (out / n).is_file()}
    _restoring.add(key)
    try:
        yield
    except BaseException:
        stuck = []
        for name in EXPORT_FILES:              # model_info.json first: it is what a retry compares
            path = out / name
            try:
                if name not in before:
                    _unless_busy(lambda path=path: path.unlink(missing_ok=True))
                elif not _holds(path, before[name]):
                    _put_back(path, before[name])
            except (OSError, KeyboardInterrupt):   # Ctrl-C again: still see to this file and the others
                if name not in before:
                    if os.path.lexists(path):
                        stuck.append(f"{name} (new: delete it)")
                elif not _holds(path, before[name]):
                    kept = _holds(_before(path), before[name]) or _done(_save_copy, path, before[name])
                    if kept or not _done(path.write_bytes, before[name]):  # no copy allowed: write over it
                        stuck.append(name if kept else f"{name} (its old contents are lost)")
        if stuck:
            with contextlib.suppress(OSError, ValueError):     # a closed pipe mustn't hide the error itself
                print("Note: the export failed, and these files in its folder couldn't be put back as they "
                      f"were: {', '.join(stuck)}. Don't use the folder yet: the old contents are kept "
                      "beside each file as <name>.before unless it says otherwise, and the next export "
                      "into the folder puts them back first. If you replace the folder's files yourself, "
                      "delete the .before files.")
        raise
    finally:
        _restoring.discard(key)


EXPORT_FILES = ("model_info.json", "channel_summary.csv", "response_curves.csv", *OPTIONAL_FILES)
_restoring: set[Path] = set()                  # the folders restored_on_failure holds now


def _before(path: Path) -> Path:
    return path.with_name(path.name + ".before")


def _holds(path: Path, contents: bytes) -> bool:
    try:
        return path.read_bytes() == contents
    except OSError:
        return False


def _done(change, *args) -> bool:
    try:
        change(*args)
    except OSError:
        return False
    return True


def _put_back(path: Path, contents: bytes) -> None:
    _save_copy(path, contents)
    _swap_in(path)


def _save_copy(path: Path, contents: bytes) -> None:
    try:
        _before(path).write_bytes(contents)
    except BaseException:                      # a full disk: half a copy must never be put back
        with contextlib.suppress(OSError):
            _before(path).unlink(missing_ok=True)
        raise


def _swap_in(path: Path) -> None:
    kept = _before(path)
    try:
        _unless_busy(lambda: os.replace(kept, path))
    except PermissionError:                    # held by a program that still lets others write to it
        path.write_bytes(kept.read_bytes())
        _unless_busy(kept.unlink)


def finish_restore(out_dir: str | Path) -> None:
    """Put back what an earlier failed export couldn't, and say so. If a file
    is still held open this raises, before anything new is written."""
    names = [n for n in EXPORT_FILES if _before(Path(out_dir) / n).is_file()]
    for name in names:
        _swap_in(Path(out_dir) / name)
    if names:
        print(f"Note: an earlier export into {out_dir} failed; put back its old {', '.join(names)} "
              "from the .before copies first.")


def _unless_busy(change) -> None:
    """Run one file change, trying again for about a second when Windows
    refuses it: a virus scanner or a sync client can hold a new file briefly."""
    for _ in range(5):
        try:
            return change()
        except PermissionError:
            time.sleep(0.2)
    change()


def write_export(export: dict, out_dir: str | Path,
                 interactions: str | Path | None = None) -> Path:
    """Write the files the MCP server reads into ``out_dir``.

    Rows may carry a ``geo``: a geo-level model writes its national rows
    (no geo) and one set per geo in the same files, with a ``geo`` column
    that is empty on the national rows.

    ``interactions`` is read before anything is written, and a failure after
    that puts the folder's files back as they were (``restored_on_failure``).
    """
    from .results import one_row_each

    one_row_each(export["channel_summary"], out_dir)
    info = dict(export["model_info"])
    supplied = None
    if interactions and not export.get("interactions"):
        # Meridian, PyMC-Marketing and Robyn don't estimate interactions; a
        # lift file from elsewhere (an experiment, another model) is copied in.
        supplied = _read_interactions(Path(interactions))
        info["baseline_outcome"] = info["baseline_outcome"] - sum(float(r["lift"]) for r in supplied)
        info["notes"] = {**(info.get("notes") or {}), "interactions": (
            "Interaction lift supplied separately; not estimated by the model. "
            "Baseline reduced by the same amount so totals still add up.")}
    with restored_on_failure(out_dir):
        return _write_files(export, info, supplied, Path(out_dir), interactions)


def _write_files(export: dict, info: dict, supplied: list[dict] | None, out: Path,
                 interactions: str | Path | None) -> Path:
    out.mkdir(parents=True, exist_ok=True)
    # v0.12: an optional file this export doesn't write must not survive
    # from the export it replaces, or MMMResults.load reads another fit's data.
    keep = Path(interactions).resolve() if interactions else None    # --interactions may name the file here
    for name in OPTIONAL_FILES:
        if (out / name).resolve() != keep:
            (out / name).unlink(missing_ok=True)
    summary_cols = ["channel", "spend", "incremental_outcome", "roi", "mroi"]
    if any("switch_off_roi" in r for r in export["channel_summary"]):
        summary_cols += SWITCH_OFF_COLUMNS
    _write_rows(out / "channel_summary.csv", summary_cols, export["channel_summary"])
    _write_rows(out / "response_curves.csv",
                ["channel", "spend", "incremental_outcome"],
                export["response_curves"])
    if export.get("holdout_predictions"):
        # The national forecast for each held-out week, so holdout fit can be
        # recomputed, charted and set against a no-media benchmark.
        rows = export["holdout_predictions"]
        band = list(INTERVAL_COLUMNS) if all(c in r for r in rows for c in INTERVAL_COLUMNS) else []
        _write_rows(out / "holdout_predictions.csv", ["date", "actual", "predicted", *band], rows)
    if export.get("response_curve_draws"):
        _write_rows(out / "response_curve_draws.csv",
                    ["channel", "draw", "spend", "incremental_outcome"],
                    export["response_curve_draws"])
    if export.get("interactions"):
        # Estimated by the model (hb): the baseline already excludes them.
        _write_rows(out / "interactions.csv", ["channel_a", "channel_b", "lift", "source"],
                    export["interactions"])
        if export.get("interaction_draws"):
            _write_rows(out / "interaction_draws.csv",
                        ["channel_a", "channel_b", "draw", "lift"], export["interaction_draws"])
    elif supplied is not None:
        _write_rows(out / "interactions.csv", [*INTERACTION_COLUMNS, "source"], supplied)
    if export.get("creative_summary"):
        _write_rows(out / "creative_summary.csv", [
            "creative", "channel", "spend", "incremental_outcome", "roi", "relative_effect",
            "relative_effect_low", "relative_effect_high", "probability_above_channel",
            "estimated_from", "flags"], export["creative_summary"])
    if export.get("creative_attribute_effects"):
        _write_rows(out / "creative_attributes_effects.csv", [
            "attribute", "level", "reference", "effect", "effect_low", "effect_high",
            "probability_above_1"], export["creative_attribute_effects"])
    write_text(out / "model_info.json", json.dumps(info, indent=2) + "\n")
    return out


INTERACTION_COLUMNS = ("channel_a", "channel_b", "lift")


def _read_interactions(src: Path) -> list[dict]:
    """A supplied interactions file's rows, each one's source marked as
    input, or the reason it can't be used."""
    with src.open(newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        rows = [(reader.line_num, r) for r in reader]          # blank lines are skipped, but counted
        header = reader.fieldnames or []
    missing = [c for c in INTERACTION_COLUMNS if c not in header]
    if missing:
        raise UserValueError(
            what=f"{src} has no column {', '.join(missing)}; no export was written.",
            why="an interactions file needs the columns channel_a, channel_b and lift.",
            next_step="add the missing column, with those names in the first row, then run this again.")
    for n, r in rows:
        if not (str(r["lift"] or "").strip() and is_number(r["lift"]) and math.isfinite(float(r["lift"]))):
            raise UserValueError(
                what=(f"{src}: the lift column's value in row {n} (counting the header as row 1) isn't a "
                      f"plain number: \"{r['lift'] or ''}\"; no export was written."),
                why="each pair's lift is taken off the baseline, so it must be a number.",
                next_step="write it like 1234.50 (no thousands separators or symbols), then run this again.")
        r["source"] = r.get("source") or "input"
    return [r for _, r in rows]


OPTIONAL = {"geo", "source", "flags", "estimated_from", "switch_off_outcome",
            "switch_off_roi", "switch_off_mroi"}
# hb (synergy terms) also writes switch-off figures; other engines' own ROI
# already is switch-off ROI, so they leave these columns out.
SWITCH_OFF_COLUMNS = ["switch_off_outcome", "switch_off_roi", "switch_off_mroi"]


def _write_rows(path: Path, header: list[str], rows: list[dict]) -> None:
    if any(r.get("geo") for r in rows):
        header = [*header, "geo"]
    with open_text(path) as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(header)
        for r in rows:
            w.writerow([_fmt(r.get(h, "")) if h in OPTIONAL else _fmt(r[h])
                        for h in header])


def _fmt(v):
    if v is None:
        return ""
    return round(v, 4) if isinstance(v, float) else v


def anomaly_geo_weeks(anomaly_check: str | Path) -> dict[str, list[list[str]]]:
    """The fit config's ``exclude_geo_weeks`` and ``event_geo_weeks`` from the
    anomaly rule's output (business D plan point 1): every week of a low
    event leaves the likelihood; every week of a high event gets its own
    indicator. Read from the rule's output, never from a data card."""
    rule = json.loads(Path(anomaly_check).read_text(encoding="utf-8"))
    out: dict[str, list[list[str]]] = {"exclude_geo_weeks": [], "event_geo_weeks": []}
    for ev in rule.get("events") or []:
        key = {"low": "exclude_geo_weeks", "high": "event_geo_weeks"}.get(ev.get("direction"))
        if key is None:
            raise UserValueError(
                what=f"anomaly event has no direction low/high: {ev!r}.",
                why=("a low event's weeks leave the likelihood and a high event's weeks get "
                     "their own indicator, so each event needs a direction."),
                next_step=('set the event\'s "direction" to "low" or "high" in the anomaly '
                           "check file, or rerun the anomaly check to rewrite it."))
        out[key] += [[w["geo"], w["date"]] for w in ev["weeks"]]
    return out


# ------------------------------------------------- per-chain summary

CHAIN_SUMMARY_NOTE = ("Per-chain means, for telling a stuck chain from competing modes "
                      "(rapid_mmm.knowledge): carryover is the adstock decay's mean per "
                      "channel (averaged over geos where it varies by geo); roi is each "
                      "channel's switch-off ROI over the draws noted in roi_draws; "
                      "log_density is the per-draw log-likelihood or target log-probability "
                      "named in its kind.")


def chain_summary(n_chains: int, channels, *, roi=None, carryover=None,
                  carryover_parameter: str | None = None, log_density=None,
                  log_density_kind: str | None = None, divergences=None,
                  roi_draws: str = "every posterior draw", roi_chain=None) -> dict:
    """A small per-chain block for model_info.json: numbers per chain, no draws.

    Every array has (chain, draw) as its first two axes; a flattened
    chain-major array (``stack(sample=("chain", "draw"))``) is reshaped by
    the caller with ``chains_first``. ``roi`` is (chain, draw, channel), or
    (draws, channel) for a subset of draws with ``roi_chain`` giving each
    draw's chain. ``carryover`` is (chain, draw, channel, ...): trailing axes
    (geo) are averaged. ``log_density`` and ``divergences`` are (chain,
    draw)."""
    import numpy as np

    n = int(n_chains)
    chans = [str(c) for c in channels]

    def check(a, what):
        a = np.asarray(a, dtype=float)
        if a.shape[0] != n:
            raise InternalError(f"{what} has {a.shape[0]} chains, expected {n}")
        return a

    def rnd(v, d):
        v = float(v)
        return round(v, d) if math.isfinite(v) else None

    out: dict = {"n_chains": n, "note": CHAIN_SUMMARY_NOTE}
    if roi is not None:
        r = np.asarray(roi, dtype=float)
        if roi_chain is not None:
            ch = np.asarray(roi_chain, dtype=int)
            means = np.array([r[ch == k].mean(axis=0) if (ch == k).any() else np.full(r.shape[1], np.nan)
                              for k in range(n)])
        else:
            means = check(r, "roi").mean(axis=1)
        out["roi"] = {c: [rnd(v, 4) for v in means[:, j]] for j, c in enumerate(chans)}
        out["roi_draws"] = roi_draws
    if carryover is not None:
        a = check(carryover, "carryover")
        a = a.reshape(n, a.shape[1], a.shape[2], -1).mean(axis=(1, 3))
        out["carryover"] = {"parameter": carryover_parameter,
                            "mean": {c: [rnd(v, 4) for v in a[:, j]] for j, c in enumerate(chans)
                                     if np.isfinite(a[:, j]).any()}}
    if log_density is not None:
        lp = check(log_density, "log_density")
        out["log_density"] = {"kind": log_density_kind,
                              "mean": [rnd(v, 2) for v in lp.mean(axis=1)],
                              "sd": [rnd(v, 2) for v in lp.std(axis=1)]}
    if divergences is not None:
        out["divergences"] = [int(v) for v in check(divergences, "divergences").sum(axis=1)]
    return out


def split_r_hat(a) -> float:
    """The largest split R-hat (Gelman et al.) over a (chain, draw, ...)
    array's trailing elements: each chain is cut in half, and the
    between-half variance is compared with the within-half variance."""
    import numpy as np

    a = np.asarray(a, dtype=float)
    n = a.shape[1] // 2
    halves = np.concatenate([a[:, :n], a[:, n:2 * n]], axis=0)       # (2 * chain, n, ...)
    means = halves.mean(axis=1)
    within = halves.var(axis=1, ddof=1).mean(axis=0)
    between = n * means.var(axis=0, ddof=1)
    var = (n - 1) / n * within + between / n
    with np.errstate(divide="ignore", invalid="ignore"):
        r = np.sqrt(var / within)
    r = r[np.isfinite(r)]
    return float(r.max()) if r.size else float("nan")


def chains_first(a, n_chains: int):
    """A chain-major flattened (chain * draw, ...) array as (chain, draw, ...)."""
    import numpy as np

    a = np.asarray(a)
    if a.shape[0] % int(n_chains):
        raise InternalError(f"{a.shape[0]} draws don't split into {n_chains} chains")
    return a.reshape(int(n_chains), a.shape[0] // int(n_chains), *a.shape[1:])
