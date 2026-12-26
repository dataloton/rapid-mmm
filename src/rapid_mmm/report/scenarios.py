"""Budget scenarios for the client report (report plan 5, 5a and 5b).

A scenario is a preset (a change in total spend and a band per channel)
plus, optionally, business constraints. Plans are allocated on the pooled
mean curves of the healthy engines and scored on every engine's draws, all
in currency per year (each export's period annualised by 52 / period_weeks).

- ``Pool``: the healthy engines' curves in annual units.
- ``parse_constraints``: the ``scenarios.constraints`` block of a run file,
  checked against the media detail and the weekly data. A config error
  (unknown channel, vendor or tag) stops the build with the valid names.
- ``allocate``: greedy marginal allocation from the floors, then pairwise
  rebalancing, keeping every constraint at every step.
- ``run_scenario``: the unconstrained optimum, the constrained plan, and
  the cost of the constraints, scored draw by draw. Constraints that can't
  all hold stop that scenario and name the conflict; none is relaxed.
- ``agreement``: each engine's own optimum compared channel by channel.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from ..errors import InternalError, UserFacingError, require_extra
from ..i18n import t
from ..regions import unknown_words
from ..results import quantile

# Fixed before any engine's optimum was computed (DECISIONS, 2026-12-12).
HOLD = 0.05          # a change within +-5% of current spend is "hold"
SIZE_FACTOR = 1.5    # engines' changes agree in size within this factor
TAIL = 0.05          # 90% ranges
STEPS = 1000         # greedy step = total / STEPS
EPS = 1e-6

PRESETS = (
    {"key": "cut", "name": "Budget cut", "total_change": -0.20, "lo": 0.5, "hi": 1.0},
    {"key": "flat", "name": "Optimized flat", "total_change": 0.0, "lo": 0.7, "hi": 1.3},
    {"key": "best", "name": "Best case", "total_change": 0.20, "lo": 1.0, "hi": 1.5},
)


class ScenarioConfigError(UserFacingError, ValueError):
    """A constraint the run file can't mean: the build stops and says why."""


def _named(p: dict) -> dict:
    """A copy of a preset, a standard one with its name in the report's
    language; a name the run file chose stays as written."""
    standard = any(p["key"] == q["key"] and p["name"] == q["name"] for q in PRESETS)
    return {**p, "name": t(f"scen.{p['key']}")} if standard else dict(p)


def presets(spec) -> list[dict]:
    if spec in (None, "default"):
        return [_named(p) for p in PRESETS]
    out = []
    for p in spec:
        missing = {"key", "name", "total_change", "lo", "hi"} - set(p)
        if missing:
            raise ScenarioConfigError(
                what=f"scenario preset {p.get('name', p)} lacks {sorted(missing)}.",
                why="every preset in the run file needs key, name, total_change, lo and hi.",
                next_step=(f"add {', '.join(sorted(missing))} to that preset in the run file's scenarios, "
                           'or use "default" for the three standard presets.'))
        out.append(_named(p))
    return out


# ------------------------------------------------------------------ pool

@dataclass
class EngineCurves:
    key: str
    engine: str
    results: object          # MMMResults
    annual: float            # 52 / period_weeks (1 when the period length is unknown)

    def period(self, x: float) -> float:
        return x / self.annual


class Pool:
    """The healthy engines' curves, in currency per year. ``value`` is the
    mean across engines of each engine's point-curve revenue; ``deltas``
    gives each engine's draws of a plan's revenue change against today."""

    def __init__(self, engines: list[EngineCurves], channels: list[str]):
        self.engines = engines
        self.channels = list(channels)
        first = engines[0]
        self.current = {c: first.results.channels[c].spend * first.annual for c in self.channels}
        # The curves' data range: no engine is asked past its last curve point.
        self.cap = {c: min(e.results.channels[c].max_curve_spend * e.annual for e in engines)
                    for c in self.channels}
        self._synergy = any(e.results.interactions for e in engines)
        self._cur_draws = {}

    def _full(self, e: EngineCurves, plan: dict, draw=None) -> dict:
        cur = e.results._current_spend()
        return {**cur, **{c: e.period(plan[c]) for c in self.channels}}

    def channel_value(self, c: str, x: float) -> float:
        k = len(self.engines)
        return sum(e.annual * e.results.channels[c].predict(e.period(x)) for e in self.engines) / k

    def value(self, plan: dict) -> float:
        if self._synergy:
            k = len(self.engines)
            return sum(e.annual * e.results._total(self._full(e, plan)) for e in self.engines) / k
        return sum(self.channel_value(c, plan[c]) for c in self.channels)

    def gain(self, plan: dict, moves: dict) -> float:
        """Value change of moving some channels (``moves``: channel -> new spend)."""
        if self._synergy:
            return self.value({**plan, **moves}) - self.value(plan)
        return sum(self.channel_value(c, x) - self.channel_value(c, plan[c])
                   for c, x in moves.items())

    def deltas(self, plan: dict, base: dict | None = None) -> dict[str, list[float]]:
        """Each engine's draws of revenue(plan) - revenue(base), per year
        (base: today's spend). An engine without draws gives its point value."""
        out = {}
        for e in self.engines:
            r = e.results
            n = r.n_draws
            draws = range(n) if n else [None]
            p = self._full(e, plan)
            if base is None:
                key = e.key
                if key not in self._cur_draws:
                    cur = r._current_spend()
                    self._cur_draws[key] = [r._total(cur, d) for d in draws]
                b = self._cur_draws[key]
            else:
                bp = self._full(e, base)
                b = [r._total(bp, d) for d in draws]
            out[e.key] = [e.annual * (r._total(p, d) - b0) for d, b0 in zip(draws, b)]
        return out


