"""The four answers behind each grade, in the client report's words
(0.12.1, docs/design/grades_wording.md, approved 2026-12-21).

The answer word and letter come from grades.json; the reason, what was
found and the fix are the report's own client wording (report/answers.py),
keyed by the reason grading gives. A reason with no client wording stops
the report, so every reason grading can produce is checked here.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

import pytest

REQUIRED = os.environ.get("REQUIRE_REPORT") == "1"
for _mod in ("reportlab", "pypdf", "fontTools", "pandas"):
    if REQUIRED:
        __import__(_mod)
    else:
        pytest.importorskip(_mod)

from rapid_mmm import grades, grading, i18n, knowledge  # noqa: E402
from rapid_mmm.errors import InternalError  # noqa: E402
from rapid_mmm.report import answers, build_report  # noqa: E402
from rapid_mmm.report.model import texts  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
RUN_E = ROOT / "data" / "business_e" / "report.json"
RUN_F = ROOT / "data" / "business_f" / "report_2026-12-19.json"


@pytest.fixture(scope="module")
def rep_e():
    return build_report(RUN_E)


@pytest.fixture(scope="module")
def rep_f():
    return build_report(RUN_F)


@pytest.fixture(scope="module")
def rep_c():
    return build_report(ROOT / "data" / "business_c" / "report_2026-12-14.json")


def _grade_slide(rep, label):
    hits = [s for s in rep.slides if s.headline_rule == "deepdive.four_answers"
            and s.headline.startswith(label + " is graded")]
    assert len(hits) == 1, [s.headline for s in rep.slides if s.headline_rule == "deepdive.four_answers"]
    return hits[0]


def _rows(slide):
    return [[cl["t"] for cl in r["cells"]] for r in slide.data["rows"]]


# ---------- the approved worked examples ----------

def test_business_e_online_video_reads_as_approved(rep_e):
    s = _grade_slide(rep_e, "Online video")
    assert s.headline == "Online video is graded C, Unclear: the four questions behind it."
    assert _rows(s) == [
        ["Did the models pass their checks?", "Review: not yet checked on unseen weeks",
         "The models were fitted on every week, so none were left out to check their forecasts.",
         "Refit leaving out the last weeks, and check the forecast for them."],
        ["Can the data separate this channel?", "Blurred: it moves with other media, in high-sales weeks",
         "On air in 56% of weeks; its spend moves with display, out of home, paid social, streaming video and "
         "TV; the data narrowed the starting range by only 14%; its flights fall in high-sales weeks.",
         "Vary its spend more, by region or over time, and run flights in off-peak weeks, or run a test."],
        ["Do the models agree?", "Mixed: too uncertain to compare",
         "Each model's range is wider than its estimate itself (Hierarchical Bayesian 0.28–3.56, "
         "PyMC-Marketing 0.20–2.32, Meridian 0.39–3.76), so the models are too unsure to compare.",
         "Run a geo test on online video."],
        ["Has a test confirmed it?", "Set aside",
         "Test e-olv-heavy-up-ontario wasn't used to adjust the models. Its result's 90% range includes "
         "zero, and it may have measured more than online video's own effect.",
         "Re-read or rerun the set-aside test, or run a new geo test on online video."]]
    assert [r["cells"][1]["chip"] for r in s.data["rows"]] == ["C", "C", "C", "C"]
    assert s.data["below"] == [
        ["Grade C, Unclear.", "Move spend at most 5% per quarter (default) until the next step is done."],
        ["Start with:", "refit leaving out the last weeks, and check the forecast for them."],
        ["Also needed:", "vary its spend more, by region or over time, and run flights in off-peak weeks, or "
                         "run a test; run a geo test on online video, to settle which model is closer; re-read "
                         "or rerun the set-aside test, or run a new geo test on online video."]]
    assert answers.STANDING_LINE in s.footnotes


def test_business_f_paid_social_reads_as_approved(rep_f):
    s = _grade_slide(rep_f, "Paid social")
    assert _rows(s) == [
        ["Did the models pass their checks?", "Passed: their estimates settled",
         "Both models' estimates settled, and each forecast 10 of the 12 weeks it hadn't seen within its range.",
         "Nothing needed."],
        ["Can the data separate this channel?", "Clear: its spend varies enough to measure",
         "On air every week; spend varies 62% within a region; the data narrowed the models' starting range "
         "by 92–93%.", "Nothing needed."],
        ["Do the models agree?", "Mixed: their ranges only partly overlap",
         "Hierarchical Bayesian 1.27–1.63 per $1 against PyMC-Marketing 1.48–1.86: they overlap by 42% of the "
         "narrower range; agreeing needs half.", "Run a geo test on paid social."],
        ["Has a test confirmed it?", "No test yet: no test on record", "No test has measured paid social yet.",
         "Run a geo test on paid social."]]
    # Two answers hold the grade and ask for the same test: one next step.
    assert s.data["below"] == [
        ["Grade B, Likely.", "Move up to 15% per quarter (default), in steps, or run a test to unlock more."],
        ["Next step:", "run a geo test on paid social. It would settle which model is closer and confirm "
                       "the return."]]


# ---------- rules of the block ----------

def _q(letter, answer, reason, fix="Fix it.", question="checks"):
    return {"question": grades.QUESTION_TEXT[question], "answer": answer, "letter": letter, "reason": reason,
            "found": "", "evidence": "", "fix": fix, "models": ["m"]}


def _block(questions, grade, next_step, limit=None, limits_from="default", more=None):
    h = {"roi_grade": grade, "grade_words": grades.GRADE_WORDS[grade], "models": list({"m": 0, **(more or {})}),
         "questions": questions, "next_step": next_step,
         "buying": {"limit_pct": limit if limit is not None else grades.DEFAULT_BUYING_LIMITS[grade]}}
    models = {"m": {"engine": "x", "predictive_check": {"level": None},
                    "prior_check": {"fired": True, "media_share_ci": [0.06, 0.42], "low": 0.01, "high": 0.3},
                    "channels": {"tv": {"roi_ci": [1.0, 2.0], "components": {}}}}, **(more or {})}
    return answers.answer_block(h, models, channel="tv", lab="TV", low="TV", lows=lambda cs: ", ".join(cs),
                                engine={"m": "Hierarchical Bayesian"}, limits_from=limits_from)


def _range(*ci, fired=True):
    return {"prior_check": {"fired": fired, "media_share_ci": list(ci), "low": 0.01, "high": 0.3}, "channels": {}}


def test_an_answer_above_the_grade_needs_nothing_even_with_a_fix_of_its_own():
    q = {"checks": _q("B", "Review", "the sampler needs review", "Refit with longer sampling."),
         "data": _q("C", "Blurred", "its spend barely varies within regions", question="data"),
         "agreement": _q("A", "Agree", "the models' ranges agree", "None needed.", "agreement"),
         "test": _q("B", "None", "no test on record", "Run a geo test on tv.", "test")}
    b = _block(q, "C", "Vary its spend more (by region or over time), or run a test.")
    fixes = [r["fix"] for r in b["rows"]]
    assert fixes == ["Nothing needed.", "Vary its spend more, by region or over time, or run a test.",
                     "Nothing needed.", "Nothing needed."]
    assert b["steps"] == [["Next step:", "vary its spend more, by region or over time, or run a test."]]


@pytest.mark.parametrize("grade,limit,src,line", [
    ("A", 30, "default", "Move up to 30% per quarter (default), in the direction the models agree on."),
    ("B", 15, "default", "Move up to 15% per quarter (default), in steps, or run a test to unlock more."),
    ("C", 5, "default", "Move spend at most 5% per quarter (default) until the next step is done."),
    ("D", 0, "default", "Don't move spend on this figure: fix the model or the data first."),
    ("B", 10, "buying_limits.json", "Move up to 10% per quarter (your limit), in steps, or run a test to "
                                    "unlock more.")])
def test_the_buying_line_per_grade(grade, limit, src, line):
    assert answers.buying_line(grade, limit, src) == line


def test_a_b_grade_with_a_confirming_test_unlocks_more_through_the_next_step():
    assert answers.buying_line("B", 15, "default", test_confirmed=True,
                               next_action="run a geo test on TV") == \
        "Move up to 15% per quarter (default), in steps, or run a geo test on TV to unlock more."


def test_the_next_step_starts_with_the_question_grades_names():
    """Two answers at the grade with different fixes: "Start with:" is the
    one grades.json's next_step names, "Also needed:" the other."""
    q = {"checks": _q("A", "Passed", "the sampler settled", "None needed."),
         "data": _q("C", "Blurred", "a channel whose spend follows demand is over-credited",
                    "Add a demand proxy, or run a test.", "data"),
         "agreement": _q("C", "Mixed", "a model's range is wider than its estimate",
                         "A geo test settles which is closer.", "agreement"),
         "test": _q("B", "None", "no test on record", "Run a geo test on tv.", "test")}
    b = _block(q, "C", "Add a demand proxy, or run a test.")
    assert b["steps"][0] == ["Start with:", "add a measure of demand to the models, or run a test."]
    assert b["steps"][1] == ["Also needed:", "run a geo test on TV, to settle which model is closer."]


