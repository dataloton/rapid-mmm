"""What the published package needs, checked without building it.

A wheel installed from PyPI has no checkout around it: the server's
default models must come from inside the package, nothing may write
there, and the README must read on PyPI, which resolves no relative link,
adds no heading ids and draws no Mermaid. The publish workflow builds the
wheel and smoke-tests it in a fresh environment; these tests keep the
configuration that build reads in step with the repository.
"""
import json
import re
import tomllib
from pathlib import Path

import pytest

from rapid_mmm import models, registry

ROOT = Path(__file__).resolve().parents[1]
PYPROJECT = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
HATCH = PYPROJECT["tool"]["hatch"]


def sample_sources() -> set[str]:
    """data/models.json, every folder it lists, and sample A's run file
    (whose exports must be among them), as repository paths."""
    listed = json.loads((ROOT / "data" / "models.json").read_text(encoding="utf-8"))
    run = json.loads((ROOT / "data" / "report.json").read_text(encoding="utf-8"))
    assert {m["export"] for m in run["models"].values()} <= set(listed.values())
    return {"data/models.json", "data/report.json"} | {f"data/{folder}" for folder in listed.values()}


def test_the_wheel_ships_every_sample_the_default_models_list():
    force = HATCH["build"]["targets"]["wheel"]["force-include"]
    assert set(force) == sample_sources()
    for src, dest in force.items():
        assert dest == "rapid_mmm/sample_data/" + src.removeprefix("data/"), (src, dest)
        assert (ROOT / src).exists(), src


def test_the_sdist_holds_only_what_the_wheel_is_built_from():
    """Exactly the source, the samples the wheel copies in, and the top
    files: no .claude/, .github/, tests, docs or synthetic businesses."""
    include = set(HATCH["build"]["targets"]["sdist"]["only-include"])
    top = {"/src", "/README.md", "/LICENSE", "/THIRD_PARTY_NOTICES.md", "/CHANGELOG.md", "/CITATION.cff"}
    assert include == top | {"/" + s for s in sample_sources()}
    for f in PYPROJECT["project"]["license-files"]:
        assert "/" + f in include or any(f.startswith(i.lstrip("/") + "/") for i in include), f


def test_default_data_dir_prefers_the_packaged_samples(tmp_path):
    pkg = tmp_path / "site-packages" / "rapid_mmm"
    pkg.mkdir(parents=True)
    # No sample_data: a checkout, whose data/ is two levels up.
    assert models.default_data_dir(pkg) == tmp_path / "data"
    (pkg / "sample_data").mkdir()
    assert models.default_data_dir(pkg) == pkg / "sample_data"


def test_a_checkout_still_loads_data():
    assert models.DEFAULT_DATA_DIR == ROOT / "data"
    assert not models.PACKAGED_SAMPLES.exists(), "src/rapid_mmm/sample_data is made by the build only"


def test_nothing_is_registered_inside_the_packaged_samples(tmp_path, monkeypatch):
    samples = tmp_path / "rapid_mmm" / "sample_data"
    samples.mkdir(parents=True)
    monkeypatch.setattr(models, "PACKAGED_SAMPLES", samples.resolve())
    with pytest.raises(ValueError, match="read-only.*MMM_EXPERIMENTS"):
        registry.register(samples / "experiments", {"id": "tv-test"})
    assert not (samples / "experiments").exists()


def pypi_readme() -> str:
    """README.md after the build's substitutions (hatch-fancy-pypi-readme
    applies them in order with re.sub)."""
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    for s in HATCH["metadata"]["hooks"]["fancy-pypi-readme"]["substitutions"]:
        text = re.sub(s["pattern"], s["replacement"], text)
    return text


def test_the_pypi_readme_has_only_absolute_links_and_no_mermaid():
    text = pypi_readme()
    inline = re.findall(r"\]\(([^)\s]+)", text)
    assert inline, "no links found: the pattern is broken"
    assert [u for u in inline if not u.startswith(("https://", "mailto:"))] == []
    assert re.findall(r"^\[[^\]]+\]:\s*(?!https?://)\S+", text, re.M) == [], "reference-style relative link"
    assert re.findall(r'(?:href|src)="(?!https?://)', text) == [], "relative HTML link"
    assert "```mermaid" not in text
    assert "https://raw.githubusercontent.com/dataloton/rapid-mmm/main/docs/images/" in text
