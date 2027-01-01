"""What calibration takes from a registry record, and what it says when a
part is missing (v0.12).

- A record with no structural spread (``structural_sd``) still calibrates,
  on its method's standard error alone, and the calibration record says so
  for every engine and every route.
- Meridian's converted prior draws the measured lift with the same
  sqrt(se^2 + tau^2) every other route uses.
- A national PyMC-Marketing model's lift row sits at the channel's
  national weekly spend before the test, read from the fit's own data;
  when that can't be read, the row keeps the treated regions' spend and
  the record says so.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import pytest

from rapid_mmm import calibrate, registry
from test_calibrate import _pull, workspace  # noqa: F401  (the fixture)
from test_registry import GEOS_C, GEOS_T, factorial, go_dark


def _without_spread(rec: dict) -> dict:
    key = "interaction" if rec["design_type"] == "factorial" else "lift"
    est = {k: v for k, v in rec[key].items() if k != "structural_sd"}
    return {**rec, key: est, "revision": 1}


def _spread_notes(notes) -> list[str]:
    return [n for n in notes if "structural spread" in n]


# ------------------------------------------------- no structural spread

@pytest.mark.parametrize("engine", ["pymc", "hb", "robyn"])
def test_a_record_with_no_structural_spread_calibrates_with_a_note(engine):
    rec = _without_spread(go_dark())
    geos = GEOS_T + GEOS_C if engine != "robyn" else None
    cal = registry.calibration_for(engine, [rec], ["tv"], geos=geos)
    assert cal["used"] == [{"id": "c-tv-go-dark", "revision": 1}]
    # It still calibrates, on the method's se alone ...
    assert sum(t["sigma"] ** 2 for t in cal["tests"]) == pytest.approx((16000 / 8) ** 2)
    # ... and says so, naming the test and the field.
    (note,) = _spread_notes(cal["notes"])
    assert "c-tv-go-dark (revision 1)" in note and "structural_sd" in note
    assert "standard error alone" in note


def test_a_record_with_structural_spread_gets_no_such_note():
    rec = dict(go_dark(), revision=1)
    cal = registry.calibration_for("hb", [rec], ["tv"], geos=GEOS_T + GEOS_C)
    assert cal["used"] and not _spread_notes(cal["notes"])


def test_a_structural_spread_of_zero_is_recorded_so_it_gets_no_note():
    rec = dict(go_dark(), revision=1)
    rec["lift"] = {**rec["lift"], "structural_sd": 0.0}
    cal = registry.calibration_for("hb", [rec], ["tv"], geos=GEOS_T + GEOS_C)
    assert cal["used"] and not _spread_notes(cal["notes"])


def test_the_note_covers_the_other_routes_too():
    rec = _without_spread(go_dark())
    geos = GEOS_T + GEOS_C
    plain = registry.calibration_for("meridian", [rec], ["tv"], geos=geos, meridian_plain=True)
    in_model = registry.calibration_for("hb", [rec], ["tv"], geos=geos, experiment_likelihood=True)
    syn = registry.calibration_for("hb", [_without_spread(factorial())], ["tv", "search"], geos=geos)
    for cal in (plain, in_model, syn):
        assert cal["used"] and len(_spread_notes(cal["notes"])) == 1
    assert "c-tv-search-factorial" in _spread_notes(syn["notes"])[0]


def test_a_record_that_isnt_used_gets_no_spread_note():
    rec = _without_spread(go_dark())
    # Meridian refuses a go-dark as an ROI prior: nothing calibrates on it.
    cal = registry.calibration_for("meridian", [rec], ["tv"], geos=GEOS_T + GEOS_C)
    assert not cal["used"] and not _spread_notes(cal["notes"])


def test_the_fits_calibration_record_carries_the_note(workspace):  # noqa: F811
    folder = workspace / "experiments"
    rec = registry.get(folder, "c-tv-go-dark")
    rec["lift"].pop("structural_sd")
    (folder / "c-tv-go-dark.json").write_text(json.dumps(rec), encoding="utf-8", newline="\n")
    for kw in ({}, {"calibration_mode": "roas"}):
        cfg, record = _pull("pymc", workspace, **kw)
        assert record["used"]
        assert len(_spread_notes(record["notes"])) == 1, kw
    cfg, record = _pull("pymc", workspace)
    assert sum(t["sigma"] ** 2 for t in cfg["calibration"]) == pytest.approx((16000 / 8) ** 2)
    assert "c-tv-go-dark (rev 1)" in calibrate.describe(record)


# ------------------------------- the converted prior and structural spread

np = pytest.importorskip("numpy")
ROOT = Path(__file__).resolve().parents[1]
BE = ROOT / "data" / "business_e"


def _planted(se, tau=None):
    lift = {"estimate": -1000.0, "se": se}
    if tau is not None:
        lift["structural_sd"] = tau
    return {"id": "planted", "revision": 1, "channel": "tv", "design_type": "go_dark",
            "weeks": 8, "measured_weeks": 10, "lift": lift}


def _convert(record, family):
    from rapid_mmm import converted_prior as cp

    roi = np.random.default_rng(1).lognormal(np.log(3.0), 0.2, 400)
    return cp.convert(record, np.full(roi.size, -1000.0), roi, family=family)


@pytest.mark.parametrize("family", ["lognormal_median", "lognormal", "truncated_normal"])
def test_the_converted_prior_draws_the_lift_with_the_calibration_se(family):
    """se 300 with structural spread 400 is a lift known to 500: the prior
    is the one a record with se 500 gets (same seed, so the same draws),
    and its ratio is spread wider than se 300 alone gives."""
    both = _convert(_planted(300.0, 400.0), family)
    as_500 = _convert(_planted(500.0), family)
    alone = _convert(_planted(300.0), family)
    assert both["prior"] == as_500["prior"] and both["ratio"] == as_500["ratio"]
    lo, _, hi = both["ratio"]["q05_q50_q95"]
    lo0, _, hi0 = alone["ratio"]["q05_q50_q95"]
    assert hi - lo > 1.5 * (hi0 - lo0)


def test_the_converted_record_states_each_part_of_the_uncertainty():
    got = _convert(_planted(30.0, 40.0), "lognormal_median")["measured"]
    assert (got["se"], got["structural_sd"], got["calibration_se"]) == (30.0, 40.0, 50.0)


def test_without_structural_spread_the_converted_prior_is_unchanged():
    """The method's se alone, bit for bit as before (business E's committed
    export has no structural spread), and no field that claims one."""
    from rapid_mmm import converted_prior as cp

    roi = np.random.default_rng(1).lognormal(np.log(3.0), 0.2, 400)
    got = cp.convert(_planted(30.0), np.full(roi.size, -1000.0), roi, family="lognormal", seed=7)
    measured = np.random.default_rng(7).normal(-1000.0, 30.0, roi.size)
    lv = np.log(roi * (measured / -1000.0))
    assert got["prior"]["mu"] == round(float(lv.mean()), 6)
    assert got["prior"]["sigma"] == round(float(lv.std(ddof=1)), 6)
    assert got["measured"] == {"estimate": -1000.0, "se": 30.0, "weeks": 10}
    # A recorded spread of 0 gives the same numbers, and says it is recorded.
    zero = cp.convert(_planted(30.0, 0.0), np.full(roi.size, -1000.0), roi, family="lognormal", seed=7)
    assert zero["prior"] == got["prior"]
    assert zero["measured"]["structural_sd"] == 0.0 and zero["measured"]["calibration_se"] == 30.0


def _pull_e(reg):
    path = BE / "configs" / "meridian_calibrated.json"
    cfg = json.loads(path.read_text(encoding="utf-8"))
    cfg["csv_path"] = str(ROOT / cfg["csv_path"])
    cfg["meridian_fit"] = str(ROOT / cfg["meridian_fit"])
    return calibrate.pull_for_fit("meridian", cfg, path, reg.parent / "out",
                                  env={"MMM_EXPERIMENTS": str(reg)})


def test_business_es_converted_pull_uses_a_records_structural_spread(tmp_path):
    """E's TV go-dark as registered (no structural spread: a note, the same
    prior as before), then with one half the size of its se: a wider prior.
    (One the size of its se is refused: the ratio is then positive on 88%
    of draws, under the 90% the converted prior needs.)"""
    _, before = _pull_e(BE / "experiments")
    (note,) = _spread_notes(before["notes"])
    assert "e-tv-go-dark-atlantic" in note
    reg = tmp_path / "experiments"
    reg.mkdir()
    rec = json.loads((BE / "experiments" / "e-tv-go-dark-atlantic.json").read_text(encoding="utf-8"))
    se = float(rec["lift"]["se"])
    rec["lift"] = dict(rec["lift"], structural_sd=se / 2)
    registry.register(reg, {k: v for k, v in rec.items() if k not in ("revision", "history")})
    _, after = _pull_e(reg)
    assert not _spread_notes(after["notes"])
    (c0,), (c1,) = before["converted"], after["converted"]
    assert c1["measured"]["calibration_se"] == pytest.approx(se * math.sqrt(1.25))
    assert c1["prior"]["sigma"] > c0["prior"]["sigma"]
    assert c1["prior"]["mu"] == pytest.approx(c0["prior"]["mu"], abs=0.1)


def test_converted_prior_names_missing_channel_without_changing_the_prior(tmp_path):
    reg = tmp_path / "experiments"
    original = json.loads((BE / "experiments" / "e-tv-go-dark-atlantic.json").read_text(encoding="utf-8"))
    original = {k: v for k, v in original.items() if k not in ("revision", "history")}
    registry.register(reg, original)
    before, rec_before = _pull_e(reg)
    registry.register(reg, {**original, "id": "renamed-channel", "channel": "old_tv"})
    after, rec_after = _pull_e(reg)
    assert before["roi_priors"] == after["roi_priors"]
    assert rec_before["used"] == rec_after["used"]
    (note,) = [n for n in rec_after["notes"] if "renamed-channel" in n]
    assert "old_tv; not used." in note and "register the test again" in note


def test_a_spread_wide_enough_to_lose_the_sign_is_refused_by_the_routes_own_gate(tmp_path):
    """The gate (ratio positive on 90% of draws) is applied to the widened
    draws: with a spread the size of its se, E's TV go-dark is positive on
    fewer, and nothing is converted."""
    reg = tmp_path / "experiments"
    reg.mkdir()
    rec = json.loads((BE / "experiments" / "e-tv-go-dark-atlantic.json").read_text(encoding="utf-8"))
    rec["lift"] = dict(rec["lift"], structural_sd=float(rec["lift"]["se"]))
    registry.register(reg, {k: v for k, v in rec.items() if k not in ("revision", "history")})
    with pytest.raises(ValueError, match=r"positive on 8\d% of draws \(needs 90%\)"):
        _pull_e(reg)


@pytest.mark.parametrize("tau", [float("nan"), -40.0, "wide", float("inf")])
def test_a_spread_that_isnt_a_number_of_zero_or_more_is_refused(tau):
    """Registration checks the field; a record file edited afterwards is
    read as it is, and a negative spread would widen like a positive one."""
    from rapid_mmm.errors import UserValueError

    with pytest.raises(UserValueError, match="structural_sd"):
        _convert(_planted(30.0, tau), "lognormal_median")


# --------------------------- a national model's lift row: national spend

def _national_csv(path, weekly, *, bom=False, header=("week", "revenue", "tv_spend", "search_spend")):
    """One row per week from 2025-12-29; ``weekly`` is {week index: the tv
    cell(s)}, default 40000."""
    import datetime

    first = datetime.date(2025, 12, 29)
    lines = [",".join(header)]
    for k in range(52):
        tv = weekly.get(k, 40000)
        cells = list(tv) if isinstance(tv, (list, tuple)) else [tv]
        lines.append(",".join([(first + datetime.timedelta(weeks=k)).isoformat(), "1000",
                               *map(str, cells), "50"]))
    path.write_bytes((b"\xef\xbb\xbf" if bom else b"") + ("\n".join(lines) + "\n").encode("utf-8"))


def _national_pull(tmp_path, weekly=None, *, engine="pymc", bom=False, columns=None, header=None,
                   **cfg):
    """A national model (no geo column) pulling the TV go-dark, which starts
    2026-07-06 (week 27 of the file) and removes 10,000 a week."""
    kw = {"header": header} if header else {}
    _national_csv(tmp_path / "data.csv", weekly or {}, bom=bom, **kw)
    folder = tmp_path / "experiments"
    if not folder.exists():
        registry.register(folder, go_dark(), now="2026-12-08T10:00:00Z")
    (tmp_path / "out").mkdir(exist_ok=True)
    base = {"csv_path": str(tmp_path / "data.csv"), "date_column": "week",
            "channel_columns": columns or {"tv_spend": "tv", "search_spend": "search"}, **cfg}
    (tmp_path / "cfg.json").write_text(json.dumps(base), encoding="utf-8")
    return calibrate.pull_for_fit(engine, base, tmp_path / "cfg.json", tmp_path / "out", env={})


def _national_notes(notes):
    return [n for n in notes if "national weekly spend" in n]


def test_a_national_models_lift_row_sits_at_national_spend(tmp_path):
    # In the test weeks the data holds the spend with the change (30,000).
    cfg, rec = _national_pull(tmp_path, {k: 30000 for k in range(27, 35)})
    (row,) = cfg["calibration"]
    assert "geo" not in row
    assert row["x"] == 40000 and row["delta_x"] == -10000   # before: the treated regions' 10,000
    assert row["delta_y"] == pytest.approx(-96000 / 8)
    (note,) = _national_notes(rec["notes"])
    assert "c-tv-go-dark" in note and "40,000" in note


@pytest.mark.parametrize("mode", ["lift", "roas"])
def test_a_fit_names_a_missing_channel_once_when_matching_twice(tmp_path, mode):
    folder = tmp_path / "experiments"
    registry.register(folder, go_dark(), now="2026-12-08T10:00:00Z")
    registry.register(folder, go_dark(id="renamed-channel", channel="old_tv"),
                      now="2026-12-08T10:00:00Z")
    cfg, rec = _national_pull(tmp_path, {k: 30000 for k in range(27, 35)}, calibration_mode=mode)
    assert rec["used"] == [{"id": "c-tv-go-dark", "revision": 1}]
    assert cfg["calibration" if mode == "lift" else "roas_calibration"]
    (note,) = [n for n in rec["notes"] if "renamed-channel" in n]
    assert "old_tv; not used." in note and "register the test again" in note


def test_national_spend_is_the_last_13_on_air_weeks_before_the_test(tmp_path):
    """Weeks 0-9 at 20,000, then 40,000 with four weeks off air; the test
    starts at week 27. The 13 on-air weeks before it are 10-26 less the
    four dark ones: all at 40,000. Test weeks and later ones don't count."""
    weekly = {**{k: 20000 for k in range(10)}, **{k: 0 for k in (12, 15, 20, 24)},
              **{k: 90000 for k in range(27, 52)}}
    cfg, _ = _national_pull(tmp_path, weekly)
    assert cfg["calibration"][0]["x"] == 40000
    # One more dark week reaches back to a 20,000 week: (12 x 40,000 + 20,000) / 13.
    cfg, _ = _national_pull(tmp_path, {**weekly, 26: 0})
    assert cfg["calibration"][0]["x"] == pytest.approx((12 * 40000 + 20000) / 13)