def pooled(deltas: dict[str, list[float]]) -> dict:
    """Median and 90% range of draws pooled across engines, each engine
    weighted equally whatever its number of draws; each engine's median;
    and the weighted share of draws above zero.

    An engine without draws (one value, its point estimate) counts in the
    median but not in the 90% range or the share above zero: one point
    would narrow the range without saying so (v0.12). ``no_range`` names
    those engines; with no engine left, ``ci`` is None."""
    def weighted(groups):
        pts = []
        for vals in groups:
            w = 1 / (len(groups) * len(vals))
            pts += [(v, w) for v in vals]
        pts.sort()
        return pts

    def wq(pts, q):
        acc = 0.0
        for v, w in pts:
            acc += w
            if acc >= q - 1e-12:
                return v
        return pts[-1][0]

    every = weighted(list(deltas.values()))
    ranged = [v for v in deltas.values() if len(v) > 1]
    rp = weighted(ranged) if ranged else []
    return {"median": wq(every, 0.5), "ci": [wq(rp, TAIL), wq(rp, 1 - TAIL)] if rp else None,
            "by_engine": {key: quantile(v, 0.5) for key, v in deltas.items()},
            "share_positive": sum(w for v, w in rp if v > 0) if rp else None,
            "no_range": [key for key, v in deltas.items() if len(v) <= 1]}


# ------------------------------------------------------------ constraints

@dataclass
class Linear:
    """lo <= sum(coef[c] * x[c]) <= hi. Funnel shares are written in the
    homogeneous form sum((share_gc - bound) * x_c) >= 0, so they hold
    against whatever total is allocated."""
    name: str               # stable id, e.g. "region:atlantic:min"
    text: str               # for the slide
    coef: dict[str, float]
    lo: float | None = None
    hi: float | None = None
    reason: str = ""

    def level(self, x: dict) -> float:
        return sum(a * x[c] for c, a in self.coef.items())

    def holds(self, x: dict, tol: float) -> bool:
        v = self.level(x)
        return (self.lo is None or v >= self.lo - tol) and (self.hi is None or v <= self.hi + tol)


@dataclass
class Constraints:
    locked: dict = field(default_factory=dict)       # channel -> {"spend", "reason"}
    bounds: dict = field(default_factory=dict)       # channel -> {"min"?, "max"?, "reason"?}
    vendors: list = field(default_factory=list)      # {"column", "vendor", "min", "channel", "reason"}
    regions: dict = field(default_factory=dict)      # region -> {"min"?, "max"?}
    region_shares: dict = field(default_factory=dict)  # channel -> {region: share}
    groups: dict = field(default_factory=dict)       # group -> [tags]
    group_bounds: dict = field(default_factory=dict)  # group -> {"min"?, "max"?}
    funnel_shares: dict = field(default_factory=dict)  # channel -> {group: share}

    @property
    def uses_funnel(self) -> bool:
        return bool(self.group_bounds)

    def items(self) -> list[tuple[str, str]]:
        """Each constraint as (id, plain text), in the order the slides list them."""
        out = []
        for c, v in self.locked.items():
            out.append((f"locked:{c}", c))
        for c, b in self.bounds.items():
            for side in ("min", "max"):
                if side in b:
                    out.append((f"bound:{c}:{side}", c))
        for i, v in enumerate(self.vendors):
            out.append((f"vendor:{i}", v["channel"]))
        for r, b in self.regions.items():
            for side in ("min", "max"):
                if side in b:
                    out.append((f"region:{r}:{side}", r))
        for g, b in self.group_bounds.items():
            for side in ("min", "max"):
                if side in b:
                    out.append((f"group:{g}:{side}", g))
        return out

    def without(self, item: str) -> "Constraints":
        """A copy with one constraint (an ``items`` id) removed."""
        kind, *rest = item.split(":")
        c = Constraints(dict(self.locked), {k: dict(v) for k, v in self.bounds.items()},
                        list(self.vendors), {k: dict(v) for k, v in self.regions.items()},
                        self.region_shares, self.groups,
                        {k: dict(v) for k, v in self.group_bounds.items()}, self.funnel_shares)
        if kind == "locked":
            del c.locked[rest[0]]
        elif kind == "bound":
            del c.bounds[rest[0]][rest[1]]
        elif kind == "vendor":
            del c.vendors[int(rest[0])]
        elif kind == "region":
            del c.regions[rest[0]][rest[1]]
        elif kind == "group":
            del c.group_bounds[rest[0]][rest[1]]
        return c


