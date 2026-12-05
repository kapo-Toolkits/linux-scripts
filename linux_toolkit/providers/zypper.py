"""openSUSE."""
from __future__ import annotations

from .base import Package, SearchResult, check_names, check_query
from .rpm import RpmProvider


def _rows(out: str) -> list:
    return [[c.strip() for c in line.split("|")] for line in out.splitlines() if "|" in line]


class ZypperProvider(RpmProvider):
    id = "zypper"

    def _change(self, operation, args, names):
        names = check_names(names)
        return self._plan(operation, names, [self._root("zypper", "--non-interactive", *args, "--", *names)])

    def search(self, query):
        out = self._ask(["zypper", "--non-interactive", "search", "--", check_query(query)], 180, ok=(0, 104))
        return [SearchResult(r[1], r[2]) for r in _rows(out) if len(r) >= 4 and r[1] != "Name"]

    def install(self, names):
        return self._change("install", ["install"], names)

    def uninstall(self, names):
        return self._change("uninstall", ["remove"], names)

    def update(self, names=None):
        if names is None:
            return self._plan("update", [], [self._root("zypper", "--non-interactive", "update")])
        return self._change("update", ["update"], names)

    def repair(self, names):
        return self._change("repair", ["install", "--force"], names)

    def refresh(self):
        return self._plan("refresh", [], [self._root("zypper", "--non-interactive", "refresh")])

    def list_updates(self):
        out = self._ask(["zypper", "--non-interactive", "list-updates"], 300)
        return [Package(r[2], r[3], r[4]) for r in _rows(out) if len(r) >= 5 and r[2] != "Name"]
