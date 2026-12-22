# Evidence grades: business_c

Rules: docs/fitting_plans/phase3_evidence.md (approved 2026-12-10; round 2 decisions 2026-12-10). Grades never read the truth.

## Headline per channel

The lowest grade over the models that pass health (meridian, pymc, robyn, hb).

| Channel | ROI grade | Curve grade | Set by | What would raise it |
|---|---|---|---|---|
| tv | D | D | agreement (also limited by: Robyn; no experiment backing; predictive check not assessed: the export has no holdout) | A geo test settles which is closer. |
| search | D | D | agreement (also limited by: Robyn; no experiment backing; predictive check not assessed: the export has no holdout) | A geo test settles which is closer. |
| social | D | D | agreement (also limited by: Robyn; no experiment backing; predictive check not assessed: the export has no holdout) | A geo test settles which is closer. |

"borderline X/Y": the grade is X but holds in fewer than 80% of 1,000 bootstrap resamples of the contraction; Y is the most frequent alternative.

## Four questions per channel

Each channel's grade is its weakest answer: A Confident, B Likely, C Unclear, D Unreliable. Buying limits are a percent of the channel's current spend, per quarter (defaults).

### tv

| Question | Answer | What we found | Evidence | Fix |
|---|---|---|---|---|
| Did the model pass its checks? | Review: the holdout check wasn't run: the export has no holdout; Robyn has no posterior | The holdout check wasn't run: the export has no holdout; Robyn has no posterior. | meridian: R-hat 1.024; 20 divergent draws; holdout: not assessed: the export has no holdout; pymc: R-hat 1.014; 13 divergent draws; holdout: not assessed: the export has no holdout; robyn: Robyn reports no sampler diagnostics; holdout: not assessed: the export has no holdout; hb: R-hat 1.018; 1 divergent draw; holdout: not assessed: the export has no holdout. | Refit with the last weeks held out (a backtest). Fit a Bayesian engine for ranges. |
| Can the data separate this channel? | Blurred: how far the data narrowed the starting range wasn't checked | How far the data narrowed the starting range wasn't checked. | meridian: On air in 43% of weeks; spend varies 10% within a region; narrowing not measured (no prior ROI draws in this export); too few spend levels to trace the curve, so the curve grade is one step lower; pymc: On air in 43% of weeks; spend varies 10% within a region; narrowing not measured (no prior ROI draws in this export); too few spend levels to trace the curve, so the curve grade is one step lower; robyn: On air in 43% of weeks; spend varies 10% within a region; narrowing not measured (Robyn has no prior); too few spend levels to trace the curve, so the curve grade is one step lower; hb: On air in 43% of weeks; spend varies 10% within a region; the data narrowed the starting range by 91%; too few spend levels to trace the curve, so the curve grade is one step lower. | Re-export the model with its prior draws, so the narrowing can be measured. |
| Do the models agree? | Disagree: the models disagree | The models disagree. | Two models' ROI intervals don't overlap: meridian 1.05–1.69 against pymc 0.92–1.18 against robyn 0.65–0.78 against hb 1.04–1.33. | A geo test settles which is closer. |
| Has a test confirmed it? | None: no test on record | No test on record. | No experiment on the channel. | Run a geo test on tv. |

**Grade: D, Unreliable.** Next step: A geo test settles which is closer. Don't use this model's figure for budget; fix the model or data first. Up to 0% of the channel's current spend per quarter (default).

### search

