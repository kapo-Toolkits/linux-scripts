"""QGIS in the GIS centre: what is installed, how it can be installed here, and starting it.
Detection, the qgis.org repository recipe and removal are the QGIS Installer's own logic."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Optional

from ..core.errors import ToolkitError
from ..core.plan import Plan, script_step
from . import components

PACKAGES = {"grass": True, "python": True, "server": False}
CATALOG_IDS = ("qgis-distro", "qgis-flathub-stable", "qgis-flathub-lts")


def core():
    return components.load("qgis_installer", "qgis-installer")


@dataclass(frozen=True)
class Installation:
    id: str
    kind: str                   # apt, flatpak, snap, dist, container
    version: str
    launchable: bool
    row: dict


@dataclass(frozen=True)
class Method:
    id: str                     # "official:latest", "official:ltr" or a catalog id
    channel: str = ""


class QgisIntegration:
    def __init__(self, manager, module: Optional[Callable] = None):
        self.manager = manager
        self._module = module or core

    @property
    def q(self):
        return self._module()

    def system(self) -> dict:
        return self.q.detect()

    def installations(self) -> list:
        """Asks the system: call from a worker."""
        q = self.q
        rows = q.instances.list_instances(q.find_installs(q.detect()))
        return [Installation(r["id"], r["kind"], r["version"], r["launchable"], r) for r in rows]

    def methods(self) -> list:
        """The ways QGIS can be installed on this computer; empty means none is supported here."""
        q, info = self.q, self.q.detect()
        out = []
        if self.manager.system.is_linux and not self.manager.system.immutable and q.method_available("A", info):
            out += [Method("official:" + c, c) for c in q.allowed_channels(info) if c in ("latest", "ltr")]
        out += [Method(i) for i in CATALOG_IDS
                if i in self.manager.catalog.applications and self.manager.sources(self.manager.catalog.get(i))]
        return out

    def install_plan(self, method: Method) -> Plan:
        if method.id not in [m.id for m in self.methods()]:
            raise ToolkitError("qgis_method_unavailable", name=method.id)
        if not method.channel:
            return self.manager.plan("install", self.manager.catalog.get(method.id))
        q, info = self.q, self.q.detect()
        steps = q.build_install("A", info, method.channel, dict(PACKAGES))
        return Plan("install", "qgis", "qgis.org",
                    [script_step(s["sh"], s["root"]) for s in steps],
                    {"fingerprint": q.KEY_FPR, "source": "qgis.org", "repository": q.sources_text(info, method.channel)})

    def uninstall_plan(self, installation: Installation) -> Plan:
        """Removes that installation's programs. Repository files, other installations and your projects stay."""
        q = self.q
        item = installation.row["label_item"]
        steps = q.build_remove_steps([item], False, False, q.detect())
        if not steps:
            raise ToolkitError("not_installed", name="qgis")
        return Plan("uninstall", installation.id, installation.kind,
                    [script_step(s["sh"], s["root"]) for s in steps], {"packages": item.get("pkgs", [])})

    def launch(self, installation: Installation) -> int:
        try:
            return self.q.instances.launch(installation.row)
        except (ValueError, OSError) as exc:
            raise ToolkitError("cannot_launch", name="QGIS") from exc
