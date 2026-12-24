"""The client report (stage 1a): the slide model, its honesty rules, and the
HTML and PDF drawn from it.

Needs the ``report`` extra. CI installs it and sets REQUIRE_REPORT=1, so
these tests can't skip there.

Snapshots of each business's slide model are in tests/data/report/. To
rewrite them after a deliberate change, run with UPDATE_REPORT_SNAPSHOTS=1
and review the diff.
"""

from __future__ import annotations

import builtins
import hashlib
import json
import math
import os
import re
from collections import Counter
from html import unescape
from pathlib import Path

import pytest

REQUIRED = os.environ.get("REQUIRE_REPORT") == "1"
for _mod in ("reportlab", "pypdf", "fontTools", "pandas"):
    if REQUIRED:
        __import__(_mod)
    else:
        pytest.importorskip(_mod)

from rapid_mmm.errors import UserValueError  # noqa: E402
from rapid_mmm.report import build_report, render  # noqa: E402
from rapid_mmm.report import data as rdata  # noqa: E402
from rapid_mmm.report import fmt, rules  # noqa: E402
from rapid_mmm.report.html import render_html  # noqa: E402
from rapid_mmm.report.model import texts  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SNAP = ROOT / "tests" / "data" / "report"
# v0.12: business_c is the current, graded run (workspace.json's report_run);
# business_c_history is the earlier, ungraded run kept with its failing hb.
RUNS = {"sample_a": "data/report.json", "business_c": "data/business_c/report_2026-12-14.json",
        "business_c_history": "data/business_c/report.json",
        "business_d": "data/business_d/report.json", "business_e": "data/business_e/report.json",
        "business_f": "data/business_f/report_2026-12-19.json"}


@pytest.fixture(scope="module")
def reports():
    return {k: build_report(ROOT / v) for k, v in RUNS.items()}


@pytest.fixture(scope="module")
def e_files(tmp_path_factory, reports):
    out = tmp_path_factory.mktemp("report_e")
    return render(reports["business_e"], out, formats=("html", "pdf"), stem="e")


# ---------- formatting ----------

def test_fmt_rounds_half_up_and_compacts():
    assert fmt.compact(75_550_000) == "75.6M"
    assert fmt.compact(242_400_000) == "242M"
    assert fmt.compact(966_000) == "966k"
    assert fmt.ratio(2.345) == "2.35"          # half up, not banker's
    assert fmt.pct(0.125) == "13%"
    assert fmt.tick(4_000_000) == "4M"
    assert fmt.change(0.32) == "+32%"
    assert fmt.ratio_range(1.92, 2.65) == "1.92–2.65"


# ---------- honesty rules ----------

def _sentences(s: str) -> list[str]:
    return [x for x in re.split(r"(?<=[.;!?])\s+", s) if x]


def test_no_absolute_words_beside_a_d_grade(reports):
    """A sentence naming a D-graded channel never says "clearly" (or another
    absolute); it names the channel's grade, "graded Unreliable (D)"."""
    for name, rep in reports.items():
        inp = rdata.load(ROOT / RUNS[name])
        if not inp.models or not inp.grades:
            continue
        d_labels = [inp.label(c) for c in inp.channels() if inp.grade(c) == "D"]
        for s in rep.slides:
            for t in texts(s):
                for sent in _sentences(t):
                    low = sent.lower()
                    if any(lab.lower() in low for lab in d_labels):
                        hit = [w for w in rules.ABSOLUTES if re.search(rf"\b{w}\b", low)]
                        assert not hit, (name, s.kind, sent)


def test_absolute_check_can_fail():
    sent = "TV clearly drives sales."
    assert [w for w in rules.ABSOLUTES if re.search(rf"\b{w}\b", sent.lower())] == ["clearly"]


OLD_GRADE_WORDS = re.compile(r"decision-grade|\bdirectional answers?\b|\bUsable\b|\bDirectional\b", re.I)
# "likely" is grade B's word: C's hedge is "probably", so a lower-case
# "likely" is the old hedge ("most likely value" is a chart label).
OLD_HEDGE = re.compile(r"(?<!most )\blikely\b")
_WORD = "|".join(rules.GRADE_NAME[g] for g in "ABCD")
# A grade said in a sentence ("graded Unreliable (D)", the deep dive's
# "; Unclear (C)."), in brackets after a name ("(graded Unreliable, D)"),
# or letter first ("is graded C, Unclear", "Grade C, Unclear.").
_GRADED = re.compile(rf"(?P<tag>\(graded (?P<w1>{_WORD}), (?P<l1>[A-D])\))"
                     rf"|(?:graded )?\b(?P<w2>{_WORD}) \((?P<l2>[A-D])\)"
                     rf"|\b(?:graded|Grade) (?P<l3>[A-D]), (?P<w3>{_WORD})\b")
_COUNT = re.compile(r"\b(?P<n>\w+) (?:of the \w+ (?:are|is) |channels? )(?:graded )?$|\ball of them are (?:graded )?$")
_NUMBER = {w: i for i, w in enumerate(["no", "one", "two", "three", "four", "five", "six", "seven", "eight",
                                        "nine", "ten"])}


def _label_spans(low: str, labels) -> list[tuple[int, int, str]]:
    """Where each label stands, word-bounded; a label inside a longer one
    there ("TV" in "Connected TV") is the longer one's."""
    spans = [(m.start(), m.end(), lab) for lab in labels
             for m in re.finditer(rf"(?<![\w-]){re.escape(lab.lower())}(?![\w-])", low)]
    return [sp for sp in spans if not any(o[0] <= sp[0] and sp[1] <= o[1] and o != sp for o in spans)]


def grade_word_mismatches(sentence: str, grade_of: dict[str, str], subject: str | None = None) -> list:
    """Every grade a sentence names, against the grades. The word must be
    its letter's, and every channel it is said of must have that grade: a
    bracketed tag is said of the name right before it; any other form of
    every channel named since the previous grade or ", and " (a list: "TV
    and CRM are graded …"); with none named, of the slide's own channel
    (``subject``), or of a count ("four of the six are"), which can't be
    more than the run's channels with that grade. A grade said of nothing
    is reported too, so a new form can't pass unread."""
    bad = []
    low = sentence.lower()
    spans = _label_spans(low, grade_of)
    prev = 0
    for m in _GRADED.finditer(sentence):
        word = m.group("w1") or m.group("w2") or m.group("w3")
        letter = m.group("l1") or m.group("l2") or m.group("l3")
        if rules.GRADE_NAME[letter] != word:
            bad.append((word, letter, "word and letter differ"))
        cut = max(prev, low.rfind(", and ", 0, m.start()) + 1)
        seg = [lab for a, b, lab in spans if cut <= a and b <= m.start()]
        if m.group("tag"):
            seg = seg[-1:]
        if not seg and subject:
            seg = [subject]
        if not seg:
            c = _COUNT.search(low[cut:m.start()])
            if c and c.group("n") in _NUMBER or (c and c.group("n") is None):
                n = _NUMBER.get(c.group("n"), 1) if c.group("n") else 1
                have = sum(g == letter for g in grade_of.values())
                if n > have:
                    bad.append((c.group(0).strip(), word, letter, f"only {have} channels have {letter}"))
            else:
                bad.append((word, letter, "said of no channel"))
        for lab in seg:
            if grade_of[lab] != letter:
                bad.append((lab, word, letter, f"its grade is {grade_of[lab]}"))
        prev = m.end()
    return bad


