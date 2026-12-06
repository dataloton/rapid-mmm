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
| Robyn 3.12.1 | Leaks (inside Robyn) | Prophet's trend/season/holiday terms are fitted to every week's outcome (`prophet_decomp`); the ridge penalty range uses every week's outcome (`lambda_seq` in `robyn_mmm`); model choice uses the validation half of the holdout | Strict xfail: a perturbed refit changes the test-week predictions |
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
  holdout) as the holdout, because it chooses models on the first half,
  and its Goodness of fit check is never PASS. The cut is reproduced from
  Robyn's own arithmetic (R's type-7 quantile, then `floor`), checked
  against Robyn's `nrmse_val` and `nrmse_test` to 1e-9.
- The strict xfails fail loudly if an engine stops leaking, so the labels
  can be dropped then.
- **Future work:** a clean Meridian holdout needs a second fit on the
  training weeks only, scored by forecasting forward (as the PyMC-Marketing
  exporter already does).

## A perturbation test must be able to fail

*2026-12-06, v0.8.* Each new test was checked by
putting a leak back: the PyMC-Marketing test catches a scale leak (230,120
vs 208,467). A cruder mutation (fitting the holdout model on every week)
was stopped by PyMC-Marketing's own date-overlap check before the test
could see it, so mutate the way real leaks happen: through a statistic.
