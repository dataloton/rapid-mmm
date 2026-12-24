# Holdout and leakage

Back to the [index](../LEARNINGS.md).

## The hb engine leaked through its outcome scale

*2026-12-06, v0.8.* **The hb engine leaked, slightly, and a perturbation test found it.** Each
geo's outcome was scaled by its mean over *all* weeks, held-out weeks
included, so held-out revenue reached the fit through a normalising
constant. Changing only the held-out revenue (×1.5 + 25,000) moved the
holdout predictions by about 0.4%. Fix (code): the scale comes from the
training weeks only. `tests/test_hb_fit.py::test_no_holdout_leakage` now
refits with the held-out outcomes changed and requires identical
predictions; with the old line restored it fails (440,933 vs 441,058).

## Audit of the other engines

*2026-12-06, v0.8.* Same question for every engine: does any scaling,
normalisation or statistic use held-out weeks?

| Engine | Verdict | Where | Test |
| --- | --- | --- | --- |
| ARIMA benchmark | Clean | Order search and fit on training weeks only; held-out controls are inputs by design | Perturbation test, exact match |
| PyMC-Marketing | Clean | The holdout model is fitted on the training rows; PyMC-Marketing takes its scales from the data given to `build_model` (`_compute_scales`, v1.5.0) | Perturbation test, exact match |
| Robyn 3.12.1 | Leaks (inside Robyn) | Prophet's trend/season/holiday terms are fitted to every week's outcome (`prophet_decomp`); the ridge penalty range uses every week's outcome (`lambda_seq` in `robyn_mmm`); the search uses the validation half of the holdout; the `error_score` that picks the final model uses the test half ([found 2026-12-23](#robyns-error_score-uses-the-test-weeks)) | Strict xfail: a perturbed refit changes the test-week predictions |
| Meridian 2.2.2 | Leaks (inside Meridian) | `KpiTransformer` mean and stdev over every geo and week; total-KPI prior inputs; the holdout masks only the likelihood | Strict xfail on the built model (no sampling) |

Meridian's leak was confirmed by building the model twice with only
held-out revenue perturbed (no sampling): `kpi_transformer.population_scaled_mean` 0.1342 → 0.1481 and
`population_scaled_stdev` 0.0208 → 0.0347. `pytest -m meridian` on
Meridian 2.2.2: 5 passed, 1 xfailed (this test), as expected.

## Labelling the leaks we can't fix

*2026-12-06, v0.8.*

- Both exports carry `holdout_leak`, and the label appears wherever their
  holdout figures do: `get_model_health`, "what media adds", the
  comparison's fit table and the dashboard. The ARIMAX benchmark is
  clean, so a comparison against it slightly favours Robyn and Meridian;
  that is said where they are compared.
