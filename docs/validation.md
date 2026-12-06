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
−$14k with an interval of −$104k to +$82k.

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
Prophet terms and penalty range, Meridian's KPI scaling use every week),
so their holdout figures are labelled "not a clean holdout" wherever they
appear, and Robyn's are reported on its test weeks only; strict xfail
tests fail once an engine stops leaking. Details in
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

## Limitations

- **Holdouts aren't all clean.** Robyn and Meridian use held-out weeks'
  outcomes inside their own fitting (Robyn's Prophet terms and penalty
  range, Meridian's KPI scaling), so their holdout fit is somewhat
  optimistic and labelled so. The hb engine, the PyMC-Marketing exporter and
  the ARIMA benchmark keep the holdout out of the fit, and tests check it.
- **The coverage study is a best case.** It simulates with about 2% weekly
  noise per geo, far less than real data; sample B's 19% is closer to
  reality, and there the intervals are much wider.
- **Synergies are hard to estimate.** Meridian, PyMC-Marketing and Robyn
  assume media effects add up, so for them the synergy file has to come from
  evidence outside the model, such as an experiment, and its lift is treated
  as fixed. The hb engine estimates synergy for declared pairs, but two
  channels' joint effect is weakly identified from observational data: on
  the sample its interval spans zero. Away from current spend the server
  scales an estimated synergy with the channels' curves, which the export
  checks against the model's own term (within 1.1% on the sample).
- **hb is a simple hierarchical model.** One adstock and saturation shape
  per channel nationally (only the effect size varies by geo), creative mix
  held at its historical shares when curves are drawn, creative effects
  estimated nationally, and no time-varying effects. Geo curves are each
  geo's own, but compare and the benchmark stay national.
- **The optimiser searches a grid, not a proof.** The cautious objectives
  move budget in steps down to 1/1000 of the total, so they find a very good
  plan rather than a proven best one, and the `min_prob_gain` floor ranks
  plans on the point-estimate curve within the floor.
- **Robyn's range isn't a posterior.** A handful of Pareto-optimal models says
  how much the answer depends on which good model you pick, not how likely
  each value is. With few models (the check flags fewer than 5) it
  understates uncertainty. Its curves come from Robyn's response function at
  the window's average spend, which can differ from its week-by-week
  decomposition by a few percent; both are in the export.
- **Curves are aggregate.** They assume the historical flighting pattern across
  geos and weeks, and spend beyond the last exported point is treated as fully
  saturated, so the server never extrapolates past what the model saw.
  Robyn's are national only.
- **The health verdict is a screen, not a sign-off.** It summarises
  the model's own checks and a few thresholds (R-hat 1.2 and 10, holdout MAPE
  20%). A "Healthy" model can still be wrong if, say, an important driver is
  missing from the data.
- **Calibration nudges, it doesn't overrule.** In Meridian a lift test shapes
  a channel's ROI prior; in PyMC-Marketing it is one more observation to fit;
  in Robyn it is one more objective for choosing models. Either way the
  model can still move away from it if the data disagrees. Compare the model's ROI with the test's before treating it as
  confirmed.
- **Beating the benchmark is a floor.** The MMM sees the held-out weeks'
  actual spend, so a model can beat a no-media forecast with wrong channel
  effects (for example, if spend tracks demand). The benchmark rules models
  out; it can't rule them in. With a short holdout (8 or 9 weeks) the MAPE
  gap is noisy, which is why "about the same" covers ±5%.
- **MTA is a cross-check, not an estimate.** It sees only tracked digital
  journeys and credits touchpoints on converting paths, not conversions a
  channel caused. A ratio far from 1 is expected for search and social and
  doesn't by itself say which side is right; only an experiment does.
- **Agreement isn't truth.** Models fitted to the same data can share the
  same blind spot, such as a missing control variable. `compare_models` shows
  where they differ, which is where an experiment helps most; it can't show
  that agreeing models are right.
