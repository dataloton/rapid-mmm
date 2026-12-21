"""A live A/A period before a geo test (0.12.1 item 3b, docs/design/aa_checks.md
part 1): both groups run unchanged for 2 weeks (4 when the design has a weak
point) to catch tracking, region set-up or data-feed problems before spend
changes. The A/A gap passes inside the central 95% of the placebo null at the
A/A's own length.

Pass criteria, fixed before the first run (2026-12-21): of the last 20
non-overlapping 2-week windows of business C's and F's data, each read as an
A/A from the weeks before it, at most 3 fail. With a true 5% alarm rate the
chance of 4 or more failing is 1.6% if the windows were independent; they
aren't (they share pre-periods and null windows), so the 1.6% is a guide,
not an exact tail. This catches a range that is too narrow; the null's
formula is pinned separately (test_the_range_is_the_placebo_null_at_the_aa_length)."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from rapid_mmm import analysis, design, registry  # noqa: E402
from rapid_mmm.geo_data import GeoPanel, load_workspace_panel  # noqa: E402
from test_experiments import _workspace_with_test  # noqa: E402

DATA = Path(__file__).resolve().parent.parent / "data"


@pytest.fixture(scope="module", params=["business_c", "business_f"])
def panel(request):
    return load_workspace_panel(DATA / request.param)


def groups_for(panel, end):
    return design.assign_groups(panel, panel.geos, "go_dark", end=end)["groups"]


def shifted(panel, geos, start, weeks, by=None, zero=None):
    """The panel with the treated geos' outcome moved by ``by`` (a share) in
    the A/A weeks, or one geo's outcome set to 0 in its first A/A week."""
    out = {g: list(v) for g, v in panel.outcome.items()}
    for g in geos:
        for t in range(start, start + weeks):
            if by is not None:
                out[g][t] *= 1 + by
    if zero:
        out[zero][start] = 0.0
    return GeoPanel(panel.dates, panel.geos, out, panel.spend, panel.source)


# ------------------------------------------------------------ how long

@pytest.mark.parametrize("warnings, windows, weeks, status", [
    ([], 27, 2, "optional"),
    (["treatment vs control: the groups' weekly series correlate only 0.70"], 27, 4, "recommended"),
    ([], 20, 2, "optional"),           # FPR_RESOLUTION_WINDOWS itself is enough
    ([], 19, 4, "recommended"),
    ([], 12, 4, "recommended"),
    ([], None, 4, "recommended"),      # the reliability check didn't run
])
def test_the_aa_period_is_2_weeks_or_4_with_a_weak_point(warnings, windows, weeks, status):
    rel = None if windows is None else {"effective_windows": windows}
    got = design.aa_length({"warnings": warnings}, rel)
    assert (got["weeks"], got["status"]) == (weeks, status)
    assert got["reason"]


def test_the_design_says_what_the_aa_period_checks(panel):
    end = panel.n_weeks
    period = design.aa_period(panel, groups_for(panel, end), end, {"warnings": []},
                              {"effective_windows": 27})
    assert period["weeks"] == 2 and period["status"] == "optional"
    assert period["start_date"] > panel.dates[-1]
    lo, hi = period["range"]
    assert lo < 0 < hi
    text = period["note"]
    assert "unchanged for 2 weeks" in text and "delays the test by 2 weeks" in text
    assert "every region reports" in text and "not the test's statistics" in text


# ------------------------------------------------------------ the read

def test_past_windows_read_as_aa_fail_at_most_3_of_20(panel):
    fails = []
    for k in range(20):
        start = panel.n_weeks - 2 * (k + 1)
        g = groups_for(panel, start)
        got = design.aa_check(panel, g, start, 2)
        fails += [got] if got["status"] == "failed" else []
    assert len(fails) <= 3, [f["note"] for f in fails]


def test_a_shift_in_the_treated_regions_fails(panel):
    start = panel.n_weeks - 2
    g = groups_for(panel, start)
    clean = design.aa_check(panel, g, start, 2)
    width = max(abs(x) for x in clean["range"])
    got = design.aa_check(shifted(panel, g["treatment"], start, 2, by=3 * width), g, start, 2)
    assert got["status"] == "failed"
    assert got["gap"] > got["range"][1]
    assert "outside" in got["note"]