def _slide_channel(s, grade_of) -> str | None:
    """A deep dive (and its grade page) is about the channel its headline
    starts with."""
    if not s.kicker.startswith("CHANNEL DEEP DIVE"):
        return None
    starts = [lab for lab in grade_of if s.headline.lower().startswith(lab.lower())]
    return max(starts, key=len, default=None)


def test_no_slide_calls_a_channel_by_another_grade(reports):
    """0.12.1: a slide names a channel's grade only by its own word and
    letter (Confident A, Likely B, Unclear C, Unreliable D). Before, "not
    decision-grade" stood for grades below A, and the old words
    (decision-grade, usable, directional) stood beside the new ones."""
    checked = 0
    for name, rep in reports.items():
        inp = rdata.load(ROOT / RUNS[name])
        if not inp.models:
            continue
        grade_of = {inp.label(c): inp.grade(c) for c in inp.channels()}
        for s in rep.slides:
            if s.kicker.startswith("A17"):   # "usable with caution" is the health standard's
                continue
            subject = _slide_channel(s, grade_of)
            for t in texts(s):
                assert not OLD_GRADE_WORDS.search(t), (name, s.kicker, t)
                assert not OLD_HEDGE.search(t), (name, s.kicker, t)
                for sent in _sentences(t):
                    checked += len(_GRADED.findall(sent))
                    assert not grade_word_mismatches(sent, grade_of, subject), (name, s.kicker, sent)
    assert checked > 40, checked


def test_the_grade_word_check_can_fail():
    grade_of = {"TV": "C", "Search": "D", "CRM": "D", "Connected TV": "D"}
    bad = grade_word_mismatches
    assert bad("TV returns 2.1 per $1, but it is graded Unreliable (D).", grade_of)
    assert bad("Search is graded Unclear (D).", grade_of)
    assert bad("Most moves are on TV (graded Unreliable, D) and search (graded Unreliable, D).", grade_of)
    assert not bad("Most moves are on TV (graded Unclear, C) and search (graded Unreliable, D).", grade_of)
    assert not bad("TV is graded C, Unclear: the four questions behind it.", grade_of)
    # every channel of a list, not only the nearest
    assert bad("TV and CRM are graded Unreliable (D).", grade_of)
    assert bad("TV, Search and CRM clear breakeven, but are graded Unreliable (D).", grade_of)
    assert not bad("Search probably clears breakeven, and CRM does too but is graded Unreliable (D).", grade_of)
    # a count can't be more than the channels with that grade
    assert bad("Four of the six are graded Unreliable (D): test before moving.", grade_of)
    assert not bad("Three of the six are graded Unreliable (D): test before moving.", grade_of)
    # no channel named: the slide's own, or nothing (reported)
    assert bad("Returns are flattening, but this channel is graded Unreliable (D).", grade_of, subject="TV")
    assert not bad("Returns are flattening, but this channel is graded Unreliable (D).", grade_of, subject="CRM")
    assert bad("Returns are flattening, but graded Unreliable (D).", grade_of)
    # a label inside a longer one
    assert not bad("Connected TV is graded Unreliable (D).", grade_of)
    assert bad("Connected TV is graded Unclear (C).", grade_of)
    assert OLD_GRADE_WORDS.search("but it is not decision-grade")
    assert OLD_HEDGE.search("TV likely clears breakeven") and not OLD_HEDGE.search("most likely value")


def test_no_jargon_in_the_business_section(reports):
    for name, rep in reports.items():
        for s in rep.slides:
            if s.section != "business":
                continue
            for t in texts(s):
                low = t.lower()
                assert not [j for j in rules.JARGON if j in low], (name, s.kind, t)


def test_a_failed_model_is_never_shown(reports):
    e = reports["business_e"]
    assert e.meta["left_out"] == {"meridian_calibrated": "FAIL"}
    assert "meridian_calibrated" not in e.meta["models"]
    # meta lists what was left out (never drawn); no slide mentions it.
    blob = " ".join(t for s in e.slides for t in texts(s))
    assert "calibrated" not in blob.lower()


@pytest.fixture(scope="module")
def e_all_fail(tmp_path_factory):
    """A copy of business E (truth file left behind) with every export's
    max R-hat set to 1.20, above the shared standard's FAIL line of 1.05."""
    import shutil
    src = ROOT / "data" / "business_e"
    dst = tmp_path_factory.mktemp("e_all_fail") / "business_e"
    shutil.copytree(src, dst, ignore=shutil.ignore_patterns("*truth*", "*.pkl", "*model*.nc", "hb_model"))
    run = json.loads((dst / "report.json").read_text(encoding="utf-8"))
    for m in run["models"].values():
        info = dst / m["export"] / "model_info.json"
        j = json.loads(info.read_text(encoding="utf-8"))
        j["health"]["max_r_hat"] = 1.20
        info.write_text(json.dumps(j), encoding="utf-8")
    return dst / "report.json"


def test_a_model_with_unknown_health_is_left_out_and_named(tmp_path):
    """v0.12 sweep: an export with no diagnostics used to be averaged into
    every number as UNKNOWN. Now it is left out and named on A17."""
    import shutil
    dst = tmp_path / "business_e"
    shutil.copytree(ROOT / "data" / "business_e", dst,
                    ignore=shutil.ignore_patterns("*truth*", "*.pkl", "*model*.nc", "hb_model"))
    run = json.loads((dst / "report.json").read_text(encoding="utf-8"))
    info = dst / run["models"]["hb_fit"]["export"] / "model_info.json"
    j = json.loads(info.read_text(encoding="utf-8"))
    j.pop("health")
    info.write_text(json.dumps(j), encoding="utf-8")
    d = build_report(dst / "report.json")
    assert d.meta["left_out"]["hb_fit"] == "UNKNOWN"
    assert "hb_fit" not in d.meta["models"]
    (a17,) = [s for s in d.slides if s.kicker == "A17 · MODEL HEALTH"]
    rows = [[c["t"] for c in r["cells"]] for r in a17.data["rows"]]
    assert any(r[1] == "UNKNOWN" and "Health unknown" in r[2] for r in rows), rows
    assert "no health checks to judge" in a17.headline


def test_no_returns_when_no_model_passes(e_all_fail):
    d = build_report(e_all_fail)
    assert d.meta["models"] == []
    assert set(d.meta["left_out"]) == {"hb_fit", "pymc_likelihood", "meridian_fit", "meridian_calibrated"}
    assert set(d.meta["left_out"].values()) == {"FAIL"}
    assert [s.kind for s in d.slides] == ["cover", "questions"]
    words = " ".join(t for s in d.slides for t in texts(s))
    # No money, ratio or percentage anywhere: only counts and the period.
    assert not re.search(r"\$|\d+\.\d|\d%|per \$1|return(s)? [\d$]", words), words


def test_profit_is_always_labelled_with_the_margin(reports):
    for name, rep in reports.items():
        if not rep.meta["models"]:
            continue
        m = fmt.pct(rep.meta["margin"])
        for s in rep.slides:
            blob = " ".join(texts(s))
            if "profit" in blob.lower() and s.kind not in ("agenda", "cover", "questions", "roadmap", "top10",
                                                             "executive", "experiments"):
                assert f"{m} margin" in blob, (name, s.kind)


