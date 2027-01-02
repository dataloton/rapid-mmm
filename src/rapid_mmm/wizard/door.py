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

import contextlib
import html
import json
import math
import os
import platform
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
from urllib.parse import parse_qs, unquote

from .. import __version__, i18n
from ..cli import doctor
from ..errors import (AVX2_DOCS, DOCS, ISSUES, BugReport, MissingExtra, UserFacingError, UserRuntimeError, explain,
                      install_mode, system_name, write_bug_log)
from . import profile, uploads
from .jobs import Job, Jobs

HOST = "127.0.0.1"
MB = 1024 * 1024
LARGEST_UPLOAD = 50 * MB
LARGEST_JSON = 64 * 1024
IDLE_SECONDS = 2 * 60 * 60
TOKEN_HEADER = "X-Wizard-Token"
NAME_HEADER = "X-File-Name"               # percent-encoded: a header holds no accents
WAITS_HEADER = "X-Wizard-Waits"           # a tab asks whether its dashboard is built (waiting.js)
HTML = "text/html; charset=utf-8"

PAGE = Path(__file__).parent / "page"
FONTS = Path(__file__).parents[1] / "report" / "fonts"
DASHBOARD = Path(__file__).parents[1] / "dashboard_assets"
TEXTS = "/texts.json"                     # made from the two catalogues, the same for everyone
FILES = {
    "/": (PAGE / "index.html", HTML),
    "/wizard.css": (PAGE / "wizard.css", "text/css; charset=utf-8"),
    "/i18n.js": (DASHBOARD / "i18n.js", "text/javascript; charset=utf-8"),
    "/wizard.js": (PAGE / "wizard.js", "text/javascript; charset=utf-8"),
    "/about.js": (PAGE / "about.js", "text/javascript; charset=utf-8"),
    "/system.js": (PAGE / "system.js", "text/javascript; charset=utf-8"),
    "/data.js": (PAGE / "data.js", "text/javascript; charset=utf-8"),
    "/check.js": (PAGE / "check.js", "text/javascript; charset=utf-8"),
    "/dashboard.js": (PAGE / "dashboard.js", "text/javascript; charset=utf-8"),
    "/question.js": (PAGE / "question.js", "text/javascript; charset=utf-8"),
    "/waiting.js": (PAGE / "waiting.js", "text/javascript; charset=utf-8"),
    "/icon.svg": (PAGE / "icon.svg", "image/svg+xml"),
    "/fonts/Inter-Regular.ttf": (FONTS / "Inter-Regular.ttf", "font/ttf"),
    "/fonts/Inter-SemiBold.ttf": (FONTS / "Inter-SemiBold.ttf", "font/ttf"),
    "/fonts/Inter-Bold.ttf": (FONTS / "Inter-Bold.ttf", "font/ttf"),
}

# Where the page's links go. Its own files name no other site.
REPOSITORY = ISSUES.removesuffix("/issues")
LINKS = {
    "colab": AVX2_DOCS,
    "r": doctor.R_DOWNLOAD,
    "requirements": f"{DOCS}/data_requirements.md",
    "questionnaire": f"{DOCS}/data_requirements.md#readinessjson-what-the-business-knows",
    "holdout": f"{DOCS}/engines.md#hold-weeks-back-to-test-the-models",
    "apps": f"{DOCS}/guides",
    "releases": f"{REPOSITORY}/releases",
    "question": f"{REPOSITORY}/discussions/new?category=q-a",
    "linkedin": "https://www.linkedin.com/in/youssefhakim/",
}

# What the tab of a dashboard can say until it is built.
WAITING = {"preparing": "dashboard.preparing", "failed": "dashboard.failed", "stopped": "lost.stopped"}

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

# A built dashboard is one file, with its scripts and styles inside. They run, and can't ask anybody for anything.
DASHBOARD_POLICY = ("default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; "
                    "base-uri 'none'; form-action 'none'; frame-ancestors 'none'")


