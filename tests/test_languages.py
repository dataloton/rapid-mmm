"""What each language says, and that nothing a client reads bypasses the
catalogue: the messages themselves, the report on business F and the
dashboard page on business F. The machinery is tested in test_i18n.py."""

import csv
import hashlib
import itertools
import json
import os
import re
import subprocess
import sys
from collections import Counter
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from dashboard_helpers import ROOT, node, read_page  # noqa: F401
from rapid_mmm import __version__, dashboard, i18n
from rapid_mmm.errors import InternalError
from rapid_mmm.known_text import figures as figures_in_text
from rapid_mmm.known_text import known

sys.path.insert(0, str(ROOT / "scripts"))
import translations  # noqa: E402

RUN_F = ROOT / "data" / "business_f" / "report_2026-12-23.json"
OTHERS = [code for code in i18n.LANGUAGES if code != "en"]
EN = i18n.catalogue("en")["messages"]
I18N_JS = Path(dashboard.ASSETS) / "i18n.js"


# --------------------------------------------------------------- messages

def values(message: str) -> tuple[set, set]:
    """(names a message shows, names it uses at all, choices included)"""
    shown, used = set(), set()

    def walk(nodes):
        for n in nodes:
            if isinstance(n, str) or n[0] == "#":
                continue
            used.add(n[1])
            if n[0] == "arg":
                shown.add(n[1])
            else:
                for branch in n[2].values():
                    walk(branch)
    walk(i18n.parse(message))
    return shown, used


def value_problems(key: str, english: dict, text: str) -> list[str]:
    """A translation shows every value the English shows, and asks for none
    the English doesn't have. A word that only chooses English words may go;
    ``optional`` and ``instead`` in en.json name the exceptions. The words
    for money (``i18n.MONEY``) are filled in anywhere but in the page's own
    messages, and a translation may use another of them ("the next dollar",
    "1 $ de plus"), but not none."""
    shown, used = values(english["text"])
    _, theirs = values(text)
    spare = set(english.get("optional", []))
    money = set() if key.startswith(("page.", "tool.", "wizard.")) else set(i18n.MONEY)
    dropped = shown - theirs - spare - set(english.get("instead", [])) - (money if theirs & money else set())
    added = theirs - used - spare - money
    return [f"{key}: drops {n}" for n in sorted(dropped)] + [f"{key}: asks for {n}" for n in sorted(added)]


@pytest.mark.parametrize("lang", OTHERS)
def test_every_language_has_every_text_and_no_other(lang):
    theirs = i18n.catalogue(lang)["messages"]
    assert sorted(EN.keys() - theirs.keys()) == [] and sorted(theirs.keys() - EN.keys()) == []


@pytest.mark.parametrize("lang", OTHERS)
def test_a_translation_shows_the_same_values(lang):
    theirs = i18n.catalogue(lang)["messages"]
    assert [p for k, e in EN.items() for p in value_problems(k, e, theirs[k]["text"])] == []


def test_the_value_check_can_fail():
    e = {"text": "{n, plural, one {# model} other {# models}} at {margin}"}
    assert value_problems("a.b", e, "{n} à {margin}") == []
    assert value_problems("a.b", e, "{n} modèles") == ["a.b: drops margin"]
    assert value_problems("a.b", e, "{margin} {name}") == ["a.b: asks for name"]
    assert value_problems("page.b", e, "{margin} {one}") == ["page.b: asks for one"]
    e = {"text": "the next {one_more} returns {range}"}
    assert value_problems("a.b", e, "{one} de plus rapporte {range}") == []
    assert value_problems("a.b", e, "rapporte {range}") == ["a.b: drops one_more"]


@pytest.mark.parametrize("lang", OTHERS)
def test_every_translation_has_a_state_and_follows_todays_english(lang):
    """After a change: python scripts/translations.py stamp <code>."""
    assert translations.unstamped(lang) == []
    assert translations.stale(lang) == []


@pytest.mark.parametrize("lang", OTHERS)
def test_the_checklist_is_the_catalogues(lang):
    page = ROOT / "docs" / "translations" / f"{lang}.md"
    assert page.read_text(encoding="utf-8") == translations.checklist(lang)


@pytest.fixture
def small(tmp_path, monkeypatch):
    """A two-text English and French, to edit."""
    monkeypatch.setattr(i18n, "LOCALES", tmp_path)
    monkeypatch.setattr(translations, "CHECKLISTS", tmp_path / "docs")

    def write(lang, **texts):
        rows = ",\n".join(f"  {json.dumps(k)}: {json.dumps(v if isinstance(v, dict) else {'text': v})}"
                          for k, v in texts.items())
        (tmp_path / f"{lang}.json").write_text('{\n "messages": {\n' + rows + "\n }\n}\n", encoding="utf-8")
    write("en", **{"a.x": "Media", "b.y": "Revenue"})
    write("fr", **{"a.x": "Médias", "b.y": "Ventes"})
    return write


