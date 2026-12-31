"""Evidence grades on real exports (Phase 3): build each component's input
from committed outputs and grade every model x channel with ``grades``.

Reads, per dataset: each model's export (``model_info.json`` health and
per-chain block, ROI and its interval), ``diagnose_data`` on the dataset's
diagnosis config (identifiability, collinearity, confounding with Shapley
mediator shares, readout checks), the experiment registry, and the
knowledge-base entries' ``grade_cap``. It never reads ``truth.json`` or
``test_truth.json``: grades must be computable for a real client. The truth
is used only afterwards, by ``scripts/validate_grades.py``.

The rules and thresholds are in docs/fitting_plans/phase3_evidence.md
(approved 2026-12-10).
"""

from __future__ import annotations

import json
import math
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Mapping

from . import grades, knowledge, outcomes, prior_sensitivity, regions, registry
from .errors import UserFileNotFoundError, UserValueError
from .health_rules import holdout_label, sampler_checks
from .textfiles import write_text

RULES = "docs/fitting_plans/phase3_evidence.md (approved 2026-12-10; round 2 decisions 2026-12-10)"
MEDIATOR_SHARE = 0.20            # decision 10
_ORDER = {"PASS": 0, "REVIEW": 1, "FAIL": 2}


def _comp(level, reason: str, **value) -> dict:
    return {"level": level, "reason": reason, **({"value": value} if value else {})}


def raw_health(results) -> dict:
    """A model's health as the grades use it. ``status`` is the sampler's
    alone, for the convergence part of a grade; ``failed`` and ``unknown``
    come from the one verdict, and ``summary`` says why."""
    h = results.judged_health()
    # A model fitted on the wrong regions fails however well it sampled.
    checks = sampler_checks(h) + [c for c in h.get("checks") or [] if c.get("name") == regions.CHECK]
    status = max((c["status"] for c in checks), key=_ORDER.get) if checks else None
    verdict = results.model_health().get("verdict")
    return {"status": status, "verdict": verdict,
            "failed": status == "FAIL" or verdict == "Not reliable",
            # v0.12: no diagnostics to judge is not healthy; out of every pool.
            "unknown": verdict == "Unknown",
            "max_r_hat": h.get("max_r_hat"), "divergences": h.get("divergences"),
            "draws": h.get("draws"), "min_ess_bulk": h.get("min_ess_bulk"),
            "identified_r_hat": h.get("identified_r_hat"),
            "checks": {c["name"]: c["status"] for c in checks},
            "summary": h.get("summary")}


def _check(diag: Mapping, name: str) -> dict:
    return next((c for c in diag["checks"] if c["check"] == name), {"details": {}, "status": None})


def pair_correlations(diag: Mapping) -> dict[str, dict[str, float]]:
    """Raw within-region spend correlations of diagnose_data's correlated
    pairs (|r| >= 0.5 within regions or 0.6 nationally), symmetric, keyed
    by channel: the input carryover_swap reads."""
    out: dict[str, dict[str, float]] = {}
    for q in (_check(diag, "collinearity.pairs").get("details") or {}).get("pairs") or []:
        if q.get("raw"):
            r = float(q["raw"]["within_geo"])
            out.setdefault(q["a"], {})[q["b"]] = r
            out.setdefault(q["b"], {})[q["a"]] = r
    return out


def swap_pairs(diag: Mapping, model_infos: Mapping[str, Mapping]) -> dict[frozenset, list[str]]:
    """Pairs on which the carryover_swap signal fires, with the graded models
    it fires in (round 2, R3)."""
    from .knowledge import signals

    corr = pair_correlations(diag)
    out: dict[frozenset, list[str]] = {}
    for m, mi in model_infos.items():
        chans = ((mi.get("chains") or {}).get("carryover") or {}).get("mean") or {}
        res = signals.carryover_swap(mi, {"correlation": {"within_geo": corr}},
                                     column_of={c: c for c in chans})
        for s in (res.get("values") or {}).get("swaps") or [] if res.get("fired") else []:
            out.setdefault(frozenset(s["pair"]), []).append(m)
    return out


def flagged_pair(q: Mapping, swaps: Mapping[frozenset, list], one_series: bool = False) -> str | None:
    """Why a diagnose_data pair counts as flagged under R3, or None: its
    within-region correlation after carryover is at least 0.7 and the regions
    can't separate it, or the carryover_swap signal fires on it.
    ``one_series``: the data have one region or none, so none is named."""
    why = []
    r = abs(float((q.get("after_carryover") or {}).get("within_geo") or 0.0))
    if r >= grades.PAIR_AFTER_CARRYOVER_R and q.get("regions_cannot_separate"):
        why.append(f"r {r:.2f} after carryover" if one_series else
                   f"r {r:.2f} within regions after carryover, and the regions can't separate it")
    models = swaps.get(frozenset((q["a"], q["b"])))
    if models:
        why.append("carryover swaps between chains in " + ", ".join(models))
    return "; ".join(why) or None


def data_flags(diag: Mapping, swaps: Mapping[frozenset, list] | None = None) -> dict:
    """Per channel, what diagnose_data flagged, and the KB entries (with
    their grade caps) that name it. The collinear-pair entry fires only for
    a channel in a flagged pair (round 2, R3); its other correlated pairs
    are listed as notes, with no cap."""
    d = lambda n: _check(diag, n).get("details") or {}
    pairs = d("collinearity.pairs").get("pairs") or []
    swaps = swaps or {}
    vif_pairs = "vif-passes-but-pairs-are-inseparable" in (_check(diag, "collinearity.pairs").get("entries") or [])
    out: dict[str, dict] = {}
    one = diag["data"].get("geos") == 1        # national data, or a file with one region
    for ch in diag["data"]["channels"]:
        mine = [q for q in pairs if ch in (q["a"], q["b"])]
        partners = sorted({q["b"] if q["a"] == ch else q["a"] for q in mine})
        flagged = {(q["b"] if q["a"] == ch else q["a"]): flagged_pair(q, swaps, one) for q in mine}
        flagged = {p: w for p, w in sorted(flagged.items()) if w}
        cv = d("identifiability.within_region").get("within_geo_cv", {}).get(ch)
        out[ch] = {"on_air_share": d("identifiability.weeks_on_air").get("on_air_share", {}).get(ch),
                   "within_geo_cv": None if cv is None or cv != cv else cv,
                   "one_series": one,
                   "pairs": partners, "flagged_pairs": flagged,
                   "unflagged_pairs": [p for p in partners if p not in flagged],
                   "curve_identifiable": ch not in d("identifiability.spend_levels").get("flagged", []),
                   "entries": []}
        if ch in d("identifiability.flight_timing").get("flagged", []):
            out[ch]["entries"].append(("flighted-channels-run-in-high-weeks", "flights in high-sales weeks"))
        if flagged:
            out[ch]["entries"].append(("collinear-channels-swap-a-brand-effect",
                                       "flagged pair with " + "; ".join(f"{p} ({w})" for p, w in flagged.items())))
        if partners:
            if vif_pairs:
                out[ch]["entries"].append(("vif-passes-but-pairs-are-inseparable",
                                           "VIF passes but the pair is inseparable"))
        if ch in d("confounding.demand_following").get("flagged", []):
            out[ch]["entries"].append(("demand-following-channel-over-credited", "spend follows demand"))
    return out


def mediator_entries(diag: Mapping, model_controls) -> dict[str, list]:
    """Channels explaining at least 20% of a flagged control's explained
    variance (Shapley), for controls this model uses (decision 10)."""
    det = _check(diag, "confounding.mediators").get("details") or {}
    out: dict[str, list] = {}
    for ctrl, sh in (det.get("mediator_shares") or {}).items():
        if ctrl not in model_controls:
            continue
        for ch, s in sh["share"].items():
            if s >= MEDIATOR_SHARE:
                out.setdefault(ch, []).append(
                    ("control-is-a-mediator", f"{s:.0%} of {ctrl}'s explained variance ({sh['method']})"))
    return out


Z90 = 1.6448536269514722


def prior_part(results, model_info: Mapping, ch: str, *, robyn: bool = False,
               seed: int | str = grades.BOOTSTRAP_SEED) -> dict:
    """Identifiability's prior part: log-scale contraction of the channel's
    ROI from the export's ``prior_roi`` block (approved 2026-12-10). The
    prior width comes from the LogNormal sigma where the export records the
    ROI prior as LogNormal, else from the prior draws. A posterior median
    outside the prior's central 90% is a note only."""
    if robyn:
        return {"level": None, "reason": "Robyn has no prior"}
    block = model_info.get("prior_roi")
    if not block:
        return {"level": None, "reason": "no prior ROI draws in this export"}
    # Round 2 (R4): the posterior side is the block's own 1,000 draws; the
    # export's draws (200) are below the minimum.
    post = ((block.get("posterior") or {}).get(ch)) or results.roi_draws(ch)
    lognormal = (block.get("roi_prior") or {}).get(ch)
    draws = (block.get("channels") or {}).get(ch) or []
    by_sigma = bool(lognormal and lognormal.get("distribution") == "LogNormal")
    need = grades.CONTRACTION_MIN_DRAWS
    short = [f"{len(post)} posterior draws"] if len(post) < need else []
    if not by_sigma and len(draws) < need:
        short.append(f"{len(draws)} prior draws")
    if short:
        return {"level": None, "reason": f"contraction needs {need:,} draws; the export has "
                + " and ".join(short) + " (re-export it)", "posterior_draws": len(post),
                "prior_draws": len(draws)}
    try:
        if by_sigma:
            sigma = float(lognormal["sigma"])
            c = grades.log_contraction(post, prior_log_sigma=sigma)
            lo = math.exp(lognormal["mu"] - Z90 * sigma)
            hi = math.exp(lognormal["mu"] + Z90 * sigma)
            width_from = "the LogNormal prior's sigma"
            levels = grades.bootstrap_contraction_levels(post, prior_log_sigma=sigma, seed=seed)
        else:
            c = grades.log_contraction(post, prior=draws)
            lo, hi = grades._quantile(draws, 0.05), grades._quantile(draws, 0.95)
            width_from = f"{len(draws)} prior draws"
            levels = grades.bootstrap_contraction_levels(post, prior=draws, seed=seed)
    except ValueError as e:
        return {"level": None, "reason": f"contraction not computable: {e}"}
    med = grades._quantile(post, 0.5)
    level = grades.contraction_level(c)
    out = {"level": level, "contraction": round(c, 4),
           "prior_width_from": width_from, "prior_90": [lo, hi], "posterior_median": med,
           "posterior_draws": len(post), "prior_draws": len(draws),
           "bootstrap": {"resamples": len(levels), "seed": str(seed),
                         "levels": {g: levels.count(g) for g in grades.GRADES if g in levels}},
           "_levels": levels}
    if not lo <= med <= hi:
        out["note"] = "the data disagree with the prior: the posterior median is outside its central 90%"
    if c < grades.WIDER_THAN_PRIOR:
        out["wider_than_prior"] = {
            "id": "posterior-wider-than-prior",
            "why": f"contraction {c:.2f} is below {grades.WIDER_THAN_PRIOR}: the posterior's 90% log "
                   "width exceeds the prior's (a prior-data conflict or a heavy-tailed likelihood)"}
    return out


