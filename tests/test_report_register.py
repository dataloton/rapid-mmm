"""The experiments register (A15) says only what the records show (v0.12 audit).

Item 42: A15's footnote said every test is read with two methods and checked
for drift; business E's records each name one method. The footnote now
counts the methods each record holds and the tests the drift check reached.

Item 39: a record the analysis tool writes has no ``lift.pct``, so its test
showed no lift or range, and a tested region's page raised KeyError. The
report now shows such a lift in money.
"""

from __future__ import annotations

import copy
from pathlib import Path

import pytest

pytest.importorskip("pandas")

from rapid_mmm.report import appendix, business, fmt  # noqa: E402
from rapid_mmm.report.business import Facts, shown_lift  # noqa: E402
from rapid_mmm.report.data import load  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
E_RUN = ROOT / "data" / "business_e" / "report.json"


def rec(i: str, methods: int | None = None) -> dict:
    r = {"id": i, "lift": {"estimate": -1.0, "method": "difference in differences"}}
    if methods:
        r["analysis"] = {"methods": {f"m{k}": {} for k in range(methods)}}
    return r


def checks(*ids) -> dict:
    return {"tests": {i: {"pre_gap_drift_pct": 0.1} for i in ids}}


def test_business_e_register_doesnt_claim_two_methods():
    s = appendix.register(Facts(load(E_RUN)))
    note = s.footnotes[0]
    assert "two methods" not in note, note
    assert note.startswith("Each test is read with the one method its record names."), note


def tool_style(inp):
    """Business E's inputs with its records as analysis.build_record writes
    them: no lift.pct (item 39)."""
    inp = copy.copy(inp)
    inp.experiments = copy.deepcopy(inp.experiments)
    for r in inp.experiments:
        r["lift"].pop("pct", None)
    return inp


def test_a_record_without_a_percentage_shows_its_lift_in_money():
    inp = tool_style(load(E_RUN))
    f = Facts(inp)
    rec = f.test_record()
    lift = rec["lift"]
    s = business.experiments(f)
    done = s.data["done"]
    assert done["lift"] == shown_lift(rec, inp.currency)["text"] != "", done
    assert done["lift"].endswith(inp.currency) and done["range"].startswith("90% range "), done
    assert fmt.compact(abs(lift["estimate"])) in s.headline or "can't tell" in s.headline, s.headline
    rows = appendix.register(f).data["rows"]
    assert all(row["cells"][3]["t"] != "–" for row in rows), [row["cells"][3] for row in rows]


def test_a_tested_regions_page_builds_without_a_percentage():
    inp = tool_style(load(E_RUN))
    pages = appendix.region_slides(Facts(inp))          # raised KeyError: 'pct'
    tested = {g for r in inp.experiments for g in r["geos"]["treatment"]}
    lines = [t for s in pages for t in s.data.get("tests") or []]
    assert len(lines) == len(inp.experiments) and tested, lines
    assert all(inp.currency in t for t in lines), lines


def test_a_factorial_record_doesnt_stop_the_test_slides():
    inp = copy.copy(load(E_RUN))
    inp.experiments = copy.deepcopy(inp.experiments) + [{
        "id": "f-1", "design_type": "factorial", "channels": ["tv", "olv"], "start_date": "2030-01-06",
        "end_date": "2030-03-02", "weeks": 8, "geos": {"treatment": ["atlantic"], "control": ["west"]},
        "interaction": {"estimate": 1000.0, "se": 400.0, "ci": [300.0, 1700.0], "ci_level": 0.9}}]
    f = Facts(inp)
    assert f.test_record()["id"] != "f-1"
    assert business.experiments(f) is not None
    assert appendix.register(f) is not None and appendix.region_slides(f)


def test_the_footnote_counts_methods_and_drift_checks():
    one, two = rec("a"), rec("b", methods=2)
    assert appendix._register_footnote([two, rec("c", 2)], checks("b", "c")).startswith(
        "Every test is read with two methods. Every test is checked for regions drifting apart")
    mixed = appendix._register_footnote([one, two], checks("b"))
    assert mixed.startswith("One of two tests is read with two methods; the others with one. "
                            "One of two tests is checked for regions drifting apart before it started."), mixed
    none = appendix._register_footnote([one], None)
    assert none.startswith("The test is read with the one method its record names. "
                           "No test could be checked for regions drifting apart"), none


def _planned_and_factorial(geos):
    planned = {"id": "p-1", "revision": 1, "design_type": "go_dark", "channel": "tv",
               "start_date": "2030-01-06", "end_date": "2030-03-02", "weeks": 8,
               "geos": {"treatment": [geos[0]], "control": [geos[1]]}}
    factorial = {"id": "f-2", "revision": 1, "design_type": "factorial", "channels": ["tv", "olv"],
                 "start_date": "2030-01-06", "end_date": "2030-03-02", "weeks": 8,
                 "geos": {"a_on_b_on": [geos[0]], "a_off_b_on": [geos[1]],
                          "a_on_b_off": [geos[2]], "a_off_b_off": [geos[3]]},
                 "interaction": {"estimate": 1000.0, "se": 400.0, "ci": [300.0, 1700.0], "ci_level": 0.9}}
    return planned, factorial


def test_a_test_the_grades_didnt_use_isnt_called_evidence():
    """Only a test the grades gave an experiment level to is "used as
    evidence"; a planned test, a factorial (single-channel grades) and a test
    the grades couldn't read are not used, and say why (it said "Used as
    evidence in the grades" for every record not set aside)."""
    inp = copy.copy(load(E_RUN))
    base = copy.deepcopy(inp.experiments)
    geos = sorted({g for r in base for grp in r["geos"].values() for g in grp})
    planned, factorial = _planned_and_factorial(geos)
    entries = {e["record"]["id"]: e for e in
               appendix.register_entries(base + [planned, factorial], inp.readout_checks, inp.grades)}
    used_by_grades = {row["id"] for m in inp.grades["models"].values() for ch in m["channels"].values()
                      for row in ((ch["components"].get("experiment") or {}).get("value") or {}).get("records") or []
                      if row.get("level")}
    for i, e in entries.items():
        assert (e["status"] == "used") == (i in used_by_grades), (i, e["status"])
        assert (e["why"].startswith("Used as evidence")) == (i in used_by_grades), (i, e["why"])
    assert entries["p-1"]["status"] == entries["f-2"]["status"] == "not used"
    assert "hasn't been analysed" in entries["p-1"]["why"], entries["p-1"]["why"]
    assert "one channel at a time" in entries["f-2"]["why"], entries["f-2"]["why"]
    inp.experiments = base + [planned, factorial]
    s = appendix.register(Facts(inp))
    assert "two not used" in s.headline, s.headline
    assert {row["cells"][4]["t"] for row in s.data["rows"]} >= {"NOT USED"}
