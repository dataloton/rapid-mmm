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

from . import fmt

# v0.12: a channel with no grade (the run has no grades, or they don't cover
# it) carries NOT_GRADED, never a letter: its chip shows a dash, explained
# on the slide, and its sentences say "not graded".
NOT_GRADED = "–"
GRADE_COLOUR = {"A": "#15803D", "B": "#0E7490", "C": "#B45309", "D": "#B91C1C", None: "#0B1F33",
                NOT_GRADED: "#64748B"}
# 0.12.1: the four answers' words (grades.GRADE_WORDS), on every slide.
GRADE_NAME = {"A": "Confident", "B": "Likely", "C": "Unclear", "D": "Unreliable", NOT_GRADED: "Not graded"}
NOT_GRADED_NOTE = "–: not graded. This report has no evidence grades for these channels yet."
# v0.12: the top 10 also lists findings that aren't one channel's claim
# (media as a whole, the regions, the tests). They carry no grade, drawn as
# NOT_GRADED ("•" before); in a graded run this note explains it (draft).
NOT_GRADED_FINDING_NOTE = ("–: not graded. These findings are about media as a whole, the regions or "
                           "the tests, not one channel, so they carry no evidence grade.")
# Never within a sentence that names a D channel (tests/test_report_rules.py).
ABSOLUTES = ("clearly", "proved", "proves", "definitely", "certainly", "without doubt", "guaranteed")
# Only in the appendix (stage 1b): the business section must read without them.
JARGON = ("r-hat", "rhat", "posterior", "adstock", "divergence", "divergent", "effective sample size",
          "credible interval", "mcmc")

PLAIN, LIKELY, WEAK = "AB", "C", "D"


def join(names: list[str]) -> str:
    """a; a and b; a, b and c."""
    names = list(names)
    if not names:
        return ""
    if len(names) == 1:
        return names[0]
    return ", ".join(names[:-1]) + " and " + names[-1]


def a_or_an(phrase: str) -> str:
    """"a" or "an" for the sound the phrase starts with: by its first
    letter, and for a word in capitals (an initialism, "an SMS test") by
    how that letter is said."""
    word = phrase.split()[0] if phrase.split() else ""
    if word[:2].isupper() and word.isalpha():
        return "an" if word[0] in "AEFHILMNORSX" else "a"
    return "an" if word[:1].lower() in "aeiou" else "a"


def graded(grade: str | None) -> str:
    """A channel's grade mid-sentence: "graded Unclear (C)", or "not graded"."""
    if grade in ("A", "B", "C", "D"):
        return f"graded {GRADE_NAME[grade]} ({grade})"
    return "not graded"


def grade_tag(grade: str | None) -> str:
    """The same in brackets after a name: "(graded Unclear, C)"."""
    if grade in ("A", "B", "C", "D"):
        return f"(graded {GRADE_NAME[grade]}, {grade})"
    return "(not graded)"


def margin_label(margin: float) -> str:
    return f"at a {fmt.pct(margin)} margin"


def breakeven(margin: float) -> float:
    """Revenue per $1 needed to cover the media cost at this margin."""
    return 1.0 / margin


def grade_clause(items: list[tuple[str, str | None]], verb: tuple[str, str], rest: str) -> str:
    """One clause per grade group, strength following the grade.

    ``items``: (label, grade); ``verb``: (singular, plural), e.g. ("clears",
    "clear"); ``rest``: what follows the verb. Returns e.g. "Radio & print
    probably clears profit breakeven in every model, and TV does too but is
    graded Unreliable (D)"."""
    plain = [n for n, g in items if g and g in PLAIN]
    likely = [n for n, g in items if g == LIKELY]
    weak = [n for n, g in items if g == WEAK]
    ungraded = [n for n, g in items if g not in ("A", "B", "C", "D")]   # never worded as a C (v0.12)
    parts = []

    def v(names):
        return verb[0] if len(names) == 1 else verb[1]

    if plain:
        parts.append(f"{join(plain)} {v(plain)} {rest}")
    if likely:
        parts.append(f"{join(likely)} probably {v(likely)} {rest}")
    if ungraded:
        parts.append(f"{join(ungraded)} {v(ungraded)} {rest} (not graded)")
    if weak:
        if parts:
            do = "does" if len(weak) == 1 else "do"
            be = "is" if len(weak) == 1 else "are"
            parts.append(f"{join(weak)} {do} too but {be} {graded('D')}")
        else:
            be = "is" if len(weak) == 1 else "are"
            parts.append(f"{join(weak)} {v(weak)} {rest}, but {be} {graded('D')}")
    if len(parts) <= 2:
        return ", and ".join(parts)
    return ", ".join(parts[:-1]) + ", and " + parts[-1]


def say(grade: str | None, plain: str, hedged: str | None = None) -> str:
    """A claim at the strength its grade allows: A/B as written, C with
    "probably" (``hedged`` if given), D marked with its grade, and no
    grade marked not graded (v0.12: it was worded as a C)."""
    if grade in ("A", "B"):
        return plain
    if grade == "D":
        return f"{plain.rstrip('.')} {grade_tag('D')}" + ("." if plain.endswith(".") else "")
    if grade != "C":
        return f"{plain.rstrip('.')} (not graded)" + ("." if plain.endswith(".") else "")
    return hedged or plain
