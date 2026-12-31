"""The client report stops when the outcome is a count, such as orders (issue
153). It is written for money: it called orders revenue and gave their return
per $1, even for exports that said they held a count. The rule itself is
tested in test_outcomes, and the refresh's in test_cli_refresh."""

import json

import pytest

for module in ("pandas", "reportlab"):
    pytest.importorskip(module)

from engine_commands import FITS, engine_free, info, project  # noqa: E402, F401  (a fixture)
from rapid_mmm import i18n, outcomes  # noqa: E402
from rapid_mmm.cli.connect import shell_word  # noqa: E402
from rapid_mmm.errors import UserValueError  # noqa: E402
from rapid_mmm.report import cli, data  # noqa: E402

HB, PYMC, MERIDIAN, ROBYN = "rapid-mmm hb (PyMC 6.4.0)", "PyMC-Marketing 1.5.0", "Google Meridian 2.2.2", "Robyn 3.12.1"
ENGINE = {"hb": HB, "pymc": PYMC, "meridian": MERIDIAN, "robyn": ROBYN}


def model(engine: str, outcome="revenue", column="", comes_from="") -> outcomes.Recorded:
    return outcomes.Recorded(outcome, column, comes_from, ENGINE[engine])


def stop(models: dict, configs: dict | None = None) -> UserValueError:
    with pytest.raises(UserValueError) as e:
        data.stop_on_a_count("report.json", models, configs or {})
    return e.value


# ------------------------------------------------------------- the messages

WHY = "the report is written for money. It would call the {} revenue and compare them with the spend."
BUILD = "build the dashboard instead: rapid-mmm dashboard --run report.json."
RENAME = "If {} is money, rename the column in the data file, then run rapid-mmm init and every fit again."
KPI_TYPE = (' For Meridian, "kpi_type" in its config says which. For a count, set it to "non_revenue" and fit it again. '
            'For money, set it to "revenue" and export it again with --config.')


def labelled(*engines, column="orders", **others) -> dict:
    """Exports that say they hold a count of this column."""
    return {**{e: model(e, "kpi", column, "name") for e in engines}, **others}


def older(*engines, column="orders", **others) -> dict:
    """Exports that say revenue only by default."""
    return {**{e: model(e, "revenue", column, "default") for e in engines}, **others}


MONEY = {"robyn": model("robyn", "revenue", "revenue", "name")}
MESSAGES = {
    "the label says it": (
        labelled("hb", "pymc", "robyn"), "the outcome of hb, pymc and robyn (orders) is a count", "orders",
        f"{BUILD} If the outcome is money, export hb, pymc and robyn again with --outcome revenue."),
    "with Meridian": (
        labelled("hb", "meridian"), "the outcome of hb and meridian (orders) is a count", "orders",
        f"{BUILD} If the outcome is money, export hb again with --outcome revenue. For Meridian, set \"kpi_type\" to "
        '"revenue" in its config and fit it again.'),
    "with Meridian fitted as revenue": (
        {**labelled("hb"), **older("meridian")}, "the outcome of hb and meridian (orders) is a count", "orders",
        f"{BUILD} If the outcome is money, export hb again with --outcome revenue. For Meridian, set \"kpi_type\" to "
        '"revenue" in its config and export it again with --config.'),
    "Meridian alone": (
        labelled("meridian"), "the outcome of meridian (orders) is a count", "orders",
        f"{BUILD} If the outcome is money, set \"kpi_type\" to \"revenue\" in Meridian's config and fit it again."),
    "a name init took for money, with Meridian": (
        labelled("hb", "pymc", "meridian", column="Commandes"),
        "the outcome of hb, pymc and meridian (Commandes) is a count", "Commandes", f"{BUILD} {RENAME.format('Commandes')}"),
    "such a name without Meridian": (
        labelled("hb", column="Commandes"), "the outcome of hb (Commandes) is a count", "Commandes",
        f"{BUILD} If the outcome is money, export hb again with --outcome revenue."),
    "one count among four": (
        {**labelled("pymc"), **MONEY, "hb": model("hb"), "meridian": model("meridian")},
        "the outcome of pymc (orders) is a count", "orders",
        f"{BUILD} If the outcome is money, export pymc again with --outcome revenue."),
    "revenue by default": (
        older("hb", "pymc", "robyn"),
        'hb, pymc and robyn are exported as "revenue", but their outcome column, orders, looks like a count', "orders",
        f"if orders is a count, export each model again with --outcome kpi, then {BUILD} If orders is money, export each "
        "model again with --outcome revenue."),
    "revenue by default, with Meridian": (
        older("hb", "meridian"),
        'hb and meridian are exported as "revenue", but their outcome column, orders, looks like a count', "orders",
        f"if orders is a count, export each model again with --outcome kpi, then {BUILD} If orders is money, export each "
        f"model again with --outcome revenue.{KPI_TYPE}"),
    "revenue by default, Meridian alone": (
        older("meridian"), 'meridian is exported as "revenue", but its outcome column, orders, looks like a count', "orders",
        f"if orders is a count, set \"kpi_type\" to \"non_revenue\" in Meridian's config and fit it again, then {BUILD} "
        'If orders is money, set "kpi_type" to "revenue" there and export it again with --config.'),
    "revenue by default, two of three": (
        older("hb", "pymc", **MONEY),
        'hb and pymc are exported as "revenue", but their outcome column, orders, looks like a count', "orders",
        f"if orders is a count, export hb and pymc again with --outcome kpi, then {BUILD} If orders is money, export hb "
        "and pymc again with --outcome revenue."),
    "revenue by default, one of two": (
        older("hb", **MONEY), 'hb is exported as "revenue", but its outcome column, orders, looks like a count', "orders",
        f"if orders is a count, export it again with --outcome kpi, then {BUILD} If orders is money, export it again with "
        "--outcome revenue."),
    "revenue by default, a name init took for money": (
        older("hb", "pymc", "meridian", column="Commandes"),
        'hb, pymc and meridian are exported as "revenue", but their outcome column, Commandes, looks like a count',
        "Commandes",
        "if Commandes is a count, export hb and pymc again with --outcome kpi. For Meridian, set \"kpi_type\" to "
        '"non_revenue" in its config and fit it again. Then build the dashboard instead: rapid-mmm dashboard --run '
        f"report.json. {RENAME.format('Commandes')}"),
    "such a name, Meridian alone": (
        older("meridian", column="sign_ups"),
        'meridian is exported as "revenue", but its outcome column, sign_ups, looks like a count', "sign_ups",
        "if sign_ups is a count, set \"kpi_type\" to \"non_revenue\" in Meridian's config and fit it again. Then "
        f"{BUILD} {RENAME.format('sign_ups')}")}


