"""Evidence grades, A to D, per model and channel (Phase 3).

The rules and thresholds are fixed in docs/fitting_plans/phase3_evidence.md
(approved 2026-12-10). This module holds the rules as pure functions on
outputs the tools already produce; it reads no file, and never the truth:
grades must be computable for a real client.

Plain Python only (no numpy): the server imports it.
"""

from __future__ import annotations

import math
import random
import re
from datetime import datetime
from statistics import NormalDist
from typing import Iterable, Mapping, Sequence

from . import i18n
from .errors import InternalError
from .i18n import t

GRADES = ("A", "B", "C", "D")
NOT_ASSESSED = None

# Approved 2026-12-10 (R33).
CONTRACTION_LEVELS = ((0.5, "A"), (0.2, "B"), (0.05, "C"))  # else D
SENSITIVITY_SHARE = 0.25          # posterior median move / its 90% width
SENSITIVITY_CAP = "C"             # identifiability when the return depends on the prior (2026-12-20)
FIX_PRIOR = ("Run a geo test on {channel}: its return depends more on the model's starting "
             "assumption than on the data.")              # approved 2026-12-21
COVERAGE_P = 0.90                 # nominal coverage of the holdout interval
COVERAGE_TAIL = 0.025             # binomial tail that fails
COVERAGE_MIN_WEEKS = 8            # below: not assessed
OVER_COVERAGE_FROM = 26           # over-coverage tested only from here
WMAPE_RATIO = 1.5                 # holdout WMAPE / in-sample WMAPE
WMAPE_ABSOLUTE = 0.05             # or a holdout WMAPE this low passes (Amendment A, 2026-12-15)
CONTRADICTION_DRAWS = 4000
CONTRADICTION_SEED = 0
CONTRADICTION_LEVEL = 0.90
NO_MODEL_PASSES = "Not graded: no model passes health"

# Round 2, fixed 2026-12-10 before computing (phase3_evidence.md, "Round 2").
CONTRACTION_MIN_DRAWS = 1000      # R4: prior and posterior draws behind a contraction
BOOTSTRAP_RESAMPLES = 1000        # R4
BOOTSTRAP_SEED = 0                # R4
STABLE_SHARE = 0.80               # R4: below, a grade is "borderline X/Y"
WIDER_THAN_PRIOR = -0.2           # R5: contraction below this fires posterior-wider-than-prior
PAIR_AFTER_CARRYOVER_R = 0.7      # R3: with regions_cannot_separate, a flagged pair
INCONCLUSIVE_WIDTH = 1.0          # R2: relative 90% width above which inconclusive is C


def _rank(g: str) -> int:
    return GRADES.index(g)


def worst(levels: Iterable[str | None]) -> str | None:
    """The lowest of the assessed levels; None when none is assessed."""
    got = [g for g in levels if g is not None]
    return max(got, key=_rank) if got else None


def cap(grade: str, at: str) -> str:
    """``grade`` lowered to at most ``at``."""
    return worst([grade, at])


def step_down(grade: str) -> str:
    return GRADES[min(_rank(grade) + 1, len(GRADES) - 1)]


def _quantile(xs: Sequence[float], q: float) -> float:
    """Linear-interpolation quantile (numpy's default)."""
    s = sorted(xs)
    if not s:
        raise InternalError("no draws")
    h = (len(s) - 1) * q
    lo = math.floor(h)
    hi = min(lo + 1, len(s) - 1)
    return s[lo] + (h - lo) * (s[hi] - s[lo])


# --- Component 1: convergence -------------------------------------------

def convergence_level(status: str | None, *, stuck_chains: bool = False) -> str | None:
    """Health's status on the raw standard: PASS A, REVIEW B, FAIL D; D when
    chains split on the channel. None (not assessed) without a status
    (Robyn). Identified R-hat is reported elsewhere and decides nothing."""
    if stuck_chains:
        return "D"
    return {"PASS": "A", "REVIEW": "B", "FAIL": "D"}.get(status or "")


# --- Component 2: identifiability ---------------------------------------

def data_level(*, on_air_share: float | None, within_geo_cv: float | None,
               in_flagged_pair: bool) -> str:
    """Phase 2's thresholds (existing). A share or a within-region CV that
    can't be measured (no spend weeks, national data) is missing evidence,
    so it gives what weak measured variation gives, C (2026-12-13)."""
    if on_air_share is not None and on_air_share < 0.10:
        return "D"
    if in_flagged_pair or on_air_share is None or within_geo_cv is None or within_geo_cv < 0.10:
        return "C"
    return "A"


def log_contraction(posterior: Sequence[float], *, prior: Sequence[float] | None = None,
                    prior_log_sigma: float | None = None) -> float:
    """1 - (posterior 90% width of log ROI) / (prior 90% width of log ROI).
    The prior width is 2 x 1.645 x sigma for a LogNormal prior, otherwise
    taken from the prior draws."""
    def width(xs):
        logs = [math.log(x) for x in xs if x > 0]
        if len(logs) < 2:
            raise InternalError("needs positive ROI draws")
        return _quantile(logs, 0.95) - _quantile(logs, 0.05)

    if prior_log_sigma is not None:
        pw = 2 * 1.6448536269514722 * prior_log_sigma
    elif prior is not None:
        pw = width(prior)
    else:
        raise InternalError("needs prior draws or the prior's log-scale sigma")
    return 1 - width(posterior) / pw


def contraction_level(c: float) -> str:
    for bound, g in CONTRACTION_LEVELS:
        if c >= bound:
            return g
    return "D"


def _log_width_sorted(logs: Sequence[float]) -> float:
    return _quantile(logs, 0.95) - _quantile(logs, 0.05)


def bootstrap_contraction_levels(posterior: Sequence[float], *, prior: Sequence[float] | None = None,
                                 prior_log_sigma: float | None = None,
                                 resamples: int = BOOTSTRAP_RESAMPLES,
                                 seed: int | str = BOOTSTRAP_SEED) -> list[str]:
    """The contraction level in each of ``resamples`` bootstrap resamples
    (R4): the posterior draws, and the prior draws when the prior's width
    comes from them, drawn with replacement. ``seed`` may be a string, so
    each model x channel gets its own stream."""
    rng = random.Random(seed)
    post = [math.log(x) for x in posterior if x > 0]
    pri = None if prior_log_sigma is not None else [math.log(x) for x in (prior or []) if x > 0]
    if len(post) < 2 or (pri is not None and len(pri) < 2):
        raise InternalError("needs positive ROI draws")
    fixed = 2 * 1.6448536269514722 * prior_log_sigma if prior_log_sigma is not None else None
    out = []
    for _ in range(resamples):
        pw = fixed if fixed is not None else _log_width_sorted([pri[rng.randrange(len(pri))] for _ in pri])
        w = _log_width_sorted([post[rng.randrange(len(post))] for _ in post])
        out.append(contraction_level(1 - w / pw))
    return out


def headline_stability(reported: Mapping[str, str], resampled: Mapping[str, Sequence[Sequence[str]] | None],
                       fixed: Mapping[str, Mapping[str, str]], resamples: int = BOOTSTRAP_RESAMPLES) -> dict:
    """R4 for a headline: in each resample, the lowest grade over the
    healthy models (``resampled[m]`` = (ROI grades, curve grades) per
    resample, or None for a model without a bootstrap, which keeps its
    ``fixed[m]`` grades). ``reported``: the headline's roi_grade and
    curve_grade."""
    out = {}
    for i, key in enumerate(("roi_grade", "curve_grade")):
        per = [worst((resampled[m][i][k] if resampled.get(m) else fixed[m][key]) for m in fixed)
               for k in range(resamples)]
        out[key] = stability(reported[key], per)
    return out


def stability(reported: str | None, resampled: Sequence[str | None]) -> dict:
    """How often ``reported`` holds across bootstrap resamples (R4). Below
    80% the grade is labelled "borderline X/Y": Y is the most frequent other
    grade (a tie goes to the lower grade)."""
    n = len(resampled)
    holds = sum(g == reported for g in resampled) / n if n else 1.0
    out = {"holds": round(holds, 4), "resamples": n}
    if n and holds < STABLE_SHARE:
        others: dict = {}
        for g in resampled:
            if g != reported:
                others[g] = others.get(g, 0) + 1
        alt = max(others, key=lambda g: (others[g], _rank(g) if g else -1))
        out.update(alternative=alt, label=f"borderline {reported}/{alt}")
    return out


def sensitivity_capped(median: float, median_wide: float, width: float) -> bool:
    """True when doubling the prior's log-scale sigma moves the posterior
    median by more than 25% of its 90% interval width: cap at C."""
    return abs(median_wide - median) > SENSITIVITY_SHARE * width


