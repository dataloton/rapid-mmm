"""`rapid-mmm` (the one command) and `rapid-mmm doctor`.

doctor says what is installed, what this Python and CPU can't run, where
rapid-mmm keeps its files, and the exact command for each gap. It never
stops on a gap: a broken model folder is reported, with its three-part
message, and the exit status is 1.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

from rapid_mmm import __version__, cli, commands, errors
from rapid_mmm.cli import doctor

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def _default_models(monkeypatch):
    monkeypatch.delenv("MMM_DATA_DIR", raising=False)
    monkeypatch.delenv("MMM_MODELS", raising=False)
    monkeypatch.delenv("MMM_EXPERIMENTS", raising=False)


REAL_R_CHECK = doctor._r_for_robyn      # the fixture below replaces it in every test
REAL_IMPORT_CHECK = doctor._import_error   # likewise


@pytest.fixture(autouse=True)
def _no_r(monkeypatch):
    """doctor asks R for Robyn's version, which takes seconds: these tests
    say R isn't there, except the one that tests that line."""
    monkeypatch.setattr(doctor, "_r_for_robyn", lambda: {"rscript": None, "fix": "install R"})


@pytest.fixture(autouse=True)
def _no_engine_imports(monkeypatch):
    """doctor imports an installed engine in a child process, which takes
    seconds: these tests say every import works, except the ones that test it."""
    monkeypatch.setattr(doctor, "_import_error", lambda module, timeout: None)


def run(capsys, *argv) -> tuple[int, str]:
    """(exit status, everything printed) of `rapid-mmm <argv>` through the
    same guard the installed command uses."""
    old = sys.argv
    sys.argv = ["rapid-mmm", *argv]
    try:
        code = commands.rapid_mmm() or 0      # the installed command passes this to sys.exit
    except SystemExit as e:
        code = e.code or 0
    finally:
        sys.argv = old
    got = capsys.readouterr()
    return code, got.out + got.err


# ---------------------------------------------------------------- the one command

def test_the_command_is_installed_through_the_error_boundary():
    scripts = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["scripts"]
    assert scripts["rapid-mmm"] == "rapid_mmm.commands:rapid_mmm"
    assert commands.COMMANDS["rapid-mmm"][:2] == ("cli", "main")


def test_alone_it_prints_the_start_line_and_every_subcommand(capsys):
    code, out = run(capsys)
    assert code == 0
    assert "New here? Run: rapid-mmm start" in out
    for name in cli.SUBCOMMANDS:
        assert f"rapid-mmm {name}" in out
    assert run(capsys, "--help")[1] == out


def test_version(capsys):
    assert run(capsys, "--version") == (0, f"rapid-mmm {__version__}\n")


def test_an_unknown_subcommand_gets_three_parts_and_no_traceback(capsys):
    code, out = run(capsys, "docter")
    assert code == 1
    assert "What happened:" in out and "Why:" in out and "What to do:" in out
    assert "docter" in out and "rapid-mmm doctor" in out      # the nearest name is offered
    assert "Traceback" not in out


@pytest.mark.parametrize("name", sorted(cli.SUBCOMMANDS))
def test_every_subcommand_answers_help_with_an_example_and_a_docs_link(capsys, name):
    code, out = run(capsys, name, "--help")
    assert code == 0, out
    assert f"rapid-mmm {name}" in out
    assert "Example:" in out
    # The docs line, compared for equality: this command's section of the commands page.
    docs = [line.strip() for line in out.splitlines() if line.strip().startswith("Docs:")]
    assert docs == [f"Docs: https://github.com/dataloton/rapid-mmm/blob/main/docs/commands.md#{name}"]
    extra = cli.SUBCOMMANDS[name].extra
    if extra:
        assert f"[{extra}]" in out                  # the extra it needs is named


def test_a_bad_flag_gets_three_parts(capsys):
    code, out = run(capsys, "doctor", "--nope")
    assert code == 1
    assert "What happened:" in out and "--nope" in out and "rapid-mmm doctor --help" in out
    assert "Traceback" not in out


# ---------------------------------------------------------------- doctor

def test_doctor_reports_the_basics_and_ends_with_a_next_step(capsys):
    code, out = run(capsys, "doctor")
    assert code == 0, out
    assert f"rapid-mmm {__version__}" in out
    assert "Python {}.{}".format(*sys.version_info[:2]) in out
    assert sys.executable in out
    assert str(errors.user_data_dir()) in out
    assert "Experiment registry:" in out
    from rapid_mmm import models
    n = len(models.read_models_json(models.DEFAULT_DATA_DIR / "models.json"))
    assert "the bundled sample" in out and f"{n} models load" in out
    lines = out.strip().splitlines()
    assert any(line.startswith("Made:") for line in lines)
    assert lines[-1].startswith("Next:")


def test_with_nothing_to_fix_it_points_to_the_sample(capsys, monkeypatch):
    """Not to `rapid-mmm start`, which opens the setup wizard the first time."""
    monkeypatch.setattr(doctor, "render", lambda facts: ("the findings", []))
    assert run(capsys, "doctor")[1].strip().endswith(": rapid-mmm sample")


