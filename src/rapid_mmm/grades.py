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
from typing import Iterable, Mapping, Sequence

from .errors import InternalError

GRADES = ("A", "B", "C", "D")
NOT_ASSESSED = None

# Approved 2026-12-10 (R33).
CONTRACTION_LEVELS = ((0.5, "A"), (0.2, "B"), (0.05, "C"))  # else D
SENSITIVITY_SHARE = 0.25          # posterior median move / its 90% width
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

def contradiction(estimate: float, se: float, predicted: Sequence[float], *,
                  draws: int = CONTRADICTION_DRAWS, seed: int = CONTRADICTION_SEED,
                  level: float = CONTRADICTION_LEVEL) -> dict:
    """Measured-lift draws Normal(estimate, se) minus the model's
    predicted-lift draws for the same test, paired in turn. A contradiction
    only when the difference's 90% interval excludes 0 (decision 14)."""
    if not predicted:
        raise InternalError("needs the model's predicted draws")
    rng = random.Random(seed)
    diff = [rng.gauss(estimate, se) - predicted[i % len(predicted)] for i in range(draws)]
    a = (1 - level) / 2
    lo, hi = _quantile(diff, a), _quantile(diff, 1 - a)
    return {"interval": [lo, hi], "contradicts": lo > 0 or hi < 0,
            "draws": draws, "seed": seed}


def experiment_level(*, validated: bool, contradicts: bool) -> str | None:
    """A: validated and consistent. D: validated and contradicted (also a
    cap). B: flagged for review and consistent. Not assessed: flagged and
    outside (a flagged readout can't contradict the model)."""
    if validated:
        return "D" if contradicts else "A"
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
        (components.get("agreement") is None, NOT_ASSESSED_CAP["agreement"],
         "agreement not assessed: " + why.get("agreement", "one healthy engine")),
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


# --- What would raise this grade (round 2, R6) ---------------------------

# Every mapped action is "X, or run a test" (or a test alone), so a test
# lifts every mapped cap: that is how a channel's actions merge into one.
ACTION_TEST = "run a test"
ACTION_PROXY = f"add a demand proxy, or {ACTION_TEST}"
ACTION_VARIATION = f"more spend variation, or {ACTION_TEST}"
ACTION_FLIGHTS = f"run flights in off-peak weeks, or {ACTION_TEST}"
# v0.12: the one action that isn't "or run a test". No test can lift a
# grade the data check blocks: the data must be fixed first.
ACTION_FIX_DATA = "fix the data and refit the models"
FLIGHTED = "flighted-channels-run-in-high-weeks"


def merge_actions(actions: Iterable[str | None]) -> str | None:
    """One action for a channel: the mapped action when every binding cap
    maps to the same one, otherwise a test, the one action that lifts them
    all. None when nothing is mapped. Blocked data comes first: while the
    data check blocks, fixing the data is the action, never a test."""
    distinct = list(dict.fromkeys(a for a in actions if a))
    if not distinct:
        return None
    if ACTION_FIX_DATA in distinct:
        return ACTION_FIX_DATA
    return distinct[0] if len(distinct) == 1 else ACTION_TEST


def binding_actions(unit: Mapping) -> list[dict]:
    """Each binding reason of one model x channel grade (its ``set_by``)
    and the action that would lift it (R6), or None where no action is
    mapped. ``unit`` is a model's channel entry in grades.json."""
    comps = unit.get("components") or {}
    out = []
    for why in unit.get("set_by") or []:
        action, reason = None, why
        if why.startswith(DATA_BLOCKED + ": "):
            action, reason = ACTION_FIX_DATA, DATA_BLOCKED
        elif why == "no experiment backing":
            action = ACTION_TEST
        elif why == "a shared blind spot":
            action = ACTION_PROXY
        elif why == "identifiability":
            ident = comps.get("identifiability") or {}
            prior = ((ident.get("value") or {}).get("prior_part") or {}).get("level")
            if prior is not None and prior == ident.get("level"):
                action, reason = ACTION_VARIATION, "low contraction"
            else:
                reason = "identifiability's data part"
        elif why == "agreement" and (comps.get("agreement") or {}).get("level") in ("C", "D"):
            action, reason = ACTION_TEST, "disagreement"
        elif why == "kb":
            kb = comps.get("kb") or {}
            binding = [e["id"] for e in (kb.get("value") or {}).get("entries") or []
                       if e.get("grade_cap") == kb.get("level")]
            if FLIGHTED in binding:      # mapped 2026-12-10, after round 2
                action, reason = ACTION_FLIGHTS, "flights in high-sales weeks"
        out.append({"reason": reason, "action": action})
    return out


def raise_grade(headline_entry: Mapping, per_model: Mapping[str, Mapping]) -> dict:
    """The binding reasons of a channel's headline (the models that set it),
    each with its mapped action, the one merged ``action`` (merge_actions),
    and the binding reasons no action is mapped to (``unmapped``)."""
    binding = []
    for m in (headline_entry.get("set_by") or {}):
        for b in binding_actions(per_model[m]):
            binding.append({"model": m, **b})
    unmapped = list(dict.fromkeys(b["reason"] for b in binding if not b["action"]))
    return {"action": merge_actions(b["action"] for b in binding), "unmapped": unmapped,
            "binding": binding}


def raise_ranking(raise_by_channel: Mapping[str, Mapping], spend_share: Mapping[str, float],
                  grades_by_channel: Mapping[str, str | None]) -> list[dict]:
    """Channels by spend share, largest first, with their grade and action."""
    rows = [{"channel": c, "spend_share": round(spend_share.get(c, 0.0), 4),
             "roi_grade": grades_by_channel.get(c), "action": r["action"],
             "unmapped": r["unmapped"]}
            for c, r in raise_by_channel.items()]
    return sorted(rows, key=lambda r: (-r["spend_share"], r["channel"]))