@pytest.mark.parametrize("case", MESSAGES)
@pytest.mark.parametrize("lang", ["en", "fr"])
def test_the_stop_says_what_is_counted_and_what_to_do(case, lang):
    models, what, called, next_step = MESSAGES[case]
    with i18n.use(lang):                               # in English, as every stop is
        e = stop(models)
    assert (e.what, e.why, e.next_step) == (f"{what}, and the client report can't show one yet.", WHY.format(called),
                                            next_step)


def test_a_count_with_no_name_is_called_the_count():
    e = stop({"hb": model("hb", "kpi")})
    assert e.what == "the outcome of hb is a count, and the client report can't show one yet."
    assert e.why == ("the report is written for money. It would call the count revenue and compare it with the spend.")


def test_the_dashboards_command_can_be_pasted(tmp_path):
    run = tmp_path / "two words" / "report.json"
    with pytest.raises(UserValueError) as e:
        data.stop_on_a_count(run, labelled("hb"), {})
    assert f"rapid-mmm dashboard --run {shell_word(str(run))}. " in e.value.next_step
    assert shell_word(str(run)) != str(run)


@pytest.mark.parametrize("models", [
    {"hb": model("hb", "revenue", column, "name" if column == "order_value" else "default"),
     "meridian": model("meridian", "revenue", column, "default")} for column in ("order_value", "sales", "y")] + [
    {"hb": model("hb", "revenue", "bookings", "option")}, {"meridian": model("meridian", "revenue", "orders", "config")},
    {e: model(e) for e in ENGINE}])
def test_money_goes_on(models):
    """The last ones are older exports that no file of the fit says more about."""
    data.stop_on_a_count("report.json", models, {})


# --------------------------------------------------- the report's own loader

class GoesOn(Exception):
    """The loader is past the stop."""


@pytest.fixture
def run_of(tmp_path, monkeypatch, engine_free):  # noqa: F811
    """A run of models fitted by each engine's own command, with its library
    stood in for: {name: (engine, outcome column, the config's other keys, the
    command's other options)}. Returns the run file."""
    def built(models: dict, **run):
        entries = {}
        for name, (engine, column, named, options) in models.items():
            path, out = project(tmp_path, engine, column, **named), tmp_path / name
            FITS[engine](["--config", str(path), "--out", str(out), *options])
            write(out / "model_info.json", {**info(out), "engine": ENGINE[engine]})
            entries[name] = {"export": name, "engine": engine}
        path.unlink()                                  # nothing here is a model's own config unless a test writes it
        write(tmp_path / "report.json", {"client": "Shop", "models": entries, **run})
        return tmp_path / "report.json"

    def past(*_, **__):
        raise GoesOn
    monkeypatch.setattr(data.currencies, "of_run", past)
    return built


def write(path, content) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(content), encoding="utf-8")


