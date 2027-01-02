"""What a Meridian fit says when a column is the same in every region and the
config has a knot for every week, and which columns count as the same."""

import csv
import json
import sys
import types

import pytest

from rapid_mmm import data_file, regions
from rapid_mmm import meridian_export as mx
from rapid_mmm.cli import init
from rapid_mmm.errors import UserValueError

WEEKS = [f"2024-{m:02d}-{d:02d}" for m, d in [(1, 1), (1, 8), (1, 15), (1, 22), (1, 29), (2, 5), (2, 12), (2, 19),
                                             (2, 26), (3, 4), (3, 11), (3, 18)]]
REFUSAL = ("The following controls variables do not vary across geos, making a model with n_knots=n_time "
           "unidentifiable: ['promo'].")


def weekly(path, **columns):
    """Three regions, twelve weeks. A column is a function of the week's and the region's number."""
    given = {"revenue": lambda w, r: 1000 + 10 * w + r, "tv_spend": lambda w, r: 5 * w + r,
             "promo": lambda w, r: w % 3, "people": lambda w, r: 100 * (r + 1), **columns}
    with open(path, "w", newline="", encoding="utf-8") as f:
        out = csv.writer(f, lineterminator="\n")
        out.writerow(["date", "geo", *given])
        for w, week in enumerate(WEEKS):
            for r, region in enumerate(("east", "north", "west")):
                out.writerow([week, region, *(fn(w, r) for fn in given.values())])
    return path


def same(tmp_path, population=None, **columns):
    """The columns found the same in every region, of a control and a channel."""
    rows = data_file.records(weekly(tmp_path / "weekly.csv", **columns), "date")
    return regions.flat_for_meridian(rows, "geo", "date", ["promo"], ["tv_spend"], population)


def test_a_national_control_is_the_same_in_every_region(tmp_path):
    assert same(tmp_path) == ["promo"]


def test_one_region_and_week_apart_is_enough_to_differ(tmp_path):
    assert same(tmp_path, promo=lambda w, r: 1 if (w, r) == (5, 2) else 0) == []


def test_a_national_channel_counts_unless_real_populations_divide_it(tmp_path):
    flat = {"promo": lambda w, r: w + r, "tv_spend": lambda w, r: 5 * w}
    assert same(tmp_path, **flat) == ["tv_spend"]
    assert same(tmp_path, population="people", **flat) == []


def test_a_budget_split_by_population_is_the_same_per_person(tmp_path):
    """The amounts themselves differ, so its name says per person."""
    assert same(tmp_path, population="people", tv_spend=lambda w, r: (1 + w % 7) * (r + 1)) == ["promo", "tv_spend per person"]


def test_one_region_has_nothing_to_compare():
    rows = [{"geo": "all", "date": w, "promo": str(i % 2)} for i, w in enumerate(WEEKS)]
    assert regions.flat_for_meridian(rows, "geo", "date", ["promo"], [], None) == []


def test_a_channel_is_measured_by_its_median_spend_as_in_meridian(tmp_path):
    """Split equally and rounded to the cent: 3e-4 of the column's spread, and 1e-5 of its median."""
    cents = {"tv_spend": lambda w, r: round((333.34 if r == 2 else 333.33) + 10 * (w % 5), 2)}
    assert same(tmp_path, promo=lambda w, r: w + r, **cents) == ["tv_spend"]


def test_a_control_a_little_apart_in_every_region_differs(tmp_path):
    assert same(tmp_path, promo=lambda w, r: w % 3 + 0.001 * r) == []
    assert same(tmp_path, promo=lambda w, r: w % 3 + 0.00001 * r) == ["promo"]


def test_a_price_is_measured_by_its_own_swings_and_not_by_its_level(tmp_path):
    """Prices around 100 that differ by 0.002 between regions: little beside 100, and much beside their own swings."""
    assert same(tmp_path, promo=lambda w, r: round(100 + 0.01 * (w % 3) + 0.002 * r, 3)) == []


@pytest.mark.parametrize("nobody", ["0", ""])
def test_a_region_without_people_leaves_the_channels_out(tmp_path, nobody):
    """Meridian can't scale that region's spend, so it refuses the control alone."""
    assert same(tmp_path, population="people", people=lambda w, r: nobody if r else 1, tv_spend=lambda w, r: 5 * w) == ["promo"]


def test_a_population_that_grows_counts_by_its_average_as_in_meridian(tmp_path):
    def people(w, r):
        return "" if (w, r) == (4, 1) else 100 * (r + 1) + 10 * r * (w % 2)
    average = {0: 100, 1: (5 * 200 + 6 * 210) / 11, 2: 310}
    flat = {"people": people, "promo": lambda w, r: w + r}
    assert same(tmp_path, population="people", tv_spend=lambda w, r: (1 + w % 7) * average[r],
                **flat) == ["tv_spend per person"]
    assert same(tmp_path, population="people", tv_spend=lambda w, r: (1 + w % 7) * (100 * (r + 1) + 10 * r * (w % 2)),
                **flat) == []


