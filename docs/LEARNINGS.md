# Learnings

One line per lesson: date, version, the rule, and a link to the
explanation in [`learnings/`](learnings/). Check here before debugging an
error or making a design decision. Add an entry in the same commit as the
fix, workaround, root cause or decision. If an entry turns out wrong,
don't delete it: strike it through, add *Superseded YYYY-MM-DD by* and a
link to the entry that replaces it. Decisions themselves (date, reason,
alternatives rejected, where implemented) are in
[DECISIONS.md](DECISIONS.md). Modelling findings for real runs (symptom,
diagnosis, fixes, evidence) are entries in the knowledge base,
`src/rapid_mmm/knowledge/` ([knowledge.md](knowledge.md)).

## Engines

- 2026-12-06 · v0.3–v0.6 · Probe the installed library's API first; check every export against the library's own ROI and mROI. [→](learnings/engines.md#check-the-installed-api-and-match-the-librarys-own-numbers)
- 2026-12-06 · v0.3 · The server imports no numpy or modelling library; exporters import numpy inside functions. [→](learnings/engines.md#the-server-stays-light)
- 2026-12-05 · v0.2 · Meridian export: `incremental_outcome(use_posterior=True, …)` matches `Analyzer.roi()` exactly; export before `save_meridian`, fall back to `save_mmm`. [→](learnings/engines.md#meridian-export)
- 2026-12-06 · v0.4 · PyMC-Marketing: the holdout is the final weeks; score on a fit without them, export from a fit on every week. [→](learnings/engines.md#pymc-marketing)
- 2026-12-06 · v0.6 · Robyn 3.12.1: `quiet = FALSE` in `robyn_run`, fall back to 3 Pareto fronts, pass every window date, `mean_response_total` is weekly. [→](learnings/engines.md#robyn-quirks-3121)
- 2026-12-06 · v0.6 · Robyn's draws are model-selection spread: report a range and "k of N models", never a credible interval. [→](learnings/engines.md#robyn-has-no-posterior)
- 2026-12-06 · v0.6 · Limit PCHIP slopes so concave points stay concave; flag non-concave curves instead of smoothing them. [→](learnings/engines.md#smooth-curves-must-stay-concave)
- 2026-12-06 · v0.7 · Meridian's exported holdout matches its own `predictive_accuracy` within 10%, not exactly; say so. [→](learnings/engines.md#meridian-holdout-predictions)
- 2026-12-06 · v0.7 · An under-trained Robyn fit (300 × 2) loses to the benchmark; suspect the fit before the data. [→](learnings/engines.md#an-under-trained-robyn-fit-loses-to-the-benchmark)
- 2026-12-06 · v0.8 · Compute changes item by item so an unchanged budget gives exactly zero (Python and `mmm.js`). [→](learnings/engines.md#an-unchanged-budget-must-give-exactly-zero)
- 2026-12-06 · v0.8 · hb on simulated data: 2% noise is a best case, sample B is 19%; synergy units differ slightly from the generator; align geo order. [→](learnings/engines.md#hb-on-simulated-data)
- 2026-12-06 · v0.8 · Sample B: `target_accept` 0.95 cut divergences from 64 to 19; health stays REVIEW. [→](learnings/engines.md#hb-on-simulated-data)
- 2026-12-08 · v0.9 · Sample A is made-up exports with no weekly data, so calibration demos run on sample business C. [→](learnings/engines.md#sample-business-a-cant-be-recalibrated)
- 2026-12-08 · v0.9 · ROI is switch-off ROI for every engine (synergy included); compare uses each model as loaded. Changes the v0.4 curves-only compare decision. [→](learnings/engines.md#roi-means-switch-off-roi-for-every-engine)
- 2026-12-08 · v0.9 · Contributions stay own effect plus a synergy line (add to 100%); never sum switch-off outcomes. [→](learnings/engines.md#contributions-stay-additive-switch-off-outcomes-are-never-summed)
- 2026-12-08 · v0.9 · Meridian with a national control needs `knots` below n_time (10 on business C). [→](learnings/engines.md#meridian-with-national-controls-needs-fewer-knots)
- 2026-12-08 · v0.9 · Meridian divergences come from `inference_data.sample_stats` (`diverging`); re-export a saved model without refitting, keeping the fit-only fields. [→](learnings/engines.md#meridian-divergences-and-re-exports)
- 2026-12-09 · v0.9 · Export adstock in each engine's convention with draws on the curve draws' indices; Meridian max_lag → max_lag+1 weights, PyMC-Marketing l_max → l_max; settings from the saved fit. [→](learnings/engines.md#export-adstock-in-each-engines-own-convention)
- 2026-12-09 · v0.9 · Robyn 3.12.1 lift calibration: `"total"` overstates a go-dark (counts carryover from earlier spend), `"immediate"` misses post-window carryover; Robyn stays uncalibrated by default, `"immediate"` over the dark weeks only as a lower-bound sensitivity. [→](learnings/engines.md#robyns-lift-calibration-scopes)
- 2026-12-08 · v0.9 · At realistic noise curve shapes are weakly identified: report spend levels and contraction separately; identical flighting or 13% spend variation (search vs intercept) can't be separated. [→](learnings/engines.md#identification-at-realistic-noise)
- 2026-12-08 · v0.9 · hb model change: half-saturation with a spend-only prior centre; geo_sd HalfNormal(0.2) kept (0.1 failed criteria fixed in advance). [→](learnings/engines.md#hb-half-saturation-and-halfnormal02-kept)
- 2026-12-08 · v0.9 · hb exports carry `notes.model_version`; a re-exported pre-half-saturation fit is marked superseded and not used for test design. [→](learnings/engines.md#mark-exports-with-the-model-version-they-were-fitted-with)
- 2026-12-08 · v0.9 · PyMC-Marketing geo pooling (approved config change after seeing results); per-geo scales from training weeks; unconverged fits stay out of comparisons. [→](learnings/engines.md#pymc-marketing-geo-pooling-and-per-geo-scaling)
- 2026-12-09 · v0.10 · Robyn's theta ranges are its documented search bounds, not evidence; theta = alpha in Meridian (max_lag+1 weights), PyMC-Marketing and hb (l_max weights), truncated. [→](learnings/engines.md#robyns-theta-is-each-engines-alpha-truncated)
- 2026-12-09 · v0.10 · hb: an adstock alpha can underflow to 0 and its gradient then divides by zero (a crash without a C compiler); clip alpha at 1e-12. [→](learnings/engines.md#hbs-adstock-alpha-can-underflow-to-zero)
- 2026-12-09 · v0.10 · Business C's sampler settings don't converge on business D (PyMC-Marketing R-hat 3.8 across modes; hb ESS 7 on alpha), so neither fit is judged; nothing was retuned. [→](learnings/datasets.md#first-fits-on-business-d-didnt-converge)
- 2026-12-09 · v0.10 · PyMC-Marketing takes controls unscaled: a level-like control (distribution ACV 72–94) acts as a second intercept and lets media trade against the baseline; standardise controls. [→](learnings/engines.md#unscaled-controls-make-a-second-intercept)
- 2026-12-09 · v0.10 · Diagnose split chains with per-chain log-likelihood and parameter means: a chain hundreds of units below is stuck (PyMC-Marketing D chain 0); chains that mix within and differ by a few units are competing modes (hb D's TV/OLV carryover swap). [→](learnings/engines.md#tell-a-stuck-chain-from-a-competing-mode)
- 2026-12-09 · v0.10 · Prior predictive gate (media 90% inside 1–30% of revenue, fixed): business D's old hb prior gives 49–146%, PyMC-Marketing's default 308–1,568%, the ROI-scaled priors 4–19%; the numpy check matches PyMC-Marketing's own prior draws. [→](learnings/engines.md#a-prior-predictive-gate-tells-the-priors-apart)
- 2026-12-09 · v0.10 · The ROI-scaled prior is exact in hb, approximate in PyMC-Marketing (through lam's prior median: 5–15% under); report the implied ROI prior per channel. [→](learnings/engines.md#the-roi-scaled-prior-is-exact-in-hb-approximate-in-pymc-marketing)
- 2026-12-09 · v0.10 · PyMC-Marketing's intercept lengthscale is in weeks on weekly data; its default (90% 1.2–13.7) is finer than the 12.9-week knots, so set `intercept_lengthscale`; don't name dims after its variables. [→](learnings/engines.md#pymc-marketings-time-varying-intercept-the-lengthscale-is-in-weeks)
- 2026-12-09 · v0.10 · Under a time-varying intercept, PyMC-Marketing's `intercept` prior is the prior on `intercept_baseline`; the plan's Normal(0.5, 0.5) per geo needs per-geo max scaling (geo pooling). [→](learnings/engines.md#pymc-marketings-intercept-prior-under-a-time-varying-intercept)
- 2026-12-09 · v0.10 · Every Bayesian export carries `model_info.chains` (per-chain carryover, ROI, log-density, divergences; hb's log-density is its outcome log-likelihood); business D's odd hb chain is the better fit, not stuck. [→](learnings/engines.md#per-chain-summaries-in-every-export)
- 2026-12-09 · v0.10 · A 13-knot (12.9-week) baseline reproduces the yearly cycle (R² 0.99): yearly Fourier terms beside it are nearly collinear; leave the year to them only with knots about a year apart. [→](learnings/engines.md#a-129-week-baseline-already-carries-the-year)
- ~~2026-12-09 · v0.10 · Meridian's national baseline absorbs a control that moves nationally (business D distribution, R² 0.99): R-hat 8 on `mu_t` while media agree; use the control relative to the regions (a hypothesis until per-chain checks).~~ *Superseded 2026-12-09 by* the next line: the saved model shows distribution's coefficient agreeing across chains. [→](learnings/engines.md#meridians-baseline-absorbs-a-control-that-moves-nationally)
- ~~2026-12-09 · v0.10 · High R-hat on Meridian's `mu_t` with media converged can be a level trade-off: chains shift `mu_t` against every `tau_g` while `mu_t` + mean `tau_g` agrees; check the sum per chain before blaming a control.~~ *Superseded 2026-12-09 by* the next line: the shift came from indicator controls, so the check is for intercept-like controls. [→](learnings/engines.md#a-level-trade-off-between-the-national-baseline-and-the-regions)
- 2026-12-09 · v0.10 · High R-hat on Meridian's `mu_t` with media converged and `mu_t` + `tau_g` agreeing per chain is a level trade-off: look first for controls that act as extra intercepts (one-region indicators), then priors. [→](learnings/engines.md#a-level-trade-off-between-the-national-baseline-and-the-regions)
- 2026-12-09 · v0.10 · Never give Meridian a one-region 0/1 indicator control: standardised, with a coefficient per region, it is an extra intercept (business D's R-hat 8.1 on `mu_t`); mask the region-weeks with `exclude_geo_weeks` (a per-geo holdout). [→](learnings/engines.md#indicator-controls-become-per-region-intercepts-after-scaling)
- 2026-12-10 · v0.10 · Masked region-weeks are scored nowhere: Meridian's holdout carries them, so its Test split is anomalies, not a test (business D 11C graded "Not reliable" on R² −2.19); Meridian saved models have no `target_log_prob`. [→](learnings/engines.md#masked-region-weeks-are-not-a-test-set)
- 2026-12-09 · v0.10 · Before blaming seasonality for an over-credited channel, residualise on the model's baseline and see what the channel's variation moves with (business E TV: OLV and streaming at 0.85, promotion ≤ 0.08). [→](learnings/engines.md#check-what-a-channels-own-variation-moves-with-before-blaming-the-season)

## Experiments

- 2026-12-08 · v0.9 · Registry and run history keep one JSON file per record so runs from different machines never conflict in git; revisions stay inside the file. [→](learnings/experiments.md#one-file-per-record)
- 2026-12-08 · v0.9 · Calibrate with `sqrt(se² + tau²)`: the method's se plus the placebo check's structural spread. [→](learnings/experiments.md#a-calibration-is-only-as-precise-as-the-test-design)
- 2026-12-08 · v0.9 · Split a pooled geo lift by spend change with sigmas whose variances sum to the test's: no extra information. [→](learnings/experiments.md#splitting-a-pooled-lift-across-geos)
- 2026-12-08 · v0.9 · Placebo-in-time's Algorithm 1 centres each simulated posterior on the latent error, without sampling noise; both variants are checked against real null tests. [→](learnings/experiments.md#the-papers-algorithm-1-centres-posteriors-on-the-latent-error)
- 2026-12-08 · v0.9 · Match geos greedily, then swap partners, then re-randomise until balanced; with few geos report poor balance rather than hide it. [→](learnings/experiments.md#matching-geos-greedy-then-swaps-then-re-randomisation)
- 2026-12-08 · v0.9 · PyFixest 0.70.1: CRV3 by geo, not `wildboottest()` (a missing extra); its TWFE equals the built-in DiD exactly. [→](learnings/experiments.md#pyfixest-crv3-not-the-wild-bootstrap)
- 2026-12-08 · v0.9 · CausalPy 0.9: the effect is `post_impact` (chain, draw, obs_ind, treated_units); several treated units can share donors. [→](learnings/experiments.md#causalpy-09-where-the-effect-lives)
- 2026-12-08 · v0.9 · Every fit pulls matching registry tests into its own `calibration` list and stamps `calibration_experiments` in model_info; `"experiments": false` turns it off. [→](learnings/experiments.md#calibration-from-the-registry-is-automatic)
- 2026-12-08 · v0.9 · PyMC-Marketing 1.5's ROAS calibration is a period-average Normal (a floor, not a ceiling); use go-dark ROAS, geo rows at sigma·sqrt(k). [→](learnings/experiments.md#pymc-marketings-roas-calibration-is-a-period-average)
- 2026-12-08 · v0.9 · A 2x2 contrast is gamma·Δs_a·Δs_b in hb, so factorial results calibrate hb's synergy; engines without synergy skip them with a note. [→](learnings/experiments.md#a-factorial-test-calibrates-hbs-synergy-directly)
- ~~2026-12-08 · v0.9 · Size a test under the smallest plausible effect; on business C no TV go-dark length reaches 80% (placebo spread ≈ the effect), so the bar stays and the user decides.~~ *Superseded 2026-12-08 by* the next line: the effect was understated by an off-air weeks bug. [→](learnings/experiments.md#size-a-test-under-the-smallest-plausible-effect-and-believe-the-placebo)
- 2026-12-08 · v0.9 · Designs count only a flighted channel's on-air weeks (spend and response); check the effect per unit of spend equals switch-off ROI, by hand. [→](learnings/experiments.md#count-only-on-air-weeks-and-check-the-lift-by-hand)
- 2026-12-08 · v0.9 · Agreement between models isn't evidence when they share a confounder: flagged channels get a bias check beside the disagreement ranking. [→](learnings/experiments.md#agreement-isnt-evidence-under-a-shared-confounder)
- 2026-12-08 · v0.9 · Health is judged on sampling, not on the answer: hb's TV interval covers the truth while hb fails health. [→](learnings/experiments.md#health-is-judged-on-sampling-not-on-the-answer)
- 2026-12-08 · v0.9 · The loop compares three arms (before, data only, calibrated) so the test weeks' data and the calibration aren't confused. [→](learnings/experiments.md#the-loop-demo-has-three-arms-not-two)
- 2026-12-09 · v0.9 · Short go-dark tests on carryover channels capture only part of the effect: measure through a cool-down and size with the adstock. [→](learnings/experiments.md#short-go-dark-tests-capture-only-part-of-the-effect)
- 2026-12-09 · v0.9 · A go-dark test measures the experiment (business C TV: 0.61 in window, 0.80 eventual), not switch-off ROI (1.30); calibrate against each model's prediction of the same experiment. [→](learnings/experiments.md#a-go-dark-test-measures-the-experiment-not-switch-off-roi)
- 2026-12-09 · v0.9 · A model without usable adstock is left out of carryover designs with the reason, never given zero or sustained carryover. [→](learnings/experiments.md#leave-out-a-model-without-adstock-never-assume-its-carryover)
- 2026-12-10 · v0.10 · A readout contradicts a model only when (measured − predicted) draws, measured ~ Normal(estimate, se), exclude 0 at 90%; E's TV go-dark doesn't. [→](learnings/experiments.md#a-contradiction-must-count-the-readouts-own-error)
- 2026-12-09 · v0.9 · The most pessimistic engine doesn't bound the truth when engines share a bias (PyMC-Marketing 1.27–2.22× the true TV lift in every cell); size under the truth too where it's known. [→](learnings/experiments.md#the-most-pessimistic-model-doesnt-bound-the-truth)
- 2026-12-09 · v0.9 · A flag must be able to fire: count the placebo windows the history supports (`windows_available`), not the folds asked for; rerun on every window as a sensitivity. [→](learnings/experiments.md#a-flag-must-count-what-the-history-supports)
- 2026-12-09 · v0.9 · Grid error uses every overlapping placebo window with the likelihood weighted by separate ÷ overlapping; report the separate count, its sensitivity, and flag null-sd differences > 25% (Youssef's decision). [→](learnings/experiments.md#use-every-placebo-window-weighted-to-the-separate-count)
- 2026-12-09 · v0.10 · Validate a readout before it calibrates: its window against the record's, and against the true lift for the exact test where known (business E: social 9×, search 2× the truth; TV matches). A data-only screen flags, it doesn't decide. [→](learnings/experiments.md#validate-a-readout-against-the-exact-test-before-calibrating)
- 2026-12-09 · v0.10 · A go-dark calibrates Meridian only through its converted prior (ROI draws × measured ÷ the fit's own prediction of that experiment, draw by draw; refused if the ratio is positive on < 90% of draws); lift ÷ spend as ROI only when named. [→](learnings/experiments.md#convert-a-go-dark-into-a-meridian-roi-prior-through-the-models-own-prediction)
- 2026-12-10 · v0.10 · A prior can't override strong confounded evidence (business E's TV 8.12 → 8.24 under a prior with median 4.09): the experiment goes in as a likelihood (v0.11); check a fitted prior's quantiles against its own parameters (4.79 was the draws' median). [→](learnings/experiments.md#a-prior-cant-override-strong-confounded-evidence)
- 2026-12-09 · v0.10 · A regional test changes only the regional buy (national buys keep running): take the spend change from the campaigns, and check the implied return before calibrating. [→](learnings/experiments.md#a-regional-test-changes-only-the-regional-buy)
- 2026-12-10 · v0.10.0 · Report a false positive rate's effective windows beside it and say when they're too few to tell 5% from 10% (under 20: a rule of thumb, not a derived limit; the rate is simulated, not a count; business C's 8-week designs: 9). [→](learnings/experiments.md#a-false-positive-rate-needs-enough-windows-behind-it)
- 2026-12-10 · v0.10.0 · Profile before cutting work: the null model's grid was 96% of a design; regrouping its sum per tau made every-window designs fast (75 s → 4.4 s on business D), checked against the old loop kept as a test reference (1e-12). [→](learnings/experiments.md#profile-before-cutting-work-the-null-models-grid)

## Holdout & leakage

- 2026-12-06 · v0.8 · Scale and normalise with training weeks only; hb leaked about 0.4% through its outcome scale. [→](learnings/holdout-leakage.md#the-hb-engine-leaked-through-its-outcome-scale)
- 2026-12-06 · v0.8 · ARIMA and PyMC-Marketing are clean; Robyn and Meridian leak inside the engine. [→](learnings/holdout-leakage.md#audit-of-the-other-engines)
- 2026-12-06 · v0.8 · Label leaky holdouts wherever their figures appear; Robyn reports only its test half; strict xfails watch for a fix. [→](learnings/holdout-leakage.md#labelling-the-leaks-we-cant-fix)
- 2026-12-06 · v0.8 · Check a perturbation test fails with the leak put back, mutating through a statistic. [→](learnings/holdout-leakage.md#a-perturbation-test-must-be-able-to-fail)
- 2026-12-10 · v0.10.0 · hb's totals and ROI cover the analysis period's training weeks only (`export_weeks`); check a window fix by re-exporting with old and new code (C, D, E: identical), and keep an export with no saved model as published (hb_sample, labelled v0.9). [→](learnings/holdout-leakage.md#hbs-exported-window-leaves-the-holdout-out)
- 2026-12-10 · v0.10.0 · Robyn 3.12.1 has no predict function and recomputes Prophet over the whole input, so its holdout stays "not clean" (v0.11). A rebuild from saved parameters matches its fit to 2e-12 once the Hill inflexion is Robyn's max(x)·γ, not the range interpolation (1.1% off). [→](learnings/holdout-leakage.md#robyn-3121-cant-predict-outside-its-window)

## Reproducibility

- 2026-12-06 · v0.8 · PyMC is bit-identical on one core only; exact-match tests use `cores=1`. [→](learnings/reproducibility.md#pymc-hb)
- 2026-12-06 · v0.8 · Local and Colab fits of one seed differ (median 5% of interval width); read coverage totals, not single calls. [→](learnings/reproducibility.md#across-environments-local-against-colab)
- 2026-12-06 · v0.8 · Pin `OMP_NUM_THREADS=1` and `OPENBLAS_NUM_THREADS=1` for studies, and check one seed reruns exactly. [→](learnings/reproducibility.md#pin-threads-next-time)
- 2026-12-06 · v0.8 · Seed every posterior-predictive draw (PyMC-Marketing's holdout was unseeded). [→](learnings/reproducibility.md#pymc-marketing)
- 2026-12-09 · v0.9 · Exporters' predictive draws were still unseeded (PyMC-Marketing's in-sample fit stats moved between re-exports); seed them from the fit's own seed. [→](learnings/reproducibility.md#seed-exporters-predictive-draws-from-the-fits-seed)
- 2026-12-06 · v0.8 · Robyn is deterministic for a seed; Meridian isn't on CPU (`set_random_seed` is a no-op in JAX), so its checks build the model without sampling. [→](learnings/reproducibility.md#meridian)

## Testing

- 2026-12-06 · v0.8 · Fix seeds and pass criteria before any fit; never change them after seeing results without saying so. [→](learnings/testing.md#fix-seeds-and-pass-criteria-before-any-fit)
- 2026-12-06 · v0.8 · One 90% interval misses one time in ten; judge calibration by the coverage study. [→](learnings/testing.md#a-single-90-interval-misses-one-time-in-ten)
- 2026-12-06 · v0.6–v0.8 · Make a new test fail once before trusting it. [→](learnings/testing.md#a-test-must-be-able-to-fail)
- 2026-12-06 · v0.7 · `robyn`, `arima` and `hb` tests run only with `-m`; `meridian` and `pymc` skip without their library. [→](learnings/testing.md#slow-real-fits-are-opt-in)
- 2026-12-06 · v0.7 · Normalise line endings before comparing files (CRLF checkout). [→](learnings/testing.md#compare-text-with-line-endings-normalised)
- 2026-12-06 · v0.2–v0.7 · Put a claim in the docs only after a test or real fit shows it. [→](learnings/testing.md#a-claim-goes-in-the-docs-only-after-a-test-or-a-real-fit-shows-it)
- 2026-12-05 · v0.2 · Compute synthetic mROI from the point curve, or point and draws disagree. [→](learnings/testing.md#synthetic-mroi-comes-from-the-point-curve)
- 2026-12-08 · v0.9 · Compute truth the way exporters compute ROI (switch-off, same weeks and geos), with a test. [→](learnings/testing.md#truth-must-be-computed-the-way-the-exporters-compute-roi)
- 2026-12-08 · v0.9 · Never derive a published interval by hand; take it from tool output (estimated synergy varies per draw). [→](learnings/testing.md#never-derive-a-published-interval-by-hand)
- 2026-12-08 · v0.9 · After a definition change, check each failing test against an independent calculation; keep thresholds. [→](learnings/testing.md#failing-tests-after-a-definition-change)
- 2026-12-08 · v0.9 · One convergence standard for every engine (R-hat 1.01 / 1.05, divergences 0 / 1%, ESS 400 / 100): approved criteria decisions; hb on business C becomes "Not reliable". [→](learnings/testing.md#one-convergence-standard-for-every-engine)
- 2026-12-09 · v0.9 · The period's length comes from the export (`period_weeks`, the weeks its totals cover); never infer it from the dates' weekdays. [→](learnings/testing.md#the-periods-length-comes-from-the-export)
- 2026-12-08 · v0.9 · Fix identification thresholds before applying them, and say what had been seen (spend-level rule: Claude's values, first < 1.5×, replaced before use by 4 levels spanning 2×; record who chose them); show the reading doesn't hinge on them. [→](learnings/testing.md#fix-identification-thresholds-before-applying-them-and-say-what-was-seen)
- 2026-12-08 · v0.9 · A recovery criterion failing under both priors is a model limitation at that noise, unless the criterion is shown flawed. [→](learnings/testing.md#a-recovery-criterion-that-fails-under-both-priors-is-a-model-limitation)
- 2026-12-09 · v0.9 · A commit that brings in a data file a strict xfail waits on removes the marker in that commit (read the reason first), then reruns the default suite and any output hashed from that file. [→](learnings/testing.md#a-strict-xfail-waiting-on-a-data-file-breaks-the-run-when-the-file-lands)
- 2026-12-10 · v0.10 · Judge holdout coverage by the binomial tail (2.5%) for its length; at that tail over-coverage first fails at 36 weeks, so the 26-week floor never binds; kept for v0.10, and v0.11 tests over-coverage on the 50% interval. [→](learnings/testing.md#judge-holdout-coverage-by-how-improbable-the-count-is)
- 2026-12-06 · v0.4 · Changing sample data to fit a rule is a data change; say so. [→](learnings/testing.md#changing-the-sample-data-to-fit-a-rule-is-a-data-change)
- 2026-12-10 · v0.10 · Exact float equality on generated outputs breaks across numpy/pandas versions (CI's last digits differ; finite-difference mROIs by ~1e-12): compare data files by bytes, floats to rel 1e-9. [→](learnings/testing.md#compare-generated-floats-to-1e-9-not-exactly)
- 2026-12-10 · v0.10 · A test that reads a git-ignored file (model binaries, raw workbooks) skips with the reason when it's absent, as in CI and fresh clones; a link check accepts an absent ignored path only inside a folder that is there. [→](learnings/testing.md#tests-that-need-git-ignored-files-skip-where-they-are-absent)
- 2026-12-09 · v0.10 · Judge recovery against realised ROI, never a design value (business E flighted channels 6–56% above design); a group's truth switches members off together. [→](learnings/testing.md#design-roi-isnt-realised-roi-for-flighted-channels)
- 2026-12-09 · v0.10 · The anomaly rule without OSA flags stock-outs; rule fixed, Phase 2 must control for known drivers before flagging. [→](learnings/testing.md#an-anomaly-rule-without-the-known-drivers-flags-them)
- 2026-12-09 · v0.10 · `or True` in an assert twice: `tests/test_no_vacuous_asserts.py` fails on any always-true assert in tests/. [→](learnings/testing.md#an-assert-must-be-able-to-fail-a-guard-scans-for-always-true-ones)

## Dashboard

- 2026-12-06 · v0.5 · Every number comes from the tools' code; the JS planner has a Node parity test to 1e-9. [→](learnings/dashboard.md#one-source-of-numbers)
- 2026-12-06 · v0.5 · Escape every `<` in embedded JSON as `\u003c`; render the template in one pass. [→](learnings/dashboard.md#embedding-json-in-html)
- 2026-12-06 · v0.7 · Round half up the same way in Python and JS. [→](learnings/dashboard.md#round-the-same-way-in-python-and-javascript)
- 2026-12-06 · v0.7–v0.8 · Relabel model and channel names in every new text field. [→](learnings/dashboard.md#relabel-every-new-text-field)
- 2026-12-06 · v0.6.1 · Tight limits make mean and cautious plans coincide; open on "No limit" when they differ. [→](learnings/dashboard.md#tight-limits-make-plans-coincide)
- 2026-12-06 · v0.4–v0.6.1 · With a fixed budget, merge knock-on conflicts into one sentence. [→](learnings/dashboard.md#knock-on-conflicts-are-one-conflict)
- 2026-12-06 · v0.8 · Reload with a fresh query (`?v=2`) when checking a rebuilt page.
- 2026-12-08 · v0.9 · Flag extrapolation by the implied average weekly spend against the training weeks' weekly range, never period totals. [→](learnings/dashboard.md#extrapolation-compares-weekly-spend-with-weekly-spend)
- 2026-12-08 · v0.9 · Model splits compare magnitudes (go-dark effects are negative); opposite signs always count. [→](learnings/dashboard.md#model-splits-compare-magnitudes-and-opposite-signs-always-count) [→](learnings/dashboard.md#the-page-is-cached)
- 2026-12-09 · v0.9 · Restyles name web fonts without downloading them (offline page, strict CSP) and keep every colour variable hex (app.js appends alpha); charts keep Okabe-Ito. [→](learnings/dashboard.md#restyling-no-downloaded-fonts-hex-colours-only)

## Tooling

- 2026-12-05 · v0.1 · MCP SDK 2.x: `MCPServer`, pin `mcp>=2.3,<3`, schemas in `input_schema`. [→](learnings/tooling.md#mcp-sdk-2x)
- 2026-12-05 · v0.1–v0.2 · Commit with the account's noreply email and no Claude attribution; the contributor list updates hours later. [→](learnings/tooling.md#git-identity-and-attribution)
- ~~2026-12-06 · v0.3 · Meridian needs AVX2, so its real fits run on Colab.~~ *Superseded 2026-12-06 by* the next line: the v0.7 and v0.8 test runs weren't on Colab.
- 2026-12-06 · v0.3–v0.8 · Meridian needs AVX2: run its real fits off this laptop (Colab for v0.3, a Linux env with Meridian 2.2.2 for `-m meridian`). [→](learnings/tooling.md#meridian-runs-off-this-laptop)
- 2026-12-05 · v0.2 · Write committed CSVs with `lineterminator="\n"`.
- 2026-12-08 · v0.9 · `.gitattributes` forces LF for csv, json, md, py and txt, so generators never show false changes. [→](learnings/tooling.md#gitattributes-forces-lf) [→](learnings/tooling.md#committed-csvs-use-n)
- 2026-12-05 · v0.2 · `git format-patch` from a shallow clone applies with `git am` on the full repo. [→](learnings/tooling.md#patches-from-a-shallow-clone)
- 2026-12-06 · v0.3 · CI actions moved to Node 24 versions, probably for the Node 20 deprecation (not confirmed). [→](learnings/tooling.md#ci-actions-on-node-24)
- 2026-12-06 · v0.2–v0.5 · Verify GitHub state with `git ls-remote` or the API, and Pages in a real browser; cached pages can be hours stale. [→](learnings/tooling.md#verify-github-state-from-git-not-web-pages)
- 2026-12-06 · v0.8 · `gh` isn't on PATH: call `C:\Program Files\GitHub CLI\gh.exe`. [→](learnings/tooling.md#github-cli-isnt-on-path)
- 2026-12-06 · v0.8 · Windows: main guard for multi-core scripts, no `\n` in heredocs, binary I/O for patches, edit JSON configs as text. [→](learnings/tooling.md#windows)
- 2026-12-08 · v0.9 · Make code edits with the Edit tool, not scripted string replacements: they mangle escapes (`\\n` became a real newline three times). [→](learnings/tooling.md#edit-code-with-the-edit-tool-not-scripted-replacements)
- 2026-12-10 · v0.10 · Check a new file's path is free (`git ls-files`) before writing it: the grader overwrote `evidence.py` and its tests; the full suite caught it, and they were restored from HEAD. [→](learnings/tooling.md#check-a-new-modules-name-is-free-before-writing-it)
- 2026-12-06 · v0.8 · PyMC runs without a C compiler here, slowly; at most two fits at once on 8 GB, one fit per process. [→](learnings/tooling.md#memory-at-most-two-fits-at-once)
- 2026-12-06 · v0.8 · Coverage study: environment, speed (local about 6× faster than Colab's free CPU) and history. [→](learnings/tooling.md#history-of-the-coverage-study)
- 2026-12-07 · v0.8 · GitHub shrinks Mermaid to the column width and wraps labels at 200 px: use `flowchart TB` with `wrappingWidth` 400, and preview in GitHub's own viewer. [→](learnings/tooling.md#mermaid-diagrams-on-github-top-to-bottom-wider-wrapping)
- 2026-12-06 · v0.8 · A new `.claude/settings.json` hook works from the next session; read hook fields from the installed version. [→](learnings/tooling.md#claude-code-hooks-need-a-new-session)
- 2026-12-08 · v0.9 · CausalPy 0.9.0 needs PyMC < 6, so it has its own `.venv-causalpy` and runs in a separate process; PyFixest fits in `.venv-pymc`. [→](learnings/tooling.md#causalpy-needs-its-own-environment)
- 2026-12-08 · v0.9 · JAX needs AVX2, so NumPyro cannot run here: test its fallback locally, time it on Linux. [→](learnings/tooling.md#no-jax-here-so-no-numpyro)
- 2026-12-08 · v0.9 · Rename a package with a shim whose meta-path finder aliases old submodules; reinstall the editable package in every environment. [→](learnings/tooling.md#renaming-a-package-without-breaking-old-imports)
- 2026-12-08 · v0.9 · Warm up before timing a fit (the first PyMC fit took 90 s, the next 25 s), then repeat 3 times and report median and min–max with the machine. [→](learnings/tooling.md#warm-up-before-timing-a-fit)
- 2026-12-08 · v0.9 · NumPyro is probed in a child process and falls back to PyMC with a note; fit commands pin threads before numpy loads. [→](learnings/tooling.md#numpyro-is-optional-and-falls-back)
- 2026-12-08 · v0.9 · NumPyro needs one JAX host device per chain, set before JAX loads, or chains run in series. [→](learnings/tooling.md#numpyro-needs-one-host-device-per-chain)
- 2026-12-09 · v0.9 · Release steps live in `docs/RELEASING.md` (linked from CLAUDE.md); scan for >50 MB files after staging; the user tags. [→](learnings/tooling.md#the-release-checklist-lives-in-docsreleasingmd)
- 2026-12-09 · v0.9 · Never name a client in a committed file, even as an example; the release scan reads names from the git-ignored `.client-names.txt`. [→](learnings/tooling.md#client-names-live-only-in-a-git-ignored-file)
- 2026-12-09 · v0.9.1 · CI installs only `.[dev]` in another folder: dev extras list every test import (numpy), saved models store paths relative to their folder, and a test scans committed data for absolute paths; merge only with CI green on a pull request. [→](learnings/tooling.md#ci-runs-elsewhere-with-only-dev-installed)
- 2026-12-10 · v0.10 · Exports record the registry and other folders relative to the repository (`calibrate.portable_path`); business E's calibrated export had an absolute path. [→](learnings/tooling.md#ci-runs-elsewhere-with-only-dev-installed)
- 2026-12-09 · v0.10 · Windows' case-insensitive files broke business E's generator (`m.pkl` vs `M.pkl`): seed pickles renamed in our copy; reproduce v6 and keep originals with a hash manifest. [→](learnings/tooling.md#a-case-insensitive-file-system-breaks-generators-that-rely-on-case)
- 2026-12-09 · v0.10 · The venv imports the checkout it was installed from: fit commands and fit scripts stop unless `rapid_mmm` comes from the config's or script's checkout; until merged, use `PYTHONPATH=src`. [→](learnings/tooling.md#a-fit-must-run-this-checkouts-code)
- 2026-12-09 · v0.10 · The release scan reads tracked files only: scan untracked ones too (`git grep --untracked`) before staging; a renamed original keeps its received hash in the manifest. [→](learnings/tooling.md#the-release-scan-reads-tracked-files-only-scan-untracked-ones-before-staging)
- 2026-12-09 · v0.10 · Meridian-only code paths need a cloud check (`-m meridian`) before a fit is planned on them: the plan's alpha_m prior was float32 (Python floats) and Meridian 2.2.2 wants float64; build it with Meridian's backend and float type. [→](learnings/tooling.md#meridian-only-code-needs-a-cloud-check-before-a-fit-is-planned-on-it)
- 2026-12-09 · v0.10 · Meridian's dtypes are NumPy types under its JAX backend (no `as_numpy_dtype`): read `getattr(d.dtype, "as_numpy_dtype", d.dtype)`; never assume TensorFlow types. [→](learnings/tooling.md#meridian-only-code-needs-a-cloud-check-before-a-fit-is-planned-on-it)
- 2026-12-09 · v0.10 · Scans of `git ls-files` don't see new data until it's committed (business E's absolute paths passed every pre-commit run): run the suite after the last commit in a dry-run clone, or with `git add -N`. [→](learnings/tooling.md#scans-of-committed-files-dont-see-new-data-until-its-committed)
- 2026-12-09 · v0.10 · A received original that must change (a name, an absolute path) is changed in place, keeps its received hash (`sha256_received`), and the test lists exactly those files; never narrow a scan to pass it. [→](learnings/tooling.md#scans-of-committed-files-dont-see-new-data-until-its-committed)
- 2026-12-10 · v0.10.0 · A `workflow_dispatch` workflow can run only once its file is on the default branch: land the NumPyro timing workflow on `main` alone first, never add a push trigger to register it; pass inputs through `env`; pin the v0.9 timing's versions; commit the run as a new file (`numpyro_timing_gha.json`), never over the old record. [→](learnings/tooling.md#a-hand-started-workflow-must-be-on-the-default-branch-first)

## Data diagnosis

- 2026-12-10 · v0.10 · The data checks live in `rapid_mmm.diagnose`; the scripts wrap them and a test holds their committed outputs unchanged. [→](learnings/diagnosis.md#the-checks-live-in-the-package-the-scripts-wrap-them)
- 2026-12-10 · v0.10 · The mediator rule (adstock 0.5, lags 0-4, R² ≥ 0.3) misses business D's slow awareness stock (0.13): silence on brand health isn't a clean bill. [→](learnings/diagnosis.md#a-short-adstock-mediator-rule-misses-a-slow-brand-stock)
- 2026-12-10 · v0.10 · A readout's pre-trend flag depends on its pre-period rule (business E search: -2.37% on its own rule, -0.01% on holiday weeks). [→](learnings/diagnosis.md#the-readouts-pre-period-rule-decides-the-drift)
- 2026-12-10 · v0.10 · Only a declared driver explains an anomaly, and only a low one; the first version explained business D's spike away. [→](learnings/diagnosis.md#only-a-declared-driver-explains-an-anomaly-and-only-a-low-one)
- 2026-12-10 · v0.10 · hb resolves `csv_path` against the config's folder, PyMC-Marketing and Meridian against the working folder. [→](learnings/diagnosis.md#fit-configs-resolve-csv_path-differently)
- 2026-12-10 · v0.10 · Long mediator memories (0.8/0.95, lags 0-13) failed their guard (clean panel's temperature 0.34; D's awareness 0.17): keep the short one, ask for brand-health columns instead. [→](learnings/diagnosis.md#long-mediator-memories-fit-seasonal-controls-by-chance)
- 2026-12-10 · v0.10 · A readout's pre-period belongs in its registry record (`pre_period`); the generic rule is the fallback and says so. [→](learnings/diagnosis.md#the-readouts-pre-period-belongs-in-its-record)
- 2026-12-10 · v0.10 · design_experiment names anomaly events in its matching pre-period or placebo windows; the overlap is checked on the weeks the design leans on, not the test weeks (they lie ahead). [→](learnings/diagnosis.md#a-design-leans-on-past-weeks-check-them-for-anomalies)
- 2026-12-10 · v0.10 · Data templates are tested through the diagnosis (merge, structure checks, documented columns, thresholds quoted from the constants). [→](learnings/diagnosis.md#data-templates-are-tested-through-the-diagnosis)
- 2026-12-10 · v0.10 · The readiness questionnaire (`readiness.json` next to the config) is the source of truth for what the data can't say; each answer feeds a diagnose_data input, and without it the verdict can't be "ready". [→](learnings/diagnosis.md#the-readiness-questionnaire-feeds-the-diagnosis)
- 2026-12-10 · v0.10 · readiness_questionnaire writes nothing if an answer in the call can't be used; problems from earlier answers don't block new ones; its rerun reads the file it just wrote. [→](learnings/diagnosis.md#the-questionnaire-tool-writes-only-usable-answers)

## Evidence grades

- 2026-12-10 · v0.10 · Grades read no truth file (a test blocks any file named "truth"); only `validate_grades.py` reads it, afterwards. [→](learnings/grades.md#grading-never-reads-the-truth)
- 2026-12-10 · v0.10 · Grade health on the repo's standard (`sampler_checks`), never an export's own `status`: Meridian says PASS at R-hat 1.025. [→](learnings/grades.md#health-comes-from-the-repo-standard)
- 2026-12-10 · v0.10 · A missing input is "not assessed" and listed, never guessed: no exporter writes prior ROI draws, so contraction is not assessed for all seven fits. [→](learnings/grades.md#missing-inputs-are-not-assessed-and-listed)
- 2026-12-10 · v0.10 · On D and E the caps put 48 of 51 healthy units at C or D, so criterion 2 (A/B err less than C/D) failed on 3 units; reported, rules unchanged. [→](learnings/grades.md#the-first-validation-failed-criterion-2)
- 2026-12-10 · v0.10 · A validation criterion needs a minimum count before it is judged (e.g. ≥ 8 A/B results); from the next validation round, not this one (Youssef's decision). [→](learnings/grades.md#a-criterion-needs-a-minimum-count-before-it-is-judged)
- 2026-12-10 · v0.10 · Every export's health status follows the shared convergence standard (`health_rules.apply_standard`); Meridian's review said PASS at R-hat 1.057; lenient exports re-graded in place with a `regraded` note. [→](learnings/grades.md#export-status-follows-the-shared-standard)
- 2026-12-10 · v0.10 · Prior ROI draws go through the exporter's own ROI path (hb: `extract`, PyMC-Marketing: `Incrementality` handed a prior idata, Meridian: `use_posterior=False`) and are checked by feeding the posterior through the same path. [→](learnings/grades.md#prior-roi-draws-take-the-posteriors-path)
- 2026-12-10 · v0.10 · Health `notes` record parts of an export that failed; a status explanation goes in its own field (`status_standard`), or the Meridian test asserting no notes breaks. [→](learnings/grades.md#export-status-follows-the-shared-standard)
- ~~2026-12-10 · v0.10 · Contraction from 200 + 200 draws has a bootstrap SD of 0.06–0.11: levels near a boundary can flip; read them with that in mind.~~ *Superseded 2026-12-10 by* the next line: contraction now needs 1,000 draws and reports borderline grades. [→](learnings/grades.md#contraction-has-sampling-noise)
- 2026-12-10 · v0.10 · Contraction needs 1,000 prior and 1,000 posterior draws (200 moved E's PyMC-Marketing social from −0.04 to +0.14); a grade holding in < 80% of 1,000 bootstrap resamples is "borderline X/Y". [→](learnings/grades.md#contraction-needs-1000-draws)
- 2026-12-10 · v0.10 · Meridian 2.2.2 wraps each prior in a BatchBroadcast (outer and per component) and a calibrated `roi_m` is an IndependentMultivariateDistribution whose lift-tested component is a Gamma: unwrap every layer, read each component, record non-LogNormal families by name (the grader then uses the prior draws). [→](learnings/grades.md#meridian-wraps-its-priors)
- 2026-12-10 · v0.10 · Read a posterior median from the draws: an export's point ROI is a mean (Meridian CRM 8.33 against a median of 3.08), so a median rule written from it misfires. [→](learnings/grades.md#a-posterior-wider-than-its-prior)
- 2026-12-10 · v0.10 · Round 2's pair rule (r ≥ 0.7 after carryover and regions_cannot_separate, or a swap) flags no pair on D or E: no pair has regions_cannot_separate (E's video shares 0.68–0.71 < 0.9) and no graded fit swaps. [→](learnings/grades.md#the-r3-pair-rule-flags-nothing-on-d-or-e)
- 2026-12-10 · v0.10 · Generate a summary from the data file it summarises with one function the tool also uses, and test the committed file against it. [→](learnings/grades.md#a-summary-that-cant-disagree-with-the-data)
- 2026-12-10 · v0.10 · Graded-down intervals run narrow: C/D intervals covered the true direct ROI 71% of the time against 90% nominal, mostly from biases all engines share; judge coverage per channel group. [→](validation.md#evidence-grades-cd-intervals-cover-the-truth-71-of-the-time)
- 2026-12-10 · v0.10 · One action per channel: write every mapped action as "X, or run a test"; merge differing actions into "run a test" and name the reasons nothing maps to. [→](learnings/grades.md#one-action-per-channel)
- 2026-12-10 · v0.10 · A tool that writes files defaults to a git-ignored folder inside the one it was given, writes paths relative to it, and replaces committed outputs only when that folder is passed explicitly; test it on a copy without the truth file. [→](learnings/grades.md#a-tool-that-writes-files)
- 2026-12-10 · v0.10 · A status raised by the shared standard rewrites the summary too (R36), keeping the engine's text as `engine_summary`, even when it is None, so a second pass doesn't nest. [→](learnings/grades.md#export-status-follows-the-shared-standard)

## Datasets

- 2026-12-09 · v0.10 · Business D's truth has three ROIs: direct, switch-off (brand effects within the 156 weeks; compare fits with this) and long-term (plus a 104-week tail). [→](learnings/datasets.md#business-d-has-three-rois)
- 2026-12-09 · v0.10 · Awareness is a mediator: business D's fit configs leave it out of the controls, or media lose their brand effect. [→](learnings/datasets.md#awareness-is-a-mediator-not-a-control)
- 2026-12-09 · v0.10 · Anomalies: truth uses revenue as reported (outage included); a spike is a fixed amount so it cancels in every switch-off. [→](learnings/datasets.md#anomalies-and-the-truth)
- 2026-12-09 · v0.10 · Print a new generator's scale (revenue, media share, noise, ROIs) before writing files: a doubled baseline made revenue 15,000x too big. [→](learnings/datasets.md#check-a-generators-scale-before-writing-files)
- 2026-12-09 · v0.10 · Test truth comes from the generator run with and without the change (noise-free, measured weeks plus cool-down), never ROI × spend; business D lists every planned window. [→](learnings/datasets.md#test-truth-comes-from-the-generator-not-roi-x-spend)
- 2026-12-09 · v0.10 · A property test must compute both sides from the simulator, or a broken generator fails it through the stored JSON, not the property. [→](learnings/datasets.md#a-property-test-must-compute-both-sides)
- 2026-12-09 · v0.10 · A fitting plan takes anomaly weeks from a detection rule fixed before it runs (business D: week + geo fixed effects, robust z > 5), never from the data card; record everything it flags. [→](learnings/datasets.md#anomalies-come-from-a-rule-not-the-data-card)
- 2026-12-09 · v0.10 · A model with a smooth baseline measures media's short-term effect: judge it against `roi_split.direct`, and keep pre-registered criteria as written beside it until the reviewer decides. [→](learnings/datasets.md#judge-a-short-term-model-against-the-direct-part)
- 2026-12-09 · v0.10 · Decide whether a fit is judged from the convergence standard's own checks (R-hat, divergences, ESS), never an engine's verdict label: an older label called R-hat 3.80 "Usable with caution". [→](learnings/testing.md#judge-a-fit-by-the-standards-checks-not-its-label)
- 2026-12-09 · v0.10 · Business D's video switch-off equals TV's and OLV's summed (brand is linear in media); business E's doesn't. [→](learnings/datasets.md#business-ds-video-view-switch-off-adds-because-brand-is-linear-in-media)
