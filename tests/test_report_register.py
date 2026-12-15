"""The experiments register (A15) says only what the records show (v0.12 audit).

Item 42: A15's footnote said every test is read with two methods and checked
for drift; business E's records each name one method. The footnote now
counts the methods each record holds and the tests the drift check reached.
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("pandas")

from rapid_mmm.report import appendix  # noqa: E402
from rapid_mmm.report.business import Facts  # noqa: E402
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
