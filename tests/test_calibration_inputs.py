"""What calibration takes from a registry record, and what it says when a
part is missing (v0.12).

- A record with no structural spread (``structural_sd``) still calibrates,
  on its method's standard error alone, and the calibration record says so
  for every engine and every route.
- Meridian's converted prior draws the measured lift with the same
  sqrt(se^2 + tau^2) every other route uses.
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
