# Evidence grades

## Grading never reads the truth

Grades must be computable for a real client, so `rapid_mmm.grading`
builds every input from the exports, `diagnose_data`, the registry and the
knowledge base. `tests/test_grading.py` blocks `open` and
`Path.read_text` on any file whose name contains "truth" while grading
business E, and the test fails if grading touches one (checked by adding a
`truth.json` read). `scripts/validate_grades.py` reads `truth.json` after
grading, as a separate step, and writes `grades_validation.json`.

## Health comes from the repo standard

Meridian's export writes `status: PASS` with R-hat 1.025 (business D 11C)
and 1.038 (business E). The repo's one standard (R-hat 1.01/1.05,
divergences 0/1%, ESS 400/100: `health_rules.sampler_checks`) says REVIEW.
The grader takes the worst status of those checks and the
`model_health()` verdict. Business E's meridian_calibrated (R-hat 1.057,
"Not reliable") fails, so it is D and left out of the headline and of
agreement.

## Missing inputs are not assessed and listed

`grades.json` has a `not_assessed` block:

- **Prior contraction, on all seven fits:** D's hb_plan, pymc_plan and
  meridian_plan_11c; E's hb_fit, pymc_fit, meridian_fit and
  meridian_calibrated. No exporter writes prior ROI draws yet, so the
  identifiability component holds the data part only.
- **Prior sensitivity:** not run.
- **The predictive check:** no export has a holdout.
- **`priors-imply-absurd-media-share`:** `prior_check.json` isn't
  committed.
- **`converged-but-wrong`:** no usable registry reference.

A missing component is never given a level. It drops out of the weakest
link, and where the plan says so it caps (no experiment → B).

## The first validation failed criterion 2

On D and E (2026-12-10):

- 48 of the 51 healthy model × channel units graded C or D;
- the 3 B units are all D's social (agreement inconclusive, no
  experiment);
- their median absolute error against direct ROI is 0.49, against 0.40
  for C/D, so criterion 2 failed.

Why so few channels reach B:

- the shared blind-spot cap (C) reaches 9 of E's 10 channels: 17
  collinear pairs and four mediator controls;
- a flagged readout always fires `experiment-readout-confounded` (C).

Criteria 1, 3 and 4 passed. The plan's rule is to report a failed
criterion and stop: no threshold or rule was changed.

## A criterion needs a minimum count before it is judged

Criterion 2 compared the median error of 3 A/B units with that of 48 C/D
units. With 3 units it turns on a single unit: hb's 0.72 against a true
1.40 on D's social. It stays recorded as **failed** for this round.

Decision (2026-12-10):

- from the next validation round, a criterion is judged only when it
  has a minimum count (e.g. at least 8 A/B results);
- below the minimum, the criterion is reported "not judged: too few
  results", not passed;
- this round is not re-judged under the new rule.

## Export status follows the shared standard

Meridian's exporter took its health `status` from Meridian's
ModelReviewer, whose R-hat limit is looser than the repo's.

- **The bug:** it wrote PASS at R-hat 1.025 (D's 11C), 1.038 (E's
  meridian_fit) and 1.057 (E's meridian_calibrated, a FAIL on the
  standard).
- **One older export was lenient too:** D's pymc_fit (R-hat 3.8 written
  as REVIEW), exported before the PyMC-Marketing exporter moved to the
  shared checks.
- **The fix:** `health_rules.apply_standard` replaces each sampler check
  with the shared one and raises `status` to the worst of the engine's
  status and those checks. The engine's own status is kept as
  `engine_status`. The Meridian exporter calls it.
- **The other exporters:** hb and PyMC-Marketing already built their
  status from `sampler_checks`. Robyn has no MCMC, so it is unchanged.

The explanation goes in `status_standard`, not `health.notes`: notes
record parts of an export that failed, and the Meridian fit test asserts
there are none. A first version appended it to `notes`. The full suite
passed (that test is `-m meridian`), but the cloud run would have failed.

*Updated 2026-12-23, v0.12.2.* Robyn's exports now also use
`health.notes`, to list selected values near an end of their search range.
I chose the notes because every screen that shows a model's health already
prints them. Like the others, they change no check, status or grade.

`export_common.regrade_status` re-graded the four lenient exports in place,
without refitting, and wrote a `health.regraded` note to each.
`model_health` already applied the standard on load, so no verdict
changed. Only the stored status did, so readers of `status` were misled
before.

Business C's meridian_before is still lenient. Its data is frozen, so
there is a strict xfail on it.

Checks are matched by name: `apply_standard`, the loader's
`model_health` and grading's per-check record each key them that way.
So two checks with one name in a health result lose one of them. The
undefined-R-hat FAIL (2026-12-11) was first named "Convergence", the
same as the finite R-hat check. When a fit had both, `apply_standard`
listed "Convergence PASS" under an overall FAIL (found in review). It
is now "Convergence (undefined R-hat)", and a test checks that names
are unique in the builders, in every committed export and after the
standard is applied.

hb had its own R-hat loop. It skipped every non-finite value and started
the maximum at 0.0, so a one-chain hb fit wrote `max_r_hat: 0.0` and
passed. A default value that is also a passing value hides a check that
never ran. Both engines now call one function
(`health_rules.rhat_summary`). It leaves `max_r_hat` out when no element
has a finite R-hat, and readers treat an absent `max_r_hat` on an MCMC
fit as a failure (`health_rules.rhat_status`), never as "not checked".
Older records keep their status because they always carry a finite
`max_r_hat`. A test reads every committed export and timing to confirm
it (2026-12-11).

## Prior ROI draws take the posterior's path

Prior ROI draws are only comparable with the posterior's if they're read
the same way. Each exporter samples the prior with no refit and sends
the draws through its own ROI code:

- **hb:** `pm.sample_prior_predictive` on the fit's graph, then `extract`
  and `MMMResults`, as one chain. hb's chain block assumes the fit's 4
  chains: 50 prior draws split 4 ways failed.
