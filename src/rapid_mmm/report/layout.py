"""Shapes and text placed on a 1600 x 900 slide, shared by every renderer.

Text is measured with the vendored Inter fonts (reportlab's metrics) and
broken into lines here, so the HTML and the PDF draw the same lines at the
same places and can't disagree on what a slide says.
"""

from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path

W, H = 1600, 900
FONT_DIR = Path(__file__).parent / "fonts"
FONT_FILES = {"r": "Inter-Regular.ttf", "sb": "Inter-SemiBold.ttf", "b": "Inter-Bold.ttf",
              "xb": "Inter-ExtraBold.ttf", "db": "InterDisplay-Bold.ttf", "dxb": "InterDisplay-ExtraBold.ttf"}
_registered = False


def font_name(w: str) -> str:
    return f"Inter-{w}"


def _register():
    global _registered
    if _registered:
        return
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    for w, f in FONT_FILES.items():
        pdfmetrics.registerFont(TTFont(font_name(w), str(FONT_DIR / f)))
    _registered = True


def text_width(s: str, w: str, size: float, ls: float = 0.0) -> float:
    _register()
    from reportlab.pdfbase.pdfmetrics import stringWidth
    return stringWidth(s, font_name(w), size) + ls * size * len(s)


class Canvas:
    """Collects primitives (dicts) in slide pixels, origin top left.

    Two kinds of note ride on the primitives for the PowerPoint, and the HTML
    and PDF ignore them: text from one paragraph shares ``p`` (with its line
    ``ln``, anchor ``pa`` and x ``px``) so it becomes one text box, and the
    marks of a chart carry ``chart`` (the id of a ``{"t": "chart"}`` record
    that holds the series) so a native chart replaces them."""

    def __init__(self, dark: bool = False):
        self.prims: list[dict] = []
        self.dark = dark
        self._chart: int | None = None
        self._para = 0
        self._charts = 0

    def _add(self, prim: dict) -> None:
        if self._chart is not None:
            prim["chart"] = self._chart
        self.prims.append(prim)

    # ---- native charts (PowerPoint)
    def chart(self, kind: str, box, **spec) -> int:
        """Record a chart for the PowerPoint: ``box`` (x, y, w, h) is its plot
        area in slide pixels, ``spec`` its axes and series. Returns the id
        that ``marks`` tags the drawn marks with. Draws nothing."""
        self._charts += 1
        self.prims.append({"t": "chart", "id": self._charts, "kind": kind, "box": list(box), **spec})
        return self._charts

    @contextmanager
    def marks(self, chart_id: int | None):
        """Primitives drawn inside are the chart's marks: the HTML and PDF
        draw them, the PowerPoint draws the native chart instead. With no
        chart (None) they are ordinary shapes everywhere."""
        prev, self._chart = self._chart, chart_id
        try:
            yield
        finally:
            self._chart = prev

    # ---- shapes
    def rect(self, x, y, w, h, fill=None, stroke=None, sw=1.0, r=0.0, dash=None, opacity=1.0):
        self._add({"t": "rect", "x": x, "y": y, "w": w, "h": h, "fill": fill, "stroke": stroke,
                   "sw": sw, "r": r, "dash": dash, "op": opacity})

    def line(self, x1, y1, x2, y2, stroke="#E2E8F0", sw=1.0, dash=None, opacity=1.0, cap="butt"):
        self._add({"t": "line", "x1": x1, "y1": y1, "x2": x2, "y2": y2, "stroke": stroke, "sw": sw,
                   "dash": dash, "op": opacity, "cap": cap})

    def circle(self, cx, cy, r, fill=None, stroke=None, sw=1.0, dash=None, opacity=1.0):
        self._add({"t": "circle", "cx": cx, "cy": cy, "r": r, "fill": fill, "stroke": stroke,
                   "sw": sw, "dash": dash, "op": opacity})

    def path(self, cmds, fill=None, stroke=None, sw=1.0, opacity=1.0, dash=None):
        """cmds: ("M", x, y), ("L", x, y), ("C", x1, y1, x2, y2, x, y), ("Z",)."""
        self._add({"t": "path", "d": [list(c) for c in cmds], "fill": fill, "stroke": stroke,
                   "sw": sw, "op": opacity, "dash": dash})

    def polyline(self, pts, stroke, sw=2.0, opacity=1.0, dash=None):
        if pts:
            self.path([("M", *pts[0])] + [("L", *p) for p in pts[1:]], stroke=stroke, sw=sw,
                      opacity=opacity, dash=dash)

    # ---- text
    def text(self, x, y, s, size, w="r", fill="#0F172A", anchor="start", ls=0.0, opacity=1.0, role=None,
             _para=None):
        """One line; ``y`` is the baseline; ``ls`` letter spacing in em;
        ``role="title"`` marks the slide's title (the PowerPoint's title
        placeholder)."""
        if s == "":
            return
        prim = {"t": "text", "x": x, "y": y, "s": s, "size": size, "w": w, "fill": fill,
                "anchor": anchor, "ls": ls, "op": opacity}
        if role:
            prim["role"] = role
        if _para:
            prim.update(_para)
        self._add(prim)

    def runs(self, x, top, width, runs, size, lh=1.35, anchor="start", ls=0.0, role=None) -> float:
        """Wrapped text made of styled runs [(text, weight, fill), ...];
        returns the bottom of the last line."""
        import re
        words, cur, pending = [], None, False   # word: {"segs": [[text, w, fill]], "sp": bool}
        for text, w, fill in runs:
            for tok in re.split(r"( +)", text):
                if tok == "":
                    continue
                if tok.startswith(" "):
                    if cur:
                        words.append(cur)
                        cur = None
                    pending = True
                    continue
                if cur is None:
                    cur = {"segs": [], "sp": pending}
                    pending = False
                cur["segs"].append([tok, w, fill])
        if cur:
            words.append(cur)
        lines, line, line_w = [], [], 0.0
        for wd in words:
            ww = sum(text_width(t, w, size, ls) for t, w, _ in wd["segs"])
            spw = text_width(" ", wd["segs"][0][1], size, ls) if (line and wd["sp"]) else 0.0
            if line and line_w + spw + ww > width:
                lines.append(line)
                line, line_w, spw = [], 0.0, 0.0
            line.append(wd)
            line_w += spw + ww
        if line:
            lines.append(line)
        y = top
        self._para += 1
        for k_ln, ln in enumerate(lines):
            note = {"p": self._para, "ln": k_ln, "pa": anchor, "px": x, "lh": lh}
            # merge neighbouring words of one style into one text item
            items = []
            for k, wd in enumerate(ln):
                for i, (t, w, fill) in enumerate(wd["segs"]):
                    pre = " " if (i == 0 and k > 0 and wd["sp"]) else ""
                    if items and items[-1][1] == w and items[-1][2] == fill:
                        items[-1][0] += pre + t
                    else:
                        items.append([pre + t, w, fill])
            total = sum(text_width(t, w, size, ls) for t, w, _ in items)
            base = y + size * (lh - 1) / 2 + size * 0.8
            xx = x - total if anchor == "end" else x - total / 2 if anchor == "middle" else x
            for t, w, fill in items:
                lead = len(t) - len(t.lstrip(" "))
                t2 = t.lstrip(" ")
                xx += text_width(" " * lead, w, size, ls)
                self.text(xx, base, t2, size, w, fill, "start", ls, role=role,
                          _para=dict(note, sp=lead > 0))
                xx += text_width(t2, w, size, ls)
            y += size * lh
        return y

    def para(self, x, top, width, s, size, w="r", fill="#0F172A", lh=1.35, anchor="start", ls=0.0,
             role=None) -> float:
        return self.runs(x, top, width, [(s, w, fill)], size, lh, anchor, ls, role=role)

    def chip(self, x, y, grade, size=30):
        from .rules import GRADE_COLOUR, NOT_GRADED
        grade = grade or NOT_GRADED      # v0.12: no grade reads as not graded, never an unexplained "•"
        self.rect(x, y, size, size, fill=GRADE_COLOUR.get(grade, "#0B1F33"), r=size * 7 / 30)
        label = grade
        fs = size * 16 / 30
        self.text(x + size / 2, y + size / 2 + fs * 0.36, label, fs, "xb", "#FFFFFF", "middle")


def measure_lines(s: str, w: str, size: float, width: float, ls: float = 0.0) -> int:
    c = Canvas()
    bottom = c.para(0, 0, width, s, size, w, lh=1.0, ls=ls)
    return round(bottom / size)
