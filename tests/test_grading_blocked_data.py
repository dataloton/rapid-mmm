"""A blocking data finding caps every grade at D and says why (v0.12).

When diagnose_data blocks (duplicate dates, missing weeks, a 12-week
history), it marks its other checks "not applicable", so no channel was
flagged for lacking spend levels and no data-based cap fired: business C's
search curve grade rose from D (clean data) to C on all three files.
Missing evidence never raises a grade; data the checks refuse caps it.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

pytest.importorskip("pandas")

from rapid_mmm import grades, grading  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
C = ROOT / "data" / "business_c"
BLOCKING = ("duplicate_dates", "missing_weeks", "short_history")


@pytest.fixture(scope="module")
def messy(tmp_path_factory) -> Path:
    spec = importlib.util.spec_from_file_location("make_messy_data", ROOT / "scripts" / "make_messy_data.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    out = tmp_path_factory.mktemp("messy")
    module.make(out)
    return out


def models() -> dict:
    man = json.loads((C / "grading.json").read_text(encoding="utf-8"))
    return {m: {"export": C / s["export"], "config": C / s["config"]} for m, s in man["models"].items()}


def diagnosis_config(folder: Path, csv: Path) -> Path:
    cfg = json.loads((C / "diagnosis" / "config.json").read_text(encoding="utf-8"))
    cfg["csv_path"] = str(csv)
    path = folder / "config.json"
    path.write_text(json.dumps(cfg), encoding="utf-8")
    return path


@pytest.mark.parametrize("name", BLOCKING)
def test_a_blocking_data_finding_caps_every_grade_at_d_and_says_why(messy, tmp_path, name, monkeypatch):
    # Business C's models stand in for models fitted on the messy file, so
    # the check that the diagnosis data is the models' data (audit item 35,
    # tests/test_grading_diagnosis_data.py) is turned off here.
    monkeypatch.setattr(grading, "check_diagnosis_data", lambda weekly, loaded: [])
    res = grading.grade_dataset(diagnosis_config(tmp_path, messy / f"{name}.csv"), models())
    for m, entry in res["models"].items():
        for ch, g in entry["channels"].items():
            assert (g["roi_grade"], g["curve_grade"]) == ("D", "D"), (name, m, ch, g["set_by"])
            reasons = [r for r in g["set_by"] if r.startswith("the data check blocks: ")]
            assert reasons, (name, m, ch, g["set_by"])
    for ch, h in res["headline"].items():
        assert (h["roi_grade"], h["curve_grade"]) == ("D", "D"), (name, ch)
        # No test lifts a blocked grade: the action is to fix the data (v0.12).
        assert h["raise_grade"]["action"] == grades.ACTION_FIX_DATA, (name, ch, h["raise_grade"])
        assert grades.DATA_BLOCKED not in h["raise_grade"]["unmapped"], (name, ch)
    assert {r["action"] for r in res["raise_ranking"]} == {grades.ACTION_FIX_DATA}
    blocked = res["data_blocked"]
    assert blocked and all(b["check"].startswith("structure.") for b in blocked)
    assert all(b["finding"].rstrip(".") in reasons[0] for b in blocked)   # the reason names each one
    text = grades.summary_markdown(json.loads(json.dumps(res, default=float)))
    assert "The data check blocks" in text and blocked[0]["finding"] in text


def test_the_cap_reaches_the_grade_whatever_the_components_say():
    g = grades.grade_channel({k: "A" for k in ("convergence", "identifiability", "agreement",
                                               "experiment", "kb")},
                             data_blocked="1 repeated geo-week row(s)")
    assert (g["roi_grade"], g["curve_grade"]) == ("D", "D")
    assert g["set_by"] == ["the data check blocks: 1 repeated geo-week row(s)"]
    assert grades.client_words(g["set_by"][0])


def test_blocked_data_maps_to_fixing_the_data_never_a_test():
    """The blocked cap's action is "fix the data and refit the models",
    and it wins over every other binding cap's action, test included."""
    blocked = "the data check blocks: 1 repeated geo-week row(s)"
    per_model = {"hb": {"set_by": [blocked], "components": {}},
                 "pymc": {"set_by": [blocked, "no experiment backing"], "components": {}}}
    r = grades.raise_grade({"set_by": {"hb": [blocked], "pymc": [blocked, "no experiment backing"]}},
                           per_model)
    assert r["action"] == "fix the data and refit the models"
    assert r["unmapped"] == []
    assert grades.ACTION_TEST not in r["action"]
    assert grades.merge_actions([grades.ACTION_PROXY, grades.ACTION_FIX_DATA]) == grades.ACTION_FIX_DATA
    text = grades._action_text(r)
    assert text == "fix the data and refit the models"


def test_clean_data_has_no_blocking_cap():
    res = grading.grade_dataset(C / "diagnosis" / "config.json", models())
    assert "data_blocked" not in res
    assert not any(r.startswith("the data check blocks") for e in res["models"].values()
                   for g in e["channels"].values() for r in g["set_by"] + g["also_limited_by"])
