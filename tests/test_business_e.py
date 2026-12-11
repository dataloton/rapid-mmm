"""Business E's committed data (data/business_e): the model CSV against the source,
truth.json's definitions, the configs against the plan, and that the
originals are kept byte for byte.

Tests that need the cleaned workbook skip when it is missing (it is
git-ignored; scripts/business_e_generate.py rebuilds it)."""

from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "data" / "business_e"
MAIN = ["tv", "olv", "streaming_video", "social", "search", "pmax", "display_programmatic",
        "radio_print", "ooh_dooh", "crm"]
GROUPS = {"streaming_video": ["ctv", "programmatic_video"],
          "display_programmatic": ["display", "programmatic"],
          "radio_print": ["radio", "print"], "ooh_dooh": ["ooh", "dooh"],
          "crm": ["crm_email", "crm_push", "crm_sms", "crm_inapp"]}


def rows():
    with open(D / "weekly.csv", newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def test_weekly_shape_and_keys():
    r = rows()
    assert len(r) == 624
    assert {x["geo"] for x in r} == {"ontario", "quebec", "west", "atlantic"}
    assert len({(x["date"], x["geo"]) for x in r}) == 624
    for x in r:
        assert float(x["revenue"]) > 0


def rounding_bound(n_members: int) -> float:
    """weekly.csv rounds every value to 4 decimals (scripts/business_e_data.py), so
    each is off by at most 5e-5: a group and its n members differ by at most
    (n + 1) * 5e-5, plus float slack."""
    return (n_members + 1) * 5e-5 + 1e-9


def test_group_columns_are_their_members_sums():
    for x in rows():
        for g, members in GROUPS.items():
            got = float(x[f"{g}_spend"])
            assert abs(got - sum(float(x[f"{m}_spend"]) for m in members)) <= rounding_bound(len(members))
        for ch in ("tv", "olv"):
            parts = [float(x[f"{ch}_{s}_spend"]) for s in ("brand_story", "offer_led", "upper")]
            assert abs(float(x[f"{ch}_spend"]) - sum(parts)) <= rounding_bound(3)


def test_revenue_matches_the_published_model_ready_file():
    """weekly.csv revenue is the clean workbook's net sales summed per region-week,
    which is what the generator's own model-ready file carries."""
    src = D / "source" / "data" / "model_ready" / "mmm_model_data.csv"
    tot = {}
    with open(src, newline="", encoding="utf-8") as f:
        for x in csv.DictReader(f):
            k = (x["time"][:10], x["region"].lower())
            tot[k] = tot.get(k, 0.0) + float(x["net_sales_cad"])
    for x in rows():
        k = (x["date"], x["geo"])
        if k in tot:
            assert float(x["revenue"]) == pytest.approx(tot[k], rel=1e-9)


def test_truth_definitions_and_group_is_not_a_sum():
    t = json.loads((D / "truth.json").read_text(encoding="utf-8"))
    ch = t["roi_split"]["channels"]
    for v in ch.values():
        assert v["switch_off"] == pytest.approx(v["direct"] + v["synergy_in_switch_off"]
                                                + v["brand_in_window"], abs=1e-5)
    g = t["roi_split"]["main_model_inputs"]
    assert set(g) == set(MAIN)
    # TV alone is a one-member group: same figures as the channel
    assert g["tv"]["switch_off"] == pytest.approx(ch["tv"]["switch_off"], abs=1e-6)
    # The video view switches both off together: its switch-off revenue is
    # not the sum of TV's and OLV's (the synergy and brand sums overlap).
    v = t["roi_split"]["video_view"]
    summed = (ch["tv"]["switch_off"] * ch["tv"]["spend_cad"] + ch["olv"]["switch_off"] * ch["olv"]["spend_cad"])
    assert v["switch_off"] * v["spend_cad"] != pytest.approx(summed, rel=1e-3)
    # Effects enter in log units, so removing both own terms together takes a
    # little less revenue than the two removals summed (1 - e^-(a+b) < sum).
    both = v["direct"] * v["spend_cad"]
    apart = ch["tv"]["direct"] * ch["tv"]["spend_cad"] + ch["olv"]["direct"] * ch["olv"]["spend_cad"]
    assert 0.97 * apart < both < apart
    assert t["generator"]["rebuild_check"]["eff_max_abs_error"] < 1e-9


def test_configs_follow_the_plan():
    """Main configs use the 10 grouped inputs, 13-week adstock, Meridian 13 knots
    (12.9 weeks apart over 156 weeks); brand health never a control; calibrated
    configs differ from the main ones only in `experiments`."""
    c = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in (D / "configs").glob("*.json")}
    for e in ("hb", "pymc"):
        assert sorted(c[e]["channel_columns"].values()) == sorted(MAIN)
        assert c[e]["model_spec"]["l_max"] == 13
        assert len(c[f"{e}_full_split"]["channel_columns"]) == 21
    assert c["meridian"]["model_spec"]["max_lag"] == 12
    assert c["meridian"]["model_spec"]["knots"] == 13
    assert sorted(c["meridian"]["media_to_channel"].values()) == sorted(MAIN)
    for name, cfg in c.items():
        ctrl = cfg.get("control_columns") or cfg["coord_to_columns"]["controls"]
        assert not {"brand_awareness", "brand_consideration", "branded_search_volume"} & set(ctrl), name
        if name.endswith("_calibrated"):
            base = c[name.removesuffix("_calibrated")]
            assert cfg["experiments"] == "auto" and base["experiments"] is False
            # Meridian's calibrated fit converts the go-dark (plan point 6, R13).
            cal = {"experiments", "calibration_method", "meridian_fit", "calibration_seed"}
            if name == "meridian_calibrated":
                assert (cfg["calibration_method"], cfg["meridian_fit"]) == \
                       ("experiment_prediction", "data/business_e/meridian_fit")
            assert {k: v for k, v in cfg.items() if k not in cal} == \
                   {k: v for k, v in base.items() if k not in cal}


