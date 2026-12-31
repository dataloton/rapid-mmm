"""Re-exports never carry another fit's data (v0.12 item 4, sweep HIGH 8-9),
every fit records what it was, and every export lists itself in models.json.

Driven through Robyn's re-export, which needs no R (the saved fixture), and
export_common's helpers, which every engine's exporter calls.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from types import SimpleNamespace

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


def _files(out) -> dict:
    return {p.name: p.read_bytes() for p in sorted(out.iterdir()) if p.is_file()}


def _kept(out) -> dict:
    info = _info(out)
    assert "calibration_unknown" not in info
    return {k: info.get(k) for k in FIT_ONLY}


BAD_INTERACTIONS = {
    "no_such_file": None,
    "no_lift_column": "channel_a,channel_b\ntv,search\n",
    "lift_is_text": 'channel_a,channel_b,lift\ntv,search,"1,234"\n',
    "lift_is_empty": "channel_a,channel_b,lift\ntv,search,\n",
    "lift_is_nan": "channel_a,channel_b,lift\ntv,search,nan\n",
}


@pytest.mark.parametrize("content", BAD_INTERACTIONS.values(), ids=BAD_INTERACTIONS)
def test_an_interactions_file_that_cant_be_read_changes_nothing(tmp_path, monkeypatch, content):
    """0.12.1: the re-export wrote model_info.json, then failed on the file.
    The retry took that half-written export for another fit's and dropped the
    calibration record, without marking the calibration unknown."""
    model, out, typo = _model(tmp_path), tmp_path / "models" / "robyn", tmp_path / "typo.csv"
    _export(model, out)
    _as_previous(out, IDENT)
    if content is not None:
        typo.write_text(content, encoding="utf-8")
    before = _files(out)
    from rapid_mmm import export_common
    with monkeypatch.context() as m, pytest.raises((FileNotFoundError, ValueError)):
        m.setattr(export_common, "_write_files", lambda *a: pytest.fail("the file is read before any write"))
        rx.main_export(["--model", str(model), "--out", str(out), "--interactions", str(typo)])
    assert _files(out) == before
    _export(model, out)
    assert _kept(out) == FIT_ONLY


@pytest.mark.parametrize("locked", ["channel_summary.csv", "response_curves.csv", "response_curve_draws.csv"])
def test_an_output_file_open_in_excel_doesnt_cost_the_calibration(tmp_path, monkeypatch, locked):
    """Windows refuses to write a file Excel has open. The files written
    before it are put back, so the folder holds one export, not two halves."""
    from rapid_mmm import export_common
    model, out = _model(tmp_path), tmp_path / "models" / "robyn"
    _export(model, out)
    _as_previous(out, IDENT)
    for f in out.glob("*.csv"):                # so a new table can't pass for the old one
        f.write_bytes(f.read_bytes() + b"\n")
    before = _files(out)
    write_rows = export_common._write_rows

    def refused(path, *a):
        if path.name == locked:
            raise PermissionError(13, "Permission denied", str(path))
        write_rows(path, *a)
    monkeypatch.setattr(export_common, "_write_rows", refused)
    with pytest.raises(PermissionError):
        _export(model, out)
    assert _files(out) == before
    monkeypatch.setattr(export_common, "_write_rows", write_rows)
    _export(model, out)
    assert _kept(out) == FIT_ONLY


def test_a_fits_export_that_fails_leaves_the_old_export_whole(tmp_path, monkeypatch):
    """Fits call write_export directly: a refit must not leave its tables
    beside the old fit's model_info.json."""
    from rapid_mmm import export_common
    export_common.write_export(_small_export(), tmp_path)
    before = _files(tmp_path)
    new = _small_export()
    new["channel_summary"][0]["roi"] = 9.0
    write_rows = export_common._write_rows

    def refused(path, *a):
        if path.name == "response_curves.csv":
            raise PermissionError(13, "Permission denied", str(path))
        write_rows(path, *a)
    monkeypatch.setattr(export_common, "_write_rows", refused)
    with pytest.raises(PermissionError):
        export_common.write_export(new, tmp_path)
    assert _files(tmp_path) == before


