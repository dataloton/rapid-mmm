"""Time PyMC's own NUTS sampler against NumPyro on the same models.

Fits hb and PyMC-Marketing on sample business C (104 weeks, 16 geos), each
with ``nuts_sampler`` "pymc" and "numpyro", the same seed, draws and
chains, one fit per process, threads pinned (OMP_NUM_THREADS and
OPENBLAS_NUM_THREADS = 1). After an untimed warm-up fit per engine (the
first fit in an environment pays one-off compilation and caching), each
configuration is fitted ``--repeats`` times (default 3) with the same seed
and data, and the report gives the median and min-max of the sampling
wall time. It also records the sampler actually used (NumPyro falls back
to PyMC where JAX can't run, e.g. without AVX2; a fallback is reported,
never timed as NumPyro), the worst R-hat, the smallest bulk ESS and ESS
per second (at the median time).

    python scripts/numpyro_timing.py                       # both engines, both samplers
    python scripts/numpyro_timing.py --engine hb --draws 500 --tune 500
    python scripts/numpyro_timing.py --repeats 5 --out results/timing_5_repeats.json

Needs PyMC (and PyMC-Marketing for the pymc engine); NumPyro needs
pip install "pymc[jax]" (JAX with AVX2). Writes the results as JSON
(default: results/numpyro_timing.json, git-ignored: committed timings are
never written over), with the machine: CPU
model, AVX2, logical and physical cores, RAM, OS and library versions, and
under GitHub Actions the runner image, run link and commit. The manually
started workflow .github/workflows/timing.yml runs it on a GitHub runner
(docs/RELEASING.md).
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
C = ROOT / "data" / "business_c"
# Committed timings are historical records, so a run never writes over one
# by default: it goes to the git-ignored results/ folder, and a run to keep
# is committed under a new name (docs/RELEASING.md).
DEFAULT_OUT = ROOT / "results" / "numpyro_timing.json"
ENGINES = ("hb", "pymc")
SAMPLERS = ("pymc", "numpyro")
THREAD_VARS = ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS")

CHILD = r'''
import json, sys, time
engine, sampler, draws, tune, chains, out = sys.argv[1:7]
if sampler in ("numpyro", "blackjax"):
    # One XLA host device per chain, set before JAX starts, so NumPyro runs
    # the chains in parallel rather than one after another.
    import numpyro
    numpyro.set_host_device_count(int(chains))
from pathlib import Path
ROOT = Path(sys.argv[7])
cfg_path = ROOT / "data" / "business_c" / "configs" / f"{engine}_before.json"
cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
cfg["experiments"] = False
cfg["sampling"] = {**cfg["sampling"], "draws": int(draws), "tune": int(tune),
                   "chains": int(chains), "nuts_sampler": sampler}
from rapid_mmm.health_rules import rhat_status   # undefined R-hat: FAIL
if engine == "hb":
    from rapid_mmm import hb_export as hb
    spec = hb.parse_hb_config(cfg, cfg_path.parent)
    model = hb.build_model(hb.prepare(spec, hb.read_panel(spec)))
    _, diag = hb.sample(model, spec["sampling"])
    res = {"sampler_used": diag["sampler"], "note": diag["sampler_note"],
           "seconds": diag["sampling_seconds"], "max_r_hat": diag.get("max_r_hat"),
           "r_hat_undefined": diag.get("r_hat_undefined", []), "r_hat_status": rhat_status(diag),
           "min_ess_bulk": diag["min_ess_bulk"], "divergences": diag["divergences"]}
else:
    import os
    os.chdir(ROOT)
    # The config's csv_path is relative to its own folder (as hb reads it);
    # PyMC-Marketing reads it from the working folder, so pass it resolved.
    cfg["csv_path"] = str((cfg_path.parent / cfg["csv_path"]).resolve())
    from rapid_mmm import pymc_export as px
    mmm = px.fit(cfg)
    import numpy as np
    from rapid_mmm.hb_export import diagnostics
    s = json.loads(mmm.idata.attrs[px.ATTR_SAMPLER])
    post = mmm.idata.posterior
    free = [v.name for v in mmm.model.free_RVs if v.name in post]
    d = diagnostics({v: np.asarray(post[v].values, dtype=float) for v in free},
                    np.asarray(mmm.idata.sample_stats["diverging"].values))
    res = {"sampler_used": s["sampler"], "note": s["note"], "seconds": s["sampling_seconds"],
           "max_r_hat": d.get("max_r_hat"), "r_hat_undefined": d.get("r_hat_undefined", []),
           "r_hat_status": rhat_status(d), "min_ess_bulk": d["min_ess_bulk"],
           "divergences": d["divergences"]}
Path(out).write_text(json.dumps(res), encoding="utf-8")
'''


# ------------------------------------------------------------ the machine

def versions() -> dict:
    from importlib.metadata import PackageNotFoundError, version
    out = {}
    for d in ("pymc", "pymc-marketing", "pytensor", "numpy", "arviz", "numpyro", "jax",
              "jaxlib"):
        try:
            out[d] = version(d)
        except PackageNotFoundError:
            out[d] = None
    return out


def _cpu_model() -> str:
    try:
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.startswith("model name"):
                return line.split(":", 1)[1].strip()
    except OSError:
        pass
    if sys.platform == "win32":
        try:
            import winreg
            k = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                               r"HARDWARE\DESCRIPTION\System\CentralProcessor\0")
            return winreg.QueryValueEx(k, "ProcessorNameString")[0].strip()
        except OSError:
            pass
    if sys.platform == "darwin":
        r = subprocess.run(["sysctl", "-n", "machdep.cpu.brand_string"], capture_output=True,
                           text=True)
        if r.returncode == 0:
            return r.stdout.strip()
    return platform.processor() or "unknown"


def _physical_cores() -> int | None:
    try:
        import psutil
        return psutil.cpu_count(logical=False)
    except ImportError:
        pass
    try:  # Linux without psutil: distinct (physical id, core id) pairs
        pairs, phys = set(), None
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.startswith("physical id"):
                phys = line.split(":")[1].strip()
            elif line.startswith("core id"):
                pairs.add((phys, line.split(":")[1].strip()))
        return len(pairs) or None
    except OSError:
        pass
    if sys.platform == "win32":
        r = subprocess.run(["powershell", "-NoProfile", "-Command",
                            "(Get-CimInstance Win32_Processor | Measure-Object "
                            "-Property NumberOfCores -Sum).Sum"],
                           capture_output=True, text=True)
        if r.returncode == 0 and r.stdout.strip().isdigit():
            return int(r.stdout.strip())
    return None


def _ram_gb() -> float | None:
    try:
        import psutil
        return round(psutil.virtual_memory().total / 2**30, 1)
    except ImportError:
        pass
    try:
        for line in Path("/proc/meminfo").read_text().splitlines():
            if line.startswith("MemTotal"):
                return round(int(line.split()[1]) / 2**20, 1)
    except OSError:
        pass
    if sys.platform == "win32":
        import ctypes

        class MemoryStatus(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                        ("ullTotalPhys", ctypes.c_ulonglong),
                        ("ullAvailPhys", ctypes.c_ulonglong),
                        ("ullTotalPageFile", ctypes.c_ulonglong),
                        ("ullAvailPageFile", ctypes.c_ulonglong),
                        ("ullTotalVirtual", ctypes.c_ulonglong),
                        ("ullAvailVirtual", ctypes.c_ulonglong),
                        ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
        m = MemoryStatus()
        m.dwLength = ctypes.sizeof(MemoryStatus)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
            return round(m.ullTotalPhys / 2**30, 1)
    return None


def _avx2() -> bool | None:
    """Whether the CPU has AVX2 (JAX, so NumPyro, needs it); None if unknown."""
    try:
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.startswith("flags"):
                return "avx2" in line.split(":", 1)[1].split()
    except OSError:
        pass
    return None


def github_runner(env=None) -> dict | None:
    """The GitHub Actions run this timing came from, or None outside Actions."""
    env = os.environ if env is None else env
    if env.get("GITHUB_ACTIONS") != "true":
        return None
    run = None
    if env.get("GITHUB_REPOSITORY") and env.get("GITHUB_RUN_ID"):
        run = (f"{env.get('GITHUB_SERVER_URL', 'https://github.com')}/"
               f"{env['GITHUB_REPOSITORY']}/actions/runs/{env['GITHUB_RUN_ID']}")
    return {"runner_os": env.get("RUNNER_OS"), "runner_arch": env.get("RUNNER_ARCH"),
            "image": env.get("ImageOS"), "image_version": env.get("ImageVersion"),
            "workflow": env.get("GITHUB_WORKFLOW"), "run": run,
            "ref": env.get("GITHUB_REF_NAME"), "commit": env.get("GITHUB_SHA")}


def machine() -> dict:
    out = {"cpu": _cpu_model(), "avx2": _avx2(), "logical_cores": os.cpu_count(),
           "physical_cores": _physical_cores(), "ram_gb": _ram_gb(),
           "os": platform.platform(), "python": platform.python_version(),
           "versions": versions()}
    runner = github_runner()
    if runner:
        out["github_actions"] = runner
    return out


# ------------------------------------------------------------- the timing

def median(xs: list[float]) -> float:
    s = sorted(xs)
    n = len(s)
    return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2


def run_rhat_status(runs: list[dict]) -> str:
    """The worst R-hat status over a configuration's runs. A run whose R-hat
    is undefined (no max_r_hat, or r_hat_undefined) is a convergence
    failure, never a missing value (health_rules.rhat_status)."""
    from rapid_mmm.health_rules import rhat_status
    order = {"PASS": 0, "REVIEW": 1, "FAIL": 2}
    return max((rhat_status(x) for x in runs), key=order.get)


def summarise(engine: str, sampler: str, runs: list[dict]) -> dict:
    """One configuration's repeats: median and min-max of the sampling time."""
    ok = [x for x in runs if "seconds" in x]
    row: dict = {"engine": engine, "sampler_requested": sampler, "runs": runs}
    if len(ok) < len(runs):
        row["failed_runs"] = len(runs) - len(ok)
    if not ok:
        return row
    secs = [x["seconds"] for x in ok]
    used = sorted({x["sampler_used"] for x in ok})
    row.update({
        "sampler_used": used[0] if len(used) == 1 else used,
        "note": ok[0].get("note"),
        "seconds_median": round(median(secs), 1),
        "seconds_min": min(secs), "seconds_max": max(secs),
        "max_r_hat": ok[0]["max_r_hat"],
        # An undefined R-hat in any run is a convergence failure.
        "r_hat_status": run_rhat_status(ok),
        "min_ess_bulk": ok[0]["min_ess_bulk"],
        "divergences": ok[0]["divergences"],
        # Same seed and data: the draws should match run to run.
        "same_draws_every_run": len({(x["max_r_hat"], x["min_ess_bulk"]) for x in ok}) == 1,
    })
    if row["min_ess_bulk"]:
        row["ess_per_second"] = round(row["min_ess_bulk"] / row["seconds_median"], 3)
    return row


