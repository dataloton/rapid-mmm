"""What the test planner and get_channel_roi say of a count, such as orders
(issue 176), and what the planner says of models that count different things
(issue 185) or are in different currencies (issue 186).

Nobody told the models what one order is worth, so the spend a test changes
can't be taken off the orders it changes: there is no net figure and no
ranking by cost. Nor is 1 the break-even of orders per unit of spend. The
budget tools follow the same rule (tests/test_outcomes.py).

An average of revenue and orders is neither, so the planner refuses models of
both. It says when nothing tells whether two outcomes are the same. Regional
data that counts something else can't show how clearly a test would answer.
"""

from __future__ import annotations

import json
import re
from contextlib import nullcontext
from dataclasses import replace

import pytest

from rapid_mmm import recommend
from rapid_mmm.design import design_experiment
from rapid_mmm.errors import UserValueError
from rapid_mmm.geo_data import GeoPanel, load_workspace_panel
from rapid_mmm.recommend import recommend_next_measurement
from rapid_mmm.results import MMMResults
from test_dashboard_counts import A, COUNT, MONEY, OLDER, ORDER, export

QUICK = dict(fold_strategy="random", n_sims=200)
NAMES = json.loads((A / "models.json").read_text(encoding="utf-8"))
KPI = "the outcome, orders, isn't recorded as revenue, so the spend can't be taken off it"
A_RANKING = re.compile(r"\branks? \d|\(rank|the ranking|in its rank|not ranked\.|Best next test|Close behind|for a cost of|\(net ")


@pytest.fixture(scope="module")
def money():
    return {name: MMMResults.load(A / NAMES[name]) for name in ("meridian", "pymc")}


@pytest.fixture(scope="module")
def panel():
    return load_workspace_panel(A, env={})


@pytest.fixture(scope="module")
def orders(tmp_path_factory):
    folder = tmp_path_factory.mktemp("orders")
    return {name: MMMResults.load(export(A / NAMES[name], folder / name, COUNT)) for name in ("meridian", "pymc")}


@pytest.fixture(scope="module")
def ordered(panel):
    """The regions' weekly data in orders."""
    return replace(panel, outcome_column="orders",
                   outcome={geo: [v / ORDER for v in weeks] for geo, weeks in panel.outcome.items()})


@pytest.fixture(scope="module")
def sales(tmp_path_factory):
    """PyMC-Marketing's export of an outcome whose name can be money or a count. It names no currency, so it can stand
    beside the models in dollars and those in euros."""
    return MMMResults.load(export(A / NAMES["pymc"], tmp_path_factory.mktemp("sales") / "pymc",
                                  {"outcome": "sales", "outcome_column": "sales", "outcome_from": "option",
                                   "currency": ""}))


@pytest.mark.parametrize("design, asked", [
    ("go_dark", {"channel": "tv"}), ("scale_up", {"channel": "tv"}), ("factorial", {"channels": ["search", "tv"]})])
def test_a_design_gives_the_spend_and_the_orders_each_on_its_own(orders, ordered, money, panel, design, asked):
    asked = dict(design=design, suggest=False, **asked, **QUICK)
    cost = design_experiment(orders, ordered, **asked)["cost"]
    paid = design_experiment(money, panel, **asked)["cost"]
    assert paid["net"] == pytest.approx(paid["expected_outcome_change"] - paid["spend_change"], abs=.02)
    assert "(net " in paid["text"]
    assert set(cost) == {"spend_change", "expected_outcome_change", "text"}
    assert cost["spend_change"] == paid["spend_change"]
    assert cost["expected_outcome_change"] == pytest.approx(paid["expected_outcome_change"] / ORDER, abs=.02)
    before = "mostly the channels' own effects" if design == "factorial" else " of outcome"
    assert before in cost["text"] and cost["text"].endswith(f". There is no net figure: {KPI}.")
    assert "(net " not in cost["text"]


