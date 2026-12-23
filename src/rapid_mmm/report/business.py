"""The business section: slides 1-15 of the reference (13, the scenario
overview, arrives with the scenario engine in stage 1b).

Each builder turns the inputs into one ``Slide``. Headlines come from named
rules (``headline_rule``) applied to the numbers and grades; nothing about a
particular business is written here. Wording strength follows the grade
(``rules``), profit always names its margin, and only models that pass the
shared health standard are in ``Inputs.models``.
"""

from __future__ import annotations

import math
from statistics import median

from ..compare import agreement_clause, agreement_tag, named_verdict
from ..grades import (CLIENT_WORDS, ROUTE_FLIGHTS, ROUTE_RETEST, ROUTE_TEST, ROUTE_VARIATION, client_words,
                      fix_routes, identifiability_reason)
from . import fmt, rules
from .answers import STANDING_LINE
from .data import ENGINE_COLOUR, ENGINE_LABEL, Inputs
from .model import Slide

CORR_FLAG = 0.8      # weekly spend correlation above which channels "move together"
REGION_SPREAD = 0.03  # regional media shares further apart than this are worth a finding

# Plain sub-sentences for why a grade is held down (grades' set_by reasons),
# in the report's one client wording (grades.CLIENT_WORDS).
WHY = {r: CLIENT_WORDS[r] for r in ("agreement", "identifiability", "a shared blind spot", "experiment")}
# Knowledge-base entries, in words for a client.
KB_WHY = {
    "flighted-channels-run-in-high-weeks": "It runs in high-sales weeks, so part of its credit may belong to the season.",
    "vif-passes-but-pairs-are-inseparable": "It airs alongside other channels, so part of its credit is shared.",
}


def shown_lift(rec: dict, currency: str | None = None) -> dict | None:
    """A test's lift as the report shows it: the percentage when the record
    has one, else the lift itself in money. A record the analysis tool
    writes has no percentage (``analysis.build_record``), so its slides
    showed no lift, and the region page raised KeyError (v0.12 audit,
    item 39). A factorial's lift is its ``interaction``. None without an
    estimate."""
    lift = rec.get("lift") or rec.get("interaction") or {}
    p = lift.get("pct") or {}
    if p.get("estimate") is not None:
        est, ci, unit = p["estimate"], p.get("ci"), "pct"
        text = fmt.signed_pct_points
        size = f"{fmt.index(abs(est), 1)}%"
    elif lift.get("estimate") is not None:
        est, ci, unit = lift["estimate"], lift.get("ci"), "money"
        cur = f" {currency}" if currency else ""

        def text(v):
            s = fmt.compact(v)
            return (s if s.startswith(fmt.MINUS) else f"+{s}") + cur
        size = fmt.compact(abs(est)) + cur
    else:
        return None
    ci = list(ci) if ci and len(ci) == 2 and None not in ci else None
    level = lift.get("ci_level") or 0.9
    return {"estimate": est, "ci": ci, "unit": unit, "text": text(est), "size": size,
            "range": f"{fmt.half_up(level * 100):.0f}% range {text(ci[0])} to {text(ci[1])}" if ci else "",
            "excludes_zero": bool(ci) and (ci[1] < 0 or ci[0] > 0)}


# ------------------------------------------------------------------ facts

def low_label(lab: str) -> str:
    """A channel label mid-sentence (``Facts.low``; the dashboard's evidence
    view uses it too)."""
    words = lab.split()
    if not words or words[0].isupper() or any(w[:1].isupper() for w in words[1:]):
        return lab
    return lab[:1].lower() + lab[1:]


class Facts:
    """Numbers several slides share, computed once."""

    def __init__(self, inp: Inputs):
        self.inp = inp
        self.models = list(inp.models.values())
        self.n = len(self.models)
        self.be = rules.breakeven(inp.margin)
        self.channels = inp.channels()
        first = self.models[0]
        self.spend = {c: first.channels[c].spend for c in self.channels}
        self.total_spend = sum(self.spend.values())
        self.share = {c: self.spend[c] / self.total_spend for c in self.channels}
        self.revenue = first.results.total_outcome
        self.roi_mid = {c: median(inp.per_model(c, "roi")) for c in self.channels}
        self.roi_lo = {c: min(inp.per_model(c, "roi")) for c in self.channels}
        self.roi_hi = {c: max(inp.per_model(c, "roi")) for c in self.channels}
        self.mroi = {c: inp.per_model(c, "mroi") for c in self.channels}
        # v0.12: a channel without a grade carries rules.NOT_GRADED, never a
        # letter (it was worded, and sometimes chipped, as a C).
        self.graded = bool(inp.grades)
        self.grade = {c: inp.grade(c) or rules.NOT_GRADED for c in self.channels}
        self.any_ungraded = any(g == rules.NOT_GRADED for g in self.grade.values())
        self.weeks = first.results.period_weeks
        self.years = round(self.weeks / 52) if self.weeks else None

    def lab(self, c):
        return self.inp.label(c)

    def labs(self, cs):
        return [self.lab(c) for c in cs]

    def low(self, c):
        """The label mid-sentence: "Streaming video" -> "streaming video";
        names with capitals after the first word (Performance Max) or
        acronyms (TV, CRM) are kept."""
        return low_label(self.lab(c))

    def lows(self, cs, cap=False, most=None):
        """A list of labels mid-sentence (``cap``: starting one). With
        ``most``, longer lists become "N channels, including a and b"."""
        if most and len(cs) > most:
            s = f"{fmt.count_word(len(cs))} channels, including {self.low(cs[0])} and {self.low(cs[1])},"
        else:
            s = rules.join([self.low(c) for c in cs])
        return s[:1].upper() + s[1:] if cap else s

    def strongest(self):
        return max(self.channels, key=lambda c: self.roi_mid[c])

    def largest(self):
        return max(self.channels, key=lambda c: self.spend[c])

    def above_be_everywhere(self):
        return [c for c in self.channels if self.roi_lo[c] > self.be]

    def below_be_everywhere(self):
        return [c for c in self.channels if self.roi_hi[c] < self.be]

    def below_revenue_in_most(self):
        return [c for c in self.channels
                if sum(v < 1 for v in self.inp.per_model(c, "roi")) * 2 > self.n]

    def ab(self):
        return [c for c in self.channels if self.grade[c] in ("A", "B")]

    def add_to(self):
        """A or B channels whose next dollar pays back in profit: every model
        has a marginal ROI and each is above breakeven. Average ROI above
        breakeven isn't enough: business F's TV earns 2.64-2.68 per $1 on
        average against 2.50, but its next dollar returns 2.07-2.10."""
        return [c for c in self.ab() if c in self.above_be_everywhere()
                and len(m := self.inp.per_model(c, "mroi")) == self.n and min(m) > self.be]

    def margin_holds(self):
        """A or B channels above breakeven on average in every model whose
        next dollar returns less than breakeven in at least one model (every
        model giving one): held, not added to."""
        return [c for c in self.ab() if c in self.above_be_everywhere()
                and len(m := self.inp.per_model(c, "mroi")) == self.n and min(m) < self.be]

    def margin_unclear(self):
        """The rest of those above breakeven on average: a model gives no
        next-dollar return, or one sits exactly at breakeven. Held, with that
        reason, never "returns less than breakeven", which no model showed."""
        return [c for c in self.ab() if c in self.above_be_everywhere()
                and c not in self.add_to() and c not in self.margin_holds()]

    def action(self, c) -> str:
        return (self.inp.headline(c).get("raise_grade") or {}).get("action") or ""

    def routes(self, c) -> set[str]:
        """The kinds of step it takes to raise the channel's grade (its
        raise_grade: the step to start with and the others), as grades names
        them, so the plan below never matches words of its own."""
        r = self.inp.headline(c).get("raise_grade") or {}
        return fix_routes([r.get("action"), *(r.get("also_needed") or [])], c)

    def needs_test(self, c) -> bool:
        return ROUTE_TEST in self.routes(c)

    def need_variation(self):
        """Channels whose route up is spend variation, with no test needed anyway."""
        return [c for c in self.channels if ROUTE_VARIATION in self.routes(c) and not self.needs_test(c)]

    def off_peak(self):
        """Channels whose route up is flights in off-peak weeks, with no test needed anyway."""
        return [c for c in self.channels if ROUTE_FLIGHTS in self.routes(c) and not self.needs_test(c)]

    def tests_by_spend(self):
        """Channels a test is needed for, in the grades' raise ranking (by spend)."""
        return [r["channel"] for r in (self.inp.grades or {}).get("raise_ranking") or []
                if r["channel"] in self.channels and self.needs_test(r["channel"])]

    def next_test(self):
        """First channel in the grades' raise ranking (by spend) that a test is needed for."""
        return next(iter(self.tests_by_spend()), None)

    def reasons(self, c) -> list[str]:
        sb = self.inp.headline(c).get("set_by") or {}
        seen = []
        for rs in sb.values():
            for r in rs:
                if r not in seen:
                    seen.append(r)
        return seen

    def channel_grades(self, c, reason: str | None = None) -> dict:
        """The channel's entry in grades.json for a model that sets its
        headline (one whose set_by has ``reason``, when given), else for
        any graded model; {} without grades."""
        models = (self.inp.grades or {}).get("models") or {}
        sb = self.inp.headline(c).get("set_by") or {}
        order = [m for m, rs in sb.items() if reason is None or reason in rs] + list(models)
        for m in order:
            entry = ((models.get(m) or {}).get("channels") or {}).get(c)
            if entry:
                return entry
        return {}

    def reason_words(self, c, r: str) -> str:
        """The client sentence for a grade reason. Identifiability is worded
        by the part that set it: the spend, or a prior part that is weak or
        wasn't assessed (v0.12 audit, item 37)."""
        if r == "identifiability":
            comp = (self.channel_grades(c, r).get("components") or {}).get("identifiability")
            r = identifiability_reason(comp)
        return client_words(r)

    def why(self, c) -> str:
        """One plain sentence on what holds the channel's grade down."""
        for r in self.reasons(c):
            if r == "identifiability":
                return self.reason_words(c, r)
            if r == "kb":
                for m in (self.inp.grades or {}).get("models", {}).values():
                    kb = ((m.get("channels") or {}).get(c, {}).get("components") or {}).get("kb")
                    for e in ((kb or {}).get("value") or {}).get("entries") or []:
                        if e.get("id") in KB_WHY:
                            return KB_WHY[e["id"]]
                continue
            if r in WHY:
                return WHY[r]
        return ""

    def total_roi(self):
        return [m.roi for m in self.models]

    def total_share(self):
        return [m.incremental / m.results.total_outcome for m in self.models]

    def point_only(self) -> list:
        """Models that give a single estimate of total ROI and no 90% range."""
        return [m for m in self.models if not m.roi_ci]

    def all_above(self, x: float) -> bool:
        """Every model's 90% range for total ROI is above x. A model without a
        range never confirms this (its estimate isn't a range), but its
        estimate below x contradicts it; with no range at all, nothing is
        confirmed."""
        ranged = [m for m in self.models if m.roi_ci]
        return bool(ranged) and all(m.roi_ci[0] > x for m in ranged) \
            and all(m.roi > x for m in self.point_only())

    def all_below(self, x: float) -> bool:
        """Every model's 90% range for total ROI is below x (as all_above)."""
        ranged = [m for m in self.models if m.roi_ci]
        return bool(ranged) and all(m.roi_ci[1] < x for m in ranged) \
            and all(m.roi < x for m in self.point_only())

    def profit_verdict(self):
        """'pays back' / 'below breakeven' / 'around breakeven', from the
        models' 90% ranges for total ROI against profit breakeven."""
        if self.all_above(self.be):
            return "pays back"
        if self.all_below(self.be):
            return "below breakeven"
        return "around breakeven"

    def robyn_note(self) -> list[str]:
        """Robyn's draws are its spread across candidate models, not a 90%
        range (learnings: engines), so a slide that labels its range one says so."""
        if any(m.engine == "robyn" for m in self.models):
            return ["For Robyn, the range shows how much its candidate models differ, not statistical "
                    "uncertainty."]
        return []

    def point_only_note(self) -> list[str]:
        """The footnote naming models whose figures have no range, for slides
        whose claims rest on the models' 90% ranges."""
        pts = [ENGINE_LABEL.get(m.engine, m.engine) for m in self.point_only()]
        if not pts:
            return []
        one = len(pts) == 1
        return [f"{rules.join(pts)} {'gives' if one else 'give'} a single estimate, not a 90% range, "
                f"so {'it' if one else 'they'} can count against a conclusion but can't support one."]

    def grade_test_ids(self) -> set:
        """Ids of the registered tests the grades use as evidence."""
        used = set()
        for m in ((self.inp.grades or {}).get("models") or {}).values():
            for ch in (m.get("channels") or {}).values():
                e = (ch.get("components") or {}).get("experiment") or {}
                for r in ((e.get("value") or {}).get("records") or []):
                    used.add(r["id"])
        return used

    def test_record(self):
        """The registered test the grades use as evidence, else the latest
        one. Only one-channel tests: a factorial (``channels``, no
        ``channel``) has no single channel for the slide to name."""
        one = [r for r in self.inp.experiments if r.get("channel")]
        used = self.grade_test_ids()
        recs = [r for r in one if r["id"] in used]
        if not recs:
            recs = sorted(one, key=lambda r: r.get("end_date", ""))[-1:]
        return recs[0] if recs else None

    def set_aside(self):
        """Registered tests the grades name as excluded from calibration."""
        out = []
        for m in ((self.inp.grades or {}).get("models") or {}).values():
            for ch in (m.get("channels") or {}).values():
                reason = ((ch.get("components") or {}).get("experiment") or {}).get("reason") or ""
                if "excluded from calibration:" in reason:
                    for x in reason.split("excluded from calibration:")[1].strip(" )").split(","):
                        if x.strip() and x.strip() not in out:
                            out.append(x.strip())
        return out

    def test_flag(self, rec):
        """'readout flagged for review' from the grades, if they say so."""
        for m in ((self.inp.grades or {}).get("models") or {}).values():
            e = (((m.get("channels") or {}).get(rec["channel"]) or {}).get("components") or {}).get("experiment") or {}
            for r in ((e.get("value") or {}).get("records") or []):
                if r["id"] == rec["id"] and r.get("readout_check") in ("warn", "fail"):
                    return r["readout_check"]
        return None


