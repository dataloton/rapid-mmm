"""The data check's findings as the wizard's page says them
(src/rapid_mmm/wizard/findings.py).

Each file here is a small, healthy data set with one fault in it, and goes
through the real check. A test names the sentence that the fault should get,
with the dates, columns, regions and rows I put into the file myself. Figures
that the check works out have to be the ones in its own finding.
"""
from __future__ import annotations

import json
import math
import random
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import date, timedelta
from unittest.mock import ANY

import pytest
from dashboard_helpers import node  # noqa: F401
from wizard_helpers import MONDAY, REGIONS, SETUP, Wizard, build_at_once, day, healthy, say, wait_longer, write_csv

pytest.importorskip("pandas")

from rapid_mmm import i18n
from rapid_mmm.cli import init
from rapid_mmm.cli.wrappers import run_check
from rapid_mmm.wizard import door, findings


@dataclass
class Case:
    spoil: Callable[[list[dict]], list[dict] | None]
    says: dict[str, list]                             # what to correct or weigh, by check: paragraphs of sentences
    also: tuple[str, ...] = ()                        # checks that the same fault sets off besides
    weeks: int = 156
    regions: int = 3
    roles: dict = field(default_factory=dict)
    kind: str = "revenue"
    currency: str | None = "CAD"
    afterwards: Callable[[list[dict]], None] | None = None                      # a change to the file since the save


CASES: dict[str, Case] = {}


def spoiled(says: dict[str, list] | None = None, **how):
    def keep(spoil):
        CASES[spoil.__name__] = Case(spoil, says or {}, **how)
        return spoil
    return keep


def number(text: object = ANY) -> dict:
    return {"figure": text}


def listed(*items, by: str = "comma", more: int = 0, rest: str = "more") -> dict:
    return {"list": list(items), "by": by} | ({"more": [rest, {"n": more}]} if more else {})


def weeks_of(rows: list[dict], *weeks: int, region: str | None = None) -> list[dict]:
    dates = {day(week) for week in weeks}
    return [row for row in rows if row["date"] in dates and region in (None, row.get("region"))]


def without(rows: list[dict], gone: list[dict]) -> list[dict]:
    return [row for row in rows if not any(row is one for one in gone)]


# ---------------------------------------------------------------- nothing wrong

@spoiled()
def a_clean_file(rows): ...


@spoiled(regions=0)
def a_clean_national_file(rows): ...


@spoiled(weeks=110)
def two_years(rows): ...


@spoiled(weeks=104)
def exactly_two_years(rows): ...


@spoiled({"structure.history": [[["history.short", {"n": 90}]]]}, weeks=90)
def under_two_years(rows): ...


@spoiled({"structure.history": [[["history.short", {"n": 52}]]]}, weeks=52)
def exactly_a_year(rows): ...


# ---------------------------------------------------------------- the weeks

@spoiled({"structure.history": [[["history.too_short", {"n": 40}]]]}, weeks=40)
def under_a_year(rows): ...


@spoiled({"structure.history": [[["history.too_short", {"n": 1}]]]}, weeks=1)
def a_single_date(rows): ...


@spoiled({"structure.cadence": [[["dates.gap", {"n": 1, "by_region": "no", "from": day(49), "to": day(51)}]]]}, regions=0)
def a_week_missing(rows):
    return without(rows, weeks_of(rows, 50))


@spoiled({"structure.cadence": [[["dates.gap", {"n": 3, "by_region": "yes", "from": day(86), "to": day(88)}]]]})
def three_weeks_missing_everywhere(rows):
    return without(rows, weeks_of(rows, 87, 90, 91))


@spoiled({"structure.cadence": [[["dates.day", {"date": day(10, 1), "row": 33, "day": {"weekday": day(10, 1)},
                                                "usual": {"weekday": day(10)}, "write": day(10)}]]],
          "structure.gaps": [[["rows.several", {"n": number("3"), "regions": 3, "where": listed(
              ["rows.region", {"region": "north", "week": day(10, 1), "n": 0}],
              ["rows.region", {"region": "south", "week": day(10), "n": 0}],
              ["rows.region", {"region": "west", "week": day(10, 1), "n": 0}])}], ["rows.misdated", {}]]]})
def a_week_on_another_day(rows):
    weeks_of(rows, 10, region="south")[0]["date"] = day(10, 1)


