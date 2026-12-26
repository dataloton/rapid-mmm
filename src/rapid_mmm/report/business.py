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

from .. import grades, i18n, outcomes, regions
from ..compare import agreement_clause, agreement_tag, named_verdict
from ..design import DEFAULT_PRE_WEEKS, FPR_RESOLUTION_WINDOWS, MAX_FPR, TARGET_ASSURANCE
from ..grades import (ROUTE_FLIGHTS, ROUTE_RETEST, ROUTE_TEST, ROUTE_VARIATION, client_words, fix_routes,
                      identifiability_reason, one_engine_note)
from ..i18n import capped, emphasis, formats, join, lower_name, plain, sentence, seq, t
from . import fmt, next_test, rules
from .data import ENGINE_COLOUR, ENGINE_LABEL, Inputs, context_columns
from .model import Slide

CORR_FLAG = 0.8      # weekly spend correlation above which channels "move together"
REGION_SPREAD = 0.03  # regional media shares further apart than this are worth a finding

# Grade reasons (grades' set_by) worded as plain sub-sentences for why a
# grade is held down, in the report's one client wording (client_words).
WHY = ("agreement", "identifiability", "a shared blind spot", "experiment")
# Knowledge-base entries, in words for a client (catalogue keys).
KB_WHY = {"flighted-channels-run-in-high-weeks": "why.high_weeks",
          "vif-passes-but-pairs-are-inseparable": "why.alongside"}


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
        size = fmt.points(abs(est), 1)
    elif lift.get("estimate") is not None:
        est, ci, unit = lift["estimate"], lift.get("ci"), "money"
        # In the test's own units: its currency, or none for a count (0.12.2).
        currency = None if outcomes.kind(rec.get("outcome")) == "count" else rec.get("currency") or currency
        cur = f" {currency}" if currency else ""

        def text(v):
            return fmt.signed_compact(v) + cur
        size = fmt.compact(abs(est)) + cur
    else:
        return None
    ci = list(ci) if ci and len(ci) == 2 and None not in ci else None
    ends = {"lo": text(ci[0]), "hi": text(ci[1])} if ci else {}
    return {"estimate": est, "ci": ci, "unit": unit, "text": text(est), "size": size,
            "range": t("lift.range", level=fmt.pct(grades.recorded_level(lift.get("ci_level"))), **ends) if ci else "",
            "span": t("lift.span", **ends) if ci else "",
            "excludes_zero": bool(ci) and (ci[1] < 0 or ci[0] > 0)}


# ------------------------------------------------------------------ facts

# A channel label mid-sentence (``Facts.low``; the dashboard's evidence view
# uses it too).
low_label = lower_name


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
        self._next = None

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
            s = t("names.and_more", n=len(cs), a=self.low(cs[0]), b=self.low(cs[1]))
        else:
            s = rules.join([self.low(c) for c in cs])
        return capped(s) if cap else s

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
        return ROUTE_TEST in self.routes(c) and c not in self.second_model()

    def second_model(self) -> list[str]:
        """Channels whose grade rests on one engine: a second kind of model
        raises it, and no test does (docs/DECISIONS.md, 2026-12-24)."""
        return [c for c in self.channels if grades.needs_second_engine(self.inp.headline(c))]

    def only_second_model(self) -> bool:
        """Whether that holds for every channel, not only for some."""
        return len(self.second_model()) == len(self.channels)

    def second_model_first(self) -> bool:
        """Whether a second kind of model comes before any test: it is a
        next step, and no channel has a test that raises its grade."""
        return bool(self.second_model()) and not next_test.order(self)

    def second_model_step(self, key: str):
        """The step, naming its channels when it isn't for all of them."""
        return t(key, some=not self.only_second_model(), names=self.lows(self.second_model()))

    def need_variation(self):
        """Channels whose route up is spend variation, with no test needed
        anyway, and not the one to test next: a test stands in for it."""
        return [c for c in self.channels if ROUTE_VARIATION in self.routes(c) and not self.needs_test(c)
                and c != self.next_test()]

    def off_peak(self):
        """Channels whose route up is flights in off-peak weeks, with no test
        needed anyway, and not the one to test next."""
        return [c for c in self.channels if ROUTE_FLIGHTS in self.routes(c) and not self.needs_test(c)
                and c != self.next_test()]

    def next(self) -> next_test.Choice:
        """The test to run next, and its design (docs/DECISIONS.md, 2026-12-23)."""
        if self._next is None:
            self._next = next_test.choose(self)
        return self._next

    def next_test(self):
        """The channel to test next, or None."""
        return self.next().channel

    def no_test(self) -> bool:
        """The channels are graded and the report recommends no test, so no
        text may lean on one."""
        return self.graded and self.next_test() is None

    def first_step(self, c):
        """The action that raises the channel's grade first, as its grade
        page writes it ("refit the model and let it settle for longer"), or
        None. A Text: ``raises`` reads its keys, never its words."""
        from .appendix import four_answers
        steps = (four_answers(self, c) or {}).get("steps") or []
        return steps[0][1].params["action"] if steps else None

    def raises(self, c) -> str:
        """What a test does for the channel's grade, from the grade's own
        steps: never "the only way" when a refit or varied spend is one."""
        r = self.inp.headline(c).get("raise_grade")
        if grades.only_a_test_raises(r, c):
            return t("test.raises.only")
        first = self.first_step(c)
        if not first:
            return t("test.raises.step")
        if first.key == "ans.or_test":
            return t("test.raises.or", action=first)
        if first.params["items"][0].key in ("ans.act.geo_test", "ans.act.run_test", "ans.act.check_test",
                                            "ans.act.clean_rerun", "ans.act.set_aside"):
            return t("test.raises.first")
        return t("test.raises.then", action=first)

    def no_design(self, c) -> str:
        """"no design tried reaches the 80% target: the closest, a 20-week
        pause, has 40%", for a channel whose designs were tried."""
        d = self.next().short.get(c)
        if d is None:
            return t("test.short.unchecked")
        nx = self.next()
        # "all" regions only when none was left out before.
        whole = "no" if not nx.fewer else "kept" if any(nx.no_revenue) else "all"
        if d.assurance >= TARGET_ASSURANCE and d.false_alarm > MAX_FPR:
            return t("test.short.alarms", limit=fmt.pct(MAX_FPR), design=d.words, alarms=d.alarms,
                     unmatched=not d.matched, whole=whole, regions=d.regions)
        return t("test.short.target", target=fmt.pct(TARGET_ASSURANCE), design=d.words, chance=d.chance,
                 whole=whole, regions=d.regions,
                 alarmed=c in nx.alarmed, limit=fmt.pct(MAX_FPR), unmatched=not d.matched)

    def no_revenue_note(self) -> str:
        """The regions no test uses, for want of revenue to match them on,
        and why; "" when there are none. A region that earns revenue again
        comes with the share of it that the test won't cover."""
        nx = self.next()
        recent, earlier = nx.no_revenue

        def said(k, gs, **more):
            return t(f"test.no_revenue.{k}", names=join([self.inp.region_label(g) for g in gs]), n=len(gs),
                     weeks=DEFAULT_PRE_WEEKS, **more) if gs else ""
        share = fmt.pct(nx.earlier_share, 1 if nx.earlier_share < 0.01 else 0)
        return seq(said("recent", recent), said("earlier", earlier, share=share))

    def chance_note(self, *channels) -> str:
        """The warning beside a chance of a clear answer that no model's
        range stands behind, for the test to run or the channels named."""
        nx = self.next()
        shown = [nx.short.get(c) for c in channels] or [nx.design, nx.closest]
        return t("test.no_range") if any(d and d.no_range for d in shown) else ""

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
                            return t(KB_WHY[e["id"]])
                continue
            if r in WHY:
                return client_words(r)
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
            return [t("note.robyn_range")]
        return []

    def point_only_note(self) -> list[str]:
        """The footnote naming models whose figures have no range, for slides
        whose claims rest on the models' 90% ranges."""
        pts = [ENGINE_LABEL.get(m.engine, m.engine) for m in self.point_only()]
        if not pts:
            return []
        return [t("note.point_only", names=join(pts), n=len(pts))]

    def _grade_tests(self) -> tuple[set, set]:
        """(ids the grades use as evidence, ids with a fault in some model)."""
        used, faulty = set(), set()
        for m in ((self.inp.grades or {}).get("models") or {}).values():
            for ch in (m.get("channels") or {}).values():
                e = (ch.get("components") or {}).get("experiment") or {}
                for r in ((e.get("value") or {}).get("records") or []):
                    if r.get("cant_count"):
                        faulty.add(r["id"])
                    elif r.get("level"):    # as the register: no level, not compared, not used
                        used.add(r["id"])
        return used, faulty

    def grade_test_ids(self) -> set:
        """Ids of the registered tests the grades use as evidence."""
        return self._grade_tests()[0]

    def cant_count_ids(self) -> set:
        """Ids of the report's tests a fault stops from counting for every model (0.12.2)."""
        used, faulty = self._grade_tests()
        return (faulty - used) & {r["id"] for r in self.inp.experiments}

    def test_record(self):
        """The registered test the grades use as evidence, else the latest
        one. Only one-channel tests: a factorial (``channels``, no
        ``channel``) has no single channel for the slide to name, and never
        one that can't count: a slide would show it as proof. Leaving one out
        never brings up a test a person set aside in its place."""
        cant = self.cant_count_ids()
        one = [r for r in self.inp.experiments if r.get("channel") and r["id"] not in cant
               and not (cant and r.get("exclude_from_calibration"))]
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


