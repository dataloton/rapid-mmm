"""max_change_pct is read one way or refused, and every result says how
(launch gate 10: no silent wrong answers).

Before v0.12, 30 was read as a share: +/-3000%, so a user asking for
"at most 30%" got an unconstrained plan with no sign of it (F09).
"""

from __future__ import annotations

from pathlib import Path

import pytest

from rapid_mmm import server
from rapid_mmm.errors import UserFacingError
from rapid_mmm.results import MMMResults, change_limit

DATA_DIR = Path(__file__).resolve().parent.parent / "data" / "meridian_sample"


@pytest.fixture(scope="module")
def results() -> MMMResults:
    return MMMResults.load(DATA_DIR)


def spends(plan: dict) -> dict:
    return {r["channel"]: r["scenario_spend"] for r in plan["channels"]}


def test_30_and_0_3_give_the_same_plan_and_say_so(results):
    pct, share = results.optimize_budget(max_change_pct=30), results.optimize_budget(max_change_pct=0.3)
    assert spends(pct) == spends(share)
    for out in (pct, share):
        for r in out["channels"]:
            assert 0.7 * r["current_spend"] - 1 <= r["scenario_spend"] <= 1.3 * r["current_spend"] + 1
    assert pct["optimizer"]["max_change"]["share"] == share["optimizer"]["max_change"]["share"] == 0.3
    assert pct["optimizer"]["max_change"]["read_as"].startswith("30 read as a percentage: ")
    assert share["optimizer"]["max_change"]["read_as"].startswith("0.3 read as a share: ")
    assert "+/-30%" in pct["optimizer"]["max_change"]["read_as"]


def test_no_limit_is_stated_too(results):
    # "none" asks for no limit; left out, the limit is the +/-30% default (0.12.1).
    assert results.optimize_budget(max_change_pct="none")["optimizer"]["max_change"]["read_as"].startswith(
        "no limit")
    assert results.optimize_budget()["optimizer"]["max_change"]["read_as"].startswith("30 read as a percentage")


@pytest.mark.parametrize("value, needle", [
    (1, "could mean 1% or 100%"),
    (-5, "must be 0 or more"),
    (True, "must be a number"),
    ("30%", "must be a number"),
    (float("nan"), "must be a number"),
])
def test_ambiguous_or_wrong_values_are_refused_with_a_message(results, value, needle):
    with pytest.raises(UserFacingError, match=needle) as caught:
        results.optimize_budget(max_change_pct=value)
    assert "What to do:" in str(caught.value)


def test_above_100_is_a_percentage_too():
    assert change_limit(150)["share"] == 1.5
    assert change_limit(2)["share"] == 0.02
    assert change_limit(30.0)["share"] == 0.3                  # a whole number written as a float
    assert change_limit(0)["share"] == 0.0


@pytest.mark.parametrize("value, spellings", [(1.5, ("0.015 for 1.5%", "150 for 150%")),
                                              (2.5, ("0.025 for 2.5%", "250 for 250%")),
                                              (1, ("0.01 for 1%", "100 for 100%"))])
def test_1_and_decimals_above_1_are_refused_with_both_spellings(results, value, spellings):
    """Approved rule (2026-12-13): a decimal above 1 could be a percentage or
    a share above 100%, so it is refused, never guessed."""
    with pytest.raises(UserFacingError) as caught:
        results.optimize_budget(max_change_pct=value)
    text = str(caught.value)
    assert f"could mean {value:g}% or {value * 100:g}%" in text
    for s in spellings:
        assert s in text, (s, text)


@pytest.mark.parametrize("given, share", [(50, 0.5), (0.5, 0.5), (-100, -1.0), (-1, -1.0),
                                          (200, 2.0), (-0.3, -0.3)])
def test_design_spend_change_reads_the_same_way(monkeypatch, given, share):
    """design_experiment's spend_change_pct: the design gets the share, and
    the result says how the value was read."""
    from rapid_mmm import design
    seen = {}

    def fake(models, panel, **kw):
        seen.update(kw)
        return {"spend_change_pct": kw["spend_change_pct"], "warnings": [], "summary": ""}

    monkeypatch.setattr(design, "design_experiment", fake)
    monkeypatch.setattr(server, "_panel", lambda: None)
    out = server.design_experiment(design="scale_up", channel="tv", spend_change_pct=given)
    assert seen["spend_change_pct"] == share
    assert out["spend_change"]["share"] == share and f"{given:g}" in out["spend_change"]["read_as"]
    if share == -1:
        assert out["spend_change"]["read_as"] == f"{given:g} read as -100%: the channel goes dark in the treated geos."


@pytest.mark.parametrize("value, needle", [(1, "could mean \\+1% or \\+100%"), (-150, "more than 100%"),
                                           ("50%", "must be a number"),
                                           (1.5, "could mean \\+1.5% or \\+150%.*0.015 for \\+1.5%.*150 for \\+150%"),
                                           (2.5, "could mean \\+2.5% or \\+250%.*0.025 for \\+2.5%.*250 for \\+250%"),
                                           (-1.5, "could mean -1.5% or -150%")])
def test_design_spend_change_refuses_what_it_cant_read(value, needle):
    with pytest.raises(UserFacingError, match="(?s)" + needle):     # the parts are on separate lines
        server.design_experiment(design="scale_up", channel="tv", spend_change_pct=value)


def test_the_mcp_tools_read_it_the_same_way():
    plan = server.optimize_budget(max_change_pct=30, model="hb_fit")      # the default sample, business F
    assert plan["optimizer"]["max_change"]["share"] == 0.3
    with pytest.raises(UserFacingError, match="1% or 100%"):
        server.optimize_budget(max_change_pct=1, model="hb_fit")
    cmp = server.compare_models(max_change_pct=30)
    assert cmp["optimizer"]["max_change"]["share"] == 0.3
