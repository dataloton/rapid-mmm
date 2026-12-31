"""rapid-mmm doctor: what's installed, what works here, and what to fix.

    rapid-mmm doctor            read-only: prints the findings
    rapid-mmm doctor --report   also writes them, with the last error log,
                                to one file to attach to an issue

It reports, each with the exact command for any gap:
- the version, the Python, and how rapid-mmm was installed;
- the computer's memory and free disk space, against what fitting needs;
- whether the `rapid-mmm` command is on PATH, with its full path either way;
- each engine and extra: ready, not installed (with the install command for
  this installation), or one this Python or CPU can't run (with the reason
  and the way round it), or installed but failing to import (PyMC-Marketing
  under ArviZ 1.4, with the reinstall that fixes it), plus R for Robyn;
- the upgrade command, and on Windows what "Access is denied" or "being
  used by another process" from it means (the AI app's server is holding
  the files) and the command that repairs the install;
- where the models come from, and whether they load;
- rapid-mmm's user folder and the experiment registry, and whether they
  can be written to;
- last, the engines in short: "Ready: …" and "Not installed: …", each with
  its reason and fix, and a warning when fewer than two are ready. An
  engine in an environment `rapid-mmm setup` made in this folder counts.

A gap never stops it. The exit status is 1 only when the core can't work:
an unsupported Python, models that don't load, or a user folder that can't
be written to.

`gather()` collects the facts, `render()` turns them into text, so both
can be tested. gather says one line, "Checking PyMC-Marketing…", before
the import it times out after IMPORT_TIMEOUT seconds; nothing else. It
prints it, unless the caller passes its own `say`.

Standard library only.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import sysconfig
import tempfile
import textwrap
from datetime import datetime
from importlib import metadata, util
from pathlib import Path

from .. import __version__, errors
from .common import end_block, parser

MIN_PYTHON = (3, 12)
ENGINES = ("meridian", "pymc", "robyn", "hb")
ENGINE_NAMES = {"meridian": "Google Meridian", "pymc": "PyMC-Marketing", "robyn": "Robyn",
                "hb": "hb, Rapid MMM's own engine"}
# What a first report and data check need; doctor offers them as one command.
FIRST_STEPS = ("report", "diagnose")
R_DOWNLOAD = "https://www.r-project.org/"
R_PACKAGE = 'install.packages("Robyn")'
ROUTES = {"uv-tool": "as a uv tool (uv tool install)", "pipx": "as a pipx app",
          "uv": "with uv pip", "pip": "with pip"}
# An engine that is installed is imported in a child process (seconds, so
# not in this one): an installed package can still fail to import.
ENGINE_IMPORTS = {"meridian": "meridian.model.model, meridian.analysis.analyzer",
                  "pymc": "pymc_marketing", "robyn": "nevergrad", "hb": "pymc, arviz"}
# doctor itself tries only the engine known to have broken this way, since
# each import takes seconds; rapid-mmm setup tries the one it installed.
IMPORTS = {"pymc": ENGINE_IMPORTS["pymc"]}
# Seconds; a longer import is reported as not checked. A first import of
# PyMC-Marketing in a new environment took 47 s on a laptop (2026-12-22).
IMPORT_TIMEOUT = 120
# ArviZ 1.4 (2026-12-21) moved compute_ecdf, which PyMC-Marketing 1.6
# imports; the pymc extra pins arviz<1.4, so reinstalling it brings it back.
ARVIZ_14 = "cannot import name 'compute_ecdf'"
# Windows won't replace a program file another process has open, and the AI
# app's rapid-mmm server runs from this install while the app is open.
FILES_HELD = ('if it stops with "Access is denied" or "being used by another process", the AI app\'s '
              "rapid-mmm server is holding the files: quit the app, wait 5 seconds, then run")
# docs/requirements.md, "Memory" and "Disk" (a test holds them equal): what
# fitting needs. Reading results needs less, so a gap here is a note.
MEMORY_GB = {"minimum": 8, "recommended": 16}
DISK_GB = {"hb and PyMC-Marketing": 5, "all four engines": 10}
# A system can report a little less than is installed (a Linux kernel keeps
# some back), so a computer sold as 8 GB may say 7.6. My margin: 10%.
MEMORY_MARGIN = 0.9


# ---------------------------------------------------------------- the facts

class Checking(str):
    """A progress line. It also carries, for the wizard's page, which engine
    is being checked and in which environment (None: this one)."""
    engine: str
    env: str | None

    def __new__(cls, engine: str, env: str | None = None):
        line = super().__new__(cls, f"Checking {ENGINE_NAMES[engine]}{f' in {env}' if env else ''}…")
        line.engine, line.env = engine, env
        return line


def _say(line: str) -> None:
    """Where doctor's progress lines go unless a caller gives its own."""
    print(line, flush=True)


def _windows_memory() -> int | None:
    """The memory installed, or the memory Windows can use where it doesn't know."""
    import ctypes
    kernel = ctypes.WinDLL("kernel32")
    installed = ctypes.c_ulonglong()                    # in kilobytes
    if kernel.GetPhysicallyInstalledSystemMemory(ctypes.byref(installed)) and installed.value:
        return installed.value * 1024

    class Status(ctypes.Structure):
        _fields_ = [("size", ctypes.c_ulong), ("load", ctypes.c_ulong),
                    *((name, ctypes.c_ulonglong) for name in (
                        "total", "free", "total_page", "free_page", "total_virtual", "free_virtual",
                        "free_extended"))]

    status = Status(size=ctypes.sizeof(Status))
    return status.total if kernel.GlobalMemoryStatusEx(ctypes.byref(status)) else None