_NOTE_TEST = re.compile(r"^experiment ([^\s:(]+)")


def refused_in_calibration(model_info: Mapping) -> set[str]:
    """The registry tests the fit's calibration matched but didn't use: each
    refusal note starts "experiment <id>" (calibrate.refusal_note and
    registry.matching). Tests it used are never in the set."""
    cal = calibration_record(model_info)
    used = {u.get("id") for u in cal.get("used") or []}
    found = {m.group(1) for n in cal.get("notes") or [] if (m := _NOTE_TEST.match(str(n)))}
    return found - used


def calibration_record(model_info: Mapping) -> dict:
    """The fit's registry calibration record. When a re-export couldn't
    carry it (``calibration_unknown``), the replaced export's record: the
    model may be calibrated on those tests, so it is graded as if it were,
    never as uncalibrated (v0.12). Either form of the record, a list
    (older exports) or a dict, comes back as a dict (``calibration_tests``)."""
    from .export_common import calibration_tests

    own = model_info.get("calibration_experiments")
    if own:
        return calibration_tests(own)
    return calibration_tests(((model_info.get("calibration_unknown") or {}).get("previous") or {})
                             .get("calibration_experiments"))


def readout_checks(diag: Mapping) -> dict[str, dict]:
    return {c["check"].split(".", 1)[1]: c for c in diag["checks"] if c["check"].startswith("experiments.")}


def has_result(rec: Mapping) -> bool:
    """A registry record with a measured result: a lift, or a factorial's
    interaction. A planned test has neither."""
    return "lift" in rec or "interaction" in rec


def planned_note(records) -> str | None:
    """The answer's line for registered tests with no result yet, or None."""
    ids = sorted(r["id"] for r in records if not has_result(r))
    if not ids:
        return None
    return (f"{len(ids)} planned test{'s' if len(ids) > 1 else ''} not graded yet: no results "
            f"({', '.join(ids)}).")


def set_aside_reason(records, ch: str) -> str | None:
    """Why the channel's test answer reads "Set aside", or None. Only when
    every test on the channel was set aside by a person: a planned test, a
    factorial or a creative swap (set aside by the registry's own rule, so
    re-reading it can't help) keeps the ordinary answer. The words come from
    the record's facts, never its note: notes are the analyst's record and
    can cite the answer key or a person (as business E's do)."""
    on = [r for r in records if r.get("channel") == ch or ch in (r.get("channels") or [])]
    if not on or any(not r.get("exclude_from_calibration") or r.get("exclude_from_calibration") == registry.SWAP_REASON
                     or r.get("design_type") == "factorial" for r in on):
        return None
    out = []
    for r in on:
        ci = (r.get("lift") or {}).get("ci") or []
        zero = len(ci) == 2 and None not in ci and ci[0] < 0 < ci[1]
        # Two facts, each its own sentence (0.12.1): the test didn't adjust
        # the models, and (when it holds) its range includes zero. Shown
        # after the answer word: "Set aside: test x wasn't used to ...".
        out.append(f"test {r['id']} wasn't used to adjust the models"
                   + (". Its result's 90% range includes zero" if zero else ""))
    return "; ".join(out)


TOO_IMPRECISE = "validated readout, too imprecise to confirm the model"
NO_DIRECTION = "validated readout, but the model predicts no clear effect for this test"
FLAGGED = "readout flagged for review"
NOT_INDEPENDENT = "; the model was calibrated on it, so the match is not independent"
CANT_COUNT = "a test that can't count: "
# What stops a test from counting for or against a model (docs/DECISIONS.md,
# 2026-12-24): these and nothing else. That calibration refused a test is
# never one: some refusals happen because the test disagrees with the model,
# and that test must still be able to give D.
TEST_FAULTS = {"outcome": "it measured another outcome than the model explains",
               "currency": "it is in another currency than the model",
               "methods_disagree": "its two analysis methods disagree",
               "failed_checks": "its analysis failed its own checks"}


def model_explains(fit_cfg: Mapping, diagnosis_cfg: Mapping) -> dict:
    """The outcome and currency a model explains, from its own fit config as
    calibration reads them (``calibrate.model_measures``); the diagnosis
    config's currency when the fit config names none. One difference: a
    Meridian model with a revenue per KPI explains revenue, whatever its KPI
    counts, because that is what its export and its predictions are in.
    Calibration refuses every test for such a model (docs/DECISIONS.md,
    2026-12-24); the grades still compare them."""
    from .calibrate import model_measures
    cfg = {k: v for k, v in fit_cfg.items() if k != "data_source"}      # not compared here
    out = model_measures("meridian" if "coord_to_columns" in cfg else "", cfg)
    if (cfg.get("coord_to_columns") or {}).get("revenue_per_kpi"):
        out.update(outcome="revenue", outcome_kind="money")
    return {**out, "currency": out["currency"] or diagnosis_cfg.get("currency")}


def test_faults(rec: Mapping, model: Mapping) -> list[str]:
    """The TEST_FAULTS a registered test has, for a model that explains
    ``model`` (``model_explains``). What can't be compared isn't a fault."""
    found = {"outcome": registry.outcome_mismatch(rec, model),
             "currency": registry.currency_mismatch(rec, model),
             "methods_disagree": (rec.get("analysis") or {}).get("verdict") == "disagree",
             "failed_checks": registry.placebo_problems(rec) or registry.synthetic_control_problems(rec)[0]}
    return [code for code in TEST_FAULTS if found[code]]


test_faults.__test__ = False          # not a test, whatever pytest makes of the name


def experiment_component(results, model_info: Mapping, ch: str, records, checks: Mapping,
                         weekly_csv: str | Path | None, geo_col: str, date_col: str,
                         *, model: Mapping | None = None) -> tuple[dict, bool]:
    """Experiment backing for one channel (decisions 11 and 14). Returns the
    component and whether a validated readout contradicts the model.
    ``model``: what it explains (``model_explains``), to find tests that
    measured something else."""
    from . import converted_prior
    from .analysis import planned_weeks

    recs = [r for r in records if r.get("channel") == ch and r.get("design_type") != "factorial"
            and not r.get("exclude_from_calibration")]
    excluded = [r["id"] for r in records if r.get("channel") == ch and r.get("exclude_from_calibration")]
    # A planned test (design_experiment's register_as) has no lift until it
    # is analysed: nothing to grade yet, and named, never skipped silently
    # (0.12.1: it raised a KeyError). grade_dataset names them in the answer.
    planned = [r["id"] for r in recs if not has_result(r)]
    recs = [r for r in recs if has_result(r)]
    if not recs:
        why = "no experiment on the channel" + (f" (excluded from calibration: {', '.join(excluded)})"
                                                 if excluded else "")
        if planned:
            why = f"no experiment result on the channel: {', '.join(planned)} planned, no result yet"
        return _comp(None, why), False
    used = {u.get("id") for u in calibration_record(model_info).get("used") or []}
    refused = refused_in_calibration(model_info)
    rows, level, contradicted = [], None, False
    for rec in recs:
        chk, lift = checks.get(rec["id"], {}), rec["lift"]
        validated = chk.get("status") == "pass"
        faults = test_faults(rec, model or {})
        if faults:
            rows.append({"id": rec["id"], "level": None, "validated": validated,
                         "readout_check": chk.get("status"), "estimate": lift["estimate"], "se": lift["se"],
                         "used_in_calibration": rec["id"] in used, "cant_count": faults,
                         "reason": "; ".join(CANT_COUNT + TEST_FAULTS[code] for code in faults)})
            continue
        try:
            hist = converted_prior.region_history(weekly_csv, ch, rec["geos"]["treatment"],
                                                  period=results.period, geo_col=geo_col, date_col=date_col)
            # The weeks the lift covers, a cool-down recorded on its own included.
            pred = converted_prior.predict_experiment(results, {**rec, "measured_weeks": planned_weeks(rec)}, hist)
        except (ValueError, KeyError, OSError) as e:
            rows.append({"id": rec["id"], "level": None, "reason": f"no prediction: {e}"})
            continue
        # One error for A and for D: the total one calibration uses, and the
        # record's own range where that is wider.
        est, se = float(lift["estimate"]), registry.calibration_se(lift)
        recorded = (lift.get("ci") or (), float(lift.get("ci_level") or grades.CONTRADICTION_LEVEL))
        test = grades.contradiction(est, se, pred, recorded=recorded)
        clear = grades.lift_is_clear(est, se, pred, recorded=recorded)
        lv = grades.experiment_level(validated=validated, contradicts=test["contradicts"], clear=clear)
        contradicted |= validated and test["contradicts"]
        rows.append({"id": rec["id"], "level": lv, "validated": validated,
                     "readout_check": chk.get("status"), "estimate": lift["estimate"], "se": lift["se"],
                     "predicted_q05_q95": [grades._quantile(pred, 0.05), grades._quantile(pred, 0.95)],
                     "difference_90": test["interval"], "contradicts": test["contradicts"],
                     "used_in_calibration": rec["id"] in used})
        if lift.get("structural_sd"):           # the error both reads used, with the spread between places
            rows[-1]["calibration_se"] = se
        if "interval_recorded" in test:         # the recorded range decided
            rows[-1]["difference_90_recorded"] = test["interval_recorded"]
            rows[-1]["range_90"] = list(grades.measured_range(est, se, recorded))
        # Only when refused, so older grades files stay as written. A model with a
        # revenue_per_kpi column refuses every test, noted in its export or not.
        if rec["id"] in refused or (model.get("revenue_per_kpi") and rec["id"] not in used):
            rows[-1]["calibration_refused"] = True
        if validated and lv == "B":     # says nothing either way: it doesn't lower what another test confirms
            lo, hi = grades.measured_range(est, se, recorded)
            sure = lo > 0 or hi < 0
            rows[-1]["no_direction" if sure and not grades.predicts_direction(pred) else "too_imprecise"] = True
            plain = grades.measured_range(est, se)
            # Only the recorded range includes zero.
            if not sure and (plain[0] > 0 or plain[1] < 0):
                rows[-1]["range_90"] = [lo, hi]
            continue
        level = grades.worst([level, lv]) if lv else level

    def some(key: str) -> bool:
        return any(r.get(key) for r in rows)

    # A test that can't count is what there is to fix, unless another test
    # confirms the model or contradicts it.
    if some("cant_count") and level not in ("A", "D"):
        why = dict.fromkeys(w for r in rows if r.get("cant_count") for w in r["reason"].split("; "))
        return _comp("C", "; ".join(why), records=rows), contradicted
    # The reason and the calibration note come from the tests that set the level.
    deciding = [r for r in rows if r["level"] == level and not (r.get("too_imprecise") or r.get("no_direction"))] \
        if level else []
    if level in (None, "B") and not any(r["level"] == "A" or r["readout_check"] in ("warn", "fail")
                                        for r in rows if r["level"]):
        if some("too_imprecise"):
            return _comp("B", TOO_IMPRECISE, records=rows), contradicted
        if some("no_direction"):
            return _comp("B", NO_DIRECTION, records=rows), contradicted
    if level is None:
        reasons = "; ".join(r.get("reason") or "a flagged readout outside the prediction can't contradict"
                            for r in rows)
        return _comp(None, reasons, records=rows), contradicted
    reason = ("validated readout" if any(r.get("validated") for r in deciding) else FLAGGED) \
        + (NOT_INDEPENDENT if any(r.get("used_in_calibration") for r in deciding) else "")
    return _comp(level, reason, records=rows), contradicted


