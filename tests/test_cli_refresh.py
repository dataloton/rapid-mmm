"""`rapid-mmm schedule run`: one refresh, as the scheduler starts it.

The fits, the grading and the two builds are faked (each is one function in
`cli.refresh`); the copies, the swap and the putting back are real. The
last tests run the real report, dashboard and grading on business F.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import shutil
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest

from rapid_mmm import commands, derived_data, errors
from rapid_mmm.cli import refresh, schedulers
from rapid_mmm.cli.wrappers import REPORT_FORMATS
from rapid_mmm.export_common import data_fingerprint, register_export

ROOT = Path(__file__).resolve().parents[1]


class Fits:
    """Stands in for the fit commands: writes an export into --out that
    says which data it read, and can be told to fail."""

    def __init__(self):
        self.ran: list[str] = []
        self.commands: list[list[str]] = []
        self.envs: list[dict] = []
        self.fails: str | None = None
        self.during = None                              # called while a fit runs
        self.says: dict = {}                            # what else each export says
        self.told: list[str] = []                       # what the dashboard's builder has to say

    def __call__(self, cmd, env):
        config = json.loads(Path(cmd[cmd.index("--config") + 1]).read_text(encoding="utf-8"))
        out = Path(cmd[cmd.index("--out") + 1])
        name = out.name
        assert "refresh-work" in out.parts              # never fitted into the live export
        register_export(out)                            # as each real fit does
        self.ran.append(name)
        self.commands.append(cmd)
        self.envs.append(dict(env))
        if self.during:
            self.during()
        (out / "half_written.csv").write_text("x", encoding="utf-8")
        if name == self.fails:
            print("What happened: the sampler stopped.\nWhy: made up.\nWhat to do: look.")
            return 1
        (out / "half_written.csv").unlink()
        (out / "old_draws.csv").unlink(missing_ok=True)
        (out / "model_info.json").write_text(json.dumps(
            {"fit": len(self.ran), "data_fingerprint": data_fingerprint(config["csv_path"]), **self.says}),
            encoding="utf-8")
        runs = Path(env["MMM_RUNS"])
        runs.mkdir(parents=True, exist_ok=True)
        (runs / f"{len(self.ran)}_{name}.json").write_text("{}", encoding="utf-8")
        return 0


@pytest.fixture(autouse=True)
def no_scheduler(monkeypatch):
    def refuse(cmd, stdin=None):
        raise AssertionError(f"a refresh started a scheduler command: {cmd}")
    monkeypatch.setattr(schedulers, "run", refuse)


@pytest.fixture
def fits(monkeypatch):
    fake = Fits()
    monkeypatch.setattr(refresh, "run_fit", fake)
    monkeypatch.setattr(refresh, "data_check", lambda config: ("Data check: ready", True))
    monkeypatch.setattr(refresh, "health", lambda out: "PASS")

    def report(run_file, out):
        out.mkdir(parents=True, exist_ok=True)
        run = json.loads(run_file.read_text(encoding="utf-8"))
        seen = [json.loads((run_file.parent / m["export"] / "model_info.json").read_text(encoding="utf-8")).get("fit")
                for m in run["models"].values()]
        for name in ("report.html", "report.pdf", "report.pptx"):        # the project's old report has no pptx
            (out / name).write_text(f"report on fits {seen}", encoding="utf-8")
        return []

    def dashboard(models, run_file, out):
        out.mkdir(parents=True, exist_ok=True)
        (out / "index.html").write_text("new page", encoding="utf-8")
        return fake.told
    monkeypatch.setattr(refresh, "build_report", report)
    monkeypatch.setattr(refresh, "build_dashboard", dashboard)
    return fake


@pytest.fixture
def project(tmp_path, fits):
    """Two engines fitted by hand on weekly.csv, a run file, and a report
    and dashboard from before."""
    folder = tmp_path / "Acme UK"
    models = folder / "rapid-mmm-models"
    (models / "configs").mkdir(parents=True)
    csv = folder / "weekly.csv"
    csv.write_bytes(b"date,revenue\n2026-01-05,1\n")
    spec_fits = []
    for engine in ("pymc", "hb"):
        config = models / "configs" / f"{engine}.json"
        config.write_text(json.dumps({"csv_path": csv.as_posix(), "geo_column": "geo"}), encoding="utf-8")
        out = models / engine
        out.mkdir()
        (out / "model_info.json").write_text(json.dumps({"fit": 0}), encoding="utf-8")
        (out / "old_draws.csv").write_text("old", encoding="utf-8")
        spec_fits.append({"engine": engine, "config": str(config), "out": str(out),
                          "program": f"rapid-mmm-fit-{engine}", "args": []})
    (folder / "report.json").write_text(json.dumps({"client": "Acme", "models": {
        e: {"export": f"rapid-mmm-models/{e}", "engine": e} for e in ("pymc", "hb")}}), encoding="utf-8")
    out = folder / "results"
    (out / "report").mkdir(parents=True)
    (out / "report" / "report.html").write_text("good report", encoding="utf-8")
    (out / "report" / "report.pdf").write_text("good pdf", encoding="utf-8")
    (out / "report" / "notes.txt").write_text("mine", encoding="utf-8")
    home = errors.user_data_dir() / "schedules" / "acme"
    home.mkdir(parents=True)
    (home / "schedule.json").write_text(json.dumps({
        "name": "acme", "folder": str(folder), "cron": "0 6 1 * *", "models": str(models), "fits": spec_fits,
        "run": str(folder / "report.json"), "out": str(out), "check_data": True,
        "env": {"RAPID_MMM_HOME": os.environ["RAPID_MMM_HOME"]}}), encoding="utf-8")
    return folder


def run(capsys, *argv) -> tuple[int, str]:
    old, sys.argv = sys.argv, ["rapid-mmm", "schedule", "run", *map(str, argv or ("acme",))]
    try:
        code = commands.rapid_mmm() or 0
    except SystemExit as e:
        code = e.code or 0
    finally:
        sys.argv = old
    got = capsys.readouterr()
    return code, got.out + got.err


def home() -> Path:
    return errors.user_data_dir() / "schedules" / "acme"


def last(name: str) -> str:
    return (sorted((home() / "runs").iterdir())[-1] / name).read_text(encoding="utf-8")


def tree(folder: Path) -> dict[str, bytes]:
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in sorted(folder.rglob("*")) if p.is_file()}


def change_data(project: Path) -> None:
    with (project / "weekly.csv").open("ab") as f:
        f.write(b"2026-01-12,2\n")


# ---------------------------------------------------------------- unchanged and changed data

def test_the_first_refresh_fits_every_model_and_rebuilds_both(capsys, project, fits):
    code, out = run(capsys)
    assert code == 0, out
    assert fits.ran == ["pymc", "hb"]
    assert (project / "results/report/report.html").read_text(encoding="utf-8") == "report on fits [1, 2]"
    assert (project / "results/dashboard/index.html").read_text(encoding="utf-8") == "new page"
    assert (project / "results/report/notes.txt").read_text(encoding="utf-8") == "mine"
    assert not (project / "rapid-mmm-models/refresh-work").exists()
    assert not (project / "rapid-mmm-models/hb/old_draws.csv").exists()     # what a fit removes stays removed
    assert len(list((project / "rapid-mmm-models/runs").glob("*.json"))) == 2


def test_unchanged_data_fits_nothing_and_still_rebuilds_the_report(capsys, project, fits):
    assert run(capsys)[0] == 0
    fits.ran.clear()
    models = tree(project / "rapid-mmm-models")
    (project / "results/report/report.html").write_text("stale", encoding="utf-8")
    code, out = run(capsys)
    assert code == 0, out
    assert fits.ran == []
    assert tree(project / "rapid-mmm-models") == models
    assert (project / "results/report/report.html").read_text(encoding="utf-8") == "report on fits [1, 2]"
    assert "hasn't changed" in last("summary.txt")


def test_other_line_endings_are_the_same_data(capsys, project, fits):
    assert run(capsys)[0] == 0
    fits.ran.clear()
    csv = project / "weekly.csv"
    csv.write_bytes(csv.read_bytes().replace(b"\n", b"\r\n"))
    assert run(capsys)[0] == 0 and fits.ran == []


def test_changed_data_fits_again(capsys, project, fits):
    assert run(capsys)[0] == 0
    fits.ran.clear()
    change_data(project)
    code, out = run(capsys)
    assert code == 0, out
    assert fits.ran == ["pymc", "hb"]
    summary = last("summary.txt")
    assert "weekly.csv changed" in summary and "Fitted: pymc" in summary and "PASS" in summary
    assert "report.html, report.pdf, report.pptx in" in summary and "index.html" in summary and "log.txt" in summary
    assert (project / "results/report/report.pptx").is_file()


def test_force_fits_unchanged_data(capsys, project, fits):
    assert run(capsys)[0] == 0
    fits.ran.clear()
    assert run(capsys, "acme", "--force")[0] == 0
    assert fits.ran == ["pymc", "hb"]


def test_a_changed_config_alone_doesnt_refit_but_is_said(capsys, project, fits):
    assert run(capsys)[0] == 0
    fits.ran.clear()
    config = project / "rapid-mmm-models/configs/hb.json"
    config.write_text(config.read_text(encoding="utf-8").replace("{", '{"seed": 2, ', 1), encoding="utf-8")
    assert run(capsys)[0] == 0
    assert fits.ran == []
    assert "hb.json" in last("summary.txt") and "--force" in last("summary.txt")


def test_the_schedulers_own_command_names_the_file(capsys, project, fits):
    code, out = run(capsys, home() / "schedule.json")
    assert code == 0, out
    assert fits.ran == ["pymc", "hb"]


def test_a_fit_finds_the_live_registry_not_one_beside_its_work_folder(capsys, project, fits):
    """An "auto" registry is beside the output folder, so a fit in a work
    folder would run uncalibrated in silence."""
    assert run(capsys)[0] == 0
    assert {Path(e["MMM_EXPERIMENTS"]) for e in fits.envs} == {project / "rapid-mmm-models/experiments"}


# ---------------------------------------------------------------- failures

def assert_as_before(project, before):
    assert tree(project) == before


def test_a_failing_fit_leaves_everything_as_it_was(capsys, project, fits):
    assert run(capsys)[0] == 0
    change_data(project)
    before = {k: v for k, v in tree(project).items()}
    fits.fails = "hb"
    code, out = run(capsys)
    assert code == 1
    assert "What happened:" in out and "the sampler stopped" in out and "Traceback" not in out
    now = {k: v for k, v in tree(project).items() if "refresh-work" not in k}
    assert now == before
    summary = last("summary.txt")
    assert "failed" in summary and "hb" in summary and "as they were" in summary
    assert "the sampler stopped" in last("log.txt")


def test_a_fit_program_that_is_gone_is_explained_not_called_a_bug(capsys, project, fits, monkeypatch):
    """An engine's environment deleted after the schedule was set up."""
    def gone(cmd, env):
        raise FileNotFoundError(2, "No such file or directory", cmd[0])
    monkeypatch.setattr(refresh, "run_fit", gone)
    code, out = run(capsys)
    assert code == 1 and "This is a bug" not in out
    assert "rapid-mmm-fit-pymc" in out and "rapid-mmm setup pymc" in out


