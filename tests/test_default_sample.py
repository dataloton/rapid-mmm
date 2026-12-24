"""The default sample is business F from v0.12 (business C, the messy-data
example, and sample A stay reachable through MMM_DATA_DIR), and its first
outputs say what it is in plain words."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from rapid_mmm import models, registry, server
from rapid_mmm.models import BUSINESS_C_DIR, DEFAULT_DATA_DIR, SAMPLE_A_DIR

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def default_sample(monkeypatch):
    monkeypatch.delenv("MMM_DATA_DIR", raising=False)
    monkeypatch.delenv("MMM_MODELS", raising=False)
    server.get_models.cache_clear()
    yield
    server.get_models.cache_clear()


@pytest.fixture
def sample_a(monkeypatch):
    monkeypatch.delenv("MMM_MODELS", raising=False)
    monkeypatch.setenv("MMM_DATA_DIR", str(SAMPLE_A_DIR))
    server.get_models.cache_clear()
    yield
    server.get_models.cache_clear()


def test_the_default_is_business_f_and_the_others_are_beside_it():
    assert DEFAULT_DATA_DIR == SAMPLE_A_DIR / "business_f"
    assert BUSINESS_C_DIR == SAMPLE_A_DIR / "business_c"
    assert (SAMPLE_A_DIR / "models.json").is_file()      # what MMM_DATA_DIR names to get sample A back
    assert (BUSINESS_C_DIR / "models.json").is_file()


def sample_report_run(folder: Path = DEFAULT_DATA_DIR) -> tuple[Path, dict]:
    """The report run the sample's workspace.json points to."""
    ws = json.loads((folder / "workspace.json").read_text(encoding="utf-8"))
    path = folder / ws["report_run"]
    return path, json.loads(path.read_text(encoding="utf-8"))


def report_and_grading_models(folder: Path = DEFAULT_DATA_DIR) -> tuple[set, set, set]:
    """(engine, export) for each model in the report run, grading.json and models.json."""
    _, run = sample_report_run(folder)
    grading = json.loads((folder / "grading.json").read_text(encoding="utf-8"))
    listed = json.loads((folder / "models.json").read_text(encoding="utf-8"))
    return ({(m["engine"], m["export"]) for m in run["models"].values()},
            {(e, m["export"]) for e, m in grading["models"].items()},
            set(listed.items()))


def test_the_default_samples_report_and_grading_name_the_same_models():
    """The report the sample points to is built from the models the sample
    loads and grades, with their grades."""
    report, grading, loaded = report_and_grading_models()
    assert report == {("hb", "hb_fit"), ("pymc", "pymc_fit"), ("meridian", "meridian_fit")}
    # F names its models by folder (hb_fit), so compare the exports each names.
    exports = {export for _, export in report}
    assert {export for _, export in grading} == {export for _, export in loaded} == exports
    path, run = sample_report_run()
    assert path.name == "report_2026-12-23.json"          # Meridian added; the 2026-12-19 run is kept
    grades = json.loads((DEFAULT_DATA_DIR / run["grades"]).read_text(encoding="utf-8"))
    # grade_models recorded F's exports as repository paths (data/business_f/hb_fit).
    assert {Path(m["export"]).name for m in grades["models"].values()} == exports


def test_business_cs_report_and_grading_still_name_the_same_models():
    """Business C's report run names the models it loads and grades, hb's
    tuned refit among them, not the v0.8 hb_before (which fails health). The
    earlier run files are kept as they were."""
    report, grading, loaded = report_and_grading_models(BUSINESS_C_DIR)
    assert report == grading == loaded
    assert ("hb", "hb_tuned_2026-12-13") in report
    path, run = sample_report_run(BUSINESS_C_DIR)
    assert path.name == "report_2026-12-14.json"          # v0.12: the run with its grades
    grades = json.loads((BUSINESS_C_DIR / run["grades"]).read_text(encoding="utf-8"))
    assert {(e, m["export"]) for e, m in grades["models"].items()} == grading
    old = json.loads((BUSINESS_C_DIR / "report.json").read_text(encoding="utf-8"))
    assert old["models"]["hb_before"]["export"] == "hb_before"
    prev = json.loads((BUSINESS_C_DIR / "report_2026-12-13.json").read_text(encoding="utf-8"))
    assert "grades" not in prev and prev["models"] == run["models"]


