"""Find anomalous geo-weeks in business D's weekly data by a rule fixed
before it was run, so the fitting plan doesn't take its anomaly weeks from
the data card.

Rule (written 2026-12-09, before the first run):

1. Baseline: one least-squares fit of log revenue on
   - a fixed effect per week (national demand, national media, the season,
     national shocks: anything every region shares that week),
   - a fixed effect and a linear trend per geo,
   - the five controls as reported (price, promo_acv, distribution_acv,
     holiday, temperature), one coefficient each.
   No media spend enters it: media are mostly national (absorbed by the week
   effects), and regional flights are what the residual check must not hide.
2. Residuals per geo, scaled by that geo's robust sd (1.4826 x the median
   absolute deviation of its residuals).
3. A geo-week is flagged when |z| > 5. Consecutive flagged weeks in one geo
   with the same sign are one event.

The threshold 5 was chosen before the run: at 2,808 geo-weeks a normal
residual passes |z| > 5 with probability about 1.6e-3 overall, so a flag is
very unlikely to be noise. The data card describes two anomalies; this rule
was written knowing that, so the output lists everything it flags,
including anything the data card doesn't describe.

    python scripts/business_d_anomalies.py   # writes data/business_d/anomaly_check.json
"""
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from rapid_mmm.diagnose import anomalies  # noqa: E402  (the rule's code, moved unchanged)

DATA = ROOT / "data" / "business_d"
CONTROLS = ["price", "promo_acv", "distribution_acv", "holiday", "temperature"]
THRESHOLD = anomalies.THRESHOLD


def detect(df: pd.DataFrame, threshold: float = THRESHOLD) -> dict:
    """The rule with this module's CONTROLS, read at call time (business E's
    script sets them)."""
    return anomalies.detect(df, CONTROLS, threshold)


def main() -> None:
    df = pd.read_csv(DATA / "weekly.csv")
    out = detect(df)
    out["data"] = "data/business_d/weekly.csv"
    out["written_by"] = "scripts/business_d_anomalies.py"
    (DATA / "anomaly_check.json").write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8",
                                             newline="\n")
    print(json.dumps({k: out[k] for k in ("flagged_geo_weeks", "events", "largest_unflagged_abs_z",
                                          "geo_weeks_above_4")}, indent=1))


if __name__ == "__main__":
    main()
