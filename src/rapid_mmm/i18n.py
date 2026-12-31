"""The languages of the client report and the dashboard.

One catalogue per language, ``locales/<code>.json``, holds every sentence a
client reads and that language's number, date and list formats. ``t(key,
**params)`` writes a sentence in the active language and returns a ``Text``:
a string that also remembers its key and raw values, so the dashboard can
write the same sentence in another language.

The active language is English unless ``use(lang)`` sets another for one
build. The MCP tools never set one, so their answers stay English.

Messages are whole sentences in a small part of ICU MessageFormat:

    {name}                                a value
    {name, cap}                           with its first letter in capitals
    {n, spell}  {n, spell, cap}           a count in words up to ten
    {n, plural, one {# model} other {# models}}     also =0 {...}
    {kind, select, up {rose} other {fell}}

There is no quoting: an apostrophe is an apostrophe, and a message can't
hold a literal brace. ``dashboard_assets/i18n.js`` is the same formatter for
the page; a test holds the two equal.
"""

from __future__ import annotations

import json
import re
from contextlib import contextmanager
from contextvars import ContextVar
from functools import lru_cache
from pathlib import Path

from .errors import InternalError, UserValueError

LOCALES = Path(__file__).parent / "locales"
DEFAULT = "en"
# Made-up language for the tests: English inside ⟦ ⟧ and about 30% longer,
# so text that bypasses the catalogue, or doesn't fit, shows.
PSEUDO = "en-XA"
# Code -> (the language's name in itself, its direction).
LANGUAGES = {"en": ("English", "ltr"), "fr": ("Français", "ltr")}
ALIASES: dict[str, str] = {}
# The plural forms whole numbers take (CLDR 48). French also has "many",
# for exact millions; a count here never reaches one, so it reads "other".
PLURALS = {"en": ("one", "other"), "fr": ("one", "other")}

NO_BREAK = chr(0xA0)

# The commands' help for --lang and --langs.
_DEFAULTS = "(default: the run file's \"language\", else the one rapid-mmm init recorded, else English)"
REPORT_LANG_HELP = f"the language to write the report in: {', '.join(LANGUAGES)} {_DEFAULTS}"
LANG_HELP = f"the language the page opens in: {', '.join(LANGUAGES)} {_DEFAULTS}"
LANGS_HELP = "the languages the page carries in its menu, with spaces between (default: all of them)"

_active: ContextVar[str] = ContextVar("rapid_mmm_language", default=DEFAULT)
_currency: ContextVar[str | None] = ContextVar("rapid_mmm_currency", default=None)
_said: ContextVar[set | None] = ContextVar("rapid_mmm_texts_said", default=None)


class Text(str):
    """A finished string that remembers how it was made: ``key`` and
    ``params``. Any string operation on it gives a plain ``str``."""

    key: str | None
    params: dict

    def __new__(cls, value: str = "", key: str | None = None, params: dict | None = None):
        self = super().__new__(cls, value)
        self.key = key
        self.params = params or {}
        return self


# ---------------------------------------------------------------- languages

def resolve(code: str) -> str:
    """The language's code as the catalogue spells it ("FR" -> "fr"), or a
    refusal that lists the codes."""
    wanted = str(code).strip().replace("_", "-").lower()
    known = {k.lower(): k for k in LANGUAGES} | {k.lower(): v for k, v in ALIASES.items()}
    if wanted in known:
        return known[wanted]
    listed = ", ".join(f"{k} ({name})" for k, (name, _) in LANGUAGES.items())
    raise UserValueError(
        what=f"there is no language {str(code)!r}.",
        why=f"the report and the dashboard come in: {listed}.",
        next_step="use one of those codes, for example --lang fr.")


def active() -> str:
    return _active.get()


def currency() -> str | None:
    return _currency.get()


@contextmanager
def use(lang: str, currency: str | None = None):
    """Write in ``lang`` inside the block, with amounts in ``currency``."""
    if lang != PSEUDO:
        lang = resolve(lang)
    a, b, c = _active.set(lang), _currency.set(currency), _said.set(set())
    try:
        yield
    finally:
        _active.reset(a)
        _currency.reset(b)
        _said.reset(c)


def said() -> frozenset[str]:
    """The keys of the texts written so far in this ``use`` block."""
    return frozenset(_said.get() or ())


@lru_cache(maxsize=None)
def catalogue(lang: str) -> dict:
    """``{"format": {...}, "messages": {key: {"text": ...}}}``."""
    name = DEFAULT if lang == PSEUDO else lang
    cat = json.loads((LOCALES / f"{name}.json").read_text(encoding="utf-8"))
    # French puts a space before ":;?!%" that must not break a line. The
    # catalogue is written with ordinary spaces, which a reviewer can see.
    before, after = cat["format"].pop("no_break_before", ""), cat["format"].pop("no_break_after", "")
    spaces = [f" (?=[{re.escape(before)}])"] if before else []
    spaces += [f"(?<=[{re.escape(after)}]) "] if after else []
    if spaces:
        for entry in cat["messages"].values():
            entry["text"] = re.sub("|".join(spaces), NO_BREAK, entry["text"])
    return cat


