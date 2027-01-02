"""What the data check found, as the page says it.

Each finding becomes sentences the page has in every language, by key, with
the figures they need. The figures are the check's own ``details``, and
nothing is judged again here. A finding with no sentence of its own goes out
as the check wrote it, in English.

A value of a sentence is a word or a number as it stands, or one of these:
``{"figure"}``, a number to write with the reader's marks; ``{"weekday"}``, a
date to name the day of; ``{"code"}``, a setting's name; ``{"list"}``, several
values, each perhaps a sentence with values of its own.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from ..diagnose import checks, contents
from ..diagnose.checks import _below_limit, _label
from ..diagnose.contents import MAX_NAMED, _figure, _times

Sentence = tuple[str, dict]             # a text's key, after "wizard.finding.", and its values
GROUPS = {"block": "fix_first", "warn": "weigh", "pass": "passed", "not applicable": "not_checked"}
QUESTIONNAIRE = "readiness.questionnaire"


@dataclass(frozen=True)
class About:
    """What a sentence needs besides its own check's details."""

    outcome: str
    media: frozenset[str]               # the columns with media spend
    region_column: bool
    regions: int
    weeks: int
    misdated: bool                      # a week is dated on another day than the rest

    @property
    def by_region(self) -> str:
        """Whether the check compared regions: with one, it can't."""
        return "yes" if self.regions > 1 else "no"


def for_page(result: dict, roles: dict) -> dict:
    """The check's answer (``run_check``), for the setup whose columns have
    these ``roles``: its verdict, its figures, and what to say on each check."""
    data, found = result["data"], result["checks"]
    about = About(roles["outcome"], frozenset(roles["channels"]), roles["geo"] is not None, data["geos"], data["weeks"],
                  any("date" in c["details"] for c in found if c["check"] == "structure.cadence"))
    groups: dict[str, list] = {name: [] for name in GROUPS.values()}
    stopped = result["verdict"] == "not ready"
    unanswered = False
    for check in found:
        if check["check"] == "structure.cadence" and check["details"].get("steps") == []:
            continue                    # a file with a single date: what the check says of its history covers it
        if check["check"] == QUESTIONNAIRE and "file" not in check["details"]:
            unanswered = True           # the page doesn't ask these questions yet, so this is no finding about the file
        elif not (stopped and check["status"] == "not applicable"):          # those wait for the correction
            groups[GROUPS[check["status"]]].append(_said(check, about))
    return {"verdict": result["verdict"], "weeks": data["weeks"], "regions": data["geos"] if about.region_column else None,
            "channels": len(data["channels"]), **groups, "waiting": stopped, "unanswered": unanswered}


def _said(check: dict, about: About) -> dict:
    """The check's paragraphs, each a list of sentences, or its own English."""
    name = check["check"]
    say = PASSED.get(name) if check["status"] == "pass" else FOUND.get(name)
    said = say(check["details"], about) if say else None
    if not said:
        return {"check": name, "english": check["finding"]}
    paragraphs = said if isinstance(said[0], list) else [said]
    return {"check": name, "said": [[list(one) for one in paragraph] for paragraph in paragraphs]}


# ------------------------------------------------------------------ values

def _number(text: str) -> dict:
    return {"figure": text}


def _listed(items: Sequence, by: str = "comma", more: int = 0, rest: str = "more") -> dict:
    """``by``: comma, semicolon, or, or "list" for a comma that French writes as
    a semicolon. ``more``: how many there are besides, said with ``rest``."""
    return {"list": list(items), "by": by, **({"more": [rest, {"n": more}]} if more > 0 else {})}


def _named(items: Sequence, by: str = "semicolon", rest: str = "more") -> dict:
    """The first few, as the command names them."""
    return _listed(items[:MAX_NAMED], by, len(items) - MAX_NAMED, rest)


def _labels(names: Sequence[str]) -> dict:
    return _listed([_label(n) for n in names])


def _under(value: float, limit: float, *finer: str) -> dict | None:
    """A share or a spread under its limit, or None where no number shows it:
    the command then writes "just under", which has no text here."""
    shown = _below_limit(value, limit, *finer)
    return None if shown.startswith("just") else _number(shown.removesuffix("%"))


def _place(week: dict, about: About) -> dict:
    return {"by_region": about.by_region, "region": week["region"] or "", "date": week["date"], "row": week["row"],
            "value": _number(_figure(week["value"]))}


# ---------------------------------------------------- 1. the file's structure

