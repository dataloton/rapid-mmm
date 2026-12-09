# Sample business D: the flagship dataset

Simulated, not a real business. A made-up Canadian ready-to-drink iced tea
brand, sold through grocery and convenience stores, with known true
effects. It is meant to be the dataset that exercises everything rapid-mmm
does at once: geo models, flighted and always-on media, controls, a brand
pathway that a short-term model can't see, channels that can and can't be
identified on purpose, and data problems to diagnose.

- Generator: [`scripts/generate_business_d.py`](../../scripts/generate_business_d.py),
  **SEED 9201**, fixed before any fit. Every random draw comes from this
  seed in one fixed order, so the files are byte-identical on every run.
- Data: [`data/business_d/`](../../data/business_d/): `weekly.csv` (the
  panel), `geos.csv` (regions and populations), `truth.json` (every true
  parameter and ROI), `workspace.json` (for the server's geo tools),
  `configs/` (hb and PyMC-Marketing fit configs) and `fit_plan.json` (fit
  settings and pass criteria, written before any fit).
- Tests: [`tests/test_business_d.py`](../../tests/test_business_d.py).

```
python scripts/generate_business_d.py      # rewrites data/business_d/ (not configs or fit_plan)
```

## Shape

- **156 weeks**, 2023-01-02 to 2025-12-22; `date` is the week start (Monday).
- **18 regions** covering the ten provinces (territories left out): Ontario
  in five (Toronto, Ottawa, Hamilton and Niagara, Southwestern, rest),
  Quebec in three (Montreal, Quebec City, rest), British Columbia in two,
  Alberta in three, then Manitoba, Saskatchewan, Nova Scotia, New Brunswick,
  and Newfoundland and Labrador with PEI. Populations in `geos.csv` are
  rounded orders of magnitude (about 36.9 million in all), not census
  figures. Sales per head differ by region (Quebec lowest, the West highest).
- Revenue about CAD 171 million a year; media about CAD 9 million a year
  (5.3% of revenue).

`weekly.csv` columns: `date`, `geo`, `revenue` (CAD), seven
`<channel>_spend` columns (CAD), `price` (average shelf price paid per
unit, CAD), `promo_acv` (% of stores, weighted by volume, featuring or
displaying the brand), `distribution_acv` (% weighted distribution),
`holiday` (1 in a long weekend's shopping week), `temperature` (weekly mean,
degrees C) and `awareness` (aided brand awareness from a 4-week rolling
tracker, 0 to 1).

## Channels and what each one tests

| Channel | Budget a year | Behaviour | What it tests | Designed |
|---|---:|---|---|---|
| `tv` | 3.2 M | 14 national flights at weights 0.6 to 1.5, dark weeks between; a Quebec heavy-up (2024), a western heavy-up (2025) and an Atlantic dark flight (2025). Long carryover (alpha 0.70, 13 weights), S-shaped curve (Hill slope 1.6). Biggest brand builder. | Long carryover, S-curves, flights, geo variation, brand effects beyond short-term ROI | identifiable |
| `olv` (online video) | 1.4 M | Runs with every TV flight and two weeks past it, plus four solo flights at one weight. Alpha 0.55, 8 weights. Builds brand. | Separating two channels that mostly move together (correlation with TV 0.58, 40 solo weeks) | partly identifiable |
| `search` | 1.3 M | Always on; spend follows queries, which follow baseline demand (season, holidays, promotions, temperature) and awareness. Short carryover (alpha 0.10, 3 weights). Builds no brand. | Demand-driven spend: correlation with baseline sales 0.95, so observational models tend to over-credit it | confounded |
| `social` (paid social) | 1.4 M | Always on at four planned quarterly levels spanning 2.5x, rotated so a level lands in a different quarter each year. Alpha 0.30, 5 weights. Some brand building. | A curve the data can pin down (p90/p10 of on-air spend 2.7, uncorrelated with the season) | identifiable |
| `display` | 0.75 M | Always on at one steady level (weekly spend within a few percent of its mean). Alpha 0.20, 4 weights. Heavily saturated (half-saturation at half its usual level). No brand. | A curve the data can't identify: one point of the curve, so its shape and mROI are prior-driven | not identifiable (curve) |
| `audio` (radio and streaming) | 0.8 M | Spring and summer flights (and one autumn flight) at weights 0.8 to 1.2, overlapping the season and partly TV. Alpha 0.40, 6 weights. Builds brand. | Flighted spend that coincides with the seasonal peak | partly identifiable |
| `influencer` | 0.15 M | Nine two-week national bursts; 1.7% of the budget. Alpha 0.30, 4 weights. A little brand building. | A small channel whose whole effect is a fraction of the weekly noise | not measurable |

Quebec costs 10% more per head for TV, online video and audio (French
production). Every year of every channel is scaled to its annual budget
exactly (to the cent, before rounding). The planned calendars are in
`truth.json` under `calendars`, and the tests check the data follows them
week by week.

### Identification, by design

| Channel | On-air weeks | p90/p10 of on-air weekly spend | Correlation with baseline sales |
|---|---:|---:|---:|
| tv | 64 | 2.21 | 0.35 |
| olv | 104 | 1.24 | 0.49 |
| search | 156 | 1.68 | 0.95 |
| social | 156 | 2.66 | -0.10 |
| display | 156 | 1.08 | -0.03 |
| audio | 48 | 1.36 | 0.49 |
| influencer | 18 | 1.02 | 0.15 |

National weekly spend, from `truth.json` `identification` (geo-week
figures are there too). TV and social clear the repo's spend-level rule
(levels spanning at least 2x); display and influencer are far from it, on
purpose. At about 5% noise per geo-week (below), curve shapes are weakly
identified even where spend varies (see
[learnings](../learnings/engines.md)); this dataset makes the contrast
deliberate rather than accidental.

## Controls

- **Price**: a regular price around CAD 2.99 that rises 5% (April 2023), 4%
  (March 2024) and 3% (March 2025), each region a few weeks apart; the
  shelf price paid drops in promotions. Units respond with elasticity -0.8
  to the regular price and -2.2 to the promoted price against it.
- **Promotion**: two-week retailer promotions by banner region (Ontario,
  Quebec, West, Atlantic) every 5 to 9 weeks (a week more often in
  summer), 15 to 25% off in 30 to 60% of stores; featuring lifts revenue
  15% at full coverage. About 30% of geo-weeks have a promotion.
- **Distribution**: 72 to 86% at the start, gaining 2 points a year; a new
  listing in Quebec (+7 points from May 2024) and a lost listing in Ontario
  (-5 points from February 2025). Revenue is proportional to distribution.
- **Seasonality**: a summer peak (+/-20%, peaking mid-July).
- **Canadian holidays**: Good Friday, Victoria Day, Saint-Jean-Baptiste
  (Quebec), Canada Day, the August civic holiday (not Quebec), Labour Day,
  Thanksgiving and Christmas, each on the week holding the day two days
  before it (the long weekend's shopping days). Effects range from +12%
  (Victoria Day, Canada Day) to -5% (Christmas). The `holiday` column is a
  single flag, so it can't carry the different effects: a realistic
  limitation of a common encoding.
- **Weather**: weekly temperature from each region's climate plus national
  and regional anomalies, and a two-week western heat wave in July 2024
  (+5 degrees). Revenue rises 1.2% per degree above normal.

## Brand pathway

The brand channels (TV, online video, social, audio, influencer) build
aided awareness. Per region:

    A[t] = floor + (1 - 0.035) * (A[t-1] - floor) + sum_c eta_c * sat_c[t]
    revenue lift from brand = theta * (A[t - 4] - floor)

Awareness decays towards a floor (about 30%) with a half-life of 19.5
weeks; at year-1 media pressure it sits 22 points above the floor (true
mean over the history 52%), worth 3.5% of baseline sales four weeks later.
TV does 55% of the brand building at that pressure, online video 20%,
social 13%, audio 10%, influencer 2%. Higher awareness also raises search
queries, so search spend.

So a channel's effect has a short-term part (its own term) and a brand
part that builds over months. Over the 156 weeks the brand part is about a
third of all media-driven revenue (2.6% of revenue against 4.9% for the
direct terms). Part of it falls after the history ends: `roi_long_term`.

The `awareness` column is what a tracker would report: about 400
respondents a week nationally, split by population (at least 10 a region),
pooled over 4 weeks. Large regions track the truth closely; small ones are
noisy. **Don't use awareness as a control** if you want media's total
effect: it is a mediator, and controlling for it takes the brand pathway
out of the media channels.

## Noise and anomalies

Revenue is multiplied by exp(e), with e a national AR(1) shock (rho 0.7,
sd 0.015), a regional AR(1) shock (rho 0.5, sd 0.03) and independent noise
whose sd shrinks with population (0.025 to 0.10, 0.035 for the median
region): about 5% per geo-week in all, more in small regions.

Two anomalies, for data diagnosis:

1. **Data outage**: Southwestern Ontario, weeks of 2024-09-02, -09 and -16.
   Revenue is reported at 55% of actual because a retail banner's
   point-of-sale feed was missing. Media and real sales were normal.
2. **One-off spike**: Calgary, week of 2025-07-07. A bulk order for an event
   worth 60% of that week's baseline revenue, unrelated to media.

The true ROIs use revenue as reported (an engine sees the outage); the
spike is additive, so it cancels in every switch-off comparison.

## The truth

All in `truth.json`. ROI is computed the way the exporters compute it:
incremental revenue over the 156 weeks, all regions summed, divided by
spend over the same weeks, with the realised noise.

| Channel | Spend, 3 years (CAD) | Direct ROI | Brand in window | Switch-off ROI | Long-term ROI | Switch-off mROI |
|---|---:|---:|---:|---:|---:|---:|
| tv | 9,600,000 | 0.80 | 0.77 | 1.57 | 1.77 | 0.99 |
| olv | 4,200,000 | 0.70 | 0.62 | 1.32 | 1.52 | 0.69 |
| search | 3,900,000 | 1.50 | 0.00 | 1.50 | 1.50 | 0.65 |
| social | 4,200,000 | 1.40 | 0.41 | 1.81 | 1.93 | 0.98 |
| display | 2,250,000 | 0.45 | 0.00 | 0.45 | 0.45 | 0.15 |
| audio | 2,400,000 | 0.65 | 0.59 | 1.24 | 1.43 | 0.36 |
| influencer | 450,000 | 1.10 | 0.58 | 1.68 | 1.86 | 0.52 |

- **Direct ROI** (`roi_direct`): the channel's own term over its spend. The
  betas are solved so it equals `roi_direct_target` exactly without noise.
- **Switch-off ROI** (`roi_switch_off`): revenue lost if the channel were
  off in every week and region, other channels' spend as observed, over its
  spend. This is what every engine's ROI means
  ([learnings](../learnings/engines.md#roi-means-switch-off-roi-for-every-engine)),
  so it is the figure to compare fits with. It includes the brand effect
  that reaches sales within the 156 weeks. With no synergy and a linear
  brand pathway, channels' switch-off losses add up exactly to the loss from
  switching all media off (7.6% of revenue).
- **Long-term ROI** (`roi_long_term`): switch-off ROI plus what the
  history's spend still adds in the 104 weeks after it (noise-free, with
  spend in those weeks repeating year 3 in both scenarios). No engine
  reports this.
- **mROI**: (revenue at 1.01x spend - revenue at 1x) / (0.01 x spend), as
  the exporters compute it, direct and switch-off.
- **Curves** (`curves`): incremental revenue (total and direct) at the
  exporters' spend multipliers 0.25x to 3x, against the channel off.

### Planned test windows

`planned_windows` gives the generator's own lift for every go-dark or
spend-change window in the planned calendars, so test truth never has to
be derived from ROI x spend: the three regional TV flights (Quebec
heavy-up 2024, western heavy-up 2025, Atlantic dark 2025) and social's
eleven quarterly level changes (national, so not measurable as geo tests).
For each: treated geos, changed weeks, spend as happened and without the
change, and the noise-free lift (as happened minus without the change)
over the measured weeks: the changed weeks plus a cool-down of the
channel's adstock length minus one week (12 for TV, 4 for social). Without
the change, a treated geo-week gets the planned weight times the same
geo split, weekly jitter and yearly budget scale. Brand effects outlast
the cool-down; that part is `lift_after_measured_weeks`. For example, the
Atlantic TV go-dark (three weeks from 2025-08-25) removed CAD 29,013 of
spend and CAD 35,215 of revenue over its 15 measured weeks, and another CAD
23,144 later through awareness.

Adstock is geometric and normalised: `w[l] = alpha**l / sum_{j<L}
alpha**j` for l = 0..L-1, lag 0 being the week of spend, L in
`n_weights`. That is PyMC-Marketing's `GeometricAdstock(l_max=L,
normalize=True)` and Meridian's `max_lag = L - 1` (Meridian gives max_lag
+ 1 weights). Spend before 2023-01-02 is zero, as the engines see it.
Saturation is Hill, `x**s / (x**s + k**s)`, with x the adstocked spend over
its mean across the 156 weeks in that region (the per-region references are
in `truth.json`).

## Fitting it

`configs/hb.json` and `configs/pymc.json` use business C's sampler
settings, `l_max` 13 (TV's true number of weights), and the controls
price, promo_acv, distribution_acv, holiday and temperature (not
awareness). `fit_plan.json` records the pass criteria and expectations,
written before any fit:

- P1: the 90% intervals for TV and social cover the true switch-off ROI.
- P2: at least 5 of the 7 channels' intervals cover it.
- Expected, not criteria: search over-credited; display and influencer
  with wide intervals; the brand channels between their direct and
  switch-off ROI, because a 13-week adstock can't carry a brand effect with
  a 19.5-week half-life and a 4-week lag.

**Criteria-target change, 2026-12-09.** The user decided this before any
refit. P1 and P2 keep their thresholds, but their primary target is now
each channel's **direct** ROI (`truth.json` `roi_split`). Switch-off ROI
is reported alongside as the upper reference. The refits give every
engine a smooth baseline, so they measure media's short-term effect. The
original wording stays in `fit_plan.json` beside `criteria_revisions`.
The refit plan is
[docs/fitting_plans/business_d.md](../fitting_plans/business_d.md).

Results from the first fits are in the morning report of the branch that
added this dataset; they are not repeated here until reviewed.
