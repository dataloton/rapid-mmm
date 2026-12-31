"""Slides 10, 12 and 16 keep their text where a reader can read it (0.12.4).

Slide 10 drew "So what" with nothing under it. Slide 12's notes ran onto the
bottom edge of their card when they needed a second line, and the last figure
under the axis onto its right edge. Slide 16 drew every region in one row, so
12 regions or more covered each other and ran off the page.

The type sizes are part of each check: text that is made smaller to fit is
what these slides must not do.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

for _mod in ("pandas", "reportlab"):
    pytest.importorskip(_mod)

from rapid_mmm import i18n  # noqa: E402
from rapid_mmm.report import appendix, business  # noqa: E402
from rapid_mmm.report import data as rdata  # noqa: E402
from rapid_mmm.report.draw import L, R, foot_height, lay_out  # noqa: E402
from rapid_mmm.report.draw_appendix import region_cards_fit  # noqa: E402
from rapid_mmm.report.layout import name_lines, text_width, two_lines  # noqa: E402

DATA = Path(__file__).resolve().parents[1] / "data"
RUNS = {"C": DATA / "business_c" / "report_2026-12-14.json", "D": DATA / "business_d" / "report.json",
        "E": DATA / "business_e" / "report.json", "F": DATA / "business_f" / "report_2026-12-23.json",
        "F before Meridian": DATA / "business_f" / "report_2026-12-19.json"}
NAME, SHARE, REVENUE = 17, 40, 14            # slide 16's type sizes
WIDE = (763 - 2 * 16) / 3 - 36               # what a name has in three columns
LONG = {"Newfoundland and Labrador": ["Newfoundland", "and Labrador"],
        "Provence-Alpes-Côte d'Azur": ["Provence-Alpes-", "Côte d'Azur"],
        "Bourgogne-Franche-Comté": ["Bourgogne-", "Franche-Comté"],
        "Terre-Neuve-et-Labrador": ["Terre-Neuve-", "et-Labrador"],
        "Territoires du Nord-Ouest": ["Territoires du", "Nord-Ouest"]}


@pytest.fixture(scope="module")
def loaded():
    """One run's inputs, read once: loaded("C")."""
    kept = {}

    def get(run: str):
        if run not in kept:
            kept[run] = rdata.load(RUNS[run])
        return kept[run]
    return get


def slide(build, inp, lang: str = "en"):
    """One slide and its drawn pieces."""
    with i18n.use(lang, inp.currency):
        s = build(business.Facts(inp))
        return s, lay_out(s)


def spaced(text) -> str:
    return str(text).replace("\u00a0", " ").replace("\u202f", " ")


def ends(p: dict) -> tuple[float, float]:
    """Where a drawn text starts and ends."""
    wide = text_width(p["s"], p["w"], p["size"], p["ls"])
    left = p["x"] - {"start": 0, "middle": wide / 2, "end": wide}[p["anchor"]]
    return left, left + wide


def inside(p: dict, card: dict) -> bool:
    """Whether a text is in a card, with room at its sides and below."""
    left, right = ends(p)
    return (card["x"] + 6 <= left and right <= card["x"] + card["w"] - 6
            and card["y"] + p["size"] * 0.8 <= p["y"] <= card["y"] + card["h"] - 10)


# ------------------------------------------------------------- slide 10

def test_slide_10_has_no_heading_with_nothing_under_it(loaded):
    """Business F before Meridian: the strongest channel is graded B and the
    largest budget pays back, so neither of the box's sentences applies."""
    s, drawn = slide(business.investment_map, loaded("F before Meridian"))
    assert [head for head, _ in s.data["side"]] == ["How to read it", ""]
    assert all(text for _, text in s.data["side"]) and "So what" not in {p.get("s") for p in drawn}


def test_slide_10_keeps_its_heading_when_it_has_a_sentence(loaded):
    s, drawn = slide(business.investment_map, loaded("C"))
    assert s.data["side"][-1][0] == "So what" and "sits highest" in s.data["side"][-1][1]
    assert "So what" in {p.get("s") for p in drawn}


# ------------------------------------------------------------- slide 12

def chart_cards(drawn: list[dict]) -> list[dict]:
    return [p for p in drawn if p["t"] == "rect" and p.get("stroke") and p["h"] > 300]