def test_doctor_names_the_install_route(capsys, tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "prefix", str(tmp_path))
    (tmp_path / "uv-receipt.toml").write_text(
        '[tool]\nrequirements = [{ name = "rapid-mmm" }]\n', encoding="utf-8")
    assert "uv tool" in run(capsys, "doctor")[1]


def fake_extras(monkeypatch, installed=(), unavailable=None):
    """Every extra has metadata; `installed` are ready; `unavailable` maps an
    extra to the three-part reason it can't run here."""
    monkeypatch.setattr(errors, "_extra_requirements", lambda extra: [(f"pkg-{extra}", "")])
    monkeypatch.setattr(errors, "installed_extras", lambda: list(installed))
    monkeypatch.setattr(errors, "engines_this_python_cant_run", lambda: dict(unavailable or {}))
    monkeypatch.setattr(errors, "extra_available_here", lambda extra: True)


def test_a_missing_extra_comes_with_its_exact_install_command(capsys, monkeypatch):
    fake_extras(monkeypatch, installed=["diagnose"])
    code, out = run(capsys, "doctor")
    assert code == 0
    assert errors.install_command("report") in out
    assert errors.install_command("hb") in out
    assert errors.install_command("diagnose") not in out     # installed: nothing to fix
    states = {e["extra"]: e["state"] for e in doctor.gather()["extras"]}
    assert states["diagnose"] == "ready" and states["report"] == "missing"


@pytest.mark.parametrize("installed", [True, False])
def test_the_no_media_forecast_is_listed_apart_from_the_engines(capsys, monkeypatch, installed):
    """It has no media effects to agree with, so counting it as a second
    engine would hide the warning that one engine can't be checked."""
    fake_extras(monkeypatch, installed=["hb", *(["arima"] if installed else [])])
    code, out = run(capsys, "doctor")
    assert code == 0
    engines, others = out.split("\nOther extras\n")
    others = others.split("\nModels\n")[0]
    purpose = "the no-media (ARIMA) forecast that models are compared with [arima]"
    (line,) = [x for x in others.splitlines() if purpose in x]
    assert ("ready" in line) == installed and (errors.install_command("arima") in others) == (not installed)
    assert "[arima]" not in engines
    assert "Warning: 1 engine is ready." in out


def test_an_engine_this_computer_cant_run_says_why_and_what_to_do(capsys, monkeypatch):
    reason = errors.no_avx2("the meridian engine").message
    fake_extras(monkeypatch, installed=["meridian"], unavailable={"meridian": reason})
    code, out = run(capsys, "doctor")
    assert code == 0
    assert "can't run here" in out
    assert "AVX2" in out and "Colab" in out            # the why and the way round it
    assert errors.install_command("meridian") not in out   # installing again wouldn't help
    states = {e["extra"]: e["state"] for e in doctor.gather()["extras"]}
    assert states["meridian"] == "unavailable"


COMPUTE_ECDF = ("ImportError: cannot import name 'compute_ecdf' from 'arviz_stats.ecdf_utils' "
                "(C:\\env\\Lib\\site-packages\\arviz_stats\\ecdf_utils.py)")


def test_pymc_marketing_broken_by_arviz_14_names_the_cause_and_the_fix(capsys, monkeypatch):
    # PyMC-Marketing 1.6 imports compute_ecdf, which ArviZ 1.4 moved (2026-12-21).
    fake_extras(monkeypatch, installed=["pymc"])
    monkeypatch.setattr(doctor, "_import_error", lambda module, timeout: COMPUTE_ECDF
                        if module == "pymc_marketing" else None)
    code, out = run(capsys, "doctor")
    assert code == 0                                   # an engine never stops the core
    assert "PyMC-Marketing [pymc]: installed, but it doesn't import" in out
    assert "PyMC-Marketing [pymc]: ready" not in out
    assert "ArviZ 1.4" in out and "compute_ecdf" in out
    fix = f"reinstall it, which brings arviz<1.4: {errors.install_command('pymc')}"
    assert fix in [line.strip() for line in out.splitlines()]
    assert any(line.strip().endswith(fix) for line in out.splitlines()
               if line.strip()[:1].isdigit())          # and it is in the numbered fixes
    states = {e["extra"]: e["state"] for e in doctor.gather()["extras"]}
    assert states["pymc"] == "broken"


@pytest.mark.parametrize("platform", ["win32", "linux", "darwin"])
def test_a_pymc_marketing_import_that_takes_too_long_is_not_checked(capsys, monkeypatch, platform):
    monkeypatch.setattr(errors, "this_platform", lambda: platform)
    fake_extras(monkeypatch, installed=["pymc"])
    monkeypatch.setattr(doctor, "_import_error", REAL_IMPORT_CHECK)
    real_run = subprocess.run
    asked = {}

    def slow(command, **kwargs):
        if len(command) >= 3 and list(command[:2]) == [sys.executable, "-c"] and "import pymc_marketing" in command[2]:
            asked["timeout"] = kwargs.get("timeout")
            raise subprocess.TimeoutExpired(command, kwargs.get("timeout"))
        return real_run(command, **kwargs)
    monkeypatch.setattr(doctor.subprocess, "run", slow)
    code, out = run(capsys, "doctor")
    assert code == 0
    assert asked["timeout"] == 120         # a first import took 47 s on a laptop
    assert "importing pymc_marketing took more than 120 seconds, so doctor stopped waiting" in out
    lines = [line.strip() for line in out.splitlines()]
    assert lines.index("Checking PyMC-Marketing…") < lines.index("Engines (each fits models; reading models needs none of them)")
    assert "PyMC-Marketing [pymc]: installed, but couldn't check that it imports" in out
    by_hand = f"run the import by hand to see whether it works: {errors.program(sys.executable)} -c \"import pymc_marketing\""
    assert by_hand in lines
    assert "doesn't import" not in out and "PyMC-Marketing [pymc]: ready" not in out
    states = {e["extra"]: e["state"] for e in doctor.gather()["extras"]}
    assert states["pymc"] == "unchecked"