# Texts written only when a slide is drawn, after its footer: counted always.
DRAWN_LATER = ("draw.", "map.", "scen.", "dive.", "report.", "context.then", "exp.range_is", "region.tests")


def _footer(inp: Inputs) -> list[str]:
    """The two texts at the foot of every slide, and a third when the grades
    rest on one engine: "One model: agreement not checked" (0.12.2), on
    every slide since most show a grade. In a translation the second also
    says whether a native speaker has reviewed it, counted over the texts
    this report used, so it is written after the slides."""
    run = inp.run
    line = t("footer.line", client=run["client"], period=run["period_label"])
    note = inp.written(run.get("footer_note") or "Rapid MMM")
    alone = one_engine_note(inp.grades, inp.label)
    later = {k for k in i18n.catalogue(i18n.active())["messages"] if k.startswith(DRAWN_LATER)}
    review = i18n.review_state(i18n.said() | later)
    return [line, f"{note} · {review}" if review else note, *([alone] if alone else [])]


# ------------------------------------------------------------------ slides

def cover(f: Facts) -> Slide:
    inp = f.inp
    wl = inp.run.get("white_label") or {}
    line1 = t("cover.drives" if f.all_above(1) else "cover.unsettled")
    line2 = t("cover.find_out" if not f.ab() else "cover.where")
    geos = max((len(m.regions) for m in f.models), default=0)
    meta = [t("cover.period", period=inp.run["period_label"]),
            t("cover.weeks", n=f.weeks) if f.weeks else "",
            t("cover.regions", n=geos) if geos else "",
            t("cover.channels", n=len(f.channels)), inp.currency or ""]
    return Slide(
        "cover", "business", t("cover.kicker"), seq(line1, plain(line2)), "cover.payback_and_grades",
        data={"agency": wl.get("agency") or "", "client": wl.get("client") or inp.run["client"],
              "eyebrow": t("cover.eyebrow", period=inp.run.get("period_short", inp.run["period_label"])),
              "title": [[[line1, False]], emphasis(line2)],
              "subtitle": t("cover.subtitle" if f.graded else "cover.subtitle_ungraded", n=f.n),
              "meta": seq(*meta, sep=" · ")},
        dark=True)


AGENDA = [("01", "answer"), ("02", "questions"), ("03", "top10"), ("04", "context"), ("05", "channels"),
          ("06", "experiments"), ("A", "appendix")]


def agenda(f: Facts) -> Slide:
    ctx = context_columns(f.inp.run)
    measures = "both" if {"availability", "distribution"} <= set(ctx) else \
        "distribution" if "distribution" in ctx else "availability"
    return Slide("agenda", "business", t("agenda.kicker"), t("agenda.headline"), "agenda.fixed",
                 data={"items": [[n, t(f"agenda.{k}"), t(f"agenda.{k}_sub", **(
                     {"measures": measures} if k == "context" else {}))] for n, k in AGENDA]})


def _finding_strongest(f: Facts):
    c = f.strongest()
    g = f.grade[c]
    rng = fmt.ratio_range(f.roi_lo[c], f.roi_hi[c], 1)
    said = {"name": f.lab(c), "range": rng}
    head = t("find.strongest_weak", graded=rules.graded(g), **said) if g == "D" else \
        rules.say(g, t("find.strongest", **said), t("find.strongest_likely", **said))
    rec = f.test_record()
    sub = f.why(c)
    if rec and rec["channel"] == c:
        p = shown_lift(rec, f.inp.currency)
        if p and p["excludes_zero"]:
            sub = (t("find.tested_dark", lift=p["text"], region=f.inp.region_label(rec["geos"]["treatment"][0]))
                   if rec["design_type"] == "go_dark" else t("find.tested"))
    return c, head, sub