def converted_prior_median(prior: Mapping) -> float:
    """A converted ROI prior's median: a LogNormal's exp(mu); a truncated
    Normal's own 50th percentile as recorded (not exp(loc), not loc)."""
    if prior["distribution"] == "LogNormal":
        return math.exp(prior["mu"])
    return float(prior["q05_q50_q95"][1])


PRIOR_CHECK = "prior_check.json"
PRIOR_GATE_ENTRY = "priors-imply-absurd-media-share"


def prior_check(export: str | Path) -> dict | None:
    """The export's prior predictive check (prior_check.json, written by the
    hb and PyMC-Marketing exporters from 0.12.1) judged by the knowledge
    entry's own thresholds, or None when the export has none, or one that
    gives no number: a PyMC-Marketing fit before 0.12.4 wrote that when its
    data had a gap (issue 171)."""
    from . import knowledge
    path = Path(export) / PRIOR_CHECK
    if not path.is_file():
        return None
    report = json.loads(path.read_text(encoding="utf-8"))
    entry = knowledge.get(PRIOR_GATE_ENTRY)
    res = knowledge.check(entry, report)
    # A file without gate.media_share.ci, or with NaN there, isn't a check.
    if not res["applicable"] or not all(map(math.isfinite, res["values"]["media_share_ci"])):
        return None
    th = entry["symptom"]["thresholds"]
    return {"file": PRIOR_CHECK, "media_share_ci": res["values"]["media_share_ci"],
            "low": th["low"], "high": th["high"], "fired": bool(res["fired"]), "detail": res["detail"]}


def start_fix(results, model_info: Mapping, export: str | Path) -> str | None:
    """The step for a model whose starting assumptions fail the check (issue
    175): the settings that start each channel from its return, or why there
    is none yet: it explains a count, or those settings don't pass on its data
    either, as its export says from 0.12.4. None, for the general step, when
    nothing shows that they are enough: the model has spreads of its own, which
    the step doesn't name, or a curve they aren't made for, it starts there
    already, or its export or its outcome's label doesn't say. Only hb's setting
    is named without that answer, for an export from before 0.12.4."""
    if outcomes.says_count(results):
        return grades.FIX_START_COUNT
    if not results.money_outcome:
        return None
    pymc = grades.engine_family(results.engine) == "pymc"
    with_them = json.loads((Path(export) / PRIOR_CHECK).read_text(encoding="utf-8")).get("with_effect_prior_roi")
    if with_them is None and pymc:             # exported without the fit's config, or before 0.12.4
        return None
    if with_them:
        if with_them["own_spreads"] or with_them["passed"] is None:
            return None
        if not with_them["passed"]:
            return grades.FIX_START_KEPT if with_them["in_use"] else grades.FIX_START_EITHER
    notes = model_info.get("notes") or {}
    plan = notes.get("plan_options") or {}
    if plan.get("effect_prior") != "default":
        return None
    if pymc:
        return grades.FIX_START_PYMC
    curve = (notes.get("model_version") or {}).get("parameterisation", "half_saturation")
    return grades.FIX_START if curve == "half_saturation" else None


def model_entries(name: str, results, model_info: Mapping, channels, uncalibrated=None,
                  prior_gate: Mapping | None = None) -> dict[str, list]:
    """KB entries read from the model's own outputs, per channel.
    ``prior_gate``: the export's prior check (``prior_check``); media's share
    is model-wide, so when it fires the entry applies to every channel."""
    from .knowledge import signals

    out: dict[str, list] = {}
    if prior_gate and prior_gate["fired"]:
        for ch in channels:
            out.setdefault(ch, []).append((PRIOR_GATE_ENTRY, prior_gate["detail"]))
    sc = signals.split_chains(model_info)
    if sc["fired"]:
        named = list((sc["values"].get("roi_by_chain") or {})) or list(channels)
        for ch in named:
            out.setdefault(ch, []).append(("stuck-chain-or-competing-modes", sc["detail"]))
    cal = calibration_record(model_info) or None
    ct = signals.calibration_targets_switch_off(cal)
    if ct["fired"]:
        for conv in cal.get("converted") or []:
            if conv.get("experiment") in ct["values"]["go_dark_experiments"]:
                out.setdefault(conv["channel"], []).append(("calibration-must-target-the-experiment", ct["detail"]))
    if uncalibrated is not None and cal and cal.get("converted"):
        shifts = {c["channel"]: {"before": uncalibrated.channel_roi(c["channel"])["roi"],
                                 "after": results.channel_roi(c["channel"])["roi"],
                                 "prior_median": converted_prior_median(c["prior"])}
                  for c in cal["converted"]
                  # Only a channel both fits have can be compared: a pair
                  # without it stopped grading with "Unknown channel" (0.12.4).
                  if c["channel"] in uncalibrated.channels and c["channel"] in results.channels
                  and c.get("prior", {}).get("distribution") in ("LogNormal", "TruncatedNormal")}
        po = signals.prior_overridden(shifts)
        if po["fired"]:
            for ch, m in po["values"]["move_share"].items():
                if m < 0.25:
                    out.setdefault(ch, []).append(("prior-cant-override-confounded-evidence", po["detail"]))
    return out


DIAGNOSIS_DATA_UNCHECKED = "the export records no data fingerprint, so its data couldn't be matched to the diagnosis config's"


def check_diagnosis_data(weekly: Path | None, loaded: Mapping) -> list[str]:
    """Grades put the data checks of the diagnosis config's CSV beside the
    models' results, so that file must be the data the models were fitted
    on (v0.12 audit, item 35: nothing checked it). A model matches when the
    file is the one it read, the source of its checked derivation, or the
    source of its checked preprocessing. Stops on a mismatch, as the report
    does; returns the models that record no fingerprint (not checked)."""
    from .compare import same_data_fingerprint
    from .export_common import data_fingerprint

    if weekly is None or not Path(weekly).exists():
        return sorted(loaded)
    w = data_fingerprint(weekly)
    other, unknown = {}, []
    for m, r in loaded.items():
        own = r.data_fingerprint or {}
        fp = same_data_fingerprint(r) or {}
        p = r.data_preprocessing
        prepared = p.derived_from.get("sha256") if p is not None and p.checked else None
        if not own.get("sha256") and not fp.get("sha256"):
            unknown.append(m)
            continue
        if w["sha256"] not in (own.get("sha256"), fp.get("sha256"), prepared):
            name = fp.get("file") or own.get("file") or "another file"
            sha = fp.get("sha256") or own.get("sha256")
            other[m] = name + (f" (another version, {sha[:12]})" if name == w["file"] else "")
    if other:
        raise UserValueError(
            what=(f"the diagnosis config's data ({w['file']}) isn't the data the models were fitted on: "
                  + "; ".join(f"{m} was fitted on {f}" for m, f in other.items()) + "."),
            why=("grades combine the data checks of that file with the models' results, so the checks "
                 "would describe other data than the models read."),
            next_step=("point the diagnosis config's csv_path at the data file the models were fitted on, "
                       "or grade models fitted on this file."))
    return sorted(unknown)


def experiments_folder(diagnosis_config: str | Path, experiments: str | Path | None = None,
                       env: Mapping[str, str] | None = None) -> tuple[Path | None, str]:
    """The registry grading reads, and where it looked: the folder given,
    else the experiment tools' registry (``registry.registry_dir``) for the
    models folder two levels above the diagnosis config: ``MMM_EXPERIMENTS``
    when set, the user folder's registry for a packaged sample (0.12.1:
    grading read ``experiments/`` inside the package, where nothing is
    saved), else ``<models>/experiments``. Tests anywhere else read as "no
    experiment on the channel" (v0.12 audit, item 36). A folder given that
    doesn't exist stops grading rather than read as no tests; an
    ``MMM_EXPERIMENTS`` that isn't a folder yet reads as no registry, never
    as another folder the experiment tools don't use."""
    from .calibrate import portable_path       # the places looked are written into grades.json

    def show(p: Path) -> str:
        """Repository-relative; outside a repository, the last two folders
        only, so grades.json never names a local folder."""
        s = portable_path(p)
        return Path(s).as_posix() if not Path(s).is_absolute() else f".../{p.parent.name}/{p.name}"

    env = os.environ if env is None else env
    if experiments:
        p = Path(experiments)
        if not p.is_dir():
            raise UserFileNotFoundError(
                what=f"the experiments folder {experiments} doesn't exist.",
                why="grading reads registered tests from it, and a missing folder would read as no tests.",
                next_step="give the registry folder's full path (the folder of one JSON file per test).")
        return p, f"{show(p)} (given)"
    p = registry.registry_dir(env, workspace=Path(diagnosis_config).parent.parent)
    if env.get("MMM_EXPERIMENTS"):
        looked = f"{show(p)} (MMM_EXPERIMENTS{'' if p.is_dir() else ', not a folder'})"
    else:
        looked = show(p.parent.resolve() / p.name)
    return (p, looked) if p.is_dir() else (None, looked)


