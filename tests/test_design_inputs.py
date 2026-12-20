"""What a test design says about its inputs: which models it counts, the
spend level it reads the curves at, other tests in its placebo weeks,
carryover it doesn't model, and checks that weren't run (v0.12 audit)."""

from __future__ import annotations

import dataclasses
import shutil
from pathlib import Path

import pytest

from rapid_mmm.design import design_experiment
from rapid_mmm.errors import UserFacingError
from rapid_mmm.geo_data import load_workspace_panel
from rapid_mmm.models import ModelSet, read_models_json
from rapid_mmm.recommend import recommend_next_measurement
from rapid_mmm.results import MMMResults

DATA = Path(__file__).resolve().parent.parent / "data"
QUICK = dict(n_sims=200, suggest=False)


@pytest.fixture(scope="module")
def models():
    found = dict(ModelSet.load(read_models_json(DATA / "models.json")).models)
    return {**found, "hb": MMMResults.load(DATA / "hb" / "hb_sample")}


@pytest.fixture(scope="module")
def panel():
    return load_workspace_panel(DATA / "business_c")


@pytest.fixture(scope="module")
def drawless(tmp_path_factory):
    """Meridian's sample export without its draws."""
    out = tmp_path_factory.mktemp("drawless") / "m"
    shutil.copytree(DATA / "meridian_sample", out, ignore=shutil.ignore_patterns("*draws*"))
    r = MMMResults.load(out)
    assert r.n_draws == 0
    return r


def failing(r):
    """The same model with an R-hat no check lets through."""
    bad = dataclasses.replace(r, health={"status": "FAIL", "mcmc": True, "max_r_hat": 1.8,
                                         "divergences": 0, "draws": 4000, "min_ess_bulk": 900})
    assert bad.model_health()["verdict"] == "Not reliable"
    return bad


# ------------------------------------------------- 18: health

@pytest.mark.parametrize("kind", ["failing", "unknown"])
def test_a_model_that_cant_be_relied_on_isnt_counted(models, panel, kind):
    bad = (failing(models["pymc"]) if kind == "failing"
           else dataclasses.replace(models["pymc"], health={}))
    two = {"meridian": models["meridian"], "pymc": bad}
    d = design_experiment(two, panel, channel="tv", weeks=8, **QUICK)
    alone = design_experiment({"meridian": models["meridian"]}, panel, channel="tv", weeks=8, **QUICK)
    assert set(d["expected_effect"]["by_model"]) == {"meridian"}
    assert d["expected_effect"]["pooled"] == alone["expected_effect"]["pooled"]
    assert set(d["models_left_out"]) == {"pymc"}
    assert any("pymc is left out" in w for w in d["warnings"])
    assert "pymc is left out" in d["summary"]


def test_when_no_model_can_be_relied_on_the_design_says_so(models, panel):
    d = design_experiment({"pymc": failing(models["pymc"])}, panel, channel="tv", weeks=8, **QUICK)
    assert set(d["expected_effect"]["by_model"]) == {"pymc"} and d["models_left_out"] == {}
    assert any("No model here passes its health check" in w for w in d["warnings"])
    assert "No model here passes its health check" in d["summary"]


def test_the_ranking_leaves_the_same_models_out(models, panel):
    two = {"meridian": models["meridian"], "hb": models["hb"], "pymc": failing(models["pymc"])}
    kw = dict(channels=["tv"], include_factorial=False, n_sims=200)
    got = recommend_next_measurement(two, panel, **kw)
    want = recommend_next_measurement({k: two[k] for k in ("meridian", "hb")}, panel, **kw)
    assert set(got["candidates"][0]["model_roi"]) == {"meridian", "hb"}
    assert got["candidates"][0]["reduction"] == want["candidates"][0]["reduction"]
    assert set(got["models_left_out"]) == {"pymc"} and "pymc is left out" in got["summary"]


# ------------------------------------------------- 22: no draws

def test_a_model_without_draws_isnt_counted_as_certain(models, panel, drawless):
    two = {"hb": models["hb"], "points": drawless}
    d = design_experiment(two, panel, channel="tv", weeks=8, **QUICK)
    assert set(d["expected_effect"]["by_model"]) == {"hb"}
    assert "no draws" in d["models_left_out"]["points"]


def test_a_design_from_point_estimates_alone_shows_no_range(panel, drawless):
    d = design_experiment({"points": drawless}, panel, channel="tv", weeks=8, **QUICK)
    row = d["expected_effect"]["by_model"]["points"]
    assert row["ci90"] is None and row["point_estimate_only"] is True
    assert d["expected_effect"]["pooled"]["ci90"] is None
    assert "90% range" not in d["summary"]
    assert any("has draws" in w and "too high" in w for w in d["warnings"])


