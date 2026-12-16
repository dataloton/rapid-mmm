"""The placebo readout's own checks are read (v0.12).

``placebo_did.analyse`` writes a false positive check and, under 20
effective placebos, a warning. Nothing read either: a readout that failed
its own check was registered like any other and calibrated on. Now a
failed check, too few placebos, or a readout with no check at all is a
readout, not a record: it is returned with the reason and not registered.
"""
import csv
import datetime
import json
import math
import random

import pytest

from rapid_mmm import analysis, placebo_did, registry

GEOS = ["g1", "g2", "g3", "g4"]
LEVEL = {"g1": 1000.0, "g2": 1500.0, "g3": 800.0, "g4": 1200.0}


def panel(tmp_path, weeks, seed=1):
    dates = [(datetime.date(2024, 1, 1) + datetime.timedelta(weeks=t)).isoformat()
             for t in range(weeks)]
    rng = random.Random(seed)
    path = tmp_path / "weekly.csv"
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["date", "geo", "revenue"])
        for t, d in enumerate(dates):
            season = 1 + 0.15 * math.sin(2 * math.pi * t / 52)
            for g in GEOS:
                w.writerow([d, g, f"{LEVEL[g] * season * (1 + rng.gauss(0, 0.02)):.4f}"])
    return path, dates


def result(effective=27, excluded=2, allowed=6, held_out=40, **over):
    """A placebo readout's result with the fields the checks read."""
    out = {"method": "placebo_did", "estimate": -170000.0, "se": 97000.0,
           "ci": [-330000.0, -10000.0], "ci_level": 0.9, "weeks": 8, "measures": "lift",
           "placebos": {"effective": effective, "total": held_out},
           "false_positive_check": {"held_out": held_out, "excluded_zero": excluded,
                                    "allowed": allowed, "passes": excluded <= allowed}}
    out.update(over)
    return out


def test_a_readout_that_passes_both_checks_has_no_problems():
    assert placebo_did.check_problems(result()) == []


def test_a_failed_false_positive_check_is_a_problem():
    probs = placebo_did.check_problems(result(excluded=9, allowed=6))
    assert len(probs) == 1
    assert "9 of 40 held-out placebos" in probs[0] and "at most 6" in probs[0]


def test_under_twenty_effective_placebos_is_a_problem():
    probs = placebo_did.check_problems(result(effective=19))
    assert len(probs) == 1 and "19 effective placebos" in probs[0]
    assert f"under the {placebo_did.MIN_EFFECTIVE}" in probs[0]
    assert placebo_did.check_problems(result(effective=20)) == []


def test_both_problems_are_both_named():
    assert len(placebo_did.check_problems(result(effective=7, excluded=5, allowed=2))) == 2


@pytest.mark.parametrize("drop", ["false_positive_check", "placebos"])
def test_a_check_that_wasnt_run_is_a_problem_not_a_pass(drop):
    r = result()
    del r[drop]
    probs = placebo_did.check_problems(r)
    assert len(probs) == 1 and "isn't recorded" in probs[0]


@pytest.mark.parametrize("passes", [None, "false", "true", 1])
def test_a_check_without_a_yes_or_no_is_a_problem(passes):
    r = result()
    r["false_positive_check"]["passes"] = passes
    probs = placebo_did.check_problems(r)
    assert len(probs) == 1 and "isn't recorded" in probs[0]


@pytest.mark.parametrize("effective", [float("nan"), "27", None, True])
def test_an_effective_count_that_isnt_a_number_is_a_problem(effective):
    probs = placebo_did.check_problems(result(effective=effective))
    assert len(probs) == 1 and "isn't recorded" in probs[0]


def test_the_checks_are_recomputed_not_taken_from_the_results_own_flag():
    """A result that calls itself complete while its counts say otherwise
    is judged on the counts."""
    res = {"methods": {"placebo_did": result(effective=12, complete=True, check_problems=[])},
           "verdict": "agree"}
    assert "12 effective placebos" in analysis.placebo_check_note(res)


def test_the_real_readout_fails_when_its_intervals_exclude_zero_too_often(tmp_path,
                                                                         monkeypatch):
    """The real readout, with the allowance set to nothing so any
    exclusion fails the check: it calls itself incomplete."""
    path, dates = panel(tmp_path, weeks=80)
    spec = {"csv": str(path), "date_column": "date", "geo_column": "geo",
            "outcome_column": "revenue", "start_date": dates[70], "end_date": dates[77],
            "pre_weeks": 26, "ci_level": 0.9, "seed": 0,
            "groups": {"treatment": ["g1"], "control": ["g2", "g3", "g4"]}}
    monkeypatch.setattr(placebo_did, "binomial_allowance", lambda n: -1)
    out = placebo_did.analyse(spec)
    assert out["false_positive_check"]["passes"] is False
    assert out["complete"] is False
    assert any("false positive check failed" in p for p in out["check_problems"])