def test_the_next_refresh_tries_again_and_keeps_the_fit_that_worked(capsys, project, fits):
    fits.fails = "hb"
    assert run(capsys)[0] == 1
    fits.ran.clear()
    fits.fails = None
    code, out = run(capsys)
    assert code == 0, out
    assert fits.ran == ["hb"]                               # pymc's finished fit is used
    assert not (project / "rapid-mmm-models/refresh-work").exists()


def test_a_kept_fit_isnt_used_once_the_data_changes(capsys, project, fits):
    fits.fails = "hb"
    assert run(capsys)[0] == 1
    fits.ran.clear()
    fits.fails = None
    change_data(project)
    assert run(capsys)[0] == 0
    assert fits.ran == ["pymc", "hb"]


@pytest.mark.parametrize("step", ["build_report", "build_dashboard"])
def test_a_failing_build_puts_the_old_models_and_report_back(capsys, project, fits, monkeypatch, step):
    assert run(capsys)[0] == 0
    change_data(project)
    before = tree(project)

    def broken(*args):
        raise errors.UserValueError(what="no slide.", why="made up.", next_step="fix it.")
    with monkeypatch.context() as m:
        m.setattr(refresh, step, broken)
        code, out = run(capsys)
    assert code == 1 and "no slide" in out
    assert {k: v for k, v in tree(project).items() if "refresh-work" not in k} == before
    fits.ran.clear()
    assert run(capsys)[0] == 0
    assert fits.ran == []                                   # hours of fitting aren't thrown away
    assert "[3, 4]" in (project / "results/report/report.html").read_text(encoding="utf-8")


def test_a_bug_in_a_build_is_a_failed_refresh_too(capsys, project, fits, monkeypatch):
    before = tree(project)
    monkeypatch.setattr(refresh, "build_dashboard", lambda *a: 1 / 0)
    code, out = run(capsys)
    assert code == 1 and "Traceback" not in out
    assert {k: v for k, v in tree(project).items() if "refresh-work" not in k} == before
    assert "failed" in last("summary.txt")


def test_a_report_that_cant_be_published_halfway_is_put_back(capsys, project, fits, monkeypatch):
    before = tree(project)
    real = refresh.Undo.write

    def write(self, live, new):
        if live.name == "report.pdf":
            raise PermissionError(13, "in use", str(live))
        return real(self, live, new)
    monkeypatch.setattr(refresh.Undo, "write", write)
    assert run(capsys)[0] == 1
    assert {k: v for k, v in tree(project).items() if "refresh-work" not in k} == before


def test_a_refresh_stopped_by_a_power_cut_is_put_back_by_the_next(capsys, project, fits, monkeypatch):
    before = tree(project)

    class PowerCut(BaseException):
        pass

    def cut(*args):
        raise PowerCut
    with monkeypatch.context() as m:
        m.setattr(refresh, "build_dashboard", cut)
        m.setattr(refresh.Undo, "put_back", lambda self: None)       # nothing gets to run
        with pytest.raises(PowerCut):
            refresh.refresh(home() / "schedule.json")
    assert json.loads((project / "rapid-mmm-models/hb/model_info.json").read_text(encoding="utf-8"))["fit"] == 2
    fits.fails = "none"

    def broken(*args):
        raise errors.UserValueError(what="x.", why="y.", next_step="z.")
    monkeypatch.setattr(refresh, "build_report", broken)
    code, out = run(capsys)
    assert code == 1
    assert "stopped part-way" in last("summary.txt")
    assert {k: v for k, v in tree(project).items() if "refresh-work" not in k} == before


class Killed(BaseException):
    """The process ends here: nothing after it touches the disk."""