# --- Component 3: agreement ---------------------------------------------

def agreement_level(verdict: str | None, n_healthy: int, *,
                    max_relative_width: float | None = None) -> str | None:
    """compare_models' per-channel verdict among healthy engines. An
    inconclusive verdict supports B only while no compared engine's 90%
    interval is wider than its estimate; otherwise it doesn't support and
    is C (round 2, R2). compare_models calls a verdict inconclusive when an
    interval is wider than its ROI, or (Amendment B, 2026-12-15) when the
    ranges overlap by less than half of the narrower one. R2 reads the
    widths, so it applies to both kinds."""
    if n_healthy < 2 or verdict is None:
        return None
    if verdict == "inconclusive" and max_relative_width is not None \
            and max_relative_width > INCONCLUSIVE_WIDTH:
        return "C"
    return {"agree": "A", "inconclusive": "B", "outlier": "C", "disagree": "D"}[verdict]


def relative_width(roi: float, roi_ci: Sequence[float] | None) -> float | None:
    """(q95 - q05) / ROI; None without an interval, infinite for an ROI at
    or below 0 (as compare_models' is_inconclusive treats it)."""
    if not roi_ci or roi is None:
        return None
    return (roi_ci[1] - roi_ci[0]) / roi if roi > 0 else math.inf


# --- Component 4: experiment backing ------------------------------------

# A test's own range as its record gives it: ([low, high], its level).
RecordedRange = tuple[Sequence[float | None], float]


def recorded_level(level: float | None) -> float:
    """The level of a record's own range as a share. One written as 90 is
    90%; a missing or impossible one is the format's default."""
    level = level or CONTRADICTION_LEVEL
    level = level / 100 if 1 < level < 100 else level
    return level if 0 < level < 1 else CONTRADICTION_LEVEL


def _side_errors(estimate: float, se: float, recorded: RecordedRange | None) -> tuple[float, float]:
    """The error below and above the estimate, as standard errors of a
    normal: ``se``, or the recorded range's own half-width where that is
    wider (a t range from few regions, a placebo or posterior one)."""
    ends, level = recorded or ((), 0.0)
    if len(ends) != 2 or any(v is None or not math.isfinite(v) for v in ends):
        return se, se
    # Never ignored for its level: the wider range would go unread.
    z = NormalDist().inv_cdf((1 + recorded_level(level)) / 2)
    return max(se, (estimate - ends[0]) / z), max(se, (ends[1] - estimate) / z)


def measured_range(estimate: float, se: float, recorded: RecordedRange | None = None, *,
                   level: float = CONTRADICTION_LEVEL) -> tuple[float, float]:
    """The measured lift's range at ``level``: on each side, the wider of
    estimate ± z·se and the recorded range (0.12.2). ``se`` is the total
    error calibration uses (``registry.calibration_se``)."""
    below, above = _side_errors(estimate, se, recorded)
    z = NormalDist().inv_cdf((1 + level) / 2)
    return estimate - z * below, estimate + z * above


def contradiction(estimate: float, se: float, predicted: Sequence[float], *,
                  recorded: RecordedRange | None = None,
                  draws: int = CONTRADICTION_DRAWS, seed: int = CONTRADICTION_SEED,
                  level: float = CONTRADICTION_LEVEL) -> dict:
    """Measured-lift draws Normal(estimate, se) minus the model's
    predicted-lift draws for the same test, paired in turn. A contradiction
    only when the difference's 90% interval excludes 0 (decision 14), and
    still does with the test's own recorded range where that is wider
    (0.12.2): then ``interval_recorded`` gives the interval that decided."""
    if not predicted:
        raise InternalError("needs the model's predicted draws")
    below, above = _side_errors(estimate, se, recorded)
    a = (1 - level) / 2

    def interval(down: float, up: float) -> list[float]:
        rng = random.Random(seed)
        diff = [estimate + (up if (g := rng.gauss(0, 1)) > 0 else down) * g - predicted[i % len(predicted)]
                for i in range(draws)]
        return [_quantile(diff, a), _quantile(diff, 1 - a)]

    lo, hi = interval(se, se)
    out = {"interval": [lo, hi], "contradicts": lo > 0 or hi < 0, "draws": draws, "seed": seed}
    if out["contradicts"] and (below, above) != (se, se):
        lo, hi = interval(below, above)
        if lo <= 0 <= hi:
            out.update(contradicts=False, interval_recorded=[lo, hi])
    return out


def predicts_direction(predicted: Sequence[float], *, level: float = CONTRADICTION_LEVEL) -> int:
    """1 or -1: the side of 0 the model's own range for the test is on; 0
    when that range includes 0, so the model predicts no direction."""
    if not predicted:
        raise InternalError("needs the model's predicted draws")
    a = (1 - level) / 2
    return 1 if _quantile(predicted, a) > 0 else -1 if _quantile(predicted, 1 - a) < 0 else 0


def lift_is_clear(estimate: float, se: float, predicted: Sequence[float], *,
                  recorded: RecordedRange | None = None,
                  level: float = CONTRADICTION_LEVEL) -> bool:
    """Whether a test can confirm a model (0.12.2): the measured lift's
    range (``measured_range``) excludes 0, on the side the model predicts,
    and the model predicts one. A test too noisy to contradict anything
    agrees with every model."""
    lo, hi = measured_range(estimate, se, recorded, level=level)
    side = predicts_direction(predicted, level=level)
    return lo > 0 if side > 0 else hi < 0 if side < 0 else False


def experiment_level(*, validated: bool, contradicts: bool, clear: bool) -> str | None:
    """A: validated, consistent and clear (``lift_is_clear``). D: validated
    and contradicted (also a cap). B: validated and consistent but not
    clear, or flagged for review and consistent. Not
    assessed: flagged and outside (a flagged readout can't contradict the
    model)."""
    if validated:
        return "D" if contradicts else "A" if clear else "B"
    return None if contradicts else "B"


# --- Component 5: knowledge-base entries --------------------------------

def kb_level(caps: Iterable[str]) -> str:
    """The lowest grade_cap among the entries firing; A when none fire."""
    return worst(caps) or "A"


def shapley_shares(players: Sequence[str], value, *, exact_up_to: int = 12,
                   orders: int = 2000, seed: int = 0) -> dict:
    """Each player's Shapley share of value(all players), where ``value``
    maps a frozenset of players to a number (the R² of a least-squares fit
    on those channels' columns) and value(empty) is 0. Exact up to
    ``exact_up_to`` players; above, the mean over ``orders`` random orders
    with ``seed``, with each share's standard error."""
    n = len(players)
    cache: dict[frozenset, float] = {}

    def v(s: frozenset) -> float:
        if s not in cache:
            cache[s] = 0.0 if not s else float(value(s))
        return cache[s]

    total = v(frozenset(players))
    phi = {p: 0.0 for p in players}
    se = None
    if n <= exact_up_to:
        from itertools import combinations
        w = [math.factorial(k) * math.factorial(n - k - 1) / math.factorial(n) for k in range(n)]
        for p in players:
            others = [q for q in players if q != p]
            for k in range(n):
                for s in combinations(others, k):
                    s = frozenset(s)
                    phi[p] += w[k] * (v(s | {p}) - v(s))
        method = "exact"
    else:
        rng = random.Random(seed)
        sums = {p: 0.0 for p in players}
        sq = {p: 0.0 for p in players}
        order = list(players)
        for _ in range(orders):
            rng.shuffle(order)
            s: frozenset = frozenset()
            prev = 0.0
            for p in order:
                s = s | {p}
                cur = v(s)
                m = cur - prev
                sums[p] += m
                sq[p] += m * m
                prev = cur
        phi = {p: sums[p] / orders for p in players}
        se = {p: math.sqrt(max(sq[p] / orders - phi[p] ** 2, 0.0) / orders) for p in players}
        method = f"sampled: {orders} orders, seed {seed}"
    share = {p: (phi[p] / total if total else 0.0) for p in players}
    out = {"r2": total, "contribution": phi, "share": share, "method": method}
    if se is not None:
        out["share_se"] = {p: (se[p] / total if total else 0.0) for p in players}
    return out


# --- Model-level: predictive check --------------------------------------

def _binom_cdf(k: int, n: int, p: float) -> float:
    return sum(math.comb(n, i) * p ** i * (1 - p) ** (n - i) for i in range(0, k + 1))


