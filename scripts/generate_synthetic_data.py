"""Regenerate the synthetic example models in data/.

Every number here is made up for demonstration. The script is deterministic
(fixed seeds), so running it again reproduces the committed files exactly:

    python scripts/generate_synthetic_data.py

It writes three models of the same (made-up) business, as if fitted with
three different tools, plus data/models.json listing them:

- data/meridian_sample/   in the format rapid-mmm-export writes for Meridian
- data/pymc_sample/       in the format rapid-mmm-export-pymc writes
- data/robyn_sample/      in the format rapid-mmm-export-robyn writes

Each gets a holdout_predictions.csv (weekly national actual vs predicted over
the shared holdout window), and its holdout fit metrics are computed from it.

And two kinds of evidence that aren't MMMs, also listed in models.json:

- data/arima_sample/      a no-media forecast benchmark, in the format
                          rapid-mmm-benchmark-arima writes. All three MMMs
                          beat it on the holdout weeks.
- data/mta_sample/        multi-touch attribution, imported with
                          rapid-mmm-import-mta from the synthetic paths in
                          data/mta_paths_sample.csv (with
                          data/mta_spend_sample.csv and
                          data/mta_mapping_sample.json). As MTA usually
                          does, it over-credits search, under-credits social
                          and has no TV.

All three roughly agree on search and social. On TV, Meridian and Robyn
see a channel close to saturation and PyMC one far from it, so
compare_models has a three-way story: two engines against one.
"""

from __future__ import annotations

import csv
import json
import math
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from rapid_mmm import arima_benchmark, mta  # noqa: E402
from rapid_mmm import meridian_export, robyn_export  # noqa: E402  (stdlib at import)
from rapid_mmm.export_common import fit_stats  # noqa: E402
from rapid_mmm.results import interpolate  # noqa: E402  (PCHIP, as the server reads)

DATA = Path(__file__).resolve().parent.parent / "data"
N_DRAWS = 200
TOTAL_REVENUE = 2_500_000
CURRENT_SPEND = {"search": 100_000, "social": 80_000, "tv": 200_000}
PERIOD = "2026-01-01/2026-06-30"
HOLDOUT_WINDOW = {"dates": [["2026-05-04", "2026-06-29"]]}
# Weekly dates (Mondays) and a made-up national weekly revenue series: a
# rise into summer with promotion-driven swings, so the holdout weeks vary
# enough for R² to mean something.
WEEKS = [f"2026-{m:02d}-{d:02d}" for m, d in (
    (1, 5), (1, 12), (1, 19), (1, 26), (2, 2), (2, 9), (2, 16), (2, 23), (3, 2), (3, 9),
    (3, 16), (3, 23), (3, 30), (4, 6), (4, 13), (4, 20), (4, 27), (5, 4), (5, 11),
    (5, 18), (5, 25), (6, 1), (6, 8), (6, 15), (6, 22), (6, 29))]
