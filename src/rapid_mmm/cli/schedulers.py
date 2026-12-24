"""The two schedulers `rapid-mmm schedule` uses: Windows Task Scheduler, through
`schtasks`, and cron, through `crontab`, on macOS and Linux.

A schedule is always a five-field cron expression, also when it was asked
for as "monthly". On Windows it becomes the triggers of one task, given to
`schtasks` as XML: its command line can't say "start late if the computer
was off", and takes a command of at most 261 characters.

`run` is the only function here that starts another program, so a test that
replaces it can't reach a real scheduler.

Standard library only.
"""

from __future__ import annotations

import os
import re
import shlex
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import NamedTuple
from xml.sax.saxutils import escape

from .. import errors
from ..errors import UserFileNotFoundError, UserRuntimeError, UserValueError

MODULE = "rapid_mmm.cli.schedule"          # what a scheduled command runs, and how a line is known as ours
TASK_FOLDER = "rapid-mmm"                  # the tasks' folder in Task Scheduler
MARKER = "# rapid-mmm schedule: "
MAX_TRIGGERS = 48                          # Task Scheduler's limit for one task
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September",
          "October", "November", "December")
WEEKDAYS = ("Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday")
LONGEST = (31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)


def run(cmd: list[str], stdin: str | None = None) -> tuple[int, str]:
    """Run a scheduler's program: its exit status, and what it printed.
    A byte that isn't UTF-8 (someone's old path in their crontab) goes
    through as it is, both ways, and so do line endings."""
    try:
        done = subprocess.run(cmd, input=None if stdin is None else to_bytes(stdin), capture_output=True,
                              timeout=60, env={**os.environ, "LC_ALL": "C"}, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 1, str(exc)
    out, err = (b.decode("utf-8", "surrogateescape") for b in (done.stdout, done.stderr))
    return done.returncode, out if done.returncode == 0 else (err or out).strip()


def to_bytes(text: str) -> bytes:
    return text.encode("utf-8", "surrogateescape")


# ---------------------------------------------------------------- when

class Cron(NamedTuple):
    """A cron expression's fields as numbers; None for a plain `*`."""
    minutes: list[int]
    hours: list[int]
    days: list[int] | None
    months: list[int] | None
    weekdays: list[int] | None              # 0 is Sunday


FIELDS = (("minute", 0, 59, ()), ("hour", 0, 23, ()), ("day of the month", 1, 31, ()),
          ("month", 1, 12, MONTHS), ("day of the week", 0, 7, WEEKDAYS))


def _number(text: str, low: int, names: tuple[str, ...]) -> int:
    """The number, or -1, which no field allows."""
    short = [n[:3].lower() for n in names]
    if text.lower() in short:
        return low + short.index(text.lower())
    return int(text) if re.fullmatch(r"[0-9]{1,2}", text) else -1


def _field(text: str, low: int, high: int, names: tuple[str, ...]) -> list[int] | None:
    """The numbers a field names, or None if it can't be read."""
    out: set[int] = set()
    for part in text.split(","):
        span, slash, step = part.partition("/")
        if span == "*":
            first, last = low, high
        else:
            a, dash, b = span.partition("-")
            first = _number(a, low, names)
            last = _number(b, low, names) if dash else first
            if slash and not dash:          # "5/10": some crons take it, some don't
                return None
        every = int(step) if re.fullmatch(r"[0-9]{1,2}", step) else (0 if slash else 1)
        if not (low <= first <= last <= high) or every < 1:
            return None
        out |= set(range(first, last + 1, every))
    return sorted(out)


def _problem(parts: list[str], got: list[list[int] | None]) -> str | None:
    """Why the fields can't be used, or None."""
    if len(parts) != 5:
        return f"it has {len(parts)} field{'' if len(parts) == 1 else 's'}, and cron needs five."
    for text, numbers, (name, low, high, _) in zip(parts, got, FIELDS):
        if numbers is None:
            return f"{text!r} isn't a {name} ({low} to {high}, a list, a range or a step)."
    _, _, days, months, _ = got
    both = parts[2] != "*" and parts[4] != "*"
    if both and "*" in (parts[2][0], parts[4][0]):
        return ("with both a day of the month and a day of the week, a step such as */2 means "
                "different days to different schedulers.")
    if parts[4] == "*" and min(days) > max(LONGEST[m - 1] for m in months):
        return "no month it names has that day, so it would never run."
    return None


def parse(expression: str) -> Cron:
    """The expression's times, or an error that names the field to fix."""
    parts = expression.split()
    got = [_field(text, low, high, names) for text, (_, low, high, names) in zip(parts, FIELDS)]
    problem = _problem(parts, got)
    if problem:
        raise UserValueError(
            what=f"the cron expression {expression!r} can't be used.",
            why=problem,
            next_step=('give five fields: minute, hour, day of the month, month, day of the week. '
                       'For example "0 6 1 * *" is 06:00 on day 1 of every month.'))
    minutes, hours, days, months, weekdays = got
    weekdays = sorted({d % 7 for d in weekdays})
    day_any, month_any, weekday_any = (p == "*" for p in parts[2:])
    return Cron(minutes, hours, None if day_any else days, None if month_any else months,
                None if weekday_any else weekdays)


def _list(items) -> str:
    items = [str(i) for i in items]
    return items[0] if len(items) == 1 else f"{', '.join(items[:-1])} and {items[-1]}"


def words(expression: str) -> str:
    """The schedule as a sentence says it."""
    c = parse(expression)
    if len(c.minutes) == len(c.hours) == 1:
        at = f"at {c.hours[0]:02d}:{c.minutes[0]:02d}"
        if c.weekdays is None and c.days == [1] and c.months is None:
            return f"monthly, on day 1 {at}"
        if c.weekdays is None and c.days == [1] and c.months == [1, 4, 7, 10]:
            return f"quarterly, on day 1 of {_list(MONTHS[m - 1] for m in c.months)} {at}"
        if c.days is None and c.months is None and c.weekdays and len(c.weekdays) == 1:
            return f"weekly, on {WEEKDAYS[c.weekdays[0]]} {at}"
    return f'on the cron expression "{expression}"'


# ---------------------------------------------------------------- Task Scheduler

def _tags(names) -> str:
    return "".join(f"<{n} />" for n in names)


def _days(c: Cron) -> list[str]:
    """The days as Task Scheduler's ScheduleBy… elements: two when both a day
    of the month and a weekday are given, since cron then runs on either."""
    months = f"<Months>{_tags(MONTHS[m - 1] for m in c.months or range(1, 13))}</Months>"
    out = []
    if c.days is None and c.weekdays is None:
        if c.months is None:
            return ["<ScheduleByDay><DaysInterval>1</DaysInterval></ScheduleByDay>"]
        c = c._replace(days=list(range(1, 32)))
    if c.days is not None:
        days = "".join(f"<Day>{d}</Day>" for d in c.days)
        out.append(f"<ScheduleByMonth><DaysOfMonth>{days}</DaysOfMonth>{months}</ScheduleByMonth>")
    if c.weekdays is not None:
        on = f"<DaysOfWeek>{_tags(WEEKDAYS[d] for d in c.weekdays)}</DaysOfWeek>"
        if c.months is None:
            out.append(f"<ScheduleByWeek><WeeksInterval>1</WeeksInterval>{on}</ScheduleByWeek>")
        else:                               # a fifth Monday is the last one
            weeks = "".join(f"<Week>{w}</Week>" for w in ("1", "2", "3", "4", "Last"))
            out.append(f"<ScheduleByMonthDayOfWeek><Weeks>{weeks}</Weeks>{on}{months}</ScheduleByMonthDayOfWeek>")
    return out


def task_xml(expression: str, command: list[str], folder: str, about: str, today: str, clock: str = "") -> str:
    """The task's definition. It runs as the person who makes it, while they
    are logged on, so no password is asked for or kept. A time already past
    at `clock` (HH:MM) starts tomorrow, so making the task never counts as a
    missed start to make up."""
    tomorrow = (date.fromisoformat(today) + timedelta(days=1)).isoformat()
    c = parse(expression)
    found = [(h, m, days) for days in _days(c) for h in c.hours for m in c.minutes]
    if len(found) > MAX_TRIGGERS:
        raise UserValueError(
            what=f"the cron expression {expression!r} needs {len(found)} start times.",
            why=f"one Windows task holds at most {MAX_TRIGGERS}.",
            next_step="refresh less often: a fit can take hours, and a refresh with no new data fits nothing.")
    triggers = "\n".join(
        f"    <CalendarTrigger>\n      <StartBoundary>{tomorrow if f'{h:02d}:{m:02d}' <= clock else today}T{h:02d}:{m:02d}:00</StartBoundary>\n"
        f"      <Enabled>true</Enabled>\n      {days}\n    </CalendarTrigger>" for h, m, days in found)
    program, *rest = command
    return f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo>
    <Description>{escape(about)}</Description>
  </RegistrationInfo>
  <Triggers>
{triggers}
  </Triggers>
  <Principals>
    <Principal id="Author">
      <LogonType>InteractiveToken</LogonType>
      <RunLevel>LeastPrivilege</RunLevel>
    </Principal>
  </Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <StartWhenAvailable>true</StartWhenAvailable>
    <ExecutionTimeLimit>P3D</ExecutionTimeLimit>
    <Enabled>true</Enabled>
  </Settings>
  <Actions Context="Author">
    <Exec>
      <Command>{escape(program)}</Command>
      <Arguments>{escape(subprocess.list2cmdline(rest))}</Arguments>
      <WorkingDirectory>{escape(folder)}</WorkingDirectory>
    </Exec>
  </Actions>
</Task>
"""


def _starts(xml: str) -> tuple | None:
    """What a task starts, when, and whether it is on; None if it can't be
    read. Task Scheduler gives a task back in its own layout, so the text
    can't be compared."""
    try:
        root = ET.fromstring(xml.strip())
    except (ET.ParseError, ValueError):
        return None
    at = {"t": "http://schemas.microsoft.com/windows/2004/02/mit/task"}

    def tree(node) -> tuple:
        return node.tag, (node.text or "").strip(), tuple(map(tree, node))
    when = [(trigger.findtext("t:StartBoundary", "", at)[11:19],
             [tree(n) for n in trigger if "ScheduleBy" in n.tag])
            for trigger in root.findall("t:Triggers/t:CalendarTrigger", at)]
    return ([[root.findtext(f"t:Actions/t:Exec/t:{n}", "", at) for n in ("Command", "Arguments", "WorkingDirectory")],
             sorted(when), root.findtext("t:Settings/t:Enabled", "true", at)],)


class TaskScheduler:
    label = "Windows Task Scheduler"

    def __init__(self, name: str):
        self.task = f"\\{TASK_FOLDER}\\{name}"
        self.where = f"the task {self.task}"
        self.program = shutil.which("schtasks") or "schtasks"

    def now(self) -> str | None:
        """The task as Task Scheduler has it, or None."""
        code, text = run([self.program, "/Query", "/TN", self.task, "/XML"])
        return text.replace("\r\n", "\n").strip() if code == 0 else None

    def definition(self, expression: str, command: list[str], folder: str, about: str) -> str:
        now = datetime.now()
        return task_xml(expression, command, folder, about, f"{now:%Y-%m-%d}", f"{now:%H:%M}")

    def same(self, now: str | None, definition: str) -> bool:
        """Whether the task there now does what `definition` would."""
        return now is not None and _starts(now) is not None and _starts(now) == _starts(definition)

    def shown(self, removing: bool = False) -> str:
        return (f'schtasks /Delete /TN "{self.task}" /F' if removing else
                f'schtasks /Create /TN "{self.task}" /XML <that definition, in a file> /F')

    def apply(self, definition: str, keep: Path) -> list[tuple[str, Path]]:
        # schtasks reads the encoding the XML declares: UTF-16, with its mark.
        handle, name = tempfile.mkstemp(suffix=".xml", prefix="rapid-mmm-task-")
        os.close(handle)
        try:
            Path(name).write_bytes(definition.encode("utf-16"))
            self._do([self.program, "/Create", "/TN", self.task, "/XML", name, "/F"], "set up")
        finally:
            Path(name).unlink(missing_ok=True)
        return []

    def remove(self, keep: Path) -> list[tuple[str, Path]]:
        self._do([self.program, "/Delete", "/TN", self.task, "/F"], "removed")
        return []

    def _do(self, cmd: list[str], done: str) -> None:
        code, said = run(cmd)
        if code != 0:
            raise UserRuntimeError(
                what=f"{self.where} couldn't be {done}.",
                why=f"schtasks said: {said.strip() or 'nothing'}",
                next_step="fix what it names, then run this again. Nothing was changed. On a work computer, "
                          "a policy can stop you from making tasks: ask whoever manages it.")


# ---------------------------------------------------------------- cron

def cron_line(expression: str, command: list[str]) -> str:
    """The crontab line. cron reads a bare % as a line break, so each is
    escaped; the refresh writes its own log, so nothing is mailed."""
    text = " ".join(map(shlex.quote, command))
    if "\n" in text or "\r" in text:
        raise UserValueError(
            what="a path in the scheduled command has a line break in its name.",
            why="a crontab entry is one line.",
            next_step="rename that folder, then run this again.")
    escaped = text.replace("%", "\\%")
    return f"{expression} {escaped} >/dev/null 2>&1"


def _find(lines: list[str], name: str) -> tuple[int, int] | None:
    """Where our lines are: the marker, and the line after it if that is
    still a rapid-mmm command."""
    for i, line in enumerate(lines):
        if line.rstrip() == MARKER + name:
            ours = i + 1 < len(lines) and MODULE in lines[i + 1]
            return i, i + (2 if ours else 1)
    return None


def without(text: str, name: str) -> str:
    """The crontab without this schedule's lines, every other line as it was."""
    lines = text.splitlines(keepends=True)
    at = _find(lines, name)
    return text if at is None else "".join(lines[:at[0]] + lines[at[1]:])


class Crontab:
    label = "cron"

    def __init__(self, name: str):
        self.name = name
        self.where = "your crontab"
        self.program = shutil.which("crontab") or "crontab"

    def read(self) -> str:
        code, text = run([self.program, "-l"])
        if code == 0:
            return text
        if "no crontab" in text.lower():
            return ""
        raise UserFileNotFoundError(
            what="your crontab couldn't be read, so it wasn't changed.",
            why=f"crontab -l said: {text or 'nothing'}. Writing it back would lose any line it couldn't show.",
            next_step="check that cron is installed and that crontab -l works in this terminal, then run this "
                      "again; --print-only doesn't change the crontab.")

    def now(self) -> str | None:
        lines = self.read().splitlines()
        at = _find(lines, self.name)
        # A marker whose command line is gone starts nothing.
        return "\n".join(lines[at[0]:at[1]]) if at and at[1] - at[0] == 2 else None

    def definition(self, expression: str, command: list[str], folder: str, about: str) -> str:
        return f"{MARKER}{self.name}\n{cron_line(expression, command)}"

    def same(self, now: str | None, definition: str) -> bool:
        return now == definition

    def shown(self, removing: bool = False) -> str:
        return ("crontab -  (your crontab as it is, "
                + ("without those two lines)" if removing else "with those two lines at the end)"))

    def apply(self, definition: str, keep: Path) -> list[tuple[str, Path]]:
        text = self.read()
        rest = without(text, self.name)
        if rest and not rest.endswith("\n"):
            rest += "\n"
        return self._write(text, f"{rest}{definition}\n", keep)

    def remove(self, keep: Path) -> list[tuple[str, Path]]:
        text = self.read()
        return self._write(text, without(text, self.name), keep)

    def _write(self, old: str, new: str, keep: Path) -> list[tuple[str, Path]]:
        """Replace the crontab, a dated copy of the old one kept first."""
        made = []
        if old:
            from .connect import backup_path
            backup = backup_path(keep / "crontab")
            backup.write_bytes(to_bytes(old))
            made.append(("Backup of your crontab as it was", backup))
        code, said = run([self.program, "-"], stdin=new)
        if code != 0:
            raise UserRuntimeError(
                what="your crontab couldn't be changed.",
                why=f"crontab said: {said or 'nothing'}",
                next_step="fix what it names, then run this again. The crontab is as it was.")
        return made


def scheduler(name: str) -> TaskScheduler | Crontab:
    """This computer's scheduler, for the schedule called `name`."""
    return TaskScheduler(name) if errors.platform_name() == "win32" else Crontab(name)
