"""The setup wizard's screens as somebody goes through them
(docs/design/setup_wizard.md, sections 3 and 4): the real page from the real
server, in a stand-in browser (tests/js/wizard_page.js). What the server does
behind them is in test_wizard_steps.py, the data check's sentences are in
test_wizard_findings.py.

``Reader`` reads each page as a whole after every step: its words are texts
of the catalogue, its fields have labels, and it asks nobody but the wizard.
"""
from __future__ import annotations

import functools
import json
import re
import socket
from collections.abc import Callable, Iterable
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
from dashboard_helpers import node  # noqa: F401
from wizard_helpers import (
    CSV, PATIENCE, SETUP, Slow, Wizard, build_at_once, computer, healthy, refuse, say, wait_longer, write_csv)

from rapid_mmm import __version__, column_hints, data_file, i18n
from rapid_mmm.cli import init, wizard
from rapid_mmm.errors import ISSUES, UserValueError, system_name
from rapid_mmm.wizard import door, profile, uploads

LANGUAGES = list(i18n.LANGUAGES)
STEPS = ("about", "system", "data", "check", "dashboard")
NAME, EMAIL = "Zoé Quintal", "zoe.quintal@example.com"
# What reads the same in every language: names, figures, dates and commands.
SAME = ("Rapid MMM", "Claude", "ChatGPT", "Gemini / Antigravity", "Microsoft Copilot", "Cursor", "PyMC-Marketing",
        "Google Meridian",
        "Robyn", "English", "Français")
ALIKE = (r"[\d.,\u00a0\u202f]+", r"\d{4}-\d\d-\d\d", r"Python \d[\w.+]*", r"rapid-mmm\b.*")


# ---------------------------------------------------------------- reading a page

@functools.cache
def texts(lang: str) -> str:
    """The page's texts in this language, as one pattern: a count is a number
    and any other value can be anything. A text that is hardly more than its
    values only stands inside another one, so it's left out."""
    steps = "|".join(re.escape(say(lang, f"step.{step}")) for step in STEPS)

    def pattern(nodes: list) -> tuple[str, int]:
        """And how many letters it has at least, its values aside."""
        parts, letters = [], 0
        for one in nodes:
            if isinstance(one, str):
                parts.append(re.escape(one))
                letters += sum(map(str.isalpha, one))
            elif one[0] in ("plural", "select"):
                inside = [pattern(branch) for branch in one[2].values()]
                parts.append(f"(?:{'|'.join(branch for branch, _ in inside)})")
                letters += min(n for _, n in inside)
            elif one[0] == "#" or one[1] in ("n", "of"):
                parts.append(ALIKE[0])
            else:
                parts.append(f"(?:{steps})" if one[1] == "step" else ".+?")
        return "".join(parts), letters
    every = [pattern(i18n.parse(text["text"])) for key, text in i18n.catalogue(lang)["messages"].items()
             if key.startswith("wizard.")]
    return "|".join(one for one, letters in every if letters >= 7 or ".+?" not in one)


@functools.cache
def known(lang: str, own: frozenset[str]) -> re.Pattern:
    return re.compile("|".join([texts(lang), *ALIKE, *map(re.escape, {*SAME, *own})]), re.S)


@functools.cache
def made_of(lang: str, line: str, own: frozenset[str]) -> bool:
    """Whether a line is put together from this language's texts, from what
    is the same in all of them, and from a test's ``own`` words."""
    part, words = known(lang, own), line.split(" ")

    @functools.cache
    def rest(i: int) -> bool:
        return i == len(words) or any(part.fullmatch(" ".join(words[i:j])) and rest(j) for j in range(len(words), i, -1))
    return rest(0)


class Reader:
    """Somebody at the page, who reads all of it after each step. ``own``: the
    words on it that aren't the page's, such as the name of a column."""

    def __init__(self, w: Wizard, node: str, lang: str, own: Iterable[str] = (), **settings):
        self.w, self.lang, self.pages = w, lang, []
        review = i18n.for_page(lang, "wizard.")["review"]             # that nobody has reviewed the French yet
        self.own = {*own, *([review] if review else [])}
        self.page = w.page(node, **settings)
        self.read()

    @property
    def now(self) -> dict:
        return self.pages[-1]

    def say(self, key: str, **values) -> str:
        return say(self.lang, key, **values)

    def do(self, *step) -> dict:
        self.page.do(*step)
        return self.read()

    def press(self, key: str, **values) -> dict:
        return self.do("press", self.say(key, **values))

    def wait(self, key: str, **values) -> dict:
        return self.do("wait", self.say(key, **values))

    def shows(self, key: str, **values) -> int:
        """How many lines say this."""
        return self.now["words"].count(self.say(key, **values))

    def heard(self, steps: int = 2) -> list[str]:
        """What a screen reader was told in the last steps: a slow step can end in either of two."""
        return [news for page in self.pages[-steps:] for news in page["news"]]

    def read(self) -> dict:
        now = self.page.now
        self.pages.append(now)
        assert now["lang"] == self.lang
        currencies = now["offers"].get("currency", [])
        shown = {now["title"], *now["words"], *now["news"], *now["buttons"], *now["spoken"],
                 *(label.strip() for label in now["labels"].values()),
                 *(text for offered in now["offers"].values() for text in offered)}
        own = frozenset(self.own)
        strange = {line for line in shown if not made_of(self.lang, line, own)}
        assert {line for line in strange if not (line in currencies and re.search(r" \([A-Z]{3}\)$", line))} == set()
        assert all(now["labels"].values())
        assert all(to.startswith("/") for to in now["asked"])
        assert {to for to in now["links"].values() if to.startswith("http")} <= {*door.LINKS.values(), ISSUES}
        return now

    # What somebody does on the way to a screen.

    def to_data(self) -> dict:
        self.press("about.skip")
        self.wait("system.can_read")
        return self.press("continue")

    def file(self, path: Path) -> dict:
        self.press("data.another" if self.say("data.another") in self.now["buttons"] else "data.choose")
        return self.do("file", str(path))

    def field(self, column: str, which: str = "role") -> str:
        """The answer about a column, found by what a screen reader calls it."""
        [at] = [at for at, label in self.now["labels"].items() if label == f"{column} {self.say(f'data.col.{which}')}"]
        return at

    def choose(self, currency: str = "CAD", **roles: str) -> dict:
        for column, role in roles.items():
            self.do("choose", self.field(column), role)
        return self.do("choose", "currency", currency)

    def to_check(self, path: Path, **roles: str) -> dict:
        self.to_data()
        self.file(path)
        self.choose(**roles)
        return self.press("data.save")


@pytest.fixture
def reader(node, monkeypatch, tmp_path) -> Callable[..., Reader]:  # noqa: F811
    """Open the wizard, as often as a test wants: ``reader("fr", csv=path)``.
    The computer is a good one with two engines, and a dashboard is built at once."""
    wait_longer(monkeypatch)
    build_at_once(monkeypatch)
    monkeypatch.setitem(door.SLOW, "doctor", lambda server, progress: computer("hb", "pymc"))
    started = []

    def one(lang: str = "en", own: Iterable[str] = (), out: Path | None = None, blocks: tuple[str, ...] = (),
            **settings) -> Reader:
        started.append(Wizard(out or tmp_path / "top" / "my models", lang=lang, **settings))
        return Reader(started[-1], node, lang, own, blocks=blocks)
    yield one
    for w in started:
        w.close()


def keep(folder: Path, name: str, body: bytes = CSV) -> Path:
    file = folder / name
    file.write_bytes(body)
    return file


COLUMNS = ("date", "revenue", "tv_spend", "tv")                       # of CSV, and its channel


def added(step: str) -> list[str]:
    """The lines that a question gets, in English for those who read it on GitHub."""
    return [f"Step: {step}", f"Rapid MMM {__version__}", f"Python {door.platform.python_version()}", system_name()]


# ---------------------------------------------------------------- the whole way

