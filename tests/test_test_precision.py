"""What a test must show before it confirms or contradicts a model (0.12.2).

A test too noisy to contradict anything used to give A, whatever it had
measured. Now it must be clear on its own, about what the model explains,
and pass its own analysis's checks (docs/DECISIONS.md, 2026-12-24).
"""

from __future__ import annotations

import json
import shutil
from itertools import permutations
from pathlib import Path

import pytest

pytest.importorskip("pandas")

from rapid_mmm import calibrate, converted_prior, grades, grading, registry  # noqa: E402
from rapid_mmm.report import appendix  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
F = ROOT / "data" / "business_f"
# Illustrative values, not measured: a loss the models expect, and an error
# as large as three quarters of it.
EXPECTED = -1_250_000.0
NOISY = 950_000.0
MODEL = {"outcome": "revenue", "outcome_kind": None, "currency": "CAD", "source": None}


def rec(exp_id: str, estimate: float, se: float, *, lift: dict | None = None, **more) -> dict:
    return {"id": exp_id, "channel": "tv", "design_type": "go_dark", "weeks": 8, "outcome": "revenue",
            "currency": "CAD", "geos": {"treatment": ["a", "b"], "control": ["c", "d"]},
            "lift": {"estimate": estimate, "se": se, **(lift or {})}, **more}


@pytest.fixture
def component(monkeypatch):
    """experiment_component with the model's prediction given."""
    seen = []
    monkeypatch.setattr(converted_prior, "region_history", lambda *a, **k: {})

    class Results:
        period = None

    def run(*records, status="pass", predicted=None, info=None, model=MODEL):
        draws = predicted or [EXPECTED * f for f in (0.95, 1.0, 1.05)]
        monkeypatch.setattr(converted_prior, "predict_experiment", lambda r, record, hist: seen.append(record) or draws)
        checks = {r["id"]: {"status": status if isinstance(status, str) else status[r["id"]]} for r in records}
        return grading.experiment_component(Results(), info or {}, "tv", records, checks, None, "geo", "date",
                                            model=model)
    run.seen = seen
    return run


# ---------- precision ----------

@pytest.mark.parametrize("estimate", [EXPECTED, 0.0, 250_000.0])
def test_a_noisy_test_confirms_nothing_whatever_it_measured(component, estimate):
    comp, contradicted = component(rec("t", estimate, NOISY))
    assert (comp["level"], contradicted) == ("B", False)
    assert comp["reason"] == grading.TOO_IMPRECISE and comp["value"]["records"][0]["too_imprecise"] is True


def test_a_precise_test_still_confirms_or_contradicts(component):
    comp, contradicted = component(rec("t", EXPECTED, 300_000.0))
    assert (comp["level"], contradicted) == ("A", False)
    assert "too_imprecise" not in comp["value"]["records"][0]       # grades files written before stay as they are
    assert component(rec("t", 0.0, 150_000.0))[0]["level"] == "D"


def test_a_noisy_test_doesnt_lower_what_another_test_confirms(component):
    good, noisy = rec("good", EXPECTED, 300_000.0), rec("noisy", 0.0, NOISY)
    assert component(good, noisy)[0]["level"] == component(noisy, good)[0]["level"] == "A"
    # One that contradicts still decides.
    assert component(rec("bad", 0.0, 150_000.0), noisy)[0]["level"] == "D"


def test_a_flagged_test_reads_as_before(component):
    comp, _ = component(rec("t", 0.0, NOISY), status="warn")
    assert comp["level"] == "B" and comp["reason"] == "readout flagged for review"


def test_the_fix_asks_for_a_more_precise_test():
    assert grades.fix_routes([grades.FIX_RERUN_PRECISE], "tv") == {grades.ROUTE_TEST}


# ---------- H1: the total error, and the recorded range, for A and for D ----------

def test_a_needs_zero_outside_the_range_the_record_gives(component):
    """6 regions, t with 5 degrees of freedom: 2.015 standard errors a side."""
    draws = [-200.0, -180.0, -160.0]
    small = {"ci": [-381.5, 21.5], "ci_level": 0.9}
    comp, _ = component(rec("t", -180.0, 100.0, lift=small), predicted=draws)
    assert (comp["level"], comp["reason"]) == ("B", grading.TOO_IMPRECISE)       # was A: 1.8 standard errors
    assert component(rec("t", -180.0, 100.0), predicted=draws)[0]["level"] == "A"          # no range on record
    clear = {"ci": [-340.0, -20.0], "ci_level": 0.9}
    assert component(rec("t", -180.0, 100.0, lift=clear), predicted=draws)[0]["level"] == "A"


