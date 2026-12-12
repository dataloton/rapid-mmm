"""The dashboard's run-file input and its health gate (v0.11 dashboard step 1).

``--run report.json`` reads a report run file through the report's reader,
which refuses truth files. Models failing the shared health standard are in
no number or chart on the page, checked on the page as a reader sees it
(tests/js/page_text.js): a planted failed model changes no text but its own
notice and no chart at all.

The page checks need Node (see test_dashboard_page.py): skipped without it
unless REQUIRE_NODE=1, as in CI.
"""

from __future__ import annotations

import json
import shutil
from dataclasses import replace
from pathlib import Path

import pytest

from dashboard_helpers import E, ROOT, node, read_page  # noqa: F401  (node is a fixture)
from rapid_mmm.dashboard import build, build_payload, load_run, main, model_status, write_page
from rapid_mmm.models import ModelSet
from rapid_mmm.report.data import TruthFileRefused, is_truth_path
from rapid_mmm.results import MMMResults


# ---------- --run

def test_a_run_file_gives_the_reports_names_and_inputs():
    r = load_run(E / "report.json")
    assert r.labels == {"hb_fit": "Hierarchical Bayesian", "pymc_likelihood": "PyMC-Marketing",
                        "meridian_fit": "Meridian", "meridian_calibrated": "Meridian (calibrated)"}
    assert r.models.names == list(r.labels)
    assert r.grades and r.readout_checks
    assert sorted(x["id"] for x in r.experiments) == sorted(p.stem for p in (E / "experiments").glob("*.json"))


@pytest.mark.parametrize("key", ["grades", "readout_checks", "experiments"])
def test_an_input_named_as_an_answer_key_is_refused(tmp_path, key):
    # Test names stay clear of the word: pytest names tmp_path after them.
    """Every other input points at business E's real files, so only the
    planted one can be refused; the message must name it (pytest's own
    folder names must not be what is refused)."""
    run = json.loads((E / "report.json").read_text(encoding="utf-8"))
    run["models"] = {k: {**v, "export": (E / v["export"]).as_posix()} for k, v in run["models"].items()}
    for k in ("grades", "readout_checks", "experiments"):
        run[k] = (E / run[k]).as_posix()
    if key == "experiments":
        (tmp_path / "exps").mkdir()
        (tmp_path / "exps" / "planted_truth.json").write_text("{}", encoding="utf-8")
        run[key] = "exps"
    else:
        (tmp_path / "planted_truth.json").write_text("{}", encoding="utf-8")
        run[key] = "planted_truth.json"
    path = tmp_path / "report.json"
    path.write_text(json.dumps(run), encoding="utf-8")
    with pytest.raises(TruthFileRefused, match="planted_truth.json"):
        load_run(path)


def test_an_export_folder_named_as_an_answer_key_is_refused(tmp_path):
    shutil.copytree(E / "pymc_fit", tmp_path / "truth_fit")
    path = tmp_path / "report.json"
    path.write_text(json.dumps({"models": {"x": {"export": "truth_fit", "engine": "pymc"}}}),
                    encoding="utf-8")
    with pytest.raises(TruthFileRefused, match="truth_fit"):
        load_run(path)


TRUTH = ["truth.json", "truth/x.json", "source/truth/experiment_results.json", "test_truth.json",
         "planted_truth_v6.json", "business_e_truth.py", "TRUTH/x.json", "a/truth-file.json"]
NOT_TRUTH = ["truthful-brand/grades.json", "untruth.json", "truths.json", "grades.json",
             "business_e/hb_fit/model_info.json", "notruthhere/x.json"]


@pytest.mark.parametrize("path", TRUTH)
def test_a_truth_file_is_a_word_in_a_name(path):
    assert is_truth_path(path)


@pytest.mark.parametrize("path", NOT_TRUTH)
def test_a_name_that_only_contains_truth_is_not_a_truth_file(path):
    assert not is_truth_path(path)


def test_a_run_file_in_a_truthful_folder_is_read(tmp_path):
    """The rule is by name, not substring: a brand folder called
    truthful-brand holds an ordinary run, and both readers take it."""
    from rapid_mmm.report.data import read_json
    d = tmp_path / "truthful-brand"
    shutil.copytree(E / "pymc_fit", d / "pymc_fit")
    (d / "grades.json").write_text((E / "grades.json").read_text(encoding="utf-8"), encoding="utf-8")
    (d / "report.json").write_text(json.dumps({"models": {"pymc_fit": {"export": "pymc_fit", "engine": "pymc"}},
                                               "grades": "grades.json"}), encoding="utf-8")
    r = load_run(d / "report.json")
    assert r.labels == {"pymc_fit": "PyMC-Marketing"} and r.grades == read_json(d / "grades.json")


