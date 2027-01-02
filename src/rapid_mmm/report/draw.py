"""Slide layouts: each kind of slide placed on a Canvas, after the
reference's stylesheet (docs/design/report_reference.html). Only strings
from the slide model are drawn; geometry comes from its numbers."""

from __future__ import annotations

import math

from ..i18n import sentence, t
from .layout import H, W, Canvas, measure_lines, text_width
from .model import Slide
from .rules import GRADE_COLOUR

TEAL, DARK, INK, LINE, MUTED, MUTED2, SLATE = "#0F766E", "#0B1F33", "#0F172A", "#E2E8F0", "#64748B", "#94A3B8", "#334155"
L, R = 70, 1530          # content edges
CW = R - L               # 1460
FOOTER_LINE = 848        # the rule above the page's own footer


FOOT_SIZE, FOOT_LH = 14, 1.35


def foot_height(s: Slide) -> float:
    """Height the wrapped footnotes take at the foot of the content area."""
    if not s.footnotes:
        return 0.0
    link = s.data.get("foot_link")
    said = " ".join([*s.footnotes, link["t"]] if link else s.footnotes)
    return measure_lines(said, "r", FOOT_SIZE, CW) * FOOT_SIZE * FOOT_LH


def foot(c: Canvas, s: Slide, bottom: float = 848 - 6) -> None:
    """Footnotes wrapped to the content width, ending just above the footer
    line. ``foot_link`` ({"t", "href"}) is a last sentence that is a link."""
    if not s.footnotes:
        return
    said, link = " ".join(s.footnotes), s.data.get("foot_link")
    runs = [(said + " ", "r", MUTED), (link["t"], "r", TEAL)] if link else [(said, "r", MUTED)]
    first = len(c.prims)
    c.runs(L, bottom - foot_height(s), CW, runs, FOOT_SIZE, lh=FOOT_LH)
    if link:
        for p in c.prims[first:]:
            if p["fill"] == TEAL:
                p["href"] = link["href"]


def frame(s: Slide) -> tuple[Canvas, float]:
    c = Canvas(s.dark)
    c.rect(0, 0, W, H, fill=DARK if s.dark else "#FFFFFF")
    if s.dark:
        return c, 64
    c.text(L, 64 + 14, s.kicker, 15, "b", TEAL, ls=0.14)
    y = 94.0
    if s.banner:
        tw = text_width(s.banner, "xb", 13, 0.08)
        bw = tw + 28
        c.rect(L, y - 4, bw, 29, fill="#FDE68A", r=6)
        sx = L + 6
        while sx + 10 < L + bw - 6:   # the reference's striped banner, as upright bands
            c.rect(sx, y - 4, 10, 29, fill="#FEF3C7")
            sx += 20
        c.text(L + 14, y + 15, s.banner, 13, "xb", "#78350F", ls=0.08)
        y += 39
    size = 38
    from .layout import measure_lines
    if measure_lines(s.headline, "db", 38, 1380, -0.01) > 2:
        size = 32
    bottom = c.para(L, y, 1380, s.headline, size, "db", INK, lh=1.18, ls=-0.01, role="title")
    y = bottom + (30 if size == 38 else 20)
    foot = s.data.get("footer") or ["", ""]
    c.line(L, 848, R, 848, LINE, 1)
    left_w = text_width(foot[0], "r", 13)
    c.text(L, 873, foot[0], 13, "r", MUTED2)
    if len(foot) > 2:                 # "One model: agreement not checked", beside every grade
        c.text(L + left_w + 20, 873, foot[2], 13, "b", "#92400E")
        left_w += 20 + text_width(foot[2], "b", 13)
    pg = s.data.get("page", "")
    pw = text_width(pg, "b", 13)
    c.text(R, 873, pg, 13, "b", INK, "end")
    # A long note (a translation's review state) shrinks rather than run into its neighbours.
    room = (R - pw) - (L + left_w) - 40
    small = 13 * min(1, max(room, 1) / max(text_width(foot[1], "r", 13), 1))
    c.text((L + left_w + R - pw) / 2, 873, foot[1], small, "r", MUTED2, "middle")
    return c, y


# ------------------------------------------------------------------ helpers

def legend(c: Canvas, x, y, items, size=15, gap=22):
    for name, colour in items:
        c.circle(x + 7, y - 5, 7, fill=colour)
        c.text(x + 21, y, name, size, "r", SLATE)
        x += 21 + text_width(name, "r", size) + gap
    return x


def grade_legend(c: Canvas, x_end, y, items):
    # right-aligned: chip + name, ...
    widths = [24 + 6 + text_width(n, "r", 15) + 14 for _, n in items]
    x = x_end - sum(widths)
    for (g, n), w_ in zip(items, widths):
        c.chip(x, y - 17, g, 24)
        c.text(x + 30, y, n, 15, "r", SLATE)
        x += w_


# ------------------------------------------------------------------ kinds

