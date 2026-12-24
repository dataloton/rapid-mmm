"""Exporters write prior_check.json, so grading runs the "priors imply an
absurd media share" check instead of listing it as not assessed (0.12.1
item 1d). The check is the fit gate's own prior predictive calculation
(rapid_mmm.priors), run on the data and the fit config: no posterior, no
refit.
"""

from __future__ import annotations

import importlib.util
import json
import shutil
import types
from pathlib import Path

import pytest

pytest.importorskip("numpy")
pytest.importorskip("pandas")

ROOT = Path(__file__).resolve().parents[1]
F = ROOT / "data" / "business_f"
HB = ROOT / "data" / "hb"
HAS_PMM = importlib.util.find_spec("pymc_marketing") is not None
needs_pmm = pytest.mark.skipif(not HAS_PMM, reason="needs pymc-marketing")


def _ci(path: Path) -> list[float]:
    return json.loads(path.read_text(encoding="utf-8"))["gate"]["media_share"]["ci"]


def test_the_hb_exporter_writes_the_prior_check(tmp_path):
    from rapid_mmm import hb_export as hb
    spec = hb.parse_hb_config(json.loads((HB / "hb_config.json").read_text(encoding="utf-8")), HB)
    data = hb.prepare(spec, hb.read_panel(spec))
    out = hb.write_prior_check(data, spec, tmp_path)
    assert out == tmp_path / "prior_check.json"
    lo, hi = _ci(out)
    assert 0 <= lo < hi


def test_an_hb_model_the_check_cant_read_writes_nothing_and_says_why(tmp_path, capsys):
    """The check covers the half-saturation logistic model only: a Hill model's
    export must still succeed, without the file."""
    from rapid_mmm import hb_export as hb
    cfg = json.loads((HB / "hb_config.json").read_text(encoding="utf-8"))
    cfg.setdefault("model_spec", {})["saturation"] = "hill"
    spec = hb.parse_hb_config(cfg, HB)
    data = hb.prepare(spec, hb.read_panel(spec))
    assert hb.write_prior_check(data, spec, tmp_path) is None
    assert not (tmp_path / "prior_check.json").exists()
    assert "prior_check.json not written" in capsys.readouterr().out


@needs_pmm
def test_the_pymc_exporter_writes_the_prior_check(tmp_path, monkeypatch):
    from rapid_mmm import pymc_export as px
    monkeypatch.chdir(ROOT)                # PyMC-Marketing resolves csv_path against the working folder
    cfg = json.loads((F / "configs" / "pymc.json").read_text(encoding="utf-8"))
    out = px.write_prior_check(cfg, tmp_path)
    assert out == tmp_path / "prior_check.json"
    lo, hi = _ci(out)
    assert 0.01 <= lo < hi <= 0.30           # F's fit passed this gate before sampling


@needs_pmm
def test_a_config_the_pymc_check_cant_read_writes_nothing_and_says_why(tmp_path, monkeypatch, capsys):
    from rapid_mmm import pymc_export as px
    monkeypatch.chdir(ROOT)
    cfg = json.loads((F / "configs" / "pymc.json").read_text(encoding="utf-8"))
    del cfg["model_spec"]["geo_pooling"]
    assert px.write_prior_check(cfg, tmp_path) is None
    assert not (tmp_path / "prior_check.json").exists()
    assert "prior_check.json not written" in capsys.readouterr().out


# Business F's saved models are git-ignored: these re-exports run where they are.
SAVED = ROOT.parent / "rapid-mmm-grading-amend" / "data" / "business_f"


def _saved_fit(engine: str, path: Path) -> None:
    """Skip in the wording conftest's ALLOWED_SKIPS accepts (as
    test_phase2_test_predictions does) when the git-ignored fit is absent."""
    if not path.exists():
        pytest.skip(f"the saved {engine} fit for business F is git-ignored and not in this "
                    "checkout")


def test_an_hb_export_of_a_saved_fit_writes_the_prior_check(tmp_path):
    pytest.importorskip("pymc")
    _saved_fit("hb", SAVED / "hb_fit" / "hb_model" / "posterior.npz")
    from rapid_mmm import hb_export as hb
    args = types.SimpleNamespace(out=str(tmp_path), draws=20, currency="CAD", model_name="hb-f",
                                 outcome="revenue")
    hb._export(str(SAVED / "hb_fit" / "hb_model"), args)
    lo, hi = _ci(tmp_path / "prior_check.json")
    assert 0.01 <= lo < hi <= 0.30


