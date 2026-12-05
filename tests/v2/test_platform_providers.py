import pytest
from conftest import COMMANDS, RELEASES

from linux_toolkit.core import platform
from linux_toolkit.core.errors import ToolkitError, UnsupportedOperation

EXPECTED = {"debian": ("debian", "apt"), "ubuntu": ("debian", "apt"), "mint": ("debian", "apt"),
            "fedora": ("fedora", "dnf"), "arch": ("arch", "pacman"), "manjaro": ("arch", "pacman"),
            "opensuse": ("suse", "zypper"), "alpine": ("alpine", "apk")}


@pytest.mark.parametrize("distro", sorted(RELEASES))
def test_distribution_and_native_manager(make_system, distro):
    system = make_system(distro, extra=["flatpak"])
    assert (system.family, system.native) == EXPECTED[distro]
    assert system.managers == (system.native, "flatpak")


def test_native_manager_is_never_substituted(make_system):
    assert make_system("fedora", commands=["apt-get"]).native is None                  # a stray apt on Fedora
    assert make_system("ID=mystery\n", commands=["apk"]).native == "apk"               # unknown system, one choice
    assert make_system("ID=mystery\n", commands=["apk", "apt-get"]).native is None     # unclear: none


def test_other_systems_have_no_linux_managers():
    system = platform.detect(which=lambda c: "/x/" + c, system="Darwin", machine="arm64", env={})
    assert (system.is_linux, system.managers, system.native, system.arch) == (False, (), None, "aarch64")


def test_availability(make_providers):
    _, providers, _ = make_providers("mint", extra=["flatpak"])
    assert {k for k, p in providers.items() if p.is_available()} == {"apt", "flatpak", "appimage"}
    with pytest.raises(ToolkitError, match="provider_unavailable"):
        providers["dnf"].install(["git"])


def test_image_based_system_does_not_use_the_classic_manager(make_system):
    from linux_toolkit.providers import create_providers
    providers = create_providers(make_system("fedora", extra=["flatpak"], immutable=True))
    assert not providers["dnf"].is_available() and providers["flatpak"].is_available()


@pytest.mark.parametrize("distro,verb", [("mint", ["apt-get", "install", "-y", "--no-remove", "--", "git"]),
                                         ("fedora", ["dnf", "install", "-y", "--", "git"]),
                                         ("arch", ["pacman", "-S", "--noconfirm", "--needed", "--", "git"]),
                                         ("opensuse", ["zypper", "--non-interactive", "install", "--", "git"]),
                                         ("alpine", ["apk", "add", "--", "git"])])
def test_install_commands_are_argument_lists(make_providers, distro, verb):
    system, providers, capture = make_providers(distro)
    plan = providers[system.native].install(["git"])
    assert plan.privileged and list(plan.steps[0].argv) == verb
    assert capture.asked == []                                   # planning runs nothing


@pytest.mark.parametrize("bad", ["-y", "--force", "a b", "x;rm", "$(id)", "", "../x", "a\nb"])
@pytest.mark.parametrize("distro", ["mint", "fedora", "arch", "opensuse", "alpine"])
def test_names_that_could_be_options_or_shell_are_refused(make_providers, distro, bad):
    system, providers, _ = make_providers(distro)
    for operation in ("install", "uninstall"):
        with pytest.raises(ToolkitError, match="invalid_package"):
            getattr(providers[system.native], operation)([bad])
    with pytest.raises(ToolkitError):
        providers[system.native].search("-" + bad)


def test_arch_does_not_upgrade_single_packages(make_providers):
    _, providers, _ = make_providers("arch")
    with pytest.raises(UnsupportedOperation):
        providers["pacman"].update(["git"])
    assert list(providers["pacman"].update(None).steps[0].argv) == ["pacman", "-Syu", "--noconfirm"]


