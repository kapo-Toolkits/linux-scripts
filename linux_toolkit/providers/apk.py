"""Alpine Linux."""
from __future__ import annotations

import re

from .base import Package, Provider, SearchResult, check_names, check_query

_NAME_VERSION = re.compile(r"^(.+?)-(\d[^-\s]*-r\d+)(?:\s|$)")


class ApkProvider(Provider):
    id = "apk"

    def _change(self, operation, args, names):
        names = check_names(names)
        return self._plan(operation, names, [self._root("apk", *args, "--", *names)])

    def search(self, query):
        out = self._ask(["apk", "search", "-v", "--", check_query(query)])
        results = []
        for line in out.splitlines():
            head, _, summary = line.partition(" - ")
            m = _NAME_VERSION.match(head)
            if m:
                results.append(SearchResult(m[1], summary.strip(), m[2]))
        return results

    def install(self, names):
        return self._change("install", ["add"], names)

    def uninstall(self, names):
        return self._change("uninstall", ["del"], names)

    def update(self, names=None):
        if names is None:
            return self._plan("update", [], [self._root("apk", "update"), self._root("apk", "upgrade")])
        return self._change("update", ["upgrade"], names)

    def repair(self, names):
        return self._change("repair", ["fix"], names)

    def refresh(self):
        return self._plan("refresh", [], [self._root("apk", "update")])

    def list_installed(self):
        out = self._ask(["apk", "list", "--installed"])
        found = (_NAME_VERSION.match(line) for line in out.splitlines())
        return [Package(m[1], m[2]) for m in found if m]

    def list_updates(self):
        out = self._ask(["apk", "version", "-l", "<"])
        found = []
        for line in out.splitlines():
            parts = line.split()
            m = _NAME_VERSION.match(parts[0]) if len(parts) >= 3 and parts[1] == "<" else None
            if m:
                found.append(Package(m[1], m[2], parts[2]))
        return found
