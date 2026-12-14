"""Meridian's before/after fits on sample business C (run where Meridian runs).

Meridian needs JAX with AVX2, so these fits run off the development laptop.
Three arms, one fit per process, each exported to data/business_c/:

    before      104 history weeks, no calibration     -> meridian_before/
    data_only   + the 8 test weeks, no calibration    -> meridian_data_only/
    calibrated  + the 8 test weeks, with the registered
                TV test as an ROI prior               -> meridian_calibrated/

``data_only`` separates what the test weeks' data alone change from what
the calibration changes. ``calibrated`` reads the registry
(data/business_c/experiments/); the arms after ``before`` need the
registered TV test to be there.

Meridian's geo models need a population per geo; business C has none, so
every geo gets population 1 (media are then modelled per geo, unscaled),
and the spend columns double as the media columns. Both are written to
meridian_*.csv copies; the source CSVs aren't changed.

    python scripts/business_c_meridian.py --arm before
    python scripts/business_c_meridian.py --arm data_only
    python scripts/business_c_meridian.py --arm calibrated
    python scripts/business_c_meridian.py --arm all

Seeds are in the configs (data/business_c/configs/meridian_*.json) and are
fixed before any fit. Writes data/business_c/meridian_<arm>/ and a
timing and ROI summary in data/business_c/meridian_runs.json.
"""

from __future__ import annotations

import argparse
import json
import platform
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
C = ROOT / "data" / "business_c"
TEST_ID = "c-tv-go-dark"
ARMS = ("before", "data_only", "calibrated")


def test_csv() -> Path:
    """weekly_test.csv: the history plus the TV test's 8 weeks, regenerated
    from the generator's fixed seed and the registered test's geos."""
    out = C / "weekly_test.csv"
    if out.exists():
        return out
    rec_path = C / "experiments" / f"{TEST_ID}.json"
    if not rec_path.exists():
        sys.exit(f"{rec_path} isn't there yet: the TV test must be registered before the "
                 "data_only and calibrated arms. Run --arm before for now.")
    rec = json.loads(rec_path.read_text(encoding="utf-8"))
    sys.path.insert(0, str(ROOT / "scripts"))
    import generate_business_c as gc
    gc.write_csv(out, gc.simulate({"tv": rec["geos"]["treatment"]}, int(rec["weeks"])))
    return out


POPULATION = {"kind": "add_constant_column", "column": "population", "value": 1}


def meridian_csv(src: Path) -> Path:
    """meridian_<name>.csv: the source plus population = 1, built by the same
    step the same-data check reruns (rapid_mmm.derived_data), so the
    fit's recorded derivation can be checked (data_derivation_*.json)."""
    from rapid_mmm.derived_data import rebuild
    dst = src.with_name(f"meridian_{src.name}")
    dst.write_bytes(rebuild(src.read_bytes(), POPULATION))
    return dst


def run_arm(arm: str) -> dict:
    src = C / "weekly.csv" if arm == "before" else test_csv()
    meridian_csv(src)
    cfg = C / "configs" / f"meridian_{arm}.json"
    out = C / f"meridian_{arm}"
    code = ("import sys; from rapid_mmm.meridian_export import main_fit; "
            "main_fit(sys.argv[1:])")
    cmd = [sys.executable, "-c", code, "--config", str(cfg), "--out", str(out),
           "--currency", "USD", "--model-name", f"meridian-{arm.replace('_', '-')}"]
    t0 = time.perf_counter()
    p = subprocess.run(cmd, cwd=ROOT)
    seconds = time.perf_counter() - t0
    if p.returncode != 0:
        sys.exit(f"the {arm} fit failed (exit code {p.returncode})")
    from rapid_mmm.results import MMMResults
    res = MMMResults.load(out)
    roi = {ch: res.channel_roi(ch) for ch in res.channels}
    info = json.loads((out / "model_info.json").read_text(encoding="utf-8"))
    return {"arm": arm, "seconds": round(seconds, 1), "roi": roi,
            "health": info.get("health"), "calibration": info.get("calibration"),
            "calibration_experiments": info.get("calibration_experiments")}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--arm", choices=(*ARMS, "all"), required=True)
    a = p.parse_args()
    try:
        from importlib.metadata import version
        mver = version("google-meridian")
    except Exception:
        sys.exit("Meridian isn't installed here: pip install -e \".[meridian]\"")
    results_path = C / "meridian_runs.json"
    runs = json.loads(results_path.read_text(encoding="utf-8")) if results_path.exists() else {}
    runs.setdefault("environment", {}).update({
        "meridian": mver, "python": platform.python_version(),
        "platform": platform.platform(), "processor": platform.processor()})
    for arm in (ARMS if a.arm == "all" else (a.arm,)):
        print(f"--- {arm}")
        runs[arm] = run_arm(arm)
        results_path.write_text(json.dumps(runs, indent=2) + "\n", encoding="utf-8",
                                newline="\n")
        print(json.dumps(runs[arm]["roi"], indent=2))
    print(f"Wrote {results_path}")


if __name__ == "__main__":
    import checkout_guard
    checkout_guard.require(__file__)
    main()
