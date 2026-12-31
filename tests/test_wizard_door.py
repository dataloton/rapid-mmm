"""Who may talk to the setup wizard's server, and what it does with a file
(docs/design/setup_wizard.md, sections 1 and 3).

Every refusal is paired with the same request accepted, so only the part the
test changes can be the reason. The tests read statuses and what is on disk,
never the wording.
"""
from __future__ import annotations

import ast
import hashlib
import http.client
import json
import re
import socket
import subprocess
import sys
import threading
import time
import unicodedata
from pathlib import Path
from typing import NamedTuple
from urllib.parse import quote

import pytest

from rapid_mmm.errors import UserValueError, user_data_dir
from rapid_mmm.wizard import door, uploads

WIZARD = Path(door.__file__).parent
TOKEN = door.TOKEN_HEADER
CSV = b"date,revenue,tv_spend\n2023-01-02,1000,50\n2023-01-09,1100,60\n"
PATIENCE = 60       # seconds to wait for what has to happen: a busy test machine can stand still for several


class Answer(NamedTuple):
    status: int
    headers: http.client.HTTPMessage
    body: bytes

    @property
    def json(self) -> dict:
        return json.loads(self.body)


class Wizard:
    """A running server, and requests whose every header a test can change."""

    def __init__(self, out: Path, **settings):
        self.out, self.token, self.ended = out, None, []
        self.server = door.Server(out, **settings)
        self.thread = threading.Thread(target=lambda: self.ended.append(self.server.run()), daemon=True)
        self.thread.start()

    def right(self, header: str) -> str:
        return {"Host": self.server.host, "Origin": self.server.origin, TOKEN: self.token}[header]

    def ask(self, method: str, path: str, body: bytes = b"", headers: dict | None = None,
            cut: int | None = None) -> Answer:
        """Send what the wizard's page would, with ``headers`` changed: None
        leaves one out, a list sends it several times. ``cut`` stops the body
        after that many bytes."""
        sent = {"Host": self.right("Host")}
        if method == "POST":
            sent |= {"Origin": self.right("Origin"), "Content-Type": "application/json",
                     "Content-Length": str(len(body)), TOKEN: self.token}
        conn = http.client.HTTPConnection(door.HOST, self.server.server_port, timeout=PATIENCE)
        try:
            conn.putrequest(method, path, skip_host=True, skip_accept_encoding=True)
            for name, value in (sent | (headers or {})).items():
                for one in value if isinstance(value, list) else [] if value is None else [value]:
                    conn.putheader(name, one)
            conn.endheaders()
            conn.sock.sendall(body[:cut])
            if cut is not None:
                conn.sock.shutdown(socket.SHUT_WR)
            r = conn.getresponse()
            return Answer(r.status, r.headers, r.read())
        finally:
            conn.close()

    def dial(self) -> socket.socket:
        """A bare connection, for what no well-behaved page does."""
        return socket.create_connection((door.HOST, self.server.server_port), timeout=PATIENCE)

    def do(self, action: str, headers: dict | None = None) -> Answer:
        """The action as the page asks for it, with ``headers`` changed."""
        body = {"/api/session": json.dumps({"key": self.server.access.key}).encode(),
                "/api/upload": CSV}.get(action, b"{}")
        own = {"Content-Type": "application/octet-stream", door.NAME_HEADER: "weekly.csv"}
        return self.ask("POST", action, body, (own if action == "/api/upload" else {}) | (headers or {}))

    def connect(self) -> "Wizard":
        answer = self.do("/api/session")
        assert answer.status == 200
        self.token = answer.json["token"]
        return self

    def upload(self, name: str, body: bytes = CSV, **change) -> Answer:
        return self.ask("POST", "/api/upload", body, {
            "Content-Type": "application/octet-stream", door.NAME_HEADER: quote(name)} | change)

    def files(self) -> dict[str, bytes]:
        """Everything under the models folder's parent, so a file written outside it shows too."""
        top = self.out.parent
        return {p.relative_to(top).as_posix(): p.read_bytes() for p in top.rglob("*") if p.is_file()}

    def close(self) -> None:
        self.server.finished.set()
        if self.thread.is_alive():       # a connection wakes the loop at once
            self.dial().close()
        self.thread.join(PATIENCE)
        self.server.server_close()
        assert not self.thread.is_alive()