def test_a_needs_zero_outside_the_range_with_structural_spread(component):
    draws = [-320.0, -300.0, -280.0]
    assert component(rec("t", -300.0, 100.0), predicted=draws)[0]["level"] == "A"
    spread = rec("t", -300.0, 100.0, lift={"structural_sd": 300.0, "ci": [-464.5, -135.5], "ci_level": 0.9})
    comp, _ = component(spread, predicted=draws)
    assert (comp["level"], comp["reason"]) == ("B", grading.TOO_IMPRECISE)


def test_d_reads_the_same_total_error_as_a(component):
    """Measured 0 against a predicted 300: 3 standard errors on se alone, 1.3
    with the spread between places and weeks."""
    draws = [299.0, 300.0, 301.0]
    comp, contradicted = component(rec("t", 0.0, 100.0), predicted=draws)
    assert (comp["level"], contradicted) == ("D", True)
    comp, contradicted = component(rec("t", 0.0, 100.0, lift={"structural_sd": 200.0}), predicted=draws)
    assert (comp["level"], contradicted) == ("B", False)


def test_d_never_rests_on_a_range_narrower_than_the_records_own(component):
    """Measured 0, predicted 180, standard error 100: outside a normal range
    (164), inside the test's own (201)."""
    draws = [179.0, 180.0, 181.0]
    normal = {"ci": [-164.5, 164.5], "ci_level": 0.9}
    assert component(rec("t", 0.0, 100.0, lift=normal), predicted=draws)[1] is True
    small = {"ci": [-201.5, 201.5], "ci_level": 0.9}
    comp, contradicted = component(rec("t", 0.0, 100.0, lift=small), predicted=draws)
    assert (comp["level"], contradicted) == ("B", False)
    # The side that matters is the one facing the prediction.
    one_side = {"ci": [-400.0, 164.5], "ci_level": 0.9}
    assert component(rec("t", 0.0, 100.0, lift=one_side), predicted=draws)[1] is True
    # The same range recorded at 95% is that much narrower at 90%.
    at_95 = {"ci": [-201.5, 201.5], "ci_level": 0.95}
    assert component(rec("t", 0.0, 100.0, lift=at_95), predicted=draws)[1] is True


def test_the_recorded_range_leaves_the_normal_case_exactly_as_it_was():
    draws = [100.0, 200.0, 300.0]
    plain = grades.contradiction(0.0, 100.0, draws)
    assert plain == grades.contradiction(0.0, 100.0, draws, recorded=([-100.0, 100.0], 0.9))
    assert plain == grades.contradiction(0.0, 100.0, draws, recorded=([None, None], 0.9))


def test_an_answer_the_recorded_range_overturns_shows_that_range():
    """Or the row would show a range that excludes zero beside "agrees"."""
    out = grades.contradiction(0.0, 100.0, [180.0], recorded=([-201.5, 201.5], 0.9))
    assert out["contradicts"] is False and out["interval"][1] < 0 < out["interval_recorded"][1]


# ---------- M1: a model that predicts no direction ----------

STRADDLING = [-1000.0 + 2 * i for i in range(1000)]


@pytest.mark.parametrize("predicted", [STRADDLING, [0.0] * 5, [-600.0 + 2.1 * i for i in range(1000)]])
@pytest.mark.parametrize("estimate", [-500.0, 500.0])
def test_a_model_with_no_direction_isnt_confirmed_by_either_sign(component, predicted, estimate):
    se = 400.0 if predicted[0] == 0.0 else 100.0         # wide enough not to contradict an exact 0
    est = estimate * (1.4 if predicted[0] == 0.0 else 1)
    if predicted[0] == 0.0:
        assert grades.lift_is_clear(est, 1.0, predicted) is False
        return
    comp, contradicted = component(rec("t", est, se), predicted=predicted)
    assert (comp["level"], contradicted) == ("B", False)
    assert comp["reason"] == grading.NO_DIRECTION          # the test is precise: a longer one wouldn't help
    assert comp["value"]["records"][0].get("too_imprecise") is None


# ---------- H2: a test that can't count ----------

FAILED_PLACEBO = {"methods": {"placebo_did": {"false_positive_check": {
    "passes": False, "excluded_zero": 9, "held_out": 20, "allowed": 4}, "placebos": {"effective": 30}}}}
FAILED_SYNTHETIC = {"methods": {"causalpy": {
    "sampler": {"mcmc": True, "max_r_hat": 1.0, "divergences": 0, "draws": 4000, "min_ess_bulk": 1000.0},
    "pre_fit_r2": {"a": -0.4}}}}