@pytest.mark.parametrize("engine", doctor.ENGINES)
def test_engine_check_tries_any_engines_import_with_the_wait_it_is_given(monkeypatch, engine):
    """rapid-mmm setup's check. doctor itself imports only PyMC-Marketing."""
    fake_extras(monkeypatch, installed=doctor.ENGINES)
    tried = []
    monkeypatch.setattr(doctor, "_import_error", lambda module, timeout: tried.append((module, timeout)))
    row = doctor.engine_check(engine, 300)
    assert tried == [(doctor.ENGINE_IMPORTS[engine], 300)]
    assert (row["extra"], row["state"], row["version"]) == (engine, "ready", __version__)
    tried.clear()
    doctor.gather()
    assert tried == [("pymc_marketing", doctor.IMPORT_TIMEOUT)]


HELD = ('if it stops with "Access is denied" or "being used by another process", the AI app\'s '
        "rapid-mmm server is holding the files: quit the app, wait 5 seconds, then run")


def upgrade_lines(capsys, monkeypatch, platform: str, mode: str) -> list[str]:
    """doctor's upgrade command and the lines after it, up to the next section."""
    monkeypatch.setattr(errors, "this_platform", lambda: platform)
    monkeypatch.setattr(errors, "install_mode", lambda: mode)
    lines = [line.strip() for line in run(capsys, "doctor")[1].splitlines()]
    start = lines.index(f"to upgrade: {doctor._upgrade_command(mode)}")
    return lines[start:lines.index("", start)]


def test_a_blocked_uv_tool_upgrade_is_repaired_with_reinstall(capsys, monkeypatch):
    """Measured with uv 0.13.15 on Windows (2026-12-22): after a blocked
    install a plain retry exits 0 and the server still doesn't import."""
    assert upgrade_lines(capsys, monkeypatch, "win32", "uv-tool") == [
        "to upgrade: uv tool upgrade rapid-mmm",
        f"{HELD}: uv tool upgrade --reinstall rapid-mmm",
        "without --reinstall, uv can report success while the install stays broken"]


@pytest.mark.parametrize("mode", ["pip", "pipx", "uv"])
def test_a_blocked_upgrade_by_another_route_is_run_again(capsys, monkeypatch, mode):
    lines = upgrade_lines(capsys, monkeypatch, "win32", mode)
    assert lines[1:] == [f"{HELD} it again"]


@pytest.mark.parametrize("platform", ["darwin", "linux"])
@pytest.mark.parametrize("mode", ["uv-tool", "pip"])
def test_the_held_files_advice_is_for_windows_only(capsys, monkeypatch, platform, mode):
    assert len(upgrade_lines(capsys, monkeypatch, platform, mode)) == 1


def test_without_installed_metadata_doctor_looks_for_the_packages(monkeypatch):
    """A checkout on the Python path has no metadata: the extras are read
    from whether their packages can be found, never reported as all missing."""
    monkeypatch.setattr(errors, "_extra_requirements", lambda extra: [])
    monkeypatch.setattr(errors, "engines_this_python_cant_run", lambda: {})
    monkeypatch.setattr(doctor, "_found", lambda module: module in ("numpy", "pandas"))
    states = {e["extra"]: e["state"] for e in doctor.gather()["extras"]}
    assert states["diagnose"] == "ready"
    assert states["report"] == "missing"


def test_a_broken_model_folder_is_reported_not_raised(capsys, tmp_path, monkeypatch):
    monkeypatch.setenv("MMM_DATA_DIR", str(tmp_path))          # holds no model
    code, out = run(capsys, "doctor")
    assert code == 1
    assert "What happened:" in out and str(tmp_path) in out and "What to do:" in out
    assert "Traceback" not in out
    assert out.strip().splitlines()[-1].startswith("Next:")


def test_a_command_off_the_path_gets_its_full_path_and_the_fix(capsys, tmp_path, monkeypatch):
    exe = tmp_path / ("rapid-mmm.exe" if sys.platform == "win32" else "rapid-mmm")
    exe.write_bytes(b"")
    monkeypatch.setattr(doctor, "_scripts_dir", lambda: tmp_path)
    monkeypatch.setattr(doctor.shutil, "which", lambda name: None)
    out = run(capsys, "doctor")[1]
    assert str(exe) in out and "not on PATH" in out
    monkeypatch.setattr(doctor.shutil, "which", lambda name: str(exe))
    assert "not on PATH" not in run(capsys, "doctor")[1]


