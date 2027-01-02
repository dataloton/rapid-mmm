"""Data files derived from another by a recorded, reproducible step.

Some engines need a column the shared data doesn't have: Meridian needs a
population per geo, so business C's Meridian fit read ``meridian_weekly.csv``,
which is ``weekly.csv`` plus ``population`` = 1. The two files' fingerprints
differ, so the same-data check refused to compare that fit with the others.

A note beside the export (``data_derivation_<date>.json``, never a rewrite of
the export) records the step. Two exports count as fitted on the same data
only when the step is checked, not assumed:
- the note's fitted-on fingerprint is the export's own;
- the source file is there and its fingerprint is the note's;
- running the step on the source rebuilds the fitted-on file byte for byte.

Only the steps listed in STEPS can be recorded, so the check is never looser
than "this exact file, rebuilt from that exact file". Standard library only:
the server imports this module.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
from dataclasses import dataclass
from pathlib import Path

from . import data_file
from .errors import UserValueError

NOTE_GLOB = "data_derivation_*.json"


def add_constant_column(text: str, column: str, value) -> str:
    """``text`` (a CSV) with ``column`` = ``value`` appended to every row,
    written as scripts/business_c_meridian.py has always written it."""
    out = io.StringIO(newline="")
    # An empty row at the end would no longer be empty with a value in it.
    r = csv.DictReader(io.StringIO(data_file.clean("the source file", text), newline=""))
    if column in (r.fieldnames or []):
        raise UserValueError(
            what=f"the recorded step adds a {column} column, but the source file already has one.",
            why="the step can only add a column the source lacks, so it can't rebuild the file it describes.",
            next_step="check the data derivation note beside the export names the right source file.")
    w = csv.DictWriter(out, [*r.fieldnames, column], lineterminator="\n")
    w.writeheader()
    for row in r:
        w.writerow({**row, column: value})
    return out.getvalue()


BYTE_ORDER_MARK = chr(0xFEFF)      # written as a code point: the character itself is invisible in source


def remove_byte_order_mark(text: str) -> str:
    """``text`` without the byte-order mark it starts with (Excel's "CSV
    UTF-8" writes one); every other character unchanged."""
    if not text.startswith(BYTE_ORDER_MARK):
        raise UserValueError(
            what="the recorded step removes a byte-order mark, but the source file doesn't start with one.",
            why="the step can only take off a mark that is there, so it can't rebuild the file it describes.",
            next_step="check the data derivation note beside the file names the right source file.")
    return text[len(BYTE_ORDER_MARK):]


STEPS = {"add_constant_column": add_constant_column,
         "remove_byte_order_mark": remove_byte_order_mark}


def _normalised(raw: bytes) -> bytes:
    """As export_common.data_fingerprint reads a file: CRLF as LF."""
    return raw.replace(b"\r\n", b"\n")


def sha256(raw: bytes) -> str:
    return hashlib.sha256(_normalised(raw)).hexdigest()


def rebuild(source: bytes, step: dict) -> bytes:
    """The derived file's bytes: ``step`` ({"kind", ...arguments}) run on ``source``."""
    kind = step.get("kind")
    if kind not in STEPS:
        raise UserValueError(
            what=f"the data derivation note records a step rapid-mmm doesn't know: {kind!r}.",
            why=f"only these steps can be rebuilt and checked: {', '.join(STEPS)}.",
            next_step="record the derivation as one of those steps, or refit on the original data file.")
    args = {k: v for k, v in step.items() if k != "kind"}
    return STEPS[kind](_normalised(source).decode("utf-8"), **args).encode("utf-8")


@dataclass(frozen=True)
class Derivation:
    """A checked derivation: ``source`` is the fingerprint the export counts
    as fitted on when the check passed; otherwise ``problem`` says why not."""
    note: str                       # the note's file name
    fitted_on: dict
    derived_from: dict
    step: dict
    source: dict | None = None
    problem: str | None = None

    def describe(self) -> str:
        s, src = self.step, self.derived_from
        how = (f"plus a constant {s.get('column')} column (= {s.get('value')})"
               if s.get("kind") == "add_constant_column" else
               "without its byte-order mark" if s.get("kind") == "remove_byte_order_mark"
               else f"through {s.get('kind')}")
        return (f"{self.fitted_on.get('file')} ({str(self.fitted_on.get('sha256', ''))[:12]}), which is "
                f"{src.get('file')} ({str(src.get('sha256', ''))[:12]}) {how}")


def source_file(export_dir: str | Path, recorded: str | None) -> Path | None:
    """The file a note's ``derived_from.path`` names, or None. The path is
    relative to the export's folder, or to the repository's root, which is one of
    the folders above the export. An installed wheel ships the repository's
    ``data/`` as ``sample_data/``, so there the leading ``data/`` is dropped. The
    caller checks the fingerprint, so a wrong file is never accepted."""
    if not recorded:
        return None
    here = Path(export_dir).resolve()
    beside = (here / recorded).resolve()
    if beside.is_file() or ".." in Path(recorded).parts:
        return beside if beside.is_file() else None
    for path in (recorded, recorded.removeprefix("data/")):
        for folder in here.parents:
            if (folder / path).is_file():
                return folder / path
    return None


def check(export_dir: str | Path, fingerprint: dict | None) -> Derivation | None:
    """The export's recorded derivation, checked; None when it records none."""
    notes = sorted(Path(export_dir).glob(NOTE_GLOB))
    if not notes:
        return None
    path = notes[-1]                                  # the latest dated note
    try:
        rec = json.loads(path.read_text(encoding="utf-8"))
        fitted, src, step = rec["fitted_on"], rec["derived_from"], rec["step"]
    except (OSError, ValueError, KeyError, TypeError) as exc:
        why = getattr(exc, "strerror", None) or exc            # an OSError's own words give the file's full path
        return Derivation(path.name, {}, {}, {}, problem=f"{path.name} can't be read ({why})")
    d = dict(note=path.name, fitted_on=fitted, derived_from=src, step=step)
    own = (fingerprint or {}).get("sha256")
    if not own or own != fitted.get("sha256"):
        return Derivation(**d, problem=(f"{path.name} describes {str(fitted.get('sha256'))[:12]}, "
                                        f"but the export was fitted on {str(own)[:12]}"))
    source = source_file(export_dir, src.get("path"))
    if source is None:
        return Derivation(**d, problem=f"the source file {src.get('path')} isn't there to check against")
    raw = source.read_bytes()
    if sha256(raw) != src.get("sha256"):
        return Derivation(**d, problem=(f"{src.get('file')} has changed since the note was written "
                                        f"({sha256(raw)[:12]}, not {str(src.get('sha256'))[:12]})"))
    try:
        rebuilt = sha256(rebuild(raw, step))
    except (ValueError, TypeError) as exc:
        why = str(getattr(exc, "what", exc)).rstrip(".")          # one line, inside a sentence
        return Derivation(**d, problem=f"the recorded step can't be run ({why})")
    if rebuilt != fitted["sha256"]:
        return Derivation(**d, problem=(f"rebuilding {fitted.get('file')} from {src.get('file')} gives "
                                        f"{rebuilt[:12]}, not {fitted['sha256'][:12]}"))
    return Derivation(**d, source={"sha256": src["sha256"], "file": src.get("file")})


# ---------------------------------------------------------------- preprocessed inputs
#
# A fit on a preprocessed file (rows left out, columns added or dropped) read
# a different input, even when each change is sensible. A note beside the
# export (``data_preprocessing_<date>.json``) names the changes; it never makes
# the fit count as the same data. It only lets a comparison say what the
# input was and leave that fit out of same-data agreement.

PREPROCESSING_GLOB = "data_preprocessing_*.json"


@dataclass(frozen=True)
class Preprocessing:
    note: str
    fitted_on: dict
    derived_from: dict
    changes: tuple
    checked: bool                   # both fingerprints match the files they name
    problem: str | None = None

    def describe(self) -> str:
        return (f"a preprocessed version of {self.derived_from.get('file')} "
                f"({self.fitted_on.get('file')}): " + "; ".join(self.changes))


def check_preprocessing(export_dir: str | Path, fingerprint: dict | None) -> Preprocessing | None:
    """The export's recorded preprocessing, its fingerprints checked; None when it records none."""
    notes = sorted(Path(export_dir).glob(PREPROCESSING_GLOB))
    if not notes:
        return None
    path = notes[-1]
    try:
        rec = json.loads(path.read_text(encoding="utf-8"))
        fitted, src, changes = rec["fitted_on"], rec["derived_from"], tuple(rec["changes"])
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return Preprocessing(path.name, {}, {}, (), False, f"{path.name} can't be read ({exc})")
    d = dict(note=path.name, fitted_on=fitted, derived_from=src, changes=changes)
    own = (fingerprint or {}).get("sha256")
    if not own or own != fitted.get("sha256"):
        return Preprocessing(**d, checked=False, problem=(
            f"{path.name} describes {str(fitted.get('sha256'))[:12]}, but the export was fitted on {str(own)[:12]}"))
    source = source_file(export_dir, src.get("path"))
    if source is None or sha256(source.read_bytes()) != src.get("sha256"):
        return Preprocessing(**d, checked=False, problem=(
            f"the source file {src.get('path')} isn't there, or isn't the one the note names"))
    return Preprocessing(**d, checked=True)