FAULTS = {"outcome": {"outcome": "orders", "currency": None}, "currency": {"currency": "EUR"},
          "methods_disagree": {"analysis": {"verdict": "disagree"}},
          "failed_checks": {"analysis": FAILED_PLACEBO}}


@pytest.mark.parametrize("fault", [*FAULTS, "synthetic"])
@pytest.mark.parametrize("estimate,se", [(EXPECTED, 100_000.0), (0.0, 100_000.0), (0.0, NOISY)])
def test_a_test_with_a_fault_cant_count(component, fault, estimate, se):
    """Neither A nor D nor "no test": C, with the fault named."""
    more = FAULTS.get(fault) or {"analysis": FAILED_SYNTHETIC}
    comp, contradicted = component(rec("t", estimate, se, **more))
    assert (comp["level"], contradicted) == ("C", False)
    code = "failed_checks" if fault == "synthetic" else fault
    assert comp["reason"] == f"a test that can't count: {grading.TEST_FAULTS[code]}"
    row = comp["value"]["records"][0]
    assert row["level"] is None and row["cant_count"] == [code]


def test_a_sound_test_has_no_fault():
    sound = rec("t", 1.0, 1.0, analysis={"verdict": "agree", "methods": {}})
    assert grading.test_faults(sound, MODEL) == []
    # Not on the list: one method alone, simulated data, names that can't be compared.
    assert grading.test_faults({**sound, "analysis": {"verdict": "single_method"}}, MODEL) == []
    assert grading.test_faults({**sound, "source": "simulated"}, {**MODEL, "source": "real"}) == []
    assert grading.test_faults({**sound, "outcome": "kpi", "currency": "$"}, MODEL) == []


def test_a_test_that_cant_count_never_lowers_a_confirmed_channel(component):
    good = rec("good", EXPECTED, 300_000.0)
    for more in FAULTS.values():
        faulty = rec("faulty", 0.0, 100_000.0, **more)
        for pair in permutations([good, faulty]):
            comp, contradicted = component(*pair)
            assert (comp["level"], contradicted, comp["reason"]) == ("A", False, "validated readout")
    # Nor does it hide a contradiction.
    assert component(rec("bad", 0.0, 100_000.0), rec("faulty", EXPECTED, 1.0, **FAULTS["currency"]))[0]["level"] == "D"
    # Beside a test that says nothing, the fault is what there is to fix.
    assert component(rec("noisy", 0.0, NOISY), rec("faulty", 0.0, 1.0, **FAULTS["currency"]))[0]["level"] == "C"


def test_a_test_calibration_refused_can_still_contradict(component):
    """Meridian's converted prior refuses a test whose sign differs from the
    model's: that is the test disagreeing, the very thing D is for."""
    info = {"calibration_experiments": {"used": [], "notes": [
        "experiment t: the measured lift and the model's prediction have opposite signs on too many draws."]}}
    against = rec("t", -EXPECTED, 200_000.0)
    comp, contradicted = component(against, info=info)
    assert (comp["level"], contradicted) == ("D", True)
    row = comp["value"]["records"][0]
    assert row["calibration_refused"] is True and "cant_count" not in row


def test_the_fault_reads_the_registrys_own_comparison(monkeypatch):
    """One comparison of outcome and currency, for calibration and grades."""
    orders = rec("t", 1.0, 1.0, outcome="orders", currency=None)
    why, _ = registry.measured_for(orders, MODEL)
    assert why == registry.outcome_mismatch(orders, MODEL) == "measured orders and this model explains revenue"
    euros = rec("t", 1.0, 1.0, currency="EUR")
    assert registry.measured_for(euros, MODEL)[0] == registry.currency_mismatch(euros, MODEL)


def test_what_a_model_explains_comes_from_its_own_config():
    meridian = {"coord_to_columns": {"kpi": "orders"}, "kpi_type": "non_revenue"}
    assert grading.model_explains(meridian, {"currency": "CAD"}) == {
        **calibrate.model_measures("meridian", meridian), "currency": "CAD"}
    assert grading.model_explains({"target_column": "revenue", "currency": "USD"}, {"currency": "CAD"})["currency"] \
        == "USD"


# ---------- M4: the weeks a prediction covers ----------

def test_the_prediction_covers_a_cool_down_recorded_without_measured_weeks(component):
    component(rec("t", EXPECTED, 300_000.0, cooldown_weeks=2))
    component(rec("u", EXPECTED, 300_000.0, measured_weeks=9))
    assert [r["measured_weeks"] for r in component.seen] == [10, 9]


# ---------- L1 and L2: the reason belongs to the test that set the level ----------

