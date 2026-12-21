"""The model's A/A-style placebo check: the committed records
(data/business_<x>/aa_check/<engine>.json, written by
scripts/aa_model_check.py) are what their inputs give, and their verdicts
follow from their own numbers and the criteria fixed before any fit
(docs/design/aa_checks.md part 2)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

import aa_model_check as amc  # noqa: E402
from test_portable_paths import LOCAL_PATH  # noqa: E402

from rapid_mmm import fake_channel  # noqa: E402
from rapid_mmm.derived_data import sha256  # noqa: E402

RECORDS = sorted((ROOT / "data").glob("business_*/aa_check/*.json"))


def test_records_exist_for_e_and_f_and_both_engines_only():
    got = sorted((p.parent.parent.name, p.stem) for p in RECORDS)
    assert got == [("business_e", "hb"), ("business_e", "pymc"),
                   ("business_f", "hb"), ("business_f", "pymc")]


@pytest.fixture(params=RECORDS, ids=lambda p: f"{p.parent.parent.name}-{p.stem}")
def record(request):
    path = request.param
    return path, json.loads(path.read_text(encoding="utf-8"))


def test_the_record_records_no_local_path(record):
    path, _ = record
    assert not LOCAL_PATH.search(path.read_text(encoding="utf-8"))


def test_the_fake_channel_rebuilds_from_the_business_data(record):
    """The data is the record's source, byte for byte, and the fake channel
    rebuilds from it with the recorded seed to the file that was fitted."""
    _, rec = record
    b = rec["build"]
    source = ROOT / b["source_file"]
    assert sha256(source.read_bytes()) == b["source_sha256"]
    text = source.read_bytes().replace(b"\r\n", b"\n").decode("utf-8")
    built = fake_channel.add_fake_channel(text, source_column=b["rebuild"]["source_column"],
                                          seed=b["rebuild"]["seed"], block=b["rebuild"]["block"])
    assert sha256(built.encode("utf-8")) == b["built_sha256"]
    # The first seed from 0 that passes the business's bound, fixed before any fit.
    assert b["limit"] == amc.LIMITS[rec["business"]]
    assert b["seeds_tried"] == b["rebuild"]["seed"] + 1
    assert b["max_abs_correlation"] <= b["limit"]
    assert max(abs(v) for v in b["correlations"].values() if v is not None) == b["max_abs_correlation"]
    assert b["config_changes"]["prior_gate"].startswith("off for these fits only")


def test_the_verdicts_follow_from_the_numbers(record):
    _, rec = record
    fake, crit = rec["fake_channel"], rec["criteria"]
    if rec["health"] not in ("PASS", "REVIEW"):
        assert set(crit.values()) == {None} and rec["not_judged"]
        return
    assert crit["P1"] == (fake["median_roi"] <= fake["prior_median_roi"])
    assert crit["P2"] == (fake["share_ci90"][0] < amc.SHARE_LIMIT)
    assert crit["P3"] == all(v["moved_sds"] <= 1 for v in rec["real_channels"].values())
    for v in rec["real_channels"].values():
        assert v["moved_sds"] == pytest.approx(abs(v["aa_median"] - v["shipped_median"])
                                               / v["shipped_sd"], abs=2e-3)


def test_every_real_channel_is_compared(record):
    _, rec = record
    cfg = json.loads((ROOT / "data" / rec["business"] / "configs" / f"{rec['engine']}.json")
                     .read_text(encoding="utf-8"))
    assert set(rec["real_channels"]) == set(cfg["channel_columns"].values())


def test_the_shipped_figures_are_what_the_script_reads_from_the_shipped_export(record):
    """P3's shipped side is recomputed from the committed export, so a change
    to how the script reads ROI draws (curve point, median, sd) fails here."""
    import statistics
    _, rec = record
    shipped = amc._roi_draws(ROOT / "data" / rec["business"] / amc.ENGINES[rec["engine"]][1])
    assert set(shipped) == set(rec["real_channels"])
    for ch, v in rec["real_channels"].items():
        assert round(statistics.median(shipped[ch]), 4) == v["shipped_median"]
        assert round(statistics.stdev(shipped[ch]), 4) == v["shipped_sd"]


def test_roi_draws_reads_the_national_curve_at_the_spend_run(tmp_path):
    """Only national rows at the spend in channel_summary.csv count: not the
    other curve points, not a region's rows."""
    (tmp_path / "channel_summary.csv").write_text(
        "channel,spend,incremental_outcome,roi,mroi,geo\n"
        "tv,100.0,150.0,1.5,1.0,\ntv,40.0,80.0,2.0,1.0,north\n", encoding="utf-8")
    rows = ["channel,draw,spend,incremental_outcome,geo"]
    for d, roi in enumerate((1.0, 2.0, 4.0)):
        rows += [f"tv,{d},25.0,{25 * roi * 3},", f"tv,{d},100.0,{100 * roi},",
                 f"tv,{d},300.0,{300 * roi * 0.5},", f"tv,{d},100.0,{100 * roi * 9},north"]
    (tmp_path / "response_curve_draws.csv").write_text("\n".join(rows) + "\n", encoding="utf-8")
    assert amc._roi_draws(tmp_path) == {"tv": [1.0, 2.0, 4.0]}


def test_the_record_keeps_the_health_it_is_judged_on(record):
    _, rec = record
    h = rec["health_detail"]
    assert h["status"] == rec["health"]
    assert h["max_r_hat"] is not None and h["max_r_hat_parameter"]
    assert rec["shipped_health"] in ("PASS", "REVIEW")
    # REVIEW must say why.
    assert (rec["health"] == "PASS") == (not [c for c in h["checks_not_passed"]
                                              if c["status"] != "PASS"])
