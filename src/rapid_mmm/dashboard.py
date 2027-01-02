"""Build a static, self-contained dashboard from the same exports the server reads.

    rapid-mmm-dashboard --models data --out site

Every number on the page comes from results.py and compare.py, the same code
behind the MCP tools, embedded as JSON. Chart.js is in the page too
(dashboard_assets/chartjs), so the page makes no requests. The scenario planner's maths (interpolation,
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

from dataclasses import dataclass, field, replace
from functools import partial

from . import __version__, currencies, data_check, i18n, outcomes, regions
from .compare import (agreement_clause, at_medians, basis_text, compare_models, data_files, derivation_notes, lacking,
                      named_verdict, preprocessed)
from .errors import InternalError, UserValueError, user_message
from .evidence import (MOST_NAMED, MTA_LESS, MTA_MORE, kept_again, kept_by_robyn, kept_text, left_out_weeks, media_adds,
                       mta_crosscheck, read_other_data)
from .grades import NO_STEP, REASON_WORDS, action_text, also_limited_by, for_client, one_engine_note
from .health_rules import RHAT_PASS, RHAT_REVIEW, docs_url, rhat_text
from .i18n import formats, marks, seq, sentence, t
from .known_text import known
from .models import ModelSet, model_folders, parse_models_spec, read_models_json
from .results import DEFAULT_MAX_CHANGE_PCT, NO_CHANGE_LIMIT, OBJECTIVES, MMMResults, at_median, change_limit, quantile, three_digits
from .textfiles import write_text

ASSETS = Path(__file__).resolve().parent / "dashboard_assets"

CHART_JS = ASSETS / "chartjs"         # version, source and checksums: SHA256SUMS there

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


def left_off(sources: list[str | None]) -> list[str]:
    """A line for the terminal per model these sources list that isn't
    fitted yet, so isn't on the page."""
    from .models import left_out, unfitted
    return list(dict.fromkeys(line for s in sources for line in left_out(unfitted(source_folders(s)[1]))))


# How names that are usually written in lower case in exports are shown.
KNOWN_LABELS = {
    "meridian": "Meridian", "pymc": "PyMC", "pymc-marketing": "PyMC-Marketing",
    "robyn": "Robyn",
}
CURVE_POINTS = 41


# --------------------------------------------------------------- formatting

def label(name: str) -> str:
    """Display name for a model or channel: known names get their usual
    spelling (pymc -> PyMC, tv -> TV), other all-lower-case names a capital
    first letter and spaces for underscores; anything else is left as given.
    Only the page uses labels; the embedded data keeps the export's names."""
    if name.lower() == "hb":
        return t("dash.hb")
    usual = KNOWN_LABELS.get(name.lower())
    if usual:
        return usual
    if name.lower() in i18n.ACRONYMS:
        return i18n.usual_name(name)
    if name == name.lower() and name.replace("_", "").isalpha():
        return i18n.written(i18n.usual_name(name))
    return name


def money(v: float | None, currency: str = "") -> str:
    """Compact money: $1.2M, $54k, $950, as the active language writes it
    (its ``page_units``); ``dashboard_assets/i18n.js`` has the same rules."""
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return formats()["na"]
    sign = "−" if v < 0 else ""
    body = i18n.page_units(abs(v))
    sym = i18n.PAGE_SYMBOLS.get(currency)
    return sign + (i18n.page_amount(body, sym) if sym else body + (f" {currency}" if currency else ""))


def _pct(v: float | None, digits: int = 0) -> str:
    if v is None:
        return formats()["na"]
    # Half up, like the page's JS (Math.round), so text and numbers agree.
    return i18n.percent(marks(f"{v * 100:.{digits}f}") if digits else str(math.floor(v * 100 + 0.5)))


def _num(v: float) -> str:
    return marks(f"{v:.2f}")


def _digits(v: float) -> str:
    return marks(three_digits(v))


def _join(names) -> str:
    return i18n.join(list(names))


def in_one_currency(ms: ModelSet, named: str = "", run_file: str = "") -> ModelSet:
    """The page's models with their amounts in one currency, by the report's
    rule (``currencies.of_run``): the one any of them names, or the run file's
    (``named``), so a model or a no-media forecast that names none is read in
    the others'. Stops when two models that the page shows name different
    ones, or when the run file names another one than they do."""
    out = {m for m, r in ms.models.items() if model_status(r) == "FAIL"}
    currency = currencies.of_run(named, {m: r.currency for m, r in ms.models.items() if m not in out}, "dashboard",
                                 left_out={m: ms.models[m].currency for m in out}, run_file=run_file)

    def shown(r):
        return replace(r, currency=currency, geos={g: replace(x, currency=currency) for g, x in r.geos.items()})
    return ModelSet({m: shown(r) for m, r in ms.models.items()},
                    {**ms.evidence, **{n: replace(b, currency=b.currency or currency) for n, b in ms.benchmarks.items()}},
                    ms.unfitted)


# ------------------------------------------------------------------- counts

def count_name(r) -> str | None:
    """What a model (or a benchmark) counts, when its outcome is a count: the
    name someone gave it, or its column's ("orders", "new customers"), or
    "kpi" when its export says neither. None for money.

    A count has no currency, only its spend does; no break-even and no profit;
    and its ROI is a number per unit of spend (issue 152)."""
    return (outcomes.name_of(r) or "kpi").replace("_", " ") if outcomes.says_count(r) else None


def with_counts(ms: ModelSet, configs: dict[str, dict]) -> tuple[ModelSet, dict[str, str]]:
    """The models with each count labelled as one and its column named, by the
    rule the client report shares (``outcomes.says_count``); and those that
    their export calls revenue though nobody chose that and their outcome
    column says a count, each with that column. ``configs``: the fit configs
    that a run file leads to, for exports that have none beside them. Each
    model then holds what its config says, so the page asks the model alone."""
    says = {m: outcomes.says_count(r, configs.get(m)) for m, r in ms.models.items()}

    def settled(m, r):
        if not says[m]:
            return r
        # Meridian's label stays: with its column, that is how the comparison knows it was fitted as revenue.
        label = "kpi" if outcomes.label_of(r, configs.get(m)) == "kpi" else r.outcome
        said = {"outcome": label, **outcomes.settled(r, configs.get(m))}
        return replace(r, **said, geos={g: replace(x, **said) for g, x in r.geos.items()})

    models = {m: settled(m, r) for m, r in ms.models.items()}
    evidence = dict(ms.evidence)
    if models and all(says.values()):
        # A benchmark forecasts what the models beside it explain, so one whose "revenue" is only the default,
        # as before 0.12.4, counts too. One that someone or its column's name calls money doesn't.
        evidence.update({n: replace(b, outcome="kpi") for n, b in ms.benchmarks.items()
                         if b.outcome == "revenue" and b.outcome_from in ("", "default")})
    return (ModelSet(models, evidence, ms.unfitted),
            {m: models[m].outcome_column for m, why in says.items() if why == "column"})


def by_column(guessed: dict[str, str]) -> dict[str, list[str]]:
    """The outcome columns of ``guessed`` (``with_counts``), each with its models."""
    out: dict[str, list[str]] = {}
    for m, column in guessed.items():
        out.setdefault(column, []).append(m)
    return out


def counted_note(guessed: dict[str, str], labels: dict[str, str]) -> str:
    """The note above the tabs for models that were exported as revenue and
    are shown as a count: which, and why. How to settle it is for whoever
    builds the page (``to_settle``), not for whoever reads it."""
    return seq(*(t("dash.shown_as_count", models=_join(labels[m] for m in names), n=len(names), column=column)
                 for column, names in by_column(guessed).items()))


SETTLE = ("to_settle",)                 # where ``Made`` keeps these lines


def to_settle(guessed: dict[str, str], ms: ModelSet) -> list[str]:
    """The same for the terminal, with how to settle it. Every export command
    but Meridian's takes ``--outcome``. Meridian goes by its config, where only
    another name says that a column such as sign_ups is money
    (``outcomes.misread``)."""
    lines = []
    for column, names in by_column(guessed).items():
        one, meridian = len(names) == 1, [m for m in names if "meridian" in ms.get(m).engine.lower()]
        rename = bool(meridian) and outcomes.misread(column)
        line = (f"{_join(names)} {'was' if one else 'were'} exported as revenue, but {'its' if one else 'their'} "
                f"outcome column, {column}, {outcomes.LOOKS}, so the page shows it as a count.")
        if others := [m for m in names if m not in meridian]:
            line += f" Export {_join(others)} again to settle it" + (
                "." if rename else "; if it's money, add --outcome revenue.")
        if meridian:
            line += (' Meridian takes this from its config: set "kpi_type" to "non_revenue" for a count and fit it again'
                     + (". If it's money, rename the column in the data file, then run rapid-mmm init and the fit again."
                        if rename else ', or to "revenue" for money and export it again with --config.'))
        lines.append(line)
    return lines


