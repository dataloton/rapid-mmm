"""Deprecated alias of :mod:`rapid_mmm` (the package was renamed in v0.9).

``import meridian_mcp`` and ``from meridian_mcp.results import ...`` keep
working: every ``meridian_mcp.<name>`` is the same module object as
``rapid_mmm.<name>``. Each first import warns; switch to ``rapid_mmm``.
"""

from __future__ import annotations

import importlib
import importlib.abc
import importlib.util
import sys
import warnings

warnings.warn("meridian_mcp was renamed rapid_mmm in v0.9; import rapid_mmm instead.",
              DeprecationWarning, stacklevel=2)

from rapid_mmm import __version__  # noqa: E402,F401

_OLD, _NEW = "meridian_mcp.", "rapid_mmm."


class _AliasFinder(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    """Resolve ``meridian_mcp.x`` to the already-importable ``rapid_mmm.x``."""

    def find_spec(self, fullname, path=None, target=None):
        if fullname.startswith(_OLD):
            return importlib.util.spec_from_loader(fullname, self)
        return None

    def create_module(self, spec):
        return importlib.import_module(_NEW + spec.name[len(_OLD):])

    def exec_module(self, module):
        pass  # the rapid_mmm module is already executed


if not any(isinstance(f, _AliasFinder) for f in sys.meta_path):
    sys.meta_path.insert(0, _AliasFinder())
