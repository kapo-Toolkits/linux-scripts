"""Programs that need more than a package name: the publisher's repository or release, with its checks
(key fingerprints, SHA-256). The logic is installer/extras.py; this is the fixed list the catalog may name."""
from __future__ import annotations

import os
import tempfile
from typing import Callable, Optional

from ..core.errors import ToolkitError, UnsupportedOperation
from ..core.plan import Plan, script_step
from . import components

_PM = {"apt": "apt-get", "dnf": "dnf", "pacman": "pacman", "zypper": "zypper", "apk": "apk"}
_ARCH = {"x86_64": "x86_64", "aarch64": "aarch64"}
IDS = ("claude", "vscode", "virtualbox", "codex", "flutter", "flutter-linux", "dart", "android-studio", "tern", "tabby",
       "electerm", "bruno", "discord", "rustdesk", "tetheron", "twindesk", "brave", "etcher", "ventoy", "filee", "winboat", "raven", "artcraft")
# release-based recipes fetch the newest release, so running them again is the update
_REINSTALL_UPDATES = {"codex", "tabby", "electerm", "bruno", "discord", "rustdesk", "tetheron", "twindesk", "etcher", "ventoy",
                      "filee", "winboat", "raven", "artcraft", "android-studio"}
# these come from a package repository: apt updates just that package
_APT_PACKAGE = {"claude": "claude-desktop", "vscode": "code", "virtualbox": "virtualbox-7.2", "dart": "dart",
                "brave": "brave-browser"}


def extras():
    return components.load("extras", "installer", "common")


