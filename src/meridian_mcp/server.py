"""MCP server exposing marketing mix model (MMM) results as tools.

Run with:  meridian-mcp   (stdio transport)

Models are found via MMM_MODELS (a models.json path, or name=folder pairs),
else MMM_DATA_DIR (one export folder, or a folder with models.json), else the
bundled samples. Every tool takes an optional `model`; the first model is the
default, so a single-model setup works exactly as before.
"""

from __future__ import annotations

from functools import lru_cache

from mcp.server.mcpserver import MCPServer

from .compare import compare_models as _compare
from .models import DEFAULT_DATA_DIR, ModelSet  # noqa: F401  (re-exported)
from .results import MMMResults

mcp = MCPServer("meridian-mmm")


@lru_cache(maxsize=1)
def get_models() -> ModelSet:
    return ModelSet.from_env()


def get_results(model: str | None = None) -> MMMResults:
    return get_models().get(model)


def _tag(result: dict, model: str | None) -> dict:
    """Name the model in answers when more than one is loaded."""
    models = get_models()
    if len(models.names) > 1:
        return {"model": model or models.default, **result}
    return result


@mcp.tool()
def list_models() -> list[dict]:
    """The models loaded (name, engine, period, channels, health verdict).
    The first is the default for every tool that takes `model`."""
    return get_models().describe()


@mcp.tool()
def list_channels(model: str | None = None) -> list[str]:
    """List the media channels in the MMM."""
    return get_results(model).list_channels()


@mcp.tool()
def get_model_summary(model: str | None = None) -> dict:
    """Totals and per-channel spend, incremental outcome, ROI and mROI,
    with credible intervals when posterior draws are available. For a Robyn
    model the intervals are the range across its Pareto-optimal models
    (model-selection spread, not a posterior), and the result says so."""
    return _tag(get_results(model).summary(), model)


@mcp.tool()
def get_channel_roi(channel: str, model: str | None = None) -> dict:
    """Spend, incremental outcome, ROI and marginal ROI for one channel, with
    credible intervals and P(ROI > 1) when posterior draws are available.
    For a Robyn model these become the range across its Pareto-optimal models
    and "k of N models" with ROI above 1 (model-selection spread, not a
    posterior). Says whether the channel's ROI was calibrated with a lift
    test, lists any warnings the model's checks raised about the channel, and
    flags a response curve that isn't concave (curve_shape)."""
    return _tag(get_results(model).channel_roi(channel), model)


@mcp.tool()
def get_model_health(model: str | None = None) -> dict:
    """How far to trust the model: a plain-English verdict ("Healthy",
    "Usable with caution", "Not reliable" or "Unknown") with warnings, plus
    the diagnostics behind it: quality checks, max R-hat (chain convergence),
    in-sample and holdout R², MAPE and wMAPE, per-channel warnings and which
    channels were calibrated with experiments.
    Check this before relying on ROI or budget answers."""
    return _tag(get_results(model).model_health(), model)


@mcp.tool()
def get_channel_contribution(channel: str | None = None, model: str | None = None) -> dict:
    """Share of total outcome driven by each channel, and by baseline.

    Pass `channel` for one channel; leave it out for all channels.
    """
    return _tag(get_results(model).channel_contribution(channel), model)


@mcp.tool()
def run_budget_scenario(budget: dict[str, float], model: str | None = None) -> dict:
    """Predict incremental outcome for a new spend per channel.

    `budget` maps channel name to spend for the period; channels left out keep
    their current spend. Returns per-channel and total changes vs. current,
    including channel interactions. When the model exported posterior draws,
    each change has a credible interval and the result includes the
    probability that the total change is positive. For a Robyn model these
    are the range across its models and "k of N models" with a gain.
    """
    return _tag(get_results(model).run_scenario(budget), model)


@mcp.tool()
def optimize_budget(
    total_budget: float | None = None,
    min_spend: dict[str, float] | None = None,
    max_spend: dict[str, float] | None = None,
    max_change_pct: float | None = None,
    objective: str = "mean",
    min_prob_gain: float | None = None,
    model: str | None = None,
) -> dict:
    """Find the spend per channel that maximises predicted incremental outcome.

    `total_budget` defaults to current total spend. `min_spend` / `max_spend`
    map channel name to a bound. `max_change_pct` limits every channel to
    +/- that fraction of its current spend (e.g. 0.3 for +/-30%). Spend is
    never pushed past the end of a channel's response curve.

    `objective`: "mean" (default) maximises the expected outcome; "p10"
    maximises the 10th percentile of total outcome across the model's draws,
    a cautious plan that gives up some expected gain to protect the downside.
    `min_prob_gain` (e.g. 0.8) keeps only plans that beat the current one in
    at least that share of draws (for Robyn: of models), then applies the
    objective among them; a warning says so if no plan meets it. Both need
    exported draws.

    Returns the plan in the same shape as run_budget_scenario, plus an
    `optimizer` block naming the objective used, its value, the plan's mean
    gain, p10 and P(gain), and the bounds.
    """
    return _tag(get_results(model).optimize_budget(
        total_budget=total_budget,
        min_spend=min_spend,
        max_spend=max_spend,
        max_change_pct=max_change_pct,
        objective=objective,
        min_prob_gain=min_prob_gain,
    ), model)


@mcp.tool()
def compare_models(models: list[str] | None = None,
                   max_change_pct: float | None = None,
                   objective: str = "mean",
                   min_prob_gain: float | None = None) -> dict:
    """Compare two or more models channel by channel.

    For each channel: ROI, mROI and share of outcome with intervals from every
    model, and a verdict: "agree" (ROI intervals overlap substantially),
    "disagree", or "inconclusive" (a model's ROI interval is wider than the
    ROI). Also whether the models rank channels the same way, whether their
    optimised budgets move each channel the same direction, holdout fit when
    the models held out the same window, warnings (different periods,
    currencies, spend) and a plain-English summary that names the channels to
    test with an experiment. Compares channel curves only, without synergy.
    With three or more models, each channel also gets pairwise verdicts and,
    when one model disagrees with all the others, names it as the outlier.
    A Robyn model's intervals are the range across its Pareto-optimal models
    (model-selection spread, not a posterior); a warning says so.
    `models` defaults to all loaded models; `max_change_pct`, `objective` and
    `min_prob_gain` are passed to each model's optimiser.
    """
    ms = get_models()
    names = models or ms.names
    return _compare({n: ms.get(n) for n in names}, max_change_pct=max_change_pct,
                    objective=objective, min_prob_gain=min_prob_gain)


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
