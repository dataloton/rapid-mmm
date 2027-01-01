"""The experiment registry: storage, revisions, validation and the
calibration each engine pulls from it."""

import json
import math

import pytest

from rapid_mmm import registry
from rapid_mmm.errors import UserValueError

GEOS_T = ["g01", "g02", "g03", "g04"]
GEOS_C = ["g05", "g06", "g07", "g08"]


def go_dark(**over):
    rec = {
        "id": "c-tv-go-dark", "design_type": "go_dark", "channel": "tv",
        "outcome": "revenue", "currency": "USD",
        "start_date": "2026-07-06", "end_date": "2026-08-24", "weeks": 8,
        "geos": {"treatment": GEOS_T, "control": GEOS_C},
        "spend": {"x": {"g01": 4000, "g02": 3000, "g03": 2000, "g04": 1000},
                  "delta_x": {"g01": -4000, "g02": -3000, "g03": -2000, "g04": -1000}},
        "lift": {"estimate": -96000.0, "se": 16000.0, "ci": [-122000, -70000],
                 "ci_level": 0.9, "method": "pyfixest", "structural_sd": 12000.0},
        "analysis": {"verdict": "agree"},
        "source": "simulated",
    }
    rec.update(over)
    return rec


def factorial(**over):
    rec = {
        "id": "c-tv-search-factorial", "design_type": "factorial", "channels": ["tv", "search"],
        "start_date": "2026-07-06", "end_date": "2026-08-24", "weeks": 8,
        "geos": {"a_on_b_on": ["g01", "g02"], "a_on_b_off": ["g03", "g04"],
                 "a_off_b_on": ["g05", "g06"], "a_off_b_off": ["g07", "g08"]},
        "spend": {"tv": {"x": {"g01": 1000, "g02": 1000, "g03": 1000, "g04": 1000},
                         "delta_x": {"g01": -1000, "g02": -1000, "g03": -1000, "g04": -1000}},
                  "search": {"x": {"g01": 500, "g02": 500, "g05": 500, "g06": 500},
                             "delta_x": {"g01": -500, "g02": -500, "g05": -500, "g06": -500}}},
        "interaction": {"estimate": 8000.0, "se": 4000.0},
        "analysis": {"verdict": "agree"},
    }
    rec.update(over)
    return rec


def test_round_trip_and_revisions(tmp_path):
    a = registry.register(tmp_path, go_dark(), now="2026-12-08T10:00:00Z")
    assert a["revision"] == 1 and a["registered_at"] == "2026-12-08T10:00:00Z"
    assert registry.get(tmp_path, "c-tv-go-dark") == a
    # The file is plain, sorted-free JSON with LF endings (git-friendly).
    raw = (tmp_path / "c-tv-go-dark.json").read_bytes()
    assert b"\r\n" not in raw and json.loads(raw)["id"] == "c-tv-go-dark"
    # Registering the same record again changes nothing.
    assert registry.register(tmp_path, go_dark(), now="2026-12-09T10:00:00Z") == a
    # A changed estimate is a new revision; the old one is kept.
    b = registry.register(tmp_path, go_dark(lift={**go_dark()["lift"], "estimate": -90000.0}),
                          now="2026-12-09T10:00:00Z")
    assert b["revision"] == 2
    assert b["history"][0]["revision"] == 1
    assert b["history"][0]["record"]["lift"]["estimate"] == -96000.0
    listed = registry.list_experiments(tmp_path)
    assert [r["id"] for r in listed] == ["c-tv-go-dark"] and listed[0]["revision"] == 2
    assert registry.list_experiments(tmp_path, channel="search") == []


@pytest.mark.parametrize("change, message", [
    ({"id": "Bad Id"}, "id must be"),
    ({"design_type": "holdout"}, "design_type"),
    ({"end_date": "2026-01-01"}, "before start_date"),
    ({"weeks": 0}, "weeks"),
    ({"geos": {"treatment": GEOS_T, "control": ["g01"]}}, "more than one group"),
    ({"spend": {"x": {"g01": 1}, "delta_x": {"g01": 0}}}, "changed no spend"),
    ({"spend": {"x": {"g99": 1}, "delta_x": {"g99": -1}}}, "aren't in the test"),
    ({"lift": {"estimate": 1.0, "se": 0}}, "se must be positive"),
])
def test_validation(change, message):
    with pytest.raises(ValueError, match=message):
        registry.validate(go_dark(**change))


