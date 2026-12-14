"""The console commands, each behind the error boundary.

Every command in pyproject's [project.scripts] points here. Each one checks
the extra it needs before importing anything heavy, so a base install gets
the exact install command instead of a ModuleNotFoundError. Every failure
prints what happened, why and what to do (`errors.cli_guard`); `--debug`
shows the traceback.
"""

from __future__ import annotations

import importlib
from typing import Callable

from .errors import cli_guard

# command name -> (module, function, extra it needs or None)
COMMANDS: dict[str, tuple[str, str, str | None]] = {
    # The one command; each subcommand checks its own extra (rapid_mmm.cli).
    "rapid-mmm": ("cli", "main", None),
    "rapid-mmm-server": ("server", "main", None),
    "rapid-mmm-fit": ("meridian_export", "main_fit", "meridian"),
    "rapid-mmm-export": ("meridian_export", "main_export", "meridian"),
    "rapid-mmm-fit-pymc": ("pymc_export", "main_fit", "pymc"),
    "rapid-mmm-export-pymc": ("pymc_export", "main_export", "pymc"),
    # Robyn runs in R; its Python side needs nothing beyond the base install.
    "rapid-mmm-fit-robyn": ("robyn_export", "main_fit", None),
    "rapid-mmm-export-robyn": ("robyn_export", "main_export", None),
    "rapid-mmm-fit-hb": ("hb_export", "main_fit", "hb"),
    "rapid-mmm-export-hb": ("hb_export", "main_export", "hb"),
    "rapid-mmm-benchmark-arima": ("arima_benchmark", "main", "arima"),
    "rapid-mmm-import-mta": ("mta", "main", None),
    "rapid-mmm-dashboard": ("dashboard", "main", None),
    "rapid-mmm-analyze-experiment": ("analysis", "main", None),
    "rapid-mmm-diagnose": ("diagnose", "main", "diagnose"),
    "rapid-mmm-report": ("report.cli", "main", "report"),
}


def _entry(command: str) -> Callable[[], object]:
    module, attr, extra = COMMANDS[command]

    def main():
        return getattr(importlib.import_module(f"rapid_mmm.{module}"), attr)()

    guarded = cli_guard(main, command, extra)
    guarded.__name__ = guarded.__qualname__ = command.replace("-", "_")
    return guarded


rapid_mmm = _entry("rapid-mmm")
server = _entry("rapid-mmm-server")           # also meridian-mcp, the old name
fit_meridian = _entry("rapid-mmm-fit")
export_meridian = _entry("rapid-mmm-export")
fit_pymc = _entry("rapid-mmm-fit-pymc")
export_pymc = _entry("rapid-mmm-export-pymc")
fit_robyn = _entry("rapid-mmm-fit-robyn")
export_robyn = _entry("rapid-mmm-export-robyn")
fit_hb = _entry("rapid-mmm-fit-hb")
export_hb = _entry("rapid-mmm-export-hb")
benchmark_arima = _entry("rapid-mmm-benchmark-arima")
import_mta = _entry("rapid-mmm-import-mta")
dashboard = _entry("rapid-mmm-dashboard")
analyze_experiment = _entry("rapid-mmm-analyze-experiment")
diagnose = _entry("rapid-mmm-diagnose")
report = _entry("rapid-mmm-report")
