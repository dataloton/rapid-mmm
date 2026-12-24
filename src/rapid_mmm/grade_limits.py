"""Each channel's default change limit in the optimiser, from its grade
(0.12.1; decision 2026-12-21).

With no max_change_pct, optimize_budget keeps each channel within its
grade's buying limit (A 30%, B 15%, C 5%, D 0% by default, or
buying_limits.json beside models.json) of its share of the budget at
today's mix. The grade is the channel's headline ROI grade, the grade the
buying limits are written against. A channel the grades don't list, or
every channel when there is no grades file, keeps the flat default
(DEFAULT_MAX_CHANGE_PCT), and the optimiser's note says so. A channel the
grades list without a grade (no model passes health) gets D's limit: a
check that can't be done never loosens what may be done.

Grades and limits are read through grading's own reader; nothing here
grades. The server imports this module, so it imports no numpy.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Mapping

from . import i18n
from .errors import UserValueError
from .grades import one_engine_agreed, unchecked, unchecked_label

GRADES_FILE = "grades.json"
WEAKEST = "D"


def from_grades(grades: Mapping | None, limits: Mapping, grades_file: str | None = GRADES_FILE) -> dict:
    """The limits per channel from a parsed grades.json and the buying
    limits (``grades.buying_limits``' shape). ``by_channel`` maps each
    channel the grades list to its grade and limit in percent; a listed
    channel without a grade gets D's limit, with ``not_graded`` saying why.
    Channels the grades don't list are left out, so the optimiser gives
    them the flat default. ``unchecked``: whose agreement wasn't checked
    (``grades.unchecked``), for ``agreement_label``."""
    table = dict(limits["limits"])
    head = (grades or {}).get("headline") or {}
    if not isinstance(head, Mapping) or not all(isinstance(h, Mapping) for h in head.values()):
        raise UserValueError(
            what=f"{grades_file or GRADES_FILE} has a headline that isn't one entry per channel.",
            why="the optimiser's default limit per channel comes from each channel's headline grade in it.",
            next_step="grade the models again with grade_models, or give max_change_pct to set one "
                      "limit for every channel.")
    by = {}
    for c, h in head.items():
        g = h.get("roi_grade")
        if g in table:
            by[c] = {"grade": g, "limit_pct": table[g]}
        else:
            by[c] = {"grade": None, "limit_pct": table[WEAKEST],
                     "not_graded": str(h.get("note") or "no grade in the grades file")}
    return {"by_channel": by, "limits": table, "limits_from": limits["from"],
            "grades_file": grades_file if grades is not None else None, "unchecked": unchecked(grades)}


def agreement_label(channel_limits: Mapping, by_channel: Mapping) -> dict:
    """{"agreement_unchecked": the label} for an answer that shows the grades
    in ``by_channel``, or {} when their agreement was checked or it shows no
    grade. In English, as the optimiser answers; the dashboard translates it."""
    shown = [c for c, v in by_channel.items() if v.get("grade")]
    if not shown or not channel_limits.get("unchecked"):
        return {}
    with i18n.use(i18n.DEFAULT):
        label = unchecked_label(channel_limits["unchecked"], shown)
    return {"agreement_unchecked": label} if label else {}


def default_grades_dir(folder: str | Path) -> Path:
    """Where grade_models writes for the models folder ``folder`` when
    given no out_dir: its grades_output folder, or for the bundled sample
    the same place in rapid-mmm's user data folder (nothing writes inside
    the installed package)."""
    from .grading import DEFAULT_OUT
    from .models import PACKAGED_SAMPLES, is_packaged_samples
    folder = Path(folder)
    if is_packaged_samples(folder):
        from .errors import user_data_dir
        return user_data_dir() / folder.resolve().relative_to(PACKAGED_SAMPLES) / DEFAULT_OUT
    return folder / DEFAULT_OUT


def loaded_models(models: Mapping, folders: Mapping[str, str | Path]) -> dict:
    """What the grades are checked against: per loaded model (name ->
    MMMResults), its export folder, engine, data fingerprint and fit
    record (None for a fit from before v0.12)."""
    return {n: {"folder": Path(folders[n]), "engine": r.engine, "sha256": _sha(r.data_fingerprint),
                "fit_identity": getattr(r, "fit_identity", None)}
            for n, r in models.items() if n in folders}


def _sha(fingerprint) -> str | None:
    return fingerprint.get("sha256") if isinstance(fingerprint, Mapping) else None


def _config(identity) -> str | None:
    """A fit record's config hash, or None when there is no record."""
    return identity.get("config_sha256") if isinstance(identity, Mapping) else None


