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
from collections.abc import Mapping
from pathlib import Path

SCHEMA_VERSION = 1
DESIGN_TYPES = ("go_dark", "scale_up", "creative_swap", "factorial")
FACTORIAL_GROUPS = ("a_on_b_on", "a_on_b_off", "a_off_b_on", "a_off_b_off")
_ID = re.compile(r"^[a-z0-9][a-z0-9_-]{0,79}$")
# The calibration se adds the placebo check's structural spread to the
# method's own standard error: a test is only as precise as its design lets
# it be (Bugaev & Trujillo). Without a reliability report, the method's se.


def registry_dir(env: Mapping[str, str] | None = None, workspace: Path | None = None) -> Path:
    env = os.environ if env is None else env
    if env.get("MMM_EXPERIMENTS"):
        return Path(env["MMM_EXPERIMENTS"])
    if workspace is None:
        from .models import workspace_dir
        workspace = workspace_dir(env)
    return Path(workspace) / "experiments"
_MOVE_NOTES: list[str] = []


def take_move_notes(peek: bool = False) -> list[str]:
    """The move messages not yet shown; taken (cleared) unless `peek`."""
    notes = list(_MOVE_NOTES)
    if not peek:
        _MOVE_NOTES.clear()
    return notes




def _now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _date(v, what: str) -> str:
    try:
        return datetime.date.fromisoformat(str(v)).isoformat()
    except ValueError:
        raise ValueError(f"{what} must be a date in YYYY-MM-DD format, got {v!r}") from None


def _finite(v, what: str) -> float:
    try:
        f = float(v)
    except (TypeError, ValueError):
        raise ValueError(f"{what} must be a number, got {v!r}") from None
    if not math.isfinite(f):
        raise ValueError(f"{what} must be finite")
    return f


def _check_estimate(e: dict, what: str) -> None:
    if not isinstance(e, dict):
        raise ValueError(f"{what} must be an object with estimate and se")
    _finite(e.get("estimate"), f"{what}.estimate")
    if _finite(e.get("se"), f"{what}.se") <= 0:
        raise ValueError(f"{what}.se must be positive")
    if e.get("structural_sd") is not None and _finite(e["structural_sd"], f"{what}.structural_sd") < 0:
        raise ValueError(f"{what}.structural_sd must be >= 0")


def _check_spend(s: dict, geos: set[str], what: str) -> None:
    if not isinstance(s, dict) or "x" not in s or "delta_x" not in s:
        raise ValueError(f"{what} needs x and delta_x, each mapping geo to weekly spend")
    for key in ("x", "delta_x"):
        if not isinstance(s[key], dict) or not s[key]:
            raise ValueError(f"{what}.{key} must map each treated geo to weekly spend")
        for g, v in s[key].items():
            _finite(v, f"{what}.{key}[{g}]")
        extra = set(s[key]) - geos
        if extra:
            raise ValueError(f"{what}.{key} names geos that aren't in the test: {', '.join(sorted(extra))}")
    if all(float(v) == 0 for v in s["delta_x"].values()):
        raise ValueError(f"{what}.delta_x is zero everywhere: the test changed no spend")
    if any(float(v) < 0 for v in s["x"].values()):
        raise ValueError(f"{what}.x must be >= 0")


