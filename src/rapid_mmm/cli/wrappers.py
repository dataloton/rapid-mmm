"""`rapid-mmm check`, `health`, `report`, `dashboard` and `server`: the
existing commands and one tool, behind the one name.

    rapid-mmm check CONFIG      the data check (rapid-mmm-diagnose)
    rapid-mmm health [MODEL]    how far to trust each loaded model (the get_model_health tool)
    rapid-mmm report RUN        the client report (rapid-mmm-report)
    rapid-mmm dashboard         the static dashboard (rapid-mmm-dashboard)
    rapid-mmm server            the server an AI app starts (rapid-mmm-server)

Nothing is computed here. Each subcommand reads its arguments, calls the
function the old command calls, and ends with what was made, where, and
the next step. The old commands stay installed.

Standard library only at import; each function loads what it runs.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from ..errors import Notice, UserFileNotFoundError, UserValueError
from ..i18n import LANG_HELP, LANGS_HELP, REPORT_LANG_HELP
from ..textfiles import write_text
from .common import end_block, missing_csv, parser

# The same as rapid_mmm.report.FORMATS, which this module can't import (it
# needs the report extra); a test holds the two equal.
REPORT_FORMATS = ("html", "pdf", "pptx")


# ---------------------------------------------------------------- what each one runs
# One function each, so a test can stand in for the work and check the
# subcommand alone.

def _diagnose(config: str, **kwargs) -> dict:
    from ..diagnose import diagnose
    return diagnose(config, **kwargs)


def _models(source: str | None):
    from ..dashboard import load_models
    return load_models(source)


def _report():
    from ..report import build_report, render
    return build_report, render


def _dashboard():
    from ..dashboard import build
    return build


def _left_off(sources: list[str | None]) -> list[str]:
    from ..dashboard import left_off
    return left_off(sources)


def _serve() -> None:
    from ..server import main
    main()


# ---------------------------------------------------------------- check

CHECK_NEXT = {
    "ready": "fit the model with the engine's fit command (rapid-mmm init prints one for each engine).",
    "ready with caution": ("weigh the findings above, then fit the model with the engine's fit command "
                           "(rapid-mmm init prints one for each engine)."),
    "not ready": "fix the blocking findings above, then run rapid-mmm check again.",
}


def run_check(config: str | Path, experiments: str | None = None, currency: str | None = None,
              readiness: str | None = None) -> dict:
    """The data check on a fit config, as diagnose_data answers it. Refuses a
    config, or a data file the config names, that isn't there. Prints nothing."""
    config = Path(config)
    if not config.is_file():
        raise UserFileNotFoundError(
            what=f"rapid-mmm check couldn't find the config {config}.",
            why="the data check reads a fit config, which names the data file and each column's role.",
            next_step="check the path, or write the configs for your data with: rapid-mmm init YOUR.csv")
    gone = missing_csv(config)
    if gone is not None:
        raise UserFileNotFoundError(
            what=f"the data file that {config} names is no longer there: {gone}",
            why="the config holds the data file's path as it was when the config was written, and the "
                "file has since been moved, renamed or deleted.",
            next_step="put the file back, or change csv_path in the config to where it is now, or write "
                      "the configs again with: rapid-mmm init NEW_PATH (same roles) --force")
    return _diagnose(str(config), experiments=experiments, currency=currency, readiness=readiness)


def main_check(argv: list[str] | None = None) -> int:
    p = parser("check", "Check a fit config's data before modelling: structure, anomalies, what the "
                        "data can and can't tell apart, and the readiness questionnaire. Exit status "
                        "1 when the data are not ready.",
               "rapid-mmm check rapid-mmm-models/configs/hb.json", extra="diagnose")
    p.add_argument("config", help="a fit config (any engine's), as rapid-mmm init writes them")
    p.add_argument("--experiments", help="the experiment registry's folder (default: beside the config's output)")
    p.add_argument("--currency", help="the currency, when the config doesn't set one")
    p.add_argument("--readiness", help="the readiness questionnaire (default: readiness.json next to the config)")
    p.add_argument("--out", help="a file to keep every check's detail in (JSON)")
    a = p.parse_args(argv)
    res = run_check(a.config, experiments=a.experiments, currency=a.currency, readiness=a.readiness)
    print("\n".join(res["summary"]))
    print()
    made = []
    if a.out:
        write_text(a.out, json.dumps(res, indent=1, default=str) + "\n")
        made.append(("Data check, every check", a.out))
    print(end_block(made, CHECK_NEXT[res["verdict"]],
                    nothing="nothing: the check only reads (add --out FILE to keep every check's detail)"))
    return 1 if res["verdict"] == "not ready" else 0


# ---------------------------------------------------------------- health

