"""The data check never reads clean about something it didn't look at
(v0.12 audit, 26-30): a channel switched on only during a test, a
misspelled driver, undated events, one region, and Meridian's
reach-and-frequency channels."""
from __future__ import annotations

import json

import pytest

np = pytest.importorskip("numpy")
pd = pytest.importorskip("pandas")

from test_diagnose import BASE, CLEAN_READINESS, by_check, clean_panel, write  # noqa: E402

from rapid_mmm import diagnose as dg  # noqa: E402
from rapid_mmm.diagnose import readout  # noqa: E402
from rapid_mmm.knowledge import signals  # noqa: E402


def run(tmp_path, df, readiness=None, **cfg):
    config = write(tmp_path, df, **cfg)
    ready = {"schema_version": 1, "answers": {**CLEAN_READINESS["answers"], **(readiness or {})}}
    (config.parent / "readiness.json").write_text(json.dumps(ready), encoding="utf-8")
    return dg.diagnose(config)


# ----------------------------------------------- 26: a driver flat before the test

DATES = sorted(clean_panel()["date"].unique())
START, WEEKS = 100, 6


def with_radio(on_during=0.0, on_before=0.0):
    """The clean panel plus a radio channel that runs for the same amount in
    every region, except north's extra during the test."""
    df = clean_panel()
    week = df["date"].map({d: i for i, d in enumerate(DATES)})
    df["radio_spend"] = np.where(week < 60, 1000.0, on_before)
    during = (week >= START) & (week < START + WEEKS) & (df["geo"] == "north")
    df.loc[during, "radio_spend"] += on_during
    return df


def radio_test(tmp_path, df, **record):
    folder = tmp_path / "tests"
    folder.mkdir(parents=True)
    rec = {"id": "tv-dark", "design_type": "go_dark", "channel": "tv", "start_date": DATES[START],
           "weeks": WEEKS, "geos": {"treatment": ["north"], "control": ["south", "east", "west"]},
           "lift": {"pct": {"estimate": -8.0}}, **record}
    (folder / "tv-dark.json").write_text(json.dumps(rec), encoding="utf-8")
    config = write(tmp_path / "d", df, channel_columns={**{f"{c}_spend": c for c in BASE},
                                                        "radio_spend": "radio"})
    return by_check(dg.diagnose(config, experiments=folder))["experiments.tv-dark"]


def test_a_channel_switched_on_only_during_the_test_is_found(tmp_path):
    c = radio_test(tmp_path, with_radio(on_during=5000.0))
    assert c["status"] == "warn"
    assert "Radio was the same as in the other regions" in c["finding"]
    assert c["details"]["changed_from_flat"] == {"radio": 5000.0}
    assert "driver_moved" in c["details"]["found"]


def test_a_channel_flat_before_and_during_the_test_passes(tmp_path):
    c = radio_test(tmp_path, with_radio(on_during=0.0))
    assert "changed_from_flat" not in c["details"] and "driver_moved" not in c["details"]["found"]


TWO = {"treatment": ["north", "south"], "control": ["east"]}


def test_a_test_in_several_regions_is_read_against_its_own_controls(tmp_path):
    """0.12.2: only a one-region test was read, so the designs
    design_experiment proposes could never be validated."""
    c = radio_test(tmp_path / "quiet", with_radio(), geos=TWO)
    assert c["status"] != "not applicable" and "test in 2 regions" in c["finding"]
    assert "changed_from_flat" not in c["details"]
    c = radio_test(tmp_path / "moved", with_radio(on_during=5000.0), geos=TWO)
    assert c["details"]["changed_from_flat"] == {"radio": 2500.0}       # north's extra, over two regions
    # West isn't in the test: a change there is no part of the readout.
    df = with_radio()
    week = df["date"].map({d: i for i, d in enumerate(DATES)})
    df.loc[(week >= START) & (df["geo"] == "west"), "radio_spend"] = 9000.0
    assert "changed_from_flat" not in radio_test(tmp_path / "west", df, geos=TWO)["details"]


