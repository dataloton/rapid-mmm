"""Grades as four questions (0.12.1 item 2, docs/design/grades_framework.md).

Each answer is a word over the levels the rules already compute, so no
grade changes on C, D, E or F; every answer is shown with its reason and
carries three sentences (what was found, the evidence, the fix); the
weakest answer is the grade; buying limits come from one file beside
models.json; an engine left out needs a reason, keeps the original grade
in view and can't lift a grade above B."""

import json
from pathlib import Path

import pytest

pytest.importorskip("pandas")

from rapid_mmm import grades, grading, knowledge, registry
from rapid_mmm.errors import InternalError, UserValueError

ROOT = Path(__file__).resolve().parents[1]
BEFORE = json.loads((ROOT / "tests/fixtures/grades_before_questions.json").read_text(encoding="utf-8"))
DATASETS = ("business_c", "business_d", "business_e", "business_f")
F = ROOT / "data" / "business_f"


def f_pair() -> tuple[Path, dict]:
    """Business F's hb and PyMC-Marketing fits, the pair these rules were
    approved on. Meridian (added 2026-12-23) moves search to C;
    tests/test_business_f.py holds the grades of all three."""
    cfg, models = grading.load_manifest(F)
    return cfg, {m: models[m] for m in ("hb_fit", "pymc_fit")}


@pytest.fixture(scope="module")
def fresh():
    out = {}
    for name in DATASETS:
        cfg, models = f_pair() if name == "business_f" else grading.load_manifest(ROOT / "data" / name)
        out[name] = json.loads(json.dumps(grading.grade_dataset(cfg, models), default=float))
    return out


def _letters(g):
    return {"headline": {c: [h.get("roi_grade"), h.get("curve_grade")] for c, h in g["headline"].items()},
            "models": {m: {c: [u["roi_grade"], u["curve_grade"]] for c, u in v["channels"].items()}
                       for m, v in g["models"].items()}}


@pytest.mark.parametrize("name", DATASETS)
def test_every_grade_on_c_d_e_and_f_is_unchanged_and_is_the_weakest_answer(fresh, name):
    g = fresh[name]
    assert _letters(g) == BEFORE[name]
    for m, v in g["models"].items():
        for ch, u in v["channels"].items():
            assert grades.worst(a["letter"] for a in u["questions"].values()) == u["roi_grade"], (name, m, ch)
    for ch, h in g["headline"].items():
        if h.get("roi_grade"):
            assert grades.worst(a["letter"] for a in h["questions"].values()) == h["roi_grade"], (name, ch)
            assert h["grade_words"] == grades.GRADE_WORDS[h["roi_grade"]]


@pytest.mark.parametrize("name", DATASETS)
def test_the_committed_grades_carry_the_four_answers_each_with_its_reason_and_three_sentences(name):
    g = json.loads((ROOT / "data" / name / "grades.json").read_text(encoding="utf-8"))
    units = [u for v in g["models"].values() for u in v["channels"].values()]
    units += [h for h in g["headline"].values() if h.get("roi_grade")]
    assert units
    for u in units:
        assert list(u["questions"]) == list(grades.QUESTIONS)
        if u.get("roi_grade"):
            assert grades.worst(a["letter"] for a in u["questions"].values()) == u["roi_grade"]
        for q, a in u["questions"].items():
            assert a["answer"] == grades.ANSWER_WORDS[q][a["letter"]] or \
                (q, a["answer"], a["letter"] in "BC") == ("test", grades.SET_ASIDE, True), a
            assert a["reason"].strip() and grades.answer_text(a) == f"{a['answer']}: {a['reason']}"
            for s in ("found", "evidence", "fix"):
                assert a[s].strip() and a[s].endswith("."), (q, s, a[s])
    summary = (ROOT / "data" / name / "grades_summary.md").read_text(encoding="utf-8")
    for ch, h in g["headline"].items():
        for a in (h.get("questions") or {}).values():   # every answer is shown with its reason
            assert grades._cell(grades.answer_text(a)) in summary, (ch, a["answer"])


