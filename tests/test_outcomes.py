"""What an export says about its outcome, and whether that is a count: what a
name says, the label each engine's own commands write (issue 152), and the one
rule that the dashboard, the budget tools, a scheduled refresh and the client
report ask (issue 153)."""

import json
import os
import re
import unicodedata
from dataclasses import replace

import pytest

pytest.importorskip("pandas")

from engine_commands import ENGINES, FITS, engine_free, info, model_of, project  # noqa: F401  (a fixture)
from rapid_mmm import calibrate, meridian_export, outcomes, robyn_export
from rapid_mmm.cli import init
from rapid_mmm.errors import UserValueError
from rapid_mmm.evidence import Benchmark
from rapid_mmm.export_common import carry_forward
from rapid_mmm.outcomes import Recorded
from rapid_mmm.results import MMMResults
from weekly_files import CONTROLS, SPEND, _Reached, as_csv, fake_meridian, meridian_config, regional

# Told their outcome by an option. Meridian's is in its config.
TOLD = [engine for engine in FITS if engine != "meridian"]


# ----------------------------------------------------------- what a name says

@pytest.mark.parametrize("says, names", [
    ("money", ["revenue", "Revenue (EUR)", "gmv", "order_value", "Sales value", "Chiffre d'affaires",
               "Chiffre d\u2019affaires", "chiffre_affaires", "CHIFFRE D'AFFAIRES HT", "CA", "CA HT", "ca_ttc",
               "Montant des commandes", "Montant des ventes", "Valeur panier"]),
    ("count", ["orders", "nb_orders", "orders_ca", "sign_ups", "sign-ups", "Sign Ups", "signups", "Commandes",
               "commande", "nb_commandes", "Réservations", unicodedata.normalize("NFD", "Réservations"), "Inscriptions"]),
    # Names for money with a count's word in them, read as counts before.
    ("money", ["order_amount", "Purchase amount", "orders_amount", "sales_amount", "customer_spend", "Commandes HT",
               "Ventes TTC", "Volume d'affaires", "gross_merchandise_volume", "total_payment_volume"]),
    ("count", ["total_orders", "orders_total", "order_total_count", "Total des commandes", "sales_volume",
               "transaction_volume", "full_price_orders", "unit_sales"]),
    (None, ["order_total", "purchase_total", "Total commande", "order_price", "Prix des commandes", "amount_of_orders",
            "amount of sales"]),
    (None, ["sales", "y", "kpi_value", "Ventes", "CA commandes", "CA net", "Total CA", "ca_2024", "montant", "", None])])
def test_a_name_says_money_a_count_or_nothing(says, names):
    assert {name: outcomes.kind(name) for name in names} == dict.fromkeys(names, says)


@pytest.mark.parametrize("test, model, want", [
    ("Commandes", "Chiffre d'affaires", "different"), ("Commandes", "revenue", "different"),
    ("orders", "Commandes", "unknown"), ("sign-ups", "Inscriptions", "unknown"), ("bookings", "Réservations", "unknown"),
    ("orders", "Inscriptions", "different"), ("CA HT", "revenue", "same"), ("Ventes", "revenue", "unknown")])
def test_a_french_name_is_compared_with_an_english_one(test, model, want):
    """A test on orders may be the one on Commandes, and never one on revenue."""
    assert outcomes.compare(test, model) == outcomes.compare(model, test) == want


# ----------------------------------------------------- the label of an export

SAID = {"orders": ("orders", None, "kpi", "name"), "Commandes": ("Commandes", None, "kpi", "name"),
        "revenue": ("revenue", None, "revenue", "name"), "CA": ("CA", None, "revenue", "name"),
        "y": ("y", None, "revenue", "default"), "sales": ("sales", None, "revenue", "default"),
        "an empty option": ("orders", "", "kpi", "name"),
        "orders, given as money": ("orders", "revenue", "revenue", "option"),
        "y, given as a count": ("y", "kpi", "kpi", "option"),
        "revenue, given another name": ("revenue", "orders", "orders", "option")}


@pytest.mark.parametrize("engine", TOLD)
@pytest.mark.parametrize("case", SAID)
def test_a_fit_reads_its_outcome_from_the_columns_name(tmp_path, engine_free, capsys, engine, case):  # noqa: F811
    column, given, outcome, comes_from = SAID[case]
    path, out = project(tmp_path, engine, column), tmp_path / "out"
    FITS[engine](["--config", str(path), "--out", str(out), *([] if given is None else ["--outcome", given])])
    got = info(out)
    assert (got["outcome"], got["outcome_column"], got["outcome_from"]) == (outcome, column, comes_from)
    if engine == "robyn":                                       # and Robyn is told the same
        job = json.loads((out / "robyn_model" / "job.json").read_text(encoding="utf-8"))
        assert job["dep_var_type"] == ("revenue" if outcome == "revenue" else "conversion")
    # Said only when neither the name nor an option says it.
    lines = [line for line in capsys.readouterr().out.splitlines() if "doesn't say whether" in line]
    what, again = (("forecast", "run this again with --outcome kpi.") if engine == "arima" else
                   ("model", "export it again with --outcome kpi. No new fit is needed."))
    assert lines == ([f"The name {column} doesn't say whether it is money or a count, so this {what} is exported as "
                      f"money (revenue). If it is a count, {again}"] if comes_from == "default" else [])


