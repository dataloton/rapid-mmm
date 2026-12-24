"""Sentences the tools and the exports wrote in English, in the page's language.

The dashboard shows sentences that ``compare.py``, ``results.py``, the
exporters and grades.json write for everyone, some of them saved in an
export at fit time. Those stay in English at the source: the MCP tools
answer in English, and an old export can't be written again. Here each is
matched against the catalogue's ``tool.*`` messages, whose English text is
the pattern, and written in the active language with the same values. A
sentence with no pattern (an engine's own prose) returns None, and the page
shows it as it is, labelled.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from functools import lru_cache

from . import i18n
from .i18n import Text, formats, join, t

# A value inside a sentence never runs past that sentence's end.
_VALUE = r"(?:(?!\. [A-Z]).)+?"
# Any stop, since a model's own name can start a sentence in lower case.
_SENTENCE_END = re.compile(r"(?<=[.!?]) ")
_LIST = re.compile(r"(?:, | and )(?![^(]*\))")      # not the commas inside brackets
# A figure as the tools print it: −1,234.5, C$12k, 45%, 1.5x. Not part of a
# date, a version or a name.
_FIGURE = re.compile(r"(?<![\w.\-/])([+−-]?)(C\$|A\$|\$|€|£)?(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)"
                     r"([Mk])?(%)?(?![\w/]|\.\d|-\d)")
_SCALE = {"M": 1e6, "k": 1e3}
# Report messages the tools say word for word too: those without a value.
_ALSO = ("check.", "health.verdict.", "ans.question.", "ans.word.", "ans.short.", "ans.found.", "ans.act.",
         "grade.", "design.", "channel.")


def figures(text: str) -> str:
    """The text's figures with the language's marks: "C$1.2k" -> "1,2 k $CA"."""
    def one(m: re.Match) -> str:
        sign, symbol, digits, unit, percent = m.groups()
        sign = "−" if sign == "-" else sign
        plain = digits.replace(",", "")
        if unit:
            body = i18n.page_units(float(plain) * _SCALE[unit])
        else:
            whole, dot, rest = plain.partition(".")
            if "," in digits:
                whole = f"{int(whole):,}".replace(",", formats()["group"])
            body = whole + (formats()["decimal"] + rest if dot else "")
        if symbol:
            body = i18n.page_amount(body, symbol)
        return i18n.percent(sign + body) if percent else sign + body
    return _FIGURE.sub(one, text)


# ----------------------------------------------------------------- patterns

@lru_cache(maxsize=None)
def _patterns() -> tuple:
    """(key, regex, the longest fixed words, how much is fixed), the most
    specific first."""
    out = []
    for key, entry in i18n.catalogue(i18n.DEFAULT)["messages"].items():
        if not key.startswith(("tool.", *_ALSO)):
            continue
        count = [0]
        nodes = i18n.parse(entry["text"])
        if not key.startswith("tool.") and not all(isinstance(n, str) for n in nodes):
            continue
        fixed = [n for n in nodes if isinstance(n, str)]
        out.append((key, re.compile(_regex(nodes, count, None), re.S), max(fixed, key=len, default=""),
                    sum(map(len, fixed))))
    return tuple(sorted(out, key=lambda p: -p[3]))


# What a value may be, by its name in the message (a digit at the end, as in
# models2, doesn't count). A value that isn't what its name says means the
# pattern isn't the sentence's: half-translated text never comes out.
_NAMES = {"name", "names", "model", "models"}                       # models and channels
_SAID = {"why", "items", "first", "then", "check"}                  # text with a pattern of its own
_WORD = {"value", "roi", "lo", "hi", "median", "se", "n", "of", "share", "pct", "ok", "review", "limit",
         "need", "r2", "mape", "nrmse", "ess", "low", "id", "start", "end", "level", "hash", "grade"}


def _kind(name: str) -> str:
    base = name.rstrip("0123456789") if name != "r2" else name
    return "names" if base in _NAMES else "said" if base in _SAID else "word" if base in _WORD else "text"


def _regex(nodes: list, count: list[int], plural: str | None) -> str:
    out = []
    for node in nodes:
        if isinstance(node, str):
            out.append(re.escape(node))
            continue
        count[0] += 1
        if node[0] == "#":
            out.append(rf"(?P<v{count[0]}__{plural}>\d+)")
        elif node[0] == "arg":
            value = r"[^\s;()]+?" if _kind(node[1]) == "word" else _VALUE
            out.append(rf"(?P<v{count[0]}__{node[1]}>{value})")
        else:
            kind, name, branches = node
            alts = []
            for branch, inner in branches.items():
                count[0] += 1
                tag = f"(?P<s{count[0]}__{name}__{branch}>" if kind == "select" else "(?:"
                alts.append(tag + _regex(inner, count, name if kind == "plural" else plural) + ")")
            out.append("(?:" + "|".join(alts) + ")")
    return "".join(out)


@lru_cache(maxsize=None)
def _counted(lang: str, key: str) -> frozenset:
    """The names the message counts by (its plurals)."""
    found = set()

    def walk(nodes):
        for n in nodes:
            if isinstance(n, tuple) and n[0] in ("plural", "select"):
                if n[0] == "plural":
                    found.add(n[1])
                for inner in n[2].values():
                    walk(inner)
    walk(i18n._nodes(lang, key))
    return frozenset(found)


def _match(text: str, names: Mapping[str, str]) -> Text | None:
    for key, regex, words, _fixed in _patterns():
        if words not in text:
            continue
        m = regex.fullmatch(text)
        if not m:
            continue
        raw, params = {}, {}
        for group, value in m.groupdict().items():
            if value is None:
                continue
            kind, name, *branch = group.split("__")
            if kind[0] == "s":
                params[name] = branch[0]
            else:
                raw[name] = value
        for name, value in raw.items():
            params[name] = value_of(value, names, _kind(name))
        if None in params.values():
            continue
        for name in _counted(i18n.active(), key):
            if name in raw:
                params[name] = int(raw[name])
            elif name.endswith("_n") and name[:-2] in raw:      # how many the list names
                params[name] = len(_LIST.split(raw[name[:-2]]))
        return t(key, **params)
    return None


def _named(text: str, names: Mapping[str, str]) -> str | None:
    """A model's or channel's name as the page shows it, also when it starts
    a sentence with a capital the data doesn't have."""
    return names.get(text) or names.get(text[:1].lower() + text[1:])


