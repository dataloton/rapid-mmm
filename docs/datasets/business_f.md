# Sample business F: a media plan the data can read

Simulated, not a real business. Twelve Canadian regions over 156 weeks
(2023-01-02 to 2025-12-22), four channels (TV, online video, search,
social) and two controls (price, a late-November-to-December holiday
flag). It is built the way a well-run plan looks: each channel is
flighted on its own in each region, at six spend levels; search is always
on, at a varying level; no control is a mediator; no channel follows
demand; and flights aren't timed to the season. It is the business where
the data checks should all pass and the grades should be limited only by
what the models do.

- Generator: [`scripts/generate_business_f.py`](../../scripts/generate_business_f.py),
  **SEED 20261215**, fixed before any fit. It writes `weekly.csv` and
  `truth.json` byte for byte on every run.
- Data: [`data/business_f/`](../../data/business_f/): `weekly.csv`,
  `truth.json` (never read by grading), `configs/` (hb and
  PyMC-Marketing), `diagnosis/config.json`, `grading.json`, the two
  exports (`hb_fit`, `pymc_fit`), `grades.json`, `grades_summary.md` and
  the prior sensitivity refits' configs (`prior_sensitivity/`).
- Tests: [`tests/test_business_f.py`](../../tests/test_business_f.py).

## Data checks

All 18 pass. The verdict is "ready with caution" only because there's no
readiness questionnaire (`readiness.json`), and no experiment is
registered, so the experiment checks don't apply.

## Fits (2026-12-15)

The configs as received held out 2025-10-06 to 2025-12-29, a week past
the data's last date; I set the end to 2025-12-22, the last week. The
holdout is the same 12 weeks either way (the backtesting design's 13 would
start on 2025-09-29); nothing else in the configs changed.

Both exports cover all 156 weeks, holdout included. Until 2026-12-19
hb's covered its 144 training weeks, so budget questions across the two
weren't comparable; I re-exported it from the saved model (no refit), and
its ROIs moved by under 1% (TV 2.656 → 2.641). The grades didn't change.

| | hb | PyMC-Marketing |
|---|---|---|
| Health | PASS (R-hat 1.0088, 0 divergences, bulk ESS 599) | PASS (R-hat 1.0069, 0 divergences, bulk ESS 1,098) |
| In-sample WMAPE (training weeks) | 0.86% | 0.85% |
| Holdout WMAPE | 1.32% (1.54×) | 1.39% (1.64×) |
| Weeks inside the 90% interval | 10 of 12 (pass) | 10 of 12 (pass) |

## Grades

**Every channel is B, in both models and in the headline.** The
predictive check passes: coverage passes, and holdout WMAPE is over 1.5×
in-sample but under 5% (Amendment A, 2026-12-15). On TV, online video and
search every assessed component is A, and the grade is set by "no
experiment backing" (B). On social the two models' ranges overlap by 47%
of the narrower one: "inconclusive" (B) under Amendment B, also B.

## Against the truth (2026-12-15)

I checked the ranges against `truth.json` by hand; grading never reads it.
The 90% ranges for TV, search and social contain the true switch-off ROI
in both models. Online video's don't: the truth is 1.90, and the models
put it at 1.68 (hb, range to 1.879) and 1.61 (PyMC-Marketing, range to
1.814), 11% and 15% low. Grades can't detect a bias every engine shares:
the two models agree closely, and agreement is all the grades can see. A
geo test on online video is what would catch it. I shipped the fits as
they are, with no change to the prior or the data.

### Why online video is low (corrected 2026-12-21)

I first wrote that both configs give online video the same short-carryover
prior, Beta(1, 8.4) (mean 0.11), so both miss the same way. The diagnosis
doesn't support that:

- **The truth and the models measure the same thing.** Over the same 156
  weeks and the same spend, the true switch-off ROI is 1.90 as planted,
  1.903 with the noise and 1.906 counting the carryover tail as the models
  do. That closes none of the gap.
