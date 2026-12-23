"""The scenario slides and the appendix (stage 1b): slide 13, the region
and channel slides, A1-A19, and A7b (do the engines agree on the
allocation?). Like ``business``, headlines come from named rules applied to
the numbers and grades; wording strength follows the grade; profit names
its margin. Jargon is allowed here (the appendix is for the analytics
team); a model that fails health is named by engine and failing check only,
never with a figure.
"""

from __future__ import annotations

import math
from statistics import median

from ..grades import CLIENT_ALSO_LABEL, CLIENT_SET_BY_LABEL, GRADE_WORDS, also_limited_by
from ..health_rules import rhat_text
from . import answers, fmt, rules
from .business import CHANNEL_COLOURS, ILLUSTRATIVE, Facts, _ynote, _years, _yshort, shown_lift

# v0.12: A14's rows carry example grade chips, and its data is creative-level,
# not the driver-contribution export the shared banner names.
ILLUSTRATIVE_CREATIVE = ("ILLUSTRATIVE LAYOUT · values and grades are examples, not this business · "
                         "real values need creative-level data")
from .data import ENGINE_COLOUR, ENGINE_LABEL, run_notes
from .model import Slide

PRESET_COLOUR = {"cut": "#B91C1C", "flat": "#0F766E", "best": "#2563EB"}
FUNNEL_NOTE = ("Funnel split: spend divided by each channel's historical funnel shares (media detail), "
               "not measured by the models.")
REGION_NOTE = ("Regional split: spend divided by each channel's historical regional shares (weekly data), "
               "not measured by the models.")
ONE_ENGINE_REGIONS = ("Regional figures come from {engine}, the one engine here that exports regions; its "
                      "regional effects are partially pooled toward each channel's national effect.")


# ------------------------------------------------------------------ helpers

def _scen(f: Facts):
    if not hasattr(f, "_scen"):
        from .scenarios import from_inputs
        f._scen = from_inputs(f.inp)
    return f._scen


def _hb(f: Facts):
    """The first healthy model that exports regions, or None."""
    for m in f.models:
        if m.results.geos:
            return m
    return None


def _ename(m) -> str:
    return ENGINE_LABEL.get(m.engine, m.engine)


def _per_year(f: Facts) -> str:
    return "/ year" if _scen(f).annualised else "/ period"


def _a_year(f: Facts) -> str:
    """"a year", or "over the period" when an export has no period length."""
    return "a year" if _scen(f).annualised else "over the period"


def _signed_money(v: float) -> str:
    s = fmt.compact(v)
    return s if s.startswith(fmt.MINUS) else f"+{s}"


def _range_text(ci) -> str:
    if ci is None:      # no engine gives a range (v0.12): never a point shown as one
        return "no range"
    return f"{_signed_money(ci[0])} to {_signed_money(ci[1])}"


def _tone(v: float) -> str | None:
    return "up" if v > 0 else "down" if v < 0 else None


def _item_text(f: Facts, cons, item: str) -> str:
    """A constraint id in words."""
    kind, *rest = item.split(":")
    if kind == "locked":
        v = cons.locked[rest[0]]
        return f"{f.lab(rest[0])} locked at {fmt.compact(v['spend'])}"
    if kind == "bound":
        c, side = rest
        return f"{f.lab(c)} {'at least' if side == 'min' else 'at most'} {fmt.compact(cons.bounds[c][side])}"
    if kind == "vendor":
        v = cons.vendors[int(rest[0])]
        return f"{v['vendor']} minimum of {fmt.compact(v['min'])} on {f.lab(v['channel'])}"
    if kind == "region":
        r, side = rest
        return (f"{f.inp.region_label(r)} {'at least' if side == 'min' else 'at most'} "
                f"{fmt.compact(cons.regions[r][side])}")
    if kind == "group":
        g, side = rest
        return f"{g} share {'at least' if side == 'min' else 'at most'} {fmt.pct(cons.group_bounds[g][side])}"
    return item


def _conflict_text(f: Facts, cons, conf: dict) -> str:
    items = [_item_text(f, cons, i) for i in conf.get("items", [])]
    if conf["kind"] == "floors_above_total":
        return (f"Can't be planned: locked spend and minimums add to {fmt.compact(conf['floors'])}, "
                f"{fmt.compact(conf['amount'])} above this scenario's {fmt.compact(conf['total'])}.")
    if conf["kind"] == "vendor_above_max":
        return (f"Can't be planned: {f.lab(conf['channel'])}'s vendor minimums add to "
                f"{fmt.compact(conf['floor'])}, above its maximum of {fmt.compact(conf['ceiling'])}.")
    if conf["kind"] == "linear_alone":
        return f"Can't be planned: {items[0]} can't be met within this scenario's budget and bands."
    return f"Can't be planned: {rules.join(items)} can't all be met within this scenario's budget and bands."


def _preset_sub(p: dict) -> str:
    t = p["total_change"]
    head = ("Same budget" if abs(t) < 1e-9 else
            f"{fmt.pct(abs(t))} {'less' if t < 0 else 'more'} budget")
    return (f"{head}; each channel kept between {fmt.index(p['lo'], 1)}× and {fmt.index(p['hi'], 1)}× of "
            "today's spend")


WIDENED = "widened by a constraint"


def in_band(change: float, preset: dict) -> bool:
    """Whether a spend change (plan / current - 1) lies inside the preset's band."""
    return preset["lo"] - 1 - 1e-9 <= change <= preset["hi"] - 1 + 1e-9


def widened_channels(cons, preset: dict, pool) -> set[str]:
    """Channels a constraint takes outside the preset's band (``widens``)."""
    from .scenarios import widens
    out = set()
    if not cons:
        return out
    for item, _ in cons.items():
        kind, *rest = item.split(":")
        if kind in ("locked", "bound", "vendor") and widens(pool, preset, cons, item):
            out.add(rest[0] if kind != "vendor" else cons.vendors[int(rest[0])]["channel"])
    return out


def _moves(f: Facts, cur: dict, plan: dict, extrap: dict, preset: dict, widened: set, n: int = 4):
    """The largest moves, each against ``cur`` (the spend of the plan's own
    scope). Returns the rows and their channel keys."""
    rows = []
    for c in f.channels:
        if cur[c] <= 0:
            continue
        ch = plan[c] / cur[c] - 1
        if abs(ch) < 0.005:
            continue
        flag = None
        if not in_band(ch, preset) and c in widened:
            flag = WIDENED
        elif f.grade[c] == "D":
            flag = "D: test first"
        elif f.grade[c] == rules.NOT_GRADED:          # v0.12: ungraded moves carried no flag
            flag = "not graded: test first"
        elif c in extrap:
            flag = "beyond observed spend"
        rows.append((abs(ch), c, ch, flag))
    rows.sort(key=lambda r: (-r[0], f.channels.index(r[1])))
    rows = rows[:n]
    return [[f.lab(c), fmt.change(ch), _tone(ch), flag] for _, c, ch, flag in rows], [r[1] for r in rows]


def _plan_of(r: dict) -> tuple[str, dict] | tuple[None, None]:
    if "constrained" in r:
        return "constrained", r["constrained"]
    if "infeasible" in r:
        return None, None
    return "unconstrained", r["unconstrained"]


def _card(f: Facts, r: dict, engines=True, pool=None, scope: str = "national") -> dict:
    """One scenario card; ``pool`` is the curves the plan was made on (the
    national pool unless given), so moves compare with that pool's spend.
    ``scope`` (national or a region key) and the move keys are recorded so
    a test can check every shown change against its own scope."""
    sc = _scen(f)
    pool = pool or sc.pool
    p = r["preset"]
    m = rules.margin_label(f.inp.margin)
    card = {"name": p["name"], "sub": _preset_sub(p), "colour": PRESET_COLOUR.get(p["key"], "#0B1F33"),
            "scope": scope, "preset_key": p["key"]}
    kind, plan = _plan_of(r)
    if plan is None:
        card["infeasible"] = _conflict_text(f, sc.constraints, r["infeasible"])
        return card
    py = _per_year(f)
    cur_total = r["current_total"]
    rev, prof = plan["revenue_change"], plan["profit_change"]
    card["kpis"] = [
        [f"Media budget {py}", fmt.compact(plan["total"]),
         f"{fmt.change(plan['total'] / cur_total - 1)} vs {fmt.compact(cur_total)}", None],
        [f"Revenue change {py}", _signed_money(rev["median"]), f"90%: {_range_text(rev['ci'])}",
         _tone(rev["median"])],
        [f"Profit change {m}", _signed_money(prof["median"]), _range_text(prof["ci"]), _tone(prof["median"])]]
    if engines and len(rev["by_engine"]) > 1:
        card["engines"] = [[_ename(f.inp.models[k]), _signed_money(v), ENGINE_COLOUR.get(f.inp.models[k].engine)]
                           for k, v in rev["by_engine"].items()]
    extra = []
    if kind == "constrained":
        if r.get("locked_total") and r.get("unlocked_change") is not None:
            extra.append(["Locked:", f"total {fmt.change(p['total_change'])}; unlocked "
                                     f"{fmt.change(r['unlocked_change'])} because "
                                     f"{fmt.compact(r['locked_total'])} is contracted", None])
        extra.append(["Constraints:", _cost_text(r).removeprefix("the constraints "), None])
    if extra:
        card["extra"] = extra
    wid = widened_channels(sc.constraints, p, pool) if kind == "constrained" else set()
    card["moves"], card["move_keys"] = _moves(f, pool.current, plan["spend"], plan["extrapolation"], p, wid)
    card["plan_kind"] = kind
    return card


def _cost_text(r: dict) -> str:
    cost = r["cost"]
    rev = cost["revenue"]
    effect = _range_text(rev["ci"] and [-rev["ci"][1], -rev["ci"][0]])   # the constraints' effect on revenue
    if rev["ci"] is None:
        return f"the constraints change revenue by {_signed_money(-rev['median'])}, a single estimate"
    if not cost["measurable"]:
        return f"the constraints have no measurable cost: they change revenue by {effect} (90% range)"
    if rev["median"] < 0:
        return f"the constraints widen the bands and add {fmt.compact(-rev['median'])} revenue ({effect})"
    return f"the constraints cost {fmt.compact(rev['median'])} revenue ({_range_text(rev['ci'])})"


def _robyn_note(f: Facts) -> list[str]:
    """Robyn's draws are its spread across candidate models, not a posterior
    (learnings: engines), so ranges that include them say so."""
    if any(m.engine == "robyn" for m in f.models):
        return ["Robyn's part of each range is the spread across its candidate models, not a measure of "
                "uncertainty, so the ranges show how much those models differ too."]
    return []


def _no_range_note(f: Facts) -> list[str]:
    """Models without draws count in the plans' middle values but not in
    their 90% ranges (scenarios.pooled), and the slide says so (v0.12)."""
    pts = [_ename(m) for m in f.point_only()]
    if not pts:
        return []
    one = len(pts) == 1
    return [f"{rules.join(pts)} {'gives' if one else 'give'} a single estimate, so "
            f"{'it counts' if one else 'they count'} in the middle values but not in the 90% ranges."]


def _footnotes_for(f: Facts) -> list[str]:
    sc = _scen(f)
    out = []
    if sc.constraints and sc.constraints.uses_funnel:
        out.append(FUNNEL_NOTE)
    if sc.constraints and sc.constraints.regions:
        out.append(REGION_NOTE)
    return out


# ------------------------------------------------------ slide 13: scenarios

