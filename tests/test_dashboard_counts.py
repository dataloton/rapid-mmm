"""The dashboard of models whose outcome is a count, such as orders (issue 152).

A count has no currency: only spend does. Nobody told the models what one
order is worth, so the page has no break-even and no profit, and its ROI is
orders per unit of spend, often under 0.01. A page about money stays as it was.

The pages are read as a reader sees them (tests/dashboard_helpers.py).
"""

from __future__ import annotations

import csv
import json
import re
import shutil
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from dashboard_helpers import E, ROOT, embedded, node, read_page  # noqa: F401  (node is a fixture)
from rapid_mmm import dashboard, i18n, outcomes
from rapid_mmm.cli import refresh
from rapid_mmm.compare import compare_models
from rapid_mmm.every_model import every_model_answer
from rapid_mmm.evidence import mta_crosscheck
from rapid_mmm.models import ModelSet
from rapid_mmm.results import MMMResults

A = ROOT / "data"
LANGS = ("en", "fr")
TV = 600_000                                            # where the planner's TV slider is moved to
ORDER = 400                                             # units of revenue to one order
OF_THE_OUTCOME = {"incremental_outcome", "roi", "mroi", "lift", "actual", "predicted", "forecast", "lower", "upper",
                  "forecast_arima", "lower_arima", "upper_arima", "total_outcome", "baseline_outcome", "lift_ci",
                  "experiment_roi", "standard_error"}
COUNT = {"outcome": "kpi", "outcome_column": "orders", "outcome_from": "name"}
MONEY = {"outcome": "revenue", "outcome_column": "revenue", "outcome_from": "name"}
OLDER = {"outcome": "revenue"}                          # every export before 0.12.4 that wasn't given --outcome


def in_orders(value, inside=False):
    """An export's model_info with its outcome in orders."""
    if isinstance(value, dict):
        return {k: in_orders(v, k in OF_THE_OUTCOME) for k, v in value.items()}
    if isinstance(value, list):
        return [in_orders(v, inside) for v in value]
    return value / ORDER if inside and isinstance(value, (int, float)) else value


def export(source: Path, out: Path, says: dict) -> Path:
    """A copy of a sample's export that explains orders, paid for in euros."""
    out.mkdir(parents=True)
    for path in source.glob("*.csv"):
        with path.open(encoding="utf-8", newline="") as f:
            rows = list(csv.DictReader(f))
        with (out / path.name).open("w", encoding="utf-8", newline="") as f:
            written = csv.DictWriter(f, list(rows[0]))
            written.writeheader()
            written.writerows({k: repr(float(v) / ORDER) if k in OF_THE_OUTCOME and v else v for k, v in row.items()}
                              for row in rows)
    info = in_orders(json.loads((source / "model_info.json").read_text(encoding="utf-8")))
    (out / "model_info.json").write_text(json.dumps({**info, "currency": "EUR", **says}), encoding="utf-8")
    return out


def sample_a(folder: Path, configs: dict | None = None, **says) -> str:
    """Sample A's models with what each export says, beside its no-media
    forecast (from before 0.12.4: it says revenue) and its attribution."""
    names = json.loads((A / "models.json").read_text(encoding="utf-8"))
    for name, said in says.items():
        export(A / names[name], folder / name, said)
    export(A / names["arima"], folder / "arima", OLDER)
    shutil.copytree(A / names["mta"], folder / "mta")
    (folder / "configs").mkdir()
    for name, config in (configs or {}).items():
        (folder / "configs" / f"{name}.json").write_text(json.dumps(config), encoding="utf-8")
    listed = folder / "models.json"
    listed.write_text(json.dumps({name: name for name in (*says, "arima", "mta")}), encoding="utf-8")
    return str(listed)


def texts(value) -> list[str]:
    """Every text of a page as one line each: visible, on hover, folded away, and in its charts."""
    if isinstance(value, dict):
        return [s for v in value.values() for s in texts(v)]
    if isinstance(value, list):
        return [s for v in value for s in texts(v)]
    return [re.sub(r"\s", " ", value)] if isinstance(value, str) else []


def made(node, source: str, folder: Path) -> SimpleNamespace:
    page = dashboard.build(source, folder / "site")
    return SimpleNamespace(page=page, payload=embedded(page), read={
        lang: read_page(node, page, f"?lang={lang}", slide={"tv": TV}) for lang in LANGS})


@pytest.fixture(scope="module")
def orders(node, tmp_path_factory):
    folder = tmp_path_factory.mktemp("orders")
    return made(node, sample_a(folder / "models", meridian=COUNT, pymc=COUNT, robyn=COUNT), folder)


