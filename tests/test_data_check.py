"""The data check before every fit: what stops one, what --skip-check gets
past, and where the reason given is shown."""

import json
import shutil
from pathlib import Path

import pytest

pytest.importorskip("pandas")

from rapid_mmm import arima_benchmark, data_check, hb_export, i18n, meridian_export, pymc_export, robyn_export
from rapid_mmm.diagnose import DataNotReady
from rapid_mmm.errors import UserValueError
from rapid_mmm.export_common import CARRY_FORWARD, carry_forward
from rapid_mmm.results import MMMResults
from weekly_files import F, as_csv, config, meridian_config, regional

DATES = sorted({r["date"] for r in regional()})
WHY = 'new brand: "Zé" & <b>40</b> weeks, -5% on tv ?'
COMMANDS = {"hb": hb_export.main_fit, "pymc": pymc_export.main_fit, "meridian": meridian_export.main_fit,
            "robyn": robyn_export.main_fit, "arima": arima_benchmark.main}


def short(rows):
    return [r for r in rows if r["date"] in DATES[:40]]


def no_spend(rows):
    return [{**r, "tv_spend": "0"} for r in rows]


def no_sales(rows):
    return [{**r, "revenue": "0"} if i in (3, 30, 300) else r for i, r in enumerate(rows)]


def negative(rows):
    return [{**r, "tv_spend": "-500"} if i == 39 else r for i, r in enumerate(rows)]


def project(folder, *damage, engine="hb") -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    rows = regional()
    for d in damage:
        rows = d(rows)
    (folder / "weekly.csv").write_text(as_csv(rows), encoding="utf-8")
    cfg = folder / "config.json"
    made = (meridian_config if engine == "meridian" else config)(folder / "weekly.csv", True)
    cfg.write_text(json.dumps(made), encoding="utf-8")
    return cfg


def plain(text) -> str:
    """French puts no-break spaces inside its quotation marks and before a colon."""
    return str(text).replace(chr(0xA0), " ").replace(chr(0x202F), " ")


def before(cfg, engine="pymc", **options):
    return data_check.before_fit(cfg, json.loads(cfg.read_text(encoding="utf-8")), extra=engine,
                                 command=f"rapid-mmm-fit-{engine}", **options)


PROBLEMS = {
    "short": (short, {"code": "history", "weeks": 40},
              "only 40 weeks of history, too few to tell the season from media",
              "seulement 40 semaines d'historique, trop peu pour distinguer la saison de l'effet des médias"),
    "no spend": (no_spend, {"code": "no_spend", "channels": ["tv"]}, "no spend in any week for tv",
                 "aucune dépense, quelle que soit la semaine, pour tv"),
    "no sales": (no_sales, {"code": "zero_outcome", "outcome": "revenue", "rows": 3}, "revenue of zero in 3 rows",
                 "chiffre d'affaires nul sur 3 lignes"),
}


def test_ready_data_goes_on_and_an_unused_reason_isnt_saved(tmp_path, capsys):
    cfg = project(tmp_path)
    assert before(cfg) is None and capsys.readouterr().out == ""
    assert before(cfg, skip="no need") is None
    assert capsys.readouterr().out == ("Note: --skip-check wasn't needed, since the check found nothing that stops a "
                                       "fit. The reason wasn't saved.\n")


@pytest.mark.parametrize("name", PROBLEMS)
def test_a_problem_that_can_be_skipped_stops_the_fit_and_a_reason_gets_past_it(tmp_path, capsys, name):
    damage, problem, english, french = PROBLEMS[name]
    cfg = project(tmp_path / "my data", damage)
    with pytest.raises(DataNotReady) as e:
        before(cfg)
    assert e.value.what.startswith("the data check found a problem, so the fit didn't start: ")
    assert e.value.why == "a model fitted on this data could give wrong returns."
    assert '--skip-check "<reason>"' in e.value.next_step and "rapid-mmm check " in e.value.next_step

    record = before(cfg, skip=f"  {WHY} ")
    assert record["reason"] == WHY and record["problems"] == [problem]
    said = capsys.readouterr().out
    assert said.startswith("Note: fitting although the data check found: ") and f'"{WHY}"' in said
    with i18n.use("en"):
        assert data_check.sentence(record, "hb") == (
            f"Data check: hb was fitted although the check found a problem in its data: {english}. "
            f'Reason given: "{WHY}". Read its results with caution.')
    with i18n.use("fr"):
        assert WHY in data_check.sentence(record, "hb")
        assert plain(data_check.sentence(record, "hb")) == (
            f"Contrôle des données : hb a été ajusté alors que le contrôle avait trouvé un problème dans ses données "
            f": {french}. Raison donnée : « {WHY} ». Lisez ses résultats avec prudence.")