def test_a_test_of_two_channels_counts_what_each_brings_on_its_own(money, panel):
    """Not only what they bring together, which is what the test measures."""
    d = design_experiment(money, panel, design="factorial", channels=["search", "tv"], suggest=False, **QUICK)
    together, cost = d["expected_effect"]["pooled"]["mean"], d["cost"]
    assert abs(cost["expected_outcome_change"] - together) > 10 * abs(together)
    assert "mostly the channels' own effects" in cost["text"]


@pytest.mark.parametrize("says, why, chance", [
    ({"outcome": "kpi"}, "the outcome, kpi, isn't recorded as revenue", False),
    ({"outcome": "revenue", "outcome_column": "orders", "outcome_from": "default"},
     "the outcome column, orders, looks like a count", False),
    ({"outcome": "sales", "outcome_column": "sales", "outcome_from": "name"},
     "the outcome, sales, isn't recorded as revenue", True),                    # money or a count: nobody said
])
def test_the_reason_goes_by_what_the_export_says(ordered, tmp_path, says, why, chance):
    model = MMMResults.load(export(A / NAMES["meridian"], tmp_path / "meridian", says))
    cost = design_experiment({"meridian": model}, ordered, channel="tv", suggest=False, **QUICK)["cost"]
    assert "net" not in cost
    assert cost["text"].endswith(f"There is no net figure: {why}, so the spend can't be taken off it.")
    assert ("probability_roi_above_1" in model.channel_roi("tv")) == chance


def test_one_model_that_isnt_of_revenue_is_enough_for_no_net_figure(money, panel, sales):
    both = {"meridian": money["meridian"], "pymc": sales}
    cost = design_experiment(both, panel, channel="tv", suggest=False, **QUICK)["cost"]
    assert "net" not in cost and KPI.replace("orders", "sales") in cost["text"]
    (test,) = recommend_next_measurement(both, panel, channels=["tv"], include_factorial=False, **QUICK)["candidates"]
    assert test["cost"] is None and all(v == float(f"{v:.3g}") for v in test["model_roi"].values())


def test_a_model_left_out_of_the_average_doesnt_take_the_net_figure_away(tmp_path):
    """Its export has no adstock and the other's does, so its effect isn't counted."""
    sample = A / "business_c"
    paid = MMMResults.load(sample / "pymc_before")
    ordered = replace(MMMResults.load(export(sample / "pymc_before", tmp_path / "pymc", COUNT)), carryover={})
    got = design_experiment({"paid": paid, "ordered": ordered}, load_workspace_panel(sample, env={}), channel="tv",
                            suggest=False, **QUICK)
    assert list(got["expected_effect"]["by_model"]) == ["paid"] and "(net " in got["cost"]["text"]
    assert got["reliability"] and not [w for w in got["warnings"] if "outcome" in w]


def test_tests_on_orders_arent_ranked_by_cost(orders, ordered, money, panel):
    got, paid = (recommend_next_measurement(*asked, **QUICK) for asked in ((orders, ordered), (money, panel)))
    tests = got["candidates"]
    assert len(tests) > 2 and {t["test"] for t in tests} == {t["test"] for t in paid["candidates"]}
    for t in tests:
        assert t["rank"] is None and t["cost"] is None and t["reduction_per_1000_cost"] is None, t["test"]
        assert t["spend_change"] and t["expected_outcome_change"], t["test"]
    assert got["summary"].startswith(
        f"These {len(tests)} tests can't be ranked by cost: {KPI}. They are in no particular order. Each comes with the "
        "spend and the outcome it changes, its assurance, and how far it should cut disagreement in ROI.")
    assert "not ranked, because the tests have no cost figure." in got["method"]
    assert not A_RANKING.search(json.dumps(got))

    # A return of 0.00813 orders per euro is 0.0081 with money's four decimals.
    was = {t["test"]: t for t in paid["candidates"]}
    for t in tests:
        for said in ("model_roi", "disagreement_roi", "uncertainty_roi"):
            assert t[said] == pytest.approx({k: v / ORDER for k, v in was[t["test"]][said].items()}, rel=.01), (t["test"], said)
        for said in ("reduction", "test_se_per_unit_spend"):
            assert t[said] == pytest.approx(was[t["test"]][said] / ORDER, rel=.01, abs=.0001 / ORDER), (t["test"], said)
    assert any(v != float(f"{v:.3g}") for t in paid["candidates"] for v in t["model_roi"].values())

    assert [t["rank"] for t in paid["candidates"]] == list(range(1, len(tests) + 1))
    assert all(t["cost"] > 0 and "spend_change" not in t for t in paid["candidates"])
    assert paid["summary"].startswith("Best next test for disagreement: ") and "ranked by reduction per cost." in paid["method"]