- **PyMC-Marketing:** `Incrementality(model=mmm, idata=…)` with the prior
  as the posterior group. It's the counterfactual the exporter uses.
- **Meridian:** `sample_prior`, then
  `incremental_outcome(use_posterior=False)`. The fit's own prior group
  is put back afterwards.

The tests feed the *posterior* through the same path and require the
committed export's draws back: hb exactly (`-m hb`), PyMC-Marketing
exactly. The re-exports reproduced every committed file and added only
`prior_roi`.

## Contraction has sampling noise

With 200 prior and 200 posterior draws, a bootstrap gives the log-scale
contraction an SD of 0.06–0.11. A value within about 0.1 of a level
boundary can land on either side:

- hb's D display (0.21) is C in 55% of resamples;
- D's social (0.37 and 0.34) is B in about 95%.

PyMC-Marketing's slightly negative values (posterior wider than the
prior) are this noise around zero: the data barely moved its prior on
those channels.

## Meridian wraps its priors

The first `roi_prior_lognormal` read only the outer distribution of
`prior_broadcast.roi_m`. In Meridian 2.2.2 the prior is wrapped:

- every prior sits in a `(_)BatchBroadcast`, and so does each component
  inside;
- a lift-test-calibrated `roi_m` is an `IndependentMultivariateDistribution`
  with one component per group of channels;
- the calibrated channel's component is a **Gamma**, not a LogNormal.

So no `roi_prior` was recorded. The bug showed only in the cloud
(`-m meridian`), since Meridian can't run here.

**The fix** (`meridian_prior_fix.patch`, from the cloud run):
- unwrap every BatchBroadcast layer;
- read each component in channel order;
- record LogNormal channels with `mu` and `sigma`, and any other family as
  `{"distribution": <family>}`.

For a non-LogNormal channel, the grader takes the prior's width from the
prior draws, as approved. Business D's and E's graded Meridian fits record
LogNormal for every channel. E's calibrated TV is a LogNormal converted
from the experiment, not Meridian's own lift calibration. So their
contraction uses σ. Meridian's own prior draws agree with σ's width
(2.96 against 2.98–3.11).

## A posterior wider than its prior

Round 2 (R5) adds the KB entry `posterior-wider-than-prior`. It fires when
a channel's contraction is below −0.2, and it is a note on the
identifiability component, not a cap. −0.2 is about twice the round 1
bootstrap SD, so draw noise like −0.03 doesn't fire it.

The case that prompted it is business E's Meridian CRM:
- contraction −0.44 (−0.37 calibrated);
- a 90% interval from 0.45 to 31.6, against a LogNormal(0.2, 0.9) prior
  whose 90% runs 0.28 to 5.37;
- a true direct ROI of 24.3.

The first definition also required the posterior median outside the
prior's 90%. It didn't fire on CRM: the 8.33 quoted was the posterior
**mean**. The median is 3.08, inside the prior's range. Read medians from
the draws, not the export's point ROI, which is a mean.

## Contraction needs 1,000 draws

The exports keep 200 draws. Round 1's contraction used those and 200
prior draws, which made it noisy. On business E's PyMC-Marketing, moving
to 1,000 draws of each changed:

| Channel | 200 draws | 1,000 draws |
|---|---|---|
| social | −0.04 | +0.14 |
| search | −0.09 | +0.06 |
| CRM | −0.18 | −0.04 |

Both widths moved: the prior's 90% log width by up to 0.3, the
posterior's by up to 0.3. So the exporters now write 1,000 prior and
1,000 posterior ROI draws in `prior_roi` (R4), through the same path as
the export's own draws. Checks show the posterior path reproduces each
export's 200 draws at the export's seed:
- hb: exactly;
- PyMC-Marketing: within 1e-9.

With fewer than 1,000 draws, contraction is not assessed. A grade that
holds in fewer than 80% of 1,000 bootstrap resamples is labelled
"borderline X/Y".

## The R3 pair rule flags nothing on D or E

R3 flags a collinear pair when either holds:
- its within-region correlation after carryover is at least 0.7 *and*
  `regions_cannot_separate`;
- `carryover_swap` fires on it.

On round 2's data neither holds for any pair:
- **`regions_cannot_separate` is false for every pair on both
  businesses.** It needs at least 90% of each channel's variation shared
  across regions, and business E's video channels share 0.68–0.71.
- **No graded model shows a carryover swap.** D's TV/OLV swap was in
  hb_fit, which isn't graded, not in hb_plan.

So no channel is capped by `collinear-channels-swap-a-brand-effect` in
round 2. Eight of business E's 17 pairs (the TV, OLV, streaming and
display group, and social with search and display) are at or above 0.7.
They would be flagged if the rule didn't also require
`regions_cannot_separate`. That was my decision, not one this analysis made.

## A summary that can't disagree with the data

`grades_summary.md` is `grades.summary_markdown(grades.json)`. The script
writes it from the JSON text it has just written, and the future grades
tool will return the same function's output. A test regenerates the
summary from the committed JSON and compares it with the committed file.

## One action per channel

