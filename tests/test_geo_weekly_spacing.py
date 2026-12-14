"""The geo panel is weekly: dates a week apart, or it is refused.

The loader checked that every region has every date in the file, not that
the dates are a week apart. With four weeks missing for every region the
design tools read 100 rows as 100 consecutive weeks and said nothing: the
TV go-dark showed 95% assurance where the full history gives 80%. The data
check blocks the same file ("Dates are not weekly").
"""

from __future__ import annotations

import csv
import datetime
import importlib.util
import json
import re
import shutil
from pathlib import Path

import pytest

from rapid_mmm import errors
from rapid_mmm.geo_data import GeoPanel, load_workspace_panel
from rapid_mmm.models import DEFAULT_DATA_DIR

ROOT = Path(__file__).resolve().parents[1]
SPEND = {"tv": "tv_spend", "search": "search_spend", "social": "social_spend"}
CLEAN = DEFAULT_DATA_DIR / "weekly.csv"


@pytest.fixture(scope="module")
def messy(tmp_path_factory) -> Path:
    spec = importlib.util.spec_from_file_location("make_messy_data", ROOT / "scripts" / "make_messy_data.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    out = tmp_path_factory.mktemp("messy")
    module.make(out)
    return out


def dates_of(path: Path) -> list[str]:
    with path.open(encoding="utf-8", newline="") as f:
        return sorted({r["date"] for r in csv.DictReader(f)})


def three_parts(e: errors.UserFacingError) -> str:
    for part in ("What happened:", "Why:", "What to do:"):
        assert part in e.message, e.message
    return e.message


def test_missing_weeks_are_refused_with_the_first_gap_named(messy):
    path = messy / "missing_weeks.csv"
    have = dates_of(path)
    gone = sorted(set(dates_of(CLEAN)) - set(have))
    assert len(gone) == 4
    before = max(d for d in have if d < gone[0])
    after = min(d for d in have if d > gone[0])
    with pytest.raises(errors.UserValueError) as e:
        GeoPanel.load(path, spend_columns=SPEND)
    message = three_parts(e.value)
    assert before in message and after in message and "14 days" in message   # the first gap
    days = [datetime.date.fromisoformat(d) for d in have]
    gaps = sum((b - a).days != 7 for a, b in zip(days, days[1:]))            # neighbours gone make one gap
    assert 1 <= gaps <= 4
    assert f"in {gaps} place{'s' if gaps != 1 else ''};" in message
    assert "0 spend" not in message          # a missing week isn't filled in by guessing its spend


def test_an_iso_week_date_is_not_a_year_month_day_date(tmp_path):
    lines = CLEAN.read_text(encoding="utf-8").splitlines()
    first = lines[1][:10]
    out = [lines[0], *(f"2024-W27-1{x[10:]}" if x.startswith(first) else x for x in lines[1:])]
    path = tmp_path / "weekly.csv"
    path.write_bytes(("\n".join(out) + "\n").encode("utf-8"))
    with pytest.raises(errors.UserValueError) as e:
        GeoPanel.load(path, spend_columns=SPEND)
    assert 'the date "2024-W27-1"' in three_parts(e.value)


def test_the_design_tools_reach_that_refusal_through_the_workspace(messy, tmp_path):
    shutil.copy2(messy / "missing_weeks.csv", tmp_path / "weekly.csv")
    (tmp_path / "workspace.json").write_bytes(json.dumps({"geo_data": {
        "csv": "weekly.csv", "date_column": "date", "geo_column": "geo",
        "outcome_column": "revenue", "spend_columns": SPEND}}).encode("utf-8"))
    with pytest.raises(errors.UserValueError) as e:
        load_workspace_panel(tmp_path)
    assert "a week apart" in three_parts(e.value)


def test_a_date_that_isnt_year_month_day_is_refused(tmp_path):
    lines = CLEAN.read_text(encoding="utf-8").splitlines()
    out = [lines[0]]
    for line in lines[1:]:
        y, m, d = line[:10].split("-")
        out.append(f"{d}/{m}/{y}{line[10:]}")                  # 01/07/2024: sorts in the wrong order as text
    path = tmp_path / "weekly.csv"
    path.write_bytes(("\n".join(out) + "\n").encode("utf-8"))
    with pytest.raises(errors.UserValueError) as e:
        GeoPanel.load(path, spend_columns=SPEND)
    message = three_parts(e.value)
    named = re.search(r'the date "(\d\d/\d\d/\d{4})"', message)
    assert named and named.group(1) in {x[:10] for x in out[1:]}       # one of the file's own dates
    assert "YYYY-MM-DD" in message


def test_weekly_files_load_as_before(messy):
    clean = GeoPanel.load(CLEAN, spend_columns=SPEND)
    assert len(clean.dates) == 104
    shuffled = GeoPanel.load(messy / "unsorted_dates.csv", spend_columns=SPEND)
    assert (shuffled.dates, shuffled.geos, shuffled.outcome, shuffled.spend) == \
           (clean.dates, clean.geos, clean.outcome, clean.spend)
    short = GeoPanel.load(messy / "short_history.csv", spend_columns=SPEND)
    assert short.dates == clean.dates[-12:]                    # short is the design's business, not the loader's


def test_one_week_of_data_has_no_spacing_to_check(tmp_path):
    lines = CLEAN.read_text(encoding="utf-8").splitlines()
    first = lines[1][:10]
    path = tmp_path / "weekly.csv"
    path.write_bytes(("\n".join([lines[0], *(x for x in lines[1:] if x.startswith(first))]) + "\n").encode("utf-8"))
    assert GeoPanel.load(path, spend_columns=SPEND).dates == [first]