def scenarios_overview(f: Facts) -> Slide:
    sc = _scen(f)
    m = rules.margin_label(f.inp.margin)
    cards = [_card(f, r) for r in sc.results]
    live = [(r, _plan_of(r)[1]) for r in sc.results if _plan_of(r)[1] is not None]
    if live:
        best_r, best = max(live, key=lambda t: t[1]["profit_change"]["median"])
        pos = [p for _, p in live if p["profit_change"]["median"] > 0]
        sure = [p for _, p in live if p["profit_change"]["ci"] and p["profit_change"]["ci"][0] > 0]
        n_out = len(sc.results) - len(live)
        if n_out:
            word = "each" if len(live) > 1 else "it"
            lead = (f"{fmt.count_word(n_out).capitalize()} of {fmt.count_word(len(sc.results))} scenarios can't be "
                    f"planned under the business constraints; {m} "
                    + (f"{word} raises profit" if len(sure) == len(live) else
                       f"{word} probably raises profit" if len(pos) == len(live) else
                       "not every plan raises profit"))
        elif len(sure) == len(live):
            lead = f"{m.capitalize()} every scenario raises profit"
        elif len(pos) == len(live):
            lead = f"{m.capitalize()} every scenario probably raises profit"
        else:
            lead = f"{m.capitalize()} not every scenario raises profit"
        moved = [c for c in f.channels if abs(best["spend"][c] / sc.pool.current[c] - 1) >= 0.05]
        weak = [c for c in moved if f.grade[c] in ("D", rules.NOT_GRADED)]
        money = f"{_signed_money(best['profit_change']['median'])} {_a_year(f)}"
        if n_out and len(live) == 1:
            verb = ("raises" if sure else "probably raises" if pos else "doesn't clearly raise")
            head = (f"{fmt.count_word(n_out).capitalize()} of {fmt.count_word(len(sc.results))} scenarios can't be "
                    f"planned under the business constraints; {m}, {best_r['preset']['name'].lower()}, the one that "
                    f"can, {verb} profit ({money})")
        else:
            head = f"{lead}; {best_r['preset']['name'].lower()} makes the most ({money})"
        if weak and len(weak) * 2 >= len(moved):
            # Each channel with its own grade (D or not graded), never one
            # word for several grades (0.12.1).
            n_d = sum(f.grade[c] == "D" for c in weak)
            named = (rules.join([f"{f.low(c)} {rules.grade_tag(f.grade[c])}" for c in weak]) if len(weak) <= 3
                     else rules.join([t for t in (
                         n_d and f"{fmt.count_word(n_d)} channel{'s' if n_d != 1 else ''} {rules.graded('D')}",
                         len(weak) - n_d and f"{fmt.count_word(len(weak) - n_d)} not graded") if t]))
            head += (f", but most of its moves are on {named}" if f.graded
                     else ", but the channels aren't graded yet, so test before moving money")
        head += "."
    else:
        head = "No scenario can be planned under the business constraints as set; each names the conflict."
    data = {"cards": cards}
    hb = _hb(f)
    n_more = 0
    if hb and not sc.constraints:
        geos = hb.results.list_geos()
        rev = {g: hb.results.for_geo(g).total_outcome for g in geos}
        if f.inp.weekly is not None:   # the region pages exist: list only regions that have one
            geos = region_split(f, rev)[0]
        top = set(sorted(geos, key=lambda g: (-rev[g], g))[:SLIDE13_REGIONS])
        shown = [g for g in geos if g in top]
        n_more = len(rev) - len(shown)
        if shown:
            data["table"] = _region_table(f, hb, shown)
    per = "Per year." if sc.annualised else "Over the period (an export gives no period length)."
    # v0.12 (wording approved 2026-12-14): Robyn's caveat rides in the first
    # note's brackets, so its own footnote doesn't push the region table
    # below the reference's 15 px.
    robyn = (" (for Robyn, the range shows how much its candidate models differ, not statistical "
             "uncertainty)") if _robyn_note(f) else ""
    notes = [f"{per} Plans are built on the average curve across {fmt.count_word(f.n)} models and "
             f"checked against each model's 90% range{robyn}. "
             + ("Moves graded D are flagged: test first." if f.graded else
                "The channels aren't graded, so every move is flagged: test first.")
             if f.n > 1 else f"{per} Plans are checked against the model's 90% range{robyn}."]
    if data.get("table"):
        notes.append(f"Regions: each region optimised on its own {_ename(hb)} curves.")
    if n_more:
        regs = f"region{'s' if n_more != 1 else ''}"
        if f.inp.weekly is not None:
            every = (f"The other {fmt.count_word(n_more)} {regs}" if data.get("table")
                     else fmt.all_count(n_more, "region").capitalize())   # never "All two" (v0.12.2)
            notes.append(f"{every} "
                         f"{'are' if n_more != 1 else 'is'} in the appendix, on a page of "
                         f"{'their' if n_more != 1 else 'its'} own or in the regional summary.")
        else:
            notes.append(f"{fmt.count_word(n_more).capitalize()} more {regs} not shown: the region pages "
                         "need the weekly data, which this report wasn't given.")
    if sc.constraints:
        notes.append("Plans follow the business constraints set for this report; A7 shows the unconstrained "
                     "optimum beside each.")
    return Slide("scenarios", "business", "BUDGET SCENARIOS · ALL REGIONS", head, "scenarios.most_profit",
                 data=data, footnotes=notes + _no_range_note(f) + _footnotes_for(f))


def _region_runs(f: Facts, hb):
    """Each region's preset plans on hb's regional curves (no business
    constraints: those apply to the national plan)."""
    if not hasattr(f, "_region_runs"):
        from .scenarios import EngineCurves, Pool, presets, run_scenario
        out = {}
        pw = hb.results.period_weeks
        for g in hb.results.list_geos():
            r = hb.results.for_geo(g)
            pool = Pool([EngineCurves(hb.key, hb.engine, r, 52 / pw if pw else 1.0)], f.channels)
            out[g] = (pool, [run_scenario(pool, p, None, f.inp.margin)
                             for p in presets((f.inp.run.get("scenarios") or {}).get("presets"))])
        f._region_runs = out
    return f._region_runs


def _region_table(f: Facts, hb, geos: list) -> dict:
    runs = {g: _region_runs(f, hb)[g] for g in geos}
    first = next(iter(runs.values()))[1]
    cols = [{"label": "Region", "w": 0.16}, {"label": f"Budget {_per_year(f)}", "w": 0.14}]
    cols += [{"label": f"{r['preset']['name']}: revenue {_per_year(f)}", "w": 0.70 / len(first)} for r in first]
    rows = []
    for g, (pool, res) in runs.items():
        cells = [{"t": f.inp.region_label(g), "bold": True}, {"t": fmt.compact(sum(pool.current.values()))}]
        for r in res:
            rc = r["unconstrained"]["revenue_change"]
            cells.append({"t": _signed_money(rc["median"]), "sub": _range_text(rc["ci"]),
                          "tone": _tone(rc["median"]), "bold": True})
        rows.append({"cells": cells, "geo": g})
    return {"columns": cols, "rows": rows}


SLIDE13_REGIONS = 4   # rows that fit under slide 13's cards at a readable size, ranges included


# ---------------------------------------------------------------- appendix

def divider(f: Facts) -> Slide:
    return Slide("divider", "appendix", "APPENDIX", "The detail behind the answers", "appendix.divider",
                 data={"sub": "Data, model health and method, for the analytics team."}, dark=True)


def breakdown(f: Facts) -> Slide:
    shares = [m.incremental / m.results.total_outcome for m in f.models]
    models = [{"name": _ename(m), "colour": ENGINE_COLOUR.get(m.engine, "#0B1F33"),
               "media": s, "media_text": f"Media {fmt.pct(s)}", "base_text": f"Base {fmt.pct(1 - s)}"}
              for m, s in zip(f.models, shares)]
    lo, hi = min(shares), max(shares)
    span = fmt.pct(lo) if fmt.pct(lo) == fmt.pct(hi) else f"{fmt.pct(lo)}{fmt.DASH}{fmt.pct(hi)}"
    verb = "the model puts" if f.n == 1 else "the models put"
    head = (f"Most revenue would happen without media; {verb} media's share at {span}." if hi < 0.5 else
            f"Media drives a large share of revenue: {verb} it at {span}.")
    hb = _hb(f)
    regions = []
    notes = ["Base = revenue the models attribute to everything except paid media: seasonality, price, "
             "promotion, availability, distribution, trend and brand. Shares use each model's total over "
             "the full period."]
    if hb:
        for g in hb.results.list_geos():
            r = hb.results.for_geo(g)
            inc = r._total(r._current_spend())
            regions.append([fmt.pct(inc / r.total_outcome), f.inp.region_label(g),
                            f"{fmt.compact(r.total_outcome)} revenue"])
        notes.append(ONE_ENGINE_REGIONS.format(engine=_ename(hb)))
    return Slide("breakdown", "appendix", "A1 · REVENUE BREAKDOWN", head, "a1.media_share_range",
                 data={"chart": "stacked_column_100", "models": models, "regions": regions,
                       "regions_title": f"Media share of revenue by region ({_ename(hb)})" if hb else ""},
                 footnotes=notes)


def _national_weekly(f: Facts):
    inp = f.inp
    cfg = inp.config
    w = inp.weekly
    date = cfg.get("date_column", "date")
    return w.groupby(date).sum(numeric_only=True).sort_index(), date