def test_a_review_lasts_until_the_text_or_its_english_changes(small):
    translations.main(["stamp", "fr"])
    assert {e["status"] for e in translations.read("fr")["messages"].values()} == {translations.DRAFT}
    translations.main(["review", "fr", "--by", "AB", "--keys", "a."])
    fr = translations.read("fr")["messages"]
    assert (fr["a.x"]["status"], fr["a.x"]["by"], fr["b.y"]["status"]) == ("reviewed", "AB", translations.DRAFT)

    small("fr", **{**fr, "a.x": {**fr["a.x"], "text": "Les médias"}})       # edited after the review
    assert translations.unstamped("fr") == ["a.x"]
    translations.main(["stamp", "fr"])
    assert translations.read("fr")["messages"]["a.x"]["status"] == translations.DRAFT

    small("en", **{"a.x": "Paid media", "b.y": "Revenue"})                    # the English moved on
    assert translations.stale("fr") == ["a.x"]
    with pytest.raises(SystemExit, match="a.x"):
        translations.main(["stamp", "fr"])
    translations.main(["stamp", "fr", "--accept", "a.x"])
    assert translations.stale("fr") == []


def test_the_footer_says_how_much_is_reviewed(monkeypatch):
    cat = i18n.catalogue("fr")
    some = {**cat, "messages": {**cat["messages"], "grade.A": {"text": "Solide", "status": "reviewed"}}}
    with i18n.use("fr"):
        assert "pas encore relue" in i18n.review_state(["grade.A", "grade.B"])
        monkeypatch.setattr(i18n, "catalogue", lambda lang: some)
        partly, wholly = i18n.review_state(["grade.A", "grade.B"]), i18n.review_state(["grade.A"])
        assert "1" in partly and "2" in partly and partly != wholly and "pas encore" not in wholly
    assert i18n.review_state(["grade.A"]) is None                             # English


# ------------------------------------------------------------------ words

# Words that would promise more than the English does. A negation in front is
# fine ("ne prouve pas"), and so is a word the English itself has.
CERTAIN = {"fr": (r"\b(prouv\w+|garanti\w*|certain|certaine|certainement|sûrement|assurément|toujours|jamais)\b",
                  r"\b(prove\w*|proof|guarant\w+|certain\w*|sure\w*|always|never|still|ever|keep\w*|known?|some)\b")}
# English hedges, and the words that keep them.
HEDGES = {"fr": [(r"\b(likely|probably)\b", r"probabl|vraisembl"), (r"\bunclear\b", r"incertain|pas clair|flou"),
                 (r"\bnot yet\b|n't yet\b|n't .* yet\b", r"pas encore|encore (in|im|non|sans)|aucun")]}


def tone_problems(lang: str, key: str, english: str, text: str) -> list[str]:
    said, allowed = CERTAIN[lang]
    out = []
    if (m := re.search(said, text, re.I)) and not re.search(allowed, english, re.I):
        out.append(f"{key}: {m[0]!r} is stronger than the English")
    out += [f"{key}: loses {m[0]!r}" for en, kept in HEDGES[lang]
            if (m := re.search(en, english, re.I)) and not re.search(kept, text, re.I)]
    return out


@pytest.mark.parametrize("lang", OTHERS)
def test_a_translation_is_as_careful_as_the_english(lang):
    theirs = i18n.catalogue(lang)["messages"]
    assert [p for k, e in EN.items() for p in tone_problems(lang, k, e["text"], theirs[k]["text"])] == []


def test_the_tone_check_can_fail():
    assert tone_problems("fr", "k", "TV probably clears it", "TV le dépasse")
    assert tone_problems("fr", "k", "TV clears it", "TV le dépasse certainement")
    assert not tone_problems("fr", "k", "TV probably clears it", "TV le dépasse probablement")


# ---------------------------------------------------------------- numbers

def numbers(lang: str, currency: str = "CAD") -> list[str]:
    from rapid_mmm.report import fmt
    with i18n.use(lang, currency):
        return [str(x) for x in (
            fmt.compact(1_234_567), fmt.compact(54_321), fmt.signed_compact(-1_500), fmt.compact(2.4e9),
            fmt.ratio(2.396), fmt.pct(0.163), fmt.points(-4.1), fmt.pct_range(0.15, 0.19),
            fmt.day(date(2025, 12, 22)), fmt.month(date(2025, 8, 1)), fmt.one(), fmt.dollars_or_cents(2.4),
            fmt.dollars_or_cents(0.43), fmt.count_word(3), i18n.join(["a", "b", "c"]))]


