"""Evidence grades (Phase 3): the approved rules, on constructed inputs (rapid_mmm.grades)."""

import builtins
import math
import pathlib
import subprocess
import sys
from statistics import NormalDist

import pytest

from rapid_mmm import grades as ev


def _lognormal_draws(lo, hi, n=20001):
    """Draws whose 5th and 95th percentiles are lo and hi."""
    mu = (math.log(lo) + math.log(hi)) / 2
    sigma = (math.log(hi) - math.log(lo)) / (2 * 1.6448536269514722)
    z = NormalDist()
    return [math.exp(mu + sigma * z.inv_cdf((i + 0.5) / n)) for i in range(n)]


# --- holdout coverage (R33 item 3) --------------------------------------

def test_short_holdout_fully_covered_passes():
    # 8 of 8 is the most likely outcome of a calibrated 90% interval.
    assert ev.coverage_check(8, 8)["status"] == "pass"


def test_under_coverage_fails_below_the_binomial_tail():
    # P(X <= 5 | 8, 0.9) = 0.038 passes; P(X <= 4) = 0.005 fails.
    assert ev.coverage_check(8, 5)["status"] == "pass"
    assert ev.coverage_check(8, 4)["status"] == "fail"


def test_over_coverage_is_tested_only_from_26_weeks():
    assert ev.coverage_check(25, 25)["status"] == "pass"
    assert ev.coverage_check(40, 40)["status"] == "fail"     # 0.9^40 = 0.015
    assert "too many" in ev.coverage_check(40, 40)["reason"]


def test_holdout_under_8_weeks_is_not_assessed():
    assert ev.coverage_check(7, 7)["status"] == "not assessed"


@pytest.mark.parametrize("n", [8, 13, 26, 52])
def test_a_calibrated_interval_rarely_fails(n):
    fail = sum(math.comb(n, k) * 0.9 ** k * 0.1 ** (n - k)
               for k in range(n + 1) if ev.coverage_check(n, k)["status"] == "fail")
    assert fail <= 0.05


def test_wmape_limit_is_one_and_a_half_times_in_sample():
    # above 5%, so only the ratio can pass it (Amendment A, 2026-12-15)
    assert ev.wmape_check(0.09, 0.06)["status"] == "pass"
    assert ev.wmape_check(0.091, 0.06)["status"] == "fail"


# --- contradiction (decision 14) ----------------------------------------

PRED = [-336000 + 88000 * i / 199 for i in range(200)]   # about -336k to -248k


def test_a_noisy_readout_outside_the_model_interval_is_not_a_contradiction():
    # Business E's TV go-dark: -177k, se 100,597; outside the model's 90%.
    res = ev.contradiction(-177364.0, 100597.18, PRED)
    assert not (min(PRED) <= -177364.0 <= max(PRED))
    assert res["interval"][0] < 0 < res["interval"][1]
    assert res["contradicts"] is False


def test_a_precise_readout_far_from_the_prediction_contradicts():
    res = ev.contradiction(-177364.0, 5000.0, PRED)
    assert res["interval"][0] > 0
    assert res["contradicts"] is True


def test_a_precise_readout_far_below_the_prediction_contradicts():
    res = ev.contradiction(-600000.0, 5000.0, PRED)
    assert res["interval"][1] < 0
    assert res["contradicts"] is True


def test_over_coverage_can_first_fail_at_36_weeks():
    # With a 2.5% tail, even full coverage passes below 36 weeks
    # (0.9^35 = 0.025), so the 26-week floor never binds on its own.
    assert ev.coverage_check(35, 35)["status"] == "pass"
    assert ev.coverage_check(36, 36)["status"] == "fail"
    assert all(ev.coverage_check(n, n)["status"] == "pass" for n in range(8, 36))


def test_contradiction_is_reproducible_from_its_seed():
    a = ev.contradiction(-177364.0, 100597.18, PRED)
    assert a == ev.contradiction(-177364.0, 100597.18, PRED)
    assert a["seed"] == 0 and a["draws"] == 4000


@pytest.mark.parametrize("validated,contradicts,level", [
    (True, False, "A"), (True, True, "D"), (False, False, "B"), (False, True, None)])
def test_experiment_levels(validated, contradicts, level):
    assert ev.experiment_level(validated=validated, contradicts=contradicts) == level


# --- contraction on the log scale (R33 item 1) --------------------------