*Superseded 2026-12-22 by [Next steps come from the answers](#next-steps-come-from-the-answers).*

A channel's grade can be held down by several binding reasons, each
with its own action. Listing them all made the "where to start" list
hard to read: business E's PMax had four, three of which ended in "or a
test". Every mapped action now ends in the same "or run a test", so a
test lifts every mapped cap. A channel gets:
- the mapped action, when all its binding reasons share it;
- "run a test", when they differ.

Reasons with no mapped action are named beside it rather than dropped,
so the list doesn't promise that the action alone lifts the grade.

## A tool that writes files

`grade_models` writes `grades.json` and `grades_summary.md`. Two risks:
- **Overwriting committed results.** A call on `data/business_d` would
  replace the committed grades, so by default the tool writes into a
  `grades_output/` folder inside the folder given. That folder is
  git-ignored at any depth, with a test using `git check-ignore`. The
  committed files are replaced only when the caller passes the dataset
  folder as `out_dir`. The script writes them through the same
  `write_grades`.
- **Leaking local paths** into the answer or the files. Paths are made
  relative to the folder given, with `../` when outside it. A test scans
  the answer and both files for the temporary folder, the repository, the
  home folder and any drive letter.

*2026-12-20, v0.12.1:* the `../` rule was wrong for the answer. The
bundled sample's grades go to rapid-mmm's user data folder, so the answer
named them as `../../..` chains up from the installed package, a path no
one can follow. The files keep relative paths (committed files carry no
local paths); the answer names a file outside the folder given in full.
Its test grades a copy of business D into a folder beside it.

The no-truth test runs the tool on a copy of business D's grading inputs
without `truth.json`. Any read of a file named like a truth file is also
refused, so the test fails both when the tool needs the file and when it
merely opens it. Apart from the paths, the copy's output equals the
committed files.

## Switch-off intervals cover the direct truth more often than the switch-off truth

*2026-12-10, v0.10.0.* The exports' ROI is switch-off ROI, so coverage
against the true switch-off ROI looked like the like-for-like check.
`validate_grades.py` now reports it beside the direct figure (criterion 2
still reads direct coverage; no threshold changed). On D and E's 51
healthy C/D results:

- against the true direct ROI: 36 of 51 covered (71%);
- against the true switch-off ROI: 23 of 51 (45%); D 6 of 21, E 17 of 30.
  17 intervals sit below the switch-off truth, 11 above.
- 14 results cover direct but not switch-off (D's influencer, OLV and
  social; E's OLV, OOH and streaming video), 1 the reverse (D's audio).

**Why:** a model with a smooth baseline absorbs part of the slow brand
effect, so its "switch-off" ROI mostly measures the shorter-term part,
near direct ROI (see
[judge a short-term model against the direct part](datasets.md#judge-a-short-term-model-against-the-direct-part)).
A definition label doesn't say which truth an estimate tracks: report
coverage against both, with the reason, and don't call either one like
for like without checking. Business E's TV sits above even the
switch-off truth, so its comparison holds on either.

## Grading crashed on exports from before the per-chain block

*2026-12-13, v0.12.* `carryover_swap` read `model_info` as if every
export had `chains`. Business C's exports predate that block, so
`grade_models` crashed with a TypeError. It now treats a missing block as
"not assessed". A test grades an export with no `chains`, and it failed
against the old line.

## Grading checks the models read the same data

*2026-12-13, v0.12.* Agreement pools the models, so it only means
something on one data file. `grade_models` didn't check fingerprints
(the v0.11 gap), so business D's grades pooled a Meridian fit on a
preprocessed file. It now refuses models fitted on different data, the
same way `compare_models` does. A checked derivation counts as the same
data. A recorded preprocessing is graded without an agreement component
and named.

~~Leaving a model out can raise its own grades. Agreement then becomes
"not assessed", so it no longer caps the model. On business D, Meridian
11C's social ROI and curve grades rise from C to B. Whether a left-out
model's grade should be held at its pooled level is a rules question, and
I haven't changed the rules.~~ *Superseded 2026-12-13 by* the next section:
a check that can't be done now caps a grade instead of lifting it.

## A check that can't be done never raises a grade

*2026-12-13, v0.12.* Leaving D's Meridian 11C out of agreement made its
agreement "not assessed". Under the old rules, a not-assessed agreement
capped at B, while a measured C capped lower. So Meridian's social ROI
and curve grades rose from C to B: missing evidence had graded better
than weak evidence. The approved rule: a component or check that isn't
assessed caps the grade where weak measured evidence would, and says
"<check> not assessed: <why>".

- Agreement goes to C.
- Convergence goes to C (Robyn's own cap already did this).
- A prior part that can't be assessed caps identifiability at C.
- An unmeasured on-air share or within-region CV makes the data part C.
- The predictive check, never assessed yet, goes to C.
- Experiment backing stays at B, the level of a flagged but consistent
  readout.

`tests/test_grades.py` checks every combination of the other components
and caps: a not-assessed check never grades better than the same check
measured as poor.

The first version deleted the looser caps' reasons when a stricter one
applied. Before that, the looser reasons stayed in "set by", so a C row
could read "no experiment backing", a B cap. Now the deciding cap is the
main reason and the rest are listed as "also limited by". Nothing true is
dropped, and no B cap reads as the grade. The two terms live in one place
(`grades.SET_BY_LABEL`, `grades.ALSO_LABEL`) and the grade tool, report
and dashboard all use them; a test per surface checks the exact words.

On D and E, no grade changes. Every unit was already C or D, and
Meridian's social stays C, as recorded. The committed grades.json and
grades_summary.md are historical and aren't regenerated. The tests compare
a fresh grading with them through `tests/grade_changes.py`. It allows
changes to "set by", "what would raise it" and D's agreement components
only, requires the changes the notes name, and fails on any change to a
grade.

## The report speaks client wording

*2026-12-14, v0.12.* The report goes to the people who own the budget,
so a deep dive no longer says "Set by: identifiability, model agreement,
prior knowledge". It gives one sentence per reason from
`grades.CLIENT_WORDS`, under "What limits this grade:" and "Also holding
it back:". The grade tool, grades.json and the dashboard keep "set by"
and "also limited by", because analysts read them.

- A reason with no sentence stops the report build with an error that
  names it. A slide never falls back to the analyst term.
- `test_no_analyst_term_reaches_a_client_slide` bans kb, ESS, R-hat,
  "not assessed", "holdout export", "held-back", "Set by:" and "Also
  limited by:" on every slide of the four committed reports. A17 and A19
  may name R-hat, because they explain it.
- Ban a label with its colon. The first run caught A19's "Grades are set
  by fixed rules", which is plain English, not the label.
- The sentences are about four times longer than the old labels. The
  deep dive lays them out in flow, so the regions block moves down: on
  business E's longest (6 lines), the region tiles end at y = 655 of
  900 and the bottom panels start at 706.

## A missing grade is "not graded", never a letter

*2026-12-14, v0.12.* A run file without a `grades` key gave every channel
the default grade C. Sample A's deck and business C's showed C chips,
"likely" claims, moves graded C, and tests "used in the grades" that no
grade used (sweep HIGH 23–25, 28, 32). The default is now "–"
(`report.rules.NOT_GRADED`), and the slides say the channels aren't
graded. A post-pass in `business.build` adds the "–" note to each slide
that draws the chip, so no slide shows it unexplained.

- Not D: D says the evidence was looked at and isn't decision-grade. An
  ungraded channel hasn't been looked at.
- A grades file for other models stops the report
  (`report.data.check_grades_match`). Showing the deck as ungraded
  instead would hide a mistake in the run file. The test points a run at
  a grades file with one export swapped and expects the refusal.
- Grades files give export paths two ways: D's and E's from the
  repository root, C's from its own folder. The check reads both, and
  falls back to the folder name beside the grades file, because the
  tests copy business E's folder elsewhere.
- Business C's 2026-12-13 run file is committed on `main`, so it wasn't
  given grades: run records aren't rewritten. The graded run is a new
  file, `report_2026-12-14.json`, and `workspace.json` points to it. The
  12-13 file stays as the ungraded case in the snapshots
  (`business_c_history`).
- The client-term test now bans "run", "draws", "agreement rule", file
  names and hashes. It caught the model comparison's data note, which
  gave the Meridian input's file name and hash.
- An empty grade text let a deep dive's next heading start inside the
  chip: the layout advanced by the text's height, not the chip's. The
  layout test checks the heading starts below both, on a graded and an
  ungraded run, with real, empty and one-line grade text.

## A single estimate never stands in for a range

*2026-12-14, v0.12.* Sweep HIGH 22, 26, 27, 29, 31 and 35 were one
pattern: a claim made on less than it says.

- `m.roi_ci or [m.roi, m.roi]` made a point estimate its own 90% range,
  so "pays back" and "Media drives revenue" could rest on single
  estimates. A point can't confirm a range claim, but a point on the
  other side is still evidence against it, so it counts against and
  never for (`Facts.all_above`, `all_below`). The test makes every model
  point-only with estimates of 10 per $1, well clear of breakeven: the
  old code said "pays back".
- In the pooled scenario ranges one point is one draw with an engine's
  whole weight, so a single estimate pulled the 5% and 95% points in.
  On 1–100 plus a point at 50.5 the range went from 5–95 to 10–90.
- Robyn's draws are its candidate models (learnings: engines), so every
  slide that calls a range "90%" and shows Robyn's says what its range
  is. The test checks each such slide says it exactly when Robyn is in
  the deck.
- "undefined R-hat fails" sat beside Robyn's "undefined" cell while its
  status was REVIEW. Robyn has no sampler: "not applicable".
- The data note was written only for a check that passed, so the slide
  was silent exactly when the data didn't check out. The caveat
  "confirms the direction" was written whatever the range, beside a
  headline saying the test can't tell its effect from zero.
- No committed run has a model without draws, so the business C, its
  earlier run and sample A snapshots change only in Robyn's notes and
  R-hat cell; D and E don't change.

## A health check that can't be done is "not assessed"

v0.12, from the "missing equals fine" sweep. Seven places turned a
missing diagnostic into a pass:

- `sampler_checks` left out an R-hat, divergence or ESS check when the
  export didn't carry its number. PyMC-Marketing and Meridian never
  compute bulk ESS, so their ESS check never ran.
- `apply_standard` started a block with no status of its own at PASS.
- PyMC-Marketing's exporter wrote "All checks passed." when R-hat and
  divergences had raised (`max(..., default="PASS")`).
- Grading counted a model with no diagnostics as healthy, so it entered
  the agreement pool.
- The report averaged an UNKNOWN-health model into every number.
- Robyn's export said "converged on every objective" for an empty
  convergence list, and "within 0%" for a lift row without MAPE.LIFT.

Now each missing piece is a check with `"assessed": False` and status
REVIEW, worded "<check> not assessed: <why>". REVIEW is the health
version of the grading rule: a check that can't be done caps and never
raises. Exporters mark MCMC blocks with `mcmc`, so a block whose sampler
numbers all failed is still judged, while Robyn and ARIMA blocks are
not. "Unknown" health (nothing to judge) is out of every pool. Grading
caps its grades at D with "the model's health is unknown", and the
report leaves it out and names it on A17.

With only that rule, no new PyMC-Marketing or Meridian fit could pass:
neither exporter computed bulk ESS. Both now compute it from the
posterior they already have, with hb's rule (`health_rules.ess_summary`,
minimum bulk ESS over every element). PyMC-Marketing uses its free
parameters; Meridian uses every posterior variable, and also computes
R-hat when `get_rhat` gives none. On a synthetic posterior (4 chains of
1,000 draws), independent draws pass the ESS and R-hat checks and a
random walk per chain fails them. Meridian's part ran here only on that
synthetic posterior: it needs a cloud check (`-m meridian`) before a fit
relies on it.

Fail-once: all eleven new tests fail on main's code. Existing tests
changed for the new rule. No threshold, seed or criterion changed:

- The healthy fixture in `test_health.py` gains ESS, divergences and
  draws. The one-check tests pick the assessed check.
- The real Meridian 2.2.2 block (from before divergences and ESS were
  exported) now gives 7 warnings, not 5.
- The committed-export test checks a file's stored status against the
  numbers it stores, and the read path against every check.
- `grade_changes.py` allows change 4: `health.unknown` and the
  not-assessed ESS check, with no status or verdict moving.
- Sample A's report snapshot was re-recorded. Only A17 changes:
  `pymc_sample`'s row and the headline.
- `test_models.py::test_describe`: `pymc_sample` reads "Usable with
  caution", not "Healthy".
- `test_evidence.py::test_not_beating_the_benchmark_warns_and_downgrades`
  completes `pymc_sample`'s health block in the test, so the downgrade
  still starts from Healthy.
- `test_pymc_fit.py::test_health_is_exported_with_holdout` (a real fit)
  expects the "Effective sample size" check, assessed, with a positive
  `min_ess_bulk`. Status of every committed export, old
code against new: only `data/pymc_sample` changes, PASS to REVIEW, with
reasons naming the missing ESS and the missing draw count.

## A blocking data finding caps every grade

v0.12, from the messy-data runs. When `diagnose_data` finds a blocking
problem in the structure of the data (dates not a week apart, repeated
region-weeks, missing region-weeks, under a year of history, bad values,
a channel that never spends), it marks every later check "not
applicable": no identifiability, collinearity or confounding numbers.
Grading read the empty checks as nothing found. No channel was flagged
for lacking spend levels, so no curve grade stepped down, and no
data-based knowledge-base cap fired.

I graded business C's four exports against a diagnosis config pointing
at each of `scripts/make_messy_data.py`'s blocking files (seed 20261214,
generated in a scratch folder). Headline (ROI, curve) per channel:

| Data | TV | Search | Social |
|---|---|---|---|
| clean `weekly.csv` | D, D | C, D | C, C |
| duplicate_dates | D, D | C, C | C, C |
| missing_weeks | D, D | C, C | C, C |
| short_history | D, D | C, C | C, C |

Search's curve grade rose from D to C in all four models on all three
files. Now any check with status "block" caps every grade at D, with
"the data check blocks: <findings>" as the reason that sets it.
`grades.json` lists the findings (`data_blocked`), `grades_summary.md`
lists them before the grades, and identifiability notes that its data part wasn't
measured. The cap is D, not C: C is the not-assessed cap and would still
let the curve grade rise. The decision is in DECISIONS.md.

`data_blocked` is written only when there are findings. No committed
diagnosis blocks, so no committed `grades.json` or summary changes.

Fail-once: the three messy-file cases fail on main's code (search's
curve is C; TV is already D but has no blocking reason), and the unit
test fails because `grade_channel` has no `data_blocked` argument. No
existing test changed.

The blocked cap first had no mapped action, so "what would raise it"
could read "run a test; not mapped: the data check blocks". A test can't
lift a grade the data check blocks, so the action is now "fix the data
and refit the models". When a channel's actions merge, it beats a test,
the action that otherwise lifts every cap. On the three messy files every
channel's action, and the whole raise ranking, reads it. Fail-once: on
the earlier code the merged action was "run a test".

## A check that can't run is listed

v0.12, from the sweep. The KB entry "a prior can't override strong
confounded evidence" compares a converted-prior fit's ROI with the ROI
of the uncalibrated fit it was converted from (`grading.model_entries`).
When a calibrated export was graded without that fit (no
`uncalibrated` in the manifest or the tool call), the check didn't run
and the grade said nothing about it.

It is now listed in the KB component's notes for each converted
channel: `prior-cant-override-confounded-evidence`, "not assessed:
graded without the uncalibrated fit …", with no cap, as
`calibration-unknown` is listed. Every committed manifest pairs its
converted export (business E's `meridian_calibrated` with
`meridian_fit`), so no committed grade changes.

Open: whether a check that can't run should also cap, as a not-assessed
component does. If the check had run and fired, it would cap at D.
`tests/test_grading_unpaired_calibration.py` fails without the note
and checks that a paired export lists nothing.

Settled 2026-12-15: it caps, under the not-assessed rule. The check is
about the prior, so it caps where identifiability's prior part does when
that can't be assessed: C (`NOT_ASSESSED_CAP["prior_check"]`). The
reason is "prior check not assessed: graded without the uncalibrated
fit …". The note stays, because it names the KB entry. D, the level the
check gives when it runs and fires, was not used: the not-assessed rule
caps where weak measured evidence would, not where the worst finding
would. The rule doesn't apply to a paired export. Business E's unpaired
`meridian_calibrated` TV was D already, so the cap appears there under
"also limited by". Fail-once: with only the constant added to the earlier
code, the cap test finds no reason (`[]`).

## The diagnosis data must be the models' data

v0.12 audit, item 35. Grading reads `diagnose_data` on the diagnosis
config's CSV and puts its checks (spend levels, pairs, blocking findings)
beside the models' results. It checked that the models were fitted on
the same data as each other, but never that the diagnosis CSV was that
data: pointing the config at another file, or another version of it,
graded the models on that file's checks.

`grading.check_diagnosis_data` now runs before any grade. A model matches
when the diagnosis CSV is the file it read, the source of its checked
derivation (business C's Meridian, fitted on `meridian_weekly.csv`
derived from `weekly.csv`), or the source of its checked preprocessing
(business D's 11C). A mismatch stops grading with the three-part message
the report uses. A model whose export records no data fingerprint can't
be matched: it is graded, and named under `not_assessed` as
`diagnosis_data_match` (the key appears only then, so the committed
grades files are unchanged). C, D and E all match.

Test change: `test_a_blocking_data_finding_caps_every_grade_at_d_and_says_why`
grades business C's models with the diagnosis config on messy versions
of its data, which the new check refuses. The models stand in for
models fitted on the messy files, so that test now turns the check off
(monkeypatch); it tests the cap, and the refusal has its own test.

Item 36, the registry: grading read tests only from `experiments/` two
levels above the diagnosis config, so tests anywhere else read as "no
experiment on the channel". `grading.experiments_folder` now takes the
folder given (`grade_models(experiments=...)`), else `MMM_EXPERIMENTS`,
else that default, and passes it to `diagnose_data` too. A folder given
that doesn't exist stops grading. With none found, each channel keeps
"no experiment on the channel" and `not_assessed["experiments"]` says
where grading looked. Test change: `tests/grade_changes.py` declares
this as change 5 (business D has no registry; E has one). The server's
`grade_models` tool doesn't pass the new argument yet (B's file).

Tests: `tests/test_grading_diagnosis_data.py`. On the earlier code (no
check), the mismatch test doesn't raise and the no-fingerprint test
finds nothing; the business D test passes on both, guarding against a
false refusal of a checked preprocessing.

## The predictive check reads a holdout interval

*2026-12-15, v0.12.* `grading.py` said no export carried a holdout
predictive interval, so the posterior predictive check was never
assessed and capped every channel at C, on every business: A or B was
unreachable.

Each exporter now writes each held-out week's 90% interval of the
national outcome, from draws that include the model's own observation
noise. The noise is drawn per draw and per geo, then summed over geos
within each draw:

- **hb:** the model's mean at every posterior draw plus Normal(0, σ_g ×
  the geo's mean revenue), the likelihood hb fits (`obs` on revenue over
  the geo mean). Every draw, not the 200 exported ones: a 5% tail of 200
  rests on about 10. Its own random stream (`[seed, 1]`), so no other
  number in the export moves.