def test_the_truth_file_is_never_opened(monkeypatch):
    opened = []
    real_open = builtins.open
    real_read = Path.read_text

    def watch(f, *a, **k):
        opened.append(str(f))
        return real_open(f, *a, **k)

    def watch_read(self, *a, **k):
        opened.append(str(self))
        return real_read(self, *a, **k)
    monkeypatch.setattr(builtins, "open", watch)
    monkeypatch.setattr(Path, "read_text", watch_read)
    build_report(ROOT / RUNS["business_e"])
    assert opened, "the watcher saw nothing, so it can't catch a truth read"
    assert not [p for p in opened if "truth" in p.lower()]


def test_the_guard_refuses_a_truth_path():
    with pytest.raises(rdata.TruthFileRefused):
        rdata.read_json(ROOT / "data" / "business_e" / "truth.json")


def test_illustrative_banner_exactly_when_validation_is_absent(reports):
    e = reports["business_e"]
    inp = rdata.load(ROOT / RUNS["business_e"])
    assert inp.validation is None
    banners = [s.kicker for s in e.slides if s.banner]
    # The waterfall (stage 1a), and A10 and A14 (stage 1b: their exports are stage 2).
    assert banners == ["WHY REVENUE CHANGED", "A10 · PRICE, PROMOTION & AVAILABILITY", "A14 · RETURNS BY CREATIVE"]


# ---------- slide order against the reference ----------

def test_e_follows_the_reference(reports):
    """Report plan section 8: E's kickers are the reference's 53 slides', in
    order, with A7b (engine allocation agreement) inserted after A7. The
    cover and the appendix divider carry no kicker in the reference."""
    ref = (ROOT / "docs" / "design" / "report_reference.html").read_text(encoding="utf-8")
    secs = re.findall(r'<section class="slide[^"]*">(.*?)</section>', ref, re.S)
    assert len(secs) == 53
    kick = []
    for s in secs:
        m = re.search(r'class="kicker[^"]*"[^>]*>(.*?)<', s)
        kick.append(unescape(m.group(1)) if m else None)
    a7 = kick.index("A7 · SCENARIOS · ALL REGIONS, BY CHANNEL")
    kick.insert(a7 + 1, "A7b · DO THE ENGINES AGREE ON THE ALLOCATION?")
    # 0.12.1 (grades_wording.md): each graded deep dive is followed by its
    # four answers, a page the reference doesn't have.
    kick = [x for k in kick for x in ([k, f"{k} · THE GRADE"] if k and k.startswith("CHANNEL DEEP DIVE") else [k])]
    mine = [s.kicker for s in reports["business_e"].slides]
    assert len(mine) == len(kick)
    assert [m for m, k in zip(mine, kick) if k is not None] == [k for k in kick if k is not None]
    assert [s.kind for s, k in zip(reports["business_e"].slides, kick) if k is None] == ["cover", "divider"]


def _diverge(rep):
    return next(s for s in rep.slides if s.kind == "diverge")


def test_the_cross_check_reads_each_channel_as_its_grade_does(reports):
    """Business E's TV ranges overlap by less than half, so since Amendment B
    (2026-12-15) its grade calls the comparison inconclusive, not Meridian
    apart; the cross-check slide says the same, in the headline and on TV's
    row. An outlier is named in the regraded copies below."""
    s = _diverge(reports["business_e"])
    assert s.headline == "The models agree on radio & print; on the rest the comparison is inconclusive."
    tags = {r["channel"]: r["tag"][0] for r in s.data["rows"]}
    assert tags["TV"] == "inconclusive" and tags["Radio & print"] == "agree"
    assert "not compared" not in tags.values()


def _e_regraded(tmp, unknown_search_outlier):
    """A copy of business E (truth file left behind) whose grades say
    PyMC-Marketing is TV's outlier and no channel agrees; optionally search's
    outlier is a model the run doesn't hold."""
    import shutil
    dst = tmp / "business_e"
    shutil.copytree(ROOT / "data" / "business_e", dst,
                    ignore=shutil.ignore_patterns("*truth*", "*.pkl", "*model*.nc", "hb_model"))
    g = json.loads((dst / "grades.json").read_text(encoding="utf-8"))
    for m in g["models"].values():
        for ch, c in m["channels"].items():
            v = (c.get("components") or {}).get("agreement", {}).get("value")
            if not v:
                continue
            if ch == "tv":      # since Amendment B, E's own TV verdict is inconclusive
                v.update(verdict="outlier", outlier="pymc_likelihood")
            elif ch == "search" and unknown_search_outlier:
                v.update(verdict="outlier", outlier="robyn_fit")
            elif v.get("verdict") == "agree":
                v["verdict"] = "inconclusive"
    (dst / "grades.json").write_text(json.dumps(g), encoding="utf-8")
    return build_report(dst / "report.json")


def test_the_deep_dive_shows_the_deciding_cap_and_the_others(tmp_path):
    """A channel graded C by one cap, with a looser B cap also applying: its
    deep dive says what holds the grade and lists the other cap after it."""
    import shutil
    from grade_changes import TWO_CAPS_ALSO, TWO_CAPS_MAIN, give_two_caps
    dst = tmp_path / "business_e"
    shutil.copytree(ROOT / "data" / "business_e", dst,
                    ignore=shutil.ignore_patterns("*truth*", "*.pkl", "*model*.nc", "hb_model"))
    g = give_two_caps(json.loads((dst / "grades.json").read_text(encoding="utf-8")), "tv")
    # Since 0.12.1 a headline with the four answers shows them on its own
    # page; this paragraph is what a grades file from before them shows.
    g["headline"]["tv"].pop("questions")
    (dst / "grades.json").write_text(json.dumps(g), encoding="utf-8")
    rep = build_report(dst / "report.json")
    tv = [s for s in rep.slides if s.kind == "deepdive" and s.headline.startswith("TV")]
    assert len(tv) == 1 and tv[0].data["grade"] == "C", [s.headline for s in rep.slides if s.kind == "deepdive"]
    from rapid_mmm.grades import client_words
    assert (f"What limits this grade: {client_words(TWO_CAPS_MAIN)} "
            f"Also holding it back: {client_words(TWO_CAPS_ALSO)}"
            in tv[0].data["grade_text"]), tv[0].data["grade_text"]


# v0.12, approved 2026-12-14: client slides speak the client wording. These
# terms belong to the analyst surfaces (grades.json, MCP, dashboard).
# The two labels are banned with their colon: "Grades are set by fixed rules"
# (A19) is plain English, not the analyst label.
# Added 2026-12-14 (item 2): "run" as a noun (this run, the run, the run's,
# run file; "run a test" and "runs in flights" are plain English), "draws"
# and "agreement rule". The analyst-facing error messages aren't slides.
ANALYST_TERMS = [r"\bkb\b", r"\bESS\b", r"R-hat", r"not assessed", r"holdout export", r"Set by:",
                 r"Also limited by:", r"held-back", r"\b(?:this|the|each|that) run(?:'s)?\b(?! (?:a|the)\b)",
                 r"\brun files?\b", r"\bdraws?\b", r"agreement rule",
                 # file names and hashes (v0.12): they belong to the run notes and analyst surfaces
                 r"\b[\w.-]+\.(?:csv|json|xlsx?|pkl|nc|npz|parquet|md|txt)\b", r"\b[0-9a-f]{10,64}\b"]