def seasonality(f: Facts) -> Slide | None:
    inp = f.inp
    if inp.weekly is None or not inp.config:
        return None
    w, cfg, yr, years = _years(f)
    if not years:
        return None
    nat, date = _national_weekly(f)
    target = cfg["target_column"]
    import pandas as pd
    lab = pd.Series(yr.values if hasattr(yr, "values") else yr, index=inp.weekly.index)
    per_date = inp.weekly.assign(_y=lab).groupby(date)["_y"].first()
    series, ymax, profiles = [], float(nat[target].max()) * 1.08, []
    cols = ["#94A3B8", "#0F766E", "#0B1F33", "#2563EB", "#DB2777"]
    for i, y in enumerate(years):
        vals = nat.loc[per_date[per_date == y].index, target].tolist()
        if len(vals) < 2:
            continue
        profiles.append(vals)
        series.append({"name": _yshort(y), "colour": cols[i % len(cols)],
                       "x": [k / 51 for k in range(len(vals))], "y": vals, "sw": 2.5})
    n = min(len(p) for p in profiles)
    mean = [sum(p[k] for p in profiles) / len(profiles) for k in range(n)]
    peak = max(range(n), key=lambda k: mean[k]) + 1

    def corr(a, b):
        ma, mb = sum(a) / len(a), sum(b) / len(b)
        sa = math.sqrt(sum((x - ma) ** 2 for x in a))
        sb = math.sqrt(sum((x - mb) ** 2 for x in b))
        return sum((x - ma) * (y - mb) for x, y in zip(a, b)) / (sa * sb) if sa and sb else 0.0
    rs = [corr(profiles[i][:n], profiles[j][:n]) for i in range(len(profiles)) for j in range(i + 1, len(profiles))]
    same = rs and min(rs) >= 0.8
    head = (f"Revenue follows the same yearly shape each year, peaking in week {peak}; the models remove "
            "this pattern before crediting media." if same else
            f"Revenue's yearly shape changes from year to year (peak in week {peak} on average), so the "
            "seasonal pattern is harder for the models to separate from media.")
    yt = _ticks(ymax)
    plot = {"chart": "line", "series": series, "ymax": ymax, "yticks": [[v, fmt.tick(v)] for v in yt],
            "xticks": [[k / 12 + 1 / 24, m] for k, m in enumerate(
                ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"])]}
    return Slide("lines", "appendix", "A2 · SEASONALITY", head, "a2.same_shape_and_peak",
                 data={"legend": [[s["name"], s["colour"]] for s in series], "plot": plot},
                 footnotes=[f"Weekly revenue, all regions, by year (correlation between years' shapes "
                            f"{fmt.index(min(rs), 2) if rs else 'n/a'} at the lowest)."] + _ynote(years))


def _ticks(hi: float, n: int = 4) -> list[float]:
    if hi <= 0:
        return [0.0]
    raw = hi / n
    mag = 10 ** math.floor(math.log10(raw))
    step = next(s * mag for s in (1, 2, 2.5, 5, 10) if s * mag >= raw)
    return [i * step for i in range(int(hi / step) + 1)]


def calendar(f: Facts) -> Slide | None:
    inp = f.inp
    if inp.weekly is None or not inp.config:
        return None
    nat, date = _national_weekly(f)
    col = {v: k for k, v in inp.config["channel_columns"].items()}
    dates = list(nat.index)
    cells, always, flighted = [], [], []
    for c in f.channels:
        v = nat[col[c]].tolist()
        pk = max(v) or 1.0
        cells.append([{"fill": _blend(x / pk)} for x in v])
        (always if all(x > 0 for x in v) else flighted).append(c)
    cols = [str(d)[:7] if i % 26 == 0 else "" for i, d in enumerate(dates)]
    if always and flighted:
        head = (f"{f.lows(always, cap=True, most=4)} {'is' if len(always) == 1 else 'are'} always on; "
                f"{f.lows(flighted, most=4)} run{'s' if len(flighted) == 1 else ''} in flights.")
    elif always:
        head = "Every channel is always on, so the models separate them only by how spend varies week to week."
    else:
        head = "Every channel runs in flights; weeks off air give the models clean comparisons."
    return Slide("heatmap", "appendix", "A3 · MEDIA CALENDAR", head, "a3.always_on_vs_flighted",
                 data={"chart": "heatmap", "rows": f.labs(f.channels), "cols": cols, "cells": cells,
                       "label_every": 26, "max_row_h": 44},
                 footnotes=["Each cell is one week; darker means more spend relative to that channel's own "
                            "peak week. National totals."])


def _blend(t: float) -> str:
    t = max(0.0, min(1.0, t))
    a, b = (0xF1, 0xF5, 0xF9), (0x0B, 0x1F, 0x33)
    return "#" + "".join(f"{round(x + (y - x) * t):02X}" for x, y in zip(a, b))


def _region_facts(f: Facts, hb):
    """Revenue, growth and spend per region from the weekly data, and
    hb's regional media share and return."""
    inp = f.inp
    cfg = inp.config
    w, _, yr, years = _years(f)
    geo = cfg.get("geo_column")
    target = cfg["target_column"]
    import pandas as pd
    ylab = pd.Series(yr.values if hasattr(yr, "values") else yr, index=w.index)
    by_year = w.assign(_y=ylab).groupby([geo, "_y"])[target].sum()
    out = {}
    tot_rev = 0.0
    for g in hb.results.list_geos():
        r = hb.results.for_geo(g)
        spend = sum(c.spend for c in r.channels.values())
        inc = r._total(r._current_spend())
        yrs = [float(by_year.get((g, y), 0.0)) for y in years]
        out[g] = {"revenue": r.total_outcome, "spend": spend, "media_share": inc / r.total_outcome,
                  "roi": inc / spend if spend else math.nan, "years": yrs, "r": r}
        tot_rev += r.total_outcome
    tot_sp = sum(v["spend"] for v in out.values())
    for v in out.values():
        v["rev_share"] = v["revenue"] / tot_rev
        v["spend_share"] = v["spend"] / tot_sp
    return out, years


def regions_compared(f: Facts) -> Slide | None:
    hb = _hb(f)
    if not hb or f.inp.weekly is None:
        return None
    rf, years = _region_facts(f, hb)
    best = max(rf, key=lambda g: rf[g]["roi"])
    worst = min(rf, key=lambda g: rf[g]["roi"])
    head = (f"{f.inp.region_label(best)} gets the most from each media dollar ({fmt.ratio(rf[best]['roi'])}); "
            f"{f.inp.region_label(worst)} the least ({fmt.ratio(rf[worst]['roi'])}).")
    gcol = f"Growth {_yshort(years[0])}–{_yshort(years[-1])}" if len(years) > 1 else "Growth"
    cols = [{"label": "Region", "w": 0.15}, {"label": "Revenue", "w": 0.12, "align": "end"},
            {"label": "Share", "w": 0.09, "align": "end"}, {"label": gcol, "w": 0.16, "align": "end"},
            {"label": "Media spend", "w": 0.13, "align": "end"},
            {"label": "Share of spend", "w": 0.12, "align": "end"},
            {"label": "Media share of revenue", "w": 0.13, "align": "end"},
            {"label": "Revenue per $1", "w": 0.10, "align": "end"}]
    rows = []
    for g, v in rf.items():
        gr = v["years"][-1] / v["years"][0] - 1 if len(v["years"]) > 1 and v["years"][0] else None
        rows.append({"cells": [{"t": f.inp.region_label(g), "bold": True}, {"t": fmt.compact(v["revenue"])},
                               {"t": fmt.pct(v["rev_share"])},
                               {"t": fmt.change(gr) if gr is not None else "", "tone": _tone(gr or 0)},
                               {"t": fmt.compact(v["spend"])}, {"t": fmt.pct(v["spend_share"])},
                               {"t": fmt.pct(v["media_share"])}, {"t": fmt.ratio(v["roi"]), "bold": True}]})
    return Slide("table", "appendix", "A4 · REGIONS COMPARED", head, "a4.best_and_worst_region",
                 data={"columns": cols, "rows": rows},
                 footnotes=[ONE_ENGINE_REGIONS.format(engine=_ename(hb)),
                            "Growth compares the first and last whole years."] + _ynote(years))


PANEL_REGIONS = 4   # A5 draws a panel per region in one row up to the reference's four; more go in a table


def regions_overview(f: Facts) -> Slide | None:
    hb = _hb(f)
    if not hb or f.inp.weekly is None:
        return None
    rf, years = _region_facts(f, hb)
    if len(years) < 2:
        return None
    growth = {g: v["years"][-1] / v["years"][0] - 1 for g, v in rf.items() if v["years"][0]}
    fastest = max(growth, key=growth.get)
    largest = max(rf, key=lambda g: rf[g]["revenue"])
    head = (f"{f.inp.region_label(fastest)} grew fastest; {f.inp.region_label(largest)} remains the largest "
            "region by revenue." if fastest != largest else
            f"{f.inp.region_label(largest)} is both the largest region and the fastest growing.")
    notes = ["Revenue by year from the weekly data."] + _ynote(years)
    if len(rf) > PANEL_REGIONS:
        # One panel per region sits in one row: past four, the bars have no
        # width (business D's 18 drew none), so the same figures go in a table.
        cols = [{"label": "Region", "w": 0.22}]
        cols += [{"label": _yshort(y), "w": 0.48 / len(years), "align": "end"} for y in years]
        cols += [{"label": "Change, year on year", "w": 0.30, "align": "end"}]
        rows = []
        for g, v in rf.items():
            steps = [b / a - 1 for a, b in zip(v["years"], v["years"][1:]) if a]
            rows.append({"cells": [{"t": f.inp.region_label(g), "bold": True}]
                         + [{"t": fmt.compact(x)} for x in v["years"]]
                         + [{"t": " then ".join(fmt.change(s) for s in steps),
                             "tone": _tone(steps[-1]) if steps else None}], "geo": g})
        return Slide("table", "appendix", "A5 · REGIONS", head, "a5.fastest_and_largest",
                     data={"columns": cols, "rows": rows}, footnotes=notes)
    panels = []
    for g, v in rf.items():
        steps = [fmt.change(b / a - 1) for a, b in zip(v["years"], v["years"][1:]) if a]
        panels.append({"title": f.inp.region_label(g), "lines": [" then ".join(steps)],
                       "bars": {"values": v["years"], "texts": [fmt.compact(x) for x in v["years"]],
                                "labels": [_yshort(y) for y in years]}})
    return Slide("panels", "appendix", "A5 · REGIONS", head, "a5.fastest_and_largest",
                 data={"chart": "column", "panels": panels, "cols": len(panels)}, footnotes=notes)


def _roi_fill(v: float, be: float) -> str:
    return "#BBF7D0" if v >= be else "#FEF3C7" if v >= 1 else "#FECACA"


def region_returns(f: Facts) -> Slide | None:
    hb = _hb(f)
    if not hb:
        return None
    geos = hb.results.list_geos()
    roi = {g: {c: hb.results.for_geo(g).channel_roi(c)["roi"] for c in f.channels} for g in geos}
    cells = [[{"t": fmt.ratio(roi[g][c]), "fill": _roi_fill(roi[g][c], f.be)} for g in geos] for c in f.channels]
    lead = [c for c in f.channels if all(roi[g][c] >= f.be for g in geos)]
    trail = [c for c in f.channels if all(roi[g][c] < 1 for g in geos)]
    parts = []
    if lead:
        parts.append(rules.grade_clause([(f.lab(c), f.grade[c]) for c in lead], ("clears", "clear"),
                                        "profit breakeven in every region"))
    if trail:
        parts.append(f"{f.lows(trail)} return{'s' if len(trail) == 1 else ''} less than $1 per $1 in every region")
    head = ("; ".join(parts) + ".") if parts else "No channel clears profit breakeven in every region."
    head = head[0].upper() + head[1:]
    return Slide("heatmap", "appendix", "A6 · RETURN BY REGION", head, "a6.every_region_pattern",
                 data={"chart": "heatmap", "rows": f.labs(f.channels),
                       "cols": [f.inp.region_label(g) for g in geos], "cells": cells,
                       "legend": [[f"above profit breakeven ({fmt.ratio(f.be)})", "#BBF7D0"],
                                  [f"between 1.0 and {fmt.ratio(f.be)}", "#FEF3C7"], ["below 1.0", "#FECACA"]],
                       "legend_note": f"Revenue per $1, {_ename(hb)} model"},
                 footnotes=[ONE_ENGINE_REGIONS.format(engine=_ename(hb)),
                            f"Profit breakeven {rules.margin_label(f.inp.margin)}."])


def region_slides(f: Facts) -> list[Slide]:
    hb = _hb(f)
    if not hb or f.inp.weekly is None:
        return []
    rf, years = _region_facts(f, hb)
    runs = _region_runs(f, hb)
    nat = hb.results
    nat_share = nat._total(nat._current_spend()) / nat.total_outcome
    nat_roi = {c: nat.channel_roi(c)["roi"] for c in f.channels}
    nat_total_roi = nat._total(nat._current_spend()) / sum(c.spend for c in nat.channels.values())
    cfg = f.inp.config
    geo, date, target = cfg.get("geo_column"), cfg.get("date_column", "date"), cfg["target_column"]
    paged, rest = region_split(f, {g: v["revenue"] for g, v in rf.items()})
    out = []
    for g in paged:
        v = rf[g]
        rl = f.inp.region_label(g)
        r = v["r"]
        roi = {c: r.channel_roi(c)["roi"] for c in f.channels}
        order = sorted(f.channels, key=lambda c: -roi[c])
        top, low = order[0], order[-1]
        head = (f"{rl}: media drives {fmt.pct(v['media_share'])} of revenue at {fmt.ratio(v['roi'])} per $1; "
                f"{rules.say(f.grade[top], f.low(top) + ' leads', f.low(top) + ' probably leads')} and "
                f"{f.low(low)} trails.")
        wk = f.inp.weekly[f.inp.weekly[geo] == g].sort_values(date)
        ys = wk[target].tolist()
        ymax = max(ys) * 1.1
        yrs = [str(d)[:4] for d in wk[date]]
        xt = [[i / max(len(ys) - 1, 1), y] for i, y in enumerate(yrs) if i == 0 or y != yrs[i - 1]]
        weekly = {"series": [{"name": rl, "colour": "#0F766E", "x": [i / max(len(ys) - 1, 1) for i in range(len(ys))],
                              "y": ys}], "ymax": ymax, "yticks": [[t, fmt.tick(t)] for t in _ticks(ymax, 3)],
                  "xticks": xt}
        tests = []
        for rec in f.inp.experiments:
            if g in (rec.get("geos") or {}).get("treatment", []):
                st = "set aside" if rec.get("exclude_from_calibration") else "used"
                lp = shown_lift(rec, f.inp.currency)
                names = rules.join(f.labs([rec["channel"]] if rec.get("channel") else rec.get("channels") or []))
                tests.append(f"{names} {rec['design_type'].replace('_', ' ')} from "
                             f"{rec['start_date']}: {lp['text'] if lp else 'no estimate'} ({st})")
        xmax = max(max(roi.values()), max(nat_roi.values()))
        cap = min(xmax, max(10.0, sorted(roi.values())[-2] * 1.4 if len(roi) > 1 else xmax))
        bars = {"rows": [{"label": f.lab(c), "chip": f.grade[c], "value": roi[c], "marker": nat_roi[c],
                          "text": fmt.ratio(roi[c]) + (" →" if roi[c] > cap else ""),
                          "colour": "#0F766E" if roi[c] >= f.be else "#94A3B8"} for c in order],
                "xmax": cap, "ref": [f.be, "profit breakeven"], "label_w": 230, "text_w": 70,
                "ticks": [[t, fmt.index(t, 0)] for t in _ticks(cap, 4)]}
        diffs = {c: roi[c] / nat_roi[c] - 1 for c in f.channels if nat_roi[c] > 0}
        hi_d = max(diffs, key=diffs.get)
        lo_d = min(diffs, key=diffs.get)
        strip = [["STRONGEST HERE", f"{f.lab(order[0])} and {f.low(order[1])} return most."],
                 ["WEAKEST HERE", f"{f.lab(order[-1])} and {f.low(order[-2])} return least."],
                 ["VERSUS NATIONAL", _vs_national(f, hi_d, diffs[hi_d]) + "; " + _vs_national(f, lo_d, diffs[lo_d], True)
                  + "."],
                 ["IMPLICATION", "Regional effects are partially pooled toward the national ones: test a "
                                 "regional split before planning it."]]
        kp = [["Revenue, whole period", fmt.compact(v["revenue"]), f"{fmt.pct(v['rev_share'])} of total"],
              ["Media spend", fmt.compact(v["spend"]), f"{fmt.pct(v['spend_share'])} of media"],
              ["Media share of revenue", fmt.pct(v["media_share"]), f"national {fmt.pct(nat_share)}"],
              ["Revenue per $1", fmt.ratio(v["roi"]), f"national {fmt.ratio(nat_total_roi)}"]]
        out.append(Slide("region", "appendix", f"REGION · {rl.upper()}", head, "region.leader_and_trailer",
                         data={"chart": "bar", "kpis": kp, "weekly": weekly, "weekly_title": "Weekly revenue",
                               "tests": tests, "bars": bars,
                               "bars_title": f"Revenue per $1 by channel in {rl} (bar) and nationally (tick)",
                               "strip": strip},
                         footnotes=[ONE_ENGINE_REGIONS.format(engine=_ename(hb)),
                                    f"Profit breakeven {fmt.ratio(f.be)} per $1 {rules.margin_label(f.inp.margin)}."]))
        out.append(_region_scenario(f, g, rl, runs[g]))
    out.extend(_other_regions(f, hb, rf, runs, rest, len(paged)))
    return out


def region_split(f: Facts, revenue: dict) -> tuple[list, list]:
    """The regions with their own pages (the run file's ``region_pages``
    largest by revenue, kept in the export's order as the reference has
    them) and the rest, largest first. ``revenue``: region -> revenue."""
    order = sorted(revenue, key=lambda g: (-revenue[g], g))
    n = f.inp.region_pages
    top = set(order[:n])
    return [g for g in revenue if g in top], order[n:]


OTHER_REGION_ROWS = 14   # rows per summary slide; more regions continue on another


def _other_regions(f: Facts, hb, rf: dict, runs: dict, rest: list, n_paged: int) -> list[Slide]:
    """One table for the regions without their own pages: the figures their
    pages would lead with, and each scenario's revenue change."""
    if not rest:
        return []
    first = runs[rest[0]][1]
    py = _per_year(f)
    cols = [{"label": "Region", "w": 0.16}, {"label": "Revenue", "w": 0.08, "align": "end"},
            {"label": "Media share of revenue", "w": 0.15, "align": "end"},
            {"label": "Revenue per $1", "w": 0.10, "align": "end"}]
    cols += [{"label": f"{r['preset']['name']}: revenue {py}", "w": 0.51 / len(first), "align": "end"}
             for r in first]
    rows = []
    for g in rest:
        v = rf[g]
        cells = [{"t": f.inp.region_label(g), "bold": True}, {"t": fmt.compact(v["revenue"])},
                 {"t": fmt.pct(v["media_share"])}, {"t": fmt.ratio(v["roi"]), "bold": True}]
        for r in runs[g][1]:
            rc = r["unconstrained"]["revenue_change"]
            cells.append({"t": _signed_money(rc["median"]), "sub": _range_text(rc["ci"]),
                          "tone": _tone(rc["median"])})
        rows.append({"cells": cells, "geo": g})
    share = sum(rf[g]["rev_share"] for g in rest)
    best = max(rest, key=lambda g: rf[g]["roi"])
    worst = min(rest, key=lambda g: rf[g]["roi"])
    n = len(rest)
    lead = (f"The other {fmt.count_word(n)} regions hold {fmt.pct(share)} of revenue" if n_paged else
            f"{fmt.all_count(n, 'region').capitalize()}, {fmt.pct(share)} of revenue")
    head = (f"{lead}; {f.inp.region_label(best)} gets the most from each media dollar "
            f"({fmt.ratio(rf[best]['roi'])}) and {f.inp.region_label(worst)} the least "
            f"({fmt.ratio(rf[worst]['roi'])})." if n > 1 else
            f"{lead}; it gets {fmt.ratio(rf[best]['roi'])} from each media dollar.")
    why = (f"The {fmt.count_word(n_paged)} largest regions by revenue have their own pages; the rest are summarised "
           "here, largest first." if n_paged else
           "No region has a page of its own in this report, so every region is summarised here, largest first.")
    notes = [why, f"Scenario columns: revenue change {_a_year(f)}, median (90% range), on {_ename(hb)}'s curves "
             "for each region with the presets' bands; business constraints apply to the national plan only.",
             ONE_ENGINE_REGIONS.format(engine=_ename(hb))]
    chunks = [rows[i:i + OTHER_REGION_ROWS] for i in range(0, len(rows), OTHER_REGION_ROWS)]
    out = []
    for k, part in enumerate(chunks):
        kick = "REGIONS · THE REST" if n_paged else "REGIONS · SUMMARY"
        if len(chunks) > 1:
            kick += f" · {k + 1} OF {len(chunks)}"
        out.append(Slide("table", "appendix", kick, head, "regions.rest_summary",
                         data={"columns": cols, "rows": part}, footnotes=notes))
    return out


def _vs_national(f: Facts, c: str, d: float, low: bool = False) -> str:
    name = f.low(c) if low else f.lab(c)
    if abs(d) < 0.005:
        return f"{name}'s return matches its national one"
    return f"{name}'s return is {fmt.pct(abs(d))} {'above' if d > 0 else 'below'} its national one"


def _region_scenario(f: Facts, g, rl, run) -> Slide:
    pool, res = run
    cards = [_card(f, r, engines=False, pool=pool, scope=g) for r in res]
    best = max(res, key=lambda r: r["unconstrained"]["profit_change"]["median"])
    flat = next((r for r in res if r["preset"]["key"] == "flat"), res[0])
    fr = flat["unconstrained"]["revenue_change"]["median"]
    head = (f"{rl}: rebalancing the same {fmt.compact(flat['current_total'])} {_a_year(f)} "
            f"{'adds' if fr >= 0 else 'loses'} {fmt.compact(abs(fr))} revenue; the most profitable option here is "
            f"{best['preset']['name'].lower()}.")
    cur = pool.current
    series = []
    for r in res:
        plan = r["unconstrained"]["spend"]
        series.append({"name": r["preset"]["name"], "colour": PRESET_COLOUR.get(r["preset"]["key"], "#0B1F33"),
                       "values": [plan[c] / cur[c] - 1 if cur[c] else 0.0 for c in f.channels],
                       "preset_key": r["preset"]["key"], "keys": list(f.channels)})
    vals = [v for s in series for v in s["values"]]
    lo, hi = min(-0.5, min(vals)), max(0.5, max(vals))
    ch = {"chart": "column", "categories": f.labs(f.channels), "series": series, "ymin": lo, "ymax": hi,
          "ticks": [[t, fmt.change(t)] for t in (-0.5, -0.25, 0, 0.25, 0.5) if lo <= t <= hi],
          "title": "Spend change by channel, each scenario"}
    return Slide("scenarios", "appendix", f"BUDGET SCENARIOS · {rl.upper()}", head, "region_scenario.flat_and_best",
                 data={"cards": cards, "changes": ch},
                 footnotes=[f"Per year, on {_ename(_hb(f))}'s curves for {rl}; business constraints apply to the "
                            f"national plan only. Profit {rules.margin_label(f.inp.margin)}."])


def scenarios_by_channel(f: Facts) -> Slide:
    sc = _scen(f)
    cur = sc.pool.current
    py = _per_year(f)
    cons = sc.constraints
    cols = [{"label": "Channel", "w": 0.17}, {"label": f"Today {py}", "w": 0.09, "align": "end"}]
    for r in sc.results:
        if cons:
            cols.append({"label": f"{r['preset']['name']} · free", "w": 0.105, "align": "end"})
            cols.append({"label": "· constrained", "w": 0.105, "align": "end"})
        else:
            cols.append({"label": r["preset"]["name"], "w": 0.63 / len(sc.results), "align": "end"})
    cols.append({"label": "Next $1 returns", "w": 0.11 if cons else 0.11, "align": "end"})
    tw = sum(c["w"] for c in cols)
    for c in cols:
        c["w"] /= tw

    def cell(r, kind, c):
        plan = r.get(kind)
        if plan is None:
            return {"t": "–", "tone": "muted"}
        ch = plan["spend"][c] / cur[c] - 1 if cur[c] else 0.0
        out = {"t": fmt.compact(plan["spend"][c]), "sub": fmt.change(ch),
               "tone": _tone(round(ch, 3)) if abs(ch) >= 0.005 else None,
               "scope": "national", "channel": c, "preset_key": r["preset"]["key"], "plan_kind": kind}
        if kind == "constrained" and not in_band(ch, r["preset"]) and c in widened[r["preset"]["key"]]:
            out["tag"] = ("widens", "#B45309")
            out["flag"] = WIDENED
        return out
    widened = {r["preset"]["key"]: widened_channels(cons, r["preset"], sc.pool) for r in sc.results}
    rows = []
    for c in f.channels:
        mr = [v for v in f.mroi[c] if v is not None]
        cells = [{"t": f.lab(c), "chip": f.grade[c], "bold": True}, {"t": fmt.compact(cur[c])}]
        for r in sc.results:
            cells.append(cell(r, "unconstrained", c))
            if cons:
                cells.append(cell(r, "constrained", c))
        cells.append({"t": fmt.ratio(median(mr)) if mr else "–"})
        rows.append({"cells": cells})
    tot = [{"t": "Total", "bold": True}, {"t": fmt.compact(sum(cur.values()))}]
    for r in sc.results:
        tot.append({"t": fmt.compact(r["unconstrained"]["total"])})
        if cons:
            p = r.get("constrained")
            tot.append({"t": fmt.compact(p["total"]) if p else "–"})
    tot.append({"t": ""})
    rows.append({"cells": tot, "total": True})
    flat = next((r for r in sc.results if r["preset"]["key"] == "flat"), sc.results[0])
    fp = (flat.get("constrained") if cons else None) or flat["unconstrained"]
    down = [c for c in f.channels if fp["spend"][c] < cur[c] * 0.95]
    up = [c for c in f.channels if fp["spend"][c] > cur[c] * 1.05]
    never_up = [c for c in down if all(
        (_plan_of(r)[1] is None) or _plan_of(r)[1]["spend"][c] <= cur[c] * 1.0001 for r in sc.results)]

    def names(cs):
        return f"{fmt.count_word(len(cs))} channels" if len(cs) > 4 else f.lows(cs)
    if not down and not up:
        head = "The flat plan keeps every channel within 5% of today's spend."
    else:
        src = names(down) or "no channel"
        if never_up and set(never_up) == set(down):
            src += ", which no scenario raises,"
        head = f"The flat plan moves money from {src} to {names(up) or 'no channel'}"
        weak = [c for c in up if f.grade[c] == "D"]
        ungraded = [c for c in up if f.grade[c] == rules.NOT_GRADED]     # v0.12: carried no flag
        if ungraded:
            head += (f"; {f.lows(ungraded)} {'isn' if len(ungraded) == 1 else 'aren'}'t graded yet: "
                     "test before moving")
        if weak:
            if len(weak) == 1:
                head += f"; {f.low(weak[0])} is {rules.graded('D')}: test before moving it"
            elif len(weak) == len(up):
                head += f"; all of them are {rules.graded('D')}: test before moving"
            else:
                head += (f"; {fmt.count_word(len(weak))} of the {fmt.count_word(len(up))} are {rules.graded('D')}: "
                         "test before moving")
        head += "."
    below = []
    if cons:
        for r in sc.results:
            name = r["preset"]["name"]
            if "infeasible" in r:
                below.append([f"{name}:", _conflict_text(f, cons, r["infeasible"])])
                continue
            parts = [_cost_text(r)]
            for b in r.get("binding", []):
                t = _item_text(f, cons, b["item"])
                if b["cost"] is None:
                    parts.append(f"{t} binds ({b['note']})")
                    continue
                rv = b["cost"]["revenue"]
                if b.get("widens"):
                    parts.append(f"{t} widens the band (adds {fmt.compact(abs(rv['median']))})")
                elif b["cost"]["measurable"]:
                    parts.append(f"{t} costs {fmt.compact(rv['median'])} ({_range_text(rv['ci'])})")
                else:
                    parts.append(f"{t} binds, no measurable cost")
            below.append([f"{name}:", "; ".join(parts) + "."])
    notes = ["Free = the preset's bands only; constrained = with the business constraints. Single "
             "constraints' costs come from relaxing each alone and don't add up to the total."
             if cons else
             "Each scenario keeps every channel within its band so no plan strays far from spend the data has seen."]
    notes.append(f"Costs are revenue {_a_year(f)}, checked against each model's 90% range; profit {rules.margin_label(f.inp.margin)} "
                 "is the margin times the revenue figure (spend is the same in both plans).")
    return Slide("table", "appendix", "A7 · SCENARIOS · ALL REGIONS, BY CHANNEL", head, "a7.where_money_moves",
                 data={"columns": cols, "rows": rows, "below": below, "size": 15},
                 footnotes=notes + _robyn_note(f) + _no_range_note(f) + _footnotes_for(f))


def engine_agreement(f: Facts) -> Slide | None:
    sc = _scen(f)
    a = sc.agreement
    if not a:
        return None
    live = [k for k in a["engines"] if k not in a["infeasible"]]
    if len(live) < 2:
        return None
    models = f.inp.models
    cols = [{"label": "Channel", "w": 0.16}]
    cols += [{"label": _ename(models[k]), "w": 0.13, "align": "end"} for k in live]
    cols += [{"label": "Verdict", "w": 0.14}, {"label": "Rank of money added", "w": 0.16, "align": "end"}]
    tw = sum(c["w"] for c in cols)
    for c in cols:
        c["w"] /= tw
    rows, counts = [], {"agree": 0, "same direction": 0, "disagree": 0}
    for c in f.channels:
        row = a["channels"][c]
        v = row["verdict"]
        counts[v] += 1
        cells = [{"t": f.lab(c), "chip": f.grade[c], "bold": True}]
        for k in live:
            d = row["direction"][k]
            cells.append({"t": _signed_money(row["change"][k]), "sub": d,
                          "tone": "up" if d == "up" else "down" if d == "down" else "muted"})
        cells.append({"t": v, "bold": True, "tone": "up" if v == "agree" else "down" if v == "disagree" else "warn"})
        cells.append({"t": " / ".join(str(row["rank"][k]) for k in live)})
        rows.append({"cells": cells})
    dis = [c for c in f.channels if a["channels"][c]["verdict"] == "disagree"]
    parts = []
    if counts["agree"]:
        parts.append(f"agree on {fmt.count_word(counts['agree'])} channel{'s' if counts['agree'] != 1 else ''}")
    if counts["same direction"]:
        parts.append(f"move {fmt.count_word(counts['same direction'])} the same way by different amounts")
    if counts["disagree"]:
        parts.append(f"disagree on {fmt.count_word(counts['disagree'])}"
                     + ("" if parts else f" channel{'s' if counts['disagree'] != 1 else ''}"))
    lead = "The engines " + rules.join(parts)
    if dis:
        big = max(dis, key=lambda c: max(a["channels"][c]["change"].values()) - min(a["channels"][c]["change"].values()))
        ch = a["channels"][big]["change"]
        kmax, kmin = max(ch, key=ch.get), min(ch, key=ch.get)
        tag = f" {rules.grade_tag('D')}" if f.grade[big] == "D" else ""   # beside the channel it is said of
        tail = (f"; the largest split is {f.low(big)}{tag}, where {_ename(models[kmax])} would "
                f"{'add' if ch[kmax] >= 0 else 'cut'} {fmt.compact(abs(ch[kmax]))} and {_ename(models[kmin])} "
                f"{'cut' if ch[kmin] < 0 else 'add'} {fmt.compact(abs(ch[kmin]))}")
        head = lead + tail + "."
    else:
        head = lead + "."
    side = [["Each plan scored under every engine", f"Revenue change {_a_year(f)}, median (90% range). Each row is one "
                                                     "engine's own optimum; columns score it."]]
    for k in live:
        parts = []
        for j in a["engines"]:
            x = a["cross"][(k, j)]
            parts.append(f"{_ename(models[j])} {_signed_money(x['median'])} ({_range_text(x['ci'])})")
        lose = [j for j in a["engines"] if a["cross"][(k, j)]["median"] < 0]
        tag = (" Loses under " + rules.join([_ename(models[j]) for j in lose]) + ".") if lose else ""
        side.append([f"{_ename(models[k])}'s plan", "; ".join(parts) + "." + tag])
    preset = a["preset"]["name"]
    notes = [f"Each engine's own optimum under \"{preset}\""
             + (" and the business constraints" if sc.constraints else "")
             + ". Direction: up, down, or hold (within ±5% of today's spend). Agree: same direction and sizes "
               "within a factor of 1.5; same direction: only the direction matches. Rank: where each engine puts "
               "the channel in its order of money added (1 = most)."]
    if a["infeasible"]:
        notes.append(f"No plan for {rules.join([_ename(models[k]) for k in a['infeasible']])}: the constraints "
                     "can't all be met on its curves.")
    return Slide("table", "appendix", "A7b · DO THE ENGINES AGREE ON THE ALLOCATION?", head,
                 "a7b.verdict_counts_and_largest_split",
                 data={"columns": cols, "rows": rows, "side": side, "table_w": 0.62, "size": 15},
                 footnotes=notes + _footnotes_for(f))


def revenue_by_channel(f: Facts) -> Slide:
    inc = {c: [m.channels[c].incremental for m in f.models] for c in f.channels}
    mid = {c: median(v) for c, v in inc.items()}
    order = sorted(f.channels, key=lambda c: -mid[c])
    big = f.largest()
    top = order[0]
    head = rules.say(f.grade[top], f"{f.lab(top)} drove the most revenue of any channel",
                     f"{f.lab(top)} probably drove the most revenue of any channel")
    if big != top:
        head += f"; {f.low(big)}, your largest budget, drove {fmt.compact(mid[big])} against {fmt.compact(mid[top])}."
    else:
        head += ", and it is also your largest budget."
    xmax = max(max(v) for v in inc.values()) * 1.05
    rows = [{"label": f.lab(c), "chip": f.grade[c], "value": mid[c],
             "lo": min(inc[c]) if f.n > 1 else None, "hi": max(inc[c]) if f.n > 1 else None,
             "text": fmt.money_range(min(inc[c]), max(inc[c])) if f.n > 1 else fmt.compact(mid[c]),
             "colour": "#0F766E"} for c in order]
    return Slide("hbars", "appendix", "A8 · REVENUE DRIVEN BY CHANNEL", head, "a8.top_vs_largest",
                 data={"chart": "range_rows", "panels": [{"rows": rows, "xmax": xmax, "label_w": 250, "text_w": 170,
                                                          "ticks": [[t, fmt.tick(t)] for t in _ticks(xmax)]}]},
                 footnotes=[("Bar: middle of the models. Whiskers: lowest to highest model. " if f.n > 1 else "")
                            + f"Revenue over the full {f.weeks or ''} weeks.".replace("full  weeks", "full period")])


def _media_channel(f: Facts):
    """media detail rows with their model channel, inside the period."""
    md = f.inp.media_detail
    mc = f.inp.run.get("media_columns")
    if md is None or not mc:
        return None
    df = md.assign(model_channel=md["channel_column"].map(mc))
    pd_ = f.inp.period_dates()
    if pd_:
        d = df["date"].astype(str)
        df = df[(d >= pd_[0]) & (d <= pd_[1])]
    return df[df["model_channel"].isin(f.channels)]


def funnel_view(f: Facts) -> Slide | None:
    df = _media_channel(f)
    if df is None or "funnel" not in df:
        return None
    tot = float(df["spend"].sum())
    panels = []
    rets = {}
    for tag in sorted(df["funnel"].dropna().unique(), key=lambda t: {"Upper": 0, "Mid": 1, "Lower": 2}.get(t, 9)):
        rows = df[df["funnel"] == tag]
        sp = rows.groupby("model_channel")["spend"].sum()
        s = float(sp.sum())
        ret = sum(f.roi_mid[c] * float(v) for c, v in sp.items()) / s
        imp = float(rows["impressions"].sum()) if "impressions" in rows else 0.0
        rets[tag] = ret
        panels.append({"title": f"{tag} funnel", "big": fmt.ratio(ret), "big_sub": "revenue per $1",
                       "lines": [f"{fmt.compact(s)} · {fmt.pct(s / tot)} of spend",
                                 f"CPM {fmt.ratio(s / imp * 1000)}" if imp else "",
                                 ", ".join(sorted(f.lab(c) for c in sp.index))]})
    lo, hi = min(rets.values()), max(rets.values())
    head = (f"Returns are similar at every funnel stage ({fmt.ratio_range(lo, hi)} per $1): each stage mixes "
            "strong and weak channels, so channel choice matters more than funnel split."
            if hi / lo < 1.25 else
            f"Returns differ by funnel stage ({fmt.ratio_range(lo, hi)} per $1), but each stage mixes channels, "
            "so the split follows the channels in it.")
    return Slide("panels", "appendix", "A9 · FUNNEL VIEW", head, "a9.stage_returns",
                 data={"panels": panels, "cols": len(panels), "height": 330},
                 footnotes=["Each funnel stage's return is the spend-weighted return of the channels in it (middle "
                            "model), using the funnel tags in the media detail file. Funnel returns are not "
                            "estimated separately by the models.", FUNNEL_NOTE])


# A deep dive's DATA line (v0.12 audit, item 37: it said "varies on its own"
# by default, beside grade text blaming the spend). Drafted for approval.
VARIES = "Its spend varies on its own, so the models can separate it."
LITTLE_VARIATION = "Its spend didn't change enough on its own for the models to separate it well."
UNMEASURED = "How much its spend varies on its own couldn't be measured from the data."
FEW_LEVELS = "It ran at too few spend levels to trace the shape of its curve."
NOT_CHECKED = "The data checks weren't part of this report, so how well its effect can be separated is unknown."


def _data_line(entry: dict, moves: str | None) -> str:
    """The DATA line from the channel's grades entry: the data part of its
    identifiability, the pairs it moves with, and whether its spend levels
    can trace a curve. Without grades it claims nothing."""
    if not entry:
        return NOT_CHECKED
    v = ((entry.get("components") or {}).get("identifiability") or {}).get("value") or {}
    if moves:
        text = f"Moves with {moves}: flight them apart to separate their effects."
    elif v.get("on_air_share") is None or v.get("within_geo_cv") is None:
        text = UNMEASURED
    elif v.get("data_part") in ("C", "D"):
        text = LITTLE_VARIATION
    else:
        text = VARIES
    if entry.get("curve_identifiable") is False:
        text += " " + FEW_LEVELS
    return text


def deep_dives(f: Facts) -> list[Slide]:
    inp = f.inp
    out = []
    n = len(f.channels)
    order = sorted(f.channels, key=lambda c: -f.spend[c])
    df = _media_channel(f)
    hb = _hb(f)
    cfg = inp.config or {}
    col = {v: k for k, v in (cfg.get("channel_columns") or {}).items()}
    nat = None
    if inp.weekly is not None and cfg:
        nat, date = _national_weekly(f)
    for i, c in enumerate(order, 1):
        g = f.grade[c]
        inc = [m.channels[c].incremental for m in f.models]
        rois = [(m, m.channels[c]) for m in f.models]
        lo, hi = f.roi_lo[c], f.roi_hi[c]
        if lo > f.be:
            perf = f"Clears profit breakeven ({fmt.ratio(f.be)}) in every model."
            verb = "above profit breakeven in every model"
        elif hi < 1:
            perf = "Doesn't earn back its cost in revenue in any model."
            verb = "below revenue breakeven in every model"
        elif hi < f.be:
            perf = (f"Earns back its cost in revenue in some models but not its profit "
                    f"{rules.margin_label(inp.margin)}.")
            verb = "below profit breakeven in every model"
        else:
            perf = "Clears profit breakeven in some models but not others."
            verb = "around profit breakeven"
        rng = fmt.ratio(lo) if f.n == 1 else fmt.ratio_range(lo, hi)
        head = f"{f.lab(c)} returns {rng} per $1, {verb}"
        # 0.12.1 (grades_wording.md): the grade in the four answers' words.
        head += f"; {GRADE_WORDS[g]} ({g})." if g in GRADE_WORDS else "."
        block = four_answers(f, c)
        mr = [v for v in f.mroi[c] if v is not None]
        nxt = median(mr) if mr else None
        weeks_on = levels = None
        if nat is not None:
            v = nat[col[c]]
            weeks_on = (int((v > 0).sum()), len(v))
        cs = ((hb.results.notes.get("curve_shape") or {}).get(c) if hb else None) or {}
        levels = cs.get("distinct_spend_levels")
        kpis = [["Spend, whole period", fmt.compact(f.spend[c]), f"{fmt.pct(f.share[c])} of media"],
                ["Revenue driven", fmt.money_range(min(inc), max(inc)) if f.n > 1 else fmt.compact(inc[0]),
                 f"range of the {fmt.count_word(f.n)} models" if f.n > 1 else "one model"],
                ["Next $1 returns", fmt.ratio(nxt) if nxt is not None else "–",
                 "middle of the models" if f.n > 1 else ""],
                ["Weeks on air", f"{weeks_on[0]} / {weeks_on[1]}" if weeks_on else "–",
                 f"{levels} distinct spend levels" if levels else ""]]
        by_model = [[_ename(m), f"{fmt.ratio(ch.roi)}" + (f" ({fmt.ratio_interval(*ch.roi_ci)})" if ch.roi_ci else ""),
                     ENGINE_COLOUR.get(m.engine, "#0B1F33")] for m, ch in rois]
        act = f.action(c)
        # Client wording: one sentence per reason (grades.CLIENT_WORDS).
        sb = [f.reason_words(c, r) for r in f.reasons(c)]
        also = [f.reason_words(c, r) for r in also_limited_by(inp.headline(c))]
        grade_text = " ".join(t for t in (
            "Not graded: this report has no evidence grade for this channel yet." if g == rules.NOT_GRADED else "",
            f"To raise the grade: {act.rstrip('.')}." if act else "",
            f"{CLIENT_SET_BY_LABEL}: {' '.join(sb)}" if sb else "",
            f"{CLIENT_ALSO_LABEL}: {' '.join(also)}" if also else "") if t)
        if block:
            # The four answers follow on their own page; the deep dive keeps
            # the grade, the first step and a pointer (grades written before
            # the four questions keep the paragraph above).
            step = " ".join(block["steps"][0]) if block["steps"] else ""
            grade_text = " ".join(t for t in (f"{block['words']} ({g}).", step,
                                              "The next page shows the four questions behind this grade.") if t)
        regions, regions_text = [], None
        if hb:
            rv = {geo: hb.results.for_geo(geo).channel_roi(c)["roi"] for geo in hb.results.list_geos()}
            if len(rv) <= 6:
                regions = [[inp.region_label(g_), fmt.ratio(v), _roi_fill(v, f.be)] for g_, v in rv.items()]
            else:   # too many tiles to read: the extremes in words
                hi_g, lo_g = max(rv, key=rv.get), min(rv, key=rv.get)
                regions_text = (f"Highest in {inp.region_label(hi_g)} ({fmt.ratio(rv[hi_g])}), lowest in "
                                f"{inp.region_label(lo_g)} ({fmt.ratio(rv[lo_g])}), across {len(rv)} regions.")
        weekly, wl = {"series": [], "ymax": 1, "yticks": [], "xticks": []}, []
        if inp.weekly is not None and cfg.get("geo_column"):
            w = inp.weekly.sort_values(cfg.get("date_column", "date"))
            geos = sorted(w[cfg["geo_column"]].unique())
            ymax = 0.0
            if len(geos) > 5:   # too many lines to read: the national total instead
                lines = [("All regions", w.groupby(cfg.get("date_column", "date"))[col[c]].sum().tolist())]
            else:
                lines = [(inp.region_label(geo), w[w[cfg["geo_column"]] == geo][col[c]].tolist()) for geo in geos]
            for k, (name, ys) in enumerate(lines):
                colour = CHANNEL_COLOURS[(k + 1) % len(CHANNEL_COLOURS)]
                ymax = max(ymax, max(ys))
                weekly["series"].append({"name": name, "colour": colour,
                                         "x": [j / max(len(ys) - 1, 1) for j in range(len(ys))], "y": ys,
                                         "sw": 1.2})
                wl.append([name, colour])
            ymax *= 1.1
            weekly.update(ymax=ymax or 1, yticks=[[t, fmt.tick(t)] for t in _ticks(ymax or 1, 3)])
        vend = None
        funnel = None
        if df is not None:
            rows = df[df["model_channel"] == c]
            tot = float(rows["spend"].sum())
            if tot and "vendor" in rows:
                bv = rows.groupby("vendor").agg(spend=("spend", "sum"), imp=("impressions", "sum"))
                bv = bv.sort_values("spend", ascending=False).head(4)
                vend = {"columns": [{"label": "Vendor", "w": 0.52}, {"label": "Share", "w": 0.22, "align": "end"},
                                    {"label": "CPM", "w": 0.26, "align": "end"}],
                        "rows": [{"cells": [{"t": str(vn)}, {"t": fmt.pct(float(r_.spend) / tot)},
                                            {"t": fmt.ratio(float(r_.spend) / float(r_.imp) * 1000) if r_.imp else "–"}]}
                                 for vn, r_ in bv.iterrows()]}
            if tot and "funnel" in rows:
                fs = rows.groupby("funnel")["spend"].sum() / tot
                funnel = "Funnel: " + " · ".join(f"{k} {fmt.pct(float(v))}" for k, v in fs.items())
        # response curve: each model's point curve, in the period's currency
        series = []
        xmax = ymax = 0.0
        for m in f.models:
            ch = m.channels[c]
            pts = ch and m.results.channels[c].response_curve
            if not pts:
                continue
            xmax = max(xmax, pts[-1][0])
            ymax = max(ymax, max(p[1] for p in pts))
            series.append((m, pts))
        curve = {"series": [], "ymax": ymax * 1.08 or 1, "xticks": [], "yticks": [], "today": 0.0, "today_label": ""}
        if series:
            curve["series"] = [{"name": _ename(m), "colour": ENGINE_COLOUR.get(m.engine, "#0B1F33"),
                                "x": [p[0] / xmax for p in pts], "y": [p[1] for p in pts], "sw": 2.2}
                               for m, pts in series]
            curve["yticks"] = [[t, fmt.tick(t)] for t in _ticks(ymax * 1.08, 3)]
            curve["xticks"] = [[t / xmax, fmt.tick(t)] for t in _ticks(xmax, 3)]
            curve["today"] = f.spend[c] / xmax
            curve["today_label"] = f"today {fmt.compact(f.spend[c])}"
        pairs = []
        for mg in ((inp.grades or {}).get("models") or {}).values():
            idv = (((mg.get("channels") or {}).get(c) or {}).get("components") or {}).get("identifiability") or {}
            pairs = (idv.get("value") or {}).get("pairs") or pairs
            if pairs:
                break
        avg = f.roi_mid[c]
        if nxt is None:
            sat = "No marginal return exported."
        elif nxt < avg / 2:
            sat = (f"The next dollar returns {fmt.ratio(nxt)}, under half the average {fmt.ratio(avg)}: spend is "
                   "well into diminishing returns.")
        elif nxt < avg:
            sat = f"The next dollar returns {fmt.ratio(nxt)} against an average of {fmt.ratio(avg)}: returns are flattening."
        else:
            sat = (f"The next dollar returns {fmt.ratio(nxt)}, at or above the average {fmt.ratio(avg)} (the models' "
                   "middles differ): room to grow.")
        if g in ("C", "D") and nxt is not None:
            sat = sat[:-1] + (f", but this channel is {rules.graded(g)}." if g == "D" else ", probably.")
        moves = (f.lows(pairs) if len(pairs) <= 3 else
                 f"{fmt.count_word(len(pairs))} channels, including {f.low(pairs[0])} and {f.low(pairs[1])}")
        data_txt = _data_line(f.channel_grades(c), moves if pairs else None)
        impl = {"A": "Use it to move budget.", "B": "Use it to move budget, within the bands.",
                "C": "Use to choose tests, not to move budget.",
                "D": "Test before acting on it."}.get(g, "Use to choose tests.")
        if block:
            impl = block["buying"]
        foot = [f"Profit breakeven: {fmt.ratio(f.be)} revenue per $1 {rules.margin_label(inp.margin)}."]
        if block:
            foot.append(answers.STANDING_LINE)
        out.append(Slide("deepdive", "appendix", f"CHANNEL DEEP DIVE · {i} OF {n}", head, "deepdive.range_and_grade",
                         data={"chart": "line_xy", "kpis": kpis, "by_model": by_model, "grade": g,
                               "grade_text": grade_text.strip(), "regions": regions, "weekly": weekly,
                               "regions_text": regions_text, "weekly_legend": wl,
                               "weekly_title": "Weekly spend by region" if len(wl) > 1 else "Weekly spend, all regions",
                               "vendors": vend, "funnel": funnel, "curve": curve,
                               "curve_note": f"Spend ({inp.currency + ', ' if inp.currency else ''}whole period) "
                                             "→ revenue driven, each model's "
                                             "mean curve.",
                               "strip": [["PERFORMANCE", perf], ["SATURATION", sat], ["DATA", data_txt],
                                         ["IMPLICATION", impl]]},
                         footnotes=foot))
        if block:
            out.append(answers_slide(block, f"CHANNEL DEEP DIVE · {i} OF {n} · THE GRADE"))
    return out


def four_answers(f: Facts, c: str) -> dict | None:
    """The channel's four answers in client words (report.answers), or None
    for a channel or grades file without them."""
    g = f.inp.grades or {}
    return answers.answer_block(f.inp.headline(c), g.get("models") or {}, channel=c, lab=f.lab(c),
                                low=f.low(c), lows=f.lows,
                                engine=grade_model_labels(g, {name: ENGINE_LABEL.get(m.engine, m.engine)
                                                              for name, m in f.inp.models.items()}),
                                limits_from=(g.get("buying_limits") or {}).get("from", "default"))


def grade_model_labels(grades: dict | None, run: dict[str, str]) -> dict[str, str]:
    """grades.json's model ids as the reader's engine names. The ids aren't
    always the run file's model names (business C grades "hb" for the run's
    "hb_tuned"), so match the graded export to a run model (``run``: name to
    label) by its folder's name, then fall back to the engine string
    grades.json records."""
    out = {}
    for mid, v in ((grades or {}).get("models") or {}).items():
        base = str(v.get("export") or "").replace("\\", "/").rstrip("/").rsplit("/", 1)[-1]
        hit = run.get(mid) or run.get(base) or next((lab for name, lab in run.items() if base.startswith(name)), None)
        if not hit:
            eng = str(v.get("engine") or "")
            hit = next((lab for key, lab in (("Meridian", "Meridian"), ("PyMC-Marketing", "PyMC-Marketing"),
                                             ("Robyn", "Robyn"), ("hb", "Hierarchical Bayesian"))
                        if key in eng), eng or mid)
        out[mid] = hit
    return out


def answers_slide(block: dict, kicker: str) -> Slide:
    """A deep dive's second page: the four questions, then the grade, the
    buying line and the next steps (approved 2026-12-21)."""
    cols = [{"label": "Question", "w": 0.19}, {"label": "Answer", "w": 0.23}, {"label": "What we found", "w": 0.36},
            {"label": "What would settle it", "w": 0.22}]
    rows = [{"cells": [{"t": r["question"], "bold": True, "wrap": True},
                       {"t": r["answer"], "chip": r["letter"], "wrap": True},
                       {"t": r["found"], "wrap": True}, {"t": r["fix"], "wrap": True}]}
            for r in block["rows"]]
    below = [[f"Grade {block['grade']}, {block['words']}.", block["buying"]], *block["steps"]]
    return Slide("table", "appendix", kicker, block["headline"], "deepdive.four_answers",
                 data={"columns": cols, "rows": rows, "size": 14, "below": below},
                 footnotes=[answers.STANDING_LINE, answers.LIMITS_NOTE])


def drivers(f: Facts) -> Slide:
    """A10: until the stage 2 driver export passes its validation, example
    values under the banner; the headline makes no claim about this business."""
    ex = [["Price", "−1.2", "−1.5 to −0.9", "A 1% price rise costs about 1.2% of revenue"],
          ["Promotion depth", "+0.6", "+0.3 to +0.9", "Each extra point of discount adds 0.6% of revenue"],
          ["On-shelf availability", "+1.4", "+1.0 to +1.8", "Each point of availability is worth 1.4% of revenue"],
          ["Distribution", "+0.5", "+0.1 to +0.9", "1% more stores carrying the product adds 0.5%"],
          ["Competitor media", "−0.08", "−0.15 to −0.01", "Doubling competitor spend costs about 5% of revenue"],
          ["Brand awareness", "+0.3", "+0.1 to +0.5", "Each awareness point adds 0.3% of revenue"]]
    cols = [{"label": "Driver", "w": 0.22}, {"label": "Effect", "w": 0.10, "align": "end"},
            {"label": "90% range", "w": 0.17, "align": "end"}, {"label": "What it means", "w": 0.51}]
    return Slide("table", "appendix", "A10 · PRICE, PROMOTION & AVAILABILITY",
                 "How price, promotion and availability will be shown once the driver export is validated.",
                 "a10.illustrative",
                 data={"columns": cols, "rows": [{"cells": [{"t": a, "bold": True}, {"t": b}, {"t": c},
                                                            {"t": d, "wrap": True}]} for a, b, c, d in ex]},
                 footnotes=["Effects will come from the same models that measure media, so media is credited only "
                            "after these drivers are accounted for. Each row will carry the agreement of the models, "
                            "as the channel grades do."],
                 banner=ILLUSTRATIVE)


def effectiveness(f: Facts) -> Slide | None:
    df = _media_channel(f)
    if df is None or "impressions" not in df:
        return None
    by = df.groupby("model_channel").agg(spend=("spend", "sum"), imp=("impressions", "sum"))
    cpm, rpm = {}, {}
    for c in f.channels:
        if c in by.index and by.loc[c, "imp"] > 0:
            cpm[c] = float(by.loc[c, "spend"]) / float(by.loc[c, "imp"]) * 1000
            rpm[c] = f.roi_mid[c] * cpm[c]
    order = [c for c in f.channels if c in cpm]
    if not order:
        return None
    dear = sorted(order, key=lambda c: -cpm[c])[:2]
    parts = []
    for c in dear:
        if f.roi_lo[c] > f.be:
            parts.append(f"{f.low(c)} earns its cost back")
        elif f.grade[c] in ("C", "D", rules.NOT_GRADED):
            parts.append(f"{f.low(c)}'s return is still unclear")
        else:
            parts.append(f"{f.low(c)} returns {fmt.ratio(f.roi_mid[c])} per $1")
    head = (f"{f.lows(dear, cap=True)} buy the most expensive impressions; " + " and ".join(parts) + ".")
    cx = max(cpm.values()) * 1.1
    rx = max(rpm.values()) * 1.1
    p1 = {"title": f"COST PER 1,000 IMPRESSIONS{fmt.unit(f.inp.currency)}",
          "rows": [{"label": f.lab(c), "value": cpm[c], "text": fmt.ratio(cpm[c]), "colour": "#94A3B8"} for c in order],
          "xmax": cx, "label_w": 190, "text_w": 70}
    p2 = {"title": "REVENUE PER 1,000 IMPRESSIONS (middle model)",
          "rows": [{"label": f.lab(c), "value": rpm[c], "text": fmt.ratio(rpm[c], 0), "colour": "#0F766E"} for c in order],
          "xmax": rx, "label_w": 190, "text_w": 70}
    return Slide("hbars", "appendix", "A11 · EFFECTIVENESS VS COST", head, "a11.dearest_impressions",
                 data={"chart": "range_rows", "panels": [p1, p2]},
                 footnotes=["Return per $1 = revenue per 1,000 impressions ÷ cost per 1,000 impressions: a channel "
                            "can lose return because it got pricier (left) or because each impression worked less "
                            "(right). Impressions from the media detail file; CRM counts messages sent."])


def vendors(f: Facts) -> Slide | None:
    df = _media_channel(f)
    if df is None or "vendor" not in df:
        return None
    tot = float(df["spend"].sum())
    by = (df.groupby(["vendor", "model_channel"]).agg(spend=("spend", "sum"), imp=("impressions", "sum"))
          .sort_values("spend", ascending=False))
    top = by.head(16)
    share = float(top["spend"].sum()) / tot
    n = by.shape[0]
    head = (f"{fmt.count_word(len(top)).capitalize()} of {n} vendor-channel buys carry {fmt.pct(share)} of spend; "
            "returns are measured by channel, so vendor choices should be tested, not ranked from these models.")
    cols = [{"label": "Vendor", "w": 0.27}, {"label": "Channel", "w": 0.22}, {"label": "Spend", "w": 0.12, "align": "end"},
            {"label": "Share of media", "w": 0.14, "align": "end"}, {"label": f"CPM{fmt.unit(f.inp.currency)}", "w": 0.13, "align": "end"},
            {"label": "Channel grade", "w": 0.12}]
    rows = []
    for (v, c), r in top.iterrows():
        rows.append({"cells": [{"t": str(v), "bold": True}, {"t": f.lab(c)}, {"t": fmt.compact(float(r.spend))},
                               {"t": fmt.pct(float(r.spend) / tot, 1)},
                               {"t": fmt.ratio(float(r.spend) / float(r.imp) * 1000) if r.imp else "–"},
                               {"t": "", "chip": f.grade[c]}]})
    return Slide("table", "appendix", "A12 · VENDORS", head, "a12.top_vendors_share",
                 data={"columns": cols, "rows": rows, "size": 14},
                 footnotes=["Spend over the whole period, from the media detail file."])


def creative_spend(f: Facts) -> Slide | None:
    df = _media_channel(f)
    if df is None or "message_theme" not in df:
        return None
    th = df.dropna(subset=["message_theme"])
    th = th[th["message_theme"].astype(str).str.len() > 0]
    if th.empty:
        return None
    by = th.groupby(["model_channel", "message_theme"])["spend"].sum().unstack(fill_value=0.0)
    themes = list(by.columns)
    cols = [{"label": "Channel", "w": 0.3}] + [{"label": str(t).replace("_", " ").capitalize(), "w": 0.7 / len(themes),
                                                "align": "end"} for t in themes]
    rows = []
    for c, r in by.iterrows():
        tot = float(r.sum())
        rows.append({"cells": [{"t": f.lab(c), "bold": True}] +
                     [{"t": fmt.compact(float(r[t])), "sub": fmt.pct(float(r[t]) / tot)} for t in themes]})
    names = rules.join([f.low(c) for c in by.index])
    head = (f"{' and '.join(str(t).replace('_', ' ') for t in themes).capitalize()} creative split the "
            f"{names} budgets; their separate returns need the creative-level export.")
    return Slide("table", "appendix", "A13 · CREATIVE & MESSAGE", head, "a13.theme_split",
                 data={"columns": cols, "rows": rows},
                 footnotes=["Spend by message theme from the media detail file. Rapid MMM's hierarchical engine can "
                            "estimate returns by creative; that export is stage 2 of this report."])


def creative_returns(f: Facts) -> Slide:
    rows = [{"label": "TV · brand story", "value": 2.4, "lo": 1.7, "hi": 3.2, "text": "2.4 (1.7–3.2)", "chip": "B",
             "colour": "#0F766E"},
            {"label": "TV · offer-led", "value": 1.9, "lo": 1.2, "hi": 2.7, "text": "1.9 (1.2–2.7)", "chip": "C",
             "colour": "#0F766E"},
            {"label": "Online video · brand story", "value": 1.5, "lo": 0.8, "hi": 2.3, "text": "1.5 (0.8–2.3)",
             "chip": "C", "colour": "#2563EB"},
            {"label": "Online video · offer-led", "value": 1.8, "lo": 0.9, "hi": 2.8, "text": "1.8 (0.9–2.8)",
             "chip": "C", "colour": "#2563EB"}]
    if not f.graded:        # v0.12: an ungraded deck shows no grade, not even an example one
        for r in rows:
            r["chip"] = rules.NOT_GRADED
    side = [["How it's built", "The hierarchical engine splits each channel by creative or message theme, sharing "
                               "strength across them."],
            ["Grades", "Each creative gets its own grade; creatives that always ran together are flagged, not ranked."],
            ["Use", "Shift weight between creatives within a channel before moving budget between channels."],
            ["Status", "The split model exists; its export to the report is stage 2, and these rows go live only "
                       "when it passes validation."]]
    return Slide("hbars", "appendix", "A14 · RETURNS BY CREATIVE",
                 "How returns by creative will be shown once the creative export is validated.", "a14.illustrative",
                 data={"chart": "range_rows", "panels": [{"rows": rows, "xmax": 4.0, "label_w": 300, "text_w": 130,
                                                          "ticks": [[t, fmt.index(t, 0)] for t in (0, 1, 2, 3, 4)]}],
                       "side": side},
                 banner=ILLUSTRATIVE_CREATIVE)


USED_AS_CHECK = ("Used in the grades only as a check on the models. It couldn't be used to adjust them, "
                 "so no model was adjusted to it.")
SET_ASIDE_TEXT = "Set aside in the registry; not used to adjust the models."


def register_entries(experiments: list[dict], readout_checks: dict | None,
                     grades: dict | None, currency: str | None = None) -> list[dict]:
    """The experiments register, one entry per registry record by start date:
    used as evidence or set aside, and why. Shared by A15 and the
    dashboard's Experiments tab, so both say the same."""
    rc = (readout_checks or {}).get("tests") or {}
    flag, graded, calibrated, refused = {}, set(), set(), set()
    for m in ((grades or {}).get("models") or {}).values():
        for ch in (m.get("channels") or {}).values():
            e = (ch.get("components") or {}).get("experiment") or {}
            for r in ((e.get("value") or {}).get("records") or []):
                flag[r["id"]] = r.get("readout_check")
                if r.get("level"):          # the grades gave it an experiment level
                    graded.add(r["id"])
                if r.get("used_in_calibration"):
                    calibrated.add(r["id"])
                if r.get("calibration_refused"):
                    refused.add(r["id"])
    out = []
    for r in sorted(experiments, key=lambda r: r.get("start_date", "")):
        lp = shown_lift(r, currency)
        ci = (lp or {}).get("ci") or [None, None]
        if r.get("exclude_from_calibration"):
            used = False
            bits = [SET_ASIDE_TEXT]
            if ci[0] is not None and ci[0] < 0 < ci[1]:
                bits.append("Its 90% range includes zero.")
            drift = (rc.get(r["id"]) or {}).get("pre_gap_drift_pct")
            if drift is not None:
                bits.append(f"The region drifted {fmt.signed_pct_points(drift, 2)} against the others before the test.")
            why = " ".join(bits)
        elif grades is None:
            # v0.12: with no grades nothing is used in them (it said "Used as
            # evidence in the grades"); the test isn't set aside either.
            used = None
            why = "Not graded: this report has no evidence grades yet, so the test isn't used as evidence."
        elif r["id"] in graded:
            used = True
            # v0.12: a test calibration refused (and no model was calibrated
            # on) said only "Used as evidence in the grades".
            why = (USED_AS_CHECK if r["id"] in refused - calibrated
                   else "Used as evidence in the grades.")
            if flag.get(r["id"]) in ("warn", "fail"):
                why += " Its readout is flagged for review, so it holds the channel's grade down."
        else:
            # v0.12: only a test the grades gave a level to is evidence; it said
            # "Used as evidence in the grades" for every record not set aside.
            used = False
            if not (r.get("lift") or r.get("interaction")):
                why = "Not used as evidence: the test hasn't been analysed yet."
            elif r.get("design_type") == "factorial":
                why = ("Not used as evidence: the grades read tests of one channel at a time, and this "
                       "test measures two together.")
            else:
                why = "Not used as evidence: the grades couldn't compare this test with the models."
        status = ("used" if used else "not graded" if used is None
                  else "set aside" if r.get("exclude_from_calibration") else "not used")
        out.append({"record": r, "used": used, "status": status, "why": why,
                    # v0.12: a missing estimate read "0.0%"; a record with no
                    # percentage shows its lift in money (audit item 39).
                    "lift_pct": lp["text"] if lp else "–",
                    "lift_pct_range": lp["range"].split(" range ", 1)[1] if lp and lp["range"] else ""})
    return out


def register(f: Facts) -> Slide | None:
    entries = register_entries(f.inp.experiments, f.inp.readout_checks, f.inp.grades, f.inp.currency)
    if not entries:
        return None
    cols = [{"label": "Test", "w": 0.20}, {"label": "Region", "w": 0.10}, {"label": "Start", "w": 0.12},
            {"label": "Lift (90% range)", "w": 0.15}, {"label": "Status", "w": 0.10}, {"label": "Why", "w": 0.33}]
    rows = []
    for e in entries:
        r = e["record"]
        geos = (r.get("geos") or {}).get("treatment", [])
        status, tone = {"used": ("USED", "up"), "not graded": ("NOT GRADED", None),
                        "set aside": ("SET ASIDE", "down"), "not used": ("NOT USED", None)}[e["status"]]
        names = rules.join(f.labs([r["channel"]] if r.get("channel") else r.get("channels") or []))
        rows.append({"cells": [{"t": f"{names} {r['design_type'].replace('_', ' ')}", "bold": True},
                               {"t": ", ".join(f.inp.region_label(g) for g in geos)},
                               {"t": r["start_date"], "sub": f"{r.get('weeks')} weeks"},
                               {"t": e["lift_pct"], "sub": e["lift_pct_range"]},
                               {"t": status, "tone": tone, "bold": True}, {"t": e["why"], "wrap": True}]})
    used = sum(e["status"] == "used" for e in entries)
    aside = sum(e["status"] == "set aside" for e in entries)
    unused = sum(e["status"] == "not used" for e in entries)
    recs = entries
    if f.inp.grades is None:
        head = (f"{fmt.count_word(len(recs)).capitalize()} test{'s' if len(recs) != 1 else ''} registered: "
                f"{fmt.count_word(aside)} set aside, and none used as evidence yet because the channels "
                "aren't graded.")
    else:
        head = (f"{fmt.count_word(len(recs)).capitalize()} test{'s' if len(recs) != 1 else ''} registered: "
                f"{fmt.count_word(used)} used as evidence"
                + (f", {fmt.count_word(aside)} set aside and {fmt.count_word(unused)} not used." if unused
                   else f" and {fmt.count_word(aside)} set aside."))
    return Slide("table", "appendix", "A15 · EXPERIMENTS REGISTER", head, "a15.used_and_set_aside",
                 data={"columns": cols, "rows": rows, "size": 15},
                 footnotes=[_register_footnote([e["record"] for e in entries], f.inp.readout_checks)])


def methods_read(record: dict) -> int:
    """How many methods read a test: the analysis's methods when the
    record was written from one, else the one its lift names."""
    return len(((record.get("analysis") or {}).get("methods")) or {}) or 1


def _register_footnote(records: list[dict], readout_checks: dict | None) -> str:
    """A15's footnote from the records: it said every test is read with two
    methods and checked for drift, and business E's records name one
    method (v0.12 audit, item 42). Drafted for approval."""
    n = len(records)
    two = sum(methods_read(r) >= 2 for r in records)
    rc = (readout_checks or {}).get("tests") or {}
    drift = sum((rc.get(r.get("id")) or {}).get("pre_gap_drift_pct") is not None for r in records)
    if two == n:
        read = "Every test is read with two methods."
    elif two == 0:
        read = ("Each test is read with the one method its record names." if n > 1
                else "The test is read with the one method its record names.")
    else:
        read = (f"{fmt.count_word(two).capitalize()} of {fmt.count_word(n)} tests {'is' if two == 1 else 'are'} "
                "read with two methods; the others with one.")
    if drift == n:
        checked = ("Every test is checked for regions drifting apart before it started." if n > 1
                   else "The test is checked for regions drifting apart before it started.")
    elif drift == 0:
        checked = "No test could be checked for regions drifting apart before it started."
    else:
        checked = (f"{fmt.count_word(drift).capitalize()} of {fmt.count_word(n)} tests "
                   f"{'is' if drift == 1 else 'are'} checked for regions drifting apart before "
                   f"{'it' if drift == 1 else 'they'} started.")
    return f"{read} {checked} A test set aside stays on record but never moves a model."


def _data_checks_head(f: Facts, first: dict) -> str:
    """A16's heading from every data limit the grades record, not only the
    pairs: it said "the data doesn't hold the grades back" on business C,
    whose search and TV curves are capped for too few spend levels (v0.12
    audit, item 38). Drafted for approval."""
    n = fmt.count_word(len(f.channels))
    if (f.inp.grades or {}).get("data_blocked"):
        return ("The data failed a basic check, so every grade is capped at D until the data are fixed "
                "and the models refitted.")
    pairs, little, few = [], [], []
    for c in f.channels:
        entry = (first.get("channels") or {}).get(c) or {}
        v = ((entry.get("components") or {}).get("identifiability") or {}).get("value") or {}
        if v.get("pairs"):
            pairs.append(c)
        elif v.get("data_part") in ("C", "D") or v.get("on_air_share") is None or v.get("within_geo_cv") is None:
            little.append(c)
        if entry.get("curve_identifiable") is False:
            few.append(c)
    held = [c for c in f.channels if c in pairs or c in little or c in few]
    if not held:
        return (f"None of the {n} channels is held back by its data: each varies on its own, at enough "
                "spend levels to trace a curve. Each channel's deep dive names what holds its grade.")
    parts = []
    if pairs:
        parts.append(f"{f.lows(pairs, cap=True)} {'moves' if len(pairs) == 1 else 'move'} with other channels")
    if little:
        parts.append(f"{f.lows(little, cap=not parts)}'s spend didn't vary enough on its own" if len(little) == 1
                     else f"{f.lows(little, cap=not parts)} didn't vary enough on their own")
    if few:
        parts.append(f"{f.lows(few, cap=not parts)} ran at too few spend levels to trace "
                     f"{'its curve' if len(few) == 1 else 'their curves'}")
    return (f"The data holds back {fmt.count_word(len(held))} of {n} channels: " + "; ".join(parts)
            + ". Tests or planned changes in spend would separate them.")


def data_checks(f: Facts) -> Slide | None:
    g = (f.inp.grades or {}).get("models") or {}
    if not g:
        return None
    first = next(iter(g.values()))
    cols = [{"label": "Channel", "w": 0.18}, {"label": "Weeks on air", "w": 0.12, "align": "end"},
            {"label": "Spend levels", "w": 0.11, "align": "end"}, {"label": "Variation (CV)", "w": 0.12, "align": "end"},
            {"label": "Runs in high-sales weeks", "w": 0.15}, {"label": "Moves with", "w": 0.24},
            {"label": "Grade", "w": 0.08}]
    hb = _hb(f)
    rows = []
    for c in f.channels:
        comp = ((first.get("channels") or {}).get(c) or {}).get("components") or {}
        idv = (comp.get("identifiability") or {}).get("value") or {}
        kb = [e.get("id") for e in ((comp.get("kb") or {}).get("value") or {}).get("entries") or []]
        cs = ((hb.results.notes.get("curve_shape") or {}).get(c) if hb else None) or {}
        share = idv.get("on_air_share")
        rows.append({"cells": [{"t": f.lab(c), "bold": True},
                               {"t": fmt.pct(share) if share is not None else "–"},
                               {"t": str(cs.get("distinct_spend_levels", "–"))},
                               {"t": fmt.index(idv["within_geo_cv"], 2) if idv.get("within_geo_cv") is not None else "–"},
                               {"t": "yes" if "flighted-channels-run-in-high-weeks" in kb else "no"},
                               {"t": ", ".join(f.lab(p) for p in idv.get("pairs") or []) or "–", "wrap": True},
                               {"t": "", "chip": f.grade[c]}]})
    head = _data_checks_head(f, first)
    return Slide("table", "appendix", "A16 · DATA CHECKS", head, "a16.pairs_explain_grades",
                 data={"columns": cols, "rows": rows, "size": 14},
                 footnotes=["Weeks on air and variation from the grades' check that the data can separate each "
                            "channel (within-region "
                            "coefficient of variation); spend levels from the hierarchical engine's curve-shape check. "
                            "Checks run before any model is fitted, so the grades can't be tuned after the fact."])


def _rhat_cell(engine: str, rh) -> str:
    """Robyn has no sampler, so R-hat doesn't apply to it; for a sampled
    model a missing R-hat is undefined, which fails the standard (v0.12)."""
    if engine == "robyn":
        return "not applicable"
    return rhat_text(rh) if rh is not None else "undefined"


def health(f: Facts) -> Slide:
    from ..health_rules import RHAT_PASS as PASS_R_HAT, RHAT_REVIEW as REVIEW_R_HAT
    inp = f.inp
    cols = [{"label": "Model", "w": 0.22}, {"label": "Status", "w": 0.10}, {"label": "Verdict", "w": 0.22},
            {"label": "Max R-hat", "w": 0.12, "align": "end"}, {"label": "Divergences", "w": 0.12, "align": "end"},
            {"label": "Media revenue per $1 (90%)", "w": 0.22, "align": "end"}]
    rows = []
    for m in f.models:
        h = inp.health.get(m.key) or {}
        rh = h.get("max_r_hat")
        verdict = {"PASS": "Healthy", "REVIEW": "Usable with caution"}.get(m.status, m.status.title())
        rows.append({"cells": [{"t": _ename(m), "bold": True}, {"t": m.status, "bold": True,
                                                                "tone": "up" if m.status == "PASS" else "warn"},
                               {"t": verdict}, {"t": _rhat_cell(m.engine, rh)},
                               {"t": str(h.get("divergences", "–"))},
                               {"t": fmt.ratio(m.roi) + (f" ({fmt.ratio_interval(*m.roi_ci)})" if m.roi_ci else "")}]})
    for key, lo in inp.left_out_health.items():
        h = lo["health"]
        st = lo.get("status", "FAIL")
        failing = [ck.get("name") for ck in (h.get("checks") or [])
                   if ck.get("status") == "FAIL" and ck.get("name")]
        rh = h.get("max_r_hat")
        rows.append({"muted": True, "cells": [
            {"t": f"{ENGINE_LABEL.get(lo['engine'], lo['engine'])} (another fit)", "bold": True},
            {"t": st, "tone": "down", "bold": True},
            {"t": ("Fails " + (rules.join([n.lower() for n in failing]) or "the standard")) if st == "FAIL"
             else "Health unknown: no diagnostics to judge"},
            {"t": _rhat_cell(lo["engine"], rh)},
            {"t": str(h.get("divergences", "–"))}, {"t": "left out, not shown"}]})
    n_ok = len(f.models)
    n_out = sum(lo.get("status", "FAIL") == "FAIL" for lo in inp.left_out_health.values())
    n_unknown = len(inp.left_out_health) - n_out
    n_pass = sum(m.status == "PASS" for m in f.models)
    if n_pass == n_ok:
        lead = (f"{fmt.count_word(n_ok).capitalize()} model{'s' if n_ok != 1 else ''} "
                f"pass{'' if n_ok != 1 else 'es'} the shared health standard")
    elif n_pass == 0:
        lead = (f"{fmt.count_word(n_ok).capitalize()} model{'s' if n_ok != 1 else ''} "
                f"{'are' if n_ok != 1 else 'is'} usable with caution under the shared health standard")
    else:
        lead = (f"{fmt.count_word(n_pass).capitalize()} of {fmt.count_word(n_ok)} models "
                f"pass{'es' if n_pass == 1 else ''} the shared health standard and the rest are usable with caution")
    if not n_unknown:
        head = lead + (f"; {fmt.count_word(n_out)} fail{'s' if n_out == 1 else ''} and "
                       f"{'is' if n_out == 1 else 'are'} left out of every number in this report." if n_out else ".")
    else:
        gone = [s for s in (f"{fmt.count_word(n_out)} fail{'s' if n_out == 1 else ''}" if n_out else "",
                            f"{fmt.count_word(n_unknown)} {'has' if n_unknown == 1 else 'have'} no health "
                            "checks to judge") if s]
        n_gone = n_out + n_unknown
        head = lead + (f"; {' and '.join(gone)}, so {'it is' if n_gone == 1 else 'they are'} left out of "
                       "every number in this report.")
    robyn_shown = any(m.engine == "robyn" for m in f.models) or any(
        lo["engine"] == "robyn" for lo in inp.left_out_health.values())
    return Slide("table", "appendix", "A17 · MODEL HEALTH", head, "a17.pass_and_left_out",
                 data={"columns": cols, "rows": rows},
                 footnotes=[f"Standard: R-hat ≤ {fmt.index(PASS_R_HAT, 2)} passes, ≤ {fmt.index(REVIEW_R_HAT, 2)} needs "
                            "review, above fails, and undefined R-hat fails the convergence check; divergences in "
                            "under 1% of the model's samples. A model that fails is never shown as a number, because a number on a page "
                            "gets quoted."
                            + (" Robyn doesn't sample, so R-hat doesn't apply to it." if robyn_shown else "")]
                 + f.robyn_note() + f.point_only_note())


def data_overview(f: Facts) -> Slide | None:
    inp = f.inp
    if inp.weekly is None or not inp.config:
        return None
    nat, date = _national_weekly(f)
    target = inp.config["target_column"]
    ys = nat[target].tolist()
    dates = [str(d)[:10] for d in nat.index]
    ymax = max(ys) * 1.08
    xt = []
    for i, d in enumerate(dates):
        if i == 0 or d[:4] != dates[i - 1][:4]:
            xt.append([i / max(len(ys) - 1, 1), d[:4]])
    plot = {"series": [{"name": "Revenue", "colour": "#0B1F33", "x": [i / max(len(ys) - 1, 1) for i in range(len(ys))],
                        "y": ys}], "ymax": ymax, "yticks": [[t, fmt.tick(t)] for t in _ticks(ymax, 3)], "xticks": xt}
    used = [r for r in inp.experiments if not r.get("exclude_from_calibration")]
    if used:
        r = used[0]
        a = next((i for i, d in enumerate(dates) if d >= r["start_date"]), None)
        b = next((i for i, d in enumerate(dates) if d > r["end_date"]), len(dates) - 1)
        if a is not None:
            plot["band"] = [a / max(len(ys) - 1, 1), b / max(len(ys) - 1, 1),
                            f"{f.lab(r['channel'])} test window"]
    geos = sorted(inp.weekly[inp.config["geo_column"]].unique()) if inp.config.get("geo_column") else []
    side = [[fmt.compact(sum(ys)), "total revenue"], [fmt.compact(f.total_spend), "media spend"],
            [str(len(f.channels)), "channels modelled"]]
    if geos:
        side.append([str(len(geos)), "regions: " + ", ".join(inp.region_label(g) for g in geos)])
    side.append([str(len(inp.experiments)), f"experiment{'s' if len(inp.experiments) != 1 else ''} registered, "
                                             f"{len(used)} used"])
    head = (f"{len(ys)} weeks of revenue" + (f" across {fmt.count_word(len(geos))} regions" if geos else "")
            + (f", with {fmt.count_word(len(used))} used test{'s' if len(used) != 1 else ''} inside the window."
               if used else "."))
    return Slide("lines", "appendix", "A18 · DATA", head, "a18.weeks_regions_tests",
                 data={"chart": "line", "plot": plot, "side": side},
                 footnotes=["Weekly revenue, all regions, from the data the models were fitted on."])


def glossary(f: Facts) -> Slide:
    eng = rules.join([_ename(m) for m in f.models])
    four = any(f.inp.headline(c).get("questions") for c in f.channels)
    panels = [
        {"title": f"{fmt.count_word(f.n).capitalize()} model{'s' if f.n != 1 else ''}",
         "lines": [f"{eng} fit the same data. Each makes different assumptions, so agreement means something."
                   if f.n > 1 else f"{eng} fits the data."]},
        {"title": "Health first", "lines": ["Every fit must pass one shared standard (R-hat, divergences, effective "
                                            "samples). A model that fails is left out of every number."]},
        # The four questions and the standing line only where a grade carries
        # them (an ungraded run, or grades from before 0.12.1, has none).
        {"title": "Evidence grades", "lines": ["A: Confident. B: Likely. C: Unclear. D: Unreliable. " + (
            "Each grade answers four questions: did the models pass their checks, can the data separate the "
            "channel, do the models agree, and has a test confirmed it. The weakest answer sets the grade. "
            if four else "") + "Grades are set by fixed rules, never by the analyst." + (
            " " + answers.STANDING_LINE if four else "")]},
        {"title": "Experiments", "lines": ["Tests are designed to a sizing bar before any spend, read with two methods, "
                                           "and fed back into the models only if they pass the checks."]},
        {"title": "Terms", "lines": [["Revenue per $1", "Revenue the channel drove ÷ what it cost, over the period."],
                                     ["Next $1 returns", "What one more dollar would bring at today's spend."],
                                     ["90% range", "The models give 9-in-10 odds the true value is inside it."],
                                     ["Profit breakeven", f"Revenue per $1 needed to cover the cost "
                                                          f"{rules.margin_label(f.inp.margin)} "
                                                          f"({fmt.ratio(f.be)} = 1 ÷ margin)."],
                                     ["Base", "Revenue the models attribute to everything except paid media."]]},
        {"title": "Scenarios", "lines": ["Plans are solved on the models' mean curves within each scenario's bands "
                                         "and the business constraints, then checked against each model's 90% range. Funnel and "
                                         "regional splits use historical shares, not model estimates."]}]
    # The run file's own notes on the data (business D: a region-week only
    # Meridian masks), as the dashboard's Overview shows them.
    chans = set().union(*(m.channels for m in f.inp.models.values())) if f.inp.models else set()
    notes = run_notes(f.inp.run, {c: f.lab(c) for c in chans})
    return Slide("panels", "appendix", "A19 · METHOD & GLOSSARY",
                 "How the numbers in this report were made, and what the terms mean.", "a19.fixed",
                 data={"panels": panels, "cols": 3},
                 footnotes=[f"Data note: {n}" for n in notes])


def build(f: Facts) -> tuple[list[Slide], list[str]]:
    """The appendix, in the reference's order (A7b after A7)."""
    out, notes = [], []

    def add(s, name):
        if s is None:
            notes.append(f"{name}: left out (its input isn't in the run file).")
        elif isinstance(s, list):
            if not s:
                notes.append(f"{name}: left out (no model exports regions or the weekly data is missing).")
            out.extend(s)
        else:
            out.append(s)
    add(divider(f), "divider")
    add(breakdown(f), "breakdown")
    add(seasonality(f), "seasonality")
    add(calendar(f), "calendar")
    add(regions_compared(f), "regions_compared")
    add(regions_overview(f), "regions_overview")
    add(region_returns(f), "region_returns")
    add(region_slides(f), "region_slides")
    add(scenarios_by_channel(f), "scenarios_by_channel")
    add(engine_agreement(f), "engine_agreement")
    add(revenue_by_channel(f), "revenue_by_channel")
    add(funnel_view(f), "funnel_view")
    add(deep_dives(f), "deep_dives")
    add(drivers(f), "drivers")
    add(effectiveness(f), "effectiveness")
    add(vendors(f), "vendors")
    add(creative_spend(f), "creative_spend")
    add(creative_returns(f), "creative_returns")
    add(register(f), "register")
    add(data_checks(f), "data_checks")
    add(health(f), "health")
    add(data_overview(f), "data_overview")
    add(glossary(f), "glossary")
    return out, notes
