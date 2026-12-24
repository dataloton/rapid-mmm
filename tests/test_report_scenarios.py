"""The report's scenario engine (stage 1b): presets, business constraints,
the exact allocation, the cost of constraints, and engine agreement.

Needs the ``report`` extra (scipy, pandas); CI sets REQUIRE_REPORT=1 so
these can't skip there.
"""

from __future__ import annotations

import itertools
import json
import math
import os
from pathlib import Path

import pytest

REQUIRED = os.environ.get("REQUIRE_REPORT") == "1"
for _mod in ("scipy", "pandas"):
    if REQUIRED:
        __import__(_mod)
    else:
        pytest.importorskip(_mod)

import pandas as pd  # noqa: E402

from rapid_mmm.report import data as rdata  # noqa: E402
from rapid_mmm.report import scenarios as S  # noqa: E402
from rapid_mmm.results import Channel, MMMResults, quantile  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
E_RUN = ROOT / "data" / "business_e" / "report.json"
E_CONS = ROOT / "tests" / "data" / "report" / "e_constraints.json"


# ---------- small synthetic engines ----------

def _curve(a, k, top, n=40, power=1.0):
    pts = []
    for i in range(n + 1):
        x = top * i / n
        pts.append((x, a * (1 - math.exp(-((x / k) ** power)))))
    return tuple(pts)


def _results(name, spec, draws=0, scale=1.0):
    """``spec``: channel -> (spend, a, k). Concave exponential curves to 4x
    spend; ``draws`` curves scaled 0.8..1.2."""
    chans = {}
    for c, (sp, a, k) in spec.items():
        pts = _curve(a * scale, k, 4 * sp)
        dr = tuple(tuple((x, y * (0.8 + 0.4 * i / max(draws - 1, 1))) for x, y in pts)
                   for i in range(draws))
        inc = a * scale * (1 - math.exp(-sp / k))
        chans[c] = Channel(c, sp, inc, inc / sp, None, pts, dr)
    return MMMResults(name, "revenue", "CAD", "2024-01-01/2024-12-30", 1e7, 5e6, chans,
                      period_weeks=52)


SPEC = {"a": (1000.0, 3000.0, 900.0), "b": (1000.0, 2000.0, 1500.0), "c": (1000.0, 2500.0, 600.0)}


def _pool(spec=SPEC, n_engines=1, draws=0):
    engines = [S.EngineCurves(f"e{i}", "hb", _results(f"e{i}", spec, draws, 1 + 0.1 * i), 1.0)
               for i in range(n_engines)]
    return S.Pool(engines, sorted(spec))


# ---------- the allocation ----------

def _grid_best(pool, lo, hi, total, linear, step):
    """Exhaustive search on a grid of ``step`` (three channels)."""
    ch = pool.channels
    best, arg = -math.inf, None
    ranges = [[lo[c] + i * step for i in range(int((hi[c] - lo[c]) / step + 1e-9) + 1)] for c in ch[:2]]
    for x0, x1 in itertools.product(*ranges):
        x2 = total - x0 - x1
        if x2 < lo[ch[2]] - 1e-9 or x2 > hi[ch[2]] + 1e-9:
            continue
        x = dict(zip(ch, (x0, x1, x2)))
        if not all(L.holds(x, 1e-6) for L in linear):
            continue
        v = pool.value(x)
        if v > best:
            best, arg = v, x
    return best, arg


@pytest.mark.parametrize("with_linear", [False, True])
def test_plan_matches_an_exhaustive_grid(with_linear):
    pool = _pool()
    lo = {"a": 500.0, "b": 500.0, "c": 500.0}
    hi = {"a": 1500.0, "b": 1500.0, "c": 1500.0}
    total = 3000.0
    linear = []
    if with_linear:
        # "region": a and b's shares; at most 1,200 there; and c at least
        # 40% of the total, homogeneous like a funnel share.
        linear = [S.Linear("region:x:max", "x", {"a": 0.6, "b": 0.6, "c": 0.1}, hi=1200.0),
                  S.Linear("group:g:min", "g", {"a": -0.4, "b": -0.4, "c": 0.6}, lo=0.0)]
    plan, un = S.allocate(pool, lo, hi, total, linear, steps=300)
    best, arg = _grid_best(pool, lo, hi, total, linear, step=10.0)
    assert un == pytest.approx(0.0, abs=1e-6)
    assert all(L.holds(plan, 1e-6) for L in linear)
    # Within one grid step's worth of revenue of the exhaustive optimum.
    assert pool.value(plan) >= best - 1e-6 * abs(best) - 5.0
    for c in pool.channels:
        assert abs(plan[c] - arg[c]) <= 20.0


