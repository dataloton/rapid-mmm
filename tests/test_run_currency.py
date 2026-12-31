"""The currency of a report's and a dashboard's amounts (issue 144): the one
any of its models names, or its run file. Two that differ stop, and when none
is named the amounts have no symbol. From 0.12.2 to 0.12.3 the report
read such a run as dollars, and it asked its first healthy model only."""

import json
import re
import shutil
from pathlib import Path

import pytest

for module in ("pandas", "reportlab"):
    pytest.importorskip(module)

from rapid_mmm import currencies, dashboard, i18n  # noqa: E402
from rapid_mmm.errors import UserValueError  # noqa: E402
from rapid_mmm.report import build_report, data  # noqa: E402
from rapid_mmm.report.model import texts  # noqa: E402

DATA = Path(__file__).resolve().parents[1] / "data"
F_RUN = "report_2026-12-23.json"                       # hb, PyMC-Marketing and Meridian, all in CAD
D_RUN = DATA / "business_d" / "report.json"            # only its Meridian export names a currency, CAD
ADVICE = ('check which currency your data is in. If a model recorded the wrong one, correct "currency" in its fit config '
          "and export that model again with --config. It needs no new fit. If both are right, put the models in separate ")


def business_f(folder: Path, hb: str | None, pymc: str | None, meridian: str | None, **run) -> Path:
    """A copy of business F's run, its exports in these currencies (None: an
    export with no such key), without any file that holds the true returns."""
    there = Path(shutil.copytree(DATA / "business_f", folder / "business_f",
                                 ignore=lambda _, names: [n for n in names if "truth" in n.lower()]))
    for name, currency in (("hb_fit", hb), ("pymc_fit", pymc), ("meridian_fit", meridian)):
        path = there / name / "model_info.json"
        info = {**json.loads(path.read_text(encoding="utf-8")), "currency": currency}
        if currency is None:
            del info["currency"]
        path.write_text(json.dumps(info), encoding="utf-8")
    path = there / F_RUN
    path.write_text(json.dumps({**json.loads(path.read_text(encoding="utf-8")), **run}), encoding="utf-8")
    return path


def spaced(text) -> str:
    return str(text).replace("\u00a0", " ").replace("\u202f", " ")


def said(report) -> list[str]:
    """Every text of a report: on its slides, and written while they are drawn."""
    from rapid_mmm.report.draw import lay_out
    with report.language():
        drawn = [p["s"] for s in report.slides for p in lay_out(s) if p["t"] == "text"]
    return [spaced(x) for x in [*texts(report.slides), *drawn, *report.notes]]


# ------------------------------------------------------------------ the rule

@pytest.mark.parametrize("named, models, found", [
    ("", {"a": "", "b": ""}, ""),
    (None, {}, ""),
    ("", {"a": "", "b": "EUR"}, "EUR"),                # an export from before 0.12.4 beside a new one
    ("", {"a": "EUR", "b": ""}, "EUR"),
    ("", {"a": "cad", "b": "CAD", "c": None}, "CAD"),
    ("eur", {"a": "", "b": ""}, "EUR"),                # the run file settles it when no model does
    ("eur", {"a": "EUR", "b": ""}, "EUR"),
    ("$", {"a": "$"}, "$"),
    ("", {"a": "$", "b": ""}, "$")])                   # shown as it was given
def test_a_run_has_one_currency_or_none(named, models, found):
    assert currencies.of_run(named, models) == found


@pytest.mark.parametrize("named, models, left_out, found", [
    ("", {"a": "CAD"}, {"b": "EUR"}, "CAD"),           # none of its amounts is shown, so it stops nothing
    ("CAD", {"a": "CAD"}, {"b": "EUR", "c": "$"}, "CAD"),
    ("", {"a": ""}, {"b": "EUR"}, "EUR"),              # but it was fitted on the same data
    ("", {"a": ""}, {"b": "eur", "c": "", "d": "EUR"}, "EUR"),
    ("GBP", {"a": ""}, {"b": "EUR"}, "GBP"),           # the run file comes before it
    ("", {"a": ""}, {"b": "EUR", "c": "CAD"}, ""),     # two of them don't settle it
    ("", {}, {"b": "EUR", "c": "CAD"}, "")])
def test_a_model_left_out_stops_nothing_and_names_the_currency_last(named, models, left_out, found):
    assert currencies.of_run(named, models, left_out=left_out) == found