def test_point_estimates_alone_cant_be_ranked(panel, drawless):
    with pytest.raises(UserFacingError) as e:
        recommend_next_measurement({"points": drawless}, panel, channels=["tv"])
    assert "draws" in e.value.what and e.value.next_step


# ------------------------------------------------- 19: other tests

def other(panel, geo, first, last, **kw):
    weeks = last - first + 1
    return {"id": "earlier", "design_type": "go_dark", "channel": "tv",
            "start_date": panel.dates[first], "end_date": panel.dates[last], "weeks": weeks,
            "geos": {"treatment": [geo], "control": []}, **kw}


def test_placebo_windows_avoid_weeks_another_test_ran_in(models, panel):
    m = {"meridian": models["meridian"]}
    geo = panel.geos[0]
    free = design_experiment(m, panel, channel="tv", weeks=8, **QUICK)
    d = design_experiment(m, panel, channel="tv", weeks=8, other_tests=[other(panel, geo, 60, 67)], **QUICK)
    starts = {f["start"] for f in d["reliability"]["folds"]}
    assert {f["start"] for f in free["reliability"]["folds"]} - starts == set(range(53, 68))
    assert d["other_tests"]["checked"] and d["other_tests"]["in_placebo_weeks"] == ["earlier"]
    assert any("earlier" in w and "left out" in w for w in d["warnings"])


def test_a_tests_cooldown_counts_as_its_weeks(models, panel):
    rec = other(panel, panel.geos[0], 60, 63, measured_weeks=8)
    d = design_experiment({"meridian": models["meridian"]}, panel, channel="tv", weeks=8,
                          other_tests=[rec], **QUICK)
    assert not {f["start"] for f in d["reliability"]["folds"]} & set(range(53, 68))


def test_a_test_in_geos_outside_the_design_changes_nothing(models, panel):
    m = {"meridian": models["meridian"]}
    kw = dict(channel="tv", weeks=8, geos=panel.geos[1:], **QUICK)
    d = design_experiment(m, panel, other_tests=[other(panel, panel.geos[0], 60, 67)], **kw)
    assert d["reliability"]["folds"] == design_experiment(m, panel, **kw)["reliability"]["folds"]
    assert d["other_tests"]["in_placebo_weeks"] == []


def test_a_test_in_the_matching_weeks_is_named(models, panel):
    n = panel.n_weeks
    d = design_experiment({"meridian": models["meridian"]}, panel, channel="tv", weeks=8,
                          other_tests=[other(panel, panel.geos[0], n - 6, n - 1)], **QUICK)
    assert any("earlier" in w and "matching" in w for w in d["warnings"])


def test_the_design_claims_no_other_test_only_when_it_looked(models, panel):
    m = {"meridian": models["meridian"]}
    blind = design_experiment(m, panel, channel="tv", weeks=8, **QUICK)
    assert blind["other_tests"]["checked"] is False
    assert "no test running" not in blind["reliability"]["caveat"]
    assert "not checked against other tests" in blind["reliability"]["caveat"]
    looked = design_experiment(m, panel, channel="tv", weeks=8, other_tests=[], **QUICK)
    assert "no registered test running" in looked["reliability"]["caveat"]


# ------------------------------------------------- 20: extrapolation

def test_a_raise_beyond_the_spend_seen_is_flagged_without_a_plan(models, panel):
    m = {"meridian": models["meridian"]}
    d = design_experiment(m, panel, design="scale_up", channel="search", spend_change_pct=3.0,
                          weeks=8, **QUICK)
    f = d["spend"]["extrapolation_after_change"]["meridian"]
    rng = models["meridian"].spend_range.get("search")
    if rng:
        assert f["implied_mean_weekly_spend"] == pytest.approx(4 * rng["mean_on_week"], rel=1e-6)
    assert f["direction"] == "above"
    assert any("+300%" in w and "search" in w and "curve's shape" in w for w in d["warnings"])
    small = design_experiment(m, panel, design="scale_up", channel="search", spend_change_pct=0.05,
                              weeks=8, **QUICK)
    assert small["spend"]["extrapolation_after_change"] == {}


def test_the_change_is_counted_on_top_of_a_planned_level(models, panel):
    m = {"meridian": models["meridian"]}
    on = panel.on_air_weeks("search")
    plan = {g: sum(panel.spend["search"][g][t] for t in on) / len(on) for g in panel.geos}
    d = design_experiment(m, panel, design="scale_up", channel="search", spend_change_pct=3.0, weeks=8,
                          planned_weekly_spend=plan, **QUICK)
    assert d["spend"]["extrapolation"] == {}                       # today's level is inside
    assert d["spend"]["extrapolation_after_change"]["meridian"]["direction"] == "above"


# ------------------------------------------------- 21: carryover

