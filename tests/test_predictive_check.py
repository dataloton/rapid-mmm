"""The posterior predictive check on the holdout (v0.12, approved rule of
2026-12-10, phase3_evidence.md).

grading.py said no export carried a holdout predictive interval, so the
check was never assessed and capped every channel at C. The hb,
PyMC-Marketing and Meridian exporters now write each held-out week's 90%
posterior predictive interval (``lower_90``, ``upper_90``) beside the point
prediction, and grading reads it: k of n weeks covered
(grades.coverage_check) and holdout WMAPE against in-sample
(grades.wmape_check), from the export itself or from its backtest sibling.
"""

from __future__ import annotations

import csv
import json
import shutil
import types
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")

from rapid_mmm import export_common, grading  # noqa: E402
from rapid_mmm.errors import UserValueError  # noqa: E402
from rapid_mmm.results import MMMResults  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
E = ROOT / "data" / "business_e"
Z90 = 1.6448536269514722
WINDOW = {"dates": [["2026-01-05", "2026-03-30"]]}
DATES = [f"2026-{m:02d}-{d:02d}" for m, d in
         [(1, 5), (1, 12), (1, 19), (1, 26), (2, 2), (2, 9), (2, 16), (2, 23),
          (3, 2), (3, 9), (3, 16), (3, 23), (3, 30)]]


# --- The exporters' shared piece -----------------------------------------

def test_holdout_rows_carry_the_interval_and_the_export_round_trips(tmp_path):
    sims = np.random.default_rng(0).normal(100.0, 10.0, size=(4000, 3))
    lo, hi = export_common.predictive_band(sims)
    assert lo == pytest.approx([100 - Z90 * 10] * 3, abs=1.0)
    assert hi == pytest.approx([100 + Z90 * 10] * 3, abs=1.0)
    rows = export_common.holdout_rows(["2025-12-29", *DATES[:2]], [1, 2, 3], [4, 5, 6], WINDOW, lo, hi)
    assert [r["date"] for r in rows] == DATES[:2]
    assert rows[0]["lower_90"] == lo[1] and rows[1]["upper_90"] == hi[2]
    # Without an interval the rows are as before.
    assert export_common.holdout_rows(DATES[:1], [1], [2], WINDOW) == [
        {"date": DATES[0], "actual": 1.0, "predicted": 2.0}]
    src = ROOT / "data" / "pymc_sample"
    out = tmp_path / "export"
    shutil.copytree(src, out)
    (out / "holdout_predictions.csv").unlink()
    r = MMMResults.load(src)
    export = {"model_info": json.loads((src / "model_info.json").read_text(encoding="utf-8")),
              "channel_summary": [dict(x) for x in csv.DictReader((src / "channel_summary.csv").open())],
              "response_curves": [dict(x) for x in csv.DictReader((src / "response_curves.csv").open())],
              "holdout_predictions": rows}
    export_common.write_export(export, out)
    header = (out / "holdout_predictions.csv").read_text(encoding="utf-8").splitlines()[0]
    assert header == "date,actual,predicted,lower_90,upper_90"
    back = MMMResults.load(out).holdout_predictions
    assert back[1]["upper_90"] == pytest.approx(hi[2]) and len(r.holdout_predictions) > 0


# --- Each engine's interval is predictive: it carries the model's noise --

def test_hb_band_adds_each_geos_noise_on_its_own_scale(monkeypatch):
    from rapid_mmm import hb_export

    G, T = 2, 13
    mu = np.array([[100.0] * T, [300.0] * T])
    monkeypatch.setattr(hb_export, "_predict", lambda np_, data, p: mu)
    data = {"ymean": np.array([10.0, 40.0]), "dates": DATES}
    n = 4000
    post = {"sigma": np.tile([0.5, 0.25], (n, 1))}        # sd 5 and 10 in revenue
    lo, hi = hb_export.holdout_band(np, data, post, np.arange(n), seed=3)
    half = Z90 * np.sqrt(5.0 ** 2 + 10.0 ** 2)
    assert lo == pytest.approx([400 - half] * T, rel=0.01)
    assert hi == pytest.approx([400 + half] * T, rel=0.01)
    assert hb_export.holdout_band(np, data, post, np.arange(n), seed=3) == (lo, hi)   # seeded


