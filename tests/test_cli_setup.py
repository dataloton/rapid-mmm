"""`rapid-mmm setup <engine>`: one engine in its own environment.

The installer and the check in the new environment are faked: nothing is
installed or imported here. The fakes record every command, so "changes
nothing" means no command ran and no folder appeared.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pytest

from rapid_mmm import __version__, commands, errors
from rapid_mmm.cli import connect, doctor
from rapid_mmm.cli import engine_setup as es

PY = "{}.{}".format(*sys.version_info[:2])
REAL_CHECK, REAL_CHECKOUT = es.check, es.source_checkout      # the fixture replaces them


def env_python(env: Path) -> Path:
    return env / ("Scripts/python.exe" if errors.platform_name() == "win32" else "bin/python")


class Installer:
    """Stands in for uv and pip: records each command, makes the folder a
    real one would, and can be told how the install step ends."""

    def __init__(self):
        self.ran: list[list[str]] = []
        self.install_ends = (0, "Installed 80 packages")

    def __call__(self, cmd):
        self.ran.append([str(c) for c in cmd])
        if "venv" in cmd[:4]:
            python = env_python(Path(cmd[-1]))
            python.parent.mkdir(parents=True)
            python.write_text("", encoding="utf-8")
            return 0, ""
        return self.install_ends


@pytest.fixture
def here(tmp_path, monkeypatch):
    """A folder with a space in its name, a uv tool install, somebody at the
    terminal who says yes, and an engine that imports once it is installed."""
    folder = tmp_path / "my models"
    folder.mkdir()
    monkeypatch.chdir(folder)
    monkeypatch.setattr(es, "source_checkout", lambda: None)
    monkeypatch.setattr(errors, "install_mode", lambda: "uv-tool")
    monkeypatch.setattr(errors, "avx2_problem", lambda for_what: None)
    monkeypatch.setattr(errors, "_extra_requirements", lambda extra: [
        (extra, {"meridian": "python_version < '3.14'", "pymc": "python_version < '3.15'"}.get(extra, ""))])
    monkeypatch.setattr(errors, "running_python", lambda: (3, 13))
    monkeypatch.setattr(es, "uv_program", lambda: "uv")
    monkeypatch.setattr(connect, "interactive", lambda: True)
    monkeypatch.setattr(connect, "ask", lambda question: "y")
    monkeypatch.setattr(doctor, "_r_for_robyn", lambda: {"rscript": "Rscript", "robyn": "3.12.1"})
    monkeypatch.setattr(es, "check", lambda python, engine: {"state": "ready", "version": __version__})
    return folder.resolve()


@pytest.fixture
def installer(monkeypatch):
    fake = Installer()
    monkeypatch.setattr(es, "run_installer", fake)
    return fake


def run(capsys, *argv) -> tuple[int, str]:
    old, sys.argv = sys.argv, ["rapid-mmm", "setup", *argv]
    try:
        code = commands.rapid_mmm() or 0
    except SystemExit as e:
        code = e.code or 0
    finally:
        sys.argv = old
    got = capsys.readouterr()
    return code, got.out + got.err


def message(what: str, why: str, todo: str) -> str:
    return f"What happened: {what}\nWhy: {why}\nWhat to do: {todo}\n"


def made_by_setup(env: Path, engine: str = "pymc") -> Path:
    env_python(env).parent.mkdir(parents=True)
    env_python(env).write_text("", encoding="utf-8")
    (env / es.MARKER).write_text(json.dumps({"engine": engine}), encoding="utf-8")
    return env


SPEC = f"rapid-mmm[pymc]=={__version__}"


# ---------------------------------------------------------------- what runs

def test_a_uv_install_gets_a_separate_environment(capsys, here, installer):
    code, out = run(capsys, "pymc")
    env = here / ".venv-pymc"
    assert code == 0, out
    assert installer.ran == [
        ["uv", "venv", "--python", "3.13", str(env)],
        ["uv", "pip", "install", "--python", str(env_python(env)), SPEC]]
    assert not any("tool" in cmd for cmd in installer.ran)     # never the install that is running
    assert json.loads((env / es.MARKER).read_text(encoding="utf-8"))["engine"] == "pymc"


@pytest.mark.parametrize("mode", ["pip", "pipx"])
def test_a_pip_install_uses_venv_and_the_new_environments_pip(capsys, here, installer, monkeypatch, mode):
    monkeypatch.setattr(errors, "install_mode", lambda: mode)
    code, out = run(capsys, "hb")
    env = here / ".venv-hb"
    assert code == 0, out
    assert installer.ran == [
        [sys.executable, "-m", "venv", str(env)],
        [str(env_python(env)), "-m", "pip", "install", f"rapid-mmm[hb]=={__version__}"]]


@pytest.mark.parametrize("engine, command", [
    ("meridian", "rapid-mmm-fit"), ("pymc", "rapid-mmm-fit-pymc"),
    ("robyn", "rapid-mmm-fit-robyn"), ("hb", "rapid-mmm-fit-hb")])
def test_it_ends_with_the_full_path_of_the_fit_command(capsys, here, installer, engine, command):
    code, out = run(capsys, engine)
    env = here / f".venv-{engine}"
    exe = env_python(env).with_name(command + (".exe" if errors.platform_name() == "win32" else ""))
    last = out.strip().splitlines()[-1]
    assert code == 0 and last.startswith("Next:")
    assert f"{errors.program(exe)} --config" in last, last
    assert str(env) in out
    python = f"--python {connect.shell_word(str(env_python(env)))}"
    assert (python in last) == (engine == "robyn"), last        # R's reticulate needs it


@pytest.mark.parametrize("engine", list(es.FIT))
def test_the_fit_command_with_its_options_starts_the_environments_program(tmp_path, engine):
    """The wizard's last screen gives the whole command, not one to fill in."""
    from rapid_mmm.cli import init
    env, config, out = tmp_path / f".venv-{engine}", tmp_path / "hb.json", tmp_path / "my models"
    program, _, options = init.fit_line(engine, config, out, "kpi").partition(" ")
    assert program == es.FIT[engine] and ("--outcome kpi" in options) == (engine != "meridian")
    line = init.fit_line(engine, config, out, "kpi", env)
    exe = env_python(env).with_name(program + (".exe" if errors.platform_name() == "win32" else ""))
    assert line.startswith(f"{errors.program(exe)} {options}") and ("--python" in line) == (engine == "robyn")