def _num(v, what):
    if not isinstance(v, (int, float)) or isinstance(v, bool) or v < 0 or not math.isfinite(v):
        raise ScenarioConfigError(
            what=f"scenario constraint {what} is {v!r}.",
            why=f"{what} must be a non-negative number.",
            next_step=f"set {what} in the run file's scenarios.constraints to a number, 0 or more.")
    return float(v)


def _range(b: dict, what: str, share=False) -> dict:
    out = {}
    for k, v in b.items():
        if k == "reason":
            out[k] = str(v)
            continue
        if k not in ("min", "max"):
            raise ScenarioConfigError(
                what=f"{what}: unknown key {k!r}.",
                why="a range in scenarios.constraints takes only min, max and reason.",
                next_step=f"rename or remove {k!r} (use min, max, reason).")
        out[k] = _num(v, f"{what} {k}")
        if share and out[k] > 1:
            raise ScenarioConfigError(
                what=f"{what} {k} is {v!r}.",
                why=f"{what} {k} is a share between 0 and 1.",
                next_step="write it as a share, e.g. 0.25 for 25%.")
    if "min" in out and "max" in out and out["min"] > out["max"]:
        raise ScenarioConfigError(
            what=f"{what}: min {out['min']:,.0f} is above max {out['max']:,.0f}.",
            why="no spend can be at least the min and at most the max.",
            next_step=f"lower the min or raise the max for {what} in the run file.")
    return out


KNOWN = {"locked", "channel_bounds", "vendor_minimums", "region_totals", "funnel_groups",
         "group_shares"}


