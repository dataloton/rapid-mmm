"""The four answers behind a channel's grade, in the client report's words
(0.12.1, grades PR 2; wording approved 2026-12-21 in
docs/design/grades_wording.md).

grades.json gives each answer's word and letter, and its reason: the
pieces grading wrote, joined with "; ". The report rewords each piece from
the table below (a piece with no wording stops the report, as
``grades.client_words`` does) and fills in the numbers from grades.json's
own fields, with the report's labels for models and channels. Nothing here
changes a grade or reads anything but grades.json.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

from .. import grades, knowledge
from ..errors import InternalError
from . import fmt

STANDING_LINE = "A grade measures the evidence behind a number, not the chance that it's right."
NOTHING = "Nothing needed."
LIMITS_NOTE = "Each limit is a share of the channel's current spend, per quarter."
QUESTION_CLIENT = {"checks": "Did the models pass their checks?",
                   "data": "Can the data separate this channel?",
                   "agreement": "Do the models agree?",
                   "test": "Has a test confirmed it?"}
TEST_SUFFIX = ", or run a test"

# Actions, written to follow "Next step:" (lower case, no full stop).
VARY = "vary its spend more, by region or over time" + TEST_SUFFIX
PROXY = "add a measure of demand to the models" + TEST_SUFFIX
SETUP = "review the model's setup and refit it"
GEO = "run a geo test on {low}"
CHECK_TEST = "check the test's design, then rerun it"
SET_ASIDE_ACTION = "re-read or rerun the set-aside test, or run a new geo test on {low}"
SETTLE = "settle which model is closer"
CONFIRM = "confirm the return"


REPORT_ANSWER_WORD = {"None": "No test yet"}


@dataclass(frozen=True)
class Piece:
    """One reason, in client words. ``short`` goes beside the answer word
    (None: say nothing there; ``minor``: only when no other piece speaks),
    ``found`` is a clause of "What we found" (``follow``: joined to the
    one before with ", and "), ``action`` and ``purpose`` make the fix."""
    short: str | None
    found: str | Callable[["Ctx"], str]
    action: str | None = None
    purpose: str | None = None
    minor: bool = False
    follow: bool = False
    alone: str | Callable[["Ctx"], str] | None = None  # ``found`` when nothing precedes it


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

    def ident(self, key):
        vals = [((e.get("components") or {}).get("identifiability") or {}).get("value") or {}
                for e in self.entries.values()]
        return [v.get(key) for v in vals]


def _models_word(ctx: Ctx) -> str:
    n = len(ctx.models)
    return "The model's" if n == 1 else "Both models'" if n == 2 else "All the models'"


def _pct_span(xs) -> str:
    xs = sorted(x for x in xs if x is not None)
    if not xs:
        return ""
    lo, hi = fmt.pct(xs[0]), fmt.pct(xs[-1])
    return lo if lo == hi else f"{lo[:-1]}–{hi}"


def _ranges(ctx: Ctx, sep: str = " against ", per_dollar: bool = True) -> str:
    out = []
    for m in ctx.models:
        ci = ctx.entries[m].get("roi_ci")
        if ci:
            out.append(f"{ctx.engine.get(m, m)} {fmt.ratio_interval(*ci)}" + (" per $1" if per_dollar and not out else ""))
    return sep.join(out)


def _settled(ctx: Ctx) -> str:
    text = f"{_models_word(ctx)} estimate{'' if len(ctx.models) == 1 else 's'} settled"
    cov = [((ctx.model_info[m].get("predictive_check") or {}).get("coverage") or {}) for m in ctx.models]
    if cov and all(c.get("weeks") for c in cov):
        pairs = {(c["covered"], c["weeks"]) for c in cov}
        if len(pairs) == 1:
            k, n = pairs.pop()
            who = "it" if len(ctx.models) == 1 else "each"
            text += f", and {who} forecast {k} of the {n} weeks it hadn't seen within its range"
        else:
            text += ", and forecast " + ", ".join(f"{c['covered']} of {c['weeks']} unseen weeks ({ctx.engine.get(m, m)})"
                                                for m, c in zip(ctx.models, cov)) + " within their ranges"
    return text


def _varies(ctx: Ctx) -> str:
    parts = []
    cv = [x for x in ctx.ident("within_geo_cv") if x is not None]
    if cv:
        parts.append(f"spend varies {_pct_span(cv)} within a region")
    narrowed = [((((e.get("components") or {}).get("identifiability") or {}).get("value") or {})
                 .get("prior_part") or {}).get("contraction") for e in ctx.entries.values()]
    if any(x is not None for x in narrowed):
        parts.append(f"the data narrowed the models' starting range by {_pct_span(narrowed)}")
    return "; ".join(parts) or "its spend varies enough to measure"


NARROWED = "the data narrowed the starting range by only "
NOT_NARROWED = "the data didn't narrow the starting range"


def _narrowed(ctx: Ctx) -> str:
    # The piece's own figure: another model at the same letter may not have
    # narrowed at all (a negative contraction), which its own piece says.
    return f"{NARROWED}{ctx.match.group(1)}%"


def _merge_narrowing(clauses: list[str]) -> list[str]:
    """One clause for the models' narrowing: the figures as a span, and
    "or not at all" when a model's data didn't narrow its range."""
    figs = sorted({float(c[len(NARROWED):-1]) for c in clauses if c.startswith(NARROWED)})
    none = NOT_NARROWED in clauses
    if not figs:
        return clauses
    span = f"{figs[0]:g}%" if len(figs) == 1 else f"{figs[0]:g}–{figs[-1]:g}%"
    merged = NARROWED + span + (", or not at all" if none else "")
    out, done = [], False
    for c in clauses:
        if c.startswith(NARROWED) or (none and c == NOT_NARROWED):
            if not done:
                out.append(merged)
                done = True
        else:
            out.append(c)
    return out


def _pairs(ctx: Ctx) -> str:
    pairs = next((p for p in ctx.ident("pairs") if p), None) or [x.strip() for x in ctx.match.group(1).split(",")]
    return f"its spend moves with {ctx.lows(pairs)}"


def _on_air_rarely(ctx: Ctx) -> str:
    share = next((x for x in ctx.ident("on_air_share") if x is not None), None)
    return f"on air in only {fmt.pct(share, 1)} of weeks" if share is not None else "rarely on air"


def _wide(ctx: Ctx) -> str:
    widths = {}
    for m in ctx.models:
        v = ((ctx.entries[m].get("components") or {}).get("agreement") or {}).get("value") or {}
        widths.update(v.get("relative_widths") or {})
    wide = [m for m in ctx.models if (widths.get(m) or 0) > 1]
    if not wide or len(wide) == len(ctx.models):
        who = "Each model's range is wider than its estimate itself"
    elif len(wide) == 1:
        who = f"{ctx.engine.get(wide[0], wide[0])}'s range is wider than its estimate itself"
    else:
        who = f"The ranges of {_join([ctx.engine.get(m, m) for m in wide])} are wider than their estimates"
    return f"{who} ({_ranges(ctx, ', ', False)}), so the models are too unsure to compare"


def _overlap(ctx: Ctx) -> str:
    return (f"{_ranges(ctx)}: they overlap by {ctx.match.group(1)}% of the narrower range; agreeing needs half")


def _outlier(ctx: Ctx) -> str:
    m = ctx.match.group(1)
    return f"{_ranges(ctx)}: {ctx.engine.get(m, m)} sits apart from the others"


def _set_aside(ctx: Ctx) -> str:
    text = f"Test {ctx.match.group(1)} wasn't used to adjust the models"
    return text + (". Its result's 90% range includes zero" if ctx.match.group(2) else "")


def _unseen(why: str) -> str:
    """Why no holdout check ran, from the rest of grading's reason."""
    if why == "the export has no holdout":
        return "the models were fitted on every week, so none were left out to check their forecasts"
    if "predictive interval" in why:
        return "the models' results don't include a forecast for weeks they didn't see, so their forecasts weren't checked"
    return "the models' forecasts for weeks they didn't see weren't checked"


