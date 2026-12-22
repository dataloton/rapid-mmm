"""Build a static, self-contained dashboard from the same exports the server reads.

    rapid-mmm-dashboard --models data --out site

Every number on the page comes from results.py and compare.py, the same code
behind the MCP tools, embedded as JSON. The page loads one script from
outside, a pinned Chart.js from jsDelivr (with a subresource-integrity hash),
and makes no other requests. The scenario planner's maths (interpolation,
synergy, per-draw totals, quantiles) is ported to JS in
dashboard_assets/mmm.js; tests/test_dashboard_parity.py checks that it agrees
with results.run_scenario.

Standard library only.
"""

from __future__ import annotations

import argparse
import json
import math
import re
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from dataclasses import dataclass, field

from .compare import agreement_clause, basis_text, compare_models, data_files, named_verdict
from .errors import InternalError, UserValueError, user_message
from .evidence import MTA_LESS, MTA_MORE, media_adds, mta_crosscheck
from .grades import ALSO_LABEL, REASON_WORDS, SET_BY_LABEL, action_text, also_limited_by
from .health_rules import RHAT_PASS, RHAT_REVIEW, apply_standard, rhat_text
from .models import ModelSet, model_folders, parse_models_spec, read_models_json
from .results import DEFAULT_MAX_CHANGE_PCT, NO_CHANGE_LIMIT, OBJECTIVES, MMMResults, change_limit, quantile
from .textfiles import write_text

ASSETS = Path(__file__).resolve().parent / "dashboard_assets"

CHART_JS_VERSION = "4.6.2"
CHART_JS_URL = f"https://cdn.jsdelivr.net/npm/chart.js@{CHART_JS_VERSION}/dist/chart.umd.min.js"
# SHA-256 of that file, as published by jsDelivr's package API.
CHART_JS_SRI = "sha256-PyiPTyaILCa1iTH7WGqbTzA3C13jjWncAFsL0FsI4RM="

# Per-channel limits the Optimiser tab offers; None is "No limit".
OPTIMIZER_LIMITS = (0.1, 0.2, 0.3, None)
NO_LIMIT = "none"
# The tab for each channel's grade limit (decision 2026-12-21): offered, and
# opened on, when the page has grades.
GRADE_LIMIT = "grade"


def limit_key(p: float | None) -> str:
    return NO_LIMIT if p is None else f"{p:.1f}"


def limit_value(key: str) -> float | str:
    """The max_change_pct a tab key asks for: "No limit" is NO_CHANGE_LIMIT,
    since a missing limit is the optimiser's default (0.12.1); "By grade"
    is that default (None), each channel's grade limit."""
    if key == GRADE_LIMIT:
        return None
    return NO_CHANGE_LIMIT if key == NO_LIMIT else float(key)


def limit_text(key: str) -> str:
    if key == GRADE_LIMIT:
        return "Within each channel's grade limit"
    return "With no limit per channel" if key == NO_LIMIT else         f"Within ±{float(key):.0%} per channel"


def optimizer_limits(channel_limits: dict | None) -> list[str]:
    """The Optimiser tab's limits: the grade limits first when there are
    grades, then the fixed ones."""
    return ([GRADE_LIMIT] if has_grades(channel_limits) else []) + [limit_key(p) for p in OPTIMIZER_LIMITS]


def has_grades(channel_limits: dict | None) -> bool:
    """Whether the limits come from grades for these models."""
    return bool(channel_limits and channel_limits.get("grades_file") and not channel_limits.get("grades_mismatch"))


def page_limits(inputs: "Run | None", ms: ModelSet | None = None,
                source: tuple[Path, dict] | None = None) -> dict:
    """Each channel's default limit for the page, read as the tools read
    it (``grade_limits``), so the page's default plans are the tools':
    a run's own grades with the buying limits beside the run file; else
    the models folder's grades, as the server finds them and checks them
    against the models (``source``: the folder and the models' export
    folders, from ``source_folders``); else none (every channel ±30%, as a
    folder without grades gives)."""
    from .grade_limits import for_models_folder, from_grades, loaded_models
    from .grades import buying_limits
    if inputs and inputs.grades:
        from .grading import read_buying_limits
        lim = read_buying_limits(inputs.folder) if inputs.folder else buying_limits(None)
        return from_grades(inputs.grades, lim, grades_file=inputs.grades_file or "grades.json")
    if source is not None:
        folder, dirs = source
        return for_models_folder(folder, loaded_models(ms.models, dirs) if ms else None)
    return from_grades(None, buying_limits(None))


def source_folders(source: str | None) -> tuple[Path, dict]:
    """The models folder a ``--models`` source names and each model's
    export folder, as the server finds them (``models.workspace_dir`` and
    ``model_folders``)."""
    from .models import model_folders, workspace_dir
    env = (None if source is None else
           {"MMM_DATA_DIR": source} if Path(source).is_dir() else {"MMM_MODELS": source})
    return workspace_dir(env), model_folders(env)

# How names that are usually written in lower case in exports are shown.
KNOWN_LABELS = {
    "meridian": "Meridian", "pymc": "PyMC", "pymc-marketing": "PyMC-Marketing",
    "robyn": "Robyn", "hb": "hb (hierarchical Bayes)", "tv": "TV", "ctv": "CTV", "ooh": "OOH", "dooh": "DOOH",
    "seo": "SEO", "sem": "SEM", "ppc": "PPC", "crm": "CRM", "sms": "SMS",
}
CURVE_POINTS = 41


# --------------------------------------------------------------- formatting

def label(name: str) -> str:
    """Display name for a model or channel: known names get their usual
    spelling (pymc -> PyMC, tv -> TV), other all-lower-case names a capital
    first letter and spaces for underscores; anything else is left as given.
    Only the page uses labels; the embedded data keeps the export's names."""
    known = KNOWN_LABELS.get(name.lower())
    if known:
        return known
    if name == name.lower() and name.replace("_", "").isalpha():
        words = name.split("_")
        return " ".join([words[0].capitalize()] + words[1:])
    return name


def money(v: float | None, currency: str = "") -> str:
    """Compact money: $1.2M, $54k, $950."""
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return "n/a"
    sign = "−" if v < 0 else ""
    a = abs(v)
    sym = {"USD": "$", "CAD": "C$", "AUD": "A$", "EUR": "€", "GBP": "£"}.get(currency, "")
    if a >= 1e6:
        body = f"{a / 1e6:.2f}M"
    elif a >= 1e3:
        body = f"{a / 1e3:.1f}k" if a < 1e4 else f"{a / 1e3:.0f}k"
    else:
        body = f"{a:.0f}"
    return f"{sign}{sym}{body}" if sym else f"{sign}{body}{(' ' + currency) if currency else ''}"


def _pct(v: float | None) -> str:
    # Half up, like the page's JS (Math.round), so text and numbers agree.
    return "n/a" if v is None else f"{math.floor(v * 100 + 0.5)}%"


def _join(names: list[str]) -> str:
    names = list(names)
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


# ------------------------------------------------------------------ payload

