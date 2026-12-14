"""Negative numbers take the minus sign "−" (U+2212) in the report and on the
dashboard, never the hyphen "-": "−4.1%", "−C$723k", "R-squared = −2.19".

The report's numbers all come from report/fmt.py; the dashboard's from
money/num/pct in app.js and dashboard.money, plus two kinds of text the
tools write themselves: a calibration note (results.signed_int) and an
export's own health text (dashboard.minus_signs). Each run's slides and
pages are scanned for a hyphen in front of a number.

The slide scan needs the ``report`` extra and the page scan needs Node:
both skip without them unless REQUIRE_REPORT=1 / REQUIRE_NODE=1, as in CI.
"""

from __future__ import annotations

import json
import os
import re

import pytest

from dashboard_helpers import ROOT, node, read_page  # noqa: F401  (node is a fixture)
from rapid_mmm.dashboard import build, minus_signs
from rapid_mmm.results import signed_int

MINUS = "−"
# A hyphen where a minus belongs: at the start, or after a space, bracket,
# colon, equals sign, comma, slash or tilde, and before a digit or a
# currency symbol and a digit. "R-hat", "lags 0-4" and dates don't match.
HYPHEN_NUMBER = re.compile(r"(?:^|[\s(\[:=,/~])-(?:[$€£]|C\$|A\$)?\d")
RUNS = {"sample_a": "data/report.json", "business_c": "data/business_c/report_2026-12-14.json",
        "business_c_history": "data/business_c/report.json",
        "business_d": "data/business_d/report.json", "business_e": "data/business_e/report.json"}


def hyphen_numbers(texts) -> list[str]:
    return [t for t in texts if HYPHEN_NUMBER.search(t)]


def test_the_scan_finds_a_hyphen_minus_and_nothing_else():
    assert hyphen_numbers(["drifted -2.20% against", "-C$723k", "(-5.6% to +0.9%)",
                           "R-squared = -2.1855", "lift -177,364"]) == [
        "drifted -2.20% against", "-C$723k", "(-5.6% to +0.9%)",
        "R-squared = -2.1855", "lift -177,364"]
    assert hyphen_numbers(["R-hat 1.057", "lags 0-4", "2026-01-05", "e-tv-go-dark-atlantic",
                           "−2.20%", "1.94–2.70", "A7b · scenarios"]) == []


def test_the_tools_own_text_takes_the_minus_sign():
    assert signed_int(-177_364.4) == f"{MINUS}177,364"
    assert signed_int(2_950.6) == "2,951"
    assert signed_int(-0.4) == "0"                      # rounds to zero: no sign
    assert minus_signs("R-squared = -2.1855 (Test); R-hat 1.06, lags 0-4, 2026-01-05") == (
        f"R-squared = {MINUS}2.1855 (Test); R-hat 1.06, lags 0-4, 2026-01-05")


def _report():
    required = os.environ.get("REQUIRE_REPORT") == "1"
    for mod in ("reportlab", "pypdf", "fontTools", "pandas"):
        if required:
            __import__(mod)
        else:
            pytest.importorskip(mod)
    from rapid_mmm.report import build_report, fmt
    return build_report, fmt


def test_report_formats_negatives_with_the_minus_sign():
    _, fmt = _report()
    assert fmt.compact(-2_580_000) == f"{MINUS}2.58M"
    assert fmt.change(-0.12) == f"{MINUS}12%"
    assert fmt.change(-0.001) == "0%"                   # rounds to zero: no sign
    assert fmt.signed_pct_points(-2.2, 2) == f"{MINUS}2.20%"
    assert fmt.ratio(-1.5) == f"{MINUS}1.50"
    assert fmt.money_range(-1_400_000, 229_000) == f"{MINUS}1.40M–229k"


def _strings(o):
    if isinstance(o, str):
        yield o
    elif isinstance(o, dict):
        for v in o.values():
            yield from _strings(v)
    elif isinstance(o, list):
        for v in o:
            yield from _strings(v)


@pytest.mark.parametrize("name", list(RUNS))
def test_no_slide_writes_a_negative_with_a_hyphen(name):
    """Every string in the slide model (titles, cells, notes, chart labels)."""
    build_report, _ = _report()
    slides = json.loads(build_report(ROOT / RUNS[name]).to_json())
    texts = list(_strings(slides))
    assert sum(t.count(MINUS) for t in texts) > 0 or name == "sample_a", "the scan read no numbers"
    assert hyphen_numbers(texts) == []


def _page_text(page) -> list[str]:
    out = []
    for t in page["tabs"].values():
        out += t["visible"] + t["hover"] + t["collapsed"]
        for ch in t["charts"]:
            out += ch["tooltips"] + ch["annotations"] + [json.dumps(x, ensure_ascii=False)
                                                         for x in ch["labels"]]
    return out


@pytest.mark.parametrize("run", ["business_d", "business_e"])
def test_no_dashboard_text_writes_a_negative_with_a_hyphen(node, run, tmp_path):
    """Business D's health text (its Test R-squared is negative) and E's
    register and calibration note are where hyphens were."""
    page = read_page(node, build(None, tmp_path, run=ROOT / "data" / run / "report.json"))
    texts = _page_text(page)
    assert any(MINUS in t for t in texts), "the scan read no negative numbers"
    assert hyphen_numbers(texts) == []


def test_no_dashboard_text_on_the_sample_page_writes_a_negative_with_a_hyphen(node, tmp_path):
    page = read_page(node, build(str(ROOT / "data" / "models.json"), tmp_path))
    assert hyphen_numbers(_page_text(page)) == []