@spoiled({"structure.cadence": [[["dates.steps", {"n": 1, "steps": listed("1", by="or")}]]]}, regions=0)
def daily(rows):
    for i, row in enumerate(rows):
        row["date"] = (MONDAY + timedelta(days=i)).isoformat()


@spoiled({"structure.cadence": [[["dates.steps", {"n": 31, "steps": listed("28", "29", "30", "31", by="or")}]]]}, regions=0,
         weeks=60,
         also=("structure.history", "structure.monthly_columns"))
def monthly(rows):
    for i, row in enumerate(rows):
        row["date"] = f"{2020 + i // 12}-{i % 12 + 1:02d}-01"


@spoiled({"structure.gaps": [[["rows.one", {"n": 1, "region": "south", "weeks": listed(day(10))}]]]})
def a_row_missing(rows):
    return without(rows, weeks_of(rows, 10, region="south"))


@spoiled({"structure.gaps": [[["rows.several", {"n": number("27"), "regions": 6, "where": listed(
    *(["rows.region", {"region": name, "week": day(20), "n": n}] for n, name in enumerate(sorted(REGIONS[:7])[:5], 1)),
    more=1)}]]]}, regions=7)
def many_rows_missing(rows):
    return without(rows, [row for i, name in enumerate(sorted(REGIONS[:7])[:6], 1)
                          for row in weeks_of(rows, *range(20, 21 + i), region=name)])


@spoiled({"structure.gaps": [[["rows.one", {"n": 35, "region": "west", "weeks": listed(day(0), day(1), day(2), more=32)}],
                              ["rows.late", {"region": "west", "week": day(35)}]]]})
def a_region_opens_late(rows):
    return without(rows, weeks_of(rows, *range(35), region="west"))


@spoiled({"structure.gaps": [[["rows.several", {"n": number("55"), "regions": 2, "where": listed(
    ["rows.region", {"region": "north", "week": day(0), "n": 19}],
    ["rows.region", {"region": "west", "week": day(0), "n": 34}])}],
    ["rows.late.several", {"regions": listed(f"north {day(20)}", f"west {day(35)}"), "week": day(35)}]]]})
def two_regions_open_late(rows):
    return without(rows, weeks_of(rows, *range(35), region="west") + weeks_of(rows, *range(20), region="north"))


@spoiled({"structure.duplicates": [[["repeats", {"n": 1, "rows": number("1"), "week": f"south {day(1)}"}]]]})
def a_row_twice(rows):
    return [*rows, dict(rows[4])]


@spoiled({"structure.duplicates": [[["repeats.no_region", {"n": 1092, "rows": number("1,092"), "week": day(0)}]]]},
         regions=8, roles={"geo": None})
def the_region_column_left_out(rows): ...


# ---------------------------------------------------------------- the cells

@spoiled({"structure.values": [
    [["cell.negative", {"column": "tv_spend", "row": 7, "value": "-20"}]],
    [["cell.negative_outcome", {"column": "revenue", "row": 19, "value": "-120"}]],
    [["cell.zero", {"column": "revenue", "row": 32, "value": "0"}], ["cell.more", {"n": 1, "rows": number("1")}]],
    [["cell.empty_spend", {"column": "search_spend", "row": 46, "value": None}], ["cell.more", {"n": 3, "rows": number("3")}]],
    [["cell.empty", {"column": "price", "row": 62, "value": None}]]]})
def cells(rows):
    rows[5]["tv_spend"], rows[17]["revenue"], rows[30]["revenue"], rows[31]["revenue"], rows[60]["price"] = -20, -120, 0, 0, ""
    for row in rows[44:48]:
        row["search_spend"] = ""


def _not_known(rows):
    rows[60]["price"] = "NA"


@spoiled({"structure.values": [[["cell.na", {"column": "price", "row": 62, "value": "NA"}]]]}, afterwards=_not_known)
def a_code_written_since_the_save(rows): ...


# ---------------------------------------------------------------- the columns

COMPETITOR = {"rival_tv": "rival_tv"}


@spoiled({"structure.competitor_media": [[["competitor", {"n": 1, "columns": listed("rival_tv")}]]]},
         roles={"channels": COMPETITOR})
def a_competitor_as_media(rows):
    draw = random.Random(5)
    for row in rows:
        row["rival_tv"] = round(draw.uniform(100, 900), 2)