def test_a_single_test_on_orders_isnt_called_the_best(orders, ordered):
    """Meridian gives the synergy of tv and search as one number, so the test of it is left out."""
    got = recommend_next_measurement({"meridian": orders["meridian"]}, ordered, channels=["tv"], objective="uncertainty",
                                     **QUICK)
    assert [t["test"] for t in got["candidates"]] == ["go-dark tv"]
    assert any(note.endswith("no model gives this effect with draws; left out.") for note in got["notes"])
    assert got["summary"].startswith(
        f"This test has no cost figure: {KPI}. It comes with the spend and the outcome it changes, its assurance, and how "
        "far it should cut uncertainty in ROI.")
    assert "fixed_cost" not in got["summary"] and not A_RANKING.search(json.dumps(got))


def test_no_sentence_beside_the_tests_speaks_of_a_ranking(orders, ordered, monkeypatch):
    """The bias check, the curve's shape and a model without draws each have one."""
    monkeypatch.setattr(recommend, "_bias_flags", lambda models: {"search": ["meridian"]})
    monkeypatch.setattr(recommend, "_shape_flags", lambda models: {"tv": ["pymc"]})
    got = recommend_next_measurement(orders, ordered, include_factorial=False, fixed_cost=2000, **QUICK)
    assert " in ROI. fixed_cost isn't used." in got["summary"]
    assert " Bias check: go-dark search. " in got["summary"]
    assert "For curve shape: scale-up tv would show the return at a new spend level" in got["summary"]
    (bias,) = got["bias_checks"]
    (checked,) = [t for t in got["candidates"] if t.get("shared_bias_risk")]
    assert bias["models_average_roi"] == pytest.approx(sum(checked["model_roi"].values()) / 2, rel=.01)
    assert bias["models_average_roi"] != round(bias["models_average_roi"], 4)        # 0.00831, not 0.0083
    assert bias["rank"] is None and "all be wrong, which their disagreement doesn't show. This test" in bias["note"]
    (raised,) = [t for t in got["candidates"] if t.get("learns_curve_shape")]
    assert "which its reduction leaves out: that counts only what the test settles about ROI." in raised["shape_note"]
    assert not A_RANKING.search(json.dumps(got))


def test_a_count_has_no_chance_of_a_return_above_1(orders, money, tmp_path):
    robyn = MMMResults.load(export(A / NAMES["robyn"], tmp_path / "robyn", COUNT))
    for model, paid in ((orders["meridian"], money["meridian"]), (robyn, MMMResults.load(A / NAMES["robyn"]))):
        said, before = model.channel_roi("tv"), paid.channel_roi("tv")
        assert set(before) - set(said) in ({"probability_roi_above_1"}, {"models_with_roi_above_1"}), paid.engine
        assert said["roi"] == pytest.approx(before["roi"] / ORDER) and said["roi_ci"]
        assert not any("above_1" in key for channel in model.summary()["channels"] for key in channel)


@pytest.mark.parametrize("says, what", [
    (COUNT, "The outcome, orders, is a count"),
    ({**OLDER, "outcome_column": "orders", "outcome_from": "default"}, "The outcome column, orders, looks like a count"),
    (MONEY, None)])
def test_a_counts_return_says_what_it_counts(tmp_path, says, what):
    model = MMMResults.load(export(A / NAMES["meridian"], tmp_path / "meridian", says))
    note = what and f"{what}: ROI is orders per 1 EUR of spend, so 1 isn't the point where the channel pays back."
    assert {row.get("roi_note") for row in (model.channel_roi("tv"), *model.summary()["channels"])} == {note}