# ---------- the starting assumptions (issue 175) ----------

START_TITLE = "effect priors that allow media an implausible share of the outcome"
OLD_TITLE = "effect priors that imply media is most of revenue"         # in a grades file from before 0.12.4
KEPT = ("none yet. The model already has the recommended starting assumptions, and at this level of media spend they "
        "don't pass this check.")
REVIEW = "Review the model's setup and refit it."


def _start_d(fix, next_step=None, reason=START_TITLE, more=None, **others):
    qs = {k: _q("A", "Passed", "nothing found against it", "None needed.", k) for k in grades.QUESTIONS}
    checks = {**_q("D", "Failed", reason, fix), "models": list({"m": 0, **(more or {})})}
    return _block({**qs, "checks": checks, **others}, "D", next_step or fix, more=more)


def _cap(text):
    return text[0].upper() + text[1:]


@pytest.mark.parametrize("fix", grades.NO_START)
def test_the_next_step_says_when_no_step_raises_the_grade_yet(fix):
    """In grades.json's own words. There is nothing to fix first, so the
    line on spend doesn't ask for it."""
    b = _start_d(fix)
    assert b["rows"][0]["fix"] == fix
    assert [[lead, _cap(said)] for lead, said in b["steps"]] == [["Next step:", fix]]
    assert b["buying"] == "Don't move spend on this figure."