def curve_bands(r: MMMResults, points: int = CURVE_POINTS) -> dict:
    """Each channel's response curve on a spend grid, with the credible band
    from the posterior draws, using Channel.predict like every tool does."""
    tail = (1 - r.ci_level) / 2
    out = {}
    for name in r.list_channels():
        c = r.channels[name]
        top = c.max_curve_spend
        grid = [top * i / (points - 1) for i in range(points)]
        row = {"current_spend": c.spend, "current_outcome": c.incremental_outcome,
               "max_curve_spend": top, "spend": grid,
               "mean": [c.predict(s) for s in grid]}
        if r.n_draws:
            per = [[c.predict(s, d) for d in range(r.n_draws)] for s in grid]
            if r.model_selection:   # the range across models, not a quantile
                row["lower"] = [min(v) for v in per]
                row["upper"] = [max(v) for v in per]
            else:
                row["lower"] = [quantile(v, tail) for v in per]
                row["upper"] = [quantile(v, 1 - tail) for v in per]
        out[name] = row
    return out


def band_label(r: MMMResults) -> str | None:
    """How the page names a model's interval."""
    if not r.n_draws:
        return None
    if r.model_selection:
        return f"range across {r.n_draws} models (model-selection spread, not a posterior)"
    return f"{r.ci_level:.0%} credible interval"


def gain_text(o: dict) -> str | None:
    """'a gain in 88% of posterior draws' or 'a gain in 12 of 15 models'."""
    if "models_with_gain" in o:
        k = o["models_with_gain"]
        return f"a gain in {k['count']} of {k['of']} models"
    if "probability_change_positive" in o:
        return f"a gain in {_pct(o['probability_change_positive'])} of posterior draws"
    return None


def scenario_inputs(r: MMMResults) -> dict:
    """What the JS scenario planner needs: the loaded curves and draws."""
    return {
        "ci_level": r.ci_level,
        "currency": r.currency,
        "money_outcome": r.money_outcome,        # whether spend can be taken off the outcome
        "interpolation": r.interpolation,
        "uncertainty_kind": r.uncertainty_kind,
        "channels": {
            n: {"spend": c.spend,
                "incremental_outcome": c.incremental_outcome,
                "curve": [list(p) for p in c.response_curve],
                "draws": [[list(p) for p in d] for d in c.draws][: r.n_draws]}
            for n, c in r.channels.items()
        },
        "interactions": [{"channel_a": i.channel_a, "channel_b": i.channel_b,
                          "lift": i.lift, "lift_draws": list(i.lift_draws[: r.n_draws])}
                         for i in r.interactions],
    }


def rhat_line(h: dict | None) -> str | None:
    """The health tab's R-hat line, on the shared standard's thresholds
    (health_rules), never a number of its own. None for a fit with no R-hat
    (Robyn, ARIMA). An undefined R-hat is the Convergence check failing."""
    h = h or {}
    if h.get("r_hat_undefined"):
        n = len(h["r_hat_undefined"])
        return (f"undefined for {n} parameter element{'s' if n != 1 else ''}, so the "
                "Convergence check fails")
    if h.get("max_r_hat") is None:
        return None
    where = f" ({h['max_r_hat_parameter']})" if h.get("max_r_hat_parameter") else ""
    return (f"{rhat_text(h['max_r_hat'])}{where}. Converged at {RHAT_PASS} or below; "
            f"up to {RHAT_REVIEW} needs a closer look; above {RHAT_REVIEW} fails")


def model_payload(r: MMMResults, health: dict | None = None, channel_limits: dict | None = None) -> dict:
    objectives = OBJECTIVES if r.n_draws else ("mean",)
    graded = ({GRADE_LIMIT: {obj: r.optimize_budget(objective=obj, channel_limits=channel_limits)
                             for obj in objectives}}
              if has_grades(channel_limits) else {})
    return {
        "summary": r.summary(),
        "roi": {n: r.channel_roi(n) for n in r.list_channels()},
        "contribution": r.channel_contribution(),
        # The tools' own health, unchanged; the shared standard's wording beside it.
        "health": health or r.model_health(),
        "standard": {"rhat_line": rhat_line(r.health), "status": model_status(r)},
        # Per limit, the mean plan and (with draws) the cautious one, which
        # maximises the 10th percentile of total outcome across draws; the
        # grade limits first, when there are grades.
        "optimizer": {**graded,
                      **{limit_key(p): {obj: r.optimize_budget(max_change_pct=limit_value(limit_key(p)),
                                                              objective=obj)
                                        for obj in objectives}
                         for p in OPTIMIZER_LIMITS}},
        "band": band_label(r),
        "curves": curve_bands(r),
        "scenario": scenario_inputs(r),
        **({"creatives": r.creative_effectiveness()} if r.creatives else {}),
    }


def plans_differ(plans: dict) -> bool:
    """Whether the cautious plan moves money differently from the mean one
    (by more than 0.5% of the budget on any channel)."""
    if "p10" not in plans:
        return False
    budget = plans["mean"]["total_scenario_spend"] or 1
    return any(abs(a["scenario_spend"] - b["scenario_spend"]) > 0.005 * budget
               for a, b in zip(plans["mean"]["channels"], plans["p10"]["channels"]))


def default_limit(optimizer: dict) -> str:
    """The limit the Optimiser tab opens on: the optimiser's own default,
    the same plan optimize_budget gives with no limit asked: each channel's
    grade limit when the page has grades (decision 2026-12-21), else ±30%
    (decision 2026-12-20). Until 0.12.1 it opened on "No limit" when the
    cautious plan differed there."""
    if GRADE_LIMIT in optimizer:
        return GRADE_LIMIT
    key = limit_key(change_limit(DEFAULT_MAX_CHANGE_PCT)["share"])
    return key if key in optimizer else NO_LIMIT


def evidence_payload(ms: ModelSet, labels: dict) -> dict | None:
    """The "Other evidence" tab: each benchmark's holdout forecast against
    every MMM's holdout predictions, and each MTA cross-check. Never part of
    the comparison's verdicts."""
    if not ms.evidence:
        return None
    out: dict = {"benchmarks": [], "mta": []}
    for name, b in ms.benchmarks.items():
        models = {}
        for m, r in ms.models.items():
            a = media_adds(m, r, b)
            models[m] = {**a, **{k: relabel(a[k], labels) for k in
                                 ("text", "weeks_compared", "holdout_caveat") if k in a},
                         "predictions": list(r.holdout_predictions)}
        ok = [m for m, a in models.items() if a.get("verdict") == "better"]
        weak = [m for m, a in models.items() if a.get("comparable") and m not in ok]
        # A model that couldn't be compared hasn't been shown to predict
        # better: it stays in the sentence, and "every" and "both" are said
        # only when every model on the page was compared.
        apart = [m for m, a in models.items() if not a.get("comparable")]
        lab = [labels["models"].get(m, m) for m in ok]
        if ok and not weak:
            who = (f"{lab[0]} predicts" if len(ok) == 1
                   else f"{_join(lab)} predict" if apart
                   else "Every model predicts" if len(ok) > 2 else "Both models predict")
            line = (who + " the held-out weeks better than a forecast using the same controls "
                          "but no media: " + ", ".join(
                              f"{labels['models'].get(m, m)} {_pct(models[m]['mape_improvement'])}"
                              for m in ok) + " lower MAPE.")
        elif weak:
            line = (f"{_join([labels['models'].get(m, m) for m in weak])} "
                    f"{'does' if len(weak) == 1 else 'do'} not beat a forecast using the same "
                    "controls but no media: treat their channel results with caution.")
        else:
            line = ""
        if apart:
            # The reasons differ by model (other weeks, other data, no
            # holdout error exported) and each model's row gives its own.
            names = _join([labels["models"].get(m, m) for m in apart])
            rows = "its row says" if len(apart) == 1 else "their rows say"
            line = (f"{line} {names} couldn't be compared with it ({rows} why)." if line else
                    f"{names} couldn't be compared with the benchmark ({rows} why).")
        out["benchmarks"].append({"name": name, **b.summary(), "forecast": list(b.forecast),
                                  "models": models, "takeaway": line})
    for name, e in ms.mta.items():
        x = mta_crosscheck(e, ms.models, name=name)
        x["summary_label"] = relabel(x["summary"], labels)
        x["warnings_label"] = [relabel(w, labels) for w in x["warnings"]]
        out["mta"].append({"name": name, **e.describe(), "crosscheck": x,
                           "thresholds": {"more": MTA_MORE, "less": MTA_LESS}})
    return out


