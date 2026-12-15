"""Missing inputs never reach a slide as stray text (v0.12).

The messy-data review found slides printing what was missing rather than
leaving it out: "Spend ()" and an empty item in the cover's line with no
currency, "nan" for a region with no spend (its return divides by zero),
and "Readout: ." for a readout without its method.
"""

from __future__ import annotations

import copy
import math
import re
from pathlib import Path

import pytest

pytest.importorskip("pandas")

from rapid_mmm.report import business, fmt  # noqa: E402
from rapid_mmm.report.data import Inputs, load  # noqa: E402
from rapid_mmm.report.model import texts  # noqa: E402

E_RUN = Path(__file__).resolve().parents[1] / "data" / "business_e" / "report.json"


def test_a_value_that_cant_be_computed_reads_n_a_not_nan():
    for v in (math.nan, math.inf):
        assert fmt.ratio(v) == "n/a"
        assert fmt.pct(v) == "n/a"
        assert fmt.change(v) == "n/a"
        assert fmt.signed_pct_points(v) == "n/a"
        assert fmt.compact(v) == "n/a"
        assert fmt.pct_range(v, 0.5) == "n/a"
        assert fmt.ratio_range(1.0, v) == "n/a"
        assert fmt.times(v) == "n/a"
        assert fmt.dollars_or_cents(v) == "n/a"
    assert fmt.ratio(1.944) == "1.94" and fmt.pct(0.163) == "16%"   # finite values unchanged


@pytest.fixture(scope="module")
def deck_with_gaps():
    """Business E's deck with no currency, and its registered tests
    without their readout method (the registry requires their length)."""
    inp = load(E_RUN)
    exps = copy.deepcopy(inp.experiments)
    for rec in exps:
        (rec.get("lift") or {}).pop("method", None)
    inp.experiments = exps
    mp = pytest.MonkeyPatch()
    mp.setattr(Inputs, "currency", property(lambda self: ""))
    try:
        slides, _ = business.build(inp)
    finally:
        mp.undo()
    return [(s.kicker, t) for s in slides for t in texts(s)]


def test_a_region_where_a_channel_never_spends_reads_n_a_end_to_end():
    """Business E's deck with CRM never spending in its first region: that
    region's CRM return can't be computed (no spend), as an export records
    it (NaN). The whole deck is built, and the return-by-region heatmap
    reads "n/a" there, with no "nan" anywhere (it printed "nan" before)."""
    import dataclasses

    inp = load(E_RUN)
    (hb,) = [m for m in inp.models.values() if m.results.geos]
    geo = hb.results.list_geos()[0]
    r = hb.results.geos[geo]
    r.channels["crm"] = dataclasses.replace(r.channels["crm"], spend=0.0, roi=math.nan, mroi=math.nan)
    assert math.isnan(r.channel_roi("crm")["roi"])
    slides, _ = business.build(inp)
    (a6,) = [s for s in slides if s.kicker.startswith("A6")]
    row = a6.data["rows"].index(inp.label("crm"))
    col = a6.data["cols"].index(inp.region_label(geo))
    assert a6.data["cells"][row][col]["t"] == "n/a"
    stray = [(s.kicker, t) for s in slides for t in texts(s) if re.search(r"\bnan\b|\binf\b", t, re.I)]
    assert not stray, stray[:5]


def test_missing_inputs_leave_no_stray_text(deck_with_gaps):
    stray = re.compile(r"\(\)|\bNone\b|\bnan\b|Readout: \.|· ·|· $|\bin ,")
    bad = [(title, t) for title, t in deck_with_gaps if stray.search(t)]
    assert not bad, bad[:5]