@pytest.fixture(scope="module")
def customers(node, tmp_path_factory):
    """Sample B, a model by region with creatives, as exported before 0.12.4:
    only the fit config ``init`` wrote beside it says the outcome is a count."""
    folder = tmp_path_factory.mktemp("customers")
    models = export(A / "hb" / "hb_sample", folder / "models" / "hb", OLDER)
    (folder / "models" / "configs").mkdir()
    (folder / "models" / "configs" / "hb.json").write_text('{"target_column": "new_customers"}', encoding="utf-8")
    got = made(node, str(models), folder)
    got.region = got.payload["geos"][0]
    got.in_region = {lang: read_page(node, got.page, f"?lang={lang}&geo={got.region}", slide={"tv": TV}) for lang in LANGS}
    return got


@pytest.fixture(scope="module")
def both(node, tmp_path_factory):
    """Two models of orders and one of revenue. They are only warned about."""
    folder = tmp_path_factory.mktemp("both")
    return made(node, sample_a(folder / "models", meridian=COUNT, pymc=COUNT, robyn=MONEY), folder)


def said(lang: str, key: str, **params) -> str:
    with i18n.use(lang):
        return re.sub(r"\s", " ", i18n.t(key, **params))


# ---------------------------------------------------------------- only spend has a currency

AN_AMOUNT = {"en": re.compile(r"€\d+(?:[.,]\d+)*[kM]?"), "fr": re.compile(r"\d{1,3}(?: \d{3})*(?:,\d+)?(?: [kM])? €")}


def numbers(value, spend: bool = False) -> list[float]:
    """Every number of a payload under a key about spend."""
    if isinstance(value, dict):
        return [n for k, v in value.items() for n in numbers(v, "spend" in k)]
    if isinstance(value, list):
        return [n for v in value for n in numbers(v, spend)]
    return [value] if spend and isinstance(value, (int, float)) else []


def spends(payload: dict, lang: str) -> set[str]:
    """Every spend a page can show, as it writes it: the payload's own, what
    each plan moves, and the planner's with TV moved."""
    found = numbers(payload)
    for model in payload["per_model"].values():
        found += [c["scenario_spend"] - c["current_spend"] for plans in model["optimizer"].values()
                  for plan in plans.values() for c in plan["channels"]]
        total, tv = model["summary"]["total_spend"], model["curves"]["tv"]["current_spend"]
        found += [TV, total - tv + TV, TV - tv]
    with i18n.use(lang):
        return {re.sub(r"\s", " ", dashboard.money(abs(v), "EUR")) for v in found}


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize("which", ["orders", "customers", "one region"])
def test_every_amount_with_a_currency_is_a_spend(orders, customers, which, lang):
    page, allowed = (orders.read, spends(orders.payload, lang)) if which == "orders" else (
        customers.read, spends(customers.payload, lang))
    if which == "one region":                           # its creatives stay national
        page = customers.in_region
        allowed |= spends(customers.payload["geo_payloads"][customers.region], lang)
    shown = {tab: {x for s in texts(content) for x in AN_AMOUNT[lang].findall(s)}
             for tab, content in page[lang]["tabs"].items()}
    assert {tab: found - allowed for tab, found in shown.items() if found - allowed} == {}
    assert not [s for s in texts(page[lang]["tabs"]) if "€" in AN_AMOUNT[lang].sub("", s)]
    assert all(shown[tab] for tab in ("overview", "curves", "scenario", "optimiser"))         # spend keeps its own


@pytest.mark.parametrize("lang, change", [("en", "+€400k vs current"), ("fr", "+400 k € vs actuel")])
def test_the_planners_extra_spend_has_its_currency(orders, lang, change):
    """The change in orders on the next card has none."""
    assert change in texts(orders.read[lang]["tabs"]["scenario"]["visible"])


# ---------------------------------------------------------------- no revenue, no break-even, no profit

OF_MONEY = {"en": r"revenue|profit|break-?even|ROI > 1|ROAS|than it costs|pays? back",
            "fr": r"chiffre d.affaires|profit|seuil|ROI > 1|ROAS|ne coûte|rentab"}


@pytest.mark.parametrize("lang", LANGS)
def test_nothing_judges_a_count_as_money(orders, customers, lang):
    """One sentence says why the page has no break-even, and the attribution's
    note says what its ratio is made of for money and for a count."""
    for page, n, tests in ((orders.read, 3, True), (customers.read, 1, False), (customers.in_region, 1, False)):
        why = said(lang, "dash.mroi.count", some=False, models="", n=n)
        seen = [s for s in texts(page[lang]["tabs"]) if re.search(OF_MONEY[lang], s, re.I)]
        assert [s for s in seen if why not in s and "MMM whose outcome isn't revenue" not in s] == []
        assert why in seen and any("MMM whose outcome isn't revenue" in s for s in seen) == tests
        assert [c["annotations"] for c in page[lang]["tabs"]["channels"]["charts"][:2]] == [[], []]     # both ROI charts


