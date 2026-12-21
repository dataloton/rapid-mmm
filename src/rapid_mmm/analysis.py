"""Analyse a geo test with two methods and say whether they agree.

The methods run in their own Python processes, so neither library is
imported here (or by the server):

- ``pyfixest``: frequentist difference in differences, two-way fixed
  effects with CRV3 cluster-robust errors by geo (methods/pyfixest_did.py).
- ``causalpy``: Bayesian synthetic control (methods/causalpy_sc.py).

With one treated geo, PyFixest's CRV3 errors can't be computed, so the
frequentist method is ``placebo_did`` instead (v0.11): the same
difference in differences, with its null from placebo assignments over
the untreated geos and past windows (rapid_mmm.placebo_did, standard
library, run in this process). The verdict and the two-method rule are
unchanged.

Which Python runs each: ``RAPID_MMM_PYFIXEST_PYTHON`` and
``RAPID_MMM_CAUSALPY_PYTHON``, else this one. CausalPy 0.9 needs PyMC < 6,
so it usually has its own environment (see docs/experiments.md).

Verdict between the two, on their intervals at the same level:

- ``agree``: the intervals overlap and neither is clearly on the other
  side of zero from the other;
- ``differ_in_certainty``: they overlap, but one excludes zero and the
  other doesn't;
- ``disagree``: the intervals don't overlap, or they exclude zero on
  opposite sides. A test whose methods disagree isn't used for
  calibration until it's resolved.

Standard library only.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from collections.abc import Mapping, Sequence
from pathlib import Path

from . import registry
from .textfiles import write_text
from .errors import (MissingExtra, UserFacingError, UserRuntimeError, UserValueError,
                     user_message)

METHODS = ("pyfixest", "causalpy")
_MODULE = {"pyfixest": "rapid_mmm.methods.pyfixest_did", "causalpy": "rapid_mmm.methods.causalpy_sc"}
_ENV = {"pyfixest": "RAPID_MMM_PYFIXEST_PYTHON", "causalpy": "RAPID_MMM_CAUSALPY_PYTHON"}
_EXTRA = {"pyfixest": "pyfixest", "causalpy": "causalpy"}
PRIMARY = "pyfixest"
SINGLE_GEO = "placebo_did"   # the frequentist method when a lift test has one treated geo


class MethodUnavailable(MissingExtra):
    """A method's library isn't installed for the Python that runs it."""


class AnalysisFailed(UserFacingError, RuntimeError):
    """No method could analyse the test, and not only for want of a library."""


def _one_line(e: BaseException) -> str:
    """An error's text on one line, for the per-method reasons in a result."""
    if isinstance(e, UserFacingError):
        return " ".join((e.what, e.why, e.next_step))
    return str(e)


def single_method_note(analysis: Mapping) -> str | None:
    """Why an analysis isn't registered for calibration, or None.

    Calibration needs both methods to have run (and not to disagree). A
    result from one method alone is a readout: it's returned, not
    registered, so no engine calibrates on it automatically. Using it
    anyway is a manual decision: a record entered by hand, with the reason
    in its notes, as external readouts are.
    """
    if analysis.get("verdict") != "single_method":
        return None
    ran = ", ".join(analysis.get("methods") or {}) or "one method"
    return (f"Not registered for calibration: only {ran} ran, and calibration needs both "
            "methods (the frequentist one, pyfixest or for one treated geo placebo_did, and "
            "causalpy) to agree. Read this as a readout. To calibrate on "
            "it anyway, make that a manual decision: register the result by hand, with the "
            "reason in its notes.")


def planned_weeks(record: Mapping) -> int:
    """The weeks a record's lift should cover: its measured weeks (test
    weeks plus cool-down), else its test weeks, or the span of its own
    dates when that is longer (a hand-entered record whose ``end_date``
    includes a cool-down it doesn't count)."""
    import datetime
    n = int(record.get("measured_weeks")
            or int(record["weeks"]) + int(record.get("cooldown_weeks") or 0))
    if record.get("start_date") and record.get("end_date"):
        span = (datetime.date.fromisoformat(record["end_date"])
                - datetime.date.fromisoformat(record["start_date"])).days // 7 + 1
        n = max(n, span)
    return n


