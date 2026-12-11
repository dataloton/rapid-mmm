"""What business E's TV spend moves with, beyond what Meridian's baseline
and geo intercepts take (no refit). Writes data/business_e/tv_diagnosis.json.

Usage: python scripts/business_e_tv_diagnosis.py [OUT_JSON]

TV is adstocked the way the Meridian fit estimated it (geometric, alpha
0.76, max_lag 12, weights normalised). Every series is then residualised
on what Meridian's baseline can absorb: geo intercepts plus a national
13-knot piecewise-linear time basis (its ``knots: 13``). What is left of
TV is the variation that identifies its effect; a series that moves with
that residual can lend its effect to TV unless the model holds it.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "business_e"
ALPHA, MAX_LAG, KNOTS = 0.76, 12, 13
# Meridian's controls in configs/meridian.json, then series it doesn't hold.
IN_MODEL = ["price", "discount", "feature_share", "display_share", "osa", "distribution",
            "competitor_spend", "competitor_promo", "temperature", "holiday", "app_penetration",
            "organic_search_clicks"]
NOT_IN_MODEL = ["promo_share", "brand_awareness", "brand_consideration", "branded_search_volume",
                "referral_clicks", "inflation", "unemployment"]
OTHER_MEDIA = ["olv_spend", "streaming_video_spend", "social_spend", "search_spend", "pmax_spend",
               "display_programmatic_spend", "radio_print_spend", "ooh_dooh_spend", "crm_spend"]
# TV's slope on log revenue (both residualised) as groups are held with it.
GROUPS = {"price": ["price"],
          "promotion (discount, feature, display, holiday)": ["discount", "feature_share",
                                                              "display_share", "holiday"],
          "other media (adstocked)": [f"{c}_adstock" for c in OTHER_MEDIA],
          "Meridian's controls and other media": IN_MODEL + [f"{c}_adstock" for c in OTHER_MEDIA],
          "brand series (not in the model)": ["brand_awareness", "brand_consideration",
                                              "branded_search_volume"]}


def adstock(x: np.ndarray, alpha: float = ALPHA, max_lag: int = MAX_LAG) -> np.ndarray:
    w = alpha ** np.arange(max_lag + 1)
    w /= w.sum()
    return np.array([sum(w[k] * x[t - k] for k in range(max_lag + 1) if t - k >= 0)
                     for t in range(len(x))])


def knot_basis(n: int, knots: int = KNOTS) -> np.ndarray:
    """Piecewise-linear interpolation weights between evenly spaced knots,
    as Meridian's time effects."""
    pos = np.linspace(0, n - 1, knots)
    t = np.arange(n)[:, None]
    gap = pos[1] - pos[0]
    return np.clip(1 - np.abs(t - pos[None, :]) / gap, 0, None)


def main(out: Path) -> dict:
    w = pd.read_csv(DATA / "weekly.csv").sort_values(["geo", "date"]).reset_index(drop=True)
    geos, dates = sorted(w.geo.unique()), sorted(w.date.unique())
    n = len(dates)
    w["tv_adstock"] = np.concatenate([adstock(w.loc[w.geo == g, "tv_spend"].to_numpy(float))
                                      for g in geos])
    w["log_revenue"] = np.log(w.revenue)
    for c in OTHER_MEDIA:
        w[f"{c}_adstock"] = np.concatenate([adstock(w.loc[w.geo == g, c].to_numpy(float))
                                            for g in geos])
    basis = knot_basis(n)
    X = np.hstack([np.kron(np.eye(len(geos)), np.ones((n, 1))),        # geo intercepts
                   np.tile(basis, (len(geos), 1))[:, 1:]])             # national knots
    beta_proj = np.linalg.pinv(X)

    def resid(col: str) -> np.ndarray:
        y = w[col].to_numpy(float)
        return y - X @ (beta_proj @ y)

    tv = w["tv_adstock"].to_numpy(float)
    tv_r = resid("tv_adstock")
    left = float(tv_r.var() / (tv - tv.mean()).var())

    def corr(col: str) -> float:
        r = resid(col)
        return round(float(np.corrcoef(tv_r, r)[0, 1]), 3) if r.std() > 0 else None

    y_r = resid("log_revenue")

    def tv_slope(cols: list[str]) -> float:
        Z = np.column_stack([tv_r] + [resid(c) for c in cols])
        return float(np.linalg.lstsq(Z, y_r, rcond=None)[0][0])

    alone = tv_slope([])
    held = {g: round(tv_slope(cols) / alone, 3) for g, cols in GROUPS.items()}

    weekly_nat = w.groupby("date").agg(tv=("tv_spend", "sum"), revenue=("revenue", "sum"))
    on = weekly_nat.tv > 0.05 * weekly_nat.tv.max()
    result = {
        "note": "Business E TV diagnosis (no refit): correlations with TV's adstock after geo "
                "intercepts and a national 13-knot baseline are removed from both series.",
        "adstock": {"alpha": ALPHA, "max_lag": MAX_LAG, "source": "the Meridian fit's TV carryover mean"},
        "tv_variance_left_after_baseline": round(left, 3),
        "national_on_air_share": round(float(on.mean()), 3),
        "national_revenue_on_off_ratio": round(float(weekly_nat.revenue[on].mean()
                                                     / weekly_nat.revenue[~on].mean()), 3)
        if (~on).any() else None,
        "log_revenue": corr("log_revenue"),
        "in_model": {c: corr(c) for c in IN_MODEL},
        "not_in_model": {c: corr(c) for c in NOT_IN_MODEL},
        "other_media": {c: corr(f"{c}_adstock") for c in OTHER_MEDIA},
        "tv_slope_held_over_alone": held,
    }
    out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")
    return result


if __name__ == "__main__":
    print(json.dumps(main(Path(sys.argv[1]) if len(sys.argv) > 1
                          else DATA / "tv_diagnosis.json"), indent=2))
