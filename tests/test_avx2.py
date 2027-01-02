"""Meridian is never loaded on a CPU without AVX2: every route stops first
with a three-part message.

Meridian's x86 libraries (jaxlib, TensorFlow) are built for AVX2. Without it
the import fails, or the process is stopped with an illegal instruction,
which in the MCP server would take every tool down. On this laptop (AMD
FX-9590, no AVX2) `import meridian` raised jaxlib's RuntimeError and
`import tensorflow` failed to load its DLL; neither killed the process, but
other builds and CPUs can. The CPU check is stubbed here, so the tests run
the same on any machine.
"""

from __future__ import annotations

import os
import subprocess
import sys

import pytest

from rapid_mmm import commands, errors


@pytest.fixture
def no_avx2(monkeypatch):
    """An x86 CPU whose system says it lacks AVX2."""
    monkeypatch.setattr(errors, "machine_name", lambda: "amd64")
    monkeypatch.setattr(errors, "cpu_avx2", lambda: False)
    monkeypatch.setattr(errors, "_sysctl", lambda name: None)


@pytest.fixture
def meridian_never_loads(monkeypatch):
    """Fails the test if anything reaches Meridian's own code."""
    import rapid_mmm.meridian_export as mx

    def boom(*a, **k):
        raise AssertionError("Meridian's code ran on a CPU without AVX2")
    for name in ("main_fit", "main_export", "build_model"):
        monkeypatch.setattr(mx, name, boom)


def _is_the_avx2_message(text: str):
    for part in ("What happened:", "Why:", "What to do:"):
        assert part in text, text
    assert "lacks AVX2" in text, text
    assert "PyMC-Marketing, Robyn or hb" in text and "Colab or a Linux machine with AVX2" in text, text
    assert "engines.md#if-this-computer-lacks-avx2" in text, text
    assert "Traceback" not in text and "isn't installed" not in text, text


# ---------------------------------------------------------------- every route

@pytest.mark.parametrize("command, entry", [("rapid-mmm-fit", commands.fit_meridian),
                                            ("rapid-mmm-export", commands.export_meridian)])
def test_the_commands_stop_before_loading_meridian(no_avx2, meridian_never_loads, monkeypatch, capsys,
                                                    command, entry):
    monkeypatch.setattr(sys, "argv", [command, "--config", "fit_config.json", "--out", "results"])
    with pytest.raises(SystemExit) as stop:
        entry()
    assert stop.value.code == 1
    _is_the_avx2_message(capsys.readouterr().err)


def test_the_python_api_stops_before_importing_meridian(no_avx2):
    import rapid_mmm.meridian_export as mx
    with pytest.raises(errors.UserRuntimeError) as err:
        mx.build_model({})
    _is_the_avx2_message(err.value.message)


def test_an_mcp_tool_that_needs_meridian_stops_before_running(no_avx2):
    from mcp.server.mcpserver.exceptions import ToolError
    ran = []
    tool = errors.mcp_guard(lambda: ran.append(1), extra="meridian")
    with pytest.raises(ToolError) as err:
        tool()
    assert ran == []
    _is_the_avx2_message(str(err.value))


def test_jaxlibs_own_error_is_explained_not_reported_as_a_bug():
    raw = RuntimeError("This version of jaxlib was built using AVX2 instructions, which your CPU "
                       "and/or operating system do not support.")
    found = errors.explain(raw, "rapid-mmm-fit")
    assert not isinstance(found, errors.BugReport)
    _is_the_avx2_message(found.message)


def test_the_cpu_comes_before_the_python_version(no_avx2, monkeypatch):
    """On Python 3.15 without AVX2, a 3.13 environment wouldn't help: say AVX2."""
    monkeypatch.setattr(errors, "running_python", lambda: (3, 15))
    with pytest.raises(errors.UserRuntimeError) as err:
        errors.require_extra("meridian", "rapid-mmm-fit")
    _is_the_avx2_message(err.value.message)


def test_doctor_and_start_get_it_up_front(no_avx2):
    cant = errors.engines_this_python_cant_run()
    assert "meridian" in cant
    _is_the_avx2_message(cant["meridian"])


def test_a_cpu_with_avx2_goes_on_to_the_usual_checks(monkeypatch):
    monkeypatch.setattr(errors, "machine_name", lambda: "amd64")
    monkeypatch.setattr(errors, "cpu_avx2", lambda: True)
    assert errors.avx2_problem("rapid-mmm-fit") is None
    assert "meridian" not in errors.engines_this_python_cant_run() or \
        "lacks AVX2" not in errors.engines_this_python_cant_run()["meridian"]


