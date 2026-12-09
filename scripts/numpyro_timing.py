"""Time PyMC's own NUTS sampler against NumPyro on the same models.

Fits hb and PyMC-Marketing on sample business C (104 weeks, 16 geos), each
with ``nuts_sampler`` "pymc" and "numpyro", the same seed, draws and
chains, one fit per process, threads pinned (OMP_NUM_THREADS and
OPENBLAS_NUM_THREADS = 1). For each fit it records the wall time of
sampling, the sampler actually used (NumPyro falls back to PyMC where JAX
can't run, e.g. without AVX2; a fallback is reported, never timed as
NumPyro), the worst R-hat, the smallest bulk ESS and ESS per second.

    python scripts/numpyro_timing.py                       # both engines, both samplers
    python scripts/numpyro_timing.py --engine hb --draws 500 --tune 500
    python scripts/numpyro_timing.py --out numpyro_timing.json

Needs PyMC (and PyMC-Marketing for the pymc engine); NumPyro needs
pip install "pymc[jax]" (JAX with AVX2). Writes the results as JSON
(default: data/business_c/numpyro_timing.json).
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
ENGINES = ("hb", "pymc")
SAMPLERS = ("pymc", "numpyro")

CHILD = r'''
import json, sys, time
engine, sampler, draws, tune, chains, out = sys.argv[1:7]
from pathlib import Path
ROOT = Path(sys.argv[7])
cfg_path = ROOT / "data" / "business_c" / "configs" / f"{engine}_before.json"
cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
cfg["experiments"] = False
cfg["sampling"] = {**cfg["sampling"], "draws": int(draws), "tune": int(tune),
                   "chains": int(chains), "nuts_sampler": sampler}
if engine == "hb":
    from rapid_mmm import hb_export as hb
    spec = hb.parse_hb_config(cfg, cfg_path.parent)
    model = hb.build_model(hb.prepare(spec, hb.read_panel(spec)))
    _, diag = hb.sample(model, spec["sampling"])
    res = {"sampler_used": diag["sampler"], "note": diag["sampler_note"],
           "seconds": diag["sampling_seconds"], "max_r_hat": diag["max_r_hat"],
           "min_ess_bulk": diag["min_ess_bulk"], "divergences": diag["divergences"]}
else:
    import os
    os.chdir(ROOT)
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
           "max_r_hat": d["max_r_hat"], "min_ess_bulk": d["min_ess_bulk"],
           "divergences": d["divergences"]}
Path(out).write_text(json.dumps(res), encoding="utf-8")
'''


def versions() -> dict:
    from importlib.metadata import PackageNotFoundError, version
    out = {}
    for d in ("pymc", "pymc-marketing", "pytensor", "numpyro", "jax", "jaxlib"):
        try:
            out[d] = version(d)
        except PackageNotFoundError:
            out[d] = None
    return out


def main() -> None:
    p = argparse.ArgumentParser(description="Time PyMC's NUTS against NumPyro.")
    p.add_argument("--engine", choices=(*ENGINES, "all"), default="all")
    p.add_argument("--draws", type=int, default=500)
    p.add_argument("--tune", type=int, default=500)
    p.add_argument("--chains", type=int, default=4)
    p.add_argument("--samplers", default="pymc,numpyro",
                   help="comma-separated (default pymc,numpyro)")
    p.add_argument("--threads", choices=("pinned", "default"), default="pinned",
                   help="pin BLAS/OpenMP to one thread per process (default), or leave "
                        "the libraries' defaults, to time the pinning itself")
    p.add_argument("--no-warmup", action="store_true",
                   help="skip the untimed warm-up fit per engine (the first fit in an "
                        "environment pays one-off compilation and caching)")
    p.add_argument("--out", default=str(C / "numpyro_timing.json"))
    a = p.parse_args()
    samplers = tuple(a.samplers.split(","))
    env = dict(os.environ)
    if a.threads == "pinned":
        env.update({"OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1", "MKL_NUM_THREADS": "1"})
    else:
        for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
            env.pop(k, None)
        env["RAPID_MMM_THREADS"] = "auto"
    results = {"environment": {"python": platform.python_version(),
                               "platform": platform.platform(),
                               "processor": platform.processor(), "cpus": os.cpu_count(),
                               "versions": versions()},
               "settings": {"draws": a.draws, "tune": a.tune, "chains": a.chains,
                            "data": "sample business C, 104 weeks x 16 geos",
                            "threads": ("OMP/OPENBLAS/MKL = 1" if a.threads == "pinned"
                                        else "library defaults") + ", one fit per process",
                            "warmup": not a.no_warmup},
               "fits": []}
    for engine in (ENGINES if a.engine == "all" else (a.engine,)):
        if not a.no_warmup:
            print(f"--- {engine}: untimed warm-up", flush=True)
            with tempfile.TemporaryDirectory() as tmp:
                subprocess.run([sys.executable, "-c", CHILD, engine, "pymc", "5", "5", "1",
                                str(Path(tmp) / "w.json"), str(ROOT)], env=env)
        for sampler in samplers:
            print(f"--- {engine} with {sampler}", flush=True)
            with tempfile.TemporaryDirectory() as tmp:
                o = Path(tmp) / "r.json"
                r = subprocess.run([sys.executable, "-c", CHILD, engine, sampler, str(a.draws),
                                    str(a.tune), str(a.chains), str(o), str(ROOT)], env=env)
                row = (json.loads(o.read_text(encoding="utf-8")) if r.returncode == 0
                       and o.exists() else {"error": f"exit code {r.returncode}"})
            row.update({"engine": engine, "sampler_requested": sampler})
            if row.get("seconds") and row.get("min_ess_bulk"):
                row["ess_per_second"] = round(row["min_ess_bulk"] / row["seconds"], 3)
            print(json.dumps(row), flush=True)
            results["fits"].append(row)
            Path(a.out).write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8",
                                   newline="\n")
    for engine in {f["engine"] for f in results["fits"]}:
        f = {x["sampler_requested"]: x for x in results["fits"] if x["engine"] == engine}
        if f.get("numpyro", {}).get("sampler_used") == "numpyro" and f["pymc"].get("seconds"):
            print(f"{engine}: NumPyro {f['pymc']['seconds'] / f['numpyro']['seconds']:.1f}x "
                  "faster by wall time")
        elif "numpyro" in f:
            print(f"{engine}: NumPyro wasn't used ({f['numpyro'].get('note') or f['numpyro'].get('error')})")
    print(f"Wrote {a.out}")


if __name__ == "__main__":
    main()