def from_before(folder, column: bool = True) -> None:
    """The export as a version before 0.12.4 wrote it: revenue, whatever the
    column. ``column``: whether it has the data profile of 0.12.2 on."""
    record = {k: v for k, v in info(folder).items() if k not in ("outcome_column", "outcome_from")}
    write(folder / "model_info.json", {**record, "outcome": "revenue"})
    if not column:
        (folder / "data_profile.json").unlink()


def goes_on(run) -> bool:
    try:
        data.load(run)
    except GoesOn:
        return True
    except UserValueError as e:
        assert e.what.endswith(", and the client report can't show one yet.")
        return False


@pytest.mark.parametrize("engine, column, named, options, on", [
    ("hb", "orders", {}, [], False), ("pymc", "orders", {}, [], False), ("robyn", "orders", {}, [], False),
    ("hb", "y", {}, ["--outcome", "orders"], False), ("hb", "y", {}, [], True), ("hb", "order_value", {}, [], True),
    ("hb", "bookings", {}, ["--outcome", "revenue"], True),
    ("meridian", "orders", {"kpi_type": "non_revenue"}, [], False), ("meridian", "orders", {}, [], False),
    ("meridian", "orders", {"kpi_type": "revenue"}, [], True),
    ("meridian", "sign_ups", {"kpi_type": "revenue"}, [], False),
    ("meridian", "Commandes", {"kpi_type": "revenue"}, [], False),
    ("meridian", "Commandes", {"kpi_type": "non_revenue"}, [], False),
    # The way out for such a name: another one, and the fits again.
    ("meridian", "order_value", {"kpi_type": "revenue"}, [], True)])
def test_a_new_fit_of_a_count_stops_the_report(run_of, engine, column, named, options, on):
    assert goes_on(run_of({"shop": (engine, column, named, options)})) is on


ORDERS = {"target_column": "orders"}
COUNTED = {"coord_to_columns": {"kpi": "orders", "revenue_per_kpi": "price"}, "kpi_type": "non_revenue"}
NOT_SAID = {"coord_to_columns": {"kpi": "orders"}}


@pytest.mark.parametrize("engine, fitted_on, profile, own, shared, on", [
    # No data profile (before 0.12.2): a config names the column, the model's own before the run file's.
    ("hb", "orders", False, None, None, True), ("hb", "orders", False, None, ORDERS, False),
    ("hb", "orders", False, ORDERS, None, False), ("hb", "orders", False, {"target_column": "revenue"}, ORDERS, True),
    ("meridian", "orders", False, None, NOT_SAID, False),
    # With one, it names the column whatever a config says now.
    ("hb", "orders", True, None, None, False), ("hb", "revenue", True, None, ORDERS, True),
    # Meridian's needs its own kind of config, which can also give the orders a price.
    ("meridian", "orders", True, None, None, True), ("meridian", "orders", True, None, ORDERS, True),
    ("meridian", "orders", True, None, NOT_SAID, False), ("meridian", "orders", True, None, COUNTED, True)])
def test_an_older_export_of_a_count_stops_the_report_too(run_of, tmp_path, engine, fitted_on, profile, own, shared, on):
    run = run_of({"shop": (engine, fitted_on, {}, [])}, **({"config": "fit_config.json"} if shared else {}))
    from_before(tmp_path / "shop", column=profile)
    for path, config in ((tmp_path / "configs" / "shop.json", own), (tmp_path / "fit_config.json", shared)):
        if config:
            write(path, config)
    assert goes_on(run) is on


def test_one_count_among_four_stops_it_even_when_its_health_fails(run_of, tmp_path):
    """It has the same outcome as the models that are shown."""
    run = run_of({"hb": ("hb", "y", {}, []), "pymc": ("pymc", "orders", {}, []), "robyn": ("robyn", "y", {}, []),
                  "meridian": ("meridian", "y", {}, [])})
    write(tmp_path / "pymc" / "model_info.json", {**info(tmp_path / "pymc"), "health": {"status": "FAIL"}})
    with pytest.raises(UserValueError) as e:
        data.load(run)
    assert e.value.what == "the outcome of pymc (orders) is a count, and the client report can't show one yet."


def test_nothing_is_written_when_the_report_stops(run_of, tmp_path, capsys):
    run = run_of({"hb": ("hb", "orders", {}, []), "pymc": ("pymc", "orders", {}, [])})
    capsys.readouterr()
    before = {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    with pytest.raises(UserValueError, match="is a count"):
        cli.main([str(run), "--out", str(tmp_path / "out")])
    assert {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()} == before
    assert not (tmp_path / "out").exists() and capsys.readouterr().out == ""


def test_a_truth_file_is_never_asked_what_the_outcome_is(run_of, tmp_path):
    """The run file's config is read through the report's own reader."""
    run = run_of({"shop": ("hb", "orders", {}, [])}, config="truth/fit.json")
    from_before(tmp_path / "shop", column=False)
    write(tmp_path / "truth" / "fit.json", ORDERS)
    assert goes_on(run)