def parse_constraints(spec: dict | None, channels: list[str], media_detail=None,
                      media_columns: dict | None = None, region_shares: dict | None = None,
                      funnel_period=None) -> Constraints | None:
    """Read ``scenarios.constraints``. ``media_detail``: a DataFrame with
    channel_column, vendor, funnel and spend; ``media_columns``: media
    column -> model channel; ``region_shares``: channel -> {region: share}
    from the weekly data. Anything the run file can't mean raises
    ScenarioConfigError naming the valid choices."""
    if not spec:
        return None
    unknown = set(spec) - KNOWN
    if unknown:
        raise ScenarioConfigError(
            what=f"unknown constraint types {sorted(unknown)} in the run file's scenarios.constraints.",
            why="the report applies only the constraint types it knows.",
            next_step=f"rename or remove them; known: {', '.join(sorted(KNOWN))}.")
    known_ch = ", ".join(channels)

    def channel(c, where):
        if c not in channels:
            raise ScenarioConfigError(
                what=f"{where}: unknown channel {c!r}.",
                why="a constraint must name a channel the models have.",
                next_step=f"use one of the model channels. Channels: {known_ch}")
        return c

    out = Constraints()
    for c, v in (spec.get("locked") or {}).items():
        channel(c, "locked")
        if not isinstance(v, dict) or "spend" not in v:
            raise ScenarioConfigError(
                what=f"locked {c} has no spend.",
                why="a locked channel keeps a fixed spend, so the run file must give the amount.",
                next_step=f"write locked {c} as {{\"spend\": amount, \"reason\": ...}}.")
        out.locked[c] = {"spend": _num(v["spend"], f"locked {c} spend"),
                         "reason": str(v.get("reason", ""))}
    for c, b in (spec.get("channel_bounds") or {}).items():
        channel(c, "channel_bounds")
        out.bounds[c] = _range(b, f"channel_bounds {c}")
        if c in out.locked:
            raise ScenarioConfigError(
                what=f"{c} is locked and also has channel_bounds.",
                why="a locked channel's spend is fixed, so a range for it can't apply as well.",
                next_step=f"keep one: remove {c} from locked or from channel_bounds.")

    vend = spec.get("vendor_minimums") or []
    if vend:
        if media_detail is None:
            raise ScenarioConfigError(
                what="the run file sets vendor_minimums but has no media detail.",
                why="vendor_minimums need the media detail, which says which vendor buys each media column.",
                next_step="add the media detail file to the run file (run file: media_detail), "
                          "or remove vendor_minimums.")
        cols = sorted(media_detail["channel_column"].unique())
        for v in vend:
            col = v.get("column")
            if col not in cols:
                raise ScenarioConfigError(
                    what=f"vendor_minimums: unknown media column {col!r}.",
                    why="each vendor minimum names a media column in the media detail.",
                    next_step=f"use one of the media detail's columns. Columns: {', '.join(cols)}")
            names = sorted(media_detail.loc[media_detail["channel_column"] == col, "vendor"]
                           .dropna().unique())
            if v.get("vendor") not in names:
                raise ScenarioConfigError(
                    what=f"vendor_minimums: {v.get('vendor')!r} doesn't buy {col} in the media detail.",
                    why="a vendor minimum applies to a vendor that buys that media column.",
                    next_step=f"use a vendor from the media detail. Vendors for {col}: {', '.join(names)}")
            ch = (media_columns or {}).get(col)
            if ch is None:
                raise ScenarioConfigError(
                    what=f"vendor_minimums: media column {col} isn't mapped to a model channel.",
                    why="a vendor minimum limits a model channel, found through the run file's media_columns.",
                    next_step=f"map {col} to its model channel in the run file (run file: media_columns).")
            channel(ch, f"vendor_minimums ({col})")
            out.vendors.append({"column": col, "vendor": v["vendor"], "channel": ch,
                                "min": _num(v.get("min"), f"vendor minimum for {v['vendor']}"),
                                "reason": str(v.get("reason", ""))})

    regions = spec.get("region_totals") or {}
    if regions:
        if not region_shares:
            raise ScenarioConfigError(
                what="the run file sets region_totals, but the weekly data has no regional spend.",
                why="region_totals need regional spend in the weekly data to split each channel by region.",
                next_step="use weekly data with a region (geo) column, or remove region_totals.")
        known_r = sorted(next(iter(region_shares.values())))
        for r, b in regions.items():
            if r not in known_r:
                raise ScenarioConfigError(
                    what=f"region_totals: unknown region {unknown_words([r], known_r)}.",
                    why="each region total names a region in the weekly data.",
                    next_step=f"use one of the data's regions. Regions: {', '.join(known_r)}")
            out.regions[r] = _range(b, f"region_totals {r}")
        out.region_shares = region_shares

    groups = spec.get("funnel_groups")
    shares = spec.get("group_shares") or {}
    if shares and not groups:
        raise ScenarioConfigError(
            what="the run file sets group_shares without funnel_groups.",
            why="group_shares need funnel_groups (tag -> group mapping) to know which spend is in each group.",
            next_step="add funnel_groups to scenarios.constraints, mapping each group to its funnel tags, "
                      "or remove group_shares.")
    if groups:
        if media_detail is None:
            raise ScenarioConfigError(
                what="the run file sets funnel_groups but has no media detail.",
                why="funnel_groups need the media detail, which tags each line of spend with its funnel stage.",
                next_step="add the media detail file to the run file (run file: media_detail), "
                          "or remove funnel_groups.")
        tags = sorted(media_detail["funnel"].dropna().unique())
        seen = {}
        for g, ts in groups.items():
            for t in ts:
                if t not in tags:
                    raise ScenarioConfigError(
                        what=f"funnel_groups {g}: unknown tag {t!r}.",
                        why="each funnel group lists funnel tags from the media detail.",
                        next_step=f"use the media detail's tags. Tags: {', '.join(tags)}")
                if t in seen:
                    raise ScenarioConfigError(
                        what=f"funnel tag {t!r} is in both {seen[t]} and {g}.",
                        why="each funnel tag belongs to exactly one group.",
                        next_step=f"remove {t!r} from {seen[t]} or from {g}.")
                seen[t] = g
        unmapped = [t for t in tags if t not in seen]
        if unmapped:
            raise ScenarioConfigError(
                what=f"funnel tags not in any group: {', '.join(unmapped)}.",
                why="every funnel tag in the media detail must belong to one group, so all spend is counted.",
                next_step="add each of those tags to one of the funnel_groups.")
        for g, b in shares.items():
            if g not in groups:
                raise ScenarioConfigError(
                    what=f"group_shares: unknown group {g!r}.",
                    why="group_shares can limit only groups named in funnel_groups.",
                    next_step=f"use one of the funnel groups. Groups: {', '.join(groups)}")
            out.group_bounds[g] = _range(b, f"group_shares {g}", share=True)
        out.groups = {g: list(ts) for g, ts in groups.items()}
        out.funnel_shares = funnel_shares(media_detail, media_columns or {}, out.groups,
                                          channels, funnel_period)
    return out


def funnel_shares(md, media_columns: dict, groups: dict, channels: list[str],
                  period=None) -> dict:
    """Each model channel's historical spend share per funnel group, from
    the media detail (spend-weighted over ``period`` = (start, end) dates)."""
    df = md
    if period:
        d = df["date"].astype(str)
        df = df[(d >= period[0]) & (d <= period[1])]
    tag_group = {t: g for g, ts in groups.items() for t in ts}
    out = {}
    for c in channels:
        cols = [k for k, v in media_columns.items() if v == c]
        rows = df[df["channel_column"].isin(cols)]
        tot = float(rows["spend"].sum())
        if tot <= 0:
            raise ScenarioConfigError(
                what=f"{c} has no spend in the media detail.",
                why="funnel shares need every channel's spend in the media detail.",
                next_step=f"check media_columns in the run file maps a media column with spend to {c}.")
        by = rows.groupby(rows["funnel"].map(tag_group))["spend"].sum()
        out[c] = {g: float(by.get(g, 0.0)) / tot for g in groups}
    return out


