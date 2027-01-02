"""One line on what a left-out column looks like, read from its name."""
from __future__ import annotations

import pytest

from rapid_mmm import column_hints


@pytest.mark.parametrize("column, says", [
    ("price_a", "looks like a price, usually a control"),
    ("AvgPrice", "looks like a price, usually a control"),
    ("promo_share", "looks like a promotion, usually a control"),
    ("dist_a", "looks like distribution, usually a control"),
    ("distribution_acv", "looks like distribution, usually a control"),
    ("osa", "looks like product availability, usually a control"),
    ("sunshine", "looks like the weather, usually a control"),
    ("precipitation", "looks like the weather, usually a control"),
    ("temperature", "looks like the weather, usually a control"),
    ("cpi", "looks like the economy, usually a control"),
    ("cci", "looks like the economy, usually a control"),
    ("gdp", "looks like the economy, usually a control"),
    ("event_a", "looks like an event or a holiday, usually a control"),
    ("holiday", "looks like an event or a holiday, usually a control"),
    ("competitor_a_spend", "looks like a competitor's, usually a control"),
    ("tv_spend", "a channel if it paid for your own advertising"),
    ("shipping_cost", "otherwise leave it out"),
    ("price1", "looks like a price, usually a control"),
    ("sales_last_year", "looks like another result"),
    ("tv_impressions", "looks like media activity, not spend"),
    ("brand_awareness", "looks like a brand measure"),
    ("store_visits", "looks like demand your media may bring in"),
    ("Region", "name it with --geo"),
    ("population", "name it with --population"),
    ("week_number", "looks like part of the date"),
    ("orders", "looks like another result"),
    ("", "has no name in the file's header"),
])
def test_the_name_says_what_it_looks_like(column, says):
    assert says in column_hints.hint(column)


@pytest.mark.parametrize("column", ["x1", "appraisal", "eventually", "distance", "tempo", "stocking", "market_share"])
def test_a_name_that_doesnt_say_gets_the_plain_hint(column):
    assert column_hints.hint(column) == column_hints.UNKNOWN


@pytest.mark.parametrize("column, kind", [
    ("AvgPrice", "price"), ("promo_share", "promotion"), ("distribution_acv", "distribution"), ("osa", "availability"),
    ("sunshine", "weather"), ("cpi", "economy"), ("event_a", "event"), ("tv_spend", "spend"), ("tv_impressions", "activity"),
    ("brand_awareness", "brand"), ("store_visits", "demand"), ("orders", "result"), ("Region", "region"),
    ("population", "population"),
    ("week_number", "date"), ("competitor_a_spend", "competitor"), ("", "unnamed"), (" ", "unnamed"), ("tempo", "unknown")])
def test_the_wizards_page_gets_the_same_in_one_word(column, kind):
    """It writes its own sentence, since a hint names options of the terminal."""
    assert column_hints.kind(column) == kind


def test_every_hint_is_one_line_and_every_word_has_one_meaning():
    words = [w for names, _ in column_hints.HINTS for w in names]
    assert len(words) == len(set(words))
    for _, text in column_hints.HINTS:
        assert "\n" not in text and not text.endswith(".")
