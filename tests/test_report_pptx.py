"""The client report as PowerPoint (stage 3): the deck is drawn from the
same slide model and the same laid-out page as the HTML and the PDF, so it
must hold the same slides, titles, numbers, colours and footers.

Needs the ``report`` extra (python-pptx with it). CI installs it and sets
REQUIRE_REPORT=1, so these tests can't skip there.
"""

from __future__ import annotations

import json
import os
import re
from collections import Counter
from html import unescape
from pathlib import Path

import pytest

REQUIRED = os.environ.get("REQUIRE_REPORT") == "1"
for _mod in ("reportlab", "pypdf", "fontTools", "pandas", "pptx"):
    if REQUIRED:
        __import__(_mod)
    else:
        pytest.importorskip(_mod)

from pptx import Presentation  # noqa: E402
from pptx.util import Emu  # noqa: E402

from rapid_mmm.report import build_report, render  # noqa: E402
from rapid_mmm.report.rules import GRADE_COLOUR  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
RUNS = {"business_f": "data/business_f/report_2026-12-19.json",
        "business_c": "data/business_c/report_2026-12-14.json"}
# The same pattern test_report.py uses to compare the HTML with the PDF.
NUM = re.compile(r"[-−+]?\$?\d[\d,]*(?:\.\d+)?(?:[–-]\d[\d,]*(?:\.\d+)?)?(?:%|M|k|×|x)?")
DEMO = "Demonstration on synthetic data"
# Chart kinds PowerPoint draws natively; range rows and heatmaps stay shapes.
NATIVE = {"column", "line", "waterfall", "stacked_column_100", "bubble_log_y", "dot_log_x", "line_xy", "bar"}


@pytest.fixture(scope="module", params=list(RUNS))
def deck(request, tmp_path_factory):
    out = tmp_path_factory.mktemp(request.param)
    written = render(build_report(ROOT / RUNS[request.param]), out, formats=("html", "pptx"), stem="r")
    html = written["html"].read_text(encoding="utf-8")
    sections = re.findall(r'<section class="slide".*?</section>', html, re.S)
    model = json.loads(written["json"].read_text(encoding="utf-8"))
    return {"name": request.param, "path": written["pptx"], "prs": Presentation(str(written["pptx"])),
            "html": sections, "model": model}


def _html_texts(section: str) -> list[str]:
    return [unescape(t) for t in re.findall(r"<text[^>]*>(.*?)</text>", section, re.S)]


def _runs(slide) -> list[str]:
    out = []
    for sh in slide.shapes:
        if sh.has_text_frame:
            out += [r.text for p in sh.text_frame.paragraphs for r in p.runs]
    return out


def _title(slide) -> str:
    sh = slide.shapes.title
    assert sh is not None, "every slide has a title placeholder"
    return " ".join(p.text.strip() for p in sh.text_frame.paragraphs if p.text.strip())


def test_the_file_opens_as_a_16_by_9_deck(deck):
    prs = Presentation(str(deck["path"]))
    assert (prs.slide_width, prs.slide_height) == (Emu(12192000), Emu(6858000))
    assert len(prs.slides) > 40


def test_slide_count_and_titles_match_the_slide_model(deck):
    slides = deck["model"]["slides"]
    assert len(deck["prs"].slides) == len(slides) == len(deck["html"])
    for i, (sl, s) in enumerate(zip(deck["prs"].slides, slides), 1):
        assert _title(sl) == " ".join(s["headline"].split()), (deck["name"], i, s["kicker"])


def test_every_number_in_the_deck_is_in_the_html(deck):
    """Slide by slide, the numbers in the deck's text are the HTML's, as many
    times each: the deck draws the same lines of the same laid-out page."""
    total = 0
    for i, (sl, sec) in enumerate(zip(deck["prs"].slides, deck["html"]), 1):
        p = Counter(m for t in _runs(sl) for m in NUM.findall(t))
        h = Counter(m for t in _html_texts(sec) for m in NUM.findall(t))
        assert p == h, (deck["name"], i, p - h, h - p)
        total += sum(p.values())
    assert total > 300


def test_the_number_check_can_fail(deck):
    sl, sec = deck["prs"].slides[2], deck["html"][2]
    runs = _runs(sl)
    k = next(i for i, t in enumerate(runs) if NUM.search(t))
    runs[k] = NUM.sub("987654", runs[k], count=1)
    assert Counter(m for t in runs for m in NUM.findall(t)) != \
        Counter(m for t in _html_texts(sec) for m in NUM.findall(t))


