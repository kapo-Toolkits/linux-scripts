"""Back up the printer setup to one file and restore it, on this computer or another one. No UI, no Qt.

Saved per printer: name, address, PPD (which carries the queue's default settings), description, location, this user's
own options, and which package the driver's filter came from. The driver programs themselves are NOT copied: a restore
says which one is missing. A backup file may come from another computer, so everything in it is checked before use, an
existing printer is never changed, and the one administrator command is a fixed script that gets values as arguments.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import tempfile
import urllib.parse
import urllib.request
import zipfile
from dataclasses import dataclass

SUFFIX = ".printers"
MAX_PPD = 4 * 1024 * 1024
MAX_PRINTERS = 50
FILTER_DIRS = ("/usr/lib/cups/filter", "/usr/libexec/cups/filter", "/usr/local/lib/cups/filter",
               "/usr/local/libexec/cups/filter")
VENDOR_DIRS = ("/usr/lib/cups/", "/usr/libexec/cups/", "/usr/local/libexec/cups/", "/opt/")       # where an absolute filter path may point
SCHEMES = ("usb", "ipp", "ipps", "dnssd", "socket", "lpd", "http", "https", "hp", "hpfax")
CUPS_URL = "http://localhost:631/printers/{}.ppd"
_NAME = re.compile(r"[^\s/#?'\"\\-][^\s/#?'\"\\]{0,126}")
_WORD = re.compile(r"[A-Za-z0-9_.:+-]{1,200}")

# $@ is groups of five: name, address, PPD file, description, location. A printer that fails does not stop the others.
ADD_SH = r"""
rc=0
while [ "$#" -ge 5 ]; do
    if lpadmin -p "$1" -E -v "$2" -P "$3" -D "$4" -L "$5"; then echo "added $1"; else rc=1; fi
    shift 5
done
exit "$rc"
"""


class BackupError(Exception):
    """args[0] is a translation key."""


@dataclass(frozen=True)
class Printer:
    name: str
    uri: str
    ppd: bytes
    info: str = ""
    location: str = ""
    options: tuple = ()          # ((key, value), ...) from this user's lpoptions
    packages: tuple = ()         # packages the driver's filters came from
    default: bool = False


@dataclass(frozen=True)
class Item:
    printer: Printer
    problem: str = ""            # "" = can be added, else a translation key
    missing: tuple = ()          # filters that are not on this computer
    commands: bool = False       # the PPD makes the driver run a command line


def run(argv, timeout=60):
    env = dict(os.environ, LC_ALL="C.UTF-8")
    env["PATH"] = env.get("PATH", "") + ":/usr/sbin:/sbin"
    try:
        done = subprocess.run(argv, capture_output=True, text=True, timeout=timeout, env=env)
    except (OSError, subprocess.SubprocessError) as exc:
        return 127, str(exc)
    return done.returncode, done.stdout + done.stderr


def available(which=shutil.which) -> bool:
    return bool(which("lpstat"))


def machine_id(path="/etc/machine-id") -> str:
    try:
        with open(path, "rb") as f:
            return hashlib.sha256(b"printhub-backup" + f.read().strip()).hexdigest()[:16]
    except OSError:
        return ""


def fetch_ppd(name: str) -> bytes:
    url = CUPS_URL.format(urllib.parse.quote(name, safe=""))
    try:
        with urllib.request.urlopen(url, timeout=20) as r:
            data = r.read(MAX_PPD + 1)
    except (OSError, ValueError):
        return b""
    return data if data.startswith(b"*PPD-Adobe") and len(data) <= MAX_PPD else b""


def filters(ppd: bytes) -> list:
    """The filter programs a PPD names."""
    found = []
    for m in re.finditer(r'^\*cups(?:Pre)?Filter2?:\s*"([^"]*)"', ppd.decode("utf-8", "replace"), re.M):
        words = m.group(1).split()
        if len(words) >= 3 and words[-1] != "-" and words[-1] not in found:
            found.append(words[-1])
    return found


def filter_path(program: str, exists=os.path.isfile) -> str:
    """Where the filter is on this computer, "" when it is not."""
    paths = [program] if os.path.isabs(program) else [os.path.join(d, program) for d in FILTER_DIRS]
    return next((p for p in paths if exists(p)), "")


def safe_filter(program: str) -> bool:
    if os.path.isabs(program):
        return os.path.normpath(program) == program and program.startswith(VENDOR_DIRS)
    return "/" not in program


def owner(path: str, capture=run, which=shutil.which) -> str:
    """The package that installed a file, "" when unknown."""
    if which("dpkg"):
        rc, out = capture(["dpkg", "-S", path])
        return out.split(":", 1)[0].strip() if rc == 0 else ""
    if which("pacman"):
        rc, out = capture(["pacman", "-Qqo", path])
        return out.strip() if rc == 0 else ""
    if which("rpm"):
        rc, out = capture(["rpm", "-qf", "--qf", "%{NAME}", path])
        return out.strip() if rc == 0 else ""
    return ""


def user_options(path: str = "~/.cups/lpoptions") -> dict:
    """{queue: ((key, value), ...)} from this user's lpoptions file."""
    out = {}
    try:
        with open(os.path.expanduser(path), encoding="utf-8", errors="replace") as f:
            lines = f.read().splitlines()
    except OSError:
        return out
    for line in lines:
        try:
            words = shlex.split(line)
        except ValueError:
            continue
        if len(words) > 2 and words[0] in ("Dest", "Default"):
            pairs = (w.split("=", 1) for w in words[2:] if "=" in w)
            out[words[1]] = tuple((k, v) for k, v in pairs if _WORD.fullmatch(k) and _WORD.fullmatch(v))
    return out