def test_pymc_band_sums_the_geos_within_each_draw():
    xr = pytest.importorskip("xarray")
    from rapid_mmm import pymc_export

    rng = np.random.default_rng(1)
    raw = rng.normal(50.0, 5.0, size=(2, 500, 4, 3))       # chain, draw, date, geo
    draws = xr.DataArray(raw, dims=("chain", "draw", "date", "geo"))
    lo, hi = pymc_export.national_band(draws, ["geo"])
    nat = raw.sum(axis=3).reshape(-1, 4)
    assert lo == pytest.approx(list(np.quantile(nat, 0.05, axis=0)))
    assert hi == pytest.approx(list(np.quantile(nat, 0.95, axis=0)))
    # Three geos' independent noise: the band is about 2 · 1.645 · 5 · √3 wide.
    assert [h - x for x, h in zip(lo, hi)] == pytest.approx([2 * Z90 * 5.0 * 3 ** 0.5] * 4, rel=0.1)


@pytest.mark.parametrize("per_geo", [False, True])
def test_meridian_draws_scale_sigma_back_to_the_outcome(per_geo):
    from rapid_mmm import meridian_export as mx

    C, D, G, T = 2, 2000, 3, 4
    expected = np.full((C, D, G, T), 10.0)
    sig = np.array([0.1, 0.2, 0.3]) if per_geo else np.array([0.2] * 3)
    sigma = np.broadcast_to(sig, (C, D, G)) if per_geo else np.full((C, D), 0.2)
    pop, stdev, rpk = np.array([100.0, 200.0, 50.0]), 0.5, np.full((G, T), 2.0)
    sims = mx.predictive_draws(expected, sigma, stdev, pop, rpk, np.random.default_rng(0))
    assert sims.shape == (C * D, T)
    sd = np.sqrt(((sig * stdev * pop * 2.0) ** 2).sum())
    assert sims.mean(axis=0) == pytest.approx([30.0] * T, abs=0.05 * sd)
    assert sims.std(axis=0) == pytest.approx([sd] * T, rel=0.05)


# --- Grading reads it -----------------------------------------------------