@spoiled({"structure.monthly_columns": [[["monthly", {"n": 2, "columns": listed("Price", "Fuel index")}]]]})
def prices_that_change_once_a_month(rows):
    for row in rows:
        year, month = int(row["date"][:4]), int(row["date"][5:7])
        row["price"], row["fuel_index"] = 8 + (month * 5 + year) % 7, 100 + (month * 3 + year) % 8


@spoiled({"structure.currency": [[["currency.none", {"outcome": "revenue"}]]]}, currency=None)
def no_currency(rows): ...


@spoiled({"structure.zero_spend": [[["no_spend", {"n": 1, "channels": listed("Radio")}]]]})
def a_channel_that_never_spends(rows):
    for row in rows:
        row["radio_spend"] = 0


@spoiled({"structure.zero_spend": [[["dark", {"channels": listed(
    ["dark.channel", {"channel": "Radio", "n": 34}], ["dark.channel", {"channel": "Print", "n": 28}], by="list")}]]]})
def two_long_dark_runs(rows):
    draw = random.Random(6)
    for row in rows:
        week = (date.fromisoformat(row["date"]) - MONDAY).days // 7
        row["radio_spend"] = 0 if 40 <= week < 74 else round(draw.uniform(100, 900), 2)
        row["print_spend"] = 0 if 90 <= week < 118 else round(draw.uniform(100, 900), 2)


# ---------------------------------------------------------------- sizes that don't fit

@spoiled({"structure.spend_spike": [[["spike.spend", {"n": 1, "weeks": listed(
    ["spike", {"column": "search_spend", "by_region": "yes", "region": "south", "date": day(1), "row": 6,
               "value": number("5,145,330")}],
    by="semicolon")}]]]})
def a_week_of_spend_out_of_scale(rows):
    rows[4]["search_spend"] = 5145330


@spoiled({"structure.outcome_spike": [[["spike.outcome", {"n": 2, "weeks": listed(
    ["spike", {"column": "revenue", "by_region": "yes", "region": "south", "date": day(13), "row": 42,
               "value": number("941,200,800")}],
    ["spike", {"column": "revenue", "by_region": "yes", "region": "west", "date": day(25), "row": 79,
               "value": number("841,200,800")}],
    by="semicolon")}]]]})
def two_weeks_of_revenue_out_of_scale(rows):
    rows[40]["revenue"], rows[77]["revenue"] = 941200800, 841200800


@spoiled({"structure.outcome_spike": [[["spike.outcome", {"n": 1, "weeks": listed(
    ["spike", {"column": "revenue", "by_region": "no", "region": "", "date": day(9), "row": 11, "value": number("94,120,080")}],
    by="semicolon")}]]]}, regions=0)
def a_national_week_out_of_scale(rows):
    rows[9]["revenue"] = 94120080


@spoiled({"contents.spend": [[["high", {"weeks": listed(
    ["high.week", {"column": "search_spend", "times": number(), "by_region": "yes", "region": "south", "date": day(70),
                   "row": 213,
                   "value": number("4,300")}], by="semicolon")}]]]})
def spend_far_above_its_history(rows):
    weeks_of(rows, 70, region="south")[0]["search_spend"] = 4300


@spoiled({"contents.outcome": [[["far", {"weeks": listed(
    ["far.week", {"column": "revenue", "times": number(), "by_region": "no", "region": "", "date": day(70), "row": 72,
                  "value": number("36,500")}], by="semicolon")}]]]}, regions=0, weeks=120)
def revenue_far_from_its_neighbours(rows):
    rows[70]["revenue"] = 36500


@spoiled({"structure.history": [[["history.short", {"n": 80}]]],
          "contents.outcome": [[["far", {"weeks": listed(ANY, by="semicolon")}], ["far.short", {}]]]}, regions=0, weeks=80,
         also=("identifiability.flight_timing",))
def revenue_far_from_its_neighbours_in_a_short_file(rows):
    rows[40]["revenue"] = 36500


@spoiled({"contents.units": [[["units.less", {"outcome": "revenue", "total": number(), "media": number(), "money": "yes"}]]]})
def revenue_in_thousands(rows):
    for row in rows:
        row["revenue"] = round(row["revenue"] / 1000, 3)


