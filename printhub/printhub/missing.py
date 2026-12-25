"""What to say when PySide6 is not there: the command for this system, not a generic "pip install". No Qt here."""
from __future__ import annotations

import os
import sys

# distributions whose own repositories carry PySide6 under this name
SYSTEM_PACKAGE = {"arch": "sudo pacman -Syu --needed pyside6 qt6-webengine", "fedora": "sudo dnf install python3-pyside6"}


def family(path: str = "/etc/os-release") -> str:
    """arch, fedora, debian or "" (ID first, then ID_LIKE)."""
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


def explain(error: str = "") -> int:
    print(message(family(), installer(), error), file=sys.stderr)
    return 1