@pytest.mark.parametrize("lang", LANGUAGES)
def test_the_whole_way_and_not_a_word_to_another_computer(reader, monkeypatch, tmp_path, lang):
    """From the address in the terminal to Finish, with a mistake and a second
    thought on the way, and the real data check."""
    pytest.importorskip("pandas")
    away, connect, look_up = [], socket.socket.connect, socket.getaddrinfo
    monkeypatch.setattr(socket.socket, "connect", lambda one, address: (
        connect(one, address) if address[0] == door.HOST else away.append(address)))
    monkeypatch.setattr(socket, "getaddrinfo", lambda host, *more, **how: (
        look_up(host, *more, **how) if host == door.HOST else away.append(host) or []))
    file = write_csv(tmp_path / "weekly.csv", healthy(110, 3))
    r = reader(lang, own=["region", "search_spend", "search", "price", "north", "south", "west", *COLUMNS, *added("Dashboard")])

    r.do("type", "email", "zoe@")
    assert r.press("about.next")["focus"] == "told" and r.shows("to_correct", n=1)
    r.do("type", "email", EMAIL)
    for answer in ("claude", "chatgpt", "copilot", "both"):
        r.do("tick", answer)
    r.press("about.next")
    r.press("step.about")
    r.press("about.next")
    r.wait("system.can_read")
    r.press("continue")
    r.file(file)
    r.press("data.means")
    r.press("data.save")
    assert (r.now["heading"], r.now["focus"]) == (r.say("data.title"), "told")
    r.choose(price="control")
    r.press("data.save")
    r.wait("check.caution")
    for group in ("passed", "not_checked"):
        title = next(line for line in r.now["words"] if line.startswith(f"{r.say(f'check.{group}')} "))
        r.do("press", title)
    assert r.now["done"] == {r.say(f"step.{step}"): "tick" for step in STEPS[:3]}
    r.press("continue")
    r.wait("dashboard.fit.several")
    assert r.now["heading"] == r.say("dashboard.title")
    assert set(r.now["done"]) == {r.say(f"step.{step}") for step in STEPS[:4]}
    r.press("dashboard.example.open")
    r.press("dashboard.ask")
    r.do("type", "ask-question", "?")
    r.press("ask.go")
    assert [urlsplit(page["opened"][0]).hostname for page in r.pages if page["opened"]] == [None, "github.com"]

    review = i18n.for_page(lang, "wizard.")["review"]
    assert all((review in page["words"]) == (lang != "en") for page in r.pages) and (lang == "en" or review)
    r.press("dashboard.finish")
    command = wizard.command(r.w.out)
    assert r.now["words"][-3:] == [r.say("closed"), r.say("closed.stopped"), r.say("closed.again", command=command)]
    r.w.thread.join(PATIENCE)
    assert r.w.ended == ["finished"] and away == []
    assert {p.stem for p in (r.w.out / "configs").iterdir()} == set(init.ENGINES)


# ---------------------------------------------------------------- what can't be used

SALES = b"date,region,revenue,tv_spend\n2023-01-02,north,1000,50\n"
FILES = [                                   # what is wrong, the file, what it holds, and the values in the page's text
    ("xlsx", "sales.xlsx", b"PK", {"file": "sales.xlsx"}),
    ("csv", "sales.txt", CSV, {"file": "sales.txt"}),
    ("name", ".sales.csv", CSV, {"file": ".sales.csv"}),
    ("big", "daily.csv", b"x" * 1_300_000, {"file": "daily.csv", "size": 1.3, "limit": 1}),
    ("locked", "held.csv", None, {"file": "held.csv"}),
    ("empty", "none.csv", b"", {"file": "none.csv"}),
    ("text", "bytes.csv", bytes(range(256)) * 8, {"file": "bytes.csv"}),
    ("title", "title.csv", b"Weekly sales\n" + CSV, {}),
    ("rows", "header.csv", CSV.splitlines()[0], {"file": "header.csv"}),
    ("quote", "quote.csv", CSV + b'2023-01-16,"1200,70\n', {"file": "quote.csv"}),
    ("twice", "twice.csv", CSV.replace(b"tv_spend", b"revenue"), {"n": 2, "column": "revenue"}),
    ("gap", "gap.csv", CSV + b"\n2023-01-23,1200,70\n", {"row": 4}),
    ("cells", "comma.csv", CSV + b"2023-01-16,1,200,70\n", {"row": 4, "separator": "comma"}),
    ("cells", "cells.csv", CSV.replace(b",", b";") + b"2023-01-16;1200;70;5\n", {"row": 4, "separator": "other"}),
    ("dates", "dates.csv", CSV.replace(b"2023-01-02", b"02/01/2023"), {"given": "02/01/2023"}),
]


@pytest.mark.parametrize("lang", LANGUAGES)
def test_a_file_that_cant_be_read_says_what_to_do_and_leaves_none_chosen(reader, monkeypatch, tmp_path, lang):
    monkeypatch.setattr(door, "LARGEST_UPLOAD", door.MB)
    point = i18n.catalogue(lang)["format"]["decimal"]
    r = reader(lang, own=["good.csv", *COLUMNS])
    r.to_data()
    for code, name, body, values in FILES:
        path = tmp_path / name if body is None else keep(tmp_path, name, body)
        r.file(path)
        shown = {name: str(value).replace(".", point) if isinstance(value, float) else value for name, value in values.items()}
        assert (r.shows(f"refused.{code}", right="2023-01-02", **shown), r.now["focus"]) == (1, "told"), code
        assert r.shows("data.drop") and r.say("data.save") not in r.now["buttons"]
        # What is refused for its name or its size isn't sent first.
        assert r.now["sent"] == ([] if code in ("big", "locked") else [0] if code in ("xlsx", "csv") else [len(body)]), code
    r.file(keep(tmp_path, "good.csv"))
    assert (r.now["focus"], r.shows("data.file", file="good.csv", n=3)) == ("file", 1) and "told" not in r.now["ids"]


def test_two_things_about_a_file_are_said_at_once(reader, tmp_path):
    """So that nobody corrects the dates first and hears of the commas after that."""
    r = reader()
    r.to_data()
    r.file(keep(tmp_path, "sales.csv", b"date;revenue;tv_spend\n02/01/2023;1000,50;50\n"))
    at = r.now["words"].index(r.say("data.two_things"))
    assert r.now["words"][at + 1:at + 3] == [
        r.say("refused.dates", right="2023-01-02", given="02/01/2023"), r.say("data.comma.later", number="1000,50")]


def at_upload(change: Callable) -> Callable:
    """A fault of the disk or of the way there, while the file is copied."""
    def fault(r: Reader, folder: Path, monkeypatch) -> dict:
        r.to_data()
        change(r, monkeypatch)
        r.file(keep(folder, "weekly.csv"))
        return {"file": "weekly.csv"}
    return fault


def at_the_save(body: bytes, **values) -> Callable:
    def fault(r: Reader, folder: Path, monkeypatch) -> dict:
        r.to_check(keep(folder, "weekly.csv", body))
        assert r.now["heading"] == r.say("data.title") and r.now["chosen"]["currency"] == "CAD"         # nothing is lost
        return values
    return fault


def at_the_check(body: bytes, **values) -> Callable:
    def fault(r: Reader, folder: Path, monkeypatch) -> dict:
        pytest.importorskip("pandas")
        r.to_check(keep(folder, "weekly.csv", body))
        r.wait("check.failed")
        return values
    return fault


def only_part_arrives(r: Reader, monkeypatch) -> None:
    def store(models_folder, name, *_):
        raise UserValueError(code="cut", values={"file": name}, what="cut.", why="cut.", next_step="again.")
    monkeypatch.setattr(uploads, "store", store)


def no_folder_can_be_made(r: Reader, monkeypatch) -> None:
    r.w.out.parent.parent.mkdir(parents=True, exist_ok=True)
    r.w.out.parent.write_bytes(b"a file is in its place")


def a_list_is_broken(r: Reader, folder: Path, monkeypatch) -> dict:
    r.to_data()
    r.file(keep(folder, "weekly.csv"))
    r.choose()
    (r.w.out / "models.json").write_text("{", encoding="utf-8")
    r.press("data.save")
    return {"file": "models.json"}


def the_wizards_own_file(r: Reader, folder: Path, monkeypatch) -> dict:
    """Meridian's copy of the data, with a population of 1."""
    r.to_data()
    r.file(keep(folder, "weekly.csv", SALES))
    r.choose()
    r.press("data.save")
    [copy] = (r.w.out / "meridian").glob("*.csv")
    r.w.server.csv = copy                           # as when it is named in the terminal
    r.press("step.data")
    r.press("data.save")
    return {"file": copy.name}


def the_file_goes_away(r: Reader, folder: Path, monkeypatch) -> dict:
    file = r.w.server.csv = keep(folder, "weekly.csv")
    r.to_data()
    r.choose()
    file.unlink()
    r.press("data.save")
    return {"file": "weekly.csv", "folder": str(folder)}


