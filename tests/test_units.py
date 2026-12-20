#!/usr/bin/env python3
"""Fast offline unit tests (no root, no network, no display). Run: python3 tests/test_units.py"""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "common"))

for n in ("tkinter", "tkinter.ttk", "tkinter.messagebox", "tkinter.scrolledtext", "tkinter.filedialog", "tkinter.simpledialog"):
    sys.modules[n] = types.ModuleType(n)
tk = sys.modules["tkinter"]
tk.ttk, tk.messagebox = sys.modules["tkinter.ttk"], sys.modules["tkinter.messagebox"]
tk.scrolledtext, tk.filedialog = sys.modules["tkinter.scrolledtext"], sys.modules["tkinter.filedialog"]
tk.simpledialog = sys.modules["tkinter.simpledialog"]
tk.Tk = object


def load(rel):
    spec = importlib.util.spec_from_file_location(os.path.basename(rel).replace("-", "_"), os.path.join(ROOT, rel))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


class Common(unittest.TestCase):
    def test_lang_roundtrip(self):
        import lscommon
        with tempfile.TemporaryDirectory() as d:
            lscommon.LANG_FILE = os.path.join(d, "x", "lang")
            self.assertEqual(lscommon.load_lang(), "en")          # default English
            lscommon.save_lang("ka")
            self.assertEqual(lscommon.load_lang(), "ka")
            with open(lscommon.LANG_FILE, "w") as f:
                f.write("garbage")
            self.assertEqual(lscommon.load_lang(), "en")

    def test_run_never_raises(self):
        import lscommon
        rc, out = lscommon.run(["definitely-not-a-command-xyz"])
        self.assertEqual(rc, 1)
        self.assertEqual(lscommon.run(["echo", "hi"]), (0, "hi"))


class TkinterPrompt(unittest.TestCase):
    def test_a_system_behind_its_package_lists_is_told_to_update(self):
        import lscommon
        conflict = "error: failed to commit transaction (conflicting files)\nopenssl-3: /usr/lib/libssl.so.3 exists"
        self.assertIn("sudo pacman -Syu --needed tk", lscommon.upgrade_hint("pacman", conflict, "tk"))
        self.assertIn("pacman -Syu", lscommon.upgrade_hint("pacman", "", "tk"))             # terminal: not captured
        self.assertEqual(lscommon.upgrade_hint("pacman", "error: you cannot perform this operation", "tk"), "")
        self.assertEqual(lscommon.upgrade_hint("apt-get", conflict, "python3-tk"), "")

    def test_prompt_is_bilingual_only_where_it_can_be_shown(self):
        import lscommon
        both = lscommon.tk_prompt("python3-tk", True)
        self.assertIn("Install python3-tk now?", both)
        self.assertIn("ვერ მოიძებნა", both)
        plain = lscommon.tk_prompt("python3-tk", False)                  # a terminal without UTF-8 would print ?????
        self.assertIn("Install python3-tk now?", plain)
        self.assertTrue(plain.isascii())

    def test_terminal_fallback_picks_an_installed_terminal_with_its_own_flag(self):
        import lscommon
        have = lambda *names: (lambda c: "/usr/bin/" + c if c in names else None)      # noqa: E731
        cmd = lscommon.terminal_command(["/p/app.py", "--x"], which=have("xfce4-terminal", "xterm"))
        self.assertEqual(cmd[:2], ["xfce4-terminal", "-x"])                            # XFCE first: its flag is -x, not -e
        self.assertEqual(cmd[-2:], ["/p/app.py", "--x"])
        self.assertIn("Press Enter", cmd[4])                                           # the window stays open on failure
        self.assertEqual(lscommon.terminal_command(["a"], which=have("gnome-terminal"))[:2], ["gnome-terminal", "--"])
        self.assertEqual(lscommon.terminal_command(["a"], which=have("konsole"))[:2], ["konsole", "-e"])
        self.assertIsNone(lscommon.terminal_command(["a"], which=have()))

    def test_a_locked_package_manager_is_explained(self):
        import lscommon
        for out in ("E: Could not get lock /var/lib/dpkg/lock-frontend. It is held by process 123 (ubiquity)",
                    "E: Unable to acquire the dpkg frontend lock (/var/lib/dpkg/lock-frontend), is another process using it?"):
            self.assertIn("Wait until it finishes", lscommon.lock_hint(out))
        self.assertEqual(lscommon.lock_hint("E: Unable to locate package nope"), "")
        self.assertEqual(lscommon.lock_hint(None), "")

    def test_zenity_wrapper_reports_no_window_when_it_cannot_run(self):
        import lscommon
        boom = lambda *a, **k: (_ for _ in ()).throw(OSError("no zenity"))   # noqa: E731
        self.assertIsNone(lscommon._zenity("question", "x", run=boom))
        R = lambda rc: types.SimpleNamespace(returncode=rc)                  # noqa: E731
        self.assertTrue(lscommon._zenity("question", "x", run=lambda *a, **k: R(0)))
        self.assertFalse(lscommon._zenity("question", "x", run=lambda *a, **k: R(1)))
        self.assertFalse(lscommon._gui_available(which=lambda c: None, env={"DISPLAY": ":0"}))
        self.assertFalse(lscommon._gui_available(which=lambda c: "/usr/bin/zenity", env={}))
        self.assertTrue(lscommon._gui_available(which=lambda c: "/usr/bin/zenity", env={"WAYLAND_DISPLAY": "w"}))


class MissingTools(unittest.TestCase):
    def test_hints_per_package_manager(self):
        import lscommon
        miss = [("nmcli", lscommon.PKG_FOR["nmcli"]["dnf"]), ("iw", "iw")]
        self.assertEqual(lscommon.install_command(miss, "dnf"), "sudo dnf install NetworkManager iw")
        self.assertEqual(lscommon.install_command([("nmcli", lscommon.PKG_FOR["nmcli"]["pacman"])], "pacman"),
                         "sudo pacman -S networkmanager")
        self.assertEqual(lscommon.install_command([("x", None)], "apt-get"), "")

    def test_missing_tools_uses_path(self):
        import lscommon
        self.assertEqual(lscommon.missing_tools(["sh"], "apt-get"), [])
        self.assertEqual(lscommon.missing_tools(["no-such-tool-xyz"], "apt-get"), [("no-such-tool-xyz", None)])
        from unittest import mock
        with mock.patch("shutil.which", return_value=None):          # pretend nothing is installed
            self.assertEqual(lscommon.missing_tools(["lsblk", "nmcli"], "apt-get"),
                             [("lsblk", "util-linux"), ("nmcli", "network-manager")])
            self.assertEqual(lscommon.missing_tools(["nmcli"], "dnf"), [("nmcli", "NetworkManager")])


class Printer(unittest.TestCase):
    m = load("printer-setup/printer-setup-gui.py")

    def test_model_matching_is_word_bounded(self):
        rx = self.m.token_regex(self.m.model_token("L1250 Series"))
        self.assertTrue(rx.search("epson-l1250_series-epson-driver.ppd"))
        self.assertTrue(rx.search("epson l1250 series"))
        self.assertFalse(rx.search("brother hl-1250 foomatic/hl1250"))
        self.assertFalse(rx.search("epson l12500"))

    def test_queue_name(self):
        self.assertEqual(self.m.queue_name("L1250 Series"), "L1250_Series")
        self.assertEqual(self.m.queue_name("///"), "Printer")

    def test_phone_share_command_keeps_queue_out_of_the_script(self):
        cmd = self.m.share_command("L1250_Series", True)
        self.assertEqual(cmd[:3], ["pkexec", "sh", "-c"])
        self.assertEqual(cmd[3], self.m.SHARE_SH)
        self.assertEqual(cmd[4:], ["sh", "L1250_Series", "on"])
        self.assertEqual(self.m.share_command("Q", False)[-1], "off")
        self.assertNotIn("L1250", self.m.SHARE_SH)
        for bad in ("", "-o", "--help", "a b", "a;rm", "a/b", "a#b", "$(id)", "ა", "x" * 128):
            self.assertFalse(self.m.valid_queue(bad), bad)
            with self.assertRaises(ValueError):
                self.m.share_command(bad, True)
        for good in ("Printer", "EPSON_L1250", "hp-laser.2", "_x"):
            self.assertTrue(self.m.valid_queue(good), good)

    def test_phone_share_script_is_valid_sh_and_only_opens_print_ports(self):
        r = subprocess.run(["sh", "-n", "-c", self.m.SHARE_SH], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('lpadmin -p "$Q" -o printer-is-shared=true', self.m.SHARE_SH)
        self.assertIn('lpadmin -p "$Q" -o printer-is-shared=false', self.m.SHARE_SH)
        self.assertIn("cupsctl --share-printers", self.m.SHARE_SH)
        self.assertNotIn("--remote-any", self.m.SHARE_SH)        # LAN only: CUPS' own @LOCAL rule stays
        self.assertNotIn("--remote-admin", self.m.SHARE_SH)
        import re
        self.assertEqual(sorted(set(re.findall(r"ufw allow (\S+)", self.m.SHARE_SH))), ["5353/udp", "631/tcp"])

    def test_phone_status_parsing(self):
        m = self.m
        self.assertTrue(m.parse_queue_shared("copies=1 device-uri=usb://EPSON/L1250 printer-is-shared=true printer-make-and-model='x'"))
        self.assertFalse(m.parse_queue_shared("copies=1 printer-is-shared=false"))
        self.assertFalse(m.parse_queue_shared("my-printer-is-shared=true"))
        self.assertTrue(m.parse_server_shared("_debug_logging=0\n_remote_admin=0\n_share_printers=1\n_user_cancel_any=0"))
        self.assertFalse(m.parse_server_shared("_share_printers=0\n"))
        self.assertFalse(m.parse_server_shared(""))
        calls = []

        def fake(cmd, timeout=None):
            calls.append(cmd)
            return {"lpoptions": (0, "printer-is-shared=true"), "cupsctl": (0, "_share_printers=1"),
                    "systemctl": (3, "")}[cmd[0]]
        self.assertEqual(m.share_status("Q", run=fake), {"queue": True, "server": True, "avahi": False})
        self.assertFalse(any(c[0] in ("pkexec", "sudo") for c in calls))   # checking needs no password

    def test_phone_urls(self):
        m = self.m
        self.assertEqual(m.lan_ipv4("192.168.0.2 172.17.0.1 10.0.0.5 127.0.0.1 169.254.3.4 fe80::1 2a00::5"),
                         ["192.168.0.2", "10.0.0.5"])
        self.assertEqual(m.phone_urls("L1250_Series", "mint", ["192.168.0.2"]),
                         ["ipp://mint.local:631/printers/L1250_Series", "ipp://192.168.0.2:631/printers/L1250_Series"])
        self.assertEqual(m.phone_urls("Q", "bad host!", []), [])

    def test_phone_strings_in_both_languages(self):
        self.assertEqual({k for k in self.m.STR["en"] if k.startswith("ph_")},
                         {k for k in self.m.STR["ka"] if k.startswith("ph_")})


class Autostart(unittest.TestCase):
    """autostart-manager: XDG autostart entries turned on/off for the user only; system files are never written."""
    m = load("autostart/autostart-gui.py")

    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d)
        self.sysdir = os.path.join(self.d, "etc", "xdg", "autostart")
        os.makedirs(self.sysdir)
        self.env = {"HOME": os.path.join(self.d, "home"), "XDG_CONFIG_DIRS": os.path.join(self.d, "etc", "xdg"),
                    "XDG_CURRENT_DESKTOP": "X-Cinnamon", "PATH": "/usr/bin:/bin"}
        self.user = os.path.join(self.d, "home", ".config", "autostart")
        self.sysfile("nm-applet.desktop", "Name=Network\nName[ka]=ქსელი\nExec=nm-applet\n")
        self.sysfile("polkit-agent.desktop", "Name=PolicyKit Agent\nExec=/usr/lib/polkit-gnome-authentication-agent-1\n")
        self.sysfile("kde-only.desktop", "Name=KDE thing\nExec=kthing\nOnlyShowIn=KDE;\n")
        self.sysfile("off-by-default.desktop", "Name=Quiet\nExec=quiet\nX-GNOME-Autostart-enabled=false\n")
        self.sysfile("gone.desktop", "Name=Gone\nExec=gone\nTryExec=/no/such/program\n")

    def sysfile(self, name, body):
        path = os.path.join(self.sysdir, name)
        with open(path, "w") as f:
            f.write("# vendor comment\n[Desktop Entry]\nType=Application\n" + body + "\n[Desktop Action Extra]\nName=Extra\nExec=x\n")
        return path

    def scan(self, lang="en"):
        return {e["id"]: e for e in self.m.scan(self.env, which=lambda c: c in ("nm-applet",), lang=lang)}

    def sys_snapshot(self):
        return {n: open(os.path.join(self.sysdir, n)).read() for n in os.listdir(self.sysdir)}

    def test_states_and_desktop_rules(self):
        e = self.scan()
        self.assertTrue(e["nm-applet.desktop"]["enabled"])
        self.assertEqual(e["nm-applet.desktop"]["scope"], "system")
        self.assertEqual(self.scan("ka")["nm-applet.desktop"]["name"], "ქსელი")
        self.assertEqual(e["kde-only.desktop"]["why"], "desktop")
        self.assertEqual(e["off-by-default.desktop"]["why"], "off")
        self.assertEqual(e["gone.desktop"]["why"], "missing")
        self.assertTrue(e["polkit-agent.desktop"]["critical"])
        self.assertFalse(e["nm-applet.desktop"]["critical"])

    def test_turning_a_system_entry_off_and_on_never_writes_the_system_file(self):
        before = self.sys_snapshot()
        self.m.set_enabled(self.scan()["nm-applet.desktop"], False, self.env)
        e = self.scan()["nm-applet.desktop"]
        self.assertEqual((e["enabled"], e["scope"]), (False, "changed"))
        mine = open(os.path.join(self.user, "nm-applet.desktop")).read()
        self.assertIn("Hidden=true", mine)
        self.assertIn("X-GNOME-Autostart-enabled=false", mine)
        self.assertIn("[Desktop Action Extra]", mine)                 # the rest of the file is kept
        self.assertEqual(mine.count("Hidden="), 1)
        self.m.set_enabled(e, True, self.env)
        self.assertFalse(os.path.exists(os.path.join(self.user, "nm-applet.desktop")))   # our copy is gone again
        self.assertTrue(self.scan()["nm-applet.desktop"]["enabled"])
        # a system entry that is off by default: turning it on needs (and keeps) a copy
        self.m.set_enabled(self.scan()["off-by-default.desktop"], True, self.env)
        self.assertTrue(self.scan()["off-by-default.desktop"]["enabled"])
        self.assertEqual(self.sys_snapshot(), before)

    def test_a_bare_hidden_stub_from_another_tool_counts_as_off(self):
        os.makedirs(self.user)
        with open(os.path.join(self.user, "nm-applet.desktop"), "w") as f:
            f.write("[Desktop Entry]\nHidden=true\n")
        e = self.scan()["nm-applet.desktop"]
        self.assertEqual((e["enabled"], e["scope"], e["exec"]), (False, "changed", "nm-applet"))
        self.m.set_enabled(e, True, self.env)
        self.assertTrue(self.scan()["nm-applet.desktop"]["enabled"])

    def test_add_app_add_command_remove(self):
        app = os.path.join(self.d, "apps", "editor.desktop")
        os.makedirs(os.path.dirname(app))
        with open(app, "w") as f:
            f.write("[Desktop Entry]\nType=Application\nName=Editor\nExec=editor %F\nNoDisplay=true\n")
        n = self.m.add_app(app, self.env)
        e = self.scan()[n]
        self.assertEqual((e["scope"], e["enabled"], e["ours"]), ("user", True, True))
        self.assertNotIn("NoDisplay", open(os.path.join(self.user, n)).read())
        self.assertNotEqual(self.m.add_app(app, self.env), n)           # a second copy gets its own name
        c = self.m.add_command("My Sync!", "rclone mount remote: /mnt/x", self.env, delay=15)
        self.assertEqual(c, "my-sync.desktop")
        text = open(os.path.join(self.user, c)).read()
        self.assertIn("Exec=rclone mount remote: /mnt/x", text)
        self.assertIn("X-GNOME-Autostart-Delay=15", text)
        for bad in (("", "x"), ("n", ""), ("n", "a\nExec=evil"), ("n\nExec=evil", "a"), ("n", "'unclosed")):
            with self.assertRaises(ValueError):
                self.m.add_command(*bad, env=self.env)
        self.m.remove(self.scan()[c], self.env)
        self.assertNotIn(c, self.scan())
        with self.assertRaises(PermissionError):                        # the system's own entry cannot be removed
            self.m.remove(self.scan()["nm-applet.desktop"], self.env)
        self.m.set_enabled(self.scan()["nm-applet.desktop"], False, self.env)
        self.m.remove(self.scan()["nm-applet.desktop"], self.env)        # "reset": back to the system setting
        self.assertTrue(self.scan()["nm-applet.desktop"]["enabled"])

    def test_program_names_never_target_an_interpreter_or_a_helper(self):
        pn = self.m.program_names
        self.assertEqual(pn("nm-applet --indicator"), ["nm-applet"])
        self.assertEqual(pn("/usr/libexec/geoclue-2.0/demos/agent"), ["/usr/libexec/geoclue-2.0/demos/agent"])
        self.assertEqual(pn("env GTK_THEME=x LANG=C foo %U"), ["foo"])
        self.assertEqual(pn("python3 -u /opt/x/app.py --tray"), ["/opt/x/app.py"])
        self.assertEqual(pn("sh -c 'IM_CONFIG_CHECK_ENV=1 im-launch true'"), ["im-launch"])
        self.assertEqual(pn('sh -c "systemctl --user start x.service || exec x"'), [])
        self.assertEqual(pn("bash"), [])
        self.assertEqual(pn("flatpak run org.x.App"), [])
        self.assertEqual(pn("'broken"), [])

    def test_running_and_stop_only_touch_own_matching_processes(self):
        proc = os.path.join(self.d, "proc")
        for pid, argv in ((101, ["nm-applet", "--x"]), (102, ["/usr/bin/python3", "/opt/x/app.py"]), (103, ["/bin/sh", "-c", "y"]),
                          (104, ["/other/agent"]), (105, ["/usr/libexec/geoclue-2.0/demos/agent"])):
            os.makedirs(os.path.join(proc, str(pid)))
            with open(os.path.join(proc, str(pid), "cmdline"), "wb") as f:
                f.write(b"\0".join(a.encode() for a in argv) + b"\0")
        rp = self.m.running_pids
        self.assertEqual(rp(["nm-applet"], proc=proc), [101])
        self.assertEqual(rp(["/opt/x/app.py"], proc=proc), [102])
        self.assertEqual(rp(["/usr/libexec/geoclue-2.0/demos/agent"], proc=proc), [105])     # not the other "agent"
        self.assertEqual(rp([], proc=proc), [])
        self.assertEqual(rp(["nm-applet"], proc=proc, uid=os.getuid() + 1), [])               # someone else's: never
        sent = []
        self.assertEqual(self.m.stop([101, 999], kill=lambda p, s: sent.append((p, s)), proc=proc), 1)
        self.assertEqual(sent, [(101, 15)])
        self.assertEqual(self.m.stop([101], uid=os.getuid() + 1, kill=lambda p, s: sent.append(p), proc=proc), 0)

    def test_start_runs_without_a_shell(self):
        calls = []
        self.m.start({"exec": "foo --a 'b c' %U"}, popen=lambda argv, **kw: calls.append((argv, kw)))
        self.assertEqual(calls[0][0], ["foo", "--a", "b c"])
        self.assertNotIn("shell", calls[0][1])

    def test_installed_apps_skip_hidden_ones(self):
        share = os.path.join(self.d, "share", "applications")
        os.makedirs(share)
        for n, body in (("a.desktop", "Name=Alpha\nExec=a"), ("b.desktop", "Name=Beta\nExec=b\nNoDisplay=true"), ("c.desktop", "Name=C\nType=Link")):
            with open(os.path.join(share, n), "w") as f:
                f.write("[Desktop Entry]\n" + body + "\n")
        env = dict(self.env, XDG_DATA_DIRS=os.path.join(self.d, "share"))
        self.assertEqual([x[0] for x in self.m.installed_apps(env) if x[1].startswith(self.d)], ["Alpha"])

    def test_strings_in_both_languages(self):
        self.assertEqual(set(self.m.STR["en"]), set(self.m.STR["ka"]))


class Hotspot(unittest.TestCase):
    m = load("wifi-hotspot/hotspot-gui.py")

    def test_psk_rules(self):
        self.assertTrue(self.m.valid_psk("abcdefgh"))
        self.assertFalse(self.m.valid_psk("short"))
        self.assertFalse(self.m.valid_psk("a" * 64))
        self.assertFalse(self.m.valid_psk("პაროლი12345"))          # Latin only


class HotspotDevices(unittest.TestCase):
    """Which Wi-Fi adapter hosts the hotspot, which network it shares (common/lsnet.py + the window's helpers)."""
    import lsnet
    m = Hotspot.m
    NM = ("wlp3s0:wifi:connected:Hotspot\neno1:ethernet:connected:Wired connection 1\nbr-e1c0:bridge:connected (externally):br-e1c0\n"
          "lo:loopback:connected (externally):lo\ndocker0:bridge:connected (externally):docker0\n"
          "wlx6070721c3312:wifi:disconnected:--\nveth73b:ethernet:unmanaged:--\n")
    ROUTES = "default via 192.168.0.1 dev eno1 proto dhcp src 192.168.0.2 metric 100\n"

    def fake_run(self, nm=None, routes=None, iw=None):
        with open(os.path.join(ROOT, "tests", "fixtures", "iw_phy_two_adapters.txt")) as f:
            iw_text = iw if iw is not None else f.read()

        def run(cmd, timeout=10):
            if cmd[:1] == ["nmcli"]:
                return 0, nm if nm is not None else self.NM
            if cmd[:2] == ["ip", "-4"]:
                return 0, routes if routes is not None else self.ROUTES
            if cmd[:2] == ["iw", "phy"]:
                return 0, iw_text
            if cmd[:1] == ["udevadm"]:
                dev = os.path.basename(cmd[-1])
                return 0, {"wlp3s0": "ID_VENDOR_FROM_DATABASE=Intel Corporation\nID_MODEL_FROM_DATABASE=Centrino Advanced-N 6205 [Taylor Peak] (Centrino Advanced-N 6205 AGN)",
                           "wlx6070721c3312": "ID_VENDOR_FROM_DATABASE=Ralink Technology, Corp.\nID_MODEL_FROM_DATABASE=MT7601U Wireless Adapter"}.get(dev, "")
            return 1, ""
        return run

    def sysfs(self, d):
        for dev, phy, drv, bus in (("wlp3s0", "phy0", "iwlwifi", "pci"), ("wlx6070721c3312", "phy1", "mt7601u", "usb")):
            base = os.path.join(d, dev)
            os.makedirs(os.path.join(base, "device"))
            os.makedirs(os.path.join(d, "x", phy))
            os.symlink(os.path.join(d, "x", phy), os.path.join(base, "phy80211"))
            os.makedirs(os.path.join(d, "x", drv))
            os.symlink(os.path.join(d, "x", drv), os.path.join(base, "device", "driver"))
            os.makedirs(os.path.join(d, "x", bus))
            os.symlink(os.path.join(d, "x", bus), os.path.join(base, "device", "subsystem"))
        return d

    def test_radios_and_their_modes_from_real_iw_output(self):
        with open(os.path.join(ROOT, "tests", "fixtures", "iw_phy_two_adapters.txt")) as f:
            modes = self.lsnet.parse_iw_phy_modes(f.read())
        self.assertEqual(modes["phy0"], {"IBSS", "managed", "AP", "AP/VLAN", "monitor"})
        self.assertEqual(modes["phy1"], {"managed", "monitor"})                  # the USB MT7601U cannot host a hotspot

    def test_adapters_with_driver_bus_model_and_ap_support(self):
        with tempfile.TemporaryDirectory() as d:
            ads = self.lsnet.wifi_adapters(run=self.fake_run(), sysfs=self.sysfs(d))
        self.assertEqual([a["dev"] for a in ads], ["wlp3s0", "wlx6070721c3312"])          # no cable, bridge, docker, veth
        internal, usb = ads
        self.assertEqual((internal["driver"], internal["bus"], internal["ap"], internal["state"], internal["connection"]),
                         ("iwlwifi", "pci", True, "connected", "Hotspot"))
        self.assertEqual((usb["driver"], usb["bus"], usb["ap"], usb["connection"]), ("mt7601u", "usb", False, ""))
        self.assertEqual(internal["model"], "Centrino Advanced-N 6205")                  # brackets / long alias dropped
        self.assertIn("can host a hotspot", self.lsnet.adapter_label(internal))
        self.assertIn("cannot host a hotspot", self.lsnet.adapter_label(usb))
        self.assertIn("USB", self.lsnet.adapter_label(usb))

    def test_unknown_support_is_not_called_unsupported(self):
        with tempfile.TemporaryDirectory() as d:
            ads = self.lsnet.wifi_adapters(run=self.fake_run(iw=""), sysfs=self.sysfs(d))
        self.assertTrue(all(a["ap"] is None for a in ads))
        self.assertIn("not sure", self.lsnet.adapter_label(ads[0]))

    def test_the_default_choice_is_the_adapter_that_can_host(self):
        with tempfile.TemporaryDirectory() as d:
            ads = self.lsnet.wifi_adapters(run=self.fake_run(), sysfs=self.sysfs(d))
        self.assertEqual(self.m.pick_adapter(ads)["dev"], "wlp3s0")
        self.assertEqual(self.m.pick_adapter(list(reversed(ads)))["dev"], "wlp3s0")          # order of plugging does not matter
        self.assertEqual(self.m.pick_adapter(ads, saved="wlx6070721c3312")["dev"], "wlx6070721c3312")   # the saved profile wins
        self.assertIsNone(self.m.pick_adapter([]))

    def test_networks_that_can_be_shared(self):
        ups = self.lsnet.uplink_choices("wlp3s0", run=self.fake_run())
        self.assertEqual([(u["dev"], u["type"], u["connection"], u["gateway"]) for u in ups],
                         [("eno1", "ethernet", "Wired connection 1", "192.168.0.1")])          # bridge/docker/lo/veth/disconnected left out
        both = self.NM.replace("wlx6070721c3312:wifi:disconnected:--", "wlx6070721c3312:wifi:connected:Home Wi-Fi")
        routes = self.ROUTES + "default via 10.9.0.1 dev wlx6070721c3312 proto dhcp metric 600\n"
        ups = self.lsnet.uplink_choices("wlp3s0", run=self.fake_run(nm=both, routes=routes))
        self.assertEqual([u["dev"] for u in ups], ["eno1", "wlx6070721c3312"])                 # cable first, then Wi-Fi
        self.assertEqual([u["dev"] for u in self.lsnet.uplink_choices("eno1", run=self.fake_run(nm=both, routes=routes))],
                         ["wlx6070721c3312"])                                                  # the hotspot adapter is never its own source
        self.assertIn("Home Wi-Fi", self.lsnet.uplink_label(ups[1]))
        no_route = self.lsnet.uplink_choices("wlp3s0", run=self.fake_run(nm=both, routes=self.ROUTES))
        self.assertEqual([u["dev"] for u in no_route], ["eno1"])                               # connected but no internet route: not offered

    def test_nmcli_escaped_colons(self):
        self.assertEqual(self.lsnet.split_nmcli("wlx1:wifi:connected:My\\:Net"), ["wlx1", "wifi", "connected", "My:Net"])

    def test_configured_uplink_and_helper_lookup(self):
        with tempfile.TemporaryDirectory() as d:
            conf = os.path.join(d, "hotspot-uplink")
            self.assertEqual(self.lsnet.current_uplink(conf), "")
            for text, want in (("eno1\nHotspot\n", "eno1"), ("auto\nHotspot\n", ""), ("", "")):
                with open(conf, "w") as f:
                    f.write(text)
                self.assertEqual(self.lsnet.current_uplink(conf), want)
            self.assertEqual(self.lsnet.helper_path(os.path.join(ROOT, "wifi-hotspot"), extra=()),
                             os.path.join(ROOT, "wifi-hotspot", "hotspot-uplink.sh"))
            self.assertEqual(self.lsnet.helper_path(d, extra=()), "")


