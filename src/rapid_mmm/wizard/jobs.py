"""The wizard's slow steps: the system check, the data check and the dashboard.

Each runs in a thread of its own while the page asks how it is going, and
only one at a time: a small computer can't hold two of them.

Standard library only.
"""

from __future__ import annotations

import threading
from typing import Any, Callable

from ..errors import UserFacingError, explain


class Job:
    """One run of a slow step. ``about`` is what it works on, ``doing`` what
    it said last. ``state``: running, done or failed."""

    def __init__(self, about: object):
        self.about = about
        self.state = "running"
        self.doing: dict | None = None
        self.result: Any = None
        self.error: UserFacingError | None = None

    def say(self, doing: dict) -> None:
        self.doing = doing


class Jobs:
    """The last run of each step, by the step's name."""

    def __init__(self) -> None:
        self._last: dict[str, Job] = {}
        self._starting = threading.Lock()
        self._turn = threading.Lock()

    def last(self, name: str) -> Job | None:
        return self._last.get(name)

    def start(self, name: str, work: Callable[[Callable[[dict], None]], Any], about: object = None) -> Job:
        """Run ``work(say)`` in the background. A run that is still working
        on the same thing goes on. A run on something else is dropped."""
        with self._starting:
            last = self.last(name)
            if last is not None and last.state == "running" and last.about == about:
                return last
            job = self._last[name] = Job(about)
        threading.Thread(target=self._run, args=(name, job, work), daemon=True).start()
        return job

    def _run(self, name: str, job: Job, work) -> None:
        with self._turn:
            if self.last(name) is not job:       # dropped while it waited
                return
            try:
                job.result = work(job.say)
                job.state = "done"
            except Exception as exc:
                job.error = explain(exc, "rapid-mmm wizard")
                job.state = "failed"