def test_env_names_another_folder(capsys, here, installer):
    code, out = run(capsys, "pymc", "--env", "engines/one")
    assert code == 0, out
    assert installer.ran[0][-1] == str(here / "engines" / "one")
    assert not (here / ".venv-pymc").exists()


@pytest.mark.parametrize("engine, running, wanted", [
    ("meridian", (3, 15), "3.13"), ("pymc", (3, 15), "3.14"), ("hb", (3, 15), "3.15"), ("meridian", (3, 12), "3.12")])
def test_the_python_is_this_one_or_the_newest_the_engine_supports(capsys, here, installer, monkeypatch,
                                                                  engine, running, wanted):
    monkeypatch.setattr(errors, "running_python", lambda: running)
    assert run(capsys, engine)[0] == 0
    assert installer.ran[0][:4] == ["uv", "venv", "--python", wanted]


def test_with_pip_another_python_is_found_or_the_steps_are_given(capsys, here, installer, monkeypatch):
    monkeypatch.setattr(errors, "install_mode", lambda: "pip")
    monkeypatch.setattr(errors, "running_python", lambda: (3, 15))
    monkeypatch.setattr(es, "find_python", lambda version: None)
    code, out = run(capsys, "meridian")
    assert code == 1 and installer.ran == []
    assert errors.other_python_steps("meridian", "3.13") in out
    monkeypatch.setattr(es, "find_python", lambda version: f"/pythons/{version}/python")
    assert run(capsys, "meridian")[0] == 0
    assert installer.ran[0] == ["/pythons/3.13/python", "-m", "venv", str(here / ".venv-meridian")]


