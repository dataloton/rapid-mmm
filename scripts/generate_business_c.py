"""Sample business C: the experiment-loop demo. Simulated, not a real business.

Weekly revenue and media spend for 16 geos over 104 weeks, with known true
effects, for the v0.9 loop: fit the engines, design a TV test, simulate
it, analyse it, register it, recalibrate and compare. Everything here is
made up.

Fixed here, before any fit, and never changed after seeing results:

- ``SEED``: the history and all noise (the test weeks' noise too).
- ``TEST_SEED``: anything the test simulation draws beyond that.
- The truth: TV's national ROI over the 104 history weeks is exactly
  ``TRUE_ROI["tv"]`` (1.2); search 3.5 and social 2.0, the same story as
  sample business A. A TV x search synergy worth ``SYNERGY_SHARE`` (8%) of
  TV's own contribution. The betas are solved so these hold exactly.
- The noise: each geo's weekly revenue is multiplied by exp(e), with e an
  AR(1) shock (rho 0.6, innovation sd 0.04, so geo-specific shocks persist
  for weeks; that is the structural error the placebo check has to see)
  plus independent noise (sd 0.06): about 8% per geo-week in all.
- TV is bought in flights and more often on in high season, so its spend
  moves with seasonality, which makes TV harder to pin down from
  observational data alone. That is a property of the data chosen before
  any fit, not a tuning to make models disagree.

    python scripts/generate_business_c.py      # writes data/business_c/

``simulate(off=..., test_weeks=...)`` continues the same series past the
history, with chosen channels switched off in chosen geos; the loop script
uses it for the TV test, and ``true_test_lift`` gives the realised causal
effect (with and without the realised noise).
"""

from __future__ import annotations

import csv
import datetime
import json
import math
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "business_c"

SEED = 9101
TEST_SEED = 9102
N_GEOS = 16
N_HIST = 104
MAX_TEST_WEEKS = 26        # noise is drawn this far ahead, so any test length shares it
START = datetime.date(2024, 7, 1)  # a Monday
CHANNELS = ("search", "social", "tv")
TRUE_ROI = {"search": 3.5, "social": 2.0, "tv": 1.2}
SYNERGY = ("tv", "search")
SYNERGY_SHARE = 0.08
NATIONAL_BASE = 72_000.0   # weekly revenue without media, before season and trend
WEEKLY_SPEND = {"search": 3_850.0, "social": 3_080.0, "tv": 9_200.0}  # tv when on air
ADSTOCK = {"search": 0.2, "social": 0.4, "tv": 0.6}
L_MAX = 8
HALF_SAT = {"search": 1.5, "social": 2.0, "tv": 0.8}  # x / (x + k), x = adstock / its mean
AR_RHO, AR_SD, IID_SD = 0.6, 0.04, 0.06
PROMO_LIFT = 0.06


def dates(n: int) -> list[str]:
    return [(START + datetime.timedelta(weeks=i)).isoformat() for i in range(n)]


def _structure():
    """Everything random about the business, drawn once from SEED."""
    rng = np.random.default_rng(SEED)
    T = N_HIST + MAX_TEST_WEEKS
    t = np.arange(T)
    size = rng.lognormal(0.0, 0.6, N_GEOS)
    size /= size.sum()
    geos = [f"g{i + 1:02d}" for i in range(N_GEOS)]
    growth = rng.normal(0.02, 0.015, N_GEOS) / 52          # relative trend per week
    amp = 0.12 * rng.lognormal(0.0, 0.2, N_GEOS)             # geo-specific season amplitude
    phase = rng.normal(0.0, 0.15, N_GEOS)
    season = 1 + amp[:, None] * np.sin(2 * np.pi * (t[None, :] + 13) / 52 + phase[:, None])
    week_of_year = np.array([datetime.date.fromisoformat(d).isocalendar()[1] for d in dates(T)])
    season = season * np.where((week_of_year >= 47) & (week_of_year <= 52), 1.12, 1.0)[None, :]
    promo = (rng.random(T) < 0.15).astype(float)
    # TV flights: on air more often when the season is high.
    nat_season = 1 + 0.12 * np.sin(2 * np.pi * (t + 13) / 52)
    tv_on = np.zeros(T)
    i = 0
    while i < T:
        on = rng.random() < (0.55 + 1.5 * (nat_season[i] - 1))
        length = int(rng.integers(3, 7))
        tv_on[i:i + length] = 1.0 if on else 0.0
        i += length
    split = {c: size * rng.lognormal(0.0, 0.15 if c == "tv" else 0.1, N_GEOS) for c in CHANNELS}
    for c in CHANNELS:
        split[c] /= split[c].sum()
    nat = {"tv": WEEKLY_SPEND["tv"] * tv_on * rng.lognormal(0, 0.08, T),
           "search": WEEKLY_SPEND["search"] * nat_season * rng.lognormal(0, 0.1, T),
           "social": WEEKLY_SPEND["social"] * rng.lognormal(0, 0.2, T)}
    spend = {c: split[c][:, None] * nat[c][None, :] * rng.lognormal(0, 0.05, (N_GEOS, T))
             for c in CHANNELS}
    shock = np.zeros((N_GEOS, T))
    innov = rng.normal(0, AR_SD, (N_GEOS, T))
    for k in range(1, T):
        shock[:, k] = AR_RHO * shock[:, k - 1] + innov[:, k]
    noise = shock + rng.normal(0, IID_SD, (N_GEOS, T))
    base = NATIONAL_BASE * size[:, None] * (1 + growth[:, None] * t[None, :]) * season \
        * (1 + PROMO_LIFT * promo[None, :])
    return {"geos": geos, "size": size, "base": base, "spend": spend, "noise": noise,
            "promo": promo, "T": T}


