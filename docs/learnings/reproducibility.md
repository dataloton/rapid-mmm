# Reproducibility

Back to the [index](../LEARNINGS.md).

## PyMC (hb)

*2026-12-06, v0.8.* A fixed seed gives bit-identical draws within one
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

The first sign was earlier: one `pytest` run of the leakage test with 2
parallel cores differed by 0.13% from its repeats, which were
bit-identical. That is why the test was switched to `cores=1`.

## Across environments (local against Colab)

*2026-12-06, v0.8.* Colab ran coverage-study seeds 1000–1005 on the same
code. No seed matched exactly. Interval ends moved by a median 5% of the
interval's width (90th percentile 10%, max 15%). Each seed covered the
same number of parameters in both places (11, 13, 13, 13, 12, 12 of 13),
but two calls swapped on seed 1005: social_video_6s covered only locally,
promo vs brand only on Colab. Colab's seed 1003 had 42 divergences where
the local fit had none. Lesson: treat a single interval's covered/missed
call as noisy near the boundary; the study's totals are what to read,
and they would not change by more than a dataset or two on a rerun.

## Pin threads next time

*2026-12-06, v0.8.* Heavy thread oversubscription with multithreaded
BLAS is the likely cause of the run-to-run differences above (summation
order changes the last digits, and the sampler amplifies them), though
not proven: some runs under the same load did reproduce. For future
studies set `OMP_NUM_THREADS=1` and `OPENBLAS_NUM_THREADS=1` before
Python starts, and check that a rerun of one seed matches exactly before
trusting reruns to. The environment of the run that showed this is in
[tooling.md](tooling.md#environment-of-the-final-coverage-run).

## PyMC-Marketing

*2026-12-06, v0.8.* The exporter's holdout predictions came from an
unseeded posterior-predictive draw, so two identical fits gave slightly
different holdout figures. Fixed (code): they use the config's seed.

## Robyn

*2026-12-06, v0.8.* Deterministic for a seed: two fits of the same data
matched exactly.

## Meridian

*2026-12-06, v0.8.* Sampling is *not* reproducible on CPU with a fixed
seed (same data and seed gave holdout predictions up to $75k apart
between identical refits; Meridian 2.2.2, TensorFlow 2.21, Python 3.12
on Linux), so refit-and-compare tests don't work for Meridian: its
leakage check builds the model and compares the KPI scaling instead of
refitting. `backend.set_random_seed` is a no-op in the JAX backend;
Meridian's randomness goes through the PRNG keys passed to the sampler.
Tiny CPU fits are fine for tests.

## Seed exporters' predictive draws from the fit's seed

*2026-12-09, v0.9.* PyMC-Marketing's in-sample fit statistics came from an
unseeded posterior-predictive draw, so re-exporting the same fit moved
MAPE and R² in the fourth digit (found by diffing a re-export). The holdout
fix (v0.8) had seeded only the holdout draw. Every predictive draw in an
exporter now uses the fit's own seed: recorded in the saved model, or read
from the fit config (`--config`) for older saved models; never a new
arbitrary number. When neither is available the draw stays unseeded and
the export notes it.
