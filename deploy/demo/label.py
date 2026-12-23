"""Mark the demo's built pages as a synthetic sample (demo build only).

Run in the image's build stage after the dashboard and report are written:

    python label.py /site

Adds one line at the top of the dashboard (index.html), above the report's
first slide (report/report.html) and across the top of the PDF's first page
(report/report.pdf). The package's own pages are unchanged. Stops the build
if a page doesn't have the shape this expects, rather than ship it unlabelled.
"""
from __future__ import annotations

import html
import io
import sys
from pathlib import Path

LABEL = "Demo: business F is a synthetic sample, not a real client's data."

BANNER = (
    '<p role="note" style="margin:0;padding:8px 16px;background:#fff3cd;color:#3d2e00;'
    'border-bottom:1px solid #e0c36b;font:600 15px/1.4 system-ui,sans-serif;text-align:center">'
    f"{html.escape(LABEL)}</p>"
)


def label_html(page: Path) -> None:
    text = page.read_text(encoding="utf-8")
    if html.escape(LABEL) in text:
        return
    if text.count("<body>") != 1:
        raise SystemExit(f"label.py: expected one <body> in {page}, found {text.count('<body>')}")
    page.write_text(text.replace("<body>", "<body>\n" + BANNER, 1), encoding="utf-8", newline="\n")


def label_pdf(path: Path) -> None:
    from pypdf import PdfReader, PdfWriter
    from reportlab.pdfgen import canvas

    writer = PdfWriter(clone_from=path)
    first = writer.pages[0]
    width, height = float(first.mediabox.width), float(first.mediabox.height)
    band = 40.0
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(width, height))
    c.setFillColorRGB(1.0, 0.953, 0.804)          # #fff3cd, as in the HTML
    c.rect(0, height - band, width, band, stroke=0, fill=1)
    c.setFillColorRGB(0.239, 0.18, 0.0)           # #3d2e00
    c.setFont("Helvetica-Bold", 20)
    c.drawCentredString(width / 2, height - band + 13, LABEL)
    c.save()
    buf.seek(0)
    first.merge_page(PdfReader(buf).pages[0])
    with open(path, "wb") as f:
        writer.write(f)


def main(argv: list[str]) -> None:
    site = Path(argv[1] if len(argv) > 1 else "/site")
    label_html(site / "index.html")
    label_html(site / "report" / "report.html")
    label_pdf(site / "report" / "report.pdf")
    print(f"Labelled {site}: index.html, report/report.html, report/report.pdf")


if __name__ == "__main__":
    main(sys.argv)
