"""Which channel the report calls the strongest, and what it says about profit
breakeven: "in every model" only when every model says so (issue 138)."""

from __future__ import annotations

import re
from copy import deepcopy
from functools import cache
from pathlib import Path

import pytest

pytest.importorskip("pandas")

from rapid_mmm.i18n import t, use  # noqa: E402
from rapid_mmm.report import appendix, business, next_test  # noqa: E402
from rapid_mmm.report.data import load  # noqa: E402
from rapid_mmm.report.model import texts  # noqa: E402

DATA = Path(__file__).resolve().parents[1] / "data"
C_RUN = DATA / "business_c" / "report_2026-12-14.json"          # four models: TV, paid search, paid social
F_RUN = DATA / "business_f" / "report_2026-12-23.json"          # three models
RUNS = [DATA / "report.json", DATA / "business_c" / "report.json", C_RUN, DATA / "business_d" / "report.json",
        DATA / "business_e" / "report.json", DATA / "business_f" / "report_2026-12-19.json", F_RUN]
ONLY_THIS = "Don't pick a channel to grow from this ranking alone."


loaded = cache(load)


@pytest.fixture(scope="module", autouse=True)
def in_dollars():
    """The samples' currency (USD or CAD), as a report sets it from its run."""
    with use("en", "CAD"):
        yield


def planted(rows, grades="CCC", spend=None) -> business.Facts:
    """Business C with each model's returns for TV, paid search and paid
    social, and a grade for each channel. Breakeven is 2.50."""
    inp = deepcopy(loaded(C_RUN))
    assert len(rows) <= len(inp.models)
    inp.models = dict(list(inp.models.items())[:len(rows)])
    for m, row in zip(inp.models.values(), rows):
        for c, v in zip(("tv", "search", "social"), row):
            m.channels[c].roi = v
            m.channels[c].spend = (spend or {}).get(c, m.channels[c].spend)
    f = business.Facts(inp)
    f.grade = dict(zip(("tv", "search", "social"), grades))
    return f


def spaced(text) -> str:
    """The text with ordinary spaces, for the French with its unbreakable ones."""
    return str(text).replace("\u00a0", " ").replace("\u202f", " ")


def finding(f) -> tuple[str, str, str]:
    """The finding on the strongest channel, the same on slides 3 and 5."""
    _, head, sub, grade = business._finding_strongest(f)
    exec_, top = business.executive(f).data["findings"], business.top10(f).data["findings"]
    assert exec_[0] == {"grade": grade, "head": head, "sub": sub}
    assert {k: top[1][k] for k in ("grade", "head", "sub")} == exec_[0]
    return spaced(head), spaced(sub), grade


def more(f) -> str:
    """Slide 4's answer on which channels deserve more budget."""
    return spaced(business.questions(f).data["questions"][2]["text"])


def budget_map(f) -> tuple[str, str]:
    """Slide 10's headline and its box, "" when it has none."""
    s = business.investment_map(f)
    return str(s.headline), str(dict(s.data["side"][2:]).get(t("map.so_what"), ""))


# ----------------------------------------------- the committed samples