def test_the_2026_12_19_runs_own_grades_are_a_fresh_grading_of_its_pair(fresh):
    kept = json.loads((F / "grades_2026-12-19" / "grades.json").read_text(encoding="utf-8"))
    assert kept["headline"] == fresh["business_f"]["headline"]

    # The kept file names each export relative to the repository; a fresh
    # grading of the pair has the full path. Everything else must match.
    def graded(g):
        return {m: {k: v for k, v in g["models"][m].items() if k != "export"} for m in g["models"]}
    assert graded(kept) == graded(fresh["business_f"])
    for m, v in kept["models"].items():
        assert fresh["business_f"]["models"][m]["export"].replace("\\", "/").endswith(v["export"])


def test_business_f_social_reads_as_the_approved_example():
    """On the pair it was approved on, in the 2026-12-19 run's own grades."""
    h = json.loads((F / "grades_2026-12-19" / "grades.json").read_text(encoding="utf-8"))["headline"]["social"]
    q = h["questions"]
    assert [grades.answer_text(q[k]) for k in grades.QUESTIONS] == [
        "Passed: the sampler settled", "Clear: its spend varies enough to measure",
        "Mixed: ranges overlap 42%", "None: no test on record"]
    assert "R-hat 1.009" in q["checks"]["evidence"] and "R-hat 1.007" in q["checks"]["evidence"]
    assert "on air every week" in q["data"]["evidence"].lower() and "62% within a region" in q["data"]["evidence"]
    assert "hb_fit 1.27–1.63 against pymc_fit 1.48–1.86" in q["agreement"]["evidence"]
    assert q["test"]["fix"] == "Run a geo test on social."
    assert (h["roi_grade"], h["grade_words"], h["buying"]["limit_pct"]) == ("B", "Likely", 15)
    assert h["next_step"] == q["agreement"]["fix"]          # the first of the weakest answers


def test_business_f_search_and_social_with_meridian_in():
    """The committed grades (2026-12-23). Search: Meridian is the outlier, so
    C and a geo test first. Social: still B, but Meridian's divergences make
    a refit the first step, with the geo test after it."""
    head = json.loads((F / "grades.json").read_text(encoding="utf-8"))["headline"]
    h, q = head["search"], head["search"]["questions"]
    assert [grades.answer_text(q[k]) for k in grades.QUESTIONS] == [
        "Review: the sampler needs review", "Clear: its spend varies enough to measure",
        "Mixed: one model is the outlier (meridian_fit)", "None: no test on record"]
    assert "hb_fit 3.01–4.05 against pymc_fit 2.76–3.62 against meridian_fit 4.21–6.42" in q["agreement"]["evidence"]
    assert "12 divergent draws" in q["checks"]["evidence"] and q["checks"]["models"] == ["meridian_fit"]
    assert (h["roi_grade"], h["grade_words"], h["buying"]["limit_pct"]) == ("C", "Unclear", 5)
    assert h["next_step"] == q["agreement"]["fix"] == "A geo test settles which is closer."
    s = head["social"]
    assert (s["roi_grade"], s["buying"]["limit_pct"]) == ("B", 15)
    assert s["next_step"] == s["questions"]["checks"]["fix"] == "Refit with longer sampling."
    assert s["raise_grade"]["also_needed"] == ["A geo test settles which is closer.", "Run a geo test on social."]


@pytest.mark.parametrize("source", ["committed", "fresh"])
def test_a_channel_whose_tests_were_set_aside_reads_set_aside(fresh, source):
    """Business E's online video, search and social tests were excluded
    from calibration: the test answer says so, never "None" beside a note on
    that readout. TV's test counts, so it keeps its own answer. The letter
    is the one the rules give (no grade changes)."""
    g = fresh["business_e"] if source == "fresh" else \
        json.loads((ROOT / "data/business_e/grades.json").read_text(encoding="utf-8"))
    for ch, test in (("olv", "e-olv-heavy-up-ontario"), ("search", "e-search-pause-west"),
                     ("social", "e-social-double-quebec")):
        for u in [*(v["channels"][ch] for v in g["models"].values()), g["headline"][ch]]:
            t = u["questions"]["test"]
            assert t["answer"] == grades.SET_ASIDE and t["letter"] in ("B", "C"), t
            assert t["reason"].startswith(f"test {test} wasn't used to adjust the models"), t
    olv = g["headline"]["olv"]["questions"]["test"]
    assert olv["reason"].startswith(
        "test e-olv-heavy-up-ontario wasn't used to adjust the models. Its result's 90% range includes zero")
    assert grades.answer_text(olv).startswith(
        "Set aside: test e-olv-heavy-up-ontario wasn't used to adjust the models. "
        "Its result's 90% range includes zero")
    assert g["headline"]["tv"]["questions"]["test"]["answer"] != grades.SET_ASIDE