@pytest.mark.parametrize("order", [0, 1])
def test_mixed_tests_give_the_reason_of_the_one_that_decided(component, order):
    noisy, other = rec("noisy", 0.0, NOISY), rec("other", EXPECTED, 300_000.0)
    pair = [noisy, other][::-1 if order else 1]
    flagged, _ = component(*pair, status={"noisy": "pass", "other": "warn"})
    assert (flagged["level"], flagged["reason"]) == ("B", "readout flagged for review")
    # A test whose readout couldn't be checked isn't a flagged one.
    unread, _ = component(*pair, status={"noisy": "pass", "other": "not applicable"})
    assert (unread["level"], unread["reason"]) == ("B", grading.TOO_IMPRECISE)


def test_only_the_test_that_confirms_can_make_the_match_not_independent(component):
    info = {"calibration_experiments": {"used": [{"id": "noisy"}], "notes": []}}
    comp, _ = component(rec("good", EXPECTED, 300_000.0), rec("noisy", 0.0, NOISY), info=info)
    assert (comp["level"], comp["reason"]) == ("A", "validated readout")
    words = words_for(comp)
    assert "independent" not in words[1]
    comp, _ = component(rec("noisy", EXPECTED, 300_000.0), info=info)
    assert "not independent" in comp["reason"] and "isn't independent" in words_for(comp)[1]


def words_for(experiment: dict):
    comps = {"convergence": {"level": None}, "identifiability": {"level": "A"},
             "agreement": {"level": None, "reason": "one healthy engine"}, "experiment": experiment}
    return grading.component_words(comps, {}, stuck=False, data_lv="A", prior={"level": "A", "contraction": 0.6},
                                   f={"on_air_share": 1.0, "within_geo_cv": 0.5, "pairs": [], "entries": []},
                                   planned=False)["experiment"]


# ---------- M2: what the register says ----------

def entry(*per_model, test_id="q"):
    """The register's line for one test, given its row in each model's grades."""
    record = {"id": test_id, "channel": "tv", "design_type": "go_dark", "start_date": "2025-01-06",
              "end_date": "2025-02-24", "weeks": 8, "geos": {"treatment": ["a"], "control": ["c"]},
              "lift": {"estimate": -100.0, "se": 80.0}}
    grades_file = {"models": {f"m{i}": {"channels": {"tv": {"components": {"experiment": {"value": {"records": [
        {"id": test_id, "readout_check": "pass", "validated": True, **row}]}}}}}}
        for i, row in enumerate(per_model)}}
    return appendix.register_entries([record], None, grades_file)[0]


NOTHING = {"level": "B", "too_imprecise": True}


def test_the_register_never_hides_what_a_test_does_to_another_model():
    imprecise = entry(NOTHING, NOTHING)["why"]
    assert "too imprecise to confirm a model" in imprecise and "raises no grade" in imprecise
    for level in ("D", "A"):
        for pair in permutations([NOTHING, {"level": level}]):
            assert entry(*pair)["why"] == "Used as evidence in the grades."


def test_the_register_keeps_that_a_model_was_adjusted_to_an_imprecise_test():
    said = entry({**NOTHING, "used_in_calibration": True}, NOTHING)["why"]
    assert "adjusted to it" in said and "too imprecise" in said
    said = entry({**NOTHING, "calibration_refused": True})["why"]
    assert said.startswith(appendix.USED_AS_CHECK) and "too imprecise" in said


def test_the_register_names_no_direction_and_each_fault():
    assert "predict no clear effect" in entry({"level": "B", "no_direction": True})["why"]
    said = {code: entry({"level": None, "cant_count": [code]}) for code in grading.TEST_FAULTS}
    assert all(e["status"] == "not used" and "can't count" in e["why"] for e in said.values())
    assert len({e["why"] for e in said.values()}) == len(grading.TEST_FAULTS)


def test_the_register_says_when_a_test_reads_differently_per_model():
    cant = {"level": None, "cant_count": ["currency"]}
    for other in ({"level": "A"}, NOTHING):
        for pair in permutations([cant, other]):
            e = entry(*pair)
            assert e["status"] == "used" and "another currency" in e["why"], e
    said = entry({**cant, "used_in_calibration": True})
    assert said["status"] == "not used" and "adjusted to it" in said["why"] and "can't count" in said["why"]


# ---------- what the second review found ----------

def test_a_recorded_level_given_as_a_percentage_is_read_as_one(component):
    draws = [-200.0, -180.0, -160.0]
    for level in (90, 90.0, 0.9):
        comp, _ = component(rec("t", -180.0, 100.0, lift={"ci": [-381.5, 21.5], "ci_level": level}), predicted=draws)
        assert (comp["level"], comp["reason"]) == ("B", grading.TOO_IMPRECISE), level


