"""Data-readiness diagnosis for a weekly geo panel, before any fit
(docs/fitting_plans/phase2_diagnosis.md). Needs numpy and pandas (the
``diagnose`` extra); the server imports this package only inside its tool.

    rapid-mmm-diagnose CONFIG [--experiments DIR] [--currency CUR] [--out JSON]
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from ..errors import UserFacingError, require_extra

VERDICTS = ("ready", "ready with caution", "not ready")
MAX_SUMMARY_FINDINGS = 7


def verdict(checks: list[dict]) -> str:
    st = {c["status"] for c in checks}
    return "not ready" if "block" in st else "ready with caution" if "warn" in st else "ready"


def summary(v: str, checks: list[dict]) -> list[str]:
    block = [c for c in checks if c["status"] == "block"]
    warn = [c for c in checks if c["status"] == "warn"]
    head = {"ready": "The data are ready to model: no check found a problem.",
            "ready with caution": (f"The data can be modelled with caution: {len(warn)} finding(s) to "
                                   "weigh, none blocking."),
            "not ready": (f"The data are not ready to model: {len(block)} blocking finding(s) to fix "
                          "first" + (f", and {len(warn)} to weigh." if warn else "."))}[v]
    shown = (block + warn)[:MAX_SUMMARY_FINDINGS]
    lines = [head] + [c["finding"] for c in shown]
    if len(block) + len(warn) > len(shown):
        lines.append(f"{len(block) + len(warn) - len(shown)} more in the detailed checks.")
    return lines


def diagnose(config: str | Path, *, experiments: str | Path | None = None,
             currency: str | None = None, readiness: str | Path | None = None) -> dict:
    """``readiness``: the readiness questionnaire's file (default:
    readiness.json in the config's folder)."""
    require_extra("diagnose", "The data-readiness diagnosis")   # before numpy and pandas load
    from ..calibrate import portable_path
    from . import checks as ck
    from . import panel

    p = ck.load(config, experiments=experiments, currency=currency, readiness=readiness)
    out = ck.structure(p)
    if any(c["status"] == "block" for c in out):
        rest = [ck._c(g, "not applicable", "Fix the blocking structure findings first.")
                for g in ("anomalies", "identifiability", "collinearity", "confounding", "experiments")]
        allc = out + rest
    else:
        dc = panel.checks(p.df, p.date, p.geo, p.channels, list(p.controls))
        allc = (out + ck.anomaly_check(p) + ck.identifiability(p, dc) + ck.collinearity(p, dc)
                + ck.confounding(p, dc) + ck.experiments(p))
    allc += ck.readiness_check(p)
    v = verdict(allc)
    return {"verdict": v, "summary": summary(v, allc), "checks": allc,
            "data": {"config": portable_path(config), "geos": int(p.df[p.geo].nunique()),
                     "weeks": len(p.dates), "channels": p.channels, "controls": p.controls,
                     "experiments": portable_path(p.experiments) if p.experiments else None,
                     "readiness": portable_path(p.readiness.path) if p.readiness.path else None}}


def anomaly_events(config: str | Path) -> list[dict]:
    """The anomaly events diagnose_data flags (not those a declared driver
    explains), for design_experiment's check."""
    require_extra("diagnose", "The anomaly check")   # before numpy and pandas load
    from . import checks as ck

    p = ck.load(config)
    return ck.anomaly_check(p)[0]["details"].get("events") or []


class DataNotReady(UserFacingError, SystemExit):
    """Strict data mode refused a fit. A SystemExit, so the fit command stops
    with the message (exit status 1); ``code`` carries the three-part text,
    since SystemExit's own __init__ isn't reached through UserFacingError's."""

    def __init__(self, *, what: str, why: str, next_step: str):
        super().__init__(what=what, why=why, next_step=next_step)
        self.code = self.message


def require_ready(config: str | Path, out_dir: str | Path | None = None, *,
                  currency: str | None = None) -> dict:
    """Strict mode for the fit commands: diagnose, write diagnosis.json to
    ``out_dir``, and refuse (raise DataNotReady) when the verdict is "not
    ready"."""
    res = diagnose(config, currency=currency)
    if out_dir:
        Path(out_dir).mkdir(parents=True, exist_ok=True)
        (Path(out_dir) / "diagnosis.json").write_text(json.dumps(res, indent=1, default=str) + "\n",
                                                      encoding="utf-8", newline="\n")
    if res["verdict"] == "not ready":
        saved = f" (diagnosis.json in {out_dir} has the details)" if out_dir else ""
        raise DataNotReady(
            what="Strict data mode: the data are not ready to model, so the fit was not run.\n"
                 + "\n".join(res["summary"]),
            why=("the data checks found problems that would make the fit's results misleading "
                 "(the verdict is \"not ready\")."),
            next_step=(f"fix the problems listed above{saved} and run the fit again, or drop --strict-data (and \"data_readiness\": "
                       "\"strict\" in the config) to fit anyway."))
    return res


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="rapid-mmm-diagnose", description=__doc__.splitlines()[0])
    ap.add_argument("config")
    ap.add_argument("--experiments")
    ap.add_argument("--currency")
    ap.add_argument("--readiness", help="the readiness questionnaire (default: readiness.json next to the config)")
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    res = diagnose(a.config, experiments=a.experiments, currency=a.currency, readiness=a.readiness)
    text = json.dumps(res, indent=1, default=str) + "\n"
    if a.out:
        Path(a.out).write_text(text, encoding="utf-8", newline="\n")
    print("\n".join(res["summary"]))