def window_note(record: Mapping, analysis: Mapping) -> str | None:
    """Why an analysis isn't registered because of its window, or None.

    A revision's lift must cover the record's whole measured window, so
    that calibration compares it with the same weeks of spend change and
    carryover. A read that found fewer weeks (an interim read, or weeks
    not yet in the geo data) or a different window is returned as a
    readout, not registered (v0.11).
    """
    res = analysis.get("methods") or {}
    if not res:
        return None
    want = planned_weeks(record)
    reads = sorted({int(r["weeks"]) for r in res.values()})
    if reads == [want]:
        return None
    read = "/".join(str(n) for n in reads)   # every method must read the whole window
    return (f"Not registered for calibration: the analysis read {read} weeks and the record's "
            f"measured window is {want} weeks (its test weeks plus any cool-down). Read this as "
            "a readout; analyse again once the whole window is in the geo data, over the "
            "record's own dates.")


def early_read(record: Mapping, analysis: Mapping) -> dict | None:
    """An early-read warning, or None: the analysis read fewer weeks than
    the test was designed for (0.12.1, docs/design/aa_checks.md part 3).

    Two cases: the read stops before the record's window ends (an interim
    read; window_note also keeps it out of calibration), or the record
    itself is shorter than its design (the test was stopped early). The
    designed weeks are the record's ``design.measured_weeks``, else its own
    window (``planned_weeks``: a hand-entered record has no design). The
    design's assurance is quoted only when the record carries it, as
    worked out for the designed length; nothing is recomputed for the
    shorter one.
    """
    read = [int(r["weeks"]) for r in (analysis.get("methods") or {}).values() if r.get("weeks")]
    if not read or not record.get("weeks"):
        return None
    weeks_read = min(read)
    own = planned_weeks(record)
    designed_block = (record.get("design") or {}).get("measured_weeks")
    designed = int(designed_block) if designed_block else own
    if weeks_read >= designed:
        return None
    assurance = (((record.get("reliability") or {}).get("operating_characteristics") or {})
                 .get("assurance"))
    what = "designed" if designed_block else "planned"
    verb = "was read over" if weeks_read < own else "ran"
    note = f"Early read: this test {verb} {weeks_read} of its {designed} {what} weeks."
    if assurance is not None:
        note += (f" The design's {assurance:.0%} chance of a clear answer was worked out for "
                 f"{designed} weeks and doesn't apply to a {weeks_read}-week read.")
    # The error at the shorter length is the read's own: its interval.
    res = analysis.get("methods") or {}
    first = res.get(PRIMARY) or res.get(SINGLE_GEO) or next(iter(res.values()), {})
    if first.get("ci"):
        lo, hi = first["ci"]
        note += (f" Over these {weeks_read} weeks the read's {first.get('ci_level', 0.9):.0%} "
                 f"interval is {_fmt(lo)} to {_fmt(hi)}.").replace("-", "\u2212")
    note += (" Fewer weeks also show less of any carryover. Read this as an early readout, "
             "not the test's result.")
    return {"weeks_read": weeks_read, "weeks_designed": designed, "assurance_designed": assurance,
            "note": note}


def read_aa(panel, record: Mapping, start_date: str | None = None, end_date: str | None = None,
            other_tests: Sequence[Mapping] = ()) -> dict:
    """The A/A check for a planned test (0.12.1, docs/design/aa_checks.md
    part 1): its groups over the A/A weeks, both unchanged. The weeks are
    the dates given, else the design's ``aa_period``. Other registered
    tests' weeks in these geos are kept out of the placebo null, by the
    design's own rule (design.tests_in_history), so the range read is the
    one the design quoted."""
    from . import design as _design
    period = (record.get("design") or {}).get("aa_period") or {}
    start, end = start_date or period.get("start_date"), end_date or period.get("end_date")
    if not start or not end:
        raise UserValueError(
            what=f"{record['id']} has no A/A weeks: its design has no aa_period and no dates were given.",
            why="the A/A check reads the groups over the weeks both ran unchanged.",
            next_step="pass start_date and end_date for the A/A weeks.")
    if start not in panel.dates or end not in panel.dates:
        raise UserValueError(
            what=f"the A/A weeks {start} to {end} aren't all in the geo data (it runs "
                 f"{panel.dates[0]} to {panel.dates[-1]}).",
            why="the A/A check compares the groups over every A/A week.",
            next_step="read it once all the A/A weeks are in the geo data, with dates that are "
                      "weeks in it.")
    i, j = panel.dates.index(start), panel.dates.index(end)
    if j < i:
        raise UserValueError(what=f"the A/A weeks end ({end}) before they start ({start}).",
                             why="the A/A check reads the weeks from start_date to end_date.",
                             next_step="pass the A/A weeks' first and last dates in that order.")
    others = [r for r in other_tests if r.get("id") != record.get("id")]
    skip = sorted({w for t in _design.tests_in_history(panel, record["geos"], others)
                   for w in t["weeks"]})
    # The design's own settings, so the range read is the one it quoted.
    settings = {k: period[k] for k in ("pre_weeks", "seed", "n_sims") if k in period}
    return _design.aa_check(panel, record["geos"], i, j - i + 1, exclude=skip, **settings)


