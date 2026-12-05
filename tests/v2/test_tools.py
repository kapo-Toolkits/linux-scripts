"""USB eject and autostart: fake lsblk answers and a temporary autostart folder. Nothing is ejected or started."""
import json
import os
import time

import pytest
from conftest import FakeCapture

from linux_toolkit.core.errors import ToolkitError
from linux_toolkit.integrations import autostart, shortcuts, usb


def lsblk(*disks):
    return FakeCapture({"lsblk": (0, json.dumps({"blockdevices": list(disks)}))})


def disk(name="sdb", tran="usb", mounts=("/media/u/STICK",), **extra):
    return {"name": name, "type": "disk", "tran": tran, "hotplug": False, "size": "14.9G", "model": "Ultra  Fit",
            "children": [{"name": name + "1", "type": "part", "mountpoints": list(mounts)},
                         {"name": name + "2", "type": "part", "mountpoints": [None]}], **extra}


def test_only_removable_disks_are_listed():
    found = usb.disks(lsblk(disk(), disk("nvme0n1", tran="nvme", mounts=("/",))))
    assert [(d.path, d.label, d.system) for d in found] == [("/dev/sdb", "Ultra Fit", False)]
    assert found[0].mounts == ("/media/u/STICK",)


def test_eject_plan_unmounts_what_is_mounted_then_powers_off():
    plan = usb.eject_plan("/dev/sdb", lsblk(disk()))
    assert [s.argv for s in plan.steps] == [("udisksctl", "unmount", "-b", "/dev/sdb1"), ("sync",),
                                            ("udisksctl", "power-off", "-b", "/dev/sdb")]
    assert not plan.privileged and plan.operation == "eject"


def test_an_encrypted_partition_is_addressed_by_its_mapper_name():
    stick = disk()
    stick["children"][0] = {"name": "sdb1", "type": "part", "mountpoints": [None],
                            "children": [{"name": "luks-ab12", "type": "crypt", "mountpoints": ["/media/u/s"]}]}
    assert usb.eject_plan("/dev/sdb", lsblk(stick)).steps[0].argv[-1] == "/dev/mapper/luks-ab12"


@pytest.mark.parametrize("mount", ["/", "/boot/efi", "[SWAP]"])
def test_the_disk_the_system_runs_from_is_never_ejected(mount):
    capture = lsblk(disk(mounts=(mount,)))
    assert usb.disks(capture)[0].system
    with pytest.raises(ToolkitError) as error:
        usb.eject_plan("/dev/sdb", capture)
    assert error.value.code == "system_disk"


def test_a_disk_that_is_gone_or_unreadable_gives_an_error_not_a_plan():
    for capture, code in ((lsblk(), "disk_gone"), (FakeCapture({"lsblk": (127, "")}), "disks_unreadable"),
                          (FakeCapture({"lsblk": (0, "not json")}), "disks_unreadable")):
        with pytest.raises(ToolkitError) as error:
            usb.eject_plan("/dev/sdb", capture)
        assert error.value.code == code


@pytest.fixture
def desk(tmp_path):
    system = tmp_path / "etc" / "autostart"
    system.mkdir(parents=True)
    (system / "nm.desktop").write_text("[Desktop Entry]\nName=Network\nName[ka]=ქსელი\nExec=nm-applet\n")
    (system / "kde.desktop").write_text("[Desktop Entry]\nName=KDE\nExec=kthing\nOnlyShowIn=KDE;\n")
    return {"HOME": str(tmp_path / "home"), "XDG_CONFIG_DIRS": str(tmp_path / "etc"),
            "XDG_CURRENT_DESKTOP": "X-Cinnamon", "PATH": os.environ["PATH"]}


def by_id(env, name, **kw):
    return next(e for e in autostart.entries(env=env, **kw) if e["id"] == name)


def test_turning_a_system_entry_off_and_on_never_writes_the_system_file(desk, tmp_path):
    original = (tmp_path / "etc" / "autostart" / "nm.desktop").read_text()
    assert [e["id"] for e in autostart.entries(env=desk)] == ["nm.desktop"]
    assert len(autostart.entries(env=desk, other_desktops=True)) == 2
    assert by_id(desk, "nm.desktop", language="ka")["name"] == "ქსელი"
    autostart.set_enabled(by_id(desk, "nm.desktop"), False, desk)
    changed = by_id(desk, "nm.desktop")
    assert (changed["enabled"], changed["scope"]) == (False, "changed")
    autostart.set_enabled(changed, True, desk)
    assert by_id(desk, "nm.desktop")["scope"] == "system"
    assert (tmp_path / "etc" / "autostart" / "nm.desktop").read_text() == original


def test_a_system_entry_cannot_be_removed(desk):
    with pytest.raises(ToolkitError) as error:
        autostart.remove(by_id(desk, "nm.desktop"), desk)
    assert error.value.code == "system_entry"


