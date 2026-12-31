"""What is inside the file: weeks far from the rest, spend that stops and
starts, and totals in different units.

``blocking`` runs before every fit, in ``checks.structure``, and so does
``spend``, which only warns. The rest of ``warnings`` runs only in the data
check. The rules are in docs/DECISIONS.md, "Wider checks on what's inside the
file". Their thresholds were written down before the first run and are
judgement, with no reference behind them.

A series is one region's weeks, or the whole file on national data.
"""
from __future__ import annotations

from collections.abc import Collection, Iterator

import numpy as np

from .. import outcomes
from . import result

SPIKE_MIN_WEEKS = 8             # other weeks of the series above zero
SPIKE_HIGH, SPIKE_TIMES = 90, 5.0       # a percentile of the other weeks, and how many times it
NEAR_WEEKS = 4                  # each side
OUTLIER_HIGH, OUTLIER_LOW, OUTLIER_SD = 1.5, 2 / 3, 5.0
SEASON_WEEKS, SEASON_SHARE = (51, 52, 53), 0.5
PAUSE_WEEKS, STEADY_SHARE = 4, 0.8
TIMES_A_PAUSE = 2               # the channel's longest other pause, for a run of zeros and for a start or stop
EDGE_WEEKS, EDGE_LEVEL = 13, 0.5
MONEY_LOW, MONEY_HIGH, COUNT_HIGH = 1.0, 1000.0, 10.0
MAX_NAMED = 5

SPEND_WHY = "a figure this large is usually a typing or units mistake, and it would decide the channel's return by itself."
OUTCOME_WHY = "the model would mostly describe that one week."
OUTCOME_FIX = ("correct the figure and run this again. If it is real, start the data after that week, or end it "
               "before.")


# ------------------------------------------------------------------ wording

def _figure(x: float) -> str:
    return f"{x:,.0f}" if abs(x) >= 1000 or x == int(x) else f"{x:,.2f}"


def _times(x: float) -> str:
    """2.3, 9, 0.45, 4,300."""
    if x >= 100:
        return f"{x:,.0f}"
    return f"{x:.1f}".removesuffix(".0") if x >= 1 else f"{x:.2f}"


def _named(said: list[str]) -> str:
    more = len(said) - MAX_NAMED
    return "; ".join(said[:MAX_NAMED]) + (f"; and {more} more" if more > 0 else "")


def _series(p) -> Iterator[tuple[str | None, object]]:
    """(region, or None for one series; its rows by date)."""
    for g, d in p.df.groupby(p.geo, sort=True):
        yield (None if p.national else str(g)), d.sort_values(p.date, kind="stable")


def _at(p, region: str | None, rows, i: int, value: float) -> dict:
    """One week as the details keep it, its row counted with the header as row 1."""
    return {"region": region, "date": str(rows[p.date].iloc[i])[:10], "row": int(rows.index[i]) + 2,
            "value": float(value)}


def _spend_columns(p) -> dict[str, list[str]]:
    """{channel: its spend columns}, for the columns the data have."""
    return {ch: [c for c in p.members.get(ch) or [ch] if c in p.df.columns] for ch in p.channels}


def _figures(p, rows, column: str) -> np.ndarray:
    """A column's weeks as the file has them. The table has the channel's
    total instead when the two have the same name."""
    return (p.own[column].loc[rows.index] if column in p.own else rows[column]).to_numpy(float)


# ------------------------------------------------------------------- spikes

def _over_the_rest(v: np.ndarray) -> int | None:
    """The week that is more than all the others put together, if there is one."""
    v = np.where(np.isfinite(v) & (v > 0), v, 0.0)
    i = int(v.argmax())
    rest = np.delete(v, i)
    return i if (rest > 0).sum() >= SPIKE_MIN_WEEKS and v[i] > rest.sum() else None


def _far_above(v: np.ndarray) -> list[tuple[int, float]]:
    """(week, how many times the high level of the others) for each week over
    ``SPIKE_TIMES``. Largest first: a week that isn't over leaves none below."""
    on = np.flatnonzero(np.isfinite(v) & (v > 0))
    out = []
    for i in on[np.argsort(-v[on], kind="stable")]:
        rest = v[on[on != i]]
        if len(rest) < SPIKE_MIN_WEEKS or v[i] <= SPIKE_TIMES * (high := np.percentile(rest, SPIKE_HIGH)):
            break
        out.append((int(i), float(v[i] / high)))
    return out


def _spike(p, series: list, columns: dict[str | None, list[str]]) -> list[dict]:
    """Each week that is more than the rest of its series. ``columns``: by
    channel (None for the outcome), added up with an empty cell as nothing.
    ``column``: the largest of them that week, which is the one to look at."""
    out = []
    for ch, cols in columns.items():
        for region, rows in series:
            each = np.nan_to_num(np.column_stack([_figures(p, rows, c) for c in cols]))
            v = each.sum(axis=1)
            if (i := _over_the_rest(v)) is None:
                continue
            largest = int(each[i].argmax())
            out.append({**({"channel": ch, "columns": len(cols)} if ch else {}), "column": cols[largest],
                        "column_value": float(each[i, largest]), **_at(p, region, rows, i, v[i])})
    return out


