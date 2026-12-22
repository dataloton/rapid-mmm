# Evidence grades: data/business_e

Rules: docs/fitting_plans/phase3_evidence.md (approved 2026-12-10; round 2 decisions 2026-12-10). Grades never read the truth.

## Headline per channel

The lowest grade over the models that pass health (hb_fit, pymc_likelihood, meridian_fit).

| Channel | ROI grade | Curve grade | Set by | What would raise it |
|---|---|---|---|---|
| tv | C | C | identifiability; kb; predictive check not assessed: the export has no holdout | Refit with the last weeks held out (a backtest). Also needed: Vary its spend more (by region or over time), or run a test. Run flights in off-peak weeks, or run a test. Check the test's design, then rerun it. |
| olv | C | C | agreement; identifiability; kb; predictive check not assessed: the export has no holdout (also limited by: no experiment backing) | Refit with the last weeks held out (a backtest). Also needed: Vary its spend more (by region or over time), or run a test. Run flights in off-peak weeks, or run a test. A geo test settles which is closer. Settle the set-aside test (re-read or rerun it), or run a new geo test on olv. |
| streaming_video | C | C | agreement; identifiability; kb; predictive check not assessed: the export has no holdout (also limited by: no experiment backing) | Refit with the last weeks held out (a backtest). Also needed: Vary its spend more (by region or over time), or run a test. Run flights in off-peak weeks, or run a test. A geo test settles which is closer. |
| social | D | D | identifiability (also limited by: a shared blind spot; no experiment backing; predictive check not assessed: the export has no holdout) | Vary its spend more (by region or over time), or run a test. |
| search | D | D | identifiability (also limited by: no experiment backing; predictive check not assessed: the export has no holdout) | Vary its spend more (by region or over time), or run a test. |
| pmax | D | D | identifiability (also limited by: a shared blind spot; no experiment backing; predictive check not assessed: the export has no holdout) | Vary its spend more (by region or over time), or run a test. |
| display_programmatic | C | C | agreement; identifiability; kb; predictive check not assessed: the export has no holdout (also limited by: no experiment backing) | Refit with the last weeks held out (a backtest). Also needed: Vary its spend more (by region or over time), or run a test. Run flights in off-peak weeks, or run a test. A geo test settles which is closer. |
| radio_print | C | C | kb; predictive check not assessed: the export has no holdout (also limited by: no experiment backing) | Refit with the last weeks held out (a backtest). Also needed: Run flights in off-peak weeks, or run a test. |
| ooh_dooh | C | C | agreement; identifiability; predictive check not assessed: the export has no holdout (also limited by: no experiment backing) | Refit with the last weeks held out (a backtest). Also needed: Vary its spend more (by region or over time), or run a test. A geo test settles which is closer. |
| crm | D | D | identifiability (also limited by: a shared blind spot; no experiment backing; predictive check not assessed: the export has no holdout) | Vary its spend more (by region or over time), or run a test. |

"borderline X/Y": the grade is X but holds in fewer than 80% of 1,000 bootstrap resamples of the contraction; Y is the most frequent alternative.

## Four questions per channel

Each channel's grade is its weakest answer: A Confident, B Likely, C Unclear, D Unreliable. Buying limits are a percent of the channel's current spend, per quarter (defaults).

### tv