REVIEWED = "reviewed"


def review_state(keys) -> "Text | None":
    """What a report or a page says about its translation, counted over the
    texts it uses (``keys``): not reviewed by a native speaker, partly, or
    all of it (``"status"`` in the catalogue). None in English."""
    lang = active()
    if lang in (DEFAULT, PSEUDO):
        return None
    messages = catalogue(lang)["messages"]
    texts = [k for k in set(keys) if k in messages and not k.startswith("review.")]
    done = sum(messages[k].get("status") == REVIEWED for k in texts)
    if not done:
        return t("review.none")
    return t("review.all") if done == len(texts) else t("review.some", done=done, of=len(texts))


def for_page(lang: str, prefix: str, used: frozenset[str] = frozenset()) -> dict:
    """What a web page needs to write itself in ``lang``
    (dashboard_assets/i18n.js): its own messages, which start with
    ``prefix``, the language's formats, and what the page says about its
    translation, counted over those messages and ``used``."""
    cat = catalogue(lang)
    name, reads = LANGUAGES.get(lang, (lang, "ltr"))
    messages = {k: v["text"] for k, v in cat["messages"].items() if k.startswith(prefix)}
    with use(lang):
        review = review_state(messages.keys() | used)
    return {"name": name, "dir": reads, "format": cat["format"], "review": review, "messages": messages}


def formats(lang: str | None = None) -> dict:
    return catalogue(lang or active())["format"]


def direction(lang: str | None = None) -> str:
    return LANGUAGES.get(lang or active(), ("", "ltr"))[1]


# ----------------------------------------------------------------- messages

_NAME = re.compile(r"\s*(\w+)\s*")
_BRANCH = re.compile(r"\s*(=\d+|\w+)\s*\{")


def parse(text: str) -> list:
    """The message as nodes: strings, ("arg", name, modifiers), ("#",) and
    ("plural" or "select", name, {branch: nodes})."""
    nodes, end = _parse(text, 0, False, False)
    if end != len(text):
        raise InternalError(f"unbalanced }} in the message {text!r}")
    return nodes


def _parse(s: str, i: int, nested: bool, plural: bool) -> tuple[list, int]:
    out: list = []
    plain = ""
    while i < len(s):
        ch = s[i]
        if ch == "}":
            if not nested:
                return out + ([plain] if plain else []), i
            break
        if ch == "#" and plural:
            out += ([plain] if plain else []) + [("#",)]
            plain, i = "", i + 1
        elif ch == "{":
            if plain:
                out.append(plain)
                plain = ""
            node, i = _placeholder(s, i + 1, plural)
            out.append(node)
        else:
            plain, i = plain + ch, i + 1
    else:
        if nested:
            raise InternalError(f"a branch isn't closed in the message {s!r}")
    return out + ([plain] if plain else []), i


def _placeholder(s: str, i: int, plural: bool) -> tuple[tuple, int]:
    # Anything unexpected stops: a mistyped modifier read as a plain value
    # would reach a client.
    m = _NAME.match(s, i)
    if not m:
        raise InternalError(f"a placeholder has no name in the message {s!r}")
    name, i = m.group(1), m.end()
    unreadable = InternalError(f"can't read the placeholder {name!r} in the message {s!r}")
    mods = []
    while i < len(s) and s[i] == ",":
        m = _NAME.match(s, i + 1)
        if not m:
            raise unreadable
        word, i = m.group(1), m.end()
        if word in ("plural", "select"):
            if s[i:i + 1] != ",":
                raise unreadable
            i += 1
            branches = {}
            while b := _BRANCH.match(s, i):
                nodes, i = _parse(s, b.end(), True, plural or word == "plural")
                branches[b.group(1)] = nodes
                i += 1                      # the branch's own "}"
            while s[i:i + 1].isspace():
                i += 1
            if s[i:i + 1] != "}" or "other" not in branches:
                raise unreadable
            return (word, name, branches), i + 1
        if word not in ("cap", "spell"):
            raise unreadable
        mods.append(word)
    if s[i:i + 1] != "}":
        raise unreadable
    return ("arg", name, tuple(mods)), i + 1


def plural_form(lang: str, n: float) -> str:
    n = abs(n)
    if lang == "fr":
        return "one" if n < 2 else "other"
    return "one" if n == 1 else "other"


def cap(s: str) -> str:
    return s[:1].upper() + s[1:]


