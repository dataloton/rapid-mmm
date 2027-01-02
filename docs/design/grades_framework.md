# Grades a media buyer can act on (0.12.1 item 2)

*Approved 2026-12-20, with the changes recorded in
[DECISIONS.md](../DECISIONS.md#grades-answer-four-questions-and-the-weakest-answer-sets-the-grade-2026-12-20).
Built 2026-12-20 in grades.json, the grade tool and grades_summary.md; the
report and the dashboard follow (the report's wording needs my approval).*

The rules underneath stay as approved
([phase3_evidence.md](../fitting_plans/phase3_evidence.md) and its
amendments). What changes is how a grade is explained and what it tells a
buyer to do. Every channel's grade answers four questions, and the
weakest answer sets the grade.

## The four questions

Each answer word is a label over the level today's rules already compute,
so no grade changes. Within one answer the letter can differ, so the
answer is always shown with its reason beside it: "Mixed: ranges overlap
42%" holds the grade at B, and "Mixed: only one model compared" at C.

| Question | Answer (the letter it holds the grade to) | Today's checks behind it |
|---|---|---|
| **1. Did the model pass its checks?** | **Passed** (A) · **Review** (B: sampler REVIEW; C: holdout check failed or not run, or Robyn, which has no posterior) · **Failed** (D) | Convergence, the holdout check, the Robyn cap. Failed: health FAIL or unknown, a stuck chain or competing modes, priors that imply an absurd media share. |
| **2. Can the data separate this channel?** | **Clear** (A) · **Blurred** (B or C) · **Blind** (D) | Identifiability (data part and prior part) and the data-side knowledge entries. Blurred: little spend variation, a channel moving with another, the data narrowing the prior's range by under 50%, a shared blind spot, a mediator, flighting in high weeks, or the item 3 prior sensitivity. Blind: on air in under 10% of weeks, the data narrowing the prior by under 5%, or a blocking data finding. Too few spend levels lowers the curve grade only, as today. |
| **3. Do the models agree?** | **Agree** (A) · **Mixed** (B: ranges overlap by less than half; C: one model is the outlier, only one model was compared, or the models can't be compared) · **Disagree** (D) | Agreement across engines, with the 2026-12-15 amendment. |
| **4. Has a test confirmed it?** | **Confirmed** (A) · **None** (B: no test, a flagged readout that agrees with the model, or, from 0.12.2, a test too imprecise to confirm it or one the model predicts no clear effect for; C: a test that can't count: confounded readout, partial capture, not aimed at the experiment, or, from 0.12.2, another outcome or currency than the model's, two methods that disagree, or an analysis that failed its own checks) · **Contradicted** (D) | Experiment backing, plus the test-side knowledge entries. Contradicted: a validated test excludes the model, "converged but wrong", a prior that couldn't take in the test. |

**The grade** is the weakest answer: **A Confident, B Likely, C Unclear,
D Unreliable**. There is no points score. A model that fails question 1
stays out of every pool and every headline, as today. Without a test,
question 4 holds every channel at B, so only a test can make a channel A.

## Every answer says what was found, the evidence and the fix

The word alone is never enough. Each answer carries its reason, plus
three short sentences in buyers' language with the run's own numbers.
Here is business F's social channel (from its committed grades):

| Question | Answer | What we found | Evidence | Fix |
|---|---|---|---|---|
| Checks | Passed: both samplers settled | Both models' samplers settled. | R-hat 1.009 and 1.007, no divergent draws. | None needed. |
| Data | Clear: spend varies enough | Social's spend varies enough to measure. | On air every week; spend varies 62% within a region; the data narrowed the starting range by 92–93%. | None needed. |
| Agreement | Mixed: ranges overlap 42% | The two models give returns that only partly overlap. | 1.27–1.63 against 1.48–1.86: an overlap of 42% of the narrower range, under the half that counts as agreeing. | A geo test settles which is closer. |
| Test | None: no test on record | No test has measured social. | No experiment on record. | Run a geo test on social. |

**Grade: B, Likely.** The fix of the weakest answer is the next step.

## Buying actions per grade

Each limit is a share of that channel's current spend, per quarter.

| Grade | Action | Default limit (configurable) |
|---|---|---|
| A Confident | Act on the curves. | Up to 30% of the channel's current spend per quarter. |
| B Likely | Act, in steps. | Up to 15% per quarter. |
| C Unclear | Hold spend; run the fix before moving it. | Up to 5% per quarter. |
| D Unreliable | Don't use this model's figure for budget; fix the model or data first. | 0%. |

When no step raises a D yet, its action is only "Don't use this model's
figure for budget."

The limits live in one file beside `models.json`, and every answer
states the limit it used. The report uses the same limits.

## Leaving an engine out

An analyst can leave an engine out of a channel's grade, with a required
written reason. The exclusion, its reason and the original grade are
shown wherever the grade appears (grade tool, dashboard, report). It
can't bring back a model that failed question 1. It can't raise a grade
above B, since question 4 still applies. With one engine left, question 3
is "Mixed: only one model compared" (C), as today.

## What changes when it is built

grades.json gains a `questions` block per channel (answer, reason,
letter, found, evidence, fix). The existing fields stay for one release.
The report's "What limits this grade" becomes the four answers, in client
wording I approve. The dashboard and grade tool show the same four rows.
Tests: on C, D, E and F every grade is byte-identical to today's, every
answer is shown with its reason, and every answer has the three
sentences.
