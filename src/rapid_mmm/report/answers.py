"""The four answers behind a channel's grade, in the client report's words
(0.12.1, grades PR 2; wording approved 2026-12-21 in
docs/design/grades_wording.md).

grades.json gives each answer's word and letter, and its reason: the
pieces grading wrote, joined with "; ". The report rewords each piece from
the table below (a piece with no wording stops the report, as
``grades.client_words`` does) and fills in the numbers from grades.json's
own fields, with the report's labels for models and channels. Nothing here
changes a grade or reads anything but grades.json.

The words themselves are in the catalogue (``ans.short.*``, ``ans.found.*``,
``ans.act.*``, ``ans.why.*``); the tables name them.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

from .. import grades, knowledge
from ..errors import InternalError
from ..i18n import Text, formats, join, sentence, seq, t
from . import fmt


def __getattr__(name: str):
    """Fixed lines in the active language, read like the constants they were."""
    key = {"STANDING_LINE": "answers.standing", "NOTHING": "ans.nothing", "LIMITS_NOTE": "ans.limits"}.get(name)
    if key is None:
        raise AttributeError(name)  # internal: Python's own "no such name"
    return t(key)


# Actions (catalogue: ``ans.act.<name>``), written to follow "Next step:"
# (lower case, no full stop). These also say ", or run a test", once, after
# whatever they are joined to.
OR_TEST = {"vary", "vary_time", "proxy", "bring_back", "off_peak"}

# The answers' words, by the English word grades.json holds. "None" reads
# as a stray value on a slide: the report says "No test yet"; grades.json
# and the dashboard keep "None" (decided 2026-12-21).
ANSWER_KEY = {"Passed": "passed", "Review": "review", "Failed": "failed", "Clear": "clear", "Blurred": "blurred",
              "Blind": "blind", "Agree": "agree", "Mixed": "mixed", "Disagree": "disagree",
              "Confirmed": "confirmed", "None": "no_test", "Contradicted": "contradicted",
              grades.SET_ASIDE: "set_aside"}


def answer_word(answer: str) -> str:
    """grades.json's answer in the report's words."""
    if answer not in ANSWER_KEY:
        raise InternalError(f"the answer {answer!r} has no client wording (report.answers)")
    return t(f"ans.word.{ANSWER_KEY[answer]}")


@dataclass(frozen=True)
class Piece:
    """One reason, as catalogue names. ``short`` goes beside the answer word
    (None: say nothing there; ``minor``: only when no other piece speaks),
    ``found`` is a clause of "What we found" (``follow``: joined to the
    one before with ", and "), ``action`` and ``purpose`` make the fix."""
    short: str | None
    found: str | Callable[["Ctx"], str]
    action: str | None = None
    purpose: str | None = None
    minor: bool = False
    follow: bool = False
    alone: str | None = None                # ``found`` when nothing precedes it


@dataclass
class Ctx:
    """What a clause needs: the channel's labels, the headline's models and
    their grades.json entries, and the regex match of the piece."""
    low: str
    lows: Callable[[Sequence[str]], str]
    engine: Mapping[str, str]
    models: Sequence[str]
    entries: Mapping[str, Mapping]          # model -> grades.json channel entry
    model_info: Mapping[str, Mapping]       # model -> grades.json model entry
    match: re.Match | None = None
    one_series: bool = False                # the data have one region or none, so no text names regions

    def ident(self, key):
        vals = [((e.get("components") or {}).get("identifiability") or {}).get("value") or {}
                for e in self.entries.values()]
        return [v.get(key) for v in vals]

    def name(self, model: str) -> str:
        return self.engine.get(model, model)


def _pct_span(xs) -> str:
    xs = sorted(x for x in xs if x is not None)
    return fmt.points_span(xs[0] * 100, xs[-1] * 100, 0) if xs else ""


def _digits(v: float) -> int:
    """The decimals a figure is written with: 33 -> 0, 2.5 -> 1."""
    return len(f"{v:g}".partition(".")[2])


def _model_ranges(ctx: Ctx) -> list[tuple[str, str]]:
    return [(ctx.name(m), fmt.ratio_interval(*ctx.entries[m]["roi_ci"]))
            for m in ctx.models if ctx.entries[m].get("roi_ci")]


def _ranges(ctx: Ctx) -> str:
    """"A 1.20–1.90 per $1 against B 0.80–1.10"."""
    out = None
    for name, span in _model_ranges(ctx):
        said = t("ans.model_range", model=name, range=span, unit=out is None)
        out = said if out is None else t("ans.against", a=out, b=said)
    return out or ""


def _compared(kind: str) -> Callable[[Ctx], str]:
    return lambda ctx: t(f"ans.found.{kind}", ranges=_ranges(ctx))


def _settled(ctx: Ctx) -> str:
    cov = [((ctx.model_info[m].get("predictive_check") or {}).get("coverage") or {}) for m in ctx.models]
    said = {"seen": "none"}
    if cov and all(c.get("weeks") for c in cov):
        pairs = {(c["covered"], c["weeks"]) for c in cov}
        if len(pairs) == 1:
            k, weeks = pairs.pop()
            said = {"seen": "same", "k": k, "weeks": weeks}
        else:
            said = {"seen": "each", "list": seq(*(t("ans.forecast", k=c["covered"], weeks=c["weeks"], model=ctx.name(m))
                                                  for m, c in zip(ctx.models, cov)), sep=formats()["list"]["comma"])}
    return t("ans.found.settled", n=len(ctx.models), **said)


def _varies(ctx: Ctx) -> str:
    parts = []
    cv = [x for x in ctx.ident("within_geo_cv") if x is not None]
    if cv:
        parts.append(t("ans.found.varies_by_week" if ctx.one_series else "ans.found.varies_by", span=_pct_span(cv)))
    narrowed = [((((e.get("components") or {}).get("identifiability") or {}).get("value") or {})
                 .get("prior_part") or {}).get("contraction") for e in ctx.entries.values()]
    if any(x is not None for x in narrowed):
        parts.append(t("ans.found.narrowed_by", span=_pct_span(narrowed)))
    return seq(*parts, sep=formats()["clause_break"]) if parts else t("ans.found.varies")


def _barely_varies(ctx: Ctx) -> str:
    # By the data, not by which of the two sentences the grades file holds:
    # grades from before 0.12.3 say "within regions" of one series too.
    return t("ans.found.barely_varies_week" if ctx.one_series else "ans.found.barely_varies")


NARROWED, NOT_NARROWED = "ans.found.narrowed", "ans.found.not_narrowed"


def narrowed(lo: float, hi: float | None = None, none: bool = False) -> Text:
    """"the data narrowed the starting range by only 2%", or by a span,
    "or not at all" (``none``) when a model's data didn't narrow it."""
    hi = lo if hi is None else hi
    span = (fmt.points(lo, _digits(lo)) if lo == hi else
            fmt.points_span(lo, hi, max(_digits(lo), _digits(hi))))
    return t(NARROWED, span=span, lo=lo, hi=hi, none=none)


def _narrowed(ctx: Ctx) -> str:
    # The piece's own figure: another model at the same letter may not have
    # narrowed at all (a negative contraction), which its own piece says.
    return narrowed(float(ctx.match.group(1)))


def _merge_narrowing(clauses: list[Text]) -> list[Text]:
    """One clause for the models' narrowing: the figures as a span, and
    "or not at all" when a model's data didn't narrow its range."""
    def key(c):
        return getattr(c, "key", None)
    figs = sorted({c.params["lo"] for c in clauses if key(c) == NARROWED})
    if not figs:
        return clauses
    merged = narrowed(figs[0], figs[-1], none=any(key(c) == NOT_NARROWED for c in clauses))
    out, done = [], False
    for c in clauses:
        if key(c) in (NARROWED, NOT_NARROWED):
            if not done:
                out.append(merged)
                done = True
        else:
            out.append(c)
    return out


def _pairs(ctx: Ctx) -> str:
    pairs = next((p for p in ctx.ident("pairs") if p), None) or [x.strip() for x in ctx.match.group(1).split(",")]
    return t("ans.found.pairs", names=ctx.lows(pairs))


def _on_air_rarely(ctx: Ctx) -> str:
    share = next((x for x in ctx.ident("on_air_share") if x is not None), None)
    return t("ans.found.rarely_on_air") if share is None else t("ans.found.on_air_only", share=fmt.pct(share, 1))


def _wide(ctx: Ctx) -> str:
    widths = {}
    for m in ctx.models:
        v = ((ctx.entries[m].get("components") or {}).get("agreement") or {}).get("value") or {}
        widths.update(v.get("relative_widths") or {})
    wide = [m for m in ctx.models if (widths.get(m) or 0) > 1]
    who = "each" if not wide or len(wide) == len(ctx.models) else "one" if len(wide) == 1 else "some"
    ranges = seq(*(t("ans.model_range", model=name, range=span, unit=False) for name, span in _model_ranges(ctx)),
                 sep=formats()["list"]["comma"])
    return t("ans.found.wide", who=who, models=join([ctx.name(m) for m in wide]), ranges=ranges)


def _overlap(ctx: Ctx) -> str:
    return t("ans.found.overlap", ranges=_ranges(ctx), share=fmt.points(float(ctx.match.group(1)), 0))


def _outlier(ctx: Ctx) -> str:
    return t("ans.found.outlier", ranges=_ranges(ctx), model=ctx.name(ctx.match.group(1)))


def _set_aside(ctx: Ctx) -> str:
    return t("ans.found.set_aside", test=ctx.match.group(1), zero=bool(ctx.match.group(2)))


def _beside(share: float, limit: float) -> str:
    """A share as a percent, with the decimals it needs not to read as a
    limit it isn't: 30.4% beside 30%, never "30%"."""
    nd = next((d for d in range(9) if fmt.half_up(share * 100, d) != fmt.half_up(limit * 100, d)), 0)
    return fmt.points(share * 100, nd)


