#!/bin/sh
# Inside a throw-away distribution container: install Python, then let V2 look at the real system and install, repair and
# remove one package for real. Refuses to run anywhere else.
set -eu
[ -e /.dockerenv ] || { echo "only inside a throw-away container"; exit 1; }
if command -v apt-get >/dev/null; then apt-get update -qq && apt-get install -y -qq python3 python3-jsonschema >/dev/null
elif command -v dnf >/dev/null; then dnf install -y -q python3 python3-jsonschema >/dev/null
elif command -v pacman >/dev/null; then pacman -Syu --noconfirm --needed python python-jsonschema >/dev/null
elif command -v zypper >/dev/null; then zypper --non-interactive -q install python3 python3-jsonschema >/dev/null
else apk add -q python3 py3-jsonschema
fi
cd /src
PYTHONDONTWRITEBYTECODE=1 python3 tests/v2/distro_probe.py
