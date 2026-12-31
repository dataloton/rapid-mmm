"""Weeks that one fit left out and another kept (issue 145).

hb, PyMC-Marketing and Meridian can leave region-weeks out of a fit
(exclude_geo_weeks). Robyn and the no-media forecast read every week, so the
tools and the dashboard say it wherever they set them side by side. On business
F's exports, with the weeks and the forecast made up here.
"""

from __future__ import annotations

import json
import shutil
from dataclasses import replace
from pathlib import Path

import pytest

from dashboard_helpers import node, read_page  # noqa: F401  (node is a fixture)
from engine_commands import engine_free, project  # noqa: F401  (engine_free is one too)
from rapid_mmm import cli, i18n
from rapid_mmm.compare import compare_models
from rapid_mmm.dashboard import build
from rapid_mmm.evidence import (
    Benchmark, health_with_benchmarks, kept_again, kept_by_forecast, kept_by_robyn, kept_note, kept_text, media_adds)
from rapid_mmm.every_model import every_model_answer
from rapid_mmm.results import MMMResults

ROOT = Path(__file__).resolve().parents[1]
F = ROOT / "data" / "business_f"
W = [["on_toronto", "2025-08-04"], ["on_toronto", "2025-08-11"], ["on_toronto", "2025-08-18"]]
OTHERS = [["ab_calgary", "2025-08-04"], ["ab_calgary", "2025-07-07"]]        # one of them is a week of W, in another region
HELD_OUT = [["on_toronto", "2025-10-06"], ["on_toronto", "2025-12-22"]]      # F holds out these two and those between


def _weeks(info: dict, weeks: list) -> dict:
    """A model_info.json whose fit left these region-weeks out, as hb's and PyMC-Marketing's exports record it."""
    plan = {**(info["notes"].get("plan_options") or {}), "excluded_geo_weeks": weeks}
    return {**info, "notes": {**info["notes"], "plan_options": plan}}


def _forecast_folder(folder: Path, mape: float = 0.05) -> Path:
    """A no-media forecast of business F's weekly file, as rapid-mmm-benchmark-arima exports one."""
    info = json.loads((ROOT / "data" / "arima_sample" / "model_info.json").read_text(encoding="utf-8"))
    hb = json.loads((F / "hb_fit" / "model_info.json").read_text(encoding="utf-8"))
    for one in ("primary", "secondary"):
        info[one]["fit"]["test"] = {"mape": mape, "r_squared": 0.4}
    info.update(model_name="arima", currency=hb["currency"], holdout_window=hb["health"]["holdout_window"],
                data_fingerprint=hb["data_fingerprint"])
    folder.mkdir(parents=True)
    (folder / "model_info.json").write_text(json.dumps(info), encoding="utf-8")
    (folder / "holdout_forecast.csv").write_text(
        "date,actual,forecast,lower,upper,forecast_arima,lower_arima,upper_arima\n"
        + "".join(f"2025-{d},100,{100 + 100 * mape},50,150,{100 + 100 * mape},50,150\n"
                  for d in ("10-06", "11-10", "11-17", "12-22")), encoding="utf-8")
    return folder


@pytest.fixture(scope="module")
def forecast(tmp_path_factory):
    """One that every model of F beats (its error is 5%)."""
    return Benchmark.load(_forecast_folder(tmp_path_factory.mktemp("arima") / "arima"))


@pytest.fixture(scope="module")
def f():
    """Business F's four exports. The Meridian one read a copy with a population column."""
    return {name: MMMResults.load(F / f"{name}_fit") for name in ("hb", "pymc", "meridian", "robyn")}


def _no_better(forecast) -> Benchmark:
    """The same forecast, about as close as F's models."""
    return replace(forecast, primary={**forecast.primary, "fit": {"test": {"mape": 0.0137, "r_squared": 0.9}}},
                   forecast=[{**row, "forecast": 101.37} for row in forecast.forecast])


def _from(forecast, start: str) -> Benchmark:
    """The same forecast, held out from an earlier week, so it learned from fewer."""
    return replace(forecast, model_name="longer", holdout_window={"dates": [[start, "2025-12-22"]]})


