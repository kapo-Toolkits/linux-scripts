"""Updating Linux Toolkit itself, from the git folder it came from. No UI.

Two kinds of copy can be updated:
  installed  ./install.sh linux-toolkit wrote ``install-source`` into the copy: the folder it came from, the prefix,
             the commit and the branch.  Updating brings that folder forward and installs from it again.
  checkout   the toolkit runs straight from a git folder.  Updating brings the folder forward.

Looking for updates fetches from the project's own GitHub repository and changes no file.  Updating merges exactly the
commit that was shown (fast-forward only, no second download) and then runs that folder's install.sh as the user.
Nothing here runs unless the user asks for it."""
from __future__ import annotations

import os
import re
import shlex
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

from ..core import runner
from ..core.errors import ToolkitError
from ..core.paths import REPO_ROOT
from ..core.plan import Plan, Step

SOURCE_FILE = "install-source"
TARGET = "linux-toolkit"
_OFFICIAL = re.compile(r"(https://github\.com/|git@github\.com:|ssh://git@github\.com/)kapo-Toolkits/linux-scripts(\.git)?/?")
_SHA = re.compile(r"[0-9a-f]{40}")
_BRANCH = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/-]*")
_QUIET = (("GIT_TERMINAL_PROMPT", "0"),)            # never wait for a password nobody can see


def official(url: str) -> bool:
    return bool(_OFFICIAL.fullmatch(url))


@dataclass(frozen=True)
class Copy:
    """The running copy and where its updates come from."""
    kind: str                       # installed, checkout
    root: Path                      # the running copy
    source: Path                    # the git folder
    prefix: Optional[Path]          # installed copies only
    commit: str                     # of the running copy; "" when it was not recorded
    branch: str                     # "" for a checkout: whatever it is on


@dataclass(frozen=True)
class Status:
    copy: Copy
    state: str                      # current, available (download), reinstall (the folder is ahead), unknown
    branch: str
    target: str                     # the commit an update ends on
    pull: bool                      # the folder itself has to move forward
    count: int                      # changes the running copy lacks; 0 when that cannot be told
    commits: tuple                  # ((short id, title), ...), newest first, at most 30
    changed: tuple                  # files the user changed in the folder


class Git:
    def __init__(self, folder: Path, capture: Callable = runner.capture):
        self.folder, self.capture = folder, capture

    def __call__(self, *args: str, timeout: int = 60) -> tuple:
        code, out = self.capture(["git", "-C", str(self.folder), *args], timeout=timeout, env=_QUIET)
        if code == 127:
            raise ToolkitError("update_no_git")
        return code, out.rstrip("\n")

    def line(self, *args: str) -> str:
        code, out = self(*args)
        return out.strip() if code == 0 else ""


def running_copy(root: Path = REPO_ROOT, capture: Callable = runner.capture) -> Copy:
    record = root / SOURCE_FILE
    if record.is_file():
        lines = record.read_text(encoding="utf-8", errors="replace").split("\n") + [""] * 4
        source, prefix, commit, branch = lines[:4]
        if not os.path.isabs(source) or not os.path.isabs(prefix):
            raise ToolkitError("update_no_source")
        return Copy("installed", root, Path(source), Path(prefix), commit if _SHA.fullmatch(commit) else "",
                    branch if _BRANCH.fullmatch(branch) else "")
    if (root / ".git").exists():
        return Copy("checkout", root, root, None, Git(root, capture).line("rev-parse", "HEAD"), "")
    raise ToolkitError("update_no_source")


