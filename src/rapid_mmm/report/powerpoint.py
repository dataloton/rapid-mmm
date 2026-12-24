"""PowerPoint (stage 3): every slide drawn from the shared layout with
python-pptx, so the deck holds the HTML's and the PDF's lines, numbers,
colours and footers.

- Shapes are native shapes at the layout's positions.
- Text stays text: each paragraph is one text box, broken into the lines
  the layout measured. Wrapping is off, so PowerPoint can't re-break a
  line where the layout didn't. The headline is the slide's title
  placeholder. The fonts are named, not embedded: install Inter (shipped
  in the report's ``fonts`` folder) for the deck to look like the PDF.
- Charts are native where PowerPoint has the kind (columns, stacked
  columns, bars, lines and scatters, log axes included): the layout's
  chart records carry the series, the plot area is set to the layout's
  box and the axes to its range, and the drawn marks are left out. Axis
  labels, gridlines and value labels stay the layout's text and lines,
  so every number is the slide model's own string. Range rows and
  heatmaps have no native kind and stay shapes.

The module is not called ``pptx.py`` so that it can't be mistaken for
python-pptx's own ``pptx`` package.
"""

from __future__ import annotations

import io
import re
import zipfile
from datetime import datetime
from pathlib import Path

from ..i18n import DEFAULT, formats, t
from .draw import lay_out
from .layout import H, W, text_width
from .model import Report

EMU = 12192000 // W          # 7,620 EMU a slide pixel: 1600 px is 13.333 in, PowerPoint's 16:9 width
PT = 0.6                     # points a slide pixel (960 pt across)
# Each weight as the vendored fonts name their family, and whether PowerPoint bolds it.
FONTS = {"r": ("Inter", False), "sb": ("Inter SemiBold", False), "b": ("Inter", True),
         "xb": ("Inter ExtraBold", False), "db": ("Inter Display", True), "dxb": ("Inter Display ExtraBold", False)}
# Inter's ascent over ascent plus descent (1984 and 494 of 2048): with exact line
# spacing PowerPoint puts this share of the line above the baseline.
ASCENT_SHARE = 1984 / (1984 + 494)
FIXED_TIME = datetime(2000, 1, 1)
_NS_A = "http://schemas.openxmlformats.org/drawingml/2006/main"
_NS_C = "http://schemas.openxmlformats.org/drawingml/2006/chart"


def _emu(v: float) -> int:
    return int(round(v * EMU))


def render_pptx(report: Report, path: str | Path) -> None:
    from pptx import Presentation
    prs = Presentation()
    prs.slide_width, prs.slide_height = _emu(W), _emu(H)
    layout = next(lo for lo in prs.slide_layouts if lo.name == "Title Only")
    cp = prs.core_properties
    with report.language():
        for s in report.slides:
            _slide(prs.slides.add_slide(layout), s, lay_out(s))
        cp.title = t("report.title", client=report.meta["client"])
    if report.lang != DEFAULT:
        # Spell-checked in its own language, or PowerPoint underlines every
        # word. An English deck stays as it was.
        cp.language = report.lang
        for slide in prs.slides:
            for rpr in slide._element.iter(f"{{{_NS_A}}}rPr"):
                rpr.set("lang", formats(report.lang)["proofing"])
    cp.author = cp.last_modified_by = "Rapid MMM"
    cp.created = cp.modified = FIXED_TIME
    cp.revision = 1
    buf = io.BytesIO()
    prs.save(buf)
    Path(path).write_bytes(_invariant(buf.getvalue()))


# ------------------------------------------------------------------ a slide

