"""Experiment calibration config shared by hb and PyMC-Marketing: the lift
tests of the ``calibration`` list and their export record, and (v0.11
phase 2) the in-model ``experiment_calibration`` list and the
``experiment_holdout_overlap`` flag.

Standard library only: hb, PyMC-Marketing and Meridian live in environments
that conflict, so neither exporter may pull the other's library in through
this module (tests/test_experiment_config.py).
"""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Mapping

from .errors import UserValueError
from .export_common import _parse_date

ROI_ONLY_WARNING = (
    "{where} ({channel}) gives an ROI instead of delta_y and sigma, so it is "
    "converted with delta_y = roi x delta_x and sigma = standard_error x "
    "delta_x. That is only right if the ROI was measured on this exact spend "
    "change: on a saturating curve the lift from adding delta_x on top of x "
    "shrinks as x grows, so an ROI measured from zero spend (a holdout test) "
    "overstates the lift at a high x. Prefer the test's own delta_y and sigma.")


def parse_pymc_calibration(tests: list | None) -> tuple[list[dict], list[str]]:
    """Validate the fit config's ``calibration`` list for PyMC-Marketing
    (hb reads the same list).

    PyMC-Marketing calibrates with lift tests on the response curve: at spend
    ``x`` per period, changing spend by ``delta_x`` changed the outcome by
    ``delta_y`` (standard deviation ``sigma``). Each entry needs ``channel``,
    ``x`` and ``delta_x`` from the test, plus either ``delta_y`` and
    ``sigma``, or ``roi`` and ``standard_error`` (converted, with a warning
    about saturation). Optional: ``geo`` (required when the model has geos),
    ``start_date`` and ``end_date`` (recorded only).

    Returns the parsed tests and any warnings.
    """
    if not tests:
        return [], []
    if not isinstance(tests, list):
        raise UserValueError(
            what="the config's calibration must be a list of lift tests",
            why=f"it is a {type(tests).__name__}, not a list.",
            next_step=('write calibration as a list of objects, e.g. [{"channel": ..., '
                       '"x": ..., "delta_x": ..., "delta_y": ..., "sigma": ...}].'))
    out, notes = [], []
    for i, t in enumerate(tests):
        where = f"calibration[{i}]"
        missing = [k for k in ("channel", "x", "delta_x") if k not in t]
        if missing:
            raise UserValueError(
                what=f"{where} is missing {', '.join(missing)}.",
                why=("PyMC-Marketing lift tests need the pre-test spend level x and the "
                     "spend change delta_x from the test."),
                next_step=f"add {', '.join(missing)} to {where}, taken from the test's design.")
        x, dx = float(t["x"]), float(t["delta_x"])
        if x < 0:
            raise UserValueError(
                what=f"{where}.x must be >= 0; it is {x}.",
                why="x is the spend level per period before the test, which can't be negative.",
                next_step=f"set {where}.x to the channel's spend per period before the test.")
        if dx == 0:
            raise UserValueError(
                what=f"{where}.delta_x must not be 0.",
                why="a lift test measures the effect of a spend change, so the change can't be zero.",
                next_step=(f"set {where}.delta_x to the test's spend change per period "
                           "(negative for a cut or go-dark), or remove the test."))
        has_lift = "delta_y" in t or "sigma" in t
        has_roi = "roi" in t or "standard_error" in t
        if has_lift and has_roi:
            raise UserValueError(
                what=f"{where}: give delta_y and sigma, or roi and standard_error, not both.",
                why="the test's result must come from one source, so the two forms can't disagree.",
                next_step=(f"keep delta_y and sigma (preferred) and remove roi and "
                           f"standard_error from {where}, or the other way round."))
        if has_lift:
            if "delta_y" not in t or "sigma" not in t:
                raise UserValueError(
                    what=f"{where} needs both delta_y and sigma; one of them is missing.",
                    why="a lift test needs the measured change in the outcome and its standard deviation.",
                    next_step=f"add the missing one of delta_y and sigma to {where}.")
            dy, sigma, source = float(t["delta_y"]), float(t["sigma"]), "lift"
        elif has_roi:
            if "roi" not in t or "standard_error" not in t:
                raise UserValueError(
                    what=f"{where} needs both roi and standard_error; one of them is missing.",
                    why="an ROI is converted to a lift together with its standard error.",
                    next_step=f"add the missing one of roi and standard_error to {where}.")
            dy = float(t["roi"]) * dx
            sigma = float(t["standard_error"]) * abs(dx)
            source = "roi"
            notes.append(ROI_ONLY_WARNING.format(where=where, channel=t["channel"]))
        else:
            raise UserValueError(
                what=f"{where} needs delta_y and sigma (or roi and standard_error).",
                why="without them the test gives no result to calibrate with.",
                next_step=(f"add the test's measured outcome change delta_y and its standard "
                           f"deviation sigma to {where}."))
        if sigma <= 0:
            raise UserValueError(
                what=f"{where}: sigma (or standard_error) must be positive; it is {sigma}.",
                why="it is the test's uncertainty, and a test is never exact.",
                next_step=f"set {where}'s sigma (or standard_error) from the test's readout.")
        row = {"channel": str(t["channel"]), "x": x, "delta_x": dx, "delta_y": dy,
               "sigma": sigma, "experiment_roi": dy / dx,
               "standard_error": sigma / abs(dx), "input": source}
        if "geo" in t:
            row["geo"] = str(t["geo"])
        for key in ("start_date", "end_date"):
            if key in t:
                row[key] = _parse_date(t[key], f"{where}.{key}")
        if row.get("start_date") and row.get("end_date") and row["start_date"] > row["end_date"]:
            raise UserValueError(
                what=(f"{where} ends before it starts ({row['start_date']} to "
                      f"{row['end_date']})."),
                why="a test's end_date must be on or after its start_date.",
                next_step=f"check {where}.start_date and end_date; they may be swapped.")
        out.append(row)
    return out, notes


