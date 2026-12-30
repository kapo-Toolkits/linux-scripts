"""A downloaded .deb or .rpm on any system: first the same program from this system's own sources (repository, Flatpak,
AUR), and only then the file itself, natively where the format fits or inside a Distrobox container where it does not.
Nothing is converted and nothing is ever unpacked into a system of another family."""
from __future__ import annotations

import os
import re
import shutil
import urllib.parse
from dataclasses import dataclass
from typing import Callable

from ..core.errors import ToolkitError
from ..core.plan import Plan, Step
from . import aur_driver

NATIVE = {"deb": ("apt",), "rpm": ("dnf", "zypper")}
IMAGE = {"deb": "docker.io/library/ubuntu:24.04", "rpm": "registry.fedoraproject.org/fedora:latest"}
ARCHES = {"amd64": "x86_64", "x86_64": "x86_64", "arm64": "aarch64", "aarch64": "aarch64", "i386": "i686",
          "i686": "i686", "armhf": "armv7l", "armv7hl": "armv7l", "all": "", "noarch": ""}
_NAME = re.compile(r"[a-z0-9][a-z0-9+.-]{1,80}")

# run inside the container: $1 is the package file, the names come from the package database there
_DEB_INSIDE = ('set -e; sudo apt-get update; sudo apt-get install -y -- "$1"; '
               'dpkg -L "$(dpkg-deb -f "$1" Package)"')
_RPM_INSIDE = 'set -e; sudo dnf install -y -- "$1"; rpm -ql "$(rpm -qp --qf "%{NAME}" "$1")"'
_EXPORT = (' | grep "^/usr/share/applications/.*\\.desktop$" | { n=0; while IFS= read -r f; do '
           'distrobox-export --app "$f"; n=$((n+1)); done; '
           '[ "$n" -gt 0 ] || echo "no menu entry in the package: run it with: distrobox enter $CONTAINER_ID"; }')


@dataclass(frozen=True)
class PackageFile:
    path: str
    kind: str       # deb or rpm
    name: str       # what to look for elsewhere, taken from the file name


@dataclass(frozen=True)
class Option:
    kind: str       # repo, flatpak, aur, file, box
    name: str
    about: str = ""


def read(path: str, machine: str) -> PackageFile:
    path = os.path.abspath(path)
    file = os.path.basename(path)
    stem, ext = os.path.splitext(file)
    kind = ext[1:].lower()
    if kind not in NATIVE or not os.path.isfile(path):
        raise ToolkitError("bad_package_file")
    for word in re.split(r"[_.-]", stem.replace("x86_64", "amd64")):
        arch = ARCHES.get(word)
        if arch and arch != machine:
            raise ToolkitError("wrong_arch", name=word)
    first = stem.split("_")[0] if kind == "deb" else stem
    name = re.split(r"[_-](?=v?\d)", first)[0].lower()
    name = re.sub(r"(-(stable|desktop|linux|current|amd64|x86_64))+$", "", name)
    if not _NAME.fullmatch(name):
        raise ToolkitError("bad_package_file")
    return PackageFile(path, kind, name)


def _aur(name: str, fetch: Callable) -> list:
    url = f"{aur_driver.extras().AUR_HOST}/rpc/v5/search/{urllib.parse.quote(name, safe='')}?by=name"
    found = fetch(url).get("results", [])
    wanted = [r for r in found if str(r.get("Name", "")) == name or str(r.get("Name", "")).startswith(name + "-")]
    wanted.sort(key=lambda r: (str(r.get("Name")) not in (name, name + "-bin"), -float(r.get("Popularity") or 0)))
    return [Option("aur", str(r["Name"]), str(r.get("Description") or "")) for r in wanted[:4]]


def options(package: PackageFile, system, providers: dict, fetch: Callable = aur_driver.fetch_json) -> list:
    """Best first. A source that cannot be asked (offline) is skipped, the others and the file itself remain."""
    found: list = []
    native = system.native
    direct = native in NATIVE[package.kind] and not system.immutable

    def ask(search):
        try:
            found.extend(search())
        except (ToolkitError, OSError, ValueError):
            pass

    if native in providers and not direct:
        ask(lambda: [Option("repo", r.name, r.summary) for r in providers[native].search(package.name)
                     if r.name == package.name][:1])
    flatpak = providers.get("flatpak")
    if flatpak is not None and flatpak.is_available():
        ask(lambda: [Option("flatpak", r.name, r.summary) for r in flatpak.search(package.name)
                     if r.name.split(".")[-1].lower().replace("_", "-") == package.name][:3])
    if native == "pacman":
        ask(lambda: _aur(package.name, fetch))
    if direct:
        found.insert(0, Option("file", package.name))
    elif native in ("apt", "dnf", "pacman", "zypper") and not system.immutable:
        found.append(Option("box", package.name))
    return found


def plan(option: Option, package: PackageFile, system, providers: dict, which: Callable = shutil.which) -> Plan:
    if option.kind in ("repo", "flatpak"):
        return providers[system.native if option.kind == "repo" else "flatpak"].install([option.name])
    if option.kind == "aur":
        made = aur_driver.plan(option.name)
        made.details["explain"] = "package.aur_explain"
        return made
    if option.kind == "file":
        argv = {"apt": ("apt-get", "install", "-y", "--no-remove", "--"), "dnf": ("dnf", "install", "-y", "--"),
                "zypper": ("zypper", "--non-interactive", "install", "--")}[system.native]
        return Plan("install", os.path.basename(package.path), package.kind, [Step((*argv, package.path), privileged=True)],
                    {"file": package.path, "explain": "package.file_explain"})
    return _box_plan(package, system, providers, which)


def _box_plan(package: PackageFile, system, providers: dict, which: Callable) -> Plan:
    home = os.path.realpath(os.path.expanduser("~"))
    path = os.path.realpath(package.path)
    if not path.startswith(home + os.sep):       # the container sees the home folder, not the rest of the disk
        raise ToolkitError("outside_home")
    steps = []
    missing = [name for name in ("distrobox", "podman") if not which(name)]
    if missing:
        steps += providers[system.native].install(missing).steps
    box = "toolkit-" + package.kind
    image = IMAGE[package.kind]
    create = f"podman container exists {box} || distrobox create --yes --name {box} --image {image}"
    inside = (_DEB_INSIDE if package.kind == "deb" else _RPM_INSIDE) + _EXPORT
    steps += [Step(("sh", "-c", create)),
              Step(("distrobox", "enter", "--name", box, "--", "sh", "-c", inside, "sh", path))]
    return Plan("install", os.path.basename(path), "Distrobox", steps,
                {"file": path, "explain": "package.box_explain"})
