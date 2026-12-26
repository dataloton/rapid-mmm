"""Model health verdicts, calibration notes and the server's import hygiene."""

import json
import math
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from rapid_mmm.results import MMMResults

DATA_DIR = Path(__file__).resolve().parent.parent / "data" / "meridian_sample"


def _load_with(tmp_path, **info_updates) -> MMMResults:
    """The sample model, with model_info.json fields replaced."""
    for f in DATA_DIR.iterdir():
        shutil.copy(f, tmp_path / f.name)
    info = json.loads((tmp_path / "model_info.json").read_text(encoding="utf-8"))
    for key, value in info_updates.items():
        if value is None:
            info.pop(key, None)
        else:
            info[key] = value
    (tmp_path / "model_info.json").write_text(json.dumps(info), encoding="utf-8")
    return MMMResults.load(tmp_path)


def _health(status="PASS", rhat=1.01, test=None, checks=(), channel_warnings=None):
    fit = {"national": {"all": {"r_squared": 0.9, "mape": 0.05, "wmape": 0.05}}}
    if test:
        fit["national"]["test"] = test
    # v0.12: a complete sampled block (ESS, divergences and draws), or the
    # missing numbers would be "not assessed" and hold it at REVIEW.
    return {"status": status, "summary": "s", "health_score": 90.0,
            "max_r_hat": rhat, "max_r_hat_parameter": "beta_m", "fit": fit,
            "min_ess_bulk": 1000.0, "divergences": 0, "draws": 4000,
            "checks": list(checks), "channel_warnings": channel_warnings or {}}


# ------------------------------------------------------------------ verdicts

def test_healthy(tmp_path):
    h = _load_with(tmp_path, health=_health()).model_health()
    assert h["verdict"] == "Healthy"
    assert h["warnings"] == []


def test_review_check_means_caution(tmp_path):
    checks = [{"name": "High variance", "status": "REVIEW", "message": "wide", "channels": ["tv"]}]
    h = _load_with(tmp_path, health=_health(checks=checks)).model_health()
    assert h["verdict"] == "Usable with caution"
    assert any("High variance" in w for w in h["warnings"])


def test_failed_check_means_not_reliable(tmp_path):
    checks = [{"name": "Baseline", "status": "FAIL", "message": "negative", "channels": []}]
    h = _load_with(tmp_path, health=_health(status="FAIL", checks=checks)).model_health()
    assert h["verdict"] == "Not reliable"


def test_unconverged_chains(tmp_path):
    """The shared standard (health_rules): <= 1.01 pass, <= 1.05 review, above
    fail. Before 2026-12-08 the limits were Meridian's 1.2 and 10."""
    assert _load_with(tmp_path, health=_health(rhat=1.01)).model_health()["verdict"] \
        == "Healthy"
    assert _load_with(tmp_path, health=_health(rhat=1.03)).model_health()["verdict"] \
        == "Usable with caution"
    for rhat in (1.06, 1.5, 12.0):
        h = _load_with(tmp_path, health=_health(rhat=rhat)).model_health()
        assert h["verdict"] == "Not reliable", rhat
        assert "R-hat" in h["warnings"][0]
    # An engine's own PASS doesn't override the shared standard.
    h = _load_with(tmp_path, health=_health(rhat=1.09, checks=[
        {"name": "Convergence", "status": "PASS", "message": "fine"}])).model_health()
    assert h["verdict"] == "Not reliable"
    assert [c["status"] for c in h["checks"] if c["name"] == "Convergence"] == ["FAIL"]


@pytest.mark.parametrize("health, status", [
    ({"max_r_hat": 1.01}, "PASS"), ({"max_r_hat": 1.0101}, "REVIEW"),
    ({"max_r_hat": 1.05}, "REVIEW"), ({"max_r_hat": 1.0501}, "FAIL"),
    ({"divergences": 0, "draws": 2000}, "PASS"), ({"divergences": 1, "draws": 2000}, "REVIEW"),
    ({"divergences": 20, "draws": 2000}, "REVIEW"), ({"divergences": 21, "draws": 2000}, "FAIL"),
    ({"divergences": 46, "draws": 2000}, "FAIL"),           # hb on business C, 2.3%
    ({"min_ess_bulk": 400}, "PASS"), ({"min_ess_bulk": 399}, "REVIEW"),
    ({"min_ess_bulk": 100}, "REVIEW"), ({"min_ess_bulk": 99}, "FAIL"),
])
def test_shared_convergence_standard(health, status):
    from rapid_mmm.health_rules import sampler_checks

    # v0.12: the checks the block can't support come back "not assessed".
    checks = sampler_checks(health)
    (check,) = [c for c in checks if c.get("assessed", True)]
    assert check["status"] == status, check
    assert {c["status"] for c in checks if c is not check} <= {"REVIEW"}


