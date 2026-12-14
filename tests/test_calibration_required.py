"""A config that asks for calibration and finds no usable registered test
stops with an error naming where it looked, for every engine, unless it
sets "allow_uncalibrated": true (2026-12-11, calibrate.pull).

Asking means naming a calibration_method or setting "experiments" itself;
a config without the key searches the registry quietly, as before. The
run record names the registry folder a fit read."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from rapid_mmm.calibrate import calibration_requested, pull_for_fit

ROOT = Path(__file__).resolve().parent.parent
BE = ROOT / "data" / "business_e"
CONFIGS = BE / "configs"


def _cfg(name: str, **changes) -> tuple[dict, Path]:
    path = CONFIGS / name
    cfg = json.loads(path.read_text(encoding="utf-8"))
    for k, v in changes.items():
        if v is None:
            cfg.pop(k, None)
        else:
            cfg[k] = v
    if not name.startswith("hb"):        # PyMC-Marketing and Meridian read csv_path as given
        cfg["csv_path"] = str(ROOT / cfg["csv_path"])
    return cfg, path


@pytest.mark.parametrize("name", ["hb_likelihood.json", "pymc_likelihood.json",
                                  "meridian_calibrated.json", "hb_calibrated.json"])
def test_an_empty_registry_stops_a_calibrated_fit_and_names_where_it_looked(name, tmp_path):
    cfg, path = _cfg(name)
    engine = name.split("_")[0]
    out = tmp_path / "elsewhere" / "export"
    with pytest.raises(ValueError, match=r"(?s)found no usable registered test\. Looked in "
                                         r".*elsewhere[\\/]experiments, from \"experiments\": "
                                         r"\"auto\".*allow_uncalibrated"):
        pull_for_fit(engine, cfg, path, out, env={})


@pytest.mark.parametrize("name", ["hb_likelihood.json", "pymc_likelihood.json",
                                  "meridian_calibrated.json"])
def test_allow_uncalibrated_lets_it_run_with_a_note(name, tmp_path):
    cfg, path = _cfg(name, allow_uncalibrated=True)
    engine = name.split("_")[0]
    got, rec = pull_for_fit(engine, cfg, path, tmp_path / "out", env={})
    assert rec["used"] == []
    assert any("fitted uncalibrated" in n and "allow_uncalibrated" in n for n in rec["notes"])
    assert not got.get("experiment_calibration") and not got.get("roi_priors")


def test_a_registry_whose_tests_are_all_excluded_stops_too(tmp_path):
    reg = tmp_path / "experiments"
    reg.mkdir()
    shutil.copy(BE / "experiments" / "e-social-double-quebec.json", reg)   # excluded by a person
    cfg, path = _cfg("hb_likelihood.json", experiments=str(reg))
    with pytest.raises(ValueError, match=r"(?s)Looked in .*experiments, from the config's "
                                         r"\"experiments\".*is excluded from calibration"):
        pull_for_fit("hb", cfg, path, tmp_path / "out", env={})


def test_the_registry_beside_the_export_calibrates_with_only_the_tv_test():
    cfg, path = _cfg("hb_likelihood.json")
    got, rec = pull_for_fit("hb", cfg, path, BE / "hb_likelihood", env={})
    assert rec["registry"] == "data/business_e/experiments"
    assert [u["id"] for u in rec["used"]] == ["e-tv-go-dark-atlantic"]
    assert len(got["experiment_calibration"]) == 1


@pytest.mark.parametrize("changes", [{"experiments": None}, {"experiments": False},
                                     {"experiments": "off"}])
def test_a_config_that_doesnt_ask_stays_quiet(changes, tmp_path):
    cfg, path = _cfg("hb.json", **changes)
    assert not calibration_requested(cfg)
    got, rec = pull_for_fit("hb", cfg, path, tmp_path / "out", env={})
    assert rec["used"] == []


def test_what_counts_as_asking():
    assert calibration_requested({"calibration_method": "experiment_likelihood"})
    assert calibration_requested({"experiments": "auto"})
    assert calibration_requested({"experiments": "../experiments"})
    assert not calibration_requested({})
    assert not calibration_requested({"experiments": False})
    assert not calibration_requested({"experiments": "off"})


def test_the_run_record_names_the_registry_folder():
    from rapid_mmm.history import build_record

    cal = build_record(BE / "meridian_calibrated", engine="meridian")
    assert cal["calibration_registry"] == "data/business_e/experiments"
    off = build_record(BE / "hb_fit", engine="hb")
    assert "calibration_registry" in off and off["calibration_registry"] is None
