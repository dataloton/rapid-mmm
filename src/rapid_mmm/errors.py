"""Errors a user can act on, and the two places where they meet the user.

Every expected failure is a `UserFacingError` with three parts:
- **what** happened;
- **why**;
- **what to do** next.

Its text is the three parts on labelled lines. The subclasses keep the
built-in type the code raised before (`UserValueError` is a ValueError, and
so on), so callers that catch `ValueError` still work.

Developer invariants, which a user should never meet, raise `InternalError`.

The two boundaries:
- `mcp_guard` wraps a tool for the MCP server. Any failure becomes the SDK's
  `ToolError` carrying the full three-part text. Any other exception would
  reach the client as the bare "Error executing tool <name>".
- `cli_guard` wraps a command's `main`. It prints the three parts and exits
  1, never a traceback. An unexpected exception writes its traceback to a
  file whose path is printed.

Errors from libraries (a missing optional package, a file that isn't there,
a malformed JSON file) can't be rewritten where they are raised, so
`from_exception` turns them into a `UserFacingError` at the boundary.

Standard library only: the server imports this module.
"""

from __future__ import annotations

import functools
import json
import os
import platform
import re
import subprocess
import sys
import traceback
from datetime import datetime
from pathlib import Path
from typing import Callable

DOCS = "https://github.com/dataloton/rapid-mmm/tree/main/docs"


def user_message(*, what: str, why: str, next_step: str) -> str:
    """The three parts as labelled lines: what happened, why, what to do."""
    return (f"What happened: {what.strip()}\n"
            f"Why: {why.strip()}\n"
            f"What to do: {next_step.strip()}")


class UserFacingError(Exception):
    """An expected failure, told in three parts. ``code`` and ``values``: for
    the ones the setup wizard's page says in its own words and languages."""

    def __init__(self, *, what: str, why: str, next_step: str, code: str | None = None, values: dict | None = None):
        for name, value in (("what", what), ("why", why), ("next_step", next_step)):
            if not isinstance(value, str) or not value.strip():
                raise InternalError(f"UserFacingError needs a non-empty {name}")
        self.what, self.why, self.next_step = what.strip(), why.strip(), next_step.strip()
        self.code, self.values = code, values or {}
        super().__init__(self.message)

    @property
    def message(self) -> str:
        return user_message(what=self.what, why=self.why, next_step=self.next_step)

    def __str__(self) -> str:             # KeyError and OSError would format it their way
        return self.message

    def as_dict(self) -> dict:
        return {"what": self.what, "why": self.why, "next_step": self.next_step}


class UserValueError(UserFacingError, ValueError):
    """A value the user gave (an argument, a config field, a data column) can't be used."""


class UserKeyError(UserFacingError, KeyError):
    """A name the user gave (a channel, a model, an experiment) isn't known."""


class UserFileNotFoundError(UserFacingError, FileNotFoundError):
    """A file or folder the user named isn't there."""


class UserRuntimeError(UserFacingError, RuntimeError):
    """Something the user asked for couldn't be done in this environment."""


class MissingExtra(UserFacingError, ImportError):
    """An optional part of rapid-mmm isn't installed."""

    def __init__(self, *, what: str, why: str, next_step: str, extra: str):
        self.extra = extra
        super().__init__(what=what, why=why, next_step=next_step)


class InternalError(ValueError):
    """A developer invariant. A user should never meet one: if they do, it's a bug.

    It subclasses ValueError because these sites raised ValueError before."""


# ---------------------------------------------------------------- extras

# Import name (first part) -> the extra that brings it. numpy and pandas come
# with several extras; "diagnose" is the smallest.
MODULE_EXTRAS = {
    "numpy": "diagnose", "pandas": "diagnose",
    "scipy": "report", "reportlab": "report", "pypdf": "report", "fontTools": "report", "pptx": "report",
    "pymc": "hb", "pytensor": "hb", "arviz": "hb",
    "pymc_marketing": "pymc", "pymc_extras": "pymc",
    "meridian": "meridian", "jax": "meridian", "jaxlib": "meridian", "tensorflow": "meridian",
    "tensorflow_probability": "meridian",
    "nevergrad": "robyn",
    "statsmodels": "arima",
    "pyfixest": "pyfixest",
    "causalpy": "causalpy",
}

