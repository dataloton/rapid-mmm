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

import math
import random
from collections.abc import Mapping, Sequence

from . import placebo
from .geo_data import GeoPanel

DESIGNS = ("go_dark", "scale_up", "creative_swap", "factorial")
DEFAULT_PRE_WEEKS = 26
SMD_GOOD, SMD_POOR = 0.10, 0.25
MIN_SERIES_CORR = 0.80
TARGET_ASSURANCE = 0.80
MAX_FPR = 0.10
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
            raise ValueError(f"geo {g} has no positive outcome in the pre-period")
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
    for tries in range(1, MAX_RERANDOMISATIONS + 1):
        groups = draw()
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


# ---------------------------------------------------- expected effects

def _period_weeks(period: str) -> float:
    import datetime
    try:
        a, b = period.split("/")
        days = (datetime.date.fromisoformat(b) - datetime.date.fromisoformat(a)).days + 1
        return max(days / 7.0, 1.0)
    except (ValueError, AttributeError):
        raise ValueError(f"can't read the model period {period!r} (expected start/end dates)")


def _draws(r) -> list[int | None]:
    n = r.n_draws
    return list(range(n)) if n else [None]


def channel_change(r, channel: str, factor: float, treated: Sequence[str],
                   share: float, weeks: int, synergy: bool = True) -> list[float]:
    """Per draw: the outcome change over ``weeks`` in the treated geos when
    the channel's spend there is multiplied by ``factor``."""
    W = _period_weeks(r.period)
    geo_level = bool(r.geos) and all(g in r.geos for g in treated)
    units = [(r.for_geo(g), 1.0) for g in treated] if geo_level else [(r, share)]
    out = []
    for d in _draws(r):
        tot = 0.0
        for sub, s in units:
            ch = sub.channels[channel]
            cur, new = ch.predict(ch.spend, d), ch.predict(ch.spend * factor, d)
            tot += s * (new - cur)
            if synergy:
                for it in sub.interactions:
                    if channel in (it.channel_a, it.channel_b) and cur > 0:
                        tot += s * it.lift_at(d) * (new / cur - 1.0)
        out.append(tot * weeks / W)
    return out


