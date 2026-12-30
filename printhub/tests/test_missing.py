"""Without PySide6 the message names the command for this distribution (no Qt needed)."""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from printhub import missing  # noqa: E402


class MissingTests(unittest.TestCase):
    def test_family_from_os_release(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "os-release")
            for text, want in (("ID=manjaro\nID_LIKE=arch\n", "arch"), ("ID=linuxmint\nID_LIKE=\"ubuntu debian\"\n", "debian"),
                               ("ID=fedora\n", "fedora"), ("ID=alpine\n", "")):
                with open(path, "w") as f:
                    f.write(text)
                self.assertEqual(missing.family(path, kernel="Linux"), want, text)

    def test_message_fits_the_system_and_never_says_pip(self):
        self.assertIn("pacman -Syu --needed pyside6 qt6-webengine", missing.message("arch", "/x/install.sh"))
        self.assertIn("apt install python3-venv", missing.message("debian", "/x/install.sh"))
        self.assertIn("/x/install.sh --prefix ~/.local printhub", missing.message("", "/x/install.sh"))
        for distro in ("arch", "fedora", "debian", ""):
            self.assertNotIn("pip", missing.message(distro, ""))

    def test_starting_without_pyside_prints_it_instead_of_a_traceback(self):
        code = "import sys; sys.modules['PySide6'] = None; import runpy; runpy.run_module('printhub', run_name='__main__')"
        done = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
        self.assertEqual(done.returncode, 1, done.stderr)
        self.assertIn("PrintHub needs PySide6", done.stderr)
        self.assertNotIn("Traceback", done.stderr)


    def test_on_a_bsd_the_package_of_that_system_is_named(self):
        self.assertEqual(missing.family("/nonexistent", kernel="FreeBSD"), "freebsd")
        self.assertIn("pkg install py311-pyside6", missing.message("freebsd", ""))
        self.assertIn("doas pkg_add pyside6", missing.message("openbsd", ""))

    def test_packages_are_installed_only_after_a_yes_in_a_terminal(self):
        ran = []
        offer = lambda answer, **k: missing.offer(k.pop("distro", "arch"), ask=lambda q: answer,
                                                  run=lambda argv: ran.append(argv) or 0, which=lambda n: "/usr/bin/sudo",
                                                  environ=k.pop("environ", {}), terminal=k.pop("terminal", True))
        for refused in (offer(""), offer("n"), offer("y", terminal=False), offer("y", distro="debian"),
                        offer("y", environ={"PRINTHUB_INSTALL_TRIED": "1"})):
            self.assertFalse(refused)
        self.assertEqual(ran, [])
        self.assertTrue(offer("y"))
        self.assertEqual(ran, [["sudo", "pacman", "-Syu", "--needed", "pyside6", "qt6-webengine"]])

    def test_a_missing_qt_library_is_explained_too(self):
        code = ("import sys, builtins, runpy; real = builtins.__import__\n"
                "def fake(name, *a, **k):\n"
                "    if name == 'PySide6.QtWidgets': raise ImportError('libQt6Pdf.so.6: cannot open shared object file')\n"
                "    return real(name, *a, **k)\n"
                "builtins.__import__ = fake; runpy.run_module('printhub', run_name='__main__')")
        done = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
        self.assertEqual(done.returncode, 1, done.stderr)
        self.assertIn("libQt6Pdf", done.stderr)
        self.assertNotIn("Traceback", done.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=1)