def test_a_meridian_model_with_a_price_explains_revenue():
    """Its export's outcome is money whatever its KPI counts."""
    cfg = {"kpi_type": "non_revenue", "coord_to_columns": {"kpi": "orders", "revenue_per_kpi": "price"}}
    explains = grading.model_explains(cfg, {})
    assert grading.test_faults(rec("t", 1.0, 1.0, outcome="revenue"), explains) == []
    assert grading.test_faults(rec("t", 1.0, 1.0, outcome="orders"), explains) == ["outcome"]
    del cfg["coord_to_columns"]["revenue_per_kpi"]
    assert grading.test_faults(rec("t", 1.0, 1.0, outcome="revenue"), grading.model_explains(cfg, {})) == ["outcome"]


def test_the_advice_is_never_to_calibrate_on_a_test_already_tried(component):
    note = "experiment t: refused."
    said = {}
    for name, cal in (("new", {}), ("used", {"used": [{"id": "t"}], "notes": []}), ("refused", {"used": [], "notes": [note]})):
        comp, _ = component(rec("t", -500.0, 100.0), predicted=STRADDLING, info={"calibration_experiments": cal})
        level, words, fix = words_for(comp)
        said[name] = words
        assert level == "B" and (fix == grades.FIX_CALIBRATE) is (name == "new"), (name, fix)
    assert len(set(said.values())) == 3


def test_the_evidence_shows_the_range_and_error_that_decided(component):
    small = rec("t", -180.0, 100.0, lift={"ci": [-381.5, 21.5], "ci_level": 0.9})
    comp, _ = component(small, predicted=[-200.0, -180.0, -160.0])
    assert "90% range −382 to 22" in evidence_for(comp).replace("-", "−")       # 1.8 standard errors looks clear
    comp, _ = component(rec("t", -300.0, 100.0, lift={"structural_sd": 300.0}), predicted=[-320.0, -300.0, -280.0])
    assert "(se 316)" in evidence_for(comp)
    comp, _ = component(rec("t", EXPECTED, 300_000.0))
    assert "range" not in evidence_for(comp)            # as written before


def evidence_for(experiment: dict) -> str:
    comps = {"agreement": {"level": None, "reason": "one healthy engine"}, "experiment": experiment}
    f = {"on_air_share": 1.0, "within_geo_cv": 0.5, "pairs": [], "entries": [], "curve_identifiable": True}
    return grading.question_evidence("tv", comps, {}, {"reason": "none"}, None, f, {"level": "A", "contraction": 0.6}, None,
                                     False, None)["test"]


def test_the_measured_weeks_reach_the_end_date_of_a_hand_entered_test(component):
    """A cool-down shown only by the record's dates (analysis.planned_weeks)."""
    component(rec("t", EXPECTED, 300_000.0, start_date="2025-01-06", end_date="2025-03-10"))
    assert component.seen[-1]["measured_weeks"] == 10


@pytest.fixture(scope="module")
def report_f():
    from rapid_mmm.report.data import load
    return load(F / "report_2026-12-23.json")


def test_the_report_never_shows_a_test_that_cant_count_as_evidence(report_f):
    import copy
    from rapid_mmm.report import business
    inp = copy.copy(report_f)
    strongest = business.Facts(inp).strongest()
    euros = {**tv_pause(), "channel": strongest, "currency": "EUR",
             "lift": {"estimate": -180_000.0, "se": 10_000.0, "ci": [-200_000.0, -160_000.0], "ci_level": 0.9}}
    inp.experiments, inp.grades = [euros], copy.deepcopy(report_f.grades)
    row = {"id": "f-tv", "level": None, "cant_count": ["currency"], "readout_check": "pass"}

    def shown(cant: bool) -> tuple:
        for m in inp.grades["models"].values():
            m["channels"][strongest]["components"]["experiment"]["value"] = {
                "records": [row if cant else {**row, "level": "A", "cant_count": []}]}
        f = business.Facts(inp)
        top = [x for x in business.top10(f).data["findings"] if "test" in x["head"] and "run" in x["head"]]
        return business.experiments(f), business._finding_strongest(f)[2], top[0]
    slide, found, top = shown(False)
    assert slide is not None and "howed" in found           # or the rest checks nothing
    assert "EUR" in business.shown_lift(euros, "CAD")["text"]
    slide, found, top = shown(True)
    assert slide is None and "howed" not in found
    assert "can't count" in top["head"] and "set aside." not in top["sub"]