def run_child(engine, sampler, draws, tune, chains, env) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        o = Path(tmp) / "r.json"
        r = subprocess.run([sys.executable, "-c", CHILD, engine, sampler, str(draws),
                            str(tune), str(chains), str(o), str(ROOT)], env=env)
        if r.returncode == 0 and o.exists():
            return json.loads(o.read_text(encoding="utf-8"))
        return {"error": f"exit code {r.returncode}"}


def main() -> None:
    p = argparse.ArgumentParser(description="Time PyMC's NUTS against NumPyro.")
    p.add_argument("--engine", choices=(*ENGINES, "all"), default="all")
    p.add_argument("--draws", type=int, default=500)
    p.add_argument("--tune", type=int, default=500)
    p.add_argument("--chains", type=int, default=4)
    p.add_argument("--samplers", default="pymc,numpyro",
                   help="comma-separated (default pymc,numpyro)")
    p.add_argument("--repeats", type=int, default=3,
                   help="timed fits per configuration, same seed and data (default 3)")
    p.add_argument("--threads", choices=("pinned", "default"), default="pinned",
                   help="pin BLAS/OpenMP to one thread per process (default), or leave "
                        "the libraries' defaults, to time the pinning itself")
    p.add_argument("--no-warmup", action="store_true",
                   help="skip the untimed warm-up fit per engine")
    p.add_argument("--out", default=str(DEFAULT_OUT),
                   help="where to write the JSON (default: results/numpyro_timing.json, "
                        "git-ignored)")
    a = p.parse_args()
    if a.repeats < 1:
        p.error("--repeats must be at least 1")
    samplers = tuple(a.samplers.split(","))
    env = dict(os.environ)
    if a.threads == "pinned":
        env.update({k: "1" for k in THREAD_VARS})
    else:
        for k in THREAD_VARS:
            env.pop(k, None)
        env["RAPID_MMM_THREADS"] = "auto"
    results = {"machine": machine(),
               "settings": {"draws": a.draws, "tune": a.tune, "chains": a.chains,
                            "repeats": a.repeats,
                            "seed": "the config's sampling seed (1), the same every run",
                            "data": "sample business C, 104 weeks x 16 geos",
                            "threads": ("OMP/OPENBLAS/MKL = 1" if a.threads == "pinned"
                                        else "library defaults") + ", one fit per process",
                            "warmup": not a.no_warmup,
                            "timed": "the sampling call only, wall time"},
               "fits": []}
    print(json.dumps(results["machine"], indent=2), flush=True)

    def save():
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8",
                               newline="\n")
    for engine in (ENGINES if a.engine == "all" else (a.engine,)):
        if not a.no_warmup:
            print(f"--- {engine}: untimed warm-up", flush=True)
            run_child(engine, "pymc", 5, 5, 1, env)
        for sampler in samplers:
            runs = []
            for k in range(a.repeats):
                print(f"--- {engine} with {sampler}, run {k + 1} of {a.repeats}", flush=True)
                runs.append(run_child(engine, sampler, a.draws, a.tune, a.chains, env))
            row = summarise(engine, sampler, runs)
            print(json.dumps({k: v for k, v in row.items() if k != "runs"}), flush=True)
            results["fits"].append(row)
            save()
    for engine in sorted({f["engine"] for f in results["fits"]}):
        f = {x["sampler_requested"]: x for x in results["fits"] if x["engine"] == engine}
        pm_, np_ = f.get("pymc", {}), f.get("numpyro", {})
        if np_.get("sampler_used") == "numpyro" and pm_.get("seconds_median"):
            print(f"{engine}: PyMC {pm_['seconds_median']} s ({pm_['seconds_min']}-"
                  f"{pm_['seconds_max']}), NumPyro {np_['seconds_median']} s "
                  f"({np_['seconds_min']}-{np_['seconds_max']}): "
                  f"{pm_['seconds_median'] / np_['seconds_median']:.1f}x by median wall time")
        elif np_:
            print(f"{engine}: NumPyro wasn't used ({np_.get('note') or np_.get('runs')})")
    print(f"Wrote {a.out}")


if __name__ == "__main__":
    import checkout_guard
    checkout_guard.require(__file__)
    main()