def main_health(argv: list[str] | None = None) -> int:
    p = parser("health", "How far to trust each loaded model: the verdict and warnings the "
                         "get_model_health tool gives, and for one model every check behind them.",
               "rapid-mmm health hb")
    p.add_argument("model", nargs="?", help="one model, by its name in models.json (default: every model)")
    p.add_argument("--models", help="export folder, folder with models.json, a models.json file, or "
                                    "name=folder pairs (default: MMM_MODELS / MMM_DATA_DIR / the "
                                    "bundled sample)")
    a = p.parse_args(argv)
    from ..evidence import forecast_warnings
    from ..models import left_out
    models = _models(a.models)
    if a.model is None:
        for name in models.names:
            health = models.model_health(name)
            print(f"{name}: {health['verdict']}")
            for warning in health["warnings"]:
                print(f"  - {warning}")
        next_step = "for every check behind a verdict: rapid-mmm health MODEL"
    else:
        health = models.model_health(a.model)            # an unknown name is refused with the loaded ones
        print(f"{a.model}: {health['verdict']}")
        # The no-media forecast can be the only reason for the verdict (issue 174).
        for line in (health["explanation"], *forecast_warnings(health.get("what_media_adds"))):
            print(f"  {line}")
        for check in health.get("checks") or []:
            print(f"  {check['status']}  {check['name']}: {check['message']}")
        for channel, warnings in (health.get("channel_warnings") or {}).items():
            for warning in warnings:
                print(f"  {channel}: {warning}")
        next_step = ("to see the models side by side: rapid-mmm dashboard, or ask your AI app to "
                     "compare and grade them")
    print()
    print(end_block([], next_step, nothing="nothing: health only reads",
                    left_out=left_out(models.unfitted) if a.model is None else None))
    return 0


# ---------------------------------------------------------------- report

def _refuse_text_numbers(run: Path) -> None:
    """Before the report is built: if the run file names weekly data and a
    fit config, the config's outcome and spend columns must hold plain
    numbers ("1,234.50" is refused, with the column and the value). A run
    file that can't be read this way is left to the report, which says so."""
    from .. import number_columns
    try:
        spec = json.loads(run.read_text(encoding="utf-8"))
        weekly, config = run.parent / spec["weekly_data"], run.parent / spec["config"]
        cfg = json.loads(config.read_text(encoding="utf-8"))
        if "coord_to_columns" in cfg:                          # a Meridian config
            cc = cfg["coord_to_columns"]
            columns = [cc["kpi"], *(cfg.get("media_spend_to_channel") or cc.get("media_spend") or [])]
        else:
            columns = [cfg["target_column"], *(cfg.get("channel_columns") or [])]
        if not weekly.is_file():
            return
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return
    number_columns.check_file(weekly, columns)


def main_report(argv: list[str] | None = None) -> int:
    p = parser("report", "Build the client report (HTML, PDF, PowerPoint) from a run file.",
               "rapid-mmm report report.json --out results/report", extra="report")
    p.add_argument("run", type=Path, nargs="?", help="the run file (report.json)")
    p.add_argument("--run", dest="run_flag", type=Path, metavar="RUN",
                   help="the run file, as the dashboard takes it (same as the first argument)")
    p.add_argument("--out", type=Path, default=Path("results/report"), help="output folder (default: results/report)")
    p.add_argument("--formats", default="html,pdf,pptx",
                   help="comma-separated: html, pdf, pptx (default: all three)")
    p.add_argument("--stem", default="report", help="file name without extension (default: report)")
    p.add_argument("--lang", help=REPORT_LANG_HELP)
    a = p.parse_args(argv)
    if a.run and a.run_flag and a.run != a.run_flag:
        raise UserValueError(
            what=f"two run files were given: {a.run} and --run {a.run_flag}.",
            why="the report is built from one run file.",
            next_step="give the run file once, either as the first argument or with --run.")
    run = a.run_flag or a.run
    if run is None:
        raise UserValueError(
            what="no run file was given.",
            why="the report is built from a run file (report.json) that names the models and data.",
            next_step="give one, for example: rapid-mmm report report.json")
    if not run.is_file():
        raise UserFileNotFoundError(
            what=f"the run file {run} isn't there.",
            why="the report is built from a run file (report.json) that names the models and data.",
            next_step="check the path. The sample's run file is the pattern: rapid-mmm doctor says "
                      "where the sample models are, and workspace.json beside them names the run "
                      "file (report_run).")
    formats = tuple(x.strip() for x in a.formats.split(",") if x.strip())
    unknown = [f for f in formats if f not in REPORT_FORMATS]
    if unknown or not formats:
        raise UserValueError(
            what=f"--formats {a.formats!r} can't be used" + (f": {', '.join(unknown)} isn't a format." if unknown else "."),
            why=f"the report is written as {', '.join(REPORT_FORMATS[:-1])} and {REPORT_FORMATS[-1]}.",
            next_step="give one or more of html, pdf and pptx, comma-separated: html,pdf,pptx is the default.")
    stem = a.stem.strip()
    if not stem or stem in (".", "..") or any(c in stem for c in "/\\:"):
        raise UserValueError(
            what=f"--stem {a.stem!r} can't be used.",
            why="the stem is the report files' name without an extension (report gives report.html, "
                "report.pdf and report.pptx), so it can't be empty or hold a folder.",
            next_step="give a plain name with --stem, and the folder with --out, for example: "
                      "rapid-mmm report report.json --out results/q4 --stem q4")
    _refuse_text_numbers(run)
    build_report, render = _report()
    rep = build_report(run, a.lang)
    written = render(rep, a.out, formats=formats, stem=stem)
    for note in rep.notes:
        print(f"Note: {note}")
    made = [(f"Report ({kind})", path) for kind, path in written.items() if kind != "json"]
    made += [("Slide model (json)", written["json"])] if "json" in written else []
    first = next((written[f] for f in formats if f in written), None)
    print(end_block(made, f"open {Path(first).resolve()} and read it through before it goes to a client."
                    if first else "read the slide model."))
    return 0