def test_greedy_fallback_matches_the_lp_without_linear_constraints():
    pool = _pool()
    lo = {c: 500.0 for c in pool.channels}
    hi = {c: 1500.0 for c in pool.channels}
    lp, _ = S.allocate_lp(pool, lo, hi, 3000.0, [], 300)
    gr, _ = S.allocate_greedy(pool, lo, hi, 3000.0, [], 300)
    assert pool.value(lp) == pytest.approx(pool.value(gr), rel=1e-4)


def test_one_engine_plan_agrees_with_optimize_budget():
    """The report's plan on one engine and no constraints is the dashboard
    optimiser's (results.optimize_budget) to within a step."""
    r = _results("e0", SPEC)
    pool = S.Pool([S.EngineCurves("e0", "hb", r, 1.0)], sorted(SPEC))
    lo, hi, total, linear, _, _ = S.bounds(pool, S.PRESETS[1], None)
    plan, _ = S.allocate(pool, lo, hi, total, linear)
    ref = r.optimize_budget(total_budget=total, max_change_pct=0.3, step=total / S.STEPS)
    ref_plan = {x["channel"]: x["scenario_spend"] for x in ref["channels"]}
    for c in pool.channels:
        assert plan[c] == pytest.approx(ref_plan[c], abs=2 * total / S.STEPS)


def test_non_concave_curve_falls_back_to_greedy():
    spec = dict(SPEC)
    r = _results("e0", spec)
    # Make b S-shaped (power 3): its slope rises at first.
    ch = dict(r.channels)
    ch["b"] = Channel("b", 1000.0, 1.0, 1.0, None, _curve(2000.0, 1500.0, 4000.0, power=3.0))
    r2 = MMMResults("e0", "revenue", "CAD", "", 1e7, 5e6, ch, period_weeks=52)
    pool = S.Pool([S.EngineCurves("e0", "hb", r2, 1.0)], sorted(spec))
    assert S._pieces(pool, "b", 0.0, 4000.0, 40.0) is None
    assert S.allocate_lp(pool, {c: 0.0 for c in spec}, {c: 4000.0 for c in spec}, 3000.0, []) is None


# ---------- constraints ----------

@pytest.fixture(scope="module")
def e_inputs():
    return rdata.load(E_RUN, {"scenarios": json.loads(E_CONS.read_text(encoding="utf-8"))})


@pytest.fixture(scope="module")
def e_scen(e_inputs):
    return S.from_inputs(e_inputs)


def test_every_constraint_holds_in_every_plan(e_scen):
    cons, pool = e_scen.constraints, e_scen.pool
    tol = 1e-6 * sum(pool.current.values())
    n_plans = 0
    for r in e_scen.results:
        if "constrained" not in r:
            assert r["infeasible"]["items"]
            continue
        n_plans += 1
        x = r["constrained"]["spend"]
        assert sum(x.values()) <= r["total"] + tol
        for c, v in cons.locked.items():
            assert x[c] == pytest.approx(v["spend"], abs=tol)
        for c, b in cons.bounds.items():
            assert x[c] >= b.get("min", -math.inf) - tol
            assert x[c] <= b.get("max", math.inf) + tol
        for v in cons.vendors:
            assert x[v["channel"]] >= v["min"] - tol
        for rg, b in cons.regions.items():
            lev = sum(x[c] * cons.region_shares[c][rg] for c in pool.channels)
            assert lev >= b.get("min", -math.inf) - tol and lev <= b.get("max", math.inf) + tol
        tot = sum(x.values())
        for g, b in cons.group_bounds.items():
            share = sum(x[c] * cons.funnel_shares[c][g] for c in pool.channels) / tot
            assert share >= b.get("min", -1) - 1e-9 and share <= b.get("max", 2) + 1e-9
    assert n_plans >= 1


def test_unconstrained_plans_keep_the_preset_bands(e_scen):
    pool = e_scen.pool
    for r in e_scen.results:
        p = r["preset"]
        x = r["unconstrained"]["spend"]
        for c in pool.channels:
            assert x[c] >= pool.current[c] * p["lo"] - 1e-6
            assert x[c] <= min(pool.current[c] * p["hi"], pool.cap[c]) + 1e-6


