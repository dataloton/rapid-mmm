"""HTML: every slide as inline SVG drawn from the shared layout, with the
Inter weights it uses embedded as font subsets, so the page needs no
network and looks the same as the PDF. Prints to 1600 x 900 pages."""

from __future__ import annotations

import base64
import io
from html import escape

from ..i18n import active, t
from .draw import lay_out
from .layout import FONT_DIR, FONT_FILES, H, W, font_name, text_width
from .model import Report

# On screen a slide is as wide as the window, up to its designed 1600 px, and
# its SVG scales with it, so nothing reflows. Print keeps the designed size.
CSS = """@page{size:1600px 900px;margin:0}
body{margin:0;background:#E2E8F0}
.slide{width:100%;max-width:1600px;margin:clamp(8px,1.875vw,30px) auto;background:#fff;box-shadow:0 4px 24px #0f172a22;page-break-after:always;break-after:page}
.slide svg{display:block;width:100%;height:auto}
.phone{display:none}
@media screen and (max-width:599.98px){.phone{display:block;margin:0;padding:12px 16px 4px;font:14px/1.5 "Inter-r",sans-serif;color:#334155;text-align:center}}
@media print{body{background:#fff}.phone{display:none}.slide{width:1600px;height:900px;margin:0;box-shadow:none}.slide svg{width:1600px;height:900px}}"""


def _n(v: float) -> str:
    s = f"{v:.2f}".rstrip("0").rstrip(".")
    return "0" if s == "-0" else s


def start_x(p: dict) -> float:
    if p["anchor"] == "start":
        return p["x"]
    w = text_width(p["s"], p["w"], p["size"], p["ls"])
    return p["x"] - w if p["anchor"] == "end" else p["x"] - w / 2


def _style(p: dict) -> str:
    out = [f'fill="{p["fill"] or "none"}"' if "fill" in p else ""]
    if p.get("stroke"):
        out.append(f'stroke="{p["stroke"]}" stroke-width="{_n(p["sw"])}"')
        if p.get("dash"):
            out.append(f'stroke-dasharray="{" ".join(_n(x) for x in p["dash"])}"')
    if p.get("op", 1) != 1:
        out.append(f'opacity="{_n(p["op"])}"')
    return " ".join(o for o in out if o)


def _svg(prims: list[dict]) -> str:
    out = []
    for p in prims:
        kind = p["t"]
        if kind == "rect":
            r = f' rx="{_n(p["r"])}"' if p["r"] else ""
            out.append(f'<rect x="{_n(p["x"])}" y="{_n(p["y"])}" width="{_n(p["w"])}" height="{_n(p["h"])}"{r} '
                       f'{_style(p)}/>')
        elif kind == "line":
            cap = ' stroke-linecap="round"' if p["cap"] == "round" else ""
            out.append(f'<line x1="{_n(p["x1"])}" y1="{_n(p["y1"])}" x2="{_n(p["x2"])}" y2="{_n(p["y2"])}"{cap} '
                       f'{_style(dict(p, fill=None))}/>'.replace('fill="none" ', ""))
        elif kind == "circle":
            out.append(f'<circle cx="{_n(p["cx"])}" cy="{_n(p["cy"])}" r="{_n(p["r"])}" {_style(p)}/>')
        elif kind == "path":
            d = " ".join(c[0] + " ".join(_n(v) for v in c[1:]) for c in p["d"])
            out.append(f'<path d="{d}" {_style(p)}/>')
        elif kind == "text":
            ls = f' letter-spacing="{_n(p["ls"] * p["size"])}"' if p["ls"] else ""
            op = f' opacity="{_n(p["op"])}"' if p.get("op", 1) != 1 else ""
            # Browsers measure Inter about 2% wider than the font's own metrics, which
            # the layout (and the PDF) use: pin each line to the width the layout gave it.
            tl = text_width(p["s"], p["w"], p["size"], p["ls"])
            out.append(f'<text x="{_n(start_x(p))}" y="{_n(p["y"])}" font-family="{font_name(p["w"])}" '
                       f'font-size="{_n(p["size"])}" fill="{p["fill"]}"{ls}{op} textLength="{_n(tl)}" '
                       f'lengthAdjust="spacingAndGlyphs">{escape(p["s"], quote=False)}</text>')
    return "".join(out)


def font_faces(chars_by_weight: dict[str, set[str]]) -> str:
    """@font-face rules with each weight cut down to the characters it draws."""
    from fontTools import subset
    from fontTools.ttLib import TTFont
    rules = []
    for w in sorted(chars_by_weight):
        chars = chars_by_weight[w] | {" "}
        font = TTFont(str(FONT_DIR / FONT_FILES[w]), recalcTimestamp=False)
        opts = subset.Options()
        opts.hinting = False
        opts.layout_features = ["kern"]
        sub = subset.Subsetter(opts)
        sub.populate(text="".join(sorted(chars)))
        sub.subset(font)
        buf = io.BytesIO()
        font.save(buf)
        b64 = base64.b64encode(buf.getvalue()).decode("ascii")
        rules.append(f'@font-face{{font-family:"{font_name(w)}";src:url(data:font/ttf;base64,{b64}) '
                     f'format("truetype")}}')
    return "\n".join(rules)


def render_html(report: Report) -> str:
    with report.language():
        return _render(report)


def _render(report: Report) -> str:
    laid = [(s, lay_out(s)) for s in report.slides]
    # Shown above the slides on screens under 600 px, never in print.
    phone = t("report.phone")
    chars: dict[str, set[str]] = {"r": set(phone)}
    for _, prims in laid:
        for p in prims:
            if p["t"] == "text":
                chars.setdefault(p["w"], set()).update(p["s"])
    body = []
    for s, prims in laid:
        body.append(f'<section class="slide" data-kind="{s.kind}" data-rule="{escape(s.headline_rule)}">'
                    f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" '
                    f'role="img" aria-label="{escape(s.headline)}">{_svg(prims)}</svg></section>')
    title = escape(t("report.title", client=report.meta["client"]))
    return (f'<!doctype html><html lang="{active()}"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width, initial-scale=1"><title>{title}</title>'
            f"<style>{font_faces(chars)}\n{CSS}</style></head><body>\n"
            f'<p class="phone">{escape(phone)}</p>\n' + "\n".join(body) + "\n</body></html>\n")
