"""The dashboard's evidence view: each channel's four answers (0.12.1,
docs/design/grades_wording.md, approved 2026-12-21), read on the page as a
reader sees it (tests/js/page_text.js), at desktop and phone widths.

The dashboard keeps grades.json's own wording (the analyst surface,
decided 2026-12-14), with model and channel names as the page's labels;
the buying line and the standing line are the report's.

Needs Node (tests/dashboard_helpers.py): skipped without it unless
REQUIRE_NODE=1, as in CI.
"""

from __future__ import annotations

import re

import pytest

from dashboard_helpers import ROOT, embedded, node, read_page  # noqa: F401  (node is a fixture)
from rapid_mmm.dashboard import build_payload, load_run, write_page
from rapid_mmm.report.answers import STANDING_LINE

E = ROOT / "data" / "business_e" / "report.json"
F = ROOT / "data" / "business_f" / "report_2026-12-19.json"


def _page(tmp_path_factory, run_file, name):
    run = load_run(run_file)
    return write_page(build_payload(run.models, run.labels, run), tmp_path_factory.mktemp(name))


@pytest.fixture(scope="module")
def built_e(tmp_path_factory):
    return _page(tmp_path_factory, E, "e")


@pytest.fixture(scope="module")
def built_f(tmp_path_factory):
    return _page(tmp_path_factory, F, "f")


@pytest.fixture(scope="module")
def page_e(node, built_e):
    return read_page(node, built_e)


def _text(page, tab="grades"):
    return " ".join(page["tabs"][tab]["visible"])


def test_the_evidence_view_shows_online_videos_four_answers(page_e):
    assert page_e["tabs"]["grades"]["title"] == "Evidence grades"
    t = _text(page_e)
    for s in ("Online video · C, Unclear", STANDING_LINE,
              "Move spend at most 5% per quarter (default) until the next step is done.",
              "Did the model pass its checks?", "Can the data separate this channel?", "Do the models agree?",
              "Has a test confirmed it?", "Review: the holdout check wasn't run: the export has no holdout",
              "Set aside", "Start with: refit leaving out the last weeks, and check the forecast for them.",
              "Also needed:"):
        assert s in t, s


def test_the_evidence_view_names_models_and_channels_by_the_pages_labels(page_e):
    t = " ".join(page_e["tabs"]["grades"]["visible"] + page_e["tabs"]["grades"]["collapsed"])
    for key in ("hb_fit", "pymc_likelihood", "meridian_fit", "display_programmatic", "ooh_dooh",
                "streaming_video", " olv"):
        assert key not in t, key
    assert "Hierarchical Bayesian" in t or "HB" in t
    # What was found and the evidence are one click away, never missing.
    assert "ROI is too uncertain in" in t


def test_an_answer_above_the_grade_reads_nothing_needed(node, built_f):
    t = _text(read_page(node, built_f))
    assert "Paid social · B, Likely" in t
    assert "Move up to 15% per quarter (default), in steps, or run a test to unlock more." in t
    # Checks and data are A under a B grade: nothing needed there.
    block = t[t.index("Paid social · B, Likely"):]
    nxt = re.search(r" · [A-D], [A-Z]", block[len("Paid social · B, Likely"):])
    block = block[:len("Paid social · B, Likely") + nxt.start()] if nxt else block  # this card only
    assert block.index("Passed") < block.index("Nothing needed.") < block.index("Do the models agree?")
    # The answers at the grade keep their own fixes: exactly two rows need nothing.
    agree = block[block.index("Do the models agree?"):]
    assert "Nothing needed." not in agree
    assert block.count("Nothing needed.") == 2


def test_the_page_gives_the_reports_steps(built_f):
    """One action is one step, on the page as in the report: F's paid social
    has a single "Next step:" (review finding, 2026-12-21)."""
    g = embedded(built_f)["grades"]["channels"]["social"]
    assert g["steps"] == [["Next step:", "run a geo test on paid social. It would settle which model is closer "
                                         "and confirm the return."]]


def test_the_phone_layout_shows_the_same_words(node, built_e, page_e):
    narrow = read_page(node, built_e, narrow=True)
    assert narrow["tabs"]["grades"]["visible"] == page_e["tabs"]["grades"]["visible"]


def test_the_grade_note_carries_the_standing_line(page_e):
    assert STANDING_LINE in _text(page_e, "channels")


def test_the_payload_carries_the_four_answers_relabelled(built_e):
    g = embedded(built_e)["grades"]["channels"]["olv"]
    assert g["grade_words"] == "Unclear"
    assert [r["question"] for r in g["questions"]] == ["Did the model pass its checks?",
                                                       "Can the data separate this channel?",
                                                       "Do the models agree?", "Has a test confirmed it?"]
    assert all("olv" not in r["fix"] for r in g["questions"])
    assert g["buying_text"] == "Move spend at most 5% per quarter (default) until the next step is done."