# ---------------------------------------------------------------- asking each system

@pytest.mark.parametrize("answer, expected", [(1, True), (0, False)])
def test_windows_asks_the_processor_feature_query(answer, expected):
    asked = []
    assert errors._windows_avx2(lambda f: asked.append(f) or answer, build=19045) is expected
    assert asked == [40]                   # PF_AVX2_INSTRUCTIONS_AVAILABLE


def test_windows_before_2004_cant_say():
    assert errors._windows_avx2(lambda f: 0, build=18363) is None


@pytest.mark.parametrize("flags, expected", [
    ("fpu vme sse sse2 avx fma avx2 bmi2", True),
    ("fpu vme sse sse2 avx fma bmi1", False)])     # an FX-9590: AVX, no AVX2
def test_linux_reads_the_cpu_flags(flags, expected):
    assert errors._linux_avx2(f"processor\t: 0\nflags\t\t: {flags}\n") is expected
    assert errors._linux_avx2("processor\t: 0\n") is None


@pytest.mark.parametrize("value, expected", [("1", True), ("0", False), (None, None)])
def test_an_intel_mac_asks_sysctl(monkeypatch, value, expected):
    monkeypatch.setattr(errors, "_sysctl", lambda name: value if name == "hw.optional.avx2_0" else None)
    assert errors._mac_avx2() is expected


def test_apple_silicon_and_arm_linux_arent_checked(monkeypatch):
    monkeypatch.setattr(errors, "cpu_avx2", lambda: False)
    for machine in ("arm64", "aarch64"):
        monkeypatch.setattr(errors, "machine_name", lambda m=machine: m)
        assert errors.avx2_problem("rapid-mmm-fit") is None


def test_x86_python_under_rosetta_points_to_a_native_python(monkeypatch):
    monkeypatch.setattr(errors, "machine_name", lambda: "x86_64")
    monkeypatch.setattr(errors, "platform_name", lambda: "darwin")
    monkeypatch.setattr(errors, "_sysctl", lambda name: {"hw.optional.avx2_0": "0",
                                                          "sysctl.proc_translated": "1"}.get(name))
    problem = errors.avx2_problem("rapid-mmm-fit")
    _is_the_avx2_message(problem.message)
    assert "native Apple Silicon (arm64) Python" in problem.message


@pytest.mark.parametrize("returncode, stderr, expected", [
    (0, "", None),                                  # jax loads: no problem
    (3221225501, "", "stop"),                        # 0xC000001D, illegal instruction on Windows
    (-4, "", "stop"),                                # SIGILL
    (1, "RuntimeError: ... built using AVX2 instructions ...", "stop"),
    (1, "ModuleNotFoundError: something else", None)])
def test_when_the_system_cant_say_jax_is_tried_in_a_separate_process(monkeypatch, returncode, stderr,
                                                                    expected):
    monkeypatch.setattr(errors, "machine_name", lambda: "amd64")
    monkeypatch.setattr(errors, "cpu_avx2", lambda: None)
    errors._jax_loads_in_a_child.cache_clear()
    import importlib.util
    monkeypatch.setattr(importlib.util, "find_spec", lambda name: object())
    calls = []

    def run(cmd, **kw):
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, returncode, "", stderr)
    monkeypatch.setattr(errors.subprocess, "run", run)
    try:
        problem = errors.avx2_problem("rapid-mmm-fit")
    finally:
        errors._jax_loads_in_a_child.cache_clear()
    assert calls and calls[0][0] == sys.executable and calls[0][-1] == "import jax"
    assert (problem is not None) == (expected == "stop")


@pytest.mark.skipif(not os.environ.get("GITHUB_ACTIONS"), reason="GitHub's x86 runners have AVX2")
def test_a_github_runner_has_avx2():
    if errors.machine_name() in errors._X86:
        assert errors.cpu_avx2() is True


@pytest.mark.parametrize("processor, matters", [("amd64", True), ("x86_64", True), ("arm64", False), ("aarch64", False)])
def test_only_intel_and_amd_need_it(monkeypatch, processor, matters):
    """The wizard's page says "not needed" for the others."""
    monkeypatch.setattr(errors, "machine_name", lambda: processor)
    monkeypatch.setattr(errors, "cpu_avx2", lambda: False)
    assert errors.avx2_matters() == matters == (errors.avx2_problem("the meridian engine") is not None)
