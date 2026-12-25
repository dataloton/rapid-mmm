"""Which test the report names next (docs/DECISIONS.md, 2026-12-23).

A test must raise a channel's grade; channels whose budget decision it would
change come first, then the larger share of spend; and only a design that
reaches the design tool's own targets (``design.TARGET_ASSURANCE`` and
``design.MAX_FPR``) on regions its balance check passes (``design.SMD_POOR``;
added 2026-12-24) is recommended. When the channel that matters most has
no such design, the report says so and what would help. A region with no
revenue to match it on (``no_revenue``) is left out of every design.
"""

from __future__ import annotations

import itertools
import random
from dataclasses import dataclass, field, replace

from .. import grades, placebo
from ..design import (
    DEFAULT_PRE_WEEKS,
    FPR_RESOLUTION_WINDOWS,
    MAX_FPR,
    SMD_POOR,
    TARGET_ASSURANCE,
    assign_groups,
    balance,
    design_experiment,
    geo_features,
)
from ..errors import UserFacingError
from ..geo_data import GeoPanel
from ..i18n import capped, join, seq, t
from . import fmt
from .data import column_names

WEEKS = (8, 12, 16, 20, 26)
HEAVY_UP = 1.0                       # a heavy-up doubles the channel's spend
MIN_REGIONS = 4                      # design_experiment's own minimum
KINDS = ("go_dark", "scale_up")      # a pause is tried before a heavy-up
YEAR = 52
MORE_REGIONS = 2                    # "twice as many regions"
HELPS = 0.05                         # more regions "help" from 5 points of assurance
LONGER_PRE = (52, 104)               # weeks of history tried when 26 don't match the regions
ALL_SPLITS = 12                      # every even split is tried up to this many regions
SOME_SPLITS = 2000                   # and this many drawn at random above it


@dataclass(frozen=True)
class Design:
    kind: str
    weeks: int
    assurance: float
    false_alarm: float
    windows: int                     # effective past windows behind the two rates
    treated: int
    regions: int
    on_air: int | None = None        # its weeks on air, for a channel that runs in flights
    tests_in_match: bool = False     # a past test ran in the weeks that match the regions
    level_gap: float = 0.0           # test against control regions before the test, in
    trend_gap: float = 0.0           # standard deviations (the design tool's balance check)
    matched: bool = True             # both gaps within the tool's limit
    no_range: bool = False           # no model behind it gives a range for the effect

    @property
    def reads(self) -> bool:
        """Both rates reach the tool's targets, whatever the regions."""
        return self.assurance >= TARGET_ASSURANCE and self.false_alarm <= MAX_FPR

    @property
    def meets(self) -> bool:
        return self.reads and self.matched

    @property
    def gap_words(self) -> tuple[str, str]:
        """The level and trend gaps: two decimals, three when a gap over the
        limit would round onto it."""
        def shown(x):
            return fmt.index(x, 3 if x > SMD_POOR and fmt.half_up(x * 100) <= SMD_POOR * 100 else 2)
        return shown(self.level_gap), shown(self.trend_gap)

    @property
    def words(self) -> str:
        """"a 20-week pause", "an 8-week test at double the spend"."""
        return t("test.design", article=article(self.weeks), weeks=self.weeks,
                 kind="pause" if self.kind == "go_dark" else "double")

    @property
    def chance(self) -> str:
        """The assurance; one decimal when a miss would round up to the
        target, and never above 99%."""
        shown = fmt.half_up(self.assurance * 100)
        if shown >= 100:             # a simulated share, never a promise
            return fmt.pct(0.99)
        rounds_up = self.assurance < TARGET_ASSURANCE and shown >= TARGET_ASSURANCE * 100
        return fmt.pct(self.assurance, 1 if rounds_up else 0)

    @property
    def chance_article(self) -> str:
        """English only: "an 82% chance", "a 95% chance"."""
        return article(int(fmt.half_up(min(self.assurance, 0.99) * 100)))

    @property
    def alarms(self) -> str:
        """One decimal; two when a rate over the limit would round to it."""
        rounds_down = self.false_alarm > MAX_FPR and fmt.half_up(self.false_alarm * 1000) <= MAX_FPR * 1000
        return fmt.pct(self.false_alarm, 2 if rounds_down else 1)


