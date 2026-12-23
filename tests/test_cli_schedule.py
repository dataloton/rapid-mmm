"""`rapid-mmm schedule add`, `list` and `remove`.

No test reaches a real scheduler: `schedulers.run`, the one function that
starts schtasks or crontab, is replaced for every test by `FakeOS`, which
keeps the tasks and the crontab in memory. Both schedulers are tested on
every system.
"""

from __future__ import annotations

import json
import shlex
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from rapid_mmm import cli, commands, errors
from rapid_mmm.cli import connect, schedule, schedulers

NS = {"t": "http://schemas.microsoft.com/windows/2004/02/mit/task"}
OTHER_LINES = "MAILTO=me@example.com\n# my own job\n15 2 * * * /usr/bin/backup --all\n"


class FakeOS:
    """Task Scheduler and one user's crontab, in memory."""

    def __init__(self):
        self.tasks: dict[str, str] = {}
        self.crontab: str | None = None
        self.calls: list[list[str]] = []
        self.refuses: str | None = None              # what a write is refused with
        self.unreadable: str | None = None           # what `crontab -l` fails with

    def __call__(self, cmd, stdin=None):
        cmd = [str(c) for c in cmd]
        self.calls.append(cmd)
        return self.schtasks(cmd) if "schtasks" in Path(cmd[0]).name else self.cron(cmd, stdin)

    def schtasks(self, cmd):
        name = cmd[cmd.index("/TN") + 1]
        if "/Query" in cmd:
            return (0, self.tasks[name]) if name in self.tasks else (1, "ERROR: cannot find the file specified.")
        if self.refuses:
            return 1, self.refuses
        if "/Create" in cmd:
            self.tasks[name] = Path(cmd[cmd.index("/XML") + 1]).read_bytes().decode("utf-16")
            return 0, "SUCCESS"
        assert "/Delete" in cmd, cmd
        del self.tasks[name]
        return 0, "SUCCESS"

    def cron(self, cmd, stdin):
        if cmd[1:] == ["-l"]:
            if self.unreadable:
                return 1, self.unreadable
            return (1, "no crontab for me") if self.crontab is None else (0, self.crontab)
        assert cmd[1:] == ["-"], cmd
        if self.refuses:
            return 1, self.refuses
        self.crontab = stdin
        return 0, ""

    def changes(self):
        return [c for c in self.calls if "/Query" not in c and c[1:] != ["-l"]]


@pytest.fixture(autouse=True)
def fake_os(monkeypatch):
    fake = FakeOS()
    monkeypatch.setattr(schedulers, "run", fake)
    monkeypatch.setattr(schedule, "starts", lambda python: None)
    monkeypatch.setattr(connect, "interactive", lambda: True)
    monkeypatch.setattr(connect, "ask", lambda question: "y")
    monkeypatch.setattr(errors, "require_extra", lambda extra, what: None)
    for name in ("MMM_EXPERIMENTS", "MMM_RUNS", "RSCRIPT"):
        monkeypatch.delenv(name, raising=False)
    return fake


@pytest.fixture(params=["win32", "linux"])
def system(request, monkeypatch):
    monkeypatch.setattr(errors, "platform_name", lambda: request.param)
    return request.param


def fitted(models: Path, engine: str, **info) -> Path:
    """A models folder as `init` and one engine's fit leave it."""
    (models / "configs").mkdir(parents=True, exist_ok=True)
    (models / "configs" / f"{engine}.json").write_text(
        json.dumps({"csv_path": (models.parent / "weekly.csv").as_posix()}), encoding="utf-8")
    (models / engine).mkdir(exist_ok=True)
    (models / engine / "model_info.json").write_text(
        json.dumps({"outcome": "revenue", "currency": "USD", "model_name": f"{engine}-mmm", **info}),
        encoding="utf-8")
    return models / engine


def engine_env(folder: Path, engine: str) -> Path:
    """An environment as `rapid-mmm setup` makes it, for either system."""
    env = folder / f".venv-{engine}"
    from rapid_mmm.cli import engine_setup as es
    for where, end in ((env / "Scripts", ".exe"), (env / "bin", "")):
        where.mkdir(parents=True)
        (where / (es.FIT[engine] + end)).write_text("", encoding="utf-8")
        (where / f"python{end}").write_text("", encoding="utf-8")
    return env