# --------------------------------------------- sentences the tools write

def say(text: str, labels: dict, region=str) -> str:
    """A tool's or an export's own sentence for the page: its models and
    channels by their labels, and in another language the sentence itself
    when the catalogue has it (``known_text``). One it doesn't have (an
    engine's own prose) stays in English and says so. The sentences on
    left-out weeks name regions too, by the name ``region`` gives."""
    kept = kept_again(text, lambda m: labels.get("models", {}).get(m, m), region)
    if kept is not None:
        return kept
    text = for_client(text)
    shown = minus_signs(relabel(text, labels))
    if i18n.active() == i18n.DEFAULT or not text:
        return shown
    names = {**labels.get("channels", {}), **labels.get("models", {})}
    if shown in names.values():         # a model's name alone, as a reason
        return shown
    said = known(text, {**{v: v for v in names.values()}, **names})
    if said is not None:
        return said
    # English prose keeps English names: "Paid search", not "Recherche payante".
    english = {kind: {k: i18n.in_english(v) for k, v in named.items()} for kind, named in labels.items()
               if kind in ("models", "channels")}
    return t("dash.own_words", text=minus_signs(relabel(text, {**labels, **english})))


def word(text: str) -> str:
    """One word or name a tool gives ("revenue", "Healthy")."""
    said = known(text or "")
    return text if said is None else said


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
        # The median of the draws, as the ROI beside it (0.12.4).
        row = {"current_spend": c.spend, "max_curve_spend": top, "spend": grid,
               "current_outcome": r.middle_curve(name, [c.spend])[0] if r.n_draws else c.incremental_outcome}
        if r.n_draws:
            per = [[c.predict(s, d) for d in range(r.n_draws)] for s in grid]
            if r.model_selection:   # the range across models, not a quantile
                row["lower"] = [min(v) for v in per]
                row["upper"] = [max(v) for v in per]
            else:
                row["lower"] = [quantile(v, tail) for v in per]
                row["upper"] = [quantile(v, 1 - tail) for v in per]
            row["middle"] = [quantile(v, 0.5) for v in per]
        else:
            row["middle"] = [c.predict(s) for s in grid]
        out[name] = row
    return out


def band_label(r: MMMResults) -> str | None:
    """How the page names a model's interval."""
    if not r.n_draws:
        return None
    if r.model_selection:
        return t("dash.band_models", n=r.n_draws)
    return t("dash.band_interval", level=_pct(r.ci_level))


def gain_text(o: dict) -> str | None:
    """'a gain in 88% of posterior draws' or 'a gain in 12 of 15 models'."""
    if "models_with_gain" in o:
        k = o["models_with_gain"]
        return t("dash.gain_models", count=k["count"], of=k["of"])
    if "probability_change_positive" in o:
        return t("dash.gain_draws", share=_pct(o["probability_change_positive"]))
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
        return t("dash.rhat_undefined", n=len(h["r_hat_undefined"]))
    if h.get("max_r_hat") is None or not math.isfinite(h["max_r_hat"]):
        return None
    return t("dash.rhat", value=marks(rhat_text(h["max_r_hat"])), named=bool(h.get("max_r_hat_parameter")),
             parameter=h.get("max_r_hat_parameter"), ok=marks(str(RHAT_PASS)), review=marks(str(RHAT_REVIEW)))


def model_payload(r: MMMResults, health: dict | None = None, channel_limits: dict | None = None,
                  made: "Made | None" = None, key: tuple = ()) -> dict:
    """One model's section: its numbers, computed once for every language
    (``made``), and the two lines this module writes beside them."""
    numbers = (made or Made()).once(("model", *key), lambda: _model_numbers(r, health, channel_limits))
    return {**numbers, "standard": {"rhat_line": rhat_line(r.health), "status": model_status(r)},
            "band": band_label(r)}


class Made:
    """The tools' answers behind one page. They are the same in every
    language, and slow (most of a build is the optimiser), so each is
    computed once, in English, whatever language is being written."""

    def __init__(self):
        self._kept: dict[tuple, object] = {}

    def once(self, key: tuple, compute):
        if key not in self._kept:
            with i18n.use(i18n.DEFAULT, i18n.currency()):
                self._kept[key] = compute()
        return self._kept[key]