def export_with_holdout(tmp_path: Path, actual, lower, upper, *, predicted=None, train_wmape=0.05,
                        leak=None, src: Path = E / "hb_fit", name="backtest") -> Path:
    """A copy of an export with a 13-week holdout written into it."""
    out = tmp_path / name
    shutil.copytree(src, out)
    info = json.loads((out / "model_info.json").read_text(encoding="utf-8"))
    h = info["health"]
    h["holdout_window"] = WINDOW
    pred = predicted or [(lo + hi) / 2 for lo, hi in zip(lower, upper)]
    test = export_common.fit_stats(actual, pred)
    h["fit"] = {"national": {"train": {"r_squared": 0.9, "mape": train_wmape, "wmape": train_wmape},
                             "test": test}}
    if leak:
        h["holdout_leak"] = leak
    (out / "model_info.json").write_text(json.dumps(info), encoding="utf-8")
    lines = ["date,actual,predicted" + (",lower_90,upper_90" if lower[0] is not None else "")]
    for d, a, p, lo, hi in zip(DATES, actual, pred, lower, upper):
        lines.append(f"{d},{a},{p}" + (f",{lo},{hi}" if lo is not None else ""))
    (out / "holdout_predictions.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out


def check(path):
    return grading.predictive_check(MMMResults.load(path))


def test_a_calibrated_interval_passes(tmp_path):
    act = [100.0] * 13
    p = export_with_holdout(tmp_path, act, [95.0] * 13, [106.0] * 13)
    c = check(p)
    assert c["level"] == "pass", c
    assert c["coverage"]["weeks"] == 13 and c["coverage"]["covered"] == 13


def test_too_few_weeks_covered_fails(tmp_path):
    act = [100.0] * 13
    lo = [95.0] * 8 + [101.0] * 5           # 8 of 13 covered: P(X <= 8) = 0.006; 9 would pass (0.034)
    c = check(export_with_holdout(tmp_path, act, lo, [106.0] * 13, predicted=[100.5] * 13))
    assert c["level"] == "fail" and c["coverage"]["status"] == "fail", c


def test_holdout_wmape_above_one_and_a_half_times_in_sample_fails(tmp_path):
    act = [100.0] * 13
    c = check(export_with_holdout(tmp_path, act, [80.0] * 13, [130.0] * 13, predicted=[110.0] * 13,
                                  train_wmape=0.05))
    assert c["coverage"]["status"] == "pass" and c["wmape"]["status"] == "fail" and c["level"] == "fail", c


def test_a_short_holdout_or_no_interval_is_not_assessed(tmp_path):
    act = [100.0] * 13
    none = check(export_with_holdout(tmp_path, act, [None] * 13, [None] * 13, predicted=[100.0] * 13))
    assert none["level"] is None and none["reason"] == f"not assessed: {grading.NO_INTERVAL}"
    nan = check(export_with_holdout(tmp_path, act, [95.0] * 12 + [float("nan")], [106.0] * 13,
                                    predicted=[100.0] * 13, name="nan"))
    assert nan["level"] is None and nan["reason"] == f"not assessed: {grading.NO_INTERVAL}", nan
    with pytest.raises(Exception, match="interval has 2 weeks for 3 dates"):
        export_common.holdout_rows(DATES[:3], [1, 2, 3], [1, 2, 3], WINDOW, [0, 0], [9, 9])
    assert check(E / "hb_fit")["reason"] == f"not assessed: {grading.NO_HOLDOUT}"


def test_a_labelled_holdout_is_assessed_with_its_label(tmp_path):
    c = check(export_with_holdout(tmp_path, [100.0] * 13, [95.0] * 13, [106.0] * 13,
                                  leak="the KPI scaling includes the held-out weeks"))
    assert c["level"] == "pass" and "labelled holdout: the KPI scaling" in c["reason"]
    assert "Not a clean holdout" not in c["reason"]          # added only to the train-only sentence


def test_a_train_only_fit_is_graded_as_not_a_clean_holdout(tmp_path):
    """The train-only sentence reads as good news on its own, so grading puts
    the verdict before it, as compare_models does."""
    from rapid_mmm import meridian_export as mx

    p = export_with_holdout(tmp_path, [100.0] * 13, [95.0] * 13, [106.0] * 13, leak=mx.TRAIN_ONLY_HOLDOUT)
    info = json.loads((p / "model_info.json").read_text(encoding="utf-8"))
    info["health"]["kpi_scaling_train_only"] = True
    (p / "model_info.json").write_text(json.dumps(info), encoding="utf-8")
    c = check(p)
    says = ("Not a clean holdout. Train-only KPI scaling applied: no held-out revenue in the KPI scaling. "
            "Meridian's total-KPI prior inputs still use every week.")
    assert c["level"] == "pass" and c["reason"].endswith(f"(labelled holdout: {says})"), c["reason"]
    assert c["labelled"] == says


def test_a_backtest_must_be_a_refit_of_the_graded_export(tmp_path):
    other = export_with_holdout(tmp_path, [100.0] * 13, [95.0] * 13, [106.0] * 13, src=E / "pymc_likelihood")
    with pytest.raises(UserValueError):
        grading.backtest_of(E / "hb_fit", other)


def e_models(backtest: Path) -> dict:
    man = json.loads((E / "grading.json").read_text(encoding="utf-8"))
    models = {m: {"export": E / s["export"], "config": E / s["config"],
                  **({"uncalibrated": E / man["models"][s["uncalibrated"]]["export"]}
                     if s.get("uncalibrated") else {})} for m, s in man["models"].items()}
    models["hb_fit"]["backtest"] = backtest
    return models


def test_a_failed_check_caps_every_channel_through_grading(tmp_path, monkeypatch):
    monkeypatch.delenv("MMM_EXPERIMENTS", raising=False)
    bt = export_with_holdout(tmp_path, [100.0] * 13, [95.0] * 8 + [101.0] * 5, [106.0] * 13,
                             predicted=[100.5] * 13)
    g = grading.grade_dataset(E / "diagnosis" / "config.json", e_models(bt))
    hb = g["models"]["hb_fit"]
    assert hb["predictive_check"]["level"] == "fail"
    for ch, row in hb["channels"].items():
        assert "the predictive check failed" in row["set_by"] + row["also_limited_by"], (ch, row)
        assert row["roi_grade"] in ("C", "D"), (ch, row["roi_grade"])


def test_grading_reads_the_backtest_and_lifts_its_cap(tmp_path, monkeypatch):
    monkeypatch.delenv("MMM_EXPERIMENTS", raising=False)
    bt = export_with_holdout(tmp_path, [100.0] * 13, [95.0] * 13, [106.0] * 13)
    g = grading.grade_dataset(E / "diagnosis" / "config.json", e_models(bt))
    hb = g["models"]["hb_fit"]
    assert hb["predictive_check"]["level"] == "pass", hb["predictive_check"]
    assert "hb_fit" not in g["not_assessed"]["predictive_check"]
    for ch, row in hb["channels"].items():
        reasons = row["set_by"] + row["also_limited_by"]
        assert not any(r.startswith("predictive check not assessed") for r in reasons), (ch, reasons)
    other = g["models"]["pymc_likelihood"]["channels"]
    assert all(any(r.startswith("predictive check not assessed") for r in row["set_by"] + row["also_limited_by"])
               for row in other.values())
