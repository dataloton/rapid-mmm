"""Which test the report names next (docs/DECISIONS.md, 2026-12-23): a grade
the test would raise, a budget decision it would change, weighted by spend,
and only a design that reaches the design tool's own targets.

The old rule named the biggest-spending channel: business F's report said
"Test TV" while the test that mattered was paid search's, which no design
can read.
"""

from __future__ import annotations

import copy
import dataclasses
import random
from pathlib import Path
from types import SimpleNamespace

import pytest

pytest.importorskip("pandas")

from rapid_mmm import design, grades, i18n  # noqa: E402
from rapid_mmm.report import appendix, business, draw, fmt, next_test  # noqa: E402
from rapid_mmm.report.data import load  # noqa: E402
from rapid_mmm.report.model import texts  # noqa: E402

DATA = Path(__file__).resolve().parents[1] / "data"
RUNS = {"c": DATA / "business_c" / "report_2026-12-14.json", "d": DATA / "business_d" / "report.json",
        "e": DATA / "business_e" / "report.json", "f": DATA / "business_f" / "report_2026-12-23.json"}
TEST = "Run a geo test on {}."
REFIT = "Refit with longer sampling."
VARY = "Vary its spend more (by region or over time), or run a test."


@pytest.fixture(scope="module")
def facts():
    """Each run's facts. "e*" is business E with the balance limit lifted:
    since 2026-12-24 E's own regions rule its test out, and its TV pause is
    the only sample design with flights, a past test and few past windows."""
    made = {}

    def get(b):
        if b not in made:
            made[b] = business.Facts(load(RUNS[b[0]]))
            if b == "e*":
                with pytest.MonkeyPatch.context() as m:
                    m.setattr(next_test, "SMD_POOR", 9.0)
                    made[b].next()
        return made[b]
    return get


def _all(slide):
    return " ".join(texts(slide))


def _question(f):
    return next(q for q in business.questions(f).data["questions"] if q["q"] == "What should we test next?")


# ------------------------------------------------- 1. what a test would raise

@pytest.mark.parametrize("raise_grade,raises,only", [
    ({"action": TEST.format("tv"), "also_needed": []}, True, True),
    ({"action": grades.FIX_SETTLE, "also_needed": [TEST.format("tv")]}, True, True),
    ({"action": REFIT, "also_needed": [TEST.format("tv")]}, True, False),
    ({"action": VARY, "also_needed": []}, True, False),
    ({"action": REFIT, "also_needed": []}, False, False),
    ({"action": grades.FIX_DATA, "also_needed": [TEST.format("tv")]}, False, False),
    ({"action": None, "also_needed": []}, False, False),
    ({"action": "run a test", "also_needed": []}, True, True),          # a grades.json before 0.12.1
])
def test_a_test_raises_a_grade_only_when_it_is_one_of_the_steps(raise_grade, raises, only):
    assert grades.test_raises(raise_grade, "tv") is raises
    assert grades.only_a_test_raises(raise_grade, "tv") is only


# ------------------------------------------------- 2. which channel matters most

def _stub(rows, mroi=(2.0, 2.1)):
    """rows: channel -> (grade, share, state), state one of the decision's
    lists: add, cut, margin, unclear, mid. ``mroi``: each model's next-dollar
    return, against a breakeven of 2.5."""
    def those(*states):
        return [c for c, r in rows.items() if r[2] in states]
    return SimpleNamespace(
        channels=list(rows), grade={c: r[0] for c, r in rows.items()}, share={c: r[1] for c, r in rows.items()},
        add_to=lambda: those("add"), below_be_everywhere=lambda: those("cut"),
        margin_holds=lambda: those("margin"), margin_unclear=lambda: those("unclear"), be=2.5,
        inp=SimpleNamespace(per_model=lambda c, k: list(mroi),
                            headline=lambda c: {"raise_grade": {"action": TEST.format(c), "also_needed": []}}))


def test_a_changed_decision_comes_before_spend_and_spend_breaks_the_tie():
    f = _stub({"tv": ("B", .45, "margin"), "social": ("B", .20, "cut"), "olv": ("B", .15, "mid"),
               "search": ("C", .10, "add"), "audio": ("D", .06, "cut"), "crm": ("A", .04, "add")})
    assert next_test.order(f) == ["olv", "search", "audio", "social", "tv"]


def test_a_hold_one_model_disputes_is_a_decision_a_test_can_change():
    rows = {"tv": ("B", .45, "margin"), "social": ("B", .20, "cut")}
    assert next_test.order(_stub(rows)) == ["social", "tv"]
    assert next_test.order(_stub(rows, mroi=(2.1, 3.0, 3.1))) == ["tv", "social"]


# ------------------------------------------------- 3 and 4. designs, on the four businesses

def _panel(on, n=60):
    return SimpleNamespace(n_weeks=n, on_air_weeks=lambda c: list(on))


def test_a_flighted_channel_is_sized_on_its_best_timed_weeks_of_the_last_year():
    # Weeks 0-7 are more than a year back; 20-25 and 40-45 tie, so the later one.
    p = _panel([*range(0, 8), *range(20, 26), *range(40, 46)])
    assert next_test.calendar(p, "tv", 8) == [True] * 6 + [False] * 2
    assert next_test.calendar(p, "tv", 6) == [True] * 6
    assert next_test.calendar(_panel(range(60)), "tv", 8) is None      # on air every week
    assert not any(next_test.calendar(_panel(range(0, 5)), "tv", 8))   # off air all year


def test_the_report_repeats_the_design_tools_warnings(facts):
    """E's TV runs in flights and had a test in the matching weeks; F's TV
    was never off."""
    e, tv = (" ".join(business.questions(facts(b)).footnotes) for b in ("e*", "f"))
    assert "Timed to its flights, 17 of the 20 weeks are on air." in e
    assert "A past test ran in the weeks that match the regions" in e
    assert "TV was never off" in tv and "on air" not in tv


def _fake(rates):
    """A stand-in for ``next_test.run``: (kind, weeks) -> (assurance, false alarms)."""
    def run(models, data, tests, c, kind, weeks, geo_multiple=1, geos=None):
        r = rates.get((kind, weeks))
        return next_test.Design(kind, weeks, *r, 6, 6, 12) if r else None
    return run