FAULTS = {
    "cut": at_upload(only_part_arrives),
    "copy": at_upload(lambda r, monkeypatch: monkeypatch.setattr(uploads, "_sha256", lambda path: "other bytes")),
    "folder": at_upload(no_folder_can_be_made),
    "json": a_list_is_broken,
    "own": the_wizards_own_file,
    "gone": the_file_goes_away,
    "na": at_the_save(CSV.replace(b"1100", b"NA"), column="revenue", value="NA", row=3),
    "number": at_the_save(CSV.replace(b"1100", b"$1100"), column="revenue", value="$1100", row=3),
    "nodate": at_the_check(CSV.replace(b"2023-01-09", b""), column="date", row=3),
    "region": at_the_check(SALES + b"2023-01-02,,900,40\n", column="region", row=3),
}


@pytest.mark.parametrize("lang", LANGUAGES)
@pytest.mark.parametrize("code", FAULTS)
def test_what_goes_wrong_later_is_said_in_the_readers_language(reader, monkeypatch, tmp_path, lang, code):
    monkeypatch.setitem(door.SLOW, "check", door.SLOW["check"] if code in ("nodate", "region")
                        else lambda server, progress: CHECKED)
    (tmp_path / "files").mkdir()
    r = reader(lang, own=["weekly.csv", "region", "north", "NA", "$1100", "population", *COLUMNS])
    values = FAULTS[code](r, tmp_path / "files", monkeypatch)
    if code == "folder":
        values = {"folder": str(r.w.out), "command": r.say("refused.folder.command")}
    assert r.shows(f"refused.{code}", **values) == 1


def test_every_refusal_that_the_page_has_words_for_is_shown_above():
    texts = {key.removeprefix("wizard.refused.") for key in i18n.catalogue("en")["messages"]
             if key.startswith("wizard.refused.")}
    assert texts - {"folder.command"} == {code for code, *_ in FILES} | set(FAULTS)


# ---------------------------------------------------------------- screen 2

def test_what_was_measured_and_what_it_means(reader, monkeypatch):
    gb = {"low": (6.5, "low", {"least": 8}), "some": (15.8, "some", {"good": 16}), "enough": (31.8, "enough", {})}
    for lang in LANGUAGES:
        point = i18n.catalogue(lang)["format"]["decimal"]
        facts = {}
        monkeypatch.setitem(door.SLOW, "doctor", lambda server, progress: computer("hb", "pymc") | facts)
        r = reader(lang)
        r.press("about.skip")
        r.wait("system.can_read")
        assert r.shows("system.gb", n=f"31{point}8") == r.shows("system.gb", n=210) == r.shows("system.disk.enough") == 1
        for level, (size, name, limit) in gb.items():
            facts |= {"memory": {"gb": size, "level": level}}
            r.press("system.again")
            r.wait("system.can_read")
            assert r.shows("system.gb", n=str(size).replace(".", point)) == r.shows(f"system.memory.{name}", **limit) == 1
        for avx2, says, means in ((True, "yes", "note"), (False, "no", "note"), (None, "unknown", "note"),
                                  ("not needed", "unneeded", "unneeded_note")):
            facts |= {"avx2": avx2}
            r.press("system.again")
            r.wait("system.can_read")
            assert r.shows(f"system.avx2.{says}") == r.shows(f"system.avx2.{means}") == 1
        assert not r.shows("system.r")
        for there, version, says in ((False, None, "none"), (True, None, "half"), (True, "3.11.1", "ready")):
            facts |= {"r": {"there": there, "robyn": version}}
            r.press("system.again")
            r.wait("system.can_read")
            assert r.shows(f"system.r.{says}", version=version) == r.shows("system.r.note") == 1
        facts |= {"memory": {"gb": None, "level": None}, "disk": {"gb": 7, "level": "some"}}
        r.press("system.again")
        r.wait("system.can_read")
        assert r.shows("system.unread") == r.shows("system.disk.some", two=5, four=10) == 1


def step(why: str, *commands: str, **more) -> dict:
    return {"why": why, "commands": list(commands), "seconds": None, "arviz": None} | more


def row(engine: str, status: str, *steps: dict, env: str | None = None) -> dict:
    return {"engine": engine, "status": status, "env": env, "steps": list(steps)}


ENGINES = [
    ([row("hb", "broken", step("unchecked", "python -c 1", seconds=300)),
      row("pymc", "broken", step("arviz", "uv pip install a", arviz="1.4.0")),
      row("meridian", "unavailable", step("avx2")),
      row("robyn", "missing", step("r", "install.packages(1)"), step("missing", "uv pip install r"))],
     [("status.broken", {}, 2), ("status.unavailable", {}, 1), ("status.missing", {}, 1),
      ("step.unchecked", {"seconds": 300}, 1),
      ("step.arviz", {"version": "1.4.0"}, 1), ("step.avx2", {}, 1), ("step.r", {"address": "r-project.org"}, 1),
      ("step.robyn", {}, 1),
      ("fewer.none", {}, 1), ("can_go_on", {}, 1)]),
    ([row("hb", "ready", env=".venv-hb"), row("pymc", "broken", step("broken", "uv pip install p")),
      row("meridian", "unavailable", step("python", "uv venv .venv-meridian", "uv pip install m")),
      row("robyn", "missing", step("r_package", "install.packages(2)"))],
     [("status.ready", {}, 1), ("own_env", {"env": ".venv-hb"}, 1), ("step.broken", {}, 1),
      ("step.python", {"version": "3.12"}, 1),
      ("step.r_package", {}, 1), ("fewer.one", {}, 1), ("can_go_on", {}, 1), ("status.missing", {}, 1)]),
    ([row("hb", "missing", step("missing", "uv pip install h")), row("pymc", "missing", step("missing", "uv pip install p")),
      row("meridian", "unavailable", step("avx2")), row("robyn", "ready", env=".venv-robyn")],
     [("status.missing", {}, 2), ("step.robyn", {}, 0), ("fewer.one", {}, 1)]),
]


@pytest.mark.parametrize("lang", LANGUAGES)
@pytest.mark.parametrize("engines, says", ENGINES, ids=["none", "one", "robyn"])
def test_each_engine_says_what_is_in_its_way_and_the_commands_for_it(reader, monkeypatch, lang, engines, says):
    commands = [command for engine in engines for one in engine["steps"] for command in one["commands"]]
    later = {"ready": False, "command": "uv pip install forecast", "stop_first": True}
    monkeypatch.setitem(door.SLOW, "doctor", lambda server, progress: computer() | {"engines": engines, "forecast": later})
    r = reader(lang, own=[*commands, later["command"], "r-project.org"])
    r.press("about.skip")
    r.wait("system.can_read")
    for key, values, times in says:
        assert r.shows(f"system.{key}", **values) == times, key
    assert [line for line in r.now["words"] if line in (*commands, later["command"])] == [*commands, later["command"]]
    assert r.shows("system.forecast.missing") == r.shows("system.stop_first") == 1
    links = r.now["links"]
    assert links.get(r.say("system.colab")) == (door.LINKS["colab"] if r.shows("system.step.avx2") else None)
    assert links.get("r-project.org") == (door.LINKS["r"] if engines is ENGINES[0][0] else None)
    assert r.press("continue")["heading"] == r.say("data.title")


@pytest.mark.parametrize("lang", LANGUAGES)
def test_a_computer_that_cant_read_results_says_why_and_stops_there(reader, monkeypatch, lang):
    problems = [{"why": "python", "version": "3.11.9"}, {"why": "models", "where": "/a/b", "problem": "No such file: x."},
                {"why": "folder", "where": "/c"}]
    monkeypatch.setitem(door.SLOW, "doctor", lambda server, progress: computer() | {"problems": problems})
    r = reader(lang, own=["No such file: x."])
    r.press("about.skip")
    r.wait("system.cannot_read")
    for key, values in (("why.python", {"version": "3.11.9", "needed": "3.12"}), ("why.models", {"folder": "/a/b"}),
                        ("why.folder", {"folder": "/c"}), ("fix_first", {})):
        assert r.shows(f"system.{key}", **values) == 1
    assert (f"{r.say('in_english')} " if lang != "en" else "") + "No such file: x." in r.now["words"]
    assert r.say("continue") not in r.now["buttons"] and not r.shows("system.can_go_on") and r.now["tones"] == ["bad"]
    problems.clear()
    r.press("system.again")
    r.wait("system.can_read")
    assert r.say("continue") in r.now["buttons"] and r.now["tones"] == ["good"]


@pytest.mark.parametrize("lang", LANGUAGES)
def test_a_system_check_that_fails_doesnt_hold_anybody_up(reader, monkeypatch, lang):
    monkeypatch.setitem(door.SLOW, "doctor", refuse)
    r = reader(lang, own=["the disk is full.", "nothing more fits on it.", "make room, then try again."])
    r.press("about.skip")
    r.do("later")
    assert r.now["focus"] == "told" and r.say("system.again") in r.now["buttons"]
    assert r.press("continue")["heading"] == r.say("data.title")