@pytest.mark.parametrize("run, lang, head, answer, title, box", [
    (C_RUN, "en",
     "Paid search looks strongest in 3 of 4 models: 0.6–9.2 per $1 across all four, but it is graded Unreliable (D).",
     "Paid search looks strongest in 3 of 4 models, but no channel is graded A or B.",
     "Your largest budget sits below profit breakeven; the channel ranked first in 3 of 4 models is a mid-sized one.",
     "Paid search sits highest, above the line in 2 of 4 models. TV holds 37% of budget below it."),
    (C_RUN, "fr",
     "Recherche payante semble le canal le plus fort dans 3 modèles sur 4 : 0,6–9,2 pour 1 $ sur l'ensemble des quatre, "
     "mais reste de niveau Non fiable (D).",
     "Recherche payante semble le canal le plus fort dans 3 modèles sur 4, mais aucun canal n'est de niveau A ou B.",
     "Votre plus gros budget se situe sous le seuil de rentabilité ; le canal en tête dans 3 modèles sur 4 est un canal "
     "de taille moyenne.",
     "Recherche payante est le plus haut, au-dessus de la ligne dans 2 modèles sur 4. TV représente 37 % du budget, en "
     "dessous de la ligne."),
    (DATA / "business_e" / "report.json", "en",
     "TV is probably the strongest channel, first in 2 of 3 models: 5.7–8.3 per $1 across all three.",
     "TV and radio & print clear profit breakeven in every model, but no channel is graded A or B.",
     "Your largest budget sits below profit breakeven; the channel ranked first in 2 of 3 models is one of the largest.",
     "TV sits furthest above the line. Streaming video holds 20% of budget below it."),
    (DATA / "business_e" / "report.json", "fr",
     "TV est probablement le canal le plus fort, en tête dans 2 modèles sur 3 : 5,7–8,3 pour 1 $ sur l'ensemble des trois.",
     "TV et Radio/presse dépassent le seuil de rentabilité dans tous les modèles, mais aucun canal n'est de niveau A ou B.",
     "Votre plus gros budget se situe sous le seuil de rentabilité ; le canal en tête dans 2 modèles sur 3 est l'un des "
     "plus gros.",
     "TV est le canal le plus au-dessus de la ligne. Vidéo en streaming représente 20 % du budget, en dessous de la ligne."),
    (DATA / "report.json", "en",
     "Paid search is the strongest signal: 3.4–3.8 per $1 in every model (not graded).",
     "Paid search looks strongest, but the channels aren't graded yet.",
     "The models don't agree on whether your largest budget clears profit breakeven; your best-looking channel is a "
     "mid-sized one.",
     "Paid search sits furthest above the line. TV holds 53% of budget, above the line in some models and below it in "
     "others."),
    (DATA / "report.json", "fr",
     "Recherche payante donne le signal le plus fort : 3,4–3,8 pour 1 $ dans tous les modèles (sans niveau de preuve).",
     "Recherche payante semble le canal le plus fort, mais les canaux n'ont pas encore de niveau de preuve.",
     "Les modèles ne s'accordent pas pour dire si votre plus gros budget dépasse le seuil de rentabilité ; votre canal le "
     "plus prometteur est un canal de taille moyenne.",
     "Recherche payante est le canal le plus au-dessus de la ligne. TV représente 53 % du budget, au-dessus de la ligne "
     "dans certains modèles et en dessous dans d'autres."),
    (DATA / "business_d" / "report.json", "en",
     "Paid search is probably the strongest channel: 15.2–18.2 per $1 in every model.",
     "Paid search looks strongest, but no channel is graded A or B.",
     "Your largest budget sits below profit breakeven; your best-looking channel is a mid-sized one.",
     "Paid search sits furthest above the line. TV holds 36% of budget below it."),
])
def test_the_samples_say_what_their_models_say(run, lang, head, answer, title, box):
    with use(lang, loaded(run).currency):
        f = business.Facts(deepcopy(loaded(run)))
        said = finding(f)[0], more(f), *budget_map(f)
    assert tuple(map(spaced, said)) == (head, answer, title, box)


@pytest.mark.parametrize("run", RUNS, ids=lambda p: f"{p.parent.name}-{p.stem}")
def test_no_sample_claims_more_than_its_models_show(run):
    f = business.Facts(deepcopy(loaded(run)))
    inp = f.inp
    first = [max(f.channels, key=lambda c: m.channels[c].roi) for m in f.models]
    head = finding(f)[0]
    assert (f"in {first.count(f.strongest())} of {f.n} models" in head) != (len(set(first)) == 1), head
    title, box = budget_map(f)
    big = f.largest()
    above = {m.channels[big].roi > f.be for m in f.models}
    assert ("sits above" in title or ", above profit" in title) == (above == {True}), title
    assert ("sits below" in title or ", below profit" in title) == (above == {False}), title
    assert "worth testing first" not in box
    for s in appendix.build(f)[0]:
        for line in texts(s):
            if line.startswith("Earns back its cost in revenue"):
                name = s.headline.split(" returns ")[0]
                rois = inp.per_model(next(c for c in f.channels if f.lab(c) == name), "roi")
                assert ("every model" in line) == (min(rois) > 1), (name, line, rois)
                assert max(rois) < f.be, (name, line, rois)