def test_prior_driven_display_reads_c_on_the_log_scale():
    # D's Meridian 11C display: 1.31 (0.23-3.29) under LogNormal(0.2, 0.9).
    post = _lognormal_draws(0.23, 3.29)
    c = ev.log_contraction(post, prior_log_sigma=0.9)
    assert c == pytest.approx(0.10, abs=0.005)
    assert ev.contraction_level(c) == "C"


def test_contraction_from_prior_draws_matches_the_sigma_formula():
    post = _lognormal_draws(0.5, 2.0)
    prior = _lognormal_draws(math.exp(0.2 - 1.645 * 0.9), math.exp(0.2 + 1.645 * 0.9))
    assert ev.log_contraction(post, prior=prior) == pytest.approx(
        ev.log_contraction(post, prior_log_sigma=0.9), abs=1e-3)


@pytest.mark.parametrize("c,level", [(0.5, "A"), (0.49, "B"), (0.2, "B"), (0.19, "C"),
                                     (0.05, "C"), (0.049, "D")])
def test_contraction_levels(c, level):
    assert ev.contraction_level(c) == level


def test_prior_sensitivity_caps_above_a_quarter_of_the_width():
    assert ev.sensitivity_capped(1.0, 1.26, 1.0)
    assert not ev.sensitivity_capped(1.0, 1.24, 1.0)


# --- data, convergence, agreement ---------------------------------------

def test_data_levels():
    assert ev.data_level(on_air_share=0.09, within_geo_cv=0.5, in_flagged_pair=False) == "D"
    assert ev.data_level(on_air_share=0.5, within_geo_cv=0.09, in_flagged_pair=False) == "C"
    assert ev.data_level(on_air_share=0.5, within_geo_cv=0.5, in_flagged_pair=True) == "C"
    assert ev.data_level(on_air_share=0.5, within_geo_cv=0.5, in_flagged_pair=False) == "A"


def test_convergence_follows_raw_health_and_stuck_chains():
    assert ev.convergence_level("PASS") == "A"
    assert ev.convergence_level("REVIEW") == "B"
    assert ev.convergence_level("FAIL") == "D"
    assert ev.convergence_level("PASS", stuck_chains=True) == "D"
    assert ev.convergence_level(None) is None          # Robyn


def test_agreement_needs_two_healthy_engines():
    assert ev.agreement_level("agree", 1) is None
    assert ev.agreement_level("agree", 2) == "A"
    assert ev.agreement_level("disagree", 3) == "D"


# --- Shapley mediator shares (decision 12) ------------------------------

def _game(extra=0):
    """TV and OLV explain awareness jointly (0.4; 0.35 each alone); search
    adds 0.1 on its own; ``extra`` further additive players add 0.01."""
    others = [f"x{i}" for i in range(extra)]

    def v(s):
        r = 0.0
        if "tv" in s and "olv" in s:
            r += 0.4
        elif "tv" in s or "olv" in s:
            r += 0.35
        r += 0.1 * ("search" in s) + 0.01 * sum(o in s for o in others)
        return r
    return ["tv", "olv", "search"] + others, v


def test_shapley_credits_collinear_channels_that_drop_one_misses():
    players, v = _game()
    res = ev.shapley_shares(players, v)
    full = v(frozenset(players))
    drop_one_tv = (full - v(frozenset({"olv", "search"}))) / full
    assert drop_one_tv < 0.20                          # 10%: would escape the cap
    assert res["share"]["tv"] == pytest.approx(0.4)    # 0.2 of 0.5
    assert res["share"]["tv"] >= 0.20
    assert sum(res["contribution"].values()) == pytest.approx(full)
    assert res["method"] == "exact"


def test_sampled_shapley_reproduces_the_exact_split_on_12_channels():
    players, v = _game(extra=9)
    exact = ev.shapley_shares(players, v)
    sampled = ev.shapley_shares(players, v, exact_up_to=0)
    assert sampled["method"] == "sampled: 2000 orders, seed 0"
    for p in players:
        assert sampled["share"][p] == pytest.approx(exact["share"][p],
                                                    abs=4 * sampled["share_se"][p] + 1e-9)
    assert sampled == ev.shapley_shares(players, v, exact_up_to=0)


def test_shapley_is_sampled_above_12_channels():
    players, v = _game(extra=10)
    assert ev.shapley_shares(players, v)["method"].startswith("sampled")


# --- combining ----------------------------------------------------------

