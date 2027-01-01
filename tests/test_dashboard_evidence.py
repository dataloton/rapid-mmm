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

import re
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


def _calibration_row(page, channel, n=7):
    """The calibration table's row for ``channel``, as on screen: the label,
    then each model's cell (badge mark, badge word if any, text): ``n``
    items in all."""
    vis = page["tabs"]["channels"]["visible"]
    start = vis.index("Calibration with experiments")
    i = vis.index(channel, start)
    return vis[i:i + n]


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
    # The register's reason (A15's wording), not the export's own note.
    assert olv["refused"] == [{"test": "e-olv-heavy-up-ontario", "reason":
                               "Set aside in the registry; not used to adjust the models. Its 90% range includes zero. "
                               "The region drifted −0.49% against the others before the test."}]
    assert crm == {"status": "not calibrated", "text": "not calibrated"}
    # On screen: both fits' cells, OLV refused and CRM not calibrated.
    assert _calibration_row(page_calibrated, "Online video") == [
        "Online video", "!", "refused", "refused: no usable test", "!", "refused", "refused: no usable test"]
    assert _calibration_row(page_calibrated, "CRM")[:5] == ["CRM", "–", "not calibrated", "–", "not calibrated"]
    vis = page_calibrated["tabs"]["channels"]["visible"]
    assert f"Online video in PyMC-Marketing: e-olv-heavy-up-ontario was set aside. {olv['refused'][0]['reason']}" in vis
    assert not [v for v in vis if v.startswith("CRM in ")]


def test_a_refused_test_is_on_screen_beside_the_one_that_was_used(node, run_e, tmp_path):
    """v0.12: the page listed refused tests only for channels with none used."""
    r = MMMResults.load(E / "pymc_likelihood")
    ce = r.calibration_experiments
    object.__setattr__(r, "calibration_experiments", {**ce, "notes": [*ce["notes"],
        "experiment tv-second (revision 1): its two analysis methods disagree, so it isn't used for "
        "calibration until that's resolved."]})
    payload = build_payload(ModelSet({"pymc_likelihood": r}), {"pymc_likelihood": "PyMC-Marketing"}, run_e)
    cal = payload["calibration"]["pymc_likelihood"]
    tv = cal["channels"]["tv"]
    assert tv["status"] == "calibrated" and "refused" not in tv      # not in the run's registry: no channel known
    tv["refused"] = [x for x in cal["set_aside"] if x["test"] == "tv-second"]
    assert tv["refused"]
    vis = read_page(node, write_page(payload, tmp_path))["tabs"]["channels"]["visible"]
    assert any("PyMC-Marketing: tv-second was set aside. Its two analysis methods disagree." in v for v in vis)


@pytest.mark.parametrize("lang, reason, many", [
    ("en", "Its channel isn't in the model: Archived TV.",
     "These channels aren't in the model: Archived TV, Archived search."),
    ("fr", "Son canal n’est pas dans le modèle\u00a0: Archived TV.",
     "Ces canaux ne sont pas dans le modèle\u00a0: Archived TV, Archived search.")])
def test_missing_channels_are_explained_once_on_screen(node, run_e, tmp_path, lang, reason, many):
    from rapid_mmm import i18n, registry
    from test_registry import go_dark, factorial

    r = MMMResults.load(E / "pymc_likelihood")
    missing = dict(go_dark(id="renamed-channel", channel="old_tv"), revision=1)
    spend = factorial()["spend"]
    pair = dict(factorial(id="missing-pair", channels=["old_tv", "old_search"],
                          spend={"old_tv": spend["tv"], "old_search": spend["search"]}), revision=1)
    partial = dict(factorial(id="partial-pair", channels=["tv", "old_tv"],
                             spend={"tv": spend["tv"], "old_tv": spend["search"]}), revision=1)
    _, notes = registry.matching([missing, pair, partial], r.list_channels())
    ce = r.calibration_experiments
    r = replace(r, calibration_experiments={**ce, "notes": [*ce["notes"], *notes, *notes]})
    run = replace(run_e, experiments=[*run_e.experiments, missing, pair, partial],
                  channel_labels={**run_e.channel_labels, "old_tv": "Archived TV",
                                  "old_search": "Archived search"})
    with i18n.use(lang):
        payload = build_payload(ModelSet({"pymc_likelihood": r}), {"pymc_likelihood": "PyMC-Marketing"}, run)
        set_aside = payload["calibration"]["pymc_likelihood"]["set_aside"]
        by_id = {x["test"]: x["reason"] for x in set_aside}
        assert by_id["renamed-channel"] == reason
        assert by_id["missing-pair"] == many
        assert by_id["partial-pair"] == reason
        vis = read_page(node, write_page(payload, tmp_path, texts=dash.page_texts([lang], {}, lang)))["tabs"]["channels"]["visible"]
    for test, text in [("renamed-channel", reason), ("missing-pair", many), ("partial-pair", reason)]:
        assert len([line for line in vis if test in line and " ".join(text.split()) in " ".join(line.split())]) == 1


