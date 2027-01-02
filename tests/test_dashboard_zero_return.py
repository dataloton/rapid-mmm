"""The dashboard of a model that finds no gain from any channel (issue 123).

The client report stops on such a run and points to the dashboard, so the
page may not name a best channel, a largest contributor or a channel to put
more money into. A run with one channel above zero reads as it always did.
The runs are copies of business F's Robyn fit, with their returns set.
"""
from __future__ import annotations

import copy
import json
import re

import pytest

from dashboard_helpers import ROOT, embedded, node, read_page  # noqa: F401
from rapid_mmm import dashboard, i18n
from rapid_mmm.models import ModelSet
from test_zero_return import CHANNELS, run_file

ZERO = dict.fromkeys(CHANNELS, 0.0)
BELOW = dict.fromkeys(CHANNELS, -0.2)
ONE_ABOVE = {c: 0.0 for c in CHANNELS if c != "tv"}
ONE_ABOVE_REST_BELOW = {c: -0.2 for c in CHANNELS if c != "tv"}
NOTHING_ABOVE = {"zero": ZERO, "below": BELOW, "some of each": {"tv": 0.0, "olv": -0.1, "search": 0.0, "social": -0.3}}
RANKS = re.compile("highest ROI|largest media contributor|most into|closest to saturation|rise before they fall")


@pytest.fixture(scope="module")
def said(tmp_path_factory):
    """The page's sentences about a run, each run built once."""
    done = {}

    def build(returns, orders=False):
        key = (tuple(returns.items()), orders)
        if key not in done:
            run = run_file(tmp_path_factory.mktemp("run"), returns)
            if orders:
                info = run.parent / "robyn_fit" / "model_info.json"
                info.write_text(json.dumps({**json.loads(info.read_text(encoding="utf-8")), "outcome": "kpi",
                                            "outcome_column": "orders", "outcome_from": "name"}), encoding="utf-8")
            dashboard.main(["--run", str(run), "--out", str(run.parent / "site"), "--lang", "fr"])
            page = run.parent / "site" / "index.html"
            done[key] = page, embedded(page)["takeaways"]
        return done[key]
    return build


@pytest.mark.parametrize("returns", NOTHING_ABOVE.values(), ids=NOTHING_ABOVE)
def test_no_channel_is_named_when_none_is_above_zero(said, returns):
    t = said(returns)[1]
    assert t["roi"] == "No channel's ROI is above zero in the model."
    assert t["contribution"] == {"robyn_fit": "No channel adds to revenue in the model."}
    assert t["curves"] == {}
    assert t["optimizer"]["robyn_fit"]["0.3"].startswith(
        "Within ±30% per channel, Robyn would raise no channel and leave C$13.47M unspent, for an expected gain of C$")
    assert t["optimizer"]["robyn_fit"]["none"].startswith(
        "With no limit per channel, Robyn would raise no channel and leave C$44.91M unspent, for ")
    assert not RANKS.search(json.dumps(t))


TV_ALONE = {"robyn_fit": (
    "In Robyn, TV is closest to saturation: its next unit of spend returns 1.59, against 1.23 on average. TV's "
    "curve is S-shaped: returns on extra spend rise before they fall, so marginal ROI isn't lowest at the top.")}


def test_a_curve_below_zero_is_left_out_of_the_curves_sentences(said):
    """It named online video, below zero, as the closest to saturation."""
    assert said(ONE_ABOVE_REST_BELOW)[1]["curves"] == TV_ALONE


def test_one_channel_above_zero_reads_as_before(said):
    t = said(ONE_ABOVE)[1]
    assert t["roi"] == "TV has the highest ROI in the model."
    assert t["contribution"] == {"robyn_fit": "Baseline is 93% of revenue; TV is the largest media contributor at 3%."}
    assert t["optimizer"]["robyn_fit"]["0.3"] == (
        "Within ±30% per channel, Robyn would move about C$2.62M out of Paid search and most into TV, for an expected "
        "gain of C$9.98M (a gain in 11 of 13 models). The cautious plan is the same.")
    assert t["curves"] == TV_ALONE


SHOWN = {
    "en": ("No channel's ROI is above zero in the model.", "No channel adds to revenue in the model.",
           "Within ±30% per channel, Robyn would raise no channel and leave C$13.47M unspent, for an expected gain of "
           "C$3.35M (a gain in 9 of 13 models)."),
    "fr": ("Aucun canal n'a un ROI supérieur à zéro dans le modèle.",
           "Aucun canal ne contribue au total (chiffre d'affaires) dans le modèle.",
           "À ±30 % par canal, Robyn n'augmenterait aucun canal et laisserait 13,47 M $CA non dépensés, pour un "
           "gain attendu de 3,35 M $CA (un gain dans 9 modèles sur 13)."),
}


@pytest.mark.parametrize("lang", SHOWN)
def test_the_reader_sees_it_in_both_languages(node, said, lang):  # noqa: F811
    got = read_page(node, said(BELOW)[0], f"?lang={lang}")
    shown = re.sub(r"\s+", " ", " ".join(x for tab in got["tabs"].values() for x in tab["visible"])).replace("’", "'")
    for text in SHOWN[lang]:
        assert text in shown


def test_a_count_goes_by_its_own_name(said):
    assert said(ZERO, orders=True)[1]["contribution"] == {"robyn_fit": "No channel adds to orders in the model."}


# ------------------------------------------------- several models on one page

@pytest.fixture(scope="module")
def three():
    ms = ModelSet.from_env({"MMM_DATA_DIR": str(ROOT / "data")})
    return ms, dashboard.build_payload(ms)


def flat(three, *without) -> dict:
    """The sentences when the models in ``without`` give every channel zero."""
    ms, payload = three
    p = copy.deepcopy(payload)
    for m in without:
        for row in p["per_model"][m]["roi"].values():
            row["roi"] = 0.0
        for row in p["per_model"][m]["contribution"]["channels"]:
            row["incremental_outcome"] = 0.0
    return dashboard.takeaways(ms, p)


def test_a_model_with_nothing_above_zero_is_named_beside_the_others(three):
    before = flat(three)
    assert "No channel" not in before["roi"]
    one = flat(three, "robyn")
    assert one["roi"].startswith(
        "Search has the highest ROI in Meridian and PyMC; no channel's ROI is above zero in Robyn; ")
    assert one["contribution"]["robyn"] == "No channel adds to revenue in Robyn."
    assert one["contribution"]["pymc"] == before["contribution"]["pymc"]
    two = flat(three, "robyn", "pymc")
    assert two["roi"].startswith(
        "Search has the highest ROI in Meridian; no channel's ROI is above zero in PyMC or Robyn; ")


@pytest.mark.parametrize("lang, models, text", [
    ("en", ("pymc", "robyn"), "No channel's ROI is above zero in either model"),
    ("en", ("meridian", "pymc", "robyn"), "No channel's ROI is above zero in any model"),
    ("fr", ("pymc", "robyn"), "Aucun canal n'a un ROI supérieur à zéro, quel que soit le modèle"),
    ("fr", ("meridian", "pymc", "robyn"), "Aucun canal n'a un ROI supérieur à zéro, quel que soit le modèle"),
])
def test_with_several_models_none_of_them_has_one(three, lang, models, text):
    """"In both models" could be read as "one of them has one"."""
    ms = ModelSet({m: three[0].models[m] for m in models}, {})
    with i18n.use(lang):
        t = flat((ms, dashboard.build_payload(ms)), *models)
    assert re.match(re.escape(text) + r"\s?[;.]", t["roi"]), t["roi"]