def kill_at(m, step: int, after: bool) -> list[str]:
    """Make the `step`-th change to the disk the last one: not made, or
    (`after`) made; a folder's removal is left half done. The changes tried."""
    seen: list[str] = []

    def wrap(real, label):
        def call(*args, **kwargs):
            if not (label == "rmtree" and not Path(args[0]).is_dir()):
                seen.append(f"{label} {Path(args[0]).name}")
            if len(seen) == step and after:
                if label == "rmtree":
                    next(p for p in sorted(Path(args[0]).rglob("*")) if p.is_file()).unlink()
                else:
                    real(*args, **kwargs)
                seen.append("dead")
            if len(seen) >= step:
                raise Killed
            return real(*args, **kwargs)
        return call
    m.setattr(refresh, "_replace", wrap(refresh._replace, "replace"))
    m.setattr(refresh, "_rename", wrap(refresh._rename, "rename"))
    m.setattr(refresh, "write_text", wrap(refresh.write_text, "write"))
    m.setattr(refresh.shutil, "rmtree", wrap(shutil.rmtree, "rmtree"))
    return seen


def live(project: Path) -> dict[str, bytes]:
    return {k: v for k, v in tree(project).items() if "refresh-work" not in k and not k.endswith(".new")}


@pytest.mark.parametrize("after", [False, True], ids=["before", "after"])
def test_a_refresh_killed_at_any_step_leaves_all_old_or_all_new(capsys, project, fits, monkeypatch, after):
    """Every change a refresh makes to the disk, in turn, is its last. What
    undo.json then says must give one whole version, and the next two
    refreshes must work."""
    assert run(capsys)[0] == 0
    pristine, state = project.parent / "pristine", project.parent / "state"
    shutil.copytree(project, pristine)
    shutil.copytree(home(), state)
    real_rmtree, outcomes, step = shutil.rmtree, set(), 0
    while True:
        step += 1
        for good, place in ((pristine, project), (state, home())):
            real_rmtree(place)
            shutil.copytree(good, place)
        change_data(project)
        fits.ran.clear()
        old = live(project)
        with monkeypatch.context() as m:
            seen = kill_at(m, step, after)
            try:
                refresh.refresh(home() / "schedule.json")
            except Killed:
                pass
            else:
                break                                    # the refresh has no more steps
        where = f"step {step} ({seen[step - 1]})"
        with refresh.only_one(home()):
            refresh.Undo(home()).put_back()
        now = live(project)
        new = [json.loads(now[f"rapid-mmm-models/{e}/model_info.json"])["fit"] for e in ("pymc", "hb")]
        if now != old:
            assert new == [1, 2] and now["rapid-mmm-models/hb/model_info.json"] != old[
                "rapid-mmm-models/hb/model_info.json"], where
            assert now["results/report/report.html"] == b"report on fits [1, 2]", where
        outcomes.add(now == old)
        ran = len(fits.ran)
        code, out = run(capsys)
        assert code == 0, f"{where}: {out}"
        if now != old:
            assert len(fits.ran) == ran, where            # the refresh stood, so its data isn't new
        code, out = run(capsys)
        assert code == 0 and "hasn't changed" in out, f"{where}: {out}"
    assert step > 20 and outcomes == {True, False}


def test_a_stop_while_tidying_up_keeps_the_new_models(capsys, project, fits, monkeypatch):
    """Ctrl+C once the refresh stands: its backups may be half deleted."""
    real = refresh.Undo._tidy

    def stopped(self, items):
        victim = Path(items[[i["kind"] for i in items].index("folder")]["backup"])
        (victim / "model_info.json").unlink()
        raise KeyboardInterrupt
    with monkeypatch.context() as m:
        m.setattr(refresh.Undo, "_tidy", stopped)
        code, out = run(capsys)
    assert code == 1 and "new models, report and dashboard are in place" in out
    assert refresh.Undo._tidy is real
    assert json.loads((project / "rapid-mmm-models/hb/model_info.json").read_text(encoding="utf-8"))["fit"] == 2
    fits.ran.clear()
    assert run(capsys)[0] == 0 and fits.ran == []


def test_a_fit_on_data_that_was_put_back_isnt_reused(capsys, project, fits):
    csv = project / "weekly.csv"
    original = csv.read_bytes()
    fits.during = lambda: change_data(project)
    assert run(capsys)[0] == 1
    csv.write_bytes(original)
    fits.during = None
    fits.ran.clear()
    assert run(capsys)[0] == 0
    assert fits.ran == ["pymc", "hb"]
    assert len(list((project / "rapid-mmm-models/runs").glob("*.json"))) == 2     # nor its run-history record


def test_a_stopped_refresh_ends_the_fit_it_started(monkeypatch):
    started = []
    real = refresh.subprocess.Popen

    class Kept(real):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            started.append(self)

    def interrupted(*args, **kwargs):
        raise KeyboardInterrupt
    monkeypatch.setattr(refresh.subprocess, "Popen", Kept)
    monkeypatch.setattr(refresh, "print", interrupted, raising=False)
    with pytest.raises(KeyboardInterrupt):
        refresh.run_fit([sys.executable, "-c", "import time; print('on', flush=True); time.sleep(60)"], dict(os.environ))
    assert started[0].poll() is not None


def test_a_saved_hb_model_finds_its_config_from_its_place(capsys, project, fits):
    """hb's saved model names its config's folder relative to its own, and
    it is fitted in another folder than it is kept in."""
    from rapid_mmm.hb_export import relative_base_dir, resolve_base_dir
    configs = project / "rapid-mmm-models/configs"

    def saves_its_model():
        for engine in ("pymc", "hb"):
            staged = project / "rapid-mmm-models/refresh-work/fits" / engine
            if staged.is_dir():
                (staged / "hb_model").mkdir(exist_ok=True)
                (staged / "hb_model/meta.json").write_text(json.dumps(
                    {"base_dir": relative_base_dir(configs, staged / "hb_model"), "x": 0.1}), encoding="utf-8")
    fits.during = saves_its_model
    assert run(capsys)[0] == 0
    model = project / "rapid-mmm-models/hb/hb_model"
    meta = json.loads((model / "meta.json").read_text(encoding="utf-8"))
    assert resolve_base_dir(meta["base_dir"], model) == configs.resolve() and meta["x"] == 0.1


def test_the_users_models_json_never_lists_a_work_folder(capsys, project, fits):
    path = project / "rapid-mmm-models/models.json"
    path.write_text(json.dumps({"hb": "hb"}), encoding="utf-8")
    assert run(capsys)[0] == 0
    assert json.loads(path.read_text(encoding="utf-8")) == {"hb": "hb"}


def test_the_dashboard_shows_the_models_the_schedule_fits(capsys, project, fits, monkeypatch):
    """Not whatever is in the models folder; by the names models.json gives."""
    (project / "rapid-mmm-models/models.json").write_text(
        json.dumps({"My hb": "hb", "robyn": "robyn"}), encoding="utf-8")
    shown = {}

    def dashboard(models, run_file, out):
        shown.update(models)
        out.mkdir(parents=True)
        return []
    monkeypatch.setattr(refresh, "build_dashboard", dashboard)
    assert run(capsys)[0] == 0
    assert shown == {"pymc": project / "rapid-mmm-models/pymc", "My hb": project / "rapid-mmm-models/hb"}


def test_changed_fit_flags_alone_are_said(capsys, project, fits):
    assert run(capsys)[0] == 0
    path = home() / "schedule.json"
    spec = json.loads(path.read_text(encoding="utf-8"))
    spec["fits"][1]["args"] = ["--draws", "1000"]
    path.write_text(json.dumps(spec), encoding="utf-8")
    fits.ran.clear()
    assert run(capsys)[0] == 0 and fits.ran == []
    assert "the hb fit's command changed" in last("summary.txt")


def test_data_that_isnt_ready_stops_before_any_fit(capsys, project, fits, monkeypatch):
    monkeypatch.setattr(refresh, "data_check", lambda config: ("two weeks are missing", False))
    before = tree(project)
    code, out = run(capsys)
    assert code == 1 and "two weeks are missing" in out
    assert fits.ran == [] and tree(project) == before


