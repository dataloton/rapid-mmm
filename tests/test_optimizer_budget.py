"""The optimiser never spends more than the budget it was given (v0.12 audit, 1).

The draw-based search (objective "p10", or min_prob_gain) also starts from
current spend. With a budget below current spend that start was over budget,
the pairwise moves kept its size, and the plan came back overspent with
`unallocated` 0 and no warning: asked for 914,648, allocated 1,143,310.
"""

from __future__ import annotations

from dataclasses import replace

import pytest

from rapid_mmm.models import DEFAULT_DATA_DIR, ModelSet

MODELS = ("meridian", "pymc", "robyn", "hb")


@pytest.fixture(scope="module")
def sample():
    return ModelSet.from_env({"MMM_DATA_DIR": str(DEFAULT_DATA_DIR)})


def current(r):
    return sum(c.spend for c in r.channels.values())


@pytest.mark.parametrize("how", [{"objective": "p10"}, {"min_prob_gain": 0.5}, {}],
                         ids=["p10", "floor", "mean"])
@pytest.mark.parametrize("share", [0.8, 0.6])
@pytest.mark.parametrize("name", MODELS)
def test_a_smaller_budget_is_kept_to(sample, name, share, how):
    r = sample.get(name)
    total = share * current(r)
    o = r.optimize_budget(total_budget=total, **how)["optimizer"]
    assert o["allocated"] <= total + 0.05            # each channel is rounded to a cent
    assert o["allocated"] + o["unallocated"] == pytest.approx(total, abs=0.05)


def test_a_floor_no_smaller_budget_can_meet_says_so(sample):
    """Before, overspending 'met' the floor, so the warning never came."""
    r = sample.get("pymc")
    o = r.optimize_budget(total_budget=0.6 * current(r), min_prob_gain=0.5)["optimizer"]
    assert o["scores"]["share_with_gain"] < 0.5 and "No plan found" in o["warning"]


@pytest.mark.parametrize("share", [0.8, 0.7])
@pytest.mark.parametrize("name", MODELS)
def test_a_smaller_plan_is_no_worse_than_todays_split_scaled_down(sample, name, share):
    """Robyn's S-curves: at 0.8 of the budget the default plan put all of it
    on social, for 240,289; today's split scaled down makes 504,248."""
    r = sample.get(name)
    scaled = {n: share * s for n, s in r._current_spend().items()}
    o = r.optimize_budget(total_budget=share * current(r), objective="p10")["optimizer"]
    assert o["scores"]["p10_total_outcome"] >= r._plan_scores(scaled)["p10_total_outcome"] - 1.0
    o = r.optimize_budget(total_budget=share * current(r))["optimizer"]
    assert o["scores"]["mean_gain"] >= r._plan_scores(scaled)["mean_gain"] - 1.0


def test_rounding_up_to_the_cent_never_passes_the_budget(sample):
    """Each channel rounded to the cent, this plan came to a cent over."""
    r = sample.get("meridian")
    total = 900_007.77
    out = r.optimize_budget(total_budget=total)
    assert sum(c["scenario_spend"] for c in out["channels"]) <= total + 1e-6


@pytest.mark.parametrize("total", [0.806, 0.914, 1.2345678])
def test_spend_in_millions_is_never_rounded_over_the_budget(sample, total):
    """A cent of a million is 10,000: 0.806 was allocated as 0.81."""
    r = sample.get("meridian")
    small = replace(r, channels={n: replace(
        c, spend=c.spend / 1e6, response_curve=tuple((s / 1e6, v) for s, v in c.response_curve),
        draws=tuple(tuple((s / 1e6, v) for s, v in d) for d in c.draws)) for n, c in r.channels.items()})
    o = small.optimize_budget(total_budget=total)["optimizer"]
    assert o["allocated"] <= total + 1e-9
    assert o["allocated"] + o["unallocated"] == pytest.approx(total, abs=1e-6)
    # The unit doesn't change the plan: the step was the whole budget here.
    full = r.optimize_budget(total_budget=total * 1e6)["optimizer"]
    assert o["objective_value"] == pytest.approx(full["objective_value"], rel=1e-6)


@pytest.mark.parametrize("total", [float("nan"), float("inf")])
def test_a_budget_that_isnt_an_amount_is_refused(sample, total):
    with pytest.raises(ValueError, match="total_budget must be an amount"):
        sample.get("hb").optimize_budget(total_budget=total, objective="p10")