def installed(capture=run) -> dict:
    """{queue: address}"""
    rc, out = capture(["lpstat", "-v"])
    found = (re.match(r"device for (.+?): (\S+)$", line) for line in out.splitlines())
    return {m[1]: m[2] for m in found if m} if rc == 0 else {}


def collect(capture=run, ppd=fetch_ppd, options=user_options, which=shutil.which) -> list:
    """The printers of this computer, ready to be saved."""
    queues = installed(capture)
    _, out = capture(["lpstat", "-d"])
    default = out.split(":", 1)[1].strip() if "destination:" in out else ""
    details, current = {}, None
    _, out = capture(["lpstat", "-l", "-p"])
    for line in out.splitlines():
        if line.startswith("printer "):
            current = details.setdefault(line.split()[1], {})
        elif current is not None and ":" in line:
            key, value = line.strip().split(":", 1)
            current[key] = value.strip()
    mine = options()
    found = []
    for name, uri in queues.items():
        if urllib.parse.urlsplit(uri).hostname == "localhost":
            continue                            # a queue the desktop made that only points back at this computer
        data = ppd(name)
        if not data:
            continue                            # a queue without a PPD (raw, or CUPS refused) cannot be rebuilt
        packages = []
        for program in filters(data):
            path = filter_path(program)
            package = owner(path, capture, which) if path else ""
            if package and package not in packages and package not in ("cups", "cups-filters", "cups-filters-core-drivers"):
                packages.append(package)
        info = details.get(name, {})
        found.append(Printer(name, uri, data, info.get("Description", ""), info.get("Location", ""),
                             mine.get(name, ()), tuple(packages), name == default))
    return found


def save(printers: list, path: str, machine=machine_id) -> None:
    if not printers:
        raise BackupError("bk_nothing")
    listing = [{"name": p.name, "uri": p.uri, "info": p.info, "location": p.location, "options": list(p.options),
                "packages": list(p.packages), "default": p.default} for p in printers]
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("printers.json", json.dumps({"version": 1, "machine": machine(), "printers": listing},
                                               ensure_ascii=False, indent=1))
        for i, p in enumerate(printers):
            z.writestr(f"{i}.ppd", p.ppd)


def _read(z: zipfile.ZipFile, name: str, limit: int) -> bytes:
    with z.open(name) as f:
        data = f.read(limit + 1)
    if len(data) > limit:
        raise BackupError("bk_bad_file")
    return data


def _text(value) -> str:
    return "".join(c for c in str(value) if c.isprintable())[:200]