def _dates(d: dict, about: About) -> list[Sentence] | None:
    if "date" in d:
        return [("dates.day", {"date": d["date"], "row": d["row"], "day": {"weekday": d["date"]},
                               "usual": {"weekday": d["write"]}, "write": d["write"]})]
    if "weeks_missing" in d:
        before, after = d["first_gap"]
        return [("dates.gap", {"n": d["weeks_missing"], "by_region": about.by_region, "from": before, "to": after})]
    steps = d["steps"]
    return [("dates.steps", {"n": steps[-1], "steps": _listed([str(s) for s in steps], "or")})] if steps else None


def _rows(d: dict, about: About) -> list[Sentence] | None:
    if "missing_weeks" not in d:        # one region's name written in two ways
        return None
    lost, weeks, opened = d["missing_weeks"], d["missing_dates"], d["first_weeks"]
    if len(lost) == 1:
        (region, n), = lost.items()
        said = [("rows.one", {"n": n, "region": region, "weeks": _listed(weeks[region], more=n - len(weeks[region]))})]
    else:
        where = [("rows.region", {"region": g, "week": weeks[g][0], "n": n - 1}) for g, n in lost.items()]
        said = [("rows.several", {"n": _number(f"{sum(lost.values()):,}"), "regions": len(lost),
                                  "where": _named(where, "comma")})]
    if about.misdated:
        said.append(("rows.misdated", {}))
    if len(opened) == 1:
        (region, week), = opened.items()
        said.append(("rows.late", {"region": region, "week": week}))
    elif opened:
        said.append(("rows.late.several", {"regions": _named([f"{g} {w}" for g, w in opened.items()], "comma"),
                                           "week": max(opened.values())}))
    return said


def _repeats(d: dict, about: About) -> list[Sentence]:
    n = d["repeated"]
    return [("repeats" if about.region_column else "repeats.no_region",
             {"n": n, "rows": _number(f"{n:,}"), "week": d["rows"][0]})]


def _cells(d: dict, about: About) -> list[list[Sentence]]:
    said = []
    for cell in d["cells"]:
        problem, column = cell["problem"], cell["column"]
        if problem == "negative" and column == about.outcome:
            problem = "negative_outcome"
        elif problem == "empty" and column in about.media:
            problem = "empty_spend"
        like_it = cell["rows"] - 1
        said.append([(f"cell.{problem}", {k: cell[k] for k in ("column", "row", "value")}),
                     *([("cell.more", {"n": like_it, "rows": _number(f"{like_it:,}")})] if like_it else [])])
    return said


def _monthly(d: dict, about: About) -> list[Sentence] | None:
    names = d["looks_monthly"]
    return None if d["declared_but_weekly"] else [("monthly", {"n": len(names), "columns": _labels(names)})]


def _history(d: dict, about: About) -> list[Sentence]:
    n = d["weeks"]
    how = ("too_short" if n < checks.HISTORY_BLOCK else "short" if n < checks.HISTORY_RECOMMENDED else
           "good" if n < checks.HISTORY_IDEAL else "ideal")
    return [(f"history.{how}", {"n": n})]


def _no_spend(d: dict, about: About) -> list[Sentence]:
    never = d.get("no_spend")
    if never:
        return [("no_spend", {"n": len(never), "channels": _labels(never)})]
    runs = [("dark.channel", {"channel": _label(c), "n": n}) for c, n in d["longest_dark_run"].items()]
    return [("dark", {"channels": _listed(runs, "list")})]


def _spike(key: str) -> Callable[[dict, About], list[Sentence] | None]:
    def say(d: dict, about: About) -> list[Sentence] | None:
        spikes = d["spikes"]
        if any(s.get("columns", 1) > 1 for s in spikes):         # a channel of several columns: this page never sets one up
            return None
        weeks = [("spike", {"column": s["column"], **_place(s, about)}) for s in spikes]
        return [(key, {"n": len(weeks), "weeks": _named(weeks)})]
    return say


# ------------------------------------------------- 2. what is inside the file

def _high(d: dict, about: About) -> list[Sentence]:
    weeks = [("high.week", {"column": w["column"], "times": _number(_times(w["times"])), **_place(w, about)})
             for w in d["weeks"]]
    return [("high", {"weeks": _named(weeks)})]


def _far(d: dict, about: About) -> list[Sentence]:
    weeks = [("far.week", {"column": about.outcome, "times": _number(_times(w["times"])), **_place(w, about)})
             for w in d["weeks"]]
    return [("far", {"weeks": _named(weeks)}), *([("far.short", {})] if about.weeks < checks.HISTORY_RECOMMENDED else [])]