def _memory_bytes() -> int | None:
    """This computer's memory, or None when the system doesn't say."""
    try:
        if errors.this_platform() == "win32":
            return _windows_memory()
        if errors.this_platform() == "darwin":
            return int(errors._sysctl("hw.memsize") or 0) or None
        return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
    except (OSError, ValueError, AttributeError):
        return None


def _computer() -> dict:
    """Memory, the free disk space where setup and init would write (this
    folder), and whether the processor has AVX2; None for one not known."""
    folder = Path.cwd()
    memory = _memory_bytes()
    try:
        disk = shutil.disk_usage(folder).free
    except OSError:
        disk = None
    return {"memory_gb": None if memory is None else memory / 1024**3,
            "disk_gb": None if disk is None else disk / 1024**3,
            "folder": str(folder), "avx2": errors.cpu_avx2(), "avx2_matters": errors.avx2_matters()}


def _python() -> dict:
    version = tuple(sys.version_info[:3])
    return {"version": ".".join(map(str, version)), "executable": sys.executable,
            "supported": version[:2] >= MIN_PYTHON}


def _install() -> dict:
    try:
        metadata.distribution("rapid-mmm")
        installed = True
    except metadata.PackageNotFoundError:
        installed = False
    return {"mode": errors.install_mode(), "installed": installed, "environment": sys.prefix,
            "code": str(Path(__file__).resolve().parents[1])}


def _scripts_dir() -> Path:
    """Where this Python's commands are installed: next to python on Linux
    and macOS, in Scripts\\ on Windows (never guessed from sys.executable)."""
    return Path(sysconfig.get_path("scripts"))


def _upgrade_command(mode: str) -> str:
    if mode == "uv-tool":
        return "uv tool upgrade rapid-mmm"
    if mode == "pipx":
        return "pipx upgrade rapid-mmm"
    if mode == "uv":
        return f'uv pip install --python "{sys.executable}" --upgrade rapid-mmm'
    return f"{errors.program(sys.executable)} -m pip install --upgrade rapid-mmm"


def _files_held(mode: str) -> list[str]:
    """What to do when Windows stops an install or upgrade because the
    server is running. uv can leave a tool's environment half-removed, and
    then a plain retry exits 0 without repairing it; --reinstall does
    (measured with uv 0.13.15, 2026-12-22). Not measured for the others."""
    if mode == "uv-tool":
        return [f"{FILES_HELD}: uv tool upgrade --reinstall rapid-mmm",
                "without --reinstall, uv can report success while the install stays broken"]
    return [f"{FILES_HELD} it again"]


def _command(mode: str) -> dict:
    exe = _scripts_dir() / ("rapid-mmm.exe" if sys.platform == "win32" else "rapid-mmm")
    found = shutil.which("rapid-mmm")
    out = {"path": str(exe), "exists": exe.is_file(), "on_path": found}
    if not out["exists"]:
        out["fix"] = ("install rapid-mmm again in this environment, which writes the command: "
                      + _upgrade_command(mode))
    elif not found:
        by_path = f"{errors.program(exe)} doctor"
        if mode == "uv-tool":
            out["fix"] = "run: uv tool update-shell, then open a new terminal"
        elif mode == "pipx":
            out["fix"] = "run: pipx ensurepath, then open a new terminal"
        else:
            out["fix"] = f"run it by its full path, for example: {by_path}"
    elif not _same_command(found, exe):
        out["other"] = found
    return out


def _same_command(found: str | Path, exe: Path) -> bool:
    """Whether the command PATH finds first is this install's own.

    It is when it is the same file (a link: uv links a tool's commands into
    its bin folder on Linux and macOS) or a copy with the same bytes (uv
    copies them there on Windows; uv's docs, "Tool executables", read
    2026-12-14). A command starts the Python it was written for, so a copy
    with the same bytes starts this install, and another install's command
    has other bytes.
    """
    if _same_file(found, exe):
        return True
    try:
        return (os.path.getsize(found) == os.path.getsize(exe)
                and Path(found).read_bytes() == exe.read_bytes())
    except OSError:
        return False


def _same_file(a: str | Path, b: str | Path) -> bool:
    try:
        return os.path.samefile(a, b)
    except OSError:
        return False


def _found(module: str) -> bool:
    """Whether a top-level package can be found, without importing it."""
    try:
        return util.find_spec(module) is not None
    except (ImportError, ValueError):
        return False


def _extras(say=_say) -> list[dict]:
    """Each extra as ready, missing or unavailable, with what to do."""
    cant = errors.engines_this_python_cant_run()
    installed = set(errors.installed_extras())
    return [_extra(extra, cant, installed, IMPORTS.get(extra), IMPORT_TIMEOUT, say)
            for extra in errors.EXTRA_PURPOSE]