def test_the_record_keeps_the_short_words_for_sales_of_zero(tmp_path):
    """The check's own sentence starts with "Bad values:" and names the rows."""
    assert before(project(tmp_path, no_sales), skip=WHY)["findings"] == ["revenue of zero in 3 rows."]


def test_two_problems_are_both_recorded(tmp_path):
    record = before(project(tmp_path, short, no_spend), skip=WHY)
    assert {p["code"] for p in record["problems"]} == {"history", "no_spend"}
    assert len(record["findings"]) == 2


@pytest.mark.parametrize("engine", ["hb", "meridian", "robyn"])
def test_a_channel_with_no_spend_stops_the_engines_that_cant_fit_one(tmp_path, engine):
    cfg = project(tmp_path, no_spend)
    for skip in (None, WHY):
        with pytest.raises(DataNotReady) as e:
            before(cfg, engine, skip=skip)
        assert "TV never spends" in e.value.what and e.value.next_step == "fix the data and run this again."


def test_an_outcome_of_zero_in_every_row_cant_be_skipped(tmp_path):
    with pytest.raises(DataNotReady) as e:
        before(project(tmp_path, lambda rows: [{**r, "revenue": "0"} for r in rows]), skip=WHY)
    assert e.value.next_step == "fix the data and run this again."


@pytest.mark.parametrize("damage", [short, no_sales])
def test_what_a_reason_gets_past_hb_can_then_read(tmp_path, damage):
    cfg = project(tmp_path, damage)
    assert before(cfg, "hb", skip=WHY)
    spec = hb_export.parse_hb_config(json.loads(cfg.read_text(encoding="utf-8")), tmp_path)
    hb_export.prepare(spec, hb_export.read_panel(spec))


@pytest.mark.parametrize("skip", [None, WHY])
def test_an_empty_population_stops_a_meridian_fit(tmp_path, skip):
    """No other check looks at that column."""
    cfg = project(tmp_path, lambda rows: [{**r, "people": "" if i == 7 else "1000"} for i, r in enumerate(rows)],
                  engine="meridian")
    made = json.loads(cfg.read_text(encoding="utf-8"))
    made["coord_to_columns"]["population"] = "people"
    cfg.write_text(json.dumps(made), encoding="utf-8")
    with pytest.raises(UserValueError, match="the people column has an empty cell .row 9"):
        before(cfg, "meridian", skip=skip)


def test_only_the_checks_that_can_stop_a_fit_run_before_one(tmp_path, monkeypatch):
    """Business E's 21 channels: sharing out what each explains took minutes."""
    monkeypatch.setattr("rapid_mmm.diagnose.diagnose", lambda *a, **k: pytest.fail("ran every check"))
    cfg = project(tmp_path)
    (tmp_path / "readiness.json").write_text("{bad", encoding="utf-8")      # its answers stop no fit
    assert before(cfg) is None


def test_the_benchmark_says_where_its_reason_is_kept(tmp_path, capsys):
    cfg = project(tmp_path, short)
    with pytest.raises(DataNotReady) as e:
        before(cfg, "arima")
    assert "The reason is saved with the benchmark." in e.value.next_step
    before(cfg, "arima", skip=WHY)
    assert "Your reason is saved with the benchmark: " in capsys.readouterr().out


@pytest.mark.parametrize("skip", [None, WHY])
def test_no_reason_gets_past_a_file_that_cant_be_read_right(tmp_path, skip):
    with pytest.raises(UserValueError, match="the tv_spend column has negative spend: -500 .row 41") as e:
        before(project(tmp_path / "one", negative), skip=skip)
    assert "--skip-check" not in str(e.value)
    with pytest.raises(DataNotReady) as e:                  # beside one that could be skipped
        before(project(tmp_path / "two", short, negative), skip=skip)
    assert "negative spend" in e.value.what and "40 weeks" in e.value.what
    assert e.value.next_step == "fix the data and run this again."