@dataclass(frozen=True)
class Choice:
    top: str | None = None           # the channel whose test matters most
    channel: str | None = None       # the channel to test: top, or the first with a design
    design: Design | None = None     # its design
    closest: Design | None = None    # top's best design, when none reaches the targets
    help: list[str] = field(default_factory=list)      # what would help top's test
    short: dict[str, Design | None] = field(default_factory=dict)   # channels tried with no design
    alarmed: set[str] = field(default_factory=set)     # of those, with a design over the target but for false alarms
    checked: bool = True
    why_unchecked: str = ""
    few: tuple = ()                  # (gaps, limit, what to try) when too few regions is the limit
    fewer: bool = False              # the help is about a test on fewer regions than ``short``'s
    no_revenue: tuple = ((), ())     # regions no design uses (``no_revenue``): recent, earlier
    earlier_share: float = 0.0       # the second kind's share of the last 26 weeks' revenue


def article(n: int) -> str:
    return "an" if str(n).startswith("8") or n in (11, 18) else "a"


CHANGES, WIDENS, CONFIRMS = 0, 1, 2


def effect(f, c) -> int:
    """What a test would do to the channel's budget decision: change it
    (held for evidence, or the models disagree on the side of breakeven),
    widen a move already decided, or confirm a hold every model gives."""
    if f.grade[c] in ("C", "D"):
        return CHANGES
    if c in f.add_to() or c in f.below_be_everywhere():
        return WIDENS
    # Held by every model for the same reason; one model holding it is a
    # disagreement, which a test can settle.
    every = c in f.margin_holds() and max(f.inp.per_model(c, "mroi")) < f.be
    return CONFIRMS if every else CHANGES


def order(f) -> list[str]:
    """Channels a test would raise, the one that matters most first. None
    whose grade rests on one engine: a second engine comes first."""
    able = [c for c in f.channels if f.grade[c] in ("B", "C", "D")
            and grades.test_raises(f.inp.headline(c).get("raise_grade"), c)
            and not grades.needs_second_engine(f.inp.headline(c))]
    return sorted(able, key=lambda c: (effect(f, c), -f.share[c]))


def panel(inp, channels) -> tuple[GeoPanel | None, str]:
    """The run's weekly data by region, or None and why there is none."""
    if inp.weekly is None or not inp.config or not inp.run.get("weekly_data"):
        return None, t("test.why.no_weekly")
    names = column_names(inp.config, inp.run.get("date_column", "date"))
    geo = names.get("geo_column")
    if not geo or geo not in inp.weekly.columns:
        return None, t("test.why.no_weekly")
    cols = names.get("channel_columns") or {}
    if not isinstance(cols, dict):
        cols = {c: next((ch for ch in channels if c in (ch, f"{ch}_spend")), c) for c in cols}
    cols = {k: v for k, v in cols.items() if v in channels and k in inp.weekly.columns}
    if set(channels) - set(cols.values()):
        return None, t("test.why.no_spend")
    try:
        p = GeoPanel.load(inp.root / inp.run["weekly_data"], names["date_column"], geo,
                          names["target_column"], {k: k for k in cols})
    except UserFacingError:
        # Its own words are for the analyst, and English only.
        return None, t("test.why.unreadable")
    if len(p.geos) < MIN_REGIONS:
        return None, t("test.why.few_regions", n=MIN_REGIONS)
    p.spend = {ch: {g: [sum(p.spend[k][g][w] for k, v in cols.items() if v == ch) for w in range(p.n_weeks)]
                    for g in p.geos} for ch in channels}
    return p, ""


def no_revenue(data: GeoPanel) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """The regions the design tool can't use: (those with no revenue in the
    last 26 weeks, those with none before a past window that checks the
    test). It divides each region's revenue by its own average over the 26
    weeks before the test, and before each past window: fewer weeks for a
    window near the start of a short history."""
    n = data.n_weeks

    def none_before(g, week):
        return sum(data.outcome[g][max(0, week - DEFAULT_PRE_WEEKS):week]) <= 0
    recent = tuple(g for g in sorted(data.geos) if none_before(g, n))
    past = placebo.candidate_starts(n, min(WEEKS))       # the longer tests' windows start among these
    return recent, tuple(g for g in sorted(data.geos)
                         if g not in recent and any(none_before(g, w) for w in past))


def calendar(data: GeoPanel, channel: str, weeks: int) -> list[bool] | None:
    """The best-timed test of this length on the channel's own flights: the
    stretch of the last year with the most weeks on air (the latest when
    several tie), one flag per week. None for a channel on air every week."""
    on = set(data.on_air_weeks(channel))
    if len(on) == data.n_weeks:
        return None
    starts = range(max(0, data.n_weeks - YEAR), data.n_weeks - weeks + 1)
    best = max(starts, key=lambda s: (sum(w in on for w in range(s, s + weeks)), s), default=None)
    if best is None:
        return None
    return [w in on for w in range(best, best + weeks)]