def plan(tool, models, panel):
    """One of the two tools' answers, asked for tv."""
    if tool == "design":
        return design_experiment(models, panel, channel="tv", suggest=False, **QUICK)
    return recommend_next_measurement(models, panel, channels=["tv"], include_factorial=False, **QUICK)


BOTH_TOOLS = pytest.mark.parametrize("tool, notes", [("design", "warnings"), ("recommend", "notes")])


@BOTH_TOOLS
def test_models_of_different_outcomes_arent_averaged(money, orders, sales, panel, tool, notes):
    """The first and the last differ. The one between could be either."""
    with pytest.raises(UserValueError) as refused:
        plan(tool, {"meridian": money["meridian"], "robyn": sales, "pymc": orders["pymc"]}, panel)
    assert refused.value.what == ("these models count different outcomes (meridian: revenue, robyn: sales, pymc: orders), "
                                  "so they can't be averaged.")
    assert refused.value.next_step == (
        "keep only the models of the outcome you want to test in models.json (or the models setting). If a label is wrong, "
        "export that model again with --outcome (for Meridian, correct \"kpi_type\" in its config and fit it again). Then "
        "restart any app connected to rapid-mmm.")
    alike = {"meridian": money["meridian"], "robyn": MMMResults.load(A / NAMES["robyn"])}
    assert not [w for w in plan(tool, alike, panel)[notes] if "outcome" in w]


@BOTH_TOOLS
@pytest.mark.parametrize("currency, what, why, way_out", [
    ("CAD", "are in different currencies: meridian recorded {} and pymc recorded CAD.",
     "the test planner averages what they expect, and it doesn't convert currencies.",
     'check which currency your data is in. If a model recorded the wrong one, correct "currency" in its fit config and '
     "export that model again with --config. It needs no new fit. If both are right, "),
    ("$", 'may be in different currencies: meridian recorded {} and pymc recorded "$".',
     '"$" isn\'t a currency code, so the test planner can\'t tell whether they are the same, and it doesn\'t convert '
     "currencies.",
     'set "currency" to the three-letter code, such as USD, in the fit config of pymc, and export that model again with '
     "--config. It needs no new fit. If the currencies do differ, ")])
def test_models_in_different_currencies_arent_averaged(money, orders, ordered, sales, panel, tool, notes, currency, what,
                                                       why, way_out):
    """By the rule of the report and the dashboard (tests/test_run_currency.py), for models of orders too, and where
    nothing shows whether the outcomes are the same."""
    for models, data, own in ((money, panel, "USD"), (orders, ordered, "EUR"), ({**money, "pymc": sales}, panel, "USD")):
        with pytest.raises(UserValueError) as refused:
            plan(tool, {**models, "pymc": replace(models["pymc"], currency=currency)}, data)
        assert (refused.value.what, refused.value.why) == (f"these models {what.format(own)}", why)
        assert refused.value.next_step == (
            f"{way_out}keep only the models in one currency in models.json (or the models setting). Either way, restart any "
            "app connected to rapid-mmm afterwards.")


@BOTH_TOOLS
@pytest.mark.parametrize("currency", ["", "usd"])
def test_a_model_that_names_no_currency_isnt_in_another(money, panel, tool, notes, currency):
    assert plan(tool, {**money, "pymc": replace(money["pymc"], currency=currency)}, panel) == plan(tool, money, panel)


IN_CAD = ("the regional data is in CAD and the {} in {}.",
          "a test's cost and its noise come from that data and its expected effect from the {}, and the test planner "
          "doesn't convert currencies.",
          'check which currency the data is in. If workspace.json has the wrong one, correct "currency" under geo_data. If '
          'a model recorded the wrong one, correct "currency" in its fit config, export that model again with --config, which '
          "needs no new fit, and restart any app connected to rapid-mmm. If both are right, use data in the {} currency.")


