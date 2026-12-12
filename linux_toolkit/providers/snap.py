"""Snap, where it is already present. The toolkit never installs snapd by itself."""
from __future__ import annotations

from .base import Package, Provider, SearchResult, check_names, check_query


class SnapProvider(Provider):
    id = "snap"
    immutable_ok = True

    def _change(self, operation, verb, names):
        names = check_names(names)
        return self._plan(operation, names, [self._root("snap", verb, *names)])

    def search(self, query):
        out = self._ask(["snap", "find", check_query(query)], 120)
        rows = (line.split(None, 4) for line in out.splitlines()[1:])
        return [SearchResult(r[0], r[4], r[1]) for r in rows if len(r) == 5]

    def install(self, names):
        return self._change("install", "install", names)

    def uninstall(self, names):
        return self._change("uninstall", "remove", names)

    def update(self, names=None):
        if names is None:
            return self._plan("update", [], [self._root("snap", "refresh")])
        return self._change("update", "refresh", names)

    def list_installed(self):
        rows = (line.split() for line in self._ask(["snap", "list"]).splitlines()[1:])
        return [Package(r[0], r[1]) for r in rows if len(r) > 1]

    def list_updates(self):
        out = self._ask(["snap", "refresh", "--list"], 120)
        rows = (line.split() for line in out.splitlines()[1:])
        return [Package(r[0], "", r[1]) for r in rows if len(r) > 1]
