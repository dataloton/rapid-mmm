"""`rapid-mmm wizard`: what the command starts, prints, opens and returns, and
when it opens by itself (docs/design/setup_wizard.md, section 1). Who may talk
to its server is in test_wizard_door.py.
"""
from __future__ import annotations

import http.client
import json
import os
import re
import subprocess
import sys
import threading
import webbrowser
from pathlib import Path
from types import SimpleNamespace

import pytest

from rapid_mmm import cli, errors
from rapid_mmm.cli import common, sample, wizard
from rapid_mmm.errors import UserFileNotFoundError, UserRuntimeError, UserValueError
from rapid_mmm.wizard import door

ADDRESS = re.compile(r"http://127\.0\.0\.1:(\d+)/#key=([A-Za-z0-9_-]{43})")


def on(monkeypatch, system: str, display: str = "") -> None:
    """This computer runs another system, with or without a display."""
    monkeypatch.setattr(errors, "platform_name", lambda: system)
    for name in ("DISPLAY", "WAYLAND_DISPLAY", "BROWSER"):
        monkeypatch.delenv(name, raising=False)
    if display:
        monkeypatch.setenv(display, ":0")


@pytest.fixture(autouse=True)
def a_window_can_open(monkeypatch):
    """As on anybody's own computer. The Linux machines that run the tests have no display."""
    monkeypatch.setenv("DISPLAY", ":0")


@pytest.fixture
def started(monkeypatch, tmp_path):
    """Every server the command starts. Each waits until the browser was
    asked to open (or not at all with --no-open), then ends as ``ends`` says."""
    servers, opened = [], threading.Event()

    class Quick(door.Server):
        ends: str | type[BaseException] = "finished"
        waits = True

        def __init__(self, *args):
            super().__init__(*args)
            self.opened = []
            servers.append(self)

        def run(self):
            if Quick.waits:
                assert opened.wait(10)
            if isinstance(Quick.ends, str):
                return Quick.ends
            raise Quick.ends

    def browser(address):
        servers[-1].opened.append(address)
        opened.set()
        return True

    monkeypatch.setattr(door, "Server", Quick)
    monkeypatch.setattr(webbrowser, "open_new_tab", browser)
    monkeypatch.chdir(tmp_path)
    servers_and = type("Started", (), {"servers": servers, "Quick": Quick})
    return servers_and


def test_it_prints_the_address_and_opens_it_in_the_browser(started, capsys, tmp_path):
    assert cli.main(["wizard"]) == 0
    out, (server,) = capsys.readouterr().out, started.servers
    printed = ADDRESS.search(out)
    assert server.opened == [printed[0]] and int(printed[1]) == server.server_port
    assert (server.out, server.csv) == (tmp_path / "rapid-mmm-models", None)
    assert str(tmp_path / "rapid-mmm-models") in out
    assert not list(tmp_path.iterdir())               # starting it makes nothing


def test_no_open_only_prints_the_address(started, capsys):
    started.Quick.waits = False
    assert cli.main(["wizard", "--no-open"]) == 0
    assert ADDRESS.search(capsys.readouterr().out) and started.servers[0].opened == []


@pytest.mark.parametrize("answer", [False, webbrowser.Error("no browser"), OSError("no display")], ids=repr)
def test_it_says_so_when_no_browser_opens(monkeypatch, capsys, answer):
    def browser(address):
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(webbrowser, "open_new_tab", browser)
    wizard.open_browser("http://127.0.0.1:1/#key=x")
    assert capsys.readouterr().out.strip()
    monkeypatch.setattr(webbrowser, "open_new_tab", lambda address: True)
    wizard.open_browser("http://127.0.0.1:1/#key=x")
    assert capsys.readouterr().out == ""


def test_no_browser_is_started_where_no_window_can_open(monkeypatch, capsys):
    """On a server, Python would start a text browser such as w3m, in the terminal that the wizard runs in."""
    asked = []
    monkeypatch.setattr(webbrowser, "open_new_tab", asked.append)
    on(monkeypatch, "linux")
    wizard.open_browser("http://127.0.0.1:1/#key=x")
    assert not asked and capsys.readouterr().out.strip()


@pytest.mark.parametrize("ends", ["finished", "idle", KeyboardInterrupt], ids=str)
def test_every_way_it_stops_is_a_normal_end(started, capsys, ends):
    started.Quick.ends = ends
    assert cli.main(["wizard"]) == 0
    said = capsys.readouterr().out
    assert wizard.ENDS["stopped" if ends is KeyboardInterrupt else ends] in said
    assert "\nMade: " in said and "\nNext: " in said
    assert started.servers[0].socket.fileno() == -1   # nothing is left listening


