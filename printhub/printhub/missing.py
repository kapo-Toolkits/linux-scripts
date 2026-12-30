"""What to say when PySide6 is not there: the command for this system, not a generic "pip install". No Qt here."""
from __future__ import annotations

import os
import platform
import shutil
import subprocess
import sys

# distributions whose own repositories carry PySide6 under this name
SYSTEM_PACKAGE = {"arch": "sudo pacman -Syu --needed pyside6 qt6-webengine", "fedora": "sudo dnf install python3-pyside6",
                  "freebsd": "sudo pkg install py311-pyside6", "openbsd": "doas pkg_add pyside6"}


def family(path: str = "/etc/os-release", kernel: str = "") -> str:
    """arch, fedora, debian, freebsd, openbsd or "" (the kernel names a BSD; then ID, then ID_LIKE)."""
    kernel = kernel or platform.system()
    if kernel in ("FreeBSD", "OpenBSD"):
        return kernel.lower()
    values = {}
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                key, _, value = line.strip().partition("=")
                values[key] = value.strip("\"'")
    except OSError:
        return ""
    for name in [values.get("ID", ""), *values.get("ID_LIKE", "").split()]:
        if name in ("arch", "fedora", "debian"):
            return name
        if name == "ubuntu":
            return "debian"
    return ""


def installer() -> str:
    """install.sh of the checkout PrintHub runs from, "" for an installed copy."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "install.sh")
    return os.path.normpath(path) if os.path.isfile(path) else ""


def message(distro: str, script: str, error: str = "") -> str:
    lines = ["PrintHub needs PySide6 with its PDF part. · PrintHub-ს PySide6 სჭირდება, PDF ნაწილით."]
    if error:
        lines.append(f"({error})")
    if distro in SYSTEM_PACKAGE:
        lines += ["Install it from your distribution · დააყენეთ დისტრიბუციიდან:", "    " + SYSTEM_PACKAGE[distro]]
    if script:
        lines += [("Or · ან" if distro in SYSTEM_PACKAGE else "Install PrintHub · დააყენეთ PrintHub") +
                  " (downloads about 200 MB · ჩამოტვირთავს დაახლოებით 200 MB-ს):"]
        if distro == "debian":
            lines.append("    sudo apt install python3-venv")
        lines += [f"    {script} --prefix ~/.local printhub", "    ~/.local/bin/printhub"]
    elif distro not in SYSTEM_PACKAGE:
        lines += ["Run the toolkit's installer again · ხელახლა გაუშვით ინსტალერი:  ./install.sh printhub"]
    return "\n".join(lines)


_TRIED = "PRINTHUB_INSTALL_TRIED"


def offer(distro: str, ask=input, run=subprocess.call, which=shutil.which, terminal=None, environ=os.environ) -> bool:
    """In a terminal, after a yes: install the distribution's packages. True when that succeeded.
    The command is a fixed one, shown first; pacman / dnf still ask their own question."""
    terminal = sys.stdin is not None and sys.stdin.isatty() if terminal is None else terminal
    if distro not in SYSTEM_PACKAGE or not terminal or not which(SYSTEM_PACKAGE[distro].split()[0]) or environ.get(_TRIED):
        return False
    try:
        answer = ask("\nRun it now? · გავუშვა ახლა?  [y/N] ")
    except (EOFError, KeyboardInterrupt):
        return False
    if answer.strip().lower() not in ("y", "yes", "კი"):
        return False
    environ[_TRIED] = "1"                                  # never ask twice in a row if it did not help
    return run(SYSTEM_PACKAGE[distro].split()) == 0


def restart() -> None:
    """Start PrintHub again, now that the packages are there."""
    package = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    old = os.environ.get("PYTHONPATH")
    os.environ["PYTHONPATH"] = package + (os.pathsep + old if old else "")
    os.execv(sys.executable, [sys.executable, "-m", "printhub", *sys.argv[1:]])


def explain(error: str = "") -> int:
    distro = family()
    print(message(distro, installer(), error), file=sys.stderr)
    if offer(distro):
        restart()
    return 1
