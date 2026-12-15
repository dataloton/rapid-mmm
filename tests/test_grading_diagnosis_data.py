"""Grading checks that the diagnosis config's data is the models' data (v0.12 audit, item 35).

Grades put the data checks of the diagnosis config's CSV beside the models'
results. Nothing checked that the CSV was the file the models were fitted
on, so the checks could describe other data. Grading now stops on a
mismatch, as the report does, and lists models whose export records no
data fingerprint as not checked.
"""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

pytest.importorskip("pandas")

from rapid_mmm import grading  # noqa: E402
from rapid_mmm.errors import UserValueError  # noqa: E402
from rapid_mmm.results import MMMResults  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
C = ROOT / "data" / "business_c"
D = ROOT / "data" / "business_d"


def models(folder: Path) -> dict:
    man = json.loads((folder / "grading.json").read_text(encoding="utf-8"))
    return {m: {"export": folder / s["export"], "config": folder / s["config"]} for m, s in man["models"].items()}


def edited_config(tmp_path: Path) -> Path:
    """Business C's diagnosis config on a copy of its weekly data with one
    value changed: another version of the file."""
    cfg = json.loads((C / "diagnosis" / "config.json").read_text(encoding="utf-8"))
    src = (C / "diagnosis" / cfg["csv_path"]).resolve()
    lines = src.read_text(encoding="utf-8").splitlines()
    head, first = lines[0].split(","), lines[1].split(",")
    col = head.index(cfg.get("kpi_column") or cfg.get("target_column") or "revenue")
    first[col] = str(float(first[col]) + 1.0)
    csv = tmp_path / src.name
    csv.write_text("\n".join([lines[0], ",".join(first), *lines[2:]]) + "\n", encoding="utf-8")
    cfg["csv_path"] = str(csv)
    path = tmp_path / "config.json"
    path.write_text(json.dumps(cfg), encoding="utf-8")
    return path


def test_grading_stops_when_the_diagnosis_data_isnt_the_models_data(tmp_path):
    with pytest.raises(UserValueError) as e:
        grading.grade_dataset(edited_config(tmp_path), models(C))
    msg = str(e.value)
    assert "isn't the data the models were fitted on" in msg, msg
    assert "another version" in msg and all(m in msg for m in ("pymc", "robyn", "hb", "meridian")), msg
    assert all(part in msg for part in ("What happened:", "Why:", "What to do:")), msg


def test_a_checked_preprocessing_of_the_diagnosis_data_matches():
    # Business D's 11C was fitted on a checked preprocessing of weekly.csv.
    cfg = json.loads((D / "diagnosis" / "config.json").read_text(encoding="utf-8"))
    weekly = (D / "diagnosis" / cfg["csv_path"]).resolve()
    loaded = {m: MMMResults.load(s["export"]) for m, s in models(D).items()}
    assert grading.check_diagnosis_data(weekly, loaded) == []


E = ROOT / "data" / "business_e"


def moved_config(tmp_path: Path) -> Path:
    """Business E's diagnosis config in a folder with no experiments/ two
    levels up: its tests are elsewhere (item 36)."""
    cfg = json.loads((E / "diagnosis" / "config.json").read_text(encoding="utf-8"))
    cfg["csv_path"] = str((E / "diagnosis" / cfg["csv_path"]).resolve())
    path = tmp_path / "project" / "diagnosis" / "config.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(cfg), encoding="utf-8")
    return path


def test_tests_outside_the_default_folder_are_found_when_named(tmp_path, monkeypatch):
    monkeypatch.delenv("MMM_EXPERIMENTS", raising=False)
    config = moved_config(tmp_path)
    folder, looked = grading.experiments_folder(config)
    assert folder is None and looked.endswith("project/experiments"), looked
    monkeypatch.setenv("MMM_EXPERIMENTS", str(E / "experiments"))
    assert grading.experiments_folder(config)[0] == E / "experiments"
    assert grading.experiments_folder(config, E / "experiments")[0] == E / "experiments"


def test_grading_says_when_it_found_no_registry(tmp_path, monkeypatch):
    monkeypatch.delenv("MMM_EXPERIMENTS", raising=False)
    config = moved_config(tmp_path)
    m = {"meridian_calibrated": models(E)["meridian_calibrated"]}
    lost = grading.grade_dataset(config, m)
    assert lost["not_assessed"]["experiments"].startswith("no experiments folder found (looked in "), lost["not_assessed"]
    tv = lost["models"]["meridian_calibrated"]["channels"]["tv"]["components"]["experiment"]
    assert tv["reason"] == "no experiment on the channel", tv
    found = grading.grade_dataset(config, m, experiments=E / "experiments")
    assert "experiments" not in found["not_assessed"]
    tv = found["models"]["meridian_calibrated"]["channels"]["tv"]["components"]["experiment"]
    assert [r["id"] for r in tv["value"]["records"]] == ["e-tv-go-dark-atlantic"], tv


def test_a_named_registry_that_doesnt_exist_stops_grading(tmp_path):
    from rapid_mmm.errors import UserFileNotFoundError
    with pytest.raises(UserFileNotFoundError):
        grading.experiments_folder(moved_config(tmp_path), tmp_path / "nowhere")


def test_a_model_without_a_fingerprint_is_listed_as_not_checked():
    weekly = (C / "weekly.csv").resolve()
    blank = SimpleNamespace(data_fingerprint=None, data_derivation=None, data_preprocessing=None)
    loaded = {"pymc": MMMResults.load(C / "pymc_before"), "old": blank}
    assert grading.check_diagnosis_data(weekly, loaded) == ["old"]