@spoiled({"contents.units": [[["units.less", {"outcome": "y", "total": number(), "media": number(), "money": "no"}]]]},
         roles={"outcome": "y"})
def an_outcome_whose_name_says_nothing(rows):
    for row in rows:
        row["y"] = round(row.pop("revenue") / 1000, 3)


@spoiled({"contents.units": [[["units.more", {"outcome": "revenue", "times": number()}]]]})
def spend_in_thousands(rows):
    for row in rows:
        row["tv_spend"], row["search_spend"] = round(row["tv_spend"] / 1000, 5), round(row["search_spend"] / 1000, 5)


@spoiled({"contents.units": [[["units.count", {"outcome": "orders", "times": number()}]]]},
         roles={"outcome": "orders"}, kind="non_revenue")
def orders_as_large_as_money(rows):
    for row in rows:
        row["orders"] = round(row.pop("revenue"))


# ---------------------------------------------------------------- pauses, starts and stops

@spoiled({"contents.zero_runs": [[["pause", {"pauses": listed(
    ["pause.channel", {"channel": "Search", "by_region": "yes", "region": "south", "n": 6, "date": day(17)}],
    by="semicolon")}]]]})
def a_pause(rows):
    for row in weeks_of(rows, *range(17, 23), region="south"):
        row["search_spend"] = 0


@spoiled({"contents.starts_and_stops": [
    [["starts", {"channel": "Search", "date": day(20), "n": 20}]],
    [["stops", {"channel": "Radio", "date": day(133), "n": 22}]]]})
def one_starts_and_one_stops(rows):
    draw = random.Random(7)
    for row in rows:
        week = (date.fromisoformat(row["date"]) - MONDAY).days // 7
        row["radio_spend"] = round(draw.uniform(100, 900), 2) if week < 134 else 0
        row["search_spend"] = row["search_spend"] if week >= 20 else 0


@spoiled({"anomalies": [[["unusual", {"n": 1, "events": listed(
    ["unusual.event", {"region": "south", "n": 1, "from": day(60), "to": day(60), "direction": "high", "size": number()}],
    by="semicolon"),
    "setting": {"code": "exclude_geo_weeks"}}]]]}, regions=6)
def an_unusual_week(rows):
    row = weeks_of(rows, 60, region="south")[0]
    row["revenue"] = round(row["revenue"] * 1.8, 2)


# ---------------------------------------------------------------- what a model can tell apart

@spoiled({"identifiability.spend_levels": [[["levels", {"channels": listed(
    ["levels.channel", {"channel": "Radio", "n": ANY, "range": number("1.5")}],
    ["levels.channel", {"channel": "Print", "n": 1, "range": number("1.0")}], by="list")}]]]},
    also=("identifiability.within_region",))
def too_few_levels(rows):
    draw = random.Random(8)
    for row in rows:
        row["radio_spend"] = draw.choice((0, 600, 900))
        row["print_spend"] = draw.choice((0, 0, 700))


@spoiled({"identifiability.weeks_on_air": [[["rare", {"channels": listed(
    ["rare.channel", {"channel": "Radio", "share": number()}], by="list")}]]]})
def a_channel_rarely_on_air(rows):
    draw = random.Random(9)
    for row in rows:
        week = (date.fromisoformat(row["date"]) - MONDAY).days // 7
        row["radio_spend"] = round(draw.uniform(200, 900), 2) if week % 13 == 5 else 0


@spoiled({"identifiability.within_region": [[["flat", {"by_region": "yes", "channels": listed(
    ["flat.channel", {"channel": "Radio", "value": number()}], by="list")}]]]}, also=("identifiability.spend_levels",))
def a_channel_that_hardly_varies(rows):
    draw = random.Random(10)
    for row in rows:
        row["radio_spend"] = 0 if draw.random() < 0.25 else round(draw.uniform(900, 960), 2)


@spoiled({"identifiability.flight_timing": [[["flights", {"channels": listed(
    ["flights.channel", {"channel": "Radio", "share": number(), "first": "yes"}],
    ["flights.channel", {"channel": "Print", "share": number(), "first": "no"}], by="list")}]]]}, also=("collinearity.pairs",))
