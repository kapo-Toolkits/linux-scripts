"""This user's jobs in the CUPS queue: list, hold, resume, cancel. No UI, no Qt.

The list is asked over IPP with ``ipptool`` (XML answer, so document titles survive whatever is in them); the buttons run
``lp -i <job> -H ...`` and ``cancel``. Argument lists, never a shell. Without these tools (Windows) there is no queue to show.
"""
from __future__ import annotations

import plistlib
import shutil
import subprocess
import tempfile
import urllib.parse
from dataclasses import dataclass

PENDING, HELD, PROCESSING, STOPPED = 3, 4, 5, 6      # IPP job-state

_REQUEST = """{
  OPERATION Get-Jobs
  GROUP operation-attributes-tag
  ATTR charset attributes-charset utf-8
  ATTR naturalLanguage attributes-natural-language en
  ATTR uri printer-uri ipp://localhost/
  ATTR name requesting-user-name $user
  ATTR boolean my-jobs true
  ATTR keyword which-jobs not-completed
  ATTR keyword requested-attributes job-id,job-name,job-state,job-printer-uri,job-printer-state-message
}
"""


@dataclass(frozen=True)
class Job:
    printer: str
    id: int
    title: str
    state: int
    message: str

    @property
    def ref(self) -> str:
        return f"{self.printer}-{self.id}"


def available() -> bool:
    return all(shutil.which(c) for c in ("ipptool", "lp", "cancel"))


def parse_jobs(data: bytes) -> list[Job] | None:
    """The jobs in ipptool's XML answer; None when it is not one."""
    try:
        groups = plistlib.loads(data)["Tests"][0]["ResponseAttributes"]
        return [Job(urllib.parse.unquote(str(g["job-printer-uri"]).rsplit("/", 1)[-1]), int(g["job-id"]),
                    str(g.get("job-name", "")), int(g["job-state"]), str(g.get("job-printer-state-message", "")))
                for g in groups if "job-id" in g]
    except Exception:  # plistlib raises several unrelated types on bad input
        return None


def list_jobs(runner=subprocess.run) -> list[Job] | None:
    """This user's unfinished jobs; None when the queue could not be read (which is not the same as empty)."""
    try:
        with tempfile.NamedTemporaryFile("w", suffix=".test", encoding="utf-8") as f:
            f.write(_REQUEST)
            f.flush()
            p = runner(["ipptool", "-X", "ipp://localhost/", f.name], capture_output=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return None
    return parse_jobs(p.stdout) if p.returncode == 0 else None


def commands(action: str, job: Job) -> list[list[str]]:
    if not job.printer or job.printer.startswith("-"):
        raise ValueError("bad printer name")

    def hold(word):
        return ["lp", "-i", job.ref, "-H", word]
    return {"pause": [hold("hold")], "resume": [hold("resume")],
            "retry": [hold("hold"), hold("resume")],          # a stopped job starts again only after being put aside
            "cancel": [["cancel", job.ref]]}[action]


def act(action: str, job: Job, runner=subprocess.run) -> tuple[bool, str]:
    """Do it. -> (done, what CUPS said when it refused)."""
    try:
        for cmd in commands(action, job):
            p = runner(cmd, capture_output=True, text=True, timeout=15)
            if p.returncode != 0:
                return False, (p.stderr or p.stdout).strip()
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        return False, str(exc)
    return True, ""
