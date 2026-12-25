"""`rapid-mmm check`, `health`, `report`, `dashboard` and `server`.

Each is the existing command or tool behind the one name: the same
functions do the work (`diagnose.diagnose`, `ModelSet.model_health`,
`report.build_report` and `render`, `dashboard.build`, `server.main`), and
the subcommand adds three-part usage errors and the end block.
"""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import pytest

from rapid_mmm import cli, commands, errors
from rapid_mmm.cli import wrappers

ROOT = Path(__file__).resolve().parents[1]
BUSINESS_C = ROOT / "data" / "business_c"
HB_CONFIG = BUSINESS_C / "configs" / "hb_before.json"


@pytest.fixture(autouse=True)
def _default_models(monkeypatch):
    monkeypatch.delenv("MMM_DATA_DIR", raising=False)
    monkeypatch.delenv("MMM_MODELS", raising=False)
    monkeypatch.delenv("MMM_EXPERIMENTS", raising=False)


def run(capsys, *argv) -> tuple[int, str, str]:
    """(exit status, stdout, stderr) of `rapid-mmm <argv>` through the guard
    the installed command uses."""
    old = sys.argv
    sys.argv = ["rapid-mmm", *(str(a) for a in argv)]
    try:
        code = commands.rapid_mmm() or 0
    except SystemExit as e:
        code = e.code or 0
    finally:
        sys.argv = old
    got = capsys.readouterr()
    return code, got.out, got.err


def three_parts(text: str) -> None:
    what, why, do = (text.index(label) for label in ("What happened:", "Why:", "What to do:"))
    assert what < why < do, text
    assert "Traceback" not in text


def made(out: str) -> dict[str, Path]:
    """The end block's "Made:" lines as label -> path."""
    lines = out[out.rindex("Made:"):out.rindex("Next:")].splitlines()[1:]
    return {label.strip(): Path(path) for label, path in (line.split(": ", 1) for line in lines
                                                           if not line.startswith("Left out"))}


def test_the_five_are_subcommands_with_the_extras_their_work_needs():
    assert {"check", "health", "report", "dashboard", "server"} <= set(cli.SUBCOMMANDS)
    extras = {name: cli.SUBCOMMANDS[name].extra for name in ("check", "health", "report", "dashboard", "server")}
    # The same extras as the commands they stand in for.
    assert extras == {"check": commands.COMMANDS["rapid-mmm-diagnose"][2],
                      "report": commands.COMMANDS["rapid-mmm-report"][2],
                      "dashboard": commands.COMMANDS["rapid-mmm-dashboard"][2],
                      "server": commands.COMMANDS["rapid-mmm-server"][2],
                      "health": None}


# ---------------------------------------------------------------- check

@pytest.fixture
def diagnose_extra():
    """The real data check needs the diagnose extra's packages."""
    pytest.importorskip("pandas")


def test_check_prints_the_data_checks_own_summary_and_makes_nothing(capsys, diagnose_extra):
    from rapid_mmm.diagnose import diagnose
    expected = diagnose(HB_CONFIG)
    code, out, _ = run(capsys, "check", HB_CONFIG)
    assert expected["verdict"] == "ready with caution"            # the fixture's verdict, as committed
    assert code == 0
    for line in expected["summary"]:
        assert line in out.splitlines()
    assert "Made: nothing: the check only reads (add --out FILE to keep every check's detail)" in out
    assert "Next:" in out


def test_check_out_keeps_every_check_as_the_old_command_wrote_it(capsys, tmp_path, diagnose_extra):
    from rapid_mmm.diagnose import diagnose
    out_file = tmp_path / "kept" / "diagnosis.json"
    out_file.parent.mkdir()
    code, out, _ = run(capsys, "check", HB_CONFIG, "--out", out_file)
    assert code == 0
    assert made(out) == {"Data check, every check": out_file.resolve()}
    raw = out_file.read_bytes()
    assert b"\r" not in raw
    assert raw.decode("utf-8") == json.dumps(diagnose(HB_CONFIG), indent=1, default=str) + "\n"


