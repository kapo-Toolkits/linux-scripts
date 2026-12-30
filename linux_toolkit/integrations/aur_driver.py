"""Printer drivers for Arch / Manjaro from the AUR: search by printer model, then a plan that shows every PKGBUILD before
anything is built. The download, unpack and build steps are the installer's reviewed AUR code (installer/extras.py)."""
from __future__ import annotations

import json
import os
import re
import urllib.parse
import urllib.request
from typing import Callable, Optional

from ..core import runner
from ..core.errors import ToolkitError
from ..core.plan import Plan, script_step
from . import components, printer_setup

# the maker's general driver, offered when nothing names the model
GENERIC = {"epson": ("epson-inkjet-printer-escpr",)}
_PACKAGE = re.compile(r"[a-z0-9][a-z0-9@._+-]*")
MAX_PACKAGES = 4


def extras():
    return components.load("extras", "installer", "common")


def fetch_json(url: str) -> dict:
    request = urllib.request.Request(url, headers={"User-Agent": "linux-scripts"})
    with urllib.request.urlopen(request, timeout=30) as answer:
        return json.loads(answer.read(1 << 20).decode())


def search(make: str, model: str, fetch: Callable = fetch_json) -> list:
    """[(package, description)]: those that name this model first (most used first), then the maker's general one."""
    module = printer_setup.printer_module()
    token = module.model_token(model)
    vendor = make.split()[0].lower() if make else ""
    hits = []
    if len(token) >= 3:
        url = f"{extras().AUR_HOST}/rpc/v5/search/{urllib.parse.quote(token, safe='')}?by=name-desc"
        try:
            found = fetch(url).get("results", [])
        except (OSError, ValueError) as exc:
            raise ToolkitError("aur_unreachable") from exc
        wanted = module.token_regex(token)
        for r in sorted(found, key=lambda r: -float(r.get("Popularity") or 0)):
            name, about = str(r.get("Name", "")), str(r.get("Description") or "")
            text = f"{name} {about}".lower()
            if _PACKAGE.fullmatch(name) and wanted.search(text) and (not vendor or vendor in text):
                hits.append((name, about))
    hits += [(name, "") for name in GENERIC.get(vendor, ()) if name not in [h[0] for h in hits]]
    return hits


def _needed(meta: dict, capture: Callable) -> list:
    """The dependencies that neither are installed nor come from the repositories: they have to be built from the AUR."""
    missing = []
    for dep in [*meta.get("Depends", []), *meta.get("MakeDepends", [])]:
        name = re.split(r"[<>=]", dep, maxsplit=1)[0]
        if not _PACKAGE.fullmatch(name):
            raise ToolkitError("aur_failed", name=name)
        if capture(["pacman", "-T", dep], 30)[0] != 0 and capture(["pacman", "-Sp", "--", name], 60)[0] != 0:
            missing.append(name)
    return missing


def plan(package: str, capture: Callable = runner.capture, fetch: Optional[Callable] = None, cache_dir: Optional[str] = None) -> Plan:
    """Fetch the package (and what it needs from the AUR), and describe how it would be built and installed."""
    x = extras()
    fetch = fetch or x.aur_fetch
    base = os.path.join(os.path.expanduser(cache_dir or x.CACHE), "drivers")
    order: list = []            # [(name, fetched)], dependencies before the packages that need them

    def add(name: str, above: tuple):
        if name in above or name in [n for n, _ in order]:
            return
        if len(above) + len(order) >= MAX_PACKAGES:
            raise ToolkitError("aur_failed", name=name)
        try:
            got = fetch(name, os.path.join(base, name))         # a folder each: fetching clears its own
        except (OSError, ValueError) as exc:
            raise ToolkitError("aur_failed", name=name) from exc
        for dependency in _needed(got["meta"], capture):
            add(dependency, (*above, name))
        order.append((name, got))

    add(package, ())
    steps = []
    for index, (_, got) in enumerate(order):
        parts = x.aur_steps(got["meta"]["Name"], got["dir"])
        steps += parts if index == 0 else parts[1:]             # base-devel is needed only once
    script = "\n\n".join(f"===== {name}: {file} =====\n{text}" for name, got in order for file, text in got["files"].items())
    return Plan("install", package, "AUR", [script_step(s["sh"], privileged=s["root"]) for s in steps],
                {"packages": [name for name, _ in order], "script": script, "explain": "printer.aur_explain"})