def _footer(inp: Inputs) -> list[str]:
    run = inp.run
    return [f"{run['client']} · Marketing mix results · {run['period_label']}",
            run.get("footer_note") or "Rapid MMM"]


# ------------------------------------------------------------------ slides

def cover(f: Facts) -> Slide:
    inp = f.inp
    wl = inp.run.get("white_label") or {}
    line1 = "Media drives revenue." if f.all_above(1) else "Media's return isn't settled yet."
    line2 = [["Now find out ", False], ["which", True], [" media.", False]] if not f.ab() \
        else [["Here is ", False], ["where", True], [" to put it.", False]]
    geos = max((len(m.regions) for m in f.models), default=0)
    meta = [f"Period {inp.run['period_label']}"]
    if f.weeks:
        meta.append(f"{f.weeks} weeks")
    if geos:
        meta.append(f"{geos} regions")
    meta += [f"{len(f.channels)} channels"] + ([inp.currency] if inp.currency else [])
    return Slide(
        "cover", "business", "COVER", f"{line1} {''.join(t for t, _ in line2)}", "cover.payback_and_grades",
        data={"agency": wl.get("agency") or "", "client": wl.get("client") or inp.run["client"],
              "eyebrow": f"MARKETING MIX RESULTS · {inp.run.get('period_short', inp.run['period_label'])}",
              "title": [[[line1, False]], line2],
              "subtitle": (f"{fmt.count_word(f.n).capitalize()} independent model{'s' if f.n != 1 else ''}, "
                           "one evidence grade per channel, and the tests that turn unclear "
                           "answers into decisions." if f.graded else
                           f"{fmt.count_word(f.n).capitalize()} independent model{'s' if f.n != 1 else ''} "
                           "and the tests that turn unclear answers into decisions. The channels "
                           "aren't graded yet."),
              "meta": " · ".join(meta)},
        dark=True)


AGENDA = [("01", "The answer", "What media returned, and how sure we are"),
          ("02", "Your questions", "What we can and can't answer yet"),
          ("03", "Top 10 findings", "The story in ten lines"),
          ("04", "Context", "Market, price, availability and spend"),
          ("05", "Channels", "Returns, investment map, model cross-check, saturation"),
          ("06", "Experiments & roadmap", "What we tested, what to test next"),
          ("A", "Appendix", "Regions, channel deep dives, effectiveness, data checks, model health, method")]


def agenda(f: Facts) -> Slide:
    return Slide("agenda", "business", "AGENDA", "What's inside", "agenda.fixed",
                 data={"items": [list(a) for a in AGENDA]})


def _finding_strongest(f: Facts):
    c = f.strongest()
    g = f.grade[c]
    rng = fmt.ratio_range(f.roi_lo[c], f.roi_hi[c], 1)
    head = rules.say(g, f"{f.lab(c)} is the strongest signal: {rng} per $1 in every model.",
                     f"{f.lab(c)} is probably the strongest channel: {rng} per $1 in every model.")
    if g == "D":
        head = f"{f.lab(c)} looks strongest: {rng} per $1 in every model, but it is {rules.graded(g)}."
    rec = f.test_record()
    sub = f.why(c)
    if rec and rec["channel"] == c:
        p = shown_lift(rec, f.inp.currency)
        if p and p["excludes_zero"]:
            sub = (f"A test showed it drives sales ({p['text']} revenue when it "
                   f"went dark in {f.inp.region_label(rec['geos']['treatment'][0])}), but not yet how much.") \
                if rec["design_type"] == "go_dark" else f"A test showed it drives sales, but not yet how much."
    return c, head, sub


def _finding_above(f: Facts, skip):
    cs = [c for c in f.above_be_everywhere() if c not in skip]
    if not cs:
        return None
    lo = min(f.roi_lo[c] for c in cs)
    hi = max(f.roi_hi[c] for c in cs)
    clause = rules.grade_clause([(f.lab(c), f.grade[c]) for c in cs], ("clears", "clear"),
                                f"profit breakeven in {fmt.all_count(f.n, 'model')}")
    head = f"{clause[0].upper()}{clause[1:]} ({fmt.ratio_range(lo, hi, 1)} per $1)."
    g = max(f.grade[c] for c in cs)          # NOT_GRADED sorts after D: never an invented C (v0.12)
    return cs, g, head, f.why(cs[0])


