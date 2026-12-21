"""Grading reads the registry the experiment tools write (0.12.1).

Two bugs found by reading the code during the response-formats work:

1. A planned test (registered by design_experiment's ``register_as``, no
   lift yet) crashed grade_models with a KeyError on ``rec["lift"]``
   whenever grading and the registry read the same folder. Planned tests
   are now left out of the grades and named in the answer.
2. On the installed sample, grading read ``experiments/`` inside the
   package while design_experiment and analyze_experiment saved to the
   user folder's registry, so an analysed, registered test never counted.
   Grading now finds the registry with ``registry.registry_dir``, as the
   experiment tools do, with ``MMM_EXPERIMENTS`` still overriding it.

Each test grades a copy of business F, so nothing committed is written.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

pytest.importorskip("pandas")

from rapid_mmm import analysis, models, registry, server  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
F = ROOT / "data" / "business_f"

# A two-geo search go-dark inside business F's weeks (search runs every week).
TREATED = {"mb_winnipeg": 2465.55, "sk_regina": 7765.18}
CONTROL = ["ab_calgary", "ab_edmonton", "bc_victoria", "ns_halifax", "on_hamilton", "qc_quebec_city"]


def plan(exp_id: str) -> dict:
    """A planned test as design_experiment registers it: no lift yet."""
    return {"id": exp_id, "design_type": "go_dark", "channel": "search", "outcome": "revenue",
            "start_date": "2025-07-07", "end_date": "2025-08-25", "weeks": 8, "source": "planned",
            "geos": {"treatment": list(TREATED), "control": CONTROL},
            "spend": {"x": dict(TREATED), "delta_x": {g: -x for g, x in TREATED.items()}}}


def _res(method: str) -> dict:
    """A method's result as analysis.run_method returns it, passing its own
    checks (as tests/test_experiments.py's stand-in does)."""
    out = {"method": method, "estimate": -40000.0, "se": 12000.0, "ci": [-60000.0, -20000.0],
           "ci_level": 0.9, "weeks": 8, "measures": "lift"}
    if method == "causalpy":
        out["sampler"] = {"mcmc": True, "max_r_hat": 1.0, "divergences": 0, "draws": 4000,
                          "min_ess_bulk": 1000.0}
        out["pre_fit_r2"] = {"treated": 0.8}
    return out


@pytest.fixture
def no_subprocess_methods(monkeypatch):
    """analyze_experiment without PyFixest or CausalPy installed."""
    monkeypatch.setattr(analysis, "run_method", lambda method, spec, env=None: _res(method))


@pytest.fixture
def clean_env(monkeypatch):
    for k in ("MMM_EXPERIMENTS", "MMM_MODELS", "MMM_GEO_DATA", "MMM_RUNS"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(server, "require_extra", lambda *a, **k: None)
    server.get_models.cache_clear()
    yield monkeypatch
    server.get_models.cache_clear()


def copy_f(dest: Path) -> Path:
    shutil.copytree(F, dest, ignore=shutil.ignore_patterns("truth.json", "runs", "grades_output"))
    return dest


@pytest.fixture
def own_models(tmp_path, clean_env):
    """Business F copied to a folder of the user's own: the diagnosis config
    is in <models>/diagnosis/, so grading and the registry share a folder."""
    folder = copy_f(tmp_path / "my models")
    clean_env.setenv("MMM_DATA_DIR", str(folder))
    return folder


@pytest.fixture
def installed_sample(tmp_path, clean_env):
    """Business F as the installed package ships it."""
    package = tmp_path / "site-packages" / "rapid_mmm" / "sample_data"
    folder = copy_f(package / "business_f")
    clean_env.setattr(models, "PACKAGED_SAMPLES", package.resolve())
    clean_env.setenv("MMM_DATA_DIR", str(folder))
    return folder


def grades_file(answer: dict, given: Path) -> dict:
    p = Path(answer["written"][0])
    return json.loads((p if p.is_absolute() else given / p).read_text(encoding="utf-8"))


def search_tests(grades: dict) -> dict[str, list[str]]:
    """Per model, the registry tests graded in search's experiment component."""
    out = {}
    for m, g in grades["models"].items():
        comp = g["channels"]["search"]["components"]["experiment"]
        out[m] = [r["id"] for r in (comp.get("value") or {}).get("records") or []]
    return out


def test_a_planned_test_is_named_in_the_answer_not_graded(own_models):
    folder = registry.registry_dir(workspace=server._workspace())
    assert folder == own_models / "experiments"           # where design_experiment registers
    registry.register(folder, plan("planned-search"))
    answer = server.grade_models()
    said = "1 planned test not graded yet: no results (planned-search)."
    assert answer["not_graded_yet"] == said, answer.get("not_graded_yet")
    assert said in answer["summary"]
    grades = grades_file(answer, own_models)
    assert grades["not_assessed"]["planned_tests"] == said
    for m, ids in search_tests(grades).items():
        assert ids == [], (m, ids)
        comp = grades["models"][m]["channels"]["search"]["components"]["experiment"]
        assert "planned-search" in comp["reason"] and "no result yet" in comp["reason"], comp


def test_an_answer_without_planned_tests_has_no_note(own_models):
    answer = server.grade_models()
    assert "not_graded_yet" not in answer
    assert "planned_tests" not in grades_file(answer, own_models)["not_assessed"]


def test_an_analysed_test_on_the_installed_sample_counts_in_the_grades(installed_sample,
                                                                       no_subprocess_methods):
    from rapid_mmm.errors import user_data_dir
    folder = registry.registry_dir(workspace=server._workspace())
    assert folder.resolve().is_relative_to(user_data_dir().resolve())   # never inside the package
    registry.register(folder, plan("f-search-go-dark"))
    out = server.analyze_experiment("f-search-go-dark")
    assert out["registered"]["revision"] == 2, out
    answer = server.grade_models()
    grades = grades_file(answer, installed_sample)
    assert "experiments" not in grades["not_assessed"], grades["not_assessed"]
    assert all(ids == ["f-search-go-dark"] for ids in search_tests(grades).values()), search_tests(grades)
    assert "not_graded_yet" not in answer
    assert not (installed_sample / "experiments").exists()


def test_records_an_older_version_left_in_the_package_are_moved_then_graded(installed_sample, tmp_path):
    """Decided 2026-12-20 (DECISIONS.md): grading moves them with the
    experiment tools' checked move (registry.move_out_of_package), never
    reads both folders."""
    from rapid_mmm.errors import user_data_dir
    made = tmp_path / "made"                            # register refuses the package folder now
    registry.register(made, plan("left-in-package"))
    rec = registry.get(made, "left-in-package")
    rec["lift"] = {"estimate": -40000.0, "se": 12000.0, "ci": [-60000.0, -20000.0], "ci_level": 0.9,
                   "method": "pyfixest"}
    registry.register(made, rec)
    old = installed_sample / "experiments"              # where 0.11 wrote it, inside the package
    shutil.copytree(made, old)
    answer = server.grade_models()
    grades = grades_file(answer, installed_sample)
    assert all(ids == ["left-in-package"] for ids in search_tests(grades).values()), search_tests(grades)
    new = user_data_dir() / "business_f" / "experiments"
    assert registry.get(new, "left-in-package")["revision"] == 2
    assert not old.exists()
    assert any("moved 1 registry file(s)" in n for n in registry.take_move_notes())


def test_with_mmm_experiments_set_both_tools_use_that_folder(own_models, clean_env,
                                                             no_subprocess_methods, tmp_path):
    # A test analysed in the models folder's own registry, before MMM_EXPERIMENTS is set.
    registry.register(own_models / "experiments", plan("default-search"))
    server.analyze_experiment("default-search")
    shared = tmp_path / "shared registry"
    clean_env.setenv("MMM_EXPERIMENTS", str(shared))
    assert server.list_experiments()["experiments"] == []
    answer = server.grade_models()                      # the folder doesn't exist yet: no tests
    grades = grades_file(answer, own_models)
    assert all(ids == [] for ids in search_tests(grades).values()), search_tests(grades)
    assert "MMM_EXPERIMENTS" in grades["not_assessed"]["experiments"], grades["not_assessed"]
    # The experiment tools write there, and grading reads it.
    registry.register(registry.registry_dir(workspace=server._workspace()), plan("shared-search"))
    server.analyze_experiment("shared-search")
    assert server.list_experiments()["registry"] == str(shared)
    assert [t["id"] for t in server.list_experiments()["experiments"]] == ["shared-search"]
    grades = grades_file(server.grade_models(), own_models)
    assert all(ids == ["shared-search"] for ids in search_tests(grades).values()), search_tests(grades)