def _slide(slide, s, prims: list[dict]) -> None:
    title = slide.shapes.title
    if prims and prims[0]["t"] == "rect" and (prims[0]["w"], prims[0]["h"]) == (W, H):
        bg = slide.background.fill
        bg.solid()
        bg.fore_color.rgb = _rgb(prims[0]["fill"])
        prims = prims[1:]
    charts = {p["id"]: p for p in prims if p["t"] == "chart"}
    marks: dict[int, list[int]] = {}
    for i, p in enumerate(prims):
        if "chart" in p:
            marks.setdefault(p["chart"], []).append(i)
    # Where each native chart goes in the drawing order: at its last mark (on top
    # of what was drawn before it), or its first when marks drawn after it go over it.
    at = {(m[0] if charts[k].get("z") == "first" else m[-1]): k for k, m in marks.items() if k in charts}
    titles = [p for p in prims if p["t"] == "text" and p.get("role") == "title"]
    # Drawing items in order: a shape, a text group (one paragraph) or a chart.
    items: list[tuple[str, object]] = []
    i = 0
    while i < len(prims):
        p = prims[i]
        if i in at:
            items.append(("chart", charts[at[i]]))
        if p["t"] == "chart" or "chart" in p or p.get("role") == "title":
            i += 1
            continue
        if p["t"] == "text":
            j = i + 1
            if "p" in p:
                while j < len(prims) and prims[j].get("p") == p["p"] and prims[j]["t"] == "text":
                    j += 1
            items.append(("text", prims[i:j]))
            i = j
            continue
        items.append(("shape", p))
        i += 1
    for kind, it in _text_over_charts(items):
        if kind == "chart":
            _chart(slide, it)
        elif kind == "text":
            _text_box(slide.shapes.add_textbox(0, 0, 0, 0), it)
        else:
            _shape(slide, it)
    if titles:
        _text_box(title, titles)
    else:                                    # a slide that draws no headline has no title
        title._element.getparent().remove(title._element)


def _text_over_charts(items: list[tuple[str, object]]) -> list[tuple[str, object]]:
    """Text never goes under a native chart. A chart is drawn where one of
    its marks was, and its bars are opaque, so a label drawn before that
    point would be hidden: A1's first model lost "Base 84%" and "Media 16%".
    Each text group that meets a chart's frame moves to just after the
    chart, keeping its order. Moving text later only raises it."""
    out = list(items)
    for spec in [it for k, it in items if k == "chart"]:
        x, y, w, h = spec["box"]
        frame = (x, y, x + w, y + h)
        c = next(n for n, (_, it) in enumerate(out) if it is spec)
        under = [n for n in range(c) if out[n][0] == "text" and _meets(_text_frame(out[n][1]), frame)]
        if not under:
            continue
        moved = [out[n] for n in under]
        out = [it for n, it in enumerate(out) if n not in set(under)]
        c = next(n for n, (_, it) in enumerate(out) if it is spec)
        out[c + 1:c + 1] = moved
    return out


def _text_frame(prims: list[dict]) -> tuple[float, float, float, float]:
    left, top, width, height = _geometry(prims)
    return left, top, left + width, top + height


def _meets(a, b) -> bool:
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


# ------------------------------------------------------------------- text

def _lines(prims: list[dict]) -> list[list[dict]]:
    out, key = [], None
    for p in prims:
        k = (p.get("p"), p.get("ln")) if "p" in p else id(p)
        if k != key:
            out.append([])
            key = k
        out[-1].append(p)
    return out


# Room beyond the measured text: a font a little wider than Inter (a
# substitute, or another renderer's measure) must not wrap a line the layout
# already broke. Titles run to the slide's right edge.
ROOM = 1.12