@BOTH_TOOLS
def test_regional_data_in_another_currency_stops_the_plan(money, orders, ordered, panel, tool, notes):
    """The spend a test changes comes from that data, and its expected effect from the models (issue 196)."""
    for models, data, said in (
            (money, panel, (("models are", "USD"), ("models",), ("models'",))),
            ({"pymc": orders["pymc"]}, ordered, (("model is", "EUR"), ("model",), ("model's",)))):
        with pytest.raises(UserValueError) as refused:
            plan(tool, models, replace(data, currency="CAD"))
        assert (refused.value.what, refused.value.why, refused.value.next_step) == tuple(
            text.format(*words) for text, words in zip(IN_CAD, said))


@BOTH_TOOLS
def test_a_model_that_names_no_currency_doesnt_speak_for_the_others(money, panel, tool, notes):
    with pytest.raises(UserValueError, match="the regional data is in CAD and the models are in USD"):
        plan(tool, {**money, "pymc": replace(money["pymc"], currency="")}, replace(panel, currency="CAD"))


def test_a_model_left_out_of_the_average_doesnt_settle_the_regional_datas_currency():
    """Its export has no adstock and the other's does, so its effect isn't counted."""
    paid, data = MMMResults.load(A / "business_c" / "pymc_before"), load_workspace_panel(A / "business_c", env={})
    models = {"paid": paid, "left_out": replace(paid, carryover={}, currency="CAD")}
    with pytest.raises(UserValueError, match="the regional data is in CAD and the model is in USD"):
        design_experiment(models, replace(data, currency="CAD"), channel="tv", suggest=False, **QUICK)


@BOTH_TOOLS
@pytest.mark.parametrize("data, models, says, no_code", [
    ("$", "USD", 'the data says "$" and the models say USD.', '"$" isn\'t a currency code, so '),
    ("CAD", "$", 'the data says CAD and the models say "$".', '"$" isn\'t a currency code, so '),
    ("$", "C$", 'the data says "$" and the models say "C$".', '"$" and "C$" aren\'t currency codes, so ')])
def test_a_sign_beside_a_currency_code_can_be_another_currency(money, panel, tool, notes, data, models, says, no_code):
    with pytest.raises(UserValueError) as refused:
        plan(tool, {n: replace(r, currency=models) for n, r in money.items()}, replace(panel, currency=data))
    assert refused.value.what == f"the regional data and the models may be in different currencies: {says}"
    assert refused.value.why == (
        f"{no_code}the test planner can't tell whether they are the same, and it doesn't convert currencies.")
    assert refused.value.next_step == (
        'name both by the three-letter code, such as USD. The data\'s is "currency" under geo_data in workspace.json. A '
        'model\'s is "currency" in its fit config: export that model again with --config, which needs no new fit, and '
        "restart any app connected to rapid-mmm. If the currencies do differ, use data in the models' currency.")


@BOTH_TOOLS
@pytest.mark.parametrize("data, models", [("", "USD"), ("USD", "USD"), ("CAD", ""), ("$", "$")])
def test_regional_data_in_no_other_currency_changes_nothing(money, panel, tool, notes, data, models):
    paid = {n: replace(r, currency=models) for n, r in money.items()}
    assert plan(tool, paid, replace(panel, currency=data)) == plan(tool, money, panel)


def test_an_effect_given_by_hand_isnt_compared_with_the_regional_datas_currency(money, panel):
    """Nothing says which currency it's in. A 2x2 test's cost still asks the models."""
    data, given = replace(panel, currency="CAD"), dict(effect_prior={"mean": 50_000, "sd": 10_000}, suggest=False, **QUICK)
    got, before = (design_experiment(money, by, channel="tv", **given) for by in (data, panel))
    assert before["reliability"]["separation"] and got["reliability"]["separation"] is None      # it needs their effects
    assert {**got, "reliability": None} == {**before, "reliability": None}
    with pytest.raises(UserValueError, match="the regional data is in CAD and the models are in USD"):
        design_experiment(money, data, design="factorial", channels=["search", "tv"], **given)


