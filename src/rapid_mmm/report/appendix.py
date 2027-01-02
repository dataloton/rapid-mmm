"""The scenario slides and the appendix (stage 1b): slide 13, the region
and channel slides, A1-A19, and A7b (do the engines agree on the
allocation?). Like ``business``, headlines come from named rules applied to
the numbers and grades; wording strength follows the grade; profit names
its margin. Jargon is allowed here (the appendix is for the analytics
team); a model that fails health is named by engine and failing check only,
never with a figure. The words are in the catalogue (``locales``).
"""

from __future__ import annotations

import math
from statistics import median

from .. import grades as grading_words
from .. import data_check, missing_weeks, regions
from ..evidence import unbeaten
from ..grades import also_limited_by
from ..i18n import capped, formats, has, join, sentence, seq, t
from ..known_text import known
from ..results import at_median
from . import answers, fmt, rules
from .business import CHANNEL_COLOURS, Facts, _ynote, _years, _yshort, shown_lift
from .data import ENGINE_COLOUR, ENGINE_LABEL, channel_spend, run_notes
from .draw_appendix import region_cards_fit, scenario_table_fits
from .model import Slide

PRESET_COLOUR = {"cut": "#B91C1C", "flat": "#0F766E", "best": "#2563EB"}

# Texts the tests name, read like constants in the active language.
FIXED = {"FUNNEL_NOTE": "note.funnel", "REGION_NOTE": "note.regions",
         "WIDENED": "scen.flag_widened", "SET_ASIDE_TEXT": "a15.set_aside",
         "USED_AS_CHECK": "a15.as_check", "VARIES": "dive.varies", "LITTLE_VARIATION": "dive.little_variation",
         "UNMEASURED": "dive.unmeasured", "FEW_LEVELS": "dive.few_levels", "NOT_CHECKED": "dive.not_checked"}


def __getattr__(name: str):
    if name not in FIXED:
        raise AttributeError(name)  # internal: Python's own "no such name"
    return t(FIXED[name])


# ------------------------------------------------------------------ helpers

def _scen(f: Facts):
    if not hasattr(f, "_scen"):
        from .scenarios import from_inputs
        f._scen = from_inputs(f.inp)
    return f._scen


def _hb(f: Facts):
    """The first healthy model that exports regions and has every channel,
    or None: a region's totals from one without a channel would leave out
    what that channel brought in (0.12.4)."""
    for m in f.whole:
        if m.results.geos:
            return m
    return None


def _regions_left_out(f: Facts) -> bool:
    """Whether models export regions and none of them has every channel."""
    return _hb(f) is None and any(m.results.geos for m in f.models)


def _spend_levels(f: Facts) -> dict:
    """Each channel's curve-shape check (its spend levels), from the model
    that exports regions; on one series, or when every such model lacks a
    channel, from the first that has the check."""
    m = _hb(f)
    if m is None and (f.inp.one_series or f.missing):
        m = next((x for x in f.models if x.results.notes.get("curve_shape")), None)
    return (m.results.notes.get("curve_shape") if m else None) or {}


def _ename(m) -> str:
    return ENGINE_LABEL.get(m.engine, m.engine)


def _yearly(f: Facts) -> bool:
    """Whether scenario figures are a year's: an export without a period
    length gives them over the period instead, and the texts say which."""
    return bool(_scen(f).annualised)


def _clauses(*parts) -> str:
    """Clauses of one sentence, before its full stop: "a; b"."""
    return seq(*parts, sep=formats()["clause_break"])


def _listed(items) -> str:
    """A plain list: "a, b, c"."""
    return seq(*items, sep=formats()["list"]["comma"])


def _then(changes) -> str:
    """Yearly changes in order: "+4% then −2%"."""
    return seq(*changes, sep=f" {t('context.then')} ")


def _sname(preset: dict) -> str:
    """A scenario's name mid-sentence."""
    return preset["name"].lower() if formats()["lower_names"] else preset["name"]


def design_name(design_type: str) -> str:
    """A kind of test, after its channel: "TV go dark"."""
    key = f"design.{design_type}"
    return t(key) if has(key) else design_type.replace("_", " ")


def _theme(theme) -> str:
    """A message theme mid-sentence: the data's own word unless the catalogue has it."""
    words = str(theme).replace("_", " ")
    key = "theme." + words.lower().replace(" ", "_").replace("-", "_")
    return t(key) if has(key) else words


def _signed_money(v: float) -> str:
    return fmt.signed_compact(v)


def _range_text(ci) -> str:
    if ci is None:      # no engine gives a range (v0.12): never a point shown as one
        return t("scen.no_range")
    return t("lift.span", lo=_signed_money(ci[0]), hi=_signed_money(ci[1]))


def _tone(v: float) -> str | None:
    return "up" if v > 0 else "down" if v < 0 else None


def _item_text(f: Facts, cons, item: str) -> str:
    """A constraint id in words."""
    kind, *rest = item.split(":")
    if kind == "locked":
        return t("scen.item_locked", name=f.lab(rest[0]), amount=fmt.compact(cons.locked[rest[0]]["spend"]))
    if kind == "bound":
        c, side = rest
        return t("scen.item_bound", name=f.lab(c), side=side, amount=fmt.compact(cons.bounds[c][side]))
    if kind == "vendor":
        v = cons.vendors[int(rest[0])]
        return t("scen.item_vendor", vendor=v["vendor"], amount=fmt.compact(v["min"]), name=f.lab(v["channel"]))
    if kind == "region":
        r, side = rest
        return t("scen.item_bound", name=f.inp.region_label(r), side=side, amount=fmt.compact(cons.regions[r][side]))
    if kind == "group":
        g, side = rest
        return t("scen.item_group", name=g, side=side, share=fmt.pct(cons.group_bounds[g][side]))
    return item


def _conflict_text(f: Facts, cons, conf: dict) -> str:
    items = [_item_text(f, cons, i) for i in conf.get("items", [])]
    if conf["kind"] == "floors_above_total":
        return t("scen.cant_floors", floors=fmt.compact(conf["floors"]), over=fmt.compact(conf["amount"]),
                 total=fmt.compact(conf["total"]))
    if conf["kind"] == "vendor_above_max":
        return t("scen.cant_vendor", name=f.lab(conf["channel"]), floor=fmt.compact(conf["floor"]),
                 ceiling=fmt.compact(conf["ceiling"]))
    if conf["kind"] == "linear_alone":
        return t("scen.cant_alone", item=items[0])
    return t("scen.cant_together", items=join(items))


def _preset_sub(p: dict) -> str:
    ch = p["total_change"]
    return t("scen.sub", way="same" if abs(ch) < 1e-9 else "less" if ch < 0 else "more",
             change=fmt.pct(abs(ch)), lo=fmt.times(p["lo"]), hi=fmt.times(p["hi"]))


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


def _pace(f: Facts, c: str, ch: float) -> str | None:
    """The quarterly limit of the channel's grade, beside a move that goes
    past it as shown (0.12.4). It gives the pace: the move takes several
    quarters. A D carries its own flag, which says what comes first."""
    g = f.grade[c]
    if g not in ("A", "B", "C"):
        return None
    limit = answers.quarter_limit(f.inp.headline(c), g)
    if abs(fmt.half_up(ch * 100)) <= limit:
        return None
    return t("scen.flag_pace", grade=g, limit=answers.limit_text(limit))


def _d_flag(f: Facts) -> str:
    return t("scen.flag_d_no_test" if f.no_test() else "scen.flag_d")


def _pace_note(f: Facts, cards: list[dict]) -> str:
    """What the quarterly limits mean, when a card shows one."""
    if not any(mv[4] for card in cards for mv in card.get("moves", [])):
        return ""
    return t("scen.note_pace", yearly=_yearly(f))


def _moves(f: Facts, cur: dict, plan: dict, extrap: dict, preset: dict, widened: set, n: int = 4):
    """The largest moves, each against ``cur`` (the spend of the plan's own
    scope): channel, change, tone, flag, and its grade's quarterly limit.
    Returns the rows and their channel keys."""
    rows = []
    for c in f.every:
        if cur[c] <= 0:
            continue
        ch = plan[c] / cur[c] - 1
        if abs(ch) < 0.005:
            continue
        flag = None
        if not in_band(ch, preset) and c in widened:
            flag = t("scen.flag_widened")
        elif f.grade[c] == "D":
            flag = _d_flag(f)
        elif c in f.missing:                          # held until every model has it, never "test first"
            flag = t("scen.flag_missing")
        elif f.grade[c] == rules.NOT_GRADED:          # v0.12: ungraded moves carried no flag
            flag = t("scen.flag_ungraded_no_test" if f.no_test() else "scen.flag_ungraded")
        elif c in extrap:
            flag = t("scen.flag_beyond")
        rows.append((abs(ch), c, ch, flag))
    rows.sort(key=lambda r: (-r[0], f.every.index(r[1])))
    rows = rows[:n]
    return [[f.lab(c), fmt.change(ch), _tone(ch), flag, _pace(f, c, ch)] for _, c, ch, flag in rows], \
        [r[1] for r in rows]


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
    card = {"name": p["name"], "sub": _preset_sub(p), "colour": PRESET_COLOUR.get(p["key"], "#0B1F33"),
            "scope": scope, "preset_key": p["key"]}
    kind, plan = _plan_of(r)
    if plan is None:
        card["infeasible"] = _conflict_text(f, sc.constraints, r["infeasible"])
        return card
    yearly = _yearly(f)
    cur_total = r["current_total"]
    rev, prof = plan["revenue_change"], plan["profit_change"]
    card["kpis"] = [
        [t("scen.budget", yearly=yearly), fmt.compact(plan["total"]),
         t("label.versus", change=fmt.change(plan["total"] / cur_total - 1), amount=fmt.compact(cur_total)), None],
        [t("scen.revenue", yearly=yearly), _signed_money(rev["median"]),
         t("scen.ci", range=_range_text(rev["ci"])), _tone(rev["median"])],
        [t("scen.profit", margin=rules.margin_label(f.inp.margin)), _signed_money(prof["median"]),
         _range_text(prof["ci"]), _tone(prof["median"])]]
    if engines and len(rev["by_engine"]) > 1:
        card["engines"] = [[_ename(f.inp.models[k]), _signed_money(v), ENGINE_COLOUR.get(f.inp.models[k].engine)]
                           for k, v in rev["by_engine"].items()]
    extra = []
    if kind == "constrained":
        if r.get("locked_total") and r.get("unlocked_change") is not None:
            extra.append([t("scen.locked"), t("scen.locked_text", change=fmt.change(p["total_change"]),
                                              unlocked=fmt.change(r["unlocked_change"]),
                                              amount=fmt.compact(r["locked_total"])), None])
        extra.append([t("scen.constraints"), _cost_text(r, subject=False), None])
    if extra:
        card["extra"] = extra
    wid = widened_channels(sc.constraints, p, pool) if kind == "constrained" else set()
    card["moves"], card["move_keys"] = _moves(f, pool.current, plan["spend"], plan["extrapolation"], p, wid)
    card["plan_kind"] = kind
    return card


def _cost_text(r: dict, subject: bool = True) -> str:
    """What the constraints cost, in words; without its ``subject`` it
    follows the label "Constraints:"."""
    cost = r["cost"]
    rev = cost["revenue"]
    effect = _range_text(rev["ci"] and [-rev["ci"][1], -rev["ci"][0]])   # the constraints' effect on revenue
    if rev["ci"] is None:
        return t("scen.cost_single", subject=subject, amount=_signed_money(-rev["median"]))
    if not cost["measurable"]:
        return t("scen.cost_none", subject=subject, range=effect)
    if rev["median"] < 0:
        return t("scen.cost_adds", subject=subject, amount=fmt.compact(-rev["median"]), range=effect)
    return t("scen.cost", subject=subject, amount=fmt.compact(rev["median"]), range=_range_text(rev["ci"]))


def _robyn_note(f: Facts) -> list[str]:
    """Robyn's draws are its spread across candidate models, not a posterior
    (learnings: engines), so ranges that include them say so."""
    return [t("scen.robyn")] if any(m.engine == "robyn" for m in f.whole) else []


