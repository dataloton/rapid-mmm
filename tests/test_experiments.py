"""Experiment design, the placebo-in-time check, analysis and recommendations."""

from __future__ import annotations

import json
import math
import os
import random
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from rapid_mmm import analysis, placebo, registry
from rapid_mmm.design import assign_groups, balance, design_experiment, did
from rapid_mmm.geo_data import GeoPanel, load_workspace_panel
from rapid_mmm.models import ModelSet, read_models_json
from rapid_mmm.recommend import preposterior

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
BUSINESS_C = DATA / "business_c"


@pytest.fixture(scope="module")
def models():
    return ModelSet.load(read_models_json(DATA / "models.json")).models


@pytest.fixture(scope="module")
def panel_c():
    return load_workspace_panel(BUSINESS_C)


def toy_panel(n_geos=8, n_weeks=60, seed=0, effect=None, start=None, length=0):
    """Geos with shared seasonality, own level, AR(1) noise; optional lift."""
    rng = random.Random(seed)
    dates = [f"2025-{1 + w // 28:02d}-{1 + w % 28:02d}" for w in range(n_weeks)]
    outcome, spend = {}, {"tv": {}}
    for i in range(n_geos):
        g = f"g{i:02d}"
        level = 1000 * (1 + 0.1 * i)
        e, ys = 0.0, []
        for t in range(n_weeks):
            e = 0.5 * e + rng.gauss(0, 0.02)
            y = level * (1 + 0.1 * math.sin(t / 8)) * math.exp(e)
            if effect and g in effect and start is not None and start <= t < start + length:
                y *= 1 + effect[g]
            ys.append(y)
        outcome[g] = ys
        spend["tv"][g] = [100.0 * (1 + i)] * n_weeks
    return GeoPanel(dates, sorted(outcome), outcome, spend)


# ---------------------------------------------------------------- placebo

def test_rope_decision_three_ways():
    assert placebo.rope_decision(10.0, 1.0, rope=2.0) == "positive"
    assert placebo.rope_decision(-10.0, 1.0, rope=2.0) == "negative"
    assert placebo.rope_decision(0.0, 0.5, rope=2.0) == "null"
    assert placebo.rope_decision(2.0, 2.0, rope=2.0) == "indeterminate"


def test_folds_are_seeded_and_leave_enough_training():
    a = placebo.choose_folds(100, 8, n_folds=6, seed=3)
    assert a == placebo.choose_folds(100, 8, n_folds=6, seed=3)
    assert a != placebo.choose_folds(100, 8, n_folds=6, seed=4)
    assert len(set(a)) == 6 and all(s >= 30 for s in a) and all(s + 8 <= 100 for s in a)
    seq = placebo.choose_folds(100, 8, n_folds=6, strategy="sequential")
    assert seq == [52, 60, 68, 76, 84, 92]
    with pytest.raises(ValueError, match="folds were asked for"):
        placebo.choose_folds(14, 8, n_folds=6, seed=0)


def test_operating_characteristics_limits():
    theta = [0.0] * 50
    sds = [1.0] * 6
    big = placebo.operating_characteristics(theta, sds, [-50.0] * 50, rope=2.0, threshold=0.95,
                                            seed=0)
    assert big["assurance"] > 0.99 and big["assurance_right_sign"] > 0.99
    none = placebo.operating_characteristics(theta, sds, [0.0] * 50, rope=2.0, threshold=0.95,
                                             seed=0)
    assert none["assurance"] == pytest.approx(none["false_positive_rate"], abs=0.02)
    assert none["false_positive_rate"] < 0.05


def test_null_posterior_finds_structural_spread():
    """Fold estimates far more spread than their sds say: tau must be large."""
    means = [-30.0, 25.0, -20.0, 35.0, -28.0, 22.0]
    post = placebo.null_posterior(means, [2.0] * 6)
    assert post["tau"]["mean"] > 15
    tight = placebo.null_posterior([0.5, -0.3, 0.2, -0.4, 0.1, 0.0], [2.0] * 6)
    assert tight["tau"]["mean"] < post["tau"]["mean"] / 5


# ----------------------------------------------------------------- design

def test_matching_pairs_the_most_similar_geos():
    p = toy_panel(n_geos=4, n_weeks=40)
    # g01 becomes a near copy of g00, g03 of g02: they must be paired.
    p.outcome["g01"] = [v * 1.01 for v in p.outcome["g00"]]
    p.outcome["g03"] = [v * 0.99 for v in p.outcome["g02"]]
    split = assign_groups(p, p.geos, "go_dark", end=40, pre_weeks=26, seed=0)
    assert sorted(map(sorted, split["pairs"])) == [["g00", "g01"], ["g02", "g03"]]
    for a, b in split["pairs"]:
        assert (a in split["groups"]["treatment"]) != (b in split["groups"]["treatment"])


def test_balance_flags_a_poor_split_and_rerandomisation_fixes_it():
    p = toy_panel(n_geos=16, n_weeks=40)
    split = assign_groups(p, p.geos, "go_dark", end=40)
    feats = split["features"]
    bad = balance(feats, {"treatment": p.geos[:8], "control": p.geos[8:]}, "control")
    assert bad["rating"] == "poor" and any("level" in w for w in bad["warnings"])
    assert balance(feats, split["groups"], "control")["rating"] == "good"
    assert split["rerandomisation"]["draws"] < 2000


def test_unreachable_balance_is_reported_not_hidden():
    """8 geos of spread sizes: no split balances, and the design says so."""
    p = toy_panel(n_geos=8, n_weeks=40, seed=0)
    split = assign_groups(p, p.geos, "go_dark", end=40)
    b = balance(split["features"], split["groups"], "control")
    assert split["rerandomisation"]["draws"] == 2000
    assert b["rating"] == "poor" and b["warnings"]


def test_factorial_needs_eight_geos_and_warns_below_sixteen(models, panel_c):
    small = GeoPanel(panel_c.dates, panel_c.geos[:6],
                     {g: panel_c.outcome[g] for g in panel_c.geos[:6]},
                     {c: {g: v[g] for g in panel_c.geos[:6]} for c, v in panel_c.spend.items()})
    with pytest.raises(ValueError, match=r"four groups of at least 2 geos.*there are 6"):
        design_experiment(models, small, design="factorial", channels=["tv", "search"])
    d = design_experiment(models, panel_c, design="factorial", channels=["tv", "search"],
                          geos=panel_c.geos[:12], n_sims=500, suggest=False)
    assert all(len(v) == 3 for v in d["geos"].values())
    assert any("Only 3 geos per group" in w for w in d["warnings"])


def test_design_rejects_impossible_spend_changes(models, panel_c):
    with pytest.raises(ValueError, match="go-dark"):
        design_experiment(models, panel_c, channel="tv", spend_change_pct=-0.5)
    with pytest.raises(ValueError, match="> 0"):
        design_experiment(models, panel_c, design="scale_up", channel="tv", spend_change_pct=-0.2)
    with pytest.raises(ValueError, match="no channel"):
        design_experiment(models, panel_c, channel="radio")


def test_go_dark_design_on_business_c(models, panel_c):
    d = design_experiment(models, panel_c, channel="tv", weeks=8, n_sims=1000)
    assert len(d["geos"]["treatment"]) == len(d["geos"]["control"]) == 8
    assert d["balance"]["rating"] in ("good", "acceptable")
    pooled = d["expected_effect"]["pooled"]
    assert pooled["median"] < 0  # going dark loses outcome
    oc = d["reliability"]["operating_characteristics"]
    assert 0 <= oc["false_positive_rate"] <= 1 and 0 <= oc["assurance"] <= 1
    assert len(d["reliability"]["folds"]) >= 4
    assert set(d["spend"]["x"]) == set(d["geos"]["treatment"])
    assert all(v < 0 for v in d["spend"]["delta_x"].values())
    assert "Proposed test" in d["summary"]
    # Deterministic for a seed.
    again = design_experiment(models, panel_c, channel="tv", weeks=8, n_sims=1000)
    assert again["geos"] == d["geos"] and again["reliability"] == d["reliability"]


# ----------------------------------------------------- built-in estimator

def _twfe(panel, groups, start, length, pre_weeks, terms):
    """Least squares with geo and week dummies, by numpy (the reference)."""
    np = pytest.importorskip("numpy")
    geos = [g for v in groups.values() for g in v]
    weeks = list(range(start - pre_weeks, start + length))
    rows, ys = [], []
    for g in geos:
        pre = sum(panel.outcome[g][start - pre_weeks:start]) / pre_weeks
        for t in weeks:
            post = t >= start
            x = [float(post and g in set(term)) for term in terms]
            x += [float(g == h) for h in geos]
            x += [float(t == w) for w in weeks[1:]]
            rows.append(x)
            ys.append(panel.outcome[g][t] / pre)
    beta = np.linalg.lstsq(np.array(rows), np.array(ys), rcond=None)[0]
    return beta[:len(terms)]


def test_builtin_did_equals_two_way_fixed_effects():
    p = toy_panel(n_geos=8, n_weeks=50, effect={"g01": -0.1, "g03": -0.1}, start=40, length=6)
    groups = {"treatment": ["g01", "g03", "g04", "g06"], "control": ["g00", "g02", "g05", "g07"]}
    d = did(p, groups, 40, 6, pre_weeks=20)
    (coef,) = _twfe(p, groups, 40, 6, 20, [groups["treatment"]])
    assert d["relative"] == pytest.approx(coef, abs=1e-10)


