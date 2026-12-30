"""Printer backup and restore: what is saved, what a restore refuses, and the commands it runs (all faked)."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from printhub import backup  # noqa: E402

PPD = b'*PPD-Adobe: "4.3"\n*cupsFilter: "application/vnd.cups-raster 0 /opt/epson/filter/wrapper"\n'
URI = "usb://EPSON/L1250%20Series?serial=ABC123"
USER = {"Office": (("PageSize", "A4"),)}


class Fake:
    def __init__(self, queues="", added=""):
        self.queues, self.added, self.ran = queues, added, []

    def __call__(self, argv, timeout=60):
        self.ran.append(argv)
        if argv[:2] == ["lpstat", "-v"]:
            return 0, self.queues
        if argv[:2] == ["lpstat", "-d"]:
            return 0, "system default destination: Office\n"
        if argv[:2] == ["lpstat", "-l"]:
            return 0, "printer Office is idle.\n\tDescription: Epson in room 2\n\tLocation: Room 2\n"
        if argv[0] == "dpkg":
            return 0, "epson-driver: " + argv[2] + "\n"
        return 0, self.added


class BackupTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = os.path.join(folder.name, "room2.printers")
        fake = Fake(f"device for Office: {URI}\ndevice for Auto: ipps://localhost:631/printers/Office\n")
        real = backup.filter_path
        backup.filter_path = lambda program, exists=None: program
        try:
            self.printers = backup.collect(fake, lambda n: PPD, lambda: USER, lambda n: "/usr/bin/dpkg" if n == "dpkg" else None)
        finally:
            backup.filter_path = real
        backup.save(self.printers, self.path, machine=lambda: "here")

    def plan(self, queues="", present=True, machine="here"):
        return backup.plan(self.path, Fake(queues), exists=lambda p: present, machine=lambda: machine)

    def test_saves_the_setup_and_names_the_driver_package(self):
        p = self.printers[0]
        self.assertEqual((p.name, p.uri, p.info, p.location, p.default), ("Office", URI, "Epson in room 2", "Room 2", True))
        self.assertEqual(p.packages, ("epson-driver",))
        self.assertEqual(backup.load(self.path)[1], self.printers)

    def test_serial_is_kept_here_and_dropped_elsewhere(self):
        self.assertEqual(self.plan()[0].printer.uri, URI)
        self.assertEqual(self.plan(machine="classroom")[0].printer.uri, "usb://EPSON/L1250%20Series")

    def test_existing_printer_and_missing_driver_are_left_alone(self):
        self.assertEqual(self.plan("device for office: ipp://x/y\n")[0].problem, "bk_exists")
        item = self.plan(present=False)[0]
        self.assertEqual((item.problem, item.missing), ("bk_no_driver", ("/opt/epson/filter/wrapper",)))
        self.assertEqual(backup.restore([item], Fake(), member=lambda: True), [])

    def rewrite(self, ppd=PPD, **changes):
        with zipfile.ZipFile(self.path) as z:
            data = json.loads(z.read("printers.json"))
        data["printers"][0].update(changes)
        with zipfile.ZipFile(self.path, "w") as z:
            z.writestr("printers.json", json.dumps(data))
            z.writestr("0.ppd", ppd)

    def test_a_hostile_file_is_refused(self):
        for changes in ({"name": "-x"}, {"name": "a b"}, {"uri": "file:///etc/passwd"}, {"uri": "ipp://x/ y"}):
            self.rewrite(**changes)
            self.assertEqual(self.plan()[0].problem, "bk_unsafe", changes)
        for program in ("/bin/sh", "/opt/../bin/sh", "../sh"):
            self.rewrite(ppd=f'*PPD-Adobe: "4.3"\n*cupsFilter: "a/b 0 {program}"\n'.encode())
            self.assertEqual(self.plan()[0].problem, "bk_unsafe", program)
        self.rewrite(ppd=PPD + b'*FoomaticRIPCommandLine: "gs"\n')
        self.assertTrue(self.plan()[0].commands)
        with open(self.path, "wb") as f:
            f.write(b"not a zip")
        with self.assertRaises(backup.BackupError):
            self.plan()

    def test_restore_is_one_fixed_script_with_arguments(self):
        fake = Fake(added="added Office\n")
        added = backup.restore(self.plan(), fake, which=lambda n: "/usr/bin/pkexec", member=lambda: False)
        self.assertEqual(added, ["Office"])
        first = fake.ran[0]
        self.assertEqual(first[:5], ["pkexec", "sh", "-c", backup.ADD_SH, "sh"])
        self.assertEqual(first[5:7] + first[8:], ["Office", URI, "Epson in room 2", "Room 2"])
        self.assertEqual(fake.ran[1:], [["lpoptions", "-p", "Office", "-o", "PageSize=A4"], ["lpoptions", "-d", "Office"]])

    def test_a_refused_password_is_an_error(self):
        with self.assertRaises(backup.BackupError):
            backup.restore(self.plan(), Fake(added="Not authorized"), which=lambda n: "p", member=lambda: False)


class MenuTests(unittest.TestCase):
    def test_menu_and_summary_in_both_languages(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        os.environ.setdefault("PRINTHUB_SETTINGS", "PrintHubTest")
        os.environ.setdefault("PRINTHUB_STANDALONE", "1")
        from PySide6.QtWidgets import QApplication
        from printhub.mainwindow import MainWindow
        app = QApplication.instance() or QApplication([])  # noqa: F841
        w = MainWindow()
        item = backup.Item(backup.Printer("Office", URI, PPD, packages=("epson-driver",)), "bk_no_driver", ("wrapper",))
        for lang, title in (("en", "Printers"), ("ka", "პრინტერები")):
            w._set_language(lang)
            self.assertEqual(w._menu_printers.title(), title)
            self.assertIn("epson-driver", w.restore_summary([item]))
            self.assertNotIn("bk_", w.restore_summary([item]))
        w._set_language("en")


if __name__ == "__main__":
    unittest.main(verbosity=1)
