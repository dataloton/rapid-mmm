"""The region cap: the run file's ``region_pages`` largest regions by
revenue get a results page and a scenario page; every other region is a
row in one summary table, so each region appears exactly once.

Runs on business D (18 regions). Needs the ``report`` extra; CI sets
REQUIRE_REPORT=1 so these can't skip there.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

REQUIRED = os.environ.get("REQUIRE_REPORT") == "1"
for _mod in ("scipy", "pandas"):
    if REQUIRED:
        __import__(_mod)
    else:
        pytest.importorskip(_mod)

from rapid_mmm.i18n import use  # noqa: E402
from rapid_mmm.report import appendix as A  # noqa: E402
from rapid_mmm.report import data as rdata  # noqa: E402
from rapid_mmm.report import fmt  # noqa: E402
from rapid_mmm.report import scenarios as S  # noqa: E402
from rapid_mmm.report.business import Facts  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
D_RUN = ROOT / "data" / "business_d" / "report.json"
E_RUN = ROOT / "data" / "business_e" / "report.json"
PAGE, SCEN = "REGION · ", "BUDGET SCENARIOS · "


@pytest.fixture(scope="module", autouse=True)
def in_dollars():
    """The samples' currency (USD or CAD), as a report sets it from its run."""
    with use("en", "CAD"):
        yield


def _region_slides(run, pages=None):
    inp = rdata.load(run, None if pages is None else {"region_pages": pages})
    f = Facts(inp)
    return inp, f, A.region_slides(f)


def _hb(inp):
    return next(m for m in inp.models.values() if m.results.geos)


def _by_revenue(inp):
    r = _hb(inp).results
    return sorted(r.list_geos(), key=lambda g: (-r.for_geo(g).total_outcome, g))


def _layout(inp, slides):
    """(regions with a results page, regions with a scenario page, regions
    in summary rows), by label, in slide order."""
    pages = [s.kicker.removeprefix(PAGE) for s in slides if s.kicker.startswith(PAGE)]
    scen = [s.kicker.removeprefix(SCEN) for s in slides if s.kicker.startswith(SCEN)]
    rows = [r["cells"][0]["t"] for s in slides if s.kicker.startswith("REGIONS · ") for r in s.data["rows"]]
    return pages, scen, rows


@pytest.fixture(scope="module")
def d_default():
    return _region_slides(D_RUN)


def test_the_cap_is_honoured_and_defaults_to_six(d_default):
    inp, _, slides = d_default
    assert inp.region_pages == rdata.REGION_PAGES == 6
    pages, scen, rows = _layout(inp, slides)
    top = {inp.region_label(g).upper() for g in _by_revenue(inp)[:6]}
    assert len(pages) == 6 and set(pages) == top
    assert scen == pages               # each results page is followed by its scenario page
    assert len(rows) == 12
    assert sum(s.kicker.startswith("REGIONS · ") for s in slides) == 1


@pytest.mark.parametrize("pages", [0, 3, 18, 40])
def test_the_run_files_cap_is_honoured(pages):
    inp, _, slides = _region_slides(D_RUN, pages)
    n = min(pages, 18)
    got, scen, rows = _layout(inp, slides)
    assert len(got) == n and len(scen) == n and len(rows) == 18 - n
    assert {g.upper() for g in got} == {inp.region_label(g).upper() for g in _by_revenue(inp)[:n]}
    assert any(s.kicker.startswith("REGIONS · ") for s in slides) == (n < 18)


@pytest.mark.parametrize("pages", [0, 6, 18])
def test_every_region_appears_exactly_once(pages):
    inp, _, slides = _region_slides(D_RUN, pages)
    got, _, rows = _layout(inp, slides)
    labels = [inp.region_label(g) for g in _hb(inp).results.list_geos()]
    shown = [g.upper() for g in got] + [r.upper() for r in rows]
    assert sorted(shown) == sorted(x.upper() for x in labels)


def test_pages_keep_the_exports_order_and_the_table_runs_largest_first(d_default):
    inp, _, slides = d_default
    pages, _, rows = _layout(inp, slides)
    geos = _hb(inp).results.list_geos()
    order = [inp.region_label(g).upper() for g in geos if inp.region_label(g).upper() in pages]
    assert pages == order
    assert rows == [inp.region_label(g) for g in _by_revenue(inp)[6:]]


def test_the_tables_numbers_match_the_export_and_the_regions_own_pages(d_default):
    """Each summary cell is recomputed from the export (revenue, media
    share, revenue per $1) and from a fresh scenario run on the region's own
    curves; then the same region, given a page, shows the same figures."""
    inp, f, slides = d_default
    hb = _hb(inp)
    pw = hb.results.period_weeks
    table = next(s for s in slides if s.kicker.startswith("REGIONS · "))
    full = {s.kicker: s for s in _region_slides(D_RUN, 18)[2]}
    for row in table.data["rows"]:
        g = row["geo"]
        r = hb.results.for_geo(g)
        inc = r._total(r._current_spend())
        spend = sum(c.spend for c in r.channels.values())
        pool = S.Pool([S.EngineCurves(hb.key, hb.engine, r, 52 / pw if pw else 1.0)], f.channels)
        runs = [S.run_scenario(pool, p, None, inp.margin) for p in S.presets(None)]
        want = [inp.region_label(g), fmt.compact(r.total_outcome), fmt.pct(inc / r.total_outcome),
                fmt.ratio(inc / spend)]
        want += [A._signed_money(x["unconstrained"]["revenue_change"]["median"]) for x in runs]
        assert [c["t"] for c in row["cells"]] == want, g
        assert [c["sub"] for c in row["cells"][4:]] == [
            A._range_text(x["unconstrained"]["revenue_change"]["ci"]) for x in runs], g
        label = inp.region_label(g).upper()
        kp = {k[0]: k[1] for k in full[PAGE + label].data["kpis"]}
        assert (kp["Revenue, whole period"], kp["Media share of revenue"], kp["Revenue per $1"]) == tuple(want[1:4])
        cards = full[SCEN + label].data["cards"]
        assert [next(k[1] for k in c["kpis"] if k[0].startswith("Revenue change")) for c in cards] == want[4:], g


def test_a_short_list_of_regions_has_no_summary_slide():
    inp, _, slides = _region_slides(E_RUN)
    pages, scen, rows = _layout(inp, slides)
    assert pages == ["ATLANTIC", "ONTARIO", "QUEBEC", "WEST"] and scen == pages and rows == []


def test_slide_13_lists_only_regions_with_pages_and_points_to_the_rest(d_default):
    inp, f, _ = d_default
    s13 = A.scenarios_overview(f)
    shown = [r["geo"] for r in s13.data["table"]["rows"]]
    # 0.12.4: with each move's quarterly limit on the cards, three of the four fit above the note
    assert set(shown) == set(_by_revenue(inp)[:3])
    assert any("The other 15 regions are in the appendix" in n for n in s13.footnotes)
    inp0 = rdata.load(D_RUN, {"region_pages": 0})
    s0 = A.scenarios_overview(Facts(inp0))
    assert "table" not in s0.data
    assert any(n.startswith("All 18 regions are in the appendix") for n in s0.footnotes)


@pytest.mark.parametrize("bad", [-1, 2.5, "6", True, None])
def test_a_bad_region_pages_value_stops_the_load(bad):
    with pytest.raises(ValueError, match="region_pages"):
        rdata.load(D_RUN, {"region_pages": bad})
