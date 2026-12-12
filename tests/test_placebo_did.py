"""The placebo readout for one treated geo (rapid_mmm.placebo_did, v0.11)."""

import csv
import datetime
import math
import random

import pytest

from rapid_mmm import analysis, placebo_did

GEOS = ["g1", "g2", "g3", "g4"]
LEVEL = {"g1": 1000.0, "g2": 1500.0, "g3": 800.0, "g4": 1200.0}
WEEKS = 80
TEST_START, TEST_WEEKS = 70, 8
DATES = [(datetime.date(2024, 1, 1) + datetime.timedelta(weeks=t)).isoformat()
         for t in range(WEEKS)]


def _panel(tmp_path, lift_pct=0.0, seed=1, name="weekly.csv"):
    """Four geos sharing a season, each with 2% weekly noise; ``lift_pct``
    added to g1 over the test's weeks. Returns the CSV path and the true
    total lift."""
    rng = random.Random(seed)
    true = 0.0
    path = tmp_path / name
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["date", "geo", "revenue"])
        for t, d in enumerate(DATES):
            season = 1 + 0.15 * math.sin(2 * math.pi * t / 52)
            for g in GEOS:
                base = LEVEL[g] * season * (1 + rng.gauss(0, 0.02))
                if g == "g1" and TEST_START <= t < TEST_START + TEST_WEEKS:
                    true += base * lift_pct
                    base *= 1 + lift_pct
                w.writerow([d, g, f"{base:.4f}"])
    return path, true


def _spec(path, exclude=()):
    return {"csv": str(path), "date_column": "date", "geo_column": "geo",
            "outcome_column": "revenue", "start_date": DATES[TEST_START],
            "end_date": DATES[TEST_START + TEST_WEEKS - 1], "pre_weeks": 26, "ci_level": 0.9,
            "seed": 0, "groups": {"treatment": ["g1"], "control": ["g2", "g3", "g4"]},
            "exclude_dates": [list(w) for w in exclude]}


def test_the_interval_covers_an_injected_lift(tmp_path):
    path, true = _panel(tmp_path, lift_pct=0.08)
    out = placebo_did.analyse(_spec(path))
    lo, hi = out["ci"]
    assert lo <= true <= hi, (true, out["ci"])
    assert lo > 0, "an 8% lift against 2% noise should exclude zero"
    assert out["method"] == "placebo_did" and out["weeks"] == TEST_WEEKS


def test_with_no_lift_the_interval_covers_zero(tmp_path):
    path, _ = _panel(tmp_path, lift_pct=0.0)
    out = placebo_did.analyse(_spec(path))
    lo, hi = out["ci"]
    assert lo < 0 < hi, out["ci"]
    assert out["p_value"] > 0.1


def test_the_estimate_is_the_difference_in_differences_of_relative_changes(tmp_path):
    path, _ = _panel(tmp_path, lift_pct=0.05)
    dates, y = placebo_did.load(_spec(path))

    def chg(g):
        pre = y[g][TEST_START - 26:TEST_START]
        return sum(y[g][TEST_START:TEST_START + TEST_WEEKS]) / TEST_WEEKS / (sum(pre) / 26) - 1
    rel = chg("g1") - (chg("g2") + chg("g3") + chg("g4")) / 3
    out = placebo_did.analyse(_spec(path))
    assert out["relative"] == pytest.approx(rel, rel=1e-12)
    scale = sum(y["g1"][TEST_START - 26:TEST_START]) / 26 * TEST_WEEKS
    assert out["estimate"] == pytest.approx(rel * scale, rel=1e-12)


def test_the_treated_geo_is_never_its_own_control(tmp_path):
    path, _ = _panel(tmp_path)
    _, y = placebo_did.load(_spec(path))
    found = placebo_did.placebos(y, "g1", ["g2", "g3", "g4"], TEST_START, TEST_WEEKS, 26)
    # In the test's weeks (space) the treated geo is treated, so it is no
    # untreated geo's control; in past windows it may be.
    assert [p["geo"] for p in found["space"]] == ["g2", "g3", "g4"]
    assert all(p["start"] == TEST_START for p in found["space"])
    assert {p["geo"] for p in found["time"]} == {"g1"}
    assert len(found["space_time"]) == 3 * len(found["time"])


def test_past_windows_avoid_other_tests_weeks(tmp_path):
    path, _ = _panel(tmp_path)
    other = (DATES[40], DATES[49])            # another test's weeks, in any geo
    out = placebo_did.analyse(_spec(path, exclude=[other]))
    _, y = placebo_did.load(_spec(path))
    found = placebo_did.placebos(y, "g1", ["g2", "g3", "g4"], TEST_START, TEST_WEEKS, 26,
                                 exclude=range(40, 50))
    starts = {p["start"] for p in found["time"]}
    assert starts and not any(s <= 49 and s + TEST_WEEKS - 1 >= 40 for s in starts)
    assert out["placebos"]["time"] == len(found["time"])
    full = placebo_did.placebos(y, "g1", ["g2", "g3", "g4"], TEST_START, TEST_WEEKS, 26)
    assert len(full["time"]) > len(found["time"])