def test_the_system_check_names_the_environment_it_looks_in(reader, monkeypatch):
    slow = Slow(lambda: computer("hb"), env=".venv-hb")
    monkeypatch.setitem(door.SLOW, "doctor", slow)
    r = reader()
    r.press("about.skip")
    r.do("later")
    assert r.shows("system.checking_in", engine=r.say("system.hb"), env=".venv-hb") == 1
    slow.may_end.set()


def test_a_system_check_goes_on_while_the_page_is_loaded_again(reader, monkeypatch):
    slow = Slow(lambda: computer("hb", "pymc"))
    monkeypatch.setitem(door.SLOW, "doctor", slow)
    r = reader()
    r.press("about.skip")
    engine = r.say("system.hb")
    r.do("later")
    assert r.shows("system.running") == r.shows("system.checking", engine=engine) == 1
    assert r.heard() == [r.say("system.checking", engine=engine)]                   # once, though the page asks each second
    r.do("reload")
    r.do("later")
    assert r.shows("system.checking", engine=engine) == slow.runs == 1 and r.say("continue") not in r.now["buttons"]
    slow.may_end.set()
    r.wait("system.can_read")
    assert r.heard()[-1] == r.say("system.can_read") and slow.runs == 1


@pytest.mark.parametrize("blocks", [(), ("clipboard",)], ids=["may copy", "may not"])
def test_a_command_can_be_copied_or_is_marked_for_it(reader, blocks):
    r = reader(blocks=blocks)
    r.press("about.skip")
    r.wait("system.can_read")
    r.press("copy")
    command = "rapid-mmm setup meridian"
    if blocks:
        assert (r.now["selected"], r.now["copied"], r.now["news"]) == (command, [], [])
        return
    assert (r.now["copied"], r.now["news"]) == ([command], [r.say("copied")]) and r.say("copied") in r.now["buttons"]
    assert r.say("copied") not in r.do("later")["buttons"]


# ---------------------------------------------------------------- screen 3

def summary(r: Reader) -> dict[str, str]:
    """The list at the top: each thing to correct, and the field it leads to."""
    return {text: to for text, to in r.now["links"].items() if to.startswith("#")}


@pytest.mark.parametrize("lang", LANGUAGES)
def test_everything_missing_is_listed_and_leads_to_its_field(reader, tmp_path, lang):
    r = reader(lang, own=["sales.csv", "when", "a", "b", "c"])
    r.to_data()
    r.file(keep(tmp_path, "sales.csv", b"when,a,b,c\n2023-01-02,1,2,3\n2023-01-09,4,5,6\n"))
    assert r.now["chosen"] | {"language": 0} == {"language": 0, "role-0": "date", "role-1": "", "role-2": "", "role-3": "",
                                                 "currency": ""}
    assert not r.shows("data.suggested")                       # found by what it holds, not by its name
    r.do("choose", "role-0", "none")
    assert r.now["wrong"] == [] and not summary(r)             # nothing is said before somebody has been there
    r.press("data.save")
    missing = {r.say("data.wrong.date"): "#role-0", r.say("data.wrong.outcome"): "#role-0",
               r.say("data.wrong.channel"): "#role-0",
               **{r.say("data.wrong.role", column=column): f"#role-{i}" for i, column in enumerate("abc", 1)},
               r.say("data.wrong.kind"): "#kind-money", r.say("data.wrong.currency"): "#currency"}
    assert (summary(r), r.now["focus"], r.shows("to_correct", n=8)) == (missing, "told", 1)
    assert r.now["wrong"] == ["role-1", "role-2", "role-3", "currency"] and "/api/configs" not in r.now["asked"]
    for text, to in missing.items():
        assert r.do("press", text)["focus"] == to[1:]
    for at, answer in (("role-0", "date"), ("role-1", "outcome"), ("role-2", "channel"), ("role-3", "none")):
        r.do("choose", at, answer)
    r.do("tick", "money")
    assert summary(r) == {r.say("data.wrong.currency"): "#currency"} and r.shows("to_correct", n=1)
    r.do("choose", "currency", "EUR")
    assert not summary(r) and r.now["wrong"] == []


@pytest.mark.parametrize("lang", LANGUAGES)
def test_a_fault_shows_at_its_field_and_goes_once_it_is_right(reader, tmp_path, lang):
    r = reader(lang, own=["sales.csv", "region", "population", "north", "promo", "promo_media", "radio_spend", "radio",
                          *COLUMNS])
    r.to_data()
    r.file(keep(tmp_path, "sales.csv", b"date,region,population,revenue,tv_spend,radio_spend,promo,promo_media\n"
                                       b"2023-01-02,north,100,1000,50,20,0,1\n2023-01-09,north,100,1100,60,30,1,0\n"))
    population, tv, radio, promo, media = map(r.field, ("population", "tv_spend", "radio_spend", "promo", "promo_media"))
    radio_name = r.field("radio_spend", "channel")
    r.do("choose", promo, "control")
    r.do("choose", media, "none")
    for change, back, at, text in [
            ((promo, "date"), (promo, "control"), promo, ("two", {"role": "date", "one": "date", "two": "promo"})),
            ((media, "outcome"), (media, "none"), media, ("two", {"role": "outcome", "one": "revenue", "two": "promo_media"})),
            ((tv, "geo"), (tv, "channel"), tv, ("two", {"role": "geo", "one": "region", "two": "tv_spend"})),
            ((radio, "population"), (radio, "channel"), radio,
             ("two", {"role": "population", "one": "population", "two": "radio_spend"})),
            ((population, "none"), (population, "population"), population, ("population", {"name": "population"}))]:
        r.do("choose", *change)
        said = r.say(f"data.wrong.{text[0]}", **text[1])
        assert r.now["wrong"] == [at] and r.now["words"].count(said) == 1 and f"{at}-wrong" in r.now["about"][at]
        assert r.do("choose", *back)["wrong"] == []
    for name, text in [(" ", ("name", {})), ("tv", ("same", {"one": "tv_spend", "two": "radio_spend", "name": "tv"})),
                       ("promo", ("taken", {"name": "promo", "new": "promo_media_2"}))]:
        r.do("type", radio_name, name)
        assert r.now["wrong"] == []                            # not while somebody is typing
        said = r.say(f"data.wrong.{text[0]}", **text[1])
        assert r.do("leave")["wrong"] == [radio_name] and r.now["words"].count(said) == 1
        assert r.do("type", radio_name, "radio 2")["wrong"] == [] and r.now["focus"] == radio_name
        r.do("leave")
    assert data_file.free_name("promo", ["promo_media"]) == "promo_media_2"                 # the command suggests the same


def test_the_setup_is_what_was_answered(reader, tmp_path, monkeypatch):
    """Another currency by its code, a count, a renamed channel, and the language of the menu."""
    monkeypatch.setitem(door.SLOW, "check", lambda server, progress: CHECKED)
    r = reader(own=["sales.csv", "y", *COLUMNS])
    r.to_data()
    r.file(keep(tmp_path, "sales.csv", CSV.replace(b"revenue", b"y")))
    r.do("choose", r.field("y"), "outcome")
    assert r.shows("data.kind.unsaid", column="y") == 1 and not r.shows("data.kind.no_report")
    assert r.do("tick", "count") and r.shows("data.kind.no_report") == 1
    r.do("type", r.field("tv_spend", "channel"), " Télé ")
    r.do("choose", "currency", "other")
    r.do("type", "code", "krona")
    r.do("leave")
    assert (r.now["wrong"], r.shows("data.wrong.code", example="SEK")) == (["code"], 1)
    assert r.do("type", "code", "sek")["wrong"] == []
    assert r.shows("data.folder", folder=str(r.w.out)) == r.shows("data.language", language="English") == 1
    r.lang = "fr"                                              # the menu at the top is for the reports as well
    r.own.add(i18n.for_page("fr", "wizard.")["review"])
    r.do("choose", "language", "fr")
    assert r.shows("data.language", language="français") == 1
    r.press("data.save")
    assert r.now["heading"] in (r.say("step.check"), r.say("check.title"))
    config = json.loads((r.w.out / "configs" / "hb.json").read_text(encoding="utf-8"))
    assert (config["currency"], config["channel_columns"], config["target_column"]) == ("SEK", {"tv_spend": "Télé"}, "y")
    assert json.loads((r.w.out / "configs" / "meridian.json").read_text(encoding="utf-8"))["kpi_type"] == "non_revenue"
    assert json.loads((r.w.out / "workspace.json").read_text(encoding="utf-8"))["language"] == "fr"


