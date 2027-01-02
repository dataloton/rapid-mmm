"""The setup wizard's page: the frame around the screens and screen 1
(docs/design/setup_wizard.md, sections 2, 3 and 6). The real page from the
real server, in a stand-in browser (tests/js/wizard_page.js); pictures and
layout are checked by eye.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from dashboard_helpers import node  # noqa: F401  (a fixture)
from wizard_helpers import Wizard, computer, refuse, say, wait_longer

from rapid_mmm import i18n
from rapid_mmm.cli import wizard
from rapid_mmm.errors import ISSUES, UserValueError, user_data_dir
from rapid_mmm.wizard import door, profile

PAGE = Path(door.__file__).parent / "page"
LANGUAGES = list(i18n.LANGUAGES)
NAME, EMAIL = "Zoé Quintal", "zoe.quintal@example.com"
APPS = ["Claude", "ChatGPT", "Gemini / Antigravity", "Microsoft Copilot", "Cursor"]


@pytest.fixture(autouse=True)
def patient(monkeypatch):
    wait_longer(monkeypatch)
    monkeypatch.setitem(door.SLOW, "doctor", lambda server, say: computer("hb", "pymc"))        # screen 2 starts it


@pytest.fixture
def start(tmp_path):
    """Start the wizard, as often as a test wants: ``start(lang="fr")``."""
    started = []

    def one(**settings) -> Wizard:
        started.append(Wizard(tmp_path / "models", **settings))
        return started[-1]
    yield one
    for w in started:
        w.close()


NEXT, SKIP, DELETE = (["press", say("en", f"about.{what}")] for what in ("next", "skip", "delete"))


# ---------------------------------------------------------------- the texts

def test_the_page_uses_every_text_and_has_no_other():
    """A key is written out in a script or in the server, or made from a step,
    a column's role or a refusal's code (`step.${id}`). The findings' keys are
    in test_wizard_findings.py, their words on the page in test_wizard_screens.py."""
    source = "".join(p.read_text(encoding="utf-8") for p in PAGE.glob("*.js"))
    plain = {*re.findall(r'"([a-z0-9_.]+)"', source), *door.WAITING.values()}
    made = {"".join("[a-z0-9_]+" if part.startswith("${") else re.escape(part) for part in re.split(r"(\$\{[^}]*\})", s)
                    if part)
            for s in re.findall(r"`((?:[a-z0-9_.]|\$\{[^}]*\})+)`", source)} - {"[a-z0-9_]+"}
    made |= {rf"lost\.[a-z_]+\.{part}" for part in ("why", "next") if f"`${{key}}.{part}`" in source}
    keys = {k.removeprefix("wizard.") for k in i18n.catalogue("en")["messages"] if k.startswith("wizard.")}
    assert len(keys) > 400 and len(made) > 10
    unused = {k for k in keys if k not in plain and not any(re.fullmatch(m, k) for m in made)}
    assert {k for k in unused if not k.startswith("finding.")} == set()
    assert {k for k in re.findall(r'\b(?:t|rich)\("([^"]+)"', source) if k not in keys} == set()


@pytest.mark.parametrize("lang, browser, kept, opens", [
    ("fr", ["en-US"], None, "fr"),                 # --lang, or the models folder's
    ("fr", ["fr"], "en", "en"),                    # chosen in the menu before a reload
    (None, ["fr-CA", "en"], None, "fr"),
    (None, ["de-DE", "FR-ca"], None, "fr"),        # the first one the page has
    (None, ["de-DE"], None, "en"),
    (None, [], "xx", "en"),
])
def test_the_language_it_opens_in(node, start, lang, browser, kept, opens):  # noqa: F811
    steps = [["remember", "language", kept], ["reload"]] if kept else []
    assert start(lang=lang).visit(node, *steps, browser=browser)[-1]["lang"] == opens


def test_the_menu_changes_every_word_and_nothing_typed(node, start):  # noqa: F811
    typed = [["type", "name", NAME], ["tick", "cursor"], ["tick", "both"]]
    before, after = start().visit(node, *typed, ["choose", "language", "fr"])[-2:]
    assert (after["lang"], after["heading"], after["title"]) == ("fr", say("fr", "about.title"), say("fr", "tab"))
    assert (after["fields"], after["ticked"]) == (before["fields"], before["ticked"]) == (
        {"name": NAME, "email": ""}, ["cursor", "both"])
    assert set(before["words"]) & set(after["words"]) <= {*APPS}


# ---------------------------------------------------------------- the frame

def test_the_key_leaves_the_address_and_a_reload_keeps_the_place(node, start):  # noqa: F811
    first, moved, again = start().visit(node, SKIP, ["reload"])
    assert (first["address"], first["step"], first["focus"]) == ("/", say("en", "step.about"), "heading")
    for page in (moved, again):
        assert (page["heading"], page["step"], page["focus"]) == (
            say("en", "system.title"), say("en", "step.system"), "heading")
    assert "/api/session" in first["asked"] and "/api/session" not in again["asked"]


def test_only_finished_steps_can_be_opened_again(node, start):  # noqa: F811
    assert start().visit(node, SKIP, ["press", say("en", "step.about")])[-1]["heading"] == say("en", "about.title")
    for steps, later in (([], "system"), ([SKIP], "data")):
        with pytest.raises(AssertionError, match="no button or link says"):
            start().visit(node, *steps, ["press", say("en", f"step.{later}")])


def test_what_has_the_focus_never_hides_under_a_bar(node, start):  # noqa: F811
    """The browser scrolls no further than the page tells it to. The stand-in's bars are 70 and 130 pixels high."""
    top, _, bottom = start().visit(node)[0]["free"].split()
    assert int(top.removesuffix("px")) > 70 and int(bottom.removesuffix("px")) > 130