# ---------------------------------------------------------------- dashboard

def main_dashboard(argv: list[str] | None = None) -> int:
    p = parser("dashboard", "Build a static dashboard (one page, no server) from model exports.",
               "rapid-mmm dashboard --models rapid-mmm-models --out site")
    p.add_argument("--models", help="export folder, folder with models.json, a models.json file, or "
                                    "name=folder pairs (default: MMM_MODELS / MMM_DATA_DIR / the "
                                    "bundled sample)")
    p.add_argument("--out", default="site", help="output folder (default: site)")
    p.add_argument("--title", help="the page's title (default: Rapid MMM dashboard)")
    p.add_argument("--lang", help=LANG_HELP)
    p.add_argument("--langs", nargs="+", metavar="CODE", help=LANGS_HELP)
    p.add_argument("--dataset", nargs=3, action="append", metavar=("ID", "LABEL", "MODELS"),
                   help="add a dataset to a page with a dataset switcher (repeat for each); MODELS as "
                        "for --models. The page opens ?data=ID, default the first")
    p.add_argument("--run", help="a report run file (report.json): its models with the report's names, "
                                 "and its grades, experiments and readout checks")
    p.add_argument("--link", nargs=2, action="append", metavar=("TEXT", "HREF"),
                   help="a link to another page, under the subtitle (repeat for each); HREF relative to "
                        "this page (e.g. business-e/) or https")
    a = p.parse_args(argv)
    if sum(bool(x) for x in (a.models, a.dataset, a.run)) > 1:
        raise UserValueError(
            what="more than one of --models, --dataset and --run was given.",
            why="each says where the page's models come from, so only one can apply.",
            next_step="use one of --models, --dataset and --run.")
    told: list[str] = []
    page = _dashboard()(a.models, a.out, a.title,
                        [tuple(d) for d in a.dataset] if a.dataset else None, run=a.run,
                        links=[tuple(x) for x in a.link] if a.link else None, lang=a.lang, langs=a.langs, told=told)
    sources = [] if a.run else [d[2] for d in a.dataset] if a.dataset else [a.models]
    for line in told:                      # an outcome shown as a count, and how to settle it
        print(line)
    print(end_block([("Dashboard", page)],
                    f"open {Path(page).resolve()} in a browser: it is one file and needs no server.",
                    left_out=_left_off(sources)))
    return 0


# ---------------------------------------------------------------- server

def main_server(argv: list[str] | None = None) -> int:
    p = parser("server", "Start the rapid-mmm server, which an AI app talks to over standard input and "
                         "output. An app starts it itself once it is registered (rapid-mmm connect); "
                         "run it by hand only to see that it starts. It takes no arguments: the models "
                         "come from MMM_MODELS or MMM_DATA_DIR, or the bundled sample.",
               "rapid-mmm server")
    p.parse_args(argv)
    # Standard output is the protocol's channel, so this subcommand alone
    # prints nothing there, not even an end block: its one message, in the
    # usual three parts, goes to standard error.
    started = Notice(
        what="the rapid-mmm server has started and is waiting for an AI app on standard input.",
        why="an app starts the server itself and talks to it over standard input and output, so "
            "nothing more is printed here.",
        next_step="press Ctrl+C to stop it. To register it in an app: rapid-mmm connect")
    print(started.message, file=sys.stderr, flush=True)
    _serve()
    return 0
