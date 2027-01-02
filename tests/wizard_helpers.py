"""A running setup wizard for the tests: its server, requests whose every
header a test can change, and its page in a stand-in browser
(tests/js/wizard_page.js).

Test modules import from here, never from each other.
"""
from __future__ import annotations

import csv
import http.client
import json
import math
import random
import shutil
import socket
import subprocess
import threading
from datetime import date, timedelta
from pathlib import Path
from typing import NamedTuple
from urllib.parse import quote

from rapid_mmm import i18n
from rapid_mmm.cli import doctor
from rapid_mmm.errors import UserValueError
from rapid_mmm.wizard import door

TOKEN = door.TOKEN_HEADER
CSV = b"date,revenue,tv_spend\n2023-01-02,1000,50\n2023-01-09,1100,60\n"
SETUP = {"roles": {"date": "date", "outcome": "revenue", "geo": None, "population": None, "channels": {"tv_spend": "tv"},
                   "controls": []}, "kind": "money", "currency": "CAD", "language": "en"}       # the page's answers about it
PATIENCE = 60       # seconds to wait for what has to happen: a busy test machine can stand still for several
BROWSER = Path(__file__).parent / "js" / "wizard_page.js"
SAMPLES = Path(__file__).resolve().parents[1] / "data"
MONDAY = date(2023, 1, 2)
REGIONS = ("north", "south", "west", "east", "centre", "coast", "hills", "lakes")


def day(week: int, late: int = 0) -> str:
    return (MONDAY + timedelta(weeks=week, days=late)).isoformat()


def healthy(weeks: int, regions: int) -> list[dict]:
    """A data file with nothing wrong: two channels that run apart from each
    other, from the season and from the price, by region, or as one national
    series (``regions`` 0)."""
    draw, rows = random.Random(3), []
    for week in range(weeks):
        for i, name in enumerate(REGIONS[:regions or 1]):
            tv = 0 if draw.random() < 0.3 else draw.uniform(200, 1000)
            search, price = draw.uniform(100, 600), draw.uniform(8, 12)
            sales = 9000 + 1500 * i + 500 * math.sin(week / 8.3) + tv + 3 * search - 50 * price + draw.uniform(-300, 300)
            rows.append({"date": day(week), **({"region": name} if regions else {}), "revenue": round(sales, 2),
                         "tv_spend": round(tv, 2), "search_spend": round(search, 2), "price": round(price, 2)})
    return rows


def write_csv(path: Path, rows: list[dict]) -> Path:
    with path.open("w", encoding="utf-8", newline="") as f:
        table = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
        table.writeheader()
        table.writerows(rows)
    return path


def refuse(*_):
    """A command that refuses, in words that the page has no text of its own for."""
    raise UserValueError(what="the disk is full.", why="nothing more fits on it.", next_step="make room, then try again.")


class Slow:
    """A slow step that goes on until the test lets it end."""

    def __init__(self, ends=lambda: {"found": "all of it"}, env: str | None = None):
        self.env = env
        self.goes, self.may_end, self.runs, self.ends = threading.Event(), threading.Event(), 0, ends

    def __call__(self, *given):
        self.runs += 1
        given[-1]({"engine": "hb", "env": self.env})
        self.goes.set()
        assert self.may_end.wait(PATIENCE)
        return self.ends()


def build_at_once(monkeypatch, *told: str) -> None:
    """The two dashboards take 20 seconds each to build. The screens only need to hear that there is one."""
    def build(server: door.Server, name: str) -> dict:
        server.built[name] = f"<p>{name}</p>".encode()
        return {"told": list(told)}
    for name in door.DASHBOARDS:
        monkeypatch.setitem(door.SLOW, name, lambda server, say, name=name: build(server, name))


def wait_longer(monkeypatch) -> None:
    """The wizard stops waiting for a client or a copy after a few seconds, which a busy test machine can lose."""
    monkeypatch.setattr(door.Handler, "rest_seconds", (PATIENCE, PATIENCE))
    monkeypatch.setattr(door.Server, "copy_seconds", PATIENCE)


def say(lang: str, key: str, **values) -> str:
    """A text of the page, as a reader sees it."""
    with i18n.use(lang):
        return str(i18n.t(f"wizard.{key}", **{"windows": "yes" if door.on_windows() else "no"} | values))