@pytest.fixture
def held(monkeypatch):
    """The names of the files another program holds open: Windows then
    refuses to replace or rewrite them."""
    from rapid_mmm import export_common
    names, replace, write = set(), export_common.os.replace, Path.write_bytes

    def refuse(path):
        if Path(path).name in names:
            raise PermissionError(13, "Permission denied", str(path))
    monkeypatch.setattr(export_common.time, "sleep", lambda s: None)
    monkeypatch.setattr(export_common.os, "replace", lambda src, dest: (refuse(dest), replace(src, dest))[1])
    monkeypatch.setattr(Path, "write_bytes", lambda self, data: (refuse(self), write(self, data))[1])
    return names


def _fail_an_export(folder, held, *names, text="new"):
    """An export that writes ``names`` and is stopped, with some files then held open."""
    from rapid_mmm import export_common
    locked = set(held)
    held.clear()
    with pytest.raises(KeyboardInterrupt), export_common.restored_on_failure(folder):
        for name in names:
            (folder / name).write_text(text, encoding="utf-8")
        held.update(locked)
        raise KeyboardInterrupt


def test_a_file_that_cant_be_put_back_keeps_its_old_contents_for_the_next_export(tmp_path, held, capsys):
    """However many exports fail in between, the last finished one's
    model_info.json is what the retry reads."""
    from rapid_mmm import export_common
    for name in ("channel_summary.csv", "model_info.json"):
        (tmp_path / name).write_text('"old"', encoding="utf-8")
    held.add("model_info.json")
    _fail_an_export(tmp_path, held, "channel_summary.csv", "model_info.json", "interactions.csv")
    assert _files(tmp_path) == {"channel_summary.csv": b'"old"', "model_info.json": b"new",
                                "model_info.json.before": b'"old"'}
    said = capsys.readouterr().out
    assert said.count("couldn't be put back as they were: model_info.json. Don't use the folder yet") == 1

    with pytest.raises(PermissionError):       # still held: stopped before anything is written
        export_common.read_info(tmp_path)
    with pytest.raises(PermissionError), export_common.restored_on_failure(tmp_path):
        pytest.fail("the old contents go back first")
    assert (tmp_path / "model_info.json.before").read_bytes() == b'"old"'

    held.clear()
    _fail_an_export(tmp_path, held, "model_info.json", text="newer")
    assert _files(tmp_path) == {"channel_summary.csv": b'"old"', "model_info.json": b'"old"'}


def test_read_info_reads_the_last_finished_export(tmp_path, capsys):
    from rapid_mmm.export_common import read_info
    (tmp_path / "model_info.json").write_text('{"of": "the failed export"}', encoding="utf-8")
    (tmp_path / "model_info.json.before").write_text('{"of": "the finished one"}', encoding="utf-8")
    assert read_info(tmp_path) == {"of": "the finished one"}
    assert list(_files(tmp_path)) == ["model_info.json"]
    assert "put back its old model_info.json" in capsys.readouterr().out


def test_a_file_held_for_a_moment_is_put_back_without_a_note(tmp_path, monkeypatch, capsys):
    """write_export inside a re-export: only the outer one restores, so a
    file that comes free in between isn't reported as stuck."""
    from rapid_mmm import export_common
    replace, waits = export_common.os.replace, []
    (tmp_path / "model_info.json").write_text("old", encoding="utf-8")

    def refused(src, dest):
        if len(waits) < 3:
            raise PermissionError(13, "Permission denied")
        replace(src, dest)
    monkeypatch.setattr(export_common.time, "sleep", waits.append)
    monkeypatch.setattr(export_common.os, "replace", refused)
    with pytest.raises(KeyboardInterrupt), export_common.restored_on_failure(tmp_path):
        with export_common.restored_on_failure(tmp_path):
            (tmp_path / "model_info.json").write_text("new", encoding="utf-8")
            raise KeyboardInterrupt
    assert _files(tmp_path) == {"model_info.json": b"old"} and len(waits) == 3
    assert capsys.readouterr().out == ""


