"""Two engines are the minimum for more than Likely (docs/DECISIONS.md,
2026-12-23): fewer never grade above B, two fits of one engine aren't
agreement, and the report, the PowerPoint and the dashboard say so wherever
a grade is shown, in English and French.

Built on business F's hb export and grading inputs in a scratch folder, so
nothing here depends on how many models business F ships.
"""

from __future__ import annotations

import itertools
import json
import os
import re
import shutil
from html import unescape

import pytest

from dashboard_helpers import ROOT, node, read_page  # noqa: F401  (node is a fixture)
from rapid_mmm import grades

F = ROOT / "data" / "business_f"
# French puts a no-break space before a colon, so it never starts a line.
ONE_MODEL = {"en": "One model: agreement not checked", "fr": "Un seul modèle\u00a0: accord non vérifié"}
ONE_ENGINE = {"en": "One engine: agreement not checked", "fr": "Un seul moteur\u00a0: accord non vérifié"}


def _dataset(out, models: dict[str, str]):
    """A dataset folder with ``models`` ({name: business F's folder}), graded."""
    pytest.importorskip("pandas")
    from rapid_mmm import grading
    out.mkdir(parents=True)
    shutil.copy2(F / "weekly.csv", out / "weekly.csv")
    for folder in ("diagnosis", "configs"):
        shutil.copytree(F / folder, out / folder)
    config = {"hb_fit": "configs/hb.json", "pymc_fit": "configs/pymc.json"}
    for name, src in models.items():
        shutil.copytree(F / src, out / name, ignore=shutil.ignore_patterns("*.nc"))
    (out / "grading.json").write_text(json.dumps({
        "diagnosis_config": "diagnosis/config.json",
        "models": {m: {"export": m, "config": config[src]} for m, src in models.items()}}), encoding="utf-8")
    run = json.loads((F / "report_2026-12-19.json").read_text(encoding="utf-8"))
    run["models"] = {m: {"export": m, "engine": src.split("_")[0]} for m, src in models.items()}
    run["grades"] = "grades.json"                 # this folder's own
    (out / "report.json").write_text(json.dumps(run), encoding="utf-8")
    grading.grade_models(dataset=str(out), out_dir=str(out))
    return out


@pytest.fixture(scope="module")
def hb_alone(tmp_path_factory):
    return _dataset(tmp_path_factory.mktemp("one") / "data", {"hb_fit": "hb_fit"})


@pytest.fixture(scope="module")
def hb_twice(tmp_path_factory):
    return _dataset(tmp_path_factory.mktemp("twice") / "data", {"hb_fit": "hb_fit", "hb_again": "hb_fit"})


def _grades(folder):
    return json.loads((folder / "grades.json").read_text(encoding="utf-8"))


# ------------------------------------------------------------- the rule

@pytest.mark.parametrize("engine, family", [
    ("rapid-mmm hb (PyMC 6.4.0)", "hb"), ("PyMC-Marketing 1.5.0", "pymc"),
    ("Google Meridian 2.2.2", "meridian"), ("Robyn 3.12.1 (R 4.6.2)", "robyn"),
    ("synthetic (PyMC-Marketing export format)", "pymc"), ("hb", "hb"), ("pymc", "pymc"),
    ("Some Engine 2.0", "some engine"), ("Some Engine 2.1", "some engine"), (None, "unknown"), ("", "unknown")])
def test_an_engine_is_known_by_its_name_not_its_version(engine, family):
    """hb's own string names PyMC, the library it is built on."""
    assert grades.engine_family(engine) == family


def test_no_grade_above_likely_without_a_second_engine():
    """Every mix of the other parts, at any level: one engine never passes B."""
    assert grades.ONE_ENGINE_CEILING == "B"
    levels = ("A", "B", "C", "D", None)
    seen = set()
    for why in ("one healthy engine", grades.SAME_ENGINE):
        for conv, ident, exp, kb in itertools.product(levels, repeat=4):
            g = grades.grade_channel({"convergence": conv, "identifiability": ident, "agreement": None,
                                      "experiment": exp, "kb": kb}, not_assessed_why={"agreement": why})
            seen.add(g["roi_grade"])
            for key in ("roi_grade", "curve_grade"):
                assert grades.worst([g[key], grades.ONE_ENGINE_CEILING]) == g[key], (why, conv, ident, exp, kb)
    assert seen == {"C", "D"}          # today's not-assessed cap is the stricter one, and it stays