def _extra(extra: str, cant: dict[str, str], installed: set[str], modules: str | None,
           timeout: int, say=_say) -> dict:
    """One extra as ready, missing, unavailable, broken or unchecked, with
    what to do. An installed one is imported (`modules`) when any are named."""
    purpose = errors.EXTRA_PURPOSE[extra]
    row = {"extra": extra, "purpose": purpose, "engine": extra in ENGINES}
    if extra in cant:
        row.update(state="unavailable", reason=cant[extra])
    elif not errors.extra_available_here(extra):
        row.update(state="unavailable", reason=errors.missing_extra(extra, purpose).message)
    elif errors._extra_requirements(extra):
        row.update(state="ready" if extra in installed else "missing")
    else:
        # No installed metadata (a checkout on the Python path): look for
        # the extra's packages instead of calling everything missing.
        packages = [m for m, e in errors.MODULE_EXTRAS.items() if e == extra]
        row.update(state="ready" if packages and all(map(_found, packages)) else "missing",
                   guessed=True)
    if row["state"] == "ready" and modules:
        say(Checking(extra))              # the one line doctor says while it gathers: the import takes seconds
        try:
            failed = _import_error(modules, timeout)
        except subprocess.TimeoutExpired:
            row.update(_unchecked(modules, timeout))
        else:
            if failed:
                row.update(_broken(extra, failed))
    if row["state"] == "missing":
        row["fix"] = errors.install_command(extra)
    return row


def engine_check(engine: str, timeout: int = IMPORT_TIMEOUT) -> dict:
    """What doctor says about one engine in the Python running this, with
    its import tried whichever engine it is, and rapid-mmm's version here.
    `rapid-mmm setup` runs it with the Python of the environment it made,
    so versions and commands in the answer are that environment's."""
    row = _extra(engine, errors.engines_this_python_cant_run(), set(errors.installed_extras()),
                 ENGINE_IMPORTS[engine], timeout)
    return {**row, "version": __version__}


def _import_error(module: str, timeout: int = IMPORT_TIMEOUT) -> str | None:
    """The last line of the error from importing `module` in this Python, or
    None if it imports. Raises subprocess.TimeoutExpired after `timeout` seconds."""
    try:
        got = subprocess.run([sys.executable, "-c", f"import {module}"],
                             capture_output=True, text=True, timeout=timeout)
    except OSError as exc:
        return f"couldn't start {sys.executable}: {exc}"
    if got.returncode == 0:
        return None
    lines = [line for line in (got.stderr or "").splitlines() if line.strip()]
    return lines[-1].strip() if lines else f"exit status {got.returncode}"


def _unchecked(module: str, timeout: int) -> dict:
    """An installed extra whose import didn't finish in time: not known to work or to fail."""
    by_hand = f'{errors.program(sys.executable)} -c "import {module}"'
    return {"state": "unchecked", "by_hand": by_hand, "seconds": timeout,
            "reason": f"importing {module} took more than {timeout} seconds, so doctor stopped waiting",
            "fix": f"run the import by hand to see whether it works: {by_hand}"}


def _broken(extra: str, error: str) -> dict:
    """An installed extra that doesn't import: why, and what to do."""
    if ARVIZ_14 in error:
        try:
            have = metadata.version("arviz")
        except metadata.PackageNotFoundError:
            have = None
        return {"state": "broken", "arviz": have,
                "reason": ((f"ArviZ {have} is installed. " if have else "")
                           + f"ArviZ 1.4 moved compute_ecdf, which PyMC-Marketing imports ({error})"),
                "fix": f"reinstall it, which brings arviz<1.4: {errors.install_command(extra)}"}
    return {"state": "broken", "reason": error,
            "fix": f"reinstall it: {errors.install_command(extra)}"}


def _r_for_robyn() -> dict:
    """Robyn runs in R: where Rscript is, and whether R has the Robyn package."""
    from ..robyn_export import find_rscript
    try:
        rscript = find_rscript()
    except errors.UserFacingError:
        return {"rscript": None,
                "fix": (f"install R from {R_DOWNLOAD}, then in R run: {R_PACKAGE}. "
                        "If R is installed somewhere unusual, set RSCRIPT to the full path of Rscript.")}
    try:
        got = subprocess.run([rscript, "-e", "cat(as.character(packageVersion('Robyn')))"],
                             capture_output=True, text=True, timeout=60)
        version = got.stdout.strip() if got.returncode == 0 else None
    except (OSError, subprocess.SubprocessError):
        version = None
    # Shown with one kind of separator: the Windows lookup returns
    # C:/Program Files/R\R-x.y.z\bin\Rscript.exe. R is started by the path found.
    out = {"rscript": os.path.normpath(rscript), "robyn": version}
    if not version:
        out["fix"] = f"in R, run: {R_PACKAGE}"
    return out


def _models() -> dict:
    from ..models import DEFAULT_DATA_DIR, ModelSet
    if os.environ.get("MMM_MODELS"):
        out = {"source": "MMM_MODELS", "where": os.environ["MMM_MODELS"]}
    elif os.environ.get("MMM_DATA_DIR"):
        out = {"source": "MMM_DATA_DIR", "where": os.environ["MMM_DATA_DIR"]}
    else:
        out = {"source": "the bundled sample", "where": str(DEFAULT_DATA_DIR)}
    try:
        loaded = ModelSet.from_env()
        out["names"] = [*loaded.names, *loaded.evidence]
        out["unfitted"] = loaded.unfitted
    except Exception as exc:
        problem = errors.from_exception(exc, "rapid-mmm doctor")
        if problem is None:
            raise                          # not an explained failure: a bug, for the boundary
        out["problem"] = problem.message
        out["fix"] = problem.next_step
    return out