def _adstock(x: np.ndarray, alpha: float) -> np.ndarray:
    w = alpha ** np.arange(L_MAX)
    w /= w.sum()
    out = np.zeros_like(x)
    for lag in range(L_MAX):
        out[:, lag:] += w[lag] * x[:, :x.shape[1] - lag]
    return out


def _saturation(spend: np.ndarray, c: str, ref: np.ndarray) -> np.ndarray:
    x = _adstock(spend, ADSTOCK[c]) / ref[:, None]
    return x / (x + HALF_SAT[c])


def _refs(spend):
    """Each geo's mean adstocked spend over the history (fixed scale)."""
    return {c: _adstock(spend[c], ADSTOCK[c])[:, :N_HIST].mean(axis=1) for c in CHANNELS}


def _betas(s):
    """Solve the media coefficients so the history's ROIs are exact."""
    refs = _refs(s["spend"])
    sat = {c: _saturation(s["spend"][c], c, refs[c]) for c in CHANNELS}
    h = slice(0, N_HIST)
    beta = {}
    for c in CHANNELS:
        unit = (s["base"][:, h] * sat[c][:, h]).sum()
        beta[c] = TRUE_ROI[c] * s["spend"][c][:, h].sum() / unit
    tv_contrib = TRUE_ROI["tv"] * s["spend"]["tv"][:, h].sum()
    unit = (s["base"][:, h] * sat["tv"][:, h] * sat["search"][:, h]).sum()
    gamma = SYNERGY_SHARE * tv_contrib / unit
    return beta, gamma, refs


def simulate(off: dict[str, list[str]] | None = None, test_weeks: int = 0,
             noise: bool = True, off_all: tuple[str, ...] = ()) -> dict:
    """The panel for the history plus ``test_weeks`` more weeks.

    ``off`` maps a channel to the geos where it is switched off during the
    test weeks. In the test weeks TV stays on air everywhere else, at each
    geo's average weekly spend over the last 13 history weeks (the level a
    test design plans against); search and social follow their usual paths.
    ``off_all`` switches channels off in every geo and week: the
    counterfactual an exporter's ROI compares with. The saturation scale
    stays the history's, so it doesn't move with the counterfactual.
    """
    if test_weeks > MAX_TEST_WEEKS:
        raise ValueError(f"at most {MAX_TEST_WEEKS} test weeks")
    s = _structure()
    beta, gamma, refs = _betas(s)
    n = N_HIST + test_weeks
    spend = {c: s["spend"][c][:, :n].copy() for c in CHANNELS}
    if test_weeks:
        recent = s["spend"]["tv"][:, N_HIST - 13:N_HIST].mean(axis=1)
        spend["tv"][:, N_HIST:] = recent[:, None]
        for c, gs in (off or {}).items():
            for g in gs:
                spend[c][s["geos"].index(g), N_HIST:] = 0.0
    for c in off_all:
        spend[c][:] = 0.0
    sat = {c: _saturation(spend[c], c, refs[c]) for c in CHANNELS}
    base = s["base"][:, :n]
    media = sum(beta[c] * base * sat[c] for c in CHANNELS)
    syn = gamma * base * sat["tv"] * sat["search"]
    mult = np.exp(s["noise"][:, :n]) if noise else 1.0
    revenue = (base + media + syn) * mult
    return {"dates": dates(n), "geos": s["geos"], "revenue": revenue, "spend": spend,
            "promo": s["promo"][:n], "beta": beta, "gamma": gamma, "size": s["size"],
            "contrib": {c: beta[c] * base * sat[c] * mult for c in CHANNELS},
            "synergy": syn * mult}


def true_test_lift(off: dict[str, list[str]], test_weeks: int) -> dict:
    """The causal effect of the test: revenue with the channels off in the
    test geos minus revenue with nothing switched off, summed over the
    affected geos and the test weeks. ``realised`` keeps the realised noise
    (what the test truly caused this time); ``expected`` sets it to zero."""
    geos = sorted({g for gs in off.values() for g in gs})
    out = {}
    for label, nz in (("realised", True), ("expected", False)):
        a = simulate(off, test_weeks, noise=nz)
        b = simulate({}, test_weeks, noise=nz)
        idx = [a["geos"].index(g) for g in geos]
        out[label] = float((a["revenue"][idx, N_HIST:] - b["revenue"][idx, N_HIST:]).sum())
    return out