@pytest.mark.parametrize("rates,said,path", [
    ({("go_dark", 20): (.60, .03), ("go_dark", 26): (.85, .074)},
     "reaches the 80% target within the 5% false-alarm limit: the closest, a 20-week pause, has 60%",
     "A 26-week pause gets 85%, but with 7.4% false alarms against a limit of 5%."),
    ({("go_dark", 20): (.85, .0503)},
     "stays within the 5% false-alarm limit: the closest, a 20-week pause, has 5.03%", None),
    ({}, "no design tried can be checked against this history", None),
    ({("scale_up", 26): (.10, .02)}, "the closest, a 26-week test at double the spend, has 10%",
     "No longer test, doubled spend or larger set of regions tried gets there either."),
])
def test_what_the_slide_says_when_no_design_is_good_enough(facts, monkeypatch, rates, said, path):
    f = business.Facts(facts("f").inp)
    monkeypatch.setattr(next_test, "run", _fake(rates))
    q = _question(f)
    assert q["a"] == "Not yet" and said in q["text"]
    if path:
        assert path in q["path"]


def test_a_heavy_up_can_be_the_design(facts, monkeypatch):
    f = business.Facts(facts("f").inp)
    monkeypatch.setattr(next_test, "run", _fake({("scale_up", 12): (.85, .03)}))
    assert f.next().channel == f.next().top == "search"
    assert "a 12-week test at double the spend in 6 of 12 regions has an 85% chance" in _question(f)["text"]


def test_twice_as_many_regions_shrinks_only_the_noise(facts):
    """Against the tool's own rates, read with its noise divided by the root
    of two by hand."""
    import math

    from rapid_mmm import placebo
    f = facts("f")
    p, _ = next_test.panel(f.inp, f.channels)
    models = {k: m.results for k, m in f.inp.models.items()}
    seen = []
    real = placebo.operating_characteristics

    def spy(theta, sds, effect, *a, **k):
        seen.append((list(theta), list(sds), list(effect), a, k))
        return real(theta, sds, effect, *a, **k)
    with pytest.MonkeyPatch.context() as m:
        m.setattr(placebo, "operating_characteristics", spy)
        next_test.run(models, p, f.inp.experiments, "search", "go_dark", 20)
        twice = next_test.run(models, p, f.inp.experiments, "search", "go_dark", 20, 2)
    theta, sds, effect, a, k = seen[0]
    by_hand = real([x / math.sqrt(2) for x in theta], [x / math.sqrt(2) for x in sds], effect, *a, **k)
    assert twice.assurance == pytest.approx(by_hand["assurance"], abs=1e-9)
    assert twice.false_alarm == pytest.approx(by_hand["false_positive_rate"], abs=1e-9)


@pytest.mark.parametrize("b,top,pick,kind,weeks", [
    ("c", "tv", "tv", "go_dark", 8), ("d", "tv", "search", "go_dark", 8),
    ("e*", "streaming_video", "tv", "go_dark", 20), ("f", "search", "tv", "go_dark", 20)])
def test_the_choice_on_each_business(facts, b, top, pick, kind, weeks):
    n = facts(b).next()
    assert (n.top, n.channel, n.design.kind, n.design.weeks) == (top, pick, kind, weeks)
    assert n.design.assurance >= design.TARGET_ASSURANCE and n.design.false_alarm <= design.MAX_FPR
    assert (n.closest is None) is (top == pick)
    if n.closest:
        assert not n.closest.meets


@pytest.mark.parametrize("b", ["d", "f"])
def test_the_figures_are_the_design_tools_own(facts, b):
    """Read again with the tool's defaults, on a panel this test loads."""
    from rapid_mmm import placebo
    from rapid_mmm.geo_data import load_workspace_panel
    f = facts(b)
    n = f.next()
    placebo._null.cache_clear()             # so the second read shares nothing with the first
    panel = load_workspace_panel(RUNS[b].parent, {"MMM_GEO_DATA": ""})
    for ch, d in ((n.channel, n.design), (n.top, n.closest)):
        got = design.design_experiment({k: m.results for k, m in f.inp.models.items()}, panel, design=d.kind,
                                       channel=ch, weeks=d.weeks, other_tests=f.inp.experiments,
                                       planned_on_air=next_test.calendar(panel, ch, d.weeks))
        oc = got["reliability"]["operating_characteristics"]
        assert (d.assurance, d.false_alarm) == (oc["assurance"], oc["false_positive_rate"])
        assert d.windows == got["reliability"]["effective_windows"]
        assert (d.treated, d.regions) == (len(got["geos"]["treatment"]), len(panel.geos))


def test_no_test_is_recommended_when_no_design_reaches_the_target(facts, monkeypatch):
    f = business.Facts(facts("f").inp)
    weak = next_test.Design("go_dark", 16, 0.41, 0.03, 6, 6, 12)
    monkeypatch.setattr(next_test, "run", lambda *a, **k: weak)
    n = f.next()
    assert (n.top, n.channel, n.design) == ("search", None, None)
    q = _question(f)
    assert q["a"] == "Not yet"
    assert "41%" in q["text"]
    decision = business.executive(f).data["decision"]["steps"]
    assert not any(s.startswith("Test ") for s in decision), decision
    road = _all(business.roadmap(f))
    assert "test in matched regions" not in road and "with the new data" in road


def test_with_no_step_a_test_can_replace_the_slide_promises_none(facts, monkeypatch):
    f = business.Facts(facts("f").inp)
    monkeypatch.setattr(next_test, "order", lambda f: [])
    q = _question(f)
    assert (q["a"], q["path"]) == ("Not yet", "Each channel's own next step comes first.")


def test_too_few_regions_is_never_a_test_to_run(facts, monkeypatch):
    monkeypatch.setattr(next_test, "MIN_REGIONS", 13)
    f = business.Facts(facts("f").inp)
    assert "a test needs at least 13 regions" in _question(f)["text"]
    steps = business.executive(f).data["decision"]["steps"]
    assert "Size a paid search test before funding it." in steps
    assert not any(s.startswith("Test ") for s in steps)
    assert "test in matched regions" not in _all(business.roadmap(f))


