"""The experiment registry: one JSON file per test, in a folder kept in git.

Standard library only, so the server can read it. A registered test is the
single source for every engine's calibration: the fit commands pull the
tests that match a model (channel, period and geos) and convert each into
that engine's form (:func:`calibration_for`).

Where the registry is, first match wins:

1. ``MMM_EXPERIMENTS``: a folder.
2. ``experiments/`` next to the models (the folder holding ``models.json``,
   or ``MMM_DATA_DIR``).

Record format (``schema_version`` 1), one file ``<id>.json``::

    {
      "schema_version": 1, "id": "c-tv-go-dark", "revision": 1,
      "registered_at": "2026-12-08T10:00:00Z",
      "design_type": "go_dark" | "scale_up" | "creative_swap" | "factorial",
      "channel": "tv",                      # one-channel designs
      "channels": ["tv", "search"],         # factorial: [A, B]
      "creatives": {"treatment": "...", "control": "..."},   # creative_swap
      "outcome": "revenue", "currency": "USD",
      "start_date": "2026-07-06", "end_date": "2026-08-24", "weeks": 8,
      "geos": {"treatment": [...], "control": [...]},
             # factorial: {"a_on_b_on": [...], "a_on_b_off": [...],
             #             "a_off_b_on": [...], "a_off_b_off": [...]}
      "spend": {"x": {"geo": weekly spend before}, "delta_x": {"geo": weekly change}},
             # factorial: {"tv": {...}, "search": {...}}
      "lift": {"estimate": total over treated geos and weeks, "se": ...,
               "ci": [lo, hi], "ci_level": 0.9, "method": "pyfixest",
               "structural_sd": tau from the placebo check (optional)},
      "interaction": {... like lift, factorial only ...},
      "analysis": {...}, "design": {...}, "reliability": {...},
      "source": "real" | "simulated", "notes": [...],
      "history": [{"revision": 1, "registered_at": ..., "record": {...}}]
    }

Sign convention: ``delta_x`` is the change the test made (negative for go
dark), and ``lift`` the outcome change it caused (negative when spend was
removed), so lift / spend change is the incremental return either way.
"""

from __future__ import annotations

import datetime
import json
import math
import os
import re
import shutil
from collections.abc import Mapping, Sequence
from pathlib import Path

from . import regions
from .errors import InternalError, UserFacingError, UserKeyError, UserValueError
from .textfiles import write_text

SCHEMA_VERSION = 1
DESIGN_TYPES = ("go_dark", "scale_up", "creative_swap", "factorial")
FACTORIAL_GROUPS = ("a_on_b_on", "a_on_b_off", "a_off_b_on", "a_off_b_off")
# Why a creative swap never calibrates: engines read a test as outcome per
# change in spend, and a swap changes none.
SWAP_REASON = ("it compares two creatives at the same spend, so it says nothing about the channel's "
               "return on spend")
_ID = re.compile(r"^[a-z0-9][a-z0-9_-]{0,79}$")
# The calibration se adds the placebo check's structural spread to the
# method's own standard error: a test is only as precise as its design lets
# it be (Bugaev & Trujillo). Without a reliability report, the method's se.


def registry_dir(env: Mapping[str, str] | None = None, workspace: Path | None = None) -> Path:
    """Where the registry is, first match wins: ``MMM_EXPERIMENTS``; for the
    bundled sample models, ``experiments/`` in rapid-mmm's user data folder
    (never inside the installed package); else ``experiments/`` next to the
    models in use."""
    env = os.environ if env is None else env
    if env.get("MMM_EXPERIMENTS"):
        return Path(env["MMM_EXPERIMENTS"])
    from .models import is_packaged_samples, workspace_dir
    if workspace is None:
        workspace = workspace_dir(env)
    if is_packaged_samples(workspace):
        from .errors import user_data_dir
        from .models import PACKAGED_SAMPLES
        # One registry per packaged sample, so records never mix: sample A
        # keeps 0.11's folder, and each business inside it (F, the default
        # from v0.12, and C) gets <its folder>/experiments beside it.
        rel = Path(workspace).resolve().relative_to(PACKAGED_SAMPLES)
        target = user_data_dir() / rel / "experiments"
        move_out_of_package(Path(workspace) / "experiments", target)
        return target
    return Path(workspace) / "experiments"


# Messages from a move attempt in this process, waiting for the boundary to
# show them: cli_guard prints them, mcp_guard puts them in the tool's result.
# Never a warning (filtered, shown once, and on stderr under MCP) and never
# printed here (stdout is the MCP protocol).
_MOVE_NOTES: list[str] = []


def take_move_notes(peek: bool = False) -> list[str]:
    """The move messages not yet shown; taken (cleared) unless `peek`."""
    notes = list(_MOVE_NOTES)
    if not peek:
        _MOVE_NOTES.clear()
    return notes


def _sha256(p: Path) -> str:
    import hashlib
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _has_files(folder: Path) -> bool:
    return folder.is_dir() and any(p.is_file() for p in folder.rglob("*"))


def _note(what: str, why: str, next_step: str, record_in: Path | None = None,
          today: str | None = None) -> str:
    """Leave the message for the boundary to show; after a move, also keep it
    as a dated note in the registry folder (``record_in``). The note is a
    .txt file, so the registry's readers (``*.json``) never take it for a test."""
    from .errors import Notice
    text = Notice(what=what, why=why, next_step=next_step)
    _MOVE_NOTES.append(text)
    if record_in is not None:
        try:
            p = record_in / f"moved-from-package-{today}.txt"
            n = 2
            while p.exists():
                p = record_in / f"moved-from-package-{today}-{n}.txt"
                n += 1
            write_text(p, text + "\n")
        except OSError:
            pass                           # the message itself still reaches the user
    return text