@pytest.mark.parametrize("named, models, what, why, fix", [
    ("cad", {"hb": "EUR", "pymc": "", "robyn": "EUR"}, "says CAD, but hb and robyn recorded EUR.",
     "the {page} would show amounts in EUR as CAD, and it doesn't convert currencies.",
     'check which currency your data is in. If it is EUR, change "currency" in the run file to EUR. If it is CAD, '
     'correct "currency" in the fit configs of hb and robyn, and export those models again with --config. '
     "They need no new fit."),
    ("USD", {"hb": "EUR"}, "says USD, but hb recorded EUR.",
     "the {page} would show amounts in EUR as USD, and it doesn't convert currencies.",
     'check which currency your data is in. If it is EUR, change "currency" in the run file to EUR. If it is USD, '
     'correct "currency" in the fit config of hb, and export that model again with --config. It needs no new fit.'),
    ("$", {"hb": "CAD"}, 'says "$", but hb recorded CAD.',
     '"$" isn\'t a currency code, so the {page} can\'t tell whether they are the same, and it doesn\'t convert '
     "currencies.",
     'if your data is in CAD, change "currency" in the run file to CAD. If it isn\'t, write its three-letter code '
     'there, correct "currency" in the fit config of hb, and export that model again with --config. '
     "It needs no new fit."),
    ("CAD", {"hb": "$"}, 'says CAD, but hb recorded "$".',
     '"$" isn\'t a currency code, so the {page} can\'t tell whether they are the same, and it doesn\'t convert '
     "currencies.",
     'set "currency" to the three-letter code, such as USD, in the fit config of hb, and export that model again '
     "with --config. It needs no new fit. The run file must name the same code."),
    ("$", {"hb": "Euro"}, 'says "$", but hb recorded "Euro".',
     '"$" and "Euro" aren\'t currency codes, so the {page} can\'t tell whether they are the same, and it doesn\'t '
     "convert currencies.",
     'set "currency" to the three-letter code, such as USD, in the fit config of hb, and export that model again '
     "with --config. It needs no new fit. The run file must name the same code.")])
def test_a_run_file_that_names_another_currency_stops(named, models, what, why, fix):
    """It would only change the symbol beside the models' amounts."""
    for page in ("report", "dashboard"):
        with pytest.raises(UserValueError) as e:
            currencies.of_run(named, models, page, run_file="report.json")
        assert e.value.what == f"the run file, report.json, {what}"
        assert (e.value.why, e.value.next_step) == (why.replace("{page}", page), fix)
        with pytest.raises(UserValueError) as e:
            currencies.of_run(named, models, page)
        assert e.value.what == f"the run file {what}"


@pytest.mark.parametrize("models, listed, end", [
    ({"hb_fit": "CAD", "pymc_fit": "EUR"}, "hb_fit recorded CAD and pymc_fit recorded EUR.", "If both are right, "),
    ({"hb": "CAD", "old": "", "pymc": "CAD", "robyn": "EUR"}, "hb and pymc recorded CAD, and robyn recorded EUR.",
     "If both are right, "),
    ({"hb": "CAD", "pymc": "EUR", "robyn": "GBP"}, "hb recorded CAD, pymc recorded EUR, and robyn recorded GBP.",
     "If they are all right, "),
    ({"hb": "$", "pymc": "CAD", "robyn": "EUR"}, 'hb recorded "$", pymc recorded CAD, and robyn recorded EUR.',
     "If they are all right, ")])
def test_two_currencies_stop_and_name_each_model(models, listed, end):
    for page, why in (("report", "the report adds up and compares their amounts, and it doesn't convert currencies."),
                      ("dashboard", "the dashboard compares their amounts, and it doesn't convert currencies.")):
        with pytest.raises(UserValueError) as e:
            currencies.of_run("CAD", models, page)     # naming one in the run file converts nothing
        assert e.value.what == (f"the models {'in this run' if page == 'report' else 'on this page'} "
                                f"are in different currencies: {listed}")
        assert e.value.why == why
        assert e.value.next_step == ADVICE.replace("If both are right, ", end) + f"{page}s."


