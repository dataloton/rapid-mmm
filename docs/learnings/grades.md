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

Decision (2026-12-10, Youssef):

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

`export_common.regrade_status` re-graded the four lenient exports in place,
without refitting, and wrote a `health.regraded` note to each.
`model_health` already applied the standard on load, so no verdict
changed. Only the stored status did, so readers of `status` were misled
before.

Business C's meridian_before is still lenient. Its data is frozen, so
there is a strict xfail on it.