@pytest.fixture
def here(tmp_path, monkeypatch):
    """A project folder with a space in its name and hb fitted once."""
    folder = tmp_path / "Acme UK"
    folder.mkdir()
    (folder / "weekly.csv").write_text("date,revenue\n2026-01-05,1\n", encoding="utf-8")
    fitted(folder / "rapid-mmm-models", "hb")
    engine_env(folder, "hb")
    monkeypatch.chdir(folder)
    return folder.resolve()


def run(capsys, *argv) -> tuple[int, str]:
    old, sys.argv = sys.argv, ["rapid-mmm", "schedule", *map(str, argv)]
    try:
        code = commands.rapid_mmm() or 0
    except SystemExit as e:
        code = e.code or 0
    finally:
        sys.argv = old
    got = capsys.readouterr()
    return code, got.out + got.err


def record(name="acme-uk") -> dict:
    path = errors.user_data_dir() / "schedules" / name / "schedule.json"
    return json.loads(path.read_text(encoding="utf-8"))


def three_parts(out: str) -> None:
    assert "What happened:" in out and "Why:" in out and "What to do:" in out, out
    assert "Traceback" not in out
    # Refused by schedule, for a reason it knows: not an unknown command, nor a bug report.
    assert "has no command" not in out and "Something went wrong" not in out, out


# ---------------------------------------------------------------- when

def test_it_is_a_subcommand():
    assert "schedule" in cli.SUBCOMMANDS


@pytest.mark.parametrize("argv, cron, said", [
    ((), "0 6 1 * *", "monthly, on day 1 at 06:00"),
    (("--every", "weekly", "--at", "18:30"), "30 18 * * 1", "weekly, on Monday at 18:30"),
    (("--every", "quarterly"), "0 6 1 1,4,7,10 *", "quarterly, on day 1 of January, April, July and October at 06:00"),
    (("--cron", "15 7 * * mon-fri"), "15 7 * * mon-fri", 'on the cron expression "15 7 * * mon-fri"')])
def test_how_often(capsys, here, system, argv, cron, said):
    code, out = run(capsys, "add", "--yes", *argv)
    assert code == 0, out
    assert record()["cron"] == cron
    assert said in out


@pytest.mark.parametrize("expression", [
    "0 6 1 *", "61 6 1 * *", "0 24 1 * *", "0 6 0 * *", "0 6 1 13 *", "0 6 * * 8", "0 6 5-1 * *",
    "0 6 */0 * *", "@monthly", "a b c d e", "0 6 30 2 *", "0 6 */2 * 1"])
def test_a_cron_expression_that_cant_be_used_is_refused(capsys, here, fake_os, system, expression):
    code, out = run(capsys, "add", "--yes", "--cron", expression)
    assert code == 1
    three_parts(out)
    assert expression in out
    assert fake_os.changes() == []


@pytest.mark.parametrize("argv", [("--at", "25:00"), ("--at", "six"), ("--cron", "0 6 1 * *", "--at", "07:00"),
                                  ("--cron", "0 6 1 * *", "--every", "weekly")])
def test_a_time_that_cant_be_used_is_refused(capsys, here, fake_os, argv):
    code, out = run(capsys, "add", "--yes", *argv)
    assert code == 1
    three_parts(out)
    assert fake_os.changes() == []


def triggers(expression):
    root = ET.fromstring(schedulers.task_xml(expression, ["python", "x"], "C:\\work", "about", "2026-12-23"))
    return root.findall("t:Triggers/t:CalendarTrigger", NS)


def names(node, path):
    return [child.tag.split("}")[1] for child in node.find(path, NS)]


def test_cron_as_windows_triggers():
    (monthly,) = triggers("0 6 1 * *")
    assert monthly.find("t:StartBoundary", NS).text == "2026-12-23T06:00:00"
    assert [d.text for d in monthly.findall("t:ScheduleByMonth/t:DaysOfMonth/t:Day", NS)] == ["1"]
    assert len(names(monthly, "t:ScheduleByMonth/t:Months")) == 12
    (quarterly,) = triggers("0 6 1 1,4,7,10 *")
    assert names(quarterly, "t:ScheduleByMonth/t:Months") == ["January", "April", "July", "October"]
    (weekly,) = triggers("0 6 * * 5-7")
    assert set(names(weekly, "t:ScheduleByWeek/t:DaysOfWeek")) == {"Friday", "Saturday", "Sunday"}
    (daily,) = triggers("5 6 * * *")
    assert daily.find("t:ScheduleByDay/t:DaysInterval", NS).text == "1"
    twice = triggers("0 6,18 * * *")
    assert [t.find("t:StartBoundary", NS).text[11:] for t in twice] == ["06:00:00", "18:00:00"]


