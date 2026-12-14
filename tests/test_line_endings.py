"""Data files keep LF line endings in the repository and in every checkout,
whatever core.autocrlf says, and binary files are never converted.

Fingerprints normalise CRLF anyway (export_common.data_fingerprint,
derived_data.sha256), but tests and the wheel compare raw bytes, so a data
file must have the same bytes on Windows and on Linux. The received
originals under data/business_e/source/ are kept exactly as received
(``-text``) and are left out.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
RECEIVED = "data/business_e/source/"


def _git(*args: str) -> str:
    if shutil.which("git") is None or not (ROOT / ".git").exists():
        pytest.skip("not a git checkout: line-ending attributes can't be read")
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True,
                          check=True).stdout


def data_files() -> list[str]:
    """Data CSV and JSON files that are tracked or staged (the index): what
    a commit would hold. Untracked files are out of scope until added."""
    out = _git("ls-files", "--",
               "data/*.csv", "data/*.json", "src/rapid_mmm/*.csv", "src/rapid_mmm/*.json")
    return [p for p in out.splitlines() if p and not p.startswith(RECEIVED)]


def crlf_files(paths: list[str], root: Path = ROOT) -> list[str]:
    return [p for p in paths if (root / p).is_file() and b"\r\n" in (root / p).read_bytes()]


def test_data_files_have_lf_line_endings_in_the_working_copy():
    files = data_files()
    assert len(files) > 100
    assert crlf_files(files) == [], "data files with CRLF (rewrite only new files; see textfiles.py)"


def test_the_check_finds_a_crlf_file(tmp_path):
    (tmp_path / "a.json").write_bytes(b'{\r\n "x": 1\r\n}\r\n')
    (tmp_path / "b.json").write_bytes(b'{\n "x": 1\n}\n')
    assert crlf_files(["a.json", "b.json"], tmp_path) == ["a.json"]


def _attrs(paths: list[str]) -> dict[str, dict[str, str]]:
    out: dict[str, dict[str, str]] = {}
    for line in _git("check-attr", "text", "eol", "binary", "--", *paths).splitlines():
        path, attr, value = line.rsplit(": ", 2)
        out.setdefault(path, {})[attr] = value
    return out


def test_git_checks_out_data_as_lf_and_leaves_binaries_alone():
    """core.autocrlf can't turn LF into CRLF on checkout: eol=lf overrides it."""
    attrs = _attrs(["data/business_c/weekly.csv", "data/business_c/models.json",
                    "data/x/hb_model/posterior.npz", "docs/assets/x.gif", "docs/assets/x.png",
                    "src/rapid_mmm/report/fonts/x.ttf", RECEIVED + "x.csv"])
    for p in ("data/business_c/weekly.csv", "data/business_c/models.json"):
        assert attrs[p]["text"] == "set" and attrs[p]["eol"] == "lf", (p, attrs[p])
    for p in ("data/x/hb_model/posterior.npz", "docs/assets/x.gif", "docs/assets/x.png",
              "src/rapid_mmm/report/fonts/x.ttf"):
        assert attrs[p]["binary"] == "set" and attrs[p]["text"] == "unset", (p, attrs[p])
    assert attrs[RECEIVED + "x.csv"]["text"] == "unset"         # received bytes, as received
