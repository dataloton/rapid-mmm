"""An early-read warning: a test read over fewer weeks than it was
designed for says so, with what the shorter length costs (0.12.1 item 3b,
docs/design/aa_checks.md, part 3)."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from rapid_mmm import analysis, registry  # noqa: E402
from test_experiments import _res, _workspace_with_test  # noqa: E402

GEOS = {"treatment": ["g01", "g02"], "control": ["g05", "g06"]}


def design(weeks=6, cooldown=2, assurance=0.8):
    """What design_experiment returns, as far as a planned record reads it."""
    return {"design_type": "go_dark", "channel": "tv", "weeks": weeks, "cooldown_weeks": cooldown,
            "measured_weeks": weeks + cooldown, "start_after": "2026-06-29", "geos": GEOS,
            "spend": {"x": {g: 1000.0 for g in GEOS["treatment"]},
                      "delta_x": {g: -1000.0 for g in GEOS["treatment"]}},
            "rope": 5000.0, "decision_threshold": 0.95, "verdict": "reliable",
            "reliability": {"operating_characteristics": {"assurance": assurance, "false_positive_rate": 0.03},
                            "null_model": {"tau": {"mean": 900.0}}, "estimator": "did"}}


def read(weeks):
    return {"methods": {"pyfixest": {**_res("pyfixest", -9000, -15000, -3000), "weeks": weeks}},
            "verdict": "agree", "summary": "The methods agree."}


def test_a_planned_record_keeps_the_weeks_it_was_designed_for():
    rec = analysis.plan_record(design(), exp_id="t")
    assert (rec["design"]["weeks"], rec["design"]["measured_weeks"]) == (6, 8)


def test_a_read_over_fewer_weeks_than_designed_warns_with_both_numbers():
    rec = analysis.plan_record(design(), exp_id="t")
    early = analysis.early_read(rec, read(5))
    assert (early["weeks_read"], early["weeks_designed"], early["assurance_designed"]) == (5, 8, 0.8)
    assert early["note"] == (
        "Early read: this test was read over 5 of its 8 designed weeks. The design's 80% chance "
        "of a clear answer was worked out for 8 weeks and doesn't apply to a 5-week read. Over "
        "these 5 weeks the read's 90% interval is \u221215,000 to \u22123,000. Fewer weeks also "
        "show less of any carryover. Read this as an early readout, not the test's result.")


def test_a_read_over_the_designed_weeks_doesnt_warn():
    rec = analysis.plan_record(design(), exp_id="t")
    assert analysis.early_read(rec, read(8)) is None
    assert analysis.early_read(rec, {"methods": {}}) is None


def test_a_record_that_ran_shorter_than_its_design_warns_on_its_own_weeks():
    """The test was stopped early and its record says 4 + 2 weeks; the data
    covers those, but the design was for 8."""
    rec = analysis.plan_record(design(), exp_id="t")
    import datetime
    end = (datetime.date.fromisoformat(rec["start_date"]) + datetime.timedelta(weeks=5)).isoformat()
    rec = {**rec, "weeks": 4, "measured_weeks": 6, "end_date": end}
    assert analysis.planned_weeks(rec) == 6
    early = analysis.early_read(rec, read(6))
    assert early["note"].startswith("Early read: this test ran 6 of its 8 designed weeks.")


def test_a_hand_entered_record_gives_the_weeks_only():
    """No design behind it: the weeks it should cover, never an assurance."""
    rec = {"id": "h", "design_type": "go_dark", "channel": "tv", "start_date": "2026-07-06",
           "end_date": "2026-08-24", "weeks": 8, "geos": GEOS}
    early = analysis.early_read(rec, read(5))
    assert early["assurance_designed"] is None
    assert early["note"] == ("Early read: this test was read over 5 of its 8 planned weeks. Over "
                             "these 5 weeks the read's 90% interval is \u221215,000 to \u22123,000. "
                             "Fewer weeks also show less of any carryover. Read this as an early "
                             "readout, not the test's result.")


def test_a_hand_entered_record_with_a_cooldown_keeps_its_window_after_a_revision():
    """6 test weeks and 2 of cool-down, its dates over 8 weeks: a revision
    writes no design block, so a 7-week read still counts against 8."""
    rec = {"id": "h", "design_type": "go_dark", "channel": "tv", "start_date": "2026-07-06",
           "end_date": "2026-08-24", "weeks": 6, "cooldown_weeks": 2, "geos": GEOS,
           "spend": {"x": {g: 1.0 for g in GEOS["treatment"]},
                     "delta_x": {g: -1.0 for g in GEOS["treatment"]}}}
    rev = analysis.build_record(rec, read(8), exp_id="h", start_date=rec["start_date"],
                                end_date=rec["end_date"])
    assert "weeks" not in rev["design"]
    early = analysis.early_read(rev, read(7))
    assert (early["weeks_read"], early["weeks_designed"]) == (7, 8)
    assert "7 of its 8 planned weeks" in early["note"]


def test_a_registered_early_read_keeps_its_warning():
    """Stopped early: the record covers its own weeks, so it is registered,
    and the warning goes on the revision."""
    rec = analysis.plan_record(design(), exp_id="t")
    import datetime
    end = (datetime.date.fromisoformat(rec["start_date"]) + datetime.timedelta(weeks=5)).isoformat()
    rec = {**rec, "weeks": 4, "measured_weeks": 6, "end_date": end}
    res = {**read(6), "early_read": analysis.early_read(rec, read(6))}
    rev = analysis.build_record(rec, res, exp_id="t", start_date=rec["start_date"], end_date=end)
    assert rev["early_read"]["weeks_designed"] == 8


def test_the_designed_weeks_survive_a_new_revision():
    rec = analysis.plan_record(design(), exp_id="t")
    rev = analysis.build_record(rec, read(8), exp_id="t", start_date=rec["start_date"],
                                end_date=rec["end_date"])
    assert (rev["design"]["weeks"], rev["design"]["measured_weeks"]) == (6, 8)


def test_the_tool_puts_the_warning_first(monkeypatch, tmp_path):
    from rapid_mmm import server
    folder = _workspace_with_test(tmp_path, monkeypatch, ["g01", "g02"])
    rec = registry.get(folder, "c-tv-test")
    rec["design"] = {"weeks": 8, "measured_weeks": 8}
    registry.register(folder, rec)

    def fake(method, spec, env=None):
        return {**_res(method, -170000, -330000, -10000), "weeks": 5}
    monkeypatch.setattr(analysis, "run_method", fake)
    out = server.analyze_experiment("c-tv-test")
    assert out["early_read"]["weeks_read"] == 5
    assert out["summary"].startswith("Early read: this test was read over 5 of its 8 designed weeks.")
    assert out["registered"] is None          # still a readout (window_note), as before
