# Evidence grades: business_c

Rules: docs/fitting_plans/phase3_evidence.md (approved 2026-12-10; round 2 decisions 2026-12-10). Grades never read the truth.

## Headline per channel

The lowest grade over the models that pass health (meridian, pymc, robyn, hb).

| Channel | ROI grade | Curve grade | Set by | What would raise it |
|---|---|---|---|---|
| tv | D | D | agreement (also limited by: Robyn; no experiment backing; predictive check not assessed: the export has no holdout) | run a test |
| search | C | D | Robyn; agreement; identifiability; predictive check not assessed: the export has no holdout (also limited by: no experiment backing) | run a test; not mapped: identifiability's data part, predictive check not assessed: the export has no holdout, Robyn |
| social | C | C | Robyn; agreement; identifiability; predictive check not assessed: the export has no holdout (also limited by: no experiment backing) | run a test; not mapped: identifiability's data part, predictive check not assessed: the export has no holdout, Robyn |

"borderline X/Y": the grade is X but holds in fewer than 80% of 1,000 bootstrap resamples of the contraction; Y is the most frequent alternative.

## Where to start

Channels by share of media spend, largest first.

1. **tv** (37% of spend, grade D): run a test
2. **search** (35% of spend, grade C): run a test; not mapped: identifiability's data part, predictive check not assessed: the export has no holdout, Robyn
3. **social** (29% of spend, grade C): run a test; not mapped: identifiability's data part, predictive check not assessed: the export has no holdout, Robyn

## Not assessed

- prior contraction: meridian, pymc, robyn
- prior contraction reason: {'meridian': 'no prior ROI draws in this export', 'pymc': 'no prior ROI draws in this export', 'robyn': 'Robyn has no prior'}
- prior sensitivity: not run
- predictive check: hb, meridian, pymc, robyn
- priors imply absurd media share: prior_check.json is not committed for any fit
- converged but wrong: no registry record usable as a reference (go-darks measure the experiment, not switch-off ROI; the others are excluded from calibration or absent)
