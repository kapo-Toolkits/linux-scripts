"""Programs that start at login (XDG autostart). The logic is the V1 tool's own (autostart/autostart-gui.py):
only your ~/.config/autostart is ever written, system entries are never edited.

One difference from the V1 tool: a new command typed here may not be a script for a shell or interpreter
(``sh -c '...'``). Existing entries are shown and managed as they are."""
from __future__ import annotations

import os
from typing import Callable, Optional

from ..core import runner
from ..core.errors import ToolkitError
from . import components

_INLINE_LETTERS = {"sh": "c", "bash": "c", "dash": "c", "python": "c", "perl": "eE", "ruby": "e", "node": "ep"}
_INLINE_WORDS = ("--command", "--eval", "--print")


def _module():
    return components.load_script("autostart/autostart-gui.py")


def _guard(function: Callable, *args, **kw):
    try:
        return function(*args, **kw)
    except (OSError, ValueError) as exc:
        raise ToolkitError("autostart_failed", reason=str(exc)) from exc


def entries(language: str = "en", other_desktops: bool = False, env: Optional[dict] = None) -> list:
    """The V1 module's entry dicts, plus ``running`` (a copy of the program runs now)."""
    module = _module()
    found = _guard(module.scan, env, None, language)
    out = [e for e in found if other_desktops or e["why"] != "desktop"]
    for entry in out:
        entry["running"] = bool(running(entry))
    return out


def set_enabled(entry: dict, on: bool, env: Optional[dict] = None) -> None:
    _guard(_module().set_enabled, entry, on, env)


def remove(entry: dict, env: Optional[dict] = None) -> None:
    if entry["scope"] == "system":
        raise ToolkitError("system_entry", name=entry["name"])
    _guard(_module().remove, entry, env)


def applications(language: str = "en", env: Optional[dict] = None) -> list:
    return _guard(_module().installed_apps, env, language)


def add_application(desktop_path: str, env: Optional[dict] = None) -> str:
    return _guard(_module().add_app, desktop_path, env)


def command_words(command: str) -> list:
    """The argument list a typed command stands for; refuses empty ones and inline scripts."""
    module = _module()
    words = module.exec_argv(command.strip())
    if not words or any(c in command for c in "\r\n\0"):
        raise ToolkitError("bad_command")
    rest = list(words)
    if os.path.basename(rest[0]) == "env":
        rest = rest[1:]
        if rest and rest[0].startswith("-"):                 # env -S "..." splits a string into a command
            raise ToolkitError("inline_script")
    while rest and "=" in rest[0]:
        rest = rest[1:]
    if not rest:
        raise ToolkitError("bad_command")
    letters = _INLINE_LETTERS.get(os.path.basename(rest[0]).rstrip("0123456789."), "")
    for word in rest[1:] if letters else []:
        if not word.startswith("-"):
            break
        if word.split("=")[0] in _INLINE_WORDS or (not word.startswith("--") and any(x in word for x in letters)):
            raise ToolkitError("inline_script")
    return words


def add_command(name: str, command: str, delay: int = 0, env: Optional[dict] = None) -> str:
    if not name.strip() or any(c in name for c in "\r\n\0"):
        raise ToolkitError("bad_command")
    command_words(command)
    return _guard(_module().add_command, name, command, env, max(0, min(int(delay), 600)))


def running(entry: dict) -> list:
    module = _module()
    return module.running_pids(module.program_names(entry["exec"]))


def stop(pids: list) -> int:
    return _module().stop(pids)


def start(entry: dict, launcher: Callable = runner.start_detached) -> int:
    words = _module().exec_argv(entry["exec"])
    if not words:
        raise ToolkitError("bad_command")
    return launcher(words)
