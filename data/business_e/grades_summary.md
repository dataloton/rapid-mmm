# Evidence grades: data/business_e

Rules: docs/fitting_plans/phase3_evidence.md (approved 2026-12-10; round 2 decisions 2026-12-10). Grades never read the truth.

## Headline per channel

The lowest grade over the models that pass health (hb_fit, pymc_likelihood, meridian_fit).

| Channel | ROI grade | Curve grade | Set by | What would raise it |
|---|---|---|---|---|
| tv | C | C | identifiability; kb; predictive check not assessed: the export has no holdout | run flights in off-peak weeks, or run a test; not mapped: identifiability's data part, predictive check not assessed: the export has no holdout |
| olv | C | C | agreement; identifiability; kb; predictive check not assessed: the export has no holdout (also limited by: no experiment backing) | run a test; not mapped: predictive check not assessed: the export has no holdout, identifiability's data part |
| streaming_video | C | C | agreement; identifiability; kb; predictive check not assessed: the export has no holdout (also limited by: no experiment backing) | run a test; not mapped: identifiability's data part, predictive check not assessed: the export has no holdout |
| social | D | D | identifiability (also limited by: a shared blind spot; no experiment backing; predictive check not assessed: the export has no holdout) | more spend variation, or run a test |
| search | D | D | identifiability (also limited by: no experiment backing; predictive check not assessed: the export has no holdout) | more spend variation, or run a test |
| pmax | D | D | identifiability (also limited by: a shared blind spot; no experiment backing; predictive check not assessed: the export has no holdout) | more spend variation, or run a test |
| display_programmatic | C | C | agreement; identifiability; kb; predictive check not assessed: the export has no holdout (also limited by: no experiment backing) | run a test; not mapped: identifiability's data part, predictive check not assessed: the export has no holdout |
| radio_print | C | C | kb; predictive check not assessed: the export has no holdout (also limited by: no experiment backing) | run flights in off-peak weeks, or run a test; not mapped: predictive check not assessed: the export has no holdout |
| ooh_dooh | C | C | agreement; identifiability; predictive check not assessed: the export has no holdout (also limited by: no experiment backing) | run a test; not mapped: identifiability's data part, predictive check not assessed: the export has no holdout |
| crm | D | D | identifiability (also limited by: a shared blind spot; no experiment backing; predictive check not assessed: the export has no holdout) | more spend variation, or run a test |

"borderline X/Y": the grade is X but holds in fewer than 80% of 1,000 bootstrap resamples of the contraction; Y is the most frequent alternative.

## Where to start

Channels by share of media spend, largest first.

1. **streaming_video** (20% of spend, grade C): run a test; not mapped: identifiability's data part, predictive check not assessed: the export has no holdout
2. **tv** (14% of spend, grade C): run flights in off-peak weeks, or run a test; not mapped: identifiability's data part, predictive check not assessed: the export has no holdout
3. **pmax** (13% of spend, grade D): more spend variation, or run a test
4. **display_programmatic** (11% of spend, grade C): run a test; not mapped: identifiability's data part, predictive check not assessed: the export has no holdout
5. **search** (10% of spend, grade D): more spend variation, or run a test
6. **social** (9% of spend, grade D): more spend variation, or run a test
7. **ooh_dooh** (9% of spend, grade C): run a test; not mapped: identifiability's data part, predictive check not assessed: the export has no holdout
8. **olv** (8% of spend, grade C): run a test; not mapped: predictive check not assessed: the export has no holdout, identifiability's data part
9. **radio_print** (4% of spend, grade C): run flights in off-peak weeks, or run a test; not mapped: predictive check not assessed: the export has no holdout
10. **crm** (2% of spend, grade D): more spend variation, or run a test

## Models left out of the headline (failed health)

- **meridian_calibrated**: FAIL on the shared convergence standard (Max R-hat is 1.057 (gamma_c): above 1.05, so the chains did not converge; the results are unreliable). The engine's own summary: Passed: No major quality issues were identified.

## Not assessed

- prior sensitivity: not run
- predictive check: hb_fit, meridian_calibrated, meridian_fit, pymc_likelihood
- priors imply absurd media share: prior_check.json is not committed for any fit
- converged but wrong: no registry record usable as a reference (go-darks measure the experiment, not switch-off ROI; the others are excluded from calibration or absent)