def _finding_largest(f: Facts):
    c = f.largest()
    g = f.grade[c]
    hi = f.roi_hi[c]
    if hi < f.be:
        where = "below profit breakeven in every model"
    elif f.roi_lo[c] > f.be:
        where = "above profit breakeven in every model"
    else:
        where = "on both sides of profit breakeven, depending on the model"
    verb = "probably returns" if g == "C" else "returns"
    head = (f"{f.lab(c)}, your biggest budget ({fmt.pct(f.share[c])}), {verb} "
            f"{fmt.ratio_range(f.roi_lo[c], hi)} per $1, {where}"
            + (f", but it is {rules.graded(g)}." if g == "D" else " (not graded)." if g == rules.NOT_GRADED
               else "."))
    sub = ("First in line for a test before it is trimmed." if c == f.next_test() and hi < f.be
           else "First in line for a test." if c == f.next_test() else f.why(c))
    return c, g, head, sub


def _finding_unreadable(f: Facts):
    cs = [c for c in f.need_variation() if f.grade[c] == "D"]
    if not cs:
        return None
    head = f"{f.lows(cs, cap=True)} can't be read yet."
    sub = (f"Their budgets moved too little over {fmt.count_word(f.years)} years to separate; "
           "planned variation fixes that.") if f.years else \
        "Their budgets moved too little to separate; planned variation fixes that."
    return cs, head, sub


def executive(f: Facts) -> Slide:
    inp = f.inp
    lo_r, hi_r = min(f.total_roi()), max(f.total_roi())
    about = fmt.about_per_dollar(lo_r, hi_r)
    if f.ab():
        tail = f"{f.lows(f.ab(), cap=True)} {'is' if len(f.ab()) == 1 else 'are'} graded high enough to act on."
    elif not f.graded:
        tail = "The channels aren't graded yet, so don't move budget between them."
    else:
        tail = "Don't move budget between channels yet; test first."
    headline = f"Media earned {about} for every $1 spent. {tail}"
    inc = [m.incremental for m in f.models]
    verdict = f.profit_verdict()
    kpis = [
        {"label": "Revenue driven by media", "value": fmt.money_range(min(inc), max(inc)),
         "sub": f"{fmt.pct_range(min(f.total_share()), max(f.total_share()))} of all revenue", "warn": False},
        {"label": "Revenue per $1 of media", "value": fmt.ratio_range(lo_r, hi_r),
         "sub": f"across {fmt.count_word(f.n)} models", "warn": False},
        {"label": "Media spend", "value": fmt.compact(f.total_spend),
         "sub": f"{len(f.channels)} channels" + (f", {fmt.count_word(f.years)} years" if f.years else ""),
         "warn": False},
        {"label": f"At a {fmt.pct(inp.margin)} margin",
         "value": {"pays back": "pays back", "below breakeven": "below breakeven",
                   "around breakeven": "≈ breakeven"}[verdict],
         "sub": f"profit breakeven is {fmt.ratio(f.be)} per $1", "warn": verdict != "pays back"},
    ]
    findings = []
    c, head, sub = _finding_strongest(f)
    findings.append({"grade": f.grade[c], "head": head, "sub": sub})
    used = {c}
    x = _finding_above(f, used)
    if x:
        cs, g, head, sub = x
        findings.append({"grade": g, "head": head, "sub": sub})
        used |= set(cs)
    c, g, head, sub = _finding_largest(f)
    if c not in used:
        findings.append({"grade": g, "head": head, "sub": sub})
        used.add(c)
    x = _finding_unreadable(f)
    if x:
        cs, head, sub = x
        findings.append({"grade": "D", "head": head, "sub": sub})
    # The decision box.
    steps = []
    nt = f.next_test()
    if nt:
        steps.append(f"Test {f.low(nt)} in matched regions.")
    nv = f.need_variation()
    if nv:
        steps.append(f"Vary {f.lows(nv)} budgets in planned bursts.")
    # Name only what exists: a business with no test to run (business A) is
    # never told to wait for one.
    if nt:
        steps.append("Re-run the models once the test reads out.")
    elif nv:
        steps.append("Re-run the models once the bursts have run.")
    else:
        steps.append("Re-run the models when the next quarter's data is in.")
    if f.ab():
        # Name the channels left over, or say nothing when every channel is
        # graded A or B (v0.12.2: "test the rest" stood with no rest). They
        # are held, not all tested: some need spend variation, some no grade
        # yet; the steps below say which.
        rest = [c for c in f.channels if c not in f.ab()]
        # Which way (v0.12.2: "Act on" named channels below breakeven beside
        # those above): add where the next dollar clears profit breakeven in
        # every model, cut where the average return is below it in every
        # model (then the next dollar is too), and hold the rest: above on
        # average but not at the margin, or on both sides of breakeven.
        add, margin, unclear = f.add_to(), f.margin_holds(), f.margin_unclear()
        cut = [c for c in f.ab() if c in f.below_be_everywhere()]
        mid = [c for c in f.ab() if c not in add + cut + margin + unclear]
        m1, u1, one = len(margin) == 1, len(unclear) == 1, len(mid) == 1
        moves = ([f"add to {f.lows(add)}"] if add else []) + ([f"cut {f.lows(cut)}"] if cut else []) \
            + ([f"hold {f.lows(margin)} ({'it pays' if m1 else 'they pay'} back on average, but "
                f"{'its' if m1 else 'their'} next dollar returns less than breakeven)"] if margin else []) \
            + ([f"hold {f.lows(unclear)} ({'it pays' if u1 else 'they pay'} back on average, but not "
                f"every model shows {'its' if u1 else 'their'} next dollar clearing breakeven)"]
               if unclear else []) \
            + ([f"hold {f.lows(mid)} ({'its' if one else 'their'} models put {'it' if one else 'them'} "
                "on both sides of profit breakeven)"] if mid else []) \
            + ([f"hold {f.lows(rest, most=3)} until the evidence is in"] if rest else [])
        value = "; ".join(moves) + "."
        decision = {"value": value[:1].upper() + value[1:],
                    "note": f"Only channels graded A or B carry budget moves: add where every model's next "
                            f"dollar returns more than profit breakeven ({fmt.ratio(f.be)} per $1), cut where "
                            "every model's average return is below it."}
    elif not f.graded:
        decision = {"value": "Hold the channel split this quarter.",
                    "note": "The channels aren't graded yet, so no budget move has evidence behind it."}
    else:
        decision = {"value": "Hold the channel split this quarter.",
                    "note": "Moving budget now would rest on numbers no model can yet stand behind."}
    decision["steps"] = steps
    return Slide("exec", "business", "EXECUTIVE SUMMARY", headline, "exec.roi_range_and_grades",
                 data={"kpis": kpis, "findings": findings, "decision": decision},
                 footnotes=[f"Return per $1 is revenue. Profit {rules.margin_label(inp.margin)} "
                            "(a setting to confirm)."] + ([STANDING_LINE] if f.graded else []))


