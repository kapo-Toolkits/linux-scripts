"""USB eject and autostart: fake lsblk answers and a temporary autostart folder. Nothing is ejected or started."""
import json
import os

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