def test_grades_never_carry_the_answer_key_or_a_persons_name():
    """Registry notes are the analyst's record and cite the answer key and
    a person (business E's set-aside reasons): no grades file repeats them.
    The allowed mentions say grading reads none: the summary's "Grades never
    read the truth." and the JSON's "reads_truth": false."""
    for name in DATASETS:
        for f in ("grades.json", "grades_summary.md"):
            text = (ROOT / "data" / name / f).read_text(encoding="utf-8")
            text = text.replace("Grades never read the truth.", "").replace('"reads_truth": false', "")
            low = text.lower()
            assert "truth" not in low and "true lift" not in low and "youssef" not in low, (name, f)


def _rec(i, **kw):
    return {"id": i, "channel": "olv", "lift": {"estimate": -1.0, "ci": [-2.0, 1.0]}, **kw}


def test_set_aside_only_when_every_test_on_the_channel_was_set_aside_by_a_person():
    aside = _rec("a", exclude_from_calibration="a person's reason, citing test_truth.json")
    assert grading.set_aside_reason([aside], "olv") == \
        "test a wasn't used to adjust the models. Its result's 90% range includes zero"
    clear = _rec("f", exclude_from_calibration="a reason", lift={"ci": [1.0, 2.0]})
    assert grading.set_aside_reason([clear], "olv") == "test f wasn't used to adjust the models"
    assert grading.set_aside_reason([aside], "tv") is None
    planned = {"id": "b", "channel": "olv", "status": "planned"}
    assert grading.set_aside_reason([aside, planned], "olv") is None          # a planned test is still coming
    assert grading.set_aside_reason([aside, _rec("c")], "olv") is None        # a test that counts
    swap = _rec("d", exclude_from_calibration=registry.SWAP_REASON)
    assert grading.set_aside_reason([swap], "olv") is None                    # set aside by the registry's rule
    assert grading.set_aside_reason([aside, _rec("e", design_type="factorial", channel=None,
                                                 channels=["olv", "tv"])], "olv") is None


def test_set_aside_replaces_the_word_not_the_letter_or_the_binding_words():
    graded = {"roi_grade": "C", "set_by": ["no experiment backing"], "also_limited_by": []}
    a = grades.answer_questions(graded, {}, [("converged-but-wrong", "C", "Converged but wrong")],
                                {"test": "test x set aside"}, "olv", set_aside="test x wasn't used to adjust the models")
    assert (a["test"]["answer"], a["test"]["letter"]) == ("Set aside", "C")
    assert a["test"]["reason"].startswith("test x wasn't used to adjust the models; ")
    assert "converged but wrong" in a["test"]["reason"].lower()     # what set the letter stays in the reason


def test_an_entrys_own_step_on_one_model_leaves_the_others_as_they_are():
    graded = {"roi_grade": "D", "set_by": ["kb"], "also_limited_by": []}
    entries = [("priors-imply-absurd-media-share", "D", "Effect priors that allow media an implausible share of the outcome"),
               ("baseline-level-tradeoff", "D", "The baseline trades off with media")]
    plain, own = (grades.answer_questions(graded, {}, entries, {}, "tv", entry_fix=fix)["checks"]["fix"]
                  for fix in (None, {"priors-imply-absurd-media-share": grades.FIX_START}))
    assert plain == grades.QUESTION_FIX["checks"] and own == f"{grades.FIX_START} {plain}"
    # None: the export doesn't say what the model started from.
    assert grades.answer_questions(graded, {}, entries, {}, "tv", entry_fix={entries[0][0]: None})["checks"]["fix"] == plain


