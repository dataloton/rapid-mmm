"""rapid-mmm-report: build the client report from a run file.

    rapid-mmm-report data/business_e/report.json --out results/report --formats html,pdf

Writes <stem>.json (the slide model) beside each format. The default out
folder is git-ignored (results/report/).
"""

from __future__ import annotations

import argparse
from pathlib import Path

from ..errors import user_message
from ..i18n import REPORT_LANG_HELP
from . import build_report, render


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description="Build the client report (HTML, PDF) from a run file.")
    p.add_argument("run", type=Path, nargs="?", help="the run file (report.json)")
    # The design doc and the dashboard spell it --run; both forms work.
    p.add_argument("--run", dest="run_flag", type=Path, metavar="RUN",
                   help="the run file, as the dashboard takes it (same as the positional argument)")
    p.add_argument("--out", type=Path, default=Path("results/report"), help="output folder")
    p.add_argument("--formats", default="html,pdf,pptx", help="comma-separated: html, pdf, pptx")
    p.add_argument("--stem", default="report", help="file name without extension")
    p.add_argument("--lang", help=REPORT_LANG_HELP)
    a = p.parse_args(argv)
    if a.run and a.run_flag and a.run != a.run_flag:
        p.error(user_message(
            what=f"two run files were given: {a.run} and --run {a.run_flag}.",
            why="the report is built from one run file.",
            next_step="give the run file once, either as the first argument or with --run."))
    run = a.run_flag or a.run
    if run is None:
        p.error(user_message(
            what="no run file was given.",
            why="the report is built from a run file (report.json) that names the models and data.",
            next_step="give one, e.g. rapid-mmm-report --run report.json."))
    formats = tuple(x.strip() for x in a.formats.split(",") if x.strip())
    rep = build_report(run, a.lang)
    written = render(rep, a.out, formats=formats, stem=a.stem)
    for k, v in written.items():
        print(f"{k}: {v.as_posix()}")
    for n in rep.notes:
        print(f"note: {n}")


if __name__ == "__main__":
    main()
