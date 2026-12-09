# Engines and the server's maths

Back to the [index](../LEARNINGS.md).

## Check the installed API and match the library's own numbers

*2026-12-06, v0.3–v0.6.* Every exporter was written against the
installed library version (Meridian 2.2.2, PyMC-Marketing 1.5, Robyn
3.12.1, PyMC 6.4), probed first rather than assumed. Each export is then
checked against the library's own figures: Meridian's ROI and mROI
matched its `Analyzer` exactly on Colab (tv 0.6231/0.2956, search
2.3737/1.2253, social 1.4422/0.7241), and PyMC-Marketing's matched
exactly locally (tv 6.7227/4.0399, search 19.0027/5.1022, social
15.1314/12.3070).

## Meridian export

*2026-12-05, v0.2.* Contribution and curves come from
`Analyzer.incremental_outcome(use_posterior=True, scaling_factor0=0,
scaling_factor1=m, include_non_paid_channels=False)`, with
`use_kpi=True` when `revenue_per_kpi` is None. Exported ROI and mROI
then match the means of `Analyzer.roi()` and `marginal_roi()` exactly.
`save_meridian` needs the `google-meridian[schema]` extra: fall back to
the deprecated `save_mmm` pickle when it's missing, and export before
saving, so a failed save doesn't lose the export.

## Meridian holdout predictions

*2026-12-06, v0.7.* Holdout predictions come from
`Analyzer.expected_vs_actual_data` (the `Test` set). Their holdout error
is within 10% of what Meridian's `predictive_accuracy` reports, which it
computes separately: not an exact match, so docs say "within 10%" for
Meridian and "exactly" only for PyMC-Marketing and Robyn.

## PyMC-Marketing

*2026-12-06, v0.4.* A holdout must be the final weeks. The model is
scored on a fit without them and exported from a fit on every week, so
its period matches Meridian's.

## Robyn quirks (3.12.1)

*2026-12-06, v0.6.* Found while probing the installed package:

- `robyn_run(quiet = TRUE)` fails with "object 'pb' not found" (it closes
  a progress bar it never opened), so the script runs with `quiet = FALSE`.
- `pareto_fronts = "auto"` can fail; the script falls back to 3 fronts.
- `calibration_constraint = 0.5` was clamped by Robyn to 0.1.
- `robyn_response`'s `date_range` with two dates or `"all"` gave the
  wrong number of dates; pass the full vector of the window's dates.
- `mean_response_total` is a weekly mean: multiply by the window's week
  count before comparing it with a total.

## Robyn has no posterior

*2026-12-06, v0.6–v0.6.1.* Its draws are the Pareto-optimal models it
kept: model-selection spread. Report a range and "k of N models", never
credible-interval brackets or probabilities, and label it everywhere it
appears ("robyn 1.30, range 0.76–1.91 across 15 models").

## An under-trained Robyn fit loses to the benchmark

*2026-12-06, v0.7.* A Robyn fit at 300 iterations × 2 trials (against
Robyn's recommended 2,000 × 5) did not beat the no-media benchmark, and
the benchmark caught it correctly. Read a failed benchmark comparison as
a possible fitting problem before blaming the data.

## hb on simulated data

*2026-12-06, v0.8.*

- **Noise levels.** The recovery tests and the coverage study simulate
  with noise sd 0.03: about 2% of a geo's weekly outcome, 0.6% national
  holdout MAPE from noise alone. That is a best case. Sample business B
  uses sd 0.25 (about 19% weekly per geo, 5.5% national holdout MAPE from
  noise alone), chosen before its fit; its fit's holdout MAPE is 5.7%.
- **Synergy units differ slightly between generator and model.** The
  generator defines the TV × search synergy relative to each geo's size;
  the model's term is relative to each geo's mean outcome. In model units
  the true coefficient varies from 0.044 to 0.050 across geos, against
  the single value the model fits: a small misspecification, kept on
  purpose (the generator is unchanged).
- **Truth and estimate use one definition.** `truth.json`'s synergy lift
  and the exporter's estimate are computed the same way (same weeks,
  geos, current spend, counterfactual without the synergy term); they
  match to the cent on the same parameters. Watch the geo order: the
  generator and the loader order geos differently.