def test_running_out_of_on_air_weeks_is_said_plainly(tmp_path):
    """The walk back stops at the start of the data. Off air in weeks 0-21,
    the channel has only 5 on-air weeks before the test (22-26): the level
    is their average, and the calibration record says it used 5 of 13."""
    cfg, rec = _national_pull(tmp_path, {k: 0 for k in range(22)})
    assert cfg["calibration"][0]["x"] == 40000
    (short,) = [n for n in rec["notes"] if "on-air weeks" in n]
    assert "c-tv-go-dark" in short and "only 5 on-air weeks" in short and "13" in short
    # With 13 or more there is no such note.
    (tmp_path / "full").mkdir()
    _, rec = _national_pull(tmp_path / "full")
    assert not [n for n in rec["notes"] if "on-air weeks" in n]


def test_a_file_with_a_byte_order_mark_is_read(tmp_path):
    cfg, _ = _national_pull(tmp_path, bom=True)
    assert cfg["calibration"][0]["x"] == 40000


def test_a_weeks_rows_are_added(tmp_path):
    """Two rows for every week (25,000 and 15,000) are one week of 40,000."""
    from rapid_mmm.calibrate import national_weekly_spend

    lines = ["week,tv_spend"]
    for k in range(20):
        d = f"2026-01-{k + 1:02d}"
        lines += [f"{d},25000", f"{d},15000"]
    (tmp_path / "d.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")
    assert national_weekly_spend(tmp_path / "d.csv", "week", ["tv_spend"], "2026-02-01") == 40000