| Question | Answer | What we found | Evidence | Fix |
|---|---|---|---|---|
| Did the model pass its checks? | Review: the holdout check wasn't run: the export has no holdout | The holdout check wasn't run: the export has no holdout. | hb_fit: R-hat 1.015; no divergent draws; holdout: not assessed: the export has no holdout; pymc_likelihood: R-hat 1.0103; no divergent draws; holdout: not assessed: the export has no holdout; meridian_fit: R-hat 1.038; 10 divergent draws; holdout: not assessed: the export has no holdout. | Refit with the last weeks held out (a backtest). |
| Can the data separate this channel? | Blurred: its spend moves with display_programmatic, olv, ooh_dooh, social, streaming_video; flighted channels run in high-sales weeks | Its spend moves with display_programmatic, olv, ooh_dooh, social, streaming_video; flighted channels run in high-sales weeks. | hb_fit: On air in 47% of weeks; spend varies 57% within a region; moves with display_programmatic, olv, ooh_dooh, social, streaming_video; the data narrowed the starting range by 87%; pymc_likelihood: On air in 47% of weeks; spend varies 57% within a region; moves with display_programmatic, olv, ooh_dooh, social, streaming_video; the data narrowed the starting range by 79%; meridian_fit: On air in 47% of weeks; spend varies 57% within a region; moves with display_programmatic, olv, ooh_dooh, social, streaming_video; the data narrowed the starting range by 87%. | Vary its spend more (by region or over time), or run a test. Run flights in off-peak weeks, or run a test. |
| Do the models agree? | Mixed: ranges overlap 20% | Ranges overlap 20%. | ROI intervals overlap by 20% of the narrower one (less than 50%): hb_fit 5.08–7.40 against pymc_likelihood 3.57–7.52 against meridian_fit 6.93–9.56. | A geo test settles which is closer. |
| Has a test confirmed it? | None: an experiment readout measures more than the test | An experiment readout measures more than the test. | hb_fit: Test e-tv-go-dark-atlantic: measured −177,364 (se 100,597), the model predicted −264,065 to −178,383; pymc_likelihood: Test e-tv-go-dark-atlantic: measured −177,364 (se 100,597), the model predicted −298,129 to −145,320; meridian_fit: Test e-tv-go-dark-atlantic: measured −177,364 (se 100,597), the model predicted −335,897 to −247,534. | Check the test's design, then rerun it. |

**Grade: C, Unclear.** Next step: Refit with the last weeks held out (a backtest). Hold spend; run the fix before moving it. Up to 5% of the channel's current spend per quarter (default).

### olv

| Question | Answer | What we found | Evidence | Fix |
|---|---|---|---|---|
| Did the model pass its checks? | Review: the holdout check wasn't run: the export has no holdout | The holdout check wasn't run: the export has no holdout. | hb_fit: R-hat 1.015; no divergent draws; holdout: not assessed: the export has no holdout; pymc_likelihood: R-hat 1.0103; no divergent draws; holdout: not assessed: the export has no holdout; meridian_fit: R-hat 1.038; 10 divergent draws; holdout: not assessed: the export has no holdout. | Refit with the last weeks held out (a backtest). |
| Can the data separate this channel? | Blurred: its spend moves with display_programmatic, ooh_dooh, social, streaming_video, tv; the data narrowed the starting range by only 14%; flighted channels run in high-sales weeks | Its spend moves with display_programmatic, ooh_dooh, social, streaming_video, tv; the data narrowed the starting range by only 14%; flighted channels run in high-sales weeks. | hb_fit: On air in 56% of weeks; spend varies 66% within a region; moves with display_programmatic, ooh_dooh, social, streaming_video, tv; the data narrowed the starting range by 14%; pymc_likelihood: On air in 56% of weeks; spend varies 66% within a region; moves with display_programmatic, ooh_dooh, social, streaming_video, tv; the data narrowed the starting range by 21%; meridian_fit: On air in 56% of weeks; spend varies 66% within a region; moves with display_programmatic, ooh_dooh, social, streaming_video, tv; the data narrowed the starting range by 14%. | Vary its spend more (by region or over time), or run a test. Run flights in off-peak weeks, or run a test. |
| Do the models agree? | Mixed: a model's range is wider than its estimate | A model's range is wider than its estimate. | ROI is too uncertain in hb_fit, pymc_likelihood and meridian_fit to compare: its intervals are wider than the ROI itself. An interval wider than its estimate (relative width above 1) can't support B, so the agreement doesn't support the estimate (round 2, R2): hb_fit 0.28–3.56 against pymc_likelihood 0.20–2.32 against meridian_fit 0.39–3.76. | A geo test settles which is closer. |
| Has a test confirmed it? | Set aside: test e-olv-heavy-up-ontario wasn't used to adjust the models. Its result's 90% range includes zero; an experiment readout measures more than the test | Test e-olv-heavy-up-ontario wasn't used to adjust the models. Its result's 90% range includes zero; an experiment readout measures more than the test. | No experiment on the channel (excluded from calibration: e-olv-heavy-up-ontario). | Settle the set-aside test (re-read or rerun it), or run a new geo test on olv. |

