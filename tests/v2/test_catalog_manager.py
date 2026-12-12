import json
import shutil

import pytest
from conftest import ROOT, FakeRecipes

from linux_toolkit.core import catalog
from linux_toolkit.core.application_manager import ApplicationManager
from linux_toolkit.core.errors import ToolkitError
from linux_toolkit.integrations.recipes import IDS


@pytest.fixture(scope="module")
def full():
    return catalog.load(recipes=set(IDS))


def manager(make_providers, full, distro="mint", extra=(), answers=None, recipes=None, arch=None):
    system, providers, capture = make_providers(distro, extra, answers)
    return ApplicationManager(system, full, providers, recipes or FakeRecipes(), which=lambda c, path=None: "/usr/bin/" + c,
                              start=lambda argv: argv), capture


def test_catalog_is_valid_and_complete(full):
    old = json.loads((ROOT / "installer" / "programs.json").read_text(encoding="utf-8"))
    assert {p["id"] for p in old["programs"]} <= set(full.applications)
    # of the GIS software only QGIS is offered (the owner's decision); the other programs stay in the v1 installer window
    assert {a.id for a in full.applications.values() if a.category == "gis"} == {"qgis-distro", "qgis-flathub-stable", "qgis-flathub-lts"}
    recipes = {s["recipe"] for a in full.applications.values() for s in a.sources if s["type"] == "recipe"}
    assert recipes == set(IDS)


@pytest.mark.parametrize("change", [
    {"launch_command": ["sh -c id"]}, {"command": "rm -rf /"},
    {"installation_sources": [{"type": "package", "packages": {"apt": ["-o=x"]}}]},
    {"installation_sources": [{"type": "script", "run": "id"}]},
    {"installation_sources": [{"type": "recipe", "recipe": "unknown"}]},
    {"category": "nowhere"}, {"website": "http://insecure.example"}, {"user_data": ["~/../etc"]},
])
def test_catalog_cannot_carry_commands_or_nonsense(tmp_path, change):
    folder = tmp_path / "catalog"
    shutil.copytree(catalog.CATALOG_DIR, folder)
    data = json.loads((folder / "applications.json").read_text(encoding="utf-8"))
    data["applications"][0].update(change)
    (folder / "applications.json").write_text(json.dumps(data))
    with pytest.raises(ToolkitError, match="catalog_invalid"):
        catalog.load(folder, recipes=set(IDS))


def test_search_in_both_languages(full):
    assert "git" in [a.id for a in full.search("git")]
    assert full.search("ვირტუალური", language="ka")[0].id == "virtualbox"
    assert all(a.category == "gis" for a in full.search("", "gis"))


@pytest.mark.parametrize("distro,provider", [("mint", "apt"), ("fedora", "dnf"), ("arch", "pacman"), ("alpine", "apk")])
def test_sources_follow_the_system(make_providers, full, distro, provider):
    m, _ = manager(make_providers, full, distro)
    assert [s.provider for s in m.sources(full.get("git"))] == [provider]
    plan = m.plan("install", full.get("git"))
    assert (plan.target, plan.source) == ("git", provider) and plan.privileged


def test_reasons(make_providers, full):
    m, _ = manager(make_providers, full, "fedora")
    assert m.unavailable_reason(full.get("claude")) == "wrong_distribution"
    assert m.unavailable_reason(full.get("discord")) == "needs_flatpak"
    website = full.get("claude")
    linked = type(website)("linked", {**website.data, "id": "linked", "supported_distributions": [], "installation_sources": []})
    assert m.unavailable_reason(linked) == "website_only"
    with pytest.raises(ToolkitError, match="needs_flatpak"):
        m.plan("install", full.get("discord"))


def test_the_chosen_source_is_not_swapped(make_providers, full):
    m, _ = manager(make_providers, full, "mint", extra=["flatpak"])
    assert m.plan("install", full.get("discord"), "flatpak").source == "flatpak"
    with pytest.raises(ToolkitError):
        m.plan("install", full.get("discord"), "recipe")


def test_installed_status_uses_the_installed_name(make_providers, full):
    m, _ = manager(make_providers, full, "debian", answers={"dpkg-query": (0, "ii \tunrar-free\t0.1\n")})
    status = m.status(full.get("unrar"))
    assert status.installed and status.names == ("unrar-free",)
    assert list(m.plan("uninstall", full.get("unrar"), status=status).steps[0].argv)[-1] == "unrar-free"
    assert not m.status(full.get("git")).installed
    with pytest.raises(ToolkitError, match="not_installed"):
        m.plan("uninstall", full.get("git"))


def test_verify_and_launch(make_providers, full):
    m, _ = manager(make_providers, full, "mint", extra=["flatpak"], answers={
        "dpkg-query": (0, "ii \tbrasero\t3\n"), "flatpak list": (0, "org.qgis.qgis\t4.4\tsystem\tlts\n")})
    assert m.launch(full.get("brasero")) == ["/usr/bin/brasero"]
    lts = full.get("qgis-flathub-lts")
    assert m.launch(lts) == ["flatpak", "run", "--branch=lts", "org.qgis.qgis"]
    assert not m.status(full.get("qgis-flathub-stable")).installed
    m.which = lambda c, path=None: None
    assert not m.verify(full.get("git")).installed
    with pytest.raises(ToolkitError, match="cannot_launch"):
        m.launch(full.get("git"))


def test_wrong_processor(make_system, full):
    from linux_toolkit.providers import create_providers
    system = make_system("mint", arch="aarch64")
    m = ApplicationManager(system, full, create_providers(system), FakeRecipes(IDS))
    assert m.unavailable_reason(full.get("virtualbox")) == "wrong_architecture"


def test_api_clients(make_providers, full):
    m, _ = manager(make_providers, full, "mint", extra=["flatpak", "snap"])
    postman = full.get("postman")
    assert [(s.provider, s.names) for s in m.sources(postman)] == [("flatpak", ("com.getpostman.Postman",)), ("snap", ("postman",))]
    assert not any(s["type"] == "recipe" for s in postman.sources)        # no checksum is published: nothing is downloaded by hand
    assert m.plan("install", postman, "snap").steps[0].argv[:3] == ("snap", "install", "postman")
    m, _ = manager(make_providers, full, "fedora", extra=["flatpak"])
    assert [s.provider for s in m.sources(full.get("bruno"))] == ["flatpak"]    # the recipe needs the real release lookup