def _whole_note(f: Facts) -> list[str]:
    """Which models the plans are worked out on when some lack a channel
    (0.12.4)."""
    return [seq(t("missing.scenarios", n=len(f.whole)), f.lackers_note("missing.lacks"))] if f.missing else []


def _no_range_note(f: Facts) -> list[str]:
    """Models without draws count in the plans' middle values but not in
    their 90% ranges (scenarios.pooled), and the slide says so (v0.12)."""
    pts = [_ename(m) for m in f.point_only()]
    return [t("scen.point_only", names=join(pts), n=len(pts))] if pts else []


def _footnotes_for(f: Facts) -> list[str]:
    sc = _scen(f)
    out = []
    if sc.constraints and sc.constraints.uses_funnel:
        out.append(t("note.funnel"))
    if sc.constraints and sc.constraints.regions and not f.inp.one_series:
        out.append(t("note.regions"))
    return out


# ------------------------------------------------------ slide 13: scenarios

def scenarios_overview(f: Facts) -> Slide:
    sc = _scen(f)
    margin, yearly = rules.margin_label(f.inp.margin), _yearly(f)
    cards = [_card(f, r) for r in sc.results]
    live = [(r, _plan_of(r)[1]) for r in sc.results if _plan_of(r)[1] is not None]
    if live:
        best_r, best = max(live, key=lambda x: x[1]["profit_change"]["median"])
        pos = [p for _, p in live if p["profit_change"]["median"] > 0]
        sure = [p for _, p in live if p["profit_change"]["ci"] and p["profit_change"]["ci"][0] > 0]
        how = "yes" if len(sure) == len(live) else "likely" if len(pos) == len(live) else "no"
        out, n = len(sc.results) - len(live), len(sc.results)
        name, money = _sname(best_r["preset"]), _signed_money(best["profit_change"]["median"])
        if out and len(live) == 1:
            text = t("scen.lead_only", out=out, n=n, margin=margin, name=name, sure=how, money=money, yearly=yearly)
        else:
            lead = (t("scen.lead_out", out=out, n=n, margin=margin, sure=how) if out else
                    t("scen.lead", margin=margin, sure=how))
            text = t("scen.most", lead=lead, name=name, money=money, yearly=yearly)
        moved = [c for c in f.every if abs(best["spend"][c] / sc.pool.current[c] - 1) >= 0.05]
        weak = [c for c in moved if f.grade[c] in ("D", rules.NOT_GRADED)]
        but, names = "", ""
        if weak and len(weak) * 2 >= len(moved):
            but = "weak" if f.graded else "ungraded"
            # Each channel with its own grade (D or not graded), never one
            # word for several grades (0.12.1).
            n_d = sum(f.grade[c] == "D" for c in weak)
            if len(weak) <= 3:
                names = join([t("scen.tagged", name=f.low(c), tag=rules.grade_tag(f.grade[c])) for c in weak])
            else:
                names = join(([t("scen.count_d", n=n_d, graded=rules.graded("D"))] if n_d else [])
                             + ([t("scen.count_ungraded", n=len(weak) - n_d)] if len(weak) > n_d else []))
        head = t("scen.headline", text=text, but=but, names=names)
    else:
        head = t("scen.none")
    s = _overview(f, cards, head, SLIDE13_REGIONS)
    for n in range(SLIDE13_REGIONS - 1, 0, -1):      # as many regions as fit above the notes
        if scenario_table_fits(s):
            break
        s = _overview(f, cards, head, n)
    return s