def _configs(models: dict) -> list[dict]:
    """The fit configs beside the user's own models (never the bundled
    sample's), each with the data file it names when that file is gone."""
    from .common import missing_csv
    from .init import DEFAULT_OUT
    folders = [Path.cwd() / DEFAULT_OUT]
    if models["source"] != "the bundled sample":
        where = Path(models["where"])
        folders.insert(0, where if where.is_dir() else where.parent)
    rows, seen = [], set()
    for folder in folders:
        for config in sorted((folder / "configs").glob("*.json")):
            if config.resolve() in seen:
                continue
            seen.add(config.resolve())
            rows.append({"config": str(config), "missing": missing_csv(config)})
    return rows


def _apps() -> list[dict]:
    """Which AI apps have the server registered for this user (read-only)."""
    from .connect import connected
    return connected()


def _writable(folder: Path) -> bool:
    """Whether a file can be made in `folder` (tried, when it exists), or,
    for a folder that isn't there yet, in the nearest one above it."""
    if folder.is_dir():
        try:
            with tempfile.TemporaryFile(dir=folder):
                return True
        except OSError:
            return False
    above = folder
    while not above.exists() and above.parent != above:
        above = above.parent
    return above.is_dir() and os.access(above, os.W_OK)


def _folders(models_ok: bool) -> list[dict]:
    home = errors.user_data_dir()
    how = ("set by RAPID_MMM_HOME" if os.environ.get("RAPID_MMM_HOME")
           else "outside AppData, shared with Claude Desktop from the Microsoft Store (made by rapid-mmm connect)"
           if errors.this_platform() == "win32" and home == Path(os.path.realpath(errors.shared_home()))
           else "the default for this system")
    rows = [{"name": "User folder", "path": str(home), "note": how, "writable": _writable(home),
             "core": True},
            {"name": "Error logs", "path": str(home / "logs"), "note": "",
             "writable": _writable(home / "logs")}]
    if models_ok or os.environ.get("MMM_EXPERIMENTS"):
        from ..registry import registry_dir
        reg = Path(registry_dir())
        try:
            reg.resolve().relative_to(home)
            where = "in the user folder, since the bundled sample is read-only"
        except ValueError:
            where = "beside the models in use"
        if os.environ.get("MMM_EXPERIMENTS"):
            where = "set by MMM_EXPERIMENTS"
        rows.append({"name": "Experiment registry", "path": str(reg), "note": where,
                     "writable": _writable(reg)})
    else:
        rows.append({"name": "Experiment registry", "path": None, "writable": None,
                     "note": "it sits beside the models, which don't load yet"})
    for row in rows:
        if row["writable"] is False:
            row["fix"] = ("choose a folder this account can write to: set RAPID_MMM_HOME to it"
                          if row.get("core") else
                          f"make {row['path']} writable for this account, or point it elsewhere "
                          "(MMM_EXPERIMENTS for the registry, RAPID_MMM_HOME for the user folder)")
    return rows


def _own_environments(extras: list[dict], say=_say) -> dict[str, dict]:
    """The engines `rapid-mmm setup` put in an environment of their own in
    this folder (.venv-<engine>, with setup's marker file), each checked by
    that environment's own Python. Engines ready here are left out."""
    from . import engine_setup
    out = {}
    for e in extras:
        env = Path.cwd() / f".venv-{e['extra']}"
        python = engine_setup.env_python(env)
        if (not e["engine"] or e["state"] == "ready" or not python.is_file()
                or (engine_setup.marker(env) or {}).get("engine") != e["extra"]):
            continue
        say(Checking(e["extra"], env.name))
        out[e["extra"]] = {**engine_setup.check(python, e["extra"]), "env": env.name}
    return out


def gather(say=_say) -> dict:
    """Everything doctor reports, as plain data. `say` is given each progress
    line ("Checking PyMC-Marketing…"); the command prints them."""
    install = _install()
    models = _models()
    extras = _extras(say)
    robyn = next(e for e in extras if e["extra"] == "robyn")
    return {"version": __version__, "python": _python(), "computer": _computer(), "install": install,
            "command": _command(install["mode"]), "extras": extras, "own": _own_environments(extras, say),
            "r": _r_for_robyn() if robyn["state"] != "unavailable" else None,
            "models": models, "configs": _configs(models), "apps": _apps(),
            "folders": _folders("problem" not in models)}


def core_works(facts: dict) -> bool:
    return not core_problems(facts)


def core_problems(facts: dict) -> list[dict]:
    """What keeps this computer from showing results: Python, the models or the user folder."""
    py, m = facts["python"], facts["models"]
    out = [] if py["supported"] else [{"why": "python", "version": py["version"]}]
    if "problem" in m:
        out.append({"why": "models", "where": m["where"], "problem": m["problem"]})
    return out + [{"why": "folder", "where": f["path"]} for f in facts["folders"]
                  if f.get("core") and f["writable"] is False]


# ---------------------------------------------------------------- the text

def _indent(text: str, by: str = "         ") -> str:
    return textwrap.indent(text, by)


def _line(mark: str, text: str) -> str:
    return f"  {mark:<4} {text}"


