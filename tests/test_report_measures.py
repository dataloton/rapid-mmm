"""The context slide's percentages, and the currency an English report names
(0.12.2).

Business D's distribution is recorded in percent (72 to 94), and the report
read it as a share from 0 to 1, so slide 6 said "from 7806% to 8193%". A run
file now says which of the two a measure is. An English report wrote "$1"
whatever the run's currency.
"""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

import pytest

for _mod in ("pandas", "reportlab"):
    pytest.importorskip(_mod)

import pandas as pd  # noqa: E402

from rapid_mmm import i18n  # noqa: E402
from rapid_mmm.errors import UserValueError  # noqa: E402
from rapid_mmm.report import business, fmt  # noqa: E402
from rapid_mmm.report import data as rdata  # noqa: E402
from rapid_mmm.report.model import texts  # noqa: E402

DATA = Path(__file__).resolve().parents[1] / "data"
D_RUN = DATA / "business_d" / "report.json"
E_RUN = DATA / "business_e" / "report.json"


def built(build, run: Path, lang: str = "en", overrides: dict | None = None):
    """``build`` on the run's inputs, with top-level keys of the run file replaced."""
    with i18n.use(lang):
        inp = rdata.load(run, overrides)
    with i18n.use(lang, inp.currency):
        return build(inp)


def context(run: Path, lang: str = "en", overrides: dict | None = None):
    return built(lambda inp: business.context(business.Facts(inp)), run, lang, overrides)


def panel(slide, title: str) -> dict:
    (p,) = [p for p in slide.data["panels"] if p["title"] == title]
    return p


# ---------- the measure and its unit ----------

@pytest.mark.parametrize("lang, first, last", [("en", "78%", "82%"), ("fr", "78\u202f%", "82\u202f%")])
def test_business_d_shows_its_distribution_in_percent(lang, first, last):
    """78.06 and 81.93 are the first and last year's averages in the data."""
    slide = context(D_RUN, lang)
    p = panel(slide, "Distribution")
    assert p["subtitle"][0][0] == {"en": f"from {first} to {last}", "fr": f"de {first} à {last}"}[lang]
    # The axis is in the data's own percent, and reads like it.
    assert 60 < p["ymin"] < 78 and 82 < p["ymax"] < 100
    assert all(re.fullmatch(r"\d\d\u202f?%", label) for _, label in p["yticks"]), p["yticks"]
    # No percentage of three digits or more, and nothing still calls it availability.
    said = " ".join(texts(slide))
    assert not re.search(r"\d{3,}\u202f?%", said), said
    assert not re.search("availab|disponib", said, re.I), said


def test_the_words_around_the_chart_name_distribution():
    en, fr = context(D_RUN), context(D_RUN, "fr")
    assert "the models account for price, distribution and seasonality" in en.headline
    assert "le prix, la distribution et la saisonnalité" in fr.headline
    assert en.footnotes[0] == "Price and distribution are revenue-weighted averages across regions."
    assert fr.footnotes[0].startswith("Le prix et la distribution sont des moyennes entre régions")


@pytest.mark.parametrize("lang, d, e", [
    ("en", "Market, price, distribution and spend", "Market, price, availability and spend"),
    ("fr", "Marché, prix, distribution et dépenses", "Marché, prix, disponibilité et dépenses")])
def test_the_agenda_names_the_measure_the_slide_shows(lang, d, e):
    for run, want in ((D_RUN, d), (E_RUN, e)):
        slide = built(lambda inp: business.agenda(business.Facts(inp)), run, lang)
        assert want in texts(slide)


def with_context(run: Path, **measures) -> dict:
    given = json.loads(run.read_text(encoding="utf-8"))["context_columns"]
    kept = {k: v for k, v in given.items() if k not in ("availability", "distribution")}
    return {"context_columns": {**kept, **measures}}


@pytest.mark.parametrize("given", [{"column": "distribution_acv", "unit": "share"}, "distribution_acv"])
@pytest.mark.parametrize("key", ["availability", "distribution"])
def test_a_share_above_one_is_refused(key, given):
    """Also when the run file states no unit: a plain name is read as a share."""
    with pytest.raises(UserValueError) as e:
        rdata.load(D_RUN, with_context(D_RUN, **{key: given}))
    said = str(e.value)
    assert key in said and "distribution_acv" in said and "93.7" in said
    assert '"unit": "percent"' in said          # what to write instead