def _listed(value: str, say) -> str | None:
    """A list ("a, b and c") with each item as ``say`` gives it, or None."""
    items = _LIST.split(value)
    said = [say(i) for i in items] if len(items) > 1 else [None]
    if None in said:
        return None
    return join(said) if " and " in value else formats()["list"]["comma"].join(said)


def value_of(value: str, names: Mapping[str, str], kind: str = "text") -> str | None:
    """One value: a name, a list of names, a sentence of its own, or text
    with figures in it. None when it isn't what ``kind`` says it is."""
    if kind == "word":
        return figures(value)
    said = _named(value, names) or _listed(value, lambda i: _named(i, names))
    if said is None and kind != "names":
        said = known(value, names) or _listed(value, lambda i: known(i, names))
    return figures(value) if said is None and kind == "text" else said


# ---------------------------------------------------------------- sentences

def known(text: str, names: Mapping[str, str] | None = None) -> str | None:
    """``text`` in the active language, or None when any part of it has no
    pattern. ``names``: model and channel names as the text spells them, and
    how the page shows them."""
    if i18n.active() == i18n.DEFAULT or not text:
        return text
    return _known(text, tuple(sorted((names or {}).items())), i18n.active())


@lru_cache(maxsize=50_000)
def _known(text: str, named: tuple, _lang: str) -> str | None:
    names = dict(named)
    hit = _match(text, names)
    if hit is None and text[:1].isupper():
        hit = _match(text[0].lower() + text[1:], names)      # a clause that starts a sentence
        hit = i18n.capped(hit) if hit else None
    if hit is not None:
        return hit
    # Several sentences: the longest run from the start that has a pattern.
    parts = _SENTENCE_END.split(text)
    for i in range(len(parts) - 1, 0, -1):
        head = known(" ".join(parts[:i]), names)
        rest = known(" ".join(parts[i:]), names) if head is not None else None
        if rest is not None:
            return i18n.seq(head, rest)
    # Channels in order: "TV > Search".
    ranked = [_named(i, names) for i in text.split(" > ")]
    if len(ranked) > 1 and None not in ranked:
        return " > ".join(ranked)
    # "Model: what it says", "Convergence: what the check found".
    for colon in reversed([m.start() for m in re.finditer(": ", text)]):
        rest = known(text[colon + 2:], names)
        who = (names.get(text[:colon]) or known(text[:colon], names)) if rest is not None else None
        if who is not None:
            return t("dash.labelled", name=who, text=rest)
    # Clauses, then a closing full stop that belongs to no pattern.
    clauses = text.split("; ")
    for i in range(len(clauses) - 1, 0, -1):
        head = known("; ".join(clauses[:i]), names)
        rest = known("; ".join(clauses[i:]), names) if head is not None else None
        if rest is not None:
            return i18n.seq(head, rest, sep=formats()["clause_break"])
    if text.endswith(".") and len(text) > 1:
        said = known(text[:-1], names)
        if said is not None:
            return i18n.seq(said, formats()["stop"], sep="") if not said.endswith(formats()["stop"]) else said
    return None