def _start_share(ctx: Ctx) -> str:
    """Media's share before the models see the data: one range over those that fail the check."""
    seen = [pc for m in ctx.models if (pc := ctx.model_info[m].get("prior_check")) and pc["fired"]]
    low, high = seen[0]["low"], seen[0]["high"]
    return t("ans.found.start_share", n=len(seen),
             lo=_beside(min(pc["media_share_ci"][0] for pc in seen), low),
             hi=_beside(max(pc["media_share_ci"][1] for pc in seen), high),
             low=fmt.points(low * 100, 0), high=fmt.points(high * 100, 0))


def _unseen(ctx: Ctx) -> str:
    """Why no holdout check ran, from the rest of grading's reason."""
    why = ctx.match.group(1)
    if why == "the export has no holdout":
        return t("ans.found.no_holdout")
    return t("ans.found.no_forecast" if "predictive interval" in why else "ans.found.not_checked")


# --- every reason grading gives, worded for a client ---------------------
# Exact pieces, then pieces that start with a phrase (the rest is the
# analyst's text: its own "; " pieces belong to it), then patterns.

EXACT: dict[tuple[str, str], Piece] = {
    # 1. checks (grading.component_words, grades.CAP_QUESTION)
    ("checks", "the sampler settled"): Piece("settled", _settled),
    ("checks", "the sampler needs review"): Piece("not_settled", "not_settled", "refit_longer"),
    ("checks", "the chains split (a stuck chain or competing modes)"): Piece("two_answers", "two_answers", "setup"),
    ("checks", "the sampler failed"): Piece("fit_failed", "fit_failed", "refit"),
    ("checks", "the model is missing a region that is in its data"): Piece(
        "region_missing", "region_missing", "refit"),
    ("checks", "the holdout check failed"): Piece("poor_forecast", "poor_forecast", "review_baseline"),
    ("checks", "Robyn has no posterior"): Piece("no_range", "robyn", "add_ranged_model"),
    ("checks", "the model failed its health checks"): Piece("health_failed", "health_failed", "fix_model"),
    ("checks", "the model's health is unknown"): Piece("health_unknown", "health_unknown", "rerun_health"),
    # 2. data
    ("data", "its spend varies enough to measure"): Piece("varies", _varies),
    ("data", "its spend barely varies within regions"): Piece("barely_varies", _barely_varies, "vary"),
    ("data", "its spend barely varies from week to week while on air"): Piece("barely_varies", _barely_varies, "vary"),
    ("data", "its spend variation couldn't be measured"): Piece("not_measured", "not_measured", "vary"),
    ("data", "on air in under 10% of weeks"): Piece("rarely_on_air", _on_air_rarely, "vary"),
    ("data", "the data didn't narrow the starting range"): Piece("data_say_little", "not_narrowed", "vary", minor=True),
    ("data", "how far the data narrowed the starting range wasn't checked"): Piece(
        "narrowing_unchecked", "narrowing_unchecked", "save_starting_ranges"),
    ("data", "every model leans on the same assumption here (a shared blind spot)"): Piece(
        "same_assumption", "same_assumption", "proxy"),
    # 3. agreement
    ("agreement", "the models' ranges agree"): Piece("ranges_agree", _compared("ranges_agree")),
    ("agreement", "the ranges overlap only partly"): Piece(
        "partly_overlap", _compared("partly_overlap"), "geo_test", "settle"),
    ("agreement", "a model's range is wider than its estimate"): Piece("too_uncertain", _wide, "geo_test", "settle"),
    ("agreement", "the models disagree"): Piece("far_apart", _compared("far_apart"), "geo_test", "settle"),
    ("agreement", "only one model compared"): Piece("one_model", "one_model", "second_model"),
    ("agreement", "every model compared is the same engine"): Piece("same_engine", "same_engine", "second_model"),
    ("agreement", "not compared: the model failed its health checks"): Piece(
        "model_not_compared", "failed_not_compared", "fix_before_comparing"),
    ("agreement", "not compared: the model's health is unknown"): Piece(
        "model_not_compared", "unknown_not_compared", "rerun_health"),
    ("agreement", grades.EXCLUSION_WORDS): Piece("model_left_out", "left_out_ceiling", "bring_back"),
    # 4. test
    ("test", "no test on record"): Piece("no_test", "no_test", "geo_test", "confirm"),
    ("test", "a validated test agrees with the model"): Piece("test_agrees", "test_agrees"),
    ("test", "it was calibrated on that test, so the match isn't independent"): Piece(None, "calibrated", follow=True),
    ("test", "a flagged readout agrees with the model"): Piece("flagged_agrees", "flagged_agrees", "clean_rerun",
                                                              "confirm_it"),
    ("test", "a test too imprecise to confirm the model"): Piece("imprecise", "imprecise", "precise_rerun",
                                                                 "confirm_it"),
    ("test", "the model predicts no clear effect for this test"): Piece("no_direction", "no_direction", "use_test",
                                                                       "settle_effect"),
    ("test", "calibrated on this test, the model still predicts no clear effect for it"): Piece(
        "no_direction", "still_no_direction", "setup"),
    ("test", "calibration couldn't use this test, and the model predicts no clear effect for it"): Piece(
        "no_direction", "no_direction", "setup"),
    ("test", "a validated test contradicts the model"): Piece("contradicts", "contradicts", "adjust_or_refit"),
    ("test", "a test is planned, with no result yet"): Piece("planned", "planned", "read_test"),
    ("test", "whether the test moved the estimate wasn't checked"): Piece(
        "effect_unchecked", "effect_unchecked", "compare_before_test"),
    ("test", grades.PAIR_LACKS_CHANNEL + "so whether the test moved the estimate wasn't checked"): Piece(
        "effect_unchecked", "effect_no_channel", "refit_with_channel"),
}

