"""Layouts for the scenario slides and the appendix (stage 1b), after the
reference's visual system. Like ``draw``, they place only strings from the
slide model; geometry comes from its numbers. Most appendix slides share a
few generic layouts (table, scenario cards, bars, heatmap, panels, lines);
the region and channel deep-dive slides have their own."""

from __future__ import annotations

from ..i18n import t
from .draw import CW, DARK, INK, LINE, MUTED, MUTED2, SLATE, TEAL, L, R, foot, foot_height, legend
from .layout import Canvas, measure_lines, text_width
from .model import Slide
from .rules import GRADE_COLOUR

GREEN, RED, AMBER = "#15803D", "#B91C1C", "#B45309"
TONE = {"up": GREEN, "down": RED, "muted": MUTED, "warn": AMBER, None: INK}


def _bottom(s: Slide, pad: float = 14) -> float:
    """The lowest y content may use: above the footnotes and the footer."""
    return 848 - 6 - (foot_height(s) + pad if s.footnotes else 24)


def _fit(text: str, w: str, size: float, width: float, floor: float = 11, ls: float = 0.0) -> float:
    while size > floor and text_width(text, w, size, ls) > width:
        size -= 0.5
    return size


# ------------------------------------------------------------------ tables

BUSINESS_MIN_TEXT = 13   # the reference's smallest table type (its ranges); its tables are 15 px


def _min_text(s: Slide) -> float | None:
    """Table text on a business slide never goes below 13 px; the appendix
    may shrink further to fit."""
    return BUSINESS_MIN_TEXT if s.section == "business" else None


CHIP_ROOM = 32   # a grade chip (24) and the gap before the cell's text


def _has_chip(cell) -> bool:
    return cell.get("chip") is not None or bool(cell.get("chip_none"))


def _cell_lines(cell, width, size, bold=False):
    """Lines the cell's text takes, measured as it is drawn: in its own
    weight, and in the room its grade chip leaves."""
    if not cell.get("wrap"):
        return 1
    room = width - 20 - (CHIP_ROOM if _has_chip(cell) else 0)
    return measure_lines(cell["t"], "b" if bold else "r", size, room)


def table(c: Canvas, d: dict, x0: float, top: float, width: float, bottom: float,
          size: float = 16, min_text: float | None = None, compact: bool = False) -> float:
    """A table: ``columns`` [{"label", "w" (share of width), "align"}],
    ``rows`` [{"cells": [{"t", "sub", "tone", "chip", "bold", "wrap", "tag"}],
    "total", "muted", "band"}]. Shrinks the type when the rows don't fit.
    ``min_text`` (business slides: 13) is the smallest any of its text may
    get, headers and ranges included; without it the type shrinks to 10.
    ``compact`` uses the reference's tighter header row (under scenario cards).
    Returns the bottom of the table."""
    cols = d["columns"]
    widths = [col["w"] * width for col in cols]
    head = 14
    hp0, hp1 = (6, 8) if compact else (9, 11)
    floor = min_text or 10

    def sub_size(sz):
        return max(sz * 0.8, min_text or 0)

    while True:
        heights = []
        for r in d["rows"]:
            lines = max(_cell_lines(cl, widths[j], size, cl.get("bold") or r.get("total"))
                        for j, cl in enumerate(r["cells"]))
            sub = any(cl.get("sub") for cl in r["cells"])
            heights.append(max(lines * size * 1.3, size * 1.2 + (sub_size(size) * 1.3125 if sub else 0))
                           + size * 0.8)
        need = hp0 + head + hp1 + sum(heights)
        if top + need <= bottom or size <= floor:
            break
        size -= 0.5
    # A short table stretches its rows (up to 1.6x) instead of leaving the slide empty.
    room = bottom - top - (hp0 + head + hp1) - sum(heights)
    if room > 0 and d.get("stretch", True):
        k = min(1.6, 1 + room / sum(heights))
        heights = [h * k for h in heights]
    x = x0
    y = top
    for j, col in enumerate(cols):
        al = col.get("align", "start")
        tx = x + 10 if al == "start" else x + widths[j] - 10 if al == "end" else x + widths[j] / 2
        lab = col["label"].upper()
        hs = _fit(lab, "r", head, widths[j] - 14, min(head, min_text) if min_text else 9, 0.08)
        c.text(tx, y + hp0 + 12, lab, hs, "r", MUTED, al, ls=0.08)
        x += widths[j]
    y += hp0 + head + hp1
    c.line(x0, y, x0 + width, y, INK, 2)
    for r, rh in zip(d["rows"], heights):
        if r.get("total"):
            c.line(x0, y, x0 + width, y, INK, 2)
        if r.get("band"):
            c.rect(x0, y, width, rh, fill=r["band"])
        x = x0
        for j, (cl, col) in enumerate(zip(r["cells"], cols)):
            al = col.get("align", "start")
            wgt = "b" if cl.get("bold") or r.get("total") else "r"
            fill = TONE.get(cl.get("tone"), INK)
            if r.get("muted") and not cl.get("tone"):
                fill = MUTED
            inner = x + 10
            if _has_chip(cl):
                c.chip(inner, y + (rh - 24) / 2, cl.get("chip"), 24)
                inner += CHIP_ROOM
            if cl.get("wrap"):
                c.para(inner, y + 8, widths[j] - (inner - x) - 10, cl["t"], size, wgt, fill, lh=1.3)
            else:
                ss = sub_size(size)
                gap = size * 0.3 + ss * 1.0          # baseline to the range's baseline (1.1x at 0.8)
                base = y + rh / 2 + size * 0.36 - (gap / 2.2 if cl.get("sub") else 0)
                tx = inner if al == "start" else x + widths[j] - 10 if al == "end" else x + widths[j] / 2
                fs = _fit(cl["t"], wgt, size, widths[j] - (inner - x) - 10, max(11, min_text or 0))
                c.text(tx, base, cl["t"], fs, wgt, fill, al)
                if cl.get("tag"):
                    tag, tc = cl["tag"]
                    ts = max(12, min_text or 0)
                    tw = text_width(tag, "b", ts) + 12
                    tx2 = (tx + text_width(cl["t"], wgt, fs) + 8 if al == "start"
                           else tx - text_width(cl["t"], wgt, fs) - tw - 8)
                    c.rect(tx2, base - 14, tw, ts + 7, fill="#FEE2E2" if tc == RED else "#F1F5F9", r=4)
                    c.text(tx2 + 6, base, tag, ts, "b", tc)
                if cl.get("sub"):
                    c.text(tx, base + gap, cl["sub"], ss, "r", MUTED, al)
            x += widths[j]
        y += rh
        c.line(x0, y, x0 + width, y, LINE, 1)
    return y


