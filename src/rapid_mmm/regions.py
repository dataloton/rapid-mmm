"""Region names are text, and every reader of a data file sees the same ones.

pandas reads ``NA``, ``N/A``, ``null``, ``nan`` and ``None`` as empty cells,
and ``01`` as the number 1. Python's ``csv`` module keeps the text. So a
region coded NA (North America, Namibia) was there for hb and Robyn and
blank for PyMC-Marketing, Meridian, the data check and the report
(issue 109). In a PyMC-Marketing fit it was worse than a missing region:
xarray gives a blank region the last region's place, so NA's rows
overwrote that region's, and two regions were wrong with no message.

- ``read_frame`` reads a CSV with pandas and keeps the region column's text.
- ``check`` refuses a truly empty region, with its row.
- ``check_config`` stops a fit whose config names a region the file doesn't
  have, with the file's own spelling when only that differs.
- ``check_fitted`` stops an export whose model holds other regions than the
  data file.
- ``with_check`` fails the health of an export already made with the fault.

Standard library only at import (pandas inside ``read_frame``), so the
server stays light.
"""

from __future__ import annotations

import math
import statistics
from collections.abc import Iterable, Mapping
from pathlib import Path

from .errors import UserValueError

CHECK = "Regions"
# What pandas' read_csv takes as an empty cell, but for the empty cell itself.
READ_AS_EMPTY = frozenset((
    "#N/A", "#N/A N/A", "#NA", "-1.#IND", "-1.#QNAN", "-NaN", "-nan", "1.#IND", "1.#QNAN",
    "<NA>", "N/A", "NA", "NULL", "NaN", "None", "n/a", "nan", "null"))
# The engines whose data went through pandas and xarray.
AFFECTED = ("PyMC-Marketing", "Google Meridian")


def check(path: str | Path, column: str, values: Iterable[object], first_row: int = 2) -> None:
    """Refuse at the first empty region. ``first_row``: the first value's row,
    counting the header as row 1."""
    for row, value in enumerate(values, start=first_row):
        if not str("" if value is None else value).strip():
            raise UserValueError(
                code="region", values={"column": column, "row": row},
                what=f"{path}: the {column} column has an empty region (row {row}, counting the header as row 1).",
                why="each row's spend and outcome belong to a region, and a row with no region belongs to none.",
                next_step=(f"write the region's name in {column}, or remove the row if it isn't a region's "
                           "(a total, for example), then run this again."))


def column(config: Mapping) -> str | None:
    """The region column of any engine's fit config. Meridian takes a column
    called ``geo`` when its config names none; the file may not have it."""
    if "coord_to_columns" in config:
        return config.get("geo_column") or (config["coord_to_columns"] or {}).get("geo") or "geo"
    return config.get("geo_column")


def read_frame(source, column: str | None, *, name: str | Path | None = None,
               parse_dates: Iterable[str] = (), allow_empty: bool = False):
    """``pandas.read_csv`` with the region ``column`` kept as the text in the
    file; every other column is read as before. ``name``: what a refusal
    calls the file, when ``source`` isn't its path. ``allow_empty``: for a
    table whose rows needn't belong to a region."""
    import pandas as pd

    frame = pd.read_csv(source, parse_dates=list(parse_dates))
    if not column or column not in frame.columns:
        return frame
    # The region column again, on its own, as text with nothing read as empty.
    # (A converter isn't enough: pandas 3 blanks NA in what it returns.)
    if hasattr(source, "seek"):
        source.seek(0)
    text = pd.read_csv(source, usecols=[column], dtype=str, keep_default_na=False)[column]
    if not allow_empty:
        check(name if name is not None else source, column, text)
    frame[column] = text
    return frame


def in_file(path: str | Path, column: str) -> list[str]:
    """The regions a CSV names, as text, sorted."""
    from . import data_file         # which reads this module
    return sorted({r[column] for r in data_file.records(path) if r.get(column)})


