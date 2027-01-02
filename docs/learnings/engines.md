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
- Column names, added 2026-12-29 (v0.12.4). `check_varnames` refuses a
  space. `check_datevar` rebuilds the data with `data.frame()`, and that
  rewrites every other name R doesn't take: `Jour_d'achat` becomes
  `Jour_d.achat`. Robyn then looks for the old name, so the error blames the
  dates, or says a channel isn't in the data. `robyn_export.KEPT_BY_R` is R's
  own rule. Accents are fine: the fit with accented names gave the same figures
  as the one without. An accent stored as a character of its own, after its
  letter, is stopped, since R rewrites that name too.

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

## A budget answer shows every model and what is left after the spend

*2026-12-15, v0.12.* The README's own question, \$50,000 from TV to
search, was answered by the first model alone: +163,173, probability 1.0.
The other three on the same data say +48,623, +24,461 and, for Robyn,
−11,942 with none of its 7 models showing a gain. Nothing in the answer
hinted at that; `compare_models` would have, to someone who knew to ask.
`every_model` now puts the budget to each model and reads the answers
together, before the one model's numbers.

The same audit found that \$50,000 more on TV returned 40,442 with
"probability 1.0": the probability was that revenue rises, not that the
money comes back. `net_change` takes the extra spend off, and the
models' verdict is read from it. Two details:

- Spend can be taken off only an outcome that is money. Only "revenue"
  says so; "sales" may be units.
- Moving money between channels leaves rounding noise in the total, so a
  change under a millionth of today's spend counts as none. Python and
  `mmm.js` use the same rule, and the parity test covers the new fields.

Signs alone overstate a disagreement: −442 against +6,294 is two models
near zero. It is "disagree" only when two ranges don't overlap, else "not
clear". The review of the first version found two more wrong readings: a
channel with no curve gives NaN, which is neither above nor below zero
and read as "changes nothing"; and a Robyn export with one model has a
range of zero width, which read as certain. The first is now left out
with the reason, the second counts as no range.

## A floor on a share of draws has no slope

`min_prob_gain` asks for a share of draws, which moves in steps: most
small changes to a plan leave it where it was. When I moved the floor to
the gain after the extra spend, the search first stopped at plans the old
one had beaten (81% of draws fell to 77% on the hb sample at 0.9 times the
budget). When no plan meets the floor, the search now also climbs on the
gain in the one draw that decides the floor, which changes smoothly
(83% on that case). I compared 954 plans across 24 exports before and
after: none that met the floor now misses it.

## A constraint out of reach is dropped, not approached

When no plan reached `min_prob_gain`, the search returned the plan nearest
to it. Near the top, probability is bought with almost all of the gain: on
one business C fit, going from 85% to 87% of draws cut the average gain
from 17,254 to 2,119. The optimiser now drops the floor, returns the plan
with the best average gain after the extra spend, and says which share
was the highest found.

My first version kept the objective, so `"p10"` returned its best 10th
percentile plan. Comparing all 954 plans showed that plan ahead in 29% of
draws instead of 82%, and losing money on average, on an hb sample at 0.8
times the budget. A fallback needs checking on the figures the constraint
was there to protect.

The highest share needs a search of its own. Aimed at a floor of 95%, the
search stopped at 85.0%, while a floor of 85.5% was met: it climbs towards
the draw that decides the floor asked for, not towards the share. It now
aims one draw higher than the best share found until that fails, so a
reader who asks for a floor just above the figure misses that one too.

## Every start of a search must fit the budget

*2026-12-15, v0.12.* The draw-based optimiser (objective "p10", or a
`min_prob_gain` floor) starts from the best-on-average plan and from
today's spend, and then moves money between channels, which keeps the
start's total. With a budget below today's spend the second start was
already over it, and the search kept it: more spend always scores
better. The result said `unallocated` 0, because an overspend was
clamped to zero. That start is now scaled down to fit (dropping it gave
hb a plan 1.7% worse than today's split at 70% of the budget). Checked
for four models, three objectives and two budgets; the "mean" objective
overspent only by rounding, which is trimmed now: each channel is rounded
to a cent, and a "cent" of spend kept in millions is 10,000.

The "mean" objective had the opposite fault. Adding money step by step
from zero can't see a channel whose curve starts slowly, and Robyn's are
S-curves: at 80% of today's budget it put everything on social, for
240,289, where today's split scaled down makes 504,248. When that split
beats the plan, the search now starts from it. The step also had a floor
of 1, which is the whole budget when spend is kept in millions.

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

*2027-01-01, v0.12.4.* `init` never got that fix, so its config for such data
still can't be fitted (issue 205). I tried one knot for every four weeks as its
default, three fits each on business C and on a copy of business D with a
national holiday. Three of the six were "Not reliable", and the seed decided
which: on business C the R-hat was 1.060, 1.086 and 1.008. The first fits alone
would have given the wrong answer for D's copy.

## Identification at realistic noise

*2026-12-08, v0.9.*

- **Curve shapes are usually only weakly identified.** Sample B's spend
  varies widely (6–8 levels, 2.7–4.3×) and the half-saturation interval is
  still 89–167% as wide as its prior. Report two signals separately: too
  few spend levels ("don't trust predictions at other spend levels; a
  scale-up test would help") and weak contraction alone ("large changes in
  spend rely partly on assumptions"; until 0.12.4 it also called returns near
  current spend reliable, [which it never checked](#a-check-speaks-only-of-what-it-checked)).
  Contraction alone can't show identification: business C's TV interval is
  narrow (24% of the prior) at only 3 spend levels, narrowed by the prior
  and the trade-off with the effect size.
- **Identical flighting makes a curve unidentifiable.** Business C's TV airs
  in the same weeks in every geo at 2.0–2.6× its mean: one level, plus zero.
  Design a go-dark test from the return at that level (identified), and
  value a scale-up test for the shape.
- **Low within-geo spend variation trades off against the baseline.**
  Business C's search varies 13% week to week within a geo; hb's per-geo
  intercept and search coefficient correlate at −0.37. This is the worked
  example for v0.10's "too little spend variation" data check.
- **Confounding with the season splits models in opposite directions.**
  Search tracks the season: hb 1.73 and PyMC-Marketing 7.0 against a true
  3.60. Averaging can't fix that; flag the split (opposite signs always)
  and rank a search test honestly.
- **Geo data add little when every geo follows one national plan.**

## hb: half-saturation, and HalfNormal(0.2) kept

*2026-12-08, v0.9. A model change.* The tighter geo_sd prior
HalfNormal(0.1) failed criteria fixed in advance: the prior predictive (5%
for a spread like sample B's, below 10%) and recovery on sample B (the true
spread outside the interval for social and TV). HalfNormal(0.2) stays. The
logistic curve is now parameterised by its half-saturation point
`x_half ~ LogNormal(log x_ref, 0.7)` and the effect at `x_ref`, the
median on-air week from spend alone (no outcome data). It fits business C's
holdout as before but doesn't remove the divergences: TV's shape is the
cause, not geo pooling (a pooled variant had more: 4.8%).

## PyMC-Marketing: geo pooling and per-geo scaling

*2026-12-08, v0.9. A config change I approved and made after seeing
results.* `model_spec.geo_pooling` draws each geo's coefficient around a
shared channel effect (non-centred Normal with `transform="exp"`:
pymc_extras supports non-centring only for Normal, StudentT and
ZeroSumNormal) and scales per geo with
`DataDerivedScaling(method="max", dims=())`. The scoring fit sees training
weeks only, so its per-geo maxima do too; the leakage test covers both
paths. The first pooled fit on business C didn't converge (R-hat 1.093):
keep its numbers out of comparisons until a fit converges, and keep the
unpooled fit as the comparison point.

## Mark exports with the model version they were fitted with

*2026-12-08, v0.9.* Re-exporting an old posterior with new code adds the
new labels but not the new model: business C's hb fit, re-exported after
the half-saturation change, is still v0.8's `lam` model. hb exports now
carry `notes.model_version` and mark such fits superseded, and
`design_experiment` warns when one feeds a design. Don't design tests from
a superseded fit; refit with the current model after its recovery tests
pass.


## Meridian divergences and re-exports

*2026-12-08, v0.9.* Meridian's export had R-hat but no divergence count,
so the shared divergence rule couldn't apply to it. The exporter now reads
the per-draw divergence flag from `mmm.inference_data.sample_stats`
(`diverging`, or another NUTS name) and records `divergences` and `draws`;
if the flag is missing it says so in the health notes.

To add new fields to an export without refitting, re-export the saved
model: `rapid-mmm-export --model <out>/model.binpb --out <out> --config
<fit config>`. A saved model doesn't carry the fit config's calibration
tests or the registry stamp, so the re-export keeps the calibration
record, `calibration_experiments` and the data fingerprint from the export
it replaces; `--config` adds the spend range, and refuses a CSV whose
fingerprint differs from the fit's. Draws are subsampled with a fixed
seed, so ROI, mROI and intervals come out identical;
`tests/test_meridian_fit.py` checks this (run with `-m meridian`).

## Export adstock in each engine's own convention

*2026-12-09, v0.9.* Each exporter writes `carryover` per channel in its
engine's convention, never converted to one formula. Meridian 2.2.2's
`max_lag` gives max_lag + 1 weights (lags 0..max_lag), always normalised,
geometric or binomial per channel (`adstock_decay_spec`); PyMC-Marketing's
`l_max` gives l_max weights, normalised only if the saved model says so
(its default has changed across versions); hb's l_max weights are
normalised; Robyn's geometric theta is recursive (every lag, unnormalised)
and a point estimate from its selected model. Settings come from the saved
fit, and draws use the curve draws' indices (`notes.exported_draw_indices`)
so the joint posterior is kept. Tests pin the weight count per engine and
compare with PyMC-Marketing's and Meridian's own adstock functions.
Re-exporting saved fits changed no ROI, interval or curve (diffed before
replacing them).

## Robyn's lift calibration scopes

*2026-12-09, v0.9.* Read from Robyn 3.12.1's installed `lift_calibration`
(deparsed from the package namespace). The lift is compared with the
channel's decomposed contribution over the lift dates (`xDecompVec`,
rescaled by liftDays ÷ decompDays).
- `calibration_scope = "total"` takes the whole contribution, including
  carryover arriving from spend before the window. A go-dark test can't
  see that carryover, so this would overstate what the test measures.
- `"immediate"` subtracts the pre-window carryover: Hill at the adstock
  of all spend, minus the adstock rebuilt from in-window spend only. That
  is closer to an in-window go-dark.
- Neither counts the effect after the window ends.

I decided (2026-12-09): neither scope is used by default, and
Robyn stays an uncalibrated scenario in the v0.11 loop.
- `"total"` overstates a go-dark test. The carryover from earlier spend
  keeps arriving while the channel is dark, so it isn't lost.
- `"immediate"` misses the carryover the dark weeks lose after the window.

`"immediate"` over the dark weeks only may be shown as a labelled
sensitivity, as a lower bound.

## hb's adstock alpha can underflow to zero

*2026-12-09, v0.10.* The first hb fit on business D crashed after 12
minutes: "Chain 3 failed with: division by zero". Evaluating the model's
logp and gradient at extreme values of each free parameter found the
cause: at an adstock log-odds of about -750 the sigmoid is exactly 0, and
the gradient of `alpha ** arange(l_max)` evaluates `0 ** -1` at lag 0.
Without a C compiler PyTensor runs that as Python floats and raises,
instead of returning inf (a divergence). Code fix: `adstock_weights` clips
alpha at 1e-12, which changes no value above that;
`tests/test_hb_adstock_gradient.py` failed before it and passes after. The
fit was rerun with the same config and seed. Not yet on `main` (v0.9.0),
which has the same function.

## Unscaled controls make a second intercept

*2026-12-09, v0.10, from the saved business D fit (engines at 0813e3a),
without sampling.* PyMC-Marketing 1.5 scales the target and the channels
but passes controls in raw units. Business D's distribution ACV runs 72–94
with a within-geo sd of only 1.75. With a per-geo Normal(0, 2) coefficient,
`gamma × distribution_acv` is almost a constant per geo, so it trades with
the intercept.

- The intercept went negative in every chain.
- Controls added 653–806 M and media 206–466 M, against 514 M of revenue.
  The three parts summed to revenue in each chain, so media traded
  against the baseline.
- Price's coefficient changed sign between chains.
- All draws hit the maximum tree depth, at step sizes of 4e-4 to 1e-3.

hb standardises controls (pooled mean and sd) and gives each one national
coefficient. The business D fitting plan does the same for PyMC-Marketing
(`docs/fitting_plans/business_d.md`).

## Tell a stuck chain from a competing mode

*2026-12-09, v0.10.* When R-hat is high, read three things per chain:
parameter means, the log-likelihood summed over the observations, and
mixing within the chain (lag-1 autocorrelation, tree depth).

- **A stuck chain.** It sits far below the others (PyMC-Marketing on
  business D: chain 0's log-likelihood is 280–330 units lower, with
  residual sd 9.6% against 6.2%). A mode that far down carries no
  posterior weight. Better sampling geometry fixes it; more draws don't.
- **Competing modes.** Chains mix well within themselves and differ by a
  few units (hb on business D: chain 0 is 10 units better than chains 1–3,
  with likelihood sd about 8). There, TV and OLV swap a near-flat 13-week
  carryover (alpha 0.97 or 0.91), and the pair's total barely moves. Chain
  counts say nothing about the modes' weights: the better mode held 1
  chain of 4. Change the model or priors, not the sampler.

hb's saved posterior has no log-probability, so compute the
log-likelihood from the draws with the code the fit was made with.

## Robyn's theta is each engine's alpha, truncated

*2026-12-09, v0.10.* Carryover priors by channel type use Robyn's
reference-manual theta ranges (TV 0.3–0.8, OOH / print / radio 0.1–0.4,
digital 0–0.3). They are Robyn's documented hyperparameter search bounds,
a rule of thumb, not empirical estimates: say so wherever they're cited.

Robyn's geometric theta is the weekly decay theta^l at every lag,
unnormalised. Meridian (`alpha_m`, max_lag + 1 weights), PyMC-Marketing
(`alpha`, l_max weights, `normalize=True`) and hb (`alpha`, l_max weights)
all decay geometrically and normalise, so alpha = theta: a prior on theta
is a prior on alpha. The engine keeps only its first n lags, dropping
theta^n of Robyn's carryover (5.5% at 0.8 with 13 lags).
`carryover.from_robyn_theta` does the mapping; `tests/test_carryover.py`
checks it against hb's and PyMC-Marketing's own adstock (it failed once
with Meridian's count set to max_lag instead of max_lag + 1).

## A prior predictive gate tells the priors apart

*2026-12-09, v0.10.* Fixed before any plan refit: media's prior share of
revenue must have a 90% interval inside 1–30%. On business D (no
sampling, `rapid_mmm.priors`):

| Prior | Media share, 90% |
|---|---|
| hb v0.9, HalfNormal(0.25) at reference spend | 49%–146% (fails) |
| hb, ROI-scaled (LogNormal(0.2, 0.9) on ROI at reference) | 4%–19% (passes) |
| PyMC-Marketing default, Normal(0, 1) on log beta, pooled | 308%–1,568% (fails) |
| PyMC-Marketing, ROI-scaled | 4%–18% (passes) |

The numpy check for PyMC-Marketing reproduces PyMC-Marketing's own prior
(`pm.draw` of `channel_contribution` × the target scale): 5th / median /
95th 3.83 / 8.03 / 19.66% against 3.82 / 8.15 / 18.47%; a test keeps them
within 10–15%. The fit commands run the gate before sampling when the
config says `prior_gate: true`, write `prior_check.json`, and never adjust
the prior to pass.

*2026-12-20, v0.12.1:* grading never ran the check, because the file sat
beside the saved model, not the export, and only for gated fits. The hb
and PyMC-Marketing exporters now write it beside every export. It needs
no posterior, so a saved fit gets it on re-export: business F's hb file
came out byte-identical to the one its fit wrote. A model the check
doesn't cover writes none instead of failing the export (an hb Hill
model raised before this was caught by its test). Grading adds the
per-model `prior_check` and the not-assessed line only where they apply,
so grades with no such file stay byte-identical.

*2026-12-30, v0.12.4:* the numpy check knows one PyMC-Marketing model:
regions pooled, geometric adstock, logistic saturation. Every other one was
skipped, and its channels' grades didn't say so (issue 171). Those models are
now read from the export's own prior draws (`prior_roi`, there since 0.10.0):
return times spend, added up over the channels draw by draw, over the outcome.
Business F's config gives its priors, so both ways can be compared: 3.9% to
25.0% from the config, 3.6% to 25.7% from the draws.

Four things to keep. The saved model decides which way it is, since a config
changed after the fit describes another model and could pass one that fails.
PyMC-Marketing saves each model's curves and priors, so build the config's
model and compare those: in a list of settings, one is easily left out. Read
the data and the seed from the model too: two earlier years without spend, added
to the file after the fit, would have turned a D into a pass. Read a blank in
that data as 0, as the fit did. Left blank, media's share was NaN to NaN, and no
comparison with NaN is true, so a grade took the check as passed. And returns
add up to media's total only when the link is identity.

What the defaults give, on models fitted with the config `init` writes:

| PyMC-Marketing model | Media's prior share of revenue |
|---|---|
| Business E, national totals, four of its ten channels | 155%–854% (fails) |
| Business F, national totals | 145%–690% (fails) |
| Business F by region, not pooled | 183%–307% (fails) |

*2026-12-30, v0.12.4:* hb's check counted spend split by creative as zero
([issue 194](https://github.com/dataloton/rapid-mmm/issues/194)).
`media_terms` takes the creatives' weights, and without them it took the model
for one that has no creatives. The check never passed them. On `data/hb` with
`effect_prior: "roi"`, only TV split, media's range was 2.6% to 24.0%, a pass;
with the weights it is 5.7% to 37.3%, a fail. One test did run the check on that
sample, but asked only for a range that isn't empty. The weights now have no
default, creatives without them are an error, and the check draws them from the
model's own priors. They average 1 over a channel's spend, so splitting it by
creative hardly moves the range (0.3 points at most here). The new tests compare
the range with that of one column per channel, and with draws from hb's own PyMC
model.

## A sensible media share doesn't make sensible sales

*2026-12-23, v0.12.2.* The gate above looks at media's share of revenue
only. Simulating whole sales histories from the same priors tells another
story: business F's PyMC-Marketing config puts 49% of its simulated
region-weeks below zero, and business D's plan config, whose media share
passes the gate, 41%. hb's are far closer (4.7% and 7.7%), though on F
they too swing more than the business does. On F, PyMC-Marketing's below-zero
share doesn't come from its weekly noise (49.2% with it and without it).
The intercept is part of it (31.6% with the intercept held at the observed
level); the rest isn't isolated yet. The noise is what makes the simulated
weeks jump. Until that is diagnosed the check is a trial: the numbers go
into `prior_check.json` and nothing shows them, since a warning on every
model says little about any of them.

Two things followed for the check itself:

- An observed value can fail a range from below as well as from above, and
  the two mean different things: "the priors allow far more movement than
  this business has" against "the priors can't reach this". The block
  records which (`observed_is`). A planted tenfold December failed hb from above, but
  PyMC-Marketing from below (7.88 against 9.96–38.67): priors that loose
  can't flag a wild history.
- The thresholds, seed and exact configs were written into
  [DECISIONS.md](../DECISIONS.md) before any business was scored, so the
  failed acceptance test is recorded as a failure instead of being tuned
  away.

## The ROI-scaled prior is exact in hb, approximate in PyMC-Marketing

*2026-12-09, v0.10.* hb's prior is on the effect at reference spend, so
LogNormal(0.2 + log(x_ref · Σ scale / Σ ymean), 0.9) gives exactly
Meridian's default ROI prior there. PyMC-Marketing's logistic saturation
has its own lam, so the conversion uses the median of lam's Gamma(3, 1)
prior: implied ROI medians come out 5–15% below 1.22 on business D. Report
the implied ROI prior per channel (R23 c3) rather than claim the match.

## PyMC-Marketing's time-varying intercept: the lengthscale is in weeks

*2026-12-09, v0.10.* The HSGP time index steps one unit per date, so
weekly data gives a lengthscale in weeks. PyMC-Marketing 1.5's default
InverseGamma(mu 5, sigma 10) puts 90% within 1.2–13.7 weeks, finer than
hb's and Meridian's 12.9-week knot spacing. `model_spec.intercept_lengthscale`
passes `HSGPKwargs(ls_mu, ls_sigma)` as `intercept_tvp_config`; the plan
uses mu 27.17, sigma 13.59 (5% at 12.9 weeks, 95% at 52). PyMC's
InverseGamma(mu, sigma) is alpha = mu²/sigma² + 2, beta = mu(alpha − 1).
Dimension names must not clash with PyMC-Marketing's own variable names
(hb's `spline_increment` and `event_geo_week` were renamed for that).

## PyMC-Marketing's intercept prior under a time-varying intercept

*2026-12-09, v0.10.* `model_config["intercept"]` is the prior on
`intercept_baseline` when `time_varying_intercept` is on (the HSGP
multiplies it). Business D's plan sets Normal(0.5, 0.5) per geo on per-geo
max-scaled revenue (a geo's mean is 0.58–0.67 of its maximum), in place of
Normal(0, 2), which allowed negative intercepts. `model_spec.intercept_prior`
needs geo pooling, because the centre assumes each geo is scaled by its own
maximum; a test draws the built model's prior.

## Per-chain summaries in every export

*2026-12-09, v0.10.* Every Bayesian exporter writes `model_info.chains`.
It holds per-chain means of carryover and switch-off ROI by channel,
log-density mean and sd, and divergences. So the knowledge base can tell a
stuck chain from competing modes without the saved posterior
([DECISIONS.md](../DECISIONS.md#every-bayesian-exporter-writes-a-per-chain-summary)).

- **Where the draws come from.** Every exporter's flattened draws are
  chain-major, so `export_common.chains_first` restores (chain, draw).
  PyMC-Marketing and Meridian use every draw. hb computes outcomes only at
  the exported draws, so its ROI and log-density are per chain over those.
- **hb's log-density.** hb saves no log-probability, so its log-density is
  the outcome's log-likelihood (the model's Normal over the fitted
  geo-weeks, without lift-test terms) at each exported draw.
- **Business D's hb fit.** The odd chain is the better fit, not a stuck
  one: chain 0 has log-likelihood 3842 against about 3832 (sd about 8),
  with TV carryover 0.97 against 0.22 and OLV 0.42 against 0.91. Equal
  chain counts say nothing about the two modes' weights, and the data
  slightly favour the minority mode.
- **Divergences.** hb now records them per chain at fit time. Older hb
  fits have only the total, and their block leaves divergences out.
- **ArviZ 1.x** (1.3 here) loads saved models as xarray `DataTree`, and
  `az.InferenceData(...)` no longer exists. Exporters read groups with
  `getattr(idata, "sample_stats", None)`, which works on both. Tests
  build planted data with `xr.DataTree.from_dict`.

## A 12.9-week baseline already carries the year

*2026-12-09, v0.10.* A 13-knot piecewise-linear baseline over 156 weeks
(knots 12.9 weeks apart) reproduces the yearly cycle: it fits sin1, cos1,
sin2 and cos2 of the day of year with R² 0.99, 0.99, 0.16 and 0.97. So
yearly Fourier terms beside it are nearly collinear with it. hb's and
PyMC-Marketing's plan configs carry both (`yearly_seasonality: 2` and the
smooth baseline).

The baseline must be about a year coarse to leave the cycle to the
Fourier terms: with 4 knots (51.7 weeks) R² is at most 0.12, while with 9
knots (19.4 weeks) it is still 0.89–0.91 on the first pair. Proposed for
both plans (business D point 11A, business E point 8), not built.

## A static argument must be hashable

*2026-12-23, v0.12.2.* A Meridian fit with `target_accept` set stopped on
Colab with "Non-hashable static arguments are not supported … {'target_accept_prob':
0.95}". Meridian 2.2.2 takes the target only through
`sample_posterior(dual_averaging_kwargs=…)`, and its JAX backend compiles
the sampler with that argument static: JAX uses the value as a cache key,
so it must be hashable, and a dict isn't. `meridian_export` now passes a
dict that has a hash (`_HashableKwargs`). TensorFlow Probability copies it
with `dict(…)`, so nothing after that sees a difference. My earlier test's
stand-in only recorded the argument, so it passed; the stand-in now hashes
it, as JAX does.

**Checked on a real fit, 2026-12-25:** business F on Meridian 2.2.2 with
`target_accept` 0.95, 2,000 adaptation draws, 2 seasonal pairs and seed 1
sampled without the error, and a plain dict still raised it there. It ran
on this laptop with Rapid MMM's AVX2 check skipped and jaxlib 0.11.2
([how](#meridian-ran-without-avx2-the-jaxlib-version-and-the-c-runtime)).
It had 0 divergences and a smallest ESS of 457, but R-hat was 1.013 (on
`mu_t`), above the 1.01 that passes, so its health is still REVIEW. The
ROIs were within 0.2% of the committed fit's. So 0.95 removes divergences
here; it doesn't cure a REVIEW fit. Not tried with Meridian 2.3.

## A baseline that fits the season doesn't forecast it

*2026-12-23, v0.12.2.* Meridian's first business F fit had a training
WMAPE of 1.3% and a holdout WMAPE of 7.5%, too low in all 12 held-out
weeks (October to December). It has no seasonal term: 13 knots follow the
year where there are training weeks, and after the last one the baseline
stays flat. hb and PyMC-Marketing carry 2 yearly Fourier pairs forward
and miss by 1.3–1.4%.

A linear regression shows the same thing without Meridian: region
intercepts, the 13 knots, price, holiday and adstocked spend, fitted on the
144 training weeks. Its holdout WMAPE is about 7%, all too low, and 1–2%
with 2 pairs. Two versions with different adstocks agreed on that much, not
on the decimals.

Business F is a best case: its generator makes the season from these same
terms (period 52.18 weeks, one yearly and one half-yearly wave). A better
holdout there doesn't show that 2 pairs suffice on real data. The number
is hb's and PyMC-Marketing's, which have the same advantage.

So the pairs should help with the 13 knots kept. The two still compete in
the training weeks (the section above), so check R-hat and effective
sample size on the real fit before reading its holdout.

`seasonal_controls` in the Meridian fit config adds the pairs. They go to
a temporary copy of the CSV, because the export's fingerprint and its
derivation note (`derived_data`) are about the file in `csv_path`: new
columns there would make the fit count as fitted on other data.

## Meridian's baseline absorbs a control that moves nationally

*Superseded 2026-12-09 by* [the level trade-off](#a-level-trade-off-between-the-national-baseline-and-the-regions): in the saved model distribution's coefficient agrees across chains (0.25–0.29). The measurements below stand; the explanation was wrong.

*2026-12-09, v0.10.* Business D's Meridian plan refit: every chain
agrees on media, but R-hat is 8.1 on `mu_t`, the national time effects.
Half of `distribution_acv`'s within-region movement is a national rise
that the 13-knot baseline fits with R² 0.99 (0.90 with a straight line).
So nothing separates distribution's coefficient from the baseline.

The proposed fix keeps only the regional part (each region-week minus that
week's mean across regions). The Quebec step still identifies it, and the
baseline takes the national rise. This is a hypothesis until the saved
model's per-chain distribution coefficient and `mu_t` confirm the split.
Check a control's national share against the baseline before fitting
(business D point 11B).

## A level trade-off between the national baseline and the regions

*2026-12-09, v0.10.* Business D's Meridian plan refit has R-hat 8.1 on
`mu_t`. Read per chain in the saved model (by me, off this laptop):

- distribution's coefficient agrees (0.25–0.29);
- `mu_t`'s level is −1.16, −0.75, −1.20 and −1.03;
- `mu_t` + mean `tau_g` is −0.80 to −0.87 in every chain.

The chains add a constant to every region's offset and take it from the
national baseline, and the fit doesn't change. Only the priors hold that
shift: with 18 regions its sd from a Normal(0, σ) `tau_g` prior is about
σ/√18, about 1.18 at σ = 5. Media R-hat is 1.01–1.07 (TV 1.10), so the
answer barely depends on it, but the combined regional baseline still
reaches R-hat 2.0.

Check the sum per chain before blaming a control: a control-baseline
trade-off shows in the control's coefficient, a level trade-off doesn't.
The knowledge-base entry `baseline-level-tradeoff` reads the two levels
per chain. The proposed fixes are in business D's plan point 11C.

*Update 2026-12-09:* the cause in business D was the four anomaly
indicator controls, each an extra intercept per region after Meridian
standardises it ([below](#indicator-controls-become-per-region-intercepts-after-scaling)).
The fix is a mask, not a prior. The σ/√18 figure above assumed a free
`tau_g`; Meridian 2.2.2 fixes one region's offset at 0
(`tau_g_excl_baseline`).

## Check what a channel's own variation moves with before blaming the season

*2026-12-09, v0.10.* Business E's Meridian TV ROI is 8.12 against a true
switch-off of 3.34. A seasonal fix (Fourier terms, fewer knots) was
proposed and not adopted; the diagnosis came first
(`scripts/business_e_tv_diagnosis.py`). Residualised on the regions and
the 13-knot baseline, TV's adstock moves with OLV (0.85) and streaming
video (0.86), not with feature, display, discount, holidays or organic
search (|r| ≤ 0.08). Meridian gives TV 87.4M of the video group's 111.8M,
about the group's whole true switch-off (85.1M). Residualise on what the
model's baseline takes, then correlate: the twins are what the channel
can absorb. Brand series that move with it may be its own pathway, not
controls to add.

## Indicator controls become per-region intercepts after scaling

*2026-12-09, v0.10.* I found this in business D's saved Meridian plan
refit. Meridian standardises each control column and fits a coefficient
per region (`gamma_gc`). A 0/1 indicator for one region-week becomes,
after standardising, a near-constant small offset in every other
region-week, so each indicator acts as an extra intercept per region. The
chains disagreed on them (Calgary's −2.6 to +0.6) and `mu_t` shifted to
compensate, which gave R-hat 8.1 on `mu_t`; it wasn't distribution (its
coefficient agrees, 0.25–0.29) or the offsets' prior.

Mask such weeks out of the likelihood instead (`exclude_geo_weeks`, which
Meridian 2.2.2 takes as a per-geo holdout, `GeoHoldoutSpec`), as hb and
PyMC-Marketing already do. Meridian's KPI scaling still includes masked
weeks (the holdout leak), which is negligible for a few region-weeks. In
2.2.2 the regions' offsets' prior is `tau_g_excl_baseline` (one region
fixed at 0), default Normal(0, 5); there is no `tau_g` argument.

## Masked region-weeks are not a test set

*2026-12-10, v0.10.* Meridian masks `exclude_geo_weeks` through its
holdout, so its predictive accuracy and its own goodness-of-fit check score
the masked anomaly weeks as Test. Business D's 11C fit: test R² −2.19 and
MAPE 66% on 4 anomaly weeks, and the server's verdict became "Not
reliable". Masked weeks are scored nowhere: the fit metrics keep the fitted
weeks (`regrade_masked`, `results.masked_fit`), and a saved export is
re-graded without refitting (`regrade_export`, which records the date,
reason, "no refit" and the original verdict in `health.regraded`). Meridian
2.2.2's saved models also carry no
`target_log_prob`, so its per-chain block has no log-density
(`log_density_missing`).

## Ask the CPU for AVX2 before importing Meridian

*2026-12-13, v0.12.* Meridian's x86 libraries are built for AVX2. This
laptop's AMD FX-9590 has AVX but not AVX2. With `rapid-mmm[standard]` on
Python 3.12, each import ran in its own process:
- `import meridian` and `import jax` raised jaxlib's guard,
  `RuntimeError: This version of jaxlib was built using AVX2
  instructions…`;
- `import tensorflow` failed with "DLL load failed … initialization
  routine failed".

Each exited with code 1: a Python exception, not a killed process. A
library without such a guard would hit an illegal instruction and stop the
process, which in the MCP server would take every tool down.

So `require_extra("meridian", …)` asks the CPU first, before any
Meridian code is imported, and before the Python-version and install
checks, since neither helps a CPU without AVX2:
- **Windows:** `IsProcessorFeaturePresent(40)`, `PF_AVX2_INSTRUCTIONS_AVAILABLE`.
  Microsoft's page says the constant is supported from Windows 10
  version 2004 (build 19041), so an older build counts as "can't say".
- **Linux:** the `flags` line of `/proc/cpuinfo`.
- **macOS:** `sysctl -n hw.optional.avx2_0`. An x86 Python under Rosetta
  is pointed to a native arm64 Python.
- **ARM** (Apple Silicon, Linux aarch64) isn't checked. JAX lists Mac
  aarch64 CPU as supported and TensorFlow ships macOS arm64 wheels;
  neither build uses AVX2.

When the system can't say, jax is imported in a child process, and a
crash there (0xC000001D, SIGILL) or an AVX message counts as "no AVX2".
A raw AVX2 error reached some other way is explained, not reported as a
bug. On this laptop the real `rapid-mmm-fit` now stops with the
three-part message, exit code 1, and no Meridian, JAX or TensorFlow
module loaded. `tests/test_avx2.py` stubs the CPU and runs every route.
In two rounds of fail-once, sixteen tests failed across seven mutations.

*Corrected 2026-12-24:* TensorFlow's failure above wasn't about AVX2; see
the next section. The check itself is unchanged.

## Meridian ran without AVX2: the jaxlib version and the C++ runtime

*2026-12-24, v0.12.2.* On the same FX-9590 (AVX, no AVX2; Windows 10,
Python 3.13), each library loaded in its own process:

| | Microsoft C++ runtime 14.22 (2019, this laptop's) | 14.51 |
|---|---|---|
| jaxlib 0.7.2, 0.11.1, 0.11.2 | "DLL initialization routine failed" | loads, multiplies matrices correctly |
| jaxlib 0.12.2 | not tried | its AVX2 guard stops it |
| TensorFlow 2.21.0 | the same "DLL" error; its hint names both the CPU and the runtime | loads |

TensorFlow Lite also needs `VCRUNTIME140_THREADS.dll`, which 14.22 doesn't
have ("the specified module could not be found"). The 14.51 files came
from PyPI's `msvc-runtime` in a scratch environment and were loaded first;
nothing on the laptop was changed.

Meridian 2.2.2 with jaxlib 0.11.2 then fitted business F, with our own
AVX2 check skipped:

| | This laptop | The Colab export (branch `v0.12.2-meridian-business-f`) |
|---|---|---|
| ROI: TV, online video, search, social | 2.807, 1.796, 5.315, 1.538 | 2.806, 1.795, 5.302, 1.540 |
| Health | REVIEW, 5 divergences | REVIEW, 12 divergences |
| R-hat, bulk ESS | 1.006, 987 | 1.009, 1,201 |
| Holdout R² | 0.982 | 0.982 |
| Fitting time | 1,014 s | 841 s |

- **Before blaming the CPU for a DLL that won't load on Windows, check the
  C++ runtime's version.** An old runtime gives nearly the same message.
- **Compare two fits only on the same settings.** A first run used the
  example's defaults (500 tuning steps, no seasonal controls) and failed
  the posterior predictive check. So did Colab's first run on those
  defaults: it was the settings, not the laptop.
- The product still asks for AVX2. Allowing `jaxlib<0.12` with AVX is a
  proposal for 0.13, not a change made here.

## hb on business C: more tuning moves it from FAIL to REVIEW

*2026-12-13, v0.12.* A refit of business C's hb with the v0.8 settings
(`hb_before.json`, seed 1) failed health: 64 divergences (3.2%), bulk
ESS 98 and R-hat 1.027, both on the intercept. The v0.8 run had 46
divergences, ESS 237 and R-hat 1.013. I approved one change, tune 3000
and `target_accept` 0.99 with the same seed. It gave REVIEW: 1
divergence, ESS 211 and R-hat 1.018, the worst ESS and R-hat still on the
intercept. In-sample R² is 0.92. It took 1,724 s to sample, against
650 s. So the sampler settings were part of the problem, and the
intercept is still the weakest-identified parameter. That makes it a
model issue for v0.13: intercept identifiability. The tuned fit ships in
the default sample (REVIEW, like the others; approved 2026-12-13). The
failed refit stays out of the repository.

## Read user CSVs with utf-8-sig

v0.12. Excel's "CSV UTF-8" format starts with a byte-order mark. Read
with `utf-8`, the mark becomes part of the first column's name
(U+FEFF, then `week`), so Robyn's reader said the file had no `week` column.
hb already read with `utf-8-sig`, which drops the mark and reads a file
without one unchanged.

Robyn's reader (`robyn_export.read_national`) wasn't the only one on the
path: the export's spend range (`export_common.spend_range`, used by
every exporter) reads the same file and failed next with a `KeyError`.
Both now read with `utf-8-sig`. The test feeds one file with and without
the mark to both and expects identical results. It failed on each reader
in turn before the fix.

The converted Meridian prior (`converted_prior.region_history`) read the
weekly CSV with `utf-8` too, and failed the same way (a `KeyError` on the
date column). Fixed 2026-12-14 with the calibration changes
(`tests/test_calibration_inputs.py` feeds it one file with and without
the mark; the marked one failed before).

`registry.records_from_csv` (a CSV of experiments a person may write in
Excel) was next: with a mark it said the file was missing its first
column, `id`. Fixed 2026-12-14 (`tests/test_data_templates.py` reads the
template with and without the mark and expects the same records; the
marked one failed before).

Still plain `utf-8` after that: `arima_benchmark.py` (the weekly data,
for 0.12.1), and the readers of files rapid-mmm writes itself
(`results.py`, `views.py`, `evidence.py`, `export_common.py`), which
never start with a mark. The lesson: after a
rule about how a user's file is read, grep every `open(` and
`read_text(`, not only the readers on the path that failed.

## A region coded NA was read as an empty cell

*2026-12-26, v0.12.3* ([issue 109](https://github.com/dataloton/rapid-mmm/issues/109)).
pandas reads `NA`, `N/A`, `null` and `None` as empty. I expected a
PyMC-Marketing fit to drop such a region. It can do worse: the library
shapes the data with `to_xarray`, which gives a blank region the last
region's place, so its rows replace that region's or are dropped,
depending on the order of the rows.

**Checked with a small real fit** (business C's data, five regions, the
first renamed `NA`; the file's revenue is 4,514,321):

| | Regions | Revenue in the model |
|---|---|---|
| Before the fix | 4 | 4,297,568 |
| After the fix | 5 | 4,514,321 |

Before the fix, region `g05` held `NA`'s revenue (672,524 instead of
216,753). After it, the model is identical to one fitted with the region
called `g01`: the same data in every cell and the same log-probability at
four points. The fits were short and fail their health checks, so they
prove the regions, not the returns.

- **A converter isn't enough.** pandas 3 blanks `NA` even in what a
  converter returns. `regions.read_frame` reads the region column a second
  time, alone, as text with nothing read as empty.
- **An export's own numbers can't show it.** They add up, for the wrong
  regions. So the model's regions are compared with the file's before any
  sampling, and the export lists them.
- **An old export is failed, not repaired:** the rows went into the fit
  wrong. It is recognised by its regional spend record, which Rapid MMM
  read with `csv` and which names the region the model lacks. A code read
  as a number (`1` for `01`) is the same region.
- **Say the right cure everywhere.** The failure first reached the grades
  as "refit with more tuning". A new reason for a failed model needs its
  own words in every place that explains one.
- **Robyn was safe:** its regions are added up with `csv` in Python, and
  the file R reads has no region column.
- **A config's regions are checked in one place** (`regions.check_config`),
  for every engine and every field that names one, used by that engine or
  not. Before, `exclude_geo_weeks` stopped in all three engines that read
  it, but a lift test's `geo` gave a library message with no region in it,
  and was ignored on national data. Keeping `01` as text makes such a
  mismatch likelier, so the message gives the file's spelling. The other
  way round, a config may write region 10 as a number: compare as text.
  An engine's own name for data with one series must still be accepted
  (`national` in hb, `national_geo` in Meridian, which renames a file's
  only region): my first version refused both, and a review found it.
  `rapid-mmm check` doesn't run this check yet
  ([issue 116](https://github.com/dataloton/rapid-mmm/issues/116)).
- **Not checked by a real fit:** Meridian, whose loader is covered by
  stand-ins and by reading its code.

**A merge without conflicts can still break.** My reader took
`cfg["geo_column"]`; the pull request merged before it had just made that
key optional, so a national file would have stopped with a `KeyError`. Git
saw two separate edits and reported nothing. After a rebase, read each file
both sides changed and rerun the other pull request's own tests: 15 of its
tests in `tests/test_national_data.py` fail with this fault put back.

Tests: `tests/test_na_region.py`.

## A missing row was added up as nothing

*2026-12-27, v0.12.4* ([issue 120](https://github.com/dataloton/rapid-mmm/issues/120)).
I removed 10 of `on_toronto`'s weeks from business F's file and read it
with each engine, then did the same with 8 weeks removed from every region:

| | 10 region-weeks missing | 8 weeks missing everywhere |
|---|---|---|
| Robyn | 674.2M for 681.9M, nothing said | accepted |
| ARIMA benchmark | adds up the same way | accepted |
| PyMC-Marketing | 674.2M, the holes as zero sales | accepted |
| hb | refused | accepted |
| Meridian | refused, without naming the region | refused |

With its prior check on, PyMC-Marketing stopped at "nan% to nan%" instead.
That is how business F's config is set, so I first thought it always did;
`init` leaves the check off.

- **A gap changes figures too.** Engines count weeks by position. At a
  carryover of 0.6 over 13 weeks, TV's effective spend in the week after
  the gap came out 45.5% too high.
- **Compare names as the engines do.** My first version stripped the spaces
  around a region, so `on_toronto ` with a space passed the check and was
  then fitted as a second region.
- **Use the dates the engine will use.** PyMC-Marketing reads dates through
  pandas, which takes forms the other engines refuse. A check on the file's
  text found no gap in `01/02/2023`.
- **A warning can raise a model's standing.** Added to an export with no
  health record, the new check made "unknown" into "usable with caution",
  and the model would have entered the grades and the report.
- **A refusal needs a way through for data that is right.** A region that
  opened partway through has no rows to add. Zero sales looks like the
  answer and isn't: with 26 zero weeks put in front of `on_toronto`, a
  simple regression gave search a return of 26.59 where it was 2.45 from the
  launch on. Leaving incomplete weeks out for every region doesn't work in
  the middle of the period either, since that makes a gap.
- **The client report** stops on such data when its run file names the
  weekly data and the config. Without them it was built from the short
  totals: no slide showed the 674M, but media's share of revenue is worked
  out from it.

Tests: `tests/test_missing_weeks.py`.

## Two rows with one name, and only the last was kept

*2026-12-29, v0.12.4* ([issue 136](https://github.com/dataloton/rapid-mmm/issues/136),
[issue 137](https://github.com/dataloton/rapid-mmm/issues/137)). A Robyn
config with `{"tv_brand": "tv", "tv_retail": "tv"}` gave an export with two
`tv` rows. The loader puts the rows in a dictionary by channel, so the last
one replaced the first. On the saved result of a real Robyn 3.12.1 run, with
two channels given one name, 759,441 and 393,496 of spend loaded as 393,496.
Every version from 0.6.0 to 0.12.3 did this.

- **Refuse in the writer and in the reader.** The refusal before the fit stops
  new cases. Exports already made need the loader's.
- **Nothing in the export can correct it.** The two rows are separate
  models of the two columns, so the model needs fitting again. An export made
  again from the saved model is refused before it replaces any file.
- **A bad export stops every model beside it,** so the message has to say how
  to load the others. Where that is depends on what listed them: `models.json`
  or the models setting. With one model there is nothing else to load, and the
  sentence isn't there. A test follows the step and loads the others.
- **An export by region repeats a channel once per region.** The check counts
  a channel within each region.
- **One table, two kinds of name.** The data check and PyMC-Marketing put
  channels and controls in one table. `init` calls the channel `promo_spend`
  `promo`, so a `promo` control gave two columns with that name and a
  `TypeError`. The suggested name must be free too: with `promo_media` taken,
  it is `promo_media_2`.
- **A column the config doesn't use can clash as well.** PyMC-Marketing
  renames the spend columns to the channels' names, and an unused `promo` in
  the file made two. It is left out now. The date, region and outcome columns
  never are, or a channel's spend could stand in for the outcome.
- **To test what happens before sampling, stop at `pm.sample` itself.** With my
  own step before it replaced, the fit seemed to go ahead with the wrong
  column. PyMC-Marketing's `fit` refuses the repeated name just before it
  samples, and on 0.12.3 every way into it did.

Tests: `tests/test_channel_names.py`.

## A re-export keeps nothing from another fit

v0.12 (sweep HIGH 8, 9). Re-exporting a saved model writes over an
export folder. Two things survived from whatever export was there before:

- `write_export` wrote the optional files (holdout predictions, curve
  draws, interactions and their draws, the creative tables) only when the
  export had them, and never removed old copies. `MMMResults.load` reads
  any it finds, so a model without creative effects could load another
  fit's creative table.
- `carry_forward` copied the replaced export's calibration record,
  registry stamp, data fingerprint and spend range whatever fit it came
  from. A fingerprint check could then pass on another fit's fingerprint.

The fit itself is the only thing that knows its config and data, so each
fit now records both (`fit_identity`: a hash of the config as fitted and
the data fingerprint) beside the saved model, where a re-export finds it,
and in the export. A re-export carries the fields only when the replaced
export's record equals the model's; otherwise it carries nothing and says
why. Models saved before v0.12 have no record, so nothing is carried for
them: re-export them with the fit config (Meridian's `--config`) or refit
to get the fingerprint back. The data fingerprint alone wasn't enough: a
refit with another config on the same data would have kept a calibration
record from the old config.

Not carrying a calibration record mustn't make a model look uncalibrated.
Meridian writes its registry record (`calibration_experiments`, with the
converted priors) only at fit time, so a re-export without it read as
uncalibrated, and grading then skipped the prior-overridden cap (business
E's TV). The re-export now records `calibration_unknown` with the old
record. Grading reads that record as the fit's calibration, and the tools
say "calibration unknown". Unknown is graded at least as strictly as
calibrated: the same caps, and readouts never counted as independent.

The tests run Robyn's real re-export from the committed fixture (no R
needed). Each failed on the old code: a planted `creative_summary.csv`
survived, and another fit's calibration and spend range were carried.

*2026-12-23, v0.12.2:* `prior_check.json`, added in 0.12.1, is written
after `write_export` and wasn't in `OPTIONAL_FILES`. A PyMC-Marketing
re-export without `--config`, or a model the check doesn't cover, kept the
old fit's file, and grading read it. `write_export` clears it now, and the
PyMC-Marketing re-export puts it back only for the same fit
(`same_fit_prior_check`): clearing it always would have lifted a D cap by
exporting again. The fit's record is inside the file: my first version
trusted `model_info.json` beside it, which 0.12.1 could have stamped with
the new fit's record while leaving the old fit's file. What a command
clears before it can fail, it puts back when it does: a mistyped
`--interactions` path lost the file, and the retry couldn't restore it.

*2026-12-23, v0.12.2:* the same failed command cost more than that file.
`write_export` wrote the new `model_info.json` first and `carry_forward`
added the fit's record last, so anything failing in between left an
export with no record. The retry compared that with the saved model, read
"another fit", and dropped the calibration record and the spend range.
`calibration_unknown` didn't catch it either: the half-written export no
longer said it had been calibrated, so grading could read a calibrated
model as uncalibrated. Now the `--interactions` file and the config's data
file are read before anything is overwritten, and a failure after that
(a table open in Excel, Ctrl-C) puts the old files back
(`restored_on_failure`, held until `carry_forward` has run). A file another
program won't let go of can't be put back: its old contents stay beside it
as `<name>.before`, and the next export puts them back before it reads or
writes anything (`finish_restore`). My first version asked the reader to
rename the file; an ordinary retry that failed too then overwrote the only
good copy. A killed process, a power
cut or a full disk can still leave a half-written folder. So can a refit
that fails after its export was written: that export has replaced the old
one, as a refit is meant to.

Two things I got wrong on the way. I first wrote `model_info.json` last
instead of restoring the files. That kept the record, but it left one
fit's tables under another's `model_info.json`. It also met an older gap:
hb and Robyn kept the old fit's record in the model folder until the new
fit's export finished, so a refit whose export failed could be re-exported
with the old fit's calibration, as "the same fit". A fit now removes that
record before it replaces the model (`forget_identity`). R writes Robyn's
model only after the whole search, so a run that fails before that puts
the record back with the old model's `job.json`. And my first test
said hb had the data-file case, because it stubbed the loader that reads
the data; check that a stand-in doesn't remove the step that already
protects you.

## Meridian's word for a count

*2026-12-29 · v0.12.4.* Meridian's `kpi_type` is `revenue` or `non_revenue`, in
every version from 1.0.0 to 2.3.0. It stops on anything else ("Invalid
kpi_type"). From 0.12.0 to 0.12.3, `init` wrote `non-revenue` for a count, so
Meridian couldn't be fitted on orders with the config `init` writes. The
`calibration` tests in a config had it the other way round: they refused
Meridian's word and passed on ours, which its `CalibrationBuilder` refuses.

`init` tested its own file, and no test looked at what reaches Meridian.
`test_meridian_gets_a_kpi_type_it_accepts` now does. `outcomes.meridian_type`
turns either spelling into Meridian's, so a config that `init` wrote before
0.12.4 can be fitted as it is.

## A fit that leaves rows out says so in its export

*2026-12-30 · v0.12.4.* `exclude_geo_weeks` takes region-weeks out of an hb,
PyMC-Marketing or Meridian fit. hb and Meridian wrote them in the export.
PyMC-Marketing kept only the names of its indicator columns, inside the saved
model. So nothing that read its export could say that Robyn and the no-media
forecast had kept weeks it left out
([issue 145](https://github.com/dataloton/rapid-mmm/issues/145)).

A setting that changes which rows a fit learns from needs a record in every
exporter that reads it. For PyMC-Marketing,
`test_the_fits_indicators_and_its_record_name_the_same_weeks` holds the
indicators and the record together, and `test_a_saved_model_knows_its_own_config`
reads the record from the export of a real fit that was saved and loaded.

An export without the record isn't one that left nothing out, so no comparison
says anything about it. Its next export can fill the record in, but only from a
config that gives exactly what the model kept. Otherwise the command says that
the export can't name the weeks.

## A check speaks only of what it checked

*2026-12-31 · v0.12.4.* hb's curve-shape check compares how wide the
half-saturation point is before and after the fit. Its message ended "returns
near current spend are reliable", and the dashboard showed that for channels
graded D. The check never looks at the return, so it can't call one reliable.
The message now stops at the curve and points to the grade.

The sentence is saved in every hb export, and an export can't be written again
without its model. `results.shape_texts` puts it right as the export is read,
so the tools, the report and the dashboard all get the new text. The committed
exports stay as they were.

Tests: `test_no_curve_shape_text_calls_a_return_reliable`, which reads every
committed export, in `tests/test_client_statements.py`.