def test_the_inner_hold_leaves_the_restore_to_the_outer_one(tmp_path):
    from rapid_mmm import export_common
    (tmp_path / "model_info.json").write_text("old", encoding="utf-8")
    with export_common.restored_on_failure(tmp_path):
        with pytest.raises(KeyboardInterrupt), export_common.restored_on_failure(tmp_path):
            (tmp_path / "model_info.json").write_text("new", encoding="utf-8")
            raise KeyboardInterrupt
        assert _files(tmp_path) == {"model_info.json": b"new"}
    assert export_common._restoring == set()                       # and the folder is let go afterwards


def test_a_file_held_only_for_reading_is_rewritten_in_place(tmp_path, monkeypatch, capsys):
    from rapid_mmm import export_common
    (tmp_path / "model_info.json").write_text("old", encoding="utf-8")

    def refused(src, dest):
        raise PermissionError(13, "Permission denied")
    monkeypatch.setattr(export_common.time, "sleep", lambda s: None)
    monkeypatch.setattr(export_common.os, "replace", refused)
    with pytest.raises(KeyboardInterrupt), export_common.restored_on_failure(tmp_path):
        (tmp_path / "model_info.json").write_text("new", encoding="utf-8")
        raise KeyboardInterrupt
    assert _files(tmp_path) == {"model_info.json": b"old"} and capsys.readouterr().out == ""


def test_ctrl_c_again_while_waiting_still_saves_every_file(tmp_path, held, monkeypatch, capsys):
    from rapid_mmm import export_common
    for name in ("channel_summary.csv", "model_info.json"):
        (tmp_path / name).write_text("old", encoding="utf-8")

    def again(s):
        raise KeyboardInterrupt
    monkeypatch.setattr(export_common.time, "sleep", again)
    held.add("model_info.json")
    _fail_an_export(tmp_path, held, "channel_summary.csv", "model_info.json")
    assert _files(tmp_path) == {"channel_summary.csv": b"old", "model_info.json": b"new",
                                "model_info.json.before": b"old"}
    assert "model_info.json. Don't use the folder yet" in capsys.readouterr().out


def test_the_note_names_only_what_is_wrong(tmp_path, held, monkeypatch, capsys):
    """Old contents that couldn't be saved are called lost, a new file that
    can't be removed is named, and a file that never existed isn't."""
    from rapid_mmm import export_common
    (tmp_path / "model_info.json").write_text("old", encoding="utf-8")
    unlink = Path.unlink

    def refused(self, missing_ok=False):
        if self.name in ("interactions.csv", "creative_summary.csv"):
            raise PermissionError(13, "Permission denied")
        unlink(self, missing_ok=missing_ok)
    monkeypatch.setattr(Path, "unlink", refused)
    held.update({"model_info.json", "model_info.json.before"})        # a full disk refuses the copy too
    _fail_an_export(tmp_path, held, "model_info.json", "interactions.csv")
    said = capsys.readouterr().out
    assert ("as they were: model_info.json (its old contents are lost), interactions.csv (new: delete it). "
            in said)
    assert export_common._restoring == set()


def _once_then(real, error, when, first=lambda *a: None):
    """``real``, but the first call that ``when`` picks runs ``first`` and raises ``error``."""
    calls = []

    def call(*a, **k):
        if not calls and when(*a):
            calls.append(a)
            first(*a)
            raise error
        return real(*a, **k)
    return call


