"""`rapid-mmm schedule run`: one refresh, as the scheduler starts it.

The fits, the grading and the two builds are faked (each is one function in
`cli.refresh`); the copies, the swap and the putting back are real. The
last tests run the real report, dashboard and grading on business F.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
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
        self.envs: list[dict] = []
        self.fails: str | None = None
        self.during = None                              # called while a fit runs

    def __call__(self, cmd, env):
        config = json.loads(Path(cmd[cmd.index("--config") + 1]).read_text(encoding="utf-8"))
        out = Path(cmd[cmd.index("--out") + 1])
        name = out.name
        assert "refresh-work" in out.parts              # never fitted into the live export
        register_export(out)                            # as each real fit does
        self.ran.append(name)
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
            {"fit": len(self.ran), "data_fingerprint": data_fingerprint(config["csv_path"])}), encoding="utf-8")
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
