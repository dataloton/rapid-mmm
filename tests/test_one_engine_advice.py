"""With one engine, the step that raises a grade is a second engine, never a
test (docs/DECISIONS.md, 2026-12-24): agreement stays unchecked whatever a
test finds. The grades, the report and the dashboard's words all say so.
"""

from __future__ import annotations

import copy
import json

import pytest

pytest.importorskip("pandas")

from rapid_mmm import grades  # noqa: E402
from rapid_mmm.report import answers, appendix, business, next_test  # noqa: E402
from rapid_mmm.report.data import load  # noqa: E402
from rapid_mmm.report.model import texts  # noqa: E402
from test_two_engines import F, hb_alone, hb_twice  # noqa: E402,F401  (fixtures)

SECOND = "Fit a second engine on the same data."
BEFORE = "Fit a second engine on the same data, or run a test."        # as 0.12.1 wrote it
VARY = "Vary its spend more (by region or over time), or run a test."
SPEND_TOO = ("Fit a second engine on the same data first. "
             "Varying spend more, or a test, then helps with the spend problem.")


@pytest.fixture(params=["hb_alone", "hb_twice"])
def one_engine(request):
    return request.getfixturevalue(request.param)


def _headlines(folder):
    return json.loads((folder / "grades.json").read_text(encoding="utf-8"))["headline"]


def _facts(folder):
    return business.Facts(load(folder / "report.json"))


def _said(slide) -> str:
    return " ".join(str(x) for x in texts(slide))


# ------------------------------------------------------------- the grades

def test_one_engine_is_told_to_fit_a_second_and_nothing_else(one_engine):
    for ch, h in _headlines(one_engine).items():
        assert h["raise_grade"] == {"action": SECOND, "also_needed": []}, ch
        assert h["next_step"] == SECOND and h["questions"]["agreement"]["fix"] == SECOND, ch
        assert grades.test_raises(h["raise_grade"], ch) is False, ch
        assert grades.needs_second_engine(h) is True, ch


@pytest.mark.parametrize("steps", [
    [SECOND], [BEFORE], [SECOND, VARY], [VARY, SECOND], [VARY, BEFORE],
    [SECOND, grades.QUESTION_FIX["test"]], [SECOND, "Run a geo test on tv."]])
def test_no_test_raises_a_grade_that_needs_a_second_engine(steps):
    """Beside another step too, and in a grades.json 0.12.1 wrote."""
    r = {"action": steps[0], "also_needed": steps[1:]}
    assert grades.test_raises(r, "tv") is False
    assert grades.needs_second_engine({"raise_grade": r}) is True


def test_two_engines_keep_their_advice():
    r = {"action": VARY, "also_needed": []}
    assert grades.test_raises(r, "tv") is True
    assert grades.needs_second_engine({"raise_grade": r}) is False
    for name in ("c", "d", "e", "f"):
        g = json.loads((F.parent / f"business_{name}" / "grades.json").read_text(encoding="utf-8"))
        assert not [ch for ch, h in g["headline"].items() if grades.needs_second_engine(h)], name


# ------------------------------------------------------------- the report

def test_the_report_names_no_test_and_names_the_second_model(one_engine):
    f = _facts(one_engine)
    assert next_test.order(f) == [] and f.next_test() is None
    box = business.executive(f)
    assert "Fit a second kind of model on the same data." in [str(s) for s in box.data["decision"]["steps"]]
    assert str(box.headline).endswith("Don't move budget between channels yet; fit a second kind of model first.")
    q = next(q for q in business.questions(f).data["questions"] if str(q["q"]) == "What should we test next?")
    assert str(q["a"]) == "Not yet"
    assert str(q["text"]) == "No test can raise a grade until a second kind of model is fitted."
    assert str(q["path"]) == "Fit a second kind of model on the same data first, so the two can be compared."
    more = next(q for q in business.questions(f).data["questions"] if "more budget" in str(q["q"]))
    assert str(more["path"]) == "Next steps to a B: a second kind of model on the same data."


# With one engine the report recommends no test, so no slide leans on one,
# not even to narrow a range or guard a cut (docs/DECISIONS.md, 2026-12-24).
OFFERS = ("run a test", "test first", "such as a test", "channel test", "first test read", "tested channels",
          "geo test", "test before", "after a test")


def _offers(text: str) -> list[str]:
    return [o for o in OFFERS if o in text.lower()]


def test_no_slide_offers_a_test_as_the_way_up(one_engine):
    slides, _notes = business.build(load(one_engine / "report.json"))
    assert len(slides) > 20
    found = {s.kind: _offers(_said(s)) for s in slides if _offers(_said(s))}
    assert not found
    assert any("A second kind of model on the same data" in _said(s) for s in slides if s.kind == "roadmap")
    f = _facts(one_engine)
    for c in f.channels:
        assert not _offers(json.dumps(appendix.four_answers(f, c), default=str)), c


