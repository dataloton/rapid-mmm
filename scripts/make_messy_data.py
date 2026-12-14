"""Six awkward CSVs for the messy-data runs (v0.12, phase 2c). Synthetic only.

Each file is sample business C's weekly data (``data/business_c/weekly.csv``,
itself simulated: 16 regions, 104 weeks) with exactly one problem a real
file often has, so that when a command or tool does something wrong on a
file, the file's one problem is the cause:

- ``duplicate_dates.csv``: 8 region-weeks appear twice (the row repeated).
- ``unsorted_dates.csv``: the same rows in a shuffled order.
- ``missing_weeks.csv``: 4 weeks inside the history are absent for every
  region.
- ``numbers_as_text.csv``: revenue and spend written as text with
  thousands commas ("1,234.50"), as a spreadsheet export does.
- ``short_history.csv``: the last 12 weeks only.
- ``html_channel_name.csv``: the TV spend column is named ``<b>tv</b>``.

Fixed here and not to be changed after seeing what a tool does with the
files: ``SEED``, the counts (8 repeated rows, 4 missing weeks, 12 weeks)
and the column name. Only the first three files draw from the seed.

    python scripts/make_messy_data.py            # writes results/messy_data/
    python scripts/make_messy_data.py --out DIR

The CSVs are not committed (``results/`` is git-ignored); this script and
``tests/test_messy_data.py`` are. ``manifest.json`` records the seed, each
file's problem, its row count and its SHA-256. The source file is read,
never written.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "data" / "business_c" / "weekly.csv"
SOURCE_NAME = "data/business_c/weekly.csv"
DEFAULT_OUT = ROOT / "results" / "messy_data"

SEED = 20261214
REPEATED_ROWS = 8
MISSING_WEEKS = 4
SHORT_WEEKS = 12
NUMERIC = ("revenue", "tv_spend", "search_spend", "social_spend")
HTML_COLUMN = "tv_spend"
HTML_NAME = "<b>tv</b>"

FILES = {
    "duplicate_dates": f"{REPEATED_ROWS} region-weeks appear twice (the row repeated)",
    "unsorted_dates": "the same rows in a shuffled order",
    "missing_weeks": f"{MISSING_WEEKS} weeks inside the history are absent for every region",
    "numbers_as_text": 'revenue and spend are text with thousands commas ("1,234.50")',
    "short_history": f"the last {SHORT_WEEKS} weeks only",
    "html_channel_name": f"the {HTML_COLUMN} column is named {HTML_NAME}",
}


def read_source() -> tuple[list[str], list[list[str]]]:
    with SOURCE.open(encoding="utf-8", newline="") as f:
        header, *body = list(csv.reader(f))
    return header, body


def duplicate_dates(header, body, rng):
    picked = set(rng.sample(range(len(body)), REPEATED_ROWS))
    out = []
    for i, row in enumerate(body):
        out.append(row)
        if i in picked:
            out.append(list(row))
    return header, out


def unsorted_dates(header, body, rng):
    out = list(body)
    rng.shuffle(out)
    return header, out


def missing_weeks(header, body, rng):
    d = header.index("date")
    dates = sorted({row[d] for row in body})
    gone = set(rng.sample(dates[1:-1], MISSING_WEEKS))     # never the first or last week
    return header, [row for row in body if row[d] not in gone]


def numbers_as_text(header, body, rng):
    cols = [header.index(c) for c in NUMERIC]
    return header, [[f"{float(v):,.2f}" if i in cols else v for i, v in enumerate(row)]
                    for row in body]


def short_history(header, body, rng):
    d = header.index("date")
    keep = set(sorted({row[d] for row in body})[-SHORT_WEEKS:])
    return header, [row for row in body if row[d] in keep]


def html_channel_name(header, body, rng):
    return [HTML_NAME if c == HTML_COLUMN else c for c in header], body


MAKERS = {"duplicate_dates": duplicate_dates, "unsorted_dates": unsorted_dates,
          "missing_weeks": missing_weeks, "numbers_as_text": numbers_as_text,
          "short_history": short_history, "html_channel_name": html_channel_name}


def csv_bytes(header: list[str], body: list[list[str]]) -> bytes:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")       # LF on every system
    writer.writerow(header)
    writer.writerows(body)
    return buffer.getvalue().encode("utf-8")


def make(out: Path = DEFAULT_OUT) -> dict:
    """Write the six files and manifest.json into ``out``; returns the manifest."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    header, body = read_source()
    manifest = {"about": "Awkward copies of sample business C's weekly data, one problem each. "
                         "Made by scripts/make_messy_data.py; not real data.",
                "synthetic": True, "seed": SEED, "source": SOURCE_NAME,
                "source_sha256": hashlib.sha256(SOURCE.read_bytes()).hexdigest(), "files": {}}
    for index, (name, problem) in enumerate(FILES.items()):
        rng = random.Random(SEED + index)                  # each file's draws are its own
        new_header, new_body = MAKERS[name](list(header), [list(r) for r in body], rng)
        data = csv_bytes(new_header, new_body)
        (out / f"{name}.csv").write_bytes(data)
        manifest["files"][f"{name}.csv"] = {"problem": problem, "rows": len(new_body),
                                            "sha256": hashlib.sha256(data).hexdigest()}
    (out / "manifest.json").write_bytes((json.dumps(manifest, indent=2) + "\n").encode("utf-8"))
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Write six awkward CSVs, one problem each.")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="folder to write into")
    args = parser.parse_args(argv)
    manifest = make(args.out)
    for name, entry in manifest["files"].items():
        print(f"{name}: {entry['rows']} rows; {entry['problem']}")
    print(f"Written to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
