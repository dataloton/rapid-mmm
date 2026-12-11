"""Synthetic geo x week x creative data with known true parameters, for the
hb engine: the sample business B and the parameter-recovery tests.

Everything here is made up. The data follow the hb model's own structure
(geometric adstock, logistic saturation, geo effects pooled around a
national effect, creatives as weights on a channel's spend, declared
synergies), so a correct model should recover the truth within its
intervals. ``truth.json`` records the quantities the tests check, in the
units the export reports them:

- each channel's national ROI over the analysis period (switching the
  channel off, as the export computes it),
- each declared synergy's lift in currency over the analysis period,
- each creative's effect relative to its channel (its weight, normalised so
  the channel's spend-weighted average is 1), and each attribute effect.

Seeds are fixed here, before any fit, and never changed after seeing
results:

    SAMPLE_SEED      sample business B (data/hb/)
    RECOVERY_SEEDS   the small recovery tests (tests/test_hb_fit.py)
    COLAB_SEEDS      the coverage study (examples/hb_recovery.ipynb)

    python scripts/generate_hb_data.py          # writes data/hb/
"""

from __future__ import annotations

import csv
import datetime
import json
import math
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "hb"

SAMPLE_SEED = 2026
# Sample business B's noise: about 19% weekly per geo, chosen (before its
# fit) so that noise alone gives a national holdout MAPE of about 5.5%, a
# realistic level. The recovery tests and the coverage study keep the
# simulate() default of 0.03 (about 2% weekly per geo).
SAMPLE_NOISE_SD = 0.25
# Its sampler settings. target_accept was raised from 0.9 to 0.95 after the
# first fit at this noise had 64 divergences (1.6% of draws): a sampler
# setting, not a change to the data or the model.
SAMPLE_SAMPLING = {"chains": 4, "draws": 1000, "tune": 1000, "target_accept": 0.95,
                   "seed": 1}
RECOVERY_SEEDS = {"synergy": 11, "no_synergy": 12, "sampler": 1,
                  "zero_spread": 13}   # added 2026-12-08, before its first fit
COLAB_SEEDS = list(range(1000, 1050))

L_MAX = 4
CHANNELS = ("search", "social", "tv")
# Creatives nested in channels; search has none (one spend column).
CREATIVES = {
    "tv": [("tv_brand_30s", {"length": "30s", "message": "brand"}),
           ("tv_brand_15s", {"length": "15s", "message": "brand"}),
           ("tv_promo_30s", {"length": "30s", "message": "promo"})],
    "social": [("social_video_15s", {"format": "video"}),
               ("social_video_6s", {"format": "video"}),
               ("social_static_a", {"format": "static"}),
               ("social_static_b", {"format": "static"})],
}
# True attribute effects on log effectiveness (relative to the first level).
TRUE_ATTRIBUTES = {("length", "15s"): math.log(1.25), ("message", "promo"): math.log(0.8),
                   ("format", "static"): math.log(0.7)}
GEO_NAMES = ("north", "south", "east", "west", "central", "coast", "mountain", "metro")


def adstock(x: np.ndarray, alpha: float, l_max: int = L_MAX) -> np.ndarray:
    """Normalised geometric adstock along axis 1 (weeks)."""
    w = alpha ** np.arange(l_max)
    w = w / w.sum()
    out = np.zeros_like(x)
    for lag in range(l_max):
        out[:, lag:] += w[lag] * x[:, :x.shape[1] - lag]
    return out


def logistic(x: np.ndarray, lam: float) -> np.ndarray:
    return (1 - np.exp(-lam * x)) / (1 + np.exp(-lam * x))


def _mondays(start: datetime.date, n: int) -> list[str]:
    return [(start + datetime.timedelta(weeks=i)).isoformat() for i in range(n)]