def test_a_weekday_in_some_months_and_a_day_or_a_weekday():
    (some,) = triggers("0 6 * 1,2 mon")
    by = "t:ScheduleByMonthDayOfWeek"
    assert [w.text for w in some.findall(f"{by}/t:Weeks/t:Week", NS)] == ["1", "2", "3", "4", "Last"]
    assert names(some, f"{by}/t:DaysOfWeek") == ["Monday"]
    assert names(some, f"{by}/t:Months") == ["January", "February"]
    # cron runs on the 1st and on every Monday when both are given
    both = triggers("0 6 1 * 1")
    assert [len(t.findall("t:ScheduleByMonth", NS)) for t in both] == [1, 0]
    assert [len(t.findall("t:ScheduleByWeek", NS)) for t in both] == [0, 1]


def test_more_times_than_task_scheduler_takes_is_refused():
    with pytest.raises(errors.UserValueError, match="48"):
        schedulers.task_xml("* * * * *", ["python"], "C:\\work", "about", "2026-12-23")


# ---------------------------------------------------------------- what is set up

def test_windows_gets_a_task_that_catches_up_and_quotes_its_paths(capsys, here, fake_os, monkeypatch):
    monkeypatch.setattr(errors, "platform_name", lambda: "win32")
    code, out = run(capsys, "add")
    assert code == 0, out
    xml = fake_os.tasks["\\rapid-mmm\\acme-uk"]
    root = ET.fromstring(xml)
    assert root.find("t:Settings/t:StartWhenAvailable", NS).text == "true"
    assert root.find("t:Settings/t:DisallowStartIfOnBatteries", NS).text == "false"
    assert root.find("t:Settings/t:MultipleInstancesPolicy", NS).text == "IgnoreNew"
    spec = errors.user_data_dir() / "schedules" / "acme-uk" / "schedule.json"
    argument = root.find("t:Actions/t:Exec/t:Arguments", NS).text
    assert argument == subprocess.list2cmdline(["-P", "-m", "rapid_mmm.cli.schedule", "run", str(spec)])
    assert root.find("t:Actions/t:Exec/t:WorkingDirectory", NS).text == str(here)
    assert "\n".join("    " + line for line in xml.splitlines()) in out        # the exact task was shown


def test_cron_gets_two_lines_and_keeps_every_other(capsys, here, fake_os, monkeypatch):
    monkeypatch.setattr(errors, "platform_name", lambda: "linux")
    fake_os.crontab = OTHER_LINES
    code, out = run(capsys, "add")
    assert code == 0, out
    assert fake_os.crontab.startswith(OTHER_LINES)
    marker, line = fake_os.crontab[len(OTHER_LINES):].splitlines()
    assert marker == "# rapid-mmm schedule: acme-uk"
    assert line.startswith("0 6 1 * * ")
    spec = errors.user_data_dir() / "schedules" / "acme-uk" / "schedule.json"
    words = shlex.split(line.split(" ", 5)[5].replace("\\%", "%"))
    assert words[1:6] == ["-P", "-m", "rapid_mmm.cli.schedule", "run", str(spec)]
    assert marker in out and line in out                       # the exact lines were shown
    backup = next(spec.parent.glob("crontab.backup-*"))
    assert backup.read_text(encoding="utf-8") == OTHER_LINES


def test_a_percent_sign_is_escaped_for_cron():
    line = schedulers.cron_line("0 6 1 * *", ["/opt/100% me/python", "run"])
    assert line == "0 6 1 * * '/opt/100\\% me/python' run >/dev/null 2>&1"


@pytest.mark.parametrize("said", ["crontabs/me/: fopen: Permission denied", ""])
def test_a_crontab_that_cant_be_read_is_never_replaced(capsys, here, fake_os, monkeypatch, said):
    monkeypatch.setattr(errors, "platform_name", lambda: "linux")
    fake_os.unreadable = said or "x"
    code, out = run(capsys, "add", "--yes")
    assert code == 1
    three_parts(out)
    assert fake_os.changes() == []
    assert not (errors.user_data_dir() / "schedules" / "acme-uk" / "schedule.json").exists()