def test_a_faulted_test_never_brings_up_one_set_aside_or_counts_it_as_used(report_f):
    import copy
    from rapid_mmm.report import business
    inp = copy.copy(report_f)
    strongest = business.Facts(inp).strongest()
    lift = {"estimate": -180_000.0, "se": 10_000.0, "ci": [-200_000.0, -160_000.0], "ci_level": 0.9}
    faulted = {**tv_pause(), "channel": strongest, "currency": "EUR", "lift": lift}
    aside = {**faulted, "id": "f-aside", "currency": "CAD", "exclude_from_calibration": "a promotion ran"}
    planned = {k: v for k, v in {**faulted, "id": "f-planned", "currency": "CAD"}.items() if k != "lift"}
    inp.grades = copy.deepcopy(report_f.grades)
    for m in inp.grades["models"].values():
        m["channels"][strongest]["components"]["experiment"]["value"] = {
            "records": [{"id": "f-tv", "level": None, "cant_count": ["currency"]}]}
    for tests, said in (([faulted], "Of one test run, none is used as evidence, none was set aside and one can't"),
                        ([faulted, aside], "Of two tests run, none is used as evidence, one was set aside and one"),
                        ([faulted, planned], "Of two tests run, none is used as evidence, none was set aside and one")):
        inp.experiments = tests
        f = business.Facts(inp)
        heads = [x["head"] for x in business.top10(f).data["findings"]]
        assert any(str(h).startswith(said) for h in heads), heads
        rec = f.test_record()
        assert rec is None or not rec.get("exclude_from_calibration")


def test_a_test_the_grades_couldnt_compare_isnt_counted_as_used(report_f):
    """The report and its register agree: only a test with a level is used."""
    import copy
    from rapid_mmm.report import business
    inp = copy.copy(report_f)
    strongest = business.Facts(inp).strongest()
    inp.experiments = [{**tv_pause(), "id": i, "channel": strongest, "lift": {
        "estimate": -180_000.0, "se": 10_000.0, "ci": [-200_000.0, -160_000.0], "ci_level": 0.9}} for i in "ab"]
    inp.grades = copy.deepcopy(report_f.grades)
    rows = [{"id": "a", "level": None, "cant_count": ["currency"]},
            {"id": "b", "level": None, "reason": "no prediction: no adstock"}]
    for m in inp.grades["models"].values():
        m["channels"][strongest]["components"]["experiment"]["value"] = {"records": rows}
    f = business.Facts(inp)
    assert f.grade_test_ids() == set() and f.cant_count_ids() == {"a"}
    assert "used" not in {e["status"] for e in appendix.register_entries(inp.experiments, None, inp.grades, "CAD")}
    assert any("none is used as evidence" in str(x["head"]) for x in business.top10(f).data["findings"])


def test_the_register_says_which_adjustment_a_faulted_test_made():
    e = entry({"level": "A"}, {"level": None, "cant_count": ["currency"], "used_in_calibration": True})
    assert e["status"] == "used" and "adjusted to it" in e["why"], e


def test_a_level_given_as_a_percentage_is_shown_as_one():
    from rapid_mmm.report import business
    for level in (90, 0.9):
        assert "90%" in business.shown_lift({"lift": {"estimate": -5.0, "ci": [-6.0, -4.0], "ci_level": level}})["range"]


def test_the_evidence_shows_the_range_that_overturned_a_contradiction(component):
    comp, _ = component(rec("t", 0.0, 100.0, lift={"ci": [-201.5, 201.5], "ci_level": 0.9}),
                        predicted=[178.0, 180.0, 182.0])
    row = comp["value"]["records"][0]
    assert comp["level"] == "B" and "difference_90_recorded" in row         # a D on the normal range
    assert "90% range" in evidence_for(comp)


WIDER = "only the test's own range, wider than its error suggests, stops it contradicting the model"


def test_a_confirmed_test_shows_the_range_that_saved_it(component):
    """The A it gives rests on the recorded range: with the error alone the
    same test contradicts the model, so the line gives the range and says so."""
    lift = {"ci": [-900.0, -100.0], "ci_level": 0.9}
    seen = [-752.0, -750.0, -748.0]
    alone, contradicted = component(rec("t", -500.0, 100.0), predicted=seen)
    assert alone["level"] == "D" and contradicted
    assert WIDER not in evidence_for(alone)                  # nothing stopped it
    comp, contradicted = component(rec("t", -500.0, 100.0, lift=lift), predicted=seen)
    assert comp["level"] == "A" and not contradicted
    line = evidence_for(comp).replace("−", "-")
    assert "(se 100, 90% range -900 to -100), the model predicted -752 to -748" in line
    assert line.endswith(WIDER)