NO_HOLDOUT = "the export has no holdout"
NO_INTERVAL = "the export has no holdout predictive interval"


def predictive_check(r, source: str | None = None) -> dict:
    """The posterior predictive check on the holdout (approved 2026-12-10,
    phase3_evidence.md), read from ``r``: the graded export, or its
    backtest sibling (``source`` names it). k of n held-out weeks inside the
    90% predictive interval (grades.coverage_check) and the national holdout
    WMAPE against the same fit's in-sample (training-week) WMAPE
    (grades.wmape_check). Either failing fails the check; a check that
    can't be done is "not assessed" with why. A labelled holdout
    (Meridian's, or one an experiment reached) is assessed and carries its
    label into the reason. Returns {"level": "pass" | "fail" | None,
    "reason", ...}."""
    from .export_common import fit_stats

    def na(why):
        return {"level": None, "reason": f"not assessed: {why}", "why": why,
                **({"backtest": source} if source else {})}

    rows = list(r.holdout_predictions)
    if not r.model_health().get("holdout") and not rows:
        return na(NO_HOLDOUT)
    if not rows or not all(math.isfinite(x.get("lower_90", math.nan)) and
                           math.isfinite(x.get("upper_90", math.nan)) for x in rows):
        return na(NO_INTERVAL)        # a missing or non-finite bound would count as a miss
    n = len(rows)
    k = sum(x["lower_90"] <= x["actual"] <= x["upper_90"] for x in rows)
    cov = grades.coverage_check(n, k)
    if cov["status"] == "not assessed":
        return na(cov["reason"])
    fit = (r.health.get("fit") or {}).get("national") or {}
    in_sample = (fit.get("train") or {}).get("wmape")
    hold = fit_stats([x["actual"] for x in rows], [x["predicted"] for x in rows])["wmape"]
    if in_sample is None or hold is None:
        return na("the export has no national in-sample WMAPE for its training weeks")
    wm = grades.wmape_check(hold, in_sample)
    failed = cov["status"] == "fail" or wm["status"] == "fail"
    leak = holdout_label(r.health)
    reason = f"{cov['reason']}; {wm['reason']}" + (f" (labelled holdout: {leak})" if leak else "")
    return {"level": "fail" if failed else "pass", "reason": reason,
            "coverage": {"weeks": n, "covered": k, **{x: cov[x] for x in ("status", "p_low", "p_high")}},
            "wmape": {"holdout": hold, "in_sample": in_sample, "status": wm["status"]},
            **({"labelled": leak} if leak else {}), **({"backtest": source} if source else {})}


def backtest_of(export: Path, backtest: str | Path | None):
    """The export the predictive check reads: the graded export itself, or
    its backtest sibling (the same config refitted with the last weeks held
    out, design/backtesting.md). A sibling must be the same engine on the
    same data file, or grading stops."""
    from .results import MMMResults

    if not backtest:
        return None, None
    b = MMMResults.load(backtest)
    g = MMMResults.load(export)
    sha = lambda x: (x.data_fingerprint or {}).get("sha256")      # noqa: E731
    if (b.engine or "").split()[:1] != (g.engine or "").split()[:1] or not sha(g) or sha(b) != sha(g):
        raise UserValueError(
            what=(f"the backtest {Path(backtest).as_posix()} isn't a refit of {Path(export).as_posix()}: "
                  f"engine {b.engine or 'unknown'} against {g.engine or 'unknown'}, data "
                  f"{(sha(b) or 'unrecorded')[:12]} against {(sha(g) or 'unrecorded')[:12]}."),
            why="the predictive check grades a fit through its backtest, so both must be one model on one data file.",
            next_step="name the backtest fitted from the same config and data file, with only the holdout added.")
    from .calibrate import portable_path
    s, p = portable_path(backtest), Path(backtest)
    return b, (Path(s).as_posix() if not Path(s).is_absolute() else f".../{p.parent.name}/{p.name}")


# --- The four questions' words and evidence (0.12.1 item 2) ---------------

def _n(x: float, fmt: str = ".2f") -> str:
    """A number for an answer's sentences, with "−" (U+2212) for a minus."""
    return format(x, fmt).replace("-", "\u2212")


def _pct(x: float, below: float | None = None) -> str:
    """A share as a percent. With ``below`` (a threshold the value is
    under), enough decimals that it can't print at or over it: 0.097 under
    0.10 is "9.7%", never "10%"."""
    for nd in range(0, 6):
        s = _n(x * 100, f".{nd}f")
        if below is None or not x < below or float(s.replace("\u2212", "-")) < below * 100:
            return s + "%"
    return s + "%"


ANALYST_LEFT_OUT = "left out of this channel by the analyst: "
_OVERLAP = re.compile(r"overlap by (\d+)%")


def component_words(comps: Mapping[str, Mapping], hf: Mapping, *, stuck: bool, data_lv: str,
                    prior: Mapping, f: Mapping, planned: bool,
                    sensitivity: Mapping | None = None) -> dict[str, tuple]:
    """Per component, (level, words, fix) in buyers' language for the four
    questions (grades.answer_questions). A component that isn't assessed
    carries the words its not-assessed cap is shown with."""
    out: dict[str, tuple] = {}
    conv = comps["convergence"]["level"]
    if conv is not None:
        out["convergence"] = (conv, *{
            "A": ("the sampler settled", grades.FIX_NONE),
            "B": ("the sampler needs review", "Refit with longer sampling."),
            "D": (("the model is missing a region that is in its data",
                   "Refit the model with version 0.12.3 or later.") if regions.CHECK in (hf.get("checks") or ())
                  else ("the chains split (a stuck chain or competing modes)",
                        "Refit with more tuning, or a tighter prior on the channels that swap.") if stuck
                  else ("the sampler failed", "Refit with more tuning before using this model."))}[conv])
    ident = comps["identifiability"]["level"]
    words, fixes = [], []
    if data_lv == ident and ident != "A":
        # Every cause data_level reads, not only the first (D's OLV moves
        # with two channels and varies 9.7% within regions).
        if f["on_air_share"] is not None and f["on_air_share"] < 0.10:
            words.append("on air in under 10% of weeks")
        else:
            if f["pairs"]:
                words.append("its spend moves with " + ", ".join(f["pairs"]))
            if f["on_air_share"] is None or f["within_geo_cv"] is None:
                words.append("its spend variation couldn't be measured")
            elif f["within_geo_cv"] < 0.10:
                words.append("its spend barely varies "
                             + ("from week to week while on air" if f.get("one_series") else "within regions"))
        fixes.append(grades.FIX_VARIATION)
    plv = prior.get("level")
    if ident != "A" and grades.worst([plv or grades.NOT_ASSESSED_CAP["prior_part"]]) == ident:
        if plv is None:
            words.append("how far the data narrowed the starting range wasn't checked")
            fixes.append("Re-export the model with its prior draws, so the narrowing can be measured.")
        else:
            c = prior["contraction"]
            words.append(f"the data narrowed the starting range by only {_pct(c)}" if round(c, 2) > 0
                         else "the data didn't narrow the starting range")
            fixes.append(grades.FIX_VARIATION)
    if sensitivity and sensitivity["status"] == "capped" and ident == grades.SENSITIVITY_CAP:
        words.append(sensitivity["reason"])
        fixes.append(grades.FIX_PRIOR)
    out["identifiability"] = (ident, "; ".join(words) or "its spend varies enough to measure",
                              " ".join(dict.fromkeys(fixes)) or grades.FIX_NONE)
    agree = comps["agreement"]
    v = agree.get("value") or {}
    if agree["level"] is not None:
        verdict = v.get("verdict")
        if verdict == "agree":
            w = "the models' ranges agree"
        elif verdict == "inconclusive" and agree["level"] == "C":
            w = "a model's range is wider than its estimate"
        elif verdict == "inconclusive":
            m = _OVERLAP.search(agree["reason"])
            w = f"ranges overlap {m.group(1)}%" if m else "the ranges overlap only partly"
        elif verdict == "outlier":
            w = f"one model is the outlier ({v.get('outlier')})"
        else:
            w = "the models disagree"
        out["agreement"] = (agree["level"], w, grades.FIX_NONE if agree["level"] == "A" else grades.FIX_SETTLE)
    elif agree["reason"].startswith(ANALYST_LEFT_OUT):
        out["agreement"] = (None, agree["reason"], "Bring it back once the reason no longer holds.")
    exp = comps["experiment"]
    rows = (exp.get("value") or {}).get("records") or []
    # Calibrated on the test that confirms: another one doesn't make its match less independent.
    calibrated = any(r.get("used_in_calibration") for r in rows if r.get("level", "A") == "A")
    if exp["level"] == "A":
        out["experiment"] = ("A", "a validated test agrees with the model"
                             + ("; it was calibrated on that test, so the match isn't independent" if calibrated
                                else ""), grades.FIX_NONE)
    elif exp["level"] == "B" and exp["reason"] == TOO_IMPRECISE:
        out["experiment"] = ("B", "a test too imprecise to confirm the model", grades.FIX_RERUN_PRECISE)
    elif exp["level"] == "B" and exp["reason"] == NO_DIRECTION:
        # Never "calibrate on it" for a test calibration has used or refused.
        about = [r for r in rows if r.get("no_direction")]
        if any(r.get("used_in_calibration") for r in about):
            out["experiment"] = ("B", "calibrated on this test, the model still predicts no clear effect for it",
                                 grades.QUESTION_FIX["checks"])
        elif any(r.get("calibration_refused") for r in about):
            out["experiment"] = ("B", "calibration couldn't use this test, and the model predicts no clear effect "
                                 "for it", grades.QUESTION_FIX["checks"])
        else:
            out["experiment"] = ("B", "the model predicts no clear effect for this test", grades.FIX_CALIBRATE)
    elif exp["level"] == "B":
        out["experiment"] = ("B", "a flagged readout agrees with the model",
                             grades.FIX_RERUN_CLEAN)
    elif exp["level"] == "D":
        out["experiment"] = ("D", "a validated test contradicts the model",
                             "Recalibrate on the test, or refit, before using this figure.")
    elif exp["level"] == "C":           # its reason names the fault
        out["experiment"] = ("C", exp["reason"], grades.QUESTION_FIX["test"])
    elif rows:
        out["experiment"] = (None, CANT_COUNT + exp["reason"], grades.QUESTION_FIX["test"])
    elif planned:
        out["experiment"] = (None, "a test is planned, with no result yet", "Analyse the test when it ends.")
    return out


