"""Re-exports never carry another fit's data (v0.12 item 4, sweep HIGH 8-9),
every fit records what it was, and every export lists itself in models.json.

Driven through Robyn's re-export, which needs no R (the saved fixture), and
export_common's helpers, which every engine's exporter calls.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from rapid_mmm import robyn_export as rx
from rapid_mmm.results import MMMResults

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests" / "fixtures" / "robyn_3_12_1"
IDENT = {"config_sha256": "a" * 64, "data_fingerprint": {"sha256": "d" * 64, "file": "weekly.csv"}}
# Fields only the fit knew, which Robyn's re-export doesn't write itself.
FIT_ONLY = {"calibration_experiments": {"records": ["e-tv"]}, "spend_range": {"tv": [1.0, 2.0]}}


@pytest.fixture(autouse=True)
def no_history(monkeypatch):
    monkeypatch.setenv("MMM_RUNS", "off")


def _model(tmp_path, ident=IDENT) -> Path:
    m = tmp_path / "robyn_model"
    shutil.copytree(FIXTURE, m)
    if ident:                                  # a model folder's fit record (export_common.identity_path)
        (m / "fit_identity.json").write_text(json.dumps(ident), encoding="utf-8")
    return m


def _export(model, out):
    rx.main_export(["--model", str(model), "--out", str(out), "--currency", "USD"])


def _info(out) -> dict:
    return json.loads((out / "model_info.json").read_text(encoding="utf-8"))


def _as_previous(out, fit_identity):
    """Make the export in ``out`` look like one a fit wrote, with ``fit_identity``."""
    info = _info(out)
    info.update(FIT_ONLY, data_fingerprint=IDENT["data_fingerprint"], fit_identity=fit_identity)
    (out / "model_info.json").write_text(json.dumps(info), encoding="utf-8")


def test_an_optional_file_the_export_doesnt_write_is_removed(tmp_path):
    """HIGH 8: another fit's creative or interaction files stayed in the
    folder, and MMMResults.load read them as this model's."""
    out = tmp_path / "models" / "robyn"
    _export(_model(tmp_path), out)
    (out / "creative_summary.csv").write_text("creative,channel\nx,tv\n", encoding="utf-8")
    (out / "interaction_draws.csv").write_text("channel_a,channel_b,draw,lift\n", encoding="utf-8")
    _export(tmp_path / "robyn_model", out)
    assert not (out / "creative_summary.csv").exists() and not (out / "interaction_draws.csv").exists()
    assert (out / "response_curve_draws.csv").exists()          # what this export writes stays
    MMMResults.load(out)


def test_a_reexport_carries_fields_only_from_the_same_fit(tmp_path, capsys):
    """HIGH 9: carry_forward copied the previous export's calibration, data
    fingerprint and spend range whatever fit it came from."""
    model = _model(tmp_path)
    out = tmp_path / "models" / "robyn"
    _export(model, out)

    other = {**IDENT, "config_sha256": "b" * 64}               # another config: nothing carried
    _as_previous(out, other)
    _export(model, out)
    info = _info(out)
    assert all(k not in info for k in FIT_ONLY), info.keys()
    assert info["data_fingerprint"] == IDENT["data_fingerprint"]   # the fit's own, from its record
    assert "it came from another fit" in capsys.readouterr().out

    _as_previous(out, IDENT)                                   # the same fit: carried
    _export(model, out)
    info = _info(out)
    assert {k: info.get(k) for k in FIT_ONLY} == FIT_ONLY and info["fit_identity"] == IDENT
    assert "Kept from the previous export (the same fit)" in capsys.readouterr().out

    _as_previous(out, IDENT)                                   # a model with no fit record: nothing carried
    (model / "fit_identity.json").unlink()
    _export(model, out)
    info = _info(out)
    assert all(k not in info for k in (*FIT_ONLY, "data_fingerprint", "fit_identity")), info.keys()
    assert "the saved model has no fit record" in capsys.readouterr().out


def test_a_calibration_that_isnt_carried_is_unknown_never_absent(tmp_path, capsys):
    """A re-export over a calibrated export it can't show to be the same fit
    (no fit record) records the calibration as unknown, with the reason,
    and no tool reads the model as uncalibrated."""
    from rapid_mmm.dashboard import calibration_payload
    model = _model(tmp_path, ident=None)
    out = tmp_path / "models" / "robyn"
    _export(model, out)
    cal = {"registry": "experiments", "used": [{"id": "e-tv", "revision": 1, "design_type": "go_dark"}]}
    info = _info(out)
    info["calibration_experiments"] = cal
    (out / "model_info.json").write_text(json.dumps(info), encoding="utf-8")
    capsys.readouterr()
    _export(model, out)
    printed = capsys.readouterr().out
    assert "That export was calibrated, so this one records its calibration as unknown" in printed
    info = _info(out)
    assert "calibration_experiments" not in info
    assert info["calibration_unknown"]["previous"]["calibration_experiments"] == cal
    assert "no fit record" in info["calibration_unknown"]["reason"]
    r = MMMResults.load(out)
    assert r.channel_roi("tv")["calibration"]["calibrated"] is None
    assert r.channel_roi("tv")["calibration"]["note"].startswith("Calibration unknown:")
    assert "calibration_unknown" in r.model_health()
    st = calibration_payload(r, {}, {})["channels"]["tv"]
    assert st["status"] == "calibration unknown", st