def flights_in_the_best_weeks(rows):
    draw = random.Random(11)
    for row in rows:
        best = row["date"][5:7] in ("11", "12")
        row["revenue"] = round(row["revenue"] * (1.5 if best else 1), 2)
        row["radio_spend"] = round(draw.uniform(200, 900), 2) if best or draw.random() < 0.15 else 0
        row["print_spend"] = round(draw.uniform(200, 900), 2) if best or draw.random() < 0.15 else 0


@spoiled({"collinearity.vif": [[["vif", {"by_region": "yes", "channels": listed(
    ["vif.channel", {"channel": "Radio", "value": number()}], ["vif.channel", {"channel": "TV", "value": number()}],
    by="list")}]]],
    "collinearity.pairs": [[["pairs", {"by_region": "yes", "pairs": listed(["pairs.pair", {
        "one": "TV", "two": "Radio", "within": number(), "national": number(), "late": "no", "alike": "no"}],
        by="semicolon")}]]]})
def two_channels_that_move_together(rows):
    draw = random.Random(12)
    for row in rows:
        row["radio_spend"] = round(row["tv_spend"] / 2 + draw.uniform(0, 60), 2)


@spoiled({"collinearity.vif": [[["vif", {"by_region": "yes", "channels": listed(
    ["vif.channel", {"channel": "Radio", "value": "none"}], ["vif.channel", {"channel": "Search", "value": "none"}],
    ["vif.channel", {"channel": "TV", "value": "none"}], by="list")}]]],
    "collinearity.condition_number": [[["redundant", {"by_region": "yes", "value": "∞"}]]]}, also=("collinearity.pairs",))
def a_channel_that_is_the_sum_of_others(rows):
    for row in rows:
        row["radio_spend"] = round(row["tv_spend"] + row["search_spend"], 2)


@spoiled({"confounding.demand_following": [[["demand", {"channels": listed(
    ["demand.season", {"channel": "Search", "share": number()}], by="list")}]]]})
def spend_that_follows_the_season(rows):
    draw = random.Random(13)
    for row in rows:
        week = (date.fromisoformat(row["date"]) - MONDAY).days // 7
        row["search_spend"] = round(400 + 200 * math.cos(2 * math.pi * week / 52.18) + draw.uniform(-20, 20), 2)


@spoiled({"confounding.demand_following": [[["demand", {"channels": listed(
    ["demand.temperature", {"channel": "Search", "by_region": "yes", "r": number()}], by="list")}]]]},
    also=("confounding.mediators",))
def spend_that_follows_the_weather(rows):
    draw = random.Random(14)
    for row in rows:
        row["temperature"] = round(draw.uniform(-10, 30), 1)
        row["search_spend"] = round(200 + 10 * row["temperature"] + draw.uniform(-100, 100), 2)


@spoiled({"confounding.mediators": [[["mediators", {"n": 1, "by_region": "yes", "controls": listed(
    ["mediators.control", {"control": "Awareness", "share": number()}])}]]]}, also=("collinearity.vif",))
def a_control_that_media_move(rows):
    for i, row in enumerate(rows):
        row["awareness"] = round(30 + 0.01 * row["tv_spend"] + 0.02 * row["search_spend"] + i % 7 * 0.1, 3)


@spoiled({"confounding.mediators": [[["mediators.too_short", {"controls": listed("Price")}]]]}, regions=0, weeks=60, also=(
    "structure.history", "contents.units", "identifiability.spend_levels", "identifiability.flight_timing", "collinearity.vif",
    "collinearity.pairs", "collinearity.condition_number", "confounding.demand_following"))
def many_channels_in_few_weeks(rows):
    for i, row in enumerate(rows):
        row |= {f"c{k}_spend": round(1000 + 300 * math.sin(i * (k + 2) / 3 + k), 2) for k in range(1, 23)}


@spoiled({"collinearity.pairs": [[["pairs", {"by_region": "no", "pairs": {"list": ANY, "by": "semicolon",
                                                                          "more": ["pairs.more", {"n": 5}]}}]]]},
         regions=0, also=("collinearity.vif", "collinearity.condition_number"))
def six_national_channels_that_move_together(rows):
    draw = random.Random(15)
    for row in rows:
        row |= {f"c{k}_spend": round(row["tv_spend"] / 2 + draw.uniform(0, 60), 2) for k in range(1, 5)}


# ---------------------------------------------------------------- the tests

