"""Debian, Ubuntu, Linux Mint and relatives."""
from __future__ import annotations

import re
from typing import Optional

from .base import Package, Provider, SearchResult, check_names, check_query

_ENV = (("DEBIAN_FRONTEND", "noninteractive"),)
_UPGRADE = re.compile(r"^Inst (\S+) (?:\[([^\]]*)\] )?\((\S+)")


class AptProvider(Provider):
    id = "apt"

    def _apt(self, *args):
        return self._root("apt-get", *args, env=_ENV)

    def search(self, query):
        out = self._ask(["apt-cache", "search", "--", check_query(query)])
        rows = (line.partition(" - ") for line in out.splitlines())
        return [SearchResult(name, summary) for name, sep, summary in rows if sep]

    def install(self, names):
        names = check_names(names)
        # --no-remove: installing something must never take other packages away without being asked
        return self._plan("install", names, [self._apt("install", "-y", "--no-remove", "--", *names)])

    def uninstall(self, names):
        names = check_names(names)
        return self._plan("uninstall", names, [self._apt("remove", "-y", "--", *names)])

    def update(self, names=None):
        if names is None:
            return self._plan("update", [], [self._apt("update"), self._apt("upgrade", "-y")])
        names = check_names(names)
        return self._plan("update", names, [self._apt("install", "-y", "--no-remove", "--only-upgrade", "--", *names)])

    def repair(self, names):
        names = check_names(names)
        return self._plan("repair", names, [self._apt("install", "-y", "--no-remove", "--reinstall", "--", *names)])

    def refresh(self):
        return self._plan("refresh", [], [self._apt("update")])

    def list_installed(self):
        out = self._ask(["dpkg-query", "-W", "-f=${db:Status-Abbrev}\t${Package}\t${Version}\n"])
        rows = (line.split("\t") for line in out.splitlines())
        return [Package(r[1], r[2]) for r in rows if len(r) == 3 and r[0].startswith("ii")]

    def list_updates(self):
        out = self._ask(["apt-get", "-s", "upgrade"], 180)
        found = (_UPGRADE.match(line) for line in out.splitlines())
        return [Package(m[1], m[2] or "", m[3]) for m in found if m]

    def get_version(self, name) -> Optional[str]:
        name = check_names([name])[0]
        self.require()
        rc, out = self.capture(["dpkg-query", "-W", "-f=${db:Status-Abbrev}\t${Version}", name], 30)
        status, _, version = out.partition("\t")
        return version.strip() if rc == 0 and status.startswith("ii") else None