def _command_on_path(monkeypatch, tmp_path, own: bytes, first_on_path: bytes) -> str:
    """This install's command in one folder, and the file PATH finds first in another."""
    name = "rapid-mmm.exe" if sys.platform == "win32" else "rapid-mmm"
    scripts, elsewhere = tmp_path / "scripts", tmp_path / "bin"
    scripts.mkdir()
    elsewhere.mkdir()
    (scripts / name).write_bytes(own)
    (elsewhere / name).write_bytes(first_on_path)
    monkeypatch.setattr(doctor, "_scripts_dir", lambda: scripts)
    monkeypatch.setattr(doctor.shutil, "which", lambda command: str(elsewhere / name))
    return str(elsewhere / name)


def test_uvs_copy_of_this_installs_command_is_not_another_copy(capsys, tmp_path, monkeypatch):
    # uv copies a tool's commands into its bin folder on Windows (it links them
    # on Linux and macOS). The copy starts the same Python, so it is this install.
    launcher = b"MZ launcher that starts this install's python"
    _command_on_path(monkeypatch, tmp_path, launcher, launcher)
    out = run(capsys, "doctor")[1]
    assert "(on PATH)" in out
    assert "another copy" not in out


def test_a_different_install_first_on_path_is_still_named(capsys, tmp_path, monkeypatch):
    # the same size, so only the bytes tell them apart
    other = _command_on_path(monkeypatch, tmp_path, b"MZ launcher for python A",
                             b"MZ launcher for python B")
    out = run(capsys, "doctor")[1]
    assert f"note: typing rapid-mmm runs another copy first, {other}" in out


def test_the_r_path_is_printed_with_one_kind_of_separator(monkeypatch):
    from rapid_mmm import robyn_export
    mixed = "C:/Program Files/R\\R-4.6.2\\bin\\Rscript.exe"         # as the Windows lookup returns it
    monkeypatch.setattr(robyn_export, "find_rscript", lambda explicit=None: mixed)
    ran = []

    def fake_run(command, **kwargs):
        ran.append(command[0])
        return subprocess.CompletedProcess(command, 0, stdout="3.12.1", stderr="")
    monkeypatch.setattr(doctor.subprocess, "run", fake_run)
    got = REAL_R_CHECK()
    assert got["robyn"] == "3.12.1"
    assert got["rscript"] == os.path.normpath(mixed)
    assert ran == [mixed]                                            # R is still started by the path found
    if sys.platform == "win32":
        assert "/" not in got["rscript"]


def test_r_for_robyn_is_found_or_comes_with_what_to_install(capsys, monkeypatch):
    monkeypatch.setattr(doctor, "_r_for_robyn",
                        lambda: {"rscript": "/usr/bin/Rscript", "robyn": "3.12.1"})
    assert "R for Robyn: Robyn 3.12.1 (/usr/bin/Rscript)" in run(capsys, "doctor")[1]
    monkeypatch.undo()
    monkeypatch.delenv("MMM_DATA_DIR", raising=False)
    monkeypatch.delenv("MMM_MODELS", raising=False)
    from rapid_mmm import robyn_export

    def no_r(explicit=None):
        raise robyn_export.RobynNotAvailable(what="Rscript was not found.", why="w", next_step="n")
    monkeypatch.setattr(robyn_export, "find_rscript", no_r)
    out = run(capsys, "doctor")[1]
    assert "R (Rscript) wasn't found" in out
    # The whole line, compared for equality: the download address is the one in the code.
    assert doctor.R_DOWNLOAD == "https://www.r-project.org/"
    fix = ('install R from https://www.r-project.org/, then in R run: install.packages("Robyn"). '
           "If R is installed somewhere unusual, set RSCRIPT to the full path of Rscript.")
    assert fix in [line.strip() for line in out.splitlines()]


def test_the_registry_follows_the_setting(capsys, tmp_path, monkeypatch):
    monkeypatch.setenv("MMM_EXPERIMENTS", str(tmp_path / "my experiments"))
    out = run(capsys, "doctor")[1]
    assert str(tmp_path / "my experiments") in out and "MMM_EXPERIMENTS" in out


def test_report_writes_one_file_with_the_last_error_log(capsys):
    logs = errors.user_data_dir() / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    (logs / "error-20261214-090000.txt").write_text("rapid-mmm report\n\nBoom\n", encoding="utf-8")
    code, out = run(capsys, "doctor", "--report")
    assert code == 0
    made = [Path(line.split(": ", 1)[1]) for line in out.splitlines()
            if line.strip().startswith("Doctor report: ")]
    assert len(made) == 1 and made[0].is_absolute() and made[0].is_file()
    text = made[0].read_text(encoding="utf-8")
    assert f"rapid-mmm {__version__}" in text and "Boom" in text
    assert b"\r\n" not in made[0].read_bytes()


# ---------------------------------------------------------------- the summary (0.12.2)

NO_AVX2 = {"meridian": errors.no_avx2("the meridian engine").message}


def an_install(monkeypatch, tmp_path, installed=(), unavailable=None, r=None, checkout=None) -> None:
    """An installed rapid-mmm with these extras (``checkout``: the source checkout it runs from)."""
    from rapid_mmm.cli import engine_setup
    monkeypatch.setattr(engine_setup, "source_checkout", lambda: checkout)
    monkeypatch.chdir(tmp_path)                   # setup's environments are looked for in this folder
    fake_extras(monkeypatch, installed=installed, unavailable=unavailable)
    if r:
        monkeypatch.setattr(doctor, "_r_for_robyn", lambda: r)


