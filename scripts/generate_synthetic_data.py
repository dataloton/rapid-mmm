"""Regenerate the synthetic example models in data/.

Every number here is made up for demonstration. The script is deterministic
(fixed seeds), so running it again reproduces the committed files exactly:

    python scripts/generate_synthetic_data.py

It writes two models of the same (made-up) business, as if fitted with two
different tools, plus data/models.json listing them:

- data/meridian_sample/   in the format rapid-mmm-export writes for Meridian
- data/pymc_sample/       in the format rapid-mmm-export-pymc writes

They roughly agree on search and social and disagree on TV, so
compare_models has something to show.
"""

from __future__ import annotations

import csv
import json
import math
import random
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
N_DRAWS = 200
TOTAL_REVENUE = 2_500_000
CURRENT_SPEND = {"search": 100_000, "social": 80_000, "tv": 200_000}
PERIOD = "2026-01-01/2026-06-30"
HOLDOUT_WINDOW = {"dates": [["2026-05-04", "2026-06-29"]]}

# ------------------------------------------------------------ model one

MERIDIAN = {
    "folder": "meridian_sample",
    "seed": 7,
    "model_name": "sample-meridian-mmm",
    "engine": "synthetic (Google Meridian export format)",
    # Point-estimate response curves: (spend, incremental revenue).
    "curves": {
        "search": [(50_000, 220_000), (100_000, 350_000), (150_000, 430_000),
                   (200_000, 470_000)],
        "social": [(40_000, 95_000), (80_000, 160_000), (120_000, 205_000),
                   (160_000, 230_000)],
        "tv": [(100_000, 150_000), (200_000, 240_000), (300_000, 290_000),
               (400_000, 315_000)],
    },
    # Posterior spread: sigma = uncertainty in the curve's level, tau = in its
    # shape (how fast it saturates).
    "spread": {"search": (0.10, 0.05), "social": (0.25, 0.10), "tv": (0.25, 0.15)},
    # Illustrative synergy: TV raising branded search response.
    "interactions": [("tv", "search", 30_000)],
    # Made-up fit diagnostics, in the format meridian_export.extract_health()
    # writes: chains converged, the holdout fits well, and Meridian's review
    # flags TV's ROI as uncertain, so the verdict is "Usable with caution".
    "health": {
        "source": "synthetic (format of Google Meridian's ModelReviewer)",
        "status": "REVIEW",
        "summary": "Passed with reviews: review the flagged checks.",
        "health_score": 82.0,
        "max_r_hat": 1.04,
        "max_r_hat_parameter": "beta_m",
        "holdout_window": HOLDOUT_WINDOW,
        "fit": {"national": {
            "all": {"r_squared": 0.91, "mape": 0.061, "wmape": 0.058},
            "train": {"r_squared": 0.93, "mape": 0.055, "wmape": 0.052},
            "test": {"r_squared": 0.84, "mape": 0.087, "wmape": 0.083},
        }},
        "checks": [
            {"name": "Convergence", "status": "PASS",
             "message": "The model has converged.", "channels": []},
            {"name": "Baseline", "status": "PASS", "message": "Baseline is plausible.",
             "channels": []},
            {"name": "Posterior predictive check", "status": "PASS",
             "message": "Observed outcome is consistent with the model.", "channels": []},
            {"name": "Goodness of fit", "status": "PASS",
             "message": "R-squared and MAPE are reasonable.", "channels": []},
            {"name": "High variance", "status": "REVIEW",
             "message": "TV's ROI posterior is wide; consider an experiment to narrow it.",
             "channels": ["tv"]},
        ],
        "channel_warnings": {"tv": ["High variance: its ROI is very uncertain."]},
    },
    # A made-up lift test used as search's ROI prior.
    "calibration": {
        "method": "Lift-test ROI priors built with Meridian's CalibrationBuilder",
        "channels": {"search": [{
            "experiment_roi": 3.3, "standard_error": 0.45, "start_date": "2026-03-02",
            "end_date": "2026-04-12", "total_spend": 40_000.0, "kpi_type": "revenue"}]},
    },
}

# ------------------------------------------------------------ model two

