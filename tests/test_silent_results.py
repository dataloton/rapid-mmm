"""A result that couldn't be worked out is said, never shown as a zero, a
clean fit or "nothing moved" (v0.12 audit, 31-34), and a creative-swap
design can be registered without ever calibrating a channel's return."""
from __future__ import annotations

import copy
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from test_history import run as history_run
from test_registry import GEOS_T, factorial, go_dark

from rapid_mmm import arima_benchmark as ab
from rapid_mmm import history, mta, registry
from rapid_mmm.dashboard import calibration_payload
from rapid_mmm.errors import UserKeyError, UserValueError
from rapid_mmm.evidence import Benchmark, MTAEvidence, media_adds, mta_crosscheck
from rapid_mmm.models import DEFAULT_DATA_DIR, SAMPLE_A_DIR, ModelSet
from rapid_mmm.results import MMMResults

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def sample():
    return ModelSet.from_env({"MMM_DATA_DIR": str(DEFAULT_DATA_DIR)})


# ----------------------------------------------- 31: spend without touchpoints

def paths(tmp_path, mapping=None, spend=None, rows=None):
    p = tmp_path / "p.csv"
    p.write_text("path,conversions,revenue,non_conversions\n" + "\n".join(
        rows or ["search>social,10,1000,50", "social,5,500,80", "search,20,2000,60"]) + "\n", encoding="utf-8")
    s = tmp_path / "s.csv"
    s.write_text("channel,spend\n" + "\n".join(f"{c},{v}" for c, v in (
        spend or {"search": 1000, "social": 800, "tv": 5000}).items()) + "\n", encoding="utf-8")
    m = None
    if mapping:
        m = tmp_path / "m.json"
        m.write_text(json.dumps(mapping), encoding="utf-8")
    return mta.import_mta(paths=p, spend=s, mapping=m)


def test_spend_without_touchpoints_gets_no_roas(tmp_path, sample):
    export = paths(tmp_path)
    assert {r["channel"] for r in export["attribution"]} == {"search", "social"}
    w = " ".join(export["model_info"]["warnings"])
    assert "tv" in w and "no touchpoints" in w and "isn't evidence of zero" in w
    out = mta.write(export, tmp_path / "mta")
    rows = {r["channel"]: r for r in
            mta_crosscheck(MTAEvidence.load(out), {"meridian": sample.get("meridian")})["channels"]}
    assert rows["tv"]["measurable"] is False and "mta" not in rows["tv"]


def test_untracked_spend_inside_a_channel_is_said_and_still_counted(tmp_path):
    export = paths(tmp_path, mapping={"search": "search", "social": "social", "tv": "search"})
    search = [r for r in export["attribution"] if r["channel"] == "search"]
    assert {r["spend"] for r in search} == {6000.0}
    assert any("tv" in w and "may be too low" in w for w in export["model_info"]["warnings"])


def test_a_channel_seen_only_in_journeys_that_didnt_convert_is_a_real_zero(tmp_path):
    export = paths(tmp_path, spend={"search": 1000, "social": 800, "display": 300},
                   rows=["search,20,2000,60", "social,5,500,80", "display,0,0,40"])
    display = [r for r in export["attribution"] if r["channel"] == "display"]
    assert display and all(r["attributed_revenue"] == 0 and r["spend"] == 300 for r in display)
    assert not any("no touchpoints" in w for w in export["model_info"]["warnings"])


def test_a_channel_without_spend_or_touchpoints_isnt_a_warning(tmp_path):
    export = paths(tmp_path, spend={"search": 1000, "social": 800, "tv": 0})
    assert not any("no touchpoints" in w for w in export["model_info"]["warnings"])


# ----------------------------------------------- 32: a benchmark that didn't converge

def fake_fit(monkeypatch, converged):
    """The search with the fitting replaced: (1, d, 0) has the best AIC."""
    np = pytest.importorskip("numpy")

    class Res:
        def __init__(self, order, n):
            self.aic = 10.0 if tuple(order) == (1, 0, 0) else 20.0 + sum(order)
            self.mle_retvals = {"converged": converged(tuple(order))}
            self.fittedvalues = np.full(n, 100.0)

        def get_forecast(self, steps, exog=None):
            return SimpleNamespace(predicted_mean=np.full(steps, 100.0),
                                   conf_int=lambda alpha: np.column_stack([np.full(steps, 90.0),
                                                                           np.full(steps, 110.0)]))
    monkeypatch.setattr(ab, "_sm", lambda: (np, object, None, "test"))
    monkeypatch.setattr(ab, "choose_d", lambda y: 0)
    monkeypatch.setattr(ab, "_fit", lambda S, y, X, order, sorder: Res(order, len(y)))