def test_a_copy_made_in_the_page_is_named_at_the_end(started, capsys, tmp_path):
    real = started.Quick.run
    started.Quick.run = lambda self: self.stored.append(tmp_path / "uploads" / "weekly.csv") or real(self)
    assert cli.main(["wizard"]) == 0
    assert str(tmp_path / "uploads" / "weekly.csv") in capsys.readouterr().out


def test_a_file_named_on_the_command_line_is_used_where_it_is(started, tmp_path):
    data = tmp_path / "my weekly.csv"
    data.write_bytes(b"date,revenue\r\n")
    assert cli.main(["wizard", "my weekly.csv", "--out", "my models"]) == 0
    assert (started.servers[0].csv, started.servers[0].out) == (data, tmp_path / "my models")
    assert {p.name: p.read_bytes() for p in tmp_path.iterdir()} == {"my weekly.csv": b"date,revenue\r\n"}


def test_it_opens_in_the_language_of_the_setup_unless_another_is_asked_for(started, tmp_path):
    (tmp_path / "models").mkdir()
    (tmp_path / "models" / "workspace.json").write_text('{"language": "fr"}', encoding="utf-8")
    for asked in ([], ["--lang", "en"]):
        assert cli.main(["wizard", "--out", "models", *asked]) == 0
    assert [server.lang for server in started.servers] == ["fr", "en"]


@pytest.mark.parametrize("name", ["nowhere.csv", "."])
def test_a_file_that_is_not_there_stops_before_the_server_starts(started, name):
    with pytest.raises(UserFileNotFoundError) as e:
        cli.main(["wizard", name])
    assert "rapid-mmm init" not in e.value.message and not started.servers


@pytest.mark.parametrize("option", ["--host", "--bind", "--port", "--address"])
def test_nobody_can_choose_the_address(started, option):
    with pytest.raises(UserValueError):
        cli.main(["wizard", option, "0.0.0.0"])
    assert not started.servers


def test_a_port_that_cannot_be_opened_is_explained(monkeypatch, tmp_path):
    def refuse(*args):
        raise OSError(13, "Permission denied")

    monkeypatch.setattr(door, "Server", refuse)
    monkeypatch.chdir(tmp_path)
    with pytest.raises(UserRuntimeError):
        cli.main(["wizard", "--no-open"])


# ---------------------------------------------------------------- the first time

@pytest.fixture
def first(started, monkeypatch):
    """Somebody at a terminal, in a folder where nothing is set up."""
    monkeypatch.delenv("MMM_MODELS", raising=False)
    monkeypatch.delenv("MMM_DATA_DIR", raising=False)
    monkeypatch.setattr(common, "at_terminal", lambda: True)
    # What start does at any other time, without the half minute it takes.
    monkeypatch.setattr(sample, "doctor", SimpleNamespace(
        gather=dict, brief=lambda facts: ("this computer", []), core_works=lambda facts: True))
    monkeypatch.setattr(sample, "show", lambda: print("the sample") or ([], []))
    return started


@pytest.mark.parametrize("argv", [[], ["start"]], ids=["rapid-mmm", "start"])
def test_the_first_time_it_opens_by_itself_and_says_so(first, capsys, tmp_path, argv):
    assert not cli.main(argv)
    said, (server,) = capsys.readouterr().out, first.servers
    told, stops, ended = said.partition(wizard.HOW_IT_STOPS)
    assert re.search(rf"\n\n  {ADDRESS.pattern}\n\n", told)[0].strip() == server.address
    assert server.opened == [server.address] and "rapid-mmm --help" in told
    assert stops and wizard.ENDS["finished"] in ended and "New here?" not in said and "the sample" not in said
    assert (server.out, server.csv) == (tmp_path / common.DEFAULT_OUT, None) and not list(tmp_path.iterdir())


@pytest.mark.parametrize("argv", [[], ["start"]], ids=["rapid-mmm", "start"])
@pytest.mark.parametrize("why", [
    "nobody there", "no display", "MMM_MODELS", "MMM_DATA_DIR", "workspace.json", "models.json", "no address"])