def interaction_change(r, a: str, b: str, fa: float, fb: float, both: Sequence[str],
                       share: float, weeks: int) -> list[float] | None:
    """Per draw: the interaction contrast a 2x2 test would measure in the
    both-changed geos, if the model has an a x b synergy; else None."""
    its = [i for i in r.interactions if {i.channel_a, i.channel_b} == {a, b}]
    if not its:
        return None
    W = _period_weeks(r.period)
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
                      n_sims: int = 4000, suggest: bool = True) -> dict:
    """Propose a geo test and say how likely it is to give a clear answer.

    ``models`` maps name to MMMResults. Spend changes: go_dark removes the
    channel in treated geos (``spend_change_pct`` -1); scale_up adds
    ``spend_change_pct`` (default +0.5); factorial applies the change to
    each channel in its "on" geos (go dark by default). ``effect_prior``
    ({"mean", "sd"}) replaces the models' expected effect.
    """
    if design not in DESIGNS:
        raise ValueError(f"design must be one of {', '.join(DESIGNS)}")
    weeks = int(weeks)
    if weeks < 1:
        raise ValueError("weeks must be at least 1")
    geos = list(geos or panel.geos)
    unknown = sorted(set(geos) - set(panel.geos))
    if unknown:
        raise ValueError(f"geo(s) not in the geo data: {', '.join(unknown)}")
    end = panel.n_weeks
    assumptions, warnings = [], []

    if design == "factorial":
        if not channels or len(channels) != 2 or channels[0] == channels[1]:
            raise ValueError("a factorial design needs channels: two different channels [A, B]")
        if len(geos) < 8:
            raise ValueError(
                f"a 2x2 factorial test needs four groups of at least 2 geos to estimate anything "
                f"(8 geos); there are {len(geos)}. Use a one-channel test, or add geos.")
        chans = list(channels)
        if len(geos) < 16:
            warnings.append(f"Only {len(geos) // 4} geos per group: an interaction is a "
                            "difference of four group averages, so its noise is about twice a "
                            "one-channel test's. Expect low assurance unless the synergy is large.")
    else:
        if not channel:
            raise ValueError("channel is required")
        chans = [channel]
        if len(geos) < 4:
            raise ValueError(f"a geo test needs at least 4 geos (2 per group); there are {len(geos)}")
    for ch in chans:
        for name, r in models.items():
            if ch not in r.channels:
                raise ValueError(f"model {name!r} has no channel {ch!r}")

    if spend_change_pct is None:
        spend_change_pct = 0.5 if design == "scale_up" else -1.0
    if design == "go_dark" and spend_change_pct != -1.0:
        raise ValueError("a go-dark test removes all the channel's spend (spend_change_pct -1); "
                         "use scale_up for other changes")
    if design == "scale_up" and spend_change_pct <= 0:
        raise ValueError("a scale-up test needs spend_change_pct > 0")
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
        recent = panel.weekly_spend(ch, panel.geos)
        tot = sum(recent.values())
        return (sum(recent[g] for g in gs) / tot if tot else 0.0), recent

    per_model: dict[str, list[float]] = {}
    spend_block: dict = {}
    if design in ("go_dark", "scale_up"):
        treated = groups["treatment"]
        share, recent = share_of(channel, treated)
        x = {g: recent[g] for g in treated}
        dx = {g: recent[g] * spend_change_pct for g in treated}
        spend_block = {"x": _r(x), "delta_x": _r(dx)}
        total_change = sum(dx.values()) * weeks
        for name, r in models.items():
            per_model[name] = channel_change(r, channel, factor, treated, share, weeks)
        assumptions.append("The models' response curves describe a sustained spend level, so the "
                           f"effect over {weeks} weeks is taken as {weeks} weeks' share of the "
                           "period's response: carryover building up or fading during the test is "
                           "not modelled.")
        if any(not (r.geos and all(g in r.geos for g in treated)) for r in models.values()):
            assumptions.append("For national models, each geo's response is the national curve "
                               "scaled by the geo's share of the channel's spend (recent 13 weeks).")
    elif design == "creative_swap":
        if not creatives or not creatives.get("treatment") or not creatives.get("control"):
            raise ValueError("a creative_swap design needs creatives: {treatment, control}")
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
            raise ValueError(f"no loaded model estimates both creatives {new!r} and {old!r} "
                             "(creative effectiveness comes from the hb engine); pass effect_prior")
        spend_block = {"x": _r({g: recent[g] for g in treated}),
                       "delta_x": _r({g: 0.0 for g in treated}),
                       "swap": f"spend moves from {old} to {new} in the treated geos"}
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
    expected = {n: _round(_quantiles(v)) for n, v in per_model.items()}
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
    est = lambda start, length: (lambda d: (d["estimate"], d["se"]))(  # noqa: E731
        did(panel.subset(start + length), groups, start, length, pre_weeks))
    try:
        if rope is None:
            raise ValueError("no expected effect and no rope given, so assurance can't be "
                             "computed; pass rope (the smallest effect that matters)")
        rel = placebo.reliability(est, end, weeks, alt or [0.0], rope, n_folds=n_folds,
                                  threshold=threshold, seed=seed, n_sims=n_sims)
        oc = rel["operating_characteristics"]
        if not alt:
            oc["assurance"] = None
        reliability = {k: v for k, v in rel.items() if not k.startswith("_")}
        reliability["folds"] = [{**f, "start_date": panel.dates[f["start"]]}
                                for f in reliability["folds"]]
        reliability["estimator"] = ("built-in difference in differences (equals PyFixest's "
                                    "two-way fixed effects on this panel)")
        if alt:
            reliability["assurance_by_effect"] = _by_effect(rel, alt, rope, threshold, seed)
            reliability["separation"] = _separation(per_model, rel, seed) if len(per_model) > 1 else None
        if suggest and alt:
            suggestions = _suggestions(est, panel, end, weeks, alt, rope, threshold, n_folds,
                                       seed, n_sims, design, spend_change_pct, len(geos), oc)
    except ValueError as e:
        warnings.append(f"Reliability check not run: {e}")
        oc = None

    verdict, verdict_text = _verdict(oc, alt)
    if design == "factorial" and oc and (oc.get("assurance") or 0) < TARGET_ASSURANCE:
        verdict_text += (" With only the geos available, a 2x2 test is unlikely to pin the "
                         "synergy down; the suggestions say what would.")
    cost = _cost(design, alt, total_change,
                 main_change if design == "factorial" else None)
    out = {
        "design_type": design,
        "channel": channel if design != "factorial" else None,
        "channels": chans if design == "factorial" else None,
        "creatives": dict(creatives) if creatives else None,
        "weeks": weeks,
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
                            "pooled": _round(_quantiles(alt)) if alt else None,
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
            "(no other test of this kind ran in them, and no unusual shock lies ahead).",
            f"ROPE rule: an answer is Actionable when the posterior puts at least {threshold:.0%} "
            f"on an effect beyond ±{_fmt(rope)}, Practically null when it puts that much inside, "
            "and Indeterminate otherwise (Kruschke 2018; Bugaev & Trujillo)."],
        "warnings": warnings,
    }
    out["summary"] = _summary(out, verdict_text)
    return out


