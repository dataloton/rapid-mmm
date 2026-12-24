"""Wording rules shared by every slide.

- Sentence strength follows the evidence grade: A/B plain, C "probably", D
  named with its grade, "graded Unreliable (D)" (``say``, ``grade_clause``).
  A sentence names a channel's grade only by its own word and letter
  (``graded``, ``grade_tag``; 0.12.1: "not decision-grade" was said of
  grades below A, not only D).
- Words too strong for a graded claim (``ABSOLUTES``) and jargon kept out of
  the business section (``JARGON``) are listed here so the tests can scan for
  them.
- Return per $1 is revenue; a profit figure always names its margin
  (``margin_label``).
"""

from __future__ import annotations

import re

from ..i18n import formats, has, join, t  # noqa: F401  (join: the slides' "a, b and c")
from . import fmt

# v0.12: a channel with no grade (the run has no grades, or they don't cover
# it) carries NOT_GRADED, never a letter: its chip shows a dash, explained
# on the slide, and its sentences say "not graded".
NOT_GRADED = "–"
GRADE_COLOUR = {"A": "#15803D", "B": "#0E7490", "C": "#B45309", "D": "#B91C1C", None: "#0B1F33",
                NOT_GRADED: "#64748B"}


def __getattr__(name: str):
    """Words that follow the active language, read like the constants they
    were: ``GRADE_NAME`` (0.12.1: the four answers' words, on every slide),
    ``NOT_GRADED_NOTE``, and ``NOT_GRADED_FINDING_NOTE`` (v0.12: the top 10
    also lists findings that aren't one channel's claim, drawn as
    NOT_GRADED; in a graded run this note explains it)."""
    if name == "GRADE_NAME":
        return {**{g: t(f"grade.{g}") for g in "ABCD"}, NOT_GRADED: t("grade.none")}
    if name == "NOT_GRADED_NOTE":
        return t("grade.not_graded_note")
    if name == "NOT_GRADED_FINDING_NOTE":
        return t("grade.not_graded_finding_note")
    raise AttributeError(name)  # internal: Python's own "no such name"


# Never within a sentence that names a D channel (tests/test_report_rules.py).
ABSOLUTES = ("clearly", "proved", "proves", "definitely", "certainly", "without doubt", "guaranteed")
# Only in the appendix (stage 1b): the business section must read without them.
JARGON = ("r-hat", "rhat", "posterior", "adstock", "divergence", "divergent", "effective sample size",
          "credible interval", "mcmc")

PLAIN, LIKELY, WEAK = "AB", "C", "D"


def a_or_an(phrase: str) -> str:
    """English only (a message's optional ``article``): "a" or "an" for the sound the phrase starts with: by its first
    letter, and for a word in capitals (an initialism, "an SMS test") by
    how that letter is said."""
    word = phrase.split()[0] if phrase.split() else ""
    if word[:2].isupper() and word.isalpha():
        return "an" if word[0] in "AEFHILMNORSX" else "a"
    return "an" if word[:1].lower() in "aeiou" else "a"


def graded(grade: str | None) -> str:
    """A channel's grade mid-sentence: "graded Unclear (C)", or "not graded"."""
    if grade in ("A", "B", "C", "D"):
        return t("grade.graded", word=t(f"grade.{grade}"), grade=grade)
    return t("grade.not_graded")


def grade_tag(grade: str | None) -> str:
    """The same in brackets after a name: "(graded Unclear, C)"."""
    if grade in ("A", "B", "C", "D"):
        return t("grade.tag", word=t(f"grade.{grade}"), grade=grade)
    return t("grade.tag_none")


def check_name(name: str) -> str:
    """A health check's name in the reader's language: the exports record
    it in English, and one the catalogue doesn't have stays as recorded."""
    key = "check." + re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")
    return t(key) if has(key) else name


def low_check(name: str) -> str:
    """The same mid-sentence."""
    return check_name(name).lower() if formats()["lower_names"] else check_name(name)


def health_status(status: str) -> str:
    key = f"health.status.{status}"
    return t(key) if has(key) else status


def health_verdict(status: str) -> str:
    key = f"health.verdict.{status}"
    return t(key) if has(key) else status.title()


def margin_label(margin: float) -> str:
    return t("rules.at_margin", margin=fmt.pct(margin))


def breakeven(margin: float) -> float:
    """Revenue per $1 needed to cover the media cost at this margin."""
    return 1.0 / margin


def grade_clause(items: list[tuple[str, str | None]], claim: str, **params) -> str:
    """One clause per grade group, strength following the grade.

    ``items``: (label, grade); ``claim``: the catalogue's ``claim.<claim>``,
    a whole clause that says "probably" only for its "likely" strength.
    Returns e.g. "Radio & print probably clears profit breakeven in every
    model, and TV does too but is graded Unreliable (D)"."""
    groups = [("plain", [n for n, g in items if g and g in PLAIN]),
              ("likely", [n for n, g in items if g == LIKELY]),
              # never worded as a C (v0.12)
              ("ungraded", [n for n, g in items if g not in ("A", "B", "C", "D")]),
              ("weak", [n for n, g in items if g == WEAK])]
    parts = []
    for strength, names in groups:
        if not names:
            continue
        said = {"names": join(names), "n": len(names), "graded": graded("D")}
        parts.append(t("claim.weak_too", **said) if strength == "weak" and parts else
                     t(f"claim.{claim}", strength=strength, **said, **params))
    return join(parts, "clauses")


def say(grade: str | None, plain: str, hedged: str | None = None) -> str:
    """A claim at the strength its grade allows: A/B as written, C with
    "probably" (``hedged`` if given), D marked with its grade, and no
    grade marked not graded (v0.12: it was worded as a C)."""
    if grade in ("A", "B"):
        return plain
    if grade == "C":
        return hedged or plain
    return t("grade.tagged_claim", claim=plain.rstrip("."), tag=grade_tag(grade),
             stop="." if plain.endswith(".") else "")