def _key(name: str) -> str:
    """A folder name compared as the file system compares it."""
    return os.path.normcase(name)


def _dataset_dir(label: str, grades_dir: Path) -> Path | None:
    """The graded folder a grades file's ``dataset`` label names: found
    from the grades file's folder or a folder above it, and holding a
    models.json (so a stray folder of that name higher up isn't taken)."""
    if not label or label.startswith("..."):
        return None
    for base in (grades_dir, *grades_dir.parents):
        cand = base / label
        if (cand / "models.json").is_file():
            return cand.resolve()
    return None


OTHER_MODELS, UNCONFIRMED = "other_models", "unconfirmed"


def grades_check(grades: Mapping, grades_file: Path, loaded: Mapping) -> tuple[str, str] | None:
    """None when a grades file is for the models loaded now; else
    (OTHER_MODELS or UNCONFIRMED, why). Each loaded model must be a graded
    export, fitted on the same data: the data fingerprint grade_models
    records beside each export (from 0.12.1) must equal the loaded
    model's. A file, or a model, with no fingerprint can't be confirmed.
    Where both the grades and the loaded export record the fit itself
    (``fit_identity``, fits from v0.12), its config hash must agree too, so
    a refit on the same data with other priors or another seed doesn't
    reuse these grades; where either records none, the data fingerprint
    alone decides, as before.

    Which graded export a loaded model is: export paths are relative to
    the graded folder (the file's ``dataset``), not to the grades file, so
    they are resolved from there, or from a folder above it (exports graded
    before v0.12 are relative to the repository), as the report reads them;
    where that folder can't be found (the bundled sample's grades in the
    user folder), by export folder name and engine."""
    graded = (grades or {}).get("models")
    if (not isinstance(graded, Mapping) or not graded
            or not all(isinstance(g, Mapping) for g in graded.values())):
        return OTHER_MODELS, "they don't name the models they grade"
    if not any(_sha(g.get("data_fingerprint")) for g in graded.values()):
        return UNCONFIRMED, ("they don't record the data each model was fitted on "
                             "(written before 0.12.1; grade the models again)")
    label = str(grades.get("dataset") or "").replace("\\", "/")
    ddir = _dataset_dir(label, grades_file.parent)
    entries = []
    for g in graded.values():
        p = str(g.get("export") or "").replace("\\", "/")
        folder = next((c.resolve() for c in ((b / p) for b in (ddir, *ddir.parents)) if c.is_dir()), None) \
            if ddir is not None and p and not p.startswith("...") else None
        entries.append({"base": _key(Path(p).name), "engine": g.get("engine"), "folder": folder,
                        "sha256": _sha(g.get("data_fingerprint")), "config": _config(g.get("fit_identity"))})
    unmatched, other_data, unknown, refitted = [], [], [], []
    for n, m in loaded.items():
        here = Path(m["folder"]).resolve()
        same = [e for e in entries if e["folder"] == here
                or (e["folder"] is None and e["base"] == _key(here.name) and e["engine"] == m["engine"])]
        if not same:
            unmatched.append(n)
        elif not m.get("sha256") or any(not e["sha256"] for e in same):
            unknown.append(n)
        elif all(e["sha256"] != m["sha256"] for e in same):
            other_data.append(n)
        elif _config(m.get("fit_identity")) and all(
                e["config"] and e["config"] != _config(m["fit_identity"])
                for e in same if e["sha256"] == m["sha256"]):
            refitted.append(n)
    if unmatched:
        where = f" in {label}" if label else ""
        return OTHER_MODELS, f"they grade {', '.join(sorted(graded))}{where}, not {', '.join(unmatched)}"
    if other_data:
        return OTHER_MODELS, (f"{', '.join(other_data)} {'was' if len(other_data) == 1 else 'were'} "
                              "graded on other data")
    if refitted:
        one = len(refitted) == 1
        return OTHER_MODELS, (f"{', '.join(refitted)} {'was' if one else 'were'} refitted with other settings "
                              f"since {'it was' if one else 'they were'} graded")
    if unknown:
        return UNCONFIRMED, f"no data fingerprint to compare for {', '.join(unknown)}"
    if one_engine_agreed(grades):
        return UNCONFIRMED, ("they count fits of one engine as models that agree "
                             "(written before 0.12.2; grade the models again)")
    return None


