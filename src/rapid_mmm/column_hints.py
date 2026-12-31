"""What a column's name suggests it is, in one line for a person.

``rapid-mmm init`` names every column it leaves out of the model with one of
these hints, so none is dropped without a word. The setup wizard's page asks
for the ``kind`` and says it in its own words, since these name options of
the terminal. A hint is never acted on: only the name is read, and a person
decides. Standard library only.
"""

from __future__ import annotations

import re

from . import competitors

CONTROL = "usually a control"
UNKNOWN = ("the name doesn't say what it is: a control if it moves sales and your media don't cause it, "
           "otherwise leave it out")

# (words, hint), read in order: the first line that holds a word of the name
# wins, so "price_index_sales" is a price and "tv_impressions_cost" activity.
HINTS = (
    ({"impressions", "impression", "imps", "clicks", "click", "grp", "grps", "trp", "trps", "views", "reach",
      "frequency"},
     "looks like media activity, not spend: usually left out, since these configs read spend"),
    ({"awareness", "consideration", "preference", "nps", "sentiment"},
     "looks like a brand measure: media may move it, so as a control it can take their credit"),
    ({"visits", "sessions", "traffic", "footfall", "leads", "searches"},
     "looks like demand your media may bring in: usually left out, since it can take their credit"),
    ({"price", "prices", "pricing"}, f"looks like a price, {CONTROL}"),
    ({"promo", "promos", "promotion", "promotions", "discount", "discounts", "coupon", "coupons", "offer",
      "offers"}, f"looks like a promotion, {CONTROL}"),
    ({"dist", "distribution", "acv", "listings", "stores"}, f"looks like distribution, {CONTROL}"),
    ({"osa", "stock", "stockout", "stockouts", "oos", "availability", "inventory"},
     f"looks like product availability, {CONTROL}"),
    ({"temperature", "temp", "sunshine", "sun", "precipitation", "rain", "rainfall", "snow", "weather",
      "humidity", "wind"}, f"looks like the weather, {CONTROL}"),
    ({"cpi", "cci", "gdp", "inflation", "unemployment", "economy", "confidence", "income"},
     f"looks like the economy, {CONTROL}"),
    ({"event", "events", "holiday", "holidays", "xmas", "christmas", "easter", "ramadan", "eid",
      "thanksgiving", "lockdown", "covid"}, f"looks like an event or a holiday, {CONTROL}"),
    ({"spend", "cost", "spent"},
     "looks like money spent: a channel if it paid for your own advertising, otherwise leave it out"),
    ({"revenue", "sales", "orders", "conversions", "units", "transactions", "profit", "margin", "kpi"},
     "looks like another result: usually left out, since it moves with the outcome"),
    ({"geo", "region", "dma", "state", "country"},
     "looks like the region: name it with --geo if the data is by region"),
    ({"population", "pop"}, "looks like a population: name it with --population if the data is by region"),
    ({"date", "week", "month", "year", "quarter", "day"},
     "looks like part of the date: usually left out, since the engines read the season from the date"),
)
KINDS = ("activity", "brand", "demand", "price", "promotion", "distribution", "availability", "weather", "economy", "event",
         "spend", "result", "region", "population", "date")         # what each line of HINTS is about, in its order


def _words(column: str) -> set[str]:
    spaced = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", column)       # AvgPrice
    return {w for w in re.split(r"[^a-z]+", spaced.lower()) if w}  # price1 is a price


def kind(column: str) -> str:
    """What ``column`` looks like: one of KINDS, or "unnamed", "competitor" or "unknown"."""
    if not column.strip():
        return "unnamed"
    if competitors.is_competitor(column):
        return "competitor"
    words = _words(column)
    return next((about for about, (names, _) in zip(KINDS, HINTS, strict=True) if names & words), "unknown")


def hint(column: str) -> str:
    """One line on what ``column`` looks like."""
    others = {"unnamed": "has no name in the file's header, often a row number: usually left out",
              "competitor": f"looks like a competitor's, {CONTROL}", "unknown": UNKNOWN}
    about = kind(column)
    return others[about] if about in others else HINTS[KINDS.index(about)][1]
