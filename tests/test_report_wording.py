"""Generated wording in the client report (v0.12.2).

Business F's report (the default sample) showed five wording faults: "all
two models", ranges whose ends were the same figure ("16%–16%"), "Act on
...; test the rest." with nothing left to test, a roadmap aim of "TV B → B",
and a headline of "about $2" beside a range of 2.41–2.43. One test per rule;
each checks the rule where it is made and on business F's whole deck.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

pytest.importorskip("pandas")

from rapid_mmm.i18n import use  # noqa: E402
from rapid_mmm.report import business, fmt  # noqa: E402
from rapid_mmm.report.data import load  # noqa: E402
from rapid_mmm.report.model import texts  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
F_RUN = ROOT / "data" / "business_f" / "report_2026-12-19.json"
C_RUN = ROOT / "data" / "business_c" / "report_2026-12-14.json"


@pytest.fixture(scope="module", autouse=True)
def in_dollars():
    """The samples' currency (USD or CAD), as a report sets it from its run."""
    with use("en", "CAD"):
        yield


@pytest.fixture(scope="module")
def f_facts():
    return business.Facts(load(F_RUN))


@pytest.fixture(scope="module")
def f_texts(f_facts):
    slides, _ = business.build(f_facts.inp)
    return [(s.kicker, t) for s in slides for t in texts(s)]


def _slide(f, name):
    return getattr(business, name)(f)


def test_two_of_something_is_both_never_all_two(f_texts):
    assert fmt.all_count(1, "model") == "the model"
    assert fmt.all_count(2, "model") == "both models"
    assert fmt.all_count(3, "model") == "all three models"
    assert fmt.all_count(12, "region") == "all 12 regions"
    bad = [(k, t) for k, t in f_texts if re.search(r"\ball (two|2)\b", t, re.I)]
    assert not bad, bad[:5]
    assert any("both models" in t for _, t in f_texts)        # F has two models: the rule fired


SAME_ENDS = re.compile(r"(?<![\w.])\$?([\d.,]+)([%×kMB]?)–\$?\1\2(?![\w.])")


def test_a_range_whose_ends_round_alike_shows_one_value(f_texts):
    assert fmt.pct_range(0.161, 0.164) == "16%"
    assert fmt.pct_range(0.16, 0.18) == "16%–18%"
    assert fmt.ratio_range(2.414, 2.432, 1) == "2.4"
    assert fmt.ratio_range(2.41, 2.43) == "2.41–2.43"
    assert fmt.money_range(1_231_000, 1_234_000) == "1.23M"
    assert SAME_ENDS.search("16%–16%") and not SAME_ENDS.search("16%–18%")   # the scan can fail
    bad = [(k, t) for k, t in f_texts if SAME_ENDS.search(t)]
    assert not bad, bad[:5]
    # One model's 90% interval keeps both ends: one value would read as certain.
    assert fmt.ratio_interval(2.411, 2.414) == "2.41–2.41"


def test_a_models_interval_on_a_slide_keeps_both_ends(f_facts):
    """The deep dive's by-model column and A17 print each model's 90%
    interval; a narrow one must not shrink to a single figure."""
    from rapid_mmm.report import appendix

    f = f_facts
    m = f.models[0]
    c = f.channels[0]
    old_m, old_c = m.roi_ci, m.channels[c].roi_ci
    m.roi_ci, m.channels[c].roi_ci = [2.411, 2.414], [2.411, 2.414]
    try:
        slides, _ = appendix.build(f)
    finally:
        m.roi_ci, m.channels[c].roi_ci = old_m, old_c
    shown = [t for s in slides for t in texts(s) if "(2.41" in t]
    assert shown and all("(2.41–2.41)" in t for t in shown), shown


