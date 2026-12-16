"""What an outcome's name says about it: money, a count, or nothing clear.

Two places need to know. ``rapid-mmm init`` sets Meridian's ``kpi_type``,
and calibration compares what a test measured with what the model explains.
A name is read only where it is plain; "sales" can be either, so it is
"can't tell", never a guess. Standard library only.
"""

from __future__ import annotations

import re

MONEY = {"revenue", "revenues", "turnover", "gmv", "income", "usd", "eur", "gbp", "cad",
         "aud", "nzd", "chf", "jpy", "cny", "inr", "brl", "mxn", "sek", "nok", "dkk", "pln",
         "aed", "sar", "egp", "zar", "sgd", "hkd"}
COUNT = {"order", "orders", "conversion", "conversions", "unit", "units", "lead", "leads",
         "signup", "signups", "registration", "registrations", "customer", "customers",
         "subscriber", "subscribers", "subscription", "subscriptions", "install", "installs",
         "download", "downloads", "transaction", "transactions", "booking", "bookings",
         "purchase", "purchases", "visit", "visits", "session", "sessions", "click", "clicks",
         "quantity", "qty", "volume", "count", "trials", "applications"}
VALUE_OF = {"sales", "basket", "cart"}      # with "value", as a count word is: money
SAYS_ONLY_COUNT = {"quantity", "qty", "volume", "count"}        # a count, not of what


def _words(name: str | None) -> set[str]:
    return set(re.split(r"[^a-z0-9]+", str(name or "").lower()))


def _counted(name: str | None) -> set[str]:
    """What a count's name says is counted, in the singular."""
    return {w.removesuffix("s") for w in _words(name) & COUNT - SAYS_ONLY_COUNT}


def kind(name: str | None) -> str | None:
    """"money", "count", or None when the name doesn't say. A money word
    wins, and so does the value of something: an order value is money,
    while a "kpi_value" says nothing."""
    words = _words(name)
    if words & MONEY or "value" in words and words & (COUNT | VALUE_OF):
        return "money"
    return "count" if words & COUNT else None


def compare(a: str | None, b: str | None, b_kind: str | None = None) -> str:
    """"same", "different" or "unknown" for two outcome names. Two names
    for money are the same outcome; two different counts (orders and
    sign-ups) aren't. ``b_kind`` is the kind where something other than the
    name states it (Meridian's ``kpi_type``), used when the name doesn't:
    it says that b is a count, not of what, so two counts are then
    "unknown", as they are when both names count the same thing (orders
    and order_count could be one column or two)."""
    if not a or not b:
        return "unknown"
    if str(a).strip().lower() == str(b).strip().lower():
        return "same"
    ka, kb = kind(a), kind(b) or b_kind
    if ka is None or kb is None:
        return "unknown"
    if ka == kb == "money":
        return "same"
    if ka == kb:
        ca, cb = _counted(a), _counted(b)
        return "different" if ca and cb and not ca & cb else "unknown"
    return "different"
