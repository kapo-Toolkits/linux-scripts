#!/bin/sh
# Runs INSIDE a throw-away debian container as root: a leftover installation-disc source breaks apt; install.sh --fix-apt-cdrom switches it off.
set -eu
fail() { echo "FAIL $1"; echo "RESULT: FAILED"; exit 1; }
disc='deb cdrom:[Debian GNU/Linux _test_ - Official amd64 DVD Binary-1]/ stable main'
# the image uses a .sources file: add the disc line the way the installer writes it
printf '%s\n' "$disc" > /etc/apt/sources.list
if apt-get update >/tmp/u 2>&1; then fail "apt-get update should fail with the disc source"; fi
grep -q 'cdrom' /tmp/u || { cat /tmp/u; fail "unexpected apt error"; }
echo "PASS the disc source breaks apt-get update"
cp -r /repo /tmp/repo
bash /tmp/repo/install.sh --fix-apt-cdrom </dev/null >/tmp/s 2>&1 || { cat /tmp/s; fail "install.sh --fix-apt-cdrom"; }
grep -q '^# disabled by linux-scripts: deb cdrom:' /etc/apt/sources.list || { cat /tmp/s; fail "install.sh did not switch the disc off"; }
echo "PASS install.sh switched the disc source off"
apt-get update >/tmp/u 2>&1 || { cat /tmp/u; fail "apt-get update still fails"; }
echo "PASS apt-get update works afterwards"
echo "RESULT: ALL PASS"