def test_unknown_calibration_is_graded_as_calibrated(tmp_path):
    """Business E's calibrated Meridian re-exported without its fit record
    (a re-export drops the registry record only the fit wrote): grading
    must still read the record, so TV's prior-overridden cap still fires,
    and every grade equals the calibrated export's."""
    from grade_businesses import models_for
    from rapid_mmm import grading
    from rapid_mmm.export_common import carry_forward
    src = ROOT / "data" / "business_e" / "meridian_calibrated"
    out = tmp_path / "meridian_calibrated"
    shutil.copytree(src, out)
    previous = _info(out)
    info = {k: v for k, v in previous.items() if k not in ("calibration_experiments", "data_fingerprint",
                                                            "spend_range", "spend_range_geo",
                                                            "spend_range_weeks")}
    (out / "model_info.json").write_text(json.dumps(info), encoding="utf-8")   # what the re-export writes
    carry_forward(out, previous, tmp_path / "meridian_model.binpb")            # a model with no fit record
    assert "calibration_unknown" in _info(out)

    models = models_for("business_e")
    config = ROOT / "data" / "business_e" / "diagnosis" / "config.json"
    before = grading.grade_dataset(config, models)["models"]["meridian_calibrated"]["channels"]
    models["meridian_calibrated"] = {**models["meridian_calibrated"], "export": out}
    after = grading.grade_dataset(config, models)["models"]["meridian_calibrated"]["channels"]

    def ids(c):
        return [e["id"] for e in c["components"]["kb"]["value"]["entries"]]
    assert "prior-cant-override-confounded-evidence" in ids(after["tv"])
    assert {ch: (c["roi_grade"], c["curve_grade"], ids(c)) for ch, c in after.items()} == \
        {ch: (c["roi_grade"], c["curve_grade"], ids(c)) for ch, c in before.items()}
    assert all(n["id"] == "calibration-unknown" for c in after.values()
               for n in c["components"]["kb"]["value"]["notes"] if n["id"].startswith("calibration"))
    assert any(n["id"] == "calibration-unknown" for n in after["tv"]["components"]["kb"]["value"]["notes"])


def test_a_fit_records_what_it_was_beside_the_model_and_in_the_export(tmp_path):
    from rapid_mmm.export_common import read_identity, record_fit_identity
    out = tmp_path / "out"
    out.mkdir()
    (out / "model_info.json").write_text(json.dumps({"data_fingerprint": IDENT["data_fingerprint"]}),
                                         encoding="utf-8")
    folder, file = tmp_path / "hb_model", tmp_path / "pymc_model.nc"
    folder.mkdir()
    file.write_bytes(b"x")
    a = record_fit_identity(out, folder, {"csv_path": "weekly.csv", "seed": 1})
    b = record_fit_identity(out, file, {"csv_path": "weekly.csv", "seed": 2})
    assert read_identity(folder) == a and (folder / "fit_identity.json").exists()
    assert read_identity(file) == b and (tmp_path / "pymc_model.nc.fit_identity.json").exists()
    assert a["data_fingerprint"] == b["data_fingerprint"] and a["config_sha256"] != b["config_sha256"]
    assert _info(out)["fit_identity"] == b
    (out / "model_info.json").write_text("{}", encoding="utf-8")       # no fingerprint: nothing to record
    assert record_fit_identity(out, folder, {}) is None


def test_every_engines_fit_records_its_identity_and_every_export_registers():
    """The four exporters' fit and export commands call the helpers (their
    fits need the engines, so this reads the commands' source)."""
    for engine in ("hb", "pymc", "meridian", "robyn"):
        src = (Path(rx.__file__).parent / f"{engine}_export.py").read_text(encoding="utf-8")
        fit = src[src.index("def main_fit("):]
        fit = fit[:fit.index("\ndef ", 1)] if "\ndef " in fit[1:] else fit
        exp = src[src.index("def main_export("):]
        exp = exp[:exp.index("\ndef ", 1)] if "\ndef " in exp[1:] else exp
        assert "record_fit_identity(" in fit and "register_export(" in fit, engine
        # Meridian adds same_data= (its --config checks the data), so the call isn't closed here.
        assert "carry_forward(args.out, previous, args.model" in exp and "register_export(" in exp, engine


def test_an_export_lists_its_folder_in_models_json(tmp_path):
    """Plan, phase 2: every export adds its own folder to models.json,
    creating the file if needed and never removing an entry."""
    models = tmp_path / "models"
    _export(_model(tmp_path), models / "robyn")
    assert json.loads((models / "models.json").read_text(encoding="utf-8")) == {"robyn": "robyn"}
    from rapid_mmm.export_common import register_export

    (models / "models.json").write_text(json.dumps({"hb": "hb", "r": "robyn"}), encoding="utf-8")
    assert register_export(models / "robyn") == ""                    # listed under another name: no duplicate
    assert register_export(models / "pymc") == f"Added pymc to {models / 'models.json'}."
    assert json.loads((models / "models.json").read_text(encoding="utf-8")) == \
        {"hb": "hb", "r": "robyn", "pymc": "pymc"}

    (models / "models.json").write_text(json.dumps({"meridian": "meridian_old"}), encoding="utf-8")
    msg = register_export(models / "meridian")                         # the name is another folder's
    assert "already used for another folder" in msg
    assert json.loads((models / "models.json").read_text(encoding="utf-8")) == {"meridian": "meridian_old"}

    (models / "models.json").write_text("[1, 2]", encoding="utf-8")
    assert "isn't a models.json rapid-mmm can read" in register_export(models / "hb")
    assert (models / "models.json").read_text(encoding="utf-8") == "[1, 2]"   # never overwritten