FULL = {"convergence": "A", "identifiability": "A", "agreement": "A",
        "experiment": "A", "kb": "A"}


def test_all_a_with_an_experiment_is_a():
    g = ev.grade_channel(FULL)
    assert g["roi_grade"] == "A" and g["curve_grade"] == "A"


def test_weakest_link_sets_the_grade_and_is_named():
    g = ev.grade_channel({**FULL, "identifiability": "C"})
    assert g["roi_grade"] == "C" and g["set_by"] == ["identifiability"]


def test_no_experiment_caps_at_b():
    g = ev.grade_channel({**FULL, "experiment": None})
    assert g["roi_grade"] == "B" and "no experiment backing" in g["set_by"]


def test_agreement_not_assessed_caps_at_c_and_says_why():
    # Was "one healthy engine caps at B" until 2026-12-13: a check that can't
    # be done is missing evidence, so it caps where weak agreement would (C).
    g = ev.grade_channel({**FULL, "agreement": None},
                         not_assessed_why={"agreement": "one healthy engine"})
    assert g["roi_grade"] == "C"
    assert "agreement not assessed: one healthy engine" in g["set_by"]


LEVELS = (*ev.GRADES, None)


@pytest.mark.parametrize("component, poor", [("agreement", "C"), ("convergence", "C")])
def test_not_assessed_never_grades_better_than_measured_poor(component, poor):
    """Every combination of the other components and the flags: the grade
    with the component not assessed is never better than with it measured
    at its weak level (agreement: an outlier or too wide to support, C;
    convergence: C)."""
    import itertools
    others = [k for k in FULL if k != component]
    flags = ("contradicted", "shared_blind_spot", "ppc_failed", "robyn", "health_failed")
    checked = 0
    for levels in itertools.product(LEVELS, repeat=len(others)):
        base = dict(zip(others, levels))
        for on in itertools.product((False, True), repeat=len(flags)):
            kw = dict(zip(flags, on))
            for curve in (True, False):
                missing = ev.grade_channel({**base, component: None}, curve_identifiable=curve, **kw)
                measured = ev.grade_channel({**base, component: poor}, curve_identifiable=curve, **kw)
                for g in ("roi_grade", "curve_grade"):
                    assert ev.GRADES.index(missing[g]) >= ev.GRADES.index(measured[g]), \
                        (component, base, kw, curve, g, missing[g], measured[g])
                checked += 1
    assert checked == 5 ** len(others) * 2 ** len(flags) * 2


def test_a_predictive_check_not_assessed_never_grades_better_than_a_failed_one():
    import itertools
    for levels in itertools.product(LEVELS, repeat=len(FULL)):
        comps = dict(zip(FULL, levels))
        for robyn, curve in itertools.product((False, True), repeat=2):
            missing = ev.grade_channel(comps, robyn=robyn, curve_identifiable=curve,
                                       predictive_check_not_assessed="the export has no holdout")
            failed = ev.grade_channel(comps, robyn=robyn, curve_identifiable=curve, ppc_failed=True)
            for g in ("roi_grade", "curve_grade"):
                assert ev.GRADES.index(missing[g]) >= ev.GRADES.index(failed[g]), (comps, g)
    g = ev.grade_channel(FULL, predictive_check_not_assessed="the export has no holdout")
    assert g["roi_grade"] == "C"
    assert "predictive check not assessed: the export has no holdout" in g["set_by"]


@pytest.mark.parametrize("share, cv", [(None, 0.5), (0.5, None), (None, None)])
def test_an_unmeasured_data_part_never_grades_better_than_weak_variation(share, cv):
    for pair in (False, True):
        missing = ev.data_level(on_air_share=share, within_geo_cv=cv, in_flagged_pair=pair)
        weak = ev.data_level(on_air_share=0.5, within_geo_cv=0.09, in_flagged_pair=pair)
        assert ev.GRADES.index(missing) >= ev.GRADES.index(weak), (share, cv, pair)


@pytest.mark.parametrize("flag,grade", [("contradicted", "D"), ("shared_blind_spot", "C"),
                                        ("ppc_failed", "C"), ("robyn", "C"),
                                        ("health_failed", "D")])
def test_caps(flag, grade):
    assert ev.grade_channel(FULL, **{flag: True})["roi_grade"] == grade


