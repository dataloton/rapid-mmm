"""Business F: a synthetic business built the way a well-run media plan looks.

Channels are flighted independently in each region, at different times, with
many spend levels, so the data can tell them apart. No mediator in the
controls, no channel that follows demand, flights not timed to the high season.
True returns are planted and measured by switching each channel off.

    python generate_business_f.py OUT_DIR
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

SEED = 20261215
WEEKS = 156
START = np.datetime64("2023-01-02")
GEOS = {  # name: relative size
    "on_toronto": 2.2, "on_ottawa": 0.9, "on_hamilton": 0.7, "qc_montreal": 1.8,
    "qc_quebec_city": 0.7, "bc_vancouver": 1.5, "bc_victoria": 0.5, "ab_calgary": 1.0,
    "ab_edmonton": 0.9, "mb_winnipeg": 0.7, "sk_regina": 0.5, "ns_halifax": 0.6,
}
# channel: (target switch-off ROI, adstock decay, saturation half-point as a multiple
#           of the channel's mean on-air spend, base on-air spend per unit of geo size,
#           mean flight length, mean gap)
CHANNELS = {
    "tv":     (2.6, 0.55, 0.9, 14000.0, 5, 5),
    "olv":    (1.9, 0.35, 0.8, 6000.0, 4, 4),
    "search": (3.4, 0.10, 1.0, 5000.0, 0, 0),   # always on, level varies
    "social": (1.6, 0.25, 0.8, 5000.0, 4, 3),
}
L_MAX = 13
BASE_PER_SIZE = 300000.0
NOISE_SD = 0.035


def flights(rng, weeks, mean_on, mean_off):
    on = np.zeros(weeks)
    t = int(rng.integers(0, mean_off + 3))
    while t < weeks:
        length = max(2, int(rng.poisson(mean_on)))
        level = float(rng.choice([0.35, 0.6, 1.0, 1.5, 2.2, 3.0]))
        on[t:t + length] = level * rng.uniform(0.9, 1.1, size=len(on[t:t + length]))
        t += length + max(2, int(rng.poisson(mean_off)))
    return on


def adstock(x, decay):
    w = decay ** np.arange(L_MAX)
    w = w / w.sum()
    out = np.zeros_like(x)
    for lag in range(L_MAX):
        out[lag:] += w[lag] * x[: len(x) - lag]
    return out


def logistic_sat(x, half):
    lam = np.log(3.0) / half          # value 0.5 at x = half
    return (1 - np.exp(-lam * x)) / (1 + np.exp(-lam * x))


def main(out: Path) -> None:
    rng = np.random.default_rng(SEED)
    out.mkdir(parents=True, exist_ok=True)
    t = np.arange(WEEKS)
    dates = START + 7 * t
    season = 1 + 0.10 * np.sin(2 * np.pi * t / 52.18) + 0.04 * np.cos(4 * np.pi * t / 52.18)
    holiday = np.zeros(WEEKS)
    for year in range(3):
        holiday[year * 52 + 46: year * 52 + 51] = 1.0          # late Nov to Dec
    rows, spend, effect_shape = [], {}, {}
    for g, size in GEOS.items():
        price = 4.0 + 0.25 * np.sin(2 * np.pi * (t + rng.integers(0, 52)) / 26) \
            + rng.normal(0, 0.08, WEEKS)
        base = BASE_PER_SIZE * size * season * (1 + 0.12 * holiday) * (4.0 / price) ** 1.1
        for c, (_, decay, half_mult, base_spend, mon, moff) in CHANNELS.items():
            if c == "search":
                lvl = np.exp(rng.normal(0, 0.35, WEEKS))
                bursts = flights(rng, WEEKS, 3, 6)
                s = base_spend * size * lvl * (0.6 + 0.6 * (bursts > 0) * bursts)
            else:
                s = base_spend * size * flights(rng, WEEKS, mon, moff)
            spend[(g, c)] = np.round(s, 2)
            mean_on = s[s > 0].mean()
            effect_shape[(g, c)] = logistic_sat(adstock(s, decay), half_mult * mean_on)
        rows.append((g, size, price, base))
    # Scale each channel's effect so its switch-off ROI over the 156 weeks is the target.
    beta = {}
    for c, (roi, *_rest) in CHANNELS.items():
        contrib = sum((BASE_PER_SIZE * size * effect_shape[(g, c)]).sum() for g, size in GEOS.items())
        cost = sum(spend[(g, c)].sum() for g in GEOS)
        beta[c] = roi * cost / contrib
    lines = ["date,geo,revenue,tv_spend,olv_spend,search_spend,social_spend,price,holiday"]
    truth_contrib = {c: 0.0 for c in CHANNELS}
    total_rev = 0.0
    for g, size, price, base in rows:
        media = np.zeros(WEEKS)
        for c in CHANNELS:
            part = beta[c] * BASE_PER_SIZE * size * effect_shape[(g, c)]
            truth_contrib[c] += part.sum()
            media += part
        noise = np.exp(rng.normal(0, NOISE_SD, WEEKS))
        rev = (base + media) * noise
        total_rev += rev.sum()
        for i in range(WEEKS):
            lines.append(f"{dates[i]},{g},{rev[i]:.2f},"
                         + ",".join(f"{spend[(g, c)][i]:.2f}" for c in CHANNELS)
                         + f",{price[i]:.3f},{int(holiday[i])}")
    (out / "weekly.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")
    cost = {c: sum(spend[(g, c)].sum() for g in GEOS) for c in CHANNELS}
    truth = {
        "note": "Business F: planted switch-off ROI (revenue lost if the channel is off for all "
                "156 weeks, over its spend). The noise multiplies base and media together, so the "
                "measured contribution in the data matches these in expectation.",
        "seed": SEED,
        "roi_switch_off": {c: round(truth_contrib[c] / cost[c], 4) for c in CHANNELS},
        "spend": {c: round(cost[c], 2) for c in CHANNELS},
        "media_share_of_revenue": round(sum(truth_contrib.values()) / total_rev, 4),
        "adstock_decay": {c: v[1] for c, v in CHANNELS.items()},
        "design": "independent flights per region and channel; search always on with varying "
                  "level; no mediator; flights not timed to the season",
    }
    (out / "truth.json").write_text(json.dumps(truth, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(truth, indent=2))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
