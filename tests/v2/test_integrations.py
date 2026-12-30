import pytest
from conftest import FakeCapture, FakeRecipes

from linux_toolkit.core import catalog
from linux_toolkit.core.application_manager import ApplicationManager
from linux_toolkit.core.errors import ToolkitError, UnsupportedOperation
from linux_toolkit.integrations import printhub, qgis, system_tools
from linux_toolkit.integrations.recipes import IDS, Recipes
from linux_toolkit.providers import create_providers


class FakeQgis:
    """The real recipes and constants of the QGIS installer, with a made-up computer."""

    def __init__(self, items=()):
        real = qgis.core()
        self.real, self.items = real, list(items)
        for name in ("method_available", "allowed_channels", "build_install", "build_remove_steps", "sources_text", "KEY_FPR"):
            setattr(self, name, getattr(real, name))
        self.instances = type("I", (), {"list_instances": staticmethod(lambda i: real.instances.list_instances(i, which=lambda c: "/usr/bin/" + c)),
                                        "launch": staticmethod(lambda row: 7)})

    def detect(self):
        return self.real.detect(arch="amd64", pm="apt-get", tools={}, immutable="none", os_release="/nonexistent") | {
            "family": "ubuntu", "code": "noble", "supported": True, "ltr_only": True, "apt": True, "pm": "apt-get"}

    def find_installs(self, info):
        return self.items


def integration(make_system, items=(), distro="mint"):
    system = make_system(distro, extra=["flatpak"])
    manager = ApplicationManager(system, catalog.load(recipes=set(IDS)), create_providers(system, FakeCapture()), FakeRecipes())
    fake = FakeQgis(items)
    return qgis.QgisIntegration(manager, lambda: fake)


def test_qgis_methods_and_official_plan(make_system):
    q = integration(make_system)
    assert [m.id for m in q.methods()] == ["official:ltr", "qgis-distro", "qgis-flathub-stable", "qgis-flathub-lts"]
    plan = q.install_plan(q.methods()[0])
    assert plan.privileged and plan.details["fingerprint"] in plan.preview() and "ubuntu-ltr" in plan.details["repository"]
    with pytest.raises(ToolkitError, match="qgis_method_unavailable"):
        q.install_plan(qgis.Method("official:nightly", "nightly"))


def test_qgis_detection_launch_removal(make_system):
    q = integration(make_system, [{"kind": "apt", "pkgs": ["qgis"], "v": "3.44", "root": True},
                                  {"kind": "data", "path": "/home/x", "sz": 1, "root": False}])
    found = q.installations()
    assert [(i.kind, i.version, i.launchable) for i in found] == [("apt", "3.44", True)]
    assert q.launch(found[0]) == 7
    text = q.uninstall_plan(found[0]).preview()
    assert "apt-get remove -y qgis" in text and "rm -rf" not in text


def test_printers():
    out = ("system default destination: EPSON\nprinter EPSON is idle.  enabled since today\n"
           "printer Old disabled since yesterday -\nprinter Busy now printing Busy-1.  enabled\n")
    report = printhub.printers(FakeCapture({"lpstat -d -p": (0, out)}))
    assert [(p.name, p.state, p.default) for p in report.printers] == [("EPSON", "idle", True), ("Old", "disabled", False), ("Busy", "printing", False)]
    assert printhub.printers(FakeCapture({"lpstat": (127, "")})).problem == "no_cups"
    assert printhub.printers(FakeCapture({"lpstat -d": (1, ""), "lpstat -r": (0, "scheduler is not running\n")})).problem == "cups_down"
    assert printhub.printers(FakeCapture({"lpstat -d": (1, "no system default destination\n"), "lpstat -r": (0, "scheduler is running\n")})).printers == ()


def test_printhub_and_tools_are_found():
    assert printhub.launch_command(which=lambda c: "/usr/local/bin/printhub") == ["/usr/local/bin/printhub"]
    assert printhub.launch_command(which=lambda c: None, has_pyside=lambda: True)[1].endswith("printhub/run.py")
    assert printhub.launch_command(which=lambda c: None, has_pyside=lambda: False) is None
    for tool in system_tools.TOOLS:                       # each one exists in this checkout
        assert system_tools.launch_command(tool, which=lambda c: None), tool.id


@pytest.mark.parametrize("distro,recipe,expected", [("mint", "vscode", True), ("fedora", "vscode", False),
                                                    ("fedora", "etcher", True), ("arch", "dart", False)])
def test_recipe_availability_is_the_installers_own(make_system, distro, recipe, expected):
    assert Recipes(make_system(distro)).available(recipe) is expected


def test_recipe_plans(make_system):
    recipes = Recipes(make_system("mint"))
    plan = recipes.install("vscode")                      # no network needed: a fixed repository and fingerprint
    assert plan.privileged and plan.details["fingerprint"] in plan.preview()
    assert recipes.uninstall("vscode").steps
    assert "--only-upgrade code" in recipes.update("vscode").preview()
    with pytest.raises(UnsupportedOperation):
        recipes.update("flutter")
    with pytest.raises(ToolkitError, match="unknown_recipe"):
        recipes.install("../../x")


