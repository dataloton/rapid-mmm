# Design note: fits pooled in one report share their data, or say how they differ

*Draft, 2026-12-12. Design only, no code. v0.11 plan item 6
([plan](../fitting_plans/v0.11_plan.md)). The choices marked **Decision**
are open.*

> **Correction, 2026-12-13.** I was wrong below that "no script here
> builds" business C's `meridian_weekly.csv`. `scripts/business_c_meridian.py`
> (`meridian_csv`) builds it: `weekly.csv` plus `population` = 1. Rebuilt
> from `weekly.csv`, it gives `a5d95057…` byte for byte. In v0.12 the step
> lives in `rapid_mmm.derived_data`, and a dated note records it beside
> the export. `compare_models` and `grade_models` rebuild the file and
> check both fingerprints before counting the fit as fitted on
> `weekly.csv`. Business D's Meridian input is a preprocessed file, not a
> derivation: it is named and left out of same-data agreement
> ([DECISIONS](../DECISIONS.md)). The text below is kept as written.

## The problem, with business D's numbers

Business D's report pools three fits: Hierarchical Bayesian and
PyMC-Marketing on `weekly.csv` (data fingerprint `d04e1169…`) and
Meridian on `meridian_weekly.csv` (`f9e9a1b4…`). Every export records its
fingerprint (`model_info.data_fingerprint`), but only the dashboard reads
it. It refuses the comparison: D's page has no Compare tab, and its
Overview says the models were fitted on different files. The report and
the grades read no fingerprint, so they pool all three without a word:
- the headline ranges and scenario curves;
- slide 11 ("Meridian sits apart from the other models on TV");
- A7b ("the largest split is TV, where Meridian would add 825k and
  Hierarchical Bayesian cut 960k");
- the grades' agreement component (D's TV: "outlier", grade C).

The files differ less than the fingerprints suggest. On all 2,808
region-weeks (18 regions × 156 weeks), revenue, every spend column and the
five controls are identical. What differs:
- **masks:** all three fits mask on_southwest's three outage weeks
  (2024-09-02 to 2024-09-16; 0.08% of revenue), and Meridian also masks
  ab_calgary on 2025-07-07 (CAD 261,373; 0.05% of revenue);
- **columns:** Meridian's file adds four anomaly indicators (one per
  masked week) and population, and `weekly.csv` carries awareness, which
  no fit uses as a control (it's a mediator).

So the pooling is sound. But nothing checked that, and the report can't
tell this case from one where the revenue differs.

**Business C has the same gap, and it can't be checked.** Its report
pools Meridian (`meridian_before`, fingerprint `a5d95057…`, file
`meridian_weekly.csv`) with Hierarchical Bayesian, PyMC-Marketing and
Robyn (`9646150f…`, `weekly.csv`). C's `meridian_weekly.csv` isn't in the
repository, isn't git-ignored, and no script here builds it. It was
presumably made on the cloud machine for the Meridian run. Its contents
can't be compared from this repository. Since v0.11.x the run
file's note shows on A19 and the dashboard's Overview, but that is text
an analyst wrote, not a check.

## Proposed rule

Wherever fits are pooled (the report's headline ranges, scenario curves,
slide 11 and A7b; the grades' agreement component):
1. **Same fingerprint:** pass, as on business E today (all four of E's
   exports share `89cce34a…`).
2. **Different fingerprints:** compare the files themselves, through each
   fit's config (`csv_path`, `exclude_geo_weeks`, the columns it uses):
   - revenue, weeks or regions differ → **stop the run** with the files
     and the first difference named;
   - a spend or control column the fits use differs → a warning on every
     pooled slide ("Meridian's TV spend differs from the others' in 12
     region-weeks") and in the grades' agreement reason;
   - only masks or unused columns differ → pass, and **list the masks
     beside the pooled figures**: a footnote on slide 11, A7b and the
     headline slide ("Meridian also leaves out AB Calgary, week of
     2025-07-07: 0.05% of revenue").
3. The masks are read from the configs, not from the run file's note. A
   mask the configs hold but the run file doesn't mention is still shown.
   The note stays as the analyst's explanation.
4. The dashboard uses the same check, so it no longer refuses a
   comparison the report makes. On D it would show a Compare tab with the
   mask footnote. **Decision 1:** whether the dashboard adopts the
   report's rule (proposed), or the report adopts the dashboard's (no
   pooling across files: D's slide 11, A7b and TV's agreement grade would
   drop Meridian, leaving two engines).

**Decision 2:** what counts as "used columns" for each engine. Meridian's
controls sit in its config under its own key, and the anomaly indicators
it adds are masks in another form. Proposed: every column the config
names, plus the target, date and region columns.

**Decision 3:** the size above which a mask difference stops being a
footnote and becomes a warning (proposed: 1% of revenue; D's is 0.05%).

**Decision 4:** a pooled fit whose data file is absent (business C's
Meridian; also any git-ignored file in CI). Proposed: a warning on every
pooled slide ("Meridian was fitted on a different file that isn't here,
so its data can't be checked against the others'"), never a silent pass.
The cleaner fix is to commit C's `meridian_weekly.csv`, or the script
that builds it from `weekly.csv` (a data change).

## What it changes on E and D

- **E:** nothing. One fingerprint across all four exports.
- **D, report:** grades and numbers unchanged. Slide 11, A7b and the
  headline slide gain the Calgary footnote. A19 keeps the run file's note.
- **D, dashboard:** under decision 1 as proposed, a Compare tab appears
  (TV: Meridian is the outlier, as slide 11 says) with the same footnote,
  and the "Not compared" note on the Overview goes.
- **Business C:** under decision 4 as proposed, slide 11, A7b and the
  headline slide warn that Meridian's data can't be checked. No grade
  changes; C's run file has no grades.
- **Sample A:** none of its exports records a fingerprint, so there is
  nothing to compare. It is pooled as before. The dashboard warns only
  when some models record one and others don't.

## Tests (each must fail once)

- D: the check passes with the Calgary mask listed, and slide 11, A7b and
  the headline slide carry the footnote. Break: drop the mask from
  Meridian's config in a copy, and the footnote must go.
- A copy of D with one region-week's revenue changed in
  `meridian_weekly.csv` stops the report with that region-week named.
- A copy with one spend value changed warns on every pooled slide.
- A copy that leaves out a week stops the report.
- E passes with no footnote.
- C warns that Meridian's file is absent. Break: treat an absent file as
  a pass.
- The masks come from the configs: a copy of D's run file with the note
  removed still shows the Calgary footnote.