def test_numbers_dates_and_lists_read_as_each_language_writes_them():
    """Written out by hand: French has a comma, a no-break space before a
    unit or the currency, and a narrow one before %."""
    pytest.importorskip("reportlab")
    assert numbers("en") == [
        "1.23M", "54.3k", "−1.50k", "2.40B", "2.40", "16%", "−4.1%", "15%–19%", "22 Dec 2025", "Aug 2025", "$1",
        "about $2.40", "about 43 cents", "three", "a, b and c"]
    assert numbers("fr") == [
        "1,23\u00a0M", "54,3\u00a0k", "−1,50\u00a0k", "2,40\u00a0Md", "2,40", "16\u202f%", "−4,1\u202f%",
        "15\u202f%–19\u202f%", "22 déc. 2025", "août 2025", "1\u00a0$", "environ 2,40\u00a0$", "environ 0,43\u00a0$",
        "trois", "a, b et c"]
    assert numbers("fr", "EUR")[10] == "1\u00a0€"
    # The currency changes its symbol and nothing else (0.12.2; English said "$1" for every currency).
    assert numbers("en", "EUR") == [x.replace("$", "€") for x in numbers("en")]


def test_french_punctuation_never_starts_a_line():
    """The space before : ; ? ! % and inside « » is a no-break one."""
    texts = [e["text"] for e in i18n.catalogue("fr")["messages"].values()]
    assert [s for s in texts if re.search(r" [:;?!%»]|« ", s)] == []
    assert any("\u00a0:" in s for s in texts)


JS = r"""
const { Language } = require(process.argv[1]);
const c = JSON.parse(require("fs").readFileSync(0, "utf8"));
const L = new Language(c.lang, c.data);
process.stdout.write(JSON.stringify({
  texts: c.texts.map((t) => L.t(t[0], t[1])),
  money: c.money.map((m) => L.money(m[0], m[1], c.symbols)),
  joins: c.joins.map((j) => L.join(j)), percent: L.percent(L.marks("4.1")) }));
"""


@pytest.mark.parametrize("lang", list(i18n.LANGUAGES))
def test_the_page_writes_as_python_does(node, lang):  # noqa: F811
    """i18n.js and i18n.py, on every message of the dashboard's page and the
    wizard's with counts of 0, 1, 2 and 11 and both ways of every choice, and
    on money."""
    cat = i18n.catalogue(lang)
    cases = []
    for key in (k for k in cat["messages"] if k.startswith(("page.", "wizard."))):
        choices = {}

        def walk(nodes):
            for n in nodes:
                if isinstance(n, str) or n[0] == "#":
                    continue
                kind = {"plural": [0, 1, 2, 11]}.get(n[0]) or (list(n[2]) if n[0] == "select" else ["x", 3])
                if n[0] != "arg" or n[1] not in choices:
                    choices[n[1]] = kind
                for b in (n[2].values() if n[0] != "arg" else ()):
                    walk(b)
        walk(i18n.parse(cat["messages"][key]["text"]))
        for i in range(max([len(v) for v in choices.values()], default=1)):
            cases.append([key, {k: v[i % len(v)] for k, v in choices.items()}])
    money = [[v, c] for v in (1_234_567, 54_321, 5_432, 950, -12_000, 0, 3.2e9, None) for c in ("CAD", "EUR", "JPY", "")]
    joins = [[], ["a"], ["a", "b"], ["a", "b", "c"]]
    data = {"format": cat["format"], "messages": {k: v["text"] for k, v in cat["messages"].items()}}
    out = subprocess.run([node, "-e", JS, str(I18N_JS)], capture_output=True, encoding="utf-8", check=True,
                         input=json.dumps({"lang": lang, "data": data, "texts": cases, "money": money, "joins": joins,
                                           "symbols": i18n.PAGE_SYMBOLS}))
    got = json.loads(out.stdout)
    with i18n.use(lang):
        assert got["texts"] == [i18n.t(k, **p) for k, p in cases]
        assert got["money"] == [dashboard.money(v, c) for v, c in money]
        assert got["joins"] == [i18n.join(j) for j in joins]
        assert got["percent"] == i18n.percent(i18n.marks("4.1"))


# ------------------------------------------------------- the tools' sentences

def test_a_tools_figures_take_the_languages_marks():
    with i18n.use("fr"):
        assert figures_in_text("−C$1.2k, 45% and 1,234.5 in 2025-12-22") == (
            "−1,2\u00a0k\u00a0$CA, 45\u202f% and 1\u202f234,5 in 2025-12-22")
        assert known("An engine's own prose, which no message has.", {}) is None


