"""A no-media forecast benchmark for the MMMs' holdout fit.

    rapid-mmm-benchmark-arima --config fit_config.json --out exports/arima

Fits, on the same data and training weeks as the MMMs (the fit config's
CSV, geos summed to one national series):

- **primary**: an ARIMAX on the outcome with the config's controls as
  exogenous regressors and **no media**. The gap between it and an MMM on the
  held-out weeks is what media adds to prediction.
- **secondary**: a pure ARIMA on the outcome alone, for context.

Each is forecast over the config's holdout window (which must be one date
range ending on the last date) with a 90% interval. Like the MMMs, the
ARIMAX sees the held-out weeks' actual control values.

Order search: d (0 or 1) by a KPSS stationarity test, since AIC can't compare
models with different differencing; then p and q in 0..2 by AIC. With at
least two full years of training weeks, a seasonal AR/MA term at lag 52
(P, Q in 0..1) is then chosen by AIC for that order; with less, the model is
non-seasonal and the export says so. Fits that fail are skipped and counted.

The export is a benchmark folder (``"kind": "benchmark"``), not an MMM: the
server lists it, uses it in get_model_health and compare_models, and keeps it
out of channel tools and agreement verdicts.

statsmodels is needed only to fit (``pip install "rapid-mmm[arima]"``);
everything else here is standard library and testable without it.
"""

from __future__ import annotations

import argparse
import csv
import json
import warnings as _warnings
from collections import defaultdict
from pathlib import Path

from .export_common import _parse_date, data_fingerprint, fit_stats, parse_holdout

SEASON = 52
MIN_SEASONAL_WEEKS = 2 * SEASON
P_MAX = Q_MAX = 2
INTERVAL = 0.9


class StatsmodelsNotAvailable(ImportError):
    pass


# ------------------------------------------------------------- data (stdlib)

def read_series(config: dict) -> dict:
    """The outcome and controls as one national weekly series, split at the
    holdout. Returns {dates, y, exog, controls, n_train, window, seasonal,
    notes}."""
    path = Path(config["csv_path"])
    date_col, target = config["date_column"], config["target_column"]
    controls = list(config.get("control_columns") or [])
    geo = config.get("geo_column")
    with path.open(newline="", encoding="utf-8") as f:
        raw = list(csv.DictReader(f))
    if not raw:
        raise ValueError(f"{path} has no rows")
    for col in [date_col, target, *controls] + ([geo] if geo else []):
        if col not in raw[0]:
            raise ValueError(f"{path} has no column {col!r}")
    sums: dict = defaultdict(lambda: defaultdict(float))
    counts: dict = defaultdict(int)
    for r in raw:
        d = _parse_date(r[date_col], f"{path} {date_col}")
        counts[d] += 1
        for col in [target, *controls]:
            sums[d][col] += float(r[col])
    dates = sorted(sums)
    y = [sums[d][target] for d in dates]
    exog = [[sums[d][c] / counts[d] for c in controls] for d in dates]
    notes = []
    if geo:
        notes.append(f"The {len({r[geo] for r in raw})} geos in {geo!r} were summed (outcome) "
                     "and averaged (controls) into one national series.")
    window, n_train = split_holdout(config.get("holdout"), dates)
    seasonal = n_train >= MIN_SEASONAL_WEEKS
    if not seasonal:
        notes.append(f"Non-seasonal: {n_train} training weeks is less than two full years "
                     f"({MIN_SEASONAL_WEEKS}), too few to estimate yearly seasonality.")
    return {"dates": dates, "y": y, "exog": exog, "controls": controls,
            "n_train": n_train, "window": window, "seasonal": seasonal, "notes": notes}


def split_holdout(cfg: dict | None, dates: list[str]) -> tuple[dict, int]:
    """The holdout must be one date range ending on the last date, so the
    forecast runs straight on from the training weeks."""
    h = parse_holdout(cfg)
    if h is None:
        raise ValueError("the benchmark needs the config's holdout window: it forecasts "
                         "those weeks to compare with the MMMs' holdout fit")
    if "dates" not in h or len(h["dates"]) != 1:
        raise ValueError("the benchmark needs a single date holdout range "
                         "({'dates': [[start, end]]}) at the end of the data")
    start, end = h["dates"][0]
    if end != dates[-1]:
        raise ValueError(f"the holdout must end on the last date in the data ({dates[-1]}), "
                         f"not {end}: a forecast runs on from the training weeks")
    n_train = sum(d < start for d in dates)
    if n_train < max(len(dates) * 0.5, 12):
        raise ValueError("the holdout leaves too few training weeks (fewer than half the "
                         "data or than 12)")
    return {"dates": [[start, end]]}, n_train