def _finding_above(f: Facts, skip):
    cs = [c for c in f.above_be_everywhere() if c not in skip]
    if not cs:
        return None
    lo = min(f.roi_lo[c] for c in cs)
    hi = max(f.roi_hi[c] for c in cs)
    clause = rules.grade_clause([(f.lab(c), f.grade[c]) for c in cs], "clears_all", models=f.n)
    head = t("find.above", clause=capped(clause), range=fmt.ratio_range(lo, hi, 1))
    g = max(f.grade[c] for c in cs)          # NOT_GRADED sorts after D: never an invented C (v0.12)
    return cs, g, head, f.why(cs[0])


def _windows(d: next_test.Design) -> str:
    """How much past data the design's two rates rest on."""
    return t("test.windows", n=d.windows)


def _few(d: next_test.Design) -> str:
    return t("test.few") if d.windows < FPR_RESOLUTION_WINDOWS else ""


def _test_note(f: Facts) -> list[str]:
    """What the design's figures rest on: the design tool's own warnings
    that change how far to trust them."""
    d = f.next().design
    if not d:
        return []
    return [seq(t("test.note", windows=_windows(d)), _few(d),
                t("test.on_air", on=d.on_air, weeks=d.weeks) if d.on_air is not None else
                t("test.never_off", name=f.lab(f.next_test())) if d.kind == "go_dark" else "",
                t("test.past_test") if d.tests_in_match else "")]


def _finding_largest(f: Facts):
    c = f.largest()
    g = f.grade[c]
    hi = f.roi_hi[c]
    head = t("find.largest", name=f.lab(c), share=fmt.pct(f.share[c]),
             range=fmt.ratio_range(f.roi_lo[c], hi), graded=rules.graded(g),
             where="below" if hi < f.be else "above" if f.roi_lo[c] > f.be else "both",
             strength={"C": "likely", "D": "weak", rules.NOT_GRADED: "ungraded"}.get(g, "plain"))
    sub = (t("find.first_test_trim") if c == f.next_test() and hi < f.be
           else t("find.first_test") if c == f.next_test()
           else t("find.no_design") if c in f.next().short and c == f.next().top else f.why(c))
    return c, g, head, sub


def _finding_unreadable(f: Facts):
    cs = [c for c in f.need_variation() if f.grade[c] == "D"]
    if not cs:
        return None
    return cs, t("find.unreadable", names=f.lows(cs)), t("find.unreadable_why", years=f.years or 0)


