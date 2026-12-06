# Rapid MMM: talk to your marketing mix model

[![tests](https://github.com/dataloton/rapid-mmm/actions/workflows/tests.yml/badge.svg)](https://github.com/dataloton/rapid-mmm/actions/workflows/tests.yml)
![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

An [MCP](https://modelcontextprotocol.io) server that lets an AI assistant
answer questions about a marketing mix model (MMM), such as one fitted with
Google's [Meridian](https://github.com/google/meridian), using the model's own
numbers: ROI with credible intervals, what-if scenarios, channel synergies and
budget optimisation.

> **The data in this repo is synthetic.** The channels, spend, ROI, posterior
> draws, synergy, fit diagnostics and lift test in `data/` are made-up numbers
> for demonstration, generated
> by [`scripts/generate_synthetic_data.py`](scripts/generate_synthetic_data.py).
> They do not come from a real model or a real business.

## The problem

An MMM answers the questions a marketing team cares about most: which channels
pay back, how much revenue each one drives, and what happens if budget moves.
But the answers usually live in a notebook or a slide deck that only the
analyst who built the model can query. Everyone else has to file a request and
wait, and the uncertainty in the model rarely survives the trip into a slide.

Rapid MMM puts the model's outputs behind a small set of tools that any MCP
client (Claude Desktop, Claude Code and others) can call. A marketer can ask
*"what if we move $50k from TV to search?"* or *"what's the best split of next
half's budget?"* in plain language. The assistant calls the tools, and the
answer comes from the model's response curves and posterior draws, including
how sure the model is, rather than from the assistant's guesswork.

## Example conversation

Here is the kind of exchange the server makes possible, run against the
synthetic data in this repo. Every number comes from a tool call.

> **You:** We have an extra $50k for next half. Where should it go?
>
> **Assistant:** *calls `run_budget_scenario` once per channel*
>
> Search. Adding the $50k to each channel in turn gives:
>
> | Extra $50k goes to | Added revenue | 90% credible interval |
> | --- | --- | --- |
> | Search | +$86,900 | $66,300 to $109,000 |
> | Social | +$51,300 | $29,800 to $82,300 |
> | TV | +$28,100 | $8,600 to $54,600 |
>
> Search's number includes about $6,900 of extra TV × search synergy, because
> a bigger search response amplifies the halo TV already creates. All three
> options are positive in every posterior draw, but search is the clear winner.
>
> **You:** OK, and how should we split the budget we already have? We can't
> move any channel more than 30%.
>
> **Assistant:** *calls `optimize_budget` with `max_change_pct: 0.3`*
>
> Move $54k out of TV: search to $130k (+30%), social to $104k (+30%), TV to
> $146k (−27%). Same $380k total, about **+$23,600** in revenue. The model is
> fairly but not fully confident: the gain is positive in 87% of posterior
> draws, and the 90% interval runs from −$16,300 to +$55,700, mostly because
> TV's own response is the least certain part of the model.

## How it works

```mermaid
flowchart LR
    F["Weekly data (CSV)"] -->|rapid-mmm-fit| M["Fitted Meridian model"]
    M -->|rapid-mmm-export| B["data/<br/>model_info.json<br/>channel_summary.csv<br/>response_curves.csv<br/>response_curve_draws.csv<br/>interactions.csv (optional)"]
    B --> C["results.py<br/>ROI, contribution, scenarios,<br/>credible intervals, optimiser"]
    C --> D["server.py<br/>MCP tools"]
    D <-->|stdio| E["MCP client<br/>Claude Desktop / Code"]
```

- **Fit offline, serve instantly.** Fitting a Bayesian MMM takes minutes to
  hours and needs TensorFlow. That happens once, in
  [`meridian_export.py`](src/meridian_mcp/meridian_export.py), wherever Meridian
  runs (a laptop, a GPU box or Colab). The server only reads the exported
  files, so it starts instantly, has a single dependency (the MCP SDK) and
  works with any MMM that can produce the same files.
- **Uncertainty all the way through.** The export keeps a sample of posterior
  draws as one response curve per draw. Every answer (ROI, contribution, a
  scenario, an optimised plan) is computed on each draw, so it comes with a
  credible interval and, for scenarios, the probability that the change is
  positive.
- **Synergies when you have them.** Meridian is additive by design, so it
  doesn't estimate how channels interact. If you have that evidence from
  somewhere else (a geo experiment, another model), add an `interactions.csv`
  and every scenario and the optimiser take it into account.
- **[`results.py`](src/meridian_mcp/results.py)** holds all the logic and has
  no MCP dependency, so it is tested on its own.
  **[`server.py`](src/meridian_mcp/server.py)** is a thin layer that registers
  each function as an MCP tool, using the official
  [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk).

## Install and run

Requires Python 3.12+.

```powershell
git clone https://github.com/dataloton/rapid-mmm.git
cd rapid-mmm
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
pytest
```

On macOS or Linux, use `python3.12 -m venv .venv` and
`source .venv/bin/activate` instead.

The install adds a `meridian-mcp` command that runs the server over stdio. You
normally don't run it yourself; your MCP client starts it.

### Connect it to Claude

**Claude Code:**

```powershell
claude mcp add mmm -- C:\path\to\rapid-mmm\.venv\Scripts\meridian-mcp.exe
```

**Claude Desktop**, in `claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "mmm": {
      "command": "C:\\path\\to\\rapid-mmm\\.venv\\Scripts\\meridian-mcp.exe"
    }
  }
}
```

By default the server reads the synthetic data in `data/`. To use your own
model's outputs, set `MMM_DATA_DIR` to their folder, for example
`claude mcp add mmm -e MMM_DATA_DIR=C:\path\to\results -- ...` or an `"env"`
entry in the Desktop config.

## Tools

| Tool | Returns |
| --- | --- |
| `list_channels()` | The media channels in the model |
| `get_model_health()` | How far to trust the model: a plain-English verdict, warnings, R-hat, in-sample and holdout fit, Meridian's review checks |
| `get_model_summary()` | Totals, synergy, the health verdict and per-channel spend, incremental outcome, ROI and mROI, with intervals |
| `get_channel_roi(channel)` | ROI and marginal ROI for one channel, with intervals, P(ROI > 1), whether a lift test calibrated it and any model warnings |
| `get_channel_contribution(channel?)` | Share of total outcome from each channel, each synergy and baseline |
| `run_budget_scenario(budget)` | Predicted change for a new spend per channel, with interval and P(gain) |
| `optimize_budget(total_budget?, min_spend?, max_spend?, max_change_pct?)` | The spend split that maximises predicted outcome within your constraints |

When the export has posterior draws, results carry `*_ci` fields: the 90%
credible interval by default (`ci_level` in `model_info.json`). Without draws,
the same tools return point estimates and say so in an `uncertainty` field.

The examples below are real outputs from the synthetic data, rounded.

### `get_model_health`

*"Can we trust this model?"*

```jsonc
// call
{}

// result (checks and per-set fit shortened)
{
  "verdict": "Usable with caution",
  "explanation": "The model passed the critical checks, but some results need a closer look before you act on them.",
  "warnings": [
    "High variance: TV's ROI posterior is wide; consider an experiment to narrow it."
  ],
  "meridian_status": "REVIEW",
  "health_score": 82.0,
  "max_r_hat": 1.04,
  "fit": { "national": {
    "train": { "r_squared": 0.93, "mape": 0.055, "wmape": 0.052 },
    "test":  { "r_squared": 0.84, "mape": 0.087, "wmape": 0.083 }
  } },
  "holdout": true,
  "channel_warnings": { "tv": ["High variance: its ROI is very uncertain."] },
  "calibrated_channels": ["search"],
  "checks": [
    { "name": "Convergence", "status": "PASS", "message": "The model has converged.", "channels": [] },
    { "name": "High variance", "status": "REVIEW", "message": "TV's ROI posterior is wide; ...", "channels": ["tv"] }
  ]
}
```

The verdict combines three things the exporter reads from Meridian:

| Verdict | When |
| --- | --- |
| **Not reliable** | Meridian's review fails, R-hat is above 10 (the chains never converged), or the holdout R² is below 0 (worse than predicting the average) |
| **Usable with caution** | Meridian flags a check for review, R-hat is above 1.2, or the holdout MAPE is above 20% |
| **Healthy** | None of the above |
| **Unknown** | The export has no diagnostics (for example, hand-made files) |

The checks come from Meridian's `ModelReviewer` (convergence, baseline,
posterior predictive check, goodness of fit and per-channel ROI checks) and
the fit metrics from `Analyzer.predictive_accuracy()`. When the model was fitted
with a holdout, the fit is split into `train` and `test`, and the test numbers
are the ones that show whether the model predicts weeks it hasn't seen.
Channels a check flags also carry the warning in `get_channel_roi`.

### `get_channel_roi`

*"Is TV actually paying back?"*

```jsonc
// call
{ "channel": "tv" }

// result
{
  "channel": "tv",
  "spend": 200000,
  "incremental_outcome": 240000,
  "roi": 1.2,
  "mroi": 0.5,
  "incremental_outcome_ci": [126787, 424469],
  "roi_ci": [0.634, 2.122],
  "mroi_ci": [0.148, 1.016],
  "probability_roi_above_1": 0.67,
  "ci_level": 0.9,
  "currency": "USD",
  "period": "2026-01-01/2026-06-30",
  "calibration": {
    "calibrated": false,
    "note": "Not calibrated: this channel's ROI comes from the model alone."
  },
  "model_warnings": ["High variance: its ROI is very uncertain."]
}
```

The point estimate says TV returns $1.20 per dollar, but the interval runs
from $0.63 to $2.12 and there's a one-in-three chance it doesn't pay back at
all. `mroi` (marginal ROI) is the return on the *next* dollar, which is what
matters for budget decisions: at $0.50, TV is past the point where more spend
pays back. Meridian's review flags the same thing in `model_warnings`.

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

The model's search ROI (3.5, interval 2.88 to 4.13) sits close to the test's
3.3, which is what you'd hope to see: the prior came from the experiment and
the data didn't pull far away from it.

### `run_budget_scenario`

*"What if we move $50k from TV to search?"*

```jsonc
// call: channels you leave out keep their current spend
{ "budget": { "tv": 150000, "search": 150000 } }

// result (abridged)
{
  "total_current_spend": 380000,
  "total_scenario_spend": 380000,
  "total_change": 34946,
  "total_change_ci": [-6686, 67128],
  "probability_change_positive": 0.935,
  "channels": [
    { "channel": "search", "scenario_spend": 150000, "change": 80000,  "change_ci": [60493, 101023] },
    { "channel": "social", "scenario_spend": 80000,  "change": 0,      "change_ci": [0, 0] },
    { "channel": "tv",     "scenario_spend": 150000, "change": -45000, "change_ci": [-83646, -21750] }
  ],
  "interactions": [
    { "channels": ["tv", "search"], "current_outcome": 30000, "scenario_outcome": 29946, "change": -54 }
  ]
}
```

At the same total budget the shift adds about $35k, and it does so in 93.5% of
posterior draws. The synergy barely moves, because TV's lower response and
search's higher response roughly cancel out.

### `optimize_budget`

*"What's the best split if no channel moves more than 30%?"*

```jsonc
// call
{ "max_change_pct": 0.3 }

// result (abridged)
{
  "total_scenario_spend": 380000,
  "total_change": 23606,
  "total_change_ci": [-16283, 55662],
  "probability_change_positive": 0.87,
  "channels": [
    { "channel": "search", "current_spend": 100000, "scenario_spend": 130000 },
    { "channel": "social", "current_spend": 80000,  "scenario_spend": 104000 },
    { "channel": "tv",     "current_spend": 200000, "scenario_spend": 146000 }
  ],
  "optimizer": {
    "total_budget": 380000,
    "unallocated": 0,
    "bounds": { "search": [70000, 130000], "social": [56000, 104000], "tv": [140000, 260000] }
  }
}
```

Leave `total_budget` out to re-split current spend, or set it to plan a bigger
or smaller budget. `min_spend` and `max_spend` pin individual channels, for
example a contractual TV minimum.

### `get_channel_contribution` and `get_model_summary`

`get_channel_contribution()` splits the $2.5M of revenue into baseline
($1.72M, 68.8%), each channel (search 14.0%, TV 9.6%, social 6.4%, each with
an interval) and the TV × search synergy ($30k, 1.2%). Pass
`{ "channel": "tv" }` for a single channel.

`get_model_summary()` returns totals (spend $380k, incremental revenue $780k,
overall ROI 2.05 with a 90% interval of 1.67 to 2.64), the health verdict
(`"model_health": "Usable with caution"`), the calibrated channels and the
`get_channel_roi` figures for every channel in one call.

## Using your own model

The server reads a folder of files. The [`data/`](data) folder has a complete
example of each.

| File | Required | Contents |
| --- | --- | --- |
| `model_info.json` | yes | `model_name`, `outcome`, `currency`, `period`, `total_outcome`, `baseline_outcome`; optional `ci_level`, `health` (fit diagnostics) and `calibration` (lift tests per channel) |
| `channel_summary.csv` | yes | `channel,spend,incremental_outcome,roi,mroi`, one row per channel |
| `response_curves.csv` | for scenarios | `channel,spend,incremental_outcome`, several spend levels per channel |
| `response_curve_draws.csv` | for intervals | `channel,draw,spend,incremental_outcome`, one curve per posterior draw |
| `interactions.csv` | no | `channel_a,channel_b,lift`: extra outcome the pair produces together at current spend |

**How synergy scales.** `lift` is the extra outcome at current spend. At other
spend levels it is multiplied by the share of each channel's current response
that is kept:

```
synergy = lift × (f_a(spend_a) / f_a(current_a)) × (f_b(spend_b) / f_b(current_b))
```

So it saturates along with the channels and falls to zero if either channel is
switched off. Make sure `baseline_outcome` excludes the lift, so that baseline,
channels and synergy add up to `total_outcome`.

Keep real results in `data/private/`, which is git-ignored.

### Fit and export with Meridian

The exporter is an optional extra, because Meridian brings TensorFlow with it:

```powershell
pip install -e ".[meridian]"
```

**Fit from a CSV and export in one step.** Describe your data in a JSON config;
[`examples/fit_config.example.json`](examples/fit_config.example.json) shows
the shape. Column mappings are passed straight to Meridian's
`CsvDataLoader`, `model_spec` to `ModelSpec` and `sampling` to the prior and
posterior samplers.

```powershell
rapid-mmm-fit --config fit_config.json --out results --currency CAD
```

This fits the model, writes the export to `results/` and saves the fitted
model next to it. The export includes the fit diagnostics behind
`get_model_health`.

**Hold out weeks** to see how the model predicts data it wasn't fitted on.
Add a `holdout` block with date ranges, or a random share of geo-weeks:

```jsonc
"holdout": { "dates": [["2026-05-04", "2026-06-29"]] }
// or
"holdout": { "random_ratio": 0.1, "seed": 0 }
```

This becomes Meridian's `HoldoutSpec`, and the health block then reports
train and test R², MAPE and wMAPE separately.

**Calibrate with experiments.** If you ran a lift test (a geo experiment or a
conversion lift study), add it to a `calibration` list:

```json
"calibration": [{
  "channel": "search", "roi": 3.3, "standard_error": 0.45,
  "start_date": "2026-03-02", "end_date": "2026-04-12", "total_spend": 40000
}]
```

`roi` is the incremental outcome per unit of spend the test measured, and
`total_spend` what the channel spent during the test. `kpi_type` defaults to
`"revenue"`. The tests go to Meridian's `CalibrationBuilder`, which turns them
into ROI priors for those channels (several tests per channel are combined),
and the fit uses `media_prior_type: "roi"` unless `model_spec` says otherwise.
The export records each test, which is how `get_channel_roi` can say a channel
was calibrated with an experiment. Models exported with `rapid-mmm-export`
also record calibration when their ROI priors were built this way. A full fit with the default sampling settings is slow on a
CPU; Colab with a GPU is the easy option.

**Export a model you already fitted**, for example in a notebook:

```powershell
rapid-mmm-export --model model.binpb --out results --draws 200
```

`--model` takes a file saved with Meridian's `save_meridian` (`.binpb`,
`.txtpb`) or the older `save_mmm` pickle. Add `--interactions lift.csv` to
include synergy evidence; the exporter subtracts it from baseline so totals
still add up. `--multipliers` sets the spend levels for the curves (default
0.25× to 3× current spend).

The exporter builds response curves the same way Meridian does: it scales
each channel's historical media by a multiplier across all geos and weeks and
reads the incremental outcome for every posterior draw. Its ROI and mROI
match Meridian's own `Analyzer.roi()` and `Analyzer.marginal_roi()` means.
[`tests/test_meridian_fit.py`](tests/test_meridian_fit.py) checks that, along
with the holdout and calibration path, on a small real fit (Meridian 2.2.2,
about two minutes on a Colab CPU):

| Channel | ROI (export) | ROI (Meridian) | mROI (export) | mROI (Meridian) |
| --- | --- | --- | --- | --- |
| tv | 0.6231 | 0.6231 | 0.2956 | 0.2956 |
| search | 2.3737 | 2.3737 | 1.2253 | 1.2253 |
| social | 1.4422 | 1.4422 | 0.7241 | 0.7241 |

That fit is deliberately tiny (2 chains of 60 draws), and `get_model_health`
says so: verdict "Not reliable", because the chains haven't converged (R-hat
2.84) and the holdout R² is −29.96. Its real health block is kept in
[`tests/fixtures/`](tests/fixtures/meridian_2_2_2_health.json) so the normal
test suite checks the verdict against Meridian's actual output format. The
test is skipped unless Meridian is installed:

```powershell
pip install -e ".[meridian,dev]"
pytest -m meridian
```

## Limitations

- **Synergies are an input, not an estimate.** Meridian assumes media effects
  add up, so the synergy file has to come from evidence outside the model,
  such as an experiment. Its lift is treated as fixed; only the channel
  responses it scales with carry posterior uncertainty.
- **The optimiser plans on the point-estimate curves**, then scores the plan
  on every posterior draw. It does not search for the plan that is most
  robust to uncertainty, though `probability_change_positive` tells you how
  much to trust the one it finds.
- **Curves are aggregate.** They assume the historical flighting pattern across
  geos and weeks, and spend beyond the last exported point is treated as fully
  saturated, so the server never extrapolates past what the model saw.
- **Between exported points, curves are linear**, so optimised plans tend to
  land on curve points. Export more multipliers for a smoother curve.
- **The health verdict is a screen, not a sign-off.** It summarises
  Meridian's own checks and a few thresholds (R-hat 1.2 and 10, holdout MAPE
  20%). A "Healthy" model can still be wrong if, say, an important driver is
  missing from the data.
- **Calibration works through priors.** A lift test shapes a channel's ROI
  prior; the posterior can still move away from it if the data disagrees.
  Compare the model's ROI with the test's before treating it as confirmed.

## Project layout

```
data/                         synthetic MMM outputs
examples/fit_config.example.json
scripts/generate_synthetic_data.py
src/meridian_mcp/
  results.py                  loading, intervals, scenarios, optimiser
  server.py                   MCP tool definitions
  meridian_export.py          fit Meridian and export (optional extra)
tests/
  test_results.py             logic, intervals, synergy, optimiser, tools
  test_health.py              health verdicts, calibration notes, import hygiene
  test_export.py              exporter round trip, holdout and calibration config
  test_meridian_fit.py        tiny real Meridian fit (pytest -m meridian)
  fixtures/                   health block from a real Meridian 2.2.2 fit
```
