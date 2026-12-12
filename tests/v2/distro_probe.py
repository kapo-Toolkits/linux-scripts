"""Detection and the native provider against a real distribution, including one real install, repair and removal.
It changes the system: only for throw-away containers (distro_probe.sh)."""
import os
import sys

sys.path.insert(0, ".")

from linux_toolkit.core import catalog, platform, runner  # noqa: E402
from linux_toolkit.core.application_manager import ApplicationManager, Snapshot  # noqa: E402
from linux_toolkit.integrations.recipes import IDS, Recipes  # noqa: E402
from linux_toolkit.providers import create_providers  # noqa: E402


def main():
    system = platform.detect()
    print(system.name, system.family, system.native, system.arch)
    assert system.family != "unknown" and system.native, system
    providers = create_providers(system)
    native = providers[system.native]
    installed = native.list_installed()
    print(len(installed), "packages installed")
    assert len(installed) > 20
    first = next(p for p in installed if p.name in ("bash", "busybox", "coreutils", "glibc"))
    assert native.get_version(first.name), first
    assert native.get_version("no-such-package-xyz") is None
    updates = native.list_updates()
    print(len(updates), "updates listed")
    found = native.search("curl")
    print(len(found), "search results for curl")
    assert any(r.name == "curl" for r in found)
    manager = ApplicationManager(system, catalog.load(recipes=set(IDS)), providers, Recipes(system))
    git = manager.catalog.get("git")
    snapshot = Snapshot(providers)
    assert not manager.status(git, snapshot).installed
    plan = manager.plan("install", git)
    assert plan.source == system.native and plan.privileged
    print(plan.preview())
    assert os.path.exists("/.dockerenv"), "real changes only inside a container"
    for operation in ("install", "repair", "uninstall"):
        plan = manager.plan(operation, git)
        result = runner.execute(plan)
        assert result.ok, (operation, result.returncode, result.tail)
        status = manager.verify(git)
        print(operation, "ok; installed:", status.installed, status.version)
        assert status.installed == (operation != "uninstall")
    print("PROBE OK")


main()