def model_status(r: MMMResults) -> str:
    """The model's status on the shared standard (health_rules), as the
    report judges it: PASS, REVIEW, FAIL, or UNKNOWN without diagnostics."""
    return (apply_standard(r.health).get("status") if r.health else None) or "UNKNOWN"


def failed_model(name: str, r: MMMResults, shown: str) -> dict:
    """A model left out of the page: its name and its failing checks, never
    a result. Matches the report's A17."""
    checks = [{"name": c["name"], "status": c["status"], "message": c.get("message", "")}
              for c in apply_standard(r.health).get("checks", []) if c.get("status") == "FAIL"]
    names = _join([c["name"].lower() for c in checks]) or "the shared health standard"
    return {"model": name, "label": shown, "checks": checks,
            "notice": f"{shown} fails {names}, so none of its results are on this page. "
                      "Its checks are under Model health."}


def _generator() -> str:
    try:
        return f"rapid-mmm {version('rapid-mmm')}"
    except PackageNotFoundError:  # pragma: no cover
        return "rapid-mmm dev"


def _run_notes(run: dict, channel_labels: dict) -> list[str]:
    from .report.data import run_notes   # imported here, as load_run does
    return run_notes(run, channel_labels)


def _region_label(region_labels: dict | None, geo: str) -> str:
    from .report.data import region_label   # imported here, as load_run does
    return region_label(region_labels, geo)


def build_payload(ms: ModelSet, labels: dict | None = None, inputs: "Run | None" = None,
                  source: tuple[Path, dict] | None = None) -> dict:
    """The page's data. Models failing the shared health standard are taken
    out first, so no card, chart, comparison, optimiser or planner uses them;
    they are listed with their failing checks. With none left, the page is
    health only. ``labels``: display names for models (from a run file);
    ``inputs``: a run file's grades, registry and readout checks;
    ``source``: without a run file, the models folder and the models'
    export folders (``source_folders``), whose grades set the optimiser's
    default limits, as the server reads and checks them."""
    shown = {m: (labels or {}).get(m) or label(m) for m in ms.names}
    failed = [failed_model(m, r, shown[m]) for m, r in ms.models.items() if model_status(r) == "FAIL"]
    out = {f["model"] for f in failed}
    if len(out) == len(ms.names):
        return {"generator": _generator(), "health_only": True, "default_model": None, "models": [],
                "per_model": {}, "compare": None, "evidence": None, "takeaways": {},
                "optimizer_limits": [limit_key(p) for p in OPTIMIZER_LIMITS],
                "labels": {"models": shown, "channels": {}}, "failed_models": failed}
    if out:
        ms = ModelSet({m: r for m, r in ms.models.items() if m not in out}, ms.evidence)
    payload = _build_payload(ms, {m: shown[m] for m in ms.names}, inputs, source)
    payload["failed_models"] = failed
    return payload


EXCLUDED = re.compile(r"^experiment (\S+) \(revision \d+\) is excluded from calibration: (.*)$", re.S)
KIND_TEXT = {"in_model": "in-model", "prior": "as a prior", "objective": "in model selection"}


def _cal_kind(r: MMMResults, t: dict) -> str:
    if "in_model" in t or r.calibration_kind == "likelihood":
        return "in_model"
    if "converted_prior" in t:
        return "prior"
    return "objective" if r.calibration_kind == "objective" else "prior"


SET_ASIDE = "Set aside in the registry before calibration."
# Every other reason a fit left a test out, from the notes its export keeps
# (registry.matching and calibration_for), in the page's words: the notes are
# the analyst's. The first match wins.
NOTE_OF = re.compile(r"^experiment ([a-z0-9][a-z0-9_-]*)(?: \(revision \d+\))?(?=[ :])(.*)$", re.S)
# Notes that refuse nothing: a test not yet run, or a caution about one that
# is used. A later note may still refuse the same test.
NOT_A_REFUSAL = re.compile(r"has no analysed (?:lift|interaction) yet|is used, but|used as registered|"
                           r"its lift row sits at|calibration as conservative|may look more precise")
REFUSALS = (
    ("two analysis methods disagree", "Its two analysis methods disagree."),
    ("only one analysis method ran", "Only one analysis method ran, and calibration needs two that agree."),
    ("placebo readout", "Its placebo check failed or wasn't complete."),
    ("synthetic control", "Its synthetic control failed its own checks."),
    ("gives no spend for", "Its record leaves out part of the spend it changed."),
    # True of a planned test too: exports from before 0.12 word one this way.
    ("outside the data period", "Its weeks aren't all in the period the model was fitted on."),
    ("geos the model doesn't have", "Its regions aren't all in the model."),
    ("interaction", "It tested two channels together, which this model can't use."),
    ("and this model is in", "It is measured in another currency than the model."),
    ("and this model explains", "It measured something other than what the model explains."),
    ("own data_source", "It comes from another kind of data than the model."),
    ("is a go-dark, so it isn't read", "It switched the channel off, which this model can only use through "
                                       "another calibration method."),
    ("national weekly spend before the test", "The channel's national spend before the test isn't known."),
    ("measured / predicted is positive", "Its result and the model's own prediction of it don't agree on "
                                         "direction often enough."),
)


def _refusal(rest: str) -> str:
    return next((say for key, say in REFUSALS if key in rest), "This model couldn't use it for calibration.")