def test_failed_release_lookup_runs_nothing(make_system):
    class Offline:
        def __getattr__(self, name):
            return getattr(real, name)

        def github_release(self, app):
            raise OSError("offline")

    from linux_toolkit.integrations.recipes import extras
    real = extras()
    with pytest.raises(ToolkitError, match="lookup_failed"):
        Recipes(make_system("mint"), lambda: Offline()).install("tabby")


def test_opengeos_is_gone():
    from conftest import ROOT
    assert not (ROOT / "installer" / "opengeos.json").exists()
    for folder in ("installer", "linux_toolkit"):
        for path in (ROOT / folder).rglob("*"):
            if path.suffix in (".py", ".json", ".md", ".ts"):
                assert "opengeos" not in path.read_text(encoding="utf-8").lower(), path


def test_a_github_program_brings_its_notes_to_the_confirmation(make_system, monkeypatch):
    from linux_toolkit.integrations.recipes import extras
    x = extras()
    release = {"version": "9.9", "assets": {"tether_9.9-1_amd64.deb": {
        "url": "https://github.com/tetheron/tetheron/releases/download/v9.9/tether_9.9-1_amd64.deb",
        "sha256": "0" * 64, "size": 7 * 1048576}}}
    monkeypatch.setattr(x, "github_release", lambda app: release)          # no network
    recipes = Recipes(make_system("mint"))
    plan = recipes.install("tetheron")
    assert plan.details["app_notes"]["en"].startswith("Very new project") and plan.details["app_notes"]["ka"]
    assert "apt-get install -y" in plan.preview() and "tether_9.9-1_amd64.deb" in plan.preview() and plan.privileged
    assert recipes.update("tetheron").operation == "update"
    assert "apt-get purge -y tether" in recipes.uninstall("tetheron").preview()
    assert not Recipes(make_system("fedora")).available("tetheron")


def test_twindesk_comes_from_the_projects_release_deb_on_debian_only(make_system, monkeypatch):
    from linux_toolkit.integrations.recipes import extras
    x = extras()
    name = "TwinDesk-9.9-amd64.deb"
    release = {"version": "9.9", "assets": {name: {"url": "https://github.com/InukaAsith/TwinDesk/releases/download/v9.9/" + name,
                                                   "sha256": "0" * 64, "size": 99 * 1048576}}}
    monkeypatch.setattr(x, "github_release", lambda app: release)          # no network
    recipes = Recipes(make_system("mint"))
    plan = recipes.install("twindesk")
    assert "apt-get install -y" in plan.preview() and name in plan.preview() and plan.privileged
    assert plan.details["app_notes"]["en"] and plan.details["app_notes"]["ka"]
    assert recipes.update("twindesk").operation == "update"
    assert "apt-get purge -y twindesk" in recipes.uninstall("twindesk").preview()
    assert not Recipes(make_system("fedora")).available("twindesk")


def test_bruno_comes_from_the_projects_release_with_the_right_package_for_the_system(make_system, monkeypatch):
    from linux_toolkit.integrations.recipes import extras
    x = extras()
    names = ("bruno_9.9_amd64_linux.deb", "bruno_9.9_arm64_linux.deb", "bruno_9.9_x86_64_linux.rpm", "bruno_9.9_aarch64_linux.rpm")
    release = {"version": "9.9", "assets": {n: {"url": "https://github.com/usebruno/bruno/releases/download/v9.9/" + n,
                                                "sha256": "0" * 64, "size": 5 * 1048576} for n in names}}
    monkeypatch.setattr(x, "github_release", lambda app: release)          # no network
    for distro, expected in (("mint", ("apt-get install -y", "bruno_9.9_amd64_linux.deb")),
                             ("fedora", ("dnf install -y", "bruno_9.9_x86_64_linux.rpm"))):
        plan = Recipes(make_system(distro)).install("bruno")
        assert all(word in plan.preview() for word in expected) and plan.details["sha256"] == "0" * 64
    assert "apt-get purge -y bruno" in Recipes(make_system("mint")).uninstall("bruno").preview()
    assert not Recipes(make_system("arch")).available("bruno")             # no checked package there: Flathub only


def test_tern_is_installed_for_the_user_from_a_verified_release(make_system, monkeypatch):
    from linux_toolkit.integrations.recipes import extras
    x = extras()
    sha = "0" * 64
    release = {"title": "Tern 9.9.9", "version": "9.9.9", "name": "Tern-9.9.9-linux-x86_64.tar.gz", "sha256": sha, "size": 130 * 1048576,
               "url": "https://dl.example.test/Tern-9.9.9-linux-x86_64.tar.gz", "target": "linux-x86_64"}
    monkeypatch.setattr(x, "tern_release", lambda: release)                # no network, no signature check here (tests/test_units.py has them)
    for distro in ("mint", "fedora"):
        recipes = Recipes(make_system(distro))
        assert recipes.available("tern")
        plan = recipes.install("tern")
        assert not plan.privileged                                          # ~/.local only: no password
        assert sha in plan.preview() and "--max-filesize" in plan.preview()
        assert plan.details["version"] == "9.9.9" and plan.details["notes"]
        assert "unregister" in recipes.uninstall("tern").preview() and not recipes.uninstall("tern").privileged
    with pytest.raises(UnsupportedOperation):                               # Tern updates itself
        Recipes(make_system("mint")).update("tern")
    assert not Recipes(make_system("mint", arch="riscv64")).available("tern")