# Added 2026-12-21 (grades PR 2, docs/design/grades_wording.md): the model's
# own terms for what the four answers say in plain words.
MODEL_TERMS = [r"identifiab", r"posterior", r"calibrat", r"\bpriors?\b"]
ANALYST_TERMS += MODEL_TERMS
# A17 and A19 explain R-hat, so they may name it (item D, approved 2026-12-14).
MAY_NAME_RHAT = ("A17 · MODEL HEALTH", "A19 · METHOD & GLOSSARY")
# A19 is the glossary: it may name the model's terms too (2026-12-21).
MAY_NAME_MODEL_TERMS = ("A19 · METHOD & GLOSSARY",)


def analyst_terms_on(rep) -> list[tuple[str, str, str]]:
    hits = []
    for s in rep.slides:
        for t in texts(s):
            for term in ANALYST_TERMS:
                if term == "R-hat" and s.kicker in MAY_NAME_RHAT:
                    continue
                if term in MODEL_TERMS and s.kicker in MAY_NAME_MODEL_TERMS:
                    continue
                if re.search(term, t, 0 if term == r"\bESS\b" else re.I):
                    hits.append((s.kicker, term, t[:120]))
    return hits


@pytest.mark.parametrize("name", list(RUNS))
def test_no_analyst_term_reaches_a_client_slide(reports, name):
    assert analyst_terms_on(reports[name]) == []


def test_the_analyst_term_check_catches_one():
    from rapid_mmm.report.model import Report, Slide
    bad = Slide("deepdive", "appendix", "A8 · TV", "TV", "r", data={"grade_text": "Set by: kb."})
    rhat = Slide("table", "appendix", "A17 · MODEL HEALTH", "h", "r", data={"t": "Max R-hat 1.02, ESS 90"})
    run = Slide("table", "appendix", "A7 · X", "h", "r",
                data={"t": "This run has no grades; the agreement rule on 200 draws.",
                      "ok": "Run a test. TV runs in flights. Re-run the models. Of four tests run, one."})
    files = Slide("diverge", "business", "MODELS CROSS-CHECKED", "h", "r",
                  data={"t": "Data note: fitted on meridian_weekly.csv (a5d950579b22).",
                        "ok": "Revenue was 1.62M in 2026; G01 grew 12%."})
    model = Slide("table", "appendix", "A15 · X", "h", "r",
                  data={"t": "Set aside before calibration; the prior and posterior show identifiability.",
                        "ok": "The test wasn't used to adjust the models. Priority: TV."})
    glossary = Slide("panels", "appendix", "A19 · METHOD & GLOSSARY", "h", "r", data={"t": "A prior is ..."})
    hits = analyst_terms_on(Report(meta={}, slides=[bad, rhat, run, files, model, glossary]))
    assert {(k, t) for k, t, _ in hits} == {("A8 · TV", "Set by:"), ("A8 · TV", r"\bkb\b"),
                                           ("A15 · X", r"identifiab"), ("A15 · X", r"posterior"),
                                           ("A15 · X", r"calibrat"), ("A15 · X", r"\bpriors?\b"),
                                           ("A17 · MODEL HEALTH", r"\bESS\b"),
                                           ("A7 · X", ANALYST_TERMS[8]), ("A7 · X", r"\bdraws?\b"),
                                           ("A7 · X", r"agreement rule"),
                                           ("MODELS CROSS-CHECKED", ANALYST_TERMS[12]),
                                           ("MODELS CROSS-CHECKED", ANALYST_TERMS[13])}


def test_every_grade_reason_has_client_wording_and_an_unknown_one_stops_the_report():
    from rapid_mmm.errors import InternalError
    from rapid_mmm.grades import CLIENT_WORDS, client_words
    for g in ("business_d", "business_e"):
        grades = json.loads((ROOT / "data" / g / "grades.json").read_text(encoding="utf-8"))
        for m in grades["models"].values():
            for row in (m.get("channels") or {}).values():
                for r in (row.get("set_by") or []) + (row.get("also_limited_by") or []):
                    assert client_words(r)
    assert client_words("convergence not assessed: no sampler status") != client_words(
        "agreement not assessed: meridian_11c was fitted on a preprocessed file")
    assert all(w.endswith(".") for w in CLIENT_WORDS.values())
    with pytest.raises(InternalError, match="no client wording"):
        client_words("a reason nobody wrote")


def test_an_outlier_with_nothing_agreeing_ends_on_the_test(tmp_path):
    s = _diverge(_e_regraded(tmp_path, False))
    assert s.headline == ("PyMC-Marketing sits apart from the other models on TV: "
                          "a test, not a model, has to decide.")
    assert {r["channel"]: r["tag"][0] for r in s.data["rows"]}["TV"] == "PyMC-Marketing apart"


def test_an_outlier_the_run_doesnt_hold_reads_diverge(tmp_path):
    """An outlier model the run doesn't hold can't be named, so that
    channel reads "diverge" and the headline leads with the divergence."""
    s = _diverge(_e_regraded(tmp_path, True))
    tags = {r["channel"]: r["tag"][0] for r in s.data["rows"]}
    assert tags["TV"] == "PyMC-Marketing apart" and tags["Paid search"] == "diverge"
    assert s.headline.startswith("The models diverge on paid search:")


def test_headlines_name_their_rule(reports):
    for rep in reports.values():
        for s in rep.slides:
            assert s.headline_rule and s.headline


# ---------- snapshots ----------

def _close(a, b, path="") -> list[str]:
    if isinstance(a, float) or isinstance(b, float):
        ok = isinstance(a, (int, float)) and isinstance(b, (int, float)) and math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-12)
        return [] if ok else [f"{path}: {a!r} != {b!r}"]
    if isinstance(a, dict) and isinstance(b, dict):
        if set(a) != set(b):
            return [f"{path}: keys {sorted(set(a) ^ set(b))}"]
        return [m for k in a for m in _close(a[k], b[k], f"{path}.{k}")]
    if isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            return [f"{path}: length {len(a)} != {len(b)}"]
        return [m for i, (x, y) in enumerate(zip(a, b)) for m in _close(x, y, f"{path}[{i}]")]
    return [] if a == b else [f"{path}: {a!r} != {b!r}"]


def test_the_engine_comparison_slide_names_a_derived_or_preprocessed_input(reports):
    """v0.12: a model fitted on a derived or preprocessed file is named in the
    data note of the slide that compares engines, not only in the run file."""
    notes = {k: [n for s in rep.slides if s.kind == "diverge" for n in s.footnotes
                 if n.startswith("Data note:")] for k, rep in reports.items()}
    # v0.12: client wording, without the file names and hashes the notes had.
    (d,) = notes["business_d"]
    assert d.startswith("Data note: Meridian's input was prepared from the same data with these changes:")
    assert "0.05% of revenue" in d
    (c,) = notes["business_c"]
    assert c == "Data note: Meridian's input was rebuilt from the same data and checked."
    assert notes["business_e"] == []      # E's three fits read one file