@pytest.mark.parametrize("engine", TOLD)
def test_what_an_export_says_is_there_when_it_is_loaded(tmp_path, engine_free, engine):  # noqa: F811
    path, out = project(tmp_path, engine, "orders"), tmp_path / "out"
    FITS[engine](["--config", str(path), "--out", str(out)])
    got = (Benchmark if engine == "arima" else MMMResults).load(out)
    assert (got.outcome, got.outcome_column, got.outcome_from) == ("kpi", "orders", "name")
    assert outcomes.says_count(got) == "label" and outcomes.name_of(got) == "orders"


SAYS_REVENUE = "fit.json says the outcome is revenue, but its column, {}, looks like a count."
SAYS_NOTHING = 'fit.json has no "kpi_type", so Meridian takes the outcome as revenue, but its column, {}, looks like a count.'
A_COUNT = 'If it is a count, set "kpi_type" to "non_revenue" there and fit the model again.'
RENAME = ("If it is money, rename the column in the data file, then run rapid-mmm init and the fit again: no client report is "
          "built until then.")
IN_ITS_CONFIG = {
    "a count": ("orders", "non_revenue", "kpi", "config", "label", None),
    "a count, as init wrote it": ("orders", "non-revenue", "kpi", "config", "label", None),
    "money": ("orders", "revenue", "revenue", "config", None, f"{SAYS_REVENUE} {A_COUNT}"),
    "not said": ("orders", None, "revenue", "default", "column",
                 f'{SAYS_NOTHING} {A_COUNT} If it is money, set "kpi_type" to "revenue" and export the model again with '
                 "--config: no client report is built until then."),
    # init couldn't read these before 0.12.4 and wrote revenue by itself, so that isn't somebody's choice.
    **{column: (column, "revenue", "revenue", "default", "column", f"{SAYS_REVENUE} {A_COUNT} {RENAME}")
       for column in ("sign_ups", "Commandes", "Inscriptions", "Réservations")},
    "sign_ups, not said": ("sign_ups", None, "revenue", "default", "column", f"{SAYS_NOTHING} {A_COUNT} {RENAME}"),
    "sign_ups, a count": ("sign_ups", "non_revenue", "kpi", "config", "label", None)}


@pytest.mark.parametrize("case", IN_ITS_CONFIG)
def test_a_meridian_export_says_whether_its_config_settles_the_outcome(tmp_path, engine_free, capsys, case):  # noqa: F811
    column, kpi_type, outcome, comes_from, says, before = IN_ITS_CONFIG[case]
    path, out = project(tmp_path, "meridian", column, **({"kpi_type": kpi_type} if kpi_type else {})), tmp_path / "out"
    meridian_export.main_fit(["--config", str(path), "--out", str(out)])
    got = info(out)
    assert (got["outcome"], got["outcome_column"], got["outcome_from"]) == (outcome, column, comes_from)
    assert outcomes.says_count(Recorded.of({**got, "engine": "Google Meridian 2.2.2"})) == says
    # Meridian takes it as revenue without a word, so the command says it before the fit.
    lines = [line for line in capsys.readouterr().out.splitlines() if "looks like a count" in line]
    assert lines == ([before.format(column)] if before else [])


@pytest.mark.parametrize("read, names", [
    (False, ["sign_ups", "sign-ups", "Sign Ups", "Commandes", "commande", "nb_commandes", "Inscriptions", "Réservations",
             "reservation"]),
    (True, ["orders", "signups", "Bookings", "orders_ca", "revenue", "sales", "Chiffre d'affaires", "Montant des commandes",
            "", None])])
def test_which_names_init_took_for_money_by_itself(read, names):
    """Until 0.12.4 it read no French and no sign_ups. A name it did read has
    the kpi_type its name says, or the one somebody gave."""
    assert {name: outcomes.misread(name) for name in names} == dict.fromkeys(names, not read)


@pytest.mark.parametrize("fitted, now, outcome, says", [("revenue", "non_revenue", "revenue", "column"),
                                                        ("non_revenue", "revenue", "kpi", "label")])
def test_a_kpi_type_changed_since_the_fit_doesnt_say_what_the_model_is(tmp_path, engine_free, fitted, now,  # noqa: F811
                                                                       outcome, says):
    """Setting it to a count and only exporting again would record the old
    label as somebody's choice, and orders would have a currency."""
    path, out = project(tmp_path, "meridian", "orders", kpi_type=fitted), tmp_path / "out"
    meridian_export.main_fit(["--config", str(path), "--out", str(out)])
    assert info(out)["outcome_from"] == "config"
    path.write_text(path.read_text(encoding="utf-8").replace(f'"{fitted}"', f'"{now}"'), encoding="utf-8")
    meridian_export.main_export(["--model", str(model_of("meridian", out)), "--out", str(out), "--config", str(path)])
    got = Recorded.of({**info(out), "engine": "Google Meridian 2.2.2"})
    assert (got.outcome, got.outcome_from) == (outcome, "default") and outcomes.says_count(got) == says


@pytest.mark.parametrize("column", ["orders", "sign_ups"])
def test_a_count_with_a_price_is_money_in_meridian(tmp_path, engine_free, capsys, column):  # noqa: F811
    """With a column for what one is worth, Meridian's results are in revenue."""
    path, out = project(tmp_path, "meridian", column, kpi_type="non_revenue"), tmp_path / "out"
    made = json.loads(path.read_text(encoding="utf-8"))
    made["coord_to_columns"]["revenue_per_kpi"] = "price"
    path.write_text(json.dumps(made), encoding="utf-8")
    meridian_export.main_fit(["--config", str(path), "--out", str(out)])
    got = Recorded.of({**info(out), "engine": "Google Meridian 2.2.2"})
    assert (got.outcome, got.outcome_from) == ("revenue", "config") and outcomes.says_count(got) is None
    assert "looks like a count" not in capsys.readouterr().out


