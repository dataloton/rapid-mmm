"""Which test the report names next (docs/DECISIONS.md, 2026-12-23).

A test must raise a channel's grade; channels whose budget decision it would
change come first, then the larger share of spend; and only a design that
reaches the design tool's own targets (``design.TARGET_ASSURANCE`` and
``design.MAX_FPR``) is recommended. When the channel that matters most has
no such design, the report says so and what would help.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .. import grades
from ..design import MAX_FPR, TARGET_ASSURANCE, design_experiment
from ..errors import UserFacingError
from ..geo_data import GeoPanel
from ..i18n import t
from . import fmt
from .data import column_names

WEEKS = (8, 12, 16, 20, 26)
HEAVY_UP = 1.0                       # a heavy-up doubles the channel's spend
MIN_REGIONS = 4                      # design_experiment's own minimum
KINDS = ("go_dark", "scale_up")      # a pause is tried before a heavy-up
YEAR = 52
MORE_REGIONS = 2                    # "twice as many regions"
HELPS = 0.05                         # more regions "help" from 5 points of assurance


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

    @property
    def meets(self) -> bool:
        return self.assurance >= TARGET_ASSURANCE and self.false_alarm <= MAX_FPR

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
    """Channels a test would raise, the one that matters most first."""
    able = [c for c in f.channels if f.grade[c] in ("B", "C", "D")
            and grades.test_raises(f.inp.headline(c).get("raise_grade"), c)]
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


def run(models, data: GeoPanel, tests, channel: str, kind: str, weeks: int, geo_multiple: int = 1) -> Design | None:
    """One design's figures from the design tool, or None when the history
    can't check it."""
    plan = calendar(data, channel, weeks)
    if plan is not None and not any(plan):
        return None                  # off air all year: there is nothing to pause
    d = design_experiment(models, data, design=kind, channel=channel, weeks=weeks, suggest=False,
                          spend_change_pct=HEAVY_UP if kind == "scale_up" else None, other_tests=tests,
                          planned_on_air=plan, rates_only=True, geo_multiple=geo_multiple)
    rel = d["reliability"] or {}
    oc = rel.get("operating_characteristics") or {}
    if oc.get("assurance") is None:
        return None
    return Design(kind, weeks, oc["assurance"], oc["false_positive_rate"], rel["effective_windows"],
                  len(d["geos"]["treatment"]), len(data.geos), None if plan is None else sum(plan),
                  bool(d["other_tests"]["in_matching_weeks"]))


def _closest(tried: list[Design]) -> Design | None:
    """The best assurance among designs within the false-alarm limit, else
    among all."""
    within = [d for d in tried if d.false_alarm <= MAX_FPR]
    return max(within or tried, key=lambda d: d.assurance, default=None)


def _help(best: Design, tried: list[Design], bigger: list[Design]) -> list[str]:
    """What the design tool's figures say would help, in client words."""
    out = []
    within = [d for d in bigger if d.false_alarm <= MAX_FPR]
    more = next((d for d in bigger if d.meets), max(within, key=lambda d: d.assurance, default=None))
    if more and (more.meets or more.assurance >= best.assurance + HELPS):
        out.append(t("test.help.regions", design=more.words, chance=more.chance, met=more.meets))
    longer = max((d for d in tried if d.kind == best.kind and d.weeks > best.weeks
                  and d.assurance > best.assurance), key=lambda d: d.assurance, default=None)
    if longer:
        out.append(t("test.help.longer", design=longer.words, chance=longer.chance, alarms=longer.alarms,
                     limit=fmt.pct(MAX_FPR)))
    doubled = max((d for d in tried if d.kind == "scale_up"), key=lambda d: d.assurance, default=None)
    if out and doubled and best.kind == "go_dark":
        out.append(t("test.help.double", chance=doubled.chance, over=doubled.false_alarm > MAX_FPR,
                     alarms=doubled.alarms, limit=fmt.pct(MAX_FPR)))
    if not out:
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
    models = {k: m.results for k, m in f.inp.models.items()}
    tests = f.inp.experiments
    short, alarmed, closest, helps = {}, set(), None, []
    for c in channels:
        tried = []
        for kind in KINDS:
            for w in WEEKS:
                d = run(models, data, tests, c, kind, w)
                if d and d.meets:
                    return Choice(channels[0], c, d, closest, helps, short, alarmed)
                if d:
                    tried.append(d)
        short[c] = _closest(tried)
        if any(d.assurance >= TARGET_ASSURANCE for d in tried):
            alarmed.add(c)
        if c == channels[0] and short[c]:
            closest = short[c]
            bigger = [d for w in WEEKS if (d := run(models, data, tests, c, closest.kind, w, MORE_REGIONS))]
            helps = _help(closest, tried, bigger)
    return Choice(top=channels[0], closest=closest, help=helps, short=short, alarmed=alarmed)