def test_some_channels_on_one_engine_are_named(d_with_one_engine):
    """The others keep their own next step, and nothing says the whole
    report rests on one kind of model."""
    f = d_with_one_engine
    for c, h in f.inp.grades["headline"].items():
        if c != "tv":
            h["questions"]["agreement"]["fix"] = VARY
            h.update(raise_grade={"action": VARY, "also_needed": []}, set_by={}, also_limited_by={})
    assert f.second_model() == ["tv"] and not f.only_second_model()
    assert "tv" not in [c.lower() for c in next_test.order(f)] and next_test.order(f)
    box = business.executive(f)
    assert "Fit a second kind of model on the same data for TV." in [str(s) for s in box.data["decision"]["steps"]]
    assert "fit a second kind of model first" not in str(box.headline)
    assert "two kinds of model compared" not in _said(business.roadmap(f))


def test_some_channels_on_one_engine_and_no_test_left(d_with_one_engine):
    """The others are blocked by their data: no test is next for them, so
    the plan and the headline don't speak of one."""
    f = d_with_one_engine
    for c, h in f.inp.grades["headline"].items():
        if c != "tv":
            h["questions"]["agreement"]["fix"] = grades.FIX_NONE
            h["questions"]["data"]["fix"] = grades.FIX_DATA
            h.update(raise_grade={"action": grades.FIX_DATA, "also_needed": []}, set_by={}, also_limited_by={},
                     roi_grade="D", curve_grade="D")
    f = business.Facts(f.inp)
    assert f.second_model() == ["tv"] and next_test.order(f) == [] and not f.ab()
    assert not _offers(_said(business.roadmap(f)))
    assert not _offers(str(business.executive(f).headline))


@pytest.fixture(params=["one kind of model", "three"])
def no_step_yet(request, hb_alone):  # noqa: F811
    """Every channel at D for its model's starting assumptions, which no step
    lifts yet (issue 175)."""
    folder, run = (F, "report_2026-12-23.json") if request.param == "three" else (hb_alone, "report.json")
    inp = copy.copy(load(folder / run))
    inp.grades = copy.deepcopy(inp.grades)
    checked = {m: v["prior_check"] for m, v in inp.grades["models"].items() if "prior_check" in v}
    for check in checked.values():
        check.update(media_share_ci=[0.06, 0.42], fired=True)
    for h in inp.grades["headline"].values():
        h["questions"]["checks"].update(
            letter="D", reason="effect priors that allow media an implausible share of the outcome",
            models=list(checked), fix=grades.FIX_START_KEPT)
        h.update(roi_grade="D", curve_grade="D", raise_grade=grades.raise_grade(h["questions"]),
                 next_step=grades.next_step(h["questions"]))
    return business.Facts(inp)


def test_no_slide_promises_a_step_while_none_raises_a_grade(no_step_yet):
    """A second kind of model wouldn't lift that D either, so nothing names one."""
    f = no_step_yet
    assert f.no_step() and f.no_test() and f.second_model() == []
    for c in f.channels:
        assert str(appendix.four_answers(f, c)["steps"][0][1]).startswith("none yet. "), c
    page, box = business.questions(f), business.executive(f)
    more, last = page.data["questions"][2], page.data["questions"][-1]
    assert (str(last["q"]), str(last["a"])) == ("What should we test next?", "Not yet")
    assert str(last["text"]) == "No channel's grade is held down by something a test can fix."
    assert str(last["path"]) == "No step raises these grades yet. Each channel's deep dive says why."
    assert (str(more["q"]), more["path"]) == ("Which channels deserve more budget?", None)
    assert str(page.headline).endswith(" answered now.")
    assert str(box.headline).endswith("Don't move budget between channels yet; build the evidence first.")
    said = " ".join(_said(s) for s in (page, box, business.roadmap(f)))
    assert "second kind of model" not in said and "path to yes" not in said and not _offers(said)


def test_the_cross_check_still_says_what_kind_of_evidence_is_missing(no_step_yet):
    f = no_step_yet
    kind = "a second kind of model" if len(f.models) == 1 else "a test"
    assert f"evidence the models don't share, such as {kind}." in _said(business.diverge(f))


def test_one_channel_with_a_step_left_keeps_the_usual_words(no_step_yet):
    f = no_step_yet
    f.inp.grades["headline"][f.channels[0]]["raise_grade"] = {"action": grades.FIX_DATA, "also_needed": []}
    page = business.questions(business.Facts(f.inp))
    assert str(page.data["questions"][-1]["path"]) == "Each channel's own next step comes first."
    assert str(page.headline).endswith(" a path to yes.")


def test_an_engine_left_out_doesnt_bring_the_test_back():
    """Leaving an engine out can be what leaves one: the agreement answer's
    step then offered a test again."""
    def headline(fix):
        q = {k: {"letter": "A", "answer": "", "reason": "", "found": "", "fix": grades.FIX_NONE}
             for k in grades.QUESTIONS}
        q["agreement"].update(letter="C", fix=fix)
        return {"roi_grade": "A", "curve_grade": "A", "questions": q}
    alone = grades.exclusion_ceiling(headline(SECOND))["questions"]["agreement"]["fix"]
    assert alone == SECOND + " Bring it back once the reason no longer holds."
    two = grades.exclusion_ceiling(headline(grades.FIX_SETTLE))["questions"]["agreement"]["fix"]
    assert two.endswith(grades.EXCLUSION_FIX)