def run(models, data: GeoPanel, tests, channel: str, kind: str, weeks: int, geo_multiple: int = 1,
        geos: list[str] | None = None) -> Design | None:
    """One design's figures from the design tool, or None when the history
    can't check it. ``geos``: the regions the test runs in, when some are
    left out; both rates are then simulated on these alone."""
    plan = calendar(data, channel, weeks)
    if plan is not None and not any(plan):
        return None                  # off air all year: there is nothing to pause
    d = design_experiment(models, data, design=kind, channel=channel, weeks=weeks, suggest=False,
                          spend_change_pct=HEAVY_UP if kind == "scale_up" else None, other_tests=tests,
                          planned_on_air=plan, rates_only=True, geo_multiple=geo_multiple, geos=geos)
    rel = d["reliability"] or {}
    oc = rel.get("operating_characteristics") or {}
    if oc.get("assurance") is None:
        return None
    row = d["balance"]["groups"]["treatment"]
    level, trend = abs(row["level_smd"]), abs(row["trend_smd"])
    # The tool drops the pooled range when every model's effect is one number.
    no_range = (d["expected_effect"]["pooled"] or {}).get("ci90") is None
    return Design(kind, weeks, oc["assurance"], oc["false_positive_rate"], rel["effective_windows"],
                  len(d["geos"]["treatment"]), len(geos or data.geos), None if plan is None else sum(plan),
                  bool(d["other_tests"]["in_matching_weeks"]), level, trend,
                  level <= SMD_POOR and trend <= SMD_POOR, no_range)


def _gap(features: dict, treated, control) -> float:
    """The larger of two groups' level and trend gaps (the design tool's)."""
    row = balance(features, {"treatment": list(treated), "control": list(control)}, "control")["groups"]["treatment"]
    return max(abs(row["level_smd"]), abs(row["trend_smd"]))


def _matches(features: dict, treated, control, weeks: int) -> bool:
    """Whether two groups pass the design tool's level and trend limits on
    ``weeks`` of history, which ``features`` were read from."""
    return _gap(features, treated, control) <= SMD_POOR


def _splits(regions: list[str]):
    """Even splits of the regions, as (one half, the other, the region left
    out or ""): every one for a few regions, else many drawn at random
    (seeded). With an odd number, each region is the one left out in turn."""
    half = len(regions) // 2
    if len(regions) > ALL_SPLITS:
        rng = random.Random(0)
        for _ in range(SOME_SPLITS):
            p = rng.sample(regions, len(regions))
            yield tuple(sorted(p[:half])), tuple(sorted(p[half:2 * half])), "".join(p[2 * half:])
        return
    for left in regions if len(regions) % 2 else [""]:
        first, *rest = [g for g in regions if g != left]
        for p in itertools.combinations(rest, half - 1):   # a split's mirror image has the same gaps
            yield (first, *p), tuple(g for g in rest if g not in p), left


@dataclass(frozen=True)
class Match:
    """What would bring the regions within the balance limit: "longer" (more
    weeks to match on), "leave" (leave one region out), "split" (another
    even split), or nothing found: "few" when every even split was tried, so
    the number of regions is the limit, else "none"."""
    what: str
    weeks: int                       # of history it matches on, or the most tried
    treated: tuple[str, ...] = ()    # one half of the split found
    left_out: tuple[str, ...] = ()   # the regions to leave out


def _own_split(data: GeoPanel, regions: list[str], weeks: int) -> tuple[float, list[str]] | None:
    """The gap the design tool's own split of these regions has and the
    regions it leaves over (the odd one, when their number is odd), or None
    when the split doesn't pass."""
    split = assign_groups(data, regions, "go_dark", data.n_weeks, weeks)
    halves = split["groups"]["treatment"], split["groups"]["control"]
    if not _matches(split["features"], *halves, weeks):
        return None
    return _gap(split["features"], *halves), split["excluded"]


def _leave(data: GeoPanel, regions: list[str]) -> tuple[str, ...]:
    """The regions to leave out so that the tool's own split of the others
    passes: of those that work, the ones that leave the best-matched groups.
    () when leaving one out (and the odd one that then has no partner)
    never works."""
    found = []
    for out in regions:
        if (got := _own_split(data, [g for g in regions if g != out], DEFAULT_PRE_WEEKS)) is None:
            continue
        left = tuple(sorted([out, *got[1]]))
        # Without the odd region too: that is the split the test would run on.
        if own := _own_split(data, [g for g in regions if g not in left], DEFAULT_PRE_WEEKS):
            found.append((own[0], left))
    return min(found)[1] if found else ()