def test_check_is_not_ready_with_status_1_and_says_what_to_fix(capsys, monkeypatch, tmp_path):
    seen = {}

    def fake(config, **kwargs):
        seen.update(config=config, **kwargs)
        return {"verdict": "not ready",
                "summary": ["The data are not ready to model: 1 blocking finding(s) to fix first.",
                            "Week 2025-03-03 appears twice for geo north."]}
    monkeypatch.setattr(wrappers, "_diagnose", fake)
    monkeypatch.setattr(cli, "require_extra", lambda *a, **k: None)
    config = tmp_path / "c.json"
    config.write_text("{}", encoding="utf-8")
    code, out, _ = run(capsys, "check", config, "--currency", "EUR", "--experiments", tmp_path)
    assert code == 1
    assert "Week 2025-03-03 appears twice for geo north." in out
    assert "Next: fix the blocking finding" in out
    assert seen == {"config": str(config), "experiments": str(tmp_path), "currency": "EUR", "readiness": None}
    # The other two verdicts are status 0, each with its own next step.
    for verdict, start in (("ready", "Next: fit"), ("ready with caution", "Next: weigh the finding")):
        monkeypatch.setattr(wrappers, "_diagnose", lambda config, **k: {"verdict": verdict, "summary": ["s"]})
        code, out, _ = run(capsys, "check", config)
        assert code == 0 and start in out, (verdict, out)


def test_run_check_gives_the_checks_own_answer_and_prints_nothing(capsys, monkeypatch, tmp_path):
    """What a caller that isn't the command (the wizard) uses."""
    answer = {"verdict": "ready", "summary": ["s"]}
    asked = []
    monkeypatch.setattr(wrappers, "_diagnose", lambda config, **k: asked.append((config, k)) or answer)
    config = tmp_path / "c.json"
    config.write_text("{}", encoding="utf-8")
    choices = {"experiments": "e", "currency": "EUR", "readiness": "r.json"}
    assert wrappers.run_check(config, **choices) is answer
    assert asked == [(str(config), choices)]                 # every choice reaches the check
    with pytest.raises(errors.UserFileNotFoundError, match="couldn't find the config"):
        wrappers.run_check(tmp_path / "none.json")
    config.write_text(json.dumps({"csv_path": str(tmp_path / "gone.csv")}), encoding="utf-8")
    with pytest.raises(errors.UserFileNotFoundError, match="no longer there"):
        wrappers.run_check(config)
    assert capsys.readouterr() == ("", "")


def test_check_says_plainly_when_the_configs_data_file_is_gone(capsys, monkeypatch, tmp_path):
    """init writes the CSV's full path into every config; the file can move."""
    monkeypatch.setattr(cli, "require_extra", lambda *a, **k: None)
    monkeypatch.setattr(wrappers, "_diagnose", lambda *a, **k: pytest.fail("the check ran without its data"))
    gone = tmp_path / "moved away" / "weekly.csv"
    config = tmp_path / "hb.json"
    config.write_text(json.dumps({"csv_path": str(gone)}), encoding="utf-8")
    code, out, err = run(capsys, "check", config)
    text = out + err
    assert code == 1
    three_parts(text)
    assert "is no longer there" in text and str(gone) in text
    assert "rapid-mmm init" in text and "--force" in text and "csv_path" in text


def installed_business_c(tmp_path: Path) -> Path:
    """Business C's configs and weekly data laid out as the wheel ships them
    (rapid_mmm/sample_data/business_c/, pyproject's force-include), away from
    the checkout."""
    c = tmp_path / "site-packages" / "rapid_mmm" / "sample_data" / "business_c"
    (c / "configs").mkdir(parents=True)
    shutil.copy2(BUSINESS_C / "weekly.csv", c / "weekly.csv")
    for name in ("pymc_before", "robyn_before", "meridian_before"):
        shutil.copy2(BUSINESS_C / "configs" / f"{name}.json", c / "configs" / f"{name}.json")
    return c


@pytest.mark.parametrize("name", ["pymc_before", "robyn_before"])
def test_check_reads_business_cs_bundled_configs_from_an_installed_package(
        capsys, monkeypatch, tmp_path, diagnose_extra, name):
    """Their csv_path was a checkout path (data/business_c/weekly.csv), found
    only from the repository root; now it is relative to the config, as the
    diagnosis config's is."""
    c = installed_business_c(tmp_path)
    elsewhere = tmp_path / "somewhere else"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)
    code, out, err = run(capsys, "check", c / "configs" / f"{name}.json")
    assert "is no longer there" not in out + err
    assert code == 0 and "The data can be modelled with caution" in out, out + err