def test_the_regional_datas_currency_is_read_again_without_a_restart(tmp_path, monkeypatch):
    from rapid_mmm import server
    where = json.loads((A / "workspace.json").read_text(encoding="utf-8"))["geo_data"]
    (tmp_path / "models.json").write_text(json.dumps({n: str(A / NAMES[n]) for n in ("meridian", "pymc")}), encoding="utf-8")
    monkeypatch.setenv("MMM_DATA_DIR", str(tmp_path))

    def ask(currency):
        spec = {**where, "csv": str(A / where["csv"]), "currency": currency}
        (tmp_path / "workspace.json").write_text(json.dumps({"geo_data": spec}), encoding="utf-8")
        return server.design_experiment(channel="tv", fold_strategy="random")
    with pytest.raises(UserValueError, match="the regional data is in CAD and the models are in USD"):
        ask(" cad ")
    assert ask("USD")["cost"]["net"]
    data = load_workspace_panel(tmp_path, env={})
    assert data.currency == data.subset(60).currency == "USD"


def test_the_servers_own_tools_refuse_a_mix_until_it_is_corrected(tmp_path, monkeypatch):
    """The server reads the models once, so the way out ends with a restart."""
    from rapid_mmm import server
    export(A / NAMES["pymc"], tmp_path / "pymc", {**COUNT, "currency": "CAD"})
    where = json.loads((A / "workspace.json").read_text(encoding="utf-8"))["geo_data"]
    for name, content in (("models.json", {"meridian": str(A / NAMES["meridian"]), "pymc": "pymc"}),
                          ("workspace.json", {"geo_data": {**where, "csv": str(A / where["csv"])}})):
        (tmp_path / name).write_text(json.dumps(content), encoding="utf-8")
    monkeypatch.setenv("MMM_DATA_DIR", str(tmp_path))

    def ask(why=None):
        for tool in (lambda: server.design_experiment(channel="tv", fold_strategy="random"),
                     lambda: server.recommend_next_measurement(channels=["tv"], fold_strategy="random")):
            with pytest.raises(UserValueError, match=why) if why else nullcontext():
                tool()

    ask(r"different outcomes \(meridian: revenue, pymc: orders\)")
    info = tmp_path / "pymc" / "model_info.json"
    for change, why in ((MONEY, "different currencies: meridian recorded USD and pymc recorded CAD"),
                        ({"currency": "USD"}, None)):
        info.write_text(json.dumps({**json.loads(info.read_text(encoding="utf-8")), **change}), encoding="utf-8")
        with pytest.raises(UserValueError):
            ask()
        server.get_models.cache_clear()                                     # a restart
        ask(why)


@BOTH_TOOLS
@pytest.mark.parametrize("column, money", [
    ("orders", 'set "kpi_type" to "revenue" and export the model again with --config'),
    ("Commandes", "rename the column in the data file, then run rapid-mmm init and the fit again")])
def test_orders_that_meridian_fitted_as_revenue_arent_averaged_with_orders(orders, ordered, tmp_path, tool, notes,
                                                                           column, money):
    """Fitted with the priors of money, so another label doesn't settle it."""
    says = {"outcome": "revenue", "outcome_column": column, "outcome_from": "default"}
    misfit = MMMResults.load(export(A / NAMES["meridian"], tmp_path / "meridian", says))
    with pytest.raises(UserValueError) as refused:
        plan(tool, {"meridian": misfit, "pymc": orders["pymc"]}, ordered)
    assert f"(meridian: {column} fitted as revenue, pymc: orders)" in refused.value.what
    assert refused.value.next_step.endswith(
        f' If {column} is a count, set "kpi_type" to "non_revenue" in meridian\'s config and fit it again. If it is money, '
        f"{money}. Then restart any app connected to rapid-mmm.")


