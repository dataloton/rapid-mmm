"""Keyed fingerprints of the data a model was fitted on (0.12.2).

Every fit command writes ``data_profile.json`` beside its export, so a later
version can say which weeks and channels have changed since. Nothing reads
it yet. It holds names (weeks, regions, channels, columns) and fingerprints,
and no figure from the data.

A plain hash of one number can be guessed: with one national region, someone
holding the export could try likely amounts until one matched. So the
fingerprints are keyed hashes (HMAC, Krawczyk, Bellare and Canetti 1997;
RFC 2104) with SHA-256, cut to 128 bits as RFC 2104 allows. The key is a
secret that stays in rapid-mmm's user folder. It is never written to an
export, printed, or put in an error message.

A later version must work out the same fingerprints from new data, so what
is hashed (``_fingerprint``, ``_cell``) can't change without a new
``VERSION``. The week, the region and the columns are in the hashed text, so
new data can be cut down to an old profile's weeks and regions first.

Standard library only, so the server can use it.
"""

from __future__ import annotations

import csv
import datetime
import functools
import hashlib
import hmac
import io
import json
import os
import secrets
import time
from collections import defaultdict
from pathlib import Path

from .errors import UserFacingError, UserRuntimeError, UserValueError, user_data_dir
from .export_common import fingerprint_bytes, read_info
from .number_columns import is_number
from .textfiles import write_text

PROFILE = "data_profile.json"
SECRET_FILE = "fingerprint_secret.txt"
SECRET_BYTES = 32
VERSION = 1
METHOD = "HMAC-SHA256, first 128 bits"


# --------------------------------------------------------------- the secret

def secret_path() -> Path:
    """Where the secret is: a file of its own in the user folder."""
    return user_data_dir() / SECRET_FILE


def user_secret() -> bytes:
    """The user's secret, made the first time it is needed. A file that is
    there but can't be used is never replaced: older profiles need it."""
    path = secret_path()
    try:
        return _read_secret(path)
    except FileNotFoundError:
        pass
    new = secrets.token_bytes(SECRET_BYTES)
    try:
        # "x": never over a file another rapid-mmm program has just made.
        # 0o600: where the system has it, only the user can read the file.
        f = open(path, "xb", opener=functools.partial(os.open, mode=0o600))
    except FileExistsError:
        return _read_secret(path)
    try:
        with f:
            f.write(new.hex().encode("ascii") + b"\n")
    except BaseException:
        path.unlink(missing_ok=True)            # ours, and half a secret would never be replaced
        raise
    return new


def _read_secret(path: Path) -> bytes:
    """The secret in ``path``. FileNotFoundError when there is no file; any
    other trouble names the file, never what it holds."""
    try:
        text = path.read_bytes()
        for _ in range(5):
            if text:
                break
            time.sleep(0.1)                     # another program has made the file and is writing it
            text = path.read_bytes()
    except FileNotFoundError:
        raise
    except OSError as e:
        raise UserRuntimeError(
            what=f"the secret for the data fingerprints can't be read: {path} ({type(e).__name__}).",
            why="older fits' fingerprints need this secret, so rapid-mmm doesn't make a new one over it.",
            next_step="give your account permission to read the file, or put back a copy of it.") from None
    try:
        secret = bytes.fromhex(text.decode("utf-8-sig").strip())
    except ValueError:
        secret = b""
    if len(secret) != SECRET_BYTES:
        raise UserValueError(
            what=f"the secret for the data fingerprints is damaged: {path}.",
            why=(f"it should hold {SECRET_BYTES * 2} hexadecimal characters. Older fits' fingerprints need "
                 "the secret that was there, so rapid-mmm doesn't make a new one over it."),
            next_step=("put back a copy of the file. If there is none, delete it: the next fit makes a new "
                       "secret, and older fits can't be compared with later data week by week."))
    return secret


# --------------------------------------------------------- the fingerprints

def _fingerprint(secret: bytes, what: list, length: int = 32) -> str:
    text = json.dumps(what, ensure_ascii=False, separators=(",", ":"))
    return hmac.new(secret, text.encode("utf-8"), hashlib.sha256).hexdigest()[:length]


def _cell(value: str | None) -> list[str]:
    """A cell as it is hashed: a number by its value (0.00 is 0), text as it
    is, and an empty cell as neither."""
    text = (value or "").strip()
    if not text:
        return ["empty"]
    return ["number", repr(float(text) + 0.0)] if is_number(text) else ["text", text]   # + 0.0: no -0.0


def _week(value: str | None) -> str:
    """A row's week: the date without a time of day. A date written another
    way ("December 22, 2025") is kept whole, or its weeks would run together."""
    text = (value or "").strip()
    try:
        return datetime.date.fromisoformat(text[:10]).isoformat()
    except ValueError:
        return text


def _columns(config: dict, header: list[str]) -> dict:
    """Any engine's fit config as {date, region, outcome, spend: {channel: [columns]}}."""
    creatives = (config.get("creatives") or {}).get("spend_columns") or {}       # hb: {column: [channel, creative]}
    if config.get("channel_columns") or creatives:
        date, outcome = config.get("date_column", "date"), config.get("target_column", "y")
        region = config.get("geo_column")
        by_column = {**(config.get("channel_columns") or {}), **{c: pair[0] for c, pair in creatives.items()}}
    else:                                                            # Meridian, with its own default names
        coords = config.get("coord_to_columns") or {}
        date, outcome = coords.get("time", "time"), coords.get("kpi", "kpi")
        region = coords.get("geo", "geo")
        region = region if region in header else None                # it reads a file without one as national
        by_column = {**(config.get("media_spend_to_channel") or {}), **(config.get("rf_spend_to_channel") or {})}
    spend: dict[str, list[str]] = defaultdict(list)
    for column in sorted(by_column):
        spend[str(by_column[column])].append(column)
    return {"date": date, "region": region, "outcome": outcome, "spend": {ch: spend[ch] for ch in sorted(spend)}}