@pytest.mark.parametrize("text", ["", "   ", "x" * 201])
def test_a_reason_must_say_something(tmp_path, text):
    with pytest.raises(UserValueError) as e:
        before(project(tmp_path, short), skip=text)
    assert e.value.what == "--skip-check needs a reason of 1 to 200 characters."


def test_the_check_and_the_fit_must_read_one_file(tmp_path, monkeypatch):
    cfg = project(tmp_path / "configs")
    cfg.write_text(json.dumps(config("weekly.csv", True)), encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    before(cfg)                                             # only one is there
    (tmp_path / "weekly.csv").write_text(as_csv(short(regional())), encoding="utf-8")
    with pytest.raises(UserValueError, match="matches two different files"):
        before(cfg)


@pytest.mark.parametrize("engine", COMMANDS)
def test_a_config_with_no_data_file_is_told_so(tmp_path, monkeypatch, engine):
    monkeypatch.setattr("rapid_mmm.checkout.require_checkout", lambda *a: None)
    cfg = tmp_path / "config.json"
    cfg.write_text("{}", encoding="utf-8")
    with pytest.raises(UserValueError, match="config.json names no csv_path"):
        COMMANDS[engine](["--config", str(cfg), "--out", str(tmp_path / "out")])


@pytest.mark.parametrize("engine", COMMANDS)
@pytest.mark.parametrize("damage", [short, negative])
def test_every_fit_command_stops_before_the_fit(tmp_path, monkeypatch, engine, damage):
    cfg = project(tmp_path, damage, engine=engine)
    for module in (hb_export, pymc_export, meridian_export, robyn_export):
        monkeypatch.setattr(module, "pull_for_fit", lambda *a, **k: pytest.fail("went on to the fit"))
    monkeypatch.setattr(arima_benchmark, "run", lambda *a, **k: pytest.fail("went on to the fit"))
    monkeypatch.setattr("rapid_mmm.checkout.require_checkout", lambda *a: None)
    with pytest.raises(UserValueError if damage is negative else DataNotReady):
        COMMANDS[engine](["--config", str(cfg), "--out", str(tmp_path / "out")])
    assert not (tmp_path / "out").exists()


@pytest.mark.parametrize("engine", ["hb", "pymc", "meridian", "robyn"])
def test_every_fit_command_saves_the_reason_with_the_model(tmp_path, monkeypatch, engine):
    """The commands' own steps, with the fit and what follows it standing in."""
    module = {"hb": hb_export, "pymc": pymc_export, "meridian": meridian_export, "robyn": robyn_export}[engine]
    cfg, out = project(tmp_path, short, engine=engine), tmp_path / "out"

    def write(*a, **k):
        out.mkdir(exist_ok=True)
        (out / "model_info.json").write_text('{"engine": "x"}', encoding="utf-8")
    monkeypatch.setattr("rapid_mmm.checkout.require_checkout", lambda *a: None)
    monkeypatch.setattr(module, "fit", lambda *a, **k: ({}, {}, {"channel_names": []}) if engine == "robyn" else {})
    monkeypatch.setattr(module, "_write" if engine == "robyn" else "_export", write)
    for name in ("save_model", "stamp", "stamp_fingerprint", "stamp_spend_range", "stamp_carryover", "robyn_carryover",
                 "stamp_limit_notes", "limit_notes", "record_fit_identity", "register_export", "write_profile",
                 "record_run", "say", "write_prior_check", "_record_trial"):
        if hasattr(module, name):
            monkeypatch.setattr(module, name, lambda *a, **k: None)
    for name in ("record_fit_identity", "register_export", "say"):
        monkeypatch.setattr(f"rapid_mmm.export_common.{name}", lambda *a, **k: None)
    monkeypatch.setattr("rapid_mmm.priors.record_trial", lambda *a, **k: None)
    COMMANDS[engine](["--config", str(cfg), "--out", str(out), "--skip-check", WHY])
    info = json.loads((out / "model_info.json").read_text(encoding="utf-8"))
    assert info["data_check"]["reason"] == WHY and info["data_check"]["problems"] == [{"code": "history", "weeks": 40}]


# ------------------------------------------------------- what the reader sees

@pytest.fixture
def skipped(tmp_path):
    """Business F, its PyMC-Marketing model marked as fitted past the check."""
    root = tmp_path / "f"
    shutil.copytree(F, root)
    path = root / "pymc_fit" / "model_info.json"
    info = json.loads(path.read_text(encoding="utf-8"))
    info["data_check"] = {"reason": WHY, "findings": ["x"], "problems": [
        {"code": "history", "weeks": 40}, {"code": "no_spend", "channels": ["tv"]}]}
    path.write_text(json.dumps(info), encoding="utf-8")
    return root


def test_the_model_is_never_better_than_usable_with_caution(skipped):
    assert MMMResults.load(F / "pymc_fit").model_health()["verdict"] == "Healthy"
    h = MMMResults.load(skipped / "pymc_fit").model_health()
    assert h["verdict"] == "Usable with caution"
    assert h["status"] == "REVIEW" and WHY in h["status_summary"]           # it was PASS
    record = json.loads((skipped / "pymc_fit" / "model_info.json").read_text(encoding="utf-8"))
    passed = {"status": "PASS", "summary": "All passed.", "checks": []}
    assert data_check.with_check(record, passed)["status"] == "REVIEW"       # by itself, before the shared standard
    (check,) = [c for c in h["checks"] if c["name"] == "Data check"]
    assert check["status"] == "REVIEW" and WHY in check["message"]


@pytest.mark.parametrize("lang, start, tail", [
    ("en", "Data check: PyMC-Marketing was fitted although", f'Reason given: "{WHY}".'),
    ("fr", "Contrôle des données : PyMC-Marketing a été ajusté alors", f"Raison donnée : « {WHY} »."),
])
def test_the_report_and_the_dashboard_give_the_reason_as_typed(skipped, lang, start, tail):
    from rapid_mmm import dashboard
    from rapid_mmm.report import build_report
    from rapid_mmm.report.html import render_html

    report = build_report(skipped / "report_2026-12-23.json", lang=lang)
    (a17,) = [s for s in report.slides if s.kicker.startswith("A17")]
    (note,) = [n for n in a17.footnotes if plain(n).startswith(start)]
    assert tail in plain(note) and WHY in note and "PyMC-Marketing" in note
    assert "<b>40</b>" not in render_html(report)
    with i18n.use(lang):
        h = MMMResults.load(skipped / "pymc_fit").model_health()
        page = {"m": {"health": h}}
        dashboard.add_health_text(page, {"channels": {"tv": "TV"}, "models": {}})
    (said,) = [x for x in page["m"]["health_text"]["checks"] if WHY in x]
    assert "TV" in said and tail in plain(said)


def test_the_dashboard_names_the_channel_and_region_of_a_week_of_spend():
    from rapid_mmm import dashboard
    page = {"m": {"health": {"checks": [{"name": "Data check", "status": "REVIEW", "record": {"reason": WHY, "problems": [
        {"code": "spend_spike", "channels": ["tv"], "series": [["tv", "north_west"]]}]}}]}}}
    dashboard.add_health_text(page, {"channels": {"tv": "TV"}, "models": {}})
    assert "TV spend in North West, where one week is larger" in page["m"]["health_text"]["checks"][0]


def test_a_re_export_of_the_same_fit_keeps_the_record(tmp_path):
    assert "data_check" in CARRY_FORWARD
    out, model = tmp_path / "out", tmp_path / "model"
    out.mkdir(), model.mkdir()
    (out / "model_info.json").write_text("{}", encoding="utf-8")
    carry_forward(out, {"data_check": {"reason": WHY}}, model, same_data=True)
    assert json.loads((out / "model_info.json").read_text(encoding="utf-8"))["data_check"] == {"reason": WHY}


# ------------------------------------------------------------- the benchmark

@pytest.mark.parametrize("weeks, held", [(148, 13), (117, 13), (116, 8), (60, 8), (20, 8)])
def test_without_a_holdout_the_benchmark_leaves_out_its_own_weeks_and_says_so(tmp_path, weeks, held):
    path = tmp_path / "weekly.csv"
    path.write_text(as_csv([r for r in regional() if r["date"] in DATES[:weeks]]), encoding="utf-8")
    series = arima_benchmark.read_series(config(path, True))
    assert series["n_train"] == weeks - held
    assert series["holdout_note"] == (
        f"the config has no holdout, so the benchmark held out the last {held} weeks ({DATES[weeks - held]} to "
        f"{DATES[weeks - 1]}). It can only be compared with a model that held out the same weeks.")
    given = arima_benchmark.read_series({**config(path, True),
                                         "holdout": {"dates": [[DATES[weeks - 5], DATES[weeks - 1]]]}})
    assert given["n_train"] == weeks - 5 and not given["holdout_note"]
