# Data requirements

What a dataset needs before an MMM is fitted, and how `diagnose_data`
checks it.

- **Templates:** [`templates/data/`](../templates/data/) holds one CSV per
  source. Each has two geos and six weeks: enough to show the shape, too
  short to fit.
- **Consistency:** `tests/test_data_templates.py` keeps this page, the
  templates and the checks in step.

## Shape: one row per geo per week

Every weekly file has the same two key columns:

| Column | Meaning |
|---|---|
| `date` | The week's first day, `YYYY-MM-DD`, the same weekday every week (the templates use Mondays). |
| `geo` | The region, the same spelling in every file. For national data, leave the column and the config's `geo_column` out, or use one geo (for example `national`): both are checked the same way. Any code is kept as written (`NA`, `01`); an empty one is refused, with its row. A config that names a region the file doesn't have is refused too. |

**What `diagnose_data` checks** (`structure.*`):

- Dates are exactly 7 days apart (`structure.cadence`). This names the weeks
  missing from every region, and a week dated on another weekday than the rest.
- Every region has the same weeks (`structure.gaps`). This names the weeks that
  some regions have and others don't.
- No geo-week appears twice (`structure.duplicates`).
- There are no empty cells in the columns used, no negative spend, and the
  outcome is above zero (`structure.values`).
- The config names no region that the file doesn't have
  (`structure.region_names`), in `exclude_geo_weeks`, `event_geo_weeks` or a
  test in `calibration`, `roas_calibration`, `synergy_calibration` or
  `experiment_calibration`. On national data a test may name its region, so hb's,
  PyMC-Marketing's and Robyn's tests are left to the fit.

Any of these **blocks** the fit.

The fit commands refuse a file with a missing week too, whether or not you
ran the check. If a region wasn't trading for part of the period, leave the
region out, or start the data when every region was trading. Don't fill the
weeks before a launch with zero sales: the model would credit the launch to
the spend that started with it, and `rapid-mmm check` refuses a week with no
sales.

