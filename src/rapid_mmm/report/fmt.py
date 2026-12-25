"""Number formatting for the client report: the only place a number becomes
text. Every format rounds half up (the dashboard's rule, so the stage 4
planner's JavaScript can match it), and every renderer draws the strings
made here, never its own.

The active language's decimal mark, units and percent form come from its
catalogue (``i18n.formats``). Each result is an ``i18n.Text`` that keeps its
raw value, so tests can compare the figures of two languages: their digits
can differ (75.6M in English is 7560万 in Japanese)."""

from __future__ import annotations

import math
from datetime import date
from decimal import ROUND_CEILING, ROUND_FLOOR, ROUND_HALF_UP, Decimal

from .. import i18n
from ..health_rules import rhat_text
from ..i18n import Text, t

DASH = "–"  # ranges: 1.94–2.70
MINUS = "−"  # negatives: −4.1%, never the hyphen "-"


def na() -> Text:
    """A value that can't be computed (a return on no spend), never "nan" (v0.12)."""
    return Text(i18n.formats()["na"], "@na")


def half_up(v: float, nd: int = 0) -> float:
    q = Decimal(1).scaleb(-nd)
    return float(Decimal(repr(float(v))).quantize(q, rounding=ROUND_HALF_UP))


def _fixed(v: float, nd: int) -> str:
    """Digits with a point, before the language's own marks; finite ``v`` only."""
    r = half_up(v, nd)
    if r == 0:
        r = 0.0  # no "-0.0"
    s = f"{r:.{nd}f}"
    return MINUS + s[1:] if s.startswith("-") else s


def _marks(s: str, group: bool = False) -> str:
    """``_fixed``'s digits with the language's decimal mark, and its
    thousands separator when ``group``."""
    f = i18n.formats()
    whole, _, rest = s.partition(".")
    if group:
        sign, digits = (whole[0], whole[1:]) if whole.startswith(MINUS) else ("", whole)
        whole = sign + f"{int(digits):,}".replace(",", f["group"])
    return whole + (f["decimal"] + rest if rest else "")


def rhat(v: float) -> Text:
    """An R-hat (``health_rules.rhat_text``: never rounded onto a threshold
    it is above) with the language's decimal mark."""
    s = rhat_text(v)
    return Text(_marks(s) if s.replace(".", "", 1).isdigit() else s, "@rhat", {"v": v})


def _num(v: float, nd: int) -> str:
    return _marks(_fixed(v, nd)) if math.isfinite(v) else na()


def _compact(v: float, sig: int, trim: bool) -> str:
    if not math.isfinite(v):
        return na()
    a = abs(v)
    sign = MINUS if v < 0 else ""
    units = i18n.formats()["units"]      # [[1e9, "{n}B"], ...], largest first
    for i, (div, pattern) in enumerate(units):
        if a >= div:
            x = a / div
            nd = max(0, sig - len(str(int(half_up(x, 0)))))
            s = _fixed(x, nd)
            if i and float(s) >= units[i - 1][0] / div:
                # 999.6k rounds to 1000k and ends up in full, "999600", where
                # "1.00M" was meant: a known fault, with its fix in a pull
                # request of its own (DECISIONS.md, Open).
                continue
            if trim and "." in s:
                s = s.rstrip("0").rstrip(".")
            return sign + pattern.replace("{n}", _marks(s))
    # Below the smallest unit: whole, with thousands marked where the
    # language has no short form for them (950.000 in German).
    return sign + _marks(_fixed(a, 0), group=units[-1][0] > 1e3)


def compact(v: float, sig: int = 3) -> Text:
    """Money without a symbol, to about three significant figures:
    75.6M, 242M, 6.59M, 950k, 820."""
    return Text(_compact(v, sig, False), "@compact", {"v": v, "sig": sig})


def signed_compact(v: float) -> Text:
    """The same with its sign: +1.2M, −950k."""
    s = compact(v)
    return Text(s if s.startswith(MINUS) else f"+{s}", "@signed_compact", {"v": v})


def tick(v: float) -> Text:
    """An axis label: compact money with trailing zeros dropped (4M, 12M, 2.5M)."""
    return Text(_compact(v, 3, True), "@tick", {"v": v})


def unit(currency: str | None) -> str:
    """A label's unit, " (CAD)", or nothing when the run names no currency (v0.12)."""
    return f" ({currency})" if currency else ""


def _range(lo: float, hi: float, a: str, b: str, collapse: bool = True) -> Text:
    """A range "a–b", or n/a when either end can't be computed. A span
    across models shows one value when both ends read the same ("16%", never
    "16%–16%"; v0.12.2); an interval (``collapse=False``) always shows both
    ends, so it never reads as a single, certain figure."""
    if not (math.isfinite(lo) and math.isfinite(hi)):
        return na()
    return Text(b if collapse and a == b else f"{a}{DASH}{b}", "@range", {"lo": lo, "hi": hi})


def money_range(lo: float, hi: float) -> Text:
    return _range(lo, hi, compact(lo), compact(hi))


def ratio(v: float, nd: int = 2) -> Text:
    """Revenue per $1: 1.94; ratios of 10 and over get one decimal less."""
    if abs(v) >= 10 and nd > 1:
        nd -= 1
    return index(v, nd)


def ratio_range(lo: float, hi: float, nd: int = 2) -> Text:
    return _range(lo, hi, ratio(lo, nd), ratio(hi, nd))


def ratio_interval(lo: float, hi: float, nd: int = 2) -> Text:
    """One model's interval (its 90% range): both ends always shown."""
    return _range(lo, hi, ratio(lo, nd), ratio(hi, nd), collapse=False)