def executive(f: Facts) -> Slide:
    inp = f.inp
    lo_r, hi_r = min(f.total_roi()), max(f.total_roi())
    about = fmt.about_per_dollar(lo_r, hi_r)
    if f.ab():
        tail = t("exec.act", names=f.lows(f.ab()), n=len(f.ab()))
    else:
        tail = t("exec.second_first" if f.second_model_first() else "exec.evidence_first" if f.no_test() else
                 "exec.test_first" if f.graded else "exec.ungraded")
    headline = seq(t("exec.earned", amount=about), tail)
    inc = [m.incremental for m in f.models]
    verdict = f.profit_verdict()
    kpis = [
        {"label": t("kpi.revenue"), "value": fmt.money_range(min(inc), max(inc)),
         "sub": t("kpi.of_revenue", share=fmt.pct_range(min(f.total_share()), max(f.total_share()))),
         "warn": False},
        {"label": t("kpi.per_unit"), "value": fmt.ratio_range(lo_r, hi_r),
         "sub": t("kpi.across", n=f.n), "warn": False},
        {"label": t("kpi.spend"), "value": fmt.compact(f.total_spend),
         "sub": t("kpi.channels", n=len(f.channels), years=f.years or 0), "warn": False},
        {"label": t("kpi.at_margin", margin=fmt.pct(inp.margin)),
         "value": t({"pays back": "kpi.pays_back", "below breakeven": "kpi.below",
                     "around breakeven": "kpi.around"}[verdict]),
         "sub": t("kpi.breakeven_is", be=fmt.ratio(f.be)), "warn": verdict != "pays back"},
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
    nx = f.next()
    nt = nx.channel
    if f.second_model():
        steps.append(f.second_model_step("step.second_model"))
    if nt:
        steps.append(t("step.test_design", name=f.low(nt), design=nx.design.words) if nx.design else
                     t("step.size_test", article=rules.a_or_an(f.low(nt)), name=f.low(nt)))
    if nx.top != nt:
        steps.append(t("step.no_test", article=rules.a_or_an(f.low(nx.top)), name=f.low(nx.top)))
    nv = f.need_variation()
    if nv:
        steps.append(t("step.vary", names=f.lows(nv)))
    # Name only what exists: a business with no test to run (business A) is
    # never told to wait for one.
    steps.append(t("step.rerun_test" if nt else "step.rerun_bursts" if nv else "step.rerun_quarter"))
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
        moves = [t(f"move.{k}", names=f.lows(cs), n=len(cs))
                 for k, cs in (("add", add), ("cut", cut), ("hold_margin", margin), ("hold_unclear", unclear),
                               ("hold_mid", mid)) if cs] \
            + ([t("move.hold_rest", names=f.lows(rest, most=3))] if rest else [])
        decision = {"value": sentence(*moves), "note": t("exec.decision_note", be=fmt.ratio(f.be))}
    else:
        decision = {"value": t("exec.hold_split"),
                    "note": t("exec.hold_note" if f.graded else "exec.hold_note_ungraded")}
    decision["steps"] = steps
    return Slide("exec", "business", t("exec.kicker"), headline, "exec.roi_range_and_grades",
                 data={"kpis": kpis, "findings": findings, "decision": decision},
                 footnotes=[t("exec.footnote", margin=rules.margin_label(inp.margin))]
                 + ([t("answers.standing")] if f.graded else []))


def questions(f: Facts) -> Slide:
    inp = f.inp
    be = fmt.ratio(f.be)
    qs = []

    def ask(q, answer: str, text, path: str | None = None):
        """One question, its answer (yes, partly, not_yet), and the path to
        a yes, when it isn't one yet."""
        qs.append({"q": t(q) if isinstance(q, str) and q.startswith("q.") else q, "a": t(f"answer.{answer}"),
                   "text": text, "path": path})

    # 1. Is media driving revenue?
    lo_r, hi_r = min(f.total_roi()), max(f.total_roi())
    if f.all_above(0):
        ask("q.drives", "yes", t("q.drives_yes", range=fmt.ratio_range(lo_r, hi_r)))
    else:
        no_range = len(f.point_only()) == f.n
        ask("q.drives", "not_yet",
            t("q.drives_no_range" if no_range else "q.drives_zero_range"
              if any(m.roi_ci and m.roi_ci[0] <= 0 for m in f.models) else "q.drives_zero"),
            t("q.drives_path"))
    # 2. Does media pay back in profit?
    v = f.profit_verdict()
    above = sum(m.roi > f.be for m in f.models)
    q2 = t("q.profit", margin=rules.margin_label(inp.margin))
    if v == "pays back":
        ask(q2, "yes", t("q.profit_yes", be=be))
    elif v == "below breakeven":
        ask(q2, "not_yet", t("q.profit_no", be=be), t("q.profit_no_path"))
    else:
        ask(q2, "partly", t("q.profit_partly", be=be, above=above, below=f.n - above),
            t("q.profit_partly_path_no_test" if f.no_test() else "q.profit_partly_path"))
    # 3. More budget?
    strong = [c for c in f.above_be_everywhere()] or [f.strongest()]
    good = f.add_to()            # the decision's "add to" (next dollar above breakeven)
    margin, unclear = f.margin_holds(), f.margin_unclear()
    nt, nv = f.next_test(), f.need_variation()
    route = []
    if f.second_model():
        route.append(f.second_model_step("q.route_second"))
    if nt:
        route.append(t("q.route_test", article=rules.a_or_an(f.low(nt)), name=f.low(nt)))
    if nv:
        route.append(t("q.route_vary", names=f.lows(nv)))
    path_b = t("q.route", steps=join(route)) if route else None
    held = [t(f"q.{k}", names=f.lows(cs), n=len(cs))
            for k, cs in (("held_margin", margin), ("held_unclear", unclear)) if cs]
    if good:
        ask("q.more", "yes", seq(t("q.more_yes", names=f.lows(good), grades=join(sorted({f.grade[c] for c in good}))),
                                 *held))
    elif held:
        ask("q.more", "not_yet", seq(*held), t("q.held_path"))
    elif not f.graded:
        ask("q.more", "not_yet", t("q.more_ungraded", names=f.lows(strong), n=len(strong)),
            t("q.more_ungraded_path"))
    else:
        ask("q.more", "not_yet", t("q.more_no", names=f.lows(strong), n=len(strong)), path_b)
    # 4. Less budget?
    weak = f.below_be_everywhere()
    weak_ab = [c for c in weak if f.grade[c] in ("A", "B")]
    if weak_ab:
        ask("q.less", "yes", t("q.less_yes", names=f.lows(weak_ab)))
    elif weak:
        letters = sorted({f.grade[c] for c in weak} - {rules.NOT_GRADED})
        ask("q.less", "not_yet",
            t("q.less_no", names=f.lows(weak, most=3), n=len(weak), grades="some" if letters else "none",
              letters=join(letters, "or"), some_ungraded=any(f.grade[c] == rules.NOT_GRADED for c in weak)),
            t("q.less_path_ungraded" if not letters else "q.less_path_no_test" if f.no_test() else "q.less_path"))
    else:
        ask("q.less", "not_yet", t("q.less_none"),
            t("q.less_none_path_no_test" if f.no_test() else "q.less_none_path"))
    # 5. Test next?
    nx = f.next()
    if nt and not nx.checked:
        ask("q.next", "partly",
            seq(t("q.next_unchecked", name=f.lab(nt), share=fmt.pct(f.share[nt]), grade=f.grade[nt],
                  raises=f.raises(nt), why=nx.why_unchecked), f.no_revenue_note()), t("q.next_unchecked_path"))
    elif nt:
        d, waits = nx.design, nx.top != nt
        ask("q.next", "yes",
            seq(t("q.next_design", name=f.lab(nt), design=d.words, treated=d.treated, regions=d.regions,
                  article=d.chance_article, chance=d.chance, grade=f.grade[nt], raises=f.raises(nt)),
                t("q.next_confirms") if next_test.effect(f, nt) == next_test.CONFIRMS else "",
                t("q.next_matters", name=f.lab(nx.top), no_design=f.no_design(nx.top)) if waits else "",
                f.no_revenue_note(), f.chance_note()),
            seq(*nx.help) if waits and nx.help else None)
        if qs[-1]["path"]:
            qs[-1]["path_label"] = t("q.next_help", name=f.lab(nx.top).upper())
    elif nx.top:
        ask("q.next", "not_yet", seq(t("q.next_none", name=f.lab(nx.top), no_design=f.no_design(nx.top),
                                       others=len(nx.short) > 1), f.no_revenue_note(), f.chance_note()),
            seq(*nx.help) if nx.help else None)
        if qs[-1]["path"]:
            qs[-1]["path_label"] = t("q.next_help", name=f.lab(nx.top).upper())
    else:
        k = ("q.next_second" if f.only_second_model() else "q.next_no") if f.graded else "q.next_ungraded"
        ask("q.next", "not_yet", t(k), t(f"{k}_path"))
    yes = sum(q["a"].key == "answer.yes" for q in qs)
    head = (t("q.all_answered", n=len(qs)) if yes == len(qs) else
            t("q.count", yes=yes, n=len(qs), rest=len(qs) - yes))
    return Slide("questions", "business", t("q.kicker"), head, "questions.count_yes",
                 data={"questions": qs},
                 footnotes=[t("q.rules" if f.graded else "q.rules_ungraded")]
                 + _test_note(f) + f.robyn_note() + f.point_only_note())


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
                "head": t("top.drove", share=fmt.pct_range(min(f.total_share()), max(f.total_share())),
                          range=fmt.ratio_range(lo_r, hi_r), n=f.n),
                "sub": t("top.drove_sub", margin=rules.margin_label(inp.margin),
                         verdict={"pays back": "above", "below breakeven": "below",
                                  "around breakeven": "around"}[v])})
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
        sub = t("top.next_less" if max(m) < 1 else "top.next", range=fmt.ratio_range(min(m), max(m))) if m else ""
        out.append({"grade": g, "head": head, "sub": sub})
        used.add(c)
    weak = [c for c in f.below_revenue_in_most() if c not in used]
    if weak:
        g = max(f.grade[c] for c in weak)       # never an invented C (v0.12)
        out.append({"grade": g,
                    "head": t("top.weak", names=f.lows(weak), n=len(weak)),
                    "sub": t("top.weak_sub_no_test" if f.no_test() else "top.weak_sub")})
        used |= set(weak)
    x = _finding_unreadable(f)
    if x:
        cs, head, sub = x
        out.append({"grade": "D", "head": head, "sub": sub})
    spread = max(f.channels, key=lambda c: f.roi_hi[c] / max(f.roi_lo[c], 1e-9))
    if f.roi_hi[spread] > 3 * f.roi_lo[spread]:
        out.append({"grade": f.grade[spread],
                    "head": t("top.spread", name=f.lab(spread), lo=fmt.ratio(f.roi_lo[spread], 1),
                              hi=fmt.ratio(f.roi_hi[spread], 1)),
                    "sub": t("top.spread_sub")})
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
            k = "top.regions_differ"
            head = t(k, high=inp.region_label(hi_g), high_share=fmt.pct(shares[hi_g]),
                     low=inp.region_label(lo_g), low_share=fmt.pct(shares[lo_g]))
        else:
            k = "top.regions_alike"
            head = t(k, range=fmt.pct_range(shares[lo_g], shares[hi_g]))
        out.append({"grade": None, "head": head,
                    "sub": t(f"{k}_sub", model=ENGINE_LABEL.get(m.engine, m.engine))})
    grp = _correlated_group(f)
    if grp and len(grp) >= 2:
        out.append({"grade": None,
                    "head": t("top.together", names=f.lows(grp), level=fmt.index(CORR_FLAG, 1)),
                    "sub": t("top.together_sub", n=len(grp))})
    if inp.experiments:
        n = len(inp.experiments)
        aside = f.set_aside()
        rec = f.test_record()
        cant = len(f.cant_count_ids())
        used_n = n - len(aside)
        if cant:        # counted from the records: the channel's reason names the fault instead
            aside = [r["id"] for r in inp.experiments if r.get("exclude_from_calibration")]
            used_n = len({r["id"] for r in inp.experiments} & f.grade_test_ids())
        if f.graded:
            in_grades = rec is not None and rec["id"] in f.grade_test_ids()
            k = "top.tests_cant" if cant else "top.tests"
            out.append({"grade": None,
                        "head": t(k, n=n, used=used_n, aside=len(aside), **({"cant": cant} if cant else {})),
                        "sub": t(f"{k}_sub", name=f.lab(rec["channel"])) if in_grades else t(f"{k}_sub_none")})
        else:
            out.append({"grade": None, "head": t("top.tests_ungraded", n=n, aside=len(aside)),
                        "sub": t("top.tests_ungraded_sub")})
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
    head = t("top.headline", n=len(out))
    notes = (([rules.NOT_GRADED_FINDING_NOTE] if aggregate else [])
             + ([rules.NOT_GRADED_NOTE] if ungraded_channel else [])) if f.graded else []
    return Slide("top10", "business", t("top.kicker"), head, "top10.count", data={"findings": out},
                 footnotes=notes)