def _models(f, **weeks) -> dict:
    """These exports as if each had left ``weeks`` out; None leaves an export
    as it is. Meridian takes left-out weeks or a holdout, never both."""
    out = {}
    for name, left in weeks.items():
        r = f[name]
        if left is not None and name == "meridian":
            r = replace(r, health={**{k: v for k, v in r.health.items() if k != "holdout_window"}, "masked_geo_weeks": left})
        elif left is not None:
            r = replace(r, notes={**r.notes, "plan_options": {"excluded_geo_weeks": left, "event_geo_weeks": []}})
        out[name] = r
    return out


def _kept(models: list, weeks: int, regions: list, same: bool = True) -> dict:
    return {"models": models, "same": same, "weeks": weeks, "regions": regions}


T, BOTH = ["on_toronto"], ["ab_calgary", "on_toronto"]
RULE = {   # what each fit left out: the forecast's sentence, then Robyn's
    "one week": ({"hb": W[:1], "robyn": None}, _kept(["hb"], 1, T), _kept(["hb"], 1, T)),
    "three weeks": ({"hb": W, "pymc": [], "robyn": None}, _kept(["hb"], 3, T), _kept(["hb"], 3, T)),
    "two models, the same weeks": ({"hb": W, "pymc": W[::-1], "robyn": None},
                                   _kept(["hb", "pymc"], 3, T), _kept(["hb", "pymc"], 3, T)),
    "two models, other weeks": ({"hb": W, "pymc": OTHERS, "robyn": None},
                                _kept(["hb", "pymc"], 4, BOTH, same=False), _kept(["hb", "pymc"], 4, BOTH, same=False)),
    "one week in two regions": ({"hb": [W[0], OTHERS[0]], "robyn": None}, _kept(["hb"], 1, BOTH), _kept(["hb"], 1, BOTH)),
    "held-out weeks only": ({"hb": HELD_OUT, "robyn": None}, None, None),
    "held-out weeks and another": ({"hb": [*HELD_OUT, W[0]], "robyn": None}, _kept(["hb"], 1, T), _kept(["hb"], 1, T)),
    # Its exported model is fitted again on every week, so it would have learned from its held-out ones.
    "PyMC-Marketing's held-out weeks": ({"pymc": HELD_OUT, "robyn": None}, None, _kept(["pymc"], 2, T)),
    "PyMC-Marketing's and another": ({"pymc": [*HELD_OUT, W[0]], "robyn": None},
                                     _kept(["pymc"], 1, T), _kept(["pymc"], 3, T)),
    "nothing left out": ({"hb": [], "pymc": [], "robyn": None}, None, None),
    "an export that doesn't say": ({"pymc": None, "robyn": None}, None, None),
    "no Robyn": ({"hb": W, "pymc": []}, _kept(["hb"], 3, T), None),
    "Robyn alone": ({"robyn": None}, None, None),
    "Meridian on its copy of the file": ({"meridian": W, "robyn": None}, None, _kept(["meridian"], 3, T)),
}


@pytest.mark.parametrize("case", RULE)
def test_which_weeks_count_and_whose(f, forecast, case):
    weeks, by_forecast, by_robyn = RULE[case]
    models = _models(f, **weeks)
    assert kept_by_forecast(models, {"arima": forecast}) == by_forecast
    assert kept_by_robyn(models) == by_robyn
    assert kept_by_forecast(models, {}) is None


def test_a_week_with_an_effect_of_its_own_isnt_one_left_out(f, forecast):
    """hb keeps the weeks in event_geo_weeks and learns from them."""
    models = _models(f, hb=[], robyn=None)
    plan = {"excluded_geo_weeks": [], "event_geo_weeks": W}
    models["hb"] = replace(models["hb"], notes={**models["hb"].notes, "plan_options": plan})
    assert kept_by_forecast(models, {"arima": forecast}) is None and kept_by_robyn(models) is None


@pytest.mark.parametrize("names, regions", [
    (("national", "national_geo", "national"), ()),                      # what hb and Meridian call a file without regions
    (("all", "national_geo", "all"), ("all",))])                         # a region column that holds one name
def test_data_with_one_series_has_no_region_to_name(f, forecast, names, regions):
    """However each engine calls it, so the same week is the same one."""
    week = W[0][1]
    hb, meridian, pymc = ([[name, week]] for name in names)
    models = _models(f, hb=hb, meridian=meridian, pymc=pymc, robyn=None)
    models = {m: replace(r, data_regions=regions) for m, r in models.items()}
    assert kept_by_robyn(models) == _kept(["hb", "meridian", "pymc"], 1, [])
    assert kept_by_forecast(models, {"arima": forecast}) == _kept(["hb", "pymc"], 1, [])


