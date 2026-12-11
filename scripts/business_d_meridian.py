"""Meridian's fit on sample business D (run where Meridian runs).

Meridian needs JAX with AVX2, so this fit runs off the development laptop
(Linux or Colab), as for business C. One fit, one process:

    python scripts/business_d_meridian.py --check   # here: config and input data, no Meridian
    python scripts/business_d_meridian.py           # there: fit -> data/business_d/meridian_fit/

The config is ``data/business_d/configs/meridian.json`` (the fitting plan's
point 7, ``docs/fitting_plans/business_d.md``). There is no Meridian
"before" fit: it had no first config.

Before fitting, the script regenerates ``meridian_weekly.csv`` with
``business_d_meridian_data.py`` (weekly.csv plus population from geos.csv
plus the anomaly indicators read from anomaly_check.json; weekly.csv isn't
changed and the derived file is never hand-edited), and checks it against
the config. After fitting it scores recovery with
``business_d_recovery.py`` and writes a timing and ROI summary to
``data/business_d/meridian_runs.json``.

Seed 1 is in the config, fixed before any fit. Meridian isn't reproducible
on CPU (LEARNINGS, reproducibility), so a rerun won't match exactly.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import platform
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
D = ROOT / "data" / "business_d"
CONFIG = D / "configs" / "meridian.json"
OUT = D / "meridian_fit"
sys.path.insert(0, str(ROOT / "scripts"))


def check(config_path: Path = CONFIG) -> dict:
    """Everything that can be checked without Meridian: the derived CSV is
    the script's output, and every column the config names is there, numeric
    and complete, with a positive population per geo and one 1 per indicator."""
    import business_d_meridian_data as md

    fields, rows = md.build()
    with open(md.OUT, newline="", encoding="utf-8") as f:
        if list(csv.DictReader(f)) != rows:
            raise SystemExit(f"{md.OUT} isn't what business_d_meridian_data.py writes: "
                             "rerun that script, never edit the file")
    cfg = json.loads(config_path.read_text(encoding="utf-8"))
    if (ROOT / cfg["csv_path"]).resolve() != md.OUT.resolve():
        raise SystemExit(f"config csv_path {cfg['csv_path']} isn't {md.OUT}")
    cols = cfg["coord_to_columns"]
    numeric = [cols["kpi"], cols["population"], *cols["controls"], *cols["media"],
               *cols["media_spend"]]
    missing = [c for c in [cols["time"], cols["geo"], *numeric] if c not in fields]
    if missing:
        raise SystemExit(f"columns missing from {md.OUT.name}: {missing}")
    for c in numeric:
        vals = [float(r[c]) for r in rows]
        if not all(math.isfinite(v) for v in vals):
            raise SystemExit(f"{c} has a missing or non-finite value")
    geos = sorted({r[cols["geo"]] for r in rows})
    weeks = sorted({r[cols["time"]] for r in rows})
    if len(rows) != len(geos) * len(weeks):
        raise SystemExit("the panel isn't one row per geo and week")
    pops = {r[cols["geo"]]: float(r[cols["population"]]) for r in rows}
    if min(pops.values()) <= 0:
        raise SystemExit("a geo has no population")
    ind = [i["name"] for i in md.indicators(
        json.loads((D / "anomaly_check.json").read_text(encoding="utf-8")))]
    if [c for c in cols["controls"] if c.startswith("anomaly_")] != ind:
        raise SystemExit("the config's anomaly indicators aren't anomaly_check.json's")
    for c in ind:
        if sum(float(r[c]) for r in rows) != 1:
            raise SystemExit(f"{c} isn't 1 in exactly one geo-week")
    if cols["media"] != list(cfg["media_to_channel"]) or \
            cols["media_spend"] != list(cfg["media_spend_to_channel"]):
        raise SystemExit("media columns and channel mappings differ")
    spec = cfg["model_spec"]
    return {"geos": len(geos), "weeks": len(weeks), "channels": len(cols["media"]),
            "controls": cols["controls"], "max_lag": spec["max_lag"],
            "adstock_weights": spec["max_lag"] + 1, "knots": spec["knots"],
            "knot_spacing_weeks": round((len(weeks) - 1) / (spec["knots"] - 1), 1)}


def fit() -> dict:
    import business_d_meridian_data as md

    md.main()
    summary = check()
    code = ("import sys; from rapid_mmm.meridian_export import main_fit; "
            "main_fit(sys.argv[1:])")
    cmd = [sys.executable, "-c", code, "--config", str(CONFIG.relative_to(ROOT)),
           "--out", str(OUT.relative_to(ROOT)), "--currency", "CAD",
           "--model-name", "meridian-mmm"]
    t0 = time.perf_counter()
    p = subprocess.run(cmd, cwd=ROOT)
    seconds = time.perf_counter() - t0
    if p.returncode != 0:
        sys.exit(f"the Meridian fit failed (exit code {p.returncode})")
    import business_d_recovery as rec
    rec.main([str(OUT.relative_to(ROOT))])
    recovery = json.loads((OUT / "recovery.json").read_text(encoding="utf-8"))
    return {"seconds": round(seconds, 1), "input": summary,
            "health": recovery["health_verdict"],
            "pass_criteria": recovery["pass_criteria"],
            "switch_off_reference": recovery["switch_off_reference"],
            "roi": {c: {k: r[k] for k in ("roi", "roi_ci", "mroi")}
                    for c, r in recovery["channels"].items()}}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--check", action="store_true",
                   help="check the config and input data only (no Meridian needed)")
    a = p.parse_args()
    if a.check:
        print(json.dumps(check(), indent=2))
        return
    try:
        from importlib.metadata import version
        mver = version("google-meridian")
    except Exception:
        sys.exit("Meridian isn't installed here: pip install -e \".[meridian]\"")
    run = fit()
    run["environment"] = {"meridian": mver, "python": platform.python_version(),
                          "platform": platform.platform(), "processor": platform.processor()}
    path = D / "meridian_runs.json"
    path.write_text(json.dumps(run, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"Wrote {path}")


if __name__ == "__main__":
    import checkout_guard
    checkout_guard.require(__file__)
    main()