def test_a_pymc_export_of_a_saved_fit_writes_the_prior_check(tmp_path, monkeypatch):
    pytest.importorskip("pymc")
    pytest.importorskip("pymc_marketing")
    _saved_fit("PyMC-Marketing", SAVED / "pymc_fit" / "pymc_model.nc")
    from rapid_mmm import pymc_export as px
    monkeypatch.chdir(ROOT)
    px.main_export(["--model", str(SAVED / "pymc_fit" / "pymc_model.nc"),
                    "--config", str(F / "configs" / "pymc.json"), "--out", str(tmp_path),
                    "--draws", "20", "--currency", "CAD", "--model-name", "pymc-f"])
    lo, hi = _ci(tmp_path / "prior_check.json")
    assert 0.01 <= lo < hi <= 0.30


# ------------------------------------------------------------------ grading

def _copy_f(dst: Path) -> Path:
    """Business F's grading inputs, without truth.json or saved models: the
    two engines whose exporters write prior_check.json (Meridian's doesn't)."""
    out = dst / "business_f"
    out.mkdir(parents=True)
    shutil.copy2(F / "weekly.csv", out / "weekly.csv")
    manifest = json.loads((F / "grading.json").read_text(encoding="utf-8"))
    manifest["models"] = {m: manifest["models"][m] for m in ("hb_fit", "pymc_fit")}
    (out / "grading.json").write_text(json.dumps(manifest), encoding="utf-8")
    for folder in ("diagnosis", "configs", "hb_fit", "pymc_fit"):
        shutil.copytree(F / folder, out / folder, ignore=shutil.ignore_patterns("prior_check.json"))
    return out


def _gate(ci: list[float]) -> str:
    return json.dumps({"gate": {"media_share": {"ci": ci, "median": sum(ci) / 2}}})


@pytest.fixture(scope="module")
def graded(tmp_path_factory):
    from rapid_mmm import grading
    base = tmp_path_factory.mktemp("prior_check")
    none_ = _copy_f(base / "none")
    passes = _copy_f(base / "passes")
    fires = _copy_f(base / "fires")
    one = _copy_f(base / "one")
    (one / "hb_fit" / "prior_check.json").write_text(_gate([0.04, 0.19]), encoding="utf-8")
    for m in ("hb_fit", "pymc_fit"):
        (passes / m / "prior_check.json").write_text(_gate([0.04, 0.19]), encoding="utf-8")
    (fires / "hb_fit" / "prior_check.json").write_text(_gate([0.49, 1.46]), encoding="utf-8")
    (fires / "pymc_fit" / "prior_check.json").write_text(_gate([0.04, 0.19]), encoding="utf-8")
    return {k: json.loads((grading.grade_models(dataset=str(d), out_dir=str(base / f"{k}_out")) and
                           (base / f"{k}_out" / "grades.json")).read_text(encoding="utf-8"))
            for k, d in (("none", none_), ("passes", passes), ("fires", fires), ("one", one))}


def test_without_prior_check_json_the_check_is_not_assessed(graded):
    na = graded["none"]["not_assessed"]["priors_imply_absurd_media_share"]
    assert na == "prior_check.json is not committed for any fit"       # the wording committed grades carry
    assert "prior_check" not in graded["none"]["models"]["hb_fit"]     # committed grades stay as they were
    one = graded["one"]["not_assessed"]["priors_imply_absurd_media_share"]
    assert "pymc_fit" in one and "hb_fit" not in one                   # only the model without the file


def test_with_prior_check_json_the_check_runs_and_isnt_listed(graded):
    g = graded["passes"]
    assert "priors_imply_absurd_media_share" not in g["not_assessed"]
    for m in ("hb_fit", "pymc_fit"):
        pc = g["models"][m]["prior_check"]
        expected = {"file": "prior_check.json", "media_share_ci": [0.04, 0.19], "low": 0.01, "high": 0.3,
                    "fired": False}
        assert {k: pc[k] for k in expected} == expected and "4% to 19%" in pc["detail"]
    assert {c: h["roi_grade"] for c, h in g["headline"].items()} == \
        {c: h["roi_grade"] for c, h in graded["none"]["headline"].items()}


def test_a_prior_that_implies_media_is_most_of_revenue_fires_and_caps_at_d(graded):
    hb = graded["fires"]["models"]["hb_fit"]
    assert hb["prior_check"]["fired"] is True
    for ch, c in hb["channels"].items():
        assert c["roi_grade"] == "D", ch
        assert "priors-imply-absurd-media-share" in json.dumps(c["components"]["kb"]), ch
    assert all(c["roi_grade"] != "D" for c in graded["fires"]["models"]["pymc_fit"]["channels"].values())