def coverage_check(n: int, covered: int, *, p: float = COVERAGE_P) -> dict:
    """The holdout's 90% interval covered ``covered`` of ``n`` weeks.
    Under-coverage fails when P(X <= covered) < 0.025, X ~ Binomial(n, 0.9).
    Over-coverage is tested only from 26 weeks: fails when
    P(X >= covered) < 0.025. Below 8 weeks: not assessed."""
    if n < COVERAGE_MIN_WEEKS:
        return {"status": "not assessed", "reason": f"holdout of {n} weeks, under {COVERAGE_MIN_WEEKS}"}
    if not 0 <= covered <= n:
        raise InternalError("covered must be between 0 and n")
    low = _binom_cdf(covered, n, p)
    high = 1 - _binom_cdf(covered - 1, n, p) if covered > 0 else 1.0
    if low < COVERAGE_TAIL:
        return {"status": "fail", "reason": f"{covered} of {n} weeks covered: too few for a 90% interval",
                "p_low": low, "p_high": high}
    if n >= OVER_COVERAGE_FROM and high < COVERAGE_TAIL:
        return {"status": "fail", "reason": f"{covered} of {n} weeks covered: too many for a 90% interval",
                "p_low": low, "p_high": high}
    return {"status": "pass", "reason": f"{covered} of {n} weeks covered", "p_low": low, "p_high": high}


def wmape_check(holdout: float, in_sample: float) -> dict:
    """Passes at most WMAPE_RATIO x the in-sample WMAPE, or at most
    WMAPE_ABSOLUTE (Amendment A, 2026-12-15)."""
    ok = holdout <= WMAPE_RATIO * in_sample or holdout <= WMAPE_ABSOLUTE
    return {"status": "pass" if ok else "fail",
            "reason": (f"holdout WMAPE {holdout:.3f} against in-sample {in_sample:.3f} "
                       f"(limit {WMAPE_RATIO}x, or {WMAPE_ABSOLUTE:.0%})")}


# --- Combining ----------------------------------------------------------

# A check that can't be done is missing evidence, never good evidence, so a
# component that isn't assessed caps the grade at the level weak measured
# evidence would give (approved 2026-12-13). Agreement: a measured outlier,
# or an interval too wide to support, is C. Convergence: C. Experiment
# backing keeps its existing cap at B, the level of a flagged but
# consistent readout. Identifiability's prior part: C (a contraction of
# 0.05-0.2). The predictive check: C, where a failed check caps.
HEALTH_UNKNOWN = "the model's health is unknown"
# v0.12: the prior-overridden check (a calibrated fit graded without the
# fit its prior was converted from) is a prior check too, so it caps where
# identifiability's prior part does: C.
NOT_ASSESSED_CAP = {"agreement": "C", "convergence": "C", "experiment": "B",
                    "prior_part": "C", "predictive_check": "C", "prior_check": "C"}
PRIOR_CHECK_NOT_ASSESSED = "prior check not assessed"
# Its reason when the pair is there but was fitted without the channel (0.12.4).
PAIR_LACKS_CHANNEL = "the uncalibrated fit doesn't include this channel, "
# 0.12.2, two engines are the minimum (docs/DECISIONS.md, 2026-12-23): with
# fewer, no grade goes above Likely. The not-assessed cap above is stricter
# and stays; agreement_cap() is the lower of the two, so loosening that cap
# can't lift an unconfirmed grade past the ceiling.
ONE_ENGINE_CEILING = "B"


def agreement_cap() -> str:
    """The highest grade while agreement isn't assessed, whatever the reason."""
    return worst([NOT_ASSESSED_CAP["agreement"], ONE_ENGINE_CEILING])


ONE_ENGINE = "one healthy engine"
SAME_ENGINE = "the healthy models are fits of one engine"
# v0.12: when diagnose_data blocks, its other checks are "not applicable",
# so nothing data-based can fire; the blocking findings cap every grade at
# D (the verdict is "not ready"), with the findings after the colon.
DATA_BLOCKED = "the data check blocks"


def grade_channel(components: Mapping[str, str | None], *, contradicted: bool = False,
                  shared_blind_spot: bool = False, ppc_failed: bool = False,
                  robyn: bool = False, health_failed: bool = False,
                  health_unknown: bool = False,
                  curve_identifiable: bool = True,
                  not_assessed_why: Mapping[str, str] | None = None,
                  predictive_check_not_assessed: str | None = None,
                  prior_check_not_assessed: str | None = None,
                  data_blocked: str | None = None) -> dict:
    """Weakest link over the assessed components, then the caps, then the
    curve grade. Returns the ROI grade, the curve grade and what set them.
    A component that isn't assessed never raises a grade: it caps it at
    NOT_ASSESSED_CAP, with "<component> not assessed: <why>" as the reason.
    ``prior_check_not_assessed``: why the prior-overridden check couldn't
    run on a calibrated fit (C).
    ``data_blocked``: diagnose_data's blocking findings, which cap at D."""
    why = not_assessed_why or {}
    assessed = {k: g for k, g in components.items() if g is not None}
    grade = worst(assessed.values()) or "A"
    set_by = [k for k, g in assessed.items() if g == grade] or ["no component assessed"]
    caps = []
    rules = [
        (data_blocked is not None, "D", f"{DATA_BLOCKED}: {data_blocked}"),
        (contradicted, "D", "a validated experiment contradicts the model"),
        (shared_blind_spot, "C", "a shared blind spot"),
        (components.get("experiment") is None, NOT_ASSESSED_CAP["experiment"], "no experiment backing"),
        (components.get("agreement") is None, agreement_cap(),
         "agreement not assessed: " + why.get("agreement", ONE_ENGINE)),
        # Robyn has no posterior: its own cap below says so, at the same level.
        (components.get("convergence") is None and not robyn, NOT_ASSESSED_CAP["convergence"],
         "convergence not assessed: " + why.get("convergence", "no sampler status")),
        (ppc_failed, "C", "the predictive check failed"),
        (predictive_check_not_assessed is not None and not ppc_failed, NOT_ASSESSED_CAP["predictive_check"],
         f"predictive check not assessed: {predictive_check_not_assessed}"),
        (prior_check_not_assessed is not None, NOT_ASSESSED_CAP["prior_check"],
         f"{PRIOR_CHECK_NOT_ASSESSED}: {prior_check_not_assessed}"),
        (robyn, "C", "Robyn"),
        (health_failed, "D", "the model failed health"),
        # v0.12: health that can't be judged is not healthy either.
        (health_unknown and not health_failed, "D", HEALTH_UNKNOWN),
    ]
    # The cap that decides the grade is the main reason ("set_by"). Every
    # other cap that applies is kept as a secondary reason ("also_limited_by"),
    # so nothing true is hidden and a looser cap never reads as the grade.
    also: list[str] = []
    for on, at, reason in rules:
        if not on:
            continue
        if _rank(at) > _rank(grade):
            also += caps               # the caps that decided until now are looser
            set_by, caps = [], []
            grade = at
        if _rank(at) == _rank(grade):
            caps.append(reason)
        else:
            also.append(reason)
    curve = grade if curve_identifiable else step_down(grade)
    return {"roi_grade": grade, "curve_grade": curve,
            "set_by": set_by + caps, "also_limited_by": also, "components": dict(components)}


def headline(per_model: Mapping[str, Mapping], healthy: Iterable[str]) -> dict:
    """Per channel: the lowest of each grade over the models that pass
    health; failing models are left out."""
    ok = [m for m in healthy if m in per_model]
    if not ok:
        return {"roi_grade": None, "curve_grade": None, "note": NO_MODEL_PASSES, "models": []}
    return {"roi_grade": worst(per_model[m]["roi_grade"] for m in ok),
            "curve_grade": worst(per_model[m]["curve_grade"] for m in ok),
            "models": ok}


# --- What would raise this grade ------------------------------------------
#
# 0.12.1: from the four answers (weakest_fixes, below the questions), so
# next_step and raise_grade can't name different actions. The round 2 (R6)
# mapping from set_by to an action left reasons without one ("unmapped") and
# could name a test where a test alone wouldn't lift the grade (business E's
# online video: the holdout check and the data held it at C too).

FLIGHTED = "flighted-channels-run-in-high-weeks"


def raise_ranking(raise_by_channel: Mapping[str, Mapping], spend_share: Mapping[str, float],
                  grades_by_channel: Mapping[str, str | None]) -> list[dict]:
    """Channels by spend share, largest first, with their grade, the step to
    start with (``action``) and the others it takes (``also_needed``)."""
    rows = [{"channel": c, "spend_share": round(spend_share.get(c, 0.0), 4),
             "roi_grade": grades_by_channel.get(c), "action": r["action"],
             "also_needed": list(r.get("also_needed") or [])}
            for c, r in raise_by_channel.items()]
    return sorted(rows, key=lambda r: (-r["spend_share"], r["channel"]))


# --- The four questions (0.12.1 item 2, docs/design/grades_framework.md) --
#
# Each question's answer is a word over the levels the rules above already
# compute, so no grade changes: every component, every knowledge entry's cap
# and every cap grade_channel applied belongs to exactly one question, the
# question's letter is the lowest among its own, and the grade is the lowest
# answer. answer_questions checks that against grade_channel's own grade.