def test_a_treated_region_the_data_dont_have_isnt_read(tmp_path):
    c = radio_test(tmp_path, with_radio(), geos={"treatment": ["north", "nowhere"], "control": ["east"]})
    assert c["status"] == "not applicable" and "don't have them all" in c["finding"]


@pytest.mark.parametrize("control", [["zz", "yy"], [], ["east", "zz"]])
def test_controls_the_data_dont_have_are_never_replaced(tmp_path, control):
    """It compared with every other region instead, and could pass."""
    c = radio_test(tmp_path, with_radio(), geos={"treatment": ["north", "south"], "control": control})
    assert c["status"] == "warn" and "control regions" in c["finding"]
    assert "driver_z" not in c["details"]


@pytest.mark.parametrize("geos,weeks,extra", [
    (["north"], WEEKS, {}), (["north", "south"], WEEKS, {}),
    (["north", "south"], WEEKS + 2, {"measured_weeks": WEEKS + 2}),
    (["north", "south"], WEEKS + 2, {"cooldown_weeks": 2})])         # it left these two weeks out
def test_the_percentage_lift_is_worked_out_when_the_record_has_only_the_total(tmp_path, geos, weeks, extra):
    """analyze_experiment records the total lift: its tests read "not
    applicable" (0.12.2). Every treated region and every measured week."""
    df = with_radio()
    week = df["date"].map({d: i for i, d in enumerate(DATES)})
    seen = df.loc[(week >= START) & (week < START + weeks) & df["geo"].isin(geos), "revenue"].sum()
    c = radio_test(tmp_path, df, lift={"estimate": -seen / 9, "se": 1.0},      # seen is 90% of what it would be
                   geos={"treatment": geos, "control": ["east", "west"]}, **extra)
    assert c["status"] != "not applicable" and c["details"]["lift_pct"] == -10.0
    assert c["details"]["window"] == {"readout": weeks, "record": weeks}
    assert len(c["details"]["readout_weeks"]["post"]) == weeks


@pytest.mark.parametrize("other", [{"outcome": "orders"}, {"outcome": "revenue", "currency": "EUR"}])
def test_a_lift_in_other_units_gives_no_percentage(tmp_path, other):
    c = radio_test(tmp_path, with_radio(), lift={"estimate": -2000.0, "se": 1.0}, **other)
    assert c["status"] == "not applicable" and "percentage" in c["finding"]


def test_rounding_in_a_flat_driver_isnt_a_change():
    """0.1 + 0.2 in one region and 0.3 in the others differ in the last bit."""
    weeks = range(20)
    w = pd.DataFrame([{"t": t, "geo": g, "revenue": 100.0 + t + i, "x": 0.1 + 0.2 if i else 0.3}
                      for i, g in enumerate("abc") for t in weeks])
    w.loc[(w["t"] >= 12) & (w["geo"] == "a"), "x"] = 0.1 + 0.2
    out = readout.check(w, region="a", start=12, pre=list(range(4, 12)), post=list(range(12, 18)),
                        drivers=["x"])
    assert out["driver_z"] == {"x": None} and "changed_from_flat" not in out


def test_a_driver_with_no_values_around_the_test_is_named(tmp_path):
    df = with_radio()
    df["awareness"] = 50.0
    week = df["date"].map({d: i for i, d in enumerate(DATES)})
    df.loc[week >= START, "awareness"] = np.nan
    folder = tmp_path / "t"
    folder.mkdir()
    (folder / "tv-dark.json").write_text(json.dumps(
        {"id": "tv-dark", "design_type": "go_dark", "channel": "tv", "start_date": DATES[START],
         "weeks": WEEKS, "geos": {"treatment": ["north"], "control": ["south"]},
         "lift": {"pct": {"estimate": -8.0}}}), encoding="utf-8")
    config = write(tmp_path / "d", df, diagnosis={"mediators": ["awareness"]})
    c = by_check(dg.diagnose(config, experiments=folder))["experiments.tv-dark"]
    assert c["status"] == "warn" and "couldn't be checked" in c["finding"] and "awareness" in c["finding"].lower()
    assert c["details"]["not_checked"] == ["awareness"]
    json.dumps(c, allow_nan=False)