def region_shares(weekly, config: dict, channels: list[str], period=None) -> dict:
    """Each channel's historical spend share per region, from the weekly
    data (``config``: the fit config's channel_columns and geo_column)."""
    geo = config.get("geo_column")
    if not geo or geo not in weekly:
        return {}
    col = {v: k for k, v in config["channel_columns"].items()}
    df = weekly
    if period:
        d = df[config.get("date_column", "date")].astype(str)
        df = df[(d >= period[0]) & (d <= period[1])]
    out = {}
    for c in channels:
        by = df.groupby(geo)[col[c]].sum()
        tot = float(by.sum())
        out[c] = {str(g): (float(v) / tot if tot else 0.0) for g, v in by.items()}
    return out


# ------------------------------------------------------------- the plans

def bounds(pool: Pool, preset: dict, cons: Constraints | None):
    """Per-channel floor and ceiling (currency a year), the total, the
    linear constraints, and any conflict found on a single channel."""
    cur = pool.current
    total = sum(cur.values()) * (1 + preset["total_change"])
    lo, hi, why = {}, {}, {}
    conflicts = []
    for c in pool.channels:
        lo[c] = cur[c] * preset["lo"]
        hi[c] = min(cur[c] * preset["hi"], pool.cap[c])
        why[c] = {"lo": "preset", "hi": "preset"}
    linear = []
    if cons:
        for c, b in cons.bounds.items():
            if "min" in b:
                lo[c], why[c]["lo"] = b["min"], "bound"
            if "max" in b:
                hi[c], why[c]["hi"] = b["max"], "bound"
            if "min" in b and "max" not in b and hi[c] < lo[c]:
                hi[c] = lo[c]   # a currency minimum overrides the preset's ceiling
            if "max" in b and "min" not in b and lo[c] > hi[c]:
                lo[c] = hi[c]   # and a currency maximum its floor
        floors = {}
        for v in cons.vendors:
            floors[v["channel"]] = floors.get(v["channel"], 0.0) + v["min"]
        for c, f in floors.items():
            if f > lo[c]:
                lo[c], why[c]["lo"] = f, "vendor"
                if hi[c] < f:
                    if why[c]["hi"] == "bound":
                        conflicts.append({"items": [f"bound:{c}:max"] + [
                            f"vendor:{i}" for i, v in enumerate(cons.vendors) if v["channel"] == c],
                            "amount": f - hi[c], "kind": "vendor_above_max", "channel": c,
                            "floor": f, "ceiling": hi[c]})
                    else:
                        hi[c] = f
        for c, v in cons.locked.items():
            lo[c] = hi[c] = v["spend"]
            why[c] = {"lo": "locked", "hi": "locked"}
        for r, b in cons.regions.items():
            coef = {c: cons.region_shares[c].get(r, 0.0) for c in pool.channels}
            for side in ("min", "max"):
                if side in b:
                    linear.append(Linear(f"region:{r}:{side}", r, coef,
                                         lo=b[side] if side == "min" else None,
                                         hi=b[side] if side == "max" else None))
        for g, b in cons.group_bounds.items():
            if "min" in b:
                linear.append(Linear(f"group:{g}:min", g, {
                    c: cons.funnel_shares[c][g] - b["min"] for c in pool.channels}, lo=0.0))
            if "max" in b:
                linear.append(Linear(f"group:{g}:max", g, {
                    c: cons.funnel_shares[c][g] - b["max"] for c in pool.channels}, hi=0.0))
    return lo, hi, total, linear, why, conflicts


def _lp(channels, lo, hi, total, linear, objective=None):
    """A point inside every constraint (minimising ``objective`` . x, or
    total spend), or None when none exists. Needs scipy (the report extra)."""
    require_extra("report", "The report's budget scenarios")
    from scipy.optimize import linprog

    n = len(channels)
    A, b = [[1.0] * n], [total]
    for L in linear:
        row = [L.coef.get(c, 0.0) for c in channels]
        if L.hi is not None:
            A.append(row)
            b.append(L.hi)
        if L.lo is not None:
            A.append([-v for v in row])
            b.append(-L.lo)
    c = objective or [1.0] * n
    res = linprog(c, A_ub=A, b_ub=b, bounds=[(lo[k], hi[k]) for k in channels], method="highs")
    if res.status != 0:
        return None
    return {k: min(max(float(v), lo[k]), hi[k]) for k, v in zip(channels, res.x)}


def _feasible(channels, lo, hi, total, linear) -> bool:
    if sum(lo.values()) > total + EPS * max(1.0, total):
        return False
    if any(lo[c] > hi[c] + EPS for c in channels):
        return False
    if not linear:
        return True
    return _lp(channels, lo, hi, total, linear) is not None


def conflict(pool: Pool, lo, hi, total, linear, why, cons: Constraints) -> dict:
    """Name the smallest set of constraints that can't hold together."""
    ch = pool.channels
    fixed = [c for c in ch if why[c]["lo"] in ("locked", "bound", "vendor")]
    if sum(lo.values()) > total + EPS * max(1.0, total):
        return {"kind": "floors_above_total", "total": total, "floors": sum(lo.values()),
                "amount": sum(lo.values()) - total,
                "items": [i for i, c in cons.items() if i.split(":")[0] in ("locked", "vendor")
                          or i.endswith(":min") and i.startswith("bound")],
                "channels": fixed}
    for L in linear:
        if not _feasible(ch, lo, hi, total, [L]):
            return {"kind": "linear_alone", "items": [L.name], "text": L.text}
    for i, a in enumerate(linear):
        for b in linear[i + 1:]:
            if not _feasible(ch, lo, hi, total, [a, b]):
                return {"kind": "linear_pair", "items": [a.name, b.name], "text": f"{a.text}, {b.text}"}
    return {"kind": "together", "items": [L.name for L in linear]}


