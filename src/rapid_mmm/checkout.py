"""Stop a fit that would run on another checkout's code.

A venv with rapid-mmm installed editable imports the checkout it was
installed from, whichever worktree the command runs in: twice on
2026-12-09 a fit run from one worktree imported the package from another.
`require_checkout(anchor)` finds the rapid-mmm checkout holding `anchor`
(a config file or a script) and stops with a clear message if `rapid_mmm`
was imported from anywhere else. An anchor outside any rapid-mmm checkout
(a client's own folder) isn't checked.

Standard library only: the server and the fit commands import it.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from .errors import user_message


def _norm(p: str | Path) -> str:
    return os.path.normcase(os.path.realpath(str(p)))


def _inside(path: str | Path, folder: str | Path) -> bool:
    p, base = _norm(path), _norm(folder)
    try:
        return os.path.commonpath([p, base]) == base
    except ValueError:          # different drives on Windows
        return False


def checkout_root(path: str | Path) -> Path | None:
    """The nearest folder at or above `path` that is a rapid-mmm checkout: it
    has a .git entry (a folder, or a file in a worktree), a pyproject.toml
    naming rapid-mmm, and src/rapid_mmm."""
    p = Path(os.path.realpath(str(path)))
    for d in (p, *p.parents):
        pyproject = d / "pyproject.toml"
        if (d / ".git").exists() and (d / "src" / "rapid_mmm").is_dir() and pyproject.is_file():
            try:
                text = pyproject.read_text(encoding="utf-8")
            except OSError:
                continue
            if 'name = "rapid-mmm"' in text:
                return d
    return None


def require_checkout(anchor: str | Path, package_file: str | Path | None = None) -> Path | None:
    """Raise SystemExit unless `rapid_mmm` (or `package_file`) lies inside the
    checkout that holds `anchor`. Returns that checkout, or None when the
    anchor is in no rapid-mmm checkout."""
    if package_file is None:
        import rapid_mmm
        package_file = rapid_mmm.__file__
    root = checkout_root(anchor)
    if root is None:
        return None
    if not _inside(package_file, root):
        sys.exit(user_message(
            what=(f"Stopped: rapid_mmm was imported from {Path(package_file).parent}, "
                  f"but {anchor} belongs to the checkout {root}."),
            why="the fit would run another checkout's code.",
            next_step=(f"run it with PYTHONPATH={root / 'src'} (or reinstall: "
                       f"pip install -e {root}), then try again.")))
    return root
