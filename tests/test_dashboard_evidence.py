"""The dashboard's evidence wording, fixes 2 to 6 of v0.11's dashboard step 1,
checked on the page as a reader sees it (tests/js/page_text.js): text that
is on screen ("visible"), not only on hover or in a closed table, and the
labels of the charts.

2. Health quotes the shared standard's R-hat thresholds; an undefined R-hat
   is the Convergence check failing.
3. Each channel's calibration says which test and how (in-model, as a
   prior, in model selection), or "refused: no usable test" with the reason.
4. A model whose holdout isn't clean says so beside every ROI and fit
   figure, charts included, with or without a Compare tab.
5. An Experiments tab lists the registry as the report's A15 does.
6. Every channel number carries its grade, or "not graded".

Needs Node (tests/dashboard_helpers.py): skipped without it unless
REQUIRE_NODE=1, as in CI.
"""

from __future__ import annotations

from dataclasses import replace

import pytest

import rapid_mmm.dashboard as dash
from dashboard_helpers import E, ROOT, node, read_page  # noqa: F401  (node is a fixture)
from rapid_mmm.dashboard import build_payload, load_run, rhat_line, write_page
from rapid_mmm.health_rules import RHAT_PASS, RHAT_REVIEW
from rapid_mmm.models import ModelSet
from rapid_mmm.report.appendix import register_entries
from rapid_mmm.results import MMMResults

SAMPLE_A = str(ROOT / "data" / "models.json")


@pytest.fixture(scope="module")
def run_e():
    return load_run(E / "report.json")


@pytest.fixture(scope="module")
def page_e(node, run_e, tmp_path_factory):
    return read_page(node, write_page(build_payload(run_e.models, run_e.labels, run_e),
                                      tmp_path_factory.mktemp("e")))


@pytest.fixture(scope="module")
def page_a(node, tmp_path_factory):
    ms = ModelSet.from_env({"MMM_MODELS": SAMPLE_A})
    return read_page(node, write_page(build_payload(ms), tmp_path_factory.mktemp("a")))


@pytest.fixture(scope="module")
def page_calibrated(node, run_e, tmp_path_factory):
    """Business E's two in-model fits, with E's registry: TV calibrated by
    its go-dark, OLV, search and social refused."""
    ms = ModelSet({m: MMMResults.load(E / m) for m in ("hb_likelihood", "pymc_likelihood")})
    labels = {"hb_likelihood": "Hierarchical Bayesian", "pymc_likelihood": "PyMC-Marketing"}
    return read_page(node, write_page(build_payload(ms, labels, run_e), tmp_path_factory.mktemp("cal")))


def _labels(page, tab, chart_id):
    return next(c for c in page["tabs"][tab]["charts"] if c["id"] == chart_id)["labels"]


# ---------- fix 2: health from the shared standard

def test_the_rhat_line_quotes_the_standards_thresholds(monkeypatch):
    line = rhat_line({"max_r_hat": 1.03, "max_r_hat_parameter": "beta"})
    assert line == (f"1.030 (beta). Converged at {RHAT_PASS} or below; up to {RHAT_REVIEW} "
                    f"needs a closer look; above {RHAT_REVIEW} fails")
    assert "1.2" not in line
    monkeypatch.setattr(dash, "RHAT_PASS", 1.02)
    monkeypatch.setattr(dash, "RHAT_REVIEW", 1.08)
    moved = rhat_line({"max_r_hat": 1.03})
    assert "at 1.02 or below" in moved and "up to 1.08" in moved and "above 1.08 fails" in moved
    assert rhat_line({}) is None   # Robyn, ARIMA: no R-hat, no line


def test_sample_a_health_quotes_the_standard_not_1_2(page_a):
    vis = page_a["tabs"]["health"]["visible"]
    assert not [v for v in vis if "1.2 is converged" in v]
    lines = [v for v in vis if v.endswith(f"above {RHAT_REVIEW} fails")]
    assert len(lines) == 2   # Meridian and PyMC-Marketing; Robyn has no R-hat
    assert vis.count("Shared standard") == 3


