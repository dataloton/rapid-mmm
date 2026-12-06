# Learnings

What building and checking v0.8 taught us, kept so the next change doesn't
relearn it. Newest first within each section.

## Holdout leakage

**The hb engine leaked, slightly, and a perturbation test found it.** Each
geo's outcome was scaled by its mean over *all* weeks, held-out weeks
included, so held-out revenue reached the fit through a normalising
constant. Changing only the held-out revenue (×1.5 + 25,000) moved the
holdout predictions by about 0.4%. Fix (code): the scale comes from the
training weeks only. `tests/test_hb_fit.py::test_no_holdout_leakage` now
refits with the held-out outcomes changed and requires identical
predictions; with the old line restored it fails (440,933 vs 441,058).

**Audit of the other engines** (same question: does any scaling,
normalisation or statistic use held-out weeks?):

| Engine | Verdict | Where | Test |
| --- | --- | --- | --- |
| ARIMA benchmark | Clean | Order search and fit on training weeks only; held-out controls are inputs by design | Perturbation test, exact match |
| PyMC-Marketing | Clean | The holdout model is fitted on the training rows; PyMC-Marketing takes its scales from the data given to `build_model` (`_compute_scales`, v1.5.0) | Perturbation test, exact match |
| Robyn 3.12.1 | Leaks (inside Robyn) | Prophet's trend/season/holiday terms are fitted to every week's outcome (`prophet_decomp`); the ridge penalty range uses every week's outcome (`lambda_seq` in `robyn_mmm`); model choice uses the validation half of the holdout | Strict xfail: a perturbed refit changes the test-week predictions |
| Meridian 2.2.2 | Leaks (inside Meridian) | `KpiTransformer` mean and stdev over every geo and week; total-KPI prior inputs; the holdout masks only the likelihood | Strict xfail on the built model (no sampling) |

Meridian's leak was confirmed by building the model twice with only
held-out revenue perturbed: `population_scaled_mean` 0.1342 → 0.1481 and
`population_scaled_stdev` 0.0208 → 0.0347.

What we did about the leaks we can't fix:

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

**A perturbation test must be able to fail.** Each new test was checked by
putting a leak back: the PyMC-Marketing test catches a scale leak (230,120
vs 208,467). A cruder mutation (fitting the holdout model on every week)
was stopped by PyMC-Marketing's own date-overlap check before the test
could see it, so mutate the way real leaks happen: through a statistic.

## Reproducibility

- **PyMC (hb)**: a fixed seed gives bit-identical draws within a process.
  Once, a two-core pytest run differed by 0.13% and the difference never
  came back; the leakage test runs on one core so it can demand an exact
  match.
- **PyMC-Marketing**: the exporter's holdout predictions came from an
  unseeded posterior-predictive draw, so two identical fits gave slightly
  different holdout figures. Fixed (code): they use the config's seed.
- **Robyn**: deterministic for a seed: two fits of the same data matched
  exactly.
- **Meridian**: sampling is *not* reproducible on CPU with a fixed seed
  (same data and seed gave holdout predictions up to $75k apart), so its
  leakage check builds the model and compares the KPI scaling instead of
  refitting.

## The hb engine on simulated data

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

## Running the coverage study

- On this laptop (8 GB, no C compiler, so PyMC runs in pure Python) one
  dataset takes about 4 minutes with two fits running side by side, and
  two fits of 4 chains is the most memory allows: a third process caused
  "LLVM ERROR: out of memory" and killed the study.
- The first 8 datasets were run with the leaky scaling and were set
  aside. The rerun on the fixed code reached 26 of 50 datasets when it
  was stopped and **moved to Colab for run time, before any coverage
  figure had been computed** (no interval had been compared with the
  truth). The 26 local results are kept in `scratch/coverage_local/`
  (git-ignored), to compare with Colab's results for the same seeds.
- Same seeds (`COLAB_SEEDS`, 1000 to 1049) and settings on Colab; the
  notebook keeps its results in Google Drive and resumes after a
  disconnect.

## Working on Windows

- Scripts that sample with several cores need an
  `if __name__ == "__main__":` guard: Windows starts worker processes by
  re-importing the script.
- Shell heredocs can mangle `\n` inside Python string literals; write
  such code with a file editor, or build the character with `chr(10)`.