def test_builtin_factorial_contrast_equals_interaction_coefficient():
    p = toy_panel(n_geos=8, n_weeks=50, seed=4)
    groups = {"a_on_b_on": ["g00", "g04"], "a_on_b_off": ["g01", "g05"],
              "a_off_b_on": ["g02", "g06"], "a_off_b_off": ["g03", "g07"]}
    d = did(p, groups, 40, 6, pre_weeks=20)
    on_a = groups["a_on_b_on"] + groups["a_on_b_off"]
    on_b = groups["a_on_b_on"] + groups["a_off_b_on"]
    a, b, ab = _twfe(p, groups, 40, 6, 20, [on_a, on_b, groups["a_on_b_on"]])
    assert d["relative"] == pytest.approx(ab, abs=1e-10)
    assert d["main_effects_relative"]["a"] == pytest.approx(a, abs=1e-10)


# --------------------------------------------------------------- analysis

def _res(method, est, lo, hi):
    out = {"method": method, "estimate": est, "se": (hi - lo) / 3.29, "ci": [lo, hi],
           "ci_level": 0.9, "weeks": 8, "measures": "lift"}
    if method == "placebo_did":
        # The real readout always reports its own checks, and one without
        # them isn't registered (v0.12, tests/test_placebo_checks.py): the
        # stand-in passes both, as business E's four readouts do.
        out["placebos"] = {"effective": 27, "total": 40}
        out["false_positive_check"] = {"held_out": 40, "excluded_zero": 2, "allowed": 6,
                                       "passes": True}
    if method == "causalpy":
        # Likewise for the synthetic control (v0.12 audit,
        # tests/test_synthetic_control_checks.py): a sound sampler and fit.
        out["sampler"] = {"mcmc": True, "max_r_hat": 1.0, "divergences": 0, "draws": 4000,
                          "min_ess_bulk": 1000.0}
        out["pre_fit_r2"] = {"treated": 0.8}
    return out


@pytest.mark.parametrize("a,b,expected", [
    ((-10, -20, -2), (-12, -18, -5), "agree"),
    ((-10, -20, -2), (-8, -18, 3), "differ_in_certainty"),
    ((-10, -20, -2), (10, 4, 16), "disagree"),
    ((-10, -12, -8), (-30, -35, -25), "disagree"),
])
def test_verdict(a, b, expected):
    assert analysis.verdict(_res("pyfixest", *a), _res("causalpy", *b))[0] == expected


def test_plan_and_result_records_round_trip(models, panel_c, tmp_path):
    d = design_experiment(models, panel_c, channel="tv", weeks=8, n_sims=500, suggest=False)
    plan = analysis.plan_record(d, exp_id="c-tv-plan")
    assert plan["source"] == "planned" and "lift" not in plan
    # The test starts after the A/A weeks (0.12.1; before, on 2026-06-29):
    # 4 weeks here, recommended, so 2026-06-29 to 2026-07-20 run first.
    assert (d["aa_period"]["start_date"], d["aa_period"]["end_date"]) == ("2026-06-29", "2026-07-20")
    assert plan["start_date"] == "2026-07-27" and plan["end_date"] == "2026-09-14"
    folder = tmp_path / "experiments"
    saved = registry.register(folder, plan)
    res = {"methods": {"pyfixest": _res("pyfixest", -20000, -45000, 5000),
                       "causalpy": _res("causalpy", -18000, -30000, -6000)},
           "verdict": "differ_in_certainty", "summary": "x"}
    rec = analysis.build_record(saved, res, exp_id="c-tv-plan", start_date=plan["start_date"],
                                end_date=plan["end_date"], source="simulated")
    assert rec["lift"]["method"] == "pyfixest" and rec["lift"]["estimate"] == -20000
    tau = d["reliability"]["null_model"]["tau"]["mean"]
    assert rec["lift"]["structural_sd"] == tau
    out = registry.register(folder, rec)
    assert out["revision"] == 2 and out["history"][0]["record"]["source"] == "planned"


def test_a_cooldown_plan_measures_longer_but_changes_spend_only_in_the_test_weeks(
        models, panel_c, tmp_path):
    d = design_experiment(models, panel_c, channel="tv", weeks=4, cooldown_weeks=6,
                          n_sims=300, suggest=False)
    plan = analysis.plan_record(d, exp_id="c-tv-cool")
    # 10 weeks, after the A/A weeks (0.12.1; before, 2026-06-29 to 2026-08-31).
    assert d["aa_period"]["end_date"] == "2026-07-20"
    assert plan["start_date"] == "2026-07-27" and plan["end_date"] == "2026-09-28"
    assert plan["weeks"] == 4 and plan["cooldown_weeks"] == 6 and plan["measured_weeks"] == 10
    saved = registry.register(tmp_path / "experiments", plan)
    res = {"methods": {"pyfixest": {**_res("pyfixest", -20000, -45000, 5000), "weeks": 10}},
           "verdict": "agree", "summary": "x"}
    rec = analysis.build_record(saved, res, exp_id="c-tv-cool", start_date=plan["start_date"],
                                end_date=plan["end_date"], source="simulated")
    assert rec["weeks"] == 4 and rec["measured_weeks"] == 10


def test_missing_library_gives_install_advice(tmp_path):
    try:
        import pyfixest  # noqa: F401
        pytest.skip("pyfixest is installed here")
    except ImportError:
        pass
    env = {**os.environ, "RAPID_MMM_PYFIXEST_PYTHON": sys.executable}
    spec = {"csv": str(BUSINESS_C / "weekly.csv"), "date_column": "date", "geo_column": "geo",
            "outcome_column": "revenue", "groups": {"treatment": ["g01"], "control": ["g02"]},
            "start_date": "2026-05-04", "end_date": "2026-06-22"}
    with pytest.raises(analysis.MethodUnavailable, match=r"rapid-mmm\[pyfixest\]"):
        analysis.run_method("pyfixest", spec, env)


ONE_TREATED = {"geos": {"treatment": ["atlantic"], "control": ["ontario", "quebec", "west"]}}
GEO_SPEC = {"csv": str(BUSINESS_C / "weekly.csv")}      # analyze() reads the file before any method


def _fake_methods(monkeypatch, calls, fail=()):
    """run_method without subprocesses: CausalPy-like results, or a failure."""
    def fake(method, spec, env=None):
        calls.append(method)
        if method in fail:
            raise RuntimeError(f"{method} failed: something broke")
        return _res(method, -170000, -330000, -10000)
    monkeypatch.setattr(analysis, "run_method", fake)


def test_one_treated_geo_reads_with_the_placebo_readout_in_pyfixests_place(
        monkeypatch, tmp_path):
    """PyFixest's CRV3 can't run with one treated geo (it stopped on a raw
    collinearity error on business E's tests). It is skipped with a reason
    naming the geo, the placebo readout runs in its place (v0.11), and the
    verdict compares it with CausalPy as it would PyFixest."""
    calls = []
    _fake_methods(monkeypatch, calls)
    res = analysis.analyze(GEO_SPEC, tmp_path, ONE_TREATED, "2026-07-20", "2026-09-07")
    assert calls == ["placebo_did", "causalpy"]
    assert set(res["methods"]) == {"placebo_did", "causalpy"} and res["verdict"] == "agree"
    why = res["unavailable"]["pyfixest"]
    assert "at least two geos in every group" in why and "1 treatment geo (atlantic)" in why
    assert "placebo readout (placebo_did) reads it in PyFixest's place" in why


def test_one_treated_geo_with_pyfixest_asked_for_reads_with_the_placebo_readout(
        monkeypatch, tmp_path):
    calls = []
    _fake_methods(monkeypatch, calls)
    res = analysis.analyze(GEO_SPEC, tmp_path, ONE_TREATED, "2026-07-20", "2026-09-07",
                           methods=["pyfixest"])
    assert calls == ["placebo_did"]
    assert res["verdict"] == "single_method" and set(res["methods"]) == {"placebo_did"}
    assert res["summary"] == "Only placebo_did ran."


def test_a_one_geo_factorial_cell_still_has_no_frequentist_method(monkeypatch, tmp_path):
    """The placebo readout reads lift tests only, so a factorial with a
    one-geo cell is CausalPy's alone, and the reason says so."""
    calls = []
    _fake_methods(monkeypatch, calls)
    design = {"geos": {"a_on_b_on": ["g01"], "a_on_b_off": ["g02", "g03"],
                       "a_off_b_on": ["g04", "g05"], "a_off_b_off": ["g06", "g07"]}}
    res = analysis.analyze(GEO_SPEC, tmp_path, design, "2026-07-20", "2026-09-07")
    assert calls == ["causalpy"] and res["verdict"] == "single_method"
    assert "no frequentist method reads this test" in res["unavailable"]["pyfixest"]


def test_other_tests_weeks_run_to_the_end_of_their_measured_weeks():
    recs = [{"id": "a", "start_date": "2026-07-20", "end_date": "2026-09-07", "weeks": 8,
             "measured_weeks": 10},
            {"id": "b", "start_date": "2026-01-05", "end_date": "2026-02-16", "weeks": 7},
            {"id": "me", "start_date": "2026-03-02", "end_date": "2026-04-20"}]
    assert analysis.other_tests_weeks(recs, "me") == [("2026-07-20", "2026-09-21"),
                                                      ("2026-01-05", "2026-02-16")]


def test_two_treated_geos_still_run_pyfixest(monkeypatch, tmp_path):
    calls = []
    _fake_methods(monkeypatch, calls)
    design = {"geos": {"treatment": ["atlantic", "ontario"], "control": ["quebec", "west"]}}
    res = analysis.analyze(GEO_SPEC, tmp_path, design, "2026-07-20", "2026-09-07")
    assert calls == ["pyfixest", "causalpy"] and res["unavailable"] == {}