# ---------------------------------------------------------------- asking first

def test_it_shows_the_commands_and_asks_before_changing_anything(capsys, here, installer, monkeypatch):
    asked = []
    monkeypatch.setattr(connect, "ask", lambda question: asked.append(question) or "n")
    code, out = run(capsys, "pymc")
    assert code == 0
    assert len(asked) == 1 and asked[0].endswith("[y/N]: ") and str(here / ".venv-pymc") in asked[0]
    assert "uv venv --python 3.13" in out and "Python 3.13" in out
    assert installer.ran == [] and list(here.iterdir()) == []


def test_with_nobody_to_ask_it_needs_yes(capsys, here, installer, monkeypatch):
    monkeypatch.setattr(connect, "interactive", lambda: False)
    monkeypatch.setattr(connect, "ask", lambda question: pytest.fail("asked nobody"))
    code, out = run(capsys, "pymc")
    assert code == 1 and "--yes" in out and "What happened:" in out
    assert installer.ran == [] and list(here.iterdir()) == []
    assert run(capsys, "pymc", "--yes")[0] == 0
    assert len(installer.ran) == 2


def test_an_input_that_ends_is_nobody_to_ask(capsys, here, installer, monkeypatch):
    """Windows says its null device is a terminal, so a script gets as far as the question."""
    def ended(question):
        raise EOFError("EOF when reading a line")
    monkeypatch.setattr(connect, "ask", ended)
    code, out = run(capsys, "pymc")
    assert code == 1 and "--yes" in out and "This is a bug" not in out
    assert installer.ran == [] and list(here.iterdir()) == []


def test_print_only_prints_the_commands_and_changes_nothing(capsys, here, installer, monkeypatch):
    monkeypatch.setattr(connect, "ask", lambda question: pytest.fail("asked"))
    code, out = run(capsys, "pymc", "--print-only")
    lines = [line.strip() for line in out.splitlines()]
    env = here / ".venv-pymc"
    assert code == 0
    assert es.shown(["uv", "venv", "--python", "3.13", str(env)]) in lines
    assert es.shown(["uv", "pip", "install", "--python", str(env_python(env)), SPEC]) in lines
    assert installer.ran == [] and list(here.iterdir()) == []


@pytest.mark.parametrize("platform, expected", [
    ("win32", '& "/my env/python" -m pip install rapid-mmm[hb]==1'),
    ("linux", "\"/my env/python\" -m pip install 'rapid-mmm[hb]==1'")])
def test_a_printed_command_is_quoted_for_the_shell(monkeypatch, platform, expected):
    monkeypatch.setattr(errors, "platform_name", lambda: platform)
    monkeypatch.setattr(connect, "this_platform", lambda: platform)
    assert es.shown(["/my env/python", "-m", "pip", "install", "rapid-mmm[hb]==1"]) == expected


# ---------------------------------------------------------------- a folder that is already there

def test_an_engine_that_already_works_is_left_alone(capsys, here, installer):
    env = made_by_setup(here / ".venv-pymc")
    code, out = run(capsys, "pymc")
    assert code == 0 and installer.ran == []
    assert "already" in out and "rapid-mmm-fit-pymc" in out
    (env / es.MARKER).unlink()                       # one made by hand, as the guides show
    assert run(capsys, "pymc")[0] == 0 and installer.ran == []


@pytest.mark.parametrize("mode, install", [("uv-tool", "--reinstall"), ("pip", "--force-reinstall")])
def test_a_repeat_run_reinstalls_in_the_environment_setup_made(capsys, here, installer, monkeypatch, mode, install):
    monkeypatch.setattr(errors, "install_mode", lambda: mode)
    made_by_setup(here / ".venv-pymc")
    rows = iter([{"state": "broken", "reason": "ImportError: x", "fix": "y"},
                 {"state": "ready", "version": __version__}])
    monkeypatch.setattr(es, "check", lambda python, engine: next(rows))
    code, out = run(capsys, "pymc")
    assert code == 0, out
    assert "ImportError: x" in out                   # why it reinstalls
    assert len(installer.ran) == 1 and install in installer.ran[0] and SPEC in installer.ran[0]