class HotspotUplinkScript(unittest.TestCase):
    """The helper's command-line behaviour that needs no root (the routing itself is tested in a container)."""
    script = os.path.join(ROOT, "wifi-hotspot", "hotspot-uplink.sh")

    def test_syntax_and_usage(self):
        self.assertEqual(subprocess.run(["sh", "-n", self.script], capture_output=True).returncode, 0)
        r = subprocess.run(["sh", self.script], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0)
        self.assertIn("install DEVICE", r.stdout)

    def test_install_needs_root_and_a_clean_device_name(self):
        r = subprocess.run(["sh", self.script, "install", "eno1"], capture_output=True, text=True)
        if os.getuid() != 0:
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("root", r.stderr)
        r = subprocess.run(["sh", self.script, "install"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)

    def test_install_writes_config_and_dispatcher_when_pointed_elsewhere(self):
        with tempfile.TemporaryDirectory() as d:
            env = dict(os.environ, HOTSPOT_UPLINK_CONF=os.path.join(d, "etc", "hotspot-uplink"),
                       HOTSPOT_UPLINK_DISPATCH=os.path.join(d, "disp", "90-x"), PATH=os.environ["PATH"])
            r = subprocess.run(["sh", self.script, "install", "wlx6070721c3312;rm -rf x", "My Hotspot"], capture_output=True, text=True, env=env)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            with open(env["HOTSPOT_UPLINK_CONF"]) as f:
                self.assertEqual(f.read(), "wlx6070721c3312rm-rfx\nMy Hotspot\n")          # ';' and spaces cannot survive
            self.assertTrue(os.access(env["HOTSPOT_UPLINK_DISPATCH"], os.X_OK))
            r = subprocess.run(["sh", self.script, "install", "auto"], capture_output=True, text=True, env=env)
            self.assertEqual(r.returncode, 0)
            self.assertFalse(os.path.exists(env["HOTSPOT_UPLINK_DISPATCH"]))                 # automatic = nothing installed
            r = subprocess.run(["sh", self.script, "status"], capture_output=True, text=True, env=env)
            self.assertIn("uplink: auto", r.stdout)


class HotspotClients(unittest.TestCase):
    m = Hotspot.m
    fx = os.path.join(ROOT, "tests", "fixtures")

    def read(self, name):
        with open(os.path.join(self.fx, name)) as f:
            return f.read()

    def test_parse_station_dump(self):
        st = self.m.parse_station_dump(self.read("iw_station_dump.txt"))
        self.assertEqual([x["mac"] for x in st], ["aa:bb:cc:dd:ee:01", "aa:bb:cc:dd:ee:02"])   # MAC lower-cased
        self.assertEqual((st[0]["signal"], st[0]["connected"], st[0]["rx"], st[0]["tx"]), (-45, 3725, 5242880, 1048576))
        self.assertEqual(st[1]["signal"], -71)       # "signal avg" must not override "signal"

    def test_neigh_prefers_ipv4_and_leases_give_names(self):
        self.assertEqual(self.m.parse_neigh(self.read("ip_neigh.txt"))["aa:bb:cc:dd:ee:01"], "10.42.0.35")
        lease = self.m.parse_leases(self.read("dnsmasq.leases"))
        self.assertEqual(lease["aa:bb:cc:dd:ee:01"], ("10.42.0.35", "Giorgis-iPhone"))
        self.assertEqual(lease["aa:bb:cc:dd:ee:02"][1], "")          # "*" = no hostname

    def test_list_clients_merges_sources(self):
        outputs = {"iw": self.read("iw_station_dump.txt"), "ip": self.read("ip_neigh.txt")}
        orig, env = self.m.run, os.environ.get("HOTSPOT_LEASES")
        self.m.run = lambda cmd, timeout=None: (0, outputs[cmd[0]])
        os.environ["HOTSPOT_LEASES"] = os.path.join(self.fx, "dnsmasq.leases")
        try:
            rows = self.m.list_clients("wlp3s0")
        finally:
            self.m.run = orig
            os.environ.pop("HOTSPOT_LEASES", None) if env is None else os.environ.update(HOTSPOT_LEASES=env)
        self.assertEqual([(r["ip"], r["name"]) for r in rows], [("10.42.0.35", "Giorgis-iPhone"), ("10.42.0.77", "")])

    def test_humanizers(self):
        self.assertEqual(self.m.human_secs(42), "42s")
        self.assertEqual(self.m.human_secs(320), "5m 20s")
        self.assertEqual(self.m.human_secs(3725), "1h 2m")
        self.assertEqual(self.m.human_bytes(2048), "2.0 KB")
        self.assertEqual(self.m.human_bytes(512), "512 B")


class Qgis(unittest.TestCase):
    m = load("qgis-installer/qgis-installer-gui.py")
    mint = {"name": "x", "family": "ubuntu", "code": "noble", "pm": "apt-get", "arch": "amd64",
            "supported": True, "ltr_only": True, "apt": True}

    def test_support_table(self):
        s = self.m.SUPPORT
        self.assertTrue(s["ubuntu"]["noble"] and s["ubuntu"]["jammy"] and s["debian"]["bookworm"])   # LTR only
        self.assertFalse(s["debian"]["trixie"] or s["ubuntu"]["resolute"])

    def test_sources_file(self):
        txt = self.m.sources_text(self.mint, "ltr")
        self.assertIn("URIs: https://qgis.org/ubuntu-ltr", txt)
        self.assertIn("Suites: noble", txt)
        d = dict(self.mint, family="debian", code="trixie")
        self.assertIn("URIs: https://qgis.org/debian\n", self.m.sources_text(d, "latest"))

    def test_install_script_has_fingerprint_gate(self):
        sh = self.m.build_install("A", self.mint, "ltr", {"grass": True, "python": True, "server": True})[0]["sh"]
        self.assertIn(self.m.KEY_FPR, sh)
        self.assertIn("exit 1", sh)
        self.assertLess(sh.index("exit 1"), sh.index(self.m.SOURCES + " <<"))   # gate comes before sources are written
        self.assertIn("--no-install-recommends --no-install-suggests qgis-server", sh)

    def test_remove_only_touches_known_user_dirs(self):
        home = os.path.expanduser("~")
        items = [{"kind": "data", "path": home + "/.local/share/QGIS", "sz": "1"},
                 {"kind": "data", "path": home + "/Documents", "sz": "1"},
                 {"kind": "data", "path": "/etc", "sz": "1"}]
        txt = " ".join(s["sh"] for s in self.m.build_remove_steps(items, False, False, self.mint))
        self.assertIn(".local/share/QGIS", txt)
        self.assertNotIn("Documents", txt)
        self.assertNotIn("rm -rf -- /etc", txt)


class Qr(unittest.TestCase):
    import lsqr

    def test_payload_escaping(self):
        self.assertEqual(self.lsqr.wifi_payload("My;Net", 'pa:ss"w,\\d'), 'WIFI:T:WPA;S:My\\;Net;P:pa\\:ss\\"w\\,\\\\d;;')
        self.assertEqual(self.lsqr.wifi_payload("Open", ""), "WIFI:T:nopass;S:Open;;")

    def test_structure(self):
        m = self.lsqr.make_qr("WIFI:T:WPA;S:MyHotspot;P:secret123;;")
        n = len(m)
        self.assertEqual(n, 29)                                   # version 3
        for cx, cy in ((0, 0), (n - 7, 0), (0, n - 7)):           # three finder patterns
            self.assertTrue(all(m[cy][cx + i] and m[cy + 6][cx + i] for i in range(7)))
            self.assertFalse(m[cy + 1][cx + 1] or m[cy + 5][cx + 5])
            self.assertTrue(m[cy + 3][cx + 3])
        self.assertTrue(m[n - 8][8])                              # the fixed dark module

    def test_versions_and_limit(self):
        sizes = [len(self.lsqr.make_qr("x" * k)) for k in (1, 14, 15, 213)]
        self.assertEqual(sizes, [21, 21, 25, 57])
        with self.assertRaises(ValueError):
            self.lsqr.make_qr("x" * 214)


class InstallToolkit2(unittest.TestCase):
    """install.sh linux-toolkit, offline: a stand-in python3 says PySide6 is already there, so nothing is downloaded
    (the real download and start are in tests/real_v2_install_test.sh)."""

    def install(self, d, *extra):
        fake = os.path.join(d, "fakebin")
        os.makedirs(fake, exist_ok=True)
        with open(os.path.join(fake, "python3"), "w") as f:
            f.write("#!/bin/sh\nexit 0\n")
        os.chmod(os.path.join(fake, "python3"), 0o755)
        env = dict(os.environ, PATH=fake + os.pathsep + os.environ["PATH"], HOME=os.path.join(d, "home"))
        env.pop("XDG_CONFIG_HOME", None)
        return subprocess.run(["bash", os.path.join(ROOT, "install.sh"), "--prefix", os.path.join(d, "p"), *extra, "linux-toolkit"],
                              capture_output=True, text=True, env=env, timeout=120)

    def test_copies_the_toolkit_with_its_menu_entry_and_removes_all_of_it(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "p")
            r = self.install(d)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            app = os.path.join(p, "lib", "linux-toolkit", "app")
            for need in ("linux_toolkit/app/main.py", "linux_toolkit/catalog/applications.json", "common/lsprinter.py",
                         "installer/programs.json", "autostart/autostart-gui.py", "wifi-hotspot/hotspot-uplink.sh",
                         "scripts/run-v2.py"):
                self.assertTrue(os.path.isfile(os.path.join(app, need)), need)
            self.assertFalse([x for x, dirs, _ in os.walk(app) if "__pycache__" in dirs])
            self.assertTrue(os.access(os.path.join(p, "bin", "linux-toolkit"), os.X_OK))
            self.assertTrue(os.path.isfile(os.path.join(p, "share/icons/hicolor/scalable/apps/linux-toolkit.svg")))
            with open(os.path.join(p, "share", "applications", "linux-toolkit.desktop")) as f:
                self.assertIn(f"Exec={p}/bin/linux-toolkit\n", f.read())
            with open(os.path.join(app, "install-source")) as f:                  # what updating from the window needs
                self.assertEqual(f.read().split("\n")[:2], [ROOT, p])
            self.assertEqual(self.install(d).returncode, 0)                       # again, over itself
            r = self.install(d, "--uninstall")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            left = [os.path.join(x, n) for x, _, names in os.walk(p) for n in names if n != "mimeinfo.cache"]   # the system's
            self.assertEqual(left, [])

    def test_a_folder_of_the_same_name_that_is_not_ours_stays(self):
        with tempfile.TemporaryDirectory() as d:
            mine = os.path.join(d, "p", "lib", "linux-toolkit", "mine.txt")
            os.makedirs(os.path.dirname(mine))
            open(mine, "w").close()
            r = self.install(d)
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("refusing", r.stdout)
            self.install(d, "--uninstall")
            self.assertTrue(os.path.isfile(mine))


class Shortcuts(unittest.TestCase):
    m = load("shortcuts/shortcuts-gui.py")

    def tool(self, i):
        return next(x for x in self.m.TOOLS if x["id"] == i)

    def make_root(self, d):
        root = os.path.join(d, "checkout")
        for x in self.m.TOOLS:
            if not x["script"]:                                  # installed by a package, nothing in the checkout
                continue
            os.makedirs(os.path.dirname(os.path.join(root, x["script"])), exist_ok=True)
            open(os.path.join(root, x["script"]), "w").close()
        open(os.path.join(root, "install.sh"), "w").close()
        return root

    def test_every_tool_has_the_fields_a_launcher_needs(self):
        ids = [x["id"] for x in self.m.TOOLS]
        self.assertEqual(len(ids), len(set(ids)))
        for x in self.m.TOOLS:
            for k in ("cmd", "file", "icon", "cats"):
                self.assertTrue(x[k], (x["id"], k))
            self.assertIn("script", x)                                    # may be "" for programs installed by a package
            self.assertTrue(x["file"].endswith(".desktop"))
            self.assertEqual(set(x["name"]), {"en", "ka"})
            self.assertEqual(set(x["comment"]), {"en", "ka"})

    def test_resolve_prefers_the_installed_command_then_the_folder(self):
        with tempfile.TemporaryDirectory() as d:
            root, home = self.make_root(d), os.path.join(d, "home")
            tool = self.tool("usb-eject")
            nobin = {"bin_dirs": [os.path.join(d, "no-such-bin")]}          # independent of what the host has installed
            kind, ex = self.m.resolve_exec(tool, root, which=lambda c: "/usr/bin/" + c, home=home, **nobin)
            self.assertEqual((kind, ex), ("installed", "/usr/bin/usb-eject-gui"))
            os.makedirs(os.path.join(home, ".local", "bin"))
            exe = os.path.join(home, ".local", "bin", tool["cmd"])
            open(exe, "w").close()
            os.chmod(exe, 0o755)
            self.assertEqual(self.m.resolve_exec(tool, root, which=lambda c: "/usr/bin/" + c, home=home), ("installed", exe))
            os.remove(exe)
            kind, ex = self.m.resolve_exec(tool, root, which=lambda c: None, home=home, **nobin)
            self.assertEqual(kind, "folder")
            self.assertTrue(ex.startswith("python3 ") and ex.endswith("usb-eject/usb-eject-gui.py"))
            self.assertTrue(self.m.resolve_exec(self.tool("printhub"), root, which=lambda c: None, home=home, **nobin)[1].startswith("sh "))
            self.assertEqual(self.m.resolve_exec(tool, None, which=lambda c: None, home=home, **nobin), (None, None))

    def test_add_replace_foreign_and_remove(self):
        with tempfile.TemporaryDirectory() as d:
            root, desk = self.make_root(d), os.path.join(d, "Desktop")
            kw = {"which": lambda c: None, "home": os.path.join(d, "h"), "bin_dirs": [os.path.join(d, "nobin")]}
            tool = self.tool("wifi-hotspot")
            res, path = self.m.add_shortcut(tool, root, desk, **kw)
            self.assertEqual(res, "added")
            with open(path) as fh:
                text = fh.read()
            self.assertIn("Exec=python3 " + os.path.join(root, "wifi-hotspot/hotspot-gui.py"), text)
            self.assertIn("Name[ka]=Wi-Fi Hotspot", text)
            self.assertIn("X-Toolkit-Id=wifi-hotspot", text)
            self.assertIn("Path=" + os.path.join(root, "wifi-hotspot"), text)
            self.assertTrue(os.access(path, os.X_OK))
            self.assertEqual(self.m.add_shortcut(tool, root, desk, **kw)[0], "added")      # ours: replaced, no error
            self.assertEqual(self.m.remove_shortcut(tool, desk), "removed")
            self.assertEqual(self.m.remove_shortcut(tool, desk), "absent")
            # somebody else's file with the same name is never touched
            with open(os.path.join(desk, tool["file"]), "w") as f:
                f.write("[Desktop Entry]\nName=Mine\nExec=/opt/other/thing\n")
            self.assertEqual(self.m.add_shortcut(tool, root, desk, **kw)[0], "foreign")
            self.assertEqual(self.m.remove_shortcut(tool, desk), "foreign")
            with open(os.path.join(desk, tool["file"])) as fh:
                self.assertIn("Name=Mine", fh.read())
            # not available anywhere -> nothing is written
            self.assertEqual(self.m.add_shortcut(self.tool("printhub"), None, desk, **kw), ("missing", None))

    def test_launchers_made_by_install_sh_are_recognised(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "hotspot-gui.desktop")
            with open(p, "w") as f:
                f.write("[Desktop Entry]\nName=Wi-Fi Hotspot\nExec=/home/k/.local/bin/hotspot-gui\n")
            self.assertTrue(self.m.is_ours(p, self.tool("wifi-hotspot")))
            self.assertFalse(self.m.is_ours(p, self.tool("usb-eject")))
            self.assertFalse(self.m.is_ours(os.path.join(d, "nothing.desktop"), self.tool("usb-eject")))

    def test_find_root(self):
        with tempfile.TemporaryDirectory() as d:
            root = self.make_root(d)
            self.assertEqual(self.m.find_root({"TOOLKIT_ROOT": root}, here="/nowhere/x", home=d), root)
            self.assertEqual(self.m.find_root({}, here=os.path.join(root, "shortcuts"), home=d), root)
            cfg = os.path.join(d, ".config", "linux-scripts")
            os.makedirs(cfg)
            with open(os.path.join(cfg, "root"), "w") as f:
                f.write(root + "\n")
            self.assertEqual(self.m.find_root({}, here="/nowhere/x", home=d), root)       # what install.sh remembered
            self.assertIsNone(self.m.find_root({}, here="/nowhere/x", home=os.path.join(d, "empty")))


class Installer(unittest.TestCase):
    m = load("installer/installer-gui.py")

    def test_other_programs_are_grouped_contiguously(self):
        m = Installer.m
        seen = []
        for x in m.EXTRAS:
            self.assertIn(x["group"], m.GROUP_TEXT)
            if not seen or seen[-1] != x["group"]:
                seen.append(x["group"])
        self.assertEqual(len(seen), len(set(seen)), "a group must not be split in two headings")
        for lang in ("en", "ka"):
            for key in m.GROUP_TEXT.values():
                self.assertIn(key, m.STR[lang])

    def test_every_text_key_used_by_the_window_exists_in_both_languages(self):
        import re
        with open(os.path.join(ROOT, "installer", "installer-gui.py")) as f:
            src = f.read()
        used = set(re.findall(r'\bt\("([a-z_0-9]+)"', src))
        self.assertTrue(used)
        for lang in ("en", "ka"):
            self.assertEqual(sorted(used - set(self.m.STR[lang])), [], lang)

    def test_every_tool_is_one_install_sh_knows(self):
        with open(os.path.join(ROOT, "install.sh")) as f:
            src = f.read()
        for x in self.m.TOOLS:
            self.assertIn(f"[{x['id']}]=", src, x["id"])           # present in install.sh's tables
            self.assertEqual(set(x["name"]), {"en", "ka"})
            self.assertEqual(set(x["info"]), {"en", "ka"})
        self.assertEqual(set(self.m.STR["en"]), set(self.m.STR["ka"]))

    def test_build_command_matches_install_sh_options(self):
        b = self.m.build_command
        self.assertEqual(b("/r", ["usb-eject"], "install", "user", home="/h"),
                         ["bash", "/r/install.sh", "--prefix", "/h/.local", "usb-eject"])
        self.assertEqual(b("/r", ["a", "b"], "uninstall", "user", desktop=True, folders=True, home="/h"),
                         ["bash", "/r/install.sh", "--prefix", "/h/.local", "--uninstall", "--desktop", "--folders", "a", "b"])
        sysc = b("/r", ["usb-eject"], "install", "system", desktop=True, folders=True, home="/h")
        self.assertEqual(sysc, ["bash", "/r/install.sh", "--prefix", "/usr/local", "usb-eject"])   # no launchers as root

    def test_elevation(self):
        self.assertEqual(self.m.elevate(["x"], which=lambda c: "/usr/bin/pkexec", euid=1000), ["pkexec", "x"])
        self.assertIsNone(self.m.elevate(["x"], which=lambda c: None, euid=1000))
        self.assertEqual(self.m.elevate(["x"], which=lambda c: None, euid=0), ["x"])

    def test_installed_state(self):
        tool = {"cmds": ["foo"]}
        ex = lambda p: p in ("/h/.local/bin/foo",)               # noqa: E731
        self.assertEqual(self.m.installed_where(tool, "/h", ex), {"user"})
        ex = lambda p: p in ("/h/.local/bin/foo", "/usr/local/bin/foo")   # noqa: E731
        self.assertEqual(self.m.installed_where(tool, "/h", ex), {"user", "system"})
        self.assertEqual(self.m.installed_where(tool, "/h", lambda p: False), set())

    def test_launcher_text(self):
        txt = self.m.launcher_text("/r")
        self.assertIn('Exec=sh "/r/installer/start.sh"', txt)
        self.assertIn("Path=/r", txt)
        self.assertIn("Name[ka]=", txt)

    def test_a_real_install_and_uninstall_through_the_same_code_path(self):
        with tempfile.TemporaryDirectory() as d:
            lines = []
            cmd = ["bash", os.path.join(ROOT, "install.sh"), "--prefix", d, "usb-eject"]
            self.assertEqual(self.m.run_command(cmd, lines.append), 0)
            self.assertTrue(os.path.exists(os.path.join(d, "bin", "usb-eject-gui")))
            self.assertIn("usb-eject", "".join(lines))
            self.assertEqual(self.m.run_command(cmd[:4] + ["--uninstall"] + cmd[4:], lines.append), 0)
            self.assertFalse(os.path.exists(os.path.join(d, "bin", "usb-eject-gui")))
            self.assertEqual(self.m.run_command(["definitely-not-a-command-xyz", "x"], lines.append), 127)

    def test_start_sh_installs_exactly_the_bootstrap_packages(self):
        import lscommon
        with open(os.path.join(ROOT, "installer", "start.sh")) as f:
            src = f.read()
        for pm, pkgs in lscommon.PYTHON_BOOTSTRAP.items():
            line = next(ln for ln in src.splitlines() if ln.strip().startswith(pm.replace("apt-get", "apt-get") + ")"))
            for pkg in pkgs:
                words = [w.strip('";') for w in line.split("||")[0].split()]
                self.assertIn(pkg, words, (pm, pkg))                              # the table and the shell script agree
        self.assertIn(["apk", "add"], [c for m, c, _ in lscommon.TK_PACKAGES if m == "apk"])
        self.assertEqual([p for m, _, p in lscommon.TK_PACKAGES if m == "apk"], ["python3-tkinter"])   # not the old wrong name

    def test_window_size_fits_small_screens(self):
        f = self.m.fit_geometry
        self.assertEqual(f(1920, 1080), (1040, 600, 760, 470))                   # a big screen gets the wanted size
        self.assertEqual(f(1366, 768), (1040, 600, 760, 470))
        w, h, mw, mh = f(1024, 600)
        self.assertLessEqual(w, 1024 - 30)
        self.assertLessEqual(h, 600 - 80)                                       # room for the panel and the title bar
        self.assertLessEqual(mw, w)
        self.assertLessEqual(mh, h)
        w, h, mw, mh = f(800, 480)                                              # tiny: it still fits, minimums follow
        self.assertTrue(w <= 770 and h <= 400 and mw <= w and mh <= h)

    def test_prerequisite_commands_per_package_manager(self):
        self.assertEqual(self.m.prereq_command("apt-get")[:2], ["sh", "-c"])
        self.assertIn("python3-venv", self.m.prereq_command("apt-get")[2])
        self.assertIn("python3-pip", self.m.prereq_command("dnf")[2])
        self.assertIn("python-pip", self.m.prereq_command("pacman")[2])
        self.assertIsNone(self.m.prereq_command("unknown-pm"))
        self.assertIsNone(self.m.prereq_command(""))

    def test_jobs_stop_at_the_first_failure(self):
        seen = []
        ok, bad, never = ["sh", "-c", "echo one"], ["sh", "-c", "echo two; exit 3"], ["sh", "-c", "echo three"]
        self.assertEqual(self.m.run_jobs([ok, bad, never], seen.append), 3)
        self.assertEqual("".join(seen).split(), ["one", "two"])          # the third never ran
        self.assertEqual(self.m.run_jobs([ok, ok], lambda l: None), 0)
        self.assertEqual(self.m.run_jobs([], lambda l: None), 0)

    def test_tool_path_follows_the_location(self):
        ex = lambda p: p in ("/h/.local/bin/printhub",)            # noqa: E731
        self.assertEqual(self.m.tool_path("printhub", "user", "/h", ex), "/h/.local/bin/printhub")
        self.assertIsNone(self.m.tool_path("printhub", "system", "/h", ex))
        self.assertIsNone(self.m.tool_path("printhub", "user", "/h", lambda p: False))

    def test_window_offers_prerequisite_then_installs_then_starts_printhub(self):
        m = self.m
        calls = {"jobs": None, "asked": [], "popen": []}
        patches = dict(venv_ready=lambda *a, **k: False, detect_pm=lambda: "apt-get",
                       elevate=lambda c, **k: ["pkexec"] + list(c),
                       run_jobs=lambda jobs, on_line, ctl=None: calls.__setitem__("jobs", jobs) or 0,
                       tool_path=lambda *a, **k: "/h/.local/bin/printhub")
        class FakeApp:                                     # only what go() touches, no display needed
            pass
        saved = {k: getattr(m, k) for k in patches}
        saved_mb, saved_popen = (m.messagebox, m.subprocess.Popen)
        try:
            for k, v in patches.items():
                setattr(m, k, v)
            m.messagebox = types.SimpleNamespace(
                askyesno=lambda title, msg: calls["asked"].append(msg) or True,
                showinfo=lambda *a: None, showwarning=lambda *a: None)
            m.subprocess.Popen = lambda cmd, **k: calls["popen"].append(cmd)
            app = FakeApp()
            app.busy, app.where = False, types.SimpleNamespace(get=lambda: "user")
            app.v_desk = app.v_fold = types.SimpleNamespace(get=lambda: False)
            app.selected_ids = lambda: ["printhub"]
            app.selected_extras = lambda: []
            app.b_inst = app.b_un = types.SimpleNamespace(state=lambda *a: None)
            app.lbl_status = types.SimpleNamespace(config=lambda **k: None)
            app.say = lambda *a: None
            app.render = lambda: None
            quiet = types.SimpleNamespace(pack=lambda **k: None, pack_forget=lambda: None, config=lambda **k: None,
                                          start=lambda *a: None, stop=lambda: None, state=lambda *a: None)
            app.runbar, app.prog, app.b_cancel = quiet, quiet, quiet
            app.finish = lambda rc: m.App.finish(app, rc)
            app.start_jobs = lambda *a, **k: m.App.start_jobs(app, *a, **k)
            app.show_progress = lambda pct: None
            app.after = lambda ms, fn, *a: fn(*a)           # run the "UI" hand-off inline
            m.threading = types.SimpleNamespace(Thread=lambda target, daemon: types.SimpleNamespace(start=target))
            m.App.go(app, "install")
            self.assertEqual(len(calls["asked"]), 1)
            self.assertIn("python3-venv", calls["asked"][0])
            jobs = calls["jobs"]
            self.assertEqual(jobs[0][:3], ["pkexec", "sh", "-c"])                 # 1. the prerequisite, as administrator
            self.assertIn("install.sh", jobs[1][1])                                # 2. the install itself, as the user
            self.assertIn("printhub", jobs[1])
            self.assertEqual(calls["popen"], [["/h/.local/bin/printhub"]])         # 3. and PrintHub starts
        finally:
            for k, v in saved.items():
                setattr(m, k, v)
            m.messagebox, m.subprocess.Popen = saved_mb, saved_popen
            import threading
            m.threading = threading

    def test_venv_check_is_false_when_nothing_works(self):
        class R:
            returncode = 1
        self.assertFalse(self.m.venv_ready(run=lambda *a, **k: R()))
        R.returncode = 0
        self.assertTrue(self.m.venv_ready(run=lambda *a, **k: R()))


class Extras(unittest.TestCase):
    ex = Installer.m.extras
    fx = os.path.join(ROOT, "tests", "fixtures", "etcher_release.json")

    def release(self):
        with open(self.fx) as f:
            data = json.load(f)
        return self.ex.etcher_release(fetch=lambda url: data)

    def test_release_parsing_uses_githubs_per_asset_digest(self):
        r = self.release()
        self.assertEqual((r["tag"], r["version"]), ("v2.1.7", "2.1.7"))
        deb = r["assets"]["balena-etcher_2.1.7_amd64.deb"]
        self.assertEqual(deb["sha256"], "9dbea6165ddee1ec1f1b7a38fe92f0d2c54c6217710438a7af6752c267d19395")
        self.assertEqual(r["assets"]["npm-sbom.json"]["sha256"], "")          # no digest -> never offered as a package

    def test_package_choice_per_system(self):
        r = self.release()
        pick = lambda pm, arch="amd64": (self.ex.etcher_asset(r, pm, arch) or {}).get("name")   # noqa: E731
        self.assertEqual(pick("apt-get"), "balena-etcher_2.1.7_amd64.deb")
        self.assertEqual(pick("dnf", "x86_64"), "balena-etcher-2.1.7-1.x86_64.rpm")
        self.assertEqual(pick("zypper", "x86_64"), "balena-etcher-2.1.7-1.x86_64.rpm")
        self.assertIsNone(pick("pacman"))                      # no official package: the page is offered, not a guess
        self.assertIsNone(pick("apt-get", "arm64"))            # the publisher ships x86-64 Linux packages only
        self.assertIsNone(pick(""))

    def test_steps_apt_and_rpm_parse_and_install_what_was_verified(self):
        r = self.release()
        for pm, arch, installer in (("apt-get", "amd64", "apt-get install -y"), ("dnf", "x86_64", "dnf install -y"),
                                    ("zypper", "x86_64", "--allow-unsigned-rpm")):
            steps, info = self.ex.etcher_steps(r, pm, arch, cache_dir="/tmp/cache with space")
            self.assertEqual([x["root"] for x in steps], [False, True, False])
            self.assertIn(installer, steps[1]["sh"])
            self.assertIn(info["sha256"], steps[0]["sh"])
            self.assertIn("--proto '=https'", steps[0]["sh"])
            self.assertIn("'/tmp/cache with space/", steps[1]["sh"])               # quoted: spaces survive
            self.assertEqual(info["source"], "github.com/balena-io/etcher")
            for st in steps:
                self.assertEqual(subprocess.run(["sh", "-n", "-c", st["sh"]], capture_output=True).returncode, 0)
        steps, info = self.ex.etcher_steps(r, "pacman", "x86_64")
        self.assertEqual(steps, [])
        self.assertEqual(info["manual"], self.ex.ETCHER_PAGE)

    def test_download_step_says_so_when_curl_is_missing(self):
        asset = {"name": "x.deb", "url": "https://example.invalid/x.deb", "sha256": "0" * 64}
        r = subprocess.run(["/bin/sh", "-c", self.ex.download_script(asset, "/tmp/never-created")], capture_output=True,
                           text=True, env={"PATH": "/nonexistent"})
        self.assertEqual(r.returncode, 1)
        self.assertIn("curl is not installed", r.stderr)

    @unittest.skipUnless(shutil.which("curl") and shutil.which("sha256sum"), "needs curl and sha256sum")
    def test_download_step_verifies_the_checksum_for_real(self):
        import hashlib
        with tempfile.TemporaryDirectory() as d:
            src = os.path.join(d, "pkg.deb")
            with open(src, "wb") as f:
                f.write(b"the package bytes")
            good = hashlib.sha256(b"the package bytes").hexdigest()
            cache = os.path.join(d, "cache")
            run = lambda sha: subprocess.run(["sh", "-c", self.ex.download_script(       # noqa: E731
                {"name": "pkg.deb", "url": "file://" + src, "sha256": sha}, cache, proto="=file")], capture_output=True, text=True)
            ok = run(good)
            self.assertEqual(ok.returncode, 0, ok.stderr)
            self.assertTrue(os.path.exists(os.path.join(cache, "pkg.deb")))
            os.remove(os.path.join(cache, "pkg.deb"))
            bad = run("0" * 64)                                                           # tampered / wrong -> refuse
            self.assertNotEqual(bad.returncode, 0)
            self.assertIn("CHECKSUM MISMATCH", bad.stderr)
            self.assertEqual(os.listdir(cache), [])                                        # nothing left behind, not even .part

    def test_installed_and_remove(self):
        R = lambda out, rc=0: types.SimpleNamespace(returncode=rc, stdout=out)             # noqa: E731
        self.assertEqual(self.ex.etcher_installed(run=lambda *a, **k: R("install ok installed 2.1.7"), which=lambda c: "/x"), "2.1.7")
        self.assertIsNone(self.ex.etcher_installed(run=lambda *a, **k: R("", 1), which=lambda c: "/x"))
        self.assertIsNone(self.ex.etcher_installed(run=lambda *a, **k: R("install ok installed 1"), which=lambda c: None))
        self.assertIn("apt-get purge -y balena-etcher", self.ex.etcher_remove_steps("apt-get")[0]["sh"])
        self.assertEqual(self.ex.etcher_remove_steps("pacman"), [])

    def test_window_asks_before_downloading_then_runs_download_install_cleanup(self):
        m = Installer.m
        calls = {"asked": []}
        saved = {k: getattr(m, k) for k in ("detect_pm", "elevate")}
        saved_rel, saved_mb = m.extras.etcher_release, m.messagebox
        release = self.release()                       # built before the lookup is replaced below
        try:
            m.detect_pm = lambda: "apt-get"
            m.elevate = lambda c, **k: ["pkexec"] + list(c)
            m.extras.etcher_release = lambda *a, **k: release
            answers = [True]
            m.messagebox = types.SimpleNamespace(askyesno=lambda t_, msg: calls["asked"].append(msg) or answers.pop(0),
                                                 showinfo=lambda *a: None, showwarning=lambda *a: None)
            app = types.SimpleNamespace(lbl_status=types.SimpleNamespace(config=lambda **k: None), update_idletasks=lambda: None)
            with mock.patch("platform.machine", return_value="x86_64"):
                jobs = m.App.etcher_jobs(app, "install")
            self.assertEqual(len(calls["asked"]), 1)
            self.assertIn("9dbea6165ddee1ec1f1b7a38fe92f0d2c54c6217710438a7af6752c267d19395", calls["asked"][0])
            self.assertIn("balena-etcher_2.1.7_amd64.deb (118 MB)", calls["asked"][0])
            self.assertEqual([j[0] for j in jobs], ["sh", "pkexec", "sh"])             # user, administrator, user
            answers.append(False)                                                      # the user says no -> nothing runs
            with mock.patch("platform.machine", return_value="x86_64"):
                self.assertIsNone(m.App.etcher_jobs(app, "install"))
            m.extras.etcher_release = lambda *a, **k: (_ for _ in ()).throw(OSError("offline"))
            answers.append(True)                                                       # offline -> a message, no crash
            self.assertIsNone(m.App.etcher_jobs(app, "install"))
        finally:
            for k, v in saved.items():
                setattr(m, k, v)
            m.extras.etcher_release, m.messagebox = saved_rel, saved_mb


@unittest.skipUnless(shutil.which("git"), "needs git")
class Updater(unittest.TestCase):
    up = load("installer/updater.py")

    def git(self, cwd, *a):
        r = subprocess.run(["git", "-C", cwd, "-c", "user.name=t", "-c", "user.email=t@t", "-c", "init.defaultBranch=main"] + list(a),
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout.strip()

    def world(self, d):
        """A bare 'GitHub', a clone that is the user's checkout, and a second clone that publishes new work."""
        origin = os.path.join(d, "origin.git")
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", origin], check=True)
        mine, other = os.path.join(d, "mine"), os.path.join(d, "other")
        for path in (mine, other):
            subprocess.run(["git", "clone", "-q", origin, path], check=True, capture_output=True)
        with open(os.path.join(other, "install.sh"), "w") as f:
            f.write("#!/bin/sh\necho v1\n")
        self.git(other, "add", "-A")
        self.git(other, "commit", "-q", "-m", "first")
        self.git(other, "push", "-q", "origin", "main")
        self.git(mine, "pull", "-q", "origin", "main")
        return origin, mine, other

    def publish(self, other, text, title):
        with open(os.path.join(other, "install.sh"), "w") as f:
            f.write(text)
        self.git(other, "commit", "-q", "-am", title)
        self.git(other, "push", "-q", "origin", "main")

    def test_check_sees_new_work_and_update_pulls_it(self):
        with tempfile.TemporaryDirectory() as d:
            origin, mine, other = self.world(d)
            res = self.up.check(mine)
            self.assertEqual((res["mode"], res["behind"]), ("git", 0))
            self.publish(other, "#!/bin/sh\necho v2\n", "Add the new thing")
            self.publish(other, "#!/bin/sh\necho v3\n", "Fix the other thing")
            res = self.up.check(mine)
            self.assertEqual(res["behind"], 2)
            self.assertEqual([t for _, t in res["commits"]], ["Fix the other thing", "Add the new thing"])
            ok, msg = self.up.update(mine)
            self.assertTrue(ok, msg)
            with open(os.path.join(mine, "install.sh")) as f:
                self.assertIn("v3", f.read())
            self.assertEqual(self.up.check(mine)["behind"], 0)

    def test_update_refuses_when_you_changed_a_tracked_file(self):
        with tempfile.TemporaryDirectory() as d:
            origin, mine, other = self.world(d)
            self.publish(other, "#!/bin/sh\necho v2\n", "new")
            with open(os.path.join(mine, "install.sh"), "a") as f:
                f.write("# my own edit\n")
            ok, msg = self.up.update(mine)
            self.assertFalse(ok)
            self.assertIn("install.sh", msg)
            with open(os.path.join(mine, "install.sh")) as f:
                self.assertIn("my own edit", f.read())                              # nothing was overwritten

    def test_update_from_another_branch_switches_to_main_when_clean(self):
        with tempfile.TemporaryDirectory() as d:
            origin, mine, other = self.world(d)
            self.git(mine, "checkout", "-q", "-b", "feature")
            self.publish(other, "#!/bin/sh\necho v2\n", "new on main")
            ok, msg = self.up.update(mine)
            self.assertTrue(ok, msg)
            self.assertEqual(self.up.local_info(mine)["branch"], "main")

    def test_a_plain_copy_is_adopted_and_keeps_untracked_files(self):
        with tempfile.TemporaryDirectory() as d:
            origin, mine, other = self.world(d)
            self.publish(other, "#!/bin/sh\necho v2\n", "new")
            copy = os.path.join(d, "usb copy")                                       # a folder copied without .git, a space in the path
            os.makedirs(copy)
            with open(os.path.join(copy, "install.sh"), "w") as f:
                f.write("#!/bin/sh\necho v1\n")
            with open(os.path.join(copy, "start-installer.desktop"), "w") as f:
                f.write("per machine launcher\n")
            self.assertEqual(self.up.check(copy)["mode"], "adopt")
            ok, msg = self.up.adopt(copy, url=origin)
            self.assertTrue(ok, msg)
            with open(os.path.join(copy, "install.sh")) as f:
                self.assertIn("v2", f.read())                                        # brought to the latest
            self.assertTrue(os.path.exists(os.path.join(copy, "start-installer.desktop")))   # untracked file untouched
            self.assertTrue(self.up.local_info(copy)["git"])                          # from now on a normal checkout
            self.assertEqual(self.up.check(copy)["mode"], "git")
            self.assertFalse(self.up.adopt(copy, url=origin)[0])                      # not twice

    def test_adopt_saves_your_changed_files_first_and_leaves_no_half_checkout_on_failure(self):
        with tempfile.TemporaryDirectory() as d:
            origin, mine, other = self.world(d)
            copy = os.path.join(d, "copy")
            os.makedirs(copy)
            with open(os.path.join(copy, "install.sh"), "w") as f:
                f.write("#!/bin/sh\necho MY OWN EDIT\n")                           # differs from GitHub's: would be overwritten
            bak = os.path.join(d, "bak")
            ok, msg = self.up.adopt(copy, url=origin, backup_dir=bak)
            self.assertTrue(ok, msg)
            self.assertIn("MY OWN EDIT", open(os.path.join(bak, "install.sh")).read())
            self.assertIn("1 file(s) of yours", msg)
            other_copy = os.path.join(d, "copy2")
            os.makedirs(other_copy)
            open(os.path.join(other_copy, "install.sh"), "w").write("x")
            ok, msg = self.up.adopt(other_copy, url=os.path.join(d, "nowhere"), backup_dir=os.path.join(d, "bak2"))
            self.assertFalse(ok)
            self.assertFalse(os.path.exists(os.path.join(other_copy, ".git")))        # a failed adoption leaves the folder as it was

    def test_adopt_refuses_the_wrong_folder_and_nested_repositories(self):
        with tempfile.TemporaryDirectory() as d:
            empty = os.path.join(d, "empty")
            os.makedirs(empty)
            ok, msg = self.up.adopt(empty, url="file:///nowhere")
            self.assertFalse(ok)
            self.assertIn("install.sh", msg)
            origin, mine, other = self.world(d)
            inner = os.path.join(mine, "sub")
            os.makedirs(inner)
            open(os.path.join(inner, "install.sh"), "w").close()
            res = self.up.check(inner)
            self.assertEqual(res["mode"], "error")                                   # inside somebody else's repository
            self.assertFalse(self.up.adopt(inner, url=origin)[0])

    def test_offline_is_an_error_not_a_crash(self):
        with tempfile.TemporaryDirectory() as d:
            origin, mine, other = self.world(d)
            self.git(mine, "remote", "set-url", "origin", os.path.join(d, "gone.git"))
            res = self.up.check(mine)
            self.assertEqual(res["mode"], "error")
            self.assertTrue(res["error"])

    def test_settings_roundtrip_and_the_quiet_check_schedule(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "x", "settings.json")
            self.assertEqual(self.up.load_settings(path), {})
            self.assertTrue(self.up.save_settings({"auto_update_check": False, "last_update_check": 5}, path))
            self.assertEqual(self.up.load_settings(path)["auto_update_check"], False)
            with open(path, "w") as f:
                f.write("{broken")
            self.assertEqual(self.up.load_settings(path), {})                          # damaged file -> defaults
        self.assertTrue(self.up.should_check({}, now=10 ** 9))                          # on by default (never checked before)
        self.assertFalse(self.up.should_check({"auto_update_check": False}, now=10 ** 9))
        self.assertFalse(self.up.should_check({"last_update_check": 1000}, now=1000 + 60))     # checked a minute ago
        self.assertTrue(self.up.should_check({"last_update_check": 1000}, now=1000 + self.up.CHECK_INTERVAL))


class UpdaterWithoutGit(unittest.TestCase):
    """No git on the computer: GitHub's API + snapshot download, Python only."""
    u = load("installer/updater.py")
    SHA1, SHA2 = "a" * 40, "b" * 40

    def no_git(self, *a, **k):
        raise FileNotFoundError("git")

    def snapshot(self, d, files, extra=None):
        import io
        import tarfile
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w:gz") as tar:
            for name, data in dict(files, **(extra or {})).items():
                ti = tarfile.TarInfo(name)
                ti.size = len(data)
                ti.mode = 0o755 if name.endswith(".sh") else 0o644
                tar.addfile(ti, io.BytesIO(data))
        return io.BytesIO(buf.getvalue())

    def folder(self, d):
        root = os.path.join(d, "ls")
        os.makedirs(root)
        with open(os.path.join(root, "install.sh"), "w") as f:
            f.write("old\n")
        with open(os.path.join(root, "mine.txt"), "w") as f:
            f.write("keep\n")
        return root

    def test_missing_git_switches_to_archive_mode(self):
        with tempfile.TemporaryDirectory() as d:
            root = self.folder(d)
            calls = []

            def fetch(url):
                calls.append(url)
                return {"sha": self.SHA2}
            res = self.u.check(root, run=self.no_git, fetch=fetch)
            self.assertEqual(res["mode"], "archive")
            self.assertIsNone(res["behind"])                         # commit unknown the first time
            self.assertTrue(res["local"]["git_missing"])
            self.assertEqual(res["latest"], self.SHA2)

    def test_behind_uses_the_compare_api_and_marker(self):
        with tempfile.TemporaryDirectory() as d:
            root = self.folder(d)
            with open(os.path.join(root, ".installed-sha"), "w") as f:
                f.write(self.SHA1 + "\n")

            def fetch(url):
                if url.endswith("/commits/main"):
                    return {"sha": self.SHA2}
                self.assertIn(f"compare/{self.SHA1}...{self.SHA2}", url)
                return {"ahead_by": 2, "commits": [{"sha": "1" * 40, "commit": {"message": "first\n\nbody"}},
                                                    {"sha": "2" * 40, "commit": {"message": "second"}}]}
            res = self.u.check(root, run=self.no_git, fetch=fetch)
            self.assertEqual((res["mode"], res["behind"]), ("archive", 2))
            self.assertEqual(res["commits"][0], ("2222222", "second"))        # newest first
            with open(os.path.join(root, ".installed-sha"), "w") as f:
                f.write(self.SHA2 + "\n")
            self.assertEqual(self.u.check(root, run=self.no_git, fetch=fetch)["behind"], 0)

    def test_offline_is_an_error_not_a_crash(self):
        with tempfile.TemporaryDirectory() as d:
            def boom(url):
                raise OSError("offline")
            res = self.u.check(self.folder(d), run=self.no_git, fetch=boom)
            self.assertEqual(res["mode"], "error")
            self.assertIn("offline", res["error"])

    def test_update_replaces_changed_files_backs_up_and_keeps_the_rest(self):
        with tempfile.TemporaryDirectory() as d:
            root = self.folder(d)
            snap = self.snapshot(d, {"ls-main/install.sh": b"new\n", "ls-main/installer/new.py": b"x\n", "ls-main/run.sh": b"#!/bin/sh\n"})
            ok, msg = self.u.update_archive(root, self.SHA2, opener=lambda req, timeout=0: snap, backup_dir=os.path.join(d, "bak"))
            self.assertTrue(ok, msg)
            self.assertEqual(open(os.path.join(root, "install.sh")).read(), "new\n")
            self.assertEqual(open(os.path.join(root, "mine.txt")).read(), "keep\n")
            self.assertTrue(os.path.exists(os.path.join(root, "installer", "new.py")))
            self.assertEqual(open(os.path.join(d, "bak", "install.sh")).read(), "old\n")
            self.assertTrue(os.access(os.path.join(root, "run.sh"), os.X_OK))
            self.assertEqual(open(os.path.join(root, ".installed-sha")).read().strip(), self.SHA2)

    def test_hostile_or_wrong_archives_are_refused(self):
        with tempfile.TemporaryDirectory() as d:
            root = self.folder(d)
            evil = self.snapshot(d, {"x/install.sh": b"n\n"}, {"x/../../escape.txt": b"boom"})
            ok, msg = self.u.update_archive(root, self.SHA2, opener=lambda req, timeout=0: evil, backup_dir=os.path.join(d, "b"))
            self.assertTrue(ok, msg)
            self.assertFalse(os.path.exists(os.path.join(d, "escape.txt")))
            self.assertFalse(os.path.exists(os.path.join(os.path.dirname(root), "escape.txt")))
            wrong = self.snapshot(d, {"x/readme": b"n\n"})
            ok, msg = self.u.update_archive(root, self.SHA2, opener=lambda req, timeout=0: wrong)
            self.assertFalse(ok)
            ok, msg = self.u.update_archive(root, "not-a-sha")
            self.assertFalse(ok)
            ok, msg = self.u.update_archive(d, self.SHA2)                # no install.sh there
            self.assertFalse(ok)

    # ---- the update must never write outside the folder, never leave it half-updated, never trust the archive ----
    def raw_snapshot(self, members, comment=None):
        """members: [(name, kind, data_or_target)] kind in file|symlink|hardlink|dir."""
        import io
        import tarfile
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w:gz", format=tarfile.PAX_FORMAT, pax_headers={"comment": comment} if comment else None) as tar:
            for name, kind, data in members:
                ti = tarfile.TarInfo(name)
                if kind == "file":
                    ti.size = len(data)
                    tar.addfile(ti, io.BytesIO(data))
                elif kind == "dir":
                    ti.type = tarfile.DIRTYPE
                    tar.addfile(ti)
                else:
                    ti.type = tarfile.SYMTYPE if kind == "symlink" else tarfile.LNKTYPE
                    ti.linkname = data
                    tar.addfile(ti)
        return io.BytesIO(buf.getvalue())

    def update(self, root, snap, **kw):
        return self.u.update_archive(root, self.SHA2, opener=lambda req, timeout=0: snap, backup_dir=os.path.join(os.path.dirname(root), "bak"), **kw)

    def test_a_symbolic_link_is_never_written_through(self):
        with tempfile.TemporaryDirectory() as d:
            root = self.folder(d)
            outside = os.path.join(d, "outside")
            os.makedirs(outside)
            victim = os.path.join(outside, "victim.txt")
            with open(victim, "w") as f:
                f.write("PRECIOUS")
            os.symlink(victim, os.path.join(root, "README.md"))                      # a file link inside the folder
            os.symlink(outside, os.path.join(root, "common"))                        # a folder link inside the folder
            snap = self.raw_snapshot([("t/install.sh", "file", b"new\n"), ("t/README.md", "file", b"HOSTILE"),
                                      ("t/common/x.py", "file", b"planted"), ("t/ok.txt", "file", b"fine")])
            ok, msg = self.update(root, snap)
            self.assertTrue(ok, msg)
            self.assertEqual(open(victim).read(), "PRECIOUS")
            self.assertFalse(os.path.exists(os.path.join(outside, "x.py")))
            self.assertTrue(os.path.islink(os.path.join(root, "README.md")))        # the user's links are exactly as they were
            self.assertTrue(os.path.islink(os.path.join(root, "common")))
            self.assertEqual(open(os.path.join(root, "ok.txt")).read(), "fine")      # everything else still updated
            self.assertIn("2 file(s) kept because they are symbolic links", msg)
            ok, files = self.u.preview_archive(root, self.SHA2, opener=lambda req, timeout=0: self.raw_snapshot(
                [("t/install.sh", "file", b"newer\n"), ("t/README.md", "file", b"x")]))
            self.assertEqual(files, [("changed", "install.sh")])                     # the preview does not promise the linked file

    def test_the_root_may_itself_be_reached_through_a_link(self):
        with tempfile.TemporaryDirectory() as d:
            root = self.folder(d)
            link = os.path.join(d, "alias")
            os.symlink(root, link)
            ok, msg = self.update(link, self.raw_snapshot([("t/install.sh", "file", b"new\n")]))
            self.assertTrue(ok, msg)
            self.assertEqual(open(os.path.join(root, "install.sh")).read(), "new\n")

    def test_unsafe_archive_entries_are_skipped_and_a_wrong_commit_or_size_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            root = self.folder(d)
            evil = self.raw_snapshot([("t/install.sh", "file", b"new\n"), ("t/link", "symlink", "/etc/passwd"),
                                      ("t/hard", "hardlink", "t/install.sh"), ("/abs.txt", "file", b"x"),
                                      ("t/../../up.txt", "file", b"x"), ("other/file.txt", "file", b"x")])
            ok, msg = self.update(root, evil)
            self.assertTrue(ok, msg)
            self.assertEqual(sorted(os.listdir(root)), [".installed-sha", "install.sh", "mine.txt"])
            self.assertFalse(os.path.exists(os.path.join(d, "up.txt")) or os.path.exists("/abs.txt"))
        with tempfile.TemporaryDirectory() as d:
            root = self.folder(d)
            ok, msg = self.update(root, self.raw_snapshot([("t/install.sh", "file", b"new\n")], comment="c" * 40))
            self.assertFalse(ok)
            self.assertIn("different commit", msg)
            self.assertEqual(open(os.path.join(root, "install.sh")).read(), "old\n")
            ok, msg = self.update(root, self.raw_snapshot([("t/install.sh", "file", b"new\n")], comment=self.SHA2))
            self.assertTrue(ok, msg)                                                  # the right commit id is accepted
        with tempfile.TemporaryDirectory() as d:
            root = self.folder(d)
            with mock.patch.object(self.u, "MAX_DOWNLOAD", 100):
                ok, msg = self.update(root, self.raw_snapshot([("t/install.sh", "file", b"n" * 5000)]))
            self.assertFalse(ok)
            self.assertIn("larger than the toolkit", msg)

    def test_an_interrupted_update_puts_everything_back(self):
        with tempfile.TemporaryDirectory() as d:
            root = self.folder(d)
            with open(os.path.join(root, "second.txt"), "w") as f:
                f.write("second old\n")
            snap = self.raw_snapshot([("t/install.sh", "file", b"new\n"), ("t/second.txt", "file", b"second new\n"),
                                      ("t/sub/deep/added.py", "file", b"added\n"), ("t/zzz.txt", "file", b"last\n")])
            real, calls = os.replace, []

            def flaky(a, b):                                            # the disk fails at the 4th rename; later ones (the rollback) work
                calls.append(b)
                if len(calls) == 4:
                    raise OSError(28, "No space left on device")
                return real(a, b)
            with mock.patch.object(self.u.os, "replace", flaky):
                ok, msg = self.update(root, snap)
            self.assertFalse(ok)
            self.assertIn("No space left", msg)
            self.assertIn("put back as it was", msg)
            self.assertEqual(open(os.path.join(root, "install.sh")).read(), "old\n")
            self.assertEqual(open(os.path.join(root, "second.txt")).read(), "second old\n")
            self.assertEqual(sorted(os.listdir(root)), ["install.sh", "mine.txt", "second.txt"])      # no new file, folder or leftover
            self.assertFalse(os.path.exists(os.path.join(root, ".installed-sha")))                   # not recorded as updated

    def test_a_changed_executable_bit_alone_counts_as_a_change(self):
        with tempfile.TemporaryDirectory() as d:
            root = self.folder(d)
            with open(os.path.join(root, "run.sh"), "w") as f:
                f.write("#!/bin/sh\n")
            os.chmod(os.path.join(root, "install.sh"), 0o755)
            ok, files = self.u.preview_archive(root, self.SHA2, opener=lambda req, timeout=0: self.snapshot(d, {"t/install.sh": b"old\n", "t/run.sh": b"#!/bin/sh\n"}))
            self.assertEqual(files, [("changed", "run.sh")])                          # same text, but the snapshot's is executable

    def test_preview_lists_what_would_change_and_touches_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            root = self.folder(d)
            snap = self.snapshot(d, {"ls-main/install.sh": b"new\n", "ls-main/a/b.py": b"x\n", "ls-main/same.txt": b"s\n"})
            with open(os.path.join(root, "same.txt"), "w") as f:
                f.write("s\n")
            ok, files = self.u.preview_archive(root, self.SHA2, opener=lambda req, timeout=0: snap)
            self.assertTrue(ok, files)
            self.assertEqual(files, [("changed", "install.sh"), ("new", "a/b.py")])
            with open(os.path.join(root, "install.sh")) as f:
                self.assertEqual(f.read(), "old\n")
            self.assertFalse(os.path.exists(os.path.join(root, ".installed-sha")))
            ok, msg = self.u.preview_archive(root, "zz")
            self.assertFalse(ok)

    def test_settings_has_a_github_button(self):
        self.assertEqual(self.u.REPO_PAGE, "https://github.com/kapo-Toolkits/linux-scripts")
        self.assertEqual(self.u.REPO_URL, self.u.REPO_PAGE + ".git")
        self.assertTrue(hasattr(Installer.m.App, "open_repo"))
        with mock.patch("webbrowser.open", return_value=True) as wb:
            Installer.m.App.open_repo(object())
        wb.assert_called_once_with(self.u.REPO_PAGE)

    def test_apply_dispatches_and_banner(self):
        with mock.patch.object(self.u, "update_archive", return_value=(True, "ok")) as ua:
            self.assertEqual(self.u.apply("/x", {"mode": "archive", "latest": self.SHA2}), (True, "ok"))
            ua.assert_called_once_with("/x", self.SHA2)
        b = Installer.m.banner_for
        self.assertEqual(b({"mode": "archive", "behind": 3}, {}, 1000), ("behind", 3))
        self.assertIsNone(b({"mode": "archive", "behind": 0}, {}, 1000))
        self.assertEqual(b({"mode": "archive", "behind": None}, {}, 1000), ("plain", None))
        self.assertIsNone(b({"mode": "archive", "behind": None}, {"update_snooze_until": 5000}, 1000))


class VendorPrograms(unittest.TestCase):
    """VS Code, Discord, RustDesk, Tabby, WinBoat, ArtCraft: how they are fetched and verified."""
    ex = Installer.m.extras

    def release(self, app_id, names):
        v = "9.9.9"
        return {"tag": "v" + v, "version": v,
                "assets": {n.format(v=v): {"url": "https://github.com/x/" + n.format(v=v), "size": 5 << 20, "sha256": "ab" * 32}
                           for n in names}}

    def test_github_apps_pick_the_right_deb_and_gate_on_sha256(self):
        for app_id, app in self.ex.GITHUB_APPS.items():
            rel = self.release(app_id, app["asset"].values())
            self.assertEqual(bool(self.ex.github_steps(app_id, rel, "dnf", "x86_64")[0]), "rpm_x86" in app["asset"], app_id)
            steps, info = self.ex.github_steps(app_id, rel, "apt-get", "x86_64")
            self.assertEqual([x["root"] for x in steps], [False, True, False], app_id)
            self.assertIn("sha256sum -c", steps[0]["sh"])
            self.assertIn("--proto '=https'", steps[0]["sh"])
            self.assertLess(steps[0]["sh"].index("sha256sum -c"), steps[0]["sh"].index("mv "))
            self.assertIn("apt-get install -y", steps[1]["sh"])
            self.assertEqual(info["sha256"], "ab" * 32)
            for st in steps:
                self.assertEqual(subprocess.run(["sh", "-n", "-c", st["sh"]], capture_output=True).returncode, 0, app_id)
            for pm, arch in (("dnf", "i386"), ("apt-get", "i386"), ("pacman", "x86_64")) + ((() if "rpm_x86" in app["asset"] else (("dnf", "x86_64"),))):
                steps, info = self.ex.github_steps(app_id, rel, pm, arch)
                self.assertEqual(steps, [])
                self.assertIn("github.com/" + app["repo"], info["manual"])

    def test_electerm_rpm(self):
        app = self.ex.GITHUB_APPS["electerm"]
        rel = self.release("electerm", app["asset"].values())
        for pm, cpu, name, cmd in (("dnf", "x86_64", "electerm-9.9.9-linux-x86_64.rpm", "dnf install -y"),
                                   ("dnf", "aarch64", "electerm-9.9.9-linux-aarch64.rpm", "dnf install -y"),
                                   ("zypper", "x86_64", "electerm-9.9.9-linux-x86_64.rpm", "--allow-unsigned-rpm")):
            steps, info = self.ex.github_steps("electerm", rel, pm, cpu)
            self.assertEqual((info["file"], [x["root"] for x in steps]), (name, [False, True, False]))
            self.assertIn(cmd, steps[1]["sh"])
            self.assertIn("sha256sum -c", steps[0]["sh"])
        self.assertEqual(self.ex.github_steps("electerm", rel, "pacman", "x86_64")[0], [])
        self.assertIn("dnf remove -y electerm", self.ex.github_remove_steps("electerm", "dnf")[0]["sh"])
        self.assertIn("zypper --non-interactive remove electerm", self.ex.github_remove_steps("electerm", "zypper")[0]["sh"])
        self.assertEqual(self.ex.github_remove_steps("electerm", "pacman"), [])
        self.assertEqual(self.ex.installed_version("electerm", which=lambda c: "/x" if c == "rpm" else None,
                         run=lambda *a, **k: subprocess.CompletedProcess(a, 0, "5.9.0-1", "")), "5.9.0-1")

    def test_no_digest_means_no_install(self):
        rel = self.release("tabby", self.ex.GITHUB_APPS["tabby"]["asset"].values())
        for a in rel["assets"].values():
            a["sha256"] = ""
        self.assertEqual(self.ex.github_steps("tabby", rel, "apt-get", "amd64")[0], [])

    def test_arm_only_where_the_project_ships_it(self):
        for app_id, ok in (("rustdesk", True), ("tabby", True), ("artcraft", True), ("winboat", False)):
            rel = self.release(app_id, self.ex.GITHUB_APPS[app_id]["asset"].values())
            self.assertEqual(bool(self.ex.github_steps(app_id, rel, "apt-get", "aarch64")[0]), ok, app_id)

    def test_tetheron_deb_and_its_warning(self):
        app = self.ex.GITHUB_APPS["tetheron"]
        rel = self.release("tetheron", app["asset"].values())
        steps, info = self.ex.github_steps("tetheron", rel, "apt-get", "x86_64")
        self.assertEqual(info["file"], "tether_9.9.9-1_amd64.deb")
        self.assertEqual([x["root"] for x in steps], [False, True, False])
        self.assertIn("7360", info["app_notes"]["en"])
        self.assertIn("7360", info["app_notes"]["ka"])
        for pm, cpu in (("apt-get", "aarch64"), ("dnf", "x86_64"), ("pacman", "x86_64")):
            self.assertEqual(self.ex.github_steps("tetheron", rel, pm, cpu)[0], [], (pm, cpu))
        self.assertIn("apt-get purge -y tether", self.ex.github_remove_steps("tether", "apt-get")[0]["sh"])

    def test_release_lookup_reads_digests(self):
        data = {"tag_name": "v1.2", "assets": [{"name": "a.deb", "browser_download_url": "https://h/a.deb", "size": 3,
                                                  "digest": "sha256:" + "cd" * 32}, {"name": "b", "browser_download_url": "u"}]}
        rel = self.ex.github_release("winboat", fetch=lambda url: data)
        self.assertEqual(rel["version"], "1.2")
        self.assertEqual(rel["assets"]["a.deb"]["sha256"], "cd" * 32)
        self.assertEqual(rel["assets"]["b"]["sha256"], "")

    def test_vscode_recipe(self):
        steps, info = self.ex.vscode_steps("apt-get", "amd64")
        sh = steps[0]["sh"]
        self.assertEqual(subprocess.run(["sh", "-n", "-c", sh], capture_output=True).returncode, 0)
        self.assertIn("BC528686B50D79E339D3721CEB3E94ADBE1229CF", sh)
        self.assertLess(sh.index("KEY FINGERPRINT MISMATCH"), sh.index("install -D -m644"))
        self.assertIn("https://packages.microsoft.com/repos/code", sh)
        self.assertTrue(sh.rstrip().endswith("apt-get install -y code"))
        self.assertEqual(self.ex.vscode_steps("dnf", "x86_64")[0], [])

    def test_discord_recipe(self):
        steps, info = self.ex.discord_steps("apt-get", "x86_64")
        self.assertEqual([x["root"] for x in steps], [False, True, False])
        self.assertIn("--proto '=https'", steps[0]["sh"])
        self.assertIn("--proto-redir '=https'", steps[0]["sh"])
        self.assertIn("grep -qx discord", steps[0]["sh"])             # what arrived must be the discord package
        for st in steps:
            self.assertEqual(subprocess.run(["sh", "-n", "-c", st["sh"]], capture_output=True).returncode, 0)
        self.assertEqual(self.ex.discord_steps("apt-get", "aarch64")[0], [])

    def test_installed_and_remove(self):
        ok = types.SimpleNamespace(returncode=0, stdout="install ok installed")
        gone = types.SimpleNamespace(returncode=1, stdout="")
        self.assertTrue(self.ex.deb_installed("code", run=lambda *a, **k: ok, which=lambda c: "/x"))
        self.assertFalse(self.ex.deb_installed("code", run=lambda *a, **k: gone, which=lambda c: "/x" if c == "dpkg-query" else None))
        self.assertTrue(self.ex.deb_installed("code", "code", run=lambda *a, **k: gone, which=lambda c: "/x"))
        self.assertIn("apt-get purge -y rustdesk", self.ex.apt_remove_steps("rustdesk", "apt-get")[0]["sh"])
        self.assertEqual(self.ex.apt_remove_steps("rustdesk", "dnf"), [])

    def test_every_new_program_is_in_the_window_and_the_shortcuts(self):
        ids = {x["id"] for x in Installer.m.EXTRAS}
        sc = {x["id"] for x in load("shortcuts/shortcuts-gui.py").TOOLS}
        for i in ("vscode", "discord", *self.ex.GITHUB_APPS):
            self.assertIn(i, ids)
            self.assertIn(i, sc)


class ProgramUpdates(unittest.TestCase):
    ex = Installer.m.extras

    def test_version_compare(self):
        k = self.ex.version_key
        self.assertEqual(k("1:2.1.7-3"), (2, 1, 7))
        self.assertEqual(k("v0.4.1"), (0, 4, 1))
        self.assertEqual(k("1.0.161"), (1, 0, 161))
        self.assertGreater(k("1.0.238"), k("1.0.99"))            # numbers, not text
        self.assertGreater(k("0.4.1"), k("0.3.2-1"))
        self.assertEqual(k("1.142.0-1792035033"), (1, 142, 0))

    def test_only_installed_and_older_ones_are_reported(self):
        have = {"rustdesk": "1.4.0", "tabby-terminal": "1.0.238", "balena-etcher": "2.1.7"}
        rel = {"rustdesk": "1.5.0", "tabby": "1.0.238", "winboat": "9.9.9", "artcraft": "9.9.9"}
        found, failed = self.ex.outdated(installed=have.get, github=lambda i: {"version": rel[i]},
                                         etcher=lambda: {"version": "2.1.8"}, codex_have=lambda: None)   # not the Codex on this machine
        self.assertEqual({x["id"] for x in found}, {"rustdesk", "etcher"})      # winboat/artcraft not installed, tabby current
        self.assertEqual(failed, [])
        r = next(x for x in found if x["id"] == "rustdesk")
        self.assertEqual((r["installed"], r["latest"]), ("1.4.0", "1.5.0"))

    def test_a_failed_lookup_is_named_not_guessed(self):
        def boom(i):
            raise OSError("offline")
        found, failed = self.ex.outdated(installed=lambda p: "1.0" if p == "rustdesk" else None, github=boom, codex_have=lambda: None)
        self.assertEqual((found, failed), ([], ["rustdesk"]))

    def test_installed_version(self):
        ok = types.SimpleNamespace(returncode=0, stdout="install ok installed 1.5.0")
        self.assertEqual(self.ex.installed_version("x", run=lambda *a, **k: ok, which=lambda c: "/x"), "1.5.0")
        self.assertIsNone(self.ex.installed_version("x", run=lambda *a, **k: ok, which=lambda c: None))


class FullRemoval(unittest.TestCase):
    """Uninstall takes the program AND what the installer added to apt (repository entry, key) off the system."""
    ex = Installer.m.extras

    def fake_bin(self, d, insiders=False):
        b = os.path.join(d, "bin")
        os.makedirs(b)
        log = os.path.join(d, "log")
        with open(os.path.join(b, "apt-get"), "w") as f:
            f.write(f'#!/bin/sh\necho "apt-get $*" >> {log}\n')
        with open(os.path.join(b, "dpkg"), "w") as f:
            f.write(f'#!/bin/sh\nexit {0 if insiders else 1}\n')
        for n in ("apt-get", "dpkg"):
            os.chmod(os.path.join(b, n), 0o755)
        return b, log

    def run_sh(self, sh, bindir):
        return subprocess.run(["sh", "-c", sh], capture_output=True, text=True, env=dict(os.environ, PATH=bindir + ":" + os.environ["PATH"]))

    def test_vscode_repository_and_key_go_with_the_program(self):
        with tempfile.TemporaryDirectory() as d:
            b, log = self.fake_bin(d)
            src = os.path.join(d, "sources.list.d")
            os.makedirs(src)
            key, lst = os.path.join(d, "microsoft.gpg"), os.path.join(src, "vscode.sources")
            for f in (key, lst):
                open(f, "w").close()
            sh = self.ex.vscode_remove_steps("apt-get", sources_dir=src, keyring=key, listfile=lst)[0]["sh"]
            r = self.run_sh(sh, b)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertFalse(os.path.exists(lst))
            self.assertFalse(os.path.exists(key))
            self.assertIn("apt-get purge -y code", open(log).read())

    def test_vscode_key_stays_when_another_source_uses_it(self):
        with tempfile.TemporaryDirectory() as d:
            b, log = self.fake_bin(d)
            src = os.path.join(d, "sources.list.d")
            os.makedirs(src)
            key, lst = os.path.join(d, "microsoft.gpg"), os.path.join(src, "vscode.sources")
            open(key, "w").close()
            open(lst, "w").close()
            with open(os.path.join(src, "edge.sources"), "w") as f:
                f.write("Signed-By: /usr/share/keyrings/microsoft.gpg\n")
            self.run_sh(self.ex.vscode_remove_steps("apt-get", sources_dir=src, keyring=key, listfile=lst)[0]["sh"], b)
            self.assertFalse(os.path.exists(lst))
            self.assertTrue(os.path.exists(key))

    def test_vscode_repository_stays_when_insiders_is_installed(self):
        with tempfile.TemporaryDirectory() as d:
            b, log = self.fake_bin(d, insiders=True)
            src = os.path.join(d, "s")
            os.makedirs(src)
            key, lst = os.path.join(d, "microsoft.gpg"), os.path.join(src, "vscode.sources")
            open(key, "w").close()
            open(lst, "w").close()
            self.run_sh(self.ex.vscode_remove_steps("apt-get", sources_dir=src, keyring=key, listfile=lst)[0]["sh"], b)
            self.assertTrue(os.path.exists(lst) and os.path.exists(key))

    def test_claude_files_are_removed(self):
        with tempfile.TemporaryDirectory() as d:
            b, log = self.fake_bin(d)
            key, lst = os.path.join(d, "k.asc"), os.path.join(d, "c.list")
            open(key, "w").close()
            open(lst, "w").close()
            self.run_sh(self.ex.claude_remove_steps("apt-get", keyring=key, listfile=lst)[0]["sh"], b)
            self.assertFalse(os.path.exists(key) or os.path.exists(lst))
            self.assertIn("apt-get purge -y claude-desktop", open(log).read())

    def test_every_removal_on_apt_is_a_purge_and_others_stay_possible(self):
        for sh in (self.ex.etcher_remove_steps("apt-get")[0]["sh"], self.ex.brave_remove_steps("apt-get")[0]["sh"],
                   self.ex.apt_remove_steps("x", "apt-get")[0]["sh"], self.ex.package_steps("k3b", "apt-get", remove=True)[0]["sh"]):
            self.assertIn("apt-get purge -y", sh)
            self.assertNotIn("apt-get remove", sh)
        self.assertEqual(self.ex.vscode_remove_steps("dnf"), [])
        self.assertIn("dnf remove", self.ex.etcher_remove_steps("dnf")[0]["sh"])


class PersonalData(unittest.TestCase):
    ex = Installer.m.extras

    def home(self, d):
        h = os.path.join(d, "home")
        for p in (".config/Code/User", ".vscode/extensions", ".config/discord", ".config/keepme"):
            os.makedirs(os.path.join(h, p))
        for p in (".config/Code/User/settings.json", ".config/discord/x", ".config/keepme/y"):
            with open(os.path.join(h, p), "w") as f:
                f.write("data")
        return h

    def test_only_existing_data_of_the_selected_programs_is_listed(self):
        with tempfile.TemporaryDirectory() as d:
            h = self.home(d)
            found = self.ex.data_paths(["vscode", "winboat"], home=h)
            names = sorted(os.path.relpath(p, os.path.realpath(h)) for p, _n in found)
            self.assertEqual(names, [".config/Code", ".vscode"])          # discord not selected, winboat has nothing
            self.assertEqual(dict(found)[os.path.join(os.path.realpath(h), ".config/Code")], 4)

    def test_remove_deletes_only_what_it_was_given(self):
        with tempfile.TemporaryDirectory() as d:
            h = self.home(d)
            paths = [p for p, _n in self.ex.data_paths(["vscode", "discord"], home=h)]
            done, failed = self.ex.remove_data(paths, home=h)
            self.assertEqual((len(done), failed), (3, []))
            self.assertFalse(os.path.exists(os.path.join(h, ".config/Code")))
            self.assertFalse(os.path.exists(os.path.join(h, ".config/discord")))
            self.assertTrue(os.path.exists(os.path.join(h, ".config/keepme/y")))

    def test_it_refuses_the_home_folder_and_anything_outside_it(self):
        with tempfile.TemporaryDirectory() as d:
            h = self.home(d)
            outside = os.path.join(d, "outside")
            os.makedirs(outside)
            done, failed = self.ex.remove_data([h, outside, "/etc", os.path.join(h, ".config")], home=h)
            self.assertTrue(os.path.isdir(h) and os.path.isdir(outside) and os.path.isdir("/etc"))
            self.assertEqual(len(failed), 3)                              # home itself, outside, /etc
            self.assertEqual(done, [os.path.join(h, ".config")])        # a real folder inside home is allowed

    def test_a_symlink_is_removed_but_never_followed(self):
        with tempfile.TemporaryDirectory() as d:
            h = self.home(d)
            target = os.path.join(d, "precious")
            os.makedirs(target)
            with open(os.path.join(target, "f"), "w") as f:
                f.write("x")
            link = os.path.join(h, ".config", "discord_link")
            os.symlink(target, link)
            done, failed = self.ex.remove_data([link], home=h)
            self.assertEqual((done, failed), ([link], []))
            self.assertTrue(os.path.exists(os.path.join(target, "f")))

    def test_every_program_with_data_is_known_to_the_window(self):
        ids = {x["id"] for x in Installer.m.EXTRAS}
        self.assertEqual(set(self.ex.DATA_DIRS), ids)
        for paths in self.ex.DATA_DIRS.values():
            for p in paths:
                self.assertTrue(p.startswith("~/") and ".." not in p)


class WhatInstallsHere(unittest.TestCase):
    """route(): which programs this system can get, and how (own recipe / Flathub / AUR / not at all)."""
    ex = Installer.m.extras
    prog = {p["id"]: p for p in ex.PROGRAMS}

    def how(self, app, pm, arch="x86_64"):
        return self.ex.route(self.prog[app], pm, arch)

    def test_debian_family_gets_everything_its_own_way(self):
        for app in self.prog:
            self.assertEqual(self.how(app, "apt-get")[0], "native", app)

    def test_arch_and_manjaro_use_aur_where_flathub_and_the_publisher_have_nothing(self):
        self.assertEqual(self.how("tabby", "pacman")[0], "aur")
        self.assertEqual(self.how("winboat", "pacman")[0], "aur")
        self.assertEqual(self.how("etcher", "pacman")[0], "aur")
        self.assertEqual(self.how("discord", "pacman")[0], "flatpak")           # Flathub first: no build, sandboxed, no password
        self.assertEqual(self.how("rustdesk", "pacman")[0], "flatpak")
        self.assertEqual(self.how("brave", "pacman")[0], "native")
        self.assertEqual(self.how("unrar", "pacman")[0], "native")
        self.assertEqual(self.how("codex", "pacman")[0], "native")

    def test_rpm_distributions(self):
        self.assertEqual(self.how("etcher", "dnf")[0], "native")                # the publisher's .rpm
        self.assertEqual(self.how("vscode", "dnf")[0], "flatpak")
        self.assertEqual(self.how("tabby", "dnf"), ("none", "pm"))              # no AUR on Fedora, no .rpm from the project
        self.assertEqual(self.how("electerm", "dnf")[0], "native")              # but electerm publishes an .rpm
        self.assertEqual(self.how("electerm", "zypper")[0], "native")
        self.assertEqual(self.how("electerm", "dnf", "i686"), ("none", "cpu"))
        self.assertEqual(self.how("claude", "zypper"), ("none", "pm"))

    def test_an_unsupported_processor_says_so(self):
        self.assertEqual(self.how("flutter", "apt-get", "aarch64"), ("none", "cpu"))
        self.assertEqual(self.how("winboat", "apt-get", "aarch64"), ("none", "cpu"))
        self.assertEqual(self.how("tabby", "pacman", "aarch64"), ("none", "pm"))   # AUR binaries are built for x86-64 here

    def test_no_package_for_the_system_is_reported_as_such(self):
        self.assertEqual(self.how("unrar", "apk"), ("none", "pm"))

    def test_the_table_agrees_with_the_recipes(self):
        """NATIVE is what the window promises; the recipes that can be asked offline must say the same."""
        pms = ("apt-get", "dnf", "yum", "pacman", "zypper", "apk", "")
        cpus = ("x86_64", "amd64", "aarch64", "arm64", "armv7l", "riscv64")
        recipes = {"claude": lambda pm, a: self.ex.claude_steps(pm, a)[0], "vscode": lambda pm, a: self.ex.vscode_steps(pm, a)[0],
                   "dart": lambda pm, a: self.ex.dart_steps(pm, a)[0], "discord": lambda pm, a: self.ex.discord_steps(pm, a)[0],
                   "virtualbox": lambda pm, a: self.ex.virtualbox_steps(pm, a)[0]}
        for app, steps in recipes.items():
            for pm in pms:
                for cpu in cpus:
                    self.assertEqual(bool(steps(pm, cpu)), self.ex.native_route(self.prog[app], pm, cpu), (app, pm, cpu))
        release = {"version": "9.9.9", "tag": "v9.9.9", "assets": {"balena-etcher_9.9.9_amd64.deb": {"sha256": "a" * 64},
                                                                 "balena-etcher-9.9.9-1.x86_64.rpm": {"sha256": "b" * 64}}}
        for pm in pms:
            for cpu in cpus:
                self.assertEqual(bool(self.ex.etcher_asset(release, pm, cpu)), self.ex.native_route(self.prog["etcher"], pm, cpu), (pm, cpu))

    def test_os_release_and_the_summary(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "os-release")
            with open(path, "w") as f:
                f.write('NAME="Manjaro Linux"\nPRETTY_NAME="Manjaro Linux"\nID=manjaro\nID_LIKE=arch\n')
            osr = self.ex.os_release(path)
        self.assertEqual(osr["ID"], "manjaro")
        self.assertTrue(self.ex.is_arch_family(osr))
        self.assertFalse(self.ex.is_arch_family({"ID": "ubuntu", "ID_LIKE": "debian"}))
        self.assertEqual(self.ex.system_summary("pacman", "x86_64", osr), "Manjaro Linux - pacman, x86_64")
        self.assertEqual(self.ex.os_release("/nonexistent"), {})


class AurRoute(unittest.TestCase):
    ex = Installer.m.extras

    def archive(self, entries):
        import io
        import tarfile
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w:gz") as tar:
            for name, data in entries:
                if data is None:
                    info = tarfile.TarInfo(name)
                    info.type = tarfile.DIRTYPE
                    tar.addfile(info)
                elif isinstance(data, tuple):                    # ("link", target)
                    info = tarfile.TarInfo(name)
                    info.type = tarfile.SYMTYPE
                    info.linkname = data[1]
                    tar.addfile(info)
                else:
                    info = tarfile.TarInfo(name)
                    info.size = len(data)
                    tar.addfile(info, io.BytesIO(data))
        return buf.getvalue()

    def test_extract_keeps_plain_files_inside_the_folder(self):
        data = self.archive([("pkg", None), ("pkg/PKGBUILD", b"pkgname=pkg\n"), ("pkg/pkg.install", b"post_install() { :; }\n")])
        with tempfile.TemporaryDirectory() as d:
            folder = self.ex.aur_extract(data, os.path.join(d, "aur"), "pkg")
            self.assertEqual(sorted(os.listdir(folder)), ["PKGBUILD", "pkg.install"])
            self.assertEqual(oct(os.stat(os.path.join(folder, "PKGBUILD")).st_mode & 0o777), "0o644")

    def test_extract_refuses_links_escapes_and_foreign_names(self):
        bad = [[("pkg/PKGBUILD", b"x"), ("pkg/evil", ("link", "/etc/passwd"))],
               [("pkg/../../escape", b"x")], [("/abs/PKGBUILD", b"x")], [("other/PKGBUILD", b"x")]]
        for entries in bad:
            with tempfile.TemporaryDirectory() as d:
                with self.assertRaises(ValueError, msg=entries):
                    self.ex.aur_extract(self.archive(entries), os.path.join(d, "aur"), "pkg")
                self.assertFalse(os.path.exists(os.path.join(d, "escape")))

    def test_fetch_shows_what_will_be_built_and_checks_the_answer(self):
        data = self.archive([("tabby-bin", None), ("tabby-bin/PKGBUILD", b"pkgname=tabby-bin\n"), ("tabby-bin/.SRCINFO", b"x")])
        meta = {"results": [{"Name": "tabby-bin", "Version": "1-1", "Maintainer": "someone", "NumVotes": 26, "OutOfDate": None}]}

        class Resp:
            def __init__(self, body):
                self.body = body

            def read(self, n=-1):
                return self.body if n < 0 else self.body[:n]

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False
        with tempfile.TemporaryDirectory() as d:
            got = self.ex.aur_fetch("tabby-bin", cache_dir=d, opener=lambda req, timeout=0: Resp(
                json.dumps(meta).encode() if "/rpc/" in req.full_url else data))
            self.assertEqual(list(got["files"]), ["PKGBUILD"])             # .SRCINFO is not shown, PKGBUILD and *.install are
            self.assertEqual(got["meta"]["Maintainer"], "someone")
            self.assertEqual(len(got["sha256"]), 64)
            with self.assertRaises(ValueError):                           # the AUR does not know the name
                self.ex.aur_fetch("tabby-bin", cache_dir=d, opener=lambda req, timeout=0: Resp(b'{"results": []}'))
            with self.assertRaises(ValueError):                           # not a package name
                self.ex.aur_fetch("../x", cache_dir=d)

    def test_steps_build_as_the_user_and_install_as_the_administrator(self):
        steps = self.ex.aur_steps("tabby-bin", "/home/u/.cache/linux-scripts/downloads/aur/tabby-bin")
        self.assertEqual([s["root"] for s in steps], [True, False, True, False])
        self.assertIn("pacman -S --needed --noconfirm base-devel", steps[0]["sh"])
        self.assertIn("PACMAN_AUTH=(pkexec)", steps[1]["sh"])
        self.assertIn("makepkg", steps[1]["sh"])
        self.assertIn("pacman -U --noconfirm", steps[2]["sh"])
        self.assertNotIn("-debug-", steps[2]["sh"].split("case")[0])
        self.assertIn("rm -rf", steps[3]["sh"])
        for st in steps:
            self.assertEqual(subprocess.run(["sh", "-n", "-c", st["sh"]], capture_output=True).returncode, 0)
        self.assertEqual(self.ex.aur_remove_steps("tabby-bin")[0]["sh"], "set -u\npacman -R --noconfirm tabby-bin\n")

    def test_installed_version(self):
        ok = types.SimpleNamespace(returncode=0, stdout="tabby-bin 1.0.238-1\n")
        self.assertEqual(self.ex.aur_installed("tabby-bin", run=lambda *a, **k: ok, which=lambda c: "/usr/bin/pacman"), "1.0.238-1")
        self.assertIsNone(self.ex.aur_installed("tabby-bin", run=lambda *a, **k: types.SimpleNamespace(returncode=1, stdout=""),
                                                which=lambda c: "/usr/bin/pacman"))
        self.assertIsNone(self.ex.aur_installed("tabby-bin", which=lambda c: None))

    def test_programs_json_validates_aur_names(self):
        for p in self.ex.PROGRAMS:
            if p.get("aur"):
                self.assertRegex(p["aur"], r"^[a-z0-9][a-z0-9@._+-]*$")
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "p.json")
            with open(self.ex.PROGRAMS_FILE) as f:
                data = json.load(f)
            data["programs"][0]["aur"] = "bad name; rm -rf"
            with open(path, "w") as f:
                json.dump(data, f)
            with self.assertRaises(ValueError):
                self.ex.load_programs(path)


class FlutterLinuxTools(unittest.TestCase):
    """The optional Linux desktop toolchain of Flutter: only what is missing, and removal takes back only that."""
    ex = Installer.m.extras

    def run_case(self, pm, installed, marker_before=None):
        """Run the two steps with fake dpkg/rpm/pacman/apt-get/dnf/... in a temp dir; -> (log of package commands, marker text)."""
        with tempfile.TemporaryDirectory() as d:
            bin_dir = os.path.join(d, "bin")
            os.makedirs(bin_dir)
            log = os.path.join(d, "log")
            have = os.path.join(d, "have")
            with open(have, "w") as f:
                f.write("\n".join(installed) + "\n")
            for cmd in ("dpkg", "rpm", "pacman", "apt-get", "dnf", "zypper"):
                with open(os.path.join(bin_dir, cmd), "w") as f:       # -s/-q/-Q <pkg>: is it in 'have'?  anything else: log it
                    f.write(f'#!/bin/sh\ncase "$1" in -s|-q|-Q) grep -qx "$2" {have}; exit $?;; esac\necho "{cmd} $*" >> {log}\n')
                os.chmod(os.path.join(bin_dir, cmd), 0o755)
            mark = os.path.join(d, "home", "flutter-linux.packages")
            if marker_before is not None:
                os.makedirs(os.path.dirname(mark))
                with open(mark, "w") as f:
                    f.write(marker_before)
            env = dict(os.environ, PATH=bin_dir + ":" + os.environ["PATH"])
            steps, info = self.ex.flutter_linux_steps(pm, marker=mark)
            for st in steps:
                r = subprocess.run(["sh", "-c", st["sh"]], capture_output=True, text=True, env=env)
                self.assertEqual(r.returncode, 0, r.stderr)
            installed_cmds = open(log).read() if os.path.exists(log) else ""
            marker = open(mark).read()
            for st in self.ex.flutter_linux_remove_steps(pm, marker=mark):
                r = subprocess.run(["sh", "-c", st["sh"]], capture_output=True, text=True, env=env)
                self.assertEqual(r.returncode, 0, r.stderr)
            removed = open(log).read()[len(installed_cmds):] if os.path.exists(log) else ""
            return installed_cmds, marker, removed, os.path.exists(mark)

    def test_only_the_missing_packages_are_installed_and_only_those_removed_again(self):
        names = self.ex.FLUTTER_LINUX["apt-get"]
        have = ["cmake", "pkg-config", "git"]
        inst, marker, removed, left = self.run_case("apt-get", have)
        wanted = [n for n in names if n not in have]
        self.assertEqual(inst.split(), ["apt-get", "install", "-y"] + wanted)
        self.assertEqual(marker.split(), wanted)
        self.assertEqual(removed.split(), ["apt-get", "purge", "-y"] + wanted)       # cmake and pkg-config stay
        self.assertFalse(left)

    def test_everything_already_there_installs_and_removes_nothing(self):
        for pm, names in self.ex.FLUTTER_LINUX.items():
            inst, marker, removed, left = self.run_case(pm, names)
            self.assertEqual((inst, marker, removed, left), ("", "", "", False), pm)

    def test_a_second_run_keeps_the_record_of_what_this_installer_added(self):
        inst, marker, removed, _ = self.run_case("pacman", ["clang", "cmake", "ninja", "pkgconf", "gtk3", "xz"], marker_before="clang\nninja\n")
        self.assertEqual(inst, "")                                   # all there now, but the earlier record stays
        self.assertEqual(marker.split(), ["clang", "ninja"])
        self.assertEqual(removed.split(), ["pacman", "-R", "--noconfirm", "clang", "ninja"])

    def test_the_marker_can_never_make_root_touch_a_package_of_ours_only(self):
        inst, marker, removed, _ = self.run_case("dnf", [], marker_before="bash\nsystemd\nclang\n")
        self.assertNotIn("bash", inst.split())
        self.assertNotIn("systemd", removed.split())
        self.assertIn("clang", inst.split())

    def test_steps_are_one_user_step_then_one_administrator_step(self):
        for pm in self.ex.FLUTTER_LINUX:
            steps, info = self.ex.flutter_linux_steps(pm)
            self.assertEqual([s["root"] for s in steps], [False, True])
            self.assertEqual(info["packages"], self.ex.FLUTTER_LINUX[pm])
            for st in steps + self.ex.flutter_linux_remove_steps(pm):
                self.assertEqual(subprocess.run(["sh", "-n", "-c", st["sh"]], capture_output=True).returncode, 0)
        self.assertEqual(self.ex.flutter_linux_steps("apk")[0], [])
        self.assertEqual(self.ex.flutter_linux_remove_steps("apk"), [])

    def test_ready_means_the_tools_and_the_gtk_headers(self):
        ok = types.SimpleNamespace(returncode=0)
        self.assertTrue(self.ex.flutter_linux_ready(which=lambda c: "/x", run=lambda *a, **k: ok))
        self.assertFalse(self.ex.flutter_linux_ready(which=lambda c: None if c == "ninja" else "/x", run=lambda *a, **k: ok))
        self.assertFalse(self.ex.flutter_linux_ready(which=lambda c: "/x", run=lambda *a, **k: types.SimpleNamespace(returncode=1)))

    def test_it_sits_directly_under_flutter_in_the_list(self):
        ids = [p["id"] for p in self.ex.PROGRAMS]
        self.assertEqual(ids[ids.index("flutter") + 1], "flutter-linux")


class FlatpakRoute(unittest.TestCase):
    ex = Installer.m.extras
    App = Installer.m.App

    def test_install_steps(self):
        steps, info = self.ex.flatpak_steps("discord", "dnf", False)
        self.assertEqual([x["root"] for x in steps], [True, False])
        self.assertIn("dnf install -y flatpak", steps[0]["sh"])
        self.assertIn("flatpak remote-add --user --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo", steps[1]["sh"])
        self.assertIn("flatpak install -y --user flathub com.discordapp.Discord", steps[1]["sh"])
        self.assertTrue(info["needs_flatpak"])
        steps, info = self.ex.flatpak_steps("vscode", "pacman", True)
        self.assertEqual([x["root"] for x in steps], [False])               # no administrator password at all
        for st in steps:
            self.assertEqual(subprocess.run(["sh", "-n", "-c", st["sh"]], capture_output=True).returncode, 0)

    def test_no_flathub_entry_or_no_way_to_get_flatpak_means_the_manual_page(self):
        self.assertEqual(self.ex.flatpak_steps("winboat", "dnf", True)[0], [])
        self.assertEqual(self.ex.flatpak_steps("discord", "unknown-pm", False)[0], [])
        self.assertEqual(self.ex.flatpak_steps("discord", "unknown-pm", False)[1]["manual"], self.ex.FLATPAK_SETUP)

    def test_remove_steps_follow_the_scope(self):
        steps, _ = self.ex.flatpak_steps("rustdesk", "dnf", True, remove_scopes={"user"})
        self.assertEqual([x["root"] for x in steps], [False])
        steps, _ = self.ex.flatpak_steps("rustdesk", "dnf", True, remove_scopes={"user", "system"})
        self.assertEqual([x["root"] for x in steps], [False, True])

    def test_scopes_come_from_flatpak_info(self):
        def run(cmd, **k):
            return types.SimpleNamespace(returncode=0 if "--user" in cmd else 1)
        self.assertEqual(self.ex.flatpak_scopes("discord", run=run, which=lambda c: "/x"), {"user"})
        self.assertEqual(self.ex.flatpak_scopes("discord", run=run, which=lambda c: None), set())
        self.assertEqual(self.ex.flatpak_scopes("winboat", run=run, which=lambda c: "/x"), set())

    def test_every_flatpak_program_is_known_and_has_its_data_folder_listed(self):
        ids = {x["id"] for x in Installer.m.EXTRAS}
        self.assertTrue(set(self.ex.FLATPAK_IDS) <= ids)
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, ".var/app/com.discordapp.Discord/config"))
            found = [os.path.relpath(p, os.path.realpath(d)) for p, _n in self.ex.data_paths(["discord"], home=d)]
            self.assertEqual(found, [".var/app/com.discordapp.Discord"])

    def fake_app(self, native, scopes, pm, asked=True):
        app = types.SimpleNamespace()
        app.ex_native_state = lambda i: "yes" if native else None
        app.steps_to_jobs = lambda steps: [["job"] for _ in steps]
        m = Installer.m
        return app, mock.patch.multiple(m, detect_pm=lambda: pm, messagebox=mock.Mock(askyesno=lambda *a, **k: asked, showinfo=mock.Mock()),
                                        t=lambda k, **kw: k), mock.patch.object(self.ex, "flatpak_scopes", lambda i: scopes)

    def test_routing(self):
        with mock.patch("platform.machine", return_value="x86_64"):
            app, p1, p2 = self.fake_app(False, set(), "apt-get")
            with p1, p2:
                self.assertEqual(self.App.flatpak_jobs(app, "install", "discord"), (False, []))        # apt: the normal route
            app, p1, p2 = self.fake_app(False, set(), "dnf")
            with p1, p2, mock.patch("shutil.which", return_value="/usr/bin/flatpak"):
                handled, jobs = self.App.flatpak_jobs(app, "install", "discord")
                self.assertTrue(handled)
                self.assertEqual(len(jobs), 1)
            app, p1, p2 = self.fake_app(False, set(), "dnf", asked=False)
            with p1, p2, mock.patch("shutil.which", return_value="/usr/bin/flatpak"):
                self.assertEqual(self.App.flatpak_jobs(app, "install", "discord"), (True, None))       # declined
            app, p1, p2 = self.fake_app(False, {"user"}, "dnf")
            with p1, p2:
                self.assertEqual(self.App.flatpak_jobs(app, "uninstall", "discord")[0], True)           # flatpak only: that is all
            app, p1, p2 = self.fake_app(True, {"user"}, "apt-get")
            with p1, p2:
                handled, jobs = self.App.flatpak_jobs(app, "uninstall", "discord")
                self.assertEqual((handled, len(jobs)), (False, 1))                                      # both: flatpak + the normal route
            app, p1, p2 = self.fake_app(True, set(), "apt-get")
            with p1, p2:
                self.assertEqual(self.App.flatpak_jobs(app, "uninstall", "discord"), (False, []))
            with p1, p2:
                self.assertEqual(self.App.flatpak_jobs(app, "install", "claude"), (False, []))          # no flatpak for it


