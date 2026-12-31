# Dashboard

The static dashboard, its tabs and how to build it. Back to the
[README](../README.md).

## Overview

**Live: [dataloton.github.io/rapid-mmm](https://dataloton.github.io/rapid-mmm/)**
(sample A's synthetic models, generated to illustrate one story, not
fitted on data).

[![The Channels tab: ROI and marginal ROI for each channel with 90% intervals (for Robyn, the range across its models), one row per model](images/dashboard-channels.png)](https://dataloton.github.io/rapid-mmm/)

`rapid-mmm-dashboard` turns the same exports the server reads into one
self-contained HTML page, for people who'd rather look than ask. Tabs:

- **Overview:** each model's engine, period, health verdict, total spend,
  incremental outcome and ROI with intervals.
- **Channels:** ROI and marginal ROI as forest plots (estimate and 90%
  interval, or Robyn's range across models, one row per model), where the
  outcome comes from (baseline, channels, synergy), and which channels were
  calibrated with a lift test.
- **Response curves:** each channel's smooth curve with its band (90% from the
  posterior draws, or Robyn's range across models) and today's spend marked;
  a curve that isn't concave is flagged on its card.
- **Scenario planner:** a slider per channel; the change in outcome, its
  interval and P(gain) (for Robyn, how many models show a gain) update as you
  move them. When total spend changes, it also shows what is left after the
  extra spend (or with the spend saved), with its own interval and P(gain).
- **Optimiser:** the best split of today's budget with each channel limited
  to ±10%, ±20% or ±30%, or with no limit, with the plan that's best on
  average and the cautious one (best 10th percentile) side by side. A page
  with grades also offers "By grade" (each channel within its grade's
  buying limit, as `optimize_budget` does by default) and opens on it;
  without grades it opens on ±30%. Each plan states its limit and the
  channels held at it. Tight limits often bind, and then the two plans are
  the same (as for Meridian and Robyn at ±10-30%). For Meridian with no limit, the cautious plan moves about \$7.6k
  back into TV, giving up \$450 of expected gain to raise the 10th-percentile
  gain from \$16.0k to \$19.1k. Each plan shows spend per channel, expected
  gain and interval, P(gain) and the 10th-percentile gain.
- **Model comparison:** the `compare_models` verdicts (with pairwise verdicts
  and the outlier when there are three or more models), ranking, budget
  conflicts and summary. When a model read a copied or prepared data file, the
  tab says so in the client report's words; `compare_models` names the files.
- **Other evidence** (only when a benchmark or MTA is loaded): the held-out
  weeks' actual outcome against each MMM's prediction and the no-media
  forecast with its 90% band (the outcome-only ARIMA dotted), with each
  model's MAPE, R² and verdict, or why the two can't be compared (when they
  read different files, `get_model_health` names the files); and the MTA
  cross-check as bars of MTA ROAS ÷ MMM ROI per channel and method on a log
  scale around 1, with MTA's caveats above it and TV marked "not measurable
  by MTA".
- **Creative effectiveness** (hb models with creatives): each creative's
  effect per unit of spend against its channel's average creative, as a
  forest plot with a reference line at 1, flagged creatives drawn hollow;
  and the attribute effects (format, length, message).
- **Model health:** verdicts, warnings, checks, fit metrics and what media
  adds, or that a model couldn't be compared with the no-media forecast.

The live page holds both samples, with a **Dataset** switcher in the header:
"Sample business A: 3 engines" (the default) and "Sample business B: hb
with geo and creatives" (`?data=b`). For a geo-level model a **Geo** picker
appears beside it, naming each region as the run file does (`region_labels`;
without one, the key in words, as in the report): choosing a geo
(`?geo=north`, the key) shows that geo's own ROI,
curves, scenario planner and optimiser; the comparison and benchmark stay
national and their tabs are hidden at geo level. An estimated synergy gets
its own card on the Channels tab: its lift, interval, P(synergy > 0) and
whether it was estimated or supplied.

A **Language** menu in the header writes the page in English or French
(`?lang=fr`), keeping the tab, dataset and region. The numbers are the
same in both. What an engine or an analyst wrote in English (Meridian's
review messages, a note on why a model was left out) stays in English and
is marked "(en anglais)", as is any sentence of rapid-mmm's own tools that
the catalogue doesn't have yet. The page opens in the run file's or
`workspace.json`'s language, or `--lang`'s; `--langs en` carries English
alone, and then there is no menu.

Build it for your own exports:

```bash
pip install -e .
rapid-mmm-dashboard --models data/private/models.json --out site
# or one export folder, or name=folder pairs:
rapid-mmm-dashboard --models "meridian=exports/q2_meridian,pymc=exports/q2_pymc"
# or several datasets on one page, with a switcher (ID, label, models):
rapid-mmm-dashboard --out site \
  --dataset a "Sample business A: 3 engines" data \
  --dataset b "Sample business B: hb with geo and creatives" data/hb/models.json
# or a report run file: its models under the report's names, and its grades,
# registered experiments and readout checks (truth files are refused)
rapid-mmm-dashboard --run data/business_e/report.json --out site
```

A model whose [health verdict](model_health.md) is "Not reliable" is left out
of every number and chart, as in the report. The overview names it and the health tab lists its
failing checks. When no model passes, the page shows only the health tab.

A page has one currency: the one its models name, or the run file's when none of
them names one. A model that names none is read in the others' currency. Models
in two different currencies stop the page, since it compares their amounts and
doesn't convert them, and so does a run file that names another currency than
its models ([how to correct one](commands.md#report)). A model left out for its
health stops nothing.

With `--run`, the page also shows:
- **Grades:** each channel's evidence grade beside its ROI, marginal ROI and
  curve, and what would raise it, or why nothing does yet. Without a grades
  file these say "not graded".
- **Experiments tab:** the run file's registry, worded as the report's
  experiments register.
- **Calibration:** each channel's calibration names its test and how it
  was used, or why the test was refused.
- **Data notes:** the run file's `"notes"` (a text or a list of texts) at
  the top of the Overview, as the report's A19 shows them in its
  footnotes. Business D's says which weeks the models leave out. Notes are
  for the client: region names and dates in words, no export, region-key
  or file names (a test checks every committed run file).

On any page, a model whose holdout isn't clean (Meridian and Robyn leak
the held-out weeks) carries "holdout not clean" beside its ROIs and fit
figures.

Then open `site/index.html`, or host the folder anywhere static. With no
`--models` it uses the same lookup as the server (`MMM_MODELS`,
`MMM_DATA_DIR`, then the samples). `--title` sets the page title.
Model and channel names are shown with their usual spelling (`pymc` as PyMC,
`tv` as TV, `paid_social` as Paid social); the data in the page keeps the
names from your exports.

How it stays honest:

- **One source of numbers.** Every figure is the output of the same
  `results.py` and `compare.py` calls the MCP tools make, embedded in the page
  as JSON. A test checks the embedded JSON equals the tools' answers.
- **The planner's maths is ported once.** Moving a slider runs a JavaScript
  port of `run_scenario` (curve interpolation, synergy, per-draw totals and
  quantiles) in [`dashboard_assets/mmm.js`](../src/rapid_mmm/dashboard_assets/mmm.js).
  A parity test runs it under Node on 240 budgets across the sample models,
  each read three ways (smooth curves, straight-line curves, and draws as
  model-selection spread), and on the hb sample nationally and in one geo
  (estimated synergy with its own lift on each draw), plus 1,500 interpolation cases on random concave,
  S-shaped and edge-case curves, and checks every number against Python to
  within 1e-9. CI requires Node, so
  this test can't be skipped there.
- **No data leaves the page.** The only outside request is Chart.js 4.6.2
  from jsDelivr, pinned by version and integrity hash; a Content Security
  Policy blocks everything else. Without it (offline, say) the charts are hidden
  and the numbers are still in the tables.
- **Readable by everyone.** Light and dark themes (following the system, with
  a toggle), the Okabe-Ito colour-blind-safe palette, models told apart by
  marker shape and label as well as colour, verdicts as text with a symbol,
  a table behind every chart, a one-line takeaway above each, keyboard
  navigable tabs, and a single-column layout on phones.

The live page is rebuilt from `data/` and deployed to GitHub Pages by
[`.github/workflows/pages.yml`](../.github/workflows/pages.yml) on every push to
`main`. `site/` is git-ignored. Don't publish a dashboard of real results to a
public site: the data is embedded in the page.

## A count, such as orders

When the outcome is [a count](engines.md#the-outcome-money-or-a-count), only
spend has a currency. The page calls the outcome by its column's name
("incremental orders") and gives a return per unit of spend three digits, since
one euro may bring a hundredth of an order. The models don't know what an order
is worth, so there is no break-even line, no "P(ROI > 1)" column, and no figure
after the extra spend. The MTA cross-check shows conversions per unit of spend
in place of MTA's ROAS.

An export can say `revenue` for a column of orders: one from before 0.12.4, or a
Meridian one whose config doesn't settle it. The page then shows a count, and a
note above the tabs says so. The page may go to anyone, so
[how to settle it](engines.md#the-outcome-money-or-a-count) is printed by the
command that builds it, and is in a scheduled refresh's summary.

An export from before 0.12.4 doesn't name its column. The page looks for it in:

1. the `data_profile.json` in the export folder, which fits write from 0.12.2;
2. the model's own fit config, `configs/<name>.json` beside that folder, where
   `rapid-mmm init` puts it;
3. the `"config"` that a run file names for all its models.

With none of them, it shows money. For a Meridian export, the second or the third
has to be a Meridian config. Nothing else shows whether Meridian counted the
orders and had a price for them (`"non_revenue"` with `revenue_per_kpi`), which
puts its results in revenue.