def test_a_fit_with_calibration_off_says_so_on_every_channel(page_e, run_e):
    """Fits with registry calibration switched off (E's hb_fit, meridian_fit
    and the replaced pymc_fit): every channel, OLV (a test set aside
    elsewhere) and CRM (no test) alike, reads "not calibrated (calibration
    off for this fit)", never the wording of a channel with no registered
    test. On E's page the run's PyMC-Marketing fit searched the registry, so
    one row shows both wordings side by side."""
    off = "not calibrated (calibration off for this fit)"
    ms = ModelSet({m: MMMResults.load(E / m) for m in ("hb_fit", "pymc_fit", "meridian_fit")})
    for m, r in ms.models.items():
        ce = r.calibration_experiments
        assert ce["registry"] is None and "switched off" in " ".join(ce["notes"]), m
    cal = build_payload(ms, None, run_e)["calibration"]
    for m, r in ms.models.items():
        assert {c: s["text"] for c, s in cal[m]["channels"].items()} == {c: off for c in r.list_channels()}, m
    # The page's columns: the run's models less meridian_calibrated (FAIL, left out).
    assert [m for m in run_e.labels if m != "meridian_calibrated"] == ["hb_fit", "pymc_likelihood", "meridian_fit"]
    assert _calibration_row(page_e, "Online video", 8) == [
        "Online video", "–", off, "!", "refused", "refused: no usable test", "–", off]
    assert _calibration_row(page_e, "CRM") == ["CRM", "–", off, "–", "not calibrated", "–", off]
    assert _calibration_row(page_e, "TV", 8) == [
        "TV", "–", off, "✓", "calibrated", "calibrated by e-tv-go-dark-atlantic, in-model", "–", off]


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


# ---------- a run the report accepts builds a page

def test_a_run_with_fits_on_different_data_builds_without_a_comparison(node, tmp_path):
    """Business D's run: Meridian (11C) was fitted on its region-masked
    meridian_weekly.csv, the others on weekly.csv. The report reads the run;
    the page must too, with no Compare tab and the reason on the overview,
    while compare_models itself still refuses."""
    from rapid_mmm.compare import compare_models
    from rapid_mmm.dashboard import build
    run = load_run(ROOT / "data" / "business_d" / "report.json")
    # v0.12 (approved 2026-12-13): compare_models leaves the preprocessed
    # Meridian fit out, names the changes, and compares the other two.
    out = compare_models(run.models.models)
    assert [m["model"] for m in out["models"]] == ["hb_plan", "pymc_plan"]
    assert any("was fitted on a preprocessed version of weekly.csv" in w for w in out["warnings"])
    page = read_page(node, build(None, tmp_path, run=ROOT / "data" / "business_d" / "report.json"))
    assert "compare" not in page["tabs"] and "overview" in page["tabs"]
    # Worded for a client (v0.11.1): PyMC-Marketing's export doesn't record
    # the weeks it left out, so the difference can't be described and the
    # banner points to the data note; never a file name.
    assert ("The models were fitted on different data, so their results aren't compared line by line. "
            "The data note above says what differs. Each model's own numbers stand.") \
        in page["tabs"]["overview"]["visible"]


# ---------- one agreement wording for the report and the page

def test_channels_tab_reads_tv_as_the_cross_check_slide_does(page_e, run_e):
    """Business E's TV ranges overlap by less than half: since Amendment B
    (2026-12-15) that is inconclusive, not Meridian apart. Neither the
    Channels tab nor slide 11 names an outlier on TV or says they disagree."""
    from rapid_mmm.report import build_report
    for tab in ("channels", "compare"):
        vis = " ".join(page_e["tabs"][tab]["visible"])
        assert "sits apart from the other models on TV" not in vis, tab
        assert "disagree on TV" not in vis and "diverge on TV" not in vis, tab
    slide = next(s for s in build_report(E / "report.json").slides if s.kind == "diverge")
    assert slide.headline == "The models agree on radio & print; on the rest the comparison is inconclusive."


