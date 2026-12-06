"""MCP server exposing marketing mix model (MMM) results as tools.

Run with:  meridian-mcp   (stdio transport)
Set MMM_DATA_DIR to the folder of exported MMM output files.
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from mcp.server.mcpserver import MCPServer

from .results import MMMResults

DEFAULT_DATA_DIR = Path(__file__).resolve().parents[2] / "data"

mcp = MCPServer("meridian-mmm")


@lru_cache(maxsize=1)
def get_results() -> MMMResults:
    return MMMResults.load(os.environ.get("MMM_DATA_DIR", DEFAULT_DATA_DIR))


@mcp.tool()
def list_channels() -> list[str]:
    """List the media channels in the MMM."""
    return get_results().list_channels()


@mcp.tool()
def get_model_summary() -> dict:
    """Totals and per-channel spend, incremental outcome, ROI and mROI,
    with credible intervals when posterior draws are available."""
    return get_results().summary()


@mcp.tool()
def get_channel_roi(channel: str) -> dict:
    """Spend, incremental outcome, ROI and marginal ROI for one channel, with
    credible intervals and P(ROI > 1) when posterior draws are available.
    Says whether the channel's ROI was calibrated with a lift test, and lists
    any warnings Meridian raised about the channel."""
    return get_results().channel_roi(channel)


@mcp.tool()
def get_model_health() -> dict:
    """How far to trust the model: a plain-English verdict ("Healthy",
    "Usable with caution", "Not reliable" or "Unknown") with warnings, plus
    the diagnostics behind it: Meridian's quality checks and health score,
    max R-hat (chain convergence), in-sample and holdout R², MAPE and wMAPE,
    per-channel warnings and which channels were calibrated with experiments.
    Check this before relying on ROI or budget answers."""
    return get_results().model_health()


@mcp.tool()
def get_channel_contribution(channel: str | None = None) -> dict:
    """Share of total outcome driven by each channel, and by baseline.

    Pass `channel` for one channel; leave it out for all channels.
    """
    return get_results().channel_contribution(channel)


@mcp.tool()
def run_budget_scenario(budget: dict[str, float]) -> dict:
    """Predict incremental outcome for a new spend per channel.

    `budget` maps channel name to spend for the period; channels left out keep
    their current spend. Returns per-channel and total changes vs. current,
    including channel interactions. When the model exported posterior draws,
    each change has a credible interval and the result includes the
    probability that the total change is positive.
    """
    return get_results().run_scenario(budget)


@mcp.tool()
def optimize_budget(
    total_budget: float | None = None,
    min_spend: dict[str, float] | None = None,
    max_spend: dict[str, float] | None = None,
    max_change_pct: float | None = None,
) -> dict:
    """Find the spend per channel that maximises predicted incremental outcome.

    `total_budget` defaults to current total spend. `min_spend` / `max_spend`
    map channel name to a bound. `max_change_pct` limits every channel to
    +/- that fraction of its current spend (e.g. 0.3 for +/-30%). Spend is
    never pushed past the end of a channel's response curve. Returns the plan
    in the same shape as run_budget_scenario, plus the bounds used.
    """
    return get_results().optimize_budget(
        total_budget=total_budget,
        min_spend=min_spend,
        max_spend=max_spend,
        max_change_pct=max_change_pct,
    )


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
