"""Geo experiment design: groups, balance, expected effect and reliability.

``design_experiment`` proposes a geo test for a channel (go dark or scale
up), a creative (swap one creative's spend to another) or a pair of
channels (a 2x2 factorial that measures their interaction), and says how
likely it is to give a clear answer:

1. **Groups.** Geos are matched on how alike their pre-period weekly
   outcome is: the distance between two geos is (1 - correlation of their
   weekly series, each divided by its mean) + |log ratio of their levels|
   + 52 x |difference in weekly relative trend|. The closest pairs are
   taken first (greedy), improved by swapping partners between pairs while
   that lowers the total distance, then treatment is randomised within each pair (a
   factorial design pairs the pairs into fours and shuffles each four
   across the groups), re-randomising with a fixed seed until the groups
   are well balanced (Morgan & Rubin 2012).
2. **Balance.** Standardised differences between groups in log level and
   trend, and the correlation of the groups' mean weekly series. Over
   0.25 (or a correlation under 0.8) is flagged.
3. **Expected effect.** From every model's draws: the outcome change the
   test's spend change would cause in the treated geos over the test's
   weeks (geo curves where the model has them, else the national curve
   scaled by the treated geos' share of spend), including synergy changes
   where a model estimates synergy. Equal weight per model.
4. **Reliability.** The placebo-in-time check (placebo.py, Bugaev &
   Trujillo) with the built-in difference-in-differences estimator.
   Applied to past windows, it gives the false positive rate, the
   assurance (probability of an Actionable answer when the effect is as
   the models expect) and indeterminacy under a ROPE rule.

The built-in estimator is the two-way fixed-effects difference in
differences on each geo's outcome divided by its pre-period mean, which on
a balanced panel equals PyFixest's coefficient exactly (tested); its
standard error is the two-sample (Welch) one, close to the cluster-robust
one. It is used here because it is fast and needs no extra library;
``rapid-mmm-reliability`` reruns the check with PyFixest or CausalPy.
Standard library only.
"""

from __future__ import annotations

import itertools
import logging
import math
import random
import re
from collections.abc import Mapping, Sequence

from . import currencies, outcomes, placebo
from .errors import UserFacingError, UserValueError
from .evidence import kept_by_robyn, kept_note
from .geo_data import GeoPanel

log = logging.getLogger(__name__)

DESIGNS = ("go_dark", "scale_up", "creative_swap", "factorial")
DEFAULT_PRE_WEEKS = 26
SMD_GOOD, SMD_POOR = 0.10, 0.25
MIN_SERIES_CORR = 0.80
TARGET_ASSURANCE = 0.80
MAX_FPR = 0.05                    # v0.10.0 (decided for v0.9.1, moved; was 0.10)
# Placebo windows: every overlapping window, weighted to the separate count
# (decided 2026-12-09; the default from v0.10.0). "random" (6 random
# windows) reproduces v0.9's designs.
DEFAULT_FOLD_STRATEGY = "all"
# A rule of thumb, not a derived limit: a false positive rate resting on
# fewer than 20 effective (non-overlapping) placebo windows is too rough to
# tell 5% from 10% (1/20 = 5%). The rate itself comes from simulations of
# the null model fitted to those windows, so it is continuous; the cutoff
# only says how little history it rests on. Set 2026-12-10 (my example:
# 9 windows). v0.11: measure the rate's own uncertainty instead.
FPR_RESOLUTION_WINDOWS = 20
GROUPS4 = ("a_on_b_on", "a_on_b_off", "a_off_b_on", "a_off_b_off")


# ------------------------------------------------------------ geo features

def _mean(xs):
    xs = list(xs)
    return sum(xs) / len(xs) if xs else 0.0


def _corr(a: Sequence[float], b: Sequence[float]) -> float:
    ma, mb = _mean(a), _mean(b)
    sa = math.sqrt(sum((x - ma) ** 2 for x in a))
    sb = math.sqrt(sum((x - mb) ** 2 for x in b))
    if sa == 0 or sb == 0:
        return 0.0
    return sum((x - ma) * (y - mb) for x, y in zip(a, b)) / (sa * sb)


def _slope(ys: Sequence[float]) -> float:
    n = len(ys)
    ts = range(n)
    mt, my = (n - 1) / 2, _mean(ys)
    den = sum((t - mt) ** 2 for t in ts)
    return sum((t - mt) * (y - my) for t, y in zip(ts, ys)) / den if den else 0.0


def geo_features(panel: GeoPanel, geos: Sequence[str], end: int, pre_weeks: int) -> dict:
    lo = max(0, end - pre_weeks)
    out = {}
    for g in geos:
        y = panel.outcome[g][lo:end]
        level = _mean(y)
        if level <= 0:
            raise UserValueError(
                what=f"geo {g} has no positive outcome in the pre-period "
                     f"(the {end - lo} weeks before the test).",
                why="geos are matched on their outcome relative to its own average, which needs "
                    "an average above zero.",
                next_step=f"check geo {g}'s outcome in the geo data, or leave it out of the test "
                          "by listing the other geos in the geos argument.")
        index = [v / level for v in y]
        out[g] = {"level": level, "trend": _slope(index), "index": index}
    return out


def distance(fa: dict, fb: dict) -> float:
    return ((1.0 - _corr(fa["index"], fb["index"])) + abs(math.log(fa["level"] / fb["level"]))
            + 52.0 * abs(fa["trend"] - fb["trend"]))


def _greedy_pairs(items: list[str], dist) -> tuple[list[tuple[str, str]], list[str]]:
    pairs_d = sorted(((dist(a, b), a, b) for i, a in enumerate(items) for b in items[i + 1:]),
                     key=lambda t: (t[0], t[1], t[2]))
    used: set[str] = set()
    pairs = []
    for _, a, b in pairs_d:
        if a in used or b in used:
            continue
        pairs.append((a, b))
        used |= {a, b}
    # Greedy leaves the last pairs to whatever is left; swap partners
    # between two pairs while that lowers the total distance.
    improved = True
    while improved:
        improved = False
        for i in range(len(pairs)):
            for j in range(i + 1, len(pairs)):
                (a, b), (c, d) = pairs[i], pairs[j]
                now = dist(a, b) + dist(c, d)
                for p, q in (((a, c), (b, d)), ((a, d), (b, c))):
                    if dist(*p) + dist(*q) < now - 1e-12:
                        pairs[i], pairs[j] = tuple(sorted(p)), tuple(sorted(q))
                        improved = True
                        break
                if improved:
                    break
            if improved:
                break
    return sorted(pairs), [g for g in items if g not in used]


MAX_RERANDOMISATIONS = 2000


def assign_groups(panel: GeoPanel, geos: Sequence[str], design: str, end: int,
                  pre_weeks: int = DEFAULT_PRE_WEEKS, seed: int = 0) -> dict:
    """Matched, randomised groups.

    Geos are paired by similarity (greedy, closest first); a factorial
    design pairs the pairs into fours. Treatment is then randomised within
    each pair (or four), re-randomising (Morgan & Rubin 2012) until the
    groups are well balanced: the first of up to 2,000 seeded draws with
    every standardised difference at most 0.1 and group series correlating
    at least 0.8, else the best-balanced draw. Returns {"groups", "pairs"
    or "quads", "excluded", "features", "rerandomisation"}.
    """
    feats = geo_features(panel, geos, end, pre_weeks)
    rng = random.Random(seed)
    pairs, left = _greedy_pairs(sorted(geos), lambda a, b: distance(feats[a], feats[b]))
    if design != "factorial":
        units, names, ref, extra = [list(p) for p in pairs], ("treatment", "control"), "control", {
            "pairs": [list(p) for p in pairs]}
    else:
        pf = {}
        for a, b in pairs:
            fa, fb = feats[a], feats[b]
            pf[(a, b)] = {"level": math.sqrt(fa["level"] * fb["level"]),
                          "trend": (fa["trend"] + fb["trend"]) / 2,
                          "index": [(x + y) / 2 for x, y in zip(fa["index"], fb["index"])]}
        keys = sorted(pf)
        label = {k: f"{k[0]}|{k[1]}" for k in keys}
        back = {v: k for k, v in label.items()}
        quads_p, left_p = _greedy_pairs([label[k] for k in keys],
                                        lambda a, b: distance(pf[back[a]], pf[back[b]]))
        units = [[*back[p1], *back[p2]] for p1, p2 in quads_p]
        left = left + [g for p in left_p for g in back[p]]
        names, ref = GROUPS4, "a_off_b_off"
        extra = {"quads": [sorted(u) for u in units]}

    def draw():
        groups = {n: [] for n in names}
        for u in units:
            order = list(u)
            rng.shuffle(order)
            for n, g in zip(names, order):
                groups[n].append(g)
        return {k: sorted(v) for k, v in groups.items()}

    best, best_score, tries = None, math.inf, 0
    scored = set()      # few regions give few splits: a draw seen before can't score better
    for tries in range(1, MAX_RERANDOMISATIONS + 1):
        groups = draw()
        key = tuple(tuple(groups[n]) for n in names)
        if key in scored:
            continue
        scored.add(key)
        b = balance(feats, groups, ref)
        score = max([max(abs(r["level_smd"]), abs(r["trend_smd"])) for r in b["groups"].values()]
                    + [max(0.0, MIN_SERIES_CORR - r["series_correlation"]) * 10
                       for r in b["groups"].values()])
        if score < best_score:
            best, best_score = groups, score
        if b["rating"] == "good":
            break
    return {"groups": best, **extra, "excluded": sorted(left), "features": feats,
            "rerandomisation": {"draws": tries, "seed": seed,
                                "rule": "first draw with all standardised differences <= 0.1 "
                                        "and series correlation >= 0.8, else the best of "
                                        f"{MAX_RERANDOMISATIONS}"}}


def _smd(a: list[float], b: list[float]) -> float:
    def var(x):
        m = _mean(x)
        return sum((v - m) ** 2 for v in x) / (len(x) - 1) if len(x) > 1 else 0.0
    pooled = math.sqrt((var(a) + var(b)) / 2)
    diff = _mean(a) - _mean(b)
    if pooled == 0:
        return 0.0 if diff == 0 else math.copysign(math.inf, diff)
    return diff / pooled


def balance(feats: dict, groups: Mapping[str, list[str]], reference: str) -> dict:
    """Pre-period balance of every group against the reference group."""
    ref = groups[reference]
    out, warnings = {}, []
    worst = 0.0
    for name, gs in groups.items():
        if name == reference:
            continue
        lvl = _smd([math.log(feats[g]["level"]) for g in gs], [math.log(feats[g]["level"]) for g in ref])
        trd = _smd([feats[g]["trend"] for g in gs], [feats[g]["trend"] for g in ref])
        series = [_mean(feats[g]["index"][t] for g in gs) for t in range(len(feats[gs[0]]["index"]))]
        rseries = [_mean(feats[g]["index"][t] for g in ref) for t in range(len(series))]
        corr = _corr(series, rseries)
        row = {"level_smd": round(lvl, 3), "trend_smd": round(trd, 3),
               "series_correlation": round(corr, 3)}
        worst = max(worst, abs(lvl), abs(trd))
        for key, v, label in (("level_smd", lvl, "level"), ("trend_smd", trd, "trend")):
            if abs(v) > SMD_POOR:
                warnings.append(f"{name} vs {reference}: the pre-period {label} differs by "
                                f"{abs(v):.2f} standard deviations (more than {SMD_POOR}).")
        if corr < MIN_SERIES_CORR:
            warnings.append(f"{name} vs {reference}: the groups' weekly series correlate only "
                            f"{corr:.2f} before the test (below {MIN_SERIES_CORR}).")
        out[name] = row
    rating = ("good" if worst <= SMD_GOOD and not warnings
              else "acceptable" if not warnings else "poor")
    return {"against": reference, "groups": out, "rating": rating, "warnings": warnings,
            "rule": f"standardised differences up to {SMD_GOOD} are good, above {SMD_POOR} "
                    f"poor; group series should correlate at least {MIN_SERIES_CORR}"}


# --------------------------------------------------- built-in estimator

