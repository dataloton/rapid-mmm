"""Regenerate the synthetic example files in data/.

Every number here is made up for demonstration. The script is deterministic
(fixed seed), so running it again reproduces the committed files exactly:

    python scripts/generate_synthetic_data.py
"""

from __future__ import annotations

import csv
import json
import math
import random
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "data"
SEED = 7
N_DRAWS = 200

# Point-estimate response curves: (spend, incremental revenue).
CURVES = {
    "search": [(50_000, 220_000), (100_000, 350_000), (150_000, 430_000), (200_000, 470_000)],
    "social": [(40_000, 95_000), (80_000, 160_000), (120_000, 205_000), (160_000, 230_000)],
    "tv": [(100_000, 150_000), (200_000, 240_000), (300_000, 290_000), (400_000, 315_000)],
}
CURRENT_SPEND = {"search": 100_000, "social": 80_000, "tv": 200_000}

# Posterior spread: sigma = uncertainty in the curve's level, tau = in its
# shape (how fast it saturates). TV is the least certain, search the most.
SPREAD = {"search": (0.10, 0.05), "social": (0.25, 0.10), "tv": (0.35, 0.15)}

# Illustrative synergy: TV raising branded search response.
INTERACTIONS = [("tv", "search", 30_000)]

TOTAL_REVENUE = 2_500_000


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


def main() -> None:
    rng = random.Random(SEED)
    OUT.mkdir(exist_ok=True)

    media_total = sum(interpolate(CURVES[c], CURRENT_SPEND[c]) for c in CURVES)
    synergy_total = sum(lift for *_, lift in INTERACTIONS)
    (OUT / "model_info.json").write_text(json.dumps({
        "model_name": "sample-meridian-mmm",
        "outcome": "revenue",
        "currency": "USD",
        "period": "2026-01-01/2026-06-30",
        "total_outcome": TOTAL_REVENUE,
        "baseline_outcome": TOTAL_REVENUE - media_total - synergy_total,
        "ci_level": 0.9,
        "notes": {"data": "synthetic, for demonstration only"},
    }, indent=2) + "\n", encoding="utf-8")

    with (OUT / "channel_summary.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["channel", "spend", "incremental_outcome", "roi", "mroi"])
        for c, pts in CURVES.items():
            s = CURRENT_SPEND[c]
            inc = interpolate(pts, s)
            mroi = (interpolate(pts, s * 1.01) - inc) / (s * 0.01)
            w.writerow([c, s, round(inc), round(inc / s, 4), round(mroi, 4)])

    with (OUT / "response_curves.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["channel", "spend", "incremental_outcome"])
        for c, pts in CURVES.items():
            for s, y in pts:
                w.writerow([c, s, y])

    with (OUT / "response_curve_draws.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["channel", "draw", "spend", "incremental_outcome"])
        for c, pts in CURVES.items():
            sigma, tau = SPREAD[c]
            cur = CURRENT_SPEND[c]
            for d in range(N_DRAWS):
                level = math.exp(rng.gauss(-sigma**2 / 2, sigma))  # mean 1
                shape = rng.gauss(0, tau)
                for s, y in pts:
                    w.writerow([c, d, s, round(y * level * (s / cur) ** shape, 2)])

    with (OUT / "interactions.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["channel_a", "channel_b", "lift"])
        for a, b, lift in INTERACTIONS:
            w.writerow([a, b, lift])

    print(f"Wrote synthetic MMM outputs to {OUT}")


if __name__ == "__main__":
    main()
