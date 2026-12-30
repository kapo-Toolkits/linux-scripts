"""OpenBSD. Commands as documented in pkg_add(1) and pkg_info(1); not yet run by this project on a real OpenBSD."""
from __future__ import annotations

import re

from .base import Package, Provider, SearchResult, check_names, check_query

# name-version[-flavor]: the version is the first part after a dash that starts with a digit
_NAME_VERSION = re.compile(r"^(\S+?)-(\d[^-\s]*)(?:-[^\s]+)?(?:\s+(.*))?$")


class PkgAddProvider(Provider):
    id = "pkg_add"

    def _change(self, operation, command, names):
        names = check_names(names)
        return self._plan(operation, names, [self._root(*command, "--", *names)])

    def search(self, query):
        out = self._ask(["pkg_info", "-Q", check_query(query)], 180, ok=(0, 1))
        found = (_NAME_VERSION.match(line.strip()) for line in out.splitlines())
        return [SearchResult(m[1], "", m[2]) for m in found if m]

    def install(self, names):
        return self._change("install", ["pkg_add", "-I"], names)

    def uninstall(self, names):
        return self._change("uninstall", ["pkg_delete", "-I"], names)

    def update(self, names=None):
        if names is None:
            return self._plan("update", [], [self._root("pkg_add", "-Iu")])
        return self._change("update", ["pkg_add", "-Iu"], names)

    def repair(self, names):
        return self._change("repair", ["pkg_add", "-I", "-r", "-D", "installed"], names)

    def list_installed(self):
        found = (_NAME_VERSION.match(line) for line in self._ask(["pkg_info"]).splitlines())
        return [Package(m[1], m[2]) for m in found if m]
