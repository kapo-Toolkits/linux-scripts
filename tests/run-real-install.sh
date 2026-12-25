#!/usr/bin/env bash
# Real installs/removals of the "other programs" recipes in a throwaway Ubuntu container. Needs docker and network.
set -u
root="$(cd "$(dirname "$0")/.." && pwd)"
"$root/tests/retry-on-network.sh" docker run --rm -e GITHUB_TOKEN -v "$root":/repo:ro "${1:-ubuntu:24.04}" sh -c \
  "apt-get update -qq >/dev/null && apt-get install -y -qq python3 >/dev/null && python3 /repo/tests/real_install_container_test.py" || rc=1
# unrar: real 'unrar' on Ubuntu (multiverse), the free fallback on Debian (no non-free), install + command + removal
for img in ubuntu:24.04 debian:12; do
  echo "=================== unrar on $img"
  "$root/tests/retry-on-network.sh" docker run --rm -v "$root":/repo:ro "$img" sh -c \
    "apt-get update -qq >/dev/null && apt-get install -y -qq python3 >/dev/null && python3 /repo/tests/real_unrar_container_test.py" || rc=1
done
# VirtualBox: Oracle's real server - key fingerprint, repository for the release, apt offers 7.2, removal cleans up (Ubuntu + Debian)
for img in ubuntu:24.04 debian:12; do
  echo "=================== VirtualBox on $img"
  "$root/tests/retry-on-network.sh" docker run --rm -v "$root":/repo:ro "$img" sh -c \
    "apt-get update -qq >/dev/null && apt-get install -y -qq python3 >/dev/null && python3 /repo/tests/real_virtualbox_container_test.py" || rc=1
done
# Filee: the real GitHub release (~130 MB): SHA-256 gate, the project's install.sh as the user, upgrade in place, its uninstall.sh
echo "=================== Filee on ubuntu:24.04"
"$root/tests/retry-on-network.sh" docker run --rm -e GITHUB_TOKEN -v "$root":/repo:ro ubuntu:24.04 sh -c \
  "apt-get update -qq >/dev/null && apt-get install -y -qq python3 curl ca-certificates >/dev/null && python3 /repo/tests/real_filee_container_test.py" || rc=1
# Raven (Windows programs without Wine): the real 'nightly' release (~40 MB): SHA256SUMS gate, safe unpack, the raven command, a Windows console program, upgrade, removal keeps prefixes
echo "=================== Raven on ubuntu:24.04"
"$root/tests/retry-on-network.sh" docker run --rm -e GITHUB_TOKEN -v "$root":/repo:ro ubuntu:24.04 sh -c \
  "apt-get update -qq >/dev/null && apt-get install -y -qq python3 curl ca-certificates zlib1g libfreetype6 libvulkan1 libegl1 libglu1-mesa libgl1 libwayland-egl1 libpixman-1-0 libxcb1 libxcb-xkb1 libxcb-xfixes0 libxcb-xinput0 libxkbcommon-x11-0 libxkbcommon0 libwayland-client0 >/dev/null && python3 /repo/tests/real_raven_container_test.py" || rc=1
# Codex CLI: the real GitHub release (~120 MB): SHA-256 gate, install as ~/.local/bin/codex, --version, upgrade, foreign codex untouched, removal
echo "=================== Codex on ubuntu:24.04"
"$root/tests/retry-on-network.sh" docker run --rm -e GITHUB_TOKEN -v "$root":/repo:ro ubuntu:24.04 sh -c \
  "apt-get update -qq >/dev/null && apt-get install -y -qq python3 curl ca-certificates >/dev/null && python3 /repo/tests/real_codex_container_test.py" || rc=1
# Flutter / Dart against Google's real servers: manifest + archive size, the docs' prerequisites installed by the recipe, standalone Dart
# (repository, the one trusted key, install, --version, removal). The 1.6 GB Flutter download itself is run locally with FLUTTER_FULL=1.
echo "=================== Flutter prerequisites + Dart on ubuntu:24.04"
"$root/tests/retry-on-network.sh" docker run --rm ${FLUTTER_FULL:+-e FLUTTER_FULL=1} -v "$root":/repo:ro ubuntu:24.04 sh -c \
  "apt-get update -qq >/dev/null && apt-get install -y -qq python3 >/dev/null && python3 /repo/tests/real_flutter_container_test.py" || rc=1
# Android Studio: Google's real download page (one Linux tarball, its SHA-256) and the download URL. The 1.6 GB install itself is
# run locally with ASTUDIO_FULL=1 (SHA-256 gate incl. a wrong checksum, unpack, launcher, menu entry, version, removal).
echo "=================== Android Studio on ubuntu:24.04"
"$root/tests/retry-on-network.sh" docker run --rm ${ASTUDIO_FULL:+-e ASTUDIO_FULL=1} -v "$root":/repo:ro ubuntu:24.04 sh -c \
  "apt-get update -qq >/dev/null && apt-get install -y -qq python3 curl ca-certificates >/dev/null && python3 /repo/tests/real_android_studio_container_test.py" || rc=1
# AUR (Arch, Manjaro ...): the real AUR - our package names exist, and a package is fetched, built by makepkg as a normal user
# (dependencies through PACMAN_AUTH), installed with pacman -U and removed again
echo "=================== AUR on archlinux:latest"
"$root/tests/retry-on-network.sh" docker run --rm -v "$root":/repo:ro archlinux:latest sh -c \
  "pacman -Syu --noconfirm --quiet python >/dev/null && python3 /repo/tests/real_aur_container_test.py" || rc=1
# Debian with the installation-disc source left in: install.sh --fix-apt-cdrom switches it off, then apt really works
echo "=================== installation-disc source on debian:13"
"$root/tests/retry-on-network.sh" docker run --rm -v "$root":/repo:ro debian:13 sh /repo/tests/real_apt_cdrom_test.sh || rc=1
exit "${rc:-0}"