# ----------------------------------------------- how many models agree

def test_one_model_that_ranks_another_channel_first_is_counted():
    agree = planted([(1.0, 5.0, 2.0)] * 3)
    assert finding(agree)[0] == "Paid search is probably the strongest channel: 5.0 per $1 in every model."
    f = planted([(1.0, 5.0, 2.0), (1.0, 5.0, 2.0), (9.0, 5.0, 2.0)])
    assert f.firsts() == {"search": 2, "tv": 1} and f.strongest() == "search" and not f.every_first()
    assert finding(f)[0] == ("Paid search is probably the strongest channel, first in 2 of 3 models: 5.0 per $1 "
                             "across all three.")


@pytest.mark.parametrize("grade, head", [
    ("A", "Paid search is the strongest signal in 2 of 3 models: 4.0–6.0 per $1 across all three."),
    ("B", "Paid search is the strongest signal in 2 of 3 models: 4.0–6.0 per $1 across all three."),
    ("C", "Paid search is probably the strongest channel, first in 2 of 3 models: 4.0–6.0 per $1 across all three."),
    ("D", "Paid search looks strongest in 2 of 3 models: 4.0–6.0 per $1 across all three, but it is graded "
          "Unreliable (D)."),
    ("–", "Paid search is the strongest signal in 2 of 3 models: 4.0–6.0 per $1 across all three (not graded)."),
])
def test_the_claim_is_as_strong_as_the_grade(grade, head):
    f = planted([(1.0, 5.0, 2.0), (1.0, 6.0, 2.0), (9.0, 4.0, 2.0)], f"C{grade}C")
    said, _, chip = finding(f)
    assert (said, chip) == (head, grade)


def test_no_channel_first_in_more_than_half_is_no_strongest_channel():
    f = planted([(5.0, 1.0, 1.5), (5.0, 1.0, 1.5), (1.0, 5.0, 1.5), (1.0, 1.5, 5.0)], "CBD")
    assert f.strongest() is None                                      # two of four isn't more than half
    head, sub, grade = finding(f)
    assert head == "The models don't agree on the strongest channel: TV comes first in 2, paid search in 1 and paid social in 1."
    assert (sub, grade) == (ONLY_THIS, "D")                           # the weakest grade of the channels it names
    two = planted([(5.0, 1.0, 1.5), (1.0, 5.0, 1.5)], "CBD")
    assert finding(two) == ("The models don't agree on the strongest channel: TV comes first in 1 and paid search in 1.",
                            ONLY_THIS, "C")
    with use("fr"):
        f = planted([(5.0, 1.0, 1.5), (5.0, 1.0, 1.5), (1.0, 5.0, 1.5), (1.0, 1.5, 5.0)])
        assert finding(f)[:2] == (
            "Les modèles ne s'accordent pas sur le canal le plus fort : TV arrive en tête dans 2, Recherche payante dans 1 "
            "et Social payant dans 1.", "Ne choisissez pas un canal à renforcer d'après ce seul classement.")


# ----------------------------------------------- ties

def test_a_model_whose_top_two_print_the_same_has_no_first_choice():
    level = planted([(3.44, 3.36, 1.0)])                              # both print 3.4
    assert level.firsts() == {} and level.strongest() is None
    assert planted([(3.46, 3.44, 1.0)]).firsts() == {"tv": 1}         # 3.5 and 3.4, though closer
    assert planted([(17.12, 17.08, 1.0)]).firsts() == {}              # 17.1 twice
    assert planted([(3.44, 1.0, 1.04)]).firsts() == {"tv": 1}         # level further down doesn't count