def placebo_problems(analysis: Mapping) -> list[str]:
    """What the placebo readout's own checks found in this analysis: empty
    when it didn't run or passed both. Recomputed from the result's fields
    (``placebo_did.check_problems``), never taken from a flag in it, so a
    result written before the flag existed is judged the same way."""
    r = (analysis.get("methods") or {}).get(SINGLE_GEO)
    if not r:
        return []
    from . import placebo_did
    return placebo_did.check_problems(r)


def placebo_check_note(analysis: Mapping) -> str | None:
    """Why an analysis isn't registered because of the placebo readout's
    own checks, or None.

    The readout's interval comes from placebo assignments. If its
    intervals exclude zero too often where there was no test (its false
    positive check), or it rests on fewer than 20 effective placebos, or
    either check wasn't run, the interval can't be relied on: the result is
    a readout, returned and not registered, so no engine calibrates on it
    and no grade counts it as evidence (v0.12).
    """
    probs = placebo_problems(analysis)
    if not probs:
        return None
    return ("Not registered for calibration: the placebo readout (placebo_did) isn't complete: "
            + "; and ".join(probs) + ". Read this as a readout. More untreated geos or more "
            "weeks of history before the test give it more placebos; to calibrate on it "
            "anyway, make that a manual decision: register the result by hand, with the "
            "reason in its notes.")


def synthetic_control_note(analysis: Mapping) -> str | None:
    """Why an analysis isn't registered because of CausalPy's own checks, or
    None: a sampler that fails the shared convergence standard, or weights
    that don't follow the treated geos before the test. "Agree" with such a
    result is no second opinion (v0.12)."""
    res = (analysis.get("methods") or {}).get("causalpy")
    if not res:
        return None
    from .methods import causalpy_sc
    probs = causalpy_sc.check_problems(res)
    if not probs:
        return None
    return ("Not registered for calibration: the synthetic control (causalpy) fails its own checks: "
            + "; and ".join(probs) + ". Read this as a readout. Other control geos or more weeks "
            "before the test can help it; to calibrate on it anyway, make that a manual decision: "
            "register the result by hand, with the reason in its notes.")


def earlier_result_note(record: Mapping) -> str | None:
    """What stays in force when a new analysis isn't registered: a record
    that already holds a result keeps it, and calibration keeps using it.
    None for a record with no result yet (a planned test)."""
    kind = next((k for k in ("lift", "interaction")
                 if (record.get(k) or {}).get("estimate") is not None), None)
    if kind is None:
        return None
    rev = record.get("revision")
    which = f"revision {rev}" if rev else "the record as it stands"
    if registry.placebo_problems(dict(record)):
        return (f"The registry is unchanged: {which} of this test already holds a {kind}, but "
                "its own placebo readout fails the same checks, so calibration doesn't use it "
                "either.")
    if registry.synthetic_control_problems(dict(record))[0]:
        return (f"The registry is unchanged: {which} of this test already holds a {kind}, but "
                "its own synthetic control fails its checks, so calibration doesn't use it either.")
    return (f"The registry is unchanged: {which} of this test already holds a {kind}, and "
            "calibration still uses it unless the record says otherwise. To keep it out, add "
            "exclude_from_calibration (with the reason) to the record.")


def not_registered_note(record: Mapping, analysis: Mapping) -> str | None:
    """Why an analysis is a readout and not a record, or None: one method
    alone, a window other than the record's, or a placebo readout or
    synthetic control that failed its own checks (the first that applies). When the record
    already holds a result, the note also says that result is still in
    force. The tool and the command both ask here, so they can't decide
    differently."""
    note = (single_method_note(analysis) or window_note(record, analysis)
            or placebo_check_note(analysis) or synthetic_control_note(analysis))
    if not note:
        return None
    still = earlier_result_note(record)
    return f"{note} {still}" if still else note