def test_the_line_says_nothing_of_the_range_when_it_didnt_decide(component):
    comp, _ = component(rec("t", -500.0, 100.0, lift={"ci": [-900.0, -100.0], "ci_level": 0.9}),
                        predicted=[-502.0, -500.0, -498.0])
    assert comp["level"] == "A"                              # agrees on its error alone
    assert "range" not in evidence_for(comp)
    # A flagged test can't contradict whatever its range, so the range isn't what stops it.
    comp, _ = component(rec("t", -500.0, 100.0, lift={"ci": [-900.0, -100.0], "ci_level": 0.9}),
                        predicted=[-752.0, -750.0, -748.0], status="warn")
    assert comp["level"] == "B" and WIDER not in evidence_for(comp)
    assert "90% range −900 to −100" in evidence_for(comp)       # but it is why the readout "agrees"
    # Too imprecise to confirm, and only its range stops a D: both are said.
    comp, _ = component(rec("t", 0.0, 100.0, lift={"ci": [-201.5, 201.5], "ci_level": 0.9}),
                        predicted=[178.0, 180.0, 182.0])
    assert comp["level"] == "B" and WIDER in evidence_for(comp)
    from rapid_mmm import i18n, known_text
    with i18n.use("fr"):
        assert known_text.known(WIDER, {}) not in (None, WIDER)


def test_a_count_is_never_shown_in_money():
    from rapid_mmm.report import business
    assert "CAD" not in business.shown_lift({"outcome": "orders", "lift": {"estimate": -500.0}}, "CAD")["text"]


# ---------- the measurements quoted in DECISIONS.md ----------

def test_the_error_quoted_for_the_pause_is_what_the_design_tool_gives(monkeypatch):
    """The first figure quoted came from a run outside the repository, and
    couldn't be reproduced."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("precision_checks", ROOT / "scripts" / "test_precision_checks.py")
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    monkeypatch.setenv("MMM_DATA_DIR", str(F))          # the script sets it: put back afterwards
    from rapid_mmm import server
    server.get_models.cache_clear()
    try:
        now = script.design_error()
    finally:
        server.get_models.cache_clear()
    kept = json.loads(script.OUT.read_text(encoding="utf-8"))
    for key in ("expected_lift", "se", "structural_sd", "total_error"):
        assert now[key] == pytest.approx(kept["design"][key], rel=1e-6)
    assert now["measured_nothing"] == {"contradicts": False, "clear": False}       # it was an A
    text = (ROOT / "docs" / "DECISIONS.md").read_text(encoding="utf-8")
    assert f"{now['se']:,.0f}" in text and f"{now['total_error']:,.0f}" in text
    assert {r["pre_period_weeks"] for r in kept["flag_rates"]} == {None, 26}
    for row in kept["flag_rates"]:
        assert f"{row['flagged_share']:.0%}" in text


# ---------- end to end on business F ----------

def tv_pause(weeks: int = 8) -> dict:
    """A made-up TV pause in weeks the readout check finds nothing in."""
    treated = {"ab_calgary": 3311.51, "bc_vancouver": 9954.59, "mb_winnipeg": 3871.06}
    return {"id": "f-tv", "design_type": "go_dark", "channel": "tv", "outcome": "revenue",
            "start_date": "2025-05-19", "end_date": "2025-07-07", "weeks": weeks, "source": "simulated",
            "geos": {"treatment": list(treated), "control": ["ab_edmonton", "bc_victoria", "on_ottawa"]},
            "spend": {"x": treated, "delta_x": {g: -x for g, x in treated.items()}}}


@pytest.fixture
def grade_f(tmp_path):
    """Grades TV on a copy of business F with the tests given in its registry."""
    folder = tmp_path / "f"
    shutil.copytree(F, folder, ignore=shutil.ignore_patterns("truth.json", "runs"))
    exp = folder / "experiments"
    cfg, models = grading.load_manifest(folder)
    models = {m: models[m] for m in ("hb_fit", "pymc_fit")}

    def answer(estimate, se, only=None, **more):
        registry.register(exp, {**tv_pause(), "lift": {
            "estimate": estimate, "se": se, "ci": [estimate - 1.645 * se, estimate + 1.645 * se], "ci_level": 0.9},
            **more})
        out = grading.grade_dataset(cfg, {m: models[m] for m in only or models}, experiments=exp)
        answer.label = grades.one_engine_note(out)
        return out["models"]["hb_fit"]["channels"]["tv"]
    return answer


def test_a_confirming_test_doesnt_lift_the_two_engine_cap(grade_f):
    """Both 0.12.2 rules at once: a precise test confirms the channel, but
    one engine alone still can't grade above its cap, and says so."""
    seen = grade_f(-300_000.0, 300_000.0)["components"]["experiment"]["value"]["records"][0]["predicted_q05_q95"]
    middle = sum(seen) / 2
    two = grade_f(middle, abs(middle) / 10)
    assert (two["components"]["experiment"]["level"], two["roi_grade"], grade_f.label) == ("A", "A", None)
    one = grade_f(middle, abs(middle) / 10, only=["hb_fit"])
    assert one["components"]["experiment"]["level"] == "A"
    assert one["roi_grade"] == "C" and grade_f.label == "One model: agreement not checked"