def test_the_real_readout_on_a_short_history_isnt_complete(tmp_path):
    """44 weeks of history before an 8-week test, three untreated geos:
    under 20 effective placebos. The readout says so in its own result,
    the analysis says so in its summary, and it isn't registered."""
    path, dates = panel(tmp_path, weeks=52)
    start = 44
    spec = {"csv": str(path), "date_column": "date", "geo_column": "geo",
            "outcome_column": "revenue", "start_date": dates[start], "end_date": dates[start + 7],
            "pre_weeks": 26, "ci_level": 0.9, "seed": 0,
            "groups": {"treatment": ["g1"], "control": ["g2", "g3", "g4"]}}
    out = placebo_did.analyse(spec)
    assert out["placebos"]["effective"] < placebo_did.MIN_EFFECTIVE     # the case under test
    assert out["complete"] is False
    assert any("effective placebos" in p for p in out["check_problems"])

    real = analysis.run_method

    def causalpy_faked(method, spec, env=None):
        if method == "causalpy":
            return {"method": "causalpy", "estimate": out["estimate"], "se": out["se"],
                    "ci": list(out["ci"]), "ci_level": 0.9, "weeks": 8, "measures": "lift"}
        return real(method, spec, env)
    import unittest.mock as mock
    with mock.patch.object(analysis, "run_method", causalpy_faked):
        res = analysis.analyze({"csv": path.name}, tmp_path,
                               {"geos": spec["groups"]}, dates[start], dates[start + 7])
    assert res["verdict"] == "agree"
    assert res["readout_complete"] is False
    assert "effective placebos" in res["summary"]
    note = analysis.placebo_check_note(res)
    assert note.startswith("Not registered for calibration")
    assert "effective placebos" in note


def test_a_long_history_readout_is_complete(tmp_path):
    path, dates = panel(tmp_path, weeks=80)
    spec = {"csv": str(path), "date_column": "date", "geo_column": "geo",
            "outcome_column": "revenue", "start_date": dates[70], "end_date": dates[77],
            "pre_weeks": 26, "ci_level": 0.9, "seed": 0,
            "groups": {"treatment": ["g1"], "control": ["g2", "g3", "g4"]}}
    out = placebo_did.analyse(spec)
    assert out["placebos"]["effective"] >= placebo_did.MIN_EFFECTIVE
    assert out["false_positive_check"]["passes"]
    assert out["complete"] is True and out["check_problems"] == []
    assert "warning" not in out


def test_methods_without_the_placebo_readout_have_no_note():
    res = {"methods": {"pyfixest": {"weeks": 8}, "causalpy": {"weeks": 8}}, "verdict": "agree"}
    assert analysis.placebo_check_note(res) is None


def test_readout_complete_is_only_there_when_the_placebo_readout_ran(tmp_path, monkeypatch):
    two = {"geos": {"treatment": ["g1", "g2"], "control": ["g3", "g4"]}}

    def run(method, spec, env=None):
        return {"method": method, "estimate": -1.0, "se": 0.5, "ci": [-2.0, -0.2],
                "ci_level": 0.9, "weeks": 8, "measures": "lift"}
    monkeypatch.setattr(analysis, "run_method", run)
    res = analysis.analyze({"csv": "weekly.csv"}, tmp_path, two, "2026-07-06", "2026-08-24")
    assert set(res["methods"]) == {"pyfixest", "causalpy"}
    assert "readout_complete" not in res


def test_a_record_with_no_result_has_nothing_still_in_force():
    assert analysis.earlier_result_note({"id": "x", "revision": 1}) is None
    assert analysis.earlier_result_note({"id": "x", "lift": None}) is None


# ------------------------------------------------------ through the server