def cannot_run(method: str, groups: Mapping) -> str | None:
    """Why ``method`` can't analyse a test laid out in ``groups``, or None.

    PyFixest's CRV3 errors refit the model leaving out one geo at a time, so
    every group needs at least two geos: with one treated geo, leaving it out
    leaves the treatment term nothing to vary over and PyFixest stops on a
    collinearity error. A lift test with one treated geo and at least two
    untreated ones is read by ``placebo_did`` in its place (v0.11).
    """
    if method != "pyfixest":
        return None
    small = {g: list(v) for g, v in groups.items() if len(v) < 2}
    if not small:
        return None
    named = "; ".join(f"{len(v)} {g.replace('_', ' ')} geo ({', '.join(v) or 'none'})"
                      for g, v in small.items())
    then = (" The placebo readout (placebo_did) reads it in PyFixest's place."
            if placebo_applies(groups) else
            " The placebo readout covers only a lift test with one treated geo and at least "
            "two untreated ones, so no frequentist method reads this test.")
    return ("pyfixest: not run. Its cluster-robust errors (CRV3, by geo) need at least two "
            f"geos in every group, and this test has {named}." + then)


def placebo_applies(groups: Mapping) -> bool:
    """Whether ``placebo_did`` can read the test: a lift test with one
    treated geo and at least two untreated ones."""
    return (set(groups) == {"treatment", "control"} and len(groups["treatment"]) == 1
            and len(groups["control"]) >= 2)


def interpreter(method: str, env: Mapping[str, str] | None = None) -> str:
    env = os.environ if env is None else env
    return env.get(_ENV[method]) or sys.executable


def run_method(method: str, spec: dict, env: Mapping[str, str] | None = None,
               timeout: float = 3600) -> dict:
    """Run one method and return its result: PyFixest and CausalPy in a
    subprocess, ``placebo_did`` (standard library) in this process."""
    if method == SINGLE_GEO:
        from . import placebo_did
        try:
            return placebo_did.analyse(spec)
        except UserFacingError as e:
            raise UserRuntimeError(what=f"{SINGLE_GEO} failed: {e.what}", why=e.why,
                                   next_step=e.next_step) from e
        except (ValueError, OSError, KeyError) as e:
            raise UserRuntimeError(
                what=f"{SINGLE_GEO} failed: {e}",
                why="it couldn't read the test's weeks from the geo data.",
                next_step="check the geo data file and the date, geo and outcome columns that "
                          "workspace.json names for it.") from e
    if method not in METHODS:
        raise UserValueError(
            what=f"method must be one of {', '.join(METHODS)}; got {method!r}.",
            why="these are the two methods a test is analysed with.",
            next_step=f"set methods to a list of {', '.join(METHODS)} (or leave it out for both).")
    py = interpreter(method, env)
    src = str(Path(__file__).resolve().parent.parent)
    child_env = dict(os.environ if env is None else env)
    child_env["PYTHONPATH"] = src + os.pathsep + child_env.get("PYTHONPATH", "")
    for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
        child_env.setdefault(k, "1")
    with tempfile.TemporaryDirectory() as tmp:
        i, o = Path(tmp) / "in.json", Path(tmp) / "out.json"
        write_text(i, json.dumps(spec))
        p = subprocess.run([py, "-m", _MODULE[method], "--input", str(i), "--output", str(o)],
                           env=child_env, capture_output=True, text=True, timeout=timeout)
        out = json.loads(o.read_text(encoding="utf-8")) if o.exists() else None
    if out is None:
        raise UserRuntimeError(
            what=f"{method} failed to start with {py}: {p.stderr.strip()[-800:]}",
            why=f"the Python that runs {method} stopped before writing a result.",
            next_step=f"check that {_ENV[method]} (if set) points at a working Python with "
                      "rapid-mmm installed, or unset it to use this one.")
    if out.get("error") == "missing_library":
        raise MethodUnavailable(
            extra=_EXTRA[method],
            what=f"{method} isn't installed for {py} ({out['message']}).",
            why=f"{method} runs in its own Python process, and that Python doesn't have it.",
            next_step=f"Install it with pip install \"rapid-mmm[{_EXTRA[method]}]\", or point "
                      f"{_ENV[method]} at a Python that has it.")
    if out.get("error"):
        raise UserRuntimeError(
            what=f"{method} failed: {out['message']}",
            why=f"{method} stopped on this test's data.",
            next_step="check the test's geos and dates against the geo data; the message above "
                      "names the problem.")
    return out


