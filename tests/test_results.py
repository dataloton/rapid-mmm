import asyncio
from pathlib import Path

import pytest

from meridian_mcp.results import MMMResults

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


@pytest.fixture
def results() -> MMMResults:
    return MMMResults.load(DATA_DIR)


def test_list_channels(results):
    assert results.list_channels() == ["search", "social", "tv"]


def test_channel_roi(results):
    roi = results.channel_roi("search")
    assert roi["roi"] == 3.5
    assert roi["spend"] == 100000


def test_unknown_channel_raises(results):
    with pytest.raises(KeyError, match="Unknown channel"):
        results.channel_roi("radio")


def test_channel_contribution_one(results):
    c = results.channel_contribution("search")
    assert c["share_of_total"] == pytest.approx(350000 / 2500000)


def test_channel_contribution_all_adds_up(results):
    c = results.channel_contribution()
    total_share = c["baseline_share"] + sum(r["share_of_total"] for r in c["channels"])
    assert total_share == pytest.approx(1.0)


def test_summary_totals(results):
    s = results.summary()
    assert s["total_spend"] == 380000
    assert s["total_incremental_outcome"] == 750000


def test_current_budget_scenario_has_no_change(results):
    assert results.run_scenario({})["total_change"] == 0


def test_scenario_interpolates_and_saturates(results):
    out = results.run_scenario({"search": 125000, "tv": 999999})
    rows = {r["channel"]: r for r in out["channels"]}
    assert rows["search"]["scenario_incremental_outcome"] == pytest.approx(390000)
    # Beyond the last curve point the curve is held flat.
    assert rows["tv"]["scenario_incremental_outcome"] == 315000
    # Social was not in the budget, so it keeps current spend.
    assert rows["social"]["change"] == 0


def test_negative_spend_rejected(results):
    with pytest.raises(ValueError):
        results.run_scenario({"search": -1})


def test_server_tools_registered():
    from meridian_mcp import server

    names = {t.name for t in asyncio.run(server.mcp.list_tools())}
    assert names == {
        "list_channels",
        "get_model_summary",
        "get_channel_roi",
        "get_channel_contribution",
        "run_budget_scenario",
    }
    assert server.get_channel_roi("search")["roi"] == 3.5