def test_relaxing_a_narrowing_constraint_never_costs_revenue(e_scen):
    """The exact solver's promise: dropping a constraint that only narrows
    (not one that widens a band) can't lower the optimum."""
    for r in e_scen.results:
        for b in r.get("binding", []):
            if b["cost"] is None or b.get("widens"):
                continue
            assert b["cost"]["revenue"]["by_engine"]  # scored per engine
            med = b["cost"]["revenue"]["median"]
            assert med >= -1e-6 * r["total"], b


def test_widening_constraints_are_named_not_costed(e_scen):
    flat = next(r for r in e_scen.results if r["preset"]["key"] == "flat")
    widens = {b["item"] for b in flat["binding"] if b.get("widens")}
    assert "bound:tv:max" in widens          # 6.0M is above 1.3x of 3.59M
    assert "locked:ooh_dooh" in widens       # 1.2M is under 0.7x of 2.25M


def test_infeasible_scenarios_name_the_conflict(e_scen):
    bad = {r["preset"]["key"]: r["infeasible"] for r in e_scen.results if "infeasible" in r}
    assert bad, "the test config is meant to make at least one preset infeasible"
    for conflict in bad.values():
        assert conflict["items"] and conflict["kind"]


def test_floors_above_the_total_are_named():
    pool = _pool()
    cons = S.Constraints(locked={"a": {"spend": 2000.0, "reason": "contract"}},
                         bounds={"b": {"min": 1500.0}})
    r = S.run_scenario(pool, S.PRESETS[0], cons, 0.4)   # total 2,400
    assert r["infeasible"]["kind"] == "floors_above_total"
    assert "locked:a" in r["infeasible"]["items"] and "bound:b:min" in r["infeasible"]["items"]
    assert r["infeasible"]["amount"] == pytest.approx(2000 + 1500 + 500 - 2400)


def test_currency_bounds_override_the_multipliers():
    pool = _pool()
    cons = S.Constraints(bounds={"a": {"min": 1400.0}, "b": {"max": 400.0}})
    lo, hi, *_ = S.bounds(pool, S.PRESETS[0], cons)   # cut: 0.5x-1.0x
    assert lo["a"] == 1400.0 and hi["a"] == 1400.0       # min above the 1.0x ceiling
    assert hi["b"] == 400.0 and lo["b"] == 400.0         # max below the 0.5x floor


def test_unlocked_change_is_stated():
    pool = _pool()
    cons = S.Constraints(locked={"a": {"spend": 1000.0, "reason": ""}})
    r = S.run_scenario(pool, S.PRESETS[0], cons, 0.4)   # total 2,400; 1,000 locked
    assert r["unlocked_change"] == pytest.approx((2400 - 1000) / 2000 - 1)


def test_config_errors_list_the_valid_choices(e_inputs):
    ch = e_inputs.channels()
    md, mc = e_inputs.media_detail, e_inputs.run["media_columns"]
    with pytest.raises(S.ScenarioConfigError, match="Vendors for ctv_spend: .*Roku"):
        S.parse_constraints({"vendor_minimums": [{"column": "ctv_spend", "vendor": "Nobody",
                                                  "min": 1}]}, ch, md, mc)
    with pytest.raises(S.ScenarioConfigError, match="Columns: "):
        S.parse_constraints({"vendor_minimums": [{"column": "ctv", "vendor": "Roku",
                                                  "min": 1}]}, ch, md, mc)
    with pytest.raises(S.ScenarioConfigError, match="not in any group: Mid"):
        S.parse_constraints({"funnel_groups": {"brand": ["Upper"], "perf": ["Lower"]}}, ch, md, mc)
    with pytest.raises(S.ScenarioConfigError, match="need funnel_groups"):
        S.parse_constraints({"group_shares": {"brand": {"min": 0.2}}}, ch, md, mc)
    with pytest.raises(S.ScenarioConfigError, match="Channels: "):
        S.parse_constraints({"locked": {"cinema": {"spend": 1}}}, ch, md, mc)
    with pytest.raises(S.ScenarioConfigError, match="unknown constraint types"):
        S.parse_constraints({"brand_split": {}}, ch, md, mc)


