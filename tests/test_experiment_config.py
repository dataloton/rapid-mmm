"""The shared in-model experiment config keeps hb free of the other
engines' libraries (hb, PyMC-Marketing, Meridian and CausalPy live in
environments that conflict)."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent / "src"
HEAVY = ("pymc_marketing", "meridian", "causalpy", "rapid_mmm.pymc_export",
         "rapid_mmm.meridian_export")


def _imported_after(module: str) -> list[str]:
    """The other engines' libraries and exporters a fresh interpreter has
    loaded after importing ``module`` (a fresh process, so other tests'
    imports can't hide one)."""
    code = (f"import sys, json, {module}\n"
            f"print(json.dumps([m for m in {HEAVY!r} if m in sys.modules]))")
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(
        [str(SRC), *filter(None, [os.environ.get("PYTHONPATH")])])}
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                         env=env, check=True)
    return json.loads(out.stdout.strip().splitlines()[-1])


def test_importing_hb_export_imports_no_pymc_marketing():
    assert _imported_after("rapid_mmm.hb_export") == []


def test_the_shared_config_module_imports_no_engine():
    assert _imported_after("rapid_mmm.experiment_config") == []