@pytest.mark.parametrize("data_changed", [True, False])
def test_a_schedule_from_the_old_skip_check_says_how_to_set_it_up_again(capsys, project, fits, data_changed):
    """Before 0.12.4 `schedule add --skip-check` wrote only check_data: false."""
    if not data_changed:
        assert run(capsys)[0] == 0
        fits.ran.clear()
    path = home() / "schedule.json"
    spec = json.loads(path.read_text(encoding="utf-8"))
    path.write_text(json.dumps({**spec, "check_data": False}), encoding="utf-8")
    before = tree(project)
    code, out = run(capsys)
    assert code == 1 and fits.ran == [] and tree(project) == before
    for said in (out, last("summary.txt")):
        assert "the schedule acme skips the data check but gives no reason, so nothing was fitted." in said
        assert f"in {project}, run the rapid-mmm schedule add command you used before" in said
        assert '--skip-check "<reason>"' in said and "Traceback" not in said
        assert "report an issue" not in said.lower()


def test_a_schedule_with_a_reason_runs(capsys, project, fits):
    path = home() / "schedule.json"
    spec = json.loads(path.read_text(encoding="utf-8"))
    spec["check_data"] = False
    for f in spec["fits"]:
        f["args"] = ["--skip-check=new brand, 40 weeks"]
    path.write_text(json.dumps(spec), encoding="utf-8")
    assert run(capsys)[0] == 0 and len(fits.ran) == 2


def warning_of(folder: Path, column: str = "tv_spend", n: int = 120, at: int = 61, high: int = 9000, skip=None) -> str:
    """What the check before a fit really prints about one very large week."""
    pytest.importorskip("pandas")
    from rapid_mmm import data_check
    folder.mkdir()
    weeks = [f"{date(2023, 1, 2) + timedelta(weeks=i)},{50_000 + i},{high if i == at else 1000}" for i in range(n)]
    (folder / "w.csv").write_text("\n".join([f"date,revenue,{column}", *weeks]) + "\n", encoding="utf-8")
    config = {"csv_path": str(folder / "w.csv"), "date_column": "date", "target_column": "revenue", "geo_column": None,
              "channel_columns": {column: "tv"}, "control_columns": [], "currency": "USD"}
    (folder / "c.json").write_text(json.dumps(config), encoding="utf-8")
    with contextlib.redirect_stdout(io.StringIO()) as out:
        record = data_check.before_fit(folder / "c.json", config, extra="hb", command="a fit", skip=skip)
    assert bool(record) == bool(skip)
    return out.getvalue()


@pytest.mark.parametrize("ends", ["done", "a fit fails", "a later refresh finishes it"])
def test_what_a_fit_warns_about_its_data_is_in_the_summary(capsys, tmp_path, project, fits, ends):
    said = warning_of(tmp_path / "data")
    line = ("Note: the data check warns: Spend far above its own history: tv_spend 9,000 on 2024-03-04 (row 63), 9 times "
            "its usual high. Check for a typing mistake; if it's real, nothing needs changing. The fit goes on.")
    assert said == line + "\n"
    fits.during = lambda: print(f"Sampling: 10%\n{said}Sampling: 100%")      # both fits read the same data
    fits.fails = None if ends == "done" else "hb"
    assert run(capsys)[0] == (0 if ends == "done" else 1)
    if ends == "a later refresh finishes it":               # pymc isn't fitted again, so it says nothing itself
        fits.fails, fits.ran, fits.during = None, [], None
        assert run(capsys)[0] == 0 and fits.ran == ["hb"]
    summary = last("summary.txt")
    assert summary.splitlines().count(line) == 1 and "Sampling" not in summary
    assert last("log.txt").count("the data check warns") == (0 if ends.startswith("a later") else 2)


def test_two_fits_that_warn_about_different_weeks_are_both_in_the_summary(capsys, tmp_path, project, fits):
    said = [warning_of(tmp_path / c, f"{c}_spend") for c in ("tv", "radio")]
    lines = [s.strip() for s in said]
    fits.during = lambda: print(said.pop(0), end="")
    assert run(capsys)[0] == 0
    assert [x for x in last("summary.txt").splitlines() if "the data check warns" in x] == lines


def test_a_fit_keeps_only_what_it_said_itself(capsys, tmp_path, monkeypatch, project, fits):
    said = [warning_of(tmp_path / "data"), ""]              # both write to one log
    fits.during = lambda: print(said.pop(0), end="")
    monkeypatch.setattr(refresh, "build_report", lambda *a: pytest.fail("the report stops"))
    with pytest.raises(pytest.fail.Exception):
        run(capsys)
    fitted = json.loads((home() / "state.json").read_text(encoding="utf-8"))["fitted"]
    assert {Path(out).name: len(f["warned"]) for out, f in fitted.items()} == {"pymc": 1, "hb": 0}


def test_a_reason_for_something_else_doesnt_hide_a_week_of_spend(capsys, tmp_path, project, fits):
    """The schedule's reason is about 45 weeks of history. A later typing
    mistake is fitted past on that reason too, and the fit names it in its
    note about the reason."""
    said = warning_of(tmp_path / "data", n=45, at=30, high=1_000_000, skip="new brand, 45 weeks")
    assert "1,000,000 on 2023-07-31 (row 32)" in said and "the data check warns" not in said
    fits.during = lambda: print(said, end="")
    assert run(capsys)[0] == 0
    assert last("summary.txt").splitlines().count(said.strip()) == 1


def test_a_missing_data_file_is_a_failed_refresh(capsys, project, fits):
    (project / "weekly.csv").unlink()
    code, out = run(capsys)
    assert code == 1 and "weekly.csv" in out and "What to do:" in out
    assert fits.ran == []


def test_data_changed_while_fitting_is_refused(capsys, project, fits):
    fits.during = lambda: change_data(project)
    before = tree(project / "results")
    code, out = run(capsys)
    assert code == 1 and "while" in out
    assert tree(project / "results") == before


def test_two_refreshes_never_run_at_once(capsys, project, fits):
    seen = []
    fits.during = lambda: seen.append(run(capsys)) if not seen else None
    assert run(capsys)[0] == 0
    code, out = seen[0]
    assert code == 1 and "already running" in out
    assert fits.ran == ["pymc", "hb"]


def test_a_failure_shows_in_the_list(capsys, project, fits):
    fits.fails = "hb"
    run(capsys)
    state = json.loads((home() / "state.json").read_text(encoding="utf-8"))
    assert state["last_run"]["ok"] is False and "hb" in state["last_run"]["line"]
    assert Path(state["last_run"]["summary"]).is_file()


# ---------------------------------------------------------------- data init derived

def derive_for(project: Path, engine: str) -> Path:
    """Meridian's copy of the data with population = 1, as init makes it."""
    from rapid_mmm.cli.init import POPULATION, derivation_note
    csv = project / "weekly.csv"
    derived = project / "rapid-mmm-models" / engine / "meridian_weekly.csv"
    raw = csv.read_bytes()
    built = derived_data.rebuild(raw, POPULATION)
    derived.write_bytes(built)
    note = derivation_note(csv, derived, raw, built, POPULATION, "About.", "2026-01-31")
    (derived.parent / "data_derivation_2026-01-31.json").write_text(json.dumps(note), encoding="utf-8")
    config = project / "rapid-mmm-models" / "configs" / f"{engine}.json"
    config.write_text(json.dumps({"csv_path": derived.as_posix()}), encoding="utf-8")
    return derived


