"""Changes to the system run one at a time (two package managers at once only fight over their lock),
in a background thread. No Qt here: listeners are called from that thread."""
from __future__ import annotations

import itertools
import logging
import queue
import threading
import time
from dataclasses import dataclass, field
from typing import Callable, Optional

from . import runner
from .errors import ToolkitError
from .plan import Plan

log = logging.getLogger("linux_toolkit.tasks")
ACTIVE = ("queued", "running")


@dataclass
class Task:
    id: int
    plan: Plan
    title: str
    state: str = "queued"               # queued, running, succeeded, failed, cancelled
    step: int = 0
    output: list = field(default_factory=list)
    error: str = ""
    result: Optional[runner.Result] = None
    started: float = 0.0
    finished: float = 0.0
    cancel_event: threading.Event = field(default_factory=threading.Event)

    @property
    def active(self) -> bool:
        return self.state in ACTIVE

    @property
    def privileged_running(self) -> bool:
        return self.state == "running" and self.plan.steps[self.step].privileged


class TaskManager:
    def __init__(self, history=None, execute: Callable = runner.execute):
        self.history, self.execute = history, execute
        self.tasks: list = []
        self.listeners: list = []           # f(task, line or None)
        self._ids = itertools.count(1)
        self._queue: queue.Queue = queue.Queue()
        self._closed = False
        self._thread = threading.Thread(target=self._work, name="tasks", daemon=True)
        self._thread.start()

    def submit(self, plan: Plan, title: str = "") -> Task:
        if self._closed:
            raise ToolkitError("shutting_down")
        if not plan.steps:
            raise ToolkitError("empty_plan")
        if any(t.active and t.plan.target == plan.target for t in self.tasks):
            raise ToolkitError("already_queued", name=title or plan.target)
        task = Task(next(self._ids), plan, title or plan.target)
        self.tasks.append(task)
        self._tell(task)
        self._queue.put(task)
        return task

    def cancel(self, task: Task) -> None:
        if task.active:
            task.cancel_event.set()
            if task.state == "queued":
                self._finish(task, "cancelled")
            else:
                self._tell(task)

    @property
    def busy(self) -> bool:
        return any(t.active for t in self.tasks)

    def shutdown(self, timeout: Optional[float] = None) -> bool:
        """Cancel what can be cancelled and wait. False: an administrator step is still running."""
        self._closed = True
        for task in list(self.tasks):
            self.cancel(task)
        self._queue.put(None)
        self._thread.join(timeout)
        return not self._thread.is_alive()

    def _tell(self, task: Task, line: Optional[str] = None) -> None:
        for listener in list(self.listeners):
            try:
                listener(task, line)
            except Exception:                      # a broken listener must not stop the work
                log.exception("task listener failed")

    def _work(self) -> None:
        while True:
            task = self._queue.get()
            if task is None:
                return
            if task.state != "queued":
                continue
            task.state, task.started = "running", time.time()
            self._tell(task)
            try:
                self._run(task)
            except Exception as exc:               # report it on the task; the queue goes on
                task.error = getattr(exc, "code", "") or str(exc)
                log.exception("task %s failed", task.id)
                self._finish(task, "failed")

    def _run(self, task: Task) -> None:
        def line(text):
            task.output.append(text)
            del task.output[:-2000]
            self._tell(task, text)

        def step(index, total):
            task.step = index
            self._tell(task)

        log.info("%s %s via %s", task.plan.operation, task.plan.target, task.plan.source)
        task.result = self.execute(task.plan, line, step, task.cancel_event)
        if task.result.ok:
            self._finish(task, "succeeded")
        else:
            self._finish(task, "cancelled" if task.result.cancelled or task.cancel_event.is_set() else "failed")

    def _finish(self, task: Task, state: str) -> None:
        task.state, task.finished = state, time.time()
        if self.history:
            try:
                self.history.add(task.plan.operation, task.plan.target, task.plan.source, state,
                                 task.result.returncode if task.result else 0, task.plan.preview(),
                                 "".join(task.output[-200:]))
            except Exception:
                log.exception("could not write the history")
        log.info("%s %s: %s", task.plan.operation, task.plan.target, state)
        self._tell(task)
