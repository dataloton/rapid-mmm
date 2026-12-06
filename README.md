# datalton — Meridian MMM MCP server

An [MCP](https://modelcontextprotocol.io) server that exposes the results of a
[Meridian](https://github.com/google/meridian) marketing mix model as tools, so
an MCP client (Claude Desktop, Claude Code, etc.) can ask about channel ROI and
try budget scenarios.

## Tools

| Tool | What it does |
| --- | --- |
| `list_channels` | Media channels in the model |
| `get_model_summary` | Totals plus per-channel spend, incremental outcome, ROI, mROI |
| `get_channel_roi(channel)` | Spend, incremental outcome, ROI and mROI for one channel |
| `run_budget_scenario(budget)` | Predicted incremental outcome for a new spend per channel |

## Setup

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
pytest
```

## Results file

The server reads a JSON export of your fitted model rather than loading the
model itself, so it starts fast and doesn't need Meridian or TensorFlow
installed. Point it at your file with `MERIDIAN_RESULTS_PATH` (defaults to
`data/sample_results.json`).

```json
{
  "model_name": "my-mmm",
  "outcome": "revenue",
  "currency": "USD",
  "period": "2026-01-01/2026-06-30",
  "channels": [
    {
      "name": "search",
      "spend": 100000,
      "incremental_outcome": 350000,
      "roi": 3.5,
      "mroi": 1.8,
      "response_curve": [
        {"spend": 50000, "incremental_outcome": 220000},
        {"spend": 100000, "incremental_outcome": 350000}
      ]
    }
  ]
}
```

Fill it from Meridian's `Analyzer` output: the summary metrics give spend,
incremental outcome, ROI and mROI per channel, and the response curves give
the `response_curve` points. `run_budget_scenario` interpolates linearly
between those points; spend past the last point is treated as fully saturated,
so export curves that cover the spend range you want to test.

Files in `data/` other than the sample are git-ignored, so real results stay
out of the repo.

## Use with Claude

Claude Code:

```powershell
claude mcp add meridian -e MERIDIAN_RESULTS_PATH=C:\path\to\results.json -- meridian-mcp
```

Claude Desktop (`claude_desktop_config.json`):

```json
{
  "mcpServers": {
    "meridian": {
      "command": "C:\path\to\datalton\.venv\Scripts\meridian-mcp.exe",
      "env": { "MERIDIAN_RESULTS_PATH": "C:\path\to\results.json" }
    }
  }
}
```