def draw_cover(c: Canvas, s: Slide, top: float):
    d = s.data
    if d.get("agency"):
        tw = text_width(d["agency"], "xb", 16, 0.2)
        c.rect(L, 64, tw + 28, 38, stroke="#FFFFFF", sw=2)
        c.text(L + 14, 64 + 25, d["agency"], 16, "xb", "#FFFFFF", ls=0.2)
    cw = text_width(d["client"], "b", 16)
    c.text(R - cw, 64 + 25, d["client"], 16, "b", "#FFFFFF")
    # The space is in the place, not the text: a browser drops one at the end (0.12.4).
    c.text(R - cw - text_width(" ", "r", 16), 64 + 25, t("draw.prepared_for"), 16, "r", MUTED2, "end")
    who = d.get("prepared_by")
    if who:          # only when the person building the report gave a name (0.12.4)
        email = [(f" · {who['email']}", "r", MUTED2)] if who["email"] else []
        c.runs(R, 64 + 25 + 11, CW, [(f"{t('draw.prepared_by')} ", "r", MUTED2), (who["name"], "b", "#FFFFFF"), *email],
               16, lh=1.4, anchor="end")
    y = 230.0
    c.text(L, y + 16, d["eyebrow"], 16, "b", "#5EEAD4", ls=0.18)
    y += 16 + 22 + 6
    for line in d["title"]:
        runs = [(words, "dxb", "#5EEAD4" if em else "#FFFFFF") for words, em in line]
        y = c.runs(L, y, 820, runs, 76, lh=1.02, ls=-0.02, role="title")
    y += 28
    c.para(L, y, 820, d["subtitle"], 23, "r", "#CBD5E1", lh=1.45)
    # art: three rising curves and a marker (the reference's cover)
    sx, sy, k = 920, 200, 640 / 600

    def p(x, y_):
        return sx + x * k, sy + y_ * k
    for (a, b2, cc, dd, e, ff), sw, op in (
            (((120, 380), (160, 120), (300, 90), (380, 60), (520, 60), (600, 55)), 6, 1.0),
            (((140, 380), (200, 200), (320, 160), (440, 120), (520, 130), (600, 125)), 3, 0.45),
            (((100, 380), (150, 60), (290, 40), (430, 20), (520, 20), (600, 18)), 3, 0.3)):
        c.path([("M", *p(0, 380)), ("C", *p(*a), *p(*b2), *p(*cc)), ("C", *p(*dd), *p(*e), *p(*ff))],
               stroke="#5EEAD4", sw=sw, opacity=op)
    c.circle(*p(300, 90), 11 * k, fill="#FBBF24")
    c.text(L, H - 60, d["meta"], 16, "r", MUTED2)


def draw_agenda(c: Canvas, s: Slide, top: float):
    colw = (CW - 40) / 2
    y0 = top + 20 - 30 + 30
    for i, (n, b, sub) in enumerate(s.data["items"]):
        col, row = i % 2, i // 2
        x = L + col * (colw + 40)
        y = y0 + row * (96 + 18)
        c.text(x, y + 16 + 44 * 0.8 + 4, n, 44, "dxb", TEAL)
        c.text(x + 102, y + 16 + 24, b, 24, "b", INK)
        c.text(x + 102, y + 16 + 24 + 28, sub, 17, "r", MUTED)
        c.line(x, y + 96, x + colw, y + 96, LINE, 1.5)


def draw_exec(c: Canvas, s: Slide, top: float):
    d = s.data
    kw = (CW - 60) / 4
    for i, k in enumerate(d["kpis"]):
        x = L + i * (kw + 20)
        c.rect(x, top, kw, 136, fill="#FFFBEB" if k["warn"] else "#F1F5F9", r=14)
        c.text(x + 24, top + 22 + 14, k["label"], 15, "sb", "#475569")
        c.text(x + 24, top + 22 + 18 + 6 + 38, k["value"], 40, "dxb", DARK, ls=-0.02)
        c.text(x + 24, top + 22 + 18 + 6 + 48 + 2 + 14, k["sub"], 15, "r", MUTED)
    y = top + 136 + 30
    lw = (CW - 36) * 1.35 / 2.35
    rx = L + lw + 36
    rw = CW - lw - 36
    fy = y
    for fnd in d["findings"]:
        c.chip(L, fy, fnd["grade"])
        b = c.para(L + 46, fy, lw - 46, fnd["head"], 18, "b", INK, lh=1.35)
        b = c.para(L + 46, b + 3, lw - 46, fnd["sub"], 16, "r", "#475569", lh=1.35)
        fy = b + 18
    dec = d["decision"]
    inner = rw - 60
    tmp = Canvas()
    steps_h = sum(tmp.para(0, 0, inner - 22, st, 18, "r", lh=1.5) for st in dec["steps"])
    note_h = tmp.para(0, 0, inner, dec["note"], 15, "r", lh=1.4)
    foot_h = 4 + tmp.para(0, 0, CW, " ".join(s.footnotes), 15, "r", lh=1.4) if s.footnotes else 0
    # The decision's type steps down only when the box would reach the page's
    # own footer (business F in French, with a test step more).
    for size in (30, 27, 24, 22):
        hb = tmp.para(0, 0, inner, dec["value"], size, "dxb", lh=1.15)
        h = 28 + 17 + 8 + hb + 12 + steps_h + 14 + 13 + note_h + 28
        if y + h + foot_h <= FOOTER_LINE:
            break
    c.rect(rx, y, rw, h, fill=DARK, r=16)
    c.text(rx + 30, y + 28 + 13, t("draw.decision"), 14, "xb", "#5EEAD4", ls=0.16)
    yy = c.para(rx + 30, y + 28 + 17 + 8, inner, dec["value"], size, "dxb", "#FFFFFF", lh=1.15) + 12
    for i, st in enumerate(dec["steps"], 1):
        c.text(rx + 30, yy + 18 * 0.25 / 2 + 18 * 0.8 + 18 * 0.25, f"{i}.", 18, "r", "#FFFFFF")
        yy = c.para(rx + 52, yy, inner - 22, st, 18, "r", "#FFFFFF", lh=1.5)
    yy += 14
    c.line(rx + 30, yy, rx + rw - 30, yy, "#334155", 1)
    c.para(rx + 30, yy + 12, inner, dec["note"], 15, "r", MUTED2, lh=1.4)
    if s.footnotes:
        c.para(L, max(fy, y + h) + 4, CW, " ".join(s.footnotes), 15, "r", MUTED, lh=1.4)


PILL = {"answer.yes": "#15803D", "answer.partly": "#D97706", "answer.not_yet": "#64748B"}   # by catalogue key