def test_every_agreement_verdict_has_wording():
    from rapid_mmm.compare import agreement_clause, agreement_tag, named_verdict
    name = {"meridian_fit": "Meridian"}.get
    assert named_verdict("outlier", "meridian_fit", name) == ("outlier", "Meridian")
    assert named_verdict("disagree", "meridian_fit", name) == ("outlier", "Meridian")
    assert named_verdict("outlier", "robyn_fit", name) == ("disagree", None)
    assert named_verdict(None, None, name) == (None, None)
    assert agreement_tag("outlier", "Meridian") == "Meridian apart" and agreement_tag(None) == "not compared"
    assert agreement_clause("inconclusive", "CRM", 1) == "the comparison is inconclusive on CRM"
    for f in (lambda: named_verdict("split", None, name), lambda: agreement_tag("split"),
              lambda: agreement_clause("split", "TV", 1)):
        with pytest.raises(ValueError, match="no wording"):
            f()


# At 390 px the forest chart's canvas is about 322 px wide (16 px page
# padding and 18 px card padding each side). At 11 px a character is about
# 6 px, so 24 characters (about 144 px) leaves more than half for the plot.
MAX_LINE = 24


@pytest.mark.parametrize("which", ["e", "a"])
def test_on_a_phone_each_forest_label_breaks_into_short_lines(node, run_e, tmp_path, which):
    """Plan item 8: on a phone the ROI and mROI charts label each row on
    short lines (channel, model, grade, flag), with the same words as the
    desktop label, so Chart.js doesn't cut them off."""
    if which == "e":
        payload = build_payload(run_e.models, run_e.labels, run_e)
    else:
        payload = build_payload(ModelSet.from_env({"MMM_MODELS": SAMPLE_A}))
    page = write_page(payload, tmp_path)
    wide, phone = read_page(node, page), read_page(node, page, narrow=True)
    for cid in ("chart-roi", "chart-mroi"):
        w = next(c for c in wide["tabs"]["channels"]["charts"] if c["id"] == cid)["labels"]
        p = next(c for c in phone["tabs"]["channels"]["charts"] if c["id"] == cid)["labels"]
        assert all(isinstance(x, str) for x in w)
        assert len(p) == len(w) > 0
        assert [" · ".join(x) for x in p] == w
        assert max(len(line) for x in p for line in x) <= MAX_LINE, cid
    assert phone["tabs"]["channels"]["visible"] == wide["tabs"]["channels"]["visible"]


def test_a_grade_with_two_caps_shows_what_sets_it_and_what_also_limits_it(node, run_e, tmp_path):
    """TV graded C by one cap, with a looser B cap also applying: the
    Channels table and the curve card say what the grade is set by, then
    the other cap, in the grading's own terms, at laptop and phone width."""
    import copy
    from grade_changes import TWO_CAPS_ALSO, TWO_CAPS_MAIN, give_two_caps
    run = replace(run_e, grades=give_two_caps(copy.deepcopy(run_e.grades), "tv"))
    payload = build_payload(run.models, run.labels, run)
    want = f"set by: {TWO_CAPS_MAIN}; also limited by: {TWO_CAPS_ALSO}"
    assert payload["grades"]["channels"]["tv"]["also_text"] == f"also limited by: {TWO_CAPS_ALSO}"
    # E's own TV steps: grades' next step first, then the others (0.12.1, one source).
    raise_text = payload["grades"]["channels"]["tv"]["raise_text"]
    tv = run_e.grades["headline"]["tv"]
    first = tv["next_step"].rstrip(".")
    assert raise_text.startswith("to raise it: " + first[:1].lower() + first[1:]), raise_text
    # Relabelled like every page text, and no closing stop (the page adds one).
    olv = payload["grades"]["channels"]["olv"]["raise_text"]
    assert "geo test on olv" in run_e.grades["headline"]["olv"]["raise_grade"]["also_needed"][-1]
    assert " olv" not in olv and olv.endswith("geo test on Online video"), olv   # the page's label
    assert not raise_text.endswith(".")
    page = write_page(payload, tmp_path)
    for got in (read_page(node, page), read_page(node, page, narrow=True)):
        # The Channels table is folded under its chart; the curve card's note is on show.
        table = " ".join(got["tabs"]["channels"]["collapsed"])
        assert f"ROI grade C; curve grade C; {want}; {raise_text}" in table
        assert f"Curve grade C, {want}." in got["tabs"]["curves"]["visible"]
        curves = " ".join(got["tabs"]["curves"]["visible"])
        assert f"Curve grade C; {raise_text}." in curves and f"{raise_text}.." not in curves
    # Without a secondary cap the line doesn't appear. E's regenerated record
    # (2026-12-15) has secondary caps on some channels, not on TV.
    plain = build_payload(run_e.models, run_e.labels, run_e)
    capped = {ch for ch, h in run_e.grades["headline"].items() if any((h.get("also_limited_by") or {}).values())}
    assert "tv" not in capped and capped
    for ch, c in plain["grades"]["channels"].items():
        assert (c["also_text"] is None) == (ch not in capped), ch