def simulate(seed: int, n_geos: int = 8, n_weeks: int = 104, synergy: float = 0.06,
             end: datetime.date = datetime.date(2026, 6, 29), analysis_weeks: int = 26,
             holdout_weeks: int = 8, tiny_creative: bool = True,
             noise_sd: float = 0.03, geo_spread: float = 1.0,
             demand: dict | None = None) -> dict:
    """One dataset and its truth. ``geo_spread`` scales the true geo spread
    (0: every geo has the channel's effect; the random draws are the same
    whatever it is, so it changes nothing else in the data). ``synergy`` is gamma in scaled units (the
    lift as a share of a geo's base level when both channels are saturated);
    0 gives a dataset with no synergy.

    ``demand`` (off by default) adds a hidden demand driver, never written
    as a column: per geo, d[t] = rho * d[t-1] + e[t], stationary with sd
    ``sd`` (a share of the base level), drawn from its own stream
    (``default_rng([seed, 7])``) so the other draws are unchanged. It is
    added to the revenue level, and search spend is multiplied by
    max(1 + ``search_response`` * d, 0.05): search rises with demand, so a
    data-only fit overstates it. Keys: rho, sd, search_response."""
    rng = np.random.default_rng(seed)
    n_geos_t = (n_geos, n_weeks)
    hidden = np.zeros(n_geos_t)   # the demand series (zero when off)
    if demand:
        rho, sd = float(demand["rho"]), float(demand["sd"])
        if not (0 <= rho < 1 and sd >= 0):
            raise ValueError("demand needs 0 <= rho < 1 and sd >= 0")
        rng_d = np.random.default_rng([seed, 7])
        hidden[:, 0] = rng_d.normal(0, sd, n_geos)
        e = rng_d.normal(0, sd * math.sqrt(1 - rho ** 2), n_geos_t)
        for i in range(1, n_weeks):
            hidden[:, i] = rho * hidden[:, i - 1] + e[:, i]
    dates = _mondays(end - datetime.timedelta(weeks=n_weeks - 1), n_weeks)
    geos = list(GEO_NAMES[:n_geos])
    size = rng.uniform(0.5, 2.0, n_geos) * 100_000
    t = np.arange(n_weeks)

    # Spend per geo and week, in currency, per creative (or per channel).
    base_spend = {"search": 4_000, "social": 3_000, "tv": 8_000}
    columns: dict[str, tuple[str, str | None]] = {}
    spend: dict[str, np.ndarray] = {}
    for c in CHANNELS:
        level = base_spend[c] * (size / 100_000)[:, None]
        if c == "tv":   # bursts: on about half the weeks
            on = rng.random((n_geos, n_weeks)) < 0.55
            total = level * on * rng.uniform(0.6, 1.8, (n_geos, n_weeks))
        elif c == "social":
            total = level * rng.uniform(0.3, 1.7, (n_geos, n_weeks))
        else:
            total = level * (1 + 0.25 * np.sin(2 * np.pi * t / 52))[None, :] \
                * rng.uniform(0.6, 1.4, (n_geos, n_weeks))
            if demand:   # search follows the hidden demand (after the same draws)
                total = total * np.maximum(1 + float(demand["search_response"]) * hidden, 0.05)
        if c not in CREATIVES:
            columns[f"{c}_spend"] = (c, None)
            spend[f"{c}_spend"] = total
            continue
        names = [n for n, _ in CREATIVES[c]]
        # Each creative runs in its own flights, so their spend varies apart.
        mix = rng.gamma(0.6, 1.0, (len(names), n_weeks))
        for k in range(len(names)):
            mix[k] *= rng.random(n_weeks) < 0.7
        if tiny_creative and c == "social":
            mix[-1] *= 0.03 * (rng.random(n_weeks) < 0.15)   # too little to estimate
        mix = mix / np.maximum(mix.sum(0, keepdims=True), 1e-9)
        for k, n in enumerate(names):
            columns[f"{n}_spend"] = (c, n)
            spend[f"{n}_spend"] = total * mix[k][None, :]

    # True parameters.
    alpha = {"search": 0.2, "social": 0.4, "tv": 0.6}
    lam = {"search": 1.2, "social": 1.0, "tv": 0.8}
    beta = {"search": 0.25, "social": 0.12, "tv": 0.16}
    geo_sd = {c: v * geo_spread for c, v in {"search": 0.15, "social": 0.2, "tv": 0.2}.items()}
    beta_g = {c: beta[c] * np.exp(geo_sd[c] * rng.normal(0, 1, n_geos)) for c in CHANNELS}
    attrs = {n: a for c in CREATIVES for n, a in CREATIVES[c]}
    resid = {n: rng.normal(0, 0.1) for n in attrs}
    if tiny_creative:
        resid["social_static_b"] = 0.0   # the model can't see it either
    log_w = {n: sum(v for (k, lvl), v in TRUE_ATTRIBUTES.items() if a.get(k) == lvl)
             + resid[n] for n, a in attrs.items()}

    # Effective (weighted, adstocked) spend per channel, scaled by the
    # geo-channel mean spend, exactly as the model builds it.
    weights: dict[str, float] = {}
    sat: dict[str, np.ndarray] = {}
    for c in CHANNELS:
        cols = [k for k, (ch, _) in columns.items() if ch == c]
        total = sum(spend[k] for k in cols)
        scale = total.mean(axis=1, keepdims=True)
        if c in CREATIVES:
            share = np.array([spend[k].sum() for k in cols]) / total.sum()
            raw = np.array([math.exp(log_w[columns[k][1]]) for k in cols])
            w = raw / (share * raw).sum()
            for k, wk in zip(cols, w):
                weights[columns[k][1]] = float(wk)
            eff = sum(wk * adstock(spend[k], alpha[c]) for k, wk in zip(cols, w))
        else:
            eff = adstock(total, alpha[c])
        sat[c] = logistic(eff / scale, lam[c])

    price = rng.uniform(0.9, 1.1, (n_geos, n_weeks))
    trend = rng.normal(0.1, 0.05, n_geos)
    base = (1 + trend[:, None] * t[None, :] / n_weeks + 0.12 * np.sin(2 * np.pi * t / 52)
            + 0.04 * np.cos(2 * np.pi * t / 52))
    media = {c: beta_g[c][:, None] * sat[c] for c in CHANNELS}
    syn = synergy * sat["tv"] * sat["search"]
    # Same draws whatever noise_sd is, so it changes nothing else in the data.
    noise = noise_sd * rng.normal(0, 1, (n_geos, n_weeks))
    level = base - 0.3 * (price - 1) + sum(media.values()) + syn + noise
    if demand:
        level = level + hidden
    y = size[:, None] * level

    period = slice(n_weeks - analysis_weeks, n_weeks)
    roi = {}
    for c in CHANNELS:
        cols = [k for k, (ch, _) in columns.items() if ch == c]
        contribution = (size[:, None] * media[c])[:, period].sum()
        roi[c] = float(contribution / sum(spend[k][:, period].sum() for k in cols))
    truth = {
        "seed": seed, "synergy_gamma": synergy, "noise_sd": noise_sd,
        "roi": roi,
        "synergy_lift": {"tv x search": float((size[:, None] * syn)[:, period].sum())},
        "creative_effects": weights,
        "attribute_effects": {f"{k}={lvl}": math.exp(v) for (k, lvl), v in TRUE_ATTRIBUTES.items()},
        "params": {"alpha": alpha, "lam": lam, "beta": beta, "geo_sd": geo_sd},
        "flagged_creatives": ["social_static_b"] if tiny_creative else [],
    }
    if demand:
        truth["hidden_demand"] = {k: float(demand[k]) for k in ("rho", "sd", "search_response")}
    rows = []
    for g, geo in enumerate(geos):
        for i, d in enumerate(dates):
            row = {"week": d, "region": geo, "price_index": round(float(price[g, i]), 4),
                   "revenue": round(float(y[g, i]), 2)}
            for k in columns:
                row[k] = round(float(spend[k][g, i]), 2)
            rows.append(row)
    attributes = [{"creative": n, "channel": c, **a} for c in CREATIVES for n, a in CREATIVES[c]]
    holdout = ({"dates": [[dates[-holdout_weeks], dates[-1]]]} if holdout_weeks else None)
    # The exact true parameters, in the generator's units, for checks that
    # run them through the exporter (not written to truth.json).
    internal = {"size": size, "beta_g": beta_g, "alpha": alpha, "lam": lam,
                "synergy": synergy, "weights": weights, "noise": noise,
                **({"demand": hidden} if demand else {})}
    return {"rows": rows, "attributes": attributes, "truth": truth, "dates": dates,
            "columns": columns, "holdout": holdout, "internal": internal,
            "analysis_period": [dates[n_weeks - analysis_weeks], dates[-1]]}