def _grade_marks(x) -> list:
    """Every chip or grade value a slide's data draws."""
    if isinstance(x, dict):
        return [v for k, v in x.items() if k in ("chip", "grade") and isinstance(v, str)] \
            + [m for v in x.values() for m in _grade_marks(v)]
    if isinstance(x, list):
        return [m for v in x for m in _grade_marks(v)]
    return []


UNGRADED_NEVER = ("graded A", "graded B", "graded C", "graded D", "grade A", "grade B",
                  "grade C", "grade D", "used in the grades", "Used as evidence in the grades",
                  "the one the grades use", "likely returns",
                  # 0.12.1: C's hedge and the grade forms the slides now use
                  "probably returns", "probably leads", "probably drove", "probably clear",
                  "is probably the strongest", *(f"graded {rules.GRADE_NAME[g]}" for g in "ABCD"))


@pytest.mark.parametrize("name", ["sample_a", "business_c_history"])
def test_a_run_without_grades_says_not_graded_and_shows_no_grade(reports, name):
    """v0.12 (HIGH 23-25, 28, 32): a run with no grades file never shows a
    grade letter or claims a test is used in the grades. Before, a missing
    grade became a C chip, "likely" claims and "used" in the register."""
    rep = reports[name]
    marks = [m for s in rep.slides for m in _grade_marks(s.data)]
    assert marks and set(marks) <= {rules.NOT_GRADED}, (name, sorted(set(marks)))
    for s in rep.slides:
        for t in texts(s):
            assert not any(p in t for p in UNGRADED_NEVER), (name, s.kicker, t)
        if rules.NOT_GRADED in _grade_marks(s.data):
            assert rules.NOT_GRADED_NOTE in s.footnotes, (name, s.kicker)
    cover = rep.slides[0]
    assert any("aren't graded" in t for t in texts(cover)), name
    for s in rep.slides:
        for row in s.data.get("rows") or []:
            if isinstance(row, dict) and row.get("status"):
                assert row["status"] != "USED", (name, s.kicker, row)
    flagged = [t for s in rep.slides for t in texts(s) if t == "not graded: test first"]
    assert flagged, name


@pytest.mark.parametrize("name", list(RUNS))
def test_a_finding_without_a_grade_reads_not_graded_and_says_why(reports, name):
    """v0.12: a top-10 finding that isn't one channel's claim (media as a
    whole, the regions, the tests) has no grade. Its chip drew an
    unexplained "•"; it is now "–" (not graded), and the note that explains
    it is drawn on the slide."""
    from rapid_mmm.report.draw import lay_out
    from rapid_mmm.report.layout import Canvas

    (s,) = [s for s in reports[name].slides if s.kind == "top10"]
    grades_ = [x["grade"] for x in s.data["findings"]]
    assert None not in grades_ and rules.NOT_GRADED in grades_, (name, grades_)
    graded = any(g != rules.NOT_GRADED for g in grades_)
    note = rules.NOT_GRADED_FINDING_NOTE if graded else rules.NOT_GRADED_NOTE
    assert s.footnotes == [note], (name, s.footnotes)
    prims = [p for p in lay_out(s) if p["t"] == "text"]
    chips = [p["s"] for p in prims if p["fill"] == "#FFFFFF" and p["w"] == "xb"]    # chip labels
    assert chips == grades_, (name, chips)
    drawn = " ".join(p["s"] for p in prims)
    assert "•" not in drawn
    assert "carry no evidence grade" in drawn if graded else "no evidence grades for these channels" in drawn
    c = Canvas()
    c.chip(0, 0, None)
    assert [p["s"] for p in c.prims if p["t"] == "text"] == [rules.NOT_GRADED]


def test_a_channel_without_a_grade_in_a_graded_run_gets_the_channel_note():
    """In a graded run a channel can still have no grade (no model passes for
    it). Its top-10 chip is "–" too, and the slide explains it with the
    channel note, not only the note for findings about media as a whole."""
    from rapid_mmm.report import business

    inp = rdata.load(ROOT / RUNS["business_c"])
    inp.grades = json.loads(json.dumps(inp.grades))
    for h in inp.grades["headline"].values():
        h.update(roi_grade=None, curve_grade=None, note="no model passes health")
    (s,) = [s for s in business.build(inp)[0] if s.kind == "top10"]
    assert s.footnotes == [rules.NOT_GRADED_FINDING_NOTE, rules.NOT_GRADED_NOTE], s.footnotes


def test_a_grades_file_for_other_models_stops_the_report(tmp_path):
    """v0.12: a run's grades must grade the run's own exports. Business C's
    grades with hb_before in place of the tuned refit stop the build, naming
    both; the committed runs (C's folder-relative paths, D's and E's
    repo-relative ones) load in the fixture above."""
    run = ROOT / "data" / "business_c" / "report_2026-12-14.json"
    g = json.loads((run.parent / "grades.json").read_text(encoding="utf-8"))
    g["models"]["hb"]["export"] = "hb_before"
    bad = tmp_path / "grades.json"
    bad.write_text(json.dumps(g), encoding="utf-8")
    with pytest.raises(UserValueError) as e:
        rdata.load(run, overrides={"grades": str(bad)})
    msg = str(e.value)
    assert "only in the run: hb_tuned_2026-12-13" in msg and "only in the grades: hb_before" in msg
    assert "remove the run file's grades key" in msg


def test_a16_headline_reads_for_no_one_or_several_pairs(reports):
    """v0.12: business C has no channel pair, and A16 read "no of three
    channels move with others". v0.12 audit item 38: the heading counts
    every data limit, not only pairs, so C's reads that two curves are held
    back by too few spend levels (it said nothing held the data back)."""
    heads = {k: [s.headline for s in r.slides if s.kicker == "A16 · DATA CHECKS"] for k, r in reports.items()}
    (c,) = heads["business_c"]
    assert c.startswith("The data holds back two of three channels: TV and paid search ran at too few "
                        "spend levels"), c
    assert "moves with" not in c, c
    for k, hs in heads.items():
        for h in hs:
            assert " no of " not in h, (k, h)
            if ": one of " in h:
                assert "channels moves with others" in h, (k, h)


def test_a14_says_its_grade_chips_are_examples(reports):
    """v0.12: A14's B/C chips are examples; its banner says so on the slide
    and names creative-level data (it named the driver-contribution export)."""
    for k, r in reports.items():
        for s in r.slides:
            if s.kicker == "A14 · RETURNS BY CREATIVE":
                assert s.banner and "values and grades are examples" in s.banner, (k, s.banner)
                assert "creative-level data" in s.banner and "driver-contribution" not in s.banner, (k, s.banner)


def _chip_and_heading(slide):
    from rapid_mmm.report.draw import lay_out
    prims = lay_out(slide)
    (chip,) = [p for p in prims if p["t"] == "rect" and p["w"] == p["h"] == 26
               and abs(p["r"] - 26 * 7 / 30) < 1e-9]
    (head,) = [p for p in prims if p["t"] == "text" and p["s"] == "Return by region"]
    return chip, head


