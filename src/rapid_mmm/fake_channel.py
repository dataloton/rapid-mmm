"""A fake channel for the model's A/A-style placebo check (0.12.1 item 3b,
docs/design/aa_checks.md part 2).

The fake channel's weekly spend is a real channel's, with its 4-week blocks
shuffled, a separate seeded shuffle in each geo. It keeps the real
channel's levels and its flights within each block but has no tie to the
outcome, which is left unchanged, so its true effect is exactly zero.
Before any fit, its within-geo correlation with every channel, control, the
yearly season and a trend must be at most the business's bound in size:
the seed is the first from 0 that passes.

Approved 2026-12-21, before any fit: a channel moved in time (the plan's
first idea) stays seasonal, and no shift passed on business E. The bound
is 0.1, or 0.16 on business E, where 4 regions give chance correlations
about that size (2 / sqrt(4 regions x 39 blocks)).

The derived file is never a ``derived_data`` step: a fit with an extra
channel isn't fitted on the same data, so nothing may count it as such. Its
record says how to rebuild it (``add_fake_channel`` on the source's bytes)
and the test rebuilds it. Standard library only.
"""

from __future__ import annotations

import csv
import io
import math
import random
from collections import defaultdict
from collections.abc import Mapping, Sequence

from .errors import UserValueError

COLUMN = "aa_placebo_spend"   # never a column in any business's own data
CHANNEL = "aa_placebo"
# |r| at most 0.1 with every other column, the season and a trend, before
# any fit (approved 2026-12-21 with the plan); business E's bound, 0.16, is
# passed by the script.
MAX_CORRELATION = 0.1
BLOCK_WEEKS = 4
MAX_SEEDS = 100
YEAR = 365.25 / 7


def _rows(text: str) -> tuple[list[str], list[dict]]:
    r = csv.DictReader(io.StringIO(text, newline=""))
    return list(r.fieldnames or []), list(r)


def _by_geo(rows: list[dict], date_column: str, geo_column: str | None) -> dict[str, list[int]]:
    """Row indices per geo, in date order (one national series without a geo column)."""
    out: dict[str, list[int]] = defaultdict(list)
    for i, row in enumerate(rows):
        out[row[geo_column] if geo_column else ""].append(i)
    for g in out:
        out[g].sort(key=lambda i: rows[i][date_column])
    return dict(out)