@pytest.mark.parametrize("step", ["ans.act.check_test", "ans.act.clean_rerun", "ans.act.set_aside"])
def test_a_first_step_that_is_a_test_isnt_followed_by_another(facts, monkeypatch, step):
    from rapid_mmm.i18n import seq, t
    f = business.Facts(facts("f").inp)
    monkeypatch.setattr(grades, "only_a_test_raises", lambda *a: False)
    monkeypatch.setattr(f, "first_step", lambda c: SimpleNamespace(
        key="@seq", params={"items": [SimpleNamespace(key=step)]}))
    assert f.raises("tv") == "a test is the first step to raise its grade"


@pytest.mark.parametrize("missing", ["weekly", "config"])
def test_an_unchecked_design_says_so(facts, missing):
    inp = copy.copy(facts("f").inp)
    setattr(inp, missing, None)
    f = business.Facts(inp)
    n = f.next()
    assert (n.channel, n.design, n.checked) == ("search", None, False)
    assert "hasn't been checked" in _question(f)["text"]


# ------------------------------------------------- 5. what the slides say

def test_f_says_search_matters_most_and_cant_be_read(facts):
    f = facts("f")
    q = _question(f)
    said = q["text"] + " " + (q["path"] or "")
    assert q["text"].startswith("TV: a 20-week pause in 6 of 12 regions has an 82% chance of a clear answer")
    assert "Paid search matters more, but no design tried reaches the 80% target" in said
    assert "closest, a 20-week pause, has 49%" in said
    assert "Twice as many regions would bring a 20-week pause to about 72%, still short." in said
    assert "A 26-week pause gets 60%, but with 7.4% false alarms against a limit of 5%." in said
    assert "Doubling the spend instead of pausing it gets at most" in said
    assert q["path_label"] == "WHAT WOULD HELP PAID SEARCH"
    # Every model holds TV, so its test changes no decision, and the slide says that.
    assert "The test would confirm its return, not change the plan to hold it." in said
    assert any("five separate past windows" in n for n in business.questions(f).footnotes)


@pytest.mark.parametrize("b,lang", [("c", "en"), ("d", "en"), ("e", "en"), ("f", "en"), ("d", "fr"), ("e", "fr"),
                                    ("f", "fr")])
def test_the_slides_that_name_a_test_end_above_the_footer(b, lang):
    """The next test's answer is the longest text on these pages: it ran off
    business F's questions slide, and F's French summary slide."""
    from rapid_mmm import i18n
    from rapid_mmm.report.draw import FOOTER_LINE, lay_out
    with i18n.use(lang):
        inp = load(RUNS[b])
    with i18n.use(lang, inp.currency):
        f = business.Facts(inp)
        slides = [s for s in (business.executive(f), business.questions(f), business.experiments(f),
                              business.roadmap(f)) if s]
        assert len(slides) == (4 if b == "e" else 3)          # only E has a test on record
        for s in slides:                                      # built alone, so with an empty footer
            low = [p["s"] for p in lay_out(s) if p["t"] == "text" and p["s"] and p["y"] > FOOTER_LINE]
            assert low == [], (s.kind, low)


def test_a_miss_never_rounds_up_to_the_target_and_nothing_is_certain():
    d = next_test.Design("go_dark", 8, 0.7995, 0.01, 9, 8, 16)
    assert (d.meets, d.chance, d.words) == (False, "80.0%", "an 8-week pause")
    assert next_test.Design("go_dark", 8, 0.9993, 0.0, 9, 8, 16).chance == "99%"


def test_the_only_way_line_follows_the_channels_steps(facts):
    """D's search starts with a backtest and may be varied instead; C's TV
    needs only a test."""
    assert "a test is the only way to raise its grade" in _question(facts("c"))["text"]
    for b in ("d", "e*"):
        said = _all(business.questions(facts(b)))
        assert "only way" not in said
        assert "first step is to refit leaving out the last weeks" in said and "the test comes after" in said


@pytest.mark.parametrize("b", ["c", "d", "e*", "f"])
def test_every_slide_names_the_same_test(facts, b):
    f = facts(b)
    n = f.next()
    lab, low = f.lab(n.channel), f.low(n.channel)
    steps = business.executive(f).data["decision"]["steps"]
    assert [s for s in steps if s.startswith("Test ")] == [
        f"Test {low} in matched regions: {'an' if n.design.weeks == 8 else 'a'} {n.design.weeks}-week pause."]
    first = [i for i in business.roadmap(f).data["steps"][0]["items"] if "test in matched regions" in i]
    # E's TV test on record can't count, so its next one is a new one.
    assert first == [("New " if b == "e*" else "") + f"{lab} test in matched regions"]
    assert _question(f)["text"].startswith(lab)
    if "First in line for a test" in _all(business.executive(f)):
        assert f.largest() == n.channel
    # The tested channel isn't also told to vary its spend in the same quarter.
    assert n.channel not in f.need_variation()


def test_e_experiments_card_recommends_the_same_test(facts):
    f = facts("e*")
    card = business.experiments(f).data["next"]
    assert card["title"] == "RECOMMENDED NEXT · TV"
    said = " ".join(" ".join(x) for x in card["bullets"])
    assert "20-week pause" in card["heading"] and "83%" in said         # 91% with TV on air every week
    # Two separate past windows is thin evidence, and the card says so.
    assert "two separate past windows. That is few" in said
    assert "streaming video matters more, but no design tried reaches the 80% target" in said


def test_the_grade_page_of_a_channel_no_test_can_read_says_so(facts):
    from rapid_mmm.report import appendix
    f = facts("f")
    pages = {s.headline.split(" is graded")[0]: s for s in appendix.build(f)[0]
             if s.headline_rule == "deepdive.four_answers"}
    assert any("no design tried reaches the 80% target" in n for n in pages["Paid search"].footnotes)
    assert not any("no design tried" in n for n in pages["TV"].footnotes)


# ------------------------------------------------- 6. matched regions (2026-12-24)

def _gaps(level, trend, assurance=.85, false_alarm=.03, kind="go_dark", weeks=20):
    limit = design.SMD_POOR
    return next_test.Design(kind, weeks, assurance, false_alarm, 6, 6, 12, level_gap=level, trend_gap=trend,
                            matched=level <= limit and trend <= limit)


@pytest.mark.parametrize("level,trend,meets", [
    (0.0, 0.0, True), (.25, .25, True), (.251, 0.0, False), (0.0, .251, False), (.78, .37, False)])
def test_a_design_on_unmatched_regions_never_reaches_the_target(level, trend, meets):
    assert _gaps(level, trend).meets is meets