SERIES = {"n_train": 30, "y": [100.0 + i % 3 for i in range(38)], "exog": [], "controls": [], "seasonal": False,
          "dates": [f"2026-{1 + i // 28:02d}-{1 + i % 28:02d}" for i in range(38)],
          "window": {"dates": [["2026-02-03", "2026-02-10"]]}, "notes": []}


def test_the_chosen_fits_convergence_is_recorded(monkeypatch):
    fake_fit(monkeypatch, lambda order: order != (1, 0, 0))
    f = ab.fit_forecast(copy.deepcopy(SERIES), use_exog=False)
    assert f["order"] == [1, 0, 0] and f["converged"] is False and f["n_not_converged"] == 1
    info = ab.build_export(copy.deepcopy(SERIES), f, None, "test")["model_info"]
    assert info["primary"]["converged"] is False and info["primary"]["n_not_converged"] == 1
    assert "didn't converge" in info["notes"]["convergence"]


def test_a_converged_choice_says_so_and_carries_no_warning(monkeypatch):
    fake_fit(monkeypatch, lambda order: order != (2, 0, 2))
    f = ab.fit_forecast(copy.deepcopy(SERIES), use_exog=False)
    assert f["converged"] is True and f["n_not_converged"] == 1
    assert "convergence" not in ab.build_export(copy.deepcopy(SERIES), f, None, "test")["model_info"]["notes"]


@pytest.mark.parametrize("converged, said", [(False, True), (True, False), (None, False)])
def test_the_comparison_says_the_benchmark_didnt_converge(converged, said):
    mmm = ModelSet.from_env({"MMM_DATA_DIR": str(SAMPLE_A_DIR)}).get("meridian")
    fit = {"mape": 0.2, "r_squared": 0.5}
    primary = {"label": "ARIMA", "exog": [], "fit": {"test": fit}}
    if converged is not None:                    # None: an export from before v0.12
        primary["converged"] = converged
    bench = Benchmark(model_name="b", engine="t", outcome="revenue", currency="USD",
                      holdout_window=mmm.health["holdout_window"], primary=primary, secondary=None)
    out = media_adds("meridian", mmm, bench)
    assert out["comparable"] and ("didn't converge" in out["text"]) is said
    assert ("benchmark_caveat" in out) is said


@pytest.mark.arima
def test_a_real_fit_reports_its_convergence():
    pytest.importorskip("statsmodels")
    f = ab.fit_forecast(copy.deepcopy(SERIES), use_exog=False)
    assert isinstance(f["converged"], bool) and isinstance(f["n_not_converged"], int)


# ----------------------------------------------- 33: tests refused for calibration

LINES = {"disagree": "methods disagree", "single_method": "Only one analysis method"}


def status(sample, records, why=None, engine="pymc", calibration=None, **kw):
    """The dashboard's calibration status from the registry's own notes."""
    for r in records:
        r.setdefault("revision", 1)
    cal = registry.calibration_for(engine, records, ["tv", "search"], **kw)
    r = copy.copy(sample.get("meridian"))
    object.__setattr__(r, "calibration", calibration or {})
    object.__setattr__(r, "calibration_experiments",
                       {"registry": "experiments", "used": cal["used"], "notes": cal["notes"]})
    return calibration_payload(r, {x["id"]: x.get("channel") for x in records}, {}, why)


@pytest.mark.parametrize("verdict", ["disagree", "single_method"])
def test_a_test_refused_for_its_methods_is_shown(sample, verdict):
    tv = status(sample, [go_dark(analysis={"verdict": verdict})],
                why={"c-tv-go-dark": "Used as evidence in the grades."})["channels"]["tv"]
    assert tv["status"] == "refused" and tv["text"] == "refused: no usable test"
    assert [x["test"] for x in tv["refused"]] == ["c-tv-go-dark"]
    assert LINES[verdict] in tv["refused"][0]["reason"]


@pytest.mark.parametrize("over, words", [
    ({"analysis": {"verdict": "agree", "methods": {"placebo_did": {"false_positive_check": None}}}}, "placebo"),
    ({"analysis": {"verdict": "agree", "methods": {"causalpy": {"sampler": None, "pre_fit_r2": -1.0}}}},
     "synthetic control"),
    ({"spend": {"x": {"g01": 1.0}, "delta_x": {"g01": -1.0}}}, "spend")])
