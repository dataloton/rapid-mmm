"""Sample business D: the flagship dataset. Simulated, not a real business.

A made-up Canadian ready-to-drink iced tea brand sold through grocery and
convenience: weekly revenue for 18 Canadian regions over 156 weeks (three
years from 2023-01-02), seven media channels that behave differently, the
usual FMCG controls (price, promotion, distribution, seasonality, Canadian
long weekends, temperature), a brand-awareness series that media builds and
that drives part of sales with a lag, realistic noise and two data
anomalies. Everything here is made up; populations are rounded orders of
magnitude, not census figures.

Fixed here, before any fit, and never changed after seeing results:

- ``SEED`` (9201): every random draw, in one fixed order.
- The direct (short-term) ROI of each channel over the 156 weeks is
  exactly ``ROI_DIRECT_TARGET`` without noise; the betas are solved so.
- The brand pathway: brand channels (TV, online video, social, audio,
  influencer) build aided awareness, which decays 3.5% a week towards a
  floor; awareness above the floor lifts baseline sales four weeks later.
  At year-1 average media pressure awareness sits ``AWARENESS_LIFT`` (22
  points) above the floor, worth ``BRAND_SALES`` (3.5%) of baseline sales.
- Which curves are identifiable is designed in (see ``IDENTIFICATION``).
- Search spend follows demand (season, holidays, promotions, temperature
  and awareness), so it is confounded with the baseline on purpose.

Revenue, per geo g and week t:

    revenue = B[g,t] * (1 + brand[g,t] + sum_c beta_c * sat_c[g,t]) * exp(e[g,t])
              * outage[g,t] + spike[g,t]

with B the baseline (population, trend, season, holidays, temperature,
price, promotion, distribution), sat_c a Hill curve of normalised geometric
adstock, brand = theta * (awareness[t - 4] - floor) and e an AR(1) geo
shock plus a national AR(1) shock plus independent noise.

    python scripts/generate_business_d.py      # writes data/business_d/

``simulate`` recomputes the panel with channels switched off or scaled in
every geo and week of the history (other channels' spend held as
observed, as an engine's counterfactual holds it); ``roi_truth`` turns
that into the ROIs in truth.json.
"""

from __future__ import annotations

import csv
import datetime
import functools
import json
import math
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "business_d"

SEED = 9201
N_HIST = 156                      # three 52-week years
N_TAIL = 104                      # noise-free weeks after the history, for long-term ROI only
START = datetime.date(2023, 1, 2)  # a Monday; dates are week starts

# code, name, province, population (thousands, rounded), sales per head index,
# (annual mean temperature, seasonal amplitude) in degrees C.
GEOS = (
    ("on_toronto", "Toronto", "ON", 6202, 1.00, (9.0, 13.5)),
    ("on_ottawa", "Ottawa (Ontario part)", "ON", 1105, 1.00, (7.0, 15.0)),
    ("on_hamilton_niagara", "Hamilton and Niagara", "ON", 1215, 1.02, (8.5, 13.5)),
    ("on_southwest", "Southwestern Ontario", "ON", 2450, 1.03, (8.0, 13.5)),
    ("on_rest", "Rest of Ontario", "ON", 3251, 0.97, (5.5, 15.0)),
    ("qc_montreal", "Montreal", "QC", 4292, 0.82, (7.0, 15.0)),
    ("qc_quebec", "Quebec City", "QC", 839, 0.78, (4.5, 15.5)),
    ("qc_rest", "Rest of Quebec", "QC", 3370, 0.76, (4.0, 16.0)),
    ("bc_vancouver", "Vancouver", "BC", 2643, 1.10, (11.0, 7.5)),
    ("bc_rest", "Rest of British Columbia", "BC", 2357, 1.06, (8.0, 10.5)),
    ("ab_calgary", "Calgary", "AB", 1481, 1.12, (4.5, 12.5)),
    ("ab_edmonton", "Edmonton", "AB", 1418, 1.08, (4.0, 15.0)),
    ("ab_rest", "Rest of Alberta", "AB", 1363, 1.04, (3.0, 15.0)),
    ("mb", "Manitoba", "MB", 1342, 0.98, (3.0, 19.0)),
    ("sk", "Saskatchewan", "SK", 1132, 0.97, (3.0, 18.5)),
    ("ns", "Nova Scotia", "NS", 969, 0.92, (7.0, 11.5)),
    ("nb", "New Brunswick", "NB", 776, 0.90, (5.5, 13.5)),
    ("nl_pe", "Newfoundland and Labrador, and PEI", "NL/PE", 664, 0.88, (5.0, 11.0)),
)
GEO_CODES = tuple(g[0] for g in GEOS)
CHANNELS = ("tv", "olv", "search", "social", "display", "audio", "influencer")
BRAND_CHANNELS = ("tv", "olv", "social", "audio", "influencer")

ANNUAL_BUDGET = {"tv": 3_200_000.0, "olv": 1_400_000.0, "search": 1_300_000.0,
                 "social": 1_400_000.0, "display": 750_000.0, "audio": 800_000.0,
                 "influencer": 150_000.0}
# Geometric adstock, normalised: L weights w[l] = alpha**l / sum_{j<L} alpha**j,
# l = 0..L-1 (lag 0 is the week of spend). PyMC-Marketing GeometricAdstock(l_max=L,
# normalize=True); Meridian max_lag = L - 1 (it gives max_lag + 1 weights).
ADSTOCK = {"tv": (0.70, 13), "olv": (0.55, 8), "search": (0.10, 3), "social": (0.30, 5),
           "display": (0.20, 4), "audio": (0.40, 6), "influencer": (0.30, 4)}
# Hill saturation x**s / (x**s + k**s), x = adstocked spend / its mean over the
# 156 history weeks in that geo (the mean includes off-air weeks).
HILL = {"tv": (1.1, 1.6), "olv": (1.0, 1.2), "search": (0.8, 1.0), "social": (1.2, 1.0),
        "display": (0.5, 1.0), "audio": (0.9, 1.0), "influencer": (1.5, 1.0)}
ROI_DIRECT_TARGET = {"tv": 0.80, "olv": 0.70, "search": 1.50, "social": 1.40,
                     "display": 0.45, "audio": 0.65, "influencer": 1.10}

BRAND_SHARE = {"tv": 0.55, "olv": 0.20, "social": 0.13, "audio": 0.10, "influencer": 0.02}
AWARENESS_FLOOR = 0.30     # national; each geo's floor varies around it
AWARENESS_LIFT = 0.22      # steady-state lift over the floor at year-1 media pressure
AWARENESS_DECAY = 0.035    # per week, towards the floor (half-life about 19.5 weeks)
BRAND_LAG = 4              # weeks from awareness to sales
BRAND_SALES = 0.035        # baseline sales lift at that steady-state lift
SURVEY_N = 400             # national tracker respondents a week, split by population
SURVEY_MIN_N = 10

