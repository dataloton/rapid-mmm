"""rapid-mmm setup: one engine in its own environment, checked that it imports.

    rapid-mmm setup pymc                 makes .venv-pymc in this folder
    rapid-mmm setup meridian --env PATH  makes it somewhere else
    rapid-mmm setup hb --print-only      shows the commands and changes nothing

It never changes the rapid-mmm that runs it. Windows won't replace a program
that is running, and `uv tool install` on an install whose server an AI app
has open left it without its packages (measured 2026-12-22), so each engine
gets a separate environment. That also keeps PyMC-Marketing and Meridian
apart, which need different versions of ArviZ.

An environment it made holds a marker file; any other folder is refused, so
it can't break one of the user's own. Whether the engine works is doctor's
own check (`doctor.engine_check`), run by the new environment's Python.

Standard library only.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import NoReturn

from .. import __version__, errors
from ..checkout import checkout_root
from ..errors import UserRuntimeError, UserValueError
from ..textfiles import write_text
from . import connect, doctor
from .common import end_block, parser

NAMES = {**doctor.ENGINE_NAMES, "hb": "hb"}         # as a sentence names them
FIT = {"meridian": "rapid-mmm-fit", "pymc": "rapid-mmm-fit-pymc",
       "robyn": "rapid-mmm-fit-robyn", "hb": "rapid-mmm-fit-hb"}
# Seconds. A first import of PyMC-Marketing in a new environment took 47 s
# on a laptop (2026-12-22), and setup always meets the first one.
IMPORT_WAIT = 300
MARKER = "rapid-mmm-setup.json"
# Windows' two errors for a file another program has open, by number: the
# words are in Windows' own language. uv writes "(os error 5)", pip "[WinError 5]".
HELD = re.compile(r"(?:os error|WinError) (5|32)\b")
HELD_WORDS = {"5": "Access is denied", "32": "being used by another process"}
ERROR_LINES = 8                                     # the rest is on screen above


# ---------------------------------------------------------------- the commands

def env_python(env: Path) -> Path:
    return env / ("Scripts/python.exe" if errors.platform_name() == "win32" else "bin/python")


def fit_command(env: Path, engine: str, options: str = "--config CONFIG.json --out FOLDER") -> str:
    suffix = ".exe" if errors.platform_name() == "win32" else ""
    text = f"{errors.program(env_python(env).with_name(FIT[engine] + suffix))} {options}"
    if engine == "robyn":                           # R's reticulate needs the Python with nevergrad
        text += f" --python {connect.shell_word(str(env_python(env)))}"
    return text


def shown(cmd: list[str]) -> str:
    """A command as the user can paste it: PowerShell on Windows."""
    first, *rest = map(str, cmd)
    first = errors.program(first) if re.search(r"[\\/]", first) else first
    return " ".join([first, *map(connect.shell_word, rest)])


def uv_program() -> str | None:
    return "uv" if shutil.which("uv") else None


def find_python(version: str) -> str | None:
    """The full path of this computer's Python `version`, or None."""
    launcher = shutil.which("py") if errors.platform_name() == "win32" else None
    if launcher:
        try:
            got = subprocess.run(
                [launcher, f"-{version}", "-c", "import sys; print(sys.executable)"],
                capture_output=True, text=True, timeout=60,
                env={**os.environ, "PYTHON_MANAGER_AUTOMATIC_INSTALL": "false"})   # look, don't install
        except (OSError, subprocess.SubprocessError):
            pass
        else:
            if got.returncode == 0 and got.stdout.strip():
                return got.stdout.strip().splitlines()[-1]
    return shutil.which(f"python{version}")


def python_for(engine: str) -> str:
    """This Python's version if the engine supports it, else the newest it does."""
    running = "{}.{}".format(*errors.running_python())
    versions = errors.supported_versions(engine)
    return running if running in versions or not versions else versions[-1]


def _uv() -> str:
    uv = uv_program()
    if uv is None:
        raise UserRuntimeError(
            what="uv isn't on PATH, and setup needs it here.",
            why="this rapid-mmm, or the environment to finish, was installed with uv.",
            next_step="install uv (https://docs.astral.sh/uv/getting-started/installation/), "
                      "open a new terminal and run it again.")
    return uv