def flat_for_meridian(rows: Iterable[Mapping], region: str, date: str, controls: Iterable[str],
                      media: Iterable[str], population: str | None) -> list[str]:
    """The controls and channels that Meridian sees as the same in every region,
    week by week, such as a national promotion. As in Meridian, a control is
    measured by its own spread and a channel by its median spend per person in
    the weeks that have any, and a week counts as the same below 1e-4 of that. A
    region's population is the average of its rows. Where one has none, no
    channel is listed, since Meridian can't scale its spend. A cell that isn't a
    number is left to the data check. A column that never changes isn't listed:
    fewer knots don't help it. A channel is named "tv_spend per person" where
    the populations differ, since its spend does too. Empty with one region."""
    rows = list(rows)
    if len({r.get(region) for r in rows}) < 2:
        return []

    def number(text: object) -> float | None:
        try:
            value = float(str(text))
        except ValueError:
            return None
        return value if math.isfinite(value) else None

    counted: dict[str, list[float]] = {r[region]: [] for r in rows}
    for r in rows:
        size = number(r.get(population)) if population else 1.0
        if size is not None:
            counted[r[region]].append(size)
    people = {name: statistics.fmean(sizes) if sizes else 0.0 for name, sizes in counted.items()}
    found = []
    for columns, spend in ((controls, False), (media if min(people.values()) > 0 else (), True)):
        for c in columns:
            weeks: dict[str, list[float]] = {}
            for r in rows:
                value = number(r.get(c))
                if value is not None:
                    weeks.setdefault(r[date], []).append(value / people[r[region]] if spend else value)
            every = [v for week in weeks.values() for v in week]
            if len(set(every)) < 2:
                continue
            scale = statistics.median([v for v in every if v]) if spend else statistics.pstdev(every)
            if all(statistics.pstdev(week) < 1e-4 * abs(scale) for week in weeks.values()):
                found.append(f"{c} per person" if spend and len(set(people.values())) > 1 else c)
    return found


def _key(region: object) -> str:
    """One spelling for a region code read as text ("01") and, before this
    module, as a number (1)."""
    text = str(region).strip()
    if text.isascii() and text.replace(".", "", 1).isdigit():
        return repr(float(text))
    return text


def differ(fitted: Iterable[object], data: Iterable[object]) -> tuple[list[str], list[str]]:
    """(regions in the data and not in the model, the other way round)."""
    a, b = {_key(g): str(g) for g in fitted}, {_key(g): str(g) for g in data}
    return sorted(b[k] for k in b.keys() - a.keys()), sorted(a[k] for k in a.keys() - b.keys())


def unknown_words(unknown: Iterable[object], known: Iterable[object]) -> str:
    """Names the data doesn't have, each with the data's own spelling when
    only the zeros, the case or the spaces differ: "1" (the file spells it
    "01")."""
    known, said = [str(k) for k in known], []
    for name in unknown:
        near = [k for k in known if _key(k).casefold() == _key(name).casefold()]
        said.append(f'"{name}"' + (f' (the file spells it "{near[0]}")' if near else ""))
    return ", ".join(said)


def _named(config: Mapping, regional: bool) -> Iterable[tuple[str, list[str]]]:
    """(field, regions it names) for each field of a fit config that names
    regions. Entries of the wrong shape are left to the field's own checks.
    On national data an in-model or 2x2 test may name regions: its changes
    are added up, or its own check refuses it."""
    for key in ("exclude_geo_weeks", "event_geo_weeks"):
        entries = config.get(key)
        yield key, [str(e[0]) for e in entries if isinstance(e, (list, tuple)) and len(e) == 2] \
            if isinstance(entries, (list, tuple)) else []
    fields = {"calibration": "geo", "roas_calibration": "geo"}
    if regional:
        fields |= {"synergy_calibration": "geos", "experiment_calibration": "delta_x"}
    for key, inner in fields.items():
        entries = config.get(key)
        for i, entry in enumerate(entries if isinstance(entries, (list, tuple)) else []):
            value = entry.get(inner) if isinstance(entry, Mapping) else None
            if value not in (None, ""):
                names = value if isinstance(value, (list, tuple, Mapping)) else [value]
                yield f"{key}[{i}].{inner}", [str(v) for v in names]


def not_in_data(config: Mapping, known: Iterable[object], own: Iterable[str] = ()) -> dict[str, str]:
    """{field: the regions it names that the data file doesn't have, in
    words} for a fit config. ``known`` and ``own`` as in ``check_config``."""
    known = sorted({str(k) for k in known})
    return {field: unknown_words(unknown, known) for field, names in _named(config, bool(known))
            if (unknown := sorted(set(names) - set(known) - set(own)))}