SALES_PER_HEAD = 0.075     # CAD per person per week before season, price, etc.
GROWTH = (0.025, 0.010)    # per year: mean and geo spread
SEASON_AMP, SEASON_PEAK_DOY = 0.20, 195
TEMP_EFFECT = 0.012        # log revenue per degree C of temperature anomaly
P0 = 2.99                  # reference regular price per unit (CAD)
PRICE_INCREASES = (("2023-04-03", 0.05), ("2024-03-04", 0.04), ("2025-03-03", 0.03))
ELASTICITY_REGULAR = -0.8  # units, to the regular price
ELASTICITY_PROMO = -2.2    # units, to the promoted price against the regular price
FEATURE_LIFT = 0.15        # revenue lift at 100% of stores featuring the brand
DIST_REF = 80.0            # revenue is proportional to distribution / DIST_REF
PROMO_GROUPS = {"ON": ("ON",), "QC": ("QC",), "West": ("BC", "AB", "MB", "SK"),
                "Atlantic": ("NS", "NB", "NL/PE")}
DIST_STEPS = (("2024-05-06", ("QC",), 7.0), ("2025-02-03", ("ON",), -5.0))
HOLIDAY_LIFT = {"good_friday": 0.04, "victoria_day": 0.12, "st_jean_baptiste": 0.10,
                "canada_day": 0.12, "civic_holiday": 0.10, "labour_day": 0.08,
                "thanksgiving": 0.03, "christmas": -0.05}
HEAT_WAVE = (("2024-07-08", "2024-07-15"), ("BC", "AB"), 5.0)
NOISE = {"geo_ar_rho": 0.5, "geo_ar_sd": 0.03, "national_ar_rho": 0.7,
         "national_ar_sd": 0.015, "iid_sd_median_geo": 0.035, "iid_sd_range": (0.025, 0.10)}
OUTAGE = {"geo": "on_southwest", "dates": ("2024-09-02", "2024-09-09", "2024-09-16"),
          "factor": 0.55}
SPIKE = {"geo": "ab_calgary", "date": "2025-07-07", "share_of_expected": 0.60}

# Planned on-air calendars: (year, week of the year counting from 0, weeks, weight,
# {province: multiplier}). Year y's week w is panel week 52 * (y - 2023) + w.
TV_FLIGHTS = (
    (2023, 9, 5, 1.0, {}), (2023, 18, 6, 1.4, {}), (2023, 26, 4, 0.8, {}),
    (2023, 35, 4, 0.6, {}), (2023, 46, 3, 0.8, {}),
    (2024, 8, 4, 0.8, {}), (2024, 17, 7, 1.2, {"QC": 1.6}), (2024, 27, 5, 1.0, {}),
    (2024, 37, 4, 0.7, {}),
    (2025, 10, 5, 1.0, {}), (2025, 19, 6, 1.5, {}), (2025, 28, 4, 0.6, {"BC": 1.5, "AB": 1.5}),
    (2025, 34, 3, 1.0, {"NS": 0.0, "NB": 0.0, "NL/PE": 0.0}), (2025, 45, 4, 0.7, {}),
)
OLV_WITH_TV_EXTRA_WEEKS = 2  # online video runs with every TV flight and two weeks past it
OLV_SOLO_FLIGHTS = ((2023, 42, 3, 0.8, {}), (2024, 33, 3, 0.8, {}), (2024, 44, 3, 0.8, {}),
                    (2025, 40, 4, 0.8, {}))
AUDIO_FLIGHTS = ((2023, 15, 8, 1.0, {}), (2023, 27, 6, 1.0, {}), (2024, 14, 6, 1.0, {}),
                 (2024, 24, 10, 0.8, {}), (2025, 16, 8, 1.0, {}), (2025, 30, 6, 1.2, {}),
                 (2025, 44, 4, 0.8, {}))
INFLUENCER_BURSTS = ((2023, 20, 2, 1.0, {}), (2023, 30, 2, 1.0, {}), (2023, 48, 2, 1.0, {}),
                     (2024, 12, 2, 1.0, {}), (2024, 26, 2, 1.0, {}), (2024, 40, 2, 1.0, {}),
                     (2025, 18, 2, 1.0, {}), (2025, 29, 2, 1.0, {}), (2025, 47, 2, 1.0, {}))
# Always-on social at four quarterly levels spanning 2.5x, rotated so each level
# lands in a different quarter each year (levels don't follow the season).
SOCIAL_LEVELS = {2023: (0.85, 1.50, 0.60, 1.15), 2024: (1.50, 0.60, 1.15, 0.85),
                 2025: (0.60, 1.15, 0.85, 1.50)}

IDENTIFICATION = {
    "tv": {"designed": "identifiable",
           "why": "14 flights at weights 0.6 to 1.5 with dark weeks between, plus a Quebec "
                  "heavy-up, a western heavy-up and an Atlantic dark flight"},
    "olv": {"designed": "partly identifiable",
            "why": "mostly on air with TV (and two weeks past it); four solo flights at a "
                   "single weight separate it from TV, but its curve shape rests on little"},
    "search": {"designed": "confounded",
               "why": "spend follows demand (season, holidays, promotions, temperature, "
                      "awareness), so an observational model will tend to over-credit it"},
    "social": {"designed": "identifiable",
               "why": "always on at four planned levels spanning 2.5x, rotated across "
                      "quarters so the level doesn't follow the season"},
    "display": {"designed": "not identifiable (curve)",
                "why": "always on at one steady level (weekly spend within a few percent of "
                       "its mean): the data hold one point of its curve, so the shape and "
                       "any spend level away from today are prior-driven"},
    "audio": {"designed": "partly identifiable",
              "why": "spring and summer flights at weights 0.8 to 1.2, overlapping the "
                     "season and partly TV"},
    "influencer": {"designed": "not measurable",
                   "why": "about 1.7% of the budget in nine two-week national bursts; its "
                          "whole effect is a fraction of the weekly noise"},
}


def dates(n: int) -> list[str]:
    return [(START + datetime.timedelta(weeks=i)).isoformat() for i in range(n)]


def week_index(day: str | datetime.date) -> int:
    d = datetime.date.fromisoformat(day) if isinstance(day, str) else day
    return (d - START).days // 7


def _easter(year: int) -> datetime.date:
    """Gregorian Easter Sunday (anonymous Gregorian algorithm)."""
    a, b, c = year % 19, year // 100, year % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l_ = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l_) // 451
    month = (h + l_ - 7 * m + 114) // 31
    day = (h + l_ - 7 * m + 114) % 31 + 1
    return datetime.date(year, month, day)


