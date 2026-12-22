"""Prior sensitivity refits (0.12.1 item 3).

    python scripts/prior_sensitivity.py refit data/business_f hb roi
    python scripts/prior_sensitivity.py summarise data/business_f hb

``refit`` writes the loosened config to
``<business>/prior_sensitivity/configs/<engine>_<prior>.json`` and fits and
exports it into ``<business>/prior_sensitivity/<engine>_<prior>/`` (the
posterior beside it is git-ignored), timing the fit. A refit at REVIEW on
the convergence standard is rerun once with more tuning and the same seed,
into ``<engine>_<prior>_retuned/`` (decided 2026-12-21). ``summarise``
judges every refit of one engine against the original export and writes
``prior_sensitivity.json`` beside it, which grading reads. The rule and the
refits are in docs/design/prior_sensitivity_threshold.md.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

from rapid_mmm import prior_sensitivity as ps
from rapid_mmm.textfiles import write_text

ORIGINAL = {"hb": "hb_fit", "pymc": "pymc_fit"}
CONFIG = {"hb": "hb.json", "pymc": "pymc.json"}


def _channels(config: dict) -> list[str]:
    cols = config.get("channel_columns")
    return list(cols.values()) if isinstance(cols, dict) else list(cols or [])


def _health(export: Path) -> str | None:
    return _health_detail(export)["status"]


def _health_detail(export: Path) -> dict:
    """The refit's status on the repo's standard, its numbers and its time,
    kept in the summary (the refit exports themselves aren't committed)."""
    from rapid_mmm.grading import raw_health
    from rapid_mmm.results import MMMResults
    h = raw_health(MMMResults.load(export))
    t = export / "refit_timing.json"
    minutes = round(json.loads(t.read_text(encoding="utf-8"))["seconds"] / 60, 1) if t.is_file() else None
    return {"status": h["status"], "max_r_hat": h["max_r_hat"], "divergences": h["divergences"],
            "min_ess_bulk": h["min_ess_bulk"], "minutes": minutes}


def _fit(business: Path, engine: str, name: str, cfg: dict, label: str) -> tuple[Path, float]:
    cfg_dir = business / ps.FOLDER / "configs"
    cfg_dir.mkdir(parents=True, exist_ok=True)
    cfg_path = cfg_dir / f"{name}.json"
    write_text(cfg_path, json.dumps(cfg, indent=2) + "\n")
    out = business / ps.FOLDER / name
    info = json.loads((business / ORIGINAL[engine] / "model_info.json").read_text(encoding="utf-8"))
    argv = ["--config", str(cfg_path), "--out", str(out),
            "--model-name", f"{info['model_name']} ({label})",
            "--currency", info.get("currency") or "", "--outcome", info.get("outcome") or "revenue"]
    start = time.perf_counter()
    if engine == "hb":
        from rapid_mmm.hb_export import main_fit
    else:
        from rapid_mmm.pymc_export import main_fit
    main_fit(argv)
    seconds = time.perf_counter() - start
    write_text(out / "refit_timing.json",
               json.dumps({"engine": engine, "refit": name, "seconds": round(seconds, 1)}, indent=1) + "\n")
    print(f"{name}: fit and export took {seconds / 60:.1f} minutes")
    return out, seconds


def refit_cfg(business: Path, engine: str, prior: str) -> dict:
    """The refit's config, from the original fit's config as it is now."""
    src = business / "configs" / CONFIG[engine]
    base = json.loads(src.read_text(encoding="utf-8"))
    cfg = ps.refit_config(base, engine, prior, _channels(base))
    if engine == "hb":
        # hb reads csv_path from the config's own folder.
        data = (src.parent / base["csv_path"]).resolve()
        cfg["csv_path"] = Path(os.path.relpath(data, (business / ps.FOLDER / "configs").resolve())).as_posix()
    return cfg


def _stale(business: Path, name: str, expected: dict) -> bool:
    """True when the config a refit was run from isn't the one the original
    config gives now (an earlier refit left in the folder)."""
    p = business / ps.FOLDER / "configs" / f"{name}.json"
    return not p.is_file() or json.loads(p.read_text(encoding="utf-8")) != expected


def refit(business: Path, engine: str, prior: str, *, only_retune: bool = False) -> Path:
    cfg = refit_cfg(business, engine, prior)
    name = f"{engine}_{prior}"
    out = business / ps.FOLDER / name
    if not only_retune:
        out, _ = _fit(business, engine, name, cfg, f"{prior} prior loosened")
    status = _health(out)
    print(f"{name}: health {status}")
    if status == "REVIEW":
        out, _ = _fit(business, engine, f"{name}_retuned", ps.retune(cfg),
                      f"{prior} prior loosened, retuned")
        print(f"{name}_retuned: health {_health(out)}")
    return out


def _rel(d: Path, start: Path) -> str:
    return Path(os.path.relpath(d, start)).as_posix()


def summarise(business: Path, engine: str) -> Path:
    original_dir = business / ORIGINAL[engine]
    original = ps.roi_draws(original_dir)
    refits = {}
    for prior in ps.PRIORS:
        first = business / ps.FOLDER / f"{engine}_{prior}"
        again = business / ps.FOLDER / f"{engine}_{prior}_retuned"
        if not (first / "model_info.json").is_file():
            refits[prior] = ps.judge(original, None, None, prior)
            continue
        words = ps.PRIOR_WORDS[prior]
        expected = refit_cfg(business, engine, prior)
        if _stale(business, f"{engine}_{prior}", expected):
            refits[prior] = {"assessed": False, "reason": (
                f"the refit loosening {words} wasn't run from the current config; rerun it")}
            continue
        status = _health(first)
        d, note = first, {"runs": [{"export": _rel(first, original_dir), **_health_detail(first)}]}
        if status is None:
            refits[prior] = {"assessed": False, **note,
                             "reason": f"the refit loosening {words} has no convergence diagnostics"}
            continue
        if (status == "REVIEW" and (again / "model_info.json").is_file()
                and _stale(business, f"{engine}_{prior}_retuned", ps.retune(expected))):
            refits[prior] = {"assessed": False, **note, "reason": (
                f"the rerun of the refit loosening {words} wasn't run from the current config; "
                "rerun it")}
            continue
        if status == "REVIEW" and (again / "model_info.json").is_file():
            d = again
            note = {"first_run_health": status, "retuned": ps.RETUNE,
                    "runs": [*note["runs"], {"export": _rel(again, original_dir), **_health_detail(again)}]}
            status = _health(again)
        elif status == "REVIEW":
            refits[prior] = ps.judge(original, None, None, prior) | note | {
                "reason": f"the refit loosening {ps.PRIOR_WORDS[prior]} came back at REVIEW and "
                          "its rerun with more tuning hasn't been run"}
            continue
        refits[prior] = ps.judge(original, ps.roi_draws(d), status, prior) | note | {
            "export": _rel(d, original_dir)}
        if "first_run_health" in note and status != "PASS":
            r = note["runs"][-1].get("max_r_hat")
            r_text = f" (R-hat {r:.3f})" if isinstance(r, (int, float)) else ""
            verb = "stayed at REVIEW" if status == "REVIEW" else f"fell to {status}"
            refits[prior]["reason"] = (
                f"the refit loosening {words} {verb} after a rerun with more tuning{r_text}")
    path = original_dir / ps.FILE
    write_text(path, json.dumps({"rule": ps.RULE, "refits": refits}, indent=1) + "\n")
    print(f"wrote {path}")
    return path


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("refit")
    r.add_argument("business", type=Path)
    r.add_argument("engine", choices=ps.ENGINES)
    r.add_argument("prior", choices=ps.PRIORS)
    r.add_argument("--only-retune", action="store_true",
                   help="the refit exists: rerun it with more tuning if it is at REVIEW")
    s = sub.add_parser("summarise")
    s.add_argument("business", type=Path)
    s.add_argument("engine", choices=ps.ENGINES)
    a = p.parse_args(argv)
    if a.cmd == "refit":
        refit(a.business, a.engine, a.prior, only_retune=a.only_retune)
    else:
        summarise(a.business, a.engine)
    return 0


if __name__ == "__main__":
    sys.exit(main())