**Grade: C, Unclear.** Next step: Refit with the last weeks held out (a backtest). Hold spend; run the fix before moving it. Up to 5% of the channel's current spend per quarter (default).

### streaming_video

| Question | Answer | What we found | Evidence | Fix |
|---|---|---|---|---|
| Did the model pass its checks? | Review: the holdout check wasn't run: the export has no holdout | The holdout check wasn't run: the export has no holdout. | hb_fit: R-hat 1.015; no divergent draws; holdout: not assessed: the export has no holdout; pymc_likelihood: R-hat 1.0103; no divergent draws; holdout: not assessed: the export has no holdout; meridian_fit: R-hat 1.038; 10 divergent draws; holdout: not assessed: the export has no holdout. | Refit with the last weeks held out (a backtest). |
| Can the data separate this channel? | Blurred: its spend moves with display_programmatic, olv, social, tv; flighted channels run in high-sales weeks | Its spend moves with display_programmatic, olv, social, tv; flighted channels run in high-sales weeks. | hb_fit: On air in 45% of weeks; spend varies 74% within a region; moves with display_programmatic, olv, social, tv; the data narrowed the starting range by 52%; pymc_likelihood: On air in 45% of weeks; spend varies 74% within a region; moves with display_programmatic, olv, social, tv; the data narrowed the starting range by 33%; meridian_fit: On air in 45% of weeks; spend varies 74% within a region; moves with display_programmatic, olv, social, tv; the data narrowed the starting range by 42%. | Vary its spend more (by region or over time), or run a test. Run flights in off-peak weeks, or run a test. |
| Do the models agree? | Mixed: a model's range is wider than its estimate | A model's range is wider than its estimate. | ROI is too uncertain in hb_fit, pymc_likelihood and meridian_fit to compare: its intervals are wider than the ROI itself. An interval wider than its estimate (relative width above 1) can't support B, so the agreement doesn't support the estimate (round 2, R2): hb_fit 0.51–1.84 against pymc_likelihood 0.20–1.48 against meridian_fit 0.25–1.55. | A geo test settles which is closer. |
| Has a test confirmed it? | None: no test on record | No test on record. | No experiment on the channel. | Run a geo test on streaming_video. |

**Grade: C, Unclear.** Next step: Refit with the last weeks held out (a backtest). Hold spend; run the fix before moving it. Up to 5% of the channel's current spend per quarter (default).

### social

| Question | Answer | What we found | Evidence | Fix |
|---|---|---|---|---|
| Did the model pass its checks? | Review: the holdout check wasn't run: the export has no holdout | The holdout check wasn't run: the export has no holdout. | hb_fit: R-hat 1.015; no divergent draws; holdout: not assessed: the export has no holdout; pymc_likelihood: R-hat 1.0103; no divergent draws; holdout: not assessed: the export has no holdout; meridian_fit: R-hat 1.038; 10 divergent draws; holdout: not assessed: the export has no holdout. | Refit with the last weeks held out (a backtest). |
| Can the data separate this channel? | Blind: the data didn't narrow the starting range | The data didn't narrow the starting range. | hb_fit: On air every week; spend varies 54% within a region; moves with display_programmatic, olv, pmax, search, streaming_video, tv; the data narrowed the starting range by 9%; pymc_likelihood: On air every week; spend varies 54% within a region; moves with display_programmatic, olv, pmax, search, streaming_video, tv; the data narrowed the starting range by 10%; meridian_fit: On air every week; spend varies 54% within a region; moves with display_programmatic, olv, pmax, search, streaming_video, tv; the posterior is no narrower than the starting range (contraction −0.00). | Vary its spend more (by region or over time), or run a test. |
| Do the models agree? | Mixed: a model's range is wider than its estimate | A model's range is wider than its estimate. | ROI is too uncertain in hb_fit, pymc_likelihood and meridian_fit to compare: its intervals are wider than the ROI itself. An interval wider than its estimate (relative width above 1) can't support B, so the agreement doesn't support the estimate (round 2, R2): hb_fit 0.25–4.47 against pymc_likelihood 0.27–4.53 against meridian_fit 0.33–5.49. | A geo test settles which is closer. |
| Has a test confirmed it? | Set aside: test e-social-double-quebec wasn't used to adjust the models; an experiment readout measures more than the test | Test e-social-double-quebec wasn't used to adjust the models; an experiment readout measures more than the test. | No experiment on the channel (excluded from calibration: e-social-double-quebec). | Settle the set-aside test (re-read or rerun it), or run a new geo test on social. |

