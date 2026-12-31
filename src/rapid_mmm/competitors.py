"""Which columns a name says are a competitor's.

A competitor's spend is an outside factor: it can move my sales, but I
didn't buy it. Set as my own media, a model credits my sales to it and a
budget plan moves money into it. ``rapid-mmm init`` suggests such a column
as a control, and init and the data check warn when one is set as media.
Only the name is read. Standard library only.
"""

from __future__ import annotations

import re
import unicodedata

# "comp_sales" and "comp_store_growth" are a retailer's own comparable sales.
COMPARABLE = {"sales", "store", "stores", "revenue", "growth"}
FRENCH_COMPETITOR = {"concurrent", "concurrents", "concurrence"}
FRENCH_SPEND = {"depense", "depenses", "cout", "couts", "investissement", "investissements"}
SPEND = FRENCH_SPEND | {"spend", "spends", "spent", "cost", "costs"}


def is_competitor(name: str | None) -> bool:
    """competitor_a_spend, comp_tv_spend, RivalSpend: yes. comp_sales,
    arrival_spend, compliance_cost: no."""
    letters = "".join(c for c in unicodedata.normalize("NFKD", str(name or "")) if not unicodedata.combining(c))
    spaced = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", letters)
    words = [w for w in re.split(r"[^a-z0-9]+", spaced.lower()) if w]
    # "Concurrent" also occurs in English names such as concurrent_users.
    if not FRENCH_COMPETITOR.isdisjoint(words) and not SPEND.isdisjoint(words):
        return True
    if any(w.startswith(("competitor", "competition", "rival")) for w in words):
        return True
    return "comp" in words and len(words) > 1 and not COMPARABLE & set(words)


def set_as_media(channels: dict[str, str]) -> list[str]:
    """The columns of {column: channel name} that either name says are a
    competitor's, in order."""
    return [column for column, name in channels.items() if is_competitor(column) or is_competitor(name)]


def warning(columns: list[str]) -> str:
    """What init and the data check say about them, in one wording."""
    one = len(columns) == 1
    return (f"Named as a competitor's, but set as your own media: {', '.join(columns)}. A model would "
            f"credit your sales to spend that isn't yours, and a budget plan could move money into it. Make "
            f"{'it a control' if one else 'them controls'} instead, unless the name means something else.")