def test_holdout_metrics(tmp_path):
    bad_mape = {"r_squared": 0.5, "mape": 0.35, "wmape": 0.3}
    h = _load_with(tmp_path, health=_health(test=bad_mape)).model_health()
    assert h["verdict"] == "Usable with caution"
    assert h["holdout"] is True
    worse_than_mean = {"r_squared": -0.4, "mape": 0.1, "wmape": 0.1}
    assert _load_with(tmp_path, health=_health(test=worse_than_mean)).model_health()[
        "verdict"] == "Not reliable"


def test_no_health_exported(tmp_path):
    r = _load_with(tmp_path, health=None)
    assert r.model_health()["verdict"] == "Unknown"
    assert "model_health" not in r.summary()


def test_channel_warnings_reach_channel_roi(tmp_path):
    r = _load_with(tmp_path, health=_health(
        channel_warnings={"tv": ["High variance: its ROI is very uncertain."]}))
    assert r.channel_roi("tv")["model_warnings"] == ["High variance: its ROI is very uncertain."]
    assert "model_warnings" not in r.channel_roi("search")


def test_sample_data_health(tmp_path):
    h = MMMResults.load(DATA_DIR).model_health()
    assert h["verdict"] in {"Healthy", "Usable with caution", "Not reliable"}
    assert h["holdout"] is True
    assert h["calibrated_channels"] == ["search"]


# --------------------------------------------------------------- calibration

def test_calibrated_channel(tmp_path):
    cal = {"channels": {"search": [{"experiment_roi": 3.3, "standard_error": 0.45,
                                    "start_date": "2026-03-02", "end_date": "2026-04-12",
                                    "total_spend": 40000, "kpi_type": "revenue"}]}}
    r = _load_with(tmp_path, calibration=cal)
    c = r.channel_roi("search")["calibration"]
    assert c["calibrated"] is True
    assert c["note"].startswith("Calibrated with experiment: lift test ROI 3.30 (SE 0.45)")
    assert r.channel_roi("tv")["calibration"]["calibrated"] is False
    assert r.summary()["calibrated_channels"] == ["search"]


def test_business_es_converted_meridian_fit_lists_tv_as_calibrated():
    """Reporting bug: Meridian's converted ROI prior left calibration.channels
    empty, so business E's calibrated fit said TV was "Not calibrated". The
    committed export stays as published; the reader takes the channel from
    calibration_experiments.converted."""
    root = Path(__file__).resolve().parent.parent / "data" / "business_e" / "meridian_calibrated"
    r = MMMResults.load(root)
    assert r.summary()["calibrated_channels"] == ["tv"]
    c = r.channel_roi("tv")["calibration"]
    assert c["calibrated"] is True
    # The prior's own quantiles, computed independently with scipy from the
    # committed record's mu and sigma (LogNormal(1.408723, 0.774004): 1.15,
    # 4.09, 14.61). The record's q05_q50_q95 holds the draws' (0.98, 4.79,
    # 9.21), which must not be shown as the prior's (review blocker).
    stats = pytest.importorskip("scipy.stats")
    info = json.loads((root / "model_info.json").read_text(encoding="utf-8"))
    prior = info["calibration_experiments"]["converted"][0]["prior"]
    want = stats.lognorm(s=prior["sigma"], scale=math.exp(prior["mu"])).ppf([0.05, 0.5, 0.95])
    assert c["experiments"][0]["converted_prior"]["q05_q50_q95"] == pytest.approx(want, rel=1e-6)
    assert list(want) == pytest.approx([1.15, 4.09, 14.61], abs=0.01)
    assert c["note"].startswith("Calibrated with experiment: experiment e-tv-go-dark-atlantic, "
                                "converted into an ROI prior with median 4.09 (90% 1.15 to 14.61)")
    assert "uncalibrated fit's own prediction" in c["note"]
    assert r.channel_roi("olv")["calibration"]["calibrated"] is False


def test_stamp_fills_an_empty_calibration_block_from_a_converted_prior(tmp_path):
    """New exports carry the channel in the file itself, not only through the reader."""
    from rapid_mmm.calibrate import stamp

    (tmp_path / "model_info.json").write_text(json.dumps(
        {"calibration": {"method": "Read from the model's calibrated ROI priors", "channels": {}}}),
        encoding="utf-8")
    rec = {"mode": "converted_roi_prior", "converted": [
        {"experiment": "x-go-dark", "revision": 1, "channel": "tv", "label": "sensitivity",
         "prior": {"distribution": "LogNormal", "mu": 1.0, "sigma": 0.5,
                   "q05_q50_q95": [1.2, 2.7, 6.1]}}]}
    stamp(tmp_path, rec)
    cal = json.loads((tmp_path / "model_info.json").read_text(encoding="utf-8"))["calibration"]
    z = 1.6448536269514722     # closed form, written here: exp(mu + k z sigma)
    tv = {"experiment": "x-go-dark", "revision": 1, "label": "sensitivity",
          "converted_prior": {"distribution": "LogNormal",          # exp(mu + k z sigma)
                              "q05_q50_q95": [round(math.exp(1.0 + k * z * 0.5), 6)
                                              for k in (-1, 0, 1)]}}
    assert cal["channels"] == {"tv": [tv]}
    # A block with the engine's own lift test for another channel keeps it,
    # and gains TV; the engine's own entry for a channel is never replaced.
    (tmp_path / "model_info.json").write_text(json.dumps(
        {"calibration": {"channels": {"search": [{"experiment_roi": 3.0}]}}}), encoding="utf-8")
    stamp(tmp_path, rec)
    cal = json.loads((tmp_path / "model_info.json").read_text(encoding="utf-8"))["calibration"]
    assert cal == {"channels": {"search": [{"experiment_roi": 3.0}], "tv": [tv]}}
    (tmp_path / "model_info.json").write_text(json.dumps(
        {"calibration": {"channels": {"tv": [{"experiment_roi": 3.0}]}}}), encoding="utf-8")
    stamp(tmp_path, rec)
    cal = json.loads((tmp_path / "model_info.json").read_text(encoding="utf-8"))["calibration"]
    assert cal == {"channels": {"tv": [{"experiment_roi": 3.0}]}}