def _not_used(cfg, rec):
    """The test was left out: no row, not listed as used, one note."""
    assert cfg.get("calibration") == [] and rec["used"] == []
    (note,) = _national_notes(rec["notes"])
    assert "isn't known" in note and "isn't used" in note and "10,000" in note
    return note


def test_an_empty_value_in_the_weeks_used_leaves_the_test_out_and_says_why(tmp_path):
    note = _not_used(*_national_pull(tmp_path, {20: ""}))
    assert "tv_spend has an empty value on 2026-05-18 (row 22)" in note


def test_an_unreadable_value_outside_the_weeks_used_changes_nothing(tmp_path):
    """Week 2 is older than the 13 on-air weeks used, and weeks from the
    test's start on aren't read at all."""
    cfg, rec = _national_pull(tmp_path, {2: "", 30: "n/a", 45: ""})
    assert cfg["calibration"][0]["x"] == 40000 and rec["used"]


def test_national_spend_below_the_treated_regions_leaves_the_test_out(tmp_path):
    note = _not_used(*_national_pull(tmp_path, {k: 8000 for k in range(52)}))
    assert "8,000" in note
    # Equal to the treated regions' spend is a nation with nothing else: used.
    cfg, _ = _national_pull(tmp_path, {k: 10000 for k in range(52)})
    assert cfg["calibration"][0]["x"] == 10000