def computer(*ready: str, **change) -> dict:
    """What the system check says (doctor.for_page) of a good computer that has these engines."""
    def row(engine: str) -> dict:
        setup = {"why": "missing", "commands": [f"rapid-mmm setup {engine}"], "seconds": None, "arviz": None}
        return {"engine": engine, "env": None} | (
            {"status": "ready", "steps": []} if engine in ready else {"status": "missing", "steps": [setup]})
    return {"problems": [], "python": "3.12.10", "avx2": True, "memory": {"gb": 31.8, "level": "enough"},
            "needs": {"python": "3.12", "memory": 8, "memory_good": 16, "disk": 5, "disk_good": 10},
            "disk": {"gb": 210, "level": "enough"}, "r": None, "engines": [row(engine) for engine in doctor.SUMMARY_ORDER],
            "forecast": {"ready": True, "command": "", "stop_first": False}} | change


class Answer(NamedTuple):
    status: int
    headers: http.client.HTTPMessage
    body: bytes

    @property
    def json(self) -> dict:
        return json.loads(self.body)


class Page:
    """An address of the wizard, open in the stand-in browser. ``do`` takes a
    step, and says what a reader then sees; ``now`` is what it said last."""

    def __init__(self, node: str, address: str, browser: tuple[str, ...] = ("en-US",), blocks: tuple[str, ...] = ()):
        settings = json.dumps({"languages": browser, "blocks": blocks})
        self.browser = subprocess.Popen([node, str(BROWSER), address, settings], stdin=subprocess.PIPE,
                                        stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8")
        self.now = self._answer()

    def do(self, *step) -> dict:
        self.browser.stdin.write(json.dumps(step) + "\n")
        self.browser.stdin.flush()
        self.now = self._answer()
        return self.now

    def _answer(self) -> dict:
        late = threading.Timer(PATIENCE, self.browser.kill)
        late.start()
        try:
            line = self.browser.stdout.readline()
        finally:
            late.cancel()
        if not line:
            raise AssertionError(self.browser.communicate()[1] or f"the page took over {PATIENCE} seconds")
        return json.loads(line)

    def close(self) -> None:
        self.browser.communicate(timeout=PATIENCE)


class Wizard:
    """A running server, and requests whose every header a test can change."""

    def __init__(self, out: Path, **settings):
        self.out, self.token, self.ended, self.pages = out, None, [], []
        self.server = door.Server(out, **settings)
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def _run(self) -> None:
        with self.server:                # as the command does: its address is gone once it ends
            self.ended.append(self.server.run())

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
        if action == "/api/configs" and not headers:
            self.upload("weekly.csv")    # there is no setup without a file
        body = {"/api/session": json.dumps({"key": self.server.access.key}).encode(),
                "/api/profile": b'{"delete": true}', "/api/job": b'{"job": "doctor"}', "/api/upload": CSV,
                "/api/configs": json.dumps(SETUP).encode()}.get(action, b"{}")
        own = {"Content-Type": "application/octet-stream", door.NAME_HEADER: "weekly.csv"}
        return self.ask("POST", action, body, (own if action == "/api/upload" else {}) | (headers or {}))

    def connect(self) -> "Wizard":
        answer = self.do("/api/session")
        assert answer.status == 200
        self.token = answer.json["token"]
        return self

    def post(self, action: str, **body) -> dict:
        """What the page is told when it sends this."""
        return self.ask("POST", f"/api/{action}", json.dumps(body).encode()).json

    def upload(self, name: str, body: bytes = CSV, **change) -> Answer:
        return self.ask("POST", "/api/upload", body, {
            "Content-Type": "application/octet-stream", door.NAME_HEADER: quote(name)} | change)

    def files(self) -> dict[str, bytes]:
        """Everything under the models folder's parent, so a file written outside it shows too."""
        top = self.out.parent
        return {p.relative_to(top).as_posix(): p.read_bytes() for p in top.rglob("*") if p.is_file()}

    def fit(self, engine: str, sample: str = "business_c/pymc_before") -> None:
        """A finished fit, as its command leaves it."""
        shutil.copytree(SAMPLES / sample, self.out / engine, dirs_exist_ok=True, copy_function=shutil.copy)

    def close(self) -> None:
        for page in self.pages:
            page.close()
        self.server.finished.set()
        try:
            self.dial().close()          # a connection wakes the loop at once
        except OSError:
            pass                         # it has ended already
        self.thread.join(PATIENCE)
        assert not self.thread.is_alive()

    def page(self, node: str, address: str | None = None, **settings) -> Page:
        """The page as a browser opens it: ``address``, or the one the command prints."""
        self.pages.append(Page(node, address or self.server.address, **settings))
        return self.pages[-1]

    def visit(self, node: str, *steps: list, **settings) -> list[dict]:
        """What the page shows when it opens, and after each step."""
        page = self.page(node, **settings)
        return [page.now, *(page.do(*step) for step in steps)]
