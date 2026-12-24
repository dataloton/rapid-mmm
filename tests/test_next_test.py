"""Which test the report names next (docs/DECISIONS.md, 2026-12-23): a grade
the test would raise, a budget decision it would change, weighted by spend,
and only a design that reaches the design tool's own targets.

The old rule named the biggest-spending channel: business F's report said
"Test TV" while the test that mattered was paid search's, which no design
can read.
"""

from __future__ import annotations

import copy
from pathlib import Path
from types import SimpleNamespace

import pytest

pytest.importorskip("pandas")

from rapid_mmm import design, grades  # noqa: E402
from rapid_mmm.report import business, next_test  # noqa: E402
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
    made = {}

    def get(b):
        if b not in made:
            made[b] = business.Facts(load(RUNS[b]))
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
    e, tv = (" ".join(business.questions(facts(b)).footnotes) for b in "ef")
    assert "Timed to its flights, 17 of the 20 weeks are on air." in e
    assert "A past test ran in the weeks that match the regions" in e
    assert "TV was never off" in tv and "on air" not in tv


def _fake(rates):
    """A stand-in for ``next_test.run``: (kind, weeks) -> (assurance, false alarms)."""
    def run(models, data, tests, c, kind, weeks, geo_multiple=1):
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
    ("e", "streaming_video", "tv", "go_dark", 20), ("f", "search", "tv", "go_dark", 20)])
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
    for b in "de":
        said = _all(business.questions(facts(b)))
        assert "only way" not in said
        assert "first step is to refit leaving out the last weeks" in said and "the test comes after" in said


@pytest.mark.parametrize("b", "cdef")
def test_every_slide_names_the_same_test(facts, b):
    f = facts(b)
    n = f.next()
    lab, low = f.lab(n.channel), f.low(n.channel)
    steps = business.executive(f).data["decision"]["steps"]
    assert [s for s in steps if s.startswith("Test ")] == [
        f"Test {low} in matched regions: {'an' if n.design.weeks == 8 else 'a'} {n.design.weeks}-week pause."]
    first = [i for i in business.roadmap(f).data["steps"][0]["items"] if "test in matched regions" in i]
    # E's TV test on record can't count, so its next one is a new one.
    assert first == [("New " if b == "e" else "") + f"{lab} test in matched regions"]
    assert _question(f)["text"].startswith(lab)
    if "First in line for a test" in _all(business.executive(f)):
        assert f.largest() == n.channel
    # The tested channel isn't also told to vary its spend in the same quarter.
    assert n.channel not in f.need_variation()


def test_e_experiments_card_recommends_the_same_test(facts):
    f = facts("e")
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