def test_a_converted_truncated_normals_quantiles_match_scipy():
    """converted_channels computes a TruncatedNormal prior's quantiles from
    loc, scale, low and high; scipy's truncnorm is the reference."""
    stats = pytest.importorskip("scipy.stats")
    from rapid_mmm.calibrate import converted_channels

    p = {"distribution": "TruncatedNormal", "loc": 4.608555, "scale": 2.775584,
         "low": 0.0, "high": 115.631903,
         "q05_q50_q95": [0.98, 4.79, 9.21]}          # a stored field it must not echo
    got = converted_channels({"converted": [{"channel": "tv", "experiment": "x", "prior": p}]})
    want = stats.truncnorm((p["low"] - p["loc"]) / p["scale"], (p["high"] - p["loc"]) / p["scale"],
                           loc=p["loc"], scale=p["scale"]).ppf([0.05, 0.5, 0.95])
    assert got["tv"][0]["converted_prior"]["q05_q50_q95"] == pytest.approx(want, rel=1e-5)


def test_calibration_without_dates(tmp_path):
    cal = {"channels": {"tv": [{"experiment_roi": 1.1, "standard_error": 0.3}]}}
    note = _load_with(tmp_path, calibration=cal).channel_roi("tv")["calibration"]["note"]
    assert "lift test ROI 1.10 (SE 0.30)." in note


def test_no_calibration_block_means_no_field(tmp_path):
    r = _load_with(tmp_path, calibration=None)
    assert "calibration" not in r.channel_roi("search")
    assert "calibrated_channels" not in r.summary()


def test_calibration_unknown_channel_rejected(tmp_path):
    with pytest.raises(ValueError, match="radio"):
        _load_with(tmp_path, calibration={"channels": {"radio": [{"experiment_roi": 1}]}})


# ------------------------------------------------------------------- server

HEAVY = ("numpy", "pandas", "meridian", "tensorflow", "jax", "pymc", "pymc_marketing",
         "pytensor", "arviz", "rpy2", "nevergrad", "statsmodels", "scipy",
         "rapid_mmm.robyn_export", "rapid_mmm.arima_benchmark", "rapid_mmm.hb_export")


def test_server_imports_no_numpy_meridian_pymc_statsmodels_or_r():
    """The server loads every sample (Robyn's, the ARIMA benchmark and MTA
    included), compares them, cross-checks MTA and optimises with each
    objective without numpy, statsmodels, PyMC, Meridian or R."""
    import os
    from pathlib import Path
    code = ("import sys, rapid_mmm.server as s; s.get_models(); s.compare_models(); "
            "s.get_model_health(); s.get_mta_crosscheck(); "
            "s.optimize_budget(objective='p10', min_prob_gain=0.8, model='robyn'); "
            f"print([m for m in {HEAVY!r} if m in sys.modules])")
    # Sample A, with its benchmark and MTA (v0.12: no longer the default).
    env = {k: v for k, v in os.environ.items() if k != "MMM_MODELS"}
    env["MMM_DATA_DIR"] = str(Path(__file__).resolve().parents[1] / "data")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                         check=True, env=env).stdout.strip()
    assert out == "[]"
    # The default sample (business F: hb_fit and pymc_fit, no MTA) too.
    code = ("import sys, rapid_mmm.server as s; s.get_models(); s.list_models(); s.compare_models(); "
            "[s.get_model_health(model=m) for m in s.get_models().names]; "
            "s.optimize_budget(objective='p10', min_prob_gain=0.8, model='hb_fit'); "
            f"print([m for m in {HEAVY!r} if m in sys.modules])")
    env.pop("MMM_DATA_DIR")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                         check=True, env=env).stdout.strip()
    assert out == "[]"