EXTRA_PURPOSE = {
    "diagnose": "the data checks",
    "report": "the client report",
    "hb": "rapid-mmm's own hierarchical Bayesian engine",
    "pymc": "fitting with PyMC-Marketing",
    "meridian": "fitting with Google Meridian",
    "robyn": "fitting with Robyn",
    "arima": "the no-media (ARIMA) forecast that models are compared with",
    "pyfixest": "the difference-in-differences readout",
    "causalpy": "the synthetic-control readout",
}

_MARKER_PY = re.compile(r"python_version\s*(<=|<|>=|>|==|!=)\s*['\"](\d+)\.(\d+)['\"]")


def _extra_requirements(extra: str) -> list[tuple[str, str]]:
    """(requirement name, marker text) for each package the extra lists."""
    from importlib import metadata

    try:
        reqs = metadata.requires("rapid-mmm") or []
    except metadata.PackageNotFoundError:
        return []
    out = []
    for req in reqs:
        spec, _, marker = req.partition(";")
        if f'extra == "{extra}"' not in marker and f"extra == '{extra}'" not in marker:
            continue
        name = re.split(r"[\s\[<>=!~;(]", spec.strip(), maxsplit=1)[0]
        out.append((name, marker))
    return out


def platform_name() -> str:
    """sys.platform (a function, so a test can ask for another system)."""
    return sys.platform


def system_name() -> str:
    """This computer's system as its owner knows it: "Windows 11", "macOS 15.1", "Linux"."""
    if platform_name() == "darwin":
        return f"macOS {platform.mac_ver()[0]}".strip()
    return f"Windows {platform.release()}" if platform_name() == "win32" else platform.system() or platform_name()


def running_python() -> tuple[int, int]:
    """(major, minor) of the Python this runs on."""
    return tuple(sys.version_info[:2])


def _python_allowed(marker: str, version: tuple[int, int] | None = None) -> bool:
    """Whether the python_version clauses of `marker` allow this Python."""
    version = version or running_python()
    ops = {"<": lambda a, b: a < b, "<=": lambda a, b: a <= b, ">": lambda a, b: a > b,
           ">=": lambda a, b: a >= b, "==": lambda a, b: a == b, "!=": lambda a, b: a != b}
    return all(ops[op](version, (int(ma), int(mi))) for op, ma, mi in _MARKER_PY.findall(marker))


def extra_python_range(extra: str) -> str | None:
    """The Python clause an extra's packages carry, e.g. "python_version < '3.14'", or None."""
    for _, marker in _extra_requirements(extra):
        found = _MARKER_PY.findall(marker)
        if found:
            return " and ".join(f"Python {op} {ma}.{mi}" for op, ma, mi in found)
    return None


def extra_available_here(extra: str) -> bool:
    """False when the extra's packages are marked out for the running Python."""
    return all(_python_allowed(m) for _, m in _extra_requirements(extra))


def installed_extras() -> list[str]:
    """The extras whose every package is installed. One whose packages don't
    install on this Python isn't: none of them was looked for."""
    from importlib import metadata

    have = []
    for extra in EXTRA_PURPOSE:
        reqs = _extra_requirements(extra)
        if not reqs or not extra_available_here(extra):
            continue
        try:
            for name, marker in reqs:
                if _python_allowed(marker):
                    metadata.version(name)
        except metadata.PackageNotFoundError:
            continue
        have.append(extra)
    return have


def _uv_tool_extras(prefix: Path) -> list[str] | None:
    """The extras in uv's receipt for this environment, or None if it isn't a uv tool."""
    receipt = prefix / "uv-receipt.toml"
    if not receipt.is_file():
        return None
    import tomllib
    try:
        reqs = tomllib.loads(receipt.read_text(encoding="utf-8"))["tool"]["requirements"]
        mine = [r for r in reqs if str(r.get("name", "")).lower() == "rapid-mmm"]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None
    return list(mine[0].get("extras") or []) if mine else None


