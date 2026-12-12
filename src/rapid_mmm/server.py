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

from functools import lru_cache

from mcp.server.mcpserver import MCPServer

from . import __version__
from .compare import compare_models as _compare
from .models import DEFAULT_DATA_DIR, ModelSet  # noqa: F401  (re-exported)
from .results import MMMResults

# The name and version a client sees in the MCP handshake (directories such
# as Glama show them). The old command name, meridian-mcp, still starts it.
mcp = MCPServer("rapid-mmm", version=__version__)


@lru_cache(maxsize=1)
def get_models() -> ModelSet:
    return ModelSet.from_env()


def get_results(model: str | None = None, geo: str | None = None) -> MMMResults:
    return get_models().get(model).for_geo(geo)


def _tag(result: dict, model: str | None, geo: str | None = None) -> dict:
    """Name the model in answers when more than one is loaded, and the geo
    when the answer is for one."""
    models = get_models()
    if geo:
        result = {"geo": geo, **result}
    if len(models.names) > 1:
        return {"model": model or models.default, **result}
    return result


@mcp.tool()
def list_models() -> list[dict]:
    """The models loaded (name, kind, engine, period, channels, health
    verdict). kind is "mmm" for a marketing mix model; "benchmark" (a
    no-media forecast) and "mta" (multi-touch attribution) are evidence:
    listed, but not usable with channel, scenario or optimiser tools and
    never part of compare_models' verdicts. The first MMM is the default for
    every tool that takes `model`."""
    return get_models().describe()


@mcp.tool()
def list_channels(model: str | None = None) -> list[str]:
    """List the media channels in the MMM."""
    return get_results(model).list_channels()


@mcp.tool()
def get_model_summary(model: str | None = None, geo: str | None = None) -> dict:
    """Totals and per-channel spend, incremental outcome, ROI and mROI,
    with credible intervals when posterior draws are available. For a Robyn
    model the intervals are the range across its Pareto-optimal models
    (model-selection spread, not a posterior), and the result says so.
    Synergies list each pair's lift, whether the model estimated it or it
    was supplied ("source"), and for an estimated one its interval and
    P(synergy > 0). A geo-level model lists its `geos`; pass `geo` for one."""
    return _tag(get_results(model, geo).summary(), model, geo)


@mcp.tool()
def get_channel_roi(channel: str, model: str | None = None, geo: str | None = None) -> dict:
    """Spend, incremental outcome, ROI and marginal ROI for one channel, with
    credible intervals and P(ROI > 1) when posterior draws are available.
    For a Robyn model these become the range across its Pareto-optimal models
    and "k of N models" with ROI above 1 (model-selection spread, not a
    posterior). Says whether the channel's ROI was calibrated with a lift
    test, lists any warnings the model's checks raised about the channel,
    flags a response curve that isn't concave (curve_shape) and lists the
    channel's synergies with their intervals. `geo`: that geo's ROI, for a
    geo-level model."""
    return _tag(get_results(model, geo).channel_roi(channel), model, geo)


@mcp.tool()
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
    return _tag(get_models().model_health(model), model)


@mcp.tool()
def get_channel_contribution(channel: str | None = None, model: str | None = None,
                             geo: str | None = None) -> dict:
    """Share of total outcome driven by each channel, and by baseline.

    Pass `channel` for one channel; leave it out for all channels. `geo`:
    shares within that geo, for a geo-level model.
    """
    return _tag(get_results(model, geo).channel_contribution(channel), model, geo)


@mcp.tool()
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


@mcp.tool()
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
    """
    return _tag(get_results(model, geo).run_scenario(budget), model, geo)


@mcp.tool()
def optimize_budget(
    total_budget: float | None = None,
    min_spend: dict[str, float] | None = None,
    max_spend: dict[str, float] | None = None,
    max_change_pct: float | None = None,
    objective: str = "mean",
    min_prob_gain: float | None = None,
    model: str | None = None,
    geo: str | None = None,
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
    gain, p10 and P(gain), and the bounds. `geo`: optimise that geo's
    budget alone, for a geo-level model.
    """
    return _tag(get_results(model, geo).optimize_budget(
        total_budget=total_budget,
        min_spend=min_spend,
        max_spend=max_spend,
        max_change_pct=max_change_pct,
        objective=objective,
        min_prob_gain=min_prob_gain,
    ), model, geo)