# ---------------------------------------------------------------- shown first, then asked

def test_print_only_shows_the_change_and_makes_nothing(capsys, here, fake_os, system):
    code, out = run(capsys, "add", "--print-only")
    assert code == 0, out
    assert fake_os.changes() == []
    assert not (errors.user_data_dir() / "schedules").exists()
    assert ("schtasks" if system == "win32" else "crontab") in out
    assert "rapid-mmm-fit-hb" in out
    assert "Made: nothing" in out


def test_no_changes_nothing(capsys, here, fake_os, system, monkeypatch):
    monkeypatch.setattr(connect, "ask", lambda question: "")
    code, out = run(capsys, "add")
    assert code == 0
    assert fake_os.changes() == []
    assert not (errors.user_data_dir() / "schedules").exists()
    assert "you answered no" in out


def test_nobody_to_ask_says_which_flag(capsys, here, fake_os, system, monkeypatch):
    monkeypatch.setattr(connect, "interactive", lambda: False)
    code, out = run(capsys, "add")
    assert code == 1
    three_parts(out)
    assert "--yes" in out and "--print-only" in out
    assert fake_os.changes() == []


def test_a_closed_input_is_nobody_to_ask(capsys, here, fake_os, monkeypatch):
    def closed(question):
        raise EOFError
    monkeypatch.setattr(connect, "ask", closed)
    code, out = run(capsys, "add")
    assert code == 1
    three_parts(out)
    assert fake_os.changes() == []


def test_a_scheduler_that_refuses_leaves_no_schedule_behind(capsys, here, fake_os, system):
    fake_os.refuses = "Access is denied."
    code, out = run(capsys, "add", "--yes")
    assert code == 1
    three_parts(out)
    assert "Access is denied" in out
    assert not (errors.user_data_dir() / "schedules" / "acme-uk" / "schedule.json").exists()


def test_a_refused_update_keeps_the_schedule_that_was_there(capsys, here, fake_os, system):
    assert run(capsys, "add", "--yes")[0] == 0
    fake_os.refuses = "Access is denied."
    assert run(capsys, "add", "--yes", "--every", "weekly")[0] == 1
    assert record()["cron"] == "0 6 1 * *"


def test_the_same_schedule_again_changes_nothing(capsys, here, fake_os, system):
    assert run(capsys, "add", "--yes")[0] == 0
    before = len(fake_os.changes())
    code, out = run(capsys, "add", "--yes")
    assert code == 0 and "already" in out
    assert len(fake_os.changes()) == before


def test_an_update_replaces_the_one_that_was_there(capsys, here, fake_os, system):
    fake_os.crontab = OTHER_LINES
    assert run(capsys, "add", "--yes")[0] == 0
    code, out = run(capsys, "add", "--yes", "--every", "weekly")
    assert code == 0, out
    assert record()["cron"] == "0 6 * * 1"
    if system == "linux":
        assert fake_os.crontab.count("# rapid-mmm schedule: acme-uk") == 1
        assert fake_os.crontab.startswith(OTHER_LINES)
        assert "0 6 1 * *" not in fake_os.crontab
    else:
        assert list(fake_os.tasks) == ["\\rapid-mmm\\acme-uk"]
        assert "ScheduleByWeek" in fake_os.tasks["\\rapid-mmm\\acme-uk"]


def test_another_projects_schedule_isnt_replaced_by_a_shared_folder_name(capsys, here, fake_os, tmp_path, monkeypatch):
    assert run(capsys, "add", "--yes")[0] == 0
    other = tmp_path / "other" / "Acme UK"
    fitted(other / "rapid-mmm-models", "hb")
    (other / "weekly.csv").write_text("date\n", encoding="utf-8")
    engine_env(other, "hb")
    monkeypatch.chdir(other)
    before = record()
    code, out = run(capsys, "add", "--yes")
    assert code == 1
    three_parts(out)
    assert "--name" in out and record() == before