def test_a_working_engine_on_another_version_is_left_alone_with_the_update_command(capsys, here, installer,
                                                                                    monkeypatch):
    env = made_by_setup(here / ".venv-pymc")
    monkeypatch.setattr(es, "check", lambda python, engine: {"state": "ready", "version": "0.0.1"})
    code, out = run(capsys, "pymc")
    assert code == 0 and installer.ran == []
    assert "rapid-mmm 0.0.1" in out and f"rapid-mmm {__version__}" in out
    assert es.shown(["uv", "pip", "install", "--python", str(env_python(env)), SPEC]) in out


def test_it_never_reinstalls_in_the_environment_it_runs_from(capsys, here, installer, monkeypatch):
    env = made_by_setup(here / ".venv-pymc")
    monkeypatch.setattr(sys, "prefix", str(env))
    monkeypatch.setattr(es, "check", lambda python, engine: {"state": "broken", "reason": "x", "fix": "y"})
    code, out = run(capsys, "pymc", "--yes")
    assert code == 1 and installer.ran == []
    assert "What happened:" in out and str(env) in out and "--env PATH" in out


def test_an_environment_left_half_made_is_finished(capsys, here, installer):
    env = made_by_setup(here / ".venv-pymc")
    env_python(env).unlink()
    env_python(env).parent.rmdir()
    code, out = run(capsys, "pymc")
    assert code == 0, out
    assert installer.ran[0] == ["uv", "venv", "--allow-existing", "--python", "3.13", str(env)]
    assert "--reinstall" in installer.ran[1]


def test_a_repeat_run_uses_the_installer_that_made_the_environment(capsys, here, installer, monkeypatch):
    """uv's environments have no pip of their own."""
    env = made_by_setup(here / ".venv-pymc")
    (env / es.MARKER).write_text('{"engine": "pymc", "installer": "uv"}', encoding="utf-8")
    monkeypatch.setattr(errors, "install_mode", lambda: "pip")
    states = iter(["missing", "ready"])
    monkeypatch.setattr(es, "check", lambda python, engine: {"state": next(states), "version": __version__})
    assert run(capsys, "pymc")[0] == 0
    assert installer.ran[0][:3] == ["uv", "pip", "install"]


def test_a_uv_install_without_uv_on_path_says_so(capsys, here, installer, monkeypatch):
    monkeypatch.setattr(es, "uv_program", lambda: None)
    code, out = run(capsys, "pymc")
    assert code == 1 and "uv" in out and "What to do:" in out
    assert installer.ran == [] and list(here.iterdir()) == []


@pytest.mark.parametrize("contents", ["notes.txt", "python"])
def test_a_folder_setup_didnt_make_is_refused(capsys, here, installer, monkeypatch, contents):
    env = here / ".venv-pymc"
    target = env / "notes.txt" if contents == "notes.txt" else env_python(env)
    target.parent.mkdir(parents=True)
    target.write_text("mine", encoding="utf-8")
    monkeypatch.setattr(es, "check", lambda python, engine: {"state": "missing"})
    code, out = run(capsys, "pymc", "--yes")
    assert code == 1 and installer.ran == []
    assert out.endswith(message(f"{env} already exists, and rapid-mmm setup didn't make it.",
                                "setup only changes environments it made, so it can't break yours.",
                                "choose another folder with --env PATH."))
    assert target.read_text(encoding="utf-8") == "mine"


def test_another_engines_environment_is_refused(capsys, here, installer, monkeypatch):
    env = made_by_setup(here / ".venv-pymc")
    monkeypatch.setattr(es, "check", lambda python, engine: {"state": "missing"})
    code, out = run(capsys, "meridian", "--env", ".venv-pymc")
    assert code == 1 and installer.ran == []
    assert "PyMC-Marketing" in out and str(env) in out and "--env PATH" in out


# ---------------------------------------------------------------- the approved failure wording