def _spike_finding(spikes: list[dict]) -> tuple[str, str]:
    """(the finding, and the same without the figures: an export keeps no
    week's spend or outcome)."""
    said, kept = [], []
    for s in spikes:
        there, geo = (" there", f" in geo {s['region']!r}") if s["region"] is not None else ("", "")
        rest = f"more than all its other weeks{there} put together"
        what, has, largest, named = f"the {s['column']} column", "has", "", ""
        if s.get("columns", 1) > 1:
            what, has = f"the {s['channel']} channel's spend", "adds up to"
            largest = f" ({_figure(s['column_value'])} of it in {s['column']})"
            named = f" (largest column: {s['column']})"
        said.append(f"{what} {has} {_figure(s['value'])}{largest}{geo} on {s['date']} (row {s['row']}), {rest}")
        kept.append(f"{what} has a week{geo} ({s['date']}, row {s['row']}) that is {rest}{named}")
    return tuple(t[0].upper() + t[1:] + "." for t in (_named(said), _named(kept)))


def blocking(p) -> list[dict]:
    """The two rules that stop a fit."""
    out, series = [], list(_series(p))
    for check, columns, clean in (
            ("structure.spend_spike", _spend_columns(p),
             "No week of a channel's spend is more than all its other weeks put together."),
            ("structure.outcome_spike", {None: [p.outcome]},
             f"No week of {p.outcome} is more than all the others put together.")):
        spikes = _spike(p, series, columns)
        if spikes:
            finding, kept = _spike_finding(spikes)
            out.append(result(check, "block", finding, spikes=spikes, without_figures=kept))
        else:
            out.append(result(check, "pass", clean))
    return out


# ----------------------------------------------------------------- warnings

def _place(w: dict) -> str:
    return (f" in {w['region']}" if w["region"] is not None else "") + f" on {w['date']} (row {w['row']})"


def spend(p, besides: Collection[tuple] = ()) -> dict:
    """``besides``: (channel, region, date) of the weeks already named."""
    series = list(_series(p))
    high = [{"column": c, "channel": ch, **_at(p, region, rows, i, v[i]), "times": times}
            for ch, cols in _spend_columns(p).items() for c in cols for region, rows in series
            for v in [_figures(p, rows, c)] for i, times in _far_above(v)]
    high = [w for w in high if (w["channel"], w["region"], w["date"]) not in besides]
    if not high:
        return result("contents.spend", "pass", "No week of spend is far above its own history.")
    high.sort(key=lambda w: -w["times"])
    said = [f"{w['column']} {_figure(w['value'])}{_place(w)}, {_times(w['times'])} times its usual high" for w in high]
    return result("contents.spend", "warn", f"Spend far above its own history: {_named(said)}. Check for a typing "
              "mistake; if it's real, nothing needs changing.", weeks=high)


def _around(v: np.ndarray) -> np.ndarray:
    """The median of the weeks each side of each week, itself left out."""
    n = NEAR_WEEKS
    return np.array([np.median(np.r_[v[max(0, i - n):i], v[i + 1:i + 1 + n]]) for i in range(len(v))])


def outcome(p, short_history: int) -> dict:
    """One series only: with more, the anomaly check compares the regions."""
    rows = next(_series(p))[1]
    v = rows[p.outcome].to_numpy(float)
    around = _around(v)
    ratio, log = v / around, np.log(v / around)
    middle = np.median(log)
    sd = 1.4826 * np.median(np.abs(log - middle))
    out = []
    for i in np.flatnonzero(((ratio >= OUTLIER_HIGH) | (ratio < OUTLIER_LOW)) & (np.abs(log - middle) > OUTLIER_SD * sd)):
        years = [j for k in SEASON_WEEKS for j in (i - k, i + k) if 0 <= j < len(v)]
        if any(log[j] * np.sign(log[i]) >= SEASON_SHARE * abs(log[i]) for j in years):
            continue
        out.append({**_at(p, None, rows, int(i), v[i]), "times": float(ratio[i])})
    if not out:
        return result("contents.outcome", "pass", f"No week of {p.outcome} is far from the ones around it.")
    out.sort(key=lambda w: -abs(np.log(w["times"])))
    said = [f"{p.outcome} {_figure(w['value'])}{_place(w)}, {_times(w['times'])} times the weeks around it" for w in out]
    return result("contents.outcome", "warn", f"Weeks far from the ones around them: {_named(said)}. Check them against the "
              "business's records." + (" With under two years of data, a yearly peak can't be told from a mistake."
                                       if len(v) < short_history else ""), weeks=out)


def _pauses(on: np.ndarray) -> list[tuple[int, int]]:
    """(start, length) of each run of weeks off between the first and last on."""
    weeks = np.flatnonzero(on)
    return [(int(a) + 1, int(b - a) - 1) for a, b in zip(weeks, weeks[1:]) if b - a > 1]