def test_the_footers_are_the_htmls(deck):
    """"Demonstration on synthetic data" wherever the HTML has it, and every
    slide's page number."""
    demo = 0
    for i, (sl, sec) in enumerate(zip(deck["prs"].slides, deck["html"]), 1):
        text = " ".join(_runs(sl))
        assert (DEMO in text) == (DEMO in " ".join(_html_texts(sec))), (deck["name"], i)
        demo += DEMO in text
    assert demo >= len(deck["html"]) - 3       # the dark slides (cover, divider) have no footer


def _hex(fill) -> str | None:
    try:
        if fill.type == 1:                        # MSO_FILL.SOLID
            return "#" + str(fill.fore_color.rgb).upper()
    except (AttributeError, TypeError):
        pass
    return None


def _deck_colours(slide) -> set[str]:
    out = {_hex(slide.background.fill)} - {None}
    for sh in slide.shapes:
        if sh.has_chart:
            xml = sh.chart._chartSpace.xml
            out |= {"#" + c.upper() for c in re.findall(r'<a:srgbClr val="([0-9A-Fa-f]{6})"', xml)}
        elif hasattr(sh, "fill"):
            c = _hex(sh.fill)
            if c:
                out.add(c)
    return out


def test_fill_colours_and_grade_colours_are_the_htmls(deck):
    """Every colour the HTML fills a shape with is in the deck (as a shape
    or in a native chart), the grade chips' among them."""
    grade_colours = {c.upper() for c in GRADE_COLOUR.values()}
    seen_grades = set()
    for i, (sl, sec) in enumerate(zip(deck["prs"].slides, deck["html"]), 1):
        html = {c.upper() for c in re.findall(r'<(?:rect|circle|path)[^>]* fill="(#[0-9A-Fa-f]{6})"', sec)}
        missing = html - _deck_colours(sl)
        assert not missing, (deck["name"], i, missing)
        seen_grades |= html & grade_colours
    assert len(seen_grades) >= 3, seen_grades


def test_charts_are_native_where_powerpoint_has_them(deck):
    native = 0
    for i, (sl, s) in enumerate(zip(deck["prs"].slides, deck["model"]["slides"]), 1):
        kinds = {s["data"].get("chart")} | {p.get("chart") for p in s["data"].get("panels", []) or []
                                            if isinstance(p, dict)}
        charts = [sh for sh in sl.shapes if sh.has_chart]
        if kinds & NATIVE:
            assert charts, (deck["name"], i, s["kicker"], kinds)
        for sh in charts:
            assert all(len(list(se.values)) for pl in sh.chart.plots for se in pl.series), (deck["name"], i)
        native += len(charts)
    assert native >= 15


def _measured(shape) -> float:
    """The widest line of a text box, in slide pixels, measured as the layout
    measures it (Inter's own metrics)."""
    from rapid_mmm.report.layout import text_width
    from rapid_mmm.report.powerpoint import FONTS, PT
    weight = {v: k for k, v in FONTS.items()}
    widest = 0.0
    for p in shape.text_frame.paragraphs:
        w = 0.0
        for r in p.runs:
            size = r.font.size.pt / PT
            ls = int(r._r.rPr.get("spc", "0")) / 100 / PT / size
            w += text_width(r.text, weight[(r.font.name, bool(r.font.bold))], size, ls)
        widest = max(widest, w)
    return widest


def test_no_title_is_narrower_than_its_text(deck):
    """Reviewer, 2026-12-23: in LibreOffice both covers' titles wrapped
    ("put / it." over the subtitle), as wide as Inter measures them and no
    wider. A title's lines are already broken: wrapping stays off, and its
    box runs to the slide's right edge, so a slightly wider font can't wrap it."""
    from rapid_mmm.report.layout import W
    for i, sl in enumerate(deck["prs"].slides, 1):
        t = sl.shapes.title
        assert t.text_frame.word_wrap is False, (deck["name"], i)
        assert t.width / 7620 >= _measured(t), (deck["name"], i)
        assert (t.left + t.width) / 7620 >= W - 1, (deck["name"], i, "the title box stops short of the edge")
        for sh in sl.shapes:
            if sh.has_text_frame and sh.text_frame.text.strip():
                assert sh.width / 7620 >= _measured(sh) * 1.1 - 0.5, (deck["name"], i, sh.text_frame.text[:40])


def _box(sh):
    return sh.left, sh.top, sh.left + sh.width, sh.top + sh.height


