"""AppImage files the user already has: kept in one folder of their own. The toolkit downloads none."""
from __future__ import annotations

import hashlib
import os
import re
from pathlib import Path

from ..core import paths
from ..core.errors import ToolkitError
from ..core.plan import Plan, Step
from .base import Package, Provider

_FILE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9+._ -]*\.AppImage$", re.IGNORECASE)


class AppImageProvider(Provider):
    id = "appimage"
    immutable_ok = True

    @property
    def folder(self) -> Path:
        return paths.data_dir() / "appimages"

    def is_available(self):
        return self.system.is_linux

    def _target(self, name: str) -> Path:
        if not _FILE.match(name):
            raise ToolkitError("invalid_package", name=name)
        return self.folder / name

    def install(self, names, sha256: str = ""):
        """``names``: one path of a local .AppImage file chosen by the user."""
        self.require()
        source = Path(list(names)[0]).resolve()
        target = self._target(source.name)
        if not source.is_file():
            raise ToolkitError("file_missing", path=str(source))
        digest = hashlib.sha256()
        with source.open("rb") as handle:
            for block in iter(lambda: handle.read(1 << 20), b""):
                digest.update(block)
        if sha256 and digest.hexdigest() != sha256.lower():
            raise ToolkitError("checksum_mismatch", path=str(source))
        steps = [Step(("mkdir", "-p", "--", str(self.folder))),
                 Step(("install", "-m", "755", "--", str(source), str(target)))]
        return Plan("install", source.name, self.id, steps, {"sha256": digest.hexdigest()})

    def uninstall(self, names):
        self.require()
        targets = [self._target(n) for n in names]
        return Plan("uninstall", " ".join(t.name for t in targets), self.id,
                    [Step(("rm", "-f", "--", str(t))) for t in targets])

    def list_installed(self):
        self.require()
        if not self.folder.is_dir():
            return []
        return [Package(p.name) for p in sorted(self.folder.iterdir())
                if _FILE.match(p.name) and p.is_file() and os.access(p, os.X_OK)]

    def get_version(self, name):
        return "" if any(p.name == name for p in self.list_installed()) else None
