# Rolling holdouts, with a measure of how hard each one was (0.13)

*Draft, 2026-12-22, for my approval. Design only, no code. No rolling
refit has been run. The spend figures below come from the spend columns
alone; no sales or model results were read for them. The choices marked
**Decision** are open.*

It builds the rolling view that [backtesting.md](backtesting.md) put off
on 2026-12-13, and keeps that decision: shown beside the graded holdout,
never a pass condition. What is new is the difficulty measure.

## The question for a buyer

**Does this model keep predicting well when my media plan changes, or did
it only have one easy quarter?**

Today a model is checked on one stretch of unseen weeks. If spend barely
moved in that stretch, a good score says little about media: carrying on
the baseline would have scored well too.

## The method

**Rolling origin (Tashman 2000).** Fit up to a cut-off, predict the next
stretch, move the cut-off forward and refit. Several cut-offs are more
reliable than one, because one result depends on the weeks it happened to
land on. The model is refitted at every cut-off, and training always
starts at the first week.

- **Window:** 13 weeks, as decided for the graded holdout.
- **Cut-offs:** four, together covering the last 52 weeks once.
- **Training:** at least 104 weeks before the first cut-off. With less
  history there are fewer cut-offs, and under 117 weeks the check is "not
  assessed".

**The difficulty measure is mine, not Tashman's.** For each held-out
window:

> difficulty = the total change in average weekly spend against the 13
> weeks before, over every channel and region, ÷ the average of the two
> periods' spend

It runs from 0% (nothing moved) to 200% (everything on went off, or the
reverse). Changes are added up as sizes, so a cut in one region doesn't
hide a rise in another. The same figure is given per channel.

| Difficulty | Word | What a good score then means |
|---|---|---|
| Under 25% | Easy | Little about media |
| 25% to 75% | Fair | Some evidence |
| Over 75% | Hard | Strong evidence that it copes with change |