def _join(items: Sequence[str]) -> str:
    items = list(items)
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


# --- every reason grading gives, worded for a client ---------------------
# Exact pieces, then pieces that start with a phrase (the rest is the
# analyst's text: its own "; " pieces belong to it), then patterns.

EXACT: dict[tuple[str, str], Piece] = {
    # 1. checks (grading.component_words, grades.CAP_QUESTION)
    ("checks", "the sampler settled"): Piece("their estimates settled", _settled),
    ("checks", "the sampler needs review"): Piece(
        "an estimate hasn't fully settled", "a model's estimate hasn't fully settled",
        "refit the model and let it settle for longer"),
    ("checks", "the chains split (a stuck chain or competing modes)"): Piece(
        "the fit gave two different answers", "the model's fit split between two different answers",
        SETUP),
    ("checks", "the sampler failed"): Piece("the fit didn't settle", "the model's estimate didn't settle",
                                            "refit the model before using it"),
    ("checks", "the holdout check failed"): Piece(
        "it forecast unseen weeks poorly", "it didn't forecast weeks the model hadn't seen well",
        "review the model's baseline and controls, then refit it"),
    ("checks", "Robyn has no posterior"): Piece(
        "one model gives no range", "Robyn reports a spread across candidate models rather than a 90% "
        "range, so its figures can only show direction", "add a model that gives a 90% range"),
    ("checks", "the model failed its health checks"): Piece(
        "a model failed its checks", "the model failed its health checks", "fix or refit the model before using it"),
    ("checks", "the model's health is unknown"): Piece(
        "a model's checks couldn't be run", "the model's health checks couldn't be run",
        "rerun the model's health checks"),
    # 2. data
    ("data", "its spend varies enough to measure"): Piece("its spend varies enough to measure", _varies),
    ("data", "its spend barely varies within regions"): Piece(
        "its spend barely changes", "its spend barely varies within regions", VARY),
    ("data", "its spend variation couldn't be measured"): Piece(
        "its spend changes couldn't be measured", "how much its spend varies couldn't be measured", VARY),
    ("data", "on air in under 10% of weeks"): Piece("it's rarely on air", _on_air_rarely, VARY),
    ("data", "the data didn't narrow the starting range"): Piece(
        "the data say little about it", "the data didn't narrow the starting range", VARY, minor=True),
    ("data", "how far the data narrowed the starting range wasn't checked"): Piece(
        "how much the data say wasn't checked", "how far the data narrowed the starting range wasn't checked",
        "save the models' starting ranges, so this can be checked"),
    ("data", "every model leans on the same assumption here (a shared blind spot)"): Piece(
        "every model leans on the same assumption", "every model relies on the same assumption here, so "
        "their agreement doesn't confirm the result", PROXY),
    # 3. agreement
    ("agreement", "the models' ranges agree"): Piece(
        "their ranges agree", lambda ctx: f"{_ranges(ctx)}: the ranges agree"),
    ("agreement", "the ranges overlap only partly"): Piece(
        "their ranges only partly overlap", lambda ctx: f"{_ranges(ctx)}: the ranges overlap only partly",
        GEO, SETTLE),
    ("agreement", "a model's range is wider than its estimate"): Piece("too uncertain to compare", _wide, GEO, SETTLE),
    ("agreement", "the models disagree"): Piece(
        "their ranges are far apart", lambda ctx: f"{_ranges(ctx)}: the ranges are too far apart to agree",
        GEO, SETTLE),
    ("agreement", "only one model compared"): Piece(
        "only one model compared", "only one model passed its checks, so there was nothing to compare it with",
        "fit a second kind of model on the same data" + TEST_SUFFIX),
    ("agreement", "not compared: the model failed its health checks"): Piece(
        "a model wasn't compared", "this model failed its health checks, so it wasn't compared with the others",
        "fix or refit the model before comparing it"),
    ("agreement", "not compared: the model's health is unknown"): Piece(
        "a model wasn't compared", "this model's health checks couldn't be run, so it wasn't compared with "
        "the others", "rerun the model's health checks"),
    ("agreement", grades.EXCLUSION_WORDS): Piece(
        "a model was left out", "one model was left out of this channel's grade, so the grade stays at most B",
        "bring the model back once its reason no longer holds" + TEST_SUFFIX),
    # 4. test
    ("test", "no test on record"): Piece("no test on record", lambda ctx: f"No test has measured {ctx.low} yet",
                                         GEO, CONFIRM),
    ("test", "a validated test agrees with the model"): Piece("a test agrees with the models",
                                                              "a test agrees with the models"),
    ("test", "it was calibrated on that test, so the match isn't independent"): Piece(
        None, "the models were adjusted to that test, so the match isn't independent", follow=True),
    ("test", "a flagged readout agrees with the model"): Piece(
        "a flagged test agrees", "a test agrees with the models, but its result was flagged",
        "rerun the test with a clean design", "confirm it"),
    ("test", "a validated test contradicts the model"): Piece(
        "a test contradicts the models", "a validated test contradicts the models, so the test result takes "
        "precedence", "adjust the models to the test, or refit them, before using this figure"),
    ("test", "a test is planned, with no result yet"): Piece(
        "a test is planned", "a test is planned and has no result yet", "read the test when it ends"),
    ("test", "whether the test moved the estimate wasn't checked"): Piece(
        "the test's effect wasn't checked", "the models were adjusted to a test, but the version fitted without "
        "it wasn't available, so we couldn't check whether the test changed the estimate",
        "compare with the models fitted before the test was used"),
}

