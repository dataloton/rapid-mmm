"""A run file's "notes" reach the reader: the report's A19 (method and
glossary) carries each as a "Data note:" footnote, and the dashboard's
Overview opens with them. Business D's note is the Calgary week only
Meridian masks.

The report test needs the ``report`` extra and the page tests need Node:
both skip without them unless REQUIRE_REPORT=1 / REQUIRE_NODE=1, as in CI.
"""

from __future__ import annotations

import json
import os

import pytest

from dashboard_helpers import ROOT, node, read_page  # noqa: F401  (node is a fixture)
from rapid_mmm.dashboard import build, load_run
from rapid_mmm.report.data import run_notes

D = ROOT / "data" / "business_d" / "report.json"


def d_notes() -> list[str]:
    notes = json.loads(D.read_text(encoding="utf-8"))["notes"]
    assert any("Calgary" in n for n in notes)          # the mask this is for
    return notes


def test_run_notes_reads_text_or_a_list_and_labels_channels():
    assert run_notes({}, {}) == []
    assert run_notes({"notes": "One  note.\n"}, {}) == ["One note."]
    assert run_notes({"notes": ["tv was paused.", ""]}, {"tv": "TV"}) == ["TV was paused."]
    assert run_notes({"notes": ["tv_spots ran; tv didn't."]}, {"tv": "TV", "tv_spots": "TV spots"}) == [
        "TV spots ran; TV didn't."]
    for bad in (3, ["fine", 4], {"a": "b"}):
        with pytest.raises(ValueError, match="notes"):
            run_notes({"notes": bad}, {})


def _build_report():
    required = os.environ.get("REQUIRE_REPORT") == "1"
    for mod in ("reportlab", "pypdf", "fontTools", "pandas"):
        if required:
            __import__(mod)
        else:
            pytest.importorskip(mod)
    from rapid_mmm.report import build_report
    return build_report


def test_d_report_shows_its_note_on_the_method_slide():
    rep = _build_report()(D)
    a19 = next(s for s in rep.slides if s.kicker.startswith("A19 "))
    assert a19.footnotes == [f"Data note: {n}" for n in d_notes()]
    # Only A19: the run's notes aren't repeated elsewhere. v0.12 (approved
    # 2026-12-13): the engine comparison slide has its own data note, on the
    # preprocessed Meridian input.
    others = [s.kicker for s in rep.slides if s is not a19
              and any(f.startswith("Data note:") for f in s.footnotes)]
    assert others == ["MODELS CROSS-CHECKED"]
    cross = next(s for s in rep.slides if s.kicker == "MODELS CROSS-CHECKED")
    assert not set(cross.footnotes) & set(a19.footnotes)


def test_a_run_without_notes_adds_no_footnote():
    build_report = _build_report()
    for run in ("data/business_e/report.json", "data/report.json"):
        a19 = next(s for s in build_report(ROOT / run).slides if s.kicker.startswith("A19 "))
        assert not any(f.startswith("Data note:") for f in a19.footnotes), run


def test_d_overview_opens_with_its_data_note(node, tmp_path):
    assert load_run(D).notes == d_notes()
    vis = read_page(node, build(None, tmp_path, run=D))["tabs"]["overview"]["visible"]
    assert vis[:2] == ["Data note:", d_notes()[0]]


def test_e_overview_has_no_data_note(node, tmp_path):
    page = read_page(node, build(None, tmp_path, run=ROOT / "data" / "business_e" / "report.json"))
    assert not any(t.startswith("Data note") for tab in page["tabs"].values() for t in tab["visible"])