def summary(capsys, monkeypatch, tmp_path, **install) -> list[str]:
    """The lines between "Engines, in short" and the end block."""
    an_install(monkeypatch, tmp_path, **install)
    code, out = run(capsys, "doctor")
    assert code == 0, out                         # a missing engine is a gap, not a failure
    lines = [line.rstrip() for line in out.splitlines()]
    after = lines[lines.index("Engines, in short") + 1:]
    end = next(i for i, line in enumerate(after) if line.startswith("Made:"))
    assert after[-1].startswith("Next:")
    return [line.strip() for line in after[:end] if line.strip()]


def test_doctor_ends_with_what_is_ready_and_what_is_not(capsys, monkeypatch, tmp_path):
    got = summary(capsys, monkeypatch, tmp_path, installed=["hb", "pymc"], unavailable=NO_AVX2)
    assert got[0] == "Ready: hb, PyMC-Marketing"
    assert got[1] == "Not installed: Google Meridian, Robyn"
    assert got[2] == f"Google Meridian: needs AVX2, or use the Colab notebook. How: {errors.AVX2_DOCS}"
    assert got[3] == ("Robyn: its Python package isn't installed; R not found. Fix: rapid-mmm setup robyn; "
                      "install R")
    assert not [line for line in got if line.startswith("Warning")]


def test_fewer_than_two_ready_engines_is_a_warning(capsys, monkeypatch, tmp_path):
    from rapid_mmm import grades
    word = grades.GRADE_WORDS[grades.NOT_ASSESSED_CAP["agreement"]]
    got = summary(capsys, monkeypatch, tmp_path, installed=["hb"], unavailable=NO_AVX2)
    assert got[0] == "Ready: hb"
    assert got[-1] == ("Warning: 1 engine is ready. With fewer than two, agreement can't be checked. "
                       f"A grade above {word} needs that check, and others. Add PyMC-Marketing: rapid-mmm setup pymc")
    got = summary(capsys, monkeypatch, tmp_path, installed=[], unavailable=NO_AVX2)
    assert got[0] == "Ready: none"
    assert got[-1] == ("Warning: no engine is ready. With fewer than two, agreement can't be checked. "
                       f"A grade above {word} needs that check, and others. "
                       "Add hb and PyMC-Marketing: rapid-mmm setup hb, then rapid-mmm setup pymc")


@pytest.mark.parametrize("r, ready, why", [
    ({"rscript": None, "fix": "install R"}, False, "R not found. Fix: install R"),
    ({"rscript": "/usr/bin/Rscript", "robyn": None, "fix": "add Robyn"}, False,
     "R has no Robyn package. Fix: add Robyn"),
    ({"rscript": "/usr/bin/Rscript", "robyn": "3.12.1"}, True, None)])
def test_robyn_is_ready_only_with_r_and_its_robyn_package(capsys, monkeypatch, tmp_path, r, ready, why):
    """The extra is only nevergrad: installed, it can't fit without R."""
    got = summary(capsys, monkeypatch, tmp_path, installed=["hb", "robyn"], r=r)
    assert ("Robyn" in got[0]) is ready
    if not ready:
        assert f"Robyn: {why}" in got
        assert any(line.startswith("Warning: 1 engine") for line in got)


def test_an_installed_engine_that_doesnt_import_is_not_ready(capsys, monkeypatch, tmp_path):
    monkeypatch.setattr(doctor, "_import_error",
                        lambda module, timeout: COMPUTE_ECDF if module == "pymc_marketing" else None)
    got = summary(capsys, monkeypatch, tmp_path, installed=["hb", "pymc"])
    assert got[0] == "Ready: hb"
    line = next(line for line in got if line.startswith("PyMC-Marketing: "))
    assert line.startswith("PyMC-Marketing: installed, but it doesn't import. Fix: ")
    assert "Installed, not ready: PyMC-Marketing" in got
    assert "PyMC-Marketing" not in next(line for line in got if line.startswith("Not installed: "))
    assert ". Fix PyMC-Marketing: " in got[-1]
    assert any(line.startswith("Warning: 1 engine") for line in got)


def test_an_engine_in_setups_own_environment_counts(capsys, monkeypatch, tmp_path):
    """`rapid-mmm setup pymc` makes .venv-pymc in this folder: doctor finds it
    there, and says ready only when that environment's own check does."""
    from rapid_mmm.cli import engine_setup
    env = tmp_path / ".venv-pymc"
    python = engine_setup.env_python(env)
    python.parent.mkdir(parents=True)
    python.write_text("", encoding="utf-8")
    (env / engine_setup.MARKER).write_text('{"engine": "pymc"}', encoding="utf-8")
    asked = []
    state = {"state": "ready"}
    monkeypatch.setattr(engine_setup, "check", lambda p, engine: asked.append((p, engine)) or dict(state))
    got = summary(capsys, monkeypatch, tmp_path, installed=["hb"])
    assert got[0] == "Ready: hb, PyMC-Marketing (in .venv-pymc)"
    assert asked == [(python, "pymc")]
    assert not [line for line in got if line.startswith("Warning")]
    state.update(state="broken", reason="ImportError: x", fix="fix what it names")
    got = summary(capsys, monkeypatch, tmp_path, installed=["hb"])
    assert got[0] == "Ready: hb"
    assert "PyMC-Marketing: in .venv-pymc, but it doesn't import. Fix: rapid-mmm setup pymc" in got
    (env / engine_setup.MARKER).unlink()              # not one setup made: never run
    asked.clear()
    assert summary(capsys, monkeypatch, tmp_path, installed=["hb"])[0] == "Ready: hb"
    assert asked == []