PREFIX: dict[tuple[str, str], Piece] = {
    ("checks", "the holdout check wasn't run: "): Piece(
        "not yet checked on unseen weeks", lambda ctx: _unseen(ctx.match.group(1)),
        "refit leaving out the last weeks, and check the forecast for them"),
    ("checks", "no sampler checks: "): Piece(
        "its fitting checks weren't available", "the model's fitting checks weren't available, so we can't "
        "confirm its estimate settled", "check the model's fit before relying on it"),
    ("data", "the data check blocks: "): Piece(
        "the data failed a basic check", "the data failed a basic check (such as repeated or missing weeks, or "
        "too short a history), so no result can be relied on until the data are fixed and the models refitted",
        "fix the data and refit the models"),
    ("agreement", "the models can't be compared: "): Piece(
        "a model wasn't compared", "one model was fitted on a differently prepared version of the data, so it "
        "wasn't compared with the others", "fit the models on the same data file"),
    ("agreement", "left out of this channel by the analyst: "): Piece(
        "a model was left out", "one model was left out of this channel by the analyst",
        "bring the model back once the reason no longer holds"),
    ("test", "a test that can't count: "): Piece(
        "the test can't count here", "a test was run, but its result can't count here", CHECK_TEST),
}

PATTERN: list[tuple[str, re.Pattern, Piece]] = [
    ("data", re.compile(r"its spend moves with (.+)$"), Piece("it moves with other media", _pairs, VARY)),
    ("data", re.compile(r"the data narrowed the starting range by only ([\d.]+)%$"),
     Piece("the data say little about it", _narrowed, VARY, minor=True)),
    ("agreement", re.compile(r"ranges overlap (\d+)%$"),
     Piece("their ranges only partly overlap", _overlap, GEO, SETTLE)),
    ("agreement", re.compile(r"one model is the outlier \((.+)\)$"), Piece("one model sits apart", _outlier, GEO, SETTLE)),
    ("test", re.compile(r"test (\S+) wasn't used to adjust the models(\. Its result's 90% range includes zero)?$"),
     Piece(None, _set_aside)),
]