def side_notes(c: Canvas, x, y, w, items, size=17):
    for head, txt in items:
        if head:
            c.text(x, y + 19, head, 19, "b", INK)
            y += 29
        y = c.para(x, y, w, txt, size, "r", SLATE, lh=1.45) + 16
    return y


def draw_table(c: Canvas, s: Slide, top: float):
    d = s.data
    side = d.get("side")
    width = CW if not side else CW * d.get("table_w", 0.64)
    below_h = 0.0
    if d.get("below"):   # measure the notes under the table so the table leaves room for them
        tmp = Canvas()
        below_h = 18 + sum(tmp.runs(0, 0, CW, [(h + " ", "b", INK), (t, "r", SLATE)], 15, lh=1.4) + 6
                           for h, t in d["below"])
    y = table(c, {**d, "stretch": not d.get("below")}, L, top, width, _bottom(s) - below_h, d.get("size", 16),
              _min_text(s))
    if side:
        side_notes(c, L + width + 36, top, CW - width - 36, side)
    if d.get("below"):
        y += 18
        for head, txt in d["below"]:
            y = c.runs(L, y, CW, [(head + " ", "b", INK), (txt, "r", SLATE)], 15, lh=1.4) + 6
    foot(c, s)


# --------------------------------------------------------------- scenarios

MOVE_ROW, FLAG_ROW = 22, 18


def _moves(c: Canvas, x, y, w, mv) -> float:
    """A card's biggest moves, down two columns as in the reference; a flag
    that doesn't fit beside its move goes on the line under it. One column
    only when a move's own label and change don't fit in half the card.
    Returns the height used."""
    def fits(lab, chg, col_w):
        return 14 + text_width(lab, "r", 14) + 5 + text_width(chg, "b", 14) + 4 <= col_w

    two = len(mv) > 1 and all(fits(lab, chg, w / 2) for lab, chg, _, _ in mv)
    half = (len(mv) + 1) // 2 if two else len(mv)
    mw = w / 2 if two else w
    tall = 0.0
    for col, items in enumerate((mv[:half], mv[half:])):
        my = y
        for lab, chg, tone, flag in items:
            mx = x + col * mw
            c.circle(mx + 4, my + 10, 2.5, fill=INK)
            c.text(mx + 14, my + 15, lab, 14, "r", INK)
            lx = mx + 14 + text_width(lab, "r", 14) + 5
            c.text(lx, my + 15, chg, 14, "b", TONE.get(tone, INK))
            if flag:
                fw = text_width(flag, "r", 11) + 10
                fx, fy = lx + text_width(chg, "b", 14) + 6, my + 2
                if fx + fw > mx + mw - 4:     # no room beside the move: under it
                    fx, fy = mx + 14, my + MOVE_ROW - 1
                    my += FLAG_ROW
                c.rect(fx, fy, fw, 17, fill="#FEE2E2", r=4)
                c.text(fx + 5, fy + 12, flag, 11, "r", RED)
            my += MOVE_ROW
        tall = max(tall, my - y)
    return tall