def test_no_week_before_the_test_leaves_the_test_out(tmp_path):
    folder = tmp_path / "experiments"
    registry.register(folder, go_dark(start_date="2025-12-29", end_date="2026-02-16"))
    assert "no week before" in _not_used(*_national_pull(tmp_path))


def test_a_fit_that_asks_for_calibration_stops_when_the_level_cant_be_read(tmp_path):
    """Leaving the test out isn't silent: a config that asks for calibration
    stops with the reason, and allow_uncalibrated is the way past."""
    with pytest.raises(ValueError, match="tv_spend has an empty value on 2026-05-18"):
        _national_pull(tmp_path, {20: ""}, experiments="auto")
    cfg, rec = _national_pull(tmp_path, {20: ""}, experiments="auto", allow_uncalibrated=True)
    assert rec["used"] == [] and not cfg.get("calibration")


@pytest.mark.parametrize("kw, key", [
    ({"calibration_mode": "roas"}, "roas_calibration"),
    ({"calibration_method": "experiment_likelihood"}, "experiment_calibration"),
])
def test_routes_that_dont_use_the_rows_x_arent_touched_on_a_national_model(tmp_path, kw, key):
    """ROAS rows and the in-model experiment have no x: an unreadable
    national figure neither drops the test nor adds a note."""
    cfg, rec = _national_pull(tmp_path, {20: ""}, **kw)
    assert rec["used"] and cfg[key] and not cfg.get("calibration")
    assert not _national_notes(rec["notes"])


