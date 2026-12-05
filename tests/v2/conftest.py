"""Linux Toolkit 2.0 tests. Nothing here installs, removes or asks for a password: package managers are fakes."""
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
os.environ["QT_QPA_PLATFORM"] = "offscreen"          # never open windows on the desktop of whoever runs the tests
os.environ.pop("DISPLAY", None)
os.environ.pop("WAYLAND_DISPLAY", None)

from linux_toolkit.core import platform  # noqa: E402
from linux_toolkit.providers import create_providers  # noqa: E402

RELEASES = {
    "debian": 'ID=debian\nVERSION_ID="13"\nVERSION_CODENAME=trixie\nPRETTY_NAME="Debian 13"\n',
    "ubuntu": 'ID=ubuntu\nID_LIKE=debian\nVERSION_ID="24.04"\nVERSION_CODENAME=noble\n',
    "mint": 'ID=linuxmint\nID_LIKE="ubuntu debian"\nVERSION_ID="22.3"\nUBUNTU_CODENAME=noble\n',
    "fedora": 'ID=fedora\nVERSION_ID=43\n',
    "arch": 'ID=arch\n',
    "manjaro": 'ID=manjaro\nID_LIKE=arch\n',
    "opensuse": 'ID="opensuse-tumbleweed"\nID_LIKE="opensuse suse"\n',
    "alpine": 'ID=alpine\nVERSION_ID=3.22\n',
}
COMMANDS = {"debian": "apt-get", "ubuntu": "apt-get", "mint": "apt-get", "fedora": "dnf", "arch": "pacman",
            "manjaro": "pacman", "opensuse": "zypper", "alpine": "apk"}


class FakeCapture:
    """Answers read-only questions from a table: first word(s) of the command -> (returncode, output)."""

    def __init__(self, answers=None):
        self.answers = answers or {}
        self.asked = []

    def __call__(self, argv, timeout=60):
        self.asked.append(list(argv))
        line = " ".join(argv)
        for prefix, answer in self.answers.items():
            if line.startswith(prefix):
                return answer
        return 0, ""


class FakeRecipes:
    def __init__(self, available=(), installed=None):
        self._available, self._installed = set(available), installed or {}

    def available(self, recipe):
        return recipe in self._available

    def installed(self, recipe):
        return self._installed.get(recipe)


@pytest.fixture
def make_system(tmp_path):
    def make(distro="mint", extra=(), arch="x86_64", immutable=False, commands=None):
        path = tmp_path / "os-release"
        path.write_text(RELEASES.get(distro, distro))
        have = set(commands if commands is not None else [COMMANDS[distro]]) | set(extra)
        return platform.detect(str(path), which=lambda c: f"/usr/bin/{c}" if c in have else None, machine=arch,
                               system="Linux", env={}, exists=lambda p: immutable)
    return make


@pytest.fixture
def make_providers(make_system):
    def make(distro="mint", extra=(), answers=None):
        system = make_system(distro, extra)
        capture = FakeCapture(answers)
        return system, create_providers(system, capture), capture
    return make


@pytest.fixture(autouse=True)
def private_folders(tmp_path, monkeypatch):
    for name in ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME"):
        monkeypatch.setenv(name, str(tmp_path / name.lower()))
