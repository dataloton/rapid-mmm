"""Run history: one JSON record per fit or export, kept in git.

Every exporter calls :func:`record_run` after writing an export. The record
says which engine and version produced it, from which config (a hash) and
data (the fingerprint), how healthy it was and what it estimated per
channel (ROI and mROI with intervals, computed by results.py exactly as the
tools compute them). :func:`run_history` reads the records back and flags
estimates that moved further than their intervals between consecutive runs
of the same model. Standard library only.

Where the history is, first match wins: ``MMM_RUNS``; the ``runs/``
folder next to the export folder (its parent), which for the bundled data
is the folder holding models.json.

One file per run (``<UTC time>_<model>_<hash>.json``) rather than one
appended file, so runs made on different machines never conflict in git.
"""

from __future__ import annotations

import datetime
import hashlib
import json
import os
import re
from collections.abc import Mapping
from pathlib import Path

from . import __version__
from .errors import UserKeyError
from .textfiles import write_text

SCHEMA_VERSION = 1


def runs_dir_for(out_dir: str | Path, env: Mapping[str, str] | None = None) -> Path:
    env = os.environ if env is None else env
    if env.get("MMM_RUNS"):
        return Path(env["MMM_RUNS"])
    return Path(out_dir).resolve().parent / "runs"


def config_hash(config: dict | None) -> str | None:
    """SHA-256 of the config as canonical JSON (sorted keys), or None."""
    if not config:
        return None
    text = json.dumps(config, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _round(v, nd: int = 6):
    if isinstance(v, float):
        return round(v, nd)
    if isinstance(v, list):
        return [_round(x, nd) for x in v]
    return v


def build_record(out_dir: str | Path, *, engine: str, engine_version: str | None = None,
                 config: dict | None = None, action: str = "fit",
                 calibration_used: list | None = None, timestamp: str | None = None) -> dict:
    """The history record for the export in ``out_dir`` (read back as the server would)."""
    from .results import MMMResults

    r = MMMResults.load(out_dir)
    health = r.model_health()
    channels = {}
    for ch in r.list_channels():
        roi = r.channel_roi(ch)
        row = {k: _round(roi[k]) for k in ("spend", "roi", "mroi", "roi_ci", "mroi_ci")
               if roi.get(k) is not None}
        row["roi_definition"] = roi["roi_definition"]
        channels[ch] = row
    info = json.loads((Path(out_dir) / "model_info.json").read_text(encoding="utf-8"))
    ts = timestamp or datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    rec = {
        "schema_version": SCHEMA_VERSION,
        "timestamp": ts,
        "action": action,
        "model_name": r.model_name,
        "engine": engine,
        "engine_version": engine_version or info.get("engine") or None,
        "rapid_mmm_version": __version__,
        "config_sha256": config_hash(config),
        "data_fingerprint": info.get("data_fingerprint"),
        "export_folder": Path(out_dir).name,
        "period": r.period,
        "outcome": r.outcome,
        "currency": r.currency,
        "uncertainty_kind": r.uncertainty_kind,
        "ci_level": r.ci_level,
        "health": {"verdict": health.get("verdict"), "status": health.get("status")},
        "channels": channels,
    }
    from .export_common import calibration_tests     # a list (older exports) or a dict

    cal = info.get("calibration_experiments")
    used = calibration_used if calibration_used is not None else calibration_tests(cal).get("used")
    if used:
        rec["calibration_experiments"] = used
    if isinstance(cal, dict):
        # The registry folder the fit read, repository-relative (None: the
        # config switched the registry off). Since 2026-12-11.
        rec["calibration_registry"] = cal.get("registry")
    return rec


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:40] or "model"


def write_record(rec: dict, runs_dir: str | Path) -> Path:
    runs = Path(runs_dir)
    runs.mkdir(parents=True, exist_ok=True)
    body = json.dumps(rec, indent=2, sort_keys=False) + "\n"
    short = hashlib.sha256(body.encode("utf-8")).hexdigest()[:8]
    stamp = rec["timestamp"].replace(":", "").replace("-", "")
    path = runs / f"{stamp}_{_slug(rec['model_name'])}_{short}.json"
    write_text(path, body)
    return path


def record_run(out_dir: str | Path, *, engine: str, engine_version: str | None = None,
               config: dict | None = None, action: str = "fit",
               calibration_used: list | None = None,
               env: Mapping[str, str] | None = None) -> Path | None:
    """Append a run record for a fresh export; never fails the export.

    ``MMM_RUNS=off`` turns recording off.
    """
    env = os.environ if env is None else env
    if (env.get("MMM_RUNS") or "").lower() == "off":
        return None
    try:
        rec = build_record(out_dir, engine=engine, engine_version=engine_version,
                           config=config, action=action, calibration_used=calibration_used)
        return write_record(rec, runs_dir_for(out_dir, env))
    except Exception as e:  # history is a record, not part of the export
        import warnings
        from .errors import user_message
        warnings.warn(user_message(
            what=f"run history not recorded: {e}",
            why="the export itself is written; only its entry in the run history failed.",
            next_step=("check that the runs folder (the MMM_RUNS folder, or 'runs' beside "
                       "the export's folder) can be written to, or set MMM_RUNS=off to "
                       "stop recording.")),
            stacklevel=2)
        return None


# ------------------------------------------------------------------ reading

def load_runs(runs_dir: str | Path) -> list[dict]:
    runs = Path(runs_dir)
    if not runs.is_dir():
        return []
    out = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(runs.glob("*.json"))]
    return sorted(out, key=lambda r: (r["timestamp"], r.get("model_name", "")))