def test_a_channel_that_is_off_most_weeks_still_counts(tmp_path):
    """Its median week has no spend, so the scale comes from the weeks that have some."""
    assert same(tmp_path, promo=lambda w, r: w + r, tv_spend=lambda w, r: 500 + w if w < 4 else 0) == ["tv_spend"]


@pytest.mark.parametrize("column", ["promo", "tv_spend"])
def test_a_column_that_never_changes_isnt_named(tmp_path, column):
    assert same(tmp_path, **{"promo": lambda w, r: w + r, column: lambda w, r: 5}) == []


def test_a_column_that_only_changes_by_region_isnt_national(tmp_path):
    assert same(tmp_path, promo=lambda w, r: r) == []


@pytest.mark.parametrize("cell", ["nan", "NaN", "inf", ""])
def test_a_cell_that_is_no_number_is_left_to_the_data_check(tmp_path, cell):
    assert same(tmp_path, promo=lambda w, r: cell if (w, r) == (4, 1) else w % 3) == ["promo"]


@pytest.fixture
def refused(monkeypatch):
    """Meridian's modules, standing in, with a model that refuses in the words given."""
    said = {"words": REFUSAL}

    def build(**_):
        raise ValueError(said["words"])
    loaded = types.SimpleNamespace(geo=types.SimpleNamespace(values=["east", "north", "west"]),
                                   time=types.SimpleNamespace(values=WEEKS))
    load = types.SimpleNamespace(CoordToColumns=lambda **k: k,
                                 DataFrameDataLoader=lambda *a, **k: types.SimpleNamespace(load=lambda: loaded))
    for name, module in {"meridian": {}, "meridian.data": {"load": load}, "meridian.model": {
            "model": types.SimpleNamespace(Meridian=build), "spec": types.SimpleNamespace(ModelSpec=dict)}}.items():
        monkeypatch.setitem(sys.modules, name, types.SimpleNamespace(**module))
    monkeypatch.setattr(mx, "require_extra", lambda *a: None)
    return said


def made(tmp_path, people_in=None, **columns):
    """Meridian's config as init writes it, which leaves the knots to Meridian."""
    init.create(weekly(tmp_path / "weekly.csv", **columns),
                {"date": "date", "outcome": "revenue", "geo": "geo", "channels": ["tv_spend"], "controls": ["promo"],
                 "population": people_in}, tmp_path / "models")
    return json.loads((tmp_path / "models" / "configs" / "meridian.json").read_text(encoding="utf-8"))


def test_a_fit_names_the_column_and_recommends_no_number_of_knots(tmp_path, refused):
    with pytest.raises(UserValueError) as stopped:
        mx.build_model(made(tmp_path))
    e = stopped.value
    assert e.what == ("promo is the same in every region, and this config gives Meridian a knot for every week.")
    assert e.next_step == ('in the fit config, set "knots" under "model_spec" to a number below the 12 weeks in the data, '
                           "and add \"model_spec\" if it isn't there. Then run this again. No number is tested well enough to "
                           "recommend yet, so check the model's health after the fit.")


def test_a_fit_counts_the_spend_per_person_as_meridian_does(tmp_path, refused):
    config = made(tmp_path, people_in="people", tv_spend=lambda w, r: (1 + w % 7) * (r + 1))
    with pytest.raises(UserValueError, match="happened: promo, tv_spend per person are the same in every region"):
        mx.build_model(config)


def test_a_fit_reads_a_population_column_that_the_config_doesnt_name(tmp_path, refused):
    """Meridian takes a column with that name by itself."""
    config = made(tmp_path, people_in="population", population=lambda w, r: 100 * (r + 1), promo=lambda w, r: w + r,
                  tv_spend=lambda w, r: (1 + w % 7) * (r + 1))
    del config["coord_to_columns"]["population"]
    with pytest.raises(UserValueError, match="happened: tv_spend per person is the same in every region"):
        mx.build_model(config)


def test_a_fit_gives_meridians_words_when_the_column_is_of_another_kind(tmp_path, refused):
    refused["words"] = REFUSAL.replace("controls", "organic_media").replace("promo", "posts")
    config = made(tmp_path, promo=lambda w, r: w + r)
    with pytest.raises(UserValueError, match="happened: Meridian counts a column as the same in every region.*organic_media.*posts"):
        mx.build_model(config)


def test_a_fit_names_the_yearly_terms_beside_the_column(tmp_path, refused):
    config = made(tmp_path) | {"seasonal_controls": 1}
    with pytest.raises(UserValueError, match="happened: promo, the yearly terms of seasonal_controls are the same in every region"):
        mx.build_model(config)


def test_a_fit_names_the_yearly_terms_alone(tmp_path, refused):
    config = made(tmp_path, promo=lambda w, r: w + r) | {"seasonal_controls": 1}
    with pytest.raises(UserValueError, match="happened: the yearly terms of seasonal_controls are the same in every region"):
        mx.build_model(config)


def test_another_refusal_is_left_as_it_is(tmp_path, refused):
    refused["words"] = "something else"
    with pytest.raises(ValueError, match="^something else$"):
        mx.build_model(made(tmp_path))