def _meets(a, b) -> bool:
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def test_no_text_is_under_a_chart(deck):
    """Reviewer, 2026-12-23: slide A1's Hierarchical Bayesian bar lost its
    "Base 84%" and "Media 16%": the native chart went in where its last bar
    was drawn, over labels drawn before that. Text that meets a chart's
    frame comes after it in the drawing order."""
    for i, sl in enumerate(deck["prs"].slides, 1):
        shapes = list(sl.shapes)
        for k, ch in enumerate(shapes):
            if ch.has_chart:
                under = [sh.text_frame.text for sh in shapes[:k] if sh.has_text_frame and sh.text_frame.text.strip()
                         and _meets(_box(sh), _box(ch))]
                assert not under, (deck["name"], i, under)


def test_each_stacked_bars_labels_are_the_htmls(deck):
    """A1's bars: each model's base and media labels, as in the HTML, above its chart."""
    (k, s), = [(k, s) for k, s in enumerate(deck["model"]["slides"]) if s["kind"] == "breakdown"]
    sl = deck["prs"].slides[k]
    shapes = list(sl.shapes)
    chart = next(n for n, sh in enumerate(shapes) if sh.has_chart)
    after = Counter(sh.text_frame.text for sh in shapes[chart + 1:] if sh.has_text_frame)
    html = Counter(_html_texts(deck["html"][k]))
    for m in s["data"]["models"]:
        for lab in (m["base_text"], m["media_text"]):
            assert after[lab] == html[lab] >= 1, (deck["name"], m["name"], lab)


def test_the_deck_is_the_same_bytes_every_time(tmp_path):
    """No build time in the deck or in its charts' workbooks, as the PDF."""
    rep = build_report(ROOT / RUNS["business_f"])
    a = render(rep, tmp_path / "a", formats=("pptx",), stem="r")["pptx"]
    b = render(rep, tmp_path / "b", formats=("pptx",), stem="r")["pptx"]
    assert a.read_bytes() == b.read_bytes()


def test_a_french_deck_is_the_french_page(tmp_path):
    """The deck's text is the French HTML's, its title and its charts' series
    names are French, and PowerPoint checks its spelling as French."""
    rep = build_report(ROOT / RUNS["business_c"], lang="fr")
    written = render(rep, tmp_path, formats=("html", "pptx"), stem="r")
    prs = Presentation(str(written["pptx"]))
    sections = re.findall(r'<section class="slide".*?</section>', written["html"].read_text(encoding="utf-8"), re.S)
    assert len(prs.slides) == len(sections) > 40
    names = set()
    for i, (sl, sec) in enumerate(zip(prs.slides, sections), 1):
        assert Counter(" ".join(_runs(sl)).split()) == Counter(" ".join(_html_texts(sec)).split()), i
        langs = re.findall(r'<a:rPr[^>]*?\blang="([^"]*)"', sl._element.xml if hasattr(sl._element, "xml") else "")
        assert set(langs) == {"fr-FR"}, i
        names |= {s.name for sh in sl.shapes if sh.has_chart for p in sh.chart.plots for s in p.series}
    assert prs.core_properties.language == "fr"
    assert "Marketing mix results" not in prs.core_properties.title
    assert {"médias", "modèles", "canaux"} <= names and not {"media", "models", "channels", "step"} & names


def test_the_font_names_are_the_vendored_fonts():
    """PowerPoint finds a font by its family name: each weight names the
    family its file declares, bold only where the file's style is Bold."""
    from fontTools.ttLib import TTFont

    from rapid_mmm.report.layout import FONT_DIR, FONT_FILES
    from rapid_mmm.report.powerpoint import ASCENT_SHARE, FONTS
    for w, f in FONT_FILES.items():
        names = TTFont(str(FONT_DIR / f))["name"]
        assert FONTS[w] == (names.getDebugName(1), names.getDebugName(2) == "Bold"), w
    hhea = TTFont(str(FONT_DIR / FONT_FILES["r"]))["hhea"]
    assert ASCENT_SHARE == hhea.ascent / (hhea.ascent - hhea.descent)


def test_the_command_offers_the_renderers_formats():
    from rapid_mmm import report
    from rapid_mmm.cli import wrappers
    assert wrappers.REPORT_FORMATS == report.FORMATS == ("html", "pdf", "pptx")
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert re.search(r'^report = \[.*"python-pptx>=1\.0"', text, re.M), "python-pptx belongs to the report extra"


def test_text_stays_editable(deck):
    """Text is text: every word of the HTML is in a text frame, none in a picture."""
    for i, (sl, sec) in enumerate(zip(deck["prs"].slides, deck["html"]), 1):
        assert not [sh for sh in sl.shapes if sh.shape_type == 13], (deck["name"], i)   # MSO_SHAPE_TYPE.PICTURE
        words = Counter(w for t in _html_texts(sec) for w in t.split())
        mine = Counter(w for t in _runs(sl) for w in t.split())
        assert words == mine, (deck["name"], i, words - mine, mine - words)