def test_a_row_the_config_supplies_itself_is_left_alone(tmp_path):
    own = [{"channel": "tv", "x": 123, "delta_x": -1, "delta_y": -1, "sigma": 1,
            "experiment": "c-tv-go-dark"}]
    cfg, rec = _national_pull(tmp_path, {20: ""}, calibration=own)
    assert cfg["calibration"] == own          # no registry row beside it
    assert not _national_notes(rec["notes"])  # and no claim about an x the fit doesn't use


def test_a_geo_model_and_the_other_routes_are_untouched(workspace):  # noqa: F811
    cfg, rec = _pull("pymc", workspace)   # a geo model: one row per treated geo
    assert {r["x"] for r in cfg["calibration"]} == {4000, 3000, 2000, 1000}
    assert not _national_notes(rec["notes"])
    for engine, kw in (("robyn", {}), ("hb", {}), ("pymc", {"calibration_mode": "roas"})):
        _, rec = _pull(engine, workspace, **kw)
        assert not _national_notes(rec["notes"]), engine


def test_a_national_row_without_national_spend_is_never_silent():
    """Straight from the registry, with nothing to read national spend from."""
    rec = dict(go_dark(), revision=1)
    cal = registry.calibration_for("pymc", [rec], ["tv"])
    assert cal["tests"][0]["x"] == 10000
    (note,) = _national_notes(cal["notes"])
    assert "isn't known" in note
    given = registry.calibration_for("pymc", [rec], ["tv"], national_x={"tv": 50000})
    assert given["tests"][0]["x"] == 50000 and "50,000" in _national_notes(given["notes"])[0]


