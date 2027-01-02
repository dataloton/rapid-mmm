# Tools

Every MCP tool the server offers, with real outputs from sample A's
synthetic models. These were generated to illustrate one story, not
fitted on data. From 0.12 the default sample is business F, whose models
were fitted. Every field of every answer, with its type and meaning, is in
[tool responses](tool_responses.md). Back to the [README](../README.md).

## Overview

| Tool | Returns |
| --- | --- |
| `list_models()` | The models loaded, their kind (`mmm`, `benchmark` or `mta`), engine, period and health verdict; the first MMM is the default. Engines set up and not fitted yet are named with their fit commands |
| `compare_models(models?, max_change_pct?, objective?, min_prob_gain?)` | Per channel, every model's ROI, mROI and contribution with intervals and an agree / disagree / inconclusive verdict (with three or more models, pairwise verdicts and the outlier); ranking, optimiser directions, holdout fit and a summary; with evidence loaded, what media adds and the MTA cross-check, outside the verdicts |
| `get_mta_crosscheck(method?, evidence?, models?)` | Per channel, MTA ROAS by attribution method against each MMM's ROI, the ratio, its reading and MTA's caveats; offline channels are "not measurable by MTA" |
| `list_channels()` | The model's channel names, as a plain list in alphabetical order |
| `get_model_health()` | How far to trust the model: a plain-English verdict, warnings, R-hat, in-sample and holdout fit, the model's quality checks and, with a benchmark loaded, what media adds |
| `get_model_summary(geo?)` | Totals, synergy (with its interval and P(synergy > 0) when estimated), the health verdict and per-channel spend, incremental outcome, ROI and mROI, with intervals |
| `get_channel_roi(channel, geo?)` | ROI and marginal ROI for one channel, with intervals, P(ROI > 1), whether a lift test calibrated it, any model warnings, a flag if its curve isn't concave and the channel's synergies |
| `get_channel_contribution(channel?, geo?)` | Share of total outcome from each channel, each synergy and baseline |
| `run_budget_scenario(budget, geo?)` | Predicted change for a new spend per channel, with interval and P(gain); what is left after the extra spend; and, with several models loaded, every model's answer and whether they agree |
| `optimize_budget(total_budget?, min_spend?, max_spend?, max_change_pct?, objective?, min_prob_gain?, geo?)` | The spend split that maximises predicted outcome (`"mean"`) or the 10th percentile of outcome (`"p10"`), optionally only among plans with P(gain) ≥ `min_prob_gain` |
| `get_creative_effectiveness(channel?)` | hb only: each creative's effect per unit of spend against its channel's average, with interval, P(above average) and a plain reading; flagged creatives; attribute effects (such as 15s vs 30s) |
| `diagnose_data(config, experiments?, currency?, strict?, readiness?)` | Before any fit: is the data ready? Seven groups of checks plus the readiness questionnaire, each with a status, a plain finding and knowledge-base entries; a verdict (ready, ready with caution, not ready) and a short summary |
| `readiness_questionnaire(config, answers?, group?)` | The questions about what the data can't say, one group at a time; given answers, checks them, writes `readiness.json` next to the config and returns the rerun diagnosis's verdict and summary. Answers are saved only for a config inside the models folder or rapid-mmm's user folder; asking works for any config |
| `grade_models(dataset?, exports?, configs?, diagnosis_config?, uncalibrated?, out_dir?)` | Evidence grades A–D per model and channel and each channel's headline; writes `grades.json` and `grades_summary.md` (by default into `grades_output/`; the folder must be inside the models folder or rapid-mmm's user folder) and returns the summary and where to start: channels by spend share, each with the one action that would raise its grade, or with "None yet." and why |
| `design_experiment(design?, channel?, channels?, creatives?, weeks?, spend_change_pct?, geos?, rope?, seed?, register_as?, planned_on_air?, planned_weekly_spend?, cooldown_weeks?, diagnosis_config?, fold_strategy?)` | A geo test (go-dark, scale-up, creative swap or 2×2 factorial): matched groups, pre-period balance, each model's expected effect and a placebo check of how likely a clear answer is; optionally registered as planned. Worked designs in [experiments.md](experiments.md) |
| `recommend_next_measurement(weeks?, objective?, channels?, fixed_cost?, fold_strategy?)` | Candidate tests ranked by how much they'd cut the models' disagreement (or uncertainty) per unit of cost, or listed without a rank when the outcome isn't revenue ([experiments.md](experiments.md)) |
| [`list_experiments(channel?)`](#list_experiments-and-get_experiment) | Every registered test, latest revision: design, dates, geos per group, the lift with its interval, and the methods' verdict and reliability when recorded |
| [`get_experiment(experiment_id)`](#list_experiments-and-get_experiment) | One test in full: spend change, lift, notes, pre-period and every earlier revision |
| [`analyze_experiment(experiment_id, start_date?, end_date?, methods?, register?, source?, aa?)`](#analyze_experiment) | Reads a test from the geo data with PyFixest and CausalPy, says whether they agree, and registers the result as a new revision |
| [`get_run_history(channel?, model?)`](#get_run_history) | Each model's recorded fits and exports, and the estimates that moved further than their interval between runs |

The tools that read one model (`list_channels`, `get_model_summary`,
`get_channel_roi`, `get_model_health`, `get_channel_contribution`,
`get_creative_effectiveness`, `run_budget_scenario` and `optimize_budget`)
also take an optional `model`, the name of a loaded MMM; it defaults to the
first one. The `geo` argument is for a geo-level model (the hb engine): the
answer uses that geo's own curves, spend and synergy, and starts with a
`"geo"` field. Without it, answers are national. Benchmark and MTA folders are evidence, not models: a channel,
scenario or optimiser tool called with one says so and points to the tool
that uses it. When more
than one model is loaded, answers start with a `"model"` field naming it.
A model's answer from the bundled default sample starts with a
`"sample_note"` saying it is about a made-up business. `list_channels`, a
plain list, can't carry it, and the experiment registry and run history
hold your own records, so they don't.

When the export has posterior draws, results carry `*_ci` fields: the 90%
credible interval by default (`ci_level` in `model_info.json`). For a Robyn
export (`"uncertainty_kind": "model_selection"`) the `*_ci` fields are the
range (min to max) across its models, and probabilities become counts:
`models_with_roi_above_1` and `models_with_gain`, such as
`{"count": 12, "of": 15, "text": "12 of 15 models"}`. Every answer says which
it is in its `uncertainty` field. Without draws, the same tools return point
estimates and say so. A count, such as orders, has no `probability_roi_above_1`:
1 isn't its break-even. Its `roi_note` says what the ROI counts.

The examples below are real outputs from the synthetic data, rounded, with the
`"model"` field left out until [`compare_models`](#compare_models).

## `get_model_health`

*"Can we trust this model?"*

```jsonc
// call
{}

// result (checks, per-set fit and the benchmark's notes shortened)
{
  "verdict": "Usable with caution",
  "explanation": "The model passed the critical checks, but some results need a closer look before you act on them.",
  "warnings": [
    "Convergence: Max R-hat is 1.040 (beta_m): above 1.01, so the chains aren't fully converged; run longer chains before trusting the intervals.",
    "High variance: TV's ROI posterior is wide; consider an experiment to narrow it."
  ],
  "status": "REVIEW",
  "health_score": 82.0,
  "max_r_hat": 1.04,
  "fit": { "national": {
    "train": { "r_squared": 0.93, "mape": 0.055, "wmape": 0.052 },
    "test":  { "r_squared": 0.82, "mape": 0.087, "wmape": 0.076 }
  } },
  "holdout": true,
  "holdout_window": { "dates": [["2026-05-04", "2026-06-29"]] },
  "channel_warnings": { "tv": ["High variance: its ROI is very uncertain."] },
  "calibrated_channels": ["search"],
  "checks": [
    { "name": "Convergence", "status": "REVIEW", "message": "Max R-hat is 1.040 (beta_m): above 1.01, ...", "channels": [] },
    { "name": "High variance", "status": "REVIEW", "message": "TV's ROI posterior is wide; ...", "channels": ["tv"] }
  ],
  "what_media_adds": {
    "benchmark": "sample-arima-benchmark",
    "against": "ARIMAX(1, 0, 1) on price_index, promo, no media",
    "comparable": true,
    "mmm":      { "mape": 0.087, "r_squared": 0.82 },
    "no_media": { "mape": 0.140, "r_squared": 0.34 },
    "mape_improvement": 0.379,
    "verdict": "better",
    "text": "meridian predicts held-out weeks 38% more accurately than a forecast using the same controls but no media (holdout MAPE 8.7% vs 14.0%).",
    "outcome_only": { "label": "ARIMA(1, 1, 0), outcome only", "mape": 0.210, "r_squared": -0.54, "mape_improvement": 0.586 }
  }
}
```

The verdict (Healthy, Usable with caution, Not reliable or Unknown) is the
worst of the model's own figures, the checks in its export and the engine's
overall status. The client report and the dashboard read the same one. What
each verdict means, with every threshold, is in
[What a model's health verdict means](model_health.md).

Convergence follows one standard for every MCMC engine
([`health_rules.py`](../src/rapid_mmm/health_rules.py); see
[validation](validation.md#convergence-one-standard-for-every-engine)): it
replaces whatever the engine or an older export judged R-hat, divergences
and ESS by, and the result states it in `convergence_standard`. Since
v0.9 the Meridian sample's R-hat of 1.04 is a review (it passed under
Meridian's own 1.2 limit); the verdict was already "Usable with caution".

For Meridian, the checks come from its `ModelReviewer` (convergence, baseline,
posterior predictive check, goodness of fit and per-channel ROI checks) and
the fit metrics from `Analyzer.predictive_accuracy()`. PyMC-Marketing has no
equivalent review, so its exporter builds three checks itself: convergence
(R-hat), divergent transitions and goodness of fit. When the model was fitted
with a holdout, the fit is split into `train` and `test`, and the test numbers
are the ones that show whether the model predicts weeks it hasn't seen.
Channels a check flags also carry the warning in `get_channel_roi`. The
verdict is a screen, not a sign-off: it summarises the model's own checks
against fixed thresholds, so a "Healthy" model can still be wrong if, say,
an important driver is missing from the data.

**What media adds.** With a [no-media benchmark](evidence.md#no-media-benchmark-arima)
loaded, `what_media_adds` sets the model's holdout MAPE against a forecast
that uses the same controls but no media, over the same held-out weeks. The
verdict is **better** when the MMM's MAPE is at least 5% lower, **about the
same** within ±5%, and **worse** otherwise. Anything but "better" adds a
warning, and a model that would be "Healthy" becomes "Usable with caution".
The MMM saw the held-out weeks' actual spend and controls, so beating the
benchmark is necessary, not sufficient, evidence that the media effects are
right: the benchmark rules models out, it can't rule them in. With a short
holdout (8 or 9 weeks) the MAPE gap is noisy, which is why "about the same"
covers ±5%. It isn't comparable when the two held out different weeks or read
different data. The copy with a population column that `init` makes for Meridian,
when the data has none, counts as the same data as long as rapid-mmm can rebuild
it from the forecast's file. When it can't, the answer says why. When the forecast
kept weeks that the model left out of its fit (`exclude_geo_weeks`), `weeks_note`
says how many and in which regions, or in how many regions above five. A model that
doesn't beat the forecast has that sentence among its warnings too.

A real case of the benchmark doing its job: the Robyn fit saved in
`tests/fixtures/robyn_3_12_1` is deliberately under-trained, a quick test
run of 300 iterations × 2 trials where Robyn's guidance (and this exporter's
default) is 2,000 iterations × 5 trials. Robyn itself reports that it hasn't
converged. Set against a real statsmodels benchmark fitted on the same 44
training weeks of the test data in [`tests/fit_data.py`](../tests/fit_data.py):

```jsonc
{
  "against": "ARIMAX(0, 1, 0) on price_index, no media",
  "mmm":      { "mape": 0.057, "r_squared": -0.23 },
  "no_media": { "mape": 0.048, "r_squared": -0.39 },
  "verdict": "worse",
  "text": "robyn predicts held-out weeks 18% less accurately than a forecast using the same controls but no media (holdout MAPE 5.7% vs 4.8%). Its media effects are not helping it predict: don't rely on its channel results until that's explained.",
  "outcome_only": { "label": "ARIMA(0, 1, 0), outcome only", "mape": 0.099, "mape_improvement": 0.42 }
}
```

Against the outcome's own history alone the model looks fine (42% better);
against the same controls without media it loses, and the benchmark flags it.
That is a verdict on this under-trained fit, not on Robyn: a model that
hasn't converged shouldn't be trusted, and the benchmark catches it even
without reading Robyn's convergence messages. Comparing the benchmark with a
properly trained Robyn fit is the meaningful test.

## `get_channel_roi`

*"Is TV actually paying back?"*

```jsonc
// call
{ "channel": "tv" }

// result
{
  "channel": "tv",
  "spend": 200000,
  "incremental_outcome": 270000,
  "roi": 1.35,
  "mroi": 0.72,
  "roi_definition": "switch_off",
  "incremental_outcome_ci": [184058, 395192],
  "roi_ci": [0.920, 1.976],
  "mroi_ci": [0.270, 1.193],
  "probability_roi_above_1": 0.905,
  "own_effect": {
    "label": "Own effect only: the channel's own response curve, synergy excluded (hb's own-effect ROI). Not comparable with other engines' ROI.",
    "incremental_outcome": 240000, "roi": 1.2, "mroi": 0.64,
    "roi_ci": [0.770, 1.826], "mroi_ci": [0.239, 1.098]
  },
  "ci_level": 0.9,
  "currency": "USD",
  "period": "2026-01-01/2026-06-30",
  "calibration": {
    "calibrated": false,
    "note": "Not calibrated: this channel's ROI comes from the model alone."
  },
  "model_warnings": ["High variance: its ROI is very uncertain."],
  "curve_shape": {
    "concave": true,
    "draws_not_concave": 5,
    "note": "tv's estimated curve is concave, but 5 of 200 posterior draws give a curve that is not concave."
  }
}
```

The point estimate says TV returns \$1.35 per dollar, but the interval runs
from \$0.92 to \$1.98, and there's about a one-in-ten chance it doesn't pay
back at all. `mroi` (marginal ROI) is the return on the *next* dollar, which is what
matters for budget decisions: at \$0.72, TV is past the point where more spend
pays back. Meridian's review flags the same thing in `model_warnings`.
`curve_shape` appears only when something isn't concave: here the estimate is,
but a few draws aren't (see [Smooth response curves](#smooth-response-curves)).

Search, by contrast, was calibrated with a lift test, so its answer says so:

```jsonc
// get_channel_roi({ "channel": "search" }), calibration field
"calibration": {
  "calibrated": true,
  "experiments": [{ "experiment_roi": 3.3, "standard_error": 0.45,
                    "start_date": "2026-03-02", "end_date": "2026-04-12",
                    "total_spend": 40000.0, "kpi_type": "revenue" }],
  "note": "Calibrated with experiment: lift test ROI 3.30 (SE 0.45), 2026-03-02 to 2026-04-12. The model's ROI prior for this channel was built from this test."
}
```

Meridian's own search ROI (3.5, interval 2.88 to 4.13), the quantity the
test calibrated, sits close to the test's 3.3, which is what you'd hope to
see: the prior came from the experiment and the data didn't pull far away
from it. The tool's `roi`, 3.8 (3.18 to 4.43), is switch-off ROI: it adds
the TV × search synergy supplied with the sample model.

### Which ROI: switch-off, and own effect

Every ROI and mROI the tools report, and every comparison, MTA cross-check
and budget decision, uses one definition: **switch-off ROI**, the outcome
lost if the channel were switched off for the whole period, per unit of its
spend. Engines without a synergy term (Meridian, PyMC-Marketing, Robyn)
report exactly this, since their channel effects absorb any synergy. hb
models a TV × search synergy separately, so its switch-off ROI adds that
synergy to the channel's own effect; `roi_definition` says `"switch_off"`
on every answer. For a channel in a synergy, `own_effect` gives the channel's
own curve alone, labelled, and not comparable with other engines.

Switch-off ROI can be *lower* than own-effect ROI: when the estimated synergy
is negative, switching the channel off also removes a negative term. In hb's
sample, TV in the north geo has own-effect ROI 1.15 but switch-off ROI 1.06.

Contributions and revenue splits (`get_channel_contribution`, the summary's
totals) keep each channel's own effect plus a separate synergy line, so the
shares add up to 100%. Switch-off outcomes overlap by the synergy, so they
are never summed.

## `run_budget_scenario`

*"What if we move \$50k from TV to search?"*

```jsonc
// call: channels you leave out keep their current spend
{ "budget": { "tv": 150000, "search": 150000 } }

// result (abridged)
{
  "total_current_spend": 380000,
  "total_scenario_spend": 380000,
  "total_change": 41899,
  "total_change_ci": [12311, 71289],
  "probability_change_positive": 0.97,
  "channels": [
    { "channel": "search", "scenario_spend": 150000, "change": 80000,  "change_ci": [60493, 101023] },
    { "channel": "social", "scenario_spend": 80000,  "change": 0,      "change_ci": [0, 0] },
    { "channel": "tv",     "scenario_spend": 150000, "change": -38973, "change_ci": [-64914, -19883] }
  ],
  "interactions": [
    { "channels": ["tv", "search"], "current_outcome": 30000, "scenario_outcome": 30872, "change": 872 }
  ]
}
```

At the same total budget the shift adds about \$42k, and it does so in 97% of
posterior draws. The synergy barely moves, because TV's lower response and
search's higher response roughly cancel out.

**When total spend changes.** `total_change` is before the extra spend, so
it can rise while the budget loses money: on the bundled sample, \$50,000
more on TV brings in \$40,442 with probability 1.0. The answer therefore
also gives `spend_change`, `net_change` (the change in revenue less the
extra spend, or plus a saving), `net_change_ci`, and
`probability_net_positive` (for Robyn, `models_with_net_gain`), and a
`net_note` that says it in words. Judge the budget by those. They don't
take off what the products sold cost you. They are given only when the
outcome is revenue; for orders or another KPI, `net_note` says the spend
can't be taken off it. It says the same, and why, when an export calls a
column of orders `revenue` and
[nobody chose that](engines.md#the-outcome-money-or-a-count).

**Every model's answer.** With several models loaded, `every_model` puts
the same budget to each of them, whichever `model` you named, and starts
with a verdict:

| `verdict` | What it means |
| --- | --- |
| `agree` | Every model says the same direction, and no range includes zero |
| `same direction, not certain` | The same direction, but at least one model's range includes zero, or a model gives no range |
| `same direction, different size` | The same direction, with ranges that don't all overlap |
| `not clear` | Some say it gains and some that it loses, but their ranges overlap (or a model gives none), so they don't contradict each other |
| `disagree` | Some say it gains and some that it loses, and the ranges of at least two on different sides don't overlap |
| `not comparable` | The models were fitted on different data, cover different periods, currencies or outcomes, or start from different spend |
| `one model only`, `no model to rely on` | Too few models can be used |
| `no change` | The budget is today's |

The figure judged is the net one when total spend changes, else the change
in the outcome. A model that fails its health checks, has no diagnostics,
lacks a channel or its response curve, or was fitted on a prepared version
of the others' data is named in `not_counted` with the reason. Each row's
`range_is` says what its range means: a credible interval, or for Robyn the
smallest to largest of its models, which isn't statistical uncertainty. A
range from one model or draw is a single estimate and counts as none. Two models
start from different spend when their current spend on these channels
differs by more than 5% of the move itself. When Robyn is among the models that
count and kept weeks that another of them left out, `text` says so.

For the bundled sample's \$50,000 from TV to search:

```jsonc
{
  "every_model": {
    "verdict": "disagree",
    "text": "The models disagree on this budget: meridian (+163,173), pymc (+48,623) and hb (+24,461) say it gains revenue; robyn (−11,942) says it loses revenue. …",
    "models": [ { "model": "meridian", "health_verdict": "Usable with caution", "total_change": 163173, … }, … ],
    "not_counted": {}
  },
  "total_change": 163173, …
}
```

**Outside the data.** Exports from v0.9 record each channel's weekly spend
over the training weeks (`spend_range`, and `spend_range_geo` per geo). A
scenario scales every week of a channel by scenario / current, so its
implied average on-air week is that ratio times the observed mean on-air
week. When that falls above the highest week or below the lowest on-air week
observed (nationally, or the geo's own for a geo), the channel's row gets
`extrapolation` and the answer an `extrapolation_note`: the prediction rests
on the prior for the curve's shape, not on data. Switching a channel off
isn't flagged if it was ever off in the data. hb's curve-shape signals add
`curve_shape` to a channel's row: for a shape that isn't identifiable (too
few spend levels), on any move ("don't trust predictions at other spend
levels; a scale-up test would help"); for one only weakly identified, on
moves over 20% ("returns near current spend are reliable; large moves rely
partly on assumptions"). `optimize_budget` builds its answer the same way,
so plans carry the same flags, the same net figures when `total_budget`
isn't today's, and every model's answer to the plan: it is the best split
for the model asked, and another model may say it loses money.
`min_prob_gain` is judged after the extra spend, on the same figure the
answer shows (`scores.share_with_net_gain`), when the outcome is money and
`total_budget` isn't today's. `net_warning` says when a plan's chance of
leaving more money is under the floor or within 5 points of it. An outcome
that isn't money has no net figure, so its floor is on the gain itself, and
`net_warning` says the spend isn't counted.

## `optimize_budget`

*"What's the best split for today's budget?"*

```jsonc
// call: no limit given; sample A has no grades file, so each channel stays within ±30% of its share of the budget
{}

// result (abridged)
{
  "total_scenario_spend": 380000,
  "total_change": 39114,
  "total_change_ci": [10336, 72633],
  "probability_change_positive": 0.97,
  "channels": [
    { "channel": "search", "current_spend": 100000, "scenario_spend": 130000 },
    { "channel": "social", "current_spend": 80000,  "scenario_spend": 104000 },
    { "channel": "tv",     "current_spend": 200000, "scenario_spend": 146000 }
  ],
  "optimizer": {
    "objective": "mean",
    "objective_value": 819114,
    "scores": { "mean_gain": 39114, "p10_gain": 16758, "share_with_gain": 0.97 },
    "total_budget": 380000,
    "budget_reachable": true,
    "unallocated": 0,
    "bounds": { "search": [70000, 130000], "social": [56000, 104000], "tv": [140000, 260000] },
    "max_change": { "given": null, "share": 0.3, "default": true,
                    "read_as": "no grades file: each channel may move up to +/-30% from its share of the budget.",
                    "measured_against": "the requested budget times each channel's share of today's spend",
                    "by_channel": { "search": { "grade": null, "limit_pct": 30 },
                                    "social": { "grade": null, "limit_pct": 30 },
                                    "tv": { "grade": null, "limit_pct": 30 } },
                    "limits": { "A": 30, "B": 15, "C": 5, "D": 0 }, "limits_from": "default",
                    "grades_file": null,
                    "at_limit": { "search": "raise", "social": "raise" } },
    "limit_note": "No grades file was found, so each channel's spend stays within 30% of its current share of the budget (max_change_pct to change it). Held at the limit, where the model would go further: search (raised 30%), social (raised 30%)."
  }
}
```

**The change limit.** With no `max_change_pct`, each channel's limit is its
evidence grade's buying limit (A 30%, B 15%, C 5%, D 0%, or the values in
`buying_limits.json` beside `models.json`), from the headline grades: the
`grades.json` that `grade_models` last wrote by default for these models
(`grades_output/`, or rapid-mmm's user folder for the bundled sample), else
the one in the models folder. The grades must be for the models loaded now:
each loaded model must be a graded export (the same folder, found from the
graded folder the file names, or the same export name and engine where that
folder can't be found), fitted on the same data (the data fingerprint
`grade_models` records beside each export, from 0.12.1, equals the loaded
model's). Grades for other models are ignored: every channel keeps ±30%,
`max_change.grades_mismatch` says why, and `limit_note` starts "Grades on
file (…) are for other models (…); using 30%". Grades with no fingerprints
(written before 0.12.1) can't be confirmed: the same 30%, with
`max_change.grades_unconfirmed` true and "can't be confirmed for these
models" in the note; grading again adds them. A channel the
grades don't list, or every channel when there is no grades file, keeps
±30%, and `limit_note` says so.
A channel the grades list without a grade (no model passes health) gets D's
limit, and the note says why. When the grades rest on one engine, the note
also says "One model: agreement not checked", and
`max_change.agreement_unchecked` holds that label
([why](DECISIONS.md#two-engines-are-the-minimum-for-more-than-likely-2026-12-23));
with an explicit `max_change_pct` no grade is shown, so neither is it. The
buying limit is written as a step per
quarter; the optimiser reads it as how far the plan may move each channel. On
business F search is graded C and the other three channels B. The note reads
"Each channel's spend stays within its grade's limit of its current share of
the budget (A 30%, B 15%, C 5%, D 0%; max_change_pct to change it)." and names
each held channel with its limit and grade, such as "search (raised 5%, grade
C)". A D channel
stays at today's share of the budget. `max_change.by_channel` gives each
channel's grade and limit, and `share` is the limit when every channel has the
same one (null when they differ).

Each channel's limit is measured against its share of the requested budget:
the total budget times the channel's share of today's spend. That is Google
Meridian's fixed-budget rule (its default, `spend_constraint_lower` and
`spend_constraint_upper`, is 0.3). At today's budget it means the limit
applied to current spend; at a bigger or smaller budget every channel is
scaled first, so any total budget is reachable and the limit sets how far the
mix shifts. One departure from Meridian, whose fixed budget is spent in full:
a channel's floor is the limit below the smaller of its share and its spend
today, so part of a bigger budget can be held back when `min_prob_gain` asks
for it, and the default never forces a plan that loses money after spend.
`max_change_pct` sets one limit for every channel instead (`20` or `0.2` for
±20%), or `"none"` removes it. `limit_note` states the
limit in plain words and names the channels held at it: that's where the
model would move further. When an explicit limit together with `min_spend`,
`max_spend` or the curves' ends can't reach `total_budget`, the answer is the
closest plan inside them, with `budget_reachable` false and a `warning` that
says so.

Leave `total_budget` out to re-split current spend, or set it to plan a bigger
or smaller budget. `min_spend` and `max_spend` pin individual channels, for
example a contractual TV minimum.

**Risk-aware plans.** The default plan (`"objective": "mean"`) is the best on
average. Two options trade some of that for safety, both scored on the draws
rather than the point curve:

- `"objective": "p10"` maximises the 10th percentile of total outcome across
  draws: the plan whose bad case is least bad.
- `"min_prob_gain": 0.9` keeps only plans that beat current spend in at least
  90% of draws, then maximises the mean among them. (Maximising P(gain) on
  its own would reward tiny moves that are almost sure to gain almost
  nothing, so it's a floor rather than an objective.) With another
  `total_budget`, "beat" counts the change in spend: the plan has to leave
  more money than today's does. Part of a bigger budget can then stay
  unspent (`unallocated`), because spending it would take the plan under
  the floor. If no plan found reaches the floor, it is dropped: you get the
  plan with the best average gain after the extra spend, with `"p10"` too.
  `min_prob_gain_reached` is then false, and
  the `warning` gives the highest share any plan found reaches
  (`highest_probability_found`).

The draw-based searches start from the better of the mean plan and current
spend and move budget between pairs of channels in steps from 1/50 to 1/1000
of the budget; on the samples each takes under 0.1 seconds. A grid search
finds a very good plan, not a proven best one, and the `min_prob_gain`
floor ranks plans on the point-estimate curve within the floor. Here is the PyMC
sample, the model most bullish on TV, with each channel limited to ±20%:

| Plan | Search | Social | TV | Expected gain (90% interval) | P(gain) | 10th-percentile gain |
| --- | --- | --- | --- | --- | --- | --- |
| `mean` | 89,310 | 64,000 | 226,690 | +12,317 (−4,809 to +31,855) | 88% | −1,912 |
| `p10` | 98,430 | 64,000 | 217,570 | +11,337 (−2,221 to +25,914) | 91.5% | +1,650 |
| `mean`, `min_prob_gain` 0.95 | 102,230 | 68,560 | 209,210 | +7,775 (+20 to +15,513) | 95% | +1,218 |

The cautious plan gives up about \$1k of expected gain to turn a 10th
percentile loss into a gain, by moving less money into TV, the channel the
model is least sure about. The floor goes further. Every result names the
objective it used in `optimizer.objective` and reports all three scores, so
plans can be compared. The Meridian sample at ±30% gives the same plan under
every objective, because its moves are already pinned at the limits;
without a limit its plans differ (see [Dashboard](dashboard.md)).

## `get_channel_contribution` and `get_model_summary`

`get_channel_contribution()` splits the \$2.5M of revenue into baseline
(\$1.72M, 68.8%), each channel (search 14.0%, TV 9.6%, social 6.4%, each with
an interval) and the TV × search synergy (\$30k, 1.2%). Pass
`{ "channel": "tv" }` for a single channel.

`get_model_summary()` returns totals (spend \$380k, incremental revenue \$780k,
overall ROI 2.05 with a 90% interval of 1.72 to 2.48), the health verdict
(`"model_health": "Usable with caution"`), the calibrated channels and the
`get_channel_roi` figures for every channel in one call.

## `compare_models`

*"Do our models agree?"*

```jsonc
// call: every loaded model by default
{ "max_change_pct": 0.3 }

// result (abridged; search and social rows shortened)
{
  "models": [
    { "model": "meridian", "health_verdict": "Usable with caution", "uncertainty_kind": "posterior", "posterior_draws": 200 },
    { "model": "pymc", "health_verdict": "Healthy", "uncertainty_kind": "posterior", "posterior_draws": 200 },
    { "model": "robyn", "health_verdict": "Healthy", "uncertainty_kind": "model_selection", "posterior_draws": 0, "pareto_models": 15 }
  ],
  "basis": "Switch-off ROI for every model: the outcome lost if the channel were off for the whole period, per unit of its spend, including any synergy the channel is part of. Meridian, PyMC-Marketing and Robyn report this directly; hb adds its synergy to the channel's own effect. hb's own-effect ROI is not compared. The optimiser runs on each model as loaded, synergy included.",
  "roi_definition": "Switch-off ROI: ...",
  "synergy": { "meridian": [{ "channels": ["tv", "search"], "source": "input", "lift": 30000.0 }], "pymc": null, "robyn": null },
  "warnings": [
    "robyn's interval is the range across the Pareto-optimal models Robyn kept (model-selection spread, not a posterior), so overlap with a posterior interval compares different kinds of uncertainty. Read it as a rough guide.",
    "meridian's switch-off ROI for the channels in tv x search includes a synergy supplied with the model (from an experiment or another model), not one it estimated.",
    "The holdout fit of meridian and robyn is not clean (see the fit caveats), so it looks slightly better against pymc than it is.",
    "robyn predicts held-out weeks no more accurately than a forecast using the same controls but no media (holdout MAPE 9.0% vs 8.7%): its media effects add little to the fit. Treat its channel results with caution."
  ],
  "ci_level": { "meridian": 0.9, "pymc": 0.9, "robyn": "range across models" },
  "channels": [
    { "channel": "search", "roi_overlap": 0.748, "verdict": "agree", "...": "..." },
    { "channel": "social", "roi_overlap": 0.942, "verdict": "agree", "...": "..." },
    {
      "channel": "tv",
      "models": {
        "meridian": { "roi": 1.35, "roi_ci": [0.920, 1.976], "mroi": 0.72, "roi_definition": "switch_off", "share_of_total": 0.096 },
        "pymc":     { "roi": 2.8, "roi_ci": [2.288, 3.475], "mroi": 2.18, "roi_definition": "switch_off", "share_of_total": 0.224 },
        "robyn":    { "roi": 1.3, "roi_ci": [0.760, 1.915], "mroi": 0.60, "roi_definition": "switch_off", "share_of_total": 0.104 }
      },
      "roi_overlap": 0.0,
      "verdict": "disagree",
      "reason": "ROI intervals overlap by 0% of the narrower one (less than 50%).",
      "pairwise": { "meridian vs pymc": "disagree", "meridian vs robyn": "agree", "pymc vs robyn": "disagree" },
      "outlier": "pymc"
    }
  ],
  "ranking": { "same_order": false, "swapped_pairs": [["social", "tv"]] },
  "optimizer": {
    "objective": "mean",
    "channels": [
      { "channel": "search", "directions": { "meridian": "increase", "pymc": "decrease", "robyn": "increase" }, "verdict": "conflict" },
      { "channel": "social", "directions": { "meridian": "increase", "pymc": "decrease", "robyn": "increase" }, "verdict": "conflict" },
      { "channel": "tv",     "directions": { "meridian": "decrease", "pymc": "increase", "robyn": "decrease" }, "verdict": "conflict" }
    ]
  },
  "fit": {
    "holdout_window": { "dates": [["2026-05-04", "2026-06-29"]] },
    "test": { "meridian": { "r_squared": 0.82, "mape": 0.087 }, "pymc": { "r_squared": 0.86, "mape": 0.079 },
              "robyn": { "r_squared": 0.87, "mape": 0.083 } }
  },
  "benchmark": { "arima": { "forecast": "ARIMAX(1, 0, 1) on price_index, promo, no media",
    "models": { "meridian": { "verdict": "better", "mape_improvement": 0.379, "...": "..." }, "...": "..." } } },
  "mta": { "mta": { "...": "as get_mta_crosscheck" } },
  "summary": "The models agree on search and social. meridian and robyn agree on tv; pymc is the outlier (meridian 1.35 (0.92 to 1.98); pymc 2.80 (2.29 to 3.47); robyn 1.30, range 0.76–1.91 across 15 models). Their budget advice conflicts on tv: meridian would decrease it, pymc would increase it, robyn would decrease it. Search and social conflicts follow from tv (meridian would increase them, pymc would decrease them, robyn would increase them): the models rate them alike, but with the same total budget, moving money into or out of tv means taking it from or giving it to the other channels. They rank channels differently (meridian: search > social > tv; pymc: search > tv > social; robyn: search > social > tv). Before moving budget on tv, run a lift test there (for example a geo holdout) and add the result to every model's calibration, then compare again. Other evidence, not part of the verdicts: Against arima's no-media forecast, meridian and pymc predict held-out weeks better (meridian 38%, pymc 44% lower MAPE); robyn does not beat arima's no-media forecast; MTA credits search more (1.4–2.1× the MMMs' ROI) and credits social less (0.1–0.7×); tv is not measurable by MTA."
}
```

Three engines tell a clearer story than two: all of them agree on search and
social, and on TV two of them (Meridian and Robyn, with different methods and
different kinds of uncertainty) agree that it's near saturation while PyMC
sees it far from it. That doesn't make the majority right, but it says where
to aim the next experiment. `objective` and `min_prob_gain` are passed to
every model's optimiser.

How each channel's verdict is reached, in order:

| Verdict | When |
| --- | --- |
| **inconclusive** | In at least one model, the ROI interval is wider than the ROI itself, so that model can't say much about the channel |
| **agree** | Every pair of models' ROI intervals overlap by at least half of the narrower one |
| **disagree** | Otherwise |

Without posterior draws, point ROIs within 25% of each other count as agreeing,
and the `reason` says so. The overlap of mROI and contribution intervals is
reported too, for context. For a Robyn model the interval in each rule is its
range across models, including in the inconclusive rule. With three or more
models, `pairwise` gives each pair's verdict, and when exactly one model
disagrees with all the others while they agree among themselves, `outlier`
names it and the summary says so.

A few rules keep the comparison fair:

- **Switch-off ROI, each model as loaded.** Every model's ROI rows and its
  optimiser run use the model as loaded, synergy included. Engines without a
  synergy term absorb any synergy into their channel effects, so switch-off
  ROI with synergy is the like-for-like quantity. `synergy` lists each
  model's synergies and whether they were estimated or supplied, and a
  warning names any supplied one. A model whose ROI uses another definition
  is refused, not compared. `curves_only: true` adds a secondary view on
  channel curves alone, without synergy, labelled as not the verdict.
- **Same holdout window.** Holdout fit is shown side by side only when every
  model held out the same weeks; otherwise you get a warning instead of
  numbers that look comparable but aren't.
- **Warnings** flag models covering different periods, currencies or outcomes,
  different current spend on a channel, a channel that some model doesn't
  include, and models whose health verdict is "Not reliable" or "Unknown". A
  model without a channel the others have gives no budget advice to compare,
  since it splits its budget over fewer channels. When Robyn or the no-media
  forecast kept weeks that another model left out of its fit
  (`exclude_geo_weeks`), a warning says how many and in which regions, or in how
  many regions above five.
- **Knock-on conflicts.** With the same total budget, if one model moves money
  into a channel it has to take it from another. When the models rate that
  other channel alike, as with search and social here, the summary says in
  one sentence that those conflicts follow from the real disagreement and
  doesn't suggest testing them.
- **Ranges read as ranges.** A Robyn model's ROI appears in the summary as
  "1.30, range 0.76–1.91 across 15 models", never in the brackets used for
  credible intervals.
- **Evidence stays outside the verdicts.** The `benchmark` and `mta`
  sections and the summary's last sentence never change a channel verdict,
  the ranking or the optimiser; a model that doesn't beat the no-media
  forecast gets a warning.

## `get_mta_crosscheck`

*"Does our click data back up the MMMs?"*

```jsonc
// call
{}

// result (abridged: one MMM per ratio, rounded)
{
  "evidence": "mta",
  "source": "paths: mta_paths_sample.csv",
  "period": "2026-01-01/2026-06-30",
  "methods": ["last_click", "linear", "markov", "shapley"],
  "caveats": [
    "MTA is correlational: it credits the touchpoints on converting paths, not the conversions a channel caused, ...",
    "MTA over-credits lower-funnel channels such as search, which sit close to the conversion, and under-credits upper-funnel ones that start the journey.",
    "MTA can't see offline media (TV, radio, out of home) or untracked touchpoints, so those channels are not measurable by MTA, which is not the same as having no effect."
  ],
  "warnings": ["MTA channels not mapped to any MMM channel, left out: email."],
  "channels": [
    { "channel": "search", "measurable": true,
      "mta": { "last_click": { "spend": 100000, "roas": 7.12 }, "linear": { "roas": 6.08 },
               "markov": { "roas": 5.43 }, "shapley": { "roas": 6.80 } },
      "mmm": { "meridian": { "roi": 3.8, "roi_definition": "switch_off", "roi_ci": [3.18, 4.43] }, "...": "..." },
      "ratio": { "last_click": { "meridian": 1.87 }, "linear": { "meridian": 1.60 },
                 "markov": { "meridian": 1.43 }, "shapley": { "meridian": 1.79 } },
      "reading": { "last_click": { "meridian": "MTA credits more" },
                   "markov": { "meridian": "similar" }, "...": "MTA credits more" } },
    { "channel": "social", "measurable": true,
      "mta": { "last_click": { "roas": 0.11 }, "linear": { "roas": 0.90 },
               "markov": { "roas": 1.38 }, "shapley": { "roas": 0.38 } },
      "ratio": { "last_click": { "meridian": 0.05 }, "linear": { "meridian": 0.45 },
                 "markov": { "meridian": 0.69 }, "shapley": { "meridian": 0.19 } },
      "reading": { "markov": { "meridian": "similar" }, "...": "MTA credits less" } },
    { "channel": "tv", "measurable": false,
      "mmm": { "meridian": { "roi": 1.35 }, "pymc": { "roi": 2.8 }, "robyn": { "roi": 1.3 } },
      "note": "not measurable by MTA: no tracked touchpoints, as is usual for offline media. This is not evidence of zero effect." }
  ],
  "summary": "Compared with the MMMs, for search, MTA ROAS is 1.4–2.1× the MMMs' ROI across methods (MTA credits more); for social, MTA ROAS is 0.1–0.7× the MMMs' ROI across methods (MTA credits less). tv is not measurable by MTA. MTA is correlational and over-credits lower-funnel channels, so read this as a cross-check, not a verdict.",
  "note": "Ratio = MTA ROAS / MMM ROI (...). Above 1.5: MTA credits more; below 0.67: MTA credits less. Cross-check evidence only: never part of the models' agreement verdicts."
}
```

This is the usual pattern, and the synthetic paths were made to show it:
search sits at the end of journeys, so path-based credit gives it more than
the MMMs find it causes; social starts journeys, so last-click barely sees it
(0.05×), Shapley on conversion rates gives it 0.19× because journeys with
only social rarely convert, and even Markov, the most generous to it, gives
it less. TV leaves no
clicks, so it's left out rather than shown as zero. When an MMM's outcome
isn't revenue, the ratio uses MTA conversions per unit of spend. A ratio far
from 1 is expected for search and social, and doesn't by itself say which
side is right; only an experiment does.

## `readiness_questionnaire`

Asks what the business knows and the data can't say, and records it in
`readiness.json` next to the fit config. That file is the source of truth;
`diagnose_data` reads it (see
[data requirements](data_requirements.md#readinessjson-what-the-business-knows)).

**The questions** come in four groups:
- the business: `kpi`, `decision`;
- what moves sales: `brand_metrics`, `known_drivers`, `business_events`;
- media and tests: `media_buying`, `experiments`;
- context and data quirks: `seasonality`, `competitor_data`, `data_quirks`.

**How a call works:**
- Without `answers`, the tool returns the next group with an unanswered
  question, or the group named by `group`.
- With `answers` (one group, or every answer at once), it checks them
  against the data.
- If an answer in this call can't be used, nothing is written, and the
  tool returns the problems with those questions again.
- Otherwise the answers are merged into the file, `diagnose_data` reruns
  with it, and the tool returns the verdict, the summary and the next
  group.

Real outputs on a copy of business D's diagnosis config. The first call
asks the first group:

```json
{"status": "asking", "group": "the business",
 "questions": [{"id": "kpi",
                "question": "Which column is the KPI the model explains, and in what currency is money recorded? Answer {\"column\": ..., \"currency\": ...}.",
                "feeds": "checked against the config's target; the currency fills a config without one"},
               {"id": "decision", "...": "..."}]}
```

Answering the first two groups at once:

```json
{"answers": {"kpi": {"column": "revenue", "currency": "CAD"},
             "decision": "next year's budget split",
             "brand_metrics": ["awareness"], "known_drivers": ["distribution_acv"],
             "business_events": [{"what": "store systems outage", "first_week": "2024-09-02",
                                  "last_week": "2024-09-16", "geos": ["on_southwest"]}]}}
```

```json
{"status": "saved", "verdict": "ready with caution",
 "next": {"group": "media and tests", "questions": ["..."]},
 "questionnaire_check": {"status": "warn",
   "finding": "Unanswered: media buying, experiments, seasonality, competitor data, data quirks. Used: brand metrics Awareness declared as mediators; known drivers Distribution ACV declared; 1 dated event expected; decision: next year's budget split."},
 "summary": ["The data can be modelled with caution: 9 findings to weigh, none blocking.",
             "...",
             "2 anomalous events the known drivers don't explain: ab_calgary 2025-07-07 (high, +44%); on_southwest 2024-09-02 to 2024-09-16 (low, -42%; expected: store systems outage). ..."]}
```

The summary is shortened here.

A column that isn't in the data is refused:

```json
{"status": "rejected", "problems": ["brand_metrics: brand_love is not in the data"],
 "note": "Nothing was written: fix these answers and send them again."}
```

## `grade_models`

How far can each channel's numbers be trusted? The tool grades every
model × channel from A to D on five components:
- convergence;
- identifiability (the data, and how far the posterior narrowed the
  prior);
- agreement between engines;
- experiment backing;
- knowledge-base caps.

Each channel's headline is the lowest grade over the models that pass
health. [phase3_evidence.md](fitting_plans/phase3_evidence.md) explains
the grades: [the components](fitting_plans/phase3_evidence.md#the-components),
[how they combine](fitting_plans/phase3_evidence.md#how-the-components-combine)
and the decisions behind them.
[Validation](validation.md#evidence-grades-cd-intervals-cover-the-truth-71-of-the-time)
says how they do against known answers. **The tool never reads a truth
file:** grades must be computable for a real client.

**What to give it,** one of:
- `dataset`: a folder with a `grading.json` naming its diagnosis config
  and the models to grade. Business D and E each have one.
- `exports`: export folders, with `configs` (each one's fit config, in
  the same order: its controls feed the mediator check) and
  `diagnosis_config` (the dataset's `diagnose_data` config). Models are
  named by their folders. `uncalibrated` maps a calibrated export to the
  export it was converted from.

**What it writes:** `grades.json` and `grades_summary.md`.
- **By default** they go into `grades_output/` inside the folder given
  (the dataset folder, or the export folders' common parent). That
  folder is git-ignored at any depth.
- **A dataset's own `grades.json` is replaced only if you pass that
  folder as `out_dir`.** The committed ones are written by
  `scripts/grade_businesses.py`, through the same code.
- **Paths** in the files and the answer are relative to the folder
  given. The dataset's label is that folder's name.
- **When Robyn kept weeks that another model left out,** and both count towards
  the agreement on some channel, the summary says so near the top and
  `grades.json` has the sentence in `weeks_note`. No grade depends on it.

**What it returns:**
- the summary: the same text as `grades_summary.md`, made by one
  function from the file's own data, so the answer, the file and the
  summary can't disagree;
- `graded_at`: when grading ran, in UTC to the second
  (`2026-12-22T21:14:05Z`), also in both files. No grade depends on it. A
  `grades.json` from before 0.12.2 has none, and its summary gives no date;
- `where_to_start`: channels by spend share, each with the step to start
  with (`action`, the headline's `next_step`) and the other steps it
  takes to raise the grade (`also_needed`), all from the weakest answers'
  fixes;
- the headline grades, with their bootstrap stability.

Bad arguments return an `error` and write nothing.

Real output on business E (`dataset="data/business_e"`), with the
summary and most of the list left out:

```json
{"written": ["grades_output/grades.json", "grades_output/grades_summary.md"],
 "paths_relative_to": "business_e", "reads_truth": false,
 "healthy_models": ["hb_fit", "pymc_fit", "meridian_fit"],
 "where_to_start": [{"channel": "streaming_video", "spend_share": 0.1985, "roi_grade": "C",
                     "action": "Refit with the last weeks held out (a backtest).",
                     "also_needed": ["Vary its spend more (by region or over time), or run a test. Run flights in off-peak weeks, or run a test.",
                                     "A geo test settles which is closer."]},
                    {"channel": "tv", "spend_share": 0.1424, "roi_grade": "C",
                     "action": "Refit with the last weeks held out (a backtest).",
                     "also_needed": ["Vary its spend more (by region or over time), or run a test. Run flights in off-peak weeks, or run a test.",
                                     "Check the test's design, then rerun it."]}],
 "headline": {"search": {"roi_grade": "D", "curve_grade": "D",
                         "stability": {"roi_grade": {"holds": 0.999, "resamples": 1000}, "...": "..."}}}}
```

The summary's "Where to start" for the same call begins:

```
1. **streaming_video** (20% of spend, grade C): Refit with the last weeks held out (a backtest). Also needed: Vary its spend more (by region or over time), or run a test. Run flights in off-peak weeks, or run a test. A geo test settles which is closer.
2. **tv** (14% of spend, grade C): Refit with the last weeks held out (a backtest). Also needed: Vary its spend more (by region or over time), or run a test. Run flights in off-peak weeks, or run a test. Check the test's design, then rerun it.
3. **pmax** (13% of spend, grade D): Vary its spend more (by region or over time), or run a test.
```

## Experiments and run history

The experiment tools share a **workspace**: the folder of the
`models.json` in use, or the parent of a single export folder. It holds
`experiments/` (the registry, one JSON file per test), `runs/` (the run
history) and `workspace.json`, which points the design and analysis tools
at the weekly geo data. `MMM_EXPERIMENTS` and `MMM_RUNS` override the two
folders. With the bundled sample models, which nothing may write to, the
registry is in rapid-mmm's user folder instead: `business_f/experiments/`
for the default sample, `business_c/experiments/` for business C,
`experiments/` for sample A
([where Rapid MMM keeps your files](../README.md#where-rapid-mmm-keeps-your-files));
a registry an earlier version wrote inside the package is moved there
once, checked file by file, and the call that moved it says where. Designing a test is covered in [experiments.md](experiments.md);
this section covers reading the registry, analysing a finished test and
the run history.

### `list_experiments` and `get_experiment`

*"Which tests have we run, and what did TV's show?"*

`list_experiments(channel?)` returns every registered test once, at its
latest revision, and `channel` keeps only tests on it. Each row has the id
and revision, the design (`go_dark`, `scale_up`, `creative_swap` or
`factorial`), the dates, the number of geos per group, the source
(`real`, `simulated` or `planned`) and the lift with its standard error
and interval (for a factorial test, the interaction). When the test was
analysed here, `methods_verdict` says whether the two methods agreed, and
a designed test carries its `reliability` (false positive rate and
assurance). A creative swap is kept as a record and never calibrates a
fit: both creatives run at the same spend.

Real output on business E's registry, with `channel: "tv"`:

```jsonc
// call
{ "channel": "tv" }

// result (registry folder shortened; the tool returns its full path)
{
  "registry": ".../data/business_e/experiments",
  "experiments": [{
    "id": "e-tv-go-dark-atlantic", "revision": 3, "design_type": "go_dark",
    "start_date": "2026-07-20", "end_date": "2026-09-07", "weeks": 8,
    "source": "simulated", "channel": "tv",
    "geos": { "treatment": 1, "control": 3 },
    "lift": { "estimate": -177364.0, "se": 100597.18, "ci": [-342182.74, -11247.47],
              "ci_level": 0.9,
              "method": "difference in differences (the dataset's own readout, source/truth/experiment_results.json)" }
  }],
  "note": "Lifts are totals over the treated geos and weeks; negative for a go-dark test (outcome lost when spend was removed)."
}
```

`get_experiment(experiment_id)` returns the whole record: the geos by
name, the spend before and the change (`spend.x`, `spend.delta_x`, weekly
per treated geo), the lift (with `pct`, the lift as a share of the treated
geos' sales), `measured_weeks` when a cool-down is measured, the notes,
the `pre_period`, and `history`, every earlier revision in full. For the
same test (notes and history abridged):

```jsonc
{
  "id": "e-tv-go-dark-atlantic", "revision": 3, "registered_at": "2026-12-10T03:18:04Z",
  "design_type": "go_dark", "channel": "tv", "outcome": "revenue", "currency": "CAD",
  "start_date": "2026-07-20", "end_date": "2026-09-07", "weeks": 8, "measured_weeks": 10,
  "geos": { "treatment": ["atlantic"], "control": ["ontario", "quebec", "west"] },
  "spend": { "x": { "atlantic": 10818.58 }, "delta_x": { "atlantic": -6832.16 } },
  "lift": { "estimate": -177364.0, "se": 100597.18, "ci": [-342182.74, -11247.47], "ci_level": 0.9,
            "pct": { "estimate": -4.1, "ci": [-7.91, -0.26], "test_sales": 4149205 }, "...": "..." },
  "source": "simulated",
  "notes": ["Business E test 'TV switched off': Regional TV paused in Atlantic while it ran in the other regions.", "..."],
  "pre_period": { "start_date": "2025-10-13", "end_date": "2025-10-27" },
  "history": [{ "revision": 1, "registered_at": null, "record": { "...": "..." } },
              { "revision": 2, "registered_at": "2026-12-09T23:00:00Z", "record": { "...": "..." } }]
}
```

An unknown id is an error that lists the registered ids.

### What `design_experiment` and `recommend_next_measurement` count

- **Models.** A model that fails its health check ("Not reliable"), whose
  health is unknown, or that has no draws is left out of the expected
  effect while other models remain. `models_left_out` gives each one's
  reason, and the summary names it. When no model passes, all are used and
  the summary says the result rests on models that can't be relied on.
  With no draws in any model, `design_experiment` gives single numbers
  with no range (`point_estimate_only`), and the ranking refuses. With one
  model left, it can't rank by disagreement; use `"uncertainty"`.
- **Outcome.** The expected effect is an average over the models, so they have
  to count the same thing. Models of different outcomes, such as revenue and
  orders, are refused, with what each one counts. A warning says when nothing
  shows that two outcomes are the same, as with `revenue` and `sales`, and which
  model to export again if they are. When the regional data counts something other
  than the models do, there is no reliability check, and
  `recommend_next_measurement` stops: change `outcome_column` under `geo_data` in
  `workspace.json`.
- **Currency.** Models in different currencies are refused too. So is regional data
  in another currency than theirs: `workspace.json` can name it, as `"currency"`
  under `geo_data`. Models or data that name none don't count as different.
- **Cost.** `cost.net` is the change in revenue less the change in spend, and
  the ranking divides by it. For orders or another KPI there is no net figure and
  no ranking. The answer gives the spend and the outcome each test changes, each
  on its own.
- **Other tests.** Past weeks in which a registered test ran in the
  design's geos are left out of the placebo windows, and a test inside the
  matching weeks is named in a warning (`other_tests`). Windows just after
  a test stay in, although the weeks they are compared with include it; a
  warning gives their number.
- **The changed spend.** `spend.extrapolation_after_change` flags each
  model whose curve is read outside the weekly spend it was fitted on once
  the change is made, with a warning. Switching off a channel that was
  never off is flagged too.
- **Carryover.** Factorial and creative-swap designs read each curve as a
  sustained level, and a warning says that overstates a short test on a
  channel with carryover.
- **Anomalies.** Without `diagnosis_config`, `anomaly_check` is
  `{"ran": false}` and the summary says the check wasn't run.
- **Weeks left out.** The ranking scores how far the models disagree, and a design
  lists what each of them expects. When Robyn kept weeks that another model left
  out of its fit (`exclude_geo_weeks`), those weeks can be part of the difference.
  The summary says so, and so do the ranking's `notes` and the design's `warnings`.

### `analyze_experiment`

*"Our TV test has finished. What did it show?"*

```
analyze_experiment(experiment_id, start_date?, end_date?, methods?, register?, source?, aa?)
```

Reads a registered test from the weekly geo data named in
`workspace.json`, with two methods, each in its own Python process:

- **PyFixest**: difference in differences, with geo and week fixed
  effects on each geo's outcome divided by its pre-period mean, and CRV3
  cluster-robust errors by geo;
- **CausalPy**: a Bayesian synthetic control, with the treated geos'
  average as the treated unit and the control geos as donors.

Arguments:
- `start_date`, `end_date`: the weeks to read. By default, the record's
  measured weeks: its test weeks plus any cool-down (`measured_weeks`,
  v0.11), else its own dates. Only a read covering that whole window is
  registered; a shorter one (an interim read, or weeks not yet in the
  data) comes back as a readout with a `calibration` note saying why.
  Every method must read the whole window. The registered revision keeps
  `weeks` as the weeks spend changed, the record's own `end_date` (unless
  dates were passed), and its `exclude_from_calibration`. Its `pre_period` is the
  new readout's own: the weeks before the start that the methods
  compared against.
- `methods`: `["pyfixest", "causalpy"]` by default.
- `register` (default true): save the result as the test's next
  revision, with PyFixest's estimate as the registered lift. Every
  engine's next fit pulls it into its calibration, unless the methods
  disagree. **Calibration needs both methods:** a result from one method
  alone (verdict `single_method`) is never registered. It comes back as
  a readout, with `registered: null` and a `calibration` note saying
  why; calibrating on it anyway is a manual decision, a record entered
  by hand with the reason in its notes. A test with one treated geo
  whose placebo readout fails its own checks (its false-positive check,
  or fewer than 20 effective placebos) isn't registered either: it
  comes back with `readout_complete: false` and the reason in the
  summary and in `calibration`. Neither is a result whose synthetic
  control fails its own checks (v0.12): its sampler, on the standard
  every engine is held to (R-hat 1.05, 1% divergences, effective sample
  size 100), or its fit before the test, where R² must be above 0
  (`sampler`, `pre_fit_r2`). When the record already holds a result
  from an earlier revision, the note says whether calibration still
  uses that revision. Calibration also skips any single-method revision
  already in a registry, and any revision whose stored placebo readout
  fails the same checks (one registered before v0.12 can). A synthetic
  control stored before v0.12 has no such figures: it stays in use, and
  the fit's notes say it couldn't be checked.
- `source`: the new revision's `source` (`real` by default; the example
  below is `simulated`).
- `aa` (0.12.1): reads the A/A period before a planned test instead of
  the test itself. `"read"` compares the groups over the A/A weeks
  (`start_date`/`end_date`, by default the design's `aa_period`) with the
  built-in difference in differences. It passes when every region reports
  a changing, non-zero outcome and each gap lies inside the central 95% of
  past windows of the same length, built only from the weeks before. A
  2×2 test compares each changed group with the unchanged one, at 5% ÷ 3
  each. `"skipped"` records that no A/A ran. Either way the result is
  saved on the test's record as `aa_check`, a new revision, and nothing
  calibrates or grades on it. It is refused with `register=False`, and on
  a record that already has a result. Needs no extra.

A read over fewer weeks than the test was designed for (0.12.1) starts
its summary with an early-read warning (`early_read`). The warning gives
the weeks read against the weeks designed, the design's assurance (worked
out for the designed length) and the read's own interval. A registered
read keeps it on its revision.

Each method needs its library: `pip install "rapid-mmm[pyfixest]"` and
`"rapid-mmm[causalpy]"`, or `RAPID_MMM_PYFIXEST_PYTHON` and
`RAPID_MMM_CAUSALPY_PYTHON` pointing at a Python that has it (CausalPy 0.9
needs PyMC < 6, so it usually has its own environment). CausalPy takes
minutes.

The verdict compares the two 90% intervals: `agree` (they overlap and
neither is on the other side of zero), `differ_in_certainty` (they
overlap, but only one excludes zero) or `disagree` (they don't overlap,
or exclude zero on opposite sides; the test isn't used for calibration
until that's resolved).

Real output on business C, with a simulated test: TV switched off in 8
of the 16 geos for the 8 weeks after the history, made with the
generator (`scripts/generate_business_c.py`) in a copy of the workspace.
It took 293 seconds, nearly all of it CausalPy:

```jsonc
// call
{ "experiment_id": "c-tv-go-dark", "source": "simulated" }

// result (rounded)
{
  "experiment_id": "c-tv-go-dark",
  "methods": {
    "pyfixest": { "library": "pyfixest 0.70.1", "measures": "lift",
                  "estimate": -48064, "se": 14723, "ci": [-73874, -22255], "ci_level": 0.9,
                  "relative": -0.119, "inference": "CRV3 cluster-robust by geo (16 clusters), t with G-1 df",
                  "weeks": 8, "pre_weeks": 26 },
    "causalpy": { "library": "CausalPy 0.9.0", "measures": "lift",
                  "estimate": -44169, "se": 8204, "ci": [-57358, -30623], "ci_level": 0.9,
                  "inference": "posterior of the cumulative effect (equal-tailed interval)",
                  "weeks": 8, "draws": 4000, "pre_r2": { "unit_0_r2": 0.89 } }
  },
  "unavailable": {},
  "verdict": "agree",
  "summary": "The methods agree: pyfixest -48,064 (-73,874 to -22,255), causalpy -44,169 (-57,358 to -30,623).",
  "measures": "lift",
  "registered": { "id": "c-tv-go-dark", "revision": 2 }
}
```

The lift is the total over the treated geos and weeks: revenue lost while
TV was off.

**One treated geo: the placebo readout and CausalPy (v0.11).** With one
treated geo and at least two untreated ones, `placebo_did` runs in
PyFixest's place. It uses the same difference in differences, with its
interval from placebo assignments over the untreated geos and past
windows clear of other registered tests
([experiments](experiments.md#the-placebo-readout-for-one-treated-geo-v011)).
The verdict and registration rules are unchanged. `unavailable` still
says why PyFixest didn't run. A factorial test with a one-geo cell is
still CausalPy's alone. The rest of this section describes v0.10.0,
whose output it shows.

**One treated geo: CausalPy only (v0.10.0).** PyFixest's CRV3 errors refit
the model leaving out one geo at a time, so every group needs at least
two geos. With a single treated geo, leaving it out leaves the treatment
nothing to compare, and PyFixest can't run. Business E's four tests each
treat one region. For such a test, PyFixest is skipped and
`unavailable` says why; CausalPy reads the test alone (verdict
`single_method`), and the result is a readout, not registered for
calibration. A readout for a single treated geo, with placebo
assignments over the untreated geos, is planned for v0.11
([experiments](experiments.md#planned-for-v011)). If one method fails for
any other reason, the other still runs; if none can run, the error gives
every method's reason.

Business E's TV go-dark (Atlantic against three regions), on a copy of
its registry. The run took 126 seconds; the `calibration` note is the
text the tool adds to this result when `register` is true:

```jsonc
// call
{ "experiment_id": "e-tv-go-dark-atlantic" }

// result (rounded)
{
  "experiment_id": "e-tv-go-dark-atlantic",
  "methods": {
    "causalpy": { "library": "CausalPy 0.9.0", "measures": "lift",
                  "estimate": -215224, "se": 30235, "ci": [-266422, -165603], "ci_level": 0.9,
                  "weeks": 8, "draws": 4000, "pre_r2": { "unit_0_r2": 0.58 }, "...": "..." }
  },
  "unavailable": {
    "pyfixest": "pyfixest: not run. Its cluster-robust errors (CRV3, by geo) need at least two geos in every group, and this test has 1 treatment geo (atlantic). A readout for a single treated geo is planned for v0.11."
  },
  "verdict": "single_method",
  "summary": "Only causalpy ran: pyfixest: not run. ...",
  "measures": "lift",
  "registered": null,
  "calibration": "Not registered for calibration: only causalpy ran, and calibration needs both methods (pyfixest and causalpy) to agree. Read this as a readout. To calibrate on it anyway, make that a manual decision: register the result by hand, with the reason in its notes."
}
```

The registry keeps the dataset's own readout of this test (over 10
weeks, cool-down included; −177,364, 90% −342,183 to −11,247), which
was entered by hand. This analysis reads the 8 test weeks.

### `get_run_history`

*"Has TV's ROI moved since the last fit?"*

```
get_run_history(channel?, model?)
```

Every fit and export records a run in `runs/`: the engine and its
version, hashes of the config and the data, the health verdict, and each
channel's spend, ROI and mROI with intervals. The tool lists the runs per
model (`model` is the export's `model_name`), oldest first. A channel or
model that no run holds is refused, with the names that are recorded. The
tool compares each run with the one before:

- **`flags`**: a point estimate that moved outside the other run's
  interval;
- **`config_changed`, `data_changed`** on a run: a reason for estimates
  to move;
- **`definition_changes`**: an ROI definition that changed between runs
  (such as own-effect to switch-off in v0.9), which isn't compared as
  drift.

Real output on business C's run history (`MMM_RUNS` set to
`data/business_c/runs`), for TV, abridged to the hb model's first two
runs:

```jsonc
// call
{ "channel": "tv" }

// result
{
  "runs": 14,
  "models": {
    "hb-before": [
      { "timestamp": "2026-12-09T01:38:02Z", "action": "fit", "engine": "hb",
        "engine_version": "rapid-mmm hb (PyMC 6.4.0)", "config_sha256": "cd6de426be64",
        "data_sha256": "9646150f64c4", "health": "Not reliable",
        "channels": { "tv": { "spend": 418908.34, "roi": 1.5129, "roi_ci": [0.890597, 2.351146], "...": "..." } } },
      { "timestamp": "2026-12-09T02:27:22Z", "action": "fit", "config_sha256": "92c18bc6c892",
        "health": "Usable with caution",
        "channels": { "tv": { "roi": 1.19231, "roi_ci": [1.04823, 1.326493], "...": "..." } },
        "changes_since_previous": { "tv": {
          "roi": { "from": 1.5129, "to": 1.19231, "change": -0.32059, "flagged": true,
                   "reason": "roi moved from 1.51 to 1.19, outside the new run's interval." },
          "mroi": { "from": 0.6924, "to": 0.589393, "change": -0.103007, "flagged": false } } },
        "config_changed": true, "...": "..." }
    ],
    "pymc-before": ["..."], "robyn-before": ["..."], "meridian-before": ["..."]
  },
  "flags": [{ "model": "hb-before", "channel": "tv", "metric": "roi", "from": 1.5129, "to": 1.19231,
              "flagged": true, "reason": "roi moved from 1.51 to 1.19, outside the new run's interval.", "...": "..." }],
  "definition_changes": [{ "model": "hb-before", "channel": "tv", "from": "own-effect", "to": "switch-off", "...": "..." }, "..."],
  "summary": "1 estimate(s) moved further than their intervals between consecutive runs: hb-before tv roi 1.51 -> 1.19. ROI definition changed between runs of hb-before, pymc-before, robyn-before (definition changed: own-effect → switch-off): those moves are not compared as drift."
}
```

The flagged move came with a config change, so it is a refit with
different settings rather than drift on the same model.

## Smooth response curves

Exported curves are a handful of points (spend at 0.25× to 3× today's).
Between them, the server draws a monotone cubic curve (PCHIP, the
Fritsch–Carlson method, written in plain Python and ported to the dashboard's
JS): it passes through every point, never dips or overshoots between two
points, starts from (0, 0) and stays flat past the last point.

Plain PCHIP keeps a curve rising but not always bending the right way: on
random concave curves it created a stretch where returns rise again in 466 of
500 cases, which would make marginal ROI misleading. So the slopes are
limited on each segment so that a concave set of points always gives a
concave curve (checked on 2,000 random concave curves, worst case within
rounding). If the exported points themselves aren't concave, such as an
S-shaped Robyn Hill curve, the curve follows them, and `get_channel_roi` and
the dashboard flag it in `curve_shape` rather than smooth it away; they also
count draws whose curve isn't concave.

Consequences worth knowing:

- **Numbers between curve points changed in v0.6.** Anything at an exported
  point (current spend, ROI, contribution) is the same; scenarios,
  marginal ROI and optimised plans moved a little, as the examples above
  show. Set `"interpolation": "linear"` in `model_info.json` to keep the old
  straight lines.
- **The optimiser no longer snaps to curve points.** With straight lines the
  slope only changes at a point, so plans landed on them. Now it stops where
  marginal returns are equal, which a test checks.
- **Curves are aggregate.** Each assumes the channel's historical flighting
  across geos and weeks. Spend past the last exported point adds nothing.
  Between the highest weekly spend in the data and that point, the curve
  comes from the model's prior, and scenarios there are flagged. Robyn's
  curves are national only.