@pytest.mark.parametrize("models, listed, vague, fix", [
    ({"hb": "$", "pymc": "CAD"}, 'hb recorded "$" and pymc recorded CAD.', '"$" isn\'t a currency code',
     "in the fit config of hb, and export that model again with --config. It needs no new fit."),
    ({"hb": "$", "old": "$", "pymc": "CAD"}, 'hb and old recorded "$", and pymc recorded CAD.',
     '"$" isn\'t a currency code',
     "in the fit configs of hb and old, and export those models again with --config. They need no new fit."),
    ({"hb": "$", "pymc": "Euro"}, 'hb recorded "$" and pymc recorded "Euro".',
     '"$" and "Euro" aren\'t currency codes',
     "in the fit configs of hb and pymc, and export those models again with --config. They need no new fit.")])
def test_a_dollar_sign_beside_a_code_stops_without_calling_them_different(models, listed, vague, fix):
    """"$" is the sign of five currencies here, so it may be the same one."""
    for page, where in (("report", "in this run"), ("dashboard", "on this page")):
        with pytest.raises(UserValueError) as e:
            currencies.of_run("", models, page)
        assert e.value.what == f"the models {where} may be in different currencies: {listed}"
        assert e.value.why == (f"{vague}, so the {page} can't tell whether they are the same, "
                               "and it doesn't convert currencies.")
        assert e.value.next_step == (f'set "currency" to the three-letter code, such as USD, {fix} '
                                     f"If the currencies do differ, put the models in separate {page}s.")


# ---------------------------------------------------------------- the report

def test_an_export_with_no_currency_is_read_in_the_others(tmp_path):
    """The first model named none, so the report was in dollars."""
    old = build_report(business_f(tmp_path / "old", "", None, "EUR"))
    new = build_report(business_f(tmp_path / "new", "EUR", "EUR", "EUR"))
    assert old.meta["currency"] == "EUR"
    assert said(old) == said(new)
    assert not [x for x in said(old) if "$" in x or "dollar" in x.lower() or "no currency symbol" in x]


def test_two_currencies_stop_the_report_before_anything_is_written(tmp_path, capsys):
    from rapid_mmm.report import cli
    run = business_f(tmp_path, "CAD", "", "EUR")
    before = sorted(p for p in tmp_path.rglob("*"))
    with pytest.raises(UserValueError) as e:
        cli.main([str(run), "--out", str(tmp_path / "out")])
    assert e.value.what == ("the models in this run are in different currencies: hb_fit recorded CAD and "
                            "meridian_fit recorded EUR.")
    assert sorted(p for p in tmp_path.rglob("*")) == before and capsys.readouterr().out == ""


def test_a_run_file_in_another_currency_stops_the_report_before_anything_is_written(tmp_path, capsys):
    """Amounts recorded in euros were shown as Canadian dollars without a word."""
    from rapid_mmm.report import cli
    run = business_f(tmp_path, "EUR", "", "EUR", currency="CAD")
    before = sorted(p for p in tmp_path.rglob("*"))
    with pytest.raises(UserValueError) as e:
        cli.main([str(run), "--out", str(tmp_path / "out"), "--lang", "fr"])
    assert e.value.what == f"the run file, {F_RUN}, says CAD, but hb_fit and meridian_fit recorded EUR."
    assert sorted(p for p in tmp_path.rglob("*")) == before and capsys.readouterr().out == ""
    assert data.load(business_f(tmp_path / "none", "", None, "", currency="EUR")).currency == "EUR"


def failed(run: Path) -> Path:
    """The run with its Meridian model failing the health check."""
    path = run.parent / "meridian_fit" / "model_info.json"
    info = json.loads(path.read_text(encoding="utf-8"))
    info["health"] = {**info["health"], "max_r_hat": 1.4}
    path.write_text(json.dumps(info), encoding="utf-8")
    return run


def test_a_model_left_out_for_its_health_doesnt_stop_the_report(tmp_path):
    """Its amounts are never shown. It was fitted on the same data, so it
    still names the currency when no other model does."""
    for folder, hb, found in (("a", "", "EUR"), ("b", "CAD", "CAD")):
        inp = data.load(failed(business_f(tmp_path / folder, hb, "", "EUR", grades=None)))
        assert list(inp.left_out) == ["meridian_fit"] and inp.currency == found


@pytest.mark.parametrize("lang", ["en", "fr"])
def test_a_model_left_out_in_another_currency_changes_nothing_on_the_report(tmp_path, lang):
    """Every text and every drawn piece is the one it would be in the others' currency."""
    from rapid_mmm.report.draw import lay_out
    same, other = (build_report(failed(business_f(tmp_path / code, "CAD", "CAD", code, grades=None)), lang)
                   for code in ("CAD", "EUR"))
    assert other.meta["currency"] == "CAD" and said(other) == said(same)
    drawn = []
    for report in (same, other):
        with report.language():
            drawn.append([(s.kind, lay_out(s)) for s in report.slides])
    assert drawn[0] == drawn[1]