@pytest.mark.parametrize("why", ["one healthy engine", grades.SAME_ENGINE, "fitted on another data file"])
def test_loosening_the_not_assessed_cap_stops_at_likely(monkeypatch, why):
    """The ceiling itself: with the stricter C lifted, B is as far as it goes."""
    monkeypatch.setitem(grades.NOT_ASSESSED_CAP, "agreement", "A")
    monkeypatch.setitem(grades.NOT_ASSESSED_CAP, "experiment", "A")
    g = grades.grade_channel({"convergence": "A", "identifiability": "A", "agreement": None,
                              "experiment": "A", "kb": "A"}, not_assessed_why={"agreement": why})
    assert g["roi_grade"] == "B"


def test_two_fits_of_one_engine_cant_outvote_another(tmp_path, monkeypatch):
    """hb twice at 1.0-1.5 and PyMC-Marketing at 3-4 is a disagreement (D),
    as it is with hb once: not PyMC-Marketing standing apart (C)."""
    from rapid_mmm import compare, grading
    out = _dataset(tmp_path / "data", {"hb_fit": "hb_fit", "hb_again": "hb_fit", "pymc_fit": "pymc_fit"})
    real = compare._channel_row

    def row(r, ch):
        lo, hi = (3.0, 4.0) if grades.engine_family(r.engine) == "pymc" else (1.0, 1.5)
        return {**real(r, ch), "roi": (lo + hi) / 2, "roi_median": (lo + hi) / 2, "roi_ci": [lo, hi]}
    monkeypatch.setattr(compare, "_channel_row", row)
    got = {}
    for models in (("hb_fit", "pymc_fit"), ("hb_fit", "hb_again", "pymc_fit")):
        cfg = {m: {"export": out / m, "config": out / "configs" / ("pymc.json" if m == "pymc_fit" else "hb.json")}
               for m in models}
        g = grading.grade_dataset(out / "diagnosis" / "config.json", cfg)
        got[len(models)] = g["models"]["hb_fit"]["channels"]["tv"]["components"]["agreement"]
    for a in got.values():
        assert (a["level"], a["value"]["verdict"], a["value"]["outlier"]) == ("D", "disagree", None)


def test_hb_alone_is_capped_and_says_why(hb_alone):
    for ch, h in _grades(hb_alone)["headline"].items():
        assert h["roi_grade"] == "C", ch
        assert h["set_by"] == {"hb_fit": ["agreement not assessed: one healthy engine"]}, ch
        assert h["questions"]["agreement"]["reason"] == "only one model compared", ch


def test_two_fits_of_one_engine_are_not_agreement(hb_twice):
    """Before this rule the same fit listed twice graded B: "the models'
    ranges agree"."""
    for ch, h in _grades(hb_twice)["headline"].items():
        a = h["questions"]["agreement"]
        assert h["roi_grade"] == "C", ch
        assert set(h["set_by"]) == {"hb_fit", "hb_again"}, ch
        assert set(h["set_by"]["hb_fit"]) == {"agreement not assessed: " + grades.SAME_ENGINE}, ch
        assert a["answer"] == "Mixed" and a["reason"] == "every model compared is the same engine", ch


def test_excluding_the_other_engine_leaves_one(tmp_path):
    """An analyst who leaves PyMC-Marketing out of a channel leaves two fits
    of hb, which can't agree with themselves either."""
    from rapid_mmm import grading
    out = _dataset(tmp_path / "data", {"hb_fit": "hb_fit", "hb_again": "hb_fit", "pymc_fit": "pymc_fit"})
    cfg = {m: {"export": out / m, "config": out / "configs" / ("pymc.json" if m == "pymc_fit" else "hb.json")}
           for m in ("hb_fit", "hb_again", "pymc_fit")}
    g = grading.grade_dataset(out / "diagnosis" / "config.json", cfg, exclude={"tv": {"pymc_fit": "a test"}})
    hb = g["models"]["hb_fit"]["channels"]
    assert hb["tv"]["components"]["agreement"]["level"] is None
    assert hb["tv"]["components"]["agreement"]["reason"] == grades.SAME_ENGINE
    assert hb["olv"]["components"]["agreement"]["level"] is not None       # two engines there


# ------------------------------------------------------------ the label

def _graded(**models):
    return {"headline": {"tv": {"roi_grade": "C"}}, "healthy_models": [m for m, (_, ok) in models.items() if ok],
            "models": {m: {"engine": e} for m, (e, _) in models.items()}}


