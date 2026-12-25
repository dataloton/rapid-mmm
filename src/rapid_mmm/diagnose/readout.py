"""Checks on an experiment readout from the data alone (moved from
scripts/business_e_readout_checks.py, which now wraps it).

- pre_gap_drift_pct: the test region's log-outcome gap to the controls in the 8
  weeks just before the test, minus the gap in the readout's pre weeks (x100):
  a gap that moved before the test started moves the readout;
- driver_z: for each other driver (other channels' spend, controls, brand
  health), the difference in differences (test region against the controls'
  mean, post against pre) over the sd of the weekly region-minus-controls
  series before the test.
"""
from __future__ import annotations

from typing import Callable, Sequence

import numpy as np
import pandas as pd

EXTRA_WEEKS = 2


def business_e_season(t: int) -> bool:
    """Business E's readouts skip the weeks around year end (week index mod 52
    outside 2..42)."""
    return not (1 < t % 52 < 43)


def readout_weeks(tests: Sequence[dict], start: int, weeks: int, *, extra: int = EXTRA_WEEKS,
                  skip: Callable[[int], bool] = business_e_season) -> tuple[list[int], list[int]]:
    """Post: the test weeks plus ``extra``. Pre: the last 8 weeks in the 40
    before the test, outside ``skip`` weeks and other tests' windows."""
    busy = lambda e: set(range(e["start"], e["start"] + e["weeks"] + extra))
    other = set().union(*[busy(e) for e in tests if e["start"] != start])
    post = list(range(start, start + weeks + extra))
    pre = [t for t in range(start - 40, start) if not skip(t) and t not in other][-8:]
    return pre, post


def check(w: pd.DataFrame, *, region: str | Sequence[str], start: int, pre: list[int], post: list[int],
          drivers: Sequence[str], outcome: str = "revenue", control: Sequence[str] | None = None) -> dict:
    """``w``: geo-week rows with columns t (week index), geo, ``outcome`` and
    ``drivers``. ``region``: the treated region, or several (from 0.12.2:
    their plain mean. For the log outcome that is how a difference in
    differences weights them; a driver is averaged in its own units, so a
    large region's spend counts for more).
    ``control``: the regions to compare with (default: every other one)."""
    w = w.assign(log_outcome=np.log(w[outcome]))
    treated = [region] if isinstance(region, str) else list(region)

    def series(col):
        x = w.pivot(index="t", columns="geo", values=col)
        others = x[list(control)] if control else x.drop(columns=treated)
        return x[treated].mean(axis=1) - others.mean(axis=1)

    # v0.12: a driver level with the controls every week before the test has no
    # weekly spread to measure a change against. Its z stays None, and when it
    # did change it goes in ``changed_from_flat`` (in its own units): a channel
    # switched on only during the test used to pass unseen. A driver with no
    # values in either window goes in ``not_checked``.
    from_flat, unread = {}, []

    def z(col):
        s = series(col)
        change = float(s.loc[post].mean() - s.loc[pre].mean())
        if not np.isfinite(change):
            unread.append(col)
            return None
        before = s.loc[:start - 1]
        sd = float(before.std())
        # Equal amounts can differ in the last bit, which isn't spread.
        noise = 1e-9 * max(float(w[col].abs().max()), 1e-300)
        if not np.isfinite(sd) or sd <= noise:
            if abs(change) > noise:
                from_flat[col] = round(change, 4)
            return None
        return round(change / sd, 2)

    gap = series("log_outcome")
    out = {
        "pre_gap_drift_pct": round(float(gap.loc[start - 8:start - 1].mean() - gap.loc[pre].mean()) * 100, 2),
        "driver_z": {c: z(c) for c in drivers},
    }
    return {**out, **({"changed_from_flat": from_flat} if from_flat else {}),
            **({"not_checked": unread} if unread else {})}