def test_money_is_asked_again_for_another_outcome(reader, tmp_path):
    r = reader(own=["sales.csv", "y", "z", *COLUMNS])
    r.to_data()
    r.file(keep(tmp_path, "sales.csv", b"date,y,z,tv_spend\n2023-01-02,1000,3,50\n2023-01-09,1100,4,60\n"))
    r.choose(y="outcome", z="none")
    r.do("tick", "money")
    r.choose(y="none", z="outcome")
    r.press("data.save")
    assert summary(r) == {r.say("data.wrong.kind"): "#kind-money"}


def test_only_the_second_of_two_is_wrong_and_population_only_with_regions(reader, tmp_path):
    r = reader(own=["sales.csv", "week", "region", "population", "people", "north", *COLUMNS])
    r.to_data()
    r.file(keep(tmp_path, "sales.csv", b"date,week,region,population,people,revenue,tv_spend\n"
                                       b"2023-01-02,2023-01-02,north,100,100,1000,50\n2023-01-09,2023-01-09,north,100,100,1100,60\n"))
    r.choose(date="date", week="date", region="none", population="none", people="none")
    r.press("data.save")
    assert summary(r) == {r.say("data.wrong.two", role="date", one="date", two="week"): f"#{r.field('week')}"}
    r.choose(week="none", region="geo")
    assert r.now["wrong"] == [r.field("population")]
    r.choose(people="population")
    assert r.now["wrong"] == []


def test_the_answers_outlive_a_corrected_file_and_a_reload(reader, tmp_path):
    r = reader(own=["sales.csv", "corrected.csv", "promo", "extra", "TV ads", *COLUMNS])
    r.to_data()
    r.file(keep(tmp_path, "sales.csv", b"date,revenue,tv_spend,promo\n2023-01-02,1000,50,1\n"))
    r.choose("GBP", promo="none")
    r.do("type", r.field("tv_spend", "channel"), "TV ads")
    r.file(keep(tmp_path, "corrected.csv", b"extra,promo,date,tv_spend,revenue\n5,0,2023-01-02,50,1000\n"))
    for again in (False, True):
        if again:
            r.do("reload")
        assert {column: r.now["chosen"][r.field(column)] for column in ("extra", "promo", "date", "tv_spend", "revenue")} == {
            "extra": "", "promo": "none", "date": "date", "tv_spend": "channel", "revenue": "outcome"}
        assert (r.now["fields"][r.field("tv_spend", "channel")], r.now["chosen"]["currency"]) == ("TV ads", "GBP")


FRENCH = (" Semaine;Région;Chiffre d'affaires;Dépenses TV\r\n"
          "2023-01-02;Québec;732465,70;5\r\n2023-01-09;Québec;1000,5;6\r\n").encode("cp1252")


@pytest.mark.parametrize("lang", LANGUAGES)
def test_a_file_written_another_way_is_read_once_its_commas_are_settled(reader, tmp_path, lang):
    r = reader(lang, own=["ventes.csv", "Semaine", "Région", "Chiffre d'affaires", "Dépenses TV", "Québec", "TV"])
    r.to_data()
    r.file(keep(tmp_path, "ventes.csv", FRENCH))
    assert r.shows("data.comma", number="732465,70") == r.shows("data.comma.what") == 1
    assert not r.shows("data.converted") and r.say("data.save") not in r.now["buttons"]         # the copy isn't made yet
    r.press("data.comma.no")
    assert r.shows("data.comma.then") == 1 and r.now["news"] == [r.say("data.comma.then")]
    r.file(tmp_path / "ventes.csv")
    assert r.shows("data.comma", number="732465,70") == 1 and not r.shows("data.comma.then")     # an answer is about one file
    r.press("data.comma.yes", number="732465.70")
    changes = [("encoding", {"encoding": "Windows-1252"}), ("semicolons", {}), ("names", {}), ("commas", {})]
    at = r.now["words"].index(r.say("data.converted"))
    assert r.now["words"][at + 1:at + 5] == [r.say(f"data.change.{change}", **values) for change, values in changes]
    assert r.now["focus"] == "file" and "732465.70 1000.5" in r.now["words"][at:] and r.say("data.save") in r.now["buttons"]
    assert (tmp_path / "ventes.csv").read_bytes() == FRENCH
    r.file(keep(tmp_path, "ventes.csv",
                CSV.replace(b",", b"\t").replace(b"date", b"Semaine").replace(b"revenue", b"TV").replace(
        b"tv_spend", b"Qu\xc3\xa9bec")))
    assert r.shows("data.change.tabs") == 1 and not r.shows("data.change.commas")


def test_a_file_named_in_the_terminal_is_there_already(reader, tmp_path):
    r = reader(csv=keep(tmp_path, "weekly.csv"), own=["weekly.csv", *COLUMNS])
    r.to_data()
    assert r.shows("data.read_there", folder=str(tmp_path)) == 1 and not r.shows("data.copied", folder=str(tmp_path))
    r.file(tmp_path / "weekly.csv")
    assert r.shows("data.copied", folder=str(r.w.out / "uploads")) == 1


def test_a_converted_file_isnt_said_to_be_read_where_it_is(reader, tmp_path):
    r = reader(csv=keep(tmp_path, "weekly.csv", CSV.replace(b",", b";")), own=["weekly.csv", *COLUMNS])
    r.to_data()
    assert r.shows("data.converted") == r.shows("data.change.semicolons") == 1
    assert not r.shows("data.read_there", folder=str(tmp_path))


def test_one_file_can_be_dropped_on_its_own_screen(reader, tmp_path):
    r, file = reader(own=["weekly.csv", *COLUMNS]), keep(tmp_path, "weekly.csv")
    asked = r.do("drop", str(file))["asked"]
    assert r.now["heading"] == r.say("about.title") and "/api/upload" not in asked
    r.to_data()
    r.do("drop", str(file), str(file))
    assert r.shows("data.several") == 1 and r.now["news"] == [r.say("data.several")] and "/api/upload" not in r.now["asked"]
    r.do("drop", str(file))
    assert r.shows("data.file", file="weekly.csv", n=3) == 1 and not r.shows("data.several")
    assert r.now["news"] == [r.say("data.copying", file="weekly.csv")]


def test_a_file_cant_put_anything_on_the_page_but_words(reader, tmp_path):
    header, value = "<img src=x onerror=alert(1)>", '<script>alert("2")</script>'
    r = reader(own=["weekly.csv", header, value, *COLUMNS])
    r.to_data()
    r.file(keep(tmp_path, "weekly.csv", f"date,revenue,tv_spend,{header}\n2023-01-02,1,2,{value}\n".encode()))
    assert header in r.now["words"] and value in r.now["words"]
    r.do("choose", r.field(header), "channel")
    assert r.now["fields"][r.field(header, "channel")] == header


@pytest.mark.parametrize("lang", LANGUAGES)
def test_a_setup_that_is_there_is_replaced_only_on_a_yes(reader, monkeypatch, tmp_path, lang):
    monkeypatch.setitem(door.SLOW, "check", lambda server, progress: CHECKED)
    earlier = Wizard(tmp_path / "top" / "my models").connect()
    earlier.upload("weekly.csv")
    earlier.post("configs", **SETUP)
    earlier.close()
    files = [str(Path("configs") / f"{engine}.json") for engine in init.ENGINES]
    r = reader(lang, own=["other.csv", *COLUMNS, *files], csv=keep(tmp_path, "other.csv"))
    r.to_data()
    r.choose("USD")
    config = r.w.out / "configs" / "hb.json"
    for leave in (["press", r.say("data.go_back")], ["escape"]):
        r.press("data.save")
        assert r.now["box"][:2] == [r.say("data.exists"), r.say("data.exists.files")]
        assert set(files) <= set(r.now["box"]) and r.now["focus"] == r.say("data.go_back")
        r.do(*leave)
        assert (r.now["box"], r.now["focus"]) == (None, "next")
        assert json.loads(config.read_text(encoding="utf-8"))["currency"] == "CAD"
    r.press("data.save")
    r.press("data.replace")
    assert r.now["box"] is None and r.now["done"][r.say("step.data")] == "tick"
    assert json.loads(config.read_text(encoding="utf-8"))["currency"] == "USD"


KINDS = {"price": "price", "promo": "promotion", "stores": "distribution", "stock": "availability", "rain": "weather",
         "cpi": "economy",
         "easter": "event", "clicks": "activity", "tv cost": "spend", "nps": "brand", "visits": "demand", "orders": "result",
         "month": "date", "state": "region", "pop": "population", "rival_tv_spend": "competitor", "q7": "unknown"}


