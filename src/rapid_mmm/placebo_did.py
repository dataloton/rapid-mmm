"""A readout for a test with one treated geo: difference in differences
with its null from placebo assignments (v0.11).

PyFixest's CRV3 errors refit leaving out one geo at a time, so with a
single treated geo they can't be computed (``analysis.cannot_run``). This
readout keeps the same point estimate, the difference in differences on
each geo's outcome over its pre-period mean (with one treated geo, PyFixest's
two-way fixed-effects coefficient, as ``design.did``), and takes its
uncertainty from the same estimate where there was no test:

- space: each untreated geo as the treated one, against the other
  untreated geos, over the test's own weeks;
- time: the treated geo over past windows of the same length;
- space x time: each untreated geo over the same past windows, against the
  other geos (the treated one included, since it wasn't treated then), so
  the control group keeps its size.

Past windows come from ``placebo.candidate_starts``: after the training
share and the pre-period, before the test, and clear of every week given
in ``exclude_dates`` (other tests' weeks, in any geo). The placebo
estimates are pooled with ``placebo.null_posterior``, the normal-normal
null model designs use. Overlapping windows aren't independent, so the
likelihood is weighted to the effective count: the space placebos plus the
separate windows (``placebo.windows_available``) times the geos read over
them. The 90% interval is the estimate minus the null predictive's 95th
and 5th percentiles (test inversion under an additive shift).

``false_positive_check`` holds each placebo out in turn as a pseudo-test,
with its interval from the others: the share of intervals that exclude
zero must stay within 10% plus the binomial 2.5% tail for that count
(fixed 2026-12-11, docs/DECISIONS.md). Placebos that share weeks aren't
independent, so the binomial allowance is approximate.

Standard library only: it runs in the server's process.
"""

from __future__ import annotations

import csv
import math
from collections.abc import Mapping, Sequence

from . import placebo, regions
from .errors import UserValueError

METHOD = "placebo_did"
MIN_EFFECTIVE = 20          # below this a 90% interval rests on few placebos (v0.10.0 rule)
FPR_TARGET = 0.10           # the 90% interval's nominal false positive rate
FPR_TAIL = 0.025            # binomial allowance on top of it (fixed 2026-12-11)
N_SIMS = 4000


