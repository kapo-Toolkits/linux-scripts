"""Fedora and the Red Hat family."""
from __future__ import annotations

from .base import Package, SearchResult, check_names, check_query
from .rpm import RpmProvider


class DnfProvider(RpmProvider):
    id = "dnf"

    def _change(self, operation, verb, names):
        names = check_names(names)
        return self._plan(operation, names, [self._root("dnf", verb, "-y", "--", *names)])

    def search(self, query):
        out = self._ask(["dnf", "-q", "search", "--", check_query(query)], 180)
        results = []
        for line in out.splitlines():
            head, sep, summary = line.strip().partition(" : ") if " : " in line else line.strip().partition("\t")
            name, dot, _arch = head.strip().rpartition(".")
            if sep and dot and " " not in name:
                results.append(SearchResult(name, summary.strip()))
        return results

    def install(self, names):
        return self._change("install", "install", names)

    def uninstall(self, names):
        return self._change("uninstall", "remove", names)

    def update(self, names=None):
        if names is None:
            return self._plan("update", [], [self._root("dnf", "upgrade", "-y")])
        return self._change("update", "upgrade", names)

    def repair(self, names):
        return self._change("repair", "reinstall", names)

    def refresh(self):
        return self._plan("refresh", [], [self._root("dnf", "makecache")])

    def list_updates(self):
        out = self._ask(["dnf", "-q", "check-update"], 300, ok=(0, 100))
        found = []
        for line in out.splitlines():
            if line.startswith("Obsoleting"):
                break
            parts = line.split()
            if len(parts) == 3 and "." in parts[0]:
                found.append(Package(parts[0].rpartition(".")[0], "", parts[1]))
        return found