SHORT_NAMES = {**ENGINE_NAMES, "hb": "hb"}
# The order the summary names engines in: the two that need only Python first.
SUMMARY_ORDER = ("hb", "pymc", "meridian", "robyn")


def engine_rows(facts: dict) -> list[dict]:
    """Each engine: whether it can fit here and, if not, what is in the way.

    An engine counts when it imports here or in an environment setup made in
    this folder (``env``); Robyn also needs R's Robyn. ``status``: ready,
    missing, broken (installed, but not usable) or unavailable (it can't run
    on this computer). Each of the ``steps`` has a code (``why``) and its
    ``commands``, for the wizard's page, and the same in the summary's words
    (``said`` and ``fix``). Where an installed engine doesn't import, the
    page's command makes an environment of its own: the wizard runs from the
    installation that a reinstall would replace, and Windows won't replace a
    program that is running.
    """
    from . import engine_setup
    # setup refuses to run from a source checkout: name the install command there.
    checkout = engine_setup.source_checkout() is not None
    extras = {e["extra"]: e for e in facts["extras"] if e["engine"]}
    own, r = facts.get("own") or {}, facts.get("r") or {}
    rows = []
    for engine in SUMMARY_ORDER:
        e, there, steps = extras[engine], own.get(engine) or {}, []
        add = errors.install_command(engine) if checkout else f"rapid-mmm setup {engine}"
        commands = errors.install_commands(engine) if checkout else [add]
        if e["state"] == "ready" or there.get("state") == "ready":
            pass
        elif e["state"] == "unavailable" and engine in errors.CPU_NEEDS_AVX2 and "AVX2" in e["reason"]:
            steps.append({"why": "avx2", "commands": [], "said": "needs AVX2, or use the Colab notebook",
                          "fix": errors.AVX2_DOCS})
        elif there or e["state"] in ("broken", "unchecked"):
            found = there or e
            waited = found["state"] == "unchecked"
            steps.append({"why": "unchecked" if waited else "arviz" if found.get("arviz") else "broken",
                          "commands": [found["by_hand"]] if waited else commands, "arviz": found.get("arviz"),
                          "seconds": (found.get("seconds") or (engine_setup.IMPORT_WAIT if there else IMPORT_TIMEOUT)
                                      if waited else None),
                          "said": (f"in {there['env']}" if there else "installed")
                                  + (", but it couldn't be checked" if waited else ", but it doesn't import"),
                          "fix": add if there else e["fix"]})
        elif e["state"] == "unavailable":          # setup makes an environment with a Python it runs on
            steps.append({"why": "python",
                          "commands": errors.other_python_commands(engine, "3.13") if checkout else commands,
                          "said": f"doesn't run on Python {facts['python']['version']}",
                          "fix": errors.other_python_steps(engine, "3.13").rstrip(".") if checkout else add})
        else:
            steps.append({"why": "missing", "commands": commands, "fix": add,
                          "said": "its Python package isn't installed" if engine == "robyn" else "not installed"})
        if engine == "robyn" and facts.get("r") is not None and not r.get("robyn"):
            steps.append({"why": "r_package" if r.get("rscript") else "r", "commands": [R_PACKAGE],
                          "said": "R has no Robyn package" if r.get("rscript") else "R not found",
                          "fix": r.get("fix") or f"install R from {R_DOWNLOAD}"})
        reasons = {s["why"] for s in steps}
        rows.append({"engine": engine, "steps": steps,
                     "env": there.get("env") if e["state"] != "ready" else None,
                     "status": ("ready" if not steps else "unavailable" if "avx2" in reasons
                                else "broken" if reasons & {"broken", "arviz", "unchecked"} else "missing")})
    return rows


def engine_summary(facts: dict) -> tuple[dict[str, str], dict[str, str]]:
    """({engine: its name} for those that can fit, {engine: why not and the
    fix} for the rest), from `engine_rows`."""
    ready, gaps = {}, {}
    for row in engine_rows(facts):
        engine, steps = row["engine"], row["steps"]
        if not steps:
            ready[engine] = SHORT_NAMES[engine] + (f" (in {row['env']})" if row["env"] else "")
        else:
            gaps[engine] = (f"{'; '.join(s['said'] for s in steps)}. {'How' if row['status'] == 'unavailable' else 'Fix'}: "
                            + "; ".join(s["fix"] for s in steps))
    return ready, gaps


def summary_lines(facts: dict) -> list[str]:
    """doctor's last words: what is ready, what isn't with its fix, and a
    warning when fewer than two engines are (docs/DECISIONS.md, 2026-12-23)."""
    from .. import grades
    ready, gaps = engine_summary(facts)
    out = ["Engines, in short", f"  Ready: {', '.join(ready.values()) or 'none'}"]
    there = [e for e, why in gaps.items() if ", but it " in why]        # installed, and not usable
    for label, names in (("Not installed", [e for e in gaps if e not in there]), ("Installed, not ready", there)):
        if names:
            out.append(f"  {label}: {', '.join(SHORT_NAMES[e] for e in names)}")
            out += [f"    {SHORT_NAMES[e]}: {gaps[e]}" for e in names]
    if len(ready) < 2:
        add = [e for e in ("hb", "pymc") if e in gaps][:2 - len(ready)]
        steps = ", then ".join(gaps[e].split("Fix: ", 1)[1] for e in add)
        verb = "Fix" if set(add) & set(there) else "Add"
        out.append(f"  Warning: {'1 engine is' if ready else 'no engine is'} ready. With fewer than two, agreement "
                   f"can't be checked. A grade above {grades.GRADE_WORDS[grades.agreement_cap()]} "
                   "needs that check, and others."
                   + (f" {verb} {' and '.join(SHORT_NAMES[e] for e in add)}: {steps}" if add else ""))
    return out


