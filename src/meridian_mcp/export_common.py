"""Engine-neutral pieces of the exporters: config parsing that needs no
modelling library, and the writer for the files the server reads."""

from __future__ import annotations

import csv
import datetime
import json
import math
from pathlib import Path

DEFAULT_MULTIPLIERS = (0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 1.75, 2.0, 2.5, 3.0)
MROI_MULTIPLIER = 1.01


def _parse_date(value, what: str) -> str:
    try:
        return datetime.date.fromisoformat(str(value)).isoformat()
    except ValueError:
        raise ValueError(f"{what} must be a date in YYYY-MM-DD format, got {value!r}") from None


def parse_holdout(cfg: dict | None) -> dict | None:
    """Validate the fit config's ``holdout`` block.

    Either ``{"dates": [[start, end], ...]}`` to hold out the same weeks in
    every geo, or ``{"random_ratio": 0.1, "seed": 0}`` to hold out a random
    share of observations. Returns a normalised copy, or None.
    """
    if not cfg:
        return None
    if "dates" in cfg and "random_ratio" in cfg:
        raise ValueError("holdout: use either 'dates' or 'random_ratio', not both")
    if "dates" in cfg:
        ranges = cfg["dates"]
        if not isinstance(ranges, list) or not ranges:
            raise ValueError("holdout.dates must be a non-empty list of [start, end] pairs")
        out = []
        for r in ranges:
            if not isinstance(r, (list, tuple)) or len(r) != 2:
                raise ValueError(f"holdout.dates entries must be [start, end], got {r!r}")
            start = _parse_date(r[0], "holdout start date")
            end = _parse_date(r[1], "holdout end date")
            if start > end:
                raise ValueError(f"holdout range {start} to {end} ends before it starts")
            out.append([start, end])
        return {"dates": out}
    if "random_ratio" in cfg:
        ratio = float(cfg["random_ratio"])
        if not 0 < ratio < 1:
            raise ValueError(f"holdout.random_ratio must be between 0 and 1, got {ratio}")
        seed = cfg.get("seed")
        return {"random_ratio": ratio, "seed": None if seed is None else int(seed)}
    raise ValueError("holdout needs 'dates' or 'random_ratio'")


def _num(v) -> float | None:
    """Plain float for JSON, with NaN/inf as None."""
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None



def write_export(export: dict, out_dir: str | Path,
                 interactions: str | Path | None = None) -> Path:
    """Write the files the MCP server reads into ``out_dir``."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "model_info.json").write_text(
        json.dumps(export["model_info"], indent=2) + "\n", encoding="utf-8")
    _write_rows(out / "channel_summary.csv",
                ["channel", "spend", "incremental_outcome", "roi", "mroi"],
                export["channel_summary"])
    _write_rows(out / "response_curves.csv",
                ["channel", "spend", "incremental_outcome"],
                export["response_curves"])
    if export.get("response_curve_draws"):
        _write_rows(out / "response_curve_draws.csv",
                    ["channel", "draw", "spend", "incremental_outcome"],
                    export["response_curve_draws"])
    if interactions:
        # Meridian and PyMC-Marketing are additive and don't estimate
        # interactions; a lift file from elsewhere (an experiment, another
        # model) is copied in.
        (out / "interactions.csv").write_text(
            Path(interactions).read_text(encoding="utf-8"), encoding="utf-8")
        _adjust_baseline_for_interactions(out)
    return out


def _adjust_baseline_for_interactions(out: Path) -> None:
    info_path = out / "model_info.json"
    info = json.loads(info_path.read_text(encoding="utf-8"))
    with (out / "interactions.csv").open(newline="", encoding="utf-8") as f:
        lift = sum(float(r["lift"]) for r in csv.DictReader(f))
    info["baseline_outcome"] = info["baseline_outcome"] - lift
    info.setdefault("notes", {})["interactions"] = (
        "Interaction lift supplied separately; not estimated by the model. "
        "Baseline reduced by the same amount so totals still add up.")
    info_path.write_text(json.dumps(info, indent=2) + "\n", encoding="utf-8")


def _write_rows(path: Path, header: list[str], rows: list[dict]) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(header)
        for r in rows:
            w.writerow([_fmt(r[h]) for h in header])


def _fmt(v):
    return round(v, 4) if isinstance(v, float) else v
