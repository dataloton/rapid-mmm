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


def test_a_floor_met_only_before_the_extra_spend_is_warned_about(sample):
    """min_prob_gain counts the outcome alone: a plan half as big again
    passed an 80% floor and lost money in most draws."""
    r = sample.get("pymc")
    o = r.optimize_budget(total_budget=1.5 * current(r), min_prob_gain=0.8)["optimizer"]
    assert o["scores"]["share_with_gain"] >= 0.8 > o["scores"]["share_with_net_gain"]
    assert "before the change in spend" in o["net_warning"] and "80%" in o["net_warning"]
    same = r.optimize_budget(min_prob_gain=0.8)["optimizer"]
    assert "net_warning" not in same and "share_with_net_gain" not in same["scores"]


def test_current_spend_is_still_a_start_when_it_fits(sample):
    """At today's budget the cautious plan is never worse than today's."""
    for name in MODELS:
        r = sample.get(name)
        o = r.optimize_budget(objective="p10")["optimizer"]
        today = r._plan_scores(r._current_spend())["p10_total_outcome"]
        assert o["scores"]["p10_total_outcome"] >= today - 1e-6