def test_only_the_models_in_the_average_are_compared(money, orders, panel):
    given = {"mean": 50_000, "sd": 10_000}
    for other in (orders["pymc"], replace(money["pymc"], currency="CAD")):
        failed = replace(other, health={"status": "FAIL", "mcmc": True, "max_r_hat": 1.8, "divergences": 0,
                                        "draws": 4000, "min_ess_bulk": 900})
        got = plan("design", {"meridian": money["meridian"], "pymc": failed}, panel)
        assert list(got["expected_effect"]["by_model"]) == ["meridian"] and set(got["models_left_out"]) == {"pymc"}

        # An effect given by hand takes the place of the average, but not in what a 2x2 test costs. That asks every
        # model, one without the synergy included.
        mix = {"meridian": money["meridian"], "pymc": replace(other, interactions=())}
        got = design_experiment(mix, panel, channel="tv", effect_prior=given, suggest=False, **QUICK)
        assert got["reliability"] and not [w for w in got["warnings"] if "outcome" in w]
        assert got["reliability"]["separation"] is None                       # that sets the models side by side
        with pytest.raises(UserValueError, match="can't be averaged|are in different currencies"):
            design_experiment(mix, panel, design="factorial", channels=["search", "tv"], effect_prior=given, **QUICK)
    alike = design_experiment(money, panel, channel="tv", effect_prior=given, suggest=False, **QUICK)
    assert list(alike["reliability"]["separation"]) == ["meridian vs pymc"]


@BOTH_TOOLS
def test_outcomes_that_cant_be_told_apart_are_averaged_with_a_warning(money, sales, panel, tool, notes):
    got = plan(tool, {"meridian": money["meridian"], "pymc": sales}, panel)
    said = [note for note in got[notes] if note.startswith("Nothing shows")]       # none about the regional data
    assert said == [
        "Nothing shows that these models count the same outcome (meridian: revenue, pymc: sales). If they don't, the average "
        "of their expected effects is about neither: keep only the models of one outcome in models.json (or the models "
        "setting). If they do, export pymc again with --outcome revenue. Then restart any app connected to rapid-mmm."]
    assert said[0] in got["summary"]
    counted = got["expected_effect"]["by_model"] if tool == "design" else got["candidates"][0]["model_roi"]
    assert set(counted) == {"meridian", "pymc"}
    again = replace(sales, outcome="revenue", outcome_from="option")
    assert "Nothing shows" not in json.dumps(plan(tool, {"meridian": money["meridian"], "pymc": again}, panel))


def test_the_way_out_of_a_doubt_can_be_none_or_a_name_of_two_words(orders, ordered):
    """A Meridian export takes no --outcome."""
    def doubt(**columns):
        models = {name: replace(orders[name], outcome_column=column) for name, column in columns.items()}
        (said,) = [w for w in plan("design", models, ordered)["warnings"] if w.startswith("Nothing shows that these models")]
        return said
    assert doubt(meridian="kpi", pymc="orders").endswith(
        " keep only the models of one outcome in models.json (or the models setting), then restart any app connected to "
        "rapid-mmm. If they do, nothing has to change.")
    assert 'If they do, export pymc again with --outcome "Total des commandes". Then restart' in doubt(
        meridian="Total des commandes", pymc="orders")


def test_regional_data_of_another_outcome_says_nothing_of_the_rates(orders, ordered, sales, panel, tmp_path):
    """With models of revenue and data in orders, a test looked certain to give a clear answer."""
    got = plan("design", orders, panel)
    assert got["verdict"] == "not assessed" and got["reliability"] is None
    (said,) = [w for w in got["warnings"] if w.startswith("Reliability check not run")]
    assert said == (
        "Reliability check not run: the regional data counts revenue, and the models don't (meridian: orders, pymc: "
        "orders). The weekly swings of one outcome don't say how clearly a test would show an effect on another. Set "
        "outcome_column in workspace.json's geo_data to a column that counts what the models count. If a label is wrong, "
        'export that model again with --outcome (for Meridian, correct "kpi_type" in its config and fit it again), then '
        "restart any app connected to rapid-mmm.")
    assert said in got["summary"] and "couldn't run, so it's unknown whether" in got["summary"]
    assert set(got["expected_effect"]["by_model"]) == {"meridian", "pymc"} and got["cost"]["expected_outcome_change"]
    with pytest.raises(UserValueError, match="the regional data counts revenue, and the models don't"):
        plan("recommend", orders, panel)

    # A column whose name says a count can hold money, and needs a name that says so.
    paid = {"pymc": MMMResults.load(export(A / NAMES["pymc"], tmp_path / "pymc", MONEY))}
    (said,) = [w for w in plan("design", paid, ordered)["warnings"] if "egional data" in w]
    assert "counts orders, and the model doesn't (pymc: revenue)." in said
    assert said.endswith(
        "counts what the model counts. If orders holds money, rename that column in the data file and in workspace.json, for "
        "example to orders_revenue. If a label is wrong, export that model again with --outcome, then restart any app "
        "connected to rapid-mmm.")
    renamed = plan("design", paid, replace(ordered, outcome_column="orders_revenue"))
    assert renamed["reliability"] and not [w for w in renamed["warnings"] if "egional data" in w]
    for models, column in ((orders, "bookings"), ({**orders, "pymc": sales}, "revenue")):       # another name is no help there
        said = plan("design", models, replace(ordered, outcome_column=column))["warnings"]
        assert any(f"counts {column}, and the models don't" in w and "holds money" not in w for w in said)


