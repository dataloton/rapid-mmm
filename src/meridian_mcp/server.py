"""MCP server exposing Meridian MMM results as tools.

Run with:  meridian-mcp   (stdio transport)
Set MERIDIAN_RESULTS_PATH to the exported results JSON.
"""

from __future__ import annotations

import os
from functools import lru_cache

from mcp.server.mcpserver import MCPServer

from .results import MMMResults

DEFAULT_RESULTS_PATH = "data/sample_results.json"

mcp = MCPServer("meridian-mmm")


@lru_cache(maxsize=1)
def get_results() -> MMMResults:
    path = os.environ.get("MERIDIAN_RESULTS_PATH", DEFAULT_RESULTS_PATH)
    return MMMResults.load(path)


@mcp.tool()
def list_channels() -> list[str]:
    """List the media channels in the MMM."""
    return get_results().list_channels()


@mcp.tool()
def get_model_summary() -> dict:
    """Totals and per-channel spend, incremental outcome, ROI and mROI."""
    return get_results().summary()


@mcp.tool()
def get_channel_roi(channel: str) -> dict:
    """Spend, incremental outcome, ROI and marginal ROI for one channel."""
    return get_results().channel_roi(channel)


@mcp.tool()
def run_budget_scenario(budget: dict[str, float]) -> dict:
    """Predict incremental outcome for a new spend per channel.

    `budget` maps channel name to spend for the period; channels left out keep
    their current spend. Returns per-channel and total changes vs. current.
    """
    return get_results().run_scenario(budget)


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