def _nth_monday(year: int, month: int, n: int) -> datetime.date:
    d = datetime.date(year, month, 1)
    d += datetime.timedelta(days=(7 - d.weekday()) % 7)
    return d + datetime.timedelta(weeks=n - 1)


def holidays(year: int) -> list[tuple[str, datetime.date, tuple[str, ...] | None]]:
    """The long weekends and holidays that move this brand's sales, with the
    provinces they apply to (None: everywhere). Approximate: a shopping
    calendar, not a legal one."""
    victoria = datetime.date(year, 5, 24)
    while victoria.weekday() != 0:
        victoria -= datetime.timedelta(days=1)
    not_qc = tuple(p for p in ("ON", "BC", "AB", "MB", "SK", "NS", "NB", "NL/PE"))
    return [("good_friday", _easter(year) - datetime.timedelta(days=2), None),
            ("victoria_day", victoria, None),
            ("st_jean_baptiste", datetime.date(year, 6, 24), ("QC",)),
            ("canada_day", datetime.date(year, 7, 1), None),
            ("civic_holiday", _nth_monday(year, 8, 1), not_qc),
            ("labour_day", _nth_monday(year, 9, 1), None),
            ("thanksgiving", _nth_monday(year, 10, 2), None),
            ("christmas", datetime.date(year, 12, 25), None)]