@pytest.mark.parametrize("lang", OTHERS)
def test_every_fixed_tool_sentence_is_recognised(lang):
    """Those without a value, word for word."""
    theirs = i18n.catalogue(lang)["messages"]
    fixed = {k: e["text"] for k, e in EN.items() if k.startswith("tool.") and "{" not in e["text"]}
    assert len(fixed) > 20
    with i18n.use(lang):
        missed = {k: known(s, {}) for k, s in fixed.items()
                  if known(s, {}) not in {theirs[j]["text"] for j, x in EN.items() if x["text"] == s}}
    assert missed == {}


def filled(message: str) -> list[dict]:
    """Values for a tool's message, one set for each way its choices go."""
    from rapid_mmm.known_text import _kind
    choices, args = {}, {}

    def walk(nodes):
        for n in nodes:
            if isinstance(n, str) or n[0] == "#":
                continue
            if n[0] == "arg":
                args[n[1]] = {"names": "tv", "said": "None needed.", "word": f"{len(args) + 2}.5",
                              "text": f"{len(args) + 2}.25"}[_kind(n[1])]
            else:
                choices[n[1]] = [1, 3] if n[0] == "plural" else list(n[2])
                for branch in n[2].values():
                    walk(branch)
    walk(i18n.parse(message))
    ways = [{**args, **dict(zip(choices, way))} for way in itertools.product(*choices.values())]
    # A list is as long as its count says.
    return [w for w in ways if not any(k.endswith("_n") for k in choices) or all(
        v == 1 for k, v in w.items() if k.endswith("_n"))]


@pytest.mark.parametrize("lang", OTHERS)
def test_a_tools_sentence_with_values_comes_back_with_the_same_values(lang):
    """Each message with values, written in English, recognised and written
    again: the same choice, each value in its own place."""
    names, wrong, tried = {"tv": "TV"}, [], 0
    for key, entry in EN.items():
        if not key.startswith("tool.") or "{" not in entry["text"]:
            continue
        for params in filled(entry["text"]):
            english = str(i18n.t(key, **params))
            with i18n.use(lang):
                said = {k: known(v, names) if isinstance(v, str) and k not in ("noun",) and v[0] in "N0123456789t"
                        and known(v, names) else figures_in_text(names.get(v, v)) if isinstance(v, str) else v
                        for k, v in params.items()}
                want, got = str(i18n.t(key, **said)), known(english, names)
            tried += 1
            if got != want:
                wrong.append((key, english, got, want))
    assert tried > 150 and wrong == []


# Pairs a sentence must keep in the English order, or a range turns round.
ORDERED = [("lo", "hi"), ("start", "end"), ("low", "high")]


@pytest.mark.parametrize("lang", OTHERS)
def test_a_range_keeps_its_ends_in_order(lang):
    theirs = i18n.catalogue(lang)["messages"]
    swapped = [k for k, e in EN.items() for a, b in ORDERED
               if f"{{{a}}}" in e["text"] and f"{{{b}}}" in e["text"]
               and (e["text"].index(f"{{{a}}}") < e["text"].index(f"{{{b}}}"))
               != (theirs[k]["text"].index(f"{{{a}}}") < theirs[k]["text"].index(f"{{{b}}}"))]
    assert swapped == []


def test_every_models_average_isnt_the_average_of_the_models():
    """"Every model's average return" had become "le rendement moyen de tous
    les modèles", a looser rule: the budget-cut rule on the decision slide."""
    theirs = i18n.catalogue("fr")["messages"]
    assert [k for k, e in theirs.items() if re.search(r"moyen\w* de (tous|toutes|l'ensemble)", e["text"])
            and re.search(r"every model|all models|each model", EN[k]["text"], re.I)] == []


def test_one_english_text_with_two_translations_stops(monkeypatch):
    labels = {"labels": {"models": {}, "channels": {}}}
    with i18n.use("fr"), pytest.raises(InternalError, match="two translations"):
        dashboard.sentences({**labels, "a": "Flat", "b": "Flat"}, {**labels, "a": "Constant", "b": "Plat"})


def test_a_language_never_changes_a_number():
    labels = {"labels": {"models": {}, "channels": {}}}
    with i18n.use("fr"), pytest.raises(InternalError, match="roi"):
        dashboard.sentences({**labels, "roi": 1.5}, {**labels, "roi": 1.6})


# -------------------------------------------------------------- the report

@pytest.fixture(scope="module")
def decks():
    """Business F in English, each language and the made-up one."""
    if os.environ.get("REQUIRE_REPORT") != "1":
        for mod in ("reportlab", "pypdf", "fontTools", "pandas"):
            pytest.importorskip(mod)
    from rapid_mmm.report import build_report
    return {lang: build_report(RUN_F, lang=lang) for lang in ("en", *OTHERS, i18n.PSEUDO)}


