"""The setup wizard's local server, and who may talk to it.

One person uses it, on their own computer. The dangers are other websites
open in the same browser, and other accounts on the same machine. The rules
(docs/design/setup_wizard.md, section 1):

- it listens on 127.0.0.1 and nothing else, on a port the system picks;
- every request must name that exact address (``Host``), which stops a
  website that points its own name at 127.0.0.1;
- everything that acts or returns the user's data is a ``POST`` from the
  wizard's own page (``Origin``) with the session token. The token is
  swapped, once, for the key in the address the command prints;
- there is no cookie: a browser sends a host's cookies to all its ports, so
  another program on 127.0.0.1 would receive it;
- it serves a fixed list of files. No path from a request is ever opened.

Standard library only. ``http.server``'s own file handler isn't used: it
follows links out of its folder.
"""

from __future__ import annotations

import json
import math
import re
import secrets
import socket
import socketserver
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import NoReturn
from urllib.parse import unquote

from .. import __version__
from ..errors import BugReport, UserFacingError, explain, write_bug_log
from . import uploads

HOST = "127.0.0.1"
MB = 1024 * 1024
LARGEST_UPLOAD = 50 * MB
LARGEST_JSON = 64 * 1024
IDLE_SECONDS = 2 * 60 * 60
TOKEN_HEADER = "X-Wizard-Token"
NAME_HEADER = "X-File-Name"               # percent-encoded: a header holds no accents

PAGE = Path(__file__).parent / "page"
FONTS = Path(__file__).parents[1] / "report" / "fonts"
FILES = {
    "/": (PAGE / "index.html", "text/html; charset=utf-8"),
    "/wizard.css": (PAGE / "wizard.css", "text/css; charset=utf-8"),
    "/wizard.js": (PAGE / "wizard.js", "text/javascript; charset=utf-8"),
    "/icon.svg": (PAGE / "icon.svg", "image/svg+xml"),
    "/fonts/Inter-Regular.ttf": (FONTS / "Inter-Regular.ttf", "font/ttf"),
    "/fonts/Inter-SemiBold.ttf": (FONTS / "Inter-SemiBold.ttf", "font/ttf"),
    "/fonts/Inter-Bold.ttf": (FONTS / "Inter-Bold.ttf", "font/ttf"),
}

# On every answer, refusals included.
HEADERS = {
    "Content-Security-Policy": (
        "default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; img-src 'self'; "
        "connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"),
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Cross-Origin-Opener-Policy": "same-origin",
}


class Refused(UserFacingError):
    """A request the door turned away, with the HTTP status to answer."""

    def __init__(self, status: int, *, what: str, why: str, next_step: str):
        self.status = status
        super().__init__(what=what, why=why, next_step=next_step)


def _same(given: object, secret: str) -> bool:
    """Compared in constant time, so timing can't reveal how much of it matched."""
    return isinstance(given, str) and secrets.compare_digest(
        given.encode("utf-8", "surrogatepass"), secret.encode("ascii"))


class Access:
    """The key in the printed address, and the session token it is swapped
    for. The key works once: whoever comes second is refused."""

    def __init__(self) -> None:
        self.key: str | None = secrets.token_urlsafe(32)
        self._token: str | None = None
        self._one_at_a_time = threading.Lock()

    def swap(self, key: object) -> str:
        with self._one_at_a_time:
            if self.key is None:
                raise Refused(
                    403,
                    what="This address has already been used.",
                    why="it works once, so that nobody else can open your setup with it.",
                    next_step="run rapid-mmm wizard again; your answers are saved.")
            if not _same(key, self.key):
                raise Refused(
                    403,
                    what="This address isn't complete.",
                    why="the key at its end is missing or was cut short.",
                    next_step="copy the whole address from the terminal, or run rapid-mmm wizard again.")
            self.key, self._token = None, secrets.token_urlsafe(32)
            return self._token

    def check(self, token: object) -> None:
        if self._token is None or not _same(token, self._token):
            raise Refused(
                403,
                what="This page isn't connected to the wizard.",
                why="the wizard was started again since, or the page was opened without its key.",
                next_step="run rapid-mmm wizard again; your answers are saved.")