def cut(w: Wizard) -> str:
    return w.server.address[:-5]


def no_key(w: Wizard) -> str:
    return w.server.address.partition("#")[0]


def used(w: Wizard) -> str:
    w.connect()
    return w.server.address


@pytest.mark.parametrize("lang", LANGUAGES)
@pytest.mark.parametrize("code, address", [("incomplete", cut), ("not_connected", no_key), ("used", used), ("stopped", None)])
def test_a_page_that_cant_go_on_says_why_in_its_language(node, start, lang, code, address):  # noqa: F811
    w = start(lang=lang)
    steps = [] if address else [["finish"], ["press", say(lang, "about.next")]]
    page = w.visit(node, *steps, browser=[lang], address=address and address(w))[-1]
    command = wizard.command(w.out) if code == "stopped" else "rapid-mmm wizard"          # the others never heard the folder
    values = {"command": command} if "{command}" in i18n.catalogue("en")["messages"][f"wizard.lost.{code}.next"]["text"] else {}
    assert page["words"][-3:] == [
        say(lang, f"lost.{code}"), f"{say(lang, 'why')} {say(lang, f'lost.{code}.why')}",
        f"{say(lang, 'what_to_do')} {say(lang, f'lost.{code}.next', **values)}"]
    assert page["focus"] == "heading" and not page["fields"]


def test_every_refusal_with_a_code_has_its_text_on_the_page():
    """In place of the screen, at its top, or in the box about files that are
    there already. test_wizard_screens.py shows each of them."""
    codes = {code for file in Path(i18n.__file__).parent.rglob("*.py")
             for code in re.findall(r'code="(\w+)"', file.read_text(encoding="utf-8"))}
    keys = {k.removeprefix("wizard.") for k in i18n.catalogue("en")["messages"]}
    lost = {code for code in codes if f"lost.{code}" in keys}
    assert lost == {"used", "incomplete", "not_connected"}
    assert all(f"lost.{code}.{part}" in keys for code in lost for part in ("why", "next"))
    assert len(codes) > 20 and {code for code in codes - lost if f"refused.{code}" not in keys} == {"exists"}


def test_what_only_the_wizard_can_say_is_marked_as_english(node, start, monkeypatch):  # noqa: F811
    monkeypatch.setattr(profile, "save", refuse)
    for lang, before in (("en", ""), ("fr", say("fr", "in_english") + " ")):
        page = start(lang=lang).visit(node, ["type", "name", NAME], ["press", say(lang, "about.next")])[-1]
        at = page["words"].index(f"{before}the disk is full.")
        assert page["words"][at + 1:at + 3] == [f"{say(lang, 'why')} nothing more fits on it.",
                                                f"{say(lang, 'what_to_do')} make room, then try again."]
        assert (page["focus"], page["fields"]["name"], page["heading"]) == ("told", NAME, say(lang, "about.title"))


@pytest.mark.parametrize("lang", LANGUAGES)
def test_a_bug_shows_what_its_report_needs_and_nothing_about_the_person(node, start, monkeypatch, lang):  # noqa: F811
    monkeypatch.setattr(profile, "write_text", lambda *_: 1 / 0)
    page = start(lang=lang).visit(node, ["type", "name", NAME], ["type", "email", EMAIL],
                                  ["press", say(lang, "about.next")])[-1]
    assert say(lang, "bug", address=ISSUES) in page["words"] and page["focus"] == "told"
    [log] = (user_data_dir() / "logs").iterdir()
    details = " ".join(line for line in page["words"] if line.startswith(("Details:", "Full details:")))
    assert "ZeroDivisionError" in details and log.name in details
    for told in (details, log.read_text(encoding="utf-8")):
        assert NAME not in told and EMAIL not in told


