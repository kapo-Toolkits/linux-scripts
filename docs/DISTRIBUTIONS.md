# Distributions: what is tested and what is only expected

"Engine" = detection, the native provider reading the real package database, search, update list, and a real install,
repair and removal of one package through V2's plan and runner, as root in a throw-away container
(`tests/v2/distro_probe.sh`, CI job `toolkit-v2-distros`).

| Distribution | Provider | Engine | Interface |
|---|---|---|---|
| Debian 13 | apt | tested in a container | tests run on Debian-based Python images (offscreen) |
| Ubuntu 24.04 | apt | tested in a container | tests run in CI (offscreen) |
| Linux Mint 22.3 | apt | detection and reading checked on a real machine; no changes made | rendered offscreen on the same machine |
| Fedora (latest) | dnf | tested in a container | not tested |
| Arch Linux | pacman | tested in a container | not tested |
| openSUSE Tumbleweed | zypper | tested in a container | not tested |
| Alpine 3 | apk | tested in a container | not supported (no PySide6 wheels for musl) |
| Manjaro | pacman | detection test only | not tested |
| Debian 12, Ubuntu 22.04, Mint 21 | apt | not tested by V2 | not tested |
| RHEL, Rocky, Alma | dnf | not tested | not tested |
| FreeBSD, GhostBSD | pkg | not tested on a real system | not tested |
| OpenBSD | pkg_add | not tested on a real system | not tested |
| macOS, Windows | none | not supported | not supported |

Not tested anywhere yet: the `pkexec` password flow from the V2 window on a real desktop, Flatpak and Snap changes,
AppImage on a desktop, image-based systems, ARM hardware. The recipes have their own v1 container tests
(`tests/run-real-install.sh`); those exercise the same shell steps, not the V2 window.
