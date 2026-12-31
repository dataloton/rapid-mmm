"""Meridian's knots when a column is the same in every region: what init
writes, and what a fit says about a config that has a knot for every week."""

import csv
import json
import sys
import types

import pytest

from rapid_mmm import meridian_export as mx
from rapid_mmm import regions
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


def made(tmp_path, population=None, controls=("promo",), geo="geo", **columns):
    data = weekly(tmp_path / "weekly.csv", **columns)
    given = {"date": "date", "outcome": "revenue", "geo": geo, "channels": ["tv_spend"],
             "controls": list(controls), "population": population}
    init.create(data, given, tmp_path / "models")
    return json.loads((tmp_path / "models" / "configs" / "meridian.json").read_text(encoding="utf-8"))


def test_a_national_control_gets_a_knot_for_every_four_weeks(tmp_path):
    assert made(tmp_path)["model_spec"] == {"knots": 3}


def test_a_control_that_differs_in_one_region_and_week_leaves_the_knots_to_meridian(tmp_path):
    assert "model_spec" not in made(tmp_path, promo=lambda w, r: 1 if (w, r) == (5, 2) else 0)


def test_a_national_channel_counts_unless_real_populations_divide_it(tmp_path):
    flat = {"tv_spend": lambda w, r: 5 * w}
    one, two = tmp_path / "one", tmp_path / "two"
    one.mkdir(), two.mkdir()
    assert made(one, controls=(), **flat)["model_spec"] == {"knots": 3}
    assert "model_spec" not in made(two, controls=(), population="people", **flat)


def test_one_region_has_nothing_to_compare():
    rows = [{"geo": "all", "date": w, "promo": str(i % 2)} for i, w in enumerate(WEEKS)]
    assert regions.flat_for_meridian(rows, "geo", "date", ["promo"], [], None) == []


def test_national_data_keep_meridians_own_knots(tmp_path):
    data = weekly(tmp_path / "weekly.csv")
    lines = data.read_text(encoding="utf-8").splitlines()
    data.write_text("\n".join([lines[0], *(line for line in lines if ",east," in line)]) + "\n", encoding="utf-8")
    init.create(data, {"date": "date", "outcome": "revenue", "geo": None, "channels": ["tv_spend"],
                       "controls": ["promo"], "population": None}, tmp_path / "models")
    assert "model_spec" not in json.loads((tmp_path / "models" / "configs" / "meridian.json").read_text(encoding="utf-8"))


def test_a_budget_split_by_population_is_national(tmp_path):
    split = {"tv_spend": lambda w, r: (1 + w % 7) * (r + 1)}
    assert made(tmp_path, controls=(), population="people", **split)["model_spec"] == {"knots": 3}


def test_a_channel_is_measured_by_its_median_spend_as_in_meridian(tmp_path):
    """Split equally and rounded to the cent: 3e-4 of the column's spread, and 1e-5 of its median."""
    cents = {"tv_spend": lambda w, r: round((333.34 if r == 2 else 333.33) + 10 * (w % 5), 2)}
    assert made(tmp_path, controls=(), **cents)["model_spec"] == {"knots": 3}


def test_a_control_a_little_apart_in_every_region_leaves_the_knots_to_meridian(tmp_path):
    assert "model_spec" not in made(tmp_path, promo=lambda w, r: w % 3 + 0.001 * r)
    (tmp_path / "two").mkdir()
    assert made(tmp_path / "two", promo=lambda w, r: w % 3 + 0.00001 * r)["model_spec"] == {"knots": 3}


@pytest.mark.parametrize("weeks, knots", [(134, 33), (104, 26), (7, 2), (12, 3)])
def test_a_knot_for_every_four_weeks_and_never_fewer_than_two(weeks, knots):
    assert regions.fewer_knots(weeks) == knots


def test_a_column_that_never_changes_isnt_helped_by_fewer_knots(tmp_path):
    assert "model_spec" not in made(tmp_path, promo=lambda w, r: 0)


@pytest.mark.parametrize("cell", ["nan", "NaN", "inf"])
def test_a_cell_that_is_no_number_is_left_to_the_data_check(tmp_path, cell):
    assert made(tmp_path, promo=lambda w, r: cell if (w, r) == (4, 1) else w % 3)["model_spec"] == {"knots": 3}


def test_spaces_in_the_header_stop_nothing(tmp_path):
    data = weekly(tmp_path / "weekly.csv")
    data.write_text(data.read_text(encoding="utf-8").replace("date,geo,", "date, geo, ", 1), encoding="utf-8")
    init.create(data, {"date": "date", "outcome": "revenue", "geo": "geo", "channels": ["tv_spend"],
                       "controls": ["promo"], "population": None}, tmp_path / "models")


def test_a_column_that_only_changes_by_region_is_not_national(tmp_path):
    assert "model_spec" not in made(tmp_path, promo=lambda w, r: r)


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


def test_a_fit_names_the_column_and_the_knots_to_set(tmp_path, refused):
    config = made(tmp_path)
    del config["model_spec"]
    with pytest.raises(UserValueError) as stopped:
        mx.build_model(config)
    e = stopped.value
    assert e.what.startswith("promo is the same in every region") and "tv" not in e.what
    assert 'set "knots" to 3 under model_spec' in e.next_step


def test_a_fit_gives_meridians_words_when_the_column_is_of_another_kind(tmp_path, refused):
    refused["words"] = REFUSAL.replace("controls", "organic_media").replace("promo", "posts")
    config = made(tmp_path, promo=lambda w, r: w + r)
    with pytest.raises(UserValueError, match="a column is the same in every region.*organic_media.*posts"):
        mx.build_model(config)


def test_a_fit_names_the_yearly_terms_beside_the_column(tmp_path, refused, monkeypatch):
    config = made(tmp_path) | {"seasonal_controls": 1}
    with pytest.raises(UserValueError, match="promo, the yearly terms of seasonal_controls are the same in every region"):
        mx.build_model(config)


def test_another_refusal_is_left_as_it_is(tmp_path, refused):
    refused["words"] = "something else"
    with pytest.raises(ValueError, match="^something else$"):
        mx.build_model(made(tmp_path))