**Grade: D, Unreliable.** Next step: Vary its spend more (by region or over time), or run a test. Don't use this model's figure for budget; fix the model or data first. Up to 0% of the channel's current spend per quarter (default).

### search

| Question | Answer | What we found | Evidence | Fix |
|---|---|---|---|---|
| Did the model pass its checks? | Review: the holdout check wasn't run: the export has no holdout | The holdout check wasn't run: the export has no holdout. | hb_fit: R-hat 1.015; no divergent draws; holdout: not assessed: the export has no holdout; pymc_likelihood: R-hat 1.0103; no divergent draws; holdout: not assessed: the export has no holdout; meridian_fit: R-hat 1.038; 10 divergent draws; holdout: not assessed: the export has no holdout. | Refit with the last weeks held out (a backtest). |
| Can the data separate this channel? | Blind: the data narrowed the starting range by only 3%; the data didn't narrow the starting range | The data narrowed the starting range by only 3%; the data didn't narrow the starting range. | hb_fit: On air every week; spend varies 33% within a region; moves with display_programmatic, social; the data narrowed the starting range by 7%; pymc_likelihood: On air every week; spend varies 33% within a region; moves with display_programmatic, social; the data narrowed the starting range by 3%; meridian_fit: On air every week; spend varies 33% within a region; moves with display_programmatic, social; the posterior is no narrower than the starting range (contraction −0.02). | Vary its spend more (by region or over time), or run a test. |
| Do the models agree? | Mixed: a model's range is wider than its estimate | A model's range is wider than its estimate. | ROI is too uncertain in hb_fit, pymc_likelihood and meridian_fit to compare: its intervals are wider than the ROI itself. An interval wider than its estimate (relative width above 1) can't support B, so the agreement doesn't support the estimate (round 2, R2): hb_fit 0.31–5.74 against pymc_likelihood 0.26–5.20 against meridian_fit 0.39–6.50. | A geo test settles which is closer. |
| Has a test confirmed it? | Set aside: test e-search-pause-west wasn't used to adjust the models; an experiment readout measures more than the test | Test e-search-pause-west wasn't used to adjust the models; an experiment readout measures more than the test. | No experiment on the channel (excluded from calibration: e-search-pause-west). | Settle the set-aside test (re-read or rerun it), or run a new geo test on search. |

**Grade: D, Unreliable.** Next step: Vary its spend more (by region or over time), or run a test. Don't use this model's figure for budget; fix the model or data first. Up to 0% of the channel's current spend per quarter (default).

### pmax

