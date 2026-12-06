# Rapid MMM: talk to your marketing mix model

[![tests](https://github.com/dataloton/rapid-mmm/actions/workflows/tests.yml/badge.svg)](https://github.com/dataloton/rapid-mmm/actions/workflows/tests.yml)
![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

An [MCP](https://modelcontextprotocol.io) server that lets an AI assistant
answer questions about a marketing mix model (MMM), such as one fitted with
Google's [Meridian](https://github.com/google/meridian), using the model's own
numbers.

> **The data in this repo is synthetic.** The channels, spend, ROI and
> response curves in `data/` are made-up numbers for demonstration. They do not
> come from a real model or a real business.

## The problem

An MMM answers the questions a marketing team cares about most: which channels
pay back, how much revenue each one drives, and what happens if budget moves.
But the answers usually live in a notebook or a slide deck that only the
analyst who built the model can query. Everyone else has to file a request and
wait.

rapid-mmm puts the model's outputs behind a small set of tools that any MCP
client (Claude Desktop, Claude Code and others) can call. A marketer can ask
*"what if we move $50k from TV to search?"* in plain language. The assistant
calls `run_budget_scenario`, and the answer comes from the model's response
curves rather than from the assistant's guesswork.

## Example conversation

Here is the kind of exchange the server makes possible, run against the
synthetic data in this repo. Every number comes from a tool call, not from the
assistant's own estimate.

> **You:** We have an extra $50k for next half. Where should it go?
>
> **Assistant:** *calls `get_model_summary`, then `run_budget_scenario` three
> times, once per channel*
>
> Search. Adding the $50k to each channel in turn gives:
>
> | Extra $50k goes to | Added revenue | Return per extra $ |
> | --- | --- | --- |
> | Search | +$80,000 | $1.60 |
> | Social | +$51,250 | $1.03 |
> | TV | +$25,000 | $0.50 |
>
> Search still has room before it saturates (marginal ROI 1.8), while TV is
> already past the point where the next dollar pays back (marginal ROI 0.6).
> Search's curve flattens past about $150k, so a second $50k there would be
> worth much less. These are point estimates from the model's response
> curves, without credible intervals.
>
> **You:** And if we also took $50k out of TV?
>
> **Assistant:** *calls `run_budget_scenario` with TV at $150k and search at
> $150k*
>
> At the original $380k total, moving $50k from TV to search adds about $35k
> of revenue: search gains $80k and TV loses $45k.

## How it works

```mermaid
flowchart LR
    A["Fitted MMM<br/>(e.g. Meridian)"] -->|export once| B["data/<br/>model_info.json<br/>channel_summary.csv<br/>response_curves.csv"]
    B --> C["results.py<br/>load, ROI, contribution,<br/>scenario maths"]
    C --> D["server.py<br/>MCP tools"]
    D <-->|stdio| E["MCP client<br/>Claude Desktop / Code"]
```

- **Export, don't embed.** The server reads plain files exported from a fitted
  model instead of loading the model itself. It starts instantly, needs no
  TensorFlow or Meridian install, and works with any MMM that can produce the
  same three files.
- **[`results.py`](src/meridian_mcp/results.py)** holds all the logic: loading
  the files, ROI and contribution lookups, and budget scenarios. It has no MCP
  dependency, so it is tested on its own.
- **[`server.py`](src/meridian_mcp/server.py)** is a thin layer that registers
  each function as an MCP tool, using the official
  [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk).
- **Budget scenarios** look up each channel's new spend on its response curve,
  interpolating linearly between exported points. Spend beyond the last point
  is treated as fully saturated, so the server never extrapolates past what the
  model saw.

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
| `get_model_summary()` | Totals, plus spend, incremental outcome, ROI and mROI per channel |
| `get_channel_roi(channel)` | Spend, incremental outcome, ROI and marginal ROI for one channel |
| `get_channel_contribution(channel?)` | Share of total outcome from each channel and from baseline |
| `run_budget_scenario(budget)` | Predicted incremental outcome for a new spend per channel |

The examples below are real outputs from the synthetic data.

### `get_channel_roi`

*"What's the ROI on search?"*

```jsonc
// call
{ "channel": "search" }

// result
{
  "channel": "search",
  "spend": 100000.0,
  "incremental_outcome": 350000.0,
  "roi": 3.5,
  "mroi": 1.8,
  "currency": "USD",
  "period": "2026-01-01/2026-06-30"
}
```

`roi` is incremental revenue per dollar spent so far. `mroi` (marginal ROI) is
the return on the *next* dollar, which is what matters for budget decisions.

### `get_channel_contribution`

*"How much of our revenue does marketing actually drive?"*

```jsonc
// call
{}

// result
{
  "outcome": "revenue",
  "period": "2026-01-01/2026-06-30",
  "total_outcome": 2500000.0,
  "baseline_outcome": 1750000.0,
  "baseline_share": 0.7,
  "channels": [
    { "channel": "search", "incremental_outcome": 350000.0, "share_of_total": 0.14 },
    { "channel": "social", "incremental_outcome": 160000.0, "share_of_total": 0.064 },
    { "channel": "tv",     "incremental_outcome": 240000.0, "share_of_total": 0.096 }
  ]
}
```

Pass `{ "channel": "tv" }` to get a single channel. Baseline is the revenue the
model attributes to non-media factors such as brand, seasonality and price.

### `run_budget_scenario`

*"What if we move $50k from TV to search?"*

```jsonc
// call: channels you leave out keep their current spend
{ "budget": { "tv": 150000, "search": 150000 } }

// result (abridged)
{
  "currency": "USD",
  "total_current_spend": 380000.0,
  "total_scenario_spend": 380000.0,
  "total_current_incremental_outcome": 750000.0,
  "total_scenario_incremental_outcome": 785000.0,
  "total_change": 35000.0,
  "scenario_roi": 2.0657894736842106,
  "channels": [
    { "channel": "search", "current_spend": 100000.0, "scenario_spend": 150000.0, "change": 80000.0 },
    { "channel": "social", "current_spend": 80000.0,  "scenario_spend": 80000.0,  "change": 0.0 },
    { "channel": "tv",     "current_spend": 200000.0, "scenario_spend": 150000.0, "change": -45000.0 }
  ],
  "note": "Interpolated from exported response curves; spend beyond the last curve point is treated as fully saturated."
}
```

At the same total budget, the shift adds $35k of incremental revenue. That
matches the mROI figures: TV's next dollar returns $0.60 and search's returns
$1.80. Each channel row also carries its current and scenario incremental
outcome; they're trimmed here for space.

### `list_channels` and `get_model_summary`

`list_channels()` returns `["search", "social", "tv"]`.
`get_model_summary()` returns the totals (spend $380k, incremental revenue
$750k, overall ROI 1.97) and the `get_channel_roi` figures for every channel in
one call.

## Using your own model

Put three files in a folder and point `MMM_DATA_DIR` at it. The
[`data/`](data) folder has a complete example of each.

| File | Contents |
| --- | --- |
| `model_info.json` | `model_name`, `outcome`, `currency`, `period`, `total_outcome`, `baseline_outcome` |
| `channel_summary.csv` | `channel,spend,incremental_outcome,roi,mroi`, one row per channel |
| `response_curves.csv` | `channel,spend,incremental_outcome`, several spend levels per channel |

With Meridian, the `Analyzer` summary metrics supply the channel summary and
its response curves supply the curve points. Export curves that cover the
spend range you want to test, since scenarios don't extrapolate past them.

Keep real results in `data/private/`, which is git-ignored.

## Limitations

- Scenarios use point estimates. Meridian is Bayesian, but this server doesn't
  yet carry credible intervals through to the answers.
- Each channel is evaluated on its own curve, so interactions between channels
  aren't modelled.
- The server reads a fixed export. It doesn't refit the model or optimise the
  budget for you.

## Project layout

```
data/                   synthetic MMM outputs
src/meridian_mcp/
  results.py            loading and analysis logic
  server.py             MCP tool definitions
tests/test_results.py   unit tests for the logic and tool registration
```