def _creative_swap_draws(r, channel, new_row, old_row, recent, treated, weeks, seed):
    rng = random.Random(seed)
    W = _period_weeks(r.period)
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
                 design, pct, n_geos, oc):
    if oc["assurance"] is not None and oc["assurance"] >= TARGET_ASSURANCE and \
            oc["false_positive_rate"] <= MAX_FPR:
        return []
    out = []

    def run(length, effect_scale=1.0, sd_scale=1.0, what=""):
        try:
            rel = placebo.reliability(est, end, length, [a * effect_scale * length / weeks for a in alt],
                                      rope * length / weeks, n_folds=n_folds, threshold=threshold,
                                      seed=seed, n_sims=n_sims)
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
                    "false_positive_rate": round(o["false_positive_rate"], 3)})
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


def _verdict(oc, alt):
    if oc is None:
        return "not assessed", "The reliability check couldn't run, so it's unknown whether this test can give a clear answer."
    fpr, a = oc["false_positive_rate"], oc["assurance"]
    if a is None:
        return "not assessed", (f"Without an expected effect, only the false positive rate is "
                                f"known ({fpr:.0%}).")
    if a >= TARGET_ASSURANCE and fpr <= MAX_FPR:
        return "clear answer likely", (f"The history says this test should give a clear answer: "
                                       f"{a:.0%} assurance, {fpr:.0%} false positive rate.")
    if a < 0.5:
        return "unlikely to give a clear answer", (
            f"The history says this test is unlikely to give a clear answer: only {a:.0%} "
            f"assurance (the chance of an Actionable result if the effect is as the models "
            f"expect), with a {fpr:.0%} false positive rate.")
    return "risky", (f"This test could give a clear answer, but not reliably: {a:.0%} assurance "
                     f"(target {TARGET_ASSURANCE:.0%}) and a {fpr:.0%} false positive rate "
                     f"(target at most {MAX_FPR:.0%}).")


def _cost(design, alt, total_change, main_change=None):
    if not alt and main_change is None:
        return {"spend_change": _round(total_change)}
    alt = alt or [0.0]
    eff = _mean(alt)
    if design == "go_dark":
        return {"spend_change": _round(total_change), "expected_outcome_change": _round(eff),
                "net": _round(eff - total_change),
                "text": f"Going dark saves {_fmt(-total_change)} of spend and is expected to lose "
                        f"{_fmt(-eff)} of outcome over the test (net {_fmt(eff - total_change)})."}
    if design == "scale_up":
        return {"spend_change": _round(total_change), "expected_outcome_change": _round(eff),
                "net": _round(eff - total_change),
                "text": f"Scaling up costs {_fmt(total_change)} of extra spend and is expected to "
                        f"return {_fmt(eff)} (net {_fmt(eff - total_change)})."}
    if design == "factorial":
        eff = (main_change or 0.0) + eff
        return {"spend_change": _round(total_change), "expected_outcome_change": _round(eff),
                "net": _round(eff - total_change),
                "text": f"The test changes spend by {_fmt(total_change)} across the groups and "
                        f"is expected to change outcome by {_fmt(eff)}, mostly the channels' own "
                        f"effects (net {_fmt(eff - total_change)})."}
    return {"spend_change": 0.0, "expected_outcome_change": _round(eff),
            "text": "A creative swap moves spend without changing it."}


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
    eff = (f" The models expect {_fmt(pooled['median'])} (90% range {_fmt(pooled['ci90'][0])} to "
           f"{_fmt(pooled['ci90'][1])})." if pooled else "")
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