def _geometry(prims: list[dict]) -> tuple[float, float, float, float]:
    """(left, top, width, height) of the text box for one paragraph, in slide pixels."""
    lines = _lines(prims)
    first = lines[0][0]
    anchor = first.get("pa", first["anchor"])
    widths, lefts = [], []
    for ln in lines:
        a = ln[0].get("pa", ln[0]["anchor"])
        if "pa" in ln[0]:
            x0 = ln[0]["x"]
        else:
            w = text_width(ln[0]["s"], ln[0]["w"], ln[0]["size"], ln[0]["ls"])
            x0 = ln[0]["x"] - (w if a == "end" else w / 2 if a == "middle" else 0)
        x1 = max(q["x"] + text_width(q["s"], q["w"], q["size"], q["ls"]) for q in ln) if "pa" in ln[0] \
            else x0 + text_width(ln[0]["s"], ln[0]["w"], ln[0]["size"], ln[0]["ls"])
        lefts.append(x0)
        widths.append(x1 - x0)
    if anchor == "start":
        left = min(lefts)
        width = max(l + w for l, w in zip(lefts, widths)) - left
    else:
        width = max(widths)
    room = width * ROOM
    if anchor == "start":
        if first.get("role") == "title":
            room = max(room, W - left)
    elif anchor == "end":
        left = first.get("px", first["x"]) - room
    else:
        left = first.get("px", first["x"]) - room / 2
    spacing = [ln[0]["size"] * ln[0].get("lh", 1.2) for ln in lines]
    top = lines[0][0]["y"] - spacing[0] * ASCENT_SHARE
    return left, top, max(room, 1), sum(spacing)


def _text_box(shape, prims: list[dict]) -> None:
    from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
    from pptx.util import Pt
    lines = _lines(prims)
    first = lines[0][0]
    anchor = first.get("pa", first["anchor"])
    left, top, width, height = _geometry(prims)
    sizes = [ln[0]["size"] for ln in lines]
    spacing = [ln[0]["size"] * ln[0].get("lh", 1.2) for ln in lines]
    shape.left, shape.top = _emu(left), _emu(top)
    shape.width, shape.height = _emu(width), _emu(height)
    tf = shape.text_frame
    tf.clear()
    tf.word_wrap = False
    tf.auto_size = MSO_AUTO_SIZE.NONE
    tf.vertical_anchor = MSO_ANCHOR.TOP
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    align = {"start": PP_ALIGN.LEFT, "middle": PP_ALIGN.CENTER, "end": PP_ALIGN.RIGHT}[anchor]
    for k, (ln, sz, sp) in enumerate(zip(lines, sizes, spacing)):
        para = tf.paragraphs[0] if k == 0 else tf.add_paragraph()
        para.alignment = align
        para.line_spacing = Pt(sp * PT)
        para.space_before = para.space_after = Pt(0)
        for q in ln:
            r = para.add_run()
            r.text = (" " if q.get("sp") else "") + q["s"]
            name, bold = FONTS[q["w"]]
            f = r.font
            f.name, f.bold, f.italic, f.size = name, bold, False, Pt(q["size"] * PT)
            f.color.rgb = _rgb(q["fill"])
            rpr = r._r.get_or_add_rPr()
            if q["ls"]:
                rpr.set("spc", str(int(round(q["ls"] * q["size"] * PT * 100))))
            _alpha(rpr, q.get("op", 1))


# ----------------------------------------------------------------- shapes

def _rgb(c: str):
    from pptx.dml.color import RGBColor
    return RGBColor.from_string(c.lstrip("#").upper())


def _alpha(el, op: float) -> None:
    """Opacity as an alpha on every solid colour under ``el``."""
    if op is None or op >= 1:
        return
    from lxml import etree
    for clr in el.iter(f"{{{_NS_A}}}srgbClr"):
        for old in clr.findall(f"{{{_NS_A}}}alpha"):
            clr.remove(old)
        etree.SubElement(clr, f"{{{_NS_A}}}alpha").set("val", str(int(round(op * 100000))))


def _no_style(shape) -> None:
    """Drop the theme style python-pptx gives new shapes (its effect can be a shadow)."""
    st = shape._element.find("{http://schemas.openxmlformats.org/presentationml/2006/main}style")
    if st is not None:
        shape._element.remove(st)


