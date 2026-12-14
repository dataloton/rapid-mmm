"""A tool writes only inside the models folder or rapid-mmm's user folder.

An AI app calls the tools and chooses their arguments. Before, grade_models
wrote grades.json into any `out_dir` it was handed, and
readiness_questionnaire wrote readiness.json next to any `config`. Both now
refuse a place outside the two folders, in three parts, before anything
runs. Reading is not confined: a config may name data anywhere.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from rapid_mmm import errors, grading, server
from rapid_mmm.diagnose import questionnaire


@pytest.fixture
def folders(tmp_path, monkeypatch):
    """A models folder, a user folder and a folder that is neither."""
    models, user, outside = tmp_path / "my models", tmp_path / "user folder", tmp_path / "elsewhere"
    for folder in (models, user, outside):
        folder.mkdir()
    (models / "models.json").write_bytes(b"{}")
    monkeypatch.setenv("MMM_DATA_DIR", str(models))
    monkeypatch.delenv("MMM_MODELS", raising=False)
    monkeypatch.setenv("RAPID_MMM_HOME", str(user))
    monkeypatch.setattr(server, "require_extra", lambda *a, **k: None)
    return models, user, outside


@pytest.fixture
def graded(monkeypatch):
    """grading.grade_models replaced: these tests are about where it may write."""
    calls = []

    def fake(**kwargs):
        calls.append(kwargs)
        return {"written": []}
    monkeypatch.setattr(grading, "grade_models", fake)
    return calls


@pytest.fixture
def asked(monkeypatch):
    calls = []

    def fake(config, answers=None, *, group=None, path=None):
        calls.append((config, answers))
        return {"status": "saved" if answers else "asking"}
    monkeypatch.setattr(questionnaire, "session", fake)
    return calls


def refused(e, *named) -> str:
    message = e.value.message
    for part in ("What happened:", "Why:", "What to do:"):
        assert part in message, message
    for folder in named:
        assert str(folder) in message, message
    return message


def test_grades_go_inside_the_models_folder_or_the_user_folder(folders, graded):
    models, user, _ = folders
    server.grade_models(dataset=str(models), out_dir=str(models / "grades"))
    server.grade_models(dataset=str(models), out_dir=str(user / "grades" / "run 2"))
    server.grade_models(dataset=str(models))                       # the default: grades_output inside it
    server.grade_models(dataset=str(models), out_dir=str(models / "a" / ".." / "grades"))   # .. that stays inside
    assert [c["out_dir"] for c in graded] == [str(models / "grades"), str(user / "grades" / "run 2"),
                                              None, str(models / "a" / ".." / "grades")]


@pytest.mark.parametrize("where", ["absolute", "dotdot", "sibling_with_the_same_start"])
def test_an_out_dir_anywhere_else_is_refused_before_anything_runs(folders, graded, where):
    models, user, outside = folders
    out_dir = {"absolute": outside / "grades",
               "dotdot": models / ".." / "elsewhere" / "grades",
               "sibling_with_the_same_start": Path(str(models) + " copy")}[where]
    with pytest.raises(errors.UserValueError) as e:
        server.grade_models(dataset=str(models), out_dir=str(out_dir))
    message = refused(e, models, user)
    assert "out_dir" in message
    assert graded == [] and not (outside / "grades").exists()


def test_a_dataset_elsewhere_cant_have_its_default_folder_written(folders, graded):
    models, user, outside = folders
    (outside / "grading.json").write_bytes(b"{}")
    with pytest.raises(errors.UserValueError) as e:
        server.grade_models(dataset=str(outside))                  # would write elsewhere/grades_output
    refused(e, models, user)
    assert graded == []
    server.grade_models(dataset=str(outside), out_dir=str(user / "elsewhere grades"))   # reading it is fine
    assert len(graded) == 1


def test_export_folders_elsewhere_follow_the_same_rule(folders, graded):
    models, user, outside = folders
    exports = [str(outside / "a" / "fit1"), str(outside / "a" / "fit2")]
    with pytest.raises(errors.UserValueError) as e:
        server.grade_models(exports=exports, configs=["c1", "c2"], diagnosis_config="d.json")
    refused(e, models, user)
    server.grade_models(exports=[str(models / "fit1"), str(models / "fit2")], configs=["c1", "c2"],
                        diagnosis_config="d.json")
    assert len(graded) == 1


def test_with_the_bundled_sample_only_the_user_folder_is_written(tmp_path, monkeypatch, graded):
    from rapid_mmm import models as models_module
    package, user = tmp_path / "site-packages" / "sample_data", tmp_path / "user folder"
    sample = package / "business_c"
    sample.mkdir(parents=True)
    (sample / "models.json").write_bytes(b"{}")
    (sample / "grading.json").write_bytes(b"{}")
    monkeypatch.setattr(models_module, "PACKAGED_SAMPLES", package.resolve())   # the sample, as installed
    monkeypatch.setenv("MMM_DATA_DIR", str(sample))
    monkeypatch.delenv("MMM_MODELS", raising=False)
    monkeypatch.setenv("RAPID_MMM_HOME", str(user))
    monkeypatch.setattr(server, "require_extra", lambda *a, **k: None)
    with pytest.raises(errors.UserValueError) as e:
        server.grade_models(out_dir=str(sample / "grades_output"))
    assert "installed package" in refused(e, user)
    assert graded == []
    server.grade_models()                                           # the default goes to the user folder
    assert Path(graded[0]["out_dir"]).resolve().is_relative_to(user.resolve())


def test_answers_are_saved_only_beside_a_config_in_the_two_folders(folders, asked):
    models, user, outside = folders
    for folder in (models / "configs", user / "configs", outside):
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "hb.json").write_bytes(b"{}")
    answers = {"decision": "budget split"}
    server.readiness_questionnaire(str(models / "configs" / "hb.json"), answers=answers)
    server.readiness_questionnaire(str(user / "configs" / "hb.json"), answers=answers)
    assert len(asked) == 2
    with pytest.raises(errors.UserValueError) as e:
        server.readiness_questionnaire(str(outside / "hb.json"), answers=answers)
    message = refused(e, models, user)
    assert "readiness.json" in message
    assert len(asked) == 2 and not (outside / "readiness.json").exists()


def test_asking_the_questions_writes_nothing_so_any_config_may_be_asked_about(folders, asked):
    _, _, outside = folders
    (outside / "hb.json").write_bytes(b"{}")
    assert server.readiness_questionnaire(str(outside / "hb.json")) == {"status": "asking"}
    assert server.readiness_questionnaire(str(outside / "hb.json"), group="the business") == {"status": "asking"}
    assert json.dumps([a for _, a in asked]) == "[null, null]"
    with pytest.raises(errors.UserValueError):       # an empty set of answers still writes the file
        server.readiness_questionnaire(str(outside / "hb.json"), answers={})
    assert len(asked) == 2


@pytest.mark.parametrize("records", ["experiments", "runs", "experiments/2026"])
def test_the_registry_and_run_history_folders_take_no_other_files(folders, graded, monkeypatch, records):
    """Every .json in those folders is read as a record, so a grades.json
    there would break list_experiments and each fit's calibration pull."""
    models, user, _ = folders
    monkeypatch.delenv("MMM_EXPERIMENTS", raising=False)
    monkeypatch.delenv("MMM_RUNS", raising=False)
    with pytest.raises(errors.UserValueError) as e:
        server.grade_models(dataset=str(models), out_dir=str(models / records))
    message = refused(e)
    assert "records" in message and str(models / records.split("/")[0]) in message
    assert graded == []


def test_export_folders_with_no_common_parent_need_an_out_dir(folders, graded, monkeypatch):
    models, user, _ = folders

    def no_common_parent(paths):
        raise ValueError("Paths don't have the same drive")
    monkeypatch.setattr(server.os.path, "commonpath", no_common_parent)
    with pytest.raises(errors.UserValueError) as e:
        server.grade_models(exports=[str(models / "fit1"), str(models / "fit2")], configs=["c1", "c2"],
                            diagnosis_config="d.json")
    assert "out_dir" in refused(e) and graded == []