def calibration_payload(r: MMMResults, exp_channel: dict, labels: dict,
                        why: dict | None = None) -> dict:
    """Fix 3: each channel's calibration status for one model, worded here.

    "calibrated by <test id>, in-model" (simulated inside the model, or an
    extra observation), "…, as a prior" (Meridian's ROI prior),
    "…, in model selection" (Robyn's objective); "refused: no usable test"
    when the fit searched the registry and every test for the channel was left
    out, set aside by a person or refused by the registry's own rules
    (``REFUSALS``); "not calibrated"; or "not recorded" for an export that
    doesn't say. A calibrated channel lists any other test of its that was.
    Set-aside tests whose channel isn't known (no registry from a run file)
    are listed under ``set_aside``.

    The reason shown is the register's (``why``, A15's wording), never the
    export's own note: those are written for the analyst and can cite the
    data's answer key. A test the run's registry doesn't hold gets the
    register's first sentence only."""
    from .export_common import calibration_tests

    # A list (older exports) is the tests the fit used from the registry,
    # so the registry was searched and calibration wasn't off (v0.12).
    ce = calibration_tests(r.calibration_experiments)
    searched = bool(ce.get("registry") or ce.get("used"))
    refused: dict[str, list[dict]] = {}
    set_aside = []
    used_ids = {u.get("id") for u in ce.get("used") or [] if isinstance(u, dict)}
    # A config can supply a test's rows itself, whatever the registry says of
    # it: it calibrated the model, so it is never also listed as set aside.
    for ts in r.calibration.values():
        used_ids |= {t.get("experiment") for t in (ts if isinstance(ts, list) else [ts]) if isinstance(t, dict)}
    told = set()
    for note in ce.get("notes") or []:
        m = EXCLUDED.match(note)
        if m:
            test = m.group(1)
            reason = (why or {}).get(test) or SET_ASIDE
        else:
            # v0.12: a test left out for any other reason was dropped here,
            # and its channel read "not calibrated". ``why`` isn't used: the
            # register only knows the tests a person set aside.
            m = NOTE_OF.match(note)
            if not m or NOT_A_REFUSAL.search(m.group(2)):
                continue
            test, reason = m.group(1), _refusal(m.group(2))
        if test in told or test in used_ids:
            continue
        told.add(test)
        ch = exp_channel.get(test)
        (refused.setdefault(ch, []) if ch else set_aside).append({"test": test, "reason": reason})
    # Calibration off: the fit's registry search was switched off and it
    # calibrated no channel from its own config either.
    off = bool(ce) and not searched and not any(r.calibration.values())
    out = {}
    for c in r.list_channels():
        tests = r.calibration.get(c)
        tests = tests if isinstance(tests, list) else [tests] if tests else []
        if tests:
            kinds = sorted({_cal_kind(r, t) for t in tests})
            ids = [t.get("experiment") or (f"the lift test of {t['start_date']} to {t['end_date']}"
                                           if t.get("start_date") and t.get("end_date") else "a lift test")
                   for t in tests]
            out[c] = {"status": "calibrated", "tests": ids, "kinds": kinds,
                      "text": f"calibrated by {_join(ids)}, " + " and ".join(KIND_TEXT[k] for k in kinds),
                      "note": r._calibration_for(c)["note"]}
        elif r.calibration_unknown:
            # A re-export that couldn't carry the fit's calibration record:
            # it may be calibrated, so it never reads "not calibrated" (v0.12).
            out[c] = {"status": "calibration unknown",
                      "text": "calibration unknown: the record wasn't carried over when the model "
                              "was re-exported, so it's graded as if calibrated"}
        elif c in refused:
            out[c] = {"status": "refused", "text": "refused: no usable test", "refused": refused[c]}
        elif off:
            out[c] = {"status": "calibration off", "text": "not calibrated (calibration off for this fit)"}
        elif r.calibration_recorded or ce:
            out[c] = {"status": "not calibrated", "text": "not calibrated"}
        else:
            out[c] = {"status": "not recorded", "text": "not recorded"}
        if c in refused and "refused" not in out[c]:
            out[c]["refused"] = refused[c]
    return {"channels": out, "set_aside": set_aside,
            "registry": "searched" if searched else "off" if ce else None}


def grades_payload(grades: dict | None, channels: list[str], labels: dict | None = None) -> dict:
    """Fix 6: the channel's grades (the run's ``grades.json`` headline) and
    what would raise them; "not graded" for every channel without one.
    0.12.1: each graded channel's four answers for the evidence view, in
    grades.json's words with the page's labels; the buying line and the
    next steps are the report's own (``report.answers.answer_block``), so
    the page and the report can't give different steps
    (docs/design/grades_wording.md)."""
    from .report.answers import STANDING_LINE
    head = (grades or {}).get("headline") or {}
    labels = labels or {"models": {}, "channels": {}}
    engine = {}
    if head:
        from .report.appendix import grade_model_labels
        # grades.json's model ids aren't always the run's names (business C).
        engine = grade_model_labels(grades, labels["models"])
        labels = {**labels, "models": {**engine, **labels["models"]}}
    out = {}
    for c in channels:
        g = head.get(c)
        if g:
            raise_ = (g.get("raise_grade") or {}).get("action")
            main = [REASON_WORDS.get(s, s) for s in sorted({s for v in (g.get("set_by") or {}).values() for s in v})]
            also = [REASON_WORDS.get(s, s) for s in also_limited_by(g)]
            out[c] = {"roi": g.get("roi_grade"), "curve": g.get("curve_grade"), "raise": raise_,
                      "roi_text": f"grade {g.get('roi_grade')}", "curve_text": f"grade {g.get('curve_grade')}",
                      "raise_text": raise_text(g["raise_grade"], labels) if raise_ else None,
                      "set_by_text": f"{SET_BY_LABEL}: {'; '.join(main)}" if main else None,
                      "also_text": f"{ALSO_LABEL}: {'; '.join(also)}" if also else None,
                      **four_answers_payload(g, grades, labels, engine, c)}
        else:
            out[c] = {"roi": None, "curve": None, "raise": None,
                      "roi_text": "not graded", "curve_text": "not graded", "raise_text": None,
                      "set_by_text": None, "also_text": None, "questions": None}
    return {"graded": bool(head), "channels": out, "standing": STANDING_LINE}


def raise_text(r: dict, labels: dict) -> str:
    """"to raise it: …", grades' steps relabelled (channel names as the page
    shows them), with no closing full stop: the page adds its own."""
    text = minus_signs(relabel(action_text(r), labels)).rstrip(".")
    return f"to raise it: {text[:1].lower()}{text[1:]}"


def four_answers_payload(h: dict, grades: dict, labels: dict, engine: dict, channel: str) -> dict:
    """One headline's four answers for the evidence view: grades.json's own
    wording relabelled, with "Nothing needed." where the report has it
    (an answer above the grade's letter); the buying line and the steps
    from the report's block for the same channel."""
    from .grades import QUESTIONS
    from .report.answers import NOTHING
    qs, grade = h.get("questions"), h.get("roi_grade")
    if not qs or not grade:
        return {"questions": None}
    from .report import rules
    from .report.answers import answer_block
    from .report.business import low_label
    names = labels["channels"]
    block = answer_block(h, grades.get("models") or {}, channel=channel, lab=names.get(channel, channel),
                         low=low_label(names.get(channel, channel)),
                         lows=lambda cs: rules.join([low_label(names.get(c, c)) for c in cs]), engine=engine,
                         limits_from=(grades.get("buying_limits") or {}).get("from", "default"))

    def rl(text):
        return minus_signs(relabel(text or "", labels))
    rows = []
    for q, r in zip(QUESTIONS, block["rows"]):
        a = qs[q]
        rows.append({"q": q, "question": a["question"], "answer": a["answer"], "letter": a["letter"],
                     "reason": rl(a["reason"]), "found": rl(a["found"]), "evidence": rl(a["evidence"]),
                     "fix": NOTHING if r["fix"] == NOTHING else rl(a["fix"])})
    return {"questions": rows, "grade_words": h.get("grade_words"),
            "steps": [list(s) for s in block["steps"]], "buying_text": block["buying"]}