def _run_in(folder, **inputs):
    folder.mkdir(parents=True)
    shutil.copytree(E / "pymc_fit", folder / "pymc_fit")
    for name, src in inputs.items():
        (folder / src.name).write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
    run = {"models": {"pymc_fit": {"export": "pymc_fit", "engine": "pymc"}},
           **{k: v.name for k, v in inputs.items()}}
    (folder / "report.json").write_text(json.dumps(run), encoding="utf-8")
    return folder / "report.json"


def test_a_run_inside_a_truth_named_folder_loads(tmp_path):
    """Only what the run file names, below its folder, is judged: a run kept
    in truth-studies/ (or under a folder named truth) is read by both the
    dashboard and the report's reader."""
    from rapid_mmm.report.data import read_json
    for parent in ("truth-studies", "truth/studies"):
        path = _run_in(tmp_path / parent / "brand", grades=E / "grades.json")
        r = load_run(path)
        assert r.labels == {"pymc_fit": "PyMC-Marketing"} and r.grades, parent
        assert read_json(path, path.parent)["grades"] == "grades.json"
        assert is_truth_path(path) and not is_truth_path(path, path.parent)


def test_a_truth_file_named_by_a_run_in_such_a_folder_is_still_refused(tmp_path):
    path = _run_in(tmp_path / "truth-studies" / "brand", grades=E / "grades.json")
    (path.parent / "planted_truth.json").write_text("{}", encoding="utf-8")
    run = json.loads(path.read_text(encoding="utf-8"))
    run["readout_checks"] = "planted_truth.json"
    path.write_text(json.dumps(run), encoding="utf-8")
    with pytest.raises(TruthFileRefused, match="planted_truth.json"):
        load_run(path)


def test_run_is_exclusive_with_models_and_dataset(tmp_path):
    for extra in (["--models", "data"], ["--dataset", "a", "A", "data"]):
        with pytest.raises(SystemExit):
            main(["--run", str(E / "report.json"), "--out", str(tmp_path)] + extra)


# ---------- fix 1: a failed model is in no number

def planted() -> MMMResults:
    """Business E's PyMC-Marketing fit with an R-hat of 3.8: its channels and
    numbers are all its own, so any of them reaching sample A's page shows."""
    r = MMMResults.load(E / "pymc_fit")
    return replace(r, health={**(r.health or {}), "max_r_hat": 3.8, "max_r_hat_parameter": "planted"})


def test_the_planted_model_fails_and_the_report_leaves_out_the_same_fits():
    assert model_status(planted()) == "FAIL"
    from rapid_mmm.report import data as rdata
    report = rdata.load(E / "report.json")
    payload = build_payload(load_run(E / "report.json").models)
    assert [f["model"] for f in payload["failed_models"]] == list(report.left_out)
    assert set(payload["per_model"]) == set(report.models)


@pytest.fixture(scope="module")
def sample_a():
    # Named, not found through the package's default, so the test reads this
    # checkout's sample whichever copy of the code is imported.
    return ModelSet.from_env({"MMM_MODELS": str(ROOT / "data" / "models.json")})


def _page(node_, payload, tmp_path_factory, name):
    return read_page(node_, write_page(payload, tmp_path_factory.mktemp(name)))


def _strings(page: dict) -> str:
    parts = [page["subtitle"]]
    for t in page["tabs"].values():
        parts += t["visible"] + t["hover"] + t["collapsed"]
        for c in t["charts"]:
            parts += [c["title"] or "", *c["labels"], *c["axes"], *c["tooltips"], *c["annotations"],
                      *[d["label"] or "" for d in c["datasets"]]]
    return "\n".join(parts)


def _chart_numbers(page: dict) -> set[float]:
    out: set[float] = set()

    def walk(v):
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            out.add(float(v))
        elif isinstance(v, list):
            for x in v:
                walk(x)
        elif isinstance(v, dict):
            for x in v.values():
                walk(x)
    for t in page["tabs"].values():
        for c in t["charts"]:
            for d in c["datasets"]:
                walk(d["data"])
    return out