@pytest.mark.parametrize("name", ["", "..", "a/b", "a\\b", "a b", "x\ny", "a" * 60])
def test_a_name_that_cant_be_a_folder_or_task_is_refused(capsys, here, fake_os, name):
    code, out = run(capsys, "add", "--yes", "--name", name)
    assert code == 1
    three_parts(out)
    assert fake_os.changes() == []


# ---------------------------------------------------------------- which models

def test_the_fit_command_keeps_what_the_last_fit_was_told(capsys, here):
    fitted(here / "rapid-mmm-models", "hb", outcome="kpi", currency="EUR")
    assert run(capsys, "add", "--yes", "--fit-args", "hb=--draws 1000")[0] == 0
    (fit,) = record()["fits"]
    assert Path(fit["program"]).parents[1] == here / ".venv-hb"
    assert fit["config"] == str(here / "rapid-mmm-models" / "configs" / "hb.json")
    assert fit["out"] == str(here / "rapid-mmm-models" / "hb")
    assert fit["args"] == ["--outcome", "kpi", "--currency", "EUR", "--model-name", "hb-mmm", "--draws", "1000"]


def test_meridian_takes_no_outcome_and_robyn_gets_its_python(capsys, here):
    for engine in ("meridian", "robyn"):
        fitted(here / "rapid-mmm-models", engine, outcome="kpi")
        engine_env(here, engine)
    assert run(capsys, "add", "--yes")[0] == 0
    fits = {f["engine"]: f for f in record()["fits"]}
    assert set(fits) == {"meridian", "robyn", "hb"}
    assert "--outcome" not in fits["meridian"]["args"]
    assert "--python" in fits["robyn"]["args"]


def test_a_config_never_fitted_is_left_out_and_named(capsys, here):
    models = here / "rapid-mmm-models"
    (models / "configs" / "robyn.json").write_text("{}", encoding="utf-8")
    code, out = run(capsys, "add", "--yes")
    assert code == 0, out
    assert [f["engine"] for f in record()["fits"]] == ["hb"]
    assert "Left out: robyn" in out


def test_nothing_fitted_yet_is_refused(capsys, here, fake_os):
    (here / "rapid-mmm-models" / "hb" / "model_info.json").unlink()
    code, out = run(capsys, "add", "--yes")
    assert code == 1
    three_parts(out)
    assert fake_os.changes() == []


def test_an_engine_with_no_fit_command_is_refused_with_setup(capsys, here, fake_os, monkeypatch, tmp_path):
    import shutil
    shutil.rmtree(here / ".venv-hb")
    monkeypatch.setattr(schedule, "scripts_folder", lambda: tmp_path / "nowhere")
    code, out = run(capsys, "add", "--yes")
    assert code == 1
    three_parts(out)
    assert "rapid-mmm setup hb" in out
    assert fake_os.changes() == []


@pytest.mark.parametrize("args", ["hb=--out elsewhere", "hb=--config=x.json", "hb=--model-dir m", "pymc=--draws 5", "draws"])
def test_fit_args_that_would_break_the_refresh_are_refused(capsys, here, fake_os, args):
    code, out = run(capsys, "add", "--yes", "--fit-args", args)
    assert code == 1
    three_parts(out)
    assert fake_os.changes() == []


def run_file(here: Path, exports=("rapid-mmm-models/hb",), **more) -> Path:
    path = here / "report.json"
    path.write_text(json.dumps({"client": "Acme", "models": {
        Path(e).name: {"export": e, "engine": "hb"} for e in exports}, **more}), encoding="utf-8")
    return path


def test_a_run_file_adds_the_report(capsys, here):
    run_file(here)
    code, out = run(capsys, "add", "--yes", "--run", "report.json")
    assert code == 0, out
    assert record()["run"] == str(here / "report.json")
    assert str(here / "results" / "report" / "report.pdf") in out


def test_without_a_run_file_it_says_there_is_no_report(capsys, here):
    code, out = run(capsys, "add", "--yes")
    assert code == 0 and record()["run"] is None
    assert "Left out: the client report" in out and "--run" in out


def test_a_run_file_with_a_model_the_refresh_doesnt_fit_is_refused(capsys, here, fake_os):
    run_file(here, exports=("rapid-mmm-models/hb", "old/robyn"))
    code, out = run(capsys, "add", "--yes", "--run", "report.json")
    assert code == 1
    three_parts(out)
    assert "robyn" in out and "--fit" in out
    assert fake_os.changes() == []


