"""PrintHub and the printers. PrintHub stays one program with one implementation; V2 finds it, starts it and
shows the printers that CUPS reports."""
from __future__ import annotations

import importlib.util
import re
import shutil
import sys
from dataclasses import dataclass
from typing import Callable, Optional

from ..core import paths, runner
from ..core.errors import ToolkitError

_PRINTER = re.compile(r"^printer (\S+) (.*)$")
_DEFAULT = re.compile(r"^system default destination: (\S+)")


@dataclass(frozen=True)
class Printer:
    name: str
    state: str                  # idle, printing, disabled, unknown
    default: bool = False
    detail: str = ""


@dataclass(frozen=True)
class PrinterReport:
    problem: str                # "", "no_cups" (not installed), "cups_down" (not answering)
    printers: tuple = ()


def parse_lpstat(out: str) -> tuple:
    default, printers = "", []
    for line in out.splitlines():
        found = _DEFAULT.match(line)
        if found:
            default = found[1]
        found = _PRINTER.match(line)
        if found:
            text = found[2]
            state = ("disabled" if text.startswith("disabled") else "idle" if text.startswith("is idle")
                     else "printing" if text.startswith("now printing") else "unknown")
            printers.append((found[1], state, text.strip()))
    return tuple(Printer(n, s, n == default, d) for n, s, d in printers)


def printers(capture: Callable = runner.capture) -> PrinterReport:
    rc, out = capture(["lpstat", "-d", "-p"], 20)
    if rc == 127:
        return PrinterReport("no_cups")
    found = parse_lpstat(out)
    if rc != 0 and not found:
        rc2, status = capture(["lpstat", "-r"], 20)
        if rc2 != 0 or "not running" in status:
            return PrinterReport("cups_down")
    return PrinterReport("", found)


def launch_command(which: Callable = shutil.which, has_pyside: Optional[Callable] = None) -> Optional[list]:
    """The installed PrintHub, else the copy in this checkout (it needs PySide6, which V2 has anyway)."""
    installed = which("printhub")
    if installed:
        return [installed]
    folder = paths.component_dir("printhub")
    has_pyside = has_pyside or (lambda: importlib.util.find_spec("PySide6") is not None)
    if folder and (folder / "run.py").is_file() and has_pyside():
        return [sys.executable, str(folder / "run.py")]
    return None


def launch(start: Callable = runner.start_detached) -> int:
    command = launch_command()
    if not command:
        raise ToolkitError("cannot_launch", name="PrintHub")
    return start(command)