QUESTIONS = ("checks", "data", "agreement", "test")
QUESTION_TEXT = {"checks": "Did the model pass its checks?",
                 "data": "Can the data separate this channel?",
                 "agreement": "Do the models agree?",
                 "test": "Has a test confirmed it?"}
ANSWER_WORDS = {"checks": {"A": "Passed", "B": "Review", "C": "Review", "D": "Failed"},
                "data": {"A": "Clear", "B": "Blurred", "C": "Blurred", "D": "Blind"},
                "agreement": {"A": "Agree", "B": "Mixed", "C": "Mixed", "D": "Disagree"},
                "test": {"A": "Confirmed", "B": "None", "C": "None", "D": "Contradicted"}}
GRADE_WORDS = {"A": "Confident", "B": "Likely", "C": "Unclear", "D": "Unreliable"}
# The test answer when the channel's only tests were set aside (B or C).
SET_ASIDE = "Set aside"
SET_ASIDE_FIX = "Settle the set-aside test (re-read or rerun it), or run a new geo test on {channel}."
COMPONENT_QUESTION = {"convergence": "checks", "identifiability": "data", "agreement": "agreement",
                      "experiment": "test"}
# Every knowledge entry belongs to one question (a test checks none is missing).
ENTRY_QUESTION = {
    "stuck-chain-or-competing-modes": "checks", "priors-imply-absurd-media-share": "checks",
    "baseline-speed-differs-across-engines": "checks", "benchmark-prior-pins-carryover": "checks",
    "baseline-level-tradeoff": "checks", "indicator-controls-become-region-intercepts": "checks",
    "raw-controls-act-as-a-second-intercept": "checks",
    "collinear-channels-swap-a-brand-effect": "data", "control-is-a-mediator": "data",
    "demand-following-channel-over-credited": "data", FLIGHTED: "data",
    "vif-passes-but-pairs-are-inseparable": "data", "low-osa-weeks-flagged-as-anomalies": "data",
    "posterior-wider-than-prior": "data",
    "calibration-must-target-the-experiment": "test", "experiment-readout-confounded": "test",
    "go-dark-partial-capture": "test", "prior-cant-override-confounded-evidence": "test",
    "converged-but-wrong": "test", "placebo-draw-dependent": "test",
}
FIX_NONE = "None needed."
FIX_TEST = "Run a geo test on {channel}."
FIX_VARIATION = "Vary its spend more (by region or over time), or run a test."
FIX_VARIATION_ONE_SERIES = "Vary its spend more over time, or run a test."      # data with one region or none
FIX_PROXY = "Add a demand proxy, or run a test."
FIX_DATA = "Fix the data and refit the models."
# No "or run a test" here: with one engine agreement stays unchecked whatever
# a test finds (docs/DECISIONS.md, 2026-12-24). 0.12.1's files still say it.
SECOND_ENGINE = "Fit a second engine on the same data"
FIX_SECOND_MODEL = SECOND_ENGINE + "."
# Both steps when its spend holds the grade too: which comes first, and what each is for.
SECOND_THEN_SPEND = SECOND_ENGINE + " first. Varying spend more, or a test, then helps with the spend problem."
FIX_SETTLE = "A geo test settles which is closer."
ENTRY_FIX = {FLIGHTED: "Run flights in off-peak weeks, or run a test.",
             "collinear-channels-swap-a-brand-effect": FIX_PROXY, "control-is-a-mediator": FIX_PROXY,
             "demand-following-channel-over-credited": FIX_PROXY}
# The model's starting assumptions put media outside the range the check accepts,
# and it was fitted without the settings that start each channel from its return
# (issue 175). PyMC-Marketing's needs the pooling, which a model may have with
# another spread.
FIX_START = 'Set "effect_prior" to "roi" under "model_spec" in hb\'s config, then refit the model.'
FIX_START_PYMC = ('Under "model_spec" in PyMC-Marketing\'s config, set "effect_prior" to "roi" and, under '
                  '"geo_pooling", "sd" to 0.2. Then refit the model.')
# The same step where a client can read it, which names no setting.
START_FOR_CLIENT = "Refit the model with starting assumptions based on each channel's return."
# In its place when no recommended setting lifts that D: the fit already has
# them, they fail too at this level of spend, or there are none for what it
# explains. No test, spend change or other step lifts it either, so the
# channel has no step that raises its grade yet.
NO_STEP = "None yet."
FIX_START_KEPT = NO_STEP + (" The model already has the recommended starting assumptions, and at this level of media "
                            "spend they don't pass this check.")
FIX_START_EITHER = NO_STEP + (" At this level of media spend, the recommended starting assumptions don't pass this "
                              "check either.")
FIX_START_COUNT = NO_STEP + " There are no recommended starting assumptions for a count, such as orders."
# A channel says one: the first here that one of its models has.
NO_START = (FIX_START_KEPT, FIX_START_EITHER, FIX_START_COUNT)
QUESTION_FIX = {"checks": "Review the model's setup and refit it.", "data": FIX_VARIATION,
                "agreement": FIX_SETTLE, "test": "Check the test's design, then rerun it."}

# Each cap grade_channel applies, by its reason (exact, or the start of it):
# (question, level, words, fix). "{rest}" is the reason's text after the colon.
CAP_QUESTION = (
    (DATA_BLOCKED + ": ", "data", "D", "the data check blocks: {rest}", FIX_DATA),
    ("a validated experiment contradicts the model", "test", "D", "a validated test contradicts the model",
     "Recalibrate on the test, or refit, before using this figure."),
    ("a shared blind spot", "data", "C", "every model leans on the same assumption here (a shared blind spot)",
     FIX_PROXY),
    ("no experiment backing", "test", NOT_ASSESSED_CAP["experiment"], "no test on record", FIX_TEST),
    ("agreement not assessed: " + ONE_ENGINE, "agreement", agreement_cap(),
     "only one model compared", FIX_SECOND_MODEL),
    ("agreement not assessed: " + SAME_ENGINE, "agreement", agreement_cap(),
     "every model compared is the same engine", FIX_SECOND_MODEL),
    ("agreement not assessed: the model failed health", "agreement", NOT_ASSESSED_CAP["agreement"],
     "not compared: the model failed its health checks", "Fix or refit the model before comparing it."),
    ("agreement not assessed: " + HEALTH_UNKNOWN, "agreement", NOT_ASSESSED_CAP["agreement"],
     "not compared: the model's health is unknown", "Rerun the model's health checks."),
    ("agreement not assessed: ", "agreement", NOT_ASSESSED_CAP["agreement"], "the models can't be compared: {rest}",
     "Fit the models on the same data file."),
    ("convergence not assessed: ", "checks", NOT_ASSESSED_CAP["convergence"], "no sampler checks: {rest}",
     "Check the model's convergence before relying on it."),
    ("the predictive check failed", "checks", "C", "the holdout check failed",
     "Review the model's baseline and controls, then refit."),
    ("predictive check not assessed: ", "checks", NOT_ASSESSED_CAP["predictive_check"],
     "the holdout check wasn't run: {rest}", "Refit with the last weeks held out (a backtest)."),
    (PRIOR_CHECK_NOT_ASSESSED + ": " + PAIR_LACKS_CHANNEL, "test", NOT_ASSESSED_CAP["prior_check"],
     PAIR_LACKS_CHANNEL + "so whether the test moved the estimate wasn't checked",
     "Fit the uncalibrated model again with this channel."),
    (PRIOR_CHECK_NOT_ASSESSED + ": ", "test", NOT_ASSESSED_CAP["prior_check"],
     "whether the test moved the estimate wasn't checked", "Grade it beside the fit made before calibration."),
    ("Robyn", "checks", "C", "Robyn has no posterior", "Fit a Bayesian engine for ranges."),
    ("the model failed health", "checks", "D", "the model failed its health checks",
     "Fix or refit the model before using it."),
    (HEALTH_UNKNOWN, "checks", "D", "the model's health is unknown", "Rerun the model's health checks."),
)


# The not-assessed caps, by the component they stand in for.
NOT_ASSESSED_KEY = {"no experiment backing": "experiment", "agreement not assessed: ": "agreement",
                    "convergence not assessed: ": "convergence"}


def cap_question(reason: str) -> tuple[str, str, str, str]:
    """(question, level, words, fix) of a cap grade_channel applied. A cap
    with no question stops grading: it would fall outside every answer."""
    for key, q, level, words, fix in CAP_QUESTION:
        exact = not key.endswith((": ", ", "))
        if (exact and reason == key) or (not exact and reason.startswith(key)):
            return q, level, words.format(rest=reason[len(key):] if not exact else ""), fix
    raise InternalError(f"the grade reason {reason!r} belongs to no question (grades.CAP_QUESTION)")