@pytest.mark.parametrize("where", ["first", "last"])
def test_a_failed_model_changes_nothing_but_its_own_notice(node, sample_a, tmp_path_factory, where):
    """Planted first it would have been the default model; planted last, one
    of four. Either way every chart is identical to the page without it, every
    tab's text is too apart from the overview's notice and the health tab's
    card at its end, and none of its own channels or numbers appear."""
    bad = planted()
    models = ({"planted": bad, **sample_a.models} if where == "first" else {**sample_a.models, "planted": bad})
    payload = build_payload(ModelSet(models, sample_a.evidence))
    assert payload["default_model"] == sample_a.default
    assert [f["model"] for f in payload["failed_models"]] == ["planted"]
    base = _page(node, build_payload(sample_a), tmp_path_factory, "base")
    got = _page(node, payload, tmp_path_factory, f"planted_{where}")

    assert got["subtitle"] == base["subtitle"]
    assert list(got["tabs"]) == list(base["tabs"])
    notice = payload["failed_models"][0]["notice"]
    for tab, t in got["tabs"].items():
        b = base["tabs"][tab]
        assert t["charts"] == b["charts"], tab
        assert t["hover"] == b["hover"], tab
        assert t["collapsed"] == b["collapsed"], tab
        if tab == "overview":
            assert t["visible"] == ["Left out:", notice] + b["visible"]
        elif tab == "health":
            assert t["visible"][:len(b["visible"])] == b["visible"]
            card = t["visible"][len(b["visible"]):]
            assert card[0] == "Planted: left out"
            assert "Max R-hat is 3.800 (planted): above 1.05, so the chains did not converge; " \
                   "the results are unreliable." in card
        else:
            assert t["visible"] == b["visible"], tab

    text = _strings(got)
    own = set(bad.channels) - {c for r in sample_a.models.values() for c in r.channels}
    assert own, "the planted model needs channels of its own"
    for c in own:
        assert c not in text.lower().replace(" ", "_"), c
    numbers = _chart_numbers(got)
    # Its ROIs as the page writes them (two decimals) are in no visible,
    # hover, collapsed or chart text, wherever the page without it doesn't
    # already show the same figure for another model.
    base_text, checked = _strings(base), 0
    for c in bad.channels:
        roi = bad.channel_roi(c)
        assert roi["roi"] not in numbers, c
        shown = f"{roi['roi']:.2f}"
        if shown not in base_text:
            checked += 1
            assert shown not in text, (c, shown)
    assert checked >= len(bad.channels) // 2, "too few of its ROIs can be told apart from sample A's"
    assert "Planted" not in "\n".join(_strings({"subtitle": "", "tabs": {
        k: {"visible": [], "hover": [], "collapsed": [], "charts": t["charts"]}
        for k, t in got["tabs"].items()}})), \
        "a failed model's name is in a chart"


def test_with_every_model_failing_the_page_is_health_only(node, tmp_path_factory):
    payload = build_payload(ModelSet({"planted": planted()}))
    assert payload["health_only"] and payload["models"] == [] and payload["per_model"] == {}
    got = _page(node, payload, tmp_path_factory, "all_failed")
    assert list(got["tabs"]) == ["health"]
    assert got["subtitle"] == "No model passes the health checks, so no results are shown"
    assert got["tabs"]["health"]["charts"] == []
    visible = got["tabs"]["health"]["visible"]
    assert "Planted: left out" in visible
    assert any(v.startswith("Max R-hat is 3.800") for v in visible)
    bad = planted()
    for c in bad.channels:
        assert f"{bad.channel_roi(c)['roi']:.2f}" not in " ".join(visible), c


def test_business_e_with_run_leaves_out_its_failed_fit_everywhere(node, tmp_path):
    got = read_page(node, build(None, tmp_path, run=E / "report.json"))
    assert got["subtitle"] == "3 models: Hierarchical Bayesian, PyMC-Marketing, Meridian · national"
    name = "Meridian (calibrated)"
    for tab, t in got["tabs"].items():
        for c in t["charts"]:
            blob = json.dumps(c, ensure_ascii=False)
            assert name not in blob and "calibrated" not in blob.lower(), (tab, c["id"])
        if tab not in ("overview", "health"):
            assert name not in " ".join(t["visible"] + t["hover"]), tab
    # Only business E's synthetic-business note (its run file's flag) comes
    # before the notice.
    from rapid_mmm.dashboard import SYNTHETIC_NOTE
    vis = got["tabs"]["overview"]["visible"]
    i = vis.index("Left out:")
    assert vis[:i] == [SYNTHETIC_NOTE, "Read the case study", "."]
    assert vis[i + 1].startswith(f"{name} fails ")
    assert f"{name}: left out" in got["tabs"]["health"]["visible"]