- **It isn't the carryover.** The data moved both models well past the
  prior: their fitted carryover is 0.29 (90% 0.22 to 0.36) against a true
  0.35, in the same form (normalised geometric). At 0.29 the true ROI
  would be 1.88, 1% lower. Refitting PyMC-Marketing with the carryover
  prior centred on 0.35 moved online video to 1.64, under a tenth of the
  gap.
- **It isn't the ROI prior.** Refitting PyMC-Marketing with online video's
  ROI prior centred on 1.9 instead of 1.08 (same spread) left it at 1.61.
  The data, not the prior, sets the answer.
- **It isn't another channel.** Online video's spend correlates at most
  0.04 with any other column.
- **The curve's shape is the best-supported cause.** The generator and
  both models use the same saturation form (logistic) and carryover form.
  But the generator sets the curve's bend region by region, and each model
  fits one per channel. PyMC-Marketing's fitted bend for online video,
  λ 2.44 (90% 1.56 to 3.27), is 0.76 of the true 3.20, so its curve is too
  straight, and it misses most at low spend: 0.81 of the true lift at a
  quarter of today's spend, 0.92 at three times. For the other channels
  the ratio is 0.87 to 1.16. hb's fitted half-saturation, 1.09 (0.87 to
  1.42) against a true 1.58, would make its curve bend too early, the
  other way, and hb is still low across the range (0.85 to 0.94 of the
  true lift). The two models may be low for different reasons, and for hb
  I haven't identified it.

Both diagnostic refits were for explanation only: neither changes a fit,
a grade or a default.

Before the amendments, the same fits graded C (the WMAPE ratio alone
failed the predictive check) and social D (agreement). See
[DECISIONS.md](../DECISIONS.md) for the amendments.

## Prior sensitivity (2026-12-21)

Six refits, each loosening one prior with the data and seed unchanged
([the design](../design/prior_sensitivity_threshold.md)). The configs are in
`prior_sensitivity/configs/`, and the results are in
`hb_fit/prior_sensitivity.json` and `pymc_fit/prior_sensitivity.json`. The
refit exports aren't committed: `scripts/prior_sensitivity.py` rebuilds them
from the configs. A refit at REVIEW was rerun once with tune 3000 and
`target_accept` 0.99, as decided before any move was read.

| Refit | Health (after a rerun, if one ran) | Largest move by share of the 90% range |
|---|---|---|
| hb, ROI σ 0.9 → 1.8 | REVIEW, R-hat 1.013 → 1.016: not assessed | – |
| hb, carryover a + b → 4 | REVIEW, R-hat 1.014 → 1.013: not assessed | – |
| hb, half-saturation sdlog 0.7 → 1.4 | REVIEW (1.011) → PASS (1.010) | online video −0.008 (2%) |
| PyMC-Marketing, ROI σ 0.9 → 1.8 | PASS (1.005) | online video −0.015 (5%) |
| PyMC-Marketing, carryover a + b → 4 | PASS (1.008) | social +0.023 (6%) |
| PyMC-Marketing, lam Gamma(3, 1) → Gamma(0.75, 0.25) | PASS (1.004) | online video −0.022 (7%) |

Each fit took 5–6 minutes for hb, 13–18 for an hb rerun, and 17–19 for
PyMC-Marketing, on this laptop. None had a divergence.

**The acceptance check failed.** It was fixed in advance: online video
flagged, and TV, search and social not. TV, search and social weren't
flagged, but neither was online video: no judged refit moved any channel
by more than 7% of its range, against the 25% threshold. That fits the
diagnosis above: the data, not the priors, sets online video's answer.
hb's ROI and carryover refits stayed at REVIEW and weren't judged. As
approved beforehand, the check ships in 0.12.1 as a
note only: the grades list it and it caps nothing, and nothing was
retuned. Every grade is unchanged. Online video's shared bias is still
something only a geo test would show.
