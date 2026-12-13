# Design note: backtesting each engine on weeks it never saw

*2026-12-13. Design only, no code. v0.11.x plan, "Alongside the pilot",
item 1 ([plan](../fitting_plans/v0.11_plan.md)). Nothing here changes an
approved rule or threshold.*

## Decisions (2026-12-13)

1. **N = 13 weeks, single holdout, graded.** The last 13 weeks of each
   business are held out once, and the grades' predictive check reads
   that holdout under the approved rule as written.
2. **Rolling origin later, as an ungraded view.** It is shown beside the
   graded check as a stability view once built, never as a pass
   condition.
3. **WMAPE at the national level first.** Regional WMAPE may follow as a
   reported figure.
4. **The 1.5× WMAPE rule stays as approved.** I read the first results
   before considering any change.

The sections below are the analysis behind them, written before they
were made; each **Decision** marker points to the outcome above.

## Why: in-sample fit doesn't tell the engines apart

Business E (synthetic: 156 weeks, 2024-01-08 to 2026-12-28, 4 regions)
has six committed fits, and none of them holds weeks out. Their in-sample
fit, national level, from each export's `health.fit`:

| Fit | R² | WMAPE | Health |
|---|---|---|---|
| hb_fit | 0.907 | 5.2% | REVIEW |
| pymc_likelihood | 0.994 | 1.4% | REVIEW |
| meridian_fit | 0.897 | 5.3% | REVIEW |
| meridian_calibrated | 0.897 | 5.3% | FAIL (left out) |