def test_an_export_that_doesnt_list_the_datas_regions_keeps_the_names_it_has(f):
    """PyMC-Marketing's export command has that list only from an earlier export."""
    models = {m: replace(r, data_regions=()) for m, r in _models(f, pymc=W, robyn=None).items()}
    assert kept_by_robyn(models) == _kept(["pymc"], 3, T)


@pytest.mark.parametrize("damaged", [["2025-08-04"], [["on_toronto"]], [["on_toronto", None]], [[*W[0], "strike"]],
                                     [["on_toronto", 20250804]], "on_toronto 2025-08-04", 3])
def test_a_list_that_cant_be_read_says_nothing(f, damaged):
    """As an export without one, and it stops no tool."""
    assert kept_by_robyn(_models(f, hb=damaged, robyn=None)) is None
    assert kept_by_robyn(_models(f, meridian=damaged, robyn=None)) is None


def test_only_fits_of_the_same_data_count(f, forecast):
    """A model on other data isn't compared with the forecast, nor read beside Robyn."""
    models = _models(f, hb=W, robyn=None)
    other = {"sha256": "0" * 64, "file": "other.csv"}
    models["hb"] = replace(models["hb"], data_fingerprint=other)
    assert not media_adds("hb", models["hb"], forecast)["comparable"]
    assert kept_by_forecast(models, {"arima": forecast}) is None and kept_by_robyn(models) is None
    models["again"] = replace(models["robyn"], data_fingerprint=other)       # one of two Robyn fits read it
    assert kept_by_robyn(models) == _kept(["hb"], 3, T)


@pytest.mark.parametrize("period, weeks", [("2025-08-11/2025-12-22", 2), ("2023-01-02/2025-08-11", 2), ("", 3)])
def test_a_week_that_robyn_doesnt_model_isnt_one_it_kept(f, period, weeks):
    """An export that doesn't name its period read every week, as far as anyone knows."""
    models = _models(f, hb=W, robyn=None)
    models["robyn"] = replace(models["robyn"], period=period)
    assert kept_by_robyn(models) == _kept(["hb"], weeks, T)


ONE, THREE, MIXED = _kept(["hb"], 1, T), _kept(["hb"], 3, T), _kept(["hb", "pymc"], 4, BOTH, same=False)
ELEVEN = _kept(["hb", "pymc"], 11, [])
FIVE, SIX, TWELVE = (_kept(["hb"], 1, [f"r{i:02}" for i in range(1, n + 1)]) for n in (5, 6, 12))
SENTENCES = [   # kind, language, what was kept, the sentence
    ("forecast", "en", ONE,
     "The forecast with no media kept one unusual week that hb left out (on_toronto). Without it, the comparison could "
     "come out differently."),
    ("forecast", "en", THREE,
     "The forecast with no media kept three unusual weeks that hb left out (on_toronto). Without them, the comparison "
     "could come out differently."),
    ("robyn", "en", ONE,
     "Robyn kept one unusual week that hb left out (on_toronto). If their results differ, that week can be part of the "
     "reason."),
    ("robyn", "en", MIXED,
     "Robyn kept four unusual weeks that hb or pymc left out (ab_calgary and on_toronto). If their results differ, those "
     "weeks can be part of the reason."),
    ("robyn", "en", ELEVEN,
     "Robyn kept 11 unusual weeks that hb and pymc left out. If their results differ, those weeks can be part of the reason."),
    ("forecast", "en", FIVE,
     "The forecast with no media kept one unusual week that hb left out (r01, r02, r03, r04 and r05). Without it, the "
     "comparison could come out differently."),
    ("robyn", "en", SIX,
     "Robyn kept one unusual week that hb left out (6 regions). If their results differ, that week can be part of the reason."),
    ("forecast", "en", TWELVE,
     "The forecast with no media kept one unusual week that hb left out (12 regions). Without it, the comparison could "
     "come out differently."),
    ("robyn", "en", TWELVE,
     "Robyn kept one unusual week that hb left out (12 regions). If their results differ, that week can be part of the "
     "reason."),
    ("forecast", "fr", TWELVE,
     "La prévision sans médias a conservé une semaine inhabituelle que hb a exclue (12 régions). Sans cette semaine, la "
     "comparaison pourrait donner un autre résultat."),
    ("robyn", "fr", TWELVE,
     "Robyn a conservé une semaine inhabituelle que hb a exclue (12 régions). Si leurs résultats diffèrent, cette "
     "semaine peut l'expliquer en partie."),
    ("forecast", "fr", ONE,
     "La prévision sans médias a conservé une semaine inhabituelle que hb a exclue (on_toronto). Sans cette semaine, la "
     "comparaison pourrait donner un autre résultat."),
    ("forecast", "fr", ELEVEN,
     "La prévision sans médias a conservé 11 semaines inhabituelles que hb et pymc ont exclues. Sans ces semaines, la "
     "comparaison pourrait donner un autre résultat."),
    ("robyn", "fr", ONE,
     "Robyn a conservé une semaine inhabituelle que hb a exclue (on_toronto). Si leurs résultats diffèrent, cette "
     "semaine peut l'expliquer en partie."),
    ("robyn", "fr", MIXED,
     "Robyn a conservé quatre semaines inhabituelles que hb ou pymc ont exclues (ab_calgary et on_toronto). Si leurs "
     "résultats diffèrent, ces semaines peuvent l'expliquer en partie."),
]


