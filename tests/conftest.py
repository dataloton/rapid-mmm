"""Slow real fits run only when asked for by marker, even where their
engine is installed: ``pytest -m robyn`` (about two minutes in R) and
``pytest -m arima`` (statsmodels)."""

import pytest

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