def factorial_truth(groups: dict[str, list[str]], a: str, b: str, test_weeks: int) -> dict:
    """The true interaction contrast of a 2x2 go-dark test, in the both-off
    geos: lift(both off) - lift(a off) - lift(b off), noise-free."""
    both = groups["a_on_b_on"]

    def lift(off):
        x = simulate(off, test_weeks, noise=False)
        y = simulate({}, test_weeks, noise=False)
        idx = [x["geos"].index(g) for g in both]
        return float((x["revenue"][idx, N_HIST:] - y["revenue"][idx, N_HIST:]).sum())
    return {"expected": lift({a: both, b: both}) - lift({a: both}) - lift({b: both})}


def roi_truth(off: dict[str, list[str]] | None = None, test_weeks: int = 0) -> dict:
    """True ROI per channel over every week of a panel (history plus any test
    weeks), all geos summed, in the two forms the engines report:

    - ``own``: the channel's own contribution / its spend (hb's ROI, which
      reports the TV x search synergy separately for the pair);
    - ``switch_off``: (revenue - revenue with the channel off in every
      week and geo) / spend: the ROI of an engine without a synergy term
      (Meridian, PyMC-Marketing, Robyn), whose counterfactual also loses
      the channel's synergy.

    Both with the realised noise, as the data has it.
    """
    full = simulate(off, test_weeks)
    total = float(full["revenue"].sum())
    out = {"weeks": len(full["dates"]), "own": {}, "switch_off": {},
           "synergy_total": float(full["synergy"].sum()),
           "spend": {c: float(full["spend"][c].sum()) for c in CHANNELS}}
    for c in CHANNELS:
        sp = out["spend"][c]
        out["own"][c] = float(full["contrib"][c].sum()) / sp
        cf = simulate(off, test_weeks, off_all=(c,))
        out["switch_off"][c] = (total - float(cf["revenue"].sum())) / sp
    return out


def write_csv(path: Path, sim: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["date", "geo", "revenue", "promo", "tv_spend", "search_spend", "social_spend"])
        for k, d in enumerate(sim["dates"]):
            for i, g in enumerate(sim["geos"]):
                w.writerow([d, g, f"{sim['revenue'][i, k]:.2f}", int(sim["promo"][k]),
                            f"{sim['spend']['tv'][i, k]:.2f}",
                            f"{sim['spend']['search'][i, k]:.2f}",
                            f"{sim['spend']['social'][i, k]:.2f}"])


def truth(sim: dict) -> dict:
    h = slice(0, N_HIST)
    roi = {c: float(sim["contrib"][c][:, h].sum() / sim["spend"][c][:, h].sum()) for c in CHANNELS}
    return {
        "note": "Simulated by scripts/generate_business_c.py. Not a real business.",
        "seed": SEED, "test_seed": TEST_SEED,
        "history": {"weeks": N_HIST, "start": sim["dates"][0], "end": sim["dates"][N_HIST - 1],
                    "geos": len(sim["geos"])},
        "roi_target": TRUE_ROI,
        "roi_realised": roi,
        "roi_note": ("roi_target is exact without noise; roi_realised includes the realised "
                     "multiplicative noise on each channel's contribution. Both are the "
                     "channel's own effect, as hb reports ROI (synergy separate). "
                     "roi_switch_off is revenue lost if the channel were off in every week "
                     "and geo, per unit of spend: the comparable truth for engines without a "
                     "synergy term (Meridian, PyMC-Marketing, Robyn)."),
        "roi_switch_off": roi_truth()["switch_off"],
        "synergy": {"channels": list(SYNERGY),
                    "total_history": float(sim["synergy"][:, h].sum()),
                    "share_of_tv_contribution": SYNERGY_SHARE},
        "spend_history": {c: float(sim["spend"][c][:, h].sum()) for c in CHANNELS},
        "revenue_history": float(sim["revenue"][:, h].sum()),
        "parameters": {"adstock": ADSTOCK, "l_max": L_MAX, "half_saturation": HALF_SAT,
                       "saturation": "x / (x + k), x = adstocked spend / its history mean per geo",
                       "noise": {"ar_rho": AR_RHO, "ar_sd": AR_SD, "iid_sd": IID_SD},
                       "promo_lift": PROMO_LIFT, "beta": sim["beta"], "gamma": sim["gamma"]},
    }


def main() -> None:
    sim = simulate()
    write_csv(OUT / "weekly.csv", sim)
    (OUT / "truth.json").write_text(json.dumps(truth(sim), indent=2) + "\n", encoding="utf-8",
                                    newline="\n")
    (OUT / "workspace.json").write_text(json.dumps({"geo_data": {
        "csv": "weekly.csv", "date_column": "date", "geo_column": "geo",
        "outcome_column": "revenue",
        "spend_columns": {c: f"{c}_spend" for c in CHANNELS}}}, indent=2) + "\n",
        encoding="utf-8", newline="\n")
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
