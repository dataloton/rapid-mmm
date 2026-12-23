"""Number formatting for the client report: the only place a number becomes
text. Every format rounds half up (the dashboard's rule, so the stage 4
planner's JavaScript can match it), and every renderer draws the strings
made here, never its own."""

from __future__ import annotations

import math
from decimal import ROUND_CEILING, ROUND_FLOOR, ROUND_HALF_UP, Decimal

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


def _range(lo: float, hi: float, a: str, b: str, collapse: bool = True) -> str:
    """A range "a–b", or n/a when either end can't be computed. A span
    across models shows one value when both ends read the same ("16%", never
    "16%–16%"; v0.12.2); an interval (``collapse=False``) always shows both
    ends, so it never reads as a single, certain figure."""
    if not (math.isfinite(lo) and math.isfinite(hi)):
        return NA
    return b if collapse and a == b else f"{a}{DASH}{b}"


def money_range(lo: float, hi: float) -> str:
    return _range(lo, hi, compact(lo), compact(hi))


def ratio(v: float, nd: int = 2) -> str:
    """Revenue per $1: 1.94; ratios of 10 and over get one decimal less."""
    if abs(v) >= 10 and nd > 1:
        nd -= 1
    return _fixed(v, nd)


def ratio_range(lo: float, hi: float, nd: int = 2) -> str:
    return _range(lo, hi, ratio(lo, nd), ratio(hi, nd))


def ratio_interval(lo: float, hi: float, nd: int = 2) -> str:
    """One model's interval (its 90% range): both ends always shown."""
    return _range(lo, hi, ratio(lo, nd), ratio(hi, nd), collapse=False)


def about_per_dollar(lo: float, hi: float) -> str:
    """The headline's "about $2.40" for every $1: each end rounded to one
    decimal and shown in cents, so it matches the range of returns beside it
    (2.41–2.43 read "about $2" before; v0.12.2). When the ends round to
    different tenths, the range is rounded inward (low end up, high end down),
    so it never claims more than the range shown (0.61–4.36 reads "about
    $0.70–4.30", not "$0.60–4.40"); if that leaves no room, one value."""
    if not (math.isfinite(lo) and math.isfinite(hi)):
        return f"about ${NA}"
    near_lo, near_hi = half_up(lo, 1), half_up(hi, 1)
    if near_lo == near_hi:
        return f"about ${_fixed(near_lo, 2)}"
    tenth = Decimal("0.1")
    a = float(Decimal(repr(float(lo))).quantize(tenth, rounding=ROUND_CEILING))
    b = float(Decimal(repr(float(hi))).quantize(tenth, rounding=ROUND_FLOOR))
    if a >= b:
        return f"about ${_fixed(a if a == b else half_up((lo + hi) / 2, 1), 2)}"
    return f"about ${_fixed(a, 2)}{DASH}{_fixed(b, 2)}"


def pct(share: float, nd: int = 0) -> str:
    """A share as a percentage: 0.163 -> 16%."""
    s = _fixed(share * 100, nd)
    return s if s == NA else f"{s}%"


def pct_range(lo: float, hi: float, nd: int = 0) -> str:
    return _range(lo, hi, pct(lo, nd), pct(hi, nd))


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
    """The next dollar returns about $2.60 / about 43 cents. Dollars are
    rounded to one decimal and shown in cents, so the figure matches the
    two-decimal range beside it (2.52–2.67 read "about $3" before; v0.12.2);
    a value that rounds to 100 cents is "$1.00"."""
    if not math.isfinite(v):
        return NA
    if half_up(v * 100) >= 100:
        return f"about ${_fixed(half_up(v, 1), 2)}"
    return f"about {_fixed(v * 100, 0)} cents"


def count_word(n: int) -> str:
    words = ["no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"]
    return words[n] if 0 <= n < len(words) else str(n)


def all_count(n: int, noun: str) -> str:
    """Every one of n things, from the singular noun: "the model", "both
    models", "all three models" (never "all two models"; v0.12.2)."""
    if n == 1:
        return f"the {noun}"
    return f"both {noun}s" if n == 2 else f"all {count_word(n)} {noun}s"