def _question_box(c: Canvas, x, y, w, q, draw=True, size=16):
    cc = c if draw else Canvas()
    inner = w - 48
    b = cc.para(x + 24, y + 22, inner - 96, q["q"], 20, "b", INK, lh=1.3) + 14
    b = cc.para(x + 24, b, inner, q["text"], size, "r", SLATE, lh=1.45)
    if q.get("path"):
        tmp = Canvas()
        ph = tmp.para(0, 0, inner - 28, q["path"], size - 1, "r", lh=1.4) + 13 + 3
        b += 14
        cc.rect(x + 24, b, inner, ph + 24, fill="#F0FDFA", r=10)
        cc.text(x + 38, b + 12 + 12, q.get("path_label") or t("draw.path"), 13, "b", TEAL, ls=0.1)
        cc.para(x + 38, b + 12 + 16, inner - 28, q["path"], size - 1, "r", "#134E4A", lh=1.4)
        b += ph + 24
    return max(b + 22 - y, 230)


def draw_questions(c: Canvas, s: Slide, top: float):
    qs = s.data["questions"]
    w = (CW - 40) / 3
    y = top
    # The last box takes the rest of a short row: the next test's answer is
    # the longest, and ran off the page in one column.
    rows = [[(q, w if i < len(items) - 1 else CW - i * (w + 20)) for i, q in enumerate(items)]
            for items in (qs[r:r + 3] for r in range(0, len(qs), 3))]
    foot_h = Canvas().para(0, 0, CW, " ".join(s.footnotes), 15, "r", lh=1.4) if s.footnotes else 0
    # The answers' type steps down only when the page wouldn't fit.
    for size in (16, 15, 14):
        heights = [max(_question_box(c, 0, 0, bw, q, draw=False, size=size) for q, bw in items) for items in rows]
        if top + sum(h + 20 for h in heights) + foot_h <= FOOTER_LINE:
            break
    for items, h in zip(rows, heights):
        for i, (q, bw) in enumerate(items):
            x = L + i * (w + 20)
            c.rect(x, y, bw, h, stroke=LINE, sw=1.5, r=14)
            _question_box(c, x, y, bw, q, size=size)
            pw = text_width(q["a"], "xb", 14) + 24
            c.rect(x + bw - 20 - pw, y + 20, pw, 28, fill=PILL[q["a"].key], r=14)
            c.text(x + bw - 20 - pw / 2, y + 20 + 19, q["a"], 14, "xb", "#FFFFFF", "middle")
        y += h + 20
    if s.footnotes:
        c.para(L, y, CW, " ".join(s.footnotes), 15, "r", MUTED, lh=1.4)


def draw_top10(c: Canvas, s: Slide, top: float):
    fs = s.data["findings"]
    colw = (CW - 40) / 2
    y = top
    for row in range(0, len(fs), 2):
        hs = []
        for i, fnd in enumerate(fs[row:row + 2]):
            x = L + i * (colw + 40)
            c.line(x, y, x + colw, y, LINE, 1.5)
            c.text(x, y + 14 + 26 * 0.85, fnd["n"], 26, "dxb", "#CBD5E1")
            c.chip(x + 56, y + 14, fnd["grade"])
            tx = x + 56 + 30 + 14
            b = c.para(tx, y + 14, colw - (tx - x), fnd["head"], 17, "b", INK, lh=1.35)
            b = c.para(tx, b + 2, colw - (tx - x), fnd["sub"], 15, "r", MUTED, lh=1.35)
            hs.append(b - y)
        y += max(hs) + 14
    # v0.12: the "–" note was in the slide's data but never drawn here.
    if s.footnotes:
        c.para(L, y + 4, CW, " ".join(s.footnotes), 15, "r", MUTED, lh=1.4)


def _bars(c: Canvas, x, y, w, h, panel):
    vals = panel["values"]
    vmax = max(vals) * 1.15
    n = len(vals)
    slot = w / n
    bw = slot * 0.55
    base = y + h - 24
    colours = [TEAL if i == n - 1 else "#5EEAD4" for i in range(n)]
    cid = c.chart("column", (x, base - (h - 50), w, h - 50), ymin=0.0, ymax=vmax, gap=(1 - 0.55) / 0.55 * 100,
                  cats=list(panel["x"]), series=[{"name": panel.get("title", ""), "values": vals,
                                                  "colours": colours}])
    for i, (v, lab) in enumerate(zip(vals, panel["labels"])):
        bh = (h - 24 - 26) * v / vmax
        cx = x + slot * (i + 0.5)
        with c.marks(cid):
            c.rect(cx - bw / 2, base - bh, bw, bh, fill=colours[i], r=3)
        c.text(cx, base - bh - 8, lab, 16, "sb", INK, "middle")
        c.text(cx, base + 18, panel["x"][i], 15, "r", MUTED, "middle")


def _line(c: Canvas, x, y, w, h, panel):
    vals = panel["values"]
    lo, hi = panel["ymin"], panel["ymax"]
    px0, px1 = x + 44, x + w - 6
    py0, py1 = y + 6, y + h - 24
    for v, lab in panel["yticks"]:
        ty = py1 - (v - lo) / (hi - lo) * (py1 - py0)
        c.line(px0, ty, px1, ty, LINE, 1)
        c.text(px0 - 6, ty + 5, lab, 14, "r", MUTED, "end")
    n = len(vals)
    pts = [(px0 + i / max(n - 1, 1) * (px1 - px0), py1 - (v - lo) / (hi - lo) * (py1 - py0))
           for i, v in enumerate(vals)]
    cid = c.chart("xy", (px0, py0, px1 - px0, py1 - py0), xmin=0.0, xmax=float(max(n - 1, 1)), ymin=lo, ymax=hi,
                  series=[{"name": panel.get("title", ""), "x": list(range(n)), "y": vals, "colour": TEAL,
                           "sw": 2.5}])
    with c.marks(cid):
        c.polyline(pts, TEAL, 2.5)
    for lab, xp in zip(panel["x"], panel["xpos"]):
        c.text(px0 + xp * (px1 - px0), y + h - 4, lab, 15, "r", MUTED, "middle")