def _write(nodes: list, params: dict, lang: str, n=None) -> str:
    out = []
    for node in nodes:
        if isinstance(node, str):
            out.append(node)
            continue
        if node[0] == "#":
            out.append(str(n))
            continue
        kind, name, rest = node
        if name not in params:
            raise InternalError(f"the message has no value for {name!r}")
        value = params[name]
        if kind == "plural":
            # By name, not by truth: "=1 {}" is a branch that writes nothing.
            form = next(b for b in (f"={value}", plural_form(lang, value), "other") if b in rest)
            out.append(_write(rest[form], params, lang, value))
        elif kind == "select":
            chosen = str(value).lower() if isinstance(value, bool) else str(value)
            out.append(_write(rest.get(chosen, rest["other"]), params, lang, n))
        else:
            words = formats(lang)["count_words"]
            s = words[value] if "spell" in rest and 0 <= value < len(words) else str(value)
            out.append(cap(s) if "cap" in rest else s)
    return "".join(out)


@lru_cache(maxsize=None)
def _nodes(lang: str, key: str) -> list:
    entry = catalogue(lang)["messages"].get(key)
    if entry is None:
        raise InternalError(f"the {lang} catalogue has no text {key!r}")
    return parse(entry["text"])


def t(key: str, /, **params) -> Text:
    """The catalogue's sentence ``key`` in the active language. The words
    for the run's currency (``MONEY``: ``{one}`` for "$1") are filled in
    when a message asks for them."""
    lang = active()
    nodes = _nodes(lang, key)
    if (texts := _said.get()) is not None:
        texts.add(key)
    asked = catalogue(lang)["messages"][key]["text"]
    for name, words in MONEY.items():
        if name not in params and re.search(rf"\{{{name}\b", asked):
            params[name] = words()
    s = _write(nodes, params, lang)
    if lang == PSEUDO and s:
        s = f"⟦{s}{'~' * round(len(s) * 0.3)}⟧"
    return Text(s, key, params)


def has(key: str) -> bool:
    return key in catalogue(DEFAULT)["messages"]


def join(items, kind: str = "and") -> Text:
    """a; a and b; a, b and c, the language's way. ``kind``: "and", "or", or
    "clauses" for whole clauses (English: "x, and y")."""
    items = [str(i) if type(i) is not Text else i for i in items]
    f = formats()["list"]
    if not items:
        s = ""
    elif len(items) == 1:
        s = str(items[0])
    else:
        s = f["comma"].join(items[:-1]) + f[kind] + items[-1]
    return Text(s, f"@join_{kind}", {"items": items})


def seq(*parts, sep: str = " ") -> Text:
    """Whole texts one after the other, empty ones left out: sentences with
    a space between them, or a list with its own ``sep``."""
    items = [p for p in parts if p]
    if sep == " ":
        sep = formats()["between_sentences"]
    return Text(sep.join(items), "@seq", {"items": items, "sep": sep})


def sentence(*clauses) -> Text:
    """One sentence from whole clauses: "A; b; c.", the language's marks."""
    f = formats()
    items = [c for c in clauses if c]
    return Text(capped(f["clause_break"].join(items)) + f["stop"], "@sentence", {"items": items})


def capped(text: str) -> Text:
    """The text with its first letter in capitals, for the start of a sentence."""
    if text.startswith("⟦"):        # the made-up language's mark comes first
        return Text("⟦" + capped(text[1:]), "@cap", {"text": text})
    return Text(cap(text), "@cap", {"text": text})


def emphasis(text: Text) -> list[list]:
    """A message's ``*emphasised*`` words apart from the rest: "Find out
    *which* media." -> [["Find out ", False], ["which", True], [" media.", False]]."""
    marked = text.startswith("⟦")
    parts = [[p, i % 2 == 1] for i, p in enumerate(text.strip("⟦⟧").split("*")) if p]
    return [[f"⟦{p}⟧" if marked else p, on] for p, on in parts]


def plain(text: Text) -> Text:
    """The same message without its emphasis marks."""
    return Text(text.replace("*", ""), text.key, text.params)


# Currencies written with a symbol; any other shows its code. A run that
# names none has neither: a guess would call a business's euros dollars
# (issue 144).
SYMBOLS = {"USD": "$", "CAD": "$", "AUD": "$", "NZD": "$", "MXN": "$", "EUR": "€", "GBP": "£", "JPY": "¥",
           "CNY": "¥", "KRW": "₩", "INR": "₹", "BRL": "R$"}
# Those whose hundredth part English calls a cent; an amount under one unit
# of any other is written with its symbol (£0.43, not "43 cents").
DOLLARS = ("USD", "CAD", "AUD", "NZD")
IN_CENTS = (*DOLLARS, "EUR")