def _sentence(parts: Iterable[str]) -> str:
    text = "; ".join(dict.fromkeys(p for p in parts if p))
    return (text[:1].upper() + text[1:] + ("" if text.endswith(".") else ".")) if text else ""


def answer_questions(graded: Mapping, components: Mapping[str, tuple[str | None, str, str]],
                     entries: Iterable[tuple[str, str | None, str]], evidence: Mapping[str, str],
                     channel: str, set_aside: str | None = None, entry_fix: Mapping[str, str] | None = None) -> dict:
    """The four answers of one model x channel grade. ``graded``:
    grade_channel's result. ``components``: per component, (level, words,
    fix) in buyers' language; ``entries``: the knowledge entries firing,
    (id, grade_cap, title); ``evidence``: per question, the run's numbers;
    ``entry_fix``: the step for an entry on this model, where it has one of its own.
    Each answer: the question, its word, its letter, the reason (the words
    that set the letter), and three sentences: what was found, the evidence
    and the fix."""
    contrib: dict[str, list] = {q: [] for q in QUESTIONS}
    for comp, (level, words, fix) in components.items():
        if comp in COMPONENT_QUESTION and level is not None:
            contrib[COMPONENT_QUESTION[comp]].append((level, words, fix))
    for eid, entry_cap, title in entries:
        if entry_cap is None:
            continue
        if eid not in ENTRY_QUESTION:
            raise InternalError(f"the knowledge entry {eid!r} belongs to no question (grades.ENTRY_QUESTION)")
        q = ENTRY_QUESTION[eid]
        fix = (entry_fix or {}).get(eid) or ENTRY_FIX.get(eid, QUESTION_FIX[q])
        contrib[q].append((entry_cap, title[:1].lower() + title[1:], fix))
    names = set(COMPONENT_QUESTION) | {"kb", "no component assessed"}
    for reason in [*graded["set_by"], *graded["also_limited_by"]]:
        if reason in names:
            continue
        q, level, words, fix = cap_question(reason)
        # A component that isn't assessed may say why in its own words (a
        # planned test, an engine the analyst left out): its cap shows them.
        own = next((components.get(c) for key, c in NOT_ASSESSED_KEY.items()
                    if (reason.startswith(key) if key.endswith(": ") else reason == key)), None)
        if own and own[0] is None and own[1]:
            words, fix = own[1], own[2]
        contrib[q].append((level, words, fix))
    out = {}
    for q in QUESTIONS:
        letter = worst(c[0] for c in contrib[q]) or "A"
        binding = [c for c in contrib[q] if c[0] == letter]
        words = [c[1] for c in binding] or ["nothing found against it"]
        fixes = sorted((c[2] for c in binding), key=lambda f: f not in NO_START) if letter != "A" else [FIX_NONE]
        out[q] = {"question": QUESTION_TEXT[q], "answer": ANSWER_WORDS[q][letter], "letter": letter,
                  "reason": "; ".join(dict.fromkeys(words)), "found": _sentence(words),
                  "evidence": _sentence([evidence.get(q, "")]),
                  "fix": " ".join(dict.fromkeys(f.format(channel=channel) for f in fixes))}
    # A channel whose only test was set aside (excluded from calibration,
    # with a written reason) says so: "None" beside a note on that test's
    # readout reads as a contradiction (0.12.1). The letter is unchanged.
    t = out["test"]
    if set_aside and t["letter"] in ("B", "C"):
        # The words that set the letter stay in the reason, after the set-aside.
        kept = [w for w in t["reason"].split("; ") if w != "no test on record"]
        t.update(answer=SET_ASIDE, reason="; ".join([set_aside, *kept]), found=_sentence([set_aside, *kept]),
                 fix=SET_ASIDE_FIX.format(channel=channel))
    if worst(a["letter"] for a in out.values()) != graded["roi_grade"]:
        raise InternalError(f"{channel}: the lowest answer ({worst(a['letter'] for a in out.values())}) "
                            f"isn't the grade ({graded['roi_grade']})")
    return out


def answer_text(a: Mapping) -> str:
    """An answer with its reason beside it, e.g. "Mixed: ranges overlap 42%"."""
    return f"{a['answer']}: {a['reason']}"


def _sentences(text: str) -> list[str]:
    return re.split(r"(?<=\.) ", text)


def _joined_fixes(fixes: Iterable[str]) -> str:
    """The models' fixes for one answer, each sentence once. While nothing
    lifts one model's D (``NO_START``), nothing lifts the channel's, the lowest
    of its models': that comes first, without the settings another model lacks."""
    said = dict.fromkeys(s for f in fixes for s in _sentences(f))
    no_start = next((f for f in NO_START if all(s in said for s in _sentences(f))), None)
    if no_start:
        starts = {s for f in (*NO_START, FIX_START, FIX_START_PYMC) for s in _sentences(f)}
        said = [no_start, *(s for s in said if s not in starts)]
    return " ".join(said)


def headline_questions(per_model: Mapping[str, Mapping], models: Sequence[str]) -> dict:
    """A channel's four answers over the models in its headline: per
    question the lowest letter, its reasons and fixes from the models at
    that letter, and every model's evidence (named when there are several)."""
    out = {}
    for q in QUESTIONS:
        rows = {m: per_model[m]["questions"][q] for m in models}
        letter = worst(r["letter"] for r in rows.values())
        at = [m for m in models if rows[m]["letter"] == letter]
        same = len({r["evidence"] for r in rows.values()}) == 1
        evidence = next(iter(rows.values()))["evidence"] if same else \
            "; ".join(f"{m}: {r['evidence'].rstrip('.')}" for m, r in rows.items()) + "."
        # Several models often give the same words: say each once.
        parts = list(dict.fromkeys(p for m in at for p in rows[m]["reason"].split("; ")))
        words = {rows[m]["answer"] for m in at}          # e.g. "Set aside" when every such model says it
        word = words.pop() if len(words) == 1 else ANSWER_WORDS[q][letter]
        found = _sentence(p for m in at for p in rows[m]["found"].rstrip(".").split("; ")) \
            if word == SET_ASIDE else _sentence(parts)
        out[q] = {"question": QUESTION_TEXT[q], "answer": word, "letter": letter,
                  "reason": "; ".join(parts), "found": found, "evidence": evidence,
                  "fix": _joined_fixes(rows[m]["fix"] for m in at), "models": at}
    return out


EXCLUSION_CEILING = "B"
EXCLUSION_WORDS = "an engine was left out, so the grade stays at most B"
EXCLUSION_FIX = "Bring the engine back once its reason no longer holds, or run a test."


def exclusion_ceiling(h: dict) -> dict:
    """A headline with an engine left out can't rise above B
    (grades_framework.md): its grades are capped there and the agreement
    answer says why, so the weakest answer is still the grade."""
    if worst([h["roi_grade"], EXCLUSION_CEILING]) == h["roi_grade"]:
        return h
    h["roi_grade"] = EXCLUSION_CEILING
    h["curve_grade"] = cap(h["curve_grade"], EXCLUSION_CEILING)
    h.pop("stability", None)              # resampled grades are those before the ceiling
    a = h["questions"]["agreement"]
    a["letter"] = worst([a["letter"], EXCLUSION_CEILING])
    a["answer"] = ANSWER_WORDS["agreement"][a["letter"]]
    a["reason"] = f"{a['reason']}; {EXCLUSION_WORDS}"
    a["found"] = _sentence([a["found"].rstrip("."), EXCLUSION_WORDS])
    # With one engine left, a test doesn't stand in for the one left out.
    back = "Bring it back once the reason no longer holds." if a["fix"].startswith(SECOND_ENGINE) else EXCLUSION_FIX
    a["fix"] = " ".join(dict.fromkeys(f for f in (a["fix"], back) if f != FIX_NONE))
    h["exclusion_ceiling"] = EXCLUSION_CEILING   # set_by describes the grade before it
    return h


def weakest_fixes(questions: Mapping[str, Mapping]) -> list[str]:
    """Every weakest answer's fix, in question order, each once: what it
    takes to raise the grade, and the one source of next_step and
    raise_grade. Empty when every answer is A. Fixing blocked data comes
    first: no test or refit lifts a grade the data check blocks. A second
    engine comes next: no other step lifts a grade that rests on one. That no
    step lifts it yet (``NO_START``) comes before any other, and isn't said of
    blocked data: the check on starting assumptions runs again once they're fixed."""
    low = worst(a["letter"] for a in questions.values())
    if low == "A":
        return []
    fixes = list(dict.fromkeys(a["fix"] for a in questions.values()
                               if a["letter"] == low and a["fix"] and a["fix"] != FIX_NONE))
    no_start = next((n for n in NO_START for f in fixes if f.startswith(n)), None)
    if no_start:                          # an answer starts with it, and may ask for more
        blocked = any(FIX_DATA in f for f in fixes)
        fixes = [*([] if blocked else [no_start]), *(f.removeprefix(no_start).strip() for f in fixes)]
    return sorted(dict.fromkeys(f for f in fixes if f),
                  key=lambda f: (FIX_DATA not in f, f not in NO_START, not f.startswith(SECOND_ENGINE)))