def questions(f: Facts) -> Slide:
    inp = f.inp
    be = fmt.ratio(f.be)
    qs = []
    # 1. Is media driving revenue?
    lo_r, hi_r = min(f.total_roi()), max(f.total_roi())
    if f.all_above(0):
        qs.append({"q": "Is media driving revenue?", "a": "Yes",
                   "text": f"Every model puts it at {fmt.ratio_range(lo_r, hi_r)} per $1, and no model's "
                           "90% range reaches zero.", "path": None})
    else:
        no_range = len(f.point_only()) == f.n
        qs.append({"q": "Is media driving revenue?", "a": "Not yet",
                   "text": ("No model gives a 90% range, so this can't be confirmed yet." if no_range else
                            "At least one model's 90% range reaches zero."
                            if any(m.roi_ci and m.roi_ci[0] <= 0 for m in f.models) else
                            "At least one model puts media's effect at zero or below."),
                   "path": "A test on the largest channel shows whether media moves sales."})
    # 2. Does media pay back in profit?
    v = f.profit_verdict()
    above = sum(m.roi > f.be for m in f.models)
    q2 = f"Does media pay back in profit {rules.margin_label(inp.margin)}?"
    if v == "pays back":
        qs.append({"q": q2, "a": "Yes", "text": f"Breakeven is {be}. Every model's 90% range is above it.",
                   "path": None})
    elif v == "below breakeven":
        qs.append({"q": q2, "a": "Not yet", "text": f"Breakeven is {be}. Every model's 90% range is below it.",
                   "path": "Shift budget toward channels above breakeven once they are graded B or better."})
    else:
        def n_(k):
            return fmt.count_word(k).capitalize() if k else "No"
        below = f.n - above
        qs.append({"q": q2, "a": "Partly",
                   "text": f"Breakeven is {be}. {n_(above)} model{'s' if above != 1 else ''} "
                           f"{'sit' if above != 1 else 'sits'} above it, {fmt.count_word(below)} below.",
                   "path": "Confirm the margin, then one channel test narrows the range."})
    # 3. More budget?
    strong = [c for c in f.above_be_everywhere()] or [f.strongest()]
    good = f.add_to()            # the decision's "add to" (next dollar above breakeven)
    margin, unclear = f.margin_holds(), f.margin_unclear()
    nt, nv = f.next_test(), f.need_variation()
    route = []
    if nt:
        route.append(f"{rules.a_or_an(f.low(nt))} {f.low(nt)} test")
    if nv:
        route.append(f"planned spend variation on {f.lows(nv)}")
    path_b = f"Next steps to a B: {rules.join(route)}." if route else None
    m1 = len(margin) == 1
    u1 = len(unclear) == 1
    held = (f" {f.lows(margin, cap=True)} {'pays' if m1 else 'pay'} back on average, but "
            f"{'its' if m1 else 'their'} next dollar returns less than breakeven." if margin else "") \
        + (f" {f.lows(unclear, cap=True)} {'pays' if u1 else 'pay'} back on average, but not every model "
           f"shows {'its' if u1 else 'their'} next dollar clearing breakeven." if unclear else "")
    if good:
        qs.append({"q": "Which channels deserve more budget?", "a": "Yes",
                   "text": f"{f.lows(good, cap=True)}: the next dollar returns more than profit breakeven in "
                           f"every model, graded {rules.join(sorted({f.grade[c] for c in good}))}." + held,
                   "path": None})
    elif margin or unclear:
        qs.append({"q": "Which channels deserve more budget?", "a": "Not yet",
                   "text": held.strip(), "path": "Hold their spend; the budget scenarios show where a dollar "
                                                 "moved earns more."})
    elif not f.graded:
        qs.append({"q": "Which channels deserve more budget?", "a": "Not yet",
                   "text": f"{f.lows(strong, cap=True)} look{'s' if len(strong) == 1 else ''} strongest, "
                           "but the channels aren't graded yet.",
                   "path": "Grading the models shows which channels can carry a budget move."})
    else:
        qs.append({"q": "Which channels deserve more budget?", "a": "Not yet",
                   "text": f"{f.lows(strong, cap=True)} look{'s' if len(strong) == 1 else ''} strongest, "
                           "but no channel is graded A or B.", "path": path_b})
    # 4. Less budget?
    weak = f.below_be_everywhere()
    weak_ab = [c for c in weak if f.grade[c] in ("A", "B")]
    if weak_ab:
        qs.append({"q": "Which channels should get less?", "a": "Yes",
                   "text": f"{f.lows(weak_ab, cap=True)}: below profit breakeven in every model and "
                           "graded A or B.", "path": None})
    elif weak:
        letters = sorted({f.grade[c] for c in weak} - {rules.NOT_GRADED})
        said = ([f"graded {' or '.join(letters)}"] if letters else []) + \
            (["not graded"] if any(f.grade[c] == rules.NOT_GRADED for c in weak) else [])
        qs.append({"q": "Which channels should get less?", "a": "Not yet",
                   "text": f"{f.lows(weak, cap=True, most=3)} sit{'s' if len(weak) == 1 else ''} below profit "
                           f"breakeven in every model, {' or '.join(said)}.",
                   "path": ("Test before trimming: a low C can still turn out to be wrong." if letters
                            else "Test before cutting a channel: without a grade, its estimated return "
                                 "could be off in either direction.")})
    else:
        qs.append({"q": "Which channels should get less?", "a": "Not yet",
                   "text": "No channel is below profit breakeven in every model.",
                   "path": "Channel tests narrow the ranges enough to tell."})
    # 5. Test next?
    if nt:
        qs.append({"q": "What should we test next?", "a": "Yes",
                   "text": f"{f.lab(nt)}: {fmt.pct(f.share[nt])} of spend, graded {f.grade[nt]}, and a test is "
                           "the only way to raise its grade.", "path": None})
    elif not f.graded:
        qs.append({"q": "What should we test next?", "a": "Not yet",
                   "text": "The channels aren't graded yet, so no test is ranked.",
                   "path": "Grading the models ranks the tests."})
    else:
        qs.append({"q": "What should we test next?", "a": "Not yet",
                   "text": "No channel's grade is held down by something only a test can fix.",
                   "path": "Planned spend variation comes first."})
    yes = sum(q["a"] == "Yes" for q in qs)
    rest = len(qs) - yes
    if yes == len(qs):
        head = f"All {fmt.count_word(len(qs))} questions are answered now."
    else:
        head = (f"{fmt.count_word(yes).capitalize()} of {fmt.count_word(len(qs))} questions "
                f"{'is' if yes == 1 else 'are'} answered now; the other {fmt.count_word(rest)} "
                f"{'has' if rest == 1 else 'have'} a path to yes.")
    return Slide("questions", "business", "YOUR QUESTIONS", head, "questions.count_yes",
                 data={"questions": qs},
                 footnotes=["Yes / Partly / Not yet follow fixed rules on the models' 90% ranges and the "
                            "channel grades." if f.graded else
                            "Yes / Partly / Not yet follow fixed rules on the models' 90% ranges. This report "
                            "has no channel grades yet."] + f.robyn_note() + f.point_only_note())


def _correlated_group(f: Facts):
    """The largest group of channels whose national weekly spend moves
    together (pairwise correlation above CORR_FLAG)."""
    w, cfg = f.inp.weekly, f.inp.config
    if w is None or not cfg:
        return None
    cols = {ch: col for col, ch in cfg["channel_columns"].items() if ch in f.channels}
    nat = w.groupby(cfg["date_column"])[list(cols.values())].sum()
    corr = nat.corr()
    adj = {c: {d for d in cols if d != c and corr.loc[cols[c], cols[d]] > CORR_FLAG} for c in cols}
    best, seen = [], set()
    for c in f.channels:
        if c in seen or not adj.get(c):
            continue
        comp, stack = set(), [c]
        while stack:
            x = stack.pop()
            if x not in comp:
                comp.add(x)
                stack += list(adj[x] - comp)
        seen |= comp
        if len(comp) > len(best):
            best = [d for d in f.channels if d in comp]
    return best or None


def top10(f: Facts) -> Slide:
    inp = f.inp
    out = []
    lo_r, hi_r = min(f.total_roi()), max(f.total_roi())
    v = f.profit_verdict()
    out.append({"grade": None,
                "head": f"Media drove {fmt.pct_range(min(f.total_share()), max(f.total_share()))} of revenue, "
                        f"{fmt.ratio_range(lo_r, hi_r)} per $1 across {fmt.count_word(f.n)} models.",
                "sub": {"pays back": "Above", "below breakeven": "Below",
                        "around breakeven": "Around"}[v] + f" profit breakeven {rules.margin_label(inp.margin)}."})
    c, head, sub = _finding_strongest(f)
    out.append({"grade": f.grade[c], "head": head, "sub": sub})
    used = {c}
    x = _finding_above(f, used)
    if x:
        cs, g, head, sub = x
        out.append({"grade": g, "head": head, "sub": sub})
        used |= set(cs)
    c, g, head, _ = _finding_largest(f)
    if c not in used:
        m = f.mroi[c]
        sub = (f"The next dollar returns {fmt.ratio_range(min(m), max(m))} per $1, less than it costs."
               if m and max(m) < 1 else f"The next dollar returns {fmt.ratio_range(min(m), max(m))} per $1."
               if m else "")
        out.append({"grade": g, "head": head, "sub": sub})
        used.add(c)
    weak = [c for c in f.below_revenue_in_most() if c not in used]
    if weak:
        g = max(f.grade[c] for c in weak)       # never an invented C (v0.12)
        out.append({"grade": g,
                    "head": f"{f.lows(weak, cap=True)} return{'s' if len(weak) == 1 else ''} under $1 per $1 "
                            "in most models.",
                    "sub": "Candidates to trim, after a test."})
        used |= set(weak)
    x = _finding_unreadable(f)
    if x:
        cs, head, sub = x
        out.append({"grade": "D", "head": head, "sub": sub})
    spread = max(f.channels, key=lambda c: f.roi_hi[c] / max(f.roi_lo[c], 1e-9))
    if f.roi_hi[spread] > 3 * f.roi_lo[spread]:
        out.append({"grade": f.grade[spread],
                    "head": f"{f.lab(spread)} ranges from {fmt.ratio(f.roi_lo[spread], 1)} to "
                            f"{fmt.ratio(f.roi_hi[spread], 1)} per $1 depending on the model.",
                    "sub": "Don't act on any single number for it."})
    reg = [m for m in f.models if m.regions]
    if reg:
        m = reg[0]
        shares = {}
        for g_ in m.regions:
            r = m.results.for_geo(g_)
            shares[g_] = r._total(r._current_spend()) / r.total_outcome
        hi_g = max(shares, key=shares.get)
        lo_g = min(shares, key=shares.get)
        if shares[hi_g] - shares[lo_g] > REGION_SPREAD:
            head = (f"Media's share of revenue is highest in {inp.region_label(hi_g)} ({fmt.pct(shares[hi_g])}) "
                    f"and lowest in {inp.region_label(lo_g)} ({fmt.pct(shares[lo_g])}).")
            sub = "Regional splits are worth testing before national moves."
        else:
            head = (f"Media's share of revenue is similar in every region "
                    f"({fmt.pct_range(shares[lo_g], shares[hi_g])}).")
            sub = "National decisions lose little by ignoring regions."
        out.append({"grade": None, "head": head,
                    "sub": f"{sub} From the {ENGINE_LABEL.get(m.engine, m.engine)} model, the one with regions."})
    grp = _correlated_group(f)
    if grp and len(grp) >= 2:
        out.append({"grade": None,
                    "head": f"{f.lows(grp, cap=True)} move together "
                            f"(weekly spend correlation above {fmt.index(CORR_FLAG, 1)}).",
                    "sub": f"Flighting them apart is the cheapest way to sharpen all {fmt.count_word(len(grp))}."
                    if len(grp) > 2 else "Flighting them apart is the cheapest way to sharpen both."})
    if inp.experiments:
        n = len(inp.experiments)
        aside = f.set_aside()
        rec = f.test_record()
        used_n = n - len(aside)
        if f.graded:
            in_grades = rec is not None and rec["id"] in f.grade_test_ids()
            out.append({"grade": None,
                        "head": f"Of {fmt.count_word(n)} tests run, {fmt.count_word(used_n)} "
                                f"{'is' if used_n == 1 else 'are'} used as evidence; "
                                f"{fmt.count_word(len(aside))} {'was' if len(aside) == 1 else 'were'} set aside.",
                        "sub": (f"The {f.lab(rec['channel'])} test is the one the grades use; " if in_grades
                                else "")
                               + "the experiments register in the appendix says why the others were set aside."})
        else:
            out.append({"grade": None,
                        "head": f"Of {fmt.count_word(n)} tests run, {fmt.count_word(len(aside))} "
                                f"{'was' if len(aside) == 1 else 'were'} set aside; none is used as evidence "
                                "yet, because the channels aren't graded.",
                        "sub": "The experiments register in the appendix lists every test."})
    out = out[:10]
    # v0.12: a finding that isn't one channel's claim (grade None) is not
    # graded, shown as a "–" chip and explained. In a graded run a channel
    # finding can be "–" too (no model passes for it): its note is the
    # channel one, so neither chip is explained by the other's reason.
    aggregate = any(x["grade"] is None for x in out)
    ungraded_channel = any(x["grade"] == rules.NOT_GRADED for x in out)
    for i, x in enumerate(out, 1):
        x["n"] = f"{i:02d}"
        if x["grade"] is None:
            x["grade"] = rules.NOT_GRADED
    head = (f"{'Ten' if len(out) == 10 else fmt.count_word(len(out)).capitalize()} things the models say, "
            "each with how far to trust it.")
    notes = (([rules.NOT_GRADED_FINDING_NOTE] if aggregate else [])
             + ([rules.NOT_GRADED_NOTE] if ungraded_channel else [])) if f.graded else []
    return Slide("top10", "business", "TOP 10 FINDINGS", head, "top10.count", data={"findings": out},
                 footnotes=notes)


