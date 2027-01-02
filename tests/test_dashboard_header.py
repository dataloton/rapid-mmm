"""v0.11.1 fixes from the live check of v0.11.0's pages:

- the Geo picker and the subtitle name regions as the run file does
  (business E's "atlantic" reads "Atlantic"; without names, the report's
  rule: ab_calgary -> AB Calgary);
- the tab bar scrolls sideways with no visible scrollbar;
- at phone width the colour-theme button stays in the title's row;
- a run file's data notes are written for a client: no export, region or
  file names.

The page tests need Node and skip without it unless REQUIRE_NODE=1, as in CI.
"""

from __future__ import annotations

import json
import re
import subprocess

import pytest

from dashboard_helpers import ROOT, node, read_page  # noqa: F401  (node is a fixture)
from rapid_mmm.dashboard import build
from rapid_mmm.report.data import region_label

E = ROOT / "data" / "business_e" / "report.json"
D = ROOT / "data" / "business_d" / "report.json"
CSS = (ROOT / "src" / "rapid_mmm" / "dashboard_assets" / "style.css").read_text(encoding="utf-8")


def test_region_label_uses_the_run_files_names_else_the_key_in_words():
    assert region_label({"atlantic": "Atlantic Canada"}, "atlantic") == "Atlantic Canada"
    assert region_label(None, "ab_calgary") == "AB Calgary"
    assert region_label({}, "on_southwest") == "ON Southwest"


def test_e_geo_picker_and_subtitle_use_region_names(node, tmp_path):
    page = build(None, tmp_path, run=E)
    names = json.loads(E.read_text(encoding="utf-8"))["region_labels"]
    controls = read_page(node, page)["controls"]
    for key, name in names.items():
        assert name in controls, name
        assert key not in controls, key          # the raw key is never shown
    sub = read_page(node, page, query="geo=atlantic")["subtitle"]
    assert sub.endswith("geo: Atlantic"), sub


def test_d_geo_picker_writes_region_keys_in_words(node, tmp_path):
    controls = read_page(node, build(None, tmp_path, run=D))["controls"]
    assert "AB Calgary" in controls and "ON Southwest" in controls
    assert not [t for t in controls if re.fullmatch(r"[a-z]+_[a-z_]+", t)], controls


def _block(css: str, selector: str) -> str:
    m = re.search(re.escape(selector) + r"\s*\{([^}]*)\}", css)
    assert m, selector
    return m.group(1)


def test_tab_bar_scrolls_without_a_visible_scrollbar():
    bar = _block(CSS, ".tabs-wrap")
    assert "overflow-x: auto" in bar                     # still scrolls
    assert "scrollbar-width: none" in bar                 # Firefox
    assert "display: none" in _block(CSS, ".tabs-wrap::-webkit-scrollbar")   # Chrome, Safari, Edge


def test_theme_button_shares_the_title_row_at_phone_width():
    phone = CSS[CSS.index("@media (max-width: 768px)"):]
    phone = phone[:phone.index("\n}\n")]
    assert "flex-wrap: wrap" not in _block(phone, ".top-row")
    assert "grid-row: 1" in _block(phone, ".top-row .theme-btn")
    assert "grid-row: 1" in _block(phone, ".top-row > div:first-child")
    assert "grid-row: 2" in _block(phone, ".top-row .controls")


# A note for a client names regions and models as the report does, never an
# export folder, a region key or a data file.
ANALYST = re.compile(r"\b\w+\.(?:csv|json|nc|pkl|npz)\b|\b[a-z0-9]+_[a-z0-9_]+\b")


def run_files() -> list:
    out = subprocess.run(["git", "ls-files", "data/report.json", "data/*/report.json"],
                         cwd=ROOT, capture_output=True, text=True, check=True).stdout.split()
    assert out, "no run files found"
    return [ROOT / p for p in out]


def test_run_file_notes_are_written_for_a_client():
    found = {}
    for path in run_files():
        notes = json.loads(path.read_text(encoding="utf-8")).get("notes") or []
        for n in [notes] if isinstance(notes, str) else notes:
            hits = [m.group(0) for m in ANALYST.finditer(n)]
            if hits:
                found[path.parent.name] = hits
    assert not found, found


