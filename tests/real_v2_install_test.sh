#!/usr/bin/env bash
# ./install.sh linux-toolkit for real, in a throw-away Ubuntu container: the private environment is downloaded, the
# installed program opens every page (offscreen), a second install keeps the environment, uninstall leaves nothing.
set -u
root="$(cd "$(dirname "$0")/.." && pwd)"
exec docker run --rm -v "$root":/repo:ro ubuntu:24.04 bash -c '
set -eu
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq >/dev/null
apt-get install -y -qq --no-install-recommends python3 python3-venv ca-certificates desktop-file-utils \
  libegl1 libgl1 libxkbcommon0 libfontconfig1 libdbus-1-3 libglib2.0-0t64 libgssapi-krb5-2 >/dev/null
cp -r /repo /src && cd /src
./install.sh linux-toolkit
test -x /usr/local/bin/linux-toolkit && test -x /usr/local/lib/linux-toolkit/venv/bin/python && echo "PASS installed"
desktop-file-validate /usr/local/share/applications/linux-toolkit.desktop && echo "PASS menu entry"
# started from a folder that holds a stranger with the same name, as an ordinary user
mkdir -p /tmp/elsewhere/linux_toolkit && echo "raise SystemExit(\"the wrong package was imported\")" > /tmp/elsewhere/linux_toolkit/__init__.py
useradd -m tester
cd / && rm -rf /src                                   # the installed copy must stand on its own
su tester -c "cd /tmp/elsewhere && linux-toolkit --version && QT_QPA_PLATFORM=offscreen timeout 300 linux-toolkit --smoke" && echo "PASS every page opens"
cp -r /repo /src && cd /src
./install.sh linux-toolkit | grep -q "already there" && echo "PASS second install keeps the environment"
# updating from the program itself: a folder with its own history, one commit behind its repository
apt-get install -y -qq --no-install-recommends git >/dev/null
rm -rf .git && git init -q -b main && git config user.name t && git config user.email t@example.invalid
git add -A && git commit -qm one && git clone -q --bare . /tmp/hub.git && git remote add origin /tmp/hub.git
echo "# newer" >> README.md && git commit -qam two && git push -q origin main && git reset -q --hard HEAD~1
./install.sh linux-toolkit >/dev/null
/usr/local/lib/linux-toolkit/venv/bin/python -B - <<EOF
import sys
sys.path.insert(0, "/usr/local/lib/linux-toolkit/app")
from linux_toolkit.core import runner
from linux_toolkit.integrations import selfupdate
status = selfupdate.check(selfupdate.running_copy(), trusted=lambda url: url == "/tmp/hub.git")
assert (status.state, status.count) == ("available", 1), status
result = runner.execute(selfupdate.plan(status))
assert result.ok, result.tail
assert selfupdate.running_copy().commit == status.target
assert selfupdate.check(selfupdate.running_copy(), trusted=lambda url: True).state == "current"
EOF
QT_QPA_PLATFORM=offscreen timeout 300 linux-toolkit --smoke && echo "PASS updated itself"
./install.sh --uninstall linux-toolkit
test ! -e /usr/local/lib/linux-toolkit && test ! -e /usr/local/bin/linux-toolkit && test ! -e /usr/local/share/applications/linux-toolkit.desktop && echo "PASS uninstall"
'