def matching_help(data: GeoPanel) -> Match:
    """What would match this data's regions, checked on the data. First what
    the design tool can do by itself (more weeks of history, one region left
    out), then a split chosen by hand. It reads the regions' outcome before
    the test and nothing else: never the spend, a model or what a test on
    the regions would find, or the choice would favour a result."""
    regions = sorted(data.geos)
    longer = [w for w in LONGER_PRE if w <= data.n_weeks]
    for weeks in longer:
        if _own_split(data, regions, weeks) is not None:
            return Match("longer", weeks)
    if len(regions) > MIN_REGIONS and (left := _leave(data, regions)):
        return Match("leave", DEFAULT_PRE_WEEKS, left_out=left)
    for weeks in (DEFAULT_PRE_WEEKS, *longer):
        features = geo_features(data, regions, data.n_weeks, weeks)
        for treated, control, left in _splits(regions):
            if _matches(features, treated, control, weeks):
                return Match("split", weeks, treated, (left,) if left else ())
    return Match("few" if len(regions) <= ALL_SPLITS else "none",
                 min(max([DEFAULT_PRE_WEEKS, *longer]), data.n_weeks))


def _closest(tried: list[Design]) -> Design | None:
    """The best assurance among designs within the false-alarm limit, else
    among all. The regions are the same in every design, so their match
    never decides between two."""
    within = [d for d in tried if d.false_alarm <= MAX_FPR]
    return max(within or tried, key=lambda d: d.assurance, default=None)


def _without(models, data: GeoPanel, tests, channel: str, m: Match, label, regions: list[str]) -> list[str]:
    """What a test that leaves some of ``regions`` out can tell, and what it
    can't cover. Its chance and false alarms are worked out on the remaining
    regions; a split chosen by hand has none until it is sized, since the
    design tool picks its own."""
    out, d = [], None
    if m.what == "leave":
        rest = [g for g in regions if g not in m.left_out]
        tried = [d for kind in KINDS for w in WEEKS if (d := run(models, data, tests, channel, kind, w, geos=rest))]
        d = next((d for d in tried if d.meets), None) or _closest(tried)
        out.append(t("test.without.unchecked", n=len(rest)) if d is None else
                   seq(t("test.without.chance", n=len(rest), design=d.words, article=d.chance_article,
                         chance=d.chance, alarms=d.alarms, windows=t("test.windows", n=d.windows),
                         short="no" if d.meets else "regions" if d.reads else
                         "alarms" if d.assurance >= TARGET_ASSURANCE else "target",
                         target=fmt.pct(TARGET_ASSURANCE), limit=fmt.pct(MAX_FPR)),
                       t("test.few") if d.meets and d.windows < FPR_RESOLUTION_WINDOWS else "",
                       t("test.past_test") if d.meets and d.tests_in_match else ""))
    else:
        out.append(t("test.without.unsized"))
    total = sum(sum(v) for v in data.outcome.values())
    share = sum(sum(data.outcome[g]) for g in m.left_out) / total
    out.append(t("test.without.cover", meets=bool(d and d.meets), names=join([label(g) for g in m.left_out]),
                 n=len(m.left_out), share=fmt.pct(share, 1 if share < 0.01 else 0)))
    return out


def _match_help(best: Design, m: Match, data: GeoPanel, label) -> tuple[list[str], tuple]:
    """How far apart the regions are and what would match them (``m``);
    ``label`` gives a region's name for the reader. The second part is for
    the experiments card when the number of regions is the limit: the gaps,
    the limit and what to try first; else empty."""
    level, trend = best.gap_words
    gap = t("test.match.gap", level=level, trend=trend, limit=fmt.index(SMD_POOR, 2))
    if m.what == "few":
        # With an even number, one left out leaves an odd one, and only the
        # tool's own split of the rest was tried: not claimed.
        few = t("test.match.few", n=len(data.geos), weeks=m.weeks, dropped=len(data.geos) % 2 == 1)
        smaller = t("test.match.smaller")
        return [gap, capped(few), capped(smaller)], (gap, few, smaller)
    more = m.weeks > DEFAULT_PRE_WEEKS
    if m.what == "longer":
        said = t("test.match.longer", weeks=m.weeks, now=DEFAULT_PRE_WEEKS)
    elif m.what == "leave":
        said = t("test.match.leave", names=join([label(g) for g in m.left_out]))
    elif m.what == "split":
        said = t("test.match.split", names=join([label(g) for g in m.treated]), dropped=bool(m.left_out),
                 left=join([label(g) for g in m.left_out]), longer=more, weeks=m.weeks)
    else:
        said = t("test.match.none", longer=more)
    return [gap, said], ()