def test_check_on_business_cs_meridian_config_names_the_file_meridian_read(capsys, monkeypatch, tmp_path,
                                                                           diagnose_extra):
    """Meridian read meridian_weekly.csv, weekly.csv with population = 1 added,
    which is rebuilt rather than shipped: the check says it isn't there, where
    the config's own folder puts it, in three parts."""
    c = installed_business_c(tmp_path)
    monkeypatch.chdir(tmp_path)
    code, out, err = run(capsys, "check", c / "configs" / "meridian_before.json")
    assert code == 1
    three_parts(out + err)
    assert "is no longer there" in out + err and str(c / "meridian_weekly.csv") in out + err


def test_check_on_a_config_that_isnt_there(capsys, monkeypatch, tmp_path):
    monkeypatch.setattr(cli, "require_extra", lambda *a, **k: None)
    code, out, err = run(capsys, "check", tmp_path / "nothing.json")
    assert code == 1
    three_parts(out + err)
    assert "nothing.json" in out + err


def test_check_without_its_extra_gives_the_install_command(capsys, monkeypatch):
    def missing(extra, for_what):
        raise errors.missing_extra(extra, for_what)
    monkeypatch.setattr(cli, "require_extra", missing)
    code, out, err = run(capsys, "check", HB_CONFIG)
    assert code == 1
    three_parts(out + err)
    assert errors.install_command("diagnose") in out + err


# ---------------------------------------------------------------- health

def test_health_lists_every_loaded_model_with_the_tools_own_verdict(capsys):
    from rapid_mmm.models import ModelSet
    models = ModelSet.from_env({})
    code, out, _ = run(capsys, "health")
    assert code == 0
    assert len(models.names) == 3                 # the default sample, business F
    assert "meridian_fit: Usable with caution" in out.splitlines()
    for name in models.names:
        health = models.model_health(name)
        assert f"{name}: {health['verdict']}" in out.splitlines()
        for warning in health["warnings"]:
            assert warning in out
    assert "Made: nothing: health only reads" in out
    assert "Next:" in out


def test_health_for_one_model_shows_each_check_with_its_status(capsys):
    from rapid_mmm.models import ModelSet
    models = ModelSet.from_env({})
    name = models.names[-1]
    health = models.model_health(name)
    code, out, _ = run(capsys, "health", name)
    assert code == 0
    assert f"{name}: {health['verdict']}" in out.splitlines()
    assert health["explanation"] in out
    assert health["checks"], "the fixture has no checks to show"
    for check in health["checks"]:
        assert f"{check['status']}  {check['name']}: {check['message']}" in out
    others = [n for n in models.names if n != name]
    assert not any(line.startswith(f"{n}: ") for n in others for line in out.splitlines())


def test_health_reads_the_models_it_is_pointed_at(capsys, tmp_path):
    folder = tmp_path / "only hb"
    shutil.copytree(BUSINESS_C / "hb_before", folder)
    code, out, _ = run(capsys, "health", "--models", folder)
    assert code == 0
    verdict_lines = [line for line in out.splitlines() if not line.startswith(" ") and ": " in line
                     and line.split(": ", 1)[1] in ("Healthy", "Usable with caution", "Not reliable", "Unknown")]
    assert len(verdict_lines) == 1, out
    assert "meridian: " not in out


def test_health_for_an_unknown_model_names_the_loaded_ones(capsys):
    code, out, err = run(capsys, "health", "nope")
    assert code == 1
    three_parts(out + err)
    assert "'nope'" in out + err and "hb_fit, pymc_fit, meridian_fit" in out + err


# ---------------------------------------------------------------- report

@pytest.fixture
def fake_report(monkeypatch, tmp_path):
    """The report's two functions, replaced: these tests are about the
    subcommand, and the report has its own tests."""
    calls = {}

    class Rep:
        notes = ["one model left out of the cross-check"]

    def build_report(run_file, lang=None):
        calls["run"] = run_file
        if lang:
            calls["lang"] = lang
        return Rep()

    def render(rep, out, formats, stem):
        calls.update(out=out, formats=formats, stem=stem)
        Path(out).mkdir(parents=True, exist_ok=True)
        written = {f: Path(out) / f"{stem}.{f}" for f in formats}
        written["json"] = Path(out) / f"{stem}.json"
        for p in written.values():
            p.write_text("x", encoding="utf-8")
        return written
    monkeypatch.setattr(wrappers, "_report", lambda: (build_report, render))
    monkeypatch.setattr(cli, "require_extra", lambda *a, **k: None)
    return calls