def one() -> Text:
    """One unit of the run's currency: "$1" or "€1", "1 $" or "1 €" in
    French (``i18n.SYMBOLS``)."""
    return i18n.one()


def about_per_dollar(lo: float, hi: float) -> Text:
    """The headline's "about $2.40" for every $1: each end rounded to one
    decimal and shown in cents, so it matches the range of returns beside it
    (2.41–2.43 read "about $2" before; v0.12.2). When the ends round to
    different tenths, the range is rounded inward (low end up, high end down),
    so it never claims more than the range shown (0.61–4.36 reads "about
    $0.70–4.30", not "$0.60–4.40"); if that leaves no room, one value."""
    if not (math.isfinite(lo) and math.isfinite(hi)):
        return t("fmt.about", amount=i18n.amount(na()))
    near_lo, near_hi = half_up(lo, 1), half_up(hi, 1)
    if near_lo == near_hi:
        return t("fmt.about", amount=i18n.amount(index(near_lo, 2)))
    tenth = Decimal("0.1")
    a = float(Decimal(repr(float(lo))).quantize(tenth, rounding=ROUND_CEILING))
    b = float(Decimal(repr(float(hi))).quantize(tenth, rounding=ROUND_FLOOR))
    if a >= b:
        return t("fmt.about", amount=i18n.amount(index(a if a == b else half_up((lo + hi) / 2, 1), 2)))
    return t("fmt.about", amount=i18n.amount(_range(a, b, _num(a, 2), _num(b, 2))))


def _percent(s: str, sign: str = "") -> str:
    return i18n.formats()["percent"].replace("{n}", sign + s)


def pct(share: float, nd: int = 0) -> Text:
    """A share as a percentage: 0.163 -> 16%."""
    if not math.isfinite(share):
        return na()
    return Text(_percent(_num(share * 100, nd)), "@pct", {"v": share, "nd": nd})


def points(v: float, nd: int = 1) -> Text:
    """A value already in percent: 4.1%."""
    if not math.isfinite(v):
        return na()
    return Text(_percent(_num(v, nd)), "@points", {"v": v, "nd": nd})


def points_span(lo: float, hi: float, nd: int = 0) -> Text:
    """Two values already in percent under one sign: 5–8%, or 5% when both
    ends read the same."""
    a, b = _num(lo, nd), _num(hi, nd)
    return Text(_percent(b if a == b else f"{a}{DASH}{b}"), "@points_span", {"lo": lo, "hi": hi, "nd": nd})


def pct_range(lo: float, hi: float, nd: int = 0) -> Text:
    return _range(lo, hi, pct(lo, nd), pct(hi, nd))


def signed_pct_points(v: float, nd: int = 1) -> Text:
    """A value already in percent, signed: −4.1%."""
    if not math.isfinite(v):
        return na()
    return Text(_percent(_num(v, nd), "+" if half_up(v, nd) > 0 else ""), "@signed_points",
                {"v": v, "nd": nd})


def change(share: float, nd: int = 0) -> Text:
    """A signed change: +32%, −12%."""
    return signed_pct_points(share * 100, nd)


def index(v: float, nd: int = 2) -> Text:
    if not math.isfinite(v):
        return na()
    return Text(_num(v, nd), "@index", {"v": v, "nd": nd})


def signed_index(v: float, nd: int = 1) -> Text:
    """A plain figure with its sign: +4.1, −2.4."""
    s = index(v, nd)
    return Text(f"+{s}" if v > 0 else s, "@signed_index", {"v": v, "nd": nd})


def times(v: float) -> Text:
    """2.2×"""
    if not math.isfinite(v):
        return na()
    return Text(f"{_num(v, 1)}×", "@times", {"v": v})


def dollars_or_cents(v: float) -> Text:
    """The next dollar returns about $2.60 / about 43 cents. Dollars are
    rounded to one decimal and shown in cents, so the figure matches the
    two-decimal range beside it (2.52–2.67 read "about $3" before; v0.12.2);
    a value that rounds to 100 cents is "$1.00". A language whose readers
    don't count in cents writes the amount instead (0,43 $), and so does a
    currency that has none (£0.43)."""
    if not math.isfinite(v):
        return na()
    if half_up(v * 100) >= 100:
        return t("fmt.about", amount=i18n.amount(index(half_up(v, 1), 2)))
    if not i18n.in_cents():
        return t("fmt.about", amount=i18n.amount(index(v, 2)))
    return t("fmt.about_cents", cents=index(v * 100, 0), amount=i18n.amount(index(v, 2)))


def day(d: date) -> Text:
    """22 Dec 2025, the language's way."""
    f = i18n.formats()
    return Text(f["date"].replace("{d}", str(d.day)).replace("{m}", f["months"][d.month - 1])
                .replace("{y}", str(d.year)), "@day", {"d": d.isoformat()})


def month(d: date) -> Text:
    """Dec 2025, the language's way."""
    f = i18n.formats()
    return Text(f["month_year"].replace("{m}", f["months"][d.month - 1]).replace("{y}", str(d.year)),
                "@month", {"d": d.isoformat()[:7]})


def count_word(n: int) -> Text:
    words = i18n.formats()["count_words"]
    return Text(words[n] if 0 <= n < len(words) else str(n), "@spell", {"n": n})


def all_count(n: int, noun: str) -> Text:
    """Every one of n things, from the singular noun: "the model", "both
    models", "all three models" (never "all two models"; v0.12.2). ``noun``
    is "model" or "region", one catalogue text each."""
    return t(f"fmt.all_{noun}s", n=n)
