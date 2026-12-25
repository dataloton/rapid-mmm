"""Two faults the report had before v0.12.2's release.

Issue 94: a region with no revenue in its last 26 weeks stopped the report,
because the design tool can't match a region on revenue it doesn't have. The
report now leaves the region out of the test, and says which and why.

Issue 95: the budget-by-channel headline said "test before moving" when the
report recommends no test.
"""

import csv
import dataclasses
from pathlib import Path

import pytest

pytest.importorskip("pandas")

from rapid_mmm import design, i18n  # noqa: E402
from rapid_mmm.errors import UserValueError  # noqa: E402
from rapid_mmm.report import appendix, business, fmt, next_test  # noqa: E402
from rapid_mmm.report.data import load  # noqa: E402
from rapid_mmm.report.draw import FOOTER_LINE, lay_out  # noqa: E402
from rapid_mmm.report.model import texts  # noqa: E402

DATA = Path(__file__).resolve().parents[1] / "data"
RUN_E = DATA / "business_e" / "report.json"
RUN_F = DATA / "business_f" / "report_2026-12-23.json"
CLOSED = "ab_calgary"


def _plain(text):
    return str(text).replace(chr(0xA0), " ")


def _all(slide):
    return _plain(" ".join(texts(slide)))


def _question(f):
    return next(q for q in business.questions(f).data["questions"] if q["q"].key == "q.next")


def _below_the_footer(slide):
    return [p["s"] for p in lay_out(slide) if p["t"] == "text" and p["s"] and p["y"] > FOOTER_LINE]


