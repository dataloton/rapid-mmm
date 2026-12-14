"""Same data through a recorded derivation, checked rather than assumed (v0.12).

Business C's Meridian fit read meridian_weekly.csv: weekly.csv plus
population = 1. A dated note beside the export records the step; compare_models
and grading count the fit as fitted on weekly.csv only when the source's
fingerprint, the rebuilt file's fingerprint and the export's own all match.
Business D's Meridian fit read a preprocessed file (a region-week left out,
columns added and dropped): named, and left out of same-data agreement.
"""
from __future__ import annotations

import importlib.util
import json
import shutil
from pathlib import Path

import pytest

from rapid_mmm import derived_data
from rapid_mmm.compare import compare_models
from rapid_mmm.errors import UserValueError
from rapid_mmm.results import MMMResults

ROOT = Path(__file__).resolve().parents[1]
C = ROOT / "data" / "business_c"
D = ROOT / "data" / "business_d"
MERIDIAN_WEEKLY_SHA = "a5d950579b22794be17da6bd383146a25ac193735bc44343dacca0a9c4e0e5fa"
WEEKLY_SHA = "9646150f64c4d30bec0fb5fd738f034cc6e477c638dff469f1c547d72be2a6c4"
POPULATION = {"kind": "add_constant_column", "column": "population", "value": 1}


def test_rebuilding_business_cs_meridian_file_gives_its_recorded_fingerprint():
    raw = (C / "weekly.csv").read_bytes()
    assert derived_data.sha256(raw) == WEEKLY_SHA
    assert derived_data.sha256(derived_data.rebuild(raw, POPULATION)) == MERIDIAN_WEEKLY_SHA


