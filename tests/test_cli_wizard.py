"""`rapid-mmm wizard`: what the command starts, prints, opens and returns
(docs/design/setup_wizard.md, section 1). Who may talk to its server is in
test_wizard_door.py.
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

import pytest

from rapid_mmm import cli
from rapid_mmm.cli import wizard
from rapid_mmm.errors import UserFileNotFoundError, UserRuntimeError, UserValueError
from rapid_mmm.wizard import door

ADDRESS = re.compile(r"http://127\.0\.0\.1:(\d+)/#key=([A-Za-z0-9_-]{43})")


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