def test_business_e_health_names_channels_as_the_run_file_does(page_e, run_e):
    """No raw channel key (one with an underscore that the run file labels)
    in E's visible or collapsed text, on the Health tab or any other: the
    Curve shape warning said "display_programmatic, ooh_dooh" before."""
    import re
    keys = [k for k in run_e.channel_labels if "_" in k]
    assert keys
    for tab, t in page_e["tabs"].items():
        for s in t["visible"] + t["collapsed"]:
            hit = [k for k in keys if re.search(rf"(?<![A-Za-z0-9]){k}(?![A-Za-z0-9])", s)]
            assert not hit, (tab, hit, s)
    health = " ".join(page_e["tabs"]["health"]["visible"])
    assert "Curve shape weakly identified for CRM, Display, Out of home, Performance Max, Radio & print, " \
           "Paid search, Paid social" in health


def test_an_undefined_rhat_is_the_convergence_check_failing(node, tmp_path):
    r = MMMResults.load(ROOT / "data" / "pymc_sample")
    h = {k: v for k, v in r.health.items() if k != "max_r_hat"}
    bad = replace(r, health={**h, "r_hat_undefined": ["beta[0]", "beta[1]"]})
    assert rhat_line(bad.health) == "undefined for 2 parameter elements, so the Convergence check fails"
    got = read_page(node, write_page(build_payload(ModelSet({"pymc": bad})), tmp_path))
    vis = got["tabs"]["health"]["visible"]
    i = vis.index("Convergence (undefined R-hat)")
    assert vis[i + 1:i + 3] == ["✕", "fail"]


# ---------- fix 3: calibration per channel and model

def test_calibration_names_the_test_and_how_on_screen(page_calibrated, page_a):
    vis = page_calibrated["tabs"]["channels"]["visible"]
    assert vis.count("calibrated by e-tv-go-dark-atlantic, in-model") == 2
    assert vis.count("refused: no usable test") == 6   # OLV, search, social in both fits
    for ch, test in (("Online video", "e-olv-heavy-up-ontario"), ("Paid search", "e-search-pause-west"),
                     ("Paid social", "e-social-double-quebec")):
        for m in ("Hierarchical Bayesian", "PyMC-Marketing"):
            assert [v for v in vis if v.startswith(f"{ch} in {m}: {test} was set aside. ")], (ch, m)
    a = page_a["tabs"]["channels"]["visible"]
    assert "calibrated by the lift test of 2026-03-02 to 2026-04-12, as a prior" in a
    assert "calibrated by the lift test of 2026-03-02 to 2026-04-12, in model selection" in a
    assert "not calibrated" in a


def _calibration_row(page, channel):
    """The calibration table's row for ``channel``, as on screen: the label,
    then each model's cell (badge mark, badge word, text)."""
    vis = page["tabs"]["channels"]["visible"]
    start = vis.index("Calibration with experiments")
    i = vis.index(channel, start)
    return vis[i:i + 7]


def test_a_set_aside_test_reads_refused_and_no_test_reads_not_calibrated(page_calibrated, run_e):
    """In business E's PyMC-Marketing fit that searched the registry: OLV had
    a registered test, set aside with its reason, so it is "refused"; CRM has
    no registered test at all, so it is "not calibrated"."""
    by_channel = {}
    for x in run_e.experiments:
        by_channel.setdefault(x["channel"], []).append(x)
    assert [x["id"] for x in by_channel["olv"]] == ["e-olv-heavy-up-ontario"]
    assert by_channel["olv"][0].get("exclude_from_calibration")
    assert "crm" not in by_channel
    pymc = MMMResults.load(E / "pymc_likelihood")
    cal = build_payload(ModelSet({"pymc_likelihood": pymc}), None, run_e)["calibration"]["pymc_likelihood"]
    olv, crm = cal["channels"]["olv"], cal["channels"]["crm"]
    assert olv["status"] == "refused" and olv["text"] == "refused: no usable test"
    reason = next(n for n in pymc.calibration_experiments["notes"] if "e-olv-heavy-up-ontario" in n)
    assert olv["refused"] == [{"test": "e-olv-heavy-up-ontario", "reason": reason.split("calibration: ", 1)[1]}]
    assert crm == {"status": "not calibrated", "text": "not calibrated"}
    # On screen: both fits' cells, OLV refused and CRM not calibrated.
    assert _calibration_row(page_calibrated, "Online video") == [
        "Online video", "!", "refused", "refused: no usable test", "!", "refused", "refused: no usable test"]
    assert _calibration_row(page_calibrated, "CRM")[:5] == ["CRM", "–", "not calibrated", "–", "not calibrated"]
    vis = page_calibrated["tabs"]["channels"]["visible"]
    assert f"Online video in PyMC-Marketing: e-olv-heavy-up-ontario was set aside. {olv['refused'][0]['reason']}" in vis
    assert not [v for v in vis if v.startswith("CRM in ")]