def test_a_factorial_says_carryover_isnt_modelled(models, panel):
    d = design_experiment({"hb": models["hb"]}, panel, design="factorial", channels=["tv", "search"], weeks=8, **QUICK)
    assert any("arryover" in w and "overstates" in w for w in d["warnings"])


def test_a_creative_swap_says_carryover_isnt_modelled(models, panel):
    names = [c["creative"] for c in models["hb"].creatives if c["channel"] == "tv"][:2]
    d = design_experiment({"hb": models["hb"]}, panel, design="creative_swap", channel="tv", weeks=8,
                          creatives={"treatment": names[0], "control": names[1]}, **QUICK)
    assert any("arryover" in w and "overstates" in w for w in d["warnings"])


# ------------------------------------------------- 25: the anomaly check

def test_the_ranking_says_anomalies_weren_t_checked():
    from rapid_mmm import server
    out = server.recommend_next_measurement(channels=["tv"], fold_strategy="random")
    assert any("Anomaly check not run" in n for n in out["notes"])


# ------------------------------------------------- from the review of these changes

def test_the_tools_give_the_designs_the_registry(panel, tmp_path, monkeypatch):
    """19 through the server: both tools pass the registered tests on, and
    a test being redesigned isn't its own earlier test."""
    from rapid_mmm import models as models_mod, registry, server
    # The panel is business C's, so the server reads business C too, not the
    # default sample: this tests the registry hand-over, not the sample.
    monkeypatch.setenv("MMM_DATA_DIR", str(models_mod.BUSINESS_C_DIR))
    geo = panel.geos[0]
    rec = other(panel, geo, 60, 67, source="planned",
                spend={"x": {geo: 100.0}, "delta_x": {geo: -100.0}})
    rec["geos"]["control"] = [panel.geos[1]]
    registry.register(tmp_path, rec)
    monkeypatch.setenv("MMM_EXPERIMENTS", str(tmp_path))
    d = server.design_experiment(channel="tv", fold_strategy="random")
    assert d["other_tests"]["in_placebo_weeks"] == ["earlier"]
    out = server.recommend_next_measurement(channels=["tv"], fold_strategy="random")
    assert out["candidates"] and all(c["other_tests"]["in_placebo_weeks"] == ["earlier"]
                                     for c in out["candidates"])
    again = server.design_experiment(channel="tv", fold_strategy="random", register_as="earlier")
    assert again["other_tests"]["in_placebo_weeks"] == []


def test_windows_compared_with_a_tests_weeks_are_counted_and_said(models, panel):
    """A window just after a test doesn't overlap it, but its 26 weeks before do."""
    m = {"meridian": models["meridian"]}
    d = design_experiment(m, panel, channel="tv", weeks=8, other_tests=[other(panel, panel.geos[0], 60, 67)], **QUICK)
    last = panel.n_weeks - 8
    n = len(range(68, min(67 + 26, last) + 1))
    assert d["other_tests"]["windows_compared_with_test_weeks"] == n > 0
    assert any(f"{n} of the windows kept" in w for w in d["warnings"])


def test_one_model_left_cant_be_ranked_by_disagreement(models, panel):
    two = {"meridian": models["meridian"], "pymc": failing(models["pymc"])}
    with pytest.raises(UserFacingError) as e:
        recommend_next_measurement(two, panel, channels=["tv"], weeks=8, n_sims=200)
    assert "pymc is left out" in e.value.why and "uncertainty" in e.value.next_step
    out = recommend_next_measurement(two, panel, channels=["tv"], weeks=8, n_sims=200, objective="uncertainty")
    assert out["candidates"]
    # Meridian gives its synergy as one number: named, never ranked as certain.
    assert not any(c["design_type"] == "factorial" for c in out["candidates"])
    assert any("without draws" in n for n in out["notes"]) and any("not ranked" in n for n in out["notes"])


def test_a_creative_swap_names_the_model_left_out(models, panel):
    names = [c["creative"] for c in models["hb"].creatives if c["channel"] == "tv"][:2]
    with pytest.raises(UserFacingError) as e:
        design_experiment({"meridian": models["meridian"], "hb": failing(models["hb"])}, panel,
                          design="creative_swap", channel="tv", weeks=8,
                          creatives={"treatment": names[0], "control": names[1]}, **QUICK)
    assert "hb is left out" in e.value.why and "health" in e.value.why


def test_a_synergy_without_draws_shows_no_range(models, panel):
    m = {"meridian": models["meridian"]}
    d = design_experiment(m, panel, design="factorial", channels=["tv", "search"], weeks=8, **QUICK)
    e = d["expected_effect"]
    assert e["by_model"]["meridian"]["ci90"] is None and e["pooled"]["ci90"] is None
    assert any("counts as certain" in w for w in d["warnings"]) and "90% range" not in d["summary"]