def test_a_several_region_test_reaches_grade_a_on_business_f_only_when_precise(grade_f):
    """End to end, from a record as analyze_experiment writes it (a total
    lift, no percentage) to TV's test answer. The lift is the model's own
    prediction: this checks the path, not a finding about business F."""
    noisy = grade_f(-300_000.0, 300_000.0)
    comp = noisy["components"]["experiment"]
    row = comp["value"]["records"][0]
    assert row["readout_check"] == "pass", json.dumps(row)     # it read "not applicable"
    assert (comp["level"], comp["reason"], noisy["roi_grade"]) == ("B", grading.TOO_IMPRECISE, "B")
    middle = sum(row["predicted_q05_q95"]) / 2
    precise = grade_f(middle, abs(middle) / 10)
    assert (precise["components"]["experiment"]["level"], precise["roi_grade"]) == ("A", "A")


def test_a_test_in_another_currency_gives_c_on_business_f(grade_f):
    """The model's currency is the diagnosis config's when the fit config
    names none, as business F's don't."""
    tv = grade_f(-300_000.0, 30_000.0, currency="EUR")
    assert tv["components"]["experiment"]["level"] == "C" and tv["roi_grade"] == "C"
    answer = tv["questions"]["test"]
    assert (answer["letter"], answer["answer"]) == ("C", "None")
    assert answer["reason"] == f"a test that can't count: {grading.TEST_FAULTS['currency']}"
    assert answer["fix"] == grades.QUESTION_FIX["test"]
    assert answer["evidence"] == f"Test f-tv can't count: {grading.TEST_FAULTS['currency']}."


def test_what_the_tools_say_of_these_tests_has_a_translation():
    """Every new sentence, or French pages show it in English."""
    from rapid_mmm import i18n, known_text
    said = [grading.CANT_COUNT + why for why in grading.TEST_FAULTS.values()]
    said += [f"test t-1 can't count: {why}" for why in grading.TEST_FAULTS.values()]
    said += ["the model predicts no clear effect for this test", grades.FIX_CALIBRATE,
             "calibrated on this test, the model still predicts no clear effect for it",
             "calibration couldn't use this test, and the model predicts no clear effect for it",
             "test t-1: measured -180 (se 100, 90% range -382 to 22), the model predicted -200 to -160"]
    with i18n.use("fr"):
        out = {s: known_text.known(s, {}) for s in said}
    assert all(v and v != s and not {"model", "range"} & set(v.split()) for s, v in out.items()), out


def test_the_flag_on_a_test_that_cant_count_doesnt_lower_a_confirmed_channel(grade_f, tmp_path):
    """The knowledge entry for a flagged readout caps at C, whichever test on
    the channel was flagged."""
    seen = grade_f(-300_000.0, 300_000.0)["components"]["experiment"]["value"]["records"][0]["predicted_q05_q95"]
    middle = sum(seen) / 2
    flagged = {**tv_pause(), "id": "f-tv-euros", "start_date": "2024-11-04", "end_date": "2024-12-23",
               "currency": "EUR", "lift": {"estimate": 1.0, "se": 1.0, "ci": [-1.0, 3.0], "ci_level": 0.9,
                                           "pct": {"estimate": 0.001, "ci": [-0.1, 0.1]}}}
    registry.register(tmp_path / "f" / "experiments", flagged)
    tv = grade_f(middle, abs(middle) / 10)
    rows = {r["id"]: r for r in tv["components"]["experiment"]["value"]["records"]}
    assert rows["f-tv-euros"]["readout_check"] == "warn", rows          # or this checks nothing
    assert tv["components"]["experiment"]["level"] == "A"
    assert "experiment-readout-confounded" not in [e["id"] for e in tv["components"]["kb"]["value"]["entries"]]
    assert tv["roi_grade"] == "A"
