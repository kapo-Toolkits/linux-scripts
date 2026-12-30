"""Adding a printer (CUPS) and sharing it with phones. The finding, parsing and the sharing script are the V1 tool's
own code (common/lsprinter.py). Reading happens here; every change is a plan that is shown before it runs."""
from __future__ import annotations

import os
import re
import shutil
import socket
from dataclasses import dataclass
from typing import Callable, Optional

from ..core import runner
from ..core.errors import ToolkitError
from ..core.plan import Plan, Step
from . import components

NEEDED = ("lpinfo", "lpadmin", "lp")
SOURCE = "CUPS"
TEST_PAGES = ("/usr/share/cups/data/testprint", "/usr/share/cups/data/default-testpage.pdf")
MAX_DEB = 600 * 1024 * 1024
# the printing system itself: CUPS, its command line tools and the filters that turn documents into printer data
CUPS_PACKAGES = {"apt": ("cups", "cups-client", "cups-filters"), "dnf": ("cups", "cups-client", "cups-filters"),
                 "pacman": ("cups", "cups-filters", "ghostscript"), "zypper": ("cups", "cups-client", "cups-filters")}
CUPS_START = ("systemctl", "enable", "--now", "cups.service")
_URI = re.compile(r"(?:usb|dnssd|ipp|ipps)://[!-~]+")
_DRIVER = re.compile(r"[!-,.-~][!-~]*")               # never begins with "-": it must not read as an option

# The file is copied where only root can change it and checked again, so that what is installed is what was shown.
DEB_SH = r"""set -eu
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT
cp -- "$1" "$d/driver.deb"
echo "$2  $d/driver.deb" | sha256sum -c - >/dev/null || { echo "the file changed after it was checked" >&2; exit 1; }
chmod 755 "$d"
chmod 644 "$d/driver.deb"
DEBIAN_FRONTEND=noninteractive apt-get install -y --no-remove -- "$d/driver.deb"
"""


@dataclass(frozen=True)
class Device:
    uri: str
    make: str
    model: str
    kind: str                       # usb, network


@dataclass(frozen=True)
class Setup:
    missing: tuple = ()
    queues: tuple = ()


@dataclass(frozen=True)
class DebReport:
    path: str
    sha256: str
    mentions_model: bool
    text: str                       # everything the user should read before installing


@dataclass(frozen=True)
class PhoneState:
    queue: str
    shared: bool                    # this queue
    server: bool                    # sharing on in CUPS
    discovery: bool                 # avahi-daemon runs
    addresses: tuple = ()


def printer_module():
    return components.load("lsprinter", "common")


def find(name: str, which: Callable = shutil.which) -> Optional[str]:
    """CUPS keeps lpinfo and lpadmin in sbin, which is not in every user's PATH (Debian)."""
    return which(name) or which(name, path="/usr/sbin:/sbin")


def ask(argv: list, timeout: int = 60) -> tuple:
    return runner.capture([find(argv[0]) or argv[0], *argv[1:]], timeout, locale="C.UTF-8")


def _run(capture: Callable) -> Callable:
    def run(argv, timeout=None):
        rc, out = capture(argv, timeout or 60)
        return rc, out.strip()
    return run


def queues(capture: Callable = ask) -> tuple:
    rc, out = capture(["lpstat", "-e"], 20)
    return tuple(line.strip() for line in out.splitlines() if line.strip()) if rc == 0 else ()


def setup(capture: Callable = ask, which: Callable = shutil.which) -> Setup:
    missing = tuple(name for name in NEEDED if not find(name, which))
    return Setup(missing, queues(capture))


def detect(capture: Callable = ask) -> list:
    answer: list = []

    def run(argv, timeout=None):
        rc, out = _run(capture)(argv, 90)
        answer.append(rc)
        return rc, out

    found = printer_module().detect_printers(run)
    if answer and answer[0] != 0:
        raise ToolkitError("detect_failed", status=answer[0])
    return [Device(p["uri"], p["make"], p["model"], p["kind"]) for p in found]


def drivers(make: str, model: str, capture: Callable = ask) -> list:
    """[(driver name for lpadmin -m, description)] among the installed drivers."""
    run = _run(capture)
    return printer_module().search_ppds(make, model, lambda argv, timeout=None: run(argv, 180))


def suggest_name(model: str, existing: tuple) -> str:
    base = printer_module().queue_name(model)[:100]
    name, number = base, 2
    while name.lower() in {q.lower() for q in existing}:
        name, number = f"{base}_{number}", number + 1
    return name


def vendor_url(make: str, model: str) -> str:
    return printer_module().vendor_url(make, model)


def driver_packages(make: str) -> list:
    module = printer_module()
    return list(module.APT_HINTS.get(make.split()[0].lower() if make else "", module.GENERIC_APT))


def packages_plan(make: str, system, providers: dict) -> Plan:
    if system.native != "apt":
        raise ToolkitError("apt_only")
    return providers["apt"].install(driver_packages(make))