def make_command(env: Path, engine: str, installer: str, version: str) -> list[str]:
    if installer == "uv":                           # uv downloads the Python if it isn't there
        existing = ["--allow-existing"] if env.is_dir() and any(env.iterdir()) else []
        return [_uv(), "venv", *existing, "--python", version, str(env)]
    running = "{}.{}".format(*errors.running_python())
    python = sys.executable if version == running else find_python(version)
    if python is None:
        raise UserRuntimeError(
            what=f"{NAMES[engine]} needs another Python, and Python {version} wasn't found on this computer.",
            why=(f"its packages install only on Python {' or '.join(errors.supported_versions(engine))}, and "
                 f"this rapid-mmm runs on Python {running}."),
            next_step=errors.other_python_steps(engine, version))
    return [python, "-m", "venv", str(env)]


def install_command(env: Path, engine: str, installer: str, again: bool = False) -> list[str]:
    """`again` reinstalls every package: after an install that was stopped
    half-way, a plain one can report success and leave packages missing."""
    spec, python = f"rapid-mmm[{engine}]=={__version__}", str(env_python(env))
    if installer == "uv":
        return [_uv(), "pip", "install", "--python", python, *(["--reinstall"] if again else []), spec]
    return [python, "-m", "pip", "install", *(["--force-reinstall"] if again else []), spec]


# ---------------------------------------------------------------- running them

def _clean_env() -> dict[str, str]:
    """This process's settings without the two that would show the new
    environment's Python another one's packages."""
    return {k: v for k, v in os.environ.items() if k.upper() not in ("PYTHONPATH", "PYTHONHOME")}


def run_installer(cmd: list[str]) -> tuple[int, str]:
    """(exit status, what it printed); each line is shown as it comes."""
    lines = []
    try:
        with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                              encoding="utf-8", errors="replace", env=_clean_env()) as process:
            for line in process.stdout:
                lines.append(line)
                print("  " + line.rstrip(), flush=True)
    except OSError as exc:
        return 1, f"error: couldn't start {cmd[0]}: {exc}"
    return process.returncode, "".join(lines)


def check(python: Path, engine: str) -> dict:
    """doctor's check of one engine, by `python` in a fresh process."""
    code = ("import contextlib, io, json\n"
            "from rapid_mmm.cli import doctor\n"
            "with contextlib.redirect_stdout(io.StringIO()):\n"
            f"    row = doctor.engine_check({engine!r}, {IMPORT_WAIT})\n"
            "print(json.dumps(row))")
    try:
        got = subprocess.run([str(python), "-I", "-c", code], capture_output=True, text=True,
                             encoding="utf-8", errors="replace", env=_clean_env(), timeout=IMPORT_WAIT + 60)
    except subprocess.TimeoutExpired:
        modules = doctor.ENGINE_IMPORTS[engine]
        return {"state": "unchecked", "seconds": IMPORT_WAIT,
                "by_hand": f'{errors.program(python)} -c "import {modules}"'}
    except OSError as exc:
        last = f"couldn't start {python}: {exc}"
    else:
        lines = [line.strip() for line in got.stdout.splitlines() if line.strip()]
        for line in reversed(lines if got.returncode == 0 else []):
            try:                              # a library may print at exit, after the answer
                row = json.loads(line)
            except ValueError:
                continue
            if isinstance(row, dict) and "state" in row:
                return row
        said = [line.strip() for line in got.stderr.splitlines() if line.strip()]
        last = said[-1] if said else f"exit status {got.returncode}"
    return {"state": "broken", "reason": last, "fix": "fix what it names"}


# ---------------------------------------------------------------- what is there already

def source_checkout() -> Path | None:
    """The checkout this rapid-mmm runs from, or None for an installed one
    (also one installed in an environment that sits inside a checkout)."""
    package = Path(os.path.realpath(__file__)).parents[1]
    root = checkout_root(package)
    return root if root and package == Path(os.path.realpath(root / "src" / "rapid_mmm")) else None