Two flags go beside it: a channel spending above its highest training
week, and a channel off in both periods (its return isn't tested at all).

**The four businesses, spend columns only:**

| Business | First window | Second | Third | Fourth |
|---|---:|---:|---:|---:|
| F (from 2024-12-30) | 67% | 63% | 55% | 47% |
| D (from 2024-12-30) | 46% | 96% | 35% | 44% |
| E (from 2026-01-05) | 88% | 98% | 110% | 31% |
| C (from 2025-06-30) | 41% | 16% | 58% | 23% |

I saw this table before proposing the 25% and 75% lines, so they aren't
blind. No fit result was seen. C has only 104 weeks, so it couldn't run
the check; its row only shows the range of the measure. On E, the
13-week holdout planned for grading is the easiest of the four windows.

## Scoring each window

- **Coverage:** weeks inside the 90% range, by the approved test. Of 13
  weeks, 8 or fewer fails. A sound model does that 0.65% of the time.
- **Error:** WMAPE, by the approved rule (at most 1.5 times the
  in-sample error, or at most 5%).
- **Against no media:** the existing ARIMA benchmark on the same window.
- **Never pooled:** the 52 weeks aren't counted as one sample. The four
  fits share most of their training weeks, so they aren't independent.

## How it runs in rapid-mmm

| Engine | 0.13 | Notes |
|---|---|---|
| hb | Yes | One fit per cut-off |
| PyMC-Marketing | Yes, with a small change | A holdout fit is followed today by a second fit on every week; the rolling run needs only the first, so it needs an option to stop there |
| ARIMA benchmark | Yes | Seconds |
| Meridian | Not assessed | Its holdout isn't clean: total sales feed its priors in every week. It needs data cut at each cut-off, and a check that it can predict past it |
| Robyn | Not assessed | No clean holdout and no predict function |

- **No cut data files.** Each refit holds out everything from its cut-off
  to the last week, and only the first 13 of those weeks are scored. The
  data file, and so its fingerprint, stays the graded fit's. The later
  weeks sit outside the fit, so they can't leak in. hb refuses to hold out
  more than half the weeks; 52 of 156 is inside that.
- **Same config and seed** as the graded fit, with only the holdout
  changed. A geo test whose weeks fall after a cut-off is left out of that
  refit.
- **Files:** `scripts/rolling_holdouts.py`, with `refit` and `summarise`
  as `scripts/prior_sensitivity.py` has them. It writes
  `rolling_holdout.json` beside the graded export: per window its dates,
  difficulty, scores and health. The refits themselves aren't committed.
  The difficulty measure is a small module of its own that reads spend
  only.
- **Tools:** `grade_models` and `get_model_health` read the summary.
  Nothing starts refits from an AI app.
- **A refit that fails the convergence standard** gets the one rerun
  allowed for prior sensitivity. If it still fails, that window is "not
  assessed".

**Time on this laptop**, from recorded fit times:

| Business | hb, four fits | PyMC-Marketing, four fits |
|---|---|---|
| F | about 25 minutes | at most 75 minutes |
| E | about 40 minutes | at most 75 minutes |

PyMC-Marketing's recorded times on F include the second fit, so its real
cost should be nearer half. The first fit is timed before the rest start,
and at most two run at once (8 GB).

## How it feeds the four questions

| Question | Effect |
|---|---|
| 1. Did the model pass its checks? | A note: "held up in 3 of 4 periods; the hardest changed spend by 110%". No cap, no lift. The graded holdout alone sets the answer. |
| 2. Can the data separate this channel? | None. |
| 3. Do the models agree? | None. |
| 4. Has a test confirmed it? | None. Predicting sales isn't proof that a channel caused them. |

When the graded holdout itself was easy, question 1 says so in words. The
letter doesn't change.

## Acceptance test

Business F, hb and PyMC-Marketing, the shipped configs and seeds, judged
once.

| # | Case | Must happen |
|---|---|---|
| 1 | Business F as it is | In each engine, at least 3 of 4 windows pass both coverage and error; none is "not assessed" |
| 2 | A copy of F with every region's sales raised 10% from 2025-06-30 | The third window fails in both engines |
| 3 | The same copy, first two windows | Every prediction identical to case 1's, run on one core: later sales can't leak back |
| 4 | Difficulty on F, D and E | The table above, to the rounding shown |
| 5 | A copy of F whose last 13 weeks of spend repeat the 13 before | Difficulty 0% in the last window |
| 6 | A copy of F with only TV switched off in the last window | TV 200%; the other channels unchanged |

- **What I already knew:** F's shipped fits pass on a 12-week holdout from
  2025-10-06, nearly the fourth window. The other three are blind.
- **Not judged:** whether error rises with difficulty. Four windows per
  business can't show that. I report the pairs and claim nothing.
- **If it fails:** the results are published as found, the view stays out
  of client reports, and the windows and lines aren't moved.

## What a buyer sees

**Holds up.**
> We hid four different quarters from this model and asked it to predict
> each one. It got all four right, including one where your media spend
> changed by two thirds.

**Mixed.**
> The model predicted three of four hidden quarters. It missed July to
> September 2026, when spend changed the most. Take care with plans that move a
> lot of money at once.

**Only easy periods.**
> The model predicted every hidden quarter, but your spend hardly changed
> in any of them. This shows it knows your usual sales. It says little
> about what happens if you change your plan.

**Not assessed.**
> We couldn't run this check: {reason}, for example "it needs at least 117
> weeks of history, and this data has 104".

The report gains one appendix chart: four bars of error, each labelled
Easy, Fair or Hard. It says that actual spend and prices were used for the
hidden weeks, so this isn't a forecast.

## Open decisions

1. **Decision 1: graded or not?** *Recommended: ungraded*, as decided on
   2026-12-13. Any later rule needs its own approval.
2. **Decision 2: what does "changed" compare with?** *Recommended: the 13
   weeks before.* The same weeks a year earlier would suit seasonal plans,
   but it hides a channel that shifts level and stays there.
3. **Decision 3: the 25% and 75% lines.** *Recommended: as above*, with
   the figure always shown beside the word.
4. **Decision 4: the graded holdout's words.** *Recommended: yes*, add its
   difficulty to question 1 in the same release. It needs no refit.
5. **Decision 5: returns at each cut-off.** *Recommended: later.* How far
   each channel's return moves between refits is useful for question 2,
   but it needs an export from a holdout-only PyMC-Marketing fit.
6. **Decision 6: Meridian.** *Recommended: leave out of the first
   version.*

## Assumptions I made

- The 2026-12-13 decision (rolling results are shown, not graded) still
  stands.
- "How much spend changed" is measured per channel and region, so moving
  money between regions counts as change.
- hb can hold out everything after a cut-off and still predict the first
  13 weeks correctly. The code reads that way; case 3 tests it.
- Fit times on shorter histories are taken as no longer than the recorded
  ones.
- The engines rapid-mmm runs may be named here; no other product is.

## Source

- Tashman, L. J. (2000). Out-of-sample tests of forecasting accuracy: an
  analysis and review. *International Journal of Forecasting*, 16(4),
  437–450.

In this repository: [backtesting.md](backtesting.md),
[the holdout lessons](../learnings/holdout-leakage.md) and
[business F](../datasets/business_f.md).
