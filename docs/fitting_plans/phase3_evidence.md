# Phase 3 plan: evidence grades

**Status: thresholds approved 2026-12-10 (reviewer check R33, Youssef's
decisions). Build started 2026-12-10. Nothing graded on business D or E
yet.**

Every threshold here is fixed. Each is marked with where it came from:
- *existing*: approved before Phase 3;
- *approved 2026-12-10*: checked by the reviewer (R33) and approved by
  Youssef, before anything was computed on D or E.

None may change after grades are seen without saying so and asking first.

## Decisions (2026-12-10, Youssef)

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
6. **The reviewer** chat checks the thresholds, and Youssef approves. That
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
in turn. Its 90% interval is the decision.

**Levels:**
- **A:** validated, and the interval includes 0;
- **D:** validated, and the interval excludes 0. This is also a cap on the
  channel, whatever the rest says;
- **B:** flagged for review, and the interval includes 0;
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
    kept as approved (Youssef, 2026-12-10).
  - **For v0.11:** test over-coverage on the 50% interval instead. For
    example, 23 or more of 26 weeks covered has probability 0.00004 if the
    model is calibrated; the 2.5% tail falls at 19 of 26 (0.014).
- **WMAPE:** holdout WMAPE above 1.5× in-sample fails.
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
   - agreement not assessed → at most B;
   - the predictive check failed → at most C;
   - Robyn → at most C (decision 7);
   - the model failed health → D.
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