def test_robyn_exporter_needs_no_numpy_or_r_to_import():
    code = ("import sys, rapid_mmm.robyn_export; "
            "print([m for m in ('numpy', 'pandas', 'rpy2', 'nevergrad') if m in sys.modules])")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                         check=True).stdout.strip()
    assert out == "[]"


def test_evidence_modules_import_without_numpy_or_statsmodels():
    code = ("import sys, rapid_mmm.arima_benchmark, rapid_mmm.mta, rapid_mmm.evidence; "
            "print([m for m in ('numpy', 'pandas', 'statsmodels', 'scipy') if m in sys.modules])")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                         check=True).stdout.strip()
    assert out == "[]"


def test_health_tool():
    from rapid_mmm import server

    assert server.get_model_health()["verdict"] in {
        "Healthy", "Usable with caution", "Not reliable"}


# ------------------------------------------------- real Meridian 2.2.2 output

def test_real_meridian_health_block(tmp_path):
    """A health block exported from a real (deliberately tiny) Meridian fit."""
    health = json.loads((Path(__file__).parent / "fixtures" / "meridian_2_2_2_health.json")
                        .read_text(encoding="utf-8"))
    h = _load_with(tmp_path, health=health).model_health()
    assert h["verdict"] == "Not reliable"
    assert h["holdout"] is True
    assert h["holdout_window"] == {"dates": [["2025-11-10", "2025-12-29"]]}
    w = h["warnings"]
    # Our short R-hat and holdout warnings replace Meridian's longer
    # Convergence and Goodness of fit messages instead of repeating them,
    # and Meridian failing Convergence makes the R-hat warning fatal.
    assert sum(x.startswith("Convergence:") for x in w) == 1
    assert not any(x.startswith("Goodness of fit:") for x in w)
    assert w[0].startswith("Convergence: Max R-hat is 2.840")   # shared standard: fail
    assert w[1].startswith("Holdout R² is -29.96")
    assert any(x.startswith("Holdout error is high: MAPE 30%") for x in w)
    assert any(x.startswith("Prior-posterior shift:") for x in w)
    assert any(x.startswith("Potential bias:") for x in w)
    # v0.12: this block (from before divergences and ESS were exported) has
    # neither number, so both checks are "not assessed".
    assert [x.split(":")[0] for x in w if "not assessed" in x] == ["Divergences not assessed",
                                                                  "Effective sample size not assessed"]
    assert len(w) == 7


def test_meridian_divergences_come_from_sample_stats():
    import numpy as np

    from rapid_mmm.meridian_export import divergence_count

    flags = np.zeros((4, 500), bool)
    flags[1, :12] = True
    assert divergence_count({"diverging": flags, "step_size": np.ones((4, 500))}) == {
        "divergences": 12, "draws": 2000, "divergence_field": "diverging"}
    assert divergence_count({"is_divergent": flags})["divergences"] == 12
    assert divergence_count({"step_size": np.ones((4, 500))}) is None
    assert divergence_count(None) is None
    # 12 of 2000 is 0.6%: a review under the shared rule.
    from rapid_mmm.health_rules import sampler_checks
    (chk,) = [c for c in sampler_checks({"divergences": 12, "draws": 2000}) if c.get("assessed", True)]
    assert chk["status"] == "REVIEW"



CSV_3_WEEKS = ("date,geo,tv_spend,revenue\n2026-01-05,a,100,1\n2026-01-12,a,0,1\n"
               "2026-01-19,a,120,1\n")


def test_meridian_reexport_from_a_saved_model_keeps_fit_only_fields(tmp_path, monkeypatch):
    """rapid-mmm-export --model model.binpb re-exports without refitting; the
    calibration record, registry stamp and fingerprint carry forward, and
    --config adds the training weeks' spend range."""
    from rapid_mmm import meridian_export as mx
    from rapid_mmm.export_common import data_fingerprint

    out = tmp_path / "meridian_before"
    out.mkdir()
    csv_path = tmp_path / "w.csv"
    csv_path.write_text(CSV_3_WEEKS, encoding="utf-8")
    fp = {**data_fingerprint(csv_path), "fitted_on": "the fit machine"}
    previous = {"model_name": "old", "data_fingerprint": fp,
                "calibration_experiments": [{"id": "c-tv-1", "revision": 1}],
                "calibration": {"channels": {"tv": {"roi": 1.3}}, "kind": "roi_prior"}}
    (out / "model_info.json").write_text(json.dumps(previous), encoding="utf-8")

    loaded = SimpleNamespace(input_data=SimpleNamespace(geo=SimpleNamespace(values=["a"])))

    def fake_export(mmm, args, calibration_tests=None):
        assert mmm is loaded and calibration_tests is None
        (out / "model_info.json").write_text(json.dumps(
            {"model_name": "new", "calibration": {"channels": {}},
             "health": {"divergences": 3, "draws": 2000}}), encoding="utf-8")

    monkeypatch.setattr(mx, "load_model", lambda p: loaded)
    monkeypatch.setattr(mx, "_export", fake_export)
    monkeypatch.setattr(mx, "record_run", lambda *a, **k: None)
    cfg = {"csv_path": str(csv_path), "coord_to_columns": {"time": "date", "geo": "geo"},
           "media_spend_to_channel": {"tv_spend": "tv"}}
    (tmp_path / "cfg.json").write_text(json.dumps(cfg), encoding="utf-8")
    mx.main_export(["--model", "model.binpb", "--out", str(out), "--config",
                    str(tmp_path / "cfg.json")])
    info = json.loads((out / "model_info.json").read_text(encoding="utf-8"))
    assert info["model_name"] == "new" and info["health"]["divergences"] == 3
    assert info["calibration_experiments"] == previous["calibration_experiments"]
    assert info["calibration"] == previous["calibration"]
    assert info["data_fingerprint"] == fp                          # the original is kept
    assert info["spend_range"]["tv"]["weeks_on"] == 2