def _check_computer(server: Server, say) -> dict:
    """`rapid-mmm doctor`'s findings. ``say`` hears which engine it is on."""
    return doctor.for_page(doctor.gather(lambda line: say({"engine": line.engine, "env": line.env})))


def _check_data(server: Server, say) -> dict:
    """`rapid-mmm check` on the setup saved last. Without its extra, how to
    install it."""
    from ..cli.init import hb_config
    from ..cli.wrappers import run_check

    roles = server.roles()
    try:
        result = run_check(hb_config(server.out))
    except MissingExtra as exc:
        return {"install": doctor.to_install(exc.extra, install_mode())}
    from . import findings                # it needs the same extra

    return findings.for_page(result, roles)


def _build_dashboard(server: Server, name: str) -> dict:
    """A dashboard's page, which stays in memory, and what `rapid-mmm
    dashboard` would say about it in the terminal."""
    from . import results

    server.built[name], told = results.build(server.out if name == "own" else None)
    return {"told": told}


# The slow steps the page can start, by the name it asks for.
SLOW = {"doctor": _check_computer, "check": _check_data,
        "example": lambda server, say: _build_dashboard(server, "example"),
        "own": lambda server, say: _build_dashboard(server, "own")}

DASHBOARDS = ("example", "own")

KPI_TYPES = {"money": "revenue", "count": "non_revenue"}     # the page's answer, as init takes it


class Refused(UserFacingError):
    """A request the door turned away, with the HTTP status to answer."""

    def __init__(self, status: int, **told):
        self.status = status
        super().__init__(**told)


def _as_json(exc: UserFacingError) -> dict:
    """A refusal's three parts, and what the page needs to say it itself:
    it has the ones a reader can meet in every language, by ``code``."""
    told = exc.as_dict()
    if exc.code:
        told |= {"code": exc.code, "values": exc.values}
    if isinstance(exc, BugReport):               # what the report it asks for needs
        told |= {"code": "bug", "address": ISSUES, "details": exc.details, "log": str(exc.log) if exc.log else None}
    return told


@contextlib.contextmanager
def _writing_in(folder: Path, data: Path | None = None):
    """The disk's own errors, said as what they mean here. ``data``: a file
    that is read on the way."""
    try:
        yield
    except (UserFacingError, ConnectionError, TimeoutError):
        raise                             # some of them are OSErrors too
    except OSError as exc:
        reason = exc.strerror or str(exc)
        if data is not None and exc.filename and Path(exc.filename) == data:
            if isinstance(exc, FileNotFoundError):
                raise UserRuntimeError(
                    code="gone", values={"file": data.name, "folder": str(data.parent)},
                    what=f"{data} isn't there.",
                    why="it was moved, renamed or deleted since the wizard read it.",
                    next_step="put it back, or choose it again.") from exc
            raise UserRuntimeError(
                code="locked", values={"file": data.name},
                what=f"{data} can't be opened ({reason}).",
                why="another program may have it open.",
                next_step="close it there, then try again.") from exc
        raise UserRuntimeError(
            code="folder", values={"folder": str(folder)},
            what=f"nothing could be saved in {folder} ({reason}).",
            why="this account can't write there, or the disk is full.",
            next_step="stop the wizard and run it again with --out and another folder.") from exc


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
                    403, code="used",
                    what="This address has already been used.",
                    why="it works once, so that nobody else can open your setup with it.",
                    next_step="run rapid-mmm wizard again; your answers are saved.")
            if not _same(key, self.key):
                raise Refused(
                    403, code="incomplete",
                    what="This address isn't complete.",
                    why="the key at its end is missing or was cut short.",
                    next_step="copy the whole address from the terminal, or run rapid-mmm wizard again.")
            self.key, self._token = None, secrets.token_urlsafe(32)
            return self._token

    def check(self, token: object) -> None:
        if self._token is None or not _same(token, self._token):
            raise Refused(
                403, code="not_connected",
                what="This page isn't connected to the wizard.",
                why="the wizard was started again since, or the page was opened without its key.",
                next_step="run rapid-mmm wizard again; your answers are saved.")