def block_order(n: int, block: int, geos: Sequence[str], seed: int) -> dict[str, list[int]]:
    """Each geo's week order: its ``block``-week blocks shuffled by one
    random stream seeded with ``seed``, geos taken in sorted order. The
    last block may be shorter."""
    rng = random.Random(seed)
    nb = -(-n // block)
    out = {}
    for g in sorted(geos):
        order = list(range(nb))
        rng.shuffle(order)
        out[g] = [w for b in order for w in range(b * block, min(n, (b + 1) * block))]
    return out


def add_fake_channel(text: str, *, source_column: str, seed: int, block: int = BLOCK_WEEKS,
                     date_column: str = "date", geo_column: str | None = "geo",
                     column: str = COLUMN) -> str:
    """``text`` (a CSV) with ``column`` appended: ``source_column``'s weekly
    values with their blocks shuffled per geo (``block_order``). Values are
    copied as written, so the file rebuilds byte for byte."""
    fields, rows = _rows(text)
    if column in fields:
        raise UserValueError(
            what=f"the data already has a {column} column.",
            why="the fake channel is added to the business's own data, which never has one.",
            next_step="build it from the business's weekly.csv, not from a file that has it.")
    if source_column not in fields:
        raise UserValueError(what=f"the data has no {source_column} column.",
                             why="the fake channel copies a real channel's spend.",
                             next_step=f"name one of the data's spend columns: {', '.join(fields)}.")
    by_geo = _by_geo(rows, date_column, geo_column)
    lengths = {len(v) for v in by_geo.values()}
    if len(lengths) != 1:
        raise UserValueError(what="the geos have different numbers of weeks.",
                             why="every geo's blocks are shuffled over the same weeks.",
                             next_step="use the business's balanced weekly data.")
    orders = block_order(lengths.pop(), block, list(by_geo), seed)
    for g, idx in by_geo.items():
        src = [rows[i][source_column] for i in idx]
        for k, i in enumerate(idx):
            rows[i][column] = src[orders[g][k]]
    out = io.StringIO(newline="")
    w = csv.DictWriter(out, [*fields, column], lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    return out.getvalue()


def _corr(a: Sequence[float], b: Sequence[float]) -> float | None:
    ma, mb = sum(a) / len(a), sum(b) / len(b)
    sab = sum((x - ma) * (y - mb) for x, y in zip(a, b))
    saa = sum((x - ma) ** 2 for x in a)
    sbb = sum((y - mb) ** 2 for y in b)
    return sab / math.sqrt(saa * sbb) if saa > 0 and sbb > 0 else None


def _number(row: Mapping[str, str], column: str, date_column: str) -> float:
    # An empty or non-numeric value is refused, never read as 0 or NaN: a NaN
    # correlation would drop out of the check's maximum and pass it.
    try:
        v = float(row[column])
    except (TypeError, ValueError):
        v = math.nan
    if not math.isfinite(v):
        raise UserValueError(
            what=f"{column} has no number ({row[column]!r}) in the week of {row.get(date_column)}.",
            why="the fake channel's correlation with every column is checked week by week.",
            next_step="fill the value in the data, or leave the column out of the check.")
    return v


def correlations(text: str, against: Sequence[str], *, date_column: str = "date",
                 geo_column: str | None = "geo", column: str = COLUMN, harmonics: int = 2) -> dict:
    """The fake channel's correlation with each column in ``against``, two
    yearly harmonics (sine and cosine) and a trend, within geo: every series
    is demeaned per geo first, so geo size isn't counted as a tie."""
    _, rows = _rows(text)
    series: dict[str, list[float]] = defaultdict(list)
    for idx in _by_geo(rows, date_column, geo_column).values():
        cols = {c: [_number(rows[i], c, date_column) for i in idx] for c in [column, *against]}
        t = list(range(len(idx)))
        for k in range(1, harmonics + 1):
            cols[f"season_sin{k}"] = [math.sin(2 * math.pi * k * w / YEAR) for w in t]
            cols[f"season_cos{k}"] = [math.cos(2 * math.pi * k * w / YEAR) for w in t]
        cols["trend"] = [float(w) for w in t]
        for c, v in cols.items():
            m = sum(v) / len(v)
            series[c] += [x - m for x in v]
    fake = series.pop(column)
    return {c: (None if (r := _corr(fake, v)) is None else round(r, 4)) for c, v in series.items()}


def choose_seed(text: str, *, source_column: str, against: Sequence[str],
                limit: float = MAX_CORRELATION, block: int = BLOCK_WEEKS,
                date_column: str = "date", geo_column: str | None = "geo",
                max_seeds: int = MAX_SEEDS) -> dict:
    """The first seed from 0 whose fake channel correlates at most ``limit``
    in size with everything."""
    for seed in range(max_seeds):
        built = add_fake_channel(text, source_column=source_column, seed=seed, block=block,
                                 date_column=date_column, geo_column=geo_column)
        r = correlations(built, against, date_column=date_column, geo_column=geo_column)
        found = [abs(v) for v in r.values() if v is not None]
        if not found:
            raise UserValueError(
                what="the fake channel has no correlation to check: it, or every column, is constant.",
                why="the fake channel must vary for the check to say anything.",
                next_step="pick a source channel whose spend changes over time.")
        worst = max(found)
        if worst <= limit:
            _, rows = _rows(text)
            n = len(next(iter(_by_geo(rows, date_column, geo_column).values())))
            return {"source_column": source_column, "seed": seed, "block_weeks": block, "weeks": n,
                    "seeds_tried": seed + 1, "limit": limit, "max_abs_correlation": worst,
                    "correlations": r}
    raise UserValueError(
        what=f"none of seeds 0 to {max_seeds - 1} gives a fake channel within ±{limit} of every column.",
        why="the fake channel must have no tie to anything the model uses, or a non-zero answer "
            "could be real.",
        next_step="pick another source channel.")