def test_a_checkout_names_pip_not_setup(capsys, monkeypatch, tmp_path):
    """setup refuses to run from a source checkout, so doctor doesn't send anyone there."""
    got = summary(capsys, monkeypatch, tmp_path, installed=["hb"], checkout=tmp_path)
    assert not [line for line in got if "rapid-mmm setup" in line]
    assert f"PyMC-Marketing: not installed. Fix: {errors.install_command('pymc')}" in got
    # Nor where Meridian can't share the environment with PyMC-Marketing.
    got = summary(capsys, monkeypatch, tmp_path, installed=["hb", "pymc"], checkout=tmp_path)
    assert not [line for line in got if "rapid-mmm setup" in line]
    # On a Python the engine doesn't run on, installing it there would do nothing.
    got = summary(capsys, monkeypatch, tmp_path, installed=["hb"], checkout=tmp_path,
                  unavailable={"meridian": "doesn't run on this Python"})
    line = next(line for line in got if line.startswith("Google Meridian: doesn't run on Python"))
    assert line.endswith("Fix: " + errors.other_python_steps("meridian", "3.13").rstrip("."))


def test_start_counts_an_engine_in_setups_environment():
    facts = doctor.gather()
    for e in facts["extras"]:
        if e["engine"]:
            e.update(state="missing", fix="install it")
    facts["own"] = {"pymc": {"state": "ready", "env": ".venv-pymc"}}
    text = doctor.brief(facts)[0]
    assert "ready to fit: PyMC-Marketing (in .venv-pymc)" in text


@pytest.mark.parametrize("said, state", [
    ('{"state": "ready"}\nsome library: goodbye\n', "ready"), ("only words\n", "broken")])
def test_an_environments_answer_survives_a_library_that_prints_at_exit(monkeypatch, tmp_path, said, state):
    import subprocess
    from rapid_mmm.cli import engine_setup
    monkeypatch.setattr(engine_setup.subprocess, "run",
                        lambda *a, **k: subprocess.CompletedProcess(a, 0, stdout=said, stderr=""))
    assert engine_setup.check(tmp_path / "python", "pymc")["state"] == state


# ---------------------------------------------------------------- the same for the wizard's page, as data

R_READY = {"rscript": "/usr/bin/Rscript", "robyn": "3.12.1"}
PYTHON = {"meridian": "doesn't run on this Python"}


def a_step(why: str, *commands: str, seconds: int | None = None, arviz: str | None = None) -> dict:
    return {"why": why, "commands": list(commands), "seconds": seconds, "arviz": arviz}


def engine_for_page(facts: dict, engine: str) -> tuple[str, str | None, list[dict]]:
    [row] = [row for row in doctor.for_page(facts)["engines"] if row["engine"] == engine]
    return row["status"], row["env"], row["steps"]


def test_the_page_gets_each_engines_state_and_what_to_do(monkeypatch, tmp_path):
    an_install(monkeypatch, tmp_path, installed=["hb"], unavailable=NO_AVX2)
    facts = doctor.gather()
    assert [row["engine"] for row in doctor.for_page(facts)["engines"]] == ["hb", "pymc", "meridian", "robyn"]
    assert engine_for_page(facts, "hb") == ("ready", None, [])
    assert engine_for_page(facts, "pymc") == ("missing", None, [a_step("missing", "rapid-mmm setup pymc")])
    assert engine_for_page(facts, "meridian") == ("unavailable", None, [a_step("avx2")])
    r = a_step("r", 'install.packages("Robyn")')                   # R comes first, as in the documents
    assert engine_for_page(facts, "robyn") == ("missing", None, [r, a_step("missing", "rapid-mmm setup robyn")])


def test_the_page_gets_the_commands_that_make_another_python(monkeypatch, tmp_path):
    an_install(monkeypatch, tmp_path, installed=["robyn"], unavailable=PYTHON, r={"rscript": "Rscript", "robyn": None})
    facts = doctor.gather()
    assert engine_for_page(facts, "meridian") == ("missing", None, [a_step("python", "rapid-mmm setup meridian")])
    assert engine_for_page(facts, "robyn") == ("missing", None, [a_step("r_package", 'install.packages("Robyn")')])
    # setup refuses to run from a source checkout, so there it gets the installer's own.
    an_install(monkeypatch, tmp_path, unavailable=PYTHON, r=R_READY, checkout=tmp_path)
    facts = doctor.gather()
    steps = errors.other_python_commands("meridian", "3.13")
    assert engine_for_page(facts, "meridian") == ("missing", None, [a_step("python", *steps)]) and len(steps) == 2
    assert engine_for_page(facts, "hb") == ("missing", None, [a_step("missing", errors.install_command("hb"))])


