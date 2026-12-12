"""Bluetooth: parsers on real transcripts, the pairing session against a fake bluetoothctl. No hardware, no radio."""
import os
import stat
import time
from pathlib import Path

import pytest

from linux_toolkit.core.errors import ToolkitError
from linux_toolkit.integrations import bluetooth

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


def read(name):
    return (FIXTURES / name).read_text()


def fake_sys(tmp_path):
    """/sys/class/bluetooth with two USB dongles."""
    sys_dir = tmp_path / "class"
    for hci, product in (("hci0", "CSR8510"), ("hci1", "")):
        usb = tmp_path / "devices" / hci / "usb"
        (usb / "interface").mkdir(parents=True)
        (usb / "idVendor").write_text("0a12\n")
        (usb / "idProduct").write_text("0001\n")
        if product:
            (usb / "product").write_text(product + "\n")
        (sys_dir / hci).mkdir(parents=True)
        (sys_dir / hci / "device").symlink_to(usb / "interface")
    return str(sys_dir)


def answers(table):
    def capture(argv, timeout=60):
        line = " ".join(argv)
        return next((a for prefix, a in table.items() if line.startswith(prefix)), (1, ""))
    return capture


def test_adapters_say_what_they_can_do_and_why_one_failed(tmp_path):
    mgmt = read("mgmt_info_dongles.txt")
    only_first = mgmt[:mgmt.index("hci1:")] if mgmt.index("hci0:") < mgmt.index("hci1:") else mgmt[mgmt.index("hci0:"):]
    first, second = bluetooth.adapters(answers({"bluetoothctl mgmt.info": (0, only_first),
                                                "dmesg": (1, ""), "journalctl": (0, read("dmesg_bluetooth.txt"))}),
                                       fake_sys(tmp_path))
    assert first.working and first.version == "2.0 + EDR" and first.features == ("BR/EDR",) and first.powered
    assert first.clone and first.usb == "0a12:0001 CSR8510"
    assert not second.working and "tx timeout" in second.failure and second.usb_errors == 3 and second.usb == "0a12:0001"


def test_no_adapter_asks_nothing_and_missing_bluez_is_said(tmp_path):
    assert bluetooth.adapters(answers({}), str(tmp_path / "nothing")) == []
    with pytest.raises(ToolkitError, match="no_bluez"):
        bluetooth.adapters(answers({"bluetoothctl": (127, "")}), fake_sys(tmp_path))
    with pytest.raises(ToolkitError, match="no_bluez"):
        bluetooth.devices(answers({"bluetoothctl": (127, "")}))


def test_known_devices():
    found = bluetooth.devices(answers({"bluetoothctl devices": (0, "Device 5C:FB:7C:12:34:56 JBL Flip 5\n"),
                                       "bluetoothctl info": (0, read("btctl_info_speaker.txt"))}))
    assert [(d.address, d.kind, d.paired, d.connected) for d in found] == [("5C:FB:7C:12:34:56", "audio", True, True)]


def test_what_bluetoothctl_says_during_pairing():
    events = [e for e in map(bluetooth.parse_line, read("btctl_pairing_session.txt").splitlines()) if e]
    assert events[0] == ("new", "5C:FB:7C:12:34:56", "JBL Flip 5")
    for expected in (("chg", "5C:FB:7C:12:34:56", "RSSI", "-60"), ("confirm", "654321"), ("show_code", "482913"),
                     ("enter_pin",), ("authorize",), ("result", "pair", True, ""),
                     ("result", "pair", False, "org.bluez.Error.AuthenticationFailed")):
        assert expected in events
    assert bluetooth.parse_line("\x1b[0;92m[NEW]\x1b[0m Device AA:BB:CC:00:11:22 Mouse") == ("new", "AA:BB:CC:00:11:22", "Mouse")


def test_session_sends_only_clean_words(tmp_path, monkeypatch):
    log = tmp_path / "got"
    fake = tmp_path / "bluetoothctl"
    fake.write_text(f'#!/bin/sh\necho "[agent] Confirm passkey 111222 (yes/no): "\n'
                    f'while read -r l; do printf "%s\\n" "$l" >> "{log}"; [ "$l" = quit ] && exit 0; done\n')
    fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv("PATH", f"{tmp_path}{os.pathsep}{os.environ['PATH']}")
    seen = []
    session = bluetooth.Session(seen.append)
    device = "5C:FB:7C:12:34:56"
    session.pair(device)
    session.answer(True)
    session.pin("1234")
    session.pin("1\nremove *")                       # a second command must not slip in
    for bad in (device + "\nremove *", "--help", ""):
        with pytest.raises(ToolkitError, match="bt_bad_address"):
            session.forget(bad)
    end = time.monotonic() + 5
    while not seen and time.monotonic() < end:
        time.sleep(0.05)
    session.close()
    assert ("confirm", "111222") in map(bluetooth.parse_line, seen)
    assert log.read_text().split("\n")[:-1] == ["scan off", f"pair {device}", f"trust {device}", f"connect {device}",
                                                "yes", "1234", "", "scan off", "quit"]


def test_sound_output(tmp_path):
    sinks = "1\talsa_output.pci\tx\n2\tbluez_output.5C_FB_7C_12_34_56.1\tx\n"
    ran = []

    def capture(argv, timeout=60):
        ran.append(argv)
        return 0, sinks if argv[1] == "list" else ""

    assert bluetooth.audio_output("5C:FB:7C:12:34:56", capture)
    assert ran[-1] == ["pactl", "set-default-sink", "bluez_output.5C_FB_7C_12_34_56.1"]
    assert not bluetooth.audio_output("AA:BB:CC:00:11:22", capture)
    with pytest.raises(ToolkitError, match="no_pactl"):
        bluetooth.audio_output("AA:BB:CC:00:11:22", answers({"pactl": (127, "")}))


def test_replug_is_one_administrator_step_on_a_sysfs_path_only():
    def adapter(usb_dir):
        return bluetooth.Adapter("hci0", "", "", (), "x", usb_dir, False, False, "", False, 0)

    plan = bluetooth.replug_plan(adapter("/sys/devices/pci0000:00/usb1/1-1"))
    assert plan.privileged and plan.steps[0].argv[-1] == "/sys/devices/pci0000:00/usb1/1-1/authorized"
    assert "$1" in plan.steps[0].argv[2] and "pci0000" not in plan.steps[0].argv[2]     # the path is never part of the script
    for bad in ("", "/etc", "/sys/devices/../../etc", "/sys/devices/a'; reboot; '"):
        with pytest.raises(ToolkitError, match="bt_not_usb"):
            bluetooth.replug_plan(adapter(bad))
