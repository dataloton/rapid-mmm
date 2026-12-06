# datalton: MMM MCP server

An [MCP](https://modelcontextprotocol.io) server that exposes the results of a
marketing mix model (MMM), such as one fitted with
[Meridian](https://github.com/google/meridian), as tools. An MCP client
(Claude Desktop, Claude Code, etc.) can then ask about channel ROI and
contribution and try budget scenarios.

## Tools

| Tool | What it does |
| --- | --- |
| `list_channels` | Media channels in the model |
| `get_model_summary` | Totals plus per-channel spend, incremental outcome, ROI, mROI |
| `get_channel_roi(channel)` | Spend, incremental outcome, ROI and mROI for one channel |
| `get_channel_contribution(channel?)` | Share of total outcome from each channel and from baseline |
| `run_budget_scenario(budget)` | Predicted incremental outcome for a new spend per channel |

## Setup

Requires Python 3.12+.

```powershell
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
pytest
```

## Data files

The server reads MMM output files from a folder rather than loading the model
itself, so it starts fast and doesn't need Meridian or TensorFlow installed.
It uses `data/` by default, which holds made-up sample outputs; point it at
your own with `MMM_DATA_DIR`.

**`model_info.json`**: model metadata.

```json
{
  "model_name": "my-mmm",
  "outcome": "revenue",
  "currency": "USD",
  "period": "2026-01-01/2026-06-30",
  "total_outcome": 2500000,
  "baseline_outcome": 1750000
}
```

**`channel_summary.csv`**: one row per channel.

```csv
channel,spend,incremental_outcome,roi,mroi
search,100000,350000,3.5,1.8
```

**`response_curves.csv`**: incremental outcome at several spend levels per
channel, used by `run_budget_scenario`.

```csv
channel,spend,incremental_outcome
search,50000,220000
search,100000,350000
```

With Meridian, the summary metrics from `Analyzer` give the channel summary,
and its response curves give the curve points. `run_budget_scenario`
interpolates linearly between curve points; spend past the last point is
treated as fully saturated, so export curves that cover the spend range you
want to test.

Put real results in `data/private/`, which is git-ignored.

## Use with Claude

Claude Code:

```powershell
claude mcp add mmm -e MMM_DATA_DIR=C:\path\to\data -- C:\path\to\datalton\.venv\Scripts\meridian-mcp.exe
```

Claude Desktop (`claude_desktop_config.json`):

```json
{
  "mcpServers": {
    "mmm": {
      "command": "C:\path\to\datalton\.venv\Scripts\meridian-mcp.exe",
      "env": { "MMM_DATA_DIR": "C:\path\to\data" }
    }
  }
}
```