class Recipes:
    def __init__(self, system, module: Optional[Callable] = None):
        self.system = system
        self._module = module or extras

    @property
    def x(self):
        return self._module()

    @property
    def pm(self) -> str:
        return _PM.get(self.system.native or "", "")

    def _program(self, recipe: str) -> dict:
        for program in self.x.PROGRAMS:
            if program["id"] == recipe and recipe in IDS:
                return program
        raise ToolkitError("unknown_recipe", name=recipe)

    def available(self, recipe: str) -> bool:
        if not self.system.is_linux or self.system.immutable or not self.pm:
            return False
        return bool(self.x.native_route(self._program(recipe), self.pm, _ARCH.get(self.system.arch, self.system.arch)))

    def installed(self, recipe: str) -> Optional[str]:
        """The version ('' when installed but unknown), or None."""
        x = self.x
        program = self._program(recipe)
        found: object
        if program["kind"] == "github":
            found = x.deb_installed(program["package"], program["cmd"])
        else:
            probes = {
                "claude": x.claude_installed, "brave": x.brave_installed, "etcher": x.etcher_installed,
                "vscode": lambda: x.deb_installed("code", "code"),
                "virtualbox": lambda: x.deb_installed(x.VBOX_PACKAGE, "VBoxManage"),
                "dart": lambda: x.deb_installed("dart"), "discord": lambda: x.deb_installed("discord", "discord"),
                "filee": x.filee_installed,
                "ventoy": lambda: x.ventoy_version() or x.ventoy_installed(),
                "android-studio": lambda: x.astudio_version() or x.astudio_installed(),
                "tern": lambda: x.tern_version() or x.tern_installed(),
                "raven": lambda: x.raven_version() or x.raven_installed(),
                "codex": lambda: x.codex_version() or x.codex_installed(),
                "flutter": lambda: x.flutter_version() or x.flutter_installed(),
                "flutter-linux": lambda: x.flutter_linux_ready() is True,
            }
            found = probes[recipe]()
        if not found:
            return None
        return found if isinstance(found, str) else ""

    # ----- plans (some look up the newest release on the network: call from a worker)
    def install(self, recipe: str) -> Plan:
        if not self.available(recipe):
            raise ToolkitError("recipe_unavailable", name=recipe)
        try:
            steps, details = self._install_steps(recipe)
        except ToolkitError:
            raise
        except Exception as exc:                      # offline, publisher changed, rate limit: say so, run nothing
            raise ToolkitError("lookup_failed", name=recipe, reason=str(exc)) from exc
        if not steps:
            raise ToolkitError("no_package_here", name=recipe, url=details.get("manual", ""))
        return self._plan("install", recipe, steps, details)

    def _plan(self, operation, recipe, steps, details) -> Plan:
        return Plan(operation, recipe, "recipe", [script_step(s["sh"], s["root"]) for s in steps], dict(details))

    def _install_steps(self, recipe: str) -> tuple:
        x, pm, arch = self.x, self.pm, self.system.arch
        program = self._program(recipe)
        if program["kind"] == "github":
            return x.github_steps(recipe, x.github_release(recipe), pm, arch)
        simple = {"claude": x.claude_steps, "vscode": x.vscode_steps, "virtualbox": x.virtualbox_steps,
                  "dart": x.dart_steps, "discord": x.discord_steps}
        if recipe in simple:
            return simple[recipe](pm, arch)
        if recipe == "etcher":
            return x.etcher_steps(x.etcher_release(), pm, arch)
        released = {"filee": (x.filee_release, x.filee_steps), "ventoy": (x.ventoy_release, x.ventoy_steps),
                    "android-studio": (x.astudio_release, x.astudio_steps), "tern": (x.tern_release, x.tern_steps),
                    "raven": (x.raven_release, x.raven_steps), "codex": (x.codex_release, x.codex_steps)}
        if recipe in released:
            release, steps = released[recipe]
            return steps(release(), arch)
        if recipe == "flutter":
            return x.flutter_steps(x.flutter_release(), arch, pm, x.flutter_missing())
        if recipe == "flutter-linux":
            return x.flutter_linux_steps(pm)
        if recipe == "brave":
            return self._brave_steps()
        raise ToolkitError("unknown_recipe", name=recipe)

    def _brave_steps(self) -> tuple:
        """The publisher's script is downloaded, shown to the user, and exactly that text is what runs."""
        info = self.x.brave_fetch_script()
        cache = os.path.expanduser(self.x.CACHE)
        os.makedirs(cache, exist_ok=True)
        handle, path = tempfile.mkstemp(prefix="brave-install-", suffix=".sh", dir=cache)
        with os.fdopen(handle, "w", encoding="utf-8") as out:
            out.write(info["text"])
        return self.x.brave_steps(path), {"script": info["text"], "sha256": info["sha256"], "source": self.x.BRAVE_SCRIPT_URL}

    def uninstall(self, recipe: str) -> Plan:
        x, pm = self.x, self.pm
        program = self._program(recipe)
        if program["kind"] == "github":
            steps = x.github_remove_steps(program["package"], pm)
        elif recipe == "discord":
            steps = x.apt_remove_steps("discord", pm)
        elif recipe in ("claude", "vscode", "virtualbox", "dart", "brave", "etcher", "flutter-linux"):
            remove = {"claude": x.claude_remove_steps, "vscode": x.vscode_remove_steps,
                      "virtualbox": x.virtualbox_remove_steps, "dart": x.dart_remove_steps,
                      "brave": x.brave_remove_steps, "etcher": x.etcher_remove_steps,
                      "flutter-linux": x.flutter_linux_remove_steps}
            steps = remove[recipe](pm)
        else:
            remove = {"filee": x.filee_remove_steps, "ventoy": x.ventoy_remove_steps,
                      "android-studio": x.astudio_remove_steps, "tern": x.tern_remove_steps, "raven": x.raven_remove_steps,
                      "codex": x.codex_remove_steps, "flutter": x.flutter_remove_steps}
            steps = remove[recipe]()
        if not steps:
            raise UnsupportedOperation("recipe", "uninstall")
        return self._plan("uninstall", recipe, steps, {})

    def update(self, recipe: str) -> Plan:
        if recipe in _REINSTALL_UPDATES:
            plan = self.install(recipe)
            plan.operation = "update"
            return plan
        if recipe in _APT_PACKAGE and self.pm == "apt-get":
            script = ("set -eu\nexport DEBIAN_FRONTEND=noninteractive\napt-get update\n"
                      f"apt-get install -y --no-remove --only-upgrade {_APT_PACKAGE[recipe]}\n")
            return self._plan("update", recipe, [{"root": True, "sh": script}], {"packages": [_APT_PACKAGE[recipe]]})
        raise UnsupportedOperation("recipe", "update")