def _group_d(panel: GeoPanel, geos: Sequence[str], start: int, length: int, pre_weeks: int):
    lo = max(0, start - pre_weeks)
    ds, scale = [], 0.0
    for g in geos:
        y = panel.outcome[g]
        pre = _mean(y[lo:start])
        ds.append(_mean(v / pre for v in y[start:start + length]) - 1.0)
        scale += pre
    return ds, scale


def _var(xs):
    m = _mean(xs)
    return sum((x - m) ** 2 for x in xs) / (len(xs) - 1) if len(xs) > 1 else 0.0


def did(panel: GeoPanel, groups: Mapping[str, list[str]], start: int, length: int,
        pre_weeks: int = DEFAULT_PRE_WEEKS) -> dict:
    """Difference in differences on outcome / pre-period mean, per geo.

    Two groups (treatment, control): the lift. Four groups (factorial):
    the interaction contrast (AB - A) - (B - none), plus each main effect.
    Estimates are relative (share of the pre-period level) and absolute:
    the total over the treated (or both-on) geos and the test's weeks.
    """
    if "treatment" in groups:
        dt, scale = _group_d(panel, groups["treatment"], start, length, pre_weeks)
        dc, _ = _group_d(panel, groups["control"], start, length, pre_weeks)
        rel = _mean(dt) - _mean(dc)
        se = math.sqrt(_var(dt) / len(dt) + _var(dc) / len(dc))
        k = scale * length
        return {"relative": rel, "relative_se": se, "estimate": rel * k, "se": se * k,
                "df": len(dt) + len(dc) - 2}
    d = {g: _group_d(panel, groups[g], start, length, pre_weeks) for g in GROUPS4}
    m = {g: _mean(d[g][0]) for g in GROUPS4}
    v = {g: _var(d[g][0]) / len(d[g][0]) for g in GROUPS4}
    rel = m["a_on_b_on"] - m["a_on_b_off"] - m["a_off_b_on"] + m["a_off_b_off"]
    se = math.sqrt(sum(v.values()))
    k = d["a_on_b_on"][1] * length
    return {"relative": rel, "relative_se": se, "estimate": rel * k, "se": se * k,
            "df": sum(len(groups[g]) for g in GROUPS4) - 4,
            "main_effects_relative": {"a": m["a_on_b_off"] - m["a_off_b_off"],
                                      "b": m["a_off_b_on"] - m["a_off_b_off"]}}


# ------------------------------------------------- the live A/A period

# A live A/A period before the test (0.12.1, docs/design/aa_checks.md part
# 1): both groups run unchanged, to catch tracking, region set-up or
# data-feed problems before spend changes. 2 weeks, 4 when the design has a
# weak point: set 2026-12-21 (approved); the placebo windows already cover
# the test's statistics, so the A/A is kept short.
AA_WEEKS = 2
AA_WEEKS_WEAK = 4
# Two-sided: groups that really move together fail 5% of the time, the
# false positive rate a design must meet (MAX_FPR).
AA_ALARM = MAX_FPR


def aa_length(bal: Mapping, reliability: Mapping | None) -> dict:
    """How long the A/A period runs, and whether it is recommended: 4 weeks
    when the design has a weak point (a balance warning, no reliability
    check, or fewer effective placebo windows than FPR_RESOLUTION_WINDOWS),
    else 2 weeks, optional."""
    k = (reliability or {}).get("effective_windows")
    weak = []
    if bal.get("warnings"):
        weak.append("the groups' balance has a warning")
    if k is None:
        weak.append("the placebo check behind the design didn't run")
    elif k < FPR_RESOLUTION_WINDOWS:
        weak.append(f"the design's error rests on about {k} past windows, fewer than "
                    f"{FPR_RESOLUTION_WINDOWS}")
    if weak:
        return {"weeks": AA_WEEKS_WEAK, "status": "recommended",
                "reason": "Recommended because " + " and ".join(weak) + "."}
    return {"weeks": AA_WEEKS, "status": "optional",
            "reason": "Optional: the groups are balanced and the design's error rests on enough "
                      "past windows."}


def aa_pairs(groups: Mapping[str, list[str]]) -> list[tuple[str, dict]]:
    """The group pairs an A/A compares: treatment against control, or in a
    2x2 every changed group against the one where neither changes, since
    the interaction contrast alone would miss a drift in a main-effect
    group."""
    if "treatment" in groups:
        return [("treatment", {"treatment": groups["treatment"], "control": groups["control"]})]
    return [(g, {"treatment": groups[g], "control": groups["a_off_b_off"]})
            for g in GROUPS4 if g != "a_off_b_off"]


def _aa_null(panel: GeoPanel, pair: Mapping[str, list[str]], end: int, weeks: int,
             pre_weeks: int, exclude: Sequence[int], seed: int, n_sims: int,
             alarm: float = AA_ALARM) -> dict:
    """The placebo null for a pair's gap over ``weeks`` weeks, from the
    weeks before ``end`` only: every past window of that length, weighted
    to the separate count as the design's check is, each simulated draw
    plus the noise of a randomly chosen window (the observed estimate's
    predictive, as placebo.calibrated_tail). The gap is relative (share of
    the pre-period level). ``range`` is the central 1 - ``alarm``."""
    starts = placebo.choose_folds(end, weeks, strategy="all", exclude=exclude)
    folds = [did(panel.subset(t + weeks), pair, t, weeks, pre_weeks) for t in starts]
    means = [f["relative"] for f in folds]
    sds = [f["relative_se"] for f in folds]
    n_sep = placebo.windows_available(end, weeks, exclude=exclude)
    post = placebo.null_posterior(means, sds, weight=min(1.0, n_sep / len(folds)))
    theta = placebo.null_predictive(post, n_sims, seed)
    rng = random.Random(seed + 1)          # its own stream, not null_predictive's
    sims = sorted(t + rng.gauss(0.0, rng.choice(sds)) for t in theta)
    q = lambda p: sims[min(len(sims) - 1, max(0, int(round(p * (len(sims) - 1)))))]  # noqa: E731
    return {"range": [q(alarm / 2), q(1 - alarm / 2)], "windows": len(folds),
            "effective_windows": n_sep, "_sims": sims}


def _pct(x: float) -> str:
    return f"{x:+.1%}".replace("-", "\u2212")


def aa_period(panel: GeoPanel, groups: Mapping[str, list[str]], end: int, bal: Mapping,
              reliability: Mapping | None, pre_weeks: int = DEFAULT_PRE_WEEKS,
              exclude: Sequence[int] = (), seed: int = 0, n_sims: int = 4000) -> dict:
    """The design's A/A block: how long, why, its weeks (straight after the
    data) and the range the gap should stay in, from the weeks so far."""
    length = aa_length(bal, reliability)
    weeks = length["weeks"]
    import datetime
    first = datetime.date.fromisoformat(panel.dates[end - 1]) + datetime.timedelta(weeks=1)
    last = first + datetime.timedelta(weeks=weeks - 1)
    out = {**length, "start_date": first.isoformat(), "end_date": last.isoformat(),
           # The read rebuilds the range with these, so it reads what was quoted.
           "pre_weeks": pre_weeks, "seed": seed, "n_sims": n_sims}
    pairs = aa_pairs(groups)
    alarm = AA_ALARM / len(pairs)
    ranges = {}
    for name, pair in pairs:
        try:
            ranges[name] = [round(v, 6) for v in
                            _aa_null(panel, pair, end, weeks, pre_weeks, exclude, seed, n_sims,
                                     alarm)["range"]]
        except ValueError:
            ranges = {}
            break
    out["range"] = ranges.get("treatment") if len(pairs) == 1 else None
    out["ranges"] = ranges or None
    if len(pairs) == 1 and ranges:
        lo, hi = ranges["treatment"]
        within = (f" Past {weeks}-week windows put the treated regions' gap to the control regions "
                  f"between {_pct(lo)} and {_pct(hi)} of their usual level {1 - AA_ALARM:.0%} of "
                  "the time; outside that, the groups or the data need checking.")
    elif ranges:
        within = (f" Each changed group is compared with the group where neither channel changes; "
                  "past windows give each gap's range (aa_period.ranges), split so the three "
                  f"together raise a false alarm at most {AA_ALARM:.0%} of the time.")
    else:
        within = ""
    out["note"] = (
        f"Before the test, run every group unchanged for {weeks} weeks and check the data: that "
        "every region reports, that the groups' gap stays where past weeks put it, and that nothing "
        "changed in tracking or set-up." + within + " This checks the set-up and the data feed, "
        "not the test's statistics, which the placebo windows already cover. It delays the test "
        f"by {weeks} weeks. {length['reason']}")
    return out


def aa_check(panel: GeoPanel, groups: Mapping[str, list[str]], start: int, weeks: int,
             pre_weeks: int = DEFAULT_PRE_WEEKS, exclude: Sequence[int] = (), seed: int = 0,
             n_sims: int = 4000) -> dict:
    """Read an A/A period: weeks ``start`` to ``start + weeks - 1`` of the
    panel, both groups unchanged. Passes when every region has an outcome in
    every A/A week and the gap lies inside the central 95% of the placebo
    null at this length, built from the weeks before ``start`` only."""
    if start + weeks > panel.n_weeks:
        raise UserValueError(
            what=(f"the geo data ends on {panel.dates[-1]}, before the last of the {weeks} A/A "
                  "weeks."),
            why="the A/A check compares the groups over every A/A week.",
            next_step="read it once all the A/A weeks are in the geo data.")
    geos = [g for gs in groups.values() for g in gs]
    span = range(start, start + weeks)
    problems = [f"{g}: no outcome (0) in the week of {panel.dates[t]}"
                for g in geos for t in span
                if not panel.outcome[g][t] or panel.outcome[g][t] != panel.outcome[g][t]]
    # A stuck feed repeats one value: real weekly outcomes never do.
    problems += [f"{g}: the same outcome ({panel.outcome[g][start]:,.2f}) in every A/A week"
                 for g in geos if weeks > 1 and panel.outcome[g][start]
                 and len({panel.outcome[g][t] for t in span}) == 1]
    pairs = aa_pairs(groups)
    alarm = AA_ALARM / len(pairs)
    read = []
    for name, pair in pairs:
        null = _aa_null(panel, pair, start, weeks, pre_weeks, exclude, seed, n_sims, alarm)
        gap = did(panel.subset(start + weeks), pair, start, weeks, pre_weeks)["relative"]
        sims = null.pop("_sims")
        p = min(1.0, 2 * min(sum(s >= gap for s in sims), sum(s <= gap for s in sims)) / len(sims))
        lo, hi = null["range"]
        read.append({"group": name, "gap": round(gap, 6), "range": [round(lo, 6), round(hi, 6)],
                     "p_two_sided": round(p, 4), "inside": lo <= gap <= hi,
                     "windows": null["windows"], "effective_windows": null["effective_windows"]})
    outside = [r for r in read if not r["inside"]]
    status = "passed" if not outside and not problems else "failed"
    when = f"{panel.dates[start]} to {panel.dates[start + weeks - 1]}"

    def said(r):
        who = ("the treated regions" if r["group"] == "treatment" else f"group {r['group']}")
        base = ("the control regions" if r["group"] == "treatment" else "group a_off_b_off")
        return (f"{who} ran {_pct(r['gap'])} against {base}, "
                f"{'inside' if r['inside'] else 'outside'} the {_pct(r['range'][0])} to "
                f"{_pct(r['range'][1])} that past {weeks}-week windows give when nothing changes")
    if problems:
        note = (f"A/A check failed ({when}): " + "; ".join(problems) + ". Fix the data feed for "
                "these regions before the test starts.")
    elif outside:
        note = (f"A/A check failed ({when}): " + "; ".join(said(r) for r in outside) + ". Check "
                "tracking and the regions' set-up, and redo the groups if the gap is real, before "
                "any spend changes.")
    else:
        note = (f"A/A check passed ({when}): " + "; ".join(said(r) for r in read)
                + ", and every region reported.")
    out = {"status": status, "start_date": panel.dates[start],
           "end_date": panel.dates[start + weeks - 1], "weeks": weeks, "alarm": alarm,
           "pairs": read, "problems": problems, "note": note}
    if len(read) == 1:
        out.update({k: read[0][k] for k in ("gap", "range", "p_two_sided", "windows",
                                            "effective_windows")})
    return out