@pytest.mark.parametrize("name", MODELS)
def test_the_floor_is_judged_after_the_extra_spend(sample, name):
    """min_prob_gain used to count the outcome alone: PyMC-Marketing's plan
    for half as much again passed an 80% floor and lost money in most draws."""
    r = sample.get(name)
    out = r.optimize_budget(total_budget=1.5 * current(r), min_prob_gain=0.8)
    o = out["optimizer"]
    # hb spends none of the extra, and then the two shares are the same.
    share = o["scores"].get("share_with_net_gain", o["scores"]["share_with_gain"])
    assert share >= 0.8 or "No plan found" in o["warning"]
    assert out["total_scenario_spend"] >= current(r) - 0.05       # only extra money is left unspent


def test_extra_money_left_unspent_for_the_floor_is_explained(sample):
    r = sample.get("pymc")
    total = 1.5 * current(r)
    o = r.optimize_budget(total_budget=total, min_prob_gain=0.8)["optimizer"]
    assert o["scores"]["share_with_net_gain"] >= 0.8
    assert o["unallocated"] > 0 and o["allocated"] + o["unallocated"] == pytest.approx(total, abs=0.05)
    assert "left unspent" in o["warning"] and "upper bound" not in o["warning"]
    # Spending it all misses the floor, which is why it isn't spent.
    free = r.optimize_budget(total_budget=total)["optimizer"]
    assert free["unallocated"] < 0.05 and free["scores"]["share_with_net_gain"] < 0.8


def test_a_plan_near_the_floor_is_warned_about(sample):
    r = sample.get("pymc")
    o = r.optimize_budget(total_budget=1.5 * current(r), min_prob_gain=0.8)["optimizer"]
    assert o["scores"]["share_with_net_gain"] < 0.85
    assert "Once the change in spend is counted" in o["net_warning"] and "80%" in o["net_warning"]
    same = r.optimize_budget(min_prob_gain=0.8)["optimizer"]
    assert "net_warning" not in same and "share_with_net_gain" not in same["scores"]


@pytest.mark.parametrize("name", MODELS)
def test_money_the_limits_leave_over_isnt_blamed_on_the_floor(sample, name):
    """Every channel at its +10% cap: the floor has nothing to do with the rest."""
    r = sample.get(name)
    o = r.optimize_budget(total_budget=1.5 * current(r), max_change_pct=10, min_prob_gain=0.5)["optimizer"]
    if name == "meridian":
        assert "upper bound" in o["warning"] and "min_prob_gain" not in o["warning"]
    room = sum(hi for _, hi in o["bounds"].values()) - o["allocated"]
    assert ("left unspent" in o.get("warning", "")) == (room > 0.001 * 1.5 * current(r))


def test_a_plan_every_draw_agrees_on_isnt_close_to_the_floor(sample):
    r = sample.get("meridian")
    o = r.optimize_budget(total_budget=1.5 * current(r), max_change_pct=10, min_prob_gain=0.99)["optimizer"]
    assert o["scores"]["share_with_net_gain"] == 1.0 and "net_warning" not in o


def test_a_floor_on_a_smaller_budget_counts_the_saving(sample):
    """A cut can't raise revenue, and can still leave more money."""
    r = sample.get("hb")
    o = r.optimize_budget(total_budget=0.8 * current(r), min_prob_gain=0.5)["optimizer"]
    assert o["scores"]["share_with_net_gain"] >= 0.5 and "No plan found" not in o.get("warning", "")


def test_a_floor_for_an_outcome_that_isnt_money_is_before_spend_and_says_so(sample):
    r = replace(sample.get("pymc"), outcome="orders")
    o = r.optimize_budget(total_budget=1.5 * current(r), min_prob_gain=0.8)["optimizer"]
    assert o["unallocated"] < 1 and o["scores"]["share_with_gain"] >= 0.8
    assert "orders" in o["net_warning"] and "before" in o["net_warning"]


def test_current_spend_is_still_a_start_when_it_fits(sample):
    """At today's budget the cautious plan is never worse than today's."""
    for name in MODELS:
        r = sample.get(name)
        o = r.optimize_budget(objective="p10")["optimizer"]
        today = r._plan_scores(r._current_spend())["p10_total_outcome"]
        assert o["scores"]["p10_total_outcome"] >= today - 1e-6


def test_a_plan_that_meets_the_floor_is_found_where_one_exists(sample):
    """The share of draws moves in steps, and a climb on it stopped at 77%
    on this budget while plans above 80% exist."""
    r = sample.get("hb")
    o = r.optimize_budget(total_budget=0.9 * current(r), min_prob_gain=0.8, objective="p10")["optimizer"]
    assert o["scores"]["share_with_net_gain"] >= 0.8 and "No plan found" not in o.get("warning", "")