PyMC-Marketing fits the 156 weeks almost exactly. That could be a better
model or a flexible baseline that bends to every week (its time-varying
intercept); in-sample numbers can't say which. The grades already have a
slot for the answer, the **posterior predictive check on the holdout**
(approved 2026-12-10, [phase 3 rules](../fitting_plans/phase3_evidence.md#model-level-inputs-approved-2026-12-10)),
and today it is "not assessed" for every graded fit on C, D and E.

The check needs two things no committed export has: held-out weeks, and
a predictive interval for them. The hb and PyMC-Marketing exporters can
already hold weeks out (`holdout` in the fit config), but they write only
a point prediction (`holdout_predictions.csv`: date, actual, predicted).

## Single holdout or rolling origin

**Single holdout.** Fit on weeks 1 to T − N, predict the last N, score
once.
- It is what the approved check describes: n held-out weeks, k covered by
  the 90% interval, a binomial tail on k, and holdout WMAPE against 1.5×
  the in-sample WMAPE. Below 8 weeks it is not assessed.
- One extra fit per engine.
- It scores one stretch of the year. On E, the last 13 weeks (2026-10-05
  to 12-28) are the holiday peak: 7.83M a week against 7.33M in the same
  weeks of 2025 (+6.8%), 11.2% of the three years' revenue. A model that
  misses that peak fails; a model that would miss the spring doesn't.

**Rolling origin.** Fit on weeks 1 to t, predict t + 1 to t + h, for
several origins t.
- With h = 13 and origins at weeks 104, 117, 130 and 143, four fits
  predict the whole final year once, every season included, and every fit
  still trains on at least two years (the yearly terms need one full
  cycle; two let a fit see one repeat).
- Four fits per engine instead of one.
- The four scores are not independent. The fits share most of their
  training weeks, and the weeks inside each window are autocorrelated.
  Pooling 52 weeks into one binomial count treats them as 52 independent
  draws. It also lets a fit with an over-wide interval in one season hide
  an over-narrow one in another. The approved rule wasn't written for
  this, so a pooled count can't be graded until a rule for it is approved.

**Proposal.** The grade uses a single holdout of the last 13 weeks,
under the approved check as written. Rolling origin comes later, shown
beside it as a stability view and not graded. It is worth its cost once a
model is going to be used for a decision, not on every fit.

- **Decision 1 (decided: 13 weeks):** N = 13 weeks (a quarter; above
  the check's 8-week floor, below the 26 weeks where over-coverage is
  first tested). 26 weeks would take the July to December half out of
  training on E: 21% of revenue, and the TV go-dark (2026-07-20 to
  09-07), the only experiment E calibrates on.
- **Decision 2 (decided: later, ungraded):** whether rolling origin is
  built at all in v0.11.x, or only the single holdout.

## What a clean backtest needs from every engine

1. **Nothing from the held-out weeks reaches the fit:** no scale, mean,
   trend or penalty computed over them (LEARNINGS: holdout & leakage).
2. **A predictive interval, not just a mean:** draws of the outcome for
   each held-out week, including the observation noise, so coverage can
   be counted. The exporters write the 5th, 50th and 95th percentiles
   (and the 25th and 75th, for the over-coverage test on the 50% interval
   proposed for v0.11).
3. **Known inputs for the held-out weeks:** actual media spend, prices,
   promotions, holidays and weather. This is an *ex-post* test: it asks
   whether the model explains weeks it didn't see, given what happened in
   them. It isn't a forecast of unknown future weeks, and the report says
   so.
4. **A baseline that extends past the last training week.** Each engine
   has a time-varying baseline (hb and PyMC-Marketing's smooth intercept,
   Meridian's knots), and each has to say what it does beyond the
   training weeks. This is where a flexible baseline shows itself: if it
   tracked every training week, its extrapolation is what gets tested.
5. **Experiments in the held-out weeks stay out of the training fit's
   calibration.** Otherwise the test window reaches the fit through the
   experiment (`experiment_holdout_overlap`). On E, a 13-week holdout
   starts four weeks after the TV go-dark ends, so it doesn't arise.
6. **The same config and seed as the full-data fit,** with only the end
   date changed. The grade then applies to the full-data fit through its
   backtest sibling, and the export names the sibling.

## Engine by engine

| Engine | Clean today? | What it needs | Run time per fit (E, unless noted) |
|---|---|---|---|
| hb | Yes: training-week scales; `test_no_holdout_leakage` passes | Predictive percentiles for the holdout weeks; a stated rule for the baseline past the last knot | 528–620 s (2 cores, 4 × 1,500 iterations) |
| PyMC-Marketing | Yes: the holdout model is fitted on the training rows; perturbation test exact | Predictive percentiles (it samples the posterior predictive already, seeded) | 912–1,102 s |
| Meridian 2.2.2 | **No**: its KPI scaling uses every week, and the holdout masks only the likelihood | A second fit on the training weeks only (data cut at T − N), then a prediction for the held-out weeks. Whether Meridian 2.2.2 predicts new time periods (`new_data` with a longer time axis), and what its knots do there, needs a cloud check (`-m meridian`) before it is planned | E's not recorded; D's took 2,408 s off this laptop. It runs on GitHub's runner (`meridian.yml`) |
| Robyn 3.12.1 | **No**: Prophet and the ridge penalty see every week; no predict function | The rebuild from saved parameters (matches the fit to 2e-12) with Prophet refitted on the training weeks, already proposed and not built | E has no Robyn fit |
| ARIMA benchmark | Yes | Nothing: it already forecasts the holdout from training weeks; it is the no-media comparison the check reports as a note | seconds |

- **Meridian:** the truncated fit is the clean route; the existing
  masked-holdout export stays labelled "not clean". If Meridian can't
  predict past its last week, a Meridian backtest is "not assessed" with
  that reason, never scored on the leaky holdout.
- **Robyn:** "not assessed: no clean holdout" until the rebuild exists.
  Its current holdout figures stay labelled, as now.

**Run time.** A single holdout adds one fit per engine. On E that is
about 10 minutes for hb and 17 for PyMC-Marketing on this laptop (at
most two fits at once on 8 GB, so about 17 minutes of wall time), plus
one Meridian run on GitHub's runner. Rolling origin with four origins
multiplies that by four: about 70 minutes on the laptop and four Meridian
runs, which can run as parallel jobs. C's and D's fit times aren't
recorded in their exports; D is larger (18 regions), so expect longer.

## How it appears

**Grades** (`grading.py`, the predictive check as approved):
- `predictive_check.level` becomes PASS or FAIL from the backtest fit:
  - coverage: k of n weeks inside the 90% interval, failing when
    P(X ≤ k) < 2.5% for X ~ Binomial(n, 0.9); over-coverage on the 50%
    interval, as decided for v0.11;
  - WMAPE: holdout WMAPE above 1.5× the in-sample WMAPE fails.
- A fail caps every channel of that model at C. The benchmark comparison
  is a note.
- **What the WMAPE rule means on E:** 1.5× the in-sample WMAPE is 7.8%
  for hb and 7.9% for Meridian, but 2.1% for PyMC-Marketing, because its
  in-sample fit is so close. A flexible baseline that bent to every
  training week will likely fail it out of sample. That is what the rule
  is for, so it stays as approved (decided) and I read the first results
  before any change. **Decision 3 (decided: national first):** whether
  WMAPE is judged at the national or the regional level (the rule didn't
  say; `health.fit` reports both).

**Report:**
- **A17 (model health)** gains three columns per healthy fit: "Weeks it
  never saw" (2026-10-05 to 12-28, 13 weeks), "Error" (WMAPE, against the
  in-sample figure) and "Inside the 90% range" (k of 13). Its footnote
  says the test is ex-post (actual spend and drivers) and names a fit
  that is "not assessed" and why.
- A model that fails the check is still shown (it isn't a health
  failure), but its channels' grades carry the cap, so the headline's
  wording is more careful.
- If rolling origin is built, an appendix chart shows each origin's error
  across the year. It is labelled as a stability view, not part of the
  grade.

**Dashboard:** the Model health tab shows the same three figures. The
`advise` gate (v0.12) reads the check's level from the grades.

## Checks when it's built

- A leak put back (in-sample scales computed over all weeks) changes the
  holdout predictions, and the test fails (fail-once).
- The interval is checked against the engine's own predictive draws.
- N, the origins and the pass rules are fixed and committed before the
  first backtest fit; the first results are reported as they come out.