def grades_mismatch(grades: Mapping, grades_file: Path, loaded: Mapping) -> str | None:
    """Why a grades file can't be used for the models loaded now (see
    ``grades_check``), or None when it can."""
    found = grades_check(grades, grades_file, loaded)
    return found[1] if found else None


def for_models_folder(folder: str | Path, loaded: Mapping | None = None) -> dict:
    """The limits for the models in ``folder``, as the server and the
    dashboard both read them: the grades grade_models last wrote there by
    default, else the folder's own grades.json; the buying limits beside
    models.json. With ``loaded`` (``loaded_models``), grades that aren't
    confirmed for these models (``grades_check``) are ignored, checked
    before their content is (another business's file never stops the
    optimiser): every channel keeps the flat default, ``grades_mismatch``
    says why, and ``grades_unconfirmed`` is true when the grades may be
    these models' but can't be confirmed (no fingerprints)."""
    from .grading import read_buying_limits
    folder = Path(folder)
    files = [f for f in (default_grades_dir(folder) / GRADES_FILE, folder / GRADES_FILE) if f.is_file()]
    if not files or not loaded:
        return read(folder, files[0] if files else None)
    # The first file that is for these models; a stale grades_output file
    # for other models doesn't hide the folder's own grades. With none, the
    # first file's reason.
    first = None
    for found in files:
        try:
            raw = json.loads(found.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            raw = None                       # read() below gives the refusal
        check = grades_check(raw, found, loaded) if isinstance(raw, Mapping) else None
        if not check:
            return read(folder, found)
        first = first or (found, check)
    found, (kind, why) = first
    return {**from_grades(None, read_buying_limits(folder)),
            "grades_file": _shown(found, folder), "grades_mismatch": why,
            **({"grades_unconfirmed": True} if kind == UNCONFIRMED else {})}


def _shown(f: Path, folder: Path) -> str:
    """A grades file's path as answers show it: relative to the models
    folder when inside it."""
    try:
        return f.resolve().relative_to(folder.resolve()).as_posix()
    except ValueError:
        return str(f)


def read(folder: str | Path, grades_path: str | Path | None = None) -> dict:
    """The limits per channel for the models in ``folder`` (the folder of
    the models.json in use): grades from ``grades_path`` (default: its
    grades.json), buying limits from its buying_limits.json or the
    defaults. No grades file gives no graded channel, and ``grades_file``
    None. ``grades_file`` is the path relative to ``folder`` when inside it."""
    from .grading import read_buying_limits
    folder = Path(folder)
    f = Path(grades_path) if grades_path else folder / GRADES_FILE
    grades = None
    shown = None
    if f.is_file():
        shown = _shown(f, folder)
        try:
            grades = json.loads(f.read_text(encoding="utf-8-sig"))
        except ValueError as e:
            grades = e
        if not isinstance(grades, dict):
            raise UserValueError(
                what=(f"{shown} isn't valid JSON ({grades})." if isinstance(grades, ValueError)
                      else f"{shown} isn't a grades file (it holds no object)."),
                why="the optimiser's default limit per channel comes from each channel's grade in it.",
                next_step="grade the models again with grade_models, or give max_change_pct to set one "
                          "limit for every channel.")
    return from_grades(grades, read_buying_limits(folder), grades_file=shown)
