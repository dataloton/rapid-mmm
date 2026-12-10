"""The readiness questionnaire (readiness.json next to the fit config) feeds
diagnose_data: brand metrics become declared mediators, known drivers
declared drivers, dated business events and data quirks expected
anomalies, listed experiments readout checks, and the rest warnings of
their own. Plan: docs/fitting_plans/phase2_diagnosis.md, change (e)."""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

import pytest

pd = pytest.importorskip("pandas")

from rapid_mmm import diagnose as dg  # noqa: E402
from rapid_mmm.diagnose import checks as ck  # noqa: E402
from rapid_mmm.diagnose import questionnaire as q  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
BD = ROOT / "data" / "business_d"
D_CONFIG = BD / "diagnosis" / "config.json"
T = ROOT / "templates" / "data"
OUTAGE = {"what": "Southwest Ontario store systems outage", "first_week": "2024-09-02",
          "last_week": "2024-09-16", "geos": ["on_southwest"]}


def answers(tmp: Path, **a) -> Path:
    path = tmp / "readiness.json"
    path.write_text(json.dumps({"schema_version": 1, "answers": a}), encoding="utf-8")
    return path


def by_check(res):
    return {c["check"]: c for c in res["checks"]}


@pytest.fixture(scope="module")
def d_answered(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("d")
    path = answers(tmp, kpi={"column": "revenue", "currency": "CAD"}, decision="budget split",
                   brand_metrics=["awareness"], known_drivers=["distribution_acv"],
                   business_events=[OUTAGE],
                   media_buying={"how": "agency", "aligned": {"search": ["season"], "tv": ["promo_acv"]}},
                   experiments="none", seasonality="yearly", competitor_data="none", data_quirks="none")
    return by_check(dg.diagnose(D_CONFIG, readiness=path))


def test_business_d_answers_reach_the_checks(d_answered):
    r = d_answered["readiness.questionnaire"]
    assert r["status"] == "pass" and r["details"]["mediators"] == ["awareness"]
    # Brand metrics: awareness, which the automatic rule misses, is declared.
    med = d_answered["confounding.mediators"]["details"]
    assert med["declared"] == ["awareness"] and "awareness" not in med["undeclared"]
    # Currency: the config has none; the questionnaire's fills it.
    assert d_answered["structure.currency"]["status"] == "pass"
    assert d_answered["structure.currency"]["details"]["currency"] == "CAD"
    # Business events: the outage is expected, the Calgary spike isn't.
    ev = {e["geo"]: e for e in d_answered["anomalies"]["details"]["events"]}
    assert ev["on_southwest"]["expected"] == [OUTAGE["what"]] and "expected" not in ev["ab_calgary"]
    assert "expected: Southwest Ontario store systems outage" in d_answered["anomalies"]["finding"]
    # Media buying: each declared alignment is named, with the measured correlation.
    al = d_answered["confounding.declared_alignment"]
    assert al["status"] == "warn" and set(al["details"]["aligned"]) == {"search", "tv"}
    assert "tv~promo_acv" in al["details"]["within_geo_r"] and "Search with the season" in al["finding"]


def test_known_drivers_are_declared(tmp_path):
    p = ck.load(D_CONFIG, readiness=answers(tmp_path, known_drivers=["distribution_acv"]))
    assert "distribution_acv" in p.declared_drivers and "distribution_acv" in p.drivers
    assert "distribution_acv" not in ck.load(D_CONFIG).declared_drivers


def test_no_questionnaire_warns_about_brand_metrics():
    [c] = ck.readiness_check(ck.load(D_CONFIG))
    assert c["status"] == "warn" and "metrics the marketing aims to move are not declared" in c["finding"]
    assert c["details"]["unanswered"] == list(q.IDS)


def test_unusable_answers_are_named(tmp_path):
    p = ck.load(D_CONFIG, readiness=answers(
        tmp_path, kpi={"column": "units", "currency": "CAD"}, brand_metrics=["brand_love"],
        business_events=[{"what": "flood", "first_week": "2031-01-06"}],
        media_buying={"aligned": {"podcast": ["season"]}}))
    [c] = ck.readiness_check(p)
    assert c["status"] == "warn"
    probs = " | ".join(c["details"]["problems"])
    assert "KPI is units, but the config models revenue" in probs
    assert "brand_love is not in the data" in probs
    assert "flood" in probs and "podcast is not a channel" in probs
    assert "decision" in c["details"]["unanswered"] and p.mediators == []


def test_a_missing_named_file_is_a_problem(tmp_path):
    [c] = ck.readiness_check(ck.load(D_CONFIG, readiness=tmp_path / "nope.json"))
    assert c["status"] == "warn" and "doesn't exist" in c["finding"]


def test_data_quirks_are_expected_and_definition_changes_listed(tmp_path):
    p = ck.load(D_CONFIG, readiness=answers(tmp_path, data_quirks=[
        {"what": "Calgary POS feed double-counted", "kind": "tracking_break", "first_week": "2025-07-07",
         "geos": ["ab_calgary"]},
        {"what": "Revenue now net of returns", "kind": "definition_change", "first_week": "2024-01-01",
         "columns": ["revenue"]}]))
    [a] = ck.anomaly_check(p)
    ev = {e["geo"]: e for e in a["details"]["events"]}
    assert ev["ab_calgary"]["expected"] == ["Calgary POS feed double-counted"]
    assert "expected" not in ev["on_southwest"] and a["details"]["expected"] == 1
    [c] = ck.readiness_check(p)
    assert "Definition changes to handle before fitting: Revenue now net of returns (2024-01-01)" in c["finding"]


def test_competitor_and_seasonal_columns_must_be_controls(tmp_path):
    # Business D's awareness is a control in its diagnosis config; olv's spend isn't.
    p = ck.load(D_CONFIG, readiness=answers(tmp_path, competitor_data=["olv_spend"],
                                            seasonality={"notes": "summer", "columns": ["holiday"]}))
    [c] = ck.readiness_check(p)
    assert c["details"]["not_controls"] == {"competitor_data": ["olv_spend"]}
    assert "not among the model's controls" in c["finding"]


def test_listed_experiments_reach_the_readout_check(tmp_path):
    """templates/data: the answered readiness.json lists experiments.csv."""
    frames = [pd.read_csv(T / f) for f in ("weekly_media.csv", "weekly_sales.csv",
                                           "weekly_controls.csv", "brand_health.csv")]
    df = frames[0]
    for f in frames[1:]:
        df = df.merge(f, on=["date", "geo"])
    df.to_csv(tmp_path / "weekly.csv", index=False)
    for f in ("config.json", "readiness.json", "experiments.csv"):
        shutil.copy(T / f, tmp_path / f)
    p = ck.load(tmp_path / "config.json", experiments=tmp_path / "none")
    assert [r["id"] for r in p.readiness.records] == ["tv-go-dark-north"]
    [e] = ck.experiments(p)
    assert e["check"] == "experiments.tv-go-dark-north" and e["details"]["pre_period_source"] == "record"
    [c] = ck.readiness_check(p)
    assert c["status"] == "warn" and "Sales switched from gross to net" in c["finding"]
    assert p.mediators == ["awareness", "consideration"] and "promo_share" in p.declared_drivers


def test_templates_match_the_questions_and_the_docs():
    blank = json.loads((T / "readiness_blank.json").read_text(encoding="utf-8"))
    assert blank == q.template() and list(blank["answers"]) == list(q.IDS)
    answered = json.loads((T / "readiness.json").read_text(encoding="utf-8"))
    assert list(answered["answers"]) == list(q.IDS)
    doc = (ROOT / "docs" / "data_requirements.md").read_text(encoding="utf-8")
    for qid in q.IDS:
        assert re.search(rf"`{qid}`", doc), qid