def note_lines(inp, lang: str) -> list[int]:
    """How many lines each card's note takes, once every text is in its card."""
    s, drawn = slide(business.curves, inp, lang)
    cards, plots = chart_cards(drawn), [p for p in drawn if p["t"] == "chart"]
    assert len(cards) == len(plots) == 3 and len({p["box"][3] for p in plots}) == 1        # the plots stay level
    lines = []
    for card, panel in zip(cards, s.data["panels"]):
        mine = [p for p in drawn if p["t"] == "text" and card["x"] <= sum(ends(p)) / 2 <= card["x"] + card["w"]
                and card["y"] <= p["y"] <= card["y"] + card["h"] + 40 and p["size"] in (14, 16, 21)]
        assert not [p["s"] for p in mine if not inside(p, card)]
        note = [p for p in mine if p["size"] == 16 and p["w"] != "xb"]        # "xb": the grade's letter
        assert spaced("".join(p["s"] for p in note)).replace(" ", "") == \
            spaced("".join(words for words, _ in panel["note"])).replace(" ", "")
        assert panel["xticks"][-1][1] in {p["s"] for p in mine}
        lines.append(len({round(p["y"], 2) for p in note}))
    return lines


@pytest.mark.parametrize("run, lang, lines", [("C", "en", [2, 1, 1]), ("D", "en", [1, 1, 2]), ("C", "fr", [1, 1, 1]),
                                              ("F", "en", [1, 1, 1])])
def test_slide_12_keeps_its_text_inside_its_cards(loaded, run, lang, lines):
    assert note_lines(loaded(run), lang) == lines


@pytest.mark.parametrize("run", ["C", "D", "F"])
@pytest.mark.parametrize("currency, lang", [("", "en"), ("", "fr"), ("SEK", "en")])
def test_slide_12_keeps_a_second_line_inside_its_card(loaded, run, currency, lang):
    """"unit spent" and "SEK 1" are longer than "$1": every note takes two lines."""
    assert note_lines(replace(loaded(run), currency=currency), lang) == [2, 2, 2]


# ------------------------------------------------------------- slide 16

def region_cards(drawn: list[dict]) -> list[dict]:
    return [p for p in drawn if p["t"] == "rect" and p.get("fill") == "#F8FAFC"]


def read(s, drawn: list[dict]) -> list[tuple[str, str, str]]:
    """What each card says (share, name, revenue), once every card is on the
    slide, apart from the others, and holds its own text at its own size."""
    cards = region_cards(drawn)
    for i, a in enumerate(cards):
        assert L <= a["x"] and a["x"] + a["w"] <= R + 0.01
        assert a["y"] + a["h"] <= 848 - 6 - foot_height(s) - 13.9
        for b in cards[i + 1:]:
            assert a["x"] + a["w"] < b["x"] or b["x"] + b["w"] < a["x"] or a["y"] + a["h"] < b["y"]
    found = []
    for card in cards:
        mine = [p for p in drawn if p["t"] == "text" and card["x"] <= p["x"] < card["x"] + card["w"]
                and card["y"] < p["y"] <= card["y"] + card["h"] + 5]
        assert all(inside(p, card) for p in mine), [p["s"] for p in mine]
        sizes = Counter(p["size"] for p in mine)
        assert sizes.pop(NAME, 0) in (1, 2) and sizes == {SHARE: 1, REVENUE: 1}
        name = sorted((p for p in mine if p["size"] == NAME), key=lambda p: p["y"])
        share, revenue = ([p] for size in (SHARE, REVENUE) for p in mine if p["size"] == size)
        for up, low in zip(name, name[1:]):
            assert low["y"] - up["y"] == pytest.approx(20)
        # Beside each other on one line, the revenue starts after the share.
        if revenue[0]["y"] == share[0]["y"]:
            assert ends(share[0])[1] + 8 < revenue[0]["x"]
        found.append((share[0]["s"], name, revenue[0]["s"]))
    return [(share, "|".join(p["s"] for p in name), revenue) for share, name, revenue in found]


@pytest.mark.parametrize("lang", ["en", "fr"])
@pytest.mark.parametrize("run, regions, rows", [("C", 16, 6), ("D", 18, 6), ("F", 12, 4), ("E", 4, 1)])
def test_slide_16_shows_every_region_in_its_own_card(loaded, run, regions, rows, lang):
    inp = loaded(run)
    s, drawn = slide(appendix.breakdown, inp, lang)
    cards = region_cards(drawn)
    assert len(cards) == regions and len({p["y"] for p in cards}) == rows
    assert read(s, drawn) == [tuple(card) for card in s.data["regions"]]
    (hb,) = [m for m in inp.models.values() if m.results.geos][:1]
    assert [name for _, name, _ in s.data["regions"]] == [inp.region_label(g) for g in hb.results.list_geos()]


