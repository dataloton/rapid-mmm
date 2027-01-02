# Decisions

One entry per decision, from the review notes (R1 onward, kept outside the
repo) and the fitting plans. Each gives the date, the decision, the reason,
the alternatives rejected and where it's implemented. Decisions are mine
unless an entry says otherwise; "the reviewer" is the review in the notes. Lessons learned live
in [LEARNINGS.md](LEARNINGS.md); this file records choices. Before a
release, decisions in the review notes are moved here
([RELEASING.md](RELEASING.md)).

Entries don't get deleted. A reversed decision is struck through with
*Superseded YYYY-MM-DD by* and a link to the entry that replaces it.

## How releases work

- **Date:** 2026-12-24
- **Decision:**
  - **One focus per release.** Each release has one focus, a module or a component, plus the top one or two bugs from the [issue list](https://github.com/dataloton/rapid-mmm/issues?q=is%3Aissue%20state%3Aopen%20label%3Abug). Every other bug waits its turn there.
  - **One kind of bug skips the queue.** A bug that puts a false figure or claim in client output gets a `.postN` patch of the published version, unless the next release ships within 7 days. Then it is fixed in that release, as its last pull request.
    - *2026-12-27, an exception:* [issue 120](https://github.com/dataloton/rapid-mmm/issues/120) and [issue 121](https://github.com/dataloton/rapid-mmm/issues/121) put false figures and claims in client output, and 0.12.4 is more than 7 days away. They wait for it all the same, because the project has no users yet, so nobody has such a page. The 7-day rule applies again as soon as it has users.
- **Severity:** every known bug is a GitHub issue with the label `bug` and one severity label:
  - `severity: client-facing`: a client sees it in the report or the dashboard. If what they see is a false figure or claim, it skips the queue; an empty box or an unreadable layout doesn't.
  - `severity: wrong-but-internal`: a method or a result is wrong or unsettled, but no client page states anything false because of it.
  - `severity: crash` (from 2026-12-27): a command or the report stops with an error, and nothing false is shown.
  - `severity: cosmetic`: it looks untidy, and nothing is wrong or unreadable.
- **Reason:** a release with one focus is easier to review and to describe, and a false figure in a client's hands can't wait long for its fix.
- **Where:** the issue list; the release steps are in [RELEASING.md](RELEASING.md).

## Repository hygiene

> **2026-12-10: former v0.10 renumbered to v0.11.** Entries below are kept
> as written. "v0.10" in an entry dated before 2026-12-10 means the
> experiment-loop release, now v0.11. "v0.9.1" there means the work now
> released as v0.10.0, except the CI fix, which stays v0.9.1. See "R32:
> Release numbering" below.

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

### R32: Release numbering, v0.9.1 is the CI fix only and this branch is v0.10.0
- **Date:** 2026-12-10
- **Decision:**
  - v0.9.1 is the CI fix only. It is already on `main`, and I tag it.
  - The `flagship-data` branch becomes v0.10.0, "Trust the inputs":
    - businesses D and E, and their plan fits;
    - the knowledge base;
    - `diagnose_data`, the questionnaire and the templates;
    - evidence grades.
  - The items promised for v0.9.1 move to v0.10.0.
  - The previous v0.10 plan moves to v0.11: the experiment loop with an
    in-model likelihood, brand-to-demand attribution and the sizing rule.
- **Why:** the [0.9.1] section had grown well beyond a patch (reviewer
  R32).
- **Where:**
  - `CHANGELOG.md`: [0.10.0], [0.9.1], "Moved to v0.11".
  - `docs/experiments.md`: "Planned for v0.10", "Planned for v0.11".
  - Plans, docs, learnings and knowledge-base text were renumbered:
    learnings from this branch are tagged v0.10, and old plans for v0.10
    now say v0.11.
  - Past DECISIONS entries, run records, fit exports, registry records and
    data files (`truth.json`, `fit_plan.json`) are kept as written: they
    are historical. The note at the top of this file says how to read
    them.

### Phase 3 thresholds: approved, and the over-coverage note for v0.11
- **Date:** 2026-12-10 (reviewer R33)
- **Decision:**
  - The thresholds in `docs/fitting_plans/phase3_evidence.md` are fixed,
    including decisions 14–16:
    - the combined contradiction test;
    - convergence on raw R-hat, with identified R-hat reported only;
    - the rest of R33.
  - The 26-week over-coverage floor is kept as approved. With a 2.5% tail
    it can't fail below 36 weeks; this is documented.
  - For v0.11: test over-coverage on the 50% interval instead.
- **Where:**
  - [the plan](fitting_plans/phase3_evidence.md);
  - `rapid_mmm.grades`;
  - [learnings](learnings/testing.md#judge-holdout-coverage-by-how-improbable-the-count-is).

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
- **Date:** 2026-12-09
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
- **Decision:** the restyle commit is kept as its own commit, not rewritten and not pushed with the dataset work.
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
- **Date:** 2026-12-09 (with the reviewer's refinements)
- **Decision:** the main figure uses every eligible window start, with each window's likelihood weighted by separate ÷ overlapping windows; the separate-windows figure is a sensitivity; flags fire when the null sd differs by more than 25% or fewer than 6 separate windows exist; the rule is unchanged. In v0.9.1 "all" becomes the default for `design_experiment` and the server tool.
- **Reason:** six random windows moved cells a lot (best truth assurance 23% against 11%); unweighted overlapping windows would make the null overconfident.
- **Rejected:** six random windows; a block bootstrap; comparing FPR or assurance for the 25% flag.
- **Where:** `src/rapid_mmm/placebo.py` (`choose_folds(strategy="all")`, `null_posterior(weight=)`); the grid; [learnings](learnings/experiments.md#use-every-placebo-window-weighted-to-the-separate-count).

### R13, R16, R18: Calibrate against what the experiment measures (v0.10)
- **Date:** 2026-12-09
- **Decision:** the registry stores the raw result (lift over the measured window, its SE, spend change, geos, weeks). hb and PyMC-Marketing get an in-model likelihood on the simulated intervention; Robyn stays uncalibrated by default ("immediate" over the dark weeks only as a labelled lower-bound sensitivity); Meridian gets a converted ROI prior only as a labelled sensitivity. The acceptance test (calibration moves each engine towards switch-off ROI) is kept as written.
- **Reason:** a scale ratio can't fix a curve-shape error; PyMC-Marketing's lift-test input is steady-state with no carryover; Robyn's "total" scope counts carryover a go-dark test can't see.
- **Rejected:** converting with the before-model's own ratio; `add_lift_test_measurements` for go-dark tests; Robyn's "total" scope; loosening the test to pass.
- **Where:** `docs/experiments.md` ("Planned (v0.10)"); `CHANGELOG.md`; not built.

### R14: Superseded by R15
- **Date:** 2026-12-09
- **Decision:** the six-random-window figures stay in the docs only as a superseded table.
- **Where:** `docs/experiments.md`.

### R17: v0.9 ships the "before" arm and the carryover finding
- **Date:** 2026-12-09
- **Decision:** no test is registered in v0.9; the data-only and calibrated arms and the loop demo move to v0.10 (on business D); business C's v0.10 configs stay, labelled as not run. A release checklist lives in `docs/RELEASING.md`.
- **Reason:** no TV design meets the sizing rule.
- **Rejected:** registering a test anyway; picking another channel without a decision.
- **Where:** `docs/experiments.md`; `CHANGELOG.md`; [RELEASING.md](RELEASING.md).

## Fitting plans

### Criteria target: direct ROI first, switch-off alongside
- **Date:** 2026-12-09, after the first unconverged fits, before any business D refit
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
- **Decision:** week and geo fixed effects plus controls, robust z, flag |z| > 5; low events leave the likelihood (hb) or get indicators (PyMC-Marketing, Meridian), high events get indicators. The rule and threshold stay fixed after business E's low-OSA false flags (my decision); Phase 2 must control for known drivers (OSA, distribution, price) before flagging. Indicators stay a fit-config option in v0.9.1 (R23 Q3).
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
- **Date:** 2026-12-09 (13 knots: decided before any plan fit)
- **Decision:** awareness stays out (a mediator). Meridian `knots` 13 (12.9 weeks apart, both end weeks); hb a national cubic B-spline on the same positions with random-walk coefficients, keeping per-geo intercepts and trends; PyMC-Marketing's time-varying intercept with an InverseGamma lengthscale prior, 5% at 12.9 weeks and 95% at 52 (the 52 was my choice, made and approved before any fit used it).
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
- **Date:** 2026-12-09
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
- **Date:** 2026-12-09
- **Decision:** the two Meridian fits run off this laptop are recorded and committed with their run records.
  - **Business D's plan refit fails health and isn't judged.** R-hat 8.14 on `mu_t`, 0.35% divergent. Every chain agrees on media (TV carryover 0.93–0.94, TV ROI 1.13–1.35, OLV 0.71–0.83, search about 18, audio about 2.5), so the first fit's TV/OLV swap is gone and the non-convergence is in the baseline.
  - **Business E's fit is REVIEW ("usable with caution") and is judged.** R-hat 1.038, 0.25% divergent. M1 and M2 are met: 8 of 10 intervals cover direct ROI. The misses are TV 8.12 (6.93–9.56) against 1.36, with carryover 0.76 above its prior mean of 0.56, and radio/print 3.52 against 1.16.
  - No refit runs until the proposals written after them are decided (business D point 11, business E point 8).
- **Reason:** a failing refit isn't retuned (above); the fixes are proposed first, each with what would show it worked.
- **Rejected:** refitting business D at once with more draws or tuning.
- **Where:** `data/business_d/meridian_plan/`, `data/business_e/meridian_fit/`, both datasets' `runs/`; the plans' Results sections.

### After the Meridian fits: the knots stay, the baseline split is a level trade-off, Meridian calibrates through its own prediction
- **Date:** 2026-12-09
- **Decision:**
  - **Knots:** not widened, and no Fourier terms are added (business D point 11A and business E point 8 are not adopted). What TV absorbs in business E is diagnosed from the data and per-chain values first, without refitting.
  - **Business D's baseline split:** the distribution hypothesis (point 11B) is wrong. In the saved model distribution's coefficient agrees across chains (0.25–0.29), and the chains differ by a constant shift between `mu_t` and `tau_g`. `mu_t` + mean `tau_g` is −0.80 to −0.87 in every chain, while `mu_t`'s level runs from −1.20 to −0.75. Point 11C proposes a longer warm-up, a tighter `tau_g` prior, and R-hat on identified quantities in health. *(Updated the same day: the cause was the indicator controls; see the entry below.)* The trade-off is a knowledge-base entry.
  - **Calibration:** the go-dark is never a plain ROI prior. Meridian gets a converted prior per R13, built from the uncalibrated fit's own prediction of each experiment, as a labelled sensitivity fit with tests. The design is reported before it is built.
- **Reason:** fix what the saved model shows, not what the data suggested; a go-dark measures the experiment, not switch-off ROI.
- **Rejected:** a 4-knot baseline with Fourier terms; distribution relative to the regions; the go-dark as a plain ROI prior.
- **Where:** `docs/fitting_plans/business_d.md` point 11, `docs/fitting_plans/business_e.md` points 6 and 8; `src/rapid_mmm/knowledge/entries/baseline-level-tradeoff.json`.

### The converted TV prior didn't move Meridian's TV: add the experiment as a likelihood in v0.10
- **Date:** 2026-12-10 (from the cloud round)
- **Finding:** business E's calibrated Meridian fit took the converted TV prior: `roi_m` for TV was LogNormal(1.409, 0.774). TV's ROI went from 8.12 to 8.24, against a true switch-off of 3.34. TV, OLV and streaming video are collinear, and that strong but confounded evidence outweighs a wide prior.
- **Decision:**
  - The calibrated fit is reported as a sensitivity that didn't move TV.
  - The prior isn't tightened to force the move, since its width carries the readout's standard error.
  - The fit supports R13's in-model likelihood (the experiment as a likelihood on the model's prediction of the test) for v0.10.
  - Knowledge-base entry: `prior-cant-override-confounded-evidence`.
- **Correction (2026-12-10):** the prior's median was reported as 4.79, the median of the product draws. The LogNormal Meridian received has median exp(1.409) = 4.09, 90% 1.15–14.6 (not 0.98–9.21): the draws are skewed on the log scale, so a LogNormal fitted by log mean and sd sits lower with a wider upper tail. `converted_prior.convert` now reports the LogNormal's quantiles as the prior's and keeps the draws' under `draws_q05_q50_q95`. For v0.10 (decided 2026-12-10): fit the LogNormal by matching the draws' 5th, 50th and 95th percentiles, not their moments, with a test that the prior given to Meridian reproduces the draws' quantiles within a tolerance. *Superseded 2026-12-11 by* [the converted prior is a Normal truncated at zero](#the-converted-prior-is-a-normal-truncated-at-zero-fitted-to-three-quantiles-2026-12-11): no LogNormal comes within 23% of the draws' quantiles.
- **Where:** `data/business_e/meridian_calibrated/`; [plan point 6](fitting_plans/business_e.md); [learnings](learnings/experiments.md#a-prior-cant-override-strong-confounded-evidence).

### Business D: the three engines disagree on TV, and only Meridian 11C meets P1 and P2 (R29, R31)
- **Date:** 2026-12-10 (reviewer R29 and R31; figures computed by me)
- **Read this before the 11C entry below.**
- **The plan fits:** hb_plan and pymc_plan agree with each other.
  - TV ROI is 0.45 and 0.43 against direct 0.80.
  - P1 and P2 aren't met: 4 of 7 covered.
  - Meridian 11C meets both with TV at 1.23.
- **The video total disagrees too, not just the split.** TV + OLV
  combined ROI is 0.48 and 0.49 for hb and PyMC-Marketing, against 1.05 for
  11C; the truth is 0.77.
- **In hb and PyMC-Marketing, OLV's carryover is the prior's.** TV's sits
  at the prior's 5th percentile.
- **Where:** [business D Results](fitting_plans/business_d.md#three-engines-on-the-same-plan-they-disagree-on-tv-r29-read-first).

### Business D's masked Meridian refit (11C) converges and meets P1 and P2; masked weeks aren't a test set
- **Date:** 2026-12-10 (from the cloud round; health fix and re-grade the same day)
- **Meridian's third fit, and its first that converged (R30).**
  - The sequence: meridian_fit (FAIL) → meridian_plan (FAIL) → 11C.
  - 11C is a tuned refit after a failure, which I approved before it ran.
  - Ground rules 3 ("each fit runs once") and 4 ("don't tune a failed
    plan refit") were relaxed for it by that decision.
  - hb and PyMC-Marketing got no second attempt.
- **Result:**
  - `configs/meridian_plan_11c.json` (anomaly weeks masked, no indicator controls, warm-up 1,000 + 1,000, no `tau_g` prior) converged: raw R-hat 1.025 (`knot_values`), 16 divergent of 4,000 (0.4%), identified R-hat 1.006 on ROI and 1.015 on `mu_t` + `tau_g`.
  - Against direct ROI it meets P1 (TV 1.23, 0.70–1.72; social 0.70, 0.17–1.46) and P2 (5 of 7: display, influencer, OLV, social, TV).
  - It misses audio (2.56 against 0.65) and search (18.1 against 1.50).
- **Health bug:** the mask is a Meridian holdout, so the export scored the four masked anomaly weeks as a test set (R² −2.19, MAPE 66%). The server read that as a failed holdout and graded the fit "Not reliable", so it wasn't judged.
  - Masked weeks are now scored nowhere: the fit metrics keep the fitted weeks (Meridian's Train split), in the exporter (`meridian_export.regrade_masked`) and in the server's verdict (`results.masked_fit`).
  - 11C was re-graded without refitting: "Usable with caution", judged.
- **Where:** `data/business_d/meridian_plan_11c/`; `tests/test_plan_changes.py::test_masked_weeks_are_not_scored_as_a_test_set`; [plan point 11C](fitting_plans/business_d.md).

### Meridian's converted prior is built, as a labelled sensitivity, for TV only
- **Date:** 2026-12-09 (decided, then built the same day)
- **Decision:**
  - A go-dark calibrates Meridian only through its converted prior (R13): the channel's ROI draws times measured ÷ the uncalibrated fit's own prediction of that experiment, draw by draw, with the measured lift drawn from Normal(lift, se). A LogNormal is fitted to the product (`calibration_method: "experiment_prediction"`).
  - It is labelled "sensitivity: converted with the uncalibrated fit's own prediction (R13)". `registry.meridian_test` (lift ÷ spend as ROI) refuses go-darks unless `"lift_over_spend"` is named.
  - Refusal rule: a record whose ratio is positive on fewer than 90% of draws is refused with the reason. My value, without a reference, fixed before the business E run.
  - Business E uses TV only. Its prior is LogNormal(1.409, 0.774), median 4.79 (from 8.26; true switch-off 3.34).
- **Reason:** a go-dark measures the experiment, not switch-off ROI. A scale ratio can't fix a shape error in carryover, so it is a sensitivity.
- **Where:** `rapid_mmm.converted_prior`, `calibrate._pull_converted`, `meridian_export.meridian_roi_prior`, `data/business_e/configs/meridian_calibrated.json`, `tests/test_converted_prior.py`; [plan point 6](fitting_plans/business_e.md).

### Business D's Meridian baseline split comes from indicator controls: mask the weeks instead
- **Date:** 2026-12-09 (from the saved plan refit)
- **Decision:**
  - The level shift between `mu_t` and the regions comes from the four anomaly indicator controls. Meridian standardises each control column, so a one-region, one-week 0/1 indicator becomes a near-constant offset in every other region-week, and with a coefficient per region (`gamma_gc`) it acts as an extra intercept. The chains disagree on them (Calgary's coefficient −2.6 to +0.6), and `mu_t` shifts to compensate (up to 0.1 in the baseline region).
  - Meridian's configs drop the indicator columns and mask the anomaly region-weeks out of the likelihood (`exclude_geo_weeks`, through Meridian 2.2.2's per-geo holdout), as hb and PyMC-Marketing mask them. The KPI scaling still includes the 4 masked region-weeks, which is negligible.
  - Point 11C: the mask and a warm-up of 1,000 + 1,000 (`configs/meridian_plan_11c.json`). No `tau_g` prior (one change at a time) unless the masked refit still shows the shift. Health reports R-hat on identified quantities beside the raw parameters; the verdict stays on the raw parameters.
- **Reason:** remove the cause rather than pin the symptom with a prior.
- **Rejected:** a tighter `tau_g` prior now; keeping the indicators.
- **Where:** `meridian_export.mask_groups`, `build_model`; `data/business_d/configs/meridian_plan_11c.json`; the knowledge-base entry `indicator-controls-become-region-intercepts`; [learnings](learnings/engines.md#indicator-controls-become-per-region-intercepts-after-scaling).

### Experiment readouts are validated before calibration: social, search and OLV are excluded
- **Date:** 2026-12-09 (with my checks)
- **Decision:**
  - Every readout is checked before calibration: window, pre-period trend, drivers the test didn't change, and on simulated data the true lift for the exact test.
  - Business E: TV's go-dark readout matches its true lift (−177,364 against −176,028) and is used. Social's (+467,845 against +51,548) and search's (−933,257 against −476,187) are confounded and excluded, with the reason in each record. OLV's is negative for added spend and excluded as no evidence of a positive effect from the heavy-up.
  - The records are revision 2: `measured_weeks` is the readout's window (test + 2 weeks); revision 1 is kept in each record's history.
  - `exclude_from_calibration` (the reason, as text) keeps a record from every engine's calibration, with a note.
- **Reason:** a confounded readout would calibrate a channel towards something it didn't cause.
- **Rejected:** using social's readout as measured (the truth implies 2.1 per dollar, not 19.1); re-reading the readouts with a closer pre-period or controls (not done: that is a new readout, for the reviewer to ask for).
- **Where:** `data/business_e/experiments/`; `data/business_e/test_truth.json`, `readout_checks.json`; `registry.matching`; the knowledge-base entry `experiment-readout-confounded`; [learnings](learnings/experiments.md#validate-a-readout-against-the-exact-test-before-calibrating).

## Knowledge base

### Modelling findings live in a knowledge base, apart from LEARNINGS
- **Date:** 2026-12-09
- **Decision:** modelling findings become structured entries in `src/rapid_mmm/knowledge/`, packaged with the library for the MCP server to use on real runs. Each entry has a machine-checkable symptom, a diagnosis, ranked fixes, engines, evidence, and a status of validated, observed or hypothesis. LEARNINGS.md stays for developer lessons and this file for decisions; an entry links here where a decision made its rule. The MCP side (ids attached to outputs, an `advise` tool) is planned for Phase 2 and not built.
- **Reason:** a run's outputs can be matched to what earlier runs showed, with the evidence and how far it's established.
- **Rejected:** folding findings into LEARNINGS.md (written for developers, not machine-checkable).
- **Where:** `src/rapid_mmm/knowledge/`; `tests/test_knowledge.py`; [knowledge.md](knowledge.md).

### Every Bayesian exporter writes a per-chain summary
- **Date:** 2026-12-09
- **Decision:** hb, PyMC-Marketing and Meridian exports carry `model_info.chains`, with numbers per chain and no draws:
  - carryover means by channel;
  - switch-off ROI by channel;
  - log-density mean and sd: the log-likelihood, or the target log-probability where that is what the engine saves (hb: the outcome's log-likelihood at the exported draws);
  - divergences.

  The chain symptoms read it.
- **Reason:** a stuck chain and competing modes need different fixes. The export should be enough to tell them apart, without the saved posterior.
- **Rejected:** per-chain draws (too big), and lag-1 autocorrelation in the block (not asked for: the signal assumes mixing without it and says so).
- **Where:** `export_common.chain_summary`; `hb_export.hb_chains`, `pymc_export.pymc_chains`, `meridian_export.meridian_chains`; `tests/test_chain_summary.py`. Business D's first Meridian fit gains the block when re-exported from its saved model, off this laptop.

### Phase 3 round 2: validation, agreement, blind spots, stability (2026-12-10)

- **Round 1's criterion 2 failed and stays failed** (A/B 0.49 on 3 units against C/D 0.40 on 48). R34's context: 3 units can't separate anything, and the criterion measured point error, which the grades don't claim.
- **Validation criterion 2 is now interval coverage:** A/B 90% intervals cover the true direct ROI in ≥ 80% of cases, judged only with ≥ 8 A/B units. C/D coverage is reported as discrimination.
- **An inconclusive agreement is C.** It can't support B when an interval is wider than its estimate, which compare_models' "inconclusive" always means.
- **The collinear blind-spot cap needs a flagged pair:** r ≥ 0.7 after carryover and regions_cannot_separate, or carryover_swap in a graded model. Demand-following and mediator caps are unchanged.
- **Stability:** contraction needs ≥ 1,000 draws, and a grade holding in < 80% of 1,000 bootstrap resamples is "borderline X/Y".
- **New KB entry** `posterior-wider-than-prior`: contraction < −0.2, a note on identifiability.
- **"What would raise this grade"** maps each binding cap to an action, ranked by spend share, in `grades.json` and `grades_summary.md`, generated from the same data.
- **R36:** a status raised by the shared standard rewrites the summary.
- **Where:** [phase3_evidence.md, Round 2](fitting_plans/phase3_evidence.md#round-2-decisions-2026-12-10-fixed-before-anything-is-computed).

### A test with one treated geo: no CRV3, CausalPy as a readout (2026-12-11)
- **Decision:** for v0.10.0 the inference isn't changed. `analyze_experiment` skips PyFixest when a group has fewer than two geos, with the reason; a method that fails never stops the other; when none can run, the error gives every reason.
- **Reason:** CRV3 leaves one geo out at a time, so it can't be computed with one treated geo; it stopped on a raw collinearity error, and that error also stopped CausalPy, so none of business E's four tests could be analysed.
- **Rejected for v0.10.0:** switching to CRV1 or iid errors (too small with few clusters, the reason CRV3 was chosen).
- **Planned for v0.11:** a single-geo readout with its null from placebo assignments over the untreated geos and past windows, reusing `placebo.py`.
- **Where:** `analysis.cannot_run`; [tools.md](tools.md#analyze_experiment); [experiments.md](experiments.md#planned-for-v011).

### Calibration needs both analysis methods (2026-12-11)
- **Decision:** a result from one method alone (`single_method`) is a readout. `analyze_experiment` doesn't register it and says why; calibration skips any single-method revision. Calibrating on one anyway is a manual decision: a record entered by hand, with the reason in its notes.
- **Reason:** the rule is that both methods must agree; before this, a single-method result was registered and every engine calibrated on it (only `disagree` was skipped).
- **Rejected:** registering it automatically with a warning.
- **`differ_in_certainty` still calibrates in v0.10.0** (the methods agree on the size). Calibration uses PyFixest's interval whenever PyFixest ran, not the wider of the two; v0.11 uses the wider one ([experiments.md](experiments.md#planned-for-v011)).
- **Where:** `analysis.single_method_note`, `registry.matching`; [tools.md](tools.md#analyze_experiment).

## v0.11 plan

From the plan review on 2026-12-11. The plan is
[fitting_plans/v0.11_plan.md](fitting_plans/v0.11_plan.md).

### Phase 1's readouts come before phase 2's refits (2026-12-11)
- **Decision:** the single-geo readout (phase 1) lands before any experiment enters a model (phase 2).
- **Reason:** business E's tests each treat one region, so an automated two-method readout of them needs the single-geo readout first.
- **Meanwhile:** E's hand-entered records still calibrate, through the manual route (a record with no `analysis` block).
- **Where:** [v0.11 plan, Order](fitting_plans/v0.11_plan.md#order).

### E's calibrated fits use the hand-entered TV record (2026-12-11)
- **Decision:** phase 2's calibrated fits of business E use the hand-entered TV go-dark record. Phase 1's automated readout of the same test is reported beside it.
- **Reason:** only the calibration then changes between arms, and the record is already validated against the exact test (−177,364 against a true −176,028).
- **Rejected:** calibrating on the automated readout.
- **Where:** [v0.11 plan, phase 2](fitting_plans/v0.11_plan.md#business-e).

### Business D's tests are simulated by its generator in a separate test panel (2026-12-11)
- **Decision:** D's experiments are simulated tests read by `analyze_experiment`, never `truth.json` lifts entered into a registry.
- **Why a separate panel:** the generator can't put a test inside D's 156 weeks without changing D's committed data, and its weeks past the history are noise-free.
  - So the test weeks are appended to the history with noise from a separate seed.
  - The history stays byte-identical to `weekly.csv`, with a test checking it.
  - This is a generator code change, not a data change.
- **Truth for the test:** from the generator run with and without it, used only to judge.
- **Rejected:** entering `planned_windows` lifts from `truth.json` as records; a test inside the history.
- **Where:** [v0.11 plan, business D](fitting_plans/v0.11_plan.md#business-d).

### D's test is a TV heavy-up whose per-dollar lift is at most half TV's true direct ROI (2026-12-11)
- **Decision:** over the measured weeks, the test's true per-dollar lift is at most half TV's true direct ROI (0.40 or less, against 0.80). The condition is checked with the generator before the test is simulated.
- **Reason:** lift ÷ spend and the in-model likelihood must predict different outcomes, or the test can't tell them apart (on E they agree by chance). D's 1.6× Quebec flight gave 0.30, so the condition is reachable.
- **If no detectable design meets it:** stop and ask; it isn't weakened after seeing designs.
- **Rejected:** a go-dark, whose per-dollar lift with the cool-down sits above direct ROI on D (1.21), because the brand effect counts.
- **Where:** [v0.11 plan, business D](fitting_plans/v0.11_plan.md#business-d).

### Phase 2's primary check: the prediction of the test against its true lift (2026-12-11)
- **Decision:** a calibrated fit is judged by its prediction of the test (median and 90% interval) against the generator's true lift for that exact test, compared with an arm that differs only by the likelihood: E's current fit, D's data-only refit.
  - **Helps:** the error falls by at least 25% and the interval covers the true lift.
  - **Small move:** the error falls by less than that, or without the interval covering.
  - **Not helping:** the error doesn't fall.

  The current fits' predictions of E's test are recorded before any refit.
- **ROI movement is reported, not judged.** It is measured against both truths; the 25%-of-gap rule uses direct ROI, as E's and D's plans judge recovery against direct. Switch-off ROI is the upper reference.
- **Reason:** the likelihood acts on the test's prediction. One test can fix that without moving a 156-week average, as the prior route showed (Meridian's TV 8.12 → 8.24).
- **Rejected:** judging by ROI movement toward switch-off ROI.
- **Where:** [v0.11 plan, success criteria](fitting_plans/v0.11_plan.md#success-criteria-fixed-2026-12-11).

### D keeps a data-only arm (2026-12-11)
- **Decision:** D is refitted on the extended panel twice, with and without the test's likelihood.
- **Reason:** without the data-only arm, a move from the test weeks' own data would be credited to the calibration.
- **Rejected:** comparing the calibrated refit with the committed plan fits.
- **Where:** [v0.11 plan, business D](fitting_plans/v0.11_plan.md#business-d).

### The single-geo readout is never registered on its own (2026-12-11)
- **Decision:** the single-geo readout is the frequentist half of the two-method rule. A one-method result stays a readout, as in v0.10.0.
- **Reason:** calibration needs both methods to agree ("Calibration needs both analysis methods", above).
- **Where:** [v0.11 plan, phase 1](fitting_plans/v0.11_plan.md#phase-1-better-readouts).

### The sizing rule's breakeven depends on the KPI (2026-12-11)
- **Decision:**
  - **Revenue KPI:** breakeven ROI 1.0 by default, or the readiness questionnaire's margin when it's answered.
  - **Unit or lead KPI:** the questionnaire's margin or value per unit.
  - **Neither given:** the design says the breakeven can't be set and sizes nothing at it.

  The design always says which breakeven it used.
- **Reason:** an ROI of 1.0 means nothing for units or leads; a default there would size a test at an arbitrary effect.
- **Rejected:** 1.0 as the default for every KPI (my first recommendation, changed).
- **Where:** [v0.11 plan, phase 3](fitting_plans/v0.11_plan.md#phase-3-a-sizing-rule-that-doesnt-rely-on-one-engine).

### Meridian fits run on GitHub's standard runner first (2026-12-11)
- **Decision:** the hand-started Meridian workflow uses `ubuntu-latest`. If a fit fails on memory, stop and ask before using a paid runner.
- **Reason:** this laptop has no AVX2; the standard runner costs nothing on a public repository.
- **Where:** [v0.11 plan, Meridian fits](fitting_plans/v0.11_plan.md#meridian-fits-on-github-actions).

### v0.10.1 is a docs-only release of its own (2026-12-11)
- **Decision:** the CHANGELOG tidy and the 19/20 knowledge-base count fix ship now as v0.10.1, a small pull request to `main`, with short product-style release notes like v0.10.0's.
- **Reason:** the tidied notes should be what the release page shows, without waiting for v0.11.
- **Rejected:** folding it into v0.11.
- **Where:** [v0.11 plan, phase 0](fitting_plans/v0.11_plan.md#phase-0-housekeeping-v0101).

### The advise tool comes after grades round 3 (2026-12-11)
- **Decision:** phase 5 (`advise`) follows phase 4, so it can attach the round 3 grades' entries. It may move earlier if phases 2–4 stall on reviewer decisions.
- **Where:** [v0.11 plan, phase 5](fitting_plans/v0.11_plan.md#phase-5-the-advise-tool).

### The converted prior is a Normal truncated at zero, fitted to three quantiles (2026-12-11)
- **Decision:** `converted_prior` fits a Normal truncated at zero to the product draws' 5th, 50th and 95th percentiles. A test checks that the prior given to Meridian reproduces each of them within 5%.
- **Replaces:** the 2026-12-10 decision to fit a LogNormal by the same three quantiles (in "Business E's calibrated Meridian fit" above).
- **Reason:** business E's TV draws (0.984, 4.79, 9.21; 195 positive draws, recomputed with v0.10.1's code) lean left on the log scale. The best LogNormal misses one of the three quantiles by 23%. A Gamma misses by 13%, a Weibull by 7.5%, and the truncated Normal by 0.3%.
- **Before any fit relies on it:** one Meridian fit must accept the prior and sample with it, through the planned Meridian workflow or a cloud run.
- **If that fails:** fall back to a LogNormal that matches the median exactly, with both tails reported.
- **Rejected:**
  - a LogNormal at its best fit, flagged beyond a tolerance (it can't meet 5%);
  - a LogNormal matching the median and the 90% log width (both tails 59% off).
- **Where:** [v0.11 plan, phase 1 build plan](fitting_plans/v0.11_plan.md#phase-1-build-plan-2026-12-11-approved), item 3.

### The placebo readout's false-positive check (2026-12-11)
- **Decision:** each placebo window of `placebo_did` is held out in turn as a pseudo-test, with its interval built from the other placebos. Its 90% interval may exclude zero on at most 10% of windows, plus the binomial 2.5% tail for that count. The threshold was fixed before the first run.
- **Validation report:** for each of business E's tests, the number of placebos from space, from time and from space × time (E has only 4 regions).
- **Where:** [v0.11 plan, phase 1 build plan](fitting_plans/v0.11_plan.md#phase-1-build-plan-2026-12-11-approved), item 1.

### A placebo readout that fails its own checks is a readout, not a record (2026-12-14)
- **Finding:** `placebo_did` wrote its false-positive check and its warning under 20 effective placebos into the result, and nothing read them. A readout whose intervals excluded zero too often where there was no test, or that rested on a handful of placebos, was registered like any other and every engine's next fit calibrated on it.
- **Decision:** an analysis whose placebo readout has a problem is returned and not registered, the same way as a single-method result or a read of the wrong window: `registered: null`, a `calibration` note with the reason, and the reason in the summary. A problem is a failed false-positive check, fewer than 20 effective placebos (`placebo_did.MIN_EFFECTIVE`), or either check missing from the result. Neither threshold changed.
- **Reason:** the registry is what calibration and the grades read, so a result kept out of it is kept out of both, without a new field every reader would have to learn. A missing check counts as a problem because a check that wasn't run hasn't passed.
- **Rejected:** registering with a flag for calibration to skip (it would need changes in the registry and calibration modules and every reader would have to honour it); refusing with an error (the estimate and the placebo counts are still worth reading).
- **Not covered:** ~~records already in a registry aren't screened again.~~ *Superseded 2026-12-14:* calibration now screens them (`registry.placebo_problems`, read by `registry.matching`): a stored revision whose placebo readout fails the checks, or lacks one, isn't used, whichever method's estimate was registered; a record entered by hand (no analysis block) stays a manual decision. None of the committed registries holds a placebo readout, and business E's four recorded readouts pass both checks (27 to 35 effective placebos).
- **Where:** `placebo_did.check_problems`, `analysis.placebo_check_note` and `analysis.not_registered_note` (the tool and the command both ask it); `tests/test_placebo_checks.py`.

### A test with no structural spread calibrates, with a note (2026-12-14)
- **Finding:** `registry.calibration_se` reads a missing `structural_sd` as tau = 0, so a registered test without one calibrated on its method's standard error alone. Nothing said so, while the docs and every export describe calibration as `sqrt(se² + tau²)`. `analysis.build_record` leaves the field out when the design had no reliability check, and a hand-registered record has it only if someone wrote it. Business E's four readouts have none.
- **Decision:** the test still calibrates. Each used test without the field adds a note to the fit's calibration record: which test, that it calibrates on its method's standard error alone, and how to add the spread. A recorded 0 gets no note.
- **Reason:** refusing would drop every hand-registered readout and business E's four from calibration; the reader needs to know the precision is overstated, not to lose the test.
- **Rejected:** refusing a record without the field; a default tau (any value would be made up).
- **Where:** `registry.spread_note`, called from `registry.calibration_for`; `tests/test_calibration_inputs.py`.

### A national model's lift row sits at national spend, read from the fit's data (2026-12-14)
- **Finding:** `registry.lift_rows` gives a national model one row whose `x` is the channel's national weekly spend "when given, else the treated geos' total". Only a test ever gave it: `calibrate` never passed `national_x`. So a national PyMC-Marketing fit calibrated from the registry put each lift at the treated regions' spend on a national curve, with no note. Robyn gets the same row but doesn't use `x`.
- **Decision:** for a national PyMC-Marketing model on the lift-row route, the fit reads the channel's national weekly spend from its own data: the rows of each week added, averaged over the channel's last 13 on-air weeks before the test's start date. The calibration record says which spend each row sits at. When the figure can't be read (an empty or unreadable value in the weeks it would use, no week before the test, no spend before the test, or a national figure below the record's treated spend), the test is left out, with a note saying why. A config that asks for calibration and has no other usable test then stops, as it does whenever it finds none (`allow_uncalibrated` is the way past).
- **Reason:** 13 on-air weeks is how a design reads the treated regions' spend (`GeoPanel.on_air_weekly_spend`), so the national figure is the same kind of number as the record's `x`. Weeks from the test's start on are left out because the data there holds the spend with the change. A test without the figure is left out because its row would sit at a level known to be wrong: on a concave curve the first 10,000 of spend returns more than the step from 30,000 to 40,000, so the fit would be pulled the way this change exists to stop. That differs from a record with no structural spread, where the method's se is a real, if optimistic, number.
- **Rejected:**
  - Keeping the treated spend with a note when the figure can't be read. This was my first version; the review argued against it and I agree.
  - The spend the test weeks would have had without the change (the data's test weeks less `delta_x`, as the in-model route does). It is the better figure for a seasonal or flighted channel, but it trusts the record's `delta_x` to equal the realised change, and it is not the kind of figure the record's `x` is. Worth reopening if a national lift-row fit is ever published.
  - Scaling the record's `x` by the treated share (a national file has no regions to take the share from); storing national spend in the record (older records don't have it).
- **Limits:**
  - A test designed with `planned_weekly_spend` records its planned level and the national figure is from history, so the two can differ; the check against the treated spend catches only a national figure below it.
  - The walk back takes 13 on-air weeks however far back they lie, as the design proxy does, so a sparse channel averages old levels.
  - Weeks of an earlier test on the same channel hold changed spend and aren't taken out.
  - A direct call to `registry.calibration_for` with no national figure and no reason still gets the row at the treated spend, with a note; every fit goes through `calibrate`, which always gives one or the other.
- **Where:** `calibrate.national_weekly_spend`, `calibrate.national_levels`, `calibrate.pull_for_fit`; `registry.national_note`, `registry.calibration_for`; `tests/test_calibration_inputs.py`.

### No v0.10.2 for the dropped exclusion: a known issue on the v0.10.1 release page (2026-12-11)
- **Finding:** in v0.10.0 and v0.10.1, re-analysing a record with `analyze_experiment` (default `register=true`) builds the new revision without its `exclude_from_calibration` or `pre_period`. An excluded multi-geo test whose methods don't disagree then calibrates every engine's next fit. Reproduced with both releases' code on a two-geo record.
- **Decision:** no patch release. The v0.10.1 release page lists it as a known issue, with the workaround: `register=false`, or re-add the field after analysing. The fix ships in v0.11, phase 1 item 4.
- **Reason:** the case needs an exclusion added by hand; no tool or CSV column sets one.
- **Rejected:** a v0.10.2 carrying only the carry-forward fix.
- **Where:** `analysis.build_record`; [v0.11 plan, phase 1 item 4](fitting_plans/v0.11_plan.md#phase-1-build-plan-2026-12-11-approved); CHANGELOG [Unreleased], Fixed.

### "Wider" means the larger se passed to calibration (2026-12-11)
- **Decision:** under `differ_in_certainty`, the registered lift is the method with the larger `se`, recorded as `chosen_because: "larger se (differ_in_certainty)"`. On equal se the frequentist method is kept, and `chosen_because` says so (my choice, from the second review of item 3).
- **Clarifies:** the 2026-12-11 rule that such a test calibrates on the wider interval (phase 1 item 2). "Wider" means the larger uncertainty passed to calibration, which uses `sqrt(se² + tau²)`, not the interval's width.
- **Reason:** the two can rank the methods differently. The placebo readout's interval is from null quantiles and CausalPy's from posterior quantiles; neither need be 3.29 se wide. Raised by the review of items 4 and 2. On business E's four readouts both rankings pick the placebo readout, so E is unchanged.
- **Rejected:** ranking by interval width (the first build).
- **Where:** `analysis.build_record`; [v0.11 plan, phase 1 item 2](fitting_plans/v0.11_plan.md#phase-1-build-plan-2026-12-11-approved).

### The converted prior's family is explicit and recorded (2026-12-11)
- **Decision:** a fit config's `converted_prior_family` chooses the converted prior: `"truncated_normal"` (the default), `"lognormal"` (v0.10's, kept to reproduce its exports) or `"lognormal_median"` (the decided fallback). Every export records the family it used, and each prior's fitted quantiles beside the draws'.
- **Reason:** business E's committed `meridian_calibrated.json` now builds a truncated Normal, while its committed export used a LogNormal. The export keeps its LogNormal and isn't rewritten; the config isn't changed either.
- **Beyond the tolerance (my choice, pending review):** a truncated Normal that misses a quantile by more than 5% is refused with the reason, naming the fallback. It is never used beyond the tolerance.
- **Where:** `converted_prior.convert`, `calibrate._pull_converted`, `meridian_export.roi_prior_components`; CHANGELOG [Unreleased], Changed.

### Meridian's holdout scaling: measure before raising it upstream (2026-12-11)
- **Decision:** I don't file an issue with google/meridian about the KPI scaling that includes held-out observations. Phase 1 item 5 first measures how much Meridian's holdout accuracy (R², MAPE) differs between the in-model holdout and the train-only fit on businesses D and E. If the difference is material, I draft a short comment for google/meridian#1233 with those numbers, proposing an opt-in "scale on training data only" setting.
- **Reason:** google/meridian#1233 (holdout leakage through AKS knot selection) was closed as not a bug. In it, Meridian's support team said the pre-modelling KPI transformation is computed on the full data, holdout included, and that its impact is usually minimal. A new issue without numbers would most likely be closed the same way. Meridian's holdout guide says the held-out KPI doesn't affect the likelihood or posterior, which the scaling contradicts; that is the point a comment would make.
- **Rejected:** filing the drafted issue now.
- **Where:** [v0.11 plan, phase 1 item 5](fitting_plans/v0.11_plan.md#phase-1-build-plan-2026-12-11-approved). The revised draft is kept outside the repository, unfiled.

### The converted prior's default is fallback (c) after the truncated Normal diverged (2026-12-11)
- **Finding:** the one required Meridian fit with the truncated Normal (business E, GitHub run 48840477424, Meridian 2.2.2) accepted the prior and sampled, but fails the shared convergence standard: 156 of 4,000 transitions divergent (3.9%, FAIL), max R-hat 1.036 on `gamma_c` (REVIEW). TV's ROI came out at 8.06 (chains 8.03 to 8.09). The likely cause is the hard bound at zero, where this prior puts weight.
- **One more family, tried once:** a Gamma fitted to the same three quantiles at its best worst case misses by 13.4% (shape 2.56, scale 1.86), beyond the 5% tolerance, so it gets no Meridian run.
- **Decision:** `converted_prior_family` defaults to `"lognormal_median"`: fallback (c), a LogNormal matching the draws' median exactly and their 90% log width. On E's TV both tails miss by 59% (prior 1.57, 4.79, 14.66 against draws 0.98, 4.79, 9.21), and the export records both. `"truncated_normal"` stays available by name, and is still refused beyond 5%.
- **Clarifies:** the 2026-12-11 fallback ("a LogNormal that matches the median exactly, with both tails reported") is the plan's option (c) as built: median and 90% log width. The rejected "LogNormal matching the median and the 90% log width" in that entry was rejected as the main prior, not as the fallback.
- **Before item 3 closes:** one Meridian fit with (c) on E, judged on the same standard beside the truncated Normal's run and the committed LogNormal fit. *Done:* see the next entry.
- **Where:** `converted_prior.DEFAULT_FAMILY`, `calibrate._pull_converted`; [v0.11 plan, phase 1 item 3](fitting_plans/v0.11_plan.md#phase-1-build-plan-2026-12-11-approved).

### A converted prior lists its channel as calibrated (2026-12-11)
- **Finding:** Meridian's converted route hands Meridian a plain ROI prior, so the model holds no calibration outputs, and the export's `calibration.channels` was empty. Business E's calibrated fit said TV was "Not calibrated".
- **Decision:** `calibrate.stamp` adds each converted channel that the engine's own block doesn't list, keeping the engine's entries, including other channels' lift tests. The loader does the same for exports written before, so E's committed export, which isn't rewritten, now lists TV with a note that it is a sensitivity.
- **The prior's quantiles come from its parameters,** never from the record: v0.10 records stored the product draws' quantiles under `prior.q05_q50_q95`. E's TV shows median 4.09 (90% 1.15 to 14.61), its LogNormal's, not the draws' 4.79. The first build showed 4.79; the review caught it.
- **Where:** `calibrate.converted_channels`, `calibrate.with_converted`, `calibrate.stamp`, `MMMResults.load`, `MMMResults._calibration_for`, the dashboard's calibration card (`app.js`).

### Item 3 closes: Meridian's prior-based calibration fails on business E whatever the prior's shape (2026-12-11)
- **Finding:** Meridian's prior-based calibration on business E fails the convergence standard regardless of prior shape. The fallback (c) fit (GitHub run 48850764190, Meridian 2.2.2) had 27 divergent transitions (0.7%, REVIEW) and max R-hat 1.070 on `gamma_c` (FAIL). The truncated Normal's run failed on divergences (3.9%) and the committed LogNormal fit on R-hat (1.057); the uncalibrated fit is REVIEW (10 divergences, R-hat 1.038). TV's ROI stays at 8.06–8.24 in every calibrated fit, against a true direct 1.36 and switch-off 3.34.
- **Decision:** item 3 is closed. (c) stays the default family, and a converted-prior fit stays a labelled sensitivity, never the main calibration. This is the motivation for phase 2: the experiment enters hb and PyMC-Marketing as a likelihood on the model's own prediction of the test.
- **Not done:** another prior family or sampler setting for Meridian. Nothing was retuned after seeing these fits.
- **Where:** [v0.11 plan, item 3](fitting_plans/v0.11_plan.md#phase-1-build-plan-2026-12-11-approved); [experiments learnings](learnings/experiments.md#a-prior-that-matches-the-quantiles-can-still-break-the-sampler).

### hb simulates each test inside the model (2026-12-11)
- **Decision:** with `"calibration_method": "experiment_likelihood"`, each registered one-channel test reaches hb as an `experiment_calibration` entry, not as lift-test rows. The model predicts the test's lift as the channel's effect (and any declared synergy with it) with the data's spend, less the same with the test's weekly `delta_x` undone in its weeks. The prediction covers the treated geos and the measured weeks, through the fit's own adstock and curve, and is observed against the measured lift with `sqrt(se² + tau²)`. The export reports each test's measured lift beside the fit's predicted median and interval (`calibration.experiments`).
- **The data's spend is the spend with the change:** a test inside the data's weeks is already in its spend, so the model undoes the change rather than adding it. The test and its cool-down must lie inside the data (business D's test panel appends them).
- **A test overlapping the holdout is refused by default:** its readout measured the outcome in held-out weeks, so it would leak them into the fit. `"experiment_holdout_overlap": true` lets it in, and the export then marks the holdout as not clean (`health.holdout_leak`, shown wherever holdout figures appear). The same rule applies to PyMC-Marketing's in-model experiment (built, next entry).
- **Not built:** a channel with creative columns (the change can't be split across creatives without an assumption), and a geo missing from the data. Both stop the fit with the reason.
- **Rejected:** keeping lift-test rows for go-darks. They read the curve at the tested spend, without the carryover over the measured weeks, which is the error phase 2 removes.
- **Where:** `hb_export.parse_experiment_calibration`, `experiment_arrays`, `experiment_lift`, `experiment_record`; `registry.experiment_test`; `calibrate.pull` ([v0.11 plan, phase 2](fitting_plans/v0.11_plan.md#phase-2-experiments-as-an-in-model-likelihood)). The parser now lives in `experiment_config` (see the next entry).

### PyMC-Marketing simulates each test inside the model too (2026-12-11)
- **Decision:** PyMC-Marketing takes the same switch (`"calibration_method": "experiment_likelihood"`) and the same `experiment_calibration` list as hb. Its built-in lift calibration reads the curve at the tested spend level for the whole series and ignores when the test ran, so I don't use it for these tests. Instead, the model's `channel_contribution` graph is cloned with `channel_data` replaced by the data less `delta_x` in the test weeks. The prediction is the difference, summed over the treated geos and the measured weeks only, in outcome units, and it is observed against the measured lift. The adstock, saturation, scaling and geo structure are the fit's own. The export reports the measured lift beside the fit's predicted median and interval, and lists the channel as calibrated.
- **The same holdout rule as hb:** a test whose measured weeks overlap the holdout is refused unless `"experiment_holdout_overlap": true`, and then `health.holdout_leak` is set. PyMC-Marketing scores the holdout with a second fit on the training weeks. That fit can't simulate a test whose weeks reach the holdout, so it leaves such a test out, while the exported fit on every week keeps it. The mark is conservative for PyMC-Marketing: its holdout figures come from the fit without the test.
- **Shared config in its own module:** `experiment_config` holds the experiment and lift-test config parsers, the calibration record and the true/false flag, with no engine imports. `health_rules.fit_checks` holds the goodness-of-fit check (its 20% MAPE threshold unchanged). hb imports nothing from `pymc_export`, so it doesn't depend on PyMC-Marketing's environment; a test checks this in a fresh interpreter.
- **Rejected:** PyMC-Marketing's `add_lift_test_measurements` for go-darks and timed tests (the timing gap above), and scaling a whole-series contribution by the test's share of weeks (it ignores carryover into and out of the window).
- **Where:** `pymc_export.add_experiment_likelihoods`, `experiments_in_holdout`, `experiment_record`, `fit`; `experiment_config`; `calibrate.pull` and `registry` route `pymc` like `hb`.

### Planted checks sample at each engine's product default, and hb's default is 0.95 (2026-12-11)
- **Decision:** the planted checks sample at each engine's product default `target_accept`, 0.95 for both engines. hb's code default changes from 0.9 to 0.95 to match every shipped hb config (businesses C, D and E, and the sample dataset). PyMC-Marketing's default is set explicitly to 0.95, the value PyMC-Marketing 1.5 already applies when a config gives none and the value of every shipped PyMC-Marketing config; the example config moves from 0.9 to 0.95. A test checks that each code default equals its sample config, and that every example and sample config that sets `target_accept` uses its engine's default.
- **Why:** the planted checks had copied 0.9 from hb's code default instead of the value the product actually ships with, so they tested settings no real fit uses. I decided this before any rerun and before any fit on the seed-15 scenario, from the configs, not from the checks' outcomes.
- **Records kept:** hb's seed-14 planted result stays on record as the 0.9 run; its check keeps 0.9 so it reproduces it. PyMC-Marketing's seed-14 run at 0.9 (failed on convergence, so not judged) stays on record, and the check reruns at 0.95 as a separately labelled second run under the same written criteria. The seed-15 check runs both engines at 0.95.
- **One exception kept:** the generator's recovery-seed configs (`write_dataset` with no sampling given, `generate_hb_data.py`) stay at 0.9. Raising them would change the generated recovery configs, a data change, for no gain to the planted checks. The sampler-defaults test pins it as a named exception, so a change to it is seen and decided.
- **Rejected:** tuning `target_accept` to a check's outcome. If divergences stay above 1% at 0.95, I don't tune further; the remedy is a reparameterization (v0.12), with a limitations row until then.
- **Where:** `hb_export.DEFAULT_TARGET_ACCEPT`, `pymc_export.DEFAULT_TARGET_ACCEPT` (applied in `_sample`), `examples/pymc_config.example.json`, `tests/test_sampler_defaults.py`; the planted checks `tests/test_hb_experiment_fit.py`, `test_pymc_experiment_fit.py` and `test_experiment_confounded_fit.py`.

### Phase 2's refits: five additions to the criteria, fixed before the baseline (2026-12-11)
- **Decision:** five additions to the phase 2 criteria (fixed 2026-12-11), written before any baseline prediction is computed and before any refit:
  1. **"Converges worse"** means a worse status on the shared standard than the comparison arm (PASS < REVIEW < FAIL). E's before fits are both REVIEW, so a calibrated REVIEW is judged and a FAIL isn't.
  2. **The ROI thresholds use medians read from the draws**, not the exports' point ROIs (means). The baseline step computes both and reports both; the medians are the thresholds.
  3. **The calibrated configs are new files** (`hb_likelihood.json`, `pymc_likelihood.json`): the before configs plus `"experiments": "auto"` and `"calibration_method": "experiment_likelihood"`. The existing `*_calibrated.json` (the lift-row route) stay as they are.
  4. **Today's code must read the old fits the same way.** E's before fits were made with rapid_mmm 0.9.0 and can't be rerun bit for bit (2 cores). Before the baseline, both saved fits are re-exported with today's code; the ROI medians must match the committed exports to rel 1e-9, or I stop.
  5. **D's design must meet v0.10's sizing bar under the true lift** as well as under each engine; if it can't, I stop before simulating anything.
- **Also fixed:** E's record (revision 3) has no `structural_sd`, so the likelihood's sigma is the se alone (100,597); adding a tau now would change the readout. The se is about 57% of the true lift, so "small move" or "not helping" on E is a legitimate result; the criteria don't change whatever happens. The baseline file records no saved-model path or absolute local path, and its test checks that.
- **Where:** [v0.11 plan, phase 2](fitting_plans/v0.11_plan.md#phase-2-experiments-as-an-in-model-likelihood).
- **Judging script (2026-12-12):** `scripts/phase2_judge.py` was written and tested while the refits ran, before either landed. It was committed after them, in 4ea9586. The criteria it applies were committed in e050bce, before any refit started. A test checks that its rule text matches the plan's table word for word.

### Business D has no detectable heavy-up; its phase 2 refits are skipped (2026-12-12)
- **Decision:** I record business D as "no detectable design: a heavy-up on a saturated channel can't be measured at realistic spend". D's refits are skipped, and phase 2's results rest on business E.
- **Why:** addition 5 stops the work when no design meets v0.10's bar (assurance at least 0.80 and a false positive rate of at most 0.05) under the true lift and under each engine. I sized TV heavy-ups under every lever the design tool supports: flight, size up to the 0.40 per-dollar condition, geo split, number of treated geos, cool-down, and several flights. The best reached 0.12 under the truth and 0.43 under any engine. The table is in the plan.
- **Rejected:** relaxing the bar or the per-dollar condition (either would change criteria fixed before the work); a go-dark (it repeats E's test type, and its per-dollar lift sits near TV's ROI, so it can't tell lift ÷ spend from the likelihood); changing D's data or the generator's noise.
- **Where:** [v0.11 plan, D result](fitting_plans/v0.11_plan.md#d-result-no-detectable-design-2026-12-12); `scripts/business_d_heavyup_sizing.py` writes `data/business_d/heavyup_sizing.json`, and `tests/test_business_d_heavyup_sizing.py` holds the plan's table to it.

### A calibrated fit that finds no usable test stops, with one rule for every engine (2026-12-11)
- **Decision:** a config that asks for calibration (a `calibration_method`, or `"experiments"` set in the config) and finds no usable registered test stops with an error that names the folder it looked in, how it chose that folder, and each test's reason for not being used. `"allow_uncalibrated": true` lets it run uncalibrated, with a note in the export. The rule is the same for hb, PyMC-Marketing and Meridian: Meridian's earlier empty-registry stop, and its stop when no test converts, now go through it and honour the same opt-in. Each run record names the registry folder read (`calibration_registry`).
- **Why:** with `"experiments": "auto"` the registry is read beside the output folder. While setting up business E's phase 2 refits, a pull into `results/` found no registry, and hb and PyMC-Marketing would have fitted uncalibrated with nothing said. I caught it before starting the fits.
- **Rejected:** stopping every config with an empty registry. A config without `"experiments"` searches by default but doesn't ask for calibration, so finding nothing there stays quiet.
- **Where:** `calibrate.pull`, `calibrate.calibration_requested`, `history.build_record`; `tests/test_calibration_required.py`.

### Roadmap after phase 2: report in v0.11, a pilot in v0.11.x, a freeze after v0.12 (2026-12-12)
- **Decision:**
  - **v0.11** ships the client report's stages 1a and 1b, then releases.
  - **v0.11.x:** a local real-client pilot, with an anonymised case study
    only. Beside it: an input parity check, backtesting, a data onboarding
    tool, an agent evaluation suite and a weekly canary against the latest
    engines.
  - **v0.12, in order:**
    1. the driver export with a baseline and demand module;
    2. `advise` as the confidence gate in front of every recommendation;
    3. one-click install, a guided fit and the commands;
    4. consensus across engines;
    5. the report's PowerPoint;
    6. the dashboard merged into the report's HTML, retiring the old one
       only at parity (added 2026-12-12; before v0.11's release the
       dashboard is brought up to v0.11);
    7. brand to demand;
    8. GeoX integration (its place in the order isn't set).
  - **Then a feature freeze** until the pilot has run. The forecast and
    the interactive planner are deferred until after it, and phases 3
    and 4 come after the freeze.
- **Reason:** a failure-mode review on 2026-12-12. The freeze holds new
  features until the pilot has run on real data.
- **Where:** [v0.11 plan: Order, v0.11.x, roadmap](fitting_plans/v0.11_plan.md#order);
  [report plan, stages](design/report_plan.md#10-stages).

## Client report

The plan is [design/report_plan.md](design/report_plan.md). The look and
the slide order follow [design/report_reference.html](design/report_reference.html).

### The plan's five decisions (2026-12-11)
- **Decision:**
  1. Where the reference's wording breaks a report rule (five places, listed in the plan), the rule wins.
  2. Stage 2's driver export gives weekly means with 90% bands. It keeps draws only for yearly totals, and adds a residual step so the year-on-year bars sum exactly.
  3. If price can't be told apart from trend, the slide says so as a finding, with no number and no illustrative values.
  4. Inter is vendored from the official rsms/inter release, with its OFL licence beside the fonts and checksums recorded.
  5. Stage 1 lands as two commits: 1a (the slide model, the business section, HTML and PDF), then 1b (the appendix and the scenario engine).
- **Where:** [the plan](design/report_plan.md); `scripts/vendor_inter.py`; `src/rapid_mmm/report/fonts/` (`SHA256SUMS`, `OFL.txt`); [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md).

### One slide model, one layout, two renderers (2026-12-11)
- **Decision:** `business.py` builds a list of typed slides. Every word and number on them is a finished string from `fmt`. Each chart keeps its kind (`chart`) and its series in the slide data, so stage 3 can build native PowerPoint charts from the model. `draw.py` lays each slide out once, as rectangles, lines and text measured with Inter's own metrics. `html.py` (inline SVG) and `pdf.py` (reportlab) draw those same primitives.
- **Reason:** a number can't differ between formats when both draw the same strings; a test checks it on business E.
- **Rejected:**
  - HTML printed to PDF by a headless browser: it needs a browser in CI, and its text measure differs from the PDF's.
  - Matplotlib charts: images, not editable charts.
  - A separate template per format.
- **Where:** `src/rapid_mmm/report/`; `tests/test_report.py`.

### reportlab and pypdf only in the `report` extra (2026-12-11)
- **Decision:** the report needs `pip install rapid-mmm[report]`: reportlab, pypdf, fontTools and pandas. The core install and the MCP server don't import them. CI installs `.[dev,report]` and sets `REQUIRE_REPORT=1`, so the report tests can't skip there. `uv lock` resolves every extra, the declared conflicts included.
- **Where:** `pyproject.toml`; `.github/workflows/tests.yml`.

### Years that aren't whole calendar years become labelled 52-week years (2026-12-11)
- **Decision:** when any calendar year in the weekly data has fewer than 52 weeks, the context and investment slides compare 52-week years. These are counted back from the last week; the leftover weeks at the start are dropped.
- **Labels:**
  - headlines say "the 52 weeks to 22 Jun 2026";
  - axes and table columns say "To 22 Jun 2026";
  - a footnote names each period.
- **Reason:** business C runs July to June, so its calendar 2024 has 26 weeks; comparing it with a full year would show growth that isn't there.
- **Where:** `business._years`, `_yshort`, `_ynote`.

### A model's middle value beyond the returns chart's edge is written beside it (2026-12-11)
- **Decision:** the channel-returns axis stays at 0–10, as in the reference. A range beyond the edge is cut there, as before. A middle value beyond the edge is drawn at the edge with its value beside it: business E's CRM 31.4, business D's paid search 15.2–18.2 across its three models.
- **Rejected:** widening the axis to fit the largest value. On business E that is 0–40, which squeezes every other channel into the first quarter.
- **Where:** `business.returns`, `draw.draw_returns`.

### Business constraints and engine-agreement thresholds for the scenarios (2026-12-12)
- **Decision:** the constraint format in [report plan 5a](design/report_plan.md#5a-business-constraints-stage-1b-format-approved-2026-12-12), with five rules:
  1. **Funnel:** three groups (brand, mid, performance) mapped from funnel tags (`funnel_groups`), each with optional share bounds (`group_shares`). Each channel's spend is divided by its historical funnel shares; the models don't measure the split, and this is labelled wherever the split appears.
  2. **Vendor minimums are keyed by media column.** A vendor missing from that column stops the build, which lists the column's vendors.
  3. **Locked spend counts inside each preset's total.** The slide states the effective change on unlocked spend. If the unlocked channels can't absorb the change within their bounds, the scenario stops and names the conflict.
  4. **Currency bounds override the preset's multipliers.** A bound beyond the observed spend range is flagged as extrapolation. A scenario stops only when the constraints are truly infeasible, and the slide names the conflict.
  5. **Engine agreement on the allocation ([5b](design/report_plan.md#5b-do-the-engines-agree-on-the-allocation-appendix-slide-stage-1b)):** a channel is on hold when its spend is within ±5% of current spend. Two engines' sizes agree when they are within a factor of 1.5. These were fixed before any engine's optimum was computed.
  6. **Region totals** use each channel's historical regional split from the weekly data, an assumption labelled like the funnel split. A plan moves a channel's national spend and doesn't move money between regions within a channel.
  7. **Plans are solved exactly** (approved 2026-12-12). An LP runs on the pieces of the pooled curves that the greedy step would take; it is exact on concave curves. The greedy step alone gave a wrong answer under regional and funnel limits: on business E, relaxing the Atlantic minimum lowered revenue by about 292k a year, which can't happen at a true optimum. The greedy step remains only for curves that aren't concave on their band, or for engines with synergy terms. scipy joins the `report` extra.
  8. **A constraint can widen a preset's band.** A currency bound overrides the multipliers, and a lock can sit outside the band (business E's out of home is locked at 0.53×, under the 0.7× floor). Removing such a constraint lowers revenue, so the slide says it "widens the band" and shows what it adds, never a negative cost.
- **Rejected:**
  - two funnel groups with Mid forced to one side (Mid is the largest tag in most of business E's channels);
  - region totals scored by hb alone (the constrained plan would no longer be the pooled one);
  - the greedy step under linear constraints (above);
  - vendor minimums keyed by model channel (vendors sit on media columns);
  - applying a preset's change to unlocked spend only;
  - intersecting currency bounds with the multipliers.
- **Where:** `src/rapid_mmm/report/scenarios.py` (stage 1b).

### Region pages are capped; the other regions share one summary table (2026-12-13)
- **Decision:** the run file's `region_pages` largest regions by revenue (default 6) get a results page and a scenario page. Every other region is a row in one summary table (revenue, media share, revenue per $1, each scenario's revenue change), so each region appears exactly once. 0 puts every region in the table; anything but a whole number of 0 or more stops the load.
  - Regions with pages keep the export's order, as the reference has them; the table runs largest first.
  - A table of more than 14 regions continues on a second slide.
  - Slide 13 lists at most the 4 largest regions with pages (what fits under its cards with ranges) and a footnote says where the rest are. With all 18 of business D's regions it ran into the footer.
- **Rejected:** one page pair per region with no cap (business D had 36 region slides); a "rest of the country" row on slide 13 (the regions' scenario changes are medians and don't add).
- **Where:** `report.data.Inputs.region_pages`, `report.appendix.region_split` and `_other_regions`; `tests/test_report_regions.py`.

### Business slides' tables keep 13 px or more; slide 13's cards follow the reference's sizes (2026-12-13)
- **Decision:** on a business slide, no table text goes below 13 px (headers and ranges included). Slide 13's region table is 15 px with 13 px ranges, as in the reference. To make room, the scenario cards take the reference's sizes: 24 px figures, 12 px labels and ranges, 13 px model names and a tighter header. Each figure column is as wide as its label and range need. The biggest moves always run down two columns, and a flag that doesn't fit beside its move goes under it. The table sits 14 px under the cards with the reference's tighter header row. Appendix tables may still shrink to 10 px.
- **Rejected:** fewer regions on slide 13 (four is what the reference shows; *changed 2026-12-29:* [fewer when four don't fit](#the-scenarios-give-each-grades-quarterly-limit-2026-12-29)); a shorter flag text such as "beyond data" (it would change the wording on every slide that uses the flag); dropping the model-by-model line from the cards (it is the cards' agreement evidence).
- **Where:** `report.draw_appendix` (`BUSINESS_MIN_TEXT`, `table(min_text=, compact=)`, `_card`, `_kpi_widths`, `_moves`); `tests/test_report.py::test_no_table_text_on_a_business_slide_is_below_13px`.

### Business E's run uses the calibrated PyMC-Marketing fit (2026-12-12)
- **Decision:** business E's run file and grading manifest name `pymc_likelihood` (calibrated in-model by the TV go-dark; OLV, search and social set aside) in place of `pymc_fit` (registry calibration switched off). The run's `config` is `configs/pymc_likelihood.json`. Grades were rerun with `scripts/grade_businesses.py business_e`.
- **Why:** the published page should show calibration where a fit has it, and `pymc_likelihood` samples better on the shared standard (R-hat 1.0103 and no divergences, against 1.0146 and one). Both are REVIEW.
- **Rejected:** keeping both fits. Two fits of one engine would double that engine's weight in the pooled scenarios and the agreement check.
- **Effect:** TV's headline grade rises from D to C (agreement: HB and PyMC-Marketing now agree, Meridian is the outlier). Thirty-three slides of E's report change in wording or numbers; E's snapshot was re-recorded after an eye check. The round-1 validation record (`grades_validation.json`) is kept as it was; a new dated record (`grades_validation_2026-12-12.json`, for D and E, since the criteria pool them) holds the regrade: C/D coverage of the true direct ROI unchanged at 36 of 51, of the true switch-off ROI 23 → 22 of 51 (the calibrated fit's search interval, 0.26–5.20, just misses search's true 5.22). `test_committed_validation_covers_switch_off_from_truth` reads the dated record (an expectation change I approved).
- **Where:** `data/business_e/report.json`, `data/business_e/grading.json`, `data/business_e/grades.json`, `tests/data/report/business_e.json`.

### A page for fits on different data: shown, never compared (2026-12-12)
- **Decision:** when a page's models recorded different data fingerprints (`compare.data_files`), the dashboard builds without a comparison (no Compare tab) and the overview names which models used which file. `compare_models` still refuses such models.
- **Why:** `--run` must read any run file the report reads. Business D's run pairs Meridian on its region-masked `meridian_weekly.csv` with hb and PyMC-Marketing on `weekly.csv`, and the page stopped on the comparison's error.
- **Rejected:** letting the comparison run across data files (its verdicts and optimiser would compare unlike fits); refusing the run with a message (the report already accepts it, so the page would be the only place it fails).
- **Where:** `compare.data_files`, `dashboard._build_payload` and `not_compared_text`, the overview's "Not compared" note; test `test_a_run_with_fits_on_different_data_builds_without_a_comparison`.
- *Superseded 2026-12-13 for the note's wording* by the next entry: the note no longer names files.

### The "Not compared" note says what differs, never file names (2026-12-13)
- **Decision:** the note names the extra weeks one group of fits left out when every model's export records its left-out weeks (Meridian's `health.masked_geo_weeks`, hb's `notes.plan_options.excluded_geo_weeks`) and one group's weeks contain the other's. Otherwise it says only "The models were fitted on different data", pointing to the run file's data note when there is one. It never names a data file.
- **Why:** the live check of v0.11.0 found file names (`weekly.csv`, `meridian_weekly.csv`) on a client page. On business D the files differ in their columns (Meridian's adds anomaly indicators and population), which no export records, and PyMC-Marketing's export doesn't record the weeks it left out, so D's note is the plain one and the data note carries the detail.
- **Rejected:** inferring the difference from what one model records (unknown isn't "none left out"); reading the data files from the dashboard (design note [pooled fits' data fingerprint](design/pooled_fits_data_fingerprint.md)); naming the masked weeks as the reason the files differ (on D they aren't).
- **Where:** `dashboard.left_out_weeks`, `dashboard.not_compared_text`; tests in `tests/test_dashboard_header.py`.
- *2026-12-30:* PyMC-Marketing's export records its left-out weeks from 0.12.4, and `left_out_weeks` has moved to `evidence.py` ([decision](#where-only-one-side-left-weeks-out-the-comparison-says-so-2026-12-30)).

### Set-aside reasons and R-hat digits on client pages (2026-12-12)
- **Decision:** a set-aside test's reason on the dashboard is the register's (`report.appendix.register_entries`, A15's wording), never the export's `calibration_experiments.notes`; a test the run's registry doesn't hold gets "Set aside in the registry before calibration." alone. R-hat is printed by one function (`health_rules.rhat_text`): 3 decimals, more only when 3 would round onto a threshold the value is above.
- **Why:** export notes are the analyst's record and can cite the answer key (business E's named `test_truth.json` and "the generator's true lift"); "1.010" beside REVIEW reads as a pass.
- **Rejected:** editing the exports' notes (historical exports stay as they are); always printing 4 decimals (noise on every other value).
- **Where:** `dashboard.calibration_payload`, `health_rules.rhat_text`, the report's A17; tests `test_no_page_mentions_the_answer_key`, `test_no_slide_mentions_the_answer_key`, `test_rhat_text_never_prints_a_threshold_it_is_above`.

### One agreement wording for the cross-check slide and the dashboard (2026-12-12)
- **Decision:** a disagreement with one model apart (grading's "outlier", or `channel_verdict`'s "disagree" with an `outlier`) is named: "Meridian sits apart from the other models on TV", tag "Meridian apart". Slide 11's tags and headline, and the dashboard's Channels and Compare tab sentences, all take their words from `compare.named_verdict`, `agreement_tag` and `agreement_clause`, which raise on a verdict they have no words for. An outlier the run doesn't hold reads "diverge". The footnote names "one model apart" only on slides that use it.
- **Why:** slide 11 let "outlier" fall through to "not compared" and called E's and D's TV too wide to compare, and the dashboard said "they disagree on TV", while E's grade names Meridian as the outlier. The page and the report read the same verdict (`channel_verdict`), so they should say the same thing.
- **Rejected:** a separate wording per place (how the contradiction arose); "not compared" as a fallback for unknown verdicts (it hid the new verdict).
- **Effect:** slide 11 of D's and E's reports (snapshots re-recorded, D's with my approval); sample A's Compare sentence now names PyMC as TV's outlier, and `test_takeaways`' expectation changed to match. The grades' reason, the comparison's detailed summary and A7b are plan item 7.
- **Where:** `compare.named_verdict`, `agreement_tag`, `agreement_clause`; `report.business.diverge`; `dashboard.takeaways`; tests `test_the_cross_check_names_an_outlier_engine_as_its_grade_does`, `test_an_outlier_with_nothing_agreeing_ends_on_the_test`, `test_an_outlier_the_run_doesnt_hold_reads_diverge`, `test_channels_tab_names_the_outlier_as_the_cross_check_slide_does`, `test_every_agreement_verdict_has_wording`.

### A synthetic business is labelled from its run file; pages link by relative paths (2026-12-12)
- **Decision:** a run file with `"synthetic": true` and an https `"case_study"` link opens the dashboard's Overview with "Synthetic business: the true returns are known. The case study shows where these models are wrong." and the link. Without the flag there is no note. Business E's run file links to `docs/case-study.md` on GitHub. `--link TEXT HREF` adds links under the subtitle; the published sample page links to `business-e/`.
- **Why:** E's public page shows grades a reader could take for a real business's; the note says the answers are known and where the models are wrong. A relative href resolves under the Pages project folder (`/rapid-mmm/business-e/`); `/business-e/` would go to the domain's root.
- **Rejected:** labelling by the business's name or the footer note (a real client's run could match either); a flag without a link (the note promises the case study); a link to the repository's relative path (the Pages site doesn't serve `docs/`).
- **Where:** `dashboard.synthetic_flag`, `SYNTHETIC_NOTE`, `page_links`, `build(links=)`, `--link`; `app.js` `syntheticNotice` and the header's `links`; tests `test_only_a_run_marked_synthetic_opens_with_the_synthetic_note`, `test_a_synthetic_flag_needs_an_https_case_study_link`, `test_the_published_sample_page_links_to_business_e`, `test_a_link_href_is_relative_or_https`.

### The dashboard's evidence wording: standard, calibration, holdout, register, grades (2026-12-13)
- **Decision:** fixes 2 to 6 of the dashboard step, each worded in Python and shown as text on screen or in chart labels, never only on hover:
  - **R-hat line:** quotes `health_rules`' thresholds.
  - **Calibration:** each channel says "calibrated by <test id>, in-model / as a prior / in model selection", "refused: no usable test" (with the set-aside reason), "not calibrated", or "not calibrated (calibration off for this fit)" when the fit ran with registry calibration switched off and calibrated nothing.
  - **Holdout:** "holdout not clean" sits beside every ROI and fit figure of a leaky model, chart labels included.
  - **Register:** the Experiments tab uses the report's own A15 rows (`report.appendix.register_entries`).
  - **Grades:** every ROI point carries the channel's ROI grade, and every mROI point and curve its curve grade, or "not graded". The words come from `build_payload` alone: app.js has no fallback, since nothing else feeds the page.
  - **Truth files:** "truth" must be a whole word of a path's name, one rule (`report.data.is_truth_path`) for the report and the dashboard, judged only on what the run file names below its own folder.
  - **Health text:** the health tab's warnings, check messages and notes carry the run file's channel labels (`health_text`, beside the tools' unchanged health block).
- **Rejected:**
  - one grade per model, where the plan says the channel's grade, as the report uses;
  - "not graded" as one line per tab, where the earlier call was a tag beside each number;
  - showing the record's own set-aside reason in the register, where A15 gives the readout-check reasons and the record's reason is in the calibration table;
  - matching "truth" anywhere in a path, which refused `truthful-brand`.
- **Where:** `rapid_mmm.dashboard` (`rhat_line`, `calibration_payload`, `grades_payload`, `register_payload`), `dashboard_assets/app.js`, `report/appendix.py` (`register_entries`), `report/data.py` (`is_truth_path`, `refuse_truth`), `results.MMMResults.calibration_experiments`; `tests/test_dashboard_evidence.py`.

### The dashboard reads a run file and leaves out failed models (2026-12-13)
- **Decision:** the dashboard's grades, registry and readout checks come in through `--run report.json`, read by the report's reader, which refuses truth files. Models take the report's engine names; a second fit of one engine adds what its key says, as in "Meridian (calibrated)". A model failing the shared health standard (`apply_standard`) is taken out before the page's data is built. It is named with its failing checks in an overview notice and a health-tab card, never with a result. When every model fails, the page is the health tab alone, matching the report's A17.
- **Rejected:** three separate flags for grades, registry and readout checks (three ways to point at the wrong business, and none of them refusing truth files); keeping failed models with a badge (the v0.10 behaviour: a "Not reliable" model drove every number).
- **Where:** `rapid_mmm.dashboard` (`load_run`, `model_status`, `failed_model`, `build_payload`), `dashboard_assets/app.js` (`failedNotice`, `renderHealth`, `HEALTH_ONLY`); `tests/test_dashboard_health.py`.

### A5 shows a table past four regions (2026-12-13)
- **Decision:** A5 (revenue by year per region) keeps one panel of yearly bars per region, in one row, up to four regions, as in the reference. With more regions it is a table of the same figures: each year's revenue and the year-on-year changes, coloured by the latest change.
- **Rejected:** a grid of small panels (business D's 52-week year labels, such as "To 25 Dec 2023", are wider than the bar spacing at five or more panels across); clamping the bar width at zero (the slide would still show no data).
- **Where:** `report.appendix.regions_overview` (`PANEL_REGIONS`); `tests/test_report.py::test_no_svg_shape_has_a_negative_size`.

### Business D's report uses the fits its grades use (2026-12-11)
- **Decision:** D's run file names `hb_plan`, `pymc_plan` and `meridian_plan_11c`, the exports `grades.json` grades. It doesn't name the older `*_fit` exports, which all fail the shared health standard.
- **Also:** the "no model passes" report (a cover and one notice, with no return, ratio or percentage anywhere) is tested on its own fixture: a copy of business E, without its truth file, with every export's max R-hat set to 1.20.
- **Where:** `data/business_d/report.json`; `tests/test_report.py::e_all_fail`.

### Publishing to PyPI from a GitHub release (2026-12-13)
- **Decision:** a published GitHub release runs `publish.yml`, which uses PyPI trusted publishing (no API token). It builds, checks that the tag minus its leading "v" equals the version inside the built wheel and sdist before anything is uploaded, smoke-tests the wheel on Linux and Windows, publishes to TestPyPI, installs from there and smoke-tests again, and only then publishes to PyPI through the `pypi` environment, which waits for my approval and accepts `v*` tags only. Actions are pinned at the versions the other workflows use; the publish action stays `pypa/gh-action-pypi-publish@release/v1`.
- **Rejected:** API tokens in repository secrets; a push or tag trigger (a tag alone would publish without a release page).
- **Where:** `.github/workflows/publish.yml`; `tests/test_publish_workflow.py`; `scripts/smoke_wheel.py`.

### Backtesting: a single 13-week holdout, graded (2026-12-13)
- **Decision:** the last 13 weeks are held out once and the grades' predictive check reads them under the approved rule as written; rolling origin comes later as an ungraded stability view; WMAPE is judged at the national level first; the 1.5× WMAPE rule stays until the first results are read.
- **Rejected for now:** 26 weeks (takes 21% of business E's revenue and its TV go-dark out of training); grading on rolling origin (its windows overlap, and the approved rule doesn't cover a pooled count).
- **Where:** [design/backtesting.md](design/backtesting.md); not built yet.

### Python 3.12 to 3.15, with engine extras that say where they install (2026-12-13)
- **Decision:** `requires-python = ">=3.12"`. Meridian's extra carries `python_version < '3.14'`, and PyMC-Marketing's and CausalPy's carry `< '3.15'` (CausalPy's numba build fails on 3.15). ~~`[standard]` installs everything that installs on the running Python.~~ *Superseded 2026-12-24 by* "The default install is hb and PyMC-Marketing" below. An extra that can't install there gives the reason and the exact commands for a supported Python, by install route (uv tool, uv environment, pip on Windows or POSIX).
- **Why:** 3.14 and 3.15 are what people have (G02), and a refusal with no route forward is a dead end.
- **Rejected:** capping the package below 3.14 for every user because some engines are.
- **Where:** `pyproject.toml`, `errors.missing_extra`, `errors.other_python_steps`; `tests/test_install_command.py`.

### Meridian checks the CPU for AVX2 before importing (2026-12-13)
- **Decision:** before any Meridian import, the CPU is asked for AVX2: Windows `IsProcessorFeaturePresent(40)` from build 19041, Linux `/proc/cpuinfo`, macOS `sysctl` with Rosetta detected. When the system can't say, jax is loaded in a child process. Without AVX2, the command or tool stops with a three-part message and the docs section on what to do. ARM isn't checked.
- **Why:** without AVX2, jaxlib's import fails with a message that doesn't say the CPU is the cause.
- **Where:** `errors.cpu_avx2`, `errors.no_avx2`, `errors.require_extra`, `errors.from_exception`; `tests/test_avx2.py`; `docs/engines.md#if-this-computer-lacks-avx2`.

### A Docker image for the server and report only (2026-12-13)
- **Decision:** a 9-line Dockerfile installs `rapid-mmm[report]` from PyPI on `python:3.12-slim-bookworm` and runs `rapid-mmm-server` as a non-root user. It is labelled server and report only.
- **Rejected for now:** an all-engines image (R, Meridian's AVX2, separate PyMC environments). It moves to v0.13.

### The hosted demo serves prebuilt files only (2026-12-23)
- **Decision:** the Cloud Run demo is its own image in `deploy/demo/`. A build stage installs `rapid-mmm[report]` from PyPI and writes business F's dashboard and client report; the runtime stage holds only those files and a standard-library server (`serve.py`) that answers GET and HEAD, refuses every other method with 405 and lists no folders. The build stage adds a line to the dashboard and the report's first page saying business F is a synthetic sample (`label.py`, demo build only, not the package), and writes a gzip copy of each HTML and JSON file, which `serve.py` sends when the browser accepts gzip. Settings: scale to zero, at most 2 instances, 1 vCPU, 512 MiB, Cloud Run's default concurrency, request-based billing, public read.
- **Sizing:** first set at 0.25 vCPU and 256 MiB, which Cloud Run allows only with a concurrency of 1 (and gen1), so two instances would serve two visitors at once while a 3.9 MB page held each one. Changed to 1 vCPU with default concurrency before the first commit (my decision).
- **Why:** with no rapid-mmm and no MCP server at run time, there is nothing that can fit, upload or write, so read-only holds by construction. Its own folder because the root Dockerfile is the server image registries build from, and `gcloud run deploy --source` builds the Dockerfile in the folder it is given.
- **Rejected:** extending the root Dockerfile (changes what registries build); running the MCP server in the demo (it takes tool calls); `python -m http.server` (lists folders, no security headers).
- **Where:** `deploy/demo/Dockerfile`, `deploy/demo/serve.py`; [hosting.md](hosting.md).

### hb on business C (2026-12-13)
- **Decision:** business C ships without hb. A refit with the v0.8 settings (`hb_2026-12-13`) fails health (64 divergences, ESS 98 on the intercept, R-hat 1.027). One sampler change was approved: tune 3000 and `target_accept` 0.99, with the same seed and nothing else changed (`configs/hb_tuned.json`). If it passes, it is added later as an addition. If it fails, the cause goes to v0.13 as a model issue (intercept identifiability). Neither run is committed until then.
- **Then (approved 2026-12-13):** the tuned run gave REVIEW, the same band as the other three: 1 divergence (0.05%), bulk ESS 211 and R-hat 1.018, both worst on the intercept, with in-sample R² 0.92. I ship it for consistency, as an addition only. Business C's `models.json` and `grading.json` gain `hb` → `hb_tuned_2026-12-13`, fitted on `weekly.csv` (`9646150f…`), so it passes the fingerprint check directly. The sample note gives hb's REVIEW reason in plain words. The config (`configs/hb_tuned.json`), the export with its saved model (`hb_model`, 1.84 MB, like `hb_before`'s 1.72 MB) and the run record (`runs/20261214T002601Z_hb-tuned-2026-12-13_44e67eb9.json`) go in the repository. The package gets the config and export files only. The intercept's identifiability stays a v0.13 item. The failed `hb_2026-12-13` refit and its run record stay out of the repository.

### Same data only through a checked derivation; a preprocessed input is named and left out (2026-12-13)
- **Decision:** two exports count as fitted on the same data only when their fingerprints match, or when a dated `data_derivation_<date>.json` beside one export records a step that rapid-mmm reruns. The source file's fingerprint must match, and the rebuilt file's fingerprint must equal the export's own. Only listed steps can be recorded (now `add_constant_column`). A fit on a preprocessed file (rows left out, columns added or dropped) gets a `data_preprocessing_<date>.json` naming the changes. `compare_models` and `grade_models` say so and leave it out of same-data agreement; the engine-comparison slide says so in its own data note.
- **Why:** business C's Meridian fit read `weekly.csv` plus population = 1, and the link has to be checked, not assumed. Business D's Meridian fit read a different input (one more region-week left out, at 0.05% of revenue, indicator and population columns added, awareness dropped), even if a sensible one.
- **Rejected:** loosening the fingerprint check in general; treating D's preprocessing as a derivation; quietly updating D's tests to accept it.
- **Effect:** business C compares and grades all four engines (three at first; hb's tuned refit was added the same day). Business D compares hb and PyMC-Marketing, and grades Meridian without an agreement component. D's committed grades and report are not rewritten: dated notes sit beside them (`data/business_d/note_2026-12-13_meridian_input.md`, `tests/data/report/business_d_note_2026-12-13.md`). Without Meridian, TV's grade stays C, and its action becomes "run flights in off-peak weeks, or run a test". The report snapshots for C and D gain one data-note line on slide 11. `grade_models` now refuses models fitted on different data (the v0.11 gap).
- **The no-media forecast goes by it too (2026-12-30, [issue 168](https://github.com/dataloton/rapid-mmm/issues/168)):** `evidence.media_adds` compared the two exports' own fingerprints, so Meridian was never set against the forecast on the copy `init` writes for it. It now accepts a model when its own file or its checked source is the forecast's. When the copy doesn't check out, for example because the weekly file has changed since, the answer gives that reason instead of "different data". On the dashboard's Other evidence tab, one sentence covers both refusals (`dash.bench_other_files`): the two read different files, and nothing shows that they hold the same data. `same_data_fingerprint` moved to `evidence.py`, because `compare.py` imports that module as it loads; `compare.py` still offers it.
- **The dashboard gives none of the details (2026-12-30, issue 168).** A client may read it. Under "Before you compare", its Model comparison tab has the report's sentences on a copied or prepared file (`diverge.data_rebuilt`, `diverge.data_unconfirmed`, `diverge.data_changed`), and for a prepared one also why the model isn't in the comparison (`reason.other_data`). File names, hashes, folders and raw errors stay in the answers of `get_model_health` and `compare_models`. They aren't in the page's data either, because anyone can open a page's source.
- **Where:** `derived_data`, `evidence.same_data_fingerprint` (also as `compare.same_data_fingerprint`), `compare.preprocessed`, `grading.grade_models`, `report.business.diverge`, `dashboard.plain_data_notes`; tests `test_derived_data.py`, `test_report.py::test_the_engine_comparison_slide_names_a_derived_or_preprocessed_input`.

### Business C is the default sample; sample A is generated, and says so (2026-12-13)
- **Decision:** with no configuration, the server loads business C's Meridian, PyMC-Marketing, Robyn and hb fits (hb: the tuned refit, see "hb on business C"), packaged with their configs, diagnosis config and grading.json. The first outputs (`list_models`, `compare_models`, `get_model_health`) carry a plain note on the sample and on what REVIEW ("Usable with caution") means. Sample A stays packaged and loads through `MMM_DATA_DIR`. Its comparison says its models are generated, not fitted. Each packaged sample has its own registry in the user folder (sample A keeps 0.11's), and `grade_models` with no arguments grades the sample into the user folder.
- **Why:** sample A's three models were generated to illustrate one story, not fitted on data, and 0.11's comparison didn't say so. Business C's were fitted on one data file, checked by fingerprint.
- **Rejected:** shipping C with the v0.8 hb fit (fails health); truth.json, saved models and run records in the package.
- **Where:** `models.DEFAULT_DATA_DIR`, `models.SAMPLE_A_DIR`, `server.DEFAULT_SAMPLE_NOTE`, `server.grade_models`, `registry.registry_dir`, pyproject force-include; `tests/test_default_sample.py`; the CHANGELOG correction.
- **Changed 2026-12-19:** the default is business F; see the next entry. Business C stays packaged, as the messy-data example.

### Tool answers are documented from real calls, and names stay as they are (2026-12-20)
- **Decision:** `docs/tool_responses.md` and one JSON Schema per tool in `docs/schemas/` are generated by `scripts/tool_responses.py` from every tool's answer on business F, called through the MCP server; meanings come from `scripts/tool_response_fields.py`. A test validates each answer against its schema and fails when the files are out of date. Fields that name one thing differently across tools are listed on the page, not renamed.
- **Why:** an app prototype guessed five field names and drew 0 for missing fields. Generating from answers keeps the docs equal to what a client receives; a rename would break apps already reading today's names.
- **Rejected:** hand-written docs (they drift); output schemas declared in the code (every tool returns plain dicts built across modules, so it would be a large change touching the exporters and grading, which are being changed elsewhere); renaming fields in this change (decided separately).
- **Where:** `scripts/tool_responses.py`, `scripts/tool_response_fields.py`, `tests/test_tool_responses.py`, `docs/tool_responses.md`, `docs/schemas/`.

### Business F is the default sample; business C is the messy-data example (2026-12-19)
- **Decision:** with no configuration, the server, `rapid-mmm sample` and `rapid-mmm start` load business F's hb and PyMC-Marketing fits (the same 156 weeks since the same-weeks change), packaged with their configs, diagnosis config, grading.json, grades and a report run. Its note says plainly what F is (made up, Canadian, 4 channels, 12 regions, 156 weeks), that both models are healthy, that every channel is graded B, and that online video is likely understated in both. Business C stays packaged and loads through `MMM_DATA_DIR` (`models.BUSINESS_C_DIR`); sample A too.
- **Why:** C's four models are each "Usable with caution", so the first look was a lesson in caution. F's two pass health and agree, and the README's own question (\$50k from TV to search) gets an answer both models back: +22,282 to +28,171, every range above zero.
- **Since 2026-12-23** the default has a third model, Meridian, and search is graded C ([below](#meridian-joins-the-default-sample-disagreement-included-2026-12-23)).
- **The price:** the default shows two engines, not four, and agreement between them. ~~Online video's shared short-carryover prior is the bias two agreeing models can't show, so the note names it.~~ *Corrected 2026-12-21:* online video's 11–15% shortfall is the bias two agreeing models can't show, but the shared prior isn't its cause ([below](#business-fs-online-video-the-shared-short-carryover-prior-isnt-the-cause-2026-12-21)).
- **Rejected:** dropping C from the package (sample A's test designs read C's weekly data, and C is the example with four engines that disagree); switching before the exports covered the same weeks (budget answers read "not comparable"); renaming F's models `hb_fit` and `pymc_fit` to C's `hb` and `pymc` (no README, guide or tool example calls `model='hb'` or `model='pymc'` on the default; `docs/tools.md`'s `"pymc"` is sample A's output; the grading bootstrap seed contains the model name, `0:hb_fit:olv`, so a rename would change F's grades; businesses D and E use `hb_fit` and `pymc_fit` too).
- **Where:** `models.DEFAULT_DATA_DIR`, `models.BUSINESS_C_DIR`, `cli/sample.py`, `server.DEFAULT_SAMPLE_NOTE` and `SHORT_SAMPLE_NOTE`, pyproject force-include and sdist list, `data/business_f/workspace.json` and `report_2026-12-19.json`; `tests/test_default_sample.py`.

### The hb fit command checks its extra at the start of the fit (2026-12-13)
- **Decision:** `rapid-mmm-fit-hb` runs the checkout guard and the data-readiness gate (which checks its own extra) before checking the hb extra, and checks it at the start of `fit()`, before the config is parsed or PyMC loads.
- **Why:** v0.12 had put the check first, so the guard and gate tests failed wherever hb isn't installed (CI installs `.[dev,report]`). hb installs on Python 3.15 (PyMC 6.5.0, numba 0.68.1), so a skip on 3.15 would have been wrong.
- **Where:** `hb_export.main_fit`, `hb_export.fit`; test `test_install_command.py::test_the_hb_fit_command_names_the_hb_extra_before_any_fitting`.

### CI runs Python 3.12 to 3.15, and the core tests may not skip (2026-12-13)
- **Decision:** the test and smoke matrices cover 3.12, 3.13, 3.14 and 3.15. pytest runs with `-rs`, and `REQUIRE_CORE=1` fails any skip whose reason isn't on `ALLOWED_SKIPS` in `tests/conftest.py`: an engine extra that isn't installed, an opt-in fit, a git-ignored file, and a few other listed cases.
- **Why:** the core tests must actually run on 3.14 and 3.15, not skip there unnoticed.

### A check that can't be done never raises a grade (2026-12-13)
- **Decision:** a grading component or check that isn't assessed caps the grade where weak measured evidence would, and "set by" names it as "<check> not assessed: <why>". The caps:
  - agreement (excluded data, one healthy engine, no fingerprint) → C, was B;
  - convergence without a sampler status → C;
  - a prior part that can't be assessed → identifiability C;
  - an unmeasured on-air share or within-region CV → data part C;
  - the predictive check not assessed → C;
  - experiment backing stays B, the level of a flagged but consistent readout.
- **Why:** leaving D's Meridian 11C out of agreement raised its social grades from C to B: missing evidence graded better than weak evidence.
- **Rejected:** holding a left-out model at its pooled grade (fixes one case, not the rule); capping not-assessed agreement at D, the level of a measured disagreement.
- **Also:** the cap that decides the grade is the main reason ("set by"). Every other cap that applies is listed as a secondary reason ("also limited by", `also_limited_by` in grades.json), so nothing true is hidden and a looser B cap never reads as the grade. Every surface uses the grading's two terms, from one place (`grades.SET_BY_LABEL`, `grades.ALSO_LABEL`): the grade tool's summary ("Set by" column, secondary caps in brackets), the report's channel deep dive ("Set by: …. Also limited by: …."; it said "Held by" before) and the dashboard (Channels table and curve card, only when a secondary cap applies).
- **Effect:** no grade on businesses D or E changes (every unit was already C or D). Only "set by", "what would raise it" and the new "also limited by" name the missing checks. The committed grade files aren't regenerated.
- **Where:** `grades.NOT_ASSESSED_CAP`, `grades.grade_channel`, `grades.data_level`, `grading.grade_dataset`; `docs/fitting_plans/phase3_evidence.md` (amendment); tests in `tests/test_grades.py` and `tests/grade_changes.py`.
- **Changed 2026-12-14:** the report no longer uses the analyst terms. See the next decision.
- **Changed 2026-12-15:** a check that can't run caps under this rule as well, not only a component. The prior-overridden check on a calibrated export graded without its uncalibrated fit caps at C (`NOT_ASSESSED_CAP["prior_check"]`), where an unassessable prior part caps. It is not D, the level the check gives when it runs and fires. The reason is "prior check not assessed: <why>", and `grades.CLIENT_WORDS_BY_PREFIX` has its client sentence, a draft awaiting my approval. No committed manifest grades a calibrated export unpaired, so no committed grade changes. Where: `grades.grade_channel` (`prior_check_not_assessed`), `grading.grade_dataset`; tests in `tests/test_grading_unpaired_calibration.py`.
- **Clarified 2026-12-20:** only what enters a grade caps when it can't be assessed: the grading components, and the checks `grades.grade_channel` takes (the predictive check, the prior-overridden check). Prior sensitivity, the prior media-share check (`priors-imply-absurd-media-share`) and "converged but wrong" are notes, listed under `not_assessed` in grades.json, and cap nothing. "Converged but wrong" needs a reference experiment, so where there is none the no-experiment cap (B) already applies. The media-share check will run once exporters save `prior_check.json` (0.12.1 item 1d). No code change.
- **Changed 2026-12-20:** prior sensitivity caps at C on fits whose refits were run. See "A channel whose return depends on the prior is capped at C" (2026-12-20).

### The client report speaks client wording; the analyst surfaces keep theirs (2026-12-14)
- **Decision:** the report gives each grade reason as one plain sentence from `grades.CLIENT_WORDS` (the wording I approved on 2026-12-14). Its labels are "What limits this grade:" and "Also holding it back:". grades.json, the MCP results and the dashboard keep "set by" and "also limited by", and the component names. A reason with no client wording stops the report build with an error naming it, so it can't reach a slide in analyst words. The front slides' one-line "why" uses the same sentences.
- **Why:** the report goes to the people who own the budget. Terms like kb, "not assessed" or "set by" only mean something to the analyst.
- **Test:** no slide of the four committed reports may contain kb, ESS, R-hat, "not assessed", "holdout export", "held-back", "Set by:" or "Also limited by:". A17 Model health and A19 Method & glossary may name R-hat, because they explain it. The labels are banned with their colon, because A19's "Grades are set by fixed rules" is plain English.
- **Where:** `grades.CLIENT_WORDS`, `grades.client_words`, `report.appendix` (deep dive), `report.business.WHY`; tests `test_report.py::test_no_analyst_term_reaches_a_client_slide`, `test_the_analyst_term_check_catches_one`, `test_every_grade_reason_has_client_wording_and_an_unknown_one_stops_the_report`.

### A health check that can't be done is "not assessed" and holds the status at REVIEW (2026-12-14)
- **Decision:** on an MCMC export, a sampler check whose number is missing (R-hat, divergences or their draw count, bulk ESS) is a "not assessed" check with status REVIEW, never left out. An MCMC export with no status of its own gets an "Engine review: not assessed" check, so it never starts as PASS. PyMC-Marketing's exporter never writes PASS after a part of its health raised. Robyn's convergence with no readable message, and a lift row without MAPE.LIFT, are "not assessed" too. Health that can't be judged at all ("Unknown") is not healthy. Grading leaves the model out of every pool and caps its grades at D, with the reason "the model's health is unknown". The report leaves it out of every number and names it on A17. Its two client sentences (approved 2026-12-14): "This model's health checks couldn't be run, so its results are left out of this report's figures." and, for its agreement, "This model's health checks couldn't be run, so it wasn't compared with the others."
- **Why:** the v0.12 sweep found seven places where a missing diagnostic read as a pass. REVIEW matches the grading's rule that a check that can't be done caps and never raises.
- **Effect:** so that REVIEW keeps its meaning, the PyMC-Marketing and Meridian exporters now compute bulk ESS from the posterior they already have, as hb does (`health_rules.ess_summary`). Meridian also computes R-hat from the posterior when `get_rhat` gives none. A well-mixed new fit from either engine can PASS. Committed exports aren't rewritten: the rule applies when they are read, and they carry no ESS. Of the 27 committed exports, one changes status: `data/pymc_sample` (synthetic) goes from PASS ("Healthy") to REVIEW ("Usable with caution"), and its reasons name the missing bulk ESS and the missing draw count for divergences. Every other one was REVIEW or FAIL already.
- **Rejected:** FAIL for a not-assessed check. It would throw away every PyMC-Marketing and Meridian fit for a number its exporter never computed.
- **Where:** `health_rules.sampled`, `not_assessed_check`, `sampler_checks`, `apply_standard`, `ess_summary`, `posterior_sampler_numbers`; `pymc_export.extract_health`; `meridian_export.extract_health`; `robyn_export.extract`; the `mcmc` marker in the hb, PyMC-Marketing and Meridian exporters; `results.model_health`; `grading.raw_health`; `grades.HEALTH_UNKNOWN`; `report.data.load`, `report.appendix.health`.

### The `rapid-mmm` command and `doctor` (2026-12-14)
- **Decision:** one console command, `rapid-mmm`, in the package `rapid_mmm.cli`, behind the same error boundary as the others (`commands.rapid_mmm`). It picks the subcommand itself; each subcommand checks its own extra, takes its arguments through one parser class whose usage errors have three parts, and ends with the same block: what was made (full paths), anything left out, and the next step.
- **doctor's exit status:** 0 unless the core can't work (an unsupported Python, models that don't load, a user folder that can't be written to). A missing extra or engine is a finding with its command, not a failure, so `docker run … doctor` passes on an image with no engines.
- **Rejected:** argparse subparsers (an unknown subcommand would be argparse's usage error, and every subcommand's module would load for `--help`); counting every missing extra as something to fix (eight "fixes" on a base install, most of them for engines the user doesn't want).
- **Where:** `src/rapid_mmm/cli/`, `commands.py`, `docs/commands.md`; tests `tests/test_cli_doctor.py`.

### `rapid-mmm init` writes configs only, with the data's full path (2026-12-14)
- **Decision:** `init` is a generator: from one CSV and its column roles it writes the four engine configs and `models.json`, and fits nothing. Nothing is translated at fit time, so a config on disk is exactly what the engine reads.
- **The data's path:** every config names the CSV by its full path. hb reads a relative `csv_path` from the config's folder; PyMC-Marketing, Meridian and Robyn read it from the working folder, so no relative path is read the same way by all four. A full path breaks when the file moves, so `doctor` names every config whose data file is no longer there (`cli.common.missing_csv`, which `check` will use too).
- **No sampler settings:** the configs carry no `sampling` or `model_spec`. Each engine's defaults live in its own code; a copy in `init` would drift from them. *One exception from 0.12.4:* [hb's and PyMC-Marketing's starting assumptions](#init-gives-hb-and-pymc-marketing-their-starting-assumptions-2026-12-30).
- **Meridian's population:** with no population column on regional data, `init` builds Meridian's file as the CSV plus `population` = 1 through `rapid_mmm.derived_data` (the step business C's Meridian fit used) and writes `data_derivation_<date>.json` in the folder the Meridian export goes to. The same-data check reruns the step, so the four fits are shown to have read the same data. The output says population was set to 1 and how to name a real one (`--population`).
- **A byte-order mark:** a CSV that starts with one (Excel's "CSV UTF-8") is accepted. Robyn's reader keeps the mark in the first column's name, so `init` writes a copy without it (`data/<csv>`) as a recorded derivation, a new `remove_byte_order_mark` step in `rapid_mmm.derived_data`, and all four configs name the copy. The original is never changed. With no population column, Meridian's file is derived from the copy.
- **Never overwrites:** a config that is there is replaced only with `--force`; `models.json` keeps every entry it has. Every refusal happens before the first file is written.
- **`--force` clears init's own files:** the four configs, and every derived data file with its note, found by the `script` field init writes in its notes. A fit's export, other configs and other notes in the same folders stay.
- **Rejected:** a relative `csv_path` (read two ways); one shared config translated per engine at fit time (the plan rules it out: a generator only); pointing Meridian at the user's CSV with a made-up population column name (the fit would stop inside Meridian); adding population = 1 to the user's own file (it changes the data the other three engines fingerprint).
- **For v0.12.1, in `derived_data.check` (both were there before the second step, found by the review of it, and left so business C's note verifies exactly as before):** (1) when a recorded step can't be run, the problem text holds the step's whole three-part message inside "the recorded step can't be run (…)", which a comparison then puts inside its own message; use the step error's `what` only. (2) A note whose `step`, `fitted_on` or `derived_from` is a list or a string, not an object, raises `AttributeError` outside the `except`, so loading the export fails as an internal error; it should be a `problem` ("can't be read"), like any other unreadable note.
- **For v0.12.1, two older tests that look for an address as a substring** (the pattern CodeQL flagged in the doctor tests, fixed there; these two are on `main` and not flagged yet): `tests/test_install_command.py:110` (the Python download address in the Meridian message) and `tests/test_packaging.py:316` (the release tag's image address in the PyPI README). Compare the whole line, or parse the address and compare it for equality.
- **For v0.12.1:** make the four engines read a relative `csv_path` the same way (from the config's folder, as hb does), keeping today's working-folder reading as a fallback so committed configs still fit. Then `init` can write a relative path and a models folder can move with its data. It needs changes in the exporters, which this phase doesn't touch.
- **Where:** `src/rapid_mmm/cli/init.py`, `cli/common.py`, `cli/doctor.py`, `docs/commands.md#init`; tests `tests/test_cli_init.py`.
- **Changed 2026-12-14:** Robyn's reader and `export_common.spend_range` now read with `utf-8-sig`, so Robyn reads a file with a byte-order mark itself. `init`'s copy without the mark stays: every config still names one file, and the derivation is already recorded. `test_cli_init.py` now checks Robyn reads the marked file and the copy alike.

### `rapid-mmm connect` changes one entry and never adds a duplicate (2026-12-14)
- **Decision:** `connect` registers the server in Claude Desktop, Claude Code and Cursor. For a JSON config it reads the file, shows the path, the entry before and after and the servers it keeps, asks, copies the file to a dated backup (never over an earlier one, and checked byte for byte), then writes the file with only its entry changed. A config it can't read is refused and left alone. `--print-only` changes nothing; with nobody to ask and no `--yes` it changes nothing.
- **The server's name is `rapid-mmm`** in connect, the README and the guides (the README said `mmm`).
- **An existing entry is updated, not duplicated:** an entry under any name whose command or arguments run `rapid-mmm-server` or `meridian-mcp` (the old command name) is the one connect updates, keeping its name. `--name` adds a separate entry on purpose; two existing entries are not guessed between.
- **An update keeps the entry's settings** (2026-12-15): only the command and arguments are replaced; its environment (the models it was pointed at among it) and other keys stay, and `--models` replaces whichever of `MMM_DATA_DIR` and `MMM_MODELS` was there, since the server reads `MMM_MODELS` first. Before, an update without `--models` sent the app back to the sample. **Rejected:** asking which to keep (a dropped setting is never what an update is for).
- **Claude Code through its own command:** user-scope servers live in `~/.claude.json`, which also holds the app's state, and the documented way to change it is `claude mcp add`. connect backs the file up, runs that command (and `claude mcp remove` for the one name it updates), and never edits the file. `--project` writes `.mcp.json`, which the docs give as a plain file.
- **Locations come from each app's docs, with the date read** (`connect.CHECKED`, and the table in `docs/commands.md#connect`): 2026-12-14. Cursor's docs URL redirected that day to a "Grok Build" page that still gives `~/.cursor/mcp.json`; I keep Cursor on that path and say so in the code and docs.
- **Antigravity is covered from 0.12.2** (2026-12-24): its docs give one plain JSON file for the app, the IDE and the `agy` command, so connect edits it as it does Cursor's. The entry has no `type`, which those docs don't list. **Rejected:** running `agy mcp add`: someone with only the desktop app may not have the command. An entry that is switched off (`"disabled": true`) stays off, with a note: switching it on is the user's choice. **Not tested** in the app itself.
- **Not covered:** ChatGPT/Codex (~~and Antigravity~~, see the line above; the guide gives the steps); ~~the Microsoft Store build of Claude Desktop, whose config location its docs don't give (`--config` names it)~~ *Superseded 2026-12-14:* the Store version is found (next line).
- **Claude Desktop from the Microsoft Store is found from its real layout** (2026-12-14, a Windows 10 install; not in the app's docs): config in `%LOCALAPPDATA%\Claude-Data\claude_<id>`, logs in `%LOCALAPPDATA%\Packages\Claude_<id>\LocalCache\Local\Claude\logs`. An install counts when its folder is there; `%APPDATA%\Claude` holding only the Store version's `.user-data-left.<id>` marker doesn't. One install is used without asking; several are listed and asked about, and with nobody to ask nothing is changed and each `--config` is printed. **Rejected:** preferring whichever install already has a config (the other may be the one in use); writing to all of them.
- **The Store version's server and the terminal share a user folder outside AppData** (2026-12-14). Windows redirects new files a packaged app's programs create under AppData to a private copy (MSIX docs, read that day), so any folder there is two folders. I chose `.rapid-mmm` in the home folder: `connect` writes it into the Store entry as `RAPID_MMM_HOME` and makes it, and on Windows `errors.user_data_dir` uses it once it exists, so the terminal follows with nothing to set. The terminal's records are copied in (each copy checked, originals left) before the config changes; nothing is ever merged, and the records the app's server already wrote privately are named and left for the user to copy. A folder the entry already names, or the terminal's own `RAPID_MMM_HOME`, is kept when it is outside AppData. **Rejected:** the env entry alone (the server moves, the terminal doesn't, so still two folders); a pointer file in `%LOCALAPPDATA%\rapid-mmm` (the Store app's server would read its own private copy of it); a user-level environment variable (a system setting, the user's to change, not connect's); moving every Windows install's user folder out of AppData (a migration for people this doesn't affect); moving the records instead of copying (a failure half way is worse than a stale original). **Where:** `cli/connect.py` (`store_folder`, `share_records`), `errors.user_data_dir`, `cli/doctor.py`; tests in `tests/test_cli_connect.py`. **Open:** not yet run end to end against the real Store app (it needs the config written and the app restarted, which is mine to do).
- **`connect` doesn't set up Grok Build in 0.12** (2026-12-14). The guide's one line, `grok mcp add rapid-mmm -- rapid-mmm-server`, is enough for now ([guide](guides/grok.md)). The built-in sample would be a small addition, the same shape as Claude Code (show and run `grok mcp add`, `grok mcp remove` first to update). `--models` is not: xAI's docs show no option for environment variables on `grok mcp add`, so connect would have to edit `~/.grok/config.toml` itself, and Python reads TOML but has no built-in writer that keeps a file as it was. None of it could be tested, as I have no Grok Build install. **For later, once it can be tested against a real `grok`:** `rapid-mmm connect grok` that runs `grok mcp add` for the sample and, with `--models`, prints the `env` line to paste instead of editing the file; check first whether `grok mcp add` has gained an env option.
- **Rejected:** editing `~/.claude.json` directly (undocumented, and it holds other state); always writing a `rapid-mmm` entry (a second entry beside the README's `mmm` shows every tool twice); writing the bare command name (a desktop app doesn't share the terminal's PATH).
- **Not tested:** against the three apps themselves; the `claude` command is replaced in every test.
- **Where:** `src/rapid_mmm/cli/connect.py`, `cli/doctor.py` (AI apps), `docs/commands.md#connect`, `docs/guides/`; tests `tests/test_cli_connect.py`.

### `check`, `health`, `report`, `dashboard` and `server` call the old commands' functions (2026-12-14)
- **Decision:** each subcommand reads its own arguments (the same names and defaults as the old command), then calls the function the old command calls: `diagnose.diagnose`, `report.build_report` and `render`, `dashboard.build`, `server.main`. `health` has no old command; it prints `ModelSet.model_health`, which is what the `get_model_health` tool returns. Nothing is computed in `cli/wrappers.py`, and the old commands stay installed and unchanged.
- **Why not call the old `main(argv)`:** their parsers print argparse's usage and exit with status 2, and their last line is "Wrote …" or a list of paths. The subcommands owe three-part usage errors and the end block, and I didn't want to edit the report package or the old commands' output for it.
- **`check` exits 1 on "not ready",** 0 on "ready" and "ready with caution", so a script can stop before a fit. `rapid-mmm-diagnose` keeps exiting 0 on every verdict: changing it could break a script that reads its output. `health` exits 0 whatever the verdict: it reports on models already fitted and gates nothing.
- **`check` refuses a config whose data file is gone** before the check runs, with the path (`cli.common.missing_csv`, shared with `doctor`).
- **`report` refuses** a run file that isn't there and a format other than html or pdf before anything is built (the old command reports the first from inside the build and ignores an unknown format).
- **`server` prints nothing on standard output:** that is the channel the app reads, so one line of mine there breaks the connection. Its one message (a three-part `Notice`: started, why nothing more is printed, how to stop and register it) goes to standard error, and it has no end block: the stated exception to "every subcommand ends with what was made". `connect` keeps registering `rapid-mmm-server`'s full path, not `rapid-mmm server`.
- **Rejected:** removing the old commands (people's scripts and the registered server entries use them); a `fit` subcommand in this item (not asked for; the fit and export commands keep their names).
- **Tested by hand, 2026-12-14:** `rapid-mmm report` on the packaged sample's run file, from a wheel of this checkout with the `report` extra in a scratch environment on Windows (Python 3.12): exit 0 in 27 s, a 45-page PDF and an HTML file with 45 slides. Its two functions are replaced in the automated tests; the report has its own.
- **Not tested:** `server` against a real app.
- **Where:** `src/rapid_mmm/cli/wrappers.py`, `cli/__init__.py`; `docs/commands.md`; tests `tests/test_cli_wrappers.py`.

### Awkward data files: refuse, don't repair (2026-12-14)
- **Context:** I ran six generated files, one problem each (`scripts/make_messy_data.py`), through every path that takes data. Four gaps were mine to close; grades that rise and report figures that shift on such files belong to the grading and report work.
- **Numbers as text are refused, never converted** (`rapid_mmm.number_columns`, called by the data check's loader, the geo panel, `init` and `rapid-mmm report`). The message names the column, the first bad value and its row. **Rejected:** stripping separators: `1,234` is a different number in different countries, and a wrong guess changes every figure with no sign that it did.
- **The geo panel must be weekly** (`GeoPanel.load`): dates as YYYY-MM-DD, 7 days apart, or a refusal naming the first gap. **Rejected:** a warning beside the design (a number is read, a warning often isn't; the data check already calls the same file blocking); filling a missing week with zeros (its spend and sales aren't known).
- **`init` runs the data check after writing** and exits 1 on "not ready", as `check` does. The configs stay written: they hold the column roles, which a blocked file doesn't make wrong, so the fix is to the data and the next step is `check`. **Rejected:** writing nothing for a blocked file (the roles would have to be given again after every fix); exit 0 with a message (a script chaining `init` and a fit would go on).
- **Tools write only inside the models folder or rapid-mmm's user folder** (`server._refuse_write_outside`): `grade_models`' output folder, explicit or default, and `readiness_questionnaire`'s `readiness.json`. The AI app chooses a tool's arguments, so a place to write is checked after resolving `..` and links. With the packaged sample loaded only the user folder is left. Reading is not confined, and asking the questionnaire's questions writes nothing, so it works for a config anywhere. The rule is in the server, not in `grading` or `diagnose`: a script or command the user types names its own folders. `diagnose_data` writes nothing.
- **Consequence:** a fit config kept outside the models folder can't have answers saved through the tool until the app is connected to that folder (`rapid-mmm connect APP --models FOLDER`); grading a dataset outside the models folder needs `out_dir` inside one of the two folders.
- **What "the models folder" is:** the folder of the `models.json` in use (`models.workspace_dir`); for a single export folder, or models given as `name=folder` pairs, the first export's parent, which can be a wide folder. The experiment registry and the run history inside it take no tool output: every `.json` there is read as a record.
- ~~**National data isn't checked:** every data check compares regions, so a config with no geo column is refused by `rapid-mmm check` and `diagnose_data` in three parts (it was a `KeyError`), and `init` says the check wasn't run on a national file. A check for national data is not built.~~ *Superseded 2026-12-25 by* [the check on national files](#planned-for-0123-2026-12-24-changed-2026-12-25).
- **`report --stem` is a plain file name:** a stem with a folder, a drive or `..` is refused before anything is built; the folder goes in `--out`.
- **Test changes:** three existing tests handed the tools a temporary folder outside both places; their setup now makes that folder the user folder or the models folder. No assertion changed.
- **Where:** `src/rapid_mmm/number_columns.py`, `geo_data.py`, `diagnose/checks.py`, `cli/init.py`, `cli/wrappers.py`, `server.py`; tests `tests/test_number_columns.py`, `test_geo_weekly_spacing.py`, `test_cli_init.py`, `test_tool_writes.py`, `test_cli_wrappers.py`, `test_messy_data.py`.

### A report without grades says "not graded" and shows no grade (2026-12-14)
- **Decision:** when a report run has no grades file, every channel's grade is "–" (`report.rules.NOT_GRADED`, "Not graded"), and each slide that draws that chip carries the note "–: not graded. This report has no evidence grades for these channels yet." The cover, executive summary, questions, top 10, returns, investment map, model comparison, scenarios, flat plan, cost slide, deep dives, roadmap and experiments register say the channels aren't graded; every budget move is flagged "not graded: test first"; a test in the register is "NOT GRADED" (the dashboard: "not graded"), never "used"; a missing readout estimate shows "–". The client sentences are the ones I approved on 2026-12-14.
- **Why:** a missing grade became C: decks without grades showed C chips, "likely" claims, moves graded C and tests "used in the grades" that no grade used (sweep HIGH 23–25, 28, 32).
- **A grades file must grade the run's exports:** the report stops with what differs ("only in the run" / "only in the grades") and what to do. Export paths are read relative to the grades file, to a folder above it (D's and E's repository paths) or by folder name beside it (a dataset folder copied elsewhere).
- **Data:** business C's run now has its grades. `report_2026-12-13.json` is kept byte-identical; `report_2026-12-14.json` is the same run plus `grades.json` and `grades_summary.md` (written by `grade_models` from `grading.json` into its default output, copied byte for byte), and `workspace.json`'s `report_run` points to it. Both ship in the wheel and sdist in place of the 12-13 file.
- **Client slides, also in this item:** no "run", "draws", "agreement rule", file names or hashes (the term test bans them; the analyst-facing error messages and the run notes keep them). The derived and preprocessed data notes on the model comparison say "Meridian's input was rebuilt from the same data and checked" and "… was prepared from the same data with these changes: …". Slide 13 carries Robyn's caveat inside its first footnote, so its region table stays at 15 px. A16's headline reads for zero, one or several channel pairs. A14's banner says its values and grades are examples and need creative-level data. A deep dive's next heading starts below the grade chip as well as its text.
- **Rejected:** a D for an ungraded channel (D is a finding, "not decision-grade"; an ungraded channel has none yet); building an ungraded deck when the grades file grades other models (it would hide a mistake in the run file).
- **Changed 2026-12-15:** a grade of None reads "not graded" too. The top 10's findings that aren't one channel's claim drew an unexplained "•". They are now "–", and in a graded run the slide says why: "–: not graded. These findings are about media as a whole, the regions or the tests, not one channel, so they carry no evidence grade." That sentence is a draft awaiting my approval. A channel finding that is "–" in a graded run (no model passes for it) gets the channel note "–: not graded. …" as well, so each chip has its own reason. A graded run can therefore show "–" on the top 10, and `test_a_graded_run_shows_its_grades` leaves that slide out. The top 10 now draws its footnotes, which it never did. Where: `report.rules.NOT_GRADED_FINDING_NOTE`, `report.business.top10`, `report.layout.Canvas.chip`, `report.draw.draw_top10`; tests `test_a_finding_without_a_grade_reads_not_graded_and_says_why`, `test_a_channel_without_a_grade_in_a_graded_run_gets_the_channel_note`.
- **Where:** `report.rules` (`NOT_GRADED`, `NOT_GRADED_NOTE`, `grade_clause`, `say`), `report.business` (`Facts.graded`, the slides above, `_shows_not_graded`), `report.appendix`, `report.data.check_grades_match`, `report.draw_appendix.draw_deepdive`, `dashboard.register_payload`, `dashboard_assets/app.js`; tests in `tests/test_report.py` (`test_a_run_without_grades_says_not_graded_and_shows_no_grade`, `test_a_graded_run_shows_its_grades`, `test_a_grades_file_for_other_models_stops_the_report`, `test_a_deep_dives_grade_chip_never_overlaps_the_next_heading`, `test_a16_headline_reads_for_no_one_or_several_pairs`, `test_a14_says_its_grade_chips_are_examples`, the analyst-term test) and `tests/test_default_sample.py`.

### A report's claims rest on ranges only where there are ranges (2026-12-14)
- **A model without draws:** its single estimate never confirms a claim about the models' 90% ranges ("pays back", "below breakeven", "Media drives revenue", "no model's 90% range reaches zero"), but an estimate on the other side counts against the claim. With no model giving a range, no such claim is made: the verdict is "around breakeven" and question 1 says it can't be confirmed yet. The slides that make these claims (questions, returns, model comparison, A17) name such models: "{Model} gives a single estimate, not a 90% range, so it can count against a conclusion but can't support one." On the returns chart such a model is a dot with no line (`Facts.all_above`, `all_below`, `point_only`).
- **Pooled scenario ranges:** an engine without draws counts in the plans' middle values but not in the 90% ranges or the share above zero (`scenarios.pooled`, `no_range`); slide 13 and A7 say so. With no engine giving a range, a range reads "no range".
- **Why:** the point estimate was used as its own range, so a slide could make a range claim on single estimates, and one point narrowed the pooled range without saying so (sweep HIGH 26, 35). No committed run has a model without draws today, so no committed deck changes.
- **Rejected:** treating a point as a zero-width range (the bug); ignoring a model without draws altogether (its estimate on the other side of a claim is evidence against it); refusing the report (the other models' ranges still say something).
- **Robyn's spread:** the slides that label ranges "90%" and show Robyn's (questions, returns, model comparison when graded, A17) add "For Robyn, the range shows how much its candidate models differ, not statistical uncertainty." Robyn's R-hat cell on A17 reads "not applicable", and the standard footnote says Robyn doesn't sample (sweep HIGH 22, 27). Robyn's spread stays in the ranges, labelled: dropping it would hide how much its candidate models differ.
- **Also in this item:** a failed derivation check gets a data note on the model comparison (HIGH 29); a test whose range includes zero says it doesn't confirm the direction yet, instead of "confirms the direction" (HIGH 31). The client sentences are the ones I approved on 2026-12-14.
- **Where:** `report.business` (`Facts.all_above`, `all_below`, `point_only`, `point_only_note`, `robyn_note`, `profit_verdict`, `cover`, `questions`, `returns`, `diverge`, `experiments`), `report.appendix` (`_rhat_cell`, `health`, `_no_range_note`, `_range_text`, `_cost_text`), `report.scenarios` (`pooled`, `_profit_ci`); tests in `tests/test_report.py` (`test_a_model_without_a_range_never_confirms_a_range_claim`, `test_robyns_spread_is_never_called_a_90_percent_range_unexplained`, `test_robyns_r_hat_reads_not_applicable`, `test_a_failed_derivation_check_gets_a_data_note`, `test_a_test_whose_range_includes_zero_never_confirms_the_direction`) and `tests/test_report_scenarios.py` (`test_an_engine_without_draws_never_narrows_the_pooled_range`).

### A re-export keeps another export's fields only from the same fit; exports list themselves in models.json (2026-12-14)
- **What a fit was:** every fit writes `fit_identity` (a hash of the fit config as fitted, plus the data fingerprint) into the export and beside the saved model: `fit_identity.json` in hb's and Robyn's model folders, `<model file>.fit_identity.json` beside PyMC-Marketing's and Meridian's. A re-export writes the data fingerprint from that record.
- **Carry forward:** a re-export keeps the replaced export's calibration record, registry stamp, data fingerprint and spend range only when that export's `fit_identity` equals the saved model's. Otherwise nothing is carried and the command says why (another fit, or a model with no record, as every model saved before v0.12). Added the same day, after CI: a model with no record counts as the same fit when the re-export checked its data against the replaced export's fingerprint (Meridian's `--config`, `carry_forward(same_data=True)`), since that is what the record would show apart from the config hash. `calibration_experiments` is read in both its forms, a list (older exports) or a dict (`export_common.calibration_tests`).
- **Unknown calibration:** when fields aren't carried and the replaced export had a calibration record (a registry record with tests used or converted, or calibrated channels) that the re-export doesn't write itself, the new export records `calibration_unknown` (the reason, and the replaced export's calibration fields as they were). Grading reads that record as the fit's calibration, so every cap a calibrated fit gets still applies (business E's TV keeps `prior-cant-override-confounded-evidence`) and a readout isn't counted as independent, with a `calibration-unknown` note on each channel. The tools and the dashboard say "calibration unknown", never "not calibrated". The report reads calibration only through the grades. Treating it as uncalibrated was rejected: it would skip caps a calibrated fit gets, so an unknown record could raise a grade.
- **Optional files:** `write_export` removes every optional file before writing (holdout predictions, curve draws, interactions and their draws, the creative tables), except an `--interactions` file that sits in the export folder itself. Added 2026-12-23 (v0.12.2): inputs are read before anything is removed or overwritten, and an export that fails puts the old files back (`restored_on_failure`), because a retry compares `model_info.json` with the saved model. hb's and Robyn's fits remove the model folder's old fit record before they replace the model (`forget_identity`). Rejected: only writing `model_info.json` last, which leaves one fit's tables under another's record.
- **models.json:** every fit and re-export adds its folder to the `models.json` in the folder above, creating it if needed. It never removes or changes an entry: a folder already listed (under any name) is left alone; a name already used for another folder isn't taken, and the command says so. An unreadable file is left untouched. Registration never fails the export.
- **Why:** a re-export over another fit's folder kept that fit's calibration, fingerprint and spend range (so a fingerprint check couldn't see a data change), and its curve draws, interactions or creative tables, which `MMMResults.load` then read as this model's (sweep HIGH 8, 9). The plan's phase 2 asks for exports that add themselves to `models.json` and record a fingerprint.
- **Rejected:** comparing only the data fingerprint (a refit with another config on the same data would keep a calibration record from the old config); refusing a re-export when the fits differ (re-exporting into a fresh folder is the normal case, and the saved model's own export is still right); converting old saved models or exports (only new writes change); naming entries by engine (the folder name is what `init` writes, and a second fit of one engine needs its own entry).
- **Where:** `export_common` (`OPTIONAL_FILES`, `write_export`, `identity_path`, `read_identity`, `record_fit_identity`, `carry_forward`, `calibration_dropped`, `register_export`, `say`), `results.MMMResults.calibration_unknown`, `grading.calibration_record`, `dashboard.calibration_payload`, the fit and export commands of `hb_export`, `pymc_export`, `meridian_export` and `robyn_export`; tests in `tests/test_stale_exports.py`.

### A blocking data finding caps every grade at D (2026-12-14)
- **What:** when `diagnose_data` has a blocking finding, every model and channel's ROI and curve grades are capped at D, set by "the data check blocks: <the findings>". `grades.json` lists the findings as `data_blocked` (written only when there are some, so no committed grades file changes), `grades_summary.md` lists them under the rules line, before the grades, and identifiability's notes say its data part wasn't measured.
- **Why:** a blocked diagnosis marks the identifiability, collinearity and confounding checks "not applicable", so no channel was flagged for lacking spend levels and no data-based cap fired. On business C's exports graded against `scripts/make_messy_data.py`'s duplicate_dates, missing_weeks and short_history files, search's curve grade came out C in every model, against D on the clean file. A check that can't be done must never raise a grade.
- **Why D:** the verdict is "not ready": the checks say a fit on these data would mislead. C, the not-assessed cap, would still let search's curve grade rise from D to C. D is the lowest grade, so nothing comes out above the clean data's grades.
- **Rejected:** a cap at C (the level the bug produced); running the data-based checks on the blocked data anyway (they would count the repeated rows and skip the missing weeks); refusing to grade (the grades file is where the reason is read, and health and agreement are still worth showing).
- **No action mapped:** "What would raise it" lists the reason as not mapped, since a test doesn't lift it and every mapped action reads "X, or run a test". Open: whether to map it to "fix the data and refit".
- **Client wording:** the report's sentence for the reason (`grades.CLIENT_WORDS_BY_PREFIX`) is a draft awaiting my approval.
- **Where:** `grades.DATA_BLOCKED`, `grades.grade_channel` (`data_blocked`), `grades.summary_markdown`, `grading.grade_dataset`; tests in `tests/test_grading_blocked_data.py`.
- **Changed 2026-12-15:** the cap stays at D. Its action is "fix the data and refit the models" (`grades.ACTION_FIX_DATA`), the one mapped action that isn't "or run a test". It wins over every other binding cap's action when a channel's actions merge, because no test lifts a grade while the data check blocks. The client sentence is approved as drafted.

### The report checks its data before it builds, and refuses (2026-12-14)
- **What:** `report.data.load` stops, in this order, when (1) the healthy models were fitted on different data (`compare.data_files`, as `compare_models` and grading refuse), (2) the run's `weekly_data` isn't the file the models were fitted on (its fingerprint against each model's recorded one, or a checked derivation's source), or (3) the weekly data fail a blocking structure check of `diagnose_data` (repeated or missing region-weeks, dates not a week apart, under a year of history, bad values, a channel that never spends). Numbers written as text stop it as the data check does. Each refusal names what is wrong and what to do.
- **Why:** the report took spend, revenue, growth and the seasonal shape from whatever weekly file the run named. On business C's file with eight repeated region-weeks, it said revenue "fell 1%" instead of "was flat", put media spend at 634k instead of 630k and called the seasonal shape unstable, with nothing to say the data were off. It also set side by side models fitted on different data, which `compare_models` refuses.
- **Rejected:** building with a data note (every figure from the weekly data would still be off, and a note can't say which ones); dropping only the cross-check slide (the pooled ranges and the scenarios set the models side by side too); a warning only on the data check's verdict (the warn-level findings don't make figures wrong).
- **Scope:** a model fitted on a checked preprocessing of another's file (business D's Meridian 11C) is left out of both same-data checks, as `compare_models` leaves it out of its comparison. A model fitted on a checked derivation counts as fitted on its source, and the file it read counts as its data too. A model with no recorded fingerprint can't be checked and isn't refused. The structure checks run only when the run names both `weekly_data` and `config` (the config gives the columns); a weekly file without the config's date or outcome column stops the report rather than skip the checks. National data are checked as one region. No committed run changes: C, D and E pass all three checks; sample A names no weekly data, so only the first applies to it.
- **Open:** business D's report still shows Meridian 11C beside the other models on the cross-check, where `compare_models` leaves it out with a note.
- **Where:** `report.data` (`check_same_data`, `check_weekly_data`, `load`); tests in `tests/test_report_data_checks.py`.
- **Changed 2026-12-15:** a run whose models all read a checked preprocessing of the run's weekly file is still refused. Taking figures from the source file is 0.12.1 work. The refusal now tells the user to pass the preprocessed weekly file the models read, with the config that describes it, and passing it builds. On the cross-check, 11C is labelled as fitted on preprocessed data (its data note), and a test holds that. Every refusal here is checked for its three labelled parts. The client wording I approved on 2026-12-15 covers these refusal texts (they're analyst-facing errors) and the report's "Spend from the weekly data the models were fitted on."

### A budget answer shows every model and what is left after the spend (2026-12-15)
- **Decision:** `run_budget_scenario` and `optimize_budget` carry `every_model`: the same budget put to each loaded model, and a verdict (agree; same direction, not certain; same direction, different size; not clear; disagree; not comparable). It is there even when a model is named, and it comes before that model's own numbers. When total spend changes, answers also give `net_change` with its interval and probability, and the verdict is read from that figure.
- **Why:** the first question the README suggests (\$50,000 from TV to search) got Meridian's +163,173 at probability 1.0, while Robyn says it loses; and \$50,000 more on TV read "probability 1.0" for a budget that loses about \$9,600.
- **`total_change` keeps its meaning** (the change in the outcome, before spend), so nothing that reads it changes; the net figures are new fields.
- **Only revenue has a net figure.** An outcome with any other name may be a count, and spend can't be taken off a count. Margin isn't known to a model's export, so every net figure says it is before the cost of the products sold.
- **What is counted:** models whose health is "Not reliable" or "Unknown" are shown with their figures and named as not counted. Robyn counts by its range across models, which isn't a posterior interval.
- **"Disagree" needs two ranges that don't overlap.** Opposite signs alone can be the same answer near zero (\$50,000 less on TV: Robyn −442 beside +6,294, with ranges that overlap); those are "not clear". With no range to check, also "not clear".
- ~~**`min_prob_gain` keeps its meaning** (a gain in the outcome, before spend). A plan for a bigger budget can pass it and lose money, so the answer adds `share_with_net_gain` and a `net_warning`. **Rejected for now:** judging the floor on the net figure, which would change every plan made with a floor and a new budget.~~ *Superseded 2026-12-15 by the next entry.*
- **Comparable only from the same start:** a budget is a spend per channel, so two models with different current spend read it as different moves. I set the tolerance at 5% of the move (the share `compare_models` uses for current spend) without fitting it to any result; it is a judgement, not a derived limit.
- **Rejected:** averaging the models (it hides the disagreement, and they share their biases); refusing to answer when they disagree (the figures are still useful, labelled); putting it only in `compare_models` (the person asking about a budget doesn't know to ask twice); changing `total_change` to the net figure (every reader of it would change without notice).
- **Where:** `src/rapid_mmm/every_model.py`, `results.run_scenario`, `server._with_every_model`, `dashboard_assets/mmm.js` and `app.js`; tests `tests/test_every_model.py`, `test_dashboard_planner.py`, `test_dashboard_parity.py`.

### `min_prob_gain` is judged after the extra spend (2026-12-15)
- **Decision:** the floor counts the draws in which a plan leaves more money than today's spend does, the same figure the answer shows (`share_with_net_gain`). It supersedes the same day's "keeps its meaning". An outcome that isn't money has no net figure, so its floor stays on the gain, and a warning says the spend isn't counted.
- **Why:** a floor of 0.9 could pass a plan that loses money.
- **What changed:** I compared 954 plans before and after (24 exports; budgets at 0.8 to 1.5 times today's; floors 0.5 to 0.95): 514 are the same; 249 that missed the floor once the spend is counted now meet it; 107 miss it before and after; 84 met it both times and still changed. None that met it now misses it.
- **Unspent money:** part of a bigger budget stays unspent when spending it would take the plan under the floor, and a warning gives the amount.
- ~~**A missed floor gets the closest plan found**, not the best average one, also at today's budget (20 plans there). It can cost average gain: on one business C fit (floor 0.9) the share went from 0.85 to 0.87 and the average gain from 17,254 to 2,119.~~ *Superseded the same day by* the next line.
- **A floor no plan found reaches is dropped:** the answer is the plan with the best average gain after the extra spend, and the warning gives the highest share any plan found reaches. A couple of points of probability isn't worth most of the average gain. It applies to `"p10"` too: I first kept the best 10th percentile there, and on one plan it was ahead in 29% of draws instead of 82% and lost money on average. Of the 954 plans, 162 can't reach their floor; 119 of them change, none to a lower average gain. The price is a lower share: 0.87 to 0.64 on the business C fit above, for an average gain of 78,245 instead of 2,119.
- **The warning near the floor** covers plans under it or within 5 points. The 5 points are my judgement, not a derived limit.
- **Where:** `results.optimize_budget`, `_draw_search`, `NEAR_FLOOR`; `tests/test_optimizer_budget.py`.

### What a test design and a calibration may count (2026-12-15)
- **Models in a design:** one that is "Not reliable" or "Unknown", or has no draws, is left out of the expected effect while others remain, and named (`every_model`'s rule for budget answers). With none left, all are used and the answer says what that means. The ranking refuses when no model has draws, because it scores how sure each model is. **Rejected:** weighting models by health (no basis for the weights); refusing every design without a healthy model (the placebo check and the balance are still useful).
- **Same thing measured:** calibration leaves out a test whose outcome, currency or source differs from the fit config's, and uses one it can't compare with a note. **Rejected:** refusing what can't be compared, which would stop every existing config, since none names a currency or a `data_source`; reading "sales" as money.
- **A synthetic control counts only if it is sound:** no FAIL on the shared convergence standard, and R² above 0 before the test for each treated unit. CausalPy's own score is a Bayesian R², which can't go below 0, so the check computes the ordinary one. Above 0 (better than the unit's own average) is my choice, the weakest bar that still means something; I set it before seeing any test fail it. Results stored before 0.12 lack the figures and stay in use, named.
- **No anomaly check is said** (changes v0.10's choice to say nothing without a `diagnosis_config`): silence read as "none found".
- **Other tests in the history:** placebo windows that overlap a registered test in the design's geos are left out, as the readout already did. Windows just after a test stay, although their 26 comparison weeks include it (a planted 10% drop moved such windows by about 9,900 on business C, against a placebo spread near 7,000); leaving those out too would use up most of a two-year history, so the design counts them in a warning. A test inside the matching weeks is only named: leaving its weeks out would change the matching, and the person can wait or drop the geos.
- **Where:** `design.models_for_design`, `tests_in_history`, `changed_spend_extrapolation`; `registry.measured_for`, `synthetic_control_problems`; `calibrate.model_measures`; `outcomes`; `methods/causalpy_sc.check_problems`; tests `test_design_inputs.py`, `test_calibration_outcome.py`, `test_synthetic_control_checks.py`.

### What couldn't be checked is said, not passed over (2026-12-15)
- **A channel with spend and no touchpoints has no multi-touch return.** **Rejected:** a return of 0, which reads as evidence of no effect. A channel seen only in journeys that didn't convert keeps its 0: there the journeys did see it.
- **A benchmark that didn't converge is still used, and named.** The choice between orders stays on AIC, so no forecast changes. **Rejected:** leaving unconverged fits out of the choice, which would change published benchmarks and could leave none.
- **A creative swap is recorded and never calibrates:** both creatives run at the same spend, and every engine reads a test as outcome per change in spend. A person's own reason for leaving a test out is kept.
- **The dashboard words each refusal itself:** an export's notes are the analyst's record, not client text.
- **Where:** `mta.apply_mapping`, `arima_benchmark.fit_forecast`, `evidence.media_adds`, `registry.SWAP_REASON`, `dashboard.REFUSALS`, `diagnose/checks.py`; tests `test_diagnose_silent.py`, `test_silent_results.py`.

### Grading checks its diagnosis data is the models' data, and refuses (2026-12-15)

- **What:** `grade_dataset` stops when the diagnosis config's CSV isn't the data each model was fitted on: the file it read, the source of its checked derivation, or the source of its checked preprocessing. A model with no recorded fingerprint is graded and named under `not_assessed` (`diagnosis_data_match`).
- **Why:** v0.12 audit, item 35. Grades put that file's data checks beside the models' results, and nothing checked the file; the report refuses the same mismatch for its weekly data.
- **Rejected:** capping the grades instead (the data checks would still describe other data, and a cap can't say which ones are wrong); refusing a model with no fingerprint (exports before fingerprints would stop grading, and the report doesn't refuse them either).
- **Where:** `grading.check_diagnosis_data`; tests in `tests/test_grading_diagnosis_data.py`. The blocked-data test turns the check off, because its models stand in for models fitted on the messy files.

### The predictive check reads a 90% predictive interval, from the export or its backtest (2026-12-15)

- **What:** the hb, PyMC-Marketing and Meridian exporters write each held-out week's 90% posterior predictive interval (`lower_90`, `upper_90`) in `holdout_predictions.csv`. Grading runs the approved check (phase3_evidence.md, 2026-12-10) as written: coverage by `grades.coverage_check`, holdout WMAPE against the same fit's training-week WMAPE by `grades.wmape_check` (national, design decision 3); either failing caps at C. The check reads the graded export's own holdout, or a `backtest` export named for the model in `grading.json`, which must be the same engine on the same data file (fingerprint), or grading stops.
- **Labelled holdouts** (Meridian's, whose KPI scaling includes the held-out weeks) are assessed, with the label in the reason, because the approved rule says so. The backtesting design note says a Meridian backtest should never be scored on the leaky holdout; the two disagree, and I follow the approved rule until I decide otherwise.
- **Why:** the check was never assessed, which capped every channel at C on every business.
- **Rejected:** the interval of Meridian's expected outcome (`expected_vs_actual_data`'s ci_lo/ci_hi): it has no observation noise, so it would fail coverage for the wrong reason.
- **Not changed:** no threshold. No graded fit on C, D or E has a holdout, so no grade changes until their backtest refits are run and named.
- **Where:** `export_common.predictive_band`, `hb_export.holdout_band`, `pymc_export.national_band`, `meridian_export.predictive_draws`/`holdout_band`, `grading.predictive_check`/`backtest_of`; tests in `tests/test_predictive_check.py`, and the leakage tests in `test_hb_fit.py` and `test_pymc_fit.py`.

### Amendment A: the predictive check's WMAPE part passes at 5% too (2026-12-15)

- **Decision:** the WMAPE part passes when holdout WMAPE is at most 1.5× in-sample WMAPE OR holdout WMAPE is at most 5%. The coverage part is unchanged.
- **Why:** with a close in-sample fit (business F: under 1%), the ratio alone fails forecasts that are excellent in absolute terms.
- **Where:** [phase3_evidence.md, Amendments](fitting_plans/phase3_evidence.md#amendments-2026-12-15); `grades.wmape_check`.

### Amendment B: "disagree" needs ranges that don't overlap, or medians of opposite sign (2026-12-15)

- **Decision:** "disagree" (D) only when two healthy engines' 90% ranges don't overlap at all, or their medians have opposite signs. Ranges that overlap but by less than 50% of the narrower one are "inconclusive" (B). The 50% rule for "agree" is unchanged. The same definition is used wherever grading or the report says "disagree".
- **Why:** business F's social ranges overlap 47% and both contain the true value, yet read as D.
- **Order:** "no overlap" and "medians of opposite sign" are checked before "too uncertain to compare" (an ROI below zero always counts as too uncertain, so the sign rule could otherwise never fire). Approved 2026-12-15.
- **Regrade (pre-amendment code against amended, same exports):** business C's search and social fall from C to D in every model and in the headline (their ranges don't overlap; they read "too uncertain", C under R2). Business D: no change. Business E's TV: the agreement part rises from C to B in all three models (20% overlap: "disagree" with Meridian apart, now "inconclusive"), with the true return outside all three models' ranges; TV's grade stays C/C, set by identifiability and the knowledge base, so no grade rises. No threshold was adjusted after seeing this.
- **Edges (my reading, from the review):** ranges that only share an end point don't overlap (no width in common), so they disagree, as before. The median is the median of the same switch-off draws as the 90% range, not the export's point ROI (a mean for Meridian). Without draws the comparison falls back to point estimates as before (a relative gap above 25% disagrees): with no ranges, the amendment has nothing to read.
- **Wording:** the "inconclusive" tag and clauses no longer say "too wide to compare", and the dashboard's legend gives both definitions; approved 2026-12-15.
- **Where:** [phase3_evidence.md, Amendments](fitting_plans/phase3_evidence.md#amendments-2026-12-15); `compare.channel_verdict`, which grading, the report and the dashboard share.

### With a holdout, every export covers the whole analysis period (2026-12-19)

- **Decision:** an export's totals, ROI, contributions and curves cover the whole analysis period, held-out weeks included, for every engine (`export_common.export_weeks`). hb's export follows it; its held-out weeks are out-of-sample for hb.
- **Why:** business F's hb export covered its 144 training weeks and its PyMC-Marketing export all 156, so the README's "\$50k from TV to search" came back "not comparable". PyMC-Marketing exports a fit on every week, matching Meridian's period, as documented in engines.md.
- **Replaces:** the 2026-12-10 (v0.10.0) choice that hb's export covers training weeks only. That fix was for consistency, on the belief that every other engine's export left the holdout out; it didn't hold for PyMC-Marketing. What it protected is kept: return and spend are summed over one mask, and `test_hb_fit.py` checks each channel's spend and the total outcome over the exported weeks.
- **Rejected:** training weeks for every engine. PyMC-Marketing would sum its every-week fit over 144 weeks and no longer cover Meridian's period.
- **Effect on business F:** hb's ROIs move by under 1% (TV 2.656 → 2.641); PyMC-Marketing's and every grade are unchanged.
- **Where:** `export_common.export_weeks`, `hb_export.export_weeks`; `tests/test_same_weeks.py`.

### The optimiser keeps each channel within ±30% of its share of the requested budget unless told otherwise (2026-12-20)

- **Decision:** with no `max_change_pct`, `optimize_budget` keeps each channel within ±30% of its share of the requested budget: its bounds are (1 ± 0.3) × the requested total budget × the channel's share of today's spend. That is Google Meridian's rule and default for fixed-budget optimisation (`spend_constraint_lower` and `spend_constraint_upper` of 0.3, applied to the budget times each channel's historical share). `max_change_pct` changes it, measured the same way, and `"none"` removes it. Approved 2026-12-20.
- **Why:** with no limit, business F's plans cut social by 96% (hb) and 58% (PyMC-Marketing). A plan that drastic shouldn't be the default answer, and the curves have no evidence that far from today's spend. Measuring against the requested budget, not today's spend, keeps any bigger or smaller budget reachable: the limit controls how far the mix shifts, not how much the total can change.
- **One departure from Meridian:** the lower bound is 0.7 × the smaller of the channel's share of the requested budget and its spend today; the upper bound is 1.3 × the share. Meridian's fixed budget must be spent in full. Ours can hold part of a bigger budget back when `min_prob_gain` asks for it (0.12's behaviour), so the default never forces a plan that loses money after spend. With Meridian's floor, business C's hb at 1.5× the budget and a 95% floor had to spend 1.05× today on every channel and ended at −1,303 after spend, against +41,534 for today's plan.
- **How it's stated:** every answer says the limit in plain words (`limit_note`) and names the channels held at it, where the model would go further. The "can't be reached" warning (with the closest plan and `budget_reachable` false) appears only when an explicit `max_change_pct`, with `min_spend`, `max_spend` or the curves' ends, can't reach the budget.
- **Rejected:** no default (0.12.0's behaviour); a default that only warns; ±30% of today's spend (first draft, 2026-12-20): a budget more than 30% above or below today's couldn't be reached at all.
- **Replaces:** the dashboard's Optimiser tab opening on "No limit" when the cautious plan differed there (2026-12-06, v0.6.1). It now opens on the default.
- **Where:** `results.DEFAULT_MAX_CHANGE_PCT`, `results.MMMResults.optimize_budget`, used by the server tool, `compare_models` and `dashboard.default_limit`; `tests/test_optimiser_default_limit.py`.
- **Changed 2026-12-21:** with grades, each channel's default is its grade's buying limit; ±30% stays for a channel without a grade. See the next entry.


### The optimiser's default limit is each channel's grade's buying limit (2026-12-21)

- **Decision:** with no `max_change_pct`, each channel's limit is its headline ROI grade's buying limit (A 30%, B 15%, C 5%, D 0% by default, or `buying_limits.json` beside `models.json`, read through `grading.read_buying_limits`), applied with the same Meridian share rule and the same floor as the flat default. A channel the grades don't list, or every channel when there is no grades file, keeps ±30% (`DEFAULT_MAX_CHANGE_PCT`), and `limit_note` says so. `max_change_pct` still sets one limit for every channel. Approved 2026-12-21.
- **Choices made in implementing it (after review, mine):** the grades are the ones `grade_models` last wrote by default for the models folder (`grades_output/`, or the user folder for the bundled sample), else the folder's own `grades.json`, so grading in chat changes the next plan; the dashboard reads them the same way (one function, `grade_limits.for_models_folder`), or the run file's grades. A channel listed in the grades without a grade (no model passes health) gets D's limit, not 30%: a check that can't be done never loosens what may be done. The buying limit is written as a step per quarter; the optimiser reads it as how far the plan may move a channel.
- **Why:** the grades already say how far each channel's figure can be acted on (the buying limit beside each grade); a default plan that moves a C or D channel 30% contradicts the grade shown beside it.
- **How it's stated:** `limit_note` gives the limit per grade, names any channel without a grade, and names each held channel with its limit and grade (a D channel is "held at today's share"). `optimizer.max_change.by_channel` gives each channel's grade and limit; `share` is the one limit every channel has, null when they differ. The dashboard's Optimiser tab offers "By grade" and opens on it when the page has grades.
- **Rejected:** the curve grade (the buying limits are written against the headline ROI grade); the grades file's own record of the limits (the instruction was buying_limits.json where present); a dashboard without grades showing a "By grade" tab equal to ±30%.
- **The grades must be for the models loaded (2026-12-21, asked for after review):** every loaded model must be a graded export fitted on the same data (`grade_limits.grades_check`). `grade_models` now records each graded export's data fingerprint (from its `model_info.json`) beside its export path and engine, and the loaded model's fingerprint must equal it. Which graded export a model is comes from the export path, resolved from the graded folder the file names (export paths are relative to it, not to the grades file; a review found C's `hb_fit` label would otherwise resolve to F's own folder), or by export name and engine where that folder can't be found (the bundled sample's grades in the user folder). Grades for other models are ignored: every channel keeps ±30%, and the note says "Grades on file (…) are for other models (…); using 30%". Grades without fingerprints (written before 0.12.1) can't be confirmed and get the same 30%, saying so. The committed grades of C, D, E and F were written again with the fingerprints; nothing else in them changed (checked field by field against the previous files). A run file's grades (the dashboard with `--run`) aren't checked here; the report checks them (`check_grades_match`).
- **Not checked:** grades are per channel, pooled over the healthy models, so a model that failed health and a geo's own plan get the national pooled grade's limit.
- **Changes:** the default of 2026-12-20 (±30% for every channel) stays the fallback.
- **Where:** `grade_limits.for_models_folder`, `read` and `from_grades`, `results.MMMResults.optimize_budget(channel_limits=)`, `server._grade_limits`, `compare.optimizer_directions`, `dashboard.page_limits` and `GRADE_LIMIT`; `tests/test_limit_by_grade.py`.

### Grading reads the experiment tools' registry; records left in the package are moved, not read in place (2026-12-20)

- **Decision:** grading finds the registry through `registry.registry_dir`, the function `design_experiment`, `analyze_experiment`, `list_experiments` and calibration use: the folder given, else `MMM_EXPERIMENTS`, else the user folder's registry for a packaged sample, else `<models>/experiments`. Registry records an earlier version left inside the installed package are moved to the user folder by the existing checked move (`registry.move_out_of_package`: every file's checksum checked before the original is taken out; an existing user registry is never merged into, the package's copy goes beside it under a dated name and the message names both). Grading then reads the user folder only.
- **Why:** on the installed sample grading read `experiments/` inside the package while the experiment tools saved to the user folder, so an analysed, registered test never counted in the grades. There was a second failure: `grade_models` checks its output folder through `registry_dir()` first, which moved the package's records out before grading read the package folder, so records left there were never graded either.
- **Rejected:** reading both folders. The grades would count tests that `list_experiments`, `get_experiment` and calibration can't see, and a test registered in both would need a rule for which revision wins. Falling back to `<models>/experiments` when `MMM_EXPERIMENTS` isn't a folder was dropped for the same reason: the experiment tools write to `MMM_EXPERIMENTS` and never read that fallback.
- **Planned tests:** a registered test with no lift (or interaction) yet is left out of every component and named in grades.json (`not_assessed.planned_tests`), the summary and the `grade_models` answer (`not_graded_yet`), never skipped silently. This settles the first half of the v0.12.1 open item on grading's test records, below.
- **Where:** `grading.experiments_folder`, `grading.has_result`, `grading.planned_note`, `grading.experiment_component`, `grading.grade_models`; `tests/test_grading_registry.py`.

### Grades answer four questions, and the weakest answer sets the grade (2026-12-20)

- **Decision:** every channel's grade is explained as four answers:
  - Did the model pass its checks? Passed / Review / Failed;
  - Can the data separate this channel? Clear / Blurred / Blind;
  - Do the models agree? Agree / Mixed / Disagree;
  - Has a test confirmed it? Confirmed / None / Contradicted.

  The weakest answer sets the grade: A Confident, B Likely, C Unclear, D Unreliable. Each answer word is a label over the level today's rules compute, so no grade changes. Because one answer can hold the grade at different letters, the reason is always shown next to the answer ("Mixed: ranges overlap 42%"). Every answer also says what was found, the evidence and the fix, with the run's numbers. Approved 2026-12-20, with changes to the draft.
- **Buying actions:** A acts on the curves, B acts in steps, C holds spend until the fix is run, D isn't used for budget. Their default limits are 30%, 15%, 5% and 0% of that channel's current spend per quarter, configurable in one file beside `models.json`, and every answer states the limit it used.
- **Leaving an engine out:** it needs a written reason. The exclusion and the original grade are shown wherever the grade appears. It can't bring back a model that failed its checks, and it can't raise a grade above B.
- **Rejected:**
  - "Unclear" as question 3's middle answer (it is grade C's name);
  - one letter per answer (it would move grades: ranges overlapping by less than half B → C, a test that can't count C → B);
  - an exclusion ceiling of the original grade plus one step.
- **Where:** `docs/design/grades_framework.md`. Built 2026-12-20 in grades.json (a `questions` block per model and channel and per headline, with `grade_words`, `next_step`, `buying`, and a top-level `buying_limits`), the grade tool's answer and grades_summary.md: `grades.answer_questions`, `grades.headline_questions`, `grades.buying_limits`, `grades.exclusion_ceiling`, `grading.component_words`, `grading.question_evidence`, `grading.check_exclusions`. Exclusions are read from grading.json's `exclude` ({channel: {model: reason}}). `tests/test_grades_questions.py` holds every grade on C, D, E and F to `tests/fixtures/grades_before_questions.json`. Built 2026-12-21 (0.12.1): the report's four answers, in the client wording I approved in `docs/design/grades_wording.md` (`report.answers`; a table page after each graded deep dive), and the dashboard's Evidence grades tab, which keeps grades.json's wording for the rows but takes the buying line and the next steps from the report's function, so the two can't give different steps.

### A channel whose return depends on the prior is capped at C (2026-12-20)

- **Decision:** each hb and PyMC-Marketing fit gets three refits, each loosening one prior with data, seed and sampler settings unchanged:
  - ROI: the log-scale σ of each channel's ROI prior doubled (0.9 → 1.8), median kept;
  - carryover: each Beta(a, b) keeps its mean, with a + b cut to 4 and neither below 1 (business F: TV Beta(5.42, 4.31) → Beta(2.23, 1.77); the shared short-carryover Beta(1, 8.4) → Beta(1, 3));
  - saturation: the spread doubled, median kept (hb's half-saturation sdlog 0.7 → 1.4; PyMC-Marketing's lam Gamma(3, 1) → Gamma(0.75, 0.25)).

  A channel's check fires when, in any refit, its posterior median switch-off ROI moves by more than 25% of the original fit's 90% interval width. It then caps identifiability at C ("Blurred"), and the reason names the prior and the move. Approved 2026-12-20, before any sensitivity refit was run.
- **Why:** the 25% threshold is the one approved before any fit on 2026-12-10, kept so it isn't chosen after seeing results. Monte Carlo error is far below it: with bulk ESS at least 400, a median's standard error is about 0.06 posterior standard deviations, against about 0.8 for 25% of a 90% interval. One prior per refit says which prior the answer depends on.
- **Can't be judged:** a refit that fails the convergence standard, or doesn't run, makes the check "not assessed" for that fit, with the reason, and caps nothing. This is an exception to the 2026-12-13 rule (a check that can't be done caps at C): a refit with loosened priors can fail to converge for reasons that say nothing about the original fit. A fit whose sensitivity was never requested stays a note ("prior sensitivity: not run"), so no existing grade changes until refits are run.
- **Acceptance on business F (judged once):** the rule must flag online video and must not cap TV, search or social. If it fails, the check ships in 0.12.1 as a note only, with no cap, the result is recorded here, and nothing (threshold, priors, seed) is retuned this release.
- **Cost:** 3 refits × 2 engines on F (6 fits); the first is timed before the rest start.
- **Rejected:**
  - loosening all three priors in one refit (it can't say which prior matters);
  - a flat Beta(1, 1) carryover (it moves every channel's centre: a different prior, not a looser one);
  - a threshold on the relative change in ROI (it ignores how precisely the channel is measured);
  - Meridian and Robyn for now (Meridian needs an AVX2 run, and Robyn has no posterior).
- **Supersedes:** "Runs: once on D and E" in `docs/fitting_plans/phase3_evidence.md`, and the 2026-12-20 clarification's listing of prior sensitivity as a note, for fits where the refits were run.
- **Where:** `docs/design/prior_sensitivity_threshold.md`. No code yet. Cite Gelman et al. (2020), Bayesian workflow, arXiv:2011.01808.

### A refit at REVIEW gets one rerun with more tuning; refits run with the prior gate off (2026-12-21)

- **Decision, the rerun:** a sensitivity refit whose health is REVIEW on the convergence standard is rerun once with more tuning, with the same seed: tune 3000 and `target_accept` 0.99, the rule used for hb on business C. It is judged if the rerun passes; otherwise the check is not assessed for that refit and caps nothing. A refit at FAIL, or one that doesn't run, is not assessed, as decided on 2026-12-20. Decided before any refit's ROI moves were looked at: the only refit run so far, hb's ROI refit on business F, took 5.8 minutes and came back at REVIEW (R-hat 1.013, 0 divergences, bulk ESS 852).
- **Decision, the gate:** sensitivity refits run with the prior predictive gate off. The gate is still computed and written to the refit's `prior_check.json`. A loosened prior is a probe of how much the answer leans on the prior, not a model anyone would use, and the gate exists to stop unbelievable priors from becoming the model. On business F, doubling hb's ROI σ puts media's prior share at 3%–137% of revenue (90%), so with the gate on, the ROI refit would never run.
- **Rejected:** judging a REVIEW refit as it stands (the 2026-12-20 decision judges refits that meet the standard); counting REVIEW as not assessed with no rerun (it throws away a refit that more tuning could settle, as on business C); keeping the gate on (it would make the ROI check impossible to run).
- **Where:** `rapid_mmm.prior_sensitivity` (`retune`, `refit_config`), `scripts/prior_sensitivity.py`.

### Prior sensitivity failed its acceptance test on business F and ships as a note (2026-12-21)

- **Result, judged once:** of the six refits, hb's ROI refit stayed at REVIEW after its rerun (R-hat 1.013 → 1.016) and so did its carryover refit (1.014 → 1.013), so both are not assessed. hb's saturation refit passed on its rerun (1.010), and PyMC-Marketing's three passed first time (1.004–1.008). No refit had a divergence. No judged refit moved any channel's median switch-off ROI by more than 7% of its 90% range, against the 25% threshold. TV, search and social weren't flagged, as required, but online video wasn't flagged either, so the check failed.
- **Decision:** as approved on 2026-12-20, the check ships in 0.12.1 as a note: `prior_sensitivity.CAPS_GRADE` is off, a move over the threshold is listed in the grades as "flagged" and caps nothing, and nothing (threshold, priors, seed) was retuned. Business F's grades are unchanged (every channel B). They now list each channel's result and the two hb refits that weren't assessed.
- **What it says:** online video's understatement doesn't show up as prior sensitivity in the refits that could be judged. PyMC-Marketing's carryover refit moved it 2% of its range, and its ROI refit 5%. That fits the later diagnosis (2026-12-21, "Business F's online video: the shared short-carryover prior isn't the cause"): the data, not the priors, sets online video's answer, and its likeliest cause is the curve's shape. A bias the models share stays something only a geo test shows.
- **Where:** `rapid_mmm.prior_sensitivity` (`CAPS_GRADE`, `NOTE_ONLY`, `channel_verdict`), `grading.grade_dataset`, `data/business_f/{hb_fit,pymc_fit}/prior_sensitivity.json`, `data/business_f/prior_sensitivity/configs/`, [business_f.md](datasets/business_f.md#prior-sensitivity-2026-12-21). `tests/test_prior_sensitivity.py` keeps the capping path tested with `CAPS_GRADE` on.
- **Clarified while building:** the 2026-12-20 entry's "median kept" holds for the ROI prior and hb's half-saturation. PyMC-Marketing's lam Gamma(3, 1) → Gamma(0.75, 0.25) keeps the mean (its median falls from 2.67 to 1.82), as the approved parameters give. A refit whose setting the model wouldn't read is refused (`refit_config`): a wider ROI prior without `effect_prior: roi` (business C's and D's hb configs), or a carryover Beta already at a + b ≤ 4 (hb's default Beta(2, 2)). Such a refit would be the original fit again and read as a pass.


### A live A/A period before a geo test: 2 weeks, or 4 with a weak point (2026-12-21)
- **Decision:**
  - `design_experiment` proposes running every group unchanged before the test: 2 weeks (optional), or 4 (recommended) when the design has a balance warning, no reliability check, or fewer than 20 effective placebo windows.
  - The A/A passes when every region reports a changing, non-zero outcome and each group's gap lies inside the central 95% of the placebo null at the A/A's own length, built from the weeks before it. A 2×2 test compares each changed group with the unchanged one, at 5% ÷ 3 each.
  - The planned test starts after the A/A weeks.
  - The result is stored on the planned test's own record as `aa_check` (passed, failed or skipped) and is never used for calibration or grades.
- **Reason:** the A/A catches tracking, region set-up and data-feed problems before spend changes. The test's statistics are already covered by the placebo windows, so a short A/A is enough. A 5% alarm matches the false positive rate a design must meet (`MAX_FPR`).
- **Rejected:**
  - An A/A as long as the test: the placebo windows already measure its error.
  - A registry design type "aa": the result belongs to the planned test.
  - Scaling the test-length null down: the null is built at the A/A's own length instead.
- **Where:** `design.aa_length`, `aa_period`, `aa_check`, `aa_pairs`; `analysis.read_aa`, `plan_record`; `server.analyze_experiment(aa=…)`; [aa_checks.md](design/aa_checks.md).

### An early read says it is one (2026-12-21)
- **Decision:** a test read over fewer weeks than it was designed for starts its answer with a warning. The warning gives the weeks read against the weeks designed, the design's assurance (worked out for the designed length) and the read's own interval. Records keep the designed weeks through every revision; a hand-entered record is judged against its own window.
- **Reason:** before, an interim read was kept out of calibration (`window_note`) but said nothing about what the shorter length costs.
- **Rejected:** recomputing an assurance at the shorter length: the read's own interval is the measured answer.
- **Where:** `analysis.early_read`; [aa_checks.md](design/aa_checks.md) part 3.

### The model's A/A check: a channel that does nothing, on E and F (2026-12-21)
- **Decision:**
  - Each business gets a fake channel: TV's weekly spend with its 4-week blocks shuffled, a separate seeded shuffle per region, taking the first seed from 0 whose within-region correlation with every channel, control, season and trend is at most 0.1 (0.16 on business E).
  - hb and PyMC-Marketing refit with it on their shipped configs. The prior gate is off for these fits only. Seeds and criteria were fixed before any fit:
    - P1: the posterior median ROI is at or below the prior median.
    - P2: the 90% interval for its share of revenue reaches below 0.5%.
    - P3: no real channel's median ROI moves more than its own posterior sd.
  - The fits stay outside the repository; only `data/business_<x>/aa_check/<engine>.json` is committed.
- **Reason:**
  - A channel moved in time stays seasonal: TV correlated at least 0.29 with the season on D and 0.20 on E at every shift.
  - With 4 regions, chance correlations alone reach about 0.16 (2 / sqrt(4 × 39 blocks)).
  - A TV-sized extra channel takes media's prior share past the gate's 30%, and the gate guards a business's real priors.
- **Rejected:**
  - Shifting the channel in time: the plan's first idea.
  - A smaller source channel to keep the gate: a TV-sized channel is the harder test.
  - Business D: its shipped fits fail the convergence standard and take about an hour each, so P3 against them couldn't be judged.
- **Where:** `rapid_mmm.fake_channel`, `scripts/aa_model_check.py`; [aa_checks.md](design/aa_checks.md) part 2.

### Business F's online video: the shared short-carryover prior isn't the cause (2026-12-21)
- **Decision:** I withdraw the 0.12.0 explanation (business F's online video is 11% low in hb and 15% low in PyMC-Marketing because both configs give it the short-carryover prior Beta(1, 8.4)), here and in "Business F is the default sample" above. The likeliest cause is the fitted curve shape, and the two models may be low for different reasons. No fit, grade or default changes.
- **Evidence** (diagnostic refits outside the repository, PyMC-Marketing only, seed and settings as shipped):
  - Same thing measured: over the exports' 156 weeks and spend (7,534,625), the true switch-off ROI is 1.9000 planted, 1.9031 with noise and 1.9056 counting the carryover tail; the models give 1.6837 (hb) and 1.6132 (PyMC-Marketing). Gap closed: none.
  - Carryover: fitted 0.29 (90% 0.22–0.36) in both models against a true 0.35, the same normalised geometric form; at 0.29 the true ROI would be 1.878 (−1%). A refit with the prior centred on 0.35 (Beta mean 0.35, a + b = 9.4) passed health (R-hat 1.009, 0 divergences) and moved online video to 1.640, its carryover to 0.310: under a tenth of the gap.
  - ROI prior: online video's prior switch-off ROI median is 1.08 (PyMC-Marketing) and 1.12 (hb); its posterior is about 7% of the prior's width. A refit with the prior median moved to 1.9, same spread, passed health (R-hat 1.004, 0 divergences) and gave 1.610: no change.
  - Confounding: online video's spend correlates at most 0.04 with any column.
  - Curve shape: the generator and both models use the same logistic saturation and normalised geometric carryover. The generator's half-point is per region (0.8 × that region's mean on-air spend); both models fit one bend per channel. Fitted lift ÷ true lift at 0.25×, 1× and 3× today's spend: hb 0.85, 0.886, 0.944; PyMC-Marketing 0.81 to 0.915. Marginal ROI at today's spend: true 1.36, hb 1.29, PyMC-Marketing 1.25. PyMC-Marketing's λ for online video is 2.44 (90% 1.56–3.27) against a true 3.20 (regions 2.14–4.03) in its units: 0.76, a curve too straight, against 0.87–1.16 for the other channels. hb's half-saturation is 1.09 (0.87–1.42) against a true 1.58 (regions 1.43–1.90), with its prior centred at 1.67: a curve that bends too early, the opposite direction, so hb's shortfall isn't explained.
- **Rejected:** retuning online video's priors on F (it would fit the answer key); calling the cause identified (it isn't, for hb).
- **Where:** [business_f.md](datasets/business_f.md#why-online-video-is-low-corrected-2026-12-21), CHANGELOG Unreleased "Corrected", README. The sample note in `server.py` still names the shared short-carryover assumption; changing it is a code change, left for its own PR.

### Two promises move from 0.12 to 0.13 (2026-12-21)
- **Decision:** 2026-12-21: the hidden-demand check and the PyMC-Marketing reparameterization move from 0.12 to 0.13 (0.12.0 shipped without them).
- **Why:** v0.12 was about installing and starting, and its analytical items moved to v0.13 ([v0.12 plan](fitting_plans/v0.12_plan.md)). 0.12.0's PyMC-Marketing exporter still fits the library's own `LogisticSaturation`.
- **Kept as written:** the 2026-12-11 entry on planted checks still says "a reparameterization (v0.12)"; this entry replaces that version.
- **Where:** [validation.md](validation.md#limitations), the two limitations rows.

### What raises a grade comes from the four answers (2026-12-22)
- **Decision:** 2026-12-22: `next_step` and `raise_grade.action` are the first of the weakest answers' fixes, in question order; the others are `raise_grade.also_needed`. Round 2's mapping from `set_by` to an action, and its list of reasons with no action (`unmapped`), go.
- **Why:** the two fields named different steps (business E's online video: the backtest, and "run a test", which wouldn't lift its C alone). Every reason holding the grade has a fix in the answers, so nothing is left unmapped.
- **Rejected:** taking `next_step` from `raise_grade` (fewer slide changes, but it keeps naming a test where a test alone doesn't raise the grade).
- **Consequence:** the report's plan reads each step's kind (`grades.fix_routes`); D's and E's executive summary, questions and roadmap change, and no grade letter does. A channel whose test on record can't count (set aside, or its design stops it counting) is planned as "a new" test (E: "Design a new TV test", "Run the new TV test").
- **Every fix has a kind or is listed without one** (`FIXES_WITHOUT_ROUTE`): a step a test can stand in for ("…, or run a test") isn't a test the plan schedules; a test holds every fix grading writes to one list.
- **Where:** `grades.weakest_fixes`, `grades.raise_grade`, `grading.grade_dataset`, `report/business.py` (`Facts.routes`).

### Grades record the fit, not only its data (2026-12-22)
- **Decision:** 2026-12-22: grades.json records each model's `fit_identity` (config hash and data fingerprint) when its export has one, and the optimiser's grade limits refuse grades whose config hash differs from the loaded export's on the same data. Where either side records none (C, D and E's exports, fitted before v0.12), the data fingerprint alone decides.
- **Why:** with the fingerprint alone, a refit on the same data with other priors or another seed reused the old grades.
- **Known gap:** a refit with the same config and seed reads as the same fit; Meridian isn't seed-reproducible on CPU.
- **Where:** `grading.grade_dataset`, `grade_limits.grades_check`, `results.MMMResults.fit_identity`, `export_common.config_sha256`.

### Meridian's holdout: train-only KPI scaling by a patch, not a forecast fit (2026-12-22)
- **Decision:** 2026-12-22: business F's Meridian notebook fixes the KPI scaling leak by patching Meridian's `KpiTransformer` in the fit's own process: after Meridian computes the KPI's mean and standard deviation over every region and week, they are replaced by the training weeks' values. Five checks run before any sampling (numpy reproduces Meridian's own numbers without the fix; with it the numbers are the training weeks'; scaling held-out revenue by 1.5 leaves them unchanged; `forward()` uses them and `inverse()` undoes it; the fix's held-out weeks are Meridian's own holdout), and a failed check stops the fit. The results go in `train_only_scaling.json` beside the export.
- **Why:** Meridian's holdout masks only the likelihood, so its KPI scaling reads the held-out weeks ([holdout leakage](learnings/holdout-leakage.md#audit-of-the-other-engines)). The patch keeps one fit per Meridian version, and the exporter only reads its record.
- **Rejected:** the [v0.11 plan](fitting_plans/v0.11_plan.md)'s route (phase 1 item 5, from the v0.8 note), a second fit on the training weeks only scored by forecasting forward: it needs Meridian to predict weeks it wasn't fitted on, which hasn't been probed.
- **Not yet true:** ~~the notebook hasn't been run end to end.~~ *Run on Colab 2026-12-22:* both fits finished, but neither was ready to commit ([its README](../examples/meridian_business_f/README.md#first-colab-run-2026-12-22)). *2026-12-23:* the second run's 2.2 fit is committed (see "Meridian joins the default sample" below). Only the KPI's scaling is fixed (media and controls are still scaled over all 156 weeks, which uses no held-out revenue). ~~The exporter still writes "Not a clean holdout" on a fixed fit, so grading can't tell it from a leaky one.~~ *Done 2026-12-22, for 0.12.2:* the exporter reads `train_only_scaling.json` and says "Train-only KPI scaling applied" (`kpi_scaling_train_only`) when every check passed and the model's own KPI scaling is the training weeks' numbers in the file (`meridian_export.train_only_scaling`). On a re-export the driver's patch gives any loaded model that scaling, so the file also records the saved model's sha256 and the driver refuses another model, or a file from before this change, which records none. I rejected calling such a holdout clean: Meridian's total-KPI prior inputs still use every week, so `holdout_clean` stays false and tools keep the caveat; comparisons and grading put "Not a clean holdout." before it (`health_rules.holdout_label`).
- **Where:** `examples/meridian_business_f/fit_meridian_f.py`, [its README](../examples/meridian_business_f/README.md#the-train-only-kpi-scaling-fix).

### Meridian's yearly seasonality: Fourier pairs as controls (2026-12-23)
- **Decision:** 2026-12-23: `seasonal_controls: k` in a Meridian fit config adds k yearly sine and cosine pairs (period 52.18 weeks) as control variables, default 0. On business F I use 2, the number in hb's and PyMC-Marketing's configs (`yearly_seasonality: 2`).
- **Why:** Meridian has no seasonal term, and its baseline is flat after the last training knot: its first business F fit under-predicted all 12 held-out weeks (WMAPE 7.5%, against 1.3–1.4%) and failed the posterior predictive check.
- **Rejected:** columns in the data file, which would change the export's data fingerprint and stop it counting as the same data as hb and PyMC-Marketing (the pairs go to a temporary copy instead); knots inside the holdout, which no training week informs.
- **Best case on F:** `scripts/generate_business_f.py` makes F's season from these same terms (period 52.18 weeks, one yearly and one half-yearly wave), so a better holdout there isn't evidence that 2 pairs suffice on real data. hb and PyMC-Marketing have the same advantage.
- **Not yet true:** ~~no Meridian fit has used it, so it isn't known whether it clears the posterior predictive check.~~ *Done 2026-12-23:* with 2 pairs and 2,000 adaptation draws, business F's fit passes that check, its holdout WMAPE is 1.2% (it was 7.5%) and its R-hat 1.009. The 13 knots also follow the year in the training weeks ([lesson](learnings/engines.md#a-129-week-baseline-already-carries-the-year)), so sampling may get harder; the knots stay at 13 for now, so that only the seasonality changes.
- **Where:** `meridian_export.seasonal_controls`, `examples/meridian_business_f/`.

### `rapid-mmm setup` gives each engine its own environment (2026-12-22)
- **Decision:** 2026-12-22: `rapid-mmm setup <engine>` makes `.venv-<engine>` in the current folder (or `--env PATH`), installs the running version there with the installer rapid-mmm came by (uv, or venv and pip), and runs doctor's check of that engine with the new environment's Python, waiting up to 300 seconds. It asks first, changes only environments that hold its marker file, and never changes the rapid-mmm that runs it.
- **Why:** on Windows an install over a running rapid-mmm can leave it without its packages, and a plain retry can report success ([measured](learnings/tooling.md#an-installed-package-can-still-fail-to-import)). PyMC-Marketing and Meridian can't share an environment anyway.
- **Rejected:** adding the extra to the running install (`uv tool install`), for that reason; installing R's Robyn package, which stays with the user; repairing or deleting an environment setup didn't make; reinstalling a working environment to match the version, which setup reports with the update command instead.
- **Not yet true:** Meridian's setup hasn't been run for real (this laptop's CPU lacks AVX2), nor any engine's on macOS or Linux.
- **Where:** `cli/engine_setup.py`, `cli/doctor.engine_check`, [commands.md](commands.md#setup).

### Three design notes: what is settled (2026-12-23)
- **The prior predictive check** ships as a trial shown nowhere until the PyMC-Marketing priors are fixed ([design](design/prior_predictive_check.md); the rule and its result are in the next entry).
- **Recovery on the user's own data (0.13)** may cap question 2 ("Can the data separate this channel?") at C, for "Can't tell" and "Not recovered", if its acceptance test passes (cases 1 and 2 in the [design](design/recovery_on_own_data.md#acceptance-test)). If the test fails, it caps nothing. A pass never raises an answer.
- **The fingerprint secret** is copied by hand across machines ([design](design/data_changes_since_last_fit.md#the-secret)). It travels apart from the exports, since whoever has both can test guesses. Rejected: building anything to share or sync it.
- **Still open:** the choices marked **Decision** in the recovery, data-changes and [rolling holdouts](design/rolling_holdouts.md) designs.
- **Where:** recovery is a design only. The fingerprints are built: see "Exports hold keyed fingerprints of the data, not figures" below.

### Can the priors produce sales like yours? The rule, fixed before any result (2026-12-23)
- **Decision:** 2026-12-23: every hb and PyMC-Marketing export also simulates sales histories from its priors and compares them with the observed one. I wrote this rule down before scoring any business with it, and it doesn't change after a result.
  - **Draws:** 1,000 histories, seed 0 (always, whatever the fit's seed), over the weeks the exported fit is fitted on (hb: without the holdout; PyMC-Marketing: every week, since its exported fit is the one on every week), each including the model's own weekly noise, summed to the national week and divided by the observed mean of those weeks.
  - **Part 1, reach:** four facts of the national line, each needing the observed value inside the 1st to 99th percentile of the simulated ones: swing (standard deviation), week to week (median absolute change), peak (highest week minus the median week), drift (mean of the last 52 weeks minus the first 52; not assessed under 104 weeks).
  - **Part 2, sense:** at most 5% of simulated region-weeks below zero, and at most 5% of simulated histories averaging more than three times the observed sales.
  - **Result:** "fail" when any part fails, "pass" when every assessed part passes, "not assessed" with the reason when it can't run.
- **It is a note:** it caps nothing, changes no grade and stops no fit, with `prior_gate: true` or without. The media-share check (`priors-imply-absurd-media-share`, 1–30%) is separate and keeps its cap at D.
- **Settled here because the design left them open:** region-weeks a config excludes (`exclude_geo_weeks`) are left out of the observed and the simulated sums alike, since the model isn't asked to explain them. The priors are the config's own, without any lift test or experiment likelihood.
- **Why these numbers:** they are my choices, not published limits. The 98% range fails only a history the priors make very unlikely; 5% is "mostly possible".
- **Acceptance test, judged once, seed 0, both engines unless named:** (1) business F's shipped configs pass every part; (2) business D's `hb_plan.json` and `pymc_plan.json` pass every part; (3) business D with PyMC-Marketing's default priors (`configs/pymc.json` with `geo_pooling: {"sd": 0.2}` added, nothing else) fails part 2; (4) a copy of F with every region's December 2024 sales multiplied by 10 fails part 1 on the peak, observed above; (5) the same draws scored twice give identical results.
- **What I knew beforehand:** row 3's media share (308% to 1,568% of revenue, 0.10). hb's region baselines have a Normal(1, 0.5) prior, and F's PyMC-Marketing config keeps the library's Normal(0, 2) intercept, which allows negative baselines, so rows 1 and 2 may fail on sales below zero. If a row fails, the failure is recorded here and no threshold, prior or seed is retuned in this release.
- **Checked first:** PyMC-Marketing 1.5.0 (PyMC 6.4.0) simulates sales from the priors for a new and a saved model, with and without a time-varying intercept. On made-up data the simulated line minus the model's own parts is its noise (mean 0.00, sd 1.00 in units of `y_sigma`).
- **Rejected:** a cap at C now (it needs the acceptance test and a release of use first); regional facts (18 regions would raise false alarms); stopping a fit on a failure (a deliberate experiment with loose priors should still run).
- **Acceptance result (2026-12-23, after the rule above; nothing retuned):** the acceptance test **fails**: rows 1 and 2 fail in both engines and row 4 fails in PyMC-Marketing. Row 3, row 4 in hb and row 5 hold. Ranges are the simulated 1st to 99th percentile, as shares of average weekly sales.

  | Row | Engine | Swing | Week to week | Peak | Below zero (limit 5%) | Over 3× (limit 5%) | As written? |
  |---|---|---|---|---|---|---|---|
  | 1, business F passes | hb | 0.07, range 0.13–0.65 | 0.02, range 0.03–0.10 | 0.12, range 0.22–1.83 | 4.7% | 0.0% | no |
  | 1, business F passes | PyMC-Marketing | 0.07, range 0.63–2.02 | 0.02, range 0.38–1.54 | 0.13, range 1.45–5.50 | 49.2% | 0.0% | no |
  | 2, business D plan passes | hb | inside | 0.05, just under its range | inside | 7.7% | 0.0% | no |
  | 2, business D plan passes | PyMC-Marketing | 0.19, range 0.79–2.27 | 0.05, range 0.47–1.62 | 0.46, range 1.85–5.91 | 41.2% | 0.0% | no |
  | 3, D's default priors fail part 2 | PyMC-Marketing | | | | 48.8% | 51.9% | yes |
  | 4, F with a tenfold December fails above | hb | | | 7.72, range 0.22–1.83 (above) | | | yes |
  | 4, F with a tenfold December fails above | PyMC-Marketing | | | 7.88, range 9.96–38.67 (below) | | | no |

- **What the failures say:** PyMC-Marketing's priors allow sales far more variable than either business's, and often impossible ones. hb's do so on F only; on D hb misses narrowly, on week to week and on sales below zero. Drift is inside its range in rows 1 and 2. These figures, and the ones below, came from scripts I ran by hand and didn't commit; the tests repeat only PyMC-Marketing's row 1. On F I looked at why, after the result: without PyMC-Marketing's weekly noise the share below zero stays at 49.2%, and with the intercept held at the observed level it is still 31.6%, so the intercept is part of the cause and something else, not yet isolated, is the rest (the controls are my first suspect). The noise is most of the week-to-week range (0.38–1.54 with it, 0.04–0.32 without). In hb, of the season, controls, trend and noise taken out one at a time, the yearly season matters most for the swing (0.13–0.65 with it, 0.05–0.48 without).
- **Decided after the result (2026-12-23): a trial, not a note.** With today's priors every export like F's or D's would say "fail" in either engine, and a warning on every model says little about any of them. So the exporters still compute the check and record its numbers in `prior_check.json` under `prior_predictive_trial` (`priors.record_trial`), and nothing shows it: not `get_model_health`, `grade_models`, `grades_summary.md`, `rapid-mmm health`, the dashboard, or a fit with `prior_gate: true`. This replaces "It is a note" above; the rule and its thresholds are unchanged. If it is ever shown, a pass says "the priors can produce sales like yours" and no more: row 4 shows that loose priors can't flag a wild history.
- **Coverage:** the block is written wherever an exporter writes `prior_check.json`, so an hb Hill model, a PyMC-Marketing model without geo pooling and a PyMC-Marketing re-export without `--config` (unless it keeps the fit's own file, below) have none. From 0.12.4 a PyMC-Marketing model without geo pooling has one, when the command is given its config ([issue 171](#pymc-marketings-starting-assumptions-are-checked-whatever-the-curves-and-regions-2026-12-30)).
- **Last step of a fit:** the simulation takes a while, so the fit and export commands run it after everything else is saved; stopping it loses only the trial block.
- **Fixed on the way:** `write_export` clears an older `prior_check.json` first. A re-export that writes none kept another fit's file, and grading read its media share as the new model's (0.12.1). A PyMC-Marketing re-export without `--config` puts the file back when the fit record inside it is the model's, so a D cap isn't lifted by exporting again; a re-export that fails part-way puts it back too. The fit writes that record from 0.12.2; a file without one (0.12.1's, or one from a re-export with `--config`, whose config wasn't checked against the fit) is removed, and the command says so. From 0.12.4 such a config is checked against the model ([issue 171](#pymc-marketings-starting-assumptions-are-checked-whatever-the-curves-and-regions-2026-12-30)), but its file still has no record, so it is still removed.
- **Next step:** commit the scoring script with its output, then diagnose which part of PyMC-Marketing's model gives the negative sales on F (intercept, controls, season, media, noise), one part at a time. Then write a new rule down here before scoring anything with it, and judge it on business E, which this check hasn't scored. No threshold, prior or seed changes until then.
- **Where:** `rapid_mmm.priors` (`sales_check`, `SALES_KEY`, the constants), `hb_export.prior_sales`, `pymc_export.prior_sales`, `export_common.OPTIONAL_FILES`. Tests: `tests/test_prior_sales.py` (`test_nothing_a_user_sees_reads_the_trial`).

### Business C's bundled configs name their data from their own folder (2026-12-23)
- **Decision:** 2026-12-23: `pymc_before.json`, `robyn_before.json` and `meridian_before.json` in `data/business_c/configs/` name their CSV relative to the config's folder (`../weekly.csv`, `../meridian_weekly.csv`), as `diagnosis/config.json` already did. The engine readers are unchanged.
- **Why:** they said `data/business_c/weekly.csv`, a path from the checkout's root. From an installed package (`rapid_mmm/sample_data/business_c/`), `rapid-mmm check` on them said the data file was gone. `check` and `doctor` try the config's folder first (`cli.common.missing_csv`), so the relative path is found wherever the package is.
- **What else changed:** `scripts/numpyro_timing.py` resolves the config's `csv_path` against the config's folder before handing it to PyMC-Marketing, which reads from the working folder. Business C's exports carry no `fit_identity`, so no export's same-fit check changes.
- **What it costs until the follow-up lands:** PyMC-Marketing, Robyn and Meridian still read `csv_path` from the working folder (`pymc_export` reads it with `pd.read_csv` as given, Robyn's reader likewise, and `calibrate.pull_for_fit` resolves against the config's folder for hb only), so a refit or re-export of these three configs from the checkout's root doesn't find the data: run it from `data/business_c/configs/`, or pass an edited copy. `check` passes them, and its next step names the fit command, which then fails from the root. The run history holds three runs hashed on the old text (`pymc-before_6ee86b8e`, `robyn-before_c4062a31`, `meridian-before_8127e122`), so the next refit of each reports `config_changed: true` for a path-only edit. The `*_data_only.json` and `*_calibrated.json` configs beside them keep root paths.
- **Not shipped:** `meridian_weekly.csv` is rebuilt from `weekly.csv` (its derivation note), not committed or packaged, so `check` on `meridian_before.json` still says the file isn't there, now naming the folder it belongs in.
- **Rejected:** making every engine read a relative path from the config's folder in this change. That is the "one reading of `csv_path` for all four engines" follow-up in "`rapid-mmm init` writes configs only" above, moved from v0.12.1. It waits until the re-export PR (`v0.12.2-reexport-inputs`) is merged, since that PR changes the same exporters.
- **Where:** the three configs, `scripts/numpyro_timing.py`, `cli/common.missing_csv` (prints the path without `..`); tests `tests/test_cli_wrappers.py` (`test_check_reads_business_cs_bundled_configs_from_an_installed_package`).

### Exports hold keyed fingerprints of the data, not figures (2026-12-23)
- **Decision:** 2026-12-22: every fit records its data in `data_profile.json` as fingerprints only: per week and channel for spend, per week for the outcome, and one for all other columns. They are HMAC-SHA256 (Krawczyk, Bellare and Canetti 1997; RFC 2104) with a 32-byte secret kept in the user folder, for every dataset. `grades.json` records `graded_at`. 2026-12-23: the secret is copied by hand between computers; the docs say how, and nothing in rapid-mmm moves it.
- **Why:** a later version should say which weeks changed since a fit, and that can't be recovered from the one hash of the file. A plain hash of one number can be guessed by trying likely amounts, most easily with one national region.
- **Rejected:** weekly totals in exports, which are client figures; 4-week blocks for data with one region, which lose the week; replacing a damaged secret, which older profiles need.
- **Choices made in implementing it (mine):** a fit whose file changed while it ran gets no profile, since the profile would describe other data than the export; a re-export keeps the profile only from the same fit; fingerprints are cut to 128 bits, which RFC 2104 allows; a channel spread over several columns is fingerprinted column by column, so a move between them shows.
- **Not built:** the comparison itself, for 0.13 ([design](design/data_changes_since_last_fit.md)).
- **Where:** `rapid_mmm.data_changes`, `export_common.same_fit_file`, `export_common.carry_forward`, `grading.write_grades`, `grades.graded_at_text`. Tests: `tests/test_data_changes.py`, `tests/test_grade_models.py`.

### The report and dashboard in 11 languages, English and French first (2026-12-23)
- **Decision:** 2026-12-23: one catalogue of messages per language (`src/rapid_mmm/locales/<lang>.json`) for the report and the dashboard. English and French now; the other nine in a second PR. The questions I settled first (es-419 and pt-BR, digits and mirroring in Arabic, fonts fetched on first use) are in [the design note](design/report_languages.md#1-decisions).
- **What never changes with the language:** a figure, a grade, a chart value, the MCP tools' answers, command-line messages and every JSON file. English output is byte for byte what it was, apart from the dashboard's language menu; two faults found in it on the way are listed under Open, for a pull request of their own.
- **Machine drafts say so:** every translation is "machine draft, needs native review" until a named reviewer signs it, and the footers count what is reviewed. A sentence hedged in English must be hedged in the translation (a test).
- **Rejected:** gettext with Babel (a build step and a dependency for one plural and one choice syntax); translating finished English sentences by machine at build time (numbers and claims could change unseen); one dashboard page per language.
- **Changed while building it:** the dashboard maps English sentences to their translation instead of storing keys and values, and a review is recorded with a command, not ticked boxes ([sections 6, 9 and 10](design/report_languages.md#6-the-dashboards-language-switch)).
- **Where:** `rapid_mmm.i18n`, `known_text`, `dashboard.sentences`, `dashboard_assets/i18n.js`, `scripts/translations.py`, `docs/translations/`. Tests: `tests/test_i18n.py`, `tests/test_languages.py`.

### The PowerPoint is drawn from the laid-out slides, with native charts in the layout's boxes (2026-12-23)
- **Decision:** stage 3 of the report plan. `report/powerpoint.py` draws each slide from `draw.lay_out`, the primitives the HTML and PDF draw, with python-pptx (in the `report` extra).
  1. Shapes become native shapes at the same pixels: 1 px is 7,620 EMU and 0.6 pt on a 13.333 × 7.5 in slide.
  2. Each paragraph is one text box. Its lines are the layout's lines, with wrapping off, so PowerPoint can't break a line where the layout didn't. The headline (the cover's title lines too) goes in the slide's title placeholder.
  3. A chart whose kind PowerPoint has is a native chart: clustered and stacked columns, horizontal bars, lines as XY scatters, and scatters with log axes for the return map and the model-spread slide. The draw functions record its series in a `{"t": "chart"}` primitive and tag the marks it replaces (`Canvas.chart` and `Canvas.marks`). The chart's plot area is set to the layout's box and its axes to the layout's range, with the axes hidden, so the slide's own tick labels, gridlines and value labels (strings from the slide model) line up with it.
  4. Range rows' whiskers and heatmaps have no native kind and stay shapes.
  5. The deck is the same bytes every time: zip times and the chart workbooks' dates are fixed.
  6. `--formats` takes `pptx`, and `html,pdf,pptx` is the default.
- **Why:** the plan's number-identity rule is that every number is the same string in every format. Drawing the same primitives gives that by construction, as it did for the PDF. A test now checks it slide by slide against the HTML, with titles, words, fill colours and footers.
- **Rejected:**
  - Rebuilding each slide kind in python-pptx from `slide.data`: a second layout, which would drift from the PDF's.
  - Native axes and data labels: PowerPoint formats numbers itself, so "$1.2m" or "−3%" would no longer be the slide model's string.
  - A bubble chart for the return map: PowerPoint sizes bubbles by area from the largest, and the map's radii aren't that. Scatter markers carry the radii instead, rounded to whole points (under 1 px off).
  - One text box per line: still editable, but a paragraph can't be edited as one.
  - Embedding Inter: python-pptx can't write PowerPoint's embedded-font parts. The deck names the fonts, and the docs say to install them.
- **Not checked here:** line placement inside a text box assumes PowerPoint puts Inter's ascent share (0.80) of an exactly-spaced line above the baseline. There is no PowerPoint or LibreOffice on my laptop, so the business F and C decks go to a reviewer to render and check by eye. The tests read the decks back with python-pptx.
- **After the reviewer's render (2026-12-23, all 100 slides of F and C in LibreOffice):** two faults were the deck's own, and both are fixed here with tests.
  1. Both covers' titles wrapped over the subtitle. The box was exactly as wide as Inter measures the text, and the renderer wrapped it anyway. Text boxes now have 12% room beyond the measured text (`ROOM`), titles run to the slide's right edge, and wrapping stays off.
  2. A1's Hierarchical Bayesian bar lost its "Base 84%" and "Media 16%" labels. The native chart went in where its last bar was drawn, over labels drawn before it. Text that meets a chart's frame now comes after the chart (`_text_over_charts`), and slide 6's bar values move with it.
- **Follow-ups, not this PR: the HTML and PDF have the same faults, so each gets its own PR.**
  - Slide 16 (A1): business F's 12 region tiles don't fit one row: the numbers are clipped ("16'") and the names overlap. `draw_breakdown` divides the row's width by the number of regions, with no cap and no second row.
  - Slide 10 (the return map): bubble labels overlap their bubbles. `draw_map`'s label placement checks labels against labels and the two region labels, never against the bubbles.
- **Where:** `src/rapid_mmm/report/powerpoint.py`, `layout.Canvas` (`chart`, `marks`, the paragraph notes on text), `draw.py` and `draw_appendix.py` (chart records), `cli/wrappers.py` (`REPORT_FORMATS`); tests `tests/test_report_pptx.py`.

### `rapid-mmm schedule`: the system's own scheduler, and all or nothing (2026-12-23)
- **Decision:** 2026-12-23: `rapid-mmm schedule` gives Task Scheduler (Windows) or cron (macOS, Linux) one command, `python -P -m rapid_mmm.cli.schedule run <schedule.json>`. What a refresh does is in that file, in the user folder. Every frequency is kept as a cron expression; on Windows it becomes the triggers of one task, given to `schtasks` as XML.
- **Decision:** a refresh keeps everything or nothing. Fits run in work folders beside the exports, the report and dashboard are built apart, and each change to a live file is written to `undo.json` before it is made. Replacing that file with one that says the changes stand is the single moment a refresh counts; stopped before it, the old files are put back, by the failure or by the next refresh. A test stops a refresh at every step in turn and checks this. Finished fits are kept for the next try.
- **Decision:** the data's fingerprint alone decides whether to fit. A changed config is reported, and `--force` fits.
- **Why:** XML, because `schtasks /TR` takes at most 261 characters and can't ask for a missed start to be made up. All or nothing, because a report built half on new models and half on old ones looks finished and is wrong. Data only, because a refresh nobody watches shouldn't start hours of fitting over an edit in progress.
- **Rejected:** a program of rapid-mmm's own that stays running; launchd on macOS, one more format to test for the same result; running while logged off on Windows, which needs the account's password kept; carrying on without a model that failed, since its old export would sit beside new ones; a message when a refresh fails, which needs an account to send from.
- **Depends on:** `cli/refresh.csv_path` repeats how each engine reads a relative `csv_path` today (hb from the config's folder, the others from the working folder). It changes with "One reading of `csv_path` for all four engines" below.
- **Not yet true:** ~~no live scheduler has started a refresh, and no refresh has run a real fit.~~ *Done on Windows 2026-12-24:* Task Scheduler started two refreshes on a copy of business F's data. The first fitted hb (short settings, health REVIEW) and built the report and dashboard; the second found the data unchanged and fitted nothing. Still open: cron, on macOS or Linux, was only stubbed.
- **Where:** `cli/schedule.py`, `cli/schedulers.py`, `cli/refresh.py`, [commands.md](commands.md#schedule); tests `tests/test_cli_schedule.py`, `tests/test_cli_refresh.py`.

### Business F's Robyn config keeps three departures from Robyn's advice (2026-12-23)
- **Decision:** `train_size` stays fixed at 0.923, the holiday flag stays a control with Prophet's holiday term off, and the model is the one with the lowest `error_score`, picked by code.
- **Why:** every engine holds out the same 12 weeks; the controls are the same in every engine; the choice is repeatable and made without seeing the truth.
- **Also decided:** values near an end of their search range are listed in the health notes (within 10% of the range's width, a rule of thumb; about one value in five would be listed by chance), and change no check or grade. No range is widened.
- **Rejected:** widening ranges on business F alone, after seeing its results; changing how the model is selected in the same pull request as the wording fix.
- **Where:** `data/business_f/configs/robyn_f.json`; [the comparison with Robyn's advice](datasets/business_f.md#where-the-config-departs-from-robyns-published-advice); `robyn_export.limit_notes`, `PICKED_ON_TEST`; `tests/test_robyn_export.py`.

### Meridian joins the default sample, disagreement included (2026-12-23)
- **Decision:** business F ships a third model, the Meridian 2.2.2 fit from the second Colab run (2 yearly pairs, 2,000 adaptation draws, train-only KPI scaling), as fitted. `configs/meridian.json` is that run's config, and its hash equals the one in the export's fit record.
- **What it changes:** search goes from B to C in every model, because Meridian's 4.21–6.42 doesn't overlap hb's 3.01–4.05; its next step is a geo test and its buying limit 5%. TV, online video and social stay B. Meridian is "Usable with caution" for 12 divergences in 4,000 draws, so those three channels' first step is a longer fit.
- **Known against the truth:** Meridian's ranges for search (5.30 against 3.4) and TV (2.81 against 2.6) miss, both high. The sample note says so.
- **Rejected:** changing a prior or a setting to bring search closer to the truth, which nobody could do on real data.
- **The two-model run stays readable:** `report_2026-12-19.json` keeps the first two models and now points to their own grades, `grades_2026-12-19/grades.json`. They equal the grades committed before, except for the time they were made. It isn't packaged any more.
- **A7b's headline** says the engines "agree on which way to move" a number of channels' budget, so it can't be read as agreement on returns beside slide 11.
- **Where:** `data/business_f/`, `server.DEFAULT_SAMPLE_NOTE`, `report/appendix.allocation_agreement`, [business F](datasets/business_f.md#meridian-2026-12-23).

### The report's next test: a grade it would raise, a decision it would change, a design that can answer (2026-12-23)
- **Decision:** the report no longer names the biggest-spending channel that needs a test. The rule, written before the code:
  1. **Which channels count.** A test must be a step that raises the channel's grade: a fix that is a test, or one a test can stand in for ("vary its spend more, or run a test"). Other steps, such as a refit, may come first; the report then says so. A channel whose data is blocked doesn't count, and neither does one graded A.
  2. **Which matters most.** First, channels whose budget decision the test would change: those held for evidence (graded C or D), and those graded A or B that are held because the models don't agree on which side of profit breakeven they sit. Second, channels whose move is already decided (add or cut): a better grade only widens how far the budget may move. Last, channels graded A or B that every model holds for the same reason: a test confirms the return. Within each group, the larger share of spend comes first.
  3. **Which designs count.** `design_experiment` is run on the report's own models and weekly data: the channel paused, then its spend doubled, for 8, 12, 16, 20 and 26 weeks. A design counts when it reaches `TARGET_ASSURANCE` (80%) with a false-alarm rate of at most `MAX_FPR` (5%), the tool's own targets. The first that does is the channel's design: a pause before a heavy-up, a shorter test before a longer one.
     A channel that runs in flights is sized on its own calendar: the stretch of the last 52 weeks, as long as the test, with the most weeks on air (the latest when several tie). Only its on-air weeks count, so a test timed as well as the channel's own plan allows is what the report quotes. (Added 2026-12-24, before running it: the tool assumes every week on air when it gets no calendar, and warns about it, and the report had dropped the warning. I had seen business E's TV at 71% and 44% on two other stretches, against 91% with every week on air.)
  4. **What the report names.** The first channel in order 2 with such a design. When a channel ahead of it has none, the report says so, gives the closest design's figures, and says what would help: what the tool gives for a longer test, for doubled spend and for twice as many regions, with the figure when it is still short of a target. When no channel has one, it recommends no test. When the run has no weekly data for at least 4 regions, it names the most important channel and says that its design hasn't been checked.
  5. **What it says about the grade.** "A test is the only way to raise its grade" is written only when every step is a test. Otherwise the slide names the channel's first step.
- **Why:** on business F the report said to test TV, its biggest channel, while paid search was the one the models disagreed on (with Meridian added), and it gave no design for either. A test that can't give a clear answer costs sales and settles nothing.
- **What I had seen:** I scanned designs on businesses C, D, E and F before writing this. So the lengths in 3 were chosen with the results in view. The targets weren't: they are the tool's, from v0.10.0.
- **Rejected:**
  - Spend alone (the old rule), and grade alone, which would put a channel with 2% of spend first.
  - Counting only channels a test raises by itself: one refit pending on every channel, as on business E, would leave nothing to test.
  - Naming the most important channel whatever its design: that is a recommendation to fund a test the tool advises against.
  - Longer tests than 26 weeks: the history then holds too few separate past weeks to check them against, and the false-alarm rate rises (13% at 39 weeks for business F's TV).
- **Limits:** the false-alarm rates of long designs rest on few separate past windows (6 at 16 weeks and 4 at 26, on 156 weeks), too few to tell 5% from 10% by the tool's own rule of thumb. The slide says how many. Trying several designs and taking the first that passes also favours a lucky one. The person running the test should run `design_experiment` again before funding it.
- **Where:** `report/next_test.py`, `Facts.next_test` and the slides that name a test in `report/business.py`, `grades.test_raises`; tests `tests/test_next_test.py`.

### Two engines are the minimum for more than Likely (2026-12-23)
- **Decision:** with fewer than two engines fitted, no channel's grade goes above Likely (B). Wherever a grade is shown, the report, the PowerPoint and the dashboard say "One model: agreement not checked", in the page's language.
- **Engines, not models:** the agreement check counts engines whose model passes its health checks. Two fits of one engine share its assumptions, so their agreement says nothing about them: it is not assessed, and the label reads "One engine: agreement not checked". They can't outvote another engine either: one model "stands apart" (C) only when the models that agree against it are two engines or more, otherwise it is a disagreement (D).
- **Channel by channel:** where only some channels rest on one engine (an analyst left the other out, or its export lacks the channel), the label names the channel, or counts them. Where several engines were fitted and none could be compared, it says so.
- **Older grades:** a `grades.json` that counted fits of one engine as agreeing no longer sets the optimiser's limits; the answer asks for the models to be graded again.
- **The stricter cap stays:** since 2026-12-13 an agreement that can't be assessed caps at C (see "A check that can't be done never raises a grade"). One engine alone therefore grades Unclear (C) at best today, below this rule's ceiling. If that C is ever loosened, B is as far as it can go.
- **Why:** before this, hb alone on business F graded C on every channel, and only 8 of the 23 slides that show a grade said there was one model. The same hb fit listed twice graded B on every channel, with "the models' ranges agree".
- **Confirmed 2026-12-24:** one engine stays at C.
- **The optimiser too (2026-12-24):** `optimize_budget` and `compare_models` show each channel's grade as its limit, so their `limit_note` carries the same label. With an explicit `max_change_pct` no grade is shown, and neither is the label.
- **Rejected:** loosening one engine's cap from C to B in the same change (it would raise grades nobody has checked against a known answer); counting models rather than engines; refusing to grade one engine.
- **Effect:** none on the committed grades: businesses C, D, E and F each have at least two healthy engines.
- **Where:** `grades.engine_family`, `grades.agreement_cap`, `grades.one_engine_note`, `grades.one_engine_agreed`, `grade_limits.grades_check`, `grades.unchecked`, `grade_limits.agreement_label`, `results._limit_note`, `grading.grade_dataset`, `report/business._footer`, `report/draw.frame`, `dashboard.grades_payload`, `dashboard_assets/app.js`; tests `tests/test_two_engines.py`.

### The default install is hb and PyMC-Marketing (2026-12-24)
- **Decision:** `rapid-mmm[standard]` is `diagnose`, `hb`, `pymc` and `report`, and the README tells everyone to install it. Meridian has its own setup (`rapid-mmm setup meridian`). This is a breaking change, and the CHANGELOG says so with the command that gets Meridian back. It replaces the `[standard]` of "Python 3.12 to 3.15, with engine extras that say where they install" above.
- **Why:** two engines are the minimum for agreement, and these two need only Python and no particular processor. Meridian needs AVX2 and can't share an environment with PyMC-Marketing (ArviZ below 0.20 against 1.2 or later).
- **Left out with Meridian:** ~~`arima`,~~ `pyfixest` and `robyn` (Robyn's Python side, no use without R). Each can still be added by name. *Superseded 2026-12-28 for `arima`:* [it is in `[standard]`](#the-no-media-forecast-is-in-the-default-install-2026-12-28).
- **Memory:** 8 GB is the minimum, fitting one engine at a time with other apps closed, and 16 GB is recommended: PyMC-Marketing's fit of business F peaked at 3.4 GB on an 8 GB laptop and left 0.36 GB free.
- **Rejected:** PyMC-Marketing as a core dependency (about 0.5 GB for someone who only reads results, and Meridian could then never be installed beside the server); a new name for the new set (two defaults to explain).
- **Messages:** where an installed extra can't share an environment with the one asked for, the message gives the command for a separate environment (`errors.CLASHES`, held equal to `[tool.uv] conflicts` by a test).
- **Where:** `pyproject.toml`, `errors.clashes_here`, `errors.own_environment`, [requirements.md](requirements.md); tests `tests/test_install_command.py`.

### The report's next test: matched regions, and a chance no model gives a range for (2026-12-24)
- **Decision:** three additions to the rule above, written before the code:
  1. **Balance is part of the target.** A design whose test and control regions differ by more than `SMD_POOR` (0.25 standard deviations) in level or in trend before the test doesn't count as reaching the target, whatever its chance of a clear answer. The limit is the design tool's own. When no design passes the assurance target, the false-alarm limit and balance, the report uses its "no design tried reaches the target" wording, adds "with well-matched regions" when that is a reason, gives the gaps, and says what would help.
  2. **What would help is checked, not listed.** Each remedy is named only when it works on the run's own data: another even split of the same regions (every one for up to 12 regions, otherwise 2,000 seeded draws), then a longer pre-period (52 and 104 weeks instead of 26). When neither brings both gaps within the limit, the report says so and names more, smaller regions, which this data can't check.
  3. **A chance without a range can't be trusted.** When none of the models behind a design gives a range for the effect, the report says beside the chance figure that it can't be trusted, and why: each expected effect counts as certain, so the figure covers only the test's own noise and leaves out how far off the estimate could be (it reads too high for a likely result and too low for an unlikely one). The design still counts; the sentence is the warning.
- **Why:** the report dropped both warnings the design tool gives. Business E's slide said to pause TV for 20 weeks, with an 83% chance of a clear answer, on regions 0.78 standard deviations apart in level and 0.37 in trend. The chance is simulated on the same unmatched regions, so it can't show a bias that appears only in the test weeks.
- **What I had seen:** the balance of all four sample runs, before writing this. C, D and F are within 0.1 on both; only E fails, and since the split doesn't depend on the channel, every design on E fails. None of E's even splits passes at any pre-period from 26 to 156 weeks (the smallest level gap is 0.53), so for E only more regions is left.
- **Rejected:**
  - A footnote on a test still recommended: the slide would tell the reader to fund a test and, in small type, that its groups aren't comparable.
  - Naming all three remedies every time: on business E two of them don't work.
  - Refusing a design for the third balance check, the groups' weekly series correlating under 0.8: not part of this decision. No sample run fails it at the 26 weeks used.
- **Limits:** a split or pre-period found by searching is a place to start, not a design: it isn't randomised, and its chance hasn't been simulated. The report says to size it first.
- **When the number of regions is the limit (2026-12-24, after seeing business E's slides):** with 12 regions or fewer every even split is tried. When none passes, on any pre-period tried, and leaving any one region out doesn't help either (tried with more than four regions; four is the design tool's minimum; said only for an odd number, where every split without it is tried), the report says plainly that the number of regions is the limit and that splitting the data into smaller regions, such as cities or provinces, is the first thing to try. It gives no minimum number of regions: no committed script supports one.
- **Changed after the code review (2026-12-24):** one region far larger than the rest makes every even split fail at any count, which isn't too few regions. So the order is now what the design tool can do by itself (its own split on 52 or 104 weeks, then with one region left out), then a split chosen by hand, with its regions named. With an odd number of regions, each is the one left out in turn. "Twice as many regions" says "if they matched well" when they don't, since that figure only shrinks the noise.
- **When regions are left out (2026-12-24):** the report used to name the regions and leave the sizing to the reader, beside figures from all the regions. Now:
  - The chance and the false alarms beside the suggestion come from the design tool run on the remaining regions alone. Nothing from all the regions is carried over, "twice as many regions" and "doubling the spend" included. A split chosen by hand gets no figure, since the design tool picks its own split; the report says the chance isn't known until the test is sized.
  - The report says which regions the test wouldn't cover and their share of revenue over the run's weeks.
  - Which regions to leave out is decided on the outcome before the test only: of those that bring the rest within the limit, the ones that leave the best-matched groups. The choice never sees the spend, a model or a test's figures, or it would favour a result.
  - It stays a suggestion, even when the smaller test reaches the target: a test on fewer regions answers a narrower question, so whether to run it is the reader's call. The slide then says that the design reaches the target and why it isn't recommended, and the sentence about every region says "on all 12 regions". Only the channel that matters most is tried on fewer regions.
- **"Evidence first" on the scenario slides (2026-12-24):** when a graded run recommends no test, the flags and the note on slide 13 and the region scenario pages say "evidence first" instead of "test first". A run with no grades keeps its wording, since no test was judged for it. The headline of the budget table by channel follows the same rule, for channels graded D and channels with no grade (2026-12-25, issue 95).
- **Regions with no revenue to match on (2026-12-25, issue 94):** a region with no revenue in the last 26 weeks, or in the 26 weeks before any past window that checks the test, is left out of every design, and the slides that give the test say which regions and why. The design tool divides a region's revenue by its average over exactly those weeks, so such a region stopped the report. The windows are the tool's own (`placebo.candidate_starts`), so a region that opened before the first of them is kept. The figures and the balance come from the other regions only. A region of the second kind may earn revenue now, so the slide gives its share of the last 26 weeks. With fewer than four regions left, no test can run, so the report recommends none.
  - *Rejected:* "26 weeks in a row without revenue, anywhere", my first version: the review showed that it left out regions the tool can use, and missed histories under 86 weeks, whose first windows have fewer than 26 weeks before them. Also matching such a region on a shorter history, which would compare it with the others on other weeks, and leaving out only the past windows it breaks, since each design would then rest on fewer windows for every region.
  - *Known gaps:* a region with revenue in only one or a few of those weeks passes, and its tiny average inflates the false alarms (38% on business F with a region closed for 25 weeks, 6.9% without it). The design then misses the false-alarm limit, so it isn't recommended, but the slide doesn't name the region as the cause. Setting a minimum number of weeks with revenue is a new threshold and a separate decision ([issue 102](https://github.com/dataloton/rapid-mmm/issues/102)). A closed region that stopped spending makes the other regions' share of the models' effect a little high (up to 3 points of chance on business F with one region closed), because the models' period includes the weeks it was open.
- **Known gaps:** two regions far from the rest can still read as too few regions. The card needs a past test on record, since the experiments slide does; without one, the questions slide carries the text. The gaps are compared as the design tool rounds them (three decimals), so 0.2503 passes.
- **How it is worded (2026-12-24):** "no test we can recommend yet", never "none is worth funding". The test is hard to read on this data, which doesn't mean it has no value. The experiments slide gets a "No test recommended yet" card with the reason and what would help, the summary headline ends "build the evidence first" instead of "test first", and two answers on the questions slide no longer lean on a test the report doesn't recommend. The roadmap's aims follow the same rule.
- **Where:** `report/next_test.py` (`Design.meets`, `matching_help`, `no_revenue`), `Facts.no_design`, `Facts.no_test`, `Facts.no_revenue_note` and the slides that show a chance in `report/business.py`; tests `tests/test_next_test.py`, `tests/test_report_closed_regions.py`.

### A test confirms a model only when it is precise enough to (2026-12-24, written before the code)
- **Found:** decision 14 gives A to a validated test that doesn't contradict the model. A test too noisy to contradict anything passes that: on business F, the 8-week TV pause `design_experiment` proposes, measuring no lift at all, would have been graded A: its standard error is 735,303, or 778,934 with the spread between places, against an expected loss of 1,087,962 (`scripts/test_precision_checks.py`). No committed grade rests on this: the only test counted is business E's TV go-dark, which is flagged (B).
- **Decision, precision:** a validated test that agrees with the model gives A only when the measured lift's 90% range excludes zero, on the side the model predicts. Otherwise it is "too imprecise to confirm", and gives B, the same as no test. A flagged readout is graded as before.
- **Decision, one error for A and D (after the code review, before its code):** both read the test's total error, sqrt(se² + structural_sd²), the one calibration uses (`registry.calibration_se`). `se` alone left out the spread between places and weeks that the design measured.
- **Decision, small samples:** the record's own range can be wider than a normal one (PyFixest's comes from a t distribution: with 6 regions, an estimate of −180 and a standard error of 100 has a 90% range of −381 to +21). On each side of the estimate the range used is the wider of the two, so A needs zero outside the recorded range and outside the range with structural spread, and D never rests on a normal range narrower than the recorded one. A recorded range at another level is converted to 90% through the normal distribution. A record with no range is read with the normal one. A level written as 90 is read as 90%, and a missing or impossible one as 90%, so the range is never skipped.
- **Decision, a model that predicts no direction:** when the model's own 90% range for the test includes zero, a precise test doesn't confirm it. It gives B, with its own reason ("the model predicts no clear effect for this test"), because a more precise test wouldn't help. The advice is to calibrate the model on the test, or to review its setup when calibration has already used or refused that test.
- **Decision, tests that can't count:** four faults, and only these, stop a test from giving A, B or D: it measured another outcome than the model explains, it is in another currency, its two analysis methods disagree, or its analysis failed its own checks (the placebo readout's or the synthetic control's). The channel then reads "a test that can't count", with the fault, at C. "Calibration refused it" is never a fault: some refusals happen because the test disagrees with the model, and that test must still be able to give D. This keeps the rule of 2026-12-16 (a test that calibration refused is still a check) for every other refusal. A mix of simulated and real data, and a result from one method alone, aren't on the list. A Meridian model with a `revenue_per_kpi` column explains revenue, whatever its KPI counts. *Open:* calibration still compares a test with the KPI itself (`calibrate.model_measures`), so for such a model it takes an orders test and refuses a revenue test, the reverse of the grades. Changing it changes what calibrates a fit, so it is a separate decision; no fit in this repository uses that column. *Settled the same day:* calibration refuses every test for such a model ([below](#a-meridian-model-with-a-revenue-per-kpi-column-isnt-calibrated-on-tests-2026-12-24)).
- **Decision, several tests:** a test that is too imprecise adds nothing, so it doesn't lower a channel that another test confirms. Neither does a test that can't count, nor the flag on its readout. A contradiction from a valid test still gives D beside either. The other levels combine as before (the worst counts).
- **Decision, several treated regions:** the readout check reads a test with any number of treated regions, as the mean of the treated regions against the mean of the record's control regions. It read only one, so the designs `design_experiment` proposes (matched groups of regions) could never be validated. A one-region test is read as before, against every other region. The check's thresholds don't change. When the record's controls aren't all in the data, or it lists none, the check warns and doesn't pass: it never compares with other regions in their place. A test in several regions can now also be flagged, and a flagged test caps its channel at C, as a one-region test already did. *Measured after the code, on 150 random windows of business F with no test running (the same script, output in `data/business_f/test_precision_checks.json`):* for TV, 6 treated regions are never flagged more often than 1. On a record with no pre-period (the check's own 8 weeks): 41% against 47% over 8 weeks, and 15% against 23% over 20. On a record with the 26-week pre-period `analyze_experiment` writes: 41% against 59% over 8 weeks, and 31% against 65% over 20. Each is give or take 3 to 4 points of simulation error. *So the check often flags a test when nothing is wrong with it, long tests included, and more so on the package's own records.* The one-region check already did this; from 0.12.2 it can also hold a sound test in several regions at C. The thresholds stay as they are here; whether the check is too strict is open.
- **Decision, the percentage lift:** `analyze_experiment` records no `lift.pct`, which the check needs, so its tests could never be validated either. When it is missing, the check works it out: the lift over the treated regions' outcome in the measured weeks less the lift. The measured weeks include a cool-down recorded only as `cooldown_weeks` (`analysis.planned_weeks`), and the model's prediction covers the same weeks. Both also reach the record's `end_date` when that is later than its `weeks`, for one-region tests too. A lift in another outcome or currency than the data gives no percentage. *Limit:* the analysis methods scale by the weeks before the test and this by the test's own weeks, so where sales have moved between the two the percentage differs from the method's own.
- **Rejected:** requiring the design's assurance to reach 80% (it judges the plan, not the result, and records from other tools have none); a limit on the interval's width (another threshold to choose); reading an imprecise test as C (no test at all is B).
- **Where:** `grades.measured_range`, `grades.contradiction`, `grades.predicts_direction`, `grades.lift_is_clear`, `grades.experiment_level`, `grading.test_faults`, `grading.experiment_component`, `registry.outcome_mismatch`, `registry.currency_mismatch`, `diagnose/readout.py`, `diagnose/checks.experiments`, `report/appendix.register_entries`; tests `tests/test_test_precision.py`; the measurements `scripts/test_precision_checks.py`; the [grading plan](fitting_plans/phase3_evidence.md#4-experiment-backing-decisions-11-and-14).

### With one engine, the way up is a second engine, not a test (2026-12-24)
- **Found:** with one engine, or several fits of one, agreement can't be checked and the grade stays at C whatever a test finds (the two rules above). The step still read "Fit a second engine on the same data, or run a test", so on business F with hb alone `grades.test_raises` was true for all four channels and the report recommended a test that couldn't raise the grade.
- **Decision:** that step is "Fit a second engine on the same data". While it is among a channel's steps `grades.test_raises` is false, also beside another step and in a `grades.json` 0.12.1 wrote. The report ranks no test for a channel whose grade rests on one engine, a D included (`grades.needs_second_engine`; a D lists only its own answers' steps), and never writes "or run a test" there. The summary, the next-test question, the roadmap and the cross-check slide name the second kind of model instead.
- **Kept:** a test on record with a fault still says "check the test's design, then rerun it" beside the second engine: both hold the grade at C, so both are needed.
- **Decision, when its spend is a problem too:** the second engine comes first, and the grade tool and dashboard say what each step is for: "Fit a second engine on the same data first. Varying spend more, or a test, then helps with the spend problem." (`grades.weakest_fixes`, `grades.action_text`). A test can help with the spend problem, but it lifts no grade that rests on one engine.
- **No other sentence leans on a test either:** when one engine stands behind every channel the report recommends no test, so it uses the wording for that case ([above](#the-reports-next-test-matched-regions-and-a-chance-no-model-gives-a-range-for-2026-12-24): "once the evidence is stronger", "evidence first"). In the headline and the roadmap's aims, "a second kind of model first" comes before that wording, because it says what to do. `tests/test_one_engine_advice.py` scans every slide for an offer of a test.
- **Some channels only:** when one engine stands behind only some channels, the step names them and the rest keep their own next step.
- **Open:** a second engine that failed its health checks, or that I left out of a channel, reads as if there were none: the step says to fit a second engine where refitting that one may be enough. The failed one is planned for a later release ([list](#planned-for-0123-2026-12-24-changed-2026-12-25)).
- **Decision, the evidence line:** when only the test's own recorded range, wider than its error suggests, stops a validated test contradicting the model, the line gives that range and says so, at A as well as B. Before, an A showed only the smaller error, on which the same test would have read as a contradiction.
- **Effect:** none on grades: only the steps, the report's words and the evidence line change.
- **Where:** `grades.FIX_SECOND_MODEL`, `grades.test_raises`, `grades.needs_second_engine`, `report/answers._action`, `report/next_test.order`, `report/business.Facts.second_model`, `grading.experiment_component`, `grading.question_evidence`; tests `tests/test_one_engine_advice.py`, `tests/test_test_precision.py`.

### A Meridian model with a revenue per KPI column isn't calibrated on tests (2026-12-24)
- **Found:** such a model counts orders and gives its ROI in revenue. An orders test became an ROI prior with its orders read as revenue: at 80 per order, 0.025 where 2.0 was measured. The converted prior (from 0.10.0) made the same error, dividing orders by a revenue prediction; I read that in the code and didn't run it. From 0.12.0 the outcome check, which compares a test with the count, also refused the revenue test, the right one. I ran each release's own code on both tests: every one from 0.9.0, the first with the registry, to 0.12.1.post1 reads the orders test this way.
- **Decision:** when a Meridian config names a `revenue_per_kpi` column, no registered test becomes an ROI prior, whatever it measured. The refusal sits where tests are matched (`registry.measured_for`), which both routes share, and where the prior is built (`meridian_export.build_model`), for tests already written into a config's `calibration` or `roi_priors`. A config that asks for calibration stops, with the reason and what to do; one that doesn't is fitted without it, with a note for each test.
- **Kept:** fitting and exporting without calibration. The grades still compare a test with revenue, which is what the export is in. A `calibration` row typed in with no registry id is its author's own figure and isn't refused; `docs/engines.md` says its `roi` must be in revenue.
- **A revenue KPI with the column:** Meridian ignores the column unless `kpi_type` says the KPI isn't revenue (read in 2.2.2's `InputData`). It is refused too, because the config contradicts itself, but the message says to remove the column; the model is then calibrated as usual.
- **The grades' step:** never "calibrate the model on this test" for such a model, even when its export has no note of the refusal (`"experiments": false`, as the messages advise).
- **Rejected for 0.12.2:** accepting revenue tests now. It is probably right, but it changes what calibrates a fit, and no Meridian fit has checked it. Converting an orders test with the column: its value per order would need the test's own weeks and regions.
- **Effect:** none on this repository's fits: none uses the column.
- **Where:** `calibrate.revenue_per_kpi`, `calibrate.refuse_registered_rows`, `calibrate.pull`, `registry.measured_for`, `meridian_export.build_model`; tests `tests/test_revenue_per_kpi_calibration.py`.

### A run file states a percentage's unit; English writes the run's currency (2026-12-24)
- **Decision, the unit:** `availability` and `distribution` in a run file's `context_columns` are written `{"column": ..., "unit": "share"}` or `"unit": "percent"`. A share above 1 stops the report, and so does a percent whose values are all 1 or less, which looks like a share. A plain column name is still read as a share, so run files written before 0.12.2 keep building, and the ones that were wrong are refused.
- **Decision, the measure:** distribution (how widely stores stock the product) has its own name, not "On-shelf availability". Business D's run file uses it. The slide's headline and footnote and the agenda name the measure shown; without a `distribution` column they read as before.
- **Decision, the currency:** `i18n.amount` takes the symbol from the run in English too. ~~A run that names no currency is still read as dollars.~~ *Superseded 2026-12-29 by* [A report never guesses a currency](#a-report-never-guesses-a-currency-2026-12-29): a business in euros whose exports named no currency got a report in dollars. "43 cents" is kept for dollars and euros; another currency gets the amount (£0.43).
- **Rejected:** guessing the unit from the values (a share column with one bad value would turn into percentages without a word); refusing a plain column name (it would stop run files that are right); reading a percentage above 100 as an error (not needed for this fault).
- **Limit:** a true percent that never passes 1% (a product hardly any store stocks) is refused too, with no way round it.
- **Where:** `report.data.context_columns`, `report.data.check_shares`, `report.business.context`, `i18n.amount`, `report.fmt.dollars_or_cents`; tests `tests/test_report_measures.py`.

### One national series is judged on the adjusted R² in the mediator rule (2026-12-25)
- **Found:** the rule asks whether media explain a control: five lags of every channel, a warning at R² ≥ 0.3. It was set on data by region, where chance explains almost nothing. On one series it warned about controls that had nothing to do with media.
- **Decision:** when the data hold one series, the rule reads the adjusted R². The 0.3 stays, and data with two or more regions are judged as before. With fewer than two weeks for each input, the check warns that it couldn't tell. I set the two before simulating short files, and I haven't tuned it since.
- **How I measured it:** `scripts/mediator_chance.py`, seed 0, 1,000 simulated series for each number of channels, number of weeks and persistence (how much a week resembles the last, five values from 0 to 0.99). Media and control are drawn apart from each other, so every warning is a false alarm. It reads no data and no truth file. Lowest and highest rate over the five persistences:

  | Channels, weeks | False alarms before | After |
  |---|---|---|
  | 3, 52 | 55–81% | 3–36% |
  | 4, 52 | 89–96% | 5–49% |
  | 6, 52 | 100% | not judged |
  | 3, 104 | 1–28% | 0–11% |
  | 4, 104 | 6–48% | 0–17% |
  | 6, 104 | 49–83% | 0–34% |
  | 3, 156 | 0–7% | 0–3% |
  | 4, 156 | 0–17% | 0–5% |
  | 6, 156 | 2–47% | 0–14% |

  With 12 regions it never fired, before or after (40 runs a case).
- **What is left:** the high rates belong to controls that drift slowly, as prices and the economy do. The adjustment allows for the number of inputs, not for drift. That is acceptable for a warning, and the finding says such a control can look this way by chance. It isn't good enough to cap a grade: [issue 110](https://github.com/dataloton/rapid-mmm/issues/110) covers that. The cap can only hold a grade down.
- **Rejected:** a higher threshold for one series (chance depends on the weeks and channels, so no single number fits); leaving the rule out on national data (it would pass a control media do drive).
- **Where:** `diagnose.checks._adjusted`, `diagnose.checks.MIN_ROWS_PER_INPUT`; tests `tests/test_national_data.py`; [the learning](learnings/diagnosis.md#one-national-series-is-short-for-a-rule-tuned-on-regions).

### Weekly data with rows missing is refused by every engine (2026-12-27)
- **Found:** hb was the only engine of ours to refuse missing region-weeks. Robyn and the ARIMA benchmark added up the regions that were there, and PyMC-Marketing fitted the holes as weeks with no sales ([issue 120](https://github.com/dataloton/rapid-mmm/issues/120)).
- **Decision:** one check for every engine, at the start of a fit. It refuses a week missing from one region, a week missing from all of them, a week with a different number of rows from the rest, and a region spelled both with and without stray spaces. Robyn, the ARIMA benchmark, PyMC-Marketing and hb refuse an empty cell too, even in a region-week the config leaves out. A missing row is never filled in: what was sold that week isn't in the file.
- **Older exports:** one whose own record shows missing weeks reads REVIEW, with the reason. I didn't make it a failure, as I did for a region coded `NA`: a region that wasn't trading had nothing to add, and the export can't tell which it was. An export with unknown health stays unknown. The mark changes no grade.
- **What the mark can't show:** region-weeks missing inside the holdout (the spend record covers the training weeks), a region with no spend in any channel, gaps in a Robyn fit that held weeks out or in any fit whose holdout isn't at the end, gaps longer than a third of the period, and anything in an export that doesn't record its weeks (business D's `hb_fit` and `pymc_fit`).
- **A region that opened partway through** has nothing to add, so the message names it and its first week, and says to leave it out or start the file there for every region.
- **Rejected:** a warning in place of a refusal (the total is wrong whatever the reader does next); telling people to add the weeks before a launch with zero sales (the model credits the launch to the spend that started with it, and the data check refuses a week with no sales); ~~running the whole data check before every fit (it blocks on more than this, and `data_readiness: strict` already does it for those who want it)~~ *(superseded 2026-12-28: [it will run before every fit](#planned-for-0124-2026-12-25))*.
- **Where:** `rapid_mmm.missing_weeks`; tests `tests/test_missing_weeks.py`; [the learning](learnings/engines.md#a-missing-row-was-added-up-as-nothing).

### Missing fit figures are "not assessed" (2026-12-27)
- **Found:** goodness of fit passed when R² or MAPE was missing, and wasn't listed at all when an export had no fit figures, so the dashboard said "Healthy" ([issue 121](https://github.com/dataloton/rapid-mmm/issues/121)). R-hat, divergences and effective sample size have read "not assessed" at REVIEW since 0.12.
- **Decision:** goodness of fit does the same, in every engine, when the export is written and again when it is loaded, so exports already made are covered. A check that already found a problem keeps its own words, but the model no longer passes overall: Meridian's review passes a model with checks at REVIEW. It changes no grade: the predictive check already caps a model it can't judge.
- **Rejected:** judging a one-week holdout on its MAPE alone (one week says little about the next); falling back to the in-sample fit (it would look like a passed holdout).
- **Where:** `health_rules.missing_fit`, `health_rules.with_fit_check`; tests `tests/test_missing_fit.py`; [the learning](learnings/grades.md#a-health-check-that-cant-be-done-is-not-assessed).

### One health verdict, defined in one place (2026-12-27)
- **Found:** the report took a model's status from `apply_standard`, and the dashboard and the tools worked theirs out in `model_health`, so they could disagree ([issue 126](https://github.com/dataloton/rapid-mmm/issues/126)). I spoiled one signal at a time on clean copies of business F's four exports. Several signals got past one page or both, and the report and the dashboard often disagreed.
- **Decision:** one function gives the verdict and the reasons for it, and everything reads it. It is the worst of the figures, the checks and the overall status. What is missing is "not assessed", at REVIEW. The in-sample fit is judged on the same limits as a holdout when there is no holdout. [model_health.md](model_health.md) is the only definition, and a test holds its thresholds to the code.
- **The link names the version** that built the report or the dashboard, never `main`, so an old report keeps pointing at the thresholds it used. Accepted: it opens nothing until the release is tagged, so opening it is a step in [RELEASING.md](RELEASING.md).
- **Effect:** none of the 28 models in the repository changes verdict or grade.
- **Left out:** the no-media forecast, which only the tools and a dashboard built from a models folder can read ([issue 128](https://github.com/dataloton/rapid-mmm/issues/128)). It is the next pull request in 0.12.4: a report that doesn't say so reads as more trustworthy than it is. *Done 2026-12-28: [below](#the-report-reads-the-no-media-forecast-2026-12-28).*
- **Rejected:** keeping the report's rule and adding the figures to it (two rules drift apart again); linking to `main`.
- **Where:** `health_rules.judged`, `health_rules.docs_url`, `MMMResults.judged_health`; tests `tests/test_one_verdict.py`; [the learning](learnings/grades.md#two-readers-of-one-status-drift-apart).

### The report reads the no-media forecast (2026-12-28)
- **Found:** `get_model_health` and a dashboard built from a models folder lower a model that doesn't beat a no-media forecast. The report and a dashboard built from a run file never looked for one ([issue 128](https://github.com/dataloton/rapid-mmm/issues/128)). Sample A's report showed Robyn without saying it predicts no better than the forecast.
- **Decision:** both read the folder the run file names as `"benchmark"`, else the forecasts listed in the `models.json` beside the run file, which is where the tools find them. The verdict is lowered as the tools lower it, from Healthy to Usable with caution.
- **Where a client sees it:** a column on the model health slide with both errors under the table, and a line on the channel returns slide, because few clients open the appendix.
- **With no forecast, the model health slide says what that means for the client:** part of what the models credit to media may be trend or seasonality. For models fitted on every week it adds that the check needs a refit with the last weeks left out, since the forecast has nothing to compare them on. That is the case for businesses C, D and E.
- **The steps are for the analyst,** so `rapid-mmm report` prints them, in English like every command: the `[arima]` extra, the command, and the run file's `"benchmark"`.
- **A command line can't appear on a client slide.** The test that keeps file names and "run file" off the slides (2026-12-14) now stops commands, options and install names too, and reads the PowerPoint's speaker notes.
- **The grades don't change.** They don't read the forecast, and whether they should is a separate question.
- **Rejected:** reading it only when the run file names it (runs already made would stay silent); stopping when the forecast was made from other data or other weeks (the slide says it couldn't be compared, as the tools do); the steps in the slide's own sentence (a command means nothing to a client); the steps in the PowerPoint's speaker notes (the deck goes to clients as a file).
- **Where:** `report.data.run_benchmarks`, `evidence.unbeaten`, `appendix.health`, `appendix.no_media_steps`, `Facts.no_media_note`; tests `tests/test_no_media_report.py`, `tests/test_report.py`, `tests/test_report_pptx.py`; [the learning](learnings/grades.md#a-check-one-reader-cant-see).

### The no-media forecast is in the default install (2026-12-28)
- **Decision:** `rapid-mmm[standard]` includes `arima` from 0.12.4, beside `diagnose`, `hb`, `pymc` and `report`.
- **Why:** the report now says when the models weren't compared with a forecast that uses no media. The comparison should need no further install.
- **Cost:** 43 MB and 14 seconds beside the rest of `[standard]`, with nothing cached. No package is removed or changes version, on Windows, Linux, Apple Silicon or an Intel Mac, with Python 3.12 to 3.15. It adds four packages, or six on 3.15. I compared what uv chooses from ready-made packages, and installed nothing on a Mac.
- **Intel Mac with Python 3.14:** `[standard]` can't be installed there from ready-made packages, with or without `arima`, because numba has none. `arima` alone can.
- **`doctor` lists it under "Other extras", not with the engines.** It has no media effects, so it can't be the second engine that agreement needs.
- **The steps `rapid-mmm report` prints no longer say to install `rapid-mmm[arima]`.** With `uv tool install` that replaces the extras already there, and hb and PyMC-Marketing would go. They say which extra is needed, that `[standard]` includes it, and that `doctor` gives the command.
- **Rejected:** printing the install command itself in those steps (it depends on how Rapid MMM was installed, and the notes are saved with the report's data); listing the forecast with the engines.
- **Where:** `pyproject.toml`, `errors.EXTRA_PURPOSE`, `appendix.no_media_steps`, [requirements.md](requirements.md#the-no-media-forecast); tests `tests/test_install_command.py`, `tests/test_cli_doctor.py`, `tests/test_no_media_report.py`; [the learning](learnings/tooling.md#an-install-that-names-one-extra-drops-the-others).

### One reader, and the check before every fit (2026-12-28)
- **Found:** 63 damaged copies of two weekly files, read by every engine. The data check blocked negative spend, a negative outcome and a week dated a day off, and engines read them anyway. PyMC-Marketing and Meridian passed text such as `$5,564.17` on to the fit. The check itself ran only when asked for.
- **Decision:** `rapid_mmm.data_file` is the only reader of the weekly file, for the data check, the four engines and the ARIMA benchmark. Its rules are the ones the check blocks on, so a file is refused by all of them or by none.
- **The check runs before every fit** and stops it when it blocks. On business F that adds about 1.4 seconds, most of it importing pandas. Only the structure checks run there, since no other check can stop a fit, and on business E's 21 channels the rest take minutes. `rapid-mmm check` and `--strict-data` run them all.
- **`--skip-check` takes a reason, and gets past three problems only:** under 52 weeks of history, an outcome of zero in some weeks, and, with PyMC-Marketing, a channel with no spend. A model can be fitted on those with less certainty. hb scales a channel by its average spend and Robyn stops on a column that never varies, so neither can fit a channel with no spend, and I haven't tried it with Meridian. With anything else an engine would read wrong figures, so no reason helps. *(The [wider checks](#wider-checks-on-whats-inside-the-file-2026-12-28-rules-written-before-the-code) add a fourth, a week of spend larger than all the others put together.)*
- **The reason is shown to the client as typed,** on the report's model health slide and the dashboard, in quotation marks and untranslated. The model reads "Usable with caution" at best. The benchmark's reason is only saved with it, since the report doesn't rate the benchmark.
- **Dates are YYYY-MM-DD or refused.** 02/01/2023 is two different days in two countries. I fitted business F with day/month/year dates, all of them and one row in seven, with PyMC-Marketing 1.5.0 and 1.6.1: both stop with a Python error, and neither fitted weeks in the wrong order. A midnight time is accepted, since it names one day.
- **An `NA` in a number column is refused,** with its own message: it can mean there was none, or that nobody knows. This settles the question left open for 0.12.1.
- **Repeated rows are refused everywhere.** Robyn and the benchmark used to add them up, which doubled a week that was in the file twice by mistake. The same goes for a file by region read as national.
- **The benchmark's own holdout is the last 13 weeks,** a quarter, or 8 when 13 would leave under two years for the yearly pattern. It names them, and refuses bad spend cells though it doesn't use spend. `init` still writes no holdout, since that would change new Robyn fits *(until [0.13](#013))*.
- **An empty line with data below it is refused before a fit,** since it may be a week that was deleted. What reads the file afterwards (the report, a re-export) reads past it, because a finished model may have been fitted on it.
- **`[robyn]` includes numpy and pandas,** or the check couldn't run in an environment made for Robyn alone.
- **The experiment tools refuse negative figures too,** with the same message, and analysing a test now checks the geo data as designing one does.
- **Schedules set up with the old `--skip-check`** have no reason to give, so a refresh stops before fitting and says how to set them up again.
- **Not covered:** a schedule whose engine environment is older than 0.12.4 stops on the new `--skip-check` until that environment is upgraded.
- **Left for the wizard's upload screen:** files that aren't UTF-8, semicolons, and column names with other capitals or a space at the end. They stop with a message today, except a file that isn't UTF-8, which still ends in a Python error.
- **Rejected:** converting `1,234` or `01/02/2023` (a wrong guess changes the figures without a sign); a `--skip-check` with no reason; letting it past every problem; a warning in place of a stop.
- **Where:** `rapid_mmm.data_file`, `rapid_mmm.data_check`; tests `tests/test_damaged_files.py`, `tests/test_data_file.py`, `tests/test_data_check.py`; [the learning](learnings/diagnosis.md#five-readers-of-one-file-disagree).

### Wider checks on what's inside the file (2026-12-28, rules written before the code)
- **Why:** a week of business F's social spend typed as 5,145,330 for 5,144.33 passed the data check and every engine. That figure is 144 times the channel's largest week in any region, and 94% of the social spend in its own region. That typo is the only result I knew when I chose the thresholds. They are my judgement, with no reference behind them, and they stay as they are whatever the samples show. No threshold has moved. Two of the rules changed after I saw results ([below](#two-of-the-wider-checks-changed-after-results-2026-12-28)), and are given here as they are now.
- **A series** is one region's weeks, or the whole file on national data. An empty cell counts as no week.
- **Spend spike,** per series, when at least 8 other weeks of the series have spend:
  - *blocks* when a channel's week, its spend columns added up, is more than all its other weeks put together;
  - *warns* when a spend column's week is over 5 times the 90th percentile of its other weeks that have spend (linear interpolation).
- **Outcome spike:** blocks on the same terms as spend, on regional and national data. The regional anomaly check only warns, and it doesn't run before a fit.
- **Outcome outlier,** on national data or a file with one region, where the regional anomaly check has nothing to compare: warns. Each week is divided by the median of the 4 weeks before it and the 4 after (those there are, at the ends). It is an outlier when that ratio is 1.5 or more, or under two thirds, and its log is over 5 robust standard deviations (1.4826 × MAD) from the median log ratio. It isn't when a week 51, 52 or 53 weeks away moved the same way by at least half as much in logs, since that is a season.
- **Zero run inside a flight,** per channel and series: warns on 4 or more zero weeks in a row between the channel's first and last week of spend, when it spends in at least 80% of the other weeks between those two and the run is over twice as long as its longest other pause there.
- **Abrupt start or stop,** per channel, regions added up: warns on 13 or more zero weeks before its first week of spend or after its last, when that is over twice its longest pause in between, and the 4 weeks of spend next to it average at least half the median week of spend.
- A channel the 26-week dark-run warning already names isn't named again by the last two rules.
- **Units,** on the file's totals: warns when an outcome in money is less than the spend, or over 1,000 times it, and when a count is over 10 for every 1 of spend. The outcome's name says which it is, then Meridian's `kpi_type`. A name that doesn't say ("sales") is judged as money, and the warning says what to do if it's a count.
- **Units never block:** a launch can spend more than it earns, and hb and PyMC-Marketing configs can't say that the outcome is a count.
- **`--skip-check` gets past a spend spike, not an outcome spike.** A burst of spend can be real, only the person with the data knows, and a model can be fitted on it. With an outcome spike, one week holds over half of everything the model explains, so its returns would mostly describe that week.
- **The rules sit in the data check, not in the reader.** The file can be read, and whoever skips the check needs the engine to read it. Every fit command runs the check first, so every engine stops.
- **A fit prints one of the warnings, the week of spend far above its own history,** and goes on. A scheduled refresh writes it to its `summary.txt` too. The other warnings run only in the data check. This one is quick to work out, and it is what a typing mistake gets when it stays under the blocking line, as one region's does in a national file. A week already named in the note about the `--skip-check` reason isn't repeated, and that note goes to `summary.txt` as well: a reason given for a short history also gets a later typing mistake past the check.
- **The report builds on models fitted past the check** when every model in the run was fitted past the same problem: the same channels and regions, or the same outcome. It used to stop on its weekly data, so a reason given with `--skip-check` never reached the health slide in a run that names the weekly file. Any other problem still stops it. The report adds up a channel's columns as the data check does, so it stops on the weeks a fit stops on.
- **A model's record and grades.json name the week, not its figure.** An export's record of its data has held no figures [since 2026-12-23](#exports-hold-keyed-fingerprints-of-the-data-not-figures-2026-12-23), though its `holdout_predictions.csv` has the outcome by week. `diagnosis.json`, which a fit writes only with `--strict-data`, is the whole check, so it has the figure of each week it names.
- **Clean samples:** B, C, D, E and F, by region and with the regions added up, and a retail file that isn't in the repo. Sample A has no weekly file. None may block, and none does. B and E get one warning each about a week of spend, E's regions added up get one about the last week of revenue, and the retail file gets two. `tests/test_diagnose_contents.py` holds B to F to this. B joined the list after it had blocked under the first version of the rule.
- **Known gaps:** two typos of the same size in one series can each stay under the blocking line. So can one region's typo once the regions are added up: the one above is then 39% of business F's social spend, 65 times its usual high, and only warns. Two lost stretches of spend of similar length aren't named ([the cost](#two-of-the-wider-checks-changed-after-results-2026-12-28) of the rule as it is now). [What the check can miss](commands.md#what-the-check-can-miss) lists the last two for users. Every fit has refused a file with an empty line since 0.12.4, but the report reads past one for models fitted before, and the row number it then gives for a week is too low by the empty lines above it.
- **Where:** `rapid_mmm.diagnose.contents`, `rapid_mmm.data_check`, `rapid_mmm.cli.refresh`; tests `tests/test_diagnose_contents.py`, `tests/test_cli_refresh.py`, `tests/test_damaged_files.py`, `tests/test_data_file.py`, `tests/test_report_data_checks.py`; `tests/content_rules.py` holds every rule a second time in plain Python, and the tests compare the two.

### Two of the wider checks changed after results (2026-12-28)
I changed two of the [rules above](#wider-checks-on-whats-inside-the-file-2026-12-28-rules-written-before-the-code) after seeing what they did. No threshold moved: 8 weeks, 5 times, 4 weeks, 80% and twice a pause are the figures written down before the code.

**Spend spike: a fit stops on the channel's week, no longer on one column's.** The warning still looks at each column.
- **Before:** sample B's fit stopped on `social_static_b`, a test creative with 0.15% of the social channel's spend, in two regions. The message said that week would decide the channel's return by itself, which was false.
- **After:** sample B's fit starts. In north the creative's week is a warning, at 5.2 times its usual high. In metro it is still more than the creative's other weeks put together, but under 5 times its usual high, so nothing names it.
- **Why:** the return is the channel's, so a week can only decide it by being most of the channel's spend.
- **The typo:** 5,145,330 for 5,144.33 still blocks business F by region, and blocks in each of three creatives sharing that spend 60/30/10. Typed over any week of sample B's seven creatives, it blocks every time. A creative's own figure typed 1,000 times too high blocks in 78% of sample B's weeks by region, warns in 17%, and passes in 5%.
- **On national data** the rule gives business F the same answer as before, since each channel has one column. A national figure typed 1,000 times too high blocks in 621 of 624 weeks. One region's typo, added into the national figure, is the known gap above.

**Zero run: it must also be over twice as long as the channel's longest other pause.** The start and stop rule already said this, with the same figure.
- **Before:** the warning named channels that are flighted on purpose. On simulated channels with 4-week flights over 156 weeks it named 38% of those on air 70% of the time and 83% of those on air 80%. The test suite's clean panel is flighted that way, and five tests on it failed.
- **After:** 6% and 8% on the same channels, and the five tests pass.
- **Why:** a pause as long as the channel's usual ones says nothing about missing data.
- **Checked on new channels:** `scripts/zero_run_chance.py`, seed 1228, 5,000 channels for each figure. I left the rule alone after seeing these.

Flighted channels named, all false alarms, as first written → now:

| Weeks of data | Flights | On air 60% | 70% | 80% | 90% |
|---|---|---|---|---|---|
| 104 | 4 weeks | 19.5% → 5.9% | 48.8% → 9.1% | 84.2% → 10.8% | 91.0% → 26.5% |
| 104 | 6 weeks | 37.4% → 10.9% | 64.2% → 13.9% | 87.0% → 20.9% | 80.3% → 37.5% |
| 156 | 4 weeks | 7.0% → 1.7% | 38.7% → 6.1% | 84.3% → 7.5% | 97.7% → 11.3% |
| 156 | 6 weeks | 19.6% → 5.9% | 49.5% → 9.0% | 84.6% → 11.3% | 91.9% → 26.4% |

Always-on channels with 6 weeks of spend lost, share where a lost stretch is named, as first written → now:

| Weeks of data | Lost stretches | No other week off | 2% off | 5% off | 10% off |
|---|---|---|---|---|---|
| 104 | one | 100% → 100% | 100% → 100% | 100% → 99.1% | 99.9% → 92.9% |
| 104 | two | 100% → 0% | 100% → 0% | 100% → 0% | 95.5% → 0% |
| 156 | one | 100% → 100% | 100% → 99.9% | 100% → 98.5% | 100% → 90.0% |
| 156 | two | 100% → 0% | 100% → 0% | 100% → 0% | 99.7% → 0% |

- **The cost:** two lost stretches are named only when one is over twice as long as the other, since each counts as a pause of the other. A second pause of 3 weeks is enough to hide a stretch of 6.
- **What it still gets wrong:** a flighted channel on air 90% of the time has few pauses, so one often stands out. Up to 38% of those are named.

### An export that lists a channel twice doesn't load (2026-12-29)
- **Found:** Robyn models each spend column separately. With two columns under one channel name, the export had two rows for the channel, and the report, the dashboard and the tools kept the last ([issue 136](https://github.com/dataloton/rapid-mmm/issues/136)). Every version from 0.6.0 to 0.12.3 did this.
- **Decision:** Robyn refuses the config before the fit. Loading an export with a channel twice in one region, or twice nationally, stops too, and so does writing one. The model has to be fitted again.
- **The cost:** one such export stops every model in its folder after the upgrade. The message says how to load the others meanwhile, and the release notes say it too.
- **With it:** a channel can't have a control's name ([issue 137](https://github.com/dataloton/rapid-mmm/issues/137)). The data check and PyMC-Marketing put both in one table and stopped with a Python error. The rule holds for every engine, since each fit runs the data check first, so hb and Robyn no longer accept such a config.
- **Where:** `robyn_export.one_column_each`, `results.one_row_each`, `data_file.check_names`; tests `tests/test_channel_names.py`; [the learning](learnings/engines.md#two-rows-with-one-name-and-only-the-last-was-kept).

### The strongest channel is the one most models rank first (2026-12-29)
- **Found:** the report picked its strongest channel by the middle value across the models, and said "in every model" ([issue 138](https://github.com/dataloton/rapid-mmm/issues/138)). One model of four on business C and one of three on business E rank another channel first.
- **Decision:** a channel is the strongest when more than half of all the models rank it first. The report says "in every model" when all do, and gives the count when most do. Two of four isn't a majority: it then says the models don't agree and how many rank each channel first.
- **Ties:** a model whose top two channels print the same return has no first choice, and stays in the total. The report's own rounding (one decimal) decides, with no other threshold. No sample has a tie.
- **Breakeven:** "above" and "below profit breakeven" need every model, on the budget map, for the next dollar and on the channel pages. Otherwise the sentence says the models disagree.
- **A model ranks all its own channels,** also one that another model lacks. The report leaves that channel out, so it is never the strongest, but it can keep another from being first in every model.
- **The charts keep the middle value.** The map draws its bubbles there, so its box can still name the highest one when that channel isn't graded A or B. When the models put it on both sides of the line, the box says in how many it is above. It names none when the two highest print the same return. When the headline's channel is another one than the box's, the headline names it.
- **Removed:** "Both are worth testing first because they move the most money". It named the fourth-largest budget of seven on business D, and on business E the same report has no test to recommend.
- **Where:** `Facts.tops`, `firsts`, `strongest`, `side` and `margin_holds` in `report/business.py`; tests `tests/test_strongest_channel.py`; [the learning](learnings/report.md#in-every-model-is-checked-model-by-model).

### A channel one model lacks stays in the report (2026-12-29)
- **Found:** the report kept only the channels every model has, and said nothing about the others. Their spend was missing from the totals ([issue 141](https://github.com/dataloton/rapid-mmm/issues/141)).
- **Decision, spend:** spend, shares and channel counts include every channel that any model has. The business spent the money whichever model was fitted on it, and whether or not that model passed its health checks.
- **Decision, returns:** revenue from media, base sales, profit, the return per $1 and the budget scenarios come only from the models with every channel, and the report says so. A model without TV credits TV's effect to its other channels or to its base sales, so its total can't stand beside the others'.
- **Decision, the channel itself:** the summary names it with its share of spend and the model that lacks it. It isn't ranked, graded or put on the budget map. The report still gives each model's own return for it.
- **Decision, the recommended test:** it stays only when the channel is a smaller budget than the one to test. Otherwise the first step is to fit the model again with the channel.
- **Decision, regional pages:** they use a model with regions and every channel, or are left out with the reason.
- **When no model has every channel, the report stops.** This is also what happens when one model has `social` and another has `facebook` and `instagram`. Adding the three would count the same spend twice, and nothing in the exports says they are one channel. It also stops when only a model left out for its health has a channel, since no other model can say what that spend returned, and when no channel is in every model, since there is nothing to compare.
- **Rejected:** leaving the spend out and saying so in a footnote. The total would still be wrong, and a client may not read the footnote.
- **A spend column that isn't there stops the report.** The spend of every channel counts, so the report says which column the config or the weekly data lacks.
- **Tools and dashboard:** `compare_models` names the models that lack a channel, and compares budget advice only between models with every channel. With fewer than two of those it compares none. The dashboard's optimiser still limits the channel by its grade on file, as `optimize_budget` does, and says which models that grade comes from.
- **Where:** `Inputs.missing_channels`, `every_channel` and `whole`, `check_channels` and `check_spend_columns` in `report/data.py`; `compare.lacking`; tests `tests/test_missing_channel.py`; [the learning](learnings/report.md#a-channel-one-model-lacks-still-costs-money).

### A count isn't money, and its column's name says so (2026-12-29)
- **Found:** hb, PyMC-Marketing, Robyn and the no-media benchmark exported every outcome as revenue unless `--outcome` said otherwise, so the budget tools took the spend off orders ([issue 152](https://github.com/dataloton/rapid-mmm/issues/152)). The dashboard and the client report showed orders as money whatever the label ([issue 153](https://github.com/dataloton/rapid-mmm/issues/153)).
- **Decision:** without `--outcome`, a fit and an export read the name of the outcome column, by the rule `init` uses for Meridian. A count gives `kpi`, the label Meridian's own exports have, so all four models can be compared. Money gives `revenue`. A name that doesn't say, such as `sales`, stays `revenue`, and the command prints a line about it. `--outcome` always wins.
- **A person's choice is recorded, and nothing overrules it.** `bookings` can hold money, so each export says what its label came from: the option, Meridian's config, the column's name, or nothing. A scheduled refresh repeats the outcome that the export in place says someone gave. An export from before 0.12.4 can't say. When it calls a column of orders `revenue`, the dashboard, the budget tools and a refresh read it as a count, and exporting it once more with `--outcome revenue` settles it.
- **A `kpi_type` in Meridian's config is a choice, with two exceptions.** One that doesn't give the export's own label was changed after the fit, so it says what the next fit will be. And before 0.12.4 `init` couldn't read a name such as `sign_ups` or `Commandes` and wrote `"revenue"` by itself. That line looks like one somebody typed, so for these names it settles nothing, in an old config or a new one: the model is taken as one of a count, and no client report is built. The way out is `"non_revenue"` and a new fit, or another name for a column that does hold money. The new name goes through `init`, since Meridian may read a copy of the file that `init` made.
- **Meridian's word for a count is `non_revenue`,** and `init` wrote `non-revenue` until 0.12.4 ([issue 169](https://github.com/dataloton/rapid-mmm/issues/169)). Both are read, so a config from an older `init` needs no edit ([the learning](learnings/engines.md#meridians-word-for-a-count)).
- **A Meridian model fitted on orders as revenue isn't compared with any other.** The other engines only write the label at the export. Meridian fits by it: for revenue its default ROI priors have a median of 1.2, which is likely for euros per euro and not for orders per euro. Its figures are orders all the same, so they don't go beside a model of revenue either. It is compared under a label of its own, "orders fitted as revenue". So `compare_models`, the answer for every model and the dashboard say that the outcomes differ, until the model is fitted again.
- **One property decides whether a budget's extra spend comes off,** `MMMResults.money_outcome`, and it asks the same rule. So the budget tools and the dashboard agree about an older export too, and `net_note` says why nothing is taken off. An answer that only names the outcome gives the export's own label.
- **The page has no commands.** It may be sent to anyone, so its note says what it shows and why. How to settle it is printed by the command that builds the page, and is in a refresh's summary.
- **An older model goes by what its own fit left.** From 0.12.2 `data_profile.json` holds the column it was fitted on. The config beside the export says whether someone chose the label, and is ignored when it names another column: it was changed since. For a fit from before 0.12.2 nothing shows such a change, so the config is taken as the fit's. The config a run file names comes last: it is one for all the models, and often another engine's. For Meridian the column isn't enough. With `"non_revenue"` and a `revenue_per_kpi` column in its config, its results are in revenue, and the profile still says `orders`. So a Meridian export keeps its label until a Meridian config for that column is found. When that config has lost its price since the fit, or is the run file's for another Meridian model, the files look the same as for orders fitted as revenue. That is the likelier case, so the model is read as one.
- **On the dashboard, a count has no currency and is never set against the spend:** no break-even line, no "P(ROI > 1)", no figure after the spend. "ROI" and "marginal return" stay, since the page defines them per unit of spend. The returns have three digits, because one euro may bring a hundredth of an order and two decimals gave two channels the same figure.
- **The client report waits.** It is written for money from its first slide, so it stops for a count, before it writes anything, and a scheduled refresh skips it and says so. One model of a count is enough, also one left out for its health: they all explain the same outcome. The message says to build the dashboard instead, and how to settle it when the outcome is money. A report written for counts [comes later](#any-release).
- **French names:** `Chiffre d'affaires` is money, and so is `CA` as a whole name, since "CA" inside a longer one can be Canada. `Commandes`, `Inscriptions` and `Réservations` are counts, but `Commandes HT` and `Commandes TTC` are money: an amount is before or after tax, a count isn't. `Ventes` doesn't say, like `sales`.
- **A name that can be either doesn't say.** `order_total` and `purchase_price` can be what one order is worth, so they stay `revenue`, with the line. `total_orders` can't, so it is a count. `order_amount` and `customer_spend` are money.
- **Rejected:** stopping a fit when the name doesn't say, which would stop most models of `sales`; asking for a new fit, since the label is only written at the export. Robyn fitted twice on the same orders, told `revenue` and then `kpi`, exported the same files byte for byte except for the label. Also a new setting to say that the `"revenue"` of a column such as `sign_ups` is meant: renaming the column says it.
- **Where:** `outcomes.record`, `outcomes.says_count`, `MMMResults.money_outcome`, `dashboard.with_counts`, `cli.refresh.no_report`, `report.data.stop_on_a_count`; tests `tests/test_outcomes.py`, `tests/test_dashboard_counts.py`, `tests/test_cli_refresh.py`, `tests/test_report_counts.py`; [the learning](learnings/tooling.md#a-label-that-nobody-had-chosen).

### The scenarios give each grade's quarterly limit (2026-12-29)
- **Decision:** a move on the scenarios slide or a region's scenario page that is larger than its channel's grade allows in one quarter carries the limit ("C: at most 5% a quarter"), for A, B and C. A D already carries "test first" or "evidence first". The limits are the buying limits of 2026-12-21, or the run's `buying_limits.json`.
- **Why:** business E's best case raised TV, a C, by 50% with no flag, while TV's own page allowed 5% a quarter.
- **The flag gives the pace of a yearly plan.** Each step is a share of the spend at the time, so F's 23% rise on TV, a B, takes two quarters, and "past its limit" would have been wrong. F's 50% cut on paid social, also a B, takes five, since four steps of 15% cut 48%. A 50% cut on a C takes 14. So the note under the cards says the yearly figures apply once every move is complete, which can take several years.
- **As shown:** the limit is compared with the percentage on the slide, so "+15%" on a B has no flag.
- **Colour:** the pace is amber, and red stays for a D and for "beyond observed spend". A move can carry both. The words say it without the colour.
- **Room on the slide:** the region table shows as many of its four regions as fit above the note. Business D's cards carry two flags on some moves, so its slide shows three regions and the note counts the other 15. In French, the models' columns on the cards are as wide as their names need.
- **No figure changes.** The scenarios keep the same bands for every grade.
- **Rejected:** a longer note, "in steps, that can take several years". It added a line on business F's slide and pushed the region table below 15 px.
- **Where:** `_pace`, `_pace_note` and `_overview` in `report/appendix.py`, `quarter_limit` in `report/answers.py`, `PACE` and `_engine_widths` in `report/draw_appendix.py`; tests `tests/test_quarterly_limits.py`; [the learning](learnings/report.md#a-limit-stated-on-one-page-binds-the-others).

### A report never guesses a currency (2026-12-29)
- **Found:** the report took its currency from the run file, else from its first healthy model, and read none as dollars. A business in euros could get a client report in dollars, and so could one whose other models named the euro ([issue 144](https://github.com/dataloton/rapid-mmm/issues/144)).
- **Decision:** a run has one currency: the one any of its models names, else the run file's. An export from before 0.12.4 often names none, so one with no currency beside another in EUR is read in EUR.
- **Two that differ stop the report and the dashboard,** and the message says which model is in which. Both set the amounts side by side, and neither converts them.
- **A run file in another currency than its models stops them too** (added 2026-12-30). It would relabel amounts recorded in euros as Canadian dollars without a word. The message names both and says how to correct either one. A run file still settles the currency when no model shown names one.
- **A model left out for its health stops nothing** (changed 2026-12-30), since none of its amounts is shown. It was fitted on the same data, so it names the currency when neither the other models nor the run file do. Two such models that differ settle nothing, and the amounts have no symbol.
- **With none, amounts have no symbol,** and the executive summary says why. This replaces the rule of 2026-12-24, which kept dollars.
- **"The next dollar" is for dollars.** English said it for every currency, in 18 texts ([issue 98](https://github.com/dataloton/rapid-mmm/issues/98)). Euros and others get "the next €1", and no currency "the next unit spent". French never used the word.
- **Text that isn't a code counts as a currency of its own.** Alone, "$" is shown as it was given. Beside CAD it stops, because "$" can be five currencies.
- **Rejected:** converting, which needs a rate and a date that nobody gave; asking for the currency before a report is built, which would stop every run made so far.
- **The tools wait for 0.13.** `compare_models` and the budget tools still treat a missing currency as another one ([issue 158](https://github.com/dataloton/rapid-mmm/issues/158)).
- **Effect on the samples:** business D is in Canadian dollars by its Meridian export, so its labels gain "(CAD)". No figure changes, and no other sample does.
- **Where:** `currencies.of_run`, `report.data.load`, `dashboard.in_one_currency`, `i18n.MONEY`, `exec.no_currency` in the catalogues; tests `tests/test_run_currency.py`, `tests/test_i18n.py`; [the learning](learnings/report.md#no-currency-isnt-the-dollar).

### Chart.js is inside every dashboard page (2026-12-27)
- **Decision:** the package carries the released Chart.js 4.6.2 file, unchanged, with its licence and that of the colour library its build includes. Every page contains a copy with both notices, and its Content Security Policy allows no request at all.
- **Rejected:** a separate file beside `index.html` (a dashboard is sent as one file, and would lose its charts); loading it from jsDelivr when the reader is online (it tells a third party who opened the page).
- **Cost:** about 215 KB a page. Business F's went to 4.51 MB, 1.28 MB compressed.
- **Where:** `dashboard.chart_library`, `scripts/vendor_chartjs.py`; tests `tests/test_dashboard_offline.py`; [the learning](learnings/dashboard.md#a-page-that-contacts-nobody).

### PyMC-Marketing's starting assumptions are checked whatever the curves and regions (2026-12-30)
- **Found:** the check that caps every channel at D when the priors put media's share of the outcome outside 1% to 30% ran only on PyMC-Marketing models that pool regions, with geometric adstock and logistic saturation. For any other, `prior_check.json` wasn't written. The command said so and `grades.json` listed the check as not assessed, but the channel's grade and its reasons didn't mention it ([issue 171](https://github.com/dataloton/rapid-mmm/issues/171)).
- **Decision:** when the config doesn't give the priors, media's share is worked out from the export's own prior draws (`prior_roi` in `model_info.json`): draw by draw, each channel's return times its spend, added up over the channels and divided by the total outcome. The file, the `gate` block and the limits are the same. `method` in the file says which way it was, and that this one covers the whole period.
- **One draw is one set of priors,** so the same draw is read in every channel. Adding up each channel's own range would give a wider or a narrower total than the model has.
- **Models whose config gives the priors keep that calculation,** and their files don't change. They pool regions and have geometric adstock and logistic saturation. On business F the two ways give 3.9% to 25.0% (config) and 3.6% to 25.7% (draws). So that one model never has two answers, a saved model of that kind exported without its config still says that it needs it. One from someone's own code, which has no config, is read from its draws.
- **The saved model decides which way it is, never the config on its own.** After a D, someone changes the config and may export the old model again before fitting it: the config's calculation would pass a model that fails. PyMC-Marketing keeps a model's outcome, channels, curves and priors with it, whoever built it. So the config is used only when it gives the same ones, on the same region column. Otherwise the fit's own file is kept, or the model's draws are read, and the command says that the config isn't the model's. The file is always the saved model's, so one written with `--config` now has the fit's record too, and a later export without `--config` keeps it.
- **It is checked on the data it was fitted on,** which PyMC-Marketing also keeps with it, never on the data file, and with the seed of its fit. With the settings that the changelog names, business C's model fails at 6% to 42%. Two earlier years of sales without recorded spend, added to the file after the fit, would have made it 3% to 22%, a pass. Near a limit, another seed can do the same.
- **A gap in that data counts as 0,** as it did in the fit. Before 0.12.4 a file could have an empty cell, or a region without a row for some week. PyMC-Marketing fits both as 0 but keeps them blank, so the check of a model that pools regions gave no number, and a grade took that as passed. Grading now lists such a check as not assessed, and an export doesn't keep it. No grade changes.
- **Numbers count as the same to about six digits.** With `effect_prior: "roi"` the priors' centres come from the data's spend and outcome, and another computer can round them differently.
- **Under a log link the draws aren't added up.** The channels' effects multiply there, and PyMC-Marketing says that they don't sum to media's own. The export records the link, and such a model gets no file unless its config gives the priors.
- **Checked on eight small real fits:** each is recognised from its own config, and each changed curve, prior and list of channels is noticed. On six of them, the channels' returns times their spend add up to the model's own total for media in every prior draw.
- **What it does to grades:** PyMC-Marketing's defaults put media at 145% to 690% of revenue on business F's national totals, and at 183% to 307% by region without pooling. Both fail, so channels that had C get D and a buying limit of 0%. No limit, grade rule or default changed.
- **`prior_gate` still refuses these models.** It runs before sampling, when there are no prior draws yet.
- **Rejected:** writing each model's priors again in numpy, which takes a formula per adstock and saturation that must follow the library's; a cap at C for "not assessed", which would say less than the draws already show.
- **Left as it was:** the calculation from the config doesn't read a log link, `time_varying_media` or `adstock_first: false`.
- **Where:** `priors.draws_prior_check`, `pymc_export.config_gives_priors`, `pymc_export.check_from_export`; `tests/test_prior_check_export.py`; [the learning](learnings/engines.md#a-prior-predictive-gate-tells-the-priors-apart).

### init gives hb and PyMC-Marketing their starting assumptions (2026-12-30)
- **Found:** on 9 December I chose one starting assumption for every engine, [a return of about 1.2 per 1 spent](#roi-scaled-effect-prior-r23-q1), and rejected hb's `HalfNormal(0.25)` and PyMC-Marketing's `Normal(0, 1)`. The configs of business D's plan, E and F have it. `init` never wrote it, so a new user's fits started with media at 15% to 201% of revenue in hb and at 1.1 to 14.9 times the revenue in PyMC-Marketing on businesses C, E and F. They failed the check, and every channel got D ([issue 175](https://github.com/dataloton/rapid-mmm/issues/175)).
- **Decision:** for an outcome in money, `init` writes `"effect_prior": "roi"` in hb's config, and `"geo_pooling": {"sd": 0.2}` with it in PyMC-Marketing's. It is the one exception to the rule that `init`'s configs carry no model settings.
- **National data too.** PyMC-Marketing's setting needs pooling, which needs a region. The fit adds one in memory (`pymc_export.one_region`), and nothing outside the fit sees it.
- **Rejected: a copy of the file with a region column,** as Meridian has for its population. It gives the same model, figure for figure, but a registered test names real regions, so none of them would calibrate it. The copy would also count as other data until rebuilt and checked, and go out of date when the file changes.
- **`init --force` says when it gives an engine another model.** `doctor`, `check` and a refresh advise it for a data file that moved or changed, and it now replaces a config without the settings by one with them. It prints one line: "hb and PyMC-Marketing now start from each channel's return, so their next fits will differ from the last ones." Otherwise `init` prints nothing about the settings.
- **The engines' own defaults stay.** Changing them would change what every config without the settings fits, with nothing in the file to show it. A model of a count needs them too.
- **Not for a count.** The settings fix a return in money. With one order per $60, they put media at 273% to 1,537% of business F's orders in hb and 223% to 1,498% in PyMC-Marketing. The defaults fail too, so a model of orders keeps its D. What it should start from is open for 0.13.
- **Passing this check doesn't make a fit healthy** (added 2027-01-01). I fitted two made-up businesses three times each with the old and the new settings.
  - Media's share came closer to the truth: from about 21% to 10% for a shop whose true share is 9%, and from 60% to 48% for a hotel group whose true share is 4.5%.
  - hb failed the health check on the shop as often as before, in two of three fits. PyMC-Marketing failed it on the hotel group in all three, and in none with the old settings.
  - The health limits stay, and so does the default `target_accept`, 0.95.
- **The check's limits aren't touched.** With the settings, businesses E and F pass with both engines, by region and national. C doesn't: it spends 11% of its revenue on media. A small budget fails at the other end, because media's range has to start at 1% or more. On business F's national totals with other budgets, both engines pass at about 2% to 7.5% of revenue with four channels, at about 3% to 6.5% with two, and hardly ever with one. On business E's, with ten channels, they pass at about 1.5% to 9%.
- **The advice after the D names the settings,** for a model of money that was fitted without them, in `grades.json` and the tools' answers. The dashboard and the client report go to a client, so they say "Refit the model with starting assumptions based on each channel's return."
- **Where no setting raises the D, the next step says so.** A model that fails with the settings reads "None yet. The model already has the recommended starting assumptions, and at this level of media spend they don't pass this check." A model of a count reads "None yet. There are no recommended starting assumptions for a count, such as orders." Both used to read "Review the model's setup and refit it.", which ends in the same D.
  - A channel's grade is its lowest model's. The settings that another of its models lacks don't raise it, so they aren't offered beside a "None yet.", and no test is planned for the channel. The other steps it needs come after it.
  - A model of money without the settings reads "None yet. At this level of media spend, the recommended starting assumptions don't pass this check either." when they fail on its own data. Only the exporter has those data. So when a model fails the check, the exporter works it out once more with the settings, on the same data and with the same seed, and `prior_check.json` holds the answer (`with_effect_prior_roi`). The same figures mean that the model already has the settings.
  - Rejected: an estimate from the export's totals, each channel's return under those settings times its spend. hb sets a channel's return at its median week, on a curve that flattens, so weeks of heavy spend bring less. On simulated data with four weeks in thirteen at four times the usual spend, 9.5% of revenue in all, the estimate ended at 35% and hb's check at 28%, which passes. The estimate also couldn't see that a model starts from the same return with a wider spread.
  - The second result keeps the model's own seed and `adstock_prior`, as someone does who follows the step. The widths that a config can set (`geo_pooling_sd`, `roi_prior_sigma`, `half_saturation_sdlog` and `lam_prior`) go back to their defaults.
  - **A named step has to be enough.** PyMC-Marketing's names the pooling's `sd` with `effect_prior`, because a model can pool with another one. A model that sets one of the other widths would do what the step says and could get the same D: business F by region passes with the settings, and with `geo_pooling_sd` at 0.6 as well hb puts media at 5.1% to 32.9%. The file says so (`own_spreads`), and the step stays the general one. It does too when the settings fail, because narrower widths can pass where the defaults don't: with hb's `roi_prior_sigma` at 0.6, business C ends at 8.1% to 27.6%.
  - The second calculation can't stop a fit, whose draws may not be saved yet. When it fails, the command says so, the file leaves its answer open, and the step stays the general one.
  - An export from before 0.12.4 has no such answer. hb's step then names the setting when the model hasn't got it, and otherwise asks for a review. Exporting it again adds the answer.
  - PyMC-Marketing needs the fit's config for that answer. Exported without `--config`, or before 0.12.4, a model that fails gets the general step, because nothing shows that the settings are enough.
  - Data that block the grade come first: the check on starting assumptions runs again once they're fixed.
  - The report and the dashboard say it after "Next step:", with any other step under "Also needed:". Their line on spend stops at "Don't move spend on this figure.", because there is nothing to fix first.
  - "Review the model's setup and refit it." stays for a model with another curve, for one with widths of its own, for an export that doesn't say whether the settings are enough, and for money under a name that doesn't say so, such as GMV.
- **The finding gives the range.** The report said that the starting assumptions "would put media at most of revenue". With the settings, business C's range is 6% to 42%, so that is false. It now says "The model's starting assumptions put media at 6% to 42% of revenue, and this check accepts 1% to 30%.", with enough decimals that a failing 30.04% never reads as 30%. The answer beside it says "the starting assumptions are out of range" in place of "the model's setup needs review".
  - The fault's name in `grades.json` says "an implausible share of the outcome", true of a small share, a large one and a count. The report and the dashboard still read a grades file with the former name.
  - `prior_check.json`'s rule and the message that stops a fit still say "revenue" ([issue 180](https://github.com/dataloton/rapid-mmm/issues/180), for 0.13).
- **Where:** `priors.RECOMMENDED`, `priors.beside_recommended`, `pymc_export.one_region`, `pymc_export.plan_options`, `grading.start_fix`, `grades.NO_START`, `grades.for_client`, `report/answers.py`; `tests/test_report_answers.py`, `tests/test_prior_check_export.py`, `tests/test_pymc_fit.py`, `tests/test_dashboard_grades.py`; [the learning](learnings/tooling.md#a-default-i-chose-that-init-never-got).

### No "path to yes" in the client report (2026-12-31)
- **Found:** the headline of "Your questions" said that every question without a yes had "a path to yes", and so did the heading over each next step ([issue 202](https://github.com/dataloton/rapid-mmm/issues/202)). On business E, what would help the next test ends at a chance of about 28% against the 80% target. On business F, the next step under "Which channels deserve more budget?" is to hold the spend.
- **Decision:** the headline stops at the count, which is always true. The heading is "What would help", as it already is over the next test's box.
- **"Is media driving revenue?" names a test on the largest channel only when the report recommends that test,** or when nothing is graded yet and no test is ranked. Otherwise it says to re-run the models on new data. Without any 90% range to narrow, it names no step.
- **Rejected:** promising a path only where the figures show one. Whether a test ends in a yes depends on its result, which nobody knows before it has run.
- **Where:** `questions` in `report/business.py`, `q.count` and `draw.path` in the catalogues; `tests/test_next_test.py`.

### A Meridian fit names the column that is the same in every region (2027-01-01)
- **Found:** with data by region, Meridian's default is a knot for every week. It refuses that beside a control or a channel that is the same in every region, because the column and the week's own effect can't be told apart. `init` leaves the default, so its config can't be fitted for such data ([issue 205](https://github.com/dataloton/rapid-mmm/issues/205)). Business C's promotion and business F's holiday are such columns. The message called it a bug in Rapid MMM.
- **Decision:** the message names the column and says to set fewer knots than there are weeks. It recommends no number, because none is tested well enough. One knot for every four weeks failed three of six fits. The committed fits of business C with 10 knots and business F with 13 have an R-hat of 1.024 and 1.009, but each is one fit.
- **When a column counts as the same:** every week, its spread over the regions is below 0.0001 of its scale, as in Meridian. A control's scale is its own spread. A channel's is its median spend per person in the weeks that have any, so a budget split by population counts and one with the same amount in unequal regions doesn't. A region's population is the average of its rows. Where one has none, no channel is named.
- **Tried for `init` and not adopted: one knot for every four weeks.** I fitted business C (26 knots) and a copy of business D with a national holiday (39 knots) three times each. C was "Not reliable" in two of the three, with an R-hat of 1.060, 1.086 and 1.008. D's copy was in one, with 1.040, 1.046 and 1.162. The limit is 1.05. In the four repeats, the R-hat of the channels' returns was at most 1.016, so it is the baseline that doesn't settle.
- **Open:** what `init` writes for such data. Issue 205 stays open until that is settled. The health limits stay.
- **Rejected:** leaving the column out, which hides a known driver of sales.

### Where only one side left weeks out, the comparison says so (2026-12-30)
- **Found:** `exclude_geo_weeks` takes a region's unusual weeks out of an hb, PyMC-Marketing or Meridian fit. Robyn and the no-media forecast fit one national series and read every week. Nothing said so where they were set beside such a model ([issue 145](https://github.com/dataloton/rapid-mmm/issues/145)).
- **Decision:** the tools and the dashboard say it, with one sentence for the forecast and one for Robyn, each with the number of weeks and their regions. With more than five regions it gives their number. Leaving the weeks out of those fits too waits for [0.13](#013).
- **Both sentences call them unusual weeks.** The client report calls the held-out weeks "the weeks left out of the fit", so without the word a reader could take one for the other.
- **`rapid-mmm health MODEL` shows the comparison with the forecast** when the model doesn't beat it, with that sentence right after it. It had left the comparison out ([issue 174](https://github.com/dataloton/rapid-mmm/issues/174)).
- **The forecast's sentence doesn't say which way the comparison leans.** On business F I took 80% off Toronto's sales in two weeks. Right before the held-out weeks, that moved the forecast's error from 7.7% to 17.3%. In two earlier places it became 6.7% and 5.4%.
- **Which weeks count.** For the forecast, the ones before its held-out weeks: it never learned from the others. For Robyn, all of them, except the ones that the other model holds out anyway and any outside the period that Robyn models. They are counted by date, so the same week in two regions is one week.
- **PyMC-Marketing's held-out weeks do count beside Robyn.** Its exported model is fitted again on every week, so a week left out makes a difference there too. hb and Meridian export the model fitted without them.
- **Robyn's own held-out weeks count.** Its search and its choice of model use them, and its trend and season come from every week.
- **Data with one series has no region to name.** hb calls it `national`, Meridian `national_geo`, and a region column that holds one name has its own. All three are the same series, so the same week counts once. An export that doesn't list the file's regions, such as PyMC-Marketing's in a new folder, keeps the name it has. Beside Meridian, the sentence can then name that region and say "or" where both left the same week out.
- **Only fits of the same data.** A model fitted on other data isn't compared at all. A copy of the file that checks out, such as Meridian's with a population column, counts as its source.
- **An export that doesn't record its weeks gives no sentence.** Not known isn't the same as none left out. A list that can't be read counts as no record.
- **PyMC-Marketing's export records them from 0.12.4,** under hb's names. A model saved before then kept only the names of their indicators, and those don't tell a week left out from one of `event_geo_weeks`. So when it is exported again with `--config`, the two lists come from the config, provided it still describes the model and they give exactly the names in it. The saved file isn't changed. A later export into the same folder without the config keeps the lists, for a model with a fit record (saved by 0.12.0 or later). Whenever an export can't name the weeks, the command says so and how to add them.
- **Meridian's export records every week of a longer range,** which only a model of someone's own can have. It had recorded the first. Such a range can be a region held back to validate the model. The export can't tell the two apart, so the sentence calls those weeks unusual too.
- **Weeks in `event_geo_weeks` don't count** until 0.13. hb keeps them and gives them an effect of their own. PyMC-Marketing gives them the same indicator as a week left out.
- **No grade changes.** `grades.json` and the summary carry Robyn's sentence when both models count towards the agreement on some channel, since the weeks can be part of why they differ there.
- **Robyn's sentence is also in both planning tools.** `recommend_next_measurement` ranks tests by how far the models disagree. `design_experiment` lists what each model expects and how well the test tells them apart, and says it for the models in that list.
- **The dashboard's "Not compared" note counts weeks the same way,** by date and with the names of up to five regions. It counted one week in 12 regions as 12, and PyMC-Marketing's record now puts it on more pages.
- **The dashboard writes both sentences again** with its own names for the models and regions, in its own language. The tools answer in English with the names in `models.json`.
- **Rejected:** saying it of every comparison with a week left out, whatever the data or the held-out weeks. It would name weeks that made no difference to either side.
- **Where:** `evidence.kept_by_forecast`, `evidence.kept_by_robyn`, `evidence.kept_text`, `pymc_export.own_weeks`, `pymc_export.recall_weeks`, `pymc_export.unnamed_weeks`; `tests/test_left_out_weeks.py`; [the learning](learnings/engines.md#a-fit-that-leaves-rows-out-says-so-in-its-export).

### A refresh says that the no-media forecast is out of date (2026-12-30)
- **Found:** a scheduled refresh fits the models again and leaves the forecast as it was. The two were then made on different data, so no model was compared with it, and one that doesn't beat it rose from "Usable with caution" to "Healthy" ([issue 177](https://github.com/dataloton/rapid-mmm/issues/177)).
- **Decision:** the summary says so and gives the command, with the options that the forecast was made with. The dashboard's Model health tab says when a verdict leaves that check out.
- **Rejected: keeping the old verdict.** It was about an earlier fit on other data.
- **Open for 0.13:** the refresh makes the forecast again. The forecast's export has to record its config for that. Held-out weeks given as dates also need a rule, because they have to move when weeks are added.
- **Where:** `cli.refresh.forecasts`, `cli.refresh.forecast_again`; `tests/test_cli_refresh.py`, `tests/test_dashboard_takeaways.py`; [the learning](learnings/tooling.md#a-verdict-can-rise-because-a-check-went-missing).

### The wizard opens by itself the first time, and asks before it converts a file (2026-12-29)
I compared [the wizard's design note](design/setup_wizard.md) with the code, and ran 35 files through `init` and the data check, saved in the ways clients save them. [The changes the commands needed](design/setup_wizard.md#what-the-commands-need-before-the-screens) went in first, in a pull request of their own. The rest is built with [the screens](#the-wizards-five-screens-2026-12-31).

- **It opens by itself the first time.** Plain `rapid-mmm` and `rapid-mmm start` open the wizard when a person is at the terminal, the models folder has neither `workspace.json` nor `models.json`, and neither `MMM_MODELS` nor `MMM_DATA_DIR` is set. The terminal says so and gives the address. The wizard always writes `workspace.json`, so from then on both commands do what they do today, and `rapid-mmm wizard` opens it again. This replaces decision 1 of the design note.
  - *Rejected:* opening it whenever `workspace.json` is missing. `init` writes that file only when it is given a language, so people already set up would get the wizard every time, and so would scripts that run plain `rapid-mmm`.
- **Decimal commas:** the wizard asks, with a number from the file, and converts only its own copy. The engines still read nothing but plain numbers ([the rule](#one-reader-and-the-check-before-every-fit-2026-12-28)).
- **Dates written day/month/year are still refused in 0.12.4,** in one message that says how to change them in Excel. A file with both problems shows both at once. Business F saved with French settings was refused four times in a row, one reason at a time.
- **The wizard always asks for the currency,** since the spend is money even when the outcome is a count. Without one, a clean file always gets a warning that the wizard's user can't act on, and a report reads the amounts as dollars.
- **Every fit uses the config's currency when `--currency` isn't given,** in all four engines and in the no-media benchmark, and `init` has `--currency` ([issue 144](https://github.com/dataloton/rapid-mmm/issues/144)). If both are given and differ, the command stops and says so. The commands that export a saved fit again follow the same rule, so hb's and Robyn's got a `--config` option, as the other two had. The multi-touch import keeps its own `--currency`, since it reads no config. From 0.10.0 to 0.12.3 the check asked for the currency in the config and no fit read it, so a business in euros could get a report in dollars.
- **The check's verdict doesn't change.** A clean file with a currency is still "ready with caution", because the readiness questionnaire is missing, and that is a real limit. The wizard shows it under "Not checked", and says that nothing in the file needs correcting.
  - *Rejected:* taking the questionnaire out of the verdict, so that a clean file reads as ready.
- **The data check says where a problem is:** the region, the week or the row, as a fit does. `init` suggests French column names too.
- **`doctor`'s two commands for Robyn wait for 0.13** ([issue 107](https://github.com/dataloton/rapid-mmm/issues/107)). The wizard's system check shows ten engine states, and today's `doctor` gives the right command for each of them.
- **A gap in the weeks gives one finding** ([issue 147](https://github.com/dataloton/rapid-mmm/issues/147)). Weeks missing from every region gave two on national data, and by region a passed line that was false.
- **`health`, `dashboard` and the server read the engines fitted so far** ([issue 146](https://github.com/dataloton/rapid-mmm/issues/146)). They used to stop at the first one in `models.json` that wasn't fitted yet. That was every folder `init` made, until the last of its four engines was fitted.
- **The first screen doesn't ask for the business's name and category.** Nothing reads them. They come back when something does.
- **The last screen says that the setup holds back no weeks, so no channel can grade above Unclear yet,** with a link to how to add a holdout by hand. It also says roughly how long a fit takes, from recorded runs, and that the terminal must stay open. The holdout itself comes [first in 0.13](#013).
- **The last screen doesn't mention `--skip-check`.** It says what to correct. The terminal still names the option.
- **`profile.json` holds a name, an email, the AI apps and how they are used.** The report's "prepared by" line reads the first two. With no file, or no name, the report has no such line.
- **The wording** is in [the design note](design/setup_wizard.md#wording-settled-on-2026-12-29), in English and French.

### The wizard's five screens (2026-12-31)
[The design note](design/setup_wizard.md) says what each screen does. This is what I chose while building them.

- **The page has its own sentences for what the commands say, in both languages.** A refusal carries a short code and its values (`errors.UserValueError(code=, values=)`), and a finding is written from the data check's details (`wizard/findings.py`). The terminal prints what it did before. What has no sentence of its own is shown in the command's English, and marked as English.
  - *Rejected:* matching the terminal's English sentences by pattern, as the dashboard does. The page says things in another way than the terminal, in English too, and a pattern stops matching without a word when a sentence changes.
- **`charset-normalizer` comes with the package, not with an extra.** It finds the encoding of a file that isn't UTF-8. It is under 1 MB, with the MIT licence, and nothing but the wizard loads it. The wizard is the first thing a new user opens, so an extra would be missing just when it's needed.
  - *Several encodings can read the same file* and differ in a letter or two. Of those that read it equally well, the computer's own comes first, then Windows-1252, because Excel saves a CSV in the computer's own. The numbers are the same in all of them, and a column name with a wrong letter can be seen on the page.
- **An engine that is missing or doesn't load gets `rapid-mmm setup ENGINE`,** also where `doctor` gives the command to install again. That one replaces the installation the wizard runs from, and Windows refuses to replace a program that is running.
- **A dashboard's tab opens with the click, and waits.** The build takes about 20 seconds, and a browser blocks a tab that a script opens that long after a click. The link's address can't be guessed, so opening it may start the build.
- **A data check counts for one save.** Saving other answers makes its result count as none. "Check again" on a file named on the command line saves the same answers first, because the copies made from that file have to be made again.
- **A model fitted before the last save gets its fit command again.** The files' times decide.
  - *Rejected:* comparing the config with the hash that the fit recorded. A fit adds the tests it was calibrated on before it takes the hash, so the two differ without any change to the setup.
- **Someone who comes back starts on the last screen,** when the folder has a setup and no file was named. That is what the page promises beside the fit commands.
- **The first time, the command asks whether the terminal has a size.** On Windows a program whose output goes nowhere counts as being at a terminal, so a script that throws the output away would have opened a browser. It also asks whether a browser window can open. On a Linux server without a display Python would start a text browser in the terminal, so there both commands do what they did before.
- **`doctor`'s last line names `rapid-mmm sample`,** since `rapid-mmm start` no longer always shows the sample.
- **Left out:** `init` still reads the first line of a file its own way. It writes no copy, so it couldn't convert one anyway.
- **Where:** `plain_csv`, `wizard/`, `cli/common.py`, `doctor.for_page`, `column_hints.kind`, `init.to_fit`; `tests/test_wizard_*.py`, `tests/test_plain_csv.py`, `tests/test_cli_wizard.py`; [the lessons](learnings/tooling.md#a-page-that-runs-from-what-it-would-replace).

### The test planner gives a count no cost (2026-12-30)
- **Found:** for a model of orders, `design_experiment` and `recommend_next_measurement` took the spend off the orders, as if each were worth 1. Switching a channel off then always seemed to save money, so the ranking fell back on its floor of 1% of the spend moved ([issue 176](https://github.com/dataloton/rapid-mmm/issues/176)).
- **Decision:** the rule the budget tools have since 0.12.4 (`MMMResults.money_outcome`). Without revenue there is no net figure and no ranking by cost. The answer gives the spend and the outcome a test changes, each on its own. A design asks only the models in its average: one left out for its missing adstock doesn't decide. The ranking asks all of its models, because its 2x2 tests count every one.
- **The chance of an ROI above 1** goes for a count only (`outcomes.says_count`), as on the dashboard. "sales" can be money, so it keeps the chance. A count's `roi_note` says what its ROI counts, since `"roi": 0.0034` beside a currency reads as a loss.
- **Without a cost, the figures in the list of tests have three digits,** since a return in orders is small. For business F's models turned into orders worth 150 CAD each, a go-dark test on search cuts the disagreement by 0.000147, and four decimals made that 0.0001. The sentences beside the figures still round ([issue 179](https://github.com/dataloton/rapid-mmm/issues/179)).
- **The schemas are recorded on a model of orders too.** No sample explains a count, so `scripts/tool_responses.py` gives business F's exports that label. The figures aren't orders, and only the fields and their types are read.
- **A return keeps its own sign in the ranking** ([issue 188](https://github.com/dataloton/rapid-mmm/issues/188)). For a test that switches a channel off, `model_roi` is the outcome lost over the spend saved, both with their signs, so a channel that brings in money is above 0. The sentences beside it give the same sign. A 2x2 test's figure is the synergy, and its sign was right.
- **Open for 0.13:** a ranking that doesn't need the value of an order. Dividing what a test settles by the spend it changes is one way.
- **Where:** `design.why_no_net`, `recommend.recommend_next_measurement`, `outcomes.no_net`, `MMMResults.channel_roi`; `tests/test_planner_counts.py`, `tests/test_experiments.py`.

### The test planner averages models of one outcome and one currency only (2026-12-30)
- **Found:** `design_experiment` and `recommend_next_measurement` average the models' expected effects without looking at what each model counts. With one of revenue and one of orders, the average was neither ([issue 185](https://github.com/dataloton/rapid-mmm/issues/185)). `compare_models` warns about such models, and the budget tools don't compare them.
- **Decision:** when two of the models in the average count different outcomes, both tools stop and say what each one counts. Leaving one out would mean guessing which outcome the test is about.
- **When nothing tells whether two outcomes are the same,** as with `revenue` and `sales`, the answer stays, with a warning that says how to end it: which model to export again, and with which `--outcome`. A Meridian export takes none, so the others follow its name. A stop would hit everyone whose two names stand for the same figures.
- **One column is one outcome,** unless two exports say otherwise: `kpi` can hold revenue in one file and orders in another, and Meridian can turn orders into revenue (`revenue_per_kpi`). Two columns have one name when only capitals or the marks between words differ. Symbols count, so `Sales ($)` and `Sales (#)` are two.
- **Orders that Meridian fitted as revenue stop it,** unless every model is such a fit. They had the default priors of money, so another label doesn't help. That is the rule of `outcomes.label_of`.
- **A label that is only the default isn't anyone's word for money.** An export of a column named `sales` says `revenue` when nobody gave a label, so here it goes by its column. One made before 0.12.4 doesn't record a choice, so its `revenue` is read the same way. When it doesn't name its column either, the label is all there is and counts as revenue: an average of revenue and orders with only a warning would be the fault itself, and a wrong label is corrected by exporting again.
- **Regional data of another outcome gives no rates.** A test's noise is read from the weekly swings of that data, and the smallest effect that matters from the models, when nobody gives one. In two units, the assurance and the false positive rate are both wrong: with sample A's Meridian and PyMC-Marketing models, a test on social has an assurance of 58% and a false positive rate of 1.8%, in revenue or in orders. With models of revenue and data in orders they read 100% and 0%, and 5% and 5% the other way round. So a design leaves its reliability check out and says why. The ranking rests on that check, so it stops. The choice of regions and their balance come from that data alone, so they hold.
- **That data is compared by its column first.** A model's figures are in the unit of the column it was fitted on, whatever its label. Only Meridian can turn a count into revenue, and its export doesn't say when it did. That gets the warning when the column's name says a count. With a name such as `sales`, nothing shows it.
- **A model that isn't in the average isn't compared:** one left out for its health, its missing draws or its missing adstock. The ranking compares all the models it counts, because its 2x2 tests use every one.
- **An effect given by hand (`effect_prior`) needs no model in its unit,** so its rates stay. Only a 2x2 test's cost still comes from the models, and how well a test tells the models apart is left out when they count different things.
- **The client report** plans its next test with the same code. It stops for a count ([issue 153](https://github.com/dataloton/rapid-mmm/issues/153)) and for two currencies ([issue 144](https://github.com/dataloton/rapid-mmm/issues/144)) before it gets there, so the planner's own stop doesn't come up in it.
- **Models in different currencies stop both tools too** ([issue 186](https://github.com/dataloton/rapid-mmm/issues/186)). The rule is the report's (`currencies.of_run`), so the planner and the report agree on what counts as different: two recorded currencies do, `$` beside a code may, and a model that names none doesn't. Models of orders stop as well. A test that changes each model's spend by a share gives orders whatever the currency, but a creative swap works them out from each unit of spend, and one rule is easier to trust than two.
- **Regional data in another currency stops both tools as well** ([issue 196](https://github.com/dataloton/rapid-mmm/issues/196)), by the same rule. `workspace.json` can name its currency under `geo_data`. A test's cost and its noise come from that data and its expected effect from the models, so the net figure would be in neither. Without that setting, which no command writes, nothing changes. An effect given by hand isn't compared, since nothing says which currency it's in. A 2x2 test whose effect is given by hand still stops, because its cost comes from the models.
- **Where:** `design.one_outcome`, `currencies.PLACES`, `currencies.beside_regional_data`, `design.regional_outcome`, `outcomes.between`, `outcomes.beside_data`, `outcomes.one_label`, `outcomes.counts_what`, `geo_data.GeoPanel.outcome_column`; `tests/test_planner_counts.py`, `tests/test_outcomes.py`; [the learning](learnings/tooling.md#an-average-needs-one-unit).

### Planned for 0.12.3 (2026-12-24, changed 2026-12-25)
Cut on 2026-12-25 to three pull requests, in the order below, to ship by 2027-01-01. The last two stop false claims to clients, which wait only for a release that ships within 7 days ([How releases work](#how-releases-work)), and the release couldn't do that with the wizard in it. The wizard and the two slide bugs moved to [0.12.4](#planned-for-0124-2026-12-25). If 0.12.3 can't ship by then, the two fixes go out alone as a `.postN` of 0.12.2.

*2026-12-26: all three are merged (pull requests 112, 117 and 118), and nothing planned for 0.12.3 is left but the release itself.*

Already merged for it: the split of `init`, `check` and `doctor` into functions that return data, memory and disk in `doctor`, and `init` no longer offering a competitor's spend as media.

- **Focus: the data check on national files** (added 2026-12-25, from trying `init` on a national retail file). The check refuses a file with no region column, and `init` still names it as the next step. The check must work on national files, and `init`'s "Next" line must never suggest a command that will refuse the file. In the same pull request, `init` names every column it left out, with a one-line hint for each ("price_a: looks like a price, usually a control"): on that file it dropped 14 of 25 columns without a word. Chosen while building it: a single series is judged on the adjusted R² in the mediator rule, since the plain one fires by chance there (the 0.3 threshold and every result by region are unchanged), and with fewer than two weeks for each input it says it couldn't tell (I set the two before simulating short files); and the check still doesn't look for anomalous weeks in national data, since that needs a new rule, with its threshold fixed first. See [the learning](learnings/diagnosis.md#one-national-series-is-short-for-a-rule-tuned-on-regions).
- **A region coded `NA` is a region, in its own pull request just before the last one** ([issue 109](https://github.com/dataloton/rapid-mmm/issues/109), added 2026-12-25). Pandas reads the code as an empty cell, so a PyMC-Marketing fit can leave the region out without a word, and the dashboard would show the result. Chosen while building it: every reader keeps the region as the file spells it, and refuses an empty one with its row; a fit whose regions aren't the file's stops before sampling; and an export made before 0.12.3 whose data has such a region loads as failed, with the reason and a refit as the cure, since its numbers can't be repaired. A config that names a region the file doesn't have stops the fit in every engine, with the file's own spelling as a hint, even in a field that engine doesn't use (a name nobody checks is a setting that never applied). Rejected: a warning on those exports (a wrong total isn't a caution) and renaming the region on the way in (the reader would see a name that isn't in their file). Where: `rapid_mmm.regions`; tests `tests/test_na_region.py`; [the learning](learnings/engines.md#a-region-coded-na-was-read-as-an-empty-cell).
- **Last pull request of the release: no region wording for a model with one series** ([issue 111](https://github.com/dataloton/rapid-mmm/issues/111)). Grading says "spend varies 9–12% within a region" and "its spend barely varies within regions" whatever the data. Both reach the client report (HTML, PDF and PowerPoint, through `report/answers.py`) and the dashboard, in English and French. On national data that is a false claim: there are no regions. A file with one region could already get it in 0.12.2; the check on national files opens it to files with no region column, so the two ship in the same release. Chosen while building it: a business built both ways showed 22 to 61 texts naming regions in each output, not the five sentences the issue lists, so the rule covers every text about the data or the models. A model with one region is reported as a national one. The sentence is "from week to week while on air", not the issue's "from week to week": the figure covers the weeks on air only, so a channel that goes on and off air would have read as steady from week to week. The report decides from the weekly data, so a grades file written before 0.12.3 reads right too; the dashboard reads the grades, so it needs new ones. A run with no weekly data, no export with one region and no grades from 0.12.3 doesn't say how many regions there are, and keeps the wording for several. The new wording has its own catalogue entries, which leaves the English and French for two or more regions as they were. Kept: advice about a test names regions, since a test needs them, and "the run has no weekly data by region" is true. Rejected: calling one region by its name in place of "all regions" (there is nothing to tell it apart from). Where: `Inputs.one_series` in `report/data.py`, `grading.data_flags`; tests `tests/test_one_series_wording.py`; [the learning](learnings/report.md#one-series-has-no-regions-to-speak-of).

### Planned for 0.12.4 (2026-12-25)
- **Focus: the setup wizard's first slice** ([design note](design/setup_wizard.md), approved 2026-12-24): its server and five screens, in English and French. Two pieces come before it, each in its own pull request: Chart.js in the package with its licence notice, and the report's "prepared by" line.
- **One release, with no date set** (2026-12-27, changed 2026-12-28). The pull requests, in order: files with weeks missing ([issue 120](https://github.com/dataloton/rapid-mmm/issues/120)), missing fit figures ([issue 121](https://github.com/dataloton/rapid-mmm/issues/121)), one health verdict ([issue 126](https://github.com/dataloton/rapid-mmm/issues/126)), the report saying when a model fails to beat the no-media forecast ([issue 128](https://github.com/dataloton/rapid-mmm/issues/128)), the `[arima]` extra in `[standard]`, one reader for the file with the data check before every fit, wider checks on what is inside the file, Chart.js, "prepared by", [issue 84](https://github.com/dataloton/rapid-mmm/issues/84), [issue 85](https://github.com/dataloton/rapid-mmm/issues/85), [issue 123](https://github.com/dataloton/rapid-mmm/issues/123), then the wizard: [the changes the commands need](design/setup_wizard.md#what-the-commands-need-before-the-screens), its server, then its screens *(the split added 2026-12-29)*. Issues 120 and 121 don't get a patch of their own: [why](#how-releases-work).
- **Why the data check grew** (2026-12-28). The audit behind issue 126 showed the models are sound. The major risks are all in reading the client's file, so the data diagnosis has to be stronger. That is the next two pull requests and part of the wizard's.
- **One reader, and the check before every fit** (replaces "every engine refuses what the data check refuses"):
  - The data check and the five readers (the four engines and the ARIMA benchmark) read the file through one shared reader, so they can't disagree about it.
  - The data check runs before every fit, in every engine, and the fit stops if the check blocks.
  - `--skip-check "<reason>"` goes ahead anyway. The reason is recorded in the export and shown on the report's model health slide and on the dashboard.
  - Every reader refuses, with the row: negative spend or outcome, a week off the weekly grid, text or an empty cell where a number belongs, and dates written day/month/year. Empty rows at the end are skipped, and a date with a midnight time is read. With no holdout in the config, the ARIMA benchmark uses its own default and says which weeks. `init` keeps writing no holdout in 0.12.4 *(changes for new configs in [0.13](#013))*.
  - A set of damaged files is a permanent test, on business F and on a national file summed from it. Hypothesis, for tests only, generates more: every reader and the data check either refuse with a clear message or read the clean totals.
- **Wider checks on what's inside the file** (replaces the check for one week of spend). Per channel: a week far outside its own history, long runs of zero spend, and a channel that starts or stops abruptly. On national data: weeks where the outcome is far from its usual level. For the whole file: units that don't add up, such as an outcome far smaller than the spend. Each rule is written down before I look at its results, and none may block a clean sample.
- **In the wizard's upload screen:** read files that aren't UTF-8 (charset-normalizer finds the encoding, Windows-1252 included) or that use semicolons, strip spaces from column names, and match the names whatever their case, with a message when something can't be fixed. Added 2026-12-29: tabs are read too, the page asks about decimal commas, and day/month/year dates are refused ([decision](#the-wizard-opens-by-itself-the-first-time-and-asks-before-it-converts-a-file-2026-12-29)).
- **Bugs:** the "So what" heading with nothing under it on slide 10 ([issue 84](https://github.com/dataloton/rapid-mmm/issues/84)), and the region cards that overlap from about 12 regions up ([issue 85](https://github.com/dataloton/rapid-mmm/issues/85)). Both are layout faults: nothing on either slide is false. Added 2026-12-27: the report stops with a math error when a channel's middle return is zero ([issue 123](https://github.com/dataloton/rapid-mmm/issues/123)).
- **A channel with no return, in the report** ([issue 123](https://github.com/dataloton/rapid-mmm/issues/123), 2026-12-30). Slide 10's scale is logarithmic, so it has no place for zero or less. Such a channel sits on the bottom edge, and the text beside the chart says why. Rejected: a small stand-in return (the slide would print a figure no model gave) and leaving the channel out (its spend is real). When no channel's return is above zero the report stops, because "TV drove the most revenue" would be false. Where: `business.investment_map`, `business.build`; tests `tests/test_zero_return.py`; [the learning](learnings/report.md#a-return-of-zero-or-less).
- **The dashboard shows a model that finds no gain from any channel** (2026-12-31), and the report's stop points to it. The figures are the model's answer and can be read without a ranking, so the page stays and only the sentences that rank change. Beside models that do find a gain, the one that doesn't is named. Rejected: stopping the dashboard too, which would leave no way to look at such a model. Where: `dashboard.takeaways`; tests `tests/test_dashboard_zero_return.py`; [the learning](learnings/dashboard.md#a-best-of-needs-something-above-zero).
- **The "prepared by" line reads `profile.json` in the user folder** (2026-12-30), the file the wizard will write. It is read for each report, so a deleted profile is gone from the next one. Only the name and email are read. With no name there is no line and no message; a file that can't be read gives a note to the person building the report, since they expected a line. Rejected: a key in the run file, which is often shared or committed, and a command option, which has to be typed each time. The files' own properties still say Rapid MMM. Where: `report.data.prepared_by`; tests `tests/test_prepared_by.py`.
- **Before the wizard's screens: `rapid-mmm check` names a region the config gets wrong** ([issue 116](https://github.com/dataloton/rapid-mmm/issues/116)), with the hint the fits give. Until then the mistake showed up at the fit, which stops before sampling. Built on 2026-12-29 with the other changes to the commands.
- **Before the wizard's screens, what the commands under them got wrong** (added 2026-12-29), each in its own pull request:
  - the currency, gaps in the weeks and engines not fitted yet ([issue 144](https://github.com/dataloton/rapid-mmm/issues/144), [issue 146](https://github.com/dataloton/rapid-mmm/issues/146), [issue 147](https://github.com/dataloton/rapid-mmm/issues/147));
  - [a count taken for money](#a-count-isnt-money-and-its-columns-name-says-so-2026-12-29) ([issue 152](https://github.com/dataloton/rapid-mmm/issues/152), [issue 153](https://github.com/dataloton/rapid-mmm/issues/153));
  - [a sentence wherever Robyn or the no-media forecast is compared with a model that left out weeks they kept](#where-only-one-side-left-weeks-out-the-comparison-says-so-2026-12-30) ([issue 145](https://github.com/dataloton/rapid-mmm/issues/145)), in the tools and on the dashboard, then in the client report. Leaving the weeks out of those fits too waits for [0.13](#013).
- **Found while building those, also for 0.12.4** (added 2026-12-30):
  - Meridian is never compared with the no-media forecast when `init` added a population column ([issue 168](https://github.com/dataloton/rapid-mmm/issues/168)).
  - PyMC-Marketing fits on national data skip the check on starting assumptions ([issue 171](https://github.com/dataloton/rapid-mmm/issues/171)).
  - hb's check on starting assumptions counts spend that's split by creative as zero ([issue 194](https://github.com/dataloton/rapid-mmm/issues/194)). It will draw each creative's weight from the model's own priors, as the fit does.
  - `rapid-mmm health MODEL` leaves the no-media forecast out ([issue 174](https://github.com/dataloton/rapid-mmm/issues/174)). It is fixed together with the sentence on left-out weeks.
  - hb and PyMC-Marketing fitted with the configs `init` writes get D on every channel ([issue 175](https://github.com/dataloton/rapid-mmm/issues/175)).
  - The client report promises "a path to yes" that no figure shows ([issue 202](https://github.com/dataloton/rapid-mmm/issues/202)).
  - The test planner takes the spend off a count ([issue 176](https://github.com/dataloton/rapid-mmm/issues/176)). Ranking tests without the value of an order waits for 0.13.
  - The test ranking gives a channel's return a minus when the test switches the channel off ([issue 188](https://github.com/dataloton/rapid-mmm/issues/188)).
  - The test planner calls a gain a negative loss ([issue 197](https://github.com/dataloton/rapid-mmm/issues/197)).
  - The test planner averages models of different outcomes ([issue 185](https://github.com/dataloton/rapid-mmm/issues/185)) and in different currencies ([issue 186](https://github.com/dataloton/rapid-mmm/issues/186)). It also sets models beside regional data in another currency ([issue 196](https://github.com/dataloton/rapid-mmm/issues/196)).
  - A scheduled refresh doesn't make the no-media forecast again, and doesn't say so ([issue 177](https://github.com/dataloton/rapid-mmm/issues/177)). In 0.12.4 its summary says so. Making the forecast again waits for 0.13.

Moved out of 0.12.3 on 2026-12-25, to a later release than 0.12.4:

- **Accept revenue tests for Meridian models with a `revenue_per_kpi` column** ([issue 104](https://github.com/dataloton/rapid-mmm/issues/104)). Compare the test with revenue, as the grades do (`grading.model_explains`), on both routes; keep refusing orders tests. Check it with a real Meridian fit before release.
- **When a second engine is there but failed its health checks, say "refit it", not "fit a second engine".** Today it reads as if there were none.

To settle with the revenue tests: a re-export of a fit already calibrated on an orders test carries that calibration forward with no warning, and `grading.model_explains` reads revenue even when `kpi_type` is revenue and Meridian ignores the column.

## Planned (2026-12-25)

What I intend to build and in which release. None of it is built unless its entry says so, and a slot can move. The papers say where an approach comes from; each was checked against its publisher's, Crossref's or arXiv's own record when it was added here. The themes from 0.19 on, and daily results adjusted by tests, are my own ideas; the papers beside them are about the method.

### 0.13

Moved here on 2026-12-27 from the 0.12.1 plan, which is removed. Beside [every engine, on any computer](design/engines_everywhere.md).

- **First: new configs hold out the last weeks by default** (added 2026-12-28, first since 2026-12-29), from `init` and from the wizard, for all four engines and the ARIMA benchmark. The settings screen shows the weeks and lets the user change them or turn them off. Configs that already exist aren't touched, and a config with no holdout still fits every week.
  - *Why it comes first.* A new config holds out nothing, so its predictive check can't run, and that alone keeps every channel at Unclear or below, even when two engines agree. In 0.12.4 the wizard [says so](#the-wizard-opens-by-itself-the-first-time-and-asks-before-it-converts-a-file-2026-12-29).
  - *This reverses a decision of 2026-12-27.* For the ARIMA benchmark's fallback I chose not to change what `init` writes, because it would change new Robyn fits. But without a holdout nothing can compare a model with a forecast that uses no media, and businesses C, D and E showed how easily that goes unnoticed. New Robyn fits will change, and the release notes must say so. The fallback stays for configs with no holdout.
  - *Proposed length: 13 weeks, or 8 when the file has fewer than 117.* Thirteen weeks are a full quarter, so one promotion or holiday weighs less in the average error than it would over 8. They cost 8% of three years of data. 117 is 104 + 13: with fewer weeks, 13 held out would leave less than the two full years of training that the benchmark needs for its yearly term. A shorter file can't spare as much, and 8 weeks are about the fewest I would judge a forecast on. This is my judgement, not a tested limit.
  - *To check first:* the effect on fit time (PyMC-Marketing fits twice when weeks are held out), whether files of about a year or less should get a holdout at all, and tests that fall in the held-out weeks, which can't calibrate a fit.
- **`rapid-mmm studio`:** a no-code front end shipped inside the package, rebuilt from my earlier prototype (its agent rail and its bridge to the MCP server). Read-only first, with four pages: Overview, Grade, Budget and Report. It is built on the published response formats, and accepts requests only from its own page, with a session token.
- **Rolling holdouts** ([design](design/rolling_holdouts.md)): refit with the end of the training weeks moved forward several times, instead of one final block. Beside each held-out period's score, show how much spend changed in it, labelled Easy, Fair or Hard, so a fit isn't judged only on weeks where little moved. From Tashman (2000), "Out-of-sample tests of forecasting accuracy: an analysis and review", International Journal of Forecasting 16(4), 437–450, [doi:10.1016/S0169-2070(00)00065-0](https://doi.org/10.1016/S0169-2070%2800%2900065-0).
- **Recovery on the user's own data** ([design](design/recovery_on_own_data.md)): simulate revenue from their own spend with known effects, fit it, and report whether the model gets those effects back. From Talts et al. (2018), "Validating Bayesian Inference Algorithms with Simulation-Based Calibration", [arXiv:1804.06788](https://arxiv.org/abs/1804.06788), and Gelman et al. (2020), "Bayesian Workflow", [arXiv:2011.01808](https://arxiv.org/abs/2011.01808).
- **"What changed since the last fit"** ([design for the data part](design/data_changes_since_last_fit.md)): for a refit, which returns, grades and recommendations moved, and whether the data, the config or the seed changed.
- **A geo test on business F,** so one channel can reach grade A. Moved from 0.12.2 on 2026-12-25; no channel on business F is graded A yet.
- **A native speaker's review of the French.** The French report and the dashboard's language switch shipped in 0.12.2, before the review.
  - *A reviewed sentence that changes must go back to draft, and a test must fail if it doesn't* (added 2026-12-29). Both have been there since 0.12.2, so there is nothing to build. `scripts/translations.py review` stores a hash of the French the reviewer read. `test_every_translation_has_a_state_and_follows_todays_english` fails when the sentence no longer matches it, and `stamp` makes it a draft again.
  - *Before the review starts:* record it with that script, never by editing `status` by hand. A sentence that is still a draft has no such hash, so a slip in one isn't caught.
- **The export says which data it was fitted on and what the check found** (added 2026-12-28). It stores the file's fingerprint with the check's verdict and date, the report states "fitted on data checked on <date>: <verdict>", and grading again notices when the file has changed. It stores the check's warnings beside the verdict, so the report can show those too: in 0.12.4 a warning such as a week of spend far above its history is printed when the model is fitted, and the report never mentions it.
- **Pydantic models for each engine's config and for the run file,** one at a time (added 2026-12-28): one clear error for each wrong field, with the region-name checks of [issue 109](https://github.com/dataloton/rapid-mmm/issues/109) and [issue 116](https://github.com/dataloton/rapid-mmm/issues/116) inside them, and a JSON schema that the wizard's settings screen is built from.
- **The wizard runs the no-media forecast by default** (added 2026-12-28), so that every report made through it says whether the models beat a forecast that uses no media.
  - *It is light enough.* Beside `[standard]`, the `[arima]` extra adds four packages (statsmodels, formulaic, interface-meta and wrapt), 43 MB installed, in 14 seconds with nothing cached. It resolves with `[standard]` on Python 3.12 to 3.15 on Windows. The forecast itself takes about 55 seconds on business F.
  - *The models must leave weeks out.* An engine fits every week unless its config has a `holdout`, and then there is nothing to compare. The default holdout above takes care of that for new configs.
  - *`[arima]` is in `[standard]` from 0.12.4* ([decision](#the-no-media-forecast-is-in-the-default-install-2026-12-28)), so the forecast needs no further install.
- **A one-line installer** (added 2026-12-29): one line to paste into a terminal, which installs Rapid MMM and then opens the wizard.
- **The wizard asks the readiness questions itself** (added 2026-12-29), so that a clean file can be ready, with no caution left over.
- **The wizard asks how to read dates written day/month/year** (added 2026-12-29), as 0.12.4 does for decimal commas, and converts only its own copy.
- **One source for what each grade allows** ([issue 143](https://github.com/dataloton/rapid-mmm/issues/143), added 2026-12-29). Every page, the dashboard and `grade_models` take a grade's advice from one place, in English and French, and a test with one channel of each grade fails when two pages disagree.
  - *A C allows up to 5% a quarter,* as decided on 2026-12-21. The executive summary and the budget map say "don't move budget" for a C today, and will follow it.
  - *For a D, every page gives the channel's own next step first.* Today the channel's page says to fix the model or the data, and the summary and the scenarios say to test.
  - *Open question:* should the scenarios' headline say it too, for example "+4.03M a year once complete"?
- **mutmut, for tests only** (added 2026-12-28), so that mutation checks run the same way on every pull request.
- **What I found and left while building 0.12.4's commands** (added 2026-12-29):
  - A Robyn fit renames the columns Robyn can't use, where 0.12.4 stops and names them ([issue 155](https://github.com/dataloton/rapid-mmm/issues/155)).
  - `rapid-mmm check` takes about ten minutes with 21 channels ([issue 156](https://github.com/dataloton/rapid-mmm/issues/156)), and can name a currency that the models won't have ([issue 157](https://github.com/dataloton/rapid-mmm/issues/157)). By region, a week with a wrong date gives two findings ([issue 159](https://github.com/dataloton/rapid-mmm/issues/159)).
  - A model with no currency is compared as if it had another one ([issue 158](https://github.com/dataloton/rapid-mmm/issues/158)).
  - Models of orders and of sign-ups are compared as if they counted the same thing ([issue 178](https://github.com/dataloton/rapid-mmm/issues/178)). From 0.12.4 an export records its outcome's column, so the two can be told apart.
  - A few sentences can round a count's return to 0.00 ([issue 179](https://github.com/dataloton/rapid-mmm/issues/179)), and the check on starting assumptions says revenue for a model of orders ([issue 180](https://github.com/dataloton/rapid-mmm/issues/180)).
  - The published schemas refuse Robyn's answers, and most answers when one model is loaded ([issue 160](https://github.com/dataloton/rapid-mmm/issues/160)).
  - A registered test of orders stops the Meridian fit of a model of orders, since Meridian takes no test for a count ([issue 170](https://github.com/dataloton/rapid-mmm/issues/170)). The fit should leave the test out and say so.
  - Robyn and the no-media forecast fit the weeks that `exclude_geo_weeks` names ([issue 145](https://github.com/dataloton/rapid-mmm/issues/145)). To settle first: what Robyn does with a week that one region leaves out, since it fits one national series. See also [Robyn per region](#0132-robyn-per-region).
- **Open questions from the check on starting assumptions** (added 2026-12-30, [issue 171](https://github.com/dataloton/rapid-mmm/issues/171)):
  - Should the Meridian and PyMC-Marketing configs that `init` writes for national data have a season by default? Today they have none: PyMC-Marketing adds one only when `yearly_seasonality` is set, and Meridian's baseline is flat on national data. hb fits one by default. *2027-01-01:* not in 0.12.4. In my trials a yearly season helped where the season is strong, and made one of seven businesses worse. So in 0.13 `init` adds it only when the data show a season. How it tells is still to be settled.
  - Do the check's limits, 1% and 30%, suit a business with one or two channels, or one with four that spends more than about 7.5% or less than about 2% of its revenue on media? With assumptions on the return, media's range moves with its share of spend. Business C spends 11%. With the settings that the changelog names, its range ends at 42% to 48%, so its hb and PyMC-Marketing channels get D. A narrower assumption on the return would pass (`roi_prior_sigma` 0.5 gives 7% to 25%), but a prior isn't to be adjusted to pass the check.
  - What should hb and PyMC-Marketing start from for a count? `effect_prior: "roi"` means about 1.2 of the outcome per 1 spent, which is far too many orders: on business F's revenue turned into one order per $60, it puts media at 273% to 1,537% of them. hb's default gives 24% to 101%. Both fail, so every channel of such a model gets D. An assumption on media's share of the outcome would suit any unit. Meridian switches to one by itself for a count without a value per unit.

### 0.13.1, with the Colab handoff

- **Conversion paths from the user's own GA4 export.** Build the paths from the GA4 tables in the user's BigQuery project, then run the Shapley and Markov code Rapid MMM already has (`rapid_mmm.mta`). The user sets how sessions map to channels, the lookback window and which event counts as a conversion, and sees what the query will cost before it runs. The result is a cross-check beside the models. It never enters a grade.

### Geo testing: 0.13.1, or a release of its own

- **Grouping regions when single regions don't balance.** Today a design splits single regions into two even groups. When no such split is balanced, regions could first be combined into larger units that match each other better, and the test run on those. From Chen, Doudchenko, Jiang, Stein and Ying (2023), "Supergeo Design: Generalized Matching for Geographic Experiments", [arXiv:2301.12044](https://arxiv.org/abs/2301.12044). It is meant for cases like business E's "no test we can recommend yet". To check first: whether it helps with only four regions, which leave few ways to combine them.

### 0.13.2, Robyn per region

Moved here when the setup wizard took 0.12.4.

- **First, Robyn's near-equal returns on business F** (added 2026-12-28). Its model gives every channel 1.00 to 1.06, and the true returns are 1.6 to 3.4. A second fit on 2026-12-28 gave the same figures. [The results](datasets/business_f.md#robyns-results-2026-12-23) already say why the returns are alike: the model's effect shares almost equal the spend shares (DECOMP.RSSD 0.007). That doesn't explain why they are all so low. Robyn credits media with 6.7% of revenue, and the other three models with 16% to 19%. Three steps, all before Robyn per region, which would carry the same fault into every region:
  - *Save and show every Pareto candidate.* Keep the ROIs, NRMSE and DECOMP.RSSD of each one, so that an analyst can compare them and choose with `select_model`. On business F the export keeps the 13 models of the selected cluster out of 108, and the NRMSE of the selected model only.
  - *Say what a DECOMP.RSSD near zero means.* The check passes it without comment. Its message should say that Robyn favours such models, so near-equal ROIs may come from how it selects them.
  - *Find which setting causes it.* The experiment is written down before it runs, uses only options that Robyn documents, and covers more than business F. A setting is never chosen because it lands near the truth.
- **Is "no test" the right advice when Robyn joins?** (added 2026-12-28, to check). Adding Robyn to business F's other three models removes the report's test recommendation, just when the models disagree most. TV goes from grade B to D, and its 20-week pause from an 82% chance of a clear answer to 66%, against a target of 80%. The chance is worked out over what every model expects, each with equal weight, so one model that expects a much smaller effect pulls it down. It is the chance that the test finds an effect, which isn't the chance that it shows which model is closer. The design tool gives the second one too (`reliability.separation`), and the report doesn't read it. For that pause it is 45% to 50% between Robyn and each of the others, and about 20% among the others. So the test would often leave the question open, though the page on TV's grade says that a geo test "would settle which model is closer".
- **Focus: Robyn per region,** nested in the national model, so that the regions add up to the national figures. Today Robyn fits one national series, with the regions summed.
- **Bugs, all in the report:** a figure that rounds up to the next unit is written in full, "999500" for "1.00M" ([issue 87](https://github.com/dataloton/rapid-mmm/issues/87)); and slide 10's labels and bubbles overlap ([issue 86](https://github.com/dataloton/rapid-mmm/issues/86)).

### 0.15, evidence

- **How far a test's readout depends on parallel trends.** A readout assumes the test and control regions would have moved together without the test. Report how the result changes as that assumption is relaxed by set amounts, instead of assuming it holds exactly: Rambachan and Roth (2023), "A More Credible Approach to Parallel Trends", Review of Economic Studies 90(5), 2555–2591, [doi:10.1093/restud/rdad018](https://doi.org/10.1093/restud/rdad018). Beside it, a caution that passing a balance check on the weeks before a test proves little, because such checks have low power: Roth (2022), "Pretest with Caution: Event-Study Estimates after Testing for Parallel Trends", American Economic Review: Insights 4(3), 305–322, [doi:10.1257/aeri.20210236](https://doi.org/10.1257/aeri.20210236).
- **A stronger forecast without media to beat.** Beside the ARIMA benchmark, add tougher ones, including a forecasting model trained in advance on many other series, which needs no fitting on the user's data: Ansari et al. (2025), "Chronos-2: From Univariate to Universal Forecasting", [arXiv:2510.15821](https://arxiv.org/abs/2510.15821).

### 0.17, brand to demand

- **Share of Search as a weekly brand-health input:** a brand's share of the searches for all brands in its category. From Les Binet's "Share of Search as a predictive metric", a talk at the IPA's EffWorks Global in October 2020 ([IPA](https://ipa.co.uk/knowledge/effectiveness-research-analysis/share-of-search/)). It is a talk, not a paper, and it shows that the measure moves with and ahead of market share, not that one causes the other.
- **Long-term effects,** following Hanssens's work on how long marketing's effects last: Dekimpe and Hanssens (1995), "The Persistence of Marketing Effects on Sales", Marketing Science 14(1), 1–21, [doi:10.1287/mksc.14.1.1](https://doi.org/10.1287/mksc.14.1.1), and Hanssens, ed. (2018), "Long-Term Impact of Marketing: A Compendium", World Scientific, [doi:10.1142/10704](https://doi.org/10.1142/10704).

### 0.19, tests from start to finish

- **What a client asks that Rapid MMM can't answer yet:** "Is my test running as planned, and when can I look at the result?"
- **One flow from plan to readout:** the plan, a launch checklist, checks while the test runs, and the readout. Today Rapid MMM designs a test and reads its result, with nothing in between once spend changes. The checks during the test are that spend is delivered as planned, and that nobody reads the result early. Stopping at the first good-looking result makes a false positive more likely: Johari, Koomen, Pekelis and Walsh (2022), "Always Valid Inference: Continuous Monitoring of A/B Tests", Operations Research 70(3), 1806–1821, [doi:10.1287/opre.2021.2135](https://doi.org/10.1287/opre.2021.2135). It builds on [grouping regions](#geo-testing-0131-or-a-release-of-its-own) (supergeos) and [platform lift studies](#any-release).

### 0.20, several outcomes at once

- **What a client asks that Rapid MMM can't answer yet:** "How much of my marketplace and store sales does my online advertising bring in?"
- **Online, marketplace and retail sales modelled together,** so that a channel's halo (the sales it brings in elsewhere) shows up, and the parts add up to the total. Today a model explains one outcome. On advertising in one channel moving sales in another: Dinner, van Heerde and Neslin (2014), "Driving Online and Offline Sales: The Cross-Channel Effects of Traditional, Online Display, and Paid Search Advertising", Journal of Marketing Research 51(5), 527–545, [doi:10.1509/jmr.11.0466](https://doi.org/10.1509/jmr.11.0466).

### 0.21, alerts after each refresh

- **What a client asks that Rapid MMM can't answer yet:** "Tell me when something has changed and I need to act."
- **After each refresh, what changed and what to do:** a return or a grade that moved past a set amount, or a check that now fails. The alert comes through the MCP server and, if the user chooses, by email. Today the run history shows which estimates moved, but only when someone asks.

### Any release

- **Platform lift studies as a test type in the experiment registry** (small). They count for less than a geo test: the platform that sells the ads usually runs and reads them, and they see only the sales that platform can match to a person. How much less is a rule to fix before any is graded. On how such studies find a fair comparison group: Johnson, Lewis and Nubbemeyer (2017), "Ghost Ads: Improving the Economics of Measuring Online Ad Effectiveness", Journal of Marketing Research 54(6), 867–884, [doi:10.1509/jmr.15.0297](https://doi.org/10.1509/jmr.15.0297) ([SSRN 2620078](https://doi.org/10.2139/ssrn.2620078)).
- **Regions that open partway through.** Leave each region's weeks before its launch out of the fit, for every engine that can do it, and keep them in the file. For now such a file is [refused](#weekly-data-with-rows-missing-is-refused-by-every-engine-2026-12-27), so the user drops the region or starts every region at the launch. hb, PyMC-Marketing and Meridian can already leave chosen region-weeks out (`exclude_geo_weeks`), but only when the file has rows for them. Robyn fits one national series, so it has no region to leave out. To settle first: that the weeks left out count in no total, scale, holdout or carryover, and that the data check accepts them.
- **A client report for counts,** such as orders or sign-ups ([issue 154](https://github.com/dataloton/rapid-mmm/issues/154), added 2026-12-29): the cost per order, with no breakeven and no profit. Until then [no report is built for one](#a-count-isnt-money-and-its-columns-name-says-so-2026-12-29).

Also from the 0.12.1 plan, with no release set:

- **Vendor and tactic depth:** returns below the channel, by vendor and by tactic.
- **GeoX, the driver export and the `advise` tool:** described in the [v0.11 plan's roadmap](fitting_plans/v0.11_plan.md#after-v011-roadmap).
- **Self-improving, layer 1:** named in the plan without a description. To write down before it gets a release.
- **Backtests for businesses C, D and E** ([design](design/backtesting.md)): not run.
- **A prior check for Meridian and Robyn fits:** only hb and PyMC-Marketing write `prior_check.json`.
- **`rapid-mmm connect antigravity`:** built, not yet tried in the app.
- **The official Python MCP client against `rapid-mmm-server.exe` on Windows:** the tests start the server through Python, not through the installed program.
- **`scripts/grade_businesses.py` on business C:** regenerating its grades would rewrite its export paths. Write them the way `grade_models` does.
- **What is left of the December 2026 audit of the exporters and the report.** Compared with the code on 2026-12-27; each one gets an issue once a run shows it.
  - *Shown by a run:* a Robyn fit adds up too few regions when region-weeks are missing, and accepts weeks missing everywhere ([issue 120](https://github.com/dataloton/rapid-mmm/issues/120), fixed for 0.12.4); a health check with no fit figures, or incomplete ones, isn't marked as not assessed ([issue 121](https://github.com/dataloton/rapid-mmm/issues/121), fixed for 0.12.4).
  - *Read in the code, not run:*
    - hb: a holdout whose dates are outside the data holds nothing out; a re-export keeps the old data fingerprint; the curve-shape check passes when the export has no half-saturation draws.
    - PyMC-Marketing: nobody checks whether the fit that scores the holdout converged; a fit calibrated only on return-on-spend tests lists no calibrated channels; such tests in a model the user saved aren't read.
    - Robyn: goodness of fit passes without a holdout, whatever the R²; a one-week test half reads as no holdout (fixed for 0.12.4 with issue 121); the carryover comes from the last model file by name, not the selected model.
    - Meridian: a re-export with no earlier fingerprint takes the config's file as the fitted data.
    - Report: no warning about spend beyond what was seen when no model records its range; media columns missing from the run file are left out without a word.
  - *Not compared yet:* whether lift, synergy and return-on-spend tests inside the holdout are flagged, whether a converted-prior Meridian fit keeps its calibration in a new folder, whether the other engines' re-exports check that the data are the same, and the audit's points on the server, test design and data checks.

### After 1.0

- **Channel returns that change over time,** for clients with long histories.
- **Daily results adjusted by tests.** What a client asks that Rapid MMM can't answer yet: "What did yesterday's spend really bring in?" Multi-touch attribution or the platforms' own reported results, scaled by what the tests found, with a grade that shows how much of each figure rests on tests. Why the raw figures need it: Gordon, Moakler and Zettelmeyer (2023), "Close Enough? A Large-Scale Exploration of Non-Experimental Approaches to Advertising Measurement", Marketing Science 42(4), 768–793, [doi:10.1287/mksc.2022.1413](https://doi.org/10.1287/mksc.2022.1413), compares estimates made without an experiment with the results of experiments.

### Pilot tooling (no release set)

- **A synthetic copy of a client's data,** with similar patterns and no real records, for sharing a demo or reproducing a bug without sharing client data. To settle first: how to show that the copy gives none of the real figures away.

## Open (no decision yet)

- **Robyn's search ranges, one rule for every business (2026-12-23):** on business F the selected model has four of 12 values near an end of their range (two or three would be expected by chance), and online video's true carryover, 0.35, is above its limit of 0.3. To decide: how ranges are chosen, as a rule fixed before any fit and applied to every business, never per dataset after seeing results.
- **Selecting Robyn's model without its test weeks (2026-12-23), a pull request of its own:** Robyn 3.12.1's `error_score` uses the test weeks ([why](learnings/holdout-leakage.md#robyns-error_score-uses-the-test-weeks)). Proposed: score the Pareto models on training and validation error only, so the test weeks are scored but never used to pick. It changes which model is exported, so existing Robyn exports would need refitting or a note. `test_the_final_model_is_picked_on_the_test_weeks` (`tests/test_robyn_export.py`) holds today's behaviour and fails when this lands. The holdout stays "not clean" after it (Prophet, the penalty range), so `test_no_holdout_leakage` stays an expected failure.
- **A fault in the report's money, planned for [0.13.2](#0132-robyn-per-region):** issue 87, not fixed: a figure that rounds up to the next unit is written in full: 999,500 reads "999500", where "1.00M" was meant. It is the same in French; the fix is in `report.fmt._compact`.
- **Two older faults on the report's slides (found 2026-12-23), not fixed:**
  - Region cards (A1) overlap from about 12 regions up (businesses F and D).
  - Business F's slide 10 has a "So what" heading with nothing under it.
- **For a later release (issue 96), the design tool's own warning when no model has draws (found 2026-12-24):** `design_experiment` says the assurance "is too high". That is wrong when the chance is low: without a range it reads too high for a likely result and too low for an unlikely one. The report already words it right. The fix is one text in `design.py`, but `heavyup_sizing.json` hashes that file, so business D's sizing record is rerun and gets a dated note with it.
- **When the other nine languages ship, 0.12.2 or 0.13 (2026-12-23):** not decided. That work, and any font download, waits for it.

- **One reading of `csv_path` for all four engines (2026-12-23):** from the config's folder, as hb does, with the working folder as a fallback so committed configs still fit; then `init` can write relative paths. Starts after `v0.12.2-reexport-inputs` is merged (same exporters). See "Business C's bundled configs name their data from their own folder".

- **The simulated-sales trial (2026-12-23):** the acceptance test in "Can the priors produce sales like yours?" fails on businesses F and D, so nothing shows the check. After the diagnosis in that entry's next step, to decide: tighter default priors, which changes fits; a new rule, for example one that treats a history smoother than the priors expect as less serious than one they can't reach; or dropping the check. A new rule is written before it is scored and judged on business E.

- **Meridian backtests: score the masked holdout or only a truncated refit?** The approved rule assesses labelled holdouts; the backtesting design note says never the leaky one. Meridian's interval code also needs its cloud check (`-m meridian`) before a backtest is planned on it.

- **For v0.12.1, grading's test records (moved 2026-12-15):** ~~`grading.experiment_component` reads `rec["lift"]` outside its error handling, so a planned single-channel test (no `lift`) would stop grading;~~ *Decided 2026-12-20: planned tests are named and left out of the grades (see "Grading reads the experiment tools' registry" above).* Still open: grading loads every registered record as written, including old records that leave out a treated region's spend.

- ~~**For v0.12.1, a data check for national data:** not built. Every check in `rapid_mmm.diagnose` compares regions, so a config with no geo column is refused by `rapid-mmm check` and `diagnose_data`, and `rapid-mmm init` says the check wasn't run on a national file. To decide: which checks carry over to one row per week (weekly spacing, history length, repeated weeks, dark runs) and what replaces the ones that need regions.~~ *Superseded 2026-12-25 by* [the check on national files](#planned-for-0123-2026-12-24-changed-2026-12-25).
- ~~**For v0.12.1, "NA" and "N/A" in a spend or outcome column:** `rapid-mmm init` and the geo panel refuse them as values that aren't plain numbers (`rapid_mmm.number_columns`), while the data check reads the file with pandas, which takes them as missing values. To decide: one reading for all readers, either refuse everywhere or treat as a missing value everywhere and report it as a gap.~~ *Decided 2026-12-28: refused everywhere, see "One reader, and the check before every fit" above.*
- **For v0.12.1, `tests/test_sample_geo_data.py` fails when run alone:** `test_the_geo_data_is_business_c_from_its_seeded_generator` imports `generate_business_c`, which is found only when another test has already put `scripts/` on `sys.path` (`No module named 'generate_business_c'` otherwise). A test-isolation bug, older than the v0.12-messy branch; the test should add the path itself or load the script by its file.

- **Knowledge-base thresholds:** I set eight entries' thresholds after seeing the data that shows the finding (listed in [knowledge.md](knowledge.md#thresholds-chosen-after-seeing-the-data)); they await the reviewer.
- **R22:** absolute local paths remain in the published v0.9.0 history (fixed on `main`). The reviewer suggests leaving the history; the call is mine, not yet made.
- **R27:** what of business E to commit: generator, seed and CSVs with the workbooks attached to a release, Git LFS, or everything (built as the first, see above).
- **Business E plan:** the grouping rule and its thresholds, organic search as a control, CTV's carryover type and criteria M1/M2 await the reviewer.
- ~~**Seasonality and the baseline (business D point 11A, business E point 8):** yearly Fourier terms (K = 2, every engine) with a 4-knot baseline. 13 knots reproduce the yearly cycle (R² 0.99), so the proposal reverses the 12.9-week spacing (R23). The alternative is 13 knots and no Fourier terms.~~ *Decided 2026-12-09: see "After the Meridian fits" above.*
- ~~**Business D's baseline split (point 11B):** distribution relative to the other regions in every engine. Its national rise is fitted by the baseline with R² 0.99.~~ *Superseded 2026-12-09: the hypothesis was wrong (see "After the Meridian fits").*
- ~~**Business D's level trade-off (point 11C):** `n_adapt` and `n_burnin` 1,000, `tau_g` Normal(0, 1), and R-hat on identified quantities (ROI, `mu_t` + `tau_g`) reported beside the raw parameters, the verdict unchanged. These await my decision.~~ *Decided 2026-12-09: the indicator controls were the cause; see "Business D's Meridian baseline split comes from indicator controls" above.*
- ~~**Business D's masked refit (point 11C):** fit `configs/meridian_plan_11c.json` off this laptop and re-export D's and E's Meridian fits with the per-chain block; the `tau_g` prior comes back only if the shift remains.~~ *Done 2026-12-10: converged, meets P1 and P2; the `tau_g` prior isn't needed.*
- ~~**Business E's calibrated Meridian fit (point 6):** the four experiments are registry records. Meridian would take the TV go-dark as an ROI prior, which the knowledge base flags (an in-window readout is not switch-off ROI). Run it labelled, or wait for calibration against each model's prediction of the experiment.~~ *Decided 2026-12-09: see "After the Meridian fits" above.*
- **R13's converted prior for Meridian:** the design (business E plan point 6) is written up for review before it is built.