def test_meridian_reexport_refuses_different_data(tmp_path, monkeypatch):
    from rapid_mmm import meridian_export as mx
    from rapid_mmm.export_common import data_fingerprint

    out = tmp_path / "e"
    out.mkdir()
    csv_path = tmp_path / "w.csv"
    csv_path.write_text("date,tv_spend\n2026-01-05,1\n", encoding="utf-8")
    fp = data_fingerprint(csv_path)
    (out / "model_info.json").write_text(json.dumps({"data_fingerprint": {**fp, "sha256": "x"}}),
                                         encoding="utf-8")
    called = []
    monkeypatch.setattr(mx, "load_model", lambda p: called.append(p))
    (tmp_path / "cfg.json").write_text(json.dumps({"csv_path": str(csv_path)}), encoding="utf-8")
    with pytest.raises(SystemExit, match="isn't the data"):
        mx.main_export(["--model", "m.binpb", "--out", str(out), "--config",
                        str(tmp_path / "cfg.json")])
    assert not called


# ------------------------------------------------- status on the shared standard

ROOT = Path(__file__).resolve().parent.parent
_ORDER = {"PASS": 0, "REVIEW": 1, "FAIL": 2}
FROZEN = ("data/business_c/",)   # not re-graded: business C's data is frozen


def _committed_exports():
    out = subprocess.run(["git", "ls-files", "data/*model_info.json"], cwd=ROOT,
                         capture_output=True, text=True).stdout.split()
    return [p for p in out if (ROOT / p).exists()]


def test_apply_standard_raises_a_lenient_engine_status():
    """Meridian's review said PASS at R-hat 1.057 (business E calibrated)."""
    from rapid_mmm.health_rules import STANDARD_NOTE, apply_standard

    h = {"status": "PASS", "max_r_hat": 1.057, "divergences": 0, "draws": 4000,
         "checks": [{"name": "Convergence", "status": "PASS", "message": "Meridian's"},
                    {"name": "Baseline", "status": "PASS"}]}
    out = apply_standard(h)
    assert out["status"] == "FAIL" and out["engine_status"] == "PASS"
    conv = next(c for c in out["checks"] if c["name"] == "Convergence")
    assert conv["status"] == "FAIL" and conv["engine_status"] == "PASS"
    # v0.12: the block has no bulk ESS, so that check is added as "not assessed".
    assert [c["name"] for c in out["checks"]] == ["Convergence", "Baseline", "Divergences",
                                                  "Effective sample size"]
    assert out["status_standard"] == STANDARD_NOTE
    assert "notes" not in out                                   # notes record failures only
    assert apply_standard(out) == out                          # idempotent
    assert h["status"] == "PASS"                                # input untouched
    # a stricter engine status stays; no sampler numbers: unchanged
    strict = {"status": "FAIL", "max_r_hat": 1.0, "checks": [{"name": "Goodness of fit", "status": "FAIL"}]}
    assert apply_standard(strict)["status"] == "FAIL" and "engine_status" not in apply_standard(strict)
    robyn = {"status": "REVIEW", "checks": [{"name": "Convergence", "status": "PASS"}]}
    assert apply_standard(robyn) is robyn


def test_a_raised_status_rewrites_the_summary():
    """R36: Meridian's own summary said 'Passed' under a FAIL status."""
    from rapid_mmm.health_rules import apply_standard

    own = "Passed: No major quality issues were identified."
    h = {"status": "PASS", "summary": own, "max_r_hat": 1.057, "divergences": 0, "draws": 4000}
    out = apply_standard(h)
    assert out["summary"].startswith("FAIL on the shared convergence standard (Max R-hat is 1.057")
    assert out["summary"].endswith("The engine's own summary: " + own)
    assert out["engine_summary"] == own
    assert apply_standard(out) == out                           # no nesting on a second pass
    assert apply_standard({**h, "max_r_hat": 1.0, "min_ess_bulk": 900})["summary"] == own   # not raised: untouched