def down(value: float) -> float:
    """7.63 -> 7.6; rounded down, so a figure never reads as reaching a limit it is under."""
    return int(value * 10) / 10


def _gb(value: float) -> str:
    """7.63 -> "7.6 GB", 16.0 -> "16 GB"."""
    return f"{down(value):g} GB"


def memory_level(gb: float | None) -> str | None:
    """Memory against what fitting needs: "low" (under the minimum), "some"
    (under the recommended), "enough"; None when it isn't known."""
    if gb is None:
        return None
    return ("low" if gb < MEMORY_GB["minimum"] * MEMORY_MARGIN
            else "some" if gb < MEMORY_GB["recommended"] * MEMORY_MARGIN else "enough")


def disk_level(gb: float | None) -> str | None:
    """The same for free disk space: "low" (under what two engines need),
    "some" (under what all four need), "enough"."""
    if gb is None:
        return None
    return "low" if gb < DISK_GB["hb and PyMC-Marketing"] else "some" if gb < DISK_GB["all four engines"] else "enough"


def computer_lines(computer: dict) -> list[str]:
    """Memory and free disk space against what fitting needs. Notes, never
    faults: reading results works with less."""
    low, good = MEMORY_GB["minimum"], MEMORY_GB["recommended"]
    memory = computer["memory_gb"]
    level = memory_level(memory)
    if level is None:
        out = [_line("note", "memory: couldn't be read")]
    elif level == "low":
        out = [_line("note", f"memory: {_gb(memory)}, under the {low} GB minimum for fitting models")]
    elif level == "some":
        out = [_line("ok", f"memory: {_gb(memory)} (under the recommended {good} GB: fit one engine at a "
                           "time, with other apps closed)")]
    else:
        out = [_line("ok", f"memory: {_gb(memory)}")]
    two, four = DISK_GB["hb and PyMC-Marketing"], DISK_GB["all four engines"]
    disk = computer["disk_gb"]
    level = disk_level(disk)
    if level is None:
        out.append(_line("note", f"free disk space: couldn't be read for {computer['folder']}"))
    else:
        needs = (f" ({two} GB is recommended to add hb and PyMC-Marketing, {four} GB for all four engines)"
                 if level != "enough" else "")
        out.append(_line("note" if level == "low" else "ok",
                         f"free disk space: {_gb(disk)}, on the disk that holds {computer['folder']}{needs}"))
    return out


def for_page(facts: dict) -> dict:
    """What the wizard's system check shows, as data. The page writes the
    sentences; every decision is the one the text below makes."""
    computer, r, mode = facts["computer"], facts["r"], facts["install"]["mode"]
    memory, disk = computer["memory_gb"], computer["disk_gb"]
    forecast = next(e for e in facts["extras"] if e["extra"] == "arima")
    return {
        "problems": core_problems(facts),
        "python": facts["python"]["version"],
        "needs": {"python": ".".join(map(str, MIN_PYTHON)), "memory": MEMORY_GB["minimum"],
                  "memory_good": MEMORY_GB["recommended"], "disk": DISK_GB["hb and PyMC-Marketing"],
                  "disk_good": DISK_GB["all four engines"]},
        "avx2": computer["avx2"] if computer["avx2_matters"] else "not needed",
        "memory": {"gb": None if memory is None else down(memory), "level": memory_level(memory)},
        "disk": {"gb": None if disk is None else down(disk), "level": disk_level(disk)},
        # None: not looked for, because Robyn's own packages can't be installed on this Python.
        "r": None if r is None else {"there": bool(r["rscript"]), "robyn": r.get("robyn")},
        # Of Robyn's two steps R comes first, as in the documents.
        "engines": [{**row, "steps": [{k: s.get(k) for k in ("why", "commands", "seconds", "arviz")}
                                      for s in sorted(row["steps"], key=lambda s: s["why"] not in ("r", "r_package"))]}
                    for row in engine_rows(facts)],
        "forecast": {"ready": forecast["state"] == "ready", **to_install("arima", mode)},
    }


def to_install(extra: str, mode: str) -> dict:
    """The command that adds ``extra`` to this installation. ``stop_first``:
    it replaces the program it is run from, which Windows won't do while the
    wizard is running from it."""
    return {"command": errors.install_command(extra),
            "stop_first": errors.this_platform() == "win32" and mode in ("uv-tool", "pipx")}