@pytest.mark.parametrize("fix,said", [
    (f"{grades.FIX_START} {grades.FIX_START_PYMC}", grades.START_FOR_CLIENT), (grades.FIX_START_PYMC, grades.START_FOR_CLIENT),
    (REVIEW, REVIEW)])                                          # a file from before 0.12.4, or another curve
def test_the_settings_are_a_step_in_client_words(fix, said):
    b = _start_d(fix)
    assert b["rows"][0]["fix"] == said and [[lead, _cap(x)] for lead, x in b["steps"]] == [["Next step:", said]]
    assert b["buying"] == "Don't move spend on this figure: fix the model or the data first."


def test_the_other_steps_come_after_the_one_that_doesnt_exist_yet():
    data = _q("D", "Blind", "its spend barely varies within regions", grades.FIX_VARIATION, "data")
    b = _start_d(f"{grades.FIX_START_KEPT} Refit the model before using it.", grades.FIX_START_KEPT,
                 f"{START_TITLE}; the sampler failed", data=data)
    assert b["rows"][0]["fix"] == f"{_cap(KEPT)} Refit the model before using it."
    assert b["steps"] == [["Next step:", KEPT], ["Also needed:", "refit the model before using it; vary its spend more, "
                                                                "by region or over time, or run a test."]]


def test_data_that_block_the_grade_come_before_the_starting_assumptions():
    """The check runs again on the mended data, so it isn't in the steps."""
    data = _q("D", "Blind", "the data check blocks: weeks are missing", grades.FIX_DATA, "data")
    b = _start_d(grades.FIX_START_KEPT, grades.FIX_DATA, data=data)
    assert [lead for lead, _ in b["steps"]] == ["Next step:"] and "none yet" not in b["steps"][0][1]
    assert b["buying"] == "Don't move spend on this figure: fix the model or the data first."


