"""Numbers written as text ("1,234.50") are refused in three parts, naming
the column and the first bad value, on every path that reads the data.

Before, the awkward file from scripts/make_messy_data.py ended in "Something
went wrong inside Rapid MMM. This is a bug" on six paths (the data check,
diagnose_data, grade_models, the two design tools and the report), and
init accepted it without a word. Nothing guesses what the comma means.
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import shutil
from pathlib import Path

import pytest

from rapid_mmm import cli, errors, number_columns
from rapid_mmm.geo_data import GeoPanel
from rapid_mmm.models import DEFAULT_DATA_DIR

ROOT = Path(__file__).resolve().parents[1]
FIRST_BAD = "6,469.44"          # business C's first revenue value, with its thousands comma
ROLES = ["--date", "date", "--outcome", "revenue", "--geo", "geo",
         "--channels", "tv_spend", "search_spend", "social_spend", "--controls", "promo"]
SPEND = {"tv": "tv_spend", "search": "search_spend", "social": "social_spend"}


@pytest.fixture(scope="module")
def messy(tmp_path_factory) -> Path:
    spec = importlib.util.spec_from_file_location("make_messy_data", ROOT / "scripts" / "make_messy_data.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    out = tmp_path_factory.mktemp("messy")
    module.make(out)
    return out


@pytest.fixture
def text_numbers(messy, tmp_path) -> Path:
    folder = tmp_path / "my data"
    folder.mkdir()
    return Path(shutil.copy2(messy / "numbers_as_text.csv", folder / "weekly.csv"))


def call(*argv) -> tuple[int, str]:
    """(exit status, everything printed) through the guard the installed command uses."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        try:
            code = errors.cli_guard(lambda: cli.main([str(a) for a in argv]), "rapid-mmm")() or 0
        except SystemExit as stop:
            code = stop.code or 0
    return code, out.getvalue()


def refused(message: str, column: str = "revenue", value: str = FIRST_BAD) -> None:
    assert "Something went wrong" not in message and "Traceback" not in message
    for part in ("What happened:", "Why:", "What to do:"):
        assert part in message, message
    assert column in message and f'"{value}"' in message          # the column and the first bad value
    assert "plain numbers" in message                             # how to fix it
    assert "1234.50" in message


@pytest.mark.parametrize("value, ok", [
    ("1234.50", True), ("0", True), ("-12", True), (" 7 ", True), ("1e3", True), ("", True),
    ("1,234.50", False), ("1.234,50", False), ("£1234", False), ("1 234", False), ("12%", False),
    ("n/a", False), ("NA", False), ("1_000", False),
    ("١٢٣", False), ("１２", False), ("−5", False),   # other scripts' digits; U+2212
])
def test_what_counts_as_a_plain_number(value, ok):
    assert number_columns.is_number(value) is ok


def test_the_refusal_says_the_column_the_value_the_row_and_the_fix():
    with pytest.raises(errors.UserValueError) as e:
        number_columns.refuse("weekly.csv", "revenue", "1,234.50", row=2)
    refused(e.value.message, value="1,234.50")
    assert "row 2" in e.value.message
    assert "guess" in e.value.message                             # why it isn't converted


def test_the_geo_data_loader_refuses(text_numbers):
    with pytest.raises(errors.UserValueError) as e:
        GeoPanel.load(text_numbers, spend_columns=SPEND)
    refused(e.value.message)
    assert "row 2" in e.value.message


def test_the_geo_data_loader_refuses_an_empty_cell(tmp_path):
    lines = (DEFAULT_DATA_DIR / "weekly.csv").read_text(encoding="utf-8").splitlines()
    cells = lines[3].split(",")
    cells[4] = ""                                                  # tv_spend, third data row
    lines[3] = ",".join(cells)
    path = tmp_path / "weekly.csv"
    path.write_bytes(("\n".join(lines) + "\n").encode("utf-8"))
    with pytest.raises(errors.UserValueError) as e:
        GeoPanel.load(path, spend_columns=SPEND)
    assert "tv_spend" in e.value.message and "empty" in e.value.message and "row 4" in e.value.message