def test_a_test_with_no_other_region_isnt_called_clean(tmp_path):
    df = with_radio()
    c = radio_test(tmp_path, df[df["geo"] == "north"])
    assert c["status"] == "warn" and "other region" in c["finding"]


def test_the_signal_fires_on_a_change_from_flat():
    chk = {"window": {"readout": 6, "record": 6}, "lift_pct": -8.0, "pre_gap_drift_pct": 0.1,
           "driver_z": {"radio": None}}
    assert signals.readout_confounded(chk)["values"]["found"] == []
    sig = signals.readout_confounded({**chk, "changed_from_flat": {"radio": 5000.0}})
    assert sig["fired"] and sig["values"]["found"] == ["driver_moved"]
    assert "radio" in sig["detail"]


# ------------------------------------------------------- 27: names that aren't columns

CONTROLS = ["price", "temperature", "holiday"]


def test_a_misspelled_driver_is_named_and_the_anomaly_check_isnt_clean(tmp_path):
    res = run(tmp_path, clean_panel(), diagnosis={"drivers": [*CONTROLS, "distribtion"]})
    c = by_check(res)
    assert c["structure.declared_columns"]["status"] == "warn"
    assert "distribtion" in c["structure.declared_columns"]["finding"]
    assert c["anomalies"]["status"] == "warn" and "distribtion" in c["anomalies"]["finding"]
    assert c["anomalies"]["details"]["ran"] is True
    assert res["verdict"] == "ready with caution"


@pytest.mark.parametrize("key", ["mediators", "monthly"])
def test_a_misspelled_mediator_or_monthly_column_is_named(tmp_path, key):
    c = by_check(run(tmp_path, clean_panel(), diagnosis={key: ["awarness"]}))["structure.declared_columns"]
    assert c["status"] == "warn" and "awarness" in c["finding"] and key in c["finding"]


def test_a_misspelled_control_blocks(tmp_path):
    """The fit would stop on it."""
    res = run(tmp_path, clean_panel(), control_columns=["price", "temprature", "holiday"])
    c = by_check(res)["structure.declared_columns"]
    assert c["status"] == "block" and "temprature" in c["finding"] and res["verdict"] == "not ready"


def test_no_finding_when_every_name_is_a_column(tmp_path):
    res = run(tmp_path, clean_panel(), diagnosis={"drivers": CONTROLS, "monthly": ["price"]})
    assert "structure.declared_columns" not in by_check(res)


# ------------------------------------------------------- 28: undated events

@pytest.mark.parametrize("question, item", [
    ("business_events", {"what": "a warehouse strike"}),
    ("business_events", {"what": "a warehouse strike", "last_week": "2024-01-01"}),
    ("data_quirks", {"what": "a warehouse strike", "kind": "tracking_break"})])
def test_an_undated_event_is_said_not_dropped(tmp_path, question, item):
    res = run(tmp_path, clean_panel(), {question: [item]})
    c = by_check(res)["readiness.questionnaire"]
    assert c["status"] == "warn" and "a warehouse strike" in c["finding"] and "no date" in c["finding"]
    assert "usable" not in c["finding"]
    assert [u["what"] for u in c["details"]["undated"]] == ["a warehouse strike"]


def test_a_dated_event_still_passes(tmp_path):
    res = run(tmp_path, clean_panel(), {"business_events": [{"what": "a strike", "first_week": DATES[5]}]})
    assert by_check(res)["readiness.questionnaire"]["status"] == "pass"


