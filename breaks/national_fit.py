"""Full fits of business F's national totals with the configs that `rapid-mmm init` writes (issue 175).

    python breaks/national_fit.py            three fits, one after the other
    python breaks/national_fit.py --small    the same with very few draws, only to see that it runs

hb and PyMC-Marketing start from each channel's return, as init now sets them up. The third fit is
PyMC-Marketing without those settings, as init set it up until 0.12.3. For each one it prints how long
the fit took, the model's health, the range its starting assumptions give media, the range init's
settings would give when that one fails, and every channel's return. The files go to a new temporary
folder, whose path it prints.
"""

from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
SPENDS = ["tv_spend", "olv_spend", "search_spend", "social_spend"]
SMALL = {"draws": 20, "tune": 20, "chains": 2, "cores": 1}


def quietly(what, *args) -> str | None:
    """None when it worked, or everything it printed with the error at the end."""
    said = io.StringIO()
    try:
        with contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
            code = what(*args)
    except SystemExit as e:
        code = e.code
    except Exception:
        return said.getvalue() + traceback.format_exc()
    return said.getvalue() if code else None


def show(name: str, out: Path, seconds: float) -> None:
    from rapid_mmm.results import MMMResults
    r = MMMResults.load(out)
    info = json.loads((out / "model_info.json").read_text(encoding="utf-8"))
    health = r.model_health()
    print(f"== {name}: {health['verdict']} [{seconds:.0f} s]")
    print("   " + ", ".join(f"{k} {v}" for k, v in (info.get("health") or {}).items() if isinstance(v, (int, float, str))))
    for warning in health["warnings"]:
        print(f"   - {warning}")
    check = out / "prior_check.json"
    if check.is_file():
        report = json.loads(check.read_text(encoding="utf-8"))
        for words, gate in (("starting assumptions", report["gate"]), ("with init's settings", report.get("with_effect_prior_roi"))):
            if gate:
                low, high = gate["media_share"]["ci"]
                print(f"   {words}: media at {low:.1%} to {high:.1%} of revenue, {'passes' if gate['passed'] else 'fails'}")
    for channel in r.list_channels():
        roi = r.channel_roi(channel)
        print(f"   {channel}: return {roi['roi']:.2f}, {roi['roi_ci'][0]:.2f} to {roi['roi_ci'][1]:.2f}")
    sys.stdout.flush()


def main() -> int:
    import pandas as pd

    from rapid_mmm import cli, hb_export, pymc_export
    small = "--small" in sys.argv[1:]
    here = Path(tempfile.mkdtemp(prefix="national_fit_"))
    print(f"files in {here}", flush=True)
    rows = pd.read_csv(ROOT / "data" / "business_f" / "weekly.csv")
    rows.groupby("date", as_index=False).agg({"revenue": "sum", **{c: "sum" for c in SPENDS}, "price": "mean", "holiday": "max"}
                                             ).to_csv(here / "weekly.csv", index=False)
    failed = quietly(cli.main, ["init", str(here / "weekly.csv"), "--date", "date", "--outcome", "revenue", "--channels", *SPENDS,
                                "--controls", "price", "holiday", "--currency", "CAD", "--out", str(here / "models")])
    if failed:
        print(failed)
        return 1
    holdout = json.loads((ROOT / "data" / "business_f" / "configs" / "pymc.json").read_text(encoding="utf-8"))["holdout"]
    bad = 0
    for name, engine, fit, settings in (("PyMC-Marketing, as init sets it up now", "pymc", pymc_export.main_fit, True),
                                        ("PyMC-Marketing, as init set it up until 0.12.3", "pymc", pymc_export.main_fit, False),
                                        ("hb, as init sets it up now", "hb", hb_export.main_fit, True)):
        config = json.loads((here / "models" / "configs" / f"{engine}.json").read_text(encoding="utf-8")) | {"holdout": holdout}
        if not settings:
            del config["model_spec"]
        if small:
            config["sampling"] = SMALL
        folder = here / (engine if settings else f"{engine}_before")
        path = here / f"{folder.name}.json"
        path.write_text(json.dumps(config, indent=2), encoding="utf-8")
        t = time.time()
        failed = quietly(fit, ["--config", str(path), "--out", str(folder), *(["--draws", "20"] if small else [])])
        if failed:
            bad += 1
            print(f"== {name}: the fit stopped\n{failed[-3000:]}", flush=True)
        else:
            show(name, folder, time.time() - t)
    return bad


if __name__ == "__main__":
    sys.exit(main())