def config_for(ds: dict, csv_path: str, attributes_path: str, sampling: dict | None = None,
               interactions=(("tv", "search"),)) -> dict:
    """The hb fit config for a simulated dataset."""
    channel_columns = {k: c for k, (c, n) in ds["columns"].items() if n is None}
    creative_columns = {k: [c, n] for k, (c, n) in ds["columns"].items() if n is not None}
    cfg = {
        "csv_path": csv_path,
        "date_column": "week",
        "target_column": "revenue",
        "geo_column": "region",
        "channel_columns": channel_columns,
        "control_columns": ["price_index"],
        "creatives": {"spend_columns": creative_columns, "attributes_csv": attributes_path},
        "interactions": [list(p) for p in interactions],
        "model_spec": {"l_max": L_MAX, "saturation": "logistic", "yearly_seasonality": 2},
        "analysis_period": ds["analysis_period"],
        # Recovery-seed configs keep target_accept 0.9, below hb's 0.95
        # default (2026-12-11): raising it would change the generated
        # recovery configs, a data change. DECISIONS.md, "Planted checks
        # sample at each engine's product default"; pinned in
        # tests/test_sampler_defaults.py.
        "sampling": sampling or {"chains": 4, "draws": 1000, "tune": 1000,
                                 "target_accept": 0.9, "seed": RECOVERY_SEEDS["sampler"]},
    }
    if ds["holdout"]:
        cfg["holdout"] = ds["holdout"]
    return cfg


