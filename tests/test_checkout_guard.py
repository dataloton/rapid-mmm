"""Fits stop when rapid_mmm comes from another checkout (two runs on
2026-12-09 imported the package from the wrong one): rapid_mmm.checkout for
the fit commands, scripts/checkout_guard.py for the fit scripts."""

from __future__ import annotations

import importlib
import os
import subprocess
import sys
from pathlib import Path

import pytest

from rapid_mmm.checkout import checkout_root, require_checkout

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import checkout_guard  # noqa: E402


def fake_checkout(folder: Path, git_file: bool = False) -> Path:
    """A folder that looks like a rapid-mmm checkout (a worktree when git_file)."""
    (folder / "src" / "rapid_mmm").mkdir(parents=True)
    (folder / "src" / "rapid_mmm" / "__init__.py").write_text("", encoding="utf-8")
    (folder / "pyproject.toml").write_text('[project]\nname = "rapid-mmm"\n', encoding="utf-8")
    if git_file:
        (folder / ".git").write_text("gitdir: elsewhere\n", encoding="utf-8")
    else:
        (folder / ".git").mkdir()
    (folder / "data").mkdir()
    (folder / "data" / "fit.json").write_text("{}", encoding="utf-8")
    return folder


def test_checkout_root_finds_checkouts_and_worktrees(tmp_path):
    a = fake_checkout(tmp_path / "a")
    b = fake_checkout(tmp_path / "b", git_file=True)
    assert checkout_root(a / "data" / "fit.json") == a.resolve()
    assert checkout_root(b / "data") == b.resolve()
    assert checkout_root(tmp_path) is None
    assert checkout_root(ROOT / "data" / "business_d" / "configs" / "hb.json") == ROOT.resolve()


def test_require_checkout_stops_on_another_checkouts_package(tmp_path):
    a, b = fake_checkout(tmp_path / "a"), fake_checkout(tmp_path / "b")
    cfg = a / "data" / "fit.json"
    assert require_checkout(cfg, a / "src" / "rapid_mmm" / "__init__.py") == a.resolve()
    with pytest.raises(SystemExit, match="imported from .*belongs to the checkout"):
        require_checkout(cfg, b / "src" / "rapid_mmm" / "__init__.py")
    # Not inside any checkout (a client's own folder): not checked.
    (tmp_path / "loose.json").write_text("{}", encoding="utf-8")
    assert require_checkout(tmp_path / "loose.json", b / "src" / "rapid_mmm" / "__init__.py") is None
    # The package this suite imports is this checkout's.
    assert require_checkout(ROOT / "data" / "business_d" / "configs" / "hb.json") == ROOT.resolve()


@pytest.mark.parametrize("module", ["hb_export", "pymc_export", "meridian_export", "robyn_export"])
def test_every_fit_command_checks_before_reading_the_config(tmp_path, module):
    """A config inside another checkout: the fit command stops before reading
    it (the config here is '{}', so anything past the guard fails differently)."""
    try:
        mod = importlib.import_module(f"rapid_mmm.{module}")
    except ImportError as e:
        pytest.skip(f"{module} needs {e.name}")
    other = fake_checkout(tmp_path / "other")
    with pytest.raises(SystemExit, match="Stopped: rapid_mmm was imported from"):
        mod.main_fit(["--config", str(other / "data" / "fit.json"), "--out", str(tmp_path / "out")])


def test_script_guard(tmp_path):
    a, b = fake_checkout(tmp_path / "a"), fake_checkout(tmp_path / "b")
    script = a / "scripts" / "fit.py"
    assert checkout_guard.require(str(script), str(a / "src" / "rapid_mmm" / "__init__.py")) == a
    with pytest.raises(SystemExit, match="fit.py lives in"):
        checkout_guard.require(str(script), str(b / "src" / "rapid_mmm" / "__init__.py"))


@pytest.mark.parametrize("script", ["business_c_meridian.py", "business_d_meridian.py",
                                    "numpyro_timing.py", "hb_coverage.py"])
def test_fit_scripts_stop_at_start_up_on_another_checkout(tmp_path, script):
    """Run each fit script with another checkout's rapid_mmm first on the path.
    hb_coverage puts its own src first, so it imports the right package and
    gets past the guard (to --help); the others must stop."""
    other = fake_checkout(tmp_path / "other")
    env = {**os.environ, "PYTHONPATH": str(other / "src")}
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / script), "--help"],
                       cwd=tmp_path, env=env, capture_output=True, text=True, timeout=120)
    if script == "hb_coverage.py":
        assert r.returncode == 0 and "Stopped" not in r.stderr, r.stderr[-500:]
    else:
        assert r.returncode != 0 and "Stopped: rapid_mmm was imported from" in r.stderr, r.stderr[-500:]