def test_ctrl_c_while_the_old_contents_are_being_saved_doesnt_lose_them(tmp_path, monkeypatch, capsys):
    from rapid_mmm import export_common
    (tmp_path / "model_info.json").write_text("old", encoding="utf-8")
    write = Path.write_bytes
    monkeypatch.setattr(Path, "write_bytes", _once_then(
        write, KeyboardInterrupt(), lambda p, data: p.name.endswith(".before"), lambda p, data: write(p, data[:1])))
    with pytest.raises(KeyboardInterrupt), export_common.restored_on_failure(tmp_path):
        (tmp_path / "model_info.json").write_text("new", encoding="utf-8")
        raise KeyboardInterrupt
    assert _files(tmp_path) == {"model_info.json": b"new", "model_info.json.before": b"old"}
    assert "as they were: model_info.json. Don't use" in capsys.readouterr().out


def test_a_file_that_was_put_back_is_never_reported(tmp_path, monkeypatch, capsys):
    """Ctrl-C just after the file went back: nothing is wrong with it."""
    from rapid_mmm import export_common
    (tmp_path / "model_info.json").write_text("old", encoding="utf-8")
    replace = export_common.os.replace
    monkeypatch.setattr(export_common.os, "replace",
                        _once_then(replace, KeyboardInterrupt(), lambda *a: True, replace))
    with pytest.raises(KeyboardInterrupt), export_common.restored_on_failure(tmp_path):
        (tmp_path / "model_info.json").write_text("new", encoding="utf-8")
        raise KeyboardInterrupt
    assert _files(tmp_path) == {"model_info.json": b"old"} and capsys.readouterr().out == ""


def test_a_folder_that_takes_no_new_files_is_restored_in_place(tmp_path, held, capsys):
    (tmp_path / "model_info.json").write_text("old", encoding="utf-8")
    held.add("model_info.json.before")
    _fail_an_export(tmp_path, held, "model_info.json")
    assert _files(tmp_path) == {"model_info.json": b"old"} and capsys.readouterr().out == ""


def test_half_a_copy_is_never_put_back(tmp_path, held, monkeypatch, capsys):
    """A full disk: the copy stops part-way, and so does writing over the file."""
    (tmp_path / "model_info.json").write_text("old", encoding="utf-8")
    write = Path.write_bytes

    def full(path, data):
        write(path, data[:1])
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(Path, "write_bytes", full)
    _fail_an_export(tmp_path, held, "model_info.json")
    assert not (tmp_path / "model_info.json.before").exists()
    assert "model_info.json (its old contents are lost)" in capsys.readouterr().out


def test_a_held_job_file_doesnt_cost_the_robyn_model_its_record(tmp_path, held, monkeypatch):
    from rapid_mmm.export_common import read_identity
    folder = _model(tmp_path)

    def run(*a, **k):
        held.add("job.json")
        raise KeyboardInterrupt
    _robyn_run(folder, monkeypatch, run)
    with pytest.raises(KeyboardInterrupt):
        rx.fit(ROBYN_CONFIG, folder)
    assert read_identity(folder) == IDENT


ROBYN_CONFIG = {"date_column": "d", "target_column": "y", "channel_columns": {}}


def _robyn_run(folder, monkeypatch, run):
    """rx.fit over ``folder`` with R stood in for by ``run``."""
    monkeypatch.setattr(rx, "read_national", lambda config: ([], []))
    monkeypatch.setattr(rx, "build_job", lambda *a: ({"model_dir": str(folder), "of": "the new fit",
                                                      "out_json": str(folder / "robyn_raw.json")}, {}))
    monkeypatch.setattr(rx, "find_rscript", lambda rscript: "Rscript")
    monkeypatch.setattr(rx.subprocess, "run", run)