def _pipx_extras(prefix: Path) -> list[str] | None:
    """The extras in pipx's metadata for this environment, or None if it isn't a pipx app."""
    meta = prefix / "pipx_metadata.json"
    if not meta.is_file():
        return None
    try:
        main = json.loads(meta.read_text(encoding="utf-8"))["main_package"]
        if str(main.get("package", "")).lower() != "rapid-mmm":
            return None
        found = re.search(r"\[([^\]]*)\]", str(main.get("package_or_url", "")))
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None
    return [x.strip() for x in found.group(1).split(",") if x.strip()] if found else []


def install_mode() -> str:
    """How this rapid-mmm was installed, read from the environment's own markers:
    "uv-tool" (uv's uv-receipt.toml), "pipx" (pipx_metadata.json), "uv" (a
    package installed by uv pip: its INSTALLER file says uv), else "pip"."""
    prefix = Path(sys.prefix)
    if _uv_tool_extras(prefix) is not None:
        return "uv-tool"
    if _pipx_extras(prefix) is not None:
        return "pipx"
    try:
        from importlib import metadata
        if (metadata.distribution("rapid-mmm").read_text("INSTALLER") or "").strip() == "uv":
            return "uv"
    except Exception:                      # not installed (a checkout on PYTHONPATH)
        pass
    return "pip"


# Extras that can't share an environment, as pyproject's [tool.uv] conflicts
# (a test holds the two equal). `standard` holds pymc (decision 2026-12-24).
CLASHES = {"pymc": ("meridian", "causalpy"), "standard": ("meridian", "causalpy"),
           "meridian": ("pymc", "standard"), "causalpy": ("pymc", "standard")}


def clashes_here(extra: str) -> bool:
    """Whether this installation already has an extra that `extra` can't share
    an environment with. A uv tool or pipx app says which extras it was asked
    for; elsewhere the installed packages do."""
    others = CLASHES.get(extra)
    if not others:
        return False
    prefix = Path(sys.prefix)
    have = _uv_tool_extras(prefix)
    have = _pipx_extras(prefix) if have is None else have
    return bool(set(installed_extras() if have is None else have) & set(others))


def own_environment(extra: str) -> str:
    """The command that gives `extra` an environment of its own: setup for an
    engine; the installer's own commands for CausalPy, which setup doesn't
    make, and from a source checkout, where setup refuses to run."""
    after = ", then set RAPID_MMM_CAUSALPY_PYTHON to that environment's Python" if extra == "causalpy" else ""
    return ", then ".join(own_environment_commands(extra)) + after


def own_environment_commands(extra: str) -> list[str]:
    """The commands in own_environment, one by one."""
    from .cli.engine_setup import source_checkout
    root = source_checkout()
    if extra != "causalpy" and root is None:
        return [f"rapid-mmm setup {extra}"]
    versions = supported_versions(extra)
    running = "{}.{}".format(*running_python())
    version = running if running in versions or not versions else versions[-1]
    env = f".venv-{extra}"
    spec = f'-e "{root}[{extra}]"' if root else f'"rapid-mmm[{extra}]"'
    if install_mode() in ("uv", "uv-tool"):
        return [f"uv venv --python {version} {env}", f"uv pip install --python {env} {spec}"]
    windows = platform_name() == "win32"
    make = f"py -{version} -m venv {env}" if windows else f"python{version} -m venv {env}"
    python = f"{env}\\Scripts\\python.exe" if windows else f"{env}/bin/python"
    return [make, f"{python} -m pip install {spec}"]


def install_command(extras: list[str] | str) -> str:
    """The exact command that adds `extras` to this installation.

    A uv tool or pipx app is reinstalled with its full list of extras, since
    the new spec replaces the recorded one (measured with uv 0.13 and pipx
    1.21, 2026-12-13). uv names this environment's Python, because `--force`
    without it moved a tool to the default Python. Anything unrecognised gets
    this Python's own pip. An extra that can't share this environment gets
    one of its own instead (``CLASHES``).
    """
    want = [extras] if isinstance(extras, str) else list(extras)
    prefix = Path(sys.prefix)
    mode = install_mode()
    apart = [e for e in want if clashes_here(e)]
    if apart:
        rest = [e for e in want if e not in apart]
        return "; then ".join([*([install_command(rest)] if rest else []), *map(own_environment, apart)])
    if mode == "uv-tool":
        keep = ",".join(sorted(set(_uv_tool_extras(prefix) or []) | set(want)))
        py = f"{sys.version_info.major}.{sys.version_info.minor}"
        return f'uv tool install --python {py} "rapid-mmm[{keep}]"'
    if mode == "pipx":
        keep = ",".join(sorted(set(_pipx_extras(prefix) or []) | set(want)))
        return f'pipx install --force "rapid-mmm[{keep}]"'
    spec = f'"rapid-mmm[{",".join(want)}]"'
    exe = sys.executable
    if mode == "uv":                       # uv's environments have no pip of their own
        return f'uv pip install --python "{exe}" {spec}'
    return f'{program(exe)} -m pip install {spec}'