def test_every_committed_raised_status_says_so_in_its_summary():
    """Each committed export whose status the standard raised says it in
    its summary (business C is frozen: it was never re-graded)."""
    found = 0
    for p in sorted((ROOT / "data").rglob("model_info.json")):
        h = json.loads(p.read_text(encoding="utf-8")).get("health") or {}
        if "business_c" in p.as_posix() or not h.get("engine_status"):
            continue
        found += 1
        assert h["summary"].startswith(f"{h['status']} on the shared convergence standard"), p
        assert h["engine_summary"] in h["summary"], p
    assert found == 5                    # business F's Meridian fit is the fifth (v0.12.2)


def test_meridian_exporter_status_follows_the_standard(monkeypatch):
    """extract_health with stand-in Meridian modules whose review says PASS
    while R-hat is 1.057: the exported status is FAIL."""
    import types

    import numpy as np

    from rapid_mmm import meridian_export as mx

    class Analyzer:
        def __init__(self, **kw):
            pass

        def predictive_accuracy(self, use_kpi):
            raise RuntimeError("not in this test")

        def get_rhat(self):
            return {"roi_m": np.array([1.002, 1.057])}

    status = types.SimpleNamespace(PASS="PASS")
    summary = types.SimpleNamespace(overall_status=types.SimpleNamespace(name="PASS"),
                                    summary_message="Passed", health_score=90, results=[])
    reviewer = types.SimpleNamespace(ModelReviewer=lambda **kw: types.SimpleNamespace(run=lambda: summary))
    mods = {"meridian": types.ModuleType("meridian"),
            "meridian.analysis": types.ModuleType("meridian.analysis"),
            "meridian.analysis.analyzer": types.SimpleNamespace(Analyzer=Analyzer),
            "meridian.analysis.review": types.ModuleType("meridian.analysis.review"),
            "meridian.analysis.review.reviewer": reviewer,
            "meridian.analysis.review.results": types.SimpleNamespace(Status=status)}
    mods["meridian.analysis"].analyzer = mods["meridian.analysis.analyzer"]
    mods["meridian.analysis"].review = mods["meridian.analysis.review"]
    mods["meridian.analysis.review"].reviewer = reviewer
    mods["meridian.analysis.review"].results = mods["meridian.analysis.review.results"]
    for k, v in mods.items():
        monkeypatch.setitem(sys.modules, k, v)
    monkeypatch.setattr(mx, "_engine", lambda: "Google Meridian (stand-in)")
    monkeypatch.setattr(mx, "holdout_window_from_model", lambda m: None)
    monkeypatch.setattr(mx, "masked_geo_weeks_from_model", lambda m: [])
    flags = np.zeros((4, 1000), bool)
    mmm = types.SimpleNamespace(input_data=types.SimpleNamespace(revenue_per_kpi=None),
                                model_context=None,
                                inference_data=types.SimpleNamespace(
                                    posterior=None, sample_stats={"diverging": flags}))
    h = mx.extract_health(mmm)
    assert h["max_r_hat"] == pytest.approx(1.057)
    assert h["status"] == "FAIL" and h["engine_status"] == "PASS"


@pytest.mark.parametrize("path", [p for p in _committed_exports() if not p.startswith(FROZEN)])
def test_every_committed_export_status_follows_the_standard(path):
    from rapid_mmm.health_rules import sampler_checks

    from rapid_mmm.health_rules import apply_standard

    h = json.loads((ROOT / path).read_text(encoding="utf-8")).get("health") or {}
    shared = sampler_checks(h)
    if not shared:
        pytest.skip("no sampler numbers (Robyn, ARIMA or MTA)")
    # The stored status against the numbers the file stores. The v0.12
    # "not assessed" rule (a number the file lacks) is applied on read, since
    # committed exports aren't rewritten: checked on the read path below.
    stored = [c["status"] for c in shared if c.get("assessed", True)]
    if stored:
        worst = max(stored, key=_ORDER.get)
        assert _ORDER[h["status"]] >= _ORDER[worst], (path, h["status"], worst)
    read = apply_standard(h)["status"]
    assert _ORDER[read] >= max(_ORDER[c["status"]] for c in shared), (path, read)


@pytest.mark.xfail(strict=True, reason="business C's data is frozen: its Meridian export says "
                   "PASS where the standard gives REVIEW; model_health applies the standard on load")
def test_business_c_meridian_status_follows_the_standard():
    test_every_committed_export_status_follows_the_standard("data/business_c/meridian_before/model_info.json")