class Server(ThreadingHTTPServer):
    """The wizard's server. Its only setting is how long it waits unused:
    the address can't be chosen."""

    allow_reuse_address = False           # on Windows this would let another program take the port
    allow_reuse_port = False
    daemon_threads = True                 # a browser's idle connection never keeps the command alive
    copy_seconds = 5                      # how long closing waits for a copy being saved

    def __init__(self, out: Path, csv: Path | None = None, idle_seconds: float = IDLE_SECONDS):
        self.out, self.csv = out, csv
        self.idle_seconds = idle_seconds
        self.access = Access()
        self.saving = threading.Lock()    # one upload at a time
        self.stored: list[Path] = []      # the copies made in this run
        self.finished = threading.Event()
        self._last_used = time.monotonic()
        super().__init__((HOST, 0), Handler)

    def server_bind(self) -> None:
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):       # Windows: nobody else may bind this port
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        # Not HTTPServer's own: it looks this computer's name up on the network.
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]

    def server_close(self) -> None:
        """A copy being saved is finished first, if ``copy_seconds`` are enough:
        the command ends right after this and would leave it half written."""
        saved = self.saving.acquire(timeout=self.copy_seconds)
        super().server_close()
        if saved:
            self.saving.release()

    @property
    def host(self) -> str:
        return f"{HOST}:{self.server_port}"

    @property
    def origin(self) -> str:
        return f"http://{self.host}"

    @property
    def address(self) -> str:
        """What the command prints. A browser never sends the part after #."""
        return f"{self.origin}/#key={self.access.key}"

    def used(self) -> None:
        self._last_used = time.monotonic()

    def run(self) -> str:
        """Answer requests until the page says it is finished, or nobody has
        used it for ``idle_seconds``. Says which: "finished" or "idle"."""
        self.timeout = 0.5                # how often the loop looks at the two reasons to stop
        while not self.finished.is_set():
            if time.monotonic() - self._last_used > self.idle_seconds:
                return "idle"
            self.handle_request()
        return "finished"

    def handle_error(self, request, client_address) -> None:
        """A browser that closes a connection early is no error. Anything
        else goes to the usual log; http.server would print a traceback."""
        exc = sys.exception()
        if exc is not None and not isinstance(exc, (ConnectionError, TimeoutError)):
            write_bug_log(exc, "rapid-mmm wizard")


