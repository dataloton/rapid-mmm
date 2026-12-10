"""The NumPyro timing workflow: started by hand only, and it uploads what the
timing script writes, with the runner recorded.

The workflow file is read as text (no YAML library in the dev extras)."""

from __future__ import annotations

import importlib.util
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = ROOT / ".github" / "workflows" / "timing.yml"
# The partial v0.9 run, kept as recorded; the GitHub run is committed beside it.
TIMING_JSON = ROOT / "data" / "business_c" / "numpyro_timing.json"
GHA_JSON = ROOT / "data" / "business_c" / "numpyro_timing_gha.json"


def _lines() -> list[str]:
    return WORKFLOW.read_text(encoding="utf-8").replace("\r\n", "\n").split("\n")


def _top_level_block(key: str) -> list[str]:
    """The lines under a top-level key, up to the next top-level key."""
    lines = _lines()
    start = [i for i, x in enumerate(lines) if re.match(rf"^['\"]?{key}['\"]?\s*:", x)]
    assert len(start) == 1, f"expected one top-level {key!r} in timing.yml"
    block = []
    for x in lines[start[0] + 1:]:
        if x and not x.startswith((" ", "#")):
            break
        block.append(x)
    return block


def test_the_workflow_is_started_by_hand_only():
    first_line = next(x for x in _lines() if re.match(r"^['\"]?on['\"]?\s*:", x))
    assert first_line.split(":", 1)[1].strip() == "", "triggers must be listed as a block"
    triggers = {m.group(1) for x in _top_level_block("on")
                if (m := re.match(r"^  ([A-Za-z_]+)\s*:", x))}
    assert triggers == {"workflow_dispatch"}


def test_it_uploads_the_file_the_timing_script_writes_even_after_a_failure():
    text = "\n".join(_lines())
    out = re.search(r"scripts/numpyro_timing\.py[^\n]*\n(?:[^\n]*\n)*?\s*--out (\S+)", text)
    assert out, "the workflow must run scripts/numpyro_timing.py with --out"
    folder = out.group(1).rsplit("/", 1)[0]
    # Named as it is committed, so it can't be copied over the v0.9 record.
    assert out.group(1).rsplit("/", 1)[1] == GHA_JSON.name
    upload = text[text.index("actions/upload-artifact"):]
    assert re.search(r"if:\s*always\(\)", upload)
    assert re.search(rf"path:\s*{re.escape(folder)}/?\s*$", upload, re.M)


def test_inputs_reach_the_shell_through_env_only():
    run_lines = [x for x in _lines() if "${{" in x]
    assert run_lines, "the workflow uses its inputs"
    assert all(re.match(r"^\s+[A-Z_]+:\s*\$\{\{ inputs\.\w+ \}\}\s*$", x) for x in run_lines)


def _pins() -> dict:
    return dict(re.findall(r'"([a-z-]+)==([0-9.]+)"', "\n".join(_lines())))


def test_pinned_versions_match_the_v09_timing():
    """The workflow installs the versions of the partial v0.9 run, so the
    two runs differ only in the machine."""
    pins = _pins()
    recorded = json.loads(TIMING_JSON.read_text(encoding="utf-8"))["machine"]["versions"]
    assert pins and set(pins) <= set(recorded)
    assert {k: recorded[k] for k in pins} == pins


def test_the_committed_github_run_used_the_pins_and_records_its_runner():
    if not GHA_JSON.exists():
        import pytest
        pytest.skip(f"{GHA_JSON.name} isn't committed yet (it comes from the timing run)")
    d = json.loads(GHA_JSON.read_text(encoding="utf-8"))
    m = d["machine"]
    assert {k: m["versions"][k] for k in _pins()} == _pins()
    gha = m.get("github_actions") or {}
    assert gha.get("run") and gha.get("commit") and gha.get("ref")
    assert m.get("avx2") is True and m.get("cpu")
    for f in d["fits"]:
        assert f.get("sampler_used") == f["sampler_requested"], f"fallback in {f['engine']}"
        assert not f.get("failed_runs")


def _script():
    spec = importlib.util.spec_from_file_location(
        "numpyro_timing_under_test", ROOT / "scripts" / "numpyro_timing.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_the_default_output_is_git_ignored_and_outside_data():
    """A run with no --out must never write over a committed timing."""
    import subprocess
    out = Path(_script().DEFAULT_OUT).resolve()
    assert ROOT.resolve() in out.parents
    assert (ROOT / "data").resolve() not in out.parents, "default output is under data/"
    rel = out.relative_to(ROOT.resolve()).as_posix()
    tracked = subprocess.run(["git", "ls-files", "--error-unmatch", rel], cwd=ROOT,
                             capture_output=True)
    assert tracked.returncode != 0, f"{rel} is a committed file"
    ignored = subprocess.run(["git", "check-ignore", "-q", rel], cwd=ROOT)
    assert ignored.returncode == 0, f"{rel} isn't git-ignored"


def test_the_runner_is_recorded_only_under_github_actions():
    s = _script()
    assert s.github_runner({}) is None
    assert s.github_runner({"GITHUB_ACTIONS": "false"}) is None
    env = {"GITHUB_ACTIONS": "true", "RUNNER_OS": "Linux", "RUNNER_ARCH": "X64",
           "ImageOS": "ubuntu24", "ImageVersion": "20261201.1",
           "GITHUB_WORKFLOW": "numpyro-timing", "GITHUB_SERVER_URL": "https://github.com",
           "GITHUB_REPOSITORY": "owner/repo", "GITHUB_RUN_ID": "42",
           "GITHUB_REF_NAME": "branch", "GITHUB_SHA": "abc123"}
    r = s.github_runner(env)
    assert r == {"runner_os": "Linux", "runner_arch": "X64", "image": "ubuntu24",
                 "image_version": "20261201.1", "workflow": "numpyro-timing",
                 "run": "https://github.com/owner/repo/actions/runs/42",
                 "ref": "branch", "commit": "abc123"}
    m = s.machine()
    assert "avx2" in m and ("github_actions" in m) == (s.github_runner() is not None)