def test_a_run_file_with_grades_needs_its_grading_json(capsys, here, fake_os):
    run_file(here, grades="grades.json")
    code, out = run(capsys, "add", "--yes", "--run", "report.json")
    assert code == 1
    three_parts(out)
    assert "grading.json" in out
    assert fake_os.changes() == []


def test_the_settings_a_refresh_needs_are_kept(capsys, here, system, monkeypatch):
    """A scheduled program doesn't get the terminal's variables, and cron
    gives it a short PATH."""
    monkeypatch.setenv("MMM_EXPERIMENTS", str(here / "experiments"))
    monkeypatch.setenv("SOME_SECRET", "x")
    assert run(capsys, "add", "--yes")[0] == 0
    env = record()["env"]
    assert env["MMM_EXPERIMENTS"] == str(here / "experiments")
    assert "RAPID_MMM_HOME" in env and "SOME_SECRET" not in env
    assert ("PATH" in env) == (system == "linux")


# ---------------------------------------------------------------- list and remove

def test_list_with_none(capsys, system):
    code, out = run(capsys, "list")
    assert code == 0
    assert "No refresh is scheduled" in out and "rapid-mmm schedule add" in out


def test_list_shows_each_and_its_last_run(capsys, here, fake_os, system):
    assert run(capsys, "add", "--yes")[0] == 0
    code, out = run(capsys, "list")
    assert code == 0
    assert "acme-uk: monthly, on day 1 at 06:00" in out and "not run yet" in out
    state = errors.user_data_dir() / "schedules" / "acme-uk" / "state.json"
    state.write_text(json.dumps({"last_run": {
        "when": "2027-01-01 06:00", "ok": False, "line": "failed: hb didn't fit", "summary": "S"}}), encoding="utf-8")
    out = run(capsys, "list")[1]
    assert "2027-01-01 06:00" in out and "failed: hb didn't fit" in out


def test_list_says_when_the_scheduler_no_longer_has_it(capsys, here, fake_os, system):
    assert run(capsys, "add", "--yes")[0] == 0
    fake_os.tasks.clear()
    fake_os.crontab = OTHER_LINES
    code, out = run(capsys, "list")
    assert code == 0 and "won't run" in out


def test_remove_takes_only_its_own_and_keeps_the_logs(capsys, here, fake_os, system):
    fake_os.crontab = OTHER_LINES
    fake_os.tasks["\\Someone\\else"] = "x"
    assert run(capsys, "add", "--yes")[0] == 0
    log = errors.user_data_dir() / "schedules" / "acme-uk" / "runs" / "20270101-060000" / "log.txt"
    log.parent.mkdir(parents=True)
    log.write_text("a log", encoding="utf-8")
    code, out = run(capsys, "remove", "acme-uk")
    assert code == 0, out
    assert fake_os.tasks == {"\\Someone\\else": "x"}
    assert fake_os.crontab == OTHER_LINES
    assert not (log.parents[2] / "schedule.json").exists()
    assert log.is_file() and str(log.parents[1]) in out
    assert "No refresh is scheduled" in run(capsys, "list")[1]


def test_remove_asks_first(capsys, here, fake_os, system, monkeypatch):
    assert run(capsys, "add", "--yes")[0] == 0
    before = len(fake_os.changes())
    assert run(capsys, "remove", "acme-uk", "--print-only")[0] == 0
    monkeypatch.setattr(connect, "ask", lambda question: "n")
    assert run(capsys, "remove", "acme-uk")[0] == 0
    assert len(fake_os.changes()) == before
    assert record()["name"] == "acme-uk"


def test_a_refused_removal_keeps_the_record(capsys, here, fake_os, system):
    assert run(capsys, "add", "--yes")[0] == 0
    fake_os.refuses = "Access is denied."
    code, out = run(capsys, "remove", "acme-uk", "--yes")
    assert code == 1
    three_parts(out)
    assert record()["name"] == "acme-uk"


def test_remove_one_the_scheduler_already_lost(capsys, here, fake_os, system):
    assert run(capsys, "add", "--yes")[0] == 0
    fake_os.tasks.clear()
    fake_os.crontab = OTHER_LINES
    code, out = run(capsys, "remove", "acme-uk", "--yes")
    assert code == 0, out
    assert fake_os.crontab == OTHER_LINES
    assert "No refresh is scheduled" in run(capsys, "list")[1]


