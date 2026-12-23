"""Slow real fits run only when asked for by marker, even where their
engine is installed: ``pytest -m robyn`` (about two minutes in R) and
``pytest -m arima`` (statsmodels)."""

import sys
from pathlib import Path

import pytest

# Tests import scripts/*.py by name. Without this, a file that doesn't add the
# folder itself passes only after one that does, and fails when run alone.
SCRIPTS = str(Path(__file__).resolve().parents[1] / "scripts")
if SCRIPTS not in sys.path:
    sys.path.append(SCRIPTS)


def _forget_models():
    """Empty the server's model cache, if a test has loaded the server."""
    server = sys.modules.get("rapid_mmm.server")
    clear = getattr(getattr(server, "get_models", None), "cache_clear", None)
    if clear is not None:                  # a test may have put its own get_models there
        clear()


@pytest.fixture(autouse=True)
def _no_models_from_another_test():
    """`server.get_models` caches the first models it loads for the whole
    process. monkeypatch puts MMM_DATA_DIR back after a test, not that cache,
    so the next test file got the last one's models."""
    _forget_models()
    yield
    _forget_models()


@pytest.fixture(autouse=True)
def _user_folder_in_tmp(tmp_path_factory, monkeypatch):
    """No test writes to the real user data folder (logs, the samples'
    registry): RAPID_MMM_HOME points into pytest's temporary folder unless
    a test sets its own."""
    monkeypatch.setenv("RAPID_MMM_HOME", str(tmp_path_factory.mktemp("rapid-mmm-home")))
    # Nor to the folder outside AppData that Windows shares with a Store
    # app: a doctor test made an empty one in the real home folder, which
    # would have moved this computer's own user folder.
    errors = sys.modules.get("rapid_mmm.errors")
    if errors is None:
        from rapid_mmm import errors
    monkeypatch.setattr(errors, "shared_home",
                        lambda: tmp_path_factory.getbasetemp() / "no-shared-home" / ".rapid-mmm")
    registry = sys.modules.get("rapid_mmm.registry")
    if registry is not None:
        registry.take_move_notes()         # a notice left by an earlier test never leaks into this one


OPT_IN = ("robyn", "arima", "hb", "pyfixest", "causalpy", "pymc_fit", "timing")
# Why each is opt-in, as its skip says; a real fit unless named here.
NOT_A_FIT = {"timing": "a wall-clock check, which a slow runner can fail"}

# REQUIRE_CORE=1 (CI, every Python): the core tests must run, so a skip fails
# unless its reason is one of these: an engine or optional extra that isn't
# installed, a real fit that runs only by marker, a git-ignored file, or a
# test that only applies elsewhere. Anything else (numpy, pandas, mcp,
# reportlab missing, say) means core tests didn't run there.
import os
import re

ALLOWED_SKIPS = re.compile("|".join([
    r"real \w+ fit; run with pytest -m",
    r"a wall-clock check, which a slow runner can fail; run with pytest -m timing",
    r"needs (PyMC|PyMC-Marketing|pymc-marketing|xarray|arviz)\b",
    r"could not import '(pymc|pymc_marketing|meridian|arviz|pytensor|pytensor\.tensor|xarray|openpyxl"
    r"|tensorflow|jax|statsmodels|pyfixest|causalpy)'",
    r"is git-ignored and not in this checkout",
    r"is a git-ignored saved fit, not here",
    r"is installed here",             # a test of the advice shown when an engine is missing
    r"installed by uv pip",
    r"GitHub's x86 runners have AVX2",
    r"no sampler numbers",
    r"extra can't install on Python",
    # The real shell isn't there elsewhere. On Windows these tests must run.
    *([] if os.name == "nt" else [r"Windows PowerShell only"]),
]))


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    rep = outcome.get_result()
    if os.environ.get("REQUIRE_CORE") != "1" or not rep.skipped or hasattr(rep, "wasxfail"):
        return
    reason = rep.longrepr[2] if isinstance(rep.longrepr, tuple) else str(rep.longrepr)
    if not ALLOWED_SKIPS.search(reason):
        rep.outcome = "failed"
        rep.longrepr = (f"REQUIRE_CORE=1: a core test skipped ({reason}). Install what it needs, "
                        "or add the reason to ALLOWED_SKIPS in tests/conftest.py if it is an engine extra.")


def pytest_collection_modifyitems(config, items):
    selected = config.getoption("-m") or ""
    for marker in OPT_IN:
        if marker in selected:
            continue
        what = NOT_A_FIT.get(marker, f"real {marker} fit")
        skip = pytest.mark.skip(reason=f"{what}; run with pytest -m {marker}")
        for item in items:
            if item.get_closest_marker(marker):
                item.add_marker(skip)