def test_a_failing_method_does_not_stop_the_other(monkeypatch, tmp_path):
    calls = []
    _fake_methods(monkeypatch, calls, fail=("pyfixest",))
    design = {"geos": {"treatment": ["g01", "g03"], "control": ["g02", "g04"]}}
    res = analysis.analyze(GEO_SPEC, tmp_path, design, "2026-07-20", "2026-09-07")
    assert calls == ["pyfixest", "causalpy"] and set(res["methods"]) == {"causalpy"}
    assert "pyfixest failed: something broke" in res["unavailable"]["pyfixest"]


def test_when_every_method_fails_both_reasons_are_reported(monkeypatch, tmp_path):
    calls = []
    _fake_methods(monkeypatch, calls, fail=("placebo_did", "causalpy"))
    with pytest.raises(analysis.AnalysisFailed) as e:
        analysis.analyze(GEO_SPEC, tmp_path, ONE_TREATED, "2026-07-20", "2026-09-07")
    assert "pyfixest: not run" in str(e.value) and "causalpy failed: something broke" in str(e.value)
    assert "placebo_did failed: something broke" in str(e.value)


def _workspace_with_test(tmp_path, monkeypatch, treatment):
    """A workspace whose registry holds one planned test; returns the registry."""
    (tmp_path / "workspace.json").write_text(json.dumps({"geo_data": GEO_SPEC}), encoding="utf-8")
    monkeypatch.setenv("MMM_MODELS", f"m={tmp_path / 'model'}")
    for k in ("MMM_EXPERIMENTS", "MMM_GEO_DATA"):
        monkeypatch.delenv(k, raising=False)
    control = [g for g in ("g05", "g06", "g07", "g08")]
    rec = {"id": "c-tv-test", "design_type": "go_dark", "channel": "tv", "outcome": "revenue",
           "start_date": "2026-07-06", "end_date": "2026-08-24", "weeks": 8,
           "geos": {"treatment": treatment, "control": control}, "source": "planned",
           "spend": {"x": {g: 1000.0 for g in treatment}, "delta_x": {g: -1000.0 for g in treatment}}}
    folder = tmp_path / "experiments"
    registry.register(folder, rec)
    return folder


@pytest.mark.parametrize("treatment, methods", [
    (["g01"], ["causalpy"]),          # one treated geo, CausalPy alone asked for
    (["g01", "g02"], ["causalpy"]),   # one method asked for
])
def test_a_causalpy_only_result_is_a_readout_not_registered(monkeypatch, tmp_path,
                                                            treatment, methods):
    """Calibration needs both methods to agree: a result from CausalPy alone
    comes back as a readout, the registry is unchanged, and the answer says
    why and how to decide by hand."""
    from rapid_mmm import server
    folder = _workspace_with_test(tmp_path, monkeypatch, treatment)
    _fake_methods(monkeypatch, [])
    out = server.analyze_experiment("c-tv-test", methods=methods)
    assert out["verdict"] == "single_method" and set(out["methods"]) == {"causalpy"}
    assert out["registered"] is None
    assert "calibration needs both methods" in out["calibration"]
    assert "manual decision" in out["calibration"]
    rec = registry.get(folder, "c-tv-test")
    assert rec["revision"] == 1 and "lift" not in rec


def test_an_agreed_result_is_still_registered(monkeypatch, tmp_path):
    from rapid_mmm import server
    folder = _workspace_with_test(tmp_path, monkeypatch, ["g01", "g02"])
    _fake_methods(monkeypatch, [])
    out = server.analyze_experiment("c-tv-test")
    assert out["verdict"] == "agree" and out["registered"]["revision"] == 2
    assert "calibration" not in out
    rec = registry.get(folder, "c-tv-test")
    assert rec["revision"] == 2 and rec["lift"]["method"] == "pyfixest"


@pytest.mark.parametrize("freq", ["pyfixest", "placebo_did"])
def test_differ_in_certainty_registers_the_more_uncertain_method(freq):
    """Phase 1 item 2: the methods agree on the size but only one interval
    excludes zero, so calibration takes the more uncertain method's numbers,
    here CausalPy's, and says why. ``agree`` keeps the frequentist method's."""
    design = {"design_type": "go_dark", "channel": "tv", "weeks": 8,
              "geos": {"treatment": ["g01"], "control": ["g02", "g03"]},
              "spend": {"x": {"g01": 1000.0}, "delta_x": {"g01": -1000.0}}}
    narrow = _res(freq, -100.0, -150.0, -50.0)
    wide = _res("causalpy", -90.0, -200.0, 20.0)
    res = {"methods": {freq: narrow, "causalpy": wide}, "summary": ""}
    v, _ = analysis.verdict(narrow, wide)
    assert v == "differ_in_certainty"
    rec = analysis.build_record(design, {**res, "verdict": v}, exp_id="t",
                                start_date="2026-07-06", end_date="2026-08-24")
    assert rec["lift"]["method"] == "causalpy" and rec["lift"]["se"] == wide["se"]
    assert rec["lift"]["ci"] == [-200.0, 20.0]
    assert rec["lift"]["chosen_because"] == "larger se (differ_in_certainty)"
    agreed = analysis.build_record(design, {**res, "verdict": "agree"}, exp_id="t",
                                   start_date="2026-07-06", end_date="2026-08-24")
    assert agreed["lift"]["method"] == freq and "chosen_because" not in agreed["lift"]


@pytest.mark.parametrize("freq", ["pyfixest", "placebo_did"])
def test_differ_in_certainty_chooses_by_se_not_by_interval_width(freq):
    """"More uncertain" is the larger se, the number calibration uses
    (sqrt(se^2 + tau^2)). Placebo and posterior quantiles needn't be 3.29 se
    wide, so here the frequentist interval is the wider one, from heavy
    placebo tails, while CausalPy has the larger se: CausalPy is registered.
    Choosing by width would register the smaller se."""
    design = {"design_type": "go_dark", "channel": "tv", "weeks": 8,
              "geos": {"treatment": ["g01"], "control": ["g02", "g03"]},
              "spend": {"x": {"g01": 1000.0}, "delta_x": {"g01": -1000.0}}}
    heavy_tails = {**_res(freq, -100.0, -210.0, 15.0), "se": 40.0}      # width 225
    posterior = {**_res("causalpy", -95.0, -150.0, -40.0), "se": 60.0}  # width 110
    assert analysis.verdict(heavy_tails, posterior)[0] == "differ_in_certainty"
    res = {"methods": {freq: heavy_tails, "causalpy": posterior},
           "verdict": "differ_in_certainty", "summary": ""}
    rec = analysis.build_record(design, res, exp_id="t", start_date="2026-07-06",
                                end_date="2026-08-24")
    assert rec["lift"]["method"] == "causalpy" and rec["lift"]["se"] == 60.0


@pytest.mark.parametrize("order", ["causalpy_first", "frequentist_first"])
def test_differ_in_certainty_on_equal_se_keeps_the_frequentist_method_and_says_so(order):
    """Second review: on a tie, max() took whichever method came first and
    still said "larger se"."""
    design = {"design_type": "go_dark", "channel": "tv", "weeks": 8,
              "geos": {"treatment": ["g01"], "control": ["g02", "g03"]},
              "spend": {"x": {"g01": 1000.0}, "delta_x": {"g01": -1000.0}}}
    a = {**_res("pyfixest", -100.0, -190.0, -10.0), "se": 50.0}
    b = {**_res("causalpy", -95.0, -180.0, 5.0), "se": 50.0}
    methods = {"causalpy": b, "pyfixest": a} if order == "causalpy_first" else \
        {"pyfixest": a, "causalpy": b}
    res = {"methods": methods, "verdict": "differ_in_certainty", "summary": ""}
    rec = analysis.build_record(design, res, exp_id="t", start_date="2026-07-06",
                                end_date="2026-08-24")
    assert rec["lift"]["method"] == "pyfixest"
    assert rec["lift"]["chosen_because"] == "equal se: the frequentist method (differ_in_certainty)"


def test_analyze_experiment_reads_a_records_measured_weeks_by_default(monkeypatch, tmp_path):
    """Phase 1 item 4: a record with a cool-down (``measured_weeks``) is read
    over those weeks, the window its true lift covers, and the new revision
    keeps ``weeks`` as the weeks spend changed."""
    from rapid_mmm import server
    folder = _workspace_with_test(tmp_path, monkeypatch, ["g01", "g02"])
    rec = registry.get(folder, "c-tv-test")
    rec["measured_weeks"] = 10                      # 8 test weeks plus 2
    registry.register(folder, rec)
    seen = []

    def fake(method, spec, env=None):
        seen.append((spec["start_date"], spec["end_date"]))
        return {**_res(method, -170000, -330000, -10000), "weeks": 10}
    monkeypatch.setattr(analysis, "run_method", fake)
    out = server.analyze_experiment("c-tv-test")
    assert set(seen) == {("2026-07-06", "2026-09-07")}
    new = registry.get(folder, "c-tv-test")
    assert out["registered"]["revision"] == new["revision"] == 3
    assert (new["weeks"], new["measured_weeks"], new["cooldown_weeks"]) == (8, 10, 2)
    assert new["end_date"] == rec["end_date"] == "2026-08-24"   # the test weeks' end, kept
    assert analysis.measured_dates({"start_date": "2026-07-06", "end_date": "2026-08-24"}) == \
        ("2026-07-06", "2026-08-24")


def test_every_method_must_read_the_whole_window():
    """Second review: the check looked at the first method only, so a
    CausalPy read of 10 weeks beside a PyFixest read of 8 registered."""
    rec = {"start_date": "2026-07-06", "end_date": "2026-08-24", "weeks": 8,
           "measured_weeks": 10}
    res = {"methods": {"causalpy": {"weeks": 10}, "pyfixest": {"weeks": 8}}}
    assert "read 8/10 weeks" in analysis.window_note(rec, res)
    assert analysis.window_note(rec, {"methods": {"causalpy": {"weeks": 10},
                                                  "pyfixest": {"weeks": 10}}}) is None