def test_an_answer_without_a_step_yet_says_so_first():
    """Even when another entry, listed before it, has a step of its own."""
    graded = {"roi_grade": "D", "set_by": ["kb"], "also_limited_by": []}
    entries = [("stuck-chain-or-competing-modes", "D", "Stuck chain"),
               ("priors-imply-absurd-media-share", "D", "Effect priors that allow media an implausible share")]
    fix = grades.answer_questions(graded, {}, entries, {}, "tv",
                                  entry_fix={entries[1][0]: grades.FIX_START_COUNT})["checks"]["fix"]
    first, *rest = grades._sentences(fix)
    assert first == "None yet." and fix.startswith(grades.FIX_START_COUNT) and rest[1:]


@pytest.mark.parametrize("fixes,said", [
    ([grades.FIX_START_KEPT, grades.FIX_START_PYMC], grades.FIX_START_KEPT),     # one fails with the settings, one without
    ([grades.FIX_START, grades.FIX_START_KEPT], grades.FIX_START_KEPT),
    ([grades.FIX_START_COUNT, grades.FIX_START_COUNT], grades.FIX_START_COUNT),
    ([grades.FIX_START_COUNT, grades.FIX_START_KEPT], grades.FIX_START_KEPT),    # one reason is enough
    ([grades.FIX_START_EITHER, grades.FIX_START_KEPT], grades.FIX_START_KEPT),
    ([f"{grades.FIX_START} Refit with longer sampling.", f"{grades.FIX_START_KEPT} Rerun it."],
     f"{grades.FIX_START_KEPT} Refit with longer sampling. Rerun it."),
    ([grades.FIX_START, grades.FIX_START_PYMC], f"{grades.FIX_START} {grades.FIX_START_PYMC}"),
    ([f"{grades.FIX_VARIATION} Refit it.", "Refit it."], f"{grades.FIX_VARIATION} Refit it.")])
def test_a_channels_fix_doesnt_offer_settings_that_dont_raise_it(fixes, said):
    """A channel's grade is its lowest model's: the settings one model lacks
    raise nothing while another fails with them. Each sentence appears once."""
    q = {"letter": "D", "reason": "r", "found": "R.", "evidence": "E.", "answer": "No"}
    per_model = {f"m{i}": {"questions": dict.fromkeys(grades.QUESTIONS, {**q, "fix": fix})} for i, fix in enumerate(fixes)}
    assert grades.headline_questions(per_model, list(per_model))["checks"]["fix"] == said


def test_every_knowledge_entry_and_every_cap_belongs_to_one_question():
    assert {e["id"] for e in knowledge.entries()} <= set(grades.ENTRY_QUESTION)
    every = grades.grade_channel({"convergence": None, "identifiability": "A", "agreement": None,
                                  "experiment": None, "kb": "A"},
                                 contradicted=True, shared_blind_spot=True, ppc_failed=True, robyn=False,
                                 health_failed=True, not_assessed_why={"agreement": "one healthy engine"},
                                 prior_check_not_assessed="why", data_blocked="repeated weeks")
    more = grades.grade_channel({"convergence": "A", "identifiability": "A", "agreement": "A",
                                 "experiment": "A", "kb": "A"}, robyn=True, health_unknown=True,
                                predictive_check_not_assessed=grading.NO_HOLDOUT)
    for reason in [*every["set_by"], *every["also_limited_by"], *more["set_by"], *more["also_limited_by"]]:
        if reason not in grades.COMPONENT_QUESTION:
            q, level, _, _ = grades.cap_question(reason)
            assert q in grades.QUESTIONS and level in grades.GRADES
    with pytest.raises(InternalError, match="belongs to no question"):
        grades.cap_question("a cap nobody wrote")


CAP_FLAGS = [
    ({"data_blocked": "repeated weeks"}, "data"), ({"contradicted": True}, "test"),
    ({"shared_blind_spot": True}, "data"), ({"ppc_failed": True}, "checks"),
    ({"predictive_check_not_assessed": "no holdout"}, "checks"), ({"prior_check_not_assessed": "why"}, "test"),
    ({"robyn": True}, "checks"), ({"health_failed": True}, "checks"), ({"health_unknown": True}, "checks"),
]
CAP_COMPONENTS = [("experiment", "test"), ("agreement", "agreement"), ("convergence", "checks")]