class Server(ThreadingHTTPServer):
    """The wizard's server. Its address can't be chosen. ``lang``: the
    language the page opens in; without it, the browser's."""

    allow_reuse_address = False           # on Windows this would let another program take the port
    allow_reuse_port = False
    daemon_threads = True                 # a browser's idle connection never keeps the command alive
    copy_seconds = 5                      # how long closing waits for a copy being saved

    def __init__(self, out: Path, csv: Path | None = None, lang: str | None = None,
                 idle_seconds: float = IDLE_SECONDS):
        self.out, self.csv, self.lang = out, csv, lang
        self.idle_seconds = idle_seconds
        self.access = Access()
        self.saving = threading.Lock()    # one upload at a time
        self.stored: list[Path] = []      # the copies made in this run
        self.data = None                  # what the data file holds (data.Chosen), once it has been read
        self.made = None                  # the last setup saved (init.Created)
        self.wrote: dict[Path, bytes] = {}          # and its files, as they were written
        self.saves = 0
        self.in_place: str | None = None  # the name of the data file it reads, unless that is the wizard's copy
        self.jobs = Jobs()
        # The two dashboards: each has an address that nobody can guess, and its page once it is built.
        self.dashboards = {f"/dashboard/{secrets.token_urlsafe(32)}/": name for name in DASHBOARDS}
        self.built: dict[str, bytes] = {}
        self.fits: tuple | None = None    # the user's own models, as the last screen last found them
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

    def about(self, job: str) -> object:
        """What a slow step works on."""
        if job == "own":
            from . import results
            return results.made_from(self.out)
        return self.saves if job == "check" else None

    def start(self, job: str) -> None:
        self.jobs.start(job, lambda say: SLOW[job](self, say), self.about(job))

    def last(self, job: str) -> Job | None:
        """The last run of a slow step, unless what it worked on has changed since."""
        last = self.jobs.last(job)
        return last if last is not None and last.about == self.about(job) else None

    def roles(self) -> dict | None:
        """The roles in the setup saved in the models folder, by this run or an earlier one."""
        from ..cli import init
        return self.made.roles if self.made else init.roles_kept(self.out)

    def is_mine(self, name: str) -> bool:
        """Whether a file in the models folder is still as the last save left it."""
        path = self.out / name
        return path in self.wrote and path.read_bytes() == self.wrote[path]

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


