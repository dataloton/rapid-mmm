"""The two measurements behind "a test confirms a model only when it is
precise enough to" (docs/DECISIONS.md, 2026-12-24), on sample business F.

1. ``design``: the error of the 8-week TV pause ``design_experiment``
   proposes, as an analysed test would carry it (the median placebo
   window's standard error, and the structural spread tau), and whether that
   test could contradict the models or be clear, had it measured the
   expected loss or nothing at all.
2. ``flag_rates``: how often the readout check flags a TV test that never
   ran, with 1 treated region against every other one, and with 6 against
   the other 6, over 8 and 20 weeks. The windows and regions are drawn at
   random from the weeks with a full 40 before them. Each is read twice:
   with no pre-period on the record, and with the 26 weeks
   ``analyze_experiment`` writes. The lift recorded is
   the design's expected one, as a percentage: the check compares the drift
   before the test with it.

Fixed here and not to be changed after seeing a result: ``SEED``,
``WINDOWS`` and the two lengths. The readout check's own thresholds are the
package's.

    python scripts/test_precision_checks.py          # writes data/business_f/test_precision_checks.json
    python scripts/test_precision_checks.py --out FILE
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import math
import os
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
F = ROOT / "data" / "business_f"
CONFIG = F / "diagnosis" / "config.json"
OUT = F / "test_precision_checks.json"
SEED, WINDOWS, LENGTHS, TREATED = 20261224, 150, (8, 20), (1, 6)
CHANNEL, PAUSE_WEEKS, WEEKS_BEFORE = "tv", 8, 40
# None: a record with no pre-period (the check's own weeks); 26: what
# analyze_experiment writes at its default (methods/common.py, pre_weeks).
PRE_PERIODS = (None, 26)


def design_error() -> dict:
    """The proposed pause's error, and what it could show."""
    os.environ["MMM_DATA_DIR"] = str(F)
    from rapid_mmm import design, grades, registry, server
    out = design.design_experiment(server.get_models().models, server._panel(), design="go_dark",
                                   channel=CHANNEL, weeks=PAUSE_WEEKS, suggest=False)
    expected, rel = out["expected_effect"]["pooled"]["median"], out["reliability"]
    lift = {"se": rel["median_fold_sd"], "structural_sd": round(rel["null_model"]["tau"]["mean"], 2)}
    total = registry.calibration_se(lift)

    def reads(estimate: float) -> dict:
        return {"contradicts": grades.contradiction(estimate, total, [expected])["contradicts"],
                "clear": grades.lift_is_clear(estimate, total, [expected])}
    return {"channel": CHANNEL, "weeks": PAUSE_WEEKS, "treated": out["geos"]["treatment"],
            "expected_lift": expected, **lift, "total_error": round(total, 2),
            "measured_as_expected": reads(expected), "measured_nothing": reads(0.0)}


def flag_rates(lift_pct: float) -> list[dict]:
    from rapid_mmm.diagnose import checks
    panel = checks.load(CONFIG)
    dates, regions = [str(d) for d in panel.dates], sorted(set(panel.df[panel.geo]))
    rng = random.Random(SEED)
    out = []
    for weeks in LENGTHS:
        for treated in TREATED:
            found = {pre: {} for pre in PRE_PERIODS}
            for i in range(WINDOWS):
                start = rng.randrange(WEEKS_BEFORE, len(dates) - weeks + 1)
                treat = sorted(rng.sample(regions, treated))
                record = {"id": f"window-{i}", "channel": CHANNEL, "design_type": "go_dark",
                          "start_date": dates[start], "end_date": dates[start + weeks - 1], "weeks": weeks,
                          "geos": {"treatment": treat, "control": [g for g in regions if g not in treat]},
                          "lift": {"pct": {"estimate": lift_pct}}}
                for pre, statuses in found.items():         # the same windows for each
                    rec = record if pre is None else {**record, "pre_period": {
                        "start_date": dates[start - pre], "end_date": dates[start - 1]}}
                    one = dataclasses.replace(panel, experiments=None, readiness=dataclasses.replace(
                        panel.readiness, records=[rec]))
                    status = checks.experiments(one)[0]["status"]
                    statuses[status] = statuses.get(status, 0) + 1
            for pre, statuses in found.items():
                share = statuses.get("warn", 0) / WINDOWS
                out.append({"weeks": weeks, "treated_regions": treated, "pre_period_weeks": pre,
                            "windows": WINDOWS, "statuses": statuses, "flagged_share": round(share, 4),
                            "simulation_se": round(math.sqrt(share * (1 - share) / WINDOWS), 4)})
    return out


def expected_pct(design: dict) -> float:
    """The expected loss over the treated regions' outcome in the last weeks
    of the data, as long as the pause."""
    from rapid_mmm.diagnose import checks
    panel = checks.load(CONFIG)
    last = panel.dates[-design["weeks"]:]
    df = panel.df
    sales = df.loc[df[panel.geo].isin(design["treated"]) & df[panel.date].isin(last), panel.outcome].sum()
    return round(100 * design["expected_lift"] / float(sales), 2)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", type=Path, default=OUT)
    a = ap.parse_args(argv)
    from rapid_mmm.textfiles import write_text
    found = design_error()
    pct = expected_pct(found)
    result = {"what": "docs/DECISIONS.md, 2026-12-24: written by scripts/test_precision_checks.py",
              "seed": SEED, "design": found, "lift_pct_recorded": pct, "flag_rates": flag_rates(pct)}
    write_text(a.out, json.dumps(result, indent=1) + "\n")
    print(json.dumps(result, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
