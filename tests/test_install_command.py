"""The missing-extra message gives the install command for how rapid-mmm was
installed, read from the environment's own markers:

- a uv tool (uv writes uv-receipt.toml in the tool's environment):
  `uv tool install --python X.Y "rapid-mmm[<installed extras + new>]"`;
- a pipx app (pipx writes pipx_metadata.json):
  `pipx install --force "rapid-mmm[<installed extras + new>]"`;
- otherwise this Python's own pip, with its full path.

Both tools replace the recorded extras with the new spec, so the command
repeats the ones already installed (measured with uv 0.13 and pipx 1.21).
The base-wheel smoke check (scripts/smoke_wheel.py --base-wheel) runs the
pip and uv tool routes for real.
"""

from __future__ import annotations

import json
import sys

import pytest

from rapid_mmm import errors

PY = f"{sys.version_info.major}.{sys.version_info.minor}"


@pytest.fixture
def prefix(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "prefix", str(tmp_path))
    return tmp_path


def receipt(extras):
    req = '{ name = "rapid-mmm"' + (f", extras = {json.dumps(extras)}" if extras else "") + ' }'
    return f'[tool]\nrequirements = [{req}]\npython = "{PY}"\n'


def pipx_meta(spec):
    return json.dumps({"main_package": {"package": "rapid-mmm", "package_or_url": spec,
                                        "pip_args": []}, "pipx_metadata_version": "0.13"})


def test_a_uv_tool_keeps_its_extras_and_its_python(prefix):
    (prefix / "uv-receipt.toml").write_text(receipt(["diagnose"]), encoding="utf-8")
    assert errors.install_mode() == "uv-tool"
    assert errors.install_command("report") == f'uv tool install --python {PY} "rapid-mmm[diagnose,report]"'
    (prefix / "uv-receipt.toml").write_text(receipt([]), encoding="utf-8")
    assert errors.install_command("report") == f'uv tool install --python {PY} "rapid-mmm[report]"'


def test_a_pipx_app_keeps_its_extras(prefix):
    (prefix / "pipx_metadata.json").write_text(pipx_meta("rapid-mmm[arima]==0.11.2"), encoding="utf-8")
    assert errors.install_mode() == "pipx"
    assert errors.install_command("report") == 'pipx install --force "rapid-mmm[arima,report]"'
    (prefix / "pipx_metadata.json").write_text(pipx_meta("rapid-mmm"), encoding="utf-8")
    assert errors.install_command("report") == 'pipx install --force "rapid-mmm[report]"'


@pytest.mark.parametrize("name, text", [
    ("uv-receipt.toml", "this isn't toml ["),
    ("uv-receipt.toml", '[tool]\nrequirements = [{ name = "another-tool" }]\n'),
    ("pipx_metadata.json", "{not json"),
    ("pipx_metadata.json", json.dumps({"main_package": {"package": "another-app"}})),
])
def test_an_unreadable_or_foreign_marker_falls_back_to_this_pythons_pip(prefix, name, text):
    (prefix / name).write_text(text, encoding="utf-8")
    assert errors.install_mode() in ("pip", "uv")      # uv: this env's INSTALLER file
    cmd = errors.install_command("report")
    assert cmd.endswith('"rapid-mmm[report]"') and f'"{sys.executable}"' in cmd


MERIDIAN_ON_3_15 = [("google-meridian", "python_version < \"3.14\" and extra == \"meridian\"")]


@pytest.fixture
def on_python_3_15(prefix, monkeypatch):
    """This rapid-mmm on Python 3.15, where Meridian's packages can't install."""
    monkeypatch.setattr(errors, "running_python", lambda: (3, 15))
    monkeypatch.setattr(errors, "_extra_requirements",
                        lambda extra: MERIDIAN_ON_3_15 if extra == "meridian" else [])
    monkeypatch.setattr(errors, "install_mode", lambda: "pip")
    return prefix


def _meridian_message():
    return errors.missing_extra("meridian", "rapid-mmm-fit").message


def _common(text):
    assert "only on Python 3.12 or 3.13, and this rapid-mmm runs on Python 3.15" in text, text
    for part in ("What happened:", "Why:", "What to do:"):
        assert part in text, text


@pytest.mark.parametrize("platform, steps", [
    ("win32", ["py -3.13 -m venv .venv-meridian",
               '.venv-meridian\\Scripts\\python.exe -m pip install "rapid-mmm[meridian]"']),
    ("darwin", ["python3.13 -m venv .venv-meridian",
                '.venv-meridian/bin/python -m pip install "rapid-mmm[meridian]"']),
    ("linux", ["python3.13 -m venv .venv-meridian",
               '.venv-meridian/bin/python -m pip install "rapid-mmm[meridian]"'])])