def test_business_d_is_in_canadian_dollars():
    """Only its last model says so."""
    assert [m.results.currency for m in data.load(D_RUN).models.values()] == ["", "", "CAD"]
    assert data.load(D_RUN).currency == "CAD"


@pytest.fixture(scope="module")
def nameless(tmp_path_factory):
    """Business F's report when no model names a currency, by language."""
    run = business_f(tmp_path_factory.mktemp("nameless"), "", "", None)
    return {lang: build_report(run, lang) for lang in ("en", "fr")}


@pytest.mark.parametrize("lang, there, gone", [
    ("en", ["Media earned about 2.50–2.80 for every unit spent.", "Revenue per unit spent", "Next unit spent returns",
            "Amounts have no currency symbol because no model names its currency."],
     r"[$€£]|dollar|\bcents?\b|\bunit spent (?:spent|of)\b|\bCAD\b"),
    ("fr", ["Les médias ont rapporté environ 2,50–2,80 pour 1 unité dépensée.", "CA pour 1 unité dépensée",
            "1 unité de plus rapporte", "Les montants n'ont pas de symbole, car aucun modèle n'indique sa devise."],
     r"[$€£]|dollar|unité dépensée (?:dépensé|investi|de médias)\b|\bCAD\b")])
def test_without_a_currency_the_report_shows_no_symbol_and_says_why(nameless, lang, there, gone):
    every = said(nameless[lang])
    assert [x for x in every if re.search(gone, x)] == []
    assert [x for x in there if not any(x in y for y in every)] == []


@pytest.mark.parametrize("currency, shown", [("CAD", "about 43 cents"), ("EUR", "about 43 cents"),
                                             ("GBP", "about £0.43"), ("", "about 0.43")])
def test_an_amount_under_one_is_in_cents_only_where_there_are_cents(currency, shown):
    from rapid_mmm.report import fmt
    with i18n.use("en", currency):
        assert spaced(fmt.dollars_or_cents(0.43)) == shown


def out_of_its_card(pieces) -> dict[str, float]:
    """Text that runs past the right edge of the smallest card it starts in, and by how much."""
    from rapid_mmm.report.layout import text_width
    cards = [r for r in pieces if r["t"] == "rect" and r["w"] > 40 and r["h"] > 14]
    out = {}
    for p in pieces:
        if p["t"] != "text" or p["anchor"] != "start":
            continue
        around = [r for r in cards if r["x"] <= p["x"] <= r["x"] + r["w"] and r["y"] <= p["y"] <= r["y"] + r["h"]]
        if around:
            card = min(around, key=lambda r: r["w"] * r["h"])
            past = p["x"] + text_width(p["s"], p["w"], p["size"], p["ls"]) - card["x"] - card["w"]
            if past > 1:
                out[p["s"]] = past
    return out


@pytest.mark.parametrize("lang", ["en", "fr"])
def test_the_currency_changes_no_figure_and_no_layout(nameless, lang):
    """The same slides and chart data as in dollars, and text that stays on
    the slide and in its card wherever it did."""
    from test_languages import off_the_slide, raw
    from rapid_mmm.report.draw import lay_out

    def laid(deck):
        with deck.language():
            return [lay_out(s) for s in deck.slides]
    dollars = build_report(DATA / "business_f" / F_RUN, lang)
    assert len(dollars.slides) == len(nameless[lang].slides)
    for a, b, was, now in zip(dollars.slides, nameless[lang].slides, laid(dollars), laid(nameless[lang])):
        assert (a.kind, a.headline_rule, raw(a.data)) == (b.kind, b.headline_rule, raw(b.data))
        off_was, off_now = (off_the_slide([p for p in x if p["t"] == "text"]) for x in (was, now))
        assert len(off_now) <= len(off_was), (b.kind, off_now)
        assert len(out_of_its_card(now)) <= len(out_of_its_card(was)), (b.kind, out_of_its_card(now))


def test_the_card_check_can_fail():
    card = {"t": "rect", "x": 100, "y": 100, "w": 200, "h": 60}
    line = {"t": "text", "s": "le seuil de rentabilité est de 2,50 pour 1 unité dépensée", "w": "r", "size": 11, "ls": 0,
            "x": 110, "y": 130, "anchor": "start"}
    assert list(out_of_its_card([card, line])) == [line["s"]] and not out_of_its_card([card, {**line, "s": "le seuil"}])


