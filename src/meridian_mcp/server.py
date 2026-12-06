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
    """Totals and per-channel spend, incremental outcome, ROI and mROI."""
    return get_results().summary()


@mcp.tool()
def get_channel_roi(channel: str) -> dict:
    """Spend, incremental outcome, ROI and marginal ROI for one channel."""
    return get_results().channel_roi(channel)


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
    their current spend. Returns per-channel and total changes vs. current.
    """
    return get_results().run_scenario(budget)


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
