"""optimize_budget's default change limit (0.12.1 item 1b; decision
2026-12-20): with no max_change_pct, each channel stays within +/-30% of
today's spend, as Meridian's fixed-budget optimisation does by default.

Before 0.12.1 there was no default: on business F, hb's plan cut social by
96% and PyMC-Marketing's by 58%.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from rapid_mmm.results import MMMResults

F = Path(__file__).resolve().parent.parent / "data" / "business_f"
SENTENCE = "Each channel's spend stays within 30% of its current share of the budget (max_change_pct to change it)."


@pytest.fixture(scope="module", params=["hb_fit", "pymc_fit"])
def model(request) -> MMMResults:
    return MMMResults.load(F / request.param)


def moves(plan: dict) -> dict[str, float]:
    return {r["channel"]: r["scenario_spend"] / r["current_spend"] - 1 for r in plan["channels"]}


def test_with_no_limit_given_every_channel_stays_within_30_percent(model):
    plan = model.optimize_budget()
    assert all(abs(m) <= 0.3 + 1e-6 for m in moves(plan).values()), moves(plan)
    lim = plan["optimizer"]["max_change"]
    assert lim["share"] == 0.3 and lim["default"] is True
    assert plan["optimizer"]["limit_note"].startswith(SENTENCE)


def test_the_answer_names_the_channels_held_at_the_limit(model):
    plan = model.optimize_budget()
    at = plan["optimizer"]["max_change"]["at_limit"]
    held = {c for c, m in moves(plan).items() if abs(abs(m) - 0.3) < 1e-4}
    assert set(at) == held and held                  # F's models want to go further on some channel
    for c, side in at.items():
        assert side == ("cut" if moves(plan)[c] < 0 else "raise")
        assert c in plan["optimizer"]["limit_note"]


def test_an_explicit_limit_wins_and_none_turns_it_off(model):
    tight = model.optimize_budget(max_change_pct=10)
    assert all(abs(m) <= 0.1 + 1e-6 for m in moves(tight).values())
    assert tight["optimizer"]["max_change"]["default"] is False
    free = model.optimize_budget(max_change_pct="none")
    assert free["optimizer"]["max_change"]["share"] is None
    assert max(abs(m) for m in moves(free).values()) > 0.3     # F's models move a channel further unlimited
    assert free["optimizer"]["limit_note"].startswith("No limit on how far a channel moves")


@pytest.mark.parametrize("scale", [0.5, 1.5])
def test_another_budget_is_reached_with_the_limit_around_each_channels_share_of_it(model, scale):
    """Meridian's rule: the ceiling is 1.3 x the requested budget x the
    channel's share of today's spend, so any budget is reachable and the
    limit sets how far the mix shifts. The floor is 0.7 x the smaller of that
    share and today's spend (the one departure from Meridian)."""
    today = sum(r["current_spend"] for r in model.optimize_budget()["channels"])
    total = scale * today
    plan = model.optimize_budget(total_budget=total)
    opt = plan["optimizer"]
    assert opt["budget_reachable"] is True and "can't be reached" not in opt.get("warning", "")
    assert opt["allocated"] + opt["unallocated"] == pytest.approx(total, abs=0.05)
    for r in plan["channels"]:
        ref = total * r["current_spend"] / today
        assert 0.7 * min(ref, r["current_spend"]) - 0.01 <= r["scenario_spend"] <= 1.3 * ref + 0.01, r
    assert opt["limit_note"].startswith(SENTENCE)               # the same sentence at any budget


def test_an_explicit_limit_the_other_bounds_stop_from_reaching_the_budget_says_so(model):
    """With TV held at 0, the others' +30% ceilings can't take the budget:
    the closest plan, and a warning naming max_change_pct."""
    plan = model.optimize_budget(max_change_pct=30, max_spend={"tv": 0})
    opt = plan["optimizer"]
    assert opt["budget_reachable"] is False and opt["unallocated"] > 0
    assert "can't be reached" in opt["warning"] and "max_change_pct 30" in opt["warning"]
    # The same bounds with the default limit: no limit warning (only an explicit limit gets one).
    default = model.optimize_budget(max_spend={"tv": 0})["optimizer"]
    assert default["budget_reachable"] is True and "can't be reached" not in default.get("warning", "")


def test_a_reachable_budget_says_nothing_about_it(model):
    assert model.optimize_budget()["optimizer"]["budget_reachable"] is True