@pytest.mark.parametrize("why", ["no_r", "missing_package", "ctrl_c"])
def test_a_robyn_run_that_never_replaced_the_model_keeps_its_record(tmp_path, monkeypatch, why):
    """R writes the model after the whole search, so a run that fails before
    that leaves the old model, which must not lose its calibration."""
    from types import SimpleNamespace

    from rapid_mmm.export_common import read_identity
    folder = _model(tmp_path)
    before = _files(folder)
    during = []

    def run(*a, **k):
        during.append(read_identity(folder))
        if why == "ctrl_c":
            raise KeyboardInterrupt
        return SimpleNamespace(returncode=5, stdout="", stderr="RAPID_MMM_ERROR: no nevergrad\n")
    _robyn_run(folder, monkeypatch, run)
    if why == "no_r":
        def missing(rscript):
            raise rx.RobynNotAvailable(what="no R.", why="w", next_step="n")
        monkeypatch.setattr(rx, "find_rscript", missing)
    with pytest.raises((rx.RobynNotAvailable, KeyboardInterrupt)):
        rx.fit(ROBYN_CONFIG, folder)
    after = _files(folder)
    assert during == ([] if why == "no_r" else [None])               # gone while R could write
    for ours in ("robyn_input.csv", "robyn_log.txt"):                # the run's own, no re-export reads them
        before.pop(ours, None), after.pop(ours, None)
    assert after == before and read_identity(folder) == IDENT


def _refit_robyn(folder, monkeypatch):
    def run(*a, **k):
        (folder / "robyn_raw.json").write_text('{"of": "the new fit"}', encoding="utf-8")
        raise RuntimeError("stopped here")
    _robyn_run(folder, monkeypatch, run)
    with pytest.raises(RuntimeError, match="stopped here"):
        rx.fit(ROBYN_CONFIG, folder)


def _refit_hb(folder, monkeypatch):
    from rapid_mmm import hb_export as hb
    for name, value in (("require_extra", None), ("parse_hb_config", {"sampling": {}, "csv_path": "x"}),
                        ("read_panel", None), ("prepare", {}), ("build_model", None), ("sample", ({}, {})),
                        ("_engine", "hb"), ("data_fingerprint", {}), ("relative_base_dir", None)):
        monkeypatch.setattr(hb, name, lambda *a, _value=value, **k: _value)
    hb.fit({}, folder)
    assert (folder / "meta.json").exists()


@pytest.mark.parametrize("refit", [_refit_robyn, _refit_hb])
def test_a_refit_removes_the_old_fits_record_from_the_model_folder(tmp_path, monkeypatch, refit):
    """The old record stayed until the new fit's export had finished. If that
    export failed, a re-export gave the new model the old fit's calibration
    as "the same fit"."""
    from rapid_mmm.export_common import read_identity
    folder = tmp_path / "model"
    folder.mkdir()
    (folder / "fit_identity.json").write_text(json.dumps(IDENT), encoding="utf-8")
    assert read_identity(folder) == IDENT
    refit(folder, monkeypatch)
    assert read_identity(folder) is None


def _small_export() -> dict:
    row = {"channel": "tv", "spend": 1.0, "incremental_outcome": 1.0, "roi": 1.0, "mroi": 1.0}
    return {"model_info": {"model": "small", "baseline_outcome": 1.0}, "channel_summary": [row],
            "response_curves": [{"channel": "tv", "spend": 1.0, "incremental_outcome": 1.0}]}


def _engine_command(engine, tmp_path, monkeypatch, config):
    """The engine's re-export command, with the saved model and its numbers
    stood in for (they need the engine) and everything else real."""
    import importlib
    mod = importlib.import_module(f"rapid_mmm.{engine}_export")
    monkeypatch.setattr(mod, "extract", lambda *a, **k: _small_export())
    model = tmp_path / "model.file"
    model.write_bytes(b"x")
    (tmp_path / "model.file.fit_identity.json").write_text(json.dumps(IDENT), encoding="utf-8")
    argv = ["--model", str(model), "--out", str(tmp_path / "out")]
    if engine in ("hb", "pymc"):
        monkeypatch.setattr(mod, "require_extra", lambda *a: None)
    if engine == "hb":                         # its config and data come with the saved model
        monkeypatch.setattr(mod, "load_saved", lambda path: ({}, None, {"config": config}, {}))
        monkeypatch.setattr(mod, "prior_roi", lambda *a: {})
        monkeypatch.setattr(mod, "write_prior_check", lambda *a: None)
    else:
        national = SimpleNamespace(dims=(), target_column="revenue", idata=SimpleNamespace(attrs={}, posterior={}),
                                   input_data=SimpleNamespace(geo=SimpleNamespace(values=["national_geo"])))
        monkeypatch.setattr(mod, "load_model", lambda path: national)
    if config and engine != "hb":
        (tmp_path / "config.json").write_text(json.dumps(config), encoding="utf-8")
        argv += ["--config", str(tmp_path / "config.json")]
    return lambda: mod.main_export(argv)