def test_the_evidence_column_keeps_a_readable_width_on_a_phone(page_e, run_e):
    """The Channels table scrolls sideways on a phone; its Evidence column
    (grade reasons, sentences) is the only free-text column and keeps at
    least 35 characters a line there, so the reasons don't squeeze to a
    word or two a line."""
    prose = page_e["tabs"]["channels"]["prose"]
    assert prose[0] == "Evidence"
    rows = [t for t in page_e["tabs"]["channels"]["collapsed"] if t.startswith("ROI grade ")]
    assert prose[1:] == rows and len(rows) >= 3
    # The Evidence grades tab's answers are free text too (0.12.1).
    assert not any("prose" in t for k, t in page_e["tabs"].items() if k not in ("channels", "grades"))
    css = (ROOT / "src" / "rapid_mmm" / "dashboard_assets" / "style.css").read_text(encoding="utf-8")
    narrow = css[css.index("@media (max-width: 768px)"):]
    narrow = narrow[:narrow.index("\n}\n")]
    assert re.search(r"th\.prose, td\.prose \{ min-width: 35ch; line-height: 1\.5;", narrow)


def test_the_experiments_table_stacks_into_cards_under_its_column_names(page_e):
    """Plan item 8: every cell of the register's table carries its column's
    name, which CSS shows above it when a phone stacks the rows into cards."""
    head = ["Test", "Region", "Start", "Lift", "Lift in revenue (90% range)", "Status", "Why", "Calibrates"]
    vis = page_e["tabs"]["experiments"]["visible"]
    assert vis[vis.index(head[0]):vis.index(head[0]) + len(head)] == head
    (rows,) = page_e["tabs"]["experiments"]["stacked"]
    assert len(rows) == 4 and all(r == head for r in rows)
    # The Evidence grades tab's answers stack into cards too (0.12.1).
    assert not any("stacked" in t for k, t in page_e["tabs"].items() if k not in ("experiments", "grades"))


BASIS_HEAD = ("Switch-off ROI for every model: the outcome lost if the channel were off for the whole "
              "period, per unit of its spend, including any synergy the channel is part of. ")
BASIS_TAIL = " The optimiser runs on each model as loaded, synergy included."


def test_the_compare_intro_names_the_models_on_the_page(page_e, page_a):
    """The Compare tab's intro names the page's own models by the page's
    labels and says which add a synergy: E's three fits have none (no
    Robyn, no "hb"); sample A's Meridian was given one."""
    e = page_e["tabs"]["compare"]["visible"]
    assert BASIS_HEAD + "Hierarchical Bayesian, PyMC-Marketing and Meridian report this directly." + BASIS_TAIL in e
    assert not any(re.search(r"\bRobyn\b|\bhb\b", s) for s in e)
    a = page_a["tabs"]["compare"]["visible"]
    assert (BASIS_HEAD + "PyMC and Robyn report this directly; Meridian adds its synergy to the channel's "
            "own effect. Meridian's own-effect ROI is not compared." + BASIS_TAIL) in a


def test_basis_text_forms():
    from rapid_mmm.compare import basis_text
    assert basis_text(["A"], []) == BASIS_HEAD + "A reports this directly." + BASIS_TAIL
    assert basis_text([], ["A", "B"]) == (BASIS_HEAD + "A and B add their synergy to the channel's own effect. "
                                          "Their own-effect ROIs are not compared." + BASIS_TAIL)


# ---------- a synthetic business says so, and only then

CASE_STUDY = "https://github.com/dataloton/rapid-mmm/blob/main/docs/case-study.md"