# The knowledge entries' pieces (their titles, lower-cased) by id.
ENTRY_CLIENT: dict[str, Piece] = {
    "stuck-chain-or-competing-modes": Piece("the fit gave two different answers",
                                            "the model's fit split between two different answers", SETUP),
    "priors-imply-absurd-media-share": Piece(
        "the model's setup needs review", "the model's starting assumptions would put media at most of revenue",
        SETUP),
    "baseline-speed-differs-across-engines": Piece(
        "the models' baselines differ", "the models' baselines move at different speeds, so they split the "
        "credit differently", SETUP),
    "benchmark-prior-pins-carryover": Piece(
        "the model's setup needs review", "a starting assumption about how long its effect lasts holds the "
        "estimate at its limit", SETUP),
    "baseline-level-tradeoff": Piece(
        "the model's setup needs review", "the model's national baseline and its regions trade a constant "
        "level, so its estimate isn't settled", SETUP),
    "indicator-controls-become-region-intercepts": Piece(
        "the model's setup needs review", "one-region markers in the data act as extra baselines in the model",
        SETUP),
    "raw-controls-act-as-a-second-intercept": Piece(
        "the model's setup needs review", "a control in raw units acts as a second baseline in the model", SETUP),
    "collinear-channels-swap-a-brand-effect": Piece(
        "it moves with other media", "channels bought together trade a slow brand effect between them", PROXY),
    "control-is-a-mediator": Piece(
        "a control may carry part of its effect", "a control in the models may sit between media and sales, "
        "taking part of the media's effect", PROXY),
    "demand-following-channel-over-credited": Piece(
        "its spend follows demand", "its spend follows demand, so it may be over-credited", PROXY),
    grades.FLIGHTED: Piece("in high-sales weeks", "its flights fall in high-sales weeks",
                           "run flights in off-peak weeks" + TEST_SUFFIX),
    "vif-passes-but-pairs-are-inseparable": Piece(
        "it moves with other media", "it airs alongside other channels too closely for their effects to be "
        "separated", VARY),
    "low-osa-weeks-flagged-as-anomalies": Piece(
        "stock-out weeks look unusual", "weeks when stock ran out look like unusual weeks to the checks", VARY),
    "posterior-wider-than-prior": Piece(
        "the data add little", "the models' range is wider than their starting range", VARY),
    "calibration-must-target-the-experiment": Piece(
        "the test was aimed at the wrong figure", "the test was compared with the channel's full switch-off "
        "return, not with what the test itself measured", "compare the test with each model's prediction of it"),
    "experiment-readout-confounded": Piece(
        "the test may have measured more", lambda ctx: f"it may have measured more than {ctx.low}'s own effect",
        CHECK_TEST, minor=True, follow=True,
        alone=lambda ctx: f"a test on {ctx.low} may have measured more than {ctx.low}'s own effect"),
    "go-dark-partial-capture": Piece(
        "the test caught only part of the effect", "a short pause catches only part of a channel whose effect "
        "lasts", "measure through a cool-down after the test"),
    "prior-cant-override-confounded-evidence": Piece(
        "the test couldn't move the estimate", "the test result couldn't outweigh the models' other evidence",
        CHECK_TEST),
    "converged-but-wrong": Piece(
        "a test shows the model is off", "the model passed its checks, but a test shows it's off",
        "adjust the models to the test before using this figure"),
    "placebo-draw-dependent": Piece(
        "the test's error depends on the weeks chosen", "the test's error depends on which past weeks were "
        "used to measure it", CHECK_TEST),
}
NOTHING_FOUND = Piece("nothing found against it", "nothing was found against it")