def test_the_exec_decision_says_which_way_to_move_each_channel(f_facts):
    """F's decision read "Act on TV, paid search, paid social and online
    video", though paid social and online video are below profit breakeven
    in every model: it says add or cut, and holds a channel whose models
    put it on both sides of breakeven (it can't be called either). "Add"
    needs the next dollar above breakeven: TV pays back on average (2.64-2.68
    against 2.50) but its marginal ROI is 2.07-2.10, so TV is held."""
    f = f_facts
    assert set(f.ab()) == set(f.channels)                   # F: every channel graded A or B
    assert (f.above_be_everywhere(), f.below_be_everywhere()) == (["tv", "search"], ["social", "olv"])
    assert (f.add_to(), f.margin_holds()) == (["search"], ["tv"])
    assert max(f.inp.per_model("tv", "mroi")) < f.be < min(f.inp.per_model("search", "mroi"))
    tv_held = "hold TV (it pays back on average, but its next dollar returns less than breakeven)"
    value = _slide(f, "executive").data["decision"]["value"]
    assert value == f"Add to paid search; cut paid social and online video; {tv_held}.", value
    # Paid search with one model below breakeven and one above: held.
    old = f.roi_lo["search"]
    f.roi_lo["search"] = f.be - 0.5
    try:
        value = _slide(f, "executive").data["decision"]["value"]
    finally:
        f.roi_lo["search"] = old
    assert value == (f"Cut paid social and online video; {tv_held}; hold paid search "
                     "(its models put it on both sides of profit breakeven)."), value
    # A model without paid search's next-dollar return (or one exactly at
    # breakeven): held, without claiming it returns less than breakeven.
    unclear = ("hold paid search (it pays back on average, but not every model shows its next "
               "dollar clearing breakeven)")
    real = f.inp.per_model
    for fake in (lambda c, a: real(c, a)[:1] if (c, a) == ("search", "mroi") else real(c, a),
                 lambda c, a: [f.be, *real(c, a)[1:]] if (c, a) == ("search", "mroi") else real(c, a)):
        f.inp.per_model = fake
        try:
            assert (f.add_to(), f.margin_holds(), f.margin_unclear()) == ([], ["tv"], ["search"])
            value = _slide(f, "executive").data["decision"]["value"]
        finally:
            del f.inp.per_model
        assert value == f"Cut paid social and online video; {tv_held}; {unclear}.", value
    # Neither add nor cut: the sentence starts with the hold.
    lo, hi = dict(f.roi_lo), dict(f.roi_hi)
    for c in f.channels:
        f.roi_lo[c], f.roi_hi[c] = f.be - 0.1, f.be + 0.1
    try:
        value = _slide(f, "executive").data["decision"]["value"]
    finally:
        f.roi_lo.update(lo)
        f.roi_hi.update(hi)
    assert value == (f"Hold {f.lows(f.channels)} (their models put them on both sides of "
                     "profit breakeven)."), value


def test_no_slide_says_act_on_without_a_direction(f_texts):
    assert [t for _, t in f_texts if re.search(r"\bAct on\b", t)] == []


def test_the_default_samples_report_with_meridian_in():
    """The run the package ships (2026-12-23): search is C, so it is held
    where the two-model run adds to it; the same faults are scanned for."""
    f = business.Facts(load(ROOT / "data" / "business_f" / "report_2026-12-23.json"))
    assert f.grade == {"tv": "B", "search": "C", "social": "B", "olv": "B"}
    assert _slide(f, "executive").data["decision"]["value"] == (
        "Cut paid social and online video; hold TV (it pays back on average, but its next dollar "
        "returns less than breakeven); hold paid search until the evidence is in.")
    said = [t for s in business.build(f.inp)[0] for t in texts(s)]
    assert any("all three models" in t for t in said)
    bad = [t for t in said if re.search(r"\b(all (two|2)|both models|Act on)\b", t, re.I) and "act on." not in t
           or SAME_ENDS.search(t)]
    assert not bad, bad


def test_the_more_budget_answer_uses_the_decisions_rule(f_facts):
    """The questions slide said TV deserves more budget ("above profit
    breakeven in every model") while the decision holds it."""
    q = next(x for x in _slide(f_facts, "questions").data["questions"]
             if x["q"] == "Which channels deserve more budget?")
    assert q["text"] == ("Paid search: the next dollar returns more than profit breakeven in every "
                         "model, graded B. TV pays back on average, but its next dollar returns less "
                         "than breakeven."), q