- Robyn reports only its test half (the second half of the configured
  holdout) as the holdout, because its search uses the first half (the
  final pick uses the second: [below](#robyns-error_score-uses-the-test-weeks)),
  and its Goodness of fit check is never PASS. The cut is reproduced from
  Robyn's own arithmetic (R's type-7 quantile, then `floor`), checked
  against Robyn's `nrmse_val` and `nrmse_test` to 1e-9.
- The strict xfails fail loudly if an engine stops leaking, so the labels
  can be dropped then.
- **Future work:** a clean Meridian holdout needs a second fit on the
  training weeks only, scored by forecasting forward (as the PyMC-Marketing
  exporter already does).

## Robyn's error_score uses the test weeks

*2026-12-23, v0.12.2.* The health message said Robyn chose models on the
validation half only. That holds for the search, which minimises
`nrmse_val`. It doesn't hold for the final pick. In the installed 3.12.1,
`errors_scores()` takes `nrmse_test` when `ts_validation` is on, and the
score is used twice: `robyn_clusters()` picks each cluster's best model by
it, and `rapid_mmm_robyn.R` picks between those by it. So none of the
held-out weeks is unseen, even before Prophet and the penalty range.

The message now says so when the score picked the model, and not when the
config named it (`select_model`). The selection itself is unchanged:
picking on training and validation error only is a change of method, so it
gets its own pull request. To check another version, print
`Robyn:::errors_scores` in R.

## A file beside an export is checked against the model

*2026-12-22, v0.12.2.* A Meridian fit with train-only KPI scaling writes
`train_only_scaling.json` beside its export, and the exporter reads it to
say so (`kpi_scaling_train_only`). The holdout still isn't called clean,
because Meridian's total-KPI prior inputs use every week. Reading the file
alone isn't enough:

- **The folder can hold another fit's file.** A plain `rapid-mmm-fit` into
  a folder with a fixed fit's file would have read as fixed. The exporter
  compares the model's own KPI mean and standard deviation with the
  training weeks' in the file, and says in the health notes why a file
  that is there wasn't accepted.
- **That comparison proves nothing on a re-export.** The business F driver
  patches the scaling before it loads the saved model, so a leaky fit's
  model would match too (found by review, not by a test). The file now
  records the model's sha256, and the driver refuses any other model.
- **The file has to exist when the exporter runs.** The driver wrote it
  after the export; it now writes it before, and completes it at the end.

## A perturbation test must be able to fail

*2026-12-06, v0.8.* Each new test was checked by
putting a leak back: the PyMC-Marketing test catches a scale leak (230,120
vs 208,467). A cruder mutation (fitting the holdout model on every week)
was stopped by PyMC-Marketing's own date-overlap check before the test
could see it, so mutate the way real leaks happen: through a statistic.

## hb's exported window leaves the holdout out

*2026-12-10, v0.10.0.* With a holdout inside the analysis period, hb's
totals, ROI, contributions and curves summed over the whole period,
held-out weeks included, while every other engine's export covers its
training weeks. `hb_export.export_weeks` is now the period's training
weeks, and `period` and `period_weeks` follow it (a code fix; the strict
xfail in `test_hb_fit.py` came off and passes).

- **Check a window fix against the old code, not the committed files.**
  The committed hb exports were made by different code versions (business
  C's by v0.8's parameterisation), so a byte comparison with them mixes
  this fix with unrelated changes. Each saved model (business C
  hb_before; D hb_before, hb_fit, hb_plan; E hb_fit) was re-exported with
  HEAD's `hb_export.py` and with the fix: every file came back identical,
  since none of these fits has a holdout. The committed exports weren't
  touched.
- **An export with no saved model stays as published.**
  `data/hb/hb_sample` (holdout 2026-05-11 to 2026-06-29 inside its period)
  can't be re-exported, so it stays the v0.9 export, labelled in
  `docs/engines.md` and the CHANGELOG.

## Every export covers the whole period, holdout included

*2026-12-19, v0.12. Supersedes the section above.* The 2026-12-10 fix
rested on "every other engine's export covers its training weeks". That
held for none that exports a holdout fit: PyMC-Marketing exports a fit on
every week (documented, to match Meridian's period). On business F, hb's
export covered 144 weeks and PyMC-Marketing's 156, and the README's
"\$50k from TV to search" came back "not comparable".

`export_common.export_weeks` is now the one rule: the whole analysis
period. hb's `export_weeks` calls it; its held-out weeks are out-of-sample
for hb, which `docs/engines.md` says. What the earlier fix protected stays:
every sum in `hb_export.extract` (outcome, contributions, curves, spend)
uses the one mask, and `test_hb_fit.py` now also checks each channel's
exported spend against the data over the exported weeks.

Business F's hb fit was re-exported from its saved model (no refit): its
ROIs moved by under 1%, every grade and the predictive check stayed the
same, and the scenario became comparable (both models gain).

## Robyn 3.12.1 can't predict outside its window

*2026-12-10, v0.10.0; moved to v0.11.* Probe of the installed package
(about 30 minutes, the agreed limit):

- **No predict function.** The exports are `robyn_response` (media
  response curves only), `robyn_refresh` (refits on new data: a new
  model), `robyn_recreate`, `model_decomp` and the transforms. Nothing
  scores weeks outside the fit window.
- **Prophet's terms aren't saved.** The model JSON
  (`RobynModel-*.json`) holds the coefficients (about 15 significant
  digits) and hyperparameters (about 11), not the trend and season
  values. `robyn_recreate` recomputes them with Prophet over the whole
  `dt_input`, holdout weeks included: the leak already documented
  [above](#audit-of-the-other-engines). Reusing those terms for holdout
  weeks would still leak.
- **A rebuild from the saved parameters is feasible.** On business C's
  `robyn_before`, `robyn_recreate` reproduces the saved fit to 2e-13
  relative. Intercept + coefficients × (Prophet terms, `promo`, and each
  channel's geometric adstock then Hill saturation) first came out
  **1.1% off**. The cause: the Hill inflexion. Robyn 3.12.1's
  `saturation_hill` uses `max(x) · gamma` over the window's adstocked
  series, not the range interpolation
  `(1 - gamma) · min + gamma · max` (gammaTrans) the first rebuild used.
  With
  `max(x) · gamma` the rebuild matches the saved fit to **2e-12
  relative**, well inside 1e-6. (The 1.1% check and its fix both ran
  inside the probe's time limit.)
- **Proposed fallback for v0.11, not built.** Drop the holdout rows
  before fitting Robyn; fit Prophet on the training weeks only, with
  Robyn's settings, and extend it over the holdout weeks; predict those
  weeks from the exported coefficients and the adstock and saturation
  parameters (inflexion fixed from the training window). Accept it only
  if, on the training weeks, it reproduces Robyn's fitted values within
  1e-6, which needs the refitted Prophet terms to match Robyn's own.
  Until then the holdout stays labelled "not clean" and
  `test_no_holdout_leakage` (`-m robyn`) stays a strict xfail.