def test_a_records_own_dates_count_when_they_span_more_than_its_weeks():
    """A hand-entered record whose end_date covers a cool-down it doesn't
    count in measured_weeks is read, and registered, over its own dates."""
    rec = {"start_date": "2026-07-06", "end_date": "2026-09-07", "weeks": 8}
    assert analysis.planned_weeks(rec) == 10
    assert analysis.window_note(rec, {"methods": {"pyfixest": {"weeks": 10}}}) is None


@pytest.mark.parametrize("read", [6, 8, 9])
def test_a_read_shorter_than_the_measured_window_is_a_readout_not_a_record(
        monkeypatch, tmp_path, read):
    """An interim read, or a window whose last weeks aren't in the geo data
    yet, comes back as a readout. Registering it would shrink ``weeks``
    (the spend weeks) or the measured window for every later revision."""
    from rapid_mmm import server
    folder = _workspace_with_test(tmp_path, monkeypatch, ["g01", "g02"])
    rec = registry.get(folder, "c-tv-test")
    rec["measured_weeks"] = 10
    registry.register(folder, rec)
    weeks = {"n": read}

    def fake(method, spec, env=None):
        return {**_res(method, -170000, -330000, -10000), "weeks": weeks["n"]}
    monkeypatch.setattr(analysis, "run_method", fake)
    out = server.analyze_experiment("c-tv-test")
    assert out["registered"] is None
    assert f"read {read} weeks" in out["calibration"] and "10 weeks" in out["calibration"]
    after = registry.get(folder, "c-tv-test")
    assert after["revision"] == 2 and (after["weeks"], after["measured_weeks"]) == (8, 10)
    # The next, complete read still divides by the 8 weeks spend changed.
    weeks["n"] = 10
    out = server.analyze_experiment("c-tv-test")
    full = registry.get(folder, "c-tv-test")
    assert out["registered"]["revision"] == full["revision"] == 3
    assert (full["weeks"], full["measured_weeks"], full["cooldown_weeks"]) == (8, 10, 2)


def test_build_record_refuses_a_read_shorter_than_the_spend_weeks():
    design = {"design_type": "go_dark", "channel": "tv", "weeks": 8,
              "geos": {"treatment": ["g01"], "control": ["g02", "g03"]},
              "spend": {"x": {"g01": 1000.0}, "delta_x": {"g01": -1000.0}}}
    res = {"methods": {"pyfixest": {**_res("pyfixest", -1.0, -2.0, -0.5), "weeks": 6}},
           "verdict": "single_method", "summary": ""}
    with pytest.raises(ValueError, match="fewer than the 8 weeks spend changed"):
        analysis.build_record(design, res, exp_id="t", start_date="2026-07-06",
                              end_date="2026-08-10")


def test_a_new_revision_keeps_the_exclusion_and_records_its_own_pre_period(
        monkeypatch, tmp_path):
    """Re-analysing a record must not put an excluded test back into
    calibration: business E's OLV, social and search records carry
    ``exclude_from_calibration``, and before this fix their next revision
    dropped it. The pre-period is the new readout's own (the methods' pre
    weeks before the start), not the earlier readout's."""
    from rapid_mmm import server
    folder = _workspace_with_test(tmp_path, monkeypatch, ["g01"])
    rec = registry.get(folder, "c-tv-test")
    rec["exclude_from_calibration"] = "the readout fails its check against the exact test"
    rec["pre_period"] = {"start_date": "2026-04-06", "end_date": "2026-06-29"}
    registry.register(folder, rec)

    def fake(method, spec, env=None):
        return {**_res(method, -170000, -330000, -10000), "pre_weeks": 26}
    monkeypatch.setattr(analysis, "run_method", fake)
    out = server.analyze_experiment("c-tv-test")
    new = registry.get(folder, "c-tv-test")
    assert out["registered"]["revision"] == new["revision"] == 3 and "lift" in new
    assert new["exclude_from_calibration"] == rec["exclude_from_calibration"]
    # 26 weeks before 2026-07-06, through the week before it
    assert new["pre_period"] == {"start_date": "2026-01-05", "end_date": "2026-06-29"}
    found, notes = registry.matching(registry.load_all(folder), ["tv"])
    assert found == [] and any("excluded from calibration" in n for n in notes)


def test_business_es_excluded_tests_stay_out_after_a_placebo_readout(tmp_path):
    """On a copy of business E's registry: every test re-registered from a
    two-method readout, and still only TV calibrates."""
    import shutil
    from pathlib import Path
    src = Path(__file__).resolve().parents[1] / "data" / "business_e" / "experiments"
    folder = tmp_path / "experiments"
    shutil.copytree(src, folder)
    for rec in registry.load_all(folder):
        res = {"methods": {m: {**_res(m, -1.0, -2.0, -0.5), "weeks": rec["measured_weeks"]}
                           for m in ("placebo_did", "causalpy")},
               "verdict": "agree", "summary": ""}
        start, end = analysis.measured_dates(rec)
        registry.register(folder, analysis.build_record(
            rec, res, exp_id=rec["id"], start_date=start, end_date=end,
            currency=rec.get("currency"), source="simulated", notes=rec.get("notes", "")))
    recs = registry.load_all(folder)
    assert all(r["revision"] == 4 for r in recs if r["id"] == "e-tv-go-dark-atlantic")
    found, _ = registry.matching(recs, ["tv", "olv", "social", "search"])
    assert [r["id"] for r in found] == ["e-tv-go-dark-atlantic"]
    assert all((r["weeks"], r["measured_weeks"]) in {(7, 9), (8, 10)} for r in recs)


def test_a_one_geo_test_is_registered_when_the_placebo_readout_and_causalpy_agree(
        monkeypatch, tmp_path):
    """The two-method rule, unchanged: with one treated geo the placebo
    readout is the frequentist method, its numbers are registered, and the
    other registered tests' weeks are handed to it to avoid."""
    from rapid_mmm import server
    folder = _workspace_with_test(tmp_path, monkeypatch, ["g01"])
    registry.register(folder, {
        "id": "c-other", "design_type": "go_dark", "channel": "search", "outcome": "revenue",
        "start_date": "2026-03-02", "end_date": "2026-04-20", "weeks": 8, "measured_weeks": 10,
        "geos": {"treatment": ["g02"], "control": ["g03", "g04"]}, "source": "planned",
        "spend": {"x": {"g02": 1.0}, "delta_x": {"g02": -1.0}}})
    specs = []

    def fake(method, spec, env=None):
        specs.append((method, spec))
        return _res(method, -170000, -330000, -10000)
    monkeypatch.setattr(analysis, "run_method", fake)
    out = server.analyze_experiment("c-tv-test")
    assert [m for m, _ in specs] == ["placebo_did", "causalpy"]
    assert specs[0][1]["exclude_dates"] == [["2026-03-02", "2026-05-04"]]
    assert out["verdict"] == "agree" and out["registered"]["revision"] == 2
    assert registry.get(folder, "c-tv-test")["lift"]["method"] == "placebo_did"


@pytest.mark.pyfixest
def test_pyfixest_crv3_really_fails_with_one_treated_geo():
    """The reason for the skip: if a PyFixest release ever handles one
    treated geo, this fails and the guard in analysis.cannot_run can be
    revisited."""
    spec = {"csv": str(DATA / "business_e" / "weekly.csv"), "date_column": "date",
            "geo_column": "geo", "outcome_column": "revenue",
            "groups": ONE_TREATED["geos"], "start_date": "2026-07-20",
            "end_date": "2026-09-07", "pre_weeks": 26}
    with pytest.raises(RuntimeError, match="collinear"):
        analysis.run_method("pyfixest", spec)


# ---------------------------------------------------------- recommend

def test_preposterior_shrinks_disagreement_by_weight():
    pp = preposterior({"a": (1.0, 0.5), "b": (3.0, 0.5)}, se_test=0.5)
    # Each model moves halfway to the pooled mean 2.0: 1.5 and 2.5.
    assert pp["disagreement_before"] == pytest.approx(2.0)
    assert pp["disagreement_after"] == pytest.approx(1.0)
    assert pp["uncertainty_after"] == pytest.approx(0.5 / math.sqrt(2))
    noisy = preposterior({"a": (1.0, 0.5), "b": (3.0, 0.5)}, se_test=1.0)
    # w = 0.25 / 1.25 = 0.2: 1.2 and 2.8.
    assert noisy["disagreement_after"] == pytest.approx(1.6)
    sure = preposterior({"a": (1.0, 0.0), "b": (3.0, 0.5)}, se_test=0.5)
    assert sure["disagreement_after"] == pytest.approx(1.5)  # only b moves, to 2.5


# ------------------------------------------------- server and hygiene

HEAVY = ("numpy", "pandas", "pymc", "pymc_marketing", "pytensor", "arviz", "meridian",
         "tensorflow", "jax", "rpy2", "nevergrad", "statsmodels", "scipy", "causalpy",
         "pyfixest", "rapid_mmm.methods.pyfixest_did", "rapid_mmm.methods.causalpy_sc")


@pytest.fixture
def workspace(tmp_path):
    (tmp_path / "models.json").write_text(json.dumps(
        {n: str(DATA / f"{n}_sample") for n in ("meridian", "pymc", "robyn")}), encoding="utf-8")
    (tmp_path / "workspace.json").write_text(json.dumps({"geo_data": {
        "csv": str(BUSINESS_C / "weekly.csv"), "date_column": "date", "geo_column": "geo",
        "outcome_column": "revenue",
        "spend_columns": {"tv": "tv_spend", "search": "search_spend",
                          "social": "social_spend"}}}), encoding="utf-8")
    return tmp_path