def test_regrading_status_in_place_records_it(tmp_path):
    from rapid_mmm.export_common import STATUS_REGRADE_REASON, regrade_status

    d = tmp_path / "meridian_fit"
    shutil.copytree(ROOT / "data/business_e/meridian_fit", d)
    info = json.loads((d / "model_info.json").read_text(encoding="utf-8"))
    info["health"] = {k: v for k, v in info["health"].items()
                      if k not in ("regraded", "engine_status")}
    info["health"]["status"] = "PASS"
    (d / "model_info.json").write_text(json.dumps(info), encoding="utf-8")
    note = regrade_status(d, date="2026-12-10")
    assert note["original_status"] == "PASS" and note["new_status"] == "REVIEW"
    assert note["reason"] == STATUS_REGRADE_REASON and note["refit"] == "no refit"
    assert note["original_verdict"] == note["new_verdict"]      # model_health already applied it
    saved = json.loads((d / "model_info.json").read_text(encoding="utf-8"))["health"]
    assert saved["status"] == "REVIEW" and saved["regraded"][-1] == note
    assert regrade_status(d, date="2026-12-11") == {}            # once only


def test_an_undefined_rhat_fail_survives_beside_a_finite_max():
    """Some varying elements with an undefined R-hat and others finite: the
    FAIL must stay in the checks list, not be overwritten by the finite
    R-hat check of the same name (found in review, 2026-12-11)."""
    from rapid_mmm.health_rules import apply_standard, sampler_checks

    h = {"status": "PASS", "max_r_hat": 1.003, "max_r_hat_parameter": "beta",
         "r_hat_undefined": ["alpha[0]"], "divergences": 0, "draws": 2000}
    names = [c["name"] for c in sampler_checks(h)]
    assert len(names) == len(set(names))
    out = apply_standard(h)
    assert out["status"] == "FAIL"
    assert [c for c in out["checks"] if c["status"] == "FAIL"]


def _names_unique(checks) -> list[str]:
    names = [c.get("name") for c in checks]
    return sorted({n for n in names if names.count(n) > 1})


def test_check_names_are_unique_within_one_health_result():
    """Checks are matched and replaced by name (apply_standard, the loader's
    model_health, grading's per-check record), so two checks sharing a name
    in one health result would lose one of them."""
    from rapid_mmm.health_rules import apply_standard, fit_checks, sampler_checks

    every = {"max_r_hat": 1.02, "max_r_hat_parameter": "beta", "r_hat_undefined": ["a[0]"],
             "divergences": 3, "draws": 2000, "min_ess_bulk": 150.0, "min_ess_parameter": "b",
             "fit": {"national": {"test": {"r_squared": 0.5, "mape": 0.1}}}}
    assert _names_unique(sampler_checks(every)) == []
    assert _names_unique(fit_checks(every)) == []
    root = Path(__file__).resolve().parent.parent
    seen = 0
    for p in sorted(root.glob("data/**/model_info.json")):
        h = json.loads(p.read_text(encoding="utf-8")).get("health") or {}
        rel = p.relative_to(root).as_posix()
        assert _names_unique(h.get("checks") or []) == [], rel
        assert _names_unique(apply_standard(h).get("checks") or []) == [], rel
        assert _names_unique(apply_standard({**h, **every}).get("checks") or []) == [], rel
        seen += 1
    assert seen >= 20


# ---------- v0.12 sweep: a check that can't be done is "not assessed", never PASS

def test_a_sampler_number_the_export_lacks_is_not_assessed_and_holds_review():
    from rapid_mmm import health_rules as hr
    h = {"mcmc": True, "max_r_hat": 1.001, "divergences": 0, "draws": 4000}     # no bulk ESS
    checks = {c["name"]: c for c in hr.sampler_checks(h)}
    ess = checks["Effective sample size"]
    assert (ess["status"], ess["assessed"]) == ("REVIEW", False)
    assert "not assessed" in ess["message"]
    assert checks["Convergence"]["status"] == "PASS"
    assert hr.apply_standard({**h, "status": "PASS", "checks": []})["status"] == "REVIEW"
    # Nothing computed at all, on a block its exporter marks as MCMC.
    assert {c["name"]: c["status"] for c in hr.sampler_checks({"mcmc": True})} == {
        "Convergence": "REVIEW", "Divergences": "REVIEW", "Effective sample size": "REVIEW"}
    # Divergences without the number of draws can't be judged either.
    d = {c["name"]: c for c in hr.sampler_checks({"divergences": 0, "max_r_hat": 1.0, "min_ess_bulk": 900})}
    assert d["Divergences"]["assessed"] is False
    # A block that isn't sampled (Robyn, ARIMA) is judged by its own checks.
    assert hr.sampler_checks({"status": "REVIEW", "checks": []}) == []


def test_a_missing_engine_status_never_starts_as_pass():
    from rapid_mmm import health_rules as hr
    h = {"mcmc": True, "max_r_hat": 1.001, "divergences": 0, "draws": 4000, "min_ess_bulk": 900}
    out = hr.apply_standard(h)
    assert out["status"] == "REVIEW"
    review = [c for c in out["checks"] if c["name"] == hr.ENGINE_REVIEW]
    assert len(review) == 1 and review[0]["assessed"] is False
    assert hr.apply_standard(out) == out                       # idempotent
    assert hr.apply_standard({**h, "status": "PASS"})["status"] == "PASS"   # all checks done


