"""Fit speed: thread pinning and the optional NumPyro sampler.

**Threads.** ``pin_threads()`` sets ``OMP_NUM_THREADS``,
``OPENBLAS_NUM_THREADS`` and ``MKL_NUM_THREADS`` to 1 unless they are
already set. It must run before numpy is first imported (BLAS reads them
once), so the PyMC-based fit commands call it first thing. PyMC runs each
chain in its own process, so one BLAS thread per process avoids
oversubscription, and a seed then reruns bit for bit (see
docs/learnings/reproducibility.md). Set ``RAPID_MMM_THREADS=auto`` to
leave the library defaults alone.

**NumPyro.** ``"nuts_sampler": "numpyro"`` in a fit config's ``sampling``
asks PyMC to sample with NumPyro (JAX), usually several times faster on
large models. JAX needs a CPU with AVX2 (and won't import without it),
so ``resolve_nuts_sampler`` first checks, in a separate process, that
NumPyro imports and runs; if it can't, the fit falls back to PyMC's own
sampler and says so in the export's notes. Standard library only.
"""

from __future__ import annotations

import os
import subprocess
import sys
from functools import lru_cache

from .errors import UserValueError

THREAD_VARS = ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS")
JAX_SAMPLERS = ("numpyro", "blackjax")
SAMPLERS = ("pymc", "numpyro", "blackjax", "nutpie")

_PROBE = {
    "numpyro": "import jax, numpyro; jax.numpy.ones(3).sum().block_until_ready()",
    "blackjax": "import jax, blackjax; jax.numpy.ones(3).sum().block_until_ready()",
    "nutpie": "import nutpie",
}


def pin_threads(env: dict | None = None) -> dict[str, str]:
    """Pin BLAS/OpenMP to one thread (unless already set). Returns what's in effect."""
    env = os.environ if env is None else env
    if env.get("RAPID_MMM_THREADS", "").lower() == "auto":
        return {k: env.get(k, "") for k in THREAD_VARS}
    for k in THREAD_VARS:
        env.setdefault(k, "1")
    if "numpy" in sys.modules and env is os.environ:
        # Too late for this process's BLAS; subprocesses (chains) still get it.
        pass
    return {k: env[k] for k in THREAD_VARS}


@lru_cache(maxsize=None)
def sampler_available(name: str, python: str | None = None) -> tuple[bool, str]:
    """Whether a NUTS sampler imports and runs, checked in a child process
    (a JAX built for AVX2 can't be imported, and mustn't break this one)."""
    if name == "pymc":
        return True, ""
    if name not in _PROBE:
        return False, f"unknown sampler {name!r}"
    try:
        p = subprocess.run([python or sys.executable, "-c", _PROBE[name]], capture_output=True,
                           text=True, timeout=180)
    except (OSError, subprocess.TimeoutExpired) as e:
        return False, f"{type(e).__name__}: {e}"
    if p.returncode == 0:
        return True, ""
    lines = [ln for ln in (p.stderr or "").strip().splitlines() if ln.strip()]
    reason = lines[-1] if lines else f"exit code {p.returncode}"
    return False, reason


def host_devices(chains: int, env: dict | None = None) -> None:
    """Give JAX one CPU device per chain (what numpyro.set_host_device_count
    does), so NumPyro runs chains in parallel. Must happen before JAX
    initialises; it leaves an XLA_FLAGS device count already set alone."""
    env = os.environ if env is None else env
    flags = env.get("XLA_FLAGS", "")
    if "xla_force_host_platform_device_count" not in flags:
        env["XLA_FLAGS"] = f"{flags} --xla_force_host_platform_device_count={int(chains)}".strip()


def resolve_nuts_sampler(requested: str | None, chains: int | None = None
                         ) -> tuple[str, str | None]:
    """The sampler to use and, when falling back, a note saying why. For a
    JAX sampler, also gives JAX one device per chain (``chains``)."""
    requested = requested or "pymc"
    if requested not in SAMPLERS:
        raise UserValueError(
            what=f"nuts_sampler must be one of {', '.join(SAMPLERS)}, got {requested!r}.",
            why="those are the samplers a fit can run with.",
            next_step=(f"set sampling.nuts_sampler in the fit config to one of "
                       f"{', '.join(SAMPLERS)}, or leave it out to use pymc."))
    ok, why = sampler_available(requested)
    if ok:
        if requested in JAX_SAMPLERS and chains:
            if "jax" in sys.modules:
                return requested, ("JAX was already loaded, so its chains may run one after "
                                   "another; start a new process to run them in parallel.")
            host_devices(chains)
        return requested, None
    hint = (" JAX needs a CPU with AVX2." if requested in JAX_SAMPLERS else "")
    return "pymc", (f"nuts_sampler {requested!r} isn't usable here ({why}), so PyMC's own "
                    f"sampler was used.{hint} Install it with pip install "
                    f"\"pymc[{'jax' if requested in JAX_SAMPLERS else requested}]\" or "
                    f"pip install {requested}.")
