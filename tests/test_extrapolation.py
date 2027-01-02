"""Scenarios and the optimiser flag spend outside the observed weekly range.

A budget scenario scales every week of a channel's spend by scenario /
current, so its implied average on-air week is that ratio times the observed
mean on-air week. It's compared with the lowest and highest weekly spend in
the training weeks: national for a national answer, the geo's own for a geo.
"""

from __future__ import annotations

import csv
import json
import shutil
from dataclasses import replace
from pathlib import Path

import pytest

from rapid_mmm.export_common import spend_range, stamp_spend_range
from rapid_mmm.results import MMMResults

ROOT = Path(__file__).resolve().parent.parent
MERIDIAN = ROOT / "data" / "meridian_sample"
HB = ROOT / "data" / "hb" / "hb_sample"

RANGE = {"weeks": 10, "weeks_on": 10, "mean_on_week": 100.0,
         "min_on_week": 80.0, "max_week": 120.0}


@pytest.fixture
def model() -> MMMResults:
    r = MMMResults.load(MERIDIAN)
    return replace(r, spend_range={"search": dict(RANGE),
                                   "tv": {**RANGE, "weeks_on": 6}})   # tv has off weeks


def _row(out, ch):
    return next(r for r in out["channels"] if r["channel"] == ch)


@pytest.mark.parametrize("factor, direction", [
    (1.19, None), (1.21, "above"),        # highest week 120 = mean 100 x 1.20
    (0.81, None), (0.79, "below"),        # lowest week 80 = mean 100 x 0.80
])
def test_just_inside_and_just_outside_the_observed_range(model, factor, direction):
    cur = model.channels["search"].spend
    out = model.run_scenario({"search": cur * factor})
    row = _row(out, "search")
    if direction is None:
        assert "extrapolation" not in row and "extrapolation_note" not in out
    else:
        ext = row["extrapolation"]
        assert ext["direction"] == direction
        assert ext["implied_mean_weekly_spend"] == pytest.approx(100 * factor)
        assert ext["observed_weekly_range"] == [80.0, 120.0]
        assert "prior" in ext["note"]
        assert out["extrapolation_note"].startswith("search:")


def test_switching_off_is_outside_only_for_a_channel_never_off(model):
    out = model.run_scenario({"search": 0.0, "tv": 0.0})
    assert _row(out, "search")["extrapolation"]["direction"] == "below"
    assert "never off" in _row(out, "search")["extrapolation"]["note"]
    assert "extrapolation" not in _row(out, "tv")        # tv was off in 4 of 10 weeks


def test_unchanged_spend_and_unrecorded_ranges_are_not_flagged(model):
    assert "extrapolation_note" not in model.run_scenario({})
    out = model.run_scenario({"social": model.channels["social"].spend * 3})
    assert "extrapolation" not in _row(out, "social")    # no range recorded


def test_the_optimiser_carries_the_flags(model):
    out = model.optimize_budget(max_change_pct=0.3)
    for row in out["channels"]:
        ratio = row["scenario_spend"] / row["current_spend"]
        flagged = "extrapolation" in row
        if row["channel"] == "search":
            assert flagged == (ratio > 1.2 + 1e-9 or ratio < 0.8 - 1e-9)


def test_ranges_come_from_training_weeks_and_each_geo(tmp_path):
    csv_path = tmp_path / "w.csv"
    rows = []
    for i, d in enumerate(["2026-01-05", "2026-01-12", "2026-01-19", "2026-01-26"]):
        for g, k in (("a", 1.0), ("b", 3.0)):
            spend = 10_000.0 if d == "2026-01-26" else (i + 1) * 10 * k   # last week: holdout
            rows.append({"date": d, "geo": g, "tv": 0.0 if i == 0 else spend, "y": 1})
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    rng = spend_range(csv_path, "date", {"tv": "tv"}, "geo",
                      exclude=[["2026-01-26", "2026-01-26"]])
    assert rng["national"]["tv"] == {"weeks": 3, "weeks_on": 2, "mean_on_week": 100.0,
                                     "min_on_week": 80.0, "max_week": 120.0}
    assert rng["geo"]["a"]["tv"]["max_week"] == 30.0
    assert rng["geo"]["b"]["tv"]["max_week"] == 90.0

    # Stamped into an export, a geo model checks each geo against its own range.
    out = tmp_path / "hb"
    shutil.copytree(HB, out)
    info = json.loads((out / "model_info.json").read_text(encoding="utf-8"))
    (out / "model_info.json").write_text(json.dumps(info), encoding="utf-8")
    cfg = {"csv_path": str(csv_path), "date_column": "date", "geo_column": "geo",
           "channel_columns": {"tv": "tv"},
           "holdout": {"dates": [["2026-01-26", "2026-01-26"]]}}
    stamp_spend_range(out, cfg)
    info = json.loads((out / "model_info.json").read_text(encoding="utf-8"))
    assert info["spend_range"]["tv"]["max_week"] == 120.0
    assert info["spend_range_weeks"] == "training weeks only (holdout excluded)"
    r = MMMResults.load(out)
    geo = r.geos[next(iter(r.geos))]
    assert geo.spend_range == {}          # hb sample's geos aren't a and b
    info["spend_range_geo"] = {g: {"tv": dict(RANGE)} for g in r.geos}
    (out / "model_info.json").write_text(json.dumps(info), encoding="utf-8")
    r = MMMResults.load(out)
    g = next(iter(r.geos))
    tv = r.geos[g].channels["tv"].spend
    assert r.geos[g].run_scenario({"tv": tv * 1.21})["channels"][-1]["channel"] == "tv"
    row = _row(r.geos[g].run_scenario({"tv": tv * 1.21}), "tv")
    assert row["extrapolation"]["direction"] == "above"
    assert "extrapolation" not in _row(r.geos[g].run_scenario({"tv": tv * 1.19}), "tv")


def test_curve_shape_signals_reach_scenario_messages(model):
    shaped = replace(model, notes={**model.notes, "curve_shape": {
        "tv": {"spend_levels_ok": False, "contraction_ok": True, "status": "not identifiable"},
        "search": {"spend_levels_ok": True, "contraction_ok": False,
                   "status": "weakly identified"}}})
    tv, se = shaped.channels["tv"].spend, shaped.channels["search"].spend
    small = shaped.run_scenario({"tv": tv * 1.05, "search": se * 1.1})
    assert _row(small, "tv")["curve_shape"]["signal"] == "spend_levels"   # any move
    assert "don't trust predictions at other spend levels" in small["curve_shape_note"]
    assert "curve_shape" not in _row(small, "search")                     # small move: fine
    big = shaped.run_scenario({"search": se * 1.25})
    assert _row(big, "search")["curve_shape"]["signal"] == "contraction"
    assert "This check doesn't cover the return itself; see its grade." in big["curve_shape_note"]
    assert "curve_shape_note" not in shaped.run_scenario({})
    assert "curve_shape" not in _row(model.run_scenario({"tv": tv * 1.5}), "tv")  # no notes