def test_a_test_that_fails_its_own_checks_is_shown(sample, over, words):
    tv = status(sample, [go_dark(**over)])["channels"]["tv"]
    assert tv["status"] == "refused" and words in tv["refused"][0]["reason"]


def test_a_test_of_something_else_is_shown(sample):
    tv = status(sample, [go_dark(outcome="orders", source="real")],
                model={"outcome": "revenue", "outcome_kind": None, "currency": "USD",
                       "source": None})["channels"]["tv"]
    assert tv["status"] == "refused" and "something other" in tv["refused"][0]["reason"]


@pytest.mark.parametrize("cal", [{}, {"period": ("2020-01-01", "2020-12-31")}, {"geos": ["elsewhere"]}])
def test_a_planned_test_isnt_called_refused(sample, cal):
    """Its weeks usually start after the data ends: it still just hasn't run."""
    rec = go_dark()
    del rec["lift"]
    assert status(sample, [rec], **cal)["channels"]["tv"]["status"] == "not calibrated"


BEFORE_CHECKS = {"verdict": "agree", "methods": {"causalpy": {"estimate": -1.0}}}


@pytest.mark.parametrize("rec, kw, says", [
    ({}, {"period": ("2020-01-01", "2020-12-31")}, "Its weeks aren't all in the period"),
    ({}, {"geos": ["elsewhere"]}, "Its regions aren't all in the model"),
    ({"currency": "EUR"}, {"model": {"outcome": "revenue", "currency": "USD"}}, "another currency"),
    ({"source": "simulated"}, {"model": {"outcome": "revenue", "source": "real"}}, "another kind of data"),
    ({}, {"engine": "meridian"}, "switched the channel off"),
    # A caution about a test comes before the note that refuses it.
    ({"analysis": BEFORE_CHECKS}, {"engine": "meridian"}, "switched the channel off"),
    ({"outcome": "revenue"}, {"engine": "meridian", "model": {"outcome": "net_revenue"}},
     "switched the channel off"),
    ({}, {"national_x_missing": {"c-tv-go-dark": "no spend column"}}, "national spend before the test")])
def test_each_refusal_gives_its_own_reason(sample, rec, kw, says):
    tv = status(sample, [go_dark(**rec)], **kw)["channels"]["tv"]
    assert tv["status"] == "refused" and says in tv["refused"][0]["reason"]


def test_a_two_channel_test_an_engine_cant_use_says_so(sample):
    out = status(sample, [factorial()], engine="robyn", model={"outcome": "net_revenue"})
    assert "two channels together" in out["set_aside"][0]["reason"]


def test_a_test_the_config_supplied_isnt_also_set_aside(sample):
    """The registry refuses it, and the fit used it all the same."""
    rec = go_dark(analysis={"verdict": "single_method"})
    for extra in ({}, {"exclude_from_calibration": "a reason"}):
        out = status(sample, [{**rec, **extra}],
                     calibration={"tv": [{"experiment": rec["id"], "experiment_roi": 1.2}]})
        assert out["channels"]["tv"]["status"] == "calibrated" and "refused" not in out["channels"]["tv"]


def test_an_id_may_end_in_a_dash(sample):
    tv = status(sample, [go_dark(id="tv-", analysis={"verdict": "disagree"})])["channels"]["tv"]
    assert [x["test"] for x in tv["refused"]] == ["tv-"]


def test_a_used_test_with_a_caution_isnt_called_refused(sample):
    rec = go_dark()
    del rec["lift"]["structural_sd"]                     # used, with a note about its spread
    out = status(sample, [rec])
    assert out["channels"]["tv"]["status"] == "not calibrated" and out["set_aside"] == []


def test_a_test_of_two_channels_is_listed_for_the_model(sample):
    out = status(sample, [factorial(analysis={"verdict": "disagree"})])
    assert [x["test"] for x in out["set_aside"]] == ["c-tv-search-factorial"]


def test_a_refused_test_shows_beside_the_one_that_was_used(sample):
    """One TV test calibrated the model and another was refused."""
    r = copy.copy(sample.get("meridian"))
    object.__setattr__(r, "calibration", {"tv": [{"experiment": "good", "experiment_roi": 1.2}]})
    object.__setattr__(r, "calibration_experiments", {"registry": "experiments", "used": [{"id": "good"}], "notes": [
        "experiment bad (revision 1): its two analysis methods disagree, so it isn't used for "
        "calibration until that's resolved."]})
    tv = calibration_payload(r, {"good": "tv", "bad": "tv"}, {})["channels"]["tv"]
    assert tv["status"] == "calibrated" and [x["test"] for x in tv["refused"]] == ["bad"]