def allocate(pool: Pool, lo: dict, hi: dict, total: float, linear: list[Linear],
             steps: int = STEPS) -> tuple[dict, float]:
    """The plan and the amount left unallocated. With linear constraints
    (regions, funnel groups) the greedy step isn't optimal (relaxing a
    constraint lowered revenue on business E), so plans are solved exactly
    on the greedy's own pieces (``allocate_lp``) whenever the pooled curves
    are concave on their bands, every plan alike so plans compare on one
    footing. Otherwise (a curve that isn't concave, or synergy terms) the
    greedy runs, and the result says so."""
    if not pool._synergy:
        out = allocate_lp(pool, lo, hi, total, linear, steps)
        if out is not None:
            return out
    return allocate_greedy(pool, lo, hi, total, linear, steps)


def _pieces(pool: Pool, c: str, lo: float, hi: float, step: float):
    """Grid points from lo to hi in steps and the pooled curve's slope on
    each piece; None when the slopes rise anywhere (not concave)."""
    n = max(1, math.ceil((hi - lo) / step - 1e-9))
    pts = [lo + (hi - lo) * i / n for i in range(n + 1)]
    vals = [pool.channel_value(c, x) for x in pts]
    lens = [b - a for a, b in zip(pts, pts[1:])]
    slopes = [(vals[i + 1] - vals[i]) / lens[i] if lens[i] > 0 else 0.0 for i in range(n)]
    scale = max([abs(s) for s in slopes] + [1e-12])
    if any(b > a + 1e-6 * scale for a, b in zip(slopes, slopes[1:])):
        return None
    return lens, slopes


def allocate_lp(pool: Pool, lo, hi, total, linear, steps=STEPS):
    """Maximise the pooled revenue, piecewise linear on the greedy's grid,
    under every constraint: an LP, exact on concave curves (each channel
    fills its pieces best first, as the greedy does). None when a curve
    isn't concave on its band."""
    require_extra("report", "The report's budget scenarios")
    from scipy.optimize import linprog

    ch = pool.channels
    step = max(total / steps, 1.0)
    cols, slope, ub = [], [], []
    for c in ch:
        p = _pieces(pool, c, lo[c], hi[c], step) if hi[c] > lo[c] + EPS else ([], [])
        if p is None:
            return None
        for ln, s in zip(*p):
            cols.append(c)
            slope.append(s)
            ub.append(ln)
    n = len(cols)
    base = dict(lo)
    A, b = [[1.0] * n], [total - sum(base.values())]
    for L in linear:
        row = [L.coef.get(c, 0.0) for c in cols]
        lev = L.level(base)
        if L.hi is not None:
            A.append(row)
            b.append(L.hi - lev)
        if L.lo is not None:
            A.append([-v for v in row])
            b.append(lev - L.lo)
    # Spend only where it earns (the greedy stops at a zero gain), unless a
    # constraint forces it: a tiny cost per unit breaks ties towards less.
    res = linprog([-s + 1e-12 for s in slope], A_ub=A, b_ub=b,
                  bounds=[(0, u) for u in ub], method="highs")
    if res.status != 0:
        return None
    plan = dict(base)
    for c, y in zip(cols, res.x):
        plan[c] += float(y)
    plan = {c: min(max(plan[c], lo[c]), hi[c]) for c in ch}
    return plan, max(total - sum(plan.values()), 0.0)


def allocate_greedy(pool: Pool, lo: dict, hi: dict, total: float, linear: list[Linear],
                    steps: int = STEPS) -> tuple[dict, float]:
    """Greedy marginal allocation on the pooled mean curves, then pairwise
    rebalancing, keeping every constraint at every step. Starts from the
    floors, or (with linear constraints) from the cheapest point inside
    them."""
    ch = pool.channels
    tol = EPS * max(1.0, total)
    plan = dict(lo)
    if linear:
        start = _lp(ch, lo, hi, total, linear)
        if start is None:
            raise InternalError("infeasible")
        plan = start

    def ok(x):
        return all(L.holds(x, tol) for L in linear)

    step = max(total / steps, 1.0)
    remaining = total - sum(plan.values())
    while remaining > tol:
        cands = []
        for c in ch:
            inc = min(step, remaining, hi[c] - plan[c])
            if inc <= tol:
                continue
            g = pool.gain(plan, {c: plan[c] + inc}) / inc
            if g > 1e-12:
                cands.append((-g, ch.index(c), c, inc))
        cands.sort()
        for _, _, c, inc in cands:
            x = {**plan, c: plan[c] + inc}
            if ok(x):
                plan, remaining = x, remaining - inc
                break
        else:
            break
    for s in (step, step / 5):
        for _ in range(20_000):
            best, best_gain = None, 1e-9
            for a in ch:
                for b in ch:
                    if a == b:
                        continue
                    amt = min(s, plan[a] - lo[a], hi[b] - plan[b])
                    if amt <= tol:
                        continue
                    mv = {a: plan[a] - amt, b: plan[b] + amt}
                    g = pool.gain(plan, mv)
                    if g > best_gain and ok({**plan, **mv}):
                        best, best_gain = mv, g
            if best is None:
                break
            plan = {**plan, **best}
    return plan, max(total - sum(plan.values()), 0.0)


