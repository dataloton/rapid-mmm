"""Calibrate every engine from the experiment registry, automatically.

Each fit command calls ``pull`` before fitting. It finds the registry (the
fit config's ``experiments``: a folder, or ``false`` to switch this off;
else ``MMM_EXPERIMENTS``; else ``experiments/`` next to the export folder,
the same workspace the run history uses), keeps the tests that match the
model (its channels, its data's dates and geos, an analysed result, and
methods that didn't disagree), and adds them to the config's own
``calibration`` list in the engine's form:

- Meridian: an ROI prior per test (``roi``, ``standard_error``,
  ``total_spend`` over the test).
- PyMC-Marketing and Robyn: lift-test rows (weekly ``x``, ``delta_x``,
  ``delta_y``, ``sigma``); one per treated geo in a geo model, with sigmas
  that together carry the test's information once. With
  ``"calibration_mode": "roas"`` PyMC-Marketing instead gets each test's
  ROAS through ``add_cost_per_target_calibration``.
- hb: the same lift-test rows, plus each registered 2x2 factorial test's
  interaction as a likelihood on its synergy term (``synergy_calibration``).

Every standard error is sqrt(se^2 + tau^2): the method's own plus the
placebo check's structural spread. ``stamp`` then writes what was used
(ids, revisions, notes) into the export's ``model_info.json`` as
``calibration_experiments``. Standard library only.
"""

from __future__ import annotations

import csv
import json
import math
import os
from collections.abc import Mapping, Sequence
from pathlib import Path

from . import registry


def registry_folder(config: Mapping, config_dir: Path, out_dir: Path,
                    env: Mapping[str, str] | None = None) -> Path | None:
    setting = config.get("experiments", "auto")
    if setting is False or setting == "off":
        return None
    if isinstance(setting, str) and setting != "auto":
        p = Path(setting)
        return p if p.is_absolute() else Path(config_dir) / p
    env = os.environ if env is None else env
    return registry.registry_dir(env, workspace=Path(out_dir).resolve().parent)


def data_extent(csv_path: Path, date_column: str, geo_column: str | None
                ) -> tuple[tuple[str, str], list[str] | None]:
    """The first and last date in the data, and its geos (None if national)."""
    lo = hi = None
    geos: set[str] = set()
    with open(csv_path, newline="", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            d = r[date_column].strip()[:10]
            lo = d if lo is None or d < lo else lo
            hi = d if hi is None or d > hi else hi
            if geo_column:
                geos.add(r[geo_column].strip())
    if lo is None:
        raise ValueError(f"{csv_path} has no rows")
    return (lo, hi), (sorted(geos) if geo_column else None)


def roas_rows(r: dict, geos: Sequence[str] | None) -> list[dict]:
    """PyMC-Marketing cost-per-target rows (as ROAS) for a one-channel test.

    The test's ROAS is its total lift over the spend it changed. A geo
    model gets one row per treated geo, each with sigma * sqrt(k) for k
    rows, so together they carry the test's information once.
    """
    est = r["lift"]
    x, dx = registry._treated_spend(r, r["channel"])
    change = sum(dx.values()) * int(r["weeks"])
    roas = float(est["estimate"]) / change
    sigma = registry.calibration_se(est) / abs(change)
    base = {"channel": r["channel"], "roas": roas, "experiment": r["id"],
            "revision": r["revision"], "start_date": r["start_date"], "end_date": r["end_date"]}
    if geos is None:
        return [{**base, "sigma": sigma}]
    treated = [g for g, v in dx.items() if v != 0]
    k = len(treated)
    return [{**base, "geo": g, "sigma": sigma * math.sqrt(k)} for g in treated]


def pull(engine: str, config: dict, *, config_dir: Path, out_dir: Path, channels: Sequence[str],
         period: tuple[str, str] | None, geos: Sequence[str] | None,
         env: Mapping[str, str] | None = None) -> tuple[dict, dict]:
    """The config with the registry's matching tests added, and a record of them."""
    folder = registry_folder(config, config_dir, out_dir, env)
    record = {"registry": str(folder) if folder else None, "used": [], "notes": []}
    if folder is None:
        record["notes"].append("Registry calibration is switched off in the fit config.")
        return config, record
    records = registry.load_all(folder)
    if not records:
        return config, record
    cal = registry.calibration_for(engine, records, list(channels), period,
                                   list(geos) if geos else None)
    out = dict(config)
    given = list(config.get("calibration") or [])
    already = {t.get("experiment") for t in given if isinstance(t, dict)}
    mode = config.get("calibration_mode", "lift")
    if engine == "pymc" and mode == "roas":
        found, _ = registry.matching(records, list(channels), period, list(geos) if geos else None)
        roas = []
        for r in found:
            if r["design_type"] != "factorial" and r["id"] not in already:
                roas += roas_rows(r, geos)
        out["roas_calibration"] = list(config.get("roas_calibration") or []) + roas
    else:
        out["calibration"] = given + [t for t in cal["tests"] if t.get("experiment") not in already]
    if cal["synergy"]:
        out["synergy_calibration"] = list(config.get("synergy_calibration") or []) + cal["synergy"]
    record["used"] = cal["used"]
    record["notes"] = cal["notes"]
    record["mode"] = mode if engine == "pymc" else "lift" if engine != "meridian" else "roi_prior"
    return out, record


def pull_for_fit(engine: str, config: dict, config_path: Path, out_dir: Path,
                 env: Mapping[str, str] | None = None) -> tuple[dict, dict]:
    """``pull`` with the channels, dates and geos read from the config's data."""
    base = Path(config_path).parent
    csv_path = Path(config["csv_path"])
    if not csv_path.is_absolute() and engine == "hb":
        csv_path = base / csv_path  # hb reads paths relative to its config; the others, as given
    if engine == "meridian":
        cols = config.get("coord_to_columns") or {}
        date_col, geo_col = cols.get("time", "time"), cols.get("geo")
        channels = sorted(set((config.get("media_spend_to_channel") or {}).values())
                          | set((config.get("rf_spend_to_channel") or {}).values()))
    elif engine == "hb":
        date_col, geo_col = config["date_column"], config.get("geo_column")
        channels = sorted(set((config.get("channel_columns") or {}).values())
                          | {p[0] for p in ((config.get("creatives") or {})
                                            .get("spend_columns") or {}).values()})
    else:
        date_col, geo_col = config.get("date_column", "date"), config.get("geo_column")
        channels = sorted(set((config.get("channel_columns") or {}).values()))
    if engine == "robyn":
        geo_col = None  # Robyn fits the national series
    try:
        period, geos = data_extent(csv_path, date_col, geo_col)
    except (OSError, KeyError) as e:
        raise ValueError(f"can't read {csv_path} to match registry tests: {e}") from None
    return pull(engine, config, config_dir=base, out_dir=out_dir, channels=channels,
                period=period, geos=geos if geo_col else None, env=env)


def stamp(out_dir: str | Path, record: Mapping) -> None:
    """Write the registry calibration record into the export's model_info.json."""
    p = Path(out_dir) / "model_info.json"
    if not p.exists():
        return
    info = json.loads(p.read_text(encoding="utf-8"))
    info["calibration_experiments"] = dict(record)
    p.write_text(json.dumps(info, indent=2) + "\n", encoding="utf-8", newline="\n")


def describe(record: Mapping) -> str:
    used = record.get("used") or []
    if not used:
        return "No registered experiments matched this model."
    ids = ", ".join(f"{u['id']} (rev {u['revision']})" for u in used)
    return f"Calibrated with {len(used)} registered experiment(s): {ids}."
