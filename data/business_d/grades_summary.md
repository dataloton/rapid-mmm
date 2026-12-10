# Evidence grades: data/business_d

Rules: docs/fitting_plans/phase3_evidence.md (approved 2026-12-10; round 2 decisions 2026-12-10). Grades never read the truth.

## Headline per channel

The lowest grade over the models that pass health (hb_plan, pymc_plan, meridian_plan_11c).

| Channel | ROI grade | Curve grade | Set by | What would raise it |
|---|---|---|---|---|
| tv | C | C | agreement; identifiability; kb | run a test; run flights in off-peak weeks, or test |
| olv | C | D | agreement; identifiability; kb | run a test; run flights in off-peak weeks, or test |
| search | C | C | a shared blind spot; identifiability; kb | add a demand proxy, or run a test |
| social | C | C | agreement | run a test |
| display | D | D | identifiability | more spend variation, or a test |
| audio | C | D | a shared blind spot; identifiability; kb | run flights in off-peak weeks, or test; add a demand proxy, or run a test |
| influencer | C | D | agreement; identifiability; kb | run a test; run flights in off-peak weeks, or test |

"borderline X/Y": the grade is X but holds in fewer than 80% of 1,000 bootstrap resamples of the contraction; Y is the most frequent alternative.

## Where to start

Channels by share of media spend, largest first.

1. **tv** (36% of spend, grade C): run a test; run flights in off-peak weeks, or test
2. **olv** (16% of spend, grade C): run a test; run flights in off-peak weeks, or test
3. **social** (16% of spend, grade C): run a test
4. **search** (14% of spend, grade C): add a demand proxy, or run a test
5. **audio** (9% of spend, grade C): run flights in off-peak weeks, or test; add a demand proxy, or run a test
6. **display** (8% of spend, grade D): more spend variation, or a test
7. **influencer** (2% of spend, grade C): run a test; run flights in off-peak weeks, or test

## Not assessed

- prior contraction: meridian_plan_11c
- prior contraction reason: {'meridian_plan_11c': 'contraction needs 1,000 draws; the export has 200 posterior draws (re-export it)'}
- prior sensitivity: not run
- predictive check: hb_plan, meridian_plan_11c, pymc_plan
- priors imply absurd media share: prior_check.json is not committed for any fit
- converged but wrong: no registry record usable as a reference (go-darks measure the experiment, not switch-off ROI; the others are excluded from calibration or absent)
