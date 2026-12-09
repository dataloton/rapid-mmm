"""ROI is switch-off ROI everywhere; revenue splits stay additive.

Switch-off ROI (channel off for the whole period, synergy included) is what
ROI, mROI, compare_models, the MTA cross-check and budget decisions use.
Contributions and every revenue split keep each channel's own effect plus a
separate synergy line, so they add up to the total. Switch-off outcomes
overlap by the synergy, so they must never be summed.
"""

from __future__ import annotations

import csv
import shutil
from pathlib import Path

import pytest

from rapid_mmm.export_common import write_export
from rapid_mmm.results import ROI_DEFINITION, MMMResults

ROOT = Path(__file__).resolve().parent.parent
MERIDIAN = ROOT / "data" / "meridian_sample"   # supplied tv x search synergy
HB = ROOT / "data" / "hb" / "hb_sample"        # estimated tv x search synergy


@pytest.fixture(params=[MERIDIAN, HB], ids=["supplied", "estimated"])
def model(request) -> MMMResults:
    return MMMResults.load(request.param)


def test_contributions_plus_synergy_plus_baseline_equal_the_total(model):
    c = model.channel_contribution()
    parts = (sum(x["incremental_outcome"] for x in c["channels"])
             + sum(x["incremental_outcome"] for x in c["interactions"])
             + c["baseline_outcome"])
    assert parts == pytest.approx(c["total_outcome"], rel=1e-9)
    shares = (sum(x["share_of_total"] for x in c["channels"])
              + sum(x["share_of_total"] for x in c["interactions"]) + c["baseline_share"])
    assert shares == pytest.approx(1.0, rel=1e-9)
    # Each channel's contribution is its own effect, not its switch-off outcome.
    for x in c["channels"]:
        assert x["incremental_outcome"] == model.channels[x["channel"]].incremental_outcome


def test_switch_off_outcomes_are_never_summed(model):
    """Summing switch-off outcomes would count each synergy twice."""
    s = model.summary()
    switch_off = sum(model.channel_roi(n)["incremental_outcome"] for n in model.list_channels())
    own = sum(c.incremental_outcome for c in model.channels.values())
    syn = sum(i.lift for i in model.interactions)
    assert syn != 0
    assert s["total_incremental_outcome"] == pytest.approx(own + syn)
    # The pair's switch-off outcomes overlap by exactly the synergy.
    assert switch_off == pytest.approx(own + 2 * syn)
    assert s["total_incremental_outcome"] != pytest.approx(switch_off)


def test_switch_off_roi_is_own_effect_plus_synergy_and_labelled(model):
    syn = sum(i.lift for i in model.interactions)
    for n in ("tv", "search"):
        c = model.channels[n]
        roi = model.channel_roi(n)
        assert roi["roi_definition"] == "switch_off"
        assert roi["roi"] == pytest.approx((c.incremental_outcome + syn) / c.spend)
        assert roi["own_effect"]["roi"] == c.roi   # the exported column, rounded to 4 dp
        assert c.roi == pytest.approx(c.incremental_outcome / c.spend, abs=5e-5)
        assert "Not comparable with other engines" in roi["own_effect"]["label"]
    social = model.channel_roi("social")
    assert social["roi"] == pytest.approx(model.channels["social"].roi)
    assert "own_effect" not in social       # no synergy: one ROI, nothing to label


def test_switch_off_mroi_matches_the_budget_scenarios(model):
    """mROI is the change in the scenarios' total outcome per extra unit."""
    from rapid_mmm.results import MROI_STEP
    cur = model._current_spend()
    for n in ("tv", "search"):
        new = {**cur, n: cur[n] * (1 + MROI_STEP)}
        want = (model._total(new) - model._total(cur)) / (cur[n] * MROI_STEP)
        got = model.channel_roi(n)["mroi"]
        if model.channels[n].switch_off_mroi is None:
            assert got == pytest.approx(want, rel=1e-9)


def test_hb_switch_off_columns_are_written_and_read(tmp_path):
    shutil.copytree(MERIDIAN, tmp_path / "m")
    m = MMMResults.load(tmp_path / "m")
    with (tmp_path / "m" / "channel_summary.csv").open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        if r["channel"] == "tv":
            r.update(switch_off_outcome=270000.0, switch_off_roi=1.35, switch_off_mroi=0.5)
    info = {"model_name": "x", "outcome": m.outcome, "currency": m.currency,
            "period": m.period, "total_outcome": m.total_outcome,
            "baseline_outcome": m.baseline_outcome}
    out = write_export({"model_info": info, "channel_summary": rows,
                        "response_curves": [], "interactions": [
                            {"channel_a": "tv", "channel_b": "search", "lift": 30000.0,
                             "source": "estimated"}]}, tmp_path / "w")
    header = (out / "channel_summary.csv").read_text(encoding="utf-8").splitlines()[0]
    assert header.endswith("switch_off_outcome,switch_off_roi,switch_off_mroi")
    r = MMMResults.load(out)
    assert r.channel_roi("tv")["roi"] == pytest.approx(1.35)
    assert r.channel_roi("tv")["mroi"] == pytest.approx(0.5)


def test_the_definition_is_stated():
    assert ROI_DEFINITION.startswith("Switch-off ROI")
    assert "synergy" in ROI_DEFINITION