@pytest.mark.parametrize("b", "cdef")
def test_the_gaps_are_the_design_tools_own(facts, b):
    """Every sample run's gaps against the tool's balance block; only E's
    regions fail, and the split doesn't depend on the channel."""
    f = facts(b)
    data, _ = next_test.panel(f.inp, f.channels)
    models = {k: m.results for k, m in f.inp.models.items()}
    got = design.design_experiment(models, data, design="go_dark", channel=f.channels[0], weeks=8,
                                   suggest=False, rates_only=True)
    row = got["balance"]["groups"]["treatment"]
    n = f.next()
    d = n.design or n.closest
    assert (d.level_gap, d.trend_gap) == (abs(row["level_smd"]), abs(row["trend_smd"]))
    told = any("the pre-period level" in w or "the pre-period trend" in w for w in got["warnings"])
    assert d.matched is (not told) is (b != "e")


def test_e_recommends_no_test_and_says_why(facts):
    f = facts("e")
    n = f.next()
    assert (n.top, n.channel, n.design) == ("streaming_video", None, None)
    # TV's 20-week pause still has its chance; its regions are what rules it out.
    tv = n.short["tv"]
    assert tv.assurance >= design.TARGET_ASSURANCE and tv.false_alarm <= design.MAX_FPR and not tv.matched
    q = _question(f)
    assert q["a"] == "Not yet"
    assert "no design tried reaches the 80% target with well-matched regions" in q["text"]
    assert "so there is no test we can recommend yet" in q["text"] and "worth funding" not in q["text"]
    assert "0.78 standard deviations apart in level and 0.37 in trend, against a limit of 0.25" in q["path"]
    # Neither another split nor longer history works on E's four regions, so neither is offered.
    assert LIMIT.format("four") in q["path"] and SMALLER in q["path"]
    assert q["path_label"] == "WHAT WOULD HELP STREAMING VIDEO"
    # Twice as many regions and doubled spend fall short of the target too.
    assert "to about 28%, still short" in q["path"] and "gets at most 28%" in q["path"]


@pytest.mark.parametrize("b,english,french", [
    ("c", "Two of five questions are answered now.", "deux sur cinq"),
    ("d", "Two of five questions are answered now.", "deux sur cinq"),
    ("e", "One of five questions is answered now.", "une sur cinq"),
    ("f", "Three of five questions are answered now.", "trois sur cinq")])
def test_the_questions_slide_promises_no_yes(facts, b, english, french):
    """The headline and the heading over each next step spoke of "a path to
    yes", and no figure shows that the step leads there (issue 202)."""
    def page(lang):
        with i18n.use(lang):
            s = business.questions(facts(b))
            drawn = [p for p in draw.lay_out(s) if p["t"] == "text"]
            return str(s.headline), {p["s"] for p in drawn if (p["size"], p["w"]) == (13, "b")}
    name = {"c": "", "d": " TV", "e": " STREAMING VIDEO", "f": " PAID SEARCH"}[b]
    assert page("en") == (english, {"WHAT WOULD HELP", "WHAT WOULD HELP" + name})
    assert page("fr")[0] == f"Questions déjà résolues\u00a0: {french}."
    assert all(h.startswith("CE QUI AIDERAIT") for h in page("fr")[1])


def test_media_as_a_whole_names_a_test_only_when_the_report_recommends_it(facts, monkeypatch):
    """"Is media driving revenue?" named a test on the largest channel, also
    when the report recommends another one or none (issue 202)."""
    real = business.Facts.all_above
    monkeypatch.setattr(business.Facts, "all_above", lambda self, x: x != 0 and real(self, x))

    def helps(f):
        q = business.questions(f).data["questions"][0]
        assert (str(q["q"]), q["a"]) == ("Is media driving revenue?", "Not yet")
        return q["path"] and str(q["path"])
    test, again = ("A test on the largest channel shows whether media moves sales.",
                   "Re-run the models on new data, which can narrow the ranges.")
    d, f = facts("d"), facts("f")
    assert (f.next_test(), f.largest()) == ("tv", "tv") and helps(f) == test
    assert (d.next_test(), d.largest()) == ("search", "tv") and helps(d) == again
    assert facts("e").no_test() and helps(facts("e")) == again
    ungraded = copy.copy(d.inp)
    ungraded.grades = None
    assert helps(business.Facts(ungraded)) == test                  # no test is ranked yet
    monkeypatch.setattr(business.Facts, "point_only", lambda self: list(self.whole))
    assert helps(d) is None and helps(f) == test                    # no range to narrow


LIMIT = ("he number of regions is the limit: no even split of these {} matches well enough, "
         "even on 104 weeks of history.")
SMALLER = "plit the data into smaller regions, such as cities or provinces"


def test_e_has_a_card_that_says_why_no_test_is_recommended(facts):
    card = business.experiments(facts("e")).data["next"]
    assert card["title"] == "NO TEST RECOMMENDED YET"
    assert card["heading"] == "A streaming video test matters most, but it is hard to read here"
    said = {str(lead): str(txt) for lead, txt in card["bullets"]}
    assert "no design tried reaches the 80% target with well-matched regions" in said["Why:"]
    held = said["What holds it back:"]
    assert LIMIT.format("four") in held and "0.78 standard deviations" in held
    assert SMALLER in said["Try first:"] and "%" not in said["Try first:"]
    assert said["Also checked:"].startswith("Twice as many regions") and "Doubling the spend" in said["Also checked:"]
    assert card["ifs"] == []


def test_the_card_gives_what_would_help_when_regions_arent_the_limit(facts, monkeypatch):
    f = business.Facts(facts("e").inp)
    monkeypatch.setattr(next_test, "run", lambda *a, **k: next_test.Design("go_dark", 16, 0.41, 0.03, 6, 2, 4))
    card = business.experiments(f).data["next"]
    said = {str(lead): str(txt) for lead, txt in card["bullets"]}
    assert set(said) == {"Why:", "What would help:"}
    assert "has 41%" in said["Why:"] and "number of regions" not in _all(business.experiments(f))