def draw_context(c: Canvas, s: Slide, top: float):
    ps = s.data["panels"]
    cols = 3
    w = (CW - 18 * (cols - 1)) / cols
    avail = 848 - 20 - top - (foot_height(s) + 8 if s.footnotes else 0)
    rows = math.ceil(len(ps) / cols)
    h = (avail - 18 * (rows - 1)) / rows
    for i, p in enumerate(ps):
        x = L + (i % cols) * (w + 18)
        y = top + (i // cols) * (h + 18)
        c.rect(x, y, w, h, stroke=LINE, sw=1.5, r=14)
        c.text(x + 18, y + 16 + 16, p["title"], 18, "b", INK)
        xx = x + 18
        for j, (words, tone) in enumerate(p["subtitle"]):
            if j:
                then = f" {t('context.then')} "
                c.text(xx, y + 16 + 22 + 15, then, 15, "r", MUTED)
                xx += text_width(then, "r", 15)
            col = "#15803D" if tone == "up" else "#B91C1C" if tone == "down" else MUTED
            c.text(xx, y + 16 + 22 + 15, words, 15, "b" if tone else "r", col)
            xx += text_width(words, "b" if tone else "r", 15)
        cy = y + 16 + 22 + 22 + 8
        (_bars if p["type"] == "bars" else _line)(c, x + 18, cy, w - 36, y + h - 8 - cy, p)
    foot(c, s)


def draw_waterfall(c: Canvas, s: Slide, top: float):
    steps = s.data["steps"]
    x0, x1 = L + 40, R - 20
    h = 360
    y0, y1 = top + 10, top + h
    vals = []
    run = 0.0
    for st in steps:
        if st["kind"] == "total":
            vals.append((0, st["value"]))
            run = st["value"]
        else:
            vals.append((run, run + st["value"]))
            run += st["value"]
    lo = min(min(a, b) for a, b in vals[1:]) - 4
    hi = max(max(a, b) for a, b in vals) + 3
    lo = min(lo, min(v[1] for v in vals) * 0.9)

    def py(v):
        return y1 - 30 - (v - lo) / (hi - lo) * (y1 - 30 - y0)
    slot = (x1 - x0) / len(steps)
    bw = slot * 0.62
    cols = [DARK if st["kind"] == "total" else "#15803D" if b >= a else "#B91C1C"
            for st, (a, b) in zip(steps, vals)]
    cid = None
    if all(min(a, b) >= 0 for a, b in vals):
        # A stacked column whose first series has no fill: the step sits on it.
        cid = c.chart("column", (x0, y0, x1 - x0, y1 - 30 - y0), ymin=lo, ymax=hi, gap=(1 - 0.62) / 0.62 * 100,
                      stacked=True, cats=[st["label"] for st in steps],
                      series=[{"name": t("draw.series_base"), "values": [0.0 if st["kind"] == "total" else min(a, b)
                                                          for st, (a, b) in zip(steps, vals)], "colour": None},
                              {"name": t("draw.series_step"), "values": [b if st["kind"] == "total" else abs(b - a)
                                                          for st, (a, b) in zip(steps, vals)], "colours": cols}])
    for i, (st, (a, b)) in enumerate(zip(steps, vals)):
        cx = x0 + slot * (i + 0.5)
        if st["kind"] == "total":
            top_, bot = py(b), y1 - 30
        else:
            top_, bot = py(max(a, b)), py(min(a, b))
        col = cols[i]
        with c.marks(cid):
            c.rect(cx - bw / 2, top_, bw, max(bot - top_, 1), fill=col, r=3)
        c.text(cx, top_ - 8, st["text"], 16, "sb", INK, "middle")
        c.para(cx - slot / 2 + 4, y1 - 22, slot - 8, st["label"], 14, "r", MUTED, lh=1.2, anchor="middle")
        if i < len(steps) - 1:
            nxt = py(b)
            c.line(cx + bw / 2, nxt, cx + slot - bw / 2, nxt, MUTED2, 1, dash=[4, 3])
    y = y1 + 30
    nw = (CW - 48) / 4
    hs = []
    tmp = Canvas()
    for lab, txt in s.data["notes"]:
        hs.append(tmp.para(0, 0, nw - 36, txt, 16, "r", lh=1.4) + 13 + 4 + 28)
    hh = max(hs)
    for i, (lab, txt) in enumerate(s.data["notes"]):
        x = L + i * (nw + 16)
        c.rect(x, y, nw, hh, fill="#F8FAFC", r=8)
        c.rect(x, y, 4, hh, fill=TEAL)
        c.text(x + 18, y + 14 + 12, lab.upper(), 13, "xb", TEAL, ls=0.1)
        c.para(x + 18, y + 14 + 17, nw - 36, txt, 16, "r", "#1E293B", lh=1.4)


def draw_investment(c: Canvas, s: Slide, top: float):
    d = s.data
    lw = (CW - 36) * 1.25 / 2.25
    cols = d["columns"]
    widths = [lw * 0.30] + [(lw * 0.70) / (len(cols) - 1)] * (len(cols) - 1)
    y = top
    x = L

    def head_lines(col, width):
        """One line if it fits the column, else two lines split at the most even space."""
        label = col.upper()
        if text_width(label, "r", 14, 0.08) <= width - 16 or " " not in label:
            return [label]
        words = label.split(" ")
        k = min(range(1, len(words)), key=lambda i: abs(len(" ".join(words[:i])) - len(" ".join(words[i:]))))
        return [" ".join(words[:k]), " ".join(words[k:])]
    heads = [head_lines(col, widths[j]) for j, col in enumerate(cols)]
    nl = max(len(h) for h in heads)
    for j, lines in enumerate(heads):
        for k, words in enumerate(lines):
            yy = y + 9 + 12 + (nl - len(lines) + k) * 18
            c.text(x + 10 if j == 0 else x + widths[j] - 10, yy, words, 14, "r", MUTED,
                   "start" if j == 0 else "end", ls=0.08)
        x += widths[j]
    y += 9 + 14 + 9 + (nl - 1) * 18
    c.line(L, y, L + lw, y, INK, 2)
    rh = 9 + 16 + 9 + 4
    for r in d["rows"]:
        if r.get("total"):
            c.line(L, y, L + lw, y, INK, 2)
        cells = [r["channel"]] + r["values"] + ([r["change"][0]] if len(cols) > len(r["values"]) + 2 else []) + [r["mix"]]
        x = L
        for j, cell in enumerate(cells):
            wgt = "b" if j == 0 or r.get("total") else "r"
            fill = INK
            if j == len(cells) - 2 and len(cols) > len(r["values"]) + 2:
                tone = r["change"][1]
                fill = "#15803D" if tone == "up" else "#B91C1C" if tone == "down" else INK
                wgt = "b"
            c.text(x + 10 if j == 0 else x + widths[j] - 10, y + rh / 2 + 6, cell, 16, wgt, fill,
                   "start" if j == 0 else "end")
            x += widths[j]
        y += rh
        c.line(L, y, L + lw, y, LINE, 1)
    # stacked mix chart
    st = d["stack"]
    cx0 = L + lw + 36
    cw = CW - lw - 36
    n = len(st["x"])
    ch_h = 848 - 30 - top - max(30, foot_height(s) + 12)
    bar_w = 78
    gap = (cw * 0.62 - n * bar_w) / max(n, 1)
    cid = None
    if gap > 0:
        cid = c.chart("column", (cx0 + 10 - gap / 2, top, n * (bar_w + gap), ch_h - 30), ymin=0.0, ymax=1.0,
                      gap=gap / bar_w * 100, stacked=True, border="#FFFFFF", cats=list(st["x"]),
                      series=[{"name": ser["name"], "values": ser["values"], "colour": ser["colour"]}
                              for ser in st["series"]])
    for i, yr in enumerate(st["x"]):
        bx = cx0 + 10 + i * (bar_w + gap)
        acc = 0.0
        for ser in st["series"]:
            v = ser["values"][i]
            hh = v * (ch_h - 30)
            by = top + (ch_h - 30) - acc - hh
            with c.marks(cid):
                c.rect(bx, by, bar_w, hh, fill=ser["colour"], stroke="#FFFFFF", sw=1)
            if v >= 0.05:
                c.text(bx + bar_w / 2, by + hh / 2 + 5, ser["labels"][i], 13, "b", "#FFFFFF", "middle")
            acc += hh
        c.text(bx + bar_w / 2, top + ch_h - 6, yr, 15, "r", MUTED, "middle")
    lx = cx0 + 10 + n * (bar_w + gap) + 10
    for k, ser in enumerate(st["series"]):
        ly = top + 12 + k * 36
        c.rect(lx, ly - 11, 14, 14, fill=ser["colour"], r=3)
        c.text(lx + 22, ly + 1, ser["name"], 14, "r", MUTED)
    foot(c, s)


def draw_returns(c: Canvas, s: Slide, top: float):
    d = s.data
    ly = top + 4
    legend(c, L, ly, d["legend"])
    grade_legend(c, R, ly, d["grade_legend"])
    if d.get("missing"):    # the channels that aren't in the rows, above them
        ly = c.para(L, ly + 14, CW, d["missing"], 17, "sb", INK, lh=1.35)
    y0 = ly + 20
    rows = d["rows"]
    avail = 848 - 40 - y0 - 30
    rh = min(48.0, avail / len(rows))
    px0, px1 = L + 430, L + 1430
    xmax = d["xmax"]

    def px(v):
        return px0 + max(0.0, min(v, xmax)) / xmax * (px1 - px0)
    gy0, gy1 = y0 + 30, y0 + 30 + rh * len(rows)
    for v, lab in d["xticks"]:
        c.line(px(v), gy0 - 10, px(v), gy1, LINE, 1)
        c.text(px(v), gy1 + 26, lab, 15, "r", MUTED, "middle")
    for v, lab, col, anchor, dx in ((d["revenue_be"][0], d["revenue_be"][1], MUTED, "end", -6),
                                    (d["profit_be"][0], d["profit_be"][1], "#B45309", "start", 6)):
        c.line(px(v), gy0 - 10, px(v), gy1, col, 1.5, dash=[6, 4])
        c.text(px(v) + dx, gy0 - 14, lab, 14, "r", col, anchor)
    smax = max(r["share_value"] for r in rows)
    for i, r in enumerate(rows):
        y = gy0 + i * rh
        if i % 2 == 0:
            c.rect(L, y, CW, rh, fill="#F8FAFC")
        mid = y + rh / 2
        c.text(L + 10, mid + 7, r["channel"], 19 if rh >= 44 else 17, "sb", INK)
        bw = 100 * r["share_value"] / smax
        c.rect(L + 230, mid - 9, bw, 18, fill="#CBD5E1", r=3)
        c.text(L + 230 + bw + 6, mid + 6, r["share"], 14, "r", MUTED)
        c.chip(L + 368, mid - 15, r["grade"])
        k = len(r["models"])
        for j, m in enumerate(r["models"]):
            yy = mid + (j - (k - 1) / 2) * min(11, rh / (k + 1))
            if m["lo"] is not None and m["hi"] is not None:
                c.line(px(m["lo"]), yy, px(m["hi"]), yy, m["colour"], 5, opacity=0.55, cap="round")
                if m["hi"] > xmax:
                    c.path([("M", px1 + 2, yy - 5), ("L", px1 + 10, yy), ("L", px1 + 2, yy + 5), ("Z",)],
                           fill=m["colour"])
            c.circle(px(m["mid"]), yy, 6.5, fill=m["colour"], stroke="#FFFFFF", sw=1.5)
            if m.get("beyond"):
                c.text(px(m["mid"]) + 10, yy + 5, m["beyond"], 13, "b", m["colour"])
    if s.footnotes:
        c.para(L, gy1 + 36, CW, " ".join(s.footnotes), 14, "r", MUTED, lh=1.35)


def _log(v, lo, hi):
    return (math.log(v) - math.log(lo)) / (math.log(hi) - math.log(lo))


def draw_map(c: Canvas, s: Slide, top: float):
    d = s.data
    lw = (CW - 36) * 1.6 / 2.6
    h = min(848 - 20 - top, lw * 0.6)
    k = lw / 1000
    ox, oy = L, top
    x0, x1, y0, y1 = ox + 90 * k, ox + 970 * k, oy + 30 * k, oy + h - 70 * k
    lo, hi = d["ymin"], d["ymax"]

    def py(v):
        return y1 - _log(max(v, lo), lo, hi) * (y1 - y0)

    def px(v):
        return x0 + v / d["xmax"] * (x1 - x0)
    c.rect(x0, y0, x1 - x0, py(d["be"]) - y0, fill="#F0FDF4")
    c.rect(x0, py(d["be"]), x1 - x0, y1 - py(d["be"]), fill="#FEF2F2")
    for v, lab in d["yticks"]:
        c.line(x0, py(v), x1, py(v), LINE, 1)
        c.text(x0 - 12, py(v) + 5, lab, 15, "r", MUTED, "end")
    c.line(x0, py(d["be"]), x1, py(d["be"]), "#B45309", 1.5, dash=[6, 4])
    for v, lab in d["xticks"]:
        c.text(px(v), y1 + 28, lab, 15, "r", MUTED, "middle")
    rmax = max(p["revenue"] for p in d["points"])
    ordered = sorted(d["points"], key=lambda q: -q["revenue"])
    radius = [8 + 34 * math.sqrt(max(p["revenue"], 0) / rmax) for p in ordered]
    circles = [(px(p["spend"]), py(p["roi"]), r) for p, r in zip(ordered, radius)]
    placed = []         # label boxes (x0, y0, x1, y1), to keep labels apart; the two areas' names come first

    def name_area(text, colour, first, last, right):
        """An area's name where no bubble covers it (0.12.4): the top corner
        it has always had when that is free, else along the same line, else
        lower down. With no free spot, the one the bubbles cover least."""
        w = text_width(text, "xb", 15, 0.08)
        ends = [x1 - 8, x0 + 10 + w]
        ends = [*(ends if right else reversed(ends)), *(x0 + 10 + w + (x1 - x0 - 18 - w) * i / 4 for i in (2, 1, 3))]
        spots = [(e, first + 20 * i) for i in range(int(max(last - first, 0) // 20) + 1) for e in ends]

        def covered(spot):
            e, y = spot
            return max(0.0, *(r + 4 - math.hypot(max(e - w, min(cx, e)) - cx, max(y - 14, min(cy, y + 4)) - cy)
                              for cx, cy, r in circles))
        e, y = min(spots, key=covered)
        c.text(*((e, y, text, 15, "xb", colour, "end") if right else (e - w, y, text, 15, "xb", colour)), ls=0.08)
        placed.append((e - w, y - 14, e, y + 4))
    name_area(t("map.pays_back"), "#15803D", y0 + 26, py(d["be"]) - 10, True)
    name_area(t("map.below"), "#B91C1C", py(d["be"]) + 22, y1 - 10, False)
    bubbles = []
    # A scatter on a log axis whose markers are the bubbles (a bubble chart
    # sizes by area from the largest; these radii aren't that).
    cid = c.chart("xy", (x0, y0, x1 - x0, y1 - y0), xmin=0.0, xmax=d["xmax"], ymin=lo, ymax=hi, ylog=True,
                  series=[{"name": t("draw.series_channels"), "x": [p["spend"] for p in ordered],
                           "y": [max(p["roi"], lo) for p in ordered], "colour": None,
                           "markers": [{"r": r, "fill": GRADE_COLOUR.get(p["grade"], DARK),
                                        "op": 0.35 if p["faded"] else 0.85, "sw": 2,
                                        "dash": [5, 4] if p["dashed"] else None}
                                       for p, r in zip(ordered, radius)]}])
    for p, (cx, cy, r) in zip(ordered, circles):
        col = GRADE_COLOUR.get(p["grade"], DARK)
        with c.marks(cid):
            c.circle(cx, cy, r, fill=col, opacity=0.35 if p["faded"] else 0.85)
            c.circle(cx, cy, r, stroke=col, sw=2, dash=[5, 4] if p["dashed"] else None)
        bubbles.append((p, cx, cy, r))

    def clash(b):
        """How much of a label's box the ones already placed cover."""
        return sum(max(0.0, min(b[2], q[2]) - max(b[0], q[0]) + 0.01) * max(0.0, min(b[3], q[3]) - max(b[1], q[1]) + 0.01)
                   for q in placed)
    for p, cx, cy, r in sorted(bubbles, key=lambda b: b[2]):
        tw = text_width(p["label"], "sb", 16)
        sides = [lx for lx in (cx + r + 6, cx - r - 6 - tw) if lx >= x0 and lx + tw <= x1] or [cx + r + 6]
        # The nearest free spot; with none, the one with the least of it covered.
        spots = [(lx, cy + dy) for dy in (0, 18, -18, 34, -34, 50, -50, 66, -66, 82, -82) for lx in sides]
        boxes = [(lx - 2, y - 12, lx + tw + 2, y + 6) for lx, y in spots]
        i = min(range(len(spots)), key=lambda i: clash(boxes[i]))
        placed.append(boxes[i])
        c.text(spots[i][0], spots[i][1] + 5, p["label"], 16, "sb", INK)
    c.text((x0 + x1) / 2, y1 + 56, d["xlabel"], 14, "r", MUTED, "middle")
    sx = L + lw + 36
    sw_ = CW - lw - 36
    yy = top
    for head, txt in d["side"]:
        if head:
            c.text(sx, yy + 19, head, 19, "b", INK)
            yy += 19 + 10
        yy = c.para(sx, yy, sw_, txt, 17, "r", SLATE, lh=1.5) + 18
    c.para(sx, yy, sw_, " ".join([sentence(d["ylabel"]), *s.footnotes]), 14, "r", MUTED, lh=1.4)


def draw_diverge(c: Canvas, s: Slide, top: float):
    d = s.data
    lw = (CW - 36) * 1.6 / 2.6
    rows = d["rows"]
    avail = 848 - 20 - top - 60
    rh = min(48.0, avail / len(rows))
    x0, x1 = L + 300, L + lw - 20
    lo, hi = d["xmin"], d["xmax"]

    def px(v):
        return x0 + _log(max(min(v, hi), lo), lo, hi) * (x1 - x0)
    gy0, gy1 = top + 10, top + 10 + rh * len(rows)
    for v, lab in d["xticks"]:
        c.line(px(v), gy0, px(v), gy1, LINE, 1)
        c.text(px(v), gy1 + 22, lab, 15, "r", MUTED, "middle")
    n = len(rows)
    # Rows count up from the bottom on the chart's axis: row i sits at n - i - 0.5.
    pts = [(max(min(p["value"], hi), lo), n - i - 0.5, p["colour"]) for i, r in enumerate(rows) for p in r["points"]]
    cid = c.chart("xy", (x0, gy0, x1 - x0, gy1 - gy0), xmin=lo, xmax=hi, ymin=0.0, ymax=float(n), xlog=True,
                  series=[{"name": t("draw.series_models"), "x": [a for a, _, _ in pts], "y": [b for _, b, _ in pts],
                           "colour": None, "markers": [{"r": 8, "fill": col, "line": "#FFFFFF", "sw": 1.5}
                                                       for _, _, col in pts]}])
    for i, r in enumerate(rows):
        y = gy0 + i * rh + rh / 2
        c.text(L, y + 6, r["channel"], 16, "sb", INK)
        c.text(L + 175, y + 6, r["tag"][0], 14, "b", r["tag"][1])
        vals = [p["value"] for p in r["points"]]
        c.line(px(min(vals)), y, px(max(vals)), y, "#CBD5E1", 3)
        for p in r["points"]:
            with c.marks(cid):
                c.circle(px(p["value"]), y, 8, fill=p["colour"], stroke="#FFFFFF", sw=1.5)
    c.text((x0 + x1) / 2, gy1 + 48, d["xlabel"], 14, "r", MUTED, "middle")
    sx = L + lw + 36
    sw_ = CW - lw - 36
    yy = top
    for head, txt in d["side"]:
        if head:
            c.text(sx, yy + 19, head, 19, "b", INK)
            yy += 29
        yy = c.para(sx, yy, sw_, txt, 17, "r", SLATE, lh=1.5) + 18
    for name, colour in d["legend"]:
        c.circle(sx + 7, yy + 9, 7, fill=colour)
        c.text(sx + 21, yy + 14, name, 15, "r", SLATE)
        yy += 26
    if s.footnotes:
        c.para(sx, yy + 10, sw_, " ".join(s.footnotes), 14, "r", MUTED, lh=1.4)


def draw_curves(c: Canvas, s: Slide, top: float):
    d = s.data
    n = len(d["panels"])
    w = (CW - 28 * (n - 1)) / n
    legend(c, L, top + 4, d["legend"])
    if d.get("missing"):    # the channels without a panel, above the panels
        top = c.para(L, top + 14, CW, d["missing"], 17, "sb", INK, lh=1.35) - 8
    top += 22
    h = 848 - 30 - top - max(30, foot_height(s) + 12)
    notes = [[(words, "b" if bold else "r", SLATE) for words, bold in p["note"]] for p in d["panels"]]
    # A note of two lines raises every plot by a line, so the cards still line up.
    more = max(Canvas().runs(0, 0, w - 36, note, 16, lh=1.35) for note in notes) - 16 * 1.35
    for i, p in enumerate(d["panels"]):
        x = L + i * (w + 28)
        c.rect(x, top, w, h, stroke=LINE, sw=1.5, r=14)
        c.chip(x + 18, top + 18, p["grade"])
        c.text(x + 18 + 40, top + 18 + 22, p["channel"], 21, "b", INK)
        gx0, gx1 = x + 70, x + w - 18
        gy0, gy1 = top + 70, top + h - 90 - more
        X, Y, low = p["xmax"], p["ymax"], p.get("ymin", 0.0)

        def px(v):
            return gx0 + v / X * (gx1 - gx0)

        def py(v):
            return gy1 - (v - low) / (Y - low) * (gy1 - gy0)
        c.rect(px(p["today"]) - 1, gy0, 2, gy1 - gy0, fill="#99F6E4")
        c.text(px(p["today"]) + 6, gy0 + 14, p["today_label"], 14, "r", MUTED)
        for v, lab in p["yticks"]:
            c.line(gx0, py(v), gx1, py(v), LINE, 1)
            c.text(gx0 - 6, py(v) + 5, lab, 14, "r", MUTED, "end")
        for v, lab in p["xticks"]:      # the last one ends with the plot: centred, it left the card
            c.text(px(v), gy1 + 20, lab, 14, "r", MUTED, "end" if v == X else "middle")
        cid = c.chart("xy", (gx0, gy0, gx1 - gx0, gy1 - gy0), xmin=0.0, xmax=X, ymin=low, ymax=Y,
                      series=[{"name": ln.get("name", ""), "x": ln["x"], "y": ln["y"], "colour": ln["colour"],
                               "sw": 2.5} for ln in p["lines"]])
        for ln in p["lines"]:
            with c.marks(cid):
                c.polyline([(px(a), py(b)) for a, b in zip(ln["x"], ln["y"])], ln["colour"], 2.5)
        c.text((gx0 + gx1) / 2, gy1 + 42, d["xlabel"], 14, "r", MUTED, "middle")
        c.runs(x + 18, gy1 + 54, w - 36, notes[i], 16, lh=1.35)
    foot(c, s)


def draw_experiments(c: Canvas, s: Slide, top: float):
    d = s.data
    lw = (CW - 36) * 1.35 / 2.35
    rw = CW - lw - 36
    rx = L + lw + 36
    dn = d["done"]
    x, y, inner = L + 28, top + 26, lw - 56
    c.text(x, y + 12, dn["title"], 14, "xb", TEAL, ls=0.14)
    y += 14 + 14
    rg = dn["regions"]
    gw = (inner - 10 * (len(rg) - 1)) / len(rg)
    for i, (name, role) in enumerate(rg):
        bx = x + i * (gw + 10)
        treat = role.key != "exp.control"
        c.rect(bx, y, gw, 62, fill=DARK if treat else LINE, r=10)
        c.text(bx + gw / 2, y + 14 + 15, name, 17, "b", "#FFFFFF" if treat else INK, "middle")
        c.text(bx + gw / 2, y + 14 + 15 + 20, role, 14, "r", "#FBBF24" if treat else "#475569", "middle")
    y += 62 + 18
    sw = text_width(dn["start"], "r", 14)
    ew = text_width(dn["end"], "r", 14)
    c.text(x, y + 10, dn["start"], 14, "r", MUTED)
    c.text(x + inner, y + 10, dn["end"], 14, "r", MUTED, "end")
    bx0, bx1 = x + sw + 12, x + inner - ew - 12
    c.rect(bx0, y, (bx1 - bx0) * 0.8, 12, fill=DARK, r=6)
    c.rect(bx0 + (bx1 - bx0) * 0.8, y, (bx1 - bx0) * 0.2, 12, fill=MUTED2, r=6)
    y += 12 + 20
    lvw = text_width(dn["lift"], "dxb", 52)
    tmp = Canvas()
    said = [(dn["lift_text"] + " ", "r", INK), (dn["range"], "b", INK),
            (t("exp.range_is", side=dn["range_text"]), "r", INK)]
    th = tmp.runs(0, 0, inner - 40 - lvw - 20, said, 17, lh=1.45)
    bh = max(th, 60) + 32
    c.rect(x, y, inner, bh, fill="#FEF3C7", r=12)
    c.text(x + 20, y + bh / 2 + 18, dn["lift"], 52, "dxb", "#92400E")
    c.runs(x + 20 + lvw + 20, y + (bh - th) / 2, inner - 40 - lvw - 20, said, 17, lh=1.45)
    y += bh + 16
    y = c.para(x, y, inner, dn["note"], 15, "r", "#475569", lh=1.45)
    c.rect(L, top, lw, y + 26 - top, stroke=LINE, sw=1.5, r=16)
    nx = d.get("next")
    if nx:
        x, yy, inner = rx + 28, top + 26, rw - 56
        tmp = Canvas()
        hh = 26 + 28 + tmp.para(0, 0, inner, nx["heading"], 19, "b", lh=1.3) + 10
        for lead, txt in nx["bullets"]:
            hh += tmp.runs(0, 0, inner - 20, [(lead + " ", "b", INK), (txt, "r", INK)], 17, lh=1.45) + 8
        ifh = 0
        if nx["ifs"]:                 # a card that recommends no test has none
            ifh = max(tmp.para(0, 0, (inner - 12) / 2 - 28, txt, 15, "r", lh=1.35) for _, txt in nx["ifs"]) + 18 + 24
            hh += 10 + ifh
        hh += 26
        c.rect(rx, top, rw, hh, fill="#F8FAFC", stroke=LINE, sw=1.5, r=16)
        c.text(x, yy + 12, nx["title"], 14, "xb", TEAL, ls=0.14)
        yy += 28
        yy = c.para(x, yy, inner, nx["heading"], 19, "b", INK, lh=1.3) + 10
        for lead, txt in nx["bullets"]:
            c.circle(x + 5, yy + 13, 3, fill=INK)
            yy = c.runs(x + 20, yy, inner - 20, [(lead + " ", "b", INK), (txt, "r", INK)], 17, lh=1.45) + 8
        yy += 10
        iw = (inner - 12) / 2
        for i, (lead, txt) in enumerate(nx["ifs"]):
            bx = x + i * (iw + 12)
            c.rect(bx, yy, iw, ifh, fill="#FFFFFF", stroke=LINE, sw=1.5, r=10)
            c.para(bx + 14, yy + 12, iw - 28, lead, 15, "b", INK, lh=1.35)
            c.para(bx + 14, yy + 12 + 20, iw - 28, txt, 15, "r", INK, lh=1.35)
    foot(c, s)


def draw_roadmap(c: Canvas, s: Slide, top: float):
    d = s.data
    w = (CW - 48) / 3
    h = max(440.0, min(520.0, 848 - 60 - top))
    for i, st in enumerate(d["steps"]):
        x = L + i * (w + 24)
        c.rect(x, top, w, h, fill="#F1F5F9", r=16)
        c.circle(x + 28 + 23, top + 28 + 23, 23, fill=TEAL)
        c.text(x + 28 + 23, top + 28 + 23 + 8, st["n"], 22, "xb", "#FFFFFF", "middle")
        c.text(x + 28, top + 28 + 46 + 16 + 24, st["when"], 26, "dxb", INK)
        y = top + 28 + 46 + 16 + 26 + 12 + 8
        for it in st["items"]:
            c.circle(x + 34, y + 14, 3, fill=SLATE)
            y = c.para(x + 48, y, w - 76, it, 18, "r", SLATE, lh=1.5)
        tmp = Canvas()
        ah = tmp.para(0, 0, w - 56 - 32, st["aim"], 16, "b", lh=1.35) + 28
        c.rect(x + 28, top + h - 28 - ah, w - 56, ah, fill=DARK, r=10)
        c.para(x + 44, top + h - 28 - ah + 14, w - 56 - 32, st["aim"], 16, "b", "#5EEAD4", lh=1.35)
    c.para(L, top + h + 20, 1300, d["note"], 15, "r", MUTED, lh=1.4)


DRAW = {"cover": draw_cover, "agenda": draw_agenda, "exec": draw_exec, "questions": draw_questions,
        "top10": draw_top10, "context": draw_context, "waterfall": draw_waterfall,
        "investment": draw_investment, "returns": draw_returns, "map": draw_map, "diverge": draw_diverge,
        "curves": draw_curves, "experiments": draw_experiments, "roadmap": draw_roadmap}


def lay_out(s: Slide) -> list[dict]:
    from .draw_appendix import DRAW_MORE
    c, top = frame(s)
    (DRAW.get(s.kind) or DRAW_MORE[s.kind])(c, s, top)
    return c.prims
