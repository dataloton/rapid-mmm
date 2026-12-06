"""The real Robyn fit takes about two minutes in R, so it runs only when
asked for with ``pytest -m robyn``, even where R is installed."""

import pytest


def pytest_collection_modifyitems(config, items):
    if "robyn" in (config.getoption("-m") or ""):
        return
    skip = pytest.mark.skip(reason="real Robyn fit; run with pytest -m robyn")
    for item in items:
        if "robyn" in item.keywords and item.get_closest_marker("robyn"):
            item.add_marker(skip)