def test_e_words_nothing_as_if_a_test_were_recommended(facts):
    e, matched = facts("e"), facts("e*")
    assert business.executive(e).headline.endswith("Don't move budget between channels yet; build the evidence first.")
    assert business.executive(matched).headline.endswith("Don't move budget between channels yet; test first.")
    paths = " ".join(str(q["path"] or "") for q in business.questions(e).data["questions"])
    assert "Confirm the margin, then re-run the models on new data, which can narrow the range." in paths
    assert "Wait for stronger evidence before trimming: a low C can still turn out to be wrong." in paths
    paths = " ".join(str(q["path"] or "") for q in business.questions(matched).data["questions"])
    assert "one channel test narrows the range" in paths and "Test before trimming" in paths


def test_no_slide_of_e_still_recommends_a_test(facts):
    f = facts("e")
    steps = business.executive(f).data["decision"]["steps"]
    assert not any(s.startswith("Test ") for s in steps)
    assert "test in matched regions" not in _all(business.roadmap(f))
    assert "RECOMMENDED NEXT" not in _all(business.experiments(f))
    assert "First in line for a test" not in _all(business.executive(f))


def test_the_roadmap_aims_at_no_test_that_isnt_recommended(facts, monkeypatch):
    aims = [s["aim"] for s in business.roadmap(facts("e")).data["steps"]]
    assert aims[0] == "Aim: four channels D → C"            # not "first test read"
    assert aims[1] == "Aim: a test design that reaches the 80% target"
    # With no channel at D either, the first quarter still has an aim.
    f = business.Facts(facts("f").inp)
    monkeypatch.setattr(next_test, "run", lambda *a, **k: _gaps(.6, .1))
    assert business.roadmap(f).data["steps"][0]["aim"] == "Aim: product margin confirmed"


def test_e_grade_page_gives_tvs_figure_and_its_regions(facts):
    from rapid_mmm.report import appendix
    pages = {s.headline.split(" is graded")[0]: s for s in appendix.build(facts("e"))[0]
             if s.headline_rule == "deepdive.four_answers"}
    said = " ".join(str(n) for n in pages["TV"].footnotes)
    assert "reaches the 80% target with well-matched regions: the closest, a 20-week pause, has 83%" in said


@pytest.mark.parametrize("works,said", [
    ({(26, "other")}, "NS Halifax against the others. Size the test on that split."),
    ({(52, "any")}, "Matching them on 52 weeks of history instead of 26 brings them within it"),
    ({(104, "any")}, "Matching them on 104 weeks of history instead of 26 brings them within it"),
    (set(), LIMIT.format("12"))])
def test_what_would_match_the_regions_is_checked_on_the_runs_data(facts, monkeypatch, works, said):
    f = business.Facts(facts("f").inp)
    data, _ = next_test.panel(f.inp, f.channels)
    first = tuple(sorted(data.geos)[:6])

    def matched(features, treated, control, weeks):
        return (weeks, "any") in works or ((weeks, "other") in works and tuple(sorted(treated)) == first)
    monkeypatch.setattr(next_test, "_matches", matched)
    monkeypatch.setattr(next_test, "run", lambda *a, **k: _gaps(.6, .1))
    assert said in _question(f)["path"]


@pytest.mark.parametrize("n,claimed", [(4, False), (5, True), (6, False), (11, True)])
def test_leaving_one_out_is_claimed_only_when_every_split_without_it_was_tried(n, claimed):
    """Six regions without one leave five, so an even split drops another:
    only the tool's own split of those is tried, not every one."""
    data = SimpleNamespace(geos=[f"r{i}" for i in range(n)])
    said, few = next_test._match_help(_gaps(.6, .1), next_test.Match("few", 104), data, str)
    assert ("with any one of them left out" in few[1]) is claimed


def test_many_regions_arent_called_too_few(facts, monkeypatch):
    """D has 18: only some of its splits are tried, so their number isn't blamed."""
    f = business.Facts(facts("d").inp)
    monkeypatch.setattr(next_test, "_matches", lambda *a: False)
    monkeypatch.setattr(next_test, "run", lambda *a, **k: _gaps(.6, .1))
    path = _question(f)["path"]
    assert "No split of these regions we tried" in path and "number of regions is the limit" not in path


def test_a_real_split_that_matches_is_found():
    """Sizes 2, 2, 1 and 4: the tool pairs the equal ones, which leaves 1
    against 4; the split {1, 4} against {2, 2} matches in logs."""
    size = {"a": 2.0, "b": 2.0, "c": 1.0, "d": 4.0}
    outcome = {g: [v * (1 + .25 * (w % 4)) for w in range(60)] for g, v in size.items()}
    data = SimpleNamespace(geos=list(size), n_weeks=60, outcome=outcome)
    got = next_test.matching_help(data)
    assert (got.what, got.weeks, got.treated, got.left_out) == ("split", 26, ("a", "b"), ())


def _sized(sizes, n_weeks=156, trend=None, noise=.05):
    """Regions of these sizes, each with its own noise (seeded) and trend by week."""
    outcome = {}
    for i, v in enumerate(sizes):
        rng = random.Random(i)
        outcome[f"r{i:02d}"] = [v * (1 + .2 * (w % 4) + rng.gauss(0, noise) + (trend(i, w) if trend else 0))
                                for w in range(n_weeks)]
    return SimpleNamespace(geos=sorted(outcome), n_weeks=n_weeks, outcome=outcome)


def _own_gaps(data, geos, weeks):
    split = design.assign_groups(data, geos, "go_dark", data.n_weeks, weeks)
    row = design.balance(split["features"], split["groups"], "control")["groups"]["treatment"]
    return max(abs(row["level_smd"]), abs(row["trend_smd"]))


def test_one_giant_region_isnt_called_too_few_regions():
    """Eleven alike and one twenty times their size: the giant is the
    problem, not the count, and the tool's own split passes without it."""
    data = _sized([1 + .02 * i for i in range(11)] + [20.0])
    got = next_test.matching_help(data)
    assert got.what == "leave" and "r11" in got.left_out and len(got.left_out) == 2   # the tool drops the odd one
    assert _own_gaps(data, [g for g in data.geos if g not in got.left_out], got.weeks) <= design.SMD_POOR


def test_an_odd_region_can_be_the_one_left_out():
    """Five regions: another one than the pairing left out may work."""
    data = _sized([10.6, .53, 1.52, 1.19, 2.36], n_weeks=40, noise=0)
    dropped = design.assign_groups(data, data.geos, "go_dark", data.n_weeks)["excluded"]
    got = next_test.matching_help(data)
    assert got.what in ("split", "leave") and len(got.left_out) == 1 and list(got.left_out) != dropped