def install_commands(extra: str) -> list[str]:
    """install_command's for one extra, one by one."""
    return own_environment_commands(extra) if clashes_here(extra) else [install_command(extra)]


def program(path: str | Path) -> str:
    """A program's full path as a printed command starts with it. To
    PowerShell a quoted path is a string, and running it needs `&` first;
    the guides and the rest of the messages use PowerShell on Windows."""
    text = str(path)
    if platform_name() != "win32":
        return f'"{text}"'
    if "$" in text or "`" in text:          # PowerShell reads these inside double quotes
        return "& '" + text.replace("'", "''") + "'"
    return f'& "{text}"'


def supported_versions(extra: str) -> list[str]:
    """The Python versions (3.12 up) an extra's markers allow, e.g. ["3.12", "3.13"]."""
    markers = [m for _, m in _extra_requirements(extra)]
    return [f"3.{minor}" for minor in range(12, 21)
            if all(_python_allowed(m, (3, minor)) for m in markers)]


def other_python_steps(extra: str, version: str) -> str:
    """The exact commands that install rapid-mmm with `extra` on Python
    `version`, beside this installation, for the route it was installed by.
    The new environment gets its own name, so an existing .venv is never
    reused."""
    mode = install_mode()
    commands = ", then ".join(other_python_commands(extra, version))
    get = (f" If Python {version} isn't installed, get it from https://www.python.org/downloads/"
           " (on Windows the Python install manager there also adds the py command).")
    if mode == "uv-tool":
        return (f"reinstall it on Python {version} with: {commands} "
                f"(uv fetches Python {version} if it isn't installed).")
    beside = f"make a Python {version} environment beside this one and install it there"
    if mode == "uv":
        return f"{beside}: {commands}."
    if platform_name() == "win32":
        return f"{beside}, in PowerShell: {commands} (no need to activate it)." + get
    return f"{beside}: {commands}." + get


def other_python_commands(extra: str, version: str) -> list[str]:
    """The commands in other_python_steps, one by one."""
    mode, env, spec = install_mode(), f".venv-{extra}", f'"rapid-mmm[{extra}]"'
    if mode == "uv-tool":
        keep = ",".join(sorted(set(_uv_tool_extras(Path(sys.prefix)) or []) | {extra}))
        return [f'uv tool install --python {version} "rapid-mmm[{keep}]"']
    if mode == "uv":
        return [f"uv venv --python {version} {env}", f"uv pip install --python {env} {spec}"]
    if platform_name() == "win32":
        return [f"py -{version} -m venv {env}", f"{env}\\Scripts\\python.exe -m pip install {spec}"]
    return [f"python{version} -m venv {env}", f"{env}/bin/python -m pip install {spec}"]


def missing_extra(extra: str, for_what: str, missing: str | None = None) -> MissingExtra:
    """The error for `for_what` needing `extra`: the install command, or why it can't install here."""
    purpose = EXTRA_PURPOSE.get(extra, extra)
    py = "{}.{}".format(*running_python())
    if not extra_available_here(extra):
        versions = supported_versions(extra)
        names = (" or ".join(versions) if len(versions) <= 2
                 else ", ".join(versions[:-1]) + " or " + versions[-1])
        return MissingExtra(
            extra=extra,
            what=f"{for_what} needs the {extra} extra ({purpose}), which isn't installed.",
            why=(f"its packages install only on Python {names or 'another version'}, and this "
                 f"rapid-mmm runs on Python {py}."),
            next_step=(f"give it an environment of its own: {own_environment(extra)}" if clashes_here(extra)
                       else other_python_steps(extra, versions[-1] if versions else "3.12")))
    pkg = f" (the package {missing} is missing)" if missing else ""
    return MissingExtra(
        extra=extra,
        what=f"{for_what} needs the {extra} extra ({purpose}), which isn't installed{pkg}.",
        why="rapid-mmm installs only the server by default; each heavier part is an extra you add.",
        next_step=f"install it with: {install_command(extra)}")


