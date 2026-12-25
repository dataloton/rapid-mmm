"""Calibrate every engine from the experiment registry, automatically.

Each fit command calls ``pull`` before fitting. It finds the registry (the
fit config's ``experiments``: a folder, or ``false`` to switch this off;
else ``MMM_EXPERIMENTS``; else ``experiments/`` next to the export folder,
the same workspace the run history uses), keeps the tests that match the
model (its channels, its data's dates and geos, an analysed result, and
methods that didn't disagree), and adds them to the config's own
``calibration`` list in the engine's form:

- Meridian: an ROI prior per test (``roi``, ``standard_error``,
  ``total_spend`` over the test); go-darks only with ``"calibration_method":
  "lift_over_spend"`` named. With ``"calibration_method":
  "experiment_prediction"`` each test instead becomes a converted ROI prior
  (``roi_priors``; the family is ``converted_prior_family``, by default a
  LogNormal with the median exact), scaled by measured / the uncalibrated fit's own
  prediction of that experiment (rapid_mmm.converted_prior; needs numpy).
- PyMC-Marketing and Robyn: lift-test rows (weekly ``x``, ``delta_x``,
  ``delta_y``, ``sigma``); one per treated geo in a geo model, with sigmas
  that together carry the test's information once. With
  ``"calibration_mode": "roas"`` PyMC-Marketing instead gets each test's
  ROAS through ``add_cost_per_target_calibration``.
- hb: the same lift-test rows, plus each registered 2x2 factorial test's
  interaction as a likelihood on its synergy term (``synergy_calibration``).
  With ``"calibration_method": "experiment_likelihood"`` each one-channel
  test instead becomes an in-model experiment (``experiment_calibration``):
  the model simulates the test (its geos, weeks and spend change, through
  its adstock and curve, over the measured weeks) and observes that
  prediction against the measured lift (v0.11 phase 2). PyMC-Marketing
  takes the same switch and the same list, in place of its lift-test rows.

Every standard error is sqrt(se^2 + tau^2): the method's own plus the
placebo check's structural spread. ``stamp`` then writes what was used
(ids, revisions, notes) into the export's ``model_info.json`` as
``calibration_experiments``. Standard library only.
"""

from __future__ import annotations

import csv
import json
import math
import os
from collections.abc import Mapping, Sequence
from pathlib import Path

from . import registry
from .errors import UserFacingError, UserValueError
from .textfiles import write_text

# hb's and PyMC-Marketing's in-model experiment route (calibration_method),
# v0.11 phase 2.
EXPERIMENT_LIKELIHOOD = "experiment_likelihood"


def repo_root(start: Path) -> Path | None:
    """The nearest folder at or above ``start`` holding ``.git`` (a folder,
    or a file in a git worktree)."""
    p = Path(start).resolve()
    for d in (p, *p.parents):
        if (d / ".git").exists():
            return d
    return None


def portable_path(path: str | Path) -> str:
    """A path as an export records it: relative to the repository it sits in,
    with forward slashes, so committed exports name no local folder. A path
    outside any repository is kept as given."""
    p = Path(path)
    root = repo_root(p if p.exists() else p.parent)
    try:
        return p.resolve().relative_to(root).as_posix() if root else str(path)
    except ValueError:
        return str(path)


def registry_folder(config: Mapping, config_dir: Path, out_dir: Path,
                    env: Mapping[str, str] | None = None) -> Path | None:
    setting = config.get("experiments", "auto")
    if setting is False or setting == "off":
        return None
    if isinstance(setting, str) and setting != "auto":
        p = Path(setting)
        return p if p.is_absolute() else Path(config_dir) / p
    env = os.environ if env is None else env
    return registry.registry_dir(env, workspace=Path(out_dir).resolve().parent)


