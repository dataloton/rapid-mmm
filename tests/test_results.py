import asyncio
import shutil
from pathlib import Path

import pytest

from rapid_mmm.results import MMMResults, quantile

DATA_DIR = Path(__file__).resolve().parent.parent / "data" / "meridian_sample"


@pytest.fixture
def results() -> MMMResults:
    return MMMResults.load(DATA_DIR)


@pytest.fixture
def point_only(tmp_path) -> MMMResults:
    """The same model without posterior draws or interactions."""
    for name in ("model_info.json", "channel_summary.csv", "response_curves.csv"):
        shutil.copy(DATA_DIR / name, tmp_path / name)
    return MMMResults.load(tmp_path)


# --------------------------------------------------------------- basics

def test_list_channels(results):
    assert results.list_channels() == ["search", "social", "tv"]


def test_channel_roi(results):
    roi = results.channel_roi("search")
    # Switch-off ROI (v0.9): own 350,000 plus the supplied tv x search synergy
    # 30,000, over spend 100,000. The own effect stays alongside, labelled.
    assert roi["roi"] == pytest.approx(3.8) and roi["roi_definition"] == "switch_off"
    assert roi["own_effect"]["roi"] == 3.5
    assert roi["own_effect"]["label"].startswith("Own effect only")
    assert roi["spend"] == 100000


def test_unknown_channel_raises(results):
    with pytest.raises(KeyError, match="Unknown channel"):
        results.channel_roi("radio")


def test_channel_contribution_one(results):
    c = results.channel_contribution("search")
    assert c["share_of_total"] == pytest.approx(350000 / 2500000)


def test_channel_contribution_all_adds_up(results):
    c = results.channel_contribution()
    total_share = (
        c["baseline_share"]
        + sum(r["share_of_total"] for r in c["channels"])
        + sum(r["share_of_total"] for r in c["interactions"])
    )
    assert total_share == pytest.approx(1.0)


def test_summary_totals(results):
    s = results.summary()
    assert s["total_spend"] == 380000
    assert s["interaction_outcome"] == 30000
    assert s["total_incremental_outcome"] == 780000


def test_current_budget_scenario_has_no_change(results):
    out = results.run_scenario({})
    assert out["total_change"] == 0
    assert out["total_change_ci"] == [0, 0]


def test_scenario_interpolates_and_saturates(point_only):
    out = point_only.run_scenario({"search": 125000, "tv": 999999})
    rows = {r["channel"]: r for r in out["channels"]}
    # Between the curve points at 100k (350k) and 150k (430k): the smooth
    # (PCHIP) curve bulges above the straight line's 390k, as a concave
    # curve should; drawn linearly it is exactly 390k.
    assert 390000 < rows["search"]["scenario_incremental_outcome"] < 430000
    linear = point_only.with_interpolation("linear").run_scenario({"search": 125000})
    lin = {r["channel"]: r for r in linear["channels"]}
    assert lin["search"]["scenario_incremental_outcome"] == pytest.approx(390000)
    # Beyond the last curve point the curve is held flat, with a warning.
    assert rows["tv"]["scenario_incremental_outcome"] == 315000
    assert "warning" in rows["tv"]
    # Social was not in the budget, so it keeps current spend.
    assert rows["social"]["change"] == 0


def test_negative_spend_rejected(results):
    with pytest.raises(ValueError):
        results.run_scenario({"search": -1})


# ----------------------------------------------------------- uncertainty

def test_quantile():
    assert quantile([1, 2, 3, 4, 5], 0.5) == 3
    assert quantile([0, 10], 0.25) == 2.5


def test_draws_loaded(results):
    assert results.n_draws == 200
    assert results.ci_level == 0.9


def test_roi_has_credible_interval(results):
    roi = results.channel_roi("tv")
    lo, hi = roi["roi_ci"]
    assert lo < roi["roi"] < hi
    assert 0 <= roi["probability_roi_above_1"] <= 1
    assert roi["mroi_ci"][0] < roi["mroi_ci"][1]


def test_tv_is_less_certain_than_search(results):
    def width(ch):
        r = results.channel_roi(ch)
        lo, hi = r["roi_ci"]
        return (hi - lo) / r["roi"]
    assert width("tv") > width("search")


def test_scenario_has_interval_and_probability(results):
    out = results.run_scenario({"search": 150000})
    lo, hi = out["total_change_ci"]
    assert lo < out["total_change"] < hi
    assert out["probability_change_positive"] == 1.0


def test_point_only_has_no_intervals(point_only):
    assert point_only.n_draws == 0
    assert "roi_ci" not in point_only.channel_roi("tv")
    out = point_only.run_scenario({"search": 150000})
    assert "total_change_ci" not in out
    assert out["uncertainty"].startswith("point estimates only")


