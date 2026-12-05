"""USB drives: list them, say who is using them, and plan a safe eject (unmount, write out, power off).
The disk reading is the same code the V1 tool uses (common/lsdisks.py)."""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable

from ..core import runner
from ..core.errors import ToolkitError
from ..core.plan import Plan, Step
from . import components

_DEVICE = re.compile(r"^/dev/(mapper/)?[A-Za-z0-9][A-Za-z0-9._+-]*$")


@dataclass(frozen=True)
class Disk:
    path: str
    label: str                  # the model; may be empty
    size: str
    system: bool                # the running system is on it
    parts: tuple = ()           # ((device, (mount point, ...)), ...)

    @property
    def mounts(self) -> tuple:
        return tuple(m for _device, mounts in self.parts for m in mounts)


def _module():
    return components.load("lsdisks", "common")


def disks(capture: Callable = runner.capture) -> list:
    try:
        found = _module().list_usb_disks(run=lambda argv: capture(argv, 20))
    except (RuntimeError, ValueError, KeyError) as exc:
        raise ToolkitError("disks_unreadable", reason=str(exc) or "lsblk") from exc
    return [Disk(d["path"], d["label"], d["size"], d["system"],
                 tuple((device, tuple(mounts)) for device, mounts in d["parts"])) for d in found]


def blockers(disk: Disk) -> list:
    """[(pid, program, user, how, path)] of the processes that keep the drive busy (yours; others need root)."""
    return _module().find_blockers(list(disk.mounts)) if disk.mounts else []


def eject_plan(path: str, capture: Callable = runner.capture) -> Plan:
    """Read the drives again, so the plan is about what is plugged in now. udisks asks for a password itself
    when the system's rules want one; nothing is forced and nothing runs as root from here."""
    disk = next((d for d in disks(capture) if d.path == path), None)
    if disk is None:
        raise ToolkitError("disk_gone", name=path)
    if disk.system:
        raise ToolkitError("system_disk", name=path)
    devices = [disk.path, *(device for device, mounts in disk.parts if mounts)]
    if not all(_DEVICE.match(d) for d in devices):
        raise ToolkitError("disks_unreadable", reason=" ".join(devices))
    steps = [Step(("udisksctl", "unmount", "-b", device), timeout=300) for device in devices[1:]]
    steps += [Step(("sync",), timeout=600), Step(("udisksctl", "power-off", "-b", disk.path), timeout=120)]
    return Plan("eject", disk.path, "udisks", steps)