def test_a_region_with_no_outcome_fails_whatever_the_gap(panel):
    start = panel.n_weeks - 2
    g = groups_for(panel, start)
    geo = g["control"][0]
    got = design.aa_check(shifted(panel, g["treatment"], start, 2, zero=geo), g, start, 2)
    assert got["status"] == "failed"
    assert got["problems"] == [f"{geo}: no outcome (0) in the week of {panel.dates[start]}"]


def test_the_range_is_the_placebo_null_at_the_aa_length(panel):
    """Rebuilt step by step: every past 2-week window before the A/A, the
    grid null weighted to the separate windows, each draw plus one window's
    noise from its own stream, the central 95%."""
    import random

    from rapid_mmm import placebo
    start = panel.n_weeks - 2
    g = groups_for(panel, start)
    starts = placebo.choose_folds(start, 2, strategy="all")
    folds = [design.did(panel.subset(t + 2), g, t, 2) for t in starts]
    sds = [f["relative_se"] for f in folds]
    post = placebo.null_posterior([f["relative"] for f in folds], sds,
                                  weight=min(1.0, placebo.windows_available(start, 2) / len(folds)))
    rng = random.Random(1)
    sims = sorted(t + rng.gauss(0.0, rng.choice(sds)) for t in placebo.null_predictive(post, 4000, 0))
    got = design.aa_check(panel, g, start, 2)
    assert got["range"] == [round(sims[100], 6), round(sims[3899], 6)]
    assert got["windows"] == len(starts)
    gap = design.did(panel.subset(start + 2), g, start, 2)["relative"]
    assert got["gap"] == round(gap, 6)
    # The two-sided p and the range agree away from the boundary.
    p = 2 * min(sum(s >= gap for s in sims), sum(s <= gap for s in sims)) / 4000
    assert got["p_two_sided"] == round(min(1.0, p), 4)
    for by in (0.0, 3 * max(abs(x) for x in got["range"])):
        r = design.aa_check(shifted(panel, g["treatment"], start, 2, by=by), g, start, 2)
        if abs(r["p_two_sided"] - 0.05) > 0.002:
            assert (r["p_two_sided"] < 0.05) == (r["status"] == "failed")


def test_weeks_after_the_aa_change_nothing(panel):
    """The null uses only weeks before the A/A, the gap only the A/A weeks
    and the pre-period before them."""
    start = panel.n_weeks - 6
    g = groups_for(panel, start)
    before = design.aa_check(panel, g, start, 2)
    out = {k: [v if t < start + 2 else v * 10 for t, v in enumerate(s)] for k, s in panel.outcome.items()}
    later = GeoPanel(panel.dates, panel.geos, out, panel.spend, panel.source)
    assert design.aa_check(later, g, start, 2) == before
    # Scaling every region in the A/A weeks moves the gap, never the range.
    out = {k: [v * 3 if start <= t < start + 2 else v for t, v in enumerate(s)]
           for k, s in panel.outcome.items()}
    moved = design.aa_check(GeoPanel(panel.dates, panel.geos, out, panel.spend, panel.source), g, start, 2)
    assert moved["range"] == before["range"]


def test_other_tests_weeks_are_kept_out_of_the_null(panel):
    start = panel.n_weeks - 2
    g = groups_for(panel, start)
    rec = {"id": "aa", "geos": g, "design": {}}
    other = {"id": "earlier", "start_date": panel.dates[start - 30], "end_date": panel.dates[start - 23],
             "weeks": 8, "geos": {"treatment": g["treatment"][:1], "control": g["control"][:1]}}
    clear = analysis.read_aa(panel, rec, panel.dates[start], panel.dates[start + 1], [])
    kept = analysis.read_aa(panel, rec, panel.dates[start], panel.dates[start + 1], [other])
    assert kept["windows"] < clear["windows"]
    # A test in other regions leaves the null alone.
    elsewhere = {**other, "geos": {"treatment": ["nowhere"], "control": []}}
    assert analysis.read_aa(panel, rec, panel.dates[start], panel.dates[start + 1],
                            [elsewhere])["windows"] == clear["windows"]