def test_server_experiment_tools_import_no_heavy_library(workspace):
    code = ("import json, sys, rapid_mmm.server as s; "
            "d = s.design_experiment(channel='tv', register_as='c-tv-1'); "
            "f = s.design_experiment(design='factorial', channels=['tv', 'search']); "
            "r = s.recommend_next_measurement(); "
            "l = s.list_experiments(); "
            f"print(json.dumps([d['registered'], f['verdict'], r['candidates'][0]['test'], "
            f"[e['id'] for e in l['experiments']], [m for m in {HEAVY!r} if m in sys.modules]]))")
    env = {**os.environ, "MMM_MODELS": str(workspace / "models.json")}
    for k in ("MMM_EXPERIMENTS", "MMM_RUNS", "MMM_GEO_DATA"):
        env.pop(k, None)
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env,
                       timeout=600)
    assert r.returncode == 0, r.stderr
    registered, fverdict, top, ids, heavy = json.loads(r.stdout)
    assert registered["id"] == "c-tv-1" and registered["revision"] == 1
    assert fverdict in ("clear answer likely", "risky", "unlikely to give a clear answer")
    assert top and ids == ["c-tv-1"]
    assert heavy == []


def test_design_needs_geo_data(tmp_path):
    with pytest.raises(FileNotFoundError, match="workspace.json"):
        load_workspace_panel(tmp_path, env={})


# ------------------------------------------------------ real methods

def _sim_test(tmp_path):
    sys.path.insert(0, str(ROOT / "scripts"))
    import generate_business_c as gc
    panel = load_workspace_panel(BUSINESS_C)
    groups = assign_groups(panel, panel.geos, "go_dark", end=panel.n_weeks)["groups"]
    sim = gc.simulate({"tv": groups["treatment"]}, 8)
    gc.write_csv(tmp_path / "weekly.csv", sim)
    spec = {"csv": "weekly.csv", "date_column": "date", "geo_column": "geo",
            "outcome_column": "revenue"}
    return spec, groups, sim["dates"][104], sim["dates"][111]


@pytest.mark.pyfixest
def test_pyfixest_matches_the_builtin_did(tmp_path):
    spec, groups, start, end = _sim_test(tmp_path)
    res = analysis.analyze(spec, tmp_path, {"geos": groups}, start, end, ["pyfixest"])
    pf = res["methods"]["pyfixest"]
    panel = GeoPanel.load(tmp_path / "weekly.csv", "date", "geo", "revenue")
    d = did(panel, groups, 104, 8, pre_weeks=26)
    assert pf["estimate"] == pytest.approx(d["estimate"], rel=1e-9)
    assert pf["se"] > 0 and pf["ci"][0] < pf["estimate"] < pf["ci"][1]
    assert "CRV3" in pf["inference"]


@pytest.mark.causalpy
def test_causalpy_synthetic_control_runs(tmp_path):
    spec, groups, start, end = _sim_test(tmp_path)
    res = analysis.analyze(spec, tmp_path, {"geos": groups}, start, end, ["causalpy"],
                           sampling={"draws": 300, "tune": 300, "chains": 2, "cores": 1})
    cp = res["methods"]["causalpy"]
    assert cp["measures"] == "lift" and cp["draws"] == 600
    assert cp["ci"][0] < cp["estimate"] < cp["ci"][1]


def test_recommend_flags_a_shared_bias_the_ranking_cant_see(panel_c):
    """Meridian and PyMC-Marketing agree on search (8.7 and 8.0 per unit of
    spend; truth 3.6), so a disagreement ranking puts its test last. Meridian
    flags search for potential confounder bias: the recommender must say the
    ranking understates it and how well the test would catch a 50% bias."""
    from rapid_mmm.recommend import bias_check_power, recommend_next_measurement
    from rapid_mmm.results import MMMResults

    M = {n: MMMResults.load(BUSINESS_C / f"{n}_before") for n in ("meridian", "pymc")}
    rec = recommend_next_measurement(M, panel_c, weeks=4, n_sims=300, include_factorial=False)
    by = {c["test"]: c for c in rec["candidates"]}
    s = by["go-dark search"]
    assert s["rank"] > 1 and "shared_bias_risk" in s
    risk = s["shared_bias_risk"]
    assert risk["flagged_by"] == ["meridian"] and risk["power_to_detect_half"] > 0.8
    assert "go-dark search ranks" in rec["summary"] and "understates it" in rec["summary"]
    assert "meridian flags search" in rec["summary"]
    assert "shared_bias_risk" not in by["go-dark tv"]          # not flagged
    assert [b["test"] for b in rec["bias_checks"]][0] == "go-dark search"
    # The power: z = 0.5 * ROI / se against 1.645.
    assert bias_check_power(8.0, 1.0) == pytest.approx(0.99, abs=0.01)
    assert bias_check_power(2.0, 1.0) == pytest.approx(0.26, abs=0.01)
    assert bias_check_power(0.0, 1.0) is None


def test_recommend_adds_scale_up_for_unidentified_shapes_and_names_splits(models, panel_c):
    """A model that can't identify a channel's curve shape (too few spend
    levels) gets that channel a scale-up candidate, labelled as learning the
    shape (not scored); wide model splits are named; nothing else changes."""
    from dataclasses import replace

    from rapid_mmm.recommend import SPLIT_RATIO, recommend_next_measurement

    name = next(iter(models))
    flagged = dict(models)
    flagged[name] = replace(models[name], notes={**models[name].notes, "curve_shape": {
        "tv": {"spend_levels_ok": False, "contraction_ok": True},
        "search": {"spend_levels_ok": True, "contraction_ok": False}}})
    kw = dict(channels=["tv", "search"], n_sims=200, include_factorial=False)
    plain = recommend_next_measurement(models, panel_c, **kw)
    out = recommend_next_measurement(flagged, panel_c, **kw)
    assert sorted(c["test"] for c in plain["candidates"]) == ["go-dark search", "go-dark tv"]
    assert sorted(c["test"] for c in out["candidates"]) == [
        "go-dark search", "go-dark tv", "scale-up tv"]      # contraction alone: no scale-up
    up = next(c for c in out["candidates"] if c["test"] == "scale-up tv")
    assert up["learns_curve_shape"] and name in up["shape_note"]
    assert "doesn't score" in up["shape_note"] and "For curve shape: scale-up tv" in out["summary"]
    for c in out["candidates"]:
        vals = [m for m in c["model_roi"].values() if m]
        same = len({m > 0 for m in vals}) == 1
        mags = [abs(m) for m in vals]
        wide = len(vals) >= 2 and (not same or max(mags) >= SPLIT_RATIO * min(mags))
        assert ("split_note" in c) == wide, c["model_roi"]
    tv = next(c for c in out["candidates"] if c["test"] == "go-dark tv")
    assert "split_note" in tv                      # sample models: 3.25 against 1.52
    assert "split widely on tv" in out["summary"]


@pytest.mark.parametrize("means, split", [
    ({"a": -1.0, "b": -1.4}, False),           # both say it loses money, close
    ({"a": -1.0, "b": -1.6}, True),            # both say it loses money, 1.6x apart
    ({"a": 0.8, "b": 1.1}, False),             # both say it brings money in, close
    ({"a": 0.8, "b": 1.25}, True),             # both say it brings money in, 1.56x apart
    ({"a": -0.10, "b": 0.11}, True),           # opposite signs, even if close in size
    ({"a": 2.0, "b": 2.1, "c": -0.01}, True),  # one model the other way
    ({"a": 1.0}, False), ({"a": 1.0, "b": 0.0}, False),
])
def test_model_split(means, split):
    from rapid_mmm.recommend import model_split

    note = model_split("tv", means)
    assert (note is not None) == split, note
    if split and len({m > 0 for m in means.values() if m}) == 2:
        assert "direction" in note
    if split:
        assert all(f"{m:.2f}" in note for m in means.values()), note      # each with its own sign


def test_a_channels_return_has_the_same_sign_whether_the_test_adds_spend_or_not(models, panel_c, monkeypatch):
    """A go-dark test loses outcome and saves spend. The ranking gave tv a
    return of -5.35 there, while its own summary said 5.35 (issue 188)."""
    from rapid_mmm import recommend
    from rapid_mmm.results import MMMResults

    two = {"pymc": models["pymc"], "hb": MMMResults.load(DATA / "hb" / "hb_sample")}
    monkeypatch.setattr(recommend, "_shape_flags", lambda models: {"tv": ["hb"]})        # adds a scale-up test
    got = recommend.recommend_next_measurement(two, panel_c, channels=["tv"], n_sims=200)["candidates"]
    assert all(c["uncertainty_roi"]["before"] > c["uncertainty_roi"]["after"] > 0 for c in got)
    dark, more, both = ({c["test"]: c["model_roi"] for c in got}[t]
                        for t in ("go-dark tv", "scale-up tv", "2x2 factorial search x tv"))
    assert all(dark[name] > more[name] > 0 for name in two)              # the next unit of spend brings in less

    # A 2x2 test's figure is the synergy, and these two channels hurt each other in hb's sample.
    assert two["hb"].interactions[0].lift < 0 and both["hb"] < 0 and both["pymc"] == 0