@pytest.mark.parametrize("kind,lang,kept,sentence", SENTENCES)
def test_the_sentences(kind, lang, kept, sentence):
    with i18n.use(lang):
        assert kept_text(kind, kept) == sentence
        tools = kept_note(kind, kept)                                # the tools answer in English whatever the page's language
        assert tools.startswith("Robyn kept" if kind == "robyn" else "The forecast with no media kept")
        assert kept_again(tools) == sentence
        assert kept_again("Robyn kept one unusual week that hb left out.") is None      # text that no tool wrote as this note


def test_compare_models_says_it_after_what_it_qualifies(f, forecast):
    models = _models(f, hb=W, pymc=[], robyn=None)
    near = _no_better(forecast)
    longer = _from(near, "2025-08-11")                                        # it kept only the first of the three weeks
    assert kept_by_forecast(models, {"longer": longer}) == ONE
    said = compare_models(models, evidence={"arima": near, "longer": longer})["warnings"]
    ranges = next(i for i, w in enumerate(said) if "the range across the Pareto-optimal models Robyn kept" in w)
    assert said[ranges + 1] == kept_note("robyn", THREE)
    compared = [i for i, w in enumerate(said) if w.startswith("hb predicts held-out weeks no more accurately")]
    kept = [i for i, w in enumerate(said) if w.startswith("The forecast with no media kept")]
    assert len(compared) == 2 and [said[i] for i in kept] == [kept_note("forecast", THREE)] and kept[0] > compared[1]
    assert not any("left out" in w for w in compare_models(_models(f, hb=[], pymc=[], robyn=None))["warnings"])


def test_a_models_health_says_it_when_it_doesnt_beat_the_forecast(f, forecast):
    hb = _models(f, hb=W)["hb"]
    beats = health_with_benchmarks("hb", hb, {"arima": forecast})
    assert beats["what_media_adds"]["weeks_note"] == kept_note("forecast", THREE)
    assert not any("kept" in w for w in beats["warnings"])
    near = _no_better(forecast)
    for two in ({"arima": near, "longer": _from(near, "2025-08-11")}, {"longer": _from(near, "2025-08-11"), "arima": near}):
        warnings = health_with_benchmarks("hb", hb, two)["warnings"]          # one sentence, with every week that counts
        assert [w for w in warnings if "kept" in w] == [warnings[-1]] == [kept_note("forecast", THREE)]
    assert "weeks_note" not in health_with_benchmarks("hb", f["hb"], {"arima": near})["what_media_adds"]


