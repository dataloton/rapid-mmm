"""The grade_models MCP tool: grade a dataset or a list of export folders,
write grades.json and grades_summary.md, and return the same summary text."""

import builtins
import json
import pathlib
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path

import pytest

pytest.importorskip("pandas")

from rapid_mmm import grading, server
from rapid_mmm.grades import summary_markdown

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "data" / "business_d"


def _copy_without_truth(dst: Path) -> Path:
    """Business D's grading inputs only: no truth.json, no saved models."""
    out = dst / "data" / "business_d"
    man = json.loads((D / "grading.json").read_text(encoding="utf-8"))
    out.mkdir(parents=True)
    for f in ("grading.json", "weekly.csv", "geos.csv"):
        shutil.copy2(D / f, out / f)
    for folder in ["diagnosis", "configs"] + [m["export"] for m in man["models"].values()]:
        shutil.copytree(D / folder, out / folder, ignore=shutil.ignore_patterns("*.nc"))
    return out


@pytest.fixture(scope="module")
def run_without_truth(tmp_path_factory):
    """grade_models on a copy of business D with no truth file anywhere in it,
    and every read of a file named like a truth file refused."""
    base = tmp_path_factory.mktemp("graded")
    dataset = _copy_without_truth(base)
    assert not [p for p in base.rglob("*") if "truth" in p.name]
    for f in ("grades.json", "grades_summary.md"):      # the dataset's own files: must stay untouched
        (dataset / f).write_bytes(b"committed " + f.encode())
    real_open, real_read = builtins.open, pathlib.Path.read_text
    seen = []

    def guard(path, *a, **k):
        if "truth" in Path(str(path)).name:
            seen.append(str(path))
            raise AssertionError(f"grade_models read {path}")
        return real_open(path, *a, **k)

    def guard_read(self, *a, **k):
        if "truth" in self.name:
            seen.append(str(self))
            raise AssertionError(f"grade_models read {self}")
        return real_read(self, *a, **k)

    mp = pytest.MonkeyPatch()
    mp.setattr(builtins, "open", guard)
    mp.setattr(pathlib.Path, "read_text", guard_read)
    try:
        out = grading.grade_models(dataset=str(dataset))
    finally:
        mp.undo()
    return out, dataset, seen


OUT = grading.DEFAULT_OUT


def test_grade_models_runs_without_truth_json(run_without_truth):
    out, dataset, seen = run_without_truth
    assert "error" not in out and not seen and out["reads_truth"] is False
    assert set(out["headline"]) == {"tv", "olv", "search", "social", "display", "audio", "influencer"}


def test_by_default_the_tool_writes_to_grades_output_not_the_datasets_files(run_without_truth):
    out, dataset, _ = run_without_truth
    assert out["written"] == [f"{OUT}/grades.json", f"{OUT}/grades_summary.md"]
    assert (dataset / OUT / "grades.json").is_file() and (dataset / OUT / "grades_summary.md").is_file()
    for f in ("grades.json", "grades_summary.md"):
        assert (dataset / f).read_bytes() == b"committed " + f.encode(), f


def test_the_tool_the_file_and_the_summary_agree(run_without_truth):
    out, dataset, _ = run_without_truth
    text = (dataset / OUT / "grades_summary.md").read_text(encoding="utf-8")
    written = json.loads((dataset / OUT / "grades.json").read_text(encoding="utf-8"))
    assert out["summary"] == text == summary_markdown(written)
    assert out["where_to_start"] == written["raise_ranking"]
    assert "## Where to start" in out["summary"]