def test_pymc_export_never_says_all_checks_passed_after_a_part_raised():
    """Every part of PyMC-Marketing's health raises (no posterior, no sample
    stats, no fit data): the block reads "not assessed", never PASS."""
    from types import SimpleNamespace

    from rapid_mmm import pymc_export as pe

    class NoIdata:
        attrs: dict = {}

        def __getitem__(self, key):
            raise KeyError(key)

    h = pe.extract_health(SimpleNamespace(dims=(), idata=NoIdata(), model=None), fit_seed=0)
    assert h["status"] != "PASS"
    assert h["summary"] != "All checks passed."
    checks = {c["name"]: c for c in h["checks"]}
    assert checks["Convergence"]["assessed"] is False and checks["Divergences"]["assessed"] is False
    assert any("R-hat unavailable" in n for n in h["notes"])


def _posterior(mixing: str, seed: int = 0):
    """A synthetic posterior, 4 chains x 1,000 draws: independent draws
    ("good") or a random walk per chain ("poor", bulk ESS in single digits)."""
    import numpy as np
    xr = pytest.importorskip("xarray")
    rng = np.random.default_rng(seed)
    x = rng.normal(size=(4, 1000, 3))
    if mixing == "poor":
        x = np.cumsum(x, axis=1)
    return xr.Dataset({"beta": (("chain", "draw", "channel"), x),
                       "sigma": (("chain", "draw"), np.abs(x[:, :, 0]) + 1.0)},
                      coords={"chain": range(4), "draw": range(1000), "channel": ["a", "b", "c"]})


@pytest.mark.parametrize("mixing, passes", [("good", True), ("poor", False)])
def test_pymc_export_computes_bulk_ess_so_a_well_mixed_fit_can_pass(mixing, passes):
    """v0.12: PyMC-Marketing's exporter computes bulk ESS (hb's rule) from
    the posterior it already has; before, the ESS check was never run."""
    pytest.importorskip("arviz")
    import numpy as np
    from types import SimpleNamespace

    from rapid_mmm import pymc_export as pe
    post = _posterior(mixing)
    xr = pytest.importorskip("xarray")
    stats = xr.Dataset({"diverging": (("chain", "draw"), np.zeros((4, 1000), bool))})

    class Group:
        def __init__(self, ds):
            self.ds = ds

        def to_dataset(self):
            return self.ds

    class Idata:
        attrs: dict = {}

        def __getitem__(self, key):
            return {"posterior": Group(post), "sample_stats": Group(stats)}[key]

    mmm = SimpleNamespace(dims=(), idata=Idata(),
                          model=SimpleNamespace(free_RVs=[SimpleNamespace(name="beta"),
                                                          SimpleNamespace(name="sigma")]))
    h = pe.extract_health(mmm, fit_seed=0)
    ess = next(c for c in h["checks"] if c["name"] == "Effective sample size")
    assert h["min_ess_bulk"] is not None and ess.get("assessed", True)
    assert (ess["status"] == "PASS") is passes, (h["min_ess_bulk"], ess)
    conv = next(c for c in h["checks"] if c["name"] == "Convergence")
    assert (conv["status"] == "PASS") is passes


@pytest.mark.parametrize("mixing, passes", [("good", True), ("poor", False)])
def test_meridian_posterior_gives_ess_and_rhat_when_get_rhat_gave_none(mixing, passes):
    """Meridian's exporter calls this on mmm.inference_data.posterior."""
    pytest.importorskip("arviz")
    from rapid_mmm import health_rules as hr
    nums = hr.posterior_sampler_numbers(_posterior(mixing), need_rhat=True)
    assert {"max_r_hat", "min_ess_bulk"} <= set(nums)
    assert (hr.ess_check(nums["min_ess_bulk"])["status"] == "PASS") is passes
    assert (hr.rhat_check(nums["max_r_hat"])["status"] == "PASS") is passes
    assert "max_r_hat" not in hr.posterior_sampler_numbers(_posterior(mixing), need_rhat=False)


def test_unknown_health_is_not_healthy_in_grading(tmp_path):
    from rapid_mmm import grades, grading
    r = _load_with(tmp_path, health=None)
    raw = grading.raw_health(r)
    assert raw["unknown"] is True
    g = grades.grade_channel({"convergence": "A", "identifiability": "A", "agreement": "A",
                              "experiment": "A", "kb": "A"}, health_unknown=True)
    assert g["roi_grade"] == "D" and grades.HEALTH_UNKNOWN in g["set_by"]
    assert grades.client_words(grades.HEALTH_UNKNOWN)
    assert grades.client_words("agreement not assessed: " + grades.HEALTH_UNKNOWN) != \
        grades.client_words("agreement not assessed: a derived file")


def test_a_health_block_with_nothing_to_judge_is_unknown(tmp_path):
    r = _load_with(tmp_path, health={"source": "x", "notes": ["everything failed"]})
    assert r.model_health()["verdict"] == "Unknown"