@pytest.mark.parametrize("lang, here, tile", [("en", "orders", "Incremental orders"),
                                              ("fr", "commandes", "Effet incrémental (commandes)")])
def test_a_count_is_called_by_its_columns_name(orders, customers, lang, here, tile):
    overview = texts(orders.read[lang]["tabs"]["overview"]["visible"])
    assert overview.count(here) == overview.count(tile) == 3
    overview = texts(customers.read[lang]["tabs"]["overview"]["visible"])
    assert "new customers" in overview and tile.replace(here, "new customers") in overview
    for page in (orders.read, customers.read, customers.in_region):
        assert not [s for s in texts(page[lang]["tabs"]) if re.search(r"\bkpi\b|new_customers", s)]


# ---------------------------------------------------------------- three digits that say something

def rows(page: dict, tab: str, first: str, n: int, part: str = "collapsed") -> list[str]:
    """The cells of a tab's table row that starts with `first`."""
    cells = texts(page["tabs"][tab][part])
    return cells[cells.index(first):][:n]


@pytest.mark.parametrize("lang", LANGS)
def test_a_return_per_unit_of_spend_keeps_three_digits(orders, lang):
    """With two decimals, each of these would read 0.00 or 0.01."""
    shown, returns = orders.payload["labels"], []
    for model, m in orders.payload["per_model"].items():
        for channel, r in m["roi"].items():
            with i18n.use(lang):
                label = f"{i18n.written(shown['channels'][channel])} · {shown['models'][model]}"
                want = [dashboard._digits(r["roi"]), [dashboard._digits(x) for x in r["roi_ci"]],
                        dashboard._digits(r["mroi"]), [dashboard._digits(x) for x in r["mroi_ci"]]]
            want = [said(lang, "page.range", low=x[0], high=x[1]) if isinstance(x, list) else x for x in want]
            assert rows(orders.read[lang], "channels", label, 5) == [label, *want]
            returns += [r["roi"], r["mroi"]]
    assert {dashboard._num(x) for x in returns} == {"0.00", "0.01"}
    assert len({dashboard._digits(x) for x in returns}) == len(returns)
    # Nor does a sentence round them away: a lift test's return on hover, the models' own where they disagree.
    seen = texts(orders.read[lang]["tabs"])
    assert not [s for s in seen if re.search(r"(?<![\d.,])0[.,]0\d(?!\d)", s)]
    assert [s for s in seen if re.search(r"Meridian 0[.,]00337 .*0[.,]00230 .*0[.,]00494.*PyMC 0[.,]00700", s)]


def test_a_creatives_return_keeps_them_too(customers):
    (model,) = customers.payload["per_model"].values()
    returns = {r["creative"]: r["roi"] for r in model["creatives"]["creatives"]}
    assert {c: rows(customers.read["en"], "creatives", c, 4)[3] for c in returns} == {
        c: dashboard._digits(x) for c, x in returns.items()}
    assert {dashboard._num(x) for x in returns.values()} == {"0.00"}


def test_the_page_and_its_sentences_round_the_same_way(node, orders, tmp_path):
    numbers = {0: "0.00", 0.00813: "0.00813", 0.0099951: "0.0100", 0.99951: "1.00", 9.9951: "10.0", 123.4: "123",
               1234.6: "1235", 3.2e-7: "0.000000320", 4e-13: "0.0000000000"}
    payload = json.loads(json.dumps(orders.payload))
    cells = [(m, c) for m in payload["per_model"] for c in payload["per_model"][m]["roi"]]
    for (model, channel), value in zip(cells, numbers, strict=True):
        payload["per_model"][model]["roi"][channel]["roi"] = value
    page = read_page(node, dashboard.write_page(payload, tmp_path))
    names = payload["labels"]
    for (model, channel), (value, text) in zip(cells, numbers.items()):
        assert dashboard._digits(value) == text
        label = f"{names['channels'][channel]} · {names['models'][model]}"
        assert rows(page, "channels", label, 2) == [label, text]


# ---------------------------------------------------------------- orders and revenue on one page