def odd_pause(on: np.ndarray) -> tuple[int, int] | None:
    """The zero-run rule for one series: (start, length) of the pause that
    stands out in a channel that is nearly always on. Only the longest can."""
    lengths = sorted((k for _, k in _pauses(on)), reverse=True)
    if not lengths or lengths[0] < PAUSE_WEEKS or lengths[0] <= TIMES_A_PAUSE * (lengths[1:] or [0])[0]:
        return None
    weeks = np.flatnonzero(on)
    others = weeks[-1] - weeks[0] + 1 - lengths[0]
    return next(r for r in _pauses(on) if r[1] == lengths[0]) if len(weeks) >= STEADY_SHARE * others else None


def zero_runs(p, named, label) -> dict:
    found = [{"channel": ch, "region": region, "weeks": run[1], "first_week": str(rows[p.date].iloc[run[0]])[:10]}
             for ch in p.channels if ch not in named for region, rows in _series(p)
             if (run := odd_pause(rows[ch].to_numpy(float) > 0))]
    if not found:
        return result("contents.zero_runs", "pass", "No channel that is nearly always on has a pause of 4 weeks or more "
                      "that is over twice as long as its others.")
    found.sort(key=lambda r: -r["weeks"])
    said = [f"{label(r['channel'])}{f' in ' + r['region'] if r['region'] is not None else ''}, {r['weeks']} weeks from "
            f"{r['first_week']}" for r in found]
    return result("contents.zero_runs", "warn", "Zero spend inside a channel that is otherwise nearly always on: "
              f"{_named(said)}. If the figures are missing, fill them in; if it was a pause or a test, nothing needs "
              "changing.", runs=found)


def starts_and_stops(p, named, label) -> dict:
    nat = p.df.groupby(p.date)[p.channels].sum().sort_index()
    dates, found, said = [str(d)[:10] for d in nat.index], [], []
    for ch in p.channels:
        v = nat[ch].to_numpy(float)
        on = v > 0
        weeks = np.flatnonzero(on)
        if ch in named or not len(weeks):
            continue
        longest = max((k for _, k in _pauses(on)), default=0)
        usual = np.median(v[weeks])
        for what, off, near in (("start", int(weeks[0]), weeks[:NEAR_WEEKS]),
                                ("stop", int(len(v) - 1 - weeks[-1]), weeks[-NEAR_WEEKS:])):
            if off < EDGE_WEEKS or off <= TIMES_A_PAUSE * longest or v[near].mean() < EDGE_LEVEL * usual:
                continue
            day = dates[weeks[0] if what == "start" else weeks[-1]]
            found.append({"channel": ch, "what": what, "week": day, "weeks_without_spend": off})
            said.append(f"{label(ch)} starts abruptly on {day}, after {off} weeks with no spend. If it ran before then, "
                        "add the missing spend; if it was new, its return rests on the weeks since." if what == "start"
                        else f"{label(ch)} stops abruptly after {day}, with {off} weeks of no spend to the end of the "
                             "file. If it kept running, add the missing spend; if it stopped, nothing needs changing.")
    if not found:
        return result("contents.starts_and_stops", "pass", "No channel starts or stops abruptly.")
    return result("contents.starts_and_stops", "warn", " ".join(said), found=found)


def units(p) -> dict:
    total, media = float(p.df[p.outcome].sum()), float(p.df[p.channels].sum().sum())
    kind = outcomes.kind(p.outcome) or p.kpi_kind
    times = total / media if media > 0 else np.nan
    name, clean = p.outcome, result("contents.units", "pass", f"{p.outcome} and media spend are of sizes that fit together.",
                                outcome_per_spend=times, kind=kind)
    if kind == "count":
        if not times > COUNT_HIGH:
            return clean
        finding = (f"{name} adds up to {_times(times)} for every 1 of media spend. Check whether {name} is money rather "
                   "than a count.")
    elif times < MONEY_LOW:
        finding = (f"{name} adds up to {_figure(total)} and media spend to {_figure(media)}, so the outcome is less than "
                   "the spend. " + (f"Check that both are in the same units, and that {name} is money rather than a count."
                                    if kind else f"If {name} is money, check that both are in the same units. If it is a "
                                                 "count, nothing needs changing."))
    elif times > MONEY_HIGH:
        finding = (f"{name} is {_times(times)} times the media spend. Check whether spend is in thousands, or holds clicks "
                   "or impressions.")
    else:
        return clean
    return result("contents.units", "warn", f"Units: {finding}", outcome_per_spend=times, kind=kind, outcome_total=total,
                  media_total=media)


def warnings(p, *, dark: dict, short_history: int, label) -> list[dict]:
    """The rules that only warn. ``dark``: the channels the long dark run
    warning names, which aren't named again."""
    return [spend(p), *([outcome(p, short_history)] if p.national else []), zero_runs(p, dark, label),
            starts_and_stops(p, dark, label), units(p)]