def _ln(line, colour, sw, dash=None, op=1.0, cap=None) -> None:
    from lxml import etree
    if not colour:
        line.fill.background()
        return
    line.fill.solid()
    line.fill.fore_color.rgb = _rgb(colour)
    line.width = _emu(sw)
    ln = line._get_or_add_ln()
    _alpha(ln, op)
    if dash:
        cd = etree.SubElement(ln, f"{{{_NS_A}}}custDash")
        for d, gap in zip(dash[::2], dash[1::2] or dash[:1]):
            ds = etree.SubElement(cd, f"{{{_NS_A}}}ds")
            ds.set("d", str(int(round(d / sw * 100000))))
            ds.set("sp", str(int(round(gap / sw * 100000))))
        # custDash goes after the fill and before joins and line ends
        fill = ln.find(f"{{{_NS_A}}}solidFill")
        ln.remove(cd)
        fill.addnext(cd)
    if cap == "round":
        ln.set("cap", "rnd")


def _fill(shape_fill, colour, op=1.0) -> None:
    if colour:
        shape_fill.solid()
        shape_fill.fore_color.rgb = _rgb(colour)
        _alpha(shape_fill._xPr, op)
    else:
        shape_fill.background()


def _shape(slide, p: dict) -> None:
    from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
    t = p["t"]
    if t == "rect":
        if p["w"] < 0 or p["h"] < 0:
            return
        kind = MSO_SHAPE.ROUNDED_RECTANGLE if p["r"] and min(p["w"], p["h"]) > 0 else MSO_SHAPE.RECTANGLE
        sh = slide.shapes.add_shape(kind, _emu(p["x"]), _emu(p["y"]), _emu(p["w"]), _emu(p["h"]))
        if kind == MSO_SHAPE.ROUNDED_RECTANGLE:
            sh.adjustments[0] = min(p["r"] / min(p["w"], p["h"]), 0.5)
    elif t == "circle":
        r = p["r"]
        sh = slide.shapes.add_shape(MSO_SHAPE.OVAL, _emu(p["cx"] - r), _emu(p["cy"] - r), _emu(2 * r), _emu(2 * r))
    elif t == "line":
        sh = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, _emu(p["x1"]), _emu(p["y1"]),
                                        _emu(p["x2"]), _emu(p["y2"]))
        _no_style(sh)
        _ln(sh.line, p["stroke"], p["sw"], p.get("dash"), p.get("op", 1), p.get("cap"))
        return
    elif t == "path":
        sh = _path(slide, p)
    else:
        return
    _no_style(sh)
    sh.shadow.inherit = False
    _fill(sh.fill, p.get("fill"), p.get("op", 1))
    _ln(sh.line, p.get("stroke"), p.get("sw", 1), p.get("dash"), p.get("op", 1))
    sh.text_frame.text = ""


def _path(slide, p: dict):
    """A freeform from M/L/C/Z commands: a rectangle whose geometry is replaced."""
    from lxml import etree
    from pptx.enum.shapes import MSO_SHAPE
    xs = [v for c in p["d"] for v in c[1::2]]
    ys = [v for c in p["d"] for v in c[2::2]]
    x0, y0 = min(xs), min(ys)
    w, h = max(max(xs) - x0, 1e-3), max(max(ys) - y0, 1e-3)
    sh = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, _emu(x0), _emu(y0), _emu(w), _emu(h))
    sppr = sh._element.spPr
    prst = sppr.find(f"{{{_NS_A}}}prstGeom")
    geom = etree.Element(f"{{{_NS_A}}}custGeom")
    for tag in ("avLst", "gdLst", "ahLst", "cxnLst"):
        etree.SubElement(geom, f"{{{_NS_A}}}{tag}")
    etree.SubElement(geom, f"{{{_NS_A}}}rect", l="0", t="0", r="r", b="b")
    pl = etree.SubElement(geom, f"{{{_NS_A}}}pathLst")
    path = etree.SubElement(pl, f"{{{_NS_A}}}path", w=str(_emu(w)), h=str(_emu(h)))
    if not p.get("fill"):
        path.set("fill", "none")

    def pt(parent, x, y):
        etree.SubElement(parent, f"{{{_NS_A}}}pt", x=str(_emu(x - x0)), y=str(_emu(y - y0)))
    for c in p["d"]:
        if c[0] == "M":
            pt(etree.SubElement(path, f"{{{_NS_A}}}moveTo"), c[1], c[2])
        elif c[0] == "L":
            pt(etree.SubElement(path, f"{{{_NS_A}}}lnTo"), c[1], c[2])
        elif c[0] == "C":
            cb = etree.SubElement(path, f"{{{_NS_A}}}cubicBezTo")
            for k in (1, 3, 5):
                pt(cb, c[k], c[k + 1])
        elif c[0] == "Z":
            etree.SubElement(path, f"{{{_NS_A}}}close")
    prst.addprevious(geom)
    sppr.remove(prst)
    return sh