def test_rates_that_dont_rest_on_the_models_stay(orders, panel):
    """The models' unit matters only where their effects do: not beside an
    effect given by hand, nor in a 2x2 test without a synergy to expect."""
    given = design_experiment(orders, panel, channel="tv", effect_prior={"mean": 50_000}, suggest=False, **QUICK)
    assert given["reliability"] and not [w for w in given["warnings"] if "egional data" in w]
    assert given["reliability"]["separation"] is None                         # which needs the models' own effects
    grid = dict(design="factorial", channels=["search", "tv"], suggest=False, **QUICK)
    got = design_experiment(orders, panel, **grid)                             # only Meridian's has the synergy
    assert got["reliability"] is None
    assert any("the regional data counts revenue, and the model doesn't (meridian: orders)." in w for w in got["warnings"])
    without = design_experiment({"pymc": orders["pymc"]}, panel, rope=50_000, **grid)
    assert without["reliability"]["operating_characteristics"]["false_positive_rate"] is not None
    assert not [w for w in without["warnings"] if "egional data" in w]


@BOTH_TOOLS
def test_regional_data_that_could_be_another_outcome_is_named(money, orders, ordered, sales, panel, tool, notes):
    def of_the_data(models, data):
        got = plan(tool, models, data)
        said = [note for note in got[notes] if "egional data" in note]
        assert all(note in got["summary"] for note in said)
        assert (got["reliability"] if tool == "design" else got["candidates"])
        return said
    assert of_the_data(orders, ordered) == of_the_data(money, panel) == []
    unsure = ("Nothing shows that the regional data's outcome, revenue, is what the models count (pymc: sales, robyn: sales). "
              "If it isn't, the assurance and the false positive rate are wrong: set outcome_column in workspace.json's "
              "geo_data to a column that counts what the models count. If it is, export pymc and robyn again with --outcome "
              "revenue, then restart any app connected to rapid-mmm.")
    # The same for an export made before 0.12.4, which said revenue of every column.
    for unclear in (sales, replace(sales, outcome="revenue", outcome_from="")):
        assert of_the_data({"pymc": unclear, "robyn": unclear}, panel) == [unsure]
    unnamed = replace(sales, outcome_column="")
    assert of_the_data({"pymc": unnamed, "robyn": unnamed}, panel) == []

    # A doubt about the models covers the data only when it counts what one of them does.
    french = {**orders, "pymc": replace(orders["pymc"], outcome_column="Commandes")}
    assert of_the_data(french, ordered) == []
    (unsure,) = of_the_data(french, replace(ordered, outcome_column="sales"))
    assert unsure.endswith(" a column that counts what the models count. If it is, nothing has to change.")


def test_the_panel_keeps_the_name_of_its_outcome(panel, tmp_path):
    assert panel.outcome_column == panel.subset(60).outcome_column == "revenue"
    rows = [f"2025-01-{day:02},{geo},{day}" for day in (6, 13, 20) for geo in ("east", "west")]
    (tmp_path / "weekly.csv").write_text("\n".join(["date,geo,orders", *rows]) + "\n", encoding="utf-8")
    assert GeoPanel.load(tmp_path / "weekly.csv", outcome_column="orders").outcome_column == "orders"