def drawn(deck) -> list[list[dict]]:
    """Each slide's pieces of text as they are placed."""
    from rapid_mmm.report.draw import lay_out
    with deck.language():
        return [[p for p in lay_out(s) if p["t"] == "text"] for s in deck.slides]


def outside(text: str) -> str:
    """What stands outside the made-up language's marks."""
    out, depth = [], 0
    for ch in text:
        depth += (ch == "⟦") - (ch == "⟧")
        if not depth and ch != "⟧":
            out.append(ch)
    return "".join(out)


# Names, which no language translates: the business's, its regions', the
# engines' (two with their versions) and the product's.
NAMES = (r"Business F|Rapid MMM|rapid-mmm hb \(PyMC [\d.]+\)|Google Meridian [\d.]+|PyMC-Marketing|Meridian|Robyn|CAD|YOUR AGENCY|"
         r"(?:AB|BC|MB|NS|ON|QC|SK) [A-Z]\w+(?: City)?")
# Month names and a list's last comma come from the language's format, not
# from a message.
MONTHS = r"\b(?:" + "|".join(i18n.formats("en")["months"]) + r")\b|, and "


def test_no_slide_text_bypasses_the_catalogue(decks):
    """In the made-up language every catalogue text is between marks, so a
    word outside them was written in the code."""
    loose = {(s.kind, w) for s, pieces in zip(decks[i18n.PSEUDO].slides, drawn(decks[i18n.PSEUDO]))
             for w in re.findall(r"[^\W\d_]{3,}", re.sub(f"{NAMES}|{MONTHS}", "",
                                                         outside(" ".join(p["s"] for p in pieces)), flags=re.I))}
    assert loose == set()


def test_the_bypass_check_can_fail():
    assert outside("⟦Revenue⟧ by region ⟦a ⟦b⟧~⟧") == " by region "


def words(text: str) -> set[str]:
    return {w.lower() for w in re.findall(r"[^\W\d_]{3,}", text)}


def own_names(run_file: Path) -> set[str]:
    """The words of a run's own names: its client, its regions, the vendors
    in its media file, its models' engines and its currency, which only its
    models may name."""
    run = json.loads(run_file.read_text(encoding="utf-8"))
    exports = [run_file.parent / m["export"] / "model_info.json" for m in run["models"].values()]
    names = [run["client"], run.get("currency") or "", *run["white_label"].values(),
             *(json.loads(p.read_text(encoding="utf-8")).get("currency") or "" for p in exports),
             *(run.get("region_labels") or {}).values(), "Rapid MMM PyMC-Marketing Meridian Robyn"]
    # A label with no built-in translation stays as the run file writes it.
    names += [x for x in run["channel_labels"].values() if not i18n.has_words(x, None)]
    for key, column in (("weekly_data", "geo"), ("media_detail", "vendor")):
        if run.get(key):
            with open(run_file.parent / run[key], encoding="utf-8-sig", newline="") as f:
                names += {row[c].replace("_", " ") for row in csv.DictReader(f) for c in row if c.lower() == column}
    return words(" ".join(names))


@pytest.mark.parametrize("run", ["data/report.json", "data/business_c/report_2026-12-14.json",
                                 "data/business_d/report.json", "data/business_e/report.json"])
def test_no_other_business_shows_a_text_outside_the_catalogue(run):
    """The slides business F doesn't have: experiments, vendors, ungraded
    channels, a business with three engines or 18 regions."""
    for mod in ("reportlab", "pandas"):
        pytest.importorskip(mod)
    from rapid_mmm.report import build_report
    with i18n.use(i18n.PSEUDO):
        own = own_names(ROOT / run)
    deck = build_report(ROOT / run, lang=i18n.PSEUDO)
    loose = {(s.kind, w) for s, pieces in zip(deck.slides, drawn(deck))
             for w in words(re.sub(MONTHS, "", outside(" ".join(p["s"] for p in pieces)))) - own}
    assert loose == set()


def test_no_sentence_is_written_where_slides_are_drawn():
    """A sentence in a drawing module can't be translated. Three words or
    more, outside docstrings and errors."""
    import ast
    found = []
    for name in ("draw", "draw_appendix", "layout", "model", "fmt", "pdf"):
        tree = ast.parse((ROOT / "src" / "rapid_mmm" / "report" / f"{name}.py").read_text(encoding="utf-8"))
        skip = {id(x) for n in ast.walk(tree) if isinstance(n, (ast.Raise, ast.Expr)) for x in ast.walk(n)
                if isinstance(n, ast.Raise) or isinstance(n.value, ast.Constant)}
        found += [(name, n.lineno, n.value) for n in ast.walk(tree) if isinstance(n, ast.Constant)
                  and isinstance(n.value, str) and id(n) not in skip and re.search(r"[A-Za-z]{2,} \w+ \w{2,}", n.value)]
    assert found == []


