"""What this computer is: distribution, version, processor, package managers. Detection only, never changes anything."""
from __future__ import annotations

import os
import platform as _platform
import shutil
from dataclasses import dataclass
from typing import Callable, Optional

# package manager id -> the command that proves it is there
MANAGER_COMMANDS = {"apt": "apt-get", "dnf": "dnf", "pacman": "pacman", "zypper": "zypper", "apk": "apk",
                    "flatpak": "flatpak", "snap": "snap"}
NATIVE_MANAGERS = ("apt", "dnf", "pacman", "zypper", "apk")
FAMILY_MANAGER = {"debian": "apt", "fedora": "dnf", "arch": "pacman", "suse": "zypper", "alpine": "apk"}
BSD_MANAGER = {"freebsd": "pkg", "openbsd": "pkg_add"}          # by kernel name (GhostBSD is freebsd)
_FAMILY_IDS = {
    "debian": {"debian", "ubuntu", "linuxmint"},
    "fedora": {"fedora", "rhel", "centos"},
    "arch": {"arch", "manjaro", "endeavouros"},
    "suse": {"suse", "opensuse", "sles"},
    "alpine": {"alpine"},
}
_ARCH = {"amd64": "x86_64", "x86_64": "x86_64", "arm64": "aarch64", "aarch64": "aarch64"}


@dataclass(frozen=True)
class SystemInfo:
    os_name: str                    # "linux", "darwin", "windows"
    distro_id: str
    name: str
    version: str
    codename: str
    family: str                     # debian, fedora, arch, suse, alpine, unknown
    arch: str                       # x86_64, aarch64 or what the kernel says
    managers: tuple                 # every package manager found
    native: Optional[str]           # the distribution's own manager, None when absent or unclear
    immutable: bool = False
    desktop: str = ""
    session: str = ""

    @property
    def is_linux(self) -> bool:
        return self.os_name == "linux"

    def has(self, manager: str) -> bool:
        return manager in self.managers


def parse_os_release(text: str) -> dict:
    out = {}
    for line in text.splitlines():
        key, sep, value = line.strip().partition("=")
        if sep and not key.startswith("#"):
            out[key] = value.strip().strip("\"'")
    return out


def family_of(distro_id: str, id_like: str) -> str:
    for ident in [distro_id.lower(), *id_like.lower().split()]:
        if ident.startswith("opensuse"):
            return "suse"
        for family, ids in _FAMILY_IDS.items():
            if ident in ids:
                return family
    return "unknown"


def detect(os_release_path: str = "/etc/os-release", which: Callable = shutil.which, machine: Optional[str] = None,
           system: Optional[str] = None, env: Optional[dict] = None, exists: Callable = os.path.exists) -> SystemInfo:
    env = dict(os.environ) if env is None else env
    system = (system or _platform.system()).lower()
    release: dict = {}
    if system == "linux" or system in BSD_MANAGER:                # OpenBSD has no os-release: the kernel names it
        for path in (os_release_path, "/usr/lib/os-release"):
            try:
                with open(path, encoding="utf-8", errors="replace") as handle:
                    release = parse_os_release(handle.read())
                break
            except OSError:
                continue
    distro = release.get("ID", "").lower()
    family = family_of(distro, release.get("ID_LIKE", ""))
    managers = tuple(m for m, command in MANAGER_COMMANDS.items() if system == "linux" and which(command))
    if system in BSD_MANAGER:
        family, command = system, BSD_MANAGER[system]
        managers = (command,) if which(command) else ()
        native = command if managers else None
    elif family in FAMILY_MANAGER:
        native = FAMILY_MANAGER[family] if FAMILY_MANAGER[family] in managers else None
    else:                                        # unknown distribution: only an unambiguous choice
        found = [m for m in managers if m in NATIVE_MANAGERS]
        native = found[0] if len(found) == 1 else None
    machine = machine or _platform.machine()
    return SystemInfo(
        os_name=system, distro_id=distro, name=release.get("PRETTY_NAME") or release.get("NAME") or system,
        version=release.get("VERSION_ID", ""),
        codename=release.get("UBUNTU_CODENAME") or release.get("VERSION_CODENAME", ""),
        family=family, arch=_ARCH.get(machine.lower(), machine), managers=managers, native=native,
        immutable=system == "linux" and exists("/run/ostree-booted"),
        desktop=env.get("XDG_CURRENT_DESKTOP", ""), session=env.get("XDG_SESSION_TYPE", ""))
