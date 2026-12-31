"""Where the wizard keeps a data file chosen in the page.

A browser hands over a file's contents, never its path, and the configs need
a path. So the file is copied, byte for byte, into ``uploads/`` in the models
folder, and ``uploads/uploads.json`` records what it was: its name, its
SHA-256 and the date. The original is never touched, and no copy is ever
overwritten. A file that isn't plain CSV gets a second copy, which is.

Standard library only.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import unicodedata
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import BinaryIO, NamedTuple

from ..errors import InternalError, UserValueError
from ..textfiles import write_text

FOLDER = "uploads"
RECORDS = "uploads.json"
LONGEST_NAME = 120
CHUNK = 1024 * 1024

# Names Windows keeps for devices, whatever the ending: "nul.csv" is one.
RESERVED = {"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$",
            *(f"{port}{n}" for port in ("COM", "LPT") for n in "0123456789¹²³")}


class Stored(NamedTuple):
    path: Path                # the copy
    original: str             # the name it had
    sha256: str
    size: int                 # bytes
    read: object              # what ``store``'s ``read`` made of it


def safe_name(given: str) -> str:
    """The name to keep the copy under, or a refusal. It is only ever a file
    name: one that holds a folder or a drive is refused, not cut short."""
    name = unicodedata.normalize("NFC", given)
    if name.lower().endswith((".xlsx", ".xls", ".xlsm", ".xlsb")):
        raise UserValueError(
            code="xlsx", values={"file": name[:LONGEST_NAME]},
            what=f"{name[:LONGEST_NAME]!r} is an Excel workbook.",
            why="the wizard reads one CSV, and a workbook can hold several sheets, formulas and merged cells.",
            next_step="in Excel, open the sheet with the weekly data, choose File > Save As > CSV UTF-8, "
                      "and choose that file here.")
    if not name.lower().endswith(".csv") or name.lower() == ".csv":
        raise UserValueError(
            code="csv", values={"file": name[:LONGEST_NAME]},
            what=f"{name[:LONGEST_NAME]!r} isn't a CSV file.",
            why="the wizard takes a file whose name ends in .csv, with one row per week, or per week and region.",
            next_step="save the data as CSV and choose that file.")
    device = name.split(".")[0].rstrip(" ").upper()
    if (len(name) > LONGEST_NAME or name != name.strip() or name.startswith(".") or device in RESERVED
            or re.search(r'[<>:"/\\|?*]', name)
            or any(unicodedata.category(c).startswith("C") for c in name)):
        raise UserValueError(
            code="name", values={"file": name[:LONGEST_NAME]},
            what=f"The wizard can't keep a file under the name {name[:LONGEST_NAME]!r}.",
            why=(f'a name can\'t hold < > : " / \\ | ? * or invisible characters, start with a dot, be longer '
                 f"than {LONGEST_NAME} characters, or be one Windows reserves, such as CON or NUL."),
            next_step="rename the file, for example to weekly.csv, and choose it again.")
    return name


def _sha256(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def records(folder: Path) -> list[dict]:
    """What ``uploads.json`` lists, oldest first; empty when there is none."""
    path = folder / RECORDS
    if not path.is_file():
        return []
    try:
        listed = json.loads(path.read_text(encoding="utf-8"))["files"]
        if isinstance(listed, list) and all(isinstance(r, dict) for r in listed):
            return listed
    except (ValueError, KeyError, TypeError):
        pass
    raise UserValueError(
        code="json", values={"file": RECORDS},
        what=f"The wizard's list of uploaded files can't be read: {path}.",
        why="it isn't the JSON the wizard writes, so it was probably edited or cut short.",
        next_step="move that file somewhere else and choose your data file again. The copies beside it aren't touched.")


def store(models_folder: Path, given_name: str, stream: BinaryIO, size: int,
          read: Callable[[Path, str], object]) -> Stored:
    """Copy ``size`` bytes from ``stream`` into ``uploads/`` and record them.

    The copy is written under a temporary name, read back and compared with
    what arrived. Then ``read`` gets it, with the file's own name, and a file
    it refuses isn't kept. The same file again gives the copy already there;
    another file with the same name gets a number."""
    name = safe_name(given_name)
    if size == 0:
        raise UserValueError(
            code="empty", values={"file": name},
            what=f"{name!r} is empty.",
            why="it holds no bytes at all, not even a line of column names.",
            next_step="check the export that made it, then choose the file again.")
    folder = models_folder / FOLDER
    known = records(folder)                  # read first: a list we can't add to stops before the copy
    folder.mkdir(parents=True, exist_ok=True)
    temp = folder / f".upload-{secrets.token_hex(8)}.part"
    try:
        arrived, left = hashlib.sha256(), size
        with temp.open("xb") as out:
            while left:
                chunk = stream.read(min(CHUNK, left))
                if not chunk:
                    raise UserValueError(
                        code="cut", values={"file": name},
                        what=f"{name!r} didn't arrive whole: {size - left:,} of its {size:,} bytes.",
                        why="the page was closed or the connection stopped before the end, so nothing was kept.",
                        next_step="choose the file again.")
                arrived.update(chunk)
                out.write(chunk)
                left -= len(chunk)
        digest = arrived.hexdigest()
        if _sha256(temp) != digest:
            raise UserValueError(
                code="copy", values={"file": name},
                what=f"The copy of {name!r} isn't the same as the file that arrived, so it wasn't kept.",
                why="the disk gave back other bytes than were written to it, which a failing or full disk can do.",
                next_step="check the disk's free space, or start again with --out in a folder on another disk.")
        found = read(temp, name)
        path = _place(folder, name, temp, digest)
    finally:
        temp.unlink(missing_ok=True)
    _record(folder, known, path, digest, size, {"original": name})
    return Stored(path=path, original=name, sha256=digest, size=size, read=found)


def plain_copy(models_folder: Path, source: Path, text: str, changes: dict) -> Path:
    """Write the plain CSV of a file that isn't, for the engines, and record
    what was changed in it. ``source``: the file as it was chosen or named."""
    folder = models_folder / FOLDER
    known = records(folder)
    folder.mkdir(parents=True, exist_ok=True)
    temp = folder / f".upload-{secrets.token_hex(8)}.part"
    try:
        write_text(temp, text)
        digest = _sha256(temp)
        path = _place(folder, f"{source.stem[:LONGEST_NAME]}-converted.csv", temp, digest)
    finally:
        temp.unlink(missing_ok=True)
    _record(folder, known, path, digest, path.stat().st_size, {
        "converted_from": source.name if source.parent == folder else str(source), "changes": changes})
    return path


def _record(folder: Path, known: list[dict], path: Path, digest: str, size: int, about: dict) -> None:
    """Add a copy to ``uploads.json``, unless it is there already."""
    if any(r.get("file") == path.name and r.get("sha256") == digest for r in known):
        return
    known.append({"file": path.name, **about, "sha256": digest, "bytes": size, "date": date.today().isoformat()})
    draft = folder / f".{RECORDS}-{secrets.token_hex(8)}.part"
    write_text(draft, json.dumps({"files": known}, indent=2, ensure_ascii=False) + "\n")
    os.replace(draft, folder / RECORDS)


def _place(folder: Path, name: str, temp: Path, digest: str) -> Path:
    """Give the finished copy the first free name: weekly.csv, weekly-2.csv…
    A file already there with the same contents is used as it is."""
    stem, ending = name[:-4], name[-4:]
    for n in range(1, 10_000):
        path = folder / (name if n == 1 else f"{stem}-{n}{ending}")
        if path.is_file() and _sha256(path) == digest:
            return path
        if path.exists():
            continue
        try:
            path.open("xb").close()          # takes the name, or fails if another wizard just did
        except FileExistsError:
            continue
        try:
            os.replace(temp, path)
        except OSError:
            path.unlink(missing_ok=True)     # not an empty file under the data's name
            raise
        return path
    raise InternalError("no free name after 9,999 uploads of the same name")