def hang_up(conn: socket.socket) -> None:
    """Close with a reset, as a browser does that is stopped in the middle."""
    conn.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, b"\x01\x00\x00\x00\x00\x00\x00\x00"
                    if sys.platform != "win32" else b"\x01\x00\x00\x00")
    conn.close()


@pytest.fixture(autouse=True)
def patient(monkeypatch):
    """The wizard stops waiting for a client or a copy after a few seconds, which a busy test machine can lose."""
    monkeypatch.setattr(door.Handler, "rest_seconds", (PATIENCE, PATIENCE))
    monkeypatch.setattr(door.Server, "copy_seconds", PATIENCE)


@pytest.fixture
def fresh(tmp_path):
    """A wizard whose key nobody has used yet."""
    w = Wizard(tmp_path / "top" / "my models")
    yield w
    w.close()


@pytest.fixture
def wizard(fresh):
    """A wizard whose page is connected."""
    return fresh.connect()


# ------------------------------------------------------------ this computer only

def test_it_listens_on_127_0_0_1_and_nothing_else(fresh):
    port = fresh.server.server_port
    assert fresh.server.socket.getsockname() == ("127.0.0.1", port)
    fresh.dial().close()
    with pytest.raises(OSError):         # answered by a server bound to every address
        socket.create_connection(("127.0.0.2", port), timeout=1).close()


def test_no_other_program_can_take_its_port(fresh):
    """On Windows a second program could, by asking to reuse the address."""
    def take(port: int) -> None:
        with socket.socket() as other:
            other.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            other.bind(("127.0.0.1", port))

    take(0)
    with pytest.raises(OSError):
        take(fresh.server.server_port)


# ------------------------------------------------------------ the door

WRONG = {
    "Host": ["localhost:{port}", "127.0.0.1", "127.0.0.1:1", "[::1]:{port}", "evil.example", "evil.example:{port}",
             None, ["{right}", "evil.example"], ["evil.example", "{right}"]],
    "Origin": ["http://localhost:{port}", "https://127.0.0.1:{port}", "http://127.0.0.1", "http://127.0.0.1:1",
               "http://evil.example", "null", None, ["{right}", "http://evil.example"],
               ["http://evil.example", "{right}"]],
    TOKEN: ["", "x" * 43, "{right}x", "\u00e9", None, ["{right}", "x"], ["x", "{right}"]],
}
CASES = [pytest.param(action, header, value, id=f"{action[5:]}-{header}-{value}")
         for action in door.ACTIONS for header, values in WRONG.items() for value in values
         if (action, header) != ("/api/session", TOKEN)]       # it is what gives the token


def filled(w: Wizard, header: str, value):
    if isinstance(value, list):
        return [filled(w, header, one) for one in value]
    return value and value.format(port=w.server.server_port, right=w.right(header))


@pytest.mark.parametrize("action, header, value", CASES)
def test_an_action_needs_every_part_of_the_door(fresh, action, header, value):
    if action != "/api/session":
        fresh.connect()
    refused = fresh.do(action, {header: filled(fresh, header, value)})
    assert refused.status == 403
    assert set(refused.json["error"]) == {"what", "why", "next_step"}
    assert not fresh.files() and not fresh.server.finished.is_set()
    assert fresh.do(action).status == 200


@pytest.mark.parametrize("action", [a for a in door.ACTIONS if a != "/api/session"])
def test_nothing_works_before_the_key_is_used(fresh, action):
    for token in ("", "x" * 43, None):
        assert fresh.do(action, {TOKEN: token}).status == 403
    assert not fresh.files() and not fresh.server.finished.is_set()


@pytest.mark.parametrize("host", WRONG["Host"], ids=str)
def test_the_page_needs_the_right_address_too(fresh, host):
    assert fresh.ask("GET", "/", headers={"Host": filled(fresh, "Host", host)}).status == 403
    assert fresh.ask("GET", "/").status == 200


