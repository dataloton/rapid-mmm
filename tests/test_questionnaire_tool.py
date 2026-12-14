"""The readiness_questionnaire MCP tool: asks the questions one group at a
time (or takes every answer at once), refuses unusable answers without
writing, writes readiness.json next to the config, and reruns
diagnose_data with it. Runs on a copy of business D's diagnosis config."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

pytest.importorskip("pandas")

from rapid_mmm import server  # noqa: E402
from rapid_mmm.diagnose import questionnaire as q  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
BD = ROOT / "data" / "business_d"
ALL = {"kpi": {"column": "revenue", "currency": "CAD"}, "decision": "budget split",
       "brand_metrics": ["awareness"], "known_drivers": ["distribution_acv"],
       "business_events": [{"what": "store systems outage", "first_week": "2024-09-02",
                            "last_week": "2024-09-16", "geos": ["on_southwest"]}],
       "media_buying": {"how": "agency, quarterly"}, "experiments": "none",
       "seasonality": "yearly", "competitor_data": "none", "data_quirks": "none"}


@pytest.fixture
def config(tmp_path, monkeypatch):
    # v0.12: the tool saves answers only beside a config inside the models
    # folder or the user folder, so the config's folder is the models folder.
    monkeypatch.setenv("MMM_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("MMM_MODELS", raising=False)
    cfg = json.loads((BD / "diagnosis" / "config.json").read_text(encoding="utf-8"))
    cfg["csv_path"] = str(BD / "weekly.csv")
    path = tmp_path / "config.json"
    path.write_text(json.dumps(cfg), encoding="utf-8")
    return path


def stored(config):
    return json.loads((config.parent / "readiness.json").read_text(encoding="utf-8"))["answers"]


def test_asks_one_group_at_a_time(config):
    first = server.readiness_questionnaire(str(config))
    assert first["status"] == "asking" and first["group"] == "the business"
    assert [x["id"] for x in first["questions"]] == ["kpi", "decision"]
    assert not (config.parent / "readiness.json").exists()
    saved = server.readiness_questionnaire(str(config), answers={"kpi": ALL["kpi"], "decision": "budget split"})
    assert saved["status"] == "saved" and saved["next"]["group"] == "what moves sales"
    assert stored(config)["kpi"] == ALL["kpi"] and stored(config)["brand_metrics"] is None
    assert saved["verdict"] in ("ready with caution", "not ready") and saved["summary"]
    assert saved["questionnaire_check"]["status"] == "warn"           # questions remain
    again = server.readiness_questionnaire(str(config))
    assert again["group"] == "what moves sales" and again["answered"] == ["kpi", "decision"]
    named = server.readiness_questionnaire(str(config), group="context and data quirks")
    assert [x["id"] for x in named["questions"]] == ["seasonality", "competitor_data", "data_quirks"]
    # The next group's answers are merged with the first's, not instead of them.
    server.readiness_questionnaire(str(config), answers={k: ALL[k] for k in
                                                         ("brand_metrics", "known_drivers", "business_events")})
    assert stored(config)["kpi"] == ALL["kpi"] and stored(config)["brand_metrics"] == ["awareness"]


def test_the_rerun_reads_the_file_just_written(config):
    """With a file elsewhere than readiness.json, the diagnosis must use it."""
    other = config.parent / "answers.json"
    res = q.session(config, ALL, path=other)
    assert other.exists() and not (config.parent / "readiness.json").exists()
    assert res["questionnaire_check"]["status"] == "pass"


def test_takes_every_answer_in_one_call_and_reruns_the_diagnosis(config):
    res = server.readiness_questionnaire(str(config), answers=ALL)
    assert res["status"] == "saved" and res["next"] is None and res["unanswered"] == []
    assert res["questionnaire_check"]["status"] == "pass"
    from rapid_mmm.diagnose import VERDICTS

    assert res["verdict"] in VERDICTS and res["summary"][0]
    assert stored(config) == ALL
    raw = json.loads((config.parent / "readiness.json").read_text(encoding="utf-8"))
    assert raw["schema_version"] == 1 and list(raw["questions"]) == list(q.IDS)
    done = server.readiness_questionnaire(str(config))
    assert done["status"] == "complete"


def test_answers_reach_diagnose_data(config):
    server.readiness_questionnaire(str(config), answers=ALL)
    res = {c["check"]: c for c in server.diagnose_data(str(config))["checks"]}
    assert res["confounding.mediators"]["details"]["declared"] == ["awareness"]
    ev = {e["geo"]: e for e in res["anomalies"]["details"]["events"]}
    assert ev["on_southwest"]["expected"] == ["store systems outage"]


def test_unusable_answers_are_refused_and_nothing_is_written(config):
    server.readiness_questionnaire(str(config), answers={"decision": "budget split"})
    before = (config.parent / "readiness.json").read_bytes()
    res = server.readiness_questionnaire(str(config), answers={"brand_metrics": ["brand_love"],
                                                               "kpi": {"column": "units"}})
    assert res["status"] == "rejected"
    assert any("brand_love is not in the data" in p for p in res["problems"])
    assert any("KPI is units" in p for p in res["problems"])
    assert [x["id"] for x in res["questions"]] == ["kpi", "brand_metrics"]
    assert (config.parent / "readiness.json").read_bytes() == before
    unknown = server.readiness_questionnaire(str(config), answers={"budget": 1})
    assert unknown["status"] == "rejected" and "unknown question(s): budget" in unknown["problems"][0]


def test_an_earlier_bad_answer_does_not_block_a_new_good_one(config):
    """Only the problems of the answers in this call refuse it."""
    path = config.parent / "readiness.json"
    path.write_text(json.dumps({"schema_version": 1, "answers": {"brand_metrics": ["brand_love"]}}),
                    encoding="utf-8")
    res = server.readiness_questionnaire(str(config), answers={"decision": "budget split"})
    assert res["status"] == "saved" and res["questionnaire_check"]["status"] == "warn"
    assert "brand_love" in res["questionnaire_check"]["finding"]


def test_bad_group_or_answers_are_errors(config):
    # v0.12: the tool raises a three-part error instead of returning {"error": ...}.
    from rapid_mmm.errors import UserFacingError
    with pytest.raises(UserFacingError, match="group must be one of"):
        server.readiness_questionnaire(str(config), group="money")
    with pytest.raises(UserFacingError, match="answers must map"):
        server.readiness_questionnaire(str(config), answers=["kpi"])