- **Divergences on sample B.** At noise 0.25 the first fit had 64
  divergent transitions (1.6%) at `target_accept` 0.9; raised to 0.95
  (a sampler setting, disclosed), 19 (0.5%). Health stays REVIEW.
- **Names in PyMC.** A variable and a dimension can't share a name
  ("control"); the dimension is `control_column`.

## Smooth curves must stay concave

*2026-12-06, v0.6.* Plain PCHIP keeps a curve rising but not always
bending the right way: on random concave curves it created a stretch
where returns rise again in 466 of 500 cases. The slopes are limited so
concave points give a concave curve; curves whose points aren't concave
are followed and flagged, not smoothed away. This is a deviation from
plain PCHIP and is documented as one. It changed numbers between curve
points in existing exports; `"interpolation": "linear"` keeps the old
ones.

## An unchanged budget must give exactly zero

*2026-12-06, v0.8.* P(gain) for an unchanged budget came out 0.57,
because the change was a difference of two rounded totals. The server
(`_change`) and `mmm.js` now sum item-by-item differences, so an
unchanged budget gives exactly 0.

## The server stays light

*2026-12-06, v0.3.* The server imports neither numpy nor any modelling
library; a test checks it. Fitting happens in the exporters, wherever
their library runs, and the exporters import numpy lazily (inside
functions, *2026-12-05, v0.2*), so the server and the stdlib-only test
suite run without it.

## Sample business A can't be recalibrated

*2026-12-08, v0.9.* Sample A's three models are made-up exports
(`scripts/generate_synthetic_data.py`, 26 national weeks), with no weekly
data behind them. They can't be refitted with a lift test, and 26 weeks
is too short for placebo-in-time folds. The v0.9 experiment loop runs on
sample business C (`data/business_c/`): simulated geo history with its
true TV ROI and seeds fixed before any fit, fitted for real before and
after calibration. Sample A stays as it is for the README conversation.

## ROI means switch-off ROI, for every engine

*2026-12-08, v0.9. Changes the v0.4 decision that `compare_models` compares
channel curves only.*

An additive engine (Meridian, PyMC-Marketing, Robyn) has no synergy term, so
whatever synergy the data holds is absorbed into its channel effects: its
ROI is the outcome lost if the channel were switched off. hb models a TV ×
search synergy separately, so its channel curve is the channel's *own*
effect, which excludes the synergy. Comparing hb's own effect with the
others' ROI compared two different quantities. The like-for-like quantity is
switch-off ROI with synergy, so it's now the one definition for ROI, mROI,
`compare_models` (ROI rows and optimiser alike, each model as loaded), the MTA
cross-check, the dashboard and budget decisions.

- `channel_roi` computes switch-off from the scenario model itself: own
  effect plus every synergy the channel is in (a synergy is zero when either
  channel is off); mROI is the change in `_total` per extra unit. hb also
  exports `switch_off_*` columns, which take precedence for point values.
- A channel with no synergy keeps its exported ROI exactly, so nothing moves
  for engines without synergy unless one was supplied.
- `own_effect` stays alongside, labelled "not comparable with other engines".
- Switch-off can be *lower* than own effect: a negative estimated synergy is
  removed too (hb sample B, TV north: 1.06 against 1.15).
- A supplied synergy (`interactions.csv` with source `input`) counts as part
  of the model as loaded. `compare_models` warns about it and lists every
  model's synergies with their source. `curves_only: true` keeps the old view
  as a labelled secondary one.
- Every answer carries `roi_definition`; `compare_models` refuses rows with
  mixed definitions, and run history marks a definition change instead of
  flagging drift.

## Contributions stay additive; switch-off outcomes are never summed

*2026-12-08, v0.9.* Switching TV off loses the TV × search synergy, and so
does switching search off, so the two switch-off outcomes overlap by the
synergy. Revenue splits (`get_channel_contribution`, the summary's totals,
the dashboard's contribution table) keep each channel's own effect plus one
synergy line, so contributions, synergy and baseline add up to the total.
`tests/test_roi_definition.py` checks both.

## Meridian with national controls needs fewer knots

*2026-12-08, v0.9.* On business C, Meridian failed to build: `promo` doesn't
vary across geos, and with the default `n_knots = n_time` the time effects and
a national control are unidentifiable ("controls do not vary across geos").
`"knots": 10` in `model_spec` builds (checked without sampling). It's a config
fix in all three business C Meridian configs.
