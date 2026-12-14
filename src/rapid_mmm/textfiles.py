"""Every text file rapid-mmm writes goes through here: UTF-8 with LF line
endings on every platform.

On Windows, ``Path.write_text`` and ``open(..., "w")`` turn each "\\n" into
CRLF unless ``newline="\\n"`` is passed, so the same export written on
Windows and on Linux would differ byte for byte. ``tests/test_text_writes.py``
fails on any text write in the package that doesn't use these two functions.

Only new writes change: files already written (registry records, exports)
are never rewritten to convert them. Readers that hash a file normalise CRLF
to LF first (``export_common.data_fingerprint``, ``derived_data.sha256``).
"""

from __future__ import annotations

from pathlib import Path
from typing import IO


def write_text(path: str | Path, text: str) -> None:
    """Write ``text`` to ``path`` as UTF-8 with LF line endings."""
    Path(path).write_text(text, encoding="utf-8", newline="\n")


def open_text(path: str | Path) -> IO[str]:
    """Open ``path`` for writing text, UTF-8 with LF line endings. A
    ``csv.writer`` on it must pass ``lineterminator="\\n"`` (its default is
    CRLF, which this mode writes as is)."""
    return Path(path).open("w", encoding="utf-8", newline="\n")