def next_step(questions: Mapping[str, Mapping]) -> str:
    """The step to start with: the first of weakest_fixes ("None needed."
    when every answer is A)."""
    return next(iter(weakest_fixes(questions)), FIX_NONE)


def raise_grade(questions: Mapping[str, Mapping]) -> dict:
    """What would raise a channel's headline grade: ``action`` is the step
    to start with (always next_step, None when nothing is needed) and
    ``also_needed`` the other weakest answers' fixes, in order."""
    fixes = weakest_fixes(questions)
    return {"action": fixes[0] if fixes else None, "also_needed": fixes[1:]}


# What kind of step a fix sentence is, for the report's plan (which channel
# to test next, which need spend variation or off-peak flights), so the
# report reads kinds, never its own copy of the words. The lowercase phrases
# are grades.json files written before 0.12.1 (round 2's raise_grade).
ROUTE_TEST, ROUTE_VARIATION, ROUTE_FLIGHTS = "test", "variation", "flights"
FIX_RERUN_CLEAN = "Rerun the test with a clean design to confirm it."
FIX_RERUN_PRECISE = "Rerun the test for longer, in more regions or with a bigger spend change."
# The test is precise and the model isn't: a model step, so it has no route.
FIX_CALIBRATE = "Calibrate the model on this test."
FIX_ROUTES = {FIX_TEST: ROUTE_TEST, FIX_SETTLE: ROUTE_TEST, SET_ASIDE_FIX: ROUTE_TEST, FIX_PRIOR: ROUTE_TEST,
              QUESTION_FIX["test"]: ROUTE_TEST, FIX_RERUN_CLEAN: ROUTE_TEST, FIX_RERUN_PRECISE: ROUTE_TEST,
              FIX_VARIATION: ROUTE_VARIATION, FIX_VARIATION_ONE_SERIES: ROUTE_VARIATION,
              ENTRY_FIX[FLIGHTED]: ROUTE_FLIGHTS,
              "run a test": ROUTE_TEST, "more spend variation, or run a test": ROUTE_VARIATION,
              "run flights in off-peak weeks, or run a test": ROUTE_FLIGHTS}
# Fixes with no route, chosen: a step that a test can stand in for ("…, or
# run a test") isn't a test the plan must schedule, and a model or data
# step isn't a test at all. A test holds every fix grading can write to one
# of the two lists.
FIXES_WITHOUT_ROUTE = frozenset({
    FIX_NONE, FIX_PROXY, FIX_DATA, FIX_SECOND_MODEL, EXCLUSION_FIX, QUESTION_FIX["checks"], FIX_CALIBRATE,
    FIX_START, *_sentences(FIX_START_PYMC),
    "Recalibrate on the test, or refit, before using this figure.",
    "Grade it beside the fit made before calibration.", "Fit the uncalibrated model again with this channel.",
    "Fit a Bayesian engine for ranges.",
    "Fix or refit the model before using it.", "Rerun the model's health checks.",
    "Fix or refit the model before comparing it.", "Fit the models on the same data file.",
    "Check the model's convergence before relying on it.", "Review the model's baseline and controls, then refit.",
    "Refit with the last weeks held out (a backtest).", "Refit with longer sampling.",
    "Refit with more tuning, or a tighter prior on the channels that swap.",
    "Refit with more tuning before using this model.", "Refit the model with version 0.12.3 or later.",
    "Re-export the model with its prior draws, so the narrowing can be measured.",
    "Bring it back once the reason no longer holds.", "Analyse the test when it ends.",
    *(s for f in NO_START for s in _sentences(f)),
})


# A test step for a channel that already has a test on record which can't
# count (set aside, or one whose design stops it counting): the plan says
# "a new test", not "the test" (approved 2026-12-22).
ROUTE_RETEST = "retest"
FIX_RETEST = frozenset({QUESTION_FIX["test"], SET_ASIDE_FIX})


def fix_routes(fixes: Iterable[str | None], channel: str) -> set[str]:
    """The kinds of step among ``fixes`` (a raise_grade's action and
    also_needed), read sentence by sentence; ROUTE_RETEST beside
    ROUTE_TEST when the test step is for a channel whose test can't count.
    None while no step raises the grade (``NO_STEP``)."""
    known = {k.format(channel=channel): v for k, v in FIX_ROUTES.items()}
    retest = {k.format(channel=channel) for k in FIX_RETEST}
    sentences = [s for f in fixes if f for s in _sentences(f)]
    if NO_STEP in sentences:
        return set()
    return ({known[s] for s in sentences if s in known}
            | ({ROUTE_RETEST} if any(s in retest for s in sentences) else set()))


def _steps(raise_grade: Mapping | None) -> list[str]:
    r = raise_grade or {}
    return [s for f in [r.get("action"), *(r.get("also_needed") or [])] if f for s in _sentences(f)]


def no_step(raise_grade: Mapping | None) -> bool:
    """Whether no step raises the channel's grade yet (``NO_STEP``)."""
    return NO_STEP in _steps(raise_grade)


def test_raises(raise_grade: Mapping | None, channel: str) -> bool:
    """Whether a test is one of the steps that raise the channel's grade: a
    test, or a fix a test can stand in for ("…, or run a test"). Not while
    the data blocks it, it needs a second engine, or no step raises it: no
    test lifts that grade."""
    steps = _steps(raise_grade)
    if FIX_DATA in steps or no_step(raise_grade) or any(s.startswith(SECOND_ENGINE) for s in steps):
        return False
    return any(ROUTE_TEST in fix_routes([s], channel) or s.rstrip(".").endswith("or run a test") for s in steps)


def needs_second_engine(headline: Mapping) -> bool:
    """Whether the channel's grade rests on one engine (one model, or several
    fits of one). Read from the agreement answer as well as the steps: a
    channel at D lists only its D answers' steps, and still has one engine.
    The caps are read too: a file from before the four questions (0.12.0)
    says it only there."""
    agreement = (headline.get("questions") or {}).get("agreement") or {}
    if any(s.startswith(SECOND_ENGINE)
           for s in _steps({"action": agreement.get("fix")}) + _steps(headline.get("raise_grade"))):
        return True
    alone = {"agreement not assessed: " + why for why in (ONE_ENGINE, SAME_ENGINE)}
    return any(reason in alone for key in ("set_by", "also_limited_by")
               for reasons in (headline.get(key) or {}).values() for reason in reasons)


def current_step(text: str) -> str:
    """0.12.1's files still offer a test beside the second engine."""
    return text.replace(SECOND_ENGINE + ", or run a test.", FIX_SECOND_MODEL)


def for_client(text: str) -> str:
    """A step as the dashboard words it: no settings' names (issue 175), and
    said once when hb and PyMC-Marketing each need their own."""
    for settings in (FIX_START_PYMC, FIX_START):
        text = text.replace(settings, START_FOR_CLIENT)
    before, step, after = text.partition(START_FOR_CLIENT)
    return before + step + after.replace(" " + START_FOR_CLIENT, "")


def only_a_test_raises(raise_grade: Mapping | None, channel: str) -> bool:
    """Whether every step is a test, so "a test is the only way" is true."""
    steps = _steps(raise_grade)
    return bool(steps) and all(ROUTE_TEST in fix_routes([s], channel) for s in steps)


test_raises.__test__ = False          # not a test, whatever pytest makes of the name


# --- Buying actions per grade ---------------------------------------------

BUYING_LIMITS_FILE = "buying_limits.json"
DEFAULT_BUYING_LIMITS = {"A": 30, "B": 15, "C": 5, "D": 0}   # % of current spend per quarter
BUYING_UNIT = "percent of the channel's current spend, per quarter"
BUYING_ACTIONS = {"A": "Act on the curves.", "B": "Act, in steps.",
                  "C": "Hold spend; run the fix before moving it.",
                  "D": "Don't use this model's figure for budget; fix the model or data first."}
BUYING_NO_STEP = "Don't use this model's figure for budget."       # a D that nothing lifts yet


