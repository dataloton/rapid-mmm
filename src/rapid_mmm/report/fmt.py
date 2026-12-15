"""Number formatting for the client report: the only place a number becomes
text. Every format rounds half up (the dashboard's rule, so the stage 4
planner's JavaScript can match it), and every renderer draws the strings
made here, never its own."""

from __future__ import annotations

import math
from decimal import ROUND_HALF_UP, Decimal

DASH = "–"  # ranges: 1.94–2.70
MINUS = "−"  # negatives: −4.1%, never the hyphen "-"
NA = "n/a"  # a value that can't be computed (a return on no spend), never "nan" (v0.12)


def half_up(v: float, nd: int = 0) -> float:
    q = Decimal(1).scaleb(-nd)
    return float(Decimal(repr(float(v))).quantize(q, rounding=ROUND_HALF_UP))


def _fixed(v: float, nd: int) -> str:
    if not math.isfinite(v):
        return NA
    r = half_up(v, nd)
    if r == 0:
        r = 0.0  # no "-0.0"
    s = f"{r:.{nd}f}"
    return MINUS + s[1:] if s.startswith("-") else s


def compact(v: float, sig: int = 3) -> str:
    """Money without a symbol, to about three significant figures:
    75.6M, 242M, 6.59M, 950k, 820."""
    if not math.isfinite(v):
        return NA
    a = abs(v)
    sign = MINUS if v < 0 else ""
    for div, unit in ((1e9, "B"), (1e6, "M"), (1e3, "k")):
        if a >= div:
            x = a / div
            nd = max(0, sig - len(str(int(half_up(x, 0)))))
            s = _fixed(x, nd)
            if float(s) >= 1000 and unit != "B":  # 999.6k rounds to 1000k: move up a unit
                continue
            return f"{sign}{s}{unit}"
    return f"{sign}{_fixed(a, 0)}"


def tick(v: float) -> str:
    """An axis label: compact money with trailing zeros dropped (4M, 12M, 2.5M)."""
    s = compact(v)
    num, unit = (s[:-1], s[-1]) if s[-1:] in "BMk" else (s, "")
    if "." in num:
        num = num.rstrip("0").rstrip(".")
    return num + unit


def unit(currency: str | None) -> str:
    """A label's unit, " (CAD)", or nothing when the run names no currency (v0.12)."""
    return f" ({currency})" if currency else ""


def _range(lo: float, hi: float, text: str) -> str:
    """A range, or n/a when either end can't be computed."""
    return text if math.isfinite(lo) and math.isfinite(hi) else NA


def money_range(lo: float, hi: float) -> str:
    return _range(lo, hi, f"{compact(lo)}{DASH}{compact(hi)}")


def ratio(v: float, nd: int = 2) -> str:
    """Revenue per $1: 1.94; ratios of 10 and over get one decimal less."""
    if abs(v) >= 10 and nd > 1:
        nd -= 1
    return _fixed(v, nd)


def ratio_range(lo: float, hi: float, nd: int = 2) -> str:
    return _range(lo, hi, f"{ratio(lo, nd)}{DASH}{ratio(hi, nd)}")


def pct(share: float, nd: int = 0) -> str:
    """A share as a percentage: 0.163 -> 16%."""
    s = _fixed(share * 100, nd)
    return s if s == NA else f"{s}%"


def pct_range(lo: float, hi: float, nd: int = 0) -> str:
    return _range(lo, hi, f"{_fixed(lo * 100, nd)}%{DASH}{pct(hi, nd)}")


def _signed(s: str) -> str:
    if s == NA:
        return s
    return f"+{s}%" if not s.startswith(MINUS) and float(s) != 0 else f"{s}%"


def change(share: float, nd: int = 0) -> str:
    """A signed change: +32%, −12%."""
    return _signed(_fixed(share * 100, nd))


def signed_pct_points(v: float, nd: int = 1) -> str:
    """A value already in percent, signed: −4.1%."""
    return _signed(_fixed(v, nd))


def index(v: float, nd: int = 2) -> str:
    return _fixed(v, nd)


def times(v: float) -> str:
    """2.2×"""
    s = _fixed(v, 1)
    return s if s == NA else f"{s}×"


def dollars_or_cents(v: float) -> str:
    """The next dollar returns about $5 / about 43 cents."""
    if not math.isfinite(v):
        return NA
    if v >= 1:
        return f"about ${_fixed(v, 0)}"
    return f"about {_fixed(v * 100, 0)} cents"


def count_word(n: int) -> str:
    words = ["no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"]
    return words[n] if 0 <= n < len(words) else str(n)
