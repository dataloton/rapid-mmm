"""One refresh, as `rapid-mmm schedule run` and the scheduler start it.

1. Compare each fit's data file with the last successful refresh, by its
   fingerprint (`export_common.data_fingerprint`).
2. Where it changed: rebuild the copies `rapid-mmm init` derived from it,
   check the data, and run each fit command into a work folder.
3. Put the new models in place, grade them if the run file has grades, and
   build the report and the dashboard. The report is skipped, and the
   summary says so, when the outcome is a count (issue 153).

Only a refresh that gets to the end keeps anything. Every change to a live
file goes through `Undo`, which records it on disk first, so a failure puts
back the models, grades, report and dashboard that were there, and so does
the next refresh after a power cut. A fit that finished is kept in the work
folder, so trying again on the same data and config doesn't repeat it.

Each refresh leaves `log.txt` (everything the commands printed) and
`summary.txt` in its own folder under the schedule's `runs/`.

Standard library only at import; the builds load what they need.
"""

from __future__ import annotations

import contextlib
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import date, datetime
from pathlib import Path

from .. import derived_data, errors, i18n, outcomes
from ..data_check import OPTION as SKIP_CHECK
from ..data_check import PAST as PAST_CHECK
from ..data_check import WARNS as DATA_WARNS
from ..errors import UserFacingError, UserFileNotFoundError, UserRuntimeError, UserValueError
from ..export_common import config_sha256, data_fingerprint
from ..textfiles import open_text, write_text

WORK = "refresh-work"                      # beside the export folders, so putting one in place is a rename
# The settings rapid-mmm reads that a scheduled program wouldn't otherwise
# get. `schedule add` keeps them; no other variable is written down.
KEPT_ENV = ("RAPID_MMM_HOME", "MMM_EXPERIMENTS", "MMM_RUNS", "RSCRIPT", "RETICULATE_PYTHON", "PYTENSOR_FLAGS")


# ---------------------------------------------------------------- the work, one function each
# A test stands in for these and checks the rest for real.

def run_fit(cmd: list[str], env: dict[str, str]) -> int:
    """Run a fit command, each line of its output passed on as it comes."""
    # Its own console (none) or session, so Ctrl+C reaches it only through _stop.
    apart = {"creationflags": NO_WINDOW} if os.name == "nt" else {"start_new_session": True}
    with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                          text=True, encoding="utf-8", errors="replace", env=env, **apart) as process:
        try:
            for line in process.stdout:
                print(line.rstrip("\n"), flush=True)
            return process.wait()
        except BaseException:              # a fit left running would write under the next refresh
            _stop(process)
            raise


NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _stop(process: subprocess.Popen) -> None:
    """End a fit and what it started (R, sampling processes)."""
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)], capture_output=True, timeout=30,
                           creationflags=NO_WINDOW, check=False)
        else:
            import signal
            os.killpg(process.pid, signal.SIGKILL)
    except (OSError, subprocess.TimeoutExpired):
        pass                               # already gone; kill() below is safe either way
    process.kill()
    process.wait()


def data_check(config: Path) -> tuple[str, bool]:
    """(what the data check says, whether a model may be fitted)."""
    from .init import _data_check
    res = _data_check(config)
    if res is None:
        return ("Data check: not run (it needs the diagnose extra: "
                f"{errors.install_command('diagnose')})."), True
    if res["verdict"] != "not ready":
        return f"Data check: {res['summary'][0]}", True
    return " ".join(c["finding"] for c in res["checks"] if c["status"] == "block"), False


def regrade(run_file: Path, work: Path) -> dict[Path, bytes]:
    """The run's grades for the models now in place, as {file: contents}."""
    from ..grading import load_exclusions, load_manifest, write_grades
    target = run_file.parent / _json(run_file)["grades"]
    folder = target.parent
    config, models = load_manifest(folder)
    write_grades(config, models, work, root=folder.resolve(), dataset_label=folder.name,
                 exclude=load_exclusions(folder))
    return {target: (work / "grades.json").read_bytes(),
            target.with_name(f"{target.stem}_summary.md"): (work / "grades_summary.md").read_bytes()}