def test_four_regions_stay_as_they_were(loaded):
    """Business E: one row of cards, 150 px high, the revenue under the name."""
    _, drawn = slide(appendix.breakdown, loaded("E"))
    cards = region_cards(drawn)
    assert {(round(p["w"], 2), p["h"]) for p in cards} == {(round((763 - 3 * 16) / 4, 2), 150)}
    x, y = cards[0]["x"], cards[0]["y"]
    assert [(p["x"] - x, p["y"] - y) for p in drawn if p["t"] == "text" and p["x"] == x + 18] == \
        [(18, 60), (18, 94), (18, 120)]


def fake(names: list[str], figures: list[tuple[float, float]] | None = None):
    """Facts and totals for made-up regions: (media revenue, revenue) each."""
    figures = figures or [(16e6 + i, 100e6 - i) for i in range(len(names))]
    f = SimpleNamespace(inp=SimpleNamespace(region_label=lambda g: g))
    return f, dict(zip(names, figures))


def test_the_shared_card_divides_the_totals():
    """By hand: 45 + 1 of 90 + 10 is 46%. The plain average of 50% and 10% is 30%."""
    f, totals = fake(["small", "large", "smallest"], [(45e6, 90e6), (300e6, 1000e6), (1e6, 10e6)])
    with i18n.use("en"):
        assert appendix._region_cards(f, totals, 2) == [["30%", "large", "1.00B revenue"],
                                                        ["46%", "2 other regions", "100M revenue"]]


@pytest.mark.parametrize("lang, name", [("en", "8 other regions"), ("fr", "8 autres régions")])
def test_the_shared_card_on_a_real_run(loaded, monkeypatch, lang, name):
    """Business D with room for 11 cards: its 8 smallest regions made 15% of
    their revenue from media together. Their plain average rounds to 16%."""
    monkeypatch.setattr(appendix, "REGION_CARDS", 11)
    inp = loaded("D")
    s, drawn = slide(appendix.breakdown, inp, lang)
    (hb,) = [m for m in inp.models.values() if m.results.geos][:1]
    by = {g: hb.results.for_geo(g) for g in hb.results.list_geos()}
    media = {g: r._total(r._current_spend()) for g, r in by.items()}
    small = sorted(by, key=lambda g: by[g].total_outcome)[:8]
    revenue = sum(by[g].total_outcome for g in small)
    assert round(100 * sum(media[g] for g in small) / revenue) == 15
    assert round(100 * sum(media[g] / by[g].total_outcome for g in small) / 8) == 16
    assert len(s.data["regions"]) == 11 and read(s, drawn)[-1][1] == name
    assert spaced(s.data["regions"][-1][0]).replace(" ", "") == "15%"
    assert [n for _, n, _ in s.data["regions"][:-1]] == [inp.region_label(g) for g in by if g not in small]


@pytest.mark.parametrize("name", LONG)
def test_a_long_name_takes_two_lines(name):
    assert text_width(name, "b", NAME) > WIDE
    assert two_lines(name, "b", NAME, WIDE) == LONG[name] == name_lines([name], "b", NAME, WIDE)[0]


def test_a_name_that_fits_stays_on_one_line():
    assert name_lines(["Auvergne-Rhône-Alpes", "SK"], "b", NAME, WIDE) == [["Auvergne-Rhône-Alpes"], ["SK"]]


@pytest.fixture
def renamed(loaded, monkeypatch):
    """Business D's slide 16 with its first regions renamed, and only the
    first ``regions`` of them."""
    def built(names: list[str], regions: int = 18, lang: str = "en"):
        inp, real = loaded("D"), appendix._region_cards
        (hb,) = [m for m in inp.models.values() if m.results.geos][:1]
        new = dict(zip(hb.results.list_geos(), names))
        monkeypatch.setitem(inp.run, "region_labels", new)
        monkeypatch.setattr(appendix, "_region_cards",
                            lambda f, totals, most: real(f, dict(list(totals.items())[:regions]), most))
        return slide(appendix.breakdown, inp, lang)
    return built


def test_a_long_name_gives_every_card_room_for_two_lines(renamed):
    """13 regions, five of them long: no name is cut and none shares a card."""
    s, drawn = renamed(list(LONG), regions=13)
    said = read(s, drawn)
    assert [name for _, name, _ in said[:5]] == ["|".join(lines) for lines in LONG.values()]
    assert len(said) == 13 and not [name for _, name, _ in said if "…" in name or "other regions" in name]
    cards, shares = region_cards(drawn), [p for p in drawn if p["t"] == "text" and p["size"] == SHARE]
    assert len({p["h"] for p in cards}) == 1
    assert len({round(p["y"] - card["y"], 6) for p, card in zip(shares, cards)}) == 1    # the shares stay level