def check_config(config: Mapping, path: str | Path, known: Iterable[object], own: Iterable[str] = ()) -> None:
    """Stop when a fit config names a region the data file doesn't have, in
    any field and for every engine, whether or not the engine reads that
    field. ``known``: the file's regions, none for national data. ``own``:
    the engine's own name for data with one region or none, accepted too."""
    known = sorted({str(k) for k in known})
    for field, unknown in not_in_data(config, known, own).items():
        raise UserValueError(
            what=f"{field} names a region not in the data ({path}): {unknown}.",
            why=(f"the data's regions are {', '.join(known)}." if known else
                 "the config reads this file as national data, with no region column."),
            next_step=(f"spell the region in {field} exactly as the file does, zeros and capitals included, "
                       "or remove it." if known else
                       f"remove the region from {field} (for a test from the registry, set \"experiments\" to "
                       "false), or name the file's region column in the config."))


def of_models(results: Iterable) -> set[str]:
    """The regions loaded exports (MMMResults) name: those with their own
    results, and those in the record of regional spend."""
    return {g for r in results for g in (*r.geos, *r.data_regions)}


def check_labels(labels: Mapping | None, known: Iterable[object]) -> None:
    """Stop when a run file's ``region_labels`` name a region the run
    doesn't have: the label would never be shown. Nothing to check when the
    run has no regional results."""
    known = sorted({str(k) for k in known})
    unknown = sorted(set(labels or {}) - set(known))
    if known and unknown:
        raise UserValueError(
            what=f"region_labels names a region that isn't in the run's data: {unknown_words(unknown, known)}.",
            why=f"its label would never be shown. The regions are {', '.join(known)}.",
            next_step="spell the region in region_labels exactly as the data file does, or remove it.")


def check_fitted(fitted: Iterable[object], path: str | Path, column: str | None) -> None:
    """Stop before an export is written when the model's regions aren't the
    data file's: a refit is the only cure, since the rows went into the fit
    wrong. Nothing to check on national data, or on one region, which
    Meridian renames national_geo and no other region can replace."""
    data = in_file(path, column) if column else []
    missing, extra = differ(fitted, data)
    if len(data) > 1 and (missing or extra):
        said = [f"the data has {', '.join(missing)} and the model doesn't"] if missing else []
        said += [f"the model has {', '.join(extra)} and the data doesn't"] if extra else []
        raise UserValueError(
            what=f"the model's regions aren't the regions in {path}: {'; '.join(said)}.",
            why=("its totals and returns would be wrong. Before 0.12.3, a region coded NA, N/A, null or None was "
                 "read as empty, and its rows could replace another region's."),
            next_step="refit the model on this file with this version, or name the data file it was fitted on.")


def failed(health: Mapping | None) -> bool:
    """Whether ``with_check`` failed this health block."""
    return any(c.get("name") == CHECK and c.get("status") == "FAIL" for c in (health or {}).get("checks") or [])


def unchecked_note(fitted: Iterable[object]) -> str:
    """What a re-export without the fit's config says about a regional model."""
    if len(list(fitted)) < 2:
        return ""
    return ("Note: the model's regions weren't checked against its data; pass --config to check them "
            "(before 0.12.3, a region coded NA was read as empty).")


def with_check(info: Mapping) -> dict:
    """An export's health block, failed when its model can't have held every
    region in the data. The export says so itself: ``spend_range_geo`` is read
    from the file with ``csv`` and names them all. ``regions`` (from 0.12.3)
    are the model's own; without them, a PyMC-Marketing or Meridian export
    whose data names a region pandas reads as empty has the fault. An export
    with no ``spend_range_geo`` can't be checked."""
    health = dict(info.get("health") or {})
    data = list(info.get("spend_range_geo") or {})
    if len(data) < 2:           # as in check_fitted
        return health
    if info.get("regions"):     # one only the model has can be a region seen only in the holdout weeks
        bad = differ(info["regions"], data)[0]
    elif str(info.get("engine") or "").startswith(AFFECTED):
        bad = sorted(set(data) & READ_AS_EMPTY)
    else:
        bad = []
    if not bad:
        return health
    message = (f"The model is missing a region that is in its data ({', '.join(bad)}). Before version 0.12.3, a "
               "region coded NA, N/A, null or None was read as a blank cell, so its rows were left out or replaced "
               "another region's. The totals and returns are wrong: refit the model with 0.12.3 or later.")
    checks = [c for c in health.get("checks") or [] if c.get("name") != CHECK]
    # Without the engine's kept status, so the shared standard starts from FAIL.
    for key in ("engine_status", "engine_summary", "status_standard"):
        health.pop(key, None)
    return {**health, "status": "FAIL", "summary": f"Failed: {message}",
            "checks": [*checks, {"name": CHECK, "status": "FAIL", "channels": [], "message": message}]}