@pytest.mark.parametrize("kpi_type, given", [("non-revenue", "non_revenue"), ("non_revenue", "non_revenue"),
                                             ("revenue", "revenue"), (None, "revenue")])
def test_meridian_gets_a_kpi_type_it_accepts(tmp_path, kpi_type, given):
    """It takes "revenue" and "non_revenue" and stops on anything else, and
    init wrote "non-revenue" from 0.12.0 to 0.12.3."""
    (tmp_path / "weekly.csv").write_text(as_csv(regional()), encoding="utf-8")
    config = {**meridian_config(tmp_path / "weekly.csv", True), **({"kpi_type": kpi_type} if kpi_type else {})}
    with fake_meridian() as seen, pytest.raises(_Reached):
        meridian_export.build_model(config)
    assert seen["kpi_type"] == given
    test = {"channel": "tv", "roi": 1.2, "standard_error": 0.3, "start_date": "2025-01-06", "end_date": "2025-03-03",
            "total_spend": 1000, **({"kpi_type": kpi_type} if kpi_type else {})}
    assert meridian_export.parse_calibration([test])[0]["kpi_type"] == given
    assert calibrate.model_measures("meridian", config)["outcome_kind"] == (
        None if kpi_type is None else "money" if kpi_type == "revenue" else "count")


def test_a_kpi_type_that_isnt_one_is_refused():
    with pytest.raises(UserValueError, match="must be 'revenue' or 'non_revenue', got 'orders'"):
        meridian_export.parse_calibration([{
            "channel": "tv", "roi": 1.2, "standard_error": 0.3, "start_date": "2025-01-06", "end_date": "2025-03-03",
            "total_spend": 1000, "kpi_type": "orders"}])


@pytest.mark.parametrize("column, answer, given, outcome", [
    ("orders", None, "", "kpi"), ("revenue", None, "", "revenue"), ("sales", None, "", "revenue"),
    ("sales", "non-revenue", "kpi", "kpi"), ("sales", "revenue", "revenue", "revenue"),
    ("bookings", "revenue", "revenue", "revenue"), ("revenue", "revenue", "", "revenue")])
def test_inits_fit_commands_give_every_engine_one_outcome(tmp_path, engine_free, capsys, column, answer, given,  # noqa: F811
                                                          outcome):
    """Run as printed: --outcome is there only when the fit would read
    something else from the name, or ask again about an answered question."""
    project(tmp_path, "hb", column)
    roles = {"date": "date", "geo": "geo", "outcome": column, "controls": CONTROLS, "channels": list(SPEND)}
    made = init.create(tmp_path / "weekly.csv", roles, tmp_path / "models", kpi_type=answer)
    assert made.outcome == given
    capsys.readouterr()
    for line in init.fit_lines(made.out, made.outcome):
        engine = line.split(":")[0].strip()
        args = [part for flag, quoted, plain in re.findall(r'(--[a-z]+) (?:"([^"]+)"|(\S+))', line)
                for part in (flag, quoted or plain)]
        FITS[engine](args)
        assert info(made.out / engine)["outcome"] == outcome, engine
        assert ("--outcome" in args) is (bool(given) and engine != "meridian")
        asked = "doesn't say whether" in capsys.readouterr().out
        assert asked is (column == "sales" and answer is None and engine != "meridian"), engine


# ---------------------------------------------------- the export of a saved fit

@pytest.mark.parametrize("engine", [e for e in ENGINES if e != "meridian"])
def test_exporting_the_same_fit_again_keeps_what_someone_gave(tmp_path, engine_free, capsys, engine):  # noqa: F811
    path, out, module = project(tmp_path, engine, "y"), tmp_path / "out", ENGINES[engine]
    module.main_fit(["--config", str(path), "--out", str(out), "--outcome", "orders", "--model-name", "Shop"])
    fitted = info(out)
    again = ["--model", str(model_of(engine, out)), "--out", str(out)]
    capsys.readouterr()
    module.main_export(again)
    assert info(out) == fitted and fitted["outcome_from"] == "option"
    said = capsys.readouterr().out
    assert re.search(r"Kept from the previous export \(the same fit\): .*outcome, model_name\.", said)
    assert "doesn't say whether" not in said
    module.main_export([*again, "--outcome", "revenue", "--model-name", "Other"])         # what is given wins
    assert {k: info(out)[k] for k in ("outcome", "outcome_from", "model_name")} == {
        "outcome": "revenue", "outcome_from": "option", "model_name": "Other"}
    module.main_export(["--model", str(model_of(engine, out)), "--out", str(tmp_path / "new")])
    assert info(tmp_path / "new")["outcome_from"] == "default"                            # nothing there to keep
    assert info(tmp_path / "new")["model_name"] == f"{engine}-mmm"
    assert "The name y doesn't say whether it is money or a count" in capsys.readouterr().out