def _model_numbers(r: MMMResults, health: dict | None, channel_limits: dict | None) -> dict:
    objectives = OBJECTIVES if r.n_draws else ("mean",)
    graded = ({GRADE_LIMIT: {obj: r.optimize_budget(objective=obj, channel_limits=channel_limits)
                             for obj in objectives}}
              if has_grades(channel_limits) else {})
    return {
        # Without the model's notes: the page shows none, they hold its settings,
        # and anyone can open the page's data (issue 175).
        "summary": {k: v for k, v in r.summary().items() if k != "notes"},
        # A channel's returns at the median, as the report shows them; what has
        # to add up (contributions, totals, plans) stays the mean (0.12.4).
        "roi": {n: at_median(r.channel_roi(n)) for n in r.list_channels()},
        "contribution": r.channel_contribution(),
        # The tools' own health, unchanged; the shared standard's wording beside it.
        "health": health or r.model_health(),
        # Per limit, the mean plan and (with draws) the cautious one, which
        # maximises the 10th percentile of total outcome across draws; the
        # grade limits first, when there are grades.
        "optimizer": {**graded,
                      **{limit_key(p): {obj: r.optimize_budget(max_change_pct=limit_value(limit_key(p)),
                                                              objective=obj)
                                        for obj in objectives}
                         for p in OPTIMIZER_LIMITS}},
        "curves": curve_bands(r),
        "scenario": scenario_inputs(r),
        **({"creatives": r.creative_effectiveness()} if r.creatives else {}),
        **({"counted": count_name(r)} if count_name(r) else {}),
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


def plain_data_notes(ms: ModelSet, names: dict[str, str]) -> dict[str, str]:
    """What the page says instead of each of the tools' lines about a data
    file that was copied or prepared for a model, in the client report's
    words. The tools name the files, their fingerprints and what stopped a
    check, which can be a folder or a raw error. A client may read the page,
    and anyone can open its data (issue 168). ``names``: the models' names."""
    apart, said = preprocessed(ms.models), {}
    for m, r in ms.models.items():
        name = names.get(m, m)
        if m in apart:       # the changes are the analyst's own words, as on the report's slide
            changes = t("dash.own_words", text=seq(*r.data_preprocessing.changes, sep=formats()["clause_break"]))
            said[apart[m]] = seq(t("diverge.data_changed", model=name, changes=changes), t("reason.other_data"))
        for line in derivation_notes({m: r}):
            said[line] = t("diverge.data_rebuilt" if r.data_derivation.source else "diverge.data_unconfirmed", model=name)
        for b in ms.benchmarks.values():
            if read_other_data(r, b):
                said[media_adds(m, r, b)["text"]] = t("dash.bench_other_files", model=name)
    return said


def reworded(value, said: dict[str, str]):
    """``value``, a tool's answer, with each sentence in ``said`` replaced
    wherever it stands. The figures stay as they are."""
    if isinstance(value, dict):
        return {k: reworded(v, said) for k, v in value.items()}
    if isinstance(value, list):
        return [reworded(v, said) for v in value]
    return said.get(value, value) if isinstance(value, str) else value


def evidence_payload(ms: ModelSet, labels: dict, made: Made | None = None, region=str) -> dict | None:
    """The "Other evidence" tab: each benchmark's holdout forecast against
    every MMM's holdout predictions, and each MTA cross-check. Never part of
    the comparison's verdicts."""
    if not ms.evidence:
        return None
    made = made or Made()
    out: dict = {"benchmarks": [], "mta": []}
    plain = plain_data_notes(ms, labels["models"])
    for name, b in ms.benchmarks.items():
        models = {}
        for m, r in ms.models.items():
            a = made.once(("media", name, m), lambda: media_adds(m, r, b))
            said = {k: plain.get(a[k]) or say(a[k], labels, region) for k in
                    ("text", "weeks_compared", "weeks_note", "holdout_caveat") if k in a}
            models[m] = {**a, **said, "predictions": list(r.holdout_predictions)}
        ok = [m for m, a in models.items() if a.get("verdict") == "better"]
        weak = [m for m, a in models.items() if a.get("comparable") and m not in ok]
        # A model that couldn't be compared hasn't been shown to predict
        # better: it stays in the sentence, and "every" and "both" are said
        # only when every model on the page was compared.
        apart = [m for m, a in models.items() if not a.get("comparable")]
        def named(keys):
            return [labels["models"].get(m, m) for m in keys]
        if ok and not weak:
            who = "one" if len(ok) == 1 else "some" if apart else "all" if len(ok) > 2 else "both"
            gains = seq(*(t("dash.bench_gain", model=lab, gain=_pct(models[m]["mape_improvement"]))
                          for m, lab in zip(ok, named(ok))), sep=formats()["list"]["comma"])
            line = t("dash.bench_better", who=who, models=_join(named(ok)), gains=gains)
        elif weak:
            line = t("dash.bench_weak", models=_join(named(weak)), n=len(weak))
        else:
            line = ""
        if apart:
            # The reasons differ by model (other weeks, other data, no
            # holdout error exported) and each model's row gives its own.
            line = seq(line, t("dash.bench_apart_too" if line else "dash.bench_apart",
                               models=_join(named(apart)), n=len(apart)))
        out["benchmarks"].append({"name": name, **made.once(("bench", name), b.summary),
                                  "forecast": list(b.forecast), "models": models, "takeaway": line,
                                  **({"counted": count_name(b)} if count_name(b) else {})})
    for name, e in ms.mta.items():
        x = dict(made.once(("mta", name), lambda: mta_crosscheck(e, ms.models, name=name)))
        x["summary_label"] = say(x["summary"], labels)
        x["warnings_label"] = [say(w, labels) for w in x["warnings"]]
        out["mta"].append({"name": name, **e.describe(), "crosscheck": x,
                           "thresholds": {"more": MTA_MORE, "less": MTA_LESS}})
    return out


def model_status(r: MMMResults) -> str:
    """The model's one status (health_rules.judged), as the report and the
    tools have it: PASS, REVIEW, FAIL, or UNKNOWN without diagnostics."""
    return r.health_status()


def failed_model(name: str, r: MMMResults, shown: str) -> dict:
    """A model left out of the page: its name and its failing checks, never
    a result. Matches the report's A17."""
    checks = [{"name": c["name"], "status": c["status"], "message": c.get("message", "")}
              for c in r.judged_health().get("checks", []) if c.get("status") == "FAIL"]
    from .report.rules import low_check
    names = _join([low_check(c["name"]) for c in checks]) or t("dash.shared_standard")
    return {"model": name, "label": shown, "checks": checks, "notice": t("dash.failed", model=shown, checks=names)}


def _generator() -> str:
    try:
        return f"rapid-mmm {version('rapid-mmm')}"
    except PackageNotFoundError:  # pragma: no cover
        return "rapid-mmm dev"


def health_docs() -> dict:
    """Where the health verdicts are defined, for the health tab's link."""
    return {"href": docs_url(), "version": __version__}


def _run_notes(run: dict, channel_labels: dict) -> list[str]:
    from .report.data import run_notes   # imported here, as load_run does
    return run_notes(run, channel_labels)


def _region_label(region_labels: dict | None, geo: str, inputs: "Run | None" = None) -> str:
    from .report.data import region_label   # imported here, as load_run does
    return i18n.written(region_label(region_labels, geo), inputs.translations if inputs else None)


def build_payload(ms: ModelSet, labels: dict | None = None, inputs: "Run | None" = None,
                  source: tuple[Path, dict] | None = None, made: Made | None = None) -> dict:
    """The page's data. Models failing the shared health standard are taken
    out first, so no card, chart, comparison, optimiser or planner uses them;
    they are listed with their failing checks. With none left, the page is
    health only. ``labels``: display names for models (from a run file);
    ``inputs``: a run file's grades, registry and readout checks;
    ``source``: without a run file, the models folder and the models'
    export folders (``source_folders``), whose grades set the optimiser's
    default limits, as the server reads and checks them.

    The sentences are in the active language (``i18n.use``); ``made`` keeps
    the numbers between calls, so a second language costs only its words."""
    made = made or Made()
    ms = in_one_currency(ms, inputs.currency, inputs.run_file) if inputs else in_one_currency(ms)
    ms, guessed = with_counts(ms, inputs.configs if inputs else {})
    # The run's own names are written again in the active language; a
    # caller's own labels stay.
    if inputs and inputs.engines and labels and labels == inputs.labels:
        labels = model_names(inputs.engines)
    shown = {m: (labels or {}).get(m) or label(m) for m in ms.names}
    failed = [failed_model(m, r, shown[m]) for m, r in ms.models.items() if model_status(r) == "FAIL"]
    out = {f["model"] for f in failed}
    if len(out) == len(ms.names):
        return {"generator": _generator(), "health_docs": health_docs(), "health_only": True, "default_model": None, "models": [],
                "per_model": {}, "compare": None, "evidence": None, "takeaways": {},
                "optimizer_limits": [limit_key(p) for p in OPTIMIZER_LIMITS],
                "labels": {"models": shown, "channels": {}}, "failed_models": failed}
    if out:
        ms = ModelSet({m: r for m, r in ms.models.items() if m not in out}, ms.evidence)
    payload = _build_payload(ms, {m: shown[m] for m in ms.names}, inputs, source, made)
    payload["failed_models"] = failed
    if guessed := {m: column for m, column in guessed.items() if m in ms.names}:
        payload["counted_note"] = counted_note(guessed, shown)
        made.once(SETTLE, partial(to_settle, guessed, ms))
    return payload


EXCLUDED = re.compile(r"^experiment (\S+) \(revision \d+\) is excluded from calibration: (.*)$", re.S)


def _cal_kind(r: MMMResults, t: dict) -> str:
    if "in_model" in t or r.calibration_kind == "likelihood":
        return "in_model"
    if "converted_prior" in t:
        return "prior"
    return "objective" if r.calibration_kind == "objective" else "prior"


# Every other reason a fit left a test out, from the notes its export keeps
# (registry.matching and calibration_for), in the page's words: the notes are
# the analyst's. The first match wins.
NOTE_OF = re.compile(r"^experiment ([a-z0-9][a-z0-9_-]*)(?: \(revision \d+\))?(?=[ :])(.*)$", re.S)
# Notes that refuse nothing: a test not yet run, or a caution about one that
# is used. A later note may still refuse the same test.
NOT_A_REFUSAL = re.compile(r"has no analysed (?:lift|interaction) yet|is used, but|used as registered|"
                           r"its lift row sits at|calibration as conservative|may look more precise")
# Words in the note -> the catalogue's ``dash.refused.<name>``.
REFUSALS = (
    ("revenue_per_kpi", "revenue_per_kpi"),
    ("two analysis methods disagree", "methods_disagree"),
    ("only one analysis method ran", "one_method"),
    ("placebo readout", "placebo"),
    ("synthetic control", "synthetic_control"),
    ("gives no spend for", "spend_missing"),
    # True of a planned test too: exports from before 0.12 word one this way.
    ("outside the data period", "outside_period"),
    ("geos the model doesn't have", "other_regions"),
    ("interaction", "two_channels"),
    ("and this model is in", "other_currency"),
    ("and this model explains", "other_outcome"),
    ("own data_source", "other_data"),
    ("is a go-dark, so it isn't read", "go_dark"),
    ("national weekly spend before the test", "national_spend"),
    ("measured / predicted is positive", "direction"),
)


def _refusal(rest: str) -> str:
    return t("dash.refused." + next((name for key, name in REFUSALS if key in rest), "other"))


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
        used_ids |= {x.get("experiment") for x in (ts if isinstance(ts, list) else [ts]) if isinstance(x, dict)}
    told = set()
    for note in ce.get("notes") or []:
        m = EXCLUDED.match(note)
        if m:
            test = m.group(1)
            reason = (why or {}).get(test) or t("dash.set_aside")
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
            kinds = sorted({_cal_kind(r, x) for x in tests})
            ids = [x.get("experiment") or (t("dash.cal.dated_test", start=x["start_date"], end=x["end_date"])
                                           if x.get("start_date") and x.get("end_date") else t("dash.cal.a_test"))
                   for x in tests]
            out[c] = {"status": "calibrated", "tests": ids, "kinds": kinds,
                      "text": t("dash.cal.by", tests=_join(ids),
                                kinds=_join(t(f"dash.cal.{k}") for k in kinds)),
                      "note": say(r._calibration_for(c)["note"], labels)}
        elif r.calibration_unknown:
            # A re-export that couldn't carry the fit's calibration record:
            # it may be calibrated, so it never reads "not calibrated" (v0.12).
            out[c] = {"status": "calibration unknown", "text": t("dash.cal.unknown")}
        elif c in refused:
            out[c] = {"status": "refused", "text": t("dash.cal.refused"), "refused": refused[c]}
        elif off:
            out[c] = {"status": "calibration off", "text": t("dash.cal.off")}
        elif r.calibration_recorded or ce:
            out[c] = {"status": "not calibrated", "text": t("dash.cal.none")}
        else:
            out[c] = {"status": "not recorded", "text": t("dash.cal.not_recorded")}
        if c in refused and "refused" not in out[c]:
            out[c]["refused"] = refused[c]
    return {"channels": out, "set_aside": set_aside,
            "registry": "searched" if searched else "off" if ce else None}


def lacks_text(shown: dict[str, MMMResults], models: dict[str, MMMResults], labels: dict) -> dict[str, str]:
    """{model: which channels it doesn't have, and what the other models
    spend on them}, for each model of ``shown`` that lacks a channel one of
    ``models`` has: its totals leave out what those channels cost and brought
    in (0.12.4). ``shown``: one region's results on a region's page. The
    spend is left out when no model shown has the channel."""
    out, lacks = {}, lacking(models)
    others = len(models) - 1
    # "The other models'" only when each of them has every channel.
    key, n = (("dash.lacks", lambda gone: others) if len(lacks) == 1 else ("dash.lacks_some", len))
    for m, gone in lacks.items():
        if m not in shown:
            continue
        names = _join(labels["channels"].get(c, c) for c in gone)
        spends = [[(r.channels[c].spend, r.currency) for r in shown.values() if c in r.channels] for c in gone]
        model = labels["models"].get(m, m)
        out[m] = (t(key, model=model, names=names, n=n(gone),
                    spend=money(sum(max(s)[0] for s in spends), spends[0][0][1]))
                  if all(spends) else t("missing.lacks", models=model, m=1, names=names))
    return out


def grades_payload(grades: dict | None, channels: list[str], labels: dict | None = None,
                   lacks: dict[str, list[str]] | None = None) -> dict:
    """Fix 6: the channel's grades (the run's ``grades.json`` headline) and
    what would raise them; "not graded" for every channel without one, and,
    as in the report, for one a model on the page doesn't have (``lacks``,
    ``compare.lacking``), with a sentence that says so (0.12.4).
    0.12.1: each graded channel's four answers for the evidence view, in
    grades.json's words with the page's labels; the buying line and the
    next steps are the report's own (``report.answers.answer_block``), so
    the page and the report can't give different steps
    (docs/design/grades_wording.md). One exception: with grades from before
    0.12.3 on data with one region or none, the report reads the data and
    leaves regions out, while the page repeats the grades file."""
    from .report.answers import STANDING_LINE
    head = (grades or {}).get("headline") or {}
    labels = labels or {"models": {}, "channels": {}}
    without: dict[tuple, list[str]] = {}
    for c in channels:
        if who := tuple(m for m, gone in (lacks or {}).items() if c in gone):
            without.setdefault(who, []).append(c)
    left_out = {c for cs in without.values() for c in cs} & set(head)
    if left_out:
        head = {c: h for c, h in head.items() if c not in left_out}
        grades = {**grades, "headline": head}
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

            def reasons(found):
                english = i18n.active() == i18n.DEFAULT
                return seq(*(REASON_WORDS.get(s, s) if english else say(REASON_WORDS.get(s, s), labels)
                             for s in found), sep=formats()["clause_break"])
            main = reasons(sorted({s for v in (g.get("set_by") or {}).values() for s in v}))
            also = reasons(also_limited_by(g))
            out[c] = {"roi": g.get("roi_grade"), "curve": g.get("curve_grade"), "raise": raise_ and for_client(raise_),
                      "roi_text": t("dash.grade", grade=g.get("roi_grade")),
                      "curve_text": t("dash.grade", grade=g.get("curve_grade")),
                      "raise_text": raise_text(g["raise_grade"], labels) if raise_ else None,
                      "set_by_text": t("dash.set_by", reasons=main) if main else None,
                      "also_text": t("dash.also_limited", reasons=also) if also else None,
                      **four_answers_payload(g, grades, labels, engine, c)}
        else:
            none = t("grade.not_graded")
            out[c] = {"roi": None, "curve": None, "raise": None,
                      "roi_text": none, "curve_text": none, "raise_text": None,
                      "set_by_text": None, "also_text": None, "questions": None}
    alone = one_engine_note(grades, lambda c: labels["channels"].get(c, c)) if head else None     # 0.12.2: "One model: agreement not checked"
    # Only channels the grades file grades: without grades nothing is graded,
    # and the page already says so.
    names = {who: [labels["channels"].get(c, c) for c in cs if c in left_out] for who, cs in without.items()}
    said = seq(*(t("missing.not_graded", names=_join(cs), n=len(cs), m=len(who),
                   models=_join(labels["models"].get(m, m) for m in who)) for who, cs in names.items() if cs))
    return {"graded": bool(head), "channels": out, "standing": STANDING_LINE,
            **({"one_engine": alone} if alone else {}), **({"left_out": said} if said else {})}


def raise_text(r: dict, labels: dict) -> str:
    """"to raise it: …", grades' steps relabelled (channel names as the page
    shows them), with no closing full stop: the page adds its own. "no step
    raises it yet: …" when that is what they say (issue 175)."""
    said = action_text(r)
    none = said.startswith(NO_STEP)
    text = say(said.removeprefix(NO_STEP).strip(), labels).rstrip(formats()["stop"])
    return t("dash.raise_none" if none else "dash.raise", action=text[:1].lower() + text[1:])


def four_answers_payload(h: dict, grades: dict, labels: dict, engine: dict, channel: str) -> dict:
    """One headline's four answers for the evidence view: grades.json's own
    wording relabelled, with "Nothing needed." where the report has it
    (an answer above the grade's letter); the buying line and the steps
    from the report's block for the same channel."""
    from .grades import QUESTIONS, current_step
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
        return say(text or "", labels)
    rows = []
    for q, r in zip(QUESTIONS, block["rows"]):
        a = qs[q]
        rows.append({"q": q, "question": word(a["question"]), "answer": word(a["answer"]), "letter": a["letter"],
                     "reason": rl(a["reason"]), "found": rl(a["found"]), "evidence": rl(a["evidence"]),
                     "fix": NOTHING if r["fix"] == NOTHING else rl(current_step(a["fix"] or ""))})
    return {"questions": rows, "grade_words": word(h.get("grade_words")),
            "steps": [list(s) for s in block["steps"]], "buying_text": block["buying"]}


def register_payload(inputs: "Run", ms: ModelSet, labels: dict) -> dict:
    """Fix 5: the experiments register, worded as the report's A15
    (``report.appendix.register_entries``), with each model on the page that
    was calibrated with the test."""
    from .export_common import calibration_tests
    from .report.appendix import register_entries
    from .report.appendix import design_name

    # A test that doesn't say what it measured is taken to have measured what the models explain.
    all_counts = all(map(count_name, ms.models.values()))
    rows = []
    for e in register_entries(inputs.experiments, inputs.readout_checks, inputs.grades):
        rec = e["record"]
        lift = rec.get("lift") or {}
        by = [m for m, r in ms.models.items()
              if any(u.get("id") == rec["id"]
                     for u in calibration_tests(r.calibration_experiments).get("used") or [])]
        counted = outcomes.is_count(rec["outcome"]) if rec.get("outcome") else all_counts
        rows.append({"id": rec["id"], "channel": rec.get("channel"),
                     "test": t("label.test", names=inputs.channel_label(rec.get("channel") or ""),
                               type=design_name(rec.get("design_type") or "")),
                     "regions": seq(*(i18n.written(inputs.region_labels.get(g) or label(g), inputs.translations)
                                      for g in (rec.get("geos") or {}).get("treatment", [])),
                                    sep=formats()["list"]["comma"]),
                     "start": rec.get("start_date"), "weeks": rec.get("weeks"),
                     "lift": lift.get("estimate"), "lift_ci": lift.get("ci"),
                     "currency": None if counted else rec.get("currency"), **({"counted": True} if counted else {}),
                     "lift_pct": e["lift_pct"], "lift_pct_range": e["lift_pct_range"],
                     "status": e["status"], "why": e["why"],
                     "calibrated": [labels["models"].get(m, m) for m in by]})
    used, aside, unused = (sum(r["status"] == s for r in rows) for s in ("used", "set aside", "not used"))
    head = (t("dash.register_ungraded", n=len(rows), aside=aside) if any(r["status"] == "not graded" for r in rows)
            else t("dash.register", n=len(rows), used=used, aside=aside, unused=unused))
    return {"rows": rows, "headline": head}


def not_compared_text(split: dict[str, list[str]], labels: dict, models: dict | None = None,
                      region_labels: dict | None = None, has_notes: bool = False,
                      inputs: "Run | None" = None) -> str:
    """Why a page shows its models side by side but has no comparison, for a
    client: what differs between the fits, never file names. The weeks a fit
    left out are named when every model records them and one group of fits
    left out more than the rest; otherwise the text says only that the data
    differed (the files' columns aren't recorded in an export)."""
    weeks = {m: left_out_weeks(r) for m, r in (models or {}).items()}
    groups = list(split.values())
    if len(groups) == 2 and weeks and all(w is not None for w in weeks.values()):
        sets = [{frozenset(weeks[m]) for m in g} for g in groups]
        if all(len(s) == 1 for s in sets):
            (a,), (b,) = sets
            for more, less, who in ((a, b, groups[0]), (b, a, groups[1])):
                extra = more - less
                if less < more:
                    # Counted and named as evidence.kept_text does: by date, and up to five regions.
                    regions = sorted({_region_label(region_labels, g, inputs) for g, _ in extra})
                    places = _join(regions) if len(regions) <= MOST_NAMED else t("cover.regions", n=len(regions))
                    return t("dash.weeks_apart", models=_join(labels.get(m, m) for m in who), n=len(who),
                             weeks=len({day for _, day in extra}), places=places, notes=bool(has_notes))
    return t("dash.data_apart", notes=bool(has_notes))


def _build_payload(ms: ModelSet, model_labels: dict, inputs: "Run | None", source: tuple[Path, dict] | None,
                   made: Made) -> dict:
    limits = made.once(("limits",), lambda: page_limits(inputs, ms, source))
    plain = made.once(("data notes",), lambda: plain_data_notes(ms, {}))     # for the page's data, in English
    per_model = {name: model_payload(r, reworded(ms.model_health(name), plain), limits, made, (None, name))
                 for name, r in ms.models.items()}
    region = partial(_region_label, inputs.region_labels if inputs else None, inputs=inputs)
    # Fits on different data files (business D's Meridian on its own
    # region-masked file) are shown side by side but never compared: no
    # Compare tab, and the overview says why.
    split = data_files(ms.models) if len(ms.names) > 1 else None
    comparison = (made.once(("compare",), lambda: compare_models(ms.models, evidence=ms.evidence,
                                                                 channel_limits=limits))
                  if len(ms.names) > 1 and not split else None)
    payload = {
        "generator": _generator(),
        "health_docs": health_docs(),
        "default_model": ms.default,
        "models": [row for row in ms.describe() if row["kind"] == "mmm"],
        "per_model": per_model,
        "compare": reworded(comparison, plain),
        "optimizer_limits": optimizer_limits(limits),
    }
    payload["default_optimizer_limit"] = default_limit(per_model[ms.default]["optimizer"])
    channels = sorted({c for r in ms.models.values() for c in r.channels})
    payload["labels"] = {"models": dict(model_labels),
                         "channels": {c: inputs.channel_label(c) if inputs else label(c) for c in channels}}
    payload["not_compared"] = (not_compared_text(split, payload["labels"]["models"], ms.models,
                                                 inputs.region_labels if inputs else None,
                                                 bool(inputs and inputs.notes), inputs)
                               if split else None)
    payload["synthetic"] = ({**inputs.synthetic, "text": t("dash.synthetic")}
                            if inputs and inputs.synthetic else None)
    payload["data_notes"] = (_run_notes({"notes": inputs.notes, "translations": inputs.translations},
                                        payload["labels"]["channels"]) if inputs else [])
    add_health_text(per_model, payload["labels"], inputs)
    payload["evidence"] = evidence_payload(ms, payload["labels"], made, region)
    if comparison:
        # The intro names the models on this page, by the page's labels. It
        # goes in its own field: payload["compare"] stays the tool's output,
        # without the details of the data notes.
        ml = payload["labels"]["models"]
        bm = comparison["basis_models"]
        payload["compare_basis"] = say(basis_text([ml.get(m, m) for m in bm["direct"]],
                                                  [ml.get(m, m) for m in bm["with_synergy"]]), payload["labels"])
        # The tool ranks and quotes the exported points; the page shows medians.
        medians = at_medians(comparison, ms.models)
        payload["compare_ranking"] = medians["ranking"]
        payload["compare_summary"] = say(medians["summary"], payload["labels"])
        notes = plain_data_notes(ms, ml)
        payload["compare_warnings"] = [notes.get(w) or say(w, payload["labels"], region) for w in comparison["warnings"]]
    payload["takeaways"] = takeaways(ms, payload, region)
    # The Channels tab calls these not graded, so the limits say whose grade they use.
    ungraded = {c for gone in lacking(ms.models).values() for c in gone} if inputs and inputs.grades else set()
    payload["limit_notes"] = limit_notes(per_model, payload["labels"], ungraded)
    exps = list(inputs.experiments) if inputs else []
    exp_channel = {x["id"]: x.get("channel") for x in exps}
    why = {}
    if exps:
        from .report.appendix import register_entries
        why = {e["record"]["id"]: e["why"]
               for e in register_entries(exps, inputs.readout_checks, inputs.grades)}
    payload["calibration"] = {m: calibration_payload(r, exp_channel, payload["labels"], why)
                              for m, r in ms.models.items()}
    payload["grades"] = grades_payload(inputs.grades if inputs else None, channels, payload["labels"],
                                       lacking(ms.models))
    if lacks := lacks_text(ms.models, ms.models, payload["labels"]):
        payload["lacks"] = lacks
    payload["register"] = register_payload(inputs, ms, payload["labels"]) if exps else None
    geos = sorted({g for r in ms.models.values() for g in r.geos})
    if len(geos) > 1:        # one region is the whole page: nothing to pick (0.12.3)
        payload["geos"] = geos
        # The Geo picker's names: the run file's region names, as in the report.
        payload["geo_labels"] = {g: _region_label(inputs.region_labels if inputs else None, g, inputs)
                                 for g in geos}
        payload["geo_payloads"] = {g: geo_payload(ms, g, payload["labels"], limits, made, inputs) for g in geos}
    return payload


def geo_payload(ms: ModelSet, geo: str, labels: dict, channel_limits: dict | None = None,
                made: Made | None = None, inputs: "Run | None" = None) -> dict:
    """The per-model sections and takeaways for one geo, for the page's geo
    selector: each geo-level model's own curves, spend and synergy there.
    Models without that geo are left out; the comparison stays national.
    ``channel_limits``: the grade limits, as on the national page."""
    made = made or Made()
    sub = made.once(("geo", geo), lambda: ModelSet({m: r.for_geo(geo) for m, r in ms.models.items()
                                                    if geo in r.geos}))
    plain = made.once(("data notes",), lambda: plain_data_notes(ms, {}))
    out = {"models": list(sub.models), "labels": labels, "compare": None,
           "per_model": {m: model_payload(r, reworded(ms.model_health(m), plain), channel_limits, made, (geo, m))
                         for m, r in sub.models.items()}}
    add_health_text(out["per_model"], labels, inputs)
    out["takeaways"] = takeaways(sub, out)
    ungraded = {c for gone in lacking(ms.models).values() for c in gone} if inputs and inputs.grades else set()
    out["limit_notes"] = limit_notes(out["per_model"], labels, ungraded)
    if lacks := lacks_text(sub.models, ms.models, labels):
        out["lacks"] = lacks
    return out


def limit_notes(per_model: dict, labels: dict, ungraded: set[str] = frozenset()) -> dict:
    """Each plan's limit note with the page's channel names, by model,
    limit tab and objective; the plans stay as the tools give them.
    ``ungraded``: the channels the page calls not graded because a model
    lacks them. The tools still limit them by the grade on file, so the
    note says where that grade comes from (0.12.4)."""
    def note(plan):
        said = say(plan["optimizer"]["limit_note"], labels)
        by = (plan["optimizer"].get("max_change") or {}).get("by_channel") or {}
        names = [labels["channels"].get(c, c) for c in by if c in ungraded and by[c]["grade"]]
        return seq(said, t("dash.limit_missing", names=_join(names), n=len(names))) if names else said
    return {m: {lim: {obj: note(plan)
                      for obj, plan in by_obj.items() if (plan.get("optimizer") or {}).get("limit_note")}
                for lim, by_obj in pm["optimizer"].items()}
            for m, pm in per_model.items()}


def add_health_text(per_model: dict, labels: dict, inputs: "Run | None" = None) -> None:
    """The health tab's sentences with channel and model names as labels
    (the run file's, else ``label``): warnings, check messages and notes,
    beside the tools' own health block, which stays as the tools give it."""
    def region(g: str) -> str:
        return _region_label(inputs.region_labels if inputs else None, g, inputs)
    for pm in per_model.values():
        h = pm["health"]
        pm["health_text"] = {
            "warnings": [say(w, labels, region) for w in h.get("warnings") or []],
            # The data check's record has the reason someone typed, shown as typed.
            "checks": [data_check.sentence(c["record"], channels=labels.get("channels"), region=region) if c.get("record")
                       else say(c.get("message") or "", labels) for c in h.get("checks") or []],
            "notes": [say(n, labels) for n in ([h["notes"]] if isinstance(h.get("notes"), str)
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
    names = {**labels.get("channels", {}), **labels.get("models", {})}
    if not names:
        return text
    pattern = re.compile(r"(?<![\w-])(" + "|".join(
        re.escape(n) for n in sorted(names, key=len, reverse=True)) + r")(?![\w-])")
    return pattern.sub(lambda m: names[m.group(1)], text)


# ---------------------------------------------------------------- takeaways

def _clause(verdict: str, names: str, n: int, who: str | None = None, first: bool = False) -> str:
    """The report's agreement clause; after the sentence has named the
    models ("they diverge on TV"), its short form."""
    if first or verdict in ("outlier", "inconclusive"):
        return agreement_clause(verdict, names, n, who)
    return t(f"dash.they.{verdict}", names=names, n=n)


def _nothing_moves(o: dict, key: str) -> tuple[str, str | None] | None:
    """Why a plan keeps today's split, as the end of a ``dash.optimizer_*``
    key, with the channel to name; None when it moves money. It read "would
    move about C$0 out of Online video and most into TV" (0.12.4)."""
    total = sum(x["current_spend"] for x in o["channels"])
    if o["optimizer"]["unallocated"] or any(
            abs(x["scenario_spend"] - x["current_spend"]) > 1e-6 * total for x in o["channels"]):
        return None
    if key == GRADE_LIMIT:
        by = o["optimizer"]["max_change"].get("by_channel") or {}
        free = [x["channel"] for x in o["channels"]
                if x["channel"] not in by or by[x["channel"]]["limit_pct"]]
        if not free:
            return "no_grade", None
        if len(free) == 1:
            return "one_grade", free[0]
    return "same", None


def takeaways(ms: ModelSet, payload: dict, region=str) -> dict:
    """One plain sentence above each chart, written from the embedded numbers.
    ``region``: a region's name on the page."""
    pm = payload["per_model"]
    names = ms.names
    lab = {**payload["labels"]["channels"], **payload["labels"]["models"]}

    def L(name: str) -> str:
        return lab.get(name, name)

    def J(items) -> str:
        return _join([L(i) for i in items])
    def listed(items) -> str:
        return seq(*items, sep=formats()["clause_break"])
    tk: dict = {"overview": {}, "contribution": {}, "curves": {}, "optimizer": {},
                "health": {}}

    counted = {m: pm[m].get("counted") for m in names}

    def outcome(m: str, v: float | None) -> str:        # a count has no currency
        return money(v, "" if counted[m] else pm[m]["summary"]["currency"])

    def called(m: str) -> str:
        return word(counted[m] or pm[m]["summary"]["outcome"])

    def per_unit(m: str, v: float) -> str:
        return _digits(v) if counted[m] else _num(v)

    for m in names:
        s = pm[m]["summary"]
        lo, hi = s.get("total_roi_ci") or (None, None)
        given = "none" if lo is None else "models" if ms.get(m).model_selection else "interval"
        tk["overview"][m] = t(
            "dash.overview", model=L(m), spend=money(s["total_spend"], s["currency"]), count=bool(counted[m]),
            change=outcome(m, s["total_incremental_outcome"]), outcome=called(m), roi=per_unit(m, s["total_roi"]),
            given=given, lo=lo is not None and per_unit(m, lo), hi=hi is not None and per_unit(m, hi),
            level=_pct(s.get("ci_level")), n=ms.get(m).n_draws)

    # With no return above zero a model has no best channel: at zero they all
    # tie, and below it the "highest" is the one that costs least (0.12.4).
    best = {m: max(pm[m]["roi"].values(), key=lambda x: x["roi"]) for m in names}
    tops = {m: x["channel"] for m, x in best.items() if x["roi"] > 0}
    none = [m for m in names if m not in tops]
    part = bool(tops and none)          # said of some models, so they are named
    if len(set(tops.values())) == 1:
        roi = [t("dash.top_same", name=L(next(iter(tops.values()))), n=len(tops), part=part, models=J(tops))]
    elif tops:
        roi = [t("dash.top_apart", list=listed(t("dash.top_says", model=L(m), name=L(c)) for m, c in tops.items()))]
    else:
        roi = []
    if none:
        # "Or", since "in both models" can be read as "in one of them there is one".
        roi.append(t("dash.top_none", n=len(none), part=part, models=i18n.join([L(m) for m in none], "or")))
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
            roi.append(_clause("disagree", J(by["disagree"]), len(by["disagree"])))
        roi += [_clause("outlier", J(chs), len(chs), who) for who, chs in apart.items()]
        if by["inconclusive"]:
            roi.append(_clause("inconclusive", J(by["inconclusive"]), len(by["inconclusive"])))
    kept = kept_by_robyn(ms.models)
    tk["roi"] = seq(sentence(*roi), kept_text("robyn", kept, L, region)) if kept else sentence(*roi)

    # Whether the next unit pays back is only known where the outcome is money.
    paid = [m for m in names if not counted[m]]
    below = {m: sorted(n for n, x in pm[m]["roi"].items()
                       if x["mroi"] is not None and x["mroi"] < 1) for m in paid}
    # A channel with no marginal ROI hasn't been shown to pay back: it is
    # named, and "every channel" is said only when every one has a number.
    unknown = {m: sorted(n for n, x in pm[m]["roi"].items() if x["mroi"] is None) for m in names}
    def where(by_model: dict) -> str:
        return listed(t("dash.in_model", names=J(v), model=L(m)) for m, v in by_model.items() if v)
    missing = where(unknown)
    has_one = {m for m in names if any(x["mroi"] is not None for x in pm[m]["roi"].values())}
    if any(below.values()):
        mroi = t("dash.mroi.below", list=where(below))
    elif has_one & set(paid):
        mroi = t("dash.mroi.where_estimated" if missing else "dash.mroi.all")
    else:                               # with one in a count's model only, `missing` names the others
        mroi = t("dash.mroi.unknown") if paid and not has_one else ""
    counts = [m for m in names if counted[m]]
    count = t("dash.mroi.count", some=bool(paid), models=J(counts), n=len(counts)) if counts else ""
    tk["mroi"] = seq(mroi, count, t("dash.mroi.missing", list=missing) if missing and has_one else "")

    for m in names:
        c = pm[m]["contribution"]
        top = max(c["channels"], key=lambda x: x["incremental_outcome"])
        tk["contribution"][m] = t("dash.no_contribution", named=len(names) > 1, model=L(m), outcome=called(m)) \
            if top["incremental_outcome"] <= 0 else t(
            "dash.contribution", named=len(names) > 1, model=L(m), share=_pct(c["baseline_share"]),
            outcome=called(m), name=L(top["channel"]), top=_pct(top["share_of_total"]),
            synergy=bool(c["interactions"]), extra=_pct(sum(i["share_of_total"] or 0 for i in c["interactions"])))

        # A curve that only falls neither saturates nor "rises first" (0.12.4).
        rois = {n: x for n, x in pm[m]["roi"].items() if x["roi"] > 0}
        ratio = {n: x["mroi"] / x["roi"] for n, x in rois.items()
                 if x["mroi"] is not None}
        lines = []
        if ratio:
            sat = min(ratio, key=ratio.get)
            lines.append(t("dash.saturation", model=L(m), name=L(sat), mroi=per_unit(m, rois[sat]["mroi"]),
                           roi=per_unit(m, rois[sat]["roi"])))
        bent = [n for n, x in rois.items() if x.get("curve_shape")
                and not x["curve_shape"]["concave"]]
        if bent:
            lines.append(t("dash.s_shaped", names=J(bent), n=len(bent)))
        if lines:
            tk["curves"][m] = seq(*lines)

        cur = pm[m]["summary"]["currency"]
        tk["optimizer"][m] = {}
        for key, plans in pm[m]["optimizer"].items():
            o = plans["mean"]
            moves = sorted(o["channels"], key=lambda x: x["scenario_spend"] - x["current_spend"])
            cut, add = moves[0], moves[-1]
            delta = cut["current_spend"] - cut["scenario_spend"]
            # No channel gets more, so there is no "most into": the money cut stays unspent.
            raises = add["scenario_spend"] > add["current_spend"] * (1 + 1e-6) or not o["optimizer"]["unallocated"]
            still = _nothing_moves(o, key)
            line = t(f"dash.optimizer_{still[0]}", limit=key if key in (GRADE_LIMIT, NO_LIMIT) else "share",
                     pct=key not in (GRADE_LIMIT, NO_LIMIT) and _pct(float(key)), model=L(m),
                     name=still[1] and L(still[1])) if still else \
                t("dash.optimizer" if raises else "dash.optimizer_unspent",
                     limit=key if key in (GRADE_LIMIT, NO_LIMIT) else "share",
                     pct=key not in (GRADE_LIMIT, NO_LIMIT) and _pct(float(key)), model=L(m),
                     moved=money(delta, cur), out_of=L(cut["channel"]), into=L(add["channel"]),
                     unspent=money(o["optimizer"]["unallocated"], cur), gains=o["total_change"] >= 0,
                     change=outcome(m, o["total_change"]),
                     how_sure=bool(gain_text(o)), gain=gain_text(o))
            c = plans.get("p10")
            if still and c and not plans_differ(plans):
                c = None                # both keep today's split, which the line says
            elif c and not plans_differ(plans):
                line = seq(line, t("dash.cautious_same"))
            elif c:
                raised = c["optimizer"]["scores"]["p10_total_outcome"] - o["optimizer"]["scores"]["p10_total_outcome"]
                line = seq(line, t("dash.cautious", given_up=outcome(m, o["total_change"] - c["total_change"]),
                                   raised=outcome(m, raised), how_sure=bool(gain_text(c)), gain=gain_text(c)))
            tk["optimizer"][m][key] = line

        h = pm[m]["health"]
        fit = h.get("fit") or {}
        level = "national" if "national" in fit else next(iter(fit), None)
        test = (fit.get(level) or {}).get("test") if level else None
        held = bool(test) and test.get("r_squared") is not None and test.get("mape") is not None
        tk["health"][m] = t("dash.health", model=L(m), verdict=h["verdict"].split()[0].lower(),
                            n=len(h["warnings"]), held=held, r2=held and _num(test["r_squared"]),
                            mape=held and _pct(test["mape"], 1))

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
        parts: list[str] = []
        for v in ("agree", "disagree"):
            if by[v]:
                parts.append(_clause(v, J(by[v]), len(by[v]), first=not parts))
        parts += [_clause("outlier", J(chs), len(chs), who) for who, chs in apart2.items()]
        if by["inconclusive"]:
            parts.append(_clause("inconclusive", J(by["inconclusive"]), len(by["inconclusive"])))
        conflicts = [c["channel"] for c in cmp["optimizer"]["channels"]
                     if c["verdict"] == "conflict"]
        if conflicts:
            parts.append(t("dash.they.advice" if parts else "dash.advice", names=J(conflicts)))
        tk["compare"] = sentence(*(parts or [t("dash.nothing_common")]))
    tk["scenario"] = t("dash.scenario", robyn=any(ms.get(m).model_selection for m in names))
    return tk


# ---------------------------------------------------------------- languages

# Parts of the payload the page never shows as text, or only as numbers:
# leaving them out keeps a language's list of sentences short.
UNSEEN = {"curves", "scenario", "forecast", "predictions", "curve_shape_identification", "model_warnings",
          "regional_note", "channel_warnings", "limit_note", "extrapolation"}


def sentences(english: dict, other: dict) -> dict[str, str]:
    """Each sentence of the page in English -> in the active language, from
    the same payload built twice. Everything that isn't text must be equal:
    a language never changes a number. Text both builds hold in English (a
    tool's own answer) is written here when the catalogue has it."""
    out: dict[str, str] = {}
    names = {**english["labels"]["models"], **english["labels"]["channels"]}
    said = {**other["labels"]["models"], **other["labels"]["channels"]}
    names = {**{v: said[k] for k, v in names.items()}, **said}
    tools: list[str] = []

    def walk(a, b, path):
        if isinstance(a, dict) and isinstance(b, dict) and a.keys() == b.keys():
            for k in a:
                if k not in UNSEEN or path[-1:] == ("takeaways",):
                    walk(a[k], b[k], (*path, k))
        elif isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)) and len(a) == len(b):
            for i, (x, y) in enumerate(zip(a, b)):
                walk(x, y, (*path, i))
        elif isinstance(a, str) and isinstance(b, str):
            if a != b:
                if out.setdefault(a, str(b)) != b:
                    raise InternalError(f"the page's text {a!r} has two translations: {out[a]!r} and {b!r}")
            else:
                tools.append(a)
        elif a != b and not (a != a and b != b):
            raise InternalError(f"{path}: {a!r} in English and {b!r} in {i18n.active()}")

    walk(english, other, ())
    for text in dict.fromkeys(tools):
        if text not in out:
            new = names.get(text) or known(text, names)
            if new is None and text.endswith(".") and text.count(" ") > 3:      # an engine's prose
                new = t("dash.own_words", text=text)
            if new is not None and new != text:
                out[text] = str(new)
    return out


def page_texts(langs, sentences_by_lang: dict[str, dict], opens_in: str,
               used: dict[str, frozenset[str]] | None = None) -> dict:
    """What the page needs to write itself in each of ``langs``: the
    messages app.js uses (``page.*``), the formats, and the payload's
    sentences (none for English, which the payload holds)."""
    out = {}
    for lang in langs:
        cat = i18n.catalogue(lang)
        name, direction = i18n.LANGUAGES.get(lang, (lang, "ltr"))
        with i18n.use(lang):
            # Counted over the page's own texts and those its sentences used.
            review = i18n.review_state({k for k in cat["messages"] if k.startswith("page.")}
                                       | (used or {}).get(lang, frozenset()))
        out[lang] = {"name": name, "dir": direction, "format": cat["format"], "review": review,
                     "messages": {k: v["text"] for k, v in cat["messages"].items() if k.startswith("page.")},
                     "sentences": sentences_by_lang.get(lang, {})}
    return {"opens_in": opens_in, "languages": out}


# --------------------------------------------------------------------- page

def _embedded(obj: dict) -> str:
    """JSON for a <script> block. No "<" at all inside it, so the data can
    never close the tag or open a comment; the escape is the same character
    to JSON."""
    return json.dumps(obj, separators=(",", ":"), allow_nan=False).replace("<", "\\u003c")


def chart_library() -> str:
    """Chart.js for the page's own <script>, with its licences. The last
    line's source map is left out: it names a file the page doesn't have."""
    code = re.sub(r"\n//# sourceMappingURL=\S+\s*$", "\n", (CHART_JS / "chart.umd.min.js").read_text(encoding="utf-8"))
    notices = "\n\n".join((CHART_JS / f"LICENSE-{name}.txt").read_text(encoding="utf-8").strip()
                          for name in ("chartjs", "kurkle-color"))
    return f"/*\nChart.js and @kurkle/color, which it includes:\n\n{notices}\n*/\n{code}"


def render(payload: dict, title: str | None = None, texts: dict | None = None) -> str:
    template = (ASSETS / "template.html").read_text(encoding="utf-8")
    texts = texts or page_texts([i18n.DEFAULT], {}, i18n.DEFAULT)
    lang = texts["opens_in"]
    with i18n.use(lang):
        shown = title or t("page.title")
    parts = {
        "__LANG__": lang,
        "__DIR__": texts["languages"][lang]["dir"],
        "__TITLE__": _html_escape(shown),
        "__TITLED__": "" if title else 'data-text="page.title"',
        "/*__CSS__*/": (ASSETS / "style.css").read_text(encoding="utf-8"),
        "/*__CHART_JS__*/": chart_library(),
        "/*__MMM_JS__*/": (ASSETS / "mmm.js").read_text(encoding="utf-8"),
        "/*__I18N_JS__*/": (ASSETS / "i18n.js").read_text(encoding="utf-8"),
        "/*__APP_JS__*/": (ASSETS / "app.js").read_text(encoding="utf-8"),
        "__DATA__": _embedded(payload),
        "__TEXTS__": _embedded(texts),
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
    # Model -> its engine, for its name in each language (``model_names``).
    engines: dict[str, str] = field(default_factory=dict)
    # The run file's own words for its names and notes: {"fr": {"Radio": "Radio"}}.
    translations: dict[str, dict[str, str]] = field(default_factory=dict)
    # The models' fit configs by name, for an older export's outcome (``outcomes.run_configs``).
    configs: dict[str, dict] = field(default_factory=dict)
    currency: str = ""                  # the run file's, when it names one
    run_file: str = ""                  # its name, for a message

    def channel_label(self, channel: str) -> str:
        given = self.channel_labels.get(channel)
        return i18n.written(given, self.translations) if given else label(channel)


def model_names(engines: dict[str, str]) -> dict[str, str]:
    """A run's models by their engines' names; a second fit of one engine
    says which: "Meridian (calibrated)"."""
    from .report.data import ENGINE_LABEL
    out: dict[str, str] = {}
    for key, engine in engines.items():
        name = ENGINE_LABEL.get(engine) or label(key)
        if name in out.values():
            rest = key.removeprefix(engine).strip("_").replace("_", " ") or key
            name = f"{name} ({word(rest)})"
        out[key] = name
    return out


def __getattr__(name: str):
    if name == "SYNTHETIC_NOTE":        # in the active language, as the report's own fixed lines
        return t("dash.synthetic")
    raise AttributeError(name)  # internal: Python's own "no such name"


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
    return {"text": t("dash.synthetic"), "case_study": link}


def load_run(path: str | Path) -> Run:
    from .report.data import read_json as _read, refuse_truth, run_benchmarks, run_notes, run_translations

    path = Path(path)
    root = path.parent
    # Truth files are judged on what the run file names, below its folder,
    # by the report reader's own rule.
    def read_json(p):
        return _read(p, root)
    run = read_json(path)
    folders, engines = {}, {}
    for key, spec in run["models"].items():
        folder = root / spec["export"]
        refuse_truth(folder, "the dashboard", root=root)
        folders[key] = folder
        engines[key] = spec.get("engine", "")
    exps = ([read_json(p) for p in sorted((root / run["experiments"]).glob("*.json"))]
            if run.get("experiments") else [])
    models = ModelSet.load(folders)
    models = ModelSet(models.models, {**models.evidence, **run_benchmarks(run, root, "the dashboard")})
    regions.check_labels(run.get("region_labels"), regions.of_models(models.models.values()))
    return Run(models, model_names(engines),
               engines=engines, translations=run_translations(run),
               configs=outcomes.run_configs(run, root, read_json),
               grades=read_json(root / run["grades"]) if run.get("grades") else None,
               folder=root, grades_file=run.get("grades"),
               experiments=exps,
               readout_checks=read_json(root / run["readout_checks"]) if run.get("readout_checks") else None,
               channel_labels=dict(run.get("channel_labels") or {}),
               region_labels=dict(run.get("region_labels") or {}),
               synthetic=synthetic_flag(run),
               currency=run.get("currency") or "", run_file=path.name,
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


def build(source: str | None, out_dir: str | Path, title: str | None = None,
          datasets: list[tuple[str, str, str]] | None = None, run: str | Path | None = None,
          links: list[tuple[str, str]] | None = None, lang: str | None = None,
          langs: list[str] | None = None, told: list[str] | None = None) -> Path:
    """Write the page. ``datasets``: (id, label, source) triples for one page
    with a dataset switcher (the page opens ``?data=<id>``, default the
    first); ``run``: a report run file (models, names, grades, experiments
    and readout checks); otherwise ``source`` alone, as before. ``links``:
    (text, href) pairs shown under the subtitle (``page_links``).

    ``langs``: the languages the page carries (default: all), for its
    language menu; ``lang``: the one it opens in (default: the run file's
    ``language``, else the one ``rapid-mmm init`` recorded, else English).
    ``told``: a list to add the terminal's lines to (``to_settle``)."""
    from .report.data import run_language
    opens_in = (run_language(run, lang) if run is not None else
                lang if lang == i18n.PSEUDO else i18n.resolve(lang) if lang else i18n.DEFAULT)
    carried = [x if x == i18n.PSEUDO else i18n.resolve(x) for x in langs or i18n.LANGUAGES]
    carried = list(dict.fromkeys([*carried, opens_in]))
    extra = page_links(links)
    if datasets:
        ids = [d[0] for d in datasets]
        if len(set(ids)) != len(ids):
            raise UserValueError(
                what=f"two --dataset options share an id: {ids}.",
                why="dataset ids must be unique: the page opens a dataset by its id (?data=ID).",
                next_step="give each --dataset a different ID.")
        pages = [partial(build_payload, load_models(src), source=source_folders(src), made=Made())
                 for _, _, src in datasets]
    elif run is not None:
        r = load_run(run)
        pages = [partial(build_payload, r.models, r.labels, r, made=Made())]
    else:
        pages = [partial(build_payload, load_models(source), source=source_folders(source), made=Made())]
    with i18n.use(i18n.DEFAULT):
        english = [make() for make in pages]
    if told is not None:
        told += dict.fromkeys(line for make in pages for line in make.keywords["made"].once(SETTLE, list))
    said: dict[str, dict[str, str]] = {}
    used: dict[str, frozenset[str]] = {}
    for code in carried:
        if code == i18n.DEFAULT:
            continue
        with i18n.use(code):
            said[code] = {}
            for make, first in zip(pages, english):
                said[code].update(sentences(first, make()))
            used[code] = i18n.said()
    if datasets:
        payload = {"datasets": [{"id": i, "label": lab, "payload": made}
                                for (i, lab, _), made in zip(datasets, english)]}
    else:
        payload = english[0]
    if extra:
        payload["links"] = extra
    return write_page(payload, out_dir, title, page_texts(carried, said, opens_in, used))


def write_page(payload: dict, out_dir: str | Path, title: str | None = None, texts: dict | None = None) -> Path:
    """Write ``payload`` (from build_payload) as ``out_dir/index.html``.
    ``texts``: the page's languages (``page_texts``); English without."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    page = out / "index.html"
    write_text(page, render(_clean(payload), title, texts))
    return page


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(
        description="Build a static rapid-mmm dashboard (site/index.html) from model exports.")
    p.add_argument("--models", help="export folder, folder with models.json, a models.json "
                                    "file, or name=folder pairs (default: MMM_MODELS / "
                                    "MMM_DATA_DIR / the bundled samples)")
    p.add_argument("--out", default="site", help="output folder (default: site)")
    p.add_argument("--title", help="the page's title (default: Rapid MMM dashboard)")
    p.add_argument("--lang", help=i18n.LANG_HELP)
    p.add_argument("--langs", nargs="+", metavar="CODE", help=i18n.LANGS_HELP)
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
    told: list[str] = []
    page = build(args.models, args.out, args.title,
                 [tuple(d) for d in args.dataset] if args.dataset else None, run=args.run,
                 links=[tuple(x) for x in args.link] if args.link else None, lang=args.lang, langs=args.langs, told=told)
    print("\n".join([f"Wrote {page}", *told]))
    for line in left_off([] if args.run else [d[2] for d in args.dataset] if args.dataset else [args.models]):
        print(f"Left out: {line}")


__all__ = ["build", "build_payload", "render", "money", "label", "model_folders"]

if __name__ == "__main__":
    main()