def _with(tmp_path, zero, lang="en", run=RUN_F):
    """A run's inputs with the revenue of the weeks ``zero(region, week,
    weeks)`` picks set to 0, in the weekly file and in the table read from it."""
    with i18n.use(lang):
        inp = load(run)
    with open(inp.root / inp.run["weekly_data"], newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    dates = sorted({r["date"] for r in rows})
    where = {(r["geo"], r["date"]) for r in rows if zero(r["geo"], dates.index(r["date"]), len(dates))}
    for r in rows:
        if (r["geo"], r["date"]) in where:
            r["revenue"] = "0"
    path = tmp_path / "weekly.csv"
    with open(path, "w", newline="", encoding="utf-8") as f:
        out = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
        out.writeheader()
        out.writerows(rows)
    inp.run = {**inp.run, "weekly_data": str(path)}
    wk = inp.weekly.copy()
    hit = [(g, str(d)[:10]) in where for g, d in zip(wk["geo"], wk["date"])]
    assert sum(hit) == len(where) > 0
    wk.loc[hit, "revenue"] = 0.0
    inp.weekly = wk
    return inp


def _closed(*regions):
    return lambda g, w, n: g in regions and w >= n - 26


# ------------------------------------------------- 94: regions with no revenue

@pytest.fixture(scope="module")
def facts_f():
    return business.Facts(load(RUN_F))


@pytest.fixture(scope="module")
def closed(tmp_path_factory):
    f = business.Facts(_with(tmp_path_factory.mktemp("closed"), _closed(CLOSED)))
    f.next()
    return f


@pytest.mark.parametrize("lang", ["en", "fr"])
def test_a_closed_region_doesnt_stop_the_report(tmp_path, lang):
    """The whole report, not only the slide that sizes the test."""
    inp = _with(tmp_path, _closed(CLOSED), lang)
    with i18n.use(lang, inp.currency):
        slides, _ = business.build(inp)
        said = " ".join(_all(s) for s in slides)
        # A built page has its own footer, the same on every slide.
        footer = set(_below_the_footer(next(s for s in slides if s.kind == "agenda")))
        low = set(_below_the_footer(next(s for s in slides if s.kind == "questions"))) - footer
    assert footer and not low
    name = inp.region_label(CLOSED)
    assert {"en": f"{name} is left out of the test: with no revenue in the last 26 weeks, "
                  "there is nothing to match it on.",
            "fr": f"Région laissée hors du test : {name}. Sans chiffre d'affaires sur les 26 dernières "
                  "semaines, rien ne permet de l'apparier."}[lang] in said


def test_the_figures_come_from_the_other_regions_only(closed):
    f, nx = closed, closed.next()
    data, _ = next_test.panel(f.inp, f.channels)
    rest = [g for g in data.geos if g != CLOSED]
    d, c = (nx.design, nx.channel) if nx.design else (nx.closest, nx.top)
    got = design.design_experiment({k: m.results for k, m in f.inp.models.items()}, data, design=d.kind,
                                   channel=c, weeks=d.weeks, geos=rest,
                                   spend_change_pct=1.0 if d.kind == "scale_up" else None,
                                   planned_on_air=next_test.calendar(data, c, d.weeks),
                                   other_tests=f.inp.experiments, suggest=False, rates_only=True)
    oc = got["reliability"]["operating_characteristics"]
    assert (d.assurance, d.false_alarm, d.regions) == (oc["assurance"], oc["false_positive_rate"], 11)


def test_every_design_is_sized_without_the_closed_region(tmp_path, monkeypatch):
    f = business.Facts(_with(tmp_path, _closed(CLOSED)))
    seen, real = [], next_test.design_experiment

    def spy(*a, geos=None, **k):
        seen.append(geos)
        return real(*a, geos=geos, **k)
    monkeypatch.setattr(next_test, "design_experiment", spy)
    f.next()
    assert seen and all(g and CLOSED not in g for g in seen)


def test_the_match_is_looked_for_without_the_closed_region(tmp_path, monkeypatch):
    f = business.Facts(_with(tmp_path, _closed(CLOSED)))
    seen, real = [], next_test.matching_help

    def spy(data):
        seen.append(list(data.geos))
        return real(data)
    monkeypatch.setattr(next_test, "matching_help", spy)
    monkeypatch.setattr(next_test, "SMD_POOR", 1e-6)
    f.next()
    assert seen and all(len(g) == 11 and CLOSED not in g for g in seen)


def test_no_sentence_counts_the_closed_region(closed):
    q = _question(closed)
    assert "12 regions" not in q["text"] + str(q["path"])


def test_a_region_that_opened_recently_doesnt_stop_it_either(tmp_path):
    """No revenue for 26 weeks in a row earlier on: the past windows that
    check the test divided by it."""
    f = business.Facts(_with(tmp_path, lambda g, w, n: g == CLOSED and w < 70))
    y = next_test.panel(f.inp, f.channels)[0].outcome
    share = sum(y[CLOSED][-26:]) / sum(sum(v[-26:]) for v in y.values())      # it earns revenue now
    assert .01 < share < .2
    assert (f"{f.inp.region_label(CLOSED)} ({fmt.pct(share)} of revenue in the last 26 weeks) is left out of the "
            "test: it has no revenue in some of the past weeks that check the test.") in _question(f)["text"]


def _cut(data, n):
    """The last ``n`` weeks of a panel."""
    return dataclasses.replace(data, dates=data.dates[-n:], outcome={g: y[-n:] for g, y in data.outcome.items()},
                               spend={c: {g: x[-n:] for g, x in s.items()} for c, s in data.spend.items()})


@pytest.mark.parametrize("n,start,weeks", [
    (156, 0, 26), (156, 0, 47), (156, 0, 48), (156, 0, 70), (156, 40, 25), (156, 40, 26), (156, 130, 26),
    (156, 131, 25), (156, 122, 26), (156, 123, 26), (156, 100, 56),
    (60, 0, 17), (60, 0, 18), (60, 0, 25), (78, 0, 23), (78, 0, 24), (80, 0, 25), (90, 0, 26), (90, 0, 28)])
def test_a_region_is_left_out_exactly_when_the_design_tool_would_stop(facts_f, n, start, weeks):
    """Against the tool itself, on every length tried: a region it can use is
    kept, and one that would stop it isn't, on short histories too."""
    data = _cut(next_test.panel(facts_f.inp, facts_f.channels)[0], n)
    y = data.outcome[CLOSED]
    data.outcome[CLOSED] = y[:start] + [0.0] * weeks + y[start + weeks:]
    models = {k: m.results for k, m in facts_f.inp.models.items()}
    stops = False
    for w in next_test.WEEKS:
        try:
            next_test.run(models, data, [], "tv", "go_dark", w)
        except (ZeroDivisionError, UserValueError) as e:
            stops = True
            assert isinstance(e, ZeroDivisionError) or CLOSED in str(e)
    recent, earlier = next_test.no_revenue(data)
    assert recent + earlier == ((CLOSED,) if stops else ())
    assert bool(recent) == (sum(data.outcome[CLOSED][-26:]) == 0)


def test_a_short_history_doesnt_stop_the_choice(facts_f, monkeypatch):
    f = business.Facts(facts_f.inp)
    data = _cut(next_test.panel(f.inp, f.channels)[0], 60)
    data.outcome[CLOSED] = [0.0] * 20 + data.outcome[CLOSED][20:]
    monkeypatch.setattr(next_test, "panel", lambda inp, channels: (data, ""))
    assert f.next().no_revenue == ((), (CLOSED,))


@pytest.mark.parametrize("lang,kept,rest", [
    ("en", "no design tried on the 11 regions kept reaches", "On the other ten regions, "),
    ("fr", "aucune conception essayée sur les 11 régions gardées n'atteint", "Sur les dix autres régions, ")])
def test_leaving_another_region_out_starts_from_the_regions_kept(tmp_path, monkeypatch, lang, kept, rest):
    inp = _with(tmp_path, _closed(CLOSED), lang)
    other, seen = "bc_vancouver", []

    def run(*a, geos=None, **k):
        seen.append(tuple(sorted(geos)))
        return next_test.Design("go_dark", 20, .4, .03, 3, 5, len(geos), level_gap=.6, matched=len(geos) < 11)
    monkeypatch.setattr(next_test, "run", run)
    monkeypatch.setattr(next_test, "matching_help", lambda d: next_test.Match("leave", 26, (), (other,)))
    with i18n.use(lang, inp.currency):
        q = _question(business.Facts(inp))
        assert kept in _plain(q["text"]) and rest in _plain(q["path"])
    assert {len(g) for g in seen} == {11, 10} and all(CLOSED not in g for g in seen)


def test_the_number_of_regions_tried_is_the_number_kept(tmp_path, monkeypatch):
    f = business.Facts(_with(tmp_path, _closed(CLOSED)))
    monkeypatch.setattr(next_test, "run", lambda *a, geos=None, **k: next_test.Design(
        "go_dark", 20, .4, .03, 3, 5, len(geos), level_gap=.6, matched=False))
    monkeypatch.setattr(next_test, "matching_help", lambda d: next_test.Match("few", 104))
    assert "no even split of these 11 matches" in str(_question(f)["path"])


def test_no_region_is_left_out_of_a_sample_run(facts_f):
    for f in (facts_f, business.Facts(load(RUN_E))):
        assert next_test.no_revenue(next_test.panel(f.inp, f.channels)[0]) == ((), ())
        assert "left out of the test" not in _question(f)["text"]


def test_too_few_regions_left_recommends_no_test(tmp_path):
    """The report knows the test can't run, so it names none, and no other
    slide leans on one."""
    gone = sorted(load(RUN_E).weekly["geo"].unique())[0]
    f = business.Facts(_with(tmp_path, _closed(gone), run=RUN_E))
    assert f.no_test()
    q = _question(f)
    assert "there is no test we can recommend yet" in q["text"] and "is left out of the test" in q["text"]
    assert "A test needs at least four regions." in q["path"]
    assert "NO TEST RECOMMENDED YET" in _all(business.experiments(f))
    assert _budget(f).endswith("evidence first.")


@pytest.mark.parametrize("lang", ["en", "fr"])
@pytest.mark.parametrize("assurance", [.85, .4])
def test_the_experiments_slide_names_the_region_and_fits(monkeypatch, lang, assurance):
    """Business E has the experiments card. Its four regions less one are too
    few to test, so the minimum is lowered and the figures are given."""
    d = next_test.Design("go_dark", 20, assurance, .03, 2, 2, 4, on_air=17, tests_in_match=True, no_range=True)
    monkeypatch.setattr(next_test, "run", lambda *a, **k: d)
    monkeypatch.setattr(next_test, "MIN_REGIONS", 3)
    with i18n.use(lang):
        inp = load(RUN_E)
    with i18n.use(lang, inp.currency):
        f = business.Facts(inp)
        gone = sorted(next_test.panel(inp, f.channels)[0].geos)[0]
        monkeypatch.setattr(next_test, "no_revenue", lambda data: ((gone,), ()))
        for s in (business.questions(f), business.experiments(f)):
            assert {"en": "is left out of the test", "fr": "laissée hors du test"}[lang] in _all(s)
            assert _below_the_footer(s) == [], s.kind


# ------------------------------------------------- 95: the budget headline

def _budget(f):
    return _plain(next(s.headline for s in appendix.build(f)[0]
                       if getattr(s.headline, "key", "") == "a7.headline"))


def test_the_budget_headline_says_evidence_first_when_no_test_is_recommended():
    f = business.Facts(load(RUN_E))
    assert f.no_test()
    assert _budget(f).endswith("four of the six are graded Unreliable (D): evidence first.")


def test_it_still_says_test_when_a_test_is_recommended(monkeypatch):
    monkeypatch.setattr(next_test, "SMD_POOR", 9.0)
    f = business.Facts(load(RUN_E))
    assert not f.no_test()
    assert _budget(f).endswith("four of the six are graded Unreliable (D): test before moving.")


def test_the_budget_headline_in_french():
    with i18n.use("fr"):
        inp = load(RUN_E)
    with i18n.use("fr", inp.currency):
        said = _budget(business.Facts(inp))
    assert said.endswith(" : preuves d'abord.") and "tester" not in said


@pytest.mark.parametrize("weak,ungraded", [("one", 0), ("some", 0), ("all", 0), ("none", 1), ("none", 2)])
@pytest.mark.parametrize("no_test", [True, False])
@pytest.mark.parametrize("lang", ["en", "fr"])
def test_every_form_of_the_headline_follows_the_recommendation(lang, no_test, weak, ungraded):
    """Channels with no grade too, as on the scenario slide: one headline
    never says both."""
    with i18n.use(lang):
        said = _plain(i18n.t("a7.headline", **{"from": "TV"}, to="search", never=False, ungraded=ungraded,
                             ungraded_names="search", weak=weak, weak_name="search", n=2, total=3, graded="D",
                             no_test=no_test))
    test, evidence = {"en": ("test before moving", "evidence first"),
                      "fr": ("tester avant de déplacer", "preuves d'abord")}[lang]
    assert (evidence in said, test in said) == (no_test, not no_test)