@pytest.mark.parametrize("reason", [START_TITLE, OLD_TITLE])
@pytest.mark.parametrize("more,fix,said", [
    (None, REVIEW, "The model's starting assumptions put media at 6% to 42% of revenue, and this check accepts 1% to "
     "30%."),
    # One range for both; a model that passes the check isn't in it.
    ({"n": _range(0.145, 3.1), "o": _range(0.001, 0.02, fired=False)}, REVIEW,
     "The models' starting assumptions put media at 6% to 310% of revenue, and this check accepts 1% to 30%."),
    ({"m": _range(0.0096, 0.3004)}, REVIEW,                      # never "1% to 30%" beside the same figures
     "The model's starting assumptions put media at 0.96% to 30.04% of revenue, and this check accepts 1% to 30%."),
    ({"m": _range(0.005, 0.300001)}, REVIEW,
     "The model's starting assumptions put media at 0.5% to 30.0001% of revenue, and this check accepts 1% to 30%.")])
def test_the_finding_gives_the_range_and_what_the_check_accepts(reason, more, fix, said):
    """It said "would put media at most of revenue", which is false of a
    range that ends at 42%."""
    b = _start_d(fix, reason=reason, more=more)
    assert b["rows"][0]["found"] == said
    assert b["rows"][0]["answer"] == "Failed: the starting assumptions are out of range"      # not "its setup needs review"


def test_the_french_line_says_it_too():
    with i18n.use("fr"):
        b = _start_d(grades.FIX_START_KEPT)
    assert b["steps"] == [["Prochaine étape\u00a0:", "aucune pour l'instant. Le modèle a déjà les hypothèses de départ "
                           "recommandées et, à ce niveau de dépenses médias, elles ne passent pas cette vérification."]]
    assert b["buying"] == "Ne pas déplacer de dépenses sur la base de ce chiffre."
    assert b["rows"][0]["found"] == (
        "Les hypothèses de départ du modèle attribuent aux médias de 6\u202f% à 42\u202f% du chiffre d'affaires, alors que "
        "cette vérification accepte de 1\u202f% à 30\u202f%.")


# ---------- every reason grading can give has client wording ----------

def _component_reasons() -> set[tuple[str, str]]:
    """Every piece grading.component_words can give, over each of its branches."""
    out = set()
    f_ok = {"on_air_share": 0.9, "within_geo_cv": 0.5, "pairs": [], "curve_identifiable": True}
    cases = []
    for conv in ("A", "B", "D"):
        for stuck in (False, True):
            cases.append(({"convergence": {"level": conv}}, dict(stuck=stuck)))
    fs = [f_ok, {**f_ok, "on_air_share": 0.05}, {**f_ok, "pairs": ["search", "tv"]},
          {**f_ok, "within_geo_cv": None}, {**f_ok, "within_geo_cv": 0.05}]
    priors = [{"level": "A", "contraction": 0.6}, {"level": "C", "contraction": 0.14},
              {"level": "D", "contraction": 0.0}, {"level": "D", "contraction": -0.45},
              {"level": "D", "contraction": 0.03}, {"level": None}]
    for ident in ("A", "C", "D"):
        for f in fs:
            for prior in priors:
                for data_lv in ("A", "C", "D"):
                    cases.append(({"identifiability": {"level": ident}},
                                  dict(f=f, prior=prior, data_lv=data_lv)))
    agreements = [{"level": "A", "value": {"verdict": "agree"}, "reason": "x"},
                  {"level": "C", "value": {"verdict": "inconclusive"}, "reason": "x"},
                  {"level": "B", "value": {"verdict": "inconclusive"}, "reason": "overlap by 42% of it"},
                  {"level": "B", "value": {"verdict": "inconclusive"}, "reason": "x"},
                  {"level": "C", "value": {"verdict": "outlier", "outlier": "pymc_fit"}, "reason": "x"},
                  {"level": "D", "value": {"verdict": "disagree"}, "reason": "x"},
                  {"level": None, "reason": grading.ANALYST_LEFT_OUT + "a written reason"}]
    for a in agreements:
        cases.append(({"agreement": a}, {}))
    exps = [{"level": "A", "value": {"records": [{"used_in_calibration": True}]}, "reason": "x"},
            {"level": "A", "value": {"records": [{}]}, "reason": "x"},
            {"level": "B", "reason": "x"}, {"level": "D", "reason": "x"},
            {"level": "B", "reason": grading.TOO_IMPRECISE}, {"level": "B", "reason": grading.NO_DIRECTION},
            *({"level": "B", "reason": grading.NO_DIRECTION, "value": {"records": [{"no_direction": True, k: True}]}}
              for k in ("used_in_calibration", "calibration_refused")),
            {"level": "C", "value": {"records": [{}]}, "reason": "; ".join(
                grading.CANT_COUNT + why for why in grading.TEST_FAULTS.values())},
            {"level": None, "value": {"records": [{}]}, "reason": "a readout that can't count"}]
    for e in exps:
        cases.append(({"experiment": e}, {}))
    cases.append(({"experiment": {"level": None, "reason": "no result yet"}}, dict(planned=True)))
    base = {"convergence": {"level": None}, "identifiability": {"level": "A"},
            "agreement": {"level": None, "reason": "one healthy engine"},
            "experiment": {"level": None, "reason": "no experiment on the channel"}}
    cases.append(({"convergence": {"level": "D"}}, dict(hf={"checks": {"Regions": "FAIL"}})))
    for comps, kw in cases:
        hf = kw.pop("hf", {})
        args = dict(stuck=False, data_lv="A", prior={"level": "A", "contraction": 0.6}, f=f_ok, planned=False)
        args.update(kw)
        words = grading.component_words({**base, **comps}, hf, **args)
        for comp, (level, text, _fix) in words.items():
            q = grades.COMPONENT_QUESTION[comp]
            out |= {(q, p) for p in text.split("; ")}
    return out