def buying_limits(raw: object | None) -> dict:
    """The per-grade limits: ``raw`` (the parsed ``buying_limits.json``
    beside models.json, which grading reads) or, when None, the defaults.
    It must give A to D, each 0-100, never higher for a lower grade."""
    from .errors import UserValueError
    if raw is None:
        return {"limits": dict(DEFAULT_BUYING_LIMITS), "unit": BUYING_UNIT, "from": "default"}
    fix = 'write it as {"A": 30, "B": 15, "C": 5, "D": 0}, or delete it to use those defaults.'
    try:
        flags = [g for g in GRADES if isinstance(raw[g], bool)]    # type: ignore[index]
        limits = {g: float(raw[g]) for g in GRADES}          # type: ignore[index]
    except (ValueError, KeyError, TypeError) as e:
        raise UserValueError(
            what=f"{BUYING_LIMITS_FILE} can't be read as buying limits ({e.__class__.__name__}: {e}).",
            why="it must give a limit for each grade A, B, C and D, as a percent of current spend per quarter.",
            next_step=fix)
    if flags:
        raise UserValueError(
            what=f"{BUYING_LIMITS_FILE} gives true or false for {', '.join(flags)}.",
            why="each limit is a number: a percent of the channel's current spend per quarter.",
            next_step=fix)
    if any(not 0 <= v <= 100 for v in limits.values()) or \
            any(limits[a] < limits[b] for a, b in zip(GRADES, GRADES[1:])):
        raise UserValueError(
            what=f"{BUYING_LIMITS_FILE} gives {limits}.",
            why="each limit is a percent from 0 to 100, and a lower grade can't allow a larger move.",
            next_step="use limits from 0 to 100 that never rise from A to D, e.g. 30, 15, 5, 0.")
    limits = {g: (int(v) if v == int(v) else v) for g, v in limits.items()}
    return {"limits": limits, "unit": BUYING_UNIT, "from": BUYING_LIMITS_FILE}


def buying(grade: str | None, limits: Mapping, raise_grade: Mapping | None = None) -> dict | None:
    """The action and limit for a headline grade, stating the limit used.
    ``raise_grade``: the channel's, so that a grade no step raises yet isn't
    told to fix something first."""
    if grade is None:
        return None
    lim = limits["limits"][grade]
    action = BUYING_NO_STEP if no_step(raise_grade) else BUYING_ACTIONS[grade]
    return {"action": action, "limit_pct": lim,
            "text": f"{action} Up to {lim}% of the channel's current spend per quarter "
                    f"({'default' if limits['from'] == 'default' else limits['from']})."}


# --- The summary (one text for grades_summary.md and the grades tool) ----

def _grade_text(h: Mapping, key: str) -> str:
    g = h.get(key)
    if g is None:
        return h.get("note") or "not graded"
    lab = (h.get("stability") or {}).get(key, {}).get("label")
    return lab or g


def action_text(r: Mapping) -> str:
    """The step to start with, then the others it takes (raise_grade)."""
    if not r.get("action"):
        return FIX_NONE
    also = r.get("also_needed") or []
    steps = [current_step(s) for s in _steps(r)]
    variation = (FIX_VARIATION, FIX_VARIATION_ONE_SERIES)
    if FIX_SECOND_MODEL in steps and any(s in steps for s in variation) and FIX_DATA not in steps:
        rest = [s for s in steps if s not in (FIX_SECOND_MODEL, *variation)]
        return SECOND_THEN_SPEND + (f" Also needed: {' '.join(rest)}" if rest else "")
    return current_step(r["action"] + (f" Also needed: {' '.join(also)}" if also else ""))


# One term per surface (grade tool, report, dashboard): the cap that decides
# a grade is what it is "set by"; the looser caps that also apply follow it.
SET_BY_LABEL = "set by"
ALSO_LABEL = "also limited by"
# Component names in words, for the report and the dashboard.
REASON_WORDS = {"kb": "prior knowledge", "identifiability": "identifiability", "agreement": "model agreement",
                "experiment": "a test result", "convergence": "convergence"}

# The report's names for identifiability set by its prior part (v0.12 audit).
IDENT_PRIOR_NOT_ASSESSED = "identifiability: prior part not assessed"
IDENT_PRIOR = "identifiability: prior part"


def identifiability_reason(component: Mapping | None) -> str:
    """Which part set an identifiability level: "identifiability" when the
    data part did (or nothing says otherwise), else one of the prior-part
    reasons. Only the report's wording reads this."""
    c = component or {}
    v = c.get("value") or {}
    data_lv, level = v.get("data_part"), c.get("level")
    if data_lv is None or level is None or data_lv == level or worst([data_lv, level]) == data_lv:
        return "identifiability"
    return IDENT_PRIOR if (v.get("prior_part") or {}).get("level") else IDENT_PRIOR_NOT_ASSESSED


# The client report's wording (approved 2026-12-14). Only the report uses it:
# grades.json, the MCP results and the dashboard keep the analyst terms above.
# One sentence per reason, keyed by the reason grades.json gives: the
# catalogue's ``reason.<key>`` (locales/en.json, in the report's language).
CLIENT_KEYS = {
    "identifiability": "identifiability",
    "agreement": "agreement",
    "kb": "kb",
    "experiment": "experiment",
    "convergence": "convergence",
    "a validated experiment contradicts the model": "contradicted",
    "a shared blind spot": "blind_spot",
    "no experiment backing": "no_test",
    "agreement not assessed: " + ONE_ENGINE: "one_model",
    "agreement not assessed: " + SAME_ENGINE: "same_engine",       # 0.12.2, drafted for approval
    "agreement not assessed: the model failed health": "failed_not_compared",
    "the predictive check failed": "prediction_failed",
    "predictive check not assessed: the export has no holdout": "no_holdout",
    "predictive check not assessed: the export has no holdout predictive interval": "no_forecast",
    "Robyn": "robyn",
    "the model failed health": "failed",
    # v0.12 sweep, drafted for approval.
    HEALTH_UNKNOWN: "unknown",
    "agreement not assessed: " + HEALTH_UNKNOWN: "unknown_not_compared",
    "no component assessed": "nothing_assessed",
    # v0.12 audit (item 37), drafted for approval: identifiability set by
    # its prior part, not the spend. The report picks these from the
    # component; grades.json keeps the reason "identifiability".
    IDENT_PRIOR_NOT_ASSESSED: "prior_not_assessed",
    IDENT_PRIOR: "prior",
}
# Reasons whose text after the colon varies, worded by their start.
CLIENT_KEYS_BY_PREFIX = {
    "convergence not assessed: ": "convergence_unknown",
    # The rest of "agreement not assessed: ..." names a model fitted on a
    # preprocessed, derived or different file (grading's left_out reasons).
    "agreement not assessed: ": "other_data",
    # v0.12: the rest names why the check couldn't run (drafted for approval).
    PRIOR_CHECK_NOT_ASSESSED + ": " + PAIR_LACKS_CHANNEL: "calibration_no_channel",
    PRIOR_CHECK_NOT_ASSESSED + ": ": "calibration_unchecked",
    # v0.12 messy-data fix (approved 2026-12-15).
    DATA_BLOCKED + ": ": "data_blocked",
}


def __getattr__(name: str):
    """The client wording in the active language, read like the constants
    it was: ``CLIENT_WORDS`` and the two labels before the reasons."""
    if name == "CLIENT_WORDS":
        return {reason: t(f"reason.{key}") for reason, key in CLIENT_KEYS.items()}
    if name == "CLIENT_SET_BY_LABEL":
        return t("reason.set_by_label")
    if name == "CLIENT_ALSO_LABEL":
        return t("reason.also_label")
    raise AttributeError(name)  # internal: Python's own "no such name"


def client_words(reason: str) -> str:
    """The client sentence for a grade reason. A reason with no client
    wording stops the report rather than reach a slide in analyst words."""
    if reason in CLIENT_KEYS:
        return t(f"reason.{CLIENT_KEYS[reason]}")
    for prefix, key in CLIENT_KEYS_BY_PREFIX.items():
        if reason.startswith(prefix):
            return t(f"reason.{key}")
    from .errors import InternalError
    raise InternalError(f"the grade reason {reason!r} has no client wording (grades.CLIENT_WORDS)")


def also_limited_by(h: Mapping) -> list[str]:
    """A headline's secondary reasons: caps that apply to the models setting
    it but don't decide its grade (none in grade files before v0.12)."""
    main = {s for v in (h.get("set_by") or {}).values() for s in v}
    return sorted({s for v in (h.get("also_limited_by") or {}).values() for s in v} - main)


def set_by_text(h: Mapping) -> str:
    """The main reasons, then any secondary ones as "also limited by"."""
    text = "; ".join(sorted({s for v in (h.get("set_by") or {}).values() for s in v}))
    also = also_limited_by(h)
    if also:
        text += f" ({ALSO_LABEL}: {'; '.join(also)})"
    return text