def test_a_budget_answer_says_it_for_the_models_it_counts(f):
    models = _models(f, hb=W, pymc=OTHERS, robyn=None)
    budget = {ch: c.spend * (1.2 if ch == "tv" else 1) for ch, c in f["hb"].channels.items()}
    got = every_model_answer(models, budget)
    assert set(got["not_counted"]) == set() and str(kept_note("robyn", MIXED)) in got["text"]
    alone = every_model_answer(models, budget, verdicts={"pymc": "Not reliable"})
    assert str(kept_note("robyn", THREE)) in alone["text"]
    same = {ch: c.spend for ch, c in f["hb"].channels.items()}
    assert "kept" not in every_model_answer(models, same)["text"]           # no change to answer about
    models["robyn"] = replace(models["robyn"], currency="EUR")
    apart = every_model_answer(models, budget)                              # answers that can't be compared at all
    assert apart["verdict"] == "not comparable" and "kept" not in apart["text"]


def test_a_test_design_says_it_beside_what_each_model_expects(f):
    """In the words an AI app reads out, and in the warnings."""
    from rapid_mmm.design import design_experiment
    from rapid_mmm.geo_data import load_workspace_panel
    panel, said = load_workspace_panel(F), str(kept_note("robyn", THREE))

    def times(robyn=f["robyn"], **weeks) -> tuple[int, int]:
        got = design_experiment({**_models(f, **weeks), "robyn": robyn}, panel, channel="tv", n_sims=200,
                                fold_strategy="random", suggest=False)
        assert "hb" in got["expected_effect"]["by_model"]
        return got["warnings"].count(said), got["summary"].count(said)
    assert times(hb=W, pymc=[]) == (1, 1) and times(hb=[]) == (0, 0)
    # hb's export records the adstock. A Robyn without it is left out of the expected effect.
    assert times(robyn=replace(f["robyn"], carryover={}), hb=W) == (0, 0)


def test_the_next_test_says_it_since_it_ranks_by_disagreement(f):
    """In the words an AI app reads out, and in the notes."""
    from rapid_mmm.geo_data import load_workspace_panel
    from rapid_mmm.recommend import recommend_next_measurement
    kw = dict(channels=["tv"], n_sims=200, fold_strategy="random", include_factorial=False)
    got = recommend_next_measurement(_models(f, hb=W, robyn=None), load_workspace_panel(F), **kw)
    said = str(kept_note("robyn", THREE))
    assert got["candidates"] and got["notes"].count(said) == 1 and got["summary"].count(said) == 1
    models = _models(f, hb=W, pymc=[], robyn=None)
    models["hb"] = replace(models["hb"], health={**models["hb"].health, "max_r_hat": 3.0})      # so the ranking leaves it out
    got = recommend_next_measurement(models, load_workspace_panel(F), **kw)
    assert "hb" in got["models_left_out"] and not any("Robyn kept" in x for x in (*got["notes"], got["summary"]))


def _folders(tmp_path, mape: float, **weeks) -> str:
    """hb's export with weeks left out, Robyn's, any other model's with its ``weeks``, and a forecast, as folders on disk."""
    left = {"hb": W, **weeks, "robyn": None}
    for name in left:
        shutil.copytree(F / f"{name}_fit", tmp_path / name, ignore=shutil.ignore_patterns("robyn_model"))
        path = tmp_path / name / "model_info.json"
        if left[name] is not None:
            path.write_text(json.dumps(_weeks(json.loads(path.read_text(encoding="utf-8")), left[name])), encoding="utf-8")
    _forecast_folder(tmp_path / "arima", mape)
    (tmp_path / "models.json").write_text(json.dumps({m: m for m in [*left, "arima"]}), encoding="utf-8")
    return str(tmp_path / "models.json")


@pytest.mark.parametrize("model", [["hb"], []])
@pytest.mark.parametrize("mape,said", [(0.0137, 1), (0.05, 0)])
def test_the_health_command_says_it(tmp_path, capsys, model, mape, said):
    """For one model and for all of them, right after the comparison it belongs
    to. The one-model view said "see the warnings" and showed none (issue 174)."""
    assert cli.main(["health", *model, "--models", _folders(tmp_path, mape)]) in (0, None)
    lines = [line.strip().removeprefix("- ") for line in capsys.readouterr().out.splitlines()]
    compared = [i for i, line in enumerate(lines) if line.startswith("hb predicts held-out weeks no more accurately")]
    assert len(compared) == said and lines.count(str(kept_note("forecast", THREE))) == said
    assert all(lines[i + 1] == kept_note("forecast", THREE) for i in compared)