def every_reason() -> set[tuple[str, str]]:
    out = _component_reasons()
    for _key, q, _level, words, _fix in grades.CAP_QUESTION:
        out.add((q, words.format(rest="a reason")))
    titles = {e["id"]: e["title"] for e in knowledge.entries()}
    for eid, q in grades.ENTRY_QUESTION.items():
        t = titles[eid]
        out.add((q, t[:1].lower() + t[1:]))
    for zero in (True, False):
        rec = {"id": "t-1", "channel": "tv", "exclude_from_calibration": "a reason",
               "lift": {"ci": [-1.0, 2.0] if zero else [1.0, 2.0]}}
        out.add(("test", grading.set_aside_reason([rec], "tv")))
    out.add(("agreement", grades.EXCLUSION_WORDS))
    for q in grades.QUESTIONS:
        out.add((q, "nothing found against it"))
    return out


def test_every_reason_grading_can_give_has_client_wording():
    missing = []
    for q, piece in sorted(every_reason()):
        try:
            answers.parse(q, piece)
        except InternalError:
            missing.append((q, piece))
    assert missing == []


def test_the_reason_list_covers_every_knowledge_entry_and_cap():
    """The enumeration above can fail: it must hold every cap's words and every entry's title."""
    got = {p for _q, p in every_reason()}
    assert "the holdout check wasn't run: a reason" in got
    assert "the model is missing a region that is in its data" in got
    assert "flighted channels run in high-sales weeks" in got
    # The D identifiability branch (E's CRM, D's display) is enumerated.
    assert "the data didn't narrow the starting range" in got
    titles = {e["id"]: e["title"] for e in knowledge.entries()}
    assert {titles[e][:1].lower() + titles[e][1:] for e in grades.ENTRY_QUESTION} <= got
    assert {w.format(rest="a reason") for _k, _q, _l, w, _f in grades.CAP_QUESTION} <= got


def test_every_reason_has_a_finding_and_a_fix_on_the_slide():
    """Each piece also goes through answer_block at a letter that holds the
    grade, so its 'found' text and its action are exercised, not only the
    parse."""
    failures = []
    for q, piece in sorted(every_reason()):
        parsed = answers.parse(q, piece)
        aside = piece.startswith("test t-1 was set aside")
        # A piece with no action is one grading writes only at A (the
        # sampler settled, a test agrees): it never holds a grade.
        letter = "C" if aside or any(p.action for p in parsed) else "A"
        qs = {k: _q("A", "Passed", "nothing found against it", "None needed.") for k in grades.QUESTIONS}
        qs[q] = _q(letter, grades.SET_ASIDE if aside else "Mixed", piece, "A fix.", q)
        try:
            b = _block(qs, letter, "A fix.")
        except Exception as e:  # noqa: BLE001  (any failure is a finding)
            failures.append((q, piece, repr(e)))
            continue
        row = next(r for r in b["rows"] if r["q"] == q)
        if not row["found"] or (letter != "A" and row["fix"] == answers.NOTHING):
            failures.append((q, piece, row))
    assert failures == []