A failure while computing a band leaves the point predictions in place,
with a health note, and grading reads "no interval". A missing or
non-finite bound is "no interval" too, never a missed week. A band whose
length differs from the dates stops the export (it would misalign
weeks).

Still open from the review: hb's in-sample WMAPE counts masked
region-weeks (business D's anomalies), which makes its 1.5× rule a little
more lenient than Meridian's; a backtest is checked for engine and data
file but not for the same config (an uncalibrated refit could stand in
for a calibrated fit); Meridian's band covers every geo-week, about 1 GB
at D's size, before the holdout weeks are kept.
- **PyMC-Marketing:** the posterior-predictive draws it already sampled
  for the point prediction (`sample_posterior_predictive`, seeded), kept
  instead of averaged.
- **Meridian 2.2.2:** it has no predictive sampling (its likelihood node
  `y` is pinned to the data), and `expected_vs_actual_data`'s interval is
  for the expected outcome, with no noise. The noise is added from its
  likelihood, Normal(μ, σ) on the scaled KPI (KPI ÷ population − mean) ÷
  stdev: in KPI units, sd σ_g × stdev × population_g, times revenue per
  KPI for revenue. σ is per geo or shared (`unique_sigma_for_each_geo`).
  Read from Meridian's v2.2.2 source; not yet run on a real fit (no AVX2
  here), so it needs the cloud check before a backtest relies on it.

