"""Arch Linux, Manjaro and relatives."""
from __future__ import annotations

import re

from .base import Package, Provider, SearchResult, check_names, check_query

_HIT = re.compile(r"^[^\s/]+/(\S+) (\S+)")
_UPDATE = re.compile(r"^(\S+) (\S+) -> (\S+)")


class PacmanProvider(Provider):
    id = "pacman"

    def search(self, query):
        out = self._ask(["pacman", "-Ss", "--", re.escape(check_query(query))], ok=(0, 1))
        results, current = [], None
        for line in out.splitlines():
            m = _HIT.match(line)
            if m:
                current = m
            elif current and line.startswith(" "):
                results.append(SearchResult(current[1], line.strip(), current[2]))
                current = None
        return results

    def install(self, names):
        names = check_names(names)
        return self._plan("install", names, [self._root("pacman", "-S", "--noconfirm", "--needed", "--", *names)])

    def uninstall(self, names):
        names = check_names(names)
        return self._plan("uninstall", names, [self._root("pacman", "-R", "--noconfirm", "--", *names)])

    def update(self, names=None):
        if names is not None:                   # Arch does not support upgrading single packages
            self._unsupported("update_single")
        return self._plan("update", [], [self._root("pacman", "-Syu", "--noconfirm")])

    def repair(self, names):
        names = check_names(names)
        return self._plan("repair", names, [self._root("pacman", "-S", "--noconfirm", "--", *names)])

    def list_installed(self):
        rows = (line.split() for line in self._ask(["pacman", "-Q"]).splitlines())
        return [Package(r[0], r[1]) for r in rows if len(r) == 2]

    def list_updates(self):
        out = self._ask(["pacman", "-Qu"], ok=(0, 1))
        found = (_UPDATE.match(line) for line in out.splitlines())
        return [Package(m[1], m[2], m[3]) for m in found if m]