# ------------------------------- the converted prior reads a file with a mark

def test_region_history_reads_a_csv_that_starts_with_a_byte_order_mark(tmp_path):
    """Excel's "CSV UTF-8" starts with U+FEFF. Read as plain utf-8 the mark
    lands in the first column's name, so the date column wasn't found."""
    from rapid_mmm import converted_prior as cp

    text = ("date,geo,tv_spend\n2026-01-05,a,100\n2026-01-05,b,300\n"
            "2026-01-12,a,0\n2026-01-12,b,300\n")
    plain, marked = tmp_path / "plain.csv", tmp_path / "marked.csv"
    plain.write_bytes(text.encode("utf-8"))
    marked.write_bytes(b"\xef\xbb\xbf" + text.encode("utf-8"))
    want = {"share": 100 / 700, "weeks_on": 1, "mean_on_week": 100.0}
    assert cp.region_history(plain, "tv", ["a"]) == pytest.approx(want)
    assert cp.region_history(marked, "tv", ["a"]) == pytest.approx(want)


# ------------------- a registered placebo readout that fails its own checks

def _placebo_record(placebo, *, method="placebo_did", stored=None, **over):
    """A registered one-geo test whose analysis holds a placebo readout
    (as records written before 0.12 can: nothing read its checks then).
    ``placebo`` are the readout's counts; ``stored`` is a whole result to
    store as it is."""
    from test_placebo_checks import result

    res = stored if stored is not None else result(**placebo)
    other = {"method": "causalpy", "estimate": -160000.0, "se": 110000.0,
             "ci": [-340000.0, 20000.0], "ci_level": 0.9, "weeks": 8}
    rec = go_dark(analysis={"verdict": "agree", "summary": "the two methods agree",
                            "methods": {"placebo_did": res, "causalpy": other}}, **over)
    rec["lift"] = {**rec["lift"], "method": method}
    return dict(rec, revision=1)


def _placebo_notes(notes):
    return [n for n in notes if "placebo readout" in n]


def test_a_registered_placebo_readout_that_passes_is_used():
    found, notes = registry.matching([_placebo_record({})], ["tv"], None)
    assert len(found) == 1 and not _placebo_notes(notes)


@pytest.mark.parametrize("placebo, says", [
    ({"effective": 12}, "12 effective placebos"),
    ({"excluded": 9, "allowed": 6}, "9 of 40 held-out placebos"),
])
def test_a_registered_placebo_readout_that_fails_a_check_isnt_used(placebo, says):
    found, notes = registry.matching([_placebo_record(placebo)], ["tv"], None)
    assert not found
    (note,) = _placebo_notes(notes)
    assert "c-tv-go-dark (revision 1)" in note and says in note
    assert "isn't used for calibration" in note


