"""FreeBSD and GhostBSD. Commands as documented in pkg(8); not yet run by this project on a real FreeBSD."""
from __future__ import annotations

import re

from .base import Package, Provider, SearchResult, check_names, check_query

_HIT = re.compile(r"^(\S+)-([^-\s]+)\s+(.*)$")
_OLD = re.compile(r"^(\S+)-([^-\s]+)\s+<\s.*has ([^)\s]+)\)")


class PkgProvider(Provider):
    id = "pkg"

    def _change(self, operation, args, names):
        names = check_names(names)
        return self._plan(operation, names, [self._root("pkg", *args, "--", *names)])

    def search(self, query):
        out = self._ask(["pkg", "search", "--", check_query(query)], ok=(0, 1, 70))      # 70: nothing found
        found = (_HIT.match(line) for line in out.splitlines())
        return [SearchResult(m[1], m[3].strip(), m[2]) for m in found if m]

    def install(self, names):
        return self._change("install", ["install", "-y"], names)

    def uninstall(self, names):
        return self._change("uninstall", ["delete", "-y"], names)

    def update(self, names=None):
        if names is None:
            return self._plan("update", [], [self._root("pkg", "upgrade", "-y")])
        return self._change("update", ["upgrade", "-y"], names)

    def repair(self, names):
        return self._change("repair", ["install", "-f", "-y"], names)

    def refresh(self):
        return self._plan("refresh", [], [self._root("pkg", "update")])

    def list_installed(self):
        rows = (line.split("\t") for line in self._ask(["pkg", "query", "%n\t%v"]).splitlines())
        return [Package(r[0], r[1]) for r in rows if len(r) == 2]

    def list_updates(self):
        found = (_OLD.match(line) for line in self._ask(["pkg", "version", "-vRL="], 180).splitlines())
        return [Package(m[1], m[2], m[3]) for m in found if m]