def marker(env: Path) -> dict | None:
    """What setup recorded when it made `env`, or None if it didn't make it."""
    try:
        got = json.loads((env / MARKER).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return got if isinstance(got, dict) and got.get("engine") in NAMES else None


def _runs_from(env: Path) -> bool:
    try:
        return os.path.samefile(env, sys.prefix)
    except OSError:
        return False


# ---------------------------------------------------------------- the messages

def _sentence(text: str) -> str:
    return text.strip().rstrip(".")


def _installer_error(text: str) -> str:
    """The installer's error, from its first error line on, on one line."""
    lines = [line.strip() for line in text.splitlines()
             if line.strip() and not line.strip().startswith("[notice]")]
    first = next((i for i, line in enumerate(lines) if re.match(r"(?i)error\b|×", line)), None)
    kept = lines[-3:] if first is None else lines[first:first + ERROR_LINES]
    return _sentence(" ".join(kept)) or "no message"


def install_failed(env: Path, engine: str, text: str, again: str) -> NoReturn:
    name = NAMES[engine]
    held = HELD.search(text) if errors.platform_name() == "win32" else None
    if held:
        raise UserRuntimeError(
            what=(f"Windows wouldn't let the installer change a file in {env} ({HELD_WORDS[held[1]]}), so "
                  f"{name} isn't ready."),
            why=("a program is probably using that environment: a fit, a notebook, or an AI app whose server "
                 "runs from it. Antivirus or folder permissions can also cause this."),
            next_step=(f"close that program, wait 5 seconds, then run {again} again. The rapid-mmm you ran "
                       "this from wasn't changed."))
    raise UserRuntimeError(
        what=f"{name} couldn't be installed in {env}.",
        why=f"the installer stopped with: {_installer_error(text)}.",
        next_step=(f"fix what it names (often the internet connection or disk space), then run {again} again. "
                   "The rapid-mmm you ran this from wasn't changed."))


def not_ready(env: Path, engine: str, row: dict, again: str) -> NoReturn:
    """An installed engine whose check didn't say ready."""
    name = NAMES[engine]
    if row["state"] == "unchecked":
        raise UserRuntimeError(
            what=f"{name} is installed in {env}, but I couldn't confirm that it imports.",
            why=f"the import took more than {IMPORT_WAIT} seconds, so setup stopped waiting.",
            next_step=f"run it by hand to see whether it works: {row['by_hand']}.")
    if row["state"] == "broken":
        raise UserRuntimeError(
            what=f"{name} is installed in {env}, but it doesn't import.",
            why=f"{_sentence(row['reason'])}.",
            next_step=f"{_sentence(row['fix'])}. Then run {again} again.")
    raise UserRuntimeError(
        what=f"The installer finished, but {name} isn't ready in {env}.",
        why=_sentence(row.get("reason") or "some of its packages are missing there") + ".",
        next_step=f"run {again} again, which reinstalls every package.")


def check_r(env: Path, again: str) -> None:
    """Robyn's R side: checked, never installed."""
    r = doctor._r_for_robyn()
    if r.get("robyn"):
        return
    missing = "R doesn't have the Robyn package" if r.get("rscript") else "R wasn't found"
    raise UserRuntimeError(
        what=f"Robyn's Python side is ready in {env}, but {missing}.",
        why="Robyn runs in R, and setup doesn't install R or its packages.",
        next_step=f"{_sentence(r['fix'])}. Then run {again} again.")


def refuse(env: Path, engine: str, made: dict | None) -> None:
    """Stop if `env` holds something setup may not change."""
    if made is None:
        raise UserValueError(
            what=f"{env} already exists, and rapid-mmm setup didn't make it.",
            why="setup only changes environments it made, so it can't break yours.",
            next_step="choose another folder with --env PATH.")
    if _runs_from(env):
        raise UserValueError(
            what=f"{env} is the environment this rapid-mmm runs from, and {NAMES[engine]} isn't ready in it.",
            why="setup never changes the rapid-mmm that runs it: an install over running files can break it.",
            next_step="run setup from your other rapid-mmm install, or choose another folder with --env PATH.")
    if made["engine"] != engine:
        raise UserValueError(
            what=f"{env} already exists, and rapid-mmm setup made it for {NAMES[made['engine']]}.",
            why="each engine gets its own environment, because some can't share one.",
            next_step="choose another folder with --env PATH.")


def confirm(question: str, yes: bool) -> bool:
    if yes:
        return True
    if connect.interactive():
        try:
            return connect.ask(f"{question} [y/N]: ").lower() in ("y", "yes")
        except EOFError:            # Windows calls its null device a terminal
            print()
    raise UserValueError(
        what="rapid-mmm setup needs a yes before it installs anything, and there is nobody to ask.",
        why="it was started by another program, not typed in a terminal.",
        next_step="add --yes to run the commands shown above, or --print-only to only show them.")


# ---------------------------------------------------------------- the command

def _checked(env: Path, engine: str) -> dict:
    print(f"Checking that {NAMES[engine]} imports in {env} (up to {IMPORT_WAIT} seconds)…", flush=True)
    return check(env_python(env), engine)


def _next(env: Path, engine: str) -> str:
    return f"fit with a config (rapid-mmm init writes one): {fit_command(env, engine)}"


def main(argv: list[str] | None = None) -> int:
    p = parser("setup", "Install one engine in its own environment and check that it imports. Shows the "
                        "commands and asks first; the rapid-mmm you run it from isn't changed.",
               "rapid-mmm setup pymc")
    p.add_argument("engine", help="meridian, pymc, robyn or hb")
    p.add_argument("--env", metavar="PATH",
                   help="the environment's folder (default: .venv-<engine> in the current folder)")
    p.add_argument("--yes", action="store_true", help="run the commands without asking")
    p.add_argument("--print-only", action="store_true", help="show the commands and change nothing")
    args = p.parse_args(argv)
    engine = args.engine.lower()
    if engine not in FIT:
        raise UserValueError(
            what=f"rapid-mmm setup doesn't know the engine {args.engine!r}.",
            why=f"it sets up one of: {', '.join(FIT)}.",
            next_step="run rapid-mmm setup with one of those, for example: rapid-mmm setup pymc")
    name = NAMES[engine]
    env = Path(args.env).expanduser().resolve() if args.env else Path.cwd().resolve() / f".venv-{engine}"
    again = f"rapid-mmm setup {engine}" + (f" --env {connect.shell_word(str(env))}" if args.env else "")

    root = source_checkout()
    if root is not None:
        raise UserRuntimeError(
            what=f"This rapid-mmm runs from the source checkout {root}, so setup can't install the same version.",
            why="setup installs the released version from PyPI, and a checkout's code may not be released.",
            next_step=("make an environment and install the checkout in it: "
                       f"{errors.program(sys.executable)} -m venv {connect.shell_word(str(env))}, then "
                       f"{errors.program(env_python(env))} -m pip install -e "
                       f"{connect.shell_word(f'{root}[{engine}]')}"))
    if engine in errors.CPU_NEEDS_AVX2:
        problem = errors.avx2_problem(f"rapid-mmm setup {engine}")
        if problem is not None:
            raise problem

    made = marker(env)
    installer = (made or {}).get("installer") or ("uv" if errors.install_mode() in ("uv", "uv-tool") else "pip")
    there = env.exists() and not (env.is_dir() and not any(env.iterdir()))      # an empty folder is free
    if there and env_python(env).is_file():
        row = _checked(env, engine)
        if row["state"] == "ready":
            if engine == "robyn":
                check_r(env, again)
            print(f"{name} already works in {env}, so nothing was changed.")
            if row.get("version") != __version__:
                print(f"It has rapid-mmm {row.get('version')}, and this is rapid-mmm {__version__}. To update "
                      f"it: {shown(install_command(env, engine, installer))}")
            print(end_block([], _next(env, engine), nothing="nothing, it was ready"))
            return 0
        if row["state"] == "unchecked":             # not known to be wrong: nothing to repair
            not_ready(env, engine, row, again)
        if made and row.get("reason"):
            print(f"{name} isn't ready there: {row['reason']}")
    if there:
        refuse(env, engine, made)

    version = python_for(engine)
    commands = []
    if not env_python(env).is_file():
        commands.append(make_command(env, engine, installer, version))
    commands.append(install_command(env, engine, installer, again=there))
    print(f"{name} goes in its own environment; the rapid-mmm you run this from isn't changed.")
    print(f"Folder: {env}")
    if len(commands) == 2:
        print(f"Python: Python {version}")
    print("Commands:")
    print("\n".join(f"  {shown(cmd)}" for cmd in commands))
    print()
    if args.print_only:
        print(end_block([], f"run those commands, or: {again}", nothing="nothing (--print-only)"))
        return 0
    if not confirm(f"{'Reinstall' if there else 'Install'} {name} in {env}?", args.yes):
        print(end_block([], f"run it again when you want it: {again}", nothing="nothing, you didn't say yes"))
        return 0

    for cmd in commands:
        try:
            status, text = run_installer(cmd)
        finally:
            # Written even if the first command fails or is stopped, so the
            # next run carries on in the folder instead of refusing it.
            if env.is_dir() and marker(env) is None:
                write_text(env / MARKER, json.dumps({
                    "engine": engine, "installer": installer, "rapid_mmm": __version__,
                    "note": "Made by rapid-mmm setup, which only changes environments with this file."},
                    indent=2) + "\n")
        if status:
            install_failed(env, engine, text, again)
    row = _checked(env, engine)
    if row["state"] != "ready":
        not_ready(env, engine, row, again)
    if engine == "robyn":
        check_r(env, again)
    print(f"{name} is installed and imports.")
    print()
    print(end_block([(f"{name}'s environment", env)], _next(env, engine)))
    return 0