def test_meridian_keeps_its_column_and_name_without_the_config(tmp_path, engine_free):  # noqa: F811
    path, out = project(tmp_path, "meridian", "orders", kpi_type="non_revenue"), tmp_path / "out"
    meridian_export.main_fit(["--config", str(path), "--out", str(out), "--model-name", "Shop"])
    fitted = info(out)
    meridian_export.main_export(["--model", str(model_of("meridian", out)), "--out", str(out)])
    assert info(out) == fitted
    meridian_export.main_export(["--model", str(model_of("meridian", out)), "--out", str(tmp_path / "new")])
    assert not {"outcome_column", "outcome_from"} & set(info(tmp_path / "new"))


def test_an_older_meridian_export_of_a_count_isnt_one_told_by_an_option(tmp_path, engine_free):  # noqa: F811
    """Its label comes from the model, and its command has no --outcome."""
    path, out = project(tmp_path, "meridian", "orders", kpi_type="non_revenue"), tmp_path / "out"
    meridian_export.main_fit(["--config", str(path), "--out", str(out)])
    old = {k: v for k, v in info(out).items() if k not in ("outcome_column", "outcome_from")}
    (out / "model_info.json").write_text(json.dumps({**old, "engine": "Google Meridian 2.2.2"}), encoding="utf-8")
    meridian_export.main_export(["--model", str(model_of("meridian", out)), "--out", str(out), "--config", str(path)])
    assert info(out) == {**old, "outcome_column": "orders", "outcome_from": "config"}


OLD = {"revenue, the default then": ({"outcome": "revenue"}, "kpi", "name"),
       "a count someone gave": ({"outcome": "orders"}, "orders", "option"),
       "money someone gave to 0.12.4": ({"outcome": "revenue", "outcome_from": "option"}, "revenue", "option"),
       "read from its name": ({"outcome": "kpi", "outcome_from": "name"}, "kpi", "name")}


@pytest.mark.parametrize("engine", [e for e in ENGINES if e != "meridian"])
@pytest.mark.parametrize("case", OLD)
def test_an_older_export_of_orders_becomes_a_count_without_a_new_fit(tmp_path, engine_free, engine, case):  # noqa: F811
    """0.12.3 fitted orders and wrote revenue. Nobody chose that, so
    exporting the same fit again corrects it; what someone gave stays."""
    was, outcome, comes_from = OLD[case]
    path, out, module = project(tmp_path, engine, "orders"), tmp_path / "out", ENGINES[engine]
    module.main_fit(["--config", str(path), "--out", str(out)])
    old = {k: v for k, v in info(out).items() if k not in ("outcome_column", "outcome_from")}
    (out / "model_info.json").write_text(json.dumps({**old, **was}), encoding="utf-8")
    module.main_export(["--model", str(model_of(engine, out)), "--out", str(out)])
    assert info(out) == {**old, "outcome": outcome, "outcome_column": "orders", "outcome_from": comes_from}


@pytest.mark.parametrize("was, now, said", [
    ({"outcome": "orders"}, {"outcome": "revenue", "outcome_from": "default"},
     ' That export\'s outcome was given as "orders", and this one says "revenue". If "orders" is right, export again '
     'with --outcome "orders".'),
    ({"outcome": "kpi", "outcome_from": "option"}, {"outcome": "KPI", "outcome_from": "name"}, ""),
    ({"outcome": "kpi", "outcome_from": "name"}, {"outcome": "revenue", "outcome_from": "default"}, ""),
    ({"outcome": "orders"}, {"outcome": "revenue", "outcome_from": "option"}, "")])
def test_an_outcome_isnt_kept_from_another_fit_and_that_is_said(tmp_path, was, now, said):
    (tmp_path / "model_info.json").write_text(json.dumps(now), encoding="utf-8")
    kept, note = carry_forward(tmp_path, {"model_name": "Shop", **was}, tmp_path / "model", named=False)
    assert kept == [] and info(tmp_path) == now
    assert note.startswith("Not kept from the previous export") and note.endswith(f"weren't carried over.{said}")


# ------------------------------------------- the one rule: is this a count?

def said_by(outcome, column="", comes_from="", engine="rapid-mmm hb (PyMC 6.4.0)") -> Recorded:
    return Recorded(outcome, column, comes_from, engine)


HB, MERIDIAN = {"target_column": "orders"}, {"coord_to_columns": {"kpi": "orders"}}
IN_MERIDIAN = said_by("revenue", engine="Google Meridian 2.2.2")                 # made before 0.12.4


def fitted_on(column: str, kpi_type: str, **coords) -> dict:
    return {"coord_to_columns": {"kpi": column, **coords}, "kpi_type": kpi_type}