def in_cents() -> bool:
    return currency() in IN_CENTS


def amount(number: str) -> Text:
    """A figure with the run's currency symbol: $2.40 or €2.40, "2,40 $" in
    French. Without a currency, the figure alone."""
    code = currency()
    if not code:
        return Text(number, "@amount", {"n": number, "c": None})
    sign = SYMBOLS.get(code, code)
    pattern = formats()["amount" if len(sign) < 3 else "amount_code"]
    return Text(pattern.replace("{c}", sign).replace("{n}", number), "@amount", {"n": number, "c": code})


def spent_in() -> str:
    """What a message chooses its words for money by: "dollars", "none"
    (the run names no currency) or "other"."""
    return "none" if not currency() else "dollars" if currency() in DOLLARS else "other"


def _money_words(key: str) -> Text:
    """``fmt.one`` or ``fmt.one_more``. It goes inside a sentence, and the
    made-up language marks the sentence, so it has no marks of its own."""
    if (texts := _said.get()) is not None:
        texts.add(key)
    words = _write(_nodes(active(), key), {"spent_in": spent_in(), "one_back": amount("1")}, active())
    return Text(words, key, {"c": currency()})


def one() -> Text:
    """What a return is measured on: "2.40 per $1", "per €1" or "per unit spent"."""
    return _money_words("fmt.one")


# The words for money that a message can ask for by name:
#   {one}        "$1", "€1" or "unit spent": 2.40 per $1
#   {one_more}   "dollar", "€1" or "unit spent": the next dollar
#   {one_back}   "$1", "€1" or "1": it returns less than $1 per $1
#   {spent_in, select, dollars {...} none {...} other {...}}   any other wording
MONEY = {"one": one, "one_more": lambda: _money_words("fmt.one_more"),
         "one_back": lambda: amount("1"), "spent_in": spent_in}


# The dashboard's money keeps its own short form (C$54k, 1.20M): two decimals
# in the millions, one under ten thousand. ``page_units`` holds, per unit,
# its size, its pattern, and the decimals under ten and from ten up.
PAGE_SYMBOLS = {"USD": "$", "CAD": "C$", "AUD": "A$", "EUR": "€", "GBP": "£"}


def marks(digits: str) -> str:
    """Digits with a point, with the language's decimal mark."""
    return digits.replace(".", formats()["decimal"])


def percent(digits: str) -> str:
    return formats()["percent"].replace("{n}", digits)


def page_units(a: float) -> str:
    """A positive amount in the page's short form, with no currency."""
    for size, pattern, low, high in formats()["page_units"]:
        if a >= size:
            x = a / size
            return pattern.replace("{n}", marks(f"{x:.{low if x < 10 else high}f}"))
    return f"{a:.0f}"


def page_amount(body: str, symbol: str) -> str:
    """``body`` with its currency's symbol, as the language places and
    writes it ("C$" is "$CA" in French)."""
    f = formats()
    return f["amount"].replace("{c}", f.get("page_symbols", {}).get(symbol, symbol)).replace("{n}", body)


def written(text: str, translations: dict | None = None) -> str:
    """Text someone wrote (a run file's names and notes) for the reader: the
    run file's own translation, else the built-in one for a common channel's
    name (and the samples' footer), else as written."""
    if active() == DEFAULT:
        return text
    given = ((translations or {}).get(active()) or {}).get(text)
    if given:
        return given
    key = _WRITTEN_KEYS().get(text.lower())
    return t(key) if key else text


def in_english(text: str) -> str:
    """A catalogue text (a channel's name, say) as English has it; anything
    else as it is."""
    if getattr(text, "key", None) not in catalogue(DEFAULT)["messages"]:
        return text
    with use(DEFAULT, currency()):
        return t(text.key, **text.params)


def has_words(text: str, translations: dict | None = None) -> bool:
    """Whether ``written`` has the text in the active language."""
    lang = active()
    return (lang == DEFAULT or text in ((translations or {}).get(lang) or {})
            or text.lower() in _WRITTEN_KEYS())


@lru_cache(maxsize=None)
def _WRITTEN_KEYS() -> dict[str, str]:
    return {v["text"].lower(): k for k, v in catalogue(DEFAULT)["messages"].items()
            if k.startswith(("channel.", "written."))}


def lower_name(label: str) -> str:
    """A channel's label mid-sentence: "Streaming video" -> "streaming
    video". Names with capitals after the first word (Performance Max) and
    acronyms (TV, CRM) are kept, and so is every name in a language that
    writes nouns with capitals."""
    words = label.split()
    if not formats()["lower_names"] or not words or words[0].isupper() \
            or any(w[:1].isupper() for w in words[1:]):
        return label
    return label[:1].lower() + label[1:]
