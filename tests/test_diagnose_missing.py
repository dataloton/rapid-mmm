"""Missing values the data check used to pass over (v0.12).

- A NaN in a declared driver that isn't a control stopped the anomaly
  check ("not applicable"), which the verdict ignores, so the data could
  read "ready" with no look for anomalous weeks.
"""
from __future__ import annotations

import json

import pytest

np = pytest.importorskip("numpy")
pd = pytest.importorskip("pandas")

from test_diagnose import CLEAN_READINESS, by_check, clean_panel, write  # noqa: E402

from rapid_mmm import diagnose as dg  # noqa: E402

CONTROLS = ["price", "temperature", "holiday"]


def with_osa(seed=1):
    """The clean panel plus an on-shelf-availability column, declared as a
    driver in the diagnosis block and not a control."""
    df = clean_panel()
    df["osa"] = 0.97 + np.random.default_rng(seed).normal(0, 0.005, len(df))
    return df


def diagnose(tmp_path, df, **cfg):
    config = write(tmp_path, df, **cfg)
    (config.parent / "readiness.json").write_text(json.dumps(CLEAN_READINESS), encoding="utf-8")
    return dg.diagnose(config)


OSA = dict(control_columns=CONTROLS, diagnosis={"drivers": [*CONTROLS, "osa"]})


# ------------------------------------------- a driver that isn't a control

def test_a_complete_driver_leaves_the_clean_panel_ready(tmp_path):
    """The starting point: with the driver complete, the panel is ready
    and the anomaly check ran."""
    res = diagnose(tmp_path, with_osa(), **OSA)
    assert res["verdict"] == "ready"
    assert by_check(res)["anomalies"]["status"] == "pass"


def test_an_empty_value_in_a_driver_is_reported_not_ignored(tmp_path):
    df = with_osa()
    df.loc[[10, 200, 311], "osa"] = np.nan
    res = diagnose(tmp_path, df, **OSA)
    c = by_check(res)["anomalies"]
    # The check couldn't run, and says so with the column and the count...
    assert c["status"] == "warn"
    assert "couldn't run" in c["finding"] and "3 empty" in c["finding"]
    assert c["details"]["ran"] is False and c["details"]["empty"] == {"osa": 3}
    # ...so the data can't read "ready", and the summary carries the finding.
    assert res["verdict"] == "ready with caution"
    assert c["finding"] in res["summary"]
    # The fit doesn't read this column (it isn't a control), so it doesn't block.
    assert by_check(res)["structure.values"]["status"] == "pass"


def test_an_empty_value_in_a_control_still_blocks(tmp_path):
    df = with_osa()
    df.loc[10, "price"] = np.nan
    res = diagnose(tmp_path, df, **OSA)
    assert by_check(res)["structure.values"]["status"] == "block"
    assert res["verdict"] == "not ready"
    assert by_check(res)["anomalies"]["status"] == "not applicable"


def test_the_anomaly_check_itself_says_why_it_didnt_run():
    """Called on its own (as design_experiment's anomaly hook does), with
    values structure would have blocked."""
    from rapid_mmm.diagnose import checks as ck
    df = with_osa()
    df.loc[5, "revenue"] = np.nan
    p = ck.Panel(df=df, date="date", geo="geo", outcome="revenue", channels=[], controls=CONTROLS,
                 drivers=[*CONTROLS, "osa"], declared_drivers=[*CONTROLS, "osa"])
    c = ck.anomaly_check(p)[0]
    assert c["status"] == "not applicable" and c["details"]["ran"] is False
    assert c["details"]["empty"] == {"revenue": 1}
    assert c["details"]["reason"] == "empty values in Revenue (1 empty)"


def test_a_check_that_ran_says_so(tmp_path):
    res = diagnose(tmp_path, with_osa(), **OSA)
    assert by_check(res)["anomalies"]["details"]["ran"] is True


# ------------------------------- design_experiment's anomaly check (v0.12)
# A diagnosis config was given, the check couldn't run, and the design
# showed no anomaly warnings, which read as "none found".

def not_run_config(tmp_path, column="osa"):
    df = with_osa()
    df.loc[[10, 200, 311], column] = np.nan
    return write(tmp_path, df, **OSA)


def test_the_report_says_when_the_check_ran(tmp_path):
    rep = dg.anomaly_report(write(tmp_path, with_osa(), **OSA))
    assert rep == {"ran": True, "events": [], "reason": None}


@pytest.mark.parametrize("column, words", [("osa", "3 empty"), ("revenue", "Revenue (3 empty)")])
def test_the_report_says_when_it_didnt_and_why(tmp_path, column, words):
    rep = dg.anomaly_report(not_run_config(tmp_path, column))
    assert rep["ran"] is False and rep["events"] == []
    assert words in rep["reason"]


def test_the_events_list_is_never_empty_because_the_check_didnt_run(tmp_path):
    """An empty list means the check ran and found nothing. When it
    couldn't run, asking for the events is refused with the reason."""
    assert dg.anomaly_events(write(tmp_path / "ok", with_osa(), **OSA)) == []
    with pytest.raises(ValueError) as e:
        dg.anomaly_events(not_run_config(tmp_path / "bad"))
    assert "couldn't run" in e.value.what and "3 empty" in e.value.what
    assert e.value.why and e.value.next_step


def test_design_experiment_says_the_anomaly_check_couldnt_run(tmp_path):
    from rapid_mmm import server
    out = server.design_experiment(channel="tv", fold_strategy="random",
                                   diagnosis_config=str(not_run_config(tmp_path)))
    note = [w for w in out["warnings"] if w.startswith("Anomaly check not run")]
    assert len(note) == 1 and "3 empty" in note[0]
    assert "not because none was found" in note[0]
    assert out["anomaly_check"]["ran"] is False and "3 empty" in out["anomaly_check"]["reason"]
    assert note[0] in out["summary"]
    assert out["anomalies_in_design"] == []


def test_design_experiment_says_the_anomaly_check_ran(tmp_path):
    from rapid_mmm import server
    out = server.design_experiment(channel="tv", fold_strategy="random",
                                   diagnosis_config=str(write(tmp_path, with_osa(), **OSA)))
    assert out["anomaly_check"] == {"ran": True, "events": 0, "reason": None}
    assert not any("Anomaly check" in w for w in out["warnings"])


def test_design_experiment_without_a_diagnosis_config_says_nothing_about_it():
    from rapid_mmm import server
    out = server.design_experiment(channel="tv", fold_strategy="random")
    assert "anomaly_check" not in out
    assert not any("Anomaly check" in w for w in out["warnings"])