Grading applies the approved rule as written: coverage (`coverage_check`)
and holdout WMAPE against the same fit's training-week WMAPE
(`wmape_check`, national). The interval comes from the export's own
holdout or from its `backtest` export, named in `grading.json`; a
backtest that isn't the same engine on the same data file stops grading.

**Regrading C, D and E changed no grade.** None of the 11 graded fits was
fitted with a holdout, so each still reads "not assessed: the export has
no holdout". The intervals matter once each graded fit has its 13-week
backtest refit (design/backtesting.md). Even then a headline rises above
C only where every healthy model on the channel passes, Meridian's
included, and no other cap applies.

Tests: `tests/test_predictive_check.py` (all 12 fail on the earlier
code). The leakage tests in `test_hb_fit.py` and `test_pymc_fit.py` also
require the interval not to move when the held-out outcomes change.

## Two amendments, and a safeguard read before applying them

*2026-12-15, v0.12.* Amendment A lets holdout WMAPE pass at 5% as well
as at 1.5× in-sample; Amendment B keeps "disagree" for ranges that don't
overlap at all or medians of opposite sign, and calls a partial overlap
under 50% "inconclusive". Both were written into the plan before any
regrade. Before applying them, the rule was: if any grade rises where the
truth lies outside the model's range, stop.