@pytest.mark.parametrize("key", ["x", "delta_x"])
def test_a_treated_region_missing_from_the_spend_is_refused_by_name(key):
    """v0.12 audit, 4: the return is the lift over every treated region
    divided by the spend change, so one left out of delta_x made an ROI of
    1.0 read 2.0. A region whose spend didn't change is written as 0."""
    spend = {k: dict(v) for k, v in go_dark()["spend"].items()}
    del spend[key]["g03"]
    with pytest.raises(UserValueError) as e:
        registry.validate(go_dark(spend=spend))
    assert "g03" in e.value.what and f"spend.{key}" in e.value.what
    assert "g01" not in e.value.what and "0" in e.value.next_step
    spend[key]["g03"] = 0
    assert registry.validate(go_dark(spend=spend))["spend"][key]["g03"] == 0


def test_a_factorial_names_the_channel_whose_spend_misses_a_region():
    spend = json.loads(json.dumps(factorial()["spend"]))
    del spend["search"]["delta_x"]["g05"]
    with pytest.raises(UserValueError) as e:
        registry.validate(factorial(spend=spend))
    assert "spend.search.delta_x" in e.value.what and "g05" in e.value.what


def test_a_record_registered_before_the_check_isnt_calibrated_on():
    """Files written by 0.11 aren't validated again when they are read."""
    rec = {**go_dark(), "revision": 1}
    assert registry.matching([rec], ["tv"])[0] == [rec]
    spend = {"x": rec["spend"]["x"], "delta_x": {"g01": -4000, "g02": -3000}}
    used, notes = registry.matching([{**rec, "spend": spend}], ["tv"])
    assert used == []
    assert len(notes) == 1 and "g03, g04" in notes[0] and "not used" in notes[0]
    spend = {"x": {"g01": 4000}, "delta_x": rec["spend"]["delta_x"]}         # x counts too
    used, notes = registry.matching([{**rec, "spend": spend}], ["tv"])
    assert used == [] and "g02, g03, g04" in notes[0]


def test_an_older_factorial_that_misses_a_region_isnt_calibrated_on():
    rec = {**factorial(), "revision": 1}
    channels = rec["channels"]
    assert registry.matching([rec], channels)[0] == [rec]
    spend = json.loads(json.dumps(rec["spend"]))
    del spend["search"]["delta_x"]["g05"]
    used, notes = registry.matching([{**rec, "spend": spend}], channels)
    assert used == [] and "g05" in notes[0]


def test_factorial_needs_four_groups_and_two_channels():
    with pytest.raises(ValueError, match="every group"):
        registry.validate(factorial(geos={**factorial()["geos"], "a_off_b_off": []}))
    with pytest.raises(ValueError, match="two different channels"):
        registry.validate(factorial(channels=["tv", "tv"]))
    assert registry.validate(factorial())["design_type"] == "factorial"


def test_matching_skips_out_of_scope_tests_with_reasons():
    recs = [dict(go_dark(), revision=1)]
    found, notes = registry.matching(recs, ["tv", "search"], ("2026-01-01", "2026-12-31"),
                                     geos=GEOS_T + GEOS_C)
    assert len(found) == 1 and notes == []
    found, notes = registry.matching(recs, ["tv"], ("2027-01-01", "2027-12-31"))
    assert not found and "outside the data period" in notes[0]
    found, notes = registry.matching(recs, ["tv"], None, geos=["g01"])
    assert not found and "geos the model doesn't have" in notes[0]
    found, notes = registry.matching(recs, ["search"], None)
    assert not found and notes == [
        "experiment c-tv-go-dark (revision 1) tested a channel that isn't in the fit config: tv; "
        "not used. If the channel was renamed, register the test again under its new name."]
    disagree = [dict(go_dark(analysis={"verdict": "disagree"}), revision=1)]
    found, notes = registry.matching(disagree, ["tv"], None)
    assert not found and "disagree" in notes[0]


@pytest.mark.parametrize("configured, missing", [
    (["tv"], "search"), (["search"], "tv"), (["other"], "tv, search")])
def test_matching_names_only_missing_channels_in_a_factorial(configured, missing):
    rec = dict(factorial(), revision=2)
    found, notes = registry.matching([rec], configured)
    assert found == []
    (note,) = notes
    if configured == ["other"]:
        assert note == ("experiment c-tv-search-factorial (revision 2) tested channels that aren't "
                        "in the fit config: tv, search; not used. If they were renamed, "
                        "register the test again under their new names.")
    else:
        assert note == (f"experiment c-tv-search-factorial (revision 2) tested a channel that isn't "
                        f"in the fit config: {missing}; not used. If the channel was renamed, "
                        "register the test again under its new name.")
    assert registry.matching([rec], rec["channels"]) == ([rec], [])


