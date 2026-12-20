"""Smooth (PCHIP) curves and the risk-aware optimiser objectives."""

import random
import shutil
from dataclasses import replace
from pathlib import Path

import pytest

from rapid_mmm.results import MMMResults, curve_shape, interpolate, quantile

DATA = Path(__file__).resolve().parent.parent / "data"


def random_curve(rng, concave=True, n=None):
    n = n or rng.randint(2, 9)
    xs = sorted({round(rng.uniform(1, 1000), 3) for _ in range(n)})
    slopes = [rng.uniform(0, 5) for _ in xs]
    if concave:
        slopes.sort(reverse=True)
    y, px, pts = 0.0, 0.0, []
    for x, s in zip(xs, slopes):
        y += s * (x - px)
        px = x
        pts.append((x, y))
    return tuple(pts)


def grid(pts, n=400):
    top = pts[-1][0] * 1.2
    return [top * i / n for i in range(n + 1)]


# ----------------------------------------------------------------- PCHIP

def test_pchip_is_exact_at_the_points_and_flat_beyond():
    pts = ((50_000, 220_000), (100_000, 350_000), (150_000, 430_000), (200_000, 470_000))
    for x, y in pts:
        assert interpolate(pts, x) == pytest.approx(y)
    assert interpolate(pts, 0) == 0
    assert interpolate(pts, -5) == 0
    assert interpolate(pts, 10**9) == 470_000
    # From (0, 0) to the first point, still smooth and rising.
    assert 0 < interpolate(pts, 25_000) < 220_000


def test_pchip_is_monotone_and_never_overshoots():
    rng = random.Random(1)
    for k in range(300):
        pts = random_curve(rng, concave=k % 2 == 0)
        ys = [interpolate(pts, s) for s in grid(pts)]
        assert all(b >= a - 1e-9 for a, b in zip(ys, ys[1:])), pts
        # Between two points it stays between their values.
        knots = [(0.0, 0.0)] + list(pts)
        for (x0, y0), (x1, y1) in zip(knots, knots[1:]):
            for t in (0.1, 0.33, 0.5, 0.77, 0.9):
                v = interpolate(pts, x0 + t * (x1 - x0))
                assert min(y0, y1) - 1e-9 <= v <= max(y0, y1) + 1e-9


def test_concave_input_gives_non_increasing_mroi():
    """On a concave curve, each extra unit of spend returns no more than the
    one before, everywhere, not only at the points."""
    rng = random.Random(2)
    for _ in range(300):
        pts = random_curve(rng, concave=True)
        xs = grid(pts, 600)
        ys = [interpolate(pts, s) for s in xs]
        mroi = [(b - a) / (x1 - x0) for a, b, x0, x1 in zip(ys, ys[1:], xs, xs[1:])]
        worst = max(b - a for a, b in zip(mroi, mroi[1:]))
        assert worst <= 1e-6 * max(1.0, mroi[0]), (pts, worst)
        assert curve_shape(pts) is None


def test_linear_option_reproduces_straight_lines():
    pts = ((100.0, 10.0), (200.0, 15.0))
    assert interpolate(pts, 150, "linear") == pytest.approx(12.5)
    assert interpolate(pts, 50, "linear") == pytest.approx(5.0)
    assert interpolate(pts, 150) != pytest.approx(12.5)  # PCHIP bends
    with pytest.raises(ValueError):
        interpolate(pts, 150, "cubic")


def test_s_shaped_curve_is_flagged_not_hidden(tmp_path):
    shutil.copytree(DATA / "meridian_sample", tmp_path / "m")
    curves = tmp_path / "m" / "response_curves.csv"
    lines = curves.read_text(encoding="utf-8").splitlines()
    # Social: slow start, then a steep rise, then saturation.
    kept = [l for l in lines if not l.startswith("social,")]
    kept += ["social,40000,20000", "social,80000,120000", "social,120000,170000",
             "social,160000,180000"]
    curves.write_text("\n".join(kept) + "\n", encoding="utf-8")
    (tmp_path / "m" / "response_curve_draws.csv").unlink()
    r = MMMResults.load(tmp_path / "m")
    shape = r.channel_roi("social")["curve_shape"]
    assert shape["concave"] is False
    lo, hi = shape["rising_between"]
    assert lo < 80_000 <= hi
    assert "not concave" in shape["note"]
    assert "curve_shape" not in r.channel_roi("search")


def test_optimizer_does_not_snap_to_curve_points():
    """With linear curves the greedy optimiser parks spend on curve points
    (the slope only changes there); with PCHIP it can stop between them."""
    r = MMMResults.load(DATA / "meridian_sample").without_interactions()
    points = {n: {x for x, _ in c.response_curve} for n, c in r.channels.items()}
    plan = r.optimize_budget(total_budget=330_000, max_change_pct="none")    # the unlimited optimum
    off = [c["channel"] for c in plan["channels"]
           if round(c["scenario_spend"]) not in points[c["channel"]]]
    assert off, plan["channels"]
    # And at the optimum, marginal returns are about equal across the
    # channels that aren't at a bound.
    m = {c["channel"]: (r.channels[c["channel"]].predict(c["scenario_spend"] * 1.001)
                        - r.channels[c["channel"]].predict(c["scenario_spend"]))
         / (c["scenario_spend"] * 0.001) for c in plan["channels"]}
    free = [m[n] for n in m]
    assert max(free) - min(free) < 0.05 * max(free)