def test_with_two_caps_the_stricter_decides_and_the_looser_is_secondary():
    g = ev.grade_channel({**FULL, "experiment": None, "agreement": None},
                         not_assessed_why={"agreement": "one healthy engine"})
    assert g["roi_grade"] == "C"
    assert g["set_by"] == ["agreement not assessed: one healthy engine"]
    assert g["also_limited_by"] == ["no experiment backing"]
    # The same when the looser cap comes after the stricter one.
    g = ev.grade_channel({**FULL, "experiment": None}, robyn=True)
    assert (g["roi_grade"], g["set_by"], g["also_limited_by"]) == ("C", ["Robyn"], ["no experiment backing"])
    assert ev.grade_channel(FULL)["also_limited_by"] == []


def test_caps_never_raise_a_grade():
    assert ev.grade_channel({**FULL, "kb": "D"}, shared_blind_spot=True)["roi_grade"] == "D"


def test_curve_grade_is_one_step_lower_when_the_curve_isnt_identifiable():
    g = ev.grade_channel(FULL, curve_identifiable=False)
    assert (g["roi_grade"], g["curve_grade"]) == ("A", "B")
    assert ev.grade_channel({**FULL, "kb": "D"}, curve_identifiable=False)["curve_grade"] == "D"


def test_headline_is_the_lowest_among_healthy_models():
    per = {"hb": {"roi_grade": "B", "curve_grade": "C"},
           "pymc": {"roi_grade": "C", "curve_grade": "C"},
           "meridian": {"roi_grade": "D", "curve_grade": "D"}}
    h = ev.headline(per, healthy=["hb", "pymc"])
    assert (h["roi_grade"], h["curve_grade"]) == ("C", "C")
    assert h["models"] == ["hb", "pymc"]


def test_headline_with_no_healthy_model_is_not_graded():
    h = ev.headline({"hb": {"roi_grade": "A", "curve_grade": "A"}}, healthy=[])
    assert h["roi_grade"] is None and h["note"] == "Not graded: no model passes health"


# --- no truth, and the server stays light -------------------------------

def test_grading_runs_without_any_truth_file(monkeypatch):
    real_open, real_read = builtins.open, pathlib.Path.read_text

    def guard(path, *a, **k):
        if "truth" in str(path):
            raise AssertionError(f"grading read {path}")
        return real_open(path, *a, **k)

    def guard_read(self, *a, **k):
        if "truth" in str(self):
            raise AssertionError(f"grading read {self}")
        return real_read(self, *a, **k)

    monkeypatch.setattr(builtins, "open", guard)
    monkeypatch.setattr(pathlib.Path, "read_text", guard_read)
    ev.contradiction(-177364.0, 100597.18, PRED)
    ev.coverage_check(13, 12)
    players, v = _game()
    ev.shapley_shares(players, v)
    g = {m: ev.grade_channel(FULL) for m in ("hb", "pymc")}
    ev.headline(g, ["hb", "pymc"])
    src = pathlib.Path(ev.__file__).read_text(encoding="utf-8")
    assert "truth.json" not in src and "test_truth" not in src


def test_grades_imports_no_numpy():
    code = "import sys, rapid_mmm.grades; print('numpy' in sys.modules)"
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert out.stdout.strip() == "False"


# --- Round 2 (phase3_evidence.md, "Round 2", fixed 2026-12-10) ------------

def test_round_2_constants_are_the_fixed_ones():
    assert (ev.CONTRACTION_MIN_DRAWS, ev.BOOTSTRAP_RESAMPLES, ev.BOOTSTRAP_SEED, ev.STABLE_SHARE,
            ev.WIDER_THAN_PRIOR, ev.PAIR_AFTER_CARRYOVER_R, ev.INCONCLUSIVE_WIDTH) == \
        (1000, 1000, 0, 0.80, -0.2, 0.7, 1.0)


def test_inconclusive_with_an_interval_wider_than_its_estimate_is_c():
    """R2: it can't support B. compare_models' inconclusive always meets it."""
    assert ev.agreement_level("inconclusive", 3, max_relative_width=1.29) == "C"
    assert ev.agreement_level("inconclusive", 3, max_relative_width=0.9) == "B"
    assert ev.agreement_level("agree", 3, max_relative_width=5.0) == "A"     # only inconclusive
    assert ev.relative_width(0.70, [0.17, 1.46]) == pytest.approx(1.843, abs=1e-3)
    assert ev.relative_width(-0.1, [-0.5, 0.2]) == math.inf
    from rapid_mmm.compare import is_inconclusive
    for roi, ci in ((0.70, [0.17, 1.46]), (1.42, [0.9, 2.0]), (2.0, [0.5, 2.6])):
        assert is_inconclusive(roi, ci) == (ev.relative_width(roi, ci) > ev.INCONCLUSIVE_WIDTH)