def test_a_derived_copy_is_rebuilt_from_the_changed_data(capsys, project, fits):
    """Without this, Meridian would be fitted on last month's copy, or never again."""
    derived = derive_for(project, "hb")
    assert run(capsys)[0] == 0
    change_data(project)
    fits.ran.clear()
    code, out = run(capsys)
    assert code == 0, out
    assert fits.ran == ["pymc", "hb"]
    assert derived.read_bytes() == derived_data.rebuild(
        (project / "weekly.csv").read_bytes(), {"kind": "add_constant_column", "column": "population", "value": 1})
    info = json.loads((derived.parent / "model_info.json").read_text(encoding="utf-8"))
    checked = derived_data.check(derived.parent, info["data_fingerprint"])
    assert checked.problem is None and checked.source["file"] == "weekly.csv"


def test_a_failed_fit_puts_the_derived_copy_back(capsys, project, fits):
    derive_for(project, "hb")
    assert run(capsys)[0] == 0
    change_data(project)
    before = tree(project)
    fits.fails = "pymc"
    assert run(capsys)[0] == 1
    assert {k: v for k, v in tree(project).items() if "refresh-work" not in k} == before


# ---------------------------------------------------------------- grades

def test_new_fits_are_graded_again_and_unchanged_ones_arent(capsys, project, fits, monkeypatch):
    run_path = project / "report.json"
    run_path.write_text(json.dumps({**json.loads(run_path.read_text(encoding="utf-8")), "grades": "grades.json"}),
                        encoding="utf-8")
    (project / "grades.json").write_text("old grades", encoding="utf-8")
    graded = []

    def regrade(run_file, work):
        graded.append(run_file)
        return {project / "grades.json": b"new grades"}
    monkeypatch.setattr(refresh, "regrade", regrade)
    assert run(capsys)[0] == 0
    assert (project / "grades.json").read_text(encoding="utf-8") == "new grades"
    assert run(capsys)[0] == 0
    assert len(graded) == 1


# ---------------------------------------------------------------- an outcome that is a count (issues 152 and 153)

COUNT = {"outcome": "kpi", "outcome_column": "orders", "outcome_from": "name"}
MONEY = {"outcome": "revenue", "outcome_column": "revenue", "outcome_from": "name"}
IN_MERIDIAN = {**COUNT, "outcome_from": "config", "engine": "Google Meridian 2.2.2"}
OLDER_MERIDIAN = {"outcome": "revenue", "engine": "Google Meridian 2.2.2"}
AGAIN = "again with --outcome revenue."
IN_ITS_CONFIG = 'set "kpi_type" to "revenue" in its config, then run: rapid-mmm schedule run acme --force'
WITHOUT_A_FIT = 'set "kpi_type" to "revenue" in its config and export it again with --config.'
RENAME = "If it is money, rename the column in the data file and in every config"
IF_NOT = ' If not, set "kpi_type" to "non_revenue" in Meridian\'s config, then run: rapid-mmm schedule run acme --force'


def meridian_config(column: str, **said) -> dict:
    return {"coord_to_columns": {"kpi": column}, **said}


def test_a_count_skips_the_report_and_still_rebuilds_the_dashboard(capsys, project, fits, monkeypatch):
    """Nobody should think the report was forgotten: the summary, the last
    lines and the list say that it was left out, and why."""
    run_path, old = project / "report.json", tree(project / "results/report")
    run_path.write_text(json.dumps({**json.loads(run_path.read_text(encoding="utf-8")), "grades": "grades.json"}),
                        encoding="utf-8")
    monkeypatch.setattr(refresh, "regrade", lambda *a: {project / "grades.json": b"new grades"})
    fits.says = COUNT
    code, out = run(capsys)
    assert code == 0, out
    assert [json.loads((project / f"rapid-mmm-models/{m}/model_info.json").read_text(encoding="utf-8"))["fit"]
            for m in ("pymc", "hb")] == [1, 2]
    assert (project / "grades.json").read_text(encoding="utf-8") == "new grades"
    assert (project / "results/dashboard/index.html").read_text(encoding="utf-8") == "new page"
    assert tree(project / "results/report") == old                      # neither replaced nor removed
    summary = last("summary.txt").splitlines()
    assert summary[0].endswith(": done, without the report")
    at = summary.index("Report: skipped. The outcome of pymc and hb (orders) is a count, and the client report can't show "
                       f"one yet. If it is money, export pymc and hb {AGAIN}")
    assert summary[at + 1] == (f"The report still in {project / 'results' / 'report'} was made before this refresh. It "
                               "calls the outcome revenue, so don't use it.")
    made, _, rest = out.partition("Made:\n")[2].partition("Left out: ")
    assert "report.pdf" not in made and str(project / "results" / "dashboard" / "index.html") in made
    assert rest.splitlines() == ["the client report (the outcome, orders, is a count, and the report can't show one yet)",
                                 "Next: open the dashboard"]
    state = json.loads((home() / "state.json").read_text(encoding="utf-8"))
    assert state["last_run"]["ok"] is True and state["last_run"]["line"] == "done, without the report"

    for path in (project / "results/report").glob("report.*"):          # with no earlier report, nothing to warn about
        path.unlink()
    assert run(capsys)[0] == 0
    assert "Report: skipped." in last("summary.txt") and "The report still in" not in last("summary.txt")

    fits.says = MONEY                                                   # the report is back with the money
    code, out = run(capsys, "acme", "--force")
    assert code == 0 and "Left out" not in out and "Next: open the report" in out
    assert (project / "results/report/report.html").is_file() and "skipped" not in last("summary.txt")
    assert "left_out" not in json.loads((home() / "state.json").read_text(encoding="utf-8"))["last_run"]


@pytest.mark.parametrize("exports, config, line, short", [
    ({"hb": COUNT, "pymc": MONEY}, None,
     f"The outcome of hb (orders) is a count, and the client report can't show one yet. If it is money, export hb {AGAIN}",
     "the outcome, orders, is a count"),
    # Made before 0.12.4, so the run file's fit config says which column it was.
    ({"hb": {"outcome": "revenue"}}, {"target_column": "orders"},
     'hb is exported as "revenue", but its outcome column, orders, looks like a count, and the client report can\'t show '
     f"one yet. If it is money, export hb {AGAIN}", "the outcome, orders, looks like a count"),
    ({"hb": {"outcome": "revenue"}, "pymc": {"outcome": "revenue"}}, {"target_column": "orders"},
     'hb and pymc are exported as "revenue", but their outcome column, orders, looks like a count, and the client report '
     f"can't show one yet. If it is money, export hb and pymc {AGAIN}", "the outcome, orders, looks like a count"),
    ({"hb": {"outcome": "kpi"}}, None,
     f"The outcome of hb (kpi) is a count, and the client report can't show one yet. If it is money, export hb {AGAIN}",
     "the outcome is a count"),
    # Meridian takes it from its config, so one fitted as a count needs a new fit to be money.
    ({"meridian": IN_MERIDIAN}, None, "The outcome of meridian (orders) is a count, and the client report can't show one "
     f"yet. If it is money, {IN_ITS_CONFIG}", "the outcome, orders, is a count"),
    ({"hb": COUNT, "meridian": IN_MERIDIAN}, None, "The outcome of hb and meridian (orders) is a count, and the client "
     f"report can't show one yet. If it is money, export hb {AGAIN} For Meridian, {IN_ITS_CONFIG}",
     "the outcome, orders, is a count"),
    # One that was fitted as revenue is money already, once it records that someone says so.
    ({"meridian": OLDER_MERIDIAN}, meridian_config("orders"),
     'meridian is exported as "revenue", but its outcome column, orders, looks like a count, and the client report '
     f"can't show one yet. If it is money, {WITHOUT_A_FIT}", "the outcome, orders, looks like a count"),
    ({"hb": COUNT, "meridian": OLDER_MERIDIAN}, meridian_config("orders"), "The outcome of hb and meridian (orders) is a "
     f"count, and the client report can't show one yet. If it is money, export hb {AGAIN} For Meridian, {WITHOUT_A_FIT}",
     "the outcome, orders, is a count"),
    # init wrote revenue for this name by itself before 0.12.4, so its config can't say it: only another name can.
    ({"meridian": OLDER_MERIDIAN}, meridian_config("sign_ups", kpi_type="revenue"),
     'meridian is exported as "revenue", but its outcome column, sign_ups, looks like a count, and the client report '
     f"can't show one yet. {RENAME}.{IF_NOT}", "the outcome, sign_ups, looks like a count"),
    ({"hb": {**COUNT, "outcome_column": "sign_ups"},
      "meridian": {**OLDER_MERIDIAN, "outcome_column": "sign_ups", "outcome_from": "default"}}, None,
     f"The outcome of hb and meridian (sign_ups) is a count, and the client report can't show one yet. {RENAME}.{IF_NOT}",
     "the outcome, sign_ups, is a count"),
    ({"hb": {**COUNT, "outcome_column": "sign_ups"}, "meridian": {**IN_MERIDIAN, "outcome_column": "sign_ups"}}, None,
     f"The outcome of hb and meridian (sign_ups) is a count, and the client report can't show one yet. {RENAME}, and set "
     '"kpi_type" to "revenue" in Meridian\'s.', "the outcome, sign_ups, is a count"),
    # The other engines take --outcome for any name, with no Meridian model beside them.
    ({"hb": {**COUNT, "outcome_column": "sign_ups"}}, None,
     f"The outcome of hb (sign_ups) is a count, and the client report can't show one yet. If it is money, export hb {AGAIN}",
     "the outcome, sign_ups, is a count")])