def test_money_keeps_its_break_even_beside_a_count(both):
    page, robyn = both.read["en"], both.payload["per_model"]["robyn"]
    assert page["notice"] is None and "counted" not in robyn
    assert "counted" not in both.payload["evidence"]["benchmarks"][0]       # it may forecast Robyn's revenue
    charts = {c["id"]: c for c in page["tabs"]["channels"]["charts"]}
    assert charts["chart-roi"]["annotations"] == charts["chart-mroi"]["annotations"] == ["break-even (1.0)"]
    head = texts(page["tabs"]["channels"]["collapsed"])[:7]
    assert head == ["Channel", "ROI", "ROI interval", "mROI", "mROI interval", "P(ROI > 1) or models", "Evidence"]
    assert rows(page, "channels", "TV · Meridian", 6)[5] == rows(page, "channels", "TV · PyMC", 6)[5] == "n/a"
    assert rows(page, "channels", "TV · Robyn", 6)[5] == "0 of 15 models"
    # Whether the next euro pays back is said of Robyn alone, and why not of the others.
    assert ("Marginal ROI below 1 means the next unit of spend returns less than it costs: Search, Social and TV in Robyn. "
            "In Meridian and PyMC, the outcome is a count, so ROI here is a number per unit of spend. The models don't know "
            "what the outcome is worth, so they can't say whether spend pays back.") in page["tabs"]["channels"]["visible"]
    overview = page["tabs"]["overview"]["visible"]
    drove = {m: dashboard.money(both.payload["per_model"][m]["summary"]["total_incremental_outcome"],
                                "EUR" if m == "robyn" else "") for m in both.payload["per_model"]}
    assert overview.count("Incremental orders") == 2 and overview.count("Incremental revenue") == 1
    assert rows(page, "overview", "Incremental revenue", 2, "visible") == ["Incremental revenue", drove["robyn"]]
    assert rows(page, "overview", "Incremental orders", 2, "visible") == ["Incremental orders", drove["meridian"]]
    # Each model's returns are rounded as its own outcome is (Robyn's export is in orders too, called revenue).
    words = " ".join(texts(page["tabs"]["compare"]["visible"]))
    assert "Meridian 0.00337 (0.00230 to 0.00494)" in words and "Robyn 0.00, range 0.00–0.00 across" in words


def test_a_money_model_with_no_marginal_roi_isnt_said_to_pay_back(tmp_path):
    """Those of the orders beside it say nothing about whether spend pays."""
    source = sample_a(tmp_path / "models", meridian=COUNT, robyn=MONEY)
    path = Path(source).parent / "robyn" / "channel_summary.csv"
    head, *lines = path.read_text(encoding="utf-8").splitlines()
    assert head.endswith(",mroi")
    path.write_text("\n".join([head, *(line.rsplit(",", 1)[0] + "," for line in lines)]) + "\n", encoding="utf-8")
    assert payload_of(source)["takeaways"]["mroi"] == (
        "In Meridian, the outcome is a count, so ROI here is a number per unit of spend. The model doesn't know what the "
        "outcome is worth, so it can't say whether spend pays back. No marginal ROI for Search, Social and TV in Robyn.")


@pytest.mark.parametrize("says, counted", [
    (OLDER, True), ({"outcome": "revenue", "outcome_column": "y", "outcome_from": "default"}, True), (MONEY, False),
    ({"outcome": "revenue", "outcome_column": "bookings", "outcome_from": "option"}, False)])
def test_a_forecast_is_of_what_the_models_count_unless_it_says_money(tmp_path, says, counted):
    source = sample_a(tmp_path / "models", pymc=COUNT)
    path = Path(source).parent / "arima" / "model_info.json"
    path.write_text(json.dumps({**json.loads(path.read_text(encoding="utf-8")), **says}), encoding="utf-8")
    assert ("counted" in payload_of(source)["evidence"]["benchmarks"][0]) == counted


def test_the_attribution_table_says_what_each_ratio_is_made_of(orders, both):
    """MTA conversions per unit of spend for a count, as the ratio always
    was; the page called them ROAS."""
    linear = orders.payload["evidence"]["mta"][0]["crosscheck"]["channels"][0]["mta"]["linear"]
    roas, each = dashboard._num(linear["roas"]), dashboard._digits(linear["conversions_per_spend"])
    head = ["Channel", "Method", "Spend"]
    for page, cols, cells in ((orders, ["MTA conversions per unit of spend"], [each]),
                              (both, ["MTA ROAS", "MTA conversions per unit of spend"], [roas, each])):
        seen = texts(page.read["en"]["tabs"]["evidence"]["visible"])
        at = next(i for i in range(len(seen)) if seen[i:i + 3] == head)
        assert seen[at + 3:at + 4 + len(cols)] == [*cols, "MTA ÷ Meridian ROI"]
        at = seen.index("Linear")
        assert seen[at + 2:at + 2 + len(cells)] == cells
    chart = {lang: next(c for c in orders.read[lang]["tabs"]["evidence"]["charts"] if c["id"] == "chart-mta-0")
             for lang in LANGS}
    assert chart["en"]["axes"] == ["MTA conversions per unit of spend ÷ MMM ROI (log scale)"]
    assert texts(chart["fr"]["axes"]) == ["Conversions MTA par unité dépensée ÷ ROI MMM (échelle log)"]
    assert "MTA conversions per unit of spend are" in orders.payload["evidence"]["mta"][0]["crosscheck"]["summary"]
    assert ", MTA is " in both.payload["evidence"]["mta"][0]["crosscheck"]["summary"]


