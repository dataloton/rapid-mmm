# Phase 3 plan: evidence grades

**Status: thresholds approved 2026-12-10 (reviewer check R33, then my
decisions). Wired to the real exports and run on businesses D and E
(2026-12-10). Validation criterion 2 failed: see Results. Stopped there; no
rule or threshold was changed.**

Every threshold here is fixed. Each is marked with where it came from:
- *existing*: approved before Phase 3;
- *approved 2026-12-10*: checked by the reviewer (R33) and approved by
  me, before anything was computed on D or E.

None may change after grades are seen without saying so and asking first.

## Decisions (2026-12-10)

1. **No A without an experiment.** The cap stays.
2. ~~A validated experiment whose measured lift falls outside the model's
   own 90% prediction for that exact test caps the channel at D.~~
   *Superseded 2026-12-10 by decision 14:* the point-versus-interval rule
   ignored the readout's own standard error (R33 item 10).
3. **A shared blind spot caps the channel at C.** These KB entries do it:
   - a demand-following channel (`demand-following-channel-over-credited`);
   - collinear channels sharing credit
     (`collinear-channels-swap-a-brand-effect`);
   - a mediator in the controls (`control-is-a-mediator`).
4. **Prior ROI draws in every exporter.** Each exporter samples the prior,
   with no refit. Prior sensitivity refits are optional inputs, run once
   on D and E for validation.
5. **The thresholds are fixed before anything is computed on D or E.**
6. **The reviewer** chat checks the thresholds, and I approve them. That
   was done 2026-12-10 (R33).
7. **Robyn** is capped at C, and still counts toward the other engines'
   agreement component.
8. **Grain.** Each model × channel gets a grade.
   - Each channel also gets a headline: the lowest grade among the engines
     that pass health.
   - Engines that fail health are left out of the headline, not counted.
9. **Curves.** Curve-dependent outputs (mROI, reallocation) lose one step
   when the curve isn't identifiable. Total ROI isn't affected.
10. **Mediators.** A mediator in the controls caps at C the channels that
    explain at least 20% of its explained variance in the mediator check.
11. **A readout flagged for review** that matches the model's prediction
    gives the experiment component B, not A.
12. **Mediator shares use Shapley**, not drop-one: drop-one under-credits
    collinear channels.
    - The split is exact up to 12 channels.
    - Above 12, it is sampled over 2,000 random channel orders with seed 0
      (approved 2026-12-10).
13. **"Not graded: no model passes health"** is the wording when no model
    passes health.
14. **The contradiction test (replaces decision 2).**
    - **The draws:** measured-lift draws, Normal(estimate, se) from the
      record, minus the model's predicted-lift draws for that exact test.
    - **The test:** the channel is capped at D only if the 90% interval of
      the difference excludes 0.
    - **"That exact test"** means the same geos, weeks, spend change and
      cool-down, through the model's adstock.
