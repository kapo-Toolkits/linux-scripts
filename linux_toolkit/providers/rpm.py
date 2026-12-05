"""What dnf and zypper share: the rpm database."""
from __future__ import annotations

from typing import Optional

from .base import Package, Provider, check_names


class RpmProvider(Provider):
    def list_installed(self):
        out = self._ask(["rpm", "-qa", "--qf", "%{NAME}\t%{VERSION}-%{RELEASE}\n"])
        rows = (line.split("\t") for line in out.splitlines())
        return [Package(r[0], r[1]) for r in rows if len(r) == 2]

    def get_version(self, name) -> Optional[str]:
        name = check_names([name])[0]
        self.require()
        rc, out = self.capture(["rpm", "-q", "--qf", "%{VERSION}-%{RELEASE}", name], 30)
        return out.strip() if rc == 0 else None
