"""A competitor's column is an outside factor, never my own media: which names
say so, and the data check's warning when one is set as media."""
from __future__ import annotations

import json

import pytest

from rapid_mmm import competitors


@pytest.mark.parametrize("name", [
    "competitor_a_spend", "competitor_b_spend", "competitor_c_spend", "Competitors Spend", "tv_competitor_cost",
    "competition_spend", "comp_spend", "comp_tv_spend", "tv_comp_spend", "COMP_price", "rival_spend",
    "rivals_tv_cost", "RivalSpend", "competitorSpend",
    "Dépenses concurrent TV", "concurrence_cout", "COÛTS CONCURRENTS", "ConcurrentInvestissements",
    "concurrents_radio_spend", "concurrent_spent", "concurrence_costs"])
def test_these_names_are_a_competitors(name):
    assert competitors.is_competitor(name)


@pytest.mark.parametrize("name", [
    "tv_spend", "arrival_spend", "compliance_cost", "company_spend", "computer_spend", "decomp_spend", "comp",
    "comp_sales", "comp_store_growth", "display_spend", "concurrent_users", "concurrent_costume",
    "concurrently_spent", "", None])
def test_these_names_are_not(name):
    assert not competitors.is_competitor(name)


def test_the_channels_own_name_counts_too():
    assert competitors.set_as_media({"x1": "competitor_tv", "x2": "tv", "rival_spend": "other"}) == \
        ["x1", "rival_spend"]


def check(tmp_path, **config):
    pytest.importorskip("numpy")
    pytest.importorskip("pandas")
    from test_diagnose import by_check, clean_panel, write

    from rapid_mmm import diagnose
    df = clean_panel().rename(columns={"display_spend": "competitor_a_spend"})
    spend = ["tv_spend", "search_spend", "social_spend"]
    config = {"channel_columns": {c: c.removesuffix("_spend") for c in spend}, **config}
    res = diagnose.diagnose(write(tmp_path, df, **config))
    return res, by_check(res)


def test_the_check_warns_when_a_competitor_is_set_as_media(tmp_path):
    res, by = check(tmp_path, channel_columns={"tv_spend": "tv", "competitor_a_spend": "other"})
    found = by["structure.competitor_media"]
    assert found["status"] == "warn" and found["details"]["columns"] == ["competitor_a_spend"]
    assert "competitor_a_spend" in found["finding"] and found["finding"] in res["summary"]
    assert res["verdict"] == "ready with caution"


def test_the_check_warns_for_one_summed_into_a_channel_and_in_a_meridian_config(tmp_path):
    _, by = check(tmp_path / "sum", channel_columns={"tv_spend": "tv", "competitor_a_spend": "tv"})
    assert by["structure.competitor_media"]["details"]["columns"] == ["competitor_a_spend"]
    _, by = check(tmp_path / "meridian", coord_to_columns={
        "time": "date", "geo": "geo", "kpi": "revenue", "controls": ["price"],
        "media_spend": ["tv_spend", "competitor_a_spend"]})
    assert by["structure.competitor_media"]["details"]["columns"] == ["competitor_a_spend"]


def test_the_check_says_nothing_when_a_competitor_is_a_control(tmp_path):
    res, by = check(tmp_path, control_columns=["price", "temperature", "holiday", "competitor_a_spend"])
    assert "structure.competitor_media" not in by
    assert "competitor_a_spend" in json.dumps(res["data"]["controls"])