@pytest.mark.parametrize("flag,question", CAP_FLAGS)
def test_each_caps_question_and_level_are_grade_channels_own(flag, question):
    """Every component A, one cap on: grade_channel's grade is that cap's
    level, and cap_question must give the same level and the expected
    question (a copied level that drifted would show the wrong letter)."""
    comps = {"convergence": "A", "identifiability": "A", "agreement": "A", "experiment": "A", "kb": "A"}
    g = grades.grade_channel(comps, **flag)
    caps = [r for r in g["set_by"] if r not in grades.COMPONENT_QUESTION]
    assert len(caps) == 1, g
    assert grades.cap_question(caps[0])[:2] == (question, g["roi_grade"])


@pytest.mark.parametrize("comp,question", CAP_COMPONENTS)
def test_each_not_assessed_cap_has_grade_channels_level(comp, question):
    comps = {"convergence": "A", "identifiability": "A", "agreement": "A", "experiment": "A", "kb": "A",
             comp: None}
    g = grades.grade_channel(comps, not_assessed_why={"agreement": "the model failed health"})
    caps = [r for r in g["set_by"] if r not in grades.COMPONENT_QUESTION]
    assert len(caps) == 1, g
    assert grades.cap_question(caps[0])[:2] == (question, g["roi_grade"])


def test_the_data_answer_names_every_cause_and_never_rounds_onto_a_threshold():
    comps = {"convergence": {"level": "A"}, "identifiability": {"level": "C"},
             "agreement": {"level": None, "reason": "one healthy engine"},
             "experiment": {"level": None, "reason": "no experiment on the channel"}}
    f = {"on_air_share": 0.95, "within_geo_cv": 0.097, "pairs": ["search", "tv"], "curve_identifiable": True}
    prior = {"level": "A", "contraction": 0.6}
    words = grading.component_words(comps, {}, stuck=False, data_lv="C", prior=prior, f=f, planned=False)
    assert words["identifiability"][1] == "its spend moves with search, tv; its spend barely varies within regions"
    ev = grading.question_evidence("olv", {**comps, "agreement": {"level": None, "reason": "one healthy engine"}},
                                   {}, {"reason": "x"}, None, f, prior, None, False, None)
    assert "spend varies 9.7% within a region" in ev["data"] and "10%" not in ev["data"]
    assert grading._pct(0.0999, 0.10) == "9.99%" and grading._pct(0.62, 0.10) == "62%"


@pytest.mark.parametrize("share, said", [
    ([0.012, 0.3004], "1% to 30.04%"), ([0.0096, 0.246], "0.96% to 25%"), ([0.0999, 0.43], "10% to 43%"),
    ([0.0104, 0.2996], "1% to 30%")])                                                                 # inside the limits
def test_a_range_that_fails_the_check_never_reads_as_its_limits(tmp_path, share, said):
    """1.2% to 30.04% gave a D, and the evidence beside it read "1% to 30%"."""
    (tmp_path / "prior_check.json").write_text(json.dumps({"gate": {"media_share": {"ci": share}}}), encoding="utf-8")
    gate = grading.prior_check(tmp_path)
    assert gate["fired"] == (share[0] < 0.01 or share[1] > 0.30)
    assert gate["detail"] == f"media's prior share of the outcome is {said} (90%)"
    f = {"on_air_share": 1, "within_geo_cv": 0.5, "pairs": [], "curve_identifiable": True}
    none = {"level": None, "reason": "x"}
    seen = grading.question_evidence("tv", {"agreement": none, "experiment": none}, {}, none, gate, f,
                                     {"level": "A", "contraction": 0.6}, None, False, None)
    assert f"the priors put media at {said} of the outcome" in seen["checks"]


def test_the_lowest_answer_must_be_the_grade():
    graded = {"roi_grade": "A", "set_by": ["convergence"], "also_limited_by": []}
    with pytest.raises(InternalError, match="isn't the grade"):
        grades.answer_questions(graded, {"convergence": ("D", "the sampler failed", "Refit.")}, [], {}, "tv")


