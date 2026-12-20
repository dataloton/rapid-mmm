# Evidence grades: data/business_f

Rules: docs/fitting_plans/phase3_evidence.md (approved 2026-12-10; round 2 decisions 2026-12-10). Grades never read the truth.

## Headline per channel

The lowest grade over the models that pass health (hb_fit, pymc_fit).

| Channel | ROI grade | Curve grade | Set by | What would raise it |
|---|---|---|---|---|
| tv | B | B | no experiment backing | run a test |
| olv | B | B | no experiment backing | run a test |
| search | B | B | no experiment backing | run a test |
| social | B | B | agreement; no experiment backing | run a test; not mapped: agreement |

"borderline X/Y": the grade is X but holds in fewer than 80% of 1,000 bootstrap resamples of the contraction; Y is the most frequent alternative.

## Where to start

Channels by share of media spend, largest first.

1. **tv** (45% of spend, grade B): run a test
2. **search** (19% of spend, grade B): run a test
3. **social** (18% of spend, grade B): run a test; not mapped: agreement
4. **olv** (17% of spend, grade B): run a test

## Not assessed

- prior sensitivity: not run
- priors imply absurd media share: prior_check.json is not committed for any fit
- converged but wrong: no registry record usable as a reference (go-darks measure the experiment, not switch-off ROI; the others are excluded from calibration or absent)
- experiments: no experiments folder found (looked in data/business_f/experiments)