@pytest.fixture(scope="module")
def checked(tmp_path_factory):
    """The real check on one of these files, and what the page is told of it. Each file is checked once."""
    folder, known = tmp_path_factory.mktemp("spoiled"), {}

    def one(name: str) -> tuple[dict, dict]:
        if name not in known:
            case = CASES[name]
            rows = healthy(case.weeks, case.regions)
            rows = case.spoil(rows) or rows
            file, columns = write_csv(folder / f"{name}.csv", rows), list(rows[0])
            media = {c: init.channel_name(c) for c in columns if c.endswith("_spend")} | case.roles.get("channels", {})
            roles = {"date": "date", "outcome": "revenue", "geo": "region" if case.regions else None, "population": None,
                     **case.roles, "channels": media}
            others = {roles["date"], roles["outcome"], "region", *media}
            made = init.create(file, roles | {"controls": [c for c in columns if c not in others]},
                               folder / name, case.kind, lang="en", currency=case.currency)
            if case.afterwards:
                case.afterwards(rows)
                write_csv(file, rows)
            result = run_check(made.hb_config)
            known[name] = result, json.loads(json.dumps(findings.for_page(result, made.roles), allow_nan=False))
        return known[name]
    return one


def named(said: list) -> Iterator[tuple[str, dict]]:
    """Every sentence of these paragraphs with its values, also the ones inside another."""
    for one in said:
        if isinstance(one, list) and one and isinstance(one[0], str) and isinstance(one[-1], dict):
            yield one[0], one[1]
            for value in one[1].values():
                if isinstance(value, dict) and "list" in value:
                    yield from named(value["list"])
                    if len(value["list"]) > 1 and value["by"] == "list":
                        yield "list", {}
                    if "more" in value:
                        yield value["more"][0], value["more"][1]
        elif isinstance(one, list):
            yield from named(one)


@pytest.mark.parametrize("name", CASES)
def test_a_fault_gets_its_sentence_and_nothing_else_is_found(checked, name):
    _, page = checked(name)
    found = {c["check"]: c["said"] for group in ("fix_first", "weigh") for c in page[group]
             if c["check"] not in CASES[name].also}
    assert found == CASES[name].says


@pytest.mark.parametrize("name", CASES)
def test_every_figure_is_the_checks_own(checked, name):
    """Written as in the finding that the terminal shows, so both round alike."""
    result, page = checked(name)
    theirs = {c["check"]: c["finding"] for c in result["checks"]}
    for group in findings.GROUPS.values():
        for check in page[group]:
            # they name rows, the terminal counts them
            if check["check"] in ("structure.values", "structure.duplicates"):
                continue
            for _, values in named(check["said"]):
                for value in values.values():
                    if isinstance(value, dict) and "figure" in value:
                        assert value["figure"] in theirs[check["check"]], check["check"]


def test_every_sentence_is_said_of_some_file(checked):
    said = {key for name in CASES for group in findings.GROUPS.values() for check in checked(name)[1][group]
            for key, _ in named(check["said"])}
    there = {key.removeprefix("wizard.finding.") for key in i18n.catalogue("en")["messages"]
             if key.startswith("wizard.finding.")}
    assert said == there


def test_the_verdict_and_the_figures_are_the_checks_own(checked):
    for name, regions in (("a_clean_file", 3), ("a_clean_national_file", None), ("the_region_column_left_out", None),
                          ("a_row_missing", 3)):
        result, page = checked(name)
        assert (page["verdict"], page["weeks"], page["regions"], page["channels"]) == (
            result["verdict"], result["data"]["weeks"], regions, len(result["data"]["channels"]))
        assert page["waiting"] == (result["verdict"] == "not ready")
    assert checked("a_clean_file")[1]["verdict"] == "ready with caution"        # nobody has answered the questionnaire


@pytest.mark.parametrize("name, says, weeks", [("exactly_two_years", "good", 104), ("a_clean_file", "ideal", 156)])
def test_enough_weeks_are_said_as_the_check_says_them(checked, name, says, weeks):
    _, page = checked(name)
    assert {"check": "structure.history", "said": [[[f"history.{says}", {"n": weeks}]]]} in page["passed"]