def test_a_stuck_feed_fails(panel):
    start = panel.n_weeks - 2
    g = groups_for(panel, start)
    geo = g["treatment"][0]
    out = {k: list(v) for k, v in panel.outcome.items()}
    out[geo][start + 1] = out[geo][start]
    got = design.aa_check(GeoPanel(panel.dates, panel.geos, out, panel.spend, panel.source), g, start, 2)
    assert got["status"] == "failed"
    assert got["problems"] == [f"{geo}: the same outcome ({out[geo][start]:,.2f}) in every A/A week"]


def test_a_2x2_checks_every_changed_group_against_the_unchanged_one(panel):
    """The interaction contrast alone misses a drift in one main-effect
    group; each group is compared with a_off_b_off at 5% / 3."""
    start = panel.n_weeks - 2
    g = design.assign_groups(panel, panel.geos, "factorial", end=start)["groups"]
    clean = design.aa_check(panel, g, start, 2)
    assert [p["group"] for p in clean["pairs"]] == ["a_on_b_on", "a_on_b_off", "a_off_b_on"]
    width = max(abs(x) for p in clean["pairs"] for x in p["range"])
    got = design.aa_check(shifted(panel, g["a_on_b_off"], start, 2, by=3 * width), g, start, 2)
    assert got["status"] == "failed"
    assert [p["group"] for p in got["pairs"] if not p["inside"]] == ["a_on_b_off"]
    # Each pair's range is its null's central 1 - 5%/3, rebuilt as in the
    # single-pair test: a split of 5% by 2, or none, gives other indices.
    import random

    from rapid_mmm import placebo
    pair = {"treatment": g["a_on_b_off"], "control": g["a_off_b_off"]}
    starts = placebo.choose_folds(start, 2, strategy="all")
    folds = [design.did(panel.subset(t + 2), pair, t, 2) for t in starts]
    sds = [f["relative_se"] for f in folds]
    post = placebo.null_posterior([f["relative"] for f in folds], sds,
                                  weight=min(1.0, placebo.windows_available(start, 2) / len(folds)))
    rng = random.Random(1)
    sims = sorted(t + rng.gauss(0.0, rng.choice(sds)) for t in placebo.null_predictive(post, 4000, 0))
    assert [round(0.05 / 6 * 3999), round((1 - 0.05 / 6) * 3999)] == [33, 3966]
    assert clean["pairs"][1]["range"] == [round(sims[33], 6), round(sims[3966], 6)]
    assert clean["alarm"] == pytest.approx(0.05 / 3)


def test_the_read_uses_the_range_the_design_quoted(panel):
    """A design with its own seed and pre-period quotes a range; reading the
    A/A over those weeks rebuilds it with the same settings, not the defaults."""
    from rapid_mmm import analysis
    start = panel.n_weeks - 2
    g = groups_for(panel, start)
    period = design.aa_period(panel, g, start, {"warnings": []}, {"effective_windows": 27},
                              pre_weeks=20, seed=3, n_sims=2000)
    assert (period["start_date"], period["weeks"]) == (panel.dates[start], 2)
    assert (period["pre_weeks"], period["seed"], period["n_sims"]) == (20, 3, 2000)
    rec = {"id": "x", "geos": g, "design": {"aa_period": period}}
    got = analysis.read_aa(panel, rec)
    assert got["range"] == period["range"]
    assert got["range"] != design.aa_check(panel, g, start, 2)["range"]


def test_aa_weeks_not_yet_in_the_data_are_refused(panel):
    g = groups_for(panel, panel.n_weeks)
    with pytest.raises(ValueError, match="A/A weeks"):
        design.aa_check(panel, g, panel.n_weeks - 1, 2)


# ------------------------------------------------------------ the record

