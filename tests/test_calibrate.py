"""Every engine pulls matching tests from the registry when it fits."""

from __future__ import annotations

import csv
import json
import math
import shutil
from pathlib import Path

import pytest

from rapid_mmm import calibrate, registry
from rapid_mmm.hb_export import (attribute_design, parse_hb_config, parse_synergy_calibration,
                                 read_panel)
from test_registry import factorial, go_dark

ROOT = Path(__file__).resolve().parent.parent
GEOS = [f"g{i:02d}" for i in range(1, 9)]


@pytest.fixture
def workspace(tmp_path):
    """data.csv (8 geos, 2026), a registry with a go-dark and a 2x2 test,
    and an export folder out/ beside them."""
    with open(tmp_path / "data.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["week", "geo", "revenue", "tv_spend", "search_spend"])
        for k in range(52):
            d = f"2026-{1 + k * 7 // 30:02d}-01"
            for g in GEOS:
                w.writerow([f"2026-01-05" if k == 0 else d if k < 51 else "2026-12-28", g,
                            1000, 100, 50])
    folder = tmp_path / "experiments"
    registry.register(folder, go_dark(), now="2026-12-08T10:00:00Z")
    registry.register(folder, factorial(), now="2026-12-08T10:00:00Z")
    (tmp_path / "out").mkdir()
    return tmp_path


def _pull(engine, ws, **cfg):
    base = {"csv_path": str(ws / "data.csv"), "date_column": "week",
            "channel_columns": {"tv_spend": "tv", "search_spend": "search"}}
    if engine == "meridian":
        base = {"csv_path": str(ws / "data.csv"),
                "coord_to_columns": {"time": "week", "geo": "geo"},
                "media_spend_to_channel": {"tv_spend": "tv", "search_spend": "search"}}
    elif engine in ("pymc", "hb"):
        base["geo_column"] = "geo"
    base.update(cfg)
    (ws / "cfg.json").write_text(json.dumps(base), encoding="utf-8")
    return calibrate.pull_for_fit(engine, base, ws / "cfg.json", ws / "out", env={})


def test_meridian_gets_an_roi_prior(workspace):
    cfg, rec = _pull("meridian", workspace)
    assert cfg["calibration"] == [] and any("go-dark" in n for n in rec["notes"])
    cfg, rec = _pull("meridian", workspace, calibration_method="lift_over_spend")
    (t,) = cfg["calibration"]
    assert t["channel"] == "tv" and t["experiment"] == "c-tv-go-dark"
    assert t["roi"] == pytest.approx(-96000 / (-10000 * 8))
    assert t["standard_error"] == pytest.approx(math.hypot(16000, 12000) / 80000)
    assert rec["used"] == [{"id": "c-tv-go-dark", "revision": 1}]
    assert any("no synergy term" in n for n in rec["notes"])


def test_pymc_geo_model_gets_one_lift_row_per_treated_geo(workspace):
    cfg, rec = _pull("pymc", workspace)
    rows = cfg["calibration"]
    assert sorted(r["geo"] for r in rows) == ["g01", "g02", "g03", "g04"]
    # Together the rows carry the test's information once.
    total_var = sum(r["sigma"] ** 2 for r in rows)
    assert total_var == pytest.approx((math.hypot(16000, 12000) / 8) ** 2)
    assert sum(r["delta_y"] for r in rows) == pytest.approx(-96000 / 8)
    assert "synergy_calibration" not in cfg


def test_pymc_roas_mode(workspace):
    cfg, rec = _pull("pymc", workspace, calibration_mode="roas")
    assert "calibration" not in cfg or not cfg["calibration"]
    rows = cfg["roas_calibration"]
    assert len(rows) == 4 and all(r["roas"] == pytest.approx(1.2) for r in rows)
    # sigma * sqrt(k) per row: k rows carry one test's information.
    se = math.hypot(16000, 12000) / 80000
    assert rows[0]["sigma"] == pytest.approx(se * 2)
    assert rec["mode"] == "roas"


def test_robyn_gets_a_national_row(workspace):
    cfg, _ = _pull("robyn", workspace)
    (t,) = cfg["calibration"]
    assert "geo" not in t and t["delta_x"] == -10000


def test_hb_gets_lift_rows_and_the_synergy(workspace):
    cfg, rec = _pull("hb", workspace)
    assert {r["geo"] for r in cfg["calibration"]} == {"g01", "g02", "g03", "g04"}
    (syn,) = cfg["synergy_calibration"]
    assert syn["channels"] == ["tv", "search"] and syn["geos"] == ["g01", "g02"]
    assert syn["lift_per_week"] == 1000.0
    assert {u["id"] for u in rec["used"]} == {"c-tv-go-dark", "c-tv-search-factorial"}


def test_out_of_period_tests_are_skipped_with_a_note(workspace):
    registry.register(workspace / "experiments",
                      go_dark(id="old", start_date="2025-03-02", end_date="2025-04-20"))
    cfg, rec = _pull("robyn", workspace)
    assert [t["experiment"] for t in cfg["calibration"]] == ["c-tv-go-dark"]
    assert any("old" in n and "outside the data period" in n for n in rec["notes"])


def test_switching_off_and_no_duplicates(workspace):
    cfg, rec = _pull("robyn", workspace, experiments=False)
    assert "calibration" not in cfg and rec["registry"] is None
    given = [{"channel": "tv", "delta_x": -1, "delta_y": -1, "sigma": 1, "experiment": "c-tv-go-dark",
              "start_date": "2026-07-06", "end_date": "2026-08-24"}]
    cfg, _ = _pull("robyn", workspace, calibration=given)
    assert cfg["calibration"] == given


def test_registry_location_follows_the_workspace(workspace, tmp_path):
    other = tmp_path / "elsewhere"
    shutil.copytree(workspace / "experiments", other)
    shutil.rmtree(workspace / "experiments")
    cfg, rec = _pull("robyn", workspace)
    assert rec["used"] == [] and "calibration" not in cfg
    cfg, rec = _pull("robyn", workspace, experiments=str(other))
    assert len(rec["used"]) == 1


def test_stamp_writes_the_record_into_model_info(tmp_path):
    (tmp_path / "model_info.json").write_text(json.dumps({"model_name": "x"}), encoding="utf-8")
    calibrate.stamp(tmp_path, {"registry": "r", "used": [{"id": "a", "revision": 2}], "notes": []})
    info = json.loads((tmp_path / "model_info.json").read_text(encoding="utf-8"))
    assert info["calibration_experiments"]["used"] == [{"id": "a", "revision": 2}]
    assert "a (rev 2)" in calibrate.describe(info["calibration_experiments"])


# ---------------------------------------------------------------- hb parts

def test_hb_synergy_calibration_is_checked_and_ordered():
    t = registry.synergy_test({**registry.validate(factorial()), "revision": 1})
    (out,) = parse_synergy_calibration([t], [("search", "tv")])
    assert out["channels"] == ["search", "tv"]
    assert out["spend_a"][1]["g01"] == -500 and out["spend_b"][1]["g01"] == -1000
    with pytest.raises(ValueError, match="isn't a declared interaction"):
        parse_synergy_calibration([t], [("tv", "social")])


def test_hb_skips_score_columns_with_a_note(tmp_path):
    hb = ROOT / "data" / "hb"
    cfg = json.loads((hb / "hb_config.json").read_text(encoding="utf-8"))
    with open(hb / "creatives.csv", newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    with open(tmp_path / "creatives.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, [*rows[0], "score_recall"])
        w.writeheader()
        for i, r in enumerate(rows):
            w.writerow({**r, "score_recall": 50 + i})
    cfg["creatives"]["attributes_csv"] = str(tmp_path / "creatives.csv")
    spec = parse_hb_config(cfg, hb)
    design = attribute_design(spec, read_panel(spec))
    assert not any(k.startswith("score_") for k, _, _ in design["columns"])
    assert any("score_recall" in n and "v0.10" in n for n in design["notes"])
    plain = parse_hb_config(json.loads((hb / "hb_config.json").read_text(encoding="utf-8")), hb)
    assert attribute_design(plain, read_panel(plain))["columns"] == design["columns"]


@pytest.mark.hb
def test_hb_synergy_likelihood_pulls_gamma():
    """The synergy term's likelihood depends on gamma, and its log density
    is highest where gamma gives the registered lift."""
    pytest.importorskip("pymc")
    import numpy as np
    from rapid_mmm.hb_export import build_model, prepare

    hb = ROOT / "data" / "hb"
    cfg = json.loads((hb / "hb_config.json").read_text(encoding="utf-8"))
    spec = parse_hb_config(cfg, hb)
    panel = read_panel(spec)
    geos = panel["geos"][:2]
    t = {"channels": ["tv", "search"], "geos": geos,
         "spend_a": [{g: 1000.0 for g in geos}, {g: -1000.0 for g in geos}],
         "spend_b": [{g: 500.0 for g in geos}, {g: -500.0 for g in geos}],
         "lift_per_week": 300.0, "sigma_per_week": 50.0}
    spec["synergy_calibration"] = parse_synergy_calibration([t], spec["interactions"])
    model = build_model(prepare(spec, panel))
    assert "synergy_test_0" in model.named_vars
    point = model.initial_point()
    f = model.compile_logp(vars=[model["synergy_test_0"]], sum=True)
    vals = []
    for g in np.linspace(-1, 1, 41):
        p = dict(point)
        p["gamma"] = np.array([g])
        vals.append(float(f(p)))
    assert max(vals) - min(vals) > 1.0
    assert 0 < int(np.argmax(vals)) < 40  # an interior maximum: gamma is pulled to a value


def test_the_registry_is_recorded_relative_to_the_repository():
    """An export's calibration_experiments named the registry by its absolute
    local path (business E's calibrated Meridian fit, corrected by hand):
    committed exports must name no local folder."""
    root = Path(__file__).resolve().parents[1]
    path = root / "data" / "business_e" / "configs" / "meridian_calibrated.json"
    cfg = json.loads(path.read_text(encoding="utf-8"))
    cfg["csv_path"] = str(root / cfg["csv_path"])
    cfg["meridian_fit"] = str(root / cfg["meridian_fit"])
    pytest.importorskip("numpy")
    _, rec = calibrate.pull_for_fit("meridian", cfg, path, root / "data" / "business_e" / "meridian_calibrated",
                                    env={})
    assert rec["registry"] == "data/business_e/experiments"
    assert rec["predicted_from"] == "data/business_e/meridian_fit"
    assert calibrate.portable_path(root / "src") == "src"
