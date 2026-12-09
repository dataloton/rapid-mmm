"""Experiment design, the placebo-in-time check, analysis and recommendations."""

from __future__ import annotations

import json
import math
import os
import random
import subprocess
import sys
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
    return {"method": method, "estimate": est, "se": (hi - lo) / 3.29, "ci": [lo, hi],
            "ci_level": 0.9, "weeks": 8, "measures": "lift"}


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
    assert plan["start_date"] == "2026-06-29" and plan["end_date"] == "2026-08-17"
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