PREFIX: dict[tuple[str, str], Piece] = {
    ("checks", "the holdout check wasn't run: "): Piece("unseen_unchecked", _unseen, "leave_out_weeks"),
    ("checks", "no sampler checks: "): Piece("no_fit_checks", "no_fit_checks", "check_fit"),
    ("data", "the data check blocks: "): Piece("data_failed", "data_failed", "fix_data"),
    ("agreement", "the models can't be compared: "): Piece("model_not_compared", "other_data", "same_file"),
    ("agreement", "left out of this channel by the analyst: "): Piece(
        "model_left_out", "left_out", "bring_back_later"),
    ("test", "a test that can't count: "): Piece("cant_count", "cant_count", "check_test"),
}

PATTERN: list[tuple[str, re.Pattern, Piece]] = [
    ("data", re.compile(r"its spend moves with (.+)$"), Piece("moves_with", _pairs, "vary")),
    ("data", re.compile(r"the data narrowed the starting range by only ([\d.]+)%$"),
     Piece("data_say_little", _narrowed, "vary", minor=True)),
    ("agreement", re.compile(r"ranges overlap (\d+)%$"), Piece("partly_overlap", _overlap, "geo_test", "settle")),
    ("agreement", re.compile(r"one model is the outlier \((.+)\)$"), Piece("apart", _outlier, "geo_test", "settle")),
    ("test", re.compile(r"test (\S+) wasn't used to adjust the models(\. Its result's 90% range includes zero)?$"),
     Piece(None, _set_aside)),
]