def holiday_weeks(n: int) -> list[dict]:
    """Each holiday's shopping week: the week holding the day two days before
    it (for a Monday holiday, the Saturday before the long weekend)."""
    out = []
    for year in range(START.year, START.year + n // 52 + 3):
        for name, day, provs in holidays(year):
            k = week_index(day - datetime.timedelta(days=2))
            if 0 <= k < n:
                out.append({"name": name, "date": day.isoformat(), "week": k,
                            "week_start": dates(n)[k], "provinces": list(provs) if provs else "all",
                            "lift": HOLIDAY_LIFT[name]})
    return out


def _flight_weights(flights, T: int, provinces: list[str]) -> np.ndarray:
    """(G, T) planned weight per geo-week from a flight list; overlapping
    flights take the larger weight. The calendar repeats nowhere: weeks
    past the planned years stay 0 here (the tail repeats year 3 instead)."""
    w = np.zeros((len(provinces), T))
    for year, wk, length, weight, regional in flights:
        k0 = 52 * (year - START.year) + wk
        for gi, p in enumerate(provinces):
            v = weight * regional.get(p, 1.0)
            w[gi, k0:k0 + length] = np.maximum(w[gi, k0:k0 + length], v)
    return w


def olv_flights():
    with_tv = tuple((y, wk, n + OLV_WITH_TV_EXTRA_WEEKS, 1.0, {}) for y, wk, n, _, _ in TV_FLIGHTS)
    return with_tv + OLV_SOLO_FLIGHTS


def _ar1(rng, rho: float, sd: float, shape) -> np.ndarray:
    innov = rng.normal(0, sd, shape)
    out = np.zeros(shape)
    out[..., 0] = innov[..., 0] / math.sqrt(1 - rho ** 2)
    for k in range(1, shape[-1]):
        out[..., k] = rho * out[..., k - 1] + innov[..., k]
    return out


def adstock_weights(c: str) -> np.ndarray:
    alpha, L = ADSTOCK[c]
    w = alpha ** np.arange(L)
    return w / w.sum()


def _adstock(x: np.ndarray, c: str) -> np.ndarray:
    w = adstock_weights(c)
    out = np.zeros_like(x)
    for lag in range(len(w)):
        out[:, lag:] += w[lag] * x[:, :x.shape[1] - lag]
    return out


def _hill(x: np.ndarray, c: str) -> np.ndarray:
    k, s = HILL[c]
    xs = x ** s
    return xs / (xs + k ** s)


def _repeat_year3(a: np.ndarray, T: int) -> np.ndarray:
    """Spend for weeks past the history: year 3 again, as often as needed."""
    out = np.zeros((a.shape[0], T))
    out[:, :N_HIST] = a[:, :N_HIST]
    year3 = a[:, N_HIST - 52:N_HIST]
    for k in range(N_HIST, T):
        out[:, k] = year3[:, (k - N_HIST) % 52]
    return out


def _awareness(inputs: np.ndarray, floor: np.ndarray, a0: np.ndarray) -> np.ndarray:
    """A[t] = floor + (1 - decay) * (A[t-1] - floor) + inputs[t], from A[-1] = a0."""
    A = np.zeros_like(inputs)
    prev = a0.copy()
    for k in range(inputs.shape[1]):
        prev = floor + (1 - AWARENESS_DECAY) * (prev - floor) + inputs[:, k]
        A[:, k] = prev
    return A


def _brand(A: np.ndarray, a0: np.ndarray, floor: np.ndarray, theta: float) -> np.ndarray:
    """theta * (awareness BRAND_LAG weeks earlier - floor); before week 0, a0."""
    lagged = np.concatenate([np.repeat(a0[:, None], BRAND_LAG, axis=1), A[:, :-BRAND_LAG]], axis=1)
    return theta * (lagged - floor[:, None])


@functools.lru_cache(maxsize=1)
def _structure() -> dict:
    """Everything random or planned about the business, for N_HIST + N_TAIL
    weeks, drawn once from SEED in a fixed order. Never mutate the result."""
    rng = np.random.default_rng(SEED)
    T = N_HIST + N_TAIL
    G = len(GEOS)
    t = np.arange(T)
    all_dates = dates(T)
    day = [datetime.date.fromisoformat(d) for d in all_dates]
    doy = np.array([(d + datetime.timedelta(days=3)).timetuple().tm_yday for d in day])
    prov = [g[2] for g in GEOS]
    pop = np.array([g[3] for g in GEOS], dtype=float)
    share = pop / pop.sum()
    pci = np.array([g[4] for g in GEOS])
    clim_mean = np.array([g[5][0] for g in GEOS])
    clim_amp = np.array([g[5][1] for g in GEOS])
    cycle = np.cos(2 * np.pi * (doy - 200) / 365.25)

    # 1. Temperature: climatology plus national and geo anomalies; a western heat wave.
    anomaly = _ar1(rng, 0.6, 1.6, (T,))[None, :] + _ar1(rng, 0.5, 1.2, (G, T))
    hw_dates, hw_provs, hw_deg = HEAT_WAVE
    for d in hw_dates:
        for gi, p in enumerate(prov):
            if p in hw_provs:
                anomaly[gi, week_index(d)] += hw_deg
    temperature = clim_mean[:, None] + clim_amp[:, None] * cycle[None, :] + anomaly

    # 2. Regular price, promotions, shelf price.
    regular = P0 * rng.lognormal(0.0, 0.03, G)[:, None] * np.ones((1, T))
    for d, pct in PRICE_INCREASES:
        lag = rng.integers(0, 4, G)
        for gi in range(G):
            regular[gi, week_index(d) + lag[gi]:] *= 1 + pct
    promo_acv = np.zeros((G, T))
    depth = np.zeros((G, T))
    for group, provs in PROMO_GROUPS.items():
        idx = [gi for gi, p in enumerate(prov) if p in provs]
        k = int(rng.integers(0, 4))
        while k < T:
            d, acv = rng.uniform(0.15, 0.25), rng.uniform(30.0, 60.0)
            for gi in idx:
                a = min(95.0, acv * rng.lognormal(0.0, 0.10))
                promo_acv[gi, k:k + 2] = a
                depth[gi, k:k + 2] = d
            summer = 1 if 18 <= (k % 52) <= 35 else 0
            k += 2 + int(rng.integers(3, 8)) - summer
    price = regular * (1 - depth * promo_acv / 100.0)

    # 3. Distribution (ACV-weighted %, 0-100).
    dist = rng.uniform(72.0, 86.0, G)[:, None] + 2.0 * t[None, :] / 52
    for d, provs, pts in DIST_STEPS:
        for gi, p in enumerate(prov):
            if p in provs:
                dist[gi, week_index(d):] += pts
    dist = np.minimum(dist, 96.0) + rng.normal(0.0, 0.3, (G, T))

    # 4. Holidays (deterministic).
    hol_mult = np.ones((G, T))
    hol_flag = np.zeros((G, T), dtype=int)
    for h in holiday_weeks(T):
        for gi, p in enumerate(prov):
            if h["provinces"] == "all" or p in h["provinces"]:
                hol_mult[gi, h["week"]] *= 1 + h["lift"]
                hol_flag[gi, h["week"]] = 1

    # 5. Baseline revenue without media or brand.
    growth = rng.normal(GROWTH[0], GROWTH[1], G)
    season = 1 + SEASON_AMP * np.cos(2 * np.pi * (doy - SEASON_PEAK_DOY) / 365.25)
    base = (pop[:, None] * 1000 * SALES_PER_HEAD * pci[:, None]
            * (1 + growth[:, None] * t[None, :] / 52) * season[None, :] * hol_mult
            * np.exp(TEMP_EFFECT * anomaly)
            * (regular / P0) ** (1 + ELASTICITY_REGULAR)
            * (price / regular) ** (1 + ELASTICITY_PROMO)
            * (1 + FEATURE_LIFT * promo_acv / 100.0)
            * dist / DIST_REF)

    # 6. Media spend, except search (which follows demand and awareness).
    year = np.minimum(t // 52, 2)  # the tail is rebuilt from year 3 later
    plan = {"tv": _flight_weights(TV_FLIGHTS, T, prov),
            "olv": _flight_weights(olv_flights(), T, prov),
            "audio": _flight_weights(AUDIO_FLIGHTS, T, prov),
            "influencer": _flight_weights(INFLUENCER_BURSTS, T, prov)}
    social_level = np.array([SOCIAL_LEVELS[START.year + int(year[k])][(k % 52) // 13]
                             for k in range(T)])
    plan["social"] = np.ones((G, 1)) * social_level[None, :] * rng.lognormal(0, 0.12, T)[None, :]
    plan["display"] = np.ones((G, 1)) * rng.lognormal(0, 0.03, T)[None, :]
    cost = {c: np.array([1.10 if (p == "QC" and c in ("tv", "olv", "audio")) else 1.0
                         for p in prov]) for c in CHANNELS}
    jitter_sd = {"tv": 0.05, "olv": 0.06, "social": 0.08, "display": 0.03, "audio": 0.06,
                 "influencer": 0.05}
    spend = {}
    parts = {}  # what each geo-week's spend is made of, to rebuild a planned window's counterfactual
    for c in ("tv", "olv", "social", "display", "audio", "influencer"):
        split = share * cost[c] * rng.lognormal(0.0, 0.10, G)
        jitter = rng.lognormal(0.0, jitter_sd[c], (G, T))
        raw = plan[c] * split[:, None] * jitter
        spend[c], scale = _to_budget(raw, c)
        parts[c] = {"split": split, "jitter": jitter, "year_scale": scale, "plan": plan[c]}

    # 7. Saturation references and brand-building inputs (search builds no brand).
    refs = {c: _adstock(spend[c][:, :N_HIST], c).mean(axis=1) for c in spend}
    sat = {c: _hill(_adstock(spend[c], c) / refs[c][:, None], c) for c in spend}
    eta = {c: BRAND_SHARE[c] * AWARENESS_LIFT * AWARENESS_DECAY / sat[c][:, :52].mean()
           for c in BRAND_CHANNELS}
    floor = AWARENESS_FLOOR * rng.lognormal(0.0, 0.08, G)
    inputs = sum(eta[c] * sat[c] for c in BRAND_CHANNELS)
    a0 = floor + inputs[:, :52].mean(axis=1) / AWARENESS_DECAY
    A = _awareness(inputs, floor, a0)

    # 8. Search: queries follow baseline demand and awareness; spend follows queries.
    demand = base / base[:, :N_HIST].mean(axis=1, keepdims=True)
    raw = (share[:, None] * demand * (1 + 2.0 * (A - floor[:, None]))
           * rng.lognormal(0.0, 0.08, (G, T)))
    spend["search"], _ = _to_budget(raw, "search")
    refs["search"] = _adstock(spend["search"][:, :N_HIST], "search").mean(axis=1)

    # 9. Noise (history weeks only; the tail is noise-free) and the survey.
    nat = _ar1(rng, NOISE["national_ar_rho"], NOISE["national_ar_sd"], (N_HIST,))
    geo_ar = _ar1(rng, NOISE["geo_ar_rho"], NOISE["geo_ar_sd"], (G, N_HIST))
    lo, hi = NOISE["iid_sd_range"]
    iid_sd = np.clip(NOISE["iid_sd_median_geo"] * np.sqrt(np.median(pop) / pop), lo, hi)
    noise = nat[None, :] + geo_ar + rng.normal(0.0, 1.0, (G, N_HIST)) * iid_sd[:, None]
    n_resp = np.maximum(SURVEY_MIN_N, np.round(SURVEY_N * share)).astype(int)
    hits = rng.binomial(n_resp[:, None], np.clip(A[:, :N_HIST], 0, 1))
    return {"T": T, "dates": all_dates, "provinces": prov, "population": pop, "share": share,
            "temperature": temperature, "anomaly": anomaly, "regular": regular, "price": price,
            "promo_acv": promo_acv, "distribution": dist, "holiday": hol_flag, "base": base,
            "spend": spend, "refs": refs, "eta": eta, "floor": floor, "a0": a0,
            "awareness": A, "noise": noise, "iid_sd": iid_sd, "survey_n": n_resp,
            "survey_hits": hits, "growth": growth, "parts": parts}


def _to_budget(raw: np.ndarray, c: str) -> tuple[np.ndarray, list[float]]:
    """Scale each planned year to its annual budget exactly (before rounding
    to cents); weeks past the history repeat year 3. Also returns each
    year's scale factor."""
    out = raw.copy()
    scale = []
    for y in range(3):
        sl = slice(52 * y, 52 * (y + 1))
        tot = out[:, sl].sum()
        scale.append(ANNUAL_BUDGET[c] / tot if tot else 0.0)
        out[:, sl] *= scale[-1]
    return np.round(_repeat_year3(out, raw.shape[1]), 2), scale


@functools.lru_cache(maxsize=1)
def _params() -> dict:
    """Betas solved so each channel's direct ROI over the history is exactly
    its target without noise; theta from the brand-sales lift."""
    s = _structure()
    h = slice(0, N_HIST)
    beta = {}
    for c in CHANNELS:
        sat = _hill(_adstock(s["spend"][c], c) / s["refs"][c][:, None], c)
        beta[c] = ROI_DIRECT_TARGET[c] * s["spend"][c][:, h].sum() / (s["base"][:, h] * sat[:, h]).sum()
    return {"beta": beta, "theta": BRAND_SALES / AWARENESS_LIFT}


def simulate(off_all: tuple[str, ...] = (), mult: dict[str, float] | None = None,
             observed: bool = True, weeks: int = N_HIST,
             spend_override: dict[str, np.ndarray] | None = None) -> dict:
    """The panel for ``weeks`` weeks (history, then noise-free tail weeks that
    repeat year 3's spend). ``off_all`` switches channels off and ``mult``
    scales their spend, in every geo and every history week; other channels
    keep their observed spend, and the saturation references stay the
    history's. ``observed`` adds the noise and the two anomalies (history
    weeks only); without it, the expected panel. ``spend_override``
    replaces channels' whole (geo, week) spend arrays (at least ``weeks``
    long), for a planned window's without-the-change run."""
    if not N_HIST <= weeks <= N_HIST + N_TAIL:
        raise ValueError(f"weeks must be between {N_HIST} and {N_HIST + N_TAIL}")
    s, p = _structure(), _params()
    spend = {c: s["spend"][c][:, :weeks].copy() for c in CHANNELS}
    for c, arr in (spend_override or {}).items():
        spend[c] = np.array(arr, dtype=float)[:, :weeks].copy()
    for c, m in (mult or {}).items():
        spend[c][:, :N_HIST] *= m
    for c in off_all:
        spend[c][:, :N_HIST] = 0.0
    sat = {c: _hill(_adstock(spend[c], c) / s["refs"][c][:, None], c) for c in CHANNELS}
    inputs = sum(s["eta"][c] * sat[c] for c in BRAND_CHANNELS)
    A = _awareness(inputs, s["floor"], s["a0"])
    brand = _brand(A, s["a0"], s["floor"], p["theta"])
    base = s["base"][:, :weeks]
    direct = {c: p["beta"][c] * base * sat[c] for c in CHANNELS}
    m = np.ones_like(base)
    spike = np.zeros_like(base)
    if observed:
        m[:, :N_HIST] = np.exp(s["noise"])
        gi = GEO_CODES.index(OUTAGE["geo"])
        for d in OUTAGE["dates"]:
            m[gi, week_index(d)] *= OUTAGE["factor"]
        gi, k = GEO_CODES.index(SPIKE["geo"]), week_index(SPIKE["date"])
        # A fixed amount (a share of that week's baseline), the same in every scenario.
        spike[gi, k] = SPIKE["share_of_expected"] * base[gi, k]
    revenue = (base * (1 + brand) + sum(direct.values())) * m + spike
    return {"dates": dates(weeks), "geos": list(GEO_CODES), "revenue": revenue, "spend": spend,
            "awareness": A, "brand": base * brand * m, "base": base * m,
            "direct": {c: direct[c] * m for c in CHANNELS}, "spike": spike, "sat": sat}


def roi_truth() -> dict:
    """True ROIs over the 156 history weeks, all geos summed, as the
    exporters compute ROI (incremental outcome over the fit's weeks / spend
    over the same weeks), with the realised noise and anomalies:

    - ``direct``: the channel's own term in the outcome equation / spend
      (its short-term effect; an engine without a brand pathway reports
      its own term, which may absorb brand effects);
    - ``switch_off``: (revenue - revenue with the channel off in every
      history week and geo) / spend. It includes the brand effect the
      channel builds and that reaches sales within the 156 weeks;
    - ``long_term``: switch_off plus what the history's spend still adds
      in the 104 weeks after it (noise-free, spend continuing as in year 3
      in both scenarios);
    - mROI the way the exporters compute it: (outcome at 1.01x spend -
      outcome at 1x) / (0.01 x spend), direct and switch-off.
    """
    full = simulate()
    total = full["revenue"].sum()
    long_full = simulate(weeks=N_HIST + N_TAIL)["revenue"].sum()
    out = {"weeks": N_HIST, "spend": {}, "direct": {}, "switch_off": {}, "brand_in_window": {},
           "long_term": {}, "mroi_direct": {}, "mroi_switch_off": {}, "direct_noise_free": {}}
    expected = simulate(observed=False)
    for c in CHANNELS:
        sp = float(full["spend"][c].sum())
        out["spend"][c] = sp
        out["direct"][c] = float(full["direct"][c].sum()) / sp
        out["direct_noise_free"][c] = float(expected["direct"][c].sum()) / sp
        cf = simulate(off_all=(c,))
        out["switch_off"][c] = float(total - cf["revenue"].sum()) / sp
        out["brand_in_window"][c] = out["switch_off"][c] - out["direct"][c]
        cf_long = simulate(off_all=(c,), weeks=N_HIST + N_TAIL)["revenue"].sum()
        out["long_term"][c] = float(long_full - cf_long) / sp
        up = simulate(mult={c: 1.01})
        out["mroi_switch_off"][c] = float(up["revenue"].sum() - total) / (0.01 * sp)
        out["mroi_direct"][c] = float(up["direct"][c].sum() - full["direct"][c].sum()) / (0.01 * sp)
    return out


VIEWS = {"video": ("tv", "olv")}


def view_truth() -> dict:
    """Each combined view's true ROI over the 156 history weeks: direct is
    the members' own terms summed (they add) over their combined spend;
    switch-off turns every member off together, by definition. In business D
    awareness is linear in the media inputs and brand linear in awareness,
    so this equals the members' switch-off outcomes summed (checked in
    tests/test_plan_changes.py); in business E, with log-scale effects, it
    doesn't."""
    full = simulate()
    total = full["revenue"].sum()
    out = {"note": "Combined views (plan change C): direct = members' own terms summed / "
                   "combined spend; switch_off = (revenue - revenue with every member off "
                   "together) / combined spend."}
    for name, members in VIEWS.items():
        sp = float(sum(full["spend"][c].sum() for c in members))
        direct = float(sum(full["direct"][c].sum() for c in members)) / sp
        so = float(total - simulate(off_all=members)["revenue"].sum()) / sp
        out[name] = {"members": list(members), "spend": sp, "direct": direct,
                     "switch_off": so, "brand_in_window": so - direct}
    return out


CURVE_MULTIPLIERS = (0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 1.75, 2.0, 2.5, 3.0)  # export_common's


def curve_truth() -> dict:
    """Incremental revenue over the history with each channel's spend scaled
    by m in every geo and week, against the channel switched off: total
    (direct plus brand within the window) and direct only."""
    out = {}
    for c in CHANNELS:
        cf = simulate(off_all=(c,))
        rows = []
        for m in CURVE_MULTIPLIERS:
            x = simulate(mult={c: m})
            rows.append({"multiplier": m, "spend": float(x["spend"][c].sum()),
                         "incremental_total": float(x["revenue"].sum() - cf["revenue"].sum()),
                         "incremental_direct": float(x["direct"][c].sum())})
        out[c] = rows
    return out


def planned_windows() -> list[dict]:
    """Every go-dark or spend-change window in the planned calendars, with
    the weight each treated geo-week would have had without the change:

    - TV flights with a regional multiplier (Quebec heavy-up 2024, western
      heavy-up 2025, Atlantic dark 2025): the treated provinces' geos in
      the flight's weeks; without the change, the flight's national weight;
    - social's quarterly level changes (national, every geo): each quarter
      after the first; without the change, the previous quarter's level.

    Weights are relative to the plan; ``window_counterfactual_spend`` turns
    them into spend."""
    prov = [g[2] for g in GEOS]
    out = []
    for year, wk, n, weight, regional in TV_FLIGHTS:
        if not regional:
            continue
        k = 52 * (year - START.year) + wk
        geos = [gi for gi, p in enumerate(prov) if p in regional]
        mults = sorted({regional[prov[gi]] for gi in geos})
        kind = "go_dark" if mults == [0.0] else "spend_change"
        out.append({"id": f"tv_{'_'.join(sorted(regional)).replace('/', '')}_{year}_w{wk}".lower(),
                    "channel": "tv", "kind": kind, "geo_index": geos, "weeks": list(range(k, k + n)),
                    "plan_factor_without_change": {"type": "set_weight", "weight": weight},
                    "describe": f"TV flight at weight {weight} with {regional} in those provinces; "
                                f"without the change, weight {weight} there too"})
    quarters = [(y, q) for y in sorted(SOCIAL_LEVELS) for q in range(4)]
    for i in range(1, len(quarters)):
        (y0, q0), (y, q) = quarters[i - 1], quarters[i]
        before, level = SOCIAL_LEVELS[y0][q0], SOCIAL_LEVELS[y][q]
        k = 52 * (y - START.year) + 13 * q
        out.append({"id": f"social_{y}_q{q + 1}", "channel": "social", "kind": "spend_change",
                    "geo_index": list(range(len(GEOS))), "weeks": list(range(k, k + 13)),
                    "plan_factor_without_change": {"type": "scale", "factor": before / level},
                    "describe": f"social at level {level} in {y} Q{q + 1}; without the change, "
                                f"the previous quarter's level {before} (national: no "
                                "untreated geos)"})
    return out


def window_counterfactual_spend(w: dict) -> np.ndarray:
    """The channel's (geo, week) spend over all N_HIST + N_TAIL weeks with
    the window's change undone: the treated geo-weeks get the planned weight
    without the change, times the same geo split, weekly jitter and yearly
    budget scale as the observed spend (the year is not re-scaled to the
    budget), rounded to cents. Every other geo-week is as observed."""
    s = _structure()
    c = w["channel"]
    parts = s["parts"][c]
    out = s["spend"][c].copy()
    f = w["plan_factor_without_change"]
    for k in w["weeks"]:
        for gi in w["geo_index"]:
            plan = f["weight"] if f["type"] == "set_weight" else parts["plan"][gi, k] * f["factor"]
            out[gi, k] = round(plan * parts["split"][gi] * parts["jitter"][gi, k]
                               * parts["year_scale"][k // 52], 2)
    return out


def window_truth() -> list[dict]:
    """The generator's own lift for each planned window, noise-free: revenue
    with the window as it happened minus revenue with the change undone
    (``window_counterfactual_spend``), summed over the treated geos and the
    measured weeks (the changed weeks plus a cool-down of the channel's
    adstock length minus one week, so its carryover has fully run out).
    Brand effects outlast that cool-down: what comes after it, to the end of
    the noise-free tail, is ``lift_after_measured_weeks``. A go-dark lift is
    negative. Never derived from ROI x spend."""
    T = N_HIST + N_TAIL
    actual = simulate(observed=False, weeks=T)
    out = []
    for w in planned_windows():
        c = w["channel"]
        cf_spend = window_counterfactual_spend(w)
        cf = simulate(observed=False, weeks=T, spend_override={c: cf_spend})
        cool = ADSTOCK[c][1] - 1
        k0, k1 = w["weeks"][0], w["weeks"][-1] + 1 + cool
        g = w["geo_index"]
        diff = actual["revenue"][g] - cf["revenue"][g]
        dspend = float((actual["spend"][c][g][:, w["weeks"]] - cf_spend[g][:, w["weeks"]]).sum())
        out.append({
            "id": w["id"], "channel": c, "kind": w["kind"], "describe": w["describe"],
            "geos": [GEO_CODES[i] for i in g],
            "changed_weeks": {"first": dates(T)[w["weeks"][0]], "last": dates(T)[w["weeks"][-1]],
                              "n": len(w["weeks"]), "panel_weeks": w["weeks"]},
            "cool_down_weeks": cool,
            "measured_weeks": {"first": dates(T)[k0], "last": dates(T)[k1 - 1], "n": k1 - k0,
                               "past_history": max(0, k1 - N_HIST)},
            "spend_actual": float(actual["spend"][c][g][:, w["weeks"]].sum()),
            "spend_without_change": float(cf_spend[g][:, w["weeks"]].sum()),
            "spend_change": dspend,
            "lift": float(diff[:, k0:k1].sum()),
            "lift_direct": float((actual["direct"][c][g] - cf["direct"][c][g])[:, k0:k1].sum()),
            "lift_after_measured_weeks": float(diff[:, k1:].sum()),
        })
    return out


def identification_stats() -> dict:
    """The numbers behind IDENTIFICATION, from the history's spend."""
    s = _structure()
    h = slice(0, N_HIST)
    nat_base = s["base"][:, h].sum(axis=0)
    out = {}
    for c in CHANNELS:
        nat = s["spend"][c][:, h].sum(axis=0)
        on = nat[nat > 0]
        geo_week = s["spend"][c][:, h]
        rel = (geo_week / geo_week.mean(axis=1, keepdims=True))[geo_week > 0]
        out[c] = {"on_air_weeks": int((nat > 0).sum()),
                  "share_of_budget": ANNUAL_BUDGET[c] / sum(ANNUAL_BUDGET.values()),
                  "national_on_air_p90_over_p10": float(np.percentile(on, 90) / np.percentile(on, 10)),
                  "national_on_air_cv": float(on.std() / on.mean()),
                  "geo_week_on_air_p90_over_p10": float(np.percentile(rel, 90) / np.percentile(rel, 10)),
                  "corr_with_baseline_sales": float(np.corrcoef(nat, nat_base)[0, 1]),
                  **IDENTIFICATION[c]}
    tv = s["spend"]["tv"][:, h].sum(axis=0)
    olv = s["spend"]["olv"][:, h].sum(axis=0)
    out["olv"]["corr_with_tv"] = float(np.corrcoef(tv, olv)[0, 1])
    out["olv"]["solo_weeks"] = int(((olv > 0) & (tv == 0)).sum())
    return out


def write_csv(path: Path, sim: dict) -> None:
    s = _structure()
    h = N_HIST
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["date", "geo", "revenue", *[f"{c}_spend" for c in CHANNELS], "price",
                    "promo_acv", "distribution_acv", "holiday", "temperature", "awareness"])
        for k, d in enumerate(sim["dates"][:h]):
            lo = max(0, k - 3)
            for i, g in enumerate(GEO_CODES):
                # A 4-week rolling tracker: pooled respondents over up to 4 weeks.
                aw = s["survey_hits"][i, lo:k + 1].sum() / (s["survey_n"][i] * (k + 1 - lo))
                w.writerow([d, g, f"{sim['revenue'][i, k]:.2f}",
                            *[f"{sim['spend'][c][i, k]:.2f}" for c in CHANNELS],
                            f"{s['price'][i, k]:.3f}", f"{s['promo_acv'][i, k]:.1f}",
                            f"{s['distribution'][i, k]:.1f}", int(s["holiday"][i, k]),
                            f"{s['temperature'][i, k]:.1f}", f"{aw:.3f}"])


def write_geos(path: Path) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["geo", "name", "province", "population"])
        for code, name, prov, pop, _, _ in GEOS:
            w.writerow([code, name, prov, pop * 1000])


def _calendar(flights, name: str) -> list[dict]:
    rows = []
    for year, wk, length, weight, regional in flights:
        k = 52 * (year - START.year) + wk
        rows.append({"start": dates(N_HIST)[k], "week": k, "weeks": length, "weight": weight,
                     **({"regional_multiplier": regional} if regional else {})})
    return rows


def truth(sim: dict) -> dict:
    s, p = _structure(), _params()
    h = slice(0, N_HIST)
    r = roi_truth()
    all_off = simulate(off_all=CHANNELS)
    total = float(sim["revenue"].sum())
    nf = simulate(observed=False)
    return {
        "note": "Simulated by scripts/generate_business_d.py. Not a real business.",
        "seed": SEED,
        "history": {"weeks": N_HIST, "start": sim["dates"][0], "end": sim["dates"][N_HIST - 1],
                    "geos": len(GEO_CODES), "date_is": "week start (Monday)"},
        "roi_definitions": {
            "roi_direct": "the channel's own term in the outcome equation over the 156 weeks, "
                          "all geos, / its spend, with the realised noise (hb's own-effect ROI "
                          "if its term held only the short-term effect)",
            "roi_direct_target": "the same without noise: exact by construction",
            "roi_switch_off": "(revenue - revenue with the channel off in every history week "
                              "and geo, other spend as observed) / spend, realised noise and "
                              "anomalies: what every engine's ROI means (docs/learnings/"
                              "engines.md). Includes brand effects that reach sales within "
                              "the 156 weeks",
            "roi_brand_in_window": "roi_switch_off - roi_direct: the brand pathway's share",
            "roi_long_term": "roi_switch_off plus the history's spend's effect in the 104 "
                             "weeks after it (noise-free; spend in those weeks repeats year 3 "
                             "in both scenarios). No engine reports this; it is the effect a "
                             "156-week window misses",
            "mroi": "(outcome at 1.01x spend - outcome at 1x) / (0.01 x spend), as the "
                    "exporters compute it"},
        "roi_direct_target": ROI_DIRECT_TARGET,
        "roi_direct": r["direct"],
        "roi_switch_off": r["switch_off"],
        "roi_brand_in_window": r["brand_in_window"],
        "roi_long_term": r["long_term"],
        # Documentation only: the same figures, arranged per channel.
        "roi_split": {
            "note": "Each channel's ROI split into its direct (short-term, own-term) part and "
                    "its brand-mediated part (through awareness). The fitted models measure "
                    "media's short-term effect, so recovery is judged against direct; brand "
                    "attribution to media is planned for v0.10. direct + brand_in_window = "
                    "switch_off; brand_after_window = long_term - switch_off. Computed from "
                    "the figures above, nothing new.",
            **{c: {"direct": r["direct"][c],
                   "brand_in_window": r["brand_in_window"][c],
                   "switch_off": r["switch_off"][c],
                   "brand_after_window": r["long_term"][c] - r["switch_off"][c],
                   "long_term": r["long_term"][c],
                   "brand_share_of_switch_off": (r["brand_in_window"][c] / r["switch_off"][c]
                                                 if r["switch_off"][c] else 0.0)}
               for c in CHANNELS}},
        # Documentation only (plan change C, 2026-12-09): combined views.
        "views": view_truth(),
        "mroi_direct": r["mroi_direct"],
        "mroi_switch_off": r["mroi_switch_off"],
        "spend_history": r["spend"],
        "revenue_history": total,
        "decomposition_history": {
            "note": "Shares of observed revenue over the 156 weeks. direct + brand_from_media "
                    "+ baseline + spike = 1. brand_from_media is the revenue lost if every "
                    "channel were off minus the direct terms; brand from the awareness the "
                    "brand already had at the start is baseline.",
            "direct": {c: float(sim["direct"][c].sum()) / total for c in CHANNELS},
            "all_media_switch_off": float(total - all_off["revenue"].sum()) / total,
            "brand_from_media": float(total - all_off["revenue"].sum()
                                      - sum(sim["direct"][c].sum() for c in CHANNELS)) / total,
            "spike": float(sim["spike"].sum()) / total},
        "adstock": {c: {"form": "geometric", "normalised": True, "alpha": ADSTOCK[c][0],
                        "n_weights": ADSTOCK[c][1],
                        "weights": [float(x) for x in adstock_weights(c)],
                        "pymc_marketing": {"adstock": "geometric", "l_max": ADSTOCK[c][1],
                                           "normalize": True},
                        "meridian": {"max_lag": ADSTOCK[c][1] - 1}}
                    for c in CHANNELS},
        "adstock_convention": ("w[l] = alpha**l / sum_{j<L} alpha**j for l = 0..L-1, L = "
                               "n_weights; lag 0 is the week of spend; spend before "
                               "2023-01-02 is zero (as the engines see it). PyMC-Marketing "
                               "l_max = L; Meridian max_lag = L - 1 (max_lag + 1 weights)."),
        "saturation": {c: {"form": "hill", "half_saturation": HILL[c][0], "slope": HILL[c][1],
                           "x": "adstocked spend / its mean over the 156 weeks in that geo",
                           "reference_by_geo": dict(zip(GEO_CODES,
                                                        map(float, s["refs"][c]))),
                           "beta": p["beta"][c]}
                       for c in CHANNELS},
        "outcome_equation": ("revenue = B * (1 + brand + sum_c beta_c * sat_c) * exp(noise) * "
                             "outage + spike; direct_c = B * beta_c * sat_c * exp(noise) * "
                             "outage"),
        "brand_pathway": {
            "awareness": ("A[t] = floor + (1 - decay) * (A[t-1] - floor) + sum_c eta_c * "
                          "sat_c[t], per geo, from A[-1] = a0"),
            "sales": "brand[t] = theta * (A[t - lag] - floor), A before week 0 = a0",
            "channels": list(BRAND_CHANNELS),
            "share_of_brand_building_at_year1_pressure": BRAND_SHARE,
            "eta": s["eta"], "decay_per_week": AWARENESS_DECAY,
            "half_life_weeks": math.log(0.5) / math.log(1 - AWARENESS_DECAY),
            "lag_weeks": BRAND_LAG, "theta": p["theta"],
            "floor_by_geo": dict(zip(GEO_CODES, map(float, s["floor"]))),
            "a0_by_geo": dict(zip(GEO_CODES, map(float, s["a0"]))),
            "steady_state_lift": AWARENESS_LIFT, "sales_lift_at_steady_state": BRAND_SALES,
            "observed_series": ("awareness column: a 4-week rolling tracker, pooled "
                                "respondents, about 400 a week nationally split by "
                                "population (at least 10 a geo)"),
            "survey_n_per_week_by_geo": dict(zip(GEO_CODES, map(int, s["survey_n"]))),
            "true_awareness_mean_history": float(nf["awareness"][:, h].mean()),
            "search_link": ("search queries (so search spend) rise 2% per awareness point "
                            "above the floor; switch-off holds search spend as observed, so "
                            "this path is not in any channel's ROI"),
            "control_warning": ("awareness is a mediator: putting it in a model as a control "
                                "takes the brand pathway out of the media channels' ROI")},
        "baseline": {"sales_per_head_cad": SALES_PER_HEAD, "growth_per_year_mean_sd": GROWTH,
                     "growth_by_geo": dict(zip(GEO_CODES, map(float, s["growth"]))),
                     "season": f"1 + {SEASON_AMP} * cos(2 pi (day of year - "
                               f"{SEASON_PEAK_DOY}) / 365.25), mid-week day",
                     "temperature_effect": f"exp({TEMP_EFFECT} * anomaly in deg C)",
                     "price": {"reference": P0, "increases": PRICE_INCREASES,
                               "elasticity_regular_units": ELASTICITY_REGULAR,
                               "elasticity_promo_units": ELASTICITY_PROMO,
                               "revenue_factor": "(regular / P0)**(1 + e_regular) * "
                                                 "(price / regular)**(1 + e_promo)"},
                     "feature_lift_at_100_acv": FEATURE_LIFT,
                     "distribution": f"revenue proportional to distribution_acv / {DIST_REF}",
                     "distribution_steps": DIST_STEPS,
                     "promo_groups": PROMO_GROUPS,
                     "holiday_lift": HOLIDAY_LIFT,
                     "holiday_rule": "lift on the week holding the day two days before the "
                                     "holiday; the holiday column flags those weeks",
                     "heat_wave": {"weeks": HEAT_WAVE[0], "provinces": HEAT_WAVE[1],
                                   "degrees": HEAT_WAVE[2]}},
        "holidays": holiday_weeks(N_HIST),
        "noise": {**NOISE, "iid_sd_by_geo": dict(zip(GEO_CODES, map(float, s["iid_sd"])))},
        "anomalies": [
            {"kind": "data outage", "geo": OUTAGE["geo"], "weeks": list(OUTAGE["dates"]),
             "what": f"revenue reported at {OUTAGE['factor']:.0%} of actual: a retail "
                     "banner's point-of-sale feed was missing. Media and sales were normal.",
             "in_truth": "ROIs use revenue as reported, as an engine would see it"},
            {"kind": "one-off spike", "geo": SPIKE["geo"], "week": SPIKE["date"],
             "what": f"a one-off bulk order for an event, worth {SPIKE['share_of_expected']:.0%} "
                     "of that week's baseline revenue, unrelated to media",
             "amount": float(sim["spike"].sum()),
             "in_truth": "additive, so it cancels in every switch-off comparison"}],
        "calendars": {"tv": _calendar(TV_FLIGHTS, "tv"), "olv": _calendar(olv_flights(), "olv"),
                      "audio": _calendar(AUDIO_FLIGHTS, "audio"),
                      "influencer": _calendar(INFLUENCER_BURSTS, "influencer"),
                      "social_quarterly_levels": {str(y): v for y, v in SOCIAL_LEVELS.items()},
                      "display": "always on, one level",
                      "search": "always on, follows demand",
                      "note": "week is the panel week (0 = 2023-01-02); weights are relative "
                              "within a channel; each year is scaled to annual_budget"},
        "annual_budget": ANNUAL_BUDGET,
        "planned_windows_note": (
            "Lift per planned window, from the generator itself (window_truth): noise-free "
            "revenue as it happened minus revenue with the change undone, over the treated "
            "geos and the measured weeks (changed weeks plus a cool-down of the channel's "
            "adstock length minus one week; weeks past 2025-12-22 come from the noise-free "
            "tail). Brand effects continue after that: lift_after_measured_weeks. spend_change "
            "and lift are as happened minus without the change, so a go-dark gives negative "
            "numbers. Social's windows are national (no untreated geos): an engine can't "
            "measure them as geo tests; they are listed because they are planned changes."),
        "planned_windows": window_truth(),
        "identification": identification_stats(),
        "curves": curve_truth(),
    }


def main() -> None:
    sim = simulate()
    OUT.mkdir(parents=True, exist_ok=True)
    write_csv(OUT / "weekly.csv", sim)
    write_geos(OUT / "geos.csv")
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