def _fits(meridian_weeks, pymc_weeks):
    from types import SimpleNamespace as N
    hb = N(health={}, notes={"plan_options": {"excluded_geo_weeks": [["on_southwest", "2024-09-02"]]}})
    pymc = N(health={}, notes={} if pymc_weeks is None else {"plan_options": {"excluded_geo_weeks": pymc_weeks}})
    mer = N(health={"masked_geo_weeks": meridian_weeks}, notes={})
    return {"hb": hb, "pymc": pymc, "meridian": mer}


SPLIT = {"weekly.csv": ["hb", "pymc"], "meridian_weekly.csv": ["meridian"]}
LABELS = {"hb": "Hierarchical Bayesian", "pymc": "PyMC-Marketing", "meridian": "Meridian"}


def test_not_compared_names_the_extra_weeks_a_fit_left_out():
    from rapid_mmm.dashboard import not_compared_text
    fits = _fits([["on_southwest", "2024-09-02"], ["ab_calgary", "2025-07-07"]],
                 [["on_southwest", "2024-09-02"]])
    assert not_compared_text(SPLIT, LABELS, fits, None, True) == (
        "Meridian was fitted with one more week left out (AB Calgary; see the data note), "
        "so its results aren't compared line by line with the other models.")
    assert "(AB Calgary)" in not_compared_text(SPLIT, LABELS, fits, None, False)
    assert "(Calgary; " in not_compared_text(SPLIT, LABELS, fits, {"ab_calgary": "Calgary"}, True)


@pytest.mark.parametrize("regions, places", [
    (["ab_calgary", "on_southwest"], "AB Calgary and ON Southwest"),
    ([f"r{i}" for i in range(5)], "R0, R1, R2, R3 and R4"), ([f"r{i}" for i in range(6)], "6 regions")])
def test_one_week_in_several_regions_is_one_week(regions, places):
    """Counted as in the sentences on Robyn and the forecast. More than five regions have no names."""
    from rapid_mmm.dashboard import not_compared_text
    both = [["on_southwest", "2024-09-02"]]                              # hb's, as in _fits
    fits = _fits([*both, *([g, "2025-07-07"] for g in regions)], both)
    said = not_compared_text(SPLIT, LABELS, fits, None, False)
    assert said.startswith(f"Meridian was fitted with one more week left out ({places}), so ")


def test_not_compared_falls_back_when_the_difference_cant_be_described():
    from rapid_mmm.dashboard import not_compared_text
    plain = ("The models were fitted on different data, so their results aren't compared line by line. "
             "Each model's own numbers stand.")
    # PyMC-Marketing records no weeks; the two groups' weeks aren't nested;
    # the weeks are the same (the files differ in columns, which no export records).
    for fits in (_fits([["ab_calgary", "2025-07-07"]], None),
                 _fits([["ab_calgary", "2025-07-07"]], [["on_southwest", "2024-09-02"]]),
                 _fits([["on_southwest", "2024-09-02"]], [["on_southwest", "2024-09-02"]])):
        assert not_compared_text(SPLIT, LABELS, fits, None, False) == plain
    assert "The data note above says what differs." in not_compared_text(
        SPLIT, LABELS, _fits([], None), None, True)
    # Neither weekly.csv fit records its weeks: unknown isn't "none left out".
    from types import SimpleNamespace as N
    unknown = {"hb": N(health={}, notes={}), "pymc": N(health={}, notes={}),
               "meridian": N(health={"masked_geo_weeks": [["ab_calgary", "2025-07-07"]]}, notes={})}
    assert not_compared_text(SPLIT, LABELS, unknown, None, False) == plain


def test_d_not_compared_banner_has_no_file_or_export_names(node, tmp_path):
    vis = read_page(node, build(None, tmp_path, run=D))["tabs"]["overview"]["visible"]
    i = vis.index("Not compared:")
    banner = vis[i + 1]
    assert banner.startswith("The models were fitted on different data"), banner
    assert not ANALYST.search(banner), banner


def test_the_analyst_pattern_catches_the_old_d_note():
    old = ("Meridian (meridian_plan_11c, on meridian_weekly.csv) also masks ab_calgary on "
           "2025-07-07, besides the three on_southwest weeks")
    hits = {m.group(0) for m in ANALYST.finditer(old)}
    assert {"meridian_plan_11c", "ab_calgary", "on_southwest"} <= hits
    assert any(h.endswith(".csv") for h in hits)
