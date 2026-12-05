"""The common interface. Operations a package system cannot do raise UnsupportedOperation instead of guessing."""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable, NoReturn, Optional

from ..core import runner
from ..core.errors import ToolkitError, UnsupportedOperation
from ..core.plan import Plan, Step
from ..core.platform import SystemInfo

# a package name never starts with "-" (it would be read as an option) and has no spaces or shell characters
PACKAGE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9+._:@~-]{0,200}$")
QUERY_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9+._ -]{0,80}$")


@dataclass(frozen=True)
class Package:
    name: str
    version: str = ""
    new_version: str = ""
    scope: str = ""


@dataclass(frozen=True)
class SearchResult:
    name: str
    summary: str = ""
    version: str = ""


def check_names(names) -> list:
    names = list(names)
    if not names:
        raise ToolkitError("invalid_package", name="")
    for name in names:
        if not isinstance(name, str) or not PACKAGE_RE.match(name):
            raise ToolkitError("invalid_package", name=str(name))
    return names


def check_query(query: str) -> str:
    query = query.strip()
    if not QUERY_RE.match(query):
        raise ToolkitError("invalid_query")
    return query


class Provider:
    id = ""
    command = ""
    immutable_ok = False                 # image-based systems (Fedora Atomic) cannot use the classic manager

    def __init__(self, system: SystemInfo, capture: Callable = runner.capture):
        self.system = system
        self.capture = capture

    # ----- availability
    def is_available(self) -> bool:
        return self.system.has(self.id) and (self.immutable_ok or not self.system.immutable)

    def require(self) -> None:
        if not self.is_available():
            raise ToolkitError("provider_unavailable", provider=self.id)

    def _ask(self, argv: list, timeout: int = 90, ok: tuple = (0,)) -> str:
        self.require()
        rc, out = self.capture(argv, timeout)
        if rc not in ok:
            raise ToolkitError("query_failed", provider=self.id, returncode=rc)
        return out

    def _plan(self, operation: str, names: list, steps: list, **details) -> Plan:
        self.require()
        return Plan(operation, " ".join(names), self.id, steps, dict(details, packages=names))

    def _root(self, *argv: str, env: tuple = ()) -> Step:
        return Step(tuple(argv), privileged=True, env=env)

    def _unsupported(self, operation: str) -> NoReturn:
        raise UnsupportedOperation(self.id, operation)

    # ----- the interface
    def search(self, query: str) -> list:
        self._unsupported("search")

    def install(self, names) -> Plan:
        self._unsupported("install")

    def uninstall(self, names) -> Plan:
        self._unsupported("uninstall")

    def update(self, names=None) -> Plan:
        """names=None: everything this package system manages."""
        self._unsupported("update")

    def repair(self, names) -> Plan:
        self._unsupported("repair")

    def refresh(self) -> Plan:
        """Download new package lists."""
        self._unsupported("refresh")

    def list_installed(self) -> list:
        self._unsupported("list_installed")

    def list_updates(self) -> list:
        self._unsupported("list_updates")

    def verify(self, name: str) -> bool:
        return self.get_version(name) is not None

    def get_version(self, name: str) -> Optional[str]:
        """The installed version, None when it is not installed."""
        name = check_names([name])[0]
        for package in self.list_installed():
            if package.name == name:
                return package.version
        return None