def test_any_other_time_both_do_what_they_always_did(first, monkeypatch, capsys, tmp_path, argv, why):
    assert common.first_time()
    if why == "nobody there":
        monkeypatch.setattr(common, "at_terminal", lambda: False)
    elif why == "no display":
        on(monkeypatch, "linux")
    elif why.startswith("MMM_"):
        monkeypatch.setenv(why, str(tmp_path))
    elif why == "no address":
        monkeypatch.setattr(door, "Server", lambda *args: (_ for _ in ()).throw(OSError(13, "Permission denied")))
    else:
        (tmp_path / common.DEFAULT_OUT).mkdir()
        (tmp_path / common.DEFAULT_OUT / why).write_text("{}", encoding="utf-8")
    assert common.first_time() == (why == "no address")
    assert not cli.main(argv)
    said = capsys.readouterr().out
    assert not first.servers and "wizard is opening" not in said
    assert ("the sample" if argv else "New here? Run: rapid-mmm start") in said


@pytest.mark.parametrize("argv", [["--help"], ["-h"], ["help"], ["--version"], ["sample"], ["start", "--help"]], ids=" ".join)
def test_whoever_asks_for_something_else_gets_that(first, capsys, argv):
    try:
        assert not cli.main(argv)
    except SystemExit as done:                         # argparse ends a command's own --help
        assert not done.code
    assert capsys.readouterr().out and not first.servers


@pytest.mark.parametrize("system,display,opens", [
    ("win32", "", True), ("darwin", "", True), ("linux", "", False),
    ("linux", "DISPLAY", True), ("linux", "WAYLAND_DISPLAY", True), ("linux", "BROWSER", True)])
def test_a_window_needs_a_display_on_linux(monkeypatch, system, display, opens):
    on(monkeypatch, system, display)
    assert common.browser_window() == opens


def test_only_a_terminal_that_somebody_sees_is_one(monkeypatch, tmp_path):
    """Windows calls NUL a terminal too, so a scheduled task would look like a person."""
    person, program = (type("Input", (), {"isatty": lambda self, answer=answer: answer})() for answer in (True, False))
    closed = (tmp_path / "log.txt").open("w")
    closed.close()
    get, put = os.pipe()
    with open(os.devnull, "w") as nowhere, open(put, "w") as piped, open(get), (tmp_path / "out.txt").open("w") as kept:
        monkeypatch.setattr(sys, "stdin", person)
        for out in (None, closed, nowhere, piped, kept):
            monkeypatch.setattr(sys, "stdout", out)
            assert not common.at_terminal()
        monkeypatch.setattr(os, "get_terminal_size", lambda of: os.terminal_size((80, 24)))
        for given, answer in ((person, True), (program, False), (None, False)):
            monkeypatch.setattr(sys, "stdin", given)
            assert common.at_terminal() == answer


def test_the_command_that_opens_it_again_names_the_folder_only_when_it_has_to(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    assert wizard.command(tmp_path / common.DEFAULT_OUT) == "rapid-mmm wizard"
    assert wizard.command(tmp_path / "my models") == f'rapid-mmm wizard --out "{tmp_path / "my models"}"'


# ---------------------------------------------------------------- the real thing

def test_the_installed_command_from_start_to_finish(tmp_path):
    """A real process, from a folder with a space in its name: it prints the
    address at once, answers the page, and ends when the page is finished."""
    folder = tmp_path / "a folder"
    folder.mkdir()
    env = os.environ | {"PYTHONPATH": str(Path(cli.__file__).parents[2]), "PYTHONUTF8": "1"}
    command = subprocess.Popen(
        [sys.executable, "-c", "from rapid_mmm import commands; commands.rapid_mmm()", "wizard", "--no-open"],
        cwd=folder, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True, encoding="utf-8")
    watchdog = threading.Timer(60, command.kill)      # a hang fails the test in a minute
    watchdog.start()
    try:
        found = next(m for m in map(ADDRESS.search, command.stdout) if m)
        port, key = int(found[1]), found[2]

        def ask(action: str, body: dict, **token) -> dict:
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
            conn.request("POST", f"/api/{action}", json.dumps(body), {
                "Origin": f"http://127.0.0.1:{port}", "Content-Type": "application/json", **token})
            answer = conn.getresponse()
            assert answer.status == 200
            return json.loads(answer.read())

        token = {door.TOKEN_HEADER: ask("session", {"key": key})["token"]}
        assert ask("state", {}, **token)["folder"] == str(folder / "rapid-mmm-models")
        ask("finish", {}, **token)
        out, err = command.communicate(timeout=30)
    finally:
        watchdog.cancel()
        command.kill()
        command.wait()
    assert (command.returncode, err) == (0, "")
    assert "\nMade: " in out and key not in out and not list(folder.iterdir())
