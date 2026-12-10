# Tools

Every MCP tool the server offers, with real outputs from the synthetic
sample models. Back to the [README](../README.md).

## Overview

| Tool | Returns |
| --- | --- |
| `list_models()` | The models loaded, their kind (`mmm`, `benchmark` or `mta`), engine, period and health verdict; the first MMM is the default |
| `compare_models(models?, max_change_pct?, objective?, min_prob_gain?)` | Per channel, every model's ROI, mROI and contribution with intervals and an agree / disagree / inconclusive verdict (with three or more models, pairwise verdicts and the outlier); ranking, optimiser directions, holdout fit and a summary; with evidence loaded, what media adds and the MTA cross-check, outside the verdicts |
| `get_mta_crosscheck(method?, evidence?, models?)` | Per channel, MTA ROAS by attribution method against each MMM's ROI, the ratio, its reading and MTA's caveats; offline channels are "not measurable by MTA" |
| `list_channels()` | The media channels in the model |
| `get_model_health()` | How far to trust the model: a plain-English verdict, warnings, R-hat, in-sample and holdout fit, the model's quality checks and, with a benchmark loaded, what media adds |
| `get_model_summary(geo?)` | Totals, synergy (with its interval and P(synergy > 0) when estimated), the health verdict and per-channel spend, incremental outcome, ROI and mROI, with intervals |
| `get_channel_roi(channel, geo?)` | ROI and marginal ROI for one channel, with intervals, P(ROI > 1), whether a lift test calibrated it, any model warnings, a flag if its curve isn't concave and the channel's synergies |
| `get_channel_contribution(channel?, geo?)` | Share of total outcome from each channel, each synergy and baseline |
| `run_budget_scenario(budget, geo?)` | Predicted change for a new spend per channel, with interval and P(gain) |
| `optimize_budget(total_budget?, min_spend?, max_spend?, max_change_pct?, objective?, min_prob_gain?, geo?)` | The spend split that maximises predicted outcome (`"mean"`) or the 10th percentile of outcome (`"p10"`), optionally only among plans with P(gain) ≥ `min_prob_gain` |
| `get_creative_effectiveness(channel?)` | hb only: each creative's effect per unit of spend against its channel's average, with interval, P(above average) and a plain reading; flagged creatives; attribute effects (such as 15s vs 30s) |
| `diagnose_data(config, experiments?, currency?, strict?, readiness?)` | Before any fit: is the data ready? Six groups of checks plus the readiness questionnaire, each with a status, a plain finding and knowledge-base entries; a verdict (ready, ready with caution, not ready) and a short summary |
| `readiness_questionnaire(config, answers?, group?)` | The questions about what the data can't say, one group at a time; given answers, checks them, writes `readiness.json` next to the config and returns the rerun diagnosis's verdict and summary |
| `grade_models(dataset?, exports?, configs?, diagnosis_config?, uncalibrated?, out_dir?)` | Evidence grades A–D per model and channel and each channel's headline; writes `grades.json` and `grades_summary.md` (by default into `grades_output/`) and returns the summary and where to start: channels by spend share, each with the one action that would raise its grade |

Every tool except `list_models`, `compare_models` and `get_mta_crosscheck`
also takes an optional `model`, the name of a loaded MMM; it defaults to the
first one. The `geo` argument is for a geo-level model (the hb engine): the
answer uses that geo's own curves, spend and synergy, and starts with a
`"geo"` field. Without it, answers are national. Benchmark and MTA folders are evidence, not models: a channel,
scenario or optimiser tool called with one says so and points to the tool
that uses it. When more
than one model is loaded, answers start with a `"model"` field naming it.

When the export has posterior draws, results carry `*_ci` fields: the 90%
credible interval by default (`ci_level` in `model_info.json`). For a Robyn
export (`"uncertainty_kind": "model_selection"`) the `*_ci` fields are the
range (min to max) across its models, and probabilities become counts:
`models_with_roi_above_1` and `models_with_gain`, such as
`{"count": 12, "of": 15, "text": "12 of 15 models"}`. Every answer says which
it is in its `uncertainty` field. Without draws, the same tools return point
estimates and say so.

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

The verdict combines three things the exporter reads from the model:

| Verdict | When |
| --- | --- |
| **Not reliable** | A check fails (including R-hat above 1.05, more than 1% divergent draws or a minimum bulk ESS below 100), or the holdout R² is below 0 (worse than predicting the average) |
| **Usable with caution** | A check is flagged for review (including R-hat above 1.01, any divergent draws or a minimum bulk ESS below 400), or the holdout MAPE is above 20% |
| **Healthy** | None of the above |
| **Unknown** | The export has no diagnostics (for example, hand-made files) |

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
Channels a check flags also carry the warning in `get_channel_roi`.

