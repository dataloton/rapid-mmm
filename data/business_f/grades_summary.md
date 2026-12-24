# Evidence grades: data/business_f

Graded 2026-12-24 00:57:42 UTC.

Rules: docs/fitting_plans/phase3_evidence.md (approved 2026-12-10; round 2 decisions 2026-12-10). Grades never read the truth.

## Headline per channel

The lowest grade over the models that pass health (hb_fit, pymc_fit, meridian_fit).

| Channel | ROI grade | Curve grade | Set by | What would raise it |
|---|---|---|---|---|
| tv | B | B | agreement; convergence; no experiment backing | Refit with longer sampling. Also needed: A geo test settles which is closer. Run a geo test on tv. |
| olv | B | B | convergence; no experiment backing | Refit with longer sampling. Also needed: Run a geo test on olv. |
| search | C | C | agreement (also limited by: no experiment backing) | A geo test settles which is closer. |
| social | B | B | agreement; convergence; no experiment backing | Refit with longer sampling. Also needed: A geo test settles which is closer. Run a geo test on social. |

"borderline X/Y": the grade is X but holds in fewer than 80% of 1,000 bootstrap resamples of the contraction; Y is the most frequent alternative.

## Four questions per channel

Each channel's grade is its weakest answer: A Confident, B Likely, C Unclear, D Unreliable. Buying limits are a percent of the channel's current spend, per quarter (defaults).

### tv

