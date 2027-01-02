"""A weekly CSV as a spreadsheet saves it (plain_csv.py): what the plain copy
changes, what is asked, and what is refused."""
from __future__ import annotations

import codecs
import csv
import io
import subprocess
import sys
from pathlib import Path

import pytest

from rapid_mmm import plain_csv
from rapid_mmm.errors import UserValueError

DATA = Path(__file__).resolve().parents[1] / "data"
FRENCH = ["Semaine", "Région", "Chiffre d'affaires", "Dépenses TV", "Dépenses vidéo", "Dépenses search",
          "Dépenses social", "Prix", "Jour férié"]
with (DATA / "business_f" / "weekly.csv").open(encoding="utf-8", newline="") as f:
    ROWS = list(csv.reader(f))[1:80]


def written(header, rows, separator=",", comma=False, end="\n") -> str:
    """The table as a spreadsheet writes it. ``comma``: in the numbers, which start at the third column."""
    out = io.StringIO(newline="")
    table = csv.writer(out, delimiter=separator, lineterminator=end)
    table.writerows([header, *([*row[:2], *(x.replace(".", ",") if comma else x for x in row[2:])] for row in rows)])
    return out.getvalue()


@pytest.fixture
def look(tmp_path):
    """Read these bytes, or this text, as the file weekly.csv."""
    def one(content: bytes | str) -> plain_csv.Sheet:
        raw = content if isinstance(content, bytes) else content.encode()
        file = tmp_path / "weekly.csv"
        file.write_bytes(raw)
        try:
            return plain_csv.look(file)
        finally:
            assert file.read_bytes() == raw
    return one


# ---------------------------------------------------------------- the same figures

@pytest.mark.parametrize("mark, encoding", [
    (codecs.BOM_UTF8, "utf-8"), (codecs.BOM_UTF16_LE, "utf-16-le"), (codecs.BOM_UTF16_BE, "utf-16-be")])
def test_a_file_that_says_how_it_is_saved_is_never_guessed(look, monkeypatch, mark, encoding):
    monkeypatch.setattr(plain_csv, "_guessed", lambda raw: pytest.fail("the file says it itself"))
    assert look(mark + written(FRENCH, ROWS).encode(encoding)).header == FRENCH


@pytest.mark.parametrize("encoding", ["utf-16-le", "utf-16-be"])
def test_utf_16_without_its_mark_is_known_by_its_zeros(look, encoding):
    """In plain English it is UTF-8 as well, with a NUL beside each letter."""
    sheet = look("date,revenue\n2023-01-02,1000\n".encode(encoding))
    assert (sheet.header, sheet.rows, sheet.changes) == (["date", "revenue"], [["2023-01-02", "1000"]], {"encoding": "UTF-16"})


@pytest.mark.parametrize("comma", [False, True], ids=["points", "commas"])
@pytest.mark.parametrize("separator, separators", [(",", None), (";", "semicolons"), ("\t", "tabs")],
                         ids=["comma", "semicolon", "tab"])
@pytest.mark.parametrize("encoding, called", [
    ("utf-8", None), ("utf-8-sig", None), ("cp1252", "Windows-1252"), ("utf-16", "UTF-16"), ("utf-16-be", "UTF-16")])
def test_however_it_is_saved_the_plain_copy_is_the_same(look, encoding, called, separator, separators, comma):
    mark = "\ufeff" if encoding == "utf-16-be" else ""
    sheet = look((mark + written(FRENCH, ROWS, separator, comma, "\r\n")).encode(encoding))
    assert sheet.comma == ("732465,70" if comma else None) and "commas" not in sheet.changes
    if comma:
        sheet = sheet.with_points()
    changes = {"encoding": called, "separator": separators, "commas": comma}
    assert sheet.changes == {what: how for what, how in changes.items() if how}
    assert sheet.comma is None and sheet.text == written(FRENCH, ROWS)


@pytest.mark.parametrize("sample", ["business_c", "business_d", "business_e", "business_f"])
def test_a_plain_file_needs_nothing(sample):
    file = DATA / sample / "weekly.csv"
    sheet = plain_csv.look(file)
    assert sheet.changes == {} and sheet.comma is None
    with file.open(encoding="utf-8", newline="") as f:
        assert [sheet.header, *sheet.rows] == list(csv.reader(f))