def cups_plan(system, providers: dict, install: bool = True, which: Callable = shutil.which) -> Plan:
    """Install CUPS with the system's own package manager and start it, or (install=False) only start it."""
    if system.native not in CUPS_PACKAGES:
        raise ToolkitError("cups_unsupported")
    steps, packages, source = [], [], "systemd"
    if install:
        packages = list(CUPS_PACKAGES[system.native])
        steps += providers[system.native].install(packages).steps
        source = system.native
    if which("systemctl"):
        steps.append(Step(CUPS_START, privileged=True, timeout=180))
    if not steps:
        raise ToolkitError("cups_unsupported")
    kind = "install" if install else "start"
    return Plan("cups_" + kind, "CUPS", source, steps, {"packages": packages, "explain": f"print.{kind}_explain"})


def in_printer_group() -> bool:
    """Members of lpadmin may manage printers without the administrator password."""
    try:
        import grp
        return os.geteuid() == 0 or grp.getgrnam("lpadmin").gr_gid in os.getgroups()
    except (ImportError, KeyError, AttributeError):
        return False


def _queue(name: str) -> str:
    if not printer_module().valid_queue(name):
        raise ToolkitError("bad_queue", name=name)
    return name


def _existing(name: str, capture: Callable) -> str:
    if _queue(name) not in queues(capture):
        raise ToolkitError("no_such_queue", name=name)
    return name


def add_plan(uri: str, name: str, driver: str, capture: Callable = ask, which: Callable = shutil.which,
             member: Callable = in_printer_group) -> Plan:
    """``driver`` is a name from drivers(), or "everywhere" for a network printer that needs none."""
    _queue(name)
    if not _URI.fullmatch(uri):
        raise ToolkitError("bad_printer_address")
    if not _DRIVER.fullmatch(driver):
        raise ToolkitError("no_driver_chosen")
    if driver == "everywhere" and uri.startswith("usb:"):
        raise ToolkitError("network_only")
    # lpadmin -p with a name that exists would change that printer
    if name.lower() in {q.lower() for q in queues(capture)}:
        raise ToolkitError("queue_exists", name=name)
    lpadmin = find("lpadmin", which)
    if not lpadmin:
        raise ToolkitError("no_cups_tools")
    step = Step((lpadmin, "-p", name, "-E", "-v", uri, "-m", driver), privileged=not member(), timeout=300)
    return Plan("printer_add", name, SOURCE, [step])


def test_plan(name: str, capture: Callable = ask, pages: tuple = TEST_PAGES) -> Plan:
    _existing(name, capture)
    page = next((p for p in pages if os.path.isfile(p)), None)
    if not page:
        raise ToolkitError("no_test_page")
    return Plan("printer_test", name, SOURCE, [Step(("lp", "-d", name, page), timeout=120)])


def inspect_deb(path: str, model: str, capture: Callable = ask) -> DebReport:
    """Read a downloaded driver package without installing anything."""
    path = os.path.abspath(path)
    if not path.endswith(".deb") or not os.path.isfile(path) or os.path.getsize(path) > MAX_DEB:
        raise ToolkitError("bad_deb")
    report = printer_module().deb_report(path, model, _run(capture))
    if not report["readable"]:
        raise ToolkitError("bad_deb")
    text = "\n".join([os.path.basename(path), "sha256: " + report["sha256"], "", report["info"], "",
                      f"PPD files: {len(report['ppds'])}", *report["mentions"][:10], "",
                      f"--- contents ({len(report['names'])} entries) ---", report["contents"], "",
                      "--- install scripts ---" + report["scripts"]])
    return DebReport(path, report["sha256"], bool(report["mentions"]), text)


def deb_plan(report: DebReport, system) -> Plan:
    if system.native != "apt":
        raise ToolkitError("apt_only")
    step = Step(("sh", "-c", DEB_SH, "sh", report.path, report.sha256), privileged=True)
    return Plan("install", os.path.basename(report.path), "deb", [step],
                {"file": report.path, "sha256": report.sha256, "explain": "printer.deb_explain"})


def share_plan(name: str, on: bool, capture: Callable = ask) -> Plan:
    _existing(name, capture)
    argv = printer_module().share_command(name, on)[1:]               # without pkexec: the runner elevates
    return Plan("printer_share" if on else "printer_unshare", name, SOURCE, [Step(tuple(argv), privileged=True, timeout=180)],
                {"explain": "phone.share_explain"} if on else {})


def phone_state(name: str, capture: Callable = ask, hostname: Callable = socket.gethostname) -> PhoneState:
    module = printer_module()
    _existing(name, capture)
    run = _run(capture)
    state = module.share_status(name, run=run)
    ips = module.lan_ipv4(run(["hostname", "-I"])[1])
    return PhoneState(name, state["queue"], state["server"], state["avahi"],
                      tuple(module.phone_urls(name, hostname(), ips)))