def test_the_file_the_summary_and_the_answer_say_when_grading_ran(run_without_truth):
    """0.12.2: UTC, to the second."""
    out, dataset, _ = run_without_truth
    written = json.loads((dataset / OUT / "grades.json").read_text(encoding="utf-8"))
    at = datetime.strptime(written["graded_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    assert abs((datetime.now(timezone.utc) - at).total_seconds()) < 3600
    assert out["graded_at"] == written["graded_at"]
    assert f"Graded {at:%Y-%m-%d %H:%M:%S} UTC." in out["summary"].splitlines()


def test_grading_twice_differs_only_in_when_it_ran(tmp_path, monkeypatch):
    f = ROOT / "data" / "business_f"
    cfg, models = grading.load_manifest(f)
    files = []
    for when in ("2026-12-22T21:14:05Z", "2027-01-05T08:00:00Z"):
        monkeypatch.setattr(grading, "utc_now", lambda when=when: when)
        grading.write_grades(cfg, models, tmp_path, root=f)
        files.append((tmp_path / "grades.json").read_text(encoding="utf-8"))
        assert json.loads(files[-1])["graded_at"] == when
    assert files[0] != files[1]
    assert files[0].replace("2026-12-22T21:14:05Z", "2027-01-05T08:00:00Z") == files[1]


@pytest.mark.parametrize("when", [None, "", "last week", 5])
def test_grades_without_a_usable_date_read_without_one(when):
    """Every grades.json written before 0.12.2. No date is made up."""
    old = json.loads((D / "grades.json").read_text(encoding="utf-8"))
    old.pop("graded_at", None)                                     # a regrade adds it
    before = summary_markdown(old)
    assert not [line for line in before.splitlines() if line.startswith("Graded ")]
    assert summary_markdown(old | {"graded_at": when}) == before


def test_no_absolute_local_path_in_the_answer_or_the_files(run_without_truth):
    out, dataset, _ = run_without_truth
    texts = {"answer": json.dumps(out),
             **{f: (dataset / OUT / f).read_text(encoding="utf-8") for f in ("grades.json", "grades_summary.md")}}
    local = {str(dataset), dataset.as_posix(), str(dataset.parent.parent), dataset.parent.parent.as_posix(),
             str(ROOT), ROOT.as_posix(), str(Path.home()), Path.home().as_posix()}
    for name, text in texts.items():
        for p in local:
            assert p not in text and p.replace("\\", "\\\\") not in text, (name, p)
        assert not re.search(r"(?<![A-Za-z])[A-Za-z]:[\\/]", text), name       # no drive letters
        assert not re.search(r"\"/(Users|home|tmp|private|var)/", text), name   # no POSIX homes or temp
    written = json.loads(texts["grades.json"])
    assert written["dataset"] == "business_d" and out["paths_relative_to"] == "business_d"
    assert {m["export"] for m in written["models"].values()} == {"hb_plan", "pymc_plan", "meridian_plan_11c"}


def test_an_out_dir_outside_the_folder_given_is_returned_absolute(run_without_truth):
    """The bundled sample's grades go to the user data folder, outside the
    sample's folder: the answer named them as ../../.. chains from the
    package folder (0.12.0). Outside the folder given, it gives them in full."""
    _, dataset, _ = run_without_truth
    elsewhere = dataset.parent.parent / "elsewhere" / "grades"
    out = grading.grade_models(dataset=str(dataset), out_dir=str(elsewhere))
    assert out["written"] == [(elsewhere / f).resolve().as_posix() for f in ("grades.json", "grades_summary.md")]
    assert not re.search(r"(?<!\.)\.\./", json.dumps(out))     # no ../ chain (".../" is an ellipsis)
    assert all(Path(p).is_file() for p in out["written"])


def test_the_tool_reproduces_the_committed_grades(run_without_truth):
    """The script and the tool share write_grades: on a copy of the inputs the
    files equal the committed ones, apart from the paths, which the tool
    writes relative to the folder it was given and the script relative to
    the repository."""
    _, dataset, _ = run_without_truth
    tool = json.loads((dataset / OUT / "grades.json").read_text(encoding="utf-8"))
    tool["dataset"] = "data/business_d"
    for m in tool["models"].values():
        m["export"] = "data/business_d/" + m["export"]
    # v0.12 (approved 2026-12-13): Meridian 11C is left out of agreement and
    # checks that can't be done cap grades, so the tool's files differ from
    # the committed (historical) ones only as tests/grade_changes.py says.
    from grade_changes import check
    from rapid_mmm.grades import summary_markdown
    committed = json.loads((D / "grades.json").read_text(encoding="utf-8"))
    check("business_d", tool, committed)
    # The summary is the summary of the tool's own grades.json.
    own = json.loads((dataset / OUT / "grades.json").read_text(encoding="utf-8"))
    summary = (dataset / OUT / "grades_summary.md").read_text(encoding="utf-8")
    assert summary.startswith("# Evidence grades: business_d") and summary == summary_markdown(own)


def test_export_folders_give_the_same_models_as_the_manifest():
    diag_cfg, manifest = grading.load_manifest(D)
    exports = [str(m["export"]) for m in manifest.values()]
    configs = [str(m["config"]) for m in manifest.values()]
    assert grading.models_from_exports(exports, configs) == manifest
    e_cfg, e_man = grading.load_manifest(ROOT / "data" / "business_e")
    assert e_man["meridian_calibrated"]["uncalibrated"] == ROOT / "data/business_e/meridian_fit"
    given = grading.models_from_exports([str(m["export"]) for m in e_man.values()],
                                        [str(m["config"]) for m in e_man.values()],
                                        {"meridian_calibrated": str(ROOT / "data/business_e/meridian_fit")})
    assert given == e_man


@pytest.mark.parametrize("kwargs, message", [
    ({}, "give a dataset folder or at least one export folder"),
    ({"dataset": "data/business_d", "exports": ["data/business_d/hb_plan"]}, "not both"),
    # v0.12: business C now ships a grading.json; sample A's hb folder has none.
    ({"dataset": "data/hb"}, "has no grading.json"),
    ({"exports": ["data/business_d/hb_plan"], "configs": ["data/business_d/configs/hb_plan.json"]},
     "diagnosis config"),
    ({"exports": ["data/business_d/hb_plan", "data/business_d/pymc_plan"],
      "configs": ["data/business_d/configs/hb_plan.json"], "diagnosis_config": "data/business_d/diagnosis/config.json"},
     "one fit config per export folder"),
    ({"exports": ["data/business_d/hb_plan", "data/business_e/hb_plan"],
      "configs": ["data/business_d/configs/hb_plan.json"] * 2,
      "diagnosis_config": "data/business_d/diagnosis/config.json"}, "two export folders are named hb_plan"),
    ({"exports": ["data/business_d/no_such_fit"], "configs": ["data/business_d/configs/hb_plan.json"],
      "diagnosis_config": "data/business_d/diagnosis/config.json"}, "no export folder"),
    ({"exports": ["data/business_d/hb_plan"], "configs": ["data/business_d/configs/hb_plan.json"],
      "diagnosis_config": "data/business_d/diagnosis/config.json", "uncalibrated": {"meridian_fit": "x"}},
     "not one of the export folders"),
    ({"exports": ["data/business_d/hb_plan"], "configs": ["data/business_d/configs/hb_plan.json"],
      "diagnosis_config": "data/business_d/diagnosis/nothing.json"}, "no diagnosis config"),
])
def test_bad_arguments_are_errors_and_write_nothing(kwargs, message, monkeypatch, tmp_path):
    monkeypatch.chdir(ROOT)
    # v0.12: with no arguments the tool grades the loaded sample when it has a
    # grading.json (business C, the default); sample A's folder has none.
    monkeypatch.setenv("MMM_DATA_DIR", str(ROOT / "data"))
    # v0.12: the tool writes only inside the models folder or the user folder,
    # so the folder this test hands it as out_dir is made the user folder.
    monkeypatch.setenv("RAPID_MMM_HOME", str(tmp_path))
    server.get_models.cache_clear()
    called = []
    monkeypatch.setattr(grading, "write_grades", lambda *a, **k: called.append(a))
    # v0.12: the tool raises a three-part error (the client sees it as an
    # error) instead of returning {"error": ...}, which MCP delivered as a success.
    from rapid_mmm.errors import UserFacingError
    with pytest.raises(UserFacingError) as caught:
        server.grade_models(out_dir=str(tmp_path), **kwargs)
    assert message in str(caught.value), caught.value
    assert not called and not list(tmp_path.iterdir())


@pytest.mark.parametrize("path, root, expected", [
    ("data/business_d/hb_plan", "data/business_d", "hb_plan"),
    ("data/business_e/hb_fit", "data/business_d", "../business_e/hb_fit"),        # outside: relative, not absolute
])
def test_labels_are_relative_to_the_folder_given(path, root, expected):
    assert grading._label(ROOT / path, ROOT / root) == expected


def test_the_default_output_folder_is_inside_the_folder_given():
    assert grading.DEFAULT_OUT == "grades_output"
    for doc in (grading.grade_models.__doc__, server.grade_models.__doc__):
        assert "grades_output" in doc and "out_dir" in doc


@pytest.mark.parametrize("where", ["data/business_d", "data/business_e", "", "some/new/dataset"])
def test_the_default_output_folder_is_git_ignored(where):
    """grade_models writes to grades_output/ by default; .gitignore keeps it
    out of commits at any depth (the committed grades come from the script)."""
    import subprocess

    git = shutil.which("git")
    if not git or not (ROOT / ".git").exists():
        pytest.skip("git isn't available")
    path = "/".join(p for p in (where, grading.DEFAULT_OUT, "grades.json") if p)
    r = subprocess.run([git, "check-ignore", "-q", "--no-index", path], cwd=ROOT)
    assert r.returncode == 0, f"{path} is not ignored"
    r = subprocess.run([git, "check-ignore", "-q", "--no-index", f"{where or '.'}/grades.json"], cwd=ROOT)
    assert r.returncode == 1                                       # the dataset's own grades.json is not