def question_evidence(ch: str, comps: Mapping[str, Mapping], hf: Mapping, ppc: Mapping, gate: Mapping | None,
                      f: Mapping, prior: Mapping, rows: Mapping | None, robyn: bool,
                      blocked_why: str | None) -> dict[str, str]:
    """Per question, the run's own numbers behind the answer."""
    from .health_rules import rhat_text

    ev: dict[str, list] = {q: [] for q in grades.QUESTIONS}
    if robyn:
        ev["checks"].append("Robyn reports no sampler diagnostics")
    else:
        if hf.get("max_r_hat") is not None:
            ev["checks"].append(f"R-hat {rhat_text(hf['max_r_hat'])}")
        d = hf.get("divergences")
        if d is not None and d == d:            # NaN: say nothing rather than guess
            d = int(d)
            ev["checks"].append("no divergent draws" if d == 0 else
                                f"{d:,} divergent draw{'s' if d != 1 else ''}")
    if hf.get("failed") or hf.get("unknown"):
        ev["checks"].append(f"health: {hf.get('summary') or hf.get('verdict') or hf.get('status')}")
    ev["checks"].append("holdout: " + ppc["reason"])
    if gate:
        lo, hi = gate["media_share_ci"]
        ev["checks"].append(f"the priors put media at {_pct(lo)} to {_pct(hi)} of the outcome")
    share, cv = f["on_air_share"], f["within_geo_cv"]
    if share is not None:
        ev["data"].append("on air every week" if share >= 1 else f"on air in {_pct(share, 0.10)} of weeks")
    if cv is not None:
        ev["data"].append(f"spend varies {_pct(cv, 0.10)} "
                          + ("from week to week while on air" if f.get("one_series") else "within a region"))
    if f["pairs"]:
        ev["data"].append("moves with " + ", ".join(f["pairs"]))
    if prior.get("level") is not None:
        c = prior["contraction"]
        ev["data"].append(f"the data narrowed the starting range by {_pct(c)}" if c > 0 else
                          f"the posterior is no narrower than the starting range (contraction {_n(c)})")
    else:
        ev["data"].append(f"narrowing not measured ({prior.get('reason')})")
    if not f["curve_identifiable"]:
        ev["data"].append("too few spend levels to trace the curve, so the curve grade is one step lower")
    if blocked_why:
        ev["data"].append(f"{grades.DATA_BLOCKED}: {blocked_why}")
    ranges = [f"{h} {_n(x['roi_ci'][0])}–{_n(x['roi_ci'][1])}" for h, x in (rows or {}).items()
              if x.get("roi_ci")]
    reason = comps["agreement"]["reason"].rstrip(".")
    ev["agreement"].append(f"{reason}: {' against '.join(ranges)}" if ranges else reason)
    recs = (comps["experiment"].get("value") or {}).get("records") or []
    for r in recs:
        if r.get("cant_count"):
            ev["test"] += [f"test {r['id']} can't count: {TEST_FAULTS[code]}" for code in r["cant_count"]]
        elif "estimate" in r:
            lo, hi = r["predicted_q05_q95"]
            se = r.get("calibration_se", r["se"])       # the error it was read with
            wide = r.get("range_90")        # shown when it, not the error, decided
            ev["test"].append(f"test {r['id']}: measured {_n(r['estimate'], ',.0f')} (se {_n(se, ',.0f')}"
                              + (f", 90% range {_n(wide[0], ',.0f')} to {_n(wide[1], ',.0f')}" if wide else "") + "), "
                              f"the model predicted {_n(lo, ',.0f')} to {_n(hi, ',.0f')}")
            # A flagged test can't contradict, whatever its range.
            if wide and r.get("validated") and "difference_90_recorded" in r:
                ev["test"].append("only the test's own range, wider than its error suggests, stops it "
                                  "contradicting the model")
        else:
            ev["test"].append(f"test {r['id']}: {r.get('reason')}")
    if not recs:
        ev["test"].append(comps["experiment"]["reason"])
    return {q: "; ".join(x for x in parts if x) for q, parts in ev.items()}


def read_buying_limits(folder: str | Path) -> dict:
    """``buying_limits.json`` beside models.json, or the defaults."""
    f = Path(folder) / grades.BUYING_LIMITS_FILE
    if not f.is_file():
        return grades.buying_limits(None)
    try:
        raw = json.loads(f.read_text(encoding="utf-8-sig"))
    except ValueError as e:
        raise UserValueError(
            what=f"{f.name} isn't valid JSON ({e}).",
            why="it gives the buying limit per grade, as a percent of current spend per quarter.",
            next_step='write it as {"A": 30, "B": 15, "C": 5, "D": 0}, or delete it to use those defaults.')
    return grades.buying_limits(raw)


def check_exclusions(exclude: Mapping | None, channels, models,
                     healthy: list | None = None) -> dict[str, dict[str, str]]:
    """{channel: {model: reason}}: engines an analyst leaves out of a
    channel's grade. Each needs a written reason, and names a channel and
    a model being graded; at least one healthy model must stay in the
    channel (``healthy``), or the headline would read as if none passed."""
    out: dict[str, dict[str, str]] = {}
    for ch, per in (exclude or {}).items():
        if ch not in channels:
            raise UserValueError(
                what=f"exclude names the channel {ch!r}, which isn't in the data.",
                why="an exclusion leaves an engine out of one channel's grade.",
                next_step=f"use one of: {', '.join(channels)}.")
        for m, why in (per or {}).items():
            if m not in models:
                raise UserValueError(
                    what=f"exclude names the model {m!r} for {ch}, which isn't being graded.",
                    why="an exclusion leaves one of the graded models out of a channel's grade.",
                    next_step=f"use one of: {', '.join(models)}.")
            if not isinstance(why, str) or not why.strip():
                raise UserValueError(
                    what=f"leaving {m} out of {ch} has no written reason.",
                    why="an exclusion is shown with its reason wherever the grade appears.",
                    next_step=f'give the reason as text, e.g. {{"{ch}": {{"{m}": "why it is left out"}}}}.')
            out.setdefault(ch, {})[m] = why.strip()
        if healthy is not None and ch in out and healthy and not [h for h in healthy if h not in out[ch]]:
            raise UserValueError(
                what=f"exclude leaves every healthy model out of {ch} ({', '.join(healthy)}).",
                why="a channel's grade needs at least one healthy model; with none it would read as not graded.",
                next_step=f"keep at least one of {', '.join(healthy)} in {ch}'s grade.")
    return out


def _weeks_note(models: Mapping, agreeing: list[str], excluded: Mapping) -> dict:
    """``weeks_note``, when Robyn kept weeks that another model left out and
    both count towards the agreement on some channel (issue 145)."""
    from .evidence import kept_by_robyn, kept_note
    together: set[str] = set()              # the models that share a channel with a Robyn that kept such weeks
    for ch in {ch for m in agreeing for ch in models[m].channels}:
        pool = {m: models[m] for m in agreeing if ch in models[m].channels and m not in excluded.get(ch, {})}
        together |= set(pool) if kept_by_robyn(pool) else set()
    kept = kept_by_robyn({m: models[m] for m in agreeing if m in together})
    return {"weeks_note": kept_note("robyn", kept)} if kept else {}