def no_report(run_file: Path, name: str) -> tuple[str, str] | None:
    """Why there is no client report of this run file's models, or None when
    there is one: (the summary's line, the same in a few words). The report is
    written for money and can't show a count, by the rule it shares with this
    and the dashboard (`outcomes.says_count`, issue 153)."""
    from ..report.data import read_json
    root = run_file.parent

    def read(path: Path):                  # the report's reader, which refuses truth files
        return read_json(path, root)
    run = read(run_file)
    models = {key: outcomes.Recorded.read(root / spec["export"], read) for key, spec in run["models"].items()}
    configs = outcomes.run_configs(run, root, read)
    counted = outcomes.counts(models, configs)
    if not counted:
        return None
    one = len(counted) == 1
    called = next(filter(None, (outcomes.name_of(models[key], configs.get(key)) for key in counted)), "")
    if "label" in counted.values():
        short = f"the outcome{f', {called},' if called else ''} is a count"
        what = f"The outcome of {i18n.join(counted)} ({called or 'kpi'}) is a count"
    else:
        short = f"the outcome, {called}, looks like a count"
        what = (f'{i18n.join(counted)} {"is" if one else "are"} exported as "revenue", but '
                f'{"its" if one else "their"} outcome column, {called}, looks like a count')
    # Meridian's config says it. One fitted as a count needs a new fit; one that says revenue only has to record it.
    meridian = [key for key in counted if "meridian" in models[key].engine.lower()]
    others = [key for key in counted if key not in meridian]
    fitted_as_count = any(counted[key] == "label" for key in meridian)
    again = f"then run: rapid-mmm schedule run {name} --force"
    if any(outcomes.misread(outcomes.column_of(models[key], configs.get(key))) for key in meridian):
        # Its config can't say that such a column is money: init wrote "revenue" there by itself. Another name can.
        money = "If it is money, rename the column in the data file and in every config" + (
            ', and set "kpi_type" to "revenue" in Meridian\'s.' if fitted_as_count else
            f'. If not, set "kpi_type" to "non_revenue" in Meridian\'s config, {again}')
    else:
        in_config = 'set "kpi_type" to "revenue" in its config' + (
            f", {again}" if fitted_as_count else " and export it again with --config.")
        money = f"If it is money, export {i18n.join(others)} again with --outcome revenue." if others else (
            f"If it is money, {in_config}")
        if others and meridian:
            money += f" For Meridian, {in_config}"
    return (f"Report: skipped. {what}, and the client report can't show one yet. {money}",
            f"the client report ({short}, and the report can't show one yet)")


def forecasts(run_file: Path | None, models: Path) -> list[tuple[Path, dict, bool]]:
    """The no-media forecasts beside these models: the folder, its
    model_info.json, and whether the run file names it. The report and the
    dashboard read the run file's, an AI app those in the models' own
    `models.json`. A folder that can't be read is left to the build that
    needs it."""
    from ..report.data import is_truth_path
    run = _json(run_file) if run_file else {}
    places = [(run_file.parent, run["benchmark"], True)] if run.get("benchmark") else []
    for root in ([run_file.parent] if run_file and "benchmark" not in run else []) + [models]:
        if (root / "models.json").is_file():
            places += [(root, name, False) for name in _json(root / "models.json").values()]
    found: dict[str, tuple[Path, dict, bool]] = {}
    for root, name, named in places:
        folder = root / name
        try:
            info = {} if is_truth_path(folder, root) else _json(folder / "model_info.json")
        except (OSError, ValueError):
            continue
        if info.get("kind") == "benchmark":
            found.setdefault(os.path.realpath(folder), (folder, info, named))
    return list(found.values())


def forecast_again(info: dict, folder: Path, config_file: str) -> tuple[str, str]:
    """(what to change in the configs first, or "", and the command that makes
    a no-media forecast again), with the options it was made with."""
    from .. import arima_benchmark, data_file
    from .engine_setup import shown
    config = _json(Path(config_file))
    options = {"--outcome": info.get("outcome") if info.get("outcome_from") == "option" else None,
               "--currency": None if config.get("currency") else info.get("currency"),
               "--model-name": None if info.get("model_name") == "arima-benchmark" else info.get("model_name"),
               SKIP_CHECK: (info.get("data_check") or {}).get("reason")}
    command = shown(["rapid-mmm-benchmark-arima", "--config", config_file, "--out", str(folder.resolve()),
                     *(x for option, value in options.items() if value for x in (option, value))])
    try:                                   # the command's own rule: the held-out weeks end on the file's last week
        dates = sorted({row[config["date_column"]] for row in data_file.for_fit(config).rows})
        arima_benchmark.split_holdout(config.get("holdout"), dates)
    except UserFacingError as e:
        return e.next_step.rstrip("."), command
    return "", command


def build_report(run_file: Path, out: Path) -> list[str]:
    """Write the report into `out`; its notes."""
    from ..report import build_report as build, render
    report = build(run_file)
    render(report, out)
    return list(report.notes)


def build_dashboard(models: dict[str, Path], run_file: Path | None, out: Path) -> list[str]:
    """Write the dashboard into `out`; how to settle an outcome that it shows
    as a count and an export calls revenue. With a run file the line on the
    report says that."""
    from ..dashboard import build
    from ..results import RepeatedChannel
    told: list[str] = []
    if run_file is not None:
        build(None, out, run=run_file)
        return told
    listed = out.parent / "models.json"
    write_text(listed, json.dumps({n: str(f) for n, f in models.items()}) + "\n")
    try:
        build(str(listed), out, told=told)
    except RepeatedChannel as e:            # this list isn't the reader's to change
        raise RepeatedChannel(what=e.what, why=e.why, next_step=RepeatedChannel.REFIT) from None
    return told