15. **Convergence.** Health stays on raw R-hat. Identified R-hat (the
    channel's ROI, by chain) is reported beside it and decides nothing.
    The clause that could never fire is deleted (R33 item 6).
16. **The rest of R33 is accepted:**
    - holdout coverage is judged by how improbable the count is for the
      holdout's length, with over-coverage tested only from 26 weeks;
    - prior movement is measured on the log scale;
    - mediator shares use Shapley;
    - the benchmark is a note only;
    - "no confident miss" is checked against direct ROI;
    - no grade input may read `truth.json`, with a test that grading runs
      without it.

### Business E's TV go-dark under decision 14 (computed 2026-12-10, before any grade)

Decision 2 named this as the first case. Under the combined test it isn't
a contradiction for any model.

**The readout:** −177,364 over its 10 measured weeks, se 100,597 (90%
−342,183 to −11,247).

**The test:**
- 4,000 measured draws with seed 0, against each model's 200 predicted
  draws;
- each model's prediction is `converted_prior.predict_experiment` for the
  record.

| Model | Predicted lift (90%) | Measured − predicted (90%) | Contradiction? | Point outside the model's 90% (old rule) |
|---|---|---|---|---|
| meridian_fit | −295,592 (−335,755 to −247,785) | −53,064 to +294,660 | no | yes |
| meridian_calibrated | −298,575 (−339,394 to −249,707) | −50,786 to +295,909 | no | yes |
| hb_fit | −224,198 (−263,999 to −178,471) | −122,219 to +223,630 | no | yes |
| pymc_fit | −238,693 (−317,785 to −153,802) | −126,094 to +248,725 | no | no |

**What this means:**
- The old rule would have capped TV at D in three models, on a readout
  whose own 90% interval spans −342k to −11k.
- Validation criterion 3 (E's TV at most C) now has to be met by the other
  caps, or it fails and is reported as failed.
- `meridian_calibrated` was calibrated on this test, so its agreement with
  it is not independent evidence. The grader reports a model's experiment
  backing as "used in calibration" when the record is in the model's
  `calibration_experiments.used`.

## The goal

Each channel of each model gets a grade, A to D. The grade says how far a
marketer can act on that channel's numbers. Each component shows its
level, the reason in plain words, and the output it read. The grade names
the component or cap that set it, and what would raise it.

| Grade | What a marketer can do with the channel's numbers |
|---|---|
| **A** | Reallocate budget on them: the optimiser's moves and the mROI can be acted on within the tested spend range. |
| **B** | Use the direction and the ranking. Make moderate moves only (the optimiser with `max_change_pct` ≤ 20%). Plan a test to reach A. |
| **C** | Report them with the caveat named. Don't move budget on them. Design a test (`design_experiment`). |
| **D** | Don't act. Test before acting, or fix the model or data first. |

**No grade input reads `truth.json`** (decision 16). Grades must be
computable for a real client. The truth is read only by the validation.

## The components

Each component gives a level, A to D, or *not assessed* with the reason.

### 1. Convergence (decision 15)

**Reads:**
- `model_info.health` (`status`, `max_r_hat`, `min_ess_bulk`,
  `divergences`);
- `model_info.chains` (per-chain `roi`);
- the `stuck-chain-or-competing-modes` signal.

**Levels:**
- **From health's status:** PASS → A; REVIEW → B; FAIL → D. These rest on
  the existing standard: R-hat 1.01 / 1.05, divergences 0 / 1% of draws,
  bulk ESS 400 / 100. A model that fails health is D everywhere and is
  left out of the headline.
- **Stuck chain or competing modes:** D when the signal fires for the
  channel. Split chains mean two answers, not one.
- **Identified R-hat** (the channel's ROI by chain) is reported beside the
  raw R-hat. It decides nothing.
- **Robyn:** *not assessed*, since there is no posterior; the Robyn cap
  applies.

### 2. Identifiability

**The data part** reads `diagnose_data` (*existing*, Phase 2 thresholds):
- on air in under 10% of weeks → D;
- within-geo CV under 0.10, or in a flagged pair (|r| ≥ 0.5 within geo or
  ≥ 0.6 nationally, raw or after carryover) → C;
- none of these → A.

**Too few spend levels** (fewer than 4, or spanning under 2×) lowers the
curve grade only (decision 9).

**The prior part.** It reads the prior and posterior ROI draws. Every
exporter writes the prior draws (decision 4); Robyn is *not assessed*.

- **Contraction, on the log scale** (*approved 2026-12-10*):
  - 1 − (posterior 90% width of log ROI) / (prior 90% width of log ROI);
  - levels: A ≥ 0.5; B 0.2–0.5; C 0.05–0.2; D < 0.05;
  - for a LogNormal ROI prior, the prior width is 2 × 1.645 × σ. For
    others, it is taken from the prior draws.
- **Shift:** a posterior median outside the prior's central 90% is a note
  ("the data disagree with the prior"). It doesn't change the level.

**Prior sensitivity** (optional, decision 4; *approved 2026-12-10*):
- **The refit:** the log-scale σ of the channel's ROI prior doubled (for
  example 0.9 → 1.8), with its median kept.
- **The rule:** if the posterior median moves by more than 25% of its 90%
  interval width, the component is capped at C.
- **Runs:** once on D and E for validation. Elsewhere it is "not run" and
  caps nothing.

**The component's level** is the lower of the two parts.

### 3. Agreement across engines

**Reads:**
- `compare_models`' per-channel ROI verdict;
- health (failing models stay out);
- the shared-blind-spot entries firing.

**Levels** (*approved 2026-12-10*):
- A: two or more healthy engines agree;
- B: inconclusive;
- C: one engine is the outlier against agreeing others;
- D: they disagree;
- *not assessed* with one healthy engine.

*Amended 2026-12-15 (Amendment B, below):* "disagree" (D) only when two
healthy engines' 90% ranges don't overlap at all, or their medians have
opposite signs; ranges that overlap by less than 50% of the narrower one
are "inconclusive" (B). The 50% rule for "agree" is unchanged.

**Robyn** counts here (decision 7).

**The warning.** When a shared blind spot fires and the verdict is
"agree", the component says "the engines agree, but share a blind spot:
<entry>". The cap is under "How the components combine".

### 4. Experiment backing (decisions 11 and 14)

**Reads:**
- registry records for the channel that aren't excluded from
  calibration;
- `diagnose_data`'s readout check;
- each model's predicted-lift draws for the exact test
  (`converted_prior.predict_experiment`).

**Validated** means the readout check passes.

**The test:** the difference, measured − predicted. Measured draws are
Normal(estimate, se), 4,000 with seed 0, paired with the prediction's draws
in turn. Its 90% interval is the decision. *From 0.12.2 (2026-12-24) the
error is the total one calibration uses, sqrt(se² + structural_sd²), and
never narrower than the range on the test's own record.*

**Levels:**
- **A:** validated, and the interval includes 0. *From 0.12.2 (2026-12-24)
  the measured lift's own 90% interval must also exclude 0, on the side the
  model predicts; otherwise the test is too imprecise to confirm and gives
  B ([DECISIONS](../DECISIONS.md#a-test-confirms-a-model-only-when-it-is-precise-enough-to-2026-12-24-written-before-the-code)).*
- **D:** validated, and the interval excludes 0. This is also a cap on the
  channel, whatever the rest says;
- **B:** flagged for review, and the interval includes 0;
- ***C, from 0.12.2:*** *a test that can't count (another outcome or
  currency than the model's, two methods that disagree, or an analysis that
  failed its own checks), unless another valid test gives A or D;*
- ***not assessed*:**
  - no experiment;
  - flagged and the interval excludes 0 (a flagged readout can't
    contradict the model);
  - a model with no usable adstock for the test.

**Used in calibration.** A model calibrated on the record is reported as
"used in calibration". Its level is computed the same way, and the
dependence is named in the reason.

**Factorial tests** back the pair's synergy, not either channel's ROI.

### 5. Knowledge-base entries (*approved 2026-12-10*)

**Reads:** every KB signal applicable to the model's outputs and
`diagnose_data`, kept to the entries that name the channel. Each entry
gets `grade_cap`; the three in decision 3 get `shared_blind_spot: true`.

**D:**
- `stuck-chain-or-competing-modes`;
- `prior-cant-override-confounded-evidence`;
- `priors-imply-absurd-media-share`;
- `converged-but-wrong`, with its reference taken only from the registry,
  never the truth. Go-dark records are left out, because they measure the
  experiment, not switch-off ROI. That makes this entry rarely applicable,
  and the experiment component carries go-darks.

**C:**
- the shared blind spots:
  - `demand-following-channel-over-credited` caps the channel it names;
  - `collinear-channels-swap-a-brand-effect` caps both channels of the
    pair;
  - `control-is-a-mediator` caps the channels with a Shapley share of at
    least 20% (decisions 10 and 12);
- `flighted-channels-run-in-high-weeks`, `experiment-readout-confounded`,
  `go-dark-partial-capture`, `calibration-must-target-the-experiment`.

**B:** `prior-edge`, `baseline-speed-differs-across-engines`,
`vif-passes-but-pairs-are-inseparable`.

**The component's level** is the lowest cap among the entries that fire,
or A when none fire.

**Mediator shares** (decision 12):
- Each channel is one player: all of its lag columns enter or leave
  together.
- A coalition's value is the R² of the within-region least-squares fit on
  its columns, on the mediator check's memory.
- The split is exact up to 12 channels. Above 12, it is the mean over
  2,000 random channel orders with seed 0, with each share's sampling
  standard error.
- The check reports the shares and the method.

### Model-level inputs (*approved 2026-12-10*)

**The posterior predictive check on the holdout.** Let n be the holdout's
weeks and k the weeks the 90% prediction interval covers.

- **Fewer than 8 weeks:** *not assessed*.
- **Under-coverage** fails if P(X ≤ k) < 0.025, for X ~ Binomial(n, 0.9).
- **Over-coverage,** only when n ≥ 26, fails if P(X ≥ k) < 0.025.
  - **It can't fail below 36 weeks.** With a 2.5% tail, even every week
    covered passes until 36 weeks (0.9^35 = 0.025). The 26-week floor is
    kept as approved (2026-12-10).
  - **For v0.11:** test over-coverage on the 50% interval instead. For
    example, 23 or more of 26 weeks covered has probability 0.00004 if the
    model is calibrated; the 2.5% tail falls at 19 of 26 (0.014).
- **WMAPE:** holdout WMAPE above 1.5× in-sample fails. *Amended
  2026-12-15 (Amendment A, below): it passes when holdout WMAPE is at most
  1.5× in-sample WMAPE or at most 5%.*
- **The benchmark** comparison is reported as a note. It is not a pass
  condition.
- **A fail** caps every channel of the model at C.
- **Labelled holdouts** (Robyn, Meridian) carry their label into the
  reason.

**Health.** Failing models are D, out of agreement and out of the
headline.

## How the components combine

1. **The weakest link.** The grade is the lowest level among the assessed
   components.
2. **Caps.** Then these apply:
   - a contradicting validated experiment → D (decision 14);
   - a shared blind spot → at most C (decision 3);
   - no experiment backing → at most B (decision 1);
   - agreement not assessed → at most B (*amended 2026-12-13: at most C*);
   - the predictive check failed → at most C;
   - Robyn → at most C (decision 7);
   - the model failed health → D.

   *Amendment, 2026-12-13 (approved): a check that can't be done is
   missing evidence, not good evidence, so it never raises a grade. A
   component or check that isn't assessed caps the grade where weak
   measured evidence would, and "set by" says "<check> not assessed:
   <why>". Agreement (excluded data, one healthy engine, no fingerprint) →
   at most C. Convergence without a sampler status → at most C (Robyn's
   own cap already does this). A prior part that can't be assessed →
   identifiability at most C. A data part with no on-air share or
   within-region CV → C. The predictive check not assessed → at most C.
   No experiment backing stays at most B, the level of a flagged but
   consistent readout. Tests: `tests/test_grades.py`, a not-assessed check
   never grades better than one measured as poor. On businesses D and E
   no grade changes: every unit was already C or D. The cap that decides
   the grade is the main reason; the other caps that apply are listed as
   "also limited by".*
3. **Two grades:**
   - **ROI grade:** steps 1 and 2. It covers total and switch-off ROI and
     contribution.
   - **Curve grade:** the ROI grade, one step lower when the curve isn't
     identifiable. It covers mROI, curves, scenarios and reallocation
     (decision 9).
4. **The headline per channel:** the lowest of each grade over the models
   that pass health. With none passing: "Not graded: no model passes
   health".
5. **The reason:** the component or cap that set the grade, the output it
   read, and the next step (from `recommend_next_measurement` where that is
   a test).

## Validation (*approved 2026-12-10*; reads the truth, the grades don't)

1. **No confident miss, against direct ROI** (each business's primary
   target, decision 16).
   - No channel graded A or B misses its true direct ROI by more than 50%.
   - No channel graded A or B has a 90% interval excluding the true direct
     ROI with its point estimate more than 25% off.
   - Switch-off ROI is reported alongside.
2. **Grades separate.** The median absolute relative error of A/B channels
   is below that of C/D channels, on D and E pooled.
3. **Business E's TV and business D's search grade no higher than C.**
   - This was set after seeing results that bear on it.
   - It is a check that the caps work.
   - The table above shows E's TV is not capped by its experiment.
4. **The planted cases:**
   - D's TV/OLV swap: C or D;
   - E's social readout: experiment backing not A;
   - stuck chains: D.

A failed criterion is reported as it is.

## Build order

1. **The grader core:** `rapid_mmm.grades` (`rapid_mmm.evidence` already holds the benchmark and MTA), with components, caps,
   combining and the headline, on constructed inputs. Tests that each
   rule fires, stays silent and fails once. A test that grading runs with
   no `truth.json`.
2. **The holdout coverage rule** and the combined contradiction test, as
   pure functions with their own tests.
3. **Shapley mediator shares** in the mediator check (exact, and sampled
   above 12 channels).
4. **KB fields:** `grade_cap` and `shared_blind_spot`, with a schema test.
5. **Prior ROI draws** in the hb, PyMC-Marketing and Meridian exporters,
   then re-exports. Meridian runs off this laptop.
6. **Wiring:** the grader reads `MMMResults`, `diagnose_data`, the registry
   and the KB; then `get_evidence_grades` and display in `compare_models`
   and the dashboard.
7. **Validation on D and E,** with the prior sensitivity refits, reported
   against the criteria above.

## Results (2026-12-10)

`rapid_mmm.grading` builds each component from committed outputs, and
`scripts/grade_businesses.py` writes `data/<business>/grades.json`. No
grade input reads `truth.json`; a test runs grading with every file named
"truth" blocked. `scripts/validate_grades.py` is the only step that reads
the truth, and it writes `grades_validation.json`.

### How the inputs were built

- **Health** on the repo's one standard (`health_rules.sampler_checks`),
  not the export's own `status`.
  - Meridian's exports say PASS. On the standard, D's 11C and E's
    meridian_fit are REVIEW.
  - E's meridian_calibrated FAILs (R-hat 1.057, verdict "Not reliable").
    It is D and left out of agreement and the headline.
- **Not assessed, everywhere:**
  - prior contraction: no exporter writes prior ROI draws yet (build
    step 5);
  - prior sensitivity: not run;
  - the predictive check: no export has a holdout;
  - `priors-imply-absurd-media-share`: `prior_check.json` isn't
    committed;
  - `converged-but-wrong`: no usable registry reference.
- **Mediator shares** come from Shapley in `diagnose_data`'s mediator
  check (`details.mediator_shares`). For D's temperature: search 34%,
  audio 28%, OLV 17%, TV 16%.
- **The `prior-edge` entry** of the plan's B list is
  `benchmark-prior-pins-carryover` (signal `prior_edge`). It is not
  assessed: there are no prior draws.

### Grades and the truth

The headline is the lowest grade over the healthy models. Estimates are
switch-off ROI, against true direct ROI.

**Business D** (hb_plan, pymc_plan, meridian_plan_11c; all healthy):

| Channel | Headline (ROI / curve) | Set by | Estimates | True direct |
|---|---|---|---|---|
| TV | C / C | shared blind spot (TV–OLV pair); identifiability; agreement; KB | 0.45, 0.43, 1.23 | 0.80 |
| OLV | C / D | shared blind spot; identifiability; KB | 0.58, 0.63, 0.77 | 0.70 |
| Search | C / C | shared blind spot (demand-following, OLV–search pair); KB | 17.03, 15.03, 18.12 | 1.50 |
| Social | B / B | convergence (REVIEW); agreement (inconclusive); no experiment | 0.72, 1.42, 0.70 | 1.40 |
| Display | C / D | identifiability (within-region cv 0.04) | 1.21, 1.36, 1.31 | 0.45 |
| Audio | C / D | shared blind spot (temperature mediator, 28%); identifiability; KB | 1.92, 1.84, 2.56 | 0.65 |
| Influencer | C / D | identifiability; KB (flights in high weeks) | 0.67, 0.79, 0.66 | 1.10 |

**Business E** (hb_fit, pymc_fit, meridian_fit healthy; meridian_calibrated
fails health):

| Channel | Headline | Set by | Estimates (hb, pymc, meridian) | True direct |
|---|---|---|---|---|
| TV | D / D | agreement (the engines disagree, no single outlier) | 6.17, 6.14, 8.12 | 1.36 |
| OLV | C / C | shared blind spot; identifiability; KB | 1.74, 0.98, 1.93 | 1.46 |
| Streaming video | C / C | shared blind spot; identifiability; KB | 1.14, 0.71, 0.86 | 1.17 |
| Social | C / C | shared blind spot; identifiability; KB | 1.63, 1.45, 2.38 | 1.66 |
| Search | C / C | shared blind spot; identifiability; KB | 2.32, 1.87, 2.74 | 2.39 |
| Performance Max | C / C | shared blind spot; identifiability; KB | 1.46, 1.27, 2.43 | 2.10 |
| Programmatic display | C / C | shared blind spot; identifiability; KB | 0.75, 0.67, 0.73 | 0.70 |
| Radio and print | C / C | KB (flights in high weeks) | 3.46, 2.72, 3.52 | 1.16 |
| OOH/DOOH | C / C | shared blind spot; identifiability; KB | 0.53, 1.47, 0.49 | 0.76 |
| CRM | C / C | shared blind spot (mediator); KB | 30.64, 2.58, 8.33 | 24.28 |

**E's TV go-dark** is flagged for review. The combined test finds no
contradiction for any model, so the experiment component is B. TV's D
comes from agreement.

### Validation

| Criterion | Result |
|---|---|
| 1. No confident miss (A/B within 50% of direct, no 90% miss > 25% off) | **passed, narrowly**: 3 A/B units, all D's social (true direct 1.40). hb 0.72 is 48.6% low and Meridian 11C's 0.70 is 49.6% low, both inside 50% and with 90% intervals covering the truth; PyMC-Marketing's 1.42 is 1.6% high |
| 2. Grades separate (median error A/B < C/D) | **failed**: A/B 0.49 (n = 3) against C/D 0.40 (n = 48) |
| 3. E's TV and D's search at most C | passed: D and C |
| 4. Planted cases | passed: D's TV and OLV C; E's social experiment not A; meridian_calibrated's stuck chains D |

**Criterion 2 failed, so the work stopped there.** No rule or threshold
was changed. Read with the failure:

- **Only 3 of 51 healthy units reach B**, all on one channel (D's social).
  The median over 3 is one unit, hb's 0.72 against 1.40.
- **The caps put nearly everything at C.**
  - E has 17 collinear pairs and 4 mediator controls, so the shared
    blind-spot cap reaches 9 of 10 channels.
  - With no experiment backing, nothing can pass B.
  - So C/D holds both the engines' close channels (E's display 0.67–0.75
    against 0.70) and their wild ones (CRM, search on D).
- **Criterion 2 stays failed for this round.** I decided (2026-12-10):
  from the next validation round, a criterion is judged only
  with a minimum count (e.g. at least 8 A/B results). Below it, the
  criterion is "not judged: too few results". This round is not
  re-judged.
- **A readout flagged for review always fires
  `experiment-readout-confounded` (C).** The B of decision 11 then can't
  set a channel above C. It is reported, not changed.

## Results with prior contraction (2026-12-10, uncommitted)

**What was added:**
- **hb and PyMC-Marketing exports:** each now carries `prior_roi`: 200
  ROI draws per channel, sampled from the fit's priors with no refit
  (decision 4), on the exported posterior's draw count. They are read
  exactly as the posterior's ROI is: switch-off, through the exporter's
  own counterfactual.
- **The four re-exports** (D hb_plan and pymc_plan, E hb_fit and
  pymc_fit) reproduced every committed file byte for byte. Only
  `prior_roi` was added.
- **Meridian:** its exporter now writes the same block, plus each
  channel's LogNormal `roi_m` prior, but it can't run here. Its fits are
  re-exported in the cloud. Until then the three graded ones (D
  meridian_plan_11c, E meridian_fit and meridian_calibrated) have their
  contraction *not assessed*.
- **Contraction is wired as approved:**
  - on the log scale, from the prior draws (or a LogNormal ROI prior's
    σ);
  - A ≥ 0.5, B 0.2–0.5, C 0.05–0.2, D < 0.05;
  - a shift outside the prior's central 90% is a note only;
  - identifiability is the lower of the data part and the prior part.
- No rule or threshold changed.

**Business D's social stays B.**
- Contraction is 0.37 for hb and 0.34 for PyMC-Marketing, both B. The
  data part is A.
- So identifiability is B, and the grade is unchanged: convergence B,
  agreement B, no experiment (B cap).
- A bootstrap gives B in 95% and 97% of resamples.

**What moved:**
- **D's display: C → D.** PyMC-Marketing's contraction is −0.03, so the
  posterior is its prior.
- **E's social, search, PMax and CRM: C → D.** PyMC-Marketing's
  contraction is −0.04, −0.09, 0.05 and −0.18: the data barely moved its
  prior on these channels.
- **E's TV** was already D, from agreement.

**Validation** is unchanged. The A/B set is still D's social × 3 models:
- criterion 1 passed;
- criterion 2 failed (A/B 0.49 against C/D 0.40, 3 units);
- criteria 3 and 4 passed.

The minimum count (decision 2026-12-10) applies from the next round.

**Contraction has sampling noise.** With 200 prior and 200 posterior
draws, a bootstrap gives an SD of 0.06–0.11. Levels near a boundary
flip: hb's D display (0.21, B) is C in 55% of resamples, and E's hb
search (0.06, C) is D in 34%. Reported, not changed: the draw count was
set to the posterior's.

## Meridian's contraction (2026-12-10, after the cloud re-export)

D's meridian_plan_11c and E's meridian_fit and meridian_calibrated were
re-exported in the cloud. Only `prior_roi` was added: 200 draws and
each channel's `roi_m` prior, LogNormal for every channel. Their
contraction now uses the LogNormal σ (approved rule).

**Nothing is listed as not assessed any more.**

**Headlines are unchanged.**
- **D's social stays B:** Meridian 11C's contraction is 0.28 (B), next to
  hb's 0.37 and PyMC-Marketing's 0.34.
- **Three Meridian units on E move from C to D:** meridian_fit's social
  (0.05), PMax (0.04) and CRM (−0.44). Those headlines were already D.

**CRM's negative contraction is real, not draw noise.** Meridian's
posterior is wider than its prior on the log scale: the 90% interval
runs from 0.45 to 31.6, while the prior's width is 2.96 (σ) or 3.03
(draws). The truth is 24.3.

**Validation** is unchanged:
- criterion 1 passed;
- criterion 2 failed (3 A/B units: 0.49 against 0.40);
- criteria 3 and 4 passed.

## Round 2 (decisions 2026-12-10; fixed before anything is computed)

Written before any round 2 grade, contraction or validation number was
computed. Numbers quoted here come from round 1 or from the plan.

### Round 1's criterion 2: failed

Round 1's criterion 2 ("grades separate": the median error of A/B below
C/D) **failed**: 0.49 on 3 A/B results against 0.40 on 48 C/D. It stays
failed. Two readings (R34) are context, not an excuse:
- 3 results can't separate anything: a power problem that should have
  been fixed before computing. It is no evidence that the grades work
  either.
- It measured point error, which the grades don't claim to measure. The
  grades mostly measure precision. Several D channels have a lucky point
  estimate inside a prior-wide interval (E search hb 2.32 against 2.39).

### R1. Validation

- **Criterion 1** (no confident miss, against direct ROI) is kept as it is.
- **Criterion 2 is replaced by interval coverage.**
  - It reads the units graded A or B: each healthy model × channel, as in
    round 1, with its reported ROI grade.
  - The 90% ROI interval (`roi_ci`) must cover the true direct ROI in at
    least 80% of those units.
  - It is judged only with at least 8 such units; otherwise it reads
    "not judged".
- **Discrimination is reported, not judged:** the share of C/D units
  whose 90% interval covers the true direct ROI.
- **Criteria 3 and 4** are kept.
- Round 1's criterion 2 is recorded in `grades_validation.json` as
  failed, with the R34 context.

### R2. Agreement

- An "inconclusive" verdict can't support B when the engines' 90%
  intervals are wider than the estimate (relative width (q95 − q05) / ROI
  above 1, for any compared engine). It then counts as **not supporting:
  level C**.
- compare_models calls a verdict inconclusive exactly when an engine's
  interval is wider than its ROI (`is_inconclusive`). So the condition
  always holds: in practice every inconclusive agreement becomes C.

### R3. Shared blind spots need channel-specific evidence

- **`collinear-channels-swap-a-brand-effect`** caps a channel only when
  the channel is in a flagged pair. A pair is flagged when either holds:
  - its within-region correlation after carryover is at least **0.7** in
    absolute value, *and* `regions_cannot_separate` is true
    (diagnose_data's `collinearity.pairs`);
  - the KB entry's `carryover_swap` signal fires on it in any graded
    model.

  Only the channels of a flagged pair are capped, in every model.
- I fixed 0.7 before computing. A swap alone would miss
  business E's video group, where the chains agree after the plan fits
  but every engine gives TV the group's credit. `regions_cannot_separate`
  alone flags nearly every pair in E.
- A correlated pair that isn't flagged is still listed in the KB
  component, as a note with no cap.
- `demand-following-channel-over-credited` and `control-is-a-mediator`
  are unchanged: each already names the channel.

### R4. Stability

- **Contraction needs at least 1,000 draws.**
  - Each exporter writes, in `prior_roi`, 1,000 prior ROI draws and
    1,000 posterior ROI draws per channel. Both go through the same
    switch-off ROI path as the export's, with no refit.
  - The export's own 200 draws and CSVs are unchanged.
  - The prior width needs 1,000 prior draws only when it is taken from
    the draws; a LogNormal prior uses its σ.
  - With fewer draws, contraction is *not assessed*, with the reason.
  - Meridian's three graded fits have 200 draws until they are
    re-exported in the cloud, so their contraction is not assessed until
    then. *(Re-exported 2026-12-10: see "After Meridian's re-export".)*
- **The bootstrap:** 1,000 resamples, seed 0.
  - Each resample draws the posterior draws (and the prior draws, when
    the width comes from them) with replacement. It recomputes the
    contraction level, then the unit's ROI and curve grades with every
    other component fixed. Only contraction is resampled.
  - Each model × channel gets its own random stream.
  - A headline is recomputed in every resample as the lowest grade over
    the healthy models.
- **The label:** a grade that holds in fewer than 80% of the resamples is
  reported as **"borderline X/Y"**.
  - X is the reported grade, from all the draws.
  - Y is the most frequent other grade among the resamples; a tie goes to
    the lower grade.
  - The grade itself isn't changed.

### R5. New KB entry: `posterior-wider-than-prior`

- **Fires** when the contraction is below **−0.2**: the posterior's 90%
  log width exceeds the prior's by more than 20%. −0.2 is about twice the
  round 1 bootstrap SD of 0.06–0.11, so noise like −0.03 or −0.04 doesn't
  fire it. I fixed it before computing.
- **The reading:** a prior–data conflict, or a heavy-tailed likelihood.
- **It is a note on the identifiability component**, with no grade cap and
  not a shared blind spot.
- A posterior median outside the prior's central 90% stays a separate
  note (the existing `*`), not a requirement.
- **It cites business E's Meridian CRM:** contraction −0.44 (−0.37
  calibrated), from 200 draws.
- **My original definition** also required the median outside the
  prior's 90%. It didn't fire on CRM: the 8.33 quoted was the posterior
  mean, and the median is 3.08, inside the prior's 0.28–5.37.

### R6. What would raise this grade

- Each binding reason of a headline grade (the `set_by` of the models
  that set it) maps to an action:
  - no experiment backing → run a test;
  - a shared blind spot → add a demand proxy, or run a test;
  - low contraction (identifiability binding through its prior part) →
    more spend variation, or a test;
  - disagreement (agreement binding at C or D, including R2's "not
    supporting") → run a test.
- Any other binding reason (convergence, health, a non-shared KB cap,
  identifiability's data part, one healthy engine) is listed with **no
  mapped action**.
- **Channels are ranked by spend share,** largest first. The share is
  the channel's spend over the total media spend, from the first healthy
  model's export in `grade_businesses.py`'s order.
- **Where it goes:**
  - `grades.json` gets `raise_grade` per headline and a ranked list.
  - `grades_summary.md` (per business) is generated from `grades.json`'s
    data by one function in `rapid_mmm`, which the future grades MCP tool
    will return as well. So the file, the summary and the tool can't
    disagree.

### R7. A summary that says what the standard did (R36)

- When `apply_standard` raises an export's status, its `summary` now
  says so: "FAIL on the shared convergence standard (…); the engine's own
  summary: …". The engine's text is kept as `engine_summary`.
- The four exports already re-graded get their summary rewritten in
  place, with no refit, and a `regraded` note recording it. Their
  verdicts and grades are unchanged.

**Unchanged:** every other rule and threshold of round 1.

### Round 2 results (2026-12-10, uncommitted until I had seen them)

Grades are written as ROI / curve. Contraction is hb / PyMC-Marketing,
from 1,000 + 1,000 draws. Meridian's is not assessed until its three
graded fits are re-exported with 1,000 posterior draws. "Holds" is the
headline's share of the 1,000 bootstrap resamples.

**Business D:**

| Channel | Round 2 | Round 1 | Holds | Set by | Contraction | What would raise it | True direct |
|---|---|---|---|---|---|---|---|
| TV | C / C | C / C | 1.00 | agreement, identifiability, KB | 0.77 A / 0.79 A | run a test | 0.80 |
| OLV | C / D | C / D | 1.00 | agreement, identifiability, KB | 0.44 B / 0.46 B | run a test | 0.70 |
| Search | C / C | C / C | 1.00 | shared blind spot, identifiability, KB | 0.89 A / 0.87 A | demand proxy or test | 1.50 |
| Social | **C / C** | B / B | 1.00 | agreement (R2) | 0.33 B / 0.38 B | run a test | 1.40 |
| Display | D / D | D / D | 0.89 | identifiability | 0.15 C / −0.02 D | spend variation or test | 0.45 |
| Audio | C / D | C / D | 1.00 | shared blind spot, identifiability, KB | 0.76 A / 0.78 A | demand proxy or test | 0.65 |
| Influencer | C / D | C / D | 1.00 | agreement, identifiability, KB | 0.35 B / 0.41 B | run a test | 1.10 |

**Business E** (meridian_calibrated fails health and is left out):

| Channel | Round 2 | Round 1 | Holds | Set by | Contraction | What would raise it | True direct |
|---|---|---|---|---|---|---|---|
| TV | D / D | D / D | 1.00 | agreement | 0.87 A / 0.78 A | run a test | 1.36 |
| OLV | C / C | C / C | 0.99 | agreement, identifiability, KB | 0.14 C / 0.21 B | spend variation or test; test | 1.46 |
| Streaming video | C / C | C / C | 1.00 | agreement, identifiability, KB | 0.52 A / 0.34 B | run a test | 1.17 |
| Social | **C / C** | D / D | 0.86 | shared blind spot, agreement, identifiability, KB | 0.09 C / 0.14 C | spend variation or test; test; demand proxy or test | 1.66 |
| Search | **C / C, borderline C/D** | D / D | 0.48 | agreement, identifiability, KB | 0.07 C / 0.06 C | spend variation or test; test | 2.39 |
| PMax | **C / C, borderline C/D** | D / D | 0.79 | shared blind spot, agreement, identifiability, KB | 0.17 C / 0.08 C | spend variation or test; test; demand proxy or test | 2.10 |
| Programmatic display | C / C | C / C | 1.00 | agreement, identifiability, KB | 0.24 B / 0.17 C | test; spend variation or test | 0.70 |
| Radio and print | C / C | C / C | 1.00 | KB | 0.88 A / 0.77 A | no mapped action | 1.16 |
| OOH/DOOH | C / C | C / C | 1.00 | agreement, identifiability | 0.36 B / 0.49 B | run a test | 0.76 |
| CRM | D / D | D / D | 0.99 | identifiability | 0.40 B / −0.04 D | spend variation or test | 24.28 |

**What moved, and why:**
- **D's social moves from B to C** through R2: its agreement was
  inconclusive (Meridian's interval 0.17–1.46 is wider than its 0.70).
  No unit is graded A or B any more.
- **E's social, search and PMax move from D to C.** Two reasons, both
  from R4:
  - With 1,000 draws, PyMC-Marketing's contraction rises (social −0.04 →
    +0.14, search −0.09 → +0.06): 200 draws under-measured both the
    prior's and the posterior's widths.
  - Meridian's contraction (0.05, 0.05, 0.04 in round 1) is not assessed
    until its re-export.

  Search and PMax are borderline C/D. Meridian's re-export may move them
  back.
- **R3 flags no pair on D or E,** so the collinear blind-spot cap is gone
  everywhere. No headline changes because of it: those channels are C
  through agreement (R2) anyway.
  - `regions_cannot_separate` is false for every pair.
  - No graded fit shows a carryover swap.
  - Eight of E's pairs reach r ≥ 0.7 after carryover.
- **`posterior-wider-than-prior` fires nowhere in round 2.** Its case,
  Meridian's CRM, isn't assessed without 1,000 draws. PyMC-Marketing's
  CRM is −0.04, above −0.2.

**Validation (round 2):**
- **Criterion 1** passed (no A/B units).
- **Criterion 2 is not judged:** there are 0 A/B units, under 8.
- **Discrimination:** 36 of 51 C/D intervals (71%) cover the true direct
  ROI.
- **Criteria 3 and 4** passed. D's TV and OLV are C; E's TV is D.
- **Round 1's criterion 2** stays failed.

**Accepted 2026-12-10,** with one change before the commit:
- `flighted-channels-run-in-high-weeks` binding through the KB component
  now maps to "run flights in off-peak weeks, or test".
- Radio and print had no mapped action; it now has that one.
- Grades are unchanged.

### After Meridian's re-export (2026-12-10)

Meridian's three graded fits were re-exported in the cloud with 1,000
prior and 1,000 posterior ROI draws and each channel's `roi_m` prior.
Each file is identical to the committed one apart from `prior_roi`, and
`-m meridian` gives 12 passed, 1 xfailed. Contraction is now assessed for
every graded model. Meridian's prior width comes from its LogNormal σ.

| Meridian contraction | Business D (plan 11C) | Business E (fit) | Business E (calibrated, fails health) |
|---|---|---|---|
| TV | 0.67 A | 0.87 A | 0.86 A |
| OLV | 0.53 A | 0.14 C | 0.17 C |
| Streaming video | — | 0.42 B | 0.44 B |
| Social | 0.23 B | −0.00 D | −0.02 D |
| Search | 0.84 A | −0.02 D | 0.03 D |
| PMax | — | −0.01 D | 0.04 D |
| Display | 0.11 C | 0.27 B | 0.28 B |
| Audio | 0.81 A | — | — |
| Influencer | 0.38 B | — | — |
| Radio and print | — | 0.77 A | 0.77 A |
| OOH/DOOH | — | 0.37 B | 0.35 B |
| CRM | — | **−0.45 D** | **−0.48 D** |

**What changed:**
- **Business D's headlines are unchanged.**
- **Business E's social, search and PMax go back to D / D,** set by
  Meridian's identifiability. They are no longer borderline: they hold
  in 0.97, 1.00 and 0.98 of the resamples.
- **`posterior-wider-than-prior` fires on Meridian's CRM in both fits**
  and nowhere else. 200 draws gave −0.44 and −0.37; 1,000 give −0.45 and
  −0.48. CRM was D already.
- **Validation is unchanged:**
  - no criterion fails;
  - criterion 2 is not judged (0 A/B units);
  - C/D coverage is still 71%, because intervals don't depend on
    contraction.

**One action per channel (2026-12-10).**
- Every mapped action is "X, or run a test", so a test lifts every
  mapped cap.
- When every binding reason of a headline maps to the same action, that
  action is shown. When they differ, "run a test" is shown.
- Binding reasons with no mapped action are named after it ("not
  mapped: …"). The common one is identifiability's data part: on D's TV,
  OLV, audio and influencer, and E's OLV, streaming, display and OOH.
- `grades.json` keeps every reason's own action under `binding`.

### For round 3 (recorded 2026-12-10; not decided)

- **R3's pair rule:** the regions condition flagged nothing.
  `regions_cannot_separate` is false for every pair: E's video channels
  share 0.68–0.71 of their variation across regions, under 0.90.
  Consider r ≥ 0.7 after carryover alone, which would flag eight of E's
  pairs.
- **Ranking actions:** rank by spend share *and* by the grade's distance
  from B, not by spend share alone.
- **An action for identifiability's data part:** it binds with no mapped
  action on 8 channels (D's TV, OLV, audio and influencer; E's OLV,
  streaming video, programmatic display and OOH/DOOH), so the summary
  shows "not mapped: identifiability's data part" there. Map it to an
  action (recorded 2026-12-10).
- **Robyn's holdout (moved to v0.11, 2026-12-10):** 3.12.1 has
  no predict function, and its Prophet terms aren't saved: they're
  recomputed over the whole input, holdout included. A rebuild from the
  saved parameters on business C was 1.1% off with the range-interpolated
  Hill inflexion (gammaTrans) and matches to 2e-12 with 3.12.1's
  `max(x) · gamma`. The fallback (drop holdout rows, extend a
  training-only Prophet fit, predict from the exported parameters,
  accepted at 1e-6 on the training fit) is proposed, not built; the
  holdout stays labelled "not clean"
  ([details](../learnings/holdout-leakage.md#robyn-3121-cant-predict-outside-its-window)).
- **Discrimination:** C/D intervals cover the truth 71% of the time
  against a nominal 90% (56–83%), so the intervals run narrow. The misses
  are mostly biases all engines share. See
  [validation.md](../validation.md#evidence-grades-cd-intervals-cover-the-truth-71-of-the-time).

## Amendments (2026-12-15)

Approved 2026-12-15, written here before any regrading.

### Amendment A: the predictive check's WMAPE part

The WMAPE part passes when holdout WMAPE is at most 1.5× in-sample WMAPE
**or** holdout WMAPE is at most 5%. The coverage part is unchanged.

**Reason:** with a close in-sample fit (business F: under 1%), the ratio
alone fails forecasts that are excellent in absolute terms.

### Amendment B: agreement

"Disagree" (D) only when two healthy engines' 90% ranges don't overlap at
all, or their medians have opposite signs. Ranges that overlap, but by
less than 50% of the narrower one, are "inconclusive" (B). The 50% rule
for "agree" is unchanged. The same definition applies wherever grading or
the report says "disagree".

**Reason:** business F's social ranges overlap 47% and both contain the
true value, yet read as D.