def _overview(f: Facts, cards: list[dict], head, n_regions: int) -> Slide:
    """The slide with up to ``n_regions`` regions in its table; its note
    counts the others."""
    sc, yearly = _scen(f), _yearly(f)
    data = {"cards": cards}
    hb = _hb(f)
    n_more = 0
    if hb and not sc.constraints:
        geos = hb.results.list_geos()
        rev = {g: hb.results.for_geo(g).total_outcome for g in geos}
        if f.inp.weekly is not None:   # the region pages exist: list only regions that have one
            geos = region_split(f, rev)[0]
        top = set(sorted(geos, key=lambda g: (-rev[g], g))[:n_regions])
        shown = [g for g in geos if g in top]
        n_more = len(rev) - len(shown)
        if shown:
            data["table"] = _region_table(f, hb, shown)
    # v0.12 (wording approved 2026-12-14): Robyn's caveat rides in the first
    # note's brackets, so its own footnote doesn't push the region table
    # below the reference's 15 px.
    shows_d = any(mv[3] == _d_flag(f) for card in cards for mv in card.get("moves", []))
    notes = _whole_note(f) + [seq(t("scen.note", yearly=yearly, n=len(f.whole), robyn=bool(_robyn_note(f)),
                                    graded=f.graded, no_test=f.no_test(), shows_d=shows_d), _pace_note(f, cards))]
    if data.get("table"):
        notes.append(t("scen.note_table", model=_ename(hb)))
    if n_more:
        # "Both regions", never "All two" (v0.12.2)
        notes.append(t("scen.more_pages", some=bool(data.get("table")), n=n_more, all=fmt.all_count(n_more, "region"))
                     if f.inp.weekly is not None else t("scen.more_hidden", n=n_more))
    if sc.constraints:
        notes.append(t("scen.note_constraints"))
    kicker = t("scen.kicker_one") if f.inp.one_series else t("scen.kicker", name=t("scen.all_regions"))
    return Slide("scenarios", "business", kicker, head, "scenarios.most_profit",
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
            pool = Pool([EngineCurves(hb.key, hb.engine, r, 52 / pw if pw else 1.0)], f.every)
            out[g] = (pool, [run_scenario(pool, p, None, f.inp.margin)
                             for p in presets((f.inp.run.get("scenarios") or {}).get("presets"))])
        f._region_runs = out
    return f._region_runs


def _region_table(f: Facts, hb, geos: list) -> dict:
    runs = {g: _region_runs(f, hb)[g] for g in geos}
    first = next(iter(runs.values()))[1]
    yearly = _yearly(f)
    cols = [{"label": t("label.region"), "w": 0.16}, {"label": t("scen.col_budget", yearly=yearly), "w": 0.14}]
    cols += [{"label": t("scen.col_revenue", name=r["preset"]["name"], yearly=yearly), "w": 0.70 / len(first)}
             for r in first]
    rows = []
    for g, (pool, res) in runs.items():
        cells = [{"t": f.inp.region_label(g), "bold": True}, {"t": fmt.compact(sum(pool.current.values()))}]
        for r in res:
            rc = r["unconstrained"]["revenue_change"]
            cells.append({"t": _signed_money(rc["median"]), "sub": _range_text(rc["ci"]),
                          "tone": _tone(rc["median"]), "bold": True})
        rows.append({"cells": cells, "geo": g})
    return {"columns": cols, "rows": rows}


SLIDE13_REGIONS = 4   # the most rows under slide 13's cards; fewer when they would reach the notes


# ---------------------------------------------------------------- appendix

def divider(f: Facts) -> Slide:
    return Slide("divider", "appendix", t("a0.kicker"), t("a0.headline"), "appendix.divider",
                 data={"sub": t("a0.sub")}, dark=True)


REGION_CARDS = 18   # A1 has room for six rows of three, when every name fits on one line


def _region_cards(f: Facts, totals: dict, most: int) -> list[list]:
    """A card per region: its media share, name and revenue. Past ``most``,
    the smallest by revenue share the last card: their media revenue
    together over their revenue together. ``totals``: region -> (media
    revenue, revenue)."""
    small = sorted(totals, key=lambda g: (-totals[g][1], g))[most - 1:] if len(totals) > most else []
    cards = [(f.inp.region_label(g), *v) for g, v in totals.items() if g not in small]
    if small:
        cards.append((t("a1.other_regions", n=len(small)),
                      sum(totals[g][0] for g in small), sum(totals[g][1] for g in small)))
    return [[fmt.pct(media / revenue), name, t("a1.region_sub", amount=fmt.compact(revenue))]
            for name, media, revenue in cards]


def breakdown(f: Facts) -> Slide:
    shares = f.total_share()
    models = [{"name": _ename(m), "colour": ENGINE_COLOUR.get(m.engine, "#0B1F33"), "media": s,
               "media_text": t("a1.media", share=fmt.pct(s)), "base_text": t("a1.base", share=fmt.pct(1 - s))}
              for m, s in zip(f.whole, shares)]
    lo, hi = min(shares), max(shares)
    head = t("a1.headline" if hi < 0.5 else "a1.headline_large", n=len(f.whole), span=fmt.pct_range(lo, hi))
    hb = _hb(f)
    totals = {}
    notes = [t("a1.note")]
    if hb:
        for g in hb.results.list_geos():
            r = hb.results.for_geo(g)
            totals[g] = (r._total(r._current_spend()), r.total_outcome)
        notes.append(t("note.one_engine", model=_ename(hb)))
    for most in range(REGION_CARDS, 2, -3):        # a row fewer until the cards fit
        slide = Slide("breakdown", "appendix", t("a1.kicker"), head, "a1.media_share_range",
                      data={"chart": "stacked_column_100", "models": models, "regions": _region_cards(f, totals, most),
                            **({"missing": f.lackers_note("missing.breakdown")} if f.missing else {}),
                            "regions_title": t("a1.regions", model=_ename(hb)) if hb else
                            t("missing.no_regions") if _regions_left_out(f) else ""},
                      footnotes=notes)
        if region_cards_fit(slide):
            break
    return slide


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
    head = t("a2.same" if rs and min(rs) >= 0.8 else "a2.differs", week=peak)
    plot = {"chart": "line", "series": series, "ymax": ymax, "yticks": [[v, fmt.tick(v)] for v in _ticks(ymax)],
            "xticks": [[k / 12 + 1 / 24, m] for k, m in enumerate(formats()["months"])]}
    return Slide("lines", "appendix", t("a2.kicker"), head, "a2.same_shape_and_peak",
                 data={"legend": [[s["name"], s["colour"]] for s in series], "plot": plot},
                 footnotes=[t("a2.footnote_one" if inp.one_series else "a2.footnote",
                              value=fmt.index(min(rs), 2) if rs else fmt.na())] + _ynote(years))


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
    w, cfg = inp.weekly, inp.config
    nat = channel_spend(w, cfg).groupby(w[cfg.get("date_column", "date")]).sum().sort_index()
    dates = list(nat.index)
    cells, always, flighted = [], [], []
    for c in f.every:
        v = nat[c].tolist()
        pk = max(v) or 1.0
        cells.append([{"fill": _blend(x / pk)} for x in v])
        (always if all(x > 0 for x in v) else flighted).append(c)
    cols = [str(d)[:7] if i % 26 == 0 else "" for i, d in enumerate(dates)]
    if always and flighted:
        head = t("a3.mixed", always=f.lows(always, cap=True, most=4), n=len(always),
                 flighted=f.lows(flighted, most=4), m=len(flighted))
    else:
        head = t("a3.always" if always else "a3.flights")
    return Slide("heatmap", "appendix", t("a3.kicker"), head, "a3.always_on_vs_flighted",
                 data={"chart": "heatmap", "rows": f.labs(f.every), "cols": cols, "cells": cells,
                       "label_every": 26, "max_row_h": 44},
                 footnotes=[t("a3.footnote")])


def _blend(x: float) -> str:
    x = max(0.0, min(1.0, x))
    a, b = (0xF1, 0xF5, 0xF9), (0x0B, 0x1F, 0x33)
    return "#" + "".join(f"{round(p + (q - p) * x):02X}" for p, q in zip(a, b))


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
    head = t("a4.headline", best=f.inp.region_label(best), best_value=fmt.ratio(rf[best]["roi"]),
             worst=f.inp.region_label(worst), worst_value=fmt.ratio(rf[worst]["roi"]))
    gcol = (t("a4.growth_years", **{"from": _yshort(years[0]), "to": _yshort(years[-1])}) if len(years) > 1
            else t("a4.growth"))
    cols = [{"label": t("label.region"), "w": 0.15}, {"label": t("label.revenue"), "w": 0.12, "align": "end"},
            {"label": t("a4.share"), "w": 0.09, "align": "end"}, {"label": gcol, "w": 0.16, "align": "end"},
            {"label": t("a4.spend"), "w": 0.13, "align": "end"},
            {"label": t("a4.spend_share"), "w": 0.12, "align": "end"},
            {"label": t("label.media_share"), "w": 0.13, "align": "end"},
            {"label": t("label.per_unit"), "w": 0.10, "align": "end"}]
    rows = []
    for g, v in rf.items():
        gr = v["years"][-1] / v["years"][0] - 1 if len(v["years"]) > 1 and v["years"][0] else None
        rows.append({"cells": [{"t": f.inp.region_label(g), "bold": True}, {"t": fmt.compact(v["revenue"])},
                               {"t": fmt.pct(v["rev_share"])},
                               {"t": fmt.change(gr) if gr is not None else "", "tone": _tone(gr or 0)},
                               {"t": fmt.compact(v["spend"])}, {"t": fmt.pct(v["spend_share"])},
                               {"t": fmt.pct(v["media_share"])}, {"t": fmt.ratio(v["roi"]), "bold": True}]})
    return Slide("table", "appendix", t("a4.kicker"), head, "a4.best_and_worst_region",
                 data={"columns": cols, "rows": rows},
                 footnotes=[t("note.one_engine", model=_ename(hb)), t("a4.footnote")] + _ynote(years))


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
    head = t("a5.headline" if fastest != largest else "a5.headline_same",
             fastest=f.inp.region_label(fastest), largest=f.inp.region_label(largest))
    notes = [t("a5.footnote")] + _ynote(years)
    if len(rf) > PANEL_REGIONS:
        # One panel per region sits in one row: past four, the bars have no
        # width (business D's 18 drew none), so the same figures go in a table.
        cols = [{"label": t("label.region"), "w": 0.22}]
        cols += [{"label": _yshort(y), "w": 0.48 / len(years), "align": "end"} for y in years]
        cols += [{"label": t("a5.change"), "w": 0.30, "align": "end"}]
        rows = []
        for g, v in rf.items():
            steps = [b / a - 1 for a, b in zip(v["years"], v["years"][1:]) if a]
            rows.append({"cells": [{"t": f.inp.region_label(g), "bold": True}]
                         + [{"t": fmt.compact(x)} for x in v["years"]]
                         + [{"t": _then([fmt.change(s) for s in steps]),
                             "tone": _tone(steps[-1]) if steps else None}], "geo": g})
        return Slide("table", "appendix", t("a5.kicker"), head, "a5.fastest_and_largest",
                     data={"columns": cols, "rows": rows}, footnotes=notes)
    panels = []
    for g, v in rf.items():
        steps = [fmt.change(b / a - 1) for a, b in zip(v["years"], v["years"][1:]) if a]
        panels.append({"title": f.inp.region_label(g), "lines": [_then(steps)],
                       "bars": {"values": v["years"], "texts": [fmt.compact(x) for x in v["years"]],
                                "labels": [_yshort(y) for y in years]}})
    return Slide("panels", "appendix", t("a5.kicker"), head, "a5.fastest_and_largest",
                 data={"chart": "column", "panels": panels, "cols": len(panels)}, footnotes=notes)


def _roi_fill(v: float, be: float) -> str:
    return "#BBF7D0" if v >= be else "#FEF3C7" if v >= 1 else "#FECACA"


def region_returns(f: Facts) -> Slide | None:
    hb = _hb(f)
    if not hb:
        return None
    geos = hb.results.list_geos()
    roi = {g: {c: at_median(hb.results.for_geo(g).channel_roi(c))["roi"] for c in f.every} for g in geos}
    cells = [[{"t": fmt.ratio(roi[g][c]), "fill": _roi_fill(roi[g][c], f.be)} for g in geos] for c in f.every]
    # Every channel is on the map; only those every model has are ranked (0.12.4).
    lead = [c for c in f.channels if all(roi[g][c] >= f.be for g in geos)]
    trail = [c for c in f.channels if all(roi[g][c] < 1 for g in geos)]
    parts = []
    if lead:
        parts.append(rules.grade_clause([(f.lab(c), f.grade[c]) for c in lead], "clears_every_region"))
    if trail:
        parts.append(t("a6.trail", names=f.lows(trail), n=len(trail)))
    head = sentence(*parts) if parts else t("a6.none")
    be, one = fmt.ratio(f.be), fmt.index(1, 1)
    return Slide("heatmap", "appendix", t("a6.kicker"), head, "a6.every_region_pattern",
                 data={"chart": "heatmap", "rows": f.labs(f.every),
                       "cols": [f.inp.region_label(g) for g in geos], "cells": cells,
                       "legend": [[t("a6.above", be=be), "#BBF7D0"], [t("a6.between", lo=one, be=be), "#FEF3C7"],
                                  [t("a6.below", lo=one), "#FECACA"]],
                       "legend_note": t("a6.legend", model=_ename(hb))},
                 footnotes=[*([f.ungraded_note(ranked=True)] if f.missing else []),
                            t("note.one_engine", model=_ename(hb)),
                            t("note.breakeven", margin=rules.margin_label(f.inp.margin))])


def region_slides(f: Facts) -> list[Slide]:
    hb = _hb(f)
    if not hb or f.inp.weekly is None:
        return []
    rf, years = _region_facts(f, hb)
    runs = _region_runs(f, hb)
    nat = hb.results
    nat_share = nat._total(nat._current_spend()) / nat.total_outcome
    nat_roi = {c: at_median(nat.channel_roi(c))["roi"] for c in f.every}
    nat_total_roi = nat._total(nat._current_spend()) / sum(c.spend for c in nat.channels.values())
    cfg = f.inp.config
    geo, date, target = cfg.get("geo_column"), cfg.get("date_column", "date"), cfg["target_column"]
    paged, rest = region_split(f, {g: v["revenue"] for g, v in rf.items()})
    out = []
    for g in paged:
        v = rf[g]
        rl = f.inp.region_label(g)
        r = v["r"]
        roi = {c: at_median(r.channel_roi(c))["roi"] for c in f.every}
        order = sorted(f.every, key=lambda c: -roi[c])
        # The bars show every channel; the words rank those every model has
        # (0.12.4), and one channel alone neither leads nor trails.
        ranked = [c for c in order if c in f.channels]
        top, low = ranked[0], ranked[-1]
        said = {"name": rl, "share": fmt.pct(v["media_share"]), "roi": fmt.ratio(v["roi"])}
        head = (t("region.headline_one", **said) if len(ranked) == 1 else
                t("region.headline", **said,
                  lead=rules.say(f.grade[top], t("region.leads", name=f.low(top)),
                                 t("region.leads_likely", name=f.low(top))), low=f.low(low)))
        wk = f.inp.weekly[f.inp.weekly[geo] == g].sort_values(date)
        ys = wk[target].tolist()
        ymax = max(ys) * 1.1
        yrs = [str(d)[:4] for d in wk[date]]
        xt = [[i / max(len(ys) - 1, 1), y] for i, y in enumerate(yrs) if i == 0 or y != yrs[i - 1]]
        weekly = {"series": [{"name": rl, "colour": "#0F766E", "x": [i / max(len(ys) - 1, 1) for i in range(len(ys))],
                              "y": ys}], "ymax": ymax, "yticks": [[x, fmt.tick(x)] for x in _ticks(ymax, 3)],
                  "xticks": xt}
        tests = []
        for rec in f.inp.experiments:
            if g in (rec.get("geos") or {}).get("treatment", []):
                lp = shown_lift(rec, f.inp.currency)
                tests.append(t("region.test", test=_test_name(f, rec), date=rec["start_date"],
                               lift=lp["text"] if lp else t("region.no_estimate"),
                               used=not rec.get("exclude_from_calibration") and rec["id"] not in f.cant_count_ids()))
        xmax = max(max(roi.values()), max(nat_roi.values()))
        cap = min(xmax, max(10.0, sorted(roi.values())[-2] * 1.4 if len(roi) > 1 else xmax))
        bars = {"rows": [{"label": f.lab(c), "chip": f.grade[c], "value": roi[c], "marker": nat_roi[c],
                          "text": fmt.ratio(roi[c]) + (" →" if roi[c] > cap else ""),
                          "colour": "#0F766E" if roi[c] >= f.be else "#94A3B8"} for c in order],
                "xmax": cap, "ref": [f.be, t("region.breakeven")], "label_w": 230, "text_w": 70,
                "ticks": [[x, fmt.index(x, 0)] for x in _ticks(cap, 4)]}
        diffs = {c: roi[c] / nat_roi[c] - 1 for c in f.channels if nat_roi[c] > 0}
        hi_d = max(diffs, key=diffs.get)
        lo_d = min(diffs, key=diffs.get)
        strip = [*([[t("region.strongest"), t("region.strongest_text", a=f.lab(top), b=f.low(ranked[1]))],
                    [t("region.weakest"), t("region.weakest_text", a=f.lab(low), b=f.low(ranked[-2]))]]
                   if len(ranked) > 1 else []),
                 [t("region.versus"), t("ans.stop", text=_clauses(_vs_national(f, hi_d, diffs[hi_d]),
                                                                  _vs_national(f, lo_d, diffs[lo_d], True)))],
                 [t("region.implication"), t("region.implication_text")]]
        kp = [[t("region.kpi_revenue"), fmt.compact(v["revenue"]), t("region.of_total", share=fmt.pct(v["rev_share"]))],
              [t("a4.spend"), fmt.compact(v["spend"]), t("label.of_media", share=fmt.pct(v["spend_share"]))],
              [t("label.media_share"), fmt.pct(v["media_share"]), t("label.national", value=fmt.pct(nat_share))],
              [t("label.per_unit"), fmt.ratio(v["roi"]), t("label.national", value=fmt.ratio(nat_total_roi))]]
        out.append(Slide("region", "appendix", t("region.kicker", name=rl.upper()), head, "region.leader_and_trailer",
                         data={"chart": "bar", "kpis": kp, "weekly": weekly, "weekly_title": t("region.weekly"),
                               "tests": tests, "bars": bars, "bars_title": t("region.bars", name=rl),
                               "strip": strip},
                         footnotes=[*([f.ungraded_note(ranked=True)] if f.missing else []),
                                    t("note.one_engine", model=_ename(hb)),
                                    t("note.breakeven_value", be=fmt.ratio(f.be),
                                      margin=rules.margin_label(f.inp.margin))]))
        out.append(_region_scenario(f, g, rl, runs[g]))
    out.extend(_other_regions(f, hb, rf, runs, rest, len(paged)))
    return out


def _test_name(f: Facts, rec: dict) -> str:
    """A test by its channels and kind: "TV go dark"."""
    names = join(f.labs([rec["channel"]] if rec.get("channel") else rec.get("channels") or []))
    return t("label.test", names=names, type=design_name(rec["design_type"]))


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
    yearly = _yearly(f)
    cols = [{"label": t("label.region"), "w": 0.16}, {"label": t("label.revenue"), "w": 0.08, "align": "end"},
            {"label": t("label.media_share"), "w": 0.15, "align": "end"},
            {"label": t("label.per_unit"), "w": 0.10, "align": "end"}]
    cols += [{"label": t("scen.col_revenue", name=r["preset"]["name"], yearly=yearly), "w": 0.51 / len(first),
              "align": "end"} for r in first]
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
    share = fmt.pct(sum(rf[g]["rev_share"] for g in rest))
    best = max(rest, key=lambda g: rf[g]["roi"])
    worst = min(rest, key=lambda g: rf[g]["roi"])
    n = len(rest)
    lead = (t("rest.lead", n=n, share=share) if n_paged else
            t("rest.lead_all", all=fmt.all_count(n, "region"), share=share))
    head = (t("rest.headline", lead=lead, best=f.inp.region_label(best), best_value=fmt.ratio(rf[best]["roi"]),
              worst=f.inp.region_label(worst), worst_value=fmt.ratio(rf[worst]["roi"])) if n > 1 else
            t("rest.headline_one", lead=lead, value=fmt.ratio(rf[best]["roi"])))
    notes = [t("rest.why", n=n_paged) if n_paged else t("rest.why_all"),
             t("rest.columns", yearly=yearly, model=_ename(hb)), t("note.one_engine", model=_ename(hb))]
    chunks = [rows[i:i + OTHER_REGION_ROWS] for i in range(0, len(rows), OTHER_REGION_ROWS)]
    out = []
    for k, part in enumerate(chunks):
        kick = t("rest.kicker" if n_paged else "rest.kicker_all")
        if len(chunks) > 1:
            kick = t("rest.page", kicker=kick, i=k + 1, n=len(chunks))
        out.append(Slide("table", "appendix", kick, head, "regions.rest_summary",
                         data={"columns": cols, "rows": part}, footnotes=notes))
    return out


def _vs_national(f: Facts, c: str, d: float, low: bool = False) -> str:
    name = f.low(c) if low else f.lab(c)
    if abs(d) < 0.005:
        return t("region.same", name=name)
    return t("region.differs", name=name, size=fmt.pct(abs(d)), above=d > 0)


def _region_scenario(f: Facts, g, rl, run) -> Slide:
    pool, res = run
    cards = [_card(f, r, engines=False, pool=pool, scope=g) for r in res]
    best = max(res, key=lambda r: r["unconstrained"]["profit_change"]["median"])
    flat = next((r for r in res if r["preset"]["key"] == "flat"), res[0])
    fr = flat["unconstrained"]["revenue_change"]["median"]
    head = t("region.scenario", name=rl, amount=fmt.compact(flat["current_total"]), yearly=_yearly(f),
             adds=bool(fr >= 0), change=fmt.compact(abs(fr)), best=_sname(best["preset"]))
    cur = pool.current
    series = []
    for r in res:
        plan = r["unconstrained"]["spend"]
        series.append({"name": r["preset"]["name"], "colour": PRESET_COLOUR.get(r["preset"]["key"], "#0B1F33"),
                       "values": [plan[c] / cur[c] - 1 if cur[c] else 0.0 for c in f.every],
                       "preset_key": r["preset"]["key"], "keys": list(f.every)})
    vals = [v for s in series for v in s["values"]]
    lo, hi = min(-0.5, min(vals)), max(0.5, max(vals))
    ch = {"chart": "column", "categories": f.labs(f.every), "series": series, "ymin": lo, "ymax": hi,
          "ticks": [[x, fmt.change(x)] for x in (-0.5, -0.25, 0, 0.25, 0.5) if lo <= x <= hi],
          "title": t("region.changes")}
    return Slide("scenarios", "appendix", t("scen.kicker", name=rl.upper()), head, "region_scenario.flat_and_best",
                 data={"cards": cards, "changes": ch},
                 footnotes=[seq(t("region.scenario_note", model=_ename(_hb(f)), name=rl,
                                  margin=rules.margin_label(f.inp.margin)), _pace_note(f, cards))])


def scenarios_by_channel(f: Facts) -> Slide:
    sc = _scen(f)
    cur = sc.pool.current
    yearly = _yearly(f)
    cons = sc.constraints
    cols = [{"label": t("invest.channel"), "w": 0.17}, {"label": t("a7.today", yearly=yearly), "w": 0.09, "align": "end"}]
    for r in sc.results:
        if cons:
            cols.append({"label": t("a7.free", name=r["preset"]["name"]), "w": 0.105, "align": "end"})
            cols.append({"label": t("a7.constrained"), "w": 0.105, "align": "end"})
        else:
            cols.append({"label": r["preset"]["name"], "w": 0.63 / len(sc.results), "align": "end"})
    cols.append({"label": t("a7.next"), "w": 0.11, "align": "end"})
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
            out["tag"] = (t("a7.widens"), "#B45309")
            out["flag"] = t("scen.flag_widened")
        return out
    widened = {r["preset"]["key"]: widened_channels(cons, r["preset"], sc.pool) for r in sc.results}
    rows = []
    for c in f.every:
        # The next dollar from the models the plans use, as the slide says (0.12.4).
        mr = [m.channels[c].mroi for m in f.whole if m.channels[c].mroi is not None]
        cells = [{"t": f.lab(c), "chip": f.grade[c], "bold": True}, {"t": fmt.compact(cur[c])}]
        for r in sc.results:
            cells.append(cell(r, "unconstrained", c))
            if cons:
                cells.append(cell(r, "constrained", c))
        cells.append({"t": fmt.ratio(median(mr)) if mr else "–"})
        rows.append({"cells": cells})
    tot = [{"t": t("invest.total"), "bold": True}, {"t": fmt.compact(sum(cur.values()))}]
    for r in sc.results:
        tot.append({"t": fmt.compact(r["unconstrained"]["total"])})
        if cons:
            p = r.get("constrained")
            tot.append({"t": fmt.compact(p["total"]) if p else "–"})
    tot.append({"t": ""})
    rows.append({"cells": tot, "total": True})
    flat = next((r for r in sc.results if r["preset"]["key"] == "flat"), sc.results[0])
    fp = (flat.get("constrained") if cons else None) or flat["unconstrained"]
    down = [c for c in f.every if fp["spend"][c] < cur[c] * 0.95]
    up = [c for c in f.every if fp["spend"][c] > cur[c] * 1.05]
    never_up = [c for c in down if all(
        (_plan_of(r)[1] is None) or _plan_of(r)[1]["spend"][c] <= cur[c] * 1.0001 for r in sc.results)]

    def names(cs):
        return (t("a7.channels", n=len(cs)) if len(cs) > 4 else f.lows(cs) if cs else t("a7.no_channel"))
    if not down and not up:
        head = t("a7.within")
    else:
        weak = [c for c in up if f.grade[c] == "D"]
        # v0.12: carried no flag. A channel some model lacks is held, not tested.
        ungraded = [c for c in up if f.grade[c] == rules.NOT_GRADED and c not in f.missing]
        held = [c for c in f.missing if c in up or c in down]
        head = t("a7.headline", **{"from": names(down)}, to=names(up),
                 never=bool(never_up) and set(never_up) == set(down),
                 ungraded=len(ungraded), ungraded_names=f.lows(ungraded) if ungraded else "",
                 weak="none" if not weak else "one" if len(weak) == 1 else "all" if len(weak) == len(up) else "some",
                 weak_name=f.low(weak[0]) if weak else "", n=len(weak), total=len(up), graded=rules.graded("D"),
                 no_test=f.no_test())
        if held:
            head = seq(head, t("ans.stop", text=capped(t("move.hold_missing", names=f.lows(held), n=len(held)))))
    below = []
    if cons:
        for r in sc.results:
            name = t("label.colon", label=r["preset"]["name"])
            if "infeasible" in r:
                below.append([name, _conflict_text(f, cons, r["infeasible"])])
                continue
            parts = [_cost_text(r)]
            for b in r.get("binding", []):
                item = _item_text(f, cons, b["item"])
                if b["cost"] is None:
                    parts.append(t("a7.binds", item=item))
                    continue
                rv = b["cost"]["revenue"]
                if b.get("widens"):
                    parts.append(t("a7.binds_widens", item=item, amount=fmt.compact(abs(rv["median"]))))
                elif b["cost"]["measurable"]:
                    parts.append(t("a7.binds_costs", item=item, amount=fmt.compact(rv["median"]),
                                   range=_range_text(rv["ci"])))
                else:
                    parts.append(t("a7.binds_free", item=item))
            below.append([name, t("ans.stop", text=_clauses(*parts))])
    notes = [t("a7.note_constraints" if cons else "a7.note"),
             t("a7.note_costs", yearly=yearly, margin=rules.margin_label(f.inp.margin))]
    kicker = t("a7.kicker_one" if f.inp.one_series else "a7.kicker")
    return Slide("table", "appendix", kicker, head, "a7.where_money_moves",
                 data={"columns": cols, "rows": rows, "below": below, "size": 15},
                 footnotes=_whole_note(f) + notes + _robyn_note(f) + _no_range_note(f) + _footnotes_for(f))


def allocation_agreement(agree: int, same_direction: int, disagree: int) -> str:
    """A7b's headline, said of which way the budget moves, so it never reads
    as agreement on returns (a slide earlier can say one model sits apart on
    them). A channel moved the same way by different amounts agrees on the
    direction, so it is in the count."""
    if not agree + same_direction:
        return t("a7b.disagree_way", n=disagree)
    return t("a7b.agree_way", n=agree + same_direction, differ=same_direction, disagree=disagree,
             amounts="same" if not same_direction else "some" if agree else "all")


def engine_agreement(f: Facts) -> Slide | None:
    from .scenarios import SIZE_FACTOR
    sc = _scen(f)
    a = sc.agreement
    if not a:
        return None
    live = [k for k in a["engines"] if k not in a["infeasible"]]
    if len(live) < 2:
        return None
    models = f.inp.models
    cols = [{"label": t("invest.channel"), "w": 0.16}]
    cols += [{"label": _ename(models[k]), "w": 0.13, "align": "end"} for k in live]
    cols += [{"label": t("a7b.verdict"), "w": 0.14}, {"label": t("a7b.rank"), "w": 0.16, "align": "end"}]
    tw = sum(c["w"] for c in cols)
    for c in cols:
        c["w"] /= tw
    rows, counts = [], {"agree": 0, "same direction": 0, "disagree": 0}
    for c in f.every:
        row = a["channels"][c]
        v = row["verdict"]
        counts[v] += 1
        cells = [{"t": f.lab(c), "chip": f.grade[c], "bold": True}]
        for k in live:
            d = row["direction"][k]
            cells.append({"t": _signed_money(row["change"][k]), "sub": t(f"a7b.{d}"),
                          "tone": "up" if d == "up" else "down" if d == "down" else "muted"})
        cells.append({"t": t("a7b.is_" + v.replace(" ", "_")), "bold": True,
                      "tone": "up" if v == "agree" else "down" if v == "disagree" else "warn"})
        cells.append({"t": " / ".join(str(row["rank"][k]) for k in live)})
        rows.append({"cells": cells})
    dis = [c for c in f.every if a["channels"][c]["verdict"] == "disagree"]
    split = {"split": bool(dis)}
    if dis:
        big = max(dis, key=lambda c: max(a["channels"][c]["change"].values()) - min(a["channels"][c]["change"].values()))
        ch = a["channels"][big]["change"]
        kmax, kmin = max(ch, key=ch.get), min(ch, key=ch.get)
        split |= {"name": f.low(big),
                  "tag": f" {rules.grade_tag('D')}" if f.grade[big] == "D" else "",   # beside the channel it is said of
                  "a": _ename(models[kmax]), "a_adds": bool(ch[kmax] >= 0), "a_amount": fmt.compact(abs(ch[kmax])),
                  "b": _ename(models[kmin]), "b_adds": bool(ch[kmin] >= 0), "b_amount": fmt.compact(abs(ch[kmin]))}
    head = t("a7b.headline", parts=allocation_agreement(counts["agree"], counts["same direction"],
                                                        counts["disagree"]), **split)
    side = [[t("a7b.scored"), t("a7b.scored_text", yearly=_yearly(f))]]
    for k in live:
        scores = []
        for j in a["engines"]:
            x = a["cross"][(k, j)]
            scores.append(t("a7b.score", model=_ename(models[j]), amount=_signed_money(x["median"]),
                            range=_range_text(x["ci"])))
        lose = [_ename(models[j]) for j in a["engines"] if a["cross"][(k, j)]["median"] < 0]
        side.append([t("a7b.plan", model=_ename(models[k])),
                     seq(t("ans.stop", text=_clauses(*scores)), t("a7b.loses", models=join(lose)) if lose else "")])
    notes = [t("a7b.note", name=a["preset"]["name"], constraints=bool(sc.constraints),
               factor=fmt.index(SIZE_FACTOR, 1))]
    if a["infeasible"]:
        notes.append(t("a7b.no_plan", models=join([_ename(models[k]) for k in a["infeasible"]])))
    return Slide("table", "appendix", t("a7b.kicker"), head,
                 "a7b.verdict_counts_and_largest_split",
                 data={"columns": cols, "rows": rows, "side": side, "table_w": 0.62, "size": 15},
                 footnotes=_whole_note(f) + notes + _footnotes_for(f))


def revenue_by_channel(f: Facts) -> Slide:
    inc = {c: [m.channels[c].incremental for m in f.models] for c in f.channels}
    mid = {c: median(v) for c, v in inc.items()}
    order = sorted(f.channels, key=lambda c: -mid[c])
    big = f.largest()
    top = order[0]
    if f.missing:       # said only of the channels every model includes
        of = {"n": len(f.channels), "name": f.low(top)}
        claim = rules.say(f.grade[top], t("a8.top_common", **of), t("a8.top_common_likely", **of))
    else:
        claim = rules.say(f.grade[top], t("a8.top", name=f.lab(top)), t("a8.top_likely", name=f.lab(top)))
    head = (t("ans.stop", text=claim) if big in f.missing else
            t("a8.headline", claim=claim, name=f.low(big), amount=fmt.compact(mid[big]), top=fmt.compact(mid[top]))
            if big != top else t("a8.headline_same", claim=claim))
    xmax = max(max(v) for v in inc.values()) * 1.05
    rows = [{"label": f.lab(c), "chip": f.grade[c], "value": mid[c],
             "lo": min(inc[c]) if f.n > 1 else None, "hi": max(inc[c]) if f.n > 1 else None,
             "text": fmt.money_range(min(inc[c]), max(inc[c])) if f.n > 1 else fmt.compact(mid[c]),
             "colour": "#0F766E"} for c in order]
    return Slide("hbars", "appendix", t("a8.kicker"), head, "a8.top_vs_largest",
                 data={"chart": "range_rows", "panels": [{"rows": rows, "xmax": xmax, "label_w": 250, "text_w": 170,
                                                          "ticks": [[x, fmt.tick(x)] for x in _ticks(xmax)]}]},
                 footnotes=[seq(f.missing_note(), t("a8.bars") if f.n > 1 else "", t("a8.period", weeks=f.weeks or 0))])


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
    return df[df["model_channel"].isin(f.every)]


def funnel_view(f: Facts) -> Slide | None:
    df = _media_channel(f)
    if df is None or "funnel" not in df:
        return None
    tot = float(df["spend"].sum())
    panels = []
    rets = {}
    for tag in sorted(df["funnel"].dropna().unique(), key=lambda x: {"Upper": 0, "Mid": 1, "Lower": 2}.get(x, 9)):
        rows = df[df["funnel"] == tag]
        sp = rows.groupby("model_channel")["spend"].sum()
        s = float(sp.sum())
        # A stage with a channel some model lacks has no return: without that
        # channel's part, the figure would be the others' alone.
        ret = None if any(c in f.missing for c in sp.index) else \
            sum(f.roi_mid[c] * float(v) for c, v in sp.items()) / s
        imp = float(rows["impressions"].sum()) if "impressions" in rows else 0.0
        if ret is not None:
            rets[tag] = ret
        panels.append({"title": t("a9.stage", stage=tag), "big": "–" if ret is None else fmt.ratio(ret),
                       "big_sub": t("a9.per_unit"),
                       "lines": [t("a9.spend", amount=fmt.compact(s), share=fmt.pct(s / tot)),
                                 t("a9.cpm", value=fmt.ratio(s / imp * 1000)) if imp else "",
                                 _listed(sorted(f.lab(c) for c in sp.index))]})
    here = [c for c in f.missing if c in set(df["model_channel"])]
    if len(rets) < len(panels):
        # Not every stage has a return, so no claim about how they compare.
        head = f.missing_note("missing.funnel", here)
    else:
        lo, hi = min(rets.values()), max(rets.values())
        head = t("a9.alike" if hi / lo < 1.25 else "a9.differ", range=fmt.ratio_range(lo, hi))
    return Slide("panels", "appendix", t("a9.kicker"), head, "a9.stage_returns",
                 data={"panels": panels, "cols": len(panels), "height": 330},
                 footnotes=[t("a9.footnote"), t("note.funnel")])


# A deep dive's DATA line (v0.12 audit, item 37: it said "varies on its own"
# by default, beside grade text blaming the spend). Drafted for approval.
def _data_line(entry: dict, moves: str | None, narrowing: str | None = None) -> str:
    """The DATA line from the channel's grades entry: the data part of its
    identifiability, the pairs it moves with, and whether its spend levels
    can trace a curve. ``narrowing`` (``Facts.narrowing``) keeps it from
    saying the models can separate a channel whose estimate the data barely
    narrowed (0.12.4). Without grades it claims nothing."""
    if not entry:
        return t("dive.not_checked")
    v = ((entry.get("components") or {}).get("identifiability") or {}).get("value") or {}
    if moves:
        text = t("dive.moves", names=moves)
    elif v.get("on_air_share") is None or v.get("within_geo_cv") is None:
        text = t("dive.unmeasured")
    elif v.get("data_part") in ("C", "D"):
        text = t("dive.little_variation")
    else:
        text = t({"barely": "dive.varies_barely", "unknown": "dive.varies_unknown"}.get(narrowing, "dive.varies"))
        narrowing = None
    if narrowing == "barely":
        text = seq(text, t("dive.barely"))
    return seq(text, t("dive.few_levels")) if entry.get("curve_identifiable") is False else text


def deep_dives(f: Facts) -> list[Slide]:
    inp = f.inp
    out = []
    n = len(f.every)
    order = sorted(f.every, key=lambda c: -f.spend[c])
    df = _media_channel(f)
    hb, shapes = _hb(f), _spend_levels(f)
    cfg = inp.config or {}
    spend = nat = None
    margin = rules.margin_label(inp.margin)
    if inp.weekly is not None and cfg:
        spend = channel_spend(inp.weekly, cfg)
        nat = spend.groupby(inp.weekly[cfg.get("date_column", "date")]).sum().sort_index()
    for i, c in enumerate(order, 1):
        g = f.grade[c]
        has = [m for m in f.models if c in m.channels]
        k = len(has)
        inc = [m.channels[c].incremental for m in has]
        rois = [(m, m.channels[c]) for m in has]
        returned = inp.per_model(c, "roi")
        lo, hi = min(returned), max(returned)
        where = "above" if lo > f.be else "no_revenue" if hi < 1 else "below" if hi < f.be else "around"
        # Below breakeven, it can still earn back its cost in every model, or only in some.
        perf = t("dive.perf_below_every" if where == "below" and lo > 1 else f"dive.perf_{where}",
                 be=fmt.ratio(f.be), margin=margin)
        # 0.12.1 (grades_wording.md): the grade in the four answers' words.
        head = t("dive.headline", name=f.lab(c), range=fmt.ratio(lo) if f.n == 1 else fmt.ratio_range(lo, hi),
                 where=where, graded=g in GRADES, word=t(f"grade.{g}") if g in GRADES else "", grade=g)
        if c in f.missing:      # nothing here holds "in every model" (0.12.4)
            head, perf = f.ungraded_note([c]), f.puts(c)
        block = four_answers(f, c)
        mr = inp.per_model(c, "mroi")
        nxt = median(mr) if mr else None
        weeks_on = levels = None
        if nat is not None:
            v = nat[c]
            weeks_on = (int((v > 0).sum()), len(v))
        cs = shapes.get(c) or {}
        levels = cs.get("distinct_spend_levels")
        kpis = [[t("dive.spend"), fmt.compact(f.spend[c]), t("label.of_media", share=fmt.pct(f.share[c]))],
                [t("dive.driven"), fmt.money_range(min(inc), max(inc)) if k > 1 else fmt.compact(inc[0]),
                 t("dive.driven_sub", n=k)],
                [t("a7.next"), fmt.ratio(nxt) if nxt is not None else "–", t("dive.next_sub") if k > 1 else ""],
                [t("dive.on_air"), f"{weeks_on[0]} / {weeks_on[1]}" if weeks_on else "–",
                 t("dive.levels", n=levels) if levels else ""]]
        by_model = [[_ename(m), f"{fmt.ratio(ch.roi)}" + (f" ({fmt.ratio_interval(*ch.roi_ci)})" if ch.roi_ci else ""),
                     ENGINE_COLOUR.get(m.engine, "#0B1F33")] for m, ch in rois]
        if block:
            # The four answers follow on their own page; the deep dive keeps
            # the grade, the first step and a pointer (grades written before
            # the four questions keep the paragraph below).
            grade_text = seq(t("dive.word", word=block["words"], grade=g),
                             seq(*block["steps"][0]) if block["steps"] else "", t("dive.next_page"))
        elif c in f.missing:
            grade_text = f.missing_note("step.refit_missing", [c])
        else:
            # Client wording: one sentence per reason (grades.CLIENT_WORDS).
            # The action is grading's own English sentence, from a file
            # written before 0.12.1: translated when the catalogue has it,
            # else quoted and marked as English.
            act = f.action(c)
            act = act and (known(act) or t("dash.own_words", text=act))
            sb = [f.reason_words(c, r) for r in f.reasons(c)]
            also = [f.reason_words(c, r) for r in also_limited_by(inp.headline(c))]
            grade_text = seq(
                t("dive.not_graded") if g == rules.NOT_GRADED else "",
                t("dive.raise", action=act.rstrip(".")) if act else "",
                t("dive.reasons", label=grading_words.CLIENT_SET_BY_LABEL, reasons=seq(*sb)) if sb else "",
                t("dive.reasons", label=grading_words.CLIENT_ALSO_LABEL, reasons=seq(*also)) if also else "")
        regions, regions_text = [], None
        if hb:
            rv = {geo: at_median(hb.results.for_geo(geo).channel_roi(c))["roi"] for geo in hb.results.list_geos()}
            if len(rv) <= 6:
                regions = [[inp.region_label(g_), fmt.ratio(v), _roi_fill(v, f.be)] for g_, v in rv.items()]
            else:   # too many tiles to read: the extremes in words
                hi_g, lo_g = max(rv, key=rv.get), min(rv, key=rv.get)
                regions_text = t("dive.regions", high=inp.region_label(hi_g), high_value=fmt.ratio(rv[hi_g]),
                                 low=inp.region_label(lo_g), low_value=fmt.ratio(rv[lo_g]), n=len(rv))
        weekly, wl = {"series": [], "ymax": 1, "yticks": [], "xticks": []}, []
        if inp.weekly is not None and (cfg.get("geo_column") or inp.one_series):
            w = inp.weekly.sort_values(cfg.get("date_column", "date"))
            geos = [] if inp.one_series else sorted(w[cfg["geo_column"]].unique())
            ymax = 0.0
            if inp.one_series:  # one line, which the chart's title names (0.12.3; national data drew none)
                lines = [("", spend.loc[w.index, c].tolist())]
            elif len(geos) > 5:   # too many lines to read: the national total instead
                lines = [(t("dive.all_regions"), nat[c].tolist())]
            else:
                lines = [(inp.region_label(geo), spend.loc[w[w[cfg["geo_column"]] == geo].index, c].tolist()) for geo in geos]
            for j_, (name, ys) in enumerate(lines):
                colour = CHANNEL_COLOURS[(j_ + 1) % len(CHANNEL_COLOURS)]
                ymax = max(ymax, max(ys))
                weekly["series"].append({"name": name, "colour": colour,
                                         "x": [j / max(len(ys) - 1, 1) for j in range(len(ys))], "y": ys,
                                         "sw": 1.2})
                if name:
                    wl.append([name, colour])
            ymax *= 1.1
            weekly.update(ymax=ymax or 1, yticks=[[x, fmt.tick(x)] for x in _ticks(ymax or 1, 3)])
        vend = None
        funnel = None
        if df is not None:
            rows = df[df["model_channel"] == c]
            tot = float(rows["spend"].sum())
            if tot and "vendor" in rows:
                bv = rows.groupby("vendor").agg(spend=("spend", "sum"), imp=("impressions", "sum"))
                bv = bv.sort_values("spend", ascending=False).head(4)
                vend = {"columns": [{"label": t("dive.vendor"), "w": 0.52},
                                    {"label": t("a4.share"), "w": 0.22, "align": "end"},
                                    {"label": t("a12.cpm", unit=""), "w": 0.26, "align": "end"}],
                        "rows": [{"cells": [{"t": str(vn)}, {"t": fmt.pct(float(r_.spend) / tot)},
                                            {"t": fmt.ratio(float(r_.spend) / float(r_.imp) * 1000) if r_.imp else "–"}]}
                                 for vn, r_ in bv.iterrows()]}
            if tot and "funnel" in rows:
                fs = rows.groupby("funnel")["spend"].sum() / tot
                funnel = t("dive.funnel", list=seq(*(f"{t('a9.stage_name', stage=k)} {fmt.pct(float(v))}"
                                                     for k, v in fs.items()), sep=" · "))
        # response curve: each model's median curve, in the period's currency
        series = []
        xmax = ymax = ymin = 0.0
        for m in has:
            pts = m.results.channels[c].response_curve
            if not pts:
                continue
            pts = list(zip((x for x, _ in pts), m.results.middle_curve(c, [x for x, _ in pts])))
            xmax = max(xmax, pts[-1][0])
            ymax, ymin = max(ymax, max(p[1] for p in pts)), min(ymin, min(p[1] for p in pts))
            series.append((m, pts))
        curve = {"series": [], "ymax": ymax * 1.08 or (0.0 if ymin else 1), "xticks": [], "yticks": [],
                 "today": 0.0, "today_label": ""}
        if series:
            curve["series"] = [{"name": _ename(m), "colour": ENGINE_COLOUR.get(m.engine, "#0B1F33"),
                                "x": [p[0] / xmax for p in pts], "y": [p[1] for p in pts], "sw": 2.2}
                               for m, pts in series]
            curve["yticks"] = [[x, fmt.tick(x)] for x in _ticks(ymax * 1.08, 3)]
            if ymin:        # a curve that falls below zero takes the axis with it (0.12.4)
                curve["ymin"] = ymin * 1.08
                curve["yticks"] += [[-x, fmt.tick(-x)] for x in _ticks(-ymin * 1.08, 3)[1:]
                                    if x > (ymax - ymin) / 20]
            curve["xticks"] = [[x / xmax, fmt.tick(x)] for x in _ticks(xmax, 3)]
            curve["today"] = f.spend[c] / xmax
            curve["today_label"] = t("curves.today", amount=fmt.compact(f.spend[c]))
        pairs = []
        for mg in ((inp.grades or {}).get("models") or {}).values():
            idv = (((mg.get("channels") or {}).get(c) or {}).get("components") or {}).get("identifiability") or {}
            pairs = (idv.get("value") or {}).get("pairs") or pairs
            if pairs:
                break
        avg = median(returned)
        if nxt is None:
            sat = t("dive.no_next")
        else:
            # Both print as 0.00 or less: no return to flatten or to grow (0.12.4).
            sat = t("dive.next_zero" if max(nxt, avg) < 0.005 else
                    "dive.next_low" if nxt < avg / 2 else "dive.next_flat" if nxt < avg else "dive.next_room",
                    next=fmt.ratio(nxt), average=fmt.ratio(avg), same=fmt.ratio(nxt) == fmt.ratio(avg),
                    graded=rules.graded("D"),
                    tail={"D": "weak", "C": "likely"}.get(g, "none"))
        moves = (f.lows(pairs) if len(pairs) <= 3 else
                 t("dive.many", n=len(pairs), a=f.low(pairs[0]), b=f.low(pairs[1])))
        data_txt = _data_line(f.channel_grades(c), moves if pairs else None, f.narrowing(c))
        impl = (t("ans.stop", text=capped(t("move.hold_missing", names=f.low(c), n=1))) if c in f.missing else
                block["buying"] if block else t(f"dive.use_{g if g in GRADES else 'none'}"))
        foot = [t("dive.breakeven", be=fmt.ratio(f.be), margin=margin)]
        if block:
            foot.append(t("answers.standing"))
        out.append(Slide("deepdive", "appendix", t("dive.kicker", i=i, n=n), head, "deepdive.range_and_grade",
                         data={"chart": "line_xy", "kpis": kpis, "by_model": by_model, "grade": g,
                               "grade_text": grade_text, "regions": regions, "weekly": weekly,
                               "regions_text": regions_text, "weekly_legend": wl,
                               "weekly_title": t("dive.weekly_one" if inp.one_series else
                                                 "dive.weekly_regions" if len(wl) > 1 else "dive.weekly"),
                               "vendors": vend, "funnel": funnel, "curve": curve,
                               "curve_note": t("dive.curve_note", currency=inp.currency or "none"),
                               "strip": [[t("dive.performance"), perf], [t("dive.saturation"), sat],
                                         [t("dive.data"), data_txt], [t("region.implication"), impl]]},
                         footnotes=foot))
        if block:
            note = (seq(t("dive.test_note", name=f.low(c), no_design=f.no_design(c)), f.chance_note(c))
                    if c in f.next().short else "")
            out.append(answers_slide(block, t("dive.kicker_grade", i=i, n=n), note))
    return out


GRADES = ("A", "B", "C", "D")


def four_answers(f: Facts, c: str) -> dict | None:
    """The channel's four answers in client words (report.answers), or None
    for a channel or grades file without them, or one some model lacks: its
    answers compare fewer models than the report's."""
    if c in f.missing:
        return None
    g = f.inp.grades or {}
    return answers.answer_block(f.inp.headline(c), g.get("models") or {}, channel=c, lab=f.lab(c),
                                low=f.low(c), lows=f.lows,
                                engine=grade_model_labels(g, {name: ENGINE_LABEL.get(m.engine, m.engine)
                                                              for name, m in f.inp.models.items()}),
                                limits_from=(g.get("buying_limits") or {}).get("from", "default"),
                                one_series=f.inp.one_series)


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
            hit = next((ENGINE_LABEL[key] for word, key in (("Meridian", "meridian"), ("PyMC-Marketing", "pymc"),
                                                            ("Robyn", "robyn"), ("hb", "hb"))
                        if word in eng), eng or mid)
        out[mid] = hit
    return out


def answers_slide(block: dict, kicker: str, test_note: str = "") -> Slide:
    """A deep dive's second page: the four questions, then the grade, the
    buying line and the next steps (approved 2026-12-21). ``test_note``:
    that no test design tried can read the channel, so a step here that
    asks for a test isn't read as one to fund now."""
    cols = [{"label": t("ans.col_question"), "w": 0.19}, {"label": t("ans.col_answer"), "w": 0.23},
            {"label": t("ans.col_found"), "w": 0.36}, {"label": t("ans.col_fix"), "w": 0.22}]
    rows = [{"cells": [{"t": r["question"], "bold": True, "wrap": True},
                       {"t": r["answer"], "chip": r["letter"], "wrap": True},
                       {"t": r["found"], "wrap": True}, {"t": r["fix"], "wrap": True}]}
            for r in block["rows"]]
    below = [[t("ans.grade_line", grade=block["grade"], word=block["words"]), block["buying"]], *block["steps"]]
    return Slide("table", "appendix", kicker, block["headline"], "deepdive.four_answers",
                 data={"columns": cols, "rows": rows, "size": 14, "below": below},
                 footnotes=([test_note] if test_note else []) + [t("answers.standing"), t("ans.limits")])


# A10's example values: the driver, its effect and range, the decimals they
# are written with, and the figure its sentence quotes.
EXAMPLE_DRIVERS = (("price", -1.2, -1.5, -0.9, 1, (1.2, 1)), ("promotion", 0.6, 0.3, 0.9, 1, (0.6, 1)),
                   ("availability", 1.4, 1.0, 1.8, 1, (1.4, 1)), ("distribution", 0.5, 0.1, 0.9, 1, (0.5, 1)),
                   ("competitors", -0.08, -0.15, -0.01, 2, (5, 0)), ("awareness", 0.3, 0.1, 0.5, 1, (0.3, 1)))


def drivers(f: Facts) -> Slide:
    """A10: until the stage 2 driver export passes its validation, example
    values under the banner; the headline makes no claim about this business."""
    rows = [{"cells": [{"t": t(f"a10.{key}"), "bold": True}, {"t": fmt.signed_index(mid, nd)},
                       {"t": t("lift.span", lo=fmt.signed_index(lo, nd), hi=fmt.signed_index(hi, nd))},
                       {"t": t(f"a10.{key}_text", x=fmt.points(*x)), "wrap": True}]}
            for key, mid, lo, hi, nd, x in EXAMPLE_DRIVERS]
    cols = [{"label": t("a10.driver"), "w": 0.22}, {"label": t("a10.effect"), "w": 0.10, "align": "end"},
            {"label": t("a10.range"), "w": 0.17, "align": "end"}, {"label": t("a10.means"), "w": 0.51}]
    return Slide("table", "appendix", t("a10.kicker"), t("a10.headline"), "a10.illustrative",
                 data={"columns": cols, "rows": rows}, footnotes=[t("a10.footnote")],
                 banner=t("why_changed.banner"))


def effectiveness(f: Facts) -> Slide | None:
    df = _media_channel(f)
    if df is None or "impressions" not in df:
        return None
    by = df.groupby("model_channel").agg(spend=("spend", "sum"), imp=("impressions", "sum"))
    cpm, rpm = {}, {}
    for c in f.every:
        if c in by.index and by.loc[c, "imp"] > 0:
            cpm[c] = float(by.loc[c, "spend"]) / float(by.loc[c, "imp"]) * 1000
            if c not in f.missing:
                rpm[c] = f.roi_mid[c] * cpm[c]
    order = [c for c in f.every if c in cpm]
    if not rpm:
        return None
    dear = sorted(order, key=lambda c: -cpm[c])[:2]
    parts = []
    for c in dear:
        if c in f.missing:                    # "unclear" is a C's word
            parts.append(t("a11.missing", name=f.low(c)))
        elif f.roi_lo[c] > f.be:
            parts.append(t("a11.earns", name=f.low(c)))
        elif f.grade[c] in ("C", "D", rules.NOT_GRADED):
            parts.append(t("a11.unclear", name=f.low(c)))
        else:
            parts.append(t("a11.returns", name=f.low(c), value=fmt.ratio(f.roi_mid[c])))
    head = t("a11.headline", names=f.lows(dear), n=len(dear), parts=join(parts))
    cx = max(cpm.values()) * 1.1
    rx = max(rpm.values()) * 1.1
    p1 = {"title": t("a11.cost", unit=fmt.unit(f.inp.currency)),
          "rows": [{"label": f.lab(c), "value": cpm[c], "text": fmt.ratio(cpm[c]), "colour": "#94A3B8"} for c in order],
          "xmax": cx, "label_w": 190, "text_w": 70}
    p2 = {"title": t("a11.revenue"),
          "rows": [{"label": f.lab(c), "value": rpm.get(c, 0.0), "text": fmt.ratio(rpm[c], 0) if c in rpm else "–",
                    "colour": "#0F766E"} for c in order],
          "xmax": rx, "label_w": 190, "text_w": 70}
    gone = [c for c in order if c in f.missing]
    return Slide("hbars", "appendix", t("a11.kicker"), head, "a11.dearest_impressions",
                 data={"chart": "range_rows", "panels": [p1, p2]},
                 footnotes=[*([f.ungraded_note(gone)] if gone else []), t("a11.footnote")])


def vendors(f: Facts) -> Slide | None:
    df = _media_channel(f)
    if df is None or "vendor" not in df:
        return None
    tot = float(df["spend"].sum())
    by = (df.groupby(["vendor", "model_channel"]).agg(spend=("spend", "sum"), imp=("impressions", "sum"))
          .sort_values("spend", ascending=False))
    top = by.head(16)
    head = t("a12.headline", n=len(top), total=by.shape[0], share=fmt.pct(float(top["spend"].sum()) / tot))
    cols = [{"label": t("dive.vendor"), "w": 0.27}, {"label": t("invest.channel"), "w": 0.22},
            {"label": t("a12.spend"), "w": 0.12, "align": "end"},
            {"label": t("a12.share"), "w": 0.14, "align": "end"},
            {"label": t("a12.cpm", unit=fmt.unit(f.inp.currency)), "w": 0.13, "align": "end"},
            {"label": t("a12.grade"), "w": 0.12}]
    rows = []
    for (v, c), r in top.iterrows():
        rows.append({"cells": [{"t": str(v), "bold": True}, {"t": f.lab(c)}, {"t": fmt.compact(float(r.spend))},
                               {"t": fmt.pct(float(r.spend) / tot, 1)},
                               {"t": fmt.ratio(float(r.spend) / float(r.imp) * 1000) if r.imp else "–"},
                               {"t": "", "chip": f.grade[c]}]})
    return Slide("table", "appendix", t("a12.kicker"), head, "a12.top_vendors_share",
                 data={"columns": cols, "rows": rows, "size": 14}, footnotes=[t("a12.footnote")])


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
    cols = [{"label": t("invest.channel"), "w": 0.3}] + [
        {"label": capped(_theme(x)), "w": 0.7 / len(themes), "align": "end"} for x in themes]
    rows = []
    for c, r in by.iterrows():
        tot = float(r.sum())
        rows.append({"cells": [{"t": f.lab(c), "bold": True}] +
                     [{"t": fmt.compact(float(r[x])), "sub": fmt.pct(float(r[x]) / tot)} for x in themes]})
    head = t("a13.headline", themes=join([_theme(x) for x in themes]), names=join([f.low(c) for c in by.index]))
    return Slide("table", "appendix", t("a13.kicker"), head, "a13.theme_split",
                 data={"columns": cols, "rows": rows}, footnotes=[t("a13.footnote")])


def creative_returns(f: Facts) -> Slide:
    # v0.12: an ungraded deck shows no grade, not even an example one
    rows = [{"label": t("a14.row", channel=channel, theme=t(f"theme.{theme}")), "value": mid, "lo": lo, "hi": hi,
             "text": f"{fmt.ratio(mid, 1)} ({fmt.ratio_interval(lo, hi, 1)})",
             "chip": chip if f.graded else rules.NOT_GRADED, "colour": colour}
            for channel, theme, mid, lo, hi, chip, colour in (
                ("tv", "brand_story", 2.4, 1.7, 3.2, "B", "#0F766E"),
                ("tv", "offer_led", 1.9, 1.2, 2.7, "C", "#0F766E"),
                ("video", "brand_story", 1.5, 0.8, 2.3, "C", "#2563EB"),
                ("video", "offer_led", 1.8, 0.9, 2.8, "C", "#2563EB"))]
    side = [[t(f"a14.{k}"), t(f"a14.{k}_text")] for k in ("how", "grades", "use", "status")]
    return Slide("hbars", "appendix", t("a14.kicker"), t("a14.headline"), "a14.illustrative",
                 data={"chart": "range_rows", "panels": [{"rows": rows, "xmax": 4.0, "label_w": 300, "text_w": 130,
                                                          "ticks": [[x, fmt.index(x, 0)] for x in (0, 1, 2, 3, 4)]}],
                       "side": side},
                 banner=t("a14.banner"))


def register_entries(experiments: list[dict], readout_checks: dict | None,
                     grades: dict | None, currency: str | None = None) -> list[dict]:
    """The experiments register, one entry per registry record by start date:
    used as evidence or set aside, and why. Shared by A15 and the
    dashboard's Experiments tab, so both say the same."""
    rc = (readout_checks or {}).get("tests") or {}
    flag, graded, calibrated, refused = {}, set(), set(), set()
    # Per test: whether a model's grade rests on it, why it says nothing about
    # the others, and the faults that stop it from counting (0.12.2).
    says, silent, faults = set(), {}, {}
    for m in ((grades or {}).get("models") or {}).values():
        for ch in (m.get("channels") or {}).values():
            e = (ch.get("components") or {}).get("experiment") or {}
            for r in ((e.get("value") or {}).get("records") or []):
                flag[r["id"]] = r.get("readout_check")
                if r.get("level"):          # the grades gave it an experiment level
                    graded.add(r["id"])
                nothing = next((k for k in ("too_imprecise", "no_direction") if r.get(k)), None)
                if nothing:
                    silent.setdefault(r["id"], []).append(nothing)
                elif r.get("level"):
                    says.add(r["id"])
                for code in r.get("cant_count") or []:
                    faults.setdefault(r["id"], []).append(code)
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
            drift = (rc.get(r["id"]) or {}).get("pre_gap_drift_pct")
            why = seq(t("a15.set_aside"),
                      t("a15.zero") if ci[0] is not None and ci[0] < 0 < ci[1] else "",
                      t("a15.drifted", drift=fmt.signed_pct_points(drift, 2)) if drift is not None else "")
        elif grades is None:
            # v0.12: with no grades nothing is used in them (it said "Used as
            # evidence in the grades"); the test isn't set aside either.
            used = None
            why = t("a15.no_grades")
        elif r["id"] in graded:
            used = True
            # v0.12: a test calibration refused (and no model was calibrated
            # on) said only "Used as evidence in the grades".
            why = t("a15.as_check" if r["id"] in refused - calibrated else "a15.used")
            if flag.get(r["id"]) in ("warn", "fail"):
                why = seq(why, t("a15.flagged"))
            elif r["id"] in silent and r["id"] not in says:
                # Only when it says nothing about every model: it can confirm
                # or contradict one and be too imprecise for another.
                about = t("a15.imprecise" if "too_imprecise" in silent[r["id"]] else "a15.no_direction")
                why = seq(t("a15.adjusted"), about) if r["id"] in calibrated else \
                    seq(why, about) if r["id"] in refused else about
            if r["id"] in faults:           # sound for one model, not for another
                said = r["id"] in silent and r["id"] not in says and flag.get(r["id"]) not in ("warn", "fail")
                why = seq(why, t("a15.adjusted") if r["id"] in calibrated and not said else "",
                          t("a15.cant_count_some", why=faults[r["id"]][0]))
        elif r["id"] in faults:
            used = False
            why = seq(t("a15.adjusted") if r["id"] in calibrated else "",
                      t("a15.cant_count", why=faults[r["id"]][0]))
        else:
            # v0.12: only a test the grades gave a level to is evidence; it said
            # "Used as evidence in the grades" for every record not set aside.
            used = False
            if not (r.get("lift") or r.get("interaction")):
                why = t("a15.not_analysed")
            else:
                why = t("a15.factorial" if r.get("design_type") == "factorial" else "a15.not_compared")
        status = ("used" if used else "not graded" if used is None
                  else "set aside" if r.get("exclude_from_calibration") else "not used")
        out.append({"record": r, "used": used, "status": status, "why": why,
                    # v0.12: a missing estimate read "0.0%"; a record with no
                    # percentage shows its lift in money (audit item 39).
                    "lift_pct": lp["text"] if lp else "–",
                    "lift_pct_range": lp["span"] if lp else ""})
    return out


def register(f: Facts) -> Slide | None:
    entries = register_entries(f.inp.experiments, f.inp.readout_checks, f.inp.grades, f.inp.currency)
    if not entries:
        return None
    cols = [{"label": t("a15.test"), "w": 0.20}, {"label": t("label.region"), "w": 0.10},
            {"label": t("a15.start"), "w": 0.12}, {"label": t("a15.lift"), "w": 0.15},
            {"label": t("a17.status"), "w": 0.10}, {"label": t("a15.why"), "w": 0.33}]
    rows = []
    for e in entries:
        r = e["record"]
        geos = (r.get("geos") or {}).get("treatment", [])
        rows.append({"cells": [{"t": _test_name(f, r), "bold": True},
                               {"t": _listed(f.inp.region_label(g) for g in geos)},
                               {"t": r["start_date"], "sub": t("a15.weeks", n=r.get("weeks"))},
                               {"t": e["lift_pct"], "sub": e["lift_pct_range"]},
                               {"t": t("a15.is_" + e["status"].replace(" ", "_")),
                                "tone": {"used": "up", "set aside": "down"}.get(e["status"]), "bold": True},
                               {"t": e["why"], "wrap": True}]})
    n = {s: sum(e["status"] == s for e in entries) for s in ("used", "set aside", "not used")}
    head = (t("a15.headline_ungraded", n=len(entries), aside=n["set aside"]) if f.inp.grades is None else
            t("a15.headline", n=len(entries), used=n["used"], aside=n["set aside"], unused=n["not used"]))
    return Slide("table", "appendix", t("a15.kicker"), head, "a15.used_and_set_aside",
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
    read = t("a15.read_all" if two == n else "a15.read_none" if two == 0 else "a15.read_some", n=n, some=two)
    checked = t("a15.drift_all" if drift == n else "a15.drift_none" if drift == 0 else "a15.drift_some", n=n, some=drift)
    return seq(read, checked, t("a15.aside_note"))


def _data_limits(f: Facts, first: dict) -> dict[str, list[str]]:
    """The channels each data limit holds back, by the end of its ``a16.``
    key; none when a data finding stopped the checks."""
    pairs, little, few = [], [], []
    for c in f.every if not (f.inp.grades or {}).get("data_blocked") else ():
        entry = first.get(c) or {}
        v = ((entry.get("components") or {}).get("identifiability") or {}).get("value") or {}
        if v.get("pairs"):
            pairs.append(c)
        elif v.get("data_part") in ("C", "D") or v.get("on_air_share") is None or v.get("within_geo_cv") is None:
            little.append(c)
        if entry.get("curve_identifiable") is False:
            few.append(c)
    # Varied enough, and still the data hardly moved the estimate (0.12.4).
    named = {*pairs, *little, *few}
    barely = [c for c in f.every if c not in named and f.narrowing(c) == "barely"]
    return {"moves": pairs, "little": little, "few": few, "barely": barely}


def _data_checks_head(f: Facts, limits: dict[str, list[str]]) -> str:
    """A16's heading from every data limit the grades record, not only the
    pairs: it said "the data doesn't hold the grades back" on business C,
    whose search and TV curves are capped for too few spend levels (v0.12
    audit, item 38). Drafted for approval."""
    if (f.inp.grades or {}).get("data_blocked"):
        return t("a16.blocked")
    held = {c for cs in limits.values() for c in cs}
    if not held:
        return t("a16.none", n=len(f.every))
    parts = []
    for key, cs in limits.items():
        if cs:
            parts.append(t(f"a16.{key}", names=f.lows(cs, cap=not parts), n=len(cs)))
    return t("a16.headline", n=len(held), total=len(f.every), parts=_clauses(*parts))


def data_checks(f: Facts) -> Slide | None:
    g = (f.inp.grades or {}).get("models") or {}
    if not g:
        return None
    # Checks on the spend itself, the same for every model: each channel's
    # come from the first graded model that has it.
    first = {}
    for m in g.values():
        for c, entry in (m.get("channels") or {}).items():
            first.setdefault(c, entry)
    cols = [{"label": t("invest.channel"), "w": 0.18}, {"label": t("dive.on_air"), "w": 0.12, "align": "end"},
            {"label": t("a16.levels"), "w": 0.11, "align": "end"},
            {"label": t("a16.variation"), "w": 0.12, "align": "end"},
            {"label": t("a16.high_weeks"), "w": 0.15}, {"label": t("a16.moves_with"), "w": 0.24},
            {"label": t("a16.grade"), "w": 0.08}]
    shapes = _spend_levels(f)
    limits = _data_limits(f, first)
    rows = []
    for c in f.every:
        comp = (first.get(c) or {}).get("components") or {}
        idv = (comp.get("identifiability") or {}).get("value") or {}
        kb = [e.get("id") for e in ((comp.get("kb") or {}).get("value") or {}).get("entries") or []]
        cs = shapes.get(c) or {}
        share = idv.get("on_air_share")
        rows.append({"cells": [{"t": f.lab(c), "bold": True},
                               {"t": fmt.pct(share) if share is not None else "–"},
                               {"t": str(cs.get("distinct_spend_levels", "–"))},
                               {"t": fmt.index(idv["within_geo_cv"], 2) if idv.get("within_geo_cv") is not None else "–"},
                               {"t": t("a16.yes" if "flighted-channels-run-in-high-weeks" in kb else "a16.no")},
                               {"t": _listed(f.lab(p) for p in idv.get("pairs") or []) or "–", "wrap": True},
                               {"t": "", "chip": f.grade[c]}]})
    return Slide("table", "appendix", t("a16.kicker"), _data_checks_head(f, limits), "a16.pairs_explain_grades",
                 data={"columns": cols, "rows": rows, "size": 14},
                 footnotes=[seq(t("a16.footnote_one" if f.inp.one_series else "a16.footnote"),
                                t("a16.footnote_barely") if limits["barely"] else "")])


def _rhat_cell(engine: str, h: dict) -> str:
    """Robyn has no sampler, so R-hat doesn't apply to it. An undefined R-hat
    fails; one the export doesn't record is not assessed."""
    rh = h.get("max_r_hat")
    if engine == "robyn":
        return t("a17.not_applicable")
    if rh is None and not h.get("r_hat_undefined"):
        return t("a17.not_recorded")
    return fmt.rhat(rh) if rh is not None and math.isfinite(rh) else t("a17.undefined")


BENCHMARK_COMMAND = "rapid-mmm-benchmark-arima --config fit_config.json --out arima"


def _weeks_left_out(f: Facts) -> bool:
    """Whether any model left weeks out of its fit: the forecast covers those
    weeks, so models fitted on every week have none to compare."""
    return any("dates" in ((f.inp.health.get(m.key) or {}).get("holdout_window") or {}) for m in f.models)


def no_media_steps(f: Facts) -> str | None:
    """How to compare the models with a forecast that uses no media, when none
    is there. Printed by the report command and nowhere else: every file it
    writes can go to a client, speaker notes included."""
    if f.inp.benchmarks:
        return None
    # Not "install rapid-mmm[arima]": uv keeps only the extras the latest
    # install names, so that would take hb and PyMC-Marketing away.
    steps = ["have the [arima] extra, which rapid-mmm[standard] includes (rapid-mmm doctor says whether it's there, "
             "and how to add it)", f"run {BENCHMARK_COMMAND} with the models' fit config",
             'add "benchmark": "arima" to the run file (the folder\'s path from the run file) and build the report again']
    if not _weeks_left_out(f):
        steps.insert(0, 'refit them with a "holdout" in their fit config, so that the last weeks are left out')
    return ("the models weren't compared with a forecast that uses no media. To compare them: "
            + "; ".join(f"{i}. {step}" for i, step in enumerate(steps, 1)) + ".")


def _against_no_media(f: Facts) -> str:
    """Whether each model predicts better than a forecast with no media
    (``evidence.media_adds``), or that nothing says so (issue 128)."""
    if not f.inp.benchmarks:
        return seq(t("a17.media_none", n=len(f.models)),
                   "" if _weeks_left_out(f) else t("a17.media_none_refit", n=len(f.models)))
    said, better, apart, favoured, rough = [], [], [], [], False
    for m in f.models:
        adds = [a for a in f.inp.media_adds[m.key] if a.get("comparable")]
        for a in unbeaten(adds):
            said.append(t("a17.media_same" if a["verdict"] == "about the same" else "a17.media_worse",
                          model=_ename(m), error=fmt.pct(a["mmm"]["mape"], 1), other=fmt.pct(a["no_media"]["mape"], 1)))
        if not adds:
            apart.append(_ename(m))
        elif not unbeaten(adds):
            better.append(_ename(m))
        if any(a.get("holdout_clean") is False for a in adds):
            favoured.append(_ename(m))
        rough = rough or any("benchmark_caveat" in a for a in adds)
    if better:
        said.append(t("a17.media_better", models=join(better), n=len(better)))
    if apart:
        said.append(t("a17.media_apart", models=join(apart), n=len(apart)))
    if favoured:
        said.append(t("a17.media_favoured", models=join(favoured), n=len(favoured)))
    if rough:
        said.append(t("a17.media_rough"))
    return seq(t("a17.media"), *said)


def _media_cell(adds: list[dict]) -> dict:
    """A model's result against no media, for the table: its worst one."""
    adds = [a for a in adds if a.get("comparable")]
    if not adds:
        return {"t": t("a17.vs_apart")}
    weak = unbeaten(adds)
    if not weak:
        return {"t": t("a17.vs_better"), "tone": "up"}
    worse = any(a["verdict"] == "worse" for a in weak)
    return {"t": t("a17.vs_worse" if worse else "a17.vs_same"), "tone": "down" if worse else "warn"}


def health(f: Facts) -> Slide:
    from .. import __version__
    from ..health_rules import RHAT_PASS as PASS_R_HAT, RHAT_REVIEW as REVIEW_R_HAT, docs_url
    inp = f.inp
    cols = [{"label": t("a17.model"), "w": 0.22}, {"label": t("a17.status"), "w": 0.10},
            {"label": t("a17.verdict"), "w": 0.22}, {"label": t("a17.rhat"), "w": 0.12, "align": "end"},
            {"label": t("a17.divergences"), "w": 0.12, "align": "end"},
            {"label": t("a17.roi"), "w": 0.22, "align": "end"}]
    if inp.benchmarks:
        for col, w in zip(cols, (0.18, 0.10, 0.18, 0.11, 0.11, 0.17)):
            col["w"] = w
        cols.insert(3, {"label": t("a17.vs"), "w": 0.15})
    rows = []
    for m in f.models:
        h = inp.health.get(m.key) or {}
        rows.append({"cells": [{"t": _ename(m), "bold": True}, {"t": rules.health_status(m.status), "bold": True,
                                                                "tone": "up" if m.status == "PASS" else "warn"},
                               {"t": rules.health_verdict(m.status)}, {"t": _rhat_cell(m.engine, h)},
                               {"t": str(h.get("divergences", "–"))},
                               {"t": fmt.ratio(m.roi) + (f" ({fmt.ratio_interval(*m.roi_ci)})" if m.roi_ci else "")}
                               if m in f.whole else {"t": "–", "sub": t("missing.health", names=f.lows(
                                   [c for c in f.missing if c not in m.channels]))}]})
    for key, lo in inp.left_out_health.items():
        h = lo["health"]
        st = lo.get("status", "FAIL")
        failing = [rules.low_check(ck["name"]) for ck in (h.get("checks") or [])
                   if ck.get("status") == "FAIL" and ck.get("name")]
        rows.append({"muted": True, "cells": [
            {"t": t("a17.another", model=ENGINE_LABEL.get(lo["engine"], lo["engine"])), "bold": True},
            {"t": rules.health_status(st), "tone": "down", "bold": True},
            {"t": t("a17.failing", checks=join(failing) or t("a17.standard")) if st == "FAIL"
             else t("a17.no_diagnostics")},
            {"t": _rhat_cell(lo["engine"], h)},
            {"t": str(h.get("divergences", "–"))}, {"t": t("a17.left_out")}]})
    if inp.benchmarks:
        for m, row in zip([*f.models, *inp.left_out_health], rows):
            row["cells"].insert(3, {"t": "–"} if row.get("muted") else _media_cell(inp.media_adds[m.key]))
    n_ok = len(f.models)
    n_out = sum(lo.get("status", "FAIL") == "FAIL" for lo in inp.left_out_health.values())
    n_unknown = len(inp.left_out_health) - n_out
    n_pass = sum(m.status == "PASS" for m in f.models)
    lead = t("a17.lead_all" if n_pass == n_ok else "a17.lead_none" if n_pass == 0 else "a17.lead_some",
             n=n_ok, passed=n_pass, rest=n_ok - n_pass)
    if n_unknown:
        gone = ([t("a17.fail", n=n_out)] if n_out else []) + [t("a17.unknown", n=n_unknown)]
        head = t("a17.headline_gone", lead=lead, gone=join(gone), n=n_out + n_unknown)
    else:
        head = t("a17.headline_out", lead=lead, n=n_out) if n_out else t("a17.headline", lead=lead)
    robyn_shown = any(m.engine == "robyn" for m in f.models) or any(
        lo["engine"] == "robyn" for lo in inp.left_out_health.values())
    short = [_ename(m) for m in f.models if missing_weeks.marked(m.results.model_health())]
    return Slide("table", "appendix", t("a17.kicker"), head, "a17.pass_and_left_out",
                 data={"columns": cols, "rows": rows,
                       "foot_link": {"t": t("a17.definition", version=__version__), "href": docs_url()}},
                 footnotes=[seq(t("a17.footnote", **{"pass": fmt.index(PASS_R_HAT, 2)},
                                  review=fmt.index(REVIEW_R_HAT, 2)), t("a17.robyn") if robyn_shown else ""),
                            _against_no_media(f)]
                 + ([t("a17.regions")] if any(regions.failed(lo["health"]) for lo in inp.left_out_health.values())
                    else [])
                 + ([t("a17.weeks", models=join(short), n=len(short))] if short else [])
                 + [data_check.sentence(r, _ename(m), {c: f.low(c) for p in r["problems"] for c in p.get("channels", [])},
                                       inp.region_label)
                    for m in f.models if (r := data_check.recorded(m.results.model_health()))]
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
    plot = {"series": [{"name": t("label.revenue"), "colour": "#0B1F33",
                        "x": [i / max(len(ys) - 1, 1) for i in range(len(ys))],
                        "y": ys}], "ymax": ymax, "yticks": [[x, fmt.tick(x)] for x in _ticks(ymax, 3)], "xticks": xt}
    used = [r for r in inp.experiments if not r.get("exclude_from_calibration")]
    if used:
        r = used[0]
        a = next((i for i, d in enumerate(dates) if d >= r["start_date"]), None)
        b = next((i for i, d in enumerate(dates) if d > r["end_date"]), len(dates) - 1)
        if a is not None:
            plot["band"] = [a / max(len(ys) - 1, 1), b / max(len(ys) - 1, 1),
                            t("a18.window", name=f.lab(r["channel"]))]
    geos = (sorted(inp.weekly[inp.config["geo_column"]].unique())
            if inp.config.get("geo_column") and not inp.one_series else [])
    side = [[fmt.compact(sum(ys)), t("a18.revenue")], [fmt.compact(f.total_spend), t("a18.spend")],
            [str(len(f.every)), t("a18.channels")]]
    if geos:
        side.append([str(len(geos)), t("a18.regions", names=_listed(inp.region_label(g) for g in geos))])
    side.append([str(len(inp.experiments)), t("a18.tests", n=len(inp.experiments), used=len(used))])
    return Slide("lines", "appendix", t("a18.kicker"),
                 t("a18.headline", weeks=len(ys), regions=len(geos), used=len(used)), "a18.weeks_regions_tests",
                 data={"chart": "line", "plot": plot, "side": side},
                 footnotes=[t("a18.footnote_one" if inp.one_series else "a18.footnote")])


def glossary(f: Facts) -> Slide:
    # The four questions and the standing line only where a grade carries
    # them (an ungraded run, or grades from before 0.12.1, has none).
    four = any(f.inp.headline(c).get("questions") for c in f.channels)
    scale = t("a19.scale", **{g.lower(): t(f"grade.{g}") for g in GRADES})
    terms = [[t("label.per_unit"), t("a19.per_unit_text")], [t("a7.next"), t("a19.next_text")],
             [t("a19.range"), t("a19.range_text")],
             [t("a19.breakeven"), t("a19.breakeven_text", margin=rules.margin_label(f.inp.margin), be=fmt.ratio(f.be))],
             [t("a19.base"), t("a19.base_text")]]
    panels = [{"title": t("a19.models", n=f.n),
               "lines": [t("a19.models_text", n=f.n, names=join([_ename(m) for m in f.models]))]},
              {"title": t("a19.health"), "lines": [t("a19.health_text")]},
              {"title": t("a19.grades"), "lines": [seq(scale, t("a19.questions") if four else "", t("a19.rules"),
                                                       t("answers.standing") if four else "")]},
              {"title": t("a19.tests"), "lines": [t("a19.tests_text")]},
              {"title": t("a19.terms"), "lines": terms},
              {"title": t("a19.scenarios"), "lines": [
                  t("a19.scenarios_text_one" if f.inp.one_series else "a19.scenarios_text")]}]
    # The run file's own notes on the data (business D: a region-week only
    # Meridian masks), as the dashboard's Overview shows them.
    chans = set().union(*(m.channels for m in f.inp.models.values())) if f.inp.models else set()
    notes = run_notes(f.inp.run, {c: f.lab(c) for c in chans})
    return Slide("panels", "appendix", t("a19.kicker"), t("a19.headline"), "a19.fixed",
                 data={"panels": panels, "cols": 3},
                 footnotes=[t("a19.data_note", note=n) for n in notes])


def build(f: Facts) -> tuple[list[Slide], list[str]]:
    """The appendix, in the reference's order (A7b after A7)."""
    out, notes = [], []
    # Why a slide built on the models with every channel is left out (0.12.4).
    lacking = {}
    if f.missing and _regions_left_out(f):
        lacking = dict.fromkeys(("regions_compared", "regions_overview", "region_returns", "region_slides"),
                                "no model with regions includes every channel")
    if f.missing and len(f.whole) < 2:
        lacking["engine_agreement"] = "fewer than two models include every channel"

    def add(s, name):
        if not s and name in lacking:
            notes.append(f"{name}: left out ({lacking[name]}).")
        elif s is None:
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
    if steps := no_media_steps(f):
        notes.append(steps)
    add(data_overview(f), "data_overview")
    add(glossary(f), "glossary")
    return out, notes