def test_why_there_is_no_report(tmp_path, exports, config, line, short):
    assert refresh.no_report(run_with(tmp_path, exports, config), "acme") == (
        f"Report: skipped. {line}", f"the client report ({short}, and the report can't show one yet)")


def run_with(folder: Path, exports: dict, config) -> Path:
    for name, says in exports.items():
        (folder / name).mkdir()
        (folder / name / "model_info.json").write_text(json.dumps(says), encoding="utf-8")
    if config is not None:
        (folder / "fit.json").write_text(json.dumps(config), encoding="utf-8")
    path = folder / "report.json"
    path.write_text(json.dumps({"models": {n: {"export": n, "engine": n} for n in exports},
                                **({"config": "fit.json"} if config is not None else {})}), encoding="utf-8")
    return path


@pytest.mark.parametrize("says, config", [
    (MONEY, None), ({"outcome": "sales"}, {"target_column": "orders"}), ({"outcome": "revenue"}, None),
    ({"outcome": "revenue", "outcome_column": "bookings", "outcome_from": "option"}, {"target_column": "bookings"}),
    ({"outcome": "revenue"}, ["not a config"])])
def test_money_and_an_outcome_someone_gave_as_money_have_their_report(tmp_path, says, config):
    assert refresh.no_report(run_with(tmp_path, {"hb": says}, config), "acme") is None


def test_meridian_goes_by_its_own_config_before_the_run_files(tmp_path):
    """Its config says that bookings are money. The run file names one that doesn't."""
    path = run_with(tmp_path, {"meridian": OLDER_MERIDIAN}, meridian_config("bookings"))
    assert "bookings, looks like a count" in refresh.no_report(path, "acme")[0]
    (tmp_path / "configs").mkdir()
    (tmp_path / "configs" / "meridian.json").write_text(json.dumps(meridian_config("bookings", kpi_type="revenue")),
                                                        encoding="utf-8")
    assert refresh.no_report(path, "acme") is None


def test_another_engines_config_doesnt_stop_meridians_report(tmp_path):
    """Meridian's results are in revenue when its own config prices the
    orders, and the run file's config is hb's: it only names the column."""
    path = run_with(tmp_path, {"hb": MONEY, "meridian": OLDER_MERIDIAN}, {"target_column": "orders"})
    (tmp_path / "meridian" / "data_profile.json").write_text('{"columns": {"outcome": "orders"}}', encoding="utf-8")
    assert refresh.no_report(path, "acme") is None


@pytest.mark.parametrize("fitted_on, now", [("orders", "revenue"), ("revenue", "orders")])
def test_an_older_export_goes_by_the_column_of_its_own_fit(tmp_path, fitted_on, now):
    """From 0.12.2 a fit writes down which column it read. Its config may name another by now."""
    path = run_with(tmp_path, {"hb": {"outcome": "revenue"}}, {"target_column": now})
    (tmp_path / "hb" / "data_profile.json").write_text(json.dumps({"columns": {"outcome": fitted_on}}), encoding="utf-8")
    skipped = refresh.no_report(path, "acme")
    assert skipped is None if fitted_on == "revenue" else "outcome column, orders, looks like a count" in skipped[0]


def test_a_count_that_meridian_takes_as_revenue_is_in_the_summary(capsys, project, fits):
    """The fit says it before it starts, in a log that nobody opens after a scheduled refresh."""
    pytest.importorskip("pandas")
    from rapid_mmm.meridian_export import looks_like_a_count
    said = looks_like_a_count(meridian_config("sign_ups", kpi_type="revenue"), "meridian.json")
    assert said == ("meridian.json says the outcome is revenue, but its column, sign_ups, looks like a count. If it is a "
                    'count, set "kpi_type" to "non_revenue" there and fit the model again. If it is money, rename the '
                    "column in the data file, then run rapid-mmm init and the fit again: no client report is built until "
                    "then.")
    fits.during = lambda: print(f"Sampling: 10%\n{said}\nSampling: 100%")
    assert run(capsys)[0] == 0
    assert last("summary.txt").splitlines().count(said) == 1 and "Sampling" not in last("summary.txt")


def test_with_no_report_the_summary_says_how_to_settle_the_outcome(capsys, project, fits):
    """The page says what it did with it. How to settle it is for whoever
    keeps the schedule, and without a run file no line on the report says it."""
    path = home() / "schedule.json"
    path.write_text(json.dumps({**json.loads(path.read_text(encoding="utf-8")), "run": None}), encoding="utf-8")
    fits.told = ["pymc was exported as revenue, but its outcome column, orders, looks like a count."]
    assert run(capsys)[0] == 0
    summary = last("summary.txt").splitlines()
    at = summary.index(f"Dashboard: {project / 'results' / 'dashboard' / 'index.html'}")
    assert summary[at + 1:at + 2] == fits.told


@pytest.mark.parametrize("version", [1, 2])
def test_an_outcome_given_since_the_schedule_was_made_stays(capsys, project, fits, version):
    """bookings can be money. Once someone exported them again as revenue, a
    refit goes back neither to the column's name nor to what the schedule
    copied before. --fit-args still come last, and Meridian has no --outcome."""
    path, models = home() / "schedule.json", project / "rapid-mmm-models"
    spec = json.loads(path.read_text(encoding="utf-8"))
    spec["fits"].append({**spec["fits"][1], "engine": "meridian", "out": str(models / "meridian")})
    shutil.copytree(models / "hb", models / "meridian")
    name = ["--model-name", "Shop"]
    for fit, args in zip(spec["fits"], (name, ["--outcome", "kpi", *name, "--outcome", "orders"], name)):
        fit["args"] = args
    path.write_text(json.dumps({**spec, "version": version}), encoding="utf-8")
    assert run(capsys)[0] == 0
    for engine, says in (("pymc", "option"), ("hb", "option"), ("meridian", "")):
        at = models / engine / "model_info.json"
        now = {"outcome": "revenue", "outcome_from": says} if says else {"outcome": "kpi"}
        at.write_text(json.dumps({**json.loads(at.read_text(encoding="utf-8")), **now}), encoding="utf-8")
    fits.commands.clear()
    assert run(capsys)[0] == 0 and fits.commands == []                  # no new fit for it, and nothing to say
    assert "command changed" not in last("summary.txt")
    change_data(project)
    assert run(capsys)[0] == 0
    assert [cmd[5:] for cmd in fits.commands] == [
        ["--outcome", "revenue", *name], ["--outcome", "revenue", *name, "--outcome", "orders"], name]