def verdict(a: dict, b: dict) -> tuple[str, str]:
    (la, ha), (lb, hb) = a["ci"], b["ci"]
    overlap = la <= hb and lb <= ha
    sa = 1 if la > 0 else -1 if ha < 0 else 0
    sb = 1 if lb > 0 else -1 if hb < 0 else 0
    lvl = f"{a['ci_level']:.0%}"
    if not overlap or sa * sb == -1:
        return "disagree", (f"The methods disagree: {a['method']}'s {lvl} interval is "
                            f"{_fmt(la)} to {_fmt(ha)} and {b['method']}'s is {_fmt(lb)} to "
                            f"{_fmt(hb)}. Not used for calibration until that's resolved.")
    if sa != sb:
        sure, unsure = (a, b) if sa else (b, a)
        return "differ_in_certainty", (
            f"The methods agree on the size, but only {sure['method']}'s {lvl} interval "
            f"excludes zero ({unsure['method']}'s is {_fmt(unsure['ci'][0])} to "
            f"{_fmt(unsure['ci'][1])}).")
    return "agree", (f"The methods agree: {a['method']} {_fmt(a['estimate'])} "
                     f"({_fmt(la)} to {_fmt(ha)}), {b['method']} {_fmt(b['estimate'])} "
                     f"({_fmt(lb)} to {_fmt(hb)}).")


def analyze(geo_spec: Mapping, base: Path, design: Mapping, start_date: str, end_date: str,
            methods: Sequence[str] = METHODS, ci_level: float = 0.9, seed: int = 0,
            pre_weeks: int = 26, sampling: Mapping | None = None,
            env: Mapping[str, str] | None = None,
            exclude_dates: Sequence[tuple[str, str]] = ()) -> dict:
    """Analyse a test laid out by ``design`` (design_experiment's output or
    a registered record) on the geo data, from ``start_date`` to ``end_date``.

    ``exclude_dates``: (first, last) date ranges the placebo readout's past
    windows must avoid, such as other tests' weeks."""
    groups = design["geos"]
    spec = {"csv": str((Path(base) / geo_spec["csv"]).resolve()),
            "date_column": geo_spec.get("date_column", "date"),
            "geo_column": geo_spec.get("geo_column", "geo"),
            "outcome_column": geo_spec.get("outcome_column", "revenue"),
            "groups": groups, "start_date": start_date, "end_date": end_date,
            "pre_weeks": pre_weeks, "ci_level": ci_level, "seed": seed,
            "sampling": dict(sampling or {}),
            "exclude_dates": [list(w) for w in exclude_dates]}
    results, errors = {}, {}
    only_unavailable = True
    for m in methods:
        why = cannot_run(m, groups)
        if why:
            errors[m], only_unavailable = why, False
            if not placebo_applies(groups):
                continue
            m = SINGLE_GEO   # the frequentist method for one treated geo
        try:
            results[m] = run_method(m, spec, env)
        except MethodUnavailable as e:
            errors[m] = _one_line(e)
        except RuntimeError as e:  # one method failing never stops the other
            errors[m], only_unavailable = _one_line(e), False
    freq = results.get(PRIMARY) or results.get(SINGLE_GEO)
    if freq and "causalpy" in results:
        v, text = verdict(freq, results["causalpy"])
    elif results:
        # PyFixest's reason isn't news when the placebo readout ran in its place.
        missing = [t for k, t in errors.items() if not (k == PRIMARY and SINGLE_GEO in results)]
        v, text = "single_method", (f"Only {next(iter(results))} ran"
                                    + (f": {'; '.join(missing)}" if missing else "."))
    else:
        what = "No method could analyse this test: " + "; ".join(errors.values())
        if only_unavailable:
            raise MethodUnavailable(
                extra=",".join(sorted({_EXTRA[m] for m in errors if m in _EXTRA})),
                what=what,
                why="none of the methods asked for is installed for the Python that runs it.",
                next_step="install the extras named above (rapid-mmm[pyfixest] and "
                          "rapid-mmm[causalpy]), or set RAPID_MMM_PYFIXEST_PYTHON / "
                          "RAPID_MMM_CAUSALPY_PYTHON to Pythons that have them.")
        raise AnalysisFailed(
            what=what,
            why="each method stopped for the reason given above.",
            next_step="fix what the reasons name (the test's geos, its dates, or the geo data), "
                      "or choose other methods with the methods argument, and analyse again.")
    out = {"methods": results, "unavailable": errors, "verdict": v, "summary": text,
           "measures": next(iter(results.values()))["measures"]}
    # The placebo readout's own checks are part of the answer, not a field
    # to go looking for: a failed one is said in the summary.
    probs = placebo_problems(out)
    if SINGLE_GEO in results:
        out["readout_complete"] = not probs
    if probs:
        # What this function knows is that the result won't be registered;
        # whether an earlier revision of the test is still calibrated on is
        # the registry's to say (earlier_result_note).
        out["summary"] += (" The placebo readout (placebo_did) isn't complete: "
                           + "; and ".join(probs) + ". This result isn't registered.")
    if "causalpy" in results:
        from .methods import causalpy_sc
        bad = causalpy_sc.check_problems(results["causalpy"])
        care = causalpy_sc.cautions(results["causalpy"])
        out["synthetic_control_sound"] = not bad
        if bad:
            out["summary"] += (" The synthetic control (causalpy) fails its own checks: "
                               + "; and ".join(bad) + ". This result isn't registered.")
        elif care:
            out["summary"] += (" The synthetic control (causalpy) needs care: " + "; and ".join(care) + ".")
    early = early_read(design, out)
    if early:
        out["early_read"] = early
        out["summary"] = f"{early['note']} {out['summary']}"
    return out