def figures_said(texts, lang: str) -> Counter:
    """Every figure as (sign, value, unit), whatever the language's marks:
    "−4.1%" and "−4,1 %" are one figure, "−41 %" and "+4,1 %" are others."""
    f = i18n.formats(lang)
    units = {pattern.replace("{n}", "").strip(): scale for scale, pattern in f["units"]}
    group, dec = re.escape(f["group"]), re.escape(f["decimal"])
    figure = re.compile(rf"([+−]?)(?:C\$|[$€£])?((?:\d{{1,3}}(?:{group}\d{{3}})+|\d+)(?:{dec}\d+)?)"
                        rf"(?:[\u00a0\u202f]?({'|'.join(map(re.escape, units))}|%)(?!\w))?")
    out = Counter()
    for text in texts:
        if re.fullmatch(r"#[0-9A-Fa-f]{3,8}", text):        # a colour
            continue
        for sign, digits, unit in figure.findall(text):
            value = Decimal(digits.replace(f["group"], "").replace(f["decimal"], "."))
            out[sign, value * int(units.get(unit, 1)), "%" if unit == "%" else ""] += 1
    return out


def figure_problems(english, translated, lang: str) -> list:
    """Figures a slide's translation loses or adds. It may add ones ("1 $ de
    plus" for "the next dollar"), and writes "33 cents" as 0,33 $."""
    from rapid_mmm.report.model import texts as every_text

    def texts(slide):       # "0.12.3" is a version, not a figure (A17's link, 0.12.4)
        return [s.replace(f"v{__version__}", "").replace(f"version {__version__}", "") for s in every_text(slide)]
    # What is quoted in English keeps the English marks.
    quote = i18n.catalogue(lang)["messages"]["dash.own_words"]["text"].split("{")[0]
    halves = [s.partition(quote) for s in texts(translated)]
    ours = figures_said(texts(english), "en")
    theirs = figures_said([a for a, _, _ in halves], lang) + figures_said([b for _, _, b in halves], "en")
    cents = Counter({("", Decimal(n), ""): 1 for s in texts(english) for n in re.findall(r"(\d+) cents", s)})
    lost, added = ours - theirs - cents, theirs - ours
    return [(english.kind, *x) for x in lost] + [
        (translated.kind, *x) for x in added if x[1] != 1 and ("", x[1] * 100, "") not in cents]


@pytest.mark.parametrize("lang", OTHERS)
def test_every_slide_has_the_same_figures(decks, lang):
    assert len(decks[lang].slides) == len(decks["en"].slides)
    assert [p for a, b in zip(decks["en"].slides, decks[lang].slides) for p in figure_problems(a, b, lang)] == []


def test_the_figure_check_can_fail():
    """The first version compared digits alone and passed the last three."""
    english = figures_said(["+4.1%, 1.5M in 1,234 weeks"], "en")
    assert figures_said(["+4,1\u202f%, 1,5\u00a0M en 1\u202f234 semaines"], "fr") == english
    for wrong in ("−4,1\u202f%, 1,5\u00a0M en 1\u202f234", "+41\u202f%, 1,5\u00a0M en 1\u202f234",
                  "+4,1\u202f%, 1,5\u00a0k en 1\u202f234"):
        assert figures_said([wrong], "fr") != english


def english_left(texts) -> list[str]:
    """English words in a French text, but for what is marked as English."""
    found = re.compile(r"\b(?:the|of|none|also|needed|which|with|is|are|than|week|other)\b")
    return [s for s in texts if found.search(s.split("(en anglais)")[0])]


@pytest.mark.parametrize("run", ["data/business_d/report.json", "data/business_e/report.json"])
def test_the_other_businesses_in_french(run):
    """What F doesn't have (experiments, a preprocessed model, ungraded
    channels): the same figures, no unmarked English, and a footer that
    counts every text written, those written while drawing included."""
    for mod in ("reportlab", "pandas"):
        pytest.importorskip(mod)
    from rapid_mmm.report import build_report
    from rapid_mmm.report.business import DRAWN_LATER
    from rapid_mmm.report.draw import lay_out
    from rapid_mmm.report.model import texts
    english, french = build_report(ROOT / run, lang="en"), build_report(ROOT / run, lang="fr")
    assert [p for a, b in zip(english.slides, french.slides) for p in figure_problems(a, b, "fr")] == []
    assert [x for s in french.slides for x in english_left(texts(s))] == []
    with french.language():
        for s in french.slides:
            lay_out(s)
        late = {k for k in i18n.said() if not k.startswith((*DRAWN_LATER, "review."))}
    counted = {t.key for s in french.slides for t in all_texts(s)}
    assert late <= counted