def test_report_builds_from_the_run_file_and_says_where_each_file_is(capsys, fake_report, tmp_path):
    run_file = tmp_path / "report.json"
    run_file.write_text("{}", encoding="utf-8")
    out_dir = tmp_path / "my report"
    code, out, _ = run(capsys, "report", run_file, "--out", out_dir, "--formats", "html, pdf", "--stem", "q4")
    assert code == 0
    assert fake_report == {"run": run_file, "out": out_dir, "formats": ("html", "pdf"), "stem": "q4"}
    assert made(out) == {"Report (html)": (out_dir / "q4.html").resolve(),
                         "Report (pdf)": (out_dir / "q4.pdf").resolve(),
                         "Slide model (json)": (out_dir / "q4.json").resolve()}
    assert "Note: one model left out of the cross-check" in out
    assert "Next: open" in out and "q4.html" in out[out.rindex("Next:"):]


def test_report_defaults_match_the_old_command(capsys, fake_report, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    run_file = tmp_path / "report.json"
    run_file.write_text("{}", encoding="utf-8")
    assert run(capsys, "report", "--run", run_file)[0] == 0          # --run, as the dashboard spells it
    assert fake_report == {"run": run_file, "out": Path("results/report"),
                           "formats": ("html", "pdf", "pptx"), "stem": "report"}


@pytest.mark.parametrize("argv, said", [
    ((), "no run file was given"),
    (("a.json", "--run", "b.json"), "two run files were given"),
    (("{missing}",), "isn't there"),
    (("{run}", "--formats", "html,docx"), "docx"),
])
def test_report_refusals_have_three_parts(capsys, fake_report, tmp_path, argv, said):
    run_file = tmp_path / "report.json"
    run_file.write_text("{}", encoding="utf-8")
    argv = [a.format(run=run_file, missing=tmp_path / "none.json") for a in argv]
    code, out, err = run(capsys, "report", *argv)
    assert code == 1
    three_parts(out + err)
    assert said in out + err
    assert "run" not in fake_report                                   # nothing was built


@pytest.mark.parametrize("stem", ["../elsewhere/report", "..\\elsewhere\\report", "sub/report",
                                  "..", ".", "", "  "])
def test_a_stem_that_isnt_a_plain_file_name_is_refused(capsys, fake_report, tmp_path, stem):
    """--stem ../../x used to end in "rapid-mmm couldn't find ...x.json": it
    was writing, not looking, and a stem with a folder leaves --out."""
    run_file = tmp_path / "report.json"
    run_file.write_text("{}", encoding="utf-8")
    code, out, err = run(capsys, "report", run_file, "--out", tmp_path / "out", f"--stem={stem}")
    assert code == 1
    three_parts(out + err)
    assert "--stem" in out + err and "--out" in out + err              # where the folder goes instead
    assert "run" not in fake_report and not (tmp_path / "out").exists()  # nothing built or written


def test_a_stem_with_dots_or_spaces_in_the_name_is_fine(capsys, fake_report, tmp_path):
    run_file = tmp_path / "report.json"
    run_file.write_text("{}", encoding="utf-8")
    assert run(capsys, "report", run_file, "--out", tmp_path / "out", "--stem", "q4 2026 v1.2")[0] == 0
    assert fake_report["stem"] == "q4 2026 v1.2"


def test_report_passes_the_language(capsys, fake_report, tmp_path):
    run_file = tmp_path / "report.json"
    run_file.write_text("{}", encoding="utf-8")
    assert run(capsys, "report", run_file, "--out", tmp_path / "out", "--lang", "fr")[0] == 0
    assert fake_report["lang"] == "fr"


def test_the_missing_run_file_hint_points_at_a_file_the_sample_really_has(capsys, fake_report, tmp_path):
    """The hint first said "report.json is beside them"; the packaged sample
    has a dated run file that its workspace.json names."""
    from rapid_mmm.models import DEFAULT_DATA_DIR
    _, out, err = run(capsys, "report", tmp_path / "none.json")
    assert "workspace.json" in out + err and "report_run" in out + err
    workspace = json.loads((DEFAULT_DATA_DIR / "workspace.json").read_text(encoding="utf-8"))
    assert (DEFAULT_DATA_DIR / workspace["report_run"]).is_file()


def test_report_without_its_extra_gives_the_install_command(capsys, monkeypatch, tmp_path):
    def missing(extra, for_what):
        raise errors.missing_extra(extra, for_what)
    monkeypatch.setattr(cli, "require_extra", missing)
    code, out, err = run(capsys, "report", tmp_path / "report.json")
    assert code == 1
    three_parts(out + err)
    assert errors.install_command("report") in out + err


# ---------------------------------------------------------------- dashboard

def test_dashboard_passes_its_arguments_to_the_builder(capsys, monkeypatch, tmp_path):
    seen = {}

    def build(source, out_dir, title, datasets, run=None, links=None, lang=None, langs=None):
        seen.update(source=source, out_dir=out_dir, title=title, datasets=datasets, run=run, links=links,
                    lang=lang, langs=langs)
        page = Path(out_dir) / "index.html"
        page.parent.mkdir(parents=True, exist_ok=True)
        page.write_text("<html>", encoding="utf-8")
        return page
    monkeypatch.setattr(wrappers, "_dashboard", lambda: build)
    out_dir = tmp_path / "site here"
    code, out, _ = run(capsys, "dashboard", "--models", "a=b", "--out", out_dir, "--title", "T",
                       "--link", "Business E", "business-e/", "--lang", "fr", "--langs", "en", "fr")
    assert code == 0
    assert seen == {"source": "a=b", "out_dir": str(out_dir), "title": "T", "datasets": None,
                    "run": None, "links": [("Business E", "business-e/")], "lang": "fr", "langs": ["en", "fr"]}
    assert made(out) == {"Dashboard": (out_dir / "index.html").resolve()}
    assert "Next: open" in out
    # Defaults, and datasets as triples.
    monkeypatch.chdir(tmp_path)
    run(capsys, "dashboard", "--dataset", "c", "Business C", "x", "--dataset", "d", "Business D", "y")
    # No title given: the builder writes its own, in the page's language.
    assert seen == {"source": None, "out_dir": "site", "title": None,
                    "datasets": [("c", "Business C", "x"), ("d", "Business D", "y")], "run": None, "links": None,
                    "lang": None, "langs": None}


def test_dashboard_takes_one_source_of_models(capsys, monkeypatch):
    monkeypatch.setattr(wrappers, "_dashboard", lambda: pytest.fail("the page was built"))
    code, out, err = run(capsys, "dashboard", "--models", "a=b", "--run", "report.json")
    assert code == 1
    three_parts(out + err)
    assert "more than one of --models, --dataset and --run" in out + err


def test_dashboard_builds_the_real_page_from_the_sample(capsys, tmp_path):
    out_dir = tmp_path / "site"
    code, out, _ = run(capsys, "dashboard", "--out", out_dir)
    assert code == 0
    page = made(out)["Dashboard"]
    assert page == (out_dir / "index.html").resolve() and page.is_file()
    assert page.read_text(encoding="utf-8").lstrip().lower().startswith("<!doctype html")


# ---------------------------------------------------------------- server

def test_server_starts_the_server_and_prints_nothing_on_stdout(capsys, monkeypatch):
    """stdout is the protocol's channel: a line of ours there would break
    the app's connection."""
    started = []
    monkeypatch.setattr(wrappers, "_serve", lambda: started.append(True))
    code, out, err = run(capsys, "server")
    assert code == 0
    assert started == [True]
    assert out == ""
    three_parts(err)                                   # its one message, on standard error
    assert "rapid-mmm connect" in err and "Ctrl+C" in err


def test_server_takes_no_arguments(capsys, monkeypatch):
    monkeypatch.setattr(wrappers, "_serve", lambda: pytest.fail("the server started"))
    code, out, err = run(capsys, "server", "--port", "8000")
    assert code == 1
    three_parts(out + err)


def test_the_old_commands_are_still_installed():
    """The subcommands are added beside them, not in their place."""
    import tomllib
    scripts = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["scripts"]
    for old in ("rapid-mmm-diagnose", "rapid-mmm-report", "rapid-mmm-dashboard", "rapid-mmm-server"):
        assert old in commands.COMMANDS and old in scripts
