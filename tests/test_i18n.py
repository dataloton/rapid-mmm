"""The catalogue's machinery: messages, plurals, lists, languages and the
strings that remember how they were made. What each language says is checked
in tests/test_languages.py."""

import copy
import json

import pytest

from rapid_mmm import i18n
from rapid_mmm.errors import InternalError, UserValueError


def write(message: str, lang: str = "en", **params) -> str:
    return i18n._write(i18n.parse(message), params, lang)


def test_placeholders_and_their_modifiers():
    assert write("{a} and {b, cap}", a="tv", b="radio") == "tv and Radio"
    assert write("{n, spell} left", n=3) == "three left"
    assert write("{n, spell, cap} left", n=3) == "Three left"
    assert write("{n, spell} left", n=11) == "11 left"


def test_an_apostrophe_is_an_apostrophe():
    assert write("l'effet d'{x} n'est pas sûr", x="un test") == "l'effet d'un test n'est pas sûr"


def test_plurals_and_exact_counts():
    m = "{n, plural, =0 {none} one {# model} other {# models}}"
    assert [write(m, n=n) for n in (0, 1, 2)] == ["none", "1 model", "2 models"]


def test_an_empty_exact_branch_writes_nothing():
    """"=1 {}" is a branch, not a missing one."""
    m = "TV{n, plural, =1 {} other { and # more}}"
    assert write(m, n=1) == "TV"
    assert write(m, n=4) == "TV and 4 more"


def test_french_counts_nought_as_singular():
    m = "{n, plural, one {# modèle} other {# modèles}}"
    assert [write(m, "fr", n=n) for n in (0, 1, 2)] == ["0 modèle", "1 modèle", "2 modèles"]


def test_a_select_inside_a_plural_keeps_its_count():
    m = "{n, plural, one {# test {k, select, up {rose} other {fell}}} other {# tests {k, select, up {rose (#)} other {fell}}}}"
    assert write(m, n=1, k="up") == "1 test rose"
    assert write(m, n=3, k="up") == "3 tests rose (3)"
    assert write(m, n=3, k="?") == "3 tests fell"


def test_a_hash_outside_a_plural_is_only_a_hash():
    assert write("slide #{n}", n=3) == "slide #3"


@pytest.mark.parametrize("bad", ["{n", "a } b", "{n, plural, one {x}}", "{n, plural, other {x}", "{n, shout}", "{}"])
def test_a_broken_message_stops(bad):
    with pytest.raises(InternalError):
        i18n.parse(bad)


def test_a_missing_value_or_key_stops():
    with pytest.raises(InternalError, match="no value for 'b'"):
        write("{a} {b}", a=1)
    with pytest.raises(InternalError, match="no text 'no.such.key'"):
        i18n.t("no.such.key")


def test_a_text_is_a_string_that_remembers():
    s = i18n.t("fmt.all_models", n=3)
    assert s == "all three models" and isinstance(s, str)
    assert (s.key, s.params) == ("fmt.all_models", {"n": 3})
    assert json.dumps([s]) == '["all three models"]'
    kept = copy.deepcopy(s)            # the slide model is deep-copied to JSON
    assert (kept, kept.key, kept.params) == (s, s.key, s.params)


def test_lists():
    assert [i18n.join(x) for x in ([], ["a"], ["a", "b"], ["a", "b", "c"])] == ["", "a", "a and b", "a, b and c"]
    assert i18n.join(["a", "b", "c"], "or") == "a, b or c"
    assert i18n.join(["a", "b", "c"], "clauses") == "a, b, and c"


def test_the_language_lasts_only_for_its_block():
    assert i18n.active() == "en"
    with pytest.raises(ZeroDivisionError):
        with i18n.use("fr", "EUR"):
            assert (i18n.active(), i18n.currency()) == ("fr", "EUR")
            1 / 0
    assert (i18n.active(), i18n.currency()) == ("en", None)


def test_codes_are_forgiving_and_unknown_ones_are_refused():
    assert i18n.resolve("FR") == "fr"
    with pytest.raises(UserValueError) as e:
        i18n.resolve("klingon")
    for code, (name, _) in i18n.LANGUAGES.items():
        assert f"{code} ({name})" in str(e.value)


def test_one_unit_of_the_currency():
    """And the next one: "the next dollar", "the next €1"."""
    with i18n.use("en", "CAD"):
        assert (i18n.one(), i18n.t("fmt.one_more")) == ("$1", "dollar")
    with i18n.use("en", "EUR"):
        assert (i18n.one(), i18n.t("fmt.one_more")) == ("€1", "€1")          # "$1" before 0.12.2, "dollar" before 0.12.4
    with i18n.use("fr", "EUR"):
        assert (i18n.one(), i18n.t("fmt.one_more")) == ("1\u00a0€", "1\u00a0€")
    with i18n.use("fr", "SEK"):
        assert i18n.one() == "1\u00a0SEK"


def test_with_no_currency_an_amount_is_a_bare_number():
    """Dollars before 0.12.4, whatever the amounts were in."""
    for none in (None, ""):
        with i18n.use("en", none):
            assert (i18n.one(), i18n.t("fmt.one_more"), i18n.amount("2.40")) == ("unit spent", "unit spent", "2.40")
        with i18n.use("fr", none):
            assert (i18n.one(), i18n.t("fmt.one_more"), i18n.amount("2,40")) == ("1 unité dépensée", "1 unité", "2,40")


def test_the_made_up_language_marks_and_lengthens():
    with i18n.use(i18n.PSEUDO):
        s = i18n.t("grade.not_graded")
        assert s.startswith("⟦not graded~") and s.endswith("⟧")
        assert len(s) >= 1.3 * len("not graded")
        assert i18n.capped(s).startswith("⟦Not graded")


@pytest.mark.parametrize("lang", list(i18n.LANGUAGES))
def test_a_page_gets_its_own_texts_and_says_who_has_reviewed_them(lang):
    page = i18n.for_page(lang, "wizard.")
    assert page["messages"] and all(key.startswith("wizard.") for key in page["messages"])
    assert (page["name"], page["dir"]) == i18n.LANGUAGES[lang] and page["format"] == i18n.formats(lang)
    assert (page["review"] is None) == (lang == "en")