@mcp.tool()
def compare_models(models: list[str] | None = None,
                   max_change_pct: float | None = None,
                   objective: str = "mean",
                   min_prob_gain: float | None = None,
                   curves_only: bool = False) -> dict:
    """Compare two or more models channel by channel.

    For each channel: ROI, mROI and share of outcome with intervals from every
    model, and a verdict: "agree" (ROI intervals overlap substantially),
    "disagree", or "inconclusive" (a model's ROI interval is wider than the
    ROI). Also whether the models rank channels the same way, whether their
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
    `min_prob_gain` are passed to each model's optimiser.
    """
    ms = get_models()
    names = models or ms.names
    return _compare({n: ms.get(n) for n in names}, max_change_pct=max_change_pct,
                    objective=objective, min_prob_gain=min_prob_gain,
                    evidence=ms.evidence, curves_only=curves_only)


@mcp.tool()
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
        raise ValueError("No MTA evidence is loaded. Import it with rapid-mmm-import-mta "
                         "and list its folder in models.json.")
    name = evidence or next(iter(ms.mta))
    if name not in ms.mta:
        raise ValueError(f"{name!r} isn't MTA evidence; loaded: {', '.join(ms.mta)}")
    from .evidence import mta_crosscheck
    return mta_crosscheck(ms.mta[name], {n: ms.get(n) for n in (models or ms.names)},
                          method=method, name=name)


def _workspace():
    from .models import workspace_dir
    return workspace_dir()


@mcp.tool()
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


@mcp.tool()
def get_experiment(experiment_id: str) -> dict:
    """One registered test in full: its design, reliability report, both
    analysis methods' results, the registered lift, and earlier revisions."""
    from . import registry
    return registry.get(registry.registry_dir(workspace=_workspace()), experiment_id)


def _panel():
    from .geo_data import load_workspace_panel
    return load_workspace_panel(_workspace())


def _bad_fold_strategy(fold_strategy: str) -> dict | None:
    """An error naming every valid value, or None. Checked up front: inside
    the design an unknown value would only make the reliability check
    quietly "not assessed"."""
    from .placebo import STRATEGIES

    if fold_strategy in STRATEGIES:
        return None
    return {"error": f"unknown fold_strategy {fold_strategy!r}: use one of "
                     f"{', '.join(repr(s) for s in STRATEGIES)} (\"all\" is the default, "
                     "\"random\" reproduces v0.9's designs)"}