@pytest.mark.parametrize("lang", LANGUAGES)
def test_the_page_says_what_a_column_looks_like(reader, tmp_path, lang):
    assert set(KINDS.values()) == {*column_hints.KINDS, "competitor", "unknown"}
    assert {name: column_hints.kind(name) for name in KINDS} == KINDS
    names = ["date", "revenue", "tv_spend", *KINDS, ""]
    r = reader(lang, own=["many.csv", *COLUMNS, *KINDS, "rival_tv"])
    r.to_data()
    r.file(keep(tmp_path, "many.csv", "\n".join([",".join(names), ",".join(["2023-01-02", *"1" * (len(names) - 1)])]).encode()))
    for column in KINDS:                                       # what the page suggests has no hint, so ask for something else
        if r.now["chosen"][r.field(column)]:
            r.do("choose", r.field(column), "")
    for column, kind in KINDS.items():
        assert r.shows(f"data.hint.{kind}") >= 1, column
        assert f"{r.field(column)}-help" in r.now["about"][r.field(column)]
    assert r.shows("data.hint.unnamed") == 1
    r.do("choose", r.field("rival_tv_spend"), "channel")
    assert r.shows("data.hint.theirs", column="rival_tv_spend") == 1
    for column, role in (("state", "geo"), ("pop", "population")):
        r.do("choose", r.field(column), role)
        assert not r.shows(f"data.hint.{KINDS[column]}")       # it ends with the role that was chosen
    r.do("choose", r.field("pop"), "none")
    assert r.shows("data.no_population") == 1


def test_the_currencies_are_the_programs_own(reader, tmp_path):
    r = reader(own=["weekly.csv", *COLUMNS])
    r.to_data()
    r.file(keep(tmp_path, "weekly.csv"))
    first, *listed, last = r.now["offers"]["currency"]
    assert (first, last) == (r.say("data.currency.choose"), r.say("data.currency.other"))
    assert {name[-4:-1] for name in listed} == set(i18n.SYMBOLS) and listed == sorted(listed)


def test_a_file_corrected_before_the_save_is_read_again(reader, tmp_path):
    file = keep(tmp_path, "weekly.csv")
    r = reader(csv=file, own=["weekly.csv", "price", *COLUMNS])
    r.to_data()
    r.choose()
    file.write_bytes(b"date,revenue,tv_spend,price\n2023-01-02,1000,50,9\n")
    r.press("data.save")
    assert summary(r) == {r.say("data.wrong.role", column="price"): "#role-3"}
    assert not (r.w.out / "configs").exists()


# ---------------------------------------------------------------- screen 4

CHECKED = {"verdict": "ready with caution", "weeks": 156, "regions": 3, "channels": 2, "waiting": False, "unanswered": True,
           "fix_first": [], "weigh": [], "passed": [], "not_checked": []}


def found(key: str) -> dict:
    return {"check": key, "said": [[[key, {}]]]}


@pytest.fixture
def answers(monkeypatch) -> list:
    """What the data check says, run after run; the last one stays."""
    left = []

    def check(server, progress):
        one = left.pop(0) if len(left) > 1 else left[0]
        return one() if callable(one) else CHECKED | one
    monkeypatch.setitem(door.SLOW, "check", check)
    return left


STOPS = {"verdict": "not ready", "waiting": True, "fix_first": [found("dates")]}


@pytest.mark.parametrize("lang", LANGUAGES)
def test_the_verdict_says_how_much_there_is_to_do(reader, answers, tmp_path, lang):
    one, two = [found("vif.none")], [found("rare.none"), found("pairs.none")]
    r = reader(lang, own=["weekly.csv", *COLUMNS])
    answers += [{}]
    r.to_check(keep(tmp_path, "weekly.csv"))
    for answer, tones, says, told in [
            ({"verdict": "ready", "unanswered": False}, ["good"], "ready", ("ready.told", {})),
            ({}, ["warn"], "caution", ("caution.clean", {})),
            ({"weigh": one}, ["warn", "warn"], "caution", ("caution.told", {"n": 1})),
            ({"weigh": two}, ["warn", "warn"], "caution", ("caution.told", {"n": 2})),
            (STOPS, ["bad", "bad"], "not_ready", ("not_ready.told", {"n": 1, "weigh": 0})),
            (STOPS | {"weigh": two}, ["bad", "bad", "warn"], "not_ready", ("not_ready.told", {"n": 1, "weigh": 2}))]:
        answers[:] = [answer]
        r.do("later")
        r.press("step.data")
        r.press("data.save")
        r.wait(f"check.{told[0]}", **told[1])
        blocks = says == "not_ready"
        assert (r.now["tones"][:len(tones)], r.shows(f"check.{says}"), r.shows("check.wont")) == (tones, 1, int(blocks))
        assert r.heard()[-1] == r.say(f"check.{says}")
        assert (r.say("continue") in r.now["buttons"], r.say("check.anyway") in r.now["buttons"]) == (not blocks, blocks)
        at = r.now["words"].index(r.say("check.findings"))
        assert r.now["words"][at + 1] == str(len(answer.get("weigh", [])) + blocks)
        assert r.now["links"][r.say("check.looks_for")] == door.LINKS["requirements"]


def test_what_passed_and_what_waits_can_be_opened(reader, answers, tmp_path):
    answers += [STOPS | {"passed": [found("vif.none"), found("pairs.none")],
                         "not_checked": [{"check": "x", "english": "Not this time."}]}]
    r = reader(own=["weekly.csv", "Not this time.", *COLUMNS])
    r.to_check(keep(tmp_path, "weekly.csv"))
    r.wait("check.not_ready")
    inside = {"passed": (2, [r.say("finding.vif.none"), r.say("finding.pairs.none")]),
              "not_checked": (3, ["Not this time.", r.say("check.after_fix"),
                                  f"{r.say('check.questionnaire')} {r.say('check.questionnaire.how')}"])}
    for group, (n, lines) in inside.items():
        title = f"{r.say(f'check.{group}')} {n}"
        assert not set(lines) & set(r.now["words"])
        assert set(lines) <= set(r.do("press", title)["words"])
        assert not set(lines) & set(r.do("press", title)["words"])


def test_going_on_with_a_file_that_isnt_ready_keeps_the_warning(reader, answers, tmp_path):
    answers += [STOPS]
    r = reader(own=["weekly.csv", *COLUMNS])
    r.to_check(keep(tmp_path, "weekly.csv"))
    r.wait("check.not_ready")
    r.press("check.anyway")
    assert (r.now["heading"], r.now["done"][r.say("step.check")]) == (r.say("dashboard.title"), "warn")
    assert r.say("step.not_ready", step=r.say("step.check")) in r.now["spoken"]
    assert r.shows("dashboard.fit.not_ready") == 1 and not any("rapid-mmm-fit" in line for line in r.now["words"])
    assert not r.shows("dashboard.fit.no_holdout")
    r.w.fit("pymc")                                            # from before: what it can't say is still said
    r.do("back")
    r.wait("dashboard.own.what", models="PyMC-Marketing")
    assert r.shows("dashboard.fit.not_ready") == r.shows("dashboard.fit.no_holdout") == 1
    r.press("dashboard.fit.to_check")
    assert r.shows("check.not_ready") == 1                     # the same answer: the check doesn't run again


def test_another_setup_takes_the_checks_tick_away(reader, monkeypatch, tmp_path):
    slow = Slow(lambda: CHECKED)
    monkeypatch.setitem(door.SLOW, "check", lambda server, progress: CHECKED)
    r = reader(own=["weekly.csv", *COLUMNS])
    r.to_check(keep(tmp_path, "weekly.csv"))
    r.wait("check.caution")
    r.press("continue")
    assert r.now["done"][r.say("step.check")] == "tick"
    monkeypatch.setitem(door.SLOW, "check", slow)
    r.press("step.data")
    r.choose("USD")
    r.press("data.save")
    r.press("back")                                            # while the new check runs
    assert r.now["heading"] == r.say("data.title") and r.say("step.check") not in r.now["done"]
    slow.may_end.set()


def test_national_data_has_words_in_place_of_a_number_of_regions(reader, answers, tmp_path):
    answers += [{"regions": None}]
    r = reader(own=["weekly.csv", *COLUMNS])
    r.to_check(keep(tmp_path, "weekly.csv"))
    r.wait("check.caution")
    assert r.shows("check.national") == 1


def test_a_corrected_file_is_chosen_and_checked(reader, answers, tmp_path):
    answers += [STOPS, {}]
    r = reader(own=["weekly.csv", *COLUMNS])
    r.to_check(keep(tmp_path, "weekly.csv"))
    r.wait("check.not_ready")
    r.press("check.choose_corrected")                          # opens the browser's own window as well
    assert r.now["heading"] == r.say("data.title")
    r.do("file", str(keep(tmp_path, "weekly.csv", CSV.replace(b"1100", b"1200"))))
    r.press("data.save")
    r.wait("check.caution")
    assert r.say("continue") in r.now["buttons"] and answers == [{}]