def validate(rec: dict) -> dict:
    """Check a record and return a normalised copy (raises ValueError)."""
    if not isinstance(rec, dict):
        raise ValueError("an experiment must be a JSON object")
    r = json.loads(json.dumps(rec))
    if r.get("schema_version", SCHEMA_VERSION) != SCHEMA_VERSION:
        raise ValueError(f"schema_version {r.get('schema_version')} isn't supported "
                         f"(this version reads {SCHEMA_VERSION})")
    r["schema_version"] = SCHEMA_VERSION
    if not _ID.match(str(r.get("id", ""))):
        raise ValueError("id must be lower-case letters, digits, '-' or '_' (at most 80), "
                         f"got {r.get('id')!r}")
    if r.get("design_type") not in DESIGN_TYPES:
        raise ValueError(f"design_type must be one of {', '.join(DESIGN_TYPES)}")
    r["start_date"] = _date(r.get("start_date"), "start_date")
    r["end_date"] = _date(r.get("end_date"), "end_date")
    if r["end_date"] < r["start_date"]:
        raise ValueError("end_date is before start_date")
    if int(r.get("weeks") or 0) < 1:
        raise ValueError("weeks must be a positive whole number")
    geos = r.get("geos")
    if not isinstance(geos, dict):
        raise ValueError("geos must map each group to a list of geos")
    if r["design_type"] == "factorial":
        chans = r.get("channels")
        if not (isinstance(chans, list) and len(chans) == 2 and chans[0] != chans[1]):
            raise ValueError("a factorial test needs channels: [A, B], two different channels")
        missing = [g for g in FACTORIAL_GROUPS if not geos.get(g)]
        if missing:
            raise ValueError(f"a factorial test needs geos in every group; empty: {', '.join(missing)}")
        groups = FACTORIAL_GROUPS
        spend = r.get("spend") or {}
        for i, ch in enumerate(chans):
            on = set(geos[FACTORIAL_GROUPS[0]]) | set(geos["a_on_b_off" if i == 0 else "a_off_b_on"])
            _check_spend(spend.get(ch), on, f"spend.{ch}")
        if "interaction" in r:
            _check_estimate(r["interaction"], "interaction")
    else:
        if not r.get("channel"):
            raise ValueError("channel is required")
        missing = [g for g in ("treatment", "control") if not geos.get(g)]
        if missing:
            raise ValueError(f"geos needs treatment and control lists; empty: {', '.join(missing)}")
        groups = ("treatment", "control")
        if r["design_type"] == "creative_swap":
            c = r.get("creatives") or {}
            if not (c.get("treatment") and c.get("control")):
                raise ValueError("a creative_swap test needs creatives: {treatment, control}")
        _check_spend(r.get("spend"), set(geos["treatment"]), "spend")
    seen: set[str] = set()
    for g in groups:
        overlap = seen & set(geos[g])
        if overlap:
            raise ValueError(f"geo(s) {', '.join(sorted(overlap))} are in more than one group")
        seen |= set(geos[g])
    if "lift" in r:
        _check_estimate(r["lift"], "lift")
    pp = r.get("pre_period")
    if pp is not None:
        if not isinstance(pp, dict):
            raise ValueError("pre_period must be {start_date, end_date}: the weeks the readout compared against")
        pp["start_date"] = _date(pp.get("start_date"), "pre_period.start_date")
        pp["end_date"] = _date(pp.get("end_date"), "pre_period.end_date")
        if pp["end_date"] < pp["start_date"]:
            raise ValueError("pre_period ends before it starts")
        if pp["end_date"] >= r["start_date"]:
            raise ValueError("pre_period must end before the test starts")
    if "measured_weeks" in r and int(r["measured_weeks"]) < int(r["weeks"]):
        raise ValueError("measured_weeks (the readout's window) can't be shorter than weeks")
    ex = r.get("exclude_from_calibration")
    if ex is not None and not (isinstance(ex, str) and ex.strip()):
        raise ValueError("exclude_from_calibration must be the reason, as text")
    return r


# ------------------------------------------------------------- the store

