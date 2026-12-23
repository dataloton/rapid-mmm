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
from ..textfiles import write_text

VERDICTS = ("ready", "ready with caution", "not ready")
MAX_SUMMARY_FINDINGS = 7


def verdict(checks: list[dict]) -> str:
    st = {c["status"] for c in checks}
    return "not ready" if "block" in st else "ready with caution" if "warn" in st else "ready"


def count(n: int, word: str, many: str | None = None) -> str:
    """"1 finding", "4 findings": a count with its noun in the singular or
    plural (``many`` when the plural isn't the word plus s)."""
    return f"{n} {word if n == 1 else many or word + 's'}"


def summary(v: str, checks: list[dict]) -> list[str]:
    block = [c for c in checks if c["status"] == "block"]
    warn = [c for c in checks if c["status"] == "warn"]
    head = {"ready": "The data are ready to model: no check found a problem.",
            "ready with caution": (f"The data can be modelled with caution: {count(len(warn), 'finding')} to "
                                   "weigh, none blocking."),
            "not ready": (f"The data are not ready to model: {count(len(block), 'blocking finding')} to fix "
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


def anomaly_report(config: str | Path) -> dict:
    """Whether the anomaly check ran on this config's data, the events it
    flagged (not those a declared driver explains), and, when it couldn't
    run, why: ``{"ran": bool, "events": [...], "reason": str | None}``.

    An empty ``events`` with ``ran`` true means the check looked and found
    nothing. With ``ran`` false nothing was looked for, which a caller
    must say rather than show no warnings (design_experiment, v0.12)."""
    require_extra("diagnose", "The anomaly check")   # before numpy and pandas load
    from . import checks as ck

    c = ck.anomaly_check(ck.load(config))[0]
    d = c["details"]
    if d.get("ran") is False:
        return {"ran": False, "events": [], "reason": d.get("reason") or c["finding"]}
    return {"ran": True, "events": d.get("events") or [], "reason": None}


def anomaly_events(config: str | Path) -> list[dict]:
    """The anomaly events diagnose_data flags (not those a declared driver
    explains). Refused when the check couldn't run: an empty list from
    here always means it ran and flagged nothing. ``anomaly_report`` gives
    the reason without raising."""
    from ..errors import UserValueError

    rep = anomaly_report(config)
    if not rep["ran"]:
        raise UserValueError(
            what=f"the anomaly check couldn't run on {Path(config).name}: {rep['reason']}.",
            why="its rule compares each region-week with the other regions and with what the outcome's "
                "known drivers predict, so it needs two or more regions, and the outcome and every "
                "driver in every row.",
            next_step="fill any empty values in (or take the column out of the declared drivers) and run "
                      "it again; diagnose_data on the same config lists every bad value. With one region, "
                      "look at the outcome by week instead.")
    return rep["events"]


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
        write_text(Path(out_dir) / "diagnosis.json", json.dumps(res, indent=1, default=str) + "\n")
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
        write_text(a.out, text)
    print("\n".join(res["summary"]))