def render(facts: dict) -> tuple[str, list[str]]:
    """The findings as text, and the list of things to fix (each with its command)."""
    fixes: list[str] = []
    out = [f"rapid-mmm {facts['version']}", ""]

    py = facts["python"]
    out.append("Python")
    if py["supported"]:
        out.append(_line("ok", f"Python {py['version']} ({py['executable']})"))
    else:
        need = ".".join(map(str, MIN_PYTHON))
        out.append(_line("fix", f"Python {py['version']} ({py['executable']}): rapid-mmm needs "
                                f"Python {need} or later"))
        fixes.append(f"Python {py['version']} is too old: install rapid-mmm on Python {need} or later, "
                     f'for example: uv tool install --python {need} "rapid-mmm[report,diagnose]"')

    out += ["", "Computer", *computer_lines(facts["computer"])]

    ins, cmd = facts["install"], facts["command"]
    out += ["", "Installation"]
    route = ROUTES.get(ins["mode"], ins["mode"])
    if ins["installed"]:
        out.append(_line("ok", f"installed {route}, in {ins['environment']}"))
    else:
        out.append(_line("note", "running from source: rapid-mmm isn't installed in this Python "
                                 f"({ins['environment']}), so extras are found by looking for their packages"))
    out.append(_line("", f"code: {ins['code']}"))
    if "fix" in cmd:
        state = "not on PATH" if cmd["exists"] else "not there"
        out.append(_line("fix", f"the rapid-mmm command: {cmd['path']} ({state})"))
        out.append(_indent(cmd["fix"]))
        fixes.append(f"the rapid-mmm command is {state}: {cmd['fix']}")
    else:
        out.append(_line("ok", f"the rapid-mmm command: {cmd['path']} (on PATH)"))
        if cmd.get("other"):
            out.append(_indent(f"note: typing rapid-mmm runs another copy first, {cmd['other']}"))
    if ins["installed"]:
        out.append(_line("", f"to upgrade: {_upgrade_command(ins['mode'])}"))
        if errors.this_platform() == "win32":
            out += [_indent(line) for line in _files_held(ins["mode"])]

    to_add: list[str] = []

    def extra_lines(rows):
        for e in rows:
            name = ENGINE_NAMES.get(e["extra"], e["purpose"])
            label = f"{name} [{e['extra']}]"
            if e["state"] == "ready":
                out.append(_line("ok", f"{label}: ready"))
            elif e["state"] == "missing":
                out.append(_line("add", f"{label}: not installed"))
                out.append(_indent(f"install it with: {e['fix']}"))
                to_add.append(e["extra"])
            elif e["state"] == "broken":
                out.append(_line("fix", f"{label}: installed, but it doesn't import"))
                out.append(_indent(e["reason"]))
                out.append(_indent(e["fix"]))
                fixes.append(f"{name} doesn't import: {e['fix']}")
            elif e["state"] == "unchecked":
                out.append(_line("note", f"{label}: installed, but couldn't check that it imports"))
                out.append(_indent(e["reason"]))
                out.append(_indent(e["fix"]))
            else:
                out.append(_line("no", f"{label}: can't run here"))
                out.append(_indent(e["reason"]))

    out += ["", "Engines (each fits models; reading models needs none of them)"]
    extra_lines(sorted((e for e in facts["extras"] if e["engine"]),
                       key=lambda e: ENGINES.index(e["extra"])))
    r = facts["r"]
    if r is not None:
        if r.get("robyn"):
            out.append(_line("ok", f"R for Robyn: Robyn {r['robyn']} ({r['rscript']})"))
        else:
            what = (f"R is at {r['rscript']}, without the Robyn package" if r["rscript"]
                    else "R (Rscript) wasn't found")
            out.append(_line("add", f"R for Robyn: {what}"))
            out.append(_indent(r["fix"]))
    out += ["", "Other extras"]
    extra_lines([e for e in facts["extras"] if not e["engine"]])

    m = facts["models"]
    out += ["", "Models"]
    if "problem" in m:
        out.append(_line("fix", f"{m['source']} ({m['where']}): the models don't load"))
        out.append(_indent(m["problem"]))
        fixes.append(f"the models don't load: {m['fix']}")
    else:
        n = len(m["names"])
        out.append(_line("ok", f"{m['source']} ({m['where']}): {n} model{'s' if n != 1 else ''} "
                               f"load{'s' if n == 1 else ''}: {', '.join(m['names'])}"))
        for name, command in (m.get("unfitted") or {}).items():
            out.append(_line("note", f"{name}: not fitted yet"))
            out.append(_indent(f"to fit it: {command}"))

    configs = facts.get("configs") or []
    if configs:
        out += ["", "Fit configs"]
        gone: dict[str, list[str]] = {}
        for c in configs:
            if c["missing"] is None:
                out.append(_line("ok", f"{c['config']}: its data file is there"))
            else:
                out.append(_line("fix", f"{c['config']}: its data file is no longer there"))
                out.append(_indent(f"csv_path names {c['missing']}, and nothing is at that path."))
                gone.setdefault(str(c["missing"]), []).append(Path(c["config"]).name)
        for path, names in gone.items():
            fixes.append(f"the data file {path} is no longer there ({', '.join(names)} can't fit "
                         "or be checked without it): put the file back, or point the configs at "
                         "where it is now with rapid-mmm init NEW_PATH ... --force")

    apps = facts.get("apps") or []
    if apps:
        out += ["", "AI apps"]
        for a in apps:
            if a["names"]:
                names = ", ".join(f'"{n}"' for n in a["names"])
                twice = " (more than one entry: the app shows every tool twice)" if len(a["names"]) > 1 else ""
                out.append(_line("ok", f"{a['label']}: connected as {names}{twice} in {a['path']}"))
            else:
                why = "no rapid-mmm server in" if a["there"] else "no config at"
                out.append(_line("note", f"{a['label']}: not connected ({why} {a['path']})"))
                which = f' --config "{a["path"]}"' if a.get("several") else ""
                out.append(_indent(f"to connect it: rapid-mmm connect {a['app']}{which}"))
            if a.get("apart"):
                which = f' --config "{a["path"]}"' if a.get("several") else ""
                out.append(_indent("its server keeps rapid-mmm's records in the app's private copy of AppData, "
                                   "which rapid-mmm in a terminal doesn't read; to give both one folder: "
                                   f"rapid-mmm connect {a['app']}{which}"))
            if a.get("logs"):
                out.append(_indent(f"its logs (mcp.log says why a server didn't start): {a['logs']}"))

    out += ["", "Folders"]
    for f in facts["folders"]:
        note = f" ({f['note']})" if f["note"] else ""
        if f["path"] is None:
            out.append(_line("note", f"{f['name']}: not known yet{note}"))
        elif f["writable"]:
            out.append(_line("ok", f"{f['name']}: {f['path']}{note}"))
        else:
            out.append(_line("fix", f"{f['name']}: {f['path']}{note}: can't be written to"))
            out.append(_indent(f["fix"]))
            fixes.append(f"{f['name']} can't be written to: {f['fix']}")

    first = [e for e in FIRST_STEPS if e in to_add]
    if first:
        out += ["", f"For a first report and data check, add {' and '.join(first)}:",
                f"  {errors.install_command(first)}"]
    if fixes:
        out += ["", f"To fix ({len(fixes)}):"]
        out += [f"  {i}. {fix}" for i, fix in enumerate(fixes, 1)]
    out += ["", *summary_lines(facts)]
    return "\n".join(out), fixes


