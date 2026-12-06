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

- **PyMC (hb)**: a fixed seed gives bit-identical draws within one
  process on one core, so the leakage test runs with `cores=1` and
  demands an exact match. With 4 chains in parallel processes it is
  *not* reliably reproducible on this laptop: seed 1000 came out
  identical three times in a row, but seed 1002 differed between two
  runs on the same code on the same day, and every seed rerun from the
  first local coverage run differed from it. The differences are Monte
  Carlo sized (interval ends move by up to 14% of the interval's width;
  R-hat and divergence counts change) and occasionally flip whether an
  interval covers the truth. No code changed: `hb_export.py` and
  `hb_coverage.py` were untouched between the runs.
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

**Environment of the final local run** (`scratch/coverage_local/final/`):
Windows 10, Python 3.12.10, 8 logical CPUs, 8 GB RAM; PyMC 6.4.0,
pytensor 3.3.8, arviz 1.3.0, numpy 2.5.5, scipy 1.18.1. pytensor has no C
compiler (`cxx` empty), so the model runs in pure Python; OpenMP off.
Two OpenBLAS builds are loaded, numpy's 0.3.34 and scipy's 0.3.31.dev,
each defaulting to 8 threads; `OMP_NUM_THREADS`, `OPENBLAS_NUM_THREADS`,
`MKL_NUM_THREADS`, `NUMBA_NUM_THREADS` and `PYTENSOR_FLAGS` were all unset.
Two fits ran in parallel (2 shards x 4 chain processes = 8 processes,
each able to start 2 x 8 BLAS threads, on 8 cores), until one shard ran
out of memory; its last 9 datasets then ran alone.

- **Pin threads next time.** Heavy thread oversubscription with
  multithreaded BLAS is the likely cause of the run-to-run differences
  above (summation order changes the last digits, and the sampler
  amplifies them), though not proven: some runs under the same load
  did reproduce. For future studies set `OMP_NUM_THREADS=1` and
  `OPENBLAS_NUM_THREADS=1` before Python starts, and check that a rerun
  of one seed matches exactly before trusting reruns to.
- **One fit per process.** A shard process grows with every fit (555 MB
  after about 17 fits, 891 MB after 25), and with two shards running
  that ended in a `MemoryError` at the 17th fit of one shard. Starting a
  fresh process per dataset (the script resumes from its JSON-lines
  file) avoids it. Earlier, a third concurrent process caused "LLVM
  ERROR: out of memory" and killed the study.
- **Speed.** About 4 minutes per dataset here (median 220 s with two
  fits side by side, 219 s alone, so running two at once roughly halved
  the wall time at no cost per fit). Colab's free CPU runtime took about 22 minutes per
  dataset (2 cores for 4 chains), so 50 datasets would have taken about
  20 hours there.
- **History of this study.** The first 8 datasets ran with the leaky
  scaling and were set aside. The rerun on the fixed code reached 26 of 50
  and was **moved to Colab for run time, before any coverage figure had
  been computed** (no interval had been compared with the truth); my
  progress report then said 4 of 50, which was a stale count. Colab
  turned out about 6 times slower, so the study came back to this
  laptop. Seeds rerun here no longer matched those 26 (see
  Reproducibility), and with no explanation in the code all 50 were rerun
  from scratch. Colab ran 6 seeds as a cross-environment check.

**Results** (full tables in [validation.md](validation.md#coverage-study)). Over 50 datasets every
parameter's 95% Clopper-Pearson interval for coverage contains the
nominal 90%. Grouped: channel ROI 144 of 150 (96%, 91.5% to 98.5%),
creatives 270 of 303 (89%, 85.0% to 92.4%), attribute effects 142 of 150
(95%, 89.8% to 97.7%), synergy 48 of 50 (96%, 86.3% to 99.5%). So the
creative intervals are about right, the ROI intervals slightly
conservative, and the synergy miss in the recovery test (seed 11) is
within what a 90% interval allows. Fits were healthy: max R-hat 1.009;
13 of 50 fits had divergences, 53 in all, at most 33 in one fit. All of
this is at 2% noise, a best case.

**Colab against local, same 6 seeds (1000–1005).** No seed matched
exactly. Interval ends moved by a median 5% of the interval's width
(90th percentile 10%, max 15%). Each seed covered the same number of
parameters in both places (11, 13, 13, 13, 12, 12 of 13), but two calls
swapped on seed 1005: social_video_6s covered only locally, promo vs
brand only on Colab. Colab's seed 1003 had 42 divergences where the
local fit had none. Lesson: treat a single interval's covered/missed
call as noisy near the boundary; the study's totals are what to read,
and they would not change by more than a dataset or two on a rerun.

## Working on Windows

- Scripts that sample with several cores need an
  `if __name__ == "__main__":` guard: Windows starts worker processes by
  re-importing the script.
- Shell heredocs can mangle `\n` inside Python string literals; write
  such code with a file editor, or build the character with `chr(10)`.