def test_a_longer_history_is_one_the_tools_own_split_passes_on():
    """The regions' trends part in the last 26 weeks only."""
    data = _sized([1.0, 1.02, 1.04, 1.06], noise=0,
                  trend=lambda i, w: (.02, .021, -.02, .5)[i] * max(0, w - 130) / 26)
    found = {next_test.matching_help(d).what for d in [data]}
    for seed in range(60):
        rng = random.Random(seed)
        d = _sized([rng.lognormvariate(0, .3) for _ in range(6)], noise=.15)
        got = next_test.matching_help(d)
        found.add(got.what)
        if got.what == "longer":
            assert got.weeks in next_test.LONGER_PRE and _own_gaps(d, d.geos, got.weeks) <= design.SMD_POOR
    assert "longer" in found


def test_a_short_history_is_given_its_own_length(facts, monkeypatch):
    monkeypatch.setattr(next_test, "_matches", lambda *a: False)
    assert next_test.matching_help(_sized([1, 1, 1, 1], n_weeks=22)).weeks == 22
    # 14 regions on 40 weeks: no longer history was tried, so none is claimed.
    got = next_test.matching_help(_sized([1.0] * 14, n_weeks=40))
    assert (got.what, got.weeks) == ("none", 26)
    f = business.Facts(facts("f").inp)
    monkeypatch.setattr(next_test, "run", lambda *a, **k: _gaps(.6, .1))
    monkeypatch.setattr(next_test, "matching_help", lambda data: got)
    assert "longer history" not in _question(f)["path"]


def test_skipping_a_split_already_scored_changes_nothing(monkeypatch):
    """Every draw scored (each key made unique) against repeats skipped."""
    class Unique(tuple):
        __hash__ = object.__hash__
        __eq__ = object.__eq__

    cases = [(_sized([random.Random(s * 10 + i).lognormvariate(0, 1) for i in range(n)], 60), kind)
             for s in range(4) for n in (4, 5, 6, 8, 9) for kind in ("go_dark", "factorial")]
    new = [design.assign_groups(d, d.geos, kind, d.n_weeks) for d, kind in cases]
    monkeypatch.setattr(design, "tuple", Unique, raising=False)
    old = [design.assign_groups(d, d.geos, kind, d.n_weeks) for d, kind in cases]
    assert new == old
    assert {r["rerandomisation"]["draws"] for r in new} > {design.MAX_RERANDOMISATIONS}   # both ways to stop


def test_more_regions_dont_promise_a_match(facts, monkeypatch):
    f = business.Facts(facts("f").inp)
    monkeypatch.setattr(next_test, "run", lambda *a, **k: _gaps(.6, .1, assurance=.85 if len(a) > 6 else .4))
    assert "to about 85%, if they matched well." in _question(f)["path"]
    # Nothing helps the chance: no line that contradicts what to try first.
    f = business.Facts(facts("e").inp)
    monkeypatch.setattr(next_test, "run", lambda *a, **k: _gaps(.6, .1, assurance=.4))
    assert "gets there either" not in _all(business.experiments(f)) + _question(f)["path"]


def test_the_false_alarm_reason_names_the_regions_too(facts, monkeypatch):
    f = business.Facts(facts("e").inp)
    monkeypatch.setattr(next_test, "run", lambda *a, **k: _gaps(.6, .1, false_alarm=.12))
    assert "stays within the 5% false-alarm limit with well-matched regions" in _question(f)["text"]


def test_a_run_with_no_channel_to_test_leans_on_no_test(facts, monkeypatch):
    monkeypatch.setattr(next_test, "order", lambda f: [])
    f = business.Facts(facts("e").inp)
    said = _all(business.roadmap(f))
    assert "channel test" not in said and "tested channels" not in said
    assert "after a test" not in _all(business.top10(f))
    monkeypatch.setattr(business.Facts, "below_be_everywhere", lambda self: [])
    assert "Channel tests" not in _all(business.questions(f))


# ------------------------------------- leaving regions out, and slide 13

def _giant(f):
    """Business F's data with one region made 20 times larger, which no even
    split can match."""
    data, _ = next_test.panel(f.inp, f.channels)
    data.outcome["on_toronto"] = [20 * v for v in data.outcome["on_toronto"]]
    return data


@pytest.fixture(scope="module")
def without_a_giant(facts):
    """The report on that data says to leave the giant out (and the tool
    drops the odd region that then has no partner)."""
    f = business.Facts(facts("f").inp)
    data = _giant(f)
    with pytest.MonkeyPatch.context() as m:
        m.setattr(next_test, "panel", lambda inp, channels: (data, ""))
        f.next()
    return f, data, next_test.matching_help(data).left_out


def test_leaving_regions_out_recalculates_the_chance_and_the_false_alarms(without_a_giant):
    f, data, out = without_a_giant
    assert "on_toronto" in out and len(out) == 2
    rest = [g for g in data.geos if g not in out]
    models = {k: m.results for k, m in f.inp.models.items()}
    n, tests, mine = f.next(), f.inp.experiments, []
    for kind in next_test.KINDS:
        for w in next_test.WEEKS:
            got = design.design_experiment(models, data, design=kind, channel=n.top, weeks=w, geos=rest,
                                           spend_change_pct=1.0 if kind == "scale_up" else None,
                                           planned_on_air=next_test.calendar(data, n.top, w),
                                           other_tests=tests, suggest=False, rates_only=True)
            assert sorted(got["geos"]["treatment"] + got["geos"]["control"]) == sorted(rest)
            oc = got["reliability"]["operating_characteristics"]
            d = next_test.run(models, data, tests, n.top, kind, w, geos=rest)
            assert (d.assurance, d.false_alarm, d.regions) == (oc["assurance"], oc["false_positive_rate"], len(rest))
            assert d.matched
            mine.append(d)
    best = next((d for d in mine if d.meets), None) or next_test._closest(mine)
    said = " ".join(str(h) for h in n.help)
    assert f"On the other ten regions, {best.words} has {best.chance_article} {best.chance} chance" in said
    assert f"{best.alarms} false alarms" in said
    # No figure from all the regions is carried over.
    assert (best.assurance, best.false_alarm) != (n.closest.assurance, n.closest.false_alarm)
    assert "Twice as many regions" not in said and "Doubling the spend" not in said