# ---------------------------------------------------------------- AVX2 (Meridian)
#
# Meridian's x86 libraries (jaxlib, TensorFlow) are built for CPUs with AVX2.
# Without it, importing them fails (jaxlib's own guard raises a RuntimeError)
# or, where a library has no guard, the process is stopped with an illegal
# instruction, which would take a whole MCP server down. So the CPU is asked
# before Meridian is ever imported. ARM builds (Apple Silicon, Linux aarch64)
# don't use AVX2, so only x86 is checked.

CPU_NEEDS_AVX2 = {"meridian"}
AVX2_DOCS = f"{DOCS}/engines.md#if-this-computer-lacks-avx2"
_X86 = {"x86_64", "amd64", "i386", "i686", "x86"}
_WINDOWS_AVX2_BUILD = 19041   # PF_AVX2 (40) is known from Windows 10 version 2004


def machine_name() -> str:
    """platform.machine(), lower case (a function, so a test can ask for another CPU)."""
    return platform.machine().lower()


def _windows_avx2(present: Callable[[int], int] | None = None, build: int | None = None) -> bool | None:
    """IsProcessorFeaturePresent(PF_AVX2_INSTRUCTIONS_AVAILABLE = 40). Older
    Windows doesn't know the constant and answers 0 either way: None."""
    build = sys.getwindowsversion().build if build is None else build
    if build < _WINDOWS_AVX2_BUILD:
        return None
    if present is None:
        import ctypes
        present = ctypes.windll.kernel32.IsProcessorFeaturePresent
    return bool(present(40))


def _linux_avx2(cpuinfo: str | None = None) -> bool | None:
    """The `flags` line of /proc/cpuinfo."""
    if cpuinfo is None:
        try:
            cpuinfo = Path("/proc/cpuinfo").read_text(encoding="utf-8", errors="replace")
        except OSError:
            return None
    for line in cpuinfo.splitlines():
        if line.startswith("flags") and ":" in line:
            return "avx2" in line.split(":", 1)[1].split()
    return None