def health(out: Path) -> str:
    from ..dashboard import model_status
    from ..results import MMMResults
    return model_status(MMMResults.load(out))


# ---------------------------------------------------------------- small helpers

def _json(path: Path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _rename(a: Path, b: Path) -> None:
    """Rename a folder. On Windows a file open in another program (an
    antivirus scan, Excel) stops it, often only for a moment."""
    b.parent.mkdir(parents=True, exist_ok=True)
    for left in range(4, -1, -1):
        try:
            a.rename(b)
            return
        except PermissionError:
            if not left:
                raise UserRuntimeError(
                    what=f"the folder {a} couldn't be moved.",
                    why="another program has a file in it open.",
                    next_step="close that program (Excel, a notebook, or an AI app whose server is reading the "
                              "models), then run the refresh again.") from None
            time.sleep(1)


class Undo:
    """What a refresh changed, so it can be put back. Each change is written
    down before it is made; a change with no backup on disk was never made.

    undo.json says one of two things: put these changes back, or (`stands`)
    they are final and only their backups are left to delete. Replacing it
    is the one moment a refresh goes from the old files to the new."""

    def __init__(self, home: Path):
        self.path, self.kept = home / "undo.json", home / "before"
        self.items: list[dict] = []
        self.committed = False
        if self.path.is_file():
            found = _json(self.path)
            if found["stands"]:
                self._tidy(found["items"])
            else:
                self.items = found["items"]

    def _save(self, stands: bool) -> None:
        _replace(self.path, (json.dumps({"stands": stands, "items": self.items}, indent=1) + "\n").encode("utf-8"))

    def _record(self, **item) -> None:
        self.items.append({k: str(v) if isinstance(v, Path) else v for k, v in item.items()})
        self._save(stands=False)

    def write(self, live: Path, new: bytes | None) -> None:
        """Replace a file (None: remove it)."""
        backup = self.kept / f"{len(self.items)}-{live.name}"
        backup.parent.mkdir(parents=True, exist_ok=True)
        backup.unlink(missing_ok=True)
        existed = live.is_file()
        self._record(kind="file", live=live, backup=backup, existed=existed)
        if existed:
            _replace(backup, live.read_bytes())
        if new is None:
            live.unlink(missing_ok=True)
        else:
            _replace(live, new)

    def swap(self, live: Path, staged: Path) -> None:
        """Put the folder `staged` where `live` is."""
        # A folder no earlier swap used: one that couldn't be deleted is never taken for this one's.
        backup = live.parent / WORK / f"before-{time.time_ns()}" / live.name
        self._record(kind="folder", live=live, backup=backup, staged=staged)
        _rename(live, backup)
        _rename(staged, live)

    def put_back(self) -> None:
        if not self.items:
            return
        self._save(stands=False)
        for item in reversed(self.items):
            live, backup = Path(item["live"]), Path(item["backup"])
            if item["kind"] == "folder":
                if backup.is_dir():
                    if live.is_dir():
                        shutil.rmtree(item["staged"], ignore_errors=True)
                        _rename(live, Path(item["staged"]))
                    _rename(backup, live)
            elif not item["existed"]:
                live.unlink(missing_ok=True)
            elif backup.is_file() and backup.read_bytes() != (live.read_bytes() if live.is_file() else None):
                _replace(live, backup.read_bytes())
        self.keep()
        self.committed = False

    def keep(self) -> None:
        """What is there now stands, the changes or all of them put back:
        nothing may be put back from here, so say so before any backup goes."""
        self._save(stands=True)
        self.committed = True
        items, self.items = self.items, []
        self._tidy(items)

    def _tidy(self, items: list[dict]) -> None:
        for item in items:
            if item["kind"] == "folder":
                shutil.rmtree(Path(item["backup"]).parent, ignore_errors=True)
            else:                          # left when a file's replacement was cut off
                Path(item["live"] + ".new").unlink(missing_ok=True)
        shutil.rmtree(self.kept, ignore_errors=True)
        self.path.unlink(missing_ok=True)


def _replace(path: Path, contents: bytes) -> None:
    """Write a file whole or not at all."""
    path.parent.mkdir(parents=True, exist_ok=True)
    new = path.with_name(path.name + ".new")
    with new.open("wb") as f:
        f.write(contents)
        f.flush()
        os.fsync(f.fileno())
    try:
        os.replace(new, path)
    except OSError:
        new.unlink(missing_ok=True)
        raise


@contextlib.contextmanager
def only_one(home: Path):
    """One refresh of a schedule at a time. The system lets go of the lock
    when the process ends, however it ends."""
    busy = UserRuntimeError(
        what="this refresh is already running.",
        why="two at once would fit the same models twice and write the same files.",
        next_step="wait for it to finish: rapid-mmm schedule list shows how the last one ended.")
    with (home / "lock").open("ab") as f:
        try:
            if os.name == "nt":
                import msvcrt
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise busy from None
        yield


class Tee:
    """Standard output for a refresh: the log, and the terminal if there is one."""

    def __init__(self, log, terminal):
        self.log, self.terminal = log, terminal

    def write(self, text: str) -> int:
        self.log.write(text)
        self.log.flush()
        if self.terminal is not None:
            self.terminal.write(text)
        return len(text)

    def flush(self) -> None:
        if self.terminal is not None:
            self.terminal.flush()


@contextlib.contextmanager
def settings(kept: dict[str, str]):
    """The settings `schedule add` kept, whatever terminal or scheduler
    started this, put back afterwards."""
    names = {*KEPT_ENV, *kept}
    old = {n: os.environ.get(n) for n in names}
    try:
        for n in names:
            os.environ.pop(n, None)
        os.environ.update(kept)
        yield
    finally:
        for n, value in old.items():
            os.environ.pop(n, None)
            if value is not None:
                os.environ[n] = value


# ---------------------------------------------------------------- the data behind a fit

def csv_path(fit: dict, folder: Path) -> Path:
    """The data file a fit reads, as its engine finds it: hb from the
    config's folder, the others from the folder they run in."""
    named = Path(_json(Path(fit["config"]))["csv_path"])
    return ((Path(fit["config"]).parent if fit["engine"] == "hb" else folder) / named).resolve()


def derivations(csv: Path) -> tuple[Path, list[dict]]:
    """The user's own file behind `csv`, and the recorded steps from it to
    `csv`, first step first. `init` makes such copies (Meridian's population,
    a file without its byte-order mark), and nothing else updates them."""
    steps: list[dict] = []
    while True:
        found = None
        for path in sorted(csv.parent.glob(derived_data.NOTE_GLOB)):
            try:
                note = _json(path)
                if note["fitted_on"]["file"] == csv.name and note["step"]["kind"] in derived_data.STEPS:
                    found = (path, note, note["derived_from"]["path"])
            except (OSError, ValueError, KeyError, TypeError):
                continue
        if found is None or len(steps) > len(derived_data.STEPS):
            return csv, steps
        path, note, recorded = found
        source = derived_data.source_file(csv.parent, recorded)
        if source is None:
            raise UserFileNotFoundError(
                what=f"the data file {recorded}, which {csv} is made from, isn't there.",
                why=f"{path.name} records it as the source, and the refresh watches it for changes.",
                next_step="put the file back, or run rapid-mmm init again with the file's new place and --force.")
        steps.insert(0, {"note": path, "record": note, "file": csv, "source": source.resolve()})
        csv = source.resolve()


def rebuild(steps: list[dict], undo: Undo) -> None:
    """Make each derived copy, and its note, from the data as it is now."""
    for s in steps:
        raw = s["source"].read_bytes()
        try:
            built = derived_data.rebuild(raw, s["record"]["step"])
        except ValueError as exc:
            reason = exc.what if isinstance(exc, UserFacingError) else str(exc)
            raise UserValueError(
                what=f"{s['file'].name} couldn't be rebuilt from the changed {s['source'].name}.",
                why=reason,
                next_step=f"run rapid-mmm init again on {s['source']} with the same columns and --force.") from None
        record = {**s["record"], "date": date.today().isoformat(),
                  "fitted_on": {**s["record"]["fitted_on"], "sha256": derived_data.sha256(built)},
                  "derived_from": {**s["record"]["derived_from"], "sha256": derived_data.sha256(raw)}}
        undo.write(s["file"], built)
        undo.write(s["note"], None)
        undo.write(s["note"].with_name(f"data_derivation_{record['date']}.json"),
                   (json.dumps(record, indent=2) + "\n").encode("utf-8"))


# ---------------------------------------------------------------- the refresh

def without_outcome(args: list[str], only: str = "") -> list[str]:
    """A fit's arguments without the outcome that `schedule add` copied from
    the last export, always first; with ``only``, when it is that one. One
    given with --fit-args comes later and stays."""
    copied = args[:1] == ["--outcome"] and (not only or args[1:2] == [only])
    return args[2:] if copied else args


def with_outcome(fit: dict) -> dict:
    """The fit, told the outcome that someone gave the export in place. They
    may have exported it again since `schedule add`, and a new fit would go
    back to what the schedule or the column's name says. Meridian's fit has
    no --outcome: its config says it."""
    info = outcomes.json_or_none(Path(fit["out"]) / "model_info.json") or {}
    given = outcomes.given(info) if fit["engine"] != "meridian" else ""
    return {**fit, "args": ["--outcome", given, *without_outcome(fit["args"])]} if given else fit


class Refresh:
    def __init__(self, home: Path, spec: dict, force: bool):
        if spec.get("version", 1) < 2:         # before 0.12.4 every fit said revenue, which nobody chose (issue 152)
            spec = {**spec, "fits": [{**f, "args": without_outcome(f["args"], "revenue")} for f in spec["fits"]]}
        self.home, self.spec, self.force = home, spec, force
        self.folder = Path(spec["folder"])
        self.out = Path(spec["out"])
        self.run_file = Path(spec["run"]) if spec.get("run") else None
        self.state: dict = {}
        self.undo: Undo | None = None
        self.build = home / "build"
        self.summary: list[str] = []
        self.left_out = ""                 # the client report and why, when it is skipped
        self.step = "starting"

    def load(self) -> None:
        """What earlier refreshes left; first putting back one that was
        stopped part-way."""
        self.undo = Undo(self.home)
        if self.undo.items:
            self.step = "putting back an earlier refresh"
            self.undo.put_back()
            self.say("The refresh before this one was stopped part-way, so what it had changed was put back first.")
        self.reload()

    def reload(self) -> None:
        path = self.home / "state.json"
        self.state = _json(path) if path.is_file() else {}

    def say(self, line: str) -> None:
        print(line, flush=True)
        self.summary.append(line)

    def warned(self, line: str) -> None:
        """What a fit said about its data or its outcome, once for all the
        fits that say it. Its own output already has it in the log."""
        if line not in self.summary:
            self.summary.append(line)

    def save(self) -> None:
        _replace(self.home / "state.json", (json.dumps(self.state, indent=1) + "\n").encode("utf-8"))

    @staticmethod
    def staged(fit: dict) -> Path:
        """Where a fit is made: a folder of its own under the export's name,
        since a fit adds its folder to the models.json beside it, and its
        run-history record gives the folder's name."""
        out = Path(fit["out"])
        return out.parent / WORK / "fits" / out.name

    @staticmethod
    def at_home(fit: dict) -> None:
        """hb's saved model names its config's folder relative to its own:
        name it from where the model is going."""
        meta = Refresh.staged(fit) / "hb_model" / "meta.json"
        if not meta.is_file():
            return
        saved = _json(meta)
        base = saved.get("base_dir")
        if base and not Path(base).is_absolute():
            saved["base_dir"] = Path(os.path.relpath(Path(fit["config"]).parent,
                                                     Path(fit["out"]) / "hb_model")).as_posix()
            write_text(meta, json.dumps(saved, indent=2) + "\n")

    @staticmethod
    def records(fit: dict) -> Path:
        """The fit's run-history records, until it is put in place."""
        out = Path(fit["out"])
        return out.parent / WORK / "runs" / out.name

    @staticmethod
    def command(fit: dict) -> list[str]:
        return [fit["program"], *fit["args"]]

    def models(self) -> dict[str, Path]:
        """The refreshed models by the name models.json gives each, else by folder."""
        folder = Path(self.spec["models"])
        listed = _json(folder / "models.json") if (folder / "models.json").is_file() else {}
        named = {os.path.realpath(folder / f): n for n, f in listed.items()}
        out: dict[str, Path] = {}
        for fit in self.spec["fits"]:
            path = Path(fit["out"])
            name = base = named.get(os.path.realpath(path)) or path.name
            n = 1
            while name in out:
                n += 1
                name = f"{base}-{n}"
            out[name] = path
        return out

    def fits(self) -> list[dict]:
        """Each fit with its data's fingerprint, and why it is due (or None)."""
        done = (self.state.get("success") or {}).get("fits") or {}
        rows, told = [], set()
        for fit in map(with_outcome, self.spec["fits"]):
            source, steps = derivations(csv_path(fit, self.folder))
            sha = data_fingerprint(source)["sha256"]
            config = config_sha256(_json(Path(fit["config"])))
            last = done.get(fit["out"])
            name = source.name
            if last is None:
                due = f"{name}: no earlier refresh to compare with."
            elif last["data"] != sha:
                due = f"{name} changed since the last refresh ({self.state['success']['when']})."
            else:
                due = f"{name} hasn't changed; fitted again because of --force." if self.force else None
                changed = [Path(fit["config"]).name] if last["config"] != config else []
                program, *args = self.command(fit)
                was, *before = last.get("command", [program, *args])
                if (program, without_outcome(args)) != (was, without_outcome(before)):
                    changed.append(f"the {Path(fit['out']).name} fit's command")
                if due is None and changed:
                    self.say(f"{' and '.join(changed)} changed since the last refresh, but the data didn't, so "
                             f"it wasn't fitted again: rapid-mmm schedule run {self.spec['name']} --force does it.")
            line = "Data: " + (due or f"{name} hasn't changed since the last refresh, so nothing was fitted.")
            if line not in told:
                told.add(line)
                self.say(line)
            rows.append({**fit, "source": source, "steps": steps, "data": sha, "config_sha": config, "due": due})
        return rows

    def check_outputs(self) -> None:
        """A report open in a PDF reader can't be replaced on Windows: find
        out now, not after hours of fitting."""
        for path in (*(self.out / "report").glob("report.*"), self.out / "dashboard" / "index.html"):
            if path.is_file():
                with path.open("r+b"):
                    pass

    def fit(self, fit: dict) -> None:
        name, out, staged = Path(fit["out"]).name, Path(fit["out"]), self.staged(fit)
        kept = self.state.setdefault("fitted", {})
        mark = {"data": fit["data"], "config": fit["config_sha"], "command": self.command(fit)}
        before = dict(kept.get(fit["out"]) or {})
        warned = before.pop("warned", [])
        if before == mark and staged.is_dir():
            self.say(f"Fitted: {name}, by an earlier refresh that stopped after it.")
            for line in warned:
                self.warned(line)
            return
        kept.pop(fit["out"], None)
        self.save()
        shutil.rmtree(staged, ignore_errors=True)
        shutil.rmtree(self.records(fit), ignore_errors=True)
        shutil.copytree(out, staged)       # as in place: a fit replaces some files and leaves others
        env = {k: v for k, v in os.environ.items() if k.upper() not in ("PYTHONPATH", "PYTHONHOME")}
        env.update(PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")
        # Both are otherwise found beside the output folder, here the work folder.
        env.setdefault("MMM_EXPERIMENTS", str(out.parent / "experiments"))
        if env.get("MMM_RUNS", "").lower() != "off":
            env["MMM_RUNS"] = str(self.records(fit))
        cmd = [fit["program"], "--config", fit["config"], "--out", str(staged), *fit["args"]]
        print(f"Fitting {name}: {' '.join(cmd)}", flush=True)
        began, at = time.monotonic(), len(self.log_text())
        try:
            code = run_fit(cmd, env)
        except OSError as exc:
            raise UserFileNotFoundError(
                what=f"{name}'s fit command couldn't be started: {fit['program']}",
                why=f"{exc.strerror or exc}. The {fit['engine']} environment may have been moved or deleted since the "
                    "schedule was set up.",
                next_step=f"put it back, or run rapid-mmm setup {fit['engine']} in the project's folder and set the "
                          "schedule up again: rapid-mmm schedule add.") from None
        warned = [line for line in self.log_text()[at:].splitlines()
                  if line.startswith((DATA_WARNS, PAST_CHECK)) or outcomes.LOOKS in line]
        for line in warned:
            self.warned(line)
        if code != 0:
            shutil.rmtree(staged, ignore_errors=True)
            raise UserRuntimeError(
                what=f"{name} couldn't be fitted (exit status {code}).",
                why=f"its command said: {_last_words(self.log_text()[at:])}",
                next_step=f"fix what it names, then run it again: rapid-mmm schedule run {self.spec['name']}")
        self.at_home(fit)
        self.same_data(fit)                # before the fit counts as one on this data
        kept[fit["out"]] = {**mark, "warned": warned}
        self.save()
        self.say(f"Fitted: {name} in {_minutes(time.monotonic() - began)}, health {health(staged)}.")

    def same_data(self, fit: dict) -> None:
        if data_fingerprint(fit["source"])["sha256"] != fit["data"]:
            raise UserValueError(
                what="the data file changed while the models were being fitted.",
                why="the models may have read different versions of it.",
                next_step=f"once the file is final, run: rapid-mmm schedule run {self.spec['name']}")

    def log_text(self) -> str:
        return self.log.read_text(encoding="utf-8")

    def refit(self, due: list[dict]) -> None:
        self.step = "preparing the data"
        for fit in due:
            rebuild(fit["steps"], self.undo)
        if self.spec.get("check_data", True):
            self.step = "checking the data"
            checked = set()                # each file once, by a config other than Meridian's if there is one
            for fit in sorted(due, key=lambda f: f["engine"] == "meridian"):
                if fit["source"] in checked:
                    continue
                checked.add(fit["source"])
                said, ready = data_check(Path(fit["config"]))
                if not ready:
                    raise UserValueError(
                        what=f"{fit['source'].name} isn't ready to model, so nothing was fitted.",
                        why=said,
                        next_step=f"fix the data, then run: rapid-mmm schedule run {self.spec['name']}")
                self.say(said)
        for fit in due:
            self.step = f"fitting {Path(fit['out']).name}"
            self.fit(fit)
        for fit in due:
            self.same_data(fit)
        self.step = "putting the new models in place"
        for fit in due:
            self.undo.swap(Path(fit["out"]), self.staged(fit))
            runs = Path(os.environ.get("MMM_RUNS") or Path(fit["out"]).parent / "runs")
            for record in sorted(self.records(fit).glob("*.json")):
                self.undo.write(runs / record.name, record.read_bytes())
        if self.run_file and _json(self.run_file).get("grades"):
            self.step = "grading"
            for path, contents in regrade(self.run_file, self.build / "grades").items():
                self.undo.write(path, contents)
            self.say("Grades: worked out again for the new models.")

    def old_forecasts(self, fits: list[dict]) -> None:
        """Say which no-media forecast was made on other data than the models
        now read, and how to make it again. No refresh does that. Until then no
        model can be compared with it, so the verdict of one that it beats
        goes up (issue 177)."""
        read, names, held_out = set(), set(), False
        for fit in fits:
            info = _json(Path(fit["out"]) / "model_info.json")
            of = info.get("data_fingerprint") or {}
            read |= {fit["data"], of.get("sha256")}      # the user's own file, and the copy of it that was read
            names |= {fit["source"].name, of.get("file")}
            held_out = held_out or bool((info.get("health") or {}).get("holdout_window"))
        config = next((f["config"] for f in fits if f["engine"] != "meridian"), None)
        for folder, info, named in forecasts(self.run_file, Path(self.spec["models"])) if held_out else []:
            of = info.get("data_fingerprint") or {}
            if not of.get("sha256") or of["sha256"] in read or not (named or of.get("file") in names):
                continue
            made_on = ("another version of " if of["file"] in names else "") + of["file"]
            then = f"rapid-mmm schedule run {self.spec['name']}"
            if config is None:             # the forecast's command can't read Meridian's config
                how = (f"run rapid-mmm-benchmark-arima with the config and the options it was made with, and then: "
                       f"{then}")
            else:
                first, again = forecast_again(info, folder, config)
                how = (f"first {first} in every config. Then run: {again} and: {then} --force" if first else
                       f"run: {again} and then: {then}")
            self.say(f"Forecast: out of date. The no-media forecast in {folder.name} was made on {made_on}, so the "
                     f"models' health verdicts leave it out. To make it again, {how}")

    def reason_kept(self) -> None:
        """Before 0.12.4 `schedule add --skip-check` took no reason, and these
        fits would stop at their own data check or run with nothing said."""
        if self.spec.get("check_data", True) or any(
                str(x).split("=")[0] == SKIP_CHECK for f in self.spec["fits"] for x in f["args"]):
            return
        raise UserValueError(
            what=f"the schedule {self.spec['name']} skips the data check but gives no reason, so nothing was fitted.",
            why=f"it was set up before 0.12.4. {SKIP_CHECK} now needs a reason, which is saved with each model.",
            next_step=f"in {self.folder}, run the rapid-mmm schedule add command you used before, with a reason: "
                      f'{SKIP_CHECK} "<reason>". Leave {SKIP_CHECK} out to have the data checked.')

    def go(self) -> None:
        self.step = "reading the schedule"
        self.reason_kept()
        shutil.rmtree(self.build, ignore_errors=True)
        self.step = "reading the data"
        fits = self.fits()
        self.step = "checking the report and dashboard can be replaced"
        self.check_outputs()
        due = [f for f in fits if f["due"]]
        if due:
            self.refit(due)
        self.step = "looking for a no-media forecast"
        self.old_forecasts(fits)
        built = []
        if self.run_file:
            self.step = "building the report"
            skipped = no_report(self.run_file, self.spec["name"])
            if skipped is None:
                for note in build_report(self.run_file, self.build / "report"):
                    self.say(f"Report note: {note}")
                built.append("report")
        self.step = "building the dashboard"
        self.build.mkdir(parents=True, exist_ok=True)
        told = build_dashboard(self.models(), self.run_file, self.build / "dashboard")
        self.step = "replacing the report and dashboard"
        for name in (*built, "dashboard"):
            for path in sorted((self.build / name).iterdir()):
                self.undo.write(self.out / name / path.name, path.read_bytes())
        if built:
            names = sorted(p.name for p in (self.build / "report").iterdir())
            self.say(f"Report: {', '.join(names)} in {self.out / 'report'}")
        elif self.run_file:
            line, self.left_out = skipped
            self.say(line)
            if any((self.out / "report").glob("report.*")):
                self.say(f"The report still in {self.out / 'report'} was made before this refresh. It calls the outcome "
                         "revenue, so don't use it.")
        self.say(f"Dashboard: {self.out / 'dashboard' / 'index.html'}")
        for line in told:
            self.say(line)
        # What this refresh fitted is one more file it changes, so it stands or
        # is put back with the models it is about.
        done = {f["out"]: {"data": f["data"], "config": f["config_sha"], "command": self.command(f)} if f["due"]
                else self.state["success"]["fits"][f["out"]] for f in fits}
        new = {**self.state, "success": {"when": f"{datetime.now():%Y-%m-%d %H:%M}", "fits": done}}
        new.pop("fitted", None)
        self.undo.write(self.home / "state.json", (json.dumps(new, indent=1) + "\n").encode("utf-8"))
        self.step = "tidying up"
        self.undo.keep()                   # it stands from here
        self.state = new
        _clear(fits, self.build)


def _clear(fits: list[dict], build: Path) -> None:
    """Remove the work folders; the live files are never in them."""
    for fit in fits:
        shutil.rmtree(Path(fit["out"]).parent / WORK, ignore_errors=True)
    shutil.rmtree(build, ignore_errors=True)


def _minutes(seconds: float) -> str:
    n = round(seconds / 60)
    return "under a minute" if n < 1 else f"{n} minute{'' if n == 1 else 's'}"


def _last_words(text: str) -> str:
    """What a failed command said: its three-part message, else its last lines."""
    at = text.rfind("What happened:")
    lines = [line.strip() for line in (text[at:] if at >= 0 else text).splitlines() if line.strip()]
    return " ".join(lines[:3] if at >= 0 else lines[-3:]) or "nothing"


def forget(home: Path) -> None:
    """For `schedule remove`: finish putting back a refresh that was stopped
    part-way, then remove what the schedule kept, except its logs."""
    Undo(home).put_back()
    _clear(_json(home / "schedule.json").get("fits") or [], home / "build")
    for name in ("state.json", "schedule.json"):
        (home / name).unlink(missing_ok=True)


def _new_folder(runs: Path) -> Path:
    stamp = f"{datetime.now():%Y%m%d-%H%M%S}"
    for n in range(1, 1000):
        folder = runs / (stamp if n == 1 else f"{stamp}-{n}")
        try:
            folder.mkdir(parents=True)
            return folder
        except FileExistsError:
            continue
    raise errors.InternalError("no free name for a refresh's folder")


def refresh(schedule_file: Path, force: bool = False) -> Path:
    """Run one refresh; its summary file. Raises what went wrong, with
    everything put back as it was."""
    home = schedule_file.resolve().parent
    spec = _json(schedule_file)
    with only_one(home):
        folder = _new_folder(home / "runs")
        with open_text(folder / "log.txt") as log, settings(spec.get("env") or {}):
            tee = Tee(log, sys.stdout)
            with contextlib.redirect_stdout(tee), contextlib.redirect_stderr(tee):
                return _logged(home, spec, force, folder)


def _logged(home: Path, spec: dict, force: bool, folder: Path) -> Path:
    began = datetime.now()
    r = Refresh(home, spec, force)
    r.log = folder / "log.txt"
    problem = None
    try:
        r.load()
        if not r.folder.is_dir():
            raise UserFileNotFoundError(
                what=f"the project folder {r.folder} isn't there.",
                why="the schedule was set up in it, and the refresh runs from it.",
                next_step="put it back, or set the schedule up again from its new place: rapid-mmm schedule add")
        with contextlib.chdir(r.folder):
            r.go()
    except Exception as exc:
        problem = errors.explain(exc, "rapid-mmm schedule run")
    except BaseException as exc:           # Ctrl+C, a shutdown, or a library that called sys.exit
        problem = UserRuntimeError(what="the refresh was stopped.", why=f"{type(exc).__name__}: {exc}".rstrip(": "),
                                   next_step=f"run it again: rapid-mmm schedule run {spec['name']}")
        if not isinstance(exc, (SystemExit, KeyboardInterrupt)):
            raise
    finally:
        if problem is not None:
            back = "The models, grades, report and dashboard are as they were."
            if r.undo is not None and r.undo.committed:
                back = "The new models, report and dashboard are in place: only tidying up was left."
            try:
                if r.undo is not None:
                    r.undo.put_back()
                r.reload()
            except Exception as exc:       # said, not hidden: the next refresh carries on from undo.json
                back = (f"Not everything could be put back ({exc}). The next refresh finishes it: "
                        f"rapid-mmm schedule run {spec['name']}")
            r.summary += [f"Stopped while {r.step}.", problem.message, back]
    line = (f"failed while {r.step}" if problem is not None else
            "done, without the report" if r.left_out else "done")
    summary = folder / "summary.txt"
    write_text(summary, "\n".join([f"Refresh of {spec['name']}, {began:%Y-%m-%d %H:%M}: {line}", "", *r.summary, "",
                                   f"Log: {folder / 'log.txt'}"]) + "\n")
    r.state["last_run"] = {"when": f"{began:%Y-%m-%d %H:%M}", "ok": problem is None, "line": line,
                           "summary": str(summary), **({"left_out": r.left_out} if r.left_out else {})}
    r.save()
    if problem is not None:
        raise UserRuntimeError(what=f"the refresh of {spec['name']} failed while {r.step}: "
                                    + getattr(problem, "what", str(problem)),
                               why=problem.why, next_step=f"{problem.next_step} {r.summary[-1]} Summary: {summary}")
    return summary