def _lognormal(mu, sd, n, seed):
    rng = __import__("random").Random(seed)
    return [math.exp(rng.gauss(mu, sd)) for _ in range(n)]


def test_bootstrap_is_reproducible_and_reads_a_clear_contraction_as_stable():
    post = _lognormal(0.0, 0.2, 1000, 1)                    # contraction about 1 - 0.2/0.9: A
    a = ev.bootstrap_contraction_levels(post, prior_log_sigma=0.9, seed="0:m:tv")
    assert a == ev.bootstrap_contraction_levels(post, prior_log_sigma=0.9, seed="0:m:tv")
    assert a != ev.bootstrap_contraction_levels(post, prior_log_sigma=0.9, seed="0:m:olv") or set(a) == {"A"}
    assert len(a) == 1000 and set(a) == {"A"}
    assert ev.stability("A", a) == {"holds": 1.0, "resamples": 1000}


def test_a_contraction_on_a_boundary_is_borderline():
    # Posterior log sd chosen so the contraction sits on the 0.5 line (A/B).
    post = _lognormal(0.0, 0.45, 1000, 2)
    lv = ev.bootstrap_contraction_levels(post, prior_log_sigma=0.9)
    st = ev.stability(ev.contraction_level(ev.log_contraction(post, prior_log_sigma=0.9)), lv)
    assert st["holds"] < 0.8 and st["label"] in ("borderline A/B", "borderline B/A")


def test_stability_label_names_the_most_frequent_alternative_and_ties_go_lower():
    assert ev.stability("B", ["B"] * 70 + ["C"] * 20 + ["A"] * 10)["label"] == "borderline B/C"
    assert ev.stability("B", ["B"] * 70 + ["C"] * 15 + ["A"] * 15)["label"] == "borderline B/C"
    assert "label" not in ev.stability("B", ["B"] * 80 + ["C"] * 20)        # 80% holds


def test_bootstrap_resamples_prior_draws_when_the_width_comes_from_them():
    post, prior = _lognormal(0.0, 0.3, 1000, 3), _lognormal(0.0, 0.9, 1000, 4)
    lv = ev.bootstrap_contraction_levels(post, prior=prior)
    assert len(lv) == 1000 and ev.stability("A", lv)["holds"] > 0.8


@pytest.mark.parametrize("unit,expected", [
    ({"set_by": ["no experiment backing"]}, [("no experiment backing", ev.ACTION_TEST)]),
    ({"set_by": ["a shared blind spot"]}, [("a shared blind spot", ev.ACTION_PROXY)]),
    ({"set_by": ["identifiability"], "components": {"identifiability": {
        "level": "D", "value": {"data_part": "A", "prior_part": {"level": "D"}}}}},
     [("low contraction", ev.ACTION_VARIATION)]),
    ({"set_by": ["identifiability"], "components": {"identifiability": {
        "level": "C", "value": {"data_part": "C", "prior_part": {"level": "B"}}}}},
     [("identifiability's data part", None)]),
    ({"set_by": ["agreement"], "components": {"agreement": {"level": "C"}}},
     [("disagreement", ev.ACTION_TEST)]),
    ({"set_by": ["convergence", "the model failed health"]},
     [("convergence", None), ("the model failed health", None)]),
    ({"set_by": ["kb"], "components": {"kb": {"level": "C", "value": {"entries": [
        {"id": "flighted-channels-run-in-high-weeks", "grade_cap": "C"}]}}}},
     [("flights in high-sales weeks", ev.ACTION_FLIGHTS)]),
    ({"set_by": ["kb"], "components": {"kb": {"level": "C", "value": {"entries": [
        {"id": "experiment-readout-confounded", "grade_cap": "C"}]}}}},
     [("kb", None)]),
])
def test_binding_reasons_map_to_actions(unit, expected):
    assert [(b["reason"], b["action"]) for b in ev.binding_actions(unit)] == expected