To see the amendments' own effect, I graded the same exports with the
code before and after. The committed grade files weren't a fair baseline:
D's and E's were already out of date with the code (they're regenerated
in their own commit). C's search and social fell to D. E's TV agreement
part rose from C to B, with the truth outside all three ranges, but the
grade stayed C, set by identifiability and the knowledge base: a part can
rise without the grade rising, and the safeguard reads the grade.

The sign rule has to come before the "too uncertain" rule: an ROI below
zero always counts as too uncertain, so the other order makes opposite
signs unreachable. That order also turns non-overlapping vague ranges into
"disagree" (business C).

## One rule for where the registry is

*2026-12-20, v0.12.1.* 0.12 moved the bundled sample's registry out of the
installed package (`registry.registry_dir`, used by `design_experiment`,
`analyze_experiment`, `list_experiments` and calibration). Grading kept its
own rule, `experiments/` two levels above the diagnosis config, which on
the installed sample is inside the package. So a test analysed and
registered on the sample never counted in its grades. Worse, `grade_models`
checks its output folder against `registry_dir()` before grading, and that
call moves any records left in the package to the user folder: grading
then read the emptied package folder. Both readers now use `registry_dir`,
and a test plants a record in a copy of the installed sample's package
folder to check it is moved and then graded.

The same review found that grading read `rec["lift"]` on every record,
outside its error handling. A planned test (`register_as`) has no lift
until it is analysed, so grading stopped with a `KeyError` whenever the
planned test was in the registry it read. A record with no result is now
left out of the grades and named (`not_graded_yet`). The tool-response
generator had called `grade_models` before registering its planned test to
avoid the crash; it now calls it after, so the docs show the note.

The rule: when a location has a function, every reader calls it; and a
function that moves files as a side effect is a reason to check the order
of calls, not only the paths.

Tests: `tests/test_grading_registry.py` (four of its five fail on 0.12.0's
code; the fifth checks the note is absent when nothing is planned).

## A second view of a grade is built from the rule's own output

*2026-12-20, v0.12.1.* The four questions
([grades_framework.md](../design/grades_framework.md)) explain a grade
again, so they could drift from it: a condition copied into a second
place changes in one and not the other. No condition is copied: each
answer is built from what `grade_channel` already returned. That means the
component levels, the knowledge entries behind the kb level (each assigned
to one question in `grades.ENTRY_QUESTION`), and every cap reason in
`set_by` and `also_limited_by` (each assigned to one question and level in
`grades.CAP_QUESTION`). A reason or entry with no question stops grading,
and `answer_questions` raises when the lowest answer isn't the grade.