def test_only_a_run_marked_synthetic_opens_with_the_synthetic_note(node, page_a, page_e, tmp_path_factory):
    """Business E's run file says "synthetic": true with its case-study
    link, so E's Overview opens with the note and the link. Sample A,
    sample B and business D's run carry no flag, so no page of theirs has
    the note, on any tab."""
    from rapid_mmm.dashboard import SYNTHETIC_NOTE, build
    assert SYNTHETIC_NOTE == ("Synthetic business: the true returns are known. "
                              "The case study shows where these models are wrong.")
    ov = page_e["tabs"]["overview"]
    assert ov["visible"][0] == SYNTHETIC_NOTE
    assert {"text": "Read the case study", "href": CASE_STUDY} in ov["links"]
    others = {"sample_a": page_a,
              "sample_b": read_page(node, build(str(ROOT / "data" / "hb" / "models.json"),
                                                tmp_path_factory.mktemp("sb"))),
              "business_d": read_page(node, build(None, tmp_path_factory.mktemp("d"),
                                                  run=ROOT / "data" / "business_d" / "report.json"))}
    for name, page in others.items():
        assert not any("Synthetic business" in s for s in _all_text(page)), name
        assert not any(link["href"] == CASE_STUDY for t in page["tabs"].values() for link in t["links"]), name


def test_a_synthetic_flag_needs_an_https_case_study_link():
    from rapid_mmm.dashboard import synthetic_flag
    assert synthetic_flag({}) is None
    assert synthetic_flag({"synthetic": "yes", "case_study": CASE_STUDY}) is None
    assert synthetic_flag({"synthetic": True, "case_study": CASE_STUDY})["case_study"] == CASE_STUDY
    for bad in (None, "docs/case-study.md", "javascript:alert(1)"):
        with pytest.raises(ValueError, match="case_study"):
            synthetic_flag({"synthetic": True, "case_study": bad})


def test_the_published_sample_page_links_to_business_e(node, page_e, tmp_path):
    """The sample page, built with the arguments pages.yml passes (both
    datasets and --link), links to business E's page by a path relative to
    itself, so it resolves under the Pages project folder; a page built
    without --link has no header links."""
    from rapid_mmm.dashboard import main
    text = "Business E (synthetic): three engines, grades and experiments"
    main(["--out", str(tmp_path),
          "--dataset", "a", "Sample business A: 3 engines", str(ROOT / "data"),
          "--dataset", "b", "Sample business B: hb with geo and creatives",
          str(ROOT / "data" / "hb" / "models.json"),
          "--link", text, "business-e/"])
    page = read_page(node, tmp_path / "index.html")
    assert page["header_links"] == [{"text": text, "href": "business-e/"}]
    assert page_e["header_links"] == []


def test_a_link_href_is_relative_or_https():
    from rapid_mmm.dashboard import page_links
    assert page_links([("E", "business-e/"), ("Repo", CASE_STUDY)])[1]["href"] == CASE_STUDY
    assert page_links(None) == []
    # "/business-e/" would leave the Pages project folder for the domain root.
    for bad in (("E", "/business-e/"), ("E", "javascript:alert(1)"), ("E", "http://example.com"),
                ("E", "//example.com"), (" ", "business-e/")):
        with pytest.raises(ValueError, match="link"):
            page_links([bad])


# ---------- no answer key on any page

ANSWER_KEY = re.compile(r"truth|true lift", re.I)


def _all_text(page) -> list[str]:
    out = [page.get("subtitle") or ""] + list(page.get("controls") or [])
    for t in page["tabs"].values():
        out += [t.get("title") or ""] + t["visible"] + t["hover"] + t["collapsed"]
        for c in t["charts"]:
            out += [str(c.get("title") or "")] + [str(x) for x in c.get("labels") or []]
            out += [str(d.get("label") or "") for d in c.get("datasets") or []]
    return out


def test_no_page_mentions_the_answer_key(node, page_a, page_e, page_calibrated, tmp_path_factory):
    """No visible, hover, collapsed or chart text on any sample page says
    "truth" or "true lift": a public page that quotes the answer key reads as
    if the model saw it. The likelihood fits' exports name test_truth.json in
    their set-aside notes, so page_calibrated is the page that can fail."""
    from rapid_mmm.dashboard import build
    pages = {"sample_a": page_a, "business_e_run": page_e, "business_e_likelihood": page_calibrated}
    pages["sample_b"] = read_page(node, build(str(ROOT / "data" / "hb" / "models.json"),
                                              tmp_path_factory.mktemp("sample_b")))
    notes = " ".join(MMMResults.load(E / "pymc_likelihood").calibration_experiments["notes"])
    assert ANSWER_KEY.search(notes)    # the exports do say it; the page must not
    for name, page in pages.items():
        hits = [s for s in _all_text(page) if ANSWER_KEY.search(s)]
        assert not hits, (name, hits)