def test_when_the_label_shows():
    hb, pymc = "rapid-mmm hb (PyMC 6.4.0)", "PyMC-Marketing 1.5.0"
    assert grades.one_engine_note(_graded(a=(hb, True))) == ONE_MODEL["en"]
    assert grades.one_engine_note(_graded(a=(hb, True), b=(pymc, False))) == ONE_MODEL["en"]
    assert grades.one_engine_note(_graded(a=(hb, True), b=(hb, True))) == ONE_ENGINE["en"]
    assert grades.one_engine_note(_graded(a=(hb, True), b=(pymc, True))) is None
    assert grades.one_engine_note(_graded(a=(hb, False))) is None      # no grade is shown
    assert grades.one_engine_note(None) is None and grades.one_engine_note({}) is None


def _two_engines(levels: dict[str, tuple]):
    """hb and PyMC-Marketing, with each channel's agreement level in each
    model (a channel missing from a model: "absent")."""
    g = _graded(a=("rapid-mmm hb (PyMC 6.4.0)", True), b=("PyMC-Marketing 1.5.0", True))
    g["headline"] = {ch: {"roi_grade": "C"} for ch in levels}
    for i, m in enumerate("ab"):
        g["models"][m]["channels"] = {ch: {"components": {"agreement": {"level": lv[i]}}}
                                      for ch, lv in levels.items() if lv[i] != "absent"}
    return g


@pytest.mark.parametrize("levels, label", [
    ({"tv": ("A", "A"), "olv": ("A", "A")}, None),
    ({"tv": (None, None), "olv": ("A", "A")}, "TV: agreement not checked"),              # an analyst's exclusion
    ({"tv": (None, "absent"), "olv": ("A", "A")}, "TV: agreement not checked"),          # one export lacks it
    ({"tv": (None, None), "olv": (None, None), "crm": ("A", "A")}, "2 channels: agreement not checked"),
    ({"tv": (None, None), "olv": (None, None)}, "Models not compared: agreement not checked")])
def test_the_label_names_channels_that_rest_on_one_engine(levels, label):
    assert grades.one_engine_note(_two_engines(levels), {"tv": "TV", "olv": "Online video"}.get) == label


def test_the_summary_stays_in_english():
    from rapid_mmm import i18n
    with i18n.use("fr"):
        assert ONE_MODEL["en"] in grades.summary_markdown(_graded(a=("hb", True)))


def test_grades_where_one_engine_agreed_with_itself_ask_for_a_regrade(hb_twice):
    """grades.json from 0.12.1 for two hb fits holds B: the budget limits
    don't take it as confirmed."""
    from rapid_mmm import grade_limits
    now = _grades(hb_twice)
    loaded = {m: {"folder": str(hb_twice / m), "engine": g["engine"], "sha256": grade_limits._sha(g["data_fingerprint"]),
                  "fit_identity": g.get("fit_identity")} for m, g in now["models"].items()}
    assert grade_limits.grades_check(now, hb_twice / "grades.json", loaded) is None
    for g in now["models"].values():
        for c in g["channels"].values():
            c["components"]["agreement"]["level"] = "A"
    kind, why = grade_limits.grades_check(now, hb_twice / "grades.json", loaded)
    assert kind == grade_limits.UNCONFIRMED and "fits of one engine" in why


@pytest.mark.parametrize("name", ["business_c", "business_d", "business_e", "business_f"])
def test_no_committed_sample_carries_the_label(name):
    """Each has two healthy engines or more, so its pages and grades keep
    their words."""
    g = json.loads((ROOT / "data" / name / "grades.json").read_text(encoding="utf-8"))
    assert len({grades.engine_family(g["models"][m]["engine"]) for m in g["healthy_models"]}) >= 2
    assert grades.one_engine_note(g) is None
    assert "agreement not checked" not in grades.summary_markdown(g)


def test_the_summary_says_it(hb_alone, hb_twice):
    for folder, label in ((hb_alone, ONE_MODEL), (hb_twice, ONE_ENGINE)):
        text = (folder / "grades_summary.md").read_text(encoding="utf-8")
        assert label["en"] in text.split("## Headline per channel")[0]


@pytest.fixture
def on(monkeypatch):
    """The server on a models folder made of a dataset's exports."""
    from rapid_mmm import server

    def load(folder):
        models = {p.parent.name: p.parent.name for p in sorted(folder.glob("*/model_info.json"))}
        (folder / "models.json").write_text(json.dumps(models), encoding="utf-8")
        for v in ("MMM_MODELS", "MMM_EXPERIMENTS", "MMM_RUNS"):
            monkeypatch.delenv(v, raising=False)
        monkeypatch.setenv("MMM_DATA_DIR", str(folder))
        server.get_models.cache_clear()
        return server
    yield load
    server.get_models.cache_clear()