def test_a_tied_model_stays_in_the_total():
    tie, tv, search = (4.0, 4.0, 1.0), (5.0, 1.0, 1.5), (1.0, 5.0, 1.5)
    f = planted([tv, tv, tie])
    assert finding(f)[0] == "TV is probably the strongest channel, first in 2 of 3 models: 4.0–5.0 per $1 across all three."
    f = planted([tv, tv, tie, tie])                                   # two of four, with nothing against
    assert f.strongest() is None
    assert finding(f)[0] == "The models don't agree on the strongest channel: TV comes first in 2, and in 2 the top two are level."
    f = planted([tv, tv, search, tie])
    assert finding(f)[0] == ("The models don't agree on the strongest channel: TV comes first in 2, paid search in 1, and "
                             "in 1 the top two are level.")
    with use("fr"):
        f = planted([tv, tv, search, tie])
        assert finding(f)[0] == ("Les modèles ne s'accordent pas sur le canal le plus fort : TV arrive en tête dans 2, "
                                 "Recherche payante dans 1, et dans 1 les deux premiers sont à égalité.")


def test_when_every_model_ties_no_channel_stands_out():
    f = planted([(4.0, 4.0, 1.0), (4.0, 1.0, 4.0)], "BCD")
    assert finding(f) == ("No channel stands out as the strongest: in every model the top two are level.", ONLY_THIS, "D")
    with use("fr"):
        f = planted([(4.0, 4.0, 1.0)])
        assert finding(f)[0] == ("Aucun canal ne se détache comme le plus fort : dans chaque modèle, les deux premiers sont "
                                 "à égalité.")


# ----------------------------------------------- slide 4

@pytest.mark.parametrize("rows, start, joined", [
    ([(1.0, 5.0, 3.0)] * 3, "Paid search and paid social clear profit breakeven in every model", "but"),
    ([(1.0, 5.0, 2.0), (6.0, 5.0, 2.0), (1.0, 5.0, 2.0)], "Paid search clears profit breakeven in every model", "but"),
    ([(1.0, 5.0, 2.0)] * 3, "Paid search looks strongest", "but"),
    ([(1.0, 2.0, 1.5)] * 3, "Paid search looks strongest", "but"),
    ([(1.0, 5.0, 2.0), (6.0, 2.0, 1.0), (1.0, 5.0, 2.0)], "Paid search looks strongest in 2 of 3 models", "but"),
    ([(1.0, 5.0, 2.0), (6.0, 2.0, 1.0)], "The models don't agree on the strongest channel", "and"),
    ([(2.0, 2.0, 1.0)] * 2, "No channel stands out as the strongest", "and"),
])
def test_who_deserves_more_budget_when_none_can_be_named(rows, start, joined):
    assert more(planted(rows)) == f"{start}, {joined} no channel is graded A or B."
    ungraded = planted(rows, "–––")
    ungraded.graded = False
    assert more(ungraded) == f"{start}, {joined} the channels aren't graded yet."


def test_a_channel_graded_a_or_b_below_breakeven_isnt_left_out():
    """The slide said "no channel is graded A or B" beside "Paid social:
    below profit breakeven in every model and graded A or B"."""
    end = "no channel graded A or B clears profit breakeven in every model."
    assert more(planted([(1.0, 5.0, 3.0)] * 3, "BCC")) == (
        "Paid search and paid social clear profit breakeven in every model, but no channel graded A or B does.")
    assert more(planted([(1.0, 5.0, 2.0)] * 3, "BCC")) == f"Paid search looks strongest, but {end}"
    assert more(planted([(1.0, 5.0, 2.0), (6.0, 2.0, 1.0)], "CCB")) == f"The models don't agree on the strongest channel, and {end}"


# ----------------------------------------------- slide 10

BIG = {"tv": 9.0, "search": 5.0, "social": 1.0}       # TV holds the largest budget, paid social the smallest


