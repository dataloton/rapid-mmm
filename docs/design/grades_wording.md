# The four answers in the report and the dashboard (0.12.1, grades PR 2)

*Approved 2026-12-21 with the edits below folded in. Numbers are from the
committed `data/business_f/grades.json` and `data/business_e/grades.json`
(origin/main 6a0bbdb). Nothing in `grades.py`, `grading.py` or the
exporters changes in this PR; the report and the dashboard read
`headline[channel]["questions"]`, `grade_words`, `next_step` and `buying`.*

## The standing line

Wherever a grade appears (each channel deep dive, the executive summary's
grade key, A19, the dashboard's grade header and evidence view):

> A grade measures the evidence behind a number, not the chance that it's right.

## Buying action per grade (report and dashboard)

The limit is read from `buying.limit_pct`; "(default)" becomes "(your limit)"
when `buying_limits.json` sets it.

| Grade | Line shown |
|---|---|
| A, Confident | Move up to 30% per quarter, in the direction the models agree on. |
| B, Likely | Move up to 15% per quarter, in steps, or run a test to unlock more. (When a test already confirms it: "…, or {next step, lower-cased} to unlock more.") |
| C, Unclear | Move spend at most 5% per quarter until the next step is done. |
| D, Unreliable | Don't move spend on this figure: fix the model or the data first. (When no step raises it yet, 0.12.4: "Don't move spend on this figure.") |

## Report: a channel deep dive

The deep dive's grade paragraph ("What limits this grade: …") becomes a
four-row table, then the grade, the buying line, the next step and the
standing line. The answer word and letter come from grades.json, except
that the report says "No test yet" where grades.json says "None" (a bare
"None" reads as a stray value on a slide; decided 2026-12-21, report only:
grades.json and the dashboard keep "None"). The table is its own page,
right after the deep dive (layout approved 2026-12-21). The
reason, what we found and the fix are the report's client wording, keyed
by the reason (a reason with no client wording stops the report, as today).
Models and channels use the report's labels; no model ids, R-hat, WMAPE,
"prior" or "calibration".

**Business F, Social: B, Likely**

| Question | Answer | What we found | What would settle it |
|---|---|---|---|
| Did the models pass their checks? | **Passed**: their estimates settled | Both models' estimates settled, and each forecast 10 of the 12 weeks it hadn't seen within its range. | Nothing needed. |
| Can the data separate this channel? | **Clear**: its spend varies enough to measure | On air every week; spend varies 62% within a region; the data narrowed the models' starting range by 92–93%. | Nothing needed. |
| Do the models agree? | **Mixed**: their ranges only partly overlap | Hierarchical Bayesian 1.27–1.63 per $1 against PyMC-Marketing 1.48–1.86: they overlap by 42% of the narrower range; agreeing needs half. | A geo test settles which is closer. |
| Has a test confirmed it? | **No test yet**: no test on record | No test has measured social yet. | Run a geo test on social. |

Move up to 15% per quarter, in steps, or run a test to unlock more.
Next step: run a geo test on social. It would settle which model is closer
and confirm the return.

Next steps are actions. When several answers hold the grade, the report
says "Start with:" (the fix of the first, the question `next_step` names)
then "Also needed:" (each other answer at the grade's letter, with its
fix); answers that ask for the same action are said once, so F's social
has one geo test that settles both. Answers above the grade's letter show
"Nothing needed". When no step raises the grade yet, "Next step:" says "none
yet." and why, and any other step comes under "Also needed:" (0.12.4).

**Business E, Online video: C, Unclear** (all four answers at C)

| Question | Answer | What we found | What would settle it |
|---|---|---|---|
| Did the models pass their checks? | **Review**: not yet checked on unseen weeks | The models were fitted on every week, so none were left out to check their forecasts. | Refit leaving out the last weeks, and check the forecast for them. |
| Can the data separate this channel? | **Blurred**: it moves with other media, in high-sales weeks | On air in 56% of weeks; its spend moves with TV, Streaming video, Paid social, Display and Out of home; its flights fall in high-sales weeks; the data narrowed the starting range by only 14%. *(Built: 14%, as grades.json says; the draft's 21% was a model whose narrowing doesn't hold the grade.)* | Vary its spend more, by region or over time, and run flights in off-peak weeks, or run a test. |
| Do the models agree? | **Mixed**: too uncertain to compare | Each model's range is wider than its estimate itself (Hierarchical Bayesian 0.28–3.56, PyMC-Marketing 0.20–2.32, Meridian 0.39–3.76), so the models are too unsure to compare. | A geo test settles which is closer. |
| Has a test confirmed it? | **Set aside** | Test e-olv-heavy-up-ontario wasn't used to adjust the models. Its result's 90% range includes zero, and it may have measured more than online video's own effect. | Re-read or rerun that test, or run a new geo test on online video. |

Move spend at most 5% per quarter until the next step is done.
Start with: refit leaving out the last weeks, and check the forecast for them.
Also needed: vary its spend more, by region or over time, and run flights in
off-peak weeks, or run a test; run a geo test on online video, to settle
which model is closer; re-read or rerun the set-aside test, or run a new
geo test on online video.

## Dashboard: the evidence view

Per channel, one card: the grade chip and words ("B · Likely"), the buying
line, the standing line, then the four questions as rows (word chip coloured
by its letter, the reason beside it, the fix). Each row opens to "What we
found" and the evidence, per model. The dashboard keeps the analyst wording
(decided 2026-12-14): it shows grades.json's own `reason`, `found`,
`evidence` and `fix` (R-hat, holdout WMAPE included), relabelled (model and
channel names through the page's labels). On a phone the rows stack as
cards with `data-label`, so the text is the same at every width.

## Words kept off client slides

Add to `ANALYST_TERMS` in `tests/test_report.py`: `identifiab`,
`posterior`, `calibrat`, `\bpriors?\b`. Today they reach A15 ("Set aside in
the registry before calibration"), A16 ("the grades' identifiability
check") and A19 (the grade key), so the PR rewords A15 and A16 and lets
A19 name them, as it does R-hat. A19's grade key and the deep-dive
headline ("usable (B)") take the new words: Confident, Likely, Unclear,
Unreliable.

## The grade words on every other slide (approved 2026-12-21)

The older words go from the business and appendix slides too. The grade
key reads Confident, Likely, Unclear, Unreliable. "Not decision-grade" was
read as any grade below A, so it isn't mapped to one word: each
sentence names the channel's own grade from grades.json, "graded
Unreliable (D)" in a sentence or "(graded Unreliable, D)" after a name
(`rules.graded`, `rules.grade_tag`). Where a sentence covers several
channels it names each one's grade. Grade C's hedge is "probably", not
"likely", which is now B's word. The cover and roadmap say "the tests that
turn unclear answers into decisions". A17's "usable with caution" is the
health standard's and stays; Robyn's figures "can only show direction".
A test (`test_no_slide_calls_a_channel_by_another_grade`) fails on any of
the old words and on a grade word said of a channel whose grade differs;
a count ("four of the six are graded Unreliable (D)") is checked only
against how many channels have that grade.

## Follow-ups (done 2026-12-22)

- The set-aside reason reads as two facts in grades.json and the
  dashboard too: "Set aside: test <id> wasn't used to adjust the models.
  Its result's 90% range includes zero."
- `next_step` and `raise_grade` come from one list, the weakest answers'
  fixes ([DECISIONS](../DECISIONS.md#what-raises-a-grade-comes-from-the-four-answers-2026-12-22)).

A test checks every reason code grading can give has client wording.