def load(path: str) -> tuple:
    """-> (machine id of the computer that made it, [Printer])."""
    try:
        with zipfile.ZipFile(path) as z:
            data = json.loads(_read(z, "printers.json", 1024 * 1024))
            if data["version"] != 1 or not 0 < len(data["printers"]) <= MAX_PRINTERS:
                raise BackupError("bk_bad_file")
            printers = [Printer(str(p["name"]), str(p["uri"]), _read(z, f"{i}.ppd", MAX_PPD), _text(p.get("info", "")),
                                _text(p.get("location", "")),
                                tuple((str(k), str(v)) for k, v in p.get("options", ())),
                                tuple(_text(x) for x in p.get("packages", ())), bool(p.get("default")))
                        for i, p in enumerate(data["printers"])]
            return str(data.get("machine", "")), printers
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, zipfile.BadZipFile) as exc:
        raise BackupError("bk_bad_file") from exc


def without_serial(uri: str) -> str:
    """Another computer usually has another unit of the same printer: CUPS then finds it by make and model."""
    parts = urllib.parse.urlsplit(uri)
    if parts.scheme != "usb":
        return uri
    query = [(k, v) for k, v in urllib.parse.parse_qsl(parts.query) if k != "serial"]
    head = uri.split("?", 1)[0]
    return head + ("?" + urllib.parse.urlencode(query) if query else "")


def plan(path: str, capture=run, exists=os.path.isfile, machine=machine_id) -> list:
    """What restoring the file would do, printer by printer. Changes nothing."""
    source, printers = load(path)
    existing = {n.lower() for n in installed(capture)}
    items, seen = [], set()
    for p in printers:
        if source != machine():
            p = Printer(p.name, without_serial(p.uri), p.ppd, p.info, p.location, p.options, p.packages, p.default)
        programs = filters(p.ppd)
        missing = tuple(f for f in programs if not filter_path(f, exists))
        commands = b"*FoomaticRIPCommandLine" in p.ppd
        if not _NAME.fullmatch(p.name) or urllib.parse.urlsplit(p.uri).scheme not in SCHEMES \
                or not re.fullmatch(r"[!-~]+", p.uri) or not p.ppd.startswith(b"*PPD-Adobe") \
                or not all(safe_filter(f) for f in programs):
            problem = "bk_unsafe"
        elif p.name.lower() in existing or p.name.lower() in seen:
            problem = "bk_exists"
        elif missing:
            problem = "bk_no_driver"
        else:
            problem = ""
        seen.add(p.name.lower())
        items.append(Item(p, problem, missing, commands))
    return items


def can_manage_printers() -> bool:
    try:
        import grp
        return os.geteuid() == 0 or grp.getgrnam("lpadmin").gr_gid in os.getgroups()
    except (ImportError, KeyError, AttributeError):
        return False


def restore(items: list, capture=run, which=shutil.which, member=can_manage_printers) -> list:
    """Add the printers that have no problem. -> names that were added."""
    wanted = [i.printer for i in items if not i.problem]
    if not wanted:
        return []
    with tempfile.TemporaryDirectory() as folder:
        args = []
        for n, p in enumerate(wanted):
            ppd = os.path.join(folder, f"{n}.ppd")
            with open(ppd, "wb") as f:
                f.write(p.ppd)
            args += [p.name, p.uri, ppd, p.info, p.location]
        argv = ["sh", "-c", ADD_SH, "sh", *args]
        if not member():
            if not which("pkexec"):
                raise BackupError("bk_no_admin")
            argv = ["pkexec", *argv]
        rc, out = capture(argv, 600)
    added = [p for p in wanted if f"added {p.name}" in out.splitlines()]
    if not added:
        raise BackupError("bk_failed")
    for p in added:                                              # this user's own settings need no password
        options = [w for k, v in p.options if _WORD.fullmatch(k) and _WORD.fullmatch(v) for w in ("-o", f"{k}={v}")]
        if options:
            capture(["lpoptions", "-p", p.name, *options], 60)
        if p.default:
            capture(["lpoptions", "-d", p.name], 60)
    return [p.name for p in added]