The review found one copy left: each cap's level. A looser cap in
`also_limited_by` with a drifted level would show the wrong letter for its
question while the grade stayed right. The not-assessed levels now come
from `NOT_ASSESSED_CAP`. A test turns on each cap alone, with every
component at A, and checks that `cap_question` gives `grade_channel`'s own
grade (a level changed by hand fails it). It also found an exclusion
ceiling that left "None needed." as the next step of a B grade, and a data
answer that named the correlated channels but not a 9.7% within-region
variation, which the evidence printed as "10%" beside a 10% rule. Both are
fixed and tested.

Business E's online video read "None: an experiment readout measures more
than the test" beside "no experiment on the channel". Its only test had
been set aside (excluded from calibration, with a written reason), and a
knowledge entry still fired on that test's readout. When every test on a
channel was set aside by a person and none counts, the test answer now
reads "Set aside". A planned test, a factorial or a creative swap (set
aside by the registry's own rule) keeps the ordinary answer. The letter is
the one the rules give, so no grade changes. E's search and social read
the same way; TV keeps "None", because its test counts.

My first version copied the record's written reason into the answer. The
review caught that E's reasons cite the answer key ("the generator's true
lift … test_truth.json") and a person's name, which then reached the grade
tool's answer 31 times. The register already settled this (export notes
aren't client text): the answer is now written from the record's facts
(its id, and whether its 90% range includes zero), the words that set the
letter stay beside it, and a test scans every committed grades file for
"truth", "true lift" and the name.

Proof that nothing moved: on main, a fresh grading equalled every
committed grades.json exactly, so I saved every letter as
`tests/fixtures/grades_before_questions.json` and the test holds fresh
grades to it. After regenerating, each file minus the new keys equals
main's file field for field, and each summary equals main's outside the
new section. The files aren't all written the same way: business C's
grades come from `grade_models` (paths relative to its own folder,
dataset `business_c`), and D, E and F from `scripts/grade_businesses.py`
(paths from the repository root). The first time, I regenerated C with the
script, and the check flagged five path differences. Regenerate each file
the way it was written, and diff with the new keys removed before trusting
"only additions".

The rule: when a second view explains a decision, build it from the
deciding function's output and check that the two agree on every
committed case. Don't restate the conditions.

## Prior sensitivity: probes need their own folder and the gate off

0.12.1 item 3 ([design](../design/prior_sensitivity_threshold.md)) refits
each hb and PyMC-Marketing fit three times, each time loosening one prior.
Three things came up before any result was read.

- **The prior gate stops a probe.** Doubling hb's ROI σ on business F puts
  media's prior share at 3%–137% of revenue (90%). With F's
  `"prior_gate": true` carried over, the ROI refit would never run, and
  the check would be "not assessed" by construction. The refits run with
  the gate off. The export still writes `prior_check.json`, so the gate
  is on record.
- **An export registers itself.** `register_export` adds every export
  folder to the `models.json` in its parent. A refit written beside
  `hb_fit` would have joined F's graded models. The refits live in
  `prior_sensitivity/<engine>_<prior>/`, and the `models.json` written
  there is git-ignored.
- **PyMC-Marketing's `_build` hands unknown `model_spec` keys to
  `MMM(...)`.** A new prior setting has to be popped there. The test
  builds the model and reads its `function_priors`, so a setting that was
  silently dropped would show.

The first refit came back at REVIEW (R-hat 1.013). The design said a
refit that "fails the convergence standard" isn't assessed, which doesn't
settle REVIEW. Before reading any move I decided on one rerun with
business C's tuning (tune 3000, `target_accept` 0.99), judged only if it
passes. Two of hb's three refits stayed at REVIEW after it.

A refit can also loosen nothing. A wider ROI prior means nothing to a fit
without the ROI-scaled effect prior, and hb's default carryover prior,
Beta(2, 2), already has a + b = 4. Business C's and D's hb configs set
neither, so their ROI and carryover refits would have been the original
fit again, and read as "the return holds". `refit_config` now refuses
those refits.

The acceptance check (online video flagged; TV, search and social not)
failed. No judged refit moved any channel by more than 7% of its range,
and the refit aimed most directly at online video's miss, hb's looser
carryover, is one of the two that didn't converge. As approved
beforehand, the check ships as a note (`CAPS_GRADE` off), and the capping
path stays tested with it switched on.

The wording names only what was judged. "The return holds when each
prior is loosened" was my first text for a channel where only one of
three refits counted: it now reads "when the saturation prior is
loosened; not assessed: …".

To show each new test failing, I undo one piece at a time in the
repository itself, run the test, and put the piece back. A patched copy of
`src/` elsewhere tests a copy, not the code. Check that no fit started
while a piece was undone: a refit imports the module when it starts.

## Next steps come from the answers

*Supersedes [One action per channel](#one-action-per-channel), 2026-12-22.*

Round 2 mapped each binding reason (`set_by`) to an action and merged
them into one; a reason with no mapped action was listed as "unmapped".
The four questions later gave every answer its own fix, and `next_step`
took the first weakest one. Two sources disagreed: business E's online
video said "Refit with the last weeks held out" in `next_step` and "run a
test" in `raise_grade`, though a test alone couldn't lift it (the holdout
check and the data held it at C too).

Now `grades.weakest_fixes(questions)` is the one list: every weakest
answer's fix, in question order, each once, with fixing blocked data
first. `next_step` is its first item and `raise_grade` is
`{"action": first, "also_needed": rest}`, both computed after the
exclusion ceiling. Every reason holding the grade has a fix, so nothing
is "unmapped". The report's plan (which channel to test next, which need
spend variation or off-peak flights) reads each step's kind from
`grades.fix_routes`, not words of its own; a channel goes under spend
variation or flights only when no test is needed for it anyway. That
moved D's and E's roadmap and executive summary (D's spend-variation list
grew from display to TV, paid search, audio and display; E's second test
became TV), and no grade letter changed (checked over every model,
headline and answer).