def _entry_titles() -> dict[str, str]:
    return {e["title"][:1].lower() + e["title"][1:]: e["id"] for e in knowledge.entries()}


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


def _cap(s: str) -> str:
    return s[:1].upper() + s[1:]


def _end(s: str) -> str:
    return s if s.endswith(".") else s + "."


def merge_actions(actions: Sequence[str]) -> str:
    """One action from several: "A, or run a test" and "B, or run a test"
    become "A and B, or run a test"; repeats are said once."""
    acts = list(dict.fromkeys(a for a in actions if a))
    if not acts:
        return ""
    tail = any(a.endswith(TEST_SUFFIX) for a in acts)
    core = [a[:-len(TEST_SUFFIX)] if a.endswith(TEST_SUFFIX) else a for a in acts]
    return ", and ".join(core) + (TEST_SUFFIX if tail else "")


def buying_line(grade: str, limit: float, limits_from: str = "default", *, test_confirmed: bool = False,
                next_action: str | None = None) -> str:
    """The buying action for a grade (approved 2026-12-21), with its limit
    and where the limit came from."""
    pct = f"{fmt.index(limit, 0) if float(limit).is_integer() else limit}%"
    src = "(default)" if limits_from == "default" else "(your limit)"
    if grade == "A":
        return f"Move up to {pct} per quarter {src}, in the direction the models agree on."
    if grade == "B":
        more = next_action if test_confirmed and next_action else "run a test"
        return f"Move up to {pct} per quarter {src}, in steps, or {more} to unlock more."
    if grade == "C":
        return f"Move spend at most {pct} per quarter {src} until the next step is done."
    return "Don't move spend on this figure: fix the model or the data first."