def check(copy: Copy, capture: Callable = runner.capture, trusted: Callable = official) -> Status:
    """Ask GitHub what is new. Changes no file."""
    source = copy.source
    if not (source / "install.sh").is_file() or not (source / "linux_toolkit" / "__init__.py").is_file():
        raise ToolkitError("update_source_gone", path=str(source))
    git = Git(source, capture)
    top = git.line("rev-parse", "--show-toplevel")
    if not top or os.path.realpath(top) != os.path.realpath(source):
        raise ToolkitError("update_not_git", path=str(source))
    branch = git.line("symbolic-ref", "--quiet", "--short", "HEAD")
    if not _BRANCH.fullmatch(branch):
        raise ToolkitError("update_no_branch", path=str(source))
    if copy.branch and branch != copy.branch:
        raise ToolkitError("update_other_branch", path=str(source), expected=copy.branch, actual=branch)
    url = git.line("config", "--get", "remote.origin.url")
    if not trusted(url):
        raise ToolkitError("update_foreign_remote", url=url or "-")
    code, _ = git("fetch", "--quiet", "--no-tags", "origin", branch, timeout=120)
    if code != 0:
        raise ToolkitError("update_fetch", status=code, path=str(source))
    head, fetched = git.line("rev-parse", "HEAD"), git.line("rev-parse", "FETCH_HEAD")
    if not _SHA.fullmatch(head) or not _SHA.fullmatch(fetched):
        raise ToolkitError("update_not_git", path=str(source))
    behind = int(git.line("rev-list", "--count", f"{head}..{fetched}") or 0)
    ahead = int(git.line("rev-list", "--count", f"{fetched}..{head}") or 0)
    if behind and ahead:
        raise ToolkitError("update_diverged", path=str(source))
    changed = tuple(x[3:] for x in git("status", "--porcelain", "--untracked-files=no")[1].splitlines())
    if behind and changed:
        raise ToolkitError("update_dirty", path=str(source), files=", ".join(changed[:5]))
    target = fetched if behind else head
    if behind:
        state = "available"
    elif not copy.commit:
        state = "unknown"
    else:
        state = "current" if copy.commit == target else "reinstall"
    count: int = 0
    commits: tuple = ()
    if copy.commit and copy.commit != target:
        span = f"{copy.commit}..{target}"
        count = int(git.line("rev-list", "--count", span) or 0)
        log = git.line("log", "--format=%h%x09%s", "-n", "30", span)
        commits = tuple(tuple(x.split("\t", 1)) for x in log.splitlines() if "\t" in x)
    return Status(copy, state, branch, target, bool(behind), count, commits, changed)


def _writable(path: Path) -> bool:
    while not path.exists():
        path = path.parent
    return os.access(path, os.W_OK)


def terminal_command(status: Status) -> str:
    """The same update, for a copy installed where only an administrator may write."""
    source = shlex.quote(str(status.copy.source))
    pull = f"git -C {source} merge --ff-only {status.target} && " if status.pull else ""
    return f"{pull}{source}/install.sh --prefix {shlex.quote(str(status.copy.prefix))} {TARGET}"


def plan(status: Status, writable: Callable = _writable) -> Plan:
    copy, steps = status.copy, []
    if status.pull:
        steps.append(Step(("git", "-C", str(copy.source), "merge", "--ff-only", status.target), env=_QUIET, timeout=300))
    prefix = copy.prefix                                    # set for installed copies only
    if prefix and status.state != "current":
        if not all(writable(prefix / part) for part in (f"lib/{TARGET}", "bin", "share")):
            raise ToolkitError("update_not_writable", command=terminal_command(status))
        steps.append(Step(("bash", str(copy.source / "install.sh"), "--prefix", str(prefix), TARGET), timeout=1800))
    if not steps:
        raise ToolkitError("update_nothing")
    details = {"version": f"{copy.commit[:7] or '?'} → {status.target[:7]}", "folder": str(copy.source),
               "branch": status.branch, "explain": "update.explain"}
    if status.commits:
        details["changes"] = "\n".join(f"{sha}  {title}" for sha, title in status.commits)
    return Plan("self_update", "Linux Toolkit", "git", steps, details)


def restart_command(copy: Copy) -> list:
    if copy.prefix:
        return [str(copy.prefix / "bin" / TARGET)]
    return [sys.executable, str(copy.root / "scripts" / "run-v2.py")]