def test_a_fit_with_calibration_off_says_so_on_every_channel(page_e, run_e):
    """Business E's run-file fits had registry calibration switched off: every
    channel, OLV (a test set aside elsewhere) and CRM (no test) alike, reads
    "not calibrated (calibration off for this fit)", never the wording of a
    channel with no registered test."""
    off = "not calibrated (calibration off for this fit)"
    for m in ("hb_fit", "pymc_fit", "meridian_fit"):
        ce = run_e.models.models[m].calibration_experiments
        assert ce["registry"] is None and "switched off" in " ".join(ce["notes"]), m
    cal = build_payload(run_e.models, run_e.labels, run_e)["calibration"]
    for m in ("hb_fit", "pymc_fit", "meridian_fit"):
        assert {c: s["text"] for c, s in cal[m]["channels"].items()} == \
            {c: off for c in run_e.models.models[m].list_channels()}, m
    assert _calibration_row(page_e, "Online video") == ["Online video", "–", off, "–", off, "–", off]
    assert _calibration_row(page_e, "CRM") == ["CRM", "–", off, "–", off, "–", off]
    assert "not calibrated" not in page_e["tabs"]["channels"]["visible"]


# ---------- fix 4: holdout not clean, beside every ROI and fit figure

LEAKY = ("Meridian", "Robyn")


def test_leaky_holdouts_are_flagged_on_every_roi_chart_point(page_a):
    for chart in ("chart-roi", "chart-mroi"):
        for lab in _labels(page_a, "channels", chart):
            assert lab.endswith(" · holdout not clean") == any(f" · {m} · " in lab for m in LEAKY), lab
    bench = next(c for c in page_a["tabs"]["evidence"]["charts"] if c["id"] == "chart-bench-0")
    names = [d["label"] for d in bench["datasets"]]
    assert "Meridian (holdout not clean)" in names and "Robyn (holdout not clean)" in names and "PyMC" in names
    assert page_a["tabs"]["overview"]["visible"].count("ROI (holdout not clean)") == 2


def test_a_single_leaky_model_is_flagged_without_a_compare_tab(node, tmp_path):
    ms = ModelSet({"robyn": MMMResults.load(ROOT / "data" / "robyn_sample")})
    got = read_page(node, write_page(build_payload(ms), tmp_path))
    assert "compare" not in got["tabs"]
    assert "ROI (holdout not clean)" in got["tabs"]["overview"]["visible"]
    assert [v for v in got["tabs"]["overview"]["visible"] if v.startswith("Not a clean holdout: Robyn")]
    labels = _labels(got, "channels", "chart-roi")
    assert labels and all(lab.endswith(" · holdout not clean") for lab in labels)
    assert [v for v in got["tabs"]["health"]["visible"] if v.endswith("(holdout not clean)")]


# ---------- fix 5: the experiments register

# Business E's registry, record by record (data/business_e/experiments/):
# id, channel, region, and used or set aside in the registry.
E_REGISTRY = [
    ("e-social-double-quebec", "social", ["quebec"], "set aside"),
    ("e-olv-heavy-up-ontario", "olv", ["ontario"], "set aside"),
    ("e-search-pause-west", "search", ["west"], "set aside"),
    ("e-tv-go-dark-atlantic", "tv", ["atlantic"], "used"),
]