# The knowledge entries' pieces (their titles, lower-cased) by id.
ENTRY_CLIENT: dict[str, Piece] = {
    "stuck-chain-or-competing-modes": Piece("two_answers", "two_answers", "setup"),
    "priors-imply-absurd-media-share": Piece("start_share", _start_share, "setup"),
    "baseline-speed-differs-across-engines": Piece("baselines_differ", "baselines_differ", "setup"),
    "benchmark-prior-pins-carryover": Piece("setup_review", "pinned_carryover", "setup"),
    "baseline-level-tradeoff": Piece("setup_review", "level_tradeoff", "setup"),
    "indicator-controls-become-region-intercepts": Piece("setup_review", "region_markers", "setup"),
    "raw-controls-act-as-a-second-intercept": Piece("setup_review", "raw_control", "setup"),
    "collinear-channels-swap-a-brand-effect": Piece("moves_with", "swap_brand", "proxy"),
    "control-is-a-mediator": Piece("mediator", "mediator", "proxy"),
    "demand-following-channel-over-credited": Piece("follows_demand", "follows_demand", "proxy"),
    grades.FLIGHTED: Piece("high_weeks", "high_weeks", "off_peak"),
    "vif-passes-but-pairs-are-inseparable": Piece("moves_with", "alongside", "vary"),
    "low-osa-weeks-flagged-as-anomalies": Piece("stock_out", "stock_out", "vary"),
    "posterior-wider-than-prior": Piece("data_add_little", "wider_than_start", "vary"),
    "calibration-must-target-the-experiment": Piece("wrong_target", "wrong_target", "compare_prediction"),
    "experiment-readout-confounded": Piece("measured_more", "measured_more", "check_test", minor=True, follow=True,
                                           alone="measured_more_alone"),
    "go-dark-partial-capture": Piece("partial_capture", "partial_capture", "cool_down"),
    "prior-cant-override-confounded-evidence": Piece("couldnt_move", "couldnt_move", "check_test"),
    "converged-but-wrong": Piece("test_shows_off", "test_shows_off", "adjust_to_test"),
    "placebo-draw-dependent": Piece("weeks_chosen", "weeks_chosen", "check_test"),
}
NOTHING_FOUND = Piece("nothing", "nothing")