def test_narrowing_figures_are_one_clause_and_never_negative():
    """E's CRM: one model narrowed by 2%, the other not at all (−45%); D's
    paid social: three models, three figures. One clause each time."""
    said = "the data narrowed the starting range by only "
    out = answers._merge_narrowing([answers.narrowed(2), i18n.t(answers.NOT_NARROWED)])
    assert out == [said + "2%, or not at all"]
    out = answers._merge_narrowing(["x", answers.narrowed(33), answers.narrowed(23), answers.narrowed(38)])
    assert out == ["x", said + "23–38%"]


def test_a_prefix_never_swallows_a_reason_shaped_piece():
    """After "the holdout check wasn't run: ...", a second model's cap reason
    still has to be worded, or the report stops."""
    with pytest.raises(InternalError, match="no client wording"):
        answers.parse("checks", "the holdout check wasn't run: the export has no holdout; "
                                "the models can't be compared: x")


def test_a_reason_with_no_client_wording_stops_the_report():
    with pytest.raises(InternalError, match="no client wording"):
        answers.parse("data", "a reason grading has never given")


def test_a_prefixed_reason_takes_the_pieces_after_it():
    """The rest of "the models can't be compared: ..." can hold "; " itself
    (business D's preprocessing notes): those pieces are its, not reasons."""
    got = answers.parse("agreement", "the models can't be compared: a file was preprocessed; a column added "
                                     "(each region's population); a column dropped")
    assert len(got) == 1 and i18n.t(f"ans.short.{got[0].short}") == "a model wasn't compared"


# ---------- where grades appear ----------

def test_every_graded_deep_dive_is_followed_by_its_four_answers(rep_e):
    slides = rep_e.slides
    dives = [i for i, s in enumerate(slides) if s.kind == "deepdive"]
    assert dives
    for i in dives:
        nxt = slides[i + 1]
        assert nxt.headline_rule == "deepdive.four_answers", slides[i].headline
        assert len(nxt.data["rows"]) == 4
        assert answers.STANDING_LINE in slides[i].footnotes


def test_the_standing_line_is_on_the_executive_summary_and_a19(rep_e):
    exec_ = next(s for s in rep_e.slides if s.kicker == "EXECUTIVE SUMMARY")
    a19 = next(s for s in rep_e.slides if s.kicker.startswith("A19"))
    assert answers.STANDING_LINE in exec_.footnotes
    assert any(answers.STANDING_LINE in t for t in texts(a19))
    assert any("A: Confident. B: Likely. C: Unclear. D: Unreliable." in t for t in texts(a19))


def test_the_deep_dive_says_its_grade_in_the_new_words(rep_e):
    s = next(s for s in rep_e.slides if s.kind == "deepdive" and s.headline.startswith("Online video"))
    assert s.headline.endswith("; Unclear (C).")
    assert s.data["grade_text"].startswith("Unclear (C). Start with: refit leaving out the last weeks")
    assert ["IMPLICATION", "Move spend at most 5% per quarter (default) until the next step is done."] \
        in s.data["strip"]


def test_a_run_without_grades_has_no_four_answer_slides():
    rep = build_report(ROOT / "data" / "report.json")      # sample A: not graded
    assert not [s for s in rep.slides if s.headline_rule == "deepdive.four_answers"]


def test_an_ungraded_report_says_nothing_about_four_questions():
    """Sample A has no grades: A19 keeps the grade key without the four
    questions or the standing line, which speak of grades it doesn't have."""
    rep = build_report(ROOT / "data" / "report.json")
    a19 = next(s for s in rep.slides if s.kicker.startswith("A19"))
    text = " ".join(texts(a19))
    assert "A: Confident." in text
    assert "four questions" not in text and answers.STANDING_LINE not in text


def test_business_c_names_engines_not_grade_ids(rep_c):
    """Business C grades models as hb, pymc, robyn, meridian while its run
    names them hb_tuned, pymc_before ...: the answers' pages name engines."""
    ids = set(json.loads((ROOT / "data" / "business_c" / "grades.json").read_text(encoding="utf-8"))["models"])
    pages = [s for s in rep_c.slides if s.headline_rule == "deepdive.four_answers"]
    assert pages
    for s in pages:
        text = " ".join(texts(s))
        assert not [m for m in ids if re.search(rf"(?<![\w-]){re.escape(m)}(?![\w-])", text)], text