def _pauses(d: dict, about: About) -> list[Sentence]:
    runs = [("pause.channel", {"channel": _label(r["channel"]), "by_region": about.by_region, "region": r["region"] or "",
                               "n": r["weeks"], "date": r["first_week"]}) for r in d["runs"]]
    return [("pause", {"pauses": _named(runs)})]


def _starts_and_stops(d: dict, about: About) -> list[list[Sentence]]:
    return [[(f"{f['what']}s", {"channel": _label(f["channel"]), "date": f["week"], "n": f["weeks_without_spend"]})]
            for f in d["found"]]


def _units(d: dict, about: About) -> list[Sentence]:
    times, outcome = d["outcome_per_spend"], about.outcome
    if d["kind"] == "count" or times > contents.MONEY_HIGH:
        return [("units.count" if d["kind"] == "count" else "units.more",
                 {"outcome": outcome, "times": _number(_times(times))})]
    return [("units.less", {"outcome": outcome, "total": _number(_figure(d["outcome_total"])),
                            "media": _number(_figure(d["media_total"])), "money": "yes" if d["kind"] else "no"})]


# ------------------------------------------------ 3. what a model can tell apart

def _unusual(d: dict, about: About) -> list[Sentence] | None:
    if not d["ran"]:
        return [("unusual.one_series", {})] if about.regions < 2 else None
    if d["explained"] or d.get("expected") or d.get("drivers_not_in_data"):       # from declarations this page doesn't write
        return None
    events = [("unusual.event", {"region": e["geo"], "n": e["weeks"], "from": e["first_week"], "to": e["last_week"],
                                 "direction": e["direction"], "size": _number(f"{e['largest_residual_pct']:+.0f}")})
              for e in d["events"]]
    if not events:
        return [("unusual.none", {})]
    return [("unusual", {"n": len(events), "events": _listed(events, "semicolon"), "setting": {"code": "exclude_geo_weeks"}})]


def _levels(d: dict, about: About) -> list[Sentence]:
    said = [("levels.channel", {"channel": _label(c), "n": levels["levels"], "range": _number(f"{levels['range'] or 0:.1f}")})
            for c in d["flagged"] for levels in [d["spend_levels"][c]]]
    return [("levels", {"channels": _listed(said, "list")})]


def _rare(d: dict, about: About) -> list[Sentence] | None:
    shares = {c: _under(d["on_air_share"][c], checks.MIN_ON_AIR_SHARE, ".0%", ".1%") for c in d["flagged"]}
    said = [("rare.channel", {"channel": _label(c), "share": share}) for c, share in shares.items()]
    return [("rare", {"channels": _listed(said, "list")})] if all(shares.values()) else None


def _flat(d: dict, about: About) -> list[Sentence] | None:
    spreads = {c: _under(d["within_geo_cv"][c], checks.MIN_WITHIN_GEO_CV, ".2f", ".3f") for c in d["flagged"]}
    said = [("flat.channel", {"channel": _label(c), "value": spread}) for c, spread in spreads.items()]
    return [("flat", {"by_region": about.by_region, "channels": _listed(said, "list")})] if all(spreads.values()) else None


def _flights(d: dict, about: About) -> list[Sentence]:
    said = [("flights.channel", {"channel": _label(c), "share": _number(f"{(d['outcome_ratio'][c] - 1) * 100:.0f}"),
                                 "first": "yes" if c == d["flagged"][0] else "no"}) for c in d["flagged"]]
    return [("flights", {"channels": _listed(said, "list")})]


def _inflation(d: dict, about: About) -> list[Sentence]:
    over = {c: v for c, v in sorted(d["vif_within_geo"].items()) if v is None or v > checks.MAX_VIF}
    said = [("vif.channel", {"channel": _label(c), "value": "none" if v is None else _number(f"{v:,}")})
            for c, v in over.items()]
    return [("vif", {"by_region": about.by_region, "channels": _listed(said, "list")})]


def _pairs(d: dict, about: About) -> list[Sentence]:
    said = []
    for q in d["pairs"]:
        r = q["raw"] or q["after_carryover"]
        said.append(("pairs.pair" if about.by_region == "yes" else "pairs.one_series", {
            "one": _label(q["a"]), "two": _label(q["b"]), "within": _number(f"{r['within_geo']:.2f}"),
            "national": _number(f"{r['national']:.2f}"), "late": "yes" if q["only_after_carryover"] else "no",
            "alike": "yes" if q["regions_cannot_separate"] else "no"}))
    return [("pairs", {"by_region": about.by_region, "pairs": _named(said, rest="pairs.more")})]


