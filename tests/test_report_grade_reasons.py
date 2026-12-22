"""A deep dive's grade text and DATA line agree with what set the grade (v0.12 audit, item 37).

Business C's search and social deep dives said "This channel's spend didn't
change enough on its own" in the grade text and "Its spend varies on its
own" in the DATA line. The data part was A for both: identifiability was C
because the prior part couldn't be assessed (no prior ROI draws). The grade
text now names the part that set the level, and the DATA line reads the
data part, the pairs and the curve check instead of claiming separation by
default.
"""

from __future__ import annotations

import copy
from pathlib import Path

import pytest

pytest.importorskip("pandas")

from rapid_mmm import grades  # noqa: E402
from rapid_mmm.report import appendix  # noqa: E402
from rapid_mmm.report.business import Facts  # noqa: E402
from rapid_mmm.report.data import load  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
C_RUN = ROOT / "data" / "business_c" / "report_2026-12-14.json"
C_HISTORY = ROOT / "data" / "business_c" / "report.json"     # no grades
SPEND_SENTENCE = grades.CLIENT_WORDS["identifiability"]
VARIES = "Its spend varies on its own"


def dives(inp) -> dict:
    f = Facts(inp)
    # Since 0.12.1 a graded deep dive is followed by its four answers' page.
    return {c: s.data for c, s in zip(f.channels, [s for s in appendix.deep_dives(f) if s.kind == "deepdive"])}


def data_line(d) -> str:
    return dict(d["strip"])["DATA"]


@pytest.fixture(scope="module")
def c_inputs():
    return load(C_RUN)


def identifiability_sets(c_inputs, channels=("search", "social")):
    """A copy of business C whose headline for each channel is C, set by
    identifiability on the models where it is C. Before Amendment B
    (2026-12-15) C's search and social were so; since then agreement sets
    them at D, and the report names only what sets a grade."""
    inp = copy.copy(c_inputs)
    inp.grades = copy.deepcopy(c_inputs.grades)
    for ch in channels:
        h = inp.grades["headline"][ch]
        # The grade paragraph is what a grades file from before the four
        # answers shows (0.12.1); with them, the answers' page says it.
        h.pop("questions", None)
        h["roi_grade"] = h["curve_grade"] = "C"
        h["set_by"] = {m: ["identifiability"] for m, v in inp.grades["models"].items()
                       if v["channels"][ch]["components"]["identifiability"]["level"] == "C"}
        assert h["set_by"], ch
    return inp


def test_a_prior_part_that_set_identifiability_is_not_blamed_on_the_spend(c_inputs):
    for c, d in dives(c_inputs).items():
        assert not (SPEND_SENTENCE in d["grade_text"] and data_line(d).startswith(VARIES)), (c, d["grade_text"])
    got = dives(identifiability_sets(c_inputs))
    for c in ("search", "social"):
        assert SPEND_SENTENCE not in got[c]["grade_text"], c
        assert grades.CLIENT_WORDS[grades.IDENT_PRIOR_NOT_ASSESSED] in got[c]["grade_text"], c
        assert data_line(got[c]).startswith(VARIES), c


def test_a_curve_the_spend_levels_cant_trace_is_said_in_the_data_line(c_inputs):
    got = dives(c_inputs)
    # Search and TV ran at too few spend levels (curve_identifiable false); social didn't.
    assert appendix.FEW_LEVELS in data_line(got["search"])
    assert appendix.FEW_LEVELS in data_line(got["tv"])
    assert appendix.FEW_LEVELS not in data_line(got["social"])


def test_a_data_part_that_set_identifiability_keeps_the_spend_sentence(c_inputs):
    inp = identifiability_sets(c_inputs, ("social",))
    for m in inp.grades["models"].values():
        ident = m["channels"]["social"]["components"]["identifiability"]
        ident["value"]["within_geo_cv"] = 0.05          # below the 0.10 threshold
        ident["value"]["data_part"] = "C"
        ident["value"]["prior_part"] = {"level": "A", "reason": ""}
        ident["level"] = "C"
    d = dives(inp)["social"]
    assert SPEND_SENTENCE in d["grade_text"]
    assert not data_line(d).startswith(VARIES)
    assert data_line(d).startswith(appendix.LITTLE_VARIATION)


def a16(inp) -> str:
    return appendix.data_checks(Facts(inp)).headline


def edited(c_inputs, change) -> object:
    inp = copy.copy(c_inputs)
    inp.grades = copy.deepcopy(c_inputs.grades)
    for m in inp.grades["models"].values():
        for ch, entry in m["channels"].items():
            change(ch, entry)
    return inp


def test_a16_counts_every_data_limit_not_only_the_pairs(c_inputs):
    # Item 38: business C has no pairs, but search's and TV's curves are
    # capped for too few spend levels, so the data does hold grades back.
    head = a16(c_inputs)
    assert "doesn't hold" not in head and "None of" not in head, head
    assert head.startswith("The data holds back two of three channels"), head
    assert "too few spend levels" in head and "search" in head.lower() and "TV" in head, head


def test_a16_says_nothing_holds_back_only_when_nothing_does(c_inputs):
    def clean(ch, entry):
        entry["curve_identifiable"] = True
    assert a16(edited(c_inputs, clean)).startswith("None of the three channels is held back by its data")


def test_a16_names_little_variation_and_blocked_data(c_inputs):
    def low_cv(ch, entry):
        entry["curve_identifiable"] = True
        if ch == "social":
            entry["components"]["identifiability"]["value"].update(within_geo_cv=0.05, data_part="C")
    head = a16(edited(c_inputs, low_cv))
    social = c_inputs.label("social")
    assert head.startswith(f"The data holds back one of three channels: {social}'s spend didn't vary enough"), head
    blocked = edited(c_inputs, lambda ch, entry: None)
    blocked.grades["data_blocked"] = [{"check": "structure.dates", "finding": "Two rows share a date."}]
    assert a16(blocked).startswith("The data failed a basic check"), a16(blocked)


def test_without_grades_the_data_line_claims_nothing():
    for c, d in dives(load(C_HISTORY)).items():
        assert data_line(d).startswith(appendix.NOT_CHECKED), (c, data_line(d))
