"""The printer driver's own settings (paper type, quality, borderless, colour adjustment ...) on CUPS. No UI, no Qt.

The list is the driver's: it is read from the printer's PPD as the local CUPS server hands it out, with the driver's own groups
and names. Qt has no public way to give such options to a print job, so a job with changed settings is rendered to a PDF and
handed to ``lp`` with ``-o name=value`` (an argument list, never a shell). Only names and values that the driver itself listed
are ever passed on. Without CUPS (Windows) or without a PPD (driverless queues without one) the list is simply empty.
"""
from __future__ import annotations

import re
import shutil
import subprocess
import urllib.parse
import urllib.request
from dataclasses import dataclass

CUPS_URL = "http://localhost:631/printers/{}.ppd"
# What the main panel already decides (paper, two-sided, resolution), and the PostScript twin of the paper size
OWNED_BY_PANEL = ("PageSize", "PageRegion", "Duplex", "Resolution")
_WORD = re.compile(r"^[A-Za-z0-9_.+-]+$")
_OPEN_UI = re.compile(r"^\*(?:JCL)?OpenUI\s+\*(\w+)(?:/([^:]*))?:\s*(\w+)")


@dataclass(frozen=True)
class Option:
    key: str
    label: str
    group: str
    choices: tuple          # ((value, label), ...)
    default: str


def _text(s: str) -> str:
    """PPD translation strings write unusual bytes as <hex>."""
    def hexed(m):
        try:
            return bytes.fromhex(m.group(1)).decode("utf-8", "replace")
        except ValueError:
            return m.group(0)
    return re.sub(r"<((?:[0-9A-Fa-f]{2})+)>", hexed, s).strip()


def parse_ppd(ppd: str) -> tuple[list, tuple]:
    """-> (options in the driver's order, the paper size names the driver knows)."""
    options, papers = [], ()
    group, current, choices, defaults = "", None, [], {}
    lines = ppd.splitlines()
    for line in lines:
        m = re.match(r"^\*Default(\w+):\s*(\S+)", line)
        if m:
            defaults.setdefault(m.group(1), m.group(2))
    for line in lines:
        if line.startswith("*OpenGroup:"):
            name = line.split(":", 1)[1].strip()
            group = _text(name.split("/", 1)[-1])
        elif line.startswith("*CloseGroup:"):
            group = ""
        elif current is None:
            m = _OPEN_UI.match(line)
            if m:
                current, choices = (m.group(1), _text(m.group(2) or m.group(1)), m.group(3)), []
        elif re.match(r"^\*(?:JCL)?CloseUI:", line):
            key, label, kind = current
            values = tuple(v for v, _ in choices)
            if key == "PageSize":
                papers = values
            if key not in OWNED_BY_PANEL and kind in ("PickOne", "Boolean") and len(values) > 1 and _WORD.match(key):
                default = defaults.get(key)
                options.append(Option(key, label, group, tuple(choices), default if default in values else values[0]))
            current = None
        else:
            m = re.match(r"^\*{}\s+([^/:]+)(?:/([^:]*))?:".format(re.escape(current[0])), line)
            if m and _WORD.match(m.group(1).strip()):
                value = m.group(1).strip()
                choices.append((value, _text(m.group(2) or value)))
    return options, papers


def parse_constraints(ppd: str) -> list:
    """The driver's pairs that do not go together: ((option, value), (option, value))."""
    rules = []
    for line in ppd.splitlines():
        m = re.match(r"^\*(?:cups)?UIConstraints:\s*\*(\w+)\s+([^*\s]+)\s+\*(\w+)\s+([^*\s\"]+)\s*$", line)
        if m:
            rules.append(((m.group(1), m.group(2)), (m.group(3), m.group(4))))
    return rules


def load_constraints(printer: str | None) -> list:
    return parse_constraints(fetch_ppd(printer)) if printer and available() else []


def conflicts(rules, options, chosen: dict, paper: str) -> list:
    """The chosen settings that cannot work together with each other or with the paper, as (chosen option, the other one)."""
    now = {o.key: o.default for o in options}
    now.update(chosen)
    if paper:
        now["PageSize"] = paper
    out = []
    for a, b in rules:
        if now.get(a[0]) != a[1] or now.get(b[0]) != b[1]:
            continue
        for mine, other in ((a[0], b[0]), (b[0], a[0])):
            if mine in chosen:
                if not any(mine == m or other == m for m, _ in out):
                    out.append((mine, other))
                break
    return out


def available() -> bool:
    return shutil.which("lp") is not None


def fetch_ppd(printer: str, opener=None) -> str:
    """The PPD of a queue from this computer's CUPS ('' when there is none)."""
    url = CUPS_URL.format(urllib.parse.quote(printer, safe=""))
    # the print server is this computer: a proxy set for the web must not be asked about it
    opener = opener or urllib.request.build_opener(urllib.request.ProxyHandler({})).open
    try:
        with opener(url, timeout=5) as r:
            data = r.read(8 * 1024 * 1024)
    except (OSError, ValueError):
        return ""
    return data.decode("utf-8", "replace") if data.startswith(b"*PPD-Adobe") else ""


def load(printer: str | None) -> tuple[list, tuple]:
    """(options, paper names) of the printer; ([], ()) when it has nothing to offer here."""
    if not printer or not available():
        return [], ()
    return parse_ppd(fetch_ppd(printer))


def changed(options, values: dict) -> dict:
    """The saved values that mean something for this driver: listed there, and different from its default."""
    out = {}
    for o in options:
        v = values.get(o.key)
        if v is not None and v != o.default and v in [c for c, _ in o.choices]:
            out[o.key] = v
    return out


def lp_command(printer: str, pdf: str, options, values: dict, *, copies: int = 1, collate: bool = True, paper: str = "",
               papers: tuple = (), sides: str = "one-sided", gray: bool = False, title: str = "PrintHub", job: tuple = ()) -> list:
    """The ``lp`` argument list for a rendered PDF."""
    if not printer or printer.startswith("-"):
        raise ValueError("bad printer name")
    chosen = changed(options, values)
    cmd = ["lp", "-d", printer, "-n", str(max(1, int(copies))), "-t", title]
    # the PDF is already laid out on the paper in real size: nothing may rescale it
    opts = ["print-scaling=none", "sides=" + sides]
    if copies > 1:
        opts.append("collate=" + ("true" if collate else "false"))
    if paper and _WORD.match(paper):
        listed = paper in papers or paper.startswith("Custom.")
        opts.append(("PageSize=" if listed else "media=") + paper)
    if gray:
        opts.append("print-color-mode=monochrome")
        for o in options:                                   # the driver's own switch, unless the user set it
            if o.key == "Color" and "Color" not in chosen and "Grayscale" in [c for c, _ in o.choices]:
                chosen["Color"] = "Grayscale"
    opts += ["{}={}".format(k, v) for k, v in chosen.items()]
    opts += list(job)
    for o in opts:
        cmd += ["-o", o]
    return cmd + ["--", pdf]


def send(cmd: list, runner=subprocess.run) -> tuple[bool, str]:
    """Hand the job to CUPS. -> (accepted, what lp said)."""
    try:
        p = runner(cmd, capture_output=True, text=True, timeout=120)
    except (OSError, subprocess.SubprocessError) as exc:
        return False, str(exc)
    return p.returncode == 0, (p.stdout + p.stderr).strip()
