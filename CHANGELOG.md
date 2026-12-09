# Changelog

All notable changes to Rapid MMM. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project
uses [semantic versioning](https://semver.org/) while below 1.0. Entries
before v0.9.0 are short summaries of the
[GitHub Releases](https://github.com/dataloton/rapid-mmm/releases), which
have the details. All data in the repo is synthetic.

## [0.9.0] - Unreleased

"Close the loop": design and analyse experiments, remember them, and feed
them back into every engine.

### Added

- **Experiment design**: `design_experiment` (go-dark, scale-up, creative
  swap and 2×2 factorial) with pre-period geo matching, balance checks,
  re-randomisation and a placebo-in-time reliability check (assurance and
  false-positive rate), plus suggestions when a design is weak.
- **Experiment analysis**: `analyze_experiment` with PyFixest (difference in
  differences, CRV3 by geo) and CausalPy (synthetic control), and a verdict on
  whether the two methods agree.
- **`recommend_next_measurement`**: which test would most reduce the models'
  disagreement, per unit of cost.
- **Experiment registry and run history**: one JSON file per record, so runs
  from different machines never conflict in git.
- **Calibration from the registry**: every engine's fit pulls matching
  registered tests into its calibration (PyMC-Marketing through ROAS
  calibration; factorial results calibrate hb's synergy).
- **Speed**: an optional NumPyro sampler for hb and PyMC-Marketing that falls
  back to PyMC with a note, thread pinning, and `scripts/numpyro_timing.py`
  (warm-up, three repeats, median and min–max, machine details).
- **Sample business C** (`data/business_c/`): 16 geos × 104 weeks simulated
  from known parameters for the loop demo, with true own-effect and
  switch-off ROI in `truth.json`.
- **ROI definition fields**: every ROI answer carries `roi_definition`; for a
  channel in a synergy, `own_effect` gives its own-curve ROI, labelled.
  `compare_models` reports each model's `synergy` (estimated or supplied) and
  takes `curves_only` for a labelled secondary view without synergy.
- hb exports `switch_off_outcome`, `switch_off_roi` and `switch_off_mroi` in
  `channel_summary.csv`.

### Changed

- **The package is `rapid_mmm`** and the server command `rapid-mmm-server`;
  the old names still work through a shim.
- **ROI is switch-off ROI everywhere** (intended definition change, not a
  data change). ROI and mROI, `compare_models`, the MTA cross-check, the
  dashboard and budget decisions all use the outcome lost if the channel were
  switched off for the whole period, synergy included. Engines without a
  synergy term already reported this; hb reported its own effect, which isn't
  comparable. Contributions and revenue splits still use own effects plus a
  separate synergy line, so shares add up to 100%. Published numbers that
  moved, all from the sample models:
  - Meridian sample (supplied TV × search synergy of 30,000): TV ROI 1.20
    (0.77 to 1.83) → 1.35 (0.92 to 1.98), mROI 0.64 → 0.72, P(ROI > 1) 0.725
    → 0.905; search ROI 3.5 (2.88 to 4.13) → 3.8 (3.18 to 4.43).
  - `compare_models` on sample A: the search overlap is 75% (was 91%), and
    the summary quotes Meridian's TV as 1.35 (0.92 to 1.98). A new warning
    says Meridian's synergy is supplied. Verdicts are unchanged.
  - MTA cross-check: search ratios are 1.4–2.1× (were 1.5–2.1×); Meridian's
    Markov search ratio is 1.43, now read as "similar" (was 1.55, "MTA
    credits more"). The 1.5 / 0.67 thresholds are unchanged.
  - hb sample B, TV in the north geo: switch-off ROI 1.06 against own-effect
    ROI 1.15, because its estimated synergy is negative.
- **`compare_models` uses each model as loaded**, synergy included, for both
  ROI rows and the optimiser. Since v0.4 it compared channel curves only;
  that compared hb's own effect with other engines' switch-off ROI.
- **Run history** records the ROI definition and marks a change
  ("definition changed: own-effect → switch-off") instead of flagging drift.
- Business C fit configs: hb `tune` 1,000 and `target_accept` 0.95,
  PyMC-Marketing `target_accept` 0.95, Meridian `knots` 10 (config fixes).

### Fixed

- NumPyro chains now run in parallel: JAX gets one CPU device per chain
  before it loads (`numpyro.set_host_device_count` in the timing script).
  Earlier timings ran the chains one after another.
- Meridian on business C failed to build (`promo` doesn't vary across geos,
  so `n_knots = n_time` was unidentifiable); 10 knots fixes it.
- The docs' `compare_models` example said Robyn's sample beats the no-media
  forecast (41% lower MAPE); the real output says it doesn't (9.0% vs 8.7%).

### Known issues

- hb on business C doesn't converge cleanly: R-hat 1.013 and 2.3% divergent
  draws with the new settings. The divergences concentrate where TV's
  saturation (`lam`) and its geo spread (`geo_sd`) are both high, not at
  small spread. TV airs in the same weeks in every geo, at 2.0–2.6× its mean
  spend when on, so its curve shape is weakly identified (`lam` and `beta`
  correlate at −0.5). A model change is being assessed; hb's draws won't be
  used for the TV test design until it's fixed and the recovery tests are
  rerun, with a zero-spread case.
- The README and docs screenshots still show Meridian's TV ROI as 1.20; they
  need retaking from the deployed dashboard.
- PyMC-Marketing on business C is biased (search ROI 7.0 against a true 3.6),
  and still above the convergence thresholds (R-hat 1.014, 1.8% divergent).
- Meridian's business C arms (before, data only, calibrated) run off this
  machine and are pending.
- CausalPy's intervals looked too narrow on one simulated test; the recovery
  study will measure it.

## [0.8.0] - 2026-12-06

### Added

- The hb engine: Rapid MMM's own hierarchical Bayesian model in PyMC, with
  geo-level curves, estimated synergies, creative effectiveness and health
  checks; a `geo` argument on the tools, `get_creative_effectiveness`, and a
  dataset switcher in the dashboard.
- Data fingerprints on every export; comparisons refuse models fitted on
  different data.
- Sample business B, simulated from known parameters.
- A 50-dataset coverage study: every parameter's 90% coverage is consistent
  with nominal.

### Fixed

- hb leaked about 0.4% of the holdout through its outcome scaling.
- PyMC-Marketing holdout predictions are now seeded.

### Known issues

- Robyn 3.12.1 and Meridian 2.2.2 leak the holdout inside the engine; their
  figures are labelled "not a clean holdout".

## [0.7.0] - 2026-12-06

### Added

- A no-media ARIMA benchmark (`rapid-mmm-benchmark-arima`) and "what media
  adds" in model health and the comparison.
- An MTA cross-check (`rapid-mmm-import-mta`, `get_mta_crosscheck`), never
  part of the verdicts.
- `holdout_predictions.csv` from every exporter; an Other evidence tab.

### Fixed

- v0.6.1: the optimiser tab's "No limit" option; knock-on budget conflicts
  merged into one sentence; Robyn's spread read as a range.

## [0.6.0] - 2026-12-06

### Added

- Robyn as a third engine, through `Rscript`; its draws are model-selection
  spread, reported as a range.
- A risk-aware optimiser (`objective: "p10"`, `min_prob_gain`).
- Smooth monotone (PCHIP) response curves, with non-concave curves flagged.
- Pairwise verdicts and an outlier in `compare_models`.

## [0.5.0] - 2026-12-06

### Added

- A static dashboard (`rapid-mmm-dashboard`) on GitHub Pages, with the
  scenario maths ported to JavaScript and a Node parity test.

## [0.4.0] - 2026-12-06

### Added

- A PyMC-Marketing exporter, several models at once (`list_models`) and
  `compare_models`.

### Changed

- Sample data moved to `data/meridian_sample/` and `data/pymc_sample/`.
- `get_model_health` returns `status` and `status_summary`.

## [0.3.0] - 2026-12-06

### Added

- `get_model_health`, holdouts and lift-test calibration for Meridian,
  verified against Meridian's own `Analyzer`.

## [0.2.0] - 2026-12-06

### Added

- Credible intervals, channel synergies, `optimize_budget`, and Meridian fit
  and export commands.

[0.9.0]: https://github.com/dataloton/rapid-mmm/compare/v0.8.0...release-v0.9
[0.8.0]: https://github.com/dataloton/rapid-mmm/releases/tag/v0.8.0
[0.7.0]: https://github.com/dataloton/rapid-mmm/releases/tag/v0.7.0
[0.6.0]: https://github.com/dataloton/rapid-mmm/releases/tag/v0.6.0
[0.5.0]: https://github.com/dataloton/rapid-mmm/releases/tag/v0.5.0
[0.4.0]: https://github.com/dataloton/rapid-mmm/releases/tag/v0.4.0
[0.3.0]: https://github.com/dataloton/rapid-mmm/releases/tag/v0.3.0
[0.2.0]: https://github.com/dataloton/rapid-mmm/releases/tag/v0.2.0