def _kpi_widths(kpis, inner) -> list[float]:
    """Column widths for a card's figures: each as wide as its label and
    range need on one line; when they can't all fit, the widest gives way
    (its label wraps), never below what its figure and range need."""
    gap = 16
    need = [max(text_width(lab, "r", 12), text_width(sub, "r", 12), text_width(val, "db", 24)) + gap
            for lab, val, sub, _ in kpis]
    floor = [max(text_width(sub, "r", 12), text_width(val, "db", 24)) + gap for _, val, sub, _ in kpis]
    if sum(need) <= inner:
        return [n + (inner - sum(need)) / len(need) for n in need]
    i = max(range(len(need)), key=lambda j: need[j])
    rest = sum(need) - need[i]
    if inner - rest >= floor[i]:
        need[i] = inner - rest
        return need
    return [inner / len(kpis)] * len(kpis)


def _card(c: Canvas, x, y, w, card, h_max=None, draw=True):
    """One scenario card; returns its height."""
    cv = c if draw else Canvas()
    # Sizes follow the reference's cards (24 px figures, 12 px labels, 13 px
    # model names), so the region table under them keeps its 15 px type.
    pad = 24
    inner = w - 2 * pad
    yy = y + 8 + 16
    cv.text(x + pad, yy + 20, card["name"], 24, "db", INK)
    yy += 30
    yy = cv.para(x + pad, yy, inner, card["sub"], 14, "r", MUTED, lh=1.35) + 10
    if card.get("infeasible"):
        yy = cv.para(x + pad, yy, inner, card["infeasible"], 16, "b", RED, lh=1.4) + 10
    else:
        hk = 0
        kx = x + pad
        for kw, (lab, val, sub, tone) in zip(_kpi_widths(card["kpis"], inner), card["kpis"]):
            ky = cv.para(kx, yy, kw - 10, lab, 12, "r", MUTED, lh=1.25)
            cv.text(kx, ky + 23, val, 24, "db", TONE.get(tone, INK))
            ky = cv.para(kx, ky + 28, kw - 10, sub, 12, "r", MUTED, lh=1.25)
            hk = max(hk, ky - yy)
            kx += kw
        yy += hk + 8
        if card.get("engines"):
            ew = inner / len(card["engines"])
            hh = 0
            for i, (name, val, col) in enumerate(card["engines"]):
                ex = x + pad + i * ew
                cv.circle(ex + 5, yy + 9, 4.5, fill=col)
                bot = cv.runs(ex + 14, yy, ew - 18, [(name + " ", "r", SLATE), (val, "b", INK)], 13, lh=1.3)
                hh = max(hh, bot - yy)
            yy += hh + 6
        if card.get("extra"):
            for lead, txt, tone in card["extra"]:
                yy = cv.runs(x + pad, yy, inner, [(lead + " ", "b", INK), (txt, "r", TONE.get(tone, SLATE))],
                             14, lh=1.35) + 4
            yy += 4
        cv.text(x + pad, yy + 15, t("scen.moves"), 15, "b", INK)
        yy += 22
        yy += _moves(cv, x + pad, yy, inner, card["moves"]) + 4
    h = yy - y + 12
    if h_max:
        h = max(h, h_max)
    return h


def draw_scenarios(c: Canvas, s: Slide, top: float):
    d = s.data
    cards = d["cards"]
    n = len(cards)
    w = (CW - 24 * (n - 1)) / n
    h = max(_card(c, 0, 0, w, cd, draw=False) for cd in cards)
    for i, cd in enumerate(cards):
        x = L + i * (w + 24)
        c.rect(x, top, w, h, fill="#F8FAFC", r=16)
        c.rect(x, top, w, 6, fill=cd["colour"], r=3)
        _card(c, x, top, w, cd)
    if d.get("table"):   # the reference's 14 px gap and tight header keep its rows at 15 px
        table(c, d["table"], L, top + h + 14, CW, _bottom(s), 15, _min_text(s), compact=True)
    elif d.get("changes"):
        grouped_bars(c, d["changes"], L, top + h + 22, CW, _bottom(s) - (top + h + 22))
    foot(c, s)