PAGE = {   # language: the forecast's sentence and Robyn's, with the page's name for the model and the run file's for the region
    "en": ("The forecast with no media kept three unusual weeks that Hierarchical Bayesian left out (Greater Toronto). "
           "Without them, the comparison could come out differently.",
           "Robyn kept three unusual weeks that Hierarchical Bayesian left out (Greater Toronto). If their results differ, "
           "those weeks can be part of the reason."),
    "fr": ("La prévision sans médias a conservé trois semaines inhabituelles que Bayésien hiérarchique a exclues (Greater "
           "Toronto). Sans ces semaines, la comparaison pourrait donner un autre résultat.",
           "Robyn a conservé trois semaines inhabituelles que Bayésien hiérarchique a exclues (Greater Toronto). Si leurs "
           "résultats diffèrent, ces semaines peuvent l'expliquer en partie."),
}


def test_the_dashboard_says_it_wherever_it_compares(node, tmp_path):  # noqa: F811
    """Above the returns, among the comparison's notes, in the forecast's own
    row, and in the model's health, on one page that holds both languages."""
    _folders(tmp_path, 0.0137, pymc=[])
    run = {"client": "Business F", "models": {m: {"export": m, "engine": m} for m in ("hb", "pymc", "robyn")},
           "benchmark": "arima", "region_labels": {"on_toronto": "Greater Toronto"}}
    (tmp_path / "report.json").write_text(json.dumps(run), encoding="utf-8")
    page = build(None, tmp_path / "site", run=tmp_path / "report.json", langs=["en", "fr"])
    for lang, (by_forecast, by_robyn) in PAGE.items():
        tabs = {name: tab["visible"] for name, tab in read_page(node, page, f"?lang={lang}")["tabs"].items()}
        assert [x for x in tabs["channels"] if x.endswith(" " + by_robyn)], lang
        assert by_robyn in tabs["compare"] and by_forecast in tabs["compare"], lang
        assert len([x for x in tabs["evidence"] if x.endswith(" " + by_forecast)]) == 1, lang      # hb's row, no other
        assert tabs["health"].count(by_forecast) == 1, lang


def test_grades_say_it_beside_the_models_agreement(tmp_path):
    """In grades.json and near the top of its summary, for the models whose agreement a grade rests on."""
    from rapid_mmm import grading
    d = tmp_path / "business_f"
    d.mkdir()
    shutil.copy2(F / "weekly.csv", d / "weekly.csv")
    manifest = json.loads((F / "grading.json").read_text(encoding="utf-8"))
    manifest["models"] = {"hb_fit": manifest["models"]["hb_fit"], "robyn_fit": {
        **manifest["models"]["hb_fit"], "export": "robyn_fit"}}
    (d / "grading.json").write_text(json.dumps(manifest), encoding="utf-8")
    for folder in ("diagnosis", "configs", "hb_fit", "robyn_fit"):
        shutil.copytree(F / folder, d / folder, ignore=shutil.ignore_patterns("robyn_model"))
    path = d / "hb_fit" / "model_info.json"
    info = json.loads(path.read_text(encoding="utf-8"))

    def graded(weeks: list, **health) -> tuple[dict, str]:
        path.write_text(json.dumps({**_weeks(info, weeks), "health": {**info["health"], **health}}), encoding="utf-8")
        grading.grade_models(dataset=str(d), out_dir=str(tmp_path / "out"))
        return (json.loads((tmp_path / "out" / "grades.json").read_text(encoding="utf-8")),
                (tmp_path / "out" / "grades_summary.md").read_text(encoding="utf-8"))
    said = str(kept_note("robyn", {**THREE, "models": ["hb_fit"]}))
    grades, summary = graded(W)
    assert grades["weeks_note"] == said and summary.count(said) == 1 and summary.index(said) < summary.index("\n## ")
    grades, summary = graded(W, max_r_hat=3.0)                              # hb fails its health check: no grade rests on it
    assert "weeks_note" not in grades and "kept" not in summary


