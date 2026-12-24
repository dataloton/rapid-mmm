# Validation

How far the numbers can be trusted: the hb engine against known truth,
the holdout leakage audit, parameter recovery, the coverage study, and
the full list of limitations. What we learned along the way is in
[LEARNINGS.md](LEARNINGS.md). Back to the [README](../README.md).

## Sample business B: realistic noise

**Sample business B** (`data/hb/`) is simulated from known parameters
(8 geos, 104 weeks, search, social with four creatives and TV with three, a
TV x search synergy) with realistic noise: about 19% of a geo's weekly
outcome, which alone gives a national holdout MAPE of about 5.5%. It is
fitted with 4 chains of 1,000 draws at `target_accept` 0.95 (raised from
0.9 after the first fit had 64 divergences; a sampler setting, not a
change to the data or the model): max R-hat 1.00, minimum ESS 1,048, 19
divergent transitions (0.5% of draws, so health is REVIEW), holdout R²
0.11 and MAPE 5.7% against 7.3% for the no-media ARIMAX. About 3 minutes on
an 8-core laptop. Its estimates against the truth (90% intervals, 100
exported draws):

| Quantity | Truth | Estimate | 90% interval | Covered |
| --- | --- | --- | --- | --- |
| ROI search | 3.35 | 4.06 | 1.08 to 7.38 | yes |
| ROI social | 1.93 | 1.36 | 0.16 to 3.15 | yes |
| ROI tv | 1.27 | 1.26 | 0.41 to 2.41 | yes |
| Synergy TV x search | 235k | −100k | −909k to 571k | yes |
| social_video_15s | 1.00 | 1.00 | 0.79 to 1.18 | yes |
| social_video_6s | 1.34 | 1.04 | 0.79 to 1.36 | yes |
| social_static_a | 0.72 | 0.97 | 0.67 to 1.29 | yes |
| social_static_b (flagged) | 0.79 | 0.96 | 0.66 to 1.28 | yes |
| tv_brand_30s | 0.95 | 1.06 | 0.79 to 1.44 | yes |
| tv_brand_15s | 1.25 | 0.90 | 0.58 to 1.25 | yes |
| tv_promo_30s | 0.83 | 1.04 | 0.72 to 1.41 | yes |
| static vs video | 0.70 | 0.97 | 0.58 to 1.46 | yes |
| 15s vs 30s | 1.25 | 0.94 | 0.56 to 1.35 | yes |
| promo vs brand | 0.80 | 1.06 | 0.66 to 1.66 | yes |

Every interval covers the truth, but at this noise level they are wide and
the creative estimates sit near 1: the model can tell that the channels
work, not which creative works best. The synergy can't be pinned down
either (P(synergy > 0) is 49%), and the dashboard tells you not to plan on
it. A scenario carries that through: the synergy part of moving TV +20% is
−\$14k with an interval of −\$104k to +\$82k.

```jsonc
// get_creative_effectiveness(channel="tv"), abridged
{ "creative": "tv_brand_30s", "relative_effect": 1.06, "relative_effect_low": 0.79,
  "relative_effect_high": 1.44, "probability_above_channel": 0.56,
  "reading": "Can't be told apart from its channel's average creative." }
{ "creative": "tv_brand_15s", "relative_effect": 0.90, "relative_effect_low": 0.58,
  "relative_effect_high": 1.25, "probability_above_channel": 0.3,
  "reading": "Can't be told apart from its channel's average creative." }
```

## Two simplifications

**Two simplifications to know about.** The generator defines the TV x
search synergy relative to each geo's size, while the model's synergy term
is relative to each geo's average outcome; in model units the true
coefficient varies from 0.044 to 0.050 across geos, against the one value
the model fits. That small misspecification is kept on purpose. And the
truth and the estimate use one definition of synergy lift (same weeks,
geos and current spend, against the counterfactual without the synergy
term), checked by `tests/test_hb.py`.

## Holdout leakage