def test_source_kept_byte_for_byte():
    """Every original present matches the zip's sha256 (source_manifest.json);
    every committed one is present. The ignored workbooks may be missing."""
    m = json.loads((D / "source_manifest.json").read_text(encoding="utf-8"))["files"]
    assert len(m) == 23
    # Only the files changed in place on 2026-12-09 may differ from the zip:
    # the two renamed ones, and the scripts whose absolute paths became relative.
    assert {k for k, v in m.items() if "sha256_received" in v} == {
        "README.md", "truth/planted_truth_v6.json",
        *(f"generator/{s}" for s in ("03_gen6.py", "04_rescale6.py", "06_build_raw_workbook.py",
                                     "07_clean.py", "08_export_clean_workbook.py", "09_model_data.py",
                                     "10_brand_model_data.py", "pipeline6_original.sh"))}
    for rel, v in m.items():
        p = D / "source" / rel
        if not p.exists():
            assert not v["committed"], rel
            continue
        assert hashlib.sha256(p.read_bytes()).hexdigest() == v["sha256"], rel


def test_anomaly_check_records_the_planted_results():
    a = json.loads((D / "anomaly_check.json").read_text(encoding="utf-8"))
    assert "threshold 5, unchanged" in a["rule"]
    ids = {x["id"] for x in a["planted_issue_types"]}
    assert ids == {f"DQ{i:03d}" for i in range(1, 15)}