@pytest.mark.parametrize("action", door.ACTIONS)
def test_an_action_is_only_ever_a_post(fresh, action):
    if action != "/api/session":
        fresh.connect()
    for method in ("GET", "HEAD", "PUT", "PATCH", "DELETE", "OPTIONS"):
        assert fresh.ask(method, action).status in (405, 501), method
    assert not fresh.files() and not fresh.server.finished.is_set()
    assert fresh.do(action).status == 200


def test_every_answer_carries_the_protective_headers(wizard, monkeypatch):
    monkeypatch.setattr(door, "LARGEST_UPLOAD", 100)
    good = wizard.do("/api/state")
    large = wizard.upload("weekly.csv", b"x" * 101)
    monkeypatch.setattr(uploads, "store", lambda *a: 1 / 0)
    answers = {200: wizard.ask("GET", "/"), 400: wizard.ask("POST", "/api/state", b"[]"),
               403: wizard.do("/api/state", {TOKEN: "x"}), 404: wizard.ask("GET", "/nothing"),
               405: wizard.ask("GET", "/api/state"), 413: large, 500: wizard.do("/api/upload"),
               501: wizard.ask("PUT", "/")}
    assert {status: a.status for status, a in answers.items()} == {status: status for status in answers}
    for answer in [good, *answers.values()]:
        assert {name: answer.headers[name] for name in door.HEADERS} == door.HEADERS
        names = {name.lower() for name in answer.headers}
        assert not names & {"server", "set-cookie"} and not any(n.startswith("access-control") for n in names)


def test_the_page_policy_allows_this_server_and_nothing_else():
    policy = dict(part.strip().split(" ", 1) for part in door.HEADERS["Content-Security-Policy"].split(";"))
    assert policy["default-src"] == policy["frame-ancestors"] == policy["base-uri"] == "'none'"
    assert set(policy.values()) == {"'none'", "'self'"}


def test_the_protective_headers_are_these():
    """Written out: the test on every answer reads the server's own list, so
    a header taken off that list would go unnoticed."""
    policy = dict(part.strip().split(" ", 1) for part in door.HEADERS["Content-Security-Policy"].split(";"))
    assert policy["form-action"] == "'none'"
    assert {name: value for name, value in door.HEADERS.items() if name != "Content-Security-Policy"} == {
        "Referrer-Policy": "no-referrer", "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
        "X-Frame-Options": "DENY", "Cross-Origin-Resource-Policy": "same-origin",
        "Cross-Origin-Opener-Policy": "same-origin"}


# ------------------------------------------------------------ the one-time key

def test_the_key_sits_where_a_browser_never_sends_it(fresh, tmp_path):
    page, key = fresh.server.address.split("#key=")
    assert page == f"http://127.0.0.1:{fresh.server.server_port}/"
    assert re.fullmatch(r"[A-Za-z0-9_-]{43}", key)
    other = door.Server(tmp_path)
    other.server_close()
    assert other.access.key != key


def test_the_key_works_once(fresh):
    key = fresh.server.access.key
    fresh.connect()
    again = fresh.ask("POST", "/api/session", json.dumps({"key": key}).encode())
    assert again.status == 403 and "token" not in again.json
    assert fresh.do("/api/state").status == 200          # the page that came first goes on


@pytest.mark.parametrize("key", ["", "x" * 43, None, 7, ["{key}"], {"key": "{key}"}, "\u00e9", "\ud800"], ids=repr)
def test_a_wrong_key_is_refused_and_leaves_the_right_one_usable(fresh, key):
    assert fresh.ask("POST", "/api/session", json.dumps({"key": key}).encode()).status == 403
    assert fresh.ask("POST", "/api/session", b"{}").status == 403
    fresh.connect()


MANY = door.Server.request_queue_size       # as many as may wait at once, so none is turned away unheard