def test_a_file_read_where_it_is_is_corrected_there(reader, answers, tmp_path):
    """The same answers are saved again for it. What they no longer fit is asked."""
    answers += [STOPS, {}]
    file = keep(tmp_path, "weekly.csv")
    r = reader(csv=file, own=["weekly.csv", "price", *COLUMNS])
    r.to_data()
    r.choose()
    r.press("data.save")
    r.wait("check.not_ready")
    assert r.shows("check.correct_it", file="weekly.csv") == 1 and r.say("check.choose_corrected") not in r.now["buttons"]
    file.write_bytes(CSV.replace(b"1100", b"1200"))
    r.press("system.again")
    r.wait("check.caution")
    answers[:] = [STOPS]
    r.press("step.data")
    r.press("data.save")
    r.wait("check.not_ready")
    file.write_bytes(b"date,revenue,tv_spend,price\n2023-01-02,1000,50,9\n")
    r.press("system.again")
    assert (r.now["heading"], r.now["focus"]) == (r.say("data.title"), "told")
    assert summary(r) == {r.say("data.wrong.role", column="price"): "#role-3"}


@pytest.mark.parametrize("lang", LANGUAGES)
def test_without_the_check_the_way_goes_on(reader, answers, tmp_path, lang):
    command = "uv tool install rapid-mmm[diagnose]"
    answers += [lambda: {"install": {"command": command, "stop_first": True}}]
    r = reader(lang, own=["weekly.csv", command, *COLUMNS])
    r.to_check(keep(tmp_path, "weekly.csv"))
    r.wait("check.not_installed")
    assert command in r.now["words"] and r.shows("system.stop_first") == 1 and r.heard()[-1] == r.say("check.not_installed")
    r.press("check.anyway")
    # it hasn't been done
    assert r.now["heading"] == r.say("dashboard.title") and r.say("step.check") not in r.now["done"]
    r.press("back")
    answers[:] = [{}]
    r.press("system.again")
    r.wait("check.caution")


def test_a_check_that_stops_says_why_and_can_run_again(reader, answers, tmp_path):
    answers += [refuse, {}]
    r = reader("fr", own=["weekly.csv", "the disk is full.", "nothing more fits on it.", "make room, then try again.",
                          *COLUMNS])
    r.to_check(keep(tmp_path, "weekly.csv"))
    r.wait("check.failed")
    assert f"{r.say('in_english')} the disk is full." in r.now["words"] and r.say("check.anyway") not in r.now["buttons"]
    r.press("system.again")
    r.wait("check.caution")


def test_a_bug_in_the_check_has_what_a_report_needs(reader, answers, tmp_path):
    answers += [lambda: 1 / 0]
    r = reader(own=["weekly.csv", *COLUMNS])
    r.to_data()
    r.file(keep(tmp_path, "weekly.csv"))
    r.choose()
    r.page.do("press", r.say("data.save"))                     # read below: the details are Python's own words
    now = r.page.do("wait", r.say("check.failed"))
    assert r.say("bug", address=ISSUES) in now["words"] and now["links"][ISSUES] == ISSUES
    assert any(line.startswith("Details:") and "ZeroDivisionError" in line for line in now["words"])


# ---------------------------------------------------------------- screen 5

@pytest.fixture
def last(reader, monkeypatch, tmp_path) -> Callable[..., Reader]:
    """The last screen of a wizard that finds a setup. ``own``, ``body``: the setup's data."""
    def one(lang: str = "en", own: Iterable[str] = (), body: bytes = CSV, setup: dict = SETUP, **settings) -> Reader:
        w = Wizard(tmp_path / "top" / "my models").connect()
        w.upload("weekly.csv", body)
        assert w.post("configs", **setup, replace=True)["saved"]
        w.close()
        return reader(lang, own, **settings)
    return one


def test_a_setup_that_is_there_opens_its_last_screen(last, reader, tmp_path):
    r = last()
    assert (r.now["heading"], r.now["focus"]) == (r.say("dashboard.title"), "heading")
    assert r.now["done"] == {r.say(f"step.{step}"): "tick" for step in STEPS[:3]}
    named = reader(csv=keep(tmp_path, "weekly.csv"))           # with a file it is about that file
    assert named.now["heading"] == named.say("about.title")


@pytest.mark.parametrize("lang", LANGUAGES)
def test_the_first_time_it_has_an_example_and_the_commands(last, lang):
    r = last(lang)
    r.wait("dashboard.fit.several")
    commands = [line for line in r.now["words"] if line.startswith("rapid-mmm-fit")]
    assert [command.split()[0] for command in commands] == ["rapid-mmm-fit-hb", "rapid-mmm-fit-pymc"]
    assert all(str(r.w.out) in command for command in commands)
    for key in ("example.what", "fit.several", "fit.time", "fit.no_holdout", "apps.all"):
        assert r.shows(f"dashboard.{key}") == 1, key
    assert r.shows("dashboard.fit.then", command=wizard.command(r.w.out)) == 1
    assert r.shows("dashboard.fit.configs", folder=str(r.w.out / "configs")) == r.shows("dashboard.finish.what",
                                                                                        folder=str(r.w.out)) == 1
    links = r.now["links"]
    assert links[r.say("dashboard.fit.holdout")] == door.LINKS["holdout"]
    assert links[r.say("dashboard.releases")] == door.LINKS["releases"]
    r.press("dashboard.example.open")
    [opened] = r.now["opened"]
    assert re.fullmatch(rf"/dashboard/[\w-]{{43}}/\?lang={lang}", opened) and r.say("dashboard.own.open") not in links


@pytest.mark.parametrize("lang", LANGUAGES)
def test_a_dashboard_says_how_it_is_coming_along(last, monkeypatch, lang):
    slow = Slow(refuse)
    monkeypatch.setitem(door.SLOW, "example", slow)
    r = last(lang, own=["the disk is full.", "nothing more fits on it.", "make room, then try again.",
                        "a line for the terminal"])
    r.do("later")
    assert r.shows("dashboard.preparing") == 1 and not r.shows("dashboard.failed")
    slow.may_end.set()
    r.wait("dashboard.failed")
    assert (f"{r.say('in_english')} " if lang != "en" else "") + "the disk is full." in r.now["words"]
    assert r.heard()[-1] == r.say("dashboard.failed")
    build_at_once(monkeypatch, "a line for the terminal")
    r.press("dashboard.example.open")                          # a new click tries again
    r.do("wait", "a line for the terminal")
    assert not r.shows("dashboard.failed") and not r.shows("dashboard.preparing")


@pytest.mark.parametrize("lang", LANGUAGES)
def test_after_a_fit_the_own_dashboard_comes_first(last, lang):
    """Somebody goes to the terminal, fits a model, and comes back to the page."""
    r = last(lang)
    r.wait("dashboard.fit.several")
    r.w.fit("pymc")
    r.do("back")
    r.wait("dashboard.own.what", models="PyMC-Marketing")
    assert r.shows("dashboard.fit.one") == 1
    assert [line.split()[0] for line in r.now["words"] if line.startswith("rapid-mmm-fit")] == ["rapid-mmm-fit-hb"]
    r.press("dashboard.own.open")
    [opened] = r.now["opened"]
    assert r.w.server.dashboards[opened.partition("?")[0]] == "own"
    assert r.say("dashboard.example.open") in r.now["links"]


def test_once_all_is_fitted_it_still_says_that_no_weeks_are_held_back(last):
    r = last()
    r.w.fit("hb", "business_c/hb_before")
    r.w.fit("pymc")
    r.do("back")
    r.wait("dashboard.own.what", models="hb, PyMC-Marketing")
    assert r.shows("dashboard.fit.no_holdout") == 1 and not any(line.startswith("rapid-mmm-fit") for line in r.now["words"])


def test_a_setup_that_holds_weeks_back_isnt_told_it_doesnt(last):
    r = last()
    r.wait("dashboard.fit.several")
    config = r.w.out / "configs" / "hb.json"
    config.write_text(json.dumps(json.loads(config.read_text(encoding="utf-8")) | {"holdout": 8}), encoding="utf-8")
    r.do("back")
    assert r.shows("dashboard.fit.several") == 1 and not r.shows("dashboard.fit.no_holdout")