# The starting assumptions' step depends on the model (issue 175): grades.json
# names the settings it lacks, or says why no step raises the grade yet.
START = ENTRY_CLIENT["priors-imply-absurd-media-share"]
START_SETTINGS = (grades.FIX_START, grades.FIX_START_PYMC)
NO_STEP = {grades.FIX_START_KEPT: "start_kept", grades.FIX_START_EITHER: "start_either",
           grades.FIX_START_COUNT: "start_count"}


def _no_step(fix: str | None) -> str | None:
    """The action that says why no step raises the grade yet, when that is
    how grades.json's fix starts."""
    return next((name for said, name in NO_STEP.items() if (fix or "").startswith(said)), None)


def no_step(next_step: str | None) -> bool:
    """Whether grades.json's next step says that nothing raises the grade yet."""
    return _no_step(next_step) is not None


def _start_action(fix: str | None) -> str | None:
    if _no_step(fix):
        return None                         # said on its own, before any other action
    return "start" if any(s in (fix or "") for s in START_SETTINGS) else START.action


# An entry's title in grades files from before 0.12.4, reworded since (issue 180).
FORMER_TITLES = {"effect priors that imply media is most of revenue": "priors-imply-absurd-media-share"}


def _entry_titles() -> dict[str, str]:
    return {**FORMER_TITLES, **{e["title"][:1].lower() + e["title"][1:]: e["id"] for e in knowledge.entries()}}