def _outside(v: float, ci: list | None) -> bool:
    return bool(ci) and (v < ci[0] or v > ci[1])


def _definition(channel_row: dict) -> str:
    """The ROI definition a recorded channel used, as a reader would say it.
    Records before v0.9 have none: they stored each channel's own effect."""
    d = channel_row.get("roi_definition")
    return {"switch_off": "switch-off", None: "own-effect"}.get(d, d)


def drift(prev: dict, cur: dict, metric: str) -> dict | None:
    """How a channel's estimate moved between two runs, flagged when either
    run's point estimate lies outside the other run's interval."""
    a, b = prev.get(metric), cur.get(metric)
    if a is None or b is None:
        return None
    ca, cb = prev.get(f"{metric}_ci"), cur.get(f"{metric}_ci")
    flagged = _outside(b, ca) or _outside(a, cb)
    out = {"from": a, "to": b, "change": round(b - a, 6), "flagged": flagged}
    if flagged:
        out["reason"] = (f"{metric} moved from {a:.2f} to {b:.2f}, outside "
                         + ("the previous run's interval" if _outside(b, ca)
                            else "the new run's interval") + ".")
    return out


def run_history(runs_dir: str | Path, channel: str | None = None,
                model: str | None = None) -> dict:
    """Every recorded run, oldest first, grouped by model, with drift flags.

    Consecutive runs of the same model name are compared channel by channel;
    a move is flagged when a point estimate falls outside the other run's
    interval. Runs on different data (fingerprints differ) are compared too,
    but marked, since a data change is a reason for estimates to move.
    """
    runs = load_runs(runs_dir)
    # A name no run holds is refused (v0.12): it used to come back as "no
    # estimate moved" (a channel) or "no runs recorded yet" (a model).
    if model and runs:
        known = sorted({str(r.get("model_name")) for r in runs if r.get("model_name")})
        if model not in known:
            raise UserKeyError(
                what=f"no recorded run is of a model called {model!r}.",
                why="runs are filed under the model_name in each export.",
                next_step=f"use one of: {', '.join(known) or 'none recorded'}; or leave model out for every run.")
        runs = [r for r in runs if r.get("model_name") == model]
    if channel and runs:
        known = sorted({c for r in runs for c in r.get("channels") or {}})
        if channel not in known:
            raise UserKeyError(
                what=f"no recorded run{f' of {model}' if model else ''} has a channel called {channel!r}.",
                why="nothing can be said about how its estimate moved.",
                next_step=f"use one of: {', '.join(known) or 'none recorded'}; or leave channel out for all of them.")
    by_model: dict[str, list[dict]] = {}
    for r in runs:
        by_model.setdefault(r.get("model_name", "?"), []).append(r)
    models, flags, definition_changes = {}, [], []
    for name, rs in by_model.items():
        rows = []
        for i, r in enumerate(rs):
            chans = r["channels"] if channel is None else {
                k: v for k, v in r["channels"].items() if k == channel}
            row = {"timestamp": r["timestamp"], "action": r.get("action"),
                   "engine": r.get("engine"), "engine_version": r.get("engine_version"),
                   "config_sha256": (r.get("config_sha256") or "")[:12] or None,
                   "data_sha256": ((r.get("data_fingerprint") or {}).get("sha256") or "")[:12] or None,
                   "health": (r.get("health") or {}).get("verdict"),
                   "channels": chans}
            if r.get("calibration_experiments"):
                row["calibration_experiments"] = r["calibration_experiments"]
            if i > 0:
                prev = rs[i - 1]
                moves = {}
                for ch, cur in chans.items():
                    p = prev["channels"].get(ch)
                    if not p:
                        continue
                    old, new = (_definition(p), _definition(cur))
                    if old != new:
                        # A definition change is not drift: say so instead.
                        note = f"definition changed: {old} → {new}"
                        moves[ch] = {"roi_definition_changed": [old, new], "note": note}
                        definition_changes.append({"model": name, "channel": ch,
                                                   "timestamp": r["timestamp"],
                                                   "from": old, "to": new, "note": note})
                        continue
                    m = {k: d for k in ("roi", "mroi") if (d := drift(p, cur, k))}
                    if m:
                        moves[ch] = m
                        for k, d in m.items():
                            if d["flagged"]:
                                flags.append({"model": name, "channel": ch, "metric": k,
                                              "timestamp": r["timestamp"], **d})
                row["changes_since_previous"] = moves
                pf = (prev.get("data_fingerprint") or {}).get("sha256")
                cf = (r.get("data_fingerprint") or {}).get("sha256")
                if pf and cf and pf != cf:
                    row["data_changed"] = True
                if prev.get("config_sha256") != r.get("config_sha256"):
                    row["config_changed"] = True
            rows.append(row)
        models[name] = rows
    if not runs:
        summary = "No runs recorded yet: every fit or export adds one."
    elif flags:
        summary = (f"{len(flags)} estimate(s) moved further than their intervals between "
                   "consecutive runs: " + "; ".join(
                       f"{f['model']} {f['channel']} {f['metric']} {f['from']:.2f} -> {f['to']:.2f}"
                       for f in flags[:6]) + (" ..." if len(flags) > 6 else "") + ".")
    else:
        summary = (f"{len(runs)} run(s) recorded; no estimate moved further than its "
                   "interval between consecutive runs.")
    if definition_changes:
        models_changed = sorted({d["model"] for d in definition_changes})
        summary += (" ROI definition changed between runs of " + ", ".join(models_changed)
                    + " (" + definition_changes[0]["note"] + "): those moves are not "
                    "compared as drift.")
    return {"runs": len(runs), "models": models, "flags": flags,
            "definition_changes": definition_changes, "summary": summary}