def _help(best: Design, tried: list[Design], bigger: list[Design]) -> list[str]:
    """What the design tool's figures say would help, in client words."""
    out = []
    within = [d for d in bigger if d.false_alarm <= MAX_FPR]
    more = next((d for d in bigger if d.reads), max(within, key=lambda d: d.assurance, default=None))
    if more and (more.reads or more.assurance >= best.assurance + HELPS):
        # More regions shrink the noise in this figure; they don't match by themselves.
        out.append(t("test.help.regions", design=more.words, chance=more.chance, met=more.reads,
                     unmatched=more.reads and not more.matched))
    longer = max((d for d in tried if d.kind == best.kind and d.weeks > best.weeks
                  and d.assurance > best.assurance), key=lambda d: d.assurance, default=None)
    if longer:
        out.append(t("test.help.longer", design=longer.words, chance=longer.chance, alarms=longer.alarms,
                     limit=fmt.pct(MAX_FPR)))
    doubled = max((d for d in tried if d.kind == "scale_up"), key=lambda d: d.assurance, default=None)
    if out and doubled and best.kind == "go_dark":
        out.append(t("test.help.double", chance=doubled.chance, over=doubled.false_alarm > MAX_FPR,
                     alarms=doubled.alarms, limit=fmt.pct(MAX_FPR)))
    if not out and best.matched:     # beside a way to match the regions it would read as a contradiction
        out.append(t("test.help.none"))
    return out


def choose(f) -> Choice:
    """The test to name next for the report's ``business.Facts``."""
    channels = order(f)
    if not channels:
        return Choice()
    data, why = panel(f.inp, f.channels)
    if data is None:
        return Choice(top=channels[0], channel=channels[0], checked=False, why_unchecked=why)
    gone = no_revenue(data)
    now = {g: sum(data.outcome[g][-DEFAULT_PRE_WEEKS:]) for g in data.geos} if gone[1] else {}
    share = sum(now[g] for g in gone[1]) / sum(now.values()) if gone[1] else 0.0
    regions = [g for g in data.geos if g not in gone[0] + gone[1]]
    if len(regions) < MIN_REGIONS:       # no test can run, so none is named
        return Choice(top=channels[0], short={channels[0]: None}, no_revenue=gone, earlier_share=share,
                      help=[t("ans.stop", text=capped(t("test.why.few_regions", n=MIN_REGIONS)))])
    # What the regions left out still spend counts in the total the models'
    # effect is shared from, so ``data`` keeps them; only the matching doesn't.
    # (A closed region that stopped spending adds nothing to it, so the
    # treated regions' share, and the chance, come out a little high.)
    geos, kept = (regions, replace(data, geos=regions)) if any(gone) else (None, data)
    models = {k: m.results for k, m in f.inp.models.items()}
    tests = f.inp.experiments
    short, alarmed, closest, helps, few, fewer = {}, set(), None, [], (), False
    for c in channels:
        tried = []
        for kind in KINDS:
            for w in WEEKS:
                d = run(models, data, tests, c, kind, w, geos=geos)
                if d and d.meets:
                    return Choice(channels[0], c, d, closest, helps, short, alarmed, no_revenue=gone,
                                  earlier_share=share)
                if d:
                    tried.append(d)
        short[c] = _closest(tried)
        if any(d.assurance >= TARGET_ASSURANCE and d.false_alarm > MAX_FPR for d in tried):
            alarmed.add(c)
        if c == channels[0] and short[c]:
            closest = short[c]
            m = None if closest.matched else matching_help(kept)
            if m:
                helps, few = _match_help(closest, m, kept, f.inp.region_label)
            if m and m.left_out:     # another set of regions: no figure from all of them carries over
                helps += _without(models, data, tests, c, m, f.inp.region_label, regions)
                fewer = True
            elif not closest.reads:  # its chance needs help too
                bigger = [d for w in WEEKS
                          if (d := run(models, data, tests, c, closest.kind, w, MORE_REGIONS, geos=geos))]
                helps += _help(closest, tried, bigger)
    return Choice(top=channels[0], closest=closest, help=helps, short=short, alarmed=alarmed, few=few, fewer=fewer,
                  no_revenue=gone, earlier_share=share)