def test_the_model_that_says_a_channel_loses_money_is_the_one_with_the_minus(models, panel_c, monkeypatch):
    """In the figures and in the sentences beside them."""
    from rapid_mmm import recommend

    times = {}

    def turned(*args, **kw):
        d = design_experiment(*args, **kw)
        for name, by in times.items():
            q = d["expected_effect"]["by_model"][name]
            q.update(mean=by * q["mean"], ci90=sorted(by * x for x in q["ci90"]))
        return d

    def ranked(**by):
        times.clear()
        times.update(by)
        return recommend.recommend_next_measurement(
            {n: models[n] for n in ("meridian", "pymc")}, panel_c, channels=["tv"], n_sims=200,
            include_factorial=False)["candidates"][0]

    monkeypatch.setattr(recommend, "design_experiment", turned)
    monkeypatch.setattr(recommend, "_bias_flags", lambda models: {"tv": ["meridian"]})
    none, one, both = ranked(), ranked(pymc=-1), ranked(meridian=-1, pymc=-1)
    m, p, avg = (*none["model_roi"].values(), none["shared_bias_risk"]["models_average_roi"])
    assert min(m, p, avg) > 0
    assert one["model_roi"] == {"meridian": m, "pymc": -p}
    assert (f"disagree on the direction of tv's effect: meridian +{m:.2f}, pymc -{p:.2f} per unit of spend changed."
            ) in one["split_note"]
    assert both["model_roi"] == {"meridian": -m, "pymc": -p}
    assert f"pymc puts its return at -{p:.2f} per unit of spend, meridian at -{m:.2f}." in both["split_note"]
    assert both["shared_bias_risk"]["models_average_roi"] == -avg
    assert f"half the models' average (-{avg / 2:.2f} against -{avg:.2f})" in both["shared_bias_risk"]["note"]
    assert str(ranked(pymc=-1e-9)["model_roi"]["pymc"]) == "0.0"                     # rounded away, and no minus sign left


def test_a_channel_that_does_nothing_has_no_minus_sign():
    from rapid_mmm.recommend import _models_normal

    nothing = {"expected_effect": {"by_model": {"robyn": {"mean": 0.0, "ci90": [0.0, 0.0]}}}}
    assert str(_models_normal(nothing, None, -1000.0)["robyn"]) == "(0.0, 0.0)"


@pytest.mark.parametrize("synergy, says", [(1, "lose"), (-15, "gain")])
def test_switching_off_a_channel_that_takes_outcome_away_is_a_gain(models, panel_c, synergy, says):
    """A synergy can take away more than its channel brings in. Such a test
    was "expected to lose -81,041 of outcome" (issue 197)."""
    m = models["meridian"]
    model = replace(m, interactions=tuple(replace(i, lift=synergy * i.lift) for i in m.interactions))
    cost = design_experiment({"meridian": model}, panel_c, channel="tv", suggest=False, fold_strategy="random",
                             n_sims=200)["cost"]
    change = cost["expected_outcome_change"]
    assert (change > 0) == (says == "gain")
    assert f"is expected to {says} {abs(change):,.0f} of outcome over the test (net " in cost["text"]


def test_pyfixest_uses_crv3_not_the_wild_bootstrap():
    """A change to the approved plan (wild cluster bootstrap -> CRV3; see
    CHANGELOG and docs/experiments.md). Every PyFixest analysis, the recovery
    study's included, goes through methods/pyfixest_did.py, which must fit
    with CRV3 by geo and must not call the wild bootstrap."""
    src = (ROOT / "src" / "rapid_mmm" / "methods" / "pyfixest_did.py").read_text(encoding="utf-8")
    assert 'vcov={"CRV3": "geo"}' in src
    assert ".wildboottest(" not in src


class _Period:
    def __init__(self, period, period_weeks=None):
        self.period, self.period_weeks, self.model_name = period, period_weeks, "m"


def test_period_weeks_uses_the_exports_own_length(caplog):
    """A weekly export records period_weeks (the weeks its totals cover):
    that is the length, whatever its dates' weekdays."""
    from rapid_mmm.design import _period_weeks

    warnings = []
    assert _period_weeks(_Period("2024-07-01/2026-06-22", 104), warnings) == 104
    assert _period_weeks(_Period("2024-01-01/2024-12-30", 52), warnings) == 52
    assert warnings == [] and not caplog.records


def test_period_weeks_without_the_field_reads_a_calendar_range_and_warns(caplog):
    """Without period_weeks the dates are a calendar range, both days
    included, even when both ends fall on the same weekday (2024-01-01 and
    2024-12-30 are Mondays: still 365 days, not 53 weekly rows), and the
    fallback is logged and returned as a warning."""
    from rapid_mmm.design import _period_weeks

    warnings = []
    with caplog.at_level("WARNING", logger="rapid_mmm.design"):
        got = _period_weeks(_Period("2024-01-01/2024-12-30"), warnings)
    assert got == pytest.approx(365 / 7)
    assert len(warnings) == 1 and "regenerate the export" in warnings[0]
    assert any("inferred" in r.getMessage() for r in caplog.records)
    _period_weeks(_Period("2024-01-01/2024-12-30"), warnings)
    assert len(warnings) == 1                              # said once per design
    assert _period_weeks(_Period("2026-01-05/2026-01-05")) == 1


def test_sample_a_period_lengths_are_unchanged(models):
    """Sample A's exports have no period_weeks, so their length is the
    original calendar formula, (days + 1) / 7, exactly as before."""
    import datetime

    from rapid_mmm.design import _period_weeks

    for name, r in models.items():
        assert r.period_weeks is None, name
        a, b = (datetime.date.fromisoformat(x) for x in r.period.split("/"))
        assert _period_weeks(r, []) == pytest.approx(((b - a).days + 1) / 7), name


def _sustained(r):
    """The model with its adstock dropped, so designs read its curve as a
    sustained level (the path for exports without adstock)."""
    import dataclasses

    return dataclasses.replace(r, carryover={})


def test_go_dark_counts_only_on_air_weeks(panel_c):
    """Business C's TV is on air 45 of 104 weeks. The test's spend saved is
    the treated geos' average over TV's last 13 on-air weeks, and each
    model's effect is its response per on-air week (period response / 45),
    not per calendar week (/ 104). Sustained-level reading."""
    from rapid_mmm.design import channel_change
    from rapid_mmm.results import MMMResults

    r = _sustained(MMMResults.load(BUSINESS_C / "pymc_before"))
    on = panel_c.on_air_weeks("tv")
    assert len(on) == 45 and panel_c.n_weeks == 104
    d = design_experiment({"pymc": r}, panel_c, channel="tv", weeks=8, n_sims=200,
                          suggest=False, seed=0)
    treated = d["geos"]["treatment"]
    per_on_week = panel_c.on_air_weekly_spend("tv", treated)
    assert d["cost"]["spend_change"] == pytest.approx(-8 * sum(per_on_week.values()), abs=0.01)
    calendar = panel_c.weekly_spend("tv", treated)           # includes off-air weeks
    assert sum(calendar.values()) < 0.8 * sum(per_on_week.values())

    share = (sum(panel_c.on_air_weekly_spend("tv", treated).values())
             / sum(panel_c.on_air_weekly_spend("tv", panel_c.geos).values()))
    per_calendar_week = channel_change(r, "tv", 0.0, treated, share, 8)
    want = sum(per_calendar_week) / len(per_calendar_week) * 104 / 45
    assert d["expected_effect"]["by_model"]["pymc"]["mean"] == pytest.approx(want, abs=0.01)
    assert any("on air in 45 of 104 weeks" in a for a in d["assumptions"])
    # The error's basis is stated: every overlapping window (v0.10.0
    # default), worth the 9 separate ones the history holds, and too few to
    # tell a 5% false positive rate from 10%.
    rel = d["reliability"]
    assert rel["fold_strategy"] == "all" and rel["placebo_windows"] == 65
    assert rel["effective_windows"] == 9 and rel["fpr_can_tell_target"] is False
    for text in (rel["caveat"], d["summary"]):
        assert "65 overlapping placebo windows" in text and "about 9 non-overlapping" in text
        assert "rests on 9 effective windows, too few to tell 5% from 10%" in text
    assert "from 9 effective windows" in d["summary"]
    # Independently of how the period's length is read: the treated share of
    # the period response, per on-air week (45), over 8 weeks.
    ch = r.channels["tv"]
    resp = [ch.predict(ch.spend, k) - ch.predict(0, k) for k in range(r.n_draws)]
    indep = -sum(resp) / len(resp) * share * 8 / 45
    assert d["expected_effect"]["by_model"]["pymc"]["mean"] == pytest.approx(indep, abs=0.01)
    # National curve: scaled by the treated share of on-air spend, and stated.
    sc = d["spend"]["scaling"]["pymc"]
    assert sc["method"] == "national curve x treated share"
    assert sc["treated_share"] == pytest.approx(share, abs=1e-4)
    assert any("not by revenue or population share" in a for a in d["assumptions"])

    # An always-on channel is unchanged: on-air weeks are every week.
    assert panel_c.on_air_weekly_spend("search", treated) == pytest.approx(
        panel_c.weekly_spend("search", treated))