def test_buying_limits_default_to_30_15_5_0_and_come_from_one_file(tmp_path):
    assert grading.read_buying_limits(tmp_path)["limits"] == {"A": 30, "B": 15, "C": 5, "D": 0}
    (tmp_path / "buying_limits.json").write_text('{"A": 20, "B": 10, "C": 2.5, "D": 0}', encoding="utf-8")
    lim = grading.read_buying_limits(tmp_path)
    assert (lim["limits"]["C"], lim["from"]) == (2.5, "buying_limits.json")
    assert "Up to 10% of the channel's current spend per quarter (buying_limits.json)" in grades.buying("B", lim)["text"]
    for bad in ('{"A": 10, "B": 20, "C": 5, "D": 0}', '{"A": 30, "B": 15, "C": 5}', '{"A": 130, "B": 15, "C": 5, "D": 0}',
                '{"A": true, "B": 0, "C": 0, "D": 0}'):
        (tmp_path / "buying_limits.json").write_text(bad, encoding="utf-8")
        with pytest.raises(UserValueError):
            grading.read_buying_limits(tmp_path)


def test_leaving_an_engine_out_needs_a_reason_and_keeps_the_original_grade_in_view(monkeypatch):
    cfg, models = f_pair()
    ceilinged = []                      # grading must apply the B ceiling to every channel with an exclusion
    real = grades.exclusion_ceiling
    monkeypatch.setattr(grades, "exclusion_ceiling", lambda h: ceilinged.append(h["models"]) or real(h))
    g = grading.grade_dataset(cfg, models, exclude={"social": {"pymc_fit": "its social spend is mis-mapped"}})
    assert ceilinged == [["hb_fit"]]
    h = g["headline"]["social"]
    assert h["models"] == ["hb_fit"] and h["excluded"] == {"pymc_fit": "its social spend is mis-mapped"}
    assert grades.answer_text(h["questions"]["agreement"]) == "Mixed: only one model compared"
    assert (h["roi_grade"], h["original"]["roi_grade"]) == ("C", "B")
    assert g["headline"]["tv"]["roi_grade"] == "B" and "excluded" not in g["headline"]["tv"]
    assert g["exclusions"] == {"social": {"pymc_fit": "its social spend is mis-mapped"}}
    assert "Left out by the analyst: pymc_fit (its social spend is mis-mapped)" in grades.summary_markdown(
        json.loads(json.dumps(g, default=float)))
    for bad in ({"social": {"pymc_fit": " "}}, {"radio": {"pymc_fit": "x"}}, {"social": {"robyn": "x"}},
                {"social": {"pymc_fit": "x", "hb_fit": "y"}}):       # the last leaves no healthy model
        with pytest.raises(UserValueError):
            grading.check_exclusions(bad, ["tv", "social"], ["hb_fit", "pymc_fit"], ["hb_fit", "pymc_fit"])


def test_leaving_an_engine_out_cant_lift_a_grade_above_b():
    q = {k: {"letter": "A", "answer": grades.ANSWER_WORDS[k]["A"], "reason": "fine", "found": "Fine.",
             "evidence": "E.", "fix": grades.FIX_NONE} for k in grades.QUESTIONS}
    h = grades.exclusion_ceiling({"roi_grade": "A", "curve_grade": "A", "questions": q, "stability": {}})
    assert (h["roi_grade"], h["curve_grade"], "stability" in h) == ("B", "B", False)
    assert grades.answer_text(h["questions"]["agreement"]).startswith("Mixed: fine; an engine was left out")
    assert grades.worst(a["letter"] for a in h["questions"].values()) == "B"
    assert h["questions"]["agreement"]["fix"] == grades.EXCLUSION_FIX
    assert grades.next_step(h["questions"]) == grades.EXCLUSION_FIX and h["exclusion_ceiling"] == "B"
    c = {"roi_grade": "C", "curve_grade": "D", "questions": q}
    assert grades.exclusion_ceiling(c)["roi_grade"] == "C"


def test_the_grade_tool_returns_the_four_answers(tmp_path):
    out = grading.grade_models(dataset=str(F), out_dir=str(tmp_path / "g"))
    h = out["headline"]["social"]
    assert list(h["questions"]) == list(grades.QUESTIONS) and h["buying"]["limit_pct"] == 15
    assert out["buying_limits"]["from"] == "default"
    assert "## Four questions per channel" in out["summary"] and "Mixed: ranges overlap 42%" in out["summary"]