def test_a_schedule_from_0_12_3_lets_each_fit_read_its_outcome(capsys, project, fits):
    """It repeated the "revenue" of the last export, which nobody had chosen,
    so orders were money again at every refresh. One given with --fit-args
    comes after the others and stays, and so does another name."""
    path = home() / "schedule.json"
    spec = json.loads(path.read_text(encoding="utf-8"))
    spec["fits"].append({**spec["fits"][1], "out": str(project / "rapid-mmm-models/robyn")})
    shutil.copytree(project / "rapid-mmm-models/hb", project / "rapid-mmm-models/robyn")
    copied = ["--outcome", "revenue", "--model-name", "Shop"]
    for fit, args in zip(spec["fits"], (copied, [*copied, "--outcome", "revenue"], ["--outcome", "kpi"])):
        fit["args"] = args
    # A refresh by 0.12.3 kept the whole command with what it fitted.
    path.write_text(json.dumps({**spec, "version": 2}), encoding="utf-8")
    assert run(capsys)[0] == 0 and fits.commands[0][-4:] == copied
    path.write_text(json.dumps({**spec, "version": 1}), encoding="utf-8")
    fits.ran.clear()
    assert run(capsys)[0] == 0 and fits.ran == []                       # no new fit for it, and nothing to say
    assert "command changed" not in last("summary.txt")
    change_data(project)
    fits.commands.clear()
    assert run(capsys)[0] == 0
    assert [cmd[5:] for cmd in fits.commands] == [
        ["--model-name", "Shop"], ["--model-name", "Shop", "--outcome", "revenue"], ["--outcome", "kpi"]]


@pytest.fixture
def business_f(tmp_path, monkeypatch):
    """A project holding business F's own exports, configs and grading,
    with the real grading, report and dashboard."""
    pytest.importorskip("pandas")
    pytest.importorskip("reportlab")
    pytest.importorskip("pptx")
    source = ROOT / "data" / "business_f"
    folder = tmp_path / "business f"
    shutil.copytree(source, folder, ignore=shutil.ignore_patterns("aa_check", "prior_sensitivity", "truth.json"))
    # A project of the two models this schedule refits. The sample has had
    # Meridian too since 2026-12-23; no refit here would give it the new data.
    pair = ("hb_fit", "pymc_fit")
    for name, narrowed in (("models.json", lambda d: {m: d[m] for m in pair}),
                           ("grading.json", lambda d: {**d, "models": {m: d["models"][m] for m in pair}}),
                           ("report_2026-12-19.json", lambda d: {**d, "grades": "grades.json"})):
        p = folder / name
        p.write_text(json.dumps(narrowed(json.loads(p.read_text(encoding="utf-8")))), encoding="utf-8")
    place = home()
    place.mkdir(parents=True)
    fits_ = [{"engine": e, "config": str(folder / "configs" / f"{e}.json"), "out": str(folder / f"{e}_fit"),
              "program": "fit", "args": []} for e in ("hb", "pymc")]
    (place / "schedule.json").write_text(json.dumps({
        "name": "acme", "folder": str(ROOT), "cron": "0 6 1 * *", "models": str(folder), "fits": fits_,
        "run": str(folder / "report_2026-12-19.json"), "out": str(folder / "results"), "check_data": True,
        "env": {"RAPID_MMM_HOME": os.environ["RAPID_MMM_HOME"]}}), encoding="utf-8")

    def fit(cmd, env):
        """The committed export, stamped with the data as it is now."""
        out = Path(cmd[cmd.index("--out") + 1])
        info = json.loads((out / "model_info.json").read_text(encoding="utf-8"))
        info["data_fingerprint"] = data_fingerprint(folder / "weekly.csv")
        (out / "model_info.json").write_text(json.dumps(info), encoding="utf-8")
        return 0
    monkeypatch.setattr(refresh, "run_fit", fit)
    return folder


def test_the_real_report_dashboard_and_grades_on_business_f(capsys, business_f):
    csv = business_f / "weekly.csv"
    csv.write_bytes(csv.read_bytes().rstrip(b"\n") + b"\n\n")          # another file, the same numbers
    code, out = run(capsys)
    assert code == 0, out
    grades = json.loads((business_f / "grades.json").read_text(encoding="utf-8"))
    assert {m["data_fingerprint"]["sha256"] for m in grades["models"].values()} == {data_fingerprint(csv)["sha256"]}
    assert {m["export"] for m in grades["models"].values()} == {"hb_fit", "pymc_fit"}
    assert (business_f / "results/report/report.pdf").read_bytes().startswith(b"%PDF")
    for kind in REPORT_FORMATS:                     # every format the report command writes by default
        assert (business_f / f"results/report/report.{kind}").stat().st_size > 10_000, kind
    page = (business_f / "results/dashboard/index.html").read_text(encoding="utf-8")
    assert "refresh-work" not in page and str(business_f.parent) not in page


# ---------------------------------------------------------------- the no-media forecast (issue 177)

HELD_OUT = {"dates": [["2025-09-01", "2025-10-06"]]}                   # the last six of 40 weeks
OLD = "Forecast: out of date. The no-media forecast in arima was made on "
SO = ", so the models' health verdicts leave it out. To make it again, "


def write_weeks(csv: Path, n: int = 40, corrected: int = 0, start: bytes = b"") -> None:
    """A weekly file, with one figure `corrected` by so much."""
    rows = [f"{date(2025, 1, 6) + timedelta(7 * i)},{1000 + 7 * i + (corrected if i == 5 else 0)},{i % 3},{50 + i}"
            for i in range(n)]
    csv.write_bytes(start + "\n".join(["date,revenue,promo,tv", *rows, ""]).encode())


def change(path: Path, **keys) -> None:
    """The JSON file with these keys changed. None takes one out."""
    said = {**(json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}), **keys}
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps({k: v for k, v in said.items() if v is not None}), encoding="utf-8")


@pytest.fixture
def forecast(capsys, project, fits, monkeypatch):
    """Two models with held-out weeks and a no-media forecast made on their
    file, which the run file names and `models.json` lists. Gives the lines a
    refresh says about it, with its command as a list."""
    from rapid_mmm.cli import engine_setup
    monkeypatch.setattr(engine_setup, "shown", json.dumps)
    models = project / "rapid-mmm-models"
    write_weeks(project / "weekly.csv")
    for engine in ("pymc", "hb"):
        change(models / f"configs/{engine}.json", geo_column=None, date_column="date", target_column="revenue",
               control_columns=["promo"], media_columns={"tv": "tv"}, holdout=HELD_OUT, currency="CAD")
    change(models / "arima/model_info.json", kind="benchmark", model_name="arima-benchmark", outcome="revenue",
           outcome_from="name", currency="CAD", data_fingerprint=data_fingerprint(project / "weekly.csv"))
    change(models / "models.json", arima="arima")
    change(project / "report.json", benchmark="rapid-mmm-models/arima")
    fits.says = {"health": {"holdout_window": HELD_OUT}}

    def said() -> list[str]:
        code, out = run(capsys)
        assert code == 0, out
        lines = [line for line in last("summary.txt").splitlines() if line.startswith("Forecast")]
        assert all(line in out for line in lines)
        return lines
    assert said() == []                                 # new fits, and a forecast on the same data
    return said