def test_the_exec_decision_names_what_is_left_to_test(f_facts):
    f = f_facts
    # One channel graded C: it is named as the one to test.
    c = f.channels[-1]
    old = f.grade[c]
    f.grade[c] = "C"
    try:
        value = _slide(f, "executive").data["decision"]["value"]
    finally:
        f.grade[c] = old
    assert c == "olv"
    assert value == ("Add to paid search; cut paid social; hold TV (it pays back on average, but its "
                     "next dollar returns less than breakeven); hold online video until the evidence "
                     "is in."), value
    assert "the rest" not in value
    # A long list left over is summarised, not listed in full.
    old = dict(f.grade)
    for x in f.channels[1:]:
        f.grade[x] = "C"
    try:
        value = _slide(f, "executive").data["decision"]["value"]
    finally:
        f.grade.update(old)
    n_left = len(f.channels) - 1
    if n_left > 3:
        assert f"hold {fmt.count_word(n_left)} channels, including" in value, value
    else:
        assert value.endswith(f"hold {f.lows(f.channels[1:])} until the evidence is in."), value


def test_a_roadmap_aim_never_reads_x_to_x(f_facts):
    f = f_facts
    nt = f.next_test()
    assert nt and f.grade[nt] in ("A", "B")                 # F: the next test is on a B channel
    aim = _slide(f, "roadmap").data["steps"][0]["aim"]
    assert not re.search(r"\b([A-D]) → \1\b", aim), aim
    assert aim.startswith(f"Aim: confirm {f.low(nt)}'s return"), aim
    # An A is confirmed too (never "A → B"); no grade is given one (never "– → B").
    old = f.grade[nt]
    try:
        f.grade[nt] = "A"
        assert _slide(f, "roadmap").data["steps"][0]["aim"].startswith(f"Aim: confirm {f.low(nt)}'s return")
        f.grade[nt] = business.rules.NOT_GRADED
        aim = _slide(f, "roadmap").data["steps"][0]["aim"]
        assert aim.startswith(f"Aim: {f.low(nt)} graded") and "→" not in aim.split(";")[0], aim
    finally:
        f.grade[nt] = old
    # A grade the test can raise keeps its "from → to".
    c = business.Facts(load(C_RUN))
    nt_c = c.next_test()
    assert c.grade[nt_c] in ("C", "D")
    assert _slide(c, "roadmap").data["steps"][0]["aim"].startswith(f"Aim: {c.low(nt_c)} {c.grade[nt_c]} → B")


def test_the_exec_headline_rounds_the_return_to_one_decimal(f_facts):
    assert fmt.about_per_dollar(2.41, 2.43) == "about $2.40"
    assert fmt.about_per_dollar(0.61, 4.36) == "about $0.70–4.30"    # inward: never wider than shown
    assert fmt.about_per_dollar(1.94, 2.70) == "about $2.00–2.70"
    assert fmt.about_per_dollar(2.41, 2.52) == "about $2.50"          # inward meets: one value inside
    assert fmt.about_per_dollar(2.44, 2.46) == "about $2.50"          # no tenth inside: the middle, rounded
    assert fmt.about_per_dollar(12.31, 12.34) == "about $12.30"
    assert fmt.about_per_dollar(float("nan"), 2.4) == "about $n/a"
    f = f_facts
    lo, hi = min(f.total_roi()), max(f.total_roi())
    assert fmt.ratio_range(lo, hi) == "2.41–2.43"
    head = _slide(f, "executive").headline
    assert head.startswith("Media earned about $2.40 for every $1 spent."), head


def test_the_next_dollar_headline_rounds_to_one_decimal(f_facts):
    """Slide 12 said "about $3" beside a next-$1 range of 2.52–2.67: the
    same whole-dollar rounding as the executive headline."""
    assert fmt.dollars_or_cents(2.595) == "about $2.60"
    assert fmt.dollars_or_cents(2.085) == "about $2.10"
    assert fmt.dollars_or_cents(0.73) == "about 73 cents"
    assert fmt.dollars_or_cents(0.996) == "about $1.00"       # never "about 100 cents"
    f = f_facts
    s = _slide(f, "curves")
    assert s.headline == ("The next dollar of paid search still returns about $2.60; "
                          "the next dollar of TV returns about $2.10."), s.headline
    # Each figure sits inside its channel's next-$1 range, read at one decimal.
    for p in s.data["panels"]:
        lo, hi = (float(x) for x in p["note"][1][0].split("–"))
        c = next(c for c in f.channels if f.lab(c) == p["channel"])
        if f.low(c) in s.headline:
            said = float(re.search(rf"{re.escape(f.low(c))} (?:still )?returns about \$(\d+\.\d\d)", s.headline)[1])
            assert fmt.half_up(lo, 1) <= said <= fmt.half_up(hi, 1), (p["channel"], said, lo, hi)
