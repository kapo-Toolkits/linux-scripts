#!/bin/sh
# Runs INSIDE a throw-away debian container as root: a leftover installation-disc source breaks apt; start.sh (answering yes)
# switches it off and then installs python3 + tkinter for real; install.sh --fix-apt-cdrom does the same on its own.
set -eu
fail() { echo "FAIL $1"; echo "RESULT: FAILED"; exit 1; }
disc='deb cdrom:[Debian GNU/Linux _test_ - Official amd64 DVD Binary-1]/ stable main'
# the image uses a .sources file: add the disc line the way the installer writes it
printf '%s\n' "$disc" > /etc/apt/sources.list
if apt-get update >/tmp/u 2>&1; then fail "apt-get update should fail with the disc source"; fi
grep -q 'cdrom' /tmp/u || { cat /tmp/u; fail "unexpected apt error"; }
echo "PASS the disc source breaks apt-get update"
cp -r /repo /tmp/repo
TOOLKIT_ASSUME_YES=1 timeout 600 sh /tmp/repo/installer/start.sh </dev/null >/tmp/s 2>&1 || true     # no display: the window itself cannot open
grep -q '^# disabled by linux-scripts: deb cdrom:' /etc/apt/sources.list || { cat /tmp/s; fail "start.sh did not switch the disc off"; }
echo "PASS start.sh switched the disc source off"
python3 -c 'import tkinter' || { cat /tmp/s /root/.cache/linux-scripts/start.log.install; fail "python3 / tkinter were not installed"; }
echo "PASS start.sh installed python3 and tkinter"
apt-get update >/tmp/u 2>&1 || { cat /tmp/u; fail "apt-get update still fails"; }
echo "PASS apt-get update works afterwards"
printf '%s\n' "$disc" >> /etc/apt/sources.list
bash /tmp/repo/install.sh --fix-apt-cdrom </dev/null >/tmp/i 2>&1 || { cat /tmp/i; fail "install.sh --fix-apt-cdrom"; }
apt-get update >/tmp/u 2>&1 || { cat /tmp/u; fail "apt-get update after install.sh"; }
echo "PASS install.sh --fix-apt-cdrom"
echo "RESULT: ALL PASS"