# ----------------------------------------------- 34: a name the history doesn't hold

@pytest.fixture
def runs(tmp_path):
    for i, r in enumerate([history_run("2026-01-01T00:00:00Z", 1.2, [0.9, 1.5]),
                           history_run("2026-03-01T00:00:00Z", 2.6, [2.3, 2.9])]):
        (tmp_path / f"{i}.json").write_text(json.dumps(r), encoding="utf-8")
    return tmp_path


def test_an_unknown_channel_is_refused_with_the_names(runs):
    with pytest.raises(UserKeyError, match="tv_spend") as e:
        history.run_history(runs, channel="tv_spend")
    assert "tv" in e.value.next_step


def test_an_unknown_model_is_refused_with_the_names(runs):
    with pytest.raises(UserKeyError, match="nope"):
        history.run_history(runs, model="nope")


def test_no_runs_at_all_still_says_so(tmp_path):
    assert "No runs recorded yet" in history.run_history(tmp_path / "none", channel="tv", model="m")["summary"]


# ----------------------------------------------- creative swaps in the registry

def swap(**over):
    zero = {g: 0.0 for g in GEOS_T}
    return go_dark(**{"id": "tv-swap", "design_type": "creative_swap",
                      "creatives": {"treatment": "hero_b", "control": "hero_a"},
                      "spend": {"x": {g: 1000.0 for g in GEOS_T}, "delta_x": zero}, **over})


def test_a_creative_swap_registers_and_never_calibrates(tmp_path):
    rec = registry.register(tmp_path, swap())
    assert "two creatives" in rec["exclude_from_calibration"]
    assert registry.list_experiments(tmp_path)[0]["design_type"] == "creative_swap"
    for engine in ("hb", "pymc", "robyn", "meridian"):
        for in_model in (False, True):
            cal = registry.calibration_for(engine, registry.load_all(tmp_path), ["tv"],
                                           experiment_likelihood=in_model)
            assert cal["tests"] == [] and cal["used"] == [] and "two creatives" in cal["notes"][0]


def test_a_swap_recorded_without_the_exclusion_is_still_left_out():
    old = {**swap(spend={"x": {g: 1000.0 for g in GEOS_T}, "delta_x": {g: 10.0 for g in GEOS_T}}), "revision": 1}
    found, notes = registry.matching([old], ["tv"])
    assert found == [] and "two creatives" in notes[0]


def test_a_persons_own_reason_is_kept(tmp_path):
    assert registry.register(tmp_path, swap(exclude_from_calibration="ran over Easter"))[
        "exclude_from_calibration"] == "ran over Easter"


def test_a_swap_in_the_csv_is_sent_to_a_json_record(tmp_path):
    text = (ROOT / "templates" / "data" / "experiments.csv").read_text(encoding="utf-8")
    p = tmp_path / "experiments.csv"
    p.write_text(text.replace(",go_dark,", ",creative_swap,", 1), encoding="utf-8")
    with pytest.raises(ValueError, match="JSON record"):
        registry.records_from_csv(p)


def test_other_tests_still_need_a_spend_change():
    with pytest.raises(UserValueError, match="zero everywhere"):
        registry.validate(go_dark(spend={"x": {g: 1.0 for g in GEOS_T}, "delta_x": {g: 0.0 for g in GEOS_T}}))


def test_a_designed_swap_can_be_registered(tmp_path):
    pytest.importorskip("pandas")
    from rapid_mmm import analysis
    from rapid_mmm.design import design_experiment
    from rapid_mmm.geo_data import load_workspace_panel
    hb = MMMResults.load(ROOT / "data" / "hb" / "hb_sample")
    names = [c["creative"] for c in hb.creatives if c["channel"] == "tv"][:2]
    d = design_experiment({"hb": hb}, load_workspace_panel(DEFAULT_DATA_DIR), design="creative_swap", channel="tv",
                          weeks=8, creatives={"treatment": names[0], "control": names[1]}, n_sims=200,
                          suggest=False)
    rec = registry.register(tmp_path, analysis.plan_record(d, exp_id="swap1"))
    assert rec["creatives"] == {"treatment": names[0], "control": names[1]}
    assert set(rec["spend"]["delta_x"].values()) == {0.0}