# ----------------------------------------------------------------- charts

def _chart(slide, spec: dict) -> None:
    from pptx.chart.data import CategoryChartData, XyChartData
    from pptx.enum.chart import XL_CHART_TYPE, XL_MARKER_STYLE
    kind = spec["kind"]
    x, y, w, h = spec["box"]
    if w <= 0 or h <= 0 or not spec["series"]:
        return
    if kind in ("column", "bar"):
        cd = CategoryChartData()
        cd.categories = [str(c) for c in spec["cats"]]
        for se in spec["series"]:
            cd.add_series(se["name"] or " ", [float(v) for v in se["values"]])
        if kind == "bar":
            ct = XL_CHART_TYPE.BAR_CLUSTERED
        else:
            ct = XL_CHART_TYPE.COLUMN_STACKED if spec.get("stacked") else XL_CHART_TYPE.COLUMN_CLUSTERED
    else:
        cd = XyChartData()
        for se in spec["series"]:
            s_ = cd.add_series(se["name"] or " ")
            for a, b in zip(se["x"], se["y"]):
                s_.add_data_point(float(a), float(b))
        markers = any(se.get("markers") for se in spec["series"])
        ct = XL_CHART_TYPE.XY_SCATTER if markers else XL_CHART_TYPE.XY_SCATTER_LINES_NO_MARKERS
    gf = slide.shapes.add_chart(ct, _emu(x), _emu(y), _emu(w), _emu(h), cd)
    gf.name = f"Chart ({kind})"
    chart = gf.chart
    chart.has_legend = False
    chart.has_title = False
    plot = chart.plots[0]
    if kind in ("column", "bar"):
        plot.gap_width = int(max(0, min(500, round(spec.get("gap", 150)))))
        plot.overlap = 100 if spec.get("stacked") else int(max(-100, min(100, round(spec.get("overlap", 0)))))
        plot.vary_by_categories = False
        va, ca = chart.value_axis, chart.category_axis
        va.minimum_scale, va.maximum_scale = spec["ymin"], spec["ymax"]
        if kind == "bar":
            ca.reverse_order = True          # the first row at the top, as drawn
        for se, ser in zip(spec["series"], plot.series):
            ser.invert_if_negative = False
            _series_fill(ser.format, se.get("colour"), 1.0)
            if spec.get("border"):
                _ln(ser.format.line, spec["border"], 1)
            else:
                ser.format.line.fill.background()
            for k, col in enumerate(se.get("colours") or []):
                pt = ser.points[k]
                _series_fill(pt.format, col, (se.get("opacities") or [1.0] * (k + 1))[k])
                if spec.get("border"):
                    _ln(pt.format.line, spec["border"], 1)
                else:
                    pt.format.line.fill.background()
    else:
        xa, ya = chart.category_axis, chart.value_axis
        xa.minimum_scale, xa.maximum_scale = spec["xmin"], spec["xmax"]
        ya.minimum_scale, ya.maximum_scale = spec["ymin"], spec["ymax"]
        if spec.get("xlog"):
            _log(xa)
        if spec.get("ylog"):
            _log(ya)
        for se, ser in zip(spec["series"], plot.series):
            ser.smooth = False
            if se.get("markers"):
                ser.format.line.fill.background()
                for k, m in enumerate(se["markers"]):
                    mk = ser.points[k].marker
                    mk.style = XL_MARKER_STYLE.CIRCLE
                    mk.size = int(max(2, min(72, round(2 * m["r"] * PT))))
                    _series_fill(mk.format, m["fill"], m.get("op", 1.0))
                    _ln(mk.format.line, m.get("line", m["fill"]), m.get("sw", 1), m.get("dash"))
            else:
                ser.marker.style = XL_MARKER_STYLE.NONE
                _ln(ser.format.line, se["colour"], se.get("sw", 2), op=se.get("op", 1.0), cap="round")
    for ax in (chart.category_axis, chart.value_axis):
        ax.has_major_gridlines = ax.has_minor_gridlines = False
        ax.visible = False
    _bare(chart)