def test_the_register_is_business_es_four_records_exactly(page_e, run_e):
    payload = build_payload(run_e.models, run_e.labels, run_e)["register"]["rows"]
    assert [(r["id"], r["channel"], r["regions"], r["status"]) for r in payload] == [
        (i, ch, ", ".join(run_e.region_labels[g] for g in geos), st) for i, ch, geos, st in E_REGISTRY]
    recs = {x["id"]: x for x in run_e.experiments}
    assert sorted(recs) == sorted(p.stem for p in (E / "experiments").glob("*.json"))
    for i, ch, geos, st in E_REGISTRY:
        r = recs[i]
        assert (r["channel"], r["geos"]["treatment"], bool(r.get("exclude_from_calibration"))) == \
            (ch, geos, st == "set aside"), i
    vis = page_e["tabs"]["experiments"]["visible"]
    for (i, ch, geos, st), row in zip(E_REGISTRY, payload):
        at = vis.index(row["test"])
        assert vis[at:at + 2] == [f"{run_e.channel_labels[ch]} {recs[i]['design_type'].replace('_', ' ')}",
                                  ", ".join(run_e.region_labels[g] for g in geos)], i
        assert vis[at + 6] == st and vis[at + 7] == row["why"], i


def test_the_register_lists_every_record_as_the_report_does(page_e, run_e):
    vis = page_e["tabs"]["experiments"]["visible"]
    entries = register_entries(run_e.experiments, run_e.readout_checks, run_e.grades)
    assert len(entries) == len(list((E / "experiments").glob("*.json"))) == 4
    assert "Four tests registered: one used as evidence and three set aside. A test set aside stays " \
           "on record but never moves a model." in vis
    at = 0
    for e in entries:   # in start-date order, each with its own lift and reason
        want = e["lift_pct"] + (f" ({e['lift_pct_range']})" if e["lift_pct_range"] else "")
        at = vis.index(want, at)
        assert vis[at + 3] == ("used" if e["used"] else "set aside")
        assert vis[at + 4] == e["why"]
    assert vis.count("set aside") == 3 and vis.count("used") == 1


def test_no_register_tab_without_a_registry(page_a):
    assert "experiments" not in page_a["tabs"]


# ---------- fix 6: grades beside every channel number

def test_every_channel_number_carries_its_grade_on_business_e(page_e, run_e):
    head = run_e.grades["headline"]
    channels = page_e["tabs"]["channels"]
    names = {v: k for k, v in run_e.channel_labels.items()}
    for chart, kind in (("chart-roi", "roi_grade"), ("chart-mroi", "curve_grade")):
        for lab in _labels(page_e, "channels", chart):
            ch = names[lab.split(" · ")[0]]
            assert f" · grade {head[ch][kind]}" in lab, lab
    for row in [v for v in channels["collapsed"] if v.startswith("ROI grade")]:
        assert "curve grade" in row
    curves = page_e["tabs"]["curves"]
    for c in curves["charts"]:
        ch = c["id"].removeprefix("chart-curve-")
        est = [d["label"] for d in c["datasets"] if d["label"].startswith("estimate")]
        assert est == [f"estimate (curve grade {head[ch]['curve_grade']})"], c["id"]
        assert f"{run_e.channel_labels[ch]} · curve grade {head[ch]['curve_grade']}" in curves["visible"]


def test_without_grades_every_channel_number_says_not_graded(page_a):
    for chart in ("chart-roi", "chart-mroi"):
        assert all(" · not graded" in lab for lab in _labels(page_a, "channels", chart))
    for c in page_a["tabs"]["curves"]["charts"]:
        assert "estimate (curve not graded)" in [d["label"] for d in c["datasets"]], c["id"]
    assert "Not graded: this page was built without a grades file, so no channel's evidence is graded." \
        in page_a["tabs"]["channels"]["visible"]