@pytest.mark.parametrize("name", ["business_c", "business_c_2026_12_13"])
def test_a_deep_dives_grade_chip_never_overlaps_the_next_heading(reports, name):
    """v0.12: with no grade text beside it, the "Return by region" heading
    started inside the chip (the ungraded 12-13 sample deck, slides 38-40).
    The heading's cap height must start below the chip, on the graded run
    and the ungraded one (both have region blocks), also when the grade
    text is empty or one short line."""
    import dataclasses
    rep = (build_report(ROOT / "data" / "business_c" / "report_2026-12-13.json")
           if name == "business_c_2026_12_13" else reports[name])
    dives = [s for s in rep.slides if s.kind == "deepdive"]
    assert dives, name
    assert {s.data["grade"] == rules.NOT_GRADED for s in dives} == {name != "business_c"}, name
    for s in dives:
        for text in (s.data["grade_text"], "", "Short."):
            sl = dataclasses.replace(s, data={**s.data, "grade_text": text})
            chip, head = _chip_and_heading(sl)
            assert head["y"] - head["size"] * 0.8 >= chip["y"] + chip["h"], (name, s.kicker, repr(text))


def test_a_graded_run_shows_its_grades(reports):
    """The graded current run of business C shows letters, never the "–" mark,
    except on the top 10's findings that aren't one channel's claim (media as a
    whole, the regions, the tests), which have no grade to show (v0.12)."""
    slides = reports["business_c"].slides
    marks = {m for s in slides if s.kind != "top10" for m in _grade_marks(s.data)}
    assert marks and rules.NOT_GRADED not in marks and marks <= set("ABCD"), marks
    (top,) = [s for s in slides if s.kind == "top10"]
    assert set(_grade_marks(top.data)) - {rules.NOT_GRADED} <= set("ABCD")
    assert top.footnotes == [rules.NOT_GRADED_FINDING_NOTE]


# ---------- report claims (v0.12 item 3) ----------

def _deck(inp):
    from rapid_mmm.report import business
    return business.build(inp)[0]


def _point_only(inp, keys):
    """Drop the draws' ranges from some models, as an export without draws gives."""
    for k in keys:
        m = inp.models[k]
        m.roi_ci = None
        for ch in m.channels.values():
            ch.roi_ci = None


def test_a_model_without_a_range_never_confirms_a_range_claim():
    """Sweep HIGH 26: a model without draws had its point used as its 90%
    range, so a deck could say "pays back" or "Media drives revenue" on
    single estimates."""
    from rapid_mmm.report.business import Facts
    inp = rdata.load(ROOT / RUNS["business_c"])
    _point_only(inp, list(inp.models))
    for m in inp.models.values():        # every estimate well clear of breakeven and of zero
        m.roi = 10.0
    f = Facts(inp)
    assert f.profit_verdict() == "around breakeven"
    slides = _deck(inp)
    by = {s.kicker: s for s in slides}
    assert by["COVER"].headline.startswith("Media's return isn't settled yet.")
    q1 = by["YOUR QUESTIONS"].data["questions"][0]
    assert (q1["a"], q1["text"]) == ("Not yet", "No model gives a 90% range, so this can't be confirmed yet.")
    for row in by["CHANNEL RETURNS"].data["rows"]:
        assert all(mm["lo"] is None and mm["hi"] is None for mm in row["models"]), row
    assert ("Hierarchical Bayesian, PyMC-Marketing, Meridian and Robyn give a single estimate, not a 90% "
            "range, so they can count against a conclusion but can't support one.") in by["YOUR QUESTIONS"].footnotes
    # A single estimate at or below zero counts against "media drives revenue".
    inp = rdata.load(ROOT / RUNS["business_c"])
    keys = list(inp.models)
    _point_only(inp, keys[:1])
    inp.models[keys[0]].roi = -0.1
    q1 = [s for s in _deck(inp) if s.kicker == "YOUR QUESTIONS"][0].data["questions"][0]
    assert (q1["a"], q1["text"]) == ("Not yet", "At least one model puts media's effect at zero or below.")
    # One model without a range can still contradict the others' ranges.
    inp = rdata.load(ROOT / RUNS["business_c"])
    keys = list(inp.models)
    _point_only(inp, keys[:1])
    f = Facts(inp)
    for k in keys[1:]:
        inp.models[k].roi_ci = [f.be + 1, f.be + 2]
    inp.models[keys[0]].roi = f.be + 1.5
    assert f.profit_verdict() == "pays back"            # the point agrees: the ranges decide
    inp.models[keys[0]].roi = f.be - 0.5
    assert f.profit_verdict() == "around breakeven"     # the point contradicts them


def test_robyns_spread_is_never_called_a_90_percent_range_unexplained(reports):
    """Sweep HIGH 27: Robyn's model-selection draws were labelled "90% range"
    on the questions, returns and health slides."""
    kickers = {"YOUR QUESTIONS", "CHANNEL RETURNS", "MODELS CROSS-CHECKED", "A17 · MODEL HEALTH",
               "BUDGET SCENARIOS · ALL REGIONS", "A7 · SCENARIOS · ALL REGIONS, BY CHANNEL"}
    for name, rep in reports.items():
        robyn = "robyn" in {m.split("_")[0] for m in rep.meta["models"]}
        for s in rep.slides:
            if s.kicker not in kickers or not any("90%" in t for t in texts(s)):
                continue
            says = any("candidate models" in t for t in texts(s))
            assert says == robyn, (name, s.kicker)


def test_robyns_r_hat_reads_not_applicable(reports):
    """Sweep HIGH 22: Robyn's R-hat cell read "undefined", which the footnote
    says fails, while its status was REVIEW."""
    for name in ("business_c", "sample_a"):
        (a17,) = [s for s in reports[name].slides if s.kicker == "A17 · MODEL HEALTH"]
        (row,) = [r for r in a17.data["rows"] if r["cells"][0]["t"] == "Robyn"]
        assert row["cells"][3]["t"] == "not applicable"
        assert any("Robyn doesn't sample, so R-hat doesn't apply to it." in n for n in a17.footnotes)
    (a17,) = [s for s in reports["business_e"].slides if s.kicker == "A17 · MODEL HEALTH"]
    assert not any("Robyn" in n for n in a17.footnotes)


def test_a_failed_derivation_check_gets_a_data_note():
    """Sweep HIGH 29: only a passing check was noted, so the slide was silent
    exactly when the data didn't check out."""
    from dataclasses import replace
    inp = rdata.load(ROOT / RUNS["business_c"])
    m = inp.models["meridian_before"]
    m.results = replace(m.results, data_derivation=replace(m.results.data_derivation,
                                                           problem="rebuilding gives another file"))
    (div,) = [s for s in _deck(inp) if s.kind == "diverge"]
    assert ("Data note: Meridian's input was rebuilt from the same data, but the check didn't confirm the "
            "match, so Meridian may have used different data from the other models.") in div.footnotes


def test_a_test_whose_range_includes_zero_never_confirms_the_direction():
    """Sweep HIGH 31: the "confirms the direction" caveat was added whatever
    the readout's range, contradicting a headline that said it can't tell."""
    inp = rdata.load(ROOT / RUNS["business_e"])
    (tv,) = [r for r in inp.experiments if r["id"] == "e-tv-go-dark-atlantic"]
    tv["lift"]["pct"]["ci"] = [-7.91, 0.5]
    (ex,) = [s for s in _deck(inp) if s.kind == "experiments"]
    allt = " ".join(texts(ex))
    assert "can't tell its effect from zero yet" in ex.headline
    assert "confirms the direction" not in allt
    assert "The range includes zero, so the test doesn't confirm the direction yet" in allt


