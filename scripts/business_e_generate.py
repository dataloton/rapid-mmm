"""Rebuild the business E v6 data from its seed workbook, in the original call order.

Runs our path-fixed copy of the generator (data/business_e/generator/, originals in
data/business_e/source/generator/) inside a work folder laid out like the original
workspace (work/, work6/, work2/, mmm/), so each script finds its files where it
expects them. Extra environment variables (for example a switched-off channel)
are passed through to every step.

    python scripts/business_e_generate.py WORK_DIR
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GEN = ROOT / "data" / "business_e" / "generator"
SEED = ROOT / "data" / "business_e" / "source" / "generator" / "seed" / "Canadian_FMCG_MMM_Synthetic_Dataset_seed.xlsx"
RAW_NAME = "Canadian_FMCG_MMM_Synthetic_Dataset_2024-2026_v6.xlsx"


def step(script: str, cwd: Path, env: dict, *args: str) -> None:
    r = subprocess.run([sys.executable, str(GEN / script), *args], cwd=cwd, env=env,
                       capture_output=True, text=True)
    (cwd / (Path(script).stem + ".log")).write_text(r.stdout + r.stderr, encoding="utf-8")
    if r.returncode:
        sys.exit(f"{script} failed (exit {r.returncode}):\n{r.stderr[-3000:]}")


def run(base: Path, extra_env: dict | None = None, stop_after: str | None = None) -> Path:
    base = base.resolve()
    for d in ("work", "work6", "work2", "mmm/out", "mmm/colab"):
        (base / d).mkdir(parents=True, exist_ok=True)
    env = {**os.environ, "BUSINESS_E_BASE": base.as_posix(), "PYTHONHASHSEED": "0",
           "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1", "MKL_NUM_THREADS": "1",
           **(extra_env or {})}
    w, w6, w2, mmm = base / "work", base / "work6", base / "work2", base / "mmm"
    if not (w / "E.pkl").exists():             # the seed steps don't depend on any switch
        step("01_extract_seed.py", w, env, str(SEED))
        step("02_gen_v1_external_factors.py", w, env)
    step("03_gen6.py", w6, env)
    if stop_after == "03":
        return base
    step("04_rescale6.py", w6, env)
    step("05_did_experiments.py", w6, env)
    for f in ("M.pkl", "S.pkl", "E.pkl"):
        shutil.copy(w6 / "final" / f, w2 / f)
    for f in ("B.pkl", "APP.pkl", "answer_key.json", "experiments.json", "experiment_results.json",
              "crm_holdouts.json", "v6_series.json"):
        shutil.copy(w6 / f, w2 / f)
    shutil.copy(w / "seed_m.pkl", w2 / "seed_m.pkl")   # 06 reads the seed's vendor list from its own folder
    step("06_build_raw_workbook.py", w2, env, str(SEED), RAW_NAME)
    step("07_clean.py", mmm, env)
    step("08_export_clean_workbook.py", mmm, env)
    step("09_model_data.py", mmm, env)
    step("10_brand_model_data.py", mmm, env)
    return base


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    print(run(Path(sys.argv[1])))