def answer_block(h: Mapping, models: Mapping[str, Mapping], *, channel: str, lab: str, low: str,
                 lows: Callable[[Sequence[str]], str], engine: Mapping[str, str],
                 limits_from: str = "default") -> dict | None:
    """The four rows, the grade, the buying line and the next steps of one
    channel's headline, in client words. None for a grades.json written
    before the four questions, or an ungraded channel."""
    qs = h.get("questions")
    if not qs or not h.get("roi_grade"):
        return None
    grade = h["roi_grade"]
    rows, fixes = [], {}
    for q in grades.QUESTIONS:
        a = qs[q]
        ms = [m for m in (a.get("models") or h.get("models") or []) if m in models]
        ctx = Ctx(low=low, lows=lows, engine=engine, models=ms,
                  entries={m: (models[m].get("channels") or {}).get(channel) or {} for m in ms},
                  model_info={m: models[m] for m in ms})
        pieces = parse_matched(q, a["reason"])
        shorts = [p.short for p, _ in pieces if p.short and not p.minor]
        if not shorts:
            shorts = [p.short for p, _ in pieces if p.short][:1]
        shorts = list(dict.fromkeys(shorts))
        aside = a["answer"] == grades.SET_ASIDE
        # "None" reads as a stray value on a slide: the report says "No test
        # yet"; grades.json and the dashboard keep "None" (decided 2026-12-21).
        word = REPORT_ANSWER_WORD.get(a["answer"], a["answer"])
        answer = word if aside or not shorts else f"{word}: {', '.join(shorts)}"
        clauses: list[str] = []
        if q == "data" and not any(p.short in ("it's rarely on air",) for p, _ in pieces):
            share = next((x for x in ctx.ident("on_air_share") if x is not None), None)
            if share is not None:
                clauses.append("on air every week" if share >= 1 else f"on air in {fmt.pct(share)} of weeks")
        for p, m in pieces:
            ctx.match = m
            found_ = p.alone if p.follow and not clauses and p.alone else p.found
            text = found_(ctx) if callable(found_) else found_
            if p.follow and clauses:
                clauses[-1] = clauses[-1] + ", and " + text
            else:
                clauses.append(text)
        # Several models can give the same piece (D's three "moves with"):
        # say it once, and the narrowing figures as one span.
        clauses = _merge_narrowing(list(dict.fromkeys(clauses)))
        found = _end(_cap("; ".join(clauses)))
        at_grade = a["letter"] == grade and a["letter"] != "A"
        if aside:
            acts, purposes = [SET_ASIDE_ACTION.format(low=low)], []
        else:
            acts = [p.action.format(low=low) for p, _ in pieces if p.action]
            purposes = [p.purpose for p, _ in pieces if p.action and p.purpose]
        action = merge_actions(acts)
        if at_grade and not action:
            raise InternalError(f"{channel}: the {q} answer holds the grade but has no client fix (report.answers)")
        fix = _end(_cap(action)) if at_grade else NOTHING
        if at_grade:
            fixes[q] = (action, list(dict.fromkeys(purposes)), a.get("fix"))
        rows.append({"q": q, "question": QUESTION_CLIENT[q], "answer": answer, "letter": a["letter"],
                     "found": found, "fix": fix})
    steps = next_steps(fixes, h.get("next_step"))
    test_ok = qs["test"]["letter"] == "A"
    start = fixes and steps[0][1].split(". It would")[0].rstrip(".")
    buying = buying_line(grade, (h.get("buying") or {}).get("limit_pct", grades.DEFAULT_BUYING_LIMITS[grade]),
                         limits_from, test_confirmed=test_ok, next_action=start or None)
    return {"grade": grade, "words": grades.GRADE_WORDS[grade], "rows": rows, "buying": buying,
            "steps": steps, "headline": f"{lab} is graded {grade}, {grades.GRADE_WORDS[grade]}: "
                                       "the four questions behind it."}


def _purpose(ps: Sequence[str]) -> str:
    return _join(list(ps))


def next_steps(fixes: Mapping[str, tuple], next_step: str | None) -> list[list[str]]:
    """"Next step:" when one action settles every answer at the grade,
    else "Start with:" (the answer grades.json's next_step names) and
    "Also needed:" (the others). Answers asking for the same action are
    one step, their purposes joined."""
    if not fixes:
        return []
    groups: dict[str, list[str]] = {}
    first = next((q for q, f in fixes.items() if f[2] == next_step), next(iter(fixes)))
    order = [first] + [q for q in fixes if q != first]
    for q in order:
        action, purposes, _ = fixes[q]
        groups.setdefault(action, [])
        groups[action] += [p for p in purposes if p not in groups[action]]
    items = list(groups.items())
    a0, p0 = items[0]
    lead = a0 + (f". It would {_purpose(p0)}" if p0 else "")
    if len(items) == 1:
        return [["Next step:", _end(lead)]]
    rest = "; ".join(a + (f", to {_purpose(p)}" if p else "") for a, p in items[1:])
    return [["Start with:", _end(lead)], ["Also needed:", _end(rest)]]