**National data** (no region column, or one region) is checked for missing
and repeated weeks against the calendar. With no regions to compare, each week
of the outcome is compared with the weeks around it
([the outcome](#weekly_salescsv-the-outcome)).

**Numbers are plain numbers.** The outcome, spend and control columns are written
like `1234.50`: no thousands separators, currency signs, percent signs or
text. A file with `"1,234.50"` in one of them is refused, by
`rapid-mmm init`, the data check, the experiment tools and the report,
with the column, the first such value and its row. Nothing converts it:
`1,234` is one thousand two hundred and thirty-four in one country and
just over one in another. In a spreadsheet, format the column as Number
with no thousands separator before saving as CSV.

**History** (`structure.history`):

| Weeks | Status | Why |
|---|---|---|
| fewer than 52 weeks | blocks | seasonality can't be told from media |
| 52 weeks to 103 | warns | one year of seasonality to learn from |
| 104 weeks or more | passes (recommended) | |
| 156 weeks or more | passes (ideal) | |

**Monthly data spread over weeks** (`structure.monthly_columns`): a column
that changes only once a month is flagged. If that is how the source works,
declare it under `diagnosis.monthly`.

## The files

### `weekly_media.csv`: spend per channel

| Column | Meaning |
|---|---|
| `date`, `geo` | Keys. |
| `tv_spend`, `search_spend`, `social_spend` | Spend in the week, one column per channel, in the config's `currency`. Zero when off air; never blank. |

Name the columns as you like. The config's `channel_columns` maps each one
to a channel, one column per channel. If a channel's spend is split over
several columns, add them into one column in the file, or keep them as
separate channels. The engines don't add them up: hb and Robyn refuse the
config, and PyMC-Marketing and Meridian stop before sampling with an error of
their own. hb can fit a channel on several columns as creatives
(`creatives.spend_columns`), and adds up their spend for the channel's total.
A channel can't have the same name as a control.
A competitor's spend isn't your media: put it in `control_columns`.

The client report adds all the spend columns belonging to each fitted
channel, including the `creatives.spend_columns` in an hb config. This
keeps the weekly and annual spend figures on the same channel basis as
the exported model's results; it does not change which configs a fitting
engine accepts.

**What `diagnose_data` checks:**

- Whether a column named as a competitor's (`competitor`, `comp_`, `rival`)
  is set as media (`structure.competitor_media`). French `concurrent`,
  `concurrents` and `concurrence` count only with a spend word, as in
  `Dépenses concurrent TV`. This leaves `concurrent_users` alone.
  The check warns and never blocks.
- Whether a week of spend is far above the others, in each region. This needs
  at least 8 other weeks with spend:
  - a channel's week that is more than all its other weeks put together
    **blocks** (`structure.spend_spike`), with the channel's spend columns
    added up. `--skip-check` gets past it, for
    [a burst that is real](commands.md#the-check-before-every-fit);
  - a week of any spend column over 5 times the 90th percentile of its other
    weeks with spend warns (`contents.spend`). A fit prints this warning too.
- Whether spend figures may be missing. Both warn, and neither repeats a
  channel already named for a dark run of 26 weeks:
  - 4 or more weeks of zero in a row, inside a channel that spends in at least
    80% of its other weeks, when that is over twice its longest other pause
    (`contents.zero_runs`);
  - 13 or more weeks of zero before a channel's first spend or after its last,
    when it starts or stops at half its usual level or more, and never paused
    for even half as long (`contents.starts_and_stops`). Regions are added up.
- These rules have [two known gaps](commands.md#what-the-check-can-miss): two
  stretches of missing spend of similar length, and one region's typing mistake
  once the regions are added up.
- Whether each channel's spend varies enough, and is on air often enough,
  to be measured (`identifiability.*`):
  - a dark run of 26 weeks or more;
  - on air under 10% of weeks;
  - within-geo variation (CV) under 0.10.

  The last two warnings show an extra decimal when rounding would put
  the figure at the limit. For example, 15 of 156 weeks reads 9.6%.
  If the extra decimal still leaves the two figures equal, the warning
  says “just under” the limit.

- Whether channels move together (`collinearity.*`):
  - pairs with |r| ≥ 0.5 within geo, or ≥ 0.6 nationally, raw and after
    carryover;
  - VIF over 10;
  - condition number over 30.
- Whether a channel just follows the season (`confounding.demand_following`).

### `weekly_sales.csv`: the outcome

| Column | Meaning |
|---|---|
| `date`, `geo` | Keys. |
| `sales` | The outcome the model explains (revenue or units), above zero every week. The config's `target_column`. |

**What `diagnose_data` checks** (`anomalies`): one-off weeks more than 5
robust standard deviations from what the season, the controls and media
predict.

- A high or low event in a geo is flagged.
- A low one is explained only when a driver you declared under
  `diagnosis.drivers` is at its lowest 5% that week.

That check compares regions. **With one series** (`contents.outcome`), a week
is flagged when it is at least 1.5 times the median of the 4 weeks on either
side of it, or under two thirds of it, and stands more than 5 robust standard
deviations out. A week that moved the same way a year earlier or later is a
season, and isn't flagged. With under two years of data the check can't tell,
and says so.

It also checks, by region or not:

- one week larger than all the others put together (`structure.outcome_spike`).
  This **blocks** the fit, and `--skip-check` doesn't get past it;
- whether the outcome and the spend are in the same units (`contents.units`).
  It warns when revenue is less than the total spend or over 1,000 times it,
  and when a count, such as orders, is more than 10 for every 1 of spend.

### `weekly_controls.csv`: what moves sales besides media

| Column | Meaning |
|---|---|
| `date`, `geo` | Keys. |
| `price` | Average shelf price. |
| `promo_share` | Share of sales on promotion. |
| `temperature` | Weekly average temperature (°C). |
| `holiday` | 1 in holiday weeks, 0 otherwise. The readout check skips weeks of a column whose name contains "holiday". |

These go in the config's `control_columns`. Declare under
`diagnosis.drivers` the ones that can explain a low week (price, promotion,
distribution, stock-outs).

**What `diagnose_data` checks:**

- A control that media explain within regions with R² ≥ 0.3
  (`confounding.mediators`). That control may sit between media and sales,
  or may be planned alongside media. The check warns, never blocks.
- Temperature with |r| ≥ 0.5 against a channel (`confounding.demand_following`).

### `brand_health.csv`: metrics the marketing aims to move

| Column | Meaning |
|---|---|
| `date`, `geo` | Keys. |
| `awareness` | Share of people aware of the brand. |
| `consideration` | Share who would consider it. |

Add any other metric the marketing is meant to move: organic searches,
app installs, site visits.

- **Declare them** under `diagnosis.mediators`. **Do not** list them in
  `control_columns`: they sit between media and sales.
- **Why declaring matters:** the automatic rule misses slow brand stocks.
  On business D, undeclared awareness scored R² 0.13, under the 0.3 bar.
- **What declaring does:** a declared mediator is reported as declared, and
  the readout check counts it as a driver that can move a test region.
- **Monthly survey data:** spread it over the weeks and list the column
  under `diagnosis.monthly` too.

### `experiments.csv`: geo tests already run

One row per go-dark or scale-up test.
`registry.records_from_csv` turns rows into registry records, and checks
each one. A factorial (2×2) test or a creative swap needs a JSON record
instead.

| Column | Meaning |
|---|---|
| `id` | Lower-case letters, digits, `-` or `_`. |
| `design_type` | `go_dark` or `scale_up`. |
| `channel` | The channel tested, as named in the config. |
| `outcome`, `currency` | What the lift is measured in. |
| `start_date`, `end_date` | The first and the last test week (their `date`). |
| `weeks` | Test weeks. |
| `measured_weeks` | Weeks the readout measured, if more than `weeks` (a cool-down). |
| `treatment_geos`, `control_geos` | Geos, separated by `;`. |
| `pre_period_start`, `pre_period_end` | The weeks the readout compared against, ending before the test. The readout check uses them; without them it uses a generic rule (the last 8 weeks in the 40 before the test, outside holiday weeks and other tests). |
| `spend_x` | Weekly spend before the test, for every treated geo: `geo=value;geo=value`. |
| `spend_delta_x` | The weekly change the test made (negative for a go-dark), for every treated geo; 0 where spend didn't change. A geo left out is refused: it would make the return too high. |
| `lift_estimate`, `lift_se` | The measured effect over the measured weeks, in outcome units, and its standard error. |
| `lift_ci_low`, `lift_ci_high`, `lift_ci_level` | Its interval (level 0.9 if blank). |
| `lift_pct` | The effect as a percentage of the treated geos' outcome. If blank, the readout check works it out from the total effect, over what the treated geos would have made in the test's own weeks. The analysis methods scale by the weeks before the test, so where sales moved between the two, the percentage differs from theirs. |
| `source` | Where the result came from. |
| `notes` | Anything a reader needs. |

**What `diagnose_data` checks** (`experiments.*`): whether a readout may
measure more than the test. It looks for three things:

- a measured window that changed since the first revision;
- a pre-trend in the test region's gap to the controls (beyond half the
  lift);
- other drivers that moved in the test region.

### `readiness.json`: what the business knows

The readiness questionnaire records what the data can't say. It sits next
to the config, or is passed with `--readiness`.

- [`readiness_blank.json`](../templates/data/readiness_blank.json) has
  every question, unanswered.
- [`readiness.json`](../templates/data/readiness.json) is answered for the
  templates.

The format is `{"schema_version": 1, "answers": {id: answer}}`. A missing
or `null` answer is unanswered; `"none"` answers a list question.

| id | Question | What `diagnose_data` does with it |
|---|---|---|
| `kpi` | The KPI column and its currency | Checks it against the config's target; fills a missing currency |
| `decision` | The decision the model supports | Records it |
| `brand_metrics` | Brand-health, awareness, consideration or other metrics the marketing aims to move | Declares them as mediators |
| `known_drivers` | Non-media drivers known to move sales | Declares them as drivers, which can explain a low anomaly |
| `business_events` | Dated events: launches, outages, strikes | Marks overlapping anomalies as expected |
| `media_buying` | How media is bought; flights aligned with promotions or seasons | Warns per aligned channel (`confounding.declared_alignment`) |
| `experiments` | Experiments already run (an `experiments.csv`) | Runs the readout check on them |
| `seasonality` | Known seasonality, optionally its columns | Records it; warns if a named column isn't a control |
| `competitor_data` | Competitor data columns | Warns if a named column isn't a control |
| `data_quirks` | Definition changes, tracking breaks, missing periods | Marks dated ones as expected anomalies; lists definition changes |

**What `diagnose_data` checks** (`readiness.questionnaire`): it warns when
there is no file, when questions are unanswered, or when an answer can't
be used (for example a column that isn't in the data). It never blocks.

## Putting it together

Merge the weekly files on `date` and `geo` into one `weekly.csv`:

```python
import pandas as pd
files = ["weekly_media.csv", "weekly_sales.csv", "weekly_controls.csv", "brand_health.csv"]
df = pd.read_csv(files[0])
for f in files[1:]:
    df = df.merge(pd.read_csv(f), on=["date", "geo"], how="outer", validate="one_to_one")
df.to_csv("weekly.csv", index=False, lineterminator="\n")
```

**Config:** [`templates/data/config.json`](../templates/data/config.json)
maps the columns, sets the currency (`structure.currency` warns without
one), and declares the brand-health columns as mediators.

**Check the data:** `rapid-mmm-diagnose config.json`, or the `diagnose_data`
tool. An outer merge leaves gaps empty, so a missing week shows up as a
block rather than vanishing.

**Experiments:** read `experiments.csv` with `registry.records_from_csv` and
`register` each record into `experiments/`, the folder next to the config's
folder (or pass `--experiments`).