@pytest.mark.parametrize("rows, title", [
    ([(1.0, 5.0, 2.0)] * 3, "Your largest budget sits below profit breakeven; your best-looking channel is a mid-sized one."),
    ([(3.0, 2.0, 5.0)] * 3, "Your largest budget sits above profit breakeven; your best-looking channel is a small one."),
    ([(1.0, 5.0, 2.0), (3.0, 5.0, 2.0)],
     "The models don't agree on whether your largest budget clears profit breakeven; your best-looking channel is a "
     "mid-sized one."),
    ([(1.0, 5.0, 2.0), (2.0, 5.0, 2.0), (2.4, 1.0, 2.0)],
     "Your largest budget sits below profit breakeven; the channel ranked first in 2 of 3 models is a mid-sized one."),
    ([(1.0, 5.0, 2.0), (2.0, 5.0, 2.0), (6.0, 1.0, 2.0)],
     "The models don't agree on whether your largest budget clears profit breakeven; the channel ranked first in 2 of 3 "
     "models is a mid-sized one."),
    ([(2.0, 1.0, 1.0)] * 3, "Your largest budget is also your best-looking channel, below profit breakeven."),
    ([(5.0, 1.0, 1.0)] * 3, "Your largest budget is also your best-looking channel, above profit breakeven."),
    ([(5.0, 1.0, 1.0), (2.0, 1.0, 1.0)],
     "Your largest budget is also your best-looking channel, but the models don't agree on whether it clears profit "
     "breakeven."),
    ([(5.0, 1.0, 1.0), (5.0, 1.0, 1.0), (3.0, 6.0, 1.0)],
     "Your largest budget is also the channel ranked first in 2 of 3 models, above profit breakeven."),
    ([(5.0, 1.0, 1.0), (5.0, 1.0, 1.0), (2.0, 6.0, 1.0)],
     "Your largest budget is also the channel ranked first in 2 of 3 models, but the models don't agree on whether it "
     "clears profit breakeven."),
    ([(2.0, 1.0, 1.0), (1.0, 5.0, 1.0)],
     "Your largest budget sits below profit breakeven; the models don't agree on the strongest channel."),
    ([(5.0, 1.0, 1.0), (3.0, 5.0, 1.0)],
     "Your largest budget sits above profit breakeven; the models don't agree on the strongest channel."),
    ([(5.0, 1.0, 1.0), (1.0, 5.0, 1.0)],
     "The models don't agree on whether your largest budget clears profit breakeven, or on the strongest channel."),
    ([(2.0, 2.0, 1.0)] * 2, "Your largest budget sits below profit breakeven; no channel stands out as the strongest."),
    ([(5.0, 5.0, 1.0), (2.0, 2.0, 1.0)],
     "The models don't agree on whether your largest budget clears profit breakeven, and no channel stands out as the "
     "strongest."),
])
def test_the_map_headline_says_only_what_every_model_does(rows, title):
    assert budget_map(planted(rows, spend=BIG))[0] == title


@pytest.mark.parametrize("rows, box", [
    ([(1.0, 5.0, 2.0)] * 2, "Paid search sits furthest above the line. TV holds 60% of budget below it."),
    ([(3.0, 5.0, 2.0)] * 2, "Paid search sits furthest above the line."),
    ([(1.0, 5.0, 2.0), (1.0, 2.0, 1.5)], "Paid search sits highest, above the line in 1 of 2 models. TV holds 60% of budget "
                                         "below it."),
    ([(1.0, 2.0, 1.5)] * 2, "Paid search sits highest, but below the line. TV holds 60% of budget below it."),
    ([(1.0, 6.0, 2.0), (3.0, 6.0, 2.0)], "Paid search sits furthest above the line. TV holds 60% of budget, above the line in "
                                         "some models and below it in others."),
])
def test_the_map_box_says_only_what_every_model_does(rows, box):
    assert budget_map(planted(rows, spend=BIG))[1] == box