# ---------------------------------------------------------------- screen 1

def test_skipping_saves_nothing_and_forgets_nothing_typed(node, start):  # noqa: F811
    *_, skipped, back = start().visit(node, ["type", "name", NAME], ["type", "email", "not one"], SKIP,
                                      ["press", say("en", "step.about")])
    assert skipped["heading"] == say("en", "system.title") and "/api/profile" not in skipped["asked"]
    assert back["fields"] == {"name": NAME, "email": "not one"}
    assert not profile.where().exists()


def test_the_answers_are_kept_on_this_computer_and_come_back(node, start):  # noqa: F811
    steps = [["type", "name", f"  {NAME} "], ["type", "email", EMAIL], ["tick", "gemini"], ["tick", "claude"],
             ["tick", "desktop"]]
    assert start().visit(node, *steps, NEXT)[-1]["focus"] == "heading"
    kept = {"name": NAME, "email": EMAIL, "ai_apps": ["claude", "gemini"], "ai_use": "desktop"}
    assert json.loads(profile.where().read_text(encoding="utf-8")) == kept
    assert profile.where().parent == user_data_dir() and not (Path(start().out)).exists()
    [page] = start().visit(node)
    assert (page["fields"], page["ticked"]) == ({"name": NAME, "email": EMAIL}, ["claude", "gemini", "desktop"])


def test_my_details_can_be_deleted_once_they_are_kept(node, start):  # noqa: F811
    profile.save({"name": NAME, "ai_apps": ["cursor"], "ai_use": "web"})
    before, after = start().visit(node, DELETE)
    assert not profile.where().exists()
    assert (after["fields"], after["ticked"]) == ({"name": "", "email": ""}, [])
    assert after["focus"] == "deleted" and say("en", "about.deleted") in after["words"]
    assert DELETE[1] in before["words"] and DELETE[1] not in after["words"]


def test_a_wrong_address_is_told_when_the_field_is_left(node, start):  # noqa: F811
    typing, left, right = start().visit(node, ["type", "email", "zoe@"], ["leave"], ["type", "email", EMAIL])[1:]
    wrong = say("en", "about.email_wrong")
    assert (typing["wrong"], left["wrong"], right["wrong"]) == ([], ["email"], [])
    assert wrong not in typing["words"] and left["words"].count(wrong) == 1 and wrong not in right["words"]
    assert "email-wrong" in left["about"]["email"] and set(left["about"]["email"]) <= set(left["ids"])
    assert (right["focus"], right["fields"]["email"]) == ("email", EMAIL)     # still typing in the same field


def test_a_wrong_address_stops_the_button_and_links_to_the_field(node, start):  # noqa: F811
    wrong = say("en", "about.email_wrong")
    *_, stopped, linked, right, gone = start().visit(
        node, ["type", "name", NAME], ["type", "email", "zoe@"], NEXT, ["press", wrong], ["type", "email", EMAIL], NEXT)
    assert (stopped["focus"], stopped["words"].count(wrong)) == ("told", 2) and "/api/profile" not in stopped["asked"]
    assert say("en", "to_correct", n=1) in stopped["words"] and stopped["fields"] == {"name": NAME, "email": "zoe@"}
    assert linked["focus"] == "email"
    assert wrong not in right["words"] and say("en", "to_correct", n=1) not in right["words"]
    assert gone["heading"] == say("en", "system.title")


def test_none_yet_and_the_apps_exclude_each_other(node, start):  # noqa: F811
    pages = start().visit(node, ["tick", "claude"], ["tick", "cursor"], ["tick", "web"], ["tick", "none"], ["tick", "other"],
                          ["tick", "other"])
    assert [p["ticked"] for p in pages] == [
        [], ["claude"], ["claude", "cursor"], ["claude", "cursor", "web"], ["none"], ["other"], []]
    how, web_only = say("en", "about.use"), say("en", "about.web_only")
    assert [how in p["words"] for p in pages] == [False, True, True, True, False, True, False]
    assert [web_only in p["words"] for p in pages] == [False, False, False, True, False, False, False]


def test_every_field_has_a_label_and_enter_works_as_the_button(node, start):  # noqa: F811
    first, _, sent = start().visit(node, ["type", "name", NAME], ["enter"])
    labels = {field: first["labels"][field] for field in ("name", "email", "language")}
    assert labels == {"name": say("en", "about.name"), "email": say("en", "about.email"), "language": say("en", "language")}
    assert all(first["labels"].values())
    assert sent["heading"] == say("en", "system.title") and profile.read()["name"] == NAME


