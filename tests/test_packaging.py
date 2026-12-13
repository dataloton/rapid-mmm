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


def prose(text: str) -> list[tuple[int, str]]:
    """Numbered lines outside fenced code blocks (indented ones too), with
    inline code spans removed: the text a maths renderer would scan."""
    out, fenced = [], False
    for n, line in enumerate(text.split("\n"), 1):
        if re.match(r"^\s*```", line):
            fenced = not fenced
            continue
        if not fenced:
            out.append((n, re.sub(r"`[^`]*`", "", line)))
    return out


def unescaped_dollars(line: str) -> int:
    """Dollar signs not written as \\$ (a \\\\$ counts as escaped too)."""
    return len(re.findall(r"(?<!\\)\$", line))


def readme_linked_docs() -> list[Path]:
    """The repo's Markdown files the README links to (on PyPI they open
    on GitHub, which renders maths between dollar signs too)."""
    targets = {m.split("#")[0] for m in re.findall(r"\]\(([^)\s:]+\.md)(?:#[^)\s]*)?\)",
                                                   (ROOT / "README.md").read_text(encoding="utf-8"))}
    assert targets, "no linked docs found: the pattern is broken"
    return sorted(ROOT / t for t in targets)


def test_the_readme_has_no_unescaped_pair_of_dollars_on_one_line():
    """PyPI runs MathJax over the page, so "$66,300 to $109,000" became
    maths. Every dollar in the README's prose is written as \\$; this is
    stricter than one line, because MathJax pairs dollars across the lines
    of a paragraph too."""
    lines = prose((ROOT / "README.md").read_text(encoding="utf-8"))
    assert any("\\$" in x for _, x in lines), "no escaped dollars found: the check is vacuous"
    assert [(n, x) for n, x in lines if unescaped_dollars(x) >= 2] == [], "pair on one line"
    assert [(n, x) for n, x in lines if unescaped_dollars(x)] == []


def test_the_docs_the_readme_links_to_escape_their_dollars():
    bad = {}
    for path in readme_linked_docs():
        lines = [(n, x) for n, x in prose(path.read_text(encoding="utf-8")) if unescaped_dollars(x)]
        if lines:
            bad[path.relative_to(ROOT).as_posix()] = lines
    assert bad == {}


def test_every_dollar_on_the_pypi_page_reaches_mathjax_escaped():
    """Markdown turns \\$ into a bare $, which MathJax would still pair; the
    build's substitution writes \\\\$, so the page holds \\$ and MathJax
    shows a plain dollar."""
    lines = prose(pypi_readme())
    dollars = [x for _, x in lines if "$" in x]
    assert dollars, "no dollars on the PyPI page: the check is vacuous"
    assert [x for x in dollars if "$" in x.replace("\\\\$", "")] == []
