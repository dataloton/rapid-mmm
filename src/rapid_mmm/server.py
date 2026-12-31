"""MCP server exposing marketing mix model (MMM) results as tools.

Run with:  rapid-mmm-server   (stdio transport; meridian-mcp still works)

Models are found via MMM_MODELS (a models.json path, or name=folder pairs),
else MMM_DATA_DIR (one export folder, or a folder with models.json), else the
bundled samples. Every tool takes an optional `model`; the first MMM is the
default, so a single-model setup works exactly as before. Tools that answer
about spend take an optional `geo` for a geo-level model (the hb engine): the
answer is that geo's own curves, spend and synergy. Benchmark and MTA
folders load as evidence (get_model_health, compare_models,
get_mta_crosscheck), never as models.
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Annotated

from mcp.server.mcpserver import MCPServer
from pydantic import Field

from . import __version__
from .compare import compare_models as _compare
from .errors import UserValueError, mcp_guard, require_extra
from .models import DEFAULT_DATA_DIR, ModelSet  # noqa: F401  (re-exported)
from .results import MMMResults

# The name and version a client sees in the MCP handshake (directories such
# as Glama show them). The old command name, meridian-mcp, still starts it.
mcp = MCPServer("rapid-mmm", version=__version__)


def tool():
    """Register a tool with the server behind the error boundary.

    The SDK gets a guarded copy (`errors.mcp_guard`): every failure reaches the
    client as a ToolError with what happened, why and what to do, instead of
    the bare "Error executing tool <name>". The module keeps the plain
    function, so Python callers (notebooks, tests) still get the original
    exception types.
    """
    def register(fn):
        mcp.add_tool(mcp_guard(fn), name=fn.__name__, description=fn.__doc__)
        return fn
    return register


# The SDK wraps a list answer as {"result": [...]} and would describe it only
# as "Result": this is the output schema a client reads for list_channels.
ChannelNames = Annotated[
    list[Annotated[str, Field(description="One channel's name, exactly as other tools' `channel` and "
                                          "`budget` arguments take it.")]],
    Field(title="Channels", description="The model's media channels, one name each, in alphabetical order.")]


@lru_cache(maxsize=1)
def get_models() -> ModelSet:
    return ModelSet.from_env()


def get_results(model: str | None = None, geo: str | None = None) -> MMMResults:
    return get_models().get(model).for_geo(geo)


def _tag(result: dict, model: str | None, geo: str | None = None) -> dict:
    """Name the model in answers when more than one is loaded, and the geo
    when the answer is for one. An answer from the bundled sample starts
    by saying so: any of these can be the first thing asked."""
    models = get_models()
    if geo:
        result = {"geo": geo, **result}
    if len(models.names) > 1:
        result = {"model": model or models.default, **result}
    return _with_default_sample_note(result, SHORT_SAMPLE_NOTE)


def _with_every_model(result: dict, budget: dict[str, float], geo: str | None) -> dict:
    """The same budget put to every loaded model, before the one model's
    numbers: whether the models agree decides how far to trust them."""
    models = get_models()
    if len(models.names) < 2:
        return result
    from .every_model import every_model_answer
    verdicts = {n: models.model_health(n)["verdict"] for n in models.names}
    return {"every_model": every_model_answer(models.models, budget, geo=geo, verdicts=verdicts), **result}


@tool()
def list_models() -> list[dict]:
    """The models loaded (name, kind, engine, period, channels, health
    verdict). kind is "mmm" for a marketing mix model; "benchmark" (a
    no-media forecast) and "mta" (multi-touch attribution) are evidence:
    listed, but not usable with channel, scenario or optimiser tools and
    never part of compare_models' verdicts. The first MMM is the default for
    every tool that takes `model`. With the bundled sample, the first entry
    carries `sample_note`: what the sample is and how far to trust it. When
    some engines are set up and not fitted yet, the first entry carries
    `not_fitted`: each one's name and fit command. The server reads the
    models when it starts, so a later fit shows after a restart."""
    models = get_models()
    out = models.describe()
    note = _default_sample_note()
    if note and out:
        out[0] = {"sample_note": note, **out[0]}
    if models.unfitted:
        out[0] = {"not_fitted": models.unfitted, **out[0]}
    return out


@tool()
def list_channels(model: str | None = None) -> ChannelNames:
    """The names of the media channels in one model, as a plain list in
    alphabetical order. Use it to get the exact names that other tools'
    `channel` and `budget` arguments take. For each channel's spend and ROI
    use `get_model_summary`; for which models are loaded, `list_models`.

    Each item is one channel's name, such as "tv". There are no figures and
    no baseline. `model`: a loaded model's name; the default is the first.
    """
    return get_results(model).list_channels()


@tool()
def get_model_summary(model: str | None = None, geo: str | None = None) -> dict:
    """Totals and per-channel spend, incremental outcome, ROI and mROI,
    with credible intervals when posterior draws are available. For a Robyn
    model the intervals are the range across its Pareto-optimal models
    (model-selection spread, not a posterior), and the result says so.
    Synergies list each pair's lift, whether the model estimated it or it
    was supplied ("source"), and for an estimated one its interval and
    P(synergy > 0). A geo-level model lists its `geos`; pass `geo` for one."""
    return _tag(get_results(model, geo).summary(), model, geo)


@tool()
def get_channel_roi(channel: str, model: str | None = None, geo: str | None = None) -> dict:
    """Spend, incremental outcome, ROI and marginal ROI for one channel, with
    credible intervals and P(ROI > 1) when posterior draws are available
    (no P(ROI > 1) for a count, such as orders: 1 isn't its break-even).
    For a Robyn model these become the range across its Pareto-optimal models
    and "k of N models" with ROI above 1 (model-selection spread, not a
    posterior). Says whether the channel's ROI was calibrated with a lift
    test, lists any warnings the model's checks raised about the channel,
    flags a response curve that isn't concave (curve_shape) and lists the
    channel's synergies with their intervals. `geo`: that geo's ROI, for a
    geo-level model."""
    return _tag(get_results(model, geo).channel_roi(channel), model, geo)


@tool()
def get_model_health(model: str | None = None) -> dict:
    """How far to trust the model: a plain-English verdict ("Healthy",
    "Usable with caution", "Not reliable" or "Unknown") with warnings, plus
    the diagnostics behind it: quality checks, max R-hat (chain convergence),
    in-sample and holdout R², MAPE and wMAPE, per-channel warnings and which
    channels were calibrated with experiments.
    When a no-media benchmark is loaded (rapid-mmm-benchmark-arima), adds
    what_media_adds: the model's holdout MAPE and R² against a forecast using
    the same controls but no media, with a plain verdict; a model that
    doesn't beat it is warned about and can't be "Healthy".
    Check this before relying on ROI or budget answers."""
    return _with_default_sample_note(_tag(get_models().model_health(model), model), DEFAULT_SAMPLE_NOTE)


@tool()
def get_channel_contribution(channel: str | None = None, model: str | None = None,
                             geo: str | None = None) -> dict:
    """How the total outcome splits into baseline, each channel and the
    synergies between channels, which together add up to the total. Use it
    for "what share of revenue comes from TV?". For return on spend use
    `get_channel_roi`; for totals, spend and ROI in one answer,
    `get_model_summary`; for what a change in spend would do,
    `run_budget_scenario`.

    Main fields: `total_outcome`; `baseline_outcome` and `baseline_share`;
    `channels`, a row per channel with `incremental_outcome` and
    `share_of_total` (0.14 is 14%); `interactions`, a row per synergy;
    `uncertainty`, what the intervals are. The intervals (at `ci_level`) are
    there only when the model has draws. A channel's figure is its own
    effect without synergy, so it can differ from `get_channel_roi`'s, which
    is what switching the channel off would lose.

    `channel`: only that channel's row, without the total, baseline and
    synergies. `geo`: shares within that geo, for a geo-level model.
    """
    return _tag(get_results(model, geo).channel_contribution(channel), model, geo)


@tool()
def get_creative_effectiveness(channel: str | None = None, model: str | None = None) -> dict:
    """How each creative performs against its channel (hb engine only).

    Per creative: spend, incremental outcome, ROI and relative_effect, its
    effect per unit of spend against the channel's spend-weighted average
    (1 = average), with an interval, P(above the channel average) and a
    plain reading. Creatives with too little spend, too few active weeks or
    spend that moves with a sibling's are flagged: their effect is what
    their attributes predict, not estimated on its own. Also the attribute
    effects (e.g. 15s vs 30s), compared within channels. `channel` limits
    the answer to one channel's creatives.
    """
    return _tag(get_results(model).creative_effectiveness(channel), model)


@tool()
def run_budget_scenario(budget: dict[str, float], model: str | None = None,
                        geo: str | None = None) -> dict:
    """Predict incremental outcome for a new spend per channel.

    `budget` maps channel name to spend for the period; channels left out keep
    their current spend. Returns per-channel and total changes vs. current,
    including channel interactions. When the model exported posterior draws,
    each change has a credible interval and the result includes the
    probability that the total change is positive. For a Robyn model these
    are the range across its models and "k of N models" with a gain. An
    estimated synergy's own uncertainty is carried draw by draw. `geo`:
    budget and answer for that geo alone, for a geo-level model.

    When the budget changes total spend, `total_change` is before that
    spend. `net_change` takes it off (or adds a saving back), with its own
    interval and probability_net_positive: report those, since revenue can
    rise by less than the extra spend. `net_note` says so in words.

    With several models loaded, `every_model` gives each one's answer to
    the same budget and a `verdict`: "agree", "same direction, not
    certain", "same direction, different size", "not clear" (they point
    different ways, with ranges that overlap), "disagree" or "not
    comparable". Tell the user that verdict and the models' figures, not
    only the one model's: when they disagree, no single answer is settled.
    """
    return _tag(_with_every_model(get_results(model, geo).run_scenario(budget), budget, geo), model, geo)


def _grade_limits(max_change_pct) -> dict | None:
    """Each channel's default change limit from its grade (decision
    2026-12-21), with the buying limits in the models folder. The grades
    are the ones grade_models last wrote by default for these models, else
    the models folder's own grades.json. Read only when no max_change_pct
    is given, which sets one limit."""
    if max_change_pct is not None:
        return None
    from .grade_limits import for_models_folder, loaded_models
    from .models import model_folders
    ms = get_models()
    return for_models_folder(_workspace(), loaded_models(ms.models, model_folders()))


@tool()
def optimize_budget(
    total_budget: float | None = None,
    min_spend: dict[str, float] | None = None,
    max_spend: dict[str, float] | None = None,
    max_change_pct: float | str | None = None,
    objective: str = "mean",
    min_prob_gain: float | None = None,
    model: str | None = None,
    geo: str | None = None,
) -> dict:
    """Find the spend per channel that maximises predicted incremental outcome.

    `total_budget` defaults to current total spend. `min_spend` / `max_spend`
    map channel name to a bound. `max_change_pct` limits every channel to
    +/- that much of its share of the requested budget at today's mix
    (`total_budget` times its share of today's spend, as in Google
    Meridian): 30 or 0.3 both mean +/-30% (below 1 a share, a whole number
    of 2 or more a percentage; 1 and decimals above 1, such as 1.5, are
    refused as ambiguous: ask the user which they meant). Left out, each
    channel's limit is its evidence grade's buying limit (A 30%, B 15%,
    C 5%, D 0% by default, or buying_limits.json in the models folder),
    from grades.json in the models folder; a channel with no grade keeps
    +/-30% (Meridian's default), and `limit_note` says so.
    `optimizer.max_change.by_channel` gives each channel's grade and
    limit. A given `max_change_pct` sets one limit for every channel;
    "none" removes it. Any total
    budget stays reachable; the limit sets how far the mix shifts. Always
    tell the user `optimizer.limit_note`: it states the limit and names the
    channels held at it, where the model would go further. When the grades
    weren't checked against a second engine it says so too, for example
    "One model: agreement not checked"
    (`optimizer.max_change.agreement_unchecked`). When an
    explicit limit with `min_spend`, `max_spend` or the curves' ends can't
    reach `total_budget`, `optimizer.budget_reachable` is false, the plan is
    the closest one inside them, and `warning` says so: say that first.
    Spend is never pushed past the end of a channel's response curve.

    `objective`: "mean" (default) maximises the expected outcome; "p10"
    maximises the 10th percentile of total outcome across the model's draws,
    a cautious plan that gives up some expected gain to protect the downside.
    `min_prob_gain` (e.g. 0.8) keeps only plans that beat the current one in
    at least that share of draws (for Robyn: of models), then applies the
    objective among them. If no plan found reaches it, the answer is the plan
    with the best average gain, whatever the objective, and `warning` says so
    with the highest share any plan found reaches: say that first. When
    `total_budget` isn't today's, the floor is judged after the change in
    spend (`scores.share_with_net_gain`), part of the extra money is left
    unspent if spending it all would miss the floor, and `net_warning` says
    when the plan is under the floor or close to it. Both need exported
    draws.

    Returns the plan in the same shape as run_budget_scenario, plus an
    `optimizer` block naming the objective used, its value, the plan's mean
    gain, p10 and P(gain), and the bounds. `geo`: optimise that geo's
    budget alone, for a geo-level model. The plan never spends more than
    `total_budget`; what it leaves out is in `optimizer.unallocated`.

    The plan is the best one for the model asked. With several models
    loaded, `every_model` says what each of them predicts for that same
    plan and whether they agree: tell the user, as for run_budget_scenario.
    """
    result = get_results(model, geo).optimize_budget(
        total_budget=total_budget,
        min_spend=min_spend,
        max_spend=max_spend,
        max_change_pct=max_change_pct,
        objective=objective,
        min_prob_gain=min_prob_gain,
        channel_limits=_grade_limits(max_change_pct),
    )
    plan = {r["channel"]: r["scenario_spend"] for r in result["channels"]}
    return _tag(_with_every_model(result, plan, geo), model, geo)


@tool()
def compare_models(models: list[str] | None = None,
                   max_change_pct: float | str | None = None,
                   objective: str = "mean",
                   min_prob_gain: float | None = None,
                   curves_only: bool = False) -> dict:
    """Compare two or more models channel by channel.

    For each channel: ROI, mROI and share of outcome with intervals from every
    model, and a verdict: "agree" (ROI intervals overlap by at least half of
    the narrower one), "disagree" (two intervals don't overlap, or two
    medians have opposite signs), or "inconclusive" (they overlap by less
    than half, or a model's ROI interval is wider than the ROI). Also whether the models rank channels the same way, whether their
    optimised budgets move each channel the same direction, holdout fit when
    the models held out the same window, warnings (different periods,
    currencies, spend) and a plain-English summary that names the channels to
    test with an experiment. ROI is switch-off ROI for every model (`roi_definition`):
    the outcome lost if the channel were off for the whole period, per unit of
    spend, synergy included; the optimiser runs on each model as loaded,
    synergy included. `synergy` lists each model's synergies and whether they
    were estimated or supplied. `curves_only` adds a labelled secondary view on
    channel curves alone, without synergy (hb's own-effect ROI).
    With three or more models, each channel also gets pairwise verdicts and,
    when one model disagrees with all the others, names it as the outlier.
    A Robyn model's intervals are the range across its Pareto-optimal models
    (model-selection spread, not a posterior); a warning says so.
    Refuses models whose recorded data fingerprints differ: models fitted on
    different data can't be compared. Geo-level models are compared
    nationally.
    When evidence is loaded, adds sections that never enter the verdicts:
    `benchmark` (each model's holdout MAPE against a no-media forecast, "what
    media adds") and `mta` (the MTA cross-check, as get_mta_crosscheck).
    `models` defaults to all loaded MMMs; `max_change_pct`, `objective` and
    `min_prob_gain` are passed to each model's optimiser (left out, each
    channel's limit comes from its grade, as in optimize_budget; "none" for
    no limit).
    """
    ms = get_models()
    names = models or ms.names
    return _with_default_sample_note(_compare({n: ms.get(n) for n in names}, max_change_pct=max_change_pct,
                                              objective=objective, min_prob_gain=min_prob_gain,
                                              evidence=ms.evidence, curves_only=curves_only,
                                              channel_limits=_grade_limits(max_change_pct)),
                                     DEFAULT_SAMPLE_NOTE)


@tool()
def get_mta_crosscheck(method: str | None = None, evidence: str | None = None,
                       models: list[str] | None = None) -> dict:
    """Multi-touch attribution (MTA) as a cross-check on the MMMs' ROI.

    Per channel: MTA ROAS by attribution method (last-click, linear, Markov
    removal effect, Shapley), each MMM's ROI, and the ratio MTA ROAS / MMM
    ROI ("MTA credits more" above 1.5, "MTA credits less" below 0.67). States
    the caveats: MTA is correlational, over-credits lower-funnel channels and
    can't see offline media, so channels without tracked touchpoints (e.g.
    TV) are "not measurable by MTA", never zero. Evidence only: never part of
    the models' agreement verdicts. `method` picks one attribution method;
    `evidence` picks the MTA folder when several are loaded; `models`
    defaults to all MMMs.
    """
    ms = get_models()
    if not ms.mta:
        raise UserValueError(
            what="No MTA evidence is loaded, so there is nothing to cross-check the MMMs against.",
            why="the cross-check reads an MTA folder listed beside the models, and none of the loaded folders is one.",
            next_step=("Import it with rapid-mmm-import-mta and list its folder in models.json, "
                       "then ask again."))
    name = evidence or next(iter(ms.mta))
    if name not in ms.mta:
        raise UserValueError(
            what=f"{name!r} isn't MTA evidence; loaded: {', '.join(ms.mta)}.",
            why="evidence names an MTA folder by its name in models.json.",
            next_step="ask again with one of those names, or leave evidence out to use the first.")
    from .evidence import mta_crosscheck
    return mta_crosscheck(ms.mta[name], {n: ms.get(n) for n in (models or ms.names)},
                          method=method, name=name)


def _workspace():
    from .models import workspace_dir
    return workspace_dir()


@tool()
def list_experiments(channel: str | None = None) -> dict:
    """The experiment registry: every geo test registered, once each.

    Per test: id and revision, design (go_dark, scale_up, creative_swap or
    factorial), channel(s), dates, geos per group, the lift (or, for a
    factorial test, the interaction) with its standard error and interval,
    whether the two analysis methods agreed, and the reliability check's
    false positive rate and assurance. Every engine's calibration pulls
    matching tests from this registry. `channel` keeps only tests on it.
    """
    from . import registry
    folder = registry.registry_dir(workspace=_workspace())
    tests = registry.list_experiments(folder, channel=channel)
    return {"registry": str(folder), "experiments": tests,
            "note": ("No experiments registered yet." if not tests else
                     "Lifts are totals over the treated geos and weeks; negative for a "
                     "go-dark test (outcome lost when spend was removed).")}


@tool()
def get_experiment(experiment_id: str) -> dict:
    """One registered geo test in full: the whole record behind a row of
    `list_experiments`. Use `list_experiments` first to find the id or to
    look across tests. This tool only reads the record: `design_experiment`
    plans a new test, and `analyze_experiment` measures a finished one.

    Main fields: `design_type`, `channel`, `start_date`, `end_date` and
    `weeks`; `geos`, by name in each group; `spend`, the weekly spend before
    (`x`) and its change (`delta_x`) per treated geo; `source` (planned, real
    or simulated). Once there is a result: `lift` (for a factorial test,
    `interaction`), the total change in outcome over the treated geos and
    measured weeks, with `se` and `ci`, negative when spend was cut; and
    `analysis`, each method's result, when it was analysed here. A test
    planned here also has `design` and `reliability` (its false positive
    rate and assurance). `history` holds every earlier revision. A planned
    test has no `lift` yet: that means not measured, not zero.

    `experiment_id`: the test's id; an unknown one is an error that lists
    the registered ids.
    """
    from . import registry
    return registry.get(registry.registry_dir(workspace=_workspace()), experiment_id)


def _panel():
    from .geo_data import load_workspace_panel
    return load_workspace_panel(_workspace())


SAMPLE_GEO_NOTE = ("Sample data: these are the bundled sample models, and the weekly geo data "
                   "comes from a different made-up business (sample business C), so this design is "
                   "an illustration, not a recommendation.")


DEFAULT_SAMPLE_NOTE = (
    "Sample data: these are the bundled sample models for business F, a made-up Canadian business "
    "with 4 channels (TV, online video, search and social), 12 regions and 156 weeks. PyMC-Marketing, "
    "Rapid MMM's own engine (hb) and Google Meridian were each fitted on the same weekly data (checked "
    "by fingerprint). PyMC-Marketing and hb are healthy; Meridian is usable with caution, because 12 of "
    "its 4,000 draws diverged. TV, online video and social are graded B: no experiment backs them yet. "
    "Search is graded C because the models disagree: Meridian's return is 5.30, above hb's 3.49 and "
    "PyMC-Marketing's 3.20. The next step is a geo test, but not a short one: on this data even 16 weeks "
    "would probably not settle it (38% assurance; the target is 80%). This data is simulated, so the "
    "true returns are known: search is 3.4 and TV 2.6, and Meridian's ranges sit above both (TV 2.81). "
    "Online video is understated by 11–15% in PyMC-Marketing and hb, most likely in how each fits the "
    "shape of its response curve (the carryover and ROI assumptions were ruled out), and by 6% in "
    "Meridian, so the models' agreement doesn't show it; only a test could. To use your "
    "own models, set MMM_DATA_DIR to their folder.")


# On every other answer, where the full note would bury the numbers.
SHORT_SAMPLE_NOTE = (
    "Sample data: this is about business F, the made-up business bundled with rapid-mmm, not about "
    "yours, so don't act on these numbers. get_model_health says how far to trust its models. To use "
    "your own models, set MMM_DATA_DIR to their folder.")


def _default_sample_note() -> str | None:
    """The note for the bundled default sample (business F), else None:
    only when no MMM_MODELS is set and the models come from the default folder."""
    from .models import DEFAULT_DATA_DIR
    if os.environ.get("MMM_MODELS"):
        return None
    return DEFAULT_SAMPLE_NOTE if Path(_workspace()).resolve() == Path(DEFAULT_DATA_DIR).resolve() else None


def _with_default_sample_note(out: dict, note: str) -> dict:
    """`out` with the sample's note first, when the bundled sample answers."""
    if not _default_sample_note():
        return out
    return {"sample_note": note, **{k: v for k, v in out.items() if k != "sample_note"}}


def _with_sample_note(out: dict) -> dict:
    """Launch gate 10 (no silent wrong answers): a design that pairs sample
    A's models with business C's geo data says so first, in one plain line.
    Only for sample A with its own workspace.json. On business F, whose geo
    data matches its models, it is the note every answer from the default
    sample carries; a user's own data gets neither."""
    from .geo_data import geo_data_spec
    from .models import SAMPLE_A_DIR
    ws = Path(_workspace()).resolve()
    found = geo_data_spec(ws)
    if found and Path(found[1]).resolve() == ws and ws == Path(SAMPLE_A_DIR).resolve():
        return {"sample_data_note": SAMPLE_GEO_NOTE, **out}
    return _with_default_sample_note(out, SHORT_SAMPLE_NOTE)


def _check_fold_strategy(fold_strategy: str) -> None:
    """Refuse an unknown fold_strategy, naming every valid value. Checked up
    front: inside the design an unknown value would only make the
    reliability check quietly "not assessed"."""
    from .placebo import STRATEGIES

    if fold_strategy not in STRATEGIES:
        raise UserValueError(
            what=f"unknown fold_strategy {fold_strategy!r}.",
            why="the placebo check knows only "
                f"{', '.join(repr(s) for s in STRATEGIES)}.",
            next_step="use \"all\" (the default), or \"random\" to reproduce v0.9's designs.")


@tool()
def design_experiment(design: str = "go_dark", channel: str | None = None,
                      channels: list[str] | None = None, creatives: dict[str, str] | None = None,
                      weeks: int = 8, spend_change_pct: float | None = None,
                      geos: list[str] | None = None, rope: float | None = None,
                      seed: int = 0, register_as: str | None = None,
                      planned_on_air: list[bool] | None = None,
                      planned_weekly_spend: dict[str, float] | None = None,
                      cooldown_weeks: int = 0, diagnosis_config: str | None = None,
                      fold_strategy: str = "all") -> dict:
    """Propose a geo test and say how likely it is to give a clear answer.

    `diagnosis_config` (a fit config, as for diagnose_data): its anomaly
    events are checked against the design, with a warning for each that
    falls in the matching pre-period or a placebo window of the test's geos.
    `anomaly_check` in the result says whether that check ran; when it
    wasn't asked for, or couldn't run (empty values in the outcome or a
    driver), a warning and the summary say so: no anomaly warnings then
    doesn't mean none found.

    Models that fail their health check, whose health is unknown, or that
    have no draws are left out of the expected effect (`models_left_out`,
    with the reason) while others remain. Past weeks in which a registered
    test ran in these geos are left out of the placebo check. Models that
    count different outcomes, such as revenue and orders, or that are in
    different currencies are refused, since their average is neither. So is
    regional data in another currency than theirs. A warning says when
    nothing shows that the outcomes are the same. When the regional data
    counts something other than the models do, `reliability` is null and a
    warning says why. Tell the user either one.

    design: go_dark (switch `channel` off in treated geos), scale_up (raise
    it by `spend_change_pct`, default +50%; 50 or 0.5 both mean +50%: below
    1 a share, a whole number of 2 or more a percentage; 1 and decimals
    above 1 are refused as ambiguous; on the bundled sample the result
    starts with `sample_data_note`, which the user must be told; the result's `spend_change` states the
    change used; tell the user it), creative_swap (move `channel`'s
    spend from creatives.control to creatives.treatment), or factorial (a
    2x2 test of `channels` [A, B], each on or off, which measures their
    interaction; needs at least 8 geos, 16+ recommended).

    Geos are matched on pre-period weekly outcome (correlation, level and
    trend), then randomised within matched pairs (re-randomised with a
    fixed seed until balanced). Returns the groups, pre-period balance
    (warnings if poor), each model's expected effect from its draws, and a
    placebo-in-time reliability check on past weeks: false positive rate,
    assurance (chance of a clear answer if the models are right) and
    indeterminacy under a ROPE rule, plus what would help when the answer
    is unlikely to be clear (longer, bigger change, more geos). Needs
    workspace.json with weekly geo data. `register_as` saves it to the
    registry as a planned test.

    go_dark and scale_up also take `planned_on_air` (one flag per test week),
    `planned_weekly_spend` ({geo: spend per on-air week}, every geo) and
    `cooldown_weeks` (weeks after the test still measured, so carryover
    counts). Models whose export records the adstock have the spend change
    run through it; others are then left out, with the reason in warnings.

    The placebo check uses every past window by default (`fold_strategy`
    "all", each weighted to the non-overlapping count, reported as
    `effective_windows` beside the false positive rate; by a rule of thumb,
    under 20 the rate is too rough to tell 5% from 10%, and the summary
    says so). "random" uses 6 random windows, to reproduce v0.9's designs.
    "sequential" uses the last non-overlapping windows.
    """
    _check_fold_strategy(fold_strategy)
    reading = _spend_change(spend_change_pct)
    spend_change_pct = reading["share"] if reading else None
    from . import design as _design
    from . import registry
    checked = _anomaly_report(diagnosis_config)
    out = _design.design_experiment(get_models().models, _panel(), design=design,
                                    channel=channel, channels=channels, creatives=creatives,
                                    weeks=weeks, spend_change_pct=spend_change_pct, geos=geos,
                                    rope=rope, seed=seed, planned_on_air=planned_on_air,
                                    planned_weekly_spend=planned_weekly_spend,
                                    cooldown_weeks=cooldown_weeks,
                                    anomalies=checked["events"],
                                    other_tests=_other_tests(registry, register_as),
                                    fold_strategy=fold_strategy)
    _note_anomaly_check(out, checked)
    if register_as:
        from . import analysis
        from .geo_data import geo_data_spec
        geo_spec = (geo_data_spec(_workspace()) or ({}, None))[0]
        rec = registry.register(registry.registry_dir(workspace=_workspace()),
                                analysis.plan_record(out, exp_id=register_as,
                                                     outcome=analysis.measured_outcome(geo_spec),
                                                     currency=geo_spec.get("currency")))
        folder = registry.registry_dir(workspace=_workspace())
        out["registered"] = {"id": rec["id"], "revision": rec["revision"],
                             "start_date": rec["start_date"], "end_date": rec["end_date"],
                             "registry": str(folder),
                             "note": f"Saved in the experiment registry at {folder}."}
    used = out.get("spend_change_pct")
    out["spend_change"] = reading or {
        "given": None, "share": used,
        "read_as": ("not given: the go_dark default, read as -100%: the channel goes dark in the "
                    "treated geos." if used == -1 else
                    f"not given: the {design} default, {used * 100:+g}% in the treated geos."
                    if isinstance(used, (int, float)) else "not given: this design moves no spend level.")}
    return _with_sample_note(out)


def _spend_change(value) -> dict | None:
    """design_experiment's spend_change_pct, read one way or refused (as
    max_change_pct): between -1 and 1 a share (0.5 is +50%), a whole number
    of 2 or more, either sign, a percentage (50 is +50%). -1 is the
    go-dark, -100%; +1 and decimals beyond 1 (1.5: 1.5% or 150%?) are
    refused. A cut can't go past -100%."""
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value != value:
        raise UserValueError(
            what=f"spend_change_pct must be a number, got {value!r}.",
            why="it is the change to the channel's spend in the treated geos.",
            next_step="give 50 (or 0.5) for +50%, -100 (or -1) to switch it off, or leave it out.")
    if value == 1 or (abs(value) > 1 and value != int(value)):
        raise UserValueError(
            what=f"spend_change_pct {value:g} could mean {value:+g}% or {value * 100:+g}%.",
            why=("a value between -1 and 1 is read as a share (0.5 is +50%) and a whole number of 2 "
                 "or more (either sign) as a percentage (50 is +50%); 1, and decimals beyond 1, "
                 "could be either."),
            next_step=(f"give {value / 100:g} for {value:+g}%, or {value * 100:g} for "
                       f"{value * 100:+g}%."))
    share = float(value) if abs(value) <= 1 else float(value) / 100
    if share < -1:
        raise UserValueError(
            what=f"spend_change_pct {value:g} would cut spend by more than 100%.",
            why="spend can't go below zero; -100 (or -1) switches the channel off.",
            next_step="give a cut between 0 and -100 (or -1), or use design go_dark.")
    if share == -1:
        read_as = f"{value:g} read as -100%: the channel goes dark in the treated geos."
    else:
        how = "a share" if abs(value) <= 1 else "a percentage"
        read_as = f"{value:g} read as {how}: spend changes by {share * 100:+g}% in the treated geos."
    return {"given": value, "share": share, "read_as": read_as}


@tool()
def recommend_next_measurement(weeks: int = 8, objective: str = "disagreement",
                               channels: list[str] | None = None,
                               fixed_cost: float = 0.0, fold_strategy: str = "all") -> dict:
    """Which geo test to run next: candidate tests for the loaded models,
    ranked by how much each should cut the models' disagreement or
    uncertainty about ROI per unit of cost. Use it when the channel to test
    is still open. Once it is chosen, `design_experiment` gives the full
    design (which geos, balance, warnings) and can register it;
    `compare_models` shows where the models disagree now, and
    `list_experiments` the tests already registered. Nothing is registered
    here. Models of different outcomes or currencies are refused, as in
    `design_experiment`, and so is regional data of another outcome or currency.

    Main fields: `summary`, the recommendation in words; `candidates`, best
    first, each with its `rank`, `test`, `channel`, `weeks`, `assurance` (how
    often it would detect the expected effect), `false_positive_rate` and the
    `effective_windows` that rate rests on, `cost` (net outcome given up plus
    `fixed_cost`), `disagreement_roi` and `uncertainty_roi` before and after,
    and `reduction_per_1000_cost`, which sets the rank; `bias_checks`,
    channels where the models may share a bias the ranking can't see;
    `models_left_out`, with reasons; `notes`, including channels with no
    candidate.

    When the outcome isn't recorded as revenue, such as orders, the tests
    have no cost figure and aren't ranked: `rank`, `cost` and
    `reduction_per_1000_cost` are null, and each candidate gives its
    `spend_change` and `expected_outcome_change`. `summary` says why: tell
    the user, and don't pick a best test yourself.

    `objective`: "disagreement" (the default; needs two models) or
    "uncertainty". `weeks`: each test's length. `channels`: only these.
    `fold_strategy`: "random" (6 random placebo windows per candidate instead
    of every window) reproduces v0.9's designs. On a bundled sample the
    answer starts with `sample_note` or `sample_data_note`: tell the user, so
    a sample ranking isn't taken as advice.
    """
    _check_fold_strategy(fold_strategy)
    from . import registry
    from .recommend import recommend_next_measurement as _rec
    out = _rec(get_models().models, _panel(), weeks=weeks, objective=objective, channels=channels,
               fixed_cost=fixed_cost, fold_strategy=fold_strategy, other_tests=_other_tests(registry))
    out["notes"].append("Anomaly check not run for these candidates: design the one you choose with "
                        "design_experiment and a diagnosis_config to check its weeks.")
    return _with_sample_note(out)


@tool()
def analyze_experiment(experiment_id: str, start_date: str | None = None,
                       end_date: str | None = None, methods: list[str] | None = None,
                       register: bool = True, source: str = "real",
                       aa: str | None = None) -> dict:
    """Analyse a registered test once its weeks are in the geo data (by
    default its measured weeks, cool-down included), with
    PyFixest (difference in differences, cluster-robust by geo) and CausalPy
    (Bayesian synthetic control), and say whether they agree. With
    `register`, the result becomes a new revision of the test, which every
    engine's calibration then uses (unless the methods disagree).
    Calibration needs both methods: a result from one method alone is
    returned as a readout, never registered, with a `calibration` note
    saying why (using it anyway is a manual decision). Needs the
    optional extras rapid-mmm[pyfixest] and rapid-mmm[causalpy] (or
    RAPID_MMM_PYFIXEST_PYTHON / RAPID_MMM_CAUSALPY_PYTHON); CausalPy takes
    minutes. PyFixest needs at least two geos in every group (its CRV3
    errors leave one geo out at a time), so a test with one treated geo is
    read by the placebo readout (placebo_did: the same difference in
    differences, its interval from placebo assignments over the untreated
    geos and past windows clear of other registered tests) and CausalPy,
    and `unavailable` says why PyFixest didn't run. If one method fails,
    the other still runs; if neither can, the error gives both reasons.

    `aa` reads the A/A period before a planned test instead (see
    design_experiment's `aa_period`): "read" compares the groups over the
    A/A weeks (`start_date`/`end_date`, default the design's), both
    unchanged, and "skipped" records that it wasn't run. Either way the
    result is saved on the test's record as `aa_check` (passed, failed or
    skipped, with its numbers) and never used for calibration or grades.
    Tell the user the `aa_check` note: a failed A/A means the set-up or
    data feed needs fixing before spend changes.
    """
    from . import analysis, registry
    from .geo_data import geo_data_spec
    folder = registry.registry_dir(workspace=_workspace())
    rec = registry.get(folder, experiment_id)
    if aa is not None:
        if aa not in ("read", "skipped"):
            raise UserValueError(what=f"aa must be \"read\" or \"skipped\", not {aa!r}.",
                                 why="it says whether to read the A/A weeks or record that none ran.",
                                 next_step="pass aa=\"read\" once the A/A weeks are in the geo data, "
                                           "or aa=\"skipped\".")
        if not register:
            raise UserValueError(
                what="aa with register=False: an A/A check is always saved on the test's record.",
                why="its result belongs to the planned test, and a read nobody keeps can't be "
                    "checked later.",
                next_step="leave register at its default.")
        if rec.get("lift") or rec.get("interaction"):
            raise UserValueError(
                what=f"{experiment_id} already has a result, so its A/A period is over.",
                why="the A/A runs before the test; a new revision now would move the revision "
                    "the fits calibrated on name.",
                next_step="read the A/A before the test is analysed.")
        skipped = {"status": "skipped", "note": (
            f"No A/A period ran. The record's test dates ({rec.get('start_date')} to "
            f"{rec.get('end_date')}) were planned to follow the A/A weeks: if the test starts "
            "earlier, read it with its own start_date and end_date.")}
        check = (skipped if aa == "skipped" else
                 analysis.read_aa(_panel(), rec, start_date, end_date, registry.load_all(folder)))
        keep = {k: v for k, v in rec.items() if k not in ("revision", "registered_at", "history")}
        saved = registry.register(folder, {**keep, "aa_check": check})
        return {"experiment_id": experiment_id, "aa_check": check,
                "registered": {"id": saved["id"], "revision": saved["revision"]}}
    found = geo_data_spec(_workspace())
    if not found:
        raise UserValueError(
            what=("analyze_experiment needs workspace.json with geo_data, and there is no "
                  "workspace.json next to models.json (or no file where MMM_GEO_DATA points)."),
            why="reading a test compares each geo's weekly outcome before and during it, which the model exports don't hold.",
            next_step=("add a workspace.json next to models.json with {\"geo_data\": {\"csv\": ..., "
                       "\"date_column\": ..., \"geo_column\": ..., \"outcome_column\": ..., "
                       "\"spend_columns\": {...}}}, or set MMM_GEO_DATA to such a file."))
    spec, base = found
    # By default the record's measured weeks, cool-down included (v0.11).
    m_start, m_end = analysis.measured_dates(rec)
    start, end = start_date or m_start, end_date or m_end
    res = analysis.analyze(spec, base, rec, start, end, methods or analysis.METHODS,
                           exclude_dates=analysis.other_tests_weeks(registry.load_all(folder),
                                                                     experiment_id))
    out = {"experiment_id": experiment_id, **res}
    note = analysis.not_registered_note(rec, res)
    if register and note:
        out["registered"], out["calibration"] = None, note
    elif register:
        # The revision keeps the record's own end date (the test weeks'
        # end) unless dates were passed: engines read spend up to it.
        new = analysis.build_record(rec, res, exp_id=experiment_id, start_date=start,
                                    end_date=end_date or rec["end_date"],
                                    outcome=analysis.measured_outcome(spec),
                                    currency=rec.get("currency") or spec.get("currency"), source=source,
                                    notes=rec.get("notes", ""))
        saved = registry.register(folder, new)
        out["registered"] = {"id": saved["id"], "revision": saved["revision"]}
    if Path(base).resolve() == Path(DEFAULT_DATA_DIR).resolve():      # read on the sample's weekly data
        return {"sample_note": SHORT_SAMPLE_NOTE, **out}
    return out


@tool()
def get_run_history(channel: str | None = None, model: str | None = None) -> dict:
    """How the estimates moved across fits and exports over time.

    Every fit or export records a run: engine and version, config hash, data
    fingerprint, health verdict and each channel's ROI and mROI with
    intervals. Consecutive runs of the same model are compared, and a move
    is flagged when a point estimate falls outside the other run's interval.
    Changes of data or config between runs are marked, since they are a
    reason for estimates to move. `channel` and `model` (the model_name in
    the export) narrow it down.
    """
    import os
    from pathlib import Path

    from .history import run_history
    runs = Path(os.environ.get("MMM_RUNS") or (_workspace() / "runs"))
    return run_history(runs, channel=channel, model=model)


def _other_tests(registry, skip: str | None = None) -> list[dict]:
    """The registry's tests, for a design to keep its placebo weeks clear
    of, without the one being designed."""
    return [r for r in registry.load_all(registry.registry_dir(workspace=_workspace()))
            if r.get("id") != skip]


NO_ANOMALY_CHECK = ("Anomaly check not run: no diagnosis_config was given. Unusual weeks in the data "
                    "would move the groups' matching and the placebo error; give the fit config as "
                    "diagnosis_config to check for them.")


def _anomaly_report(config: str | None) -> dict:
    """The anomaly check on a diagnosis config's data. Without a config it
    wasn't run, and the design says so (v0.12; before, it said nothing)."""
    if not config:
        return {"ran": False, "events": [], "reason": "no diagnosis_config was given",
                "note": NO_ANOMALY_CHECK}
    from .diagnose import anomaly_report
    return anomaly_report(config)


def _note_anomaly_check(out: dict, report: dict) -> None:
    """Say in the design whether the anomaly check behind it ran. Without
    this a check that couldn't run, or wasn't asked for, looked the same as
    one that found nothing: no warnings (v0.12)."""
    out["anomaly_check"] = {"ran": report["ran"], "events": len(report["events"]),
                            "reason": report["reason"]}
    if report["ran"]:
        return
    del out["anomaly_check"]["events"]
    note = report.get("note") or (
        f"Anomaly check not run: {report['reason']}. No anomaly warning is shown for this "
        "design because the check couldn't run, not because none was found; fix the values "
        "(diagnose_data on the same config lists them) and design again.")
    out["warnings"].append(note)
    out["summary"] = f"{out['summary']} {note}"


@tool()
def diagnose_data(config: str, experiments: str | None = None, currency: str | None = None,
                  strict: bool = False, readiness: str | None = None) -> dict:
    """Is this data ready for a marketing mix model? Run before any fit.

    `config` is a fit config (hb, PyMC-Marketing or Meridian format; an
    optional "diagnosis" block names drivers such as OSA, declared mediators
    and monthly columns). Seven groups of checks: structure (weekly cadence,
    history length, currency, gaps, duplicates, long dark runs), figures that
    look wrong (a week far from its own history, spend that stops or starts,
    money and spend in different units), anomalies
    after the known drivers, identifiability per channel, collinearity in
    plain words, confounding risks (demand-following channels, controls that
    sit between media and sales) and registered experiments' readouts. Each
    check gives a status (pass, warn, block, not applicable), a plain
    finding and the knowledge-base entries that explain it. Returns the
    verdict (ready, ready with caution, not ready), a short summary a
    marketer can read, and the checks. `strict` adds whether a fit would
    run: every fit command makes this check first and stops on "not ready".
    `readiness` is the readiness questionnaire's file (default:
    readiness.json next to the config): brand metrics become declared
    mediators, known drivers declared drivers, dated business events and
    data quirks expected anomalies, listed experiments readout checks.
    """
    require_extra("diagnose", "diagnose_data")   # numpy and pandas
    from .diagnose import diagnose
    res = diagnose(config, experiments=experiments, currency=currency, readiness=readiness)
    if strict:
        res["strict"] = {"fit_allowed": res["verdict"] != "not ready"}
    return res


@tool()
def readiness_questionnaire(config: str, answers: dict | None = None, group: str | None = None) -> dict:
    """Ask the readiness questionnaire, record the answers, and rerun diagnose_data.

    What the business knows and the data can't say: the KPI and currency,
    the decision the model supports, brand metrics the marketing aims to
    move (declared mediators), known non-media drivers, dated business
    events (expected anomalies), how media is bought and whether flights
    line up with promotions or seasons, experiments already run (an
    experiments.csv), known seasonality, competitor data, and data quirks.

    Without `answers`, returns the next group's questions (the business;
    what moves sales; media and tests; context and data quirks), or
    `group`'s. With `answers` ({question id: answer}, one group or all at
    once), checks them against the data. If any can't be used, nothing is
    written and the problems are returned. Otherwise they are merged into
    readiness.json next to `config`, and diagnose_data runs with it; the
    tool returns the verdict, the summary and the next group's questions.
    Answers are saved only when `config` is inside the models folder or
    rapid-mmm's user data folder; asking, without answers, works anywhere.
    """
    require_extra("diagnose", "readiness_questionnaire")   # numpy and pandas
    from .diagnose.questionnaire import FILE_NAME, session
    if answers is not None:                 # asking writes nothing; any answers, even none, write the file
        _refuse_write_outside(
            Path(config).parent / FILE_NAME, f"the answers ({FILE_NAME}, written next to the config)",
            "keep the fit config inside the models folder (rapid-mmm init writes its configs there), or "
            "connect the app to the folder the config is in: rapid-mmm connect APP --models FOLDER. "
            "Asking the questions, without answers, works for a config anywhere.")
    return session(config, answers, group=group)


def _refuse_write_outside(target: Path, writes: str, next_step: str) -> None:
    """A tool writes only inside the models folder or rapid-mmm's user folder.

    The AI app chooses a tool's arguments, so a place to write is checked,
    not trusted: before this, grade_models wrote grades.json into any
    `out_dir`, and readiness_questionnaire wrote readiness.json next to any
    `config`. The target is resolved first, so `..` and links are judged by
    where they lead. The packaged sample is never written to, so with it
    loaded only the user folder is left. Reading is not confined.
    """
    from .errors import user_data_dir
    from .models import is_packaged_samples
    models, user = Path(_workspace()).resolve(), user_data_dir().resolve()
    packaged = is_packaged_samples(models)
    resolved = Path(target).resolve()
    inside = any(resolved == folder or folder in resolved.parents
                 for folder in ([user] if packaged else [models, user]))
    from .registry import registry_dir
    records = [Path(registry_dir()).resolve(), Path(os.environ.get("MMM_RUNS") or models / "runs").resolve()]
    kept = next((r for r in records if resolved == r or r in resolved.parents), None)
    if kept is not None:                    # every .json in these folders is read as a record
        raise UserValueError(
            what=f"{writes} would go to {resolved}, inside {kept}.",
            why="that folder holds rapid-mmm's own records (the experiment registry or the run history), "
                "and every .json file in it is read as one of them.",
            next_step="choose another folder inside the models folder or rapid-mmm's own folder.")
    if inside:
        return
    raise UserValueError(
        what=f"{writes} would go to {resolved}, where rapid-mmm's tools don't write.",
        why=(f"a tool writes only inside the models folder ({models}) or rapid-mmm's own folder "
             f"({user}), because the app, not you, chooses a tool's arguments"
             + ("; and the models folder here is the sample inside the installed package, which "
                "nothing writes to." if packaged else ".")),
        next_step=next_step)


@tool()
def grade_models(dataset: str | None = None, exports: list[str] | None = None,
                 configs: list[str] | None = None, diagnosis_config: str | None = None,
                 uncalibrated: dict[str, str] | None = None, out_dir: str | None = None) -> dict:
    """How far can each channel's numbers be trusted? Evidence grades A-D.

    Give `dataset`, a folder with a grading.json (its diagnosis config and
    the models to grade), or `exports`: export folders, with `configs` (each
    one's fit config, in the same order) and `diagnosis_config` (the
    dataset's diagnose_data config); `uncalibrated` maps a calibrated
    export to the export it was converted from. Grades every model x
    channel on convergence, identifiability, agreement between engines,
    experiment backing and knowledge-base caps, then each channel's
    headline (the lowest over the models that pass health). Writes
    grades.json and grades_summary.md into `out_dir`, by default a
    `grades_output` folder inside the folder given (the dataset folder, or
    the export folders' common parent): a dataset's own grades.json is
    replaced only if you pass that folder as `out_dir`. Returns the
    summary, the same text as the file, with "where to start": channels by
    spend share, each with the one action that would raise its grade, or
    with "None yet." and why no action would.
    Paths in the files are relative to the folder given; the answer gives
    the files' paths relative to it when they are inside it, else in full.
    Never reads a truth file. With no `dataset` or `exports`, grades the
    loaded models' folder when it has a grading.json (the bundled sample
    does); for the bundled sample the files go to rapid-mmm's user data
    folder, never inside the installed package. The files are written
    only inside the models folder or rapid-mmm's user data folder: an
    `out_dir` (or a default) anywhere else is refused.
    """
    require_extra("diagnose", "grade_models")   # numpy and pandas
    from .errors import user_data_dir
    from .grading import DEFAULT_OUT, MANIFEST
    from .grading import grade_models as _grade
    if not dataset and not exports:
        ws = Path(_workspace())
        if (ws / MANIFEST).is_file():
            dataset = str(ws)
            from .models import is_packaged_samples
            if out_dir is None and is_packaged_samples(ws):
                from .grade_limits import default_grades_dir
                out_dir = str(default_grades_dir(ws))    # where the optimiser looks for them too
    target = None                           # where the grades would go: grading's own rule for the default
    if out_dir:
        target = Path(out_dir)
    elif dataset:
        target = Path(dataset) / DEFAULT_OUT
    elif exports:
        try:
            target = Path(os.path.commonpath([str(Path(e).resolve().parent) for e in exports])) / DEFAULT_OUT
        except ValueError:                  # no common parent: export folders on different drives
            raise UserValueError(
                what="the export folders are on different drives, so they have no folder in common.",
                why="without out_dir the grades go to a grades_output folder in the exports' common parent.",
                next_step=f"give out_dir, for example {user_data_dir() / 'grades'}.") from None
    if target is not None:
        _refuse_write_outside(
            target, "the grades (grades.json and grades_summary.md)",
            f"give out_dir a folder inside one of those two, for example {user_data_dir() / 'grades'}. "
            "The models can be read from anywhere; only the folder the grades are written to is limited.")
    graded = _grade(dataset=dataset, exports=exports, configs=configs, diagnosis_config=diagnosis_config,
                    uncalibrated=uncalibrated, out_dir=out_dir)
    if dataset and Path(dataset).resolve() == Path(DEFAULT_DATA_DIR).resolve():
        return {"sample_note": SHORT_SAMPLE_NOTE, **graded}
    return graded


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