def command(project: Path, *options: str) -> str:
    models = (project / "rapid-mmm-models").resolve()
    return json.dumps(["rapid-mmm-benchmark-arima", "--config", str(project / "rapid-mmm-models/configs/pymc.json"),
                       "--out", str(models / "arima"), *options])


def test_a_forecast_on_older_data_is_said_until_it_is_made_again(project, forecast, monkeypatch):
    """No model is compared with it, so one that it beats goes up to "Healthy"."""
    from rapid_mmm import arima_benchmark
    write_weeks(project / "weekly.csv", corrected=5)
    line = (f"{OLD}another version of weekly.csv{SO}run: {command(project)} and then: rapid-mmm schedule run acme")
    assert forecast() == [line]
    assert forecast() == [line]                         # nothing was fitted this time, and it is as old as before

    def write(export, out):                             # what the command writes, without the forecast's own library
        change(Path(out) / "model_info.json", data_fingerprint=export["model_info"]["data_fingerprint"])
        return out
    monkeypatch.setattr(arima_benchmark, "run", lambda config, *_: {"model_info": {
        "notes": {}, "primary": None, "secondary": None, "data_fingerprint": data_fingerprint(config["csv_path"])}})
    monkeypatch.setattr(arima_benchmark, "write_benchmark", write)
    monkeypatch.setattr(arima_benchmark.data_check, "for_command", lambda *_: None)
    arima_benchmark.main(json.loads(command(project))[1:])
    assert forecast() == []


@pytest.mark.parametrize("holdout, first", [
    (HELD_OUT, "change the holdout's end date to 2025-10-13"),
    ({"dates": [["2025-05-05", "2025-05-12"], *HELD_OUT["dates"]]}, "set the holdout to one range of dates: "),
])
def test_when_the_held_out_weeks_have_to_move_it_says_that_first(project, forecast, holdout, first):
    """The forecast's command stops when they don't end on the file's last week."""
    for engine in ("pymc", "hb"):
        change(project / f"rapid-mmm-models/configs/{engine}.json", holdout=holdout)
    write_weeks(project / "weekly.csv", n=41)
    (line,) = forecast()
    assert line.startswith(f"{OLD}another version of weekly.csv{SO}first {first}")
    assert line.endswith(f" in every config. Then run: {command(project)} and: rapid-mmm schedule run acme --force")


def test_the_command_repeats_the_options_the_forecast_was_made_with(project, forecast):
    models = project / "rapid-mmm-models"
    change(models / "arima/model_info.json", model_name="no media", outcome_from="option",
           data_check={"ran": False, "reason": "the strike in May is real"})
    change(models / "configs/pymc.json", currency=None)
    write_weeks(project / "weekly.csv", corrected=5)
    (line,) = forecast()
    assert command(project, "--outcome", "revenue", "--currency", "CAD", "--model-name", "no media", "--skip-check",
                   "the strike in May is real") in line


def test_a_schedule_of_meridian_alone_gets_no_command(project, forecast):
    """The forecast can't read Meridian's config."""
    place = home() / "schedule.json"
    spec = json.loads(place.read_text(encoding="utf-8"))
    change(place, fits=[{**spec["fits"][0], "engine": "meridian", "program": "rapid-mmm-fit-meridian"}])
    write_weeks(project / "weekly.csv", corrected=5)
    assert forecast() == [f"{OLD}another version of weekly.csv{SO}run rapid-mmm-benchmark-arima with the config and "
                          "the options it was made with, and then: rapid-mmm schedule run acme"]


def new_file(project: Path) -> None:
    write_weeks(project / "weekly_december.csv", corrected=9)           # other data, so the models are fitted again
    for engine in ("pymc", "hb"):
        change(project / f"rapid-mmm-models/configs/{engine}.json",
               csv_path=(project / "weekly_december.csv").as_posix())


def test_a_forecast_the_run_file_names_is_these_models_own(project, forecast):
    new_file(project)
    (line,) = forecast()
    assert line.startswith(f"{OLD}weekly.csv{SO}run: ")


@pytest.mark.parametrize("beside", ["rapid-mmm-models", "."])
def test_one_that_only_models_json_lists_may_be_another_brands(project, forecast, beside):
    """It's these models' own only when the file has the same name."""
    models = project / "rapid-mmm-models"
    change(project / "report.json", benchmark=None)
    (models / "models.json").unlink()
    change(project / beside / "models.json", arima="arima" if beside != "." else "rapid-mmm-models/arima")
    write_weeks(project / "weekly.csv", corrected=5)
    (line,) = forecast()
    assert line.startswith(f"{OLD}another version of weekly.csv{SO}")
    new_file(project)
    assert forecast() == []


def test_only_forecasts_are_called_forecasts(project, forecast):
    """Not an older fit on last month's data, nor a truth folder. One that can't be read stops nothing, and one that
    doesn't say what it was made on isn't called old."""
    models = project / "rapid-mmm-models"
    then = json.loads((models / "arima/model_info.json").read_text(encoding="utf-8"))
    change(models / "hb_in_may/model_info.json", data_fingerprint=then["data_fingerprint"])
    change(models / "truth/model_info.json", **then)
    change(models / "unread/model_info.json")
    (models / "unread/model_info.json").write_text("{", encoding="utf-8")
    change(models / "models.json", hb_in_may="hb_in_may", truth="truth", unread="unread")
    write_weeks(project / "weekly.csv", corrected=5)
    (line,) = forecast()
    assert line.startswith(OLD)
    change(models / "arima/model_info.json", data_fingerprint=None)
    assert forecast() == []


def test_a_forecast_on_the_file_isnt_old_beside_models_that_read_a_copy(project, forecast):
    """A copy with a population column, as Meridian's, is the same data."""
    models = project / "rapid-mmm-models"
    for engine in ("pymc", "hb"):
        derive_for(project, engine)
    write_weeks(project / "weekly.csv", corrected=5)
    change(models / "arima/model_info.json", data_fingerprint=data_fingerprint(project / "weekly.csv"))
    assert forecast() == []
    fitted_on = json.loads((models / "hb/model_info.json").read_text(encoding="utf-8"))["data_fingerprint"]
    assert fitted_on["file"] == "meridian_weekly.csv"


def test_models_without_held_out_weeks_were_never_compared_with_it(project, forecast, fits):
    fits.says = {"health": {}}
    write_weeks(project / "weekly.csv", corrected=5)
    assert forecast() == []


def test_the_copy_that_the_configs_read_counts_as_the_file(capsys, project, forecast):
    """init gives a file with a byte-order mark a copy without it, and the
    models and the forecast are made on that copy."""
    from rapid_mmm import cli
    models, mark = project / "rapid-mmm-models", b"\xef\xbb\xbf"
    write_weeks(project / "weekly.csv", start=mark)
    cli.main(["init", str(project / "weekly.csv"), "--date", "date", "--outcome", "revenue", "--channels", "tv",
              "--controls", "promo", "--out", str(project / "made"), "--currency", "CAD"])
    capsys.readouterr()
    copy = Path(json.loads(next((project / "made").rglob("hb.json")).read_text(encoding="utf-8"))["csv_path"])
    assert data_fingerprint(copy)["sha256"] != data_fingerprint(project / "weekly.csv")["sha256"]
    for engine in ("pymc", "hb"):
        change(models / f"configs/{engine}.json", csv_path=str(copy))
    change(models / "arima/model_info.json", data_fingerprint=data_fingerprint(copy))
    assert forecast() == []
    write_weeks(project / "weekly.csv", corrected=5, start=mark)
    (line,) = forecast()
    assert line.startswith(f"{OLD}another version of weekly.csv{SO}run: ")