# -------------------------------------------------------------- objectives

@pytest.fixture(scope="module")
def pymc():
    return MMMResults.load(DATA / "pymc_sample").without_interactions()


def test_mean_is_the_default_and_reports_its_objective(pymc):
    plan = pymc.optimize_budget(max_change_pct=0.2)
    assert plan["optimizer"]["objective"] == "mean"
    assert plan["optimizer"]["objective_value"] == pytest.approx(
        plan["total_scenario_incremental_outcome"])


def test_scores_match_run_scenario(pymc):
    for obj in ("mean", "p10"):
        plan = pymc.optimize_budget(max_change_pct=0.2, objective=obj)
        again = pymc.run_scenario({c["channel"]: c["scenario_spend"] for c in plan["channels"]})
        sc = plan["optimizer"]["scores"]
        assert sc["mean_gain"] == pytest.approx(again["total_change"])
        assert sc["share_with_gain"] == pytest.approx(again["probability_change_positive"])


def _p10(r, plan):
    spend = {c["channel"]: c["scenario_spend"] for c in plan["channels"]}
    totals = [sum(r.channels[n].predict(spend[n], d) for n in spend) for d in range(r.n_draws)]
    return quantile(totals, 0.1)


def test_p10_plan_is_more_cautious(pymc):
    mean = pymc.optimize_budget(max_change_pct=0.2)
    p10 = pymc.optimize_budget(max_change_pct=0.2, objective="p10")
    assert _p10(pymc, p10) >= _p10(pymc, mean) - 1e-6
    assert p10["optimizer"]["objective_value"] == pytest.approx(_p10(pymc, p10))
    assert p10["total_change"] <= mean["total_change"] + 1e-6
    assert "10th percentile" in p10["optimizer"]["method"]
    assert p10["optimizer"]["evaluations"] > 0


def test_probability_floor(pymc):
    plan = pymc.optimize_budget(max_change_pct=0.2, min_prob_gain=0.95)
    assert plan["probability_change_positive"] >= 0.95
    assert plan["optimizer"]["min_prob_gain"] == 0.95
    free = pymc.optimize_budget(max_change_pct=0.2)
    assert plan["total_change"] <= free["total_change"]
    assert "warning" not in plan["optimizer"]


def test_unreachable_floor_warns(pymc):
    plan = pymc.optimize_budget(max_change_pct=0.02, min_prob_gain=0.9999)
    assert "warning" in plan["optimizer"]


def test_objectives_need_draws_and_valid_values(tmp_path, pymc):
    for name in ("model_info.json", "channel_summary.csv", "response_curves.csv"):
        shutil.copy(DATA / "pymc_sample" / name, tmp_path / name)
    point = MMMResults.load(tmp_path)
    with pytest.raises(ValueError, match="draws"):
        point.optimize_budget(objective="p10")
    with pytest.raises(ValueError, match="draws"):
        point.optimize_budget(min_prob_gain=0.8)
    with pytest.raises(ValueError):
        pymc.optimize_budget(objective="prob_gain")
    with pytest.raises(ValueError):
        pymc.optimize_budget(min_prob_gain=1.5)


def test_objectives_are_fast(pymc):
    import time
    t = time.perf_counter()
    for obj in ("mean", "p10"):
        pymc.optimize_budget(max_change_pct=0.3, objective=obj, min_prob_gain=0.8)
    assert time.perf_counter() - t < 5


# --------------------------------------------------- model-selection spread

def test_model_selection_spread_is_a_range_and_a_count():
    r = MMMResults.load(DATA / "robyn_sample")
    assert r.model_selection and r.n_draws == 15
    roi = r.channel_roi("tv")
    per = [r.channels["tv"].predict(r.channels["tv"].spend, d) / r.channels["tv"].spend
           for d in range(r.n_draws)]
    assert roi["roi_ci"] == pytest.approx([min(per), max(per)])
    k = roi["models_with_roi_above_1"]
    assert k == {"count": sum(v > 1 for v in per), "of": 15,
                 "text": f"{sum(v > 1 for v in per)} of 15 models"}
    assert "probability_roi_above_1" not in roi and "ci_level" not in roi
    assert "not a posterior" in roi["uncertainty"]
    s = r.run_scenario({"tv": 150_000})
    assert "models_with_gain" in s and "probability_change_positive" not in s
    plan = r.optimize_budget(max_change_pct=0.2, objective="p10")
    assert "not a posterior" in plan["optimizer"]["scores"]["p10_note"]


def test_inconclusive_rule_uses_the_range():
    from rapid_mmm.compare import is_inconclusive

    r = MMMResults.load(DATA / "robyn_sample")
    tv = r.channel_roi("tv")
    assert is_inconclusive(tv["roi"], tv["roi_ci"]) == (
        tv["roi_ci"][1] - tv["roi_ci"][0] > tv["roi"])
    posterior = replace(r, uncertainty_kind="posterior")
    assert posterior.channel_roi("tv")["roi_ci"] != tv["roi_ci"]  # a quantile, not min/max