@pytest.mark.parametrize("model, config, says", [
    *((said_by(label), None, "label") for label in ("kpi", "KPI", "orders", "Conversions", "non_revenue", "Commandes")),
    *((said_by(label), None, None) for label in ("revenue", "order_value", "sales", "y", "")),
    # Made before 0.12.4, when every fit said revenue: the fit config has the column.
    (said_by("revenue"), HB, "column"), (said_by("Revenue"), HB, "column"),
    (said_by("revenue"), {"target_column": "y"}, None), (said_by("revenue"), {}, None), (said_by("sales"), HB, None),
    (IN_MERIDIAN, MERIDIAN, "column"),
    # A kpi_type is someone's choice for Meridian, and for no other engine.
    (IN_MERIDIAN, fitted_on("orders", "revenue"), None), (IN_MERIDIAN, fitted_on("bookings", "revenue"), None),
    (said_by("revenue"), fitted_on("orders", "revenue"), "column"),
    # Orders can have been worth revenue to Meridian (revenue_per_kpi), and only its own config shows that.
    (said_by("revenue", "orders", "", "Google Meridian 2.2.2"), None, None), (IN_MERIDIAN, HB, None),
    # 0.3.0 named the engine only as the source of its health figures.
    (Recorded.of({"outcome": "revenue", "outcome_column": "orders", "health": {"source": "Google Meridian"}}), None, None),
    # init wrote it by itself for a name it couldn't read before 0.12.4, so nobody chose that.
    *((IN_MERIDIAN, fitted_on(name, "revenue"), "column") for name in ("sign_ups", "Commandes", "Réservations")),
    # A count that has a price per unit gives revenue. Without one, the config was changed after the fit.
    (IN_MERIDIAN, fitted_on("orders", "non_revenue", revenue_per_kpi="price"), None),
    (IN_MERIDIAN, fitted_on("orders", "non_revenue"), "column"), (IN_MERIDIAN, fitted_on("orders", "non-revenue"), "column"),
    # From 0.12.4 an export records its column, and who said what it is.
    (said_by("revenue", "bookings", "option"), None, None), (said_by("revenue", "bookings", "config"), None, None),
    (said_by("revenue", "sign_ups", "config", "Google Meridian 2.2.2"), None, None),
    (said_by("revenue", "orders", "default", "Google Meridian 2.2.2"), None, "column"),
    (said_by("revenue", "y", "default"), HB, None)])
def test_what_says_that_an_outcome_is_a_count(model, config, says):
    assert outcomes.says_count(model, config) == says
    assert outcomes.counts({"m": model}, {"m": config, "other": MERIDIAN}) == ({"m": says} if says else {})


@pytest.mark.parametrize("model, config, label", [
    (said_by("revenue"), HB, "kpi"), (said_by("revenue"), None, "revenue"), (said_by("Orders"), None, "Orders"),
    (IN_MERIDIAN, MERIDIAN, "orders fitted as revenue"), (IN_MERIDIAN, fitted_on("orders", "revenue"), "revenue"),
    (IN_MERIDIAN, fitted_on("Commandes", "revenue"), "Commandes fitted as revenue"),
    (said_by("kpi", "orders", "config", "Google Meridian 2.2.2"), None, "kpi")])
def test_the_label_that_models_are_compared_by(model, config, label):
    """Two with the same label must agree on whether spend comes off, because
    one answer is written for both. Meridian fitted those orders as money, so
    neither ``kpi`` nor ``revenue`` would do for it."""
    assert outcomes.label_of(model, config) == label


def test_each_model_goes_by_its_own_config_before_the_run_files(tmp_path):
    """A run file names one config for all its models, often another engine's."""
    def write(name: str, config) -> None:
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(config if isinstance(config, str) else json.dumps(config), encoding="utf-8")
    money, shared = fitted_on("bookings", "revenue"), {"target_column": "bookings"}
    write("models/configs/meridian.json", money)
    write("models/configs/damaged.json", "{")
    write("models/configs/empty.json", {})
    write("shared.json", shared)
    names = ("meridian", "hb", "damaged", "empty")
    run = {"models": {name: {"export": f"models/{name}"} for name in names}}

    def read(path):
        return json.loads(path.read_text(encoding="utf-8"))
    configs = outcomes.run_configs({**run, "config": "shared.json"}, tmp_path, read)
    assert configs == {"meridian": money, "hb": shared, "damaged": shared, "empty": shared}
    assert outcomes.run_configs(run, tmp_path, read) == {"meridian": money}
    models = {"meridian": IN_MERIDIAN, "hb": said_by("revenue")}
    assert outcomes.counts(models, configs) == {"hb": "column"}


def test_only_the_models_of_a_count_are_named():
    models = {"hb": said_by("kpi", "orders", "name"), "pymc": said_by("revenue", "revenue", "name"),
              "robyn": said_by("revenue", "bookings", "option"), "meridian": said_by("sales")}
    assert outcomes.counts(models) == {"hb": "label"}


@pytest.mark.parametrize("model, config, name", [
    (said_by("kpi", "orders", "name"), None, "orders"), (said_by("kpi"), HB, "orders"), (said_by("kpi"), None, ""),
    (said_by("Sign-ups", "y", "option"), None, "Sign-ups"), (said_by("revenue"), HB, "orders")])
def test_a_count_is_called_by_its_own_name(model, config, name):
    assert outcomes.name_of(model, config) == name


BY_MERIDIAN = "Google Meridian 2.2.2"
SALES = said_by("revenue", "sales", "default")
OLDER = said_by("revenue", "sales")                                                 # before 0.12.4, nobody had to say


def unsaid(column: str) -> Recorded:
    return said_by("revenue", column, "default")