| Question | Answer | What we found | Evidence | Fix |
|---|---|---|---|---|
| Did the model pass its checks? | Review: the holdout check wasn't run: the export has no holdout; Robyn has no posterior | The holdout check wasn't run: the export has no holdout; Robyn has no posterior. | meridian: R-hat 1.024; 20 divergent draws; holdout: not assessed: the export has no holdout; pymc: R-hat 1.014; 13 divergent draws; holdout: not assessed: the export has no holdout; robyn: Robyn reports no sampler diagnostics; holdout: not assessed: the export has no holdout; hb: R-hat 1.018; 1 divergent draw; holdout: not assessed: the export has no holdout. | Refit with the last weeks held out (a backtest). Fit a Bayesian engine for ranges. |
| Can the data separate this channel? | Blurred: how far the data narrowed the starting range wasn't checked | How far the data narrowed the starting range wasn't checked. | meridian: On air every week; spend varies 13% within a region; narrowing not measured (no prior ROI draws in this export); too few spend levels to trace the curve, so the curve grade is one step lower; pymc: On air every week; spend varies 13% within a region; narrowing not measured (no prior ROI draws in this export); too few spend levels to trace the curve, so the curve grade is one step lower; robyn: On air every week; spend varies 13% within a region; narrowing not measured (Robyn has no prior); too few spend levels to trace the curve, so the curve grade is one step lower; hb: On air every week; spend varies 13% within a region; the data narrowed the starting range by 25%; too few spend levels to trace the curve, so the curve grade is one step lower. | Re-export the model with its prior draws, so the narrowing can be measured. |
| Do the models agree? | Disagree: the models disagree | The models disagree. | Two models' ROI intervals don't overlap: meridian 7.06–12.84 against pymc 1.74–24.51 against robyn 0.53–0.59 against hb 0.16–3.47. | A geo test settles which is closer. |
| Has a test confirmed it? | None: no test on record | No test on record. | No experiment on the channel. | Run a geo test on search. |

**Grade: D, Unreliable.** Next step: A geo test settles which is closer. Don't use this model's figure for budget; fix the model or data first. Up to 0% of the channel's current spend per quarter (default).

### social

| Question | Answer | What we found | Evidence | Fix |
|---|---|---|---|---|
| Did the model pass its checks? | Review: the holdout check wasn't run: the export has no holdout; Robyn has no posterior | The holdout check wasn't run: the export has no holdout; Robyn has no posterior. | meridian: R-hat 1.024; 20 divergent draws; holdout: not assessed: the export has no holdout; pymc: R-hat 1.014; 13 divergent draws; holdout: not assessed: the export has no holdout; robyn: Robyn reports no sampler diagnostics; holdout: not assessed: the export has no holdout; hb: R-hat 1.018; 1 divergent draw; holdout: not assessed: the export has no holdout. | Refit with the last weeks held out (a backtest). Fit a Bayesian engine for ranges. |
| Can the data separate this channel? | Blurred: how far the data narrowed the starting range wasn't checked | How far the data narrowed the starting range wasn't checked. | meridian: On air every week; spend varies 23% within a region; narrowing not measured (no prior ROI draws in this export); pymc: On air every week; spend varies 23% within a region; narrowing not measured (no prior ROI draws in this export); robyn: On air every week; spend varies 23% within a region; narrowing not measured (Robyn has no prior); hb: On air every week; spend varies 23% within a region; the data narrowed the starting range by 33%. | Re-export the model with its prior draws, so the narrowing can be measured. |
| Do the models agree? | Disagree: the models disagree | The models disagree. | Two models' ROI intervals don't overlap: meridian 0.38–7.35 against pymc 1.24–13.64 against robyn 0.51–0.59 against hb 0.19–3.48. | A geo test settles which is closer. |
| Has a test confirmed it? | None: no test on record | No test on record. | No experiment on the channel. | Run a geo test on social. |

**Grade: D, Unreliable.** Next step: A geo test settles which is closer. Don't use this model's figure for budget; fix the model or data first. Up to 0% of the channel's current spend per quarter (default).

## Where to start

Channels by share of media spend, largest first.

1. **tv** (37% of spend, grade D): A geo test settles which is closer.
2. **search** (35% of spend, grade D): A geo test settles which is closer.
3. **social** (29% of spend, grade D): A geo test settles which is closer.

## Not assessed

- prior contraction: meridian, pymc, robyn
- prior contraction reason: {'meridian': 'no prior ROI draws in this export', 'pymc': 'no prior ROI draws in this export', 'robyn': 'Robyn has no prior'}
- prior sensitivity: not run
- predictive check: hb, meridian, pymc, robyn
- priors imply absurd media share: prior_check.json is not committed for any fit
- converged but wrong: no registry record usable as a reference (go-darks measure the experiment, not switch-off ROI; the others are excluded from calibration or absent)
- experiments: no experiments folder found (looked in data/business_c/experiments)