def test_media_columns_sum_to_the_model_channels(e_inputs):
    """The run file's media column -> channel map reproduces each model
    channel's weekly spend column."""
    w = e_inputs.weekly
    col = {v: k for k, v in e_inputs.config["channel_columns"].items()}
    groups = {}
    for m, c in e_inputs.run["media_columns"].items():
        groups.setdefault(c, []).append(m)
    assert set(groups) == set(e_inputs.channels())
    for c, ms in groups.items():
        diff = (w[ms].sum(axis=1) - w[col[c]]).abs().max()
        assert diff <= 1e-6 * max(1.0, w[col[c]].abs().max()), c


def test_funnel_and_region_shares_sum_to_one(e_scen):
    cons = e_scen.constraints
    for c in e_scen.pool.channels:
        assert sum(cons.funnel_shares[c].values()) == pytest.approx(1.0)
        assert sum(cons.region_shares[c].values()) == pytest.approx(1.0)


# ---------- scoring ----------

def test_pooled_ranges_weight_engines_equally():
    # Engine x: 10 draws at 0; engine y: 1,000 draws at 1. Equal weight puts
    # the median between them, not at 1.
    p = S.pooled({"x": [0.0] * 10, "y": [1.0] * 1000})
    assert p["share_positive"] == pytest.approx(0.5)
    assert p["ci"] == [0.0, 1.0]
    assert p["by_engine"] == {"x": 0.0, "y": 1.0}


def test_cost_of_constraints_is_scored_draw_by_draw():
    pool = _pool(n_engines=2, draws=20)
    cons = S.Constraints(bounds={"a": {"max": 600.0}})
    r = S.run_scenario(pool, S.PRESETS[1], cons, 0.4)
    u = pool.deltas(r["unconstrained"]["spend"])
    c = pool.deltas(r["constrained"]["spend"])
    by = {k: quantile([a - b for a, b in zip(u[k], c[k])], 0.5) for k in u}
    assert r["cost"]["revenue"]["by_engine"] == pytest.approx(by)
    assert r["cost"]["revenue"]["median"] > 0
    assert r["cost"]["profit"]["median"] == pytest.approx(0.4 * r["cost"]["revenue"]["median"])


# ---------- agreement ----------

def test_thresholds_are_the_recorded_ones():
    decisions = (ROOT / "docs" / "DECISIONS.md").read_text(encoding="utf-8")
    assert S.HOLD == 0.05 and "within ±5% of current spend" in decisions
    assert S.SIZE_FACTOR == 1.5 and "within a factor of 1.5" in decisions


def test_direction_and_verdicts():
    assert S.direction(49, 1000) == "hold" and S.direction(-50, 1000) == "hold"
    assert S.direction(51, 1000) == "up" and S.direction(-51, 1000) == "down"
    assert S.verdict({"x": 100, "y": 150}, 1000) == "agree"
    assert S.verdict({"x": 100, "y": 151}, 1000) == "same direction"
    assert S.verdict({"x": 100, "y": -100}, 1000) == "disagree"
    assert S.verdict({"x": 10, "y": -20}, 1000) == "agree"          # both hold
    assert S.verdict({"x": 10, "y": 100}, 1000) == "disagree"       # hold vs up


@pytest.mark.parametrize("agree, same_direction, disagree, said", [
    (4, 0, 0, "agree on which way to move four channels' budget"),
    (1, 0, 0, "agree on which way to move one channel's budget"),
    (3, 0, 1, "agree on which way to move three channels' budget and disagree on one"),
    (1, 1, 5, "agree on which way to move two channels' budget, one of them by different amounts, "
              "and disagree on five"),
    (3, 2, 0, "agree on which way to move five channels' budget, two of them by different amounts"),
    (0, 2, 0, "agree on which way to move two channels' budget, but by different amounts"),
    (0, 1, 3, "agree on which way to move one channel's budget, but by different amounts, and disagree on three"),
    (0, 0, 1, "disagree on which way to move one channel's budget"),
    (0, 0, 4, "disagree on which way to move four channels' budget"),
])
def test_the_agreement_headline_says_it_is_about_the_budgets_direction(agree, same_direction, disagree, said):
    """A7b said "The engines agree on four channels" of business F while
    slide 11 says Meridian sits apart on paid search's return: a client
    reads a contradiction."""
    from rapid_mmm.report import appendix
    assert appendix.allocation_agreement(agree, same_direction, disagree) == said