def test_the_own_dashboards_failure_is_said(last, monkeypatch):
    monkeypatch.setitem(door.SLOW, "own", refuse)
    r = last(own=["the disk is full.", "nothing more fits on it.", "make room, then try again."])
    r.w.fit("pymc")
    r.do("back")
    r.wait("dashboard.failed")
    assert r.shows("dashboard.failed") == 1


def test_a_fit_that_cant_be_read_is_said_beside_the_example(last):
    r = last()
    r.w.fit("pymc")
    (r.w.out / "pymc" / "model_info.json").write_text("{", encoding="utf-8")
    r.page.do("back")                                          # read below: the reason is the program's own
    now = r.page.do("wait", r.say("dashboard.failed"))
    assert r.say("dashboard.example.open") in now["links"] and r.say("dashboard.own.open") not in now["links"]
    assert "JSON" in now["words"][now["words"].index(r.say("dashboard.failed")) + 1]


@pytest.mark.parametrize("lang", LANGUAGES)
def test_the_commands_wait_for_the_system_check(last, monkeypatch, lang):
    slow = Slow(lambda: computer())
    monkeypatch.setitem(door.SLOW, "doctor", slow)
    r = last(lang)
    r.wait("system.checking", engine=r.say("system.hb"))
    assert r.shows("system.running") == 1 and not any(line.startswith("rapid-mmm-fit") for line in r.now["words"])
    slow.may_end.set()
    r.wait("dashboard.fit.no_engine")
    r.press("dashboard.fit.to_system")
    assert r.now["heading"] == r.say("system.title")


@pytest.mark.parametrize("lang", LANGUAGES)
@pytest.mark.parametrize("columns", [["TV spend"], ["TV spend", "Ad's cost"]], ids=len)
def test_robyn_says_which_names_it_cant_read(last, monkeypatch, lang, columns):
    monkeypatch.setitem(door.SLOW, "doctor", lambda server, progress: computer("robyn"))
    channels = {column: f"c{i}" for i, column in enumerate(columns)}
    lines = [["date", "revenue", *columns], ["2023-01-02", "1000", *"5" * len(columns)],
             ["2023-01-09", "1100", *"6" * len(columns)]]
    r = last(lang, body="\n".join(map(",".join, lines)).encode(),
             setup=SETUP | {"roles": SETUP["roles"] | {"channels": channels}})
    comma = i18n.catalogue(lang)["format"]["list"]["comma"]
    r.wait("dashboard.fit.robyn", n=len(columns), names=comma.join(columns), example="TV_spend")
    assert not any(line.startswith("rapid-mmm-fit") for line in r.now["words"])
    assert not any(r.shows(f"dashboard.fit.{key}") for key in ("one", "several", "time"))


@pytest.mark.parametrize("lang", LANGUAGES)
def test_a_name_robyn_cant_read_leaves_the_other_engines_command(last, monkeypatch, lang):
    monkeypatch.setitem(door.SLOW, "doctor", lambda server, progress: computer("hb", "robyn"))
    r = last(lang, body=b"date,revenue,TV spend\n2023-01-02,1000,5\n2023-01-09,1100,6\n",
             setup=SETUP | {"roles": SETUP["roles"] | {"channels": {"TV spend": "TV"}}})
    r.wait("dashboard.fit.robyn", n=1, names="TV spend", example="TV_spend")
    assert [line.split()[0] for line in r.now["words"] if line.startswith("rapid-mmm-fit")] == ["rapid-mmm-fit-hb"]
    assert r.shows("dashboard.fit.one") == 1 and not r.shows("dashboard.fit.several")


@pytest.mark.parametrize("lang", LANGUAGES)
@pytest.mark.parametrize("windows, where", [(True, {"en": "in PowerShell", "fr": "dans PowerShell"}),
                                            (False, {"en": "in a terminal", "fr": "dans un terminal"})], ids=["windows", "elsewhere"])
def test_the_page_says_where_its_commands_work(last, monkeypatch, lang, windows, where):
    """One that starts with & only works in PowerShell."""
    monkeypatch.setattr(door, "on_windows", lambda: windows)
    profile.save({"ai_apps": ["claude"], "ai_use": "desktop"})
    r = last(lang)
    r.wait("dashboard.fit.several")
    assert sum(where[lang] in line for line in r.now["words"]) == 2


@pytest.mark.parametrize("lang", LANGUAGES)
@pytest.mark.parametrize("apps, use, connects, says", [
    ([], "", [], ["apps.all"]),
    (["none"], "", [], ["apps.all"]),
    (["claude", "cursor", "gemini"], "both", ["claude-desktop", "antigravity", "cursor"], ["apps.example"]),
    (["chatgpt", "copilot"], "desktop", [], ["apps.all", "apps.chatgpt"]),
    (["claude"], "web", [], []),
], ids=["nothing", "none", "three", "by hand", "web"])
def test_the_apps_are_the_ones_from_the_first_screen(last, lang, apps, use, connects, says):
    profile.save({"ai_apps": apps, "ai_use": use})
    r = last(lang)
    assert {line for line in r.now["words"] if line.startswith("rapid-mmm connect")} == {f"rapid-mmm connect {app}"
                                                                                         for app in connects}
    for key in ("apps.all", "apps.example", "apps.chatgpt"):
        assert r.shows(f"dashboard.{key}") == (key in says), key
    assert r.shows("dashboard.apps.none", app="Microsoft Copilot") == ("copilot" in apps)
    assert r.shows("about.web_only") == (use == "web") and r.now["links"][r.say("dashboard.apps.how")] == door.LINKS["apps"]


# ---------------------------------------------------------------- the question box

def post(r: Reader) -> tuple[str, str]:
    """The title and the text that GitHub's form opens with."""
    [address] = r.now["opened"]
    assert address.startswith(f"{door.LINKS['question']}&")
    given = parse_qs(urlsplit(address).query)
    return given["title"][0], given.get("body", [""])[0]


@pytest.mark.parametrize("lang", LANGUAGES)
def test_a_question_goes_to_githubs_form_with_nothing_private(reader, tmp_path, lang):
    """What it adds is in English, for those who read it there."""
    profile.save({"name": NAME, "email": EMAIL})
    lines = added("Your data")
    r = reader(lang, own=["client.csv", *COLUMNS, *lines])
    r.to_data()
    r.file(keep(tmp_path, "client.csv"))
    r.press("stuck")
    assert (r.now["box"][0], r.now["focus"], r.now["labels"]["ask-question"]) == (r.say("ask.title"), "ask-question",
                                                                                  r.say("ask.question"))
    r.do("type", "ask-question", " Which column? ")
    r.do("type", "ask-details", "I have two.")
    r.press("ask.go")
    assert post(r) == ("Which column?", "\n\n".join(["I have two.", "\n".join(lines)]))
    assert (r.now["box"], r.now["focus"]) == (None, "stuck-wide")


def test_a_question_needs_words_and_can_be_left(reader):
    r = reader(own=added("About you"))
    r.press("stuck")
    r.press("ask.go")
    assert (r.now["wrong"], r.now["focus"], r.shows("ask.empty"), r.now["opened"]) == (["ask-question"], "ask-question", 1, [])
    assert r.do("type", "ask-question", "Why")["wrong"] == [] and r.now["focus"] == "ask-question"
    for leave in (["press", r.say("ask.cancel")], ["escape"]):
        r.do(*leave)
        assert (r.now["box"], r.now["focus"]) == (None, "stuck-wide")
        assert r.press("stuck")["fields"]["ask-question"] == "Why"                         # what was typed is kept


def test_each_line_it_adds_can_be_taken_out(reader):
    lines = added("About you")
    r = reader(own=lines)
    r.press("stuck")
    for i in range(4):
        assert [line for line in r.now["box"] if line in lines] == lines[i:]
        r.press("ask.remove")
    assert r.now["focus"] == "ask-details" and not r.shows("ask.added")
    r.do("type", "ask-question", "Why?")
    r.press("ask.go")
    assert post(r) == ("Why?", "")


@pytest.mark.parametrize("blocks", [(), ("clipboard",)], ids=["may copy", "may not"])
def test_a_text_too_long_for_an_address_is_copied(reader, blocks):
    r = reader(own=added("About you"), blocks=blocks)
    r.press("stuck")
    r.do("type", "ask-question", "Why?")
    r.do("type", "ask-details", "é" * 1000)                    # six characters each in an address
    r.press("ask.go")
    assert post(r) == ("Why?", "") and r.now["box"] and r.now["fields"]["ask-details"] == "é" * 1000
    assert r.shows("ask.copied") == len(r.now["copied"]) == (0 if blocks else 1)
    assert not r.now["copied"] or r.now["copied"][0].startswith("é" * 1000 + "\n\nStep: About you\n")
