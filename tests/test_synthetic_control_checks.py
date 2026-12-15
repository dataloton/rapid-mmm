"""CausalPy's synthetic control is checked before its result counts: the
sampler on the shared convergence standard, and whether its weights follow
the treated geos before the test (v0.12 audit). And the analysis command
keeps the placebo readout clear of other tests' weeks, as the tool does."""

from __future__ import annotations

import json

import pytest

from rapid_mmm import analysis, registry
from rapid_mmm.methods import causalpy_sc
from test_placebo_checks import workspace

GOOD = {"mcmc": True, "max_r_hat": 1.002, "max_r_hat_parameter": "beta", "divergences": 0,
        "draws": 4000, "min_ess_bulk": 900.0, "min_ess_parameter": "beta"}


def cp(**over):
    return {"method": "causalpy", "estimate": -95000.0, "se": 18000.0, "ci": [-125000.0, -65000.0],
            "ci_level": 0.9, "weeks": 8, "measures": "lift", "sampler": dict(GOOD),
            "pre_fit_r2": {"treated": 0.7}, **over}


def freq():
    return {"method": "pyfixest", "estimate": -96000.0, "se": 16000.0, "ci": [-122000.0, -70000.0],
            "ci_level": 0.9, "weeks": 8, "measures": "lift"}


def bad(**over):
    return cp(sampler={**GOOD, **over})


PROBLEMS = {
    "R-hat": (bad(max_r_hat=1.2), "R-hat"),
    "divergences": (bad(divergences=200), "diverge"),
    "ESS": (bad(min_ess_bulk=40.0), "ESS is 40"),
    "not recorded": ({k: v for k, v in cp().items() if k != "sampler"}, "recorded"),
    "pre-period": (cp(pre_fit_r2={"treated": -0.1}), "before the test"),
    "one unit": (cp(pre_fit_r2={"ab": 0.5, "a": 0.0, "b": 0.9}), "before the test"),
    "no pre-period figure": (cp(pre_fit_r2=None), "before the test"),
}


def test_a_sound_fit_has_no_problems():
    assert causalpy_sc.check_problems(cp()) == []


@pytest.mark.parametrize("case", PROBLEMS)
def test_each_problem_is_found(case):
    res, words = PROBLEMS[case]
    (p,) = causalpy_sc.check_problems(res)
    assert words in p


def two_geos(tmp_path, monkeypatch):
    """The test workspace with two treated geos, so PyFixest is the other method."""
    folder = workspace(tmp_path, monkeypatch)
    rec = registry.get(folder, "c-tv-test")
    registry.register(folder, {**{k: v for k, v in rec.items() if k != "revision"}, "id": "c-tv-two",
                               "geos": {"treatment": ["g01", "g02"], "control": ["g05", "g06", "g07"]},
                               "spend": {"x": {"g01": 1000.0, "g02": 500.0},
                                         "delta_x": {"g01": -1000.0, "g02": -500.0}}})
    return folder


def run(monkeypatch, causal):
    monkeypatch.setattr(analysis, "run_method",
                        lambda m, spec, env=None: causal if m == "causalpy" else freq())


@pytest.mark.parametrize("case", PROBLEMS)
def test_a_fit_that_fails_its_checks_isnt_registered(monkeypatch, tmp_path, case):
    from rapid_mmm import server
    folder = two_geos(tmp_path, monkeypatch)
    run(monkeypatch, PROBLEMS[case][0])
    out = server.analyze_experiment("c-tv-two")
    assert out["registered"] is None and registry.get(folder, "c-tv-two")["revision"] == 1
    assert "causalpy" in out["calibration"] and PROBLEMS[case][1] in out["calibration"]
    assert PROBLEMS[case][1] in out["summary"]


def test_a_sound_fit_is_registered(monkeypatch, tmp_path):
    from rapid_mmm import server
    two_geos(tmp_path, monkeypatch)
    run(monkeypatch, cp())
    assert server.analyze_experiment("c-tv-two")["registered"]["revision"] == 2


def test_a_fit_that_needs_care_is_registered_and_said(monkeypatch, tmp_path):
    from rapid_mmm import server
    two_geos(tmp_path, monkeypatch)
    run(monkeypatch, bad(divergences=3))
    out = server.analyze_experiment("c-tv-two")
    assert out["registered"]["revision"] == 2
    assert "needs care" in out["summary"] and "3 " in out["summary"]


def record(**analysed):
    from test_registry import go_dark
    return dict(go_dark(), revision=1,
                analysis={"verdict": "agree", "methods": {"pyfixest": freq(), "causalpy": analysed}})


def test_a_stored_result_that_fails_isnt_calibrated_on():
    found, notes = registry.matching([record(**bad(max_r_hat=1.2))], ["tv"])
    assert found == [] and "R-hat" in notes[0] and "causalpy" in notes[0]


def test_a_result_stored_before_the_checks_existed_is_used_and_said():
    old = {k: v for k, v in cp().items() if k not in ("sampler", "pre_fit_r2")}
    found, notes = registry.matching([record(**old)], ["tv"])
    assert len(found) == 1 and any("before" in n and "causalpy" in n for n in notes)


def test_the_real_synthetic_control_records_its_checks(tmp_path):
    """Where CausalPy is installed. Its own score is a Bayesian R², which is
    never below zero, so the pre-period check has its own figure."""
    pytest.importorskip("causalpy")
    from test_placebo_checks import panel
    path, dates = panel(tmp_path, weeks=60)
    spec = {"csv": str(path), "date_column": "date", "geo_column": "geo", "outcome_column": "revenue",
            "start_date": dates[50], "end_date": dates[57], "pre_weeks": 26, "seed": 0,
            "groups": {"treatment": ["g1"], "control": ["g2", "g3", "g4"]},
            "sampling": {"chains": 2, "draws": 300, "tune": 300, "cores": 1}}
    out = causalpy_sc.analyse(spec)
    assert out["sampler"]["draws"] == 600 and out["sampler"]["max_r_hat"] >= 0.99
    assert out["sampler"]["divergences"] >= 0 and out["sampler"]["min_ess_bulk"] > 0
    assert 0 < out["pre_fit_r2"]["treated"] < 1


@pytest.mark.parametrize("how", ["tool", "command"])
def test_other_tests_weeks_reach_the_placebo_readout(monkeypatch, tmp_path, how):
    from rapid_mmm import server
    folder = workspace(tmp_path, monkeypatch)
    from test_registry import go_dark
    rec = registry.get(folder, "c-tv-test")
    registry.register(folder, go_dark(id="earlier", geos=rec["geos"], spend=rec["spend"],
                                      start_date="2026-03-02", end_date="2026-04-20"))
    seen = {}

    def fake(method, spec, env=None):
        seen[method] = spec["exclude_dates"]
        return cp()
    monkeypatch.setattr(analysis, "run_method", fake)
    if how == "tool":
        server.analyze_experiment("c-tv-test", register=False)
    else:
        design = tmp_path / "design.json"
        design.write_text(json.dumps(rec), encoding="utf-8")
        assert analysis.main(["--design", str(design), "--start", "2026-07-06", "--end", "2026-08-24",
                              "--workspace", str(tmp_path)]) == 0
    assert seen["causalpy"] == [["2026-03-02", "2026-04-20"]]