TWO_MODELS = [
    (said_by("revenue", "revenue", "name"), said_by("kpi", "orders", "name"), "different"),
    (said_by("revenue"), said_by("kpi"), "different"),                              # a count, though not of what
    (said_by("kpi"), said_by("kpi", "orders", "name"), "unknown"),
    (said_by("kpi"), said_by("kpi"), "unknown"),
    (said_by("kpi", "orders", "name"), said_by("kpi", "sign_ups", "name"), "different"),
    (said_by("kpi", "orders", "name"), said_by("kpi", "Commandes", "name"), "unknown"),
    (said_by("revenue", "revenue", "default"), said_by("gmv", "gmv", "option"), "same"),
    (SALES, said_by("revenue", "sales", "config", BY_MERIDIAN), "same"),               # one column
    (SALES, said_by("kpi", "sales", "option"), "same"),                             # nobody said it was money
    (SALES, said_by("revenue", "revenue", "name"), "unknown"),
    (SALES, said_by("kpi", "orders", "name"), "unknown"),
    (said_by("revenue", "kpi", "config", BY_MERIDIAN), said_by("kpi", "kpi", "config", BY_MERIDIAN), "different"),
    (said_by("revenue", "orders", "default", BY_MERIDIAN), said_by("kpi", "orders", "name"), "different"),
    (said_by("revenue", "orders", "default", BY_MERIDIAN), SALES, "different"),
    (said_by("revenue", "orders", "default", BY_MERIDIAN), said_by("revenue", "Orders", "default", BY_MERIDIAN), "same"),
    # A name's capitals and what stands between its words don't matter. Its symbols and its alphabet do.
    (SALES, unsaid("Sales"), "same"), (unsaid("Prix d'or"), unsaid("prix_d\u2019or"), "same"),
    (unsaid("Sales ($)"), unsaid("Sales (#)"), "unknown"),
    (unsaid("KPI_\u58f2\u4e0a"), unsaid("KPI_\u6ce8\u6587\u6570"), "unknown"),                   # sales and orders, in Japanese
    (said_by("sales", "", "option"), said_by("orders", "", "option"), "unknown"),
    # An export made before 0.12.4 reads as today's does. Meridian's label came from the model then too.
    (OLDER, said_by("kpi", "sales", "option"), "same"), (OLDER, said_by("kpi", "orders", "name"), "unknown"),
    (OLDER, said_by("revenue", "revenue", "name"), "unknown"), (said_by("revenue"), said_by("revenue"), "same"),
    (said_by("revenue", "sales", "", BY_MERIDIAN), said_by("kpi", "orders", "name"), "different"),
    # Two names given to one column: two counts, or one of them only says that it is a count.
    (said_by("orders", "y", "option"), said_by("sign_ups", "y", "option"), "different"),
    (said_by("orders", "y", "option"), said_by("kpi", "y", "option"), "same"),
    (said_by("orders", "revenue", "option"), said_by("kpi", "revenue", "option"), "same"),
    # Older exports of one column: Meridian's config says that bookings is money, and nobody asked PyMC-Marketing.
    (said_by("revenue", "bookings", "config", BY_MERIDIAN), said_by("revenue", "bookings"), "unknown"),
    (said_by("revenue", "bookings", "option"), said_by("kpi", "bookings", "option"), "different"),
    (said_by("revenue", "orders", "default", BY_MERIDIAN), said_by("revenue", "revenue", "name"), "different"),
]
MODEL_AND_DATA = [
    (said_by("kpi", "orders", "name"), "revenue", "different"), (said_by("revenue", "revenue", "name"), "orders", "different"),
    (said_by("kpi", "orders", "name"), "sign_ups", "different"), (said_by("kpi", "orders", "name"), "Commandes", "unknown"),
    (said_by("revenue", "revenue", "name"), "gross_revenue", None), (said_by("revenue", "revenue", "name"), "sales", "unknown"),
    (SALES, "revenue", "unknown"), (SALES, "Sales", None), (unsaid("Sales ($)"), "Sales (#)", "unknown"),
    # One column is in one unit, whatever its label, unless Meridian multiplied it by the revenue of one.
    (said_by("revenue", "kpi", "option"), "kpi", None), (said_by("revenue", "purchases", "option"), "purchases", None),
    (said_by("revenue", "orders", "default", BY_MERIDIAN), "orders", None),
    (said_by("revenue", "orders", "config", BY_MERIDIAN), "orders", "unknown"),
    (said_by("revenue", "sales", "config", BY_MERIDIAN), "sales", None),
    # Made before 0.12.4. One that names no column goes by its label.
    (OLDER, "revenue", "unknown"), (OLDER, "orders", "unknown"), (OLDER, "sales", None),
    (said_by("revenue"), "orders", "different"), (said_by("revenue"), "sales", None), (said_by("revenue"), "revenue", None),
    (said_by("kpi"), "orders", None), (said_by("kpi"), "revenue", "different"), (said_by("sales"), "sales", None),
]


@pytest.mark.parametrize("a, b, want", TWO_MODELS)
def test_whether_two_models_count_the_same(a, b, want):
    assert outcomes.between(a, b) == outcomes.between(b, a) == want


@pytest.mark.parametrize("model, column, want", MODEL_AND_DATA)
def test_whether_a_model_counts_what_the_regional_data_holds(model, column, want):
    assert outcomes.beside_data(model, column) == want


def relabelled(model: Recorded, label: str) -> Recorded:
    return replace(model, outcome=label, outcome_from="option")


OF_ORDERS, COMMANDES = said_by("kpi", "orders", "name"), said_by("kpi", "Commandes", "config", BY_MERIDIAN)