def test_spaces_around_a_name_go_and_the_ones_inside_stay(look):
    sheet = look("date , revenue,TV spend\n2023-01-02, 5,6\n")
    assert (sheet.header, sheet.changes) == (["date", "revenue", "TV spend"], {"names": True})
    assert sheet.text == "date,revenue,TV spend\n2023-01-02, 5,6\n"


@pytest.mark.parametrize("own, first", [("cp1250", "Tydzień"), ("cp1252", "Tydzieñ")])
def test_text_is_read_as_this_computer_writes_it(look, monkeypatch, own, first):
    """Several encodings read a short Polish file without a fault. Excel wrote
    it in its computer's own. Read on another one, a name can have a letter
    wrong, and never a figure."""
    monkeypatch.setattr(plain_csv, "_own_encoding", lambda: own)
    polish = ["Tydzień", "Region", "Przychód", "Wydatki łącznie"]
    sheet = look(written(polish, [row[:4] for row in ROWS], ";", True).encode("cp1250"))
    assert sheet.header[0] == first
    assert sheet.with_points().rows == [row[:4] for row in ROWS]


def test_this_computers_own_encoding_isnt_taken_where_it_reads_badly(look, monkeypatch):
    """A Greek file on a Russian computer."""
    monkeypatch.setattr(plain_csv, "_own_encoding", lambda: "cp1251")
    greek = "Εβδομάδα;Περιοχή;Έσοδα;Δαπάνη\n2023-01-02;Αθήνα;732465,70;1000,5\n2023-01-09;Πάτρα;73246,70;100,5\n"
    assert look(greek.encode("cp1253")).header == ["Εβδομάδα", "Περιοχή", "Έσοδα", "Δαπάνη"]


def test_the_encodings_are_only_looked_at_when_it_isnt_utf_8():
    """It takes a second to load."""
    code = ("import sys; from rapid_mmm import plain_csv; plain_csv.look(sys.argv[1]); "
            "print('charset_normalizer' in sys.modules, 'pandas' in sys.modules)")
    said = subprocess.run([sys.executable, "-c", code, str(DATA / "business_f" / "weekly.csv")],
                          capture_output=True, text=True, check=True, timeout=60).stdout
    assert said.split() == ["False", "False"]


# ---------------------------------------------------------------- commas in numbers

@pytest.mark.parametrize("cell, plain", [
    ("1,5", "1.5"), ("-0,25", "-0.25"), ("1,5E+3", "1.5E+3"), (" 12,50 ", "12.50"), ("1234,5", "1234.5")])
def test_a_comma_in_a_number_is_asked_about(look, cell, plain):
    sheet = look(f"date;region;revenue\n2023-01-02;Toronto, ON;7\n2023-01-09;Toronto, ON;{cell}\n")
    assert sheet.comma == cell.strip()
    assert sheet.with_points().rows == [["2023-01-02", "Toronto, ON", "7"], ["2023-01-09", "Toronto, ON", plain]]


@pytest.mark.parametrize("cell", ["1,234,567", "1.234,50", "1 234,50", "$1,50", "1,5%", "Toronto, ON", ",5", "5,", "a,1",
                                  "١,٥"])
def test_another_comma_isnt(look, cell):
    """Points in their place wouldn't make a number of it, so it stays for the check of the numbers to refuse."""
    sheet = look(f"date;region;revenue\n2023-01-02;x;{cell}\n")
    assert sheet.comma is None and sheet.with_points().rows == sheet.rows


# ---------------------------------------------------------------- dates

OTHER_FORMS = ["02/01/2023", "2.1.23", "2023/1/2", "2023-1-2", "2 Jan 2023", "02-janv.-23", "Jan 2, 2023", "1/2/2023 0:00"]


@pytest.mark.parametrize("given", OTHER_FORMS)
@pytest.mark.parametrize("guess", ["date", None])
def test_dates_in_another_form_are_refused(look, given, guess):
    with pytest.raises(UserValueError) as refused:
        look(f"date;region;revenue\n{given};x;5\n").date_column(guess)
    assert (refused.value.code, refused.value.values) == ("dates", {"given": given})