def _sysctl(name: str) -> str | None:
    try:
        out = subprocess.run(["sysctl", "-n", name], capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout.strip() if out.returncode == 0 else None


def _mac_avx2() -> bool | None:
    value = _sysctl("hw.optional.avx2_0")
    return None if value is None else value == "1"


def cpu_avx2() -> bool | None:
    """Whether the system says this CPU runs AVX2: True, False, or None when
    it can't say."""
    system = platform_name()
    try:
        if system == "win32":
            return _windows_avx2()
        if system.startswith("linux"):
            return _linux_avx2()
        if system == "darwin":
            return _mac_avx2()
    except Exception:                      # a system query that fails says nothing
        return None
    return None


_KILLED = {-4, 132, 3221225501}           # SIGILL (POSIX), 128+4 (shells), 0xC000001D (Windows)


@functools.lru_cache(maxsize=1)
def _jax_loads_in_a_child() -> bool | None:
    """When the system can't say: load jax in a separate process, so a crash
    takes that process down, not this one. None if jax isn't installed."""
    from importlib import util
    if util.find_spec("jaxlib") is None:
        return None
    try:
        out = subprocess.run([sys.executable, "-c", "import jax"], capture_output=True, text=True,
                             timeout=300)
    except (OSError, subprocess.SubprocessError):
        return None
    if out.returncode == 0:
        return True
    if out.returncode in _KILLED or re.search(r"\bAVX2?\b", out.stderr or ""):
        return False
    return None


def no_avx2(for_what: str, rosetta: bool = False) -> UserRuntimeError:
    native = (" This Python runs under Rosetta: a native Apple Silicon (arm64) Python doesn't "
              "need AVX2, so installing rapid-mmm there is another way." if rosetta else "")
    return UserRuntimeError(
        what=(f"{for_what} needs Google Meridian, and this computer's CPU lacks AVX2, an "
              "instruction set Meridian needs."),
        why=("Meridian's libraries (JAX and TensorFlow) are built for CPUs with AVX2: on this one "
             "they fail as they load, and on some systems the program is stopped outright, so "
             "rapid-mmm checks first and doesn't load them."),
        next_step=("use the other engines here (PyMC-Marketing, Robyn or hb), or fit Meridian on "
                   "Colab or a Linux machine with AVX2 and copy the export folder back: the "
                   f"server reads Meridian exports on any CPU. How: {AVX2_DOCS}.{native}"))


def avx2_matters() -> bool:
    """Whether this kind of processor needs AVX2 for Meridian: Intel and AMD do, ARM doesn't."""
    return machine_name() in _X86


def avx2_problem(for_what: str) -> UserRuntimeError | None:
    """The three-part error when this CPU can't run Meridian, else None.
    Never imports Meridian or its libraries in this process."""
    if not avx2_matters():
        return None
    has = cpu_avx2()
    if has is None:
        has = _jax_loads_in_a_child()
    if has is not False:
        return None
    rosetta = platform_name() == "darwin" and _sysctl("sysctl.proc_translated") == "1"
    return no_avx2(for_what, rosetta)


def engines_this_python_cant_run() -> dict[str, str]:
    """Each engine extra this computer and Python can't run, with the full
    three-part reason: for doctor and the start flow to report up front."""
    out = {}
    for extra in ("meridian", "pymc", "hb", "causalpy"):
        problem = avx2_problem(f"the {extra} engine") if extra in CPU_NEEDS_AVX2 else None
        if problem is None and not extra_available_here(extra):
            problem = missing_extra(extra, f"the {extra} engine")
        if problem is not None:
            out[extra] = problem.message
    return out


def require_extra(extra: str, for_what: str) -> None:
    """Stop with the install command when `extra`'s packages aren't all installed.

    Call it before any optional import, so the user never meets a raw
    ModuleNotFoundError. A checkout with no installed metadata checks nothing.
    """
    from importlib import metadata

    if extra in CPU_NEEDS_AVX2:            # first: no install or Python version fixes the CPU
        problem = avx2_problem(for_what)
        if problem is not None:
            raise problem
    reqs = _extra_requirements(extra)
    if not reqs:
        return
    if not extra_available_here(extra):
        raise missing_extra(extra, for_what)
    for name, marker in reqs:
        if not _python_allowed(marker):
            continue
        try:
            metadata.version(name)
        except metadata.PackageNotFoundError:
            raise missing_extra(extra, for_what, name) from None


# ---------------------------------------------------------------- converting library errors

def _resolved(path: str | os.PathLike | None) -> str:
    if not path:
        return "(no path)"
    p = Path(path)
    return str(p if p.is_absolute() else Path.cwd() / p)


def from_exception(exc: BaseException, doing: str) -> UserFacingError | None:
    """A UserFacingError for a library error we can explain, or None.

    `doing` names what was being done, e.g. "get_channel_roi" or "rapid-mmm report".
    """
    if isinstance(exc, UserFacingError):
        return exc
    if isinstance(exc, (RuntimeError, ImportError)) and re.search(r"\bAVX2?\b", str(exc)):
        return no_avx2(doing)             # jaxlib's own guard, reached without require_extra
    if isinstance(exc, ImportError):
        mod = (getattr(exc, "name", None) or "").split(".")[0]
        if not mod:
            m = re.search(r"No module named '([^'.]+)", str(exc))
            mod = m.group(1) if m else ""
        extra = MODULE_EXTRAS.get(mod)
        if extra:
            return missing_extra(extra, doing, mod)
        return None
    if isinstance(exc, json.JSONDecodeError):
        return UserValueError(
            what=f"{doing} couldn't read a JSON file: {exc.msg} at line {exc.lineno}, column {exc.colno}.",
            why="the file isn't valid JSON (a missing comma or quote, or a trailing comma, is the usual cause).",
            next_step="open the file, fix the line named above, and try again.")
    if isinstance(exc, OSError) and not exc.filename:
        return None                       # our own message, not a library's: unexplained
    if isinstance(exc, IsADirectoryError) or (isinstance(exc, PermissionError) and exc.filename
                                              and Path(exc.filename).is_dir()):
        return UserValueError(
            what=f"{doing} was given a folder where it needs a file: {_resolved(exc.filename)}.",
            why="the path points at a folder.",
            next_step="give the path of the file inside it.")
    if isinstance(exc, FileNotFoundError):
        rel = exc.filename and not Path(exc.filename).is_absolute()
        why = ("relative paths are read from the folder this was started in, "
               f"{Path.cwd()}." if rel else "nothing exists at that path.")
        return UserFileNotFoundError(
            what=f"{doing} couldn't find {_resolved(exc.filename)}.",
            why=why,
            next_step="check the spelling, or give the file's full path.")
    if isinstance(exc, PermissionError):
        return UserRuntimeError(
            what=f"{doing} wasn't allowed to open {_resolved(exc.filename)}.",
            why="the file is open in another program, or this account can't read or write there.",
            next_step="close the file in other programs (Excel locks open files), or choose another folder.")
    return None


ISSUES = "https://github.com/dataloton/rapid-mmm/issues"


class BugReport(UserRuntimeError):
    """The one standard message for a failure that only a bug can cause."""

    def __init__(self, exc: BaseException, doing: str, log: Path | None):
        self.details = f"{doing}: {type(exc).__name__}: {exc}"
        self.log = log
        super().__init__(
            what="Something went wrong inside Rapid MMM.",
            why="This is a bug, not something you did.",
            next_step=f"Please report it at {ISSUES} with the details below.")

    @property
    def message(self) -> str:
        log = f"\nFull details: {self.log}" if self.log else ""
        return (f"{self.what} {self.why} Please report it at {ISSUES} with the details below.\n"
                f"Details: {self.details}{log}")


def _bug(exc: BaseException, doing: str, log: Path | None) -> UserFacingError:
    return BugReport(exc, doing, log)


def this_platform() -> str:
    return sys.platform


def shared_home() -> Path:
    """On Windows, a user folder outside AppData: `.rapid-mmm` in the
    user's home folder."""
    return Path.home() / ".rapid-mmm"


def user_data_dir() -> Path:
    """rapid-mmm's own folder for logs, settings and the user's experiments,
    as its real path (see real_path)."""
    if os.environ.get("RAPID_MMM_HOME"):
        return real_path(Path(os.environ["RAPID_MMM_HOME"]))
    platform = this_platform()
    if platform == "win32":
        # A program started by a Microsoft Store app gets a private copy of
        # AppData for new files, so a folder there can't be shared with a
        # terminal. Once `rapid-mmm connect` has made the folder outside
        # AppData, every rapid-mmm program uses it, however it was started.
        shared = shared_home()
        try:
            if shared.is_dir():
                return real_path(shared)
        except OSError:
            pass
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    elif platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    return real_path(base / "rapid-mmm")


def real_path(folder: Path) -> Path:
    """The folder's real path, created first. Python from the Microsoft Store
    writes to a private copy of %LOCALAPPDATA% (under
    Packages\\PythonSoftwareFoundation...\\LocalCache), so the folder a
    message names must be the real one, which os.path.realpath gives only
    for a path that exists. If it can't be created, the path as given."""
    try:
        folder.mkdir(parents=True, exist_ok=True)
        return Path(os.path.realpath(folder))
    except OSError:
        return folder


def write_bug_log(exc: BaseException, doing: str) -> Path | None:
    """Write the traceback to the user's rapid-mmm log folder; its path, or None."""
    try:
        folder = user_data_dir() / "logs"
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"error-{datetime.now():%Y%m%d-%H%M%S}.txt"
        from .textfiles import write_text
        write_text(path, f"{doing}\n\n" + "".join(traceback.format_exception(exc)))
        return path
    except OSError:
        return None


def explain(exc: BaseException, doing: str) -> UserFacingError:
    """Any exception as a UserFacingError: explained if we can, else reported as a bug."""
    found = from_exception(exc, doing)
    if found is not None:
        return found
    return _bug(exc, doing, write_bug_log(exc, doing))


# ---------------------------------------------------------------- the boundaries

class Notice(str):
    """A three-part message for the user that isn't an error (the registry's
    one-time move out of the package). It is a str, so it serialises as one,
    and it can only be built from what, why and next step."""

    def __new__(cls, *, what: str, why: str, next_step: str) -> "Notice":
        return super().__new__(cls, user_message(what=what, why=why, next_step=next_step))

    @property
    def message(self) -> str:
        return str(self)


def pending_notices(peek: bool = False) -> list[Notice]:
    """Notices the package left for the user during a call, taken once. Read
    through sys.modules so this module imports nothing it doesn't need."""
    registry = sys.modules.get("rapid_mmm.registry")
    return registry.take_move_notes(peek=peek) if registry else []


def join_notices(message: str, notes: list[Notice]) -> str:
    """`message` followed by `notes`, each a three-part Notice."""
    return "\n\n".join([message, *(n.message for n in notes)])


def mcp_guard(fn: Callable, extra: str | None = None) -> Callable:
    """`fn` for the MCP server: every failure is a ToolError with the full message.

    `extra` names the extra the tool needs; it is checked before the tool runs.
    The returned function keeps `fn`'s signature and docstring, so the SDK
    builds the same schema.

    Notices left during the call (the registry's one-time move) go out with
    this call's own result or error, and the queue is emptied in `finally`,
    so on every path, whatever the tool returns or raises, none can reach a
    later, unrelated call.
    """
    from mcp.server.mcpserver.exceptions import ToolError

    name = fn.__name__

    @functools.wraps(fn)
    def guarded(*args, **kwargs):
        notes: list[Notice] = []
        try:
            try:
                if extra:
                    require_extra(extra, name)
                result = fn(*args, **kwargs)
            finally:
                notes = pending_notices()  # the one place the queue is emptied: every path, every exception
            return _deliver(result, notes)
        except ToolError as exc:           # raised by the tool itself: its text, then the notices
            raise ToolError(join_notices(str(exc), notes)) from exc
        except Exception as exc:          # every failure gets its text through, with the notices
            raise ToolError(join_notices(explain(exc, name).message, notes)) from exc

    return guarded


def _deliver(result, notes: list[Notice]):
    """The tool's result carrying `notes`: a dict gains "notices"; anything
    else is returned as a CallToolResult whose structured part is what the
    SDK would have built ({"result": ...}) and whose text gains the notices."""
    if not notes:
        return result
    texts = [n.message for n in notes]
    if isinstance(result, dict):
        return {**result, "notices": texts}
    from mcp.types import CallToolResult, TextContent
    try:
        from mcp.server.mcpserver.utilities.func_metadata import _convert_to_content
        content = list(_convert_to_content(result))
    except ImportError:                    # the SDK moved its helper: plain JSON text instead
        content = [TextContent(type="text", text=json.dumps(result, default=str, indent=2))]
    content += [TextContent(type="text", text=t) for t in texts]
    return CallToolResult(content=content, structured_content={"result": result})


def cli_guard(main: Callable, command: str, extra: str | None = None) -> Callable:
    """`main` for a console command: no traceback, ever, unless --debug.

    `extra` is checked before the command runs. A UserFacingError prints its
    three lines and exits 1. Anything else is explained or written to a log.
    """

    @functools.wraps(main)
    def guarded(*args, **kwargs):
        debug = "--debug" in sys.argv or os.environ.get("RAPID_MMM_DEBUG") == "1"
        if "--debug" in sys.argv:
            sys.argv.remove("--debug")
        try:
            if extra and not {"-h", "--help"} & set(sys.argv[1:]):
                require_extra(extra, command)
            return main(*args, **kwargs)
        except KeyboardInterrupt:
            print(user_message(what=f"{command} stopped.",
                               why="it was interrupted (Ctrl+C, or the app that started it stopped it).",
                               next_step="run the command again when you're ready; nothing else is needed."),
                  file=sys.stderr)
            raise SystemExit(130) from None
        except SystemExit:
            raise
        except Exception as exc:
            if debug:
                raise
            print(explain(exc, command).message, file=sys.stderr)
            raise SystemExit(1) from None
        finally:
            for note in pending_notices():      # e.g. the registry's one-time move
                print(note.message, file=sys.stderr)

    return guarded