| Question | Answer | What we found | Evidence | Fix |
|---|---|---|---|---|
| Did the model pass its checks? | Review: the holdout check wasn't run: the export has no holdout | The holdout check wasn't run: the export has no holdout. | hb_fit: R-hat 1.015; no divergent draws; holdout: not assessed: the export has no holdout; pymc_likelihood: R-hat 1.0103; no divergent draws; holdout: not assessed: the export has no holdout; meridian_fit: R-hat 1.038; 10 divergent draws; holdout: not assessed: the export has no holdout. | Refit with the last weeks held out (a backtest). |
| Can the data separate this channel? | Blind: the data didn't narrow the starting range | The data didn't narrow the starting range. | hb_fit: On air in 88% of weeks; spend varies 41% within a region; moves with display_programmatic, social; the data narrowed the starting range by 17%; pymc_likelihood: On air in 88% of weeks; spend varies 41% within a region; moves with display_programmatic, social; the data narrowed the starting range by 7%; meridian_fit: On air in 88% of weeks; spend varies 41% within a region; moves with display_programmatic, social; the posterior is no narrower than the starting range (contraction −0.01). | Vary its spend more (by region or over time), or run a test. |
| Do the models agree? | Mixed: a model's range is wider than its estimate | A model's range is wider than its estimate. | ROI is too uncertain in hb_fit, pymc_likelihood and meridian_fit to compare: its intervals are wider than the ROI itself. An interval wider than its estimate (relative width above 1) can't support B, so the agreement doesn't support the estimate (round 2, R2): hb_fit 0.33–3.45 against pymc_likelihood 0.18–4.29 against meridian_fit 0.45–7.61. | A geo test settles which is closer. |
| Has a test confirmed it? | None: no test on record | No test on record. | No experiment on the channel. | Run a geo test on pmax. |

**Grade: D, Unreliable.** Next step: Vary its spend more (by region or over time), or run a test. Don't use this model's figure for budget; fix the model or data first. Up to 0% of the channel's current spend per quarter (default).

### display_programmatic

| Question | Answer | What we found | Evidence | Fix |
|---|---|---|---|---|
| Did the model pass its checks? | Review: the holdout check wasn't run: the export has no holdout | The holdout check wasn't run: the export has no holdout. | hb_fit: R-hat 1.015; no divergent draws; holdout: not assessed: the export has no holdout; pymc_likelihood: R-hat 1.0103; no divergent draws; holdout: not assessed: the export has no holdout; meridian_fit: R-hat 1.038; 10 divergent draws; holdout: not assessed: the export has no holdout. | Refit with the last weeks held out (a backtest). |
| Can the data separate this channel? | Blurred: its spend moves with olv, ooh_dooh, pmax, search, social, streaming_video, tv; flighted channels run in high-sales weeks | Its spend moves with olv, ooh_dooh, pmax, search, social, streaming_video, tv; flighted channels run in high-sales weeks. | hb_fit: On air in 62% of weeks; spend varies 79% within a region; moves with olv, ooh_dooh, pmax, search, social, streaming_video, tv; the data narrowed the starting range by 24%; pymc_likelihood: On air in 62% of weeks; spend varies 79% within a region; moves with olv, ooh_dooh, pmax, search, social, streaming_video, tv; the data narrowed the starting range by 23%; meridian_fit: On air in 62% of weeks; spend varies 79% within a region; moves with olv, ooh_dooh, pmax, search, social, streaming_video, tv; the data narrowed the starting range by 27%. | Vary its spend more (by region or over time), or run a test. Run flights in off-peak weeks, or run a test. |
| Do the models agree? | Mixed: a model's range is wider than its estimate | A model's range is wider than its estimate. | ROI is too uncertain in hb_fit, pymc_likelihood and meridian_fit to compare: its intervals are wider than the ROI itself. An interval wider than its estimate (relative width above 1) can't support B, so the agreement doesn't support the estimate (round 2, R2): hb_fit 0.18–1.66 against pymc_likelihood 0.12–1.64 against meridian_fit 0.21–1.55. | A geo test settles which is closer. |
| Has a test confirmed it? | None: no test on record | No test on record. | No experiment on the channel. | Run a geo test on display_programmatic. |

**Grade: C, Unclear.** Next step: Refit with the last weeks held out (a backtest). Hold spend; run the fix before moving it. Up to 5% of the channel's current spend per quarter (default).

### radio_print