@mcp.tool()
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

    design: go_dark (switch `channel` off in treated geos), scale_up (raise
    it by `spend_change_pct`, default 0.5), creative_swap (move `channel`'s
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
    bad = _bad_fold_strategy(fold_strategy)
    if bad:
        return bad
    from . import design as _design
    out = _design.design_experiment(get_models().models, _panel(), design=design,
                                    channel=channel, channels=channels, creatives=creatives,
                                    weeks=weeks, spend_change_pct=spend_change_pct, geos=geos,
                                    rope=rope, seed=seed, planned_on_air=planned_on_air,
                                    planned_weekly_spend=planned_weekly_spend,
                                    cooldown_weeks=cooldown_weeks,
                                    anomalies=_anomaly_events(diagnosis_config),
                                    fold_strategy=fold_strategy)
    if register_as:
        from . import analysis, registry
        rec = registry.register(registry.registry_dir(workspace=_workspace()),
                                analysis.plan_record(out, exp_id=register_as))
        out["registered"] = {"id": rec["id"], "revision": rec["revision"],
                             "start_date": rec["start_date"], "end_date": rec["end_date"]}
    return out


@mcp.tool()
def recommend_next_measurement(weeks: int = 8, objective: str = "disagreement",
                               channels: list[str] | None = None,
                               fixed_cost: float = 0.0, fold_strategy: str = "all") -> dict:
    """Which test to run next: candidate geo tests ranked by how much they'd
    cut the models' disagreement (objective "disagreement") or uncertainty
    ("uncertainty") about ROI, per unit of cost (net outcome given up, plus
    `fixed_cost` per test). Each candidate comes from design_experiment,
    with its assurance and false positive rate and the effective windows
    that rate rests on. `fold_strategy` "random" (6 random placebo windows
    per candidate instead of every window) reproduces v0.9's designs.
    """
    bad = _bad_fold_strategy(fold_strategy)
    if bad:
        return bad
    from .recommend import recommend_next_measurement as _rec
    return _rec(get_models().models, _panel(), weeks=weeks, objective=objective,
                channels=channels, fixed_cost=fixed_cost, fold_strategy=fold_strategy)


@mcp.tool()
def analyze_experiment(experiment_id: str, start_date: str | None = None,
                       end_date: str | None = None, methods: list[str] | None = None,
                       register: bool = True, source: str = "real") -> dict:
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
    """
    from . import analysis, registry
    from .geo_data import geo_data_spec
    folder = registry.registry_dir(workspace=_workspace())
    rec = registry.get(folder, experiment_id)
    found = geo_data_spec(_workspace())
    if not found:
        raise ValueError("analyze_experiment needs workspace.json with geo_data")
    spec, base = found
    # By default the record's measured weeks, cool-down included (v0.11).
    m_start, m_end = analysis.measured_dates(rec)
    start, end = start_date or m_start, end_date or m_end
    res = analysis.analyze(spec, base, rec, start, end, methods or analysis.METHODS,
                           exclude_dates=analysis.other_tests_weeks(registry.load_all(folder),
                                                                     experiment_id))
    out = {"experiment_id": experiment_id, **res}
    note = analysis.single_method_note(res) or analysis.window_note(rec, res)
    if register and note:
        out["registered"], out["calibration"] = None, note
    elif register:
        # The revision keeps the record's own end date (the test weeks'
        # end) unless dates were passed: engines read spend up to it.
        new = analysis.build_record(rec, res, exp_id=experiment_id, start_date=start,
                                    end_date=end_date or rec["end_date"],
                                    outcome=rec.get("outcome", "revenue"),
                                    currency=rec.get("currency"), source=source,
                                    notes=rec.get("notes", ""))
        saved = registry.register(folder, new)
        out["registered"] = {"id": saved["id"], "revision": saved["revision"]}
    return out


@mcp.tool()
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


def _anomaly_events(config: str | None) -> list[dict] | None:
    if not config:
        return None
    from .diagnose import anomaly_events
    return anomaly_events(config)


@mcp.tool()
def diagnose_data(config: str, experiments: str | None = None, currency: str | None = None,
                  strict: bool = False, readiness: str | None = None) -> dict:
    """Is this data ready for a marketing mix model? Run before any fit.

    `config` is a fit config (hb, PyMC-Marketing or Meridian format; an
    optional "diagnosis" block names drivers such as OSA, declared mediators
    and monthly columns). Six groups of checks: structure (weekly cadence,
    history length, currency, gaps, duplicates, long dark runs), anomalies
    after the known drivers, identifiability per channel, collinearity in
    plain words, confounding risks (demand-following channels, controls that
    sit between media and sales) and registered experiments' readouts. Each
    check gives a status (pass, warn, block, not applicable), a plain
    finding and the knowledge-base entries that explain it. Returns the
    verdict (ready, ready with caution, not ready), a short summary a
    marketer can read, and the checks. `strict` adds whether a strict-mode
    fit would run (`--strict-data` on the fit commands refuses "not ready").
    `readiness` is the readiness questionnaire's file (default:
    readiness.json next to the config): brand metrics become declared
    mediators, known drivers declared drivers, dated business events and
    data quirks expected anomalies, listed experiments readout checks.
    """
    try:
        from .diagnose import diagnose
    except ImportError as e:              # numpy and pandas are the "diagnose" extra
        return {"error": f"diagnose_data needs numpy and pandas: pip install 'rapid-mmm[diagnose]' ({e})"}
    res = diagnose(config, experiments=experiments, currency=currency, readiness=readiness)
    if strict:
        res["strict"] = {"fit_allowed": res["verdict"] != "not ready"}
    return res


@mcp.tool()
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
    """
    try:
        from .diagnose.questionnaire import session
        return session(config, answers, group=group)
    except ImportError as e:              # numpy and pandas are the "diagnose" extra
        return {"error": f"readiness_questionnaire needs numpy and pandas: "
                         f"pip install 'rapid-mmm[diagnose]' ({e})"}
    except (ValueError, OSError) as e:
        return {"error": str(e)}


@mcp.tool()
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
    spend share, each with the one action that would raise its grade.
    Paths in the answer and the files are relative to the folder given.
    Never reads a truth file.
    """
    try:
        from .grading import grade_models as _grade
    except ImportError as e:              # numpy and pandas are the "diagnose" extra
        return {"error": f"grade_models needs numpy and pandas: pip install 'rapid-mmm[diagnose]' ({e})"}
    try:
        return _grade(dataset=dataset, exports=exports, configs=configs, diagnosis_config=diagnosis_config,
                      uncalibrated=uncalibrated, out_dir=out_dir)
    except (ValueError, OSError, KeyError) as e:
        return {"error": str(e)}


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