def grouped_bars(c: Canvas, ch: dict, x0, y0, w, h):
    """Spend change by channel, one small bar per scenario (vertical
    columns, a zero line, ticks in %)."""
    cats = ch["categories"]
    ser = ch["series"]
    legend(c, x0, y0 + 14, [(s["name"], s["colour"]) for s in ser], size=14)
    c.text(x0 + w, y0 + 14, ch["title"], 14, "r", MUTED, "end")
    gy0, gy1 = y0 + 30, y0 + h - 30
    lo, hi = ch["ymin"], ch["ymax"]

    def py(v):
        return gy0 + (hi - v) / (hi - lo) * (gy1 - gy0)
    gx0 = x0 + 50
    for t, lab in ch["ticks"]:
        c.line(gx0, py(t), x0 + w, py(t), LINE if t else INK, 1)
        c.text(gx0 - 8, py(t) + 5, lab, 13, "r", MUTED, "end")
    gw = (x0 + w - gx0) / len(cats)
    bw = min(18.0, (gw - 16) / len(ser))
    cid = None
    if bw > 2:
        # Bars bw - 2 wide on a bw pitch: PowerPoint's overlap is the space
        # between bars as a share of a bar, its gap the space between groups.
        cid = c.chart("column", (gx0, gy0, x0 + w - gx0, gy1 - gy0), ymin=lo, ymax=hi,
                      gap=(gw - len(ser) * bw + 2) / (bw - 2) * 100, overlap=-200 / (bw - 2), cats=list(cats),
                      series=[{"name": se["name"], "values": se["values"], "colour": se["colour"]} for se in ser])
    for i, cat in enumerate(cats):
        cx = gx0 + i * gw + gw / 2
        for j, se in enumerate(ser):
            v = se["values"][i]
            bx = cx - len(ser) * bw / 2 + j * bw
            ya, yb = sorted((py(0), py(v)))
            with c.marks(cid):
                c.rect(bx, ya, bw - 2, max(yb - ya, 1), fill=se["colour"])
        size = _fit(cat, "r", 13, gw - 4, 10)
        c.text(cx, gy1 + 20, cat, size, "r", SLATE, "middle")


# -------------------------------------------------------------------- bars

def hbars(c: Canvas, p: dict, x0, y0, w, bottom):
    """Horizontal bars with optional whiskers: ``rows`` [{"label", "value",
    "lo", "hi", "text", "colour", "chip", "marker"}], ``xmax``, ``ticks``."""
    rows = p["rows"]
    if p.get("title"):
        c.text(x0, y0 + 14, p["title"], 14, "r", MUTED, ls=0.08)
        y0 += 26
    lab_w = p.get("label_w", 210)
    gx0, gx1 = x0 + lab_w, x0 + w - p.get("text_w", 120)
    rh = min(46.0, (bottom - y0 - 30) / max(len(rows), 1))
    X = p["xmax"]

    def px(v):
        return gx0 + max(0.0, min(v, X)) / X * (gx1 - gx0)
    gy1 = y0 + rh * len(rows)
    for t, lab in p.get("ticks", []):
        c.line(px(t), y0, px(t), gy1, LINE, 1)
        c.text(px(t), gy1 + 20, lab, 13, "r", MUTED, "middle")
    if p.get("ref"):
        v, lab = p["ref"]
        c.line(px(v), y0 - 4, px(v), gy1, AMBER, 1.5, dash=[6, 4])
        c.text(px(v) + 4, y0 - 6, lab, 12, "r", AMBER)
    bh = min(20.0, rh * 0.5)
    # The bars as a native bar chart, below the whiskers and markers drawn
    # over them (z "first": the chart goes where its first bar is).
    cid = c.chart("bar", (gx0, y0, gx1 - gx0, gy1 - y0), ymin=0.0, ymax=X, gap=(rh - bh) / bh * 100, z="first",
                  cats=[r["label"] for r in rows],
                  series=[{"name": p.get("title", ""), "values": [max(0.0, min(r["value"], X)) for r in rows],
                           "colours": [r.get("colour", DARK) for r in rows],
                           "opacities": [r.get("opacity", 1.0) for r in rows]}]) if rows and bh > 0 else None
    for i, r in enumerate(rows):
        y = y0 + i * rh
        mid = y + rh / 2
        lx = x0
        if "chip" in r:
            c.chip(lx, mid - 11, r["chip"], 22)
            lx += 30
        c.text(lx, mid + 6, r["label"], _fit(r["label"], "sb", 16, gx0 - lx - 8), "sb", INK)
        col = r.get("colour", DARK)
        with c.marks(cid):
            c.rect(gx0, mid - bh / 2, max(px(r["value"]) - gx0, 1), bh, fill=col, r=3,
                   opacity=r.get("opacity", 1.0))
        if r.get("lo") is not None:
            c.line(px(r["lo"]), mid, px(r["hi"]), mid, INK, 2)
            for v in (r["lo"], r["hi"]):
                c.line(px(v), mid - 6, px(v), mid + 6, INK, 2)
        if r.get("marker") is not None:
            mx = px(r["marker"])
            c.line(mx, mid - bh / 2 - 4, mx, mid + bh / 2 + 4, INK, 3)
        tx = max(px(r["value"]), px(r["hi"]) if r.get("hi") is not None else 0) + 8
        c.text(tx, mid + 5, r["text"], 14, "b", INK)
    return gy1 + 30