def test_test_calendar_counts_planned_on_air_weeks(panel_c):
    """With a planned calendar, only on-air test weeks count toward spend and
    effect, and off-air weeks in the window are warned about; without one,
    a window longer than TV's median flight (5 weeks) is warned about."""
    from rapid_mmm.results import MMMResults

    m = {"pymc": _sustained(MMMResults.load(BUSINESS_C / "pymc_before"))}
    kw = dict(channel="tv", n_sims=200, suggest=False, seed=0)
    full = design_experiment(m, panel_c, weeks=8, planned_on_air=[True] * 8, **kw)
    gap = design_experiment(m, panel_c, weeks=8, planned_on_air=[True] * 5 + [False] * 3, **kw)
    assert full["calendar"]["source"] == "planned" and full["calendar"]["on_air_weeks"] == 8
    assert not any("off-air week" in w for w in full["warnings"])
    assert gap["calendar"]["on_air_weeks"] == 5 and gap["calendar"]["off_air_test_weeks"] == [6, 7, 8]
    assert any("includes 3 off-air weeks" in w and "6, 7, 8" in w for w in gap["warnings"])
    assert gap["cost"]["spend_change"] == pytest.approx(full["cost"]["spend_change"] * 5 / 8,
                                                        abs=0.02)
    e_full = full["expected_effect"]["by_model"]["pymc"]["mean"]
    e_gap = gap["expected_effect"]["by_model"]["pymc"]["mean"]
    assert e_gap == pytest.approx(e_full * 5 / 8, abs=0.02)
    assert "5 of the test's 8 weeks are on air" in gap["summary"]

    assumed = design_experiment(m, panel_c, weeks=8, **kw)
    assert assumed["calendar"]["source"] == "assumed"
    assert assumed["calendar"]["history"]["median_flight_weeks"] == 5
    assert any("No planned calendar" in w for w in assumed["warnings"])
    short = design_experiment(m, panel_c, weeks=4, **kw)
    assert not any("No planned calendar" in w for w in short["warnings"])
    search = design_experiment(m, panel_c, weeks=8, **{**kw, "channel": "search"})
    assert not any("No planned calendar" in w for w in search["warnings"])  # always on

    assert "history proxy" in assumed["spend"]["source"]
    assert "last 13 on-air weeks" in assumed["calendar"]["spend_source"]

    with pytest.raises(ValueError, match="one flag per test week"):
        design_experiment(m, panel_c, weeks=8, planned_on_air=[True] * 7, **kw)
    with pytest.raises(ValueError, match="no on-air week"):
        design_experiment(m, panel_c, weeks=2, planned_on_air=[False, False], **kw)


def test_planned_flighting_overrides_the_history_proxy_and_flags_extrapolation(panel_c):
    """planned_weekly_spend replaces the last-13-on-air-weeks proxy; spend
    outside TV's observed weekly range (7,075 to 11,217 nationally) is
    flagged, for a model with an exported range and one without (Robyn)."""
    from rapid_mmm.results import MMMResults

    m = {"pymc": MMMResults.load(BUSINESS_C / "pymc_before"),
         "robyn": MMMResults.load(BUSINESS_C / "robyn_before")}
    on = panel_c.on_air_weeks("tv")
    hist = {g: sum(panel_c.spend["tv"][g][t] for t in on) / len(on) for g in panel_c.geos}
    kw = dict(channel="tv", weeks=4, n_sims=200, suggest=False, seed=0)

    same = design_experiment(m, panel_c, planned_weekly_spend=hist, **kw)
    treated = same["geos"]["treatment"]
    assert same["spend"]["source"].startswith("planned flighting")
    assert same["spend"]["spend_level_vs_history"] == pytest.approx(1.0, abs=1e-4)
    assert same["spend"]["extrapolation"] == {}
    assert same["cost"]["spend_change"] == pytest.approx(-4 * sum(hist[g] for g in treated),
                                                         abs=0.02)
    assert same["spend"]["scaling"]["pymc"]["treated_share"] == pytest.approx(
        sum(hist[g] for g in treated) / sum(hist.values()), abs=1e-4)

    double = design_experiment(m, panel_c, planned_weekly_spend={g: 2 * v for g, v in hist.items()},
                               **kw)
    ex = double["spend"]["extrapolation"]
    assert set(ex) == {"pymc", "robyn"} and all(f["direction"] == "above" for f in ex.values())
    assert ex["pymc"]["range_from"] == "model export" and ex["robyn"]["range_from"] == "geo data"
    assert ex["pymc"]["observed_weekly_range"] == [7075.09, 11217.42]
    assert sum(any(w.startswith(f"{n}: the planned on-air spend is outside") for w in
                   double["warnings"]) for n in ("pymc", "robyn")) == 2
    # Read at twice the level, a concave curve returns less per unit of spend.
    per = lambda d: d["expected_effect"]["by_model"]["pymc"]["mean"] / d["cost"]["spend_change"]  # noqa: E731
    assert per(double) < per(same)

    half = design_experiment(m, panel_c, planned_weekly_spend={g: v / 2 for g, v in hist.items()},
                             **kw)
    assert half["spend"]["extrapolation"]["pymc"]["direction"] == "below"

    with pytest.raises(ValueError, match="needs every geo"):
        design_experiment(m, panel_c, planned_weekly_spend={"g01": 100.0}, **kw)


def test_go_dark_runs_the_change_through_each_engines_adstock(panel_c):
    """With the adstock exported, each measured week's effect is the curve at
    the adstocked spend minus the curve at the steady spend, draw by draw
    with the paired adstock draw, per model week (1 / on-air share); a
    cool-down adds the weeks after spend resumes. Checked by hand."""
    from rapid_mmm import carryover as co
    from rapid_mmm.design import _period_weeks, model_on_air_share
    from rapid_mmm.results import MMMResults

    r = MMMResults.load(BUSINESS_C / "pymc_before")
    spec = r.carryover["tv"]
    assert spec["convention"] == "pymc" and len(spec["draws"]) == r.n_draws
    kw = dict(channel="tv", n_sims=200, suggest=False, seed=0)
    d = design_experiment({"pymc": r}, panel_c, weeks=4, cooldown_weeks=2, **kw)
    assert d["measured_weeks"] == 6 and d["spend"]["measured_weeks"]["cooldown"] == 2
    treated = d["geos"]["treatment"]
    share = d["spend"]["scaling"]["pymc"]["treated_share"]
    s = model_on_air_share(r, "tv")
    ch = r.channels["tv"]
    W = _period_weeks(r)
    hand = []
    for k in range(r.n_draws):
        lv = co.levels(co.lag_weights(spec, spec["draws"][k]), 0.0, 4, 2)
        cur = ch.predict(ch.spend, k)
        tot = sum(ch.predict(ch.spend * x, k) - cur for x in lv)
        syn = sum(it.lift_at(k) * (ch.predict(ch.spend * x, k) / cur - 1)
                  for x in lv for it in r.interactions if "tv" in (it.channel_a, it.channel_b))
        hand.append((tot + syn) * share / (W * s))
    assert d["expected_effect"]["by_model"]["pymc"]["mean"] == pytest.approx(
        sum(hand) / len(hand), rel=1e-4)
    assert treated and d["spend"]["carryover"]["pymc"]["adstock_share_measured"] > 0.9

    # Without the cool-down less of the effect is measured; the sustained
    # reading (every dark week at the full effect) is larger still.
    no_cool = design_experiment({"pymc": r}, panel_c, weeks=4, **kw)
    flat = design_experiment({"pymc": _sustained(r)}, panel_c, weeks=4, **kw)
    e = lambda x: -x["expected_effect"]["by_model"]["pymc"]["mean"]  # noqa: E731
    assert e(no_cool) < e(d) and e(no_cool) < e(flat)
    assert any("own adstock" in a for a in d["assumptions"])


def test_an_engine_without_adstock_is_left_out_not_given_zero_carryover(panel_c):
    from rapid_mmm.results import MMMResults

    r = MMMResults.load(BUSINESS_C / "pymc_before")
    kw = dict(channel="tv", weeks=4, n_sims=200, suggest=False, seed=0)
    d = design_experiment({"pymc": r, "flat": _sustained(r)}, panel_c, **kw)
    assert set(d["expected_effect"]["by_model"]) == {"pymc"}
    assert d["spend"]["left_out"] == {"flat": "no adstock in export; re-export pending"}
    assert any(w.startswith("flat is left out of the expected effect") for w in d["warnings"])
    none = design_experiment({"flat": _sustained(r)}, panel_c, **kw)
    assert set(none["expected_effect"]["by_model"]) == {"flat"}
    assert any("No model's export records the adstock" in w for w in none["warnings"])


def test_grid_truth_matches_the_generator():
    """The grid's truth (TV dark for some weeks, then back on) equals the
    generator's own test lift when every test week is dark."""
    sys.path.insert(0, str(ROOT / "scripts"))
    import business_c_tv_grid as grid
    import generate_business_c as gen

    treated = ["g01", "g05", "g09"]
    for n in (2, 4):
        assert grid.true_lift(n, n, treated) == pytest.approx(
            gen.true_test_lift({"tv": treated}, n)["expected"], rel=1e-12)
    t = grid.truth(4, 6, treated)
    assert 0 < grid.truth(4, 0, treated)["share_captured"] < t["share_captured"] <= 1 + 1e-9


def test_carryover_grid_reports_windows_and_each_models_assurance(panel_c):
    sys.path.insert(0, str(ROOT / "scripts"))
    import business_c_tv_grid as grid

    from rapid_mmm.design import carryover_grid
    from rapid_mmm.results import MMMResults

    m = {"pymc": MMMResults.load(BUSINESS_C / "pymc_before")}
    out = carryover_grid(m, panel_c, "tv", dark_weeks=(2,), cooldowns=(0, 2),
                         planned_weekly_spend=grid.planned_spend(panel_c),
                         truth=grid.truth, n_sims=200)
    a, b = out["cells"]
    assert (a["measured_weeks"], b["measured_weeks"]) == (2, 4)
    from rapid_mmm import placebo
    for c in (a, b):
        m_w = c["measured_weeks"]
        # Main: every eligible start after the training share (stride 1).
        assert c["placebo_windows"] == len(placebo.candidate_starts(panel_c.n_weeks, m_w)) \
            == panel_c.n_weeks - 32 - m_w + 1
        # The honest sample size and the flag read the separate windows.
        assert c["separate_windows"] == placebo.windows_available(panel_c.n_weeks, m_w)
        assert c["likelihood_weight"] == pytest.approx(
            c["separate_windows"] / c["placebo_windows"])
        assert c["few_separate_windows"] == (c["separate_windows"] < 6)
        assert set(c["by_model"]) == {"pymc"} and c["truth"]["assurance"] is not None
        assert c["null_predictive_sd"] > 0 and c["median_fold_sd"] > 0
        s = c["separate_windows_sensitivity"]
        assert s["windows"] == c["separate_windows"]
        assert s["false_positive_rate"] is not None and s["truth"]["lift"] == c["truth"]["lift"]
        d = abs(c["null_predictive_sd"] - s["null_predictive_sd"]) / s["null_predictive_sd"]
        assert c["null_sd_relative_difference"] == pytest.approx(d, abs=1e-3)
        assert c["strategies_disagree"] == (d > 0.25)
    # A longer measured window fits fewer non-overlapping windows.
    assert b["separate_windows"] < a["separate_windows"]
    assert b["truth"]["share_captured"] > a["truth"]["share_captured"]
    assert b["by_model"]["pymc"]["adstock_share_measured"] > \
        a["by_model"]["pymc"]["adstock_share_measured"]