@pytest.mark.parametrize("name", list(RUNS))
def test_slide_model_snapshot(reports, name):
    got = json.loads(reports[name].to_json())
    path = SNAP / f"{name}.json"
    if os.environ.get("UPDATE_REPORT_SNAPSHOTS") == "1":
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(reports[name].to_json(), encoding="utf-8", newline="\n")
    want = json.loads(path.read_text(encoding="utf-8"))
    diff = _close(got, want)
    assert not diff, diff[:10]


@pytest.mark.parametrize("name", list(RUNS))
def test_no_slide_mentions_the_answer_key(reports, name):
    """No slide says "truth" or "true lift": the set-aside reasons come from
    the register (A15's wording), never an export's own notes, which cite
    the data's answer key."""
    import re
    rep = reports[name]
    hits = [t for t in texts(list(rep.slides)) + list(rep.notes) if re.search(r"truth|true lift", t, re.I)]
    assert not hits, hits


# ---------- formats ----------

NUM = re.compile(r"[-−+]?\$?\d[\d,]*(?:\.\d+)?(?:[–-]\d[\d,]*(?:\.\d+)?)?(?:%|M|k|×|x)?")


def _html_texts(html: str) -> list[str]:
    return [unescape(t) for t in re.findall(r"<text[^>]*>(.*?)</text>", html, re.S)]


def _pdf_texts(path: Path) -> list[str]:
    from pypdf import PdfReader
    out = []
    for page in PdfReader(str(path)).pages:
        page.extract_text(visitor_text=lambda t, *a: out.append(t) if t.strip() else None)
    return out


def _nums(strings) -> Counter:
    return Counter(m for s in strings for m in NUM.findall(s))


def test_every_number_is_identical_across_formats(reports, e_files):
    html_t = _html_texts(e_files["html"].read_text(encoding="utf-8"))
    pdf_t = _pdf_texts(e_files["pdf"])
    h, p = _nums(html_t), _nums(pdf_t)
    assert sum(h.values()) > 300
    assert h == p, (h - p, p - h)
    model = Counter(m for s in reports["business_e"].slides for t in texts(s) for m in NUM.findall(t))
    # Every number drawn comes from the slide model (wrapping can split a
    # range across lines, so compare the numbers' own digits).
    digits = lambda c: Counter(d for k, n in c.items() for d in re.findall(r"\d[\d,.]*", k) for _ in range(n))  # noqa: E731
    missing = digits(h) - digits(model)
    assert not missing, missing


def test_number_check_can_fail(e_files):
    html_t = _html_texts(e_files["html"].read_text(encoding="utf-8"))
    tampered = [t.replace("4.1%", "4.2%") for t in html_t]
    assert _nums(tampered) != _nums(_pdf_texts(e_files["pdf"]))


def test_html_and_pdf_are_deterministic(reports, tmp_path):
    a = render(reports["business_e"], tmp_path / "a", formats=("html", "pdf"), stem="e")
    b = render(reports["business_e"], tmp_path / "b", formats=("html", "pdf"), stem="e")
    for k in ("json", "html", "pdf"):
        assert a[k].read_bytes() == b[k].read_bytes(), k


def _business_tables(report, monkeypatch):
    """(slide number, slide, text sizes, table bottom, room's bottom) for
    every table drawn on a business slide, read from the laid-out page."""
    from rapid_mmm.report import draw, draw_appendix
    seen, orig = [], draw_appendix.table

    def spy(c, d, x0, top, width, bottom, *a, **k):
        n0 = len(c.prims)
        y = orig(c, d, x0, top, width, bottom, *a, **k)
        seen.append(([p["size"] for p in c.prims[n0:] if p["t"] == "text"], y, bottom))
        return y
    monkeypatch.setattr(draw_appendix, "table", spy)
    out = []
    for i, s in enumerate(report.slides, 1):
        if s.section == "business":
            seen.clear()
            draw.lay_out(s)
            out += [(i, s, *t) for t in seen]
    return out


@pytest.mark.parametrize("name", list(RUNS))
def test_no_table_text_on_a_business_slide_is_below_13px(reports, name, monkeypatch):
    """The reference's tables are 15 px with 13 px ranges: on a business
    slide no table text (headers and ranges included) may go below 13 px,
    and the table ends above the footnotes. Slide 13's region table keeps
    the reference's 15 px."""
    tables = _business_tables(reports[name], monkeypatch)
    for i, s, sizes, y, bottom in tables:
        assert min(sizes) >= 13, (name, i, s.kicker, min(sizes))
        assert y <= bottom + 0.5, (name, i, s.kicker, "runs into the footnotes", y, bottom)
        if s.kind == "scenarios":
            assert max(sizes) == 15, (name, i, s.kicker, max(sizes))
    if name in ("business_d", "business_e"):     # their slide 13 has the region table
        assert [s.kind for _, s, *_ in tables] == ["scenarios"], name


def _table_spills(report, monkeypatch):
    """(tables drawn, grade pages among them, [(kicker, text)] for every text
    that ends below its own row's line), read from the laid-out page. A table
    draws each row's texts and then the line under them, so a text's row ends
    at the next line drawn."""
    from rapid_mmm.report import draw, draw_appendix
    drawn, orig = [], draw_appendix.table

    def spy(c, *a, **k):
        n0 = len(c.prims)
        y = orig(c, *a, **k)
        drawn.append(c.prims[n0:])
        return y
    monkeypatch.setattr(draw_appendix, "table", spy)
    tables, grade_pages, spills = 0, 0, []
    for s in report.slides:
        drawn.clear()
        draw.lay_out(s)
        tables += len(drawn)
        grade_pages += s.kicker.endswith("THE GRADE")
        for prims in drawn:
            waiting = []
            for p in prims:
                if p["t"] == "text":
                    waiting.append(p)
                elif p["t"] == "line":
                    spills += [(s.kicker, t["s"]) for t in waiting if t["y"] + t["size"] * 0.2 > p["y1"]]
                    waiting = []
            assert not waiting, (s.kicker, "texts with no line under their row")
    return tables, grade_pages, spills


@pytest.mark.parametrize("name", list(RUNS))
def test_no_table_text_spills_below_its_row(reports, name, monkeypatch):
    """v0.12.1: a row's height was measured without the room its grade chip
    takes, so on business E's TV grade page the last word of "No test yet: the
    test may have measured more" was drawn below the row's line. Checked on
    every table, the grade pages included."""
    tables, grade_pages, spills = _table_spills(reports[name], monkeypatch)
    assert tables, name
    if name in ("business_c", "business_d", "business_e"):      # the graded runs
        assert grade_pages, name
    assert not spills, (name, spills)


