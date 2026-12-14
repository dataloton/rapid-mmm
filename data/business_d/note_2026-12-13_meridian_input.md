# Note, 2026-12-13: Meridian's input on business D

This note sits beside `grades.json`, `grades_summary.md`, `grades_validation.json`
and `report.json`. None of them is rewritten.

All four pooled `meridian_plan_11c` with `hb_plan` and `pymc_plan` as if the
three fits read the same data. They didn't. hb_plan and pymc_plan read
`weekly.csv` (sha256 d04e1169…). meridian_plan_11c read `meridian_weekly.csv`
(sha256 f9e9a1b4…), a preprocessed version of it:

- one more region-week left out than in the other fits (Calgary, week of
  2025-07-07, 0.05% of revenue);
- four anomaly indicator columns added (the fit's config doesn't list them as
  controls);
- a population column added;
- the awareness column dropped (no fit uses it).

The record is `meridian_plan_11c/data_preprocessing_2026-12-13.json`. From
v0.12, compare_models and grade_models name these changes and leave Meridian
out of same-data agreement.

## What it touches

- **Grades:** TV's agreement used Meridian. Meridian was the outlier (0%
  overlap), so agreement was C. Graded again on hb_plan and pymc_plan alone,
  those two agree on TV (90% overlap). TV's headline grade stays C (set by
  identifiability and the knowledge base), and so does every other channel's
  headline grade. TV's "what would raise it" becomes "run flights in off-peak
  weeks, or run a test" instead of "run a test".
- **Meridian's own grades:** with Meridian out of the pool, its agreement is
  "not assessed" on every channel. A check that can't be done never raises
  a grade (rule of 2026-12-13): not-assessed agreement caps at C, as weak
  agreement would. Meridian's social ROI and curve grades stay C, as
  recorded. "Set by" now reads "agreement not assessed: meridian_plan_11c
  was fitted on a preprocessed version of weekly.csv…". No grade of any
  model changes.
- **Validation:** `grades_validation.json` reads the committed grades, and
  graded again every unit stays at C or D, so its figures don't change.
- **Report:** slide 11 says Meridian sits apart on TV, using the pooled
  grades.

I haven't tested whether the preprocessing causes Meridian's TV difference.