def test_the_result_goes_on_the_planned_tests_record_and_calibration_ignores_it(
        monkeypatch, tmp_path):
    import shutil

    from rapid_mmm import calibrate, server
    shutil.copy(DATA / "business_c" / "weekly.csv", tmp_path / "weekly.csv")
    folder = _workspace_with_test(tmp_path, monkeypatch, ["g01", "g02"])
    panel = server._panel()
    rec = registry.get(folder, "c-tv-test")
    # The data's last 2 weeks stand in for the A/A weeks.
    out = server.analyze_experiment("c-tv-test", aa="read", start_date=panel.dates[-2],
                                    end_date=panel.dates[-1])
    check = out["aa_check"]
    assert (check["weeks"], check["start_date"], check["end_date"]) == (2, panel.dates[-2],
                                                                       panel.dates[-1])
    start = panel.n_weeks - 2
    assert check["gap"] == round(design.did(panel, rec["geos"], start, 2)["relative"], 6)
    assert check["status"] == ("passed" if check["range"][0] <= check["gap"] <= check["range"][1]
                               else "failed")
    after = registry.get(folder, "c-tv-test")
    assert after["aa_check"] == out["aa_check"] and after["revision"] == 2
    without = {k: v for k, v in after.items() if k not in ("aa_check", "revision", "registered_at",
                                                          "history")}
    before = {k: v for k, v in rec.items() if k not in ("revision", "registered_at", "history")}
    assert without == before
    # Calibration reads a result as it would without the A/A check.
    lift = {"lift": {"estimate": -9000.0, "se": 3000.0, "ci": [-15000.0, -3000.0], "ci_level": 0.9,
                     "method": "pyfixest"}}
    rows = [calibrate.roas_rows({**r, **lift, "revision": 1}, None) for r in (after, rec)]
    assert rows[0] == rows[1]


def test_a_skipped_aa_is_recorded_as_skipped(monkeypatch, tmp_path):
    from rapid_mmm import server
    folder = _workspace_with_test(tmp_path, monkeypatch, ["g01", "g02"])
    out = server.analyze_experiment("c-tv-test", aa="skipped")
    assert out["aa_check"]["status"] == "skipped"
    # The planned dates follow the A/A weeks: a skip says how to read an earlier start.
    assert "read it with its own start_date and end_date" in out["aa_check"]["note"]
    assert registry.get(folder, "c-tv-test")["aa_check"] == out["aa_check"]


def test_an_aa_read_is_always_saved_and_only_before_a_result(monkeypatch, tmp_path):
    from rapid_mmm import server
    from rapid_mmm.errors import UserValueError
    folder = _workspace_with_test(tmp_path, monkeypatch, ["g01", "g02"])
    with pytest.raises(UserValueError, match="register=False"):
        server.analyze_experiment("c-tv-test", aa="skipped", register=False)
    rec = registry.get(folder, "c-tv-test")
    registry.register(folder, {**{k: v for k, v in rec.items() if k not in ("revision", "history",
                                                                           "registered_at")},
                               "lift": {"estimate": -1.0, "se": 1.0, "ci": [-2.0, 0.0],
                                        "ci_level": 0.9, "method": "pyfixest"}})
    with pytest.raises(UserValueError, match="already has a result"):
        server.analyze_experiment("c-tv-test", aa="skipped")
    assert "aa_check" not in registry.get(folder, "c-tv-test")


def test_a_later_result_keeps_the_aa_check():
    rec = {"id": "t", "design_type": "go_dark", "channel": "tv", "start_date": "2026-07-06",
           "end_date": "2026-08-24", "weeks": 8, "geos": {"treatment": ["a"], "control": ["b"]},
           "spend": {"x": {"a": 1.0}, "delta_x": {"a": -1.0}}, "aa_check": {"status": "skipped"}}
    res = {"methods": {"pyfixest": {"method": "pyfixest", "estimate": -1.0, "se": 1.0,
                                    "ci": [-2.0, 0.0], "ci_level": 0.9, "weeks": 8}},
           "verdict": "agree", "summary": ""}
    new = analysis.build_record(rec, res, exp_id="t", start_date=rec["start_date"],
                                end_date=rec["end_date"])
    assert new["aa_check"] == {"status": "skipped"}


def test_only_the_experiment_modules_read_the_aa_check():
    """Grades and calibration never use it: no other module names it."""
    src = Path(design.__file__).resolve().parent
    import re
    word = re.compile(r"\baa_check\b")
    readers = sorted(p.name for p in src.rglob("*.py") if word.search(p.read_text(encoding="utf-8")))
    assert readers == ["analysis.py", "design.py", "server.py"]
