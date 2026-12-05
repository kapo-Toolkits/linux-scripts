"""The page and job settings of the properties window: what they are, what is valid, and what ``lp`` is told. No UI, no Qt."""
from __future__ import annotations

import datetime
import re
from dataclasses import asdict, dataclass

# pages-per-sheet reading order: left->right then down, right->left then down, top->down then right, top->down then left
ORDERS = ("lrtb", "rltb", "tblr", "tbrl")
PAGE_SETS = ("all", "odd", "even")
HOLDS = ("now", "hold", "time")
BANNERS = ("none", "standard", "unclassified", "confidential", "classified", "secret", "topsecret")


@dataclass
class JobSettings:
    custom_paper: bool = False
    paper_w: float = 100.0          # mm
    paper_h: float = 150.0
    own_margins: bool = False
    margin_left: float = 3.5        # mm
    margin_top: float = 3.5
    margin_right: float = 3.5
    margin_bottom: float = 3.5
    order: str = "lrtb"
    page_set: str = "all"
    reverse: bool = False
    hold: str = "now"               # not remembered between runs: a forgotten "hold" would look like a broken printer
    hold_time: str = "12:00"        # local time
    billing: str = ""
    priority: int = 50
    banner_start: str = "none"
    banner_end: str = "none"

    def saved(self) -> dict:
        d = asdict(self)
        d.pop("hold")
        return d

    @classmethod
    def from_dict(cls, data) -> "JobSettings":
        """Only values of the right kind and range are taken; everything else stays at its default."""
        s = cls()
        if not isinstance(data, dict):
            return s
        for key, default in asdict(s).items():
            v = data.get(key, default)
            if isinstance(default, bool):
                ok = isinstance(v, bool)
            elif isinstance(default, (int, float)):
                ok = isinstance(v, (int, float)) and not isinstance(v, bool)
            else:
                ok = isinstance(v, str)
            if ok:
                setattr(s, key, type(default)(v))
        for key, allowed in (("order", ORDERS), ("page_set", PAGE_SETS), ("hold", HOLDS),
                             ("banner_start", BANNERS), ("banner_end", BANNERS)):
            if getattr(s, key) not in allowed:
                setattr(s, key, getattr(cls(), key))
        s.paper_w, s.paper_h = (min(2000.0, max(20.0, x)) for x in (s.paper_w, s.paper_h))
        for key in ("margin_left", "margin_top", "margin_right", "margin_bottom"):
            setattr(s, key, min(100.0, max(0.0, getattr(s, key))))
        s.priority = min(100, max(1, s.priority))
        if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", s.hold_time):
            s.hold_time = cls.hold_time
        s.billing = clean_text(s.billing)
        return s

    def needs_lp(self) -> bool:
        """Job settings travel only with the job: Qt's print dialog cannot carry them."""
        return bool(self.hold != "now" or self.billing or self.priority != 50
                    or self.banner_start != "none" or self.banner_end != "none")


def clean_text(text: str) -> str:
    """Free text for an lp option: printable, no quotes or backslashes (CUPS parses them), not endless."""
    return "".join(c for c in text if c.isprintable() and c not in "\"'\\")[:100].strip()


def arrange_pages(pages: list, page_set: str = "all", reverse: bool = False) -> list:
    """0-based page indices -> the ones to print (odd / even are page numbers as people count them), in printing order."""
    if page_set != "all":
        want = 1 if page_set == "odd" else 0
        pages = [p for p in pages if (p + 1) % 2 == want]
    return list(reversed(pages)) if reverse else list(pages)


def cell_of(slot: int, cols: int, rows: int, order: str) -> tuple:
    """(column, row) of the slot-th page on a sheet."""
    if order in ("tblr", "tbrl"):
        col, row = slot // rows, slot % rows
    else:
        col, row = slot % cols, slot // cols
    if order in ("rltb", "tbrl"):
        col = cols - 1 - col
    return col, row


def utc_time(hhmm: str, now: datetime.datetime | None = None) -> str:
    """CUPS reads job-hold-until times as UTC; the user types local time (the next time the clock shows it)."""
    now = now or datetime.datetime.now().astimezone()
    h, m = (int(x) for x in hhmm.split(":"))
    at = now.replace(hour=h, minute=m, second=0, microsecond=0)
    if at <= now:
        at += datetime.timedelta(days=1)
    return at.astimezone(datetime.timezone.utc).strftime("%H:%M")


def lp_options(s: JobSettings, now: datetime.datetime | None = None) -> list:
    """The ``-o`` words for the job settings that differ from the usual."""
    out = []
    if s.hold == "hold":
        out.append("job-hold-until=indefinite")
    elif s.hold == "time":
        out.append("job-hold-until=" + utc_time(s.hold_time, now))
    if s.billing:
        out.append('job-billing="{}"'.format(clean_text(s.billing)))
    if s.priority != 50:
        out.append("job-priority={}".format(int(s.priority)))
    if s.banner_start != "none" or s.banner_end != "none":
        out.append("job-sheets={},{}".format(s.banner_start, s.banner_end))
    return out


def custom_paper(s: JobSettings) -> str:
    return "Custom.{:g}x{:g}mm".format(round(s.paper_w, 1), round(s.paper_h, 1))