def on_windows() -> bool:
    """Whether the page's commands are written for PowerShell."""
    return os.name == "nt"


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
        if self.path == TEXTS:
            return self._send_json(200, {lang: i18n.for_page(lang, "wizard.") for lang in i18n.LANGUAGES})
        path, _, query = self.path.partition("?")            # a dashboard keeps its own language and region there
        if path in self.server.dashboards:
            return self._dashboard(self.server.dashboards[path], query)
        if self.path not in FILES:
            self._nothing_here()
        path, kind = FILES[self.path]
        self._send(200, kind, path.read_bytes())

    def _dashboard(self, name: str, query: str) -> None:
        """A dashboard, in the tab it opens in. Only the wizard's page knows
        its address, so opening it is enough to have it built. The tab says
        so meanwhile, and its script asks how it is going."""
        server = self.server
        server.used()
        waits = self._one(WAITS_HEADER) is not None
        job = server.last(name)
        if job is None or job.state == "failed" and not waits:
            server.start(name)
            job = server.last(name)
        if job and job.state == "done" and not waits:
            return self._send(200, HTML, server.built[name], DASHBOARD_POLICY)
        asked = parse_qs(query).get("lang", [""])[0]
        lang = asked if asked in i18n.LANGUAGES else i18n.DEFAULT
        if waits:
            return self._send_json(200, {"state": job.state if job else "running",
                                         "why": job.error.message if job and job.error else None})
        with i18n.use(lang):
            texts = {name: i18n.t(f"wizard.{key}") for name, key in WAITING.items()}
        page = (PAGE / "waiting.html").read_text(encoding="utf-8")
        for name, text in {**texts, "lang": lang, "dir": i18n.LANGUAGES[lang][1]}.items():
            page = page.replace(f"{{{name}}}", html.escape(text))
        self._send(200, HTML, page.encode("utf-8"))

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
            self._not_the_pages()
        return body

    def _not_the_pages(self) -> NoReturn:
        raise Refused(
            400,
            what="The wizard couldn't read this request.",
            why="it isn't the JSON its page sends.",
            next_step="reload the page and try again.")

    # ------------------------------------------------------------ the actions

    def _session(self) -> None:
        token = self.server.access.swap(self._json().get("key"))
        self.server.used()
        self._send_json(200, {"token": token})

    def _state(self) -> None:
        """What the page needs from the start. ``setup``: whether the models folder already holds one."""
        from ..cli import wizard

        self._json()
        server = self.server
        self._send_json(200, {
            "version": __version__, "python": platform.python_version(), "system": system_name(),
            "windows": on_windows(),
            "command": wizard.command(server.out), "folder": str(server.out),
            "setup": (server.out / "models.json").is_file() and server.roles() is not None,
            "file": str(server.csv) if server.csv else None, "largest": LARGEST_UPLOAD, "currencies": list(i18n.SYMBOLS),
            "language": server.lang, "profile": profile.read(), "links": LINKS})

    def _profile(self) -> None:
        """Keep the first screen's answers, or delete them."""
        asked = self._json()
        if asked.get("delete") is True:
            profile.delete()
        elif isinstance(asked.get("profile"), dict):
            profile.save(asked["profile"])
        else:
            self._not_the_pages()
        self._send_json(200, {"profile": profile.read()})

    def _job(self) -> None:
        """Start a slow step, or say how its last run is going."""
        asked, server = self._json(), self.server
        name = asked.get("job")
        if not isinstance(name, str) or name not in SLOW or (name == "check" and server.roles() is None):
            self._not_the_pages()
        if asked.get("start") is True:
            server.start(name)
        job = server.last(name)
        self._send_json(200, {"state": "none"} if job is None else {
            "in_place": server.in_place if name == "check" else None,
            "state": job.state, "doing": job.doing, "result": job.result, "error": job.error and _as_json(job.error)})

    def _results(self) -> None:
        """What the last screen shows: the models fitted so far, the commands for the rest, and the dashboards."""
        from ..cli import init
        from . import results

        self._json()
        server = self.server
        found = results.made_from(server.out)
        if server.fits is None or server.fits[0] != found:
            server.fits = found, *results.fitted(server.out)
        _, names, problem = server.fits
        doctor_said, check_said = server.last("doctor"), server.last("check")
        if doctor_said and doctor_said.state == "done":
            ready = {row["engine"]: row["env"] for row in doctor_said.result["engines"] if row["status"] == "ready"}
        else:                             # without its answer each command is shown: one that can't run says why
            ready = dict.fromkeys(init.ENGINES) if doctor_said and doctor_said.state == "failed" else None
        self._send_json(200, {
            **results.for_page(server.out, server.made.outcome if server.made else init.outcome_kept(server.out / "configs"),
                               names, ready),
            "problem": problem and _as_json(problem),
            "verdict": check_said.result.get("verdict") if check_said and check_said.state == "done" else None,
            "dashboards": {name: address for address, name in server.dashboards.items()}})

    def _upload(self) -> None:
        size = self._length("application/octet-stream")
        try:
            name = unquote(self._one(NAME_HEADER) or "", errors="strict")
        except UnicodeDecodeError:
            name = ""
        name = name or "the file"
        if size > LARGEST_UPLOAD:
            raise Refused(
                413, code="big", values={"file": name[:uploads.LONGEST_NAME], "size": math.ceil(size / MB * 10) / 10,
                                         "limit": LARGEST_UPLOAD // MB},
                what=(f"{name[:uploads.LONGEST_NAME]!r} is {math.ceil(size / MB * 10) / 10:,.1f} MB, and the wizard "
                      f"copies files up to {LARGEST_UPLOAD // MB} MB."),
                why=("a file with one row per week, or per week and region, is far smaller. This may be daily or "
                     "raw data."),
                next_step=("add it up to weeks and choose it again, or run rapid-mmm wizard with the file's path, "
                           "which reads the file where it is."))
        from . import data                # the readers are loaded with the first file, not with the server

        server = self.server
        with server.saving, _writing_in(server.out):
            server.csv = server.data = None          # a file that is refused doesn't leave the one before it chosen
            stored = uploads.store(server.out, name, self.rfile, size, data.look)
            chosen = data.Chosen(stored.path, stored.original, True, stored.read, data.signature(stored.path))
            server.csv, server.data = stored.path, chosen.settle(server.out)
            if stored.path not in server.stored:
                server.stored.append(stored.path)
        self._send_json(200, server.data.for_page())

    def _data(self) -> None:
        """What the data file holds, if there is one. ``commas``: the ones in
        its numbers are decimal commas."""
        from . import data

        asked, server = self._json(), self.server
        with server.saving, _writing_in(server.out, server.csv):
            chosen = server.data
            if server.csv and (chosen is None or chosen.path != server.csv or chosen.seen != data.signature(server.csv)):
                sheet, seen = data.look(server.csv), data.signature(server.csv)
                chosen = data.Chosen(server.csv, server.csv.name, server.csv in server.stored, sheet, seen)
                server.data = chosen.settle(server.out)
            if chosen and chosen.sheet.comma and asked.get("commas") is True:
                chosen.sheet = chosen.sheet.with_points()
                chosen.settle(server.out)
        self._send_json(200, chosen.for_page() if chosen else {"file": None})

    def _configs(self) -> None:
        """Write the setup: `rapid-mmm init` with the page's answers."""
        from ..cli import init
        from . import data

        asked, server = self._json(), self.server
        kind, currency, language = (asked.get(name) for name in ("kind", "currency", "language"))
        if (server.data is None or server.data.engines is None or not data.are_roles(asked.get("roles"))
                or not all(isinstance(given, str) for given in (kind, currency, language))
                or kind not in KPI_TYPES or language not in i18n.LANGUAGES):
            self._not_the_pages()

        def create(force: bool) -> init.Created:
            return init.create(server.data.engines, asked["roles"], server.out, KPI_TYPES[kind], lang=language,
                               currency=currency, force=force)

        with server.saving, _writing_in(server.out, server.data.engines):
            try:
                made = create(asked.get("replace") is True)
            except UserFacingError as exc:
                if exc.code != "exists" or not all(server.is_mine(name) for name in exc.values["files"]):
                    raise
                made = create(True)               # only what this wizard wrote itself, and nobody has touched
            server.made, server.saves = made, server.saves + 1
            server.in_place = None if server.data.copied else server.data.name
            server.wrote = {path: path.read_bytes() for path in made.files}
        self._send_json(200, {"saved": server.saves})

    def _finish(self) -> None:
        self._json()
        self.last = True
        self._send_json(200, {"finished": True})

    # ------------------------------------------------------------ the answers

    def _send(self, status: int, kind: str, body: bytes, policy: str | None = None) -> None:
        self.send_response_only(status)   # no Server header: it names the Python version
        for name, value in (HEADERS | ({"Content-Security-Policy": policy} if policy else {})).items():
            self.send_header(name, value)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Connection", "close")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _send_json(self, status: int, body: dict) -> None:
        text = json.dumps(body, ensure_ascii=False, allow_nan=False)         # a browser can't read NaN
        self._send(status, "application/json; charset=utf-8", text.encode("utf-8"))

    def _refuse(self, status: int, exc: UserFacingError) -> None:
        """The three parts: as text when someone opened the address, as JSON
        for the page."""
        if self.command == "POST":
            self._send_json(status, {"error": _as_json(exc)})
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
    "/api/profile": Handler._profile,
    "/api/job": Handler._job,
    "/api/upload": Handler._upload,
    "/api/data": Handler._data,
    "/api/configs": Handler._configs,
    "/api/results": Handler._results,
    "/api/finish": Handler._finish,
}