def test_the_slide_says_what_a_test_without_regions_doesnt_cover(without_a_giant):
    f, data, out = without_a_giant
    share = sum(sum(data.outcome[g]) for g in out) / sum(sum(v) for v in data.outcome.values())
    names = i18n.join([f.inp.region_label(g) for g in out])
    assert f"The test wouldn't cover {names}, which bring in {fmt.pct(share)} of revenue." in _question(f)["path"]


def test_the_expected_effect_is_the_treated_regions_share_of_all_spend(without_a_giant):
    """By hand: leaving regions out of the test doesn't shrink the business
    the models' national effect is about."""
    f, data, out = without_a_giant
    c = f.next().top
    rest = [g for g in data.geos if g not in out]
    got = design.design_experiment({k: m.results for k, m in f.inp.models.items()}, data, design="go_dark",
                                   channel=c, weeks=8, geos=rest, suggest=False, rates_only=True)
    on = [w for w in range(data.n_weeks) if sum(data.spend[c][g][w] for g in data.geos) > 0][-13:]
    spend = {g: sum(data.spend[c][g][w] for w in on) for g in data.geos}
    share = sum(spend[g] for g in got["geos"]["treatment"]) / sum(spend.values())
    shares = [s for s in _found(got, "treated_share") if s is not None]
    assert shares and all(s == pytest.approx(share, abs=1e-4) for s in shares)


def _found(d, key):
    if isinstance(d, dict):
        return [v for k, v in d.items() if k == key] + [x for v in d.values() for x in _found(v, key)]
    return [x for v in d for x in _found(v, key)] if isinstance(d, list) else []


REST = {"assurance": .9, "false_alarm": .03}


@pytest.mark.parametrize("rest,says,never", [
    (REST, ["has a 90% chance of a clear answer and 3.0% false alarms, from six separate past windows. That is few",
            "That design reaches the target, but it isn't recommended here: it wouldn't cover "], "The test wouldn't"),
    ({**REST, "assurance": .5}, ["windows: still short of the 80% target.", "The test wouldn't cover "], "That design"),
    ({**REST, "false_alarm": .08}, ["windows: over the 5% false-alarm limit.", "The test wouldn't cover "], "That design"),
    ({**REST, "level": .6}, ["windows, but they still don't match well enough."], "That design"),
    (None, ["No design on the other 11 regions can be checked against this history."], "That design")])
def test_each_result_on_the_remaining_regions_has_its_own_words(facts, monkeypatch, rest, says, never):
    f = business.Facts(facts("f").inp)
    data, _ = next_test.panel(f.inp, f.channels)
    left = (sorted(data.geos)[0],)
    monkeypatch.setattr(next_test, "matching_help", lambda d: next_test.Match("leave", 26, (), left))
    monkeypatch.setattr(next_test, "run", lambda *a, geos=None, **k: _gaps(.6, .1, assurance=.43) if not geos else
                        rest and _gaps(rest.get("level", 0), 0, rest["assurance"], rest["false_alarm"]))
    q = _question(f)
    assert all(s in q["path"] for s in says) and never not in q["path"]
    # The figure from every region says so, beside the one from fewer.
    assert "no design tried on all 12 regions reaches the 80% target" in q["text"]


def test_a_past_test_in_the_matching_weeks_is_named_for_the_smaller_design_too(facts, monkeypatch):
    f = business.Facts(facts("f").inp)
    data, _ = next_test.panel(f.inp, f.channels)
    monkeypatch.setattr(next_test, "matching_help", lambda d: next_test.Match("leave", 26, (), (data.geos[0],)))
    monkeypatch.setattr(next_test, "run", lambda *a, geos=None, **k: dataclasses.replace(
        _gaps(0 if geos else .6, 0), tests_in_match=bool(geos)))
    assert "A past test ran in the weeks that match the regions" in _question(f)["path"]


def test_a_split_that_leaves_a_region_out_carries_no_chance_over(facts, monkeypatch):
    """The design tool picks its own split, so one chosen by hand has no
    figure yet: the slide says so and prints none from all the regions."""
    f = business.Facts(facts("f").inp)
    data, _ = next_test.panel(f.inp, f.channels)
    a, *rest = sorted(data.geos)
    monkeypatch.setattr(next_test, "run", lambda *x, **k: _gaps(.6, .1, assurance=.85 if len(x) > 6 else .4))
    monkeypatch.setattr(next_test, "matching_help", lambda d: next_test.Match("split", 26, tuple(rest[:5]), (a,)))
    said = _question(f)["path"]
    assert "Its chance of a clear answer isn't known until then." in said
    assert f"The test wouldn't cover {f.inp.region_label(a)}, which brings in" in said
    assert "Twice as many regions" not in said


def test_the_regions_left_out_are_chosen_on_balance_only(facts, monkeypatch):
    """The choice sees each region's outcome before the test and nothing
    else: no model, no spend, no design's result."""
    def never(*a, **k):
        raise AssertionError("the choice of regions read a test's result")
    data = _sized([1 + .02 * i for i in range(11)] + [20.0])
    assert vars(data).keys() == {"geos", "n_weeks", "outcome"}
    with monkeypatch.context() as m:
        m.setattr(next_test, "run", never)
        m.setattr(next_test, "design_experiment", never)
        got = next_test.matching_help(data)
    # Of the regions that work, the one that leaves the best-matched groups.
    gaps = {out: _own_gaps(data, [g for g in data.geos if g != out], got.weeks) for out in data.geos}
    assert set(got.left_out) & {out for out, gap in gaps.items() if gap == min(gaps.values())}
    # The same regions whatever a test on them would find.
    said = set()
    for chance in (.05, .5, .95):
        f = business.Facts(facts("f").inp)
        giant = _giant(f)
        monkeypatch.setattr(next_test, "panel", lambda inp, channels, p=giant: (p, ""))
        monkeypatch.setattr(next_test, "run", lambda *a, geos=None, chance=chance, **k: _gaps(
            *((0, 0, chance) if geos else (.6, .1, .4))))
        said.add(next(str(h) for h in f.next().help if "Leaving out" in h))
        monkeypatch.undo()
    assert len(said) == 1


def _scenarios(f):
    return _all(appendix.scenarios_overview(f))