| Question | Answer | What we found | Evidence | Fix |
|---|---|---|---|---|
| Did the model pass its checks? | Review: the holdout check wasn't run: the export has no holdout | The holdout check wasn't run: the export has no holdout. | hb_fit: R-hat 1.015; no divergent draws; holdout: not assessed: the export has no holdout; pymc_likelihood: R-hat 1.0103; no divergent draws; holdout: not assessed: the export has no holdout; meridian_fit: R-hat 1.038; 10 divergent draws; holdout: not assessed: the export has no holdout. | Refit with the last weeks held out (a backtest). |
| Can the data separate this channel? | Blurred: flighted channels run in high-sales weeks | Flighted channels run in high-sales weeks. | hb_fit: On air in 21% of weeks; spend varies 131% within a region; the data narrowed the starting range by 88%; pymc_likelihood: On air in 21% of weeks; spend varies 131% within a region; the data narrowed the starting range by 77%; meridian_fit: On air in 21% of weeks; spend varies 131% within a region; the data narrowed the starting range by 77%. | Run flights in off-peak weeks, or run a test. |
| Do the models agree? | Agree: the models' ranges agree | The models' ranges agree. | ROI intervals overlap by 76% of the narrower one (at least 50%): hb_fit 2.79–4.04 against pymc_likelihood 1.87–3.75 against meridian_fit 2.31–4.65. | None needed. |
| Has a test confirmed it? | None: no test on record | No test on record. | No experiment on the channel. | Run a geo test on radio_print. |

**Grade: C, Unclear.** Next step: Refit with the last weeks held out (a backtest). Hold spend; run the fix before moving it. Up to 5% of the channel's current spend per quarter (default).

### ooh_dooh

| Question | Answer | What we found | Evidence | Fix |
|---|---|---|---|---|
| Did the model pass its checks? | Review: the holdout check wasn't run: the export has no holdout | The holdout check wasn't run: the export has no holdout. | hb_fit: R-hat 1.015; no divergent draws; holdout: not assessed: the export has no holdout; pymc_likelihood: R-hat 1.0103; no divergent draws; holdout: not assessed: the export has no holdout; meridian_fit: R-hat 1.038; 10 divergent draws; holdout: not assessed: the export has no holdout. | Refit with the last weeks held out (a backtest). |
| Can the data separate this channel? | Blurred: its spend moves with display_programmatic, olv, tv | Its spend moves with display_programmatic, olv, tv. | hb_fit: On air in 40% of weeks; spend varies 73% within a region; moves with display_programmatic, olv, tv; the data narrowed the starting range by 36%; pymc_likelihood: On air in 40% of weeks; spend varies 73% within a region; moves with display_programmatic, olv, tv; the data narrowed the starting range by 54%; meridian_fit: On air in 40% of weeks; spend varies 73% within a region; moves with display_programmatic, olv, tv; the data narrowed the starting range by 37%. | Vary its spend more (by region or over time), or run a test. |
| Do the models agree? | Mixed: a model's range is wider than its estimate | A model's range is wider than its estimate. | ROI is too uncertain in hb_fit, pymc_likelihood and meridian_fit to compare: its intervals are wider than the ROI itself. An interval wider than its estimate (relative width above 1) can't support B, so the agreement doesn't support the estimate (round 2, R2): hb_fit 0.15–0.99 against pymc_likelihood 0.66–2.54 against meridian_fit 0.16–1.08. | A geo test settles which is closer. |
| Has a test confirmed it? | None: no test on record | No test on record. | No experiment on the channel. | Run a geo test on ooh_dooh. |

**Grade: C, Unclear.** Next step: Refit with the last weeks held out (a backtest). Hold spend; run the fix before moving it. Up to 5% of the channel's current spend per quarter (default).

### crm