def _one(q: str, text: str, titles: Mapping[str, str]) -> tuple[Piece, re.Match | None] | None:
    if (q, text) in EXACT:
        return EXACT[(q, text)], None
    if text == "nothing found against it":
        return NOTHING_FOUND, None
    if text in titles and titles[text] in ENTRY_CLIENT and grades.ENTRY_QUESTION.get(titles[text]) == q:
        return ENTRY_CLIENT[titles[text]], None
    for pq, pat, piece in PATTERN:
        m = pat.match(text) if pq == q else None
        if m:
            return piece, m
    return None


def parse_matched(q: str, reason: str) -> list[tuple[Piece, re.Match | None]]:
    """The pieces of an answer's reason, each with its regex match. A piece
    that starts with a PREFIX phrase takes every following piece that isn't
    a reason of its own (its rest is the analyst's text)."""
    titles = _entry_titles()
    out: list[tuple[Piece, re.Match | None]] = []
    absorbing = False
    parts = [p for p in reason.split("; ") if p]
    # A knowledge title can hold "; " itself ("a prior can't override ...;
    # add the experiment as a likelihood"): put its parts back together.
    joined, i = [], 0
    while i < len(parts):
        j = next((j for j in range(len(parts), i + 1, -1) if "; ".join(parts[i:j]) in titles), i + 1)
        joined.append("; ".join(parts[i:j]))
        i = j
    for text in joined:
        pre = next(((piece, start) for (pq, start), piece in PREFIX.items()
                    if pq == q and text.startswith(start)), None)
        if pre is not None:
            out.append((pre[0], re.match(re.escape(pre[1]) + r"(.*)$", text)))
            absorbing = True
            continue
        hit = _one(q, text, titles)
        if hit is None:
            # Absorb the analyst's own text, but never something shaped like
            # a reason grading writes (a knowledge title, a cap's words): a
            # second model's new reason must still stop the report.
            if absorbing and not _reason_shaped(text, titles):
                continue
            raise InternalError(f"the {q} reason {text!r} has no client wording (report.answers)")
        absorbing = False
        out.append(hit)
    return out


def _reason_shaped(text: str, titles) -> bool:
    if text in titles:
        return True
    for _key, _q, _level, words, _fix in grades.CAP_QUESTION:
        head = words.split("{rest}")[0]
        if text == words or ("{rest}" in words and head and text.startswith(head)):
            return True
    return False


def parse(q: str, reason: str) -> list[Piece]:
    """The client pieces of one answer's reason (see ``parse_matched``)."""
    return [p for p, _m in parse_matched(q, reason)]