def _series_fill(fmt, colour, op) -> None:
    if colour:
        fmt.fill.solid()
        fmt.fill.fore_color.rgb = _rgb(colour)
        _alpha(fmt.fill._xPr, op)
    else:
        fmt.fill.background()


def _log(axis) -> None:
    from lxml import etree
    sc = axis._element.find(f"{{{_NS_C}}}scaling")
    lb = etree.Element(f"{{{_NS_C}}}logBase")
    lb.set("val", "10")
    sc.insert(0, lb)


def _bare(chart) -> None:
    """The plot area fills the chart's frame (the layout's box) and nothing
    behind it is painted, so the slide's gridlines and labels show through."""
    from lxml import etree
    cs = chart._chartSpace
    pa = cs.find(f"{{{_NS_C}}}chart/{{{_NS_C}}}plotArea")
    for old in pa.findall(f"{{{_NS_C}}}layout"):
        pa.remove(old)
    lay = etree.Element(f"{{{_NS_C}}}layout")
    ml = etree.SubElement(lay, f"{{{_NS_C}}}manualLayout")
    for tag, val in (("layoutTarget", "inner"), ("xMode", "edge"), ("yMode", "edge"),
                     ("x", "0"), ("y", "0"), ("w", "1"), ("h", "1")):
        etree.SubElement(ml, f"{{{_NS_C}}}{tag}").set("val", val)
    pa.insert(0, lay)

    def no_paint():
        sp = etree.Element(f"{{{_NS_C}}}spPr")
        etree.SubElement(sp, f"{{{_NS_A}}}noFill")
        etree.SubElement(etree.SubElement(sp, f"{{{_NS_A}}}ln"), f"{{{_NS_A}}}noFill")
        return sp
    for old in pa.findall(f"{{{_NS_C}}}spPr"):
        pa.remove(old)
    ext = pa.find(f"{{{_NS_C}}}extLst")
    (ext.addprevious if ext is not None else pa.append)(no_paint())
    for old in cs.findall(f"{{{_NS_C}}}spPr"):
        cs.remove(old)
    cs.find(f"{{{_NS_C}}}chart").addnext(no_paint())
    rc = cs.find(f"{{{_NS_C}}}roundedCorners")
    if rc is None:
        rc = etree.Element(f"{{{_NS_C}}}roundedCorners")
        cs.insert(0, rc)
    rc.set("val", "0")


# ------------------------------------------------------------ same bytes

_DATES = re.compile(rb"(<dcterms:(?:created|modified)[^>]*>)[^<]*(</dcterms:)")


def _rezip(data: bytes, fix=None) -> bytes:
    src = zipfile.ZipFile(io.BytesIO(data))
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as dst:
        for info in src.infolist():
            blob = src.read(info.filename)
            if fix:
                blob = fix(info.filename, blob)
            zi = zipfile.ZipInfo(info.filename, date_time=(1980, 1, 1, 0, 0, 0))
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = 0o600 << 16
            dst.writestr(zi, blob)
    return out.getvalue()


def _invariant(data: bytes) -> bytes:
    """The same deck gives the same bytes: fixed zip times, and the dates the
    embedded chart workbooks stamp themselves with fixed too."""
    def fix(name, blob):
        if name.endswith(".xlsx"):
            return _rezip(blob, lambda n, b: _DATES.sub(rb"\g<1>2000-01-01T00:00:00Z\g<2>", b)
                          if n.endswith("core.xml") else b)
        return blob
    return _rezip(data, fix)