class Handler(BaseHTTPRequestHandler):
    server: Server
    timeout = 30                          # seconds a client may keep a thread waiting
    rest_seconds = 2, 0.5                 # after a refusal: to read on in all, and to wait for the next bytes
    last = False                          # this answer ends the wizard

    # ------------------------------------------------------------ the door

    def do_GET(self) -> None:
        self._answer(self._get)

    def do_POST(self) -> None:
        self._answer(self._post)

    def _answer(self, work) -> None:
        try:
            if self._one("Host") != self.server.host:
                raise Refused(
                    403,
                    what="The wizard refused this address.",
                    why=f"it answers only at {self.server.origin}, so that no website can reach it under another name.",
                    next_step="open the address that rapid-mmm wizard printed in the terminal.")
            work()
        except (ConnectionError, TimeoutError):
            raise                         # nobody is there to read an answer
        except Refused as exc:
            self._refuse(exc.status, exc)
        except Exception as exc:
            told = explain(exc, "rapid-mmm wizard")
            self._refuse(500 if isinstance(told, BugReport) else 400, told)

    def _get(self) -> None:
        if self.path in ACTIONS:
            raise Refused(
                405,
                what="This address does something, so it can't be opened as a page.",
                why="only the wizard's own page may use it.",
                next_step="open the address that rapid-mmm wizard printed in the terminal.")
        if self.path not in FILES:
            self._nothing_here()
        path, kind = FILES[self.path]
        self._send(200, kind, path.read_bytes())

    def _post(self) -> None:
        if self.path not in ACTIONS:
            self._nothing_here()
        if self._one("Origin") != self.server.origin:
            raise Refused(
                403,
                what="The wizard refused a request from another page.",
                why="only its own page may ask it to do something.",
                next_step="use the page that rapid-mmm wizard opened.")
        if self.path != "/api/session":
            self.server.access.check(self._one(TOKEN_HEADER))
            self.server.used()
        ACTIONS[self.path](self)

    def _nothing_here(self) -> NoReturn:
        raise Refused(
            404,
            what="There is nothing at this address.",
            why="the wizard has one page and a fixed list of files.",
            next_step="open the address that rapid-mmm wizard printed in the terminal.")

    def _one(self, header: str) -> str | None:
        """The header's value when it is there exactly once: two different
        ones could be read one way here and another way elsewhere."""
        given = self.headers.get_all(header) or []
        return given[0].strip() if len(given) == 1 else None

    def _length(self, kind: str) -> int:
        """How many bytes the request says it carries, as ``kind``."""
        size = self._one("Content-Length")
        if (self.headers.get("Transfer-Encoding") is not None or self._one("Content-Type") != kind
                or not re.fullmatch(r"[0-9]{1,15}", size or "")):
            raise Refused(
                400,
                what="The wizard couldn't read this request.",
                why=f"it must be {kind} and say its size.",
                next_step="reload the page and try again.")
        return int(size)

    def _json(self) -> dict:
        size = self._length("application/json")
        if size > LARGEST_JSON:
            raise Refused(
                413,
                what="The wizard refused a request that is too large.",
                why=f"an answer from the page is never over {LARGEST_JSON // 1024} KB.",
                next_step="reload the page and try again.")
        try:
            body = json.loads(self.rfile.read(size).decode("utf-8"))
        except (ValueError, RecursionError):
            body = None
        if not isinstance(body, dict):
            raise Refused(
                400,
                what="The wizard couldn't read this request.",
                why="it isn't the JSON its page sends.",
                next_step="reload the page and try again.")
        return body

    # ------------------------------------------------------------ the actions

    def _session(self) -> None:
        token = self.server.access.swap(self._json().get("key"))
        self.server.used()
        self._send_json(200, {"token": token})

    def _state(self) -> None:
        self._json()
        self._send_json(200, {"version": __version__, "folder": str(self.server.out),
                              "file": str(self.server.csv) if self.server.csv else None})

    def _upload(self) -> None:
        size = self._length("application/octet-stream")
        try:
            name = unquote(self._one(NAME_HEADER) or "", errors="strict")
        except UnicodeDecodeError:
            name = ""
        name = name or "the file"
        if size > LARGEST_UPLOAD:
            raise Refused(
                413,
                what=(f"{name[:uploads.LONGEST_NAME]!r} is {math.ceil(size / MB * 10) / 10:,.1f} MB, and the wizard "
                      f"copies files up to {LARGEST_UPLOAD // MB} MB."),
                why=("a file with one row per week, or per week and region, is far smaller. This may be daily or "
                     "raw data."),
                next_step=("add it up to weeks and choose it again, or run rapid-mmm wizard with the file's path, "
                           "which reads the file where it is."))
        with self.server.saving:
            stored = uploads.store(self.server.out, name, self.rfile, size)
            self.server.csv = stored.path
            if stored.path not in self.server.stored:
                self.server.stored.append(stored.path)
        self._send_json(200, {"file": str(stored.path), "name": stored.path.name, "original": stored.original,
                              "bytes": stored.size, "sha256": stored.sha256})

    def _finish(self) -> None:
        self._json()
        self.last = True
        self._send_json(200, {"finished": True})

    # ------------------------------------------------------------ the answers

    def _send(self, status: int, kind: str, body: bytes) -> None:
        self.send_response_only(status)   # no Server header: it names the Python version
        for name, value in HEADERS.items():
            self.send_header(name, value)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Connection", "close")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _send_json(self, status: int, body: dict) -> None:
        self._send(status, "application/json; charset=utf-8", json.dumps(body, ensure_ascii=False).encode("utf-8"))

    def _refuse(self, status: int, exc: UserFacingError) -> None:
        """The three parts: as text when someone opened the address, as JSON
        for the page."""
        if self.command == "POST":
            told = exc.as_dict()
            if isinstance(exc, BugReport):       # what the report it asks for needs
                told |= {"details": exc.details, "log": str(exc.log) if exc.log else None}
            self._send_json(status, {"error": told})
        else:
            self._send(status, "text/plain; charset=utf-8", (exc.message + "\n").encode("utf-8"))
        self._read_the_rest()

    def _read_the_rest(self) -> None:
        """Take what the client is still sending, for ``rest_seconds``.
        Closing on unread bytes resets the connection, and the browser would
        then show a network error in place of the refusal."""
        in_all, for_more = self.rest_seconds
        until = time.monotonic() + in_all
        try:
            self.connection.shutdown(socket.SHUT_WR)
            self.connection.settimeout(for_more)
            while time.monotonic() < until and self.rfile.read1(MB):
                pass
        except OSError:
            pass

    def send_error(self, code, message=None, explain=None) -> None:
        """http.server's own refusals (a method it doesn't know, a request it
        can't parse), with our headers and our words."""
        self._refuse(int(code), Refused(
            int(code),
            what="The wizard refused this request.",
            why="it isn't one its page makes.",
            next_step="open the address that rapid-mmm wizard printed in the terminal."))

    def log_message(self, format, *args) -> None:
        """No request log."""

    def finish(self) -> None:
        super().finish()
        if self.last:                     # the answer is on its way: only now may the command end
            self.server.shutdown_request(self.connection)
            self.server.finished.set()


ACTIONS = {
    "/api/session": Handler._session,
    "/api/state": Handler._state,
    "/api/upload": Handler._upload,
    "/api/finish": Handler._finish,
}
