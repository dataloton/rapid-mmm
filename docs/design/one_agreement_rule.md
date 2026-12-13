# Design note: one agreement rule for slide 11, the grades, A7b and Compare

*Draft, 2026-12-12. Design only, no code. v0.11 plan item 7
([plan](../fitting_plans/v0.11_plan.md)). The choices marked **Decision**
are open.*

## The problem, with E's and D's numbers

Four places tell a reader whether the models agree on a channel. The
verdict comes from one function (`compare.channel_verdict`: two engines
agree when their 90% ROI intervals overlap by at least 50% of the
narrower one; `_outlier` names one engine apart from the others, who
agree). The wording, though, is made in four places:

| Where | E, TV | E, CRM (and seven more) | D, audio |
|---|---|---|---|
| Slide 11 (models cross-checked) | "Meridian apart" | "too wide to compare" | "agree" |
| Grade reason (`grades.json`) | "ROI intervals overlap by 20% of the narrower one (less than 50%)." | "ROI is too uncertain in hb_fit, pymc_likelihood and meridian_fit to compare …" | "… overlap by 51% … (at least 50%)." |
| Dashboard Compare summary | "Hierarchical Bayesian and PyMC-Marketing agree on TV; Meridian is the outlier (…)" | "… too uncertain in at least one model to call." | no Compare tab (different data files) |
| A7b (allocation) | "agree" | "agree" | "disagree" |

What a reader sees:
- **E, TV:** slide 11 says Meridian sits apart. The grade's reason
  quotes the smallest pairwise overlap (hb–Meridian, 20%) with "less than
  50%", which reads as plain disagreement, though the verdict is "outlier"
  (C, not D). The pairs are hb–PyMC-Marketing 100%, hb–Meridian 20% and
  PyMC-Marketing–Meridian 22%.
- **E, TV in A7b:** "agree". A7b asks a different question: whether each
  engine's own optimum moves the channel the same way (same direction,
  sizes within a factor of 1.5). So "agree" on A7b and "Meridian apart" on
  slide 11 are both right, but the shared word makes them look
  contradictory.
- **D, audio:** "agree" on slide 11 (51% overlap), "disagree" on A7b
  (the plans move it in different directions). On D's TV, slide 11 says
  "Meridian apart" (0% overlap) and A7b "disagree", the largest split:
  Meridian would add 825k, Hierarchical Bayesian cut 960k.
- The grade reasons name models by key (`hb_fit`), not by label. They
  live in `grades.json` and the grading tool's output; no slide or page
  quotes them today, so this is the wording an analyst reads, not a
  client.

## Proposed rule

1. **One verdict, one set of words, for the ROI question.** Slide 11, the
   grade reason, the dashboard's Channels tags and the Compare summary
   all word a channel's verdict through `compare.named_verdict` /
   `agreement_tag` / `agreement_clause` (slide 11 and the Channels tab
   already do). The grade reason keeps its numbers but leads with the
   verdict and names the pair that sets it. E, TV: "Meridian sits apart:
   its interval overlaps Hierarchical Bayesian's by 20% and
   PyMC-Marketing's by 22% (agreeing needs 50%); those two overlap by
   100%." Model names come from the run file's labels.
2. **A7b keeps its own question in its own words.** Its verdicts
   describe plans, not returns: "same move", "same direction, different
   size" and "opposite moves". The column becomes "Plans". The slide's
   footnote says the ROI verdict is on slide 11. **Decision 1:** these
   three words (or others), since they change the slide's headline counts'
   wording ("The engines' plans make the same move on six channels …").
3. **One function decides; no surface decides on its own.** Grading, the
   report and the dashboard read the verdict from `channel_verdict` on
   the same set of models. Where the sets differ (the report pools fits
   the dashboard refuses to compare, D today), the surface says so rather
   than show a verdict from a different set. See the
   [data-fingerprint note](pooled_fits_data_fingerprint.md).

**Decision 2:** whether the grade reason may change wording in place in
the committed `grades.json` (a regenerated file, not a historical record)
or only on the next grading run.

## What it changes on E and D

No verdict and no grade changes. The rule changes words, not thresholds.
- **E:** TV's grade reason names Meridian as the outlier with all three
  overlaps; the eight "too wide to compare" channels read the same in all
  three ROI places; A7b's headline becomes "The engines' plans make the
  same move on six channels, the same direction on two and opposite moves
  on two; the largest split is out of home …".
- **D:** the same grade-reason rewording (TV: Meridian apart, 0%). A7b's
  TV row reads "opposite moves" beside slide 11's "Meridian apart", and
  audio "opposite moves" beside "agree", which no longer reads as a
  contradiction.
- Slides that change: A7b only (headline, verdict column, footnote), on
  every run with two or more engines (sample A, C, D, E). Slide 11 is
  unchanged. `grades.json` and `grades_summary.md` change in their reason
  text only. The snapshot diff is read before re-recording, as for the
  minus signs.

## Tests (each must fail once)

- For every run (sample A, C, D, E) and every channel, the verdict phrase
  in slide 11's tag, the grade reason, the dashboard's Channels tag and
  the Compare summary sentence come from one call to `named_verdict`.
  Break: reword one surface by hand.
- A7b's verdict column uses only its three plan words and never "agree"
  or "disagree". Break: put "agree" back.
- Grade reasons use the run file's labels: no model key appears in a
  grade's agreement reason. Break: drop the labels.
- E's TV grade reason names both overlaps with Meridian and says
  "Meridian sits apart". Break: quote only the minimum overlap.