def _plan_rows(pool: Pool, plan: dict, unalloc: float) -> dict:
    cur = pool.current
    return {"spend": plan, "total": sum(plan.values()), "unallocated": unalloc,
            "change": {c: plan[c] - cur[c] for c in pool.channels}}


def extrapolation(pool: Pool, plan: dict) -> dict:
    """Channels whose planned spend implies an average on-air week outside
    the weekly spend observed (the dashboard's rule, on the first engine
    that records the range)."""
    out = {}
    for c in pool.channels:
        for e in pool.engines:
            r = e.results
            if c in r.spend_range:
                f = r._extrapolation(c, r.channels[c].spend, e.period(plan[c]))
                if f:
                    out[c] = f["direction"]
                break
    return out


def run_scenario(pool: Pool, preset: dict, cons: Constraints | None, margin: float) -> dict:
    """One preset: the unconstrained optimum (the preset's own bands and the
    curves' range) and, with constraints, the constrained plan and the cost
    of the constraints, each scored on every engine's draws."""
    cur = pool.current
    lo, hi, total, _, _, _ = bounds(pool, preset, None)
    plan_u, un_u = allocate(pool, lo, hi, total, [])
    out = {"preset": preset, "current_total": sum(cur.values()), "total": total,
           "unconstrained": _scored(pool, plan_u, un_u, margin)}
    if not cons:
        return out
    lo, hi, total, linear, why, conflicts = bounds(pool, preset, cons)
    locked = sum(v["spend"] for v in cons.locked.values())
    cur_unlocked = sum(cur[c] for c in pool.channels if c not in cons.locked)
    out["locked_total"] = locked
    out["unlocked_change"] = ((total - locked) / cur_unlocked - 1) if cur_unlocked else None
    if conflicts:
        out["infeasible"] = conflicts[0]
        return out
    if not _feasible(pool.channels, lo, hi, total, linear):
        out["infeasible"] = conflict(pool, lo, hi, total, linear, why, cons)
        return out
    plan_c, un_c = allocate(pool, lo, hi, total, linear)
    out["constrained"] = _scored(pool, plan_c, un_c, margin)
    cost = pooled({k: [a - b for a, b in zip(u, c)] for (k, u), c in zip(
        pool.deltas(plan_u).items(), pool.deltas(plan_c).values())})
    out["cost"] = _with_profit(cost, margin, sum(plan_u.values()) - sum(plan_c.values()))
    step = total / STEPS
    binding = []
    for item, _ in cons.items():
        relaxed = cons.without(item)
        lo2, hi2, total2, lin2, _, conf2 = bounds(pool, preset, relaxed)
        if conf2 or not _feasible(pool.channels, lo2, hi2, total2, lin2):
            binding.append({"item": item, "cost": None, "note": "others still conflict"})
            continue
        plan_r, _ = allocate(pool, lo2, hi2, total2, lin2)
        if max(abs(plan_r[c] - plan_c[c]) for c in pool.channels) <= 2 * step:
            continue
        d = pooled({k: [a - b for a, b in zip(r, c)] for (k, r), c in zip(
            pool.deltas(plan_r).items(), pool.deltas(plan_c).values())})
        binding.append({"item": item, "widens": widens(pool, preset, cons, item),
                        "cost": _with_profit(d, margin,
                                             sum(plan_r.values()) - sum(plan_c.values()))})
    out["binding"] = binding
    return out


def widens(pool: Pool, preset: dict, cons: Constraints, item: str) -> bool:
    """Whether a constraint reaches outside the preset's band (currency
    bounds override the multipliers, and a lock can sit outside them).
    Removing such a constraint can lower revenue, so it is shown as
    widening the band, never as a negative cost."""
    kind, *rest = item.split(":")
    cur = pool.current
    if kind == "bound":
        c, side = rest
        v = cons.bounds[c][side]
        return v > cur[c] * preset["hi"] + EPS if side == "max" else v < cur[c] * preset["lo"] - EPS
    if kind == "locked":
        c = rest[0]
        v = cons.locked[c]["spend"]
        return v < cur[c] * preset["lo"] - EPS or v > cur[c] * preset["hi"] + EPS
    if kind == "vendor":
        c = cons.vendors[int(rest[0])]["channel"]
        floor = sum(v["min"] for v in cons.vendors if v["channel"] == c)
        return floor > cur[c] * preset["hi"] + EPS
    return False


def _profit_ci(rev: dict, margin: float, spend_change: float):
    """The profit range from the revenue range; None when no engine gives a range."""
    ci = rev["ci"]
    return None if ci is None else [margin * ci[0] - spend_change, margin * ci[1] - spend_change]