def draw_hbars(c: Canvas, s: Slide, top: float):
    d = s.data
    panels = d["panels"]
    n = len(panels)
    side = d.get("side")
    avail = CW - (CW * 0.3 + 36 if side else 0)
    w = (avail - 40 * (n - 1)) / n
    for i, p in enumerate(panels):
        hbars(c, p, L + i * (w + 40), top, w, _bottom(s))
    if side:
        side_notes(c, L + avail + 36, top, CW * 0.3, side)
    foot(c, s)


# ----------------------------------------------------------------- heatmap

def draw_heatmap(c: Canvas, s: Slide, top: float):
    d = s.data
    if d.get("legend"):
        legend(c, L, top + 14, d["legend"], size=14)
        if d.get("legend_note"):
            c.text(R, top + 14, d["legend_note"], 14, "r", MUTED, "end")
        top += 30
    rows, cols = d["rows"], d["cols"]
    lab_w = d.get("label_w", 220)
    gx0 = L + lab_w
    gw = (R - gx0) / len(cols)
    bottom = _bottom(s) - 24
    rh = min(d.get("max_row_h", 52.0), (bottom - top - 30) / len(rows))
    every = d.get("label_every", 1)
    for j, cl in enumerate(cols):
        if cl and j % every == 0:
            c.text(gx0 + j * gw + (gw / 2 if every == 1 else 0), top + 18, cl, 14, "b" if every == 1 else "r",
                   INK if every == 1 else MUTED, "middle" if every == 1 else "start")
    y = top + 28
    for i, lab in enumerate(rows):
        c.text(L, y + rh / 2 + 6, lab, _fit(lab, "sb", 16, lab_w - 10), "sb", INK)
        for j, cell in enumerate(d["cells"][i]):
            gap = 3 if every == 1 else 0.6
            c.rect(gx0 + j * gw + gap / 2, y + gap / 2, gw - gap, rh - gap, fill=cell["fill"],
                   r=4 if every == 1 else 0)
            if cell.get("t"):
                c.text(gx0 + j * gw + gw / 2, y + rh / 2 + 6, cell["t"], 16, "b",
                       cell.get("ink", INK), "middle")
        y += rh
    foot(c, s)


# ------------------------------------------------------------------ panels

def _mini_bars(c: Canvas, x, y, w, h, b):
    vals = b["values"]
    mx = max(vals) or 1
    n = len(vals)
    bw = min(70.0, w / n - 18)
    gap = (w - n * bw) / (n + 1)
    cid = None
    if bw > 0 and gap > 0 and h > 44:
        cid = c.chart("column", (x + gap / 2, y + 22, n * (bw + gap), h - 44), ymin=0.0, ymax=float(mx),
                      gap=gap / bw * 100, cats=list(b["labels"]),
                      series=[{"name": "", "values": vals, "colour": b.get("colour", TEAL)}])
    for i, v in enumerate(vals):
        bx = x + gap + i * (bw + gap)
        bh = (h - 44) * v / mx
        with c.marks(cid):
            c.rect(bx, y + h - 22 - bh, bw, bh, fill=b.get("colour", TEAL), r=4)
        c.text(bx + bw / 2, y + h - 22 - bh - 6, b["texts"][i], 14, "b", INK, "middle")
        c.text(bx + bw / 2, y + h - 4, b["labels"][i], 13, "r", MUTED, "middle")