def test_the_optimiser_says_it_with_the_grades_it_uses(on, hb_alone, hb_twice):
    """optimize_budget and compare_models show each channel's grade as its
    limit, so they carry the label too: in the note the tool must pass on,
    and as a field of its own."""
    server = on(hb_alone)
    opt = server.optimize_budget()["optimizer"]
    assert opt["max_change"]["by_channel"]["tv"]["grade"] == "C"           # a grade is shown
    assert opt["max_change"]["agreement_unchecked"] == ONE_MODEL["en"]
    assert f" {ONE_MODEL['en']}." in opt["limit_note"]
    server = on(hb_twice)
    assert f" {ONE_ENGINE['en']}." in server.optimize_budget(model="hb_fit")["optimizer"]["limit_note"]
    both = server.compare_models()["optimizer"]
    assert both["max_change"]["agreement_unchecked"] == ONE_ENGINE["en"]
    assert f" {ONE_ENGINE['en']}." in both["note"]


def test_the_optimiser_shows_no_label_without_a_grade_or_with_two_engines(on, hb_alone, tmp_path):
    opt = on(hb_alone).optimize_budget(max_change_pct=30)["optimizer"]     # one limit for all: no grade shown
    assert "by_channel" not in opt["max_change"] and "agreement not checked" not in json.dumps(opt)
    two = tmp_path / "two"
    for name in ("hb_fit", "pymc_fit"):
        shutil.copytree(F / name, two / name, ignore=shutil.ignore_patterns("*.nc"))
    shutil.copy2(F / "grades_2026-12-19" / "grades.json", two / "grades.json")      # these two models'
    opt = on(two).optimize_budget(model="hb_fit")["optimizer"]
    assert opt["max_change"]["by_channel"]["tv"]["grade"] == "B"
    assert "agreement not checked" not in json.dumps(opt)


def _pair_with_one_channel_unchecked(channel):
    """hb and PyMC-Marketing agree on every channel but one, which only hb has."""
    checked = {"components": {"agreement": {"level": "B"}}}
    alone = {"components": {"agreement": {"level": None}}}
    channels = ("tv", "olv", "search", "social")
    return {"healthy_models": ["hb_fit", "pymc_fit"], "headline": {c: {"roi_grade": "B"} for c in (*channels, channel)},
            "models": {"hb_fit": {"engine": "rapid-mmm hb (PyMC 6)",
                                  "channels": {**{c: checked for c in channels}, channel: alone}},
                       "pymc_fit": {"engine": "PyMC-Marketing 1.6", "channels": {c: checked for c in channels if c != channel}}}}


def test_the_optimiser_never_names_a_channel_its_answer_doesnt_show():
    """The grades cover crm, which only another model has: this plan doesn't."""
    from rapid_mmm import grade_limits
    from rapid_mmm.results import MMMResults
    r = MMMResults.load(F / "hb_fit")
    lim = grade_limits.from_grades(_pair_with_one_channel_unchecked("crm"), grades.buying_limits(None))
    plan = r.optimize_budget(channel_limits=lim)
    assert "agreement" not in plan["optimizer"]["limit_note"]
    assert "agreement_unchecked" not in plan["optimizer"]["max_change"]
    shown = _pair_with_one_channel_unchecked("tv")
    told = r.optimize_budget(channel_limits=grade_limits.from_grades(shown, grades.buying_limits(None)))
    assert " tv: agreement not checked." in told["optimizer"]["limit_note"]
    assert told["channels"] == plan["channels"]             # the label never moves the plan


@pytest.mark.parametrize("label, french", [
    ("One model: agreement not checked", ONE_MODEL["fr"]),
    ("One engine: agreement not checked", ONE_ENGINE["fr"]),
    ("Models not compared: agreement not checked", "Modèles non comparés\u00a0: accord non vérifié"),
    ("tv: agreement not checked", "Télévision\u00a0: accord non vérifié"),
    ("2 channels: agreement not checked", "2 canaux\u00a0: accord non vérifié")])
def test_the_optimisers_note_is_translated_whole(label, french):
    """The dashboard shows the note in the page's language; a sentence with
    no French would leave all of it in English."""
    from rapid_mmm import i18n
    from rapid_mmm.known_text import known
    note = ("Each channel's spend stays within its grade's limit of its current share of the budget "
            f"(A 30%, B 15%, C 5%, D 0%; max_change_pct to change it). {label}.")
    with i18n.use("fr"):
        said = known(note, {"tv": "Télévision"})
    assert said is not None and " ".join(said.split()).endswith(" ".join(french.split()) + "."), said


REPORT = ("reportlab", "pypdf", "fontTools", "pandas", "pptx")