def test_the_scenarios_say_evidence_first_when_no_test_is_recommended(facts):
    said = _scenarios(facts("e"))
    assert "D: evidence first" in said and "Moves graded D are flagged: evidence first." in said
    assert "test first" not in said
    said = _scenarios(facts("e*"))
    assert "D: test first" in said and "Moves graded D are flagged: test first." in said
    assert "evidence first" not in said


def test_a_move_with_no_grade_says_evidence_first_too(facts):
    f = business.Facts(facts("e").inp)
    assert f.no_test()
    f.grade = {c: "–" for c in f.grade}
    said = _scenarios(f)
    assert "not graded: evidence first" in said and "test first" not in said


def test_the_scenarios_say_it_in_french():
    with i18n.use("fr"):
        inp = load(RUNS["e"])
    with i18n.use("fr", inp.currency):
        said = _scenarios(business.Facts(inp)).replace(chr(0xA0), " ")
    assert "D : preuves d'abord" in said and "tester d'abord" not in said


@pytest.mark.parametrize("lang", ["en", "fr"])
@pytest.mark.parametrize("found", ["leave", "split"])
@pytest.mark.parametrize("assurance", [.85, .4])
def test_leaving_regions_out_fits_the_slide(monkeypatch, lang, found, assurance):
    """Business E for its experiments card, with business F's long names."""
    from rapid_mmm.report.draw import FOOTER_LINE, lay_out
    names = ("BC Vancouver", "QC Quebec City")
    monkeypatch.setattr(next_test, "run", lambda *a, geos=None, **k: dataclasses.replace(
        _gaps(*((0, 0) if geos else (.6, .1)), assurance=assurance), windows=2, no_range=True))
    with i18n.use(lang):
        inp = load(RUNS["e"])
    with i18n.use(lang, inp.currency):
        f = business.Facts(inp)
        monkeypatch.setattr(type(inp), "region_label", lambda self, g: dict(zip(inp_geos, names * 3))[g])
        inp_geos = sorted(next_test.panel(inp, f.channels)[0].geos)
        monkeypatch.setattr(next_test, "matching_help", lambda d: next_test.Match(
            found, 104, tuple(inp_geos[2:]), tuple(inp_geos[:2] if found == "leave" else inp_geos[:1])))
        for s in (business.questions(f), business.experiments(f)):
            assert "BC Vancouver" in _all(s)
            low = [p["s"] for p in lay_out(s) if p["t"] == "text" and p["s"] and p["y"] > FOOTER_LINE]
            assert low == [], (s.kind, low)


def test_unmatched_and_alarmed_designs_are_told_apart(facts, monkeypatch):
    """A design short only on its regions isn't said to miss the false-alarm
    limit, and the chance help isn't given for a chance that is enough."""
    f = business.Facts(facts("f").inp)
    monkeypatch.setattr(next_test, "run", lambda *a, **k: _gaps(.6, .1))
    q = _question(f)
    assert "false-alarm limit" not in q["text"] and "has 85%" in q["text"]
    assert "Twice as many regions" not in q["path"] and "Doubling the spend" not in q["path"]


def test_a_gap_never_rounds_onto_its_limit():
    assert _gaps(.251, .1).gap_words == ("0.251", "0.10")
    assert _gaps(.777, .369).gap_words == ("0.78", "0.37")


# ------------------------------------------------- 7. a chance with no range behind it

NO_RANGE = "The chance figures here can't be trusted: no model gives a range for the effect"


def test_a_run_whose_models_have_no_draws_is_marked(facts):
    """The real design tool, on business F's models with their draws taken out."""
    f = facts("f")
    data, _ = next_test.panel(f.inp, f.channels)
    models = {k: m.results for k, m in f.inp.models.items()}
    bare = {k: dataclasses.replace(r, channels={c: dataclasses.replace(ch, draws=[]) for c, ch in r.channels.items()})
            for k, r in models.items()}
    assert all(r.n_draws == 0 for r in bare.values())
    one = dict(bare, **{next(iter(models)): next(iter(models.values()))})
    marked = [next_test.run(m, data, f.inp.experiments, "tv", "go_dark", 8).no_range for m in (bare, one, models)]
    assert marked == [True, False, False]


def test_every_chance_figure_carries_the_warning(facts, monkeypatch):
    from rapid_mmm.report import appendix
    # With a design to recommend.
    f = business.Facts(facts("e").inp)
    ok = dataclasses.replace(_gaps(0.0, 0.0), no_range=True)
    monkeypatch.setattr(next_test, "run", lambda *a, **k: ok)
    assert "85% chance" in _question(f)["text"] and NO_RANGE in _question(f)["text"]
    assert NO_RANGE in _all(business.experiments(f))
    # With none.
    f = business.Facts(facts("f").inp)
    monkeypatch.setattr(next_test, "run", lambda *a, **k: dataclasses.replace(ok, assurance=.4))
    assert "has 40%" in _question(f)["text"] and NO_RANGE in _question(f)["text"]
    pages = {s.headline.split(" is graded")[0]: s for s in appendix.build(f)[0]
             if s.headline_rule == "deepdive.four_answers"}
    assert NO_RANGE in " ".join(str(n) for n in pages["Paid search"].footnotes)


@pytest.mark.parametrize("b", "cdef")
def test_no_sample_run_carries_the_no_range_warning(facts, b):
    assert NO_RANGE not in _all(business.questions(facts(b)))


@pytest.mark.parametrize("lang", ["en", "fr"])
@pytest.mark.parametrize("assurance", [.85, .4])
def test_the_no_range_warning_fits_the_slide(monkeypatch, lang, assurance):
    from rapid_mmm import i18n
    from rapid_mmm.report.draw import FOOTER_LINE, lay_out
    d = next_test.Design("go_dark", 20, assurance, .03, 2, 2, 4, on_air=17, tests_in_match=True, no_range=True)
    monkeypatch.setattr(next_test, "run", lambda *a, **k: d)
    with i18n.use(lang):
        inp = load(RUNS["e"])
    with i18n.use(lang, inp.currency):
        f = business.Facts(inp)
        for s in (business.questions(f), business.experiments(f)):
            low = [p["s"] for p in lay_out(s) if p["t"] == "text" and p["s"] and p["y"] > FOOTER_LINE]
            assert low == [], (s.kind, low)