def grade_dataset(diagnosis_config: str | Path, models: Mapping[str, Mapping], *,
                  diagnosis: Mapping | None = None, experiments: str | Path | None = None,
                  exclude: Mapping | None = None) -> dict:
    """``models``: name -> {"export": folder, "config": fit config,
    optional "uncalibrated": the export a calibrated fit was converted from,
    optional "backtest": its refit with the last weeks held out, which the
    predictive check reads (``backtest_of``)}.
    ``experiments``: the registry folder (see ``experiments_folder``).
    ``exclude``: {channel: {model: written reason}}, engines left out of a
    channel's agreement and headline (``check_exclusions``); the grade
    without them is kept as ``original``, and the headline can't rise above
    B (grades_framework.md)."""
    from .compare import _channel_row, channel_verdict, data_files, derivation_notes, preprocessed
    from .diagnose import diagnose
    from .results import MMMResults

    exp_folder, looked = experiments_folder(diagnosis_config, experiments)
    diag = diagnosis or diagnose(str(diagnosis_config), experiments=exp_folder)
    dcfg = json.loads(Path(diagnosis_config).read_text(encoding="utf-8"))
    base = Path(diagnosis_config).parent
    weekly = (base / dcfg["csv_path"]).resolve() if "csv_path" in dcfg else None
    cols = dcfg.get("coord_to_columns") or {}
    geo_col, date_col = cols.get("geo", dcfg.get("geo_column", "geo")), cols.get("time", dcfg.get("date_column", "date"))
    exp_dir = exp_folder if diagnosis is None else diag["data"].get("experiments")
    records = registry.load_all(exp_dir) if exp_dir else []
    checks = readout_checks(diag)
    caps = {e["id"]: (e["grade_cap"], e["shared_blind_spot"]) for e in knowledge.entries()}

    loaded, info, health = {}, {}, {}
    for m, spec in models.items():
        loaded[m] = MMMResults.load(spec["export"])
        info[m] = json.loads((Path(spec["export"]) / "model_info.json").read_text(encoding="utf-8"))
        health[m] = raw_health(loaded[m])
    unchecked_data = check_diagnosis_data(weekly, loaded)
    left_out = preprocessed(loaded)                # a different input: graded, never in the agreement pool
    pooled = {m: r for m, r in loaded.items() if m not in left_out}
    split = data_files(pooled) if len(pooled) > 1 else None
    if split:                     # the agreement component pools the models: same data, or no grades
        raise UserValueError(
            what=("the models to grade were fitted on different data: "
                  + "; ".join(f"{f}: {', '.join(ms)}" for f, ms in split.items()) + "."
                  + "".join(f" {line}" for line in derivation_notes(pooled))),
            why=("grades compare the models with each other (agreement), which only means "
                 "something when they read the same data."),
            next_step=("grade the models fitted on one data file together, or record how one "
                       "file is derived from the other (a data_derivation note beside the export) "
                       "so the link can be checked."))
    healthy = [m for m in models if not health[m]["failed"] and not health[m]["unknown"]]
    agreeing = [m for m in healthy if m not in left_out]   # who agreement compares
    excluded = check_exclusions(exclude, list(diag["data"]["channels"]), list(models), healthy)
    limits = read_buying_limits(Path(diagnosis_config).parent.parent)
    swaps = swap_pairs(diag, info)
    flags = data_flags(diag, swaps)
    # v0.12: a blocking data finding leaves the other data checks "not
    # applicable", so nothing data-based fires; the findings cap every grade.
    # grades.json keeps no week's spend or outcome, so a spike is named without its figure.
    # A region misspelled in the config stops a fit, and says nothing against the data.
    blocked = [{"check": c["check"], "finding": c["details"].get("without_figures") or c["finding"]}
               for c in diag["checks"] if c["status"] == "block" and c["check"] != "structure.region_names"]
    blocked_why = "; ".join(c["finding"].rstrip(".") for c in blocked) or None
    boot: dict = {}            # (model, channel) -> resampled (roi grades, curve grades)

    out_models: dict = {}
    channels = list(diag["data"]["channels"])
    for m, spec in models.items():
        r, mi = loaded[m], info[m]
        fit_cfg = json.loads(Path(spec["config"]).read_text(encoding="utf-8"))
        controls = fit_cfg.get("control_columns") or (fit_cfg.get("coord_to_columns") or {}).get("controls") or []
        unc = MMMResults.load(spec["uncalibrated"]) if spec.get("uncalibrated") else None
        med = mediator_entries(diag, controls)
        gate = prior_check(spec["export"])
        own = model_entries(m, r, mi, r.channels, unc, prior_gate=gate)
        own_fix = {PRIOR_GATE_ENTRY: start_fix(r, mi, spec["export"])} if gate and gate["fired"] else {}
        robyn = "robyn" in (r.engine or "").lower()
        sens_summary = None if robyn else prior_sensitivity.read(spec["export"])
        hf = health[m]
        # The predictive check: from the export's own holdout, or from its
        # backtest sibling. Not assessed caps at C, as a fail does (2026-12-13).
        bt, bt_name = backtest_of(spec["export"], spec.get("backtest"))
        ppc = predictive_check(bt or r, bt_name)
        ppc_why = ppc.pop("why", None)
        per: dict = {}
        for ch in r.channels:
            if ch not in flags:
                continue
            f = flags[ch]
            conv = _comp(grades.convergence_level(hf["status"],
                                                  stuck_chains=any(e[0] == "stuck-chain-or-competing-modes"
                                                                   for e in own.get(ch, []))),
                         f"health {hf['status']} on the repo's standard (raw R-hat {hf['max_r_hat']})",
                         identified_r_hat=hf["identified_r_hat"])
            if robyn:
                conv = _comp(None, "Robyn has no posterior")
            # A share or CV that can't be measured caps the data part at C (2026-12-13).
            data_lv = grades.data_level(on_air_share=f["on_air_share"],
                                        within_geo_cv=f["within_geo_cv"], in_flagged_pair=bool(f["pairs"]))
            prior = prior_part(r, mi, ch, robyn=robyn, seed=f"{grades.BOOTSTRAP_SEED}:{m}:{ch}")
            levels = prior.pop("_levels", None)
            # A prior part that can't be assessed is missing evidence: it caps
            # identifiability where a weak contraction would (C), never above.
            # Prior sensitivity (0.12.1 item 3): a return that moves when one
            # prior is loosened caps identifiability at C; a refit that can't
            # be judged, or none run, caps nothing.
            sens = prior_sensitivity.channel_verdict(sens_summary, ch)
            # Until the check passes its acceptance test it is a note
            # (prior_sensitivity.CAPS_GRADE): a move is listed, never capped.
            sens_fired = sens["status"] == "capped"
            sens_cap = grades.SENSITIVITY_CAP if sens_fired and prior_sensitivity.CAPS_GRADE else None
            if sens_fired and not sens_cap:
                sens = {**sens, "status": "flagged", "note": prior_sensitivity.NOTE_ONLY}
            ident_lv = grades.worst([data_lv, prior["level"] or grades.NOT_ASSESSED_CAP["prior_part"],
                                     sens_cap])
            ident = _comp(ident_lv,
                          ("lower of the data part and the prior part" if prior["level"] else
                           f"lower of the data part and C: prior part not assessed ({prior['reason']})")
                          + (f"; capped at C: {sens['reason']}" if sens_cap else
                             f"; prior sensitivity flagged ({sens['note']}): {sens['reason']}" if sens_fired else
                             f"; {sens['reason']}"),
                          **({"prior_sensitivity": sens} if sens["status"] != "not run" else {}),
                          on_air_share=f["on_air_share"], within_geo_cv=f["within_geo_cv"], pairs=f["pairs"],
                          **({"one_series": True} if f["one_series"] else {}),
                          data_part=data_lv, prior_part=prior,
                          notes=([prior["wider_than_prior"]] if prior.get("wider_than_prior") else [])
                          + ([f"data part not measured: {grades.DATA_BLOCKED}, so its identifiability "
                              "checks weren't run"] if blocked_why else []))
            pool = [h for h in agreeing if h not in excluded.get(ch, {}) and ch in loaded[h].channels]
            # Engines, not models: two fits of one engine share its
            # assumptions, so they can't confirm each other (0.12.2).
            engines = {grades.engine_family(loaded[h].engine) for h in pool}
            rows = None
            if m in left_out:
                agree = _comp(None, left_out[m])
            elif m in excluded.get(ch, {}):
                agree = _comp(None, ANALYST_LEFT_OUT + excluded[ch][m])
            elif m in pool and len(engines) >= 2:
                rows = {h: _channel_row(loaded[h], ch) for h in pool}
                v = channel_verdict(rows)
                verdict = v.get("verdict")
                # One model stands apart only when the others are two engines or
                # more: two fits of one engine can't outvote another engine.
                odd = v.get("outlier")
                if odd and len({grades.engine_family(loaded[h].engine) for h in pool if h != odd}) < 2:
                    odd = None
                if verdict == "disagree" and odd:
                    verdict = "outlier"
                widths = {h: grades.relative_width(x["roi"], x.get("roi_ci")) for h, x in rows.items()}
                known = [w for w in widths.values() if w is not None]
                widest = max(known) if known else None
                lv = grades.agreement_level(verdict, len(rows), max_relative_width=widest)
                reason = v["reason"]
                if verdict == "inconclusive" and lv == "C":
                    reason += (" An interval wider than its estimate (relative width above 1) can't "
                               "support B, so the agreement doesn't support the estimate (round 2, R2).")
                agree = _comp(lv, reason, verdict=verdict, outlier=odd, models=list(rows),
                              relative_widths={h: (None if w is None else (round(w, 4) if w != math.inf else "inf"))
                                               for h, w in widths.items()})
            else:
                agree = _comp(None, grades.SAME_ENGINE if m in pool and len(pool) >= 2 else
                              grades.ONE_ENGINE if m in healthy else
                              grades.HEALTH_UNKNOWN if health[m]["unknown"] and not health[m]["failed"]
                              else "the model failed health")
            exp, contradicted = experiment_component(r, mi, ch, records, checks, weekly, geo_col, date_col,
                                                     model=model_explains(fit_cfg, dcfg))
            fired = [*f["entries"], *med.get(ch, []), *own.get(ch, [])]
            # Neither a test that can't count nor the flag on its readout
            # lowers a channel another test confirms.
            passed_over = {x["id"] for x in (exp.get("value") or {}).get("records") or []
                           if x.get("cant_count")} if exp["level"] == "A" else set()
            if ch in {rec.get("channel") for rec in records}:
                for rid, c in checks.items():
                    rec = next((x for x in records if x["id"] == rid), {})
                    if rid in passed_over:
                        continue
                    if rec.get("channel") == ch and "experiment-readout-confounded" in (c.get("entries") or []):
                        fired.append(("experiment-readout-confounded", f"readout {rid} flagged"))
            # Why the prior-overridden check can't run, or None: one value for
            # the KB note and the not-assessed cap (v0.12).
            converted = ch in {c.get("channel") for c in (calibration_record(mi) or {}).get("converted") or []}
            prior_na = (("graded without the uncalibrated fit this export's prior was converted from, "
                         if unc is None else grades.PAIR_LACKS_CHANNEL)
                        + "so whether the prior moved the estimate wasn't checked"
                        if converted and (unc is None or ch not in unc.channels) else None)
            kb_caps = [caps[e][0] for e, _ in fired if caps.get(e, (None,))[0]]
            kb = _comp(grades.kb_level(kb_caps), "lowest grade_cap among the entries firing" if kb_caps
                       else "no capping entry fires",
                       entries=[{"id": e, "grade_cap": caps.get(e, (None,))[0], "why": w} for e, w in fired],
                       notes=[{"id": "collinear-channels-swap-a-brand-effect", "grade_cap": None,
                               "why": f"moves with {p}, a pair not flagged under round 2's R3"}
                              for p in f["unflagged_pairs"]]
                       + ([{"id": "calibration-unknown", "grade_cap": None,
                            "why": (f"{mi['calibration_unknown'].get('reason')} Graded as calibrated "
                                    "on the previous export's tests, never as uncalibrated.")}]
                          if mi.get("calibration_unknown") and not mi.get("calibration_experiments")
                          else [])
                       # Graded without the fit its prior was converted from, the
                       # prior-overridden check can't run: say so (v0.12).
                       + ([{"id": "prior-cant-override-confounded-evidence", "grade_cap": None,
                            "why": f"not assessed: {prior_na}"}] if prior_na else []))
            shared = any(caps.get(e, (None, False))[1] for e, _ in fired)
            comps = {"convergence": conv, "identifiability": ident, "agreement": agree,
                     "experiment": exp, "kb": kb}
            def grade_with(ident_level, comps=comps, shared=shared, contradicted=contradicted,
                           robyn=robyn, hf=hf, f=f, prior_na=prior_na):
                lv = {k: c["level"] for k, c in comps.items()}
                lv["identifiability"] = ident_level
                return grades.grade_channel(lv, contradicted=contradicted, shared_blind_spot=shared,
                                            ppc_failed=ppc["level"] == "fail", robyn=robyn,
                                            health_failed=hf["failed"],
                                            health_unknown=hf["unknown"],
                                            curve_identifiable=f["curve_identifiable"],
                                            not_assessed_why={k: c["reason"] for k, c in comps.items()
                                                              if c["level"] is None},
                                            predictive_check_not_assessed=ppc_why,
                                            prior_check_not_assessed=prior_na,
                                            data_blocked=blocked_why)

            g = grade_with(ident_lv)
            roi = r.channel_roi(ch)
            per[ch] = {"roi_grade": g["roi_grade"], "curve_grade": g["curve_grade"], "set_by": g["set_by"],
                       "also_limited_by": g["also_limited_by"],
                       "curve_identifiable": f["curve_identifiable"], "shared_blind_spot": shared,
                       "roi": roi["roi"], "roi_ci": roi.get("roi_ci"), "components": comps}
            stuck = any(e[0] == "stuck-chain-or-competing-modes" for e in own.get(ch, []))
            words = component_words(comps, hf, stuck=stuck, data_lv=data_lv, prior=prior, f=f,
                                    planned="no result yet" in comps["experiment"]["reason"],
                                    sensitivity=sens)
            titles = {e["id"]: e["title"] for e in knowledge.entries()}
            aside = set_aside_reason(records, ch)
            per[ch]["questions"] = grades.answer_questions(
                g, words, [(e, caps.get(e, (None,))[0], titles.get(e, e)) for e, _ in fired],
                question_evidence(ch, comps, hf, ppc, gate, f, prior, rows, robyn, blocked_why), ch,
                set_aside=aside if comps["experiment"]["level"] is None else None, entry_fix=own_fix)
            if f["one_series"]:
                # Varying spend by region adds nothing a model of one series
                # can see. The headline's steps are read from these answers.
                for a in per[ch]["questions"].values():
                    a["fix"] = a["fix"].replace(grades.FIX_VARIATION, grades.FIX_VARIATION_ONE_SERIES)
            if levels:
                # R4: the grade in each bootstrap resample of the contraction, other components fixed.
                by_level = {L: grade_with(grades.worst([data_lv, L, sens_cap])) for L in set(levels)}
                rg = [by_level[L]["roi_grade"] for L in levels]
                cg = [by_level[L]["curve_grade"] for L in levels]
                boot[(m, ch)] = (rg, cg)
                per[ch]["stability"] = {"roi_grade": grades.stability(g["roi_grade"], rg),
                                        "curve_grade": grades.stability(g["curve_grade"], cg)}
        out_models[m] = {"export": str(spec["export"]).replace("\\", "/"), "engine": r.engine,
                         # The data the export was fitted on, from its model_info.json
                         # (null when it records none), so a reader can tell these grades
                         # are for the models it loaded (0.12.1).
                         "data_fingerprint": r.data_fingerprint,
                         # The fit itself (its config's hash and its data), when the export
                         # records one (fits from v0.12): a refit on the same data with
                         # other priors or another seed isn't these grades' model (0.12.1).
                         **({"fit_identity": r.fit_identity} if r.fit_identity else {}),
                         "health": hf,
                         "predictive_check": ppc,
                         # Only with prior_check.json beside the export (0.12.1).
                         **({"prior_check": gate} if gate else {}),
                         "channels": per}
    headline = {}
    for ch in channels:
        per_model = {m: out_models[m]["channels"][ch] for m in models if ch in out_models[m]["channels"]}
        out_ch = excluded.get(ch, {})
        h = grades.headline(per_model, [m for m in healthy if m in per_model and m not in out_ch])
        if out_ch:
            h["excluded"] = dict(out_ch)
        if h.get("roi_grade"):
            worst_m = [m for m in h["models"] if per_model[m]["roi_grade"] == h["roi_grade"]]
            h["set_by"] = {m: per_model[m]["set_by"] for m in worst_m}
            h["also_limited_by"] = {m: per_model[m]["also_limited_by"] for m in worst_m}
            # R4: the headline in each resample is the lowest over the healthy models.
            if any((m, ch) in boot for m in h["models"]):
                h["stability"] = grades.headline_stability(
                    h, {m: boot.get((m, ch)) for m in h["models"]},
                    {m: per_model[m] for m in h["models"]})
            h["raise_grade"] = None            # filled below, from the answers (keeps its place in the file)
            h["questions"] = grades.headline_questions(per_model, h["models"])
            if out_ch:
                grades.exclusion_ceiling(h)
            h["grade_words"] = grades.GRADE_WORDS[h["roi_grade"]]
            # One source (0.12.1): both come from the weakest answers' fixes, after the ceiling.
            h["raise_grade"] = grades.raise_grade(h["questions"])
            h["next_step"] = grades.next_step(h["questions"])
            h["buying"] = grades.buying(h["roi_grade"], limits, h["raise_grade"])
        headline[ch] = h
    # R6: rank by spend share, from the first healthy model's export.
    first = healthy[0] if healthy else next(iter(models))
    spend = {c: loaded[first]._channel(c).spend for c in channels if c in loaded[first].channels}
    total = sum(spend.values()) or 1.0
    ranking = grades.raise_ranking({c: h["raise_grade"] for c, h in headline.items() if "raise_grade" in h},
                                   {c: s / total for c, s in spend.items()},
                                   {c: h.get("roi_grade") for c, h in headline.items()})
    refs = [x["id"] for x in records if x.get("design_type") not in ("go_dark", "factorial")
            and not x.get("exclude_from_calibration") and has_result(x)]
    no_contraction = {}
    for m in models:
        why = sorted({c["components"]["identifiability"]["value"]["prior_part"].get("reason")
                      for c in out_models[m]["channels"].values()
                      if c["components"]["identifiability"]["value"]["prior_part"]["level"] is None})
        if why:
            no_contraction[m] = "; ".join(w for w in why if w)
    not_assessed = {
        "prior_contraction": sorted(no_contraction),
        "prior_contraction_reason": no_contraction,
        # "not run" while no fit has refits, the wording committed grades carry.
        "prior_sensitivity": (
            "not run" if all(prior_sensitivity.read(models[m]["export"]) is None for m in models)
            else prior_sensitivity.not_assessed_note(
                {m: (None if "robyn" in (loaded[m].engine or "").lower()
                     else prior_sensitivity.read(models[m]["export"])) for m in models})),
        "predictive_check": sorted(m for m in models if out_models[m]["predictive_check"]["level"] is None),
    }
    no_gate = sorted(m for m in models if "prior_check" not in out_models[m])
    no_number = [m for m in no_gate if (Path(models[m]["export"]) / PRIOR_CHECK).is_file()]
    no_gate = [m for m in no_gate if m not in no_number]
    # Listed only for the models whose export has no prior_check.json (0.12.1);
    # with none at all, the wording committed grades already carry.
    no_share = []
    if len(no_gate) == len(models):
        no_share.append(f"{PRIOR_CHECK} is not committed for any fit")
    elif no_gate:
        no_share.append(
            f"no {PRIOR_CHECK} beside the export for {', '.join(no_gate)} (the hb and PyMC-Marketing "
            "exporters write it from 0.12.1; re-export to add it)")
    if no_number:
        no_share.append(f"{PRIOR_CHECK} beside the export for {', '.join(no_number)} gives no number for media's "
                        "share (re-export with --config to add it)")
    if no_share:
        not_assessed["priors_imply_absurd_media_share"] = "; ".join(no_share)
    not_assessed |= {
        "converged_but_wrong": (
            "no registry record usable as a reference (go-darks measure the experiment, not switch-off "
            "ROI; the others are excluded from calibration or absent)" if not refs else
            "reference records exist (" + ", ".join(refs) + ") but the ROI reference isn't built: not assessed"),
    }
    if not exp_dir:        # no registry: "no experiment on the channel" can't be told from "none found"
        not_assessed["experiments"] = f"no experiments folder found (looked in {looked})"
    if planned_note(records):  # only when some test has no result: committed grades are unchanged
        not_assessed["planned_tests"] = planned_note(records)
    if unchecked_data:     # only when some model couldn't be matched: committed grades are unchanged
        not_assessed["diagnosis_data_match"] = f"{', '.join(unchecked_data)}: {DIAGNOSIS_DATA_UNCHECKED}"
    if excluded:           # the grade with every engine, shown beside the one without (grades_framework.md)
        full = grade_dataset(diagnosis_config, models, diagnosis=diagnosis, experiments=experiments)["headline"]
        for ch in excluded:
            headline[ch]["original"] = {"roi_grade": full[ch].get("roi_grade"),
                                        "curve_grade": full[ch].get("curve_grade")}
    return {"dataset": diag["data"]["config"], "rules": RULES, "reads_truth": False,
            "buying_limits": limits, **({"exclusions": excluded} if excluded else {}),
            **({"data_blocked": blocked} if blocked else {}),
            **_weeks_note(loaded, agreeing, excluded),
            "healthy_models": healthy, "not_assessed": not_assessed, "models": out_models,
            "headline": headline, "raise_ranking": ranking,
            "flagged_pairs": sorted([sorted(p) + [w] for p, w in {
                frozenset((a, b)): why for a, fl in flags.items() for b, why in fl["flagged_pairs"].items()
            }.items()])}


