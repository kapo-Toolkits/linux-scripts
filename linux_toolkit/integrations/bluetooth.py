"""Bluetooth: which adapters work, the devices they know, and pairing. The parsing is common/lsbluetooth.py.

Looking is read-only. Pairing, connecting and forgetting are the user's own BlueZ actions through one
`bluetoothctl` session; the only administrator step is switching a USB adapter off and on again."""
from __future__ import annotations

import os
import re
from dataclasses import dataclass
from typing import Callable

from ..core import runner
from ..core.errors import ToolkitError
from ..core.plan import Plan, Step
from . import components

_MAC = re.compile(r"[0-9A-F]{2}(:[0-9A-F]{2}){5}")
_PIN = re.compile(r"[A-Za-z0-9]{1,16}")
_USB_DIR = re.compile(r"/sys/devices/[A-Za-z0-9_.:/-]+")
SYS = "/sys/class/bluetooth"


def _module():
    return components.load("lsbluetooth", "common")


@dataclass(frozen=True)
class Adapter:
    name: str                       # hci0
    address: str                    # empty when it did not initialise
    version: str                    # "4.0"; "" when unknown
    features: tuple                 # of "BR/EDR", "LE", "SSP"
    usb: str                        # "vid:pid product"; "" when not USB
    usb_dir: str
    working: bool
    powered: bool
    failure: str                    # what the kernel said, when it did not initialise
    clone: bool                     # the kernel calls it an unbranded CSR clone
    usb_errors: int


@dataclass(frozen=True)
class Device:
    address: str
    name: str
    kind: str                       # audio, keyboard, mouse, phone, other
    paired: bool = False
    connected: bool = False


def adapters(capture: Callable = runner.capture, sys_dir: str = SYS) -> list:
    """Asks the system: call from a worker."""
    bt = _module()
    try:
        names = sorted(n for n in os.listdir(sys_dir) if re.fullmatch(r"hci\d+", n))
    except OSError:
        names = []
    if not names:
        return []
    code, out = capture(["bluetoothctl", "mgmt.info"], 8)
    if code == 127:
        raise ToolkitError("no_bluez")
    known = {a["index"]: a for a in bt.parse_mgmt_info(out)} if code == 0 else {}
    code, log = capture(["dmesg"], 8)
    if code != 0:                                  # many systems keep dmesg for the administrator
        code, log = capture(["journalctl", "-k", "-b", "--no-pager", "-n", "400"], 8)
    hints = bt.kernel_hints(log if code == 0 else "")
    found = []
    for name in names:
        info = known.get(name, {})
        version = info.get("version")
        usb, usb_dir = bt.usb_info(name, sys_dir)
        hint = hints.get(name, {"failed": "", "clone": False})
        found.append(Adapter(name, info.get("addr", ""), bt.LMP.get(version, "") if version is not None else "",
                             tuple(bt.features_of(info)) if info else (), usb, usb_dir, name in known,
                             "powered" in info.get("current", ()), hint["failed"], hint["clone"], hints["_usb_errors"]))
    return found


def devices(capture: Callable = runner.capture) -> list:
    """The devices BlueZ knows. Asks the system: call from a worker."""
    bt = _module()
    code, out = capture(["bluetoothctl", "devices"], 8)
    if code == 127:
        raise ToolkitError("no_bluez")
    found = []
    for address, name in bt.parse_devices(out).items():
        info = bt.parse_info(capture(["bluetoothctl", "info", address], 8)[1])
        found.append(Device(address, info.get("Alias") or name, bt.device_kind(info),
                            info.get("Paired") == "yes", info.get("Connected") == "yes"))
    return found


def parse_line(line: str):
    return _module().parse_bt_line(line)


def _address(value: str) -> str:
    if not _MAC.fullmatch(value):                  # it is typed into bluetoothctl: nothing else may get there
        raise ToolkitError("bt_bad_address", value=value)
    return value


class Session:
    """One `bluetoothctl` with its pairing agent. `on_line` is called from a reader thread."""

    def __init__(self, on_line: Callable, factory: Callable | None = None):
        try:
            make = factory or _module().BtSession
            self._bt = make(on_line, env=runner.clean_environment((("LC_ALL", "C"),)))
        except FileNotFoundError as exc:
            raise ToolkitError("no_bluez") from exc

    def use(self, adapter: str) -> None:
        self._bt.send(f"select {_address(adapter)}")

    def scan(self, on: bool) -> None:
        self._bt.send("scan on" if on else "scan off")

    def pair(self, device: str) -> None:
        device = _address(device)
        self.scan(False)
        for command in ("pair", "trust", "connect"):
            self._bt.send(f"{command} {device}")

    def connect(self, device: str) -> None:
        self._bt.send(f"connect {_address(device)}")

    def disconnect(self, device: str) -> None:
        self._bt.send(f"disconnect {_address(device)}")

    def forget(self, device: str) -> None:
        self._bt.send(f"remove {_address(device)}")

    def answer(self, yes: bool) -> None:
        self._bt.send("yes" if yes else "no")

    def pin(self, value: str) -> None:
        """An empty or odd PIN is sent as nothing, which refuses the pairing."""
        self._bt.send(value if _PIN.fullmatch(value) else "")

    def close(self) -> None:
        self.scan(False)
        self._bt.close()


def audio_output(device: str, capture: Callable = runner.capture) -> bool:
    """Make the device the sound output. False: it has none (not connected, or not a speaker)."""
    key = _address(device).replace(":", "_").lower()
    code, out = capture(["pactl", "list", "short", "sinks"], 8)
    if code == 127:
        raise ToolkitError("no_pactl")
    sink = next((w[1] for w in map(str.split, out.splitlines()) if len(w) > 1 and key in w[1].lower()), "")
    if code != 0 or not sink:
        return False
    return capture(["pactl", "set-default-sink", sink], 8)[0] == 0


def replug_plan(adapter: Adapter) -> Plan:
    """Switch the adapter's USB port off and on, like unplugging it."""
    if not _USB_DIR.fullmatch(adapter.usb_dir) or ".." in adapter.usb_dir.split("/"):
        raise ToolkitError("bt_not_usb", name=adapter.name)
    script = 'echo 0 > "$1" && sleep 1 && echo 1 > "$1"'
    step = Step(("sh", "-c", script, "sh", adapter.usb_dir + "/authorized"), privileged=True, timeout=60)
    return Plan("bt_replug", adapter.name, "usb", [step], {"explain": "bt.replug_explain"})