def draw_panels(c: Canvas, s: Slide, top: float):
    d = s.data
    ps = d["panels"]
    ncol = d.get("cols", len(ps))
    nrow = (len(ps) + ncol - 1) // ncol
    w = (CW - 24 * (ncol - 1)) / ncol
    h = (_bottom(s) - top - 20 * (nrow - 1)) / nrow
    if d.get("height"):
        h = min(h, d["height"])
    for k, p in enumerate(ps):
        x = L + (k % ncol) * (w + 24)
        y = top + (k // ncol) * (h + 20)
        c.rect(x, y, w, h, fill=p.get("fill", "#F8FAFC"), stroke=None if p.get("fill") else LINE, sw=1.5, r=14)
        yy = y + 22
        if p.get("chip") is not None:
            c.chip(x + 22, yy - 2, p["chip"], 26)
        tx = x + 22 + (36 if p.get("chip") is not None else 0)
        c.text(tx, yy + 20, p["title"], 21, "b", INK)
        yy += 34
        if p.get("big"):
            c.text(x + 22, yy + 40, p["big"], 40, "dxb", p.get("big_colour", TEAL))
            if p.get("big_sub"):
                c.text(x + 22 + text_width(p["big"], "dxb", 40) + 10, yy + 40, p["big_sub"], 15, "r", MUTED)
            yy += 54
        for ln in p.get("lines", []):
            if isinstance(ln, list):
                yy = c.runs(x + 22, yy, w - 44, [(ln[0] + " ", "b", INK), (ln[1], "r", SLATE)], 15,
                            lh=1.4) + 6
            else:
                yy = c.para(x + 22, yy, w - 44, ln, 15, "r", SLATE, lh=1.4) + 6
        if p.get("bars"):
            _mini_bars(c, x + 22, yy, w - 44, y + h - yy - 14, p["bars"])
    foot(c, s)


def draw_divider(c: Canvas, s: Slide, top: float):
    c.text(L, 330, s.kicker, 18, "b", "#5EEAD4", ls=0.18)
    c.para(L, 360, 1200, s.headline, 64, "dxb", "#FFFFFF", lh=1.08, role="title")
    c.para(L, 460, 1200, s.data.get("sub", ""), 24, "r", "#CBD5E1", lh=1.4)


# ------------------------------------------------------------------- lines

def line_chart(c: Canvas, p: dict, x0, y0, w, h):
    """``series`` [{"name", "colour", "x": [0..1], "y": [...], "sw"}],
    ``yticks`` [[v, label]], ``xticks`` [[0..1, label]], ``ymax``, optional
    ``band`` [x0, x1, label] (0..1)."""
    gx0, gx1, gy0, gy1 = x0 + 56, x0 + w - 10, y0 + 8, y0 + h - 30
    Y = p["ymax"]

    def px(v):
        return gx0 + v * (gx1 - gx0)

    def py(v):
        return gy1 - max(0.0, v) / Y * (gy1 - gy0)
    if p.get("band"):
        a, b, lab = p["band"]
        c.rect(px(a), gy0, px(b) - px(a), gy1 - gy0, fill="#FEF3C7")
        c.text(px(a) + 6, gy0 + 16, lab, 13, "b", "#92400E")
    for v, lab in p["yticks"]:
        c.line(gx0, py(v), gx1, py(v), LINE, 1)
        c.text(gx0 - 8, py(v) + 5, lab, 13, "r", MUTED, "end")
    for v, lab in p["xticks"]:
        c.text(px(v), gy1 + 20, lab, 13, "r", MUTED, "middle")
    cid = c.chart("xy", (gx0, gy0, gx1 - gx0, gy1 - gy0), xmin=0.0, xmax=1.0, ymin=0.0, ymax=Y,
                  series=[{"name": se.get("name", ""), "x": se["x"], "y": [max(0.0, v) for v in se["y"]],
                           "colour": se["colour"], "sw": se.get("sw", 2.0), "op": se.get("opacity", 1.0)}
                          for se in p["series"]])
    for se in p["series"]:
        with c.marks(cid):
            c.polyline([(px(a), py(b)) for a, b in zip(se["x"], se["y"])], se["colour"], se.get("sw", 2.0),
                       opacity=se.get("opacity", 1.0))


def draw_lines(c: Canvas, s: Slide, top: float):
    d = s.data
    if d.get("legend"):
        legend(c, L, top + 14, d["legend"], size=14)
        top += 30
    side = d.get("side")
    w = CW - (CW * 0.28 + 36 if side else 0)
    line_chart(c, d["plot"], L, top, w, _bottom(s) - top)
    if side:
        x = L + w + 36
        y = top
        for big, lab in side:
            c.text(x, y + 40, big, 40, "dxb", TEAL)
            y = c.para(x, y + 50, CW * 0.28, lab, 16, "r", SLATE, lh=1.35) + 18
    foot(c, s)


# ------------------------------------------------------- region & deep dive

def kpi_row(c: Canvas, x, y, w, kpis, size=34):
    kw = (w - 18 * (len(kpis) - 1)) / len(kpis)
    for i, (lab, val, sub) in enumerate(kpis):
        kx = x + i * (kw + 18)
        c.rect(kx, y, kw, 112, fill="#F8FAFC", r=12)
        c.text(kx + 18, y + 28, lab, 14, "r", MUTED)
        c.text(kx + 18, y + 28 + size + 4, val, _fit(val, "dxb", size, kw - 36, 20), "dxb", INK)
        c.text(kx + 18, y + 98, sub, _fit(sub, "r", 13, kw - 36, 10), "r", MUTED)
    return y + 112


def strip(c: Canvas, x, y, w, items):
    n = len(items)
    iw = (w - 16 * (n - 1)) / n
    tmp = Canvas()
    h = max(tmp.para(0, 0, iw - 28, t, 14, "r", lh=1.35) for _, t in items) + 46
    for i, (head, txt) in enumerate(items):
        ix = x + i * (iw + 16)
        c.rect(ix, y, iw, h, fill=DARK if i == n - 1 else "#F1F5F9", r=10)
        c.text(ix + 14, y + 22, head, 14, "xb", "#5EEAD4" if i == n - 1 else TEAL, ls=0.06)
        c.para(ix + 14, y + 32, iw - 28, txt, 14, "r", "#FFFFFF" if i == n - 1 else SLATE, lh=1.35)
    return y + h


def draw_region(c: Canvas, s: Slide, top: float):
    d = s.data
    y = kpi_row(c, L, top, CW, d["kpis"], 30) + 18
    st_h = 0
    tmp = Canvas()
    n = len(d["strip"])
    iw = (CW - 16 * (n - 1)) / n
    st_h = max(tmp.para(0, 0, iw - 28, t, 14, "r", lh=1.35) for _, t in d["strip"]) + 46
    bottom = _bottom(s) - st_h - 14
    lw = CW * 0.42
    c.text(L, y + 14, d["weekly_title"], 15, "b", INK)
    line_chart(c, d["weekly"], L, y + 22, lw, bottom - y - 22 - (60 if d.get("tests") else 0))
    if d.get("tests"):
        ty = bottom - 52
        c.text(L, ty + 14, t("region.tests"), 15, "b", INK)
        for k, line in enumerate(d["tests"][:2]):
            c.text(L, ty + 36 + k * 20, line, 14, "r", SLATE)
    bx = L + lw + 40
    c.text(bx, y + 14, d["bars_title"], 15, "b", INK)
    hbars(c, d["bars"], bx, y + 30, R - bx, bottom)
    strip(c, L, _bottom(s) - st_h, CW, d["strip"])
    foot(c, s)


def draw_deepdive(c: Canvas, s: Slide, top: float):
    d = s.data
    y = kpi_row(c, L, top, CW, d["kpis"], 30) + 16
    tmp = Canvas()
    n = len(d["strip"])
    iw = (CW - 16 * (n - 1)) / n
    st_h = max(tmp.para(0, 0, iw - 28, t, 14, "r", lh=1.35) for _, t in d["strip"]) + 46
    bottom = _bottom(s) - st_h - 14
    cw = (CW - 2 * 28) / 3
    # column 1: return by model, grade, return by region
    x = L
    c.text(x, y + 14, t("dive.by_model"), 15, "b", INK)
    yy = y + 26
    for name, val, col in d["by_model"]:
        c.circle(x + 6, yy + 12, 6, fill=col)
        c.text(x + 18, yy + 17, name, 15, "r", SLATE)
        c.text(x + cw, yy + 17, val, 15, "b", INK, "end")
        yy += 26
    yy += 6
    c.chip(x, yy, d["grade"], 26)
    # v0.12: the next heading starts below the chip as well as its text; with
    # an empty or one-line text the heading used to start inside the chip.
    yy = max(yy + 26, c.para(x + 36, yy + 2, cw - 36, d["grade_text"], 14, "r", SLATE, lh=1.35)) + 12
    if d.get("regions"):
        c.text(x, yy + 14, t("dive.by_region"), 15, "b", INK)
        yy += 24
        rw = cw / len(d["regions"])
        for i, (rg, v, fill) in enumerate(d["regions"]):
            c.rect(x + i * rw + 2, yy, rw - 4, 52, fill=fill, r=6)
            c.text(x + i * rw + rw / 2, yy + 20, rg, 12, "r", INK, "middle")
            c.text(x + i * rw + rw / 2, yy + 42, v, 16, "b", INK, "middle")
    elif d.get("regions_text"):
        c.text(x, yy + 14, t("dive.by_region"), 15, "b", INK)
        c.para(x, yy + 24, cw, d["regions_text"], 14, "r", SLATE, lh=1.35)
    # column 2: weekly spend by region, vendors, funnel
    x = L + cw + 28
    c.text(x, y + 14, d["weekly_title"], 15, "b", INK)
    wh = (bottom - y) * 0.45
    line_chart(c, d["weekly"], x, y + 22, cw, wh)
    lx = x
    for name, col in d["weekly_legend"]:
        c.circle(lx + 5, y + 22 + wh + 8, 5, fill=col)
        c.text(lx + 14, y + 22 + wh + 13, name, 12, "r", SLATE)
        lx += 18 + text_width(name, "r", 12) + 10
    vy = y + 22 + wh + 26
    if d.get("vendors"):
        table(c, {**d["vendors"], "stretch": False}, x, vy, cw, bottom - 22, 13)
    if d.get("funnel"):
        c.text(x, bottom - 6, d["funnel"], 13, "r", SLATE)
    # column 3: response curve
    x = L + 2 * (cw + 28)
    c.text(x, y + 14, t("dive.curve"), 15, "b", INK)
    p = d["curve"]
    line_chart(c, p, x, y + 22, cw, bottom - y - 22 - 60)
    tx = x + 56 + p["today"] * (cw - 66)
    c.line(tx, y + 30, tx, bottom - 90, TEAL, 1.5, dash=[4, 3])
    c.text(tx + 4, y + 42, p["today_label"], 12, "r", TEAL)
    c.para(x, bottom - 52, cw, d["curve_note"], 12, "r", MUTED, lh=1.3)
    strip(c, L, _bottom(s) - st_h, CW, d["strip"])
    foot(c, s)


def draw_breakdown(c: Canvas, s: Slide, top: float):
    """A1: base vs media per model (stacked bars), and media share by region."""
    d = s.data
    lw = CW * 0.45
    bottom = _bottom(s)
    n = len(d["models"])
    bw = 110.0
    gap = (lw - n * bw) / (n + 1)
    hh = bottom - top - 60
    cid = None
    if n and gap > 0:
        ms = d["models"]
        cid = c.chart("column", (L + gap / 2, top + 10, n * (bw + gap), hh), ymin=0.0, ymax=1.0,
                      gap=gap / bw * 100, stacked=True, cats=[m["name"] for m in ms],
                      series=[{"name": t("draw.series_media"), "values": [m["media"] for m in ms],
                               "colours": [m["colour"] for m in ms]},
                              {"name": t("draw.series_base"), "values": [1 - m["media"] for m in ms], "colour": "#CBD5E1"}])
    for i, m in enumerate(d["models"]):
        bx = L + gap + i * (bw + gap)
        mh = hh * m["media"]
        with c.marks(cid):
            c.rect(bx, top + 10, bw, hh - mh, fill="#CBD5E1")
            c.rect(bx, top + 10 + hh - mh, bw, mh, fill=m["colour"])
        c.text(bx + bw / 2, top + 10 + (hh - mh) / 2, m["base_text"], 15, "b", INK, "middle")
        c.text(bx + bw / 2, top + 10 + hh - mh / 2 + 6, m["media_text"], 15, "b", "#FFFFFF", "middle")
        c.text(bx + bw / 2, top + hh + 34, m["name"], _fit(m["name"], "sb", 15, bw + gap - 8), "sb", INK, "middle")
    x = L + lw + 40
    c.text(x, top + 14, d["regions_title"], 15, "b", INK)
    rs = d["regions"]
    rw = (R - x - 16 * (len(rs) - 1)) / max(len(rs), 1)
    for i, (share, name, sub) in enumerate(rs):
        rx = x + i * (rw + 16)
        c.rect(rx, top + 30, rw, 150, fill="#F8FAFC", r=12)
        c.text(rx + 18, top + 30 + 60, share, 40, "dxb", TEAL)
        c.text(rx + 18, top + 30 + 94, name, 17, "b", INK)
        c.text(rx + 18, top + 30 + 120, sub, 14, "r", MUTED)
    foot(c, s)


DRAW_MORE = {"table": draw_table, "scenarios": draw_scenarios, "hbars": draw_hbars,
             "heatmap": draw_heatmap, "panels": draw_panels, "divider": draw_divider,
             "lines": draw_lines, "region": draw_region, "deepdive": draw_deepdive,
             "breakdown": draw_breakdown}