def test_the_questionnaire_tool_passes_the_undated_event_on(tmp_path):
    from rapid_mmm.diagnose import questionnaire
    config = write(tmp_path, clean_panel())
    out = questionnaire.session(config, {"business_events": [{"what": "a warehouse strike"}]})
    assert out["status"] == "saved" and "a warehouse strike" in out["questionnaire_check"]["finding"]


# ------------------------------------------------------- 29: one region

def one_region(spike=1.0):
    df = clean_panel()
    df = df[df["geo"] == "north"].reset_index(drop=True)
    df.loc[80, "revenue"] *= spike
    return df


@pytest.mark.parametrize("spike", [1.0, 10.0])
def test_one_region_isnt_called_clean(tmp_path, spike):
    res = run(tmp_path, one_region(spike))
    c = by_check(res)["anomalies"]
    assert c["status"] == "warn" and "couldn't run" in c["finding"] and "one region" in c["finding"]
    assert c["details"]["ran"] is False and res["verdict"] != "ready"


def test_a_design_is_told_the_anomaly_check_didnt_run(tmp_path):
    rep = dg.anomaly_report(write(tmp_path, one_region()))
    assert rep["ran"] is False and "one region" in rep["reason"]


def test_the_same_spike_is_found_with_four_regions(tmp_path):
    df = clean_panel()
    df.loc[80, "revenue"] *= 10
    assert by_check(run(tmp_path, df))["anomalies"]["details"]["events"]


# ------------------------------------------------------- 30: reach and frequency

def meridian(tmp_path, df, *, rf_map=True, **extra):
    df = df.assign(video_reach=df["social_spend"] * 10, video_freq=1.5)
    coords = {"time": "date", "geo": "geo", "kpi": "revenue", "controls": CONTROLS,
              "media": ["tv_spend", "search_spend"], "media_spend": ["tv_spend", "search_spend"],
              "reach": ["video_reach"], "frequency": ["video_freq"], "rf_spend": ["social_spend"], **extra}
    cfg = {"coord_to_columns": coords, "media_spend_to_channel": {"tv_spend": "tv", "search_spend": "search"}}
    if rf_map:
        cfg["rf_spend_to_channel"] = {"social_spend": "video"}
    return write(tmp_path, df, date_column=None, geo_column=None, target_column=None,
                 channel_columns=None, control_columns=None, **cfg)


def test_a_reach_and_frequency_channel_is_checked_like_the_others(tmp_path):
    df = clean_panel()
    df.loc[3, "social_spend"] = -5.0
    res = dg.diagnose(meridian(tmp_path, df))
    assert res["data"]["channels"] == ["tv", "search", "video"]
    assert by_check(res)["structure.values"]["details"]["negative_spend"] == {"video": 1}


def test_without_a_mapping_the_spend_column_names_the_channel(tmp_path):
    assert dg.diagnose(meridian(tmp_path, clean_panel(), rf_map=False))["data"]["channels"][-1] == "social_spend"


def test_media_without_spend_is_named_as_not_checked(tmp_path):
    df = clean_panel().assign(emails=1.0, blog_reach=1.0, blog_freq=1.0, loyalty=0.0)
    config = meridian(tmp_path, df, organic_media=["emails"], organic_reach=["blog_reach"],
                      organic_frequency=["blog_freq"], non_media_treatments=["loyalty"])
    c = by_check(dg.diagnose(config))["structure.not_checked"]
    assert c["status"] == "warn"
    for name in ("emails", "blog_reach", "loyalty"):
        assert name in c["finding"]


def test_a_national_meridian_config_is_checked(tmp_path):
    df = clean_panel()
    config = meridian(tmp_path, df[df["geo"] == "north"].drop(columns="geo"), geo=None)
    raw = json.loads(config.read_text(encoding="utf-8"))
    del raw["coord_to_columns"]["geo"]
    config.write_text(json.dumps(raw), encoding="utf-8")
    res = dg.diagnose(config)                # refused until 0.12.3
    assert res["verdict"] == "ready with caution" and res["data"]["channels"] == ["tv", "search", "video"]
