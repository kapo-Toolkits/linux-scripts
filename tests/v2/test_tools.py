"""USB eject and autostart: fake lsblk answers and a temporary autostart folder. Nothing is ejected or started."""
import json
import os
import time

import pytest
from conftest import FakeCapture

from linux_toolkit.core.errors import ToolkitError
from linux_toolkit.integrations import autostart, shortcuts, usb
from linux_toolkit.providers import create_providers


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
    assert (before["devops-toolbox"].source, before["devops-toolbox"].on_desktop) == ("folder", False)
    assert before["discord"].source == "missing"
    assert [r[1] for r in shortcuts.add(["devops-toolbox", "discord"], desk, **nothing_installed)] == ["added", "missing"]
    assert {s.id for s in shortcuts.listing("en", desk, **nothing_installed) if s.on_desktop} == {"devops-toolbox"}
    assert shortcuts.remove(["devops-toolbox"], desk)[0][1] == "removed"
    foreign = tmp_path / "Desktop" / "devops-toolbox.desktop"
    foreign.write_text("[Desktop Entry]\nExec=/opt/other\n")
    assert shortcuts.add(["devops-toolbox"], desk, **nothing_installed)[0][1] == "foreign"
    assert shortcuts.remove(["devops-toolbox"], desk)[0][1] == "foreign"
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


# ---------------------------------------------------------------- printers

LPINFO = ('direct usb://EPSON/L1250%20Series?serial=1\n'
          'network dnssd://HP%20LaserJet%20M110._ipp._tcp.local/?uuid=2\n'
          'network socket\n')


def cups(**extra):
    return FakeCapture({"lpstat -e": (0, "Office\nEPSON_L1250\n"), "lpinfo -v": (0, LPINFO),
                        "lpinfo -m": (0, "epson/l1250.ppd Epson L1250 Series\nbrother/hl1250.ppd Brother HL-1250\n"),
                        "lpoptions": (0, "printer-is-shared=true"), "cupsctl": (0, "_share_printers=1\n"),
                        "systemctl": (0, ""), "hostname -I": (0, "192.168.1.5 172.17.0.1\n"), **extra})


def sbin(name, path=None):
    return f"/usr/sbin/{name}"


def test_printers_are_found_with_their_drivers():
    from linux_toolkit.integrations import printer_setup as ps
    found = ps.detect(cups())
    assert [(d.make, d.model, d.kind) for d in found] == [("EPSON", "L1250 Series", "usb"), ("HP", "LaserJet M110", "network")]
    assert ps.drivers("EPSON", "L1250 Series", cups()) == [("epson/l1250.ppd", "Epson L1250 Series")]
    assert ps.suggest_name("EPSON L1250", ps.queues(cups())) == "EPSON_L1250_2"
    assert ps.setup(cups(), lambda name, path=None: sbin(name) if path else None).missing == ()
    with pytest.raises(ToolkitError) as error:
        ps.detect(FakeCapture({"lpinfo -v": (1, "")}))
    assert error.value.code == "detect_failed"


def test_adding_a_printer_never_changes_an_existing_one():
    from linux_toolkit.integrations import printer_setup as ps
    uri = "usb://EPSON/L1250%20Series?serial=1"
    plan = ps.add_plan(uri, "New", "epson/l1250.ppd", cups(), sbin, lambda: True)
    assert plan.steps[0].argv == ("/usr/sbin/lpadmin", "-p", "New", "-E", "-v", uri, "-m", "epson/l1250.ppd")
    assert not plan.privileged and ps.add_plan(uri, "New", "x.ppd", cups(), sbin, lambda: False).privileged
    for values, code in (((uri, "office", "x.ppd"), "queue_exists"), ((uri, "-x", "x.ppd"), "bad_queue"),
                         ((uri, "New", "-o"), "no_driver_chosen"), ((uri, "New", ""), "no_driver_chosen"),
                         (("file:///etc/passwd", "New", "x.ppd"), "bad_printer_address"),
                         ((uri, "New", "everywhere"), "network_only")):
        with pytest.raises(ToolkitError) as error:
            ps.add_plan(*values, capture=cups(), which=sbin)
        assert error.value.code == code, values


