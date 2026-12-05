import json
import threading
import time

import pytest

from linux_toolkit.core import runner, settings
from linux_toolkit.core.errors import ToolkitError
from linux_toolkit.core.history import History
from linux_toolkit.core.plan import Plan, Step
from linux_toolkit.core.task_manager import TaskManager


def plan(*steps, target="x"):
    return Plan("install", target, "test", list(steps))


def sh(script, **kw):
    return Step(("sh", "-c", script), **kw)


def test_steps_need_plain_argument_lists():
    for bad in ((), ("a\0",), (1,)):
        with pytest.raises(ValueError):
            Step(bad)


def test_output_failure_and_stop():
    seen = []
    result = runner.execute(plan(sh("echo one"), sh("echo two; exit 3"), sh("echo never")), seen.append)
    assert (result.ok, result.returncode, result.failed_step) == (False, 3, 1)
    assert seen == ["one\n", "two\n"]


def test_missing_program():
    assert runner.execute(plan(Step(("/nonexistent/program",)))).returncode == 127
    assert runner.capture(["/nonexistent/program"]) == (127, "")


def test_environment_is_cleaned():
    env = runner.clean_environment((("A", "1"),), {"LD_PRELOAD": "x", "PYTHONPATH": "y", "HOME": "/h"})
    assert env == {"HOME": "/h", "A": "1"}


def test_cancel_stops_a_user_step_quickly():
    cancel = threading.Event()
    threading.Timer(0.4, cancel.set).start()
    started = time.monotonic()
    result = runner.execute(plan(sh("sleep 30"), sh("echo no")), cancel=cancel)
    assert result.cancelled and not result.ok and time.monotonic() - started < 15


def test_time_limit_for_user_steps():
    result = runner.execute(plan(sh("sleep 30", timeout=1)))
    assert result.timed_out and not result.ok


def test_administrator_step_finishes_then_nothing_else_starts():
    cancel, seen = threading.Event(), []
    threading.Timer(0.2, cancel.set).start()
    result = runner.execute(plan(sh("sleep 1; echo done", privileged=True), sh("echo never", privileged=True)),
                            seen.append, cancel=cancel, elevator=lambda argv, env: list(argv))
    assert seen == ["done\n"] and result.cancelled and result.failed_step == 1


def test_elevation():
    which = {"pkexec": "/usr/bin/pkexec", "sudo": "/usr/bin/sudo"}.get
    assert runner.elevate(("apt-get", "update"), (("A", "b"),), which, lambda: 1000, {"DISPLAY": ":0"}) == ["pkexec", "env", "A=b", "apt-get", "update"]
    assert runner.elevate(("true",), (), which, lambda: 1000, {})[:2] == ["sudo", "-n"]
    assert runner.elevate(("true",), (), which, lambda: 0, {}) == ["true"]
    with pytest.raises(ToolkitError, match="no_elevation"):
        runner.elevate(("true",), (), lambda c: None, lambda: 1000, {})


def wait(condition):
    end = time.monotonic() + 20
    while not condition():
        assert time.monotonic() < end, "timed out"
        time.sleep(0.01)


def test_tasks_run_one_at_a_time_and_are_recorded(tmp_path):
    history = History(tmp_path / "h.sqlite3")
    running, peak = [0], [0]

    def execute(p, line, step, cancel):
        running[0] += 1
        peak[0] = max(peak[0], running[0])
        step(0, 1)
        line(p.target + "\n")
        time.sleep(0.05)
        running[0] -= 1
        return runner.Result(p.target != "bad", 0 if p.target != "bad" else 1)

    tasks = TaskManager(history, execute)
    made = [tasks.submit(plan(sh("true"), target=n)) for n in ("a", "bad", "c")]
    with pytest.raises(ToolkitError, match="already_queued"):
        tasks.submit(plan(sh("true"), target="c"))
    wait(lambda: not tasks.busy)
    assert [t.state for t in made] == ["succeeded", "failed", "succeeded"] and peak[0] == 1
    assert [r["target"] for r in history.latest()] == ["c", "bad", "a"]
    assert tasks.shutdown(5)
    with pytest.raises(ToolkitError, match="shutting_down"):
        tasks.submit(plan(sh("true")))


def test_cancelling_a_waiting_task(tmp_path):
    release = threading.Event()
    tasks = TaskManager(None, lambda *a: release.wait(10) and runner.Result(True))
    first, second = tasks.submit(plan(sh("true"), target="1")), tasks.submit(plan(sh("true"), target="2"))
    tasks.cancel(second)
    release.set()
    wait(lambda: not tasks.busy)
    assert (first.state, second.state) == ("succeeded", "cancelled")
    assert tasks.shutdown(5)


def test_settings_persist_and_ignore_damage(tmp_path):
    path = tmp_path / "s.json"
    first = settings.Settings(path)
    first.set("theme", "dark")
    first.set("language", "ka_GE")
    again = settings.Settings(path)
    assert (again["theme"], again.language) == ("dark", "ka_GE")
    path.write_text(json.dumps({"theme": "pink", "language": 5, "other": "x"}))
    assert settings.Settings(path)["theme"] == "system"
    path.write_text("{broken")
    assert settings.Settings(path)["theme"] == "system"
    with pytest.raises(KeyError):
        first.set("nonsense", "x")


@pytest.mark.parametrize("env,expected", [({"LANG": "ka_GE.UTF-8"}, "ka_GE"), ({"LANGUAGE": "ka:en"}, "ka_GE"),
                                          ({"LANG": "de_DE.UTF-8"}, "en_US"), ({"LANG": "C"}, "en_US"), ({}, "en_US")])
def test_first_start_language(env, expected):
    assert settings.detect_language(env) == expected