def test_the_box_names_the_highest_bubble_not_the_first_choice():
    """Two of three models rank TV first, but paid search has the higher
    middle value, so its bubble is the one drawn highest."""
    f = planted([(3.0, 2.9, 1.0), (6.0, 5.5, 1.0), (3.1, 9.0, 1.0)], spend=BIG)
    f.roi_mid = {**f.roi_mid, "search": 5.5, "tv": 3.1}
    assert (f.strongest(), f.highest()) == ("tv", "search")
    title, box = budget_map(f)
    # The headline then names its channel, or the two read as one.
    assert title == "Your largest budget, TV, is also the channel ranked first in 2 of 3 models, above profit breakeven."
    assert box.startswith("Paid search sits furthest above the line.")
    assert business.curves(f).data["panels"][0]["channel"] == "Paid search"
    f.spend = {**f.spend, "social": 20.0}
    assert budget_map(f)[0] == ("Your largest budget sits below profit breakeven; TV, the channel ranked first in 2 of 3 "
                                "models, is a mid-sized one.")
    with use("fr"):
        assert spaced(budget_map(f)[0]) == ("Votre plus gros budget se situe sous le seuil de rentabilité ; TV, le canal en "
                                            "tête dans 2 modèles sur 3, est un canal de taille moyenne.")
        f.spend = {**f.spend, "social": 1.0}
        assert spaced(budget_map(f)[0]) == ("Votre plus gros budget, TV, est aussi le canal en tête dans 2 modèles sur 3, "
                                            "au-dessus du seuil de rentabilité.")


def test_the_box_names_no_highest_bubble_when_two_print_the_same():
    assert budget_map(planted([(2.0, 2.04, 1.0)], spend=BIG)) == (
        "Your largest budget sits below profit breakeven; no channel stands out as the strongest.",
        "TV holds 60% of budget below it.")
    assert "sits highest" in budget_map(planted([(2.0, 2.06, 1.0)], spend=BIG))[1]


def test_one_model_of_two_in_french():
    with use("fr"):
        box = spaced(budget_map(planted([(1.0, 5.0, 2.0), (1.0, 2.0, 1.5)], spend=BIG))[1])
    assert box.startswith("Recherche payante est le plus haut, au-dessus de la ligne dans 1 modèle sur 2.")


def test_a_return_exactly_at_breakeven_is_neither_above_nor_below():
    f = planted([(2.5, 1.0, 1.0), (2.0, 1.0, 1.0)], spend=BIG)
    assert (f.be, f.side("tv"), f.side("search")) == (2.5, "split", "below")
    assert planted([(2.5, 1.0, 1.0), (3.0, 1.0, 1.0)]).side("tv") == "split"
    assert planted([(2.51, 1.0, 1.0), (3.0, 1.0, 1.0)]).side("tv") == "above"


# ----------------------------------------------- what a model lacks

def test_a_channel_one_model_lacks_still_counts_where_it_is_first():
    """Business E without CRM in one model: the report leaves CRM out, and
    said TV was the strongest in every model."""
    inp = deepcopy(loaded(DATA / "business_e" / "report.json"))
    (last,) = [m for m in inp.models.values() if m.engine == "meridian"]
    del last.channels["crm"]
    f = business.Facts(inp)
    assert "crm" not in f.channels and f.firsts() == {"tv": 2, "crm": 1}
    assert finding(f)[0] == "TV is probably the strongest channel, first in 2 of 3 models: 5.7–8.3 per $1 across all three."


def test_a_channel_the_report_leaves_out_is_never_the_strongest():
    f = planted([(1.0, 5.0, 2.0)] * 3, "CDB")
    del list(f.inp.models.values())[2].channels["search"]
    f = business.Facts(f.inp)
    f.grade |= {"tv": "C", "social": "B"}
    assert f.strongest() is None
    assert finding(f)[0] == ("The models don't agree on the strongest channel: paid search comes first in 2 and paid social "
                             "in 1.")


def test_a_finding_that_names_a_channel_some_model_lacks_has_no_grade():
    f = planted([(1.0, 5.0, 2.0)] * 3, "CDB")
    del list(f.inp.models.values())[2].channels["search"]
    f.inp.grades = {"headline": {c: {"roi_grade": g} for c, g in (("tv", "C"), ("search", "D"), ("social", "B"))}}
    f = business.Facts(f.inp)
    assert (f.grade["search"], f.grade["social"]) == (business.rules.NOT_GRADED, "B")
    head, _, grade = finding(f)
    assert "paid search comes first in 2" in head
    assert grade == business.rules.NOT_GRADED