def workspace(tmp_path, monkeypatch):
    (tmp_path / "workspace.json").write_text(
        json.dumps({"geo_data": {"csv": "weekly.csv", "date_column": "date",
                                 "geo_column": "geo", "outcome_column": "revenue"}}),
        encoding="utf-8")
    monkeypatch.setenv("MMM_MODELS", f"m={tmp_path / 'model'}")
    for k in ("MMM_EXPERIMENTS", "MMM_GEO_DATA"):
        monkeypatch.delenv(k, raising=False)
    rec = {"id": "c-tv-test", "design_type": "go_dark", "channel": "tv", "outcome": "revenue",
           "start_date": "2026-07-06", "end_date": "2026-08-24", "weeks": 8,
           "geos": {"treatment": ["g01"], "control": ["g05", "g06", "g07", "g08"]},
           "source": "planned",
           "spend": {"x": {"g01": 1000.0}, "delta_x": {"g01": -1000.0}}}
    folder = tmp_path / "experiments"
    registry.register(folder, rec)
    return folder


def fake(monkeypatch, placebo_result):
    def run(method, spec, env=None):
        if method == "placebo_did":
            return placebo_result
        return {"method": "causalpy", "estimate": -170000.0, "se": 97000.0,
                "ci": [-330000.0, -10000.0], "ci_level": 0.9, "weeks": 8, "measures": "lift",
                "sampler": {"mcmc": True, "max_r_hat": 1.0, "divergences": 0, "draws": 4000,
                            "min_ess_bulk": 1000.0}, "pre_fit_r2": {"treated": 0.8}}
    monkeypatch.setattr(analysis, "run_method", run)


@pytest.mark.parametrize("bad, words", [
    (dict(excluded=9, allowed=6), "9 of 40 held-out placebos"),
    (dict(effective=12), "12 effective placebos"),
])
def test_a_readout_that_fails_its_own_check_is_not_registered(monkeypatch, tmp_path, bad, words):
    from rapid_mmm import server
    folder = workspace(tmp_path, monkeypatch)
    fake(monkeypatch, result(**bad))
    out = server.analyze_experiment("c-tv-test")
    assert out["verdict"] == "agree"          # the two methods do agree
    assert out["registered"] is None
    assert out["calibration"].startswith("Not registered for calibration")
    assert words in out["calibration"] and words in out["summary"]
    rec = registry.get(folder, "c-tv-test")
    assert rec["revision"] == 1 and "lift" not in rec
    found, _ = registry.matching(registry.load_all(folder), ["tv"])
    assert found == []


def test_a_readout_that_passes_its_checks_is_registered(monkeypatch, tmp_path):
    from rapid_mmm import server
    folder = workspace(tmp_path, monkeypatch)
    fake(monkeypatch, result())
    out = server.analyze_experiment("c-tv-test")
    assert out["registered"]["revision"] == 2 and "calibration" not in out
    assert out["readout_complete"] is True
    assert registry.get(folder, "c-tv-test")["lift"]["method"] == "placebo_did"


def test_an_earlier_registered_result_is_named_as_still_in_force(monkeypatch, tmp_path):
    """Revision 2 holds a lift from a readout that passed. A later analysis
    fails its check: nothing is registered, and the answer doesn't claim
    the test is out of calibration, because revision 2 still is in it."""
    from rapid_mmm import server
    folder = workspace(tmp_path, monkeypatch)
    fake(monkeypatch, result())
    assert server.analyze_experiment("c-tv-test")["registered"]["revision"] == 2
    fake(monkeypatch, result(effective=12))
    out = server.analyze_experiment("c-tv-test")
    assert out["registered"] is None
    assert registry.get(folder, "c-tv-test")["revision"] == 2
    found, _ = registry.matching(registry.load_all(folder), ["tv"])
    assert [r["id"] for r in found] == ["c-tv-test"]          # still calibrated on
    assert "revision 2 of this test already holds a lift" in out["calibration"]
    assert "exclude_from_calibration" in out["calibration"]
    assert "Not used for calibration" not in out["summary"]
    assert "This result isn't registered." in out["summary"]


def test_the_command_doesnt_register_a_readout_that_fails_its_check(monkeypatch, tmp_path,
                                                                    capsys):
    folder = workspace(tmp_path, monkeypatch)
    fake(monkeypatch, result(effective=12))
    design = tmp_path / "design.json"
    design.write_text(json.dumps(registry.get(folder, "c-tv-test")), encoding="utf-8")
    code = analysis.main(["--design", str(design), "--start", "2026-07-06", "--end",
                          "2026-08-24", "--workspace", str(tmp_path), "--register", "c-tv-test"])
    printed = capsys.readouterr().out
    assert code == 0
    assert "Not registered for calibration" in printed and "12 effective placebos" in printed
    assert registry.get(folder, "c-tv-test")["revision"] == 1