@pytest.mark.parametrize("models, column, want", [
    ({"hb": OLDER, "pymc": said_by("revenue", "revenue", "name")}, "", ("revenue", ["hb"])),
    ({"hb": said_by("gmv", "gmv", "option"), "pymc": SALES, "robyn": OLDER}, "", ("revenue", ["pymc", "robyn"])),
    ({"hb": OF_ORDERS, "meridian": COMMANDES}, "", ("Commandes", ["hb"])),            # Meridian's export takes no --outcome
    ({"hb": OF_ORDERS, "meridian": said_by("kpi", "kpi", "config", BY_MERIDIAN)}, "", None),
    ({"hb": said_by("revenue", "bookings"), "pymc": said_by("revenue", "bookings", "option")}, "", ("revenue", ["hb"])),
    ({"hb": SALES, "pymc": unsaid("net")}, "", None), ({"hb": said_by("kpi", "y", "option"), "pymc": SALES}, "", None),
    ({"hb": said_by("kpi", "revenue", "option"), "pymc": OF_ORDERS, "robyn": SALES}, "", ("orders", ["hb", "robyn"])),
    ({"hb": OF_ORDERS}, "Commandes", ("Commandes", ["hb"])), ({"hb": SALES}, "revenue", ("revenue", ["hb"])),
    ({"hb": OF_ORDERS}, "sales", None), ({"meridian": said_by("revenue", "orders", "config", BY_MERIDIAN)}, "orders", None)])
def test_the_label_that_ends_a_doubt(models, column, want):
    assert outcomes.one_label(models, column) == want


def test_a_doubt_ends_once_the_models_named_have_the_label_named():
    """Whatever the names. ``kpi`` for both, say, leaves orders and Commandes as they were."""
    settled = 0
    for a, b, _ in (pair for pair in TWO_MODELS if pair[2] == "unknown"):
        if found := outcomes.one_label({"a": a, "b": b}):
            a, b = (relabelled(r, found[0]) if name in found[1] else r for name, r in (("a", a), ("b", b)))
            assert outcomes.between(a, b) == "same", found
            settled += 1
    for model, column, _ in (pair for pair in MODEL_AND_DATA if pair[2] == "unknown"):
        if found := outcomes.one_label({"a": model}, column):
            assert outcomes.beside_data(relabelled(model, found[0]), column) is None, found
            settled += 1
    assert settled > 10


@pytest.mark.parametrize("model, what", [
    (said_by("kpi", "orders", "name"), "orders"), (said_by("kpi"), "kpi"), (said_by("revenue", "y", "option"), "revenue"),
    (SALES, "sales"), (OLDER, "sales"), (said_by("revenue", "Revenue CAD", "name"), "revenue"), (said_by(""), "not named"),
    (said_by("net", "sales"), "net"), (said_by("kpi", "revenue", "option"), "revenue as a count"),
    (said_by("revenue", "orders", "default", BY_MERIDIAN), "orders fitted as revenue")])
def test_what_a_model_counts_in_a_list(model, what):
    assert outcomes.counts_what(model) == what


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path, content) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content if isinstance(content, str) else json.dumps(content), encoding="utf-8")


@pytest.mark.parametrize("comes_from, profile, config, says", [
    ("option", True, None, None), ("default", True, None, "column"),
    (None, True, None, "column"), (None, False, HB, "column"), (None, False, None, None)])
def test_the_rule_reads_a_loaded_export_as_it_reads_its_record(tmp_path, engine_free, comes_from, profile,  # noqa: F811
                                                               config, says):
    """The dashboard asks about loaded results, the refresh about the record."""
    path, out = project(tmp_path, "robyn", "orders"), tmp_path / "out"
    robyn_export.main_fit(["--config", str(path), "--out", str(out), "--outcome", "revenue"])
    record = {k: v for k, v in info(out).items() if k not in ("outcome_from", "outcome_column")}
    write_json(out / "model_info.json", {**record, "outcome_from": comes_from, "outcome_column": "orders"}
               if comes_from else record)
    if not profile:                                                         # a fit from before 0.12.2
        (out / "data_profile.json").unlink()
    assert [outcomes.says_count(m, config) for m in (MMMResults.load(out), Recorded.read(out, read_json))] == [says, says]


OF_MERIDIAN = {"outcome": "revenue", "engine": "Google Meridian 2.2.2"}


def older_export(tmp_path, says: dict, config=None, column=None):
    """An export of orders as a version before 0.12.4 wrote it, as
    models/shop: what its model_info ``says`` of the outcome, the config
    beside it, and the ``column`` its data profile names (from 0.12.2)."""
    path, out = project(tmp_path, "robyn", "orders"), tmp_path / "models" / "shop"
    robyn_export.main_fit(["--config", str(path), "--out", str(out)])
    record = {k: v for k, v in info(out).items() if k not in ("outcome", "outcome_column", "outcome_from")}
    write_json(out / "model_info.json", {**record, **says})
    profile = out / "data_profile.json"
    assert read_json(profile)["columns"]["outcome"] == "orders"             # a fit writes the column it read
    if column is None:
        profile.unlink()
    else:
        write_json(profile, {**read_json(profile), "columns": {"outcome": column}} if isinstance(column, str) else column[0])
    if config:
        write_json(out.parent / "configs" / "shop.json", config)
    return out


@pytest.mark.parametrize("says, config, column, comes_from, money", [
    ({"outcome": "revenue"}, HB, "orders", "default", False),
    ({"outcome": "revenue"}, {"target_column": "revenue"}, "revenue", "default", True),
    ({"outcome": "revenue"}, None, "", "", True),
    ({"outcome": "orders"}, {"target_column": "y"}, "y", "option", False),              # someone gave --outcome orders
    ({}, HB, "orders", "default", False),                                               # some don't name an outcome at all
    (OF_MERIDIAN, fitted_on("orders", "revenue"), "orders", "config", True),
    (OF_MERIDIAN, fitted_on("sign_ups", "revenue"), "sign_ups", "default", False),
    (OF_MERIDIAN, MERIDIAN, "orders", "default", False),
    ({"engine": "Google Meridian 2.2.2"}, MERIDIAN, "orders", "default", False),
    # One from 0.12.4 goes by what it records, whatever the config says now.
    ({"outcome": "revenue", "outcome_column": "bookings", "outcome_from": "option"}, HB, "bookings", "option", True),
    ({"outcome": "revenue", "outcome_column": "orders", "outcome_from": "default"}, {"target_column": "revenue"}, "orders",
     "default", False)])
