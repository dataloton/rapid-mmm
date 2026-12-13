"""rapid-mmm-report: build the client report from a run file.

    rapid-mmm-report data/business_e/report.json --out results/report --formats html,pdf

Writes <stem>.json (the slide model) beside each format. The default out
folder is git-ignored (results/report/).
"""

from __future__ import annotations

import argparse
from pathlib import Path

from . import build_report, render


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description="Build the client report (HTML, PDF) from a run file.")
    p.add_argument("run", type=Path, help="the run file (report.json)")
    p.add_argument("--out", type=Path, default=Path("results/report"), help="output folder")
    p.add_argument("--formats", default="html,pdf", help="comma-separated: html, pdf")
    p.add_argument("--stem", default="report", help="file name without extension")
    a = p.parse_args(argv)
    formats = tuple(x.strip() for x in a.formats.split(",") if x.strip())
    rep = build_report(a.run)
    written = render(rep, a.out, formats=formats, stem=a.stem)
    for k, v in written.items():
        print(f"{k}: {v.as_posix()}")
    for n in rep.notes:
        print(f"note: {n}")


if __name__ == "__main__":
    main()