def knock(fresh) -> list[int]:
    """The answers to MANY requests with the right key, all sent at once."""
    ready, statuses = threading.Barrier(MANY), []
    body = json.dumps({"key": fresh.server.access.key}).encode()

    def one():
        ready.wait(PATIENCE)
        statuses.append(fresh.ask("POST", "/api/session", body).status)

    threads = [threading.Thread(target=one) for _ in range(MANY)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(PATIENCE)
    return sorted(statuses)


def test_only_one_of_many_at_once_gets_in(fresh):
    assert knock(fresh) == [200] + [403] * (MANY - 1)


def test_the_key_works_once_however_slowly_it_is_compared(fresh, monkeypatch):
    """Everyone who knocks has the key in hand before the first one is let in."""
    swap, same, here = door.Access.swap, door._same, threading.Barrier(MANY)

    def together(self, key):
        here.wait(PATIENCE)
        return swap(self, key)

    monkeypatch.setattr(door.Access, "swap", together)
    monkeypatch.setattr(door, "_same", lambda *a: (time.sleep(0.1), same(*a))[1])
    assert knock(fresh) == [200] + [403] * (MANY - 1)


def test_no_other_answer_holds_the_key_or_the_token(fresh):
    key = fresh.server.access.key
    fresh.connect()
    for answer in (fresh.ask("GET", "/"), fresh.ask("GET", "/wizard.js"), fresh.do("/api/state"),
                   fresh.do("/api/upload"), fresh.do("/api/state", {TOKEN: "x"})):
        said = answer.body + str(answer.headers).encode()
        assert key.encode() not in said and fresh.token.encode() not in said


# ------------------------------------------------------------ a fixed list of files

@pytest.mark.parametrize("path", door.FILES)
def test_the_files_on_the_list_are_served(fresh, path):
    file, kind = door.FILES[path]
    answer = fresh.ask("GET", path)
    assert (answer.status, answer.headers["Content-Type"], answer.body) == (200, kind, file.read_bytes())


@pytest.mark.parametrize("path", [
    "/../door.py", "/..%2fdoor.py", "/%2e%2e/door.py", "/..\\door.py", "/fonts/../wizard.js", "/fonts/",
    "/fonts/OFL.txt", "/page/index.html", "/index.html", "/door.py", "/C:/Windows/win.ini", "/etc/passwd",
    "/wizard.css?x=1", "/WIZARD.JS", "/wizard.js.", "/wizard.js::$DATA", "/api", "/api/", "/api/nothing",
    "http://127.0.0.1/", "*"])
def test_nothing_off_the_list_is_served(wizard, path):
    assert wizard.ask("GET", path).status == 404
    assert wizard.ask("POST", path, b"{}").status == 404


def test_every_file_of_the_page_is_on_the_list():
    listed = {file for file, _ in door.FILES.values()}
    assert {p for p in (WIZARD / "page").rglob("*") if p.is_file()} <= listed
    text = "".join(p.read_text(encoding="utf-8") for p in (WIZARD / "page").iterdir())
    asked = set(re.findall(r'(?:src|href)="(/[^"]*)"|url\("(/[^"]*)"\)', text))
    assert {a or b for a, b in asked} == set(door.FILES) - {"/"}


# ------------------------------------------------------------ sizes

def test_a_file_over_the_limit_is_refused_and_not_kept(wizard, monkeypatch):
    assert door.LARGEST_UPLOAD == 50 * 1024 * 1024
    monkeypatch.setattr(door, "LARGEST_UPLOAD", 1000)
    assert wizard.upload("weekly.csv", b"x" * 1001).status == 413
    assert not wizard.files()
    assert wizard.upload("weekly.csv", b"x" * 1000).status == 200


def test_a_refused_upload_gets_its_answer_while_it_is_still_being_sent(wizard, monkeypatch):
    """Closing on unread bytes resets the connection: the page would show a
    network error in place of the reason."""
    monkeypatch.setattr(door, "LARGEST_UPLOAD", 1000)
    answer = wizard.upload("weekly.csv", b"x" * (20 * door.MB))
    assert answer.status == 413 and answer.json["error"]["what"]


def test_an_answer_from_the_page_has_a_limit_too(wizard):
    def body(size: int) -> bytes:
        return b'{"x": "' + b"a" * (size - 9) + b'"}'

    assert len(body(door.LARGEST_JSON)) == door.LARGEST_JSON
    assert wizard.ask("POST", "/api/state", body(door.LARGEST_JSON + 1)).status == 413
    assert wizard.ask("POST", "/api/state", body(door.LARGEST_JSON)).status == 200


@pytest.mark.parametrize("action", ["/api/state", "/api/upload"])
@pytest.mark.parametrize("change", [
    {"Content-Length": None}, {"Content-Length": "-1"}, {"Content-Length": "+2"}, {"Content-Length": "2.0"},
    {"Content-Length": "two"}, {"Content-Length": ["2", "3"]}, {"Transfer-Encoding": "chunked"},
    {"Content-Type": None}, {"Content-Type": "text/plain"}, {"Content-Type": "multipart/form-data"}], ids=str)
def test_a_request_must_say_its_size_and_kind(wizard, action, change):
    assert wizard.do(action, change).status == 400
    assert not wizard.files()
    assert wizard.do(action).status == 200


@pytest.mark.parametrize("body", [b"", b"{", b"[]", b"null", b'"x"', b"\xff\xfe", b"[" * 60_000],
                         ids=lambda b: str(b[:8]))
def test_what_the_page_sends_must_be_its_json(wizard, body):
    assert wizard.ask("POST", "/api/state", body).status == 400
    assert wizard.ask("POST", "/api/state", b"{}").status == 200


def test_a_file_that_stops_arriving_is_not_kept(wizard):
    headers = {"Content-Type": "application/octet-stream", door.NAME_HEADER: "weekly.csv"}
    assert wizard.ask("POST", "/api/upload", CSV, headers, cut=20).status == 400
    assert not wizard.files()
    assert wizard.ask("POST", "/api/upload", CSV, headers, cut=len(CSV)).status == 200


# ------------------------------------------------------------ names

@pytest.mark.parametrize("name", [
    "../weekly.csv", "..\\weekly.csv", "../../top/weekly.csv", "/weekly.csv", "\\weekly.csv", "sub/weekly.csv",
    "C:weekly.csv", "C:\\weekly.csv", "\\\\server\\share\\weekly.csv", "weekly.csv:stream.csv",
    "NUL.csv", "con.csv", "Aux.weekly.csv", "COM1.csv", "com\u00b9.csv", "LPT9 .csv", "CONIN$.csv",
    ".weekly.csv", " weekly.csv", "weekly.csv ", "weekly.csv.", ".csv", "..csv", "", "weekly",
    "week\nly.csv", "week\x00ly.csv", "weekly\u202evsc.csv", "week\u200bly.csv", "<b>weekly</b>.csv", 'week"ly.csv',
    "week*ly.csv", "week?ly.csv", "week|ly.csv", "x" * 117 + ".csv",
    "weekly.txt", "weekly.csv.exe", "weekly.xlsx", "WEEKLY.XLS", "weekly.xlsm"], ids=ascii)
def test_a_name_that_could_do_harm_is_refused(wizard, name):
    assert wizard.upload(name).status == 400
    assert not wizard.files()
    assert wizard.upload("weekly.csv").status == 200


@pytest.mark.parametrize("name", ["NUL.csv", "aux .csv", "LPT9 .csv", "com1  .weekly.csv"])
def test_a_devices_name_is_refused_before_the_disk_sees_it(name):
    """Windows would refuse most of them too, but not as a sentence."""
    with pytest.raises(UserValueError, match="can't keep a file under the name"):
        uploads.safe_name(name)


def test_an_excel_workbook_gets_its_own_way_out(wizard):
    excel, other = (wizard.upload(name).json["error"]["next_step"] for name in ("weekly.xlsx", "weekly.txt"))
    assert excel != other


def test_a_name_that_is_not_text_is_refused(wizard):
    assert wizard.do("/api/upload", {door.NAME_HEADER: "weekly%FF.csv"}).status == 400
    assert wizard.do("/api/upload", {door.NAME_HEADER: None}).status == 400
    assert not wizard.files()


@pytest.mark.parametrize("name", [
    "weekly.csv", "WEEKLY.CSV", "donn\u00e9es hebdo.csv", "\u9031\u6b21.csv", "a & b (2).csv", "weekly.v2.csv",
    "100% #1.csv", "conference.csv", "com10.csv", "nullable.csv", "x" * 116 + ".csv", "e\u0301te\u0301.csv"], ids=ascii)
def test_an_ordinary_name_is_kept(wizard, name):
    answer = wizard.upload(name)
    kept = unicodedata.normalize("NFC", name)
    assert (answer.status, answer.json["name"]) == (200, kept)
    assert (wizard.out / "uploads" / kept).read_bytes() == CSV


# ------------------------------------------------------------ the copy

@pytest.mark.parametrize("body", [
    b"\xef\xbb\xbfdate;revenue\r\n02/01/2023;732465,70\r\n", "Semaine;R\u00e9gion\n".encode("cp1252"),
    "date,revenue\n".encode("utf-16"), b"\x00\x1a\r\n\n\r", bytes(range(256)) * 10_000],
    ids=["french-excel", "windows-1252", "utf-16", "control-bytes", "larger-than-one-read"])
def test_the_copy_is_the_file_byte_for_byte(wizard, body):
    answer = wizard.upload("weekly.csv", body)
    digest = hashlib.sha256(body).hexdigest()
    assert answer.status == 200 and answer.json["sha256"] == digest and answer.json["bytes"] == len(body)
    files = wizard.files()
    assert set(files) == {"my models/uploads/weekly.csv", "my models/uploads/uploads.json"}
    assert files["my models/uploads/weekly.csv"] == body
    assert json.loads(files["my models/uploads/uploads.json"]) == {"files": [{
        "file": "weekly.csv", "original": "weekly.csv", "sha256": digest, "bytes": len(body),
        "date": time.strftime("%Y-%m-%d")}]}


def test_the_page_and_the_command_know_the_copy(wizard):
    assert wizard.do("/api/state").json["file"] is None
    assert wizard.upload("weekly.csv").status == wizard.upload("weekly.csv").status == 200
    copy = wizard.out / "uploads" / "weekly.csv"
    assert wizard.do("/api/state").json["file"] == str(copy)
    assert wizard.server.stored == [copy]             # what the command names at its end, once


def test_an_empty_file_is_refused(wizard):
    assert wizard.upload("weekly.csv", b"").status == 400
    assert not wizard.files()


def test_a_second_file_with_the_same_name_never_replaces_the_first(wizard):
    other, theirs = CSV + b"2023-01-16,900,40\n", b"a file of the user's own"
    assert wizard.upload("weekly.csv").json["name"] == "weekly.csv"
    (wizard.out / "uploads" / "weekly-2.csv").write_bytes(theirs)
    assert wizard.upload("weekly.csv", other).json["name"] == "weekly-3.csv"
    assert wizard.upload("weekly.csv", other).json["name"] == "weekly-3.csv"        # the same file: its copy is there
    assert wizard.upload("weekly.csv").json["name"] == "weekly.csv"
    files = wizard.files()
    listed = json.loads(files.pop("my models/uploads/uploads.json"))["files"]
    assert files == {"my models/uploads/weekly.csv": CSV, "my models/uploads/weekly-2.csv": theirs,
                     "my models/uploads/weekly-3.csv": other}
    assert [r["file"] for r in listed] == ["weekly.csv", "weekly-3.csv"]


def test_a_new_file_under_a_freed_name_is_listed(wizard):
    other = CSV + b"2023-01-16,900,40\n"
    wizard.upload("weekly.csv")
    (wizard.out / "uploads" / "weekly.csv").unlink()
    assert wizard.upload("weekly.csv", other).json["name"] == "weekly.csv"
    listed = json.loads((wizard.out / "uploads" / "uploads.json").read_text(encoding="utf-8"))["files"]
    assert [r["sha256"] for r in listed] == [hashlib.sha256(body).hexdigest() for body in (CSV, other)]


def test_a_move_that_fails_leaves_no_empty_file(wizard, monkeypatch):
    def refuse(*args):
        raise OSError(13, "Permission denied")

    with monkeypatch.context() as patched:
        patched.setattr(uploads.os, "replace", refuse)
        assert wizard.upload("weekly.csv").status >= 400
    assert not wizard.files()


@pytest.mark.parametrize("broken", [b"", b"{", b"[]", b'{"files": 3}', b'{"files": ["x"]}', b"\xff"], ids=str)
def test_a_broken_list_of_copies_stops_before_the_copy(wizard, broken):
    listed = wizard.out / "uploads" / "uploads.json"
    listed.parent.mkdir(parents=True)
    listed.write_bytes(broken)
    assert wizard.upload("weekly.csv").status == 400
    assert wizard.files() == {"my models/uploads/uploads.json": broken}
    listed.unlink()
    assert wizard.upload("weekly.csv").status == 200


def test_a_copy_that_reads_back_differently_is_not_kept(wizard, monkeypatch):
    real = uploads._sha256
    monkeypatch.setattr(uploads, "_sha256", lambda path: "0" * 64)
    assert wizard.upload("weekly.csv").status == 400
    assert not wizard.files()
    monkeypatch.setattr(uploads, "_sha256", real)
    assert wizard.upload("weekly.csv").status == 200


# ------------------------------------------------------------ when something goes wrong

def test_a_bug_is_logged_and_never_shown_as_a_traceback(wizard, monkeypatch, capfd):
    monkeypatch.setattr(uploads, "store", lambda *a: 1 / 0)
    answer = wizard.do("/api/upload")
    assert answer.status == 500 and b"Traceback" not in answer.body
    log = Path(answer.json["error"]["log"])
    assert log.parent == user_data_dir() / "logs" and "ZeroDivisionError" in log.read_text(encoding="utf-8")
    assert "ZeroDivisionError" in answer.json["error"]["details"]
    assert wizard.do("/api/state").status == 200
    assert capfd.readouterr() == ("", "")


def test_a_browser_that_hangs_up_is_no_error(wizard, capfd):
    for sent in (b"", b"POST /api/upload HTTP/1.1\r\n", b"POST /api/upload HTTP/1.1\r\nHost: x\r\n\r\nhalf"):
        with wizard.dial() as conn:
            conn.sendall(sent)
            hang_up(conn)
    assert wizard.do("/api/state").status == 200
    assert capfd.readouterr() == ("", "")
    assert not (user_data_dir() / "logs").exists()


def test_a_browser_that_hangs_up_in_the_middle_of_a_file(wizard, monkeypatch, capfd):
    """Its request was right, so nothing at the door had refused it yet."""
    store, reading, by = uploads.store, threading.Event(), []

    def watched(*args):
        by.append(threading.current_thread())
        reading.set()
        return store(*args)

    monkeypatch.setattr(uploads, "store", watched)
    head = {"Host": wizard.server.host, "Origin": wizard.server.origin, TOKEN: wizard.token,
            "Content-Type": "application/octet-stream", door.NAME_HEADER: "weekly.csv", "Content-Length": str(len(CSV))}
    sent = "POST /api/upload HTTP/1.1\r\n" + "".join(f"{k}: {v}\r\n" for k, v in head.items()) + "\r\n"
    with wizard.dial() as conn:
        conn.sendall(sent.encode() + CSV[:len(CSV) // 2])
        assert reading.wait(PATIENCE)
        hang_up(conn)
    by[0].join(PATIENCE)                              # the server has dealt with it
    assert wizard.do("/api/state").status == 200 and not wizard.files()
    assert capfd.readouterr() == ("", "") and not (user_data_dir() / "logs").exists()


def test_a_connection_that_waits_too_long_prints_nothing(wizard, monkeypatch, capfd):
    """http.server would print "Request timed out" in the user's terminal."""
    monkeypatch.setattr(door.Handler, "timeout", 0.2)
    with wizard.dial() as conn:
        assert conn.recv(1) == b""                    # closed by the server
    assert capfd.readouterr() == ("", "")


# ------------------------------------------------------------ when it stops

def test_finish_is_answered_and_then_the_wizard_stops(wizard):
    assert wizard.do("/api/finish").json == {"finished": True}
    wizard.thread.join(PATIENCE)
    assert wizard.ended == ["finished"]


def test_an_idle_connection_doesnt_keep_the_command_alive(tmp_path, monkeypatch):
    """A browser opens connections ahead of time and may never use them."""
    handle, waiting, by = door.Handler.handle, threading.Event(), []

    def watched(self):
        by.append(threading.current_thread())
        waiting.set()
        handle(self)

    monkeypatch.setattr(door.Handler, "handle", watched)
    w = Wizard(tmp_path / "top" / "my models")
    with w.dial():
        assert waiting.wait(PATIENCE)
        w.close()
        assert by[0].is_alive() and by[0].daemon      # neither closing nor the end of Python waits for it


def test_a_copy_being_saved_is_finished_before_the_wizard_closes(wizard, monkeypatch):
    """The command ends right after the server closes, which would cut the copy off."""
    saving, store = threading.Event(), uploads.store

    def slow(*args):
        saving.set()
        time.sleep(0.5)
        return store(*args)

    monkeypatch.setattr(uploads, "store", slow)
    threading.Thread(target=wizard.upload, args=("weekly.csv",), daemon=True).start()
    assert saving.wait(PATIENCE)
    wizard.close()
    assert set(wizard.files()) == {"my models/uploads/weekly.csv", "my models/uploads/uploads.json"}


def test_it_stops_after_two_hours_without_use(tmp_path):
    server = door.Server(tmp_path)
    assert server.idle_seconds == 2 * 60 * 60
    server.server_close()
    server = door.Server(tmp_path, idle_seconds=0)
    time.sleep(0.05)
    assert server.run() == "idle"
    server.server_close()


def test_only_the_connected_page_keeps_it_open(fresh):
    def used_by(ask) -> bool:
        fresh.server._last_used = long_ago = time.monotonic() - 100
        ask()
        return fresh.server._last_used > long_ago

    assert not used_by(lambda: fresh.ask("GET", "/"))
    assert not used_by(lambda: fresh.ask("POST", "/api/session", b'{"key": "x"}'))
    assert used_by(fresh.connect)
    for header in ("Host", "Origin", TOKEN):
        assert not used_by(lambda: fresh.do("/api/state", {header: "x"}))
    assert used_by(lambda: fresh.do("/api/state"))


# ------------------------------------------------------------ what it is made of

def test_the_page_asks_nobody_else_for_anything():
    for file in sorted((WIZARD / "page").iterdir()):
        text = file.read_text(encoding="utf-8").replace('xmlns="http://www.w3.org/2000/svg"', "")
        assert not re.search(r"(https?:)?//[a-z0-9]", text, re.I), file.name
        assert "@import" not in text, file.name


def test_the_page_never_writes_text_as_html():
    """The page policy blocks inline code too; this says so before a browser does."""
    page = WIZARD / "page"
    html, js = ((page / name).read_text(encoding="utf-8") for name in ("index.html", "wizard.js"))
    assert not re.search(r"innerHTML|outerHTML|insertAdjacentHTML|document\.write|\beval\b|new Function", js)
    assert not re.search(r"<style|\sstyle=|\son[a-z]+=|javascript:", html, re.I)
    assert re.findall(r"<script[^>]*>[^<]*", html) == ['<script src="/wizard.js" defer>']


def test_the_wizard_is_standard_library_and_computes_nothing():
    """A new import here is a decision: a reader of the data file, a modelling
    library or anything that calls another computer doesn't belong."""
    allowed = {"__future__", "datetime", "hashlib", "http.server", "json", "math", "os", "pathlib", "re", "secrets",
               "socket", "socketserver", "sys", "threading", "time", "typing", "unicodedata", "urllib.parse"}
    ours = {"", ".", "errors", "textfiles"}
    for file in WIZARD.glob("*.py"):
        for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                assert {a.name for a in node.names} <= allowed, file.name
            elif isinstance(node, ast.ImportFrom):
                assert (node.module or "") in (ours if node.level else allowed), (file.name, node.module)


def test_starting_the_server_loads_no_heavy_library():
    loaded = subprocess.run(
        [sys.executable, "-c", "import sys, rapid_mmm.wizard.door; print(' '.join(sorted(sys.modules)))"],
        capture_output=True, text=True, check=True, timeout=60).stdout.split()
    assert "rapid_mmm.wizard.uploads" in loaded
    assert not {"csv", "pandas", "numpy", "mcp", "pymc", "jax", "statsmodels"} & set(loaded)
