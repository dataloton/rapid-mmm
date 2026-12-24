# Evidence grades: data/business_f

Graded 2026-12-24 01:03:42 UTC.

Rules: docs/fitting_plans/phase3_evidence.md (approved 2026-12-10; round 2 decisions 2026-12-10). Grades never read the truth.

## Headline per channel

The lowest grade over the models that pass health (hb_fit, pymc_fit).

| Channel | ROI grade | Curve grade | Set by | What would raise it |
|---|---|---|---|---|
| tv | B | B | no experiment backing | Run a geo test on tv. |
| olv | B | B | no experiment backing | Run a geo test on olv. |
| search | B | B | no experiment backing | Run a geo test on search. |
| social | B | B | agreement; no experiment backing | A geo test settles which is closer. Also needed: Run a geo test on social. |

"borderline X/Y": the grade is X but holds in fewer than 80% of 1,000 bootstrap resamples of the contraction; Y is the most frequent alternative.

## Four questions per channel

Each channel's grade is its weakest answer: A Confident, B Likely, C Unclear, D Unreliable. Buying limits are a percent of the channel's current spend, per quarter (defaults).

### tv

| Question | Answer | What we found | Evidence | Fix |
|---|---|---|---|---|
| Did the model pass its checks? | Passed: the sampler settled | The sampler settled. | hb_fit: R-hat 1.009; no divergent draws; holdout: 10 of 12 weeks covered; holdout WMAPE 0.013 against in-sample 0.009 (limit 1.5x, or 5%); the priors put media at 4% to 25% of the outcome; pymc_fit: R-hat 1.007; no divergent draws; holdout: 10 of 12 weeks covered; holdout WMAPE 0.014 against in-sample 0.008 (limit 1.5x, or 5%); the priors put media at 4% to 25% of the outcome. | None needed. |
| Can the data separate this channel? | Clear: its spend varies enough to measure | Its spend varies enough to measure. | On air every week; spend varies 59% within a region; the data narrowed the starting range by 98%. | None needed. |
| Do the models agree? | Agree: the models' ranges agree | The models' ranges agree. | ROI intervals overlap by 78% of the narrower one (at least 50%): hb_fit 2.55–2.73 against pymc_fit 2.59–2.77. | None needed. |
| Has a test confirmed it? | None: no test on record | No test on record. | No experiment on the channel. | Run a geo test on tv. |

**Grade: B, Likely.** Next step: Run a geo test on tv. Act, in steps. Up to 15% of the channel's current spend per quarter (default).

### olv

| Question | Answer | What we found | Evidence | Fix |
|---|---|---|---|---|
| Did the model pass its checks? | Passed: the sampler settled | The sampler settled. | hb_fit: R-hat 1.009; no divergent draws; holdout: 10 of 12 weeks covered; holdout WMAPE 0.013 against in-sample 0.009 (limit 1.5x, or 5%); the priors put media at 4% to 25% of the outcome; pymc_fit: R-hat 1.007; no divergent draws; holdout: 10 of 12 weeks covered; holdout WMAPE 0.014 against in-sample 0.008 (limit 1.5x, or 5%); the priors put media at 4% to 25% of the outcome. | None needed. |
| Can the data separate this channel? | Clear: its spend varies enough to measure | Its spend varies enough to measure. | On air every week; spend varies 63% within a region; the data narrowed the starting range by 94%. | None needed. |
| Do the models agree? | Agree: the models' ranges agree | The models' ranges agree. | ROI intervals overlap by 82% of the narrower one (at least 50%): hb_fit 1.53–1.88 against pymc_fit 1.46–1.81. | None needed. |
| Has a test confirmed it? | None: no test on record | No test on record. | No experiment on the channel. | Run a geo test on olv. |

**Grade: B, Likely.** Next step: Run a geo test on olv. Act, in steps. Up to 15% of the channel's current spend per quarter (default).

### search

| Question | Answer | What we found | Evidence | Fix |
|---|---|---|---|---|
| Did the model pass its checks? | Passed: the sampler settled | The sampler settled. | hb_fit: R-hat 1.009; no divergent draws; holdout: 10 of 12 weeks covered; holdout WMAPE 0.013 against in-sample 0.009 (limit 1.5x, or 5%); the priors put media at 4% to 25% of the outcome; pymc_fit: R-hat 1.007; no divergent draws; holdout: 10 of 12 weeks covered; holdout WMAPE 0.014 against in-sample 0.008 (limit 1.5x, or 5%); the priors put media at 4% to 25% of the outcome. | None needed. |
| Can the data separate this channel? | Clear: its spend varies enough to measure | Its spend varies enough to measure. | hb_fit: On air every week; spend varies 73% within a region; the data narrowed the starting range by 90%; pymc_fit: On air every week; spend varies 73% within a region; the data narrowed the starting range by 91%. | None needed. |
| Do the models agree? | Agree: the models' ranges agree | The models' ranges agree. | ROI intervals overlap by 71% of the narrower one (at least 50%): hb_fit 3.01–4.05 against pymc_fit 2.76–3.62. | None needed. |
| Has a test confirmed it? | None: no test on record | No test on record. | No experiment on the channel. | Run a geo test on search. |

**Grade: B, Likely.** Next step: Run a geo test on search. Act, in steps. Up to 15% of the channel's current spend per quarter (default).

### social

| Question | Answer | What we found | Evidence | Fix |
|---|---|---|---|---|
| Did the model pass its checks? | Passed: the sampler settled | The sampler settled. | hb_fit: R-hat 1.009; no divergent draws; holdout: 10 of 12 weeks covered; holdout WMAPE 0.013 against in-sample 0.009 (limit 1.5x, or 5%); the priors put media at 4% to 25% of the outcome; pymc_fit: R-hat 1.007; no divergent draws; holdout: 10 of 12 weeks covered; holdout WMAPE 0.014 against in-sample 0.008 (limit 1.5x, or 5%); the priors put media at 4% to 25% of the outcome. | None needed. |
| Can the data separate this channel? | Clear: its spend varies enough to measure | Its spend varies enough to measure. | hb_fit: On air every week; spend varies 62% within a region; the data narrowed the starting range by 92%; pymc_fit: On air every week; spend varies 62% within a region; the data narrowed the starting range by 93%. | None needed. |
| Do the models agree? | Mixed: ranges overlap 42% | Ranges overlap 42%. | ROI intervals overlap by 42% of the narrower one (less than 50%): hb_fit 1.27–1.63 against pymc_fit 1.48–1.86. | A geo test settles which is closer. |
| Has a test confirmed it? | None: no test on record | No test on record. | No experiment on the channel. | Run a geo test on social. |

**Grade: B, Likely.** Next step: A geo test settles which is closer. Act, in steps. Up to 15% of the channel's current spend per quarter (default).

## Where to start

Channels by share of media spend, largest first.

1. **tv** (45% of spend, grade B): Run a geo test on tv.
2. **search** (19% of spend, grade B): Run a geo test on search.
3. **social** (18% of spend, grade B): A geo test settles which is closer. Also needed: Run a geo test on social.
4. **olv** (17% of spend, grade B): Run a geo test on olv.

## Not assessed

- prior sensitivity: hb_fit: the refit loosening the ROI prior stayed at REVIEW after a rerun with more tuning (R-hat 1.016); the refit loosening the carryover prior stayed at REVIEW after a rerun with more tuning (R-hat 1.013)
- converged but wrong: no registry record usable as a reference (go-darks measure the experiment, not switch-off ROI; the others are excluded from calibration or absent)
- experiments: no experiments folder found (looked in data/business_f/experiments)