def test_raise_ranking_orders_channels_by_spend_share():
    rows = ev.raise_ranking({"tv": {"action": ev.ACTION_TEST, "unmapped": []},
                             "crm": {"action": None, "unmapped": ["kb"]},
                             "search": {"action": ev.ACTION_PROXY, "unmapped": []}},
                            {"tv": 0.5, "crm": 0.1, "search": 0.4}, {"tv": "C", "crm": "D", "search": "D"})
    assert [r["channel"] for r in rows] == ["tv", "search", "crm"]
    assert rows[0] == {"channel": "tv", "spend_share": 0.5, "roi_grade": "C", "action": ev.ACTION_TEST,
                       "unmapped": []}


@pytest.mark.parametrize("actions, merged", [
    ([], None),
    ([None], None),
    ([ev.ACTION_FLIGHTS, ev.ACTION_FLIGHTS, None], ev.ACTION_FLIGHTS),    # one mapped action stays
    ([ev.ACTION_TEST, ev.ACTION_FLIGHTS], ev.ACTION_TEST),                # different ones: a test lifts both
    ([ev.ACTION_VARIATION, ev.ACTION_PROXY], ev.ACTION_TEST),
])
def test_a_channels_actions_merge_into_one(actions, merged):
    assert ev.merge_actions(actions) == merged


def test_every_action_offers_the_same_test():
    for a in (ev.ACTION_PROXY, ev.ACTION_VARIATION, ev.ACTION_FLIGHTS):
        assert a.endswith(", or " + ev.ACTION_TEST), a


def test_raise_grade_gives_one_action_and_names_the_unmapped_reasons():
    unit = {"set_by": ["identifiability", "kb"],
            "components": {"identifiability": {"level": "C", "value": {"prior_part": {"level": "A"}}},
                           "kb": {"level": "C", "value": {"entries": [
                               {"id": "flighted-channels-run-in-high-weeks", "grade_cap": "C"}]}}}}
    r = ev.raise_grade({"set_by": {"hb": [], "pymc": []}}, {"hb": unit, "pymc": unit})
    assert r["action"] == ev.ACTION_FLIGHTS and r["unmapped"] == ["identifiability's data part"]
    assert len(r["binding"]) == 4
    assert ev._action_text(r) == ev.ACTION_FLIGHTS + "; not mapped: identifiability's data part"


def test_headline_stability_takes_the_lowest_model_in_each_resample():
    resampled = {"hb": (["B"] * 6 + ["C"] * 4, ["C"] * 10),
                 "pymc": (["B"] * 3 + ["C"] * 3 + ["B"] * 4, ["C"] * 10), "meridian": None}
    fixed = {"hb": {"roi_grade": "B", "curve_grade": "C"}, "pymc": {"roi_grade": "B", "curve_grade": "C"},
             "meridian": {"roi_grade": "B", "curve_grade": "C"}}
    st = ev.headline_stability({"roi_grade": "B", "curve_grade": "C"}, resampled, fixed, resamples=10)
    # Both are B only in resamples 0-2 (hb is C in 6-9, pymc in 3-5): 3 of 10
    assert st["roi_grade"] == {"holds": 0.3, "resamples": 10, "alternative": "C", "label": "borderline B/C"}
    assert st["curve_grade"] == {"holds": 1.0, "resamples": 10}
    fixed["meridian"] = {"roi_grade": "D", "curve_grade": "D"}               # a model without a bootstrap
    st = ev.headline_stability({"roi_grade": "D", "curve_grade": "D"}, resampled, fixed, resamples=10)
    assert st["roi_grade"]["holds"] == 1.0


def test_prior_draws_are_resampled_when_the_width_comes_from_them():
    # A two-point posterior whose 90% log width is 1 in every resample, and a
    # prior whose log width is about 2: only resampling the prior moves the
    # contraction around 0.5 (A/B).
    post = [1.0] * 500 + [math.e] * 500
    prior = _lognormal(0.0, 1 / 1.6448536269514722, 1000, 5)
    from_draws = ev.bootstrap_contraction_levels(post, prior=prior)
    sigma = 1 / 1.6448536269514722
    from_sigma = ev.bootstrap_contraction_levels(post, prior_log_sigma=sigma)
    assert len(set(from_sigma)) == 1
    assert set(from_draws) == {"A", "B"}


def test_the_summary_leaves_out_empty_not_assessed_entries():
    g = {"dataset": "x", "headline": {}, "not_assessed": {"prior_contraction": [], "prior_contraction_reason": {},
                                                          "prior_sensitivity": "not run"}}
    text = ev.summary_markdown(g)
    assert "- prior sensitivity: not run" in text and "prior contraction" not in text