**What media adds.** With a [no-media benchmark](evidence.md#no-media-benchmark-arima)
loaded, `what_media_adds` sets the model's holdout MAPE against a forecast
that uses the same controls but no media, over the same held-out weeks. The
verdict is **better** when the MMM's MAPE is at least 5% lower, **about the
same** within ±5%, and **worse** otherwise. Anything but "better" adds a
warning, and a model that would be "Healthy" becomes "Usable with caution".
The MMM saw the held-out weeks' actual spend and controls, so beating the
benchmark is necessary, not sufficient, evidence that the media effects are
right. It isn't comparable when the two held out different weeks.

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

The point estimate says TV returns $1.35 per dollar, but the interval runs
from $0.92 to $1.98, and there's about a one-in-ten chance it doesn't pay
back at all. `mroi` (marginal ROI) is the return on the *next* dollar, which is what
matters for budget decisions: at $0.72, TV is past the point where more spend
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

*"What if we move $50k from TV to search?"*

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

At the same total budget the shift adds about $42k, and it does so in 97% of
posterior draws. The synergy barely moves, because TV's lower response and
search's higher response roughly cancel out.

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
so plans carry the same flags.

## `optimize_budget`

*"What's the best split if no channel moves more than 30%?"*

```jsonc
// call
{ "max_change_pct": 0.3 }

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
    "unallocated": 0,
    "bounds": { "search": [70000, 130000], "social": [56000, 104000], "tv": [140000, 260000] }
  }
}
```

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
  nothing, so it's a floor rather than an objective.) If no plan reaches the
  floor, the result has a `warning` and the closest plan.

The draw-based searches start from the better of the mean plan and current
spend and move budget between pairs of channels in steps from 1/50 to 1/1000
of the budget; on the samples each takes under 0.1 seconds. Here is the PyMC
sample, the model most bullish on TV, with each channel limited to ±20%:

| Plan | Search | Social | TV | Expected gain (90% interval) | P(gain) | 10th-percentile gain |
| --- | --- | --- | --- | --- | --- | --- |
| `mean` | 89,310 | 64,000 | 226,690 | +12,317 (−4,809 to +31,855) | 88% | −1,912 |
| `p10` | 98,430 | 64,000 | 217,570 | +11,337 (−2,221 to +25,914) | 91.5% | +1,650 |
| `mean`, `min_prob_gain` 0.95 | 102,230 | 68,560 | 209,210 | +7,775 (+20 to +15,513) | 95% | +1,218 |

The cautious plan gives up about $1k of expected gain to turn a 10th
percentile loss into a gain, by moving less money into TV, the channel the
model is least sure about. The floor goes further. Every result names the
objective it used in `optimizer.objective` and reports all three scores, so
plans can be compared. The Meridian sample at ±30% gives the same plan under
every objective, because its moves are already pinned at the limits;
without a limit its plans differ (see [Dashboard](dashboard.md)).

## `get_channel_contribution` and `get_model_summary`

`get_channel_contribution()` splits the $2.5M of revenue into baseline
($1.72M, 68.8%), each channel (search 14.0%, TV 9.6%, social 6.4%, each with
an interval) and the TV × search synergy ($30k, 1.2%). Pass
`{ "channel": "tv" }` for a single channel.

`get_model_summary()` returns totals (spend $380k, incremental revenue $780k,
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
  different current spend on a channel, channels only one model has, and
  models whose health verdict is "Not reliable" or "Unknown".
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
isn't revenue, the ratio uses MTA conversions per unit of spend.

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
   "finding": "Unanswered: media buying, experiments, seasonality, competitor data, data quirks. Used: brand metrics Awareness declared as mediators; known drivers Distribution ACV declared; 1 dated event(s) expected; decision: next year's budget split."},
 "summary": ["The data can be modelled with caution: 9 finding(s) to weigh, none blocking.",
             "...",
             "2 anomalous event(s) the known drivers don't explain: ab_calgary 2025-07-07 (high, +44%); on_southwest 2024-09-02 to 2024-09-16 (low, -42%; expected: store systems outage). ..."]}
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
health. The rules are in
[phase3_evidence.md](fitting_plans/phase3_evidence.md), and
[evidence.md](evidence.md) explains them. **The tool never reads a truth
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

**What it returns:**
- the summary: the same text as `grades_summary.md`, made by one
  function from the file's own data, so the answer, the file and the
  summary can't disagree;
- `where_to_start`: channels by spend share, each with the one action
  that would raise its grade and any binding reason no action is mapped
  to;
- the headline grades, with their bootstrap stability.

Bad arguments return an `error` and write nothing.

Real output on business E (`dataset="data/business_e"`), with the
summary and most of the list left out:

```json
{"written": ["grades_output/grades.json", "grades_output/grades_summary.md"],
 "paths_relative_to": "business_e", "reads_truth": false,
 "healthy_models": ["hb_fit", "pymc_fit", "meridian_fit"],
 "where_to_start": [{"channel": "streaming_video", "spend_share": 0.1985, "roi_grade": "C",
                     "action": "run a test", "unmapped": ["identifiability's data part"]},
                    {"channel": "tv", "spend_share": 0.1424, "roi_grade": "D",
                     "action": "run a test", "unmapped": []}],
 "headline": {"search": {"roi_grade": "D", "curve_grade": "D",
                         "stability": {"roi_grade": {"holds": 0.998, "resamples": 1000}, "...": "..."}}}}
```

The summary's "Where to start" for the same call begins:

```
1. **streaming_video** (20% of spend, grade C): run a test; not mapped: identifiability's data part
2. **tv** (14% of spend, grade D): run a test
3. **pmax** (13% of spend, grade D): more spend variation, or run a test
```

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

Two consequences worth knowing:

- **Numbers between curve points changed in v0.6.** Anything at an exported
  point (current spend, ROI, contribution) is the same; scenarios,
  marginal ROI and optimised plans moved a little, as the examples above
  show. Set `"interpolation": "linear"` in `model_info.json` to keep the old
  straight lines.
- **The optimiser no longer snaps to curve points.** With straight lines the
  slope only changes at a point, so plans landed on them. Now it stops where
  marginal returns are equal, which a test checks.