| Question | Answer | What we found | Evidence | Fix |
|---|---|---|---|---|
| Did the model pass its checks? | Review: the holdout check wasn't run: the export has no holdout | The holdout check wasn't run: the export has no holdout. | hb_fit: R-hat 1.015; no divergent draws; holdout: not assessed: the export has no holdout; pymc_likelihood: R-hat 1.0103; no divergent draws; holdout: not assessed: the export has no holdout; meridian_fit: R-hat 1.038; 10 divergent draws; holdout: not assessed: the export has no holdout. | Refit with the last weeks held out (a backtest). |
| Can the data separate this channel? | Blind: the data narrowed the starting range by only 2%; the data didn't narrow the starting range | The data narrowed the starting range by only 2%; the data didn't narrow the starting range. | hb_fit: On air every week; spend varies 43% within a region; the data narrowed the starting range by 40%; pymc_likelihood: On air every week; spend varies 43% within a region; the data narrowed the starting range by 2%; meridian_fit: On air every week; spend varies 43% within a region; the posterior is no narrower than the starting range (contraction −0.45). | Vary its spend more (by region or over time), or run a test. |
| Do the models agree? | Mixed: a model's range is wider than its estimate | A model's range is wider than its estimate. | ROI is too uncertain in hb_fit, pymc_likelihood and meridian_fit to compare: its intervals are wider than the ROI itself. An interval wider than its estimate (relative width above 1) can't support B, so the agreement doesn't support the estimate (round 2, R2): hb_fit 7.15–48.96 against pymc_likelihood 0.36–8.39 against meridian_fit 0.45–31.55. | A geo test settles which is closer. |
| Has a test confirmed it? | None: no test on record | No test on record. | No experiment on the channel. | Run a geo test on crm. |

**Grade: D, Unreliable.** Next step: Vary its spend more (by region or over time), or run a test. Don't use this model's figure for budget; fix the model or data first. Up to 0% of the channel's current spend per quarter (default).

## Where to start

Channels by share of media spend, largest first.

1. **streaming_video** (20% of spend, grade C): Refit with the last weeks held out (a backtest). Also needed: Vary its spend more (by region or over time), or run a test. Run flights in off-peak weeks, or run a test. A geo test settles which is closer.
2. **tv** (14% of spend, grade C): Refit with the last weeks held out (a backtest). Also needed: Vary its spend more (by region or over time), or run a test. Run flights in off-peak weeks, or run a test. Check the test's design, then rerun it.
3. **pmax** (13% of spend, grade D): Vary its spend more (by region or over time), or run a test.
4. **display_programmatic** (11% of spend, grade C): Refit with the last weeks held out (a backtest). Also needed: Vary its spend more (by region or over time), or run a test. Run flights in off-peak weeks, or run a test. A geo test settles which is closer.
5. **search** (10% of spend, grade D): Vary its spend more (by region or over time), or run a test.
6. **social** (9% of spend, grade D): Vary its spend more (by region or over time), or run a test.
7. **ooh_dooh** (9% of spend, grade C): Refit with the last weeks held out (a backtest). Also needed: Vary its spend more (by region or over time), or run a test. A geo test settles which is closer.
8. **olv** (8% of spend, grade C): Refit with the last weeks held out (a backtest). Also needed: Vary its spend more (by region or over time), or run a test. Run flights in off-peak weeks, or run a test. A geo test settles which is closer. Settle the set-aside test (re-read or rerun it), or run a new geo test on olv.
9. **radio_print** (4% of spend, grade C): Refit with the last weeks held out (a backtest). Also needed: Run flights in off-peak weeks, or run a test.
10. **crm** (2% of spend, grade D): Vary its spend more (by region or over time), or run a test.

## Models left out of the headline (failed health)

- **meridian_calibrated**: FAIL on the shared convergence standard (Max R-hat is 1.057 (gamma_c): above 1.05, so the chains did not converge; the results are unreliable). The engine's own summary: Passed: No major quality issues were identified.

## Not assessed

- prior sensitivity: not run
- predictive check: hb_fit, meridian_calibrated, meridian_fit, pymc_likelihood
- priors imply absurd media share: prior_check.json is not committed for any fit
- converged but wrong: no registry record usable as a reference (go-darks measure the experiment, not switch-off ROI; the others are excluded from calibration or absent)
