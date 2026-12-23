"""rapid-mmm schedule: refit the models, and rebuild the report and dashboard,
on a schedule.

    rapid-mmm schedule add --run report.json          monthly, on day 1 at 06:00
    rapid-mmm schedule add --every weekly --at 18:30
    rapid-mmm schedule list
    rapid-mmm schedule remove NAME
    rapid-mmm schedule run NAME                       one refresh now, as the scheduler starts it

`add` works out what a refresh does (which fits, with which program and
flags, and where the report and dashboard go), shows it with the exact task
or crontab lines, asks, then keeps it in `schedules/<name>/schedule.json` in
the user folder and gives the scheduler one command that names that file.
`cli.schedulers` holds the two schedulers, `cli.refresh` one refresh.

Standard library only.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import sysconfig
from pathlib import Path

from .. import errors
from ..errors import UserFacingError, UserFileNotFoundError, UserRuntimeError, UserValueError
from ..textfiles import write_text
from . import connect, refresh, schedulers
from . import engine_setup as es
from .common import end_block, parser
from .wrappers import REPORT_FORMATS

ACTIONS = {"add": "set up a recurring refresh, or change one",
           "list": "the refreshes set up on this computer, and how the last run of each ended",
           "remove": "stop a recurring refresh; its logs are kept",
           "run": "one refresh now, the way the scheduler runs it"}
EVERY = {"monthly": "{m} {h} 1 * *", "weekly": "{m} {h} * * 1", "quarterly": "{m} {h} 1 1,4,7,10 *"}
NAME = re.compile(r"[A-Za-z0-9]([A-Za-z0-9._-]{0,38}[A-Za-z0-9])?")
# What a refresh sets itself, so --fit-args may not.
SET_BY_REFRESH = ("--out", "--config", "--model-dir")


# ---------------------------------------------------------------- seams the tests replace

def starts(python: str) -> None:
    """Refuse when `python`, started as a scheduler starts it (without this
    terminal's PYTHONPATH), can't run the refresh."""
    env = {k: v for k, v in os.environ.items() if k.upper() not in ("PYTHONPATH", "PYTHONHOME")}
    try:
        code = subprocess.run([python, "-P", "-c", f"import {schedulers.MODULE}"], env=env, timeout=120,
                              stdin=subprocess.DEVNULL, capture_output=True, check=False).returncode
    except (OSError, subprocess.TimeoutExpired):
        code = 1
    if code != 0:
        raise UserRuntimeError(
            what=f"{python} can't run rapid-mmm schedule on its own, so the scheduled refresh would never start.",
            why="a scheduler starts it without this terminal's settings, and rapid-mmm is only found through one of "
                "them here (PYTHONPATH), or an older rapid-mmm is installed in it.",
            next_step="install this version of rapid-mmm (rapid-mmm doctor shows how it is installed), then run "
                      "this again. Nothing was changed.")


def scripts_folder() -> Path:
    """Where this Python's installed commands are."""
    return Path(sysconfig.get_path("scripts"))


# ---------------------------------------------------------------- the schedules there are

def schedules_folder() -> Path:
    return errors.user_data_dir() / "schedules"


def known() -> list[str]:
    return sorted(p.parent.name for p in schedules_folder().glob("*/schedule.json"))


def find(name: str) -> Path:
    """The schedule file called `name`, or named by its path."""
    if name in known():
        return schedules_folder() / name / "schedule.json"
    path = Path(name)
    if path.name == "schedule.json" and path.is_file():
        return path
    there = known()
    raise UserValueError(
        what=f"there is no scheduled refresh called {name!r}.",
        why=(f"the ones on this computer are: {', '.join(there)}." if there else "none is set up on this computer."),
        next_step="use one of those names." if there else "set one up: rapid-mmm schedule add")


def _read(path: Path, what: str) -> dict:
    try:
        got = json.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        raise UserFileNotFoundError(
            what=f"{what} {path} isn't there.",
            why="a refresh reads it every time.",
            next_step="check the path, then run this again. Nothing was changed.") from None
    except (OSError, ValueError) as exc:
        raise UserValueError(
            what=f"{what} {path} can't be read as JSON ({exc}).",
            why="a refresh reads it every time.",
            next_step="fix the file, then run this again. Nothing was changed.") from None
    if not isinstance(got, dict):
        raise UserValueError(
            what=f"{what} {path} isn't a JSON object.",
            why="a refresh reads its settings by name.",
            next_step="fix the file, then run this again. Nothing was changed.")
    return got


# ---------------------------------------------------------------- what add was asked for

def expression(every: str | None, at: str | None, cron: str | None) -> str:
    """The schedule as a cron expression."""
    if cron is not None:
        if every or at:
            raise UserValueError(
                what="--cron was given together with --every or --at.",
                why="a cron expression already says how often and at what time.",
                next_step="use --cron alone, or --every and --at without it.")
        schedulers.parse(cron)
        return " ".join(cron.split())          # one line, whatever was typed between the fields
    time = re.fullmatch(r"(\d{1,2}):(\d{2})", at or "06:00")
    if not time or int(time[1]) > 23 or int(time[2]) > 59:
        raise UserValueError(
            what=f"--at {at!r} isn't a time of day.",
            why="it is read as hours and minutes on a 24-hour clock.",
            next_step="give it as HH:MM, for example --at 18:30")
    return EVERY[every or "monthly"].format(h=int(time[1]), m=int(time[2]))


def choose_name(asked: str | None, folder: Path) -> str:
    if asked is None:                          # "Acme UK" -> acme-uk
        slug = re.sub(r"[^a-z0-9]+", "-", folder.name.lower())[:40].strip("-")
        return slug or "refresh"
    if not NAME.fullmatch(asked):
        raise UserValueError(
            what=f"--name {asked!r} can't be used.",
            why="the name becomes a folder and a task, so it takes up to 40 letters, digits, dots, dashes and "
                "underscores, and starts and ends with a letter or digit.",
            next_step="choose another, for example --name acme-uk")
    return asked


def _pair(text: str, flag: str, example: str) -> tuple[str, str]:
    engine, sign, value = text.partition("=")
    if not sign or engine not in es.FIT or not value.strip():
        raise UserValueError(
            what=f"{flag} {text!r} can't be used.",
            why=f"it takes an engine ({', '.join(es.FIT)}), an equals sign and a value.",
            next_step=f"write it like this: {flag} {example}")
    return engine, value


def split_args(text: str) -> list[str]:
    """--fit-args' value as separate arguments. On Windows a backslash is
    part of a path, not an escape."""
    lex = shlex.shlex(text, posix=True, punctuation_chars=False)
    lex.whitespace_split, lex.commenters = True, ""
    if errors.platform_name() == "win32":
        lex.escape = ""
    try:
        return list(lex)
    except ValueError as exc:
        raise UserValueError(
            what=f"--fit-args {text!r} can't be split into arguments ({exc}).",
            why="a quote in it is opened and not closed.",
            next_step="close the quote, then run this again.") from None


def fit_args(given: list[str]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for text in given:
        engine, value = _pair(text, "--fit-args", '"hb=--draws 1000"')
        for word in split_args(value):
            flag = word.partition("=")[0]
            # argparse also takes the start of a flag, "--conf" for --config.
            if len(flag) > 2 and any(f.startswith(flag) for f in SET_BY_REFRESH):
                raise UserValueError(
                    what=f"--fit-args can't set {flag}.",
                    why="a refresh gives each fit its config and a work folder, so a failed fit never touches the "
                        "models you have.",
                    next_step="leave it out. To name another config or export folder, use --fit ENGINE CONFIG OUT.")
            out.setdefault(engine, []).append(word)
    return out


# ---------------------------------------------------------------- the fits

def chosen(models: Path, given: list[list[str]] | None) -> tuple[list[dict], list[str]]:
    """The fits to repeat, and what is left out and why. A refresh repeats a
    fit that worked once, so each needs its export."""
    fits, left_out = [], []
    if given:
        for engine, config, out in given:
            if engine not in es.FIT:
                raise UserValueError(
                    what=f"--fit names an engine rapid-mmm doesn't have: {engine!r}.",
                    why=f"its engines are {', '.join(es.FIT)}.",
                    next_step="give --fit an engine, its config and its export folder: "
                              "--fit hb configs/hb.json hb_fit")
            fits.append({"engine": engine, "config": str(Path(config).resolve()), "out": str(Path(out).resolve())})
    else:
        for engine in es.FIT:
            config, out = models / "configs" / f"{engine}.json", models / engine
            if (out / "model_info.json").is_file() and config.is_file():
                fits.append({"engine": engine, "config": str(config), "out": str(out)})
            elif config.is_file():
                left_out.append(f"{engine} (it has a config but was never fitted: fit it once, then run this again)")
    missing = [f["out"] for f in fits if not (Path(f["out"]) / "model_info.json").is_file()]
    if missing or not fits:
        raise UserFileNotFoundError(
            what=f"no fitted model was found in {', '.join(missing) or models}.",
            why="a refresh repeats fits that have worked once, with the same config and flags.",
            next_step="fit each model once by hand (docs/commands.md, init), then run this again. If your exports are "
                      "somewhere else, name the folder with --models, or each fit with --fit ENGINE CONFIG OUT.")
    outs = [os.path.normcase(f["out"]) for f in fits]
    if len(set(outs)) != len(outs):
        raise UserValueError(
            what="two of the fits write to the same folder.",
            why="the second would replace the first in every refresh.",
            next_step="give each --fit its own export folder.")
    return fits, left_out


def program(engine: str, envs: dict[str, Path], folder: Path, models: Path) -> tuple[str, Path | None]:
    """The engine's fit command in full, and the environment it is in (None:
    this one)."""
    name = es.FIT[engine] + (".exe" if errors.platform_name() == "win32" else "")
    places = [envs[engine]] if engine in envs else [folder / f".venv-{engine}", models.parent / f".venv-{engine}"]
    for env in places:
        found = es.env_python(env).with_name(name)
        if found.is_file():
            return str(found), env
    if engine not in envs and (scripts_folder() / name).is_file():
        if engine != "robyn":                  # Robyn runs in R
            errors.require_extra(engine, f"the scheduled {engine} fit")
        return str(scripts_folder() / name), None
    raise UserFileNotFoundError(
        what=f"the fit command for {engine} ({es.FIT[engine]}) wasn't found.",
        why=f"looked in {', '.join(map(str, places))}" + ("." if engine in envs else f" and {scripts_folder()}."),
        next_step=f"set the engine up in this folder with rapid-mmm setup {engine}, or name its environment with "
                  f"--env {engine}=FOLDER. Nothing was changed.")


def complete(fit: dict, envs: dict[str, Path], extra: dict[str, list[str]], folder: Path, models: Path) -> dict:
    """The fit with its program and arguments: what the last fit was told,
    as its export records it, then --fit-args."""
    if "csv_path" not in _read(Path(fit["config"]), "the fit config"):
        raise UserValueError(
            what=f"the fit config {fit['config']} names no csv_path.",
            why="a refresh watches that file for changes.",
            next_step="give a fit config, as rapid-mmm init writes it.")
    info = _read(Path(fit["out"]) / "model_info.json", "the export's")
    args: list[str] = []
    for flag, key in (("--outcome", "outcome"), ("--currency", "currency"), ("--model-name", "model_name")):
        if info.get(key) and not (flag == "--outcome" and fit["engine"] == "meridian"):
            args += [flag, str(info[key])]
    path, env = program(fit["engine"], envs, folder, models)
    if fit["engine"] == "robyn" and env is not None:      # R's reticulate needs the Python with nevergrad
        args += ["--python", str(es.env_python(env))]
    done = {**fit, "program": path, "args": [*args, *extra.get(fit["engine"], [])]}
    source, _ = refresh.derivations(refresh.csv_path(done, folder))
    if not source.is_file():
        raise UserFileNotFoundError(
            what=f"the data file {source} isn't there.",
            why=f"{fit['config']} names it, and a refresh watches it for changes.",
            next_step="put the file back, or run rapid-mmm init again with its new place. Nothing was changed.")
    return done


def check_run(run_file: Path, fits: list[dict]) -> None:
    """Refuse a report whose models or grades a refresh would leave behind."""
    run = _read(run_file, "the run file")
    errors.require_extra("report", "the scheduled report")
    ours = {os.path.normcase(os.path.realpath(f["out"])) for f in fits}

    def missing(exports: dict[str, Path], where: str) -> None:
        stale = [n for n, p in exports.items() if os.path.normcase(os.path.realpath(p)) not in ours]
        if stale:
            raise UserValueError(
                what=f"{where} uses models this refresh doesn't fit: {', '.join(stale)}.",
                why="once the data changes, the report would mix models of the new data and the old.",
                next_step="name every fit it uses with --fit ENGINE CONFIG OUT (once for each), or take those models "
                          "out of the file. Nothing was changed.")
    listed = run.get("models")
    if not isinstance(listed, dict) or not all(isinstance(m, dict) and m.get("export") for m in listed.values()):
        raise UserValueError(
            what=f"the run file {run_file} doesn't list its models and their exports.",
            why="the report is built from them (docs/commands.md, report).",
            next_step="fix the file, build the report once with rapid-mmm report, then run this again.")
    missing({n: run_file.parent / m["export"] for n, m in listed.items()}, run_file.name)
    if not run.get("grades"):
        return
    manifest = (run_file.parent / run["grades"]).parent / "grading.json"
    if not manifest.is_file():
        raise UserFileNotFoundError(
            what=f"{run_file.name} shows grades, and there is no {manifest}.",
            why="the grades of new models are worked out again, and grading.json lists the models and configs to grade.",
            next_step="add a grading.json there, or take \"grades\" out of the run file. Nothing was changed.")
    errors.require_extra("diagnose", "grading the refreshed models")
    from ..grading import load_manifest
    _, graded = load_manifest(manifest.parent)
    missing({n if key == "export" else f"{n} ({key})": Path(spec[key]) for n, spec in graded.items()
             for key in ("export", "uncalibrated", "backtest") if spec.get(key)}, "grading.json")


def kept_settings() -> dict[str, str]:
    """The settings a scheduled program wouldn't get from this terminal."""
    env = {n: os.environ[n] for n in refresh.KEPT_ENV if os.environ.get(n)}
    env["RAPID_MMM_HOME"] = str(errors.user_data_dir())
    if errors.platform_name() != "win32" and os.environ.get("PATH"):       # cron's own PATH has no R or uv
        env["PATH"] = os.environ["PATH"]
    return env


# ---------------------------------------------------------------- shown, then asked

def _indent(text: str) -> str:
    return "\n".join("    " + line for line in text.splitlines())


def confirm(question: str, yes: bool) -> bool:
    if yes:
        return True
    if connect.interactive():
        try:
            return connect.ask(f"{question} [y/N]: ").lower() in ("y", "yes")
        except EOFError:                       # Windows calls its null device a terminal
            print()
    raise UserValueError(
        what="rapid-mmm schedule needs a yes before it changes your computer's scheduler, and there is nobody to ask.",
        why="it was started by another program, not typed in a terminal.",
        next_step="add --yes to make the change shown above, or --print-only to only see it. Nothing was changed.")


def python() -> str:
    """This Python; on Windows the one that opens no window."""
    quiet = Path(sys.executable).with_name("pythonw.exe")
    return str(quiet) if errors.platform_name() == "win32" and quiet.is_file() else sys.executable


def limits() -> str:
    if errors.platform_name() == "win32":
        return ("It runs while you are logged on. A start missed because the computer was off is made up once it is "
                "back on.")
    mac = (" On macOS, cron may need Full Disk Access (System Settings, Privacy & Security) to read a project in "
           "Documents, Desktop or Downloads.") if errors.platform_name() == "darwin" else ""
    return f"cron doesn't make up a start missed while the computer was off or asleep.{mac}"


def _now(sched, print_only: bool) -> str | None:
    try:
        return sched.now()
    except UserFacingError as exc:
        if not print_only:
            raise
        print(f"Note: {exc.what}")
        return None


def add(argv: list[str]) -> int:
    p = parser("schedule add", "Set up a recurring refresh: when the data file has changed, fit the models again; "
                               "then rebuild the report and the dashboard. Shows the exact change and asks before "
                               "making it.",
               "rapid-mmm schedule add --every monthly --run report.json --print-only", anchor="schedule")
    p.add_argument("--every", choices=list(EVERY), help="how often (default: monthly, on day 1; weekly is Mondays)")
    p.add_argument("--at", metavar="HH:MM", help="the time of day, by this computer's clock (default 06:00)")
    p.add_argument("--cron", metavar="EXPR", help='instead of those two, a cron expression, e.g. "0 6 * * 1-5"')
    p.add_argument("--run", metavar="FILE", help="the report's run file; without one, only the dashboard is rebuilt")
    p.add_argument("--models", default="rapid-mmm-models", metavar="FOLDER",
                   help="the folder rapid-mmm init made (default: rapid-mmm-models)")
    p.add_argument("--fit", nargs=3, action="append", metavar=("ENGINE", "CONFIG", "OUT"),
                   help="a fit to repeat, for exports that aren't laid out as init does; once for each")
    p.add_argument("--fit-args", action="append", default=[], metavar="ENGINE=ARGS",
                   help='more flags for one engine\'s fit, e.g. "hb=--draws 1000"')
    p.add_argument("--env", action="append", default=[], metavar="ENGINE=FOLDER",
                   help="an engine's environment (default: .venv-<engine>, as rapid-mmm setup makes it)")
    p.add_argument("--out", default="results", metavar="FOLDER",
                   help="where report/ and dashboard/ go (default: results)")
    p.add_argument("--name", help="the schedule's name (default: this folder's name)")
    p.add_argument("--skip-check", action="store_true", help="fit without running the data check first")
    p.add_argument("--print-only", action="store_true", help="show what would change and change nothing")
    p.add_argument("--yes", action="store_true", help="make the change without asking")
    a = p.parse_args(argv)

    folder = Path.cwd().resolve()
    cron = expression(a.every, a.at, a.cron)
    name = choose_name(a.name, folder)
    models = Path(a.models).resolve()
    fits, left_out = chosen(models, a.fit)
    extra = fit_args(a.fit_args)
    envs = {e: Path(v).resolve() for e, v in (_pair(t, "--env", "hb=.venv-hb") for t in a.env)}
    unused = sorted((set(extra) | set(envs)) - {f["engine"] for f in fits})
    if unused:
        raise UserValueError(
            what=f"--fit-args or --env names {', '.join(unused)}, which this refresh doesn't fit.",
            why=f"it fits: {', '.join(f['engine'] for f in fits)}.",
            next_step="leave that out, or fit the engine once first. Nothing was changed.")
    fits = [complete(f, envs, extra, folder, models) for f in fits]
    run_file = Path(a.run).resolve() if a.run else None
    if run_file:
        check_run(run_file, fits)
    else:
        left_out.append("the client report (it needs a run file: add --run report.json)")

    home = schedules_folder() / name
    spec_file = home / "schedule.json"
    old = _read(spec_file, "the schedule") if spec_file.is_file() else None
    if old and old.get("folder") != str(folder) and a.name is None:
        raise UserValueError(
            what=f"there is already a scheduled refresh called {name}, for another folder: {old.get('folder')}.",
            why="the name comes from the folder's name, and these two share it.",
            next_step="give this one its own name with --name. Nothing was changed.")
    out = Path(a.out).resolve()
    spec = {"version": 1, "name": name, "folder": str(folder), "cron": cron, "models": str(models), "fits": fits,
            "run": str(run_file) if run_file else None, "out": str(out), "check_data": not a.skip_check,
            "env": kept_settings()}
    command = [python(), "-P", "-m", schedulers.MODULE, "run", str(spec_file)]
    starts(command[0])
    sched = schedulers.scheduler(name)
    definition = sched.definition(cron, command, str(folder), f"rapid-mmm: refresh {name}, {schedulers.words(cron)}.")
    now = _now(sched, a.print_only)

    print(f"Refresh {name}: {schedulers.words(cron)}, from {folder}")
    print(limits())
    if old == spec and sched.same(now, definition):
        print(f"{sched.label} already has it, as it would be set up.\n")
        print(end_block([], "rapid-mmm schedule list shows how the last run ended", left_out=left_out,
                        nothing="nothing: it was already scheduled"))
        return 0
    if old and old.get("folder") != str(folder):
        print(f"This replaces the refresh called {name} that was set up for {old.get('folder')}.")
    print("\nWhen the data file has changed, it fits:")
    for f in fits:
        print(f"    {es.shown([f['program'], '--config', f['config'], '--out', f['out'], *f['args']])}")
    print("Each fit is made in a work folder and put in place only when the whole refresh has worked.")
    done = json.loads((home / "state.json").read_text(encoding="utf-8")) if (home / "state.json").is_file() else {}
    if not {f["out"] for f in fits} <= set((done.get("success") or {}).get("fits") or {}):
        print("The first refresh fits every model, since there is no earlier one to compare the data with.")
    print("Every time, it rebuilds:")
    if run_file:
        for kind in REPORT_FORMATS:
            print(f"    {out / 'report' / f'report.{kind}'}, from {run_file}")
    print(f"    {out / 'dashboard' / 'index.html'}")
    print(f"Each run's log and summary go in: {home / 'runs'}")
    print(f"\n{sched.label}, {sched.where}, now:")
    print(_indent(now or "(not there)"))
    print("After:")
    print(_indent(definition))
    print("The command:")
    print(_indent(sched.shown()))
    print(f"What a refresh does is kept in: {spec_file}\n")

    if a.print_only:
        print(end_block([], "run it without --print-only to set it up", nothing="nothing: --print-only",
                        left_out=left_out))
        return 0
    if not confirm("Update this scheduled refresh?" if old else "Set up this scheduled refresh?", a.yes):
        print(end_block([], "run it again and answer y", nothing="nothing: you answered no"))
        return 0

    before = spec_file.read_bytes() if spec_file.is_file() else None
    home.mkdir(parents=True, exist_ok=True)
    write_text(spec_file, json.dumps(spec, indent=2) + "\n")
    try:
        made = sched.apply(definition, home)
    except BaseException:
        if before is None:
            spec_file.unlink(missing_ok=True)
        else:
            spec_file.write_bytes(before)
        raise
    print(end_block([(f"Scheduled refresh {name} ({schedulers.words(cron)})", spec_file), *made],
                    f"try it once now, without waiting: rapid-mmm schedule run {name}", left_out=left_out))
    return 0


# ---------------------------------------------------------------- list, remove, run

def _cut_off(home: Path) -> str | None:
    """What to say when a refresh is running, or was stopped before it could
    put its changes back."""
    if not (home / "lock").is_file():
        return None
    try:
        with refresh.only_one(home):
            if not (home / "undo.json").is_file():
                return None
    except UserFacingError:
        return "A refresh is running now."
    return ("A refresh was stopped part-way, so some models or pages may be new and others old. Before you use or "
            f"change them, run rapid-mmm schedule run {home.name}, which puts them right.")


def show(argv: list[str]) -> int:
    parser("schedule list", "The recurring refreshes set up on this computer, and how the last run of each ended.",
           "rapid-mmm schedule list", anchor="schedule").parse_args(argv)
    names = known()
    if not names:
        print("No refresh is scheduled on this computer.\n")
        print(end_block([], "set one up from your project's folder: rapid-mmm schedule add",
                        nothing="nothing: this only lists"))
        return 0
    for name in names:
        home = schedules_folder() / name
        try:
            spec = _read(home / "schedule.json", "the schedule")
            print(f"{name}: {schedulers.words(spec['cron'])}")
            print(f"  Project: {spec['folder']}")
            state = _read(home / "state.json", "the state") if (home / "state.json").is_file() else {}
            last = state.get("last_run")
            print(f"  Last run: {last['when']}, {last['line']}. Summary: {last['summary']}" if last
                  else "  Last run: not run yet")
            cut_off = _cut_off(home)
            if cut_off:
                print(f"  {cut_off}")
            sched = schedulers.scheduler(name)
            if sched.now() is None:
                print(f"  It won't run: {sched.label} no longer has it. Run rapid-mmm schedule add again in its "
                      f"folder, or rapid-mmm schedule remove {name}")
        except UserFacingError as exc:         # one that can't be read doesn't hide the others
            print(f"{name}: {exc.what}")
        except (KeyError, TypeError):
            print(f"{name}: {home / 'schedule.json'} isn't complete. Run rapid-mmm schedule add again in its folder")
    print()
    print(end_block([], "run one now with rapid-mmm schedule run NAME, or stop one with rapid-mmm schedule remove NAME",
                    nothing="nothing: this only lists"))
    return 0


def remove(argv: list[str]) -> int:
    p = parser("schedule remove", "Stop a recurring refresh. Shows the exact change and asks before making it. The "
                                  "models, report, dashboard and logs are kept.",
               "rapid-mmm schedule remove acme-uk", anchor="schedule")
    p.add_argument("name", help="its name, as rapid-mmm schedule list shows it")
    p.add_argument("--print-only", action="store_true", help="show what would change and change nothing")
    p.add_argument("--yes", action="store_true", help="make the change without asking")
    a = p.parse_args(argv)
    if a.name not in known():
        find(a.name if not a.name.endswith(".json") else Path(a.name).stem)
    home = schedules_folder() / a.name
    sched = schedulers.scheduler(a.name)
    now = _now(sched, a.print_only)
    print(f"{sched.label}, {sched.where}, now:")
    print(_indent(now or "(not there)"))
    if now is not None:
        print("The command that removes it:")
        print(_indent(sched.shown(removing=True)))
    print(f"Also removed: {home / 'schedule.json'}, and what it knows of earlier runs.")
    print(f"Kept: your models, report and dashboard, and the logs in {home / 'runs'}\n")
    if a.print_only:
        print(end_block([], "run it without --print-only to remove it", nothing="nothing: --print-only"))
        return 0
    if not confirm(f"Remove the scheduled refresh {a.name}?", a.yes):
        print(end_block([], "run it again and answer y", nothing="nothing: you answered no"))
        return 0
    with refresh.only_one(home):               # never under a refresh that is running
        refresh.Undo(home).put_back()          # while the schedule is still there, should it fail
        made = sched.remove(home) if now is not None else []
        refresh.forget(home)
    print(f"Removed: the scheduled refresh {a.name}")
    print(end_block(made, f"its logs are in {home / 'runs'}; delete that folder if you don't need them"
                    if (home / "runs").is_dir() else "rapid-mmm schedule add sets up another"))
    return 0


def run_now(argv: list[str]) -> int:
    p = parser("schedule run", "One refresh now, the way the scheduler runs it: fits if the data file changed, then "
                               "rebuilds the report and the dashboard. If anything fails, everything is put back.",
               "rapid-mmm schedule run acme-uk", anchor="schedule")
    p.add_argument("name", help="the schedule's name, or its schedule.json")
    p.add_argument("--force", action="store_true", help="fit even when the data hasn't changed")
    a = p.parse_args(argv)
    path = find(a.name)
    spec = _read(path, "the schedule")
    summary = refresh.refresh(path, force=a.force)
    out = Path(spec["out"])
    made = [("Report", out / "report" / "report.pdf")] if spec.get("run") else []
    print()
    print(end_block([*made, ("Dashboard", out / "dashboard" / "index.html"), ("What refreshed", summary)],
                    "open the report" if made else "open the dashboard"))
    return 0


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] in ("-h", "--help"):
        does = "\n".join(f"  rapid-mmm schedule {name:<7} {text}" for name, text in ACTIONS.items())
        parser("schedule", "Refresh the models, report and dashboard on a schedule (Task Scheduler on Windows, cron "
                           f"on macOS and Linux).\n\n{does}\n\nAdd --help to any of them for its arguments.",
               "rapid-mmm schedule add --run report.json --print-only").print_help()
        return 0
    if argv[0] not in ACTIONS:
        raise UserValueError(
            what=f"rapid-mmm schedule can't {argv[0]!r}.",
            why=f"it takes one of: {', '.join(ACTIONS)}.",
            next_step="run rapid-mmm schedule --help for what each does.")
    return {"add": add, "list": show, "remove": remove, "run": run_now}[argv[0]](argv[1:])


if __name__ == "__main__":                     # what the scheduler starts
    from rapid_mmm import commands
    sys.argv = ["rapid-mmm", "schedule", *sys.argv[1:]]
    commands.rapid_mmm()                       # a failure exits with status 1 there