def test_the_data_check_refuses(text_numbers, tmp_path):
    from rapid_mmm.diagnose import diagnose
    config = tmp_path / "config.json"
    config.write_bytes(json.dumps({
        "csv_path": str(text_numbers), "date_column": "date", "target_column": "revenue",
        "geo_column": "geo", "control_columns": ["promo"],
        "channel_columns": {v: k for k, v in SPEND.items()}}).encode("utf-8"))
    with pytest.raises(errors.UserValueError) as e:
        diagnose(str(config))
    refused(e.value.message)
    code, out = call("check", config)
    assert code == 1
    refused(out)


def test_the_data_check_names_a_spend_column_too(tmp_path):
    lines = (DEFAULT_DATA_DIR / "weekly.csv").read_text(encoding="utf-8").splitlines()
    cells = lines[5].split(",")
    cells[5] = '"1,284.78"'                                        # search_spend, fifth data row
    lines[5] = ",".join(cells)
    data = tmp_path / "weekly.csv"
    data.write_bytes(("\n".join(lines) + "\n").encode("utf-8"))
    from rapid_mmm.diagnose import diagnose
    config = tmp_path / "config.json"
    config.write_bytes(json.dumps({
        "csv_path": str(data), "date_column": "date", "target_column": "revenue", "geo_column": "geo",
        "channel_columns": {v: k for k, v in SPEND.items()}}).encode("utf-8"))
    with pytest.raises(errors.UserValueError) as e:
        diagnose(str(config))
    refused(e.value.message, column="search_spend", value="1,284.78")
    assert "row 6" in e.value.message


def test_init_refuses_up_front_and_writes_nothing(text_numbers, tmp_path):
    out_dir = tmp_path / "models"
    code, out = call("init", text_numbers, *ROLES, "--out", out_dir)
    assert code == 1
    refused(out)
    assert not out_dir.exists()


def test_a_header_with_spaces_after_the_commas_is_still_checked(text_numbers, tmp_path):
    """init reads header cells without the spaces around them, so the number
    check must find the same columns: before, it matched none and passed."""
    lines = text_numbers.read_text(encoding="utf-8").splitlines()
    lines[0] = ", ".join(lines[0].split(","))
    text_numbers.write_bytes(("\n".join(lines) + "\n").encode("utf-8"))
    with pytest.raises(errors.UserValueError) as e:
        number_columns.check_file(text_numbers, ["revenue", "tv_spend"])
    refused(e.value.message)
    code, out = call("init", text_numbers, *ROLES, "--out", tmp_path / "models")
    assert code == 1 and not (tmp_path / "models").exists()
    refused(out)


def test_the_report_refuses_before_it_builds(text_numbers, tmp_path, monkeypatch):
    from rapid_mmm.cli import wrappers
    folder = text_numbers.parent
    (folder / "config.json").write_bytes(json.dumps({
        "csv_path": "weekly.csv", "date_column": "date", "target_column": "revenue", "geo_column": "geo",
        "channel_columns": {v: k for k, v in SPEND.items()}}).encode("utf-8"))
    run_file = folder / "report.json"
    run_file.write_bytes(json.dumps({"models": {}, "weekly_data": "weekly.csv",
                                     "config": "config.json"}).encode("utf-8"))
    monkeypatch.setattr(cli, "require_extra", lambda *a, **k: None)
    monkeypatch.setattr(wrappers, "_report", lambda: pytest.fail("the report was built"))
    code, out = call("report", run_file, "--out", tmp_path / "out")
    assert code == 1
    refused(out)


def test_a_file_of_plain_numbers_is_untouched_by_all_this(tmp_path):
    data = tmp_path / "weekly.csv"
    data.write_bytes((DEFAULT_DATA_DIR / "weekly.csv").read_bytes())
    number_columns.check_file(data, ["revenue", *SPEND.values()])   # no refusal
    panel = GeoPanel.load(data, spend_columns=SPEND)
    assert len(panel.dates) == 104 and len(panel.geos) == 16