# ---- context

def _yname(y: str) -> str:
    """A year label mid-sentence: 2025, or "the 52 weeks to 22 Jun 2025"."""
    return y if y.isdigit() else t("year.mid", **y.params)


def _yshort(y: str) -> str:
    """A year label for an axis or a column: 2025, or "To 23 Jun 2025"."""
    return y if y.isdigit() else t("year.short", **y.params)


def _ynote(years: list[str]) -> list[str]:
    """The footnote that names 52-week years wherever they replace calendar years."""
    if all(y.isdigit() for y in years):
        return []
    return [t("year.note", years=join(years))]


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
        name = t("year.weeks", end=fmt.day(chunk[-1].date()))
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
    measured = context_columns(inp.run)
    ctx = {k: column for k, (column, _) in measured.items()}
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

    panels.append(bars(t("context.revenue"), rev))
    panels.append(bars(t("context.spend"), own))
    comp_ratio = None
    if ctx.get("competitor_spend"):
        comp = by_year[ctx["competitor_spend"]].sum()
        panels.append(bars(t("context.competitors"), comp))
        comp_ratio = float(comp.sum() / own.sum())
    wt = w[cfg["target_column"]]
    dcol = cfg["date_column"]

    def line(title, col, f_):
        """``f_`` writes the measure's values: an index, a share, or points."""
        s = (w[col] * wt).groupby(w[dcol]).sum() / wt.groupby(w[dcol]).sum()
        to_year = dict(zip(w[dcol], yr))
        yrs = s.index.map(lambda x: to_year.get(x)).to_numpy()
        first, last = float(s[yrs == years[0]].mean()), float(s[yrs == years[-1]].mean())
        lo, hi = float(s.min()), float(s.max())
        pad = (hi - lo) * 0.1 or abs(hi) * 0.05
        lo, hi = lo - pad, hi + pad
        ticks = [lo, (lo + hi) / 2, hi]
        return {"type": "line", "chart": "line", "title": title,
                "subtitle": [[t("context.from_to", a=f_(first), b=f_(last)), None]],
                "values": [float(v) for v in s.values], "ymin": lo, "ymax": hi,
                "yticks": [[v, f_(v)] for v in ticks],
                "x": [_yshort(y) for y in years],
                "xpos": [float(((yrs == y).nonzero()[0].mean()) / max(len(s) - 1, 1)) for y in years]}

    def percentage(key):
        """How the run file says the column is written: 0.78, or 78 (v0.12.2)."""
        return (lambda v: fmt.points(v, 0)) if measured.get(key, ("", ""))[1] == "percent" else fmt.pct

    # Awareness is in percentage points already; its ends are read at two
    # decimals before they are rounded to whole points.
    for key, f_ in (("price", fmt.index), ("availability", percentage("availability")),
                    ("distribution", percentage("distribution")),
                    ("awareness", lambda v: fmt.points(fmt.half_up(v, 2), 0))):
        if ctx.get(key):
            panels.append(line(t(f"context.{key}"), ctx[key], f_))
    growth = float(rev[years[-1]] / rev[years[0]] - 1)
    ctrls = set(cfg.get("control_columns") or [])
    accounted = [t(f"driver.{k}") for k in ("price", "availability", "distribution", "competitor_spend")
                 if ctx.get(k) and ctx[k] in ctrls]
    averaged = [t(f"driver.{k}") for k in ("price", "availability", "distribution", "awareness") if ctx.get(k)]
    # No spend of the business's own: no ratio to competitors' (v0.12).
    compared = bool(comp_ratio) and math.isfinite(comp_ratio)
    head = t("context.headline", change=fmt.pct(abs(growth)), **{"from": _yname(years[0]), "to": _yname(years[-1])},
             move="flat" if fmt.half_up(abs(growth) * 100) == 0 else "up" if growth >= 0 else "down",
             competitors=compared, times=fmt.times(comp_ratio) if compared else "",
             accounted=bool(accounted), drivers=join(accounted + [t("driver.seasonality")]))
    return Slide("context", "business", t("context.kicker"), head, "context.growth_and_controls",
                 data={"panels": panels}, footnotes=[t("context.footnote_named", measures=join(averaged), n=len(averaged))
                                                      if ctx.get("distribution") else t("context.footnote")]
                 + _ynote(years))