def test_revenue_typed_with_a_capital_is_still_money(node, tmp_path):
    """The page reads the label as the tools do, which don't mind the case."""
    source = sample_a(tmp_path / "models", pymc={**MONEY, "outcome": "Revenue", "outcome_from": "option"})
    seen = texts(read_page(node, dashboard.build(source, tmp_path / "site"))["tabs"]["evidence"]["visible"])
    assert "MTA ROAS" in seen and "MTA conversions per unit of spend" not in seen


# ---------------------------------------------------------------- exports from before 0.12.4

CONFIGS = {"meridian": {"coord_to_columns": {"kpi": "orders"}}, "pymc": {"target_column": "orders"},
           "robyn": {"target_column": "orders"}}
SIGN_UPS = {"meridian": {"coord_to_columns": {"kpi": "sign_ups"}, "kpi_type": "revenue"}, "pymc": {"target_column": "sign_ups"}}


def payload_of(source: str) -> dict:
    return dashboard.build_payload(dashboard.load_models(source), source=dashboard.source_folders(source))


def older_and_new(folder: Path, configs: dict, older: list[str]) -> str:
    return sample_a(folder / "models", configs, **{m: OLDER if m in older else COUNT for m in configs})


@pytest.mark.parametrize("older, note", [
    (["pymc"], "PyMC was exported as revenue, but its outcome column, orders, looks like a count, so this page shows it as a "
               "count."),
    (["meridian", "pymc"], "Meridian and PyMC were exported as revenue, but their outcome column, orders, looks like a "
                           "count, so this page shows it as a count.")])
def test_an_older_export_of_orders_is_a_count_and_the_page_says_so(tmp_path, older, note):
    """It says revenue because every export did. Its fit config names the column."""
    payload = payload_of(older_and_new(tmp_path, CONFIGS, older))
    assert payload["counted_note"] == note
    assert {m["counted"] for m in payload["per_model"].values()} == {"orders"}
    assert payload["evidence"]["benchmarks"][0]["counted"]              # it forecasts what the models explain


def test_the_note_names_no_model_that_the_page_leaves_out(tmp_path):
    """One that fails its health check is only listed as failed."""
    failed = {**OLDER, "health": {"status": "FAIL"}}
    payload = payload_of(sample_a(tmp_path / "models", CONFIGS, meridian=COUNT, pymc=failed, robyn=COUNT))
    assert [f["model"] for f in payload["failed_models"]] == ["pymc"] and "counted_note" not in payload


def test_the_note_is_above_every_tab_in_both_languages(orders, customers):
    for lang in LANGS:
        assert orders.read[lang]["notice"] is None
        note = said(lang, "dash.shown_as_count", models="hb-mmm", n=1, column="new_customers")
        assert texts(customers.read[lang]["notice"]) == texts(customers.in_region[lang]["notice"]) == [note]


SHOWN = "exported as revenue, but {} outcome column, {}, looks like a count, so the page shows it as a count."
IN_ITS_CONFIG = ' Meridian takes this from its config: set "kpi_type" to "non_revenue" for a count and fit it again'
OR_MONEY = ', or to "revenue" for money and export it again with --config.'
RENAME = ". If it's money, rename the column in the data file, then run rapid-mmm init and the fit again."


@pytest.mark.parametrize("configs, older, line", [
    (CONFIGS, ["pymc"], f"pymc was {SHOWN.format('its', 'orders')} Export pymc again to settle it; if it's money, add "
                        "--outcome revenue."),
    (CONFIGS, ["pymc", "robyn"], f"pymc and robyn were {SHOWN.format('their', 'orders')} Export pymc and robyn again to "
                                 "settle it; if it's money, add --outcome revenue."),
    # Meridian's export command has no --outcome.
    (CONFIGS, ["meridian"], f"meridian was {SHOWN.format('its', 'orders')}{IN_ITS_CONFIG}{OR_MONEY}"),
    (CONFIGS, ["meridian", "pymc"], f"meridian and pymc were {SHOWN.format('their', 'orders')} Export pymc again to settle "
                                    f"it; if it's money, add --outcome revenue.{IN_ITS_CONFIG}{OR_MONEY}"),
    # Only another name says that this is money: init wrote revenue in its config by itself before 0.12.4.
    # That is Meridian's alone; the other engines take the option for any name.
    (SIGN_UPS, ["pymc"], f"pymc was {SHOWN.format('its', 'sign_ups')} Export pymc again to settle it; if it's money, add "
                         "--outcome revenue."),
    (SIGN_UPS, ["meridian"], f"meridian was {SHOWN.format('its', 'sign_ups')}{IN_ITS_CONFIG}{RENAME}"),
    (SIGN_UPS, ["meridian", "pymc"], f"meridian and pymc were {SHOWN.format('their', 'sign_ups')} Export pymc again to "
                                     f"settle it.{IN_ITS_CONFIG}{RENAME}")])