def test_the_arviz_failure(capsys, here, installer, monkeypatch):
    error = "ImportError: cannot import name 'compute_ecdf' from 'arviz_stats.ecdf_utils'"
    monkeypatch.setattr(doctor.metadata, "version", lambda name: "1.4.0")
    row = doctor._broken("pymc", error)
    monkeypatch.setattr(es, "check", lambda python, engine: row)
    code, out = run(capsys, "pymc")
    assert code == 1
    assert out.endswith(message(
        f"PyMC-Marketing is installed in {here / '.venv-pymc'}, but it doesn't import.",
        f"ArviZ 1.4.0 is installed. ArviZ 1.4 moved compute_ecdf, which PyMC-Marketing imports ({error}).",
        f"reinstall it, which brings arviz<1.4: {errors.install_command('pymc')}. "
        "Then run rapid-mmm setup pymc again."))


@pytest.mark.parametrize("line, said", [
    ("error: failed to remove directory `x`: Access is denied. (os error 5)", "Access is denied"),
    ("ERROR: Could not install packages due to an OSError: [WinError 5] Zugriff verweigert: 'x'", "Access is denied"),
    ("  cause: The process cannot access the file (os error 32)", "being used by another process"),
    ("ERROR: [WinError 32] ...", "being used by another process")])
def test_held_files_on_windows(capsys, here, installer, monkeypatch, line, said):
    """Found by the error number: Windows translates the words."""
    monkeypatch.setattr(errors, "platform_name", lambda: "win32")
    installer.install_ends = (2, line)
    code, out = run(capsys, "pymc")
    env = here / ".venv-pymc"
    assert code == 1
    assert out.endswith(message(
        f"Windows wouldn't let the installer change a file in {env} ({said}), so PyMC-Marketing isn't ready.",
        "a program is probably using that environment: a fit, a notebook, or an AI app whose server runs "
        "from it. Antivirus or folder permissions can also cause this.",
        "close that program, wait 5 seconds, then run rapid-mmm setup pymc again. The rapid-mmm you ran "
        "this from wasn't changed."))


UV_FAILED = ("Resolved 80 packages in 1s\nerror: Failed to download `cma==4.6.0`\n"
             "  cause: Network connectivity is disabled\n")


@pytest.mark.parametrize("text", [UV_FAILED, UV_FAILED + "  cause: x (os error 5)\n"])
def test_any_other_install_failure(capsys, here, installer, monkeypatch, text):
    monkeypatch.setattr(errors, "platform_name", lambda: "linux")      # os error 5 is an I/O error there
    installer.install_ends = (1, text)
    code, out = run(capsys, "pymc", "--env", "my env")
    lines = " ".join(line.strip() for line in text.splitlines()[1:])
    assert code == 1
    assert out.endswith(message(
        f"PyMC-Marketing couldn't be installed in {here / 'my env'}.",
        f"the installer stopped with: {lines}.",
        "fix what it names (often the internet connection or disk space), then run rapid-mmm setup pymc "
        f"--env {connect.shell_word(str(here / 'my env'))} again. The rapid-mmm you ran this from wasn't changed."))
    assert (here / "my env" / es.MARKER).is_file()      # so the next run carries on in it


def test_an_import_that_takes_too_long_isnt_called_ready(capsys, here, installer, monkeypatch):
    row = doctor._unchecked("pymc_marketing", 300)
    monkeypatch.setattr(es, "check", lambda python, engine: row)
    code, out = run(capsys, "pymc")
    assert code == 1
    assert out.endswith(message(
        f"PyMC-Marketing is installed in {here / '.venv-pymc'}, but I couldn't confirm that it imports.",
        "the import took more than 300 seconds, so setup stopped waiting.",
        f"run it by hand to see whether it works: {row['by_hand']}."))
    installer.ran.clear()
    assert run(capsys, "pymc")[0] == 1 and installer.ran == []     # nothing known to be wrong: no reinstall