@pytest.mark.parametrize("key", ["availability", "distribution"])
def test_a_percent_that_never_passes_one_is_refused(key):
    """The mirror: business E's shares (at most 0.9533) marked percent would read "1%"."""
    with pytest.raises(UserValueError) as e:
        rdata.load(E_RUN, with_context(E_RUN, **{key: {"column": "osa", "unit": "percent"}}))
    said = str(e.value)
    assert key in said and "osa" in said and "0.9533" in said and "looks like a share" in said
    assert '"unit": "share"' in said            # what to write instead


@pytest.mark.parametrize("unit, values, refused", [
    ("percent", [0.2, 1.0], True), ("percent", [0.2, 1.5], False), ("percent", [0.4, 78.0], False),
    ("share", [0.2, 1.0], False), ("share", [0.2, 1.5], True)])
def test_one_is_the_line_between_a_share_and_a_percent(unit, values, refused):
    """A percent is refused only when every value is at most 1, a share when any is above it."""
    run = {"context_columns": {"distribution": {"column": "acv", "unit": unit}}}
    weekly = pd.DataFrame({"acv": values})
    if refused:
        with pytest.raises(UserValueError):
            rdata.check_shares("weekly.csv", run, weekly)
    else:
        rdata.check_shares("weekly.csv", run, weekly)


def test_a_plain_column_name_is_still_read_as_a_share():
    """Business E's shares and the same column named without a unit give the
    slide they always did; the unit only says how to read the column."""
    stated = context(E_RUN)
    plain = context(E_RUN, overrides=with_context(E_RUN, availability="osa"))
    assert stated.data == plain.data
    p = panel(stated, "On-shelf availability")
    assert p["ymax"] < 1.1 and re.fullmatch(r"from \d\d% to \d\d%", p["subtitle"][0][0])


@pytest.mark.parametrize("given", [{"column": "osa", "unit": "points"}, {"unit": "share"},
                                   {"column": "osa", "unit": "share", "scale": 1}, ["osa"], 5])
def test_an_entry_that_cant_be_read_is_refused(given):
    with pytest.raises(UserValueError) as e:
        rdata.load(E_RUN, with_context(E_RUN, availability=given))
    said = str(e.value)
    assert "availability" in said and '"share"' in said and '"percent"' in said


def test_every_run_file_in_the_repository_states_its_units():
    stated = 0
    for run in DATA.rglob("report*.json"):
        columns = json.loads(run.read_text(encoding="utf-8")).get("context_columns") or {}
        for key in rdata.PERCENT_MEASURES:
            if key in columns:
                assert columns[key].get("unit") in rdata.UNITS, (run.name, key)
                stated += 1
    assert stated == 2          # businesses D and E


# ---------- the run's currency ----------

@pytest.mark.parametrize("code, one, about, small", [
    (None, "unit spent", "about 2.40", "about 0.43"), ("USD", "$1", "about $2.40", "about 43 cents"),
    ("CAD", "$1", "about $2.40", "about 43 cents"), ("EUR", "€1", "about €2.40", "about 43 cents"),
    ("GBP", "£1", "about £2.40", "about £0.43"), ("JPY", "¥1", "about ¥2.40", "about ¥0.43"),
    ("SEK", "SEK 1", "about SEK 2.40", "about SEK 0.43")])
def test_english_names_the_runs_currency(code, one, about, small):
    with i18n.use("en", code):
        assert [str(x).replace("\u00a0", " ") for x in (fmt.one(), fmt.dollars_or_cents(2.4), fmt.dollars_or_cents(0.43))] \
            == [one, about, small]
        assert str(fmt.about_per_dollar(0.61, 4.36)).replace("\u00a0", " ") == about.replace("2.40", "0.70–4.30")


def test_a_euro_report_shows_no_dollar_sign(tmp_path):
    """The whole English deck, chart labels and footnotes included. The run
    file and its models all say EUR: a run file that names another currency
    than its models stops the report."""
    there = tmp_path / "business_e"
    shutil.copytree(E_RUN.parent, there, ignore=lambda _, names: [n for n in names if "truth" in n.lower()])
    for path in (there / E_RUN.name, *there.glob("*/model_info.json")):
        path.write_text(json.dumps({**json.loads(path.read_text(encoding="utf-8")), "currency": "EUR"}), encoding="utf-8")
    slides, notes = built(business.build, there / E_RUN.name)
    said = [x for s in slides for x in texts(s)] + list(notes)
    assert not [x for x in said if "$" in x]
    assert any("€1" in x for x in said)
