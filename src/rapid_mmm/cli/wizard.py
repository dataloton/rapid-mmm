"""`rapid-mmm wizard`: the setup wizard, a page on this computer
(docs/design/setup_wizard.md).

It starts the local server (`rapid_mmm.wizard.door`), opens the browser on
its address, and waits for "Finish" on the page, two hours without a
request, or Ctrl+C. All three are normal ends.

Standard library only.
"""

from __future__ import annotations

import threading
import webbrowser
from pathlib import Path

from ..errors import UserFileNotFoundError, UserRuntimeError
from ..wizard import door
from .common import end_block, full_path, parser
from .init import DEFAULT_OUT

ENDS = {
    "finished": "The wizard is closed.",
    "idle": f"The wizard stopped: nobody had used it for {door.IDLE_SECONDS // 3600} hours.",
    "stopped": "The wizard stopped.",
}


def open_browser(address: str) -> None:
    """Open the page, or say that no browser did. It runs beside the server,
    since some browsers hold this call until they are closed."""
    try:
        opened = webbrowser.open_new_tab(address)
    except Exception:                        # a browser that won't start never stops the wizard
        opened = False
    if not opened:
        print("No browser opened. Copy the address above into one.", flush=True)


def main(argv: list[str] | None = None) -> int:
    p = parser("wizard", "The setup wizard: a page in your browser, on this computer only.",
               "rapid-mmm wizard")
    p.add_argument("csv", nargs="?",
                   help="your weekly CSV, read where it is (without it, you choose one in the page, which copies it)")
    p.add_argument("--out", default=DEFAULT_OUT, metavar="FOLDER",
                   help=f"your models folder (default: {DEFAULT_OUT})")
    p.add_argument("--no-open", action="store_true", help="print the address and open no browser")
    a = p.parse_args(argv)

    csv = Path(a.csv).resolve() if a.csv else None
    if csv is not None and not csv.is_file():
        raise UserFileNotFoundError(
            what=f"there is no file {csv}.",
            why="the wizard reads the file you name where it is.",
            next_step="check the path, or run rapid-mmm wizard on its own and choose the file in the page.")
    try:
        server = door.Server(Path(a.out).resolve(), csv)
    except OSError as e:
        raise UserRuntimeError(
            what=f"the wizard couldn't open an address on this computer ({e.strerror or e}).",
            why=f"it needs a free port on {door.HOST}, and security software can block that.",
            next_step=("run rapid-mmm wizard again. If it fails again, allow Python to listen on this computer, or "
                       "use rapid-mmm init, which needs no address.")) from e

    with server:
        print(f"The setup wizard is running on this computer only:\n\n  {server.address}\n\n"
              f"Models folder: {full_path(a.out)}\n"
              "The address works once. To stop the wizard, press Finish in the page or Ctrl+C here.", flush=True)
        if not a.no_open:
            threading.Thread(target=open_browser, args=(server.address,), daemon=True).start()
        try:
            ended = server.run()
        except KeyboardInterrupt:
            ended = "stopped"
    print(f"\n{ENDS[ended]}")
    print(end_block([("Your data's copy", path) for path in server.stored],
                    "to open it again, run rapid-mmm wizard"))
    return 0