def why_changed(f: Facts) -> Slide:
    """Slide 7. Until the stage 2 driver export passes its validation, the
    layout shows example values under the banner, and the headline makes no
    claim about this business."""
    steps = [["last_year", 100.0, "total"], ["media", 4.1, "step"], ["price", -2.4, "step"],
             ["promotion", -2.6, "step"], ["availability", 6.2, "step"], ["distribution", 1.4, "step"],
             ["competitors", -3.9, "step"], ["weather", -0.8, "step"], ["brand", 2.3, "step"],
             ["season", 1.6, "step"], ["this_year", 105.9, "total"]]
    return Slide(
        "waterfall", "business", t("why_changed.kicker"), t("why_changed.headline"), "why_changed.illustrative",
        data={"chart": "waterfall",
              "steps": [{"label": t(f"why_changed.{s[0]}"), "value": s[1], "kind": s[2],
                         "text": fmt.index(s[1], 1) if s[2] == "total" else fmt.signed_index(s[1], 1)}
                        for s in steps],
              "notes": [[t(f"why_changed.{k}"), t(f"why_changed.{k}_text")]
                        for k in ("built", "ranges", "grades", "status")]},
        banner=t("why_changed.banner"))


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
    rows.append({"channel": t("invest.total"), "values": [fmt.compact(float(tot[y])) for y in years],
                 "change": ([fmt.change(float(tot[last] / tot[prev] - 1)),
                             "up" if tot[last] >= tot[prev] else "down"] if prev is not None else ["", None]),
                 "mix": fmt.pct(1), "total": True})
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
    start, end = fmt.compact(float(tot[first])), fmt.compact(float(tot[last]))
    span = {"from": _yname(first), "to": _yname(last)}
    if len(years) == 1:
        head = t("invest.one_year", amount=end, year=_yname(last))
    elif flat:
        head = t("invest.flat", amount=end, **span)
    elif peak != last and peak != first:
        move = float(tot[last] / tot[peak] - 1)
        head = t("invest.peak", start=start, peak=fmt.compact(float(tot[peak])), peak_year=_yname(peak),
                 eased=move < 0, change=fmt.pct(abs(move)), year=_yname(last))
    else:
        head = t("invest.trend", rose=float(tot[last] / tot[first] - 1) >= 0, start=start, end=end, **span)
    head = sentence(head, t("invest.top", names=f.lows(top2), n=len(top2), share=fmt.pct(share2)))
    return Slide("investment", "business", t("invest.kicker"), head, "investment.peak_and_top2",
                 data={"columns": [t("invest.channel")] + [_yshort(y) for y in years] +
                                  ([t("invest.versus", year=prev) if prev.isdigit() else t("invest.change")]
                                   if prev is not None else []) +
                                  [t("invest.mix_year", year=last) if last.isdigit() else t("invest.mix_latest")],
                       "rows": rows, "stack": stack},
                 footnotes=[t("invest.footnote", currency=inp.currency or "none")] + _ynote(years))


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
        parts.append(rules.grade_clause([(f.lab(c), f.grade[c]) for c in above], "clears_every"))
    if below:
        if len(below) > 3:
            graded = [f.grade[c] for c in below if f.grade[c] != rules.NOT_GRADED]
            best = min(graded) if graded else None
            cl = t("returns.short_many", n=len(below), name=f.low(below[0]),
                   best="none" if not graded else best if best in ("C", "D") else "any")
        else:
            cl = rules.grade_clause([(f.low(c) if parts else f.lab(c), f.grade[c]) for c in below], "short_every")
        parts.append(cl)
    head = sentence(*parts) if parts else t("returns.neither")
    clipped = [f.lab(c) for c in f.channels if f.roi_hi[c] > xmax]
    return Slide("returns", "business", t("returns.kicker"), head, "returns.breakeven_every_model",
                 data={"chart": "range_rows", "rows": rows, "xmax": xmax,
                       "xticks": [[v, fmt.ratio(v, 0)] for v in _axis_ticks(xmax)],
                       "revenue_be": [1.0, t("returns.revenue_breakeven", value=fmt.index(1, 1))],
                       "profit_be": [f.be, t("returns.profit_breakeven", value=fmt.ratio(f.be),
                                             margin=fmt.pct(inp.margin))],
                       "legend": [[ENGINE_LABEL.get(m.engine, m.engine), ENGINE_COLOUR.get(m.engine, "#64748B")]
                                  for m in f.models],
                       "grade_legend": ([[g, rules.GRADE_NAME[g]] for g in "ABCD"] if f.graded
                                        else [[rules.NOT_GRADED, rules.GRADE_NAME[rules.NOT_GRADED]]])},
                 footnotes=[seq(t("returns.footnote"), t("returns.footnote_cut", value=fmt.ratio(xmax, 0),
                                                         names=join(clipped)) if clipped else "")]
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
    head = t("map.same" if big == best else "map.headline", below=f.roi_mid[big] < f.be,
             size="small" if pos < 1 / 3 else "mid" if pos < 2 / 3 else "large")
    xmax = max(f.spend.values()) * 1.15
    step = 10 ** math.floor(math.log10(xmax / 4))
    step = next(s * step for s in (1, 2, 4, 5, 10) if xmax / (s * step) <= 5)
    xt = [i * step for i in range(int(xmax // step) + 1)]
    # The reference's 0.3-14 range, widened when a channel's middle value falls outside it.
    ylo = min(0.3, min(f.roi_mid.values()) / 1.6)
    yhi = max(14.0, max(f.roi_mid.values()) * 1.6)
    so = []
    if f.grade[best] not in ("A", "B"):
        so.append(t("map.best_above", name=f.lab(best)))
    if f.roi_mid[big] < f.be:
        so.append(t("map.big_below", name=f.lab(big), share=fmt.pct(f.share[big])))
    if len(so) == 2:
        so.append(t("map.both"))
    return Slide("map", "business", t("map.kicker"), head, "map.largest_vs_best",
                 data={"chart": "bubble_log_y", "points": pts, "be": f.be,
                       "yticks": [[v, fmt.ratio(v, 1 if v < 1 or v == 2.5 else 0)]
                                  for v in (0.1, 0.2, 0.5, 1, f.be, 5, 10, 20, 50) if ylo <= v <= yhi],
                       "ymin": ylo, "ymax": yhi, "xmax": xt[-1] if xt[-1] >= max(f.spend.values()) else xmax,
                       "xticks": [[v, fmt.tick(v) if v else "0"] for v in xt],
                       "xlabel": t("map.xlabel", unit=fmt.unit(f.inp.currency)), "ylabel": t("map.ylabel"),
                       "side": [[t("map.read"), t("map.read_text")],
                                ["", t("map.faded" if f.graded else "map.faded_ungraded")],
                                [t("map.so_what"), seq(*so)]]},
                 footnotes=[t("map.footnote", be=fmt.ratio(f.be), margin=rules.margin_label(f.inp.margin))])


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
        return agreement_clause(v, f.lows(cs), len(cs), who)
    if dis:
        head = t("diverge.disagree", clause=clause("disagree", dis), n=len(dis))
    elif by_engine:
        apart_ = [clause("outlier", cs, e) for e, cs in by_engine.items()]
        head = (sentence(*apart_, clause("agree", agree)) if agree else
                t("diverge.apart", clause=seq(*apart_, sep=formats()["clause_break"])))
    elif all(verdicts[c] is None for c in f.channels):
        # v0.12: the agreement check never ran (no grades); it said "too wide".
        head = t("diverge.not_compared" if f.graded else "diverge.not_graded")
    elif agree:
        not_run = [c for c in f.channels if verdicts[c] is None]
        head = sentence(clause("agree", agree),
                        t("diverge.rest_not_run", names=f.lows(not_run), n=len(not_run)) if not_run
                        else t("diverge.rest"))
    else:
        head = t("diverge.inconclusive")
    blind = [c for c in f.channels if any(
        (((m.get("channels") or {}).get(c) or {}).get("shared_blind_spot"))
        for m in ((f.inp.grades or {}).get("models") or {}).values())]
    side = [[t("diverge.why"), t("diverge.why_text")],
            [t("diverge.proof"), t("diverge.proof_text", flagged=bool(blind), names=f.lows(blind),
                                   second=f.only_second_model())]]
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
            data_notes.append(seq(t("diverge.data_changed", model=label,
                                    # the analyst's own English, and marked so
                                    changes=t("dash.own_words",
                                              text=seq(*p.changes, sep=formats()["clause_break"]))),
                                  "" if p.checked else t("diverge.data_unchecked")))
        elif d is not None:     # the check failed: say so, never stay silent (v0.12)
            data_notes.append(t("diverge.data_rebuilt" if d.problem is None else "diverge.data_unconfirmed",
                                model=label))
    return Slide("diverge", "business", t("diverge.kicker"), head, "diverge.agreement_rule",
                 data={"chart": "dot_log_x", "rows": rows,
                       "xticks": [[v, fmt.ratio(v, 0 if v >= 1 else 1)] for v in ticks],
                       "xmin": 0.3, "xmax": 40.0, "xlabel": t("diverge.xlabel"),
                       "legend": [[ENGINE_LABEL.get(m.engine, m.engine), ENGINE_COLOUR.get(m.engine, "#64748B")]
                                  for m in f.models],
                       "side": side},
                 footnotes=[t("diverge.footnote", apart=bool(apart)) if f.graded else
                            t("diverge.footnote_ungraded")]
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
                       "today_label": t("curves.today", amount=fmt.compact(cur)),
                       "xticks": [[0, "0"], [xmax / 2, fmt.tick(xmax / 2)], [xmax, fmt.tick(xmax)]],
                       "yticks": [[0, "0"], [ymax * 1.05 / 2, fmt.tick(ymax * 1.05 / 2)],
                                  [ymax * 1.05, fmt.tick(ymax * 1.05)]],
                       "note": emphasis(t("curves.note", next=fmt.ratio_range(min(mr), max(mr)) if mr else fmt.na(),
                                          average=fmt.ratio_range(min(rr), max(rr))))})
    mb, mg = median(f.mroi[best]), median(f.mroi[big])
    head = t("curves.headline", best=f.low(best), best_return=fmt.dollars_or_cents(mb), two=big != best,
             tag=f" {rules.grade_tag('D')}" if f.grade[best] == "D" else "",
             largest=f.low(big), largest_return=fmt.dollars_or_cents(mg))
    return Slide("curves", "business", t("curves.kicker"), head, "curves.next_dollar",
                 data={"panels": panels, "xlabel": t("curves.xlabel"),
                       "legend": [[ENGINE_LABEL.get(m.engine, m.engine), ENGINE_COLOUR.get(m.engine, "#64748B")]
                                  for m in f.models]},
                 footnotes=[t("curves.footnote")])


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
    said = {"name": f.low(rec["channel"]), "region": region}
    if p and p["ci"]:
        lo, hi = p["ci"]
        side = t("exp.side_below" if hi < 0 else "exp.side_above" if lo > 0 else "exp.side_zero")
        head = (t("exp.headline", fell=p["estimate"] < 0, size=p["size"], dark=go_dark, **said)
                if p["excludes_zero"] else t("exp.zero", **said))
    else:
        side, head = "", t("exp.registered", **said)
    drift = ((inp.readout_checks or {}).get("tests") or {}).get(rec["id"], {}).get("pre_gap_drift_pct")
    caveat = []
    if flag:
        caveat.append(t("exp.flagged") if drift is None else
                      t("exp.flagged_drift", drift=fmt.points(abs(drift), 1)))
    if p and p["ci"]:       # a range that includes zero doesn't confirm the direction either (v0.12)
        caveat.append(t("exp.wide" if p["excludes_zero"] else "exp.no_direction"))
    extra = (rec.get("measured_weeks") or rec["weeks"]) - rec["weeks"]
    nt = f.next_test()
    card2 = None
    if nt:
        nx = f.next()
        d_ = nx.design
        if d_:
            heading = (t("exp.heading_pause", design=d_.words, name=f.low(nt)) if d_.kind == "go_dark" else
                       t("exp.heading_double", name=f.low(nt), weeks=d_.weeks))
            how = seq(t("exp.how_design", treated=d_.treated, regions=d_.regions, article=d_.chance_article,
                        chance=d_.chance, alarms=d_.alarms, windows=_windows(d_)), _few(d_),
                      f.no_revenue_note(), f.chance_note())
        else:
            heading = t("exp.heading_test", name=f.low(nt))
            how = seq(t("exp.how_unchecked", why=nx.why_unchecked), f.no_revenue_note())
        last = ([t("exp.not_yet"), t("q.next_matters", name=f.low(nx.top), no_design=f.no_design(nx.top))]
                if nx.top != nt else [t("exp.first"), t("ans.stop", text=f.raises(nt))])
        card2 = {"title": t("exp.next_title", name=f.lab(nt).upper()),
                 "heading": heading,
                 "bullets": [[t("exp.why"), t("exp.why_text", share=fmt.pct(f.share[nt]), grade=f.grade[nt],
                                              where="below" if f.roi_hi[nt] < f.be else
                                              "above" if f.roi_lo[nt] > f.be else "both")],
                             [t("exp.how"), how], last],
                 "ifs": [[t("exp.if_low", be=fmt.ratio(f.be)), t("exp.if_low_text")],
                         [t("exp.if_high"), t("exp.if_high_text")]]}
    elif f.graded and f.next().top:
        nx = f.next()
        low = f.low(nx.top)
        bullets = [[t("exp.none_why"), seq(t("ans.stop", text=f.no_design(nx.top)), f.no_revenue_note(),
                                          f.chance_note(nx.top))]]
        if nx.few:
            gap, limit, smaller = nx.few
            bullets += [[t("exp.none_limit"), seq(limit, gap)], [t("exp.none_try"), smaller]]
            if rest := nx.help[len(nx.few):]:      # what the design tool's figures say
                bullets.append([t("exp.none_checked"), seq(*rest)])
        elif nx.help:
            bullets.append([t("exp.none_help"), seq(*nx.help)])
        card2 = {"title": t("exp.none_title"),
                 "heading": t("exp.none_heading", article=rules.a_or_an(low), name=low),
                 "bullets": bullets, "ifs": []}
    from datetime import date

    def d(s):
        return fmt.day(date.fromisoformat(s))
    method = inp.written(((rec.get("lift") or {}).get("method") or "").split(" (")[0])
    return Slide("experiments", "business", t("exp.kicker"), head, "experiments.readout_sign",
                 data={"done": {"title": t("exp.done", name=ch.upper(), dark=go_dark),
                                "regions": [[inp.region_label(g_), t("exp.paused" if go_dark else "exp.raised", name=ch)]
                                            for g_ in treat] +
                                           [[inp.region_label(g_), t("exp.control")] for g_ in rec["geos"]["control"]],
                                "start": d(rec["start_date"]),
                                "end": t("exp.end", date=d(rec["end_date"]), extra=extra),
                                "lift": p["text"] if p else "",
                                "lift_text": t("exp.versus", region=region),
                                "range": p["range"] if p else "",
                                "range_text": side,
                                "note": seq(*caveat)},
                       "next": card2},
                 footnotes=[t("exp.readout", method=method)] if method else [])


def roadmap(f: Facts) -> Slide:
    nx = f.next()
    nt = nx.channel
    nv = f.need_variation()
    tests = next_test.order(f)
    off_peak = f.off_peak()
    s1, s2, s3 = [], [], []
    if not f.graded:
        s1.append(t("road.grade"))
    second_model = f.second_model_first()
    if f.second_model():
        s1.append(f.second_model_step("road.second_model"))
    if nt:
        # A channel whose test on record can't count gets a new one.
        again = ROUTE_RETEST in f.routes(nt)
        s1.append(t("road.test", new=again, name=f.lab(nt)) if nx.design else
                  t("road.design", new=again, name=f.low(nt)))
    if nv:
        s1.append(t("road.bursts", names=f.lows(nv)))
    s1.append(t("road.margin"))
    s2.append(t("road.refit", models=fmt.all_count(f.n, "model"), test=bool(nt)))
    if off_peak:
        s2.append(t("road.off_peak", names=f.lows(off_peak)))
    second = [c for c in tests if c != nt][:1]
    # A channel whose test on record can't count gets a new one (approved 2026-12-22).
    new = bool(second) and ROUTE_RETEST in f.routes(second[0])
    target = fmt.pct(TARGET_ASSURANCE)
    if second and second[0] in nx.short:
        # Tried, and no design reads it: a stronger one comes first.
        low = f.low(second[0])
        s2.append(t("road.look", article=rules.a_or_an(low), name=low, target=target))
        s3.append(t("road.run_if", name=low))
    elif second:
        s2.append(t("road.design", new=new, name=f.low(second[0])))
        s3.append(t("road.run", new=new, name=f.low(second[0]), target=target))
    elif not f.no_test():
        s3.append(t("road.second"))
    s3.append(t("road.scenarios" if f.graded else "road.scenarios_ungraded"))
    s3.append(t("road.quarterly"))
    d_ = sum(f.grade[c] == "D" for c in nv)
    if not f.graded:
        first = [t("road.aim_graded"), t("road.aim_read") if nt else ""]
    else:
        # A test on a channel already at A or B settles its return; it
        # raises no grade (v0.12.2: "Aim: TV B → B"). A channel with no
        # grade gets one, never "– → B".
        g_nt = f.grade[nt] if nt else None
        # With no test to run, no aim names one (2026-12-24: E's read "first
        # test read").
        k = "grade" if g_nt in ("C", "D") else "confirm" if g_nt in ("A", "B") else "channel"
        first = [t(f"road.aim_{k}", name=f.low(nt), grade=g_nt) if nt else
                 t("road.aim_compared") if second_model else "" if d_ else t("road.aim_margin"),
                 t("road.aim_unlock", n=d_) if d_ else ""]
    then = (t("road.aim_design", target=target) if not nt and second else
            t("road.aim_agreed" if second_model else "road.aim_new_data" if f.no_test() else "road.aim_decisions"))
    aims = [seq(*first, sep=formats()["clause_break"]), then, t("road.aim_most")]
    return Slide("roadmap", "business", t("road.kicker"), t("road.headline"), "roadmap.fixed_steps",
                 data={"steps": [{"n": str(i), "when": t(f"road.when_{i}"), "items": items,
                                  "aim": t("road.aim", aim=aim)}
                                 for i, (items, aim) in enumerate(zip((s1, s2, s3), aims), 1)],
                       "note": t("road.note")})


BUILDERS = [cover, agenda, executive, questions, top10, context, why_changed, investment, returns,
            investment_map, diverge, curves, experiments, roadmap]


def no_results(inp: Inputs) -> list[Slide]:
    """When no model passes the shared health standard: a cover and one
    slide saying so, with no return, ROI or revenue figure anywhere."""
    wl = inp.run.get("white_label") or {}
    n = len(inp.left_out)
    cover_ = Slide("cover", "business", t("cover.kicker"), t("none.headline"), "cover.no_model_passes",
                   data={"agency": wl.get("agency") or "", "client": wl.get("client") or inp.run["client"],
                         "eyebrow": t("none.eyebrow"),
                         "title": [emphasis(t("none.line_1")), emphasis(t("none.line_2"))],
                         "subtitle": t("none.subtitle"),
                         "meta": t("cover.period", period=inp.run.get("period_label", ""))}, dark=True)
    rows = [{"q": k, "a": t("answer.not_yet"), "text": t("none.fails"),
             "path": t("none.refit_regions" if regions.failed((inp.left_out_health.get(k) or {}).get("health"))
                       else "none.refit")} for k in inp.left_out]
    notice = Slide("questions", "business", t("exec.kicker"), t("none.notice", n=n), "exec.no_model_passes",
                   data={"questions": rows}, footnotes=[t("none.footnote")])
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
