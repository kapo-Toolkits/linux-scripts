"""Wi-Fi hotspot (NetworkManager): what is there, and plans to save, start and stop it. The reading is the V1 tool's
own code (common/lshotspot.py, lsnet.py, lsqr.py) and the profile it builds is the same."""
from __future__ import annotations

import shutil
from dataclasses import dataclass
from typing import Callable, Optional

from ..core import paths, runner
from ..core.errors import ToolkitError
from ..core.plan import Plan, Step
from . import components

NAME = "Wi-Fi Hotspot"
NEEDED = ("nmcli", "iw", "ip")


@dataclass(frozen=True)
class Profile:
    ssid: str
    channel: int
    password: str
    autostart: bool
    adapter: str


@dataclass(frozen=True)
class Status:
    missing: tuple = ()                 # needed programs that are not installed
    adapters: tuple = ()                # lsnet.wifi_adapters entries
    adapter: str = ""                   # the one to preselect
    uplinks: tuple = ()                 # every network that could be shared
    uplink: str = ""                    # the one that is set ("" = automatic)
    profile: Optional[Profile] = None
    active: bool = False


def _module(name: str):
    return components.load(name, "common")


def ask(argv: list, timeout: int = 20) -> tuple:
    """English messages (they are parsed), but UTF-8: a network's name may be Georgian."""
    return runner.capture(argv, timeout, locale="C.UTF-8")


def _runner(capture: Callable) -> Callable:
    return lambda argv, timeout=20: capture(argv, timeout)


def status(capture: Callable = ask, which: Callable = shutil.which) -> Status:
    missing = tuple(c for c in NEEDED if not which(c))
    if "nmcli" in missing:
        return Status(missing=missing)
    hot, net, run = _module("lshotspot"), _module("lsnet"), _runner(capture)
    adapters = net.wifi_adapters(run=run)
    profile = None
    if hot.profile_exists(run=run):
        def prop(name, secrets=False):
            return hot.get_prop(name, secrets, run=run).strip("\n")

        channel = prop("802-11-wireless.channel")
        profile = Profile(prop("802-11-wireless.ssid"), int(channel) if channel.isdigit() and channel != "0" else 1,
                          prop("802-11-wireless-security.psk", True), prop("connection.autoconnect") == "yes",
                          hot.profile_iface(run=run))
    chosen = hot.pick_adapter(adapters, profile.adapter if profile else "")
    return Status(missing, tuple(adapters), chosen["dev"] if chosen else "",
                  tuple(net.uplink_choices("", hot.CON, run=run)), net.current_uplink(), profile,
                  hot.is_active(run=run))


def live(adapter: str, capture: Callable = ask) -> tuple:
    """(is it on, [connected devices])"""
    hot, run = _module("lshotspot"), _runner(capture)
    active = hot.is_active(run=run)
    return active, hot.list_clients(adapter, run=run) if active else []


def describe(client: dict) -> tuple:
    """One connected device as texts: name, address, MAC, signal, time, received / sent."""
    hot = _module("lshotspot")
    signal = f"{client['signal']} dBm" if client["signal"] is not None else "-"
    return (client["name"] or "—", client["ip"] or "-", client["mac"], signal, hot.human_secs(client["connected"]),
            f"{hot.human_bytes(client['rx'])} / {hot.human_bytes(client['tx'])}")


def check_credentials(ssid: str, password: str) -> None:
    if not ssid or len(ssid.encode()) > 32 or any(ord(c) < 32 for c in ssid):
        raise ToolkitError("bad_ssid")
    if not _module("lshotspot").valid_psk(password):
        raise ToolkitError("bad_password")


def qr(ssid: str, password: str) -> list:
    """Rows of booleans (True = dark) of the code a phone scans to join."""
    check_credentials(ssid, password)
    codes = _module("lsqr")
    try:
        return codes.make_qr(codes.wifi_payload(ssid, password))
    except ValueError as exc:
        raise ToolkitError("qr_too_long") from exc


def _nmcli(*words, secrets: tuple = ()) -> Step:
    return Step(("nmcli", *words), timeout=120, secrets=secrets)


def _helper() -> str:
    folder = paths.component_dir("wifi-hotspot")
    return _module("lsnet").helper_path(str(folder)) if folder else _module("lsnet").helper_path("/nonexistent")


def save_plan(adapter: str, ssid: str, password: str, channel: int, autostart: bool, uplink: str,
              capture: Callable = ask, which: Callable = shutil.which) -> Plan:
    """Build the profile anew (as the V1 tool does). Only a change of the shared network needs the administrator."""
    check_credentials(ssid, password)
    if not 1 <= channel <= 11:
        raise ToolkitError("bad_channel")
    now = status(capture, which)
    if "nmcli" in now.missing:
        raise ToolkitError("no_networkmanager")
    found = next((a for a in now.adapters if a["dev"] == adapter), None)
    if found is None:
        raise ToolkitError("no_wifi")
    if found.get("ap") is False:
        raise ToolkitError("no_ap_mode", name=adapter)
    if uplink and uplink not in [u["dev"] for u in now.uplinks if u["dev"] != adapter]:
        raise ToolkitError("uplink_gone", name=uplink)
    con = _module("lshotspot").CON
    steps = []
    if now.active:
        steps.append(_nmcli("con", "down", con))
    if now.profile:
        steps.append(_nmcli("con", "delete", con))
    steps += [
        _nmcli("con", "add", "type", "wifi", "ifname", adapter, "con-name", con,
               "autoconnect", "yes" if autostart else "no", "ssid", ssid),
        _nmcli("con", "modify", con, "802-11-wireless.mode", "ap", "802-11-wireless.band", "bg",
               "802-11-wireless.channel", str(channel), "802-11-wireless.powersave", "2", "ipv4.method", "shared"),
        _nmcli("con", "modify", con, "wifi-sec.key-mgmt", "wpa-psk", "wifi-sec.proto", "rsn",
               "wifi-sec.pairwise", "ccmp", "wifi-sec.group", "ccmp", "wifi-sec.psk", password, secrets=(password,)),
        _nmcli("con", "modify", con, "802-11-wireless-security.psk-flags", "0"),
        _nmcli("con", "modify", con, "802-11-wireless-security.pmf", "1"),
    ]
    if uplink != now.uplink:
        helper = _helper()
        if not helper:
            raise ToolkitError("component_missing", name="hotspot-uplink.sh")
        steps.append(Step(("sh", helper, "install", uplink or "auto", con), privileged=True))
    return Plan("hotspot_save", NAME, "NetworkManager", steps)


def switch_plan(on: bool, capture: Callable = ask) -> Plan:
    hot = _module("lshotspot")
    if not hot.profile_exists(run=_runner(capture)):
        raise ToolkitError("no_profile")
    return Plan("hotspot_start" if on else "hotspot_stop", NAME, "NetworkManager",
                [_nmcli("con", "up" if on else "down", hot.CON)])


def autostart_plan(on: bool, capture: Callable = ask) -> Plan:
    hot = _module("lshotspot")
    if not hot.profile_exists(run=_runner(capture)):
        raise ToolkitError("no_profile")
    return Plan("hotspot_boot", NAME, "NetworkManager",
                [_nmcli("con", "modify", hot.CON, "connection.autoconnect", "yes" if on else "no")])