def test_sharing_runs_the_fixed_script_for_an_existing_printer_only(tmp_path):
    from linux_toolkit.integrations import printer_setup as ps
    plan = ps.share_plan("Office", True, cups())
    argv = plan.steps[0].argv
    assert plan.privileged and argv[:2] == ("sh", "-c") and argv[2] == ps.printer_module().SHARE_SH
    assert argv[3:] == ("sh", "Office", "on") and plan.details["explain"] == "phone.share_explain"
    assert ps.share_plan("Office", False, cups()).steps[0].argv[-1] == "off"
    with pytest.raises(ToolkitError):
        ps.share_plan("Gone", True, cups())
    state = ps.phone_state("Office", cups(), lambda: "mint")
    assert (state.shared, state.server, state.discovery) == (True, True, True)
    assert state.addresses == ("ipp://mint.local:631/printers/Office", "ipp://192.168.1.5:631/printers/Office")
    page = tmp_path / "testprint"
    page.write_text("x")
    assert ps.test_plan("Office", cups(), (str(page),)).steps[0].argv == ("lp", "-d", "Office", str(page))


def test_a_driver_package_is_read_first_and_pinned_by_its_checksum(make_system, tmp_path):
    from linux_toolkit.integrations import printer_setup as ps
    from linux_toolkit.providers import create_providers
    deb = tmp_path / "driver.deb"
    deb.write_bytes(b"not really")
    capture = FakeCapture({"dpkg-deb -I": (0, " Package: x"), "dpkg-deb -c": (0, "-rw ./usr/share/ppd/epson-l1250.ppd"),
                           "dpkg-deb -e": (0, "")})
    report = ps.inspect_deb(str(deb), "L1250 Series", capture)
    assert report.mentions_model and report.sha256 in report.text and "PPD files: 1" in report.text
    mint = make_system("mint")
    plan = ps.deb_plan(report, mint)
    assert plan.privileged and plan.steps[0].argv[-2:] == (str(deb), report.sha256) and plan.steps[0].argv[2] == ps.DEB_SH
    assert ps.packages_plan("EPSON", mint, create_providers(mint, FakeCapture())).steps[0].argv[-1] == "printer-driver-escpr"
    fedora = make_system("fedora")
    for make in (lambda: ps.deb_plan(report, fedora), lambda: ps.packages_plan("HP", fedora, {})):
        with pytest.raises(ToolkitError) as error:
            make()
        assert error.value.code == "apt_only"
    with pytest.raises(ToolkitError):
        ps.inspect_deb(str(tmp_path / "missing.deb"), "x", capture)
    with pytest.raises(ToolkitError):
        ps.inspect_deb(str(deb), "x", FakeCapture({"dpkg-deb -I": (2, "")}))


# ---------------------------------------------------------------- installing the printing system

@pytest.mark.parametrize("distro, manager", [("mint", "apt-get"), ("fedora", "dnf"), ("manjaro", "pacman"), ("opensuse", "zypper")])
def test_the_printing_system_is_installed_with_the_systems_own_manager_and_started(make_system, distro, manager):
    from linux_toolkit.integrations import printer_setup as ps
    system = make_system(distro)
    plan = ps.cups_plan(system, create_providers(system, FakeCapture()), which=lambda name: "/usr/bin/" + name)
    install, start = plan.steps
    assert install.argv[0] == manager and "cups" in install.argv and "cups-filters" in install.argv and install.privileged
    assert start.argv == ("systemctl", "enable", "--now", "cups.service") and start.privileged
    assert plan.operation == "cups_install" and plan.details["explain"] == "print.install_explain"