Review found two test-only fixes the kinds missed (the starting-assumption
fix and "Rerun the test with a clean design"), which would have dropped a
channel from the next test. Every fix grading can write is now in
`FIX_ROUTES` or in `FIXES_WITHOUT_ROUTE`, and a test collects them from
the constants and `grading.component_words` (it fails with `FIX_PRIOR`
left out). A channel whose test on record can't count is planned as "a
new" test (E's TV). The dashboard's "to raise it" text holds whole fix
sentences now, so it is relabelled like every page text and loses its
closing stop (the page adds one; it had read "..").

## A refit on the same data isn't the graded model

0.12.1's first check matched grades to loaded models by data fingerprint,
so a refit with other priors or another seed reused the old grades. Grades
now record each export's `fit_identity` (its config's hash and its data),
and `grade_limits.grades_check` refuses when the grades and the loaded
export both record one and the config hashes differ. Business C, D and E's
exports were fitted before v0.12 and record none, so the data fingerprint
alone decides for them, as before. A test planted the strict version (a
missing record counts as a refit) and the fallback test failed, then the
piece went back. A refit with the same config and seed still reads as the
same fit; Meridian isn't seed-reproducible on CPU, so its refits can differ
without the hash showing it.

## Agreement needs two engines

*2026-12-23, v0.12.2.* The check compared healthy models, and never asked
whether they were different engines. I listed business F's hb fit twice:
its ranges agreed with themselves, and all four channels went from C to B.
Two fits of one engine share its priors, its baseline and its curve shape,
so they can be wrong together.

`grades.engine_family` reads the engine from `model_info.engine`, without
the version. Per channel, `grading.grade_dataset` asks for a verdict only
when two families have a healthy model with that channel. Otherwise the
agreement is "not assessed", which caps at C as any check that couldn't be
done does. `ONE_ENGINE_CEILING` (B) is a second limit above it.

Counting engines at the door wasn't enough. With PyMC-Marketing added to
the two hb fits, `channel_verdict` still counted models, so hb outvoted it:
a disagreement (D) read as one model standing apart (C). An outlier now
needs two engine families among the models that agree against it. The first
ceiling test couldn't fail either, since the stricter C hid the B; the one
that replaced it loosens the C first.

The words matter as much as the cap. With hb alone, 23 slides showed a
grade and 8 of them said there was one model. The label now goes in the
footer that every slide draws, so no slide can be missed.

## A test that can't contradict can't confirm

*2026-12-24, v0.12.2.* The experiment rule asked one question: does the
90% interval of measured minus predicted exclude zero? If not, a validated
test gave A. A noisy test never excludes anything, so it always gave A. On
business F, the 8-week TV pause the design tool proposes (standard error
735,303, expected loss 1,087,962) would have given A whether it measured
the expected loss or no lift.

- The measured lift's own interval must now exclude zero, on the side the
  model predicts (`grades.lift_is_clear`). Otherwise the test gives B, as no
  test does, and is skipped when another test on the channel can be read.
- Two more gaps kept good tests out. The readout check read one treated
  region only, and needed `lift.pct`, which `analyze_experiment` doesn't
  record. A test from the repository's own design and analysis tools
  therefore read "not applicable" and could never give A or D.
- Nothing showed either gap, because no committed channel had a validated
  test. `tests/test_test_precision.py` now takes a record like
  `analyze_experiment`'s from the registry to the grade.

## One error for every answer about a test

*2026-12-24, v0.12.2.* The code review of the rule above found that a test
could still give A when its own record said its range includes zero, and D
on a range too narrow for its few regions.

- **One error.** Confirming and contradicting used the method's standard
  error; calibration used `registry.calibration_se`, which adds the spread
  between places and weeks. Both now use the second. On each side of the
  estimate the range is the wider of that one and the record's own
  (`grades.measured_range`): PyFixest's comes from a t distribution, and
  with 6 regions it is 2.015 standard errors a side, not 1.645.
- **A fault is a list, not a refusal.** Meridian's converted prior refuses
  a test whose sign differs from the model's. Had "calibration refused it"
  stopped a test from counting, the strongest contradictions would have
  vanished. The four faults are named in `grading.TEST_FAULTS`, and a test
  holds the refused-because-it-disagrees case at D.
- **A test that says nothing isn't in anyone's way.** One that can't count,
  or is too imprecise, never lowers a channel another test confirms; nor
  does the flag on its readout (the knowledge entry caps at C by itself, so
  it is skipped too).
- **Quoted figures come from a committed script.** The first version quoted
  an error of 949,530 and flag rates from runs outside the repository. The
  error couldn't be reproduced. `scripts/test_precision_checks.py` writes
  the ones quoted now, and a test compares the documents with it.
- **Measure on the records the package writes.** The first flag rates used
  records with no pre-period (15% of 20-week, 6-region windows flagged).
  `analyze_experiment` always writes one, of 26 weeks, and with it the
  same windows are flagged 31% of the time.
- **Follow a new state to every reader.** The grades stopped counting a
  faulted test, but the report's experiments slide fell back to it as "the
  latest test" and said it showed sales fell, in the wrong currency.

## Advice must be able to lift the cap

One engine holds a grade at C whatever a test finds, but its step still
ended "or run a test", from when a test was thought to lift every cap. On
business F with hb alone the report then recommended a test for a grade it
couldn't raise.

- **Fixing the sentence wasn't enough.** With no test to name, the summary
  still said "test first" and the roadmap "A second channel test": fallback
  words written for reports where a test is always the way up. My first
  test read four slides and missed that "Which channels deserve more
  budget?" had lost its path. It now reads every slide, with the sentences
  that may mention a test listed by name.
- **A D hides the step.** A channel lists only its weakest answers' steps,
  so at D the second engine isn't among them. `grades.needs_second_engine`
  reads the agreement answer too.
- **Show the number that decided.** A test kept from contradicting the
  model only by its recorded range was shown with its smaller error, on
  which the reader would conclude the opposite of the grade.
