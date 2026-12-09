"""Thread pinning and the NumPyro sampler's fallback."""

from __future__ import annotations

import json
import os
import subprocess
import sys

import pytest
from pathlib import Path

from rapid_mmm import speed


def test_pin_threads_sets_defaults_and_respects_choices():
    env = {}
    assert speed.pin_threads(env) == {k: "1" for k in speed.THREAD_VARS}
    env = {"OMP_NUM_THREADS": "4"}
    assert speed.pin_threads(env)["OMP_NUM_THREADS"] == "4"
    env = {"RAPID_MMM_THREADS": "auto"}
    speed.pin_threads(env)
    assert "OMP_NUM_THREADS" not in env


@pytest.mark.parametrize("module", ["rapid_mmm.hb_export", "rapid_mmm.pymc_export"])
def test_fit_commands_pin_threads_before_numpy_loads(module):
    code = (f"import os, sys; from {module} import main_fit\n"
            "try:\n    main_fit(['--help'])\nexcept SystemExit:\n    pass\n"
            "import json; print(json.dumps([os.environ.get('OMP_NUM_THREADS'), "
            "os.environ.get('OPENBLAS_NUM_THREADS'), 'numpy' in sys.modules]))")
    env = {k: v for k, v in os.environ.items() if k not in speed.THREAD_VARS}
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env)
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout.strip().splitlines()[-1]) == ["1", "1", False]


def test_numpyro_falls_back_with_a_note(monkeypatch):
    monkeypatch.setattr(speed, "sampler_available",
                        lambda name, python=None: (name == "pymc", "No module named 'jax'"))
    used, note = speed.resolve_nuts_sampler("numpyro")
    assert used == "pymc"
    assert "isn't usable here" in note and "AVX2" in note and "pymc[jax]" in note
    assert speed.resolve_nuts_sampler("pymc") == ("pymc", None)
    assert speed.resolve_nuts_sampler(None) == ("pymc", None)


def test_numpyro_is_used_when_it_runs(monkeypatch):
    monkeypatch.setattr(speed, "sampler_available", lambda name, python=None: (True, ""))
    assert speed.resolve_nuts_sampler("numpyro") == ("numpyro", None)


def test_unknown_sampler_is_an_error():
    with pytest.raises(ValueError, match="nuts_sampler must be one of"):
        speed.resolve_nuts_sampler("stan")


def test_probe_runs_in_a_child_process():
    """A broken import (as JAX without AVX2 is) fails in the child, not here."""
    speed.sampler_available.cache_clear()
    ok, why = speed.sampler_available("nutpie", python=sys.executable)
    try:
        import nutpie  # noqa: F401
        assert ok
    except ImportError:
        assert not ok and "nutpie" in why
    speed.sampler_available.cache_clear()


def test_jax_gets_one_device_per_chain(monkeypatch):
    env = {}
    speed.host_devices(4, env)
    assert env["XLA_FLAGS"] == "--xla_force_host_platform_device_count=4"
    env = {"XLA_FLAGS": "--xla_force_host_platform_device_count=2 --other"}
    speed.host_devices(4, env)
    assert env["XLA_FLAGS"].startswith("--xla_force_host_platform_device_count=2")
    monkeypatch.setattr(speed, "sampler_available", lambda name, python=None: (True, ""))
    monkeypatch.delenv("XLA_FLAGS", raising=False)
    monkeypatch.delitem(sys.modules, "jax", raising=False)
    assert speed.resolve_nuts_sampler("numpyro", chains=4) == ("numpyro", None)
    assert os.environ["XLA_FLAGS"] == "--xla_force_host_platform_device_count=4"
    monkeypatch.setitem(sys.modules, "jax", object())
    used, note = speed.resolve_nuts_sampler("numpyro", chains=4)
    assert used == "numpyro" and "one after another" in note


def test_timing_script_sets_devices_before_jax_loads():
    import re
    src = (Path(__file__).resolve().parent.parent / "scripts" / "numpyro_timing.py").read_text(
        encoding="utf-8")
    child = src[src.index("CHILD = r'''"):]
    i = child.index("numpyro.set_host_device_count(int(chains))")
    assert i < child.index("from rapid_mmm")
    assert not re.search(r"import (jax|pymc)", child[:i])
