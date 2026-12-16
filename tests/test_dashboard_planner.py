"""The dashboard's scenario planner as a reader sees it once a slider moves
(tests/js/page_text.js): when total spend changes, what is left after the
extra spend stands beside the change in revenue (v0.12 audit, 49).
"""

from __future__ import annotations

from dataclasses import replace

import pytest

from dashboard_helpers import node, read_page  # noqa: F401  (node is a fixture)
from rapid_mmm.dashboard import build_payload, write_page
from rapid_mmm.models import DEFAULT_DATA_DIR, ModelSet


@pytest.fixture(scope="module")
def models():
    ms = ModelSet.from_env({"MMM_DATA_DIR": str(DEFAULT_DATA_DIR)})
    return {n: ms.get(n) for n in ("meridian", "robyn")}


def planner(node, folder, r, slide) -> str:
    page = write_page(build_payload(ModelSet({"m": r})), folder)
    return " | ".join(read_page(node, page, slide=slide)["tabs"]["scenario"]["visible"])


def test_extra_spend_shows_what_is_left_after_it(node, models, tmp_path):
    r = models["meridian"]
    text = planner(node, tmp_path, r, {"tv": r.channels["tv"].spend + 50_000})
    assert "After the extra spend" in text and "P(gain after spend)" in text
    assert "After the extra" in text and "before the cost of the products sold" in text
    assert "−$9.6k" in text or "−$9,558" in text, text


def test_robyn_counts_its_models_after_spend(node, models, tmp_path):
    r = models["robyn"]
    text = planner(node, tmp_path, r, {"tv": r.channels["tv"].spend + 50_000})
    assert "Models with a gain after spend" in text and f"of {r.n_draws} models" in text
    assert "P(gain after spend)" not in text


def test_todays_spend_shows_no_net_figure(node, models, tmp_path):
    text = planner(node, tmp_path, models["meridian"], {})
    assert "After the extra spend" not in text and "P(gain after spend)" not in text


def test_an_outcome_that_isnt_money_says_spend_cant_be_taken_off(node, models, tmp_path):
    r = replace(models["meridian"], outcome="orders")
    text = planner(node, tmp_path, r, {"tv": r.channels["tv"].spend + 50_000})
    assert "isn't recorded as revenue" in text and "After the extra spend" not in text