def _need_report():
    for mod in REPORT:
        if os.environ.get("REQUIRE_REPORT") == "1":
            __import__(mod)
        else:
            pytest.importorskip(mod)


@pytest.mark.parametrize("lang", ["en", "fr"])
def test_every_report_slide_with_a_footer_says_it_in_html_pdf_and_powerpoint(hb_alone, tmp_path, lang):
    _need_report()
    from pptx import Presentation
    from pypdf import PdfReader
    from rapid_mmm.report import build_report, render
    rep = build_report(hb_alone / "report.json", lang=lang)
    out = render(rep, tmp_path, formats=("html", "pdf", "pptx"), stem="r")
    sections = re.findall(r'<section class="slide".*?</section>', out["html"].read_text(encoding="utf-8"), re.S)
    slides = list(Presentation(str(out["pptx"])).slides)
    pdf = PdfReader(str(out["pdf"])).pages
    assert len(sections) == len(slides) == len(pdf) == len(rep.slides)
    said = 0
    for s, sec, sl, pg in zip(rep.slides, sections, slides, pdf):
        if s.dark:                 # the cover and the dividers have no footer, and show no grade
            assert not re.search(r'"(?:chip|grade)": "[ABCD]"', json.dumps(s.data)), s.headline
            continue
        said += 1
        texts = [unescape(t) for t in re.findall(r"<text[^>]*>(.*?)</text>", sec, re.S)]
        assert ONE_MODEL[lang] in texts, s.headline
        assert ONE_MODEL[lang] in [sh.text_frame.text for sh in sl.shapes if sh.has_text_frame], s.headline
        assert " ".join(ONE_MODEL[lang].split()) in " ".join(pg.extract_text().split()), s.headline
    assert said >= len(sections) - 3
    if lang == "en":               # it read "across one models"
        assert "one models" not in unescape(" ".join(sections))


@pytest.mark.parametrize("lang", ["en", "fr"])
def test_the_footers_texts_dont_meet(hb_alone, lang):
    """The label sits between the client line and the note, clear of both."""
    _need_report()
    from rapid_mmm.report import build_report
    from rapid_mmm.report.draw import L, R, frame
    from rapid_mmm.report.layout import text_width
    rep = build_report(hb_alone / "report.json", lang=lang)
    s = next(x for x in rep.slides if not x.dark)
    short, note, label = s.data["footer"]
    for line in (short, "A client with a very long registered name, Incorporated · " + short):
        s.data["footer"] = [line, note, label]
        c, _ = frame(s)
        at = {}
        for prim in c.prims:
            if prim.get("t") == "text" and prim.get("s") in (line, note, label):
                w = text_width(prim["s"], prim["w"], prim["size"])
                x = prim["x"] - {"middle": w / 2, "end": w}.get(prim.get("anchor"), 0)
                at[prim["s"]] = (x, x + w)
        assert set(at) == {line, note, label}
        boxes = sorted(at.values())
        assert boxes[0][0] >= L and boxes[-1][1] <= R - 20
        assert all(a[1] + 8 <= b[0] for a, b in zip(boxes, boxes[1:])), boxes


def test_the_dashboard_says_it_in_the_header_and_with_the_grades(node, hb_alone, tmp_path):
    from rapid_mmm.dashboard import build
    page = build(None, tmp_path, run=hb_alone / "report.json", lang="en", langs=["en", "fr"])
    for lang in ("en", "fr"):
        got = read_page(node, page, query=f"lang={lang}")
        assert ONE_MODEL[lang] in got["subtitle"], got["subtitle"]      # above every tab
        for tab in ("channels", "grades"):
            assert any(" ".join(ONE_MODEL[lang].split()) in " ".join(x.split())
                       for x in got["tabs"][tab]["visible"]), (lang, tab)


def test_two_engines_carry_no_label_on_the_dashboard(node, tmp_path):
    from rapid_mmm.dashboard import build
    got = read_page(node, build(None, tmp_path, run=F / "report_2026-12-19.json"))
    assert "agreement not checked" not in json.dumps(got, ensure_ascii=False)


def test_the_reports_words_for_two_fits_of_one_engine(hb_twice):
    """A client reads why, without "engine" jargon or a claim that only one
    model passed (two did)."""
    from rapid_mmm import i18n
    from rapid_mmm.grades import client_words
    reason = "agreement not assessed: " + grades.SAME_ENGINE
    with i18n.use("en"):
        assert client_words(reason) == ("Every model that passed its checks is the same kind of model, so there was "
                                        "nothing independent to compare it with.")
    with i18n.use("fr"):
        assert "même type" in client_words(reason)