def data_extent(csv_path: Path, date_column: str, geo_column: str | None
                ) -> tuple[tuple[str, str], list[str] | None]:
    """The first and last date in the data, and its geos (None if national)."""
    lo = hi = None
    geos: set[str] = set()
    with open(csv_path, newline="", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            d = r[date_column].strip()[:10]
            lo = d if lo is None or d < lo else lo
            hi = d if hi is None or d > hi else hi
            if geo_column:
                geos.add(r[geo_column].strip())
    if lo is None:
        raise UserValueError(
            what=f"{csv_path} has no rows.",
            why="the data's first and last dates and its geos are read from its rows.",
            next_step="check csv_path in the fit config points at the weekly data, not an empty file.")
    return (lo, hi), (sorted(geos) if geo_column else None)


ON_AIR_WEEKS = 13   # the design tools' history proxy (GeoPanel.on_air_weekly_spend)


def national_weekly_spend(csv_path: str | Path, date_column: str, columns: Sequence[str],
                          before: str, last: int = ON_AIR_WEEKS) -> float:
    """A channel's average weekly spend over its last ``last`` on-air weeks
    before ``before``: ``national_on_air_spend`` without the week count."""
    return national_on_air_spend(csv_path, date_column, columns, before, last)[0]


def national_on_air_spend(csv_path: str | Path, date_column: str, columns: Sequence[str],
                          before: str, last: int = ON_AIR_WEEKS) -> tuple[float, int]:
    """(average weekly spend, on-air weeks averaged): a channel's average weekly spend over its last ``last`` on-air weeks
    before ``before`` (a test's start date), from the fit's own data: every
    row of a week and every one of the channel's ``columns`` added.

    This is the level a national model's lift row sits at (``x``). It
    mirrors how a design reads the treated regions' spend (their average
    over the channel's last 13 on-air weeks), so the two are the same kind
    of figure. An empty or unreadable value in a week it would use is
    refused, never read as 0: the level would be understated.

    The walk back covers only the weeks in the file before ``before``, so
    it stops at the start of the data. With fewer than ``last`` on-air
    weeks there, it averages those it found, and the count it returns says
    how many (``national_levels`` passes a shortfall on as a note).
    """
    weeks: dict[str, float | str] = {}
    with open(csv_path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for row in reader:
            n = reader.line_num   # the file's own line, blank lines counted
            d = (row[date_column] or "").strip()[:10]
            if not d or d >= before or isinstance(weeks.get(d), str):
                continue
            for c in columns:
                raw = (row[c] or "").strip()
                try:
                    v = float(raw)
                    ok = math.isfinite(v) and v >= 0
                except ValueError:
                    ok = False
                if not ok:
                    weeks[d] = (f"{c} has {'an empty value' if not raw else f'the value {raw!r}'} "
                                f"on {d} (row {n})")
                    break
                weeks[d] = weeks.get(d, 0.0) + v
    if not weeks:
        raise UserValueError(
            what=f"the data has no week before the test's start ({before})",
            why="the national level is the channel's spend in the weeks before the test.",
            next_step="fit on data that starts before the test, or leave the test out.")
    on: list[float] = []
    for d in sorted(weeks, reverse=True):
        v = weeks[d]
        if isinstance(v, str):
            raise UserValueError(
                what=v, why="a spend that can't be read is never counted as 0.",
                next_step="fill the value in the data file, then fit again.")
        if v > 0:
            on.append(v)
            if len(on) == last:
                break
    if not on:
        raise UserValueError(
            what=f"{', '.join(columns)} has no spend in any week before the test's start ({before})",
            why="the national level is the channel's average over its on-air weeks before the test.",
            next_step="check the channel's spend columns in the fit config.")
    return sum(on) / len(on), len(on)


def national_levels(records: Sequence[dict], data: Mapping) -> tuple[dict, dict, dict]:
    """({experiment id: national weekly spend before it}, {id: why not},
    {id: note}) for each one-channel test, from ``data`` ({"csv_path",
    "date_column", "columns": {channel: [its spend columns]}}). A national
    figure below the record's own treated spend isn't used: the data and
    the record don't describe the same spend. A test with a "why not" is
    left out of the calibration (``registry.calibration_for``): its row
    would sit at a level known to be wrong. A used figure that averages
    fewer than ON_AIR_WEEKS on-air weeks (the data starts too soon before
    the test) gets a note that says so."""
    found, missing, short = {}, {}, {}
    for r in records:
        ch = r.get("channel")
        if r["design_type"] == "factorial":
            continue
        cols = (data.get("columns") or {}).get(ch)
        if not cols:
            missing[r["id"]] = f"the fit config names no spend column for {ch}"
            continue
        try:
            nx, n_on = national_on_air_spend(data["csv_path"], data["date_column"], cols,
                                             r["start_date"])
        except UserFacingError as e:
            missing[r["id"]] = e.what
            continue
        except (OSError, KeyError) as e:
            missing[r["id"]] = f"the data file couldn't be read for it: {e!r}"
            continue
        x, _ = registry._treated_spend(r, ch)
        treated = sum(x.values())
        if nx < treated * (1 - 1e-9):
            missing[r["id"]] = (f"the data gives {nx:,.0f} a week nationally, below the treated "
                                f"regions' {treated:,.0f} in the record")
            continue
        found[r["id"]] = nx
        if n_on < ON_AIR_WEEKS:
            short[r["id"]] = (
                f"experiment {r['id']}: {ch}'s national weekly spend before the test "
                f"({nx:,.0f}) averages its only {n_on} on-air weeks in the data, not "
                f"{ON_AIR_WEEKS}: the data starts too soon before {r['start_date']}. "
                "A level from so few weeks may not be the test's usual spend.")
    return found, missing, short


def roas_rows(r: dict, geos: Sequence[str] | None) -> list[dict]:
    """PyMC-Marketing cost-per-target rows (as ROAS) for a one-channel test.

    The test's ROAS is its total lift over the spend it changed. A geo
    model gets one row per treated geo, each with sigma * sqrt(k) for k
    rows, so together they carry the test's information once.
    """
    est = r["lift"]
    x, dx = registry._treated_spend(r, r["channel"])
    change = sum(dx.values()) * int(r["weeks"])
    roas = float(est["estimate"]) / change
    sigma = registry.calibration_se(est) / abs(change)
    base = {"channel": r["channel"], "roas": roas, "experiment": r["id"],
            "revision": r["revision"], "start_date": r["start_date"], "end_date": r["end_date"]}
    if geos is None:
        return [{**base, "sigma": sigma}]
    treated = [g for g, v in dx.items() if v != 0]
    k = len(treated)
    return [{**base, "geo": g, "sigma": sigma * math.sqrt(k)} for g in treated]


def model_measures(engine: str, config: Mapping) -> dict:
    """What a fit config says its model explains, to compare with what each
    test measured (``registry.measured_for``): the outcome column, the kind
    Meridian's ``kpi_type`` gives it, the currency (``currency``, or the
    diagnosis block's) and ``data_source`` ("real" or "simulated"). None
    where the config doesn't say. A Meridian model with a revenue per KPI
    column also has ``revenue_per_kpi``: no test calibrates it."""
    kinds = {"revenue": "money", "non-revenue": "count", "non_revenue": "count"}
    source = config.get("data_source")
    if source not in (None, "real", "simulated"):
        raise UserValueError(
            what=f"the fit config's data_source is {source!r}.",
            why="it says whether the data is real or simulated, so a simulated test never "
                "calibrates a model of real data.",
            next_step='set "data_source" to "real" or "simulated", or leave it out.')
    outcome = ((config.get("coord_to_columns") or {}).get("kpi") if engine == "meridian"
               else config.get("target_column"))
    return {"outcome": outcome,
            "outcome_kind": kinds.get(str(config.get("kpi_type") or "").lower()),
            "currency": config.get("currency") or (config.get("diagnosis") or {}).get("currency"),
            "source": source,
            **({"revenue_per_kpi": col} if engine == "meridian" and (col := revenue_per_kpi(config)) else {})}


def revenue_per_kpi(config: Mapping) -> str | None:
    """A Meridian config's column for the revenue of one KPI (one order).
    Meridian then counts orders and gives its ROI in revenue. Tests were
    compared with the count and read as revenue, so an orders test gave an
    ROI too low by the value of an order (docs/DECISIONS.md, 2026-12-24)."""
    return (config.get("coord_to_columns") or {}).get("revenue_per_kpi") or None


def _why_not_calibrated(config: Mapping) -> tuple[str, str]:
    """(why, the step that lets a revenue model be calibrated, or "").
    Meridian ignores the column unless ``kpi_type`` says the KPI isn't
    revenue (2.2.2's InputData; revenue is the default here too)."""
    if model_measures("meridian", config)["outcome_kind"] != "count":
        return ("Meridian ignores that column unless kpi_type says the KPI isn't revenue, so the config doesn't "
                "say clearly what the model's ROI is in.",
                "if the KPI is revenue, remove revenue_per_kpi from coord_to_columns. Otherwise, ")
    kpi = (config.get("coord_to_columns") or {}).get("kpi") or "its KPI"
    return (f"the model counts {kpi} and gives its ROI in revenue, and Rapid MMM doesn't convert a test "
            "between the two yet, so the ROI prior could be too low by the revenue of one KPI."), ""


def refuse_registered_rows(config: Mapping) -> None:
    """Stop a Meridian config with a revenue per KPI column whose own
    ``calibration`` or ``roi_priors`` hold a registered test. Called at the
    pull and where the prior is built, which scripts call on their own. A
    row with no ``experiment`` is its author's own figure, in revenue."""
    col = revenue_per_kpi(config)
    held = {key: [str(t["experiment"]) for t in config.get(key) or []
                  if isinstance(t, Mapping) and t.get("experiment")]
            for key in ("calibration", "roi_priors")} if col else {}
    held = {key: ids for key, ids in held.items() if ids}
    if not held:
        return
    ids = ", ".join(dict.fromkeys(i for v in held.values() for i in v))
    why, first = _why_not_calibrated(config)
    raise UserValueError(
        what=(f"the config's {' and '.join(held)} hold registered test(s) ({ids}) for a model with a "
              f"revenue_per_kpi column ({col})."),
        why=why,
        next_step=f"{first}fit without calibration for now: remove them from {' and '.join(held)}.")


def refusal_note(test_id: str, e: Exception) -> str:
    """A refusal is a one-line note: what happened and why, starting
    "experiment <id>" so grading can tell which test was refused (v0.12:
    the data-history errors didn't name it)."""
    text = f"{e.what} {e.why}" if isinstance(e, UserFacingError) else str(e)
    return text if text.startswith(f"experiment {test_id}") else f"experiment {test_id}: {text}"


def calibration_requested(config: Mapping) -> bool:
    """A config asks for calibration when it names a ``calibration_method``
    or sets ``experiments`` itself (a folder, or ``"auto"`` written out). A
    config without the key also searches the registry (``"auto"`` is the
    default) but doesn't ask, so finding nothing there is quiet."""
    if config.get("calibration_method"):
        return True
    s = config.get("experiments")
    return s is not None and s is not False and s != "off"


def _where_looked(config: Mapping, folder: Path | None, out_dir: Path) -> str:
    s = config.get("experiments", "auto")
    if folder is None:
        return 'nowhere: "experiments" switches the registry off'
    if isinstance(s, str) and s != "auto":
        how = f'the config\'s "experiments" ({s}, relative to the config\'s folder)'
    else:
        how = ('"experiments": "auto", which reads MMM_EXPERIMENTS or else the folder '
               f"experiments/ beside the output folder ({portable_path(out_dir)})")
    return f"{portable_path(folder)}, from {how}"


def pull(engine: str, config: dict, *, config_dir: Path, out_dir: Path, channels: Sequence[str],
         period: tuple[str, str] | None, geos: Sequence[str] | None,
         env: Mapping[str, str] | None = None,
         national: Mapping | None = None) -> tuple[dict, dict]:
    """The config with the registry's matching tests added, and a record of them.

    ``national`` ({"csv_path", "date_column", "columns": {channel: [spend
    columns]}}; ``pull_for_fit`` builds it) is where a national
    PyMC-Marketing model's lift rows read the channel's national weekly
    spend before each test (``national_levels``).

    A config that asks for calibration (``calibration_requested``) and
    finds no usable test stops with an error naming where it looked: a
    calibrated fit must never run uncalibrated in silence. ``"allow_uncalibrated":
    true`` lets it run, with a note in the record (2026-12-11).

    A Meridian config with a revenue per KPI column is never calibrated on
    a registered test (``revenue_per_kpi``): one that asks for it stops."""
    col = revenue_per_kpi(config) if engine == "meridian" else None
    if col:
        refuse_registered_rows(config)
        if calibration_requested(config) and config.get("allow_uncalibrated") is not True:
            why, first = _why_not_calibrated(config)
            raise UserValueError(
                what=("the config asks for calibration, and a Meridian model with a revenue_per_kpi "
                      f"column ({col}) can't be calibrated on a registered test."),
                why=why,
                next_step=(f'{first}fit without calibration for now: set "experiments": false and remove '
                           "calibration_method, if the config has one."))
    folder = registry_folder(config, config_dir, out_dir, env)
    out, record = _pull(engine, config, folder=folder, config_dir=config_dir, channels=channels,
                        period=period, geos=geos, national=national)
    if col and record["notes"] and folder is not None:
        record["notes"].append("The model is fitted without registered tests: none calibrates a "
                               f"Meridian model with a revenue_per_kpi column ({col}) yet. "
                               'Set "experiments": false to leave these notes out.')
    if record["used"] or not calibration_requested(config):
        return out, record
    where = _where_looked(config, folder, out_dir)
    if config.get("allow_uncalibrated") is True:
        record["notes"].append(f"No usable registered test in {where}; fitted uncalibrated "
                               'because the config sets "allow_uncalibrated": true.')
        return out, record
    why = "; ".join(record["notes"]) or "no registered test matches its channels, dates and geos"
    raise UserValueError(
        what=("the config asks for calibration but found no usable registered test. "
              f"Looked in {where}."),
        why=why.rstrip(".") + ".",
        next_step=("point MMM_EXPERIMENTS or the config's \"experiments\" at the registry, or set "
                   '"allow_uncalibrated": true to fit without calibration.'))


def _pull(engine: str, config: dict, *, folder: Path | None, config_dir: Path,
          channels: Sequence[str], period: tuple[str, str] | None,
          geos: Sequence[str] | None, national: Mapping | None = None) -> tuple[dict, dict]:
    record = {"registry": portable_path(folder) if folder else None, "used": [], "notes": []}
    if folder is None:
        record["notes"].append("Registry calibration is switched off in the fit config.")
        return config, record
    records = registry.load_all(folder)
    method = config.get("calibration_method")
    model = model_measures(engine, config)
    if not records:
        # A config that asks for calibration is stopped by pull's shared
        # rule (every engine, the same opt-in), not here.
        return config, record
    # With a revenue per KPI column no test is matched, so there is nothing to convert.
    if engine == "meridian" and method == "experiment_prediction" and not model.get("revenue_per_kpi"):
        return _pull_converted(config, records, config_dir=config_dir, channels=channels,
                               period=period, geos=geos, record=record)
    in_model = engine in ("hb", "pymc") and method == EXPERIMENT_LIKELIHOOD
    mode = EXPERIMENT_LIKELIHOOD if in_model else config.get("calibration_mode", "lift")
    # A national PyMC-Marketing model's lift rows sit at national spend,
    # read from the fit's data for each matching test (the one case where
    # the rows' x is used and the record's own x is the wrong level).
    x_rows = engine == "pymc" and not geos and not in_model and mode != "roas"
    key = "experiment_calibration" if in_model else "calibration"
    given = list(config.get(key) or [])
    already = {t.get("experiment") for t in given if isinstance(t, dict)}
    levels, no_level, few_weeks = {}, {}, {}
    if x_rows and national:
        found, _ = registry.matching(records, list(channels), period, None, model)
        levels, no_level, few_weeks = national_levels(
            [r for r in found if r["id"] not in already], national)
    cal = registry.calibration_for(engine, records, list(channels), period,
                                   list(geos) if geos else None,
                                   meridian_plain=method == registry.PLAIN_ROUTE,
                                   experiment_likelihood=in_model,
                                   national_x_by_test=levels, national_x_missing=no_level,
                                   x_notes=x_rows, own_rows=sorted(a for a in already if a),
                                   model=model)
    out = dict(config)
    if in_model:
        out[key] = given + [t for t in cal["tests"] if t.get("experiment") not in already]
    elif engine == "pymc" and mode == "roas":
        found, _ = registry.matching(records, list(channels), period, list(geos) if geos else None, model)
        roas = []
        for r in found:
            if r["design_type"] != "factorial" and r["id"] not in already:
                roas += roas_rows(r, geos)
        out["roas_calibration"] = list(config.get("roas_calibration") or []) + roas
    else:
        out["calibration"] = given + [t for t in cal["tests"] if t.get("experiment") not in already]
    if cal["synergy"]:
        out["synergy_calibration"] = list(config.get("synergy_calibration") or []) + cal["synergy"]
    record["used"] = cal["used"]
    record["notes"] = cal["notes"] + [few_weeks[u["id"]] for u in cal["used"]
                                      if u["id"] in few_weeks]
    record["mode"] = (mode if engine == "pymc" or in_model
                      else "lift" if engine != "meridian" else "roi_prior")
    return out, record


def _pull_converted(config: dict, records: list[dict], *, config_dir: Path, channels, period,
                    geos, record: dict) -> tuple[dict, dict]:
    """Meridian's converted prior (calibration_method "experiment_prediction"):
    each matching one-channel record, predicted by the uncalibrated fit's
    export (``meridian_fit``), becomes an ROI prior (``roi_priors``) of the
    family ``converted_prior_family`` names (default ``DEFAULT_FAMILY``).
    Needs numpy (rapid_mmm.converted_prior)."""
    from . import converted_prior
    from .results import MMMResults
    from .views import posterior_roi_draws

    if not config.get("meridian_fit"):
        raise UserValueError(
            what='calibration_method "experiment_prediction" needs meridian_fit, which the config doesn\'t set.',
            why=("this route predicts each experiment with the uncalibrated fit and turns the "
                 "result into an ROI prior."),
            next_step=("set meridian_fit to the uncalibrated fit's export folder "
                       "(relative to the config's folder or absolute)."))
    fit = Path(config["meridian_fit"])
    fit = fit if fit.is_absolute() or fit.exists() else Path(config_dir) / fit
    r = MMMResults.load(fit)
    roi = posterior_roi_draws(fit)
    cols = config.get("coord_to_columns") or {}
    found, notes = registry.matching(records, list(channels), period, list(geos) if geos else None,
                                     model_measures("meridian", config))
    # Default: fallback (c), "lognormal_median"; "truncated_normal" stays
    # available, and "lognormal" reproduces v0.10's exports (converted_prior).
    family = config.get("converted_prior_family", converted_prior.DEFAULT_FAMILY)
    if family not in converted_prior.FAMILIES:   # a config error, not a per-test refusal
        raise UserValueError(
            what=f"converted_prior_family {family!r} isn't a known prior family.",
            why="the converted prior is built only in the families listed below.",
            next_step=f"use one of {', '.join(converted_prior.FAMILIES)}, or leave it out for the default.")
    priors, conv, used = [], [], []
    for rec in found:
        if rec["design_type"] == "factorial":
            notes.append(f"experiment {rec['id']} measured an interaction; Meridian has no "
                         "synergy term, so it isn't used.")
            continue
        try:
            hist = converted_prior.region_history(
                config["csv_path"], rec["channel"], rec["geos"]["treatment"], period=r.period,
                geo_col=cols.get("geo", "geo"), date_col=cols.get("time", "date"))
            c = converted_prior.convert(rec, converted_prior.predict_experiment(r, rec, hist),
                                        roi[rec["channel"]],
                                        seed=int(config.get("calibration_seed", 0)),
                                        family=family)
        except ValueError as e:
            notes.append(refusal_note(rec["id"], e))
            continue
        conv.append(c)
        priors.append(converted_prior.calibration_entry(c))
        used.append({"id": rec["id"], "revision": rec["revision"],
                     "design_type": rec["design_type"]})
        spread = registry.spread_note(rec)
        if spread:
            notes.append(spread)
    if not priors:
        # pull's shared rule refuses this (or, with allow_uncalibrated, notes it).
        record["notes"] = (['calibration_method "experiment_prediction": no registered test '
                            "became a converted prior, so the fit would be uncalibrated"]
                           + (notes or ["No test matched the data's channels, dates and geos."]))
        return config, record
    if len({p["channel"] for p in priors}) < len(priors):
        raise UserValueError(
            what="several experiments on one channel became converted priors.",
            why="combining their ratios isn't built.",
            next_step=("keep one experiment per channel for this fit: exclude the others from "
                       "calibration in the registry, or point the config's \"experiments\" "
                       "at a folder holding only the one to use."))
    out = dict(config)
    out["roi_priors"] = list(config.get("roi_priors") or []) + priors
    # The family is stated even when the config leaves it to the default, so
    # an export says which prior it got (v0.10's exports: a LogNormal).
    record.update(used=used, notes=notes, mode="converted_roi_prior",
                  target=converted_prior.TARGET, label=converted_prior.LABEL,
                  predicted_from=portable_path(fit), converted=conv,
                  converted_prior_family=family)
    return out, record


def pull_for_fit(engine: str, config: dict, config_path: Path, out_dir: Path,
                 env: Mapping[str, str] | None = None) -> tuple[dict, dict]:
    """``pull`` with the channels, dates and geos read from the config's data."""
    base = Path(config_path).parent
    csv_path = Path(config["csv_path"])
    if not csv_path.is_absolute() and engine == "hb":
        csv_path = base / csv_path  # hb reads paths relative to its config; the others, as given
    if engine == "meridian":
        cols = config.get("coord_to_columns") or {}
        date_col, geo_col = cols.get("time", "time"), cols.get("geo")
        channels = sorted(set((config.get("media_spend_to_channel") or {}).values())
                          | set((config.get("rf_spend_to_channel") or {}).values()))
    elif engine == "hb":
        date_col, geo_col = config["date_column"], config.get("geo_column")
        channels = sorted(set((config.get("channel_columns") or {}).values())
                          | {p[0] for p in ((config.get("creatives") or {})
                                            .get("spend_columns") or {}).values()})
    else:
        date_col, geo_col = config.get("date_column", "date"), config.get("geo_column")
        channels = sorted(set((config.get("channel_columns") or {}).values()))
    if engine == "robyn":
        geo_col = None  # Robyn fits the national series
    try:
        period, geos = data_extent(csv_path, date_col, geo_col)
    except (OSError, KeyError) as e:
        tried = csv_path if csv_path.is_absolute() else Path.cwd() / csv_path
        relative = ("relative paths in an hb config are read from the config's folder"
                    if engine == "hb" else
                    "relative paths are read from the folder the command runs in, "
                    "not the config's folder")
        if isinstance(e, KeyError):
            raise UserValueError(
                what=(f"the data file {tried} has no column {e.args[0]!r} "
                      "(csv_path in the fit config)."),
                why=(f"the fit reads its first and last dates from {date_col!r}"
                     + (f" and its geos from {geo_col!r}" if geo_col else "")
                     + " to know which experiments fall inside the data."),
                next_step=("set the config's date and geo column names to the file's own "
                           "headers, or point csv_path at the weekly data file.")) from None
        raise UserValueError(
            what=f"can't read the data file {csv_path} (csv_path in the fit config): tried {tried}.",
            why=f"{relative} ({e.strerror or type(e).__name__}).",
            next_step=("give csv_path as the full path to the weekly data file"
                       + (", or correct it relative to the config's folder."
                          if engine == "hb" else ", or run the command from the config's folder."))
        ) from None
    national = None
    if engine == "pymc" and not geo_col:
        columns: dict[str, list[str]] = {}
        for col, ch in (config.get("channel_columns") or {}).items():
            columns.setdefault(ch, []).append(col)
        national = {"csv_path": csv_path, "date_column": date_col, "columns": columns}
    return pull(engine, config, config_dir=base, out_dir=out_dir, channels=channels,
                period=period, geos=geos if geo_col else None, env=env, national=national)


def converted_channels(record: Mapping | None) -> dict:
    """{channel: [entry]} for each experiment a converted ROI prior was built
    from (Meridian's converted route), in the shape ``calibration.channels``
    takes. That route hands Meridian a plain ROI prior, so the model holds no
    calibration outputs to read back and the export's own block was empty
    (business E's calibrated TV was listed as not calibrated).

    The quantiles are computed from the prior's own parameters, never read
    from the record: v0.10 records stored the product draws' quantiles under
    ``prior.q05_q50_q95`` (business E's: median 4.79, while its LogNormal's
    median is 4.09)."""
    from .converted_prior import lognormal_quantiles, truncated_normal_quantiles

    from .export_common import calibration_tests     # a list record (older exports) converted nothing

    out: dict[str, list[dict]] = {}
    for c in calibration_tests(record).get("converted") or []:
        prior = c.get("prior") or {}
        family = prior.get("distribution", "LogNormal")
        if family == "TruncatedNormal":
            q = truncated_normal_quantiles(*(float(prior[k]) for k in ("loc", "scale", "low", "high")))
        elif "mu" in prior and "sigma" in prior:
            q = lognormal_quantiles(float(prior["mu"]), float(prior["sigma"]))
        else:
            q = None
        out.setdefault(str(c["channel"]), []).append({
            "experiment": c.get("experiment"), "revision": c.get("revision"),
            "converted_prior": {"distribution": family,
                                "q05_q50_q95": [round(v, 6) for v in q] if q else None},
            "label": c.get("label")})
    return out


def with_converted(calibration: Mapping | None, record: Mapping | None) -> dict | None:
    """``calibration`` with each converted channel the engine's own block
    doesn't already list added (``converted_channels``); None when there is
    neither. A block with ordinary lift tests for other channels keeps them."""
    conv = converted_channels(record)
    if not conv:
        return dict(calibration) if isinstance(calibration, Mapping) else calibration
    cal = dict(calibration) if isinstance(calibration, Mapping) else {}
    channels = dict(cal.get("channels") or {})
    for ch, entries in conv.items():
        channels.setdefault(ch, entries)
    cal["channels"] = channels
    return cal


def stamp(out_dir: str | Path, record: Mapping) -> None:
    """Write the registry calibration record into the export's model_info.json.
    Each converted ROI prior's channel is added to ``calibration.channels``
    when the engine's own block doesn't list it (``with_converted``)."""
    p = Path(out_dir) / "model_info.json"
    if not p.exists():
        return
    info = json.loads(p.read_text(encoding="utf-8"))
    info["calibration_experiments"] = dict(record)
    if converted_channels(record):
        info["calibration"] = with_converted(info.get("calibration"), record)
    write_text(p, json.dumps(info, indent=2) + "\n")


def describe(record: Mapping) -> str:
    used = record.get("used") or []
    if not used:
        return "No registered experiments matched this model."
    ids = ", ".join(f"{u['id']} (rev {u['revision']})" for u in used)
    return f"Calibrated with {len(used)} registered experiment(s): {ids}."
