"""Synthetic weekly data and a fit config shared by the real-fit tests."""

import csv
import datetime
import math
import random

CHANNELS = ("tv", "search", "social")
WEEKS = 52
GEOS = (("east", 1.0), ("west", 0.8))


def write_weekly_csv(path):
    rng = random.Random(0)
    start = datetime.date(2025, 1, 6)
    rows = []
    for geo, size in GEOS:
        for w in range(WEEKS):
            season = 1 + 0.2 * math.sin(2 * math.pi * w / 52)
            spend = {c: base * size * season * rng.uniform(0.6, 1.4)
                     for c, base in (("tv", 8000), ("search", 4000), ("social", 3000))}
            price = rng.uniform(0.9, 1.1)
            revenue = (120_000 * size * season / price
                       + 2.5 * spend["search"] ** 0.95 + 1.2 * spend["tv"] ** 0.9
                       + 1.5 * spend["social"] ** 0.9) * rng.uniform(0.95, 1.05)
            rows.append({"week": (start + datetime.timedelta(weeks=w)).isoformat(),
                         "region": geo, "price_index": round(price, 4),
                         "revenue": round(revenue, 2),
                         **{f"{c}_spend": round(spend[c], 2) for c in CHANNELS}})
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    return start


def config_for(csv_path, start):
    holdout_from = start + datetime.timedelta(weeks=WEEKS - 8)
    holdout_to = start + datetime.timedelta(weeks=WEEKS - 1)
    return {
        "csv_path": str(csv_path),
        "date_column": "week",
        "target_column": "revenue",
        "geo_column": "region",
        "channel_columns": {f"{c}_spend": c for c in CHANNELS},
        "control_columns": ["price_index"],
        "model_spec": {"adstock": "geometric", "l_max": 4, "saturation": "logistic"},
        "sampling": {"chains": 2, "draws": 60, "tune": 60, "cores": 1, "seed": 1},
        "holdout": {"dates": [[holdout_from.isoformat(), holdout_to.isoformat()]]},
        "calibration": [{"channel": "search", "geo": "east", "x": 4000, "delta_x": 1000,
                         "delta_y": 2400, "sigma": 300,
                         "start_date": "2025-06-02", "end_date": "2025-07-13"}],
    }


def perturb_holdout(csv_path, start, date_col="week", target="revenue"):
    """Change the outcome of every row dated on or after ``start`` (the held-out
    weeks) to revenue * 1.5 + 25,000, for the leakage tests: a model that
    keeps the holdout out of its fit predicts those weeks the same way."""
    with open(csv_path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    n = 0
    for r in rows:
        if r[date_col] >= start:
            r[target] = str(round(float(r[target]) * 1.5 + 25_000, 2))
            n += 1
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    return n