def test_windows_available_counts_non_overlapping_windows_after_the_training_share():
    from rapid_mmm import placebo

    for n_pre, length in [(104, 2), (104, 11), (40, 5), (20, 10), (10, 8)]:
        cands = placebo.candidate_starts(n_pre, length)
        # Brute force: greedy from the end is optimal for equal-length intervals.
        n, last = 0, n_pre
        for t in sorted(cands, reverse=True):
            if t + length <= last:
                n, last = n + 1, t
        assert placebo.windows_available(n_pre, length) == n, (n_pre, length)
    assert placebo.windows_available(104, 2) == 36  # weeks 32..103 hold 36 two-week windows
    with pytest.raises(ValueError):
        placebo.choose_folds(10, 8, n_folds=1, strategy="sequential")
    # "all" takes every eligible start, overlapping.
    assert placebo.choose_folds(104, 4, strategy="all") == list(range(32, 101))


def test_overlapping_windows_are_downweighted_to_the_separate_count():
    """k copies of n independent windows at weight 1/k give exactly the
    posterior of the n windows, so the null model sees n windows' worth of
    evidence, not n*k; unweighted, tau's interval is far too narrow."""
    from rapid_mmm import placebo

    means = [120.0, -340.0, 55.0, 410.0, -90.0, 260.0]
    sds = [150.0, 170.0, 140.0, 160.0, 155.0, 165.0]
    k = 8
    one = placebo.null_posterior(means, sds, prior_scale=500.0)
    many = placebo.null_posterior(means * k, sds * k, prior_scale=500.0, weight=1 / k)
    raw = placebo.null_posterior(means * k, sds * k, prior_scale=500.0)
    width = lambda p: p["tau"]["ci90"][1] - p["tau"]["ci90"][0]  # noqa: E731
    assert many["tau"]["mean"] == pytest.approx(one["tau"]["mean"], rel=1e-9)
    assert width(many) == pytest.approx(width(one), rel=1e-9)
    assert width(raw) < 0.6 * width(one)
    with pytest.raises(ValueError):
        placebo.null_posterior(means, sds, weight=0)


def test_reliability_weights_all_windows_by_the_separate_count():
    from rapid_mmm import placebo

    rel = placebo.reliability(lambda s, n: (float((s * 37) % 11 - 5), 3.0), 104, 4,
                              [10.0] * 200, 2.0, strategy="all", n_sims=200)
    assert rel["n_folds"] == 69 and rel["separate_windows"] == 18
    assert rel["likelihood_weight"] == pytest.approx(18 / 69)
    seq = placebo.reliability(lambda s, n: (float((s * 37) % 11 - 5), 3.0), 104, 4,
                              [10.0] * 200, 2.0, strategy="sequential", n_folds=18, n_sims=200)
    assert seq["likelihood_weight"] == 1.0 and seq["n_folds"] == 18


# ------------------------------------------- v0.10.0: 5% and every window

def test_the_default_uses_every_window_and_reports_the_effective_count(models, panel_c):
    """design_experiment's default is every overlapping window, worth the
    history's separate windows; "random" stays available (6 windows)."""
    from rapid_mmm import design as dz

    assert dz.DEFAULT_FOLD_STRATEGY == "all"
    full = design_experiment(models, panel_c, channel="tv", weeks=8, n_sims=200, suggest=False)
    fast = design_experiment(models, panel_c, channel="tv", weeks=8, n_sims=200, suggest=False,
                             fold_strategy="random")
    rf, rr = full["reliability"], fast["reliability"]
    assert rf["fold_strategy"] == "all" and rf["placebo_windows"] == rf["n_folds"] > 6
    assert rf["effective_windows"] == rf["separate_windows"] == 9
    assert rr["fold_strategy"] == "random" and rr["placebo_windows"] == 6
    assert rr["effective_windows"] == 6


def test_the_false_positive_rate_says_when_its_windows_cant_tell_5_from_10():
    """A rule of thumb: a rate resting on fewer than 20 effective windows is
    too rough to tell 5% from 10% (my example: 9 windows)."""
    from rapid_mmm import design as dz

    assert dz.MAX_FPR == 0.05 and dz.FPR_RESOLUTION_WINDOWS == 20
    nine = dz.fpr_resolution({"folds": [{}] * 65, "separate_windows": 9}, "all")
    assert nine["effective_windows"] == 9 and nine["fpr_can_tell_target"] is False
    assert nine["fpr_note"].startswith(
        "The false positive rate rests on 9 effective windows, too few to tell 5% from 10%")
    assert "one false positive" not in nine["fpr_note"]       # it's not a count
    assert dz.fpr_resolution({"folds": [{}] * 80, "separate_windows": 19}, "all")["fpr_can_tell_target"] is False
    twenty = dz.fpr_resolution({"folds": [{}] * 80, "separate_windows": 20}, "all")
    assert twenty["fpr_can_tell_target"] is True and "fpr_note" not in twenty
    # random: its windows, never more than the separate ones the history holds
    assert dz.effective_windows({"folds": [{}] * 6, "separate_windows": 9}, "random") == 6
    assert dz.effective_windows({"folds": [{}] * 6, "separate_windows": 4}, "random") == 4


def test_no_separate_window_means_zero_effective_windows_for_every_strategy():
    """With exclusions the history can hold overlapping windows but no
    separate one: then nothing claims windows it doesn't have, and nothing
    divides by zero; one window reads in the singular."""
    from rapid_mmm import design as dz

    for strategy in ("all", "random", "sequential"):
        rel = {"folds": [{}] * 6, "separate_windows": 0}
        assert dz.effective_windows(rel, strategy) == 0, strategy
        res = dz.fpr_resolution(rel, strategy)
        assert res["effective_windows"] == 0 and res["fpr_can_tell_target"] is False
        assert "rests on 0 effective windows" in res["fpr_note"]
    one = dz.fpr_resolution({"folds": [{}] * 7, "separate_windows": 1}, "all")
    assert "rests on 1 effective window, too few" in one["fpr_note"]
    assert dz._verdict({"assurance": 0.9, "false_positive_rate": 0.01}, [1.0], 1)[1].endswith(
        "1% false positive rate (from 1 effective window).")


def test_a_clear_answer_needs_a_false_positive_rate_of_at_most_5_percent():
    from rapid_mmm.design import _verdict

    oc = {"assurance": 0.9, "false_positive_rate": 0.05}
    assert _verdict(oc, [1.0])[0] == "clear answer likely"
    oc["false_positive_rate"] = 0.06
    verdict, text = _verdict(oc, [1.0], 9)
    assert verdict == "risky" and "target at most 5%" in text and "from 9 effective windows" in text


def test_recommend_reports_effective_windows_and_keeps_the_v09_option(models, panel_c):
    from rapid_mmm.recommend import recommend_next_measurement

    out = recommend_next_measurement(models, panel_c, n_sims=200, channels=["tv"])
    top = out["candidates"][0]
    assert top["effective_windows"] == 9 and top["fpr_can_tell_target"] is False
    assert "from 9 effective windows" in out["summary"]
    assert "rests on 9 effective windows, too few to tell 5% from 10%" in out["summary"]
    fast = recommend_next_measurement(models, panel_c, n_sims=200, channels=["tv"],
                                      fold_strategy="random")
    assert fast["candidates"][0]["effective_windows"] == 6


def test_server_tools_take_the_fold_strategy_and_name_the_fast_option():
    import inspect

    from rapid_mmm import server

    tools = {t.name: t for t in asyncio_run(server.mcp.list_tools())}
    for name in ("design_experiment", "recommend_next_measurement"):
        props = tools[name].input_schema["properties"]
        assert props["fold_strategy"]["default"] == "all", name
        assert '"random"' in tools[name].description and "v0.9" in tools[name].description, name
        assert "fast" not in tools[name].description, name
    for fn in (server.design_experiment, server.recommend_next_measurement):
        assert inspect.signature(fn).parameters["fold_strategy"].default == "all"


def test_server_rejects_an_unknown_fold_strategy_naming_every_valid_value():
    """A typo must not come back as a quiet "not assessed" design."""
    from rapid_mmm import placebo, server

    assert set(placebo.STRATEGIES) == {"all", "random", "sequential"}
    # v0.12: the tool raises (the client sees it as an error) instead of
    # returning {"error": ...}, which MCP delivered as a success.
    for fn in (server.design_experiment, server.recommend_next_measurement):
        with pytest.raises(ValueError) as caught:
            fn(fold_strategy="All")
        assert "unknown fold_strategy 'All'" in str(caught.value), fn.__name__
        for s in placebo.STRATEGIES:
            assert repr(s) in str(caught.value)
    with pytest.raises(ValueError, match="'all', 'random', 'sequential'"):
        placebo.choose_folds(80, 8, strategy="every")


def asyncio_run(coro):
    import asyncio

    return asyncio.run(coro)