def _with_profit(rev: dict, margin: float, spend_change: float) -> dict:
    ci = rev["ci"]
    return {"revenue": rev, "profit": {
        "median": margin * rev["median"] - spend_change, "ci": _profit_ci(rev, margin, spend_change)},
        "measurable": ci is not None and (ci[0] > 0 or ci[1] < 0)}


def _scored(pool: Pool, plan: dict, unalloc: float, margin: float) -> dict:
    rows = _plan_rows(pool, plan, unalloc)
    rev = pooled(pool.deltas(plan))
    rows["revenue_change"] = rev
    rows["spend_change"] = rows["total"] - sum(pool.current.values())
    rows["profit_change"] = {
        "median": margin * rev["median"] - rows["spend_change"],
        "ci": _profit_ci(rev, margin, rows["spend_change"])}
    rows["extrapolation"] = extrapolation(pool, plan)
    return rows


@dataclass
class Scenarios:
    pool: Pool
    constraints: Constraints | None
    results: list[dict]
    agreement: dict | None
    annualised: bool         # False when an export has no period length (amounts per period)


def engines_of(inp) -> list[EngineCurves]:
    out = []
    for m in inp.models.values():
        pw = m.results.period_weeks
        out.append(EngineCurves(m.key, m.engine, m.results, 52 / pw if pw else 1.0))
    return out


def from_inputs(inp) -> Scenarios:
    """Every preset's plans for a report, and the engines' agreement on the
    allocation under "Optimized flat" (with the constraints, when set)."""
    engines = engines_of(inp)
    ch = inp.channels()
    pool = Pool(engines, ch)
    spec = inp.run.get("scenarios") or {}
    raw = spec.get("constraints")
    rs = {}
    if raw and raw.get("region_totals") and inp.weekly is not None and inp.config:
        rs = region_shares(inp.weekly, inp.config, ch, inp.period_dates())
    cons = parse_constraints(raw, ch, inp.media_detail, inp.run.get("media_columns"), rs,
                             inp.period_dates())
    ps = presets(spec.get("presets"))
    results = [run_scenario(pool, p, cons, inp.margin) for p in ps]
    flat = next((p for p in ps if p["key"] == "flat"), ps[0])
    agree = agreement(engines, ch, flat, cons, inp.margin) if len(engines) > 1 else None
    return Scenarios(pool, cons, results, agree,
                     all(m.results.period_weeks for m in inp.models.values()))


# --------------------------------------------------------------- agreement

def direction(change: float, current: float) -> str:
    if current > 0 and abs(change) <= HOLD * current:
        return "hold"
    return "up" if change > 0 else "down"


def verdict(changes: dict[str, float], current: float) -> str:
    """"agree": every engine moves the channel the same way (all holding
    counts) and the sizes are within SIZE_FACTOR; "same direction": only
    the direction matches; "disagree" otherwise (hold against a move too)."""
    dirs = {direction(v, current) for v in changes.values()}
    if len(dirs) > 1:
        return "disagree"
    if dirs == {"hold"}:
        return "agree"
    sizes = [abs(v) for v in changes.values()]
    return "agree" if max(sizes) <= SIZE_FACTOR * min(sizes) + 1e-9 else "same direction"


def agreement(engines: list[EngineCurves], channels: list[str], preset: dict,
              cons: Constraints | None, margin: float) -> dict:
    """Each engine's own optimum under the preset (and the constraints),
    compared per channel on direction, size and order, and each plan scored
    under every engine (report plan 5b; thresholds fixed beforehand)."""
    plans, pools = {}, {}
    for e in engines:
        p = Pool([e], channels)
        lo, hi, total, linear, why, conflicts = bounds(p, preset, cons)
        if conflicts or not _feasible(channels, lo, hi, total, linear):
            plans[e.key] = None
        else:
            plans[e.key], _ = allocate(p, lo, hi, total, linear)
        pools[e.key] = p
    live = [k for k, v in plans.items() if v is not None]
    cur = pools[engines[0].key].current
    rows = {}
    for c in channels:
        ch = {k: plans[k][c] - cur[c] for k in live}
        rows[c] = {"change": ch, "direction": {k: direction(v, cur[c]) for k, v in ch.items()},
                   "verdict": verdict(ch, cur[c]) if ch else None}
    for k in live:
        order = sorted(channels, key=lambda c: -(plans[k][c] - cur[c]))
        for i, c in enumerate(order):
            rows[c].setdefault("rank", {})[k] = i + 1
    cross = {}
    for k in live:
        for e in engines:
            d = pools[e.key].deltas(plans[k])[e.key]
            cross[(k, e.key)] = {"median": quantile(d, 0.5),
                                 "ci": [quantile(d, TAIL), quantile(d, 1 - TAIL)]}
    return {"preset": preset, "plans": plans, "current": cur, "channels": rows,
            "cross": cross, "engines": [e.key for e in engines], "infeasible":
            [k for k, v in plans.items() if v is None]}