def _path(folder: Path, exp_id: str) -> Path:
    if not _ID.match(exp_id):
        raise ValueError(f"not an experiment id: {exp_id!r}")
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
        raise KeyError(f"no experiment {exp_id!r} in {folder}"
                       + (f"; registered: {', '.join(known)}" if known else ""))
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
        raise ValueError(
            "The bundled sample models are read-only, so a test can't be registered "
            "next to them. Set MMM_DATA_DIR (or MMM_MODELS) to your own models, or "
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
    p.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8", newline="\n")
    return out


CSV_COLUMNS = ("id", "design_type", "channel", "outcome", "currency", "start_date", "end_date", "weeks",
               "measured_weeks", "treatment_geos", "control_geos", "pre_period_start", "pre_period_end",
               "spend_x", "spend_delta_x", "lift_estimate", "lift_se", "lift_ci_low", "lift_ci_high",
               "lift_ci_level", "lift_pct", "source", "notes")


def records_from_csv(path: str | Path) -> list[dict]:
    """Read experiments.csv (templates/data/experiments.csv: one row per
    go_dark, scale_up or creative_swap test) into validated records ready
    for ``register``. Lists are ``a;b``, spend maps ``geo=value;geo=value``;
    blank optional cells are left out. Factorial tests need JSON records."""
    import csv

    def num(v):
        return float(v) if v not in (None, "") else None

    def geo_map(v, what):
        out = {}
        for part in filter(None, (v or "").split(";")):
            g, _, x = part.partition("=")
            if not _:
                raise ValueError(f"{what} must be geo=value;geo=value, got {v!r}")
            out[g.strip()] = float(x)
        return out

    with open(path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    if rows and set(CSV_COLUMNS) - set(rows[0]):
        raise ValueError(f"experiments.csv is missing columns: {', '.join(sorted(set(CSV_COLUMNS) - set(rows[0])))}")
    recs = []
    for i, row in enumerate(rows, start=2):
        if row["design_type"] == "factorial":
            raise ValueError(f"row {i}: factorial tests need a JSON record (two channels, four groups)")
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
        except ValueError as e:
            raise ValueError(f"row {i} ({row['id']}): {e}") from None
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


def _overlaps(start: str, end: str, period: tuple[str, str] | None) -> bool:
    if not period:
        return True
    lo, hi = period
    return start >= lo and end <= hi


def matching(records: list[dict], channels: list[str], period: tuple[str, str] | None = None,
             geos: list[str] | None = None) -> tuple[list[dict], list[str]]:
    """The analysed tests a model can be calibrated with, and why others aren't.

    A test matches when its channel(s) are in the model, its weeks lie
    inside the model's data period, and (for a geo model) its geos are the
    model's. Tests without a lift estimate, or whose two methods disagree,
    are skipped with a note.
    """
    out, notes = [], []
    for r in records:
        chans = r.get("channels") or [r.get("channel")]
        tag = f"experiment {r['id']} (revision {r['revision']})"
        if any(c not in channels for c in chans):
            continue
        if not _overlaps(r["start_date"], r["end_date"], period):
            notes.append(f"{tag} is outside the data period {period[0]} to {period[1]}; not used.")
            continue
        all_geos = {g for grp in r["geos"].values() for g in grp}
        if geos is not None and not all_geos <= set(geos):
            notes.append(f"{tag} uses geos the model doesn't have; not used.")
            continue
        key = "interaction" if r["design_type"] == "factorial" else "lift"
        if key not in r:
            notes.append(f"{tag} has no analysed {key} yet; not used.")
            continue
        if r.get("exclude_from_calibration"):
            notes.append(f"{tag} is excluded from calibration: {r['exclude_from_calibration']}")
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
        out.append(r)
    return out, notes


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
        raise ValueError("factorial tests calibrate synergy, not one channel's curve")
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


PLAIN_ROUTE = "lift_over_spend"


def meridian_test(r: dict, plain: bool = False) -> tuple[dict, list[str]]:
    """A Meridian ROI-prior calibration entry (see meridian_export.parse_calibration):
    the lift over the spend change, read as ROI. A go-dark is refused unless
    this plain route is asked for by name (``calibration_method:
    "lift_over_spend"``): it measures the experiment, not switch-off ROI, so
    its route is the converted prior (``calibration_method:
    "experiment_prediction"``, rapid_mmm.converted_prior)."""
    if r["design_type"] == "go_dark" and not plain:
        raise ValueError(
            f"experiment {r['id']} is a go-dark: it measures the experiment (in window, with "
            "carryover after), not switch-off ROI, so it isn't read as an ROI prior. Use "
            'calibration_method "experiment_prediction" (the converted prior), or '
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
        raise ValueError("factorial tests calibrate synergy, not one channel's curve")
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
                    meridian_plain: bool = False, experiment_likelihood: bool = False) -> dict:
    """Everything an engine pulls from the registry, in its own form.

    ``engine`` is ``meridian``, ``pymc``, ``hb`` or ``robyn``. Returns
    ``{"tests": [...], "synergy": [...], "used": [{"id", "revision"}],
    "notes": [...]}``; ``tests`` are in the shape the engine's own
    ``calibration`` config list takes, or, for hb and PyMC-Marketing with
    ``experiment_likelihood``, its ``experiment_calibration`` list.
    """
    found, notes = matching(records, channels, period, geos)
    tests, synergy, used = [], [], []
    for r in found:
        if r["design_type"] == "factorial":
            if engine == "hb":
                synergy.append(synergy_test(r))
                used.append({"id": r["id"], "revision": r["revision"]})
            else:
                notes.append(f"experiment {r['id']} measured the {' x '.join(r['channels'])} "
                             f"interaction; {engine} has no synergy term, so it isn't used.")
            continue
        if engine == "meridian":
            try:
                t, n = meridian_test(r, plain=meridian_plain)
            except ValueError as e:
                notes.append(str(e))
                continue
            tests.append(t)
            notes += n
        elif engine in ("hb", "pymc") and experiment_likelihood:
            tests.append(experiment_test(r))
        elif engine in ("pymc", "hb", "robyn"):
            geo_level = engine == "hb" or (engine == "pymc" and geos is not None)
            nx = (national_x or {}).get(r["channel"]) if not geo_level else None
            tests += lift_rows(r, geo_level=geo_level, national_x=nx)
        else:
            raise ValueError(f"unknown engine {engine!r}")
        used.append({"id": r["id"], "revision": r["revision"]})
    return {"tests": tests, "synergy": synergy, "used": used, "notes": notes}
