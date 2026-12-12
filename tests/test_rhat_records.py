"""Scripts that read max_r_hat treat an absent one (R-hat undefined, as in a
one-chain fit) as a convergence failure, never as missing-and-ignored; and
records written before 2026-12-11, which always carry max_r_hat and none of
the new keys, still load with the status they had.

health_rules.rhat_status is the rule; scripts/hb_coverage.py (rhat_line)
and scripts/numpyro_timing.py (run_rhat_status) apply it."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from rapid_mmm.health_rules import rhat_check, rhat_status, rhat_text, sampler_checks

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import numpyro_timing as timing  # noqa: E402

UNDEFINED = {"max_r_hat": None, "r_hat_undefined": ["beta[0]"]}


def test_an_absent_or_undefined_rhat_is_a_failure():
    assert rhat_status({}) == "FAIL"
    assert rhat_status({"max_r_hat": None}) == "FAIL"
    assert rhat_status({"r_hat_undefined": ["beta[0]"], "max_r_hat": 1.001}) == "FAIL"
    assert rhat_status({"max_r_hat": 1.001, "r_hat_undefined": []}) == "PASS"
    assert rhat_status({"max_r_hat": 1.03}) == "REVIEW"


def test_coverage_summary_counts_an_undefined_rhat_as_failing():
    pytest.importorskip("numpy")             # hb_coverage imports the generator
    import hb_coverage
    rows = [{"max_r_hat": 1.004}, {"max_r_hat": 1.02}, {"max_r_hat": None, **UNDEFINED}]
    assert hb_coverage.rhat_line(rows) == (
        "max R-hat 1.020; datasets failing R-hat 1 (undefined counted as failing)")
    assert hb_coverage.rhat_line([UNDEFINED]) == (
        "no finite R-hat; datasets failing R-hat 1 (undefined counted as failing)")


def test_coverage_summary_of_rows_written_before_the_change_is_unchanged():
    pytest.importorskip("numpy")
    import hb_coverage
    old = [{"seed": 1, "max_r_hat": 1.004}, {"seed": 2, "max_r_hat": 1.07}]
    assert hb_coverage.rhat_line(old) == (
        "max R-hat 1.070; datasets failing R-hat 1 (undefined counted as failing)")


def test_timing_summary_fails_a_configuration_with_an_undefined_rhat():
    runs = [{"seconds": 10.0, "max_r_hat": 1.002}, {"seconds": 11.0, **UNDEFINED}]
    assert timing.run_rhat_status(runs) == "FAIL"
    assert timing.run_rhat_status([{"seconds": 10.0, "max_r_hat": 1.002}]) == "PASS"


def _committed_timing_runs():
    for name in ("numpyro_timing.json", "numpyro_timing_gha.json"):
        record = json.loads((ROOT / "data" / "business_c" / name).read_text(encoding="utf-8"))
        for row in record["fits"]:
            ok = [x for x in row.get("runs", []) if "seconds" in x]
            if ok:
                yield name, row, ok


def test_committed_timings_keep_their_rhat_reading():
    seen = 0
    for name, row, ok in _committed_timing_runs():
        assert "r_hat_undefined" not in json.dumps(row)     # written before the change
        expected = max((rhat_check(float(x["max_r_hat"]))["status"] for x in ok),
                       key={"PASS": 0, "REVIEW": 1, "FAIL": 2}.get)
        assert timing.run_rhat_status(ok) == expected, name
        seen += 1
    assert seen >= 4


def _committed_mcmc_health():
    files = subprocess.run(["git", "ls-files", "*model_info.json"], cwd=ROOT,
                           capture_output=True, text=True, check=True).stdout.split()
    for f in files:
        info = json.loads((ROOT / f).read_text(encoding="utf-8"))
        h = info.get("health") or {}
        if h.get("max_r_hat") is not None:
            yield f, h


def test_committed_exports_keep_their_rhat_checks():
    """No committed export carries the new keys, so its R-hat check is the
    threshold reading of its own max_r_hat, as before."""
    seen = 0
    for f, h in _committed_mcmc_health():
        assert "r_hat_undefined" not in h, f
        checks = {c["name"]: c["status"] for c in sampler_checks(h)}
        assert "Convergence (undefined R-hat)" not in checks, f
        assert checks["Convergence"] == rhat_check(float(h["max_r_hat"]))["status"], f
        assert rhat_status(h) == checks["Convergence"], f
        seen += 1
    assert seen >= 10


@pytest.mark.parametrize("rhat, text", [
    (1.0103014597842808, "1.0103"),   # business E's pymc_likelihood: REVIEW, never "1.010"
    (1.0100001, "1.0100001"), (1.01, "1.010"), (1.0099, "1.010"), (1.004, "1.004"),
    (1.0504, "1.0504"), (1.05, "1.050"), (1.015, "1.015"), (1.2, "1.200")])
def test_rhat_text_never_prints_a_threshold_it_is_above(rhat, text):
    assert rhat_text(rhat) == text


def test_every_committed_rhat_reads_on_the_side_of_its_status():
    """Printed R-hat and its status agree for every committed export: a
    REVIEW or FAIL value never prints as a threshold it passes."""
    from rapid_mmm.health_rules import RHAT_PASS, RHAT_REVIEW
    seen = 0
    for f, h in _committed_mcmc_health():
        r = float(h["max_r_hat"])
        shown = float(rhat_text(r))
        for t in (RHAT_PASS, RHAT_REVIEW):
            assert (r > t) == (shown > t), (f, r, rhat_text(r))
        assert rhat_text(r) in rhat_check(r)["message"], f
        seen += 1
    assert seen >= 10