def test_meridian_on_3_15_with_pip_gives_the_versions_and_the_exact_commands(on_python_3_15, monkeypatch,
                                                                             platform, steps):
    monkeypatch.setattr(errors, "platform_name", lambda: platform)
    text = _meridian_message()
    _common(text)
    for s in steps:
        assert s in text, (s, text)
    assert "https://www.python.org/downloads/" in text
    assert "Activate.ps1" not in text and "activate" not in text.replace("no need to activate", "")


def test_meridian_on_3_15_as_a_uv_tool_reinstalls_on_3_13_keeping_its_extras(on_python_3_15, monkeypatch):
    (on_python_3_15 / "uv-receipt.toml").write_text(receipt(["diagnose", "report"]), encoding="utf-8")
    monkeypatch.setattr(errors, "install_mode", lambda: "uv-tool")
    text = _meridian_message()
    _common(text)
    assert 'uv tool install --python 3.13 "rapid-mmm[diagnose,meridian,report]"' in text, text


def test_meridian_on_3_15_in_a_uv_environment(on_python_3_15, monkeypatch):
    monkeypatch.setattr(errors, "install_mode", lambda: "uv")
    text = _meridian_message()
    _common(text)
    assert 'uv venv --python 3.13 .venv-meridian, then uv pip install --python .venv-meridian ' \
           '"rapid-mmm[meridian]"' in text, text


def test_the_hb_fit_command_names_the_hb_extra_before_any_fitting(tmp_path, monkeypatch):
    """v0.12: rapid-mmm-fit-hb checks the checkout and the data gate first
    (they need no hb packages) and the hb extra at the start of the fit,
    before the config is parsed or PyMC loads."""
    from rapid_mmm import hb_export
    monkeypatch.setattr(errors, "_extra_requirements",
                        lambda extra: [("no-such-package-for-this-test", "")] if extra == "hb" else [])
    monkeypatch.setattr(hb_export, "parse_hb_config",
                        lambda *a, **k: pytest.fail("parsed the config without the hb extra"))
    from pathlib import Path
    c = Path(__file__).resolve().parents[1] / "data" / "business_c"
    config = json.loads((c / "configs" / "hb_before.json").read_text(encoding="utf-8"))
    config["csv_path"] = str(c / "weekly.csv")
    cfg = tmp_path / "fit.json"
    cfg.write_text(json.dumps(config), encoding="utf-8")
    with pytest.raises(errors.MissingExtra) as e:
        hb_export.main_fit(["--config", str(cfg), "--out", str(tmp_path / "out")])
    assert "rapid-mmm-fit-hb needs the hb extra" in e.value.what
    assert "no-such-package-for-this-test" in e.value.what


def test_no_marker_gives_the_full_path_pip_form(prefix):
    if errors.install_mode() == "uv":
        pytest.skip("this test environment's rapid-mmm was installed by uv pip")
    call = "& " if sys.platform == "win32" else ""
    assert errors.install_command("report") == f'{call}"{sys.executable}" -m pip install "rapid-mmm[report]"'


@pytest.mark.parametrize("platform, start", [("win32", '& "'), ("darwin", '"'), ("linux", '"')])
def test_a_quoted_program_starts_with_powershells_call_operator(prefix, monkeypatch, platform, start):
    """v0.12 audit, 47: `"C:\\...\\python.exe" -m pip install ...` is a string
    to PowerShell, which answers "Unexpected token '-m'"."""
    from rapid_mmm.cli import doctor
    monkeypatch.setattr(errors, "platform_name", lambda: platform)
    monkeypatch.setattr(errors, "install_mode", lambda: "pip")
    for command in (errors.install_command("report"), doctor._upgrade_command("pip")):
        assert command.startswith(f"{start}{sys.executable}\" -m pip install "), command


@pytest.mark.skipif(sys.platform != "win32", reason="Windows PowerShell only")
def test_powershell_can_run_the_command_as_printed(prefix, monkeypatch):
    """The real shell parses it; pip is asked for its help, so nothing is installed."""
    import subprocess
    monkeypatch.setattr(errors, "install_mode", lambda: "pip")
    command = errors.install_command("report") + " --help"
    done = subprocess.run(["powershell", "-NoProfile", "-Command", command],
                          capture_output=True, text=True, timeout=120)
    assert done.returncode == 0 and "pip install" in done.stdout, done.stderr