def test_the_check_catches_a_report_on_other_models(tmp_path):
    """The comparison can fail: a sample whose pointer names the earlier run
    (hb_before) doesn't match its grading."""
    for name in ("models.json", "grading.json", "report.json"):
        (tmp_path / name).write_bytes((BUSINESS_C_DIR / name).read_bytes())
    (tmp_path / "workspace.json").write_text('{"report_run": "report.json"}', encoding="utf-8")
    report, grading, loaded = report_and_grading_models(tmp_path)
    assert grading == loaded and report != grading
    assert report ^ grading == {("hb", "hb_before"), ("hb", "hb_tuned_2026-12-13")}


def test_the_first_output_explains_the_sample(default_sample):
    listed = server.list_models()
    assert [m["model"] for m in listed] == ["hb_fit", "pymc_fit", "meridian_fit"]
    note = listed[0]["sample_note"]
    for part in ("business F", "made-up Canadian business", "4 channels", "12 regions", "156 weeks",
                 "same weekly data", "PyMC-Marketing and hb are healthy; Meridian is usable with caution",
                 "TV, online video and social are graded B", "Search is graded C because the models disagree",
                 "The next step is a geo test, but not a short one",
                 "Online video is understated by 11–15% in PyMC-Marketing and hb",
                 "the shape of its response curve",
                 "the carryover and ROI assumptions were ruled out", "MMM_DATA_DIR"):
        assert part in note, part
    assert "short carryover" not in note       # the 0.12.0 reason, withdrawn in #45
    assert all("sample_note" not in m for m in listed[1:])
    assert [m["health_verdict"] for m in listed] == VERDICTS


VERDICTS = ["Healthy", "Healthy", "Usable with caution"]       # hb, PyMC-Marketing, Meridian (12 divergences)


def test_the_note_says_what_the_design_tool_says_about_a_search_test(default_sample, tmp_path, monkeypatch):
    """The first draft said a geo test would settle search, while the design
    tool called the same test unlikely to give a clear answer."""
    monkeypatch.setenv("MMM_EXPERIMENTS", str(tmp_path))
    said = server.design_experiment(channel="search", weeks=16)["summary"]
    assert "unlikely to give a clear answer: only 38% assurance" in said, said
    assert ("even 16 weeks would probably not settle it (38% assurance; the target is 80%)"
            in server.DEFAULT_SAMPLE_NOTE)


def test_the_note_matches_the_samples_own_grades(default_sample):
    """The grades the note gives are read from the grades, not assumed."""
    grades = json.loads((DEFAULT_DATA_DIR / "grades.json").read_text(encoding="utf-8"))
    head = {c: (g["roi_grade"], g["curve_grade"]) for c, g in grades["headline"].items()}
    assert head == {"tv": ("B", "B"), "olv": ("B", "B"), "search": ("C", "C"), "social": ("B", "B")}


def test_compare_and_health_carry_the_note_and_compare_both(default_sample):
    out = server.compare_models()
    assert out["sample_note"] == server.DEFAULT_SAMPLE_NOTE
    assert [m["model"] for m in out["models"]] == ["hb_fit", "pymc_fit", "meridian_fit"]
    assert [m["health_verdict"] for m in out["models"]] == VERDICTS
    assert server.get_model_health()["sample_note"] == server.DEFAULT_SAMPLE_NOTE


def test_sample_a_has_no_default_note_and_says_its_models_are_generated(sample_a):
    assert all("sample_note" not in m for m in server.list_models())
    out = server.compare_models()
    assert "sample_note" not in out
    line = next(w for w in out["warnings"] if w.startswith("None of these models recorded a data fingerprint"))
    assert "generated sample models, made to illustrate one story, not fitted on data" in line