@pytest.mark.parametrize("r, what", [
    ({"rscript": None, "fix": "install R from X."}, "R wasn't found"),
    ({"rscript": "Rscript", "robyn": None, "fix": "in R, run: install.packages(\"Robyn\")"},
     "R doesn't have the Robyn package")])
def test_robyns_r_side_is_left_to_the_user(capsys, here, installer, monkeypatch, r, what):
    monkeypatch.setattr(doctor, "_r_for_robyn", lambda: r)
    code, out = run(capsys, "robyn")
    assert code == 1
    assert out.endswith(message(
        f"Robyn's Python side is ready in {here / '.venv-robyn'}, but {what}.",
        "Robyn runs in R, and setup doesn't install R or its packages.",
        f"{r['fix'].rstrip('.')}. Then run rapid-mmm setup robyn again."))
    assert not any("install.packages" in part for cmd in installer.ran for part in cmd)


# ---------------------------------------------------------------- stopping before anything is made

def test_meridian_without_avx2_stops_before_anything_is_made(capsys, here, installer, monkeypatch):
    monkeypatch.setattr(errors, "avx2_problem", lambda for_what: errors.no_avx2(for_what))
    code, out = run(capsys, "meridian")
    assert code == 1 and "lacks AVX2" in out
    assert installer.ran == [] and list(here.iterdir()) == []
    assert run(capsys, "pymc")[0] == 0               # only Meridian needs it


def test_from_a_source_checkout_it_gives_the_command_for_that_checkout(capsys, here, installer, monkeypatch):
    monkeypatch.setattr(es, "source_checkout", lambda: here / "src checkout")
    code, out = run(capsys, "pymc", "--yes")
    assert code == 1 and installer.ran == []
    assert "What happened:" in out and "src checkout" in out and "[pymc]" in out
    assert REAL_CHECKOUT() == Path(__file__).resolve().parents[1]      # these tests run from one


def test_an_unknown_engine_gets_three_parts(capsys, here, installer):
    code, out = run(capsys, "prophet")
    assert code == 1 and "What happened:" in out
    for engine in doctor.ENGINES:
        assert engine in out


# ---------------------------------------------------------------- the check in the new environment

def test_the_check_is_doctors_own_in_a_fresh_process(monkeypatch, tmp_path):
    seen = {}

    class Done:
        returncode, stderr = 0, ""
        stdout = 'Checking PyMC-Marketing…\n{"state": "ready", "version": "9"}\n'

    def fake(cmd, **kwargs):
        seen.update(cmd=cmd, **kwargs)
        return Done
    monkeypatch.setenv("PYTHONPATH", "somewhere/else")
    monkeypatch.setattr(es.subprocess, "run", fake)
    assert REAL_CHECK(tmp_path / "python", "pymc") == {"state": "ready", "version": "9"}
    assert seen["cmd"][:3] == [str(tmp_path / "python"), "-I", "-c"]
    assert "doctor.engine_check('pymc', 300)" in seen["cmd"][3]
    assert "PYTHONPATH" not in seen["env"]            # or it would check this rapid-mmm, not the new one
    assert seen["timeout"] > 300


def test_a_check_that_takes_too_long_says_how_long_it_waited(monkeypatch, tmp_path):
    def slow(cmd, **kwargs):
        raise es.subprocess.TimeoutExpired(cmd, kwargs["timeout"])
    monkeypatch.setattr(es.subprocess, "run", slow)
    row = REAL_CHECK(tmp_path / "python", "pymc")
    assert (row["state"], row["seconds"]) == ("unchecked", 300) and row["by_hand"].endswith(' -c "import pymc_marketing"')


def test_a_check_that_crashes_is_a_failed_import_not_a_ready_engine(monkeypatch, tmp_path):
    class Died:
        returncode, stdout = 1, ""
        stderr = "Traceback\nModuleNotFoundError: No module named 'rapid_mmm'\n"
    monkeypatch.setattr(es.subprocess, "run", lambda cmd, **kwargs: Died)
    row = REAL_CHECK(tmp_path / "python", "pymc")
    assert row["state"] == "broken" and "No module named 'rapid_mmm'" in row["reason"] and row["fix"]