def test_a_file_with_both_problems_says_both(look):
    with pytest.raises(UserValueError) as refused:
        look("date;region;revenue\n02/01/2023;x;732465,70\n").date_column("date")
    assert refused.value.values == {"given": "02/01/2023", "number": "732465,70"}


@pytest.mark.parametrize("header, guess, found", [
    ("date;loaded", "date", "date"),               # another column of dates is nobody's business
    ("period;loaded", None, "period"),             # no name says so: its values do
    ("period;week", "week", "period"),             # the one that says so holds no dates
])
def test_the_weeks_column(look, header, guess, found):
    second = "3" if "week" in header else "02/01/2023"
    assert look(f"{header};revenue\n2023-01-02;{second};5\n2023-01-09 00:00:00;{second};6\n").date_column(guess) == found


def test_other_dates_dont_stand_in_for_the_weeks(look):
    """The dates to correct are the ones under the date's name, though another column's are fine."""
    with pytest.raises(UserValueError) as refused:
        look("date;loaded;revenue\n02/01/2023;2023-02-01;5\n").date_column("date")
    assert refused.value.values == {"given": "02/01/2023"}


def test_one_date_in_another_form_is_enough(look):
    with pytest.raises(UserValueError) as refused:
        look("date;x;revenue\n2023-01-02;1;5\n;1;5\n2023-01-16;1;5\n23/01/2023;1;5\n").date_column("date")
    assert refused.value.values == {"given": "23/01/2023"}


def test_without_a_date_somebody_has_to_say(look):
    assert look("period;revenue\nweek 1;5\n").date_column(None) is None


# ---------------------------------------------------------------- what the page shows of a column

@pytest.mark.parametrize("cells, shown", [
    (["0", "0", "5", "", "5", "7", "0", "9", "11"], ["5", "7", "9"]),
    (["0", "1", "0", "1"], ["0", "1"]),            # a holiday
    (["1", "0,0", "2", "3"], ["1", "2", "3"]),
    ([" on ", "on", "off"], ["on", "off"]),
    (["", " "], []),
    (["x" * 40, "y" * 41], ["x" * 40, "y" * 39 + "…"])])
def test_the_examples_are_the_first_three_that_say_something(look, cells, shown):
    sheet = look("date;x\n" + "".join(f"2023-01-02;{cell}\n" for cell in cells))
    assert sheet.examples(1) == shown


def test_a_column_with_neither_a_name_nor_a_value_isnt_one(look):
    sheet = look(",date,revenue,,\n1,2023-01-02,5,,\n2,2023-01-09,6,,\n")
    assert [sheet.header[i] for i in sheet.used()] == ["", "date", "revenue"]


# ---------------------------------------------------------------- what nothing can put right

@pytest.mark.parametrize("content, code, values", [
    ("\n \n", "empty", {"file": "weekly.csv"}),
    ("Weekly data 2023\n\ndate,revenue\n2023-01-02,5\n", "title", {}),
    ("Weekly data 2023;;\ndate;revenue;tv\n2023-01-02;5;6\n", "title", {}),
    ("date,revenue\n\n,\n", "rows", {"file": "weekly.csv"}),
    ("date,tv,tv \n2023-01-02,5,6\n", "twice", {"n": 2, "column": "tv"}),
    ('date,revenue\n2023-01-02,"5\n2023-01-09,6\n', "quote", {"file": "weekly.csv"}),
    ("date,revenue\n2023-01-02,5\n\n2023-01-16,6\n", "gap", {"row": 3}),
    ("date,revenue\n2023-01-02,5,564.17\n", "cells", {"row": 2, "separator": "comma"}),
    ("date;revenue\n2023-01-02;5;6\n", "cells", {"row": 2, "separator": "other"}),
    (bytes(range(256)) * 8, "text", {"file": "weekly.csv"}),
])
def test_what_no_choice_of_columns_could_put_right_is_refused(look, content, code, values):
    with pytest.raises(UserValueError) as refused:
        look(content)
    assert (refused.value.code, refused.value.values) == (code, values)