def move_out_of_package(old: Path, new: Path, today: str | None = None) -> Path | None:
    """Once: move the registry an earlier version wrote inside the installed
    package to the user's folder. Returns where it went, or None.

    - The records are copied, every file's sha256 checked against the
      original, and only then is the original taken out of the package. A
      mismatch stops the move with the original left in place.
    - An existing registry in the user's folder is never overwritten or
      merged: the package's copy goes beside it under a dated name, and the
      message names both folders.
    - Any failure (a permission error, a file locked on Windows) leaves the
      original where it was, says so with the folder, and the next run tries
      again. Nothing raises.
    """
    if not _has_files(old):
        return None
    today = today or datetime.date.today().isoformat()
    dest = new
    if _has_files(new):
        dest = new.parent / f"experiments-from-package-{today}"
        n = 2
        while dest.exists():
            dest = new.parent / f"experiments-from-package-{today}-{n}"
            n += 1
    staging = dest.parent / f".{dest.name}.partial"
    leaving = old.parent / f"{old.name}.moving-out"
    if leaving.exists():                   # an earlier run's leftover, already copied out
        shutil.rmtree(leaving, ignore_errors=True)
        n = 2
        while leaving.exists():
            leaving = old.parent / f"{old.name}.moving-out-{n}"
            n += 1
    why = "rapid-mmm no longer writes inside its own package, which an upgrade would erase."
    retry = (f"nothing is lost: the records are still in {old}. rapid-mmm tries again next time; "
             f"if it keeps failing, copy that folder to {new} yourself.")
    try:
        files = [p for p in old.rglob("*") if p.is_file()]
        before = {p.relative_to(old).as_posix(): _sha256(p) for p in files}
        if staging.exists():
            shutil.rmtree(staging)         # our own leftover from an interrupted run
        for rel in before:
            (staging / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(old / rel, staging / rel)
        after = {rel: _sha256(staging / rel) for rel in before}
        if after != before:
            shutil.rmtree(staging, ignore_errors=True)
            bad = sorted(r for r in before if after.get(r) != before[r])
            _note(f"the registry inside the installed package ({old}) was not moved: the copy of "
                  f"{', '.join(bad[:3])} didn't match the original.",
                  why, retry)
            return None
        os.replace(old, leaving)           # one step: the package's registry is out of the way
        try:
            os.replace(staging, dest)
        except OSError:
            os.replace(leaving, old)       # put the original back
            raise
    except OSError as exc:
        shutil.rmtree(staging, ignore_errors=True)
        _note(f"the registry inside the installed package ({old}) couldn't be moved to {dest} "
              f"({type(exc).__name__}: {exc.strerror or exc}).", why, retry)
        return None
    shutil.rmtree(leaving, ignore_errors=True)
    if dest == new:
        _note(f"moved {len(before)} registry file(s) from inside the installed package ({old}) "
              f"to {new}; every file's checksum matches the original.",
              why, f"nothing to do: the registry is now {new}.", record_in=new, today=today)
    else:
        _note(f"found a registry inside the installed package ({old}) and another already in "
              f"{new}; the package's copy ({len(before)} file(s), checksums matching) was kept "
              f"beside it in {dest}, not merged.",
              why, (f"your registry is still {new}. Look through {dest} and copy any test you want "
                    f"to keep into {new}, then delete {dest}."), record_in=new, today=today)
    return dest


def _now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _date(v, what: str) -> str:
    try:
        return datetime.date.fromisoformat(str(v)).isoformat()
    except ValueError:
        raise UserValueError(
            what=f"{what} must be a date in YYYY-MM-DD format, got {v!r}.",
            why="the registry stores test dates as ISO dates.",
            next_step=f"write {what} as YYYY-MM-DD, e.g. 2026-07-06.") from None


def _finite(v, what: str) -> float:
    try:
        f = float(v)
    except (TypeError, ValueError):
        raise UserValueError(
            what=f"{what} must be a number, got {v!r}.",
            why="the registry needs numbers for estimates, standard errors and spend.",
            next_step=f"give {what} as a plain number (no currency signs or text).") from None
    if not math.isfinite(f):
        raise UserValueError(
            what=f"{what} must be finite, got {v!r}.",
            why="an infinite or missing (NaN) number can't be used in a calibration.",
            next_step=f"give {what} as an ordinary number.")
    return f


def _check_estimate(e: dict, what: str) -> None:
    if not isinstance(e, dict):
        raise UserValueError(
            what=f"{what} must be an object with estimate and se.",
            why="a test's result is read as its estimate and its standard error.",
            next_step=f'write {what} as {{"estimate": <number>, "se": <number above 0>}}.')
    _finite(e.get("estimate"), f"{what}.estimate")
    if _finite(e.get("se"), f"{what}.se") <= 0:
        raise UserValueError(
            what=f"{what}.se must be positive, got {e.get('se')!r}.",
            why="a standard error of zero or less would claim a test result with no uncertainty.",
            next_step=f"give {what}.se as the readout's standard error, a number above 0.")
    if e.get("structural_sd") is not None and _finite(e["structural_sd"], f"{what}.structural_sd") < 0:
        raise UserValueError(
            what=f"{what}.structural_sd must be >= 0, got {e['structural_sd']!r}.",
            why="it is a spread (the placebo check's), so it can't be negative.",
            next_step=f"give {what}.structural_sd as 0 or more, or leave it out.")


def _check_spend(s: dict, geos: set[str], what: str, unchanged_ok: bool = False) -> None:
    """``unchanged_ok``: a creative swap moves spend without changing it."""
    if not isinstance(s, dict) or "x" not in s or "delta_x" not in s:
        raise UserValueError(
            what=f"{what} needs x and delta_x, each mapping geo to weekly spend.",
            why="a test is converted to a return per unit of spend, so the record needs the spend "
                "before the test (x) and the change the test made (delta_x).",
            next_step=f'write {what} as {{"x": {{"<geo>": <weekly spend>}}, '
                      f'"delta_x": {{"<geo>": <weekly change>}}}}.')
    for key in ("x", "delta_x"):
        if not isinstance(s[key], dict) or not s[key]:
            raise UserValueError(
                what=f"{what}.{key} must map each treated geo to weekly spend.",
                why=f"{what}.{key} is empty or isn't a geo-to-spend map.",
                next_step=f'write {what}.{key} as {{"<geo>": <weekly spend>, ...}} for every treated geo.')
        for g, v in s[key].items():
            _finite(v, f"{what}.{key}[{g}]")
        extra = set(s[key]) - geos
        if extra:
            raise UserValueError(
                what=f"{what}.{key} names geos that aren't in the test: {', '.join(sorted(extra))}.",
                why="spend is recorded only for the geos whose spend the test changed.",
                next_step=f"remove those geos from {what}.{key}, or add them to the test's geos if they "
                          "were part of it.")
    if not unchanged_ok and all(float(v) == 0 for v in s["delta_x"].values()):
        raise UserValueError(
            what=f"{what}.delta_x is zero everywhere: the test changed no spend.",
            why="a test with no spend change has no return to measure.",
            next_step=f"give {what}.delta_x as the weekly change the test made per geo "
                      "(negative for a go-dark).")
    if any(float(v) < 0 for v in s["x"].values()):
        raise UserValueError(
            what=f"{what}.x must be >= 0.",
            why="x is the weekly spend before the test, which can't be negative.",
            next_step=f"check {what}.x: put the change in delta_x and the spend before the test in x.")
    for key in ("x", "delta_x"):
        missing = sorted(geos - set(s[key]))
        if missing:
            raise UserValueError(
                what=f"{what}.{key} leaves out treated geos: {', '.join(missing)}.",
                why="the lift covers every treated geo, so a geo missing from the spend makes the "
                    "spend change too small and the return too high.",
                next_step=f"add {', '.join(missing)} to {what}.{key}, with 0 for a geo whose "
                          + ("weekly spend before the test was zero." if key == "x" else "spend didn't change."))


def validate(rec: dict) -> dict:
    """Check a record and return a normalised copy (raises ValueError)."""
    if not isinstance(rec, dict):
        raise UserValueError(
            what="an experiment must be a JSON object.",
            why=f"the record given is a {type(rec).__name__}, not a set of named fields.",
            next_step='give the test as a JSON object, e.g. {"id": ..., "design_type": ..., ...}.')
    r = json.loads(json.dumps(rec))
    if r.get("schema_version", SCHEMA_VERSION) != SCHEMA_VERSION:
        raise UserValueError(
            what=f"schema_version {r.get('schema_version')} isn't supported "
                 f"(this version reads {SCHEMA_VERSION}).",
            why="the record was written for another version of the registry format.",
            next_step=f"set schema_version to {SCHEMA_VERSION} (or leave it out) and check the fields "
                      "against the record format in the registry docs.")
    r["schema_version"] = SCHEMA_VERSION
    if not _ID.match(str(r.get("id", ""))):
        raise UserValueError(
            what="id must be lower-case letters, digits, '-' or '_' (at most 80), "
                 f"got {r.get('id')!r}.",
            why="the id becomes the record's file name.",
            next_step="choose an id like c-tv-go-dark: start with a letter or digit, no spaces or capitals.")
    if r.get("design_type") not in DESIGN_TYPES:
        raise UserValueError(
            what=f"design_type must be one of {', '.join(DESIGN_TYPES)}; got {r.get('design_type')!r}.",
            why="each design type is calibrated in its own way.",
            next_step=f"set design_type to one of {', '.join(DESIGN_TYPES)}.")
    r["start_date"] = _date(r.get("start_date"), "start_date")
    r["end_date"] = _date(r.get("end_date"), "end_date")
    if r["end_date"] < r["start_date"]:
        raise UserValueError(
            what=f"end_date is before start_date ({r['end_date']} < {r['start_date']}).",
            why="a test window has to end after it starts.",
            next_step="check the two dates; they may be swapped.")
    if int(r.get("weeks") or 0) < 1:
        raise UserValueError(
            what=f"weeks must be a positive whole number, got {r.get('weeks')!r}.",
            why="weeks is the test's length.",
            next_step="set weeks to the number of weeks the test ran (1 or more).")
    geos = r.get("geos")
    if not isinstance(geos, dict):
        raise UserValueError(
            what="geos must map each group to a list of geos.",
            why="the registry reads which geos were treated and which were controls.",
            next_step='write geos as {"treatment": [...], "control": [...]} '
                      "(a factorial test: its four groups).")
    if r["design_type"] == "factorial":
        chans = r.get("channels")
        if not (isinstance(chans, list) and len(chans) == 2 and chans[0] != chans[1]):
            raise UserValueError(
                what=f"a factorial test needs channels: [A, B], two different channels; got {chans!r}.",
                why="a 2x2 factorial test crosses two channels.",
                next_step='set channels to the two channels tested, e.g. ["tv", "search"].')
        missing = [g for g in FACTORIAL_GROUPS if not geos.get(g)]
        if missing:
            raise UserValueError(
                what=f"a factorial test needs geos in every group; empty: {', '.join(missing)}.",
                why="each of the four on/off combinations needs geos to be measured.",
                next_step=f"list the geos for every group: {', '.join(FACTORIAL_GROUPS)}.")
        groups = FACTORIAL_GROUPS
        spend = r.get("spend") or {}
        for i, ch in enumerate(chans):
            on = set(geos[FACTORIAL_GROUPS[0]]) | set(geos["a_on_b_off" if i == 0 else "a_off_b_on"])
            _check_spend(spend.get(ch), on, f"spend.{ch}")
        if "interaction" in r:
            _check_estimate(r["interaction"], "interaction")
    else:
        if not r.get("channel"):
            raise UserValueError(
                what="channel is required.",
                why=f"a {r['design_type']} test measures one channel, and the record names none.",
                next_step="set channel to the channel the test changed, as the model names it (e.g. tv).")
        missing = [g for g in ("treatment", "control") if not geos.get(g)]
        if missing:
            raise UserValueError(
                what=f"geos needs treatment and control lists; empty: {', '.join(missing)}.",
                why="a geo test compares treated geos with control geos, so both groups need geos.",
                next_step='list the geos in both groups: {"treatment": [...], "control": [...]}.')
        groups = ("treatment", "control")
        if r["design_type"] == "creative_swap":
            c = r.get("creatives") or {}
            if not (c.get("treatment") and c.get("control")):
                raise UserValueError(
                    what="a creative_swap test needs creatives: {treatment, control}.",
                    why="a creative swap compares a new creative with the one it replaced.",
                    next_step='set creatives to {"treatment": "<new creative>", "control": "<old creative>"}.')
            if r.get("exclude_from_calibration") is None:
                r["exclude_from_calibration"] = SWAP_REASON
        _check_spend(r.get("spend"), set(geos["treatment"]), "spend",
                     unchanged_ok=r["design_type"] == "creative_swap")
    seen: set[str] = set()
    for g in groups:
        overlap = seen & set(geos[g])
        if overlap:
            raise UserValueError(
                what=f"geo(s) {', '.join(sorted(overlap))} are in more than one group.",
                why="a geo can only be treated or a control, never both.",
                next_step="remove each of those geos from all groups but one.")
        seen |= set(geos[g])
    if "lift" in r:
        _check_estimate(r["lift"], "lift")
    pp = r.get("pre_period")
    if pp is not None:
        if not isinstance(pp, dict):
            raise UserValueError(
                what="pre_period must be {start_date, end_date}: the weeks the readout compared against.",
                why=f"pre_period was given as {pp!r}.",
                next_step='write pre_period as {"start_date": "YYYY-MM-DD", "end_date": "YYYY-MM-DD"}, '
                          "or leave it out.")
        pp["start_date"] = _date(pp.get("start_date"), "pre_period.start_date")
        pp["end_date"] = _date(pp.get("end_date"), "pre_period.end_date")
        if pp["end_date"] < pp["start_date"]:
            raise UserValueError(
                what=f"pre_period ends before it starts ({pp['end_date']} < {pp['start_date']}).",
                why="a period has to end after it starts.",
                next_step="check the pre_period dates; they may be swapped.")
        if pp["end_date"] >= r["start_date"]:
            raise UserValueError(
                what=f"pre_period must end before the test starts; it ends {pp['end_date']} "
                     f"and the test starts {r['start_date']}.",
                why="the pre-period is the weeks before the test that the readout compared against.",
                next_step="set pre_period.end_date to a date before start_date.")
    if "measured_weeks" in r and int(r["measured_weeks"]) < int(r["weeks"]):
        raise UserValueError(
            what=f"measured_weeks (the readout's window) can't be shorter than weeks "
                 f"({r['measured_weeks']} < {r['weeks']}).",
            why="the readout measures the test weeks plus any cool-down weeks after them.",
            next_step="set measured_weeks to at least weeks, or leave it out.")
    ex = r.get("exclude_from_calibration")
    if ex is not None and not (isinstance(ex, str) and ex.strip()):
        raise UserValueError(
            what="exclude_from_calibration must be the reason, as text.",
            why=f"it was given as {ex!r}; the reason is shown wherever the test is left out.",
            next_step='write the reason as text, e.g. "the readout window was too short", '
                      "or leave the field out.")
    return r


# ------------------------------------------------------------- the store

def _path(folder: Path, exp_id: str) -> Path:
    if not _ID.match(exp_id):
        raise UserValueError(
            what=f"not an experiment id: {exp_id!r}.",
            why="ids are lower-case letters, digits, '-' or '_' (at most 80).",
            next_step="use list_experiments to see the registered ids.")
    return Path(folder) / f"{exp_id}.json"


def load_all(folder: str | Path) -> list[dict]:
    folder = Path(folder)
    if not folder.is_dir():
        return []
    out = []
    for p in sorted(folder.glob("*.json")):
        out.append(json.loads(p.read_text(encoding="utf-8")))
    return out


def get(folder: str | Path, exp_id: str) -> dict:
    p = _path(Path(folder), exp_id)
    if not p.exists():
        known = [r["id"] for r in load_all(folder)]
        raise UserKeyError(
            what=f"no experiment {exp_id!r} in {folder}"
                 + (f"; registered: {', '.join(known)}." if known else "."),
            why="no record with that id is in the experiment registry.",
            next_step=("check the id against the registered ones above." if known else
                       "register the test first, or set MMM_EXPERIMENTS to the folder that holds it."))
    return json.loads(p.read_text(encoding="utf-8"))


def register(folder: str | Path, record: dict, now: str | None = None) -> dict:
    """Write a test; a test already registered gets a new revision.

    Earlier revisions are kept inside the file (``history``), so a changed
    estimate stays visible and every calibration can name the revision it
    used. Registering an identical record again changes nothing.
    """
    folder = Path(folder)
    from .models import is_packaged_samples
    if is_packaged_samples(folder):
        raise UserValueError(
            what="a test can't be registered next to the bundled sample models.",
            why="The bundled sample models are read-only, and the registry is kept next to the "
                "models unless MMM_EXPERIMENTS names its folder.",
            next_step="Set MMM_DATA_DIR (or MMM_MODELS) to your own models, or "
                      "MMM_EXPERIMENTS to a folder for the registry.")
    rec = validate(record)
    for k in ("revision", "registered_at", "history"):
        rec.pop(k, None)
    p = _path(folder, rec["id"])
    history: list[dict] = []
    revision = 1
    if p.exists():
        old = json.loads(p.read_text(encoding="utf-8"))
        old_body = {k: v for k, v in old.items() if k not in ("revision", "registered_at", "history")}
        if old_body == rec:
            return old
        history = list(old.get("history") or []) + [
            {"revision": old["revision"], "registered_at": old.get("registered_at"), "record": old_body}]
        revision = int(old["revision"]) + 1
    out = {"schema_version": SCHEMA_VERSION, "id": rec["id"], "revision": revision,
           "registered_at": now or _now(),
           **{k: v for k, v in rec.items() if k not in ("schema_version", "id")}}
    if history:
        out["history"] = history
    folder.mkdir(parents=True, exist_ok=True)
    write_text(p, json.dumps(out, indent=2) + "\n")
    return out


CSV_COLUMNS = ("id", "design_type", "channel", "outcome", "currency", "start_date", "end_date", "weeks",
               "measured_weeks", "treatment_geos", "control_geos", "pre_period_start", "pre_period_end",
               "spend_x", "spend_delta_x", "lift_estimate", "lift_se", "lift_ci_low", "lift_ci_high",
               "lift_ci_level", "lift_pct", "source", "notes")


def records_from_csv(path: str | Path) -> list[dict]:
    """Read experiments.csv (templates/data/experiments.csv: one row per
    go_dark or scale_up test) into validated records ready for
    ``register``. Lists are ``a;b``, spend maps ``geo=value;geo=value``;
    blank optional cells are left out. Factorial tests and creative swaps
    need JSON records."""
    import csv

    def num(v):
        return float(v) if v not in (None, "") else None

    def geo_map(v, what):
        out = {}
        for part in filter(None, (v or "").split(";")):
            g, _, x = part.partition("=")
            if not _:
                raise UserValueError(
                    what=f"{what} must be geo=value;geo=value, got {v!r}.",
                    why=f"each part of {what} pairs a geo with its weekly spend.",
                    next_step=f"write {what} like north=1200;south=800.")
            out[g.strip()] = float(x)
        return out

    # utf-8-sig: a file saved from Excel as "CSV UTF-8" starts with a
    # byte-order mark, which plain utf-8 leaves in the first column's name.
    with open(path, newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    if rows and set(CSV_COLUMNS) - set(rows[0]):
        raise UserValueError(
            what=f"experiments.csv is missing columns: {', '.join(sorted(set(CSV_COLUMNS) - set(rows[0])))}.",
            why="the file is read by its column names.",
            next_step="start from templates/data/experiments.csv and keep every column, "
                      "leaving optional cells blank.")
    recs = []
    for i, row in enumerate(rows, start=2):
        if row["design_type"] == "factorial":
            raise UserValueError(
                what=f"row {i}: factorial tests need a JSON record (two channels, four groups).",
                why="experiments.csv has room for one channel and two geo groups only.",
                next_step="remove the row from the CSV and register the factorial test as a JSON record.")
        if row["design_type"] == "creative_swap":
            raise UserValueError(
                what=f"row {i}: a creative_swap test needs a JSON record (it names two creatives).",
                why="experiments.csv has no columns for the creatives, and a swap never calibrates a fit.",
                next_step="remove the row from the CSV and register the swap as a JSON record.")
        rec = {"id": row["id"], "design_type": row["design_type"], "channel": row["channel"],
               "start_date": row["start_date"], "end_date": row["end_date"], "weeks": int(row["weeks"]),
               "geos": {"treatment": [g for g in row["treatment_geos"].split(";") if g],
                        "control": [g for g in row["control_geos"].split(";") if g]},
               "spend": {"x": geo_map(row["spend_x"], "spend_x"),
                         "delta_x": geo_map(row["spend_delta_x"], "spend_delta_x")}}
        for k in ("outcome", "currency", "source"):
            if row.get(k):
                rec[k] = row[k]
        if row.get("measured_weeks"):
            rec["measured_weeks"] = int(row["measured_weeks"])
        if row.get("pre_period_start") or row.get("pre_period_end"):
            rec["pre_period"] = {"start_date": row["pre_period_start"], "end_date": row["pre_period_end"]}
        if row.get("lift_estimate"):
            lift = {"estimate": num(row["lift_estimate"]), "se": num(row["lift_se"])}
            if row.get("lift_ci_low") and row.get("lift_ci_high"):
                lift["ci"] = [num(row["lift_ci_low"]), num(row["lift_ci_high"])]
                lift["ci_level"] = num(row.get("lift_ci_level")) or 0.9
            if row.get("lift_pct"):
                lift["pct"] = {"estimate": num(row["lift_pct"])}
            rec["lift"] = lift
        if row.get("notes"):
            rec["notes"] = [row["notes"]]
        try:
            recs.append(validate(rec))
        except UserFacingError as e:
            raise UserValueError(what=f"row {i} ({row['id']}): {e.what}", why=e.why,
                                 next_step=e.next_step) from None
        except ValueError as e:
            raise UserValueError(
                what=f"row {i} ({row['id']}): {e}",
                why="a cell in that row can't be read.",
                next_step="fix the row in experiments.csv and try again.") from None
    return recs


def summary(rec: dict) -> dict:
    """The short form list_experiments shows."""
    row = {"id": rec["id"], "revision": rec["revision"], "design_type": rec["design_type"],
           "start_date": rec["start_date"], "end_date": rec["end_date"], "weeks": rec["weeks"],
           "source": rec.get("source", "real")}
    if rec["design_type"] == "factorial":
        row["channels"] = rec["channels"]
        row["geos"] = {g: len(rec["geos"][g]) for g in FACTORIAL_GROUPS}
    else:
        row["channel"] = rec["channel"]
        row["geos"] = {"treatment": len(rec["geos"]["treatment"]),
                       "control": len(rec["geos"]["control"])}
    for key in ("lift", "interaction"):
        if key in rec:
            e = rec[key]
            row[key] = {k: e[k] for k in ("estimate", "se", "ci", "ci_level", "method") if k in e}
    if rec.get("analysis", {}).get("verdict"):
        row["methods_verdict"] = rec["analysis"]["verdict"]
    if rec.get("reliability", {}).get("operating_characteristics"):
        oc = rec["reliability"]["operating_characteristics"]
        row["reliability"] = {k: oc[k] for k in ("false_positive_rate", "assurance") if k in oc}
    return row


def list_experiments(folder: str | Path, channel: str | None = None) -> list[dict]:
    out = []
    for rec in load_all(folder):
        chans = rec.get("channels") or [rec.get("channel")]
        if channel and channel not in chans:
            continue
        out.append(summary(rec))
    return out


# ------------------------------------------------------- calibration pull

def calibration_se(est: dict) -> float:
    """The se a calibration uses: the method's, plus structural spread."""
    se = float(est["se"])
    tau = float(est.get("structural_sd") or 0.0)
    return math.sqrt(se * se + tau * tau)


def spread_note(r: dict) -> str | None:
    """What a calibration record says about a used test whose estimate has
    no structural spread, or None when it has one (0 counts: it is recorded).

    ``calibration_se`` then uses the method's standard error alone. That
    was silent before v0.12, while every calibration is described as
    sqrt(se^2 + tau^2). The test still calibrates (my decision,
    2026-12-14): refusing it would drop every hand-registered readout.
    """
    key = "interaction" if r["design_type"] == "factorial" else "lift"
    if (r.get(key) or {}).get("structural_sd") is not None:
        return None
    return (f"experiment {r['id']} (revision {r['revision']}) records no structural spread "
            f"({key}.structural_sd, the placebo check's spread of results where there was no "
            "test), so it calibrates on its method's standard error alone and may look more "
            "precise than the test design allows. A test registered from a design with a "
            "reliability check carries it; for another, add structural_sd to the record.")


def _spend_left_out(r: dict) -> list[str]:
    """Treated geos a record gives no spend for. ``validate`` refuses such
    a record; one registered before v0.12 is read as it is, so matching
    checks again."""
    if r["design_type"] == "factorial":
        a, b = r["channels"]
        need = {a: ("a_on_b_on", "a_on_b_off"), b: ("a_on_b_on", "a_off_b_on")}
        pairs = [(r["spend"].get(c) or {}, {g for grp in groups for g in r["geos"][grp]})
                 for c, groups in need.items()]
    else:
        pairs = [(r.get("spend") or {}, set(r["geos"]["treatment"]))]
    return sorted({g for s, geos in pairs for key in ("x", "delta_x") for g in geos - set(s.get(key) or {})})


def _overlaps(start: str, end: str, period: tuple[str, str] | None) -> bool:
    if not period:
        return True
    lo, hi = period
    return start >= lo and end <= hi


def outcome_mismatch(r: Mapping, model: Mapping) -> str | None:
    """Why the test measured another outcome than ``model`` explains, or
    None: the same, or they can't be compared. Shared by calibration, the
    readout check and the grades (0.12.2); each says what the model explains."""
    from . import outcomes
    mine, theirs = r.get("outcome"), model.get("outcome")
    if outcomes.compare(mine, theirs, model.get("outcome_kind")) != "different":
        return None
    return f"measured {mine} and this model explains {theirs}"


def _currencies(r: Mapping, model: Mapping) -> tuple[str, str]:
    cur, want = (str(v or "").strip().upper() for v in (r.get("currency"), model.get("currency")))
    return cur, want


def currency_mismatch(r: Mapping, model: Mapping) -> str | None:
    """Why the test is in another currency than ``model``, or None. Only
    three-letter codes are compared: "$" names several currencies."""
    cur, want = _currencies(r, model)
    if cur and want and cur != want and all(len(c) == 3 and c.isalpha() for c in (cur, want)):
        return f"is in {cur} and this model is in {want}"
    return None


def measured_for(r: dict, model: Mapping) -> tuple[str | None, list[str]]:
    """(why a test isn't about what the model explains, or None; what
    couldn't be compared). ``model`` is ``calibrate.model_measures``:
    ``outcome``, ``outcome_kind``, ``currency`` and ``source``, each None
    where the fit config doesn't say. A plain difference leaves the test
    out; something that can't be compared is said, never passed over."""
    from . import outcomes
    unsure = []
    mine, theirs = r.get("outcome"), model.get("outcome")
    if model.get("revenue_per_kpi"):        # whatever the test measured (docs/DECISIONS.md, 2026-12-24)
        if model.get("outcome_kind") != "count":        # Meridian's default is revenue
            return ("can't calibrate this model: its config has a revenue_per_kpi column, which Meridian ignores "
                    "for a revenue KPI. Remove the column from the config"), []
        return (f"can't calibrate this model yet: it counts {theirs or 'its KPI'} and gives its ROI in revenue "
                "(revenue_per_kpi), and a test isn't converted between the two"), []
    same = outcomes.compare(mine, theirs, model.get("outcome_kind"))
    if (why := outcome_mismatch(r, model)):
        if str(mine).strip().lower() == "revenue":
            why += (" (a result registered by a tool before 0.12 says revenue whatever the data held: if "
                    "this one did measure the model's outcome, analyse it again)")
        return why, []
    if same == "same" and str(mine).strip().lower() != str(theirs).strip().lower():
        unsure.append(f"it measured {mine} and this model explains {theirs}: both are money, so check "
                      "that they count the same sales")
    if same == "unknown":
        unsure.append("can't tell whether it measured what the model explains ("
                      + (f"the test says {mine!r}" if mine else "the test names no outcome") + ", "
                      + (f"the model's outcome column is {theirs!r}" if theirs
                         else "the fit config names no outcome column") + ")")
    if (why := currency_mismatch(r, model)):
        return why, []
    cur, want = _currencies(r, model)
    if cur and want and cur != want:
        unsure.append(f"can't tell whether its currency ({cur}) is the model's ({want}); give both as "
                      "three-letter codes such as USD")
    if bool(cur) != bool(want) and outcomes.kind(mine) != "count":
        unsure.append(f"its currency ({cur}) wasn't compared, since the fit config names no currency "
                      "(add \"currency\")" if cur else
                      f"it names no currency, so it wasn't compared with the model's ({want})")
    source, data = r.get("source", "real"), model.get("source")
    if data and (source == "simulated") != (data == "simulated"):
        return (f"comes from {source} data and the fit config says its own data_source is {data}"), []
    if source == "simulated" and not data:
        unsure.append("it is a simulated test: use it only for a model of the same simulated data "
                      "(\"data_source\": \"real\" in the fit config leaves simulated tests out)")
    return None, unsure


def matching(records: list[dict], channels: list[str], period: tuple[str, str] | None = None,
             geos: list[str] | None = None,
             model: Mapping | None = None) -> tuple[list[dict], list[str]]:
    """The analysed tests a model can be calibrated with, and why others aren't.

    A test matches when its channel(s) are in the model, its weeks lie
    inside the model's data period, and (for a geo model) its geos are the
    model's. Tests without a lift estimate, whose two methods disagree,
    that only one method read, or whose readouts fail their own checks
    (``placebo_problems``, ``synthetic_control_problems``) are skipped with
    a note. With ``model`` (``calibrate.model_measures``), so is a test that
    measured another outcome, in another currency or on another kind of
    data (``measured_for``).
    """
    out, notes = [], []
    for r in records:
        chans = r.get("channels") or [r.get("channel")]
        tag = f"experiment {r['id']} (revision {r['revision']})"
        missing = [c for c in chans if c not in channels]
        if missing:
            # Preserve registry order and name only the absent channels of a
            # factorial test. Matching still excludes exactly the same tests.
            if len(missing) == 1:
                notes.append(f"{tag} tested a channel that isn't in the fit config: {missing[0]}; "
                             "not used. If the channel was renamed, register the test again under its new name.")
            else:
                notes.append(f"{tag} tested channels that aren't in the fit config: {', '.join(missing)}; "
                             "not used. If they were renamed, register the test again under their new names.")
            continue
        # First: a planned test starts after the data ends, and what matters
        # is that it hasn't run, not that its weeks are outside the data.
        key = "interaction" if r["design_type"] == "factorial" else "lift"
        if key not in r:
            notes.append(f"{tag} has no analysed {key} yet; not used.")
            continue
        if not _overlaps(r["start_date"], r["end_date"], period):
            notes.append(f"{tag} is outside the data period {period[0]} to {period[1]}; not used.")
            continue
        all_geos = {g for grp in r["geos"].values() for g in grp}
        if geos is not None and not all_geos <= set(geos):
            names = regions.unknown_words(sorted(all_geos - set(geos)), geos)
            notes.append(f"{tag} uses geos the model doesn't have: {names}; not used.")
            continue
        if r.get("exclude_from_calibration"):
            notes.append(f"{tag} is excluded from calibration: {r['exclude_from_calibration']}")
            continue
        if r["design_type"] == "creative_swap":      # recorded before v0.12, or edited since
            notes.append(f"{tag} is excluded from calibration: {SWAP_REASON}")
            continue
        left_out = _spend_left_out(r)
        if left_out:
            notes.append(f"{tag} gives no spend for {', '.join(left_out)}, which it treated, so its return "
                         "can't be worked out; not used. Register it again with every treated geo "
                         "in spend.x and spend.delta_x.")
            continue
        if r.get("analysis", {}).get("verdict") == "disagree":
            notes.append(f"{tag}: its two analysis methods disagree, so it isn't used for "
                         "calibration until that's resolved.")
            continue
        if r.get("analysis", {}).get("verdict") == "single_method":
            notes.append(f"{tag}: only one analysis method ran, and calibration needs both to "
                         "agree; not used (a readout, unless registered by hand as a manual "
                         "decision).")
            continue
        probs = placebo_problems(r)
        if probs:
            notes.append(f"{tag}: its placebo readout (placebo_did) isn't complete: "
                         + "; and ".join(probs) + ". It isn't used for calibration. To "
                         "calibrate on it anyway, make that a manual decision: register the "
                         "result by hand (the estimate without the analysis block), with the "
                         "reason in its notes.")
            continue
        probs, unchecked = synthetic_control_problems(r)
        if probs:
            notes.append(f"{tag}: its synthetic control (causalpy) fails its own checks: "
                         + "; and ".join(probs) + ". It isn't used for calibration. Analyse the "
                         "test again, or make using it a manual decision: register the result by "
                         "hand (the estimate without the analysis block), with the reason in its notes.")
            continue
        if model is not None:
            why, unsure = measured_for(r, model)
            if why:
                notes.append(f"{tag} {why}; not used.")
                continue
            if unsure:
                notes.append(f"{tag} is used, but " + "; ".join(unsure) + ".")
        if unchecked:
            notes.append(f"{tag}: its synthetic control (causalpy) was analysed before its sampler "
                         "and pre-period fit were recorded, so they can't be checked; used as "
                         "registered. Analyse the test again to check them.")
        out.append(r)
    return out, notes


def synthetic_control_problems(r: dict) -> tuple[list[str], bool]:
    """(what the CausalPy result stored in a record's analysis fails on,
    whether it was stored before those checks existed). A result from
    before 0.12 holds neither figure: it stays in use, and is named."""
    res = ((r.get("analysis") or {}).get("methods") or {}).get("causalpy")
    if not res:
        return [], False
    if "sampler" not in res and "pre_fit_r2" not in res:
        return [], True
    from .methods import causalpy_sc
    return causalpy_sc.check_problems(res), False


def placebo_problems(r: dict) -> list[str]:
    """What the placebo readout stored in a record's analysis fails on
    (``placebo_did.check_problems``); empty when the record holds no such
    readout or it passes.

    From 0.12 an analysis whose placebo readout fails its own checks isn't
    registered. A record written before that can hold one, and calibration
    used it: this screens it out, whichever method's estimate was
    registered (the readout is one of the two the result rests on). A
    record entered by hand has no analysis block and isn't screened.
    """
    res = ((r.get("analysis") or {}).get("methods") or {}).get("placebo_did")
    if not res:
        return []
    from . import placebo_did
    return placebo_did.check_problems(res)


def _treated_spend(r: dict, channel: str) -> tuple[dict, dict]:
    s = r["spend"][channel] if r["design_type"] == "factorial" else r["spend"]
    return ({g: float(v) for g, v in s["x"].items()},
            {g: float(v) for g, v in s["delta_x"].items()})


def lift_rows(r: dict, geo_level: bool, national_x: float | None = None) -> list[dict]:
    """PyMC-Marketing / hb / Robyn lift-test rows for a one-channel test.

    The test measured the total outcome change over all treated geos and
    weeks; lift tests are per week. A national model gets one row (x is the
    channel's national weekly spend before the test when given, else the
    treated geos' total). A geo model gets one row per treated geo: the
    weekly lift split in proportion to each geo's spend change, with sigmas
    chosen so that, taken together, the rows carry exactly the test's
    information about the total (sum of variances = the test's variance).
    """
    if r["design_type"] == "factorial":
        raise InternalError("factorial tests calibrate synergy, not one channel's curve")
    est = r["lift"]
    weeks = int(r["weeks"])
    x, dx = _treated_spend(r, r["channel"])
    dy_week = float(est["estimate"]) / weeks
    sd_week = calibration_se(est) / weeks
    base = {"channel": r["channel"], "start_date": r["start_date"], "end_date": r["end_date"],
            "experiment": r["id"], "revision": r["revision"]}
    if not geo_level:
        total_dx = sum(dx.values())
        xx = national_x if national_x is not None else sum(x.values())
        return [{**base, "x": xx, "delta_x": total_dx, "delta_y": dy_week, "sigma": sd_week}]
    total = sum(abs(v) for v in dx.values())
    shares = {g: abs(v) / total for g, v in dx.items() if v != 0}
    norm = math.sqrt(sum(s * s for s in shares.values()))
    return [{**base, "geo": g, "x": x[g], "delta_x": dx[g], "delta_y": dy_week * s,
             "sigma": sd_week * s / norm} for g, s in shares.items()]


def national_note(r: dict, national_x: float | None, why_not: str | None = None) -> str:
    """What a calibration record says about where a national model's lift
    row sits on the curve. The record holds only the treated regions'
    spend; a national curve is in national spend, so the row belongs at the
    channel's national weekly spend before the test. Before v0.12 no fit
    passed that figure, and the row sat at the treated regions' spend in
    silence."""
    ch = r["channel"]
    if national_x is not None:
        return (f"experiment {r['id']}: its lift row sits at {ch}'s national weekly spend "
                f"before the test ({national_x:,.0f}), with the treated regions' spend change.")
    x, _ = _treated_spend(r, ch)
    treated = f"{sum(x.values()):,.0f}"
    if why_not:
        # The fit looked for the figure and couldn't read it: the test is
        # left out, never calibrated at a level known to be wrong.
        return (f"experiment {r['id']}: {ch}'s national weekly spend before the test isn't "
                f"known ({why_not}), so the test isn't used: its lift row would sit at the "
                f"treated regions' own weekly spend ({treated}), a lower point on a national "
                "curve than the test was run at. Fix the data and fit again.")
    return (f"experiment {r['id']}: {ch}'s national weekly spend before the test isn't known "
            f"(none was given), so its lift row sits at the treated regions' own weekly spend "
            f"({treated}). That is a lower point on a national curve than the test was run "
            "at: give national_x, or read this calibration with caution.")


PLAIN_ROUTE = "lift_over_spend"


def meridian_test(r: dict, plain: bool = False) -> tuple[dict, list[str]]:
    """A Meridian ROI-prior calibration entry (see meridian_export.parse_calibration):
    the lift over the spend change, read as ROI. A go-dark is refused unless
    this plain route is asked for by name (``calibration_method:
    "lift_over_spend"``): it measures the experiment, not switch-off ROI, so
    its route is the converted prior (``calibration_method:
    "experiment_prediction"``, rapid_mmm.converted_prior)."""
    if r["design_type"] == "go_dark" and not plain:
        raise UserValueError(
            what=f"experiment {r['id']} is a go-dark, so it isn't read as an ROI prior.",
            why="It measures the experiment (in window, with carryover after), not switch-off ROI.",
            next_step='Use calibration_method "experiment_prediction" (the converted prior), or '
                      f'"{PLAIN_ROUTE}" to use lift / spend change anyway.')
    est = r["lift"]
    _, dx = _treated_spend(r, r["channel"])
    spend_change = sum(dx.values()) * int(r["weeks"])
    roi = float(est["estimate"]) / spend_change
    se = calibration_se(est) / abs(spend_change)
    notes = []
    if r["design_type"] != "go_dark":
        notes.append(f"experiment {r['id']} is a {r['design_type'].replace('_', '-')} test: it "
                     "measured the return on the extra spend, which on a saturating curve is "
                     "lower than the channel's overall ROI that Meridian's ROI prior describes. "
                     "Treat this calibration as conservative.")
    return ({"channel": r["channel"], "roi": roi, "standard_error": se,
             "start_date": r["start_date"], "end_date": r["end_date"],
             "total_spend": abs(spend_change), "experiment": r["id"],
             "revision": r["revision"]}, notes)


def synergy_test(r: dict) -> dict:
    """A factorial test's interaction, for hb's synergy calibration.

    ``lift`` is the extra outcome per week, over the geos where both
    channels were changed, beyond the two channels' separate effects; hb
    compares it with gamma * (s_a change) * (s_b change) in those geos.
    """
    est = r["interaction"]
    a, b = r["channels"]
    weeks = int(r["weeks"])
    return {"channels": [a, b], "geos": list(r["geos"]["a_on_b_on"]),
            "start_date": r["start_date"], "end_date": r["end_date"],
            "spend_a": _treated_spend(r, a), "spend_b": _treated_spend(r, b),
            "lift_per_week": float(est["estimate"]) / weeks,
            "sigma_per_week": calibration_se(est) / weeks,
            "experiment": r["id"], "revision": r["revision"]}


def experiment_test(r: dict) -> dict:
    """hb's and PyMC-Marketing's in-model experiment (``experiment_calibration``) for a one-channel
    test: the model simulates the test itself (its treated geos, its weeks,
    its weekly spend change) over the measured weeks, and that prediction
    is observed against the measured lift with sqrt(se^2 + tau^2)."""
    if r["design_type"] == "factorial":
        raise InternalError("factorial tests calibrate synergy, not one channel's curve")
    _, dx = _treated_spend(r, r["channel"])
    treated = set(r["geos"]["treatment"])
    return {"channel": r["channel"], "start_date": r["start_date"], "weeks": int(r["weeks"]),
            "measured_weeks": int(r.get("measured_weeks", r["weeks"])),
            "delta_x": {g: v for g, v in dx.items() if g in treated and v != 0},
            "lift": float(r["lift"]["estimate"]), "sigma": calibration_se(r["lift"]),
            "experiment": r["id"], "revision": r["revision"]}


def calibration_for(engine: str, records: list[dict], channels: list[str],
                    period: tuple[str, str] | None = None, geos: list[str] | None = None,
                    national_x: Mapping[str, float] | None = None,
                    meridian_plain: bool = False, experiment_likelihood: bool = False,
                    national_x_by_test: Mapping[str, float] | None = None,
                    national_x_missing: Mapping[str, str] | None = None,
                    x_notes: bool = True, own_rows: Sequence[str] = (),
                    model: Mapping | None = None) -> dict:
    """Everything an engine pulls from the registry, in its own form.

    ``engine`` is ``meridian``, ``pymc``, ``hb`` or ``robyn``. Returns
    ``{"tests": [...], "synergy": [...], "used": [{"id", "revision"}],
    "notes": [...]}``; ``tests`` are in the shape the engine's own
    ``calibration`` config list takes, or, for hb and PyMC-Marketing with
    ``experiment_likelihood``, its ``experiment_calibration`` list.

    A national model's lift rows take the channel's national weekly spend
    before the test from ``national_x_by_test`` ({experiment id: spend},
    which ``calibrate`` reads from the fit's data) or else ``national_x``
    ({channel: spend}); ``national_x_missing`` ({experiment id: why}) says
    why the fit's data gave none for a test. For PyMC-Marketing, the one
    engine whose lift rows use ``x``, a test with such a reason is left
    out, with a note (its row would sit at a level known to be wrong), and
    the notes say which spend every other row sits at. ``x_notes`` False
    switches both off, for a caller that doesn't use the rows
    (PyMC-Marketing's ROAS mode); ``own_rows`` names tests whose rows the
    config supplies itself, which are left alone too. ``model`` is what the
    fit explains, compared with what each test measured (``matching``).
    """
    found, notes = matching(records, channels, period, geos, model)
    tests, synergy, used = [], [], []

    def use(r):
        used.append({"id": r["id"], "revision": r["revision"]})
        note = spread_note(r)
        if note:
            notes.append(note)

    for r in found:
        if r["design_type"] == "factorial":
            if engine == "hb":
                synergy.append(synergy_test(r))
                use(r)
            else:
                notes.append(f"experiment {r['id']} measured the {' x '.join(r['channels'])} "
                             f"interaction; {engine} has no synergy term, so it isn't used.")
            continue
        if engine == "meridian":
            try:
                t, n = meridian_test(r, plain=meridian_plain)
            except ValueError as e:
                notes.append(" ".join((e.what, e.why, e.next_step))
                             if isinstance(e, UserFacingError) else str(e))
                continue
            tests.append(t)
            notes += n
        elif engine in ("hb", "pymc") and experiment_likelihood:
            tests.append(experiment_test(r))
        elif engine in ("pymc", "hb", "robyn"):
            geo_level = engine == "hb" or (engine == "pymc" and geos is not None)
            nx = None
            if not geo_level:
                nx = (national_x_by_test or {}).get(r["id"])
                if nx is None:
                    nx = (national_x or {}).get(r["channel"])
            # Where PyMC-Marketing uses the row's x on a national curve. A
            # test whose rows the config supplies itself is left alone.
            national = (engine == "pymc" and not geo_level and x_notes
                        and r["id"] not in own_rows)
            why_not = (national_x_missing or {}).get(r["id"])
            if national and nx is None and why_not:
                notes.append(national_note(r, None, why_not))
                continue
            tests += lift_rows(r, geo_level=geo_level, national_x=nx)
            if national:
                notes.append(national_note(r, nx))
        else:
            raise InternalError(f"unknown engine {engine!r}")
        use(r)
    return {"tests": tests, "synergy": synergy, "used": used, "notes": notes}