def test_whoever_builds_the_page_is_told_how_to_settle_it(tmp_path, configs, older, line):
    ms = dashboard.load_models(older_and_new(tmp_path, configs, older))
    counted, guessed = dashboard.with_counts(ms, {})
    assert list(guessed) == older and dashboard.to_settle(guessed, counted) == [line]


def test_only_the_terminal_says_how_to_settle_it(capsys, tmp_path):
    """A page may be sent to anyone, so it has no command."""
    source, site = older_and_new(tmp_path, CONFIGS, ["pymc"]), tmp_path / "site"
    line = (f"pymc was {SHOWN.format('its', 'orders')} Export pymc again to settle it; if it's money, add --outcome revenue.")
    told: list[str] = []
    page = dashboard.build(None, site, datasets=[("a", "A", source), ("b", "B", source)], told=told)
    assert told == [line]                                               # once, though two datasets have the model
    on_the_page = page.read_text(encoding="utf-8")
    assert [(words in line, words in on_the_page) for words in ("Export pymc", "settle", "--outcome")] == [(True, False)] * 3
    dashboard.main(["--models", source, "--out", str(site), "--langs", "en"])
    assert capsys.readouterr().out.splitlines() == [f"Wrote {page}", line]
    # A refresh repeats it in its summary, unless the line on its report says it.
    models, build = Path(source).parent, tmp_path / "build"
    build.mkdir()
    assert refresh.build_dashboard({"pymc": models / "pymc"}, None, build / "dashboard") == [line]
    (models / "report.json").write_text(json.dumps({
        "client": "Shop", "models": {"pymc": {"export": "pymc", "engine": "pymc"}}}), encoding="utf-8")
    assert refresh.build_dashboard({"pymc": models / "pymc"}, models / "report.json", build / "dashboard") == []


def test_the_budget_tools_take_no_spend_off_an_older_export_either(tmp_path):
    """They went by its label alone. So in an AI app the same orders lost the
    extra euros that the page left on them, until the model was exported again."""
    models = dashboard.load_models(source := older_and_new(tmp_path, CONFIGS, ["pymc"]))
    older, new = models.get("pymc"), models.get("meridian")
    again = replace(older, **COUNT)                                     # as the next export records it
    budget = {"tv": older.channels["tv"].spend + 40_000}
    got = older.run_scenario(budget)
    assert {k: v for k, v in got.items() if k != "net_note"} == {
        k: v for k, v in again.run_scenario(budget).items() if k != "net_note"}
    assert "net_change" not in got and "probability_net_positive" not in got
    assert got["net_note"] == (
        "This budget spends 40,000 EUR more than now. The model was exported as revenue, but its outcome column, orders, "
        "looks like a count, so the spend can't be taken off it: total_change is the change in orders before counting the "
        "spend.")
    plan = older.optimize_budget(total_budget=1.5 * sum(c.spend for c in older.channels.values()), min_prob_gain=0.5)
    assert "share_with_net_gain" not in plan["optimizer"]["scores"]
    assert plan["optimizer"]["net_warning"] == ("min_prob_gain counts a gain in orders before the change in spend, which "
                                                "can't be taken off orders.")
    # It is set beside a newer export of the same orders, whatever its label says.
    both = {"pymc": older, "meridian": new}
    every = every_model_answer(both, budget)
    assert every["verdict"] != "not comparable" and "say this budget gains orders" in every["text"]
    compared = compare_models(both)
    assert not [w for w in compared["warnings"] if "different outcomes" in w]
    assert "(pymc 0.00700 (0.00572 to 0.00869); meridian 0.00337 (0.00230 to 0.00494))" in compared["summary"]
    prior = {"tv": {"experiment": "tv-1", "converted_prior": {"q05_q50_q95": [0.00213, 0.00337, 0.00531]}}}
    note = replace(older, calibration=prior, calibration_recorded=True).channel_roi("tv")["calibration"]["note"]
    assert "converted into an ROI prior with median 0.00337 (90% 0.00213 to 0.00531)" in note
    mta = models.evidence["mta"]
    assert "MTA conversions per unit of spend are" in mta_crosscheck(mta, both)["summary"]
    assert mta_crosscheck(mta, {"pymc": older}) == mta_crosscheck(mta, {"pymc": again})
    # And the page's own planner is given the same answer.
    assert {m["scenario"]["money_outcome"] for m in payload_of(source)["per_model"].values()} == {False}


@pytest.mark.parametrize("beside", [True, False])
def test_a_regions_own_results_are_a_count_too(tmp_path, beside):
    """Whether the config is beside the export or named by a run file, for the page."""
    folder = export(A / "hb" / "hb_sample", tmp_path / "models" / "hb", OLDER)
    config = {"target_column": "new_customers"}
    if beside:
        (folder.parent / "configs").mkdir()
        (folder.parent / "configs" / "hb.json").write_text(json.dumps(config), encoding="utf-8")
        model = MMMResults.load(folder)
    else:
        ms = dashboard.load_models(str(folder))
        model = dashboard.with_counts(ms, {name: config for name in ms.names})[0].get(ms.names[0])
    region = model.for_geo(model.list_geos()[0])
    assert [(outcomes.name_of(r), r.money_outcome) for r in (region, model)] == [("new_customers", False)] * 2


