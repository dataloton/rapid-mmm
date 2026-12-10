# Evidence grades: data/business_e

Rules: docs/fitting_plans/phase3_evidence.md (approved 2026-12-10; round 2 decisions 2026-12-10). Grades never read the truth.

## Headline per channel

The lowest grade over the models that pass health (hb_fit, pymc_fit, meridian_fit).

| Channel | ROI grade | Curve grade | Set by | What would raise it |
|---|---|---|---|---|
| tv | D | D | agreement | run a test |
| olv | C | C | agreement; identifiability; kb | more spend variation, or a test; run a test; run flights in off-peak weeks, or test |
| streaming_video | C | C | agreement; identifiability; kb | run a test; run flights in off-peak weeks, or test |
| social | C | C | a shared blind spot; agreement; identifiability; kb | more spend variation, or a test; run a test; add a demand proxy, or run a test |
| search | borderline C/D | borderline C/D | agreement; identifiability; kb | more spend variation, or a test; run a test |
| pmax | borderline C/D | borderline C/D | a shared blind spot; agreement; identifiability; kb | more spend variation, or a test; run a test; run flights in off-peak weeks, or test; add a demand proxy, or run a test |
| display_programmatic | C | C | agreement; identifiability; kb | run a test; run flights in off-peak weeks, or test; more spend variation, or a test |
| radio_print | C | C | kb | run flights in off-peak weeks, or test |
| ooh_dooh | C | C | agreement; identifiability | run a test |
| crm | D | D | identifiability | more spend variation, or a test |

"borderline X/Y": the grade is X but holds in fewer than 80% of 1,000 bootstrap resamples of the contraction; Y is the most frequent alternative.

## Where to start

Channels by share of media spend, largest first.

1. **streaming_video** (20% of spend, grade C): run a test; run flights in off-peak weeks, or test
2. **tv** (14% of spend, grade D): run a test
3. **pmax** (13% of spend, grade C): more spend variation, or a test; run a test; run flights in off-peak weeks, or test; add a demand proxy, or run a test
4. **display_programmatic** (11% of spend, grade C): run a test; run flights in off-peak weeks, or test; more spend variation, or a test
5. **search** (10% of spend, grade C): more spend variation, or a test; run a test
6. **social** (9% of spend, grade C): more spend variation, or a test; run a test; add a demand proxy, or run a test
7. **ooh_dooh** (9% of spend, grade C): run a test
8. **olv** (8% of spend, grade C): more spend variation, or a test; run a test; run flights in off-peak weeks, or test
9. **radio_print** (4% of spend, grade C): run flights in off-peak weeks, or test
10. **crm** (2% of spend, grade D): more spend variation, or a test

## Models left out of the headline (failed health)

- **meridian_calibrated**: FAIL on the shared convergence standard (Max R-hat is 1.057 (gamma_c): above 1.05, so the chains did not converge; the results are unreliable). The engine's own summary: Passed: No major quality issues were identified.

## Not assessed

- prior contraction: meridian_calibrated, meridian_fit
- prior contraction reason: {'meridian_fit': 'contraction needs 1,000 draws; the export has 200 posterior draws (re-export it)', 'meridian_calibrated': 'contraction needs 1,000 draws; the export has 200 posterior draws (re-export it)'}
- prior sensitivity: not run
- predictive check: hb_fit, meridian_calibrated, meridian_fit, pymc_fit
- priors imply absurd media share: prior_check.json is not committed for any fit
- converged but wrong: no registry record usable as a reference (go-darks measure the experiment, not switch-off ROI; the others are excluded from calibration or absent)
