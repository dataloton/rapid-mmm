"""The PyPI publish workflow: started only by a published release, a
read-only token except where trusted publishing needs one, the release tag
checked against the built files before anything is uploaded, TestPyPI and
a smoke test before PyPI, expressions reaching the shell through env only,
and the same action versions as the other workflows.

The workflow file is read as text (no YAML library in the dev extras)."""

from __future__ import annotations

import io
import os
import re
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
WORKFLOWS = ROOT / ".github" / "workflows"
WORKFLOW = WORKFLOWS / "publish.yml"


def _text() -> str:
    return WORKFLOW.read_text(encoding="utf-8").replace("\r\n", "\n")


def _lines() -> list[str]:
    return _text().split("\n")


def _top_level_block(key: str) -> list[str]:
    lines = _lines()
    start = [i for i, x in enumerate(lines) if re.match(rf"^['\"]?{key}['\"]?\s*:", x)]
    assert len(start) == 1, f"expected one top-level {key!r} in publish.yml"
    block = []
    for x in lines[start[0] + 1:]:
        if x and not x.startswith((" ", "#")):
            break
        block.append(x)
    return block


def _jobs() -> dict[str, str]:
    """Each job's text, keyed by its name."""
    out: dict[str, list[str]] = {}
    name = None
    for x in _top_level_block("jobs"):
        m = re.match(r"^  ([A-Za-z0-9_-]+):\s*$", x)
        if m:
            name = m.group(1)
            out[name] = []
        elif name:
            out[name].append(x)
    return {k: "\n".join(v) for k, v in out.items()}


def _needs(job: str) -> set[str]:
    m = re.search(r"^    needs:\s*(.+)$", _jobs()[job], re.M)
    return set(re.findall(r"[A-Za-z0-9_-]+", m.group(1))) if m else set()


def _uses(text: str) -> dict[str, set[str]]:
    out: dict[str, set[str]] = {}
    for action, ref in re.findall(r"uses:\s*([\w.-]+/[\w.-]+)@([\w./-]+)", text):
        out.setdefault(action, set()).add(ref)
    return out


def test_only_a_published_release_starts_it():
    on = [x for x in _top_level_block("on") if x.strip()]
    assert on == ["  release:", "    types: [published]"]


def test_only_the_publishing_jobs_get_an_id_token():
    assert [x.strip() for x in _top_level_block("permissions") if x.strip()] == ["contents: read"]
    with_token = {j for j, t in _jobs().items() if "id-token: write" in t}
    assert with_token == {"testpypi", "pypi"}
    for job, env in (("testpypi", "testpypi"), ("pypi", "pypi")):
        assert re.search(rf"environment:\n\s+name: {env}\n", _jobs()[job]), job
        assert "pypa/gh-action-pypi-publish@release/v1" in _jobs()[job]
    assert "repository-url: https://test.pypi.org/legacy/" in _jobs()["testpypi"]
    assert "repository-url" not in _jobs()["pypi"]


def test_pypi_comes_last_after_testpypi_and_the_smoke_tests():
    assert _needs("smoke") == {"build"}
    assert _needs("testpypi") >= {"build", "smoke"}
    assert _needs("testpypi-install") >= {"testpypi"}
    assert _needs("pypi") == {"testpypi-install"}
    assert "smoke_wheel.py" in _jobs()["smoke"] and "smoke_wheel.py" in _jobs()["testpypi-install"]
    assert (ROOT / "scripts" / "smoke_wheel.py").is_file()


def test_the_tag_is_checked_against_the_built_files_before_any_upload():
    build = _jobs()["build"]
    built = build.index("python -m build")
    check = build.index("The release tag equals the built package's version")
    upload = build.index("actions/upload-artifact@")
    assert built < check < upload
    # Nothing in this job publishes; the publishing jobs only download the
    # artifact the checked build uploaded.
    assert "gh-action-pypi-publish" not in build


def test_expressions_reach_the_shell_through_env_only():
    text = _text() + "\n"
    run_blocks = re.findall(r"run:\s*[|>]-?\n((?:\s{10,}[^\n]*\n)+)", text)
    run_lines = re.findall(r"run:\s*([^|>\n][^\n]*)", text)
    assert run_blocks
    assert all("${{" not in b for b in run_blocks + run_lines)


def test_action_versions_match_the_other_workflows():
    mine = _uses(_text())
    others = _uses("\n".join((WORKFLOWS / f).read_text(encoding="utf-8")
                             for f in ("tests.yml", "pages.yml", "meridian.yml", "timing.yml")))
    for action in ("actions/checkout", "actions/setup-python", "actions/upload-artifact"):
        assert mine[action] == others[action], action
    # download-artifact is new here: the same major as upload-artifact.
    assert mine["actions/download-artifact"] == mine["actions/upload-artifact"]
    assert mine["pypa/gh-action-pypi-publish"] == {"release/v1"}


def _tag_check_script() -> str:
    build = _jobs()["build"]
    body = build.split("python - <<'EOF'\n", 1)[1].split("\n          EOF", 1)[0]
    return "\n".join(x[10:] for x in body.split("\n"))


def _fake_dist(folder: Path, wheel_version: str, sdist_version: str) -> None:
    folder.mkdir()
    with zipfile.ZipFile(folder / f"rapid_mmm-{wheel_version}-py3-none-any.whl", "w") as z:
        z.writestr(f"rapid_mmm-{wheel_version}.dist-info/METADATA",
                   f"Metadata-Version: 2.4\nName: rapid-mmm\nVersion: {wheel_version}\n")
    data = f"Metadata-Version: 2.4\nName: rapid-mmm\nVersion: {sdist_version}\n".encode()
    with tarfile.open(folder / f"rapid_mmm-{sdist_version}.tar.gz", "w:gz") as t:
        info = tarfile.TarInfo(f"rapid_mmm-{sdist_version}/PKG-INFO")
        info.size = len(data)
        t.addfile(info, io.BytesIO(data))


@pytest.mark.parametrize("tag, wheel, sdist, ok", [
    ("v0.11.2", "0.11.2", "0.11.2", True),
    ("v0.11.1", "0.11.2", "0.11.2", False),
    ("0.11.2", "0.11.2", "0.11.2", False),
    ("v0.11.2rc1", "0.11.2", "0.11.2", False),
    ("v0.11.2", "0.11.2", "0.11.1", False),
])
def test_the_tag_check_fails_unless_the_tag_is_v_plus_the_built_version(tmp_path, tag, wheel, sdist, ok):
    _fake_dist(tmp_path / "dist", wheel, sdist)
    out = tmp_path / "github_output"
    out.write_text("", encoding="utf-8")
    env = {**os.environ, "TAG": tag, "GITHUB_OUTPUT": str(out)}
    r = subprocess.run([sys.executable, "-c", _tag_check_script()], cwd=tmp_path, env=env,
                       capture_output=True, text=True)
    assert (r.returncode == 0) == ok, r.stdout + r.stderr
    assert out.read_text(encoding="utf-8") == (f"version={tag[1:]}\n" if ok else "")