def load(spec: Mapping) -> tuple[list[str], dict[str, list[float]]]:
    """Dates and each geo's weekly outcome from the analysis spec's CSV."""
    dc, gc, yc = spec["date_column"], spec["geo_column"], spec["outcome_column"]
    cells: dict[str, dict[str, float]] = {}
    with open(spec["csv"], newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    regions.check(spec["csv"], gc, (r[gc] for r in rows))
    for r in rows:
        cells.setdefault(r[gc].strip(), {})[r[dc].strip()] = float(r[yc])
    dates = sorted({d for v in cells.values() for d in v})
    missing = [(g, d) for g, v in cells.items() for d in dates if d not in v]
    if missing:
        raise UserValueError(
            what=f"the geo data isn't a balanced panel: {missing[0][0]} has no row "
                 f"for {missing[0][1]} ({len(missing)} geo-weeks missing in all).",
            why="the placebo readout compares every geo over the same weeks, so each geo needs "
                "a row for every date.",
            next_step="add the missing rows to the geo data (with the outcome for that week), "
                      "or drop the weeks no geo can fill.")
    return dates, {g: [v[d] for d in dates] for g, v in cells.items()}


def change(y: Sequence[float], start: int, length: int, pre_weeks: int) -> float:
    """Mean of the window over the mean of the ``pre_weeks`` before it, minus 1."""
    pre = y[max(0, start - pre_weeks):start]
    base = sum(pre) / len(pre)
    return sum(y[start:start + length]) / length / base - 1.0


def did(y: Mapping[str, Sequence[float]], treated: str, controls: Sequence[str], start: int,
        length: int, pre_weeks: int) -> float:
    """Relative lift: the treated geo's change minus the controls' mean change."""
    dc = [change(y[c], start, length, pre_weeks) for c in controls]
    return change(y[treated], start, length, pre_weeks) - sum(dc) / len(dc)


def placebos(y: Mapping[str, Sequence[float]], treated: str, controls: Sequence[str],
             start: int, length: int, pre_weeks: int, exclude: Sequence[int] = (),
             min_training_pct: float = placebo.MIN_TRAINING_PCT) -> dict:
    """Every placebo assignment's relative estimate, by kind."""
    space = []
    if len(controls) >= 2:
        for c in controls:
            others = [o for o in controls if o != c]
            space.append({"geo": c, "start": start,
                          "estimate": did(y, c, others, start, length, pre_weeks)})
    starts = [t for t in placebo.candidate_starts(start, length, min_training_pct, exclude)
              if t >= pre_weeks]
    time, space_time = [], []
    for t in starts:
        time.append({"geo": treated, "start": t,
                     "estimate": did(y, treated, controls, t, length, pre_weeks)})
        for c in controls:
            others = [o for o in controls if o != c] + [treated]
            space_time.append({"geo": c, "start": t,
                               "estimate": did(y, c, others, t, length, pre_weeks)})
    separate = placebo.windows_available(start, length, min_training_pct, exclude) if starts else 0
    return {"space": space, "time": time, "space_time": space_time, "windows": len(starts),
            "separate_windows": separate}


def _null(estimates: Sequence[float], weight: float, seed: int, grid: int = 240,
          n: int = N_SIMS) -> list[float]:
    post = placebo.null_posterior(estimates, [1e-9] * len(estimates), grid=grid, weight=weight)
    return placebo.null_predictive(post, n, seed)


def _q(xs: Sequence[float], p: float) -> float:
    s = sorted(xs)
    i = p * (len(s) - 1)
    lo = int(math.floor(i))
    hi = min(lo + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (i - lo)


def interval(estimate: float, null: Sequence[float], level: float) -> list[float]:
    tail = (1 - level) / 2
    return [estimate - _q(null, 1 - tail), estimate - _q(null, tail)]


def p_value(estimate: float, null: Sequence[float]) -> float:
    """Two-sided: twice the share of null draws beyond the estimate on its side."""
    hi = sum(v >= estimate for v in null) / len(null)
    lo = sum(v <= estimate for v in null) / len(null)
    return min(1.0, 2 * min(hi, lo))


def binomial_allowance(n: int, rate: float = FPR_TARGET, tail: float = FPR_TAIL) -> int:
    """The most exclusions of zero allowed in ``n`` held-out placebos: the
    smallest k with P(Binomial(n, rate) > k) <= tail."""
    cdf, k = 0.0, 0
    while k <= n:
        cdf += math.comb(n, k) * rate ** k * (1 - rate) ** (n - k)
        if 1 - cdf <= tail:
            return k
        k += 1
    return n


def false_positive_check(estimates: Sequence[float], weight: float, level: float,
                         seed: int) -> dict:
    """Each placebo held out as a pseudo-test, its interval from the others.
    One null model per placebo, so each uses a coarser grid (120) and 2,000
    draws: the readout's own interval keeps 240 and 4,000."""
    n = len(estimates)
    excluded = 0
    for j in range(n):
        rest = [v for i, v in enumerate(estimates) if i != j]
        null = _null(rest, weight, seed + j + 1, grid=120, n=2000)
        lo, hi = interval(estimates[j], null, level)
        excluded += lo > 0 or hi < 0
    allowed = binomial_allowance(n)
    return {"held_out": n, "excluded_zero": excluded, "rate": excluded / n if n else None,
            "allowed": allowed, "target": FPR_TARGET, "passes": excluded <= allowed,
            "note": ("Each placebo held out in turn; at most 10% of intervals may exclude zero, "
                     "plus the binomial 2.5% tail for this count. Placebos that share weeks "
                     "aren't independent, so the allowance is approximate.")}


def check_problems(result: Mapping) -> list[str]:
    """What the readout's own checks found, as sentences; empty when both
    passed. A check that isn't in the result wasn't run, which is a
    problem, never a pass: the estimate's interval is only as good as the
    placebos behind it.

    ``analysis`` reads this to decide whether a readout is complete: one
    with a problem is returned, not registered, so nothing calibrates on
    it (v0.12; before, the check and the warning were written and never
    read).
    """
    out = []
    fp = result.get("false_positive_check")
    # Only True and False are answers: anything else (absent, null, text
    # from a result built elsewhere) is a check that isn't recorded.
    passes = fp.get("passes") if isinstance(fp, Mapping) else None
    if passes is False:
        out.append(f"its false positive check failed: {fp.get('excluded_zero')} of "
                   f"{fp.get('held_out')} held-out placebos gave an interval that excludes "
                   f"zero, and at most {fp.get('allowed')} are allowed")
    elif passes is not True:
        out.append("its false positive check isn't recorded, so it isn't known whether its "
                   "intervals exclude zero too often where there was no test")
    counts = result.get("placebos")
    n = counts.get("effective") if isinstance(counts, Mapping) else None
    if isinstance(n, bool) or not isinstance(n, (int, float)) or not math.isfinite(n):
        out.append("its number of effective placebos isn't recorded, so it isn't known how "
                   "many assignments its interval rests on")
    elif n < MIN_EFFECTIVE:
        out.append(f"its interval rests on {n} effective placebos, under the {MIN_EFFECTIVE} "
                   "the readout asks for")
    return out


def analyse(spec: Mapping) -> dict:
    """The readout, in the same shape as the other methods' results."""
    groups = spec["groups"]
    if set(groups) != {"treatment", "control"} or len(groups["treatment"]) != 1:
        raise UserValueError(
            what="placebo_did reads a lift test with exactly one treated geo; this test's groups "
                 f"are {', '.join(f'{g} ({len(v)})' for g, v in groups.items())}.",
            why="its null comes from treating each untreated geo in turn as the one treated geo.",
            next_step="analyse this test with pyfixest and causalpy (the methods argument), "
                      "which read tests with two or more treated geos.")
    if len(groups["control"]) < 2:
        raise UserValueError(
            what=f"placebo_did needs at least two untreated geos; this test has "
                 f"{len(groups['control'])}.",
            why="each untreated geo is compared with the others, so it needs at least two.",
            next_step="add control geos to the test, or read it with causalpy alone "
                      "(the methods argument).")
    treated, controls = groups["treatment"][0], list(groups["control"])
    level = float(spec.get("ci_level", 0.9))
    seed = int(spec.get("seed", 0))
    pre_weeks = int(spec.get("pre_weeks", 26))
    dates, y = load(spec)
    missing = [g for g in [treated, *controls] if g not in y]
    if missing:
        raise UserValueError(
            what=f"the geo data has no geo {', '.join(missing)}.",
            why="every geo in the test's groups must be in the geo data.",
            next_step="check the geo names in the experiment record against the geo data's geo "
                      "column (spelling and case).")
    start = next((i for i, d in enumerate(dates) if d >= spec["start_date"]), None)
    weeks = [i for i, d in enumerate(dates) if spec["start_date"] <= d <= spec["end_date"]]
    if start is None or not weeks:
        raise UserValueError(
            what=f"no weeks inside the test window ({spec['start_date']} to {spec['end_date']}).",
            why=f"the geo data runs from {dates[0] if dates else '-'} to "
                f"{dates[-1] if dates else '-'}.",
            next_step="add the test weeks to the geo data, or check start_date and end_date.")
    if start < 4:
        raise UserValueError(
            what=f"fewer than 4 weeks before the test ({start} weeks of geo data before "
                 f"{spec['start_date']}).",
            why="the readout compares the test weeks with the weeks before it.",
            next_step="add earlier weeks to the geo data, or check the test's start_date.")
    length = len(weeks)
    bad = sorted({i for i, d in enumerate(dates)
                  for lo, hi in spec.get("exclude_dates", []) if lo <= d <= hi})
    found = placebos(y, treated, controls, start, length, pre_weeks, bad)
    est_rel = did(y, treated, controls, start, length, pre_weeks)
    all_est = [p["estimate"] for k in ("space", "time", "space_time") for p in found[k]]
    if len(all_est) < 4:
        raise UserValueError(
            what=f"only {len(all_est)} placebo assignments fit in the history; "
                 "at least 4 are needed.",
            why="the readout's uncertainty comes from placebo tests on untreated geos and past "
                "weeks, which must avoid other tests' weeks.",
            next_step="add control geos or earlier weeks to the geo data, or read this test "
                      "with causalpy alone (the methods argument).")
    n_space = len(found["space"])
    n_time_geos = 1 + len(controls)
    effective = n_space + found["separate_windows"] * n_time_geos
    weight = min(1.0, effective / len(all_est))
    null = _null(all_est, weight, seed)
    lo, hi = interval(est_rel, null, level)
    pre = y[treated][max(0, start - pre_weeks):start]
    scale = sum(pre) / len(pre) * length
    sd = math.sqrt(placebo._var(null))
    counts = {"space": n_space, "time": len(found["time"]), "space_time": len(found["space_time"]),
              "total": len(all_est), "windows": found["windows"],
              "separate_windows": found["separate_windows"], "effective": effective}
    out = {"method": METHOD, "library": "rapid-mmm placebo_did", "measures": "lift",
           "estimate": est_rel * scale, "se": sd * scale, "ci": [lo * scale, hi * scale],
           "ci_level": level, "relative": est_rel, "relative_se": sd,
           "p_value": p_value(est_rel, null),
           "inference": (f"difference in differences against {len(all_est)} placebo assignments "
                         f"({n_space} in space, {counts['time']} in time, "
                         f"{counts['space_time']} in space x time; {effective} effective), "
                         "pooled with the placebo-in-time null model"),
           "placebos": counts,
           "false_positive_check": false_positive_check(all_est, weight, level, seed),
           "weeks": length, "pre_weeks": min(pre_weeks, start)}
    if effective < MIN_EFFECTIVE:
        out["warning"] = (f"only {effective} effective placebos (under {MIN_EFFECTIVE}): the "
                          "interval's tails rest on few assignments.")
    # The readout's own verdict on itself, so a reader doesn't have to
    # know which fields to look at (analysis.placebo_check_note reads it).
    out["check_problems"] = check_problems(out)
    out["complete"] = not out["check_problems"]
    return out