# ---------------------------------------------------------- interactions

def test_interaction_at_current_spend_equals_lift(results):
    out = results.run_scenario({})
    assert out["interactions"][0]["current_outcome"] == pytest.approx(30000)


def test_interaction_vanishes_when_a_channel_is_off(results):
    out = results.run_scenario({"tv": 0})
    assert out["interactions"][0]["scenario_outcome"] == 0
    # Turning TV off loses TV's own revenue and the TV x search synergy.
    assert out["total_change"] == pytest.approx(-240000 - 30000)


def test_interaction_scales_with_response(results):
    out = results.run_scenario({"search": 150000})
    # Search response goes 350k -> 430k, so the synergy scales by 430/350.
    assert out["interactions"][0]["scenario_outcome"] == pytest.approx(
        30000 * 430000 / 350000)


def test_unknown_interaction_channel_rejected(tmp_path):
    for f in DATA_DIR.iterdir():
        shutil.copy(f, tmp_path / f.name)
    (tmp_path / "interactions.csv").write_text(
        "channel_a,channel_b,lift\ntv,radio,1000\n", encoding="utf-8")
    with pytest.raises(ValueError, match="radio"):
        MMMResults.load(tmp_path)


# -------------------------------------------------------------- optimiser

def test_optimizer_beats_current_at_same_budget(results):
    out = results.optimize_budget()
    assert out["total_scenario_spend"] == pytest.approx(380000, abs=1)
    assert out["total_change"] > 0
    assert out["optimizer"]["unallocated"] == 0


def test_optimizer_is_at_least_as_good_as_simple_moves(point_only):
    # The moves below go past +/-30%, so the comparison is with no limit.
    best = point_only.optimize_budget(max_change_pct="none")["total_scenario_incremental_outcome"]
    for budget in ({"tv": 150000, "search": 150000},
                   {"tv": 150000, "social": 130000},
                   {"tv": 100000, "search": 150000, "social": 130000}):
        alt = point_only.run_scenario(budget)["total_scenario_incremental_outcome"]
        assert best >= alt - 1


def test_optimizer_respects_change_limit(results):
    out = results.optimize_budget(max_change_pct=0.3)
    for r in out["channels"]:
        assert 0.7 * r["current_spend"] - 1 <= r["scenario_spend"] <= 1.3 * r["current_spend"] + 1


def test_optimizer_respects_min_and_max(results):
    out = results.optimize_budget(min_spend={"tv": 180000}, max_spend={"search": 120000})
    rows = {r["channel"]: r for r in out["channels"]}
    assert rows["tv"]["scenario_spend"] >= 180000 - 1
    assert rows["search"]["scenario_spend"] <= 120000 + 1


def test_optimizer_never_passes_curve_end(results):
    out = results.optimize_budget(total_budget=2_000_000)
    rows = {r["channel"]: r for r in out["channels"]}
    assert rows["search"]["scenario_spend"] <= 200000
    assert out["optimizer"]["unallocated"] > 0
    assert "warning" in out["optimizer"]


def test_optimizer_infeasible_constraints(results):
    with pytest.raises(ValueError, match="exceeds total_budget"):
        results.optimize_budget(total_budget=100000, min_spend={"tv": 150000})


# ------------------------------------------------------------------ server

def test_server_tools_registered(monkeypatch):
    from rapid_mmm import server
    # The figures below are sample A's (v0.12: no longer the default sample).
    monkeypatch.setenv("MMM_DATA_DIR", str(DATA_DIR.parent))
    monkeypatch.delenv("MMM_MODELS", raising=False)
    server.get_models.cache_clear()

    names = {t.name for t in asyncio.run(server.mcp.list_tools())}
    assert names == {
        "list_channels",
        "get_creative_effectiveness",
        "get_model_summary",
        "get_channel_roi",
        "get_mta_crosscheck",
        "get_channel_contribution",
        "run_budget_scenario",
        "optimize_budget",
        "get_model_health",
        "list_models",
        "compare_models",
        "list_experiments",
        "get_experiment",
        "get_run_history",
        "design_experiment",
        "recommend_next_measurement",
        "analyze_experiment",
        "diagnose_data",
        "readiness_questionnaire",
        "grade_models",
    }
    assert server.get_channel_roi("search")["roi"] == pytest.approx(3.8)  # switch-off ROI since v0.9: own 3.5 + supplied tv x search synergy 30,000 / 100,000
    assert server.optimize_budget(max_change_pct=0.3)["total_change"] > 0
