"""The only place that starts processes for the toolkit. Argument lists, no shell of our own, bounded and cancellable.

Cancellation is honest about administrator steps: a running package manager is not killed half way (that is how
systems get broken, and a process running as root cannot be signalled by us anyway). It finishes, and nothing
after it starts. The time limit likewise applies only to steps run as the user."""
from __future__ import annotations

import os
import queue
import shutil
import signal
import subprocess
import threading
import time
from collections import deque
from dataclasses import dataclass
from typing import Callable, Optional

from .errors import ToolkitError
from .plan import Plan, Step

_DROP_ENV = ("LD_PRELOAD", "LD_LIBRARY_PATH", "LD_AUDIT", "PYTHONPATH", "PYTHONHOME", "BASH_ENV", "ENV", "IFS")


def clean_environment(extra: tuple = (), base: Optional[dict] = None) -> dict:
    env = dict(os.environ if base is None else base)
    for name in _DROP_ENV:
        env.pop(name, None)
    env.update(dict(extra))
    return env


def capture(argv: list, timeout: int = 60, run: Callable = subprocess.run, locale: str = "C", env: tuple = ()) -> tuple:
    """A read-only question to the system -> (returncode, stdout). C locale so the answer can be parsed.
    127: the program is not there; 124: it did not answer in time."""
    try:
        done = run(list(argv), capture_output=True, text=True, errors="replace", timeout=timeout,
                   stdin=subprocess.DEVNULL, env=clean_environment((("LC_ALL", locale), ("LANGUAGE", "C"), *env)))
    except FileNotFoundError:
        return 127, ""
    except subprocess.TimeoutExpired:
        return 124, ""
    except OSError:
        return 126, ""
    return done.returncode, done.stdout


def elevate(argv: tuple, env: tuple = (), which: Callable = shutil.which, geteuid: Optional[Callable] = None,
            environ: Optional[dict] = None) -> list:
    """The command that runs ``argv`` as administrator. pkexec shows the desktop's own password window;
    the toolkit never sees or stores a password."""
    uid = geteuid() if geteuid else getattr(os, "geteuid", lambda: 1)()
    values = dict(os.environ) if environ is None else environ
    prefix = ["env", *[f"{k}={v}" for k, v in env]] if env else []
    if uid == 0:
        return prefix + list(argv)
    if which("pkexec") and (values.get("DISPLAY") or values.get("WAYLAND_DISPLAY")):
        return ["pkexec", *prefix, *argv]
    if which("sudo"):
        return ["sudo", "-n", *prefix, *argv]          # never waits for a password on a hidden prompt
    if which("doas"):                                  # OpenBSD
        return ["doas", "-n", *prefix, *argv]
    raise ToolkitError("no_elevation")


@dataclass
class Result:
    ok: bool
    returncode: int = 0
    failed_step: Optional[int] = None
    cancelled: bool = False
    timed_out: bool = False
    tail: str = ""


def execute(plan: Plan, on_line: Callable = lambda line: None, on_step: Callable = lambda index, total: None,
            cancel: Optional[threading.Event] = None, popen: Callable = subprocess.Popen,
            elevator: Callable = elevate) -> Result:
    cancel = cancel or threading.Event()
    tail: deque = deque(maxlen=40)
    for index, step in enumerate(plan.steps):
        if cancel.is_set():
            return Result(False, cancelled=True, failed_step=index, tail="".join(tail))
        on_step(index, len(plan.steps))
        rc, timed_out = _run_step(step, tail, on_line, cancel, popen, elevator)
        if rc != 0:
            return Result(False, rc, index, cancelled=cancel.is_set() and not step.privileged,
                          timed_out=timed_out, tail="".join(tail))
    return Result(True, tail="".join(tail))


def _run_step(step: Step, tail: deque, on_line: Callable, cancel: threading.Event, popen: Callable,
              elevator: Callable) -> tuple:
    if step.privileged:
        argv, env = elevator(step.argv, step.env), clean_environment()
    else:
        argv, env = list(step.argv), clean_environment(step.env)
    try:
        process = popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                        text=True, errors="replace", env=env, start_new_session=True)
    except OSError as exc:
        tail.append(step.mask(f"{exc}\n"))
        on_line(step.mask(f"{exc}\n"))
        return 127, False
    lines: queue.Queue = queue.Queue()

    def read():
        for line in process.stdout:
            lines.put(line)
        lines.put(None)

    threading.Thread(target=read, daemon=True).start()
    deadline = time.monotonic() + step.timeout
    timed_out = False
    while True:
        try:
            line = lines.get(timeout=0.2)
        except queue.Empty:
            line = ""
        if line is None:
            break
        if line:
            line = step.mask(line)
            tail.append(line)
            on_line(line)
        if not step.privileged:
            late = time.monotonic() > deadline
            if cancel.is_set() or late:
                timed_out = late and not cancel.is_set()
                _stop(process)
                break
    return process.wait(), timed_out


def _stop(process) -> None:
    """End the whole process group: politely, then by force."""
    for sig in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(process.pid, sig)
        except (OSError, AttributeError):
            process.kill()
        try:
            process.wait(timeout=5)
            return
        except subprocess.TimeoutExpired:
            continue


def start_detached(argv: list, popen: Callable = subprocess.Popen) -> int:
    """Start a program that keeps running when the toolkit is closed."""
    try:
        return popen(list(argv), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     env=clean_environment(), start_new_session=True).pid
    except OSError as exc:
        raise ToolkitError("launch_failed", reason=str(exc)) from exc
