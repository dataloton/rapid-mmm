"""A registered test calibrates a model only when it measured the same thing:
its outcome, currency and source are compared with the fit's (v0.12 audit).
An orders test in euros used to calibrate a revenue model in dollars."""

from __future__ import annotations

import pytest

from rapid_mmm import outcomes, registry
from test_calibrate import _pull, workspace  # noqa: F401  (a fixture)
from test_registry import go_dark

REVENUE = {"target_column": "revenue"}


def put(ws, **kw):
    registry.register(ws / "experiments", go_dark(id="other", **kw))


def ids(rec):
    return {u["id"] for u in rec["used"]}


def note(rec, test="other"):
    return " ".join(n for n in rec["notes"] if test in n)


@pytest.mark.parametrize("engine", ["hb", "pymc", "robyn"])
def test_a_test_on_orders_doesnt_calibrate_a_revenue_model(workspace, engine):  # noqa: F811
    put(workspace, outcome="orders")
    _, rec = _pull(engine, workspace, **REVENUE)
    assert "other" not in ids(rec) and "c-tv-go-dark" in ids(rec)
    assert "orders" in note(rec) and "revenue" in note(rec) and "not used" in note(rec)


def test_meridian_compares_its_kpi_column(workspace):  # noqa: F811
    put(workspace, outcome="orders")
    cols = {"time": "week", "geo": "geo", "kpi": "revenue"}
    _, rec = _pull("meridian", workspace, kpi_type="revenue", coord_to_columns=cols,
                   calibration_method="lift_over_spend")
    assert ids(rec) == {"c-tv-go-dark"} and "not used" in note(rec)


def test_a_revenue_test_doesnt_calibrate_an_orders_model(workspace):  # noqa: F811
    _, rec = _pull("hb", workspace, target_column="orders")
    assert "c-tv-go-dark" not in ids(rec) and "not used" in note(rec, "c-tv-go-dark")
    # The 2x2 record names no outcome, so it is used and said.
    assert "names no outcome" in note(rec, "c-tv-search-factorial")


def test_a_test_in_another_currency_isnt_used(workspace):  # noqa: F811
    put(workspace, currency="EUR")
    _, rec = _pull("hb", workspace, **REVENUE, currency="usd")
    assert "other" not in ids(rec) and "EUR" in note(rec) and "not used" in note(rec)
    assert "c-tv-go-dark" in ids(rec)                       # USD, whatever the case


def test_a_currency_that_cant_be_compared_is_said(workspace):  # noqa: F811
    put(workspace, currency="EUR")
    _, rec = _pull("hb", workspace, **REVENUE)
    assert "other" in ids(rec)
    assert "EUR" in note(rec) and "names no currency" in note(rec)


def test_a_simulated_test_is_said_and_refused_for_real_data(workspace):  # noqa: F811
    put(workspace, source="simulated")
    _, rec = _pull("hb", workspace, **REVENUE)
    assert "other" in ids(rec) and "simulated" in note(rec)
    _, rec = _pull("hb", workspace, **REVENUE, data_source="real")
    assert "other" not in ids(rec) and "not used" in note(rec)
    _, rec = _pull("hb", workspace, **REVENUE, data_source="simulated")
    assert "other" in ids(rec) and "simulated" not in note(rec)
    put(workspace, source="real")
    _, rec = _pull("hb", workspace, **REVENUE, data_source="simulated")
    assert "other" not in ids(rec) and "real" in note(rec)


def test_an_unknown_data_source_is_refused(workspace):  # noqa: F811
    with pytest.raises(ValueError, match="data_source"):
        _pull("hb", workspace, **REVENUE, data_source="Real data")


def test_a_calibrated_fit_stops_when_every_test_measured_something_else(workspace):  # noqa: F811
    with pytest.raises(ValueError) as e:
        _pull("robyn", workspace, target_column="orders", experiments="auto")
    assert "orders" in e.value.why


@pytest.mark.parametrize("name, kind", [
    ("revenue", "money"), ("net_revenue", "money"), ("Order Value", "money"), ("sales_usd", "money"),
    ("orders", "count"), ("conversions", "count"), ("units_sold", "count"), ("New-Customers", "count"),
    ("sales", None), ("kpi", None), ("y", None), (None, None)])
def test_what_an_outcomes_name_says(name, kind):
    assert outcomes.kind(name) == kind


@pytest.mark.parametrize("a, b, want", [
    ("revenue", "Revenue", "same"), ("orders", "orders", "same"), ("revenue", "total_revenue", "same"),
    ("revenue", "orders", "different"), ("orders", "signups", "different"),
    ("revenue", "sales", "unknown"), ("sales", "sales", "same"), (None, "revenue", "unknown"),
    # The same thing counted under two names, or a count of nobody says what.
    ("orders", "order_count", "unknown"), ("units", "units_sold", "unknown"), ("orders", "volume", "unknown"),
    ("orders", "kpi_value", "unknown"), ("revenue", "sales_value", "same")])
def test_comparing_two_outcomes(a, b, want):
    assert outcomes.compare(a, b) == want


@pytest.mark.parametrize("test, kind, want", [
    ("orders", "count", "unknown"),         # a count, but of what?
    ("revenue", "count", "different"), ("orders", "money", "different"), ("revenue", "money", "same")])
def test_a_stated_kind_is_used_when_the_name_says_nothing(test, kind, want):
    """Meridian's kpi_type says that "kpi" is a count, not what it counts."""
    assert outcomes.compare(test, "kpi", kind) == want


def measured(outcome, theirs, **kw):
    return registry.measured_for({"outcome": outcome, "currency": kw.pop("cur", "USD"), "source": "real"},
                                 {"outcome": theirs, "currency": "USD", **kw})


def test_an_old_revenue_label_is_explained():
    """Tools before 0.12 wrote "revenue" whatever the data held."""
    why, _ = measured("revenue", "orders")
    assert "before 0.12" in why and "analyse it again" in why
    assert "before 0.12" not in measured("signups", "orders")[0]


def test_two_money_names_are_used_and_said():
    why, unsure = measured("online_revenue", "store_revenue")
    assert why is None and "online_revenue" in unsure[0] and "same sales" in unsure[0]
    assert measured("revenue", "Revenue") == (None, [])


def test_a_currency_symbol_is_never_another_currency():
    why, unsure = measured("revenue", "revenue", cur="$")
    assert why is None and "three-letter" in unsure[0]
    assert "EUR" in measured("revenue", "revenue", cur="EUR")[0]


def test_a_config_without_an_outcome_column_is_unknown_not_revenue(workspace):  # noqa: F811
    put(workspace, outcome="orders")
    _, rec = _pull("hb", workspace)
    assert "other" in ids(rec) and "can't tell" in note(rec)