def test_an_older_export_takes_its_column_from_the_config_beside_it(tmp_path, monkeypatch, engine_free, says,  # noqa: F811
                                                                    config, column, comes_from, money):
    """So the budget tools, which read no run file, take no spend off orders
    either (issue 152). These fits are from before 0.12.2, without a data profile."""
    out = older_export(tmp_path, says, config)
    got = MMMResults.load(out)
    assert (got.outcome_column, got.outcome_from, got.money_outcome) == (column, comes_from, money)
    assert got.outcome == says.get("outcome", "outcome")                                # the label stays the export's own
    monkeypatch.chdir(out)
    assert MMMResults.load(".").outcome_column == column                                # opened from inside its folder too


REVENUE, ORDERS = {"outcome": "revenue"}, "orders"


@pytest.mark.parametrize("says, fitted, config, column, comes_from, money", [
    # The config is for another outcome now, so it says nothing about this export.
    (REVENUE, "revenue", HB, "revenue", "", True), (REVENUE, ORDERS, {"target_column": "revenue"}, ORDERS, "", False),
    (OF_MERIDIAN, "revenue", fitted_on(ORDERS, "non_revenue"), "revenue", "", True),
    # Without a config, the fit's own file still names the column.
    (REVENUE, ORDERS, None, ORDERS, "", False), (REVENUE, "revenue", None, "revenue", "", True),
    # A config of the same outcome says whether somebody chose the label.
    (REVENUE, ORDERS, HB, ORDERS, "default", False), ({"outcome": "orders"}, "y", {"target_column": "y"}, "y", "option", False),
    (OF_MERIDIAN, ORDERS, fitted_on(ORDERS, "revenue"), ORDERS, "config", True),
    (OF_MERIDIAN, "sign_ups", fitted_on("sign_ups", "revenue"), "sign_ups", "default", False),
    (OF_MERIDIAN, ORDERS, MERIDIAN, ORDERS, "default", False),
    # For Meridian the column isn't enough. Its config may have priced the orders, and nothing else shows it.
    (OF_MERIDIAN, ORDERS, None, ORDERS, "", True), (OF_MERIDIAN, ORDERS, HB, ORDERS, "", True),
    (OF_MERIDIAN, ORDERS, fitted_on("sign_ups", "revenue"), ORDERS, "", True),
    (OF_MERIDIAN, ORDERS, fitted_on(ORDERS, "non_revenue", revenue_per_kpi="price"), ORDERS, "config", True),
    # A profile that names no column leaves it to the config.
    *((REVENUE, [damaged], HB, ORDERS, "default", False)
      for damaged in ("{", "[]", {}, {"columns": [ORDERS]}, {"columns": {}}, {"columns": {"outcome": None}})),
    # One from 0.12.4 goes by what it records.
    ({**REVENUE, "outcome_column": "revenue", "outcome_from": "name"}, ORDERS, HB, "revenue", "name", True)])
def test_an_older_export_goes_by_the_column_it_was_fitted_on(tmp_path, engine_free, says, fitted, config,  # noqa: F811
                                                             column, comes_from, money):
    """init run again in the same folder for orders made an old export of revenue a count."""
    out = older_export(tmp_path, says, config, fitted)
    got = MMMResults.load(out)
    assert (got.outcome_column, got.outcome_from, got.money_outcome) == (column, comes_from, money)
    record = Recorded.read(out, read_json)                                              # a refresh reads the same
    assert (record.outcome_column, record.outcome_from) == (column, comes_from)


def test_a_run_files_config_is_asked_only_about_its_own_outcome(tmp_path, engine_free):  # noqa: F811
    model = MMMResults.load(older_export(tmp_path, OF_MERIDIAN, column="orders"))
    asked = (None, fitted_on("sign_ups", "revenue"), MERIDIAN, fitted_on("orders", "revenue"))
    assert [outcomes.says_count(model, config) for config in asked] == [None, None, "column", None]


def link(place, folder) -> None:
    """``place`` as a link to a folder; Windows makes one without extra rights only as a junction."""
    place.parent.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        import _winapi
        _winapi.CreateJunction(str(folder), str(place))
    else:
        place.symlink_to(folder, target_is_directory=True)


@pytest.mark.parametrize("beside", ["the link", "the folder", "both"])
def test_a_linked_export_gives_one_answer(tmp_path, engine_free, beside):  # noqa: F811
    """The budget tools looked for the config beside the folder, the page and
    a refresh beside the link, so one of them could take orders for money."""
    out, place = older_export(tmp_path, REVENUE), tmp_path / "links" / "latest"
    link(place, out)
    if beside != "the folder":
        write_json(place.parent / "configs" / "latest.json", HB)
    if beside != "the link":
        write_json(out.parent / "configs" / "shop.json", HB if beside == "the folder" else {"target_column": "revenue"})
    run = {"models": {"shop": {"export": "links/latest"}}}
    assert outcomes.run_configs(run, tmp_path, read_json) == {"shop": HB}
    assert MMMResults.load(place).outcome_column == Recorded.read(place, read_json).outcome_column == "orders"