# ---------------------------------------------------------------- the profile

def test_only_the_wizard_reads_the_answers():
    """So none of them can be in an error log, ``doctor --report``, an export
    or a question. A report's "prepared by" line is the one exception."""
    package = Path(i18n.__file__).parent
    readers = {p.relative_to(package).as_posix() for p in package.rglob("*.py")
               if re.search(r"(?<!data_)profile\.json|\bimport profile\b|wizard\.profile", p.read_text(encoding="utf-8"))}
    assert readers == {"wizard/door.py", "wizard/profile.py", "report/data.py"}


def test_the_page_and_the_wizard_have_the_same_rules():
    source = (PAGE / "about.js").read_text(encoding="utf-8")
    assert f"const EMAIL = /^{profile.EMAIL}$/;" in source and f"const LONGEST = {profile.LONGEST};" in source
    listed = re.search(r"const APPS = \{(.*?)\};", source, re.S)[1]
    assert (*re.findall(r"(\w+): \"", listed), "other", "none") == profile.APPS
    assert re.search(r'\["desktop", "web", "both"\]\.map', source) and profile.USES == ("desktop", "web", "both")


@pytest.mark.parametrize("email", ["a@b.ca", "zoé.o'neil+mmm@exämple.co.uk"])
def test_an_address_people_can_write_to_is_kept(email):
    assert profile.save({"email": email})["email"] == profile.read()["email"] == email


@pytest.mark.parametrize("email", ["a", "a@", "@b.ca", "a@b", "a b@c.ca", "a@b.ca, c@d.ca"])
def test_another_address_is_refused_and_changes_nothing(email):
    profile.save({"name": NAME})
    with pytest.raises(UserValueError):
        profile.save({"name": "Someone else", "email": email})
    assert profile.read()["name"] == NAME


def test_the_language_chosen_stays_at_a_reload(node, start):  # noqa: F811
    assert [page["lang"] for page in start(lang="en").visit(node, ["choose", "language", "fr"], ["reload"])] == ["en", "fr", "fr"]


@pytest.mark.parametrize("given, kept", [
    ({"name": "A\r\nB\t\x00C\u0085D"}, {"name": "A B C D"}),        # one line on a report
    ({"name": "Zo\ud83d\u00e9"}, {"name": "Zo\u00e9"}),              # half a character, which no file can hold
    ({"name": "x" * 201, "email": "a@" + "b" * 200 + ".ca"}, {}),
    ({"name": 7, "ai_apps": "claude", "ai_use": ["web"]}, {}),
    ({"ai_apps": ["cursor", "claude", "claude", "unknown", 3]}, {"ai_apps": ["claude", "cursor"]}),
    ({"ai_apps": ["none", "claude"], "ai_use": "web"}, {"ai_apps": ["none"]}),
    ({"ai_apps": [], "ai_use": "web"}, {}),
    ({"name": NAME, "unknown": "x"}, {"name": NAME}),
])
def test_only_answers_the_page_can_give_are_kept(given, kept):
    blank = {"name": "", "email": "", "ai_apps": [], "ai_use": ""}
    assert profile.save(given) == profile.read() == blank | kept
    assert profile.where().exists() == bool(kept)
    assert [p.name for p in user_data_dir().iterdir()] == ([profile.FILE] if kept else [])       # no half-written copy


def test_saving_nothing_deletes_what_was_kept():
    profile.save({"name": NAME})
    profile.save({"name": " "})
    assert not profile.where().exists()
    profile.delete()                                    # nothing to delete is no error


@pytest.mark.parametrize("broken", [b"", b"{", b"[]", b"null", b"\xff\xfe", b'{"name": ["x"]}', b"[" * 100_000],
                         ids=lambda b: str(b[:12]))
def test_a_file_changed_by_hand_never_stops_the_wizard(start, broken):
    profile.where().parent.mkdir(parents=True, exist_ok=True)
    profile.where().write_bytes(broken)
    answer = start().connect().do("/api/state")
    assert answer.status == 200 and not any(answer.json["profile"].values())


@pytest.mark.parametrize("body", ["{}", '{"profile": null}', '{"profile": []}', '{"delete": "yes"}', '{"delete": 1}'])
def test_the_wizard_saves_or_deletes_only_when_asked_to(start, body):
    profile.save({"name": NAME})
    assert start().connect().ask("POST", "/api/profile", body.encode()).status == 400
    assert profile.read()["name"] == NAME