class RunControl(unittest.TestCase):
    m = Installer.m

    def test_curl_progress_lines_become_percentages(self):
        f = self.m.progress_percent
        self.assertEqual(f("######                                                     10.5%\n"), 10.5)
        self.assertEqual(f("#################################################### 100.0%"), 100.0)
        self.assertIsNone(f("SHA-256 verified: 5ea2"))
        self.assertIsNone(f("Reading package lists... 100%"))            # not curl's bar (no '#')
        self.assertIsNone(f(""))

    def test_cancel_stops_a_user_command_and_the_next_steps(self):
        import threading
        import time as _t
        ctl = {"cancel": False}
        lines = []
        threading.Timer(0.6, lambda: (ctl.update(cancel=True), self.m.stop_process(ctl["proc"]))).start()
        t0 = _t.time()
        rc = self.m.run_jobs([["sh", "-c", "echo start; sleep 30"], ["sh", "-c", "echo SHOULD-NOT-RUN"]], lines.append, ctl)
        self.assertLess(_t.time() - t0, 10)
        self.assertEqual(rc, 130)
        self.assertIn("start\n", lines)
        self.assertNotIn("SHOULD-NOT-RUN\n", lines)

    def test_cancel_between_steps(self):
        ctl = {"cancel": True}
        lines = []
        self.assertEqual(self.m.run_jobs([["sh", "-c", "echo no"]], lines.append, ctl), 130)
        self.assertEqual(lines, [])

    def test_an_elevated_command_is_not_killed(self):
        ctl = {"cancel": True}
        lines = []
        with mock.patch.object(self.m, "ROOT", "/"):
            self.m.run_command(["sh", "-c", "echo done"], lines.append, dict(ctl, elevated=False))
        self.assertEqual(lines, ["done\n"])
        # a command named pkexec / sudo sets ctl["elevated"], so the cancel flag never terminates it
        fake = os.path.join(tempfile.mkdtemp(), "sudo")
        with open(fake, "w") as f:
            f.write("#!/bin/sh\nsleep 1\necho finished\n")
        os.chmod(fake, 0o755)
        ctl2 = {"cancel": True}
        lines2 = []
        rc2 = self.m.run_command([fake], lines2.append, ctl2)
        self.assertEqual((rc2, lines2), (0, ["finished\n"]))