@pytest.mark.parametrize("why", [grades.ONE_ENGINE, grades.SAME_ENGINE])
def test_a_file_from_before_the_four_questions_is_read_too(why):
    """0.12.0 wrote "run a test" here, and the reason only in its caps."""
    h = {"raise_grade": {"action": "run a test"}, "set_by": {"hb": ["agreement not assessed: " + why]}}
    assert grades.needs_second_engine(h) is True
    assert grades.needs_second_engine({**h, "set_by": {}, "also_limited_by": h["set_by"]}) is True
    assert grades.needs_second_engine({**h, "set_by": {"hb": ["the predictive check failed"]}}) is False


def test_an_older_files_step_is_shown_without_the_test():
    assert grades.action_text({"action": VARY, "also_needed": [BEFORE]}) == SPEND_TOO


def test_the_report_in_french_says_it_too(one_engine):
    from rapid_mmm import i18n
    with i18n.use("fr"):
        f = _facts(one_engine)
        said = _said(business.executive(f)) + _said(business.roadmap(f))
    assert "deuxième type de modèle" in said
    assert "testez d'abord" not in said and "canaux testés" not in said


@pytest.fixture
def d_with_one_engine(hb_alone):  # noqa: F811
    """TV at D for its data: its steps then leave the second engine out,
    since they are the D answers' only."""
    inp = copy.copy(load(hb_alone / "report.json"))
    inp.grades = copy.deepcopy(inp.grades)
    h = inp.grades["headline"]["tv"]
    h["roi_grade"] = h["curve_grade"] = h["questions"]["data"]["letter"] = "D"
    h["questions"]["data"].update(answer="Blind", reason="its spend barely varies within regions", fix=VARY)
    h.update(next_step=VARY, raise_grade={"action": VARY, "also_needed": []})
    return business.Facts(inp)


def test_a_weaker_answer_doesnt_bring_the_test_back(d_with_one_engine):
    f = d_with_one_engine
    assert f.grade["tv"] == "D" and f.next_test() is None
    steps = json.dumps(appendix.four_answers(f, "tv")["steps"], default=str)
    assert "vary its spend more" in steps.lower() and "run a test" not in steps


def test_the_joined_action_offers_a_test_only_with_two_engines():
    assert str(answers._action(["vary"], "TV")) == "vary its spend more, by region or over time, or run a test"
    assert "test" not in str(answers._action(["vary", "second_model"], "TV", one_engine=True))
    assert "test" not in str(answers._action(["second_model"], "TV", one_engine=True))


def _questions(**fixes):
    return {k: {"letter": "C" if k in fixes else "A", "fix": fixes.get(k, grades.FIX_NONE)} for k in grades.QUESTIONS}


def test_the_second_engine_comes_before_the_spend_problem():
    qs = _questions(data=VARY, agreement=SECOND)
    r = grades.raise_grade(qs)
    assert r == {"action": SECOND, "also_needed": [VARY]} and grades.next_step(qs) == SECOND
    assert grades.action_text(r) == SPEND_TOO
    third = grades.QUESTION_FIX["checks"]
    r = grades.raise_grade(_questions(checks=third, data=VARY, agreement=SECOND))
    assert grades.action_text(r) == f"{SPEND_TOO} Also needed: {third}"
    # Blocked data still comes before everything.
    r = grades.raise_grade(_questions(data=grades.FIX_DATA, agreement=SECOND))
    assert r["action"] == grades.FIX_DATA
    # Two engines: as before.
    r = grades.raise_grade(_questions(data=VARY, agreement=grades.FIX_SETTLE))
    assert grades.action_text(r) == f"{VARY} Also needed: {grades.FIX_SETTLE}"


def test_the_report_and_the_dashboard_keep_that_order(d_with_one_engine):
    from rapid_mmm import dashboard, i18n
    f = d_with_one_engine
    h = f.inp.grades["headline"]["tv"]
    h["roi_grade"] = h["curve_grade"] = h["questions"]["data"]["letter"] = "C"
    h.update(raise_grade=grades.raise_grade(h["questions"]), next_step=grades.next_step(h["questions"]))
    steps = appendix.four_answers(f, "tv")["steps"]
    assert "second kind of model" in str(steps[0][1]) and "vary its spend more" in str(steps[1][1]).lower()
    labels = {"channels": {}, "models": {}}
    said = dashboard.raise_text(h["raise_grade"], labels)
    assert "fit a second engine on the same data first. Varying spend more" in said
    with i18n.use("fr"):
        said = dashboard.raise_text(h["raise_grade"], labels)
    assert "deuxième moteur" in said and "spend" not in said and "Varying" not in said


def test_the_grade_tools_sentence_has_a_translation():
    from rapid_mmm import i18n, known_text
    with i18n.use("fr"):
        said = known_text.known(SECOND, {})
    assert said and "deuxième moteur" in said and "test" not in said