# ---- context

def _yname(y: str) -> str:
    """A year label mid-sentence: 2025, or "the 52 weeks to 22 Jun 2025"."""
    return y if y.isdigit() else "the " + y


def _yshort(y: str) -> str:
    """A year label for an axis or a column: 2025, or "To 23 Jun 2025"."""
    return y if y.isdigit() else "To " + y.split(" to ", 1)[1]


def _ynote(years: list[str]) -> list[str]:
    """The footnote that names 52-week years wherever they replace calendar years."""
    if all(y.isdigit() for y in years):
        return []
    return ["Years are 52-week periods counted back from the last week, so none is compared on part of "
            "itself: " + rules.join(years) + "."]


def _years(f: Facts):
    """Each row's year label and the labels in order. Calendar years when
    every year in the data has 52 weekly dates; otherwise 52-week years
    counted back from the last week ("52 weeks to 22 Jun 2026"), dropping
    the weeks left over at the start, so no year is compared on part of
    itself. The label says so wherever it stands in for a year."""
    w, cfg = f.inp.weekly, f.inp.config
    d = w[cfg["date_column"]]
    dates = sorted(d.unique())
    cal = d.dt.year
    if all(len(set(d[cal == y])) >= 52 for y in cal.unique()):
        lab = cal.astype(str)
        return w, cfg, lab, sorted(lab.unique())
    blocks = {}
    order = []
    for k in range(len(dates) // 52):
        chunk = dates[len(dates) - 52 * (k + 1): len(dates) - 52 * k]
        end = chunk[-1]
        name = f"52 weeks to {end.day} {end.strftime('%b')} {end.year}"
        order.insert(0, name)
        for x in chunk:
            blocks[x] = name
    lab = d.map(blocks)
    return w, cfg, lab, order


def context(f: Facts) -> Slide | None:
    inp = f.inp
    if inp.weekly is None or not inp.config:
        return None
    w, cfg, yr, years = _years(f)
    if len(years) < 2:
        return None
    ctx = inp.run.get("context_columns") or {}
    spend_cols = list(cfg["channel_columns"])
    by_year = w.groupby(yr)
    rev = by_year[cfg["target_column"]].sum()
    own = by_year[spend_cols].sum().sum(axis=1)
    panels = []

    def bars(title, s):
        vals = [float(s[y]) for y in years]
        chg = [vals[i] / vals[i - 1] - 1 for i in range(1, len(vals))]
        return {"type": "bars", "chart": "column", "title": title,
                "subtitle": [[fmt.change(c), "up" if c >= 0 else "down"] for c in chg],
                "x": [_yshort(y) for y in years], "values": vals,
                "labels": [fmt.compact(v) for v in vals]}

    panels.append(bars("Revenue", rev))
    panels.append(bars("Your media spend", own))
    comp_ratio = None
    if ctx.get("competitor_spend"):
        comp = by_year[ctx["competitor_spend"]].sum()
        panels.append(bars("Competitor media spend", comp))
        comp_ratio = float(comp.sum() / own.sum())
    wt = w[cfg["target_column"]]
    dcol = cfg["date_column"]

    def line(title, col, as_pct):
        s = (w[col] * wt).groupby(w[dcol]).sum() / wt.groupby(w[dcol]).sum()
        to_year = dict(zip(w[dcol], yr))
        yrs = s.index.map(lambda x: to_year.get(x)).to_numpy()
        first, last = float(s[yrs == years[0]].mean()), float(s[yrs == years[-1]].mean())
        lo, hi = float(s.min()), float(s.max())
        pad = (hi - lo) * 0.1 or abs(hi) * 0.05
        lo, hi = lo - pad, hi + pad
        f_ = (lambda v: fmt.pct(v)) if as_pct else (lambda v: fmt.index(v))
        ticks = [lo, (lo + hi) / 2, hi]
        return {"type": "line", "chart": "line", "title": title, "subtitle": [[f"from {f_(first)} to {f_(last)}", None]],
                "values": [float(v) for v in s.values], "ymin": lo, "ymax": hi,
                "yticks": [[t, f_(t)] for t in ticks],
                "x": [_yshort(y) for y in years],
                "xpos": [float(((yrs == y).nonzero()[0].mean()) / max(len(s) - 1, 1)) for y in years]}

    names = {"price": ("Average price index", False), "availability": ("On-shelf availability", True),
             "awareness": ("Brand awareness", None)}
    for key, (title, as_pct) in names.items():
        col = ctx.get(key)
        if col:
            if as_pct is None:  # awareness in percentage points
                p = line(title, col, False)
                p["yticks"] = [[t, f"{fmt.index(t, 0)}%"] for t, _ in p["yticks"]]
                s = p["subtitle"][0][0].replace("from ", "").split(" to ")
                p["subtitle"] = [[f"from {fmt.index(float(s[0]), 0)}% to {fmt.index(float(s[1]), 0)}%", None]]
                panels.append(p)
            else:
                panels.append(line(title, col, as_pct))
    growth = float(rev[years[-1]] / rev[years[0]] - 1)
    ctrls = set(cfg.get("control_columns") or [])
    accounted = [n for k, n in (("price", "price"), ("availability", "availability"),
                                ("competitor_spend", "competitor spend"))
                 if ctx.get(k) and ctx[k] in ctrls]
    moved = ("was flat" if fmt.pct(abs(growth)) == "0%" else
             f"{'grew' if growth >= 0 else 'fell'} {fmt.pct(abs(growth))}")
    head = (f"Revenue {moved} from {_yname(years[0])} to {_yname(years[-1])}"
            + (f" while competitors spent {fmt.times(comp_ratio)} your media budget"
               if comp_ratio and math.isfinite(comp_ratio) else "")      # no own spend: no ratio (v0.12)
            + (f"; the models account for {rules.join(accounted + ['seasonality'])} before crediting media."
               if accounted else "."))
    return Slide("context", "business", "MARKET & BUSINESS CONTEXT", head, "context.growth_and_controls",
                 data={"panels": panels},
                 footnotes=["Price, availability and awareness are revenue-weighted averages across regions."]
                 + _ynote(years))


ILLUSTRATIVE = ("ILLUSTRATIVE LAYOUT · values are examples, not this business · "
                "real values need the driver-contribution export")


def why_changed(f: Facts) -> Slide:
    """Slide 7. Until the stage 2 driver export passes its validation, the
    layout shows example values under the banner, and the headline makes no
    claim about this business."""
    steps = [["Last year", 100.0, "total"], ["Media", 4.1, "step"], ["Price", -2.4, "step"],
             ["Promotion", -2.6, "step"], ["Availability", 6.2, "step"], ["Distribution", 1.4, "step"],
             ["Competitors", -3.9, "step"], ["Weather & holidays", -0.8, "step"],
             ["Brand health", 2.3, "step"], ["Season, trend & other", 1.6, "step"],
             ["This year", 105.9, "total"]]
    return Slide(
        "waterfall", "business", "WHY REVENUE CHANGED",
        "Why revenue changed year on year, driver by driver.", "why_changed.illustrative",
        data={"chart": "waterfall",
              "steps": [{"label": s[0], "value": s[1], "kind": s[2],
                         "text": (fmt.index(s[1], 1) if s[2] == "total" else
                                  (f"+{fmt.index(s[1], 1)}" if s[1] > 0 else fmt.index(s[1], 1)))}
                        for s in steps],
              "notes": [["How it's built", "Each driver's weekly contribution from the models, summed by "
                                           "year; the bars add up exactly to the change."],
                        ["Ranges", "Every bar carries a 90% range from the models; drivers whose range "
                                   "crosses zero are drawn hatched."],
                        ["Grades", "Media bars carry the channel grades; control drivers carry a fit-quality "
                                   "flag."],
                        ["Status", "Needs Rapid MMM to export weekly contributions for every driver: next "
                                   "on the plan."]]},
        banner=ILLUSTRATIVE)


CHANNEL_COLOURS = ["#0B1F33", "#0F766E", "#2563EB", "#7C3AED", "#DB2777", "#DC2626", "#D97706",
                   "#65A30D", "#0891B2", "#64748B"]


def investment(f: Facts) -> Slide | None:
    inp = f.inp
    if inp.weekly is None or not inp.config:
        return None
    w, cfg, yr, years = _years(f)
    if not years:
        return None
    col_of = {ch: col for col, ch in cfg["channel_columns"].items()}
    tab = w.groupby(yr)[[col_of[c] for c in f.channels]].sum()
    last, prev = years[-1], years[-2] if len(years) > 1 else None
    tot = tab.sum(axis=1)
    order = sorted(f.channels, key=lambda c: -float(tab.loc[last, col_of[c]]))
    rows = []
    for c in order:
        v = [float(tab.loc[y, col_of[c]]) for y in years]
        chg = (v[-1] / v[-2] - 1) if prev is not None and v[-2] else None
        rows.append({"channel": f.lab(c), "values": [fmt.compact(x) for x in v],
                     "change": [fmt.change(chg), "up" if chg >= 0 else "down"] if chg is not None else ["", None],
                     "mix": fmt.pct(v[-1] / float(tot[last]))})
    rows.append({"channel": "Total", "values": [fmt.compact(float(tot[y])) for y in years],
                 "change": ([fmt.change(float(tot[last] / tot[prev] - 1)),
                             "up" if tot[last] >= tot[prev] else "down"] if prev is not None else ["", None]),
                 "mix": "100%", "total": True})
    stack = {"chart": "stacked_column_100", "x": [_yshort(y) for y in years],
             "series": [{"name": f.lab(c), "colour": CHANNEL_COLOURS[i % len(CHANNEL_COLOURS)],
                         "values": [float(tab.loc[y, col_of[c]] / tot[y]) for y in years],
                         "labels": [fmt.pct(float(tab.loc[y, col_of[c]] / tot[y])) for y in years]}
                        for i, c in enumerate(order)]}
    peak = max(years, key=lambda y: float(tot[y]))
    first = years[0]
    top2 = order[:2]
    share2 = float(sum(tab.loc[last, col_of[c]] for c in top2) / tot[last])
    flat = len({fmt.compact(float(tot[y])) for y in years}) == 1
    if len(years) == 1:
        head = f"Media spend was {fmt.compact(float(tot[last]))} in {_yname(last)}; "
    elif flat:
        head = (f"Media spend held at {fmt.compact(float(tot[last]))} a year from {_yname(first)} to "
                f"{_yname(last)}; ")
    elif peak != last and peak != first:
        move = float(tot[last] / tot[peak] - 1)
        head = (f"Media spend rose from {fmt.compact(float(tot[first]))} to {fmt.compact(float(tot[peak]))} in "
                f"{_yname(peak)}, then {'eased' if move < 0 else 'rose'} {fmt.pct(abs(move))} in {_yname(last)}; ")
    else:
        move = float(tot[last] / tot[first] - 1)
        head = (f"Media spend {'rose' if move >= 0 else 'fell'} from {fmt.compact(float(tot[first]))} to "
                f"{fmt.compact(float(tot[last]))} between {_yname(first)} and {_yname(last)}; ")
    head += f"{f.lows(top2)} take {fmt.pct(share2)} of it."
    head = head[0].upper() + head[1:]
    return Slide("investment", "business", "MEDIA INVESTMENT", head, "investment.peak_and_top2",
                 data={"columns": ["Channel"] + [_yshort(y) for y in years] +
                                  ([f"vs {prev}" if prev.isdigit() else "Change"]
                                   if prev is not None else []) +
                                  [f"Mix {last}" if last.isdigit() else "Mix, latest"],
                       "rows": rows, "stack": stack},
                 footnotes=[(f"Spend in {inp.currency}, from" if inp.currency else "Spend from")
                            + " the weekly data the models were fitted on."]
                 + _ynote(years))


def _axis_ticks(hi: float) -> list[float]:
    step = 2 if hi <= 10 else 5 if hi <= 25 else 10
    n = int(math.ceil(hi / step))
    return [i * step for i in range(n + 1)]


def returns(f: Facts) -> Slide:
    inp = f.inp
    rows = []
    for c in f.channels:
        rows.append({"channel": f.lab(c), "share": fmt.pct(f.share[c]), "share_value": f.share[c],
                     "grade": f.grade[c],
                     "models": [{"engine": m.engine, "colour": ENGINE_COLOUR.get(m.engine, "#64748B"),
                                 "mid": m.channels[c].roi,
                                 "lo": (m.channels[c].roi_ci or [None])[0],      # no range: a dot only
                                 "hi": (m.channels[c].roi_ci or [None, None])[1]}
                                for m in f.models]})
    xmax = 10.0
    # A middle value beyond the edge is drawn at the edge with its value written beside it.
    for row in rows:
        for mm in row["models"]:
            if mm["mid"] > xmax:
                mm["beyond"] = fmt.ratio(mm["mid"], 1)
    above = f.above_be_everywhere()
    below = f.below_be_everywhere()
    parts = []
    if above:
        cl = rules.grade_clause([(f.lab(c), f.grade[c]) for c in above], ("clears", "clear"),
                                "profit breakeven in every model")
        parts.append(cl)
    if below:
        if len(below) > 3:
            graded = [f.grade[c] for c in below if f.grade[c] != rules.NOT_GRADED]
            best = min(graded) if graded else None
            cl = (f"{fmt.count_word(len(below))} channels fall short in every model, {f.low(below[0])} the "
                  "largest" + (f", none graded above {best}" if best in ("C", "D") else "")
                  + (", not graded" if not graded else ""))
        else:
            cl = rules.grade_clause([(f.low(c) if parts else f.lab(c), f.grade[c]) for c in below],
                                    ("falls short", "fall short"), "in every model")
        parts.append(cl)
    head = "; ".join(parts) + "." if parts else "No channel is above or below profit breakeven in every model."
    head = head[0].upper() + head[1:]
    clipped = [f.lab(c) for c in f.channels if f.roi_hi[c] > xmax]
    return Slide("returns", "business", "CHANNEL RETURNS", head, "returns.breakeven_every_model",
                 data={"chart": "range_rows", "rows": rows, "xmax": xmax,
                       "xticks": [[t, fmt.ratio(t, 0)] for t in _axis_ticks(xmax)],
                       "revenue_be": [1.0, "revenue breakeven 1.0"],
                       "profit_be": [f.be, f"profit breakeven {fmt.ratio(f.be)} ({fmt.pct(inp.margin)} margin)"],
                       "legend": [[ENGINE_LABEL.get(m.engine, m.engine), ENGINE_COLOUR.get(m.engine, "#64748B")]
                                  for m in f.models],
                       "grade_legend": ([[g, rules.GRADE_NAME[g]] for g in "ABCD"] if f.graded
                                        else [[rules.NOT_GRADED, rules.GRADE_NAME[rules.NOT_GRADED]]])},
                 footnotes=["Dot: each model's most likely value; line: its 90% range. Grey bar: share of "
                            "media spend." + (f" Ranges above {fmt.ratio(xmax, 0)} are cut at the edge "
                                              f"({rules.join(clipped)})." if clipped else "")]
                 + f.robyn_note() + f.point_only_note())


def investment_map(f: Facts) -> Slide:
    pts = []
    for c in f.channels:
        pts.append({"channel": f.lab(c), "spend": f.spend[c], "roi": f.roi_mid[c],
                    "revenue": f.roi_mid[c] * f.spend[c], "grade": f.grade[c],
                    "label": f"{f.lab(c)} {fmt.ratio(f.roi_mid[c], 1)}",
                    "faded": f.grade[c] in ("C", "D", rules.NOT_GRADED), "dashed": f.grade[c] == "D"})
    big = f.largest()
    best = f.strongest()
    ranks = sorted(f.channels, key=lambda c: f.spend[c])
    pos = ranks.index(best) / max(len(ranks) - 1, 1)
    size = "a small one" if pos < 1 / 3 else "a mid-sized one" if pos < 2 / 3 else "one of the largest"
    side = "below" if f.roi_mid[big] < f.be else "above"
    if big == best:
        head = f"Your largest budget is also your best-looking channel, {side} profit breakeven."
    else:
        head = (f"Your largest budget sits {side} profit breakeven; your best-looking channel is {size}.")
    xmax = max(f.spend.values()) * 1.15
    step = 10 ** math.floor(math.log10(xmax / 4))
    step = next(s * step for s in (1, 2, 4, 5, 10) if xmax / (s * step) <= 5)
    xt = [i * step for i in range(int(xmax // step) + 1)]
    # The reference's 0.3-14 range, widened when a channel's middle value falls outside it.
    ylo = min(0.3, min(f.roi_mid.values()) / 1.6)
    yhi = max(14.0, max(f.roi_mid.values()) * 1.6)
    so = []
    if f.grade[best] not in ("A", "B"):
        so.append(f"{f.lab(best)} sits furthest above the line.")
    if f.roi_mid[big] < f.be:
        so.append(f"{f.lab(big)} holds {fmt.pct(f.share[big])} of budget below it.")
    if len(so) == 2:
        so.append("Both are worth testing first because they move the most money.")
    return Slide("map", "business", "WHERE TO INVEST", head, "map.largest_vs_best",
                 data={"chart": "bubble_log_y", "points": pts, "be": f.be,
                       "yticks": [[v, fmt.ratio(v, 1 if v < 1 or v == 2.5 else 0)]
                                  for v in (0.1, 0.2, 0.5, 1, f.be, 5, 10, 20, 50) if ylo <= v <= yhi],
                       "ymin": ylo, "ymax": yhi, "xmax": xt[-1] if xt[-1] >= max(f.spend.values()) else xmax,
                       "xticks": [[v, fmt.tick(v) if v else "0"] for v in xt],
                       "xlabel": f"Spend over the period{fmt.unit(f.inp.currency)}",
                       "ylabel": "Revenue per $1, middle of the models (log scale)",
                       "side": [["How to read it",
                                 "Higher is a better return per dollar; further right is more spend; bigger "
                                 "bubbles drove more revenue."],
                                ["", "Faded bubbles are graded C or D: use them to choose tests, not to move "
                                     "money. Dashed outlines are D: the data can't separate them yet."
                                 if f.graded else
                                 "Every bubble is faded: the channels aren't graded yet, so use them to "
                                 "choose tests, not to move money."],
                                ["So what", " ".join(so)]]},
                 footnotes=[f"Profit breakeven {fmt.ratio(f.be)} {rules.margin_label(f.inp.margin)} (setting)."])


def diverge(f: Facts) -> Slide:
    rows = []
    verdicts, apart = {}, {}
    engine_of = {m.key: ENGINE_LABEL.get(m.engine, m.engine) for m in f.models}
    for c in f.channels:
        v = odd = None
        for m in ((f.inp.grades or {}).get("models") or {}).values():
            a = (((m.get("channels") or {}).get(c) or {}).get("components") or {}).get("agreement") or {}
            v = (a.get("value") or {}).get("verdict") or v
            odd = (a.get("value") or {}).get("outlier") or odd
        # Grading's "outlier": the models disagree, with one engine apart
        # from the others, who agree. Named on the slide as in the grade,
        # in the wording the dashboard uses (compare.named_verdict).
        v, who = named_verdict(v, odd, engine_of.get)
        if who:
            apart[c] = who
        verdicts[c] = v
        colour = {"disagree": "#DC2626", "agree": "#15803D", "outlier": "#B45309"}.get(v, "#64748B")
        tag = [agreement_tag(v, who), colour]
        rows.append({"channel": f.lab(c), "tag": tag,
                     "points": [{"engine": m.engine, "colour": ENGINE_COLOUR.get(m.engine, "#64748B"),
                                 "value": m.channels[c].roi} for m in f.models]})
    dis = [c for c in f.channels if verdicts[c] == "disagree"]
    agree = [c for c in f.channels if verdicts[c] == "agree"]
    by_engine = {}
    for c in f.channels:
        if c in apart:
            by_engine.setdefault(apart[c], []).append(c)
    def clause(v, cs, who=None):
        s = agreement_clause(v, f.lows(cs), len(cs), who)
        return s[:1].upper() + s[1:]
    if dis:
        head = (clause("disagree", dis) + ": "
                f"{'the channel' if len(dis) == 1 else 'the channels'} where a test, not a model, has to decide.")
    elif by_engine:
        head = "; ".join(clause("outlier", cs, e) for e, cs in by_engine.items())
        head += (f"; {agreement_clause('agree', f.lows(agree), len(agree))}." if agree else
                 ": a test, not a model, has to decide.")
    elif all(verdicts[c] is None for c in f.channels):
        # v0.12: the agreement check never ran (no grades); it said "too wide".
        head = ("The models' ranges weren't compared: the channels aren't graded yet." if not f.graded else
                "The models' ranges weren't compared on any channel.")
    elif agree:
        not_run = [c for c in f.channels if verdicts[c] is None]
        head = clause("agree", agree) + ("; on the rest the comparison is inconclusive." if not not_run
                                         else f"; {f.lows(not_run)} {'wasn' if len(not_run) == 1 else 'weren'}'t "
                                              "compared.")
    else:
        head = "The comparison is inconclusive on every channel; tests have to decide."
    blind = [c for c in f.channels if any(
        (((m.get("channels") or {}).get(c) or {}).get("shared_blind_spot"))
        for m in ((f.inp.grades or {}).get("models") or {}).values())]
    side = [["Why several models", "Each engine makes different assumptions. Where they land close together, "
                                   "the answer doesn't depend on one model's quirks."],
            ["Agreement isn't proof", "All of them can share a blind spot"
             + (f": the grades flag {f.lows(blind)} for one." if blind else ".")
             + " A grade rises only with evidence the models don't share, such as a test."]]
    ticks = [v for v in (0.5, 1, 2, 5, 10, 30)]
    # A model fitted on a derived or preprocessed file says so on the slide
    # that compares engines, not only in the run file (v0.12).
    data_notes = []
    for m in f.models:
        r, label = m.results, ENGINE_LABEL.get(m.engine, m.engine)
        p, d = getattr(r, "data_preprocessing", None), getattr(r, "data_derivation", None)
        # Client wording (v0.12): no file names or hashes on a slide; those
        # stay in the run notes, the export and the analyst surfaces.
        if p is not None:
            data_notes.append(f"Data note: {label}'s input was prepared from the same data with these "
                              f"changes: {'; '.join(p.changes)}."
                              + ("" if p.checked else " Its record of those changes doesn't check out."))
        elif d is not None and d.problem is None:
            data_notes.append(f"Data note: {label}'s input was rebuilt from the same data and checked.")
        elif d is not None:     # the check failed: say so, never stay silent (v0.12)
            data_notes.append(f"Data note: {label}'s input was rebuilt from the same data, but the check "
                              f"didn't confirm the match, so {label} may have used different data from the "
                              "other models.")
    return Slide("diverge", "business", "MODELS CROSS-CHECKED", head, "diverge.agreement_rule",
                 data={"chart": "dot_log_x", "rows": rows, "xticks": [[t, fmt.ratio(t, 0) if t >= 1 else fmt.ratio(t, 1)] for t in ticks],
                       "xmin": 0.3, "xmax": 40.0,
                       "xlabel": "Revenue per $1, most likely value per model (log scale)",
                       "legend": [[ENGINE_LABEL.get(m.engine, m.engine), ENGINE_COLOUR.get(m.engine, "#64748B")]
                                  for m in f.models],
                       "side": side},
                 footnotes=[(("Diverge / agree / one model apart / inconclusive" if apart else
                              "Diverge / agree / inconclusive")
                             + ": fixed rules in the grades that check the models' 90% ranges against "
                               "each other.") if f.graded else
                            "Not compared: this report has no grades yet, so the models' ranges weren't checked "
                            "against each other."]
                 + (f.robyn_note() + f.point_only_note() if f.graded else []) + data_notes)


def curves(f: Facts) -> Slide:
    best, big = f.strongest(), f.largest()
    third = [c for c in sorted(f.channels, key=lambda c: -f.roi_mid[c]) if c not in (best, big)][:1]
    picks = [best, big] + third
    panels = []
    for c in picks:
        lines = []
        cur = f.spend[c]
        xmax = cur * 3
        ymax = 0.0
        for m in f.models:
            ch = m.results.channels[c]
            xs = [xmax * i / 40 for i in range(41)]
            ys = [ch.predict(x) for x in xs]
            ymax = max(ymax, max(ys))
            lines.append({"engine": m.engine, "colour": ENGINE_COLOUR.get(m.engine, "#64748B"),
                          "x": xs, "y": ys})
        mr = f.mroi[c]
        rr = f.inp.per_model(c, "roi")
        panels.append({"chart": "line_xy", "channel": f.lab(c), "grade": f.grade[c], "lines": lines,
                       "xmax": xmax, "ymax": ymax * 1.05, "today": cur,
                       "today_label": f"today {fmt.compact(cur)}",
                       "xticks": [[0, "0"], [xmax / 2, fmt.tick(xmax / 2)], [xmax, fmt.tick(xmax)]],
                       "yticks": [[0, "0"], [ymax * 1.05 / 2, fmt.tick(ymax * 1.05 / 2)],
                                  [ymax * 1.05, fmt.tick(ymax * 1.05)]],
                       "note": [["Next $1 returns ", False], [fmt.ratio_range(min(mr), max(mr)) if mr else "n/a", True],
                                [f" · average $1 returns {fmt.ratio_range(min(rr), max(rr))}", False]]})
    mb, mg = median(f.mroi[best]), median(f.mroi[big])
    head = (f"The next dollar of {f.low(best)}"
            + (f" {rules.grade_tag('D')}" if f.grade[best] == "D" else "")
            + f" still returns {fmt.dollars_or_cents(mb)}"
            + (f"; the next dollar of {f.low(big)} returns {fmt.dollars_or_cents(mg)}." if big != best else "."))
    return Slide("curves", "business", "DIMINISHING RETURNS", head, "curves.next_dollar",
                 data={"panels": panels, "xlabel": "Spend over the period → revenue driven",
                       "legend": [[ENGINE_LABEL.get(m.engine, m.engine), ENGINE_COLOUR.get(m.engine, "#64748B")]
                                  for m in f.models]},
                 footnotes=["Each line is one model's response curve; the middle value across models is "
                            "quoted in the headline."])


def experiments(f: Facts) -> Slide | None:
    inp = f.inp
    rec = f.test_record()
    if not rec:
        return None
    p = shown_lift(rec, inp.currency)
    ch = f.lab(rec["channel"])
    treat = rec["geos"]["treatment"]
    region = rules.join([inp.region_label(g) for g in treat])
    go_dark = rec["design_type"] == "go_dark"
    flag = f.test_flag(rec)
    if p and p["ci"]:
        lo, hi = p["ci"]
        side = ("entirely below zero" if hi < 0 else "entirely above zero" if lo > 0 else "includes zero")
        if hi < 0 or lo > 0:
            move = "fell" if p["estimate"] < 0 else "rose"
            act = "went dark" if go_dark else "was raised"
            low = f.low(rec["channel"])
            head = f"A test showed {low} drives sales: revenue {move} {p['size']} when {low} {act} in {region}."
        else:
            head = f"The {f.low(rec['channel'])} test in {region} can't tell its effect from zero yet."
    else:
        side, head = "", f"The {f.low(rec['channel'])} test in {region} is registered."
    drift = ((inp.readout_checks or {}).get("tests") or {}).get(rec["id"], {}).get("pre_gap_drift_pct")
    caveat = []
    if flag:
        caveat.append("The readout is flagged for review"
                      + (f": the regions' revenue drifted {fmt.index(abs(drift), 1)}% apart in the weeks "
                         "before the test." if drift is not None else "."))
    if side in ("entirely below zero", "entirely above zero"):
        caveat.append("The range is wide, so it confirms the direction but can't yet pin the return; a larger "
                      "test would.")
    elif p and p["ci"]:     # the range includes zero: the direction isn't confirmed either (v0.12)
        caveat.append("The range includes zero, so the test doesn't confirm the direction yet; a larger or "
                      "longer test would.")
    extra = (rec.get("measured_weeks") or rec["weeks"]) - rec["weeks"]
    nt = f.next_test()
    card2 = None
    if nt:
        g = f.grade[nt]
        where = ("below profit breakeven in every model" if f.roi_hi[nt] < f.be else
                 "above profit breakeven in every model" if f.roi_lo[nt] > f.be else
                 "on both sides of profit breakeven")
        from ..design import TARGET_ASSURANCE
        card2 = {"title": f"RECOMMENDED NEXT · {f.lab(nt).upper()}",
                 "heading": f"Pause or halve {f.low(nt)} in matched regions",
                 "bullets": [["Why this one:", f"{fmt.pct(f.share[nt])} of spend, graded {g}, {where}."],
                             ["How:", "Rapid MMM matches regions and sizes the weeks before anything is spent, "
                                      f"aiming for a {fmt.pct(TARGET_ASSURANCE)} chance of a clear answer."
                                      .replace(" a 8", " an 8").replace(" a 11", " an 11")],
                             ["If it can't be read at realistic spend,", "the tool says so and recommends "
                                                                          "against funding it."]],
                 "ifs": [[f"If returns stay below {fmt.ratio(f.be)}", "trim it and re-plan with the updated "
                                                                         "models"],
                         ["If returns come back higher", "keep it; the grade rises with the evidence"]]}
    from datetime import date
    def d(s):
        x = date.fromisoformat(s)
        return f"{x.day} {x.strftime('%b')} {x.year}"
    return Slide("experiments", "business", "EXPERIMENTS", head, "experiments.readout_sign",
                 data={"done": {"title": f"COMPLETED · {ch.upper()} {'GO-DARK' if go_dark else 'TEST'}",
                                "regions": [[inp.region_label(g_), f"{ch} paused" if go_dark else f"{ch} raised"]
                                            for g_ in treat] +
                                           [[inp.region_label(g_), "control"] for g_ in rec["geos"]["control"]],
                                "start": d(rec["start_date"]),
                                "end": d(rec["end_date"]) + (f" + {extra} wks" if extra else ""),
                                "lift": p["text"] if p else "",
                                "lift_text": f"revenue in {region} vs. the control regions",
                                "range": p["range"] if p else "",
                                "range_text": side,
                                "note": " ".join(caveat)},
                       "next": card2},
                 footnotes=[f"Readout: {m}." for m in [((rec.get("lift") or {}).get("method") or "").split(" (")[0]]
                            if m])


def roadmap(f: Facts) -> Slide:
    nt = f.next_test()
    nv = f.need_variation()
    tests = f.tests_by_spend()
    off_peak = f.off_peak()
    s1, s2, s3 = [], [], []
    if not f.graded:
        s1.append("Grade the models")
    if nt:
        s1.append(f"{f.lab(nt)} test in matched regions")
    if nv:
        s1.append(f"Planned spend bursts in {f.lows(nv)}")
    s1.append("Confirm the product margin")
    s2.append(f"Re-fit {fmt.all_count(f.n, 'model')} with the test")
    if off_peak:
        s2.append(f"{f.lows(off_peak, cap=True)} in off-peak weeks")
    second = [c for c in tests if c != nt][:1]
    # A channel whose test on record can't count gets a new one (approved 2026-12-22).
    new = " new" if second and ROUTE_RETEST in f.routes(second[0]) else ""
    if second:
        s2.append(f"Design {'a new' if new else 'the'} {f.low(second[0])} test")
    s3.append(f"Run the{new} {f.low(second[0])} test" if second else "A second channel test")
    s3.append("Scenario planning on channels graded B or better" if f.graded
              else "Scenario planning on the channels the grades and tests support")
    s3.append("Quarterly re-fit")
    d_ = sum(f.grade[c] == "D" for c in nv)
    if not f.graded:
        first = "Aim: every channel graded" + ("; first test read" if nt else "")
    else:
        # A test on a channel already at A or B settles its return; it
        # raises no grade (v0.12.2: "Aim: TV B → B"). A channel with no
        # grade gets one, never "– → B".
        g_nt = f.grade[nt] if nt else None
        first = ((f"Aim: {f.low(nt)} {g_nt} → B" if g_nt in ("C", "D")
                  else f"Aim: confirm {f.low(nt)}'s return" if g_nt in ("A", "B")
                  else f"Aim: {f.low(nt)} graded" if nt else "Aim: first test read")
                 + (f"; {fmt.count_word(d_)} channel{'s' if d_ != 1 else ''} D → C" if d_ else ""))
    aims = [first,
            "Aim: budget decisions on the tested channels",
            "Aim: most of spend at B or better"]
    return Slide("roadmap", "business", "ROADMAP",
                 "Three steps turn unclear answers into budget decisions within a year.", "roadmap.fixed_steps",
                 data={"steps": [{"n": "1", "when": "Next 90 days", "items": s1, "aim": aims[0]},
                                 {"n": "2", "when": "3–6 months", "items": s2, "aim": aims[1]},
                                 {"n": "3", "when": "6–12 months", "items": s3, "aim": aims[2]}],
                       "note": "Expected outcomes are goals, not promises: each grade moves only when the "
                               "evidence does."})


BUILDERS = [cover, agenda, executive, questions, top10, context, why_changed, investment, returns,
            investment_map, diverge, curves, experiments, roadmap]


def no_results(inp: Inputs) -> list[Slide]:
    """When no model passes the shared health standard: a cover and one
    slide saying so, with no return, ROI or revenue figure anywhere."""
    wl = inp.run.get("white_label") or {}
    n = len(inp.left_out)
    cover_ = Slide("cover", "business", "COVER", "Results aren't ready yet.", "cover.no_model_passes",
                   data={"agency": wl.get("agency") or "", "client": wl.get("client") or inp.run["client"],
                         "eyebrow": "MARKETING MIX RESULTS",
                         "title": [[["Results aren't", False]], [["ready ", False], ["yet.", True]]],
                         "subtitle": "No model passes the health standard, so this report shows no returns.",
                         "meta": f"Period {inp.run.get('period_label', '')}"}, dark=True)
    rows = [{"q": k, "a": "Not yet",
             "text": "Fails the shared health standard: its numbers are left out of this report.",
             "path": "Refit with more sampling, or a simpler model, then check its health again."}
            for k in inp.left_out]
    notice = Slide("questions", "business", "EXECUTIVE SUMMARY",
                   f"No model passes the health standard ({fmt.count_word(n)} checked), so this report shows "
                   "no returns yet.", "exec.no_model_passes", data={"questions": rows},
                   footnotes=["A model that fails health is never shown as a number."])
    return [cover_, notice]


def build(inp: Inputs) -> tuple[list[Slide], list[str]]:
    if not inp.models:
        slides = no_results(inp)
        for s in slides:
            s.data.setdefault("footer", _footer(inp))
        return slides, ["Every model fails the shared health standard: only the cover and a notice are shown."]
    from . import appendix
    f = Facts(inp)
    slides, notes = [], []
    for b in BUILDERS[:BUILDERS.index(curves) + 1] + [appendix.scenarios_overview] \
            + BUILDERS[BUILDERS.index(curves) + 1:]:
        s = b(f)
        if s is None:
            notes.append(f"{b.__name__}: left out (its input isn't in the run file).")
            continue
        slides.append(s)
    more, more_notes = appendix.build(f)
    slides += more
    notes += more_notes
    footer = _footer(inp)
    for s in slides:
        s.data.setdefault("footer", footer)
        # v0.12: a "–" chip (no grade) is explained on its slide; a missing
        # grade showed an unexplained "•" or an invented C before.
        if (_shows_not_graded(s.data) and rules.NOT_GRADED_NOTE not in s.footnotes
                and rules.NOT_GRADED_FINDING_NOTE not in s.footnotes):
            s.footnotes.append(rules.NOT_GRADED_NOTE)
    return slides, notes


def _shows_not_graded(x) -> bool:
    """Whether slide data draws a chip for a channel without a grade."""
    if isinstance(x, dict):
        return any((k in ("chip", "grade") and v == rules.NOT_GRADED) or _shows_not_graded(v)
                   for k, v in x.items())
    if isinstance(x, list):
        return any(_shows_not_graded(v) for v in x)
    return False