def other_tests_weeks(records: Sequence[Mapping], skip_id: str) -> list[tuple[str, str]]:
    """Each other registered test's weeks, from its start to the end of its
    measured weeks (cool-down included): the placebo readout's past windows
    avoid them in every geo."""
    import datetime
    out = []
    for r in records:
        if r.get("id") == skip_id or not r.get("start_date"):
            continue
        measured = int(r.get("measured_weeks") or r.get("weeks") or 0)
        end = r.get("end_date") or r["start_date"]
        if measured:
            last = (datetime.date.fromisoformat(r["start_date"])
                    + datetime.timedelta(weeks=measured - 1)).isoformat()
            end = max(end, last)
        out.append((r["start_date"], end))
    return out


def measured_outcome(geo_spec: Mapping) -> str:
    """The outcome a test read on this geo data measures: its outcome
    column. Records used to say "revenue" whatever the column held."""
    return geo_spec.get("outcome_column", "revenue")


def measured_dates(record: Mapping) -> tuple[str, str]:
    """A record's start and the end of its measured weeks: the test weeks
    plus any cool-down (``measured_weeks``), else its own ``end_date``. The
    window its true lift and phase 2's prediction cover."""
    import datetime
    measured = record.get("measured_weeks")
    if not measured:
        return record["start_date"], record["end_date"]
    end = (datetime.date.fromisoformat(record["start_date"])
           + datetime.timedelta(weeks=int(measured) - 1)).isoformat()
    return record["start_date"], end


def test_dates(after: str, weeks: int) -> tuple[str, str]:
    """The planned window: the week after ``after`` for ``weeks`` weeks."""
    import datetime
    start = datetime.date.fromisoformat(after) + datetime.timedelta(weeks=1)
    return start.isoformat(), (start + datetime.timedelta(weeks=weeks - 1)).isoformat()


def plan_record(design: Mapping, *, exp_id: str, start_date: str | None = None,
                outcome: str = "revenue", currency: str | None = None) -> dict:
    """A planned test (no result yet) from design_experiment's output. Its
    window is the measured weeks: the test weeks plus any cool-down. It
    starts after the design's A/A weeks (0.12.1): those run first, so the
    test's window never holds them."""
    measured = int(design.get("measured_weeks") or design["weeks"])
    after = (design.get("aa_period") or {}).get("end_date") or design["start_after"]
    start, end = test_dates(after, measured)
    if start_date:
        import datetime
        start = start_date
        end = (datetime.date.fromisoformat(start_date)
               + datetime.timedelta(weeks=measured - 1)).isoformat()
    fake = {"methods": {}, "verdict": None, "summary": ""}
    return build_record(design, fake, exp_id=exp_id, start_date=start, end_date=end,
                        outcome=outcome, currency=currency, source="planned")