@pytest.mark.parametrize("code, headline, next_one", [
    ("CAD", "The next dollar of paid search still returns about $2.70", "Next $1 returns"),
    ("EUR", "The next €1 spent on paid search still returns about €2.70", "Next €1 returns"),
    ("GBP", "The next £1 spent on paid search still returns about £2.70", "Next £1 returns"),
    ("SEK", "The next SEK 1 spent on paid search still returns about SEK 2.70", "Next SEK 1 returns")])
def test_the_next_one_is_a_dollar_only_in_dollars(tmp_path, code, headline, next_one):
    every = said(build_report(business_f(tmp_path, code, code, code)))
    assert any(headline in x for x in every) and next_one in every
    assert any("dollar" in x for x in every) == (code == "CAD")


# ------------------------------------------------------------- the dashboard

def page_of(run: Path) -> dict:
    r = dashboard.load_run(run)
    return dashboard.build_payload(r.models, r.labels, r)


def test_the_dashboard_reads_a_model_with_no_currency_in_the_others(tmp_path):
    old = page_of(business_f(tmp_path / "old", "", None, "EUR"))
    new = page_of(business_f(tmp_path / "new", "EUR", "EUR", "EUR"))
    assert {m: p["summary"]["currency"] for m, p in old["per_model"].items()} == dict.fromkeys(old["per_model"], "EUR")
    assert old == new                                  # no warning on two currencies, and one answer on budgets


def test_two_currencies_stop_the_dashboard_with_or_without_a_run_file(tmp_path):
    run = business_f(tmp_path, "CAD", "", "EUR")
    listed = "the models on this page are in different currencies: hb_fit recorded CAD and meridian_fit recorded EUR."
    out = tmp_path / "out"
    (run.parent / "models.json").write_text(json.dumps({m: m for m in ("hb_fit", "pymc_fit", "meridian_fit")}),
                                            encoding="utf-8")
    for given in ({"source": None, "run": run}, {"source": str(run.parent)}):
        with pytest.raises(UserValueError) as e:
            dashboard.build(**given, out_dir=out)
        assert e.value.what == listed and not out.exists()


def test_a_run_file_in_another_currency_stops_the_dashboard(tmp_path):
    with pytest.raises(UserValueError) as e:
        dashboard.build(None, tmp_path / "out", run=business_f(tmp_path, "EUR", "EUR", "", currency="CAD"))
    assert e.value.what == f"the run file, {F_RUN}, says CAD, but hb_fit and pymc_fit recorded EUR."
    assert not (tmp_path / "out").exists()


def test_a_model_left_out_for_its_health_doesnt_stop_the_dashboard(tmp_path):
    for folder, hb, found in (("a", "", "EUR"), ("b", "CAD", "CAD")):
        page = page_of(failed(business_f(tmp_path / folder, hb, "", "EUR", grades=None)))
        assert [m["model"] for m in page["failed_models"]] == ["meridian_fit"]
        assert {p["summary"]["currency"] for p in page["per_model"].values()} == {found}


def test_a_forecast_with_no_currency_is_read_in_the_models(tmp_path):
    """One that names its own keeps it."""
    from rapid_mmm.evidence import Benchmark
    from rapid_mmm.models import ModelSet

    def forecast(currency):
        return Benchmark("arima", "arima", "revenue", currency, {}, {}, None)
    models = dashboard.load_run(business_f(tmp_path, "EUR", "", "")).models.models
    ms = dashboard.in_one_currency(ModelSet(models, {"old": forecast(""), "new": forecast("EUR"), "other": forecast("GBP")}))
    assert {n: b.currency for n, b in ms.benchmarks.items()} == {"old": "EUR", "new": "EUR", "other": "GBP"}


def test_the_dashboard_takes_the_run_files_currency_too(tmp_path):
    page = page_of(business_f(tmp_path, "", "", "", currency="GBP"))
    assert {p["summary"]["currency"] for p in page["per_model"].values()} == {"GBP"}
    assert all("£" in x for x in page["takeaways"]["overview"].values())


def test_with_no_currency_the_dashboard_shows_none(tmp_path):
    page = page_of(business_f(tmp_path, "", "", ""))
    with i18n.use("en"):
        assert not [x for x in page["takeaways"]["overview"].values() if re.search(r"[$€£]|CAD", x)]