def test_unsupported_operations_say_so(make_providers):
    _, providers, _ = make_providers("mint", extra=["snap"])
    for provider, call in (("snap", "repair"), ("appimage", "search")):
        with pytest.raises(UnsupportedOperation):
            getattr(providers[provider], call)(["x"])


def test_apt_reading(make_providers):
    _, providers, _ = make_providers("mint", answers={
        "dpkg-query -W -f=${db:Status-Abbrev}\t${Package}": (0, "ii \tgit\t1:2.43\nrc \told\t1.0\n"),
        "apt-get -s upgrade": (0, "Inst nftables [1.0-1] (1.0-2 Ubuntu [amd64])\nConf nftables (1.0-2)\n"),
        "apt-cache search": (0, "git - fast version control\n")})
    apt = providers["apt"]
    assert [(p.name, p.version) for p in apt.list_installed()] == [("git", "1:2.43")]
    assert [(p.name, p.version, p.new_version) for p in apt.list_updates()] == [("nftables", "1.0-1", "1.0-2")]
    assert apt.search("git")[0].summary == "fast version control"
    assert apt.verify("git") is False                            # the fake answers nothing for a single package


@pytest.mark.parametrize("distro,command,output,expected", [
    ("fedora", "dnf -q check-update", (100, "git.x86_64  2.50-1  updates\nObsoleting packages\nold.x86_64 1 r\n"), ("git", "2.50-1")),
    ("arch", "pacman -Qu", (0, "git 2.49-1 -> 2.50-1\n"), ("git", "2.50-1")),
    ("opensuse", "zypper --non-interactive list-updates", (0, "S | Repository | Name | Current Version | Available Version | Arch\n--+--\nv | repo | git | 2.49 | 2.50 | x86_64\n"), ("git", "2.50")),
    ("alpine", "apk version -l <", (0, "Installed:  Available:\ngit-2.49.0-r0  < 2.50.0-r0\n"), ("git", "2.50.0-r0")),
])
def test_update_lists(make_providers, distro, command, output, expected):
    system, providers, _ = make_providers(distro, answers={command: output})
    found = providers[system.native].list_updates()
    assert [(p.name, p.new_version) for p in found] == [expected]


def test_failed_question_is_an_error_not_an_empty_list(make_providers):
    _, providers, _ = make_providers("mint", answers={"dpkg-query": (2, "")})
    with pytest.raises(ToolkitError, match="query_failed"):
        providers["apt"].list_installed()


def test_flatpak_scope_decides_the_administrator(make_providers):
    listing = "org.qgis.qgis\t4.4\tsystem\tstable\ncom.discordapp.Discord\t1\tuser\tstable\n"
    _, providers, _ = make_providers("mint", extra=["flatpak"], answers={"flatpak list": (0, listing)})
    flatpak = providers["flatpak"]
    assert flatpak.uninstall(["org.qgis.qgis//stable"]).privileged
    assert not flatpak.uninstall(["com.discordapp.Discord"]).privileged
    assert not flatpak.install(["org.qgis.qgis//lts"]).privileged
    with pytest.raises(ToolkitError, match="not_installed"):
        flatpak.uninstall(["org.example.Absent"])
    with pytest.raises(ToolkitError, match="invalid_package"):
        flatpak.install(["--system"])


def test_appimage_checksum_and_folder(make_providers, tmp_path):
    _, providers, _ = make_providers("mint")
    image = tmp_path / "Tool.AppImage"
    image.write_bytes(b"x")
    with pytest.raises(ToolkitError, match="checksum_mismatch"):
        providers["appimage"].install([str(image)], sha256="00" * 32)
    plan = providers["appimage"].install([str(image)])
    assert not plan.privileged and str(providers["appimage"].folder) in plan.preview()
    with pytest.raises(ToolkitError):
        providers["appimage"].uninstall(["../../etc/passwd"])


def test_every_family_has_a_test_system():
    assert {EXPECTED[d][1] for d in RELEASES} == {COMMANDS[d].replace("-get", "") for d in RELEASES}