def register_payload(inputs: "Run", ms: ModelSet, labels: dict) -> dict:
    """Fix 5: the experiments register, worded as the report's A15
    (``report.appendix.register_entries``), with each model on the page that
    was calibrated with the test."""
    from .export_common import calibration_tests
    from .report.appendix import register_entries

    rows = []
    for e in register_entries(inputs.experiments, inputs.readout_checks, inputs.grades):
        rec = e["record"]
        lift = rec.get("lift") or {}
        by = [m for m, r in ms.models.items()
              if any(u.get("id") == rec["id"]
                     for u in calibration_tests(r.calibration_experiments).get("used") or [])]
        rows.append({"id": rec["id"], "channel": rec.get("channel"),
                     "test": f"{inputs.channel_labels.get(rec.get('channel')) or labels['channels'].get(rec.get('channel')) or label(rec.get('channel') or '')} "
                             f"{(rec.get('design_type') or '').replace('_', ' ')}",
                     "regions": ", ".join(inputs.region_labels.get(g) or label(g)
                                          for g in (rec.get("geos") or {}).get("treatment", [])),
                     "start": rec.get("start_date"), "weeks": rec.get("weeks"),
                     "lift": lift.get("estimate"), "lift_ci": lift.get("ci"), "currency": rec.get("currency"),
                     "lift_pct": e["lift_pct"], "lift_pct_range": e["lift_pct_range"],
                     "status": e["status"], "why": e["why"],
                     "calibrated": [labels["models"].get(m, m) for m in by]})
    from .report.fmt import count_word
    used = sum(r["status"] == "used" for r in rows)
    aside = sum(r["status"] == "set aside" for r in rows)
    n = len(rows)
    if any(r["status"] == "not graded" for r in rows):
        head = (f"{count_word(n).capitalize()} test{'s' if n != 1 else ''} registered: {count_word(aside)} "
                "set aside, and none used as evidence yet because the channels aren't graded.")
    else:
        unused = sum(r["status"] == "not used" for r in rows)
        head = (f"{count_word(n).capitalize()} test{'s' if n != 1 else ''} registered: "
                f"{count_word(used)} used as evidence"
                + (f", {count_word(aside)} set aside and {count_word(unused)} not used." if unused
                   else f" and {count_word(aside)} set aside."))
    return {"rows": rows, "headline": head}


def left_out_weeks(r) -> set[tuple[str, str]] | None:
    """The region-weeks a fit left out, as its export records them: Meridian's
    ``health.masked_geo_weeks``, hb's ``notes.plan_options.excluded_geo_weeks``.
    None when the export doesn't say (PyMC-Marketing's exports record none)."""
    health = getattr(r, "health", None) or {}
    if "masked_geo_weeks" in health:
        return {tuple(w) for w in health["masked_geo_weeks"] or []}
    plan = (getattr(r, "notes", None) or {}).get("plan_options")
    if isinstance(plan, dict) and "excluded_geo_weeks" in plan:
        return {tuple(w) for w in plan["excluded_geo_weeks"] or []}
    return None