def test_business_fs_two_agreement_headlines_dont_contradict():
    from rapid_mmm.report import build_report
    heads = {s.kicker.split(" · ")[0]: s.headline
             for s in build_report(ROOT / "data" / "business_f" / "report_2026-12-23.json").slides}
    assert heads["A7b"] == "The engines agree on which way to move four channels' budget."
    assert [h for h in heads.values() if "sits apart from the other models on paid search" in h], heads
    assert heads["A17"] == ("Two of three models pass the shared health standard and the other is "
                            "usable with caution.")


def test_agreement_on_business_e(e_scen):
    a = e_scen.agreement
    assert a and set(a["engines"]) == {"hb_fit", "pymc_likelihood", "meridian_fit"}
    live = [k for k in a["engines"] if k not in a["infeasible"]]
    for c, row in a["channels"].items():
        assert row["verdict"] in ("agree", "same direction", "disagree")
        assert sorted(row["rank"]) == sorted(live)
    # Each engine's plan is its own optimum: on that engine's point curves
    # no other engine's plan earns more.
    engines = {e.key: e for e in S.engines_of(rdata.load(E_RUN, {"scenarios": json.loads(
        E_CONS.read_text(encoding="utf-8"))}))}
    for j in live:
        pj = S.Pool([engines[j]], e_scen.pool.channels)
        own = pj.value(a["plans"][j])
        for k in live:
            assert pj.value(a["plans"][k]) <= own + 1e-6 * abs(own)
    assert set(a["cross"]) == {(k, j) for k in live for j in a["engines"]}


# ---------- every shown spend change: own scope, inside the band ----------

def scope_problems(f, slides) -> tuple[list[str], dict]:
    """Every spend change a scenario card, region chart or A7 cell shows is
    measured against the same scope's current spend (a region's plan against
    that region's spend, the national plan against national spend), and lies
    inside its preset's band unless a constraint widens it there, in which
    case it carries the widens flag. Returns the problems and counts of what
    was checked."""
    from rapid_mmm.report import appendix as A
    from rapid_mmm.report import fmt

    sc = A._scen(f)
    hb = A._hb(f)
    runs = A._region_runs(f, hb) if hb else {}
    probs, seen = [], {"national": 0, "region": 0, "widened": 0}

    def ctx(scope):
        if scope == "national":
            return sc.pool, {r["preset"]["key"]: r for r in sc.results}, sc.constraints
        pool, res = runs[scope]
        return pool, {r["preset"]["key"]: r for r in res}, None

    def check(where, scope, pkey, kind, c, shown, flag):
        pool, res, cons = ctx(scope)
        r = res[pkey]
        ch = r[kind]["spend"][c] / pool.current[c] - 1
        seen["national" if scope == "national" else "region"] += 1
        if shown != fmt.change(ch):
            probs.append(f"{where}, {c}: shows {shown}; against {scope} spend it is {fmt.change(ch)}")
        if A.in_band(ch, r["preset"]):
            return
        if kind != "constrained" or c not in A.widened_channels(cons, r["preset"], pool):
            probs.append(f"{where}, {c}: {fmt.change(ch)} is outside the {pkey} band and no constraint widens it")
        elif flag != A.WIDENED:
            probs.append(f"{where}, {c}: outside the {pkey} band by a constraint but not flagged")
        else:
            seen["widened"] += 1

    for s in slides:
        if s.kind == "scenarios":
            scopes = {cd["scope"] for cd in s.data["cards"]}
            for cd in s.data["cards"]:
                for mv, c in zip(cd.get("moves", []), cd.get("move_keys", [])):
                    check(f"{s.kicker} / {cd['name']}", cd["scope"], cd["preset_key"], cd["plan_kind"], c,
                          mv[1], mv[3])
            if s.data.get("changes"):
                (scope,) = scopes
                for se in s.data["changes"]["series"]:
                    for c, v in zip(se["keys"], se["values"]):
                        check(f"{s.kicker} / chart {se['name']}", scope, se["preset_key"], "unconstrained", c,
                              fmt.change(v), None)
        for row in s.data.get("rows", []) if s.kind == "table" else []:
            for cl in row["cells"]:
                if "scope" in cl:
                    check(f"{s.kicker} / {cl['preset_key']} {cl['plan_kind']}", cl["scope"], cl["preset_key"],
                          cl["plan_kind"], cl["channel"], cl["sub"], cl.get("flag"))
    return probs, seen


