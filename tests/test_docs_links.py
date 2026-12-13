"""Every relative link and #anchor in README.md and docs/ resolves.

A link is checked against the repository as committed: a target that git
ignores (model binaries, results/) may be absent, as in CI and fresh
clones, but only inside a folder that is there. Links inside code (fenced
blocks and `inline code`) aren't links and are skipped. Anchors follow
GitHub's rule for headings (lowercase; punctuation other than - and _
dropped; spaces become -; a repeated heading gets -1, -2, ...) and also
accept explicit <a id="..."> or <a name="..."> targets.
"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent

LINK = re.compile(r"(?<!!)\[(?:[^\[\]]|\[[^\]]*\])*\]\(\s*<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\s*\)")
IMAGE = re.compile(r"!\[[^\]]*\]\(\s*<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\s*\)")
FENCE = re.compile(r"^\s*(```|~~~)")
INLINE_CODE = re.compile(r"(`+)(?:(?!\1).)+?\1")
HEADING = re.compile(r"^\s{0,3}(#{1,6})\s+(.*?)\s*#*\s*$")
HTML_ANCHOR = re.compile(r"<a\s[^>]*(?:id|name)\s*=\s*[\"']([^\"']+)[\"']", re.I)


def _prose_lines(text: str) -> list[str]:
    """The file's lines with fenced code blocks blanked and inline code removed."""
    out, fence = [], None
    for line in text.splitlines():
        m = FENCE.match(line)
        if fence:
            if m and m.group(1) == fence:
                fence = None
            out.append("")
            continue
        if m:
            fence = m.group(1)
            out.append("")
            continue
        out.append(INLINE_CODE.sub("", line))
    return out


def slug(heading: str) -> str:
    """GitHub's anchor for a heading's text."""
    text = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", heading)      # links keep their text
    text = re.sub(r"<[^>]+>", "", text)                              # inline HTML
    text = text.replace("`", "").lower()
    text = re.sub(r"[^\w\- ]", "", text)
    return text.replace(" ", "-")


def anchors(md: Path) -> set[str]:
    out: set[str] = set()
    seen: dict[str, int] = {}
    text = md.read_text(encoding="utf-8")
    fence = None
    for line in text.splitlines():
        m = FENCE.match(line)
        if fence:
            if m and m.group(1) == fence:
                fence = None
            continue
        if m:
            fence = m.group(1)
            continue
        h = HEADING.match(line)
        if h:
            s = slug(h.group(2))
            n = seen.get(s, 0)
            out.add(s if n == 0 else f"{s}-{n}")
            seen[s] = n + 1
        out.update(a for a in HTML_ANCHOR.findall(line))
    return out


def _ignored(path: Path) -> bool:
    r = subprocess.run(["git", "check-ignore", "-q", str(path)], cwd=ROOT,
                       capture_output=True)
    return r.returncode == 0


def broken_links(root: Path, files: list[Path]) -> list[str]:
    """'<file>:<line>: <href>: <why>' for every link that doesn't resolve."""
    bad = []
    cache: dict[Path, set[str]] = {}
    for md in files:
        for i, line in enumerate(_prose_lines(md.read_text(encoding="utf-8")), 1):
            for href in LINK.findall(line) + IMAGE.findall(line):
                if re.match(r"^[a-z][a-z0-9+.-]*:", href, re.I):    # http(s), mailto, ...
                    continue
                path, _, frag = href.partition("#")
                target = (md.parent / path).resolve() if path else md
                where = f"{md.relative_to(root).as_posix()}:{i}: {href}"
                if not target.exists():
                    if not (target.parent.is_dir() and _ignored(target)):
                        bad.append(f"{where}: no such file")
                    continue
                if frag and target.suffix == ".md":
                    if target not in cache:
                        cache[target] = anchors(target)
                    if frag not in cache[target]:
                        bad.append(f"{where}: no heading or anchor #{frag}")
    return bad


def _docs() -> list[Path]:
    out = subprocess.run(["git", "ls-files", "README.md", "docs/*.md", "docs/**/*.md"],
                         cwd=ROOT, capture_output=True, text=True, check=True).stdout.split()
    return [ROOT / p for p in out]


def test_every_relative_link_in_the_docs_resolves():
    files = _docs()
    assert any(f.name == "README.md" for f in files) and len(files) > 20
    assert broken_links(ROOT, files) == []


def test_the_checker_catches_what_it_should(tmp_path):
    """A missing file, a missing anchor and a missing repeated heading are
    caught; code, external links, explicit anchors and a heading's second
    occurrence are not flagged."""
    (tmp_path / "a.md").write_text(
        "# Title: one & two\n\n## Same\n\n## Same\n\n<a id=\"here\"></a>\n", encoding="utf-8")
    (tmp_path / "b.md").write_text(
        "[ok](a.md) [ok](a.md#title-one--two) [ok](a.md#same-1) [ok](a.md#here)\n"
        "[ok](https://example.com/x.md) [ok](#local)\n\n## Local\n\n"
        "[bad](missing.md) [bad](a.md#nope) [bad](a.md#same-2)\n"
        "`[skipped](nowhere.md)`\n\n```\n[skipped](nowhere.md)\n```\n",
        encoding="utf-8")
    got = broken_links(tmp_path, [tmp_path / "b.md"])
    assert got == ["b.md:6: missing.md: no such file",
                   "b.md:6: a.md#nope: no heading or anchor #nope",
                   "b.md:6: a.md#same-2: no heading or anchor #same-2"]


@pytest.mark.parametrize("heading, want", [
    ("Business E's TV", "business-es-tv"),
    ("Robyn quirks (3.12.1)", "robyn-quirks-3121"),
    ("`calibrate.pull`: the registry", "calibratepull-the-registry"),
    ("A · B", "a--b"),
])
def test_slug_follows_githubs_rule(heading, want):
    assert slug(heading) == want