def all_texts(x):
    """Every catalogue text inside a slide, those inside others too."""
    if isinstance(x, i18n.Text):
        yield x
        x = x.params
    if hasattr(x, "__dataclass_fields__"):
        x = vars(x)
    if isinstance(x, dict):
        x = x.values()
    if isinstance(x, (list, tuple, type({}.values()))):
        for v in x:
            yield from all_texts(v)


def test_the_dashboards_review_state_counts_every_text_it_writes(tmp_path, monkeypatch):
    said, counted = set(), set()
    real, state = dashboard.sentences, i18n.review_state

    def spy(english, other):
        out = real(english, other)
        said.update(i18n.said())
        return out

    def count(keys):
        keys = set(keys)
        if i18n.active() == "fr":
            counted.update(keys)
        return state(keys)
    monkeypatch.setattr(dashboard, "sentences", spy)
    monkeypatch.setattr(i18n, "review_state", count)
    dashboard.build(None, tmp_path, run=ROOT / "data" / "business_e" / "report.json", langs=["en", "fr"])
    assert len(said) > 100 and said <= counted
    assert {k for k in EN if k.startswith("page.")} <= counted


def raw(x):
    """A slide's data without its words."""
    if isinstance(x, dict):
        return {k: raw(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [raw(v) for v in x]
    return "" if isinstance(x, str) else x


@pytest.mark.parametrize("lang", OTHERS)
def test_every_chart_has_the_same_data(decks, lang):
    for a, b in zip(decks["en"].slides, decks[lang].slides):
        assert (a.kind, a.headline_rule, raw(a.data)) == (b.kind, b.headline_rule, raw(b.data))


def off_the_slide(pieces) -> list[str]:
    from rapid_mmm.report.layout import H, W, text_width
    out = []
    for p in pieces:
        w = text_width(p["s"], p["w"], p["size"], p["ls"])
        x = p["x"] - {"start": 0, "middle": w / 2, "end": w}[p["anchor"]]
        if x < 0 or x + w > W or p["y"] > H:
            out.append(p["s"])
    return out


@pytest.mark.parametrize("lang", OTHERS)
def test_text_stays_on_the_slide(decks, lang):
    """Where the English does (its A1 region cards run over: a known fault)."""
    for s, ours, theirs in zip(decks[lang].slides, drawn(decks["en"]), drawn(decks[lang])):
        assert len(off_the_slide(theirs)) <= len(off_the_slide(ours)), (s.kind, s.headline, off_the_slide(theirs))


def test_the_fit_check_can_fail(decks):
    piece = {"s": "Chiffre d'affaires", "w": "r", "size": 20, "ls": 0, "x": 1550, "y": 100, "anchor": "start"}
    assert off_the_slide([piece]) and not off_the_slide([{**piece, "anchor": "end"}])


@pytest.mark.parametrize("lang", OTHERS)
def test_a_translated_report_says_its_language_and_that_it_is_a_draft(decks, lang):
    from rapid_mmm.report.html import render_html
    html = render_html(decks[lang])
    assert re.search(rf'<html[^>]* lang="{lang}"', html)
    if not any(e["status"] == i18n.REVIEWED for e in i18n.catalogue(lang)["messages"].values()):
        note = i18n.catalogue(lang)["messages"]["review.none"]["text"]
        feet = [" ".join(p["s"] for p in pieces) for pieces in drawn(decks[lang])]
        assert sum(note in f for f in feet) >= len(feet) - 3       # not on the cover and dividers
    meta = json.loads(decks[lang].to_json())["meta"]
    assert (meta["lang"], meta["dir"]) == (lang, i18n.direction(lang))
    assert "lang" not in json.loads(decks["en"].to_json())["meta"]


def test_a_runs_own_period_is_kept_and_named_as_written():
    """A period label written by hand has no translation: it is shown as it
    is, and the notes say so. The default label is written in the language."""
    pytest.importorskip("pandas")
    from rapid_mmm.report import data
    default = data.load(RUN_F, {"period_label": None}).run["period_label"]
    assert default == "Jan 2023 – Dec 2025"
    with i18n.use("fr", "CAD"):
        generated = data.load(RUN_F, {"period_label": default})
        by_hand = data.load(RUN_F, {"period_label": "Our three years"})
        translated = data.load(RUN_F, {"period_label": "Our three years",
                                       "translations": {"fr": {"Our three years": "Nos trois années"}}})
        listed = ["Our three years" in x.left_as_written() or default in x.left_as_written()
                  for x in (generated, by_hand, translated)]
    assert generated.run["period_label"] == "janv. 2023 – déc. 2025"
    assert by_hand.run["period_label"] == "Our three years"
    assert translated.run["period_label"] == "Nos trois années"
    assert listed == [False, True, False]


# ----------------------------------------------------------- the dashboard

@pytest.fixture(scope="module")
def page(tmp_path_factory):
    """Business F's page, with every language and the made-up one."""
    return dashboard.build(None, tmp_path_factory.mktemp("page"), run=RUN_F,
                           langs=[*i18n.LANGUAGES, i18n.PSEUDO])


@pytest.fixture(scope="module")
def read(node, page):  # noqa: F811
    return {lang: read_page(node, page, f"?lang={lang}") for lang in (*i18n.LANGUAGES, i18n.PSEUDO)}


def shown(got: dict) -> list[tuple[str, str]]:
    """(tab, text) for everything a reader can see or hover. "lower" names a
    band's lower edge in app.js, which keeps it out of legends and tooltips."""
    def strings(x):
        if isinstance(x, dict):
            for k, v in x.items():
                if k not in ("id", "tab", "type", "href", "kind"):
                    yield from strings(v)
        elif isinstance(x, list):
            for v in x:
                yield from strings(v)
        elif isinstance(x, str) and x != "lower":
            yield x
    return [(tab, s) for tab, what in got["tabs"].items() for s in strings(what)]


def test_no_page_text_bypasses_the_catalogue(read):
    loose = {(tab, s) for tab, s in shown(read[i18n.PSEUDO])
             if re.search(r"[^\W\d_]{3,}", re.sub(NAMES + r"|\bchart-[\w-]+", "", outside(s), flags=re.I))}
    assert loose == set()


@pytest.mark.parametrize("lang", OTHERS)
def test_every_tab_is_in_the_language(read, lang):
    """Sentences of four words or more that read the same in English."""
    english = {s for _, s in shown(read["en"])}
    assert {(tab, s) for tab, s in shown(read[lang])
            if s in english and len(re.findall(r"[^\W\d_]{2,}", re.sub(NAMES, "", s))) > 3} == set()


@pytest.mark.parametrize("lang", OTHERS)
def test_no_english_is_left_inside_a_sentence(read, lang):
    """Inside a translated line too: the tests above passed a page that said
    "None", "Also needed" and the optimiser's method in English, since a
    line with one translated word isn't an English line, and a text marked
    as the software's own counts as marked."""
    text = "\n".join(s for _, s in shown(read[lang]))
    with i18n.use(lang):
        own = i18n.t("dash.own_words", text="")
    assert str(own).strip() and str(own).strip() not in text
    english = re.compile(r"\b(?:the|of|and|none|also|needed|which|with|is|are|on the)\b", re.I)
    assert [s for s in text.split("\n") if english.search(s)] == []


def test_a_chart_axis_with_no_format_of_its_own_follows_the_language():
    """The ROI axes said 0.5 on a French page: Chart.js formats them."""
    app = ROOT / "src" / "rapid_mmm" / "dashboard_assets" / "app.js"
    assert "Chart.defaults.locale = LANG;" in app.read_text(encoding="utf-8")


@pytest.mark.parametrize("lang", OTHERS)
def test_every_chart_on_the_page_has_the_same_data(read, lang):
    def points(got):
        return [[d.get("data") for d in c.get("datasets", [])] for t in got["tabs"].values() for c in t["charts"]]
    assert points(read["en"]) == points(read[lang]) and any(points(read["en"]))


def test_the_page_opens_in_english_and_a_run_files_language_is_used(node, page, tmp_path):  # noqa: F811
    assert read_page(node, page) == read_page(node, page, "?lang=en") == read_page(node, page, "?lang=xx")
    from rapid_mmm.report.data import run_language
    (tmp_path / "r.json").write_text('{"language": "fr"}', encoding="utf-8")
    assert run_language(tmp_path / "r.json") == "fr" and run_language(tmp_path / "r.json", "en") == "en"
    (tmp_path / "r.json").write_text("{}", encoding="utf-8")
    assert run_language(tmp_path / "r.json") == "en"
    (tmp_path / "workspace.json").write_text('{"language": "fr"}', encoding="utf-8")
    assert run_language(tmp_path / "r.json") == "fr"


def test_the_languages_never_change_the_embedded_numbers(page, tmp_path):
    """The page's data is the English build's, whatever languages it carries."""
    from dashboard_helpers import embedded
    alone = dashboard.build(None, tmp_path, run=RUN_F, langs=["en"])
    ours, theirs = (hashlib.sha256(json.dumps(embedded(p), sort_keys=True).encode()).hexdigest() for p in (page, alone))
    assert ours == theirs
