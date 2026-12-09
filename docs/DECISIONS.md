# Decisions

One entry per decision, from the review notes (R1 onward, kept outside the
repo) and the fitting plans. Each gives the date, the decision, the reason,
the alternatives rejected and where it's implemented. "Youssef" is the
maintainer; "the reviewer" is the review in the notes. Lessons learned live
in [LEARNINGS.md](LEARNINGS.md); this file records choices. Before a
release, decisions in the review notes are moved here
([RELEASING.md](RELEASING.md)).

Entries don't get deleted. A reversed decision is struck through with
*Superseded YYYY-MM-DD by* and a link to the entry that replaces it.

## Repository hygiene

### R1: Client files never live in the repo folder
- **Date:** 2026-12-08
- **Decision:** client deliverables found in the repo folder (untracked) were moved out, and only explicit paths are staged.
- **Reason:** one `git add -A` would have published client work; an ignore rule would make a client deliverable look as if it belonged here.
- **Rejected:** a `.gitignore` rule for them.
- **Where:** the release checklist's client scan ([RELEASING.md](RELEASING.md)).

### R2: Commit exports, ignore saved fits
- **Date:** 2026-12-09
- **Decision:** every fit's exports, the small `hb_model/` and Robyn's model files that tests and re-exports read are committed; large saved fits (`*/pymc_model.nc`, transfer zips, Robyn logs, `*.binpb`) are ignored.
- **Reason:** a 271 MB PyMC-Marketing save is over GitHub's limit and would stay in history; the dashboard, the design tools and the tests read only the exports.
- **Rejected:** committing everything; ignoring the exports too.
- **Where:** `.gitignore`; the >50 MB scan in [RELEASING.md](RELEASING.md).

### R3: New files land with the code that uses them
- **Date:** 2026-12-09
- **Decision:** untracked files that changed code imports or links go in the same commit, staged by explicit path; `.gitattributes` forces LF without a separate renormalisation commit.
- **Reason:** no commit should point at a missing file; the index already held LF only.
- **Rejected:** a separate line-ending commit (it would have been empty).
- **Where:** `.gitattributes`; commit practice.

### R10: Resolve the large-file rules before any push
- **Date:** 2026-12-09
- **Decision:** the push the Meridian cloud run needs waits until R2 and R3 are in place.
- **Reason:** the push would otherwise carry the 271 MB save.
- **Rejected:** pushing first and cleaning up later.
- **Where:** `.gitignore` (R2).

### R11: The dataset worktree follows main, not a restart
- **Date:** 2026-12-09
- **Decision:** the business D worktree is brought up to `main` at each release step (v0.9.0, then the CI fix) instead of being restarted; its report lists the modules it uses.
- **Reason:** it was branched before the v0.9 work; restarting would redo a day's dataset work.
- **Rejected:** restarting the worktree from the v0.9 commit.
- **Where:** the worktree's branch; the morning report.

### R19: Client names live only in a git-ignored file
- **Date:** 2026-12-09
- **Decision:** no committed file names a client, even as an example; the release scan reads names from the git-ignored `.client-names.txt`.
- **Reason:** a client's name appeared as an example in a committed doc.
- **Rejected:** listing names in the checklist; a generic grep alone.
- **Where:** [RELEASING.md](RELEASING.md); `.gitignore`.

### R20: Keep the worktree stashes until the dataset work is committed
- **Date:** 2026-12-09
- **Decision:** both stash entries stay until the business D work is committed, then are dropped by message, not by index.
- **Reason:** the stash stack is shared by every worktree; the work had been checked to be in the worktree, but the stashes are the fallback.
- **Rejected:** `git stash clear`; dropping by index.
- **Where:** git state only.

### R21: The v0.9.1 CHANGELOG section lands with the business D commit
- **Date:** 2026-12-09
- **Decision:** the `[0.9.1] - Unreleased` section (planned items, the CI fix, the criteria-target change, brand attribution moved to v0.10) is written in the dataset worktree and reaches `main` with that commit.
- **Reason:** no release was pending on `main`; a separate commit would conflict on merge.
- **Rejected:** a separate CHANGELOG commit on `main` first.
- **Where:** `CHANGELOG.md`.