def profile(raw: bytes, config: dict, secret: bytes, name: str) -> dict:
    """The profile of a data file's bytes: one fingerprint per week and
    channel for spend, one per week for the outcome, each over every region,
    and one for all the other columns together. ``name``: the file's name."""
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline=""))
    header = [c for c in reader.fieldnames or [] if c is not None]
    cols = _columns(config, header)
    used = [cols["date"], cols["outcome"], *([cols["region"]] if cols["region"] else []),
            *(c for cs in cols["spend"].values() for c in cs)]
    missing = sorted(set(used) - set(header))
    if missing:
        raise UserValueError(
            what=f"{name} has no column {', '.join(missing)}.",
            why="the fit config names it, and the fingerprints are made per week, region and channel.",
            next_step="correct the column names in the fit config.")
    other = sorted(set(header) - set(used))
    spend: dict[str, dict[str, list]] = {ch: defaultdict(list) for ch in cols["spend"]}
    outcome: dict[str, list] = defaultdict(list)
    rest, regions = [], set()
    for row in reader:
        week = _week(row[cols["date"]])
        region = (row[cols["region"]] or "").strip() if cols["region"] else ""
        if region:
            regions.add(region)
        outcome[week].append([region, [_cell(row[cols["outcome"]])]])
        for ch, columns in cols["spend"].items():
            spend[ch][week].append([region, [_cell(row[c]) for c in columns]])
        rest.append([week, region, [_cell(row[c]) for c in other]])
    # Sorted, so the order of the file's rows doesn't matter. The week and the
    # channel are hashed too, so equal figures don't give equal fingerprints.
    return {
        "version": VERSION, "method": METHOD,
        "secret_label": _fingerprint(secret, ["label"], 16),
        "data_fingerprint": fingerprint_bytes(raw, name),
        "weeks": sorted(outcome), "regions": sorted(regions), "channels": list(cols["spend"]),
        "columns": {**cols, "other": other},
        "spend": {ch: {w: _fingerprint(secret, ["spend", ch, w, sorted(by[w])]) for w in sorted(by)}
                  for ch, by in spend.items()},
        "outcome": {w: _fingerprint(secret, ["outcome", w, sorted(outcome[w])]) for w in sorted(outcome)},
        "other_columns": _fingerprint(secret, ["other", other, sorted(rest)]),
    }


def read_data(config: dict, base_dir: str | Path | None = None) -> bytes | None:
    """The data file as it is just before a fit, for ``write_profile``
    after it: a fit can take hours, and the file can change meanwhile.
    ``base_dir``: the folder a relative ``csv_path`` is read from (hb: the
    config's; the others: the working folder). None when it can't be read;
    the fit then says why."""
    try:
        return (Path(base_dir or "") / config["csv_path"]).read_bytes()
    except (OSError, KeyError, TypeError):
        return None


def write_profile(out_dir: str | Path, config: dict, raw: bytes | None) -> Path | None:
    """After a fit: write the profile of its data (``raw``, from
    ``read_data`` before the fit) beside the export. The fit is done and
    saved by now, so nothing here may stop the command: without a profile
    it says why."""
    path = Path(out_dir) / PROFILE
    try:
        name = Path(config["csv_path"]).name
        info = read_info(out_dir) or {}
        # The export's fingerprint is taken after the sampling.
        recorded = (info.get("data_fingerprint") or {}).get("sha256")
        if raw is None or not recorded:
            raise UserValueError(
                what=f"{name} couldn't be read before the fit, or the export has no data fingerprint.",
                why="a profile must describe the data the model was fitted on.",
                next_step="check that the file can be read, then fit again.")
        if recorded != fingerprint_bytes(raw, name)["sha256"]:
            raise UserValueError(
                what=f"{name} changed while the model was being fitted.",
                why="the export records the file as it is now, and the model may have read it as it was before.",
                next_step="fit again, without changing the file until the fit has finished.")
        found = profile(raw, config, user_secret(), name)
        if info.get("fit_identity"):
            found["fit_identity"] = info["fit_identity"]            # lets a re-export of this fit keep it
        write_text(path, json.dumps(found, indent=1, ensure_ascii=False) + "\n")
        return path
    except Exception as e:                      # noqa: BLE001  (a finished fit is worth more than its profile)
        try:
            path.unlink(missing_ok=True)        # never half a profile
        except OSError:
            pass
        why = (" ".join(part[:1].upper() + part[1:] for part in (e.what, e.why, e.next_step))
               if isinstance(e, UserFacingError) else f"{type(e).__name__}: {e}")
        note = (f"Note: {PROFILE} not written, so a later version can't say which weeks of this fit's data "
                f"have changed. The fit and its export are complete. Reason: {why}")
        try:
            print(note)
        except UnicodeEncodeError:              # a column name the console can't show
            print(note.encode("ascii", "backslashreplace").decode("ascii"))
        return None
