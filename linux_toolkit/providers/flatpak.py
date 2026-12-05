"""Flatpak with Flathub. New installations are for the current user only; nothing needs the administrator."""
from __future__ import annotations

import re

from ..core.errors import ToolkitError
from ..core.plan import Step
from .base import Package, Provider, SearchResult, check_query

FLATHUB = "https://dl.flathub.org/repo/flathub.flatpakrepo"
_REF = re.compile(r"^[A-Za-z][A-Za-z0-9_-]*(\.[A-Za-z0-9_-]+){2,}(//[A-Za-z0-9_.-]+)?$")


def check_ref(ref: str) -> str:
    if not isinstance(ref, str) or not _REF.match(ref):
        raise ToolkitError("invalid_package", name=str(ref))
    return ref


class FlatpakProvider(Provider):
    id = "flatpak"
    immutable_ok = True

    def _user(self, *args):
        return Step(("flatpak", *args))

    def search(self, query):
        out = self._ask(["flatpak", "search", "--columns=application,version,description", check_query(query)], 180)
        rows = (line.split("\t") for line in out.splitlines())
        return [SearchResult(r[0], r[2], r[1]) for r in rows if len(r) == 3]

    def install(self, names):
        refs = [check_ref(n) for n in names]
        steps = [self._user("remote-add", "--user", "--if-not-exists", "flathub", FLATHUB),
                 self._user("install", "--user", "-y", "flathub", *refs)]
        return self._plan("install", refs, steps)

    def _scoped(self, operation, verb, extra, name):
        """The command in the scope the application is actually installed in."""
        ref = check_ref(name)
        scope = self._scope(ref)
        if scope is None:
            raise ToolkitError("not_installed", name=ref)
        argv = ("flatpak", verb, f"--{scope}", "-y", *extra, ref)
        return Step(argv, privileged=scope == "system")

    def uninstall(self, names):
        refs = [check_ref(n) for n in names]
        return self._plan("uninstall", refs, [self._scoped("uninstall", "uninstall", (), r) for r in refs])

    def update(self, names=None):
        if names is None:
            return self._plan("update", [], [self._user("update", "--user", "-y"),
                                             Step(("flatpak", "update", "--system", "-y"), privileged=True)])
        refs = [check_ref(n) for n in names]
        return self._plan("update", refs, [self._scoped("update", "update", (), r) for r in refs])

    def repair(self, names):
        refs = [check_ref(n) for n in names]
        return self._plan("repair", refs, [self._scoped("repair", "install", ("--reinstall", "flathub"), r) for r in refs])

    def list_installed(self):
        out = self._ask(["flatpak", "list", "--app", "--columns=application,version,installation,branch"])
        rows = ([c.strip() for c in line.split("\t")] for line in out.splitlines())
        return [Package(r[0], r[1] or r[3], "", r[2] + ("//" + r[3] if r[3] else "")) for r in rows if len(r) == 4]

    def list_updates(self):
        out = self._ask(["flatpak", "remote-ls", "--updates", "--app", "--columns=application,version"], 300)
        rows = (line.split("\t") for line in out.splitlines())
        return [Package(r[0].strip(), "", r[1].strip() if len(r) > 1 else "") for r in rows if r[0].strip()]

    def _match(self, ref):
        app, _, branch = ref.partition("//")
        for package in self.list_installed():
            scope, _, have = package.scope.partition("//")
            if package.name == app and (not branch or have == branch):
                return package, scope
        return None

    def _scope(self, ref):
        found = self._match(ref)
        return (found[1] if found[1] == "user" else "system") if found else None

    def get_version(self, name):
        found = self._match(check_ref(name))
        return found[0].version if found else None