PYMC = {
    "folder": "pymc_sample",
    "seed": 11,
    "model_name": "sample-pymc-mmm",
    "engine": "synthetic (PyMC-Marketing export format)",
    # Close to the Meridian sample on search and social; much more positive
    # on TV, which this model sees as far from saturated.
    "curves": {
        "search": [(50_000, 215_000), (100_000, 340_000), (150_000, 418_000),
                   (200_000, 458_000)],
        "social": [(40_000, 100_000), (80_000, 168_000), (120_000, 212_000),
                   (160_000, 236_000)],
        "tv": [(100_000, 320_000), (200_000, 560_000), (300_000, 760_000),
               (400_000, 880_000)],
    },
    "spread": {"search": (0.12, 0.05), "social": (0.20, 0.08), "tv": (0.12, 0.06)},
    "interactions": [],
    # Made-up diagnostics in the format pymc_export.extract_health() writes.
    "health": {
        "source": "synthetic (format of rapid-mmm's PyMC-Marketing checks)",
        "status": "PASS",
        "summary": "All checks passed.",
        "max_r_hat": 1.01,
        "max_r_hat_parameter": "saturation_beta",
        "divergences": 0,
        "holdout_window": HOLDOUT_WINDOW,
        "fit": {"national": {
            "all": {"r_squared": 0.93, "mape": 0.052, "wmape": 0.05},
            "train": {"r_squared": 0.94, "mape": 0.049, "wmape": 0.047},
            "test": {"r_squared": 0.86, "mape": 0.079, "wmape": 0.076},
        }},
        "checks": [
            {"name": "Convergence", "status": "PASS",
             "message": "Max R-hat is 1.01 (below 1.2).", "channels": []},
            {"name": "Divergences", "status": "PASS",
             "message": "No divergent transitions.", "channels": []},
            {"name": "Goodness of fit", "status": "PASS",
             "message": "Holdout R² 0.86, MAPE 7.9%.", "channels": []},
        ],
        "channel_warnings": {},
    },
    "calibration": {"method": "Lift tests added with add_lift_test_measurements",
                    "channels": {}},
}


def interpolate(points, spend):
    if spend <= 0:
        return 0.0
    if spend >= points[-1][0]:
        return points[-1][1]
    prev = (0.0, 0.0)
    for x, y in points:
        if spend <= x:
            x0, y0 = prev
            return y0 + (y - y0) * (spend - x0) / (x - x0)
        prev = (x, y)
    raise AssertionError


def _writer(path: Path):
    f = path.open("w", newline="", encoding="utf-8")
    return f, csv.writer(f, lineterminator="\n")


def write_model(m: dict) -> Path:
    rng = random.Random(m["seed"])
    out = DATA / m["folder"]
    out.mkdir(parents=True, exist_ok=True)
    curves = m["curves"]

    media_total = sum(interpolate(curves[c], CURRENT_SPEND[c]) for c in curves)
    synergy_total = sum(lift for *_, lift in m["interactions"])
    (out / "model_info.json").write_text(json.dumps({
        "model_name": m["model_name"],
        "engine": m["engine"],
        "outcome": "revenue",
        "currency": "USD",
        "period": PERIOD,
        "total_outcome": TOTAL_REVENUE,
        "baseline_outcome": TOTAL_REVENUE - media_total - synergy_total,
        "ci_level": 0.9,
        "health": m["health"],
        "calibration": m["calibration"],
        "notes": {"data": "synthetic, for demonstration only"},
    }, indent=2) + "\n", encoding="utf-8")

    f, w = _writer(out / "channel_summary.csv")
    with f:
        w.writerow(["channel", "spend", "incremental_outcome", "roi", "mroi"])
        for c, pts in curves.items():
            s = CURRENT_SPEND[c]
            inc = interpolate(pts, s)
            mroi = (interpolate(pts, s * 1.01) - inc) / (s * 0.01)
            w.writerow([c, s, round(inc), round(inc / s, 4), round(mroi, 4)])

    f, w = _writer(out / "response_curves.csv")
    with f:
        w.writerow(["channel", "spend", "incremental_outcome"])
        for c, pts in curves.items():
            for s, y in pts:
                w.writerow([c, s, y])

    f, w = _writer(out / "response_curve_draws.csv")
    with f:
        w.writerow(["channel", "draw", "spend", "incremental_outcome"])
        for c, pts in curves.items():
            sigma, tau = m["spread"][c]
            cur = CURRENT_SPEND[c]
            for d in range(N_DRAWS):
                level = math.exp(rng.gauss(-sigma**2 / 2, sigma))  # mean 1
                shape = rng.gauss(0, tau)
                for s, y in pts:
                    w.writerow([c, d, s, round(y * level * (s / cur) ** shape, 2)])

    inter = out / "interactions.csv"
    if m["interactions"]:
        f, w = _writer(inter)
        with f:
            w.writerow(["channel_a", "channel_b", "lift"])
            for a, b, lift in m["interactions"]:
                w.writerow([a, b, lift])
    elif inter.exists():
        inter.unlink()
    return out


def main() -> None:
    for m in (MERIDIAN, PYMC):
        print(f"Wrote {write_model(m)}")
    (DATA / "models.json").write_text(json.dumps(
        {"meridian": MERIDIAN["folder"], "pymc": PYMC["folder"]}, indent=2) + "\n",
        encoding="utf-8")
    print(f"Wrote {DATA / 'models.json'}")


if __name__ == "__main__":
    main()