def test_a_long_name_starts_the_shared_card_sooner(loaded, renamed):
    """Six rows of two-line cards don't fit: 18 regions take 15 cards instead."""
    s, drawn = renamed([])
    assert len(s.data["regions"]) == 18
    s, drawn = renamed(list(LONG))
    said = read(s, drawn)
    assert len(said) == 15 and said[-1][1] == "4 other regions"
    inp = loaded("D")
    (hb,) = [m for m in inp.models.values() if m.results.geos][:1]
    geos = hb.results.list_geos()
    small = sorted(geos, key=lambda g: hb.results.for_geo(g).total_outcome)[:4]
    names = {**{g: inp.region_label(g) for g in geos}, **dict(zip(geos, ("|".join(lines) for lines in LONG.values())))}
    assert [name for _, name, _ in said[:-1]] == [names[g] for g in geos if g not in small]


def test_a_long_name_in_a_row_of_four(renamed):
    """Four cards in a row are narrower: two lines there too, or two rows."""
    s, drawn = renamed(["Newfoundland and Labrador"], regions=4)
    assert read(s, drawn)[0][1] == "Newfoundland|and Labrador" and len({p["y"] for p in region_cards(drawn)}) == 1
    s, drawn = renamed(["Provence-Alpes-Côte d'Azur"], regions=4)
    assert read(s, drawn)[0][1] == "Provence-Alpes-|Côte d'Azur" and len({p["y"] for p in region_cards(drawn)}) == 2


@pytest.mark.parametrize("regions", range(1, 19))
def test_any_number_of_regions_fits(renamed, regions):
    s, drawn = renamed([], regions=regions)
    assert len(read(s, drawn)) == regions
    s, drawn = renamed(list(LONG), regions=regions)
    assert len(read(s, drawn)) == min(regions, 15)


def test_a_note_on_a_missing_model_takes_its_room(renamed):
    """The note under the cards ends above the footnotes too."""
    s, _ = renamed([])
    assert region_cards_fit(s)
    s.data["missing"] = "Meridian isn't shown: it doesn't include TV, so TV's effect may be in its base sales. " * 2
    assert not region_cards_fit(s)
    s.data["regions"] = s.data["regions"][:15]
    assert region_cards_fit(s)
    with i18n.use("en"):
        drawn = lay_out(s)
    read(s, drawn)
    note = [p for p in drawn if p["t"] == "text" and p["size"] == NAME and p["w"] == "sb"]
    low = max(card["y"] + card["h"] for card in region_cards(drawn))
    assert note and low + 10 < min(p["y"] for p in note) and max(p["y"] for p in note) < 848 - 6 - foot_height(s)


# --------------------------------------------- a name too long for two lines

EAST = "Agglomération du nord de la grande région métropolitaine Est"
WEST = "Agglomération du nord de la grande région métropolitaine Ouest"


def shown(names: list[str]) -> list[str]:
    lines = name_lines(names, "b", NAME, WIDE)
    assert all(len(name) <= 2 and all(text_width(line, "b", NAME) <= WIDE for line in name) for name in lines)
    return ["".join(name) for name in lines]


def test_a_name_too_long_for_two_lines_is_cut():
    (one, short) = shown([EAST, "Est"])
    assert one.endswith("…") and EAST.replace(" ", "").startswith(one[:-1].replace(" ", "")) and short == "Est"


def test_two_cut_names_never_read_the_same():
    """Cut alike, both would read "Agglomération du nord de la grande région…"."""
    assert shown([EAST])[0] == shown([WEST])[0]
    east, west = shown([EAST, WEST])
    assert east.endswith("…Est") and west.endswith("…Ouest")


def test_names_that_differ_only_in_the_middle_are_told_apart():
    """Neither their starts nor their ends differ, so each has its place in the list."""
    same = "Une très longue description de région qui ne finit jamais vraiment "
    a, b = shown([same + "A " + same, same + "B " + same])
    assert a != b and a.endswith("1") and b.endswith("2")


def test_a_cut_name_never_repeats_its_own_letters():
    """One long word: what is kept of its end isn't kept of its start too."""
    word = "Donaudampfschifffahrtsgesellschaftskapitän"
    first, second = shown([word + "e", word + "s"])
    assert first != second
    for cut, whole in ((first, word + "e"), (second, word + "s")):
        start, end = cut.split("…")
        assert whole.startswith(start) and whole.endswith(end) and len(start) + len(end) < len(whole)