# --- Writing grades (the script and the grade_models tool share this) ------

MANIFEST = "grading.json"
DEFAULT_OUT = "grades_output"    # grade_models' default, inside the folder it was given


def _label(path: str | Path, root: Path | None) -> str:
    """A path as written into grades.json: relative to ``root`` when it is
    inside it (committed files carry no local paths), else absolute."""
    p = Path(path).resolve()
    if root is not None:
        try:
            return p.relative_to(Path(root).resolve()).as_posix()
        except ValueError:
            try:                         # outside root: "../..." on the same drive
                return Path(os.path.relpath(p, Path(root).resolve())).as_posix()
            except ValueError:           # another drive (Windows): no relative path exists
                pass
    return p.as_posix()


def load_manifest(dataset: str | Path) -> tuple[Path, dict]:
    """A dataset folder's grading.json: the diagnosis config and the models
    to grade ({name: {"export", "config", optional "uncalibrated" and
    "backtest"}}), with
    paths resolved against the folder."""
    d = Path(dataset)
    f = d / MANIFEST
    if not d.is_dir():
        raise UserFileNotFoundError(
            what=f"the dataset folder {dataset} doesn't exist.",
            why=("a relative path is read from the folder the server or command was started in; "
                 "the business datasets B–E exist only in a clone of the GitHub repository "
                 "(under data/), not in an installed rapid-mmm."),
            next_step=("give the dataset folder's full path, clone the repository to grade a "
                       "sample business, or give the export folders, their fit configs and the "
                       "diagnosis config instead."))
    if not f.is_file():
        raise UserValueError(
            what=f"{d} has no {MANIFEST}.",
            why=(f"a dataset folder is graded from its {MANIFEST}, which lists the models to grade "
                 "and the diagnosis config."),
            next_step=("give the export folders, their fit configs and the diagnosis config instead, "
                       f"or add a {MANIFEST} to {d}."))
    man = json.loads(f.read_text(encoding="utf-8"))
    models = {}
    for name, spec in man["models"].items():
        models[name] = {"export": d / spec["export"], "config": d / spec["config"]}
        if spec.get("backtest"):          # the refit the predictive check reads
            models[name]["backtest"] = d / spec["backtest"]
        if spec.get("uncalibrated"):
            models[name]["uncalibrated"] = d / man["models"][spec["uncalibrated"]]["export"] \
                if spec["uncalibrated"] in man["models"] else d / spec["uncalibrated"]
    return d / man["diagnosis_config"], models


