"""scripts/make_messy_data.py: six awkward CSVs, each business C's weekly
data with one problem, for running every data-reading path against.

The generator is committed; its CSVs are not (they are written to a
git-ignored folder). These tests hold that it is repeatable and that each
file has its one problem and nothing else.
"""

from __future__ import annotations

import csv
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "make_messy_data.py"
SOURCE = ROOT / "data" / "business_c" / "weekly.csv"
NUMERIC = ("revenue", "tv_spend", "search_spend", "social_spend")


@pytest.fixture(scope="module")
def messy():
    spec = importlib.util.spec_from_file_location("make_messy_data", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def made(messy, tmp_path_factory):
    out = tmp_path_factory.mktemp("messy")
    messy.make(out)
    return out


def rows(path: Path) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def key(r: dict) -> tuple[str, str]:
    return r["date"], r["geo"]


@pytest.fixture(scope="module")
def source() -> list[dict]:
    return rows(SOURCE)


def test_it_writes_the_six_files_and_a_manifest_and_is_repeatable(messy, made, tmp_path):
    names = sorted(p.name for p in made.iterdir())
    assert names == sorted([*(f"{n}.csv" for n in messy.FILES), "manifest.json"])
    assert len(messy.FILES) == 6
    messy.make(tmp_path)
    for name in names:
        assert (tmp_path / name).read_bytes() == (made / name).read_bytes(), name
        assert b"\r" not in (made / name).read_bytes(), name
    manifest = json.loads((made / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["seed"] == messy.SEED and manifest["synthetic"] is True
    assert set(manifest["files"]) == {f"{n}.csv" for n in messy.FILES}
    assert "Users" not in json.dumps(manifest)             # no path from this computer


def test_the_source_is_never_changed(messy, tmp_path):
    before = SOURCE.read_bytes()
    messy.make(tmp_path)
    assert SOURCE.read_bytes() == before


def test_duplicate_dates_repeats_some_rows_and_changes_nothing_else(made, source):
    got = rows(made / "duplicate_dates.csv")
    extra = len(got) - len(source)
    assert extra == 8
    keys = [key(r) for r in got]
    assert len(set(keys)) == len(source)                   # every original region-week is there
    repeated = {k for k in keys if keys.count(k) > 1}
    assert len(repeated) == extra and all(keys.count(k) == 2 for k in repeated)
    assert [r for i, r in enumerate(got) if key(r) not in keys[:i]] == source   # first copies, in order


def test_unsorted_dates_has_the_same_rows_in_another_order(made, source):
    got = rows(made / "unsorted_dates.csv")
    assert got != source
    assert sorted(got, key=key) == sorted(source, key=key)
    assert [r["date"] for r in got] != sorted(r["date"] for r in got)


def test_missing_weeks_drops_whole_weeks_inside_the_history(made, source):
    got = rows(made / "missing_weeks.csv")
    dates = sorted({r["date"] for r in source})
    gone = sorted(set(dates) - {r["date"] for r in got})
    assert len(gone) == 4
    assert dates[0] not in gone and dates[-1] not in gone  # the history still starts and ends the same
    assert got == [r for r in source if r["date"] not in gone]


def test_numbers_as_text_writes_the_same_numbers_with_thousands_commas(made, source):
    got = rows(made / "numbers_as_text.csv")
    assert len(got) == len(source)
    assert any("," in r["revenue"] for r in got)
    for a, b in zip(got, source):
        assert key(a) == key(b) and a["promo"] == b["promo"]
        for col in NUMERIC:
            assert float(a[col].replace(",", "")) == float(b[col]), (key(b), col)
            assert a[col] == f"{float(b[col]):,.2f}"
    raw = (made / "numbers_as_text.csv").read_text(encoding="utf-8")
    assert '"1,' in raw or '"2,' in raw                    # quoted, so the file is still valid CSV


def test_short_history_is_the_last_twelve_weeks(made, source):
    got = rows(made / "short_history.csv")
    dates = sorted({r["date"] for r in source})
    assert sorted({r["date"] for r in got}) == dates[-12:]
    assert got == [r for r in source if r["date"] in dates[-12:]]


def test_html_channel_name_renames_one_column_only(made, source, messy):
    got = rows(made / "html_channel_name.csv")
    assert messy.HTML_NAME == "<b>tv</b>"
    assert list(got[0]) == [messy.HTML_NAME if c == "tv_spend" else c for c in source[0]]
    assert [{("tv_spend" if c == messy.HTML_NAME else c): v for c, v in r.items()} for r in got] == source