class AutoApply(unittest.TestCase):
    f = staticmethod(Installer.m.should_auto_apply)

    def test_it_is_opt_in_and_only_for_clear_cases(self):
        git = {"mode": "git", "behind": 2, "local": {"dirty": []}}
        self.assertFalse(self.f(git, {}))                                       # off by default
        self.assertTrue(self.f(git, {"auto_apply_update": True}))
        self.assertFalse(self.f(dict(git, local={"dirty": ["install.sh"]}), {"auto_apply_update": True}))   # local changes
        self.assertFalse(self.f(dict(git, ahead=1), {"auto_apply_update": True}))                           # local commits
        self.assertFalse(self.f(dict(git, behind=0), {"auto_apply_update": True}))
        self.assertTrue(self.f({"mode": "archive", "behind": 3, "local": {}}, {"auto_apply_update": True}))
        self.assertFalse(self.f({"mode": "archive", "behind": None, "local": {}}, {"auto_apply_update": True}))  # unknown: show list first
        self.assertFalse(self.f({"mode": "adopt", "behind": None, "local": {}}, {"auto_apply_update": True}))
        self.assertFalse(self.f(None, {"auto_apply_update": True}))


class InstallerLog(unittest.TestCase):
    m = Installer.m

    def test_lines_are_appended_old_files_are_pruned(self):
        with tempfile.TemporaryDirectory() as d:
            for i in range(14):
                with open(os.path.join(d, f"installer-202601{i + 10:02d}.log"), "w") as f:
                    f.write("old\n")
            path = os.path.join(d, "installer-20260201.log")
            self.assertTrue(self.m.log_line("first", path))
            self.assertTrue(self.m.log_line("second\n", path))
            text = self.m.read_log(path)
            self.assertIn("first\n", text)
            self.assertTrue(text.splitlines()[1].endswith(" second"))
            self.assertEqual(len([x for x in os.listdir(d) if x.endswith(".log")]), self.m.LOG_KEEP)
            self.assertTrue(os.path.exists(path))                            # the newest survives

    def test_it_never_raises(self):
        self.assertFalse(self.m.log_line("x", "/proc/nope/installer-1.log"))
        self.assertEqual(self.m.read_log("/nonexistent/installer.log"), "")

    def test_read_log_returns_only_the_tail(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "installer-x.log")
            with open(path, "w") as f:
                f.write("".join(f"line{i}\n" for i in range(1000)))
            tail = self.m.read_log(path, max_lines=5)
            self.assertEqual(tail.splitlines(), [f"line{i}" for i in range(995, 1000)])

    def test_log_dir_honours_xdg_cache(self):
        with mock.patch.dict(os.environ, {"XDG_CACHE_HOME": "/x/cache"}):
            self.assertEqual(self.m.log_dir(), "/x/cache/linux-scripts/logs")


class ProgramsRegistry(unittest.TestCase):
    ex = Installer.m.extras

    def base(self):
        with open(self.ex.PROGRAMS_FILE, encoding="utf-8") as f:
            return json.load(f)

    def load(self, data):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "programs.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f)
            return self.ex.load_programs(path)

    def test_the_shipped_file_is_valid_and_drives_everything(self):
        progs = self.ex.PROGRAMS
        self.assertGreaterEqual(len(progs), 12)
        self.assertEqual([x["id"] for x in Installer.m.EXTRAS], [p["id"] for p in progs])
        self.assertEqual(set(self.ex.GITHUB_APPS), {p["id"] for p in progs if p["kind"] == "github"})
        self.assertEqual(set(Installer.m.GROUP_TEXT), set(self.base()["groups"]))

    def test_every_program_has_a_shortcut_entry_so_the_two_lists_cannot_drift(self):
        sc = {x["id"] for x in load("shortcuts/shortcuts-gui.py").TOOLS}
        for p in (p for p in self.ex.PROGRAMS if not p.get("cli")):           # command-line tools have no menu entry
            sid = p.get("shortcut", p["id"])   # the shortcuts tool names a few programs differently
            self.assertIn(sid, sc, p["id"])

    def test_adding_a_program_is_one_entry(self):
        data = self.base()
        data["programs"].append({"id": "newapp", "group": "more", "kind": "github", "display": "NewApp", "repo": "o/r",
                                 "package": "newapp", "cmd": "newapp", "asset": {"x86": "newapp-{v}.deb"},
                                 "name": {"en": "NewApp", "ka": "NewApp"}, "info": {"en": "x", "ka": "y"}, "data": ["~/.config/newapp"]})
        loaded = self.load(data)
        self.assertEqual(loaded["programs"][-1]["id"], "newapp")

    def test_mistakes_are_named(self):
        for mutate, needle in (
                (lambda d: d["programs"].append(dict(d["programs"][0])), "appears twice"),
                (lambda d: d["programs"][0].update(kind="nonsense"), "kind must be"),
                (lambda d: d["programs"][0].update(group="nope"), "group must be"),
                (lambda d: d["programs"][0]["name"].pop("ka"), "both en and ka"),
                (lambda d: next(p for p in d["programs"] if p["kind"] == "github").pop("repo"), "needs 'repo'"),
                (lambda d: d["programs"][0].update(data=["/etc"]), "data paths"),
                (lambda d: d["programs"][0].update(data=["~/../etc"]), "data paths")):
            data = self.base()
            mutate(data)
            with self.assertRaises(ValueError) as cm:
                self.load(data)
            self.assertIn(needle, str(cm.exception))


