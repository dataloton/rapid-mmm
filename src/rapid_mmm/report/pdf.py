"""PDF: every slide drawn from the shared layout with reportlab, one
1600 x 900 page each, Inter embedded. ``invariant`` keeps the file the same
from run to run (no creation date or random document id)."""

from __future__ import annotations

from pathlib import Path

from ..i18n import DEFAULT, t
from .draw import lay_out
from .html import start_x
from .layout import H, W, _register, font_name
from .model import Report


def _col(c):
    from reportlab.lib.colors import HexColor
    return HexColor(c)


def render_pdf(report: Report, path: str | Path) -> None:
    from reportlab.pdfgen import canvas
    _register()
    with report.language():
        # The document's language only when it isn't English: an English
        # report's file stays as it was.
        cv = canvas.Canvas(str(path), pagesize=(W, H), invariant=1, pageCompression=1,
                           lang=None if report.lang == DEFAULT else report.lang)
        cv.setTitle(t("report.title", client=report.meta["client"]))
        cv.setAuthor("Rapid MMM")
        for s in report.slides:
            for p in lay_out(s):
                if p["t"] != "chart":    # a native chart's record, for the PowerPoint only
                    _draw(cv, p)
            cv.showPage()
        cv.save()


def _paint(cv, p):
    fill = bool(p.get("fill"))
    stroke = bool(p.get("stroke"))
    if fill:
        cv.setFillColor(_col(p["fill"]))
        cv.setFillAlpha(p.get("op", 1))
    if stroke:
        cv.setStrokeColor(_col(p["stroke"]))
        cv.setStrokeAlpha(p.get("op", 1))
        cv.setLineWidth(p.get("sw", 1))
        cv.setDash(p["dash"] if p.get("dash") else [])
    return fill, stroke


def _draw(cv, p):
    t = p["t"]
    cv.saveState()
    try:
        if t == "rect":
            fill, stroke = _paint(cv, p)
            if p["r"]:
                cv.roundRect(p["x"], H - p["y"] - p["h"], p["w"], p["h"], p["r"], stroke=stroke, fill=fill)
            else:
                cv.rect(p["x"], H - p["y"] - p["h"], p["w"], p["h"], stroke=stroke, fill=fill)
        elif t == "line":
            _paint(cv, dict(p, fill=None))
            cv.setLineCap(1 if p["cap"] == "round" else 0)
            cv.line(p["x1"], H - p["y1"], p["x2"], H - p["y2"])
        elif t == "circle":
            fill, stroke = _paint(cv, p)
            cv.circle(p["cx"], H - p["cy"], p["r"], stroke=stroke, fill=fill)
        elif t == "path":
            fill, stroke = _paint(cv, p)
            path = cv.beginPath()
            for c in p["d"]:
                if c[0] == "M":
                    path.moveTo(c[1], H - c[2])
                elif c[0] == "L":
                    path.lineTo(c[1], H - c[2])
                elif c[0] == "C":
                    path.curveTo(c[1], H - c[2], c[3], H - c[4], c[5], H - c[6])
                elif c[0] == "Z":
                    path.close()
            cv.drawPath(path, stroke=stroke, fill=fill)
        elif t == "text":
            cv.setFillColor(_col(p["fill"]))
            cv.setFillAlpha(p.get("op", 1))
            tx = cv.beginText()
            tx.setFont(font_name(p["w"]), p["size"])
            tx.setCharSpace(p["ls"] * p["size"])
            tx.setTextOrigin(start_x(p), H - p["y"])
            tx.textOut(p["s"])
            cv.drawText(tx)
    finally:
        cv.restoreState()