_COUNT = {1: "one", 2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight", 9: "nine"}


def not_compared_text(split: dict[str, list[str]], labels: dict, models: dict | None = None,
                      region_labels: dict | None = None, has_notes: bool = False) -> str:
    """Why a page shows its models side by side but has no comparison, for a
    client: what differs between the fits, never file names. The weeks a fit
    left out are named when every model records them and one group of fits
    left out more than the rest; otherwise the text says only that the data
    differed (the files' columns aren't recorded in an export)."""
    see = "; see the data note" if has_notes else ""
    weeks = {m: left_out_weeks(r) for m, r in (models or {}).items()}
    groups = list(split.values())
    if len(groups) == 2 and weeks and all(w is not None for w in weeks.values()):
        sets = [{frozenset(weeks[m]) for m in g} for g in groups]
        if all(len(s) == 1 for s in sets):
            (a,), (b,) = sets
            for more, less, who in ((a, b, groups[0]), (b, a, groups[1])):
                extra = more - less
                if less < more:
                    n = len(extra)
                    places = _join(sorted({_region_label(region_labels, g) for g, _ in extra}))
                    return (f"{_join([labels.get(m, m) for m in who])} "
                            f"{'was' if len(who) == 1 else 'were'} fitted with "
                            f"{_COUNT.get(n, str(n))} more week{'s' if n > 1 else ''} left out "
                            f"({places}{see}), so {'its' if len(who) == 1 else 'their'} results "
                            "aren't compared line by line with the other models.")
    return ("The models were fitted on different data, so their results aren't compared line by line"
            + (". The data note above says what differs" if has_notes else "")
            + ". Each model's own numbers stand.")


def _build_payload(ms: ModelSet, model_labels: dict, inputs: "Run | None" = None,
                   source: tuple[Path, dict] | None = None) -> dict:
    limits = page_limits(inputs, ms, source)
    per_model = {name: model_payload(r, ms.model_health(name), limits)
                 for name, r in ms.models.items()}
    # Fits on different data files (business D's Meridian on its own
    # region-masked file) are shown side by side but never compared: no
    # Compare tab, and the overview says why.
    split = data_files(ms.models) if len(ms.names) > 1 else None
    comparison = (compare_models(ms.models, evidence=ms.evidence, channel_limits=limits)
                  if len(ms.names) > 1 and not split else None)
    payload = {
        "generator": _generator(),
        "default_model": ms.default,
        "models": [row for row in ms.describe() if row["kind"] == "mmm"],
        "per_model": per_model,
        "compare": comparison,
        "optimizer_limits": optimizer_limits(limits),
    }
    payload["default_optimizer_limit"] = default_limit(per_model[ms.default]["optimizer"])
    channels = sorted({c for r in ms.models.values() for c in r.channels})
    names = inputs.channel_labels if inputs else {}
    payload["labels"] = {"models": dict(model_labels),
                         "channels": {c: names.get(c) or label(c) for c in channels}}
    payload["not_compared"] = (not_compared_text(split, payload["labels"]["models"], ms.models,
                                                 inputs.region_labels if inputs else None,
                                                 bool(inputs and inputs.notes))
                               if split else None)
    payload["synthetic"] = inputs.synthetic if inputs else None
    payload["data_notes"] = (_run_notes({"notes": inputs.notes}, payload["labels"]["channels"])
                             if inputs else [])
    add_health_text(per_model, payload["labels"])
    payload["evidence"] = evidence_payload(ms, payload["labels"])
    if comparison:
        # The intro names the models on this page, by the page's labels. It
        # goes in its own field: payload["compare"] stays the tool's output.
        ml = payload["labels"]["models"]
        bm = comparison["basis_models"]
        payload["compare_basis"] = basis_text([ml.get(m, m) for m in bm["direct"]],
                                              [ml.get(m, m) for m in bm["with_synergy"]])
        payload["compare_summary"] = relabel(comparison["summary"], payload["labels"])
        payload["compare_warnings"] = [relabel(w, payload["labels"])
                                       for w in comparison["warnings"]]
    payload["takeaways"] = takeaways(ms, payload)
    payload["limit_notes"] = limit_notes(per_model, payload["labels"])
    exps = list(inputs.experiments) if inputs else []
    exp_channel = {x["id"]: x.get("channel") for x in exps}
    why = {}
    if exps:
        from .report.appendix import register_entries
        why = {e["record"]["id"]: e["why"]
               for e in register_entries(exps, inputs.readout_checks, inputs.grades)}
    payload["calibration"] = {m: calibration_payload(r, exp_channel, payload["labels"], why)
                              for m, r in ms.models.items()}
    payload["grades"] = grades_payload(inputs.grades if inputs else None, channels, payload["labels"])
    payload["register"] = register_payload(inputs, ms, payload["labels"]) if exps else None
    geos = sorted({g for r in ms.models.values() for g in r.geos})
    if geos:
        payload["geos"] = geos
        # The Geo picker's names: the run file's region names, as in the report.
        payload["geo_labels"] = {g: _region_label(inputs.region_labels if inputs else None, g)
                                 for g in geos}
        payload["geo_payloads"] = {g: geo_payload(ms, g, payload["labels"], limits) for g in geos}
    return payload


def geo_payload(ms: ModelSet, geo: str, labels: dict, channel_limits: dict | None = None) -> dict:
    """The per-model sections and takeaways for one geo, for the page's geo
    selector: each geo-level model's own curves, spend and synergy there.
    Models without that geo are left out; the comparison stays national.
    ``channel_limits``: the grade limits, as on the national page."""
    sub = ModelSet({m: r.for_geo(geo) for m, r in ms.models.items() if geo in r.geos})
    out = {"models": list(sub.models), "labels": labels, "compare": None,
           "per_model": {m: model_payload(r, ms.model_health(m), channel_limits)
                         for m, r in sub.models.items()}}
    add_health_text(out["per_model"], labels)
    out["takeaways"] = takeaways(sub, out)
    out["limit_notes"] = limit_notes(out["per_model"], labels)
    return out


def limit_notes(per_model: dict, labels: dict) -> dict:
    """Each plan's limit note with the page's channel names, by model,
    limit tab and objective; the plans stay as the tools give them."""
    return {m: {lim: {obj: minus_signs(relabel(plan["optimizer"]["limit_note"], labels))
                      for obj, plan in by_obj.items() if (plan.get("optimizer") or {}).get("limit_note")}
                for lim, by_obj in pm["optimizer"].items()}
            for m, pm in per_model.items()}


def add_health_text(per_model: dict, labels: dict) -> None:
    """The health tab's sentences with channel and model names as labels
    (the run file's, else ``label``): warnings, check messages and notes,
    beside the tools' own health block, which stays as the tools give it."""
    def say(text: str) -> str:
        return minus_signs(relabel(text, labels))

    for pm in per_model.values():
        h = pm["health"]
        pm["health_text"] = {
            "warnings": [say(w) for w in h.get("warnings") or []],
            "checks": [say(c.get("message") or "") for c in h.get("checks") or []],
            "notes": [say(n) for n in ([h["notes"]] if isinstance(h.get("notes"), str)
                                       else h.get("notes") or [])],
        }


# A hyphen that starts a number (after a space, a bracket or the start):
# "R-squared = -2.1855". Not one between digits (dates, "lags 0-4") or
# inside a word (R-hat).
_HYPHEN_MINUS = re.compile(r"(?<![\w.\-])-(?=\d)")


def minus_signs(text: str) -> str:
    """An export's own text with the minus sign "−" for negative numbers."""
    return _HYPHEN_MINUS.sub("−", text)


def relabel(text: str, labels: dict) -> str:
    """compare_models' summary with model and channel names as labels."""
    names = {**labels["channels"], **labels["models"]}
    if not names:
        return text
    pattern = re.compile(r"(?<![\w-])(" + "|".join(
        re.escape(n) for n in sorted(names, key=len, reverse=True)) + r")(?![\w-])")
    return pattern.sub(lambda m: names[m.group(1)], text)


# ---------------------------------------------------------------- takeaways

def _they(clause: str) -> str:
    """A shared agreement clause after the sentence has named the models."""
    return "they " + clause[len("the models "):] if clause.startswith("the models ") else clause


def takeaways(ms: ModelSet, payload: dict) -> dict:
    """One plain sentence above each chart, written from the embedded numbers."""
    pm = payload["per_model"]
    names = ms.names
    lab = {**payload["labels"]["channels"], **payload["labels"]["models"]}

    def L(name: str) -> str:
        return lab.get(name, name)

    def J(items) -> str:
        return _join([L(i) for i in items])
    t: dict = {"overview": {}, "contribution": {}, "curves": {}, "optimizer": {},
               "health": {}}

    for m in names:
        s = pm[m]["summary"]
        cur = s["currency"]
        line = (f"{L(m)}: {money(s['total_spend'], cur)} of media drove "
                f"{money(s['total_incremental_outcome'], cur)} of incremental "
                f"{s['outcome']}, {s['total_roi']:.2f} per unit of spend")
        if s.get("total_roi_ci"):
            lo, hi = s["total_roi_ci"]
            line += (f" (range {lo:.2f} to {hi:.2f} across {ms.get(m).n_draws} models)"
                     if ms.get(m).model_selection else
                     f" ({s['ci_level']:.0%} interval {lo:.2f} to {hi:.2f})")
        t["overview"][m] = line + "."

    tops = {m: max(pm[m]["roi"].values(), key=lambda x: x["roi"])["channel"] for m in names}
    if len(set(tops.values())) == 1:
        top = next(iter(tops.values()))
        roi = (f"{L(top)} has the highest ROI in "
               + ("both models" if len(names) == 2 else "every model" if len(names) > 1
                  else "the model"))
    else:
        roi = "The models disagree on the best channel: " + "; ".join(
            f"{L(m)} says {L(c)}" for m, c in tops.items())
    cmp = payload["compare"]
    if cmp:
        # The report's cross-check wording (compare.agreement_clause): a
        # disagreement with one model apart names that model.
        by: dict = {"disagree": [], "inconclusive": []}
        apart: dict[str, list[str]] = {}
        for c in cmp["channels"]:
            v, who = named_verdict(c["verdict"], c.get("outlier"), lambda k: L(k) if k in names else None)
            if v == "outlier":
                apart.setdefault(who, []).append(c["channel"])
            elif v in by:
                by[v].append(c["channel"])
        if by["disagree"]:
            roi += "; " + _they(agreement_clause("disagree", J(by["disagree"]), len(by["disagree"])))
        for who, chs in apart.items():
            roi += "; " + agreement_clause("outlier", J(chs), len(chs), who)
        if by["inconclusive"]:
            roi += "; " + agreement_clause("inconclusive", J(by["inconclusive"]), len(by["inconclusive"]))
    t["roi"] = roi + "."

    below = {m: sorted(n for n, x in pm[m]["roi"].items()
                       if x["mroi"] is not None and x["mroi"] < 1) for m in names}
    # A channel with no marginal ROI hasn't been shown to pay back: it is
    # named, and "every channel" is said only when every one has a number.
    unknown = {m: sorted(n for n, x in pm[m]["roi"].items() if x["mroi"] is None) for m in names}
    missing = "; ".join(f"{J(v)} in {L(m)}" for m, v in unknown.items() if v)
    known = any(x["mroi"] is not None for m in names for x in pm[m]["roi"].values())
    if any(below.values()):
        parts = [f"{J(v)} in {L(m)}" for m, v in below.items() if v]
        t["mroi"] = ("Marginal ROI below 1 means the next unit of spend returns less than "
                     f"it costs: {'; '.join(parts)}.")
    elif not known:
        t["mroi"] = ("No model gives a marginal ROI, so whether the next unit of spend pays "
                     "back isn't known.")
    elif missing:
        t["mroi"] = ("Where a marginal ROI was estimated, the next unit of spend still "
                     "returns more than it costs.")
    else:
        t["mroi"] = "Every channel's next unit of spend still returns more than it costs."
    if missing and known:
        t["mroi"] += f" No marginal ROI for {missing}."

    for m in names:
        c = pm[m]["contribution"]
        top = max(c["channels"], key=lambda x: x["incremental_outcome"])
        line = ((f"In {L(m)}, baseline" if len(names) > 1 else "Baseline")
                + f" is {_pct(c['baseline_share'])} of {c['outcome']}; "
                f"{L(top['channel'])} is the largest media contributor at "
                f"{_pct(top['share_of_total'])}")
        if c["interactions"]:
            syn = sum(i["share_of_total"] or 0 for i in c["interactions"])
            line += f", and synergy adds {_pct(syn)}"
        t["contribution"][m] = line + "."

        rois = pm[m]["roi"]
        ratio = {n: x["mroi"] / x["roi"] for n, x in rois.items()
                 if x["mroi"] is not None and x["roi"]}
        if ratio:
            sat = min(ratio, key=ratio.get)
            t["curves"][m] = (f"In {L(m)}, {L(sat)} is closest to saturation: its next unit of "
                              f"spend returns {rois[sat]['mroi']:.2f}, against "
                              f"{rois[sat]['roi']:.2f} on average.")
        bent = [n for n, x in rois.items() if x.get("curve_shape")
                and not x["curve_shape"]["concave"]]
        if bent:
            t["curves"][m] = (t["curves"].get(m, "") + f" {J(bent)}'s curve "
                              + ("is" if len(bent) == 1 else "are")
                              + " S-shaped: returns on extra spend rise before they fall, "
                              "so marginal ROI isn't lowest at the top.").strip()

        cur = pm[m]["summary"]["currency"]
        t["optimizer"][m] = {}
        for key, plans in pm[m]["optimizer"].items():
            o = plans["mean"]
            moves = sorted(o["channels"], key=lambda x: x["scenario_spend"] - x["current_spend"])
            cut, add = moves[0], moves[-1]
            delta = cut["current_spend"] - cut["scenario_spend"]
            line = (f"{limit_text(key)}, {L(m)} would move about "
                    f"{money(delta, cur)} out of {L(cut['channel'])} and most into "
                    f"{L(add['channel'])}, for an expected "
                    f"{'gain' if o['total_change'] >= 0 else 'change'} of "
                    f"{money(o['total_change'], cur)}")
            g = gain_text(o)
            line += f" ({g})." if g else "."
            c = plans.get("p10")
            if c:
                same = not plans_differ(plans)
                if same:
                    line += " The cautious plan is the same."
                else:
                    line += (f" The cautious plan gives up "
                             f"{money(o['total_change'] - c['total_change'], cur)} of expected "
                             f"gain to raise the 10th-percentile outcome by "
                             f"{money(c['optimizer']['scores']['p10_total_outcome'] - o['optimizer']['scores']['p10_total_outcome'], cur)}"
                             + (f" ({gain_text(c)})." if gain_text(c) else "."))
            t["optimizer"][m][key] = line

        h = pm[m]["health"]
        n = len(h["warnings"])
        line = f"{L(m)} is {h['verdict'].lower()}"
        line += f" with {n} warning{'s' if n != 1 else ''}" if n else ""
        fit = h.get("fit") or {}
        level = "national" if "national" in fit else next(iter(fit), None)
        test = (fit.get(level) or {}).get("test") if level else None
        if test and test.get("r_squared") is not None and test.get("mape") is not None:
            line += (f"; on held-out weeks R² is {test['r_squared']:.2f} and the "
                     f"average error {test['mape']:.1%}")
        t["health"][m] = line + "."

    if cmp:
        # Same verdicts and words as the Channels tab and slide 11.
        by = {"agree": [], "disagree": [], "inconclusive": []}
        apart2: dict[str, list[str]] = {}
        for c in cmp["channels"]:
            v, who = named_verdict(c["verdict"], c.get("outlier"), lambda k: L(k) if k in names else None)
            if v == "outlier":
                apart2.setdefault(who, []).append(c["channel"])
            elif v in by:
                by[v].append(c["channel"])
        parts = [agreement_clause(v, J(by[v]), len(by[v])) for v in ("agree", "disagree") if by[v]]
        parts += [agreement_clause("outlier", J(chs), len(chs), who) for who, chs in apart2.items()]
        if by["inconclusive"]:
            parts.append(agreement_clause("inconclusive", J(by["inconclusive"]), len(by["inconclusive"])))
        conflicts = [c["channel"] for c in cmp["optimizer"]["channels"]
                     if c["verdict"] == "conflict"]
        if conflicts:
            parts.append(f"the models give opposite budget advice on {J(conflicts)}")
        if not parts:
            parts.append("the models have no channels in common")
        line = "; ".join([parts[0]] + [_they(p) for p in parts[1:]])
        t["compare"] = line[:1].upper() + line[1:] + "."
    t["scenario"] = ("Move the sliders to try a budget; the change is against current "
                     "spend, computed on every posterior draw"
                     + (" (for Robyn, on each of its Pareto-optimal models)"
                        if any(ms.get(m).model_selection for m in names) else "") + ".")
    return t


# --------------------------------------------------------------------- page

def render(payload: dict, title: str = "Rapid MMM dashboard") -> str:
    template = (ASSETS / "template.html").read_text(encoding="utf-8")
    data = json.dumps(payload, separators=(",", ":"), allow_nan=False)
    # No "<" at all inside the <script> block, so the data can never close
    # the tag or open a comment; "<" is the same character to JSON.
    data = data.replace("<", "\\u003c")
    parts = {
        "__TITLE__": _html_escape(title),
        "__CHART_URL__": CHART_JS_URL,
        "__CHART_SRI__": CHART_JS_SRI,
        "/*__CSS__*/": (ASSETS / "style.css").read_text(encoding="utf-8"),
        "/*__MMM_JS__*/": (ASSETS / "mmm.js").read_text(encoding="utf-8"),
        "/*__APP_JS__*/": (ASSETS / "app.js").read_text(encoding="utf-8"),
        "__DATA__": data,
    }
    for key in parts:
        if key not in template:
            raise InternalError(f"template is missing {key}")
    # One pass, so text inside the data or scripts is never re-substituted.
    pattern = re.compile("|".join(re.escape(k) for k in parts))
    return pattern.sub(lambda m: parts[m.group(0)], template)


def _html_escape(s: str) -> str:
    return (s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&quot;"))


def _clean(obj):
    """NaN/inf -> None so the JSON is strict."""
    if isinstance(obj, float):
        return obj if math.isfinite(obj) else None
    if isinstance(obj, dict):
        return {k: _clean(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_clean(v) for v in obj]
    return obj


@dataclass
class Run:
    """A report run file's inputs, for the dashboard: its models with the
    report's display names, and the optional grades, registered experiments
    and readout checks. Every file goes through the report's reader, which
    refuses truth files."""
    models: ModelSet
    labels: dict[str, str]
    grades: dict | None = None
    # The run file's folder, where buying_limits.json is read from, and the
    # grades file's path as the run file names it.
    folder: Path | None = None
    grades_file: str | None = None
    experiments: list[dict] = field(default_factory=list)
    readout_checks: dict | None = None
    channel_labels: dict[str, str] = field(default_factory=dict)
    region_labels: dict[str, str] = field(default_factory=dict)
    # Set only when the run file says "synthetic": true; its "case_study" link.
    synthetic: dict | None = None
    # The run file's "notes" on the data, checked at load; the page puts the
    # channel labels in (report.data.run_notes, as the report's A19 does).
    notes: list[str] = field(default_factory=list)


SYNTHETIC_NOTE = ("Synthetic business: the true returns are known. "
                  "The case study shows where these models are wrong.")


def synthetic_flag(run: dict) -> dict | None:
    """A run file marks a synthetic business with ``"synthetic": true`` and
    an https ``"case_study"`` link; anything else is not synthetic."""
    if run.get("synthetic") is not True:
        return None
    link = run.get("case_study")
    if not (isinstance(link, str) and link.startswith("https://")):
        raise UserValueError(
            what=f'the run file marks the business as synthetic, but its "case_study" link is {link!r}.',
            why='a synthetic run needs an https "case_study" link, so readers can see where the models are wrong.',
            next_step='set "case_study" in the run file to an https:// address, or remove "synthetic": true.')
    return {"text": SYNTHETIC_NOTE, "case_study": link}


def load_run(path: str | Path) -> Run:
    from .report.data import ENGINE_LABEL, read_json as _read, refuse_truth, run_notes

    path = Path(path)
    root = path.parent
    # Truth files are judged on what the run file names, below its folder,
    # by the report reader's own rule.
    def read_json(p):
        return _read(p, root)
    run = read_json(path)
    folders, labels, seen = {}, {}, {}
    for key, spec in run["models"].items():
        folder = root / spec["export"]
        refuse_truth(folder, "the dashboard", root=root)
        folders[key] = folder
        engine = spec.get("engine", "")
        name = ENGINE_LABEL.get(engine) or label(key)
        if name in seen.values():       # a second fit of one engine: say which
            rest = key.removeprefix(engine).strip("_").replace("_", " ") or key
            name = f"{name} ({rest})"
        seen[key] = labels[key] = name
    exps = ([read_json(p) for p in sorted((root / run["experiments"]).glob("*.json"))]
            if run.get("experiments") else [])
    return Run(ModelSet.load(folders), labels,
               grades=read_json(root / run["grades"]) if run.get("grades") else None,
               folder=root, grades_file=run.get("grades"),
               experiments=exps,
               readout_checks=read_json(root / run["readout_checks"]) if run.get("readout_checks") else None,
               channel_labels=dict(run.get("channel_labels") or {}),
               region_labels=dict(run.get("region_labels") or {}),
               synthetic=synthetic_flag(run),
               notes=run_notes(run, {}))


def load_models(source: str | None) -> ModelSet:
    """``source``: a folder (one export, or one with models.json), a
    models.json file, or name=folder pairs. None: same lookup as the server."""
    if source is None:
        return ModelSet.from_env()
    path = Path(source)
    if path.is_file():
        return ModelSet.load(read_models_json(path))
    if path.is_dir():
        return ModelSet.from_env({"MMM_DATA_DIR": str(path)})
    return ModelSet.load(parse_models_spec(source))


def page_links(pairs: list[tuple[str, str]] | None) -> list[dict]:
    """(text, href) pairs for links to other pages, under the subtitle. An
    href is a relative path (``business-e/``, resolved against the page, so
    it works under a Pages project folder) or an https address."""
    out = []
    for text, href in pairs or []:
        relative = ":" not in href and not href.startswith(("/", "\\"))
        if not text.strip() or not (relative or href.startswith("https://")):
            raise UserValueError(
                what=f"the --link {text!r} {href!r} can't be used.",
                why=("a link needs text and a relative or https href; a path starting with / would "
                     "leave the page's folder, and other addresses aren't safe to link."),
                next_step="give non-empty text and an href such as business-e/ or https://….")
        out.append({"text": text, "href": href})
    return out


def build(source: str | None, out_dir: str | Path, title: str = "Rapid MMM dashboard",
          datasets: list[tuple[str, str, str]] | None = None, run: str | Path | None = None,
          links: list[tuple[str, str]] | None = None) -> Path:
    """Write the page. ``datasets``: (id, label, source) triples for one page
    with a dataset switcher (the page opens ``?data=<id>``, default the
    first); ``run``: a report run file (models, names, grades, experiments
    and readout checks); otherwise ``source`` alone, as before. ``links``:
    (text, href) pairs shown under the subtitle (``page_links``)."""
    extra = page_links(links)
    if datasets:
        ids = [d[0] for d in datasets]
        if len(set(ids)) != len(ids):
            raise UserValueError(
                what=f"two --dataset options share an id: {ids}.",
                why="dataset ids must be unique: the page opens a dataset by its id (?data=ID).",
                next_step="give each --dataset a different ID.")
        payload = {"datasets": [
            {"id": i, "label": lab,
             "payload": _clean(build_payload(load_models(src), source=source_folders(src)))}
            for i, lab, src in datasets]}
    elif run is not None:
        r = load_run(run)
        payload = _clean(build_payload(r.models, r.labels, r))
    else:
        payload = _clean(build_payload(load_models(source), source=source_folders(source)))
    if extra:
        payload["links"] = extra
    return write_page(payload, out_dir, title)


def write_page(payload: dict, out_dir: str | Path, title: str = "Rapid MMM dashboard") -> Path:
    """Write ``payload`` (from build_payload) as ``out_dir/index.html``."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    page = out / "index.html"
    write_text(page, render(_clean(payload), title))
    return page


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(
        description="Build a static rapid-mmm dashboard (site/index.html) from model exports.")
    p.add_argument("--models", help="export folder, folder with models.json, a models.json "
                                    "file, or name=folder pairs (default: MMM_MODELS / "
                                    "MMM_DATA_DIR / the bundled samples)")
    p.add_argument("--out", default="site", help="output folder (default: site)")
    p.add_argument("--title", default="Rapid MMM dashboard")
    p.add_argument("--dataset", nargs=3, action="append", metavar=("ID", "LABEL", "MODELS"),
                   help="add a dataset to a page with a dataset switcher (repeat for each); "
                        "MODELS as for --models. The page opens ?data=ID, default the first")
    p.add_argument("--run", help="a report run file (report.json): its models with the report's "
                                 "names, and its grades, experiments and readout checks")
    p.add_argument("--link", nargs=2, action="append", metavar=("TEXT", "HREF"),
                   help="a link to another page, under the subtitle (repeat for each); HREF "
                        "relative to this page (e.g. business-e/) or https")
    args = p.parse_args(argv)
    if sum(bool(x) for x in (args.models, args.dataset, args.run)) > 1:
        p.error(user_message(
            what="more than one of --models, --dataset and --run was given.",
            why="each says where the page's models come from, so only one can apply.",
            next_step="use one of --models, --dataset and --run."))
    page = build(args.models, args.out, args.title,
                 [tuple(d) for d in args.dataset] if args.dataset else None, run=args.run,
                 links=[tuple(x) for x in args.link] if args.link else None)
    print(f"Wrote {page}")


__all__ = ["build", "build_payload", "render", "money", "label", "model_folders"]

if __name__ == "__main__":
    main()
