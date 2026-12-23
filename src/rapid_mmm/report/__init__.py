"""The client report: one slide model rendered as HTML and PDF (stage 1),
PowerPoint (stage 3) and an interactive planner (stage 4).

    from rapid_mmm.report import build_report, render
    rep = build_report("data/business_e/report.json")
    render(rep, "out/report", formats=("html", "pdf", "pptx"))

Needs the ``report`` extra (reportlab, pypdf, fonttools, pandas,
python-pptx). The MCP server never imports this package.
"""

from __future__ import annotations

from pathlib import Path

from . import business
from .data import load
from .model import Report
from ..textfiles import write_text


def build_report(run_path: str | Path) -> Report:
    inp = load(run_path)
    slides, notes = business.build(inp)
    for i, s in enumerate(slides, 1):
        s.data["page"] = str(i)
    meta = {"client": inp.run["client"], "models": list(inp.models),
            "left_out": inp.left_out, "margin": inp.margin, "currency": inp.currency}
    return Report(meta, slides, notes)


FORMATS = ("html", "pdf", "pptx")


def render(report: Report, out_dir: str | Path, formats=FORMATS, stem: str = "report") -> dict:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    written = {}
    write_text(out / f"{stem}.json", report.to_json())
    written["json"] = out / f"{stem}.json"
    if "html" in formats:
        from .html import render_html
        p = out / f"{stem}.html"
        write_text(p, render_html(report))
        written["html"] = p
    if "pdf" in formats:
        from .pdf import render_pdf
        p = out / f"{stem}.pdf"
        render_pdf(report, p)
        written["pdf"] = p
    if "pptx" in formats:
        from .powerpoint import render_pptx
        p = out / f"{stem}.pptx"
        render_pptx(report, p)
        written["pptx"] = p
    return written
