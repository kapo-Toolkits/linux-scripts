"""A downloaded .deb / .rpm: where it is looked for and what would be run. Nothing runs, nothing is downloaded."""
from __future__ import annotations

from types import SimpleNamespace

from linux_toolkit.core.errors import ToolkitError
from linux_toolkit.integrations import foreign_package as fp
from linux_toolkit.providers import SearchResult, create_providers


def system(native, immutable=False):
    return SimpleNamespace(native=native, immutable=immutable, arch="x86_64", os_name="linux", managers=(native,),
                           is_linux=True, has=lambda m: m == native)


def refused(code, call, *args):
    try:
        call(*args)
    except ToolkitError as exc:
        assert exc.code == code, exc.code
    else:
        raise AssertionError("not refused: " + code)


class Source:
    def __init__(self, *hits, available=True):
        self.hits, self.available = [SearchResult(n, "about") for n in hits], available

    def search(self, query):
        return self.hits

    def is_available(self):
        return self.available


def test_the_name_and_processor_come_from_the_file_name(tmp_path):
    for file, name in (("google-chrome-stable_current_amd64.deb", "google-chrome"), ("rustdesk-1.3.2-x86_64.deb", "rustdesk"),
                       ("code-1.95.0-1.el8.x86_64.rpm", "code"), ("tool_2.0_all.deb", "tool")):
        (tmp_path / file).write_text("x")
        assert fp.read(str(tmp_path / file), "x86_64").name == name
    (tmp_path / "app_1.0_arm64.deb").write_text("x")
    refused("wrong_arch", fp.read, str(tmp_path / "app_1.0_arm64.deb"), "x86_64")
    (tmp_path / "notes.txt").write_text("x")
    refused("bad_package_file", fp.read, str(tmp_path / "notes.txt"), "x86_64")


def test_on_manjaro_other_sources_come_first_and_the_container_last(tmp_path):
    package = fp.PackageFile(str(tmp_path / "zoom_1_amd64.deb"), "deb", "zoom")
    fetch = lambda url: {"results": [{"Name": "zoom", "Popularity": 3}, {"Name": "zoomer", "Popularity": 9},
                                     {"Name": "zoom-system-qt", "Popularity": 1}]}
    found = fp.options(package, system("pacman"), {"pacman": Source("zoom", "zoom-x"), "flatpak": Source("us.zoom.Zoom")}, fetch)
    assert [(o.kind, o.name) for o in found] == [("repo", "zoom"), ("flatpak", "us.zoom.Zoom"), ("aur", "zoom"),
                                                 ("aur", "zoom-system-qt"), ("box", "zoom")]


def test_offline_still_offers_the_file_and_a_matching_system_installs_it_directly(tmp_path):
    def offline(url):
        raise OSError("no network")

    package = fp.PackageFile(str(tmp_path / "a_1_amd64.deb"), "deb", "a")
    assert [o.kind for o in fp.options(package, system("pacman"), {}, offline)] == ["box"]
    assert [o.kind for o in fp.options(package, system("apt"), {}, offline)] == ["file"]
    made = fp.plan(fp.Option("file", "a"), package, system("apt"), {})
    assert made.steps[0].argv == ("apt-get", "install", "-y", "--no-remove", "--", package.path) and made.privileged


def test_the_container_plan_installs_what_is_missing_and_keeps_the_host_untouched(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    (tmp_path / "my app_1_amd64.deb").write_text("x")
    package = fp.PackageFile(str(tmp_path / "my app_1_amd64.deb"), "deb", "my-app")
    host = system("pacman")
    made = fp.plan(fp.Option("box", "my-app"), package, host, create_providers(host), which=lambda name: None)
    assert made.steps[0].privileged and "distrobox" in made.steps[0].argv and "podman" in made.steps[0].argv
    assert [s.privileged for s in made.steps[1:]] == [False, False]
    assert made.steps[1].argv[2].startswith("podman container exists toolkit-deb || distrobox create --yes")
    assert made.steps[2].argv[-1] == package.path and package.path not in made.steps[2].argv[-3]
    ready = fp.plan(fp.Option("box", "my-app"), package, host, create_providers(host), which=lambda name: "/usr/bin/" + name)
    assert len(ready.steps) == 2 and not ready.privileged


def test_a_file_outside_the_home_folder_is_not_handed_to_the_container(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    package = fp.PackageFile(str(tmp_path / "a_1_amd64.deb"), "deb", "a")
    refused("outside_home", fp.plan, fp.Option("box", "a"), package, system("pacman"), {}, lambda name: "x")