def test_a_single_method_result_never_calibrates():
    """Calibration needs both methods to agree: a revision analysed by one
    method alone is a readout, even if it reached the registry. A record
    entered by hand (no analysis block) is a manual decision and is used."""
    one = [dict(go_dark(analysis={"verdict": "single_method"}), revision=2)]
    found, notes = registry.matching(one, ["tv"], None)
    assert not found and "only one analysis method ran" in notes[0]
    by_hand = {k: v for k, v in go_dark().items() if k != "analysis"}
    found, notes = registry.matching([dict(by_hand, revision=1)], ["tv"], None)
    assert len(found) == 1 and notes == []
    pending = [dict({k: v for k, v in go_dark().items() if k != "lift"}, revision=1)]
    found, notes = registry.matching(pending, ["tv"], None)
    assert not found and "no analysed lift" in notes[0]


def test_meridian_gets_an_roi_prior_with_structural_se():
    rec = dict(go_dark(), revision=3)
    # A go-dark reaches Meridian as lift / spend only on the named plain route.
    assert registry.calibration_for("meridian", [rec], ["tv", "search"])["tests"] == []
    out = registry.calibration_for("meridian", [rec], ["tv", "search"], meridian_plain=True)
    (t,) = out["tests"]
    spend_change = -10000 * 8
    assert t["roi"] == pytest.approx(-96000 / spend_change)  # 1.2
    assert t["standard_error"] == pytest.approx(math.hypot(16000, 12000) / 80000)
    assert t["total_spend"] == 80000
    assert out["used"] == [{"id": "c-tv-go-dark", "revision": 3}]
    assert out["notes"] == []
    scale_up = dict(go_dark(design_type="scale_up"), revision=1)
    assert "conservative" in registry.calibration_for("meridian", [scale_up], ["tv"])["notes"][0]


def test_national_lift_row_is_weekly_and_keeps_the_tests_precision():
    rec = dict(go_dark(), revision=1)
    (row,) = registry.calibration_for("robyn", [rec], ["tv"])["tests"]
    assert row["delta_x"] == -10000 and row["x"] == 10000
    assert row["delta_y"] == pytest.approx(-96000 / 8)
    assert row["sigma"] == pytest.approx(math.hypot(16000, 12000) / 8)
    (row,) = registry.calibration_for("pymc", [rec], ["tv"], national_x={"tv": 50000})["tests"]
    assert row["x"] == 50000


def test_geo_rows_split_the_lift_and_carry_exactly_the_tests_information():
    rec = dict(go_dark(), revision=1)
    rows = registry.calibration_for("hb", [rec], ["tv"], geos=GEOS_T + GEOS_C)["tests"]
    assert [r["geo"] for r in rows] == GEOS_T
    assert sum(r["delta_y"] for r in rows) == pytest.approx(-96000 / 8)
    # The rows' variances add up to the test's variance of the weekly total.
    assert sum(r["sigma"] ** 2 for r in rows) == pytest.approx((math.hypot(16000, 12000) / 8) ** 2)
    assert rows[0]["delta_y"] / rows[3]["delta_y"] == pytest.approx(4.0)  # by spend change


def test_factorial_feeds_hb_synergy_only():
    rec = dict(factorial(), revision=1)
    hb = registry.calibration_for("hb", [rec], ["tv", "search"])
    assert hb["tests"] == [] and len(hb["synergy"]) == 1
    s = hb["synergy"][0]
    assert s["channels"] == ["tv", "search"] and s["geos"] == ["g01", "g02"]
    assert s["lift_per_week"] == pytest.approx(1000.0)
    assert s["sigma_per_week"] == pytest.approx(500.0)
    for engine in ("meridian", "pymc", "robyn"):
        out = registry.calibration_for(engine, [rec], ["tv", "search"])
        assert out["tests"] == [] and out["synergy"] == [] and "no synergy term" in out["notes"][0]


def test_registry_location(tmp_path):
    assert registry.registry_dir({"MMM_EXPERIMENTS": str(tmp_path)}) == tmp_path
    (tmp_path / "models.json").write_text('{"m": "m"}', encoding="utf-8")
    assert registry.registry_dir({"MMM_DATA_DIR": str(tmp_path)}) == tmp_path.resolve() / "experiments"