### Dataset name: business E
- **Date:** 2026-12-09
- **Decision:** the synthetic FMCG dataset is "business E" everywhere in the repo; its supplier's name is in `.client-names.txt`, so the release scan blocks it.
- **Reason:** datasets are named by letter; a supplier's name doesn't belong in the repo.
- **Rejected:** keeping the supplier's name for the data folder.
- **Where:** `data/business_e/`; two received text files renamed in place keep their received hashes (`source_manifest.json`, `tests/test_business_e.py`).

### Business E's absolute paths become relative, like the rename
- **Date:** 2026-12-09 (Youssef)
- **Decision:** the runnable generator copies' annotations no longer name the original workspace (a comment fix). In the received originals, the workspace's absolute paths become relative (`../` and the folder, since every script runs one level below the workspace root), and README.md's sentence about them is rewritten. Each changed file keeps its received hash and size (`sha256_received`, `bytes_received`), and the test allows exactly those files to differ from the zip.
- **Reason:** committed data must carry no absolute local paths, and the rename already set the pattern for changing a received file in place.
- **Rejected:** leaving the verbatim files out of the path scan (the scan stays over all committed data).
- **Where:** `data/business_e/generator/`, `data/business_e/source/`, `source_manifest.json`, `tests/test_business_e.py`. The reproduction check still passes (`scripts/business_e_generate.py`, then `scripts/business_e_compare.py`).

### R27 (part): Business E's two output workbooks aren't committed
- **Date:** 2026-12-09
- **Decision (as built, R27 still open):** the generator, its seed workbook and the derived CSVs are committed; the raw and clean workbooks (11 MB each) are git-ignored and rebuilt cell for cell.
- **Reason:** 38 MB of xlsx in history is permanent bloat for every clone, and they regenerate exactly.
- **Rejected so far:** committing everything; Git LFS (not chosen yet).
- **Where:** `.gitignore`; `scripts/business_e_generate.py`, `scripts/business_e_compare.py`.

### R28: The dashboard restyle stays its own commit
- **Date:** 2026-12-09
- **Decision:** the restyle commit made by the session is kept as its own commit, not rewritten and not pushed with the dataset work.
- **Reason:** it is stylesheet-only and unrelated to the datasets.
- **Rejected:** folding it into the dataset commits; rewriting it.
- **Where:** git history.

## Experiment design (business C's TV grid)

### R4: Count the placebo windows the history supports
- **Date:** 2026-12-09
- **Decision:** each cell records `placebo_windows_available`, and the few-windows flag reads it; seed 0, the rule and the data unchanged.
- **Reason:** the flag asked for 6 folds and could never fire.
- **Rejected:** keeping the forced count of 6.
- **Where:** `src/rapid_mmm/placebo.py` (`windows_available`); `data/business_c/tv_carryover_grid.json`.

### R5: Show why assurance falls with a longer cool-down
- **Date:** 2026-12-09
- **Decision:** each cell records the null predictive sd, the median fold sd and lift / ROPE; no change to the rule.
- **Reason:** the extra weeks add more placebo noise than lift, and the output should show it.
- **Rejected:** explaining it in words only.
- **Where:** the grid script and JSON; `docs/experiments.md`.

