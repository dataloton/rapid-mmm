"""Who uses Rapid MMM: the answers to the wizard's first screen.

They are about the person, so they are kept in rapid-mmm's own folder on this
computer (``errors.user_data_dir``), never in the models folder, which is
often shared. Every answer is optional. The name and the email are for the
reports' "prepared by" line, the AI apps for the wizard's last screen.
Nothing sends any of it.
"""

from __future__ import annotations

import json
import os
import re
import secrets
from pathlib import Path

from ..errors import UserValueError, user_data_dir
from ..textfiles import write_text

FILE = "profile.json"
APPS = ("claude", "chatgpt", "gemini", "copilot", "cursor", "other", "none")
USES = ("desktop", "web", "both")
LONGEST = 200
EMAIL = r"[^\s@]+@[^\s@]+\.[^\s@]+"          # about.js checks with the same rule


def where() -> Path:
    return user_data_dir() / FILE


def read() -> dict:
    """The answers kept, blank where there are none. A file changed by hand
    never stops the wizard: an answer it can't use is blank too."""
    try:
        return _answers(json.loads(where().read_text(encoding="utf-8-sig")))
    except (OSError, ValueError, RecursionError):
        return _answers(None)


def save(given: object) -> dict:
    """Keep these answers in place of the ones kept before, and return them.
    With nothing to keep, there is no file either."""
    kept = _answers(given)
    if isinstance(given, dict) and _line(given.get("email")) != kept["email"]:
        raise UserValueError(
            what="this doesn't look like an email address.",
            why="reports show it beside your name, so it has to be one that people can write to.",
            next_step="correct it, or leave the field empty.")
    if not any(kept.values()):
        delete()
        return kept
    path = where()
    draft = path.with_name(f".{FILE}-{secrets.token_hex(8)}.part")
    try:
        write_text(draft, json.dumps(kept, indent=2, ensure_ascii=False) + "\n")
        os.replace(draft, path)
    finally:
        draft.unlink(missing_ok=True)
    return kept


def delete() -> None:
    where().unlink(missing_ok=True)


def _line(value: object) -> str:
    """One line of text, as a report can print it: no line breaks, control
    characters or halves of a character."""
    if not isinstance(value, str) or len(value) > LONGEST:
        return ""
    whole = value.encode("utf-8", "ignore").decode("utf-8")
    return " ".join(re.sub(r"[\x00-\x1f\x7f-\x9f]", " ", whole).split())


def _answers(given: object) -> dict:
    given = given if isinstance(given, dict) else {}
    email, apps, use = _line(given.get("email")), given.get("ai_apps"), given.get("ai_use")
    apps = [a for a in APPS if a in apps] if isinstance(apps, list) else []
    if "none" in apps:
        apps = ["none"]
    return {"name": _line(given.get("name")), "email": email if re.fullmatch(EMAIL, email) else "",
            "ai_apps": apps, "ai_use": use if use in USES and apps not in ([], ["none"]) else ""}