def build_record(design: Mapping, analysis: Mapping, *, exp_id: str, start_date: str,
                 end_date: str, outcome: str = "revenue", currency: str | None = None,
                 source: str = "real", notes: str = "") -> dict:
    """A registry record from a design and its analysis.

    The registered estimate is the frequentist method's when it ran
    (PyFixest, or ``placebo_did`` for one treated geo; else CausalPy's),
    except under ``differ_in_certainty``: then the method with the larger
    ``se``, the uncertainty calibration uses, with ``chosen_because`` saying
    so (v0.11);
    ``structural_sd`` is the placebo check's spread of null effects (tau),
    so a calibration's se is sqrt(se^2 + tau^2).
    """
    res = analysis["methods"]
    est = None
    if res:
        primary = res.get(PRIMARY) or res.get(SINGLE_GEO) or next(iter(res.values()))
        why = None
        if analysis.get("verdict") == "differ_in_certainty":
            # The methods agree on the size but only one interval excludes
            # zero: calibrate on the more uncertain method's numbers. "More
            # uncertain" is the larger se, the quantity calibration passes
            # on (sqrt(se^2 + tau^2)), not the interval's width: placebo and
            # posterior quantiles needn't be 3.29 se wide (v0.11).
            top = max(r["se"] for r in res.values())
            if primary["se"] < top:
                primary = max(res.values(), key=lambda r: r["se"])
            # A tie keeps the frequentist method, and says so.
            tied = sum(r["se"] == top for r in res.values()) > 1
            why = ("equal se: the frequentist method (differ_in_certainty)" if tied
                   else "larger se (differ_in_certainty)")
        est = {k: primary[k] for k in ("estimate", "se", "ci", "ci_level")}
        est["method"] = primary["method"]
        if why:
            est["chosen_because"] = why
        tau = (((design.get("reliability") or {}).get("null_model") or {}).get("tau")
               or {}).get("mean")
        if tau is not None:
            est["structural_sd"] = tau
    # ``weeks`` is always the weeks spend changed: calibration divides the
    # spend change and the lift by it. A design has ``cooldown_weeks``; a
    # registered record may have only ``measured_weeks`` (business E's
    # readouts), which counts the same way. The lift is measured over
    # ``measured_weeks``, the cool-down included, so carryover counts.
    spend_weeks = int(design["weeks"])
    read = int(next(iter(res.values()))["weeks"]) if res else planned_weeks(design)
    if read < spend_weeks:
        raise UserValueError(
            what=f"the analysis read {read} weeks, fewer than the {spend_weeks} weeks "
                 "spend changed, so it can't be registered.",
            why="an interim read is a readout, not a record (analysis.window_note): calibration "
                "needs the lift over every week the spend changed.",
            next_step="keep this result as a readout, and analyse again over the test's whole "
                      "window once all its weeks are in the geo data.")
    rec = {"id": exp_id, "design_type": design["design_type"], "start_date": start_date,
           "end_date": end_date, "weeks": spend_weeks, "geos": design["geos"],
           "spend": design["spend"], "outcome": outcome, "source": source}
    if read > spend_weeks:
        rec["cooldown_weeks"] = read - spend_weeks
        rec["measured_weeks"] = read
    # A reason to keep the test out of calibration is a person's decision
    # the analysis can't make, so it stays. The pre-period is this
    # readout's own: the weeks before the start that the methods compared
    # against (the record's earlier one described an earlier readout).
    if design.get("exclude_from_calibration"):
        rec["exclude_from_calibration"] = design["exclude_from_calibration"]
    # The A/A check is the planned test's own record of its set-up (0.12.1):
    # it stays on every revision and nothing calibrates or grades on it.
    if design.get("aa_check"):
        rec["aa_check"] = design["aa_check"]
    pre = [int(r["pre_weeks"]) for r in res.values() if r.get("pre_weeks")]
    if pre:
        import datetime
        first = datetime.date.fromisoformat(start_date)
        rec["pre_period"] = {
            "start_date": (first - datetime.timedelta(weeks=max(pre))).isoformat(),
            "end_date": (first - datetime.timedelta(weeks=1)).isoformat()}
    if res:
        rec["analysis"] = {"verdict": analysis["verdict"], "summary": analysis["summary"],
                           "methods": res}
    if currency:
        rec["currency"] = currency
    if design["design_type"] == "factorial":
        rec["channels"] = list(design["channels"])
        if est:
            rec["interaction"] = est
        rec["spend"] = {c: dict(design["spend"][c]) for c in design["channels"]}
    else:
        rec["channel"] = design["channel"]
        if est:
            rec["lift"] = est
        rec["spend"] = {k: design["spend"][k] for k in ("x", "delta_x")}
        if design.get("creatives"):
            rec["creatives"] = design["creatives"]
    if design.get("reliability"):
        rel = design["reliability"]
        rec["reliability"] = {"operating_characteristics": rel["operating_characteristics"],
                              "null_model": rel["null_model"],
                              "estimator": rel.get("estimator")}
    src = design.get("design") if isinstance(design.get("design"), dict) else design
    rec["design"] = {k: src[k] for k in ("matching", "balance", "expected_effect", "rope",
                                         "decision_threshold", "verdict", "aa_period") if k in src}
    # The weeks the test was designed for (spend weeks and measured
    # weeks), kept through every revision, so a read that falls short of
    # them can say so (early_read, 0.12.1).
    # Only design_experiment's output (it has start_after) is a design: a
    # hand-entered record has none, and its own window stays the reference.
    if isinstance(design.get("design"), dict):
        rec["design"].update({k: src[k] for k in ("weeks", "measured_weeks") if k in src})
    elif "start_after" in design:
        rec["design"]["weeks"] = int(design["weeks"])
        rec["design"]["measured_weeks"] = planned_weeks(design)
    if analysis.get("early_read"):
        rec["early_read"] = analysis["early_read"]
    if notes:
        rec["notes"] = notes
    return registry.validate(rec)


