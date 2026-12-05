"""One lifecycle for every application: which sources exist here, what is installed, and the plan for each action."""
from __future__ import annotations

import os
import shutil
from dataclasses import dataclass
from typing import Callable, Optional

from . import runner
from .catalog import Application, Catalog
from .errors import ToolkitError, UnsupportedOperation
from .plan import Plan
from .platform import SystemInfo


@dataclass(frozen=True)
class Source:
    kind: str                   # package, flatpak, snap, recipe
    provider: str               # apt, dnf ..., flatpak, snap, recipe
    names: tuple                # packages / refs / recipe id
    fallback: tuple = ()

    @property
    def label(self) -> str:
        return f"{self.provider}: {' '.join(self.names)}"


@dataclass(frozen=True)
class Status:
    installed: bool
    source: Optional[Source] = None
    version: str = ""
    names: tuple = ()           # what is really installed (the fallback package, perhaps)


class Snapshot:
    """The installed packages, asked once per package system, so a whole catalog can be checked quickly."""

    def __init__(self, providers: dict):
        self.providers = providers
        self._seen: dict = {}

    def packages(self, provider: str) -> list:
        if provider not in self._seen:
            try:
                self._seen[provider] = self.providers[provider].list_installed()
            except ToolkitError:
                self._seen[provider] = []
        return self._seen[provider]


class ApplicationManager:
    def __init__(self, system: SystemInfo, catalog: Catalog, providers: dict, recipes, which: Callable = shutil.which,
                 start: Callable = runner.start_detached):
        self.system, self.catalog, self.providers, self.recipes = system, catalog, providers, recipes
        self.which, self.start = which, start

    # ----- what can be done here
    def sources(self, app: Application) -> list:
        """The sources usable on this computer, in the catalog's order of preference."""
        arches = app.data["architecture"]
        if "any" not in arches and self.system.arch not in arches:
            return []
        out = []
        for entry in app.sources:
            kind = entry["type"]
            if kind == "package":
                native = self.system.native
                if native and native in entry["packages"] and self.providers[native].is_available():
                    out.append(Source(kind, native, tuple(entry["packages"][native]),
                                      tuple(entry.get("fallback", {}).get(native, ()))))
            elif kind == "recipe":
                if self.recipes.available(entry["recipe"]):
                    out.append(Source(kind, "recipe", (entry["recipe"],)))
            elif self.providers[kind].is_available():
                name = entry["ref"] + ("//" + entry["branch"] if entry.get("branch") else "") if kind == "flatpak" \
                    else entry["name"]
                out.append(Source(kind, kind, (name,)))
        return out

    def unavailable_reason(self, app: Application) -> str:
        """A code for why nothing can be installed ('' when something can)."""
        if self.sources(app):
            return ""
        if not app.sources:
            return "website_only"
        arches = app.data["architecture"]
        if "any" not in arches and self.system.arch not in arches:
            return "wrong_architecture"
        if any(s["type"] == "flatpak" for s in app.sources) and not self.system.has("flatpak"):
            return "needs_flatpak"
        return "wrong_distribution"

    def _installed_sources(self, app: Application) -> list:
        """Every source that can be asked, including those that cannot install here any more."""
        out = list(self.sources(app))
        for entry in app.sources:
            if entry["type"] == "recipe" and all(s.kind != "recipe" for s in out) and self.system.native:
                out.append(Source("recipe", "recipe", (entry["recipe"],)))
        return out

    def status(self, app: Application, snapshot: Optional[Snapshot] = None) -> Status:
        snapshot = snapshot or Snapshot(self.providers)
        for source in self._installed_sources(app):
            if source.kind == "recipe":
                version = self.recipes.installed(source.names[0])
                if version is not None:
                    return Status(True, source, version, source.names)
                continue
            have = {}
            for package in snapshot.packages(source.provider):
                have[package.name] = package
                if source.kind == "flatpak" and "//" in package.scope:
                    have[f"{package.name}//{package.scope.split('//', 1)[1]}"] = package
            for names in (source.names, source.fallback):
                if names and all(n in have for n in names):
                    return Status(True, source, have[names[0]].version, tuple(names))
        return Status(False)

    # ----- plans
    def _pick(self, app: Application, provider: Optional[str]) -> Source:
        sources = self.sources(app)
        if provider:                                     # the user's choice is never swapped for another one
            sources = [s for s in sources if s.provider == provider]
        if not sources:
            raise ToolkitError(self.unavailable_reason(app) or "provider_unavailable", name=app.id, provider=provider or "")
        return sources[0]

    def plan(self, operation: str, app: Application, provider: Optional[str] = None,
             status: Optional[Status] = None) -> Plan:
        """The steps for install / uninstall / update / repair. May use the network (recipes): call from a worker."""
        if operation == "install":
            source = self._pick(app, provider)
            names = source.names
        elif operation in ("uninstall", "update", "repair"):
            status = status or self.status(app)
            if not status.installed or status.source is None:
                raise ToolkitError("not_installed", name=app.id)
            source, names = status.source, status.names
        else:
            raise ToolkitError("unknown_operation", name=operation)
        if source.kind == "recipe":
            action = getattr(self.recipes, operation, None)
            if action is None:
                raise UnsupportedOperation("recipe", operation)
            plan = action(source.names[0])
        else:
            plan = getattr(self.providers[source.provider], operation)(list(names))
            if operation == "install" and source.fallback:
                plan.details["fallback"] = list(source.fallback)
        plan.target = app.id
        plan.source = source.provider
        return plan

    def verify(self, app: Application) -> Status:
        status = self.status(app)
        check = app.data["verification_method"]
        if status.installed and check["type"] == "command" and not self.which(check["value"]):
            return Status(False, status.source, status.version, status.names)
        return status

    # ----- starting
    def launch_command(self, app: Application, status: Status) -> Optional[list]:
        if not status.installed or status.source is None:
            return None
        if status.source.kind == "flatpak":
            ref, _, branch = status.names[0].partition("//")
            return ["flatpak", "run", *(["--branch=" + branch] if branch else []), ref]
        command = app.data["launch_command"]
        if not command or app.data["terminal"]:
            return None
        found = self.which(command[0]) or self.which(command[0], path=os.path.expanduser("~/.local/bin"))
        return [found, *command[1:]] if found else None

    def launch(self, app: Application, status: Optional[Status] = None) -> int:
        command = self.launch_command(app, status or self.status(app))
        if not command:
            raise ToolkitError("cannot_launch", name=app.id)
        return self.start(command)