def test_add_and_remove_a_command(desk):
    name = autostart.add_command("My Tool", "mytool --tray", delay=9000, env=desk)
    entry = by_id(desk, name)
    assert (entry["scope"], entry["exec"], entry["enabled"]) == ("user", "mytool --tray", True)
    assert "X-GNOME-Autostart-Delay=600" in open(entry["path"]).read()
    autostart.remove(entry, desk)
    assert name not in [e["id"] for e in autostart.entries(env=desk)]


@pytest.mark.parametrize("command", ["sh -c 'rm -rf x'", "/bin/bash -lc id", "env sh -c id", "env -S 'sh -c id'",
                                     "A=1 python3 -c 'print(1)'", "perl -e 1", "node --eval=1"])
def test_inline_scripts_are_not_accepted(command, desk):
    with pytest.raises(ToolkitError) as error:
        autostart.add_command("x", command, env=desk)
    assert error.value.code == "inline_script"


@pytest.mark.parametrize("command", ["python3 /opt/x.py -c", "bash /opt/start.sh", "env LANG=C nm-applet",
                                     "syncthing -no-browser"])
def test_programs_and_script_files_are_accepted(command, desk):
    assert autostart.command_words(command)


@pytest.mark.parametrize("name,command", [("", "x"), ("a", ""), ("a\nExec=bad", "x"), ("a", "x\nHidden=true")])
def test_a_broken_new_entry_is_refused(name, command, desk):
    with pytest.raises(ToolkitError):
        autostart.add_command(name, command, env=desk)


def test_start_passes_an_argument_list(desk):
    started = []
    autostart.start({"exec": "nm-applet --indicator %U"}, started.append)
    assert started == [["nm-applet", "--indicator"]]


@pytest.fixture
def nothing_installed(tmp_path):
    return {"which": lambda c: None, "home": str(tmp_path / "h"), "bin_dirs": [str(tmp_path / "nobin")]}


def test_shortcuts_are_added_and_removed_and_foreign_files_are_left_alone(tmp_path, nothing_installed):
    desk = str(tmp_path / "Desktop")
    before = {s.id: s for s in shortcuts.listing("ka", desk, **nothing_installed)}
    assert (before["usb-eject"].source, before["usb-eject"].on_desktop) == ("folder", False)
    assert before["discord"].source == "missing"
    assert [r[1] for r in shortcuts.add(["usb-eject", "discord"], desk, **nothing_installed)] == ["added", "missing"]
    assert {s.id for s in shortcuts.listing("en", desk, **nothing_installed) if s.on_desktop} == {"usb-eject"}
    assert shortcuts.remove(["usb-eject"], desk)[0][1] == "removed"
    foreign = tmp_path / "Desktop" / "usb-eject-gui.desktop"
    foreign.write_text("[Desktop Entry]\nExec=/opt/other\n")
    assert shortcuts.add(["usb-eject"], desk, **nothing_installed)[0][1] == "foreign"
    assert shortcuts.remove(["usb-eject"], desk)[0][1] == "foreign"
    assert foreign.read_text().endswith("Exec=/opt/other\n")
    with pytest.raises(ToolkitError):
        shortcuts.add(["nope"], desk)


# ---------------------------------------------------------------- Wi-Fi hotspot

SECRET = "correct horse 42"


def nm(profile=True, active=False, ap=True):
    answers = {
        "nmcli -t -f DEVICE,TYPE,STATE,CONNECTION device": (0, "wlx9:wifi:disconnected:--\nenp1:ethernet:connected:Home\n"),
        "nmcli -t -f NAME con show --active": (0, "Home\n" + ("Hotspot\n" if active else "")),
        "nmcli -t -f NAME con show": (0, "Home\n" + ("Hotspot\n" if profile else "")),
        "iw phy": (0, ""),
        "nmcli -g connection.interface-name": (0, "wlx9\n"),
        "nmcli -e no -g 802-11-wireless.ssid": (0, "სახლი\n"),
        "nmcli -e no -g 802-11-wireless.channel": (0, "6\n"),
        "nmcli -e no -s -g 802-11-wireless-security.psk": (0, SECRET + "\n"),
        "nmcli -e no -g connection.autoconnect": (0, "yes\n"),
    }
    return FakeCapture(answers)


def which_all(name):
    return "/usr/bin/" + name


@pytest.fixture
def hot(monkeypatch):
    """Adapters and uplinks from a table: lsnet itself reads sysfs of the machine the tests run on."""
    from linux_toolkit.integrations import components, hotspot
    net = components.load("lsnet", "common")
    adapters = [{"dev": "wlx9", "ap": True, "model": "USB", "driver": "x", "state": "disconnected", "connection": ""}]
    monkeypatch.setattr(net, "wifi_adapters", lambda run=None: [dict(a) for a in adapters])
    monkeypatch.setattr(net, "uplink_choices", lambda *a, **k: [{"dev": "enp1", "connection": "Home"}])
    monkeypatch.setattr(net, "current_uplink", lambda path=None: "")
    hotspot.adapters_for_test = adapters
    return hotspot