| Question | Answer | What we found | Evidence | Fix |
|---|---|---|---|---|
| Did the model pass its checks? | Review: the sampler needs review | The sampler needs review. | hb_fit: R-hat 1.009; no divergent draws; holdout: 10 of 12 weeks covered; holdout WMAPE 0.013 against in-sample 0.009 (limit 1.5x, or 5%); the priors put media at 4% to 25% of the outcome; pymc_fit: R-hat 1.007; no divergent draws; holdout: 10 of 12 weeks covered; holdout WMAPE 0.014 against in-sample 0.008 (limit 1.5x, or 5%); the priors put media at 4% to 25% of the outcome; meridian_fit: R-hat 1.009; 12 divergent draws; holdout: 11 of 12 weeks covered; holdout WMAPE 0.012 against in-sample 0.008 (limit 1.5x, or 5%) (labelled holdout: Not a clean holdout. Train-only KPI scaling applied: no held-out revenue in the KPI scaling. Meridian's total-KPI prior inputs still use every week.). | Refit with longer sampling. |
| Can the data separate this channel? | Clear: its spend varies enough to measure | Its spend varies enough to measure. | On air every week; spend varies 59% within a region; the data narrowed the starting range by 98%. | None needed. |
| Do the models agree? | Mixed: ranges overlap 5% | Ranges overlap 5%. | ROI intervals overlap by 5% of the narrower one (less than 50%): hb_fit 2.55–2.73 against pymc_fit 2.59–2.77 against meridian_fit 2.72–2.93. | A geo test settles which is closer. |
| Has a test confirmed it? | None: no test on record | No test on record. | No experiment on the channel. | Run a geo test on tv. |

**Grade: B, Likely.** Next step: Refit with longer sampling. Act, in steps. Up to 15% of the channel's current spend per quarter (default).

### olv

| Question | Answer | What we found | Evidence | Fix |
|---|---|---|---|---|
| Did the model pass its checks? | Review: the sampler needs review | The sampler needs review. | hb_fit: R-hat 1.009; no divergent draws; holdout: 10 of 12 weeks covered; holdout WMAPE 0.013 against in-sample 0.009 (limit 1.5x, or 5%); the priors put media at 4% to 25% of the outcome; pymc_fit: R-hat 1.007; no divergent draws; holdout: 10 of 12 weeks covered; holdout WMAPE 0.014 against in-sample 0.008 (limit 1.5x, or 5%); the priors put media at 4% to 25% of the outcome; meridian_fit: R-hat 1.009; 12 divergent draws; holdout: 11 of 12 weeks covered; holdout WMAPE 0.012 against in-sample 0.008 (limit 1.5x, or 5%) (labelled holdout: Not a clean holdout. Train-only KPI scaling applied: no held-out revenue in the KPI scaling. Meridian's total-KPI prior inputs still use every week.). | Refit with longer sampling. |
| Can the data separate this channel? | Clear: its spend varies enough to measure | Its spend varies enough to measure. | hb_fit: On air every week; spend varies 63% within a region; the data narrowed the starting range by 94%; pymc_fit: On air every week; spend varies 63% within a region; the data narrowed the starting range by 94%; meridian_fit: On air every week; spend varies 63% within a region; the data narrowed the starting range by 93%. | None needed. |
| Do the models agree? | Agree: the models' ranges agree | The models' ranges agree. | ROI intervals overlap by 57% of the narrower one (at least 50%): hb_fit 1.53–1.88 against pymc_fit 1.46–1.81 against meridian_fit 1.61–1.99. | None needed. |
| Has a test confirmed it? | None: no test on record | No test on record. | No experiment on the channel. | Run a geo test on olv. |

**Grade: B, Likely.** Next step: Refit with longer sampling. Act, in steps. Up to 15% of the channel's current spend per quarter (default).

### search

| Question | Answer | What we found | Evidence | Fix |
|---|---|---|---|---|
| Did the model pass its checks? | Review: the sampler needs review | The sampler needs review. | hb_fit: R-hat 1.009; no divergent draws; holdout: 10 of 12 weeks covered; holdout WMAPE 0.013 against in-sample 0.009 (limit 1.5x, or 5%); the priors put media at 4% to 25% of the outcome; pymc_fit: R-hat 1.007; no divergent draws; holdout: 10 of 12 weeks covered; holdout WMAPE 0.014 against in-sample 0.008 (limit 1.5x, or 5%); the priors put media at 4% to 25% of the outcome; meridian_fit: R-hat 1.009; 12 divergent draws; holdout: 11 of 12 weeks covered; holdout WMAPE 0.012 against in-sample 0.008 (limit 1.5x, or 5%) (labelled holdout: Not a clean holdout. Train-only KPI scaling applied: no held-out revenue in the KPI scaling. Meridian's total-KPI prior inputs still use every week.). | Refit with longer sampling. |
| Can the data separate this channel? | Clear: its spend varies enough to measure | Its spend varies enough to measure. | hb_fit: On air every week; spend varies 73% within a region; the data narrowed the starting range by 90%; pymc_fit: On air every week; spend varies 73% within a region; the data narrowed the starting range by 91%; meridian_fit: On air every week; spend varies 73% within a region; the data narrowed the starting range by 85%. | None needed. |
| Do the models agree? | Mixed: one model is the outlier (meridian_fit) | One model is the outlier (meridian_fit). | Two models' ROI intervals don't overlap: hb_fit 3.01–4.05 against pymc_fit 2.76–3.62 against meridian_fit 4.21–6.42. | A geo test settles which is closer. |
| Has a test confirmed it? | None: no test on record | No test on record. | No experiment on the channel. | Run a geo test on search. |

**Grade: C, Unclear.** Next step: A geo test settles which is closer. Hold spend; run the fix before moving it. Up to 5% of the channel's current spend per quarter (default).

### social

| Question | Answer | What we found | Evidence | Fix |
|---|---|---|---|---|
| Did the model pass its checks? | Review: the sampler needs review | The sampler needs review. | hb_fit: R-hat 1.009; no divergent draws; holdout: 10 of 12 weeks covered; holdout WMAPE 0.013 against in-sample 0.009 (limit 1.5x, or 5%); the priors put media at 4% to 25% of the outcome; pymc_fit: R-hat 1.007; no divergent draws; holdout: 10 of 12 weeks covered; holdout WMAPE 0.014 against in-sample 0.008 (limit 1.5x, or 5%); the priors put media at 4% to 25% of the outcome; meridian_fit: R-hat 1.009; 12 divergent draws; holdout: 11 of 12 weeks covered; holdout WMAPE 0.012 against in-sample 0.008 (limit 1.5x, or 5%) (labelled holdout: Not a clean holdout. Train-only KPI scaling applied: no held-out revenue in the KPI scaling. Meridian's total-KPI prior inputs still use every week.). | Refit with longer sampling. |
| Can the data separate this channel? | Clear: its spend varies enough to measure | Its spend varies enough to measure. | hb_fit: On air every week; spend varies 62% within a region; the data narrowed the starting range by 92%; pymc_fit: On air every week; spend varies 62% within a region; the data narrowed the starting range by 93%; meridian_fit: On air every week; spend varies 62% within a region; the data narrowed the starting range by 91%. | None needed. |
| Do the models agree? | Mixed: ranges overlap 42% | Ranges overlap 42%. | ROI intervals overlap by 42% of the narrower one (less than 50%): hb_fit 1.27–1.63 against pymc_fit 1.48–1.86 against meridian_fit 1.35–1.73. | A geo test settles which is closer. |
| Has a test confirmed it? | None: no test on record | No test on record. | No experiment on the channel. | Run a geo test on social. |

**Grade: B, Likely.** Next step: Refit with longer sampling. Act, in steps. Up to 15% of the channel's current spend per quarter (default).

## Where to start

Channels by share of media spend, largest first.

1. **tv** (45% of spend, grade B): Refit with longer sampling. Also needed: A geo test settles which is closer. Run a geo test on tv.
2. **search** (19% of spend, grade C): A geo test settles which is closer.
3. **social** (18% of spend, grade B): Refit with longer sampling. Also needed: A geo test settles which is closer. Run a geo test on social.
4. **olv** (17% of spend, grade B): Refit with longer sampling. Also needed: Run a geo test on olv.

## Not assessed

- prior sensitivity: hb_fit: the refit loosening the ROI prior stayed at REVIEW after a rerun with more tuning (R-hat 1.016); the refit loosening the carryover prior stayed at REVIEW after a rerun with more tuning (R-hat 1.013); meridian_fit: not run
- priors imply absurd media share: no prior_check.json beside the export for meridian_fit (the hb and PyMC-Marketing exporters write it from 0.12.1; re-export to add it)
- converged but wrong: no registry record usable as a reference (go-darks measure the experiment, not switch-off ROI; the others are excluded from calibration or absent)
- experiments: no experiments folder found (looked in data/business_f/experiments)