def brief(facts: dict) -> tuple[str, list[str]]:
    """The findings in a few lines, for rapid-mmm start, and the things to fix."""
    fixes = render(facts)[1]
    py, ins, cmd, m = facts["python"], facts["install"], facts["command"], facts["models"]
    how = (f"installed {ROUTES.get(ins['mode'], ins['mode'])}" if ins["installed"]
           else "running from source")
    out = [_line("ok" if py["supported"] else "fix",
                 f"rapid-mmm {facts['version']} on Python {py['version']}, {how}")]
    if "fix" in cmd:
        out.append(_line("fix", f"the rapid-mmm command: {cmd['path']} "
                                f"({'not on PATH' if cmd['exists'] else 'not there'})"))
    by_state: dict[str, list[str]] = {"ready": [], "missing": [], "unavailable": [], "broken": [],
                                     "unchecked": []}
    for e in facts["extras"]:
        if e["engine"]:
            there = (facts.get("own") or {}).get(e["extra"]) or {}       # in an environment setup made
            name = ENGINE_NAMES[e["extra"]].split(",")[0]
            if there.get("state") == "ready":
                by_state["ready"].append(f"{name} (in {there['env']})")
            else:
                by_state[e["state"]].append(name)
    words = [f"{label}: {', '.join(names)}" for label, names in (
        ("ready to fit", by_state["ready"]), ("installed but not importing", by_state["broken"]),
        ("installed, import not checked", by_state["unchecked"]),
        ("not installed", by_state["missing"]),
        ("can't run on this computer", by_state["unavailable"])) if names]
    out.append(_line("", "engines, " + "; ".join(words) + " (reading models needs none of them)"))
    if "problem" in m:
        out.append(_line("fix", f"your models ({m['source']}) don't load"))
    else:
        out.append(_line("ok", f"{len(m['names'])} models load from {m['source']}"))
    if fixes:
        out += ["", f"To fix ({len(fixes)}):"]
        out += [f"  {i}. {fix}" for i, fix in enumerate(fixes, 1)]
    return "\n".join(out), fixes


def _last_error_log() -> str:
    logs = sorted((errors.user_data_dir() / "logs").glob("error-*.txt"))
    if not logs:
        return "No error log yet."
    try:
        return f"{logs[-1]}\n\n{logs[-1].read_text(encoding='utf-8', errors='replace')}"
    except OSError:
        return f"{logs[-1]} (couldn't be read)"


def write_report(text: str) -> Path:
    from ..textfiles import write_text
    path = errors.user_data_dir() / f"doctor-report-{datetime.now():%Y%m%d-%H%M%S}.txt"
    write_text(path, f"{text}\n\nLast error log\n--------------\n{_last_error_log()}\n")
    return path


def main(argv: list[str] | None = None) -> int:
    p = parser("doctor", "What's installed, what works on this computer, and what to fix.",
               "rapid-mmm doctor")
    p.add_argument("--report", action="store_true",
                   help="also write the findings and the last error log to one file, to attach to an issue")
    args = p.parse_args(argv)
    facts = gather()
    text, fixes = render(facts)
    print(text)
    print()
    made = []
    if args.report:
        made.append(("Doctor report", write_report(text)))
    if fixes:
        step = "do the first fix above, then run rapid-mmm doctor again."
    elif args.report:
        step = ("read the report (it holds folder paths from this computer), then attach it to "
                f"your issue at {errors.ISSUES}")
    else:
        step = "see the sample models compared and graded, with no fitting: rapid-mmm sample"
    print(end_block(made, step, nothing="nothing: doctor only reads"))
    return 0 if core_works(facts) else 1