def test_hotspot_status_reads_the_saved_profile(hot):
    now = hot.status(nm(active=True), which_all)
    assert now.profile == hot.Profile("სახლი", 6, SECRET, True, "wlx9")
    assert now.active and now.adapter == "wlx9" and not now.missing
    assert hot.status(nm(profile=False), which_all).profile is None
    assert hot.status(nm(), lambda name: None).missing == ("nmcli", "iw", "ip")


def test_hotspot_save_rebuilds_the_profile_without_showing_the_password(hot):
    plan = hot.save_plan("wlx9", "Cafe", SECRET, 11, False, "", nm(active=True), which_all)
    assert [s.argv[:3] for s in plan.steps[:3]] == [("nmcli", "con", "down"), ("nmcli", "con", "delete"),
                                                    ("nmcli", "con", "add")]
    assert any(SECRET in s.argv for s in plan.steps) and not plan.privileged
    assert SECRET not in plan.preview() and SECRET not in repr(plan) and "wifi-sec.psk" in plan.preview()
    fresh = hot.save_plan("wlx9", "Cafe", SECRET, 1, True, "", nm(profile=False), which_all)
    assert fresh.steps[0].argv[:3] == ("nmcli", "con", "add") and "yes" in fresh.steps[0].argv


def test_hotspot_password_is_not_in_the_output_or_the_history(hot, tmp_path):
    import io

    from linux_toolkit.core import runner
    from linux_toolkit.core.history import History
    from linux_toolkit.core.task_manager import TaskManager

    class Process:
        def __init__(self, argv, **kwargs):
            self.stdout = io.StringIO("ran: " + " ".join(argv) + "\n")

        def wait(self, timeout=None):
            return 0

    history = History(tmp_path / "h.sqlite3")
    tasks = TaskManager(history, lambda plan, *a, **k: runner.execute(plan, *a, popen=Process, **k))
    plan = hot.save_plan("wlx9", "Cafe", SECRET, 1, True, "", nm(profile=False), which_all)
    task = tasks.submit(plan)
    end = time.monotonic() + 10
    while tasks.busy and time.monotonic() < end:      # shutdown() would cancel it
        time.sleep(0.02)
    tasks.shutdown(10)
    record = history.latest()[0]
    assert record["state"] == "succeeded" and SECRET not in json.dumps(dict(record)) + "".join(task.output)
    assert "wifi-sec.psk" in "".join(task.output)


def test_a_password_that_is_part_of_the_command_is_not_given_away():
    from linux_toolkit.core.plan import HIDDEN, Step
    shown = Step(("nmcli", "wifi-sec.psk", "wireless"), secrets=("wireless",)).display()
    assert shown == "nmcli wifi-sec.psk " + HIDDEN
    assert Step(("x", "802-11-wireless.mode", "wireless"), secrets=("wireless",)).display() == "x 802-11-wireless.mode " + HIDDEN


def test_hotspot_only_a_new_shared_network_needs_the_administrator(hot):
    plan = hot.save_plan("wlx9", "Cafe", SECRET, 1, True, "enp1", nm(), which_all)
    last = plan.steps[-1]
    assert last.privileged and last.argv[0] == "sh" and last.argv[1].endswith("hotspot-uplink.sh")
    assert last.argv[2:] == ("install", "enp1", "Hotspot") and [s.privileged for s in plan.steps].count(True) == 1


@pytest.mark.parametrize("change,code", [({"ssid": ""}, "bad_ssid"), ({"ssid": "ა" * 11}, "bad_ssid"),
                                         ({"password": "short"}, "bad_password"), ({"channel": 13}, "bad_channel"),
                                         ({"adapter": "wlan7"}, "no_wifi"), ({"uplink": "wlx9"}, "uplink_gone")])
def test_hotspot_refuses_what_cannot_work(hot, change, code):
    values = {"adapter": "wlx9", "ssid": "Cafe", "password": SECRET, "channel": 1, "autostart": True, "uplink": "", **change}
    with pytest.raises(ToolkitError) as error:
        hot.save_plan(**values, capture=nm(), which=which_all)
    assert error.value.code == code


def test_hotspot_refuses_an_adapter_without_access_point_mode(hot):
    hot.adapters_for_test[0]["ap"] = False
    with pytest.raises(ToolkitError) as error:
        hot.save_plan("wlx9", "Cafe", SECRET, 1, True, "", nm(), which_all)
    assert error.value.code == "no_ap_mode"


def test_hotspot_start_stop_and_boot_need_a_profile(hot):
    assert hot.switch_plan(True, nm()).steps[0].argv == ("nmcli", "con", "up", "Hotspot")
    assert hot.switch_plan(False, nm()).steps[0].argv == ("nmcli", "con", "down", "Hotspot")
    assert hot.autostart_plan(False, nm()).steps[0].argv[-1] == "no"
    for make in (lambda: hot.switch_plan(True, nm(profile=False)), lambda: hot.autostart_plan(True, nm(profile=False))):
        with pytest.raises(ToolkitError):
            make()
    assert len(hot.qr("Cafe", SECRET)) >= 21
