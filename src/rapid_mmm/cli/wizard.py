"""`rapid-mmm wizard`: the setup wizard, a page on this computer
(docs/design/setup_wizard.md).

It starts the local server (`rapid_mmm.wizard.door`), opens the browser on
its address, and waits for "Finish" on the page, two hours without a
request, or Ctrl+C. All three are normal ends. The first time, `rapid-mmm`
and `rapid-mmm start` open it too.

Standard library only.
"""

from __future__ import annotations

import threading
import webbrowser
from pathlib import Path

from ..errors import UserFileNotFoundError, UserRuntimeError
from ..i18n import LANGUAGES, resolve
from ..wizard import door
from .common import DEFAULT_OUT, browser_window, end_block, full_path, parser
from .init import language_kept

ENDS = {
    "finished": "The wizard is closed.",
    "idle": f"The wizard stopped: nobody had used it for {door.IDLE_SECONDS // 3600} hours.",
    "stopped": "The wizard stopped.",
}
HOW_IT_STOPS = "The address works once. To stop the wizard, press Finish in the page or Ctrl+C here."


def command(out: Path) -> str:
    """What opens the wizard on this models folder again, from the folder the terminal is in."""
    return "rapid-mmm wizard" if out == Path(DEFAULT_OUT).resolve() else f'rapid-mmm wizard --out "{out}"'


def open_browser(address: str) -> None:
    """Open the page, or say that no browser did. It runs beside the server,
    since some browsers hold this call until they are closed."""
    try:
        opened = browser_window() and webbrowser.open_new_tab(address)
    except Exception:                        # a browser that won't start never stops the wizard
        opened = False
    if not opened:
        print("No browser opened. Copy the address above into one.", flush=True)


def run(server: door.Server, told: str, opens: bool = True) -> int:
    """Say `told`, open the browser, and serve the page until it ends."""
    with server:
        print(f"{told}\n{HOW_IT_STOPS}", flush=True)
        if opens:
            threading.Thread(target=open_browser, args=(server.address,), daemon=True).start()
        try:
            ended = server.run()
        except KeyboardInterrupt:
            ended = "stopped"
    print(f"\n{ENDS[ended]}")
    print(end_block([("Your data's copy", path) for path in server.stored],
                    f"to open it again, run {command(server.out)}"))
    return 0


def opened_by_itself() -> bool:
    """The wizard in place of `rapid-mmm` or `rapid-mmm start`, the first time
    (`common.first_time`). False when no address can be opened: the command
    then does what it does at any other time, and `rapid-mmm wizard` says why."""
    try:
        server = door.Server(Path(DEFAULT_OUT).resolve())
    except OSError:
        return False
    run(server, "Nothing is set up in this folder yet, so the setup wizard is opening in your browser:\n\n"
                f"  {server.address}\n\nFor the list of commands, run rapid-mmm --help.")
    return True


def main(argv: list[str] | None = None) -> int:
    p = parser("wizard", "The setup wizard: a page in your browser, on this computer only.",
               "rapid-mmm wizard")
    p.add_argument("csv", nargs="?",
                   help="your weekly CSV, read where it is (without it, you choose one in the page, which copies it)")
    p.add_argument("--out", default=DEFAULT_OUT, metavar="FOLDER",
                   help=f"your models folder (default: {DEFAULT_OUT})")
    p.add_argument("--lang", metavar="CODE",
                   help=f"the language the page opens in: {', '.join(LANGUAGES)} (default: your models folder's, "
                        "else your browser's)")
    p.add_argument("--no-open", action="store_true", help="print the address and open no browser")
    a = p.parse_args(argv)

    csv = Path(a.csv).resolve() if a.csv else None
    if csv is not None and not csv.is_file():
        raise UserFileNotFoundError(
            what=f"there is no file {csv}.",
            why="the wizard reads the file you name where it is.",
            next_step="check the path, or run rapid-mmm wizard on its own and choose the file in the page.")
    out = Path(a.out).resolve()
    lang = resolve(a.lang) if a.lang else language_kept(out)
    try:
        server = door.Server(out, csv, lang)
    except OSError as e:
        raise UserRuntimeError(
            what=f"the wizard couldn't open an address on this computer ({e.strerror or e}).",
            why=f"it needs a free port on {door.HOST}, and security software can block that.",
            next_step=("run rapid-mmm wizard again. If it fails again, allow Python to listen on this computer, or "
                       "use rapid-mmm init, which needs no address.")) from e

    return run(server, f"The setup wizard is running on this computer only:\n\n  {server.address}\n\n"
                       f"Models folder: {full_path(a.out)}", opens=not a.no_open)