N_TRAIN = WEEKS.index(HOLDOUT_WINDOW["dates"][0][0])
# Robyn reports only its test split (the second half of the holdout) as the
# holdout, because its search uses the first half: where that starts.
# The final model is picked by error_score, the exporter's default rule.
ROBYN_PICK = {"selection_rule": "lowest Robyn error_score among the cluster representatives"}
_, ROBYN_TEST_START = robyn_export.robyn_split(len(WEEKS), N_TRAIN / len(WEEKS))
ROBYN_TEST_WINDOW = {"dates": [[WEEKS[ROBYN_TEST_START], WEEKS[-1]]]}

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
        "holdout_leak": meridian_export.HOLDOUT_LEAK,
        "fit": {"national": {
            "all": {"r_squared": 0.91, "mape": 0.061, "wmape": 0.058},
            "train": {"r_squared": 0.93, "mape": 0.055, "wmape": 0.052},
            # test: recomputed from holdout_predictions.csv when written
            "test": {"r_squared": 0.82, "mape": 0.087, "wmape": 0.076},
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
            # test: recomputed from holdout_predictions.csv when written
            "test": {"r_squared": 0.86, "mape": 0.079, "wmape": 0.081},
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


# ---------------------------------------------------------- model three

ROBYN = {
    "folder": "robyn_sample",
    "seed": 23,
    "model_name": "sample-robyn-mmm",
    "engine": "synthetic (Robyn export format)",
    # Agrees with both on search and social; sides with Meridian on TV.
    "curves": {
        "search": [(50_000, 225_000), (100_000, 355_000), (150_000, 440_000),
                   (200_000, 480_000)],
        "social": [(40_000, 90_000), (80_000, 155_000), (120_000, 198_000),
                   (160_000, 222_000)],
        "tv": [(100_000, 170_000), (200_000, 260_000), (300_000, 305_000),
               (400_000, 325_000)],
    },
    "spread": {"search": (0.08, 0.04), "social": (0.15, 0.06), "tv": (0.18, 0.10)},
    "n_draws": 15,
    "uncertainty_kind": "model_selection",
    "interactions": [],
    # Made-up diagnostics in the format robyn_export.extract_health() writes.
    "health": {
        "source": "synthetic (format of rapid-mmm's Robyn checks)",
        "status": "REVIEW",
        "summary": "Passed with reviews: review the flagged checks.",
        "holdout_window": ROBYN_TEST_WINDOW,
        "configured_holdout": HOLDOUT_WINDOW,
        "holdout_leak": robyn_export.holdout_leak(ROBYN_PICK),
        "fit": {"national": {
            "all": {"r_squared": 0.92, "mape": 0.058, "wmape": 0.055},
            "train": {"r_squared": 0.93, "mape": 0.054, "wmape": 0.051},
            # test: recomputed from holdout_predictions.csv when written
            "test": {"r_squared": 0.87, "mape": 0.083, "wmape": 0.079},
        }},
        "checks": [
            {"name": "Convergence", "status": "PASS",
             "message": "Robyn's Nevergrad search converged on every objective."},
            # message: filled in from holdout_predictions.csv when written
            {"name": "Goodness of fit", "status": "REVIEW", "message": ""},
            {"name": "Decomposition (DECOMP.RSSD)", "status": "PASS",
             "message": "DECOMP.RSSD 0.12: effect shares stay close to spend shares."},
            {"name": "Model-selection spread", "status": "PASS",
             "message": "15 Pareto-optimal models in the selected cluster give the range "
                        "(model-selection spread, not a posterior)."},
            {"name": "Calibration", "status": "PASS",
             "message": "The selected model matches the lift tests within 9%."},
        ],
        "channel_warnings": {},
        "robyn": {"select_model": "3_141_2", "cluster_models": 15, "nrmse_train": 0.071,
                  "decomp.rssd": 0.12, "mape": 0.09},
    },
    "calibration": {
        "method": "Lift tests given to Robyn's calibration_input",
        "kind": "objective",
        "channels": {"search": [{
            "delta_x": 40_000.0, "delta_y": 132_000.0, "sigma": 18_000.0,
            "experiment_roi": 3.3, "standard_error": 0.45, "input": "lift",
            "start_date": "2026-03-02", "end_date": "2026-04-12",
            "robyn": {"liftAbs": 132_000.0, "spend": 40_000.0, "confidence": 0.99},
            "model_lift": 120_500.0}]},
    },
}


def _writer(path: Path):
    f = path.open("w", newline="", encoding="utf-8")
    return f, csv.writer(f, lineterminator="\n")


def write_model(m: dict) -> Path:
    rng = random.Random(m["seed"])
    out = DATA / m["folder"]
    out.mkdir(parents=True, exist_ok=True)
    curves = m["curves"]

    hold = holdout_predictions(m["seed"], m["health"]["fit"]["national"]["test"]["mape"])
    window = m["health"]["holdout_window"]["dates"][0]
    hold = [r for r in hold if window[0] <= r["date"] <= window[1]]
    test = fit_stats([r["actual"] for r in hold], [r["predicted"] for r in hold])
    m["health"]["fit"]["national"]["test"] = test
    if "configured_holdout" in m["health"]:   # Robyn: the message from the numbers
        good = next(c for c in m["health"]["checks"] if c["name"] == "Goodness of fit")
        first = m["health"]["configured_holdout"]["dates"][0][0]
        searched = sum(first <= d < window[0] for d in WEEKS)
        good["message"] = (
            f"Holdout R² {test['r_squared']:.2f}, MAPE {test['mape']:.1%} on the "
            f"{len(hold)} test weeks ({window[0]} to {window[1]}); NRMSE train 0.071. "
            f"Robyn's search used the first {searched} held-out weeks (validation), so only "
            f"the last {len(hold)} are reported. " + m["health"]["holdout_leak"])
    f, w = _writer(out / "holdout_predictions.csv")
    with f:
        w.writerow(["date", "actual", "predicted"])
        for r in hold:
            w.writerow([r["date"], r["actual"], r["predicted"]])

    media_total = sum(interpolate(tuple(curves[c]), CURRENT_SPEND[c]) for c in curves)
    synergy_total = sum(lift for *_, lift in m["interactions"])
    (out / "model_info.json").write_text(json.dumps({
        "model_name": m["model_name"],
        "engine": m["engine"],
        "outcome": "revenue",
        "currency": "USD",
        "period": PERIOD,
        "total_outcome": TOTAL_REVENUE,
        "baseline_outcome": TOTAL_REVENUE - media_total - synergy_total,
        **({"ci_level": 0.9} if m.get("uncertainty_kind", "posterior") == "posterior"
           else {"uncertainty_kind": m["uncertainty_kind"]}),
        "interpolation": "pchip",
        "health": m["health"],
        "calibration": m["calibration"],
        "notes": {"data": "synthetic, for demonstration only"},
    }, indent=2) + "\n", encoding="utf-8")

    f, w = _writer(out / "channel_summary.csv")
    with f:
        w.writerow(["channel", "spend", "incremental_outcome", "roi", "mroi"])
        for c, pts in curves.items():
            s = CURRENT_SPEND[c]
            inc = interpolate(tuple(pts), s)
            mroi = (interpolate(tuple(pts), s * 1.01) - inc) / (s * 0.01)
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
            for d in range(m.get("n_draws", N_DRAWS)):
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


# ------------------------------------------------------ weekly series

def weekly_actuals() -> list[float]:
    rng = random.Random(3)
    return [round(80_000 * (1 + 0.3 * i / (len(WEEKS) - 1)) * (1 + 0.35 * math.sin(i * 1.3))
                  * rng.uniform(0.97, 1.03), 2)
            for i in range(len(WEEKS))]


def _errors(seed: int, n: int, mape: float) -> list[float]:
    """n relative errors whose mean absolute value is exactly `mape`."""
    rng = random.Random(seed)
    z = [rng.gauss(0, 1) for _ in range(n)]
    k = mape / (sum(abs(v) for v in z) / n)
    return [v * k for v in z]


def holdout_predictions(seed: int, mape: float) -> list[dict]:
    """An MMM's holdout weeks: predicted = actual × (1 + error), with errors
    scaled to the model's stated holdout MAPE."""
    actual = weekly_actuals()[N_TRAIN:]
    e = _errors(seed + 100, len(actual), mape)
    return [{"date": d, "actual": a, "predicted": round(a * (1 + x), 2)}
            for d, a, x in zip(WEEKS[N_TRAIN:], actual, e)]


# ----------------------------------------------------- ARIMA benchmark

def _forecast(seed: int, train_mape: float, test_mape: float, width: float) -> dict:
    y = weekly_actuals()
    e_tr = _errors(seed, N_TRAIN - 1, train_mape)
    e_te = _errors(seed + 1, len(y) - N_TRAIN, test_mape)
    fc = [round(a * (1 + x), 2) for a, x in zip(y[N_TRAIN:], e_te)]
    half = [f * 1.645 * width * math.sqrt(1 + h / 2) for h, f in enumerate(fc)]
    return {"train_fitted": [a * (1 + x) for a, x in zip(y[1:N_TRAIN], e_tr)],
            "forecast": fc, "lower": [round(f - h, 2) for f, h in zip(fc, half)],
            "upper": [round(f + h, 2) for f, h in zip(fc, half)]}


def write_arima() -> Path:
    series = {"dates": WEEKS, "y": weekly_actuals(), "controls": ["price_index", "promo"],
              "n_train": N_TRAIN, "window": HOLDOUT_WINDOW, "seasonal": False,
              "notes": [f"Non-seasonal: {N_TRAIN} training weeks is less than two full "
                        "years (104), too few to estimate yearly seasonality.",
                        "Synthetic, for demonstration only."]}
    primary = {"label": "ARIMAX(1, 0, 1) on price_index, promo, no media",
               "exog": ["price_index", "promo"], "order": [1, 0, 1],
               "seasonal_order": [0, 0, 0, 0], "aic": 362.418, "n_fits": 9, "n_failed": 0,
               **_forecast(21, 0.095, 0.14, 0.13)}
    secondary = {"label": "ARIMA(1, 1, 0), outcome only", "exog": [], "order": [1, 1, 0],
                 "seasonal_order": [0, 0, 0, 0], "aic": 371.905, "n_fits": 9, "n_failed": 0,
                 **_forecast(31, 0.12, 0.21, 0.18)}
    export = arima_benchmark.build_export(
        series, primary, secondary, "synthetic (rapid-mmm-benchmark-arima format)",
        model_name="sample-arima-benchmark", outcome="revenue", currency="USD")
    return arima_benchmark.write_benchmark(export, DATA / "arima_sample")


# ----------------------------------------------------------------- MTA

MTA_MAPPING = {"google_ads": "search", "bing_ads": "search", "meta": "social",
               "tiktok": "social", "email": None}
MTA_SPEND = {"google_ads": 85_000, "bing_ads": 15_000, "meta": 60_000, "tiktok": 20_000,
             "email": 5_000}
MTA_AOV = 190


def mta_paths(n: int = 60_000) -> list[dict]:
    """Made-up digital journeys: social mostly starts them, search mostly
    ends them, and search journeys convert far more often. TV leaves no
    tracked touchpoints."""
    rng = random.Random(11)
    counts: dict = {}
    for _ in range(n):
        path = []
        if rng.random() < 0.22:
            path.append("meta" if rng.random() < 0.75 else "tiktok")
        if path and rng.random() < 0.15:
            path.append("meta" if rng.random() < 0.75 else "tiktok")
        if rng.random() < 0.15:
            path.append("email")
        if rng.random() < (0.75 if path else 1.0):
            path.append("google_ads" if rng.random() < 0.85 else "bing_ads")
        if rng.random() < 0.25 and path[-1] in ("google_ads", "bing_ads"):
            path.append(path[-1])
        if not path:
            continue
        searched = any(x in ("google_ads", "bing_ads") for x in path)
        converted = rng.random() < 0.012 + 0.058 * searched
        row = counts.setdefault(">".join(path), [0, 0])
        row[0 if converted else 1] += 1
    return [{"path": p, "conversions": c, "revenue": c * MTA_AOV, "non_conversions": nc}
            for p, (c, nc) in sorted(counts.items())]


def write_mta() -> Path:
    paths, spend = DATA / "mta_paths_sample.csv", DATA / "mta_spend_sample.csv"
    mapping = DATA / "mta_mapping_sample.json"
    f, w = _writer(paths)
    with f:
        w.writerow(["path", "conversions", "revenue", "non_conversions"])
        for r in mta_paths():
            w.writerow([r["path"], r["conversions"], r["revenue"], r["non_conversions"]])
    f, w = _writer(spend)
    with f:
        w.writerow(["channel", "spend"])
        for c, v in MTA_SPEND.items():
            w.writerow([c, v])
    mapping.write_text(json.dumps(MTA_MAPPING, indent=2) + "\n", encoding="utf-8")
    export = mta.import_mta(paths=paths, spend=spend, mapping=mapping, period=PERIOD,
                            currency="USD", model_name="sample-mta",
                            note="Synthetic paths generated by "
                                 "scripts/generate_synthetic_data.py, for demonstration "
                                 "only.")
    return mta.write(export, DATA / "mta_sample")


def main() -> None:
    for m in (MERIDIAN, PYMC, ROBYN):
        print(f"Wrote {write_model(m)}")
    print(f"Wrote {write_arima()}")
    print(f"Wrote {write_mta()}")
    (DATA / "models.json").write_text(json.dumps(
        {"meridian": MERIDIAN["folder"], "pymc": PYMC["folder"],
         "robyn": ROBYN["folder"], "arima": "arima_sample", "mta": "mta_sample"},
        indent=2) + "\n",
        encoding="utf-8")
    print(f"Wrote {DATA / 'models.json'}")


if __name__ == "__main__":
    main()