### R6: A go-dark test's benchmark is the model's prediction of that test
- **Date:** 2026-12-09
- **Decision:** a test is compared with each model's prediction of the same experiment (geos, weeks, spend change), not with switch-off ROI; the reviewer's spend-level explanation was withdrawn.
- **Reason:** a short dark period only partly drains the adstock, and on a concave curve it drains the flat top first.
- **Rejected:** registering a test against `truth.json` ROI × spend.
- **Where:** `docs/experiments.md`; [learnings](learnings/experiments.md#a-go-dark-test-measures-the-experiment-not-switch-off-roi).

### R7: "The most pessimistic engine" isn't a conservative rule
- **Date:** 2026-12-09
- **Decision:** recorded as a known flaw (PyMC-Marketing 1.27–2.22× the true lift in every cell); a new sizing rule is an open v0.10 question.
- **Reason:** engines that share a bias don't bound the truth.
- **Rejected:** keeping the rule unqualified.
- **Where:** `docs/experiments.md`; [learnings](learnings/experiments.md#the-most-pessimistic-model-doesnt-bound-the-truth).

### R8: Stamp generated outputs with their inputs' hashes
- **Date:** 2026-12-09
- **Decision:** the grid is rerun on the final code and records `inputs_sha256` (code, generator, exports); the docs table is generated from the JSON.
- **Reason:** the grid was older than the code; hand-copied figures had two rounding slips.
- **Rejected:** hand-maintained tables.
- **Where:** `scripts/business_c_tv_grid.py`; `docs/experiments.md`.

### R9: Record the grid's known gaps
- **Date:** 2026-12-09
- **Decision:** the docs state that Meridian's later rerun can't rescue the decision and that the planned on-air spend is below every observed on-air week.
- **Reason:** the write-up should name its limits.
- **Rejected:** leaving them implicit.
- **Where:** `docs/experiments.md` ("Gaps").

### R12: Say which strict xfails ran
- **Date:** 2026-12-09
- **Decision:** the CHANGELOG lists each strict xfail and whether the default run includes it (four, not three).
- **Reason:** "1 xfail" read as if the skipped ones were resolved.
- **Rejected:** a bare count.
- **Where:** `CHANGELOG.md` (known issues).

### R15: Every overlapping placebo window is the main error figure
- **Date:** 2026-12-09 (Youssef, with the reviewer's refinements)
- **Decision:** the main figure uses every eligible window start, with each window's likelihood weighted by separate ÷ overlapping windows; the separate-windows figure is a sensitivity; flags fire when the null sd differs by more than 25% or fewer than 6 separate windows exist; the rule is unchanged. In v0.9.1 "all" becomes the default for `design_experiment` and the server tool.
- **Reason:** six random windows moved cells a lot (best truth assurance 23% against 11%); unweighted overlapping windows would make the null overconfident.
- **Rejected:** six random windows; a block bootstrap; comparing FPR or assurance for the 25% flag.
- **Where:** `src/rapid_mmm/placebo.py` (`choose_folds(strategy="all")`, `null_posterior(weight=)`); the grid; [learnings](learnings/experiments.md#use-every-placebo-window-weighted-to-the-separate-count).

### R13, R16, R18: Calibrate against what the experiment measures (v0.10)
- **Date:** 2026-12-09 (Youssef)
- **Decision:** the registry stores the raw result (lift over the measured window, its SE, spend change, geos, weeks). hb and PyMC-Marketing get an in-model likelihood on the simulated intervention; Robyn stays uncalibrated by default ("immediate" over the dark weeks only as a labelled lower-bound sensitivity); Meridian gets a converted ROI prior only as a labelled sensitivity. The acceptance test (calibration moves each engine towards switch-off ROI) is kept as written.
- **Reason:** a scale ratio can't fix a curve-shape error; PyMC-Marketing's lift-test input is steady-state with no carryover; Robyn's "total" scope counts carryover a go-dark test can't see.
- **Rejected:** converting with the before-model's own ratio; `add_lift_test_measurements` for go-dark tests; Robyn's "total" scope; loosening the test to pass.
- **Where:** `docs/experiments.md` ("Planned (v0.10)"); `CHANGELOG.md`; not built.

### R14: Superseded by R15
- **Date:** 2026-12-09
- **Decision:** the six-random-window figures stay in the docs only as a superseded table.
- **Where:** `docs/experiments.md`.

### R17: v0.9 ships the "before" arm and the carryover finding
- **Date:** 2026-12-09 (Youssef)
- **Decision:** no test is registered in v0.9; the data-only and calibrated arms and the loop demo move to v0.10 (on business D); business C's v0.10 configs stay, labelled as not run. A release checklist lives in `docs/RELEASING.md`.
- **Reason:** no TV design meets the sizing rule.
- **Rejected:** registering a test anyway; picking another channel without a decision.
- **Where:** `docs/experiments.md`; `CHANGELOG.md`; [RELEASING.md](RELEASING.md).

## Fitting plans

### Criteria target: direct ROI first, switch-off alongside
- **Date:** 2026-12-09 (Youssef), after the first unconverged fits, before any business D refit
- **Decision:** P1 and P2 keep their thresholds; their primary target is each channel's direct ROI; switch-off coverage is shown as the upper reference, not pass or fail. Business E's proposed criteria follow the same target.
- **Reason:** with a smooth baseline the models measure media's short-term effect.
- **Rejected:** keeping switch-off as the target.
- **Where:** `data/business_d/fit_plan.json` (`criteria_revisions`, original kept); `docs/fitting_plans/business_d.md`; `CHANGELOG.md`.

### Recovery against realised truth, never design values
- **Date:** 2026-12-09
- **Decision:** business E's recovery is judged against realised ROI computed from the generator, not the planted design ROI.
- **Reason:** flighted channels are 6–56% above design.
- **Rejected:** the answer key's design values.
- **Where:** `data/business_e/truth.json`; `scripts/business_e_truth.py`.

### Anomalies come from a rule fixed before it runs
- **Date:** 2026-12-09
- **Decision:** week and geo fixed effects plus controls, robust z, flag |z| > 5; low events leave the likelihood (hb) or get indicators (PyMC-Marketing, Meridian), high events get indicators. The rule and threshold stay fixed after business E's low-OSA false flags (Youssef); Phase 2 must control for known drivers (OSA, distribution, price) before flagging. Indicators stay a fit-config option in v0.9.1 (R23 Q3).
- **Reason:** anomaly weeks must come from the data, not the data card; a Normal likelihood lets outliers pull a geo's sigma.
- **Rejected:** taking weeks from the data card; tuning the threshold after seeing results; a server-side data check now (v0.10).
- **Where:** `scripts/business_d_anomalies.py`; `exclude_geo_weeks` / `event_geo_weeks` (`rapid_mmm.export_common.anomaly_geo_weeks`, `hb_export`, `pymc_export`); `scripts/business_d_meridian_data.py`.

### One adstock window: 13 weeks (R23 c1)
- **Date:** 2026-12-09
- **Decision:** `l_max` 13 for every channel and engine (Meridian `max_lag` 12), on a one-quarter rule; results note beside TV that it equals the generator's TV lag count and was first chosen from the truth.
- **Reason:** a generic analyst default; disclosure because it matches a value in P1.
- **Rejected:** an l_max sensitivity refit (each fit runs once).
- **Where:** the configs; `docs/fitting_plans/business_d.md` point 2 and 9.

### ROI-scaled effect prior (R23 Q1)
- **Date:** 2026-12-09
- **Decision:** every engine's media effect prior is Meridian's default LogNormal(0.2, 0.9) on ROI at the channel's median on-air spend, the same for all channels; each channel's implied ROI prior is reported (R23 c3).
- **Reason:** the old priors let one channel exceed a geo's revenue; a published, channel-agnostic default passes ground rule 1 even though it pulls search.
- **Rejected:** a search-specific prior; hb's HalfNormal(0.25); PyMC-Marketing's Normal(0, 1) on log beta.
- **Where:** `src/rapid_mmm/priors.py`; `model_spec.effect_prior: "roi"` (`hb_export`, `pymc_export`).

### Prior predictive gate, fixed in advance
- **Date:** 2026-12-09
- **Decision:** before each plan refit, media's prior share of revenue must have a 90% interval inside 1–30%; never adjusted after the check; a failure goes back to the reviewer.
- **Reason:** priors that put media at several times revenue can't be judged by results.
- **Rejected:** adjusting the gate or the prior after seeing the check.
- **Where:** `rapid_mmm.priors` (`hb_prior_check`, `enforce`), `pymc_export.pymc_prior_gate`; `prior_gate: true` in the plan configs.

### PyMC-Marketing controls standardised, one national coefficient
- **Date:** 2026-12-09
- **Decision:** controls are standardised on the rows each fit sees, each with one national Normal(0, 0.2) coefficient; the intercept gets Normal(0.5, 0.5) per geo on max-scaled revenue.
- **Reason:** raw distribution ACV acted as a second intercept; the controls are national mechanisms; Normal(0, 2) allowed negative intercepts.
- **Rejected:** unscaled controls; per-geo control coefficients; Normal(0, 2) on the intercept.
- **Where:** `pymc_export.control_scaling`; `model_spec.control_scaling: "standardise"`; `model_spec.intercept_prior: {"mu": 0.5, "sigma": 0.5}` in `configs/pymc_plan.json` (built 2026-12-09; with the time-varying intercept it is the prior on `intercept_baseline`; needs geo pooling; `tests/test_plan_changes.py`).

### A smooth baseline on 13 knots (R23 Q4 and c2)
- **Date:** 2026-12-09 (13 knots: Youssef, before any plan fit)
- **Decision:** awareness stays out (a mediator). Meridian `knots` 13 (12.9 weeks apart, both end weeks); hb a national cubic B-spline on the same positions with random-walk coefficients, keeping per-geo intercepts and trends; PyMC-Marketing's time-varying intercept with an InverseGamma lengthscale prior, 5% at 12.9 weeks and 95% at 52 (the 52 was Claude's choice, approved by Youssef).
- **Reason:** the slow brand stock had no home, so a video channel took it as carryover; matching flexibility keeps the engines comparable.
- **Rejected:** 12 knots (14.1 weeks apart in Meridian 2.2.2); per-geo splines; PyMC-Marketing's default lengthscale (90% within 1.2–13.7 weeks).
- **Where:** `hb_export.spline_basis`; `model_spec.baseline`, `model_spec.intercept_lengthscale`; `configs/meridian.json`.

### Pooling and tuning
- **Date:** 2026-12-09
- **Decision:** hb keeps `geo_sd ~ HalfNormal(0.2)`; PyMC-Marketing switches on geo pooling (sd 0.2) and tune 1,000; seed 1 everywhere.
- **Reason:** 378 free media parameters never mixed; step sizes differed 2.5× between chains.
- **Rejected:** a deeper tree (a geometry problem, not a tuning one); hb's 0.1 (failed criteria fixed in advance).
- **Where:** the plan configs.

### The "before" record and Meridian's config (R24)
- **Date:** 2026-12-09 (Youssef)
- **Decision:** the "before" refits use byte-identical copies of the old configs and write to `hb_before/` and `pymc_before/`; Meridian gets its own config and a derived `meridian_weekly.csv` (regenerated, never edited), fitted off this laptop.
- **Reason:** separates the engine version from the plan; earlier fits stay untouched.
- **Rejected:** overwriting `hb_fit/` and `pymc_fit/`; merging Meridian's inputs in memory.
- **Where:** `data/business_d/configs/`; `scripts/business_d_meridian_data.py`, `scripts/business_d_meridian.py`.

### Carryover priors by channel type (point 8A, R25)
- **Date:** 2026-12-09
- **Decision:** Beta priors with 5th and 95th percentiles at Robyn's documented theta search bounds by media type (TV, OOH/print/radio, digital), mapped to each engine's geometric alpha; described as search bounds, not evidence. OLV stays "digital" although that makes its carryover prior-bound short; the expectation is written down and three checks that can fail replace the circular one.
- **Reason:** carryover went to the wrong video channel; ground rule 1 forbids moving a prior towards the truth.
- **Rejected:** engine defaults for every channel; widening OLV's prior after reading the truth; "TV's carryover is longer than OLV's" as the success test.
- **Where:** `rapid_mmm.priors.CARRYOVER_BETA`, `rapid_mmm.carryover.from_robyn_theta`; `model_spec.adstock_prior`.

### No new demand control for search (point 8B)
- **Date:** 2026-12-09
- **Decision:** business D adds no search control: the demand drivers are already controls plus the smooth baseline; search's over-credit stays an expectation, and business E's organic search and search experiment test it.
- **Reason:** no proxy beyond the controls exists in business D; awareness is a mediator.
- **Rejected:** awareness as a control.
- **Where:** `docs/fitting_plans/business_d.md` point 8B.

### A video view beside TV and OLV (point 8C)
- **Date:** 2026-12-09
- **Decision:** TV + OLV combined ROI (direct: own contributions summed per draw; switch-off: both off together) is reported next to the split, never instead.
- **Reason:** the two trade credit; the combined figure shows whether a prior changed the answer or only the split.
- **Rejected:** merging them into one input (P1 is about TV).
- **Where:** `src/rapid_mmm/views.py`; `truth.json` `views.video`.

### R23 reporting conditions (R26)
- **Date:** 2026-12-09
- **Decision:** before the plan refits: the l_max note (c1), implied ROI prior per channel (c3), prior against posterior per channel with prior-driven labels (c4), and the expectation that brand channels may sit above direct ROI (c5).
- **Reason:** so that prior-driven results and misses on the brand side aren't read as surprises.
- **Rejected:** adding them after the refits.
- **Where:** `rapid_mmm.priors.prior_vs_posterior`; `fit_plan.json` `expectations_not_criteria`.

### A failing plan refit isn't retuned
- **Date:** 2026-12-09
- **Decision:** each fit runs once; a failing fit's recovery is reported and not judged, and a simpler design is proposed for approval.
- **Reason:** retuning until it passes is choosing by result.
- **Rejected:** more tuning rounds.
- **Where:** `docs/fitting_plans/business_d.md` (ground rules, gates).

### The Meridian plan fits are recorded: business D not judged, business E judged
- **Date:** 2026-12-09 (Youssef)
- **Decision:** the two Meridian fits run off this laptop are recorded and committed with their run records.
  - **Business D's plan refit fails health and isn't judged.** R-hat 8.14 on `mu_t`, 0.35% divergent. Every chain agrees on media (TV carryover 0.93–0.94, TV ROI 1.13–1.35, OLV 0.71–0.83, search about 18, audio about 2.5), so the first fit's TV/OLV swap is gone and the non-convergence is in the baseline.
  - **Business E's fit is REVIEW ("usable with caution") and is judged.** R-hat 1.038, 0.25% divergent. M1 and M2 are met: 8 of 10 intervals cover direct ROI. The misses are TV 8.12 (6.93–9.56) against 1.36, with carryover 0.76 above its prior mean of 0.56, and radio/print 3.52 against 1.16.
  - No refit runs until the proposals written after them are decided (business D point 11, business E point 8).
- **Reason:** a failing refit isn't retuned (above); the fixes are proposed first, each with what would show it worked.
- **Rejected:** refitting business D at once with more draws or tuning.
- **Where:** `data/business_d/meridian_plan/`, `data/business_e/meridian_fit/`, both datasets' `runs/`; the plans' Results sections.

## Open (no decision yet)

- **R22:** absolute local paths remain in the published v0.9.0 history (fixed on `main`). The reviewer suggests leaving the history; Youssef's call.
- **R27:** what of business E to commit: generator, seed and CSVs with the workbooks attached to a release, Git LFS, or everything (built as the first, see above).
- **Business E plan:** the grouping rule and its thresholds, organic search as a control, CTV's carryover type and criteria M1/M2 await the reviewer.
- **Seasonality and the baseline (business D point 11A, business E point 8):** yearly Fourier terms (K = 2, every engine) with a 4-knot baseline. 13 knots reproduce the yearly cycle (R² 0.99), so the proposal reverses the 12.9-week spacing (R23). The alternative is 13 knots and no Fourier terms.
- **Business D's baseline split (point 11B):** distribution relative to the other regions in every engine. Its national rise is fitted by the baseline with R² 0.99.
- **Business E's calibrated Meridian fit (point 6):** the four experiments are registry records. Meridian would take the TV go-dark as an ROI prior, which the knowledge base flags (an in-window readout is not switch-off ROI). Run it labelled, or wait for calibration against each model's prediction of the experiment.
