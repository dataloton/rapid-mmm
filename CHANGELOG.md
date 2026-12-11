# Changelog

All notable changes to Rapid MMM. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project
uses [semantic versioning](https://semver.org/) while below 1.0. Entries
before v0.9.0 are short summaries of the
[GitHub Releases](https://github.com/dataloton/rapid-mmm/releases), which
have the details. All data in the repo is synthetic.

> **2026-12-10: former v0.10 renumbered to v0.11.** Released sections
> below are kept as published. In them, "v0.10" means the experiment-loop
> release, now v0.11, and "v0.9.1" items other than the CI fix moved to
> v0.10.0.

## [0.10.0] - 2026-12-11

"Trust the inputs": check the data before fitting, and say how far each
channel's numbers can be trusted. Scope (decided 2026-12-10, Youssef):
- businesses D and E, and their plan fits;
- the knowledge base;
- `diagnose_data`, the readiness questionnaire and the data templates;
- evidence grades.

The experiment loop planned as v0.10 moved to v0.11 (see "Moved to
v0.11").

**Read first:** on business D the three engines disagree on TV, and only
Meridian's third fit (11C) meets P1 and P2. hb and PyMC-Marketing agree
with each other and miss TV low; the TV + OLV total differs too. On
business E every engine over-credits TV (6.1–8.1 against a true direct
1.36), though M1 and M2 are met. Details:
[business D Results](docs/fitting_plans/business_d.md#results),
[business E Results](docs/fitting_plans/business_e.md#results).

### What happened to the items planned for this release

Promised during v0.9.0 for v0.9.1
([docs/experiments.md](docs/experiments.md#planned-for-v010)); v0.9.1
shipped the CI fix only, so they were planned here.

- **Evidence grades on the real exports:** done (`grade_models`, prior
  ROI draws in every exporter, businesses D and E graded; see Added).
- **A "too little spend variation" data check:** done, as
  `diagnose_data`'s `identifiability.spend_levels` (see Added).
- **Knowledge base, MCP side:** in part. `diagnose_data` attaches the
  matching knowledge-base entries to its findings and `grade_models`
  applies their caps; the `advise` tool moved to v0.11.
- **Curves over short windows:** not done; moved to v0.11.

### Added

- **Businesses D and E** (synthetic, with known truth).
  - Business D (`scripts/generate_business_d.py`) has a brand pathway
    through awareness, an outage and a spike. Its `truth.json` gives three
    ROIs per channel (direct, switch-off, long-term).
  - Business E is a synthetic FMCG dataset: 156 weeks, 4 regions and 13
    paid media channels, with planted data issues and four geo
    experiments. `scripts/business_e_generate.py` rebuilds it from its
    seed.
  - Fitting plans, written before the refits:
    [business D](docs/fitting_plans/business_d.md),
    [business E](docs/fitting_plans/business_e.md).
  - Plan fits with hb, PyMC-Marketing and Meridian, each with
    `recovery.json`. Results are reported against direct ROI.
- **Evidence grades, the core (Phase 3, building).** `rapid_mmm.grades`
  holds the approved rules as pure functions:
  - the holdout coverage check (binomial tail);
  - the combined contradiction test;
  - log-scale contraction and prior sensitivity;
  - Shapley mediator shares (exact up to 12 channels, sampled above);
  - the caps, the ROI and curve grades, and the headline per channel.

  It reads no file and never the truth. Not wired to the tools yet. Plan
  and approved thresholds:
  [docs/fitting_plans/phase3_evidence.md](docs/fitting_plans/phase3_evidence.md).

- **Evidence grades on businesses D and E (Phase 3).**
  - `rapid_mmm.grading` builds each component from committed outputs:
    health on the repo's standard, the per-chain block, `diagnose_data`'s
    checks, the knowledge base's caps, the registry readouts with the
    combined contradiction test.
  - `scripts/grade_businesses.py` writes `data/<business>/grades.json`.
    Every component's value is in it, with the cap that set each grade.
  - Grading reads no truth file. `scripts/validate_grades.py` is the only
    step that does.
  - Validation criterion 2 (A/B channels err less than C/D) **fails**: 3
    A/B units, median error 0.49, against 0.40 for C/D. Criteria 1, 3 and
    4 pass. No rule or threshold was changed
    ([results](docs/fitting_plans/phase3_evidence.md#results-2026-12-10)).
  - **Not assessed:**
    - prior contraction, on every model: no exporter writes prior ROI
      draws yet;
    - the predictive check: no export has a holdout.
  - `diagnose_data`'s mediator check reports Shapley shares per control
    (`mediator_shares`). Its identifiability and confounding checks list
    the channels they flag (`flagged`).
  - Knowledge-base entries carry `grade_cap` and `shared_blind_spot`.
- **Prior ROI draws in every exporter, and the contraction component**
  (Phase 3 decision 4).
  - hb, PyMC-Marketing and Meridian write `prior_roi`: ROI draws sampled
    from the fit's priors with no refit, on the exported posterior's draw
    count. Meridian also records each channel's LogNormal `roi_m` prior.
  - Business D's and E's hb and PyMC-Marketing exports were re-exported.
    Every committed file came back unchanged; only `prior_roi` was added.
  - Meridian's four fits are re-exported off this laptop.
  - The grader computes log-scale contraction as approved.
  - D's social stays B. D's display and E's social, search, PMax and CRM
    move to D: PyMC-Marketing's posterior there is its prior.
  - Meridian's three graded fits were re-exported in the cloud with
    `prior_roi`, and their contraction is now graded. The headlines are
    unchanged.
  - Fixed: the Meridian exporter read the ROI prior only from the outer
    BatchBroadcast. It now unwraps every layer and records each channel's
    family (a lift-test-calibrated channel's prior is a Gamma).
- **Evidence grades, round 2** ([plan](docs/fitting_plans/phase3_evidence.md#round-2-decisions-2026-12-10-youssef-fixed-before-anything-is-computed)).
  Decisions fixed before computing.
  - **Validation.** Round 1's criterion 2 ("grades separate") **failed**
    and stays failed: A/B 0.49 on 3 units against C/D 0.40 on 48. Two
    reasons: 3 units can't separate anything, and the criterion measured
    point error, which the grades don't claim. Criterion 2 is now A/B
    interval coverage (≥ 80%, judged from 8 A/B units), and C/D coverage
    is reported against both the true direct ROI (36 of 51, 71%) and the
    true switch-off ROI (23 of 51, 45%); the criterion still reads direct.
  - **Agreement.** An inconclusive verdict is C, not B.
  - **Blind spots.** The collinear-pair blind spot needs a flagged pair.
  - **Stability.** Contraction uses 1,000 prior and posterior draws per
    channel, with borderline labels from a bootstrap.
  - **New KB entry:** `posterior-wider-than-prior` (20 entries).
  - **What would raise each grade,** ranked by spend share: one action
    per channel. A cap with its own action keeps it (e.g. "run flights in
    off-peak weeks, or run a test" for flighting in high-sales weeks).
    Several different ones merge into "run a test", which lifts them all.
    Binding reasons with no mapped action are named beside it.
  - **`grades_summary.md`** per business, from the same function the
    grades tool will use.
- **`grade_models`, an MCP tool for evidence grades**
  ([docs/tools.md](docs/tools.md#grade_models)).
  - It grades a dataset (a folder with a `grading.json`) or a list of
    export folders with their fit configs and the diagnosis config.
  - It writes `grades.json` and `grades_summary.md`, by default into a
    git-ignored `grades_output/` inside the folder given, never over a
    dataset's committed files unless asked.
  - It returns the summary text and the "where to start" list, with
    paths relative to the folder given. It never reads a truth file.
  - `scripts/grade_businesses.py` writes the committed grades through
    the same code, from each business's new `grading.json`. Its output
    is unchanged byte for byte.
  - **R36:** a health status raised by the shared standard now says so in
    its summary; the four re-graded exports' summaries were rewritten in
    place (no refit).
  - The four hb and PyMC-Marketing exports gained the 1,000-draw blocks
    (their own draws are unchanged). Meridian's three graded fits were
    re-exported in the cloud with them; only `prior_roi` changed.
  - **After the Meridian re-export:** business D is unchanged. Business
    E's social, search and PMax go back to D: Meridian's contraction is
    −0.00, −0.02 and −0.01. `posterior-wider-than-prior` fires on
    Meridian's CRM: −0.45, and −0.48 calibrated. No criterion fails, and
    criterion 2 is still not judged (no A/B units).

- **`diagnose_data`: is the data ready for a mix model?** (Phase 2;
  [plan and results](docs/fitting_plans/phase2_diagnosis.md)). An MCP tool
  and the `rapid-mmm-diagnose` command run six groups of checks on a fit
  config's weekly panel:
  - structure: cadence, history tiers, currency, gaps, duplicates, values,
    long dark runs;
  - anomalies, after the known drivers;
  - identifiability per channel;
  - collinearity, in plain words;
  - confounding (demand-following channels, controls that may sit between
    media and sales);
  - registered experiments' readouts.

  Each check gives a status, a plain finding and the knowledge-base
  entries it matches. Above them sit a verdict (ready, ready with caution,
  not ready) and a short summary.
  - `--strict-data` (or `"data_readiness": "strict"`) makes the hb,
    PyMC-Marketing and Meridian fit commands refuse "not ready" data before
    sampling, writing `diagnosis.json`.
  - The checks moved from `scripts/data_checks.py`, the anomaly rule and
    business E's readout checks into `rapid_mmm.diagnose`. The scripts
    wrap them, and a test holds their committed outputs unchanged.
  - New `diagnose` extra (numpy, pandas); `dev` gains pandas.
  - Known miss: business D's undeclared awareness. Longer mediator
    memories were tried and failed their guard (the plan's change (a)).
  - A registry record's `pre_period` sets the readout check's pre-period.
    Business E's records carry theirs (revision 3), so E's search
    pre-trend is caught.
  - `design_experiment` (tool argument `diagnosis_config`) names anomaly
    events that fall in its matching pre-period or placebo windows.
- **Readiness questionnaire** (`readiness.json` next to the config;
  `--readiness`, the `readiness` argument of `diagnose_data`). Ten questions
  are answered in a file, and each answer feeds the diagnosis: brand
  metrics, known drivers, dated events and quirks, media buying,
  experiments, seasonality and competitor data. A new
  `readiness.questionnaire` check reports unanswered and unusable answers.
  The `readiness_questionnaire` MCP tool asks the questions one group at a
  time (or takes every answer at once). It refuses unusable answers
  without writing, writes the file next to the config, and returns the
  rerun diagnosis's verdict and summary.
- **Data requirements and templates**
  ([docs/data_requirements.md](docs/data_requirements.md),
  `templates/data/`): what each weekly file and the experiments file
  need, tested against `diagnose_data`. `registry.records_from_csv` reads
  the experiments template.

- **A modelling knowledge base** (`src/rapid_mmm/knowledge/`, packaged
  with the library; [docs/knowledge.md](docs/knowledge.md)). It holds 19
  entries, none validated (`control-is-a-mediator` added with
  `diagnose_data`).
  - Each entry has a machine-checkable symptom (a pure-Python signal
    naming the tool output it reads, with thresholds), a plain-language
    diagnosis, ranked fixes, the engines, evidence and links to the
    decisions that made its rules.
  - `tests/test_knowledge.py` checks the schema. It also checks that each
    signal fires on the data or run that showed it and stays silent on a
    clean case, and that no entry fires on sample A.
  - `diagnose_data` and `grade_models` read it; an `advise` tool that
    matches any run's outputs to entries moved to v0.11.
- **A per-chain block in every Bayesian export** (`model_info.json`
  `chains`, from hb, PyMC-Marketing and Meridian). It holds carryover and
  switch-off ROI means by channel, log-density mean and sd, and
  divergences, per chain, with no draws. The stuck-chain and carryover-swap
  symptoms read it. `tests/test_chain_summary.py` checks each exporter's
  block on a planted two-mode case and business D's fits.
  - hb's log-density is the outcome's log-likelihood at the exported
    draws, since hb saves none.
  - hb fits record divergences per chain from now on.
  - Meridian's block is tested here on planted data. Business D's first
    Meridian fit gains it when re-exported from its saved model, off this
    laptop.
- **Meridian's converted ROI prior** (`rapid_mmm.converted_prior`;
  `calibration_method: "experiment_prediction"`). A go-dark calibrates
  Meridian through the uncalibrated fit's own prediction of that
  experiment, draw by draw, as a labelled sensitivity. Business E's
  calibrated config uses it for TV only.
- **Meridian masks region-weeks** (`exclude_geo_weeks`, through its
  per-geo holdout), as hb and PyMC-Marketing do. Business D's point 11C
  config masks the four anomaly weeks instead of giving them indicator
  controls.
- **R-hat on identified quantities in Meridian's health**
  (`identified_r_hat`: ROI, and `mu_t` + `tau_g` per region), beside the
  raw parameters. The verdict stays on the raw parameters.
- **Experiment readout checks for business E**
  (`scripts/business_e_test_truth.py`, `scripts/business_e_readout_checks.py`):
  - each readout is compared with the generator's true lift for the
    exact test, and windows and other drivers are checked;
  - OLV, social and search are excluded from calibration with reasons
    (`exclude_from_calibration`, which the registry honours).
- **The full NumPyro timing, on a GitHub runner** (promised for v0.9.1).
  `data/business_c/numpyro_timing_gha.json` is
  [run 48647847791](https://github.com/dataloton/rapid-mmm/actions/runs/48647847791)
  of commit a49d303: an AMD EPYC 9V45 with AVX2, 4 vCPU (2 cores), 15.6
  GB. It ran sample business C with 500 + 500 draws, 4 chains, a warm-up
  and 3 repeats. Measured median sampling time, min–max in brackets;
  **NumPyro's chains may have run sequentially**, so the two columns
  aren't a like-for-like comparison and neither backend is shown to be
  faster:

  | Engine | PyMC | NumPyro |
  |---|---|---|
  | hb | 54.0 s (53.6–54.2) | 39.8 s (38.3–39.9) |
  | PyMC-Marketing | 124.0 s (121.4–124.9) | 225.3 s (222.7–227.2) |

  - How the chains ran isn't settled. PyMC's own log says "4 chains in
    2 jobs": two chains at a time on the runner's 2 cores. For NumPyro,
    both rows carry the resolver's note that JAX was already loaded,
    and the job log has no line saying how its chains ran (no
    chain_method, and no NumPyro warning about running them
    sequentially). The timing child sets one JAX device per chain
    before importing anything else, but the file doesn't record JAX's
    device count. Recording it is proposed for v0.11, not decided.
  - Every fit used the sampler it asked for, and the repeats drew the
    same samples. None of these short fits meets the convergence
    standard (R-hat 1.02–1.06, divergences 5–75): they time the
    samplers and don't judge the models.
  - The partial v0.9 run, `data/business_c/numpyro_timing.json` (a
    2-core Linux machine, NumPyro's chains one after another, no
    PyMC-Marketing on NumPyro), stays as recorded.
  - `.github/workflows/timing.yml` is started by hand only
    (`workflow_dispatch`). It pins the v0.9 run's library versions and
    uploads the JSON and the runner's `lscpu`, even after a failed run.
    `tests/test_timing_workflow.py` checks it, and checks the committed
    run against the pins.
  - The script records AVX2 and, under GitHub Actions, the runner image,
    run link and commit. Its default output moved from
    `data/business_c/numpyro_timing.json` to the git-ignored
    `results/numpyro_timing.json`, so a run with no `--out` can't write
    over a committed timing (a test checks).
  - How to run it and commit the result:
    [docs/RELEASING.md](docs/RELEASING.md#5-the-numpyro-timing-when-the-release-reruns-it).

### Fixed

- **hb's exported window leaves the holdout out** (a code fix,
  `hb_export.export_weeks`). With a holdout inside the analysis period,
  hb's totals, ROI, contributions, curves, `period` and `period_weeks`
  covered every week, held-out ones included; they now cover the
  training weeks only, as every other engine's do. The strict xfail
  `test_period_weeks_is_the_training_weeks_the_totals_cover_with_a_holdout`
  (`-m hb`) is removed and passes (a test change); a fast test checks the
  window without sampling.
  - Business C, D and E's hb fits have no holdout, so their exports are
    unaffected: re-exported from their saved models with the old and the
    new code, every file comes back byte-identical. The committed exports
    aren't rewritten.
  - **`data/hb/hb_sample` stays the v0.9 export:** its totals cover every
    week of its period (2026-01-05 to 2026-06-29), including the 8
    holdout weeks from 2026-05-11. It has no saved model to re-export from
    ([docs/engines.md](docs/engines.md)).
- **`analyze_experiment` with one treated geo** (a code fix,
  `analysis.cannot_run`). PyFixest's CRV3 errors leave out one geo at a
  time, so with a single treated geo it stopped on a raw collinearity
  error, and that error stopped CausalPy too: every one of business E's
  tests (one treated region each) failed. PyFixest is now skipped up
  front with the reason (it needs at least two geos in every group; a
  single-geo readout is planned for v0.11), CausalPy reads the test
  alone, and a method that fails never stops the other. If no method can
  run, the error gives every method's reason. The inference is unchanged.
- **A result from one analysis method no longer calibrates** (a code fix,
  `analysis.single_method_note`, `registry.matching`). Calibration needs
  both methods to agree, but `analyze_experiment` registered a
  `single_method` result (CausalPy alone, or PyFixest alone when CausalPy
  wasn't installed) and every engine calibrated on it; only `disagree`
  was skipped. Such a result is now returned as a readout, not
  registered, with a `calibration` note; calibration skips any
  single-method revision; calibrating on one anyway is a manual decision
  (a record entered by hand). No committed record was affected: none
  has a single-method analysis.
- **Export health status follows the shared convergence standard.**
  - The bug: Meridian's exporter took `status` from Meridian's own review,
    which said PASS at R-hat 1.025, 1.038 and 1.057 (the last one is a
    FAIL on the standard).
  - The fix: `health_rules.apply_standard` raises `status` to the worst
    of the engine's status and the shared checks. The engine's status is
    kept as `engine_status`. The Meridian exporter calls it; hb and
    PyMC-Marketing already used the shared checks.
  - Four saved exports were re-graded in place without refitting
    (`export_common.regrade_status`, recorded in `health.regraded`):
    business D's meridian_plan_11c (now REVIEW) and pymc_fit (an older
    export: REVIEW → FAIL at R-hat 3.8); business E's meridian_fit
    (REVIEW) and meridian_calibrated (FAIL).
  - No verdict changed: `model_health` already applied the standard on
    load.
  - Business C's meridian_before stays lenient: its data is frozen. A
    strict xfail marks it.

- **Masked region-weeks are no longer scored as a test set.** Meridian's
  holdout carries them, so business D's 11C fit was graded "Not reliable"
  on 4 anomaly weeks (R² −2.19). Fit metrics now keep the fitted weeks
  (`meridian_export.regrade_masked`, `results.masked_fit`). Saved exports
  are re-graded without refitting (`regrade_export`), which records it in
  `health.regraded`.
- **Exports record the registry relative to the repository**
  (`calibrate.portable_path`), not by absolute local path.
- **The converted prior's quantiles are the fitted LogNormal's** (median
  4.09 on business E's TV), with the product draws' kept apart. 4.79 had
  been the draws' median.
- **Meridian's per-chain block says when it has no log-density**
  (`log_density_missing`): saved models carry no `target_log_prob`.

### Changed

- **A clear answer needs a false positive rate of at most 5%**
  (`design.MAX_FPR`, was 10%). Assurance stays at 80%.
- **Test designs use every placebo window by default**
  (`fold_strategy="all"`, decided 2026-12-09): `design_experiment`,
  `recommend_next_measurement` and both server tools, as the carryover
  grid already did. `fold_strategy="random"` (6 random windows, v0.9's
  default) stays, to reproduce v0.9's designs; it's no longer faster.
  - Each false positive rate now comes with its **effective windows**
    (the non-overlapping windows it rests on). Below 20 (a rule of
    thumb, not a derived limit) the caveat and summary say the rate rests
    on too few windows to tell 5% from 10%. On business C, 8-week designs
    rest on 9.
  - The server rejects an unknown `fold_strategy` with an error listing
    "all", "random" and "sequential"; before, a typo came back as a quiet
    "not assessed" design.
  - Sample A's figures (its models on business C's geo panel, 8-week
    go-dark, before → after): TV assurance 99.8% → 99.95%, FPR 0.3% →
    0.03%; search 99.4% → 99.75%, 1.5% → 0.4%; social 62.2% → 55.0%, 4.8%
    → 1.9%. Verdicts unchanged (TV and search "clear answer likely",
    social "risky"), and the 5% rule alone changes none.
    `recommend_next_measurement` still ranks TV first; search now ranks
    above social. Details in
    [docs/experiments.md](docs/experiments.md#the-v0100-defaults-5-and-every-placebo-window).
  - **The placebo null model's grid is 20–80 times faster:** the same
    sum, regrouped per tau, equal to v0.9's loop within 1e-12 (the loop is
    kept as the test's reference). With every window,
    `recommend_next_measurement` takes 4.4 s on business D's plan fits
    (75 s before the speedup) and 2.0 s on business C.
  - The test that pinned the old basis
    (`test_go_dark_counts_only_on_air_weeks`, "6 placebo windows") now
    asserts the new one: a test change.
- **hb's creative-scores message** says numeric creative scores come in
  v0.11 (was v0.10), after the renumbering (`hb_export.SCORE_NOTE`; the
  test that reads it changed with it).
- **Meridian reads a go-dark as ROI (lift ÷ spend change) only when
  named** (`calibration_method: "lift_over_spend"`). Otherwise the
  registry skips it with a note pointing to the converted prior.
- **Business E's experiment records are revision 2**:
  - `measured_weeks` is the test plus the readout's 2 extra weeks;
  - three records are excluded from calibration with reasons.
- **Business D's pass criteria: a criteria-target change**, decided by the
  user on 2026-12-09.
  - The decision came after the first (unconverged, unjudged) fits and
    before any business D refit.
  - P1 and P2 keep their thresholds. Their primary target changes from
    each channel's switch-off ROI to its **direct** ROI
    (`truth.json` `roi_split`).
  - Switch-off ROI is reported alongside as the upper reference, not as
    pass or fail.
  - **Reason:** the refits give every engine a smooth baseline, so they
    measure media's short-term effect.
  - Recorded in `data/business_d/fit_plan.json` (`criteria_revisions`,
    with the original wording kept) and in
    `docs/fitting_plans/business_d.md`.

### Known issues

The first three are strict xfails, so the suite fails if one changes.

- **Business D's undeclared awareness isn't flagged** as a mediator by
  `diagnose_data` (R² 0.13 against the 0.3 fixed in advance); declare
  brand metrics in the readiness questionnaire
  (`tests/test_diagnose.py`).
- **Business C's Meridian "before" export still says PASS** where the
  shared standard gives REVIEW: its data is frozen, and `model_health`
  applies the standard on load (`tests/test_health.py`).
- **Meridian's and Robyn's holdouts leak** inside the engines (Meridian's
  KPI scaling, Robyn's Prophet terms and model choice), so their holdout
  fit is labelled "not clean" (`-m meridian`, `-m robyn`).
- **`analyze_experiment` reads a test with one treated geo with CausalPy
  only**, as a readout that doesn't calibrate (see Fixed); a single-geo
  readout is planned for v0.11.

### Moved to v0.11

The v0.10 plan before 2026-12-10: the experiment loop with an in-model
likelihood, brand-to-demand attribution and a new sizing rule.

- **The false positive rate's own uncertainty** instead of the below-20
  rule of thumb (e.g. a bootstrap over placebo windows), and **one "too
  few windows" rule**: the carryover grid's below-6 flag aligned with
  designs' below-20 flag (2026-12-10, Youssef;
  [docs/experiments.md](docs/experiments.md#planned-for-v011)).

- **A readout for a single treated geo** (2026-12-11, Youssef):
  difference in differences with its null from placebo assignments over
  the untreated geos and past windows, reusing `placebo.py`, so a
  one-region test gets a frequentist reading beside CausalPy's
  ([docs/experiments.md](docs/experiments.md#planned-for-v011)).
- **Curves over short windows:** the places that still read a curve as a
  sustained level over a short window (see v0.9.0's known issues).
- **The `advise` tool:** match a run's outputs to knowledge-base entries
  and return their fixes
  ([docs/knowledge.md](docs/knowledge.md#phase-2-the-mcp-side-planned-not-built)).
- **A `differ_in_certainty` test calibrates on the wider interval**
  (2026-12-11, Youssef). It still calibrates in v0.10.0, on PyFixest's
  estimate and se, which the registry takes whenever PyFixest ran; v0.11
  uses the wider of the two methods' intervals for these tests.

- **A clean Robyn holdout** (probed 2026-12-10, moved by Youssef). Robyn
  3.12.1 has no predict function and recomputes its Prophet terms over
  the whole input, so its holdout stays labelled "not clean" and
  `test_no_holdout_leakage` (`-m robyn`) stays a strict xfail. A possible
  fallback (drop the holdout rows before fitting, extend a Prophet fit on
  the training weeks, predict from the exported coefficients and
  transform parameters, accepted only if it reproduces Robyn's fitted
  training values within 1e-6) is recorded, not built:
  [learnings](docs/learnings/holdout-leakage.md#robyn-3121-cant-predict-outside-its-window).

- **Holdout over-coverage on the 50% interval** (decided 2026-12-10,
  Youssef). v0.10 keeps the approved rule: the 90% interval, a 2.5% tail,
  tested from 26 weeks. With that tail it can't fail below 36 weeks
  (0.9^35 = 0.025). Test over-coverage on the 50% interval instead. For
  example, 23 or more of 26 weeks covered has probability 0.00004 if the
  model is calibrated; the 2.5% tail falls at 19 of 26 (0.014).

- Brand attribution to media: crediting each channel with the
  awareness-mediated part of its effect, which business D's truth reports
  as `roi_split.<channel>.brand_in_window`.
- **The converted prior's LogNormal, fitted by quantiles** (decided
  2026-12-10, Youssef): match the product draws' 5th, 50th and 95th
  percentiles instead of their log mean and sd. Add a test that the prior
  given to Meridian reproduces the draws' quantiles within a tolerance. On
  business E's TV the moment fit gives median 4.09 and 90% 1.15–14.6,
  against the draws' 4.79 and 0.98–9.21.
- **Calibration as an in-model likelihood** (R13): the experiment as a
  likelihood on the model's prediction of the test, since a prior can't
  override strong confounded evidence (business E's TV, 8.12 → 8.24).

## [0.9.1] - 2026-12-10

A fix release: CI on `main` failed after the v0.9.0 merge (PR #1). No
model, data values or results changed.

### Fixed

- **CI installs only `.[dev]`, which didn't list numpy**, so collecting
  the tests that import it aborted the run. numpy is now in the dev
  extras.
- **Saved models stored absolute local paths**, so they loaded only on
  the machine that fitted them. hb saves `base_dir` relative to the model
  folder and resolves it on load (an older save falls back to the
  longest tail of its path found under the model folder's parents);
  Robyn's fit blanks `python` in `job.json` and keeps only
  `plot_folder`'s last folder name. Business C's three saved files were
  rewritten the same way, with no refit.

### Added

- `tests/test_portable_paths.py`: loads a saved hb model copied to a
  temp folder, and scans committed data for absolute local paths.
- `docs/RELEASING.md` has the same scan, and requires CI to be green on
  a pull request before merging.

## [0.9.0] - 2026-12-09

"Close the loop": design and analyse experiments, remember them, and feed
them back into every engine. Scope (decided 2026-12-09): v0.9 ships the
tools, business C's "before" arm and the carryover finding (a short
go-dark test measures the experiment, not switch-off ROI; no practical TV
design on business C meets the sizing rule). No test is registered in
v0.9; the rest of the loop is in "Moved to v0.10" below.

### Moved to v0.10

- Business C's data-only and calibrated arms and the three-arm loop demo,
  moved to business D (the configs `data/business_c/configs/*_data_only.json`
  and `*_calibrated.json` stay committed as v0.10 inputs, not run in v0.9).
- Calibration that targets what an experiment measures, per engine: hb and
  PyMC-Marketing with an in-model likelihood on the simulated experiment
  (never PyMC-Marketing's `add_lift_test_measurements` for a go-dark test);
  Robyn left uncalibrated by default, as a scenario (its `"total"` scope
  overstates a go-dark by counting carryover from spend before the window;
  `"immediate"` misses carryover lost after it, so `"immediate"` over the
  dark weeks may appear only as a labelled lower-bound sensitivity); Meridian with a
  converted ROI prior shown only as a labelled sensitivity. Plus the
  acceptance test: a simulated experiment moves each engine towards the
  truth.
- A sizing rule that doesn't rely on one engine being right ("the most
  pessimistic engine" isn't conservative when the engines share a bias).
  An open question; nothing proposed yet.
- Meridian's TV carryover sits below the generator's: `alpha_m` 0.52 (90%
  0.41 to 0.62) against 0.6, so it expects more of a go-dark's effect
  inside a short window than the truth does. Both are geometric and
  normalised (Meridian over 9 weights, the generator over 8). The upper
  end of the interval just covers 0.6. To look at with the calibration
  work.
- Consider defining the ROPE from a business threshold (e.g. breakeven
  ROI) instead of from the engines' estimates. Today `design_experiment`
  sets it to 20% of the median expected lift over the usable engines'
  pooled draws, so adding an engine moves it. Meridian's re-export raised
  business C's TV ROPE by up to 7%, which moved every cell's false
  positive rate and assurance, the truth's included.

### Added

- **Release checklist** (`docs/RELEASING.md`, linked from CLAUDE.md): the
  full suite and the marker suites, CHANGELOG and version, a scan for
  client data and files over 50 MB, docs figures checked against the
  generated outputs. The user tags the release.
- **Carryover in designs.** Exporters write each channel's adstock in the
  engine's own convention (`model_info.json` `carryover`): PyMC-Marketing's
  `adstock_alpha` and hb's `alpha` draws on the curve draws' indices
  (`notes.exported_draw_indices`), with l_max and normalisation from the
  saved model; Meridian's `alpha_m` draws with `max_lag` (max_lag + 1
  weights), decay function and `hill_before_adstock`; Robyn's selected
  model's theta as a point estimate. `design_experiment` runs a spend change
  through each model's adstock and then its curve, draw by draw, and takes
  `cooldown_weeks` to measure after spend resumes; a model without usable
  adstock is left out with the reason, never given zero carryover.
  `design.carryover_grid` and `scripts/business_c_tv_grid.py` size dark
  weeks × cool-down. Plans with a cool-down keep `weeks` (spend changed)
  apart from `measured_weeks`. The server's `design_experiment` tool takes
  `planned_on_air`, `planned_weekly_spend` and `cooldown_weeks`.
- **Test calendar and planned flighting** in `design_experiment`: the
  output's `calendar` says how many test weeks are on air (planned, or
  assumed all) with the channel's flight history, and warns when the window
  includes off-air weeks (planned) or is longer than the median flight (no
  plan). `planned_on_air` (one flag per week) and `planned_weekly_spend`
  (per geo) replace the last-13-on-air-weeks proxy; planned spend outside
  the observed weekly range raises the extrapolation flag. `spend.scaling`
  states how each model's effect was scaled (national curves by the treated
  geos' share of on-air spend, not revenue or population).
- **Bias check in `recommend_next_measurement`**: a go-dark test of a
  channel a model flags for potential confounder bias (Meridian's review)
  says when the disagreement ranking understates it, and gives the power to
  show a true ROI half the models' average.
- **Meridian divergences**: the exporter counts divergent draws from the
  posterior's sample stats, so the shared divergence rule applies to it.
- **Re-exporting a saved Meridian model** (`rapid-mmm-export --model
  model.binpb [--config ...]`) without refitting keeps the original
  export's calibration record, registry stamp and data fingerprint, adds
  the divergence count and (with `--config`) the spend range, and refuses
  a config whose data differs from the fit's.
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
  `data/business_c/numpyro_timing.json` is **partial**: it has hb on PyMC
  and on NumPyro and PyMC-Marketing on PyMC, but not PyMC-Marketing on
  NumPyro. The full rerun is on the v0.9.1 list
  ([docs/experiments.md](docs/experiments.md#planned-for-v091)).
- **Sample business C** (`data/business_c/`): 16 geos × 104 weeks simulated
  from known parameters for the loop demo, with true own-effect and
  switch-off ROI in `truth.json`.
- **ROI definition fields**: every ROI answer carries `roi_definition`; for a
  channel in a synergy, `own_effect` gives its own-curve ROI, labelled.
  `compare_models` reports each model's `synergy` (estimated or supplied) and
  takes `curves_only` for a labelled secondary view without synergy.
- hb exports `switch_off_outcome`, `switch_off_roi` and `switch_off_mroi` in
  `channel_summary.csv`.
- **Extrapolation flags**: exports record each channel's weekly spend range
  over the training weeks (nationally and per geo), and scenarios and plans
  flag a channel whose implied average on-air week falls outside it ("the
  prediction rests on the prior").
- **Identification checks in hb** (thresholds fixed before use; see
  docs/validation.md): per channel, curve shape "not identifiable from this
  data" (too few spend levels) or "weakly identified" (weak posterior
  contraction), reported separately and carried into scenario messages,
  `get_channel_roi` and the health check; regional differences read "none",
  "can't be distinguished" or "regions differ" (with per-geo estimates).
- `recommend_next_measurement` adds scale-up candidates for channels whose
  curve shape isn't identifiable, names wide model splits (opposite signs
  always), and reports a close runner-up.
- PyMC-Marketing `model_spec.geo_pooling`: geo coefficients partially pooled
  around a shared channel effect, shared curve shapes, per-geo scaling from
  the training weeks.
- `.gitattributes` forces LF line endings for data and text files.
- hb exports record the model version (`notes.model_version`); fits from
  before half-saturation are marked superseded, and `design_experiment`
  warns when one feeds a design.

### Changed

- **Placebo windows in the carryover grid**: each cell's error comes from
  every eligible window (overlapping, stride 1), with each window's
  likelihood weighted by separate ÷ overlapping windows, so the null model
  sees the separate windows' worth of evidence. Each cell also reports the
  separate (non-overlapping) count as the honest sample size, a
  separate-windows sensitivity, and two flags: fewer than 6 separate
  windows, and noise estimates differing by more than 25%. This replaces
  6 random windows (`placebo.choose_folds(strategy="all")`,
  `null_posterior(weight=...)`). In v0.9 only the grid uses it:
  `design_experiment` and the server tool keep 6 random windows by default
  (`fold_strategy="all"` opts in). Making it the default is planned for
  v0.9.1, and that release's CHANGELOG will list how sample A's figures
  change. On business C no TV design
  meets the rule either way; the best truth assurance is 9% (23% with six
  random windows).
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
- **PyFixest uses CRV3, not the wild cluster bootstrap** (a change to the
  approved plan). The plan named PyFixest's wild cluster bootstrap for small
  numbers of geos. In PyFixest 0.70.1 `wildboottest()` needs a separate
  package that `pyfixest` doesn't install, and it returns a p-value, not the
  interval calibration needs. CRV3 (the cluster jackknife, t with G − 1
  degrees of freedom) is the standard small-cluster alternative and gives an
  interval. The recovery study's PyFixest coverage will use CRV3, as every
  PyFixest analysis does.
- **One convergence standard for every engine** (approved criteria
  decisions, made after seeing results): R-hat ≤ 1.01 pass, ≤ 1.05 review,
  above fail; divergences none pass, ≤ 1% review, above fail (any divergence
  indicates possible bias; set knowing it makes hb on business C "Not
  reliable"); minimum bulk ESS ≥ 400 pass, ≥ 100 review, below fail. It
  replaces Meridian's 1.2 / 10 R-hat limits in `get_model_health` and the
  PyMC-Marketing exporter, and applies to older exports too. Two committed
  verdicts changed, both on business C: hb (2.3% divergent) and the pooled
  PyMC-Marketing fit (R-hat 1.093), "Usable with caution" → "Not reliable".
  A refit with tune 1,500 replaced the latter: "Usable with caution".
- **hb model change: half-saturation parameterisation.** The logistic curve
  is described by its half-saturation spend (prior centred on the channel's
  median on-air week, from spend alone) and the effect at that spend. The
  geo spread prior stays HalfNormal(0.2): HalfNormal(0.1) failed the checks
  fixed in advance.
- **PyMC-Marketing on business C uses geo pooling** (config change approved
  by the user, made after seeing results), with `tune` 1,500. The unpooled
  fit is kept in docs/experiments.md as a comparison point.

### Fixed

- Meridian's business C "before" export now has `period_weeks` (104) and
  its adstock draws (TV `alpha_m` 0.52, 90% 0.41 to 0.62). It was
  re-exported from the saved model without refitting, and ROIs, curves and
  every draw match the earlier export exactly. It records 20 divergent
  draws out of 4,000 (0.5%). `pytest -m meridian`: 7 passed, 2 skipped,
  1 strict xfail (the KPI-scaling leak). With Meridian's adstock in,
  `recommend_next_measurement` ranks two engines again, so the bias-ranking
  test that waited on this re-export passes and is no longer an xfail.
- NumPyro chains now run in parallel: JAX gets one CPU device per chain
  before it loads (`numpyro.set_host_device_count` in the timing script).
  Earlier timings ran the chains one after another.
- Meridian on business C failed to build (`promo` doesn't vary across geos,
  so `n_knots = n_time` was unidentifiable); 10 knots fixes it.
- The docs' `compare_models` example said Robyn's sample beats the no-media
  forecast (41% lower MAPE); the real output says it doesn't (9.0% vs 8.7%).
- `design_experiment` counted a flighted channel's off-air weeks. Spend
  came from the last 13 calendar weeks (TV: 6,667 a week against 9,367 on
  air) and each model's response was spread over every week of its period
  (104, not TV's 45 on-air weeks), so go-dark effects came out at about
  0.61 of switch-off ROI × spend. Both now use on-air weeks: the effect per
  unit of spend equals the switch-off ROI. The earlier TV sizing is marked
  superseded in docs/experiments.md.
- A model period given as weekly row dates (2024-07-01/2026-06-22) counted
  as 103.1 weeks instead of 104, so design effects were about 0.8% high.
  Every exporter now writes `period_weeks`, the weeks its totals cover
  (recomputed on re-export from the model's own dates). An export without
  it is read as a calendar range, as before, with a logged warning to
  regenerate it; the length is never guessed from the dates' weekdays.
  Sample A's figures are unchanged.
- PyMC-Marketing's in-sample fit statistics came from an unseeded
  posterior-predictive draw, so each export of a fit differed slightly. The
  draw now uses the fit's own seed (recorded in the saved model; older
  saved models take it from `--config`). Business C's pooled fit re-exported
  with seed 1: national MAPE 2.649% → 2.642%, R² 0.9108 → 0.9112; ROI,
  intervals and curves are unchanged.
- Business C's hb before export now records its health as FAIL ("Not
  reliable"): the same 46 divergent draws (2.3%) under the shared 1%
  divergence standard, not a model change.
- Design outputs now state how many placebo windows the error rests on
  (`reliability.placebo_windows`, a caveat in the summary).

### Known issues

- hb on business C is **"Not reliable"**: 2.3% divergent draws (above the
  1% line), R-hat 1.013. TV airs in the same weeks in every geo at 2.0–2.6×
  its mean spend, so **TV's curve shape is not identifiable from this
  data**; the divergences come from that, not from geo pooling (a pooled
  variant had 4.8%). **No fully converged posterior model of TV exists for
  this data.** The TV go-dark test is designed from TV's return at its
  observed spend level, from the engines that pass health.
- ~~**`design_experiment` ignores carryover**.~~ *Superseded 2026-12-09:*
  designs now run the spend change through each engine's exported adstock
  (see Added). On business C no TV go-dark design of 2 to 5 weeks, with a
  cool-down of 0 to 6, reaches the rule (FPR ≤ 5%, assurance ≥ 80%) under
  Meridian, PyMC-Marketing or the truth. The best, 5 dark weeks with no
  cool-down, reaches 63%, 48% and 9%. Meridian joined after its
  re-export; the grid was rerun with it, and its added expected lift
  raises the ROPE by up to 7%, which moves the other columns slightly
  (truth's best 9.4% → 8.6%).
- **A short go-dark test doesn't measure switch-off ROI.** On business C 4
  dark weeks return 0.61 per unit of spend inside the window and 0.80
  eventually, against a switch-off ROI of 1.30: a short dark period only
  partly drains TV's adstock, and the part drained first is the flat top of
  a concave curve. Calibrating against switch-off ROI would pull every
  engine down; calibration must target each model's prediction of the same
  experiment. The approach per engine is decided for v0.10 (see "Moved to
  v0.10"); no test is registered in v0.9.
- Still reading a curve as a sustained level over a short window: factorial
  designs (`interaction_change`, the main effects), `creative_swap` (ROI ×
  spend × weeks), the design's suggestions (effects scaled with length; now
  suppressed when adstock is used), `recommend_next_measurement` (inherits
  the design; its bias check compares switch-off ROI with an in-window
  test), lift-test calibration rows (`registry`: per-week lift at x → x+Δx,
  read by PyMC-Marketing, hb and Meridian as a sustained change) and
  PyMC-Marketing ROAS rows (`calibrate.roas_rows`), and hb's factorial
  synergy likelihood (`lift_per_week`).
- hb's totals with a holdout cover its analysis period, holdout weeks
  included, unlike the other engines (a strict xfail; v0.9.1).
- Three strict xfails watch known issues, all in opt-in markers, so the
  default run shows none: `test_hb_fit` (hb's holdout window, `-m hb`),
  `test_meridian_fit` (the KPI-scaling leak, `-m meridian`) and
  `test_robyn_fit` (Robyn's holdout leak, `-m robyn`). "0 xfailed" in the
  default run doesn't mean they are fixed. ~~A fourth, the bias ranking in
  `test_experiments`, waited on Meridian's re-export.~~ *Superseded
  2026-12-09:* it passes now (see Fixed).
- ~~No TV go-dark design on business C reaches 80% assurance.~~ That
  finding came from the off-air weeks bug (see Fixed); the carryover issue
  above is separate.
- The TV test can't separate Meridian's TV estimate (1.33) from
  PyMC-Marketing's (1.04): at most 50% with business C's 16 geos. It
  answers "does TV pay back?", and would barely narrow either interval.
- The committed hb fit on business C predates half-saturation (v0.8's
  `lam` parameterisation). It was re-exported to add the new labels and is
  marked superseded (`notes.model_version`); `design_experiment` warns if
  it's used. ~~The TV test design waits for the half-saturation refit,
  after the recovery tests pass.~~ *Superseded 2026-12-09:* no TV test is
  registered in v0.9, and the calibrated arms moved to v0.10.
- **Per-geo differences are weakly identified at ~25% noise under either
  prior** (sample B, noise sd 0.25 on the log scale): fitted geo deviations
  don't track the true ones. hb's per-region figures carry a note saying
  regional differences may not be distinguishable.
- **Curve shapes are usually only weakly identified at realistic noise**,
  even with varied spend (sample B).
- The README and docs screenshots still show Meridian's TV ROI as 1.20; they
  need retaking from the deployed dashboard.
- PyMC-Marketing on business C overstates search (7.0 against a true 3.6)
  while hb understates it (1.7): search follows the season, and models that
  fit the season differently credit search differently. Pooling didn't fix
  it: the pooled fit (tune 1,500, "Usable with caution") puts search at 8.98
  and moves social, which isn't confounded, from 3.15 to 5.56 (truth 2.00).
  The first pooled fit (tune 500) didn't converge and is kept out.
- ~~Meridian's business C "before" arm needs a re-export off this machine to
  gain `period_weeks` and adstock draws; until then it's left out of
  carryover designs.~~ *Superseded 2026-12-09:* re-exported (see Fixed).
  (Its data-only and calibrated arms moved to v0.10.)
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