def test_a_pair_says_which_figure_is_which_and_when_it_was_found():
    pair = {"a": "tv", "b": "search", "raw": None, "after_carryover": {"within_geo": 0.91, "national": 0.97},
            "only_after_carryover": True, "regions_cannot_separate": False}
    result = {"verdict": "ready with caution", "data": {"geos": 3, "weeks": 156, "channels": ["tv", "search"]},
              "checks": [{"check": "collinearity.pairs", "status": "warn", "finding": "", "details": {"pairs": [pair]}}]}
    [(_, values)] = findings.for_page(result, SETUP["roles"] | {"geo": "region"})["weigh"][0]["said"][0]
    [(_, said)] = values["pairs"]["list"]
    assert (said["within"], said["national"], said["late"], said["alike"]) == (number("0.91"), number("0.97"), "yes", "no")


def test_the_questionnaire_is_no_finding_about_the_file(checked):
    """Unanswered, it stands under what wasn't checked. Answered, the check's words on it show."""
    result, page = checked("a_clean_file")
    assert page["unanswered"] and not page["weigh"]
    assert findings.QUESTIONNAIRE not in [c["check"] for group in findings.GROUPS.values() for c in page[group]]
    answered = [c | {"status": "pass", "finding": "All answered.", "details": {"file": "readiness.json"}}
                if c["check"] == findings.QUESTIONNAIRE else c for c in result["checks"]]
    page = findings.for_page(result | {"checks": answered}, SETUP["roles"])
    assert not page["unanswered"] and {"check": findings.QUESTIONNAIRE, "english": "All answered."} in page["passed"]


def test_after_a_blocking_finding_the_rest_waits_and_isnt_listed(checked):
    result, page = checked("cells")
    waiting = [c["check"] for c in result["checks"] if c["status"] == "not applicable"]
    assert len(waiting) > 5 and page["waiting"] and page["not_checked"] == []


# Facts of a finding that has no sentence on the page: the check, its facts, and the roles that go with them.
@pytest.mark.parametrize("check, details", [
    ("structure.gaps", {"same_name": ["ON", "on"]}),
    ("structure.monthly_columns", {"looks_monthly": [], "declared_but_weekly": ["price"]}),
    ("structure.spend_spike",
     {"spikes": [{"column": "tv", "columns": 2, "region": None, "date": day(3), "row": 5, "value": 9.0}]}),
    ("identifiability.weeks_on_air", {"flagged": ["tv"], "on_air_share": {"tv": 0.09996}}),
    ("identifiability.within_region", {"flagged": ["tv"], "within_geo_cv": {"tv": 0.09999}}),
    ("anomalies", {"ran": True, "events": [], "explained": [{"geo": "north"}]}),
    ("anomalies", {"ran": True, "events": [], "explained": [], "expected": 1}),
    ("confounding.mediators", {"declared": ["awareness"], "undeclared": ["price"], "r_squared": {"price": 0.6}}),
    ("structure.region_names", {}),
])
def test_what_has_no_sentence_of_its_own_stays_in_the_checks_english(check, details):
    result = {"verdict": "ready with caution", "data": {"geos": 3, "weeks": 156, "channels": ["tv"]},
              "checks": [{"check": check, "status": "warn", "finding": "As the terminal says it.", "details": details}]}
    assert findings.for_page(result, SETUP["roles"])["weigh"] == [{"check": check, "english": "As the terminal says it."}]


# ---------------------------------------------------------------- on the page

@pytest.fixture
def shows(monkeypatch, tmp_path, node):  # noqa: F811
    """The data check's screen with this answer of the check: what a reader sees, every group open."""
    wait_longer(monkeypatch)
    build_at_once(monkeypatch)
    started = []

    def one(lang: str, **groups) -> dict:
        told = {"verdict": "not ready", "weeks": 156, "regions": 3, "channels": 2, "waiting": True, "unanswered": True,
                **{name: [] for name in findings.GROUPS.values()}} | groups
        monkeypatch.setitem(door.SLOW, "check", lambda server, progress: told)
        out = tmp_path / f"{lang}{len(started)}" / "models"
        for again in (False, True):                   # the page of a wizard that finds a setup opens at the last screen
            w = Wizard(out, lang=lang)
            started.append(w)
            if not again:
                w.connect().upload("weekly.csv")
                w.post("configs", **SETUP | {"language": lang})
        page = w.page(node)
        page.do("press", say(lang, "back"))
        page.do("wait", say(lang, "check.not_ready"))
        for name in ("passed", "not_checked"):
            if told[name]:
                extra = 2 if name == "not_checked" else 0                       # what waits, and the questionnaire
                page.do("press", f"{say(lang, f'check.{name}')} {len(told[name]) + extra}")
        return page.now
    yield one
    for w in started:
        w.close()