def test_remove_finishes_putting_back_a_refresh_that_was_stopped(capsys, here, fake_os, system):
    """Removing the schedule would otherwise drop the only note of what a
    refresh cut off by a shutdown had changed."""
    from rapid_mmm.cli import refresh
    assert run(capsys, "add", "--yes")[0] == 0
    home = errors.user_data_dir() / "schedules" / "acme-uk"
    report = here / "results" / "report" / "report.html"
    report.parent.mkdir(parents=True)
    report.write_text("good", encoding="utf-8")
    refresh.Undo(home).write(report, b"half a refresh")
    assert run(capsys, "remove", "acme-uk", "--yes")[0] == 0
    assert report.read_text(encoding="utf-8") == "good"
    assert not (home / "undo.json").exists()


def test_remove_waits_for_a_refresh_that_is_running(capsys, here, fake_os, system):
    from rapid_mmm.cli import refresh
    assert run(capsys, "add", "--yes")[0] == 0
    before = len(fake_os.changes())
    with refresh.only_one(errors.user_data_dir() / "schedules" / "acme-uk"):
        code, out = run(capsys, "remove", "acme-uk", "--yes")
    assert code == 1 and "already running" in out
    assert len(fake_os.changes()) == before and record()["name"] == "acme-uk"


def test_add_repairs_a_schedule_whose_python_moved(capsys, here, fake_os, system, monkeypatch):
    """The same settings, but the scheduler would start a Python that is gone."""
    monkeypatch.setattr(schedule, "python", lambda: "/old/python")
    assert run(capsys, "add", "--yes")[0] == 0
    monkeypatch.setattr(schedule, "python", lambda: "/new/python")
    code, out = run(capsys, "add", "--yes")
    assert code == 0 and "already" not in out
    has = fake_os.tasks["\\rapid-mmm\\acme-uk"] if system == "win32" else fake_os.crontab
    assert "/new/python" in has and "/old/python" not in has


def test_add_repairs_a_task_someone_turned_off(capsys, here, fake_os, monkeypatch):
    monkeypatch.setattr(errors, "platform_name", lambda: "win32")
    assert run(capsys, "add", "--yes")[0] == 0
    name = "\\rapid-mmm\\acme-uk"
    on = "<Enabled>true</Enabled>\n  </Settings>"
    assert on in fake_os.tasks[name]
    fake_os.tasks[name] = fake_os.tasks[name].replace(on, on.replace("true", "false"))
    assert run(capsys, "add", "--yes")[0] == 0
    assert on in fake_os.tasks[name]


def test_a_time_already_past_today_starts_tomorrow():
    xml = schedulers.task_xml("0 6,18 * * *", ["python"], "C:\\work", "about", "2026-12-31", "12:00")
    root = ET.fromstring(xml)
    assert [n.text for n in root.iterfind(".//t:StartBoundary", NS)] == ["2027-01-01T06:00:00", "2026-12-31T18:00:00"]


def test_list_says_a_refresh_is_running_or_was_cut_off(capsys, here, system):
    from rapid_mmm.cli import refresh
    assert run(capsys, "add", "--yes")[0] == 0
    home = errors.user_data_dir() / "schedules" / "acme-uk"
    with refresh.only_one(home):
        refresh.Undo(home).write(here / "x.txt", b"x")
        assert "running now" in run(capsys, "list")[1]
    assert "stopped part-way" in run(capsys, "list")[1]


def test_another_line_in_the_crontab_keeps_its_bytes(monkeypatch, tmp_path):
    """A path from before UTF-8, written back as it was; the backup too."""
    table = b"5 5 * * * /opt/jos\xe9/backup\n"
    sent = {}

    def crontab(cmd, input=None, **kwargs):
        if cmd[1] == "-":
            sent["new"] = input
        return subprocess.CompletedProcess(cmd, 0, stdout=table, stderr=b"")
    monkeypatch.undo()                       # the real `schedulers.run`, over a stand-in for subprocess
    with monkeypatch.context() as m:
        m.setattr(schedulers.subprocess, "run", crontab)
        made = schedulers.Crontab("acme").apply("# rapid-mmm schedule: acme\n0 6 1 * * x", tmp_path)
    assert sent["new"] == table + b"# rapid-mmm schedule: acme\n0 6 1 * * x\n"
    assert made[0][1].read_bytes() == table