def calibration_record(tests: list[dict], notes: list[str] | None = None) -> dict:
    """The export's ``calibration`` block for lift tests, by channel."""
    by_channel: dict[str, list[dict]] = defaultdict(list)
    for t in tests:
        by_channel[t["channel"]].append({k: v for k, v in t.items() if k != "channel"})
    rec = {"method": "Lift tests added with PyMC-Marketing's add_lift_test_measurements",
           "kind": "likelihood", "channels": dict(by_channel)}
    if notes:
        rec["warnings"] = list(notes)
    return rec


def parse_experiment_calibration(tests: list | None, channels) -> list[dict]:
    """In-model experiments: each names a channel, the test's first week
    (``start_date``), its ``weeks`` with the spend change, the
    ``measured_weeks`` its lift covers (from the start, cool-down included),
    the weekly spend change per treated geo (``delta_x``), and the measured
    ``lift`` (total over the treated geos and measured weeks) with its
    ``sigma``. The data's spend in those weeks is the spend with the change;
    the model simulates the test as the data less the change."""
    out = []
    for i, t in enumerate(tests or []):
        where = f"experiment_calibration[{i}]"
        if not isinstance(t, dict):
            raise UserValueError(
                what=f"{where} must be an object; it is a {type(t).__name__}.",
                why="each in-model experiment is described by named fields.",
                next_step=(f'write {where} as {{"channel": ..., "start_date": ..., "weeks": ..., '
                           '"delta_x": {geo: change}, "lift": ..., "sigma": ...}.'))
        for k in ("channel", "start_date", "weeks", "delta_x", "lift", "sigma"):
            if k not in t:
                raise UserValueError(
                    what=f"{where} needs {k!r}.",
                    why=("an in-model experiment needs channel, start_date, weeks, delta_x, "
                         "lift and sigma."),
                    next_step=f"add {k!r} to {where} from the test's design and readout.")
        if t["channel"] not in channels:
            raise UserValueError(
                what=f"{where} names unknown channel {t['channel']!r}.",
                why="the experiment's channel must be one of the model's channels.",
                next_step=(f"use one of {', '.join(map(str, channels))}, or add the channel "
                           "to the config."))
        weeks = int(t["weeks"])
        measured = int(t.get("measured_weeks", weeks))
        if weeks < 1 or measured < weeks:
            raise UserValueError(
                what=(f"{where}: weeks must be >= 1 and measured_weeks >= weeks "
                      f"(weeks {weeks}, measured_weeks {measured})."),
                why=("weeks counts the weeks with the spend change; measured_weeks counts "
                     "those plus any cool-down weeks the lift covers, so it can't be shorter."),
                next_step=(f"set {where}.weeks to the test's length and measured_weeks to the "
                           "weeks its lift was measured over (or leave it out to use weeks)."))
        dx = {str(g): float(v) for g, v in dict(t["delta_x"]).items() if float(v) != 0}
        if not dx:
            raise UserValueError(
                what=f"{where}: delta_x changes no geo's spend (every change is 0).",
                why="the experiment is simulated as the data less the spend change, so it needs one.",
                next_step=(f"set {where}.delta_x to each treated geo's weekly spend change, "
                           "e.g. {\"north\": -1500}."))
        sigma, lift = float(t["sigma"]), float(t["lift"])
        if not (math.isfinite(sigma) and sigma > 0 and math.isfinite(lift)):
            raise UserValueError(
                what=(f"{where}: lift must be finite and sigma positive "
                      f"(lift {lift}, sigma {sigma})."),
                why="lift is the measured effect and sigma its uncertainty, which is never zero.",
                next_step=f"copy {where}'s lift and sigma from the test's readout.")
        out.append({"channel": t["channel"],
                    "start_date": _parse_date(t["start_date"], f"{where}.start_date"),
                    "weeks": weeks, "measured_weeks": measured, "delta_x": dx,
                    "lift": lift, "sigma": sigma,
                    **{k: t[k] for k in ("experiment", "revision") if k in t}})
    return out


def flag(config: Mapping, key: str) -> bool:
    """A true/false config switch, false when absent."""
    v = config.get(key, False)
    if not isinstance(v, bool):
        raise UserValueError(
            what=f"{key} must be true or false, got {v!r}.",
            why="it is a switch, and a text or number value could be read either way.",
            next_step=f"set {key} to true or false (JSON booleans, without quotes), or remove it.")
    return v


def with_experiments(calibration: dict, block: dict) -> dict:
    """The calibration record with the in-model experiments (``block``, from
    either engine's ``experiment_record``) added: the rows under
    ``experiments`` and each test's channel listed as calibrated, so a fit
    calibrated only this way doesn't read "Not calibrated"."""
    if not block:
        return calibration
    out = {**calibration, **block, "kind": "likelihood"}
    channels = {c: list(v) for c, v in (calibration.get("channels") or {}).items()}
    for r in block["experiments"]:
        channels.setdefault(r["channel"], []).append(
            {k: r[k] for k in ("experiment", "revision") if k in r}
            | {"in_model": {k: r[k] for k in ("start_date", "weeks", "measured_weeks",
                                              "measured_lift", "sigma", "predicted_lift")
                            if k in r}})
    out["channels"] = channels
    if not calibration.get("channels"):
        out["method"] = block["experiments_method"]
    return out