def _action(names: Sequence[str], low: str, *, one_engine: bool = False, one_series: bool = False) -> str:
    """One action from several: "A, or run a test" and "B, or run a test"
    become "A, and B, or run a test"; repeats are said once. With
    ``one_engine`` a test isn't offered: it can't raise the grade. With
    ``one_series`` spend varies over time only: a model of one series can't
    see it vary by region."""
    names = list(dict.fromkeys("vary_time" if one_series and a == "vary" else a for a in names))
    if not names:
        return ""
    said = seq(*(t(f"ans.act.{a}", name=low) for a in names), sep=formats()["list"]["clauses"])
    return t("ans.or_test", action=said) if not one_engine and any(a in OR_TEST for a in names) else said


def quarter_limit(h: Mapping, grade: str) -> float:
    """How far spend may move in one quarter at this grade, in percent: the
    limit in the channel's headline, else the default for the grade."""
    return (h.get("buying") or {}).get("limit_pct", grades.DEFAULT_BUYING_LIMITS[grade])


def limit_text(limit: float) -> str:
    return fmt.points(limit, _digits(limit))


def buying_line(grade: str, limit: float, limits_from: str = "default", *, test_confirmed: bool = False,
                next_action: str | None = None, no_step: bool = False) -> str:
    """The buying action for a grade (approved 2026-12-21), with its limit
    and where the limit came from. ``no_step``: nothing raises the grade yet,
    so it doesn't ask to fix something first."""
    if no_step:
        return t("ans.buy.no_step")
    said = {"pct": limit_text(limit), "default": limits_from == "default"}
    if grade == "B":
        said["more"] = next_action if test_confirmed and next_action else t("ans.act.run_test")
    return t(f"ans.buy.{grade if grade in ('A', 'B', 'C') else 'D'}", **said)


def graded_one_series(models: Mapping[str, Mapping]) -> bool:
    """Whether grades.json (its ``models``) says the data have one region or
    none; files from before 0.12.3 don't say."""
    return any((((c.get("components") or {}).get("identifiability") or {}).get("value") or {}).get("one_series")
               for m in models.values() for c in (m.get("channels") or {}).values())