def test_one_unreadable_schedule_doesnt_hide_the_others(capsys, here, system):
    assert run(capsys, "add", "--yes")[0] == 0
    broken = errors.user_data_dir() / "schedules" / "broken"
    broken.mkdir()
    (broken / "schedule.json").write_text("{", encoding="utf-8")
    code, out = run(capsys, "list")
    assert code == 0 and "acme-uk: monthly" in out and "broken: " in out


def test_print_only_works_without_a_readable_crontab(capsys, here, fake_os, monkeypatch):
    monkeypatch.setattr(errors, "platform_name", lambda: "linux")
    fake_os.unreadable = "Permission denied"
    code, out = run(capsys, "add", "--print-only")
    assert code == 0 and schedulers.MARKER in out and "couldn't be read" in out


def test_named_fits_replace_the_default_layout(capsys, here):
    fitted(here / "rapid-mmm-models", "robyn")
    config = here / "rapid-mmm-models" / "configs" / "hb.json"
    old = here / "exports" / "hb final"
    old.mkdir(parents=True)
    (old / "model_info.json").write_text("{}", encoding="utf-8")
    code, out = run(capsys, "add", "--yes", "--fit", "hb", config, old)
    assert code == 0, out
    assert [(f["engine"], f["out"]) for f in record()["fits"]] == [("hb", str(old))]
    code, out = run(capsys, "add", "--yes", "--fit", "hb", config, old, "--fit", "hb", config, old)
    assert code == 1 and "same folder" in out


@pytest.mark.parametrize("platform, text, words", [
    ("win32", r'--interactions "C:\my data\i.csv" --draws 5', ["--interactions", r"C:\my data\i.csv", "--draws", "5"]),
    ("linux", r"--interactions '/my data/i.csv' --note a\ b", ["--interactions", "/my data/i.csv", "--note", "a b"])])
def test_fit_args_split_as_the_systems_paths_need(monkeypatch, platform, text, words):
    monkeypatch.setattr(errors, "platform_name", lambda: platform)
    assert schedule.split_args(text) == words


@pytest.mark.parametrize("args", ["hb=--conf x.json", 'hb=--note "open'])
def test_a_shortened_flag_or_an_open_quote_is_refused(capsys, here, fake_os, args):
    code, out = run(capsys, "add", "--yes", "--fit-args", args)
    assert code == 1
    three_parts(out)
    assert fake_os.changes() == []


def test_a_python_that_finds_rapid_mmm_only_through_pythonpath_is_refused(monkeypatch):
    """The scheduler starts it without this terminal's settings."""
    seen = {}

    def started(cmd, env, **kwargs):
        seen.update(cmd=cmd, env=env)
        return subprocess.CompletedProcess(cmd, 1)
    monkeypatch.undo()                       # the real `starts`, not this file's stub
    with monkeypatch.context() as m:
        m.setenv("PYTHONPATH", "src")
        m.setattr(schedule.subprocess, "run", started)
        with pytest.raises(errors.UserRuntimeError, match="would never start"):
            schedule.starts("python")
    assert "PYTHONPATH" not in seen["env"] and seen["cmd"][1] == "-P"


def test_a_line_added_after_our_marker_by_hand_survives():
    text = "# rapid-mmm schedule: acme\n5 5 * * * /usr/bin/mine\n"
    assert schedulers.without(text, "acme") == "5 5 * * * /usr/bin/mine\n"


@pytest.mark.parametrize("action", ["remove", "run"])
def test_an_unknown_name_lists_the_known_ones(capsys, here, action):
    assert run(capsys, "add", "--yes")[0] == 0
    code, out = run(capsys, action, "acmee")
    assert code == 1
    three_parts(out)
    assert "acme-uk" in out


@pytest.mark.parametrize("action", ["add", "list", "remove", "run"])
def test_each_action_answers_help(capsys, action):
    code, out = run(capsys, action, "--help")
    assert code == 0
    assert f"rapid-mmm schedule {action}" in out and "commands.md#schedule" in out


def test_an_unknown_action_is_refused(capsys):
    code, out = run(capsys, "delete")
    assert code == 1
    three_parts(out)
    assert "remove" in out