@pytest.mark.parametrize("fails, why, more", [
    (COMPUTE_ECDF, "arviz", {"arviz": "1.4.0"}), ("ImportError: no", "broken", {}),
    (subprocess.TimeoutExpired("python", 120), "unchecked", {"seconds": 120})], ids=["arviz", "broken", "too long"])
def test_the_page_never_reinstalls_what_it_runs_from(monkeypatch, tmp_path, fails, why, more):
    """The wizard runs from this installation, and Windows won't replace a program that is running."""
    def fail(module, timeout):
        if isinstance(fails, Exception):
            raise fails
        return fails
    an_install(monkeypatch, tmp_path, installed=["pymc"])
    monkeypatch.setattr(doctor, "_import_error", fail)
    monkeypatch.setattr(doctor.metadata, "version", lambda name: {"arviz": "1.4.0"}[name])
    status, env, [step] = engine_for_page(doctor.gather(), "pymc")
    by_hand = f'{errors.program(sys.executable)} -c "import pymc_marketing"'
    assert (status, env, step) == ("broken", None, a_step(why, by_hand if more.get("seconds") else "rapid-mmm setup pymc",
                                                          **more))


@pytest.mark.parametrize("answer, status, steps", [
    ({"state": "ready"}, "ready", []),
    ({"state": "broken", "reason": "x", "fix": "x"}, "broken", [a_step("broken", "rapid-mmm setup pymc")]),
    ({"state": "unchecked", "by_hand": "python -c 1", "seconds": 300}, "broken",
     [a_step("unchecked", "python -c 1", seconds=300)]),
], ids=["ready", "broken", "too long"])
def test_the_page_names_the_environment_an_engine_is_in(monkeypatch, tmp_path, answer, status, steps):
    from rapid_mmm.cli import engine_setup
    an_install(monkeypatch, tmp_path, installed=["hb"])
    python = engine_setup.env_python(tmp_path / ".venv-pymc")
    python.parent.mkdir(parents=True)
    python.write_text("", encoding="utf-8")
    (tmp_path / ".venv-pymc" / engine_setup.MARKER).write_text('{"engine": "pymc"}', encoding="utf-8")
    monkeypatch.setattr(engine_setup, "check", lambda *a: dict(answer))
    assert engine_for_page(doctor.gather(), "pymc") == (status, ".venv-pymc", steps)
    fake_extras(monkeypatch, installed=["hb", "pymc"])         # installed here too: its command is the one from here
    assert engine_for_page(doctor.gather(), "pymc") == ("ready", None, [])


def test_the_page_says_what_keeps_a_computer_from_showing_results(monkeypatch, tmp_path):
    an_install(monkeypatch, tmp_path)
    facts = doctor.gather()
    assert doctor.for_page(facts)["problems"] == [] and doctor.core_works(facts)
    python = facts["python"] | {"supported": False, "version": "3.11.9"}
    models = {"where": "here", "problem": "it isn't JSON"}
    folders = [{"path": "kept", "writable": False, "core": True}, {"path": "other", "writable": False},
               {"path": "fine", "writable": True, "core": True}]
    for change, problem in (({"python": python}, {"why": "python", "version": "3.11.9"}),
                            ({"models": models}, {"why": "models", **models}),
                            ({"folders": folders}, {"why": "folder", "where": "kept"})):
        assert doctor.core_problems(facts | change) == [problem] and not doctor.core_works(facts | change)
    assert len(doctor.for_page(facts | {"python": python, "models": models, "folders": folders})["problems"]) == 3


@pytest.mark.parametrize("memory, disk, figures, levels", [
    (None, None, (None, None), (None, None)), (7.19, 4.99, (7.1, 4.9), ("low", "low")), (7.2, 5, (7.2, 5), ("some", "some")),
    (14.39, 9.99, (14.3, 9.9), ("some", "some")), (14.4, 10, (14.4, 10), ("enough", "enough"))])
def test_the_page_gets_the_figures_and_which_limit_they_reach(memory, disk, figures, levels):
    computer = {"memory_gb": memory, "disk_gb": disk, "folder": "work", "avx2": True, "avx2_matters": True}
    page = doctor.for_page(doctor.gather(say=lambda line: None) | {"computer": computer})
    assert (page["memory"], page["disk"]) == tuple({"gb": gb, "level": level}
                                                   for gb, level in zip(figures, levels, strict=True))
    assert page["needs"] == {"python": "3.12", "memory": 8, "memory_good": 16, "disk": 5, "disk_good": 10}
    # The terminal's line stands on the same limits.
    lines = doctor.computer_lines(computer)
    assert [line.split()[0] for line in lines] == ["note" if level in (None, "low") else "ok" for level in levels]


def test_the_page_gets_the_processor_r_and_the_forecast(monkeypatch, tmp_path):
    an_install(monkeypatch, tmp_path, r=R_READY)
    monkeypatch.setattr(errors, "cpu_avx2", lambda: None)
    for matters, says in ((True, None), (False, "not needed")):
        monkeypatch.setattr(errors, "avx2_matters", lambda: matters)
        page = doctor.for_page(doctor.gather())
        assert (page["avx2"], page["r"]) == (says, {"there": True, "robyn": "3.12.1"})
    assert page["forecast"]["command"] == errors.install_command("arima") and not page["forecast"]["ready"]
    assert doctor.for_page(doctor.gather() | {"r": None})["r"] is None         # it wasn't looked for
    an_install(monkeypatch, tmp_path, installed=["arima"])
    assert doctor.for_page(doctor.gather())["forecast"]["ready"]