def order_grid(d: int) -> list[tuple[int, int, int]]:
    return [(p, d, q) for p in range(P_MAX + 1) for q in range(Q_MAX + 1)]


def seasonal_grid(seasonal: bool) -> list[tuple[int, int, int, int]]:
    if not seasonal:
        return [(0, 0, 0, 0)]
    return [(P, 0, Q, SEASON) for P in (0, 1) for Q in (0, 1)]


def forecast_rows(dates, actual, primary: dict, secondary: dict | None) -> list[dict]:
    """``holdout_forecast.csv`` rows from each forecast's
    {"forecast", "lower", "upper"} lists."""
    rows = []
    for i, d in enumerate(dates):
        row = {"date": d, "actual": actual[i], "forecast": primary["forecast"][i],
               "lower": primary["lower"][i], "upper": primary["upper"][i]}
        if secondary:
            row.update(forecast_arima=secondary["forecast"][i],
                       lower_arima=secondary["lower"][i], upper_arima=secondary["upper"][i])
        rows.append(row)
    return rows


def build_export(series: dict, primary: dict, secondary: dict | None, engine: str,
                 model_name: str = "arima-benchmark", outcome: str = "revenue",
                 currency: str = "") -> dict:
    """The export from fitted forecasts. ``primary``/``secondary``:
    {label, exog, order, seasonal_order, aic, n_fits, n_failed, train_fitted,
    forecast, lower, upper}; train_fitted covers the training weeks after
    the first ones a differenced model can't predict."""
    n = series["n_train"]
    dates, y = series["dates"], series["y"]

    def describe(f: dict) -> dict:
        tr = f["train_fitted"]
        out = {k: f[k] for k in ("label", "exog", "order", "seasonal_order", "aic",
                                 "n_fits", "n_failed")}
        out["fit"] = {"train": fit_stats(y[n - len(tr):n], tr),
                      "test": fit_stats(y[n:], f["forecast"])}
        return out

    info = {
        "kind": "benchmark",
        "model_name": model_name,
        "engine": engine,
        "outcome": outcome,
        "currency": currency,
        "period": f"{dates[0]}/{dates[-1]}",
        "training_weeks": n,
        "holdout_window": series["window"],
        "interval_level": INTERVAL,
        "primary": describe(primary),
        "secondary": describe(secondary) if secondary else None,
        "notes": {
            "what": "A no-media forecast benchmark, not an MMM: it has no channels and is "
                    "never part of the models' agreement verdicts.",
            "search": "d (0 or 1) by a KPSS test; p and q in 0..2 by AIC; with two full "
                      "years of training weeks, a seasonal AR/MA term at lag 52 by AIC.",
            "exog": "The ARIMAX sees the held-out weeks' actual control values, as the "
                    "MMMs do; it never sees media spend.",
            **({"data": " ".join(series["notes"])} if series["notes"] else {}),
        },
    }
    rows = forecast_rows(dates[n:], y[n:], primary, secondary)
    return {"model_info": info, "holdout_forecast": rows}


def write_benchmark(export: dict, out_dir: str | Path) -> Path:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "model_info.json").write_text(json.dumps(export["model_info"], indent=2),
                                         encoding="utf-8")
    rows = export["holdout_forecast"]
    with (out / "holdout_forecast.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow({k: (v if isinstance(v, str) else repr(float(v)))
                        for k, v in r.items()})
    return out


# ------------------------------------------------------- fitting (statsmodels)

def _sm():
    try:
        import numpy as np
        from statsmodels.tsa.statespace.sarimax import SARIMAX
        from statsmodels.tsa.stattools import kpss
    except ImportError:
        raise StatsmodelsNotAvailable(
            'The ARIMA benchmark needs statsmodels: pip install "rapid-mmm[arima]"') from None
    import statsmodels
    return np, SARIMAX, kpss, statsmodels.__version__


def choose_d(y) -> int:
    """1 if a KPSS test rejects stationarity (around a level) at 5%, else 0."""
    _, _, kpss, _ = _sm()
    with _warnings.catch_warnings():
        _warnings.simplefilter("ignore")
        _, p, *_ = kpss(y, regression="c", nlags="auto")
    return int(p < 0.05)


