# Meridian 2.2 and 2.3 on business F (Colab)

**The Meridian 2.2 fit from the [second Colab run](#second-colab-run-2026-12-23) is committed** as
`data/business_f/meridian_fit` and is part of the default sample. The 2.3 fit stays experimental, and
the [first run](#first-colab-run-2026-12-22)'s fits failed the health check and aren't committed.

For 0.12.2. [`meridian_business_f.ipynb`](meridian_business_f.ipynb) fits Google Meridian on
business F twice, with Meridian 2.2.2 and with the latest 2.3. It exports each fit with
rapid-mmm's Meridian exporter (`rapid_mmm.meridian_export`), so Meridian can sit
beside hb and PyMC-Marketing on the default sample. Meridian needs a CPU with AVX2, which
this laptop lacks, so the fits run on Colab. A default run is 2 fits.

- **The 2.2 fit is the one to commit.** It goes to `data/business_f/meridian_fit/`, beside
  `hb_fit` and `pymc_fit`. The package's `meridian` extra now installs 2.3; to reproduce the
  committed export, install `"google-meridian[schema]==2.2.2"`.
- **Everything else** goes to `outputs/` in this folder, which its `.gitignore` covers: the
  2.3 fit, the optional fits, the fit logs and `meridian_weekly.csv`.

| File | What it is |
|---|---|
| `meridian_business_f.ipynb` | The Colab notebook: gets the code, makes one environment per Meridian version, fits, summarises and packs the outputs |
| `meridian_f.json` | The fit config: data, holdout, priors, knots, seeds |
| `fit_meridian_f.py` | One fit: the train-only scaling fix and its checks, then the fit, the export and the notes beside it |
| `.gitignore` | Keeps `outputs/` and transfer zips out of git |

## The fit

- **Data:** `data/business_f/weekly.csv`, with population 1 added for every region (Meridian's
  geo models need one) in `outputs/meridian_weekly.csv`. The derivation note beside each export lets
  the same-data check treat the fit as fitted on `weekly.csv`, as for business C.
- **Holdout:** 2025-10-06 to 2025-12-22, the last 12 of 156 weeks, as in hb's and
  PyMC-Marketing's configs. The export covers all 156 weeks, as theirs do.
- **Baseline knots:** 13, at weeks 0, 12, 24, … 143: spread over the 144 training weeks only,
  so none falls in the holdout. After the last knot Meridian holds the baseline at that knot's
  value, so Meridian's baseline stays flat across the held-out weeks. hb and PyMC-Marketing carry
  their yearly seasonality forward into them. Meridian's own default for a geo model is one knot
  per time period ([`ModelSpec`](https://developers.google.com/meridian/reference/api/meridian/model/spec/ModelSpec)),
  and 1 for a national model.
- **Priors:** adstock Beta(5.42, 4.31) for TV and Beta(1, 8.4) for the other channels, as in
  the other two configs, over 13 weeks (`max_lag` 12: Meridian counts lags from 0). The ROI
  prior is Meridian's default LogNormal(0.2, 0.9).
- **Controls:** price and holiday. **Sampling:** 4 chains, 500 adaptation, 500 burn-in and
  1,000 kept draws, seed 1. Meridian on CPU isn't reproducible for a seed
  ([reproducibility](../../docs/learnings/reproducibility.md#meridian)).
- **Meridian 2.3 is supported** from 0.12.2: one saved fit exported with 2.2.2 and with 2.3.0
  gave the same figures and health checks
  ([how](../../docs/learnings/tooling.md#meridian-23-one-saved-fit-exported-by-both-versions)). Each fit records whether
  the health checks came through (`health_checks_present`). It also compares the exported ROIs
  with Meridian's own `Analyzer.roi()` (`roi_parity`, flagged beyond 1%).

## The train-only KPI scaling fix

Meridian's holdout masks only the likelihood. Its KPI scaling (the mean and standard deviation
of revenue over every region and week) includes the held-out weeks
([holdout leakage](../../docs/learnings/holdout-leakage.md#audit-of-the-other-engines)).
`fit_meridian_f.py` patches Meridian's `KpiTransformer` in its own process: after Meridian
computes the two numbers, they are replaced by the training weeks' values. Before any sampling
it checks that:

1. without the fix, numpy reproduces Meridian's own two numbers, so the patch replaces the
   right ones;
2. with the fix, the model's numbers are the training weeks';
3. with the fix, multiplying only held-out revenue by 1.5 leaves them unchanged (the check
   that is a strict xfail in `tests/test_meridian_fit.py`);
4. the transformer's `forward()` uses the new numbers, and `inverse()` undoes it;
5. the weeks the fix treats as held out are the weeks Meridian's own holdout masks.

A failed check stops that fit before sampling. The results go in `train_only_scaling.json`
beside the export, before the export is made. The exporter reads it: when every check passed
and the model's own scaling is the training weeks' numbers in the file, the export says
"Train-only KPI scaling applied" and that Meridian's total-KPI prior inputs still use every
week (so `holdout_clean` stays false). Otherwise it keeps the "Not a clean holdout" line.

Only the KPI's scaling is fixed. Meridian still scales media and controls over all 156 weeks,
where hb and PyMC-Marketing scale on the training weeks. That uses no held-out revenue. On
business F the leak is small: over all weeks the KPI's standard deviation is 0.77% above the
training weeks', and its mean 0.04% below.

A model must be re-exported with the scaling it was fitted with, for example:
`python examples/meridian_business_f/fit_meridian_f.py --label meridian_fit --export-only data/business_f/meridian_fit/model.binpb`
(add `--leaky` for a leaky fit). The driver refuses a mismatch, because Meridian rebuilds the
transformer from the data when it loads a model. It also refuses a model that isn't the one
`train_only_scaling.json` records (`model_sha256`), including when the file records none. Keep
that file with the model: without it, a re-export is labelled "Not a clean holdout".

## Flags (settings cell, both off)

- `RUN_LEAKY_2_3`: one more Meridian 2.3 fit without the fix (`meridian_2_3_leaky`), to measure
  how much the leak changes holdout R² and WMAPE (the holdout error hb's and PyMC-Marketing's
  fits are judged on). Meridian isn't reproducible for a seed on CPU,
  so a difference within sampling noise means no effect.
- `RUN_KNOTS_26`: one more fit with 26 knots over the training weeks (about one every 6 weeks;
  `meridian_2_2_knots26`, on Meridian 2.2 like the committed fit, so only the knot count differs;
  `KNOTS_26_ON` changes the version), to see whether channel ROIs depend
  on the knot count.

## Yearly seasonality (settings cell)

`SEASONAL_CONTROLS` is 0 by default. A number k adds k yearly Fourier pairs (a sine and a cosine
each, period 52.18 weeks) as Meridian controls, in every fit. **Use 2:** hb and PyMC-Marketing
both have `yearly_seasonality: 2` on business F. The terms are counted from the first week, so
they go on through the held-out weeks, where Meridian's last knot stays flat.

- **Why:** the first run (below) under-predicted all 12 held-out weeks. A linear stand-in for
  Meridian with the same 13 knots misses them by about 7% (WMAPE), all too low; with 2 pairs it
  misses by 1–2%. That isn't a Meridian fit.
- **A best case:** business F is simulated, and its season is made of these same terms (one yearly
  and one half-yearly wave, period 52.18 weeks). A better holdout here doesn't show that 2 pairs
  are enough for real sales. hb and PyMC-Marketing have the same advantage, so comparing the
  engines stays fair.
- **What to watch:** 13 knots already follow the year inside the training weeks (R² 0.99 on the
  first pair, over F's 144), so the knots and the pairs compete there. Look at R-hat and effective
  sample size first. If they get worse, fewer knots is the next thing to try, not more tuning.
- **Not the same as hb's:** Meridian gives each region its own coefficient for a control, where hb
  has one yearly curve for every region.

The pairs go to a temporary copy of the data, so the export still counts as fitted on
`weekly.csv`. `fit_meridian_f.py` takes them as `--seasonal-controls`, the config as
`seasonal_controls`, and `train_only_scaling.json` records the number.

## Sampler settings (settings cell)

`TARGET_ACCEPT` and `TUNE` are `None` by default, which keeps Meridian's target acceptance rate
(0.85) and the config's 500 adaptation draws per chain. They apply to every fit in the run. Raise
them if a fit has divergences. Try 0.95 and 1,000; each makes the fit slower. `fit_meridian_f.py`
takes them as `--target-accept` and `--tune`. `train_only_scaling.json` records the settings used
under `sampling`.

When I first added `TARGET_ACCEPT`, it stopped the fit on Meridian's JAX backend ("Non-hashable
static arguments are not supported"). That is fixed in 0.12.2 and checked on a real fit
(2026-12-25, Meridian 2.2.2, `TARGET_ACCEPT` 0.95, `TUNE` 2,000, `SEASONAL_CONTROLS` 2): no error
and 0 divergences, but R-hat was 1.013, so the fit is still at REVIEW. 0.95 isn't a cure for a
REVIEW fit.

## First Colab run (2026-12-22)

On a CPU runtime with the default settings, each fit took about 8 minutes, export included.
Meridian 2.2.2 and 2.3.0 gave the same numbers to every digit.

- **Health: FAIL**, from Meridian's posterior predictive check (p-value 0.00). Divergences (26,
  0.7% of draws) and effective sample size (319) are at REVIEW, and R-hat (1.008) passes.
- **Holdout:** R² 0.44 and WMAPE 7.5%, against 1.3–1.4% for hb and PyMC-Marketing. Meridian
  under-predicts all 12 held-out weeks, and its baseline is flat across them.

`TARGET_ACCEPT` and `TUNE` are for the divergences. I don't expect them to fix the posterior
predictive check or the holdout. Models from this run have no `model_sha256` on record, so the
driver won't re-export them: the new holdout label needs a new fit.

## Second Colab run (2026-12-23)

`TUNE` 2,000 and `SEASONAL_CONTROLS` 2, nothing else changed. The 2.2 fit took 14 minutes.

- **Health: REVIEW** ("Usable with caution"), only for 12 divergences in 4,000 draws (0.3%). R-hat
  (1.009), bulk effective sample size (1,201) and the posterior predictive check pass.
- **Holdout:** WMAPE 1.2%, with 11 of 12 weeks inside the 90% interval.
- **Search:** Meridian's ROI is 5.30 (4.21–6.42), above hb's and PyMC-Marketing's ranges, so search
  is graded C. The true value is 3.4. I committed the fit as it came
  ([business F](../../docs/datasets/business_f.md#meridian-2026-12-23)).

`data/business_f/configs/meridian.json` is the config this fit ran; `meridian_f.json` here keeps
the notebook's defaults.

## Run time (an estimate from before the first run)

The repository records two Meridian 2.2.2 fits on a Linux machine:
- 12 minutes for business C (16 regions, 104 weeks, 3 channels);
- 40 minutes for business D (18 regions, 156 weeks, 7 channels).

Business F (12 regions, 156 weeks, 4 channels) sits between them. Colab's free CPU has 2 cores
and is probably slower, so allow about 30 to 60 minutes a fit. That makes 1 to 2 hours for the
default 2 fits, plus about 10 minutes of installs. Each flag adds one fit. The free GPU
runtime (`USE_GPU = True`) should be faster. The free tier disconnects an idle tab.

## What you upload

- **Nothing,** to run the code on `main`: set `SOURCE = "github"` in the settings cell.
- **Otherwise `rapid-mmm-meridian-f.zip`,** made from a committed branch:

  ```powershell
  git -C '<worktree>' archive --format=zip -o '<Downloads>\rapid-mmm-meridian-f.zip' HEAD
  ```

  Write it outside the repository.

## What you download

`meridian_business_f_outputs.zip`. Its paths start at the repository's root, so unzip it there.

- **`data/business_f/meridian_fit/`, the 2.2 fit, for committing:**
  - the export (`model_info.json`, `channel_summary.csv`, curves, holdout predictions);
  - `data_derivation_<date>.json`;
  - `train_only_scaling.json`;
  - `model.binpb`, ignored by the root rule for `*.binpb`.

  If the export failed, `export_error.txt` is there instead. Don't commit it, because it holds
  Colab paths. The model is saved either way.
- **`data/business_f/runs/`:** the 2.2 fit's run-history record, for committing.
- **`examples/meridian_business_f/outputs/`, git-ignored:**
  - `meridian_2_3/`;
  - `meridian_2_3_leaky/` and `meridian_2_2_knots26/`, when their flags are on;
  - their `runs/`;
  - `logs/`: each fit's output and each environment's package list;
  - `meridian_colab_summary.json`: versions, timings, health, holdout R² and WMAPE, ROIs, and
    the parity and baseline checks, beside hb's and PyMC-Marketing's.

A new fit doesn't regrade anything. `meridian_fit` is in `models.json` and `grading.json` already;
after replacing it, check it, update `configs/meridian.json`, and grade business F again
(`scripts/grade_businesses.py business_f`).

## Decisions

- **Knots and holdout:** the fits use the same 12 held-out weeks as hb and PyMC-Marketing. All
  13 knots sit in the training weeks, so none falls in the holdout. I rejected knots over all
  156 weeks: then the last knot falls in the holdout, where mostly the prior sets it.
- **The scaling fix is a patch on Meridian's `KpiTransformer`,** checked before sampling. It
  keeps one fit per version, and the exporter only reads its record. I rejected the v0.11 plan's
  second fit on the training weeks only, scored by forecasting forward (phase 1 item 5),
  because it needs Meridian to predict weeks it wasn't fitted on, which hasn't been probed.
- **The 2.2 fit is the committed one,** because the package's `meridian` extra installed below
  2.3 when it was chosen. The leak comparison runs on 2.3.
- **Left open:**
  - Media and controls are still scaled over all 156 weeks.

  When the results come back, these go to `docs/DECISIONS.md` with the fit. The scaling fix's
  route is recorded there already
  ([DECISIONS](../../docs/DECISIONS.md#meridians-holdout-train-only-kpi-scaling-by-a-patch-not-a-forecast-fit-2026-12-22)).