def test_own_models_get_no_sample_note(tmp_path, monkeypatch):
    import shutil
    for m in ("hb_fit", "pymc_fit"):
        shutil.copytree(DEFAULT_DATA_DIR / m, tmp_path / m)
    shutil.copyfile(DEFAULT_DATA_DIR / "weekly.csv", tmp_path / "weekly.csv")
    (tmp_path / "models.json").write_text('{"a": "hb_fit", "b": "pymc_fit"}', encoding="utf-8")
    monkeypatch.setenv("MMM_DATA_DIR", str(tmp_path))
    server.get_models.cache_clear()
    try:
        assert "sample_note" not in server.list_models()[0]
        assert "sample_note" not in server.compare_models()
    finally:
        server.get_models.cache_clear()


def test_each_packaged_sample_has_its_own_registry_in_the_user_folder(tmp_path, monkeypatch):
    pkg = tmp_path / "site" / "rapid_mmm" / "sample_data"
    for name in ("business_c", "business_f"):
        (pkg / name).mkdir(parents=True)
    monkeypatch.setattr(models, "PACKAGED_SAMPLES", pkg)
    home = tmp_path / "home"
    monkeypatch.setenv("RAPID_MMM_HOME", str(home))
    monkeypatch.delenv("MMM_EXPERIMENTS", raising=False)
    a = registry.registry_dir({}, workspace=pkg)
    c = registry.registry_dir({}, workspace=pkg / "business_c")
    f = registry.registry_dir({}, workspace=pkg / "business_f")
    assert a == home / "experiments"                      # 0.11's folder, unchanged
    assert c == home / "business_c" / "experiments"
    assert f == home / "business_f" / "experiments"
    assert not any(str(x).startswith(str(pkg)) for x in (c, f))


def test_the_grade_tool_shows_the_deciding_cap_and_the_others(tmp_path, monkeypatch):
    """MCP result on business C: TV is held at D by agreement, and Robyn's
    cap, no experiment backing and the missing holdout (all looser) apply
    too. The summary names the deciding reason first, the others after
    "also limited by", and the grade is the stricter one."""
    pytest.importorskip("numpy")
    pytest.importorskip("pandas")
    monkeypatch.setenv("RAPID_MMM_HOME", str(tmp_path))   # v0.12: out_dir must be in the user or models folder
    out = server.grade_models(dataset=str(BUSINESS_C_DIR), out_dir=str(tmp_path / "g"))
    lines = out["summary"].split("\n")
    assert "| Channel | ROI grade | Curve grade | Set by | What would raise it |" in lines
    tv = next(line for line in lines if line.startswith("| tv |"))
    assert tv.startswith("| tv | D | D | agreement (also limited by: Robyn; no experiment backing; "
                         "predictive check not assessed: the export has no holdout) |"), tv
    g = json.loads((tmp_path / "g" / "grades.json").read_text(encoding="utf-8"))
    rows = {m: mv["channels"]["tv"] for m, mv in g["models"].items() if mv["channels"]["tv"]["roi_grade"] == "D"}
    assert rows and all(r["set_by"] == ["agreement"] for r in rows.values()), rows
    assert "Robyn" in rows["robyn"]["also_limited_by"], rows


def test_grading_the_default_sample_writes_nothing_inside_the_package(tmp_path, monkeypatch, default_sample):
    """Gate 11 for grade_models with no arguments: as if installed, the
    default sample's folder is the package's, so the grades go to the user folder."""
    pytest.importorskip("numpy")
    pytest.importorskip("pandas")
    monkeypatch.setattr(models, "PACKAGED_SAMPLES", SAMPLE_A_DIR.resolve())
    home = tmp_path / "home"
    monkeypatch.setenv("RAPID_MMM_HOME", str(home))
    before = sorted(p for p in DEFAULT_DATA_DIR.rglob("*"))
    out = server.grade_models()
    assert "business F" in out["sample_note"]
    assert "tv" in out["summary"]
    assert (home / "business_f" / "grades_output" / "grades.json").is_file()
    assert sorted(p for p in DEFAULT_DATA_DIR.rglob("*")) == before
