"""The optimiser never spends more than the budget it was given (v0.12 audit, 1).

The draw-based search (objective "p10", or min_prob_gain) also starts from
current spend. With a budget below current spend that start was over budget,
the pairwise moves kept its size, and the plan came back overspent with
`unallocated` 0 and no warning: asked for 914,648, allocated 1,143,310.
"""

from __future__ import annotations

import re
from dataclasses import replace

import pytest

from rapid_mmm.models import BUSINESS_C_DIR, ModelSet

MODELS = ("meridian", "pymc", "robyn", "hb")


@pytest.fixture(scope="module")
def sample():
    return ModelSet.from_env({"MMM_DATA_DIR": str(BUSINESS_C_DIR)})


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
    """Every channel at its +10% cap: the floor has nothing to do with the rest.
    The caps are max_spend at today's +10%: since 0.12.1 max_change_pct is
    measured against the requested budget, so at 1.5x it no longer caps."""
    r = sample.get(name)
    cap = {n: 1.1 * c.spend for n, c in r.channels.items()}
    o = r.optimize_budget(total_budget=1.5 * current(r), max_spend=cap, min_prob_gain=0.5)["optimizer"]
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


# ------------------------------------------------- when no plan reaches the floor

def ahead(o):
    return o["scores"].get("share_with_net_gain", o["scores"]["share_with_gain"])


@pytest.mark.parametrize("share", [1.0, 0.8])
@pytest.mark.parametrize("objective", ["mean", "p10"])
def test_a_floor_out_of_reach_gives_the_best_average_plan(sample, objective, share):
    """My decision (2026-12-15): a couple of points more probability isn't
    worth most of the average gain, so the floor is dropped, and said. For
    "p10" too, whose best plan can be ahead less often and lose on average."""
    r = sample.get("hb")
    floored = r.optimize_budget(share * current(r), objective=objective, min_prob_gain=0.95)
    free = r.optimize_budget(share * current(r))
    assert [c["scenario_spend"] for c in floored["channels"]] == [c["scenario_spend"] for c in free["channels"]]
    o = floored["optimizer"]
    assert o["min_prob_gain_reached"] is False
    assert ahead(o) <= o["highest_probability_found"] < 0.95
    assert "No plan found" in o["warning"] and f"{o['highest_probability_found']:.1%}" in o["warning"]
    assert "best average gain" in o["warning"]
    assert ("not the best 10th percentile" in o["warning"]) == (objective == "p10")


def test_a_bigger_budget_that_misses_the_floor_gets_the_best_average_after_spend(sample):
    """Spending it all is the best average before the extra spend, and can
    lose money after it."""
    r = sample.get("hb")
    total = 1.5 * current(r)
    res = r.optimize_budget(total_budget=total, min_prob_gain=0.95)
    o = res["optimizer"]
    assert o["min_prob_gain_reached"] is False

    def after_spend(out):
        return out["optimizer"]["scores"]["mean_gain"] - out["spend_change"]
    assert after_spend(res) >= after_spend(r.optimize_budget(total_budget=total)) - 1.0
    assert after_spend(res) >= after_spend(r.optimize_budget()) - 1.0
    assert o["unallocated"] > 1000 and "after the change in spend" in o["warning"]
    assert "costs" in o["warning"] and "under min_prob_gain" not in o["warning"]


@pytest.mark.parametrize("name, share, objective, limit", [
    ("hb", 1.0, "mean", None), ("hb", 1.0, "p10", None), ("hb", 1.5, "p10", None), ("hb", 1.0, "p10", 30),
    ("pymc", 0.6, "mean", None)])
def test_the_highest_probability_is_one_no_higher_floor_reaches(sample, name, share, objective, limit):
    """The figure is what a reader would ask for next: a floor just above it
    has to be out of reach too. Aimed straight at 0.95, the search gave 85.0%
    where a floor of 0.855 was met."""
    r = sample.get(name)
    kw = dict(total_budget=share * current(r), objective=objective, max_change_pct=limit)
    o = r.optimize_budget(min_prob_gain=0.95, **kw)["optimizer"]
    top = o["highest_probability_found"]
    above = r.optimize_budget(min_prob_gain=top + 0.004, **kw)["optimizer"]
    assert above["min_prob_gain_reached"] is False
    if top > 0.01:
        assert r.optimize_budget(min_prob_gain=top - 0.004, **kw)["optimizer"]["min_prob_gain_reached"] is True


def test_the_highest_probability_isnt_the_returned_plans(sample):
    o = sample.get("hb").optimize_budget(min_prob_gain=0.95)["optimizer"]
    assert o["highest_probability_found"] > ahead(o) + 0.05


@pytest.mark.parametrize("floor", [0.805, 0.8651, 0.95])
def test_a_missed_floor_never_reads_the_same_as_the_highest(sample, floor):
    for share in (1.0, 0.8):
        r = sample.get("hb")
        o = r.optimize_budget(share * current(r), min_prob_gain=floor)["optimizer"]
        if o["min_prob_gain_reached"]:
            continue
        asked, highest = re.search(r"at least ([\d.]+)% .*?highest is ([\d.]+)%", o["warning"]).groups()
        assert float(asked) == pytest.approx(floor * 100) and float(highest) < float(asked)


def test_a_plan_that_loses_isnt_called_a_gain(sample):
    r = replace(sample.get("hb"), outcome="orders")
    o = r.optimize_budget(total_budget=0.7 * current(r), min_prob_gain=0.95)["optimizer"]
    assert o["scores"]["mean_gain"] < 0
    assert "smallest average loss" in o["warning"] and "best average gain" not in o["warning"]


def test_money_the_limits_cant_take_is_told_apart_from_money_not_worth_spending(sample):
    r = sample.get("hb")
    # Caps at today's +30% (max_spend): since 0.12.1 max_change_pct is
    # measured against the requested budget, so at 1.5x it no longer caps.
    cap = {n: 1.3 * c.spend for n, c in r.channels.items()}
    o = r.optimize_budget(1.5 * current(r), min_prob_gain=0.95, max_spend=cap)["optimizer"]
    assert "costs on average" in o["warning"] and "every channel reached" not in o["warning"]
    assert "more than the channels can take" in o["warning"]


def test_the_comparison_names_only_models_that_missed_the_floor(sample):
    from rapid_mmm.compare import compare_models
    two = {n: sample.get(n) for n in ("hb", "meridian")}
    note = compare_models(two, objective="p10", min_prob_gain=0.9)["optimizer"]["note"]
    missed = {n for n, r in two.items()
              if not r.optimize_budget(objective="p10", min_prob_gain=0.9)["optimizer"]["min_prob_gain_reached"]}
    assert missed == {"hb"} and "floor for hb, so its plan has the best average gain" in note


def test_a_floor_that_is_reached_says_so(sample):
    o = sample.get("meridian").optimize_budget(min_prob_gain=0.8)["optimizer"]
    assert o["min_prob_gain_reached"] is True and "highest_probability_found" not in o
    assert "min_prob_gain_reached" not in sample.get("meridian").optimize_budget()["optimizer"]