def _cell(text: str) -> str:
    return str(text).replace("|", "\\|")


def questions_markdown(g: Mapping) -> list[str]:
    """The four answers per channel, each with its reason, what was found,
    the evidence and the fix; then the grade, the next step and the buying
    limit. Empty for a grades.json written before the four questions."""
    head = {c: h for c, h in (g.get("headline") or {}).items() if h.get("questions")}
    if not head:
        return []
    lim = g.get("buying_limits") or {}
    lines = ["## Four questions per channel", "",
             "Each channel's grade is its weakest answer: A Confident, B Likely, C Unclear, D Unreliable. "
             f"Buying limits are a {lim.get('unit', BUYING_UNIT)} "
             f"({'defaults' if lim.get('from', 'default') == 'default' else lim.get('from')}).", ""]
    for ch, h in head.items():
        lines += [f"### {ch}", "", "| Question | Answer | What we found | Evidence | Fix |", "|---|---|---|---|---|"]
        for a in h["questions"].values():
            lines.append(f"| {_cell(a['question'])} | {_cell(answer_text(a))} | {_cell(a['found'])} | "
                         f"{_cell(a['evidence'])} | {_cell(a['fix'])} |")
        lines += ["", f"**Grade: {h['roi_grade']}, {h['grade_words']}.** Next step: {h['next_step']} "
                      f"{h['buying']['text']}"]
        if h.get("excluded"):
            orig = h.get("original") or {}
            lines.append("Left out by the analyst: " + "; ".join(f"{m} ({why})" for m, why in h["excluded"].items())
                         + f". With every engine the grade is {orig.get('roi_grade') or 'not graded'}.")
        lines.append("")
    return lines


GRADED_AT = "%Y-%m-%dT%H:%M:%SZ"          # grades.json's graded_at, in UTC


def graded_at_text(g: Mapping) -> str:
    """When grading ran, or "" for a grades.json that doesn't say (written
    before 0.12.2): no date is made up."""
    try:
        return f"Graded {datetime.strptime(g.get('graded_at'), GRADED_AT):%Y-%m-%d %H:%M:%S} UTC."
    except (TypeError, ValueError):
        return ""


_ENGINE_WORDS = (("pymc-marketing", "pymc"), ("meridian", "meridian"), ("robyn", "robyn"), ("hb", "hb"))


def engine_family(engine: str | None) -> str:
    """The engine behind an export's ``engine`` text, without its version:
    two fits of one engine are one voice in the agreement check. hb's text
    names PyMC, the library it runs on, so PyMC-Marketing is matched by its
    whole name. Exports that record no engine count as one engine, "unknown"
    (every exporter records it)."""
    text = (engine or "").strip().lower()
    for word, family in _ENGINE_WORDS:
        if re.search(rf"\b{re.escape(word)}\b", text):
            return family
    return re.sub(r"[\s(v]*\d[\w.()+\s-]*$", "", text) or "unknown"


def _agreement_checked(models: Mapping, healthy: Sequence[str], ch: str) -> bool:
    """Whether some healthy model's agreement on ``ch`` got a level. True
    when the grades don't record it, so nothing is claimed about them."""
    found = [((models[m].get("channels") or {}).get(ch) or {}).get("components", {}).get("agreement")
             for m in healthy]
    found = [a for a in found if a is not None]
    return not found or any(a.get("level") is not None for a in found)


def one_engine_agreed(g: Mapping) -> bool:
    """Whether grades from before 0.12.2 gave fits of one engine a level for
    agreeing with each other: those grades can be too high."""
    models = g.get("models") or {}
    healthy = [m for m in g.get("healthy_models") or [] if m in models]
    if len(healthy) < 2 or len({engine_family(models[m].get("engine")) for m in healthy}) != 1:
        return False
    return any(((c or {}).get("components") or {}).get("agreement", {}).get("level") is not None
               for m in healthy for c in (models[m].get("channels") or {}).values())


def one_engine_note(g: Mapping | None, name=str) -> str | None:
    """The line shown wherever these grades are, when agreement between
    engines wasn't checked (in the active language), else None: for every
    channel (one engine, or models that can't be compared), or for some
    (an analyst left the other engine out, or its export lacks the
    channel). ``name``: a channel's name on the page. None too without a
    healthy model: no grade is shown then."""
    return unchecked_label(unchecked(g), list((g or {}).get("headline") or {}), name)


def unchecked(g: Mapping | None) -> dict:
    """What `unchecked_label` needs from a grades.json: ``everywhere``, the
    label's key when one engine stands behind every grade, else the
    ``channels`` whose agreement wasn't checked."""
    models = (g or {}).get("models") or {}
    healthy = [m for m in (g or {}).get("healthy_models") or [] if m in models]
    if not healthy:
        return {"everywhere": None, "channels": []}
    if len({engine_family(models[m].get("engine")) for m in healthy}) == 1:
        return {"everywhere": "grade.one_model" if len(healthy) == 1 else "grade.one_engine", "channels": []}
    return {"everywhere": None,
            "channels": [ch for ch in g.get("headline") or {} if not _agreement_checked(models, healthy, ch)]}


def unchecked_label(found: Mapping, channels: Sequence[str], name=str) -> str | None:
    """The label for the ``channels`` whose grades are shown, from
    ``unchecked``: a channel that isn't shown is never named."""
    if found["everywhere"]:
        return t(found["everywhere"])
    alone = [ch for ch in channels if ch in found["channels"]]
    if not alone:
        return None
    if len(alone) == len(channels):
        return t("grade.not_compared")
    if len(alone) == 1:
        return t("grade.unchecked_channel", channel=name(alone[0]))
    return t("grade.unchecked_channels", n=len(alone))


def summary_markdown(g: Mapping) -> str:
    """The plain-language summary of a grades.json, built only from its
    data: grades_summary.md is this text, and the grades tool returns it."""
    head = g.get("headline") or {}
    when = graded_at_text(g)
    lines = [f"# Evidence grades: {g.get('dataset', '')}", "", *([when, ""] if when else []),
             f"Rules: {g.get('rules', '')}. Grades never read the truth.", ""]
    with i18n.use(i18n.DEFAULT):             # the rest of this file is English
        alone = one_engine_note(g)
    if alone:
        lines += [f"**{alone}.** A grade can't go above {GRADE_WORDS[agreement_cap()]} until two engines "
                  "that pass their health checks are fitted on the same data and compared.", ""]
    if g.get("weeks_note"):                  # what the agreement between the models doesn't show
        lines += [g["weeks_note"], ""]
    if g.get("data_blocked"):
        lines += ["## The data check blocks", "",
                  "Every grade is capped at D until these are fixed and the models refitted:", ""]
        lines += [f"- {b['finding']}" for b in g["data_blocked"]] + [""]
    lines += ["## Headline per channel", "",
             "The lowest grade over the models that pass health "
             f"({', '.join(g.get('healthy_models') or []) or 'none'}).", "",
             f"| Channel | ROI grade | Curve grade | {SET_BY_LABEL.capitalize()} | What would raise it |",
             "|---|---|---|---|---|"]
    for ch, h in head.items():
        lines.append(f"| {ch} | {_grade_text(h, 'roi_grade')} | {_grade_text(h, 'curve_grade')} | "
                     f"{set_by_text(h) or '-'} | {action_text(h.get('raise_grade') or {})} |")
    lines += ["", "\"borderline X/Y\": the grade is X but holds in fewer than "
              f"{STABLE_SHARE:.0%} of {BOOTSTRAP_RESAMPLES:,} bootstrap resamples of the "
              "contraction; Y is the most frequent alternative.", ""]
    lines += questions_markdown(g)
    lines += ["## Where to start", "", "Channels by share of media spend, largest first.", ""]
    for i, r in enumerate(g.get("raise_ranking") or [], 1):
        lines.append(f"{i}. **{r['channel']}** ({r['spend_share']:.0%} of spend, grade "
                     f"{r['roi_grade'] or 'not graded'}): {action_text(r)}")
    left = [m for m in (g.get("models") or {}) if m not in (g.get("healthy_models") or [])]
    if left:
        lines += ["", "## Models left out of the headline (failed health)", ""]
        for m in left:
            h = g["models"][m].get("health") or {}
            lines.append(f"- **{m}**: {h.get('summary') or h.get('status')}")
    na = g.get("not_assessed") or {}
    if na:
        lines += ["", "## Not assessed", ""]
        for k, v in na.items():
            if not v:                    # nothing left out ([], {}, None, "")
                continue
            lines.append(f"- {k.replace('_', ' ')}: {', '.join(v) if isinstance(v, list) else v}")
    return "\n".join(lines) + "\n"