# ---------------------------------------------------- expected effects

PERIOD_FALLBACK_WARNING = (
    "{model}: the export doesn't record period_weeks, so the period's length was inferred "
    "from its dates as a calendar range ({weeks:.1f} weeks). If it is a weekly export (its "
    "dates are the first and last weekly rows) that is one week short; regenerate the "
    "export to record its length.")


def _period_weeks(r, warnings: list[str] | None = None) -> float:
    """Weeks in a model's period: the export's own ``period_weeks`` (the
    number of weekly rows it was fitted on). Without it, the period
    "start/end" is read as a calendar range, both days included, and a
    warning is added (and logged): a weekly export's dates are its first and
    last rows', so the fallback is a week short for those. The length is
    never guessed from the dates' weekdays."""
    if getattr(r, "period_weeks", None):
        return float(r.period_weeks)
    import datetime
    period = r.period if hasattr(r, "period") else r
    try:
        a, b = period.split("/")
        days = (datetime.date.fromisoformat(b) - datetime.date.fromisoformat(a)).days
    except (ValueError, AttributeError):
        raise UserValueError(
            what=f"can't read the model period {period!r} (expected start/end dates).",
            why="the model's export has no period_weeks, so its length is read from its "
                "period, written as YYYY-MM-DD/YYYY-MM-DD.",
            next_step="re-export the model with this version of rapid-mmm (it records "
                      "period_weeks), or fix the period in its model_info.json.")
    weeks = max((days + 1) / 7.0, 1.0)
    msg = PERIOD_FALLBACK_WARNING.format(model=getattr(r, "model_name", "model"), weeks=weeks)
    log.warning(msg)
    if warnings is not None and msg not in warnings:
        warnings.append(msg)
    return weeks


def models_for_design(models: Mapping) -> tuple[dict, dict, list[str]]:
    """(the models a design counts, {model left out: why}, warnings).

    Every model used to count equally. Now a model that fails its health
    check or whose health is unknown is left out while any other passes
    (``every_model.NOT_COUNTED``, the rule for budget answers), and so is
    one without draws while any other has them: its single number would
    count as certain. When none is left the design still runs, on all of
    them, and says what that means."""
    from .every_model import NOT_COUNTED

    def verdict(r):
        return r.model_health()["verdict"] if hasattr(r, "model_health") else "Unknown"
    used, out, warnings = dict(models), {}, []
    bad = {n: v for n, v in ((n, verdict(r)) for n, r in used.items()) if v in NOT_COUNTED}
    if bad and len(bad) == len(used):
        warnings.append(
            f"No model here passes its health check ({', '.join(f'{n}: {v}' for n, v in bad.items())}), "
            "so their expected effects, and anything worked out from them, can't be relied on.")
        bad = {}
    for n, v in bad.items():
        out[n] = "its health is unknown" if v == "Unknown" else "it fails its health check"
        del used[n]
    points = [n for n, r in used.items() if not r.n_draws]
    if points and len(points) == len(used):
        warnings.append(
            f"No model here has draws ({', '.join(points)}), so each model's expected effect is one "
            "number with no range: an assurance worked out from them counts the test's noise only and "
            "is too high.")
        points = []
    for n in points:
        out[n] = "its export has no draws, so how sure it is isn't known"
        del used[n]
    warnings += [left_out_text(n, why) for n, why in out.items()]
    return used, out, warnings


def one_outcome(models: Mapping) -> list[str]:
    """Stops when the models count different outcomes (issue 185) or are in
    different currencies by the report's rule (issue 186), since a design
    rests on the average of what they expect. A warning when nothing shows
    that they count the same outcome."""
    found, keep = _between(models), "in models.json (or the models setting)"
    if "different" in found:
        cure = next((f'If {r.outcome_column} is a count, set "kpi_type" to "non_revenue" in {n}\'s config and fit it '
                     f"again. If it is money, {outcomes.if_money(r.outcome_column)}"
                     for n, r in models.items() if outcomes.as_revenue(r)), _wrong_label(models))
        raise UserValueError(
            what=f"these models count different outcomes {_what_each_counts(models)}, so they can't be averaged.",
            why="a test is planned from the average of the models' expected effects, and an average of two "
                "outcomes is neither of them.",
            next_step=f"keep only the models of the outcome you want to test {keep}. {cure}. Then {RESTART}")
    currencies.of_run("", {n: r.currency for n, r in models.items()}, "test planner")
    if "unknown" not in found:
        return []
    doubt = (f"Nothing shows that these models count the same outcome {_what_each_counts(models)}. If they don't, the "
             f"average of their expected effects is about neither: keep only the models of one outcome {keep}")
    again = _export_again(models)
    return [f"{doubt}. If they do, {again}. Then {RESTART}" if again else
            f"{doubt}, then {RESTART} If they do, nothing has to change."]


def regional_currency(models: Mapping, panel: GeoPanel) -> None:
    """Stops when the regional data is in another currency than the models,
    since a test's cost and its noise come from that data (issue 196)."""
    currencies.beside_regional_data(getattr(panel, "currency", ""), {n: r.currency for n, r in models.items()})


def regional_outcome(models: Mapping, panel: GeoPanel) -> list[str]:
    """The same for a test's regional data. Its weekly swings are the noise
    that an expected effect has to stand out from, in the same unit. This
    stops when the data is known to count something else, and a design then
    leaves its reliability check out. When the data counts what one of the
    models does, a doubt about it is one about the models, and
    ``one_outcome`` has said that."""
    column = getattr(panel, "outcome_column", "")
    found, said = _beside_data(models, panel), _what_each_counts(models)
    who, dont, count = ("the model", "doesn't", "counts") if len(models) == 1 else ("the models", "don't", "count")
    cure = f"set outcome_column in workspace.json's geo_data to a column that counts what {who} {count}."
    if "different" in found:
        if outcomes.kind(column) == "count" and not all(map(outcomes.says_count, models.values())):
            cure += (f" If {column} holds money, rename that column in the data file and in workspace.json, for example "
                     f"to {column}_revenue.")
        raise UserValueError(
            what=f"the regional data counts {column}, and {who} {dont} {said}.",
            why="the weekly swings of one outcome don't say how clearly a test would show an effect on another.",
            next_step=f"{cure} {_wrong_label(models)}, then {RESTART}")
    if None in found or "unknown" not in found:
        return []
    again = _export_again(models, column)
    return [f"Nothing shows that the regional data's outcome, {column}, is what {who} {count} {said}. If it isn't, "
            f"the assurance and the false positive rate are wrong: {cure} If it is, "
            + (f"{again}, then {RESTART}" if again else "nothing has to change.")]


RESTART = "restart any app connected to rapid-mmm."


def _between(models: Mapping) -> set[str]:
    """How each two of the models compare in what they count."""
    return {outcomes.between(a, b) for a, b in itertools.combinations(models.values(), 2)}


def _beside_data(models: Mapping, panel: GeoPanel) -> set[str | None]:
    """How each model compares with what the regional data counts, when that has a name."""
    column = getattr(panel, "outcome_column", "")
    return {outcomes.beside_data(r, column) for r in models.values()} if column else set()


def _in_one_unit(models: Mapping, panel: GeoPanel) -> bool:
    """Whether the models can be set side by side, and beside the regional data."""
    try:
        one_outcome(models)
        regional_currency(models, panel)
        regional_outcome(models, panel)
    except UserValueError:
        return False
    return True


def _what_each_counts(models: Mapping) -> str:
    return "(" + ", ".join(f"{n}: {outcomes.counts_what(r)}" for n, r in models.items()) + ")"


def _wrong_label(models: Mapping) -> str:
    """How to correct a label, as a sentence without its full stop."""
    meridian = any("meridian" in str(r.engine or "").lower() for r in models.values())
    return ("If a label is wrong, export that model again with --outcome"
            + (' (for Meridian, correct "kpi_type" in its config and fit it again)' if meridian else ""))


def _export_again(models: Mapping, column: str = "") -> str:
    """What makes the exports say that they count one outcome
    (``outcomes.one_label``), or "" when no export can."""
    label, names = outcomes.one_label(models, column) or ("", [])
    listed = " and ".join([", ".join(names[:-1]), names[-1]] if len(names) > 1 else names)
    quoted = label if re.fullmatch(r"[\w.-]+", label) else f'"{label}"'
    return f"export {listed} again with --outcome {quoted}" if names else ""


def left_out_text(name: str, why: str) -> str:
    return f"{name} is left out of the expected effect: {why}."


def _effect(r, values: Sequence[float]) -> dict:
    """A model's expected effect; no range where it has no draws, or where
    this effect is one number in every draw (a synergy exported without draws)."""
    q = _quantiles(values)
    return {**q, "ci90": None, "point_estimate_only": True} if _one_number(r, values) else q


def _one_number(r, values: Sequence[float]) -> bool:
    return not r.n_draws or (len(values) > 0 and min(values) == max(values))


def _draws(r) -> list[int | None]:
    n = r.n_draws
    return list(range(n)) if n else [None]


