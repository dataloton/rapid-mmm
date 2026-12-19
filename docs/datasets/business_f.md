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
  exports (`hb_fit`, `pymc_fit`), `grades.json` and `grades_summary.md`.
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
1.814), 11% and 15% low. Both configs give online video the same
short-carryover prior, Beta(1, 8.4) (mean 0.11), so both miss the same
way. Grades can't detect a bias every engine shares: the two models agree
closely, and agreement is all the grades can see. A geo test on online
video is what would catch it. I shipped the fits as they are, with no
change to the prior or the data.

Before the amendments, the same fits graded C (the WMAPE ratio alone
failed the predictive check) and social D (agreement). See
[DECISIONS.md](../DECISIONS.md) for the amendments.