def test_an_ungraded_report_is_told_to_grade_the_models():
    f = planted([(1.0, 5.0, 2.0)] * 3)
    to_grade = "Grading the models shows which channels can carry a budget move."
    assert business.questions(f).data["questions"][2]["path"] != to_grade
    f.graded, f.grade = False, dict.fromkeys(f.grade, business.rules.NOT_GRADED)
    assert business.questions(f).data["questions"][2]["path"] == to_grade


def test_the_map_box_counts_the_models_above_the_line():
    f = planted([(1.0, 5.0, 1.5), (1.0, 2.0, 1.5), (1.0, 2.1, 1.5)], "CDC")
    assert budget_map(f)[1].startswith("Paid search sits highest, above the line in 1 of 3 models.")


@pytest.mark.parametrize("grade, said", [("A", False), ("B", False), ("C", True), ("D", True)])
def test_the_map_box_names_the_highest_channel_only_without_an_a_or_b(grade, said):
    f = planted([(1.0, 5.0, 2.0)] * 3, f"C{grade}C")
    assert ("Paid search sits furthest above the line." in budget_map(f)[1]) == said


@pytest.mark.parametrize("missing", [float("nan"), None])
def test_a_channel_without_a_return_is_ranked_nowhere(missing):
    f = planted([(3.0, 2.0, 9.0)] * 2)
    for m in f.models:
        m.channels["search"].roi = missing
    assert f.firsts() == {"social": 2}


def test_the_grade_is_of_the_channels_the_sentence_names():
    f = planted([(5.0, 1.0, 1.5), (1.0, 5.0, 1.5), (1.0, 4.0, 4.0), (1.0, 4.0, 4.0)], "BBD")
    head, _, grade = finding(f)
    assert "in 2 the top two are level" in head and "social" not in head
    assert grade == "B"


# ----------------------------------------------- the next dollar, and the deep dives

def held(f) -> tuple[str, str]:
    return str(business.executive(f).data["decision"]["value"]), more(f)


def test_a_next_dollar_below_breakeven_in_one_model_isnt_below_in_all():
    f = business.Facts(deepcopy(loaded(F_RUN)))
    assert (f.margin_holds(), f.margin_unclear()) == (["tv"], [])
    assert next_test.effect(f, "tv") == next_test.CONFIRMS
    below = "its next dollar returns less than breakeven"
    unclear = "not every model shows its next dollar clearing breakeven"
    assert all(below in s and unclear not in s for s in held(f))
    next(iter(f.inp.models.values())).channels["tv"].mroi = f.be + 0.5
    assert (f.margin_holds(), f.margin_unclear()) == ([], ["tv"])
    assert next_test.effect(f, "tv") == next_test.CHANGES             # a test can settle it
    assert all(unclear in s and below not in s for s in held(f))


@pytest.mark.parametrize("returns, line", [
    ((1.2, 1.9), "Earns back its cost in revenue in every model, but doesn't turn a profit at a 40% margin."),
    ((0.8, 1.9), "Earns back its cost in revenue in some models but not its profit at a 40% margin."),
    ((1.0, 1.9), "Earns back its cost in revenue in some models but not its profit at a 40% margin."),
    ((0.5, 0.9), "Doesn't earn back its cost in revenue in any model."),
    ((1.2, 2.9), "Clears profit breakeven in some models but not others."),
    ((2.6, 2.9), "Clears profit breakeven (2.50) in every model."),
])
def test_a_deep_dive_says_every_model_when_every_model_earns_its_cost_back(returns, line):
    f = planted([(1.0, r, 0.4) for r in returns])
    dive = next(s for s in appendix.deep_dives(f) if s.headline.startswith("Paid search"))
    said = [x for x in texts(dive) if re.match("Earns back its|Doesn't earn back|Clears profit", x)]
    assert said == [line]


def test_the_french_deep_dive():
    with use("fr"):
        f = planted([(1.0, 1.5, 0.4)] * 2)
        said = [spaced(x) for s in appendix.deep_dives(f) for x in texts(s)]
    assert ("Récupère son coût en chiffre d'affaires dans tous les modèles, mais ne dégage pas de profit avec une marge de "
            "40 %.") in said
