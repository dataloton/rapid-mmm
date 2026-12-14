"""Slow real fits run only when asked for by marker, even where their
engine is installed: ``pytest -m robyn`` (about two minutes in R) and
``pytest -m arima`` (statsmodels)."""

import pytest


@pytest.fixture(autouse=True)
def _user_folder_in_tmp(tmp_path_factory, monkeypatch):
    """No test writes to the real user data folder (logs, the samples'
    registry): RAPID_MMM_HOME points into pytest's temporary folder unless
    a test sets its own."""
    monkeypatch.setenv("RAPID_MMM_HOME", str(tmp_path_factory.mktemp("rapid-mmm-home")))
    import sys
    registry = sys.modules.get("rapid_mmm.registry")
    if registry is not None:
        registry.take_move_notes()         # a notice left by an earlier test never leaks into this one


OPT_IN = ("robyn", "arima", "hb", "pyfixest", "causalpy", "pymc_fit")


def pytest_collection_modifyitems(config, items):
    selected = config.getoption("-m") or ""
    for marker in OPT_IN:
        if marker in selected:
            continue
        skip = pytest.mark.skip(reason=f"real {marker} fit; run with pytest -m {marker}")
        for item in items:
            if item.get_closest_marker(marker):
                item.add_marker(skip)