@pytest.mark.parametrize("beside, theirs", [(COUNT, "kpi"), (MONEY, "revenue")])
def test_a_meridian_model_fitted_as_revenue_is_compared_with_no_other(tmp_path, beside, theirs):
    """The other engines only write the label at the export. Meridian gives
    orders the default priors of money when it is told they are revenue. The
    model listed first said what all of them count, so beside a model of
    revenue it was one answer or an error, by which came first."""
    source = sample_a(tmp_path / "models", {"meridian": CONFIGS["meridian"]}, meridian=OLDER, pymc=beside)
    ms = dashboard.load_models(source)
    counted, guessed = dashboard.with_counts(ms, {})
    assert guessed == {"meridian": "orders"}
    for models in (ms.models, counted.models):                          # an AI app's answer, and the page's
        assert not models["meridian"].money_outcome
        for first, second in (("meridian", "pymc"), ("pymc", "meridian")):
            said = {"meridian": "orders fitted as revenue", "pymc": theirs}
            differ = f"cover different outcomes ({first}: {said[first]}, {second}: {said[second]})"
            both = {m: models[m] for m in (first, second)}
            warned = [w for w in compare_models(both)["warnings"] if "different outcomes" in w]
            assert warned == [f"The models {differ}, so their numbers aren't directly comparable."]
            every = every_model_answer(both, {"tv": TV})
            assert every["verdict"] == "not comparable" and f"they {differ}" in every["text"]


def test_the_page_shows_such_a_model_as_a_count_and_says_not_to_compare_it(node, tmp_path):
    page = dashboard.build(older_and_new(tmp_path, CONFIGS, ["meridian"]), tmp_path / "site")
    assert {m["counted"] for m in embedded(page)["per_model"].values()} == {"orders"}
    read = {name: texts(tab["visible"]) for name, tab in read_page(node, page)["tabs"].items()}
    assert ("The models cover different outcomes (Meridian: orders fitted as revenue, PyMC: kpi, Robyn: kpi), so their "
            "numbers aren't directly comparable.") in read["compare"]
    assert "MTA conversions per unit of spend" in read["evidence"] and "MTA ROAS" not in read["evidence"]


def test_only_its_own_config_says_whether_meridians_orders_are_money(tmp_path):
    """The fit's own file names the column. The config that chose revenue, or
    priced the orders, may be one that only a run file leads to. Until then the
    page keeps what the export says."""
    folder = Path(sample_a(tmp_path / "models", meridian=OLDER)).parent
    (folder / "meridian" / "data_profile.json").write_text('{"columns": {"outcome": "orders"}}', encoding="utf-8")
    ms = dashboard.load_models(str(folder / "models.json"))
    config, counted = CONFIGS["meridian"], {"meridian": "orders"}
    priced = {"coord_to_columns": {"kpi": "orders", "revenue_per_kpi": "price"}, "kpi_type": "non_revenue"}
    for named, guessed in ((None, {}), (CONFIGS["pymc"], {}), (config, counted), (priced, {}),
                           ({**config, "kpi_type": "non_revenue"}, counted), ({**config, "kpi_type": "revenue"}, {})):
        models, found = dashboard.with_counts(ms, {"meridian": named} if named else {})
        assert found == guessed and models.get("meridian").money_outcome == (not guessed)


@pytest.mark.parametrize("own, shared, counted", [
    (None, "orders", "orders"), (None, None, None), ("orders", "revenue", "orders"), ("revenue", "orders", None)])
def test_a_run_files_model_goes_by_its_own_config_first(tmp_path, own, shared, counted):
    """The one the run file names is for all its models, whichever engine it was written for."""
    configs = {name: {"target_column": column} for name, column in (("pymc", own), ("shared", shared)) if column}
    folder = Path(sample_a(tmp_path / "models", configs, pymc=OLDER)).parent
    (folder / "report.json").write_text(json.dumps({
        "client": "Shop", "models": {"pymc": {"export": "pymc", "engine": "pymc"}}, "config": "configs/shared.json"}),
        encoding="utf-8")
    run, terminal = dashboard.load_run(folder / "report.json"), dashboard.Made()
    payload = dashboard.build_payload(run.models, run.labels, run, made=terminal)
    assert payload["per_model"]["pymc"].get("counted") == counted and ("counted_note" in payload) == bool(counted)
    assert payload["per_model"]["pymc"]["summary"]["outcome"] == ("kpi" if counted else "revenue")
    assert bool(terminal.once(dashboard.SETTLE, list)) == bool(counted)


