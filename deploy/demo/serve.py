"""Serve the hosted demo's prebuilt pages, read-only.

The image builds business F's dashboard and client report once, at build
time, into /site; this file only hands those files out. GET and HEAD are the
only methods served: every other method gets 405, there are no directory
listings, and nothing here writes a file, reads a request body or runs
rapid-mmm. A page with a .gz copy beside it (written at build time) goes
out gzipped, with its own Content-Type, when the browser accepts gzip.
Standard library only, so the runtime image holds no package that could
fit, upload or write anything.

    PORT=8080 python serve.py [SITE_DIR]      # SITE_DIR defaults to /site
"""
from __future__ import annotations

import os
import sys
from functools import partial
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

# Added to every answer. The pages carry their own Content-Security-Policy
# (a meta tag); a second policy here can only narrow it, so this one sets
# only what a meta tag can't (frame-ancestors) and closes forms and <base>.
HEADERS = {
    "Content-Security-Policy": "frame-ancestors 'none'; form-action 'none'; base-uri 'none'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "X-Frame-Options": "DENY",
    "Cache-Control": "public, max-age=300",
    # Pages may go out gzipped or not (send_head), so caches key on this.
    "Vary": "Accept-Encoding",
}


class ReadOnlyHandler(SimpleHTTPRequestHandler):
    def version_string(self) -> str:  # no Python version in the Server header
        return "rapid-mmm-demo"

    def end_headers(self) -> None:
        for name, value in HEADERS.items():
            self.send_header(name, value)
        super().end_headers()

    def list_directory(self, path):  # no listings: a folder without index.html is 404
        self.send_error(HTTPStatus.NOT_FOUND)
        return None

    def accepts_gzip(self) -> bool:
        """True when Accept-Encoding allows gzip: named (or *, if gzip isn't
        named) with a q above 0."""
        weights: dict[str, float] = {}
        for item in self.headers.get("Accept-Encoding", "").split(","):
            name, _, params = item.strip().partition(";")
            name = name.strip().lower()
            q = 1.0
            params = params.strip().lower().replace(" ", "")
            if params.startswith("q="):
                try:
                    q = float(params[2:])
                except ValueError:
                    q = 0.0
            if name in ("gzip", "*"):
                weights[name] = q
        return weights.get("gzip", weights.get("*", 0.0)) > 0

    def send_head(self):
        url_path = self.path.split("?")[0].split("#")[0]
        # No dotfiles, so nothing hidden in the site folder is ever served,
        # and no .gz copy by its own name: it goes out only as an encoding.
        if any(part.startswith(".") for part in url_path.split("/") if part) \
                or url_path.endswith(".gz"):
            self.send_error(HTTPStatus.NOT_FOUND)
            return None
        path = self.translate_path(self.path)
        if os.path.isdir(path) and url_path.endswith("/"):
            path = os.path.join(path, "index.html")
        gz = path + ".gz"
        if os.path.isfile(path) and os.path.isfile(gz) and self.accepts_gzip():
            f = open(gz, "rb")
            try:
                size = os.fstat(f.fileno()).st_size
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", self.guess_type(path))
                self.send_header("Content-Encoding", "gzip")
                self.send_header("Content-Length", str(size))
                self.send_header("Last-Modified", self.date_time_string(os.path.getmtime(path)))
                self.end_headers()
                return f
            except BaseException:
                f.close()
                raise
        return super().send_head()

    def _refuse(self) -> None:
        # The body is never read; the connection closes after the answer.
        self.close_connection = True
        self.send_response(HTTPStatus.METHOD_NOT_ALLOWED)
        self.send_header("Allow", "GET, HEAD")
        self.send_header("Content-Length", "0")
        self.send_header("Connection", "close")
        self.end_headers()

    do_POST = do_PUT = do_PATCH = do_DELETE = do_OPTIONS = do_TRACE = do_CONNECT = _refuse


def main(argv: list[str]) -> None:
    site = argv[1] if len(argv) > 1 else "/site"
    port = int(os.environ.get("PORT", "8080"))
    handler = partial(ReadOnlyHandler, directory=site)
    with ThreadingHTTPServer(("0.0.0.0", port), handler) as httpd:
        print(f"Serving {site} read-only on port {port}", flush=True)
        httpd.serve_forever()


if __name__ == "__main__":
    main(sys.argv)