@pytest.mark.parametrize("engine", ["hb", "pymc", "meridian", "robyn"])
def test_a_reexport_stopped_before_the_fields_are_kept_changes_nothing(tmp_path, monkeypatch, engine):
    """Every file is written by then, but model_info.json has no fit record
    until carry_forward has run (Ctrl-C)."""
    from rapid_mmm import export_common
    out, data = tmp_path / "out", tmp_path / "weekly.csv"
    data.write_text("date,tv_spend\n2025-01-06,1\n", encoding="utf-8")
    config = {"csv_path": str(data), "channel_columns": {"tv_spend": "tv"}} if engine == "hb" else {}
    if engine == "robyn":
        argv = ["--model", str(_model(tmp_path)), "--out", str(out)]
        run = lambda: rx.main_export(argv)  # noqa: E731
    else:
        run = _engine_command(engine, tmp_path, monkeypatch, config)
    export_common.write_export(_small_export(), out)
    _as_previous(out, IDENT)
    before, reached = _files(out), []

    def stopped(*a, **k):
        reached.append(_info(out))
        raise KeyboardInterrupt
    import importlib
    monkeypatch.setattr(export_common, "carry_forward", stopped)
    monkeypatch.setattr(importlib.import_module(f"rapid_mmm.{engine}_export"), "carry_forward", stopped, raising=False)
    with pytest.raises(KeyboardInterrupt):
        run()
    assert reached and "fit_identity" not in reached[0]            # the export had overwritten it
    assert _files(out) == before


@pytest.mark.parametrize("engine", ["pymc", "meridian"])
def test_a_config_whose_data_cant_be_read_changes_nothing(tmp_path, monkeypatch, engine):
    """PyMC-Marketing opened the config's data file (a relative path from the
    wrong folder, a file since moved) only after overwriting the export.
    Meridian already checked it first, and hb reads it to load the model."""
    out, data = tmp_path / "out", tmp_path / "weekly.csv"
    run = _engine_command(engine, tmp_path, monkeypatch,
                          {"csv_path": str(data), "channel_columns": {"tv_spend": "tv"}, "target_column": "revenue"})
    from rapid_mmm.export_common import write_export
    write_export(_small_export(), out)
    _as_previous(out, IDENT)
    before = _files(out)
    import importlib
    monkeypatch.setattr(importlib.import_module(f"rapid_mmm.{engine}_export"), "load_model",
                        lambda path: pytest.fail("the data file is read first"))
    with pytest.raises(FileNotFoundError):
        run()
    assert _files(out) == before


def test_a_meridian_config_without_spend_columns_changes_nothing(tmp_path, monkeypatch):
    """The data file reads, but the spend range can't be worked out from it."""
    out, data = tmp_path / "out", tmp_path / "weekly.csv"
    data.write_text("time,tv_spend\n2025-01-06,1\n", encoding="utf-8")
    run = _engine_command("meridian", tmp_path, monkeypatch, {"csv_path": str(data)})
    from rapid_mmm.export_common import write_export
    write_export(_small_export(), out)
    _as_previous(out, IDENT)
    info = _info(out)
    del info["data_fingerprint"]               # so the fingerprint check has nothing to refuse
    (out / "model_info.json").write_text(json.dumps(info), encoding="utf-8")
    before = _files(out)
    from rapid_mmm import meridian_export as mx
    monkeypatch.setattr(mx, "load_model", lambda path: pytest.fail("the config is checked first"))
    with pytest.raises(ValueError, match="names no spend columns"):
        run()
    assert _files(out) == before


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
