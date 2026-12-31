"""Keep the state of each translation, and write its review checklist.

    python scripts/translations.py stamp fr
    python scripts/translations.py stamp fr --accept a16.headline page.title
    python scripts/translations.py review fr --by AB --keys cover. exec.
    python scripts/translations.py review fr --by AB --all

Every text of ``src/rapid_mmm/locales/<code>.json`` carries:
- ``status``: "machine draft, needs native review", or "reviewed";
- ``source``: a short hash of the English text it translates;
- once reviewed, ``by`` (the reviewer's initials) and ``of`` (a short hash of
  the text they read).

``stamp`` marks new texts as drafts, and puts a reviewed text back to a
draft when it was edited after the review. When the English changed, it
lists the texts to look at again and stops, until each is named with
``--accept`` (its translation was updated, or is still right); an accepted
text is a draft again.

``review`` records a native speaker's review of the texts whose key starts
with one of ``--keys`` (or ``--all``).

Both then write ``docs/translations/<code>.md``, the checklist a reviewer
reads; a test holds it to the catalogue. Standard library only, and the
catalogue keeps its order, its blank lines and one text per line.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from rapid_mmm import i18n  # noqa: E402
from rapid_mmm.textfiles import write_text  # noqa: E402

DRAFT = "machine draft, needs native review"
CHECKLISTS = ROOT / "docs" / "translations"
_LINE = re.compile(r'^  ("[\w.]+"): (\{.*\})(,?)$')

# The parts of the catalogue by key prefix, in the order a reviewer reads them.
SECTIONS = [
    ("Numbers, dates and lists", ("fmt.", "lift.", "names.", "channel.", "written.", "review.", "label.")),
    ("Evidence grades and reasons", ("grade", "why.", "check.", "cause.", "limit.", "found.")),
    ("The appendix slides", ("a1.", "a2.", "a3.", "a4.", "a5.", "a6.", "a7.", "a7b.", "a8.", "a9.", "a10.", "a11.",
                             "a12.", "a13.", "a14.", "a15.", "a16.", "a17.", "a18.", "a19.", "region.", "rest.",
                             "scen.", "dive.", "appendix.")),
    ("The dashboard", ("page.", "dash.")),
    ("The setup wizard", ("wizard.",)),
    ("The tools' sentences, as the dashboard shows them", ("tool.",)),
    ("The report's main slides", ("",)),
]


def short(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:8]


def path(lang: str) -> Path:
    return i18n.LOCALES / f"{lang}.json"


def read(lang: str) -> dict:
    return json.loads(path(lang).read_text(encoding="utf-8"))


def stale(lang: str) -> list[str]:
    """Texts whose English changed since they were translated."""
    english = read(i18n.DEFAULT)["messages"]
    return [k for k, e in read(lang)["messages"].items()
            if "source" in e and k in english and e["source"] != short(english[k]["text"])]


def unstamped(lang: str) -> list[str]:
    """Texts without a state, or edited after their review."""
    return [k for k, e in read(lang)["messages"].items()
            if "source" not in e or e.get("status") not in (DRAFT, i18n.REVIEWED)
            or e["status"] == i18n.REVIEWED and e.get("of") != short(e["text"])]


def rewrite(lang: str, change) -> None:
    """Pass every text through ``change(key, entry)``, line by line."""
    seen, out = 0, []
    for line in path(lang).read_text(encoding="utf-8").split("\n"):
        if m := _LINE.match(line):
            key, entry = json.loads(m[1]), json.loads(m[2])
            if "text" in entry:
                seen += 1
                line = f"  {m[1]}: {json.dumps(change(key, entry), ensure_ascii=False)}{m[3]}"
        out.append(line)
    if seen != len(read(lang)["messages"]):
        sys.exit(f"{path(lang).name} must keep one text per line: read {seen} of {len(read(lang)['messages'])}.")
    write_text(path(lang), "\n".join(out))


def draft(entry: dict, source: str) -> dict:
    return {"text": entry["text"], "status": DRAFT, "source": source}


def stamp(lang: str, accept: list[str]) -> None:
    english = {k: short(e["text"]) for k, e in read(i18n.DEFAULT)["messages"].items()}
    changed = set(stale(lang))
    if unknown := [k for k in accept if k not in changed]:
        sys.exit(f"--accept takes texts whose English changed; not one of them: {', '.join(unknown)}.")
    if left := sorted(changed - set(accept)):
        sys.exit(f"The English of {len(left)} texts changed since they were translated: {', '.join(left)}. Update "
                 "each translation (or check it is still right), then name them with --accept.")
    new = set(unstamped(lang)) | set(accept)
    rewrite(lang, lambda k, e: draft(e, english[k]) if k in new else e)
    print(f"{lang}: {len(new)} texts marked as drafts")


def review(lang: str, by: str, keys: tuple[str, ...]) -> None:
    if changed := stale(lang) + unstamped(lang):
        sys.exit(f"Run stamp first: {len(changed)} texts are new or changed ({', '.join(changed[:5])}).")
    done = [k for k in read(lang)["messages"] if k.startswith(keys)]
    if not done:
        sys.exit("No text's key starts with that.")
    rewrite(lang, lambda k, e: {"text": e["text"], "status": i18n.REVIEWED, "source": e["source"], "by": by,
                                "of": short(e["text"])} if k in done else e)
    print(f"{lang}: {len(done)} texts marked as reviewed by {by}")


def cell(text: str) -> str:
    """A message in a table cell: Markdown and Mermaid-free, as written."""
    return "`` " + text.replace("|", "\\|") + " ``"


def checklist(lang: str) -> str:
    """The Markdown a native speaker reviews from."""
    english, cat = read(i18n.DEFAULT)["messages"], read(lang)
    messages = cat["messages"]
    name = i18n.LANGUAGES[lang][0]
    done = sum(e.get("status") == i18n.REVIEWED for e in messages.values())
    out = [f"# Review checklist: {name} (`{lang}`)", "",
           f"Written by `scripts/translations.py`; don't edit it here. {done} of {len(messages)} texts are reviewed. "
           "The rest are machine drafts that need a native speaker, and the report's and the dashboard's footers say "
           "so.", "",
           "## How to review", "",
           f"1. Build a report and a dashboard and read them: `rapid-mmm report --lang {lang}` and "
           f"`rapid-mmm dashboard --lang {lang}`.",
           "2. Read the tables below. In a message, `{name}` is filled in; `{n, plural, one {…} other {…}}` and "
           "`{x, select, …}` choose words; `*word*` is emphasis. Keep the names in braces as they are.",
           f"3. Correct a text in `src/rapid_mmm/locales/{lang}.json`, then run "
           f"`python scripts/translations.py stamp {lang}`.",
           f"4. Record what you reviewed: `python scripts/translations.py review {lang} --by <initials> --keys "
           "<start of key> …`.", "",
           "## What to check", "",
           "- [ ] Hedges are as strong as in the English: \"likely\", \"unclear\" and \"not yet\" must not become "
           "certain, and nothing says \"proves\" or \"guarantees\".",
           "- [ ] The terms are the ones a marketing team uses, and each is used the same way throughout.",
           "- [ ] Agreement (gender, number, case) is right for every channel name and count.",
           "- [ ] Numbers, percentages, currency, dates and lists look native.",
           "- [ ] Nothing is cut off or crowded on a slide.", ""]
    if cat.get("notes"):
        out += ["## Choices to confirm", ""] + [f"- [ ] {n}" for n in cat["notes"]] + [""]
    left = list(messages)
    groups = {}
    for title, starts in SECTIONS:
        groups[title] = [k for k in left if k.startswith(starts)]
        left = [k for k in left if k not in set(groups[title])]
    for title in sorted(groups, key=lambda s: s != SECTIONS[-1][0]):   # the main slides first
        keys = groups[title]
        out += [f"## {title}", "", f"| | Key | English | {name} |", "|---|---|---|---|"]
        for k in keys:
            e = messages[k]
            mark = f"reviewed ({e['by']})" if e.get("status") == i18n.REVIEWED else "draft"
            note = english[k].get("note")
            out.append(f"| {mark} | `{k}` | {cell(english[k]['text'])}{'<br>' + note.replace('|', chr(92) + '|') if note else ''} "
                       f"| {cell(e['text'])} |")
        out.append("")
    return "\n".join(out)


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description="Keep the state of each translation, and write its review checklist.")
    sub = p.add_subparsers(dest="what", required=True)
    s = sub.add_parser("stamp", help="mark new and edited texts as drafts")
    s.add_argument("lang")
    s.add_argument("--accept", nargs="+", default=[], metavar="KEY")
    r = sub.add_parser("review", help="record a native speaker's review")
    r.add_argument("lang")
    r.add_argument("--by", required=True, metavar="INITIALS")
    which = r.add_mutually_exclusive_group(required=True)
    which.add_argument("--keys", nargs="+", metavar="START")
    which.add_argument("--all", action="store_true")
    a = p.parse_args(argv)
    lang = i18n.resolve(a.lang)
    if lang == i18n.DEFAULT:
        sys.exit("English is the source: it has no review state.")
    if a.what == "stamp":
        stamp(lang, a.accept)
    else:
        review(lang, a.by, ("",) if a.all else tuple(a.keys))
    CHECKLISTS.mkdir(parents=True, exist_ok=True)
    write_text(CHECKLISTS / f"{lang}.md", checklist(lang))


if __name__ == "__main__":
    main()