def test_an_installed_but_silent_cups_is_only_started(make_system):
    from linux_toolkit.integrations import printer_setup as ps
    system = make_system("mint")
    plan = ps.cups_plan(system, create_providers(system, FakeCapture()), install=False, which=lambda name: "/usr/bin/" + name)
    assert [s.argv for s in plan.steps] == [("systemctl", "enable", "--now", "cups.service")]
    assert plan.operation == "cups_start"


def test_the_printing_system_is_not_guessed_at_where_it_is_not_known(make_system):
    from linux_toolkit.integrations import printer_setup as ps
    alpine = make_system("alpine")
    with pytest.raises(ToolkitError) as refused:
        ps.cups_plan(alpine, create_providers(alpine, FakeCapture()), which=lambda name: "/sbin/" + name)
    assert refused.value.code == "cups_unsupported"
    mint = make_system("mint")                                  # no systemd: installed, but the service is not ours to start
    providers = create_providers(mint, FakeCapture())
    assert [s.argv[0] for s in ps.cups_plan(mint, providers, which=lambda name: None).steps][-1] == "apt-get"
    with pytest.raises(ToolkitError):
        ps.cups_plan(mint, providers, install=False, which=lambda name: None)


# ---------------------------------------------------------------- printer drivers from the AUR

def _aur(results):
    return lambda url: {"results": [{"Name": n, "Description": d, "Popularity": p} for n, d, p in results]}


def test_aur_drivers_that_name_the_model_come_first_then_the_makers_general_one():
    from linux_toolkit.integrations import aur_driver
    fetch = _aur([("epson-inkjet-printer-202101w", "Epson driver (L1210, L1250)", 0.5),
                  ("brother-l1250", "Brother driver for L1250", 9), ("epson-l12500", "Epson L12500", 9), ("-bad", "Epson L1250", 9)])
    assert [n for n, _ in aur_driver.search("EPSON", "L1250 Series", fetch)] == [
        "epson-inkjet-printer-202101w", "epson-inkjet-printer-escpr"]


def test_the_aur_plan_builds_what_the_driver_needs_first_and_shows_every_file(make_system, tmp_path):
    from linux_toolkit.integrations import aur_driver
    needs = {"driver": ["driver-filter>=1", "cups"], "driver-filter": ["cups"]}
    fetch = lambda name, folder: {"dir": folder + "/aur/" + name, "files": {"PKGBUILD": "# build " + name},
                                  "meta": {"Name": name, "Depends": needs[name]}}
    capture = lambda argv, timeout=60: (1, "") if argv[-1].startswith("driver-filter") else (0, "")
    plan = aur_driver.plan("driver", capture, fetch, str(tmp_path))
    assert plan.details["packages"] == ["driver-filter", "driver"] and plan.source == "AUR"
    assert "# build driver-filter" in plan.details["script"] and "# build driver\n" in plan.details["script"] + "\n"
    assert plan.preview().count("base-devel") == 1 and plan.preview().count("makepkg --config") == 2
    assert all(not s.privileged for s in plan.steps if "makepkg --config" in s.argv[2])


def test_an_aur_package_that_cannot_be_fetched_is_an_error_not_a_plan(tmp_path):
    from linux_toolkit.integrations import aur_driver

    def gone(name, folder):
        raise ValueError("not in the AUR")

    with pytest.raises(ToolkitError) as refused:
        aur_driver.plan("driver", FakeCapture(), gone, str(tmp_path))
    assert refused.value.code == "aur_failed"


def test_the_two_pacman_failures_are_recognised():
    from linux_toolkit.core.hints import failure_hint
    conflict = "error: failed to commit transaction (conflicting files)\nrustdesk: /usr/share/applications/rustdesk.desktop exists in filesystem\n"
    assert failure_hint(conflict) == "tasks.hint_conflict"
    assert failure_hint("error: failed retrieving file 'tk-8.pkg.tar.zst' : The requested URL returned error: 404") == "tasks.hint_stale"
    assert failure_hint("error: target not found: nothing") == ""
