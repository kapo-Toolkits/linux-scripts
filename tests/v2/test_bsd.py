"""FreeBSD (pkg) and OpenBSD (pkg_add): detection, the commands, and what their answers are read as. All fakes."""
from __future__ import annotations

from linux_toolkit.core import platform, runner
from linux_toolkit.core.errors import UnsupportedOperation
from linux_toolkit.providers import create_providers


def bsd(tmp_path, kernel, answers=None):
    tool = {"FreeBSD": "pkg", "OpenBSD": "pkg_add"}[kernel]
    system = platform.detect(str(tmp_path / "none"), which=lambda c: "/usr/sbin/" + c if c in (tool, "apt-get") else None,
                             machine="amd64", system=kernel, env={}, exists=lambda p: False)
    asked = []

    def capture(argv, timeout=60):
        asked.append(argv)
        return (answers or {}).get(" ".join(argv[:2]), (0, ""))

    return system, create_providers(system, capture)


def test_the_kernel_decides_the_package_manager(tmp_path):
    for kernel, native in (("FreeBSD", "pkg"), ("OpenBSD", "pkg_add")):
        system, providers = bsd(tmp_path, kernel)
        assert system.native == native and system.managers == (native,) and not system.is_linux
        assert providers[native].is_available() and not providers["apt"].is_available()


def test_freebsd_commands_and_answers(tmp_path):
    _, providers = bsd(tmp_path, "FreeBSD", {"pkg search": (0, "git-2.53.0    Distributed source code manager\n"),
                                             "pkg query": (0, "git\t2.53.0\n"),
                                             "pkg version": (0, "git-2.52.0   <   needs updating (remote has 2.53.0)\n")})
    pkg = providers["pkg"]
    step = pkg.install(["git"]).steps[0]
    assert step.argv == ("pkg", "install", "-y", "--", "git") and step.privileged
    assert [(r.name, r.version) for r in pkg.search("git")] == [("git", "2.53.0")]
    assert pkg.get_version("git") == "2.53.0"
    assert [(p.name, p.version, p.new_version) for p in pkg.list_updates()] == [("git", "2.52.0", "2.53.0")]


def test_openbsd_commands_answers_and_what_it_cannot_say(tmp_path):
    _, providers = bsd(tmp_path, "OpenBSD", {"pkg_info": (0, "git-2.53.0          distributed version control\n"
                                                             "vim-9.2.357-gtk3    vi clone\n"),
                                             "pkg_info -Q": (0, "git-2.53.0 (installed)\ngit-lfs-3.7.0\n")})
    pkg = providers["pkg_add"]
    assert pkg.uninstall(["git"]).steps[0].argv == ("pkg_delete", "-I", "--", "git")
    assert [(p.name, p.version) for p in pkg.list_installed()] == [("git", "2.53.0"), ("vim", "9.2.357")]
    assert [r.name for r in pkg.search("git")] == ["git", "git-lfs"]
    try:
        pkg.list_updates()
    except UnsupportedOperation:
        return
    raise AssertionError("pkg_add has no update list")


def test_doas_is_used_where_there_is_no_sudo():
    argv = runner.elevate(("pkg_add", "-I", "git"), which=lambda c: "/usr/bin/doas" if c == "doas" else None,
                          geteuid=lambda: 1000, environ={})
    assert argv == ["doas", "-n", "pkg_add", "-I", "git"]