def test_calendar(panel: GeoPanel, channel: str, weeks: int,
                  planned_on_air: Sequence[bool] | None) -> dict:
    """The test's calendar: how many of its weeks the channel is on air
    (planned, or assumed to be all of them), its history of flights, and
    warnings when the window includes, or likely includes, off-air weeks."""
    runs = panel.flights(channel)
    on = len(panel.on_air_weeks(channel))
    history = {"on_air_weeks": on, "weeks": panel.n_weeks, "flights": len(runs),
               "median_flight_weeks": sorted(runs)[len(runs) // 2] if runs else 0,
               "longest_flight_weeks": max(runs, default=0)}
    warnings = []
    if planned_on_air is not None:
        off = [i + 1 for i, v in enumerate(planned_on_air) if not v]
        k, source = weeks - len(off), "planned"
        if off:
            warnings.append(
                f"The {weeks}-week window includes {len(off)} off-air week"
                f"{'s' if len(off) != 1 else ''} for {channel} (test week"
                f"{'s' if len(off) != 1 else ''} {', '.join(map(str, off))}). Spend changes only "
                f"in the {k} on-air weeks, so only they count toward the spend and the expected "
                "effect, while noise builds up over the whole window. A window of on-air weeks "
                "only would be more efficient.")
    else:
        off, k, source = [], weeks, "assumed"
        if on < panel.n_weeks and weeks > history["median_flight_weeks"]:
            warnings.append(
                f"No planned calendar was given, so all {weeks} test weeks are assumed on air for "
                f"{channel}. Historically it ran in {len(runs)} flights (median "
                f"{history['median_flight_weeks']} weeks, longest "
                f"{history['longest_flight_weeks']}), so a {weeks}-week window on its usual "
                "pattern would include off-air weeks. Pass planned_on_air (one flag per week) "
                "to count only the planned on-air weeks.")
    note = (f"{k} of the test's {weeks} weeks are on air for {channel} "
            f"({'from the planned calendar' if source == 'planned' else 'assumed: no planned calendar given'}).")
    return {"weeks": weeks, "on_air_weeks": k, "off_air_test_weeks": off, "source": source,
            "history": history, "note": note, "warnings": warnings}


def planned_spend_extrapolation(models: Mapping, panel: GeoPanel, channel: str,
                                planned_week: float) -> dict:
    """{model: flag} for models whose observed weekly spend range (national,
    training weeks) doesn't contain the planned national on-air week. Models
    without an exported range use the geo data's own history."""
    from .results import extrapolation_flag

    on = panel.on_air_weeks(channel)
    weekly = [sum(panel.spend[channel][g][t] for g in panel.geos) for t in on]
    hist = {"weeks": panel.n_weeks, "weeks_on": len(on),
            "mean_on_week": sum(weekly) / len(weekly) if weekly else 0.0,
            "min_on_week": min(weekly, default=0.0),
            "max_week": max(weekly, default=0.0)}
    out = {}
    for name, r in models.items():
        rng = (getattr(r, "spend_range", None) or {}).get(channel) or hist
        if not rng.get("mean_on_week"):
            continue
        f = extrapolation_flag(rng, 1.0, planned_week / rng["mean_on_week"])
        if f:
            out[name] = {**f, "range_from": "model export" if rng is not hist else "geo data"}
    return out


def changed_spend_extrapolation(models: Mapping, panel: GeoPanel, channel: str,
                                ratio: float) -> dict:
    """{model: flag} for models whose curve the test reads outside the
    weekly spend it was fitted on once the change is made: ``ratio`` times
    the average on-air week, which is where the curve is read whether the
    spend was planned or taken from history."""
    out = {}
    for name, r in models.items():
        rng = (getattr(r, "spend_range", None) or {}).get(channel) or {}
        if rng.get("mean_on_week"):
            f = planned_spend_extrapolation({name: r}, panel, channel, ratio * rng["mean_on_week"])
        else:
            on = panel.on_air_weeks(channel)
            mean = (sum(panel.spend[channel][g][t] for t in on for g in panel.geos) / len(on)
                    if on else 0.0)
            f = planned_spend_extrapolation({name: r}, panel, channel, ratio * mean)
        out.update(f)
    return out


def _changed_spend_warnings(flags: Mapping, channel: str, change: float) -> list[str]:
    """One warning per distinct flag, naming the models that share it."""
    by_note: dict[str, list[str]] = {}
    for name, f in flags.items():
        by_note.setdefault(f["note"], []).append(name)
    what = "switched off" if change == -1 else f"changed by {change * 100:+g}%".replace("-", "−")
    return [f"{', '.join(names)}: with {channel} {what}, spend is outside the weekly range seen, so "
            f"the expected effect relies on the curve's shape. {note}" for note, names in by_note.items()]


def tests_in_history(panel: GeoPanel, groups: Mapping[str, Sequence[str]],
                     tests: Sequence[Mapping]) -> list[dict]:
    """Registered tests that changed spend in the design's geos during the
    history: [{"id", "weeks": [panel week numbers]}], cool-down included.
    A test in other geos moves neither the groups nor the placebo windows."""
    import datetime
    in_design = {g for gs in groups.values() for g in gs}
    untreated = {"control", "a_off_b_off"}
    out = []
    for r in tests:
        treated = {g for k, gs in (r.get("geos") or {}).items() if k not in untreated for g in gs}
        if not r.get("start_date") or not treated & in_design:
            continue
        end = r.get("end_date") or r["start_date"]
        measured = int(r.get("measured_weeks") or r.get("weeks") or 0)
        if measured:
            end = max(end, (datetime.date.fromisoformat(r["start_date"])
                            + datetime.timedelta(weeks=measured - 1)).isoformat())
        # A week's row is its first day, so a test that started midweek is in it.
        first = (datetime.date.fromisoformat(r["start_date"]) - datetime.timedelta(days=6)).isoformat()
        weeks = [i for i, d in enumerate(panel.dates) if first <= str(d) <= end]
        if weeks:
            out.append({"id": r.get("id"), "weeks": weeks})
    return out


NO_CARRYOVER = ("Carryover isn't modelled for this design: each curve is read as a sustained level over "
                "the test's {weeks} weeks, which overstates a short test on a channel with carryover.")


def model_on_air_share(r, channel: str) -> float | None:
    """Share of the model's weeks with spend on the channel, from its
    export's spend range (training weeks); None if the export has none."""
    rng = (getattr(r, "spend_range", None) or {}).get(channel) or {}
    if rng.get("weeks") and rng.get("weeks_on") is not None:
        return rng["weeks_on"] / rng["weeks"]
    return None


def channel_change(r, channel: str, factor: float, treated: Sequence[str],
                   share: float, weeks: float, synergy: bool = True,
                   level: float = 1.0, week_levels=None,
                   warnings: list[str] | None = None) -> list[float]:
    """Per draw: the outcome change over ``weeks`` in the treated geos when
    the channel's spend there is multiplied by ``factor``, starting from
    ``level`` times the model's average spend (1: the historical level).

    Without ``week_levels`` the curve is read as a sustained level: the
    change is ``weeks`` weeks' share of the period's change. With it
    (``week_levels(draw) -> [l_1, l_2, ...]``, the adstocked spend in each
    measured week relative to its steady level, from the engine's own
    adstock at that draw), each measured week's change is the curve at the
    adstocked level minus the curve at the steady level, per week, and
    ``weeks`` is the weeks per model week (1 / the on-air share). The
    engines apply adstock before saturation, so the curve's input is the
    adstocked spend."""
    W = _period_weeks(r, warnings)
    geo_level = bool(r.geos) and all(g in r.geos for g in treated)
    units = [(r.for_geo(g), 1.0) for g in treated] if geo_level else [(r, share)]
    out = []
    for d in _draws(r):
        lv = week_levels(d) if week_levels is not None else None
        tot = 0.0
        for sub, s in units:
            ch = sub.channels[channel]
            base = ch.spend * level
            cur = ch.predict(base, d)
            news = ([ch.predict(base * factor, d)] if lv is None
                    else [ch.predict(base * x, d) for x in lv])
            for new in news:
                tot += s * (new - cur)
                if synergy:
                    for it in sub.interactions:
                        if channel in (it.channel_a, it.channel_b) and cur > 0:
                            tot += s * it.lift_at(d) * (new / cur - 1.0)
        out.append(tot * weeks / W)
    return out


def carryover_levels(r, channel: str, factor: float, dark_weeks: int, cooldown_weeks: int):
    """``week_levels`` for channel_change from the model's exported adstock,
    or (None, reason) when it can't be used. Draw d of the curve is paired
    with draw d of the adstock (the exporters keep the same draws); a point
    estimate (Robyn) is used for every draw."""
    from . import carryover as co

    spec = (getattr(r, "carryover", None) or {}).get(channel)
    problem = co.spec_problem(spec, r.n_draws if r.n_draws else None)
    if problem:
        return None, problem
    cache: dict = {}

    def week_levels(d):
        a = co.decay_at(spec, d)
        if a not in cache:
            cache[a] = co.levels(co.lag_weights(spec, a), factor, dark_weeks, cooldown_weeks)
        return cache[a]
    return week_levels, None


def interaction_change(r, a: str, b: str, fa: float, fb: float, both: Sequence[str],
                       share: float, weeks: int) -> list[float] | None:
    """Per draw: the interaction contrast a 2x2 test would measure in the
    both-changed geos, if the model has an a x b synergy; else None."""
    its = [i for i in r.interactions if {i.channel_a, i.channel_b} == {a, b}]
    if not its:
        return None
    W = _period_weeks(r)
    geo_level = bool(r.geos) and all(g in r.geos for g in both)
    units = [(r.for_geo(g), 1.0) for g in both] if geo_level else [(r, share)]
    out = []
    for d in _draws(r):
        tot = 0.0
        for sub, s in units:
            ca, cb = sub.channels[a], sub.channels[b]
            ra = ca.predict(ca.spend * fa, d) / ca.predict(ca.spend, d)
            rb = cb.predict(cb.spend * fb, d) / cb.predict(cb.spend, d)
            for it in sub.interactions:
                if {it.channel_a, it.channel_b} == {a, b}:
                    tot += s * it.lift_at(d) * (ra - 1.0) * (rb - 1.0)
        out.append(tot * weeks / W)
    return out


def _quantiles(xs: Sequence[float]) -> dict:
    s = sorted(xs)
    q = lambda p: s[min(len(s) - 1, max(0, int(round(p * (len(s) - 1)))))]  # noqa: E731
    return {"median": q(0.5), "ci90": [q(0.05), q(0.95)], "mean": _mean(s)}


def mixture(per_model: Mapping[str, list[float]], n: int, seed: int) -> list[float]:
    rng = random.Random(seed)
    names = sorted(per_model)
    return [rng.choice(per_model[names[i % len(names)]]) for i in range(n)]


# ----------------------------------------------------------- the design

def design_experiment(models: Mapping, panel: GeoPanel, *, design: str = "go_dark",
                      channel: str | None = None, channels: Sequence[str] | None = None,
                      creatives: Mapping[str, str] | None = None, weeks: int = 8,
                      spend_change_pct: float | None = None, geos: Sequence[str] | None = None,
                      rope: float | None = None, threshold: float = placebo.DEFAULT_THRESHOLD,
                      n_folds: int = placebo.DEFAULT_FOLDS, pre_weeks: int = DEFAULT_PRE_WEEKS,
                      seed: int = 0, effect_prior: Mapping | None = None,
                      n_sims: int = 4000, suggest: bool = True,
                      fold_strategy: str = DEFAULT_FOLD_STRATEGY,
                      planned_on_air: Sequence[bool] | None = None,
                      planned_weekly_spend: Mapping[str, float] | None = None,
                      cooldown_weeks: int = 0,
                      anomalies: Sequence[Mapping] | None = None,
                      other_tests: Sequence[Mapping] | None = None,
                      rates_only: bool = False, geo_multiple: int = 1) -> dict:
    """Propose a geo test and say how likely it is to give a clear answer.

    ``rates_only``: stop once the assurance and false positive rate are
    known (no summary, A/A period, assurance by effect or separation), for
    a caller that tries many designs. The two rates are the same.
    ``geo_multiple``: read the rates as if there were this many times as
    many geos, by the suggestions' approximation (noise and structural
    error scaled by 1/sqrt of it).

    ``other_tests`` (registry records): placebo windows that overlap one in
    the design's geos are left out, and one in the matching weeks is named.
    None means nobody looked, and the result says that.

    ``anomalies`` (events from diagnose_data: ``geo``, ``first_week``,
    ``last_week``): each one in the test's geos that falls in the matching
    pre-period or a placebo window (its weeks or the pre-period it compares
    against) is named in ``anomalies_in_design`` and the warnings.

    ``cooldown_weeks`` (go_dark and scale_up): weeks after the spend change
    ends, back at the old spend, that the analysis still measures, so
    carryover from the test weeks is counted. The measured window is
    ``weeks + cooldown_weeks``. Models whose export records the channel's
    adstock have the change run through it week by week; when some do and
    others don't, the others are left out of the expected effect (and
    named); when none do, the curves are read as sustained levels, with a
    warning that this overstates a short test on a carryover channel.

    ``models`` maps name to MMMResults. Spend changes: go_dark removes the
    channel in treated geos (``spend_change_pct`` -1); scale_up adds
    ``spend_change_pct`` (default +0.5); factorial applies the change to
    each channel in its "on" geos (go dark by default). ``effect_prior``
    ({"mean", "sd"}) replaces the models' expected effect.
    ``planned_on_air`` (go_dark and scale_up): one flag per test week, True
    where the channel is planned to be on air. Only those weeks change
    spend, so only they count; without it every week is assumed on air.
    ``planned_weekly_spend`` ({geo: spend per on-air week}, every geo in the
    geo data): the planned flighting's spend. It replaces the history proxy
    (the channel's last 13 on-air weeks) for the spend saved, the treated
    share and the spend level the models' curves are read at.

    ``fold_strategy``: the placebo windows behind the test's error.
    ``"all"`` (the default from v0.10.0): every eligible window,
    overlapping, each window's likelihood weighted to the count of
    non-overlapping windows the history holds (``effective_windows``).
    ``"random"``: ``n_folds`` (6) windows drawn at random, to reproduce
    v0.9's designs. The false positive rate is reported with its effective
    windows; under ``FPR_RESOLUTION_WINDOWS`` (20, a rule of thumb) the
    summary says they're too few to tell 5% from 10%.
    """
    if planned_weekly_spend is not None:
        if design not in ("go_dark", "scale_up"):
            raise UserValueError(
                what=f"planned_weekly_spend applies to go_dark and scale_up designs only; "
                     f"this design is {design!r}.",
                why="only those designs change a channel's spend by a planned amount.",
                next_step="leave planned_weekly_spend out, or use design go_dark or scale_up.")
        missing = sorted(set(panel.geos) - set(planned_weekly_spend))
        if missing:
            raise UserValueError(
                what="planned_weekly_spend needs every geo in the geo data (the treated "
                     f"share is of the total); missing: {', '.join(missing)}.",
                why="the treated geos' share of spend is worked out from every geo's planned spend.",
                next_step="give planned_weekly_spend a weekly amount for every geo, 0 where none "
                          "is planned.")
        if any(float(v) < 0 for v in planned_weekly_spend.values()):
            neg = sorted(g for g, v in planned_weekly_spend.items() if float(v) < 0)
            raise UserValueError(
                what=f"planned_weekly_spend can't be negative (negative for {', '.join(neg)}).",
                why="it is the weekly spend planned in each geo.",
                next_step="give each geo's planned weekly spend as 0 or more.")
    if planned_on_air is not None:
        planned_on_air = [bool(v) for v in planned_on_air]
        if design not in ("go_dark", "scale_up"):
            raise UserValueError(
                what=f"planned_on_air applies to go_dark and scale_up designs only; "
                     f"this design is {design!r}.",
                why="only those designs follow a channel's on-air weeks.",
                next_step="leave planned_on_air out, or use design go_dark or scale_up.")
        if len(planned_on_air) != int(weeks):
            raise UserValueError(
                what=f"planned_on_air needs one flag per test week ({int(weeks)}); "
                     f"it has {len(planned_on_air)}.",
                why="each flag says whether the channel would be on air in that test week.",
                next_step=f"give planned_on_air {int(weeks)} true/false values, or change weeks "
                          "to match.")
        if not any(planned_on_air):
            raise UserValueError(
                what="planned_on_air has no on-air week: the channel would be off "
                     "anyway, so there is nothing to test.",
                why="a test measures the effect of the channel's spend in its on-air weeks.",
                next_step="mark at least one test week as on air (true), or choose weeks when "
                          "the channel is planned to run.")
    if design not in DESIGNS:
        raise UserValueError(
            what=f"design must be one of {', '.join(DESIGNS)}; got {design!r}.",
            why="these are the test designs this tool can plan.",
            next_step=f"set design to one of {', '.join(DESIGNS)}.")
    weeks = int(weeks)
    if weeks < 1:
        raise UserValueError(
            what=f"weeks must be at least 1, got {weeks}.",
            why="weeks is how long the test changes spend.",
            next_step="set weeks to 1 or more (8 is the default).")
    cooldown_weeks = int(cooldown_weeks)
    if cooldown_weeks < 0:
        raise UserValueError(
            what=f"cooldown_weeks can't be negative, got {cooldown_weeks}.",
            why="it counts the weeks measured after the spend change ends.",
            next_step="set cooldown_weeks to 0 or more.")
    if cooldown_weeks and design not in ("go_dark", "scale_up"):
        raise UserValueError(
            what=f"cooldown_weeks applies to go_dark and scale_up designs only; "
                 f"this design is {design!r}.",
            why="the cool-down measures carryover after a spend change ends.",
            next_step="set cooldown_weeks to 0, or use design go_dark or scale_up.")
    measured = weeks + cooldown_weeks
    geos = list(geos or panel.geos)
    unknown = sorted(set(geos) - set(panel.geos))
    if unknown:
        raise UserValueError(
            what=f"geo(s) not in the geo data: {', '.join(unknown)}.",
            why="the test can only use geos the geo data has weekly outcomes for.",
            next_step=f"check the spelling in the geos argument; the geo data has "
                      f"{', '.join(sorted(panel.geos))}.")
    end = panel.n_weeks
    assumptions, warnings = [], []
    models, models_left_out, model_warnings = models_for_design(models)
    warnings += model_warnings
    for name, r in models.items():
        mv = (getattr(r, "notes", None) or {}).get("model_version") or {}
        if mv.get("superseded"):
            warnings.append(f"{name} comes from a superseded model "
                            f"({mv.get('version')}, {mv.get('parameterisation')}): "
                            f"{mv.get('note', 'refit it before designing tests with it.')}")

    if design == "factorial":
        if not channels or len(channels) != 2 or channels[0] == channels[1]:
            raise UserValueError(
                what=f"a factorial design needs channels: two different channels [A, B]; "
                     f"got {channels!r}.",
                why="a 2x2 factorial test crosses two channels to measure how they work together.",
                next_step='set channels to two different channels, e.g. ["tv", "search"].')
        if len(geos) < 8:
            raise UserValueError(
                what=f"a 2x2 factorial test needs four groups of at least 2 geos to estimate "
                     f"anything (8 geos); there are {len(geos)}.",
                why="each of the four on/off combinations needs at least two geos.",
                next_step="Use a one-channel test, or add geos.")
        chans = list(channels)
        if len(geos) < 16:
            warnings.append(f"Only {len(geos) // 4} geos per group: an interaction is a "
                            "difference of four group averages, so its noise is about twice a "
                            "one-channel test's. Expect low assurance unless the synergy is large.")
    else:
        if not channel:
            raise UserValueError(
                what="channel is required.",
                why=f"a {design} test changes one channel's spend.",
                next_step="set channel to the channel to test, as the models name it.")
        chans = [channel]
        if len(geos) < 4:
            raise UserValueError(
                what=f"a geo test needs at least 4 geos (2 per group); there are {len(geos)}.",
                why="the treated and control groups each need at least two geos.",
                next_step="list at least 4 geos in the geos argument (or leave it out to use "
                          "every geo in the geo data).")
    for ch in chans:
        for name, r in models.items():
            if ch not in r.channels:
                raise UserValueError(
                    what=f"model {name!r} has no channel {ch!r}.",
                    why="the expected effect is read from every loaded model's curve for the channel.",
                    next_step=f"use one of {name!r}'s channels: {', '.join(r.channels)}.")

    if spend_change_pct is None:
        spend_change_pct = 0.5 if design == "scale_up" else -1.0
    if design == "go_dark" and spend_change_pct != -1.0:
        raise UserValueError(
            what=f"a go-dark test removes all the channel's spend (spend_change_pct -1); "
                 f"got {spend_change_pct}.",
            why="go-dark means the channel stops entirely in the treated geos.",
            next_step="leave spend_change_pct out for a go-dark, or use scale_up for other changes.")
    if design == "scale_up" and spend_change_pct <= 0:
        raise UserValueError(
            what=f"a scale-up test needs spend_change_pct > 0; got {spend_change_pct}.",
            why="a scale-up raises spend; spend_change_pct is the rise as a share (0.5 is +50%).",
            next_step="set spend_change_pct above 0 (it defaults to 0.5), or use go_dark to "
                      "switch the channel off.")
    factor = 1.0 + spend_change_pct

    split = assign_groups(panel, geos, design, end, pre_weeks, seed)
    groups = split["groups"]
    ref = "a_off_b_off" if design == "factorial" else "control"
    bal = balance(split["features"], groups, ref)
    warnings += bal["warnings"]
    if split["excluded"]:
        warnings.append(f"Left out to keep the groups matched: {', '.join(split['excluded'])}.")

    # ---------------------------------------------- spend and expected effect
    def share_of(ch, gs):
        recent = panel.on_air_weekly_spend(ch, panel.geos)
        tot = sum(recent.values())
        return (sum(recent[g] for g in gs) / tot if tot else 0.0), recent

    per_model: dict[str, list[float]] = {}
    spend_block: dict = {}
    calendar = None
    if design in ("go_dark", "scale_up"):
        treated = groups["treatment"]
        on_weeks = panel.on_air_weeks(channel)
        on = len(on_weeks)
        if planned_weekly_spend is not None:
            plan = {g: float(planned_weekly_spend[g]) for g in panel.geos}
            tot = sum(plan.values())
            share, recent = (sum(plan[g] for g in treated) / tot if tot else 0.0), plan
            hist = sum(sum(panel.spend[channel][g][t] for t in on_weeks) / on
                       for g in panel.geos) if on else 0.0
            level = tot / hist if hist else 1.0
            source = ("planned flighting: planned_weekly_spend per geo"
                      + (" and planned_on_air" if planned_on_air is not None else ""))
        else:
            share, recent = share_of(channel, treated)
            level = 1.0
            source = (f"history proxy: {channel}'s last 13 on-air weeks stand in for the test "
                      "weeks' spend and the treated share"
                      + ("; planned_on_air gives the test's on-air weeks"
                         if planned_on_air is not None else
                         ", and every test week is assumed on air"))
        x = {g: recent[g] for g in treated}
        dx = {g: recent[g] * spend_change_pct for g in treated}
        on_share = on / panel.n_weeks if panel.n_weeks else 1.0
        spend_block = {"x": _r(x), "delta_x": _r(dx), "on_air_weeks": on,
                       "weeks_in_data": panel.n_weeks, "source": source,
                       "spend_level_vs_history": round(level, 4)}
        calendar = test_calendar(panel, channel, weeks, planned_on_air)
        calendar["spend_source"] = source
        k = calendar["on_air_weeks"]
        warnings.extend(calendar.pop("warnings"))
        total_change = sum(dx.values()) * k
        # A model's response is over its whole period, off-air weeks too; a
        # test changes spend only in on-air weeks, so take the response per
        # on-air week, from the model's own data where its export says.
        from . import carryover as co
        ramps = {n: carryover_levels(r, channel, factor, k, cooldown_weeks)
                 for n, r in models.items()}
        use_carry = any(fn is not None for fn, _ in ramps.values())
        carry_block, left_out = {}, {}
        for name, r in models.items():
            m_share = model_on_air_share(r, channel)
            s = on_share if m_share is None else m_share
            fn, why = ramps[name]
            if use_carry and fn is None:
                left_out[name] = why
                continue
            if fn is None:
                eff_weeks = k / s if s > 0 else k
                per_model[name] = channel_change(r, channel, factor, treated, share, eff_weeks,
                                                 level=level, warnings=warnings)
                continue
            per_model[name] = channel_change(r, channel, factor, treated, share,
                                             1 / s if s > 0 else 1.0, level=level,
                                             week_levels=fn, warnings=warnings)
            spec = r.carryover[channel]
            w = co.lag_weights(spec, spec["mean"])
            carry_block[name] = {
                "convention": spec["convention"], "decay_function": spec["decay_function"],
                "parameter": spec["parameter"], "decay_mean": spec["mean"],
                "decay_ci90": spec.get("ci90"), "n_lags": spec["n_lags"],
                "normalised": spec["normalised"],
                "point_estimate_only": bool(spec.get("point_estimate_only")),
                "adstock_share_measured": round(co.captured_share(w, k, cooldown_weeks), 4),
                "cooldown_for_90pct": co.cooldown_for(w, k, 0.9)}
        if carry_block:
            spend_block["carryover"] = carry_block
            spend_block["measured_weeks"] = {"test": weeks, "cooldown": cooldown_weeks,
                                             "total": measured}
            assumptions.append(
                f"Expected effects run the {k}-week spend change through each model's own "
                f"adstock ({', '.join(carry_block)}), then its curve, draw by draw, over the "
                f"{measured} measured weeks ({weeks} test + {cooldown_weeks} cool-down); "
                "adstock_share_measured is the share of the change's eventual adstock effect "
                "that falls in them at the decay's mean. The steady level before the test is "
                "assumed reached.")
            point = [n for n, b in carry_block.items() if b["point_estimate_only"]]
            if point:
                assumptions.append(
                    f"{', '.join(point)}: adstock is a point estimate (no posterior), so its "
                    "expected effect carries no carryover uncertainty.")
            if planned_on_air is not None and k < weeks:
                assumptions.append("The carryover ramp treats the on-air test weeks as "
                                   "consecutive.")
        for name, why in left_out.items():
            warnings.append(f"{name} is left out of the expected effect and assurance ({why}); "
                            "it isn't given zero or sustained carryover.")
        if left_out:
            spend_block["left_out"] = left_out
        if not use_carry:
            warnings.append(
                "No model's export records the adstock, so each curve is read as a sustained "
                f"level over the test's {k} on-air weeks: carryover inside and after the window "
                "is not modelled, which overstates a short test on a channel with carryover.")
        if planned_weekly_spend is not None:
            extrap = planned_spend_extrapolation(models, panel, channel, sum(recent.values()))
            spend_block["extrapolation"] = extrap
            for name, f in extrap.items():
                warnings.append(
                    f"{name}: the planned on-air spend is outside {channel}'s observed weekly "
                    f"range, so the expected effect relies on the curve's shape. {f['note']}")
        after = changed_spend_extrapolation(models, panel, channel, level * factor)
        spend_block["extrapolation_after_change"] = after
        warnings += _changed_spend_warnings(after, channel, spend_change_pct)
        if level != 1.0:
            assumptions.append(
                f"The planned on-air spend is {level:.2f}x {channel}'s historical average on-air "
                "week, so each model's response is read at that level (check the extrapolation "
                "flag if it is outside the observed range).")
        if on < panel.n_weeks:
            assumptions.append(
                f"{channel} was on air in {on} of {panel.n_weeks} weeks. Spend is the average of "
                "its last 13 on-air weeks, and each model's response is taken per on-air week "
                "(the period's response over its on-air weeks), for the test's "
                f"{k} on-air week{'s' if k != 1 else ''}.")
        if not use_carry:
            assumptions.append(
                "The models' response curves describe a sustained spend level, so the effect "
                f"over {k} on-air weeks is taken as {k} on-air weeks' share of the period's "
                "response: carryover building up or fading during the test is not modelled.")
        national = [n for n, r in models.items()
                    if not (r.geos and all(g in r.geos for g in treated))]
        spend_block["scaling"] = {
            n: ({"method": "national curve x treated share", "treated_share": round(share, 4),
                 "basis": f"the treated geos' share of {channel}'s spend over its last 13 "
                          "on-air weeks, taken as the planned spend in the test weeks (not "
                          "revenue or population share)"}
                if n in national else
                {"method": "the treated geos' own curves", "treated_share": None,
                 "basis": "geo-level model"})
            for n in models}
        if national:
            assumptions.append(
                f"For {', '.join(national)} (national curve only), the expected effect is the "
                f"national response scaled by the treated geos' share of {channel}'s on-air "
                f"spend ({share:.1%}, its last 13 on-air weeks, taken as the test weeks' "
                "planned spend), not by revenue or population share.")
    elif design == "creative_swap":
        if not creatives or not creatives.get("treatment") or not creatives.get("control"):
            raise UserValueError(
                what="a creative_swap design needs creatives: {treatment, control}.",
                why="a creative swap compares a new creative with the one it replaces.",
                next_step='set creatives to {"treatment": "<new creative>", '
                          '"control": "<current creative>"}.')
        treated = groups["treatment"]
        share, recent = share_of(channel, treated)
        total_change = 0.0
        new, old = creatives["treatment"], creatives["control"]
        for name, r in models.items():
            rows = {c["creative"]: c for c in (r.creatives or ())}
            if new not in rows or old not in rows:
                continue
            per_model[name] = _creative_swap_draws(r, channel, rows[new], rows[old],
                                                   recent, treated, weeks, seed)
        if not per_model and not effect_prior:
            raise UserValueError(
                what=f"no loaded model estimates both creatives {new!r} and {old!r}.",
                why="creative effectiveness comes from the hb engine, and no loaded model "
                    "lists both creatives." + "".join(
                        " " + left_out_text(n, w) for n, w in models_left_out.items()),
                next_step="check the creative names against the hb model's creatives, or pass "
                          "effect_prior (the expected effect of the swap).")
        spend_block = {"x": _r({g: recent[g] for g in treated}),
                       "delta_x": _r({g: 0.0 for g in treated}),
                       "swap": f"spend moves from {old} to {new} in the treated geos"}
        warnings.append(NO_CARRYOVER.format(weeks=weeks))
        assumptions.append("A creative's effect is its relative effect times the channel's ROI, "
                           "with the interval read as normal: creative draws aren't exported.")
    else:
        a, b = chans
        on_a = groups["a_on_b_on"] + groups["a_on_b_off"]
        on_b = groups["a_on_b_on"] + groups["a_off_b_on"]
        both = groups["a_on_b_on"]
        sa, ra = share_of(a, both)
        sb, rb = share_of(b, both)
        spend_block = {a: {"x": _r({g: ra[g] for g in on_a}),
                           "delta_x": _r({g: ra[g] * spend_change_pct for g in on_a})},
                       b: {"x": _r({g: rb[g] for g in on_b}),
                           "delta_x": _r({g: rb[g] * spend_change_pct for g in on_b})}}
        warnings.append(NO_CARRYOVER.format(weeks=weeks))
        for c in (a, b):
            warnings += _changed_spend_warnings(changed_spend_extrapolation(models, panel, c, factor),
                                                c, spend_change_pct)
        total_change = (sum(ra[g] for g in on_a) + sum(rb[g] for g in on_b)) * spend_change_pct * weeks
        main_change = 0.0
        for c, on in ((a, on_a), (b, on_b)):
            sh, _ = share_of(c, on)
            main_change += _mean(_mean(channel_change(r, c, factor, on, sh, weeks, synergy=False))
                                 for r in models.values())
        additive = []
        for name, r in models.items():
            v = interaction_change(r, a, b, factor, factor, both, (sa + sb) / 2, weeks)
            if v is None:
                additive.append(name)
            else:
                per_model[name] = v
        if additive:
            assumptions.append(f"{', '.join(additive)} {'has' if len(additive) == 1 else 'have'} "
                               f"no {a} x {b} synergy term, so {'it predicts' if len(additive) == 1 else 'they predict'} "
                               "an interaction of exactly zero; the expected interaction comes from "
                               "the models that estimate one.")
        if not per_model and not effect_prior:
            warnings.append(f"No loaded model estimates a {a} x {b} synergy, so there's no "
                            "expected interaction to plan for: pass effect_prior to say what "
                            "size of synergy matters.")
    if effect_prior:
        mu, sd = float(effect_prior["mean"]), float(effect_prior.get("sd", 0.0))
        rng = random.Random(seed)
        alt = [rng.gauss(mu, sd) if sd > 0 else mu for _ in range(n_sims)]
        prior_note = f"the effect prior given (mean {mu:,.0f}, sd {sd:,.0f})"
    elif per_model:
        alt = mixture(per_model, n_sims, seed)
        prior_note = "the models' draws, equal weight per model"
    else:
        alt = []
        prior_note = "none"
    # A model that isn't in the average, for its missing adstock say, isn't compared and doesn't decide the cost.
    # The cost of a 2x2 test takes in every model, one without the synergy too.
    in_effect = {n: models[n] for n in per_model}
    averaged = in_effect if design != "factorial" and per_model else models
    compared = {} if effect_prior and design != "factorial" else averaged
    doubts, unlike = one_outcome(compared), None
    regional_currency(compared, panel)
    try:
        doubts += regional_outcome({} if effect_prior else in_effect, panel)
    except UserValueError as e:
        unlike = e
        doubts.append("Reliability check not run: " + " ".join(
            [e.what, *(part[:1].upper() + part[1:] for part in (e.why, e.next_step))]))
    warnings += doubts
    model_warnings += doubts
    expected = {n: _round(_effect(models[n], v)) for n, v in per_model.items()}
    if weeks_kept := kept_by_robyn({n: models[n] for n in per_model}):   # they can be part of why these effects differ
        model_warnings.append(kept_note("robyn", weeks_kept))
        warnings.append(model_warnings[-1])
    pooled = _quantiles(alt) if alt else None
    single = [n for n, v in per_model.items() if _one_number(models[n], v)]
    if pooled and not effect_prior and len(single) == len(per_model):
        pooled["ci90"] = None        # the spread of single numbers isn't a 90% range
    without = [n for n in single if models[n].n_draws]
    if without:
        warnings.append(f"{', '.join(without)} {'gives' if len(without) == 1 else 'give'} this effect as one "
                        "number, without draws, so it counts as certain and the assurance is too high.")
    robyn_like = [n for n, r in models.items() if n in per_model and r.model_selection]
    if robyn_like:
        assumptions.append(f"{', '.join(robyn_like)}'s draws are its Pareto-optimal models "
                           "(model-selection spread, not a posterior); they are weighted like "
                           "posterior draws here.")

    if rope is None:
        med = abs(_quantiles(alt)["median"]) if alt else 0.0
        rope = 0.2 * med if med > 0 else None
    # ---------------------------------------------------------- reliability
    reliability, suggestions = None, []
    # A past week in which a registered test ran holds that test's effect, so
    # a placebo window on it isn't a null (the readout's rule, v0.12).
    earlier = tests_in_history(panel, groups, other_tests or [])
    tested = sorted({w for t in earlier for w in t["weeks"]})
    kept = dict(exclude=tested) if tested else {}
    first = math.ceil(placebo.MIN_TRAINING_PCT * end)
    in_windows = [t["id"] for t in earlier if t["weeks"][-1] >= first and t["weeks"][0] < end]
    # Windows kept, but measured against weeks a test moved (did's pre-period).
    after_test = [s for s in placebo.candidate_starts(end, weeks, exclude=tested)
                  if any(s - pre_weeks <= w < s for w in tested)] if tested else []
    if in_windows:
        it = "it" if len(in_windows) == 1 else "them"
        warnings.append(
            f"{', '.join(in_windows)} {'is' if len(in_windows) == 1 else 'are'} registered in these geos "
            f"during the history, so the placebo windows that overlap {it} are left out of the reliability "
            "check." + (f" {len(after_test)} of the windows kept come within {pre_weeks} weeks after {it} and "
                        f"are compared with weeks {it} moved, so the check's error can be off: treat the "
                        "assurance as approximate." if after_test else ""))
    in_match = [t["id"] for t in earlier if t["weeks"][-1] >= end - pre_weeks]
    if in_match:
        warnings.append(
            f"{', '.join(in_match)}: registered in these geos in the matching pre-period (the last "
            f"{pre_weeks} weeks), so the groups were matched on outcomes a test moved. Wait until those "
            "weeks are behind the pre-period, or leave the geos out.")
    quiet = ("no registered test running in these geos" if other_tests is not None else
             "not checked against other tests")
    est = lambda start, length: (lambda d: (d["estimate"], d["se"]))(  # noqa: E731
        did(panel.subset(start + length), groups, start, length, pre_weeks))
    try:
        if unlike:
            raise unlike
        if rope is None:
            raise UserValueError(
                what="no expected effect and no rope given, so assurance can't be computed.",
                why="assurance is the chance the test clears the smallest effect that matters, "
                    "and neither the models nor the arguments say what that is.",
                next_step="pass rope (the smallest effect that matters), in the same units as "
                          "the test's effect.")
        # With no expected effect the null is still simulated n_sims times
        # (placebo.operating_characteristics); a stand-in effect of one
        # draw would cut the simulation to one and the rate to 0% or 100%.
        rel = placebo.reliability(est, end, measured, alt, rope, n_folds=n_folds,
                                  threshold=threshold, seed=seed, n_sims=n_sims,
                                  strategy=fold_strategy, **kept)
        if geo_multiple != 1:
            sd = 1 / math.sqrt(geo_multiple)
            rel["operating_characteristics"] = placebo.operating_characteristics(
                [t * sd for t in rel["_theta_new"]], [s * sd for s in rel["_fold_sds"]], alt, rope,
                threshold, seed)
        oc = rel["operating_characteristics"]
        reliability = {k: v for k, v in rel.items() if not k.startswith("_")}
        reliability["folds"] = [{**f, "start_date": panel.dates[f["start"]]}
                                for f in reliability["folds"]]
        reliability["estimator"] = ("built-in difference in differences (equals PyFixest's "
                                    "two-way fixed effects on this panel)")
        n_win = len(reliability["folds"])
        reliability["placebo_windows"] = n_win
        reliability["fold_strategy"] = fold_strategy
        reliability.update(fpr_resolution(rel, fold_strategy))
        # The error's two parts, so a longer window's extra noise can be shown:
        # the spread of the simulated null effect and the folds' own sds.
        th = rel["_theta_new"]
        mt = sum(th) / len(th)
        reliability["null_predictive_sd"] = round(
            math.sqrt(sum((x - mt) ** 2 for x in th) / max(len(th) - 1, 1)), 2)
        reliability["median_fold_sd"] = round(sorted(rel["_fold_sds"])[len(rel["_fold_sds"]) // 2], 2)
        k = reliability["effective_windows"]
        where = (f"{n_win} overlapping placebo windows in this data's history ({quiet}), "
                 f"worth about {k} non-overlapping {'one' if k == 1 else 'ones'}"
                 if fold_strategy == "all" and n_win != k else
                 f"{n_win} placebo window{'s' if n_win != 1 else ''} in this data's history ({quiet})")
        rates = ("the assurance and false positive rate rest" if alt else
                 "the false positive rate rests")
        reliability["caveat"] = (
            f"The test's error comes from {where}, so {rates} "
            f"on {k} draw{'s' if k != 1 else ''} of how matched geos drift apart: treat "
            f"{'them' if alt else 'it'} as approximate.")
        if not reliability["fpr_can_tell_target"]:
            reliability["caveat"] += " " + reliability["fpr_note"]
        if alt and not rates_only:
            reliability["assurance_by_effect"] = _by_effect(rel, alt, rope, threshold, seed)
            # An effect given by hand can stand beside models that can't be averaged, but this sets those side by side.
            reliability["separation"] = (_separation(per_model, rel, seed)
                                         if len(per_model) > 1 and _in_one_unit(in_effect, panel) else None)
        if suggest and alt and spend_block.get("carryover"):
            assumptions.append(
                "No suggestions: they scale the expected effect in proportion to the test's "
                "length, which carryover makes wrong; rerun the design at other lengths and "
                "cool-downs instead (see design.carryover_grid).")
        elif suggest and alt:
            suggestions = _suggestions(est, panel, end, weeks, alt, rope, threshold, n_folds,
                                       seed, n_sims, design, spend_change_pct, len(geos), oc,
                                       fold_strategy, tested)
    except ValueError as e:
        text = (" ".join((e.what, e.why, e.next_step)) if isinstance(e, UserFacingError)
                else str(e))
        if e is not unlike:              # that one is said already
            warnings.append(f"Reliability check not run: {text}")
        oc = None

    in_design = anomaly_overlaps(panel, groups, end, pre_weeks, measured,
                                 (reliability or {}).get("folds") or [], anomalies or [])
    warnings += [a["warning"] for a in in_design]

    verdict, verdict_text = _verdict(oc, alt, (reliability or {}).get("effective_windows"))
    # An assurance that wasn't simulated (no expected effect) isn't a low one.
    if (design == "factorial" and oc and oc.get("assurance") is not None
            and oc["assurance"] < TARGET_ASSURANCE):
        verdict_text += (" With only the geos available, a 2x2 test is unlikely to pin the "
                         "synergy down; the suggestions say what would.")
    cost = _cost(design, alt, total_change,
                 main_change if design == "factorial" else None, no_net=why_no_net(averaged))
    out = {
        "design_type": design,
        "channel": channel if design != "factorial" else None,
        "channels": chans if design == "factorial" else None,
        "creatives": dict(creatives) if creatives else None,
        "weeks": weeks,
        "cooldown_weeks": cooldown_weeks,
        "measured_weeks": measured,
        "calendar": calendar,
        "start_after": panel.dates[-1],
        "spend_change_pct": spend_change_pct,
        "geos": groups,
        "excluded_geos": split["excluded"],
        "matching": {"pairs": split.get("pairs"), "quads": split.get("quads"),
                     "distance": "(1 - correlation of weekly series / mean) + |log level ratio| "
                                 "+ 52 x |weekly relative trend difference|",
                     "rerandomisation": split["rerandomisation"]},
        "balance": bal,
        "spend": spend_block,
        "expected_effect": {"by_model": expected,
                            "pooled": _round(pooled) if pooled else None,
                            "source": prior_note,
                            "measures": ("interaction contrast in the both-changed geos"
                                         if design == "factorial" else
                                         "total outcome change in the treated geos over the test")},
        "rope": _round(rope), "decision_threshold": threshold,
        "reliability": reliability,
        "cost": cost,
        "verdict": verdict,
        "summary": None,
        "suggestions": suggestions,
        "assumptions": assumptions + [
            "Placebo-in-time assumes the past weeks are representative of the test weeks "
            "(" + ("no test outside the registry ran in them" if other_tests is not None else
                   "no other test ran in them, which wasn't checked")
            + ", and no unusual shock lies ahead).",
            f"ROPE rule: an answer is Actionable when the posterior puts at least {threshold:.0%} "
            f"on an effect beyond ±{_fmt(rope)}, Practically null when it puts that much inside, "
            "and Indeterminate otherwise (Kruschke 2018; Bugaev & Trujillo)."],
        "warnings": warnings,
        "anomalies_in_design": in_design,
        "models_left_out": models_left_out,
        "other_tests": {"checked": other_tests is not None, "in_placebo_weeks": in_windows,
                        "windows_compared_with_test_weeks": len(after_test),
                        "in_matching_weeks": in_match},
    }
    if rates_only:
        return out
    out["aa_period"] = aa_period(panel, groups, end, bal, reliability, pre_weeks, tested, seed,
                                 n_sims)
    out["summary"] = " ".join([_summary(out, verdict_text), *model_warnings])
    aa = out["aa_period"]
    out["summary"] += (f" Before the test, run both groups unchanged for {aa['weeks']} weeks to check "
                       f"the set-up and the data feed (an A/A period, {aa['status']}; see aa_period).")
    if calendar:
        out["summary"] += " Test calendar: " + calendar["note"]
    if reliability and reliability.get("caveat"):
        out["summary"] += " " + reliability["caveat"]
    return out


def anomaly_overlaps(panel: GeoPanel, groups: Mapping[str, Sequence[str]], end: int, pre_weeks: int,
                     measured: int, folds: Sequence[Mapping], anomalies: Sequence[Mapping]) -> list[dict]:
    """Anomaly events (diagnose_data's ``geo``, ``first_week``, ``last_week``)
    in the weeks a design leans on, in the test's geos: the matching
    pre-period (the ``pre_weeks`` before ``end``) and each placebo window
    (its ``measured`` weeks and the ``pre_weeks`` before them)."""
    in_test = {g for gs in groups.values() for g in gs}
    pos = {str(d): i for i, d in enumerate(panel.dates)}
    spans = [("the matching pre-period", max(0, end - pre_weeks), end)]
    spans += [(f"the placebo window starting {panel.dates[f['start']]}",
               max(0, f["start"] - pre_weeks), f["start"] + measured) for f in folds]
    out = []
    for a in anomalies:
        if a.get("geo") not in in_test or a.get("first_week") not in pos:
            continue
        lo = pos[a["first_week"]]
        hi = pos.get(a.get("last_week") or a["first_week"], lo)
        hits = [name for name, s, e in spans if lo < e and hi >= s]
        if not hits:
            continue
        span = a["first_week"] + (f" to {a['last_week']}" if a.get("last_week") not in (None, a["first_week"]) else "")
        group = next(k for k, gs in groups.items() if a["geo"] in gs)
        out.append({"geo": a["geo"], "first_week": a["first_week"], "last_week": a.get("last_week"),
                    "group": group, "in": hits,
                    "warning": (f"An anomaly ({a['geo']}, {group} group, {span}"
                                + (f", {a['direction']}" if a.get("direction") else "")
                                + f") falls in {'; '.join(hits)}. It moves the groups' matching or the "
                                  "placebo error: mask those geo-weeks or check it is real before "
                                  "trusting the design.")})
    return out


def _creative_swap_draws(r, channel, new_row, old_row, recent, treated, weeks, seed):
    rng = random.Random(seed)
    W = _period_weeks(r)
    ch = r.channels[channel]
    roi = [ch.predict(ch.spend, d) / ch.spend for d in _draws(r)] if ch.spend else [0.0]

    def draw(row):
        lo, hi = row.get("relative_effect_low"), row.get("relative_effect_high")
        mid = row.get("relative_effect") or 1.0
        sd = (hi - lo) / (2 * 1.645) if lo is not None and hi is not None else 0.0
        return rng.gauss(mid, sd) if sd > 0 else mid
    old_share = old_row.get("spend", 0.0) / ch.spend if ch.spend else 0.0
    swapped = sum(recent[g] for g in treated) * old_share * weeks
    del W
    return [swapped * rng.choice(roi) * (draw(new_row) - draw(old_row)) for _ in range(len(roi))]


def _by_effect(rel, alt, rope, threshold, seed):
    out = []
    for p in (0.1, 0.5, 0.9):
        e = sorted(alt)[int(p * (len(alt) - 1))]
        oc = placebo.operating_characteristics(rel["_theta_new"], rel["_fold_sds"],
                                               [e] * len(rel["_theta_new"]), rope, threshold, seed)
        out.append({"effect_quantile": p, "effect": _round(e),
                    "detection_right_sign": round(oc["assurance_right_sign"], 3)})
    return out


def _separation(per_model, rel, seed):
    """For each pair of models: how often the test's 90% interval would
    exclude the other model's median effect, if one model were right."""
    rng = random.Random(seed)
    theta, sds = rel["_theta_new"], rel["_fold_sds"]
    med = {n: _quantiles(v)["median"] for n, v in per_model.items()}
    names = sorted(per_model)
    out = {}
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            hits = n = 0
            for truth, other in ((a, b), (b, a)):
                for _ in range(1000):
                    sd = rng.choice(sds)
                    est = rng.choice(per_model[truth]) + rng.choice(theta) + rng.gauss(0, sd)
                    hits += abs(est - med[other]) > 1.645 * sd
                    n += 1
            out[f"{a} vs {b}"] = round(hits / n, 3)
    return out


def _suggestions(est, panel, end, weeks, alt, rope, threshold, n_folds, seed, n_sims,
                 design, pct, n_geos, oc, fold_strategy=DEFAULT_FOLD_STRATEGY, tested=()):
    if oc["assurance"] is not None and oc["assurance"] >= TARGET_ASSURANCE and \
            oc["false_positive_rate"] <= MAX_FPR:
        return []
    out = []

    def run(length, effect_scale=1.0, sd_scale=1.0, what=""):
        try:
            rel = placebo.reliability(est, end, length, [a * effect_scale * length / weeks for a in alt],
                                      rope * length / weeks, n_folds=n_folds, threshold=threshold,
                                      seed=seed, n_sims=n_sims, strategy=fold_strategy,
                                      exclude=tested)
        except ValueError as e:
            out.append({"change": what, "possible": False, "reason": str(e)})
            return
        o = rel["operating_characteristics"]
        if sd_scale != 1.0:
            o = placebo.operating_characteristics(
                [t * sd_scale for t in rel["_theta_new"]], [s * sd_scale for s in rel["_fold_sds"]],
                [a * effect_scale * length / weeks for a in alt], rope * length / weeks,
                threshold, seed)
        out.append({"change": what, "possible": True,
                    "assurance": round(o["assurance"], 3),
                    "false_positive_rate": round(o["false_positive_rate"], 3),
                    **fpr_resolution(rel, fold_strategy)})
    run(weeks * 2, what=f"run it for {weeks * 2} weeks instead of {weeks}")
    if design == "scale_up":
        run(weeks, effect_scale=2.0, what=f"double the spend change (+{pct * 2:.0%})")
    elif design == "go_dark":
        out.append({"change": "a bigger spend change", "possible": False,
                    "reason": "going dark already removes all the channel's spend"})
    else:
        run(weeks, effect_scale=2.0, what="double the spend change in each group")
    run(weeks, sd_scale=1 / math.sqrt(2),
        what=f"twice as many geos ({2 * n_geos}); approximate: noise and structural error "
             "scaled by 1/sqrt(2), which assumes the new geos behave like these")
    return out


def effective_windows(rel: Mapping, strategy: str) -> int:
    """How many non-overlapping windows the false positive rate rests on:
    the history's separate windows under ``all`` (each overlapping window
    is weighted to that count), at most that under ``random`` (its windows
    may overlap). When the history holds no separate window, that is 0,
    whatever the strategy: never the number of windows drawn."""
    n_win, n_sep = len(rel["folds"]), rel.get("separate_windows")
    if n_sep is None:                      # an older result without the count
        return n_win
    return n_sep if strategy == "all" else min(n_win, n_sep)


def windows_text(k: int) -> str:
    return f"{k} effective window{'' if k == 1 else 's'}"


def fpr_resolution(rel: Mapping, strategy: str) -> dict:
    """The effective windows, and whether they're enough to tell MAX_FPR
    from twice it (FPR_RESOLUTION_WINDOWS, a rule of thumb)."""
    k = effective_windows(rel, strategy)
    ok = k >= FPR_RESOLUTION_WINDOWS
    out = {"effective_windows": k, "fpr_can_tell_target": ok}
    if not ok:
        out["fpr_note"] = (
            f"The false positive rate rests on {windows_text(k)}, too few to tell "
            f"{MAX_FPR:.0%} from {2 * MAX_FPR:.0%} (a rule of thumb asks for "
            f"{FPR_RESOLUTION_WINDOWS}).")
    return out


def _fpr_text(fpr: float, k: int | None) -> str:
    return f"{fpr:.0%} false positive rate" + (f" (from {windows_text(k)})" if k else "")


def _verdict(oc, alt, k: int | None = None):
    if oc is None:
        return "not assessed", "The reliability check couldn't run, so it's unknown whether this test can give a clear answer."
    fpr, a = oc["false_positive_rate"], oc["assurance"]
    if a is None:
        return "not assessed", (f"Without an expected effect, only the false positive rate is "
                                f"known ({_fpr_text(fpr, k)}).")
    if a >= TARGET_ASSURANCE and fpr <= MAX_FPR:
        return "clear answer likely", (f"The history says this test should give a clear answer: "
                                       f"{a:.0%} assurance, {_fpr_text(fpr, k)}.")
    if a < 0.5:
        return "unlikely to give a clear answer", (
            f"The history says this test is unlikely to give a clear answer: only {a:.0%} "
            f"assurance (the chance of an Actionable result if the effect is as the models "
            f"expect), with a {_fpr_text(fpr, k)}.")
    return "risky", (f"This test could give a clear answer, but not reliably: {a:.0%} assurance "
                     f"(target {TARGET_ASSURANCE:.0%}) and a {_fpr_text(fpr, k)} "
                     f"(target at most {MAX_FPR:.0%}).")


def why_no_net(models: Mapping) -> str:
    """Why the spend a test changes can't be taken off the outcome it
    changes, "" when it can: every model's outcome is revenue."""
    return next((outcomes.no_net(r) for r in models.values() if not getattr(r, "money_outcome", True)), "")


def _cost(design, alt, total_change, main_change=None, no_net=""):
    """What a test costs. ``no_net``: why there is no net figure (issue 176)."""
    if not alt and main_change is None:
        return {"spend_change": _round(total_change)}
    alt = alt or [0.0]
    eff = _mean(alt) + ((main_change or 0.0) if design == "factorial" else 0.0)
    out = {"spend_change": _round(total_change), "expected_outcome_change": _round(eff)}
    if design == "creative_swap":
        return {**out, "text": "A creative swap moves spend without changing it."}
    text = {"go_dark": f"Going dark saves {_fmt(-total_change)} of spend and is expected to "
                       f"{'gain' if eff > 0 else 'lose'} {_fmt(abs(eff))} of outcome over the test",
            "scale_up": f"Scaling up costs {_fmt(total_change)} of extra spend and is expected to "
                        f"return {_fmt(eff)}" + (" of outcome" if no_net else ""),
            "factorial": f"The test changes spend by {_fmt(total_change)} across the groups and "
                         f"is expected to change outcome by {_fmt(eff)}, mostly the channels' own effects"}[design]
    if no_net:
        return {**out, "text": f"{text}. There is no net figure: {no_net}."}
    return {**out, "net": _round(eff - total_change), "text": f"{text} (net {_fmt(eff - total_change)})."}


def _summary(d, verdict_text):
    if d["design_type"] == "factorial":
        what = f"a 2x2 test of {d['channels'][0]} x {d['channels'][1]}"
        groups = ", ".join(f"{len(v)} geos {k}" for k, v in d["geos"].items())
    else:
        what = {"go_dark": f"switching {d['channel']} off", "scale_up":
                f"raising {d['channel']} spend by {d['spend_change_pct']:.0%}",
                "creative_swap": f"swapping {d['channel']} creatives"}[d["design_type"]]
        groups = (f"{len(d['geos']['treatment'])} treated and {len(d['geos']['control'])} "
                  "control geos")
    pooled = d["expected_effect"]["pooled"]
    eff = ("" if not pooled else
           f" The models expect {_fmt(pooled['median'])} (90% range {_fmt(pooled['ci90'][0])} to "
           f"{_fmt(pooled['ci90'][1])})." if pooled["ci90"] else
           f" The models expect {_fmt(pooled['median'])}, with no range: no draws for it.")
    bal = {"good": "Groups are well balanced before the test.",
           "acceptable": "Groups are reasonably balanced before the test.",
           "poor": "Groups are poorly balanced before the test; see warnings."}[d["balance"]["rating"]]
    sug = ""
    if d["suggestions"]:
        best = max((s for s in d["suggestions"] if s.get("possible")),
                   key=lambda s: s["assurance"], default=None)
        if best:
            sug = (f" What would help most: {best['change']} (assurance {best['assurance']:.0%}).")
    return (f"Proposed test: {what} for {d['weeks']} weeks in {groups}, matched on pre-period "
            f"outcomes. {bal}{eff} {verdict_text}{sug}")


def _round(v):
    if isinstance(v, float):
        return round(v, 6) if abs(v) < 1 else round(v, 2)
    if isinstance(v, dict):
        return {k: _round(x) for k, x in v.items()}
    if isinstance(v, list):
        return [_round(x) for x in v]
    return v


def _r(d: dict) -> dict:
    return {k: round(v, 2) for k, v in d.items()}


def _fmt(v) -> str:
    if v is None:
        return "n/a"
    return f"{v:,.0f}" if abs(v) >= 100 else f"{v:,.2f}"


# --------------------------------------------- dark weeks x cool-down grid

MIN_PLACEBO_WINDOWS = 6
# Flag a grid cell when the overlapping-window and separate-window noise
# estimates (null predictive sd) differ by more than this share.
STRATEGY_DISAGREE = 0.25


def _grid_cell(models, panel, pooled, kw, rope, t, max_fpr, target) -> dict:
    """One grid cell's figures for a design run (``pooled``, all models) at
    a fixed ROPE: false positive rate, the null's spread, each model's
    assurance and, with the truth ``t``, the true one."""
    rel = pooled["reliability"] or {}
    oc = rel.get("operating_characteristics") or {}
    out = {"false_positive_rate": oc.get("false_positive_rate"),
           "null_predictive_sd": rel.get("null_predictive_sd"),
           "median_fold_sd": rel.get("median_fold_sd"),
           "null_mean": ((rel.get("null_model") or {}).get("mu") or {}).get("mean"),
           "by_model": {}}
    for name in pooled["expected_effect"]["by_model"]:
        one = design_experiment({name: models[name]}, panel, rope=rope, **kw)
        o = (one["reliability"] or {}).get("operating_characteristics") or {}
        carry = (one["spend"].get("carryover") or {}).get(name) or {}
        out["by_model"][name] = {
            "expected_lift": one["expected_effect"]["by_model"][name]["mean"],
            "assurance": o.get("assurance"),
            "adstock_share_measured": carry.get("adstock_share_measured"),
            "point_estimate_only": carry.get("point_estimate_only")}
    fpr = out["false_positive_rate"]
    engines = [v["assurance"] for v in out["by_model"].values() if v["assurance"] is not None]
    out["pessimistic_assurance"] = min(engines) if engines else None
    out["meets_rule"] = bool(engines and fpr is not None and fpr <= max_fpr
                             and min(engines) >= target)
    if t is not None:
        one = design_experiment(models, panel, rope=rope,
                                effect_prior={"mean": t["lift"], "sd": 0.0}, **kw)
        o = (one["reliability"] or {}).get("operating_characteristics") or {}
        out["truth"] = {"lift": t["lift"], "share_captured": t["share_captured"],
                        "assurance": o.get("assurance"),
                        "lift_over_rope": round(abs(t["lift"]) / rope, 3) if rope else None}
        ta = out["truth"]["assurance"]
        out["meets_rule_under_truth"] = bool(fpr is not None and fpr <= max_fpr
                                             and ta is not None and ta >= target)
    return out


def carryover_grid(models: Mapping, panel: GeoPanel, channel: str, *,
                   dark_weeks: Sequence[int] = (2, 3, 4, 5),
                   cooldowns: Sequence[int] = (0, 2, 4, 6),
                   planned_weekly_spend: Mapping[str, float] | None = None,
                   truth=None, max_fpr: float = 0.05,
                   target: float = TARGET_ASSURANCE, seed: int = 0,
                   n_sims: int = 4000) -> dict:
    """Go-dark designs over ``dark_weeks`` x ``cooldowns``: for each, the
    false positive rate, the assurance under every model (each with its own
    adstock) and, if ``truth`` is given, under the true effect.

    ``truth(dark, cooldown, treated_geos) -> {"lift", "share_captured"}``
    gives the true expected lift over the measured weeks and the share of
    the eventual effect it is. Within a cell every variant uses the same
    groups (same seed), the same placebo windows (the full measured length,
    from history only) and the same ROPE (the default from the models
    pooled), so the false positive rate is the cell's. A cell meets the rule
    when its false positive rate is at most ``max_fpr`` and the assurance is
    at least ``target`` under the most pessimistic model."""
    rows = []
    for n in dark_weeks:
        for c in cooldowns:
            # Main figure: every overlapping window, each window's likelihood
            # downweighted to the separate windows' count (placebo.reliability).
            kw = dict(channel=channel, weeks=int(n), cooldown_weeks=int(c), seed=seed,
                      n_sims=n_sims, suggest=False, fold_strategy="all",
                      planned_weekly_spend=planned_weekly_spend)
            pooled = design_experiment(models, panel, **kw)
            rel = pooled["reliability"] or {}
            rope = pooled["rope"]
            treated = pooled["geos"]["treatment"]
            t = truth(int(n), int(c), treated) if truth is not None else None
            n_sep = rel.get("separate_windows") or 0
            row = {"dark_weeks": int(n), "cooldown_weeks": int(c), "measured_weeks": int(n + c),
                   "placebo_windows": rel.get("placebo_windows"),
                   "separate_windows": n_sep,
                   "likelihood_weight": rel.get("likelihood_weight"),
                   "few_separate_windows": n_sep < MIN_PLACEBO_WINDOWS,
                   "rope": rope,
                   "spend_change": (pooled["cost"] or {}).get("spend_change"),
                   "separation": rel.get("separation"),
                   "left_out": pooled["spend"].get("left_out"),
                   "warnings": pooled["warnings"]}
            row.update(_grid_cell(models, panel, pooled, kw, rope, t, max_fpr, target))
            row["strategies_disagree"] = None
            if n_sep >= 2:
                skw = {**kw, "fold_strategy": "sequential", "n_folds": n_sep}
                seq = design_experiment(models, panel, rope=rope, **skw)
                row["separate_windows_sensitivity"] = {
                    "strategy": "sequential: the non-overlapping windows only",
                    "windows": n_sep,
                    **_grid_cell(models, panel, seq, skw, rope, t, max_fpr, target)}
                # Compare the noise estimates, not FPR or assurance (those can
                # be fractions of a percent, so their relative change blows up).
                a, b = row["null_predictive_sd"], row["separate_windows_sensitivity"][
                    "null_predictive_sd"]
                row["null_sd_relative_difference"] = round(abs(a - b) / b, 3) if b else None
                row["strategies_disagree"] = bool(b and abs(a - b) / b > STRATEGY_DISAGREE)
            rows.append(row)
    return {"channel": channel, "rule": {"max_false_positive_rate": max_fpr,
                                         "min_assurance": target,
                                         "under": "the most pessimistic model, and the truth "
                                                  "where it is known"},
            "placebo_windows": ("every eligible window, overlapping, each window's "
                                "likelihood weighted by separate / overlapping windows; "
                                "the separate (non-overlapping) windows are the sensitivity"),
            "min_separate_windows": MIN_PLACEBO_WINDOWS,
            "strategy_disagree_threshold": STRATEGY_DISAGREE, "cells": rows,
            "meeting_rule": [(r["dark_weeks"], r["cooldown_weeks"]) for r in rows
                             if r["meets_rule"]]}
