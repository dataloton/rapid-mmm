"""The Meridian fit workflow: started by hand only, read-only, Meridian
pinned at the committed fits' version, fails without AVX2, inputs reach the
shell through env only, and it uploads the export with the runner's CPU and
installed versions.

The workflow file is read as text (no YAML library in the dev extras)."""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = ROOT / ".github" / "workflows" / "meridian.yml"


def _lines() -> list[str]:
    return WORKFLOW.read_text(encoding="utf-8").replace("\r\n", "\n").split("\n")


def _text() -> str:
    return "\n".join(_lines())


def _top_level_block(key: str) -> list[str]:
    lines = _lines()
    start = [i for i, x in enumerate(lines) if re.match(rf"^['\"]?{key}['\"]?\s*:", x)]
    assert len(start) == 1, f"expected one top-level {key!r} in meridian.yml"
    block = []
    for x in lines[start[0] + 1:]:
        if x and not x.startswith((" ", "#")):
            break
        block.append(x)
    return block


def test_the_workflow_is_started_by_hand_only():
    first = next(x for x in _lines() if re.match(r"^['\"]?on['\"]?\s*:", x))
    assert first.split(":", 1)[1].strip() == "", "triggers must be listed as a block"
    triggers = {m.group(1) for x in _top_level_block("on")
                if (m := re.match(r"^  ([A-Za-z_]+)\s*:", x))}
    assert triggers == {"workflow_dispatch"}


def test_its_token_is_read_only():
    perms = [x.strip() for x in _top_level_block("permissions") if x.strip()]
    assert perms == ["contents: read"]


def test_inputs_reach_the_shell_through_env_only():
    """An input may appear in an env entry or an action's `with` (the
    artifact's name), never inside a run command."""
    lines = _lines()
    uses = [x for x in lines if "${{" in x]
    assert uses
    for x in uses:
        assert (re.match(r"^\s+[A-Z_]+:\s*\$\{\{ inputs\.\w+ \}\}\s*$", x)
                or re.match(r"^\s+name:\s*meridian-\$\{\{ inputs\.name \}\}\s*$", x)), x
    # and no run block mentions an input expression
    run_blocks = re.findall(r"run:\s*[|>]-?\n((?:\s{10,}[^\n]*\n)+)", _text() + "\n")
    run_lines = re.findall(r"run:\s*([^|>\n][^\n]*)", _text())
    assert all("${{" not in b for b in run_blocks + run_lines)


def test_meridian_is_pinned_at_the_committed_fits_version():
    pins = dict(re.findall(r'"([a-z-]+)(?:\[[a-z]+\])?==([0-9.]+)"', _text()))
    assert pins == {"google-meridian": "2.2.2"}
    for biz in ("business_c", "business_d"):
        env = json.loads((ROOT / "data" / biz / "meridian_runs.json").read_text(encoding="utf-8"))
        assert env["environment"]["meridian"] == pins["google-meridian"], biz
    info = json.loads((ROOT / "data" / "business_e" / "meridian_fit" / "model_info.json")
                      .read_text(encoding="utf-8"))
    assert info["engine"] == f"Google Meridian {pins['google-meridian']}"


def test_it_fails_without_avx2_before_fitting():
    text = _text()
    cpu = text.index("grep -qw avx2 /proc/cpuinfo")
    assert re.search(r'echo "AVX2: no"; exit 1', text[cpu:cpu + 200])
    assert cpu < text.index("rapid-mmm-fit")


def test_it_records_versions_checks_meridian_paths_then_fits_and_uploads_everything():
    text = _text()
    order = [text.index(s) for s in ("pip freeze", "-m meridian tests/test_meridian_plan.py",
                                     'rapid-mmm-fit --config "$CONFIG" --out "out/$NAME"',
                                     "actions/upload-artifact")]
    assert order == sorted(order)
    upload = text[text.index("actions/upload-artifact"):]
    assert re.search(r"if:\s*always\(\)", upload)
    assert re.search(r"path:\s*out/?\s*$", upload, re.M)
    # A piped step keeps the command's failure (pipefail), so tee can't hide it.
    for cmd in ("-m meridian tests/test_meridian_plan.py", "rapid-mmm-fit"):
        step = text[text.index(cmd):]
        nxt = re.search(r"\n      - ", step)          # the next step at the steps' indent
        step = step[:nxt.start()] if nxt else step
        assert "pipefail" in step, cmd


def test_the_fit_reads_the_configs_business_registry_not_one_beside_out():
    """Review blocker: with the export in out/, "experiments": "auto" found
    no registry and a calibrated config fitted uncalibrated. The Fit step
    names the config's business folder's registry before rapid-mmm-fit."""
    text = _text()
    fit = text[text.index("- name: Fit"):text.index("actions/upload-artifact")]
    rule = '"$(dirname "$(dirname "$CONFIG")")/experiments"'
    assert rule in fit and 'export MMM_EXPERIMENTS="$PWD/$reg"' in fit
    assert fit.index("export MMM_EXPERIMENTS") < fit.index("rapid-mmm-fit")
    # Second review: a config on "auto" with no such registry stops the run.
    stop = re.search(r'elif python -c .*"experiments", "auto"\) != "auto"\)\' "\$CONFIG"; then\n'
                     r'(?:[^\n]*\n)*?\s+exit 1\n', fit)
    assert stop and fit.index("elif python") < fit.index("rapid-mmm-fit")
    # The rule finds business E's registry from its calibrated config.
    cfg = Path("data/business_e/configs/meridian_calibrated.json")
    assert (ROOT / cfg.parent.parent / "experiments").is_dir()


def test_the_config_must_be_committed_and_the_name_plain():
    text = _text()
    assert 'git ls-files --error-unmatch -- "$CONFIG"' in text
    assert "^[A-Za-z0-9_-]+$" in text