def write_dataset(ds: dict, folder: Path, sampling: dict | None = None,
                  interactions=(("tv", "search"),)) -> dict:
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / "weekly.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(ds["rows"][0]), lineterminator="\n")
        w.writeheader()
        w.writerows(ds["rows"])
    keys = ["creative", "channel"] + sorted({k for a in ds["attributes"] for k in a}
                                            - {"creative", "channel"})
    with (folder / "creatives.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=keys, lineterminator="\n", restval="")
        w.writeheader()
        w.writerows(ds["attributes"])
    (folder / "truth.json").write_text(json.dumps(ds["truth"], indent=2) + "\n",
                                       encoding="utf-8", newline="\n")
    cfg = config_for(ds, "weekly.csv", "creatives.csv", sampling, interactions)
    (folder / "hb_config.json").write_text(json.dumps(cfg, indent=2) + "\n",
                                           encoding="utf-8", newline="\n")
    return cfg


def main() -> None:
    ds = simulate(SAMPLE_SEED, noise_sd=SAMPLE_NOISE_SD)
    write_dataset(ds, OUT, sampling=SAMPLE_SAMPLING)
    print(f"Wrote {OUT} (truth: ROI {ds['truth']['roi']}, synergy "
          f"{ds['truth']['synergy_lift']})")


if __name__ == "__main__":
    main()