def _scenario_slides(inp):
    from rapid_mmm.report import appendix as A
    from rapid_mmm.report.business import Facts

    f = Facts(inp)
    slides = [A.scenarios_overview(f), A.scenarios_by_channel(f)] + \
        [s for s in A.region_slides(f) if s.kind == "scenarios"]
    return f, slides


def test_every_shown_change_is_against_its_own_scope_and_inside_the_band():
    f, slides = _scenario_slides(rdata.load(E_RUN))
    probs, seen = scope_problems(f, slides)
    assert probs == []
    assert seen["national"] > 0 and seen["region"] > 0, seen


def test_with_constraints_a_change_outside_the_band_carries_the_widens_flag():
    spec = json.loads(E_CONS.read_text(encoding="utf-8"))
    f, slides = _scenario_slides(rdata.load(E_RUN, {"scenarios": spec}))
    probs, seen = scope_problems(f, slides)
    assert probs == []
    # Out of home locked at 1.2M (0.53x) and TV's 6M maximum reach outside the flat band.
    assert seen["widened"] > 0, seen


def test_e_renders_with_the_test_constraints(tmp_path):
    """Stage 1b's done criterion: business E's report, appendix included,
    renders with the constraints from the test config, and the slides say
    what the constraints did."""
    from rapid_mmm.report import appendix as A
    from rapid_mmm.report import business, render
    from rapid_mmm.report.model import Report

    spec = json.loads(E_CONS.read_text(encoding="utf-8"))
    inp = rdata.load(E_RUN, {"scenarios": spec})
    slides, notes = business.build(inp)
    for i, s in enumerate(slides, 1):
        s.data["page"] = str(i)
    rep = Report({"client": inp.run["client"], "models": list(inp.models), "left_out": inp.left_out,
                  "margin": inp.margin, "currency": inp.currency}, slides, notes)
    out = render(rep, tmp_path)
    assert out["html"].stat().st_size > 0 and out["pdf"].stat().st_size > 0
    by = {s.kicker: s for s in slides}
    s13 = by["BUDGET SCENARIOS · ALL REGIONS"]
    a7 = by["A7 · SCENARIOS · ALL REGIONS, BY CHANNEL"]
    assert A.FUNNEL_NOTE in s13.footnotes and A.REGION_NOTE in s13.footnotes
    assert A.FUNNEL_NOTE in a7.footnotes and A.REGION_NOTE in a7.footnotes
    infeasible = [c for c in s13.data["cards"] if c.get("infeasible")]
    assert infeasible and all(c["infeasible"].startswith("Can't be planned") for c in infeasible)
    below = " ".join(t for _, t in a7.data["below"])
    assert "widens the band" in below and "contracted" not in below
    assert any("unlocked" in e[1] for c in s13.data["cards"] for e in c.get("extra", []))
    assert len(slides) == 64  # 0.12.1: a grade page after each of the 10 deep dives


def test_the_scope_check_catches_a_regional_card_on_the_national_baseline(monkeypatch):
    """Fail-once kept as a test: regional cards measured against national
    spend (the bug that showed Atlantic's out of home at -97%) must fail."""
    from rapid_mmm.report import appendix as A

    real = A._card

    def national_baseline(f, r, engines=True, pool=None, scope="national"):
        return real(f, r, engines, None, scope)
    monkeypatch.setattr(A, "_card", national_baseline)
    f, slides = _scenario_slides(rdata.load(E_RUN))
    probs, _ = scope_problems(f, slides)
    assert probs and all("BUDGET SCENARIOS · " in p and "ALL REGIONS" not in p for p in probs)
    assert any("against atlantic spend" in p for p in probs), probs[:3]


def test_an_engine_without_draws_never_narrows_the_pooled_range():
    """Sweep HIGH 35: an engine without draws gave its point value as one
    draw, so the pooled "90%" range narrowed without saying so (v0.12)."""
    ranged = {"a": [float(v) for v in range(1, 101)]}
    alone = S.pooled(ranged)
    both = S.pooled({**ranged, "b": [50.5]})
    assert both["ci"] == alone["ci"] and both["share_positive"] == alone["share_positive"]
    assert both["no_range"] == ["b"] and alone["no_range"] == []
    none = S.pooled({"b": [50.5], "c": [10.0]})
    assert none["ci"] is None and none["share_positive"] is None and none["median"] in (10.0, 50.5)
    from rapid_mmm.report.appendix import _range_text
    assert _range_text(None) == "no range"