class InstallShSafety(unittest.TestCase):
    """install.sh: previews change nothing, files of other programs are never overwritten or removed, the record of what was installed."""
    SH = os.path.join(ROOT, "install.sh")

    def sh(self, prefix, *args):
        env = dict(os.environ, PATH=os.environ["PATH"])
        return subprocess.run(["bash", self.SH, "--prefix", prefix, *args], capture_output=True, text=True, env=env, timeout=120)

    @staticmethod
    def files(prefix):
        return sorted(os.path.relpath(os.path.join(dp, f), prefix) for dp, _d, fs in os.walk(prefix) for f in fs
                      if f != "mimeinfo.cache")           # update-desktop-database writes this one where it exists

    def test_dry_run_prints_and_changes_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            r = self.sh(d, "--dry-run", "usb-eject", "wifi-hotspot")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("[dry-run] install -D -m 755", r.stdout)
            self.assertIn("Preview only", r.stdout)
            self.assertNotIn("\ninstalled ", r.stdout)
            self.assertEqual(self.files(d), [])
            self.assertEqual(self.sh(d, "usb-eject").returncode, 0)
            before = self.files(d)
            r = self.sh(d, "--dry-run", "--uninstall", "usb-eject")
            self.assertIn("[dry-run] rm -f", r.stdout)
            self.assertIn("Preview only", r.stdout)
            self.assertEqual(self.files(d), before)                          # still all there

    def test_the_manifest_records_what_was_installed_and_uninstall_empties_it(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(self.sh(d, "all").returncode, 0)
            with open(os.path.join(d, "share", "linux-scripts", "install-manifest")) as f:
                rec = dict(line.rstrip("\n").split("\t") for line in f)
            self.assertIn(os.path.join(d, "bin", "hotspot"), rec)
            self.assertEqual(len(rec[os.path.join(d, "bin", "hotspot")]), 64)         # a SHA-256
            self.assertEqual(self.sh(d, "--uninstall", "all").returncode, 0)
            self.assertEqual(self.files(d), [])                                       # nothing left, not even the record

    def test_a_command_of_another_program_is_not_overwritten_and_nothing_is_installed(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "bin"))
            other = os.path.join(d, "bin", "hotspot")
            with open(other, "w") as f:
                f.write("#!/bin/sh\necho somebody else's hotspot\n")
            r = self.sh(d, "wifi-hotspot", "usb-eject")
            self.assertEqual(r.returncode, 1)
            self.assertIn("refusing to overwrite", r.stdout)
            self.assertIn("Nothing was installed", r.stdout)
            self.assertEqual(self.files(d), ["bin/hotspot"])                          # not even usb-eject was installed
            self.assertEqual(self.sh(d, "--force", "wifi-hotspot").returncode, 0)     # but the user may insist
            self.assertIn("Wi-Fi Hotspot", open(other).read())

    def test_uninstall_keeps_a_file_that_replaced_ours_and_files_it_never_installed(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(self.sh(d, "wifi-hotspot").returncode, 0)
            hot = os.path.join(d, "bin", "hotspot")
            os.remove(hot)
            with open(hot, "w") as f:
                f.write("#!/bin/sh\necho another program took this name\n")
            with open(os.path.join(d, "bin", "mine"), "w") as f:
                f.write("x")
            r = self.sh(d, "--uninstall", "wifi-hotspot")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("kept", r.stdout)
            self.assertTrue(os.path.exists(hot))
            self.assertTrue(os.path.exists(os.path.join(d, "bin", "mine")))
            self.assertFalse(os.path.exists(os.path.join(d, "bin", "hotspot-gui")))      # ours: gone
            self.assertEqual(self.sh(d, "--force", "--uninstall", "wifi-hotspot").returncode, 0)
            self.assertFalse(os.path.exists(hot))

    def test_upgrading_over_an_older_install_without_a_manifest_still_works(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(self.sh(d, "usb-eject").returncode, 0)
            os.remove(os.path.join(d, "share", "linux-scripts", "install-manifest"))       # as an installation of an older version
            gui = os.path.join(d, "bin", "usb-eject-gui")
            with open(gui, "a") as f:
                f.write("# an older version, still importing lscommon\n")
            self.assertEqual(self.sh(d, "usb-eject").returncode, 0)
            self.assertEqual(self.sh(d, "--uninstall", "usb-eject").returncode, 0)
            self.assertEqual(self.files(d), [])

    def test_a_prefix_with_sed_special_characters_gives_a_correct_menu_entry(self):
        with tempfile.TemporaryDirectory() as d:
            prefix = os.path.join(d, "a#b&c\\d")
            self.assertEqual(self.sh(prefix, "usb-eject").returncode, 0)
            with open(os.path.join(prefix, "share", "applications", "usb-eject-gui.desktop")) as f:
                self.assertIn("Exec=" + os.path.join(prefix, "bin") + "/usb-eject-gui", f.read().splitlines())

    def test_bad_arguments_are_said_plainly(self):
        r = subprocess.run(["bash", self.SH, "--prefix"], capture_output=True, text=True)
        self.assertEqual((r.returncode, "needs a directory" in r.stdout), (1, True))
        r = subprocess.run(["bash", self.SH, "nope"], capture_output=True, text=True)
        self.assertIn("Unknown tool", r.stdout)


class GetScript(unittest.TestCase):
    """get.sh: the one-file bootstrap. GitHub is replaced by a local snapshot (LS_SNAPSHOT), everything else is real."""

    def snapshot(self, d):
        snap = os.path.join(d, "snap.tar.gz")
        top = os.path.join(d, "top")
        os.makedirs(top)
        os.symlink(ROOT, os.path.join(top, "linux-scripts"))
        subprocess.run(["tar", "-czhf", snap, "-C", top, "--exclude=.git", "--exclude=__pycache__", "--exclude=.installed-sha",
                        "--exclude=start-installer.desktop", "linux-scripts"], check=True, capture_output=True)
        return snap

    def run_get(self, d, *args, snap=None):
        env = dict(os.environ, HOME=os.path.join(d, "home"), LS_SNAPSHOT=snap or self.snapshot(d), LS_SHA="a" * 40,
                   XDG_CACHE_HOME=os.path.join(d, "cache"), XDG_DATA_HOME=os.path.join(d, "data"))
        os.makedirs(env["HOME"], exist_ok=True)
        return subprocess.run(["sh", os.path.join(ROOT, "get.sh"), *args], capture_output=True, text=True, env=env, timeout=120)

    def test_syntax(self):
        self.assertEqual(subprocess.run(["sh", "-n", os.path.join(ROOT, "get.sh")], capture_output=True).returncode, 0)

    def test_fresh_install_into_a_folder(self):
        with tempfile.TemporaryDirectory() as d:
            dest = os.path.join(d, "home", "linux-scripts")
            r = self.run_get(d, "--no-start")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            for f in ("install.sh", "installer/start.sh", "installer/installer-gui.py", "installer/programs.json"):
                self.assertTrue(os.path.isfile(os.path.join(dest, f)), f)
            with open(os.path.join(dest, ".installed-sha")) as fh:
                self.assertEqual(fh.read().strip(), "a" * 40)                  # the updater can tell what this copy is
            self.assertTrue(os.path.isfile(os.path.join(dest, "start-installer.desktop")))       # launcher for THIS folder

    def test_an_existing_copy_is_backed_up_and_own_files_stay(self):
        with tempfile.TemporaryDirectory() as d:
            snap = self.snapshot(d)
            self.assertEqual(self.run_get(d, "--no-start", snap=snap).returncode, 0)
            dest = os.path.join(d, "home", "linux-scripts")
            with open(os.path.join(dest, "my-notes.txt"), "w") as f:
                f.write("mine")
            with open(os.path.join(dest, "install.sh"), "w") as f:
                f.write("edited")
            r = self.run_get(d, "--no-start", snap=snap)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            backups = [x for x in os.listdir(os.path.join(d, "home")) if x.startswith("linux-scripts.backup-")]
            self.assertEqual(len(backups), 1)
            with open(os.path.join(d, "home", backups[0], "install.sh")) as f:
                self.assertEqual(f.read(), "edited")
            with open(os.path.join(dest, "install.sh")) as f:
                self.assertNotEqual(f.read(), "edited")                        # replaced by the snapshot's
            self.assertTrue(os.path.exists(os.path.join(dest, "my-notes.txt")))

    def run_start(self, d, install_sh):
        """get.sh without --no-start, with stand-ins for install.sh and the classic installer."""
        top = os.path.join(d, "stub", "top")
        os.makedirs(os.path.join(top, "installer"))
        with open(os.path.join(top, "install.sh"), "w") as f:
            f.write(install_sh)
        with open(os.path.join(top, "installer", "start.sh"), "w") as f:
            f.write('[ -n "${1:-}" ] || echo CLASSIC-INSTALLER\n')
        snap = os.path.join(d, "stub.tar.gz")
        subprocess.run(["tar", "-czf", snap, "-C", os.path.join(d, "stub"), "top"], check=True, capture_output=True)
        return self.run_get(d, snap=snap)

    def test_installs_and_opens_linux_toolkit_2(self):
        with tempfile.TemporaryDirectory() as d:
            r = self.run_start(d, 'echo "INSTALL $*"\nmkdir -p "$2/bin"\n'
                                  'printf "#!/bin/sh\\necho TOOLKIT-2\\n" > "$2/bin/linux-toolkit"\n'
                                  'chmod +x "$2/bin/linux-toolkit"\n')
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn("INSTALL --prefix %s linux-toolkit" % os.path.join(d, "home", ".local"), r.stdout)
            self.assertIn("TOOLKIT-2", r.stdout)
            self.assertNotIn("CLASSIC-INSTALLER", r.stdout)

    def test_falls_back_to_the_classic_installer(self):
        with tempfile.TemporaryDirectory() as d:
            r = self.run_start(d, "exit 1\n")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn("could not be started here", r.stdout)
            self.assertIn("CLASSIC-INSTALLER", r.stdout)

    def test_an_unrelated_folder_is_never_touched(self):
        with tempfile.TemporaryDirectory() as d:
            other = os.path.join(d, "stuff")
            os.makedirs(other)
            with open(os.path.join(other, "important.txt"), "w") as f:
                f.write("x")
            r = self.run_get(d, other, "--no-start")
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("not a toolkit folder", r.stderr)
            self.assertEqual(os.listdir(other), ["important.txt"])

    def toolkit_tar(self, d, extra):
        """A tarball with the two files get.sh looks for, plus `extra` [(name, kind, target)] built with tarfile."""
        import io
        import tarfile
        snap = os.path.join(d, "evil.tar.gz")
        with tarfile.open(snap, "w:gz") as tar:
            for name in ("top/install.sh", "top/installer/start.sh"):
                ti = tarfile.TarInfo(name)
                ti.size = 4
                tar.addfile(ti, io.BytesIO(b"echo"))
            for name, kind, data in extra:
                ti = tarfile.TarInfo(name)
                if kind == "file":
                    ti.size = len(data)
                    tar.addfile(ti, io.BytesIO(data))
                else:
                    ti.type = tarfile.SYMTYPE if kind == "symlink" else tarfile.LNKTYPE
                    ti.linkname = data
                    tar.addfile(ti)
        return snap

    def test_an_archive_with_links_or_escaping_names_installs_nothing(self):
        for extra, word in (([("top/link", "symlink", "/etc/passwd")], "links"), ([("top/hard", "hardlink", "top/install.sh")], "links"),
                            ([("top/../../up.txt", "file", b"x")], "unsafe"), ([("/abs.txt", "file", b"x")], "unsafe")):
            with tempfile.TemporaryDirectory() as d:
                r = self.run_get(d, "--no-start", snap=self.toolkit_tar(d, extra))
                self.assertFalse(os.path.exists(os.path.join(d, "up.txt")) or os.path.exists(os.path.join(d, "home", "up.txt"))
                                 or os.path.exists("/abs.txt"), extra)                                   # nothing escaped, whatever tar does
                if word == "links" or r.returncode != 0:         # links are always refused; busybox tar itself sanitises '..' and '/'
                    self.assertNotEqual(r.returncode, 0, extra)
                    self.assertIn(word, r.stderr)
                    self.assertFalse(os.path.exists(os.path.join(d, "home", "linux-scripts")), extra)   # not even a folder was made

    def test_a_symbolic_link_in_the_folder_is_kept_not_followed(self):
        with tempfile.TemporaryDirectory() as d:
            snap = self.snapshot(d)
            self.assertEqual(self.run_get(d, "--no-start", snap=snap).returncode, 0)
            dest = os.path.join(d, "home", "linux-scripts")
            outside = os.path.join(d, "outside")
            os.makedirs(outside)
            victim = os.path.join(outside, "victim.txt")
            with open(victim, "w") as f:
                f.write("PRECIOUS")
            os.remove(os.path.join(dest, "LICENSE"))
            os.symlink(victim, os.path.join(dest, "LICENSE"))                      # a file link
            shutil.rmtree(os.path.join(dest, "common"))
            os.symlink(outside, os.path.join(dest, "common"))                      # a folder link
            r = self.run_get(d, "--no-start", snap=snap)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertEqual(open(victim).read(), "PRECIOUS")
            self.assertEqual(os.listdir(outside), ["victim.txt"])                  # nothing written through the folder link
            self.assertTrue(os.path.islink(os.path.join(dest, "LICENSE")))
            self.assertTrue(os.path.islink(os.path.join(dest, "common")))
            self.assertIn("kept (symbolic link here): LICENSE", r.stdout)
            self.assertTrue(os.path.isfile(os.path.join(dest, "install.sh")))     # the rest was still updated

    def test_a_wrong_download_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            bad = os.path.join(d, "bad.tar.gz")
            os.makedirs(os.path.join(d, "t", "x"))
            with open(os.path.join(d, "t", "x", "readme"), "w") as f:
                f.write("not the toolkit")
            subprocess.run(["tar", "-czf", bad, "-C", os.path.join(d, "t"), "x"], check=True)
            r = self.run_get(d, "--no-start", snap=bad)
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("does not look like", r.stderr)
            self.assertFalse(os.path.exists(os.path.join(d, "home", "linux-scripts", "install.sh")))


class GisCatalogue(unittest.TestCase):
    ex = Installer.m.extras

    def base(self):
        with open(self.ex.GIS_FILE, encoding="utf-8") as f:
            return json.load(f)

    def load(self, data):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "gis.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f)
            return self.ex.load_gis(path)

    def test_the_two_lists_are_all_there(self):
        data = self.ex.load_gis()
        self.assertEqual([s["id"] for s in data["sections"]], ["toolbox", "osgeo", "community"])
        names = {p["id"]: p["name"] for p in self.ex.gis_programs(data).values()}
        osgeo = {p["name"] for p in data["sections"][1]["programs"]}
        community = {p["name"] for p in data["sections"][2]["programs"]}
        for n in ("GeoNode", "Marble", "gvSIG Desktop", "QGIS Desktop", "TorchGeo", "PROJ", "GDAL/OGR", "GEOS", "GRASS", "GeoNetwork",
                  "pycsw", "OSGeoLive", "PostGIS", "pgRouting", "pygeoapi", "MapServer", "OpenLayers", "PyWPS", "GeoServer"):
            self.assertIn(n, osgeo)
        for n in ("OSGeo4W", "pygeometa", "SFCGAL", "OWSLib", "QField", "EOEPCA+", "MobilityDB", "rasdaman", "GeoGirafe", "istSOS"):
            self.assertIn(n, community)
        self.assertFalse(osgeo & community)
        self.assertEqual(len(names), len(osgeo) + len(community) + len(data["sections"][0]["programs"]))    # ids are unique over all lists

    def test_every_entry_has_a_project_page_and_categories_have_georgian_names(self):
        data = self.ex.load_gis()
        for sec in data["sections"]:
            for p in sec["programs"]:
                if sec["id"] != "toolbox":
                    self.assertTrue(p["url"].startswith("https://www.osgeo.org/projects/"), p["id"])
                self.assertTrue(data["categories"][p["category"]])

    def test_install_and_remove_steps(self):
        g = self.ex.gis_programs()
        self.assertEqual(self.ex.gis_steps(g["mapserver"], "apt-get")[0]["sh"], "set -u\napt-get install -y mapserver-bin cgi-mapserver\n")
        self.assertIn("apt-get purge -y mapserver-bin cgi-mapserver", self.ex.gis_steps(g["mapserver"], "apt-get", remove=True)[0]["sh"])
        self.assertIn("dnf install -y gdal", self.ex.gis_steps(g["gdal"], "dnf")[0]["sh"])
        self.assertEqual(self.ex.gis_steps(g["grass-gis"], "pacman"), [])             # no package there: honest, no guess
        self.assertEqual(self.ex.gis_steps(g["geoserver"], "apt-get"), [])             # link-only
        for pm in ("apt-get", "dnf", "pacman", "zypper"):
            for item in g.values():
                for st in self.ex.gis_steps(item, pm):
                    self.assertEqual(subprocess.run(["sh", "-n", "-c", st["sh"]], capture_output=True).returncode, 0)

    def test_toolbox_qgis_saga_gdal_and_flathub(self):
        g = self.ex.gis_programs()
        self.assertEqual([x["id"] for x in self.ex.load_gis()["sections"][0]["programs"]][:3], ["qgis-distro", "qgis-flathub-stable", "qgis-flathub-lts"])
        self.assertEqual(self.ex.gis_steps(g["qgis-distro"], "dnf")[0]["sh"], "set -u\ndnf install -y qgis\n")
        self.assertEqual(self.ex.gis_steps(g["saga"], "dnf"), [])                      # only where the package exists
        self.assertEqual(self.ex.gis_label(g["saga"], "apt-get"), "saga")
        steps = self.ex.gis_steps(g["qgis-flathub-lts"], "dnf", have_flatpak=False)     # flatpak itself first (root), then the app for the user
        self.assertEqual([x["root"] for x in steps], [True, False])
        self.assertIn("flatpak install -y --user flathub org.qgis.qgis//lts", steps[1]["sh"])
        self.assertIn("org.qgis.qgis//stable", self.ex.gis_steps(g["qgis-flathub-stable"], "pacman", have_flatpak=True)[0]["sh"])
        self.assertEqual(self.ex.gis_steps(g["qgis-flathub-lts"], "apt-get", remove=True),
                         [{"root": False, "sh": "set -u\nflatpak uninstall -y --user org.qgis.qgis//lts\n"}])
        self.assertEqual(self.ex.gis_label(g["qgis-flathub-lts"], "dnf"), "flathub: org.qgis.qgis//lts")
        got = []
        run = lambda cmd, **k: got.append(cmd) or types.SimpleNamespace(returncode=0, stdout="")      # noqa: E731
        self.assertTrue(self.ex.gis_installed(g["qgis-flathub-lts"], "dnf", run=run, which=lambda c: "/x"))
        self.assertEqual(got[0], ["flatpak", "info", "--user", "org.qgis.qgis//lts"])
        self.assertFalse(self.ex.gis_installed(g["qgis-flathub-lts"], "dnf", run=run, which=lambda c: None))

    def test_installed_needs_every_package(self):
        g = self.ex.gis_programs()
        have = {"cgi-mapserver"}

        def run(cmd, **k):
            return types.SimpleNamespace(returncode=0, stdout="install ok installed" if cmd[-1] in have else "")
        which = lambda c: "/x"            # noqa: E731
        self.assertFalse(self.ex.gis_installed(g["mapserver"], "apt-get", run=run, which=which))
        have.add("mapserver-bin")
        self.assertTrue(self.ex.gis_installed(g["mapserver"], "apt-get", run=run, which=which))
        self.assertFalse(self.ex.gis_installed(g["geoserver"], "apt-get", run=run, which=which))

    def test_mistakes_are_named(self):
        for mutate, needle in (
                (lambda d: d["sections"][1]["programs"].append(dict(d["sections"][0]["programs"][0])), "appears twice"),
                (lambda d: d["sections"][0]["programs"][0].update(category="Nope"), "category must be"),
                (lambda d: d["sections"][0]["programs"][0].update(url="http://x"), "https url"),
                (lambda d: d["sections"][0]["programs"][1].update(packages={"apt-get": ["a b"]}), "bad packages"),
                (lambda d: d["sections"][0]["programs"][1].update(packages={"nix": ["a"]}), "bad packages"),
                (lambda d: d["sections"][0]["title"].pop("ka"), "title needs")):
            data = self.base()
            mutate(data)
            with self.assertRaises(ValueError) as cm:
                self.load(data)
            self.assertIn(needle, str(cm.exception))


class Unrar(unittest.TestCase):
    ex = Installer.m.extras

    def test_install_per_package_manager(self):
        self.assertEqual(self.ex.package_steps("unrar", "apt-get")[0]["sh"], "set -u\napt-get install -y unrar || apt-get install -y unrar-free\n")
        for pm, cmd in (("dnf", "dnf install -y unrar"), ("pacman", "pacman -S --noconfirm unrar"), ("zypper", "zypper --non-interactive install unrar")):
            self.assertIn(cmd, self.ex.package_steps("unrar", pm)[0]["sh"], pm)
        self.assertEqual(self.ex.package_steps("unrar", "apk"), [])                 # no package there: honest, no guess

    def test_debian_without_non_free_falls_back_to_unrar_free(self):
        with tempfile.TemporaryDirectory() as d:
            log = os.path.join(d, "log")
            apt = os.path.join(d, "apt-get")
            with open(apt, "w") as f:
                f.write(f'#!/bin/sh\necho "$*" >> {log}\ncase "$*" in *unrar-free*) exit 0;; *) exit 100;; esac\n')
            os.chmod(apt, 0o755)
            r = subprocess.run(["sh", "-c", self.ex.package_steps("unrar", "apt-get")[0]["sh"]], capture_output=True,
                               env=dict(os.environ, PATH=d + ":" + os.environ["PATH"]))
            self.assertEqual(r.returncode, 0)
            with open(log) as f:
                self.assertEqual(f.read().split("\n")[:2], ["install -y unrar", "install -y unrar-free"])

    def test_removal_takes_whichever_is_installed(self):
        sh = self.ex.package_steps("unrar", "apt-get", remove=True)[0]["sh"]
        self.assertEqual(subprocess.run(["sh", "-n", "-c", sh], capture_output=True).returncode, 0)
        with tempfile.TemporaryDirectory() as d:
            log = os.path.join(d, "log")
            for name, body in (("apt-get", f'echo "$*" >> {log}'), ("dpkg", '[ "$2" = unrar-free ]')):
                with open(os.path.join(d, name), "w") as f:
                    f.write("#!/bin/sh\n" + body + "\n")
                os.chmod(os.path.join(d, name), 0o755)
            r = subprocess.run(["sh", "-c", sh], capture_output=True, env=dict(os.environ, PATH=d + ":" + os.environ["PATH"]))
            self.assertEqual(r.returncode, 0)
            with open(log) as f:
                self.assertEqual(f.read().strip(), "purge -y unrar-free")

    def test_it_is_listed_as_a_command_line_tool(self):
        entry = next(p for p in self.ex.PROGRAMS if p["id"] == "unrar")
        self.assertEqual((entry["group"], entry["kind"], entry.get("cli")), ("tools", "package", True))
        self.assertIn("tools", Installer.m.GROUP_TEXT)
        self.assertEqual(entry["fallback"], {"apt-get": "unrar-free"})


class VirtualBox(unittest.TestCase):
    ex = Installer.m.extras

    def os_release(self, d, **kv):
        path = os.path.join(d, "os-release")
        with open(path, "w") as f:
            f.write("".join(f'{k}="{v}"\n' for k, v in kv.items()))
        return path

    def script_head(self, d, osr):
        """The recipe up to the first apt-get line: codename resolution only (no apt, no network in a unit test)."""
        sh = self.ex.virtualbox_steps("apt-get", "x86_64", osrelease=osr)[0][0]["sh"]
        head = sh.split("apt-get install -y curl", 1)[0] + 'echo "CODENAME=$CN"\n'
        return subprocess.run(["sh", "-c", head], capture_output=True, text=True)

    def test_only_debian_based_x86_64_get_a_plan(self):
        for arch in ("amd64", "x86_64"):
            self.assertEqual([x["root"] for x in self.ex.virtualbox_steps("apt-get", arch)[0]], [True])
        for pm, arch in (("dnf", "x86_64"), ("pacman", "x86_64"), ("apt-get", "aarch64"), ("apt-get", "i386"), ("", "amd64")):
            steps, info = self.ex.virtualbox_steps(pm, arch)
            self.assertEqual(steps, [], (pm, arch))
            self.assertEqual(info["manual"], self.ex.VBOX_PAGE)

    def test_script_follows_oracles_instructions_with_the_gate_before_any_write(self):
        steps, info = self.ex.virtualbox_steps("apt-get", "amd64")
        sh = steps[0]["sh"]
        self.assertEqual(subprocess.run(["sh", "-n", "-c", sh], capture_output=True).returncode, 0)
        self.assertIn("https://download.virtualbox.org/virtualbox/debian/oracle_vbox_2016.asc", sh)
        self.assertIn("B9F8D658297AF3EFC18D5CDFA2F683C52980AECF", sh)
        self.assertIn("--proto '=https'", sh)
        self.assertLess(sh.index("KEY FINGERPRINT MISMATCH"), sh.index("install -D -m644"))
        self.assertIn("https://download.virtualbox.org/virtualbox/debian", sh)
        self.assertIn("signed-by=%s", sh)
        self.assertIn("apt-get install -y virtualbox-7.2", sh)
        self.assertIn("usermod -aG vboxusers", sh)
        self.assertIn("PKEXEC_UID", sh)                                      # the user who clicked, not root
        self.assertEqual(info["fingerprint"], self.ex.VBOX_FPR)

    def test_the_release_codename_comes_from_the_right_place(self):
        with tempfile.TemporaryDirectory() as d:
            mint = self.os_release(d, ID="linuxmint", VERSION_CODENAME="zena", UBUNTU_CODENAME="noble")      # Mint 22.3: its Ubuntu base
            r = self.script_head(d, mint)
            self.assertEqual((r.returncode, r.stdout.strip()), (0, "CODENAME=noble"), r.stderr)
            deb = self.os_release(d, ID="debian", VERSION_CODENAME="bookworm")
            self.assertEqual(self.script_head(d, deb).stdout.strip(), "CODENAME=bookworm")
            old = self.os_release(d, ID="ubuntu", VERSION_CODENAME="focal", UBUNTU_CODENAME="focal")
            r = self.script_head(d, old)
            self.assertNotEqual(r.returncode, 0)                              # not published for it: stop before touching anything
            self.assertIn("not published for 'focal'", r.stderr)
            none = self.os_release(d, ID="weird")
            self.assertNotEqual(self.script_head(d, none).returncode, 0)

    def test_every_published_codename_is_listed(self):
        for cn in ("noble", "jammy", "plucky", "questing", "resolute", "trixie", "bookworm", "bullseye"):
            self.assertIn(cn, self.ex.VBOX_CODENAMES)

    def test_removal_and_detection(self):
        sh = self.ex.virtualbox_remove_steps("apt-get")[0]["sh"]
        self.assertIn("apt-get purge -y virtualbox-7.2", sh)
        self.assertIn("/etc/apt/sources.list.d/virtualbox.list", sh)
        self.assertEqual(subprocess.run(["sh", "-n", "-c", sh], capture_output=True).returncode, 0)
        self.assertEqual(self.ex.virtualbox_remove_steps("dnf"), [])
        entry = next(p for p in self.ex.PROGRAMS if p["id"] == "virtualbox")
        self.assertEqual((entry["kind"], entry["shortcut"]), ("virtualbox", "virtualbox"))
        self.assertIn("~/VirtualBox VMs", entry["data"])                      # offered (default no) at uninstall, never silent


class Ventoy(unittest.TestCase):
    ex = Installer.m.extras
    TAG = {"tag_name": "v9.9.9", "assets": [
        {"name": "ventoy-9.9.9-linux.tar.gz", "browser_download_url": "https://github.com/x/ventoy-9.9.9-linux.tar.gz", "size": 20 << 20, "digest": "sha256:" + "ab" * 32},
        {"name": "ventoy-9.9.9-windows.zip", "browser_download_url": "https://github.com/x/w.zip", "size": 1, "digest": "sha256:" + "ef" * 32}]}

    def release(self):
        return self.ex.ventoy_release(fetch=lambda url: self.TAG)

    def test_asset_needs_a_digest_and_a_cpu_with_a_gui(self):
        rel = self.release()
        self.assertEqual(self.ex.ventoy_asset(rel, "x86_64")["sha256"], "ab" * 32)
        self.assertEqual(self.ex.ventoy_asset(rel, "aarch64")["name"], "ventoy-9.9.9-linux.tar.gz")
        self.assertIsNone(self.ex.ventoy_asset(rel, "armv7l"))
        for a in rel["assets"].values():
            a["sha256"] = ""
        self.assertIsNone(self.ex.ventoy_asset(rel, "x86_64"))

    def test_no_password_and_the_gate_comes_first(self):
        steps, info = self.ex.ventoy_steps(self.release(), "x86_64")
        self.assertEqual([x["root"] for x in steps], [False, False])
        self.assertLess(steps[0]["sh"].index("sha256sum -c"), steps[0]["sh"].index("mv "))
        for st in steps:
            self.assertEqual(subprocess.run(["sh", "-n", "-c", st["sh"]], capture_output=True).returncode, 0)
        self.assertEqual((info["sha256"], info["source"]), ("ab" * 32, "github.com/ventoy/Ventoy"))
        self.assertEqual(self.ex.ventoy_steps(self.release(), "i386")[0], [])

    def run_install(self, d, with_files=True, foreign=False):
        top = os.path.join(d, "src", "ventoy-9.9.9")
        os.makedirs(os.path.join(top, "ventoy"))
        os.makedirs(os.path.join(top, "tool"))
        os.makedirs(os.path.join(top, "WebUI", "static", "img"))
        if with_files:
            open(os.path.join(top, "Ventoy2Disk.sh"), "w").write("x")
            open(os.path.join(top, "ventoy", "version"), "w").write("9.9.9\n")
        cache = os.path.join(d, "cache")
        os.makedirs(cache)
        subprocess.run(["tar", "-czf", os.path.join(cache, "ventoy-9.9.9-linux.tar.gz"), "-C", os.path.join(d, "src"), "ventoy-9.9.9"], check=True)
        data, home = os.path.join(d, "data"), os.path.join(d, "home")
        if foreign:
            os.makedirs(os.path.join(data, "ventoy"))
            open(os.path.join(data, "ventoy", "mine"), "w").write("x")
        steps, _ = self.ex.ventoy_steps(self.release(), "x86_64", cache_dir=cache)
        env = dict(os.environ, XDG_DATA_HOME=data, HOME=home)
        return subprocess.run(["sh", "-c", steps[1]["sh"]], capture_output=True, text=True, env=env), data, home, cache

    def test_install_detect_upgrade_and_remove(self):
        with tempfile.TemporaryDirectory() as d:
            r, data, home, cache = self.run_install(d)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertTrue(self.ex.ventoy_installed(data))
            self.assertEqual(self.ex.ventoy_version(data), "9.9.9")
            self.assertTrue(os.access(os.path.join(home, ".local", "bin", "ventoy"), os.X_OK))
            self.assertIn("exec ./VentoyGUI.$(uname -m)", open(os.path.join(home, ".local", "bin", "ventoy")).read())
            desk = open(os.path.join(data, "applications", "ventoy.desktop")).read()
            self.assertIn("Exec=" + os.path.join(home, ".local", "bin", "ventoy"), desk)
            self.assertEqual(os.listdir(cache), [])                                  # the download is gone
            self.assertEqual(self.ex.outdated(installed=lambda p: None, github=lambda i: None, codex_have=lambda: None,
                                              ventoy_have=lambda: "9.9.9", ventoy=lambda: {"version": "9.9.9"}), ([], []))
            self.assertEqual(self.ex.outdated(installed=lambda p: None, codex_have=lambda: None,
                                              ventoy_have=lambda: "1.1.18", ventoy=lambda: {"version": "9.9.9"})[0],
                             [{"id": "ventoy", "name": "Ventoy", "installed": "1.1.18", "latest": "9.9.9"}])
            r = subprocess.run(["sh", "-c", self.ex.ventoy_remove_steps()[0]["sh"]], capture_output=True, text=True,
                               env=dict(os.environ, XDG_DATA_HOME=data, HOME=home))
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertFalse(self.ex.ventoy_installed(data))
            self.assertFalse(os.path.exists(os.path.join(data, "ventoy")))
            self.assertFalse(os.path.exists(os.path.join(home, ".local", "bin", "ventoy")))
            self.assertFalse(os.path.exists(os.path.join(data, "applications", "ventoy.desktop")))

    def test_something_else_is_refused_and_a_foreign_folder_is_left_alone(self):
        with tempfile.TemporaryDirectory() as d:
            r, data, home, cache = self.run_install(d, with_files=False)
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("does not look like Ventoy", r.stderr)
            self.assertFalse(os.path.exists(os.path.join(data, "ventoy")))
        with tempfile.TemporaryDirectory() as d:
            r, data, home, cache = self.run_install(d, foreign=True)
            self.assertNotEqual(r.returncode, 0)
            self.assertTrue(os.path.exists(os.path.join(data, "ventoy", "mine")))      # not ours: untouched
            rm = subprocess.run(["sh", "-c", self.ex.ventoy_remove_steps()[0]["sh"]], capture_output=True, text=True,
                                env=dict(os.environ, XDG_DATA_HOME=data, HOME=home))
            self.assertEqual(rm.returncode, 0)
            self.assertTrue(os.path.exists(os.path.join(data, "ventoy", "mine")))


class Tern(unittest.TestCase):
    """Tern: built from a signed manifest (checked with a pinned key through openssl), then user-installed, never as root."""
    ex = Installer.m.extras
    NAME = "Tern-1.0.0-linux-x86_64.tar.gz"
    DOWNLOAD = "https://dl.example.test/builds/tern/x/" + NAME

    def setUp(self):
        if not shutil.which("openssl"):
            self.skipTest("openssl is not installed")
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.key, self.pem = self.make_key("a")
        self.sha = "ab" * 32

    def make_key(self, tag):
        priv = os.path.join(self.tmp, tag + ".key")
        subprocess.run(["openssl", "genpkey", "-algorithm", "RSA", "-pkeyopt", "rsa_keygen_bits:2048", "-out", priv],
                       check=True, capture_output=True)
        pub = subprocess.run(["openssl", "pkey", "-in", priv, "-pubout"], check=True, capture_output=True, text=True).stdout
        return priv, pub.strip()

    def manifest(self, version="1.0.0", channel="stable", sha=None, extra=""):
        return (f"product tern\nversion {version}\nchannel {channel}\nsource x/y@z\ntree  linux-x86_64\n"
                f"file {sha or self.sha} 130218580 linux-x86_64 {self.NAME}\n"
                f"file {'cd' * 32} 272560496 linux-x86_64 Tern-1.0.0-linux-x86_64-symbols.tar.gz\n{extra}").encode()

    def sign(self, manifest, key=None):
        msg = os.path.join(self.tmp, "msg")
        with open(msg, "wb") as f:
            f.write(b"stencil.build-manifest.v1\n" + manifest)
        return subprocess.run(["openssl", "dgst", "-sha256", "-sign", key or self.key, msg], check=True, capture_output=True).stdout

    def release(self, manifest=None, signature=None, answer=None, keys=None):
        manifest = manifest or self.manifest()
        signature = self.sign(manifest) if signature is None else signature
        answer = answer or {"build": {"version": "1.0.0"}, "file": {"name": self.NAME}, "download": self.DOWNLOAD}
        import json as _json

        def fetch(url, limit):
            if "/api/products/tern/latest/linux-x86_64" in url:
                return _json.dumps(answer).encode()
            return {"tern-build-manifest.txt": manifest, "tern-build-manifest.txt.sig": signature}[url.rsplit("/", 1)[1]]
        return self.ex.tern_release(fetch=fetch, arch="x86_64", musl=False, keys=[self.pem] if keys is None else keys)

    def test_a_signed_release_is_accepted_and_what_it_names_is_the_checksum(self):
        rel = self.release()
        self.assertEqual((rel["version"], rel["name"], rel["sha256"], rel["size"], rel["url"]),
                         ("1.0.0", self.NAME, self.sha, 130218580, self.DOWNLOAD))

    def test_nothing_unsigned_or_altered_is_accepted(self):
        good = self.manifest()
        other_key, _ = self.make_key("b")
        for what, kw in {
                "manifest changed after signing": dict(manifest=good.replace(b"ab", b"ac", 1), signature=self.sign(good)),
                "signed by another key": dict(manifest=good, signature=self.sign(good, other_key)),
                "no signature": dict(manifest=good, signature=b""),
                "not a signature": dict(manifest=good, signature=b"x" * 40),
                "no pinned key": dict(keys=[]),
                "another version's manifest": dict(manifest=self.manifest(version="0.9.99")),
                "an unstable build": dict(manifest=self.manifest(channel="beta")),
                "the file is not listed": dict(manifest=self.manifest().replace(self.NAME.encode(), b"other.tar.gz")),
                "the file is listed twice": dict(manifest=self.manifest(extra=f"file {self.sha} 1 linux-x86_64 {self.NAME}\n")),
                "a checksum that is not one": dict(manifest=self.manifest(sha="nothex")),
        }.items():
            with self.subTest(what), self.assertRaises(ValueError):
                self.release(**kw)

    def test_the_build_service_answer_is_checked_too(self):
        for what, ans in {
                "another file name": {"build": {"version": "1.0.0"}, "file": {"name": "evil.tar.gz"}, "download": self.DOWNLOAD},
                "a plain http download": {"build": {"version": "1.0.0"}, "file": {"name": self.NAME}, "download": "http://x/" + self.NAME},
                "a quote in the address": {"build": {"version": "1.0.0"}, "file": {"name": self.NAME}, "download": "https://x/'; id #"},
                "a version that is not one": {"build": {"version": "1.0"}, "file": {"name": self.NAME}, "download": self.DOWNLOAD},
                "a release older than the floor": {"build": {"version": "0.9.1"}, "file": {"name": "Tern-0.9.1-linux-x86_64.tar.gz"},
                                                    "download": self.DOWNLOAD}}.items():
            with self.subTest(what), self.assertRaises(ValueError):
                self.release(answer=ans)

    def test_targets(self):
        t = self.ex.tern_target
        self.assertEqual((t("x86_64", False), t("aarch64", False), t("arm64", True), t("armv7l", False)),
                         ("linux-x86_64", "linux-arm64", "linux-musl-arm64", None))

    def test_steps_run_as_the_user_and_the_download_is_gated(self):
        steps, info = self.ex.tern_steps(self.release(), "x86_64", cache_dir=os.path.join(self.tmp, "c"))
        self.assertEqual([x["root"] for x in steps], [False, False, False])
        for x in steps:
            self.assertEqual(subprocess.run(["sh", "-n", "-c", x["sh"]], capture_output=True).returncode, 0)
        self.assertIn(f'echo "{self.sha}  {self.NAME}.part" | sha256sum -c -', steps[1]["sh"])
        self.assertIn("--max-filesize 130218580", steps[1]["sh"])
        self.assertIn("--proto '=https'", steps[1]["sh"])
        self.assertEqual((info["version"], info["sha256"], info["mb"]), ("1.0.0", self.sha, 124))
        saved = self.ex.tern_glibc_ok
        self.ex.tern_glibc_ok = lambda: False                                   # glibc older than the build needs: no steps, a page
        try:
            steps, info = self.ex.tern_steps(self.release(), "x86_64")
        finally:
            self.ex.tern_glibc_ok = saved
        self.assertEqual((steps, info["manual"]), ([], self.ex.TERN_PAGE))

    def archive(self, version="1.0.0", works=True):
        top = os.path.join(self.tmp, "pkg", "tern")
        os.makedirs(top)
        with open(os.path.join(top, "tern"), "w") as f:
            f.write("#!/bin/sh\n" + ('case "$1" in --version) echo "tern %s";; register|unregister) echo "$1" >> "$TERN_LOG";; esac\n'
                                       % version if works else "exit 3\n"))
        os.chmod(os.path.join(top, "tern"), 0o755)
        with open(os.path.join(top, "lib.so"), "w") as f:
            f.write(version)
        cache = os.path.join(self.tmp, "cache")
        os.makedirs(cache, exist_ok=True)
        subprocess.run(["tar", "-czf", os.path.join(cache, self.NAME), "-C", os.path.join(self.tmp, "pkg"), "tern"], check=True)
        shutil.rmtree(os.path.join(self.tmp, "pkg"))
        return cache

    def run_install(self, cache, home):
        rel = self.release()
        steps, _ = self.ex.tern_steps(rel, "x86_64", cache_dir=cache)
        env = dict(os.environ, HOME=home, XDG_DATA_HOME=os.path.join(home, ".local", "share"), TERN_LOG=os.path.join(home, "log"))
        return subprocess.run(["sh", "-c", steps[2]["sh"]], capture_output=True, text=True, env=env), env

    @staticmethod
    def log(env):
        with open(env["TERN_LOG"]) as f:
            return f.read()

    def test_install_replace_and_remove(self):
        home = os.path.join(self.tmp, "home")
        os.makedirs(home)
        r, env = self.run_install(self.archive("1.0.0"), home)
        self.assertEqual(r.returncode, 0, r.stderr)
        data = env["XDG_DATA_HOME"]
        link = os.path.join(home, ".local", "bin", "tern")
        self.assertTrue(os.path.islink(link) and os.readlink(link) == os.path.join(data, "tern", "build", "tern"))
        self.assertEqual(self.ex.tern_version(data), "1.0.0")
        self.assertTrue(self.ex.tern_installed(data))
        self.assertIn("register", self.log(env))
        r, _ = self.run_install(self.archive("1.0.1"), home)                   # over the old one: the entries are replaced
        self.assertEqual((r.returncode, self.ex.tern_version(data)), (0, "1.0.1"), r.stderr)
        self.assertEqual(sorted(os.listdir(os.path.join(data, "tern", "build"))), ["lib.so", "tern"])        # nothing left aside
        os.makedirs(os.path.join(data, "tern", "state"))                       # its own data next to the program: untouched
        rm = subprocess.run(["sh", "-c", self.ex.tern_remove_steps()[0]["sh"]], capture_output=True, text=True, env=env)
        self.assertEqual(rm.returncode, 0, rm.stderr)
        self.assertFalse(os.path.lexists(link) or os.path.exists(os.path.join(data, "tern", "build")))
        self.assertTrue(os.path.isdir(os.path.join(data, "tern", "state")))
        self.assertIn("unregister", self.log(env))

    def test_a_build_that_cannot_start_never_replaces_the_working_one(self):
        home = os.path.join(self.tmp, "home")
        os.makedirs(home)
        self.assertEqual(self.run_install(self.archive("1.0.0"), home)[0].returncode, 0)
        r, env = self.run_install(self.archive("1.0.1", works=False), home)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("cannot start here", r.stderr)
        self.assertEqual(self.ex.tern_version(env["XDG_DATA_HOME"]), "1.0.0")

    def test_foreign_files_are_left_alone(self):
        home = os.path.join(self.tmp, "home")
        mine = os.path.join(home, ".local", "share", "tern", "build")
        os.makedirs(mine)
        with open(os.path.join(mine, "notes.txt"), "w") as f:
            f.write("mine")
        r, _ = self.run_install(self.archive(), home)                          # a folder with files but no Tern
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(os.listdir(mine), ["notes.txt"])
        shutil.rmtree(os.path.join(home, ".local", "share"))
        os.makedirs(os.path.join(home, ".local", "bin"))
        with open(os.path.join(home, ".local", "bin", "tern"), "w") as f:     # a command of its own with this name
            f.write("#!/bin/sh\n")
        r, _ = self.run_install(self.archive(), home)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(os.path.islink(os.path.join(home, ".local", "bin", "tern")))
        self.assertIn("not a link", r.stderr)

    def test_data_paths_are_listed_for_the_removal_question(self):
        self.assertIn("~/.local/state/tern", self.ex.DATA_DIRS["tern"])


class AndroidStudio(unittest.TestCase):
    """Android Studio: version, link and SHA-256 read from Google's download page; installed for the user, marker-guarded."""
    ex = Installer.m.extras
    SHA = "1c" * 32
    URL = "https://edgedl.me.gvt1.com/android/studio/ide-zips/2026.2.2.11/android-studio-rabbit2-patch3-linux.tar.gz"

    def page(self, url=None, sha=None, extra=""):
        url = url or self.URL
        name = url.rsplit("/", 1)[1]
        return f"""<table><tr><td>Linux (64-bit)</td><td><button>{name}</button></td><td>1.6 GB</td>
<td><code>{sha or self.SHA}</code></td></tr>
<tr><td>ChromeOS</td><td>android-studio-rabbit2-patch3-cros.deb</td><td>1.3 GB</td><td>{"33" * 32}</td></tr></table>{extra}
<a class="button" data-category="studio_linux_bundle_download" data-action="download" href="{url}" id="agree">Download Android Studio Rabbit 2 | 2026.2.2 Patch 3 for Linux <span>{name}</span></a>"""

    def release(self, **kw):
        return self.ex.astudio_release(fetch=lambda url: self.page(**kw))

    def test_page_is_parsed_strictly(self):
        r = self.release()
        self.assertEqual((r["version"], r["name"], r["url"], r["sha256"], r["title"]),
                         ("2026.2.2.11", "android-studio-rabbit2-patch3-linux.tar.gz", self.URL, self.SHA, "Android Studio Rabbit 2 | 2026.2.2 Patch 3"))
        self.assertEqual(r["size"], 1_600_000_000)
        with self.assertRaises(ValueError):                                       # a link on some other host is never used
            self.release(url="https://evil.example/android/studio/ide-zips/2026.2.2.11/android-studio-x-linux.tar.gz")
        with self.assertRaises(ValueError):                                       # http, not https
            self.release(url=self.URL.replace("https:", "http:"))
        with self.assertRaises(ValueError):                                       # no checksum printed for that file
            self.ex.astudio_parse(self.page().replace(self.SHA, "not-a-sha"))
        with self.assertRaises(ValueError):                                       # two different checksums for the same file
            self.ex.astudio_parse(self.page(extra=f"<p>android-studio-rabbit2-patch3-linux.tar.gz 1.6 GB {'ee' * 32}</p>"))
        with self.assertRaises(ValueError):
            self.ex.astudio_parse("<html>nothing here</html>")

    def test_no_password_space_and_the_gate_come_first(self):
        steps, info = self.ex.astudio_steps(self.release(), "x86_64", kvm=True)
        self.assertEqual([x["root"] for x in steps], [False, False, False])
        self.assertIn("df -Pk", steps[0]["sh"])
        self.assertIn(f'echo "{self.SHA}  android-studio-rabbit2-patch3-linux.tar.gz.part" | sha256sum -c -', steps[1]["sh"])
        self.assertIn("--proto '=https'", steps[1]["sh"])
        for st in steps:
            self.assertEqual(subprocess.run(["sh", "-n", "-c", st["sh"]], capture_output=True).returncode, 0)
        self.assertEqual((info["sha256"], info["terms"]), (self.SHA, "https://developer.android.com/studio/terms"))
        self.assertNotIn("/dev/kvm", info["notes"])
        self.assertIn("/dev/kvm", self.ex.astudio_steps(self.release(), "x86_64", kvm=False)[1]["notes"])
        self.assertEqual(self.ex.astudio_steps(self.release(), "aarch64")[0], [])           # Google: no ARM build for Linux

    def run_install(self, d, good=True, foreign=False):
        top = os.path.join(d, "src", "android-studio")
        os.makedirs(os.path.join(top, "bin"))
        if good:
            open(os.path.join(top, "product-info.json"), "w").write('{"name": "Android Studio"}')
            open(os.path.join(top, "bin", "studio.svg"), "w").write("<svg/>")
            with open(os.path.join(top, "bin", "studio"), "w") as f:
                f.write("#!/bin/sh\necho studio-ran \"$@\"\n")
            os.chmod(os.path.join(top, "bin", "studio"), 0o755)
        cache = os.path.join(d, "cache")
        os.makedirs(cache)
        rel = self.release()
        subprocess.run(["tar", "-czf", os.path.join(cache, rel["name"]), "-C", os.path.join(d, "src"), "android-studio"], check=True)
        data, home = os.path.join(d, "data"), os.path.join(d, "home")
        if foreign:
            os.makedirs(os.path.join(data, "android-studio"))
            open(os.path.join(data, "android-studio", "mine"), "w").write("x")
        steps, _ = self.ex.astudio_steps(rel, "x86_64", cache_dir=cache, kvm=True)
        env = dict(os.environ, XDG_DATA_HOME=data, HOME=home)
        return subprocess.run(["sh", "-c", steps[2]["sh"]], capture_output=True, text=True, env=env), data, home, cache

    def test_install_launch_detect_update_check_and_remove(self):
        with tempfile.TemporaryDirectory() as d:
            r, data, home, cache = self.run_install(d)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertTrue(self.ex.astudio_installed(data))
            self.assertEqual(self.ex.astudio_version(data), "2026.2.2.11")
            launcher = os.path.join(home, ".local", "bin", "android-studio")
            out = subprocess.run([launcher, "proj"], capture_output=True, text=True)
            self.assertEqual(out.stdout.strip(), "studio-ran proj")
            desk = open(os.path.join(data, "applications", "android-studio.desktop")).read()
            self.assertIn("Icon=" + os.path.join(data, "android-studio", "bin", "studio.svg"), desk)
            self.assertIn("X-Linux-Scripts-Managed=true", desk)
            self.assertEqual(os.listdir(cache), [])                                  # download and unpacked copy are gone
            none = dict(installed=lambda p: None, github=lambda i: None, codex_have=lambda: None, ventoy_have=lambda: None)
            self.assertEqual(self.ex.outdated(**none, astudio_have=lambda: "2026.2.2.11", astudio=lambda: {"version": "2026.2.2.11"}), ([], []))
            self.assertEqual(self.ex.outdated(**none, astudio_have=lambda: "2025.1.4.8", astudio=lambda: {"version": "2026.2.2.11"})[0],
                             [{"id": "android-studio", "name": "Android Studio", "installed": "2025.1.4.8", "latest": "2026.2.2.11"}])
            rm = subprocess.run(["sh", "-c", self.ex.astudio_remove_steps()[0]["sh"]], capture_output=True, text=True,
                                env=dict(os.environ, XDG_DATA_HOME=data, HOME=home))
            self.assertEqual(rm.returncode, 0, rm.stderr)
            self.assertFalse(os.path.exists(os.path.join(data, "android-studio")))
            self.assertFalse(os.path.exists(launcher))
            self.assertFalse(os.path.exists(os.path.join(data, "applications", "android-studio.desktop")))

    def test_wrong_archive_refused_and_foreign_install_left_alone(self):
        with tempfile.TemporaryDirectory() as d:
            r, data, home, cache = self.run_install(d, good=False)
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("does not look like Android Studio", r.stderr)
            self.assertFalse(os.path.exists(os.path.join(data, "android-studio")))
        with tempfile.TemporaryDirectory() as d:
            r, data, home, cache = self.run_install(d, foreign=True)
            self.assertNotEqual(r.returncode, 0)
            self.assertTrue(os.path.exists(os.path.join(data, "android-studio", "mine")))
            rm = subprocess.run(["sh", "-c", self.ex.astudio_remove_steps()[0]["sh"]], capture_output=True, text=True,
                                env=dict(os.environ, XDG_DATA_HOME=data, HOME=home))
            self.assertEqual(rm.returncode, 0)
            self.assertTrue(os.path.exists(os.path.join(data, "android-studio", "mine")))

    def test_personal_data_is_listed_not_removed_with_the_program(self):
        self.assertIn("~/Android", self.ex.DATA_DIRS["android-studio"])
        self.assertNotIn("~/.gradle", self.ex.DATA_DIRS["android-studio"])            # shared with other Gradle projects
        self.assertNotIn("Android", self.ex.astudio_remove_steps()[0]["sh"].replace("Android Studio", "").replace("Android SDK (~/Android)", ""))


class ReleaseParser(unittest.TestCase):
    """One parser for GitHub's releases/latest JSON, used by balenaEtcher, the .deb programs, Filee, Ventoy and Codex."""
    ex = Installer.m.extras
    DATA = {"tag_name": "v1.2.3", "assets": [
        {"name": "a.deb", "browser_download_url": "https://h/a.deb", "size": 7, "digest": "sha256:" + "ab" * 32},
        {"name": "b.rpm", "browser_download_url": "https://h/b.rpm", "size": "9", "digest": "sha512:" + "cd" * 64},
        {"name": "c.zip", "browser_download_url": "https://h/c.zip"},
        {"name": "d.txt", "browser_download_url": "https://h/d.txt", "size": 1, "digest": None}]}

    def test_assets_digests_and_versions(self):
        r = self.ex.parse_release(self.DATA)
        self.assertEqual((r["tag"], r["version"]), ("v1.2.3", "1.2.3"))
        self.assertEqual(r["assets"]["a.deb"], {"url": "https://h/a.deb", "size": 7, "sha256": "ab" * 32})
        self.assertEqual(r["assets"]["b.rpm"]["sha256"], "")                       # only sha256 digests are trusted
        self.assertEqual(r["assets"]["b.rpm"]["size"], 9)
        self.assertEqual((r["assets"]["c.zip"]["size"], r["assets"]["c.zip"]["sha256"]), (0, ""))
        self.assertEqual(r["assets"]["d.txt"]["sha256"], "")
        self.assertEqual(self.ex.parse_release({"tag_name": "2.0", "assets": []})["version"], "2.0")
        self.assertEqual(self.ex.parse_release({"tag_name": "x"})["assets"], {})
        with self.assertRaises(KeyError):
            self.ex.parse_release({"assets": []})                                    # no tag: a lookup error, never a made-up version

    def test_every_program_gets_the_same_answer_from_the_same_data(self):
        data = dict(self.DATA, tag_name="v9.9.9")
        want = self.ex.parse_release(data)
        for name, fn in (("etcher", lambda: self.ex.etcher_release(fetch=lambda u: data)),
                         ("filee", lambda: self.ex.filee_release(fetch=lambda u: data)),
                         ("ventoy", lambda: self.ex.ventoy_release(fetch=lambda u: data)),
                         ("github", lambda: self.ex.github_release("rustdesk", fetch=lambda u: data))):
            self.assertEqual(fn(), want, name)
        codex = self.ex.codex_release(fetch=lambda u: dict(data, tag_name="rust-v0.166.0"))
        self.assertEqual((codex["tag"], codex["version"]), ("rust-v0.166.0", "0.166.0"))
        self.assertEqual(self.ex.codex_release(fetch=lambda u: dict(data, tag_name="v0.5.0"))["version"], "0.5.0")
        self.assertEqual(self.ex.codex_release(fetch=lambda u: dict(data, tag_name="0.5.0"))["version"], "0.5.0")


class Raven(unittest.TestCase):
    """Raven (Windows programs without Wine): its nightly release, the SHA256SUMS check, the safe unpack and the marker-guarded install."""
    ex = Installer.m.extras
    SHA = "ab" * 32
    URL = "https://github.com/mirkobrombin/raven/releases/download/nightly/"

    def data(self, digest=None, sums=True):
        assets = [{"name": "raven-nightly-linux-x86_64.tar.gz", "browser_download_url": self.URL + "raven-nightly-linux-x86_64.tar.gz", "size": 40 << 20,
                   "digest": digest},
                  {"name": "raven-nightly-source.tar.gz", "browser_download_url": self.URL + "raven-nightly-source.tar.gz", "size": 94 << 20},
                  {"name": "SHA256SUMS", "browser_download_url": self.URL + "SHA256SUMS", "size": 198}]
        return {"tag_name": "nightly", "name": "Nightly e9e45f2", "prerelease": True, "assets": assets if sums else assets[:2]}

    def release(self, digest=None, sums_text=None, **kw):
        text = sums_text if sums_text is not None else f"{self.SHA}  ./raven-nightly-linux-x86_64.tar.gz\n{'cd' * 32}  ./raven-nightly-source.tar.gz\n"
        return self.ex.raven_release(fetch=lambda u: self.data(digest, **kw), fetch_text=lambda u: text)

    def test_release_asset_and_the_checksum_sources(self):
        rel = self.release()
        self.assertEqual((rel["tag"], rel["revision"], rel["version"]), ("nightly", "e9e45f2", "e9e45f2"))
        a = self.ex.raven_asset(rel, "x86_64")
        self.assertEqual((a["name"], a["sha256"]), ("raven-nightly-linux-x86_64.tar.gz", self.SHA))
        self.assertIsNone(self.ex.raven_asset(rel, "aarch64"))                       # x86_64 only
        self.assertEqual(self.ex.raven_asset(self.release(digest="sha256:" + self.SHA), "amd64")["sha256"], self.SHA)
        self.assertIsNone(self.ex.raven_asset(self.release(digest="sha256:" + "ee" * 32), "x86_64"))     # two sources that disagree
        self.assertIsNone(self.ex.raven_asset(self.release(sums=False, sums_text=""), "x86_64"))          # no SHA256SUMS: no install
        self.assertIsNone(self.ex.raven_asset(self.release(sums_text="not a checksum line\n" + "zz" * 32 + "  ./raven-nightly-linux-x86_64.tar.gz\n"), "x86_64"))
        self.assertEqual(self.release(sums_text=f"{self.SHA} *raven-nightly-linux-x86_64.tar.gz\n")["sums"]["raven-nightly-linux-x86_64.tar.gz"], self.SHA)
        evil = self.data()
        evil["assets"][0]["browser_download_url"] = "https://evil.example/raven.tar.gz"
        rel = self.ex.raven_release(fetch=lambda u: evil, fetch_text=lambda u: f"{self.SHA}  ./raven-nightly-linux-x86_64.tar.gz\n")
        self.assertIsNone(self.ex.raven_asset(rel, "x86_64"))                          # only the project's own release downloads

    def test_the_sums_file_is_fetched_only_from_the_projects_downloads(self):
        with self.assertRaises(ValueError):
            self.ex.fetch_small_text("https://evil.example/SHA256SUMS")
        with self.assertRaises(ValueError):
            self.ex.fetch_small_text("http://github.com/mirkobrombin/raven/releases/download/nightly/SHA256SUMS")

    def pack(self, d, members, name="raven-nightly-linux-x86_64.tar.gz"):
        import io
        import tarfile
        cache = os.path.join(d, "cache")
        os.makedirs(cache, exist_ok=True)
        with tarfile.open(os.path.join(cache, name), "w:gz") as tar:
            for member, kind, data in members:
                ti = tarfile.TarInfo(member)
                if kind == "file":
                    ti.size, ti.mode = len(data), 0o755
                    tar.addfile(ti, io.BytesIO(data))
                else:
                    ti.type = tarfile.SYMTYPE if kind == "symlink" else tarfile.LNKTYPE
                    ti.linkname = data
                    tar.addfile(ti)
        return cache

    GOOD = [("runtime/raven", "file", b"#!/bin/sh\necho raven $*\n"), ("runtime/raven-runtime", "file", b"x"), ("LICENSE", "file", b"GPL")]

    def run_install(self, d, members, foreign=False):
        cache = self.pack(d, members)
        data, home = os.path.join(d, "data"), os.path.join(d, "home")
        if foreign:
            os.makedirs(os.path.join(data, "raven-runtime"))
            open(os.path.join(data, "raven-runtime", "mine"), "w").write("x")
        steps, info = self.ex.raven_steps(self.release(), "x86_64", cache_dir=cache)
        env = dict(os.environ, XDG_DATA_HOME=data, HOME=home)
        return subprocess.run(["sh", "-c", steps[1]["sh"]], capture_output=True, text=True, env=env), data, home, cache, steps, info

    def test_steps_gate_and_ask(self):
        steps, info = self.ex.raven_steps(self.release(), "x86_64")
        self.assertEqual([x["root"] for x in steps], [False, False])
        self.assertLess(steps[0]["sh"].index("sha256sum -c"), steps[0]["sh"].index("mv "))
        for st in steps:
            self.assertEqual(subprocess.run(["sh", "-n", "-c", st["sh"]], capture_output=True).returncode, 0)
        self.assertEqual((info["sha256"], info["source"], info["version"]), (self.SHA, "github.com/mirkobrombin/raven", "e9e45f2"))
        self.assertIn("Experimental", info["notes"])
        self.assertEqual(self.ex.raven_steps(self.release(), "armv7l")[0], [])

    def test_install_detect_wrapper_and_removal_keep_your_prefixes(self):
        with tempfile.TemporaryDirectory() as d:
            r, data, home, cache, _s, _i = self.run_install(d, self.GOOD)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertTrue(self.ex.raven_installed(data))
            self.assertEqual(self.ex.raven_version(data), "e9e45f2")
            self.assertEqual(os.listdir(cache), [])                                  # the download is gone
            wrapper = os.path.join(home, ".local", "bin", "raven")
            self.assertTrue(os.access(wrapper, os.X_OK))
            out = subprocess.run([wrapper, "--help"], capture_output=True, text=True)
            self.assertEqual(out.stdout.strip(), "raven --help")                      # the wrapper hands every argument to runtime/raven
            prefix = os.path.join(data, "raven", "my-app")
            os.makedirs(prefix)
            open(os.path.join(prefix, "system.reg"), "w").write("WINDOWS REGISTRY")
            rm = subprocess.run(["sh", "-c", self.ex.raven_remove_steps()[0]["sh"]], capture_output=True, text=True,
                                env=dict(os.environ, XDG_DATA_HOME=data, HOME=home))
            self.assertEqual(rm.returncode, 0, rm.stderr)
            self.assertFalse(self.ex.raven_installed(data))
            self.assertFalse(os.path.exists(os.path.join(data, "raven-runtime")))
            self.assertFalse(os.path.exists(wrapper))
            self.assertTrue(os.path.isfile(os.path.join(prefix, "system.reg")))      # the user's Windows prefix survives removal
            r2, *_ = self.run_install(tempfile.mkdtemp(), self.GOOD)                  # and an upgrade replaces only the runtime folder
            self.assertEqual(r2.returncode, 0)

    def test_upgrade_over_a_previous_install_leaves_prefixes_alone(self):
        with tempfile.TemporaryDirectory() as d:
            r, data, home, *_ = self.run_install(d, self.GOOD)
            prefix = os.path.join(data, "raven", "app")
            os.makedirs(prefix)
            open(os.path.join(prefix, "keep"), "w").write("x")
            cache = self.pack(d, self.GOOD + [("runtime/new.dll", "file", b"n")])
            steps, _ = self.ex.raven_steps(self.release(), "x86_64", cache_dir=cache)
            r = subprocess.run(["sh", "-c", steps[1]["sh"]], capture_output=True, text=True, env=dict(os.environ, XDG_DATA_HOME=data, HOME=home))
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertTrue(os.path.exists(os.path.join(data, "raven-runtime", "runtime", "new.dll")))
            self.assertTrue(os.path.exists(os.path.join(prefix, "keep")))

    def test_links_escapes_something_else_and_a_foreign_folder_are_refused(self):
        for bad, word in (([("runtime/link", "symlink", "/etc/passwd")] + self.GOOD, "links"), ([("runtime/hard", "hardlink", "LICENSE")] + self.GOOD, "links"),
                          ([("../../up.txt", "file", b"x")] + self.GOOD, "unsafe"), ([("/abs.txt", "file", b"x")] + self.GOOD, "unsafe")):
            with tempfile.TemporaryDirectory() as d:
                r, data, home, *_ = self.run_install(d, bad)
                self.assertFalse(os.path.exists(os.path.join(d, "up.txt")) or os.path.exists("/abs.txt"))   # nothing escaped, whatever tar does
                if word == "links" or r.returncode != 0:     # links are always refused; busybox tar (Alpine) sanitises '..' and '/' itself
                    self.assertNotEqual(r.returncode, 0, bad[0])
                    self.assertIn(word, r.stderr)
                    self.assertFalse(os.path.exists(os.path.join(data, "raven-runtime")))
        with tempfile.TemporaryDirectory() as d:
            r, data, home, *_ = self.run_install(d, [("readme", "file", b"x")])
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("does not look like Raven", r.stderr)
        with tempfile.TemporaryDirectory() as d:
            r, data, home, *_ = self.run_install(d, self.GOOD, foreign=True)
            self.assertNotEqual(r.returncode, 0)
            self.assertTrue(os.path.exists(os.path.join(data, "raven-runtime", "mine")))
            rm = subprocess.run(["sh", "-c", self.ex.raven_remove_steps()[0]["sh"]], capture_output=True, text=True, env=dict(os.environ, XDG_DATA_HOME=data, HOME=home))
            self.assertEqual(rm.returncode, 0)
            self.assertTrue(os.path.exists(os.path.join(data, "raven-runtime", "mine")))          # not ours: untouched

    def test_missing_libraries_are_read_from_the_loader_cache(self):
        cache = "123 libs found in cache `/etc/ld.so.cache'\n\tlibz.so.1 (libc6,x86-64) => /lib/libz.so.1\n\tlibGL.so.1 (libc6,x86-64) => /lib/libGL.so.1\n"
        got = self.ex.raven_missing_libs(run=lambda *a, **k: types.SimpleNamespace(stdout=cache), which=lambda c: "/sbin/ldconfig")
        self.assertIn("libvulkan.so.1", got)
        self.assertNotIn("libz.so.1", got)
        self.assertNotIn("libGL.so.1", got)
        self.assertEqual(self.ex.raven_missing_libs(run=lambda *a, **k: types.SimpleNamespace(stdout=""), which=lambda c: "/sbin/ldconfig"), [])    # cannot tell
        self.assertEqual(self.ex.raven_missing_libs(which=lambda c: None, libs=()), [])

    def test_update_check_compares_revisions(self):
        found, failed = self.ex.outdated(installed=lambda p: None, codex_have=lambda: None, ventoy_have=lambda: None,
                                         raven_have=lambda: "1111111", raven=lambda: {"revision": "e9e45f2db"})
        self.assertEqual(found, [{"id": "raven", "name": "Raven", "installed": "1111111", "latest": "e9e45f2"}])
        found, _ = self.ex.outdated(installed=lambda p: None, codex_have=lambda: None, ventoy_have=lambda: None,
                                    raven_have=lambda: "e9e45f2", raven=lambda: {"revision": "e9e45f2db"})
        self.assertEqual(found, [])
        found, failed = self.ex.outdated(installed=lambda p: None, codex_have=lambda: None, ventoy_have=lambda: None, raven_have=lambda: "e9e45f2",
                                         raven=lambda: (_ for _ in ()).throw(OSError("offline")))
        self.assertEqual((found, failed), ([], ["raven"]))

    def test_it_is_a_command_line_program_for_x86_64_only(self):
        entry = next(p for p in self.ex.PROGRAMS if p["id"] == "raven")
        self.assertTrue(entry["cli"])
        self.assertEqual(entry["kind"], "raven")
        self.assertTrue(self.ex.native_route(entry, "dnf", "x86_64"))
        self.assertFalse(self.ex.native_route(entry, "dnf", "aarch64"))


class Filee(unittest.TestCase):
    ex = Installer.m.extras
    TAG = {"tag_name": "v9.9.9", "assets": [
        {"name": "Filee-9.9.9-linux-x64.tar.gz", "browser_download_url": "https://github.com/x/Filee-9.9.9-linux-x64.tar.gz", "size": 120 << 20, "digest": "sha256:" + "ab" * 32},
        {"name": "Filee-9.9.9-linux-arm64.tar.gz", "browser_download_url": "https://github.com/x/Filee-9.9.9-linux-arm64.tar.gz", "size": 118 << 20, "digest": "sha256:" + "cd" * 32},
        {"name": "Filee-9.9.9-win-Setup.exe", "browser_download_url": "https://github.com/x/win.exe", "size": 1, "digest": "sha256:" + "ef" * 32}]}

    def release(self):
        return self.ex.filee_release(fetch=lambda url: self.TAG)

    def test_the_package_for_this_cpu_with_its_digest(self):
        rel = self.release()
        self.assertEqual(rel["version"], "9.9.9")
        self.assertEqual(self.ex.filee_asset(rel, "x86_64")["sha256"], "ab" * 32)
        self.assertEqual(self.ex.filee_asset(rel, "aarch64")["name"], "Filee-9.9.9-linux-arm64.tar.gz")
        self.assertIsNone(self.ex.filee_asset(rel, "armv7l"))
        for a in rel["assets"].values():
            a["sha256"] = ""
        self.assertIsNone(self.ex.filee_asset(rel, "x86_64"))                      # no digest, no install

    def test_everything_runs_as_the_user_and_the_gate_comes_before_the_unpack(self):
        steps, info = self.ex.filee_steps(self.release(), "x86_64")
        self.assertEqual([x["root"] for x in steps], [False, False])                # no administrator password at all
        self.assertLess(steps[0]["sh"].index("sha256sum -c"), steps[0]["sh"].index("mv "))
        self.assertIn("--proto '=https'", steps[0]["sh"])
        for st in steps:
            self.assertEqual(subprocess.run(["sh", "-n", "-c", st["sh"]], capture_output=True).returncode, 0)
        self.assertIn("--upgrade", steps[1]["sh"])
        self.assertIn("trap", steps[1]["sh"])                                       # the 120 MB download never stays behind
        self.assertEqual((info["sha256"], info["source"]), ("ab" * 32, "github.com/KnifeLemon/Filee"))
        steps, info = self.ex.filee_steps(self.release(), "i386")
        self.assertEqual((steps, info["manual"]), ([], self.ex.FILEE_PAGE))

    def fake_package(self, d, name="Filee-9.9.9-linux-x64", with_files=True):
        """A tarball shaped like the real one whose install.sh only records how it was called."""
        top = os.path.join(d, "src", name)
        os.makedirs(top)
        files = {"install.sh": '#!/bin/sh\necho "install.sh $*" >> "$FAKE_LOG"\n', "Filee": "x", "filee-cli": "x"} if with_files else {"readme": "x"}
        for f, body in files.items():
            with open(os.path.join(top, f), "w") as fh:
                fh.write(body)
        tar = os.path.join(d, "cache", name + ".tar.gz")
        os.makedirs(os.path.dirname(tar))
        subprocess.run(["tar", "-czf", tar, "-C", os.path.join(d, "src"), name], check=True)
        return tar

    def run_install(self, d, upgrade=False, **kw):
        cache = os.path.join(d, "cache")
        tar = self.fake_package(d, **kw)
        data = os.path.join(d, "data")
        if upgrade:
            os.makedirs(os.path.join(data, "filee", "application"))
            open(os.path.join(data, "filee", "application", ".filee-package"), "w").write("com.filee.app\n")
        steps, _ = self.ex.filee_steps(self.release(), "x86_64", cache_dir=cache)
        env = dict(os.environ, XDG_DATA_HOME=data, FAKE_LOG=os.path.join(d, "log"), HOME=os.path.join(d, "home"))
        r = subprocess.run(["sh", "-c", steps[1]["sh"]], capture_output=True, text=True, env=env)
        return r, tar, os.path.join(d, "log")

    def test_first_install_and_upgrade_call_the_vendors_script_the_right_way(self):
        with tempfile.TemporaryDirectory() as d:
            r, tar, log = self.run_install(d)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(open(log).read().strip(), "install.sh")
            self.assertFalse(os.path.exists(tar))                                   # download removed
            self.assertFalse(os.path.exists(os.path.join(d, "cache", "filee-unpacked")))
        with tempfile.TemporaryDirectory() as d:
            r, tar, log = self.run_install(d, upgrade=True)
            self.assertEqual(open(log).read().strip(), "install.sh --upgrade")      # an existing install is upgraded in place

    def test_something_that_is_not_filee_is_refused_and_cleaned_up(self):
        with tempfile.TemporaryDirectory() as d:
            r, tar, log = self.run_install(d, with_files=False)
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("does not look like Filee", r.stderr)
            self.assertFalse(os.path.exists(log))                                   # install.sh never ran
            self.assertFalse(os.path.exists(tar))

    def test_removal_uses_the_vendors_uninstall_and_detection_uses_its_marker(self):
        with tempfile.TemporaryDirectory() as d:
            data = os.path.join(d, "data")
            app = os.path.join(data, "filee", "application")
            os.makedirs(app)
            self.assertFalse(self.ex.filee_installed(data))
            open(os.path.join(app, ".filee-package"), "w").write("com.filee.app\n")
            self.assertTrue(self.ex.filee_installed(data))
            with open(os.path.join(app, "uninstall.sh"), "w") as f:
                f.write('#!/bin/sh\necho removed > "$FAKE_LOG"\n')
            os.chmod(os.path.join(app, "uninstall.sh"), 0o755)
            steps = self.ex.filee_remove_steps()
            self.assertEqual([x["root"] for x in steps], [False])
            r = subprocess.run(["sh", "-c", steps[0]["sh"]], capture_output=True, text=True,
                               env=dict(os.environ, XDG_DATA_HOME=data, FAKE_LOG=os.path.join(d, "log")))
            self.assertEqual((r.returncode, open(os.path.join(d, "log")).read().strip()), (0, "removed"))
            r = subprocess.run(["sh", "-c", steps[0]["sh"]], capture_output=True, text=True, env=dict(os.environ, XDG_DATA_HOME=os.path.join(d, "none")))
            self.assertIn("not installed", r.stdout)

    def test_when_the_vendors_uninstaller_fails_only_marked_files_are_removed(self):
        with tempfile.TemporaryDirectory() as d:
            home = os.path.join(d, "home")
            data = os.path.join(home, ".local", "share")
            app = os.path.join(data, "filee", "application")
            os.makedirs(app)
            os.makedirs(os.path.join(home, ".local", "bin"))
            os.makedirs(os.path.join(data, "applications"))
            open(os.path.join(app, ".filee-package"), "w").write("com.filee.app\n")
            with open(os.path.join(app, "uninstall.sh"), "w") as f:
                f.write("#!/bin/sh\necho 'Could not find a part of the path .../Thunar/sendto/filee.desktop' >&2\nexit 1\n")
            os.chmod(os.path.join(app, "uninstall.sh"), 0o755)
            os.symlink(os.path.join(app, "filee-cli"), os.path.join(home, ".local", "bin", "filee"))
            with open(os.path.join(data, "applications", "com.filee.app.desktop"), "w") as f:
                f.write("[Desktop Entry]\nX-Filee-Managed=true\n")
            with open(os.path.join(data, "applications", "other.desktop"), "w") as f:
                f.write("[Desktop Entry]\n")
            os.makedirs(os.path.join(home, ".config", "Filee"))
            r = subprocess.run(["sh", "-c", self.ex.filee_remove_steps()[0]["sh"]], capture_output=True, text=True,
                               env=dict(os.environ, HOME=home, XDG_DATA_HOME=data))
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertFalse(os.path.exists(app))
            self.assertFalse(os.path.lexists(os.path.join(home, ".local", "bin", "filee")))
            self.assertFalse(os.path.exists(os.path.join(data, "applications", "com.filee.app.desktop")))
            self.assertTrue(os.path.exists(os.path.join(data, "applications", "other.desktop")))       # not ours: untouched
            self.assertTrue(os.path.isdir(os.path.join(home, ".config", "Filee")))                       # settings kept

    def test_the_fallback_refuses_a_directory_that_is_not_filee(self):
        with tempfile.TemporaryDirectory() as d:
            data = os.path.join(d, "data")
            app = os.path.join(data, "filee", "application")
            os.makedirs(app)
            open(os.path.join(app, ".filee-package"), "w").write("something.else\n")
            with open(os.path.join(app, "uninstall.sh"), "w") as f:
                f.write("#!/bin/sh\nexit 1\n")
            os.chmod(os.path.join(app, "uninstall.sh"), 0o755)
            r = subprocess.run(["sh", "-c", self.ex.filee_remove_steps()[0]["sh"]], capture_output=True, text=True,
                               env=dict(os.environ, HOME=d, XDG_DATA_HOME=data))
            self.assertNotEqual(r.returncode, 0)
            self.assertTrue(os.path.isdir(app))                                                           # left alone

    def test_it_is_in_the_registry_with_its_personal_data(self):
        entry = next(p for p in self.ex.PROGRAMS if p["id"] == "filee")
        self.assertEqual((entry["kind"], entry["group"]), ("filee", "tools"))
        self.assertEqual(entry["data"], ["~/.config/Filee", "~/.local/share/Filee"])


class Codex(unittest.TestCase):
    ex = Installer.m.extras
    TAG = {"tag_name": "rust-v9.9.9", "assets": [
        {"name": "codex-x86_64-unknown-linux-musl.tar.gz", "browser_download_url": "https://github.com/x/codex-x86_64-unknown-linux-musl.tar.gz", "size": 120 << 20, "digest": "sha256:" + "ab" * 32},
        {"name": "codex-aarch64-unknown-linux-musl.tar.gz", "browser_download_url": "https://github.com/x/codex-aarch64-unknown-linux-musl.tar.gz", "size": 110 << 20, "digest": "sha256:" + "cd" * 32},
        {"name": "codex-x86_64-unknown-linux-musl.zst", "browser_download_url": "https://github.com/x/z", "size": 80 << 20, "digest": "sha256:" + "ef" * 32}]}

    def release(self):
        return self.ex.codex_release(fetch=lambda url: self.TAG)

    def test_tag_prefix_and_the_package_for_this_cpu(self):
        rel = self.release()
        self.assertEqual((rel["tag"], rel["version"]), ("rust-v9.9.9", "9.9.9"))
        self.assertEqual(self.ex.codex_asset(rel, "x86_64")["sha256"], "ab" * 32)
        self.assertEqual(self.ex.codex_asset(rel, "aarch64")["cpu"], "aarch64")
        self.assertIsNone(self.ex.codex_asset(rel, "riscv64"))
        for a in rel["assets"].values():
            a["sha256"] = ""
        self.assertIsNone(self.ex.codex_asset(rel, "x86_64"))                      # no digest, no install

    def test_user_level_steps_with_the_gate_first(self):
        steps, info = self.ex.codex_steps(self.release(), "x86_64")
        self.assertEqual([x["root"] for x in steps], [False, False])
        self.assertLess(steps[0]["sh"].index("sha256sum -c"), steps[0]["sh"].index("mv "))
        self.assertIn("--proto '=https'", steps[0]["sh"])
        for st in steps:
            self.assertEqual(subprocess.run(["sh", "-n", "-c", st["sh"]], capture_output=True).returncode, 0)
        self.assertEqual((info["sha256"], info["source"]), ("ab" * 32, "github.com/openai/codex"))
        self.assertEqual(self.ex.codex_steps(self.release(), "i386")[0], [])

    def setup_case(self, d, binary="#!/bin/sh\necho codex-cli 9.9.9\n", extra_file=False, existing=None, marker=False):
        cache, bindir = os.path.join(d, "cache"), os.path.join(d, "home", ".local", "bin")
        mark = os.path.join(d, "home", ".local", "share", "linux-scripts", "codex.installed")
        src = os.path.join(d, "src")
        os.makedirs(src)
        os.makedirs(cache)
        with open(os.path.join(src, "codex-x86_64-unknown-linux-musl"), "w") as f:
            f.write(binary)
        os.chmod(os.path.join(src, "codex-x86_64-unknown-linux-musl"), 0o755)
        if extra_file:
            open(os.path.join(src, "surprise"), "w").write("x")
        tar = os.path.join(cache, "codex-x86_64-unknown-linux-musl.tar.gz")
        subprocess.run(["tar", "-czf", tar, "-C", src] + sorted(os.listdir(src)), check=True)
        if existing is not None:
            os.makedirs(bindir)
            with open(os.path.join(bindir, "codex"), "w") as f:
                f.write(existing)
        if marker:
            os.makedirs(os.path.dirname(mark))
            open(mark, "w").write("1.0.0\n")
        steps, _ = self.ex.codex_steps(self.release(), "x86_64", cache_dir=cache, bin_dir=bindir, marker=mark)
        r = subprocess.run(["sh", "-c", steps[1]["sh"]], capture_output=True, text=True)
        return r, tar, os.path.join(bindir, "codex"), mark

    def test_install_puts_the_binary_in_place_and_cleans_up(self):
        with tempfile.TemporaryDirectory() as d:
            r, tar, target, mark = self.setup_case(d)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertTrue(os.access(target, os.X_OK))
            self.assertEqual(open(mark).read().strip(), "9.9.9")
            self.assertFalse(os.path.exists(tar))                                   # the 120 MB download is removed
            self.assertIn("codex-cli 9.9.9", r.stdout)

    def test_upgrade_over_its_own_install_is_allowed(self):
        with tempfile.TemporaryDirectory() as d:
            r, tar, target, mark = self.setup_case(d, existing="#!/bin/sh\necho old\n", marker=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("9.9.9", subprocess.run([target, "--version"], capture_output=True, text=True).stdout)

    def test_a_codex_from_elsewhere_is_never_replaced(self):
        with tempfile.TemporaryDirectory() as d:
            r, tar, target, mark = self.setup_case(d, existing="#!/bin/sh\necho from-npm\n")
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("not installed by this installer", r.stderr)
            self.assertEqual(open(target).read(), "#!/bin/sh\necho from-npm\n")
            self.assertFalse(os.path.exists(mark))
            self.assertFalse(os.path.exists(tar))

    def test_wrong_contents_are_refused(self):
        with tempfile.TemporaryDirectory() as d:
            r, tar, target, mark = self.setup_case(d, extra_file=True)
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("does not look like Codex", r.stderr)
            self.assertFalse(os.path.exists(target))
        with tempfile.TemporaryDirectory() as d:
            r, tar, target, mark = self.setup_case(d, binary="#!/bin/sh\necho something else\n")
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("does not answer like Codex", r.stderr)
            self.assertFalse(os.path.exists(target))

    def test_removal_only_touches_what_this_installer_put_there(self):
        with tempfile.TemporaryDirectory() as d:
            bindir, mark = os.path.join(d, "bin"), os.path.join(d, "share", "codex.installed")
            os.makedirs(bindir)
            os.makedirs(os.path.dirname(mark))
            os.makedirs(os.path.join(d, ".codex"))
            target = os.path.join(bindir, "codex")
            open(target, "w").write("x")
            sh = self.ex.codex_remove_steps(bin_dir=bindir, marker=mark)[0]["sh"]
            r = subprocess.run(["sh", "-c", sh], capture_output=True, text=True)
            self.assertIn("another way", r.stdout)
            self.assertTrue(os.path.exists(target))                                 # no marker: not ours, untouched
            open(mark, "w").write("1\n")
            r = subprocess.run(["sh", "-c", sh], capture_output=True, text=True)
            self.assertFalse(os.path.exists(target) or os.path.exists(mark))
            self.assertIn("~/.codex", r.stdout)
            self.assertTrue(os.path.isdir(os.path.join(d, ".codex")))               # sign-in and history stay

    def test_version_and_update_check(self):
        ok = types.SimpleNamespace(returncode=0, stdout="codex-cli 0.166.0\n")
        with tempfile.TemporaryDirectory() as d:
            exe = os.path.join(d, "codex")
            open(exe, "w").write("x")
            self.assertEqual(self.ex.codex_version(run=lambda *a, **k: ok, path=exe), "0.166.0")
            self.assertIsNone(self.ex.codex_version(run=lambda *a, **k: types.SimpleNamespace(returncode=1, stdout=""), path=exe))
        self.assertIsNone(self.ex.codex_version(path="/nonexistent/codex"))
        found, failed = self.ex.outdated(installed=lambda p: None, codex=lambda: {"version": "0.170.0"}, codex_have=lambda: "0.166.0")
        self.assertEqual([(x["id"], x["installed"], x["latest"]) for x in found], [("codex", "0.166.0", "0.170.0")])
        found, failed = self.ex.outdated(installed=lambda p: None, codex=lambda: {"version": "0.166.0"}, codex_have=lambda: "0.166.0")
        self.assertEqual(found, [])
        found, failed = self.ex.outdated(installed=lambda p: None, codex=lambda: {"version": "9"}, codex_have=lambda: None)
        self.assertEqual((found, failed), ([], []))                                  # not installed: not asked about

    def test_registry_shortcut_opens_a_terminal_and_the_sign_in_folder_is_offered(self):
        entry = next(p for p in self.ex.PROGRAMS if p["id"] == "codex")
        self.assertEqual((entry["kind"], entry["group"], entry["data"]), ("codex", "dev", ["~/.codex"]))
        tool = next(x for x in Shortcuts.m.TOOLS if x["id"] == "codex")
        text = Shortcuts.m.entry_text(tool, "/home/u/.local/bin/codex")
        self.assertIn("Terminal=true", text)
        self.assertIn("Exec=/home/u/.local/bin/codex", text)
        other = Shortcuts.m.entry_text(next(x for x in Shortcuts.m.TOOLS if x["id"] == "filee"), "/x/filee")
        self.assertIn("Terminal=false", other)


class FlutterDart(unittest.TestCase):
    ex = Installer.m.extras
    MANIFEST = {"base_url": "https://storage.googleapis.com/flutter_infra_release/releases",
                "current_release": {"stable": "bbb", "beta": "ccc"},
                "releases": [{"hash": "aaa", "channel": "stable", "version": "1.0.0", "archive": "stable/linux/flutter_linux_1.0.0-stable.tar.xz", "sha256": "11" * 32},
                             {"hash": "bbb", "channel": "stable", "version": "9.9.9", "dart_sdk_version": "3.9.9", "dart_sdk_arch": "x64",
                              "archive": "stable/linux/flutter_linux_9.9.9-stable.tar.xz", "sha256": "ab" * 32},
                             {"hash": "bbb", "channel": "beta", "version": "9.9.9-beta", "archive": "beta/x.tar.xz", "sha256": "cd" * 32}]}

    def release(self, **kw):
        rel = self.ex.flutter_release(fetch=lambda url: self.MANIFEST, size=lambda url: 1600 << 20)
        return dict(rel, **kw)

    def test_the_current_stable_release_comes_from_googles_manifest(self):
        rel = self.release()
        self.assertEqual((rel["version"], rel["dart"], rel["sha256"]), ("9.9.9", "3.9.9", "ab" * 32))
        self.assertEqual(rel["url"], "https://storage.googleapis.com/flutter_infra_release/releases/stable/linux/flutter_linux_9.9.9-stable.tar.xz")
        self.assertEqual(rel["size"], 1600 << 20)
        self.assertEqual(self.ex.flutter_release(fetch=lambda u: self.MANIFEST, size=lambda u: 1 / 0)["size"], 0)   # size is only for the dialog

    def test_missing_prerequisites(self):
        have = {"curl", "git", "unzip"}
        self.assertEqual(self.ex.flutter_missing(which=lambda c: c in have, glu=True), ["xz", "zip"])
        self.assertEqual(self.ex.flutter_missing(which=lambda c: True, glu=False), ["GLU"])
        self.assertEqual(self.ex.flutter_missing(which=lambda c: True, glu=True), [])

    def test_prerequisite_names_cover_what_the_docs_list(self):
        for pm, names in self.ex.FLUTTER_PREREQ.items():
            self.assertEqual(len(names), 6, pm)                                  # curl git unzip xz zip + GLU
        self.assertEqual(self.ex.FLUTTER_PREREQ["apt-get"], ["curl", "git", "unzip", "xz-utils", "zip", "libglu1-mesa"])

    def test_plan_shapes(self):
        steps, info = self.ex.flutter_steps(self.release(), "x86_64", "apt-get", ["zip", "GLU"])
        self.assertEqual([x["root"] for x in steps], [True, False, False, False])
        self.assertIn("apt-get install -y curl git unzip xz-utils zip libglu1-mesa", steps[0]["sh"])
        self.assertEqual(info["prereq"], "curl git unzip xz-utils zip libglu1-mesa")
        steps, info = self.ex.flutter_steps(self.release(), "x86_64", "apt-get", [])
        self.assertEqual([x["root"] for x in steps], [False, False, False])         # nothing missing: no password prompt
        self.assertIsNone(info["prereq"])
        steps, info = self.ex.flutter_steps(self.release(), "x86_64", "dnf", ["zip"])
        self.assertIn("dnf install -y curl git unzip xz zip mesa-libGLU", steps[0]["sh"])
        steps, info = self.ex.flutter_steps(self.release(), "aarch64", "apt-get", [])
        self.assertEqual((steps, info["manual"]), ([], self.ex.FLUTTER_PAGE))        # Google ships no Linux ARM64 archive
        for st in self.ex.flutter_steps(self.release(), "x86_64", "apt-get", ["zip"])[0]:
            self.assertEqual(subprocess.run(["sh", "-n", "-c", st["sh"]], capture_output=True).returncode, 0)

    def test_the_hash_is_checked_before_the_unpack(self):
        steps, _ = self.ex.flutter_steps(self.release(), "x86_64", "apt-get", [])
        dl, inst = steps[1]["sh"], steps[2]["sh"]
        self.assertLess(dl.index("sha256sum -c"), dl.index("mv "))
        self.assertIn("--proto '=https'", dl)
        self.assertIn("ab" * 32, dl)
        self.assertIn("tar -xJf", inst)

    def test_not_enough_disk_space_stops_before_anything_is_downloaded(self):
        with mock.patch.object(self.ex, "FLUTTER_MIN_FREE_GB", 10 ** 9), tempfile.TemporaryDirectory() as d:
            steps, _ = self.ex.flutter_steps(self.release(), "x86_64", "apt-get", [], cache_dir=os.path.join(d, "c"), dev_dir=os.path.join(d, "dev"))
            r = subprocess.run(["sh", "-c", steps[0]["sh"]], capture_output=True, text=True)
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("Flutter needs about", r.stderr)

    def fake_sdk_archive(self, d, with_flutter=True):
        src = os.path.join(d, "src", "flutter", "bin")
        os.makedirs(src)
        if with_flutter:
            for c in ("flutter", "dart"):
                with open(os.path.join(src, c), "w") as f:
                    f.write(f'#!/bin/sh\necho "{c} 9.9.9 $*"\n')
                os.chmod(os.path.join(src, c), 0o755)
        else:
            open(os.path.join(src, "readme"), "w").write("x")
        cache = os.path.join(d, "cache")
        os.makedirs(cache)
        tar = os.path.join(cache, "flutter_linux_9.9.9-stable.tar.xz")
        subprocess.run(["tar", "-cJf", tar, "-C", os.path.join(d, "src"), "flutter"], check=True)
        return cache, tar

    def run_install(self, d, **kw):
        cache, tar = self.fake_sdk_archive(d, **kw)
        dev, binp = os.path.join(d, "dev"), os.path.join(d, "bin")
        steps, _ = self.ex.flutter_steps(self.release(), "x86_64", "apt-get", [], cache_dir=cache, dev_dir=dev, bin_dir=binp)
        fakebin = os.path.join(d, "fakebin")
        os.makedirs(fakebin, exist_ok=True)
        with open(os.path.join(fakebin, "code"), "w") as f:
            f.write(f'#!/bin/sh\necho "$*" >> {d}/code.log\n')
        os.chmod(os.path.join(fakebin, "code"), 0o755)
        env = dict(os.environ, PATH=fakebin + ":" + os.environ["PATH"])
        r = subprocess.run(["sh", "-c", steps[2]["sh"]], capture_output=True, text=True, env=env)
        return r, dev, binp, tar

    @unittest.skipUnless(shutil.which("xz"), "needs xz")
    def test_install_unpacks_links_runs_and_adds_the_vscode_extension(self):
        with tempfile.TemporaryDirectory() as d:
            r, dev, binp, tar = self.run_install(d)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(open(os.path.join(dev, "flutter", ".linux-scripts-flutter")).read().strip(), "9.9.9")
            for c in ("flutter", "dart"):
                self.assertEqual(os.readlink(os.path.join(binp, c)), os.path.join(dev, "flutter", "bin", c))
            self.assertIn("flutter 9.9.9 --version", r.stdout)
            self.assertEqual(open(os.path.join(d, "code.log")).read().strip(), "--install-extension Dart-Code.flutter")
            self.assertFalse(os.path.exists(tar))                                       # the 1.6 GB download is removed
            self.assertTrue(self.ex.flutter_installed(dev))
            self.assertEqual(self.ex.flutter_version(dev), "9.9.9")

    @unittest.skipUnless(shutil.which("xz"), "needs xz")
    def test_rerun_keeps_the_sdk_and_foreign_things_are_left_alone(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "bin"))
            os.makedirs(os.path.join(d, "dev", "flutter"))
            open(os.path.join(d, "dev", "flutter", "mine.txt"), "w").write("x")
            r, dev, binp, tar = self.run_install(d)
            self.assertNotEqual(r.returncode, 0)                                         # a flutter folder that is not ours
            self.assertIn("already exists and was not installed by this installer", r.stderr)
            self.assertTrue(os.path.exists(os.path.join(dev, "flutter", "mine.txt")))
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "bin"))
            open(os.path.join(d, "bin", "dart"), "w").write("#!/bin/sh\n")                 # someone's own dart
            r, dev, binp, tar = self.run_install(d)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertFalse(os.path.islink(os.path.join(binp, "dart")))                  # not overwritten
            self.assertIn("left alone", r.stderr)
            self.assertTrue(os.path.islink(os.path.join(binp, "flutter")))

    @unittest.skipUnless(shutil.which("xz"), "needs xz")
    def test_a_wrong_archive_installs_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            r, dev, binp, tar = self.run_install(d, with_flutter=False)
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("did not contain flutter/bin/flutter", r.stderr)
            self.assertFalse(os.path.exists(os.path.join(dev, "flutter")))

    @unittest.skipUnless(shutil.which("xz"), "needs xz")
    def test_removal_only_touches_what_carries_the_marker(self):
        with tempfile.TemporaryDirectory() as d:
            r, dev, binp, tar = self.run_install(d)
            os.symlink("/usr/bin/true", os.path.join(binp, "other"))
            steps = self.ex.flutter_remove_steps(dev_dir=dev, bin_dir=binp)
            self.assertEqual([x["root"] for x in steps], [False])
            r = subprocess.run(["sh", "-c", steps[0]["sh"]], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertFalse(os.path.exists(os.path.join(dev, "flutter")))
            self.assertFalse(os.path.lexists(os.path.join(binp, "flutter")) or os.path.lexists(os.path.join(binp, "dart")))
            self.assertTrue(os.path.lexists(os.path.join(binp, "other")))
            self.assertIn("kept", r.stdout)
        with tempfile.TemporaryDirectory() as d:                                          # not ours: refuse, change nothing
            os.makedirs(os.path.join(d, "dev", "flutter"))
            r = subprocess.run(["sh", "-c", self.ex.flutter_remove_steps(dev_dir=os.path.join(d, "dev"), bin_dir=d)[0]["sh"]], capture_output=True, text=True)
            self.assertIn("another way", r.stdout)
            self.assertTrue(os.path.isdir(os.path.join(d, "dev", "flutter")))

    def test_dart_recipe_shape(self):
        self.assertEqual(self.ex.dart_steps("dnf", "x86_64")[0], [])
        self.assertEqual(self.ex.dart_steps("apt-get", "i386")[0], [])
        steps, info = self.ex.dart_steps("apt-get", "amd64")
        sh = steps[0]["sh"]
        self.assertEqual(subprocess.run(["sh", "-n", "-c", sh], capture_output=True).returncode, 0)
        self.assertLess(sh.index("KEY FINGERPRINT MISMATCH"), sh.index("install -D -m644"))
        self.assertIn("--export EB4C1BFD4F042F6DDDCCEC917721F63BD38B4796", sh)          # only the checked key goes into the keyring
        self.assertTrue(sh.rstrip().endswith("apt-get install -y dart"))
        self.assertIn("apt-get purge -y dart", self.ex.dart_remove_steps("apt-get")[0]["sh"])
        self.assertEqual(self.ex.dart_remove_steps("dnf"), [])

    @unittest.skipUnless(shutil.which("gpg") and shutil.which("curl"), "needs gpg and curl")
    def test_only_the_trusted_key_reaches_the_keyring(self):
        with tempfile.TemporaryDirectory() as d:
            home = os.path.join(d, "gh")
            os.makedirs(home, mode=0o700)
            env = dict(os.environ, GNUPGHOME=home)
            for name in ("Trusted <t@t>", "Intruder <i@i>"):
                subprocess.run(["gpg", "--batch", "--passphrase", "", "--quick-generate-key", name, "rsa2048", "sign", "never"],
                               env=env, capture_output=True, check=True)
            both = subprocess.run(["gpg", "--armor", "--export"], env=env, capture_output=True, check=True).stdout
            keyfile = os.path.join(d, "all.pub")
            open(keyfile, "wb").write(both)
            listing = subprocess.run(["gpg", "--with-colons", "--list-keys"], env=env, capture_output=True, text=True).stdout
            fprs = [ln.split(":")[9] for ln in listing.splitlines() if ln.startswith("fpr")]
            fakebin = os.path.join(d, "fb")
            os.makedirs(fakebin)
            open(os.path.join(fakebin, "dpkg"), "w").write('#!/bin/sh\necho amd64\n')
            os.chmod(os.path.join(fakebin, "dpkg"), 0o755)
            keyring, lst = os.path.join(d, "ring.gpg"), os.path.join(d, "dart.list")

            def run(expected):
                sh = self.ex.dart_steps("apt-get", "amd64", proto="=file", keyring=keyring, listfile=lst, fpr=expected, url="file://" + keyfile)[0][0]["sh"]
                head = "\n".join(ln for ln in sh.splitlines() if not ln.startswith("apt-get"))
                return subprocess.run(["sh", "-c", head], capture_output=True, text=True, env=dict(os.environ, PATH=fakebin + ":" + os.environ["PATH"]))
            r = run(fprs[0])
            self.assertEqual(r.returncode, 0, r.stderr)
            shown = subprocess.run(["gpg", "--show-keys", "--with-colons", keyring], capture_output=True, text=True).stdout
            self.assertIn(fprs[0], shown)
            self.assertNotIn(fprs[1], shown)                                              # the other key in the file is NOT trusted
            self.assertIn("signed-by=" + keyring, open(lst).read())
            os.remove(keyring)
            os.remove(lst)
            bad = run("0" * 40)
            self.assertNotEqual(bad.returncode, 0)
            self.assertIn("KEY FINGERPRINT MISMATCH", bad.stderr)
            self.assertFalse(os.path.exists(keyring) or os.path.exists(lst))

    def test_registry(self):
        ids = {p["id"]: p for p in self.ex.PROGRAMS}
        self.assertEqual((ids["flutter"]["kind"], ids["dart"]["kind"]), ("flutter", "dart"))
        self.assertIn("~/.pub-cache", ids["flutter"]["data"])


class RetryOnNetwork(unittest.TestCase):
    script = os.path.join(ROOT, "tests", "retry-on-network.sh")

    def run_flaky(self, d, output, fail_times, rc=1):
        """A command that prints `output` and exits `rc` the first `fail_times` times, then succeeds. -> (result, number of runs)."""
        counter = os.path.join(d, "n")
        cmd = os.path.join(d, "cmd.sh")
        with open(cmd, "w") as f:
            f.write(f'#!/bin/sh\nn=$(cat {counter} 2>/dev/null || echo 0); n=$((n+1)); echo $n > {counter}\n'
                    f'if [ $n -le {fail_times} ]; then echo "{output}"; exit {rc}; fi\necho fine\n')
        os.chmod(cmd, 0o755)
        r = subprocess.run(["bash", self.script, cmd], capture_output=True, text=True, env=dict(os.environ, RETRY_DELAY="0"))
        return r, int(open(counter).read())

    @unittest.skipUnless(shutil.which("bash"), "needs bash")
    def test_a_mirror_hiccup_is_retried_and_then_passes(self):
        for text in ("W: Some index files failed to download. They have been ignored", "E: Unable to fetch some archives, maybe run apt-get update",
                     "Err:5 https://mirror/x InRelease", "curl: (28) Operation timed out", "fatal: early EOF", "Hash Sum mismatch",
                     "FAIL apt item lists qgis-common and its origin  [http://deb.debian.org/debian]",
                     "FAIL qgis candidate comes from qgis.org  [Candidate: 3.40.6+dfsg-1]"):
            with tempfile.TemporaryDirectory() as d:
                r, runs = self.run_flaky(d, text, 2)
                self.assertEqual((r.returncode, runs), (0, 3), text)
                self.assertIn("network problem on attempt 1", r.stdout)

    @unittest.skipUnless(shutil.which("bash"), "needs bash")
    def test_a_real_failure_is_reported_at_once(self):
        with tempfile.TemporaryDirectory() as d:
            r, runs = self.run_flaky(d, "FAIL unit tests: expected 3 got 4", 5, rc=7)
            self.assertEqual((r.returncode, runs), (7, 1))                                # no retry, the original exit code

    @unittest.skipUnless(shutil.which("bash"), "needs bash")
    def test_a_persistent_network_problem_stops_after_four_tries(self):
        with tempfile.TemporaryDirectory() as d:
            r, runs = self.run_flaky(d, "Temporary failure resolving 'deb.debian.org'", 99, rc=100)
            self.assertEqual((r.returncode, runs), (100, 4))

    @unittest.skipUnless(shutil.which("bash"), "needs bash")
    def test_success_runs_once(self):
        with tempfile.TemporaryDirectory() as d:
            r, runs = self.run_flaky(d, "x", 0)
            self.assertEqual((r.returncode, runs), (0, 1))

    def test_every_container_script_wraps_each_docker_run(self):
        import re
        for name in ("run-qgis-containers.sh", "run-distros.sh", "run-recipes-containers.sh", "run-qr-decode.sh", "run-real-install.sh",
                     "run-gis-names.sh", "run-hotspot-uplink.sh"):
            with open(os.path.join(ROOT, "tests", name)) as f:
                lines = [ln for ln in f.read().splitlines() if re.search(r"\bdocker run\b", ln) and not ln.lstrip().startswith("#")]
            self.assertTrue(lines, name)
            for ln in lines:
                self.assertIn("retry-on-network.sh", ln, f"{name}: {ln.strip()[:80]}")


class ClaudeDesktop(unittest.TestCase):
    ex = Installer.m.extras

    def test_only_debian_based_x86_64_or_arm64_get_a_plan(self):
        for arch in ("amd64", "arm64", "x86_64", "aarch64"):
            steps, info = self.ex.claude_steps("apt-get", arch)
            self.assertEqual([x["root"] for x in steps], [True], arch)
        for pm, arch in (("dnf", "x86_64"), ("pacman", "x86_64"), ("", "amd64"), ("apt-get", "armv7l"), ("apt-get", "i386")):
            steps, info = self.ex.claude_steps(pm, arch)
            self.assertEqual(steps, [], (pm, arch))
            self.assertEqual(info["manual"], self.ex.CLAUDE_PAGE)

    def test_script_follows_the_vendor_instructions(self):
        steps, info = self.ex.claude_steps("apt-get", "amd64")
        sh = steps[0]["sh"]
        self.assertEqual(subprocess.run(["sh", "-n", "-c", sh], capture_output=True).returncode, 0)
        self.assertIn("https://downloads.claude.ai/claude-desktop/key.asc", sh)
        self.assertIn("31DDDE24DDFAB679F42D7BD2BAA929FF1A7ECACE", sh)
        self.assertIn("--proto '=https'", sh)
        self.assertLess(sh.index("KEY FINGERPRINT MISMATCH"), sh.index("install -D -m644"))         # gate before anything is written
        self.assertIn("deb [arch=amd64,arm64 signed-by=/usr/share/keyrings/claude-desktop-archive-keyring.asc] "
                      "https://downloads.claude.ai/claude-desktop/apt/stable stable main", sh)
        self.assertIn("/etc/apt/sources.list.d/claude-desktop.list", sh)
        self.assertTrue(sh.rstrip().endswith("apt-get install -y claude-desktop"))
        self.assertIn("apt-get purge -y claude-desktop", self.ex.claude_remove_steps("apt-get")[0]["sh"])
        self.assertEqual(self.ex.claude_remove_steps("dnf"), [])
        self.assertTrue(self.ex.claude_installed(which=lambda c: "/usr/bin/claude-desktop"))
        self.assertFalse(self.ex.claude_installed(which=lambda c: None))

    @unittest.skipUnless(shutil.which("gpg") and shutil.which("curl") and shutil.which("awk"), "needs gpg, curl and awk")
    def test_the_fingerprint_gate_really_works(self):
        with tempfile.TemporaryDirectory() as d:
            home = os.path.join(d, "gh")
            os.makedirs(home, mode=0o700)
            env = dict(os.environ, GNUPGHOME=home)
            subprocess.run(["gpg", "--batch", "--passphrase", "", "--quick-generate-key", "Test <t@t>", "rsa2048", "sign", "never"],
                           env=env, capture_output=True, check=True)
            armored = subprocess.run(["gpg", "--armor", "--export"], env=env, capture_output=True, check=True).stdout
            key = os.path.join(d, "key.asc")
            with open(key, "wb") as f:
                f.write(armored)
            fpr = subprocess.run(["gpg", "--with-colons", "--list-keys"], env=env, capture_output=True, text=True).stdout
            fpr = next(ln.split(":")[9] for ln in fpr.splitlines() if ln.startswith("fpr"))
            keyring, listfile = os.path.join(d, "ring.asc"), os.path.join(d, "x.list")

            def run(expected):
                sh = self.ex.claude_steps("apt-get", "amd64", proto="=file", keyring=keyring, listfile=listfile,
                                          fpr=expected, url="file://" + key)[0][0]["sh"]
                # keep only the key / fingerprint / repository part: there is no apt in a unit test
                head = []
                for ln in sh.splitlines():
                    if ln == "apt-get update":
                        break
                    if not ln.startswith("apt-get install"):
                        head.append(ln)
                head = "\n".join(head)
                return subprocess.run(["sh", "-c", head], capture_output=True, text=True)
            ok = run(fpr)
            self.assertEqual(ok.returncode, 0, ok.stderr)
            self.assertIn("Key fingerprint OK", ok.stdout)
            self.assertTrue(os.path.exists(keyring) and os.path.exists(listfile))
            os.remove(keyring)
            os.remove(listfile)
            bad = run("0" * 40)                                                   # a key that is not the published one
            self.assertNotEqual(bad.returncode, 0)
            self.assertIn("KEY FINGERPRINT MISMATCH", bad.stderr)
            self.assertFalse(os.path.exists(keyring) or os.path.exists(listfile))   # nothing written

    def test_window_explains_the_key_check_and_runs_nothing_when_declined(self):
        m = Installer.m
        saved = {k: getattr(m, k) for k in ("detect_pm", "elevate", "LANG")}
        saved_mb = m.messagebox
        asked, infos = [], []
        try:
            m.LANG = "en"
            m.detect_pm = lambda: "apt-get"
            m.elevate = lambda c, **k: ["pkexec"] + list(c)
            answers = [False, True]
            m.messagebox = types.SimpleNamespace(askyesno=lambda t_, msg: asked.append(msg) or answers.pop(0),
                                                 showinfo=lambda *a: infos.append(a[1]), showwarning=lambda *a: None)
            with mock.patch("platform.machine", return_value="x86_64"):
                self.assertIsNone(m.App.claude_jobs(object(), "install"))
                jobs = m.App.claude_jobs(object(), "install")
            self.assertIn("31DDDE24DDFAB679F42D7BD2BAA929FF1A7ECACE", asked[0])
            self.assertIn("kvm", asked[0])                                         # the Cowork note from the vendor page
            self.assertEqual(jobs[0][:3], ["pkexec", "sh", "-c"])
            m.detect_pm = lambda: "dnf"
            with mock.patch("platform.machine", return_value="x86_64"):
                self.assertIsNone(m.App.claude_jobs(object(), "install"))
            self.assertIn("code.claude.com", infos[-1])                           # other systems: the vendor's page
        finally:
            for k, v in saved.items():
                setattr(m, k, v)
            m.messagebox = saved_mb


class UpdateWindow(unittest.TestCase):
    m = Installer.m

    def test_banner_only_when_there_is_news(self):
        b = self.m.banner_for
        self.assertEqual(b({"mode": "git", "behind": 3}, {}, 100), ("behind", 3))
        self.assertIsNone(b({"mode": "git", "behind": 0}, {}, 100))
        self.assertIsNone(b({"mode": "error", "error": "offline"}, {}, 100))
        self.assertIsNone(b(None, {}, 100))
        self.assertEqual(b({"mode": "adopt"}, {}, 100), ("plain", None))                    # a copied folder is told about it
        self.assertIsNone(b({"mode": "adopt"}, {"update_snooze_until": 500}, 100))          # ... until "Later" runs out
        self.assertEqual(b({"mode": "adopt"}, {"update_snooze_until": 50}, 100), ("plain", None))

    def test_only_programs_installed_for_the_user_are_reinstalled(self):
        tools = [{"id": "a"}, {"id": "b"}, {"id": "c"}]
        where = {"a": {"user"}, "b": {"system"}, "c": {"user", "system"}}
        self.assertEqual(self.m.reinstall_ids(tools, lambda x: where[x["id"]]), ["a", "c"])
        self.assertEqual(self.m.reinstall_ids(tools, lambda x: set()), [])

    def test_update_flow_updates_reinstalls_then_restarts(self):
        m = self.m
        calls = {"order": [], "said": []}
        saved = {k: getattr(m, k) for k in ("run_command", "installed_where")}
        saved_up = (m.updater.update, m.updater.adopt)
        try:
            m.updater.update = lambda root, **k: calls["order"].append("update") or (True, "Updating abc..def")
            m.updater.adopt = lambda root, **k: calls["order"].append("adopt") or (True, "connected")
            m.installed_where = lambda tool: {"user"} if tool["id"] in ("usb-eject", "printhub") else set()
            m.run_command = lambda cmd, on_line: calls["order"].append(("reinstall", cmd[-2:])) or 0
            app = types.SimpleNamespace(ui=lambda fn, *a: fn(*a), say=lambda text: calls["said"].append(text),
                                        restart=lambda: calls["order"].append("restart"),
                                        update_failed=lambda msg: calls["order"].append(("failed", msg)))
            m.App.do_update(app, {"mode": "git"}, True)
            self.assertEqual(calls["order"][0], "update")
            self.assertEqual(calls["order"][1], ("reinstall", ["usb-eject", "printhub"]))   # only what was installed
            self.assertEqual(calls["order"][-1], "restart")
            calls["order"].clear()
            m.App.do_update(app, {"mode": "adopt"}, False)                                   # plain copy, no reinstall asked
            self.assertEqual(calls["order"], ["adopt", "restart"])
            calls["order"].clear()
            m.updater.update = lambda root, **k: (False, "files were changed here, update refused: install.sh")
            m.App.do_update(app, {"mode": "git"}, True)
            self.assertEqual(calls["order"], [("failed", "files were changed here, update refused: install.sh")])   # no restart
        finally:
            for k, v in saved.items():
                setattr(m, k, v)
            m.updater.update, m.updater.adopt = saved_up


class Brave(unittest.TestCase):
    ex = Installer.m.extras
    fx = os.path.join(ROOT, "tests", "fixtures", "brave-install.sh")             # the vendor's script, BSD-3-Clause, as served

    def fake_opener(self, body, url="https://dl.brave.com/install.sh"):
        import io
        class R(io.BytesIO):
            def geturl(self_inner):
                return url
            def __enter__(self_inner):
                return self_inner
            def __exit__(self_inner, *a):
                return False
        return lambda req, timeout=None: R(body)

    def test_fetch_accepts_the_real_script_and_reports_its_hash(self):
        import hashlib
        with open(self.fx, "rb") as f:
            raw = f.read()
        info = self.ex.brave_fetch_script(opener=self.fake_opener(raw))
        self.assertEqual(info["sha256"], hashlib.sha256(raw).hexdigest())
        self.assertEqual(info["bytes"], len(raw))
        self.assertTrue(info["text"].startswith("#!/bin/sh"))
        self.assertIn("brave-browser", info["text"])

    def test_fetch_refuses_anything_else(self):
        bad = {"an HTML error page": b"<!doctype html><html>404 not found brave</html>",
               "an empty answer": b"",
               "a script that is not Brave's": b"#!/bin/sh\necho hello\n",
               "something huge": b"#!/bin/sh\n# brave\n" + b"x" * (self.ex.BRAVE_MAX_BYTES + 10)}
        for what, body in bad.items():
            with self.assertRaises(ValueError, msg=what):
                self.ex.brave_fetch_script(opener=self.fake_opener(body))
        with self.assertRaises(ValueError):                                        # redirected to plain http
            self.ex.brave_fetch_script(opener=self.fake_opener(b"#!/bin/sh\n# brave\n", url="http://evil.example/x.sh"))

    def test_the_vendor_script_really_parses_and_does_what_we_describe(self):
        self.assertEqual(subprocess.run(["sh", "-n", self.fx], capture_output=True).returncode, 0)
        with open(self.fx) as f:
            text = f.read()
        for needle in ("brave-browser-apt-", "apt-get install -y", "dnf", "zypper", "/usr/share/keyrings/", "/etc/apt/sources.list.d/"):
            self.assertIn(needle, text)                                            # repository + key + package, as the window says
        self.assertNotIn("curl | sh", text.replace(" ", ""))

    def test_steps_run_as_administrator_then_delete_the_script(self):
        steps = self.ex.brave_steps("/home/u/.cache/linux-scripts/downloads/brave install.sh")
        self.assertEqual([x["root"] for x in steps], [True, False])
        self.assertIn("sh '/home/u/.cache/linux-scripts/downloads/brave install.sh'", steps[0]["sh"])      # quoted
        self.assertIn("rm -f", steps[1]["sh"])
        for st in steps:
            self.assertEqual(subprocess.run(["sh", "-n", "-c", st["sh"]], capture_output=True).returncode, 0)

    def test_remove_steps(self):
        apt = self.ex.brave_remove_steps("apt-get")[0]["sh"]
        self.assertIn("apt-get purge -y brave-browser", apt)
        self.assertIn("brave-browser-release.sources", apt)                         # the repository the script added
        self.assertIn("brave-browser-archive-keyring.gpg", apt)
        self.assertIn("dnf remove -y brave-browser", self.ex.brave_remove_steps("dnf")[0]["sh"])
        self.assertEqual(self.ex.brave_remove_steps("unknown"), [])
        self.assertTrue(self.ex.brave_installed(which=lambda c: "/usr/bin/brave-browser" if c == "brave-browser" else None))
        self.assertFalse(self.ex.brave_installed(which=lambda c: None))

    def test_window_shows_the_script_and_runs_nothing_when_declined(self):
        m = Installer.m
        with open(self.fx, "rb") as f:
            raw = f.read()
        info = self.ex.brave_fetch_script(opener=self.fake_opener(raw))
        saved = {k: getattr(m, k) for k in ("detect_pm", "elevate")}
        saved_fetch, saved_mb = m.extras.brave_fetch_script, m.messagebox
        shown = []
        try:
            m.detect_pm = lambda: "apt-get"
            m.elevate = lambda c, **k: ["pkexec"] + list(c)
            m.extras.brave_fetch_script = lambda *a, **k: info
            m.messagebox = types.SimpleNamespace(showinfo=lambda *a: None, showwarning=lambda *a: shown.append(a[1]))
            app = types.SimpleNamespace(lbl_status=types.SimpleNamespace(config=lambda **k: None), update_idletasks=lambda: None,
                                        confirm_script=lambda i: shown.append(i["sha256"]) or False)
            self.assertIsNone(m.App.brave_jobs(app, "install"))                    # shown, declined -> nothing runs
            self.assertEqual(shown, [info["sha256"]])
            app.confirm_script = lambda i: True
            with mock.patch("os.path.expanduser", return_value=tempfile.mkdtemp()):
                jobs = m.App.brave_jobs(app, "install")
            self.assertEqual(jobs[0][:3], ["pkexec", "sh", "-c"])                  # administrator, one password prompt
            written = jobs[0][3].split("sh ", 1)[1].strip().strip("'")
            with open(written) as f:
                self.assertEqual(f.read(), info["text"])                           # exactly the text the user saw
            m.extras.brave_fetch_script = lambda *a, **k: (_ for _ in ()).throw(OSError("offline"))
            self.assertIsNone(m.App.brave_jobs(app, "install"))                    # offline: a message, nothing runs
            self.assertIn("offline", shown[-1])
        finally:
            for k, v in saved.items():
                setattr(m, k, v)
            m.extras.brave_fetch_script, m.messagebox = saved_fetch, saved_mb


class PackagePrograms(unittest.TestCase):
    @staticmethod
    def cli(app_id):
        return any(p["id"] == app_id and p.get("cli") for p in Installer.m.extras.PROGRAMS)

    ex = Installer.m.extras

    def test_everyday_cli_tools_use_the_right_package_names(self):
        for app, per_pm in {"git": {}, "curl": {}, "htop": {}, "net-tools": {}, "vim": {"dnf": "vim-enhanced"}}.items():
            for pm in ("apt-get", "dnf", "pacman", "zypper", "apk"):
                self.assertEqual(self.ex.package_name(app, pm), per_pm.get(pm, app), (app, pm))
        self.assertIn("apt-get install -y net-tools\n", self.ex.package_steps("net-tools", "apt-get")[0]["sh"])
        self.assertIn("dnf install -y vim-enhanced\n", self.ex.package_steps("vim", "dnf")[0]["sh"])

    def test_steps_per_package_manager_and_names(self):
        want = {"apt-get": "apt-get install -y {}", "dnf": "dnf install -y {}", "pacman": "pacman -S --noconfirm {}",
                "zypper": "zypper --non-interactive install {}", "apk": "apk add {}"}
        for app in ("brasero", "xfburn", "k3b"):
            for pm, cmd in want.items():
                steps = self.ex.package_steps(app, pm)
                self.assertEqual([x["root"] for x in steps], [True], (app, pm))
                self.assertIn(cmd.format(app) + "\n", steps[0]["sh"])
                self.assertEqual(subprocess.run(["sh", "-n", "-c", steps[0]["sh"]], capture_output=True).returncode, 0)
                self.assertEqual(self.ex.package_name(app, pm), app)
        self.assertEqual(set(self.ex.PACKAGE_APPS), {"brasero", "xfburn", "k3b", "unrar", "git", "curl", "vim", "htop", "net-tools"})
        self.assertEqual({x["id"] for x in Installer.m.EXTRAS}, set(self.ex.PACKAGE_APPS) | {"etcher", "brave", "claude", "vscode", "virtualbox", "filee", "ventoy", "android-studio", "tern", "raven", "codex", "flutter", "flutter-linux", "dart", "discord"} | set(self.ex.GITHUB_APPS))   # window and logic agree
        self.assertEqual({x["id"] for x in Shortcuts.m.TOOLS} >= {i for i in self.ex.PACKAGE_APPS if not PackagePrograms.cli(i)}, True)       # and shortcuts know them
        self.assertIn("apt-get purge -y brasero", self.ex.package_steps("brasero", "apt-get", remove=True)[0]["sh"])
        self.assertIn("pacman -R --noconfirm brasero", self.ex.package_steps("brasero", "pacman", remove=True)[0]["sh"])
        self.assertEqual(self.ex.package_steps("brasero", "unknown-pm"), [])
        self.assertEqual(self.ex.package_steps("brasero", ""), [])

    def test_installed_means_the_command_is_on_the_path(self):
        self.assertTrue(self.ex.package_installed("brasero", which=lambda c: "/usr/bin/" + c))
        self.assertFalse(self.ex.package_installed("brasero", which=lambda c: None))

    def test_window_asks_then_installs_with_administrator_rights(self):
        m = Installer.m
        asked = []
        saved = {k: getattr(m, k) for k in ("detect_pm", "elevate", "LANG")}
        saved_mb = m.messagebox
        try:
            m.LANG = "en"                          # the user's saved language must not change the assertions
            m.detect_pm = lambda: "apt-get"
            m.elevate = lambda c, **k: ["pkexec"] + list(c)
            answers = [True, False]
            m.messagebox = types.SimpleNamespace(askyesno=lambda t_, msg: asked.append(msg) or answers.pop(0),
                                                 showinfo=lambda *a: asked.append(a[1]), showwarning=lambda *a: None)
            jobs = m.App.package_jobs(object(), "install", "brasero")
            self.assertEqual(jobs[0][:3], ["pkexec", "sh", "-c"])
            self.assertIn("apt-get install -y brasero", jobs[0][3])
            self.assertIn("Package: brasero  (apt-get)", asked[0])
            self.assertIsNone(m.App.package_jobs(object(), "install", "brasero"))          # "no" -> nothing runs
            m.detect_pm = lambda: "unknown-pm"
            self.assertIsNone(m.App.package_jobs(object(), "install", "brasero"))          # unknown manager -> a message
            self.assertIn("No known Brasero package", asked[-1])
            m.detect_pm = lambda: "apt-get"
            removal = m.App.package_jobs(object(), "uninstall", "brasero")                 # removal is confirmed by the window
            self.assertIn("apt-get purge -y brasero", removal[0][3])
        finally:
            for k, v in saved.items():
                setattr(m, k, v)
            m.messagebox = saved_mb


class Usb(unittest.TestCase):
    m = load("usb-eject/usb-eject-gui.py")

    def test_mountpoints(self):
        self.assertEqual(self.m.mountpoints({"mountpoints": [None, "/mnt/a"]}), ["/mnt/a"])
        self.assertEqual(self.m.mountpoints({"mountpoint": "/x"}), ["/x"])
        self.assertEqual(self.m.mountpoints({}), [])

    def test_find_blockers_sees_cwd_and_open_file(self):
        import subprocess
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, "data.txt")
            open(f, "w").close()
            a = subprocess.Popen(["sleep", "30"], cwd=d)                       # holds the folder as cwd
            b = subprocess.Popen(["sh", "-c", f"exec 3<{f}; exec sleep 30"])       # holds a file open
            try:
                import time
                time.sleep(0.5)
                rows = {r[0]: r for r in self.m.find_blockers([d])}
                self.assertEqual(rows[a.pid][3], "cwd")
                self.assertEqual(rows[b.pid][3], "open")
                self.assertTrue(rows[b.pid][4].endswith("data.txt"))
                self.assertIn("PID", self.m.describe_blockers([d]))
            finally:
                a.kill(); b.kill(); a.wait(); b.wait()
            self.assertEqual(self.m.find_blockers([d]), [])                    # nobody left