def test_a_samples_answer_key_never_says_what_the_outcome_is(tmp_path):
    """Named as a run file's config, it is refused by the report's reader, and the page and a refresh go without it."""
    folder = Path(sample_a(tmp_path / "models", pymc=OLDER)).parent
    (folder / "planted_truth.json").write_text('{"target_column": "orders"}', encoding="utf-8")
    (run_file := folder / "report.json").write_text(json.dumps({
        "client": "Shop", "models": {"pymc": {"export": "pymc", "engine": "pymc"}}, "config": "planted_truth.json"}),
        encoding="utf-8")
    assert dashboard.load_run(run_file).configs == {} and refresh.no_report(run_file, "shop") is None


@pytest.mark.parametrize("says, config", [
    (OLDER, {"target_column": "revenue"}), (OLDER, None), (OLDER, "not a config"), (OLDER, ["orders"]),
    ({"outcome": "revenue", "outcome_column": "orders", "outcome_from": "option"}, {"target_column": "orders"}),
    ({"outcome": "sales"}, {"target_column": "orders"})])
def test_money_and_an_outcome_someone_gave_stay_money(tmp_path, says, config):
    source = sample_a(tmp_path / "models", {"pymc": config} if config is not None else None, pymc=says)
    if config == "not a config":
        (Path(source).parent / "configs" / "pymc.json").write_text("{", encoding="utf-8")
    payload = payload_of(source)
    assert '"counted' not in json.dumps(payload)
    assert payload["per_model"]["pymc"]["summary"]["outcome"] == says["outcome"]


# ---------------------------------------------------------------- money, as it was; and what a test measured

def test_a_page_about_money_says_nothing_new(node, tmp_path):
    payload = payload_of(str(A / "models.json"))
    assert '"counted' not in json.dumps(payload)
    page = read_page(node, dashboard.write_page(payload, tmp_path))
    assert page["notice"] is None
    charts = {c["id"]: c for c in page["tabs"]["channels"]["charts"]}
    assert charts["chart-roi"]["annotations"] == charts["chart-mroi"]["annotations"] == ["break-even (1.0)"]
    assert "P(ROI > 1) or models" in page["tabs"]["channels"]["collapsed"]
    assert "MTA ROAS" in page["tabs"]["evidence"]["visible"]


def test_a_graded_page_of_orders_is_judged_as_a_count_throughout(node, tmp_path, monkeypatch):
    """Business E's run file with its models relabelled: their grades, the
    readout checks and the registered tests are beside a count. A test that
    doesn't say what it measured is one of orders too."""
    run = dashboard.load_run(E / "report.json")
    models = {m: replace(r, currency="EUR", **COUNT) for m, r in run.models.models.items()}
    tests = [{k: v for k, v in x.items() if k != "outcome"} for x in run.experiments]
    run = replace(run, models=ModelSet(models, run.models.evidence), experiments=tests, currency="EUR")
    monkeypatch.setattr(dashboard, "load_run", lambda path: run)
    page = dashboard.build(None, tmp_path, run=E / "report.json")
    payload = embedded(page)
    assert payload["register"]["rows"] and all(r["counted"] and r["currency"] is None for r in payload["register"]["rows"])
    for lang in LANGS:
        read = read_page(node, page, f"?lang={lang}", slide={"tv": TV})
        why = said(lang, "dash.mroi.count", some=False, models="", n=len(payload["per_model"]))
        seen = texts(read["tabs"])
        assert why in seen and [s for s in seen if re.search(OF_MONEY[lang], s, re.I) and why not in s] == []
        assert {x for s in seen for x in AN_AMOUNT[lang].findall(s)} <= spends(payload, lang)
        assert not [s for s in seen if "$" in s]
        assert said(lang, "page.col.lift_outcome") in texts(read["tabs"]["experiments"]["visible"])


def test_a_registered_test_of_orders_has_no_currency(node, tmp_path):
    """What a test measured is its own: the models beside it explain revenue."""
    run = dashboard.load_run(E / "report.json")
    run = replace(run, experiments=[{**x, "outcome": "orders"} if x["channel"] == "tv" else x for x in run.experiments])
    payload = dashboard.build_payload(run.models, run.labels, run)
    page = read_page(node, dashboard.write_page(payload, tmp_path))
    seen = page["tabs"]["experiments"]["visible"]
    assert "Lift in outcome (90% range)" in seen and "Lift in revenue (90% range)" not in seen
    for row in payload["register"]["rows"]:
        cells = rows(page, "experiments", row["test"], 5, "visible")
        assert ("$" in cells[4]) == (row["channel"] != "tv") and cells[4].startswith(
            dashboard.money(row["lift"], "" if row["channel"] == "tv" else "CAD"))