def answer_block(h: Mapping, models: Mapping[str, Mapping], *, channel: str, lab: str, low: str,
                 lows: Callable[[Sequence[str]], str], engine: Mapping[str, str],
                 limits_from: str = "default", one_series: bool = False) -> dict | None:
    """The four rows, the grade, the buying line and the next steps of one
    channel's headline, in client words. None for a grades.json written
    before the four questions, or an ungraded channel. ``one_series``: the
    data have one region or none (also read from the grades)."""
    qs = h.get("questions")
    if not qs or not h.get("roi_grade"):
        return None
    one_series = one_series or graded_one_series(models)
    grade = h["roi_grade"]
    rows, fixes = [], {}
    for q in grades.QUESTIONS:
        a = qs[q]
        ms = [m for m in (a.get("models") or h.get("models") or []) if m in models]
        ctx = Ctx(low=low, lows=lows, engine=engine, models=ms,
                  entries={m: (models[m].get("channels") or {}).get(channel) or {} for m in ms},
                  model_info={m: models[m] for m in ms}, one_series=one_series)
        pieces = parse_matched(q, a["reason"])
        shorts = [p.short for p, _ in pieces if p.short and not p.minor]
        if not shorts:
            shorts = [p.short for p, _ in pieces if p.short][:1]
        aside = a["answer"] == grades.SET_ASIDE
        word = answer_word(a["answer"])
        answer = word if aside or not shorts else t(
            "ans.answer", word=word, why=seq(*(t(f"ans.short.{s}") for s in dict.fromkeys(shorts)),
                                             sep=formats()["list"]["comma"]))
        clauses: list[str] = []
        if q == "data" and not any(p.short == "rarely_on_air" for p, _ in pieces):
            share = next((x for x in ctx.ident("on_air_share") if x is not None), None)
            if share is not None:
                clauses.append(t("ans.found.on_air_always") if share >= 1 else
                               t("ans.found.on_air", share=fmt.pct(share)))
        for p, m in pieces:
            ctx.match = m
            found_ = p.alone if p.follow and not clauses and p.alone else p.found
            text = found_(ctx) if callable(found_) else t(f"ans.found.{found_}", name=ctx.low)
            if p.follow and clauses:
                clauses[-1] = join([clauses[-1], text], "clauses")
            else:
                clauses.append(text)
        # Several models can give the same piece (D's three "moves with"):
        # say it once, and the narrowing figures as one span.
        clauses = _merge_narrowing(list(dict.fromkeys(clauses)))
        at_grade = a["letter"] == grade and a["letter"] != "A"
        none = _no_step(a.get("fix"))
        asked = [_start_action(a.get("fix")) if p is START else p.action for p, _ in pieces]
        action = _action(["set_aside"] if aside else [x for x in asked if x], low,
                         one_engine=grades.needs_second_engine(h), one_series=one_series)
        purposes = [] if aside else [t(f"ans.why.{p.purpose}") for p, _ in pieces if p.action and p.purpose]
        if at_grade and not (action or none):
            raise InternalError(f"{channel}: the {q} answer holds the grade but has no client fix (report.answers)")
        if at_grade:
            fixes[q] = (action, list(dict.fromkeys(purposes)), a.get("fix"))
        fix = seq(*(sentence(x) for x in (none and _action([none], low), action) if x))
        rows.append({"q": q, "question": t(f"ans.question.{q}"), "answer": answer, "letter": a["letter"],
                     "found": sentence(*clauses), "fix": fix if at_grade else t("ans.nothing")})
    steps = next_steps(fixes, h.get("next_step"))
    test_ok = qs["test"]["letter"] == "A"
    start = fixes[_first(fixes, h.get("next_step"))][0] if fixes else None
    buying = buying_line(grade, quarter_limit(h, grade), limits_from, test_confirmed=test_ok, next_action=start,
                         no_step=no_step(h.get("next_step")))
    word = t(f"grade.{grade}")
    return {"grade": grade, "words": word, "rows": rows, "buying": buying, "steps": steps,
            "headline": t("ans.headline", name=lab, grade=grade, word=word)}


def _first(fixes: Mapping[str, tuple], next_step: str | None) -> str:
    """The question to start with: the one grades.json's next_step names."""
    return next((q for q, f in fixes.items() if f[2] == next_step), next(iter(fixes)))


def next_steps(fixes: Mapping[str, tuple], next_step: str | None) -> list[list[str]]:
    """"Next step:" when one action settles every answer at the grade,
    else "Start with:" (the answer grades.json's next_step names) and
    "Also needed:" (the others). Answers asking for the same action are
    one step, their purposes joined. When no step raises the grade yet,
    "Next step:" says so and why, and every action is under "Also needed:"."""
    none = _no_step(next_step)
    fixes = {q: f for q, f in fixes.items() if f[0]}
    if not fixes and not none:
        return []
    groups: dict[str, list[str]] = {_action([none], ""): []} if none else {}
    first = _first(fixes, next_step) if fixes else None
    order = [q for q in fixes if q == first] + [q for q in fixes if q != first]
    for q in order:
        action, purposes, _ = fixes[q]
        groups.setdefault(action, [])
        groups[action] += [p for p in purposes if p not in groups[action]]
    items = list(groups.items())
    a0, p0 = items[0]
    lead = t("ans.lead", action=a0, why=bool(p0), purposes=join(p0))
    if len(items) == 1:
        return [[t("ans.next_step"), lead]]
    rest = seq(*(t("ans.also", action=a, why=bool(p), purposes=join(p)) for a, p in items[1:]),
               sep=formats()["clause_break"])
    return [[t("ans.next_step" if none else "ans.start_with"), lead], [t("ans.also_needed"), t("ans.stop", text=rest)]]