def test_grades_say_it_only_of_models_that_count_on_some_channel(f):
    """An analyst can leave a model out of a channel's agreement."""
    from rapid_mmm.grading import _weeks_note
    models, out = _models(f, hb=W, robyn=None), {ch: {"robyn": "A short trial run."} for ch in f["robyn"].channels}
    assert _weeks_note(models, ["hb", "robyn"], {**out, "tv": {}}) == {"weeks_note": kept_note("robyn", THREE)}
    assert _weeks_note(models, ["hb", "robyn"], out) == {}
    apart = {**out, "tv": {"hb": "A short trial run."}}                  # each counts, but never on the same channel
    assert _weeks_note(models, ["hb", "robyn"], apart) == {}
    models["pymc"] = _models(f, pymc=W[:1])["pymc"]                      # which stands beside Robyn on tv
    assert _weeks_note(models, ["hb", "pymc", "robyn"], apart) == {
        "weeks_note": kept_note("robyn", {**ONE, "models": ["pymc"]})}


# ---------------------------------------- PyMC-Marketing's record of its own weeks

EVENT = [["ab_calgary", "2024-07-01"]]
CONFIG = {"geo_column": "geo", "exclude_geo_weeks": W, "event_geo_weeks": EVENT}
NAMES = ["anomaly_on_toronto_20250804", "anomaly_on_toronto_20250811", "anomaly_on_toronto_20250818",
         "anomaly_ab_calgary_20240701"]
BOTH_LISTS = {"excluded_geo_weeks": W, "event_geo_weeks": EVENT}
NONE_LEFT = {"excluded_geo_weeks": [], "event_geo_weeks": []}


def _saved(**plan):
    """A saved PyMC-Marketing model, as far as its plan is read. Without
    ``plan``: one from before 0.10, or someone's own."""
    from types import SimpleNamespace

    from rapid_mmm import pymc_export as px
    attrs = {px.ATTR_PLAN: json.dumps(plan)} if plan else {}
    return SimpleNamespace(target_column="revenue", idata=SimpleNamespace(attrs=attrs))


@pytest.mark.parametrize("plan,weeks", [
    ({"anomaly_controls": NAMES, **BOTH_LISTS}, BOTH_LISTS),
    ({"anomaly_controls": []}, NONE_LEFT),                    # before 0.12.4, with nothing left out
    ({"anomaly_controls": NAMES}, None),                      # before 0.12.4: which of them are events isn't known
    ({}, None)])
def test_what_a_pymc_marketing_model_says_it_left_out(plan, weeks):
    from rapid_mmm import pymc_export as px
    assert px.own_weeks(_saved(**plan)) == weeks


@pytest.mark.parametrize("config,weeks", [
    (CONFIG, BOTH_LISTS), ({**CONFIG, "exclude_geo_weeks": W[::-1]}, {**BOTH_LISTS, "excluded_geo_weeks": W[::-1]}),
    ({**CONFIG, "exclude_geo_weeks": W[:2]}, None), ({**CONFIG, "event_geo_weeks": []}, None),
    ({**CONFIG, "exclude_geo_weeks": [*W, W[0]]}, None),              # a week listed twice since stops no export
    ({"geo_column": "geo"}, None)])
def test_an_older_models_weeks_come_from_the_config_it_was_fitted_with(config, weeks):
    """And from no other: a config changed since names other weeks."""
    from rapid_mmm import pymc_export as px
    mmm = _saved(anomaly_controls=NAMES, effect_prior="roi")
    px.recall_weeks(mmm, config)
    assert px.own_weeks(mmm) == weeks
    assert json.loads(mmm.idata.attrs[px.ATTR_PLAN])["effect_prior"] == "roi"


def test_a_models_own_record_is_never_replaced():
    from rapid_mmm import pymc_export as px
    mmm, nothing = _saved(anomaly_controls=NAMES, **BOTH_LISTS), _saved()
    px.recall_weeks(mmm, {**CONFIG, "exclude_geo_weeks": [*W, *EVENT], "event_geo_weeks": []})
    assert px.own_weeks(mmm) == BOTH_LISTS
    px.recall_weeks(nothing, CONFIG)                          # someone's own model has no plan to complete
    assert nothing.idata.attrs == {}