**Holdout leakage.** Before this release's checks, the hb engine scaled each geo's
outcome by its mean over every week, held-out weeks included, so held-out
revenue reached the fit through that constant (holdout predictions moved
by about 0.4% when only held-out revenue changed). The scale now comes from
the training weeks only, and `test_no_holdout_leakage` refits with the
held-out outcomes changed and requires identical predictions. The same
test exists for the PyMC-Marketing exporter and the ARIMA benchmark, which
are clean. Robyn and Meridian leak inside the engines themselves (Robyn's
Prophet terms and penalty range, Meridian's KPI scaling use every week;
Robyn's `error_score`, which picks its final model, uses its test weeks),
so their holdout figures are labelled "not a clean holdout" wherever they
appear, and Robyn's are reported on its test weeks only; strict xfail
tests fail once an engine stops leaking. A Meridian fit with train-only KPI
scaling says so, and still isn't called clean, because Meridian's
total-KPI prior inputs use every week. Details in
[`learnings/holdout-leakage.md`](learnings/holdout-leakage.md).

## Parameter recovery

**Parameter recovery.** The seeds of every simulated dataset were fixed in
[`scripts/generate_hb_data.py`](../scripts/generate_hb_data.py) before any fit
was run, and the tests' pass criteria with them; neither was changed after
seeing results. [`tests/test_hb_fit.py`](../tests/test_hb_fit.py)
(`pytest -m hb`, about 8 minutes) fits two 4-geo datasets:

- **With a synergy** (seed 11): converged; every channel's ROI covered; the
  creative and attribute effects within the allowed one miss; the flagged
  creative is the one the data can't estimate; the export loads in the
  server. **The synergy interval misses the truth** (true lift 101,622,
  interval 122,448 to 535,684), on this seed both before and after the
  leakage fix. A 90% interval misses one time in ten by design, so one miss
  doesn't show miscalibration; the coverage study below is the test of
  that, and the criterion and seed stay as they are.
- **Without a synergy** (seed 12): the interval includes zero and no
  synergy is invented.
- **No holdout leakage**: changing the held-out weeks' outcomes leaves the
  holdout predictions identical.

Both datasets use noise sd 0.03, about 2% of a geo's weekly outcome: a best
case, far cleaner than sample B (19%) or real data.

## Coverage study

**Coverage study.** [`examples/hb_recovery.ipynb`](../examples/hb_recovery.ipynb)
fits 50 datasets (seeds 1000 to 1049, fixed in advance, same 2% noise) and
reports per parameter how often the 90% interval covers the truth, with a
95% Clopper-Pearson interval on that share. All 50 were fitted on an
8-core laptop (about 4 minutes each; PyMC 6.4.0 without a C compiler); max
R-hat 1.009, divergences in 13 of 50 fits (53 in all, at most 33 in one).

| Parameter | Covered | Coverage | 95% interval |
| --- | --- | --- | --- |
| ROI search | 48 of 50 | 96% | 86.3% to 99.5% |
| ROI social | 47 of 50 | 94% | 83.5% to 98.7% |
| ROI tv | 49 of 50 | 98% | 89.4% to 99.9% |
| Synergy TV x search | 48 of 50 | 96% | 86.3% to 99.5% |
| social_video_15s | 44 of 50 | 88% | 75.7% to 95.5% |
| social_video_6s | 45 of 50 | 90% | 78.2% to 96.7% |
| social_static_a | 47 of 50 | 94% | 83.5% to 98.7% |
| social_static_b (flagged in 47, scored in 3) | 3 of 3 | 100% | 29.2% to 100.0% |
| tv_brand_30s | 43 of 50 | 86% | 73.3% to 94.2% |
| tv_brand_15s | 46 of 50 | 92% | 80.8% to 97.8% |
| tv_promo_30s | 42 of 50 | 84% | 70.9% to 92.8% |
| static vs video | 47 of 50 | 94% | 83.5% to 98.7% |
| 15s vs 30s | 47 of 50 | 94% | 83.5% to 98.7% |
| promo vs brand | 48 of 50 | 96% | 86.3% to 99.5% |

Every parameter's coverage interval contains 90%, so none shows
miscalibration. Grouped, treating each interval as independent (they
aren't quite: parameters in one dataset share its fit):

| Group | Covered | Coverage | 95% interval |
| --- | --- | --- | --- |
| Channel ROI | 144 of 150 | 96% | 91.5% to 98.5% |
| Creatives | 270 of 303 | 89% | 85.0% to 92.4% |
| Attribute effects | 142 of 150 | 95% | 89.8% to 97.7% |
| Synergy | 48 of 50 | 96% | 86.3% to 99.5% |

The creative intervals are about right; the ROI intervals look slightly
conservative (wider than they need to be); the synergy interval covered
48 of 50, so the recovery test's miss on seed 11 is consistent with the
one-in-ten misses a 90% interval allows. The flagged creative (under 2% of its channel's spend)
is reported but not scored, since the model doesn't estimate it on its
own; it was flagged in 47 datasets.

Read this as a best case: the noise is about 2% of a geo's weekly outcome.
At sample B's 19% the intervals are much wider (see its table above).

## Reruns vary

**Reruns vary.** Fitting the same seed again on this laptop doesn't always
give identical draws (four chains in parallel processes, unpinned BLAS
threads), and Colab's free runtime gives different draws again. On 6 seeds
fitted in both places, interval ends differed by a median of 5% of the
interval's width (at most 15%), each seed covered the same number of
truths in both, and two individual calls swapped. The coverage figures
are meaningful at the level of the table, not of any single interval.
Details, and how to make reruns reproducible, in
[`learnings/reproducibility.md`](learnings/reproducibility.md).

## Identification: what the data can and can't tell

Some quantities a model reports aren't pinned down by the data at all; the
prior decides them. The checks below say so in the output instead of
leaving it to the reader. Their thresholds were fixed on 2026-12-08 before
they were applied (details for each rule below).

### Convergence: one standard for every engine

Every MCMC engine's health check uses the same rules
([`health_rules.py`](../src/rapid_mmm/health_rules.py)), and
`get_model_health` re-applies them to older exports:

| Check | Pass | Review | Fail |
| --- | --- | --- | --- |
| Max R-hat | ≤ 1.01 | ≤ 1.05 | above 1.05 |
| Divergent transitions (share of draws) | none | ≤ 1% | above 1% |
| Minimum bulk ESS | ≥ 400 | ≥ 100 | below 100 |

This is an approved criteria change made after seeing results. Before it,
`get_model_health` and the PyMC-Marketing exporter used Meridian's
ConvergenceConfig limits (review above 1.2, fail above 10), so business C's
pooled PyMC-Marketing fit passed at R-hat 1.09. The divergence line is an
**approved criteria decision, made knowing its effect on hb**: any
divergence indicates possible bias, so more than 1% fails (5% was proposed
and judged too lenient). ESS follows hb's existing rule (after Vehtari et
al. 2021). Robyn has no MCMC; its "Convergence" check is Nevergrad's and is
unchanged. Re-running every committed export's health, two verdicts
changed, both on business C: **hb, "Usable with caution" → "Not reliable"**
(2.3% divergent draws; R-hat 1.013 and ESS 237 are reviews; its re-export
on 2026-12-09 records FAIL in the export itself, the same diagnostics under
the shared 1% divergence standard, not a model change), and the pooled
PyMC-Marketing fit, "Usable with caution" → "Not reliable" (R-hat 1.093).
A refit with tune 1,500 replaced it: "Usable with caution", R-hat 1.014 and
0.65% divergent draws.
The Meridian sample (R-hat 1.04, a review) and the other samples keep their
verdicts. So **no fully converged posterior model of TV exists for business
C's data** (see [experiments](experiments.md#decisions-for-the-test-plan)).

**Health is judged on sampling, not on the answer.** hb's TV interval on
business C covers the truth (switch-off ROI 1.19, 1.05 to 1.33, against a
true 1.30), yet hb fails health. Divergences mean the sampler may have
missed part of the posterior, so the interval can't be trusted to be right
in general, even when it happens to be right here. On real data the truth
isn't known, so the verdict can't use it.

### Curve shape

A channel's curve shape is learned from the spend levels it was seen at. hb
reports two separate signals per channel (`notes.curve_shape` in the
export), with thresholds in [`hb_export.py`](../src/rapid_mmm/hb_export.py).

**The thresholds and their history (all 2026-12-08).** I wrote a first
rule before it ran on any data: the shape is not
identifiable if on-air spend varies less than **1.5×** (p90 / p10 of each
geo's spend over its mean), or if the posterior narrows the saturation
parameter's variance by less than half. Before it was ever applied, I
changed the check to use the number and range of distinct observed spend
levels, and the half-saturation parameter's posterior interval width
against its prior's, with thresholds fixed before use. **I chose the
values without a reference to set them by**: 4 levels, 25% wide,
each with at least 2% of on-air weeks, spanning at least 2× (p95 / p5); the
half-saturation interval at most 50% of the prior's. They were fixed in code
before the rule was applied to business C or any other fit. What had been seen
before either rule: business C's within-geo spend variation (search 13%,
social 23%, TV 116%) and the spread of hb's `lam` posterior on business C.
The code holds only the second rule.

- **Spend levels.** Each geo's on-air weekly spend over that geo's mean,
  training weeks only, pooled across geos, binned into levels 25% wide (a
  level counts if it holds at least 2% of on-air weeks). The shape is **not
  identifiable from this data** with fewer than 4 levels or a range (p95 /
  p5) under 2×. The message: don't trust predictions at other spend levels;
  a scale-up test would help.
- **Contraction.** The posterior 90% interval of the half-saturation point,
  as a share of the prior's. Above 50%, the shape is **weakly identified**:
  returns near current spend are reliable, large moves rely partly on the
  model's assumptions.

Both signals reach scenario and optimiser answers (`curve_shape` on a
channel's row), `get_channel_roi`, the health check ("Curve shape",
review), and `recommend_next_measurement`, which adds a scale-up candidate
for a channel failing the spend-level rule. Applied to the committed fits
(v0.8's `lam` parameterisation):

| Data | Channel | Levels | Range | Interval vs prior | Reading |
| --- | --- | --- | --- | --- | --- |
| Sample B | search | 6 | 2.66× | 89% | weakly identified |
| Sample B | social | 8 | 4.32× | 167% | weakly identified |
| Sample B | TV | 7 | 2.70× | 127% | weakly identified |
| Business C | search | 4 | 1.55× | 140% | not identifiable |
| Business C | social | 5 | 2.10× | 150% | weakly identified |
| Business C | TV | 3 | 1.42× | 24% | not identifiable |

**On data with realistic noise, curve shapes are usually only weakly
identified.** Sample B's spend varies widely and still leaves the
half-saturation point about as uncertain as the prior (wider where the
posterior has a long tail). Business C's TV interval is narrow (24% of the
prior), but TV sits at only 3 spend levels: it airs in the same weeks in
every geo at 2.0–2.6× its mean spend, so the narrow interval comes from the
prior and the trade-off with the effect size, not from seeing the curve.
That's why the spend-level rule is reported on its own: contraction alone
can't show identification.

### Regional differences

hb reports, per channel, the 90% interval of the geo spread (the sd of the
log effect across geos) and one of three readings (`notes.geo_differences`;
each geo's `get_channel_roi` carries a `regional_note`):

- the whole interval below 0.05: **no meaningful regional differences**;
- the lower end below 0.05 and the upper end above: **regional differences
  may exist but can't be distinguished from this data**;
- the lower end above 0.05: **regions differ**, with each geo's effect
  relative to the channel's.

0.05 on the log scale is about ±5% between regions. It was set on
2026-12-08 before the rule was applied to any fit, but after sample B's
geo-spread intervals had been seen in its recovery check (below). The
readings don't hinge on it: on sample B and business C every channel reads
"can't be distinguished", and would for any threshold from 0.018 to 0.159.

### Geo pooling prior: HalfNormal(0.2) kept

The divergences in hb's business C fit sit where TV's geo spread is high,
so a tighter prior, `geo_sd ~ HalfNormal(0.1)`, was assessed with criteria
fixed before the fits (`scratch/geo_prior_check/criteria.json`):

- **Prior predictive.** A prior is plausible if it gives at least 10% to a
  spread as large as sample B's (0.2). HalfNormal(0.1) gives 5%: **fails**.
  HalfNormal(0.2) gives 32%.
- **Recovery on sample B** (true spreads search 0.15, social 0.2, TV 0.2;
  both fits with half-saturation; no holdout):

| Channel | Spread interval, HN(0.2) | HN(0.1) | C1 truth covered | C2 slope, HN(0.2) / HN(0.1) |
| --- | --- | --- | --- | --- |
| search | 0.016–0.448 | 0.007–0.215 | yes / yes | −0.07 / −0.01 |
| social | 0.012–0.367 | 0.008–0.193 | yes / **no** | 0.03 / 0.01 |
| TV | 0.013–0.392 | 0.006–0.197 | yes / **no** | 0.20 / 0.05 |

  C2 asks that the fitted geo deviations track the true ones (slope ≥ 0.5)
  and C3 that the tighter prior shrinks them by no more than 0.15 more; C3
  passed for every channel. **C2 failed under both priors: per-geo
  differences are weakly identified at sample B's noise (sd 0.25 on the log
  scale, about 19% of weekly outcome) under either prior.** The fits rank the
  geos roughly right for social and TV (correlations 0.93 and 0.75 under
  HN(0.2)) but shrink them almost entirely to the national effect. That's a
  model limitation at realistic noise, so per-geo figures carry the regional
  note above.

Decision, as set in advance: **HalfNormal(0.2) stays**; the half-saturation
parameterisation is adopted (next section); hb's TV results on business C
are labelled "not identifiable" by the spend-level rule.

### Half-saturation parameterisation (model change)

hb's logistic curve is now described by the spend level where it reaches
half its maximum, `x_half` (in units of the geo's mean spend), and the
effect at a reference spend level, `x_ref`, instead of `lam` and `beta`:

- `x_ref` is the channel's median on-air week over its geo's mean, from
  **spend alone** (training weeks, no outcome data);
- `x_half ~ LogNormal(log x_ref, 0.7)`: 90% from 0.32× to 3.2× `x_ref`,
  centred on the operating point being mid-curve;
- `effect_at_ref ~ HalfNormal(0.25)`; `lam = ln 3 / x_half` and
  `beta = effect_at_ref / tanh(lam · x_ref / 2)`.

This separates what the data see (the effect at current spend) from what
they don't (the curve's shape away from it). On business C it fits the
holdout as well as before (test R² 0.716 against 0.719) but doesn't remove
the divergences (2.5%), because TV's shape stays unidentified. Old saved
fits keep `lam` (`model_spec.saturation_prior: "lam"`).

### Business C: what the data can't separate

- **Search and the intercept trade off.** Search spend varies only 13%
  week to week within a geo (social 23%, TV 116%), so a higher search
  effect and a lower baseline fit almost equally well: hb's per-geo
  intercept and search coefficient correlate at −0.37 (−0.54 to −0.31
  across geos). This is the worked example for v0.10's planned "too little
  spend variation" data check.
- **Search follows the season.** Its spend tracks national seasonality, so
  models that fit the season differently credit search differently: hb puts
  its switch-off ROI at 1.73 (0.46 to 3.11), PyMC-Marketing at 7.0 (3.1 to
  16.0), against a true 3.60. They err in opposite directions; averaging
  them wouldn't fix it.
- **Geo data add little** when every geo follows the same spend pattern:
  the spread across geos is a fixed split of one national plan.

See [experiments.md](experiments.md) for what this means for the next tests.

## Evidence grades: C/D intervals cover the truth 71% of the time

Phase 3 round 2's discrimination report (2026-12-10,
[plan](fitting_plans/phase3_evidence.md#round-2-results-2026-12-10-uncommitted-until-i-had-seen-them)):
36 of the 51 healthy model × channel results on businesses D and E have
a 90% ROI interval covering the true direct ROI. That is **71%**, against
a nominal 90% (95% Clopper-Pearson interval 56% to 83%). Against the true
switch-off ROI, 23 of the 51 cover it: **45%** (business D 6 of 21,
business E 17 of 30). **The intervals run narrow either way.** Every
result was graded C or D, so none of them was offered as reliable.

*2026-12-12:* business E was regraded with the PyMC-Marketing fit
calibrated in the model by the TV go-dark in place of the uncalibrated
one. Against the true switch-off ROI, 22 of 51 now cover it (43%):
the calibrated fit's search interval (0.26–5.20) misses search's 5.22.
Against the true direct ROI the count is unchanged at 36 of 51. Record:
[`data/business_e/grades_validation_2026-12-12.json`](../data/business_e/grades_validation_2026-12-12.json).

**Read it with three caveats:**
- **The 51 aren't independent.** Three engines fit the same data, and the
  misses come in channel groups:
  - D's search: all three engines, around 15–18 against 1.50;
  - D's audio: all three;
  - D's TV: hb and PyMC-Marketing;
  - E's TV: all three, 6.1–8.1 against 1.36;
  - E's radio and print: all three;
  - E's CRM: PyMC-Marketing only.

  Most misses are a bias every engine shares (demand-following search,
  over-credited TV), not noise in one fit.
- **The intervals track the direct return more than the switch-off
  one.** They are switch-off ROI by definition, yet they cover the true
  direct ROI (the businesses' primary target) more often than the true
  switch-off ROI. The models' smooth baselines absorb part of the slow
  brand effect, so they mostly measure the short-term part, close to
  the direct return. 14 results cover direct but not switch-off, 1 the
  reverse; against switch-off, 17 intervals sit below the truth and 11
  above. Either way the intervals run narrow. Both figures are in
  `grades_validation.json` (`coverage_cd`, `coverage_cd_switch_off`);
  criterion 2 still reads direct coverage
  ([lesson](learnings/grades.md#switch-off-intervals-cover-the-direct-truth-more-often-than-the-switch-off-truth)).
- **The grades already flag most of these channels** as C or D for a
  shared blind spot, disagreement or KB caps. The report says the
  intervals of graded-down channels shouldn't be read as 90% intervals.
  It doesn't say the grades are wrong.

**For round 3:** judge interval coverage per channel group, with the
shared-bias channels apart, before reading it as a calibration failure.

## A channel that does nothing gets almost nothing

An A/A-style placebo check for the models (0.12.1). On businesses E and F
I added a channel that does nothing and refitted hb and PyMC-Marketing with
it, using each shipped config (4 fits).

- **How the channel is built:** TV's weekly spend with its 4-week blocks
  shuffled, a separate shuffle in each region. It has TV's levels and
  flights but no tie to sales, which were left unchanged, so its true
  effect is zero.
- **Checked before any fit:** its correlation with every channel, control,
  the season and a trend is at most 0.1 (0.16 on E, which has only 4
  regions).
- **Pass criteria, fixed before any fit:**
  - P1: the data doesn't raise its ROI above the prior's median.
  - P2: its 90% interval for its share of revenue reaches below 0.5%.
  - P3: no real channel's median ROI moves by more than its own
    posterior sd.

| Business | Engine | Health | Fake channel's ROI, median (90%) | Prior median | Share of revenue, 90% | Largest move of a real channel | P1 | P2 | P3 |
|---|---|---|---|---|---|---|---|---|---|
| E | hb | REVIEW | 0.26 (0.09–0.62) | 1.32 | 0.10%–0.74% | 0.22 sd (online video) | ✓ | ✓ | ✓ |
| E | PyMC-Marketing | REVIEW | 0.35 (0.08–1.02) | 1.09 | 0.09%–1.21% | 0.23 sd (TV) | ✓ | ✓ | ✓ |
| F | hb | REVIEW | 0.07 (0.03–0.14) | 1.25 | 0.09%–0.42% | 0.34 sd (TV) | ✓ | ✓ | ✓ |
| F | PyMC-Marketing | PASS | 0.05 (0.02–0.12) | 1.19 | 0.05%–0.36% | 0.21 sd (TV) | ✓ | ✓ | ✓ |

All four pass. The data pulls the fake channel's ROI well below its
prior, and adding it moves none of the real answers by more than a third
of their own uncertainty. Both E fits were judged at REVIEW health (usable
with caution), and F's hb fit at REVIEW in this refit (PASS as shipped).

Four limits:
- **The ROI priors are positive, so no interval reaches zero.** "Almost
  nothing" is the best a fit can report. On E the upper end is still up
  to 1.2% of revenue: with 4 regions the data rules out less.
- **E's bound favours passing slightly.** Its largest correlation is −0.158, with search, just inside the 0.16 bound. A negative tie to a channel with a positive effect pulls the fake channel's ROI down, so on E any leftover confounding makes P1 and P2 easier, not harder.
- **The prior gate was off for these fits.** A TV-sized extra channel
  pushes media's prior share past its 30% ceiling.
- **The health statuses differ from the shipped fits'.** F's hb fit is
  REVIEW here against PASS shipped, for two reasons: its largest R-hat is
  1.011 (on `geo_z`), just above 1.01, and the fake channel's curve shape
  is weakly identified, as a channel with no effect should be. REVIEW is
  still judged under the convergence standard; FAIL wouldn't have been.

Business D is left out: its shipped fits fail the convergence standard
and take about an hour each, so P3 against them can't be judged.

Records: `data/business_e/aa_check/` and `data/business_f/aa_check/`,
written by `scripts/aa_model_check.py`. The fits ran outside the
repository and appear in no `models.json`, grade or report.
`tests/test_aa_model_check.py` rebuilds each fake channel from the
business's data and checks each verdict against the record's own numbers.
Design: [aa_checks.md](design/aa_checks.md).

## Limitations

Each row says what the code does today. When a fix lands, its row changes
in the same commit.

| Model | Limitation | How Rapid MMM treats it |
| --- | --- | --- |
| All models | Curve shapes and regional differences are weakly identified away from current spend | `diagnose_data` reports identifiability per channel from the weekly data, and `grade_models` grades it: it can lower the ROI grade, and a curve the spend levels can't identify drops the curve grade a step. Scenarios whose weekly spend falls outside the range in the data are flagged |
| All models | Synergies are hard to estimate from observational data | The hb engine estimates declared pairs; other engines take a synergy file (`interactions.csv`) from outside evidence |
| All models | Models fitted to the same data can share a blind spot | `compare_models` shows where they disagree, a shared blind spot that the data checks flag caps the grade at C, and the grades name what would lift the cap (a demand proxy, or a test) |
| All models | Search often follows demand; the data check can't detect unmeasured demand | When the season explains most of search's spend, `diagnose_data` flags it, the grade is capped at C, and Rapid MMM recommends a demand control (branded search volume or Google Trends) or an experiment on search. Demand that doesn't follow the season isn't flagged: on a planted scenario with hidden demand driving search (seed 15), the check passed search. I plan a check for it in v0.13: v0.12 was about installing and starting, and its analytical items moved to v0.13 |
| Meridian | The holdout leaks through its KPI scaling | Its holdout fit is labelled "not clean" |
| PyMC-Marketing | Its built-in test calibration ignores when the test ran | With `"calibration_method": "experiment_likelihood"`, I simulate the actual test (its regions, weeks and carryover) inside the model, as in hb, and observe the measured lift over its measured weeks |
| PyMC-Marketing | A precise experiment pins a channel's curve to a thin curved ridge, and the sampler can exceed the divergence limit (1.85% of draws on a planted test at target_accept 0.95) | The health check fails the fit, so its calibrated results aren't graded as reliable: a fit that fails health is graded D and left out of the headline grade. For experiment calibration I recommend hb: on the same planted test it shows the same ridge but stays within the divergence limit at target_accept 0.95 (no divergent draws; REVIEW on R-hat 1.012). I plan a reparameterization in v0.13: 0.12.0 still fits the library's own logistic curve |
| Robyn | The holdout leaks through Prophet, its penalty range and the score that picks the final model | Its holdout fit is labelled "not clean" |
| Robyn | Its range comes from a few good models, not a posterior | Robyn's results can't grade above C |
| Robyn | Curves are national only | Per-region results come from the hb engine, the only one whose export carries each region's curves; Meridian and PyMC-Marketing can fit regions but export national results only |
| Meridian, PyMC-Marketing, Robyn | Assume media effects add up | The hb engine estimates declared pairs; the others use a synergy file |
| MTA (Markov) | Removal effects are inflated when the data has no non-converting paths | The result is labelled; MTA is used only as a cross-check |
| MTA (Shapley) | Falls back to a path-level split when the data has no non-converting paths | The result is labelled; MTA is used only as a cross-check |
| MTA (all methods) | See only tracked digital journeys, and credit lower-funnel channels | Compared with the MMM as a ratio, and read as a cross-check, not a verdict |