def test_placebo_counts_and_the_false_positive_check_are_reported(tmp_path):
    path, _ = _panel(tmp_path)
    out = placebo_did.analyse(_spec(path))
    c = out["placebos"]
    assert c["space"] == 3 and c["space_time"] == 3 * c["time"]
    assert c["total"] == c["space"] + c["time"] + c["space_time"]
    assert c["effective"] == 3 + c["separate_windows"] * 4
    fp = out["false_positive_check"]
    assert fp["held_out"] == c["total"]
    assert fp["allowed"] == placebo_did.binomial_allowance(c["total"])
    assert fp["passes"] == (fp["excluded_zero"] <= fp["allowed"])


def test_the_binomial_allowance():
    # P(Binomial(20, 0.1) > 4) = 0.0432 > 2.5%; P(> 5) = 0.0113.
    assert placebo_did.binomial_allowance(20) == 5
    assert placebo_did.binomial_allowance(0) == 0


def test_it_refuses_tests_it_cant_read(tmp_path):
    path, _ = _panel(tmp_path)
    spec = _spec(path)
    spec["groups"] = {"treatment": ["g1", "g2"], "control": ["g3", "g4"]}
    with pytest.raises(ValueError, match="exactly one treated geo"):
        placebo_did.analyse(spec)
    spec["groups"] = {"treatment": ["g1"], "control": ["g2"]}
    with pytest.raises(ValueError, match="at least two untreated geos"):
        placebo_did.analyse(spec)


def test_business_es_committed_readouts_match_the_code():
    """data/business_e/placebo_readouts.json (scripts/business_e_placebo_readouts.py):
    the TV go-dark's placebo readout recomputed (CausalPy isn't rerun), and
    the summary counts read from the rows."""
    import json
    from pathlib import Path

    import importlib.util
    root = Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location(
        "e_placebo", root / "scripts" / "business_e_placebo_readouts.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    saved = json.loads((mod.DATA / "placebo_readouts.json").read_text(encoding="utf-8"))
    from rapid_mmm import registry
    recs = registry.load_all(mod.DATA / "experiments")
    rec = next(r for r in recs if r["id"] == "e-tv-go-dark-atlantic")
    row = next(r for r in saved["tests"] if r["id"] == rec["id"])
    res = analysis.analyze(mod.GEO_SPEC, mod.DATA, rec, rec["start_date"], mod.measured_end(rec),
                           methods=["pyfixest"], seed=mod.SEED,
                           exclude_dates=analysis.other_tests_weeks(recs, rec["id"]))
    now, then = res["methods"]["placebo_did"], row["methods"]["placebo_did"]
    assert now["estimate"] == pytest.approx(then["estimate"], rel=1e-9)
    assert now["ci"] == pytest.approx(then["ci"], rel=1e-9)
    assert now["placebos"] == then["placebos"]
    assert now["false_positive_check"]["excluded_zero"] == then["false_positive_check"]["excluded_zero"]
    for m in ("placebo_did", "causalpy"):
        cov = [r["methods"][m]["covers_true_lift"] for r in saved["tests"]
               if r.get("truth") and m in r["methods"]]
        assert saved["coverage"][m] == {"covered": sum(cov), "of": len(cov)}
    assert saved["false_positive_check"]["pass"] == sum(
        r["methods"]["placebo_did"]["false_positive_check"]["passes"] for r in saved["tests"])


def test_on_business_e_the_wider_interval_is_also_the_larger_se():
    """differ_in_certainty registers the method with the larger se (it was
    the wider interval's at first). The two rankings could differ when an
    interval isn't about 3.29 se wide (placebo quantiles, posterior
    quantiles); on business E's committed readouts they agree for every
    test, so the clarification leaves E's choice unchanged."""
    import json
    from pathlib import Path
    path = Path(__file__).resolve().parents[1] / "data" / "business_e" / "placebo_readouts.json"
    for row in json.loads(path.read_text(encoding="utf-8"))["tests"]:
        m = row["methods"]
        by_width = max(m, key=lambda k: m[k]["ci"][1] - m[k]["ci"][0])
        by_se = max(m, key=lambda k: m[k]["se"])
        assert by_width == by_se, row["id"]


def test_analyze_reads_a_one_geo_test_with_the_real_placebo_readout(tmp_path, monkeypatch):
    """Through analysis.analyze, without faking placebo_did: CausalPy is
    faked (it needs its own environment)."""
    path, true = _panel(tmp_path, lift_pct=0.08)
    real = analysis.run_method

    def only_causalpy_faked(method, spec, env=None):
        if method == "causalpy":
            return {"method": "causalpy", "estimate": true, "se": true / 4,
                    "ci": [true * 0.5, true * 1.5], "ci_level": 0.9, "weeks": TEST_WEEKS,
                    "measures": "lift"}
        return real(method, spec, env)
    monkeypatch.setattr(analysis, "run_method", only_causalpy_faked)
    design = {"geos": {"treatment": ["g1"], "control": ["g2", "g3", "g4"]}}
    res = analysis.analyze({"csv": path.name}, tmp_path, design, DATES[TEST_START],
                           DATES[TEST_START + TEST_WEEKS - 1])
    assert set(res["methods"]) == {"placebo_did", "causalpy"}
    assert res["verdict"] == "agree"
    assert res["methods"]["placebo_did"]["placebos"]["space"] == 3