def _fit(SARIMAX, y, exog, order, sorder):
    trend = "c" if order[1] == 0 else "n"
    model = SARIMAX(y, exog=exog, order=order, seasonal_order=sorder, trend=trend,
                    enforce_stationarity=True, enforce_invertibility=True)
    with _warnings.catch_warnings():
        _warnings.simplefilter("ignore")
        return model.fit(disp=False, maxiter=200)


def fit_forecast(series: dict, use_exog: bool) -> dict:
    """Search orders by AIC on the training weeks and forecast the holdout."""
    np, SARIMAX, _, _ = _sm()
    n = series["n_train"]
    y = np.asarray(series["y"], dtype=float)
    X = np.asarray(series["exog"], dtype=float) if use_exog and series["controls"] else None
    y_tr, X_tr = y[:n], (X[:n] if X is not None else None)
    X_te = X[n:] if X is not None else None
    d = choose_d(y_tr)
    tried = failed = 0
    best = None

    def attempt(order, sorder):
        nonlocal tried, failed, best
        tried += 1
        try:
            res = _fit(SARIMAX, y_tr, X_tr, order, sorder)
            aic = float(res.aic)
            if not np.isfinite(aic):
                raise ValueError("non-finite AIC")
        except Exception:
            failed += 1
            return
        if best is None or aic < best[0]:
            best = (aic, order, sorder, res)

    for order in order_grid(d):
        attempt(order, (0, 0, 0, 0))
    if best is None:
        raise RuntimeError("every ARIMA fit failed on the training weeks")
    if series["seasonal"]:
        order = best[1]
        for sorder in seasonal_grid(True)[1:]:
            attempt(order, sorder)
    aic, order, sorder, res = best
    fc = res.get_forecast(steps=len(y) - n, exog=X_te)
    ci = np.asarray(fc.conf_int(alpha=1 - INTERVAL))
    burn = order[1] + sorder[1] * sorder[3] + 1
    fitted = np.asarray(res.fittedvalues)[burn:]
    label = (f"ARIMAX{order}" + (f"x{sorder}" if sorder[3] else "")
             + f" on {', '.join(series['controls'])}, no media" if X is not None
             else f"ARIMA{order}" + (f"x{sorder}" if sorder[3] else "") + ", outcome only")
    return {"label": label, "exog": series["controls"] if X is not None else [],
            "order": list(order), "seasonal_order": list(sorder), "aic": round(aic, 3),
            "n_fits": tried, "n_failed": failed,
            "train_fitted": [float(v) for v in fitted],
            "forecast": [float(v) for v in np.asarray(fc.predicted_mean)],
            "lower": [float(v) for v in ci[:, 0]], "upper": [float(v) for v in ci[:, 1]]}


def run(config: dict, model_name: str = "arima-benchmark", outcome: str = "revenue",
        currency: str = "") -> dict:
    _, _, _, version = _sm()
    series = read_series(config)
    if series["controls"]:
        primary = fit_forecast(series, use_exog=True)
        secondary = fit_forecast(series, use_exog=False)
    else:
        primary, secondary = fit_forecast(series, use_exog=False), None
        series["notes"].append("The config has no controls, so the primary forecast is a "
                               "pure ARIMA on the outcome alone.")
    export = build_export(series, primary, secondary, f"statsmodels {version} SARIMAX",
                          model_name, outcome, currency)
    export["model_info"]["data_fingerprint"] = data_fingerprint(config["csv_path"])
    return export


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(
        description="Fit a no-media (S)ARIMA(X) benchmark on the MMMs' training weeks and "
                    "forecast their holdout window.")
    p.add_argument("--config", required=True, help="the same JSON fit config as the MMMs")
    p.add_argument("--out", required=True, help="folder to write the benchmark to")
    p.add_argument("--model-name", default="arima-benchmark")
    p.add_argument("--outcome", default="revenue")
    p.add_argument("--currency", default="")
    args = p.parse_args(argv)
    config = json.loads(Path(args.config).read_text(encoding="utf-8"))
    export = run(config, args.model_name, args.outcome, args.currency)
    out = write_benchmark(export, args.out)
    info = export["model_info"]
    for k in ("primary", "secondary"):
        if info[k]:
            t = info[k]["fit"]["test"]
            print(f"{k}: {info[k]['label']} (AIC {info[k]['aic']:.1f}); holdout MAPE "
                  f"{t['mape']:.1%}, R² {t['r_squared']:.2f}")
    print(f"Wrote benchmark to {out}")


if __name__ == "__main__":
    main()