DAYS = {"en": ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"),
        "fr": ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")}


def written(lang: str, one) -> str:
    """A sentence, or a value in one, as this language writes it."""
    marks = i18n.catalogue(lang)["format"]
    if not isinstance(one, (dict, list)):
        return one
    if isinstance(one, list):
        return say(lang, f"finding.{one[0]}", **{name: written(lang, value) for name, value in one[1].items()})
    if "figure" in one:
        return one["figure"].translate(str.maketrans({",": marks["group"], ".": marks["decimal"]}))
    if "weekday" in one:
        return DAYS[lang][date.fromisoformat(one["weekday"]).weekday()]
    if "code" in one:
        return one["code"]
    items = [written(lang, item) for item in one["list"]]
    rest = [written(lang, one["more"])] if "more" in one else []
    if one["by"] == "semicolon":
        return marks["clause_break"].join(items + rest)
    if one["by"] == "or":
        return marks["list"]["or"].join(filter(None, [marks["list"]["comma"].join(items[:-1]), items[-1]]))
    return " ".join([(marks["clause_break"] if lang == "fr" and one["by"] == "list" else marks["list"]["comma"]).join(items),
                     *rest])


@pytest.mark.parametrize("lang", i18n.LANGUAGES)
def test_each_sentence_reads_in_the_readers_language(shows, checked, lang):
    """Every finding of every file above, all on one page."""
    groups = {name: [] for name in findings.GROUPS.values()}
    for name in CASES:
        for group, there in groups.items():
            there += [one for one in checked(name)[1][group] if one not in there]
    lines = shows(lang, **groups)["words"]
    expected = [" ".join(written(lang, one) for one in paragraph)
                for group in groups.values() for check in group for paragraph in check["said"]]
    assert len(expected) > 80 and [line for line in expected if line not in lines] == []


def test_values_are_written_with_the_readers_own_marks(shows):
    spikes = [["spike", {"column": "tv_spend", "by_region": "yes", "region": "north", "date": day(1), "row": 5,
                         "value": number(figure)}]
              for figure in ("5,145,330", "1,234.5")]
    levels = [["levels.channel", {"channel": name, "n": 2, "range": number("1.4")}] for name in ("TV", "Radio", "Print")]
    found = [["spike.spend", {"n": 2, "weeks": listed(*spikes, by="semicolon", more=3)}],
             ["levels", {"channels": listed(*levels, by="list")}],
             ["dates.steps", {"n": 31, "steps": listed("28", "30", "31", by="or")}],
             ["dates.day", {"date": day(10, 1), "row": 33, "day": {"weekday": day(10, 1)}, "usual": {"weekday": day(10)},
                            "write": day(10)}],
             ["competitor", {"n": 2, "columns": listed("rival_tv", "rival_radio")}]]
    for lang, figures, by_semicolon, by_list, either, days, more in (
            ("en", ("5,145,330", "1,234.5", "1.4"), "; ", ", ", "28, 30 or 31", ("Tuesday", "Monday"), "and 3 more"),
            ("fr", ("5\u202f145\u202f330", "1\u202f234,5", "1,4"), "\u00a0; ", "\u00a0; ", "28, 30 ou 31", ("mardi", "lundi"),
             "et 3 autres")):
        weeks = [say(lang, "finding.spike", column="tv_spend", by_region="yes", region="north", date=day(1), row=5,
                     value=figure)
                 for figure in figures[:2]]
        channels = [say(lang, "finding.levels.channel", channel=name, n=2, range=figures[2])
                    for name in ("TV", "Radio", "Print")]
        lines = shows(lang, fix_first=[{"check": "one", "said": [[one] for one in found]}])["words"]
        for expected in (say(lang, "finding.spike.spend", n=2, weeks=by_semicolon.join([*weeks, more])),
                         say(lang, "finding.levels", channels=by_list.join(channels)),
                         say(lang, "finding.dates.steps", n=31, steps=either),
                         say(lang, "finding.dates.day", date=day(10, 1), row=33, day=days[0], usual=days[1], write=day(10)),
                         say(lang, "finding.competitor", n=2, columns="rival_tv, rival_radio")):
            assert expected in lines