@pytest.mark.parametrize("given, own, weeks", [(True, True, BOTH_LISTS), (True, False, None), (False, True, None)])
def test_an_older_model_is_exported_with_its_weeks_when_its_config_is_given(tmp_path, monkeypatch, capsys,
                                                                            engine_free, given, own, weeks):  # noqa: F811
    """And only when that config still describes the model. Otherwise the command says that the export can't name them."""
    from rapid_mmm import pymc_export as px
    monkeypatch.setattr(px, "_is_its_config", lambda *a: own)
    config = project(tmp_path, "pymc", exclude_geo_weeks=W, event_geo_weeks=EVENT)
    stand_in, seen = px.extract, []
    monkeypatch.setattr(px, "load_model", lambda path: _saved(anomaly_controls=NAMES))
    monkeypatch.setattr(px, "extract", lambda mmm, **k: seen.append(px.own_weeks(mmm)) or stand_in(mmm, **k))
    (tmp_path / "m.nc").write_bytes(b"x")
    px.main_export(["--model", str(tmp_path / "m.nc"), "--out", str(tmp_path / "out"),
                    *(["--config", str(config)] if given else [])])
    assert seen == [weeks]
    said = capsys.readouterr().out
    assert ("doesn't say which weeks this model left out" in said) is (weeks is None)
    assert ("export again with --config and the config it was fitted with, unchanged." in said) is (weeks is None)


def test_only_an_export_that_cant_name_its_weeks_says_so():
    from rapid_mmm import pymc_export as px
    older = _saved(anomaly_controls=NAMES)
    assert "saved before 0.12.4" in px.unnamed_weeks(older, {"notes": {}}) and px.unnamed_weeks(older, {})
    assert px.unnamed_weeks(older, {"notes": {"plan_options": {"effect_prior": "default"}}})      # it says other things
    assert px.unnamed_weeks(older, {"notes": {"plan_options": BOTH_LISTS}}) == ""      # kept from the export it replaced
    for model in (_saved(anomaly_controls=NAMES, **BOTH_LISTS), _saved(anomaly_controls=[]), _saved()):
        assert px.unnamed_weeks(model, {"notes": {}}) == ""


@pytest.mark.parametrize("same_fit", [True, False])
def test_the_next_export_without_the_config_keeps_them(tmp_path, same_fit):
    """The saved model itself still doesn't say which weeks they are."""
    from rapid_mmm.export_common import carry_forward

    was = {**BOTH_LISTS, "effect_prior": "default"}

    def after(notes: dict) -> dict:
        (tmp_path / "model_info.json").write_text(json.dumps({"notes": notes}), encoding="utf-8")
        carry_forward(tmp_path, {"notes": {"plan_options": was}}, tmp_path / "m.nc", same_data=same_fit)
        return json.loads((tmp_path / "model_info.json").read_text(encoding="utf-8"))["notes"]
    assert after({"seed": 1}) == {"seed": 1, **({"plan_options": was} if same_fit else {})}
    for own in (NONE_LEFT, {"effect_prior": "roi"}):                                  # what it says itself comes first
        assert after({"plan_options": own}) == {"plan_options": {**was, **own} if same_fit else own}


def test_a_range_of_several_weeks_in_meridian_is_recorded_week_by_week():
    """A config masks one week at a time. A Meridian model of your own can hold
    a region back for longer, and up to either end of the data."""
    from datetime import date
    from types import SimpleNamespace as N

    from rapid_mmm import meridian_export as mx
    days = ["2025-08-04", "2025-08-11", "2025-08-18", "2025-08-25"]

    def masked(*ranges):
        held = [N(geos=["on_toronto", "ab_calgary"], date_ranges=[N(start_date=a, end_date=b) for a, b in ranges])]
        return mx.masked_geo_weeks_from_model(N(model_spec=N(holdout=N(spec=held)), input_data=N(time=N(values=days))))

    def both(*weeks):
        return [[g, d] for g in ("ab_calgary", "on_toronto") for d in weeks]
    assert masked((date(2025, 8, 11), date(2025, 8, 11))) == both(days[1])
    assert masked((days[0], days[2]), (days[2], days[2])) == both(*days[:3])
    assert masked((None, days[1])) == both(*days[:2]) and masked((days[2], None)) == both(*days[2:])


def test_the_fits_indicators_and_its_record_name_the_same_weeks():
    from rapid_mmm import pymc_export as px
    from rapid_mmm import regions
    frame = regions.read_frame(F / "weekly.csv", "geo", parse_dates=["date"])
    assert px.add_geo_week_indicators(frame, CONFIG)[1] == NAMES
    assert px.config_weeks(CONFIG) == BOTH_LISTS and px.config_weeks({}) == NONE_LEFT