def load_exclusions(dataset: str | Path) -> dict:
    """grading.json's optional ``exclude``: {channel: {model: written
    reason}} (checked when grading)."""
    man = json.loads((Path(dataset) / MANIFEST).read_text(encoding="utf-8"))
    ex = man.get("exclude") or {}
    if not isinstance(ex, dict) or not all(isinstance(v, dict) for v in ex.values()):
        raise UserValueError(
            what=f"{MANIFEST}'s exclude isn't a map of channels to models and reasons.",
            why="an exclusion leaves an engine out of one channel's grade, with a written reason.",
            next_step='write it as "exclude": {"<channel>": {"<model>": "why it is left out"}}.')
    return ex


def models_from_exports(exports: list[str], configs: list[str],
                        uncalibrated: Mapping[str, str] | None = None) -> dict:
    """Models named by their export folder's name. ``configs[i]`` is the fit
    config of ``exports[i]`` (its controls feed the mediator check);
    ``uncalibrated`` maps a calibrated export (folder or name) to the export
    it was converted from."""
    if not exports:
        raise UserValueError(
            what="no models to grade were given.",
            why="grading needs a dataset folder (with grading.json) or at least one export folder.",
            next_step="give a dataset folder or at least one export folder, with its fit config.")
    if len(configs or []) != len(exports):
        raise UserValueError(
            what=(f"{len(exports)} export folders but {len(configs or [])} fit configs were given."),
            why="each export folder is graded with the fit config it was fitted from, matched in order.",
            next_step="give one fit config per export folder, in the same order as the export folders.")
    models: dict = {}
    for e, c in zip(exports, configs):
        name = Path(e).name
        if name in models:
            raise UserValueError(
                what=f"two export folders are named {name}.",
                why="model names come from folder names, so each must be unique.",
                next_step=f"rename one of the {name} folders, or grade them in separate runs.")
        for p, what in ((Path(e) / "model_info.json", "export folder"), (Path(c), "fit config")):
            if not p.is_file():
                where = p.parent if what == "export folder" else p
                raise UserValueError(
                    what=f"no {what} at {where}.",
                    why=("an export folder is one a fit or export command wrote, with model_info.json"
                         if what == "export folder" else "the fit config is the JSON file the model was fitted from")
                        + "; relative paths are read from the folder the server or command was started in.",
                    next_step=f"check the path of the {what}, or give its full path.")
        models[name] = {"export": Path(e), "config": Path(c)}
    for cal, unc in (uncalibrated or {}).items():
        name = Path(cal).name
        if name not in models:
            raise UserValueError(
                what=f"uncalibrated: {cal} is not one of the export folders.",
                why="uncalibrated maps a calibrated export being graded to the export it was converted from.",
                next_step=(f"use one of the export folders given as the key ({', '.join(models)}), "
                           "or leave uncalibrated out."))
        models[name]["uncalibrated"] = Path(unc)
    return models


def utc_now() -> str:
    """The date and time in UTC, to the second: 2026-12-22T21:14:05Z."""
    return datetime.now(timezone.utc).strftime(grades.GRADED_AT)


def write_grades(diagnosis_config: str | Path, models: Mapping[str, Mapping], out_dir: str | Path, *,
                 root: str | Path | None = None, dataset_label: str | None = None,
                 experiments: str | Path | None = None, exclude: Mapping | None = None) -> tuple[dict, str]:
    """Grade, write grades.json and grades_summary.md into ``out_dir``, and
    return (the grades as written, the summary). The summary is
    ``grades.summary_markdown`` of the file's own text, so the file, the
    summary and the tool's answer can't disagree. Paths are written relative
    to ``root`` when inside it. ``graded_at`` says when it ran (0.12.2); no
    rule reads it."""
    res = grade_dataset(diagnosis_config, models, experiments=experiments, exclude=exclude)
    res["graded_at"] = utc_now()
    res["dataset"] = dataset_label or _label(Path(diagnosis_config).parent.parent, root)
    for m in res["models"].values():
        m["export"] = _label(m["export"], root)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    text = json.dumps(res, indent=1, default=float) + "\n"
    write_text(out / "grades.json", text)
    written = json.loads(text)
    summary = grades.summary_markdown(written)
    write_text(out / "grades_summary.md", summary)
    return written, summary


def grade_models(dataset: str | None = None, exports: list[str] | None = None,
                 configs: list[str] | None = None, diagnosis_config: str | None = None,
                 uncalibrated: Mapping[str, str] | None = None, out_dir: str | None = None,
                 experiments: str | None = None) -> dict:
    """The grade_models tool: grade a dataset (a folder with grading.json)
    or a list of export folders, write grades.json and grades_summary.md,
    and return the summary text with the "where to start" list. Never reads
    a truth file.

    ``experiments`` names the registry folder; without it grading reads
    the experiment tools' registry (``experiments_folder``):
    ``MMM_EXPERIMENTS``, else the user folder's registry for a packaged
    sample, else ``experiments/`` beside the dataset, and says so when it
    finds none (``not_assessed``). Registered tests with no result yet are
    left out of the grades and named in ``not_graded_yet``.

    The files go to ``out_dir``, by default ``grades_output/`` inside the
    folder given (the dataset folder, or the export folders' common
    parent), so a dataset's own grades.json is replaced only when the
    caller passes that folder as ``out_dir``. Every path in the files is
    relative to the folder given and the dataset's label is that folder's
    name. The answer's ``written`` paths are relative to it too when the
    files are inside it, and absolute when ``out_dir`` is outside it."""
    if dataset and exports:
        raise UserValueError(
            what="both a dataset folder and export folders were given.",
            why="a dataset folder's grading.json already lists the models to grade.",
            next_step="give a dataset folder or export folders, not both.")
    if not dataset and not exports:
        raise UserValueError(
            what="no models to grade were given.",
            why="grading needs a dataset folder (with grading.json) or export folders.",
            next_step="give a dataset folder or at least one export folder, with its fit config.")
    exclude = None
    if dataset:
        diag_cfg, models = load_manifest(dataset)
        exclude = load_exclusions(dataset)
        if diagnosis_config:
            diag_cfg = Path(diagnosis_config)
        given = Path(dataset).resolve()
    else:
        if not diagnosis_config:
            raise UserValueError(
                what="export folders were given without a diagnosis config.",
                why="grading reads the dataset's data checks, which come from its diagnosis config.",
                next_step="with export folders, give the dataset's diagnosis config (diagnose_data's config).")
        models = models_from_exports(exports or [], configs or [], uncalibrated)
        diag_cfg = Path(diagnosis_config)
        given = Path(os.path.commonpath([str(Path(e).resolve().parent) for e in exports]))
    if not Path(diag_cfg).is_file():
        raise UserValueError(
            what=f"no diagnosis config at {diag_cfg}.",
            why="relative paths are read from the folder the server or command was started in.",
            next_step="check the diagnosis config's path (diagnose_data's config), or give its full path.")
    out = Path(out_dir) if out_dir else given / DEFAULT_OUT

    def shown(f: str) -> str:
        # Inside the folder given: relative to it. Outside (the bundled
        # sample's grades go to the user data folder): the full path, never
        # a ../../.. chain from the folder given (0.12.1).
        label = _label(out / f, given)
        return label if not (Path(label).is_absolute() or label.startswith("../")) \
            else (out / f).resolve().as_posix()

    written, summary = write_grades(diag_cfg, models, out, root=given, dataset_label=given.name,
                                    experiments=experiments, exclude=exclude)
    planned = written["not_assessed"].get("planned_tests")
    four = ("questions", "grade_words", "next_step", "buying", "excluded", "original")
    return {"summary": summary,
            "graded_at": written["graded_at"],
            **({"not_graded_yet": planned} if planned else {}),
            "where_to_start": written["raise_ranking"],
            "headline": {c: {"roi_grade": h.get("roi_grade"), "curve_grade": h.get("curve_grade"),
                             "stability": h.get("stability"), **{k: h[k] for k in four if k in h}}
                         for c, h in written["headline"].items()},
            "buying_limits": written["buying_limits"],
            "healthy_models": written["healthy_models"],
            "written": [shown("grades.json"), shown("grades_summary.md")],
            "paths_relative_to": given.name,
            "reads_truth": written["reads_truth"]}