@pytest.mark.parametrize("platform, mode, stops", [
    ("win32", "uv-tool", True), ("win32", "pipx", True), ("win32", "uv", False), ("win32", "pip", False),
    ("linux", "uv-tool", False), ("darwin", "pipx", False)])
def test_a_command_that_replaces_the_program_it_runs_from_says_so(monkeypatch, platform, mode, stops):
    monkeypatch.setattr(errors, "this_platform", lambda: platform)
    assert doctor.to_install("arima", mode) == {"command": errors.install_command("arima"), "stop_first": stops}


# ---------------------------------------------------------------- memory, disk, and who hears the progress

def test_progress_goes_to_the_caller_when_it_gives_a_say(capsys, monkeypatch):
    fake_extras(monkeypatch, installed=["pymc"])
    said = []
    doctor.gather(say=said.append)
    assert said == ["Checking PyMC-Marketing…"] and [(line.engine, line.env) for line in said] == [("pymc", None)]
    assert capsys.readouterr() == ("", "")
    doctor.gather()
    assert capsys.readouterr().out == "Checking PyMC-Marketing…\n"      # the command still prints it


def test_an_engines_own_environment_tells_the_caller_too(capsys, monkeypatch, tmp_path):
    from rapid_mmm.cli import engine_setup
    fake_extras(monkeypatch, installed=[])
    python = engine_setup.env_python(tmp_path / ".venv-pymc")
    python.parent.mkdir(parents=True)
    python.write_text("", encoding="utf-8")
    (tmp_path / ".venv-pymc" / engine_setup.MARKER).write_text('{"engine": "pymc"}', encoding="utf-8")
    monkeypatch.setattr(engine_setup, "check", lambda *a: {"state": "ready"})
    monkeypatch.chdir(tmp_path)
    said = []
    doctor.gather(say=said.append)
    assert said == ["Checking PyMC-Marketing in .venv-pymc…"]
    assert [(line.engine, line.env) for line in said] == [("pymc", ".venv-pymc")]
    assert capsys.readouterr() == ("", "")


def computer(memory, disk) -> str:
    return "\n".join(doctor.computer_lines({"memory_gb": memory, "disk_gb": disk, "folder": "work", "avx2": None}))


@pytest.mark.parametrize("memory, said", [
    (None, "note memory: couldn't be read"),
    (4, "note memory: 4 GB, under the 8 GB minimum"),
    (7.1, "note memory: 7.1 GB, under the 8 GB minimum"),
    (7.6, "ok   memory: 7.6 GB (under the recommended 16 GB"),       # sold as 8 GB
    (15.4, "ok   memory: 15.4 GB"), (32, "ok   memory: 32 GB")])
def test_memory_is_read_against_what_fitting_needs(memory, said):
    text = computer(memory, 100)
    assert said in text
    assert ("one engine at a time" in text) is (memory == 7.6)


@pytest.mark.parametrize("disk, said", [
    (None, "note free disk space: couldn't be read"),
    (4.99, "note free disk space: 4.9 GB"),                          # never rounded up to the limit
    (5, "ok   free disk space: 5 GB"), (10, "ok   free disk space: 10 GB")])
def test_free_disk_space_is_read_against_what_the_engines_need(disk, said):
    text = computer(16, disk)
    assert said in text
    assert ("10 GB for all four engines" in text) is (disk in (4.99, 5))


def test_too_little_memory_or_disk_is_a_note_never_a_fault(monkeypatch):
    small = {"memory_gb": 2, "disk_gb": 1, "folder": "work", "avx2": False}
    monkeypatch.setattr(doctor, "_computer", lambda: small)
    facts = doctor.gather()
    text, fixes = doctor.render(facts)
    assert "memory: 2 GB" in text and doctor.core_works(facts)
    big = {**facts, "computer": {**small, "memory_gb": 64, "disk_gb": 500}}
    assert fixes == doctor.render(big)[1]                    # the size of the computer adds nothing to fix


def test_the_real_computer_answers():
    got = doctor._computer()
    assert got["memory_gb"] > 0.5 and got["disk_gb"] > 0 and got["folder"] == str(Path.cwd())
    assert got["avx2"] in (True, False, None)


def test_a_system_that_doesnt_say_is_unknown_not_zero(monkeypatch):
    def refuse(*a):
        raise OSError("no")
    monkeypatch.setattr(errors, "this_platform", lambda: "win32")
    monkeypatch.setattr(doctor, "_windows_memory", refuse)
    monkeypatch.setattr(doctor.shutil, "disk_usage", refuse)
    got = doctor._computer()
    assert got["memory_gb"] is None and got["disk_gb"] is None


def test_the_limits_are_the_ones_the_requirements_page_gives():
    page = (ROOT / "docs" / "requirements.md").read_text(encoding="utf-8")
    m, d = doctor.MEMORY_GB, doctor.DISK_GB
    assert f"| Minimum | {m['minimum']} GB" in page and f"| Recommended | {m['recommended']} GB |" in page
    want = f"{d['hb and PyMC-Marketing']} GB for hb and PyMC-Marketing, {d['all four engines']} GB for all four"
    assert want in " ".join(page.split())