def main(argv: Sequence[str] | None = None) -> int:
    import argparse

    from .geo_data import geo_data_spec
    p = argparse.ArgumentParser(prog="rapid-mmm-analyze-experiment",
                                description="Analyse a geo test with PyFixest and CausalPy.")
    p.add_argument("--workspace", required=True, help="folder with workspace.json")
    p.add_argument("--design", required=True, help="design_experiment output (JSON)")
    p.add_argument("--start", required=True)
    p.add_argument("--end", required=True)
    p.add_argument("--methods", default="pyfixest,causalpy")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--register", metavar="ID", help="register the result under this id")
    p.add_argument("--source", default="real", help="real or simulated")
    p.add_argument("--currency")
    p.add_argument("--output", help="write the analysis here (JSON)")
    a = p.parse_args(argv)
    ws = Path(a.workspace)
    found = geo_data_spec(ws)
    if not found:
        p.error(user_message(
            what=f"{ws} has no workspace.json with geo_data.",
            why="analysing a test compares each geo's weekly outcome before and during it, "
                "and the geo data's location comes from workspace.json.",
            next_step='add a workspace.json to that folder with {"geo_data": {"csv": ..., '
                      '"date_column": ..., "geo_column": ..., "outcome_column": ...}}, '
                      "or pass the folder that has one with --workspace."))
    spec, base = found
    design = json.loads(Path(a.design).read_text(encoding="utf-8"))
    folder = registry.registry_dir(workspace=ws)
    # As the server's tool: the placebo windows keep clear of every other
    # registered test. This test's own record, if it has one, isn't another.
    others = other_tests_weeks(registry.load_all(folder), a.register or design.get("id") or "")
    res = analyze(spec, base, design, a.start, a.end, a.methods.split(","), seed=a.seed,
                  exclude_dates=others)
    print(res["summary"])
    if a.output:
        write_text(a.output, json.dumps(res, indent=2) + "\n")
    note = not_registered_note(design, res)
    if a.register and note:
        print(note)
    elif a.register:
        rec = build_record(design, res, exp_id=a.register, start_date=a.start, end_date=a.end,
                           outcome=measured_outcome(spec), source=a.source,
                           currency=a.currency or spec.get("currency") or design.get("currency"))
        out = registry.register(folder, rec)
        print(f"registered {out['id']} (revision {out['revision']}) in the registry at {folder}")
    return 0


def _fmt(v: float) -> str:
    return f"{v:,.0f}" if abs(v) >= 100 else f"{v:,.3g}"


if __name__ == "__main__":
    sys.exit(main())