def test_the_html_scales_to_the_screen(reports):
    """v0.12.1: slides were a fixed 1600 px, so a phone cut them off. The page
    needs the viewport tag, a slide as wide as the screen up to its designed
    size, and a drawing that scales with it; zoom stays on, and print keeps
    the designed size."""
    html = render_html(reports["sample_a"])
    assert '<meta name="viewport" content="width=device-width, initial-scale=1">' in html
    screen, print_rules = html.split("</style>")[0].split("@media print{")
    slide = re.search(r"^\.slide\{([^}]*)\}", screen, re.M).group(1).split(";")
    assert "width:100%" in slide and "max-width:1600px" in slide, slide
    assert not [r for r in slide if r.startswith("height:")], slide
    svg = re.search(r"^\.slide svg\{([^}]*)\}", screen, re.M).group(1).split(";")
    assert "width:100%" in svg and "height:auto" in svg, svg
    assert ".slide{width:1600px;height:900px;" in print_rules
    assert ".slide svg{width:1600px;height:900px}" in print_rules


def test_the_phone_line_shows_only_on_a_narrow_screen(reports):
    """One line above the slides, hidden by default, shown on screens under
    600 px and never in print."""
    html = render_html(reports["sample_a"])
    line = "Turn your phone sideways or pinch to zoom. The dashboard has a phone layout."
    css, body = html.split("</style>")
    assert body.count(line) == 1 and body.index(line) < body.index('<section class="slide"')
    assert f'<p class="phone">{line}</p>' in body
    screen, print_rules = css.split("@media print{")
    assert re.search(r"^\.phone\{display:none\}", screen, re.M)
    assert re.search(r"^@media screen and \(max-width:599\.98px\)\{\.phone\{display:block;", screen, re.M)
    assert ".phone{display:none}" in print_rules


@pytest.mark.parametrize("name", list(RUNS))
def test_no_svg_shape_has_a_negative_size(reports, name):
    """A negative width or height draws nothing (browsers reject it), so a
    bar or box that should be there silently vanishes: business D's A5 drew
    18 regions' bars at -13 px wide. Read from the rendered page."""
    html = render_html(reports[name])
    bad = re.findall(r'<(\w+)[^>]*\b(?:width|height)="-[^"]*"', html)
    assert not bad, (name, len(bad), Counter(bad))
    assert html.count("<rect") > 100, name      # the check read real shapes


def test_charts_carry_their_kind_and_data(reports):
    """Stage 3 draws native PowerPoint charts from the model, so each chart
    keeps its kind and series in the slide data, not only in the layout."""
    kinds = Counter()

    def walk(o):
        if isinstance(o, dict):
            if "chart" in o:
                kinds[o["chart"]] += 1
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    for s in reports["business_e"].slides:
        walk(s.data)
    assert {"column", "line", "waterfall", "stacked_column_100", "range_rows", "bubble_log_y",
            "dot_log_x", "line_xy"} <= set(kinds)


def test_a17_shows_a_failed_models_diagnostics_and_no_results(reports):
    """A17's row for a model left out by the health standard shows exactly:
    its name, FAIL, the failing check, its max R-hat and its divergence count
    (the evidence for leaving it out), and "left out, not shown" where the
    others show revenue per $1. Nothing else from it reaches the slide."""
    seen = 0
    for name, run in RUNS.items():
        inp = rdata.load(ROOT / run)
        a17 = [s for s in reports[name].slides if s.kicker == "A17 · MODEL HEALTH"]
        assert len(a17) == 1, name
        rows = a17[0].data["rows"]
        muted = [r for r in rows if r.get("muted")]
        assert len(muted) == len(inp.left_out_health), name
        for row, lo in zip(muted, inp.left_out_health.values()):
            h = lo["health"]
            cells = [c["t"] for c in row["cells"]]
            assert len(cells) == 6, (name, cells)
            assert cells[1] == "FAIL" and cells[2].startswith("Fails "), (name, cells)
            assert cells[3] == fmt.index(h["max_r_hat"], 3), (name, cells)
            assert cells[4] == str(h["divergences"]), (name, cells)
            assert cells[5] == "left out, not shown", (name, cells)
            seen += 1
    assert seen == 2   # business C's earlier run's hb_before and business E's calibrated Meridian


def test_white_label(reports):
    html = render_html(reports["business_e"])
    assert "YOUR AGENCY" in html


def test_vendored_fonts_match_their_checksums():
    fonts = ROOT / "src" / "rapid_mmm" / "report" / "fonts"
    lines = [ln.split() for ln in (fonts / "SHA256SUMS").read_text(encoding="utf-8").splitlines()
             if ln.strip() and not ln.startswith("#")]
    assert len(lines) == 7   # six weights and the licence
    for digest, name in lines:
        assert hashlib.sha256((fonts / name).read_bytes()).hexdigest() == digest, name
    assert (fonts / "OFL.txt").read_text(encoding="utf-8").find("SIL OPEN FONT LICENSE") >= 0
    notices = (ROOT / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8")
    assert "Inter" in notices and "OFL.txt" in notices


def test_fonts_ship_in_the_package():
    """Hatchling ships every file under the package folders, so the fonts and
    OFL.txt go into the wheel unless something excludes them."""
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert re.search(r'^packages = \[[^\]]*"src/rapid_mmm"', text, re.M)
    assert not re.search(r"exclude[^\n]*(fonts|\.ttf|OFL)", text), "fonts and OFL.txt must ship with the package"
    assert re.search(r"^report = \[.*reportlab.*pypdf", text, re.M), "reportlab and pypdf belong to the report extra"
    deps = re.search(r"^dependencies = \[(.*?)\]", text, re.M | re.S).group(1)
    assert "reportlab" not in deps and "pypdf" not in deps


def test_cli_writes_the_formats(tmp_path, capsys):
    from rapid_mmm.report.cli import main
    main([str(ROOT / RUNS["sample_a"]), "--out", str(tmp_path), "--formats", "html", "--stem", "a"])
    assert (tmp_path / "a.html").exists() and (tmp_path / "a.json").exists()
    assert not (tmp_path / "a.pdf").exists()
    assert "html:" in capsys.readouterr().out


def test_cli_takes_the_run_file_as_run_too(tmp_path, capsys):
    """The design doc and the dashboard spell it --run; the report accepts it
    beside the positional argument, and refuses none or two different files."""
    from rapid_mmm.report.cli import main
    run = str(ROOT / RUNS["sample_a"])
    main(["--run", run, "--out", str(tmp_path), "--formats", "html", "--stem", "b"])
    assert (tmp_path / "b.html").exists()
    main([run, "--run", run, "--out", str(tmp_path), "--formats", "html", "--stem", "c"])  # same file twice
    assert (tmp_path / "c.html").exists()
    for argv, needle in [([], "no run file was given"),
                         ([run, "--run", str(tmp_path / "other.json")], "two run files were given")]:
        capsys.readouterr()
        with pytest.raises(SystemExit) as caught:
            main(argv + ["--out", str(tmp_path / "none")])
        assert caught.value.code == 2
        err = capsys.readouterr().err
        for part in (needle, "What to do:"):
            assert part in err, err
        assert "Traceback" not in err
    assert not (tmp_path / "none").exists()


def test_a_or_an_follows_the_sound_of_the_name():
    # D's slide 4 said "a online video test" (0.12.1).
    assert rules.a_or_an("online video") == "an"
    assert rules.a_or_an("TV") == "a" and rules.a_or_an("SMS") == "an" and rules.a_or_an("OLV") == "an"
    assert rules.a_or_an("paid search") == "a" and rules.a_or_an("audio") == "an"