class AptCdrom(unittest.TestCase):
    """common/aptcdrom.sh: the Debian installation-disc source is found and, only with a yes / the option, commented out."""
    DISC = "deb cdrom:[Debian GNU/Linux 13.8.0 _Trixie_ - Official amd64 DVD Binary-1 with firmware]/ trixie main\n"
    NET = "deb http://deb.debian.org/debian trixie main\n"
    SEC = "deb http://security.debian.org/debian-security trixie-security main\n"

    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d)
        self.apt = os.path.join(self.d, "apt")
        os.makedirs(os.path.join(self.apt, "sources.list.d"))
        os.makedirs(os.path.join(self.d, "bin"))
        fake = os.path.join(self.d, "bin", "apt-get")
        with open(fake, "w") as f:
            f.write("#!/bin/sh\nexit 0\n")
        os.chmod(fake, 0o755)
        self.env = dict(os.environ, LS_APT_DIR=self.apt, PATH=os.path.join(self.d, "bin") + os.pathsep + os.environ["PATH"])
        self.list = os.path.join(self.apt, "sources.list")

    def write(self, text):
        with open(self.list, "w") as f:
            f.write(text)

    def read(self, path=None):
        with open(path or self.list) as f:
            return f.read()

    def install(self, *args):
        return subprocess.run(["bash", os.path.join(ROOT, "install.sh"), *args], env=self.env, capture_output=True, text=True, stdin=subprocess.DEVNULL)

    def test_the_option_comments_out_only_the_disc_lines_and_keeps_a_copy(self):
        original = "# deb cdrom:[old]/ x main\n" + self.DISC + "deb [trusted=yes] cdrom:[two]/ trixie main\n" + self.NET + self.SEC
        self.write(original)
        r = self.install("--fix-apt-cdrom")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        lines = self.read().splitlines()
        self.assertEqual(lines[0], "# deb cdrom:[old]/ x main")
        self.assertTrue(lines[1].startswith("# disabled by linux-scripts: deb cdrom:["))
        self.assertTrue(lines[2].startswith("# disabled by linux-scripts: deb [trusted=yes] cdrom:"))
        self.assertEqual(lines[3:], [self.NET.strip(), self.SEC.strip()])
        self.assertEqual(self.read(self.list + ".linux-scripts.bak"), original)
        again = self.install("--fix-apt-cdrom")
        self.assertIn("nothing to do", again.stdout)
        self.assertEqual(self.read(self.list + ".linux-scripts.bak"), original)

    def test_without_a_yes_or_the_option_nothing_changes(self):
        self.write(self.DISC + self.NET)
        for args in (("--prefix", os.path.join(self.d, "p"), "usb-eject"), ("--dry-run", "--fix-apt-cdrom")):
            r = self.install(*args)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn("deb cdrom:", r.stdout)
            self.assertEqual(self.read(), self.DISC + self.NET)
        self.assertNotIn("deb cdrom:", self.install("--prefix", os.path.join(self.d, "p"), "--uninstall", "usb-eject").stdout)

    def test_the_only_source_is_never_switched_off(self):
        self.write(self.DISC + self.SEC)                                          # security updates alone are not a mirror
        r = self.install("--fix-apt-cdrom")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("No network package source", r.stdout)
        self.assertEqual(self.read(), self.DISC + self.SEC)
        with open(os.path.join(self.apt, "sources.list.d", "debian.sources"), "w") as f:
            f.write("Types: deb\nURIs: http://deb.debian.org/debian\nSuites: trixie\nComponents: main\n")
        self.assertEqual(self.install("--fix-apt-cdrom").returncode, 0)
        self.assertIn("# disabled by linux-scripts:", self.read())

    def test_start_sh_asks_and_remembers_a_no(self):
        self.write(self.DISC + self.NET)
        script = ('. "%s/common/aptcdrom.sh"; root="%s"; log="%s/log"; say() { echo "SAY $1"; }; ask() { echo ASKED; return $ANSWER; }; '
                  % (ROOT, ROOT, self.d))
        with open(os.path.join(ROOT, "installer", "start.sh")) as f:
            src = f.read()
        funcs = src[src.index("# Run a fixed script as administrator"):src.index("# python3 and tkinter are all the window needs.")]

        def run(answer, call="check_apt_cdrom"):
            env = dict(self.env, ANSWER=str(answer), DISPLAY="", WAYLAND_DISPLAY="")
            if os.getuid() != 0:                                                  # the temporary folder is ours: no real sudo
                with open(os.path.join(self.d, "bin", "sudo"), "w") as f:
                    f.write('#!/bin/sh\nexec "$@"\n')
                os.chmod(os.path.join(self.d, "bin", "sudo"), 0o755)
            return subprocess.run(["sh", "-c", "set -u; " + script + funcs + call], env=env, capture_output=True, text=True).stdout

        self.assertIn("ASKED", run(1))
        self.assertEqual(self.read(), self.DISC + self.NET)
        self.assertNotIn("ASKED", run(0))                                         # the "no" is remembered ...
        self.assertIn("ASKED", run(0, "check_apt_cdrom needed"))                  # ... except when packages must be installed
        self.assertIn("# disabled by linux-scripts: deb cdrom:", self.read())


if __name__ == "__main__":
    unittest.main(verbosity=1)