@pytest.mark.parametrize("drop", ["false_positive_check", "placebos"])
def test_a_registered_placebo_readout_without_a_check_isnt_used(drop):
    from test_placebo_checks import result

    res = result()
    del res[drop]
    found, notes = registry.matching([_placebo_record({}, stored=res)], ["tv"], None)
    assert not found and "isn't recorded" in _placebo_notes(notes)[0]


def test_the_other_methods_estimate_doesnt_carry_a_failed_placebo_readout_in():
    """Under differ_in_certainty the registered estimate can be CausalPy's;
    the placebo readout is still one of the two methods it rests on."""
    rec = _placebo_record({"effective": 12}, method="causalpy")
    found, notes = registry.matching([rec], ["tv"], None)
    assert not found and len(_placebo_notes(notes)) == 1


def test_a_record_entered_by_hand_is_still_a_manual_decision():
    """The way past the screen is a record without the analysis block, and
    the note says so; a note in the record alone doesn't lift it."""
    failing = _placebo_record({"effective": 12}, notes="used anyway: the only test we have")
    found, notes = registry.matching([failing], ["tv"], None)
    assert not found and "without the analysis block" in _placebo_notes(notes)[0]
    by_hand = {k: v for k, v in failing.items() if k != "analysis"}
    found, notes = registry.matching([by_hand], ["tv"], None)
    assert len(found) == 1 and notes == []


@pytest.mark.parametrize("engine, kw", [
    ("pymc", {}), ("hb", {}), ("robyn", {}), ("meridian", {"meridian_plain": True}),
    ("hb", {"experiment_likelihood": True}), ("pymc", {"experiment_likelihood": True}),
])
def test_no_engine_calibrates_on_a_failed_placebo_readout(engine, kw):
    rec = _placebo_record({"effective": 12})
    geos = None if engine == "robyn" else GEOS_T + GEOS_C
    cal = registry.calibration_for(engine, [rec], ["tv"], geos=geos, **kw)
    assert cal["tests"] == [] and cal["used"] == []
    assert len(_placebo_notes(cal["notes"])) == 1


def test_a_stored_record_is_screened_and_a_fit_that_asks_for_it_stops(tmp_path):
    """Through the registry's own files (the checks survive the round
    trip), then through a fit's pull: a config that asks for calibration
    stops, with the reason, and never fits uncalibrated in silence."""
    _national_csv(tmp_path / "data.csv", {})
    folder = tmp_path / "experiments"
    rec = {k: v for k, v in _placebo_record({"effective": 12}).items() if k != "revision"}
    registry.register(folder, rec, now="2026-12-01T10:00:00Z")
    stored = registry.load_all(folder)
    assert stored[0]["analysis"]["methods"]["placebo_did"]["placebos"]["effective"] == 12
    assert registry.matching(stored, ["tv"], None)[0] == []
    (tmp_path / "out").mkdir()
    cfg = {"csv_path": str(tmp_path / "data.csv"), "date_column": "week",
           "channel_columns": {"tv_spend": "tv"}, "experiments": "auto"}
    (tmp_path / "cfg.json").write_text(json.dumps(cfg), encoding="utf-8")
    with pytest.raises(ValueError, match="12 effective placebos"):
        calibrate.pull_for_fit("robyn", cfg, tmp_path / "cfg.json", tmp_path / "out", env={})
    _, record = calibrate.pull_for_fit("robyn", dict(cfg, allow_uncalibrated=True),
                                       tmp_path / "cfg.json", tmp_path / "out", env={})
    assert record["used"] == [] and len(_placebo_notes(record["notes"])) == 1


def test_the_not_registered_note_says_when_the_earlier_revision_is_out_too():
    """A new analysis that isn't registered names what stays in force: an
    earlier revision that passes is still used; one whose own placebo
    readout fails isn't."""
    from rapid_mmm import analysis

    passing = analysis.earlier_result_note(_placebo_record({}))
    assert "calibration still uses it" in passing
    failing = analysis.earlier_result_note(_placebo_record({"effective": 12}))
    assert "calibration doesn't use it either" in failing and "still uses" not in failing