def _condition(d: dict, places: int) -> dict | str:
    """With one channel an exact mix of others it is infinite, or as large as rounding leaves it."""
    value = d["condition_number"]
    return _number(f"{value:,.{places}f}") if value < 1e12 else "∞"


def _demand(d: dict, about: About) -> list[Sentence]:
    said = []
    for c in d["flagged"]:
        share = d["seasonal_share"][c]
        if share >= checks.SEASONAL_SHARE:
            said.append(("demand.season", {"channel": _label(c), "share": _number(f"{share * 100:.0f}")}))
        else:
            said.append(("demand.temperature", {"channel": _label(c), "by_region": about.by_region,
                                                "r": _number(f"{d['temperature_r'][c]:.2f}")}))
    return [("demand", {"channels": _listed(said, "list")})]


def _mediators(d: dict, about: About) -> list[Sentence] | None:
    if d["declared"]:                   # in a config this page doesn't write
        return None
    said, found, few = [], d["undeclared"], d.get("not_judged")
    if found:
        shares = [("mediators.control", {"control": _label(c), "share": _number(f"{d['r_squared'][c] * 100:.0f}")})
                  for c in found]
        said.append(("mediators", {"n": len(found), "by_region": about.by_region, "controls": _listed(shares)}))
    if few:
        said.append(("mediators.too_short", {"controls": _labels(few)}))
    return said


# ------------------------------------------------------------------ by check

def _just(key: str, national: str | None = None) -> Callable[[dict, About], list[Sentence]]:
    """A sentence whose only value is the outcome's name. ``national``: the
    one for data with nothing to compare a region with."""
    return lambda d, about: [(key if national is None or about.by_region == "yes" else national, {"outcome": about.outcome})]


FOUND = {
    "structure.cadence": _dates,
    "structure.competitor_media": lambda d, about: [
        ("competitor", {"n": len(d["columns"]), "columns": _listed(list(d["columns"]))})],
    "structure.monthly_columns": _monthly,
    "structure.history": _history,
    "structure.currency": _just("currency.none"),
    "structure.duplicates": _repeats,
    "structure.gaps": _rows,
    "structure.values": _cells,
    "structure.zero_spend": _no_spend,
    "structure.spend_spike": _spike("spike.spend"),
    "structure.outcome_spike": _spike("spike.outcome"),
    "contents.spend": _high,
    "contents.outcome": _far,
    "contents.zero_runs": _pauses,
    "contents.starts_and_stops": _starts_and_stops,
    "contents.units": _units,
    "anomalies": _unusual,
    "identifiability.spend_levels": _levels,
    "identifiability.weeks_on_air": _rare,
    "identifiability.within_region": _flat,
    "identifiability.flight_timing": _flights,
    "collinearity.vif": _inflation,
    "collinearity.pairs": _pairs,
    "collinearity.condition_number": lambda d, about: [
        ("redundant", {"by_region": about.by_region, "value": _condition(d, 0)})],
    "confounding.demand_following": _demand,
    "confounding.mediators": _mediators,
    "experiments": _just("no_experiments"),
}
PASSED = {
    "structure.cadence": _just("dates"),
    "structure.monthly_columns": _just("monthly.none"),
    "structure.history": _history,
    "structure.currency": lambda d, about: [("currency", {"currency": d["currency"]})],
    "structure.duplicates": _just("repeats.none", "repeats.none.national"),
    "structure.gaps": _just("rows.by_region", "rows.all"),
    "structure.values": _just("cells"),
    "structure.zero_spend": _just("dark.none"),
    "structure.spend_spike": _just("spike.spend.none"),
    "structure.outcome_spike": _just("spike.outcome.none"),
    "contents.spend": _just("high.none"),
    "contents.outcome": _just("far.none"),
    "contents.zero_runs": _just("pause.none"),
    "contents.starts_and_stops": _just("starts.none"),
    "contents.units": _just("units.fit"),
    "anomalies": _unusual,
    "identifiability.spend_levels": _just("levels.enough"),
    "identifiability.weeks_on_air": _just("rare.none"),
    "identifiability.within_region": _just("flat.none", "flat.none.national"),
    "identifiability.flight_timing": _just("flights.none"),
    "collinearity.vif": _just("vif.none"),
    "collinearity.pairs": _just("pairs.none"),
    "collinearity.condition_number": lambda d, about: [("redundant.none", {"value": _condition(d, 1)})],
    "confounding.demand_following": _just("demand.none"),
    "confounding.mediators": _just("mediators.none"),
}
