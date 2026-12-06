"""The scenario planner's JS (dashboard_assets/mmm.js) against results.py.

Python writes the models and budgets to a fixture, Node runs the same cases
through mmm.js, and every number must match to 1e-9 (relative).

Needs Node: found through the NODE environment variable, then PATH. Skipped
without it, unless REQUIRE_NODE=1 (set in CI), where it fails instead.
"""

import json
import os
import random
import shutil
import subprocess
from pathlib import Path

import pytest

from meridian_mcp.dashboard import scenario_inputs
from meridian_mcp.models import ModelSet
from meridian_mcp.results import interpolate, quantile

ROOT = Path(__file__).resolve().parents[1]
RUNNER = ROOT / "tests" / "js" / "run_scenarios.js"
REL = 1e-9


def find_node() -> str | None:
    node = os.environ.get("NODE") or shutil.which("node")
    if not node:
        default = Path("C:/Program Files/nodejs/node.exe")
        node = str(default) if default.exists() else None
    return node


@pytest.fixture(scope="module")
def node():
    found = find_node()
    if not found:
        if os.environ.get("REQUIRE_NODE") == "1":
            pytest.fail("REQUIRE_NODE=1 but Node was not found (set NODE or add node to PATH)")
        pytest.skip("Node not found; set NODE or add node to PATH")
    return found


def budgets(r, rng):
    cur = {n: c.spend for n, c in r.channels.items()}
    top = {n: c.max_curve_spend for n, c in r.channels.items()}
    names = sorted(cur)
    cases = [
        {},                                              # current spend
        {n: 0.0 for n in names},                         # everything off
        {names[0]: 0.0},                                 # one channel off (kills synergy)
        {n: top[n] * 1.5 for n in names},                # beyond every curve
        {n: cur[n] * 1.2 for n in names},
        {names[-1]: cur[names[-1]] * 0.5, names[0]: cur[names[0]] * 1.37},
    ]
    for _ in range(20):
        cases.append({n: rng.uniform(0, top[n] * 1.1) for n in names if rng.random() < 0.8})
    # Exactly on curve points, where bisect ties matter.
    some = r.channels[names[0]].response_curve
    cases += [{names[0]: some[i][0]} for i in range(len(some))]
    return cases


@pytest.fixture(scope="module")
def results(node, tmp_path_factory):
    ms = ModelSet.from_env({"MMM_DATA_DIR": str(ROOT / "data")})
    rng = random.Random(42)
    cases = [{"model": m, "budget": b} for m in ms.names for b in budgets(ms.get(m), rng)]
    c = ms.get("meridian").channels["tv"]
    interp = [{"points": [list(p) for p in c.response_curve], "spend": s}
              for s in [-1, 0, 1e-9, 1, 1234.5, c.spend, c.max_curve_spend, 1e9]
              + [p[0] for p in c.response_curve]]
    interp += [{"points": [], "spend": 10}, {"points": [[10, 5], [10, 7], [20, 9]], "spend": 10}]
    quant = [{"values": [rng.gauss(0, 1) for _ in range(n)], "q": q}
             for n in (1, 2, 7, 200) for q in (0, 0.05, 0.5, 0.95, 1)]
    fixture = {"models": {m: scenario_inputs(ms.get(m)) for m in ms.names},
               "cases": cases, "interpolate": interp, "quantile": quant}
    path = tmp_path_factory.mktemp("parity") / "fixture.json"
    path.write_text(json.dumps(fixture), encoding="utf-8")
    proc = subprocess.run([node, str(RUNNER), str(path)], capture_output=True, text=True,
                          timeout=120)
    assert proc.returncode == 0, proc.stderr
    return ms, fixture, json.loads(proc.stdout)


def close(a, b, where):
    if isinstance(a, float) or isinstance(b, float):
        assert b == pytest.approx(a, rel=REL, abs=1e-9), where
    else:
        assert a == b, where


def compare(py, js, where=""):
    """Every key the JS returns must match Python's value for it."""
    if isinstance(py, dict):
        for k, v in js.items():
            assert k in py, f"{where}.{k} not in Python output"
            compare(py[k], v, f"{where}.{k}")
    elif isinstance(py, list):
        assert len(py) == len(js), where
        for i, (a, b) in enumerate(zip(py, js)):
            compare(a, b, f"{where}[{i}]")
    else:
        close(py, js, where)


def test_scenarios_match_python(results):
    ms, fixture, out = results
    assert len(out["scenarios"]) == len(fixture["cases"]) > 50
    for case, js in zip(fixture["cases"], out["scenarios"]):
        py = ms.get(case["model"]).run_scenario(case["budget"])
        compare(py, js, f"{case['model']} {case['budget']}")
        # The planner shows these; make sure JS really returned them.
        for key in ("total_change", "total_change_ci", "probability_change_positive",
                    "scenario_roi", "total_scenario_spend", "channels"):
            assert key in js, key
        assert ("interactions" in js) == ("interactions" in py)
        assert [("warning" in r) for r in js["channels"]] == [
            ("warning" in r) for r in py["channels"]]


def test_interpolate_and_quantile_match_python(results):
    _, fixture, out = results
    for case, js in zip(fixture["interpolate"], out["interpolate"]):
        pts = tuple(tuple(p) for p in case["points"])
        close(interpolate(pts, case["spend"]), js, case)
    for case, js in zip(fixture["quantile"], out["quantile"]):
        close(quantile(case["values"], case["q"]), js, case["q"])