def test_the_fit_script_writes_the_same_file(tmp_path):
    """scripts/business_c_meridian.py builds the file through the same step."""
    spec = importlib.util.spec_from_file_location("bcm", ROOT / "scripts" / "business_c_meridian.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    src = tmp_path / "weekly.csv"
    shutil.copyfile(C / "weekly.csv", src)
    out = mod.meridian_csv(src)
    assert out.name == "meridian_weekly.csv"
    assert derived_data.sha256(out.read_bytes()) == MERIDIAN_WEEKLY_SHA


def _c_models(root: Path) -> dict[str, MMMResults]:
    return {m: MMMResults.load(root / f"{m}_before") for m in ("meridian", "pymc", "robyn")}


def test_business_c_compares_all_three_engines_through_the_checked_derivation():
    out = compare_models(_c_models(C))
    assert [m["model"] for m in out["models"]] == ["meridian", "pymc", "robyn"]
    line = next(w for w in out["warnings"] if w.startswith("meridian was fitted on"))
    assert "rebuilt from weekly.csv and checked" in line


@pytest.fixture
def c_copy(tmp_path):
    """Business C's weekly.csv and three exports, to break one thing at a time."""
    shutil.copyfile(C / "weekly.csv", tmp_path / "weekly.csv")
    for m in ("meridian", "pymc", "robyn"):
        shutil.copytree(C / f"{m}_before", tmp_path / f"{m}_before")
    return tmp_path


def _note(root: Path) -> Path:
    return next((root / "meridian_before").glob("data_derivation_*.json"))


def _set_fingerprint(export: Path, sha: str) -> None:
    p = export / "model_info.json"
    info = json.loads(p.read_text(encoding="utf-8"))
    info["data_fingerprint"]["sha256"] = sha
    p.write_text(json.dumps(info), encoding="utf-8")


def _refused(root: Path) -> str:
    with pytest.raises(UserValueError) as e:
        compare_models(_c_models(root))
    return str(e.value)


def test_the_copy_is_accepted_before_anything_is_broken(c_copy):
    assert len(compare_models(_c_models(c_copy))["models"]) == 3


def test_a_file_differing_in_any_other_column_is_refused(c_copy):
    """The fit read weekly.csv + population, but with one tv_spend value
    changed: its note, updated to that file's fingerprint, can't be rebuilt."""
    text = derived_data.rebuild((c_copy / "weekly.csv").read_bytes(), POPULATION).decode()
    head, first, *rest = text.split("\n")
    cols, vals = head.split(","), first.split(",")
    i = cols.index("tv_spend")
    vals[i] = str(float(vals[i]) + 1)
    tampered = derived_data.sha256("\n".join([head, ",".join(vals), *rest]).encode())
    note = _note(c_copy)
    rec = json.loads(note.read_text(encoding="utf-8"))
    rec["fitted_on"]["sha256"] = tampered
    note.write_text(json.dumps(rec), encoding="utf-8")
    _set_fingerprint(c_copy / "meridian_before", tampered)
    msg = _refused(c_copy)
    assert "different data" in msg and "doesn't check out" in msg and "rebuilding" in msg


def test_a_changed_source_is_refused(c_copy):
    p = c_copy / "weekly.csv"
    lines = p.read_bytes().split(b"\n")
    lines[1] = lines[1].replace(b",", b",9", 1)
    p.write_bytes(b"\n".join(lines))
    assert "has changed since the note was written" in _refused(c_copy)


def test_a_wrong_step_is_refused(c_copy):
    note = _note(c_copy)
    rec = json.loads(note.read_text(encoding="utf-8"))
    rec["step"]["value"] = 2
    note.write_text(json.dumps(rec), encoding="utf-8")
    assert "rebuilding meridian_weekly.csv" in _refused(c_copy)


def test_a_missing_source_is_refused(c_copy):
    (c_copy / "weekly.csv").unlink()
    assert "isn't there to check against" in _refused(c_copy)


def test_a_note_for_another_file_is_refused(c_copy):
    _set_fingerprint(c_copy / "meridian_before", "0" * 64)
    assert "but the export was fitted on" in _refused(c_copy)


def test_an_unknown_step_kind_is_refused(c_copy):
    note = _note(c_copy)
    rec = json.loads(note.read_text(encoding="utf-8"))
    rec["step"]["kind"] = "anything_goes"
    note.write_text(json.dumps(rec), encoding="utf-8")
    assert "can't be run" in _refused(c_copy)


def test_without_the_note_business_c_is_refused(c_copy):
    _note(c_copy).unlink()
    assert "different data" in _refused(c_copy)


# ---------------------------------------------------------------- business D

def _d_models(root: Path = D) -> dict[str, MMMResults]:
    return {m: MMMResults.load(root / m) for m in ("hb_plan", "pymc_plan", "meridian_plan_11c")}


def test_business_d_names_meridians_preprocessing_and_leaves_it_out():
    out = compare_models(_d_models())
    assert [m["model"] for m in out["models"]] == ["hb_plan", "pymc_plan"]
    line = next(w for w in out["warnings"] if w.startswith("meridian_plan_11c was fitted on"))
    for fact in ("a preprocessed version of weekly.csv", "Calgary, week of 2025-07-07, 0.05% of revenue",
                 "anomaly indicator columns", "population column", "left out of this comparison"):
        assert fact in line
    assert "caus" not in line                     # the facts only: no claim about the TV difference


def test_a_preprocessing_note_that_doesnt_check_out_counts_for_nothing(tmp_path):
    """A note whose fingerprint isn't the export's never lets a fit through:
    the models are refused as fitted on different data."""
    shutil.copyfile(D / "weekly.csv", tmp_path / "weekly.csv")
    for m in ("hb_plan", "pymc_plan", "meridian_plan_11c"):
        shutil.copytree(D / m, tmp_path / m)
    note = next((tmp_path / "meridian_plan_11c").glob("data_preprocessing_*.json"))
    rec = json.loads(note.read_text(encoding="utf-8"))
    rec["fitted_on"]["sha256"] = "0" * 64
    note.write_text(json.dumps(rec), encoding="utf-8")
    with pytest.raises(UserValueError, match="different data"):
        compare_models(_d_models(tmp_path))


def test_a_preprocessed_fit_alone_with_one_other_leaves_nothing_to_compare():
    ms = {m: MMMResults.load(D / m) for m in ("hb_plan", "meridian_plan_11c")}
    with pytest.raises(UserValueError, match="leaves hb_plan to compare"):
        compare_models(ms)