def test_experiment_records_match_the_readouts_and_reach_the_calibrated_fit():
    """Plan point 6: one registry record per geo experiment, written from
    experiment_results.json by scripts/business_e_experiments.py, pulled by
    the calibrated configs."""
    from rapid_mmm import calibrate, registry

    recs = {r["id"]: r for r in registry.load_all(D / "experiments")}
    results = {r["region"].lower(): r for r in
               json.loads((D / "source" / "truth" / "experiment_results.json").read_text(encoding="utf-8"))}
    want = {"e-tv-go-dark-atlantic": ("tv", "go_dark", "atlantic"),
            "e-search-pause-west": ("search", "go_dark", "west"),
            "e-social-double-quebec": ("social", "scale_up", "quebec"),
            "e-olv-heavy-up-ontario": ("olv", "scale_up", "ontario")}
    assert set(recs) == set(want)
    for rid, (channel, design, geo) in want.items():
        r, res = recs[rid], results[geo]
        assert (r["channel"], r["design_type"], r["geos"]["treatment"]) == (channel, design, [geo])
        assert sorted(r["geos"]["control"]) == sorted({"atlantic", "ontario", "quebec", "west"} - {geo})
        assert (r["start_date"], r["end_date"], r["weeks"]) == (res["start_week"], res["end_week"], res["weeks"])
        assert r["lift"]["estimate"] == res["incremental_sales"]
        per_pct = res["incremental_sales"] / res["lift_pct"]
        assert sorted(r["lift"]["ci"]) == pytest.approx(sorted([res["lo"] * per_pct, res["hi"] * per_pct]), abs=0.01)
        dx = r["spend"]["delta_x"][geo]
        assert (dx < 0) == (design == "go_dark") and r["spend"]["x"][geo] > 0
        # The readout's post-period runs 2 weeks past the test (05_did_experiments.py).
        assert r["measured_weeks"] == r["weeks"] + 2
        # Revision 2 added measured_weeks; revision 3 (2026-12-10) the readout's pre_period.
        assert r["revision"] == 3 and [h["revision"] for h in r["history"]] == [1, 2]
        assert "measured_weeks" not in r["history"][0]["record"]
        assert "pre_period" not in r["history"][1]["record"] and r["pre_period"]["end_date"] < r["start_date"]
    excluded = {rid for rid, r in recs.items() if r.get("exclude_from_calibration")}
    assert excluded == {"e-social-double-quebec", "e-olv-heavy-up-ontario", "e-search-pause-west"}
    cfg_path = D / "configs" / "meridian_calibrated.json"
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    cfg["csv_path"] = str(ROOT / cfg["csv_path"])
    _, pulled = calibrate.pull_for_fit("meridian", cfg, cfg_path, D / "meridian_calibrated")
    assert sorted(u["id"] for u in pulled["used"]) == sorted(set(want) - excluded)
    assert sum("excluded from calibration" in n for n in pulled["notes"]) == 3


def test_social_truth_matches_the_test_and_contradicts_the_readout():
    """test_truth.json (scripts/business_e_test_truth.py, run on the rebuilt
    generator) is for the exact test: its spend change is the record's, its
    window's sales are the readout's, and its lift is far below the readout."""
    truth = json.loads((D / "test_truth.json").read_text(encoding="utf-8"))["tests"]["e-social-double-quebec"]
    rec = json.loads((D / "experiments" / "e-social-double-quebec.json").read_text(encoding="utf-8"))
    res = {r["region"]: r for r in json.loads((D / "source" / "truth" / "experiment_results.json")
                                              .read_text(encoding="utf-8"))}["Quebec"]
    assert truth["spend_change_cad"] == pytest.approx(rec["spend"]["delta_x"]["quebec"] * rec["weeks"], abs=1)
    assert truth["sales_readout_window_cad"] == pytest.approx(res["test_sales"], abs=1)
    assert 1.5 < truth["per_dollar_readout_window"] < 3 < 15 < truth["readout"]["per_dollar"]
    assert truth["true_lift_readout_window_cad"] < rec["lift"]["ci"][0]


def test_tv_diagnosis_reproduces_and_shows_the_video_twins(tmp_path):
    """Plan point 9's figures come from the committed diagnosis, which the
    script reproduces exactly."""
    pytest.importorskip("pandas")
    import importlib.util

    spec = importlib.util.spec_from_file_location("tv_diag", ROOT / "scripts" / "business_e_tv_diagnosis.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    out = tmp_path / "tv_diagnosis.json"
    got = mod.main(out)
    committed = D / "tv_diagnosis.json"
    assert out.read_text(encoding="utf-8") == committed.read_text(encoding="utf-8").replace("\r\n", "\n")
    # The plan's reading: TV's twins are the video channels, not promotion.
    assert got["other_media"]["olv_spend"] > 0.8 and got["other_media"]["streaming_video_spend"] > 0.8
    assert max(abs(got["in_model"][c]) for c in
               ("discount", "feature_share", "display_share", "holiday", "organic_search_clicks")) < 0.1
    assert got["tv_slope_held_over_alone"]["promotion (discount, feature, display, holiday)"] > 0.95
    assert got["tv_slope_held_over_alone"]["other media (adstocked)"] < 0.8