# --- The summary (one text for grades_summary.md and the grades tool) ----

def _grade_text(h: Mapping, key: str) -> str:
    g = h.get(key)
    if g is None:
        return h.get("note") or "not graded"
    lab = (h.get("stability") or {}).get(key, {}).get("label")
    return lab or g


def _action_text(r: Mapping) -> str:
    """A channel's one action, then any binding reason without one."""
    text = r.get("action") or "no mapped action"
    if r.get("action") and r.get("unmapped"):
        text += f"; not mapped: {', '.join(r['unmapped'])}"
    return text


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
CLIENT_SET_BY_LABEL = "What limits this grade"
CLIENT_ALSO_LABEL = "Also holding it back"
# One sentence per reason, keyed by the reason grades.json gives.
CLIENT_WORDS = {
    "identifiability": ("This channel's spend didn't change enough on its own, or moved too closely "
                        "with other channels, for the models to separate its effect."),
    "agreement": "The models disagree on how large its effect is.",
    "kb": "Known patterns for this kind of channel suggest part of its credit may belong to other media.",
    "experiment": "What the tests show so far limits how far the models can be trusted here.",
    "convergence": "The model's estimate for this channel hasn't fully settled.",
    "a validated experiment contradicts the model": ("A validated test contradicts the model, so the test "
                                                     "result takes precedence."),
    "a shared blind spot": ("All the models rely on the same assumption here, so their agreement doesn't "
                            "confirm the result."),
    "no experiment backing": "No test has confirmed it yet.",
    "agreement not assessed: one healthy engine": ("Only one model passed its health checks, so there was "
                                                   "nothing to compare it with."),
    "agreement not assessed: the model failed health": ("This model failed its health checks, so it wasn't "
                                                        "compared with the others."),
    "the predictive check failed": "It didn't predict weeks the model hadn't seen well.",
    "predictive check not assessed: the export has no holdout": (
        "It hasn't been tested on weeks the model didn't see, because it was fitted on every available week."),
    "predictive check not assessed: the export has no holdout predictive interval": (
        "It hasn't been tested on weeks the model didn't see, because its results don't include a "
        "forecast for those weeks."),
    "Robyn": ("Robyn reports a spread across candidate models rather than a probability range, so its "
              "figures stay directional."),
    "the model failed health": "The model failed its health checks.",
    # v0.12 sweep, drafted for approval.
    HEALTH_UNKNOWN: ("This model's health checks couldn't be run, so its results are left out "
                     "of this report's figures."),
    "agreement not assessed: " + HEALTH_UNKNOWN: ("This model's health checks couldn't be run, so it "
                                                  "wasn't compared with the others."),
    "no component assessed": "None of the evidence checks could be run for this channel.",
    # v0.12 audit (item 37), drafted for approval: identifiability set by
    # its prior part, not the spend. The report picks these from the
    # component; grades.json keeps the reason "identifiability".
    IDENT_PRIOR_NOT_ASSESSED: ("We couldn't check how much of this estimate comes from the data rather "
                               "than from the model's starting assumptions."),
    IDENT_PRIOR: "The data moved this estimate only a little from the model's starting assumptions.",
}
# Reasons whose text after the colon varies, worded by their start.
CLIENT_WORDS_BY_PREFIX = {
    "convergence not assessed: ": ("The model's fitting checks weren't available, so we can't confirm its "
                                   "estimate settled."),
    # The rest of "agreement not assessed: ..." names a model fitted on a
    # preprocessed, derived or different file (grading's left_out reasons).
    "agreement not assessed: ": ("This model was fitted on a differently prepared version of the data, so "
                                 "it wasn't compared with the others."),
    # v0.12: the rest names why the check couldn't run (drafted for approval).
    PRIOR_CHECK_NOT_ASSESSED + ": ": ("This model was calibrated with a test result, but the version "
                                      "fitted without it wasn't available, so we couldn't check "
                                      "whether the test changed the estimate."),
    # v0.12 messy-data fix (approved 2026-12-15).
    DATA_BLOCKED + ": ": ("The data failed a basic check (such as repeated or missing weeks, or too short "
                          "a history), so no result can be relied on until the data are fixed and the "
                          "models refitted."),
}


def client_words(reason: str) -> str:
    """The client sentence for a grade reason. A reason with no client
    wording stops the report rather than reach a slide in analyst words."""
    if reason in CLIENT_WORDS:
        return CLIENT_WORDS[reason]
    for prefix, words in CLIENT_WORDS_BY_PREFIX.items():
        if reason.startswith(prefix):
            return words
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


def summary_markdown(g: Mapping) -> str:
    """The plain-language summary of a grades.json, built only from its
    data: grades_summary.md is this text, and the grades tool returns it."""
    head = g.get("headline") or {}
    lines = [f"# Evidence grades: {g.get('dataset', '')}", "",
             f"Rules: {g.get('rules', '')}. Grades never read the truth.", ""]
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
                     f"{set_by_text(h) or '-'} | {_action_text(h.get('raise_grade') or {})} |")
    lines += ["", "\"borderline X/Y\": the grade is X but holds in fewer than "
              f"{STABLE_SHARE:.0%} of {BOOTSTRAP_RESAMPLES:,} bootstrap resamples of the "
              "contraction; Y is the most frequent alternative.", "",
              "## Where to start", "", "Channels by share of media spend, largest first.", ""]
    for i, r in enumerate(g.get("raise_ranking") or [], 1):
        lines.append(f"{i}. **{r['channel']}** ({r['spend_share']:.0%} of spend, grade "
                     f"{r['roi_grade'] or 'not graded'}): {_action_text(r)}")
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
